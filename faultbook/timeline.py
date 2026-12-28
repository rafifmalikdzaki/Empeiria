"""Read-only, terminal-safe timelines for fault-event/1."""

import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from typing import NamedTuple

from . import store
from .inputs import parse
from .redact import clean, text


class _Entry(NamedTuple):
    modified: int
    name: str
    agent: str
    run_id: str
    capture: str


def _safe(value):
    # Physical line boundaries belong only to the renderer. This also escapes
    # control codes, bidi overrides and literal ANSI/OSC terminal sequences.
    return "".join(
        c if c.isprintable() else ascii(c)[1:-1]
        for c in text(str(value), truncate=False)
    )


def _stamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S.%f"
    )[:-3]


def _read(folder, name):
    with (
        store.record_file(folder, name) as fd,
        os.fdopen(fd, "rb", closefd=False) as file,
    ):
        for raw in file:
            try:
                row = parse(raw)
                if (
                    row["schema"] != "fault-event/1"
                    or row["kind"] not in store.KINDS
                    or row["capture"] not in store.CAPTURES
                    or row["status"] not in store.STATUSES
                    or not isinstance(row["data"], dict)
                    or not all(
                        isinstance(row[k], str) and row[k]
                        for k in ("agent", "event_id", "run_id")
                    )
                    or store.filename(row["agent"], row["run_id"]) != name
                    or type(row["time"]) not in (int, float)
                ):
                    raise ValueError("invalid event")
                _stamp(row["time"])
            except (
                ValueError,
                TypeError,
                KeyError,
                OverflowError,
                OSError,
                RecursionError,
            ):
                yield None
            else:
                yield row


def heads(folder):
    """Read the first valid record once for session and project indexes."""
    for name in os.listdir(folder):
        if not re.fullmatch(r"[a-f0-9]{24}\.jsonl", name):
            continue
        try:
            info = os.stat(name, dir_fd=folder, follow_symlinks=False)
            for row in _read(folder, name):
                if row:
                    yield (
                        _Entry(
                            info.st_mtime_ns,
                            name,
                            row["agent"],
                            row["run_id"],
                            row["capture"],
                        ),
                        row,
                    )
                    break
        except OSError:
            # Entries not owned by the user, links, and special files are not traces.
            continue


def _entries(folder):
    for entry, _ in heads(folder):
        yield entry


def _compact(data):
    if isinstance(data, str):
        return data
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _git(data):
    if data.get("changes") is None:
        return ""
    commit = str(data.get("commit") or "no HEAD").strip()[:10]
    changes = "changes present" if data["changes"] else "clean"
    return f"  [git {commit}, {changes}]"


def _summary(row, data):
    kind = row["kind"]
    source = data.get("source")
    source = source if isinstance(source, dict) else {}
    if kind == "run_start":
        command = data.get("command")
        if isinstance(command, list):
            return shlex.join(str(a) for a in command) + _git(data)
        if source:
            return " ".join(
                str(source[k])
                for k in ("schema_version", "trajectory_id", "session_id")
                if source.get(k)
            )
    if kind == "run_end":
        if "exit_code" in data:
            summary = f"exit {data['exit_code']}" + _git(data)
            if "dropped_bytes" in data or "failed_writes" in data:
                summary += "  [incomplete capture]"
            return summary
        if "boundary" in data:
            return "  ".join(
                _compact(data[k]) for k in ("boundary", "status", "error") if k in data
            )
    if "native" in data:
        return _compact(data["native"])
    if kind == "tool_result" and "action_id" in data:
        parts = [str(data.get("name", "action")), f"({data['action_id']})"]
        parts.extend(
            _compact(data[k]) for k in ("error", "output", "arguments") if data.get(k)
        )
        return "  ".join(parts)
    if "text" in data:
        label = data.get("stream") or data.get("role")
        parts = [f"{label} | " if label else "", str(data["text"]).rstrip("\r\n")]
        if "error" in data:
            parts.append("  " + _compact(data["error"]))
        return "".join(parts)
    return _compact({k: v for k, v in data.items() if k != "source"})


def _render(target, rows, full):
    print(f"Empeiria / Faultbook    {_safe(target.agent)}    {_safe(target.run_id)}")
    print(
        f"{len(rows)} events    UTC"
        + ("" if full else "    --full shows complete records")
    )
    if target.capture == "wrapper" and not any(
        row["kind"] == "run_end" and row["capture"] == "wrapper" for row in rows
    ):
        print("Incomplete recording. No wrapper exit was observed. Outcome unknown.")
    print()
    print(f"{'Time':23}  {'Event':8}  {'Via':7}  {'Kind':14}  {'Status':7}  Evidence")
    for row in rows:
        data = clean(row["data"], truncate=False)
        source = data.get("source")
        stamp = _stamp(row["time"])
        if (
            row["capture"] == "import"
            and isinstance(source, dict)
            and not source.get("timestamp")
        ):
            stamp = "unknown"
        detail = _safe(_summary(row, data))
        if not full and len(detail) > 160:
            detail = detail[:157] + "..."
        print(
            f"{stamp:23}  {_safe(row['event_id'])[:8]:8}  {row['capture']:7}  "
            f"{row['kind']:14}  {row['status']:7}  {detail}"
        )
        if full:
            print(f"  {_safe(row['event_id'])}  {_safe(_compact(data))}")


def _show(folder, entries, args):
    choices = [
        e
        for e in entries
        if (args.agent is None or e.agent == args.agent)
        and (args.run_id is None or e.run_id == args.run_id)
    ]
    if args.list:
        if not choices:
            print("No runs recorded.")
        for entry in choices:
            print(f"{_safe(entry.run_id)}  {entry.capture:7}  {_safe(entry.agent)}")
        return 0
    if not choices:
        print("faultrec: run not found", file=sys.stderr)
        return 1
    if not args.latest and len(choices) > 1:
        print("faultrec: ambiguous run ID, use --agent NAME", file=sys.stderr)
        return 2
    target = choices[0]
    rows, damaged = collect(folder, entries, target)
    _render(target, rows, args.full)
    if damaged:
        print(
            "faultrec: incomplete timeline, skipped malformed records", file=sys.stderr
        )
        return 2
    return 0


def index_links(folder, entries, wrappers):
    """Group only rows linked to requested wrappers. Never cache between reads."""
    linked = {key: {} for key in wrappers}
    for entry in entries:
        if entry.capture not in {"hook", "event"}:
            continue
        for row in _read(folder, entry.name):
            parent = row.get("wrapper_run_id") if row else None
            if isinstance(parent, str) and parent in linked:
                linked[parent].setdefault(entry, []).append(row)
    return linked


def collect(folder, entries, target, linked=None):
    rows = []
    damaged = False
    for entry in entries:
        direct = entry.name == target.name
        if not direct and not (
            target.capture == "wrapper" and entry.capture in {"hook", "event"}
        ):
            continue
        stream = (
            _read(folder, entry.name) if direct or linked is None else linked[entry]
        )
        for row in stream:
            if row is None:
                damaged |= direct
            elif direct or row.get("wrapper_run_id") == target.run_id:
                rows.append(row)
    if target.capture != "import":
        # Preserve ATIF wire order when source clocks are missing or out of order.
        rows.sort(key=lambda r: r["time"])
    return rows, damaged


def timeline(args):
    try:
        with store.directory() as folder:
            return _show(folder, sorted(_entries(folder), reverse=True), args)
    except FileNotFoundError:
        return _show(None, [], args)
