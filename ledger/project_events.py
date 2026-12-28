"""Short, readable excerpts for project pages. Do not copy opaque tool payloads."""

import re
import shlex
from collections import defaultdict

from faultbook import runs
from faultbook.redact import text

from .labels import uid

_ROLES = ("user", "agent", "assistant", "final", "decision", "explanation", "rationale")
_PRIVATE = re.compile(
    r'(?i)<(?:think|analysis)>|"(?:reasoning|thinking|analysis|scratchpad|chain_of_thought|private_reasoning)"'
)
_RANK = {"error": 3, "warning": 2, "ok": 1, "info": 0}


def short(value, size=480):
    if not isinstance(value, str):
        return ""
    if _PRIVATE.search(value):
        return ""
    safe = " ".join(text(value).split())
    return safe if len(safe) <= size else safe[: size - 1] + "…"


def paths(data):
    for field in ("path", "paths", "changes"):
        values = data.get(field)
        for item in values if isinstance(values, list) else [values]:
            path = item.get("path") if isinstance(item, dict) else item
            if isinstance(path, str) and path.strip() and short(path):
                yield path


def excerpt(row):
    data = row["data"]
    kind = row["kind"]
    if kind == "message":
        if data.get("role") in _ROLES:
            return short(data.get("text")) or "Message recorded"
        return "Message metadata only"
    if kind == "run_start":
        cmd = data.get("command")
        if isinstance(cmd, list):
            return (
                short(shlex.join(a for a in cmd if isinstance(a, str)))
                or "Session started"
            )
        return short(data.get("title")) or "Session started"
    if kind == "run_end":
        code = data.get("exit_code")
        if type(code) is int and row["capture"] not in ("hook", "import"):
            return f"Exit code {code}"
        return "Session boundary · exit unknown"
    if kind == "file_change":
        return short(", ".join(paths(data))) or "File change recorded"
    if kind == "issue_reported":
        return short(data.get("what_happened")) or "Issue reported"
    if kind in {"tool_result", "check"}:
        name = short(data.get("name"), 110) or ("Check" if kind == "check" else "Tool")
        detail = next(
            (
                short(data.get(k))
                for k in ("error", "output", "text")
                if short(data.get(k))
            ),
            "",
        )
        return short(f"{name} · {detail}" if detail else name)
    return (
        short(data.get("text")) or f"Recorded {short(data.get('stream')) or 'output'}"
    )


def statements(row):
    data = row["data"]
    role = data.get("role")
    if row["kind"] == "message":
        if role not in _ROLES or role == "user":
            return
        if role != "final" and short(data.get("text")):
            yield (
                (
                    "Decision"
                    if role == "decision"
                    else "Worker statement"
                    if role in ("agent", "assistant")
                    else "Explanation"
                ),
                short(data["text"]),
            )
    for key in ("decision", "explanation", "rationale"):
        if value := short(data.get(key)):
            yield key.capitalize(), value


def searchable(fact):
    """Only visible fields may enter the index, even when a raw record has native data."""
    data = fact["data"]
    kind = fact["kind"]
    if kind == "message" and data.get("role") not in _ROLES:
        return ""
    keys = (
        ("text", "error", "output") if kind in {"tool_result", "check"} else ("text",)
    )
    visible = [short(data.get(key), 20000) for key in keys]
    visible.extend(value for _, value in statements(fact))
    return " ".join(v for v in visible if v)


def events(run, session):
    grouped = defaultdict(list)
    for fact in run.facts:
        grouped[fact["event_id"]].append(fact)
    for number, raw in enumerate(run.rows, 1):
        facts = grouped[raw["event_id"]]
        top = max(facts, key=lambda fact: _RANK[runs.level(fact)])
        data = top["data"]
        role = data.get("role")
        when = raw["time"]
        source = raw["data"].get("source")
        if raw["capture"] == "import" and (
            not isinstance(source, dict) or not source.get("timestamp")
        ):
            when = None
        yield (
            {
                "id": "e-" + uid(session, raw["event_id"]),
                "event_id": raw["event_id"],
                "number": number,
                "run": session,
                "time": when,
                "kind": top["kind"],
                "level": runs.level(top),
                "status": top["status"],
                "role": role if role in _ROLES else None,
                "summary": short(" · ".join(excerpt(f) for f in facts)) or excerpt(top),
                "statements": [
                    value for fact in facts for _, value in statements(fact)
                ],
            },
            facts,
        )
