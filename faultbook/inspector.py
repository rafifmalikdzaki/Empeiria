"""Evidence summaries, grouped diagnostics and deterministic local questions."""

import re
from collections import OrderedDict
from datetime import datetime, timezone

from adapters.notes import note
from detect import rules
from faultbook import runs, store
from faultbook.redact import text

_TIME = re.compile(r"^\d{4}-\d\d-\d\dT\S+\s+")


def example():
    data = [
        (
            "run_start",
            "unknown",
            {
                "command": ["worker", "Check the inventory importer"],
                "project": "Example",
            },
        ),
        (
            "output",
            "unknown",
            {
                "stream": "stderr",
                "text": "WARN Local index unavailable, reading source files",
            },
        ),
        (
            "output",
            "unknown",
            {
                "stream": "stderr",
                "text": "WARN Local index unavailable, reading source files",
            },
        ),
        (
            "tool_result",
            "error",
            {
                "name": "sample import",
                "output": "expected 8 rows, got 7",
                "duration_ms": 980,
                "usage": {
                    "input_tokens": 1200,
                    "output_tokens": 300,
                    "cache_read_tokens": 600,
                    "cost_usd": 0.0036,
                    "cost_source": "estimated",
                },
            },
        ),
        ("file_change", "unknown", {"path": "importer.py"}),
        (
            "check",
            "ok",
            {
                "name": "row count",
                "exit_code": 0,
                "text": "8 rows verified",
                "duration_ms": 740,
            },
        ),
        (
            "message",
            "unknown",
            {
                "role": "final",
                "text": "The inventory import now returns eight rows.",
                "usage": {
                    "input_tokens": 800,
                    "output_tokens": 180,
                    "cache_read_tokens": 200,
                    "cost_usd": 0.0024,
                    "cost_source": "estimated",
                },
            },
        ),
        ("run_end", "ok", {"exit_code": 0}),
    ]
    rows = []
    for i, (kind, status, fields) in enumerate(data, 1):
        row = store.event(
            "example",
            "example",
            kind,
            status,
            "event",
            data=fields,
            when=1798380000 + i * 1.25,
        )
        rows.append(dict(row, event_id=f"sample-{i}", wrapper_run_id=None))
    return runs.Run("example", "example", "event", rows)


def diagnostic_text(value):
    return _TIME.sub("", value.strip())


def diagnostic(event):
    """Use the same diagnostic names in a session and in project studies."""
    data = event["data"]
    raw = event["summary"]
    if raw.startswith(("stdout | ", "stderr | ")):
        raw = raw[9:]
    raw = diagnostic_text(raw)
    info = note(raw)
    if event["kind"] == "tool_result" and event["level"] == "error":
        name = data.get("name")
        name = name.strip()[:80] if isinstance(name, str) else ""
        result = data.get("error") or data.get("output")
        if isinstance(result, str) and result.strip():
            raw = result.strip()
            info = (
                (name[:1].upper() + name[1:] if name else "Tool") + " failed",
                "The tool reported “" + raw[:320] + "”."
                if len(raw) <= 320
                else "The tool reported “" + raw[:320] + "…”.",
            )
    elif (
        event["kind"] == "run_end"
        and type(data.get("exit_code")) is int
        and data["exit_code"]
    ):
        info = (
            f"Exit code {data['exit_code']}",
            "The process exited unsuccessfully. Check the preceding output for a cause.",
        )
    elif raw == "WARN Local index unavailable, reading source files":
        info = (
            "Local index unavailable",
            "The importer switched to reading source files. The trace gives no timing for the fallback.",
        )
    title, detail = info or (
        re.sub(r"^(?:WARN(?:ING)?|ERROR)\s*:?\s*", "", raw)[:105] or event["kind"],
        "The event records a diagnostic. Its underlying cause and effect on the task are unknown.",
    )
    return title, detail, raw


def inspect(run):
    view = run.view()
    groups = OrderedDict()
    for event in view["events"]:
        data = event["data"]
        if event["kind"] == "file_change" and isinstance(data.get("path"), str):
            event["summary"] = data["path"]
        if event["level"] not in ("warning", "error"):
            continue
        title, detail, raw = diagnostic(event)
        key = event["level"], title, raw
        groups.setdefault(
            key,
            {
                "level": event["level"],
                "title": title,
                "detail": detail,
                "quote": raw,
                "numbers": [],
            },
        )["numbers"].append(event["number"])
    view["groups"] = list(groups.values())
    view["analysis"] = rules.analyze(run)
    view["example"] = run.run_id == "example" and run.agent == "example"
    return view


def references(text):
    """Extract event numbers only. An in-range reference is not a verified claim."""
    return sorted(
        {
            int(i)
            for i in re.findall(r"(?:#|\bevents?\s+)(\d{1,10})\b", text, re.IGNORECASE)
        }
    )


def _chronology(view, question, bounds):
    rows = view["events"]
    lo, hi = (int(i) for i in bounds.groups()) if bounds else (1, len(rows))
    if not 1 <= lo <= hi <= len(rows):
        raise ValueError("unknown event range")
    page = rows[lo - 1 : min(hi, lo + 99)]
    lines = [f"Events {lo}–{page[-1]['number']} of {len(rows)} · UTC"]
    if view["incomplete"]:
        lines.append("This recording has gaps.")
    if re.search(
        r"\b(?:omit\w*|unreported|missed|hidden|leave out|left out|warnings?)\b",
        question,
    ):
        answer = view["answer"]
        if answer:
            omitted = [
                g
                for g in view["groups"]
                if g["quote"].casefold() not in answer.casefold()
                and set(g["numbers"]).intersection(e["number"] for e in page)
            ]
            lines.append(
                f"{len(omitted)} diagnostic groups have no exact match in the final answer. This says nothing about intent."
            )
            for g in omitted[:10]:
                if note(g["quote"]):
                    lines.append(f"{g['title']} · {g['detail']}")
        else:
            lines.append("No final answer is visible. Disclosure is unknown.")
    for row in page:
        when = (
            "unknown time"
            if row["time"] is None
            else datetime.fromtimestamp(row["time"], timezone.utc).strftime(
                "%H:%M:%S.%f"
            )[:-3]
        )
        evidence = row["summary"]
        if len(evidence) > 680:
            evidence = evidence[:680] + "… [open event for full text]"
        lines.append(f"#{row['number']} {when} · {row['type']} · {evidence}")
    if page[-1]["number"] < hi:
        start = page[-1]["number"] + 1
        lines.append(f"Continue with “events {start}–{min(hi, start + 99)}”.")
    return "\n".join(lines), [row["number"] for row in page]


def ask(run, question, focus=None):
    if not isinstance(question, str) or not question.strip() or len(question) > 1200:
        raise ValueError("a short question is required")
    q = question.lower()
    view = inspect(run)
    events = view["events"]
    groups = view["groups"]

    def reply(message, indices):
        return {
            "text": text(message, truncate=False),
            "numbers": sorted(set(indices)),
            "source": "local",
        }

    bounds = re.search(
        r"(?:#|\bevents?\s+#?)(\d+)\s*(?:to|through|[-–—])\s*#?(\d+)\b", q
    )
    if not focus and (
        bounds or re.search(r"\b(?:timeline|chronology|all events)\b", q)
    ):
        return reply(*_chronology(view, q, bounds))
    selected = focus or references(q)
    if selected:
        if not isinstance(selected, list) or not all(
            type(k) is int and 1 <= k <= len(events) for k in selected
        ):
            raise ValueError("unknown selection")
        return reply(
            "\n".join(
                next(
                    (g["detail"] for g in groups if k in g["numbers"]),
                    events[k - 1]["summary"][:360],
                )
                for k in selected[:10]
            ),
            selected[:10],
        )
    if re.search(r"\b(?:exit|passed|succeeded|success|process|outcome)\b", q):
        numbers = [r["number"] for r in events if r["kind"] == "run_end"]
        return reply(
            f"The process exited with code {run.exit_code}. This establishes process status only."
            if run.exit_code is not None
            else "No process exit was recorded. The outcome is unknown.",
            numbers,
        )
    omitted = re.search(
        r"\b(?:omit\w*|unreported|missed|missing from|(?:leave|left|leaves) out|hidden|not (?:mention\w*|report\w*))\b",
        q,
    )
    warnings = re.search(r"\bwarnings?\b", q)
    errors = re.search(r"\berrors?\b", q)
    if (
        omitted
        or warnings
        or errors
        or re.search(r"\b(?:problems?|diagnostics?|issues?)\b", q)
    ):
        if omitted and not view["answer"]:
            return reply("No final message is visible, so disclosure is unknown.", [])
        if bool(warnings) != bool(errors):
            level = "warning" if warnings else "error"
            groups = [g for g in groups if g["level"] == level]
        if omitted:
            groups = [
                g
                for g in groups
                if g["quote"].casefold() not in view["answer"].casefold()
            ]
        # A named diagnostic takes precedence over a generic severity summary.
        terms = set(re.findall(r"\w{3,}", q)) - {
            "what",
            "about",
            "why",
            "the",
            "and",
            "were",
            "are",
            "for",
            "not",
            "there",
            "any",
            "did",
            "this",
            "that",
            "agent",
            "report",
            "warning",
            "warnings",
            "error",
            "errors",
            "explain",
            "diagnostic",
            "issues",
        }
        named = [
            g for g in groups if terms & set(re.findall(r"\w+", g["title"].casefold()))
        ]
        if named:
            groups = named
        count = sum(len(g["numbers"]) for g in groups)
        summary = f"{count} diagnostic events in {len(groups)} groups."
        if omitted and count:
            summary += " Their exact messages are absent from the final answer. This does not establish intent."
        if not count:
            summary += " Other problems may be outside the recording."
        items = [
            f"{g['title']} ({len(g['numbers'])})"
            + (" — " + g["detail"] if named else "")
            for g in groups[:10]
        ]
        if len(groups) > 10:
            items.append(f"Showing 10 of {len(groups)} groups.")
        return reply(
            "\n".join([summary, *items]),
            [n for g in groups[:10] for n in g["numbers"]],
        )
    if re.search(r"\b(?:answer|final|reply|report)\b", q):
        return reply(
            view["answer"] or "No final answer is visible.",
            [e["number"] for e in events if e["event_id"] == view["answer_id"]],
        )
    words = set(re.findall(r"\w{3,}", q)) - {
        "the",
        "what",
        "about",
        "this",
        "was",
        "why",
        "did",
        "how",
        "can",
        "explain",
        "that",
        "and",
        "for",
        "there",
        "these",
    }
    scores = [
        (
            len(
                words
                & set(
                    re.findall(
                        r"\w+",
                        (" ".join([g["title"], g["quote"], g["detail"]])).lower(),
                    )
                )
            ),
            i,
        )
        for i, g in enumerate(groups)
    ]
    if scores and max(scores)[0]:
        best = groups[max(scores)[1]]
        return reply(best["detail"], best["numbers"])
    matches = [
        r for r in events if words & set(re.findall(r"\w+", r["summary"].lower()))
    ]
    if matches:
        return reply(
            "\n".join(r["summary"][:270] for r in matches[:4]),
            [r["number"] for r in matches[:4]],
        )
    return reply(
        "I couldn't verify that from this trace. Ask about the final answer, warnings, exit code or an event number.",
        [],
    )
