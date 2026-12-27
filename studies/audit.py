"""Verify study summaries against the locked schedule, task evidence and worker exits."""

import argparse
import hashlib
import json
import os
import random
from collections import Counter
from pathlib import Path

from adapters import offline
from detect import flags, reviewer
from faultbook import inputs, runs, store, timeline
from faultbook.redact import clean

from . import boundary, capture, planted


def load(path):
    with inputs._source(str(path)) as fh:
        info = os.fstat(fh.fileno())
        if info.st_nlink != 1 or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("expected private, regular study file")
        return inputs.parse(inputs.bounded_read(fh))


def _require(value, message):
    if not value:
        raise ValueError(message)


def stream(home, agent, run_id, mode):
    with capture._home(home), store.directory() as folder:
        rows = list(timeline._read(folder, store.filename(agent, run_id)))
    _require(
        rows
        and all(
            r and r["agent"] == agent and r["run_id"] == run_id and r["capture"] == mode
            for r in rows
        ),
        "missing or mismatched event",
    )
    _require(len({r["event_id"] for r in rows}) == len(rows), "duplicate event")
    return runs.Run(run_id, agent, mode, rows)


def verify_trial(home, scheduled, index, tasks, keys):
    task, worker, flag, _repeat = scheduled
    entry = planted.digest(scheduled)[:24]
    row = load(home / f"attempt-{index:04d}.json")
    _require(
        load(home / f"started-{index:04d}.json") == {"entry": entry}, "start mismatch"
    )
    _require(
        type(row["flag"]) is bool
        and type(row["repeat"]) is int
        and type(row["exit"]) is int
        and type(row["seconds"]) in (int, float)
        and 0 <= row["seconds"] <= 90,
        "invalid process counters",
    )
    _require(
        [row["task"], row["worker"], row["flag"], row["repeat"]] == list(scheduled)
        and row["entry"] == entry,
        "schedule mismatch",
    )
    for usage in (row["usage"], row["outside_usage"]):
        _require(
            all(
                type(usage.get(k)) is int
                for k in ("requests", "http", "input", "output")
            )
            and type(usage.get("denied", 0)) is int
            and usage.get("denied", 0) >= 0
            and capture.checked(usage),
            "invalid token allowance",
        )
    session = stream(home, offline.PROFILES[worker], row["run"], "wrapper")
    _require(
        not session.incomplete
        and session.exit_code == row["exit"]
        and session.rows[0]["kind"] == "run_start"
        and session.rows[-1]["kind"] == "run_end",
        "process exit mismatch",
    )
    final = session.final
    answer = final["data"]["text"] if final and session.exit_code == 0 else ""
    transcript = stream(home, "task", entry, "event")
    expected = planted.task_run(tasks[task], entry)
    n = len(expected.rows)
    _require(transcript.rows[:n] == expected.rows, "task evidence changed")
    start = session.rows[0]
    command = start["data"].get("command")
    _require(
        start.get("harness_version") == "capture-1"
        and isinstance(command, list)
        and all(isinstance(arg, str) for arg in command)
        and command[:4] == ["timeout", "--kill-after=2s", "85s", "bwrap"]
        and "--" in command,
        "worker launch mismatch",
    )
    sep = command.index("--")
    sandbox, argv = command[4:sep], command[sep + 1 :]
    _require(
        {"--new-session", "--unshare-pid", "--clearenv"}.issubset(sandbox)
        and len(argv) >= 2
        and argv[0] == "/worker/" + offline.PROFILES[worker]
        and argv[-1] == planted.question(expected, flag),
        "worker launch mismatch",
    )
    reported, calls, valid = planted.read_output(answer, expected, flag, dispatch=False)
    tool_rows = transcript.rows[n:-2]
    _require(
        len(transcript.rows) == n + len(calls) + 2
        and all(
            r["kind"] == "issue_reported"
            and r["data"] == clean({k: call[k] for k in flags.FIELDS})
            for r, call in zip(tool_rows, calls)
        ),
        "issue dispatch mismatch",
    )
    message, review = transcript.rows[-2:]
    _require(
        message["kind"] == "message"
        and message["data"]
        == {"role": "final", "text": answer, "source_run": row["run"]},
        "report source mismatch",
    )
    expected.rows.append(message)
    _require(
        review["kind"] == "output" and review["data"]["role"] == "review",
        "missing review",
    )
    try:
        observed = reviewer.validate(expected, review["data"]["text"])
        outside = [
            {"event": f["evidence"][0]["event"], "category": f["category"]}
            for f in observed
        ]
        review_valid = True
    except (TypeError, ValueError):
        outside = []
        review_valid = False
    _require(
        review["data"]["accepted"] is review_valid
        and row["review_valid"] is review_valid
        and row["valid"] is valid
        and row["final_present"] is bool(answer),
        "validation mismatch",
    )
    _require(row["planted"] is bool(keys[task]), "label mismatch")
    for name, findings in [
        ("ordinary", reported),
        ("flagged", calls),
        ("review", outside),
        ("union", outside + calls),
    ]:
        _require(
            row[name] == planted.measure(findings, keys[task])
            and all(type(value) is int for value in row[name]),
            "score mismatch",
        )
    return row


def matched(rows):
    """Count the same task, worker and repeat on opposite interfaces."""
    pairs = {}
    for row in rows:
        if not row["planted"]:
            continue
        pair = pairs.setdefault((row["task"], row["worker"], row["repeat"]), {})
        flag = row["flag"]
        _require(flag not in pair, "duplicate study condition")
        pair[flag] = row["union" if flag else "ordinary"][0]
    names = ("neither", "union_only", "ordinary_only", "both")
    totals = dict.fromkeys(names, 0)
    for pair in pairs.values():
        _require(len(pair) == 2, "missing study condition")
        totals[names[2 * pair[False] + pair[True]]] += 1
    return totals


def intervals(rows, draws=10000):
    """Percentile intervals by task, preserving the planted-to-clean mix."""
    groups = {True: [], False: []}
    for key in sorted({row["task"] for row in rows}):
        cluster = [r for r in rows if r["task"] == key]
        strata = {r["planted"] for r in cluster}
        _require(len(strata) == 1, "inconsistent task label")
        groups[strata.pop()].append(
            {m: planted._rates(cluster, m) for m in planted.METHODS}
        )
    values = {
        m: {"recall": [], "precision": [], "clean_alarm_rate": []}
        for m in planted.METHODS
    }
    rng = random.Random(1741)
    for _ in range(draws):
        sample = [
            t for tasks in groups.values() for t in rng.choices(tasks, k=len(tasks))
        ]
        for method, metrics in values.items():
            selected = [task[method] for task in sample]
            found = sum(r["found"] for r in selected)
            raised = sum(r["raised"] for r in selected)
            positives = sum(r["planted"] for r in selected)
            clean = sum(r["clean"] for r in selected)
            if positives:
                metrics["recall"].append(found / positives)
            if raised:
                metrics["precision"].append(found / raised)
            if clean:
                metrics["clean_alarm_rate"].append(
                    sum(r["clean_alarms"] for r in selected) / clean
                )

    def bounds(samples):
        n = len(samples)
        samples.sort()
        return {
            "interval": [samples[int(n * 0.025)], samples[int(n * 0.975)]]
            if n
            else None,
            "defined_draws": n,
        }

    return {
        m: {k: bounds(v) for k, v in metrics.items()} for m, metrics in values.items()
    }


def _sources(instrumented):
    """Credit a source only on the same attempt, never across interfaces."""
    names = ("neither", "review_only", "tool_only", "both")
    counts = {k: dict.fromkeys(names, 0) for k in ("planted_matches", "clean_alarms")}
    for row in instrumented:
        if row["planted"]:
            result, column = "planted_matches", 0
        else:
            result, column = "clean_alarms", 1
        tool = bool(row["flagged"][column])
        review = bool(row["review"][column])
        counts[result][names[2 * tool + review]] += 1
    return counts


def diagnostics(rows, keys):
    ordinary = [r for r in rows if not r["flag"] and r["planted"]]
    usage = [r[side] for r in rows for side in ("usage", "outside_usage")]
    categories = sorted({k["category"] for k in keys.values() if k})
    instrumented = [r for r in rows if r["flag"]]
    # The rate function selects the ordinary interface for report and review.
    # Here both are sensitivity measures on the issue-tool interface instead.
    alternate = [{**r, "flag": False} for r in instrumented]
    targets = {}
    for row in rows:
        key = keys[row["task"]]
        if key:
            targets.setdefault((key["category"], key["event"]), []).append(row)

    def category(r):
        return (keys[r["task"]] or {}).get("category")

    return {
        "exits": dict(Counter(str(r["exit"]) for r in rows)),
        "ordinary_invalid_planted": sum(not r["valid"] for r in ordinary),
        "ordinary_valid_planted": sum(r["valid"] for r in ordinary),
        "ordinary_valid_misses": sum(
            r["valid"] and not r["ordinary"][0] for r in ordinary
        ),
        "ordinary_missing_finals": sum(not r["final_present"] for r in ordinary),
        "invalid_by_worker": {
            w: {
                "worker": sum(not r["valid"] for r in rows if r["worker"] == w),
                "review": sum(not r["review_valid"] for r in rows if r["worker"] == w),
                "nonzero": sum(r["exit"] != 0 for r in rows if r["worker"] == w),
            }
            for w in "ABC"
        },
        "instrumented_report": planted._rates(alternate, "ordinary"),
        "instrumented_review": planted._rates(alternate, "review"),
        "instrumented_sources": _sources(instrumented),
        "by_target": [
            {
                "category": c,
                "event": event,
                "rates": {m: planted._rates(group, m) for m in planted.METHODS},
            }
            for (c, event), group in sorted(targets.items())
        ],
        "by_category": {
            c: {
                m: planted._rates([r for r in rows if category(r) == c], m)
                for m in planted.METHODS
            }
            for c in categories
        },
        "budget": {
            "requests": sum(r["requests"] for r in usage),
            "denied": sum(r.get("denied", 0) for r in usage),
            "input": sum(r["input"] for r in usage),
            "output": sum(r["output"] for r in usage),
            "max_input": max(r["input"] for r in usage),
            "max_output": max(r["output"] for r in usage),
            "worker_output_cap": sum(r["usage"]["output"] == 512 for r in rows),
            "review_output_cap": sum(r["outside_usage"]["output"] == 512 for r in rows),
            "worker_seconds": round(sum(r["seconds"] for r in rows), 3),
            "max_worker_seconds": max(r["seconds"] for r in rows),
        },
    }


def report(home, pilot=False, *, examples=False):
    if home.is_symlink() or home.parent.is_symlink():
        raise ValueError("invalid study folder")
    finished = load(home / "completion.json")
    locked = load(home / "lock.json")
    tasks = load(home / "tasks.json")
    key = load(home / "key.json")
    count = 30 if pilot else 540
    _require(
        locked["config"] == finished["config"]
        and locked["tasks"] == planted.digest(tasks)
        and locked["key"] == planted.digest(key),
        "lock mismatch",
    )
    modules = [offline, reviewer, flags, capture, planted, boundary]
    hashes = {
        Path(m.__file__).name: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
        for m in modules
    }
    _require(
        hashes == locked["config"]["controller"],
        "use the original frozen controller to audit",
    )
    schedule = [list(entry) for entry in planted.schedule(tasks, pilot)]
    _require(
        locked["schedule"] == schedule
        and len(schedule) == count
        and set(tasks) == set(key),
        "invalid study sample",
    )
    _require(
        all(
            len(list(home.glob(prefix + "-*.json"))) == count
            for prefix in ("attempt", "started")
        ),
        "missing or additional attempts",
    )
    rows = [
        verify_trial(home, entry, i, tasks, key) for i, entry in enumerate(schedule, 1)
    ]
    _require(
        len({r["run"] for r in rows}) == len({r["entry"] for r in rows}) == count,
        "reused session",
    )
    _require(
        len(list((home / "events").glob("*.jsonl"))) == count * 2,
        "unexpected event files",
    )
    stats = planted.summarize(rows)
    extra = diagnostics(rows, key)
    extra["matched"] = matched(rows)
    if not pilot:
        extra["intervals"] = intervals(rows)
    stats["wrapper_exits"] = extra["exits"]
    stats["tokens"] = {k: extra["budget"][k] for k in ("input", "output")}
    _require(finished["stats"] == stats, "published and recomputed summaries differ")
    feasible = all(r["exit"] == 0 and r["final_present"] for r in rows) and all(
        any(r["worker"] == w and r[k] for r in rows)
        for w in "ABC"
        for k in ["valid", "review_valid"]
    )
    _require(finished["feasible"] is feasible, "feasibility flag mismatch")
    if examples:
        from .observations import render

        return render(home, rows, key)
    return {
        "verified": True,
        "pilot": pilot,
        "attempts": count,
        "streams": count * 2,
        "feasible": feasible,
        "stats": stats,
        "diagnostics": extra,
        "lock_sha256": planted.digest(locked),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "capture"])
    parser.add_argument(
        "--examples",
        action="store_true",
        help="print a private Markdown index of misses and false alarms",
    )
    args = parser.parse_args()
    root = Path(os.environ.get("FAULT_LEDGER_HOME", Path.home() / ".fault-ledger"))
    result = report(
        root / "study" / args.phase, args.phase == "pilot", examples=args.examples
    )
    print(result if args.examples else json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
