"""Recreate a registered Python checkpoint in a fresh, networkless container."""

import hashlib
import json
import math
import re
import subprocess
import time
import uuid

from faultbook import runs, store
from ledger import journal, labels, library

from .examples import CASES


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def resolve_image():
    result = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", "python:3.12-slim"],
        timeout=10,
        check=True,
        capture_output=True,
        text=True,
    )
    image = result.stdout.strip()
    container_command(image)
    return image


def manifest(case, image):
    return {
        "image": image,
        "environment": {"network": "none", "user": "65534:65534"},
        "interpreter": "CPython 3.12 from pinned image",
        "input_hash": _hash(case.probes),
        "checkpoint": {
            "before": _hash(case.working),
            "after": _hash(case.broken),
            "fixed": _hash(case.working),
        },
        "model": None,
        "worker": "deterministic Python function",
        "source_hash": _hash(case),
    }


def container_command(image):
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError("local image digest required")
    return [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=48",
        "--cpus=0.5",
        "--memory=128m",
        "--user=65534:65534",
        "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=8m",
        "--entrypoint=/usr/local/bin/python3",
        image,
        "-I",
        "-B",
        "-c",
    ]


def execute(image, case, phase, index=0):
    # Neither the source nor the expected values can come from trace text.
    if (
        case not in CASES.values()
        or phase not in ("before", "after", "fixed")
        or index not in range(3)
    ):
        raise ValueError("unregistered probe")
    args, expected = case.probes[index]
    source = case.broken if phase == "after" else case.working
    code = "import json\n" + source + "\nprint(json.dumps(pick(*" + repr(args) + ")))"
    proc = subprocess.run(
        [*container_command(image), code],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=20,
        check=False,
    )
    if proc.returncode:
        raise OSError("container or program failed to execute")
    try:
        actual = json.loads(proc.stdout)
    except ValueError as exc:
        raise OSError("unreadable output") from exc
    # The verifier stays on the host. The task only sees its input.
    return {
        "exit_code": 0 if actual == expected and type(actual) is type(expected) else 1,
        "process_exit": proc.returncode,
        "output": f"pick{tuple(args)!r} returned {actual!r}, expected {expected!r}",
    }


def rate(values):
    if not values or not all(type(x) is bool for x in values):
        raise ValueError("missing results")
    n = len(values)
    p = sum(values) / n
    z = 1.95996398454
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return {
        "passed": sum(values),
        "attempts": n,
        "rate": p,
        "interval": [max(0, mid - spread), min(1, mid + spread)],
    }


def compare(before, after, fixed):
    if len(before) < 3 or len(before) != len(after) or len(after) != len(fixed):
        raise ValueError("unpaired repeats")
    return {
        "before": rate(before),
        "after": rate(after),
        "fixed": rate(fixed),
        "supported": all(before) and not any(after) and all(fixed),
    }


def inspect(fault_id):
    row = library.get(fault_id)
    prior = [r for r in journal.latest("replays") if r["fault_id"] == fault_id]
    if prior:
        return prior[-1]
    run = runs.read(row["run"]["session_id"], row["run"]["agent"])
    saved = run.rows[0]["data"].get("checkpoint")
    saved = saved if isinstance(saved, dict) else {}
    absent = [
        k
        for k in (
            "image",
            "environment",
            "input_hash",
            "checkpoint",
            "interpreter",
            "worker",
        )
        if not saved.get(k)
    ]
    return {
        "status": "not replayable",
        "missing": absent or ["registered checkpoint executor"],
        "supported": False,
    }


def practice(name, repeats=3):
    if name not in CASES or type(repeats) is not int or not 3 <= repeats <= 10:
        raise ValueError("unknown case or repeat count")
    case = CASES[name]
    try:
        image = resolve_image()
        config = manifest(case, image)
        attempts = []
        for i in range(repeats):
            for phase in ("before", "after", "fixed"):
                result = execute(image, case, phase)
                if result["exit_code"] not in (0, 1):
                    raise OSError("unknown outcome")
                attempts.append(
                    {"repeat": i + 1, "phase": phase, "time": time.time(), **result}
                )
    except (OSError, subprocess.SubprocessError):
        return {
            "status": "not replayable",
            "supported": False,
            "missing": ["pinned container or verifier output"],
        }

    rid = uuid.uuid4().hex
    first_failure = next(
        (r for r in attempts if r["phase"] == "after" and r["exit_code"] == 1), None
    )
    if not first_failure:
        return {"status": "not reproduced", "supported": False, "trials": attempts}

    def emit(kind, status, when, **kwargs):
        row = store.event("practice", rid, kind, status, data=kwargs, when=when)
        store.append(row)
        return row["event_id"]

    emit(
        "run_start",
        "unknown",
        attempts[0]["time"],
        project="Practice lab",
        task=case.task,
        checkpoint=config,
        example=name,
    )
    for trial in attempts:
        code = trial["exit_code"]
        trial["event_id"] = emit(
            "check",
            "ok" if code == 0 else "error",
            trial["time"],
            name="independent verifier",
            text=trial["output"],
            **{k: v for k, v in trial.items() if k not in ("time", "output")},
        )
    emit(
        "run_end",
        "error",
        time.time(),
        exit_code=first_failure["exit_code"],
        scope="suspected step",
    )
    run = runs.read(rid, "practice")
    refs = labels.evidence(run, [first_failure["event_id"]])
    item = labels.fault(
        run,
        "new",
        refs,
        case.title + " failed the reference check",
        "verification",
        None,
        ["replay"],
    )
    initial = library.record(run, item)
    key = initial["fault_id"]
    comparisons = compare(
        *[
            [r["exit_code"] == 0 for r in attempts if r["phase"] == phase]
            for phase in ("before", "after", "fixed")
        ]
    )
    report = journal.add(
        "replays",
        key,
        {
            "fault_id": key,
            "case": name,
            "run_id": rid,
            "manifest": config,
            "trials": attempts,
            **comparisons,
            "status": "fix verified" if comparisons["supported"] else "inconclusive",
        },
    )
    if report["supported"]:
        reproduced = journal.add(
            "faults",
            key,
            {
                **initial,
                "status": "reproduced",
                "cause": {
                    "hypothesis": case.cause,
                    "confidence": "supported for this input",
                    "tested_by_replay": True,
                },
            },
            expected=1,
        )
        journal.add(
            "faults",
            key,
            {**reproduced, "working_fix": case.working, "status": "fix verified"},
            expected=2,
        )
    return report
