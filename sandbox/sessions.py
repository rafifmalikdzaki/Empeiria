"""Capture sandbox evidence in its own ledger, without draft text or guest logs."""

import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from dataclasses import asdict
from pathlib import Path

from faultbook import runs, store
from faultbook.inputs import parse

from . import catalog, isolation, reports, scratch, verifier

_RUNNER = """import sys
sys.path.insert(0,sys.argv[1])
from sandbox.verifier import main
sys.exit(main())
"""
_STATUS = {0: "ok", 1: "error", None: "unknown"}
_PASSED = {"ok": True, "error": False, "unknown": None}


def _agent(case):
    return "sandbox-" + case.id


def _evaluate(payload):
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            _RUNNER,
            str(Path(__file__).absolute().parents[1]),
        ],
        cwd="/",
        env=isolation.ENV,
        input=json.dumps(payload, ensure_ascii=False).encode(),
        capture_output=True,
        check=False,
        timeout=18,
    )
    response = parse(result.stdout)
    code = result.returncode
    if verifier.outcome([c["passed"] for c in response["checks"]]) != code:
        raise ValueError("inconsistent verifier output")
    return code, response


def _record(case, payload):
    rid = uuid.uuid4().hex
    agent = _agent(case)

    def append(kind, status="unknown", **fields):
        row = store.event(agent, rid, kind, status, data=fields)
        # Never join sandbox evidence to an enclosing recording or study.
        row.update(wrapper_run_id=None, harness_version="sandbox/1")
        store.append(row)
        return row["event_id"]

    extra = {}
    if case.id == "scratch":
        tests = scratch.probes(payload["tests"])
        encoded = json.dumps(
            tests, ensure_ascii=False, sort_keys=True, allow_nan=False
        ).encode()
        extra = {
            "test_count": len(tests),
            "tests_sha256": hashlib.sha256(encoded).hexdigest(),
        }
    append(
        "run_start",
        command=["sandbox", case.id],
        project="Empeiria sandbox",
        source_sha256=hashlib.sha256(payload["source"].encode()).hexdigest(),
        worker_exit=payload.get("exit_code"),
        image=isolation.IMAGE if case.language == "python" else None,
        case=case.id,
        synthetic=case.id != "scratch",
        **extra,
    )
    evidence = [
        append("output", text=event, stream="fixture", fixture_event=i)
        for i, event in enumerate(case.events, 1)
    ]
    start = time.monotonic()
    try:
        code, result = _evaluate(payload)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        code = None
        result = {
            "checks": [],
            "process_exit": None,
            "note": "The verifier could not return a complete result.",
        }
    elapsed = round(1000 * (time.monotonic() - start))
    for position, check in enumerate(result["checks"]):
        index = check["event"]
        status = {True: "ok", False: "error", None: "unknown"}[check["passed"]]
        append(
            "check",
            status,
            name=check["name"],
            text=f"{check['name']} · {check['detail']}",
            **(
                {"input": case.probes[position][1]}
                if case.probes and case.id != "scratch"
                else {}
            ),
            evidence=evidence[index - 1] if index else None,
            fixture_event=index,
        )
    final = code if code in (0, 1) else None
    append(
        "run_end",
        _STATUS[final],
        verifier_exit=code,
        process_exit=result["process_exit"],
        duration_ms=elapsed,
        note=result["note"],
        **(
            {"exit_code": final}
            if final is not None
            else {"boundary": "No verified outcome"}
        ),
    )
    recorded = summary(case, runs.read(rid, agent))
    # Private return values are visible only in the immediate response to this window.
    if (
        case.id == "scratch"
        and result.get("returns")
        and recorded["outcome"] != "unknown"
    ):
        recorded["returns"] = result["returns"]
    return recorded


def _matches_case(case, rows, total):
    fixtures = rows[1 : 1 + len(case.events)]
    checks = rows[1 + len(case.events) : -1]
    for i, (row, text) in enumerate(zip(fixtures, case.events), 1):
        data = row["data"]
        if data.get("text") != text or data.get("fixture_event") != i:
            return False
    if case.id == "scratch":
        names = [f"Test {i + 1}" for i in range(total)]
    elif case.language == "python":
        names = [probe[0] for probe in case.probes]
    else:
        names = ["Exit only", "Nonempty report", "Cited evidence", "Case coverage"]
    for row, name in zip(checks, names):
        data = row["data"]
        if data.get("name") != name:
            return False
        index = data.get("fixture_event")
        if index is not None and (
            type(index) is not int or not 1 <= index <= len(fixtures)
        ):
            return False
        if data.get("evidence") != (fixtures[index - 1]["event_id"] if index else None):
            return False
    return True


def summary(case, run):
    """Reconcile the terminal exit with persisted checks on every history read."""
    start = run.rows[0]["data"]
    end = run.rows[-1]["data"]
    items = []
    for row in run.rows:
        if row["kind"] != "check":
            continue
        data = row["data"]
        items.append(
            {
                "event_id": row["event_id"],
                "name": data.get("name"),
                "detail": str(data.get("text", "")).removeprefix(
                    f"{data.get('name')} · "
                ),
                "passed": _PASSED[row["status"]],
                "event": data.get("fixture_event"),
            }
        )
    total = len(case.probes) or 4
    if case.id == "scratch":
        value = start.get("test_count")
        total = value if type(value) is int and 1 <= value <= scratch.LIMIT else 0
    expected = verifier.outcome([item["passed"] for item in items])
    process = (
        start.get("worker_exit") if case.language == "json" else end.get("process_exit")
    )
    consistent = (
        total > 0
        and not run.incomplete
        and [row["kind"] for row in run.rows]
        == [
            "run_start",
            *(["output"] * len(case.events)),
            *(["check"] * total),
            "run_end",
        ]
        and start.get("case") == case.id
        and _matches_case(case, run.rows, total)
        and type(end.get("verifier_exit")) is int
        and end["verifier_exit"] == expected
        and run.exit_code == (None if expected == 2 else expected)
        and run.rows[-1]["status"] == _STATUS[run.exit_code]
        and (expected != 0 or (type(process) is int and process == 0))
    )
    code = run.exit_code if consistent else None
    note = end.get("note") or ""
    if not consistent:
        note = note or "The recording is incomplete or inconsistent."
    return {
        "run_id": run.run_id,
        "agent": run.agent,
        "case": case.id,
        "source_sha256": start.get("source_sha256"),
        "tests_sha256": start.get("tests_sha256"),
        "time": run.rows[0]["time"],
        "worker_exit": start.get("worker_exit"),
        "process_exit": end.get("process_exit"),
        "exit_code": code,
        "duration_ms": end.get("duration_ms"),
        "incomplete": not consistent,
        "outcome": {0: "passed", 1: "failed", None: "unknown"}[code],
        "note": note,
        "checks": items if consistent else [],
        "passed": sum(i["passed"] is True for i in items) if consistent else 0,
        "total": total,
    }


def _history(case):
    entries = [
        (r["run_id"], r["agent"]) for r in runs.catalog() if r["agent"] == _agent(case)
    ][:25]
    if not entries:
        return []
    return [summary(case, run) for run in runs.read_many(entries)]


def dispatch(req):
    action = req["op"]
    given = set(req) - {"op", "scope"}
    if action == "sandbox_load" and given == {"spec"}:
        return scratch.load_spec(req["spec"])
    if action == "sandbox_cases" and not given:
        return {
            "cases": [asdict(case) for case in catalog.CASES.values()],
            "image": isolation.IMAGE,
        }
    key = req.get("case")
    if not isinstance(key, str) or key not in catalog.CASES:
        raise ValueError("unknown exercise")
    case = catalog.CASES[key]
    if action == "sandbox_preview" and case.language == "json" and given == {"case"}:
        return [asdict(c) for c in reports.evaluate(case, case.starter, 0)]
    if action == "sandbox_history" and given == {"case"}:
        return _history(case)
    if (
        action == "sandbox_report"
        and case.language == "json"
        and given == {"case", "source", "exit_code"}
    ):
        code = req["exit_code"]
        if code is not None and (type(code) is not int or code not in (0, 1)):
            raise ValueError("invalid worker exit")
    elif (
        action != "sandbox_python"
        or case.language != "python"
        or given
        != ({"case", "source", "tests"} if case.id == "scratch" else {"case", "source"})
        or "EMPEIRIA_PREVIEW" in os.environ
    ):
        raise ValueError("unavailable sandbox operation")
    catalog.validate(req["source"])
    if case.id == "scratch":
        scratch.probes(req["tests"])
    with (
        store.directory(area="review", create=True) as directory,
        store.record_file(directory, "sandbox.lock", append=True) as lock,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _record(case, {k: req[k] for k in given})
