"""Small append-only collections with serialized version allocation."""

import fcntl
import json
import os
import re
import time

from faultbook import store
from faultbook.inputs import parse
from faultbook.redact import clean


def _name(table):
    if table not in {
        "labels",
        "review_batches",
        "decisions",
        "faults",
        "groups",
        "replays",
        "edits",
        "answers",
        "reviews",
        "cases",
        "releases",
        "projects",
        "project_members",
        "project_studies",
        "sections",
        "teacher_settings",
    }:
        raise ValueError("unknown collection")
    return table + ".jsonl"


def _read(fd):
    os.lseek(fd, 0, os.SEEK_SET)
    with os.fdopen(fd, "rb", closefd=False) as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                raise ValueError("interrupted journal write")
            row = parse(line)
            if not isinstance(row, dict):
                raise TypeError("invalid journal")
            yield row


def rows(table):
    name = _name(table)
    try:
        with (
            store.directory(area="review") as folder,
            store.record_file(folder, name) as fd,
        ):
            fcntl.flock(fd, fcntl.LOCK_SH)
            return list(_read(fd))
    except FileNotFoundError:
        return []


def latest(table):
    return list({r["record_id"]: r for r in rows(table)}.values())


def add(table, key, fields, *, expected=None):
    name = _name(table)
    if not re.fullmatch(r"[\w.-]{1,128}", key):
        raise ValueError("bad record ID")
    with (
        store.directory(create=True, area="review") as folder,
        store.record_file(folder, name, append=True) as fd,
    ):
        fcntl.flock(fd, fcntl.LOCK_EX)
        previous = None
        for item in _read(fd):
            if item["record_id"] == key:
                previous = item
        old = previous["version"] if previous else 0
        if expected is not None and old != expected:
            raise ValueError("stale version")
        row = dict(
            clean(fields),
            record_id=key,
            version=old + 1,
            supersedes=f"{key}@{old}" if old else None,
            recorded_at=time.time(),
        )
        raw = memoryview((json.dumps(row, allow_nan=False) + "\n").encode("ascii"))
        while raw:
            size = os.write(fd, raw)
            if not size:
                raise OSError("short write")
            raw = raw[size:]
        os.fsync(fd)
        return row
