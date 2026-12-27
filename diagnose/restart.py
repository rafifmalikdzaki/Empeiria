"""Operator-authorized restarts of image-contained workers from pinned JSON state.

Neither the trace nor a manifest can specify host commands, paths, mounts or
arguments. Only an operator-supplied file matching both pins is executed.
"""

import hashlib
import json
import os
import re
import selectors
import stat
import subprocess
import time
import uuid

from faultbook import runs, store
from faultbook.inputs import parse
from faultbook.redact import clean
from ledger import journal, library

from . import replay

PHASES = ("before", "after", "fixed")
ENVIRONMENT = {
    "network": "none",
    "user": "65534:65534",
    "root": "read-only",
    "memory": "1g",
    "cpus": 1,
}
LIMIT = 256 * 1024


def _encode(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _load(path):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
            or info.st_mode & 0o077
        ):
            raise PermissionError("a private, owner-only manifest is required")
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("manifest too large")
    data = parse(raw)
    if (
        not isinstance(data, dict)
        or set(data)
        != {
            "format",
            "image",
            "model",
            "worker",
            "interpreter",
            "input",
            "states",
            "expected",
            "repeats",
        }
        or data["format"] != "empeiria-restart/1"
        or any(
            not isinstance(data[k], str) or not data[k].strip() or len(data[k]) > 150
            for k in ("image", "worker", "model", "interpreter")
        )
        or not isinstance(data["states"], dict)
        or set(data["states"]) != set(PHASES)
        or any(not isinstance(x, dict) or not x for x in data["states"].values())
        or type(data["repeats"]) is not int
        or not 3 <= data["repeats"] <= 10
        or not isinstance(data["input"], dict)
        or data["expected"] is None
        or clean(data, truncate=False) != data
    ):
        raise ValueError("invalid restart manifest")
    command(data["image"])
    descriptor = {
        **{
            k: data[k]
            for k in ("format", "image", "model", "worker", "interpreter", "repeats")
        },
        "environment": ENVIRONMENT,
        "manifest_sha256": _digest(raw),
        "input_hash": _digest(_encode(data["input"])),
        "checkpoint": {p: _digest(_encode(data["states"][p])) for p in PHASES},
    }
    return data, descriptor


def pin(path):
    return _load(path)[1]


def command(image):
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError("pin a local image digest")
    return [
        "docker",
        "run",
        "--rm",
        "--interactive",
        "--pull=never",
        "--network=none",
        "--log-driver=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=96",
        "--cpus=1",
        "--memory=1g",
        "--user=65534:65534",
        "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=64m",
        "--entrypoint=/usr/bin/timeout",
        image,
        "--kill-after=2s",
        "17s",
        "/opt/empeiria/restart",
    ]


def _invoke(cmd, payload):
    # Read a bounded amount and enforce a host deadline even if the CLI stalls.
    with subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as proc:
        end = time.monotonic() + 24
        parts = bytearray()
        pending = memoryview(payload)
        try:
            with selectors.DefaultSelector() as watch:
                watch.register(proc.stdin, selectors.EVENT_WRITE)
                watch.register(proc.stdout, selectors.EVENT_READ)
                while watch.get_map():
                    ready = watch.select(max(0, end - time.monotonic()))
                    if not ready or time.monotonic() > end:
                        raise TimeoutError("worker could not restart")
                    for key, _ in ready:
                        if key.fileobj is proc.stdin:
                            count = os.write(key.fd, pending[:4096])
                            if count <= 0:
                                raise OSError("worker input not consumed")
                            pending = pending[count:]
                            if not pending:
                                watch.unregister(proc.stdin)
                                proc.stdin.close()
                        else:
                            block = os.read(key.fd, 16384)
                            if not block:
                                watch.unregister(proc.stdout)
                            parts.extend(block)
                            if len(parts) > LIMIT:
                                raise OSError("worker output too large")
            return proc.wait(timeout=max(0, end - time.monotonic())), bytes(parts)
        finally:
            if proc.poll() is None:
                proc.kill()


def _one(config, phase):
    payload = _encode({"input": config["input"], "state": config["states"][phase]})
    code, output = _invoke(command(config["image"]), payload)
    if code < 0 or code in (124, 125, 126, 127, 137, 143):
        raise OSError("container or restart infrastructure unavailable")
    # A valid result on stdout and a successful process are both required.
    try:
        matches = _encode(parse(output)) == _encode(config["expected"])
    except (ValueError, TypeError, RecursionError):
        matches = False
    return {
        "exit_code": int(code != 0 or not matches),
        "process_exit": code,
        "output_sha256": _digest(output),
    }


def _missing(reason):
    return {"status": "not replayable", "supported": False, "missing": [reason]}


def resume(key, event_id, path, approved_digest):
    item = library.get(key)
    if item["status"] == "retired":
        raise ValueError("retired fault")
    source = runs.read(item["run"]["session_id"], item["run"]["agent"])
    point = next(
        (i for i, e in enumerate(source.rows) if e["event_id"] == event_id), None
    )
    if (
        source.incomplete
        or point is None
        or point + 1 > min(r["event"] for r in item["evidence"])
    ):
        return _missing("complete session and selected checkpoint before the symptom")
    try:
        config, descriptor = _load(path)
    except (OSError, ValueError, TypeError, RecursionError):
        return _missing("valid private restart manifest")
    if (
        approved_digest != descriptor["manifest_sha256"]
        or source.rows[point]["data"].get("checkpoint") != descriptor
    ):
        return _missing("matching manifest hash and recorded checkpoint")
    rid = uuid.uuid4().hex

    def emit(kind, status, **data):
        event = store.event("restart", rid, kind, status, data=data)
        store.append(event)
        return event["event_id"]

    emit(
        "run_start",
        "unknown",
        source_event_id=event_id,
        source_run=source.run_id,
        checkpoint=descriptor,
    )
    trials = []
    error = None
    for i in range(config["repeats"]):
        for phase in PHASES:
            try:
                trial = _one(config, phase)
            except (OSError, subprocess.SubprocessError):
                error = _missing(
                    "working image, checkpoint entrypoint and bounded output"
                )
                break
            trial.update(repeat=i + 1, phase=phase)
            trial["event_id"] = emit(
                "check",
                "ok" if not trial["exit_code"] else "error",
                name="external output verifier",
                **trial,
            )
            trials.append(trial)
        if error:
            break
    if error:
        result = error
        emit("run_end", "unknown", reason="incomplete restart")
    else:
        result = replay.compare(
            *[[r["exit_code"] == 0 for r in trials if r["phase"] == p] for p in PHASES]
        )
        result["status"] = "reproduced" if result["supported"] else "inconclusive"
        emit("run_end", "ok", exit_code=0, scope="restart controller")
    report = journal.add(
        "replays",
        key,
        {
            "fault_id": key,
            "case": None,
            "manifest": descriptor,
            "source_event_id": event_id,
            "source_run": source.run_id,
            "run_id": rid,
            "trials": trials,
            **result,
        },
    )
    if report["supported"] and item["status"] == "hypothesis":
        journal.add(
            "faults",
            key,
            {
                **item,
                "status": "reproduced",
                "replay_id": rid,
                "cause": {
                    "hypothesis": "Switching from the pinned before state to the after state broke the external check for this input.",
                    "confidence": "supported for these checkpoints only",
                    "tested_by_replay": True,
                },
            },
            expected=item["version"],
        )
    return report
