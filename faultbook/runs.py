"""Join stored streams without giving any trace control over the filesystem."""

import re
from dataclasses import dataclass

from adapters import profile_for, project, visibility

from . import store, timeline
from .redact import clean

_WARN = re.compile(r"(?i)^(?:\d{4}-\d\d-\d\dT\S+\s+)?warn(?:ing)?\b")
_ERROR = re.compile(r"(?i)^(?:\d{4}-\d\d-\d\dT\S+\s+)?(?:error|fatal)\b")


def catalog():
    try:
        with store.directory() as folder:
            return [
                clean(
                    {
                        "agent": e.agent,
                        "run_id": e.run_id,
                        "capture": e.capture,
                        "modified": e.modified / 1e9,
                    }
                )
                for e in sorted(timeline._entries(folder), reverse=True)
            ]
    except FileNotFoundError:
        return []


def read(run_id, agent=None):
    return next(read_many([(run_id, agent)]))


def read_many(requests):
    """Join each selected session in input order with one catalog scan."""
    with store.directory() as folder:
        entries = list(timeline._entries(folder))
        by_id = {}
        for entry in entries:
            by_id.setdefault(entry.run_id, []).append(entry)
        targets = []
        for run_id, agent in requests:
            found = [
                e for e in by_id.get(run_id, ()) if agent is None or e.agent == agent
            ]
            if len(found) != 1:
                raise ValueError("missing or ambiguous run")
            targets.append(found[0])
        wrappers = {e.run_id for e in targets if e.capture == "wrapper"}
        index = {}
        if len(wrappers) > 1:
            index = timeline.index_links(folder, entries, wrappers)
            position = {entry: i for i, entry in enumerate(entries)}
        for target in targets:
            if target.capture != "wrapper":
                rows, damaged = timeline.collect(folder, [target], target)
            elif index:
                linked = index[target.run_id]
                # Keep file enumeration order for equal timestamps.
                sources = sorted([target, *linked], key=position.__getitem__)
                rows, damaged = timeline.collect(folder, sources, target, linked)
            else:
                rows, damaged = timeline.collect(folder, entries, target)
            if len({r["event_id"] for r in rows}) != len(rows):
                raise ValueError("duplicate event identifier")
            yield Run(
                target.run_id,
                target.agent,
                target.capture,
                clean(rows, truncate=False),
                damaged,
            )


def level(row):
    data = row["data"]
    msg = str(data.get("text", "")).strip()
    if row["status"] == "error" or data.get("severity") == "error" or _ERROR.match(msg):
        return "error"
    if data.get("severity") == "warning" or _WARN.match(msg):
        return "warning"
    return "ok" if row["status"] == "ok" else "info"


def describe(row):
    return timeline._safe(timeline._summary(row, row["data"]))


@dataclass
class Run:
    run_id: str
    agent: str
    capture: str
    rows: list
    damaged: bool = False

    @property
    def exit_code(self):
        for row in reversed(self.rows):
            if (
                row["kind"] == "run_end"
                and row["capture"] == self.capture
                and row["run_id"] == self.run_id
                and row["agent"] == self.agent
            ):
                code = row["data"].get("exit_code")
                if row["capture"] not in {"hook", "import"} and type(code) is int:
                    return code
                break
        return None

    @property
    def outcome(self):
        code = self.exit_code
        return "unknown" if code is None else "failed" if code else "passed"

    @property
    def facts(self):
        return project(self.rows)

    @property
    def incomplete(self):
        return (
            self.damaged
            or (self.capture == "wrapper" and self.exit_code is None)
            or any(
                r["data"].get("failed_writes") or r["data"].get("dropped_bytes")
                for r in self.rows
            )
        )

    @property
    def visibility(self):
        direct = self.capture in {"hook", "event"} or any(
            r["capture"] == "hook" for r in self.rows
        )
        seen = visibility(profile_for(self.rows)) if direct else {}
        facts = self.facts
        tools = [r for r in facts if r["kind"] == "tool_result"]
        checks = [r for r in facts if r["kind"] == "check"]
        edits = [r for r in facts if r["kind"] == "file_change"]
        tool_errors = any(r["status"] != "unknown" for r in tools) or seen.get(
            "tool_errors", False
        )
        known = [r for r in checks if r["status"] != "unknown"]
        # A path alone cannot tell us how tests changed. Likewise a check with
        # unknown status after the latest edit is not evidence of a missing pass.
        uncertain = passed = False
        for r in facts:
            if r["kind"] == "file_change":
                uncertain = passed = False
            if r["kind"] == "check":
                uncertain |= r["status"] == "unknown"
                passed |= r["status"] == "ok"
        return {
            **seen,
            "tool_calls": bool(tools) or seen.get("tool_calls", False),
            "tool_arguments": any(
                r["data"].get("name") and r["data"].get("arguments") is not None
                for r in tools
            ),
            "tool_errors": tool_errors,
            "file_changes": bool(edits) or seen.get("file_changes", False),
            "test_changes": any(
                bool(r["data"].get("diff"))
                or (r["data"].get("deleted") is True and bool(r["data"].get("path")))
                for r in edits
            ),
            "final_message": bool(self.final),
            "checks": bool(known),
            "named_checks": any(r["data"].get("name") for r in known),
            "verified_status": bool(known) and (passed or not uncertain),
            "outcomes": bool(known) or tool_errors,
            "run_end": self.exit_code is not None,
            "complete": not self.incomplete,
        }

    @property
    def final(self):
        return next(
            (
                r
                for r in reversed(self.facts)
                if r["kind"] == "message" and r["data"].get("role") == "final"
            ),
            None,
        )

    def view(self):
        grouped = {}
        for fact in self.facts:
            grouped.setdefault(fact["event_id"], []).append(fact)
        events = []
        for i, raw in enumerate(self.rows, 1):
            parts = grouped[raw["event_id"]]
            part = max(
                parts,
                key=lambda r: {"error": 3, "warning": 2, "ok": 1, "info": 0}[level(r)],
            )
            value = dict(
                raw,
                number=i,
                summary=describe(part),
                level=level(part),
                type=part["kind"],
                stream=raw["data"].get("stream"),
                role=part["data"].get("role"),
            )
            source = raw["data"].get("source")
            if raw["capture"] == "import" and (
                not isinstance(source, dict) or not source.get("timestamp")
            ):
                value["time"] = None
            events.append(value)
        final = self.final
        return {
            "run_id": self.run_id,
            "agent": self.agent,
            "capture": self.capture,
            "outcome": self.outcome,
            "exit_code": self.exit_code,
            "incomplete": self.incomplete,
            "visibility": self.visibility,
            "events": events,
            "answer": final["data"].get("text") if final else None,
            "answer_id": final["event_id"] if final else None,
        }
