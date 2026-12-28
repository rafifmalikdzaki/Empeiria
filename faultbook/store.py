"""Private, append-only fault-event/1 files on local POSIX filesystems."""

import fcntl
import hashlib
import json
import os
import stat
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from .redact import clean, text

KINDS = {
    "run_start",
    "run_end",
    "message",
    "tool_result",
    "check",
    "file_change",
    "issue_reported",
    "output",
}
STATUSES = {"ok", "error", "unknown"}
CAPTURES = {"wrapper", "hook", "event", "import"}


def identity(value):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError("invalid identifier")
    # Distinct redacted identities must not end up in one run.
    safe = text(value)
    if safe != value:
        digest = hashlib.sha256(value.encode()).hexdigest()[:16]
        return f"redacted-{digest}"
    return value


def event(
    agent, run_id, kind, status="unknown", capture="event", *, data=None, when=None
):
    if kind not in KINDS or status not in STATUSES or capture not in CAPTURES:
        raise ValueError("invalid event fields")
    if data is not None and not isinstance(data, dict):
        raise ValueError("expected an object")
    parent = os.environ.get("FAULT_RUN_ID")
    return {
        "schema": "fault-event/1",
        "event_id": uuid.uuid4().hex,
        "time": time.time() if when is None else when,
        "run_id": identity(run_id),
        "agent": identity(agent),
        "capture": capture,
        "wrapper_run_id": identity(parent) if parent else None,
        "harness_version": text(os.environ.get("HARNESS_VERSION", "unset")),
        "kind": kind,
        "status": status,
        "data": clean(data or {}),
    }


def filename(agent, run_id):
    return hashlib.sha256(f"{agent}\0{run_id}".encode()).hexdigest()[:24] + ".jsonl"


@contextmanager
def directory(create=False, *, area="events", base=None):
    """Walk from the root using directory descriptors. Never follow a link."""
    if base is None:
        base = os.environ.get("FAULT_LEDGER_HOME")
    if base == "":
        raise ValueError("empty ledger path")
    home = Path(base) if base else Path.home() / ".fault-ledger"
    if ".." in home.parts:
        raise ValueError("ambiguous ledger path")
    if area not in {"events", "review", "study", "index"}:
        raise ValueError("invalid ledger area")
    path = home.absolute() / area
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
    fd = os.open(path.anchor, flags)
    try:
        for component in path.parts[1:]:
            if create:
                try:
                    os.mkdir(component, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o022:
            raise PermissionError("unsafe events directory")
        yield fd
    finally:
        os.close(fd)


@contextmanager
def record_file(folder, name, *, append=False):
    if name in {"", ".", ".."} or "/" in name or "\\" in name or "\0" in name:
        raise ValueError("invalid ledger filename")
    flags = os.O_NONBLOCK | os.O_NOFOLLOW
    flags |= os.O_RDWR | os.O_APPEND | os.O_CREAT if append else os.O_RDONLY
    fd = os.open(name, flags, 0o600, dir_fd=folder)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
            or info.st_mode & 0o077
        ):
            raise PermissionError("unsafe event file")
        yield fd
    finally:
        os.close(fd)


def append(row):
    payload = (json.dumps(row, allow_nan=False, ensure_ascii=True) + "\n").encode(
        "ascii"
    )
    with (
        directory(create=True) as folder,
        record_file(folder, filename(row["agent"], row["run_id"]), append=True) as fd,
    ):
        # A single short write must never splice two writers' JSON records.
        deadline = time.monotonic() + 0.5
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.002)
        # Isolate an interrupted prior write without discarding evidence.
        size = os.fstat(fd).st_size
        if size and os.pread(fd, 1, size - 1) != b"\n":
            payload = b"\n" + payload
        remaining = memoryview(payload)
        while remaining:
            written = os.write(fd, remaining)
            if not written:
                raise OSError("short ledger write")
            remaining = remaining[written:]


def write(agent, run_id, kind, status="unknown", capture="event", **data):
    append(event(agent, run_id, kind, status, capture, data=data))
