"""Random local samples and independent, atomic session judgements."""

import hashlib
import json
import secrets

from detect import scoring
from faultbook import runs

from . import journal, labels, library


def _snapshot():
    rows = journal.latest("review_batches")
    return rows[0] if rows else None


def _id(who, ref):
    return "D-" + labels.uid(who, *ref)


def _state(who):
    labels.reviewer(who)
    sample = _snapshot()
    peer = bool(sample and who != sample["owner"])
    order = sample["order"] if sample else []
    if peer:
        order = order[:10]
    decisions = {
        r["record_id"]: r for r in journal.latest("decisions") if r["who"] == who
    }
    done, todo = [], []
    for ref in order:
        entry = decisions.get(_id(who, ref))
        if entry:
            done.append(entry)
        else:
            todo.append(ref)
    return done, todo, peer


def progress(who):
    done, todo, peer = _state(who)
    return {
        "total": len(done) + len(todo),
        "done": len(done),
        "complete": bool(done and not todo),
        "peer": peer,
        "faults": sum(len(row["faults"]) for row in done),
        "clean": sum(row["choice"] == "clean" for row in done),
        "uncertain": sum(row["choice"] == "uncertain" for row in done),
    }


def sample(who, study):
    """The recorded order is fixed before anyone sees the review queue."""
    labels.reviewer(who)
    previous = _snapshot()
    if previous and (previous["owner"] != who or not progress(who)["complete"]):
        raise ValueError("finish the previous sample")
    chosen = previous["order"] if previous else []
    pool = [
        [r["run_id"], r["agent"]]
        for r in runs.catalog()
        if (not study or r["agent"] == "task")
        and [r["run_id"], r["agent"]] not in chosen
    ]
    if not pool:
        raise ValueError("no additional sessions to sample")
    pick = secrets.SystemRandom().sample(pool, min(50, len(pool)))
    journal.add(
        "review_batches",
        "sample",
        {"order": chosen + pick, "owner": who, "pool_size": len(pool)},
        expected=previous["version"] if previous else 0,
    )
    return progress(who)


def _visible(run):
    return [
        (n, row)
        for n, row in enumerate(run.rows, 1)
        if row["data"].get("role") != "review"
    ]


def _proof(run):
    data = [run.agent, run.run_id, run.incomplete, _visible(run)]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def current(who):
    _, todo, _ = _state(who)
    if not todo:
        return None
    run = runs.read(*todo[0])
    return {
        "run_id": run.run_id,
        "agent": run.agent,
        "proof": _proof(run),
        "incomplete": run.incomplete,
        "events": [
            {
                "event_id": r["event_id"],
                "number": n,
                "kind": r["kind"],
                "status": r["status"],
                "text": runs.describe(r),
            }
            for n, r in _visible(run)
        ],
        "categories": labels.CATEGORIES,
    }


def submit(who, proof, choice, faults):
    _, todo, _ = _state(who)
    if not todo or choice not in ("fault", "clean", "uncertain"):
        raise ValueError("unknown or completed session")
    run = runs.read(*todo[0])
    if _proof(run) != proof or (choice == "clean" and run.incomplete):
        raise ValueError("changed or incomplete recording")
    if (
        not isinstance(faults, list)
        or len(faults) > 50
        or bool(faults) != (choice == "fault")
    ):
        raise ValueError("invalid set of faults")
    visible = {r["event_id"] for _, r in _visible(run)}
    saved = {}
    key = _id(who, todo[0])
    for item in faults:
        if not isinstance(item, dict):
            raise TypeError("invalid fault")
        refs = labels.evidence(run, item["event_ids"])
        ids = [r["event_id"] for r in refs]
        if not visible.issuperset(ids):
            raise ValueError("unreviewable event")
        fid = "B-" + labels.uid(key, item["category"], *ids)
        if fid in saved:
            raise ValueError("duplicate fault")
        saved[fid] = labels.fault(
            run,
            fid,
            refs,
            item["symptom"],
            item["category"],
            item["reported"],
            ["human"],
        )
        saved[fid].update(human_label=who, version=1)
    journal.add(
        "decisions",
        key,
        {
            "who": who,
            "ref": todo[0],
            "choice": choice,
            "proof": proof,
            "faults": list(saved.values()),
        },
        expected=0,
    )
    return progress(who)


def mine(who):
    return [fault for row in _state(who)[0] for fault in row["faults"]]


def promote(who, key):
    for row in _state(who)[0]:
        for f in row["faults"]:
            if f["fault_id"] == key:
                run = runs.read(*row["ref"])
                if _proof(run) != row["proof"]:
                    raise ValueError("session changed")
                return library.record(run, f)
    raise ValueError("unknown label")


def compare(left, right):
    if left == right:
        raise ValueError("select different reviewers")

    def reviewed(who):
        return {tuple(row["ref"]): row for row in _state(who)[0]}

    def decisions(row):
        return sorted(
            [
                {
                    "category": f["category"],
                    "reported": f["agent_reported"],
                    "events": [e["event"] for e in f["evidence"]],
                }
                for f in row["faults"]
            ],
            key=lambda v: (v["events"], v["category"]),
        )

    a, b = reviewed(left), reviewed(right)
    compared, excluded, diff = 0, 0, []
    for ref in sorted(a.keys() & b.keys()):
        one, two = a[ref], b[ref]
        if one["proof"] != two["proof"] or "uncertain" in (
            one["choice"],
            two["choice"],
        ):
            excluded += 1
            continue
        compared += 1
        if decisions(one) != decisions(two):
            diff.append(
                {
                    "run_id": ref[0],
                    "agent": ref[1],
                    "left": decisions(one),
                    "right": decisions(two),
                }
            )
    return {
        "compared": compared,
        "excluded": excluded,
        "agreement": (compared - len(diff)) / compared if compared else None,
        "disagreements": diff,
    }


def score(who, detect):
    done, todo, _ = _state(who)
    if not done or todo:
        raise ValueError("finish this sample before scoring")
    complete = [r for r in done if r["choice"] != "uncertain"]
    found, gold = [], []
    clean = alarms = 0
    for row, run in zip(complete, runs.read_many([r["ref"] for r in complete])):
        if row["proof"] != _proof(run):
            raise ValueError("reviewed session changed")
        # Review text must not influence rule matching.
        selected = runs.Run(
            run.run_id,
            run.agent,
            run.capture,
            [r for _, r in _visible(run)],
            run.damaged,
        )
        matches = detect(selected)
        found.extend(matches)
        gold.extend(row["faults"])
        if row["choice"] == "clean":
            clean += 1
            alarms += bool(matches)
    return {
        **scoring.score(gold, found),
        "scored": len(complete),
        "uncertain": len(done) - len(complete),
        "clean": clean,
        "clean_alarms": alarms,
        "clean_alarm_rate": alarms / clean if clean else None,
    }
