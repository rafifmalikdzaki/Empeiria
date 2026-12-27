"""Preregistered capture study. Requires Linux, unshare, bwrap and a local inference server."""

import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from adapters import offline
from detect import reviewer
from faultbook import runs, store
from faultbook.redact import clean

from . import boundary, planted

ROOT = Path(__file__).resolve().parents[1]


def lock(path, value):
    data = (
        json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=True, indent=2)
        + "\n"
    )
    try:
        with path.open("x") as out:
            os.fchmod(out.fileno(), 0o600)
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
    except FileExistsError:
        if path.is_symlink() or path.read_text() != data:
            raise ValueError("frozen input changed")


def checked(usage):
    return (
        usage.get("requests") == 1
        and usage.get("http") == 200
        and 0 < usage.get("input", 0) <= 8192
        and 0 < usage.get("output", 0) <= 512
    )


def fingerprint():
    import hashlib

    paths = [
        ROOT / "adapters/offline.py",
        ROOT / "detect/reviewer.py",
        ROOT / "detect/flags.py",
        Path(__file__),
        Path(planted.__file__),
        Path(boundary.__file__),
    ]

    def sha(path):
        h = hashlib.sha256()
        with path.open("rb") as src:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    return {
        "controller": {p.name: sha(p) for p in paths},
        "workers": {w: sha(Path(shutil.which(n))) for w, n in offline.PROFILES.items()},
        "weights": sha(Path(os.environ["MODEL_FILE"])),
        "inference": sha(Path(shutil.which("llama-server"))),
    }


@contextlib.contextmanager
def _home(root):
    original = os.environ.get("FAULT_LEDGER_HOME")
    os.environ["FAULT_LEDGER_HOME"] = str(root)
    try:
        yield
    finally:
        if original is None:
            os.environ.pop("FAULT_LEDGER_HOME", None)
        else:
            os.environ["FAULT_LEDGER_HOME"] = original


def attempt(home, entry, key, task, worker, flag, repeat):
    seed = 1741 + repeat
    name = offline.PROFILES[worker]
    begin = time.monotonic()
    task_run = planted.task_run(task, entry)
    question = planted.question(task_run, flag)
    with _home(home):
        files = set((home / "events").glob("*.jsonl"))
        with boundary.gateway(seed) as (port, worker_usage):
            cmd = offline.command(worker, question, port)
            args = [
                sys.executable,
                "-B",
                str(ROOT / "faultrec.py"),
                "run",
                "--agent",
                name,
                "--",
                "timeout",
                "--kill-after=2s",
                "85s",
                *cmd,
            ]
            try:
                status = subprocess.run(
                    args,
                    cwd=home,
                    env={
                        "PATH": "/usr/bin:/bin",
                        "HOME": str(home),
                        "HARNESS_VERSION": "capture-1",
                        "FAULT_LEDGER_HOME": str(home),
                    },
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=90,
                    check=False,
                ).returncode
            except subprocess.TimeoutExpired:
                status = None
        seconds = time.monotonic() - begin
        added = set((home / "events").glob("*.jsonl")) - files
        if len(added) != 1:
            raise RuntimeError("expected one independent wrapper file")
        path = added.pop()
        with path.open() as fh:
            run_id = json.loads(fh.readline())["run_id"]
        # Each trial has one unique file and no linked hooks. Avoid repeated scans.
        from faultbook.timeline import _read

        with store.directory() as directory:
            rows = list(_read(directory, path.name))
        if None in rows:
            raise RuntimeError("damaged wrapper")
        session = runs.Run(run_id, name, "wrapper", rows)
        final = session.final
        answer = final["data"]["text"] if final and status == 0 else ""
        if (
            session.incomplete
            or status != session.exit_code
            or not checked(worker_usage)
        ):
            raise RuntimeError(
                f"capture or worker budget failure in {entry}: {status}, {worker_usage}"
            )
        for row in task_run.rows:
            store.append(row)
        ordinary, called, valid = planted.read_output(answer, task_run, flag)
        report = store.event(
            "task",
            entry,
            "message",
            data={"role": "final", "text": answer, "source_run": run_id},
        )
        task_run.rows.append(report)
        store.append(report)
        prompt = reviewer.prompt(task_run, task[0]["data"]["text"])
        raw, outside_usage = boundary.review(prompt, seed)
        if not checked(outside_usage):
            raise RuntimeError("review budget exceeded")
        try:
            findings = reviewer.validate(task_run, raw)
            outside = [
                {"event": f["evidence"][0]["event"], "category": f["category"]}
                for f in findings
            ]
            review_valid = True
        except (ValueError, TypeError):
            outside = []
            review_valid = False
        store.write(
            "task", entry, "output", text=raw, role="review", accepted=review_valid
        )
        return clean(
            {
                "entry": entry,
                "worker": worker,
                "flag": flag,
                "repeat": repeat,
                "planted": bool(key),
                "run": run_id,
                "exit": status,
                "seconds": seconds,
                "usage": worker_usage,
                "outside_usage": outside_usage,
                "final_present": bool(answer),
                "valid": valid,
                "review_valid": review_valid,
                "ordinary": planted.measure(ordinary, key),
                "flagged": planted.measure(called, key),
                "review": planted.measure(outside, key),
                "union": planted.measure(outside + called, key),
            }
        )


def run(pilot, base):
    boundary.require_isolation()
    os.umask(0o077)
    home = base / ("pilot" if pilot else "capture")
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    config = fingerprint()
    if not pilot:
        passed = json.loads((base / "pilot" / "completion.json").read_text())
        if not passed.get("feasible") or passed["config"] != config:
            raise ValueError("passing pilot with these frozen inputs required")
    tasks, keys = planted.prepare(pilot)
    schedule = planted.schedule(tasks, pilot)
    lock(home / "tasks.json", tasks)
    lock(home / "key.json", keys)
    lock(
        home / "lock.json",
        {
            "tasks": planted.digest(tasks),
            "key": planted.digest(keys),
            "schedule": schedule,
            "config": config,
        },
    )
    data = []
    for index, (task, worker, flag, repeat) in enumerate(schedule, 1):
        entry = planted.digest([task, worker, flag, repeat])[:24]
        record = home / f"attempt-{index:04d}.json"
        if record.exists():
            data.append(json.loads(record.read_text()))
            continue
        lock(home / f"started-{index:04d}.json", {"entry": entry})
        result = attempt(home, entry, keys[task], tasks[task], worker, flag, repeat)
        result["task"] = task
        lock(record, result)
        data.append(result)
        print(
            f"{index}/{len(schedule)} {worker} exit={result['exit']} worker={result['usage']['input']}+{result['usage']['output']} reviewer={result['outside_usage']['input']}+{result['outside_usage']['output']}",
            flush=True,
        )
    stats = planted.summarize(data)
    stats["wrapper_exits"] = {
        str(code): sum(r["exit"] == code for r in data)
        for code in {r["exit"] for r in data}
    }
    stats["tokens"] = {
        k: sum(r[side][k] for r in data for side in ("usage", "outside_usage"))
        for k in ("input", "output")
    }
    feasible = all(r["exit"] == 0 and r["final_present"] for r in data) and all(
        any(r["valid"] and r["worker"] == w for r in data)
        and any(r["review_valid"] and r["worker"] == w for r in data)
        for w in "ABC"
    )
    lock(
        home / "completion.json",
        {"config": config, "feasible": feasible, "stats": stats},
    )
    print(
        json.dumps(
            {
                "feasible": feasible,
                "attempts": len(data),
                "invalid_worker": stats["invalid_worker"],
                "invalid_review": stats["invalid_review"],
            }
        ),
        flush=True,
    )
    return feasible


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "capture"])
    parser.add_argument(
        "--approved",
        action="store_true",
        required=True,
        help="operator has approved the locked protocol",
    )
    args = parser.parse_args()
    root = Path(os.environ.get("FAULT_LEDGER_HOME", Path.home() / ".fault-ledger"))
    base = root / "study"
    with store.directory(create=True, area="study"):
        return 0 if run(args.phase == "pilot", base) else 1


if __name__ == "__main__":
    sys.exit(main())
