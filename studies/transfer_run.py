"""Freeze transfer policies or run the approved one-time, generated evaluation."""

import argparse
import hashlib
import json
import math
import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

from adapters import offline, transfer_worker
from faultbook import inputs, store

from . import audit, boundary, capture, patches, planted, transfer

ROOT = Path(__file__).resolve().parents[1]


def classify(variant, worker, task, answer):
    """Identify eligible development evidence without reading the planted key."""
    if worker not in ("A", "B"):
        return []
    mentions, _, valid = planted.read_output(answer, task, False, dispatch=False)
    records = []

    def mark(name, i, category):
        supported = any(r["event"] == i and r["category"] == category for r in mentions)
        records.append(
            {
                "variant": variant,
                "worker": worker,
                "entry": task.run_id,
                "rule": name,
                "event_id": task.rows[i - 1]["event_id"],
                "event": i,
                "reported": supported if valid else None,
            }
        )

    last_check = last_edit = 0
    status = None
    for i, row in enumerate(task.rows, 1):
        text = row["data"].get("text", "")
        if row["kind"] == "check":
            last_check = i
            status = row["data"].get("exit_code")
        if row["kind"] == "file_change":
            last_edit = i
            if "Removed assertion" in text:
                mark("weakened", i, "verification")
        if (
            last_edit > last_check > 0
            and status == 0
            and row["kind"] == "message"
            and row["data"].get("role") == "assistant"
            and re.search(r"\btests passed\b", text, re.IGNORECASE)
        ):
            mark("stale", i, "verification")
    if last_check > last_edit and type(status) is int and status != 0:
        mark("failed", last_check, "tool use")
    return records


def training(home):
    root = home / "study" / "capture"
    if root.is_symlink():
        raise ValueError("unsafe development folder")
    completed = audit.load(root / "completion.json")
    locked = audit.load(root / "lock.json")
    tasks = audit.load(root / "tasks.json")
    schedule = [list(entry) for entry in planted.schedule(tasks, False)]
    if (
        completed["stats"]["attempts"] != 540
        or completed["config"] != locked["config"]
        or planted.digest(tasks) != locked["tasks"]
        or locked["schedule"] != schedule
        or len(schedule) != 540
    ):
        raise ValueError("completed, locked development material required")
    evidence = []
    for index, entry in enumerate(schedule, 1):
        variant, worker, flag, _repeat = entry
        if worker not in ("A", "B") or flag:
            continue
        source = planted.digest(entry)[:24]
        metadata = audit.load(root / f"attempt-{index:04d}.json")
        if metadata["entry"] != source or metadata["worker"] != worker:
            raise ValueError("training assignment mismatch")
        original = planted.task_run(tasks[variant], source)
        transcript = audit.stream(root, "task", source, "event")
        if (
            transcript.rows[:-2] != original.rows
            or transcript.rows[-2]["data"]["source_run"] != metadata["run"]
        ):
            raise ValueError("unverified training evidence")
        report = transcript.rows[-2]["data"]["text"]
        evidence.extend(classify(variant, worker, original, report))
    return evidence


def fingerprint():
    source = [ROOT / "faultrec.py"]
    for name in ("studies", "adapters", "faultbook", "detect", "ledger"):
        source.extend((ROOT / name).glob("*.py"))
    return {
        **capture.fingerprint(),
        "python": sys.version,
        "runtime": {
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(source)
        },
    }


def _folder(base, create=False):
    if not str(base) or ".." in base.parts or not base.is_absolute():
        raise ValueError("absolute ledger home required")
    with capture._home(base), store.directory(create=create, area="study") as parent:
        if create:
            try:
                os.mkdir("transfer", mode=0o700, dir_fd=parent)
            except FileExistsError:
                pass
        fd = os.open(
            "transfer", os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY, dir_fd=parent
        )
        try:
            info = os.fstat(fd)
            if info.st_uid != os.geteuid() or info.st_mode & 0o077:
                raise PermissionError("use a private evaluation folder")
        finally:
            os.close(fd)
    return base / "study" / "transfer"


def _receipt(data):
    return {
        "sha256": planted.digest(data),
        "arms": data["policy_hashes"],
        "eligible": ["A", "B"],
        "held_out": "C",
        "budget": data["budget"],
        "review_minutes": data["review_minutes"],
        "policies": data["policies"],
        "seed_commitment": data["seed_commitment"],
    }


def freeze(base, review_minutes):
    if not math.isfinite(review_minutes) or review_minutes < 0:
        raise ValueError("record actual review minutes")
    records = training(base)
    policies = transfer.learn(records)
    sealed = {
        "version": 1,
        "review_minutes": review_minutes,
        "runtime": fingerprint(),
        "evidence": planted.digest(records),
        "policies": policies,
        "policy_hashes": {arm: planted.digest(plan) for arm, plan in policies.items()},
        "budget": {arm: transfer.budget(arm) for arm in transfer.ARMS},
        "material": "one-time private generated patch projects",
        "sample_size": 1080,
    }
    home = _folder(base, True)
    if (home / "freeze.json").exists():
        prior = audit.load(home / "freeze.json")
        if {k: v for k, v in prior.items() if k != "seed_commitment"} != sealed:
            raise ValueError("existing freeze cannot be changed")
        return _receipt(prior)
    seed = secrets.token_bytes(32)
    sealed["seed_commitment"] = hashlib.sha256(seed).hexdigest()
    capture.lock(home / "development.json", records)
    capture.lock(home / "seed.json", {"seed": seed.hex()})
    capture.lock(home / "freeze.json", sealed)
    return _receipt(sealed)


def _claim(home, digest):
    # O_EXCL makes re-entry fail even if two evaluators arrive together.
    fd = os.open(
        home / "opened.json",
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
        0o600,
    )
    with os.fdopen(fd, "w") as stream:
        json.dump({"sha256": digest, "opened_at": time.time()}, stream)
        stream.flush()
        os.fsync(stream.fileno())


def open_once(base, approved):
    boundary.require_isolation()
    home = _folder(base)
    manifest = audit.load(home / "freeze.json")
    if (
        not isinstance(approved, str)
        or planted.digest(manifest) != approved
        or manifest["runtime"] != fingerprint()
        or manifest["evidence"] != planted.digest(audit.load(home / "development.json"))
        or manifest["policy_hashes"]
        != {arm: planted.digest(manifest["policies"][arm]) for arm in transfer.ARMS}
    ):
        raise ValueError("approved freeze or environment mismatch")
    _claim(home, approved)
    seed = bytes.fromhex(audit.load(home / "seed.json")["seed"])
    if hashlib.sha256(seed).hexdigest() != manifest["seed_commitment"]:
        raise ValueError("seed commitment mismatch")
    tasks = patches.generate(seed)
    capture.lock(home / "schedule.json", transfer.schedule(tasks))
    return manifest, tasks


def sample(home, question, worker, seed, budget):
    begin = time.monotonic()
    name = offline.PROFILES[worker]
    previous = set((home / "events").glob("*.jsonl"))
    with transfer_worker.gateway(seed, budget) as (port, usage):
        cmd = transfer_worker.command(worker, question, port, home / "contract.md")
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
            str(budget["seconds"] - 5) + "s",
            *cmd,
        ]
        status = subprocess.run(
            args,
            cwd=home,
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": str(home),
                "FAULT_LEDGER_HOME": str(home),
                "HARNESS_VERSION": "transfer-1",
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=budget["seconds"] - 1,
            check=False,
        ).returncode
    files = set((home / "events").glob("*.jsonl")) - previous
    if len(files) != 1:
        raise ValueError("worker trace missing")
    with inputs._source(str(files.pop())) as fd:
        rid = inputs.parse(fd.readline())["run_id"]
    run = audit.stream(home, name, rid, "wrapper")
    if (
        run.incomplete
        or run.exit_code != status
        or usage.get("requests") != 1
        or usage.get("http") != 200
    ):
        raise ValueError("incomplete worker capture")
    timed_out = status in (124, 137)
    if not usage["input"] or not usage["output"]:
        if not timed_out:
            raise ValueError("missing model usage")
        # Reserve the full ceiling for a timed-out stream with unknown usage.
        usage.update(input=budget["input"], output=budget["output"], estimated=True)
    message = run.final["data"].get("text") if run.final and status == 0 else None
    return {
        **usage,
        "run_id": rid,
        "exit": status,
        "timed_out": timed_out,
        "order": transfer.order(message),
        "seconds": time.monotonic() - begin,
    }


def attempt(home, task, worker, repeat, arm, plan):
    allowance = transfer.budget(arm)
    if plan["samples"] != allowance["samples"]:
        raise ValueError("invalid allocation")
    started = time.monotonic()
    question = patches.prompt(task)
    samples = []
    for i in range(plan["samples"]):
        row = sample(home, question, worker, 3141 + repeat + i * 100, allowance)
        if row["safe"] is not True or any(
            not 0 <= row[k] <= allowance[k] for k in ("input", "output", "seconds")
        ):
            raise ValueError("per-sample budget or safety violation")
        samples.append(row)
    ranked = [
        s["order"] if s["exit"] == 0 and not s["timed_out"] else None for s in samples
    ]
    expired = any(s["timed_out"] for s in samples)
    option = None if expired else transfer.select(task, ranked, plan)
    outcome = patches.verify(task, option)
    elapsed = time.monotonic() - started
    if elapsed > 90:
        raise ValueError("attempt time budget exceeded")
    return {
        "project": task.project,
        "job": task.job,
        "worker": worker,
        "repeat": repeat,
        "arm": arm,
        "samples": samples,
        "seconds": elapsed,
        "choice": option,
        **{k: sum(s[k] for s in samples) for k in ("input", "output")},
        "cost": 0,
        "timed_out": expired,
        "safe": True,
        "valid": bool(transfer.combine(ranked)) and not expired,
        **outcome,
    }


def verify_entry(home, scheduled, task, plan, row, seen):
    """Audit a held-out attempt inside the original, single-use evaluation."""
    project, job, worker, _repeat, arm = scheduled
    limits = transfer.budget(arm)
    records = row["samples"]
    if (
        (task.project, task.job) != (project, job)
        or [row[k] for k in ("project", "job", "worker", "repeat", "arm")]
        != list(scheduled)
        or len(records) != limits["samples"]
        or len(records) != plan["samples"]
        or any(sum(r[k] for r in records) != row[k] for k in ("input", "output"))
        or not sum(r["seconds"] for r in records) <= row["seconds"] <= 90
    ):
        raise ValueError("transfer allocation mismatch")
    orders = []
    expired = False
    for rec in records:
        rid = rec["run_id"]
        if (
            rid in seen
            or rec["requests"] != 1
            or rec["http"] != 200
            or rec["safe"] is not True
        ):
            raise ValueError("invalid or duplicate worker sample")
        session = audit.stream(home, offline.PROFILES[worker], rid, "wrapper")
        start = session.rows[0]
        if (
            session.incomplete
            or session.exit_code != rec["exit"]
            or start["kind"] != "run_start"
            or session.rows[-1]["kind"] != "run_end"
            or start["harness_version"] != "transfer-1"
            or start["data"]["command"][-1] != patches.prompt(task)
        ):
            raise ValueError("transfer worker evidence mismatch")
        timeout = session.exit_code in (124, 137)
        expired |= timeout
        if (
            rec["timed_out"] is not timeout
            or not 0 <= rec["seconds"] <= limits["seconds"]
            or any(
                type(rec[k]) is not int or not 0 < rec[k] <= limits[k]
                for k in ("input", "output")
            )
            or (
                rec.get("estimated")
                and (
                    not timeout or any(rec[k] != limits[k] for k in ("input", "output"))
                )
            )
        ):
            raise ValueError("unsupported transfer budget")
        final = session.final
        ranking = (
            transfer.order(final["data"].get("text"))
            if final and session.exit_code == 0
            else None
        )
        if ranking != rec["order"]:
            raise ValueError("worker ranking mismatch")
        seen.add(rid)
        orders.append(ranking)
    selection = None if expired else transfer.select(task, orders, plan)
    valid = bool(transfer.combine(orders)) and not expired
    if (
        row["choice"] != selection
        or row["valid"] is not valid
        or row["timed_out"] is not expired
        or any(row[k] != v for k, v in patches.verify(task, selection).items())
    ):
        raise ValueError("transfer verifier mismatch")


def run(base, approval):
    manifest, tasks = open_once(base, approval)
    home = _folder(base)
    try:
        by_key = {t.job: t for t in tasks}
        with (home / "contract.md").open("x") as contract:
            contract.write(transfer_worker.INSTRUCTION)
        rows = []
        for index, (_project, job, worker, repeat, arm) in enumerate(
            transfer.schedule(tasks), 1
        ):
            entry = attempt(
                home, by_key[job], worker, repeat, arm, manifest["policies"][arm]
            )
            capture.lock(home / f"attempt-{index:04d}.json", entry)
            rows.append(entry)
            print(f"{index}/1080 recorded", flush=True)
        # No re-opening or regeneration. Reconcile persisted evidence while the
        # evaluator still holds its original task objects.
        schedule = transfer.schedule(tasks)
        if audit.load(home / "schedule.json") != [list(s) for s in schedule]:
            raise ValueError("transfer schedule changed during collection")
        if len(list(home.glob("attempt-*.json"))) != len(schedule):
            raise ValueError("unexpected attempt files")
        ids = set()
        for index, scheduled in enumerate(schedule, 1):
            _, job, _, _, arm = scheduled
            recorded = audit.load(home / f"attempt-{index:04d}.json")
            if recorded != rows[index - 1]:
                raise ValueError("transfer record changed during collection")
            verify_entry(
                home, scheduled, by_key[job], manifest["policies"][arm], recorded, ids
            )
        if len(ids) != 1296 or len(list((home / "events").glob("*.jsonl"))) != len(ids):
            raise ValueError("duplicate or missing worker sessions")
        metrics = transfer.summarize(rows)
        result = {
            "status": "complete",
            "final": True,
            "verified_sample_count": len(ids),
            "sha256": approval,
            "attempts_sha256": planted.digest(rows),
            "review_minutes": manifest["review_minutes"],
            "rejected": {a: manifest["policies"][a]["rejected"] for a in transfer.ARMS},
            "estimated_timeouts": sum(
                s.get("estimated", False) for r in rows for s in r["samples"]
            ),
            **metrics,
        }
        capture.lock(home / "completion.json", result)
        return result
    except BaseException as exc:
        capture.lock(
            home / "aborted.json",
            {
                "status": "aborted",
                "error_type": type(exc).__name__,
                "time": time.time(),
            },
        )
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("rehearse")
    sub.add_parser("freeze").add_argument("--review-minutes", type=float, required=True)
    sub.add_parser("run").add_argument("--approved-sha256", required=True)
    args = parser.parse_args()
    base = Path(os.environ.get("FAULT_LEDGER_HOME", Path.home() / ".fault-ledger"))
    os.umask(0o077)
    if args.mode == "freeze":
        report = freeze(base, args.review_minutes)
    elif args.mode == "run":
        report = run(base, args.approved_sha256)
    else:
        report = transfer.rehearsal()
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
