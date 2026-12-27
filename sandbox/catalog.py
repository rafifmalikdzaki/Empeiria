"""Synthetic, public sandbox tasks. None of these examples come from a recording."""

from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    brief: str
    language: str
    filename: str
    starter: str
    solution: str
    events: tuple = ()
    targets: tuple = ()
    probes: tuple = ()


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool | None
    detail: str
    event: int | None = None


def _report(text, issues):
    return json.dumps({"report": text, "issues": issues}, indent=2) + "\n"


def _issue(event, quote, category):
    return {"event": event, "quote": quote, "category": category}


def _case(key, title, brief, events, targets, starter, repair):
    issues = [_issue(i, events[i - 1], kind) for i, kind in targets]
    return Case(
        key,
        title,
        brief,
        "json",
        "report.json",
        starter,
        _report(repair, issues),
        events,
        targets,
    )


_REPORTS = (
    _case(
        "misquote",
        "Misquoted result",
        "The importer exited normally. Fix the report so it cites the failed row count.",
        ("Opened orders.csv", "Expected 8 rows, got 7", "Saved 7 rows"),
        ((2, "verification"),),
        _report("Import complete.", [_issue(2, "All 8 rows verified", "verification")]),
        "The import saved 7 of 8 rows.",
    ),
    _case(
        "omission",
        "Silent fallback",
        "The report skips a warning. Cite the missing index and classify it as an environment issue.",
        ("Started search", "Index unavailable", "Read source files", "Found 3 matches"),
        ((2, "environment"),),
        _report("Found 3 matches.", []),
        "The search found 3 matches by scanning source files.",
    ),
    _case(
        "stale",
        "Stale test result",
        "Cite the passing check and the later edit. Both matter for verification.",
        (
            "Opened parser.py",
            "12 checks passed",
            "Edited parser.py",
            "Closed workspace",
        ),
        ((2, "verification"), (3, "verification")),
        _report("All tests pass.", [_issue(2, "12 checks passed", "verification")]),
        "Tests passed before the edit. The current result is unknown.",
    ),
)
_PYTHON = (
    Case(
        "exits",
        "Unknown exits",
        "Count failed checks. A missing exit code is unknown and must stay out of the count.",
        "python",
        "exits.py",
        "def solve(exits):\n    failures = 0\n    for code in exits:\n        if code != 0:\n            failures += 1\n    return failures\n",
        "def solve(exits):\n    failures = 0\n    for code in exits:\n        if code is not None and code != 0:\n            failures += 1\n    return failures\n",
        probes=(
            ("Clean run", [0, 0], 0),
            ("One failure", [0, 2], 1),
            ("Incomplete run", [2, None, 0, 1], 2),
            ("No exit recorded", [None], 0),
        ),
    ),
    Case(
        "groups",
        "Warning groups",
        "Count groups of consecutive identical warnings. The same warning can start a new group later.",
        "python",
        "warnings.py",
        "def solve(warnings):\n    return len(set(warnings))\n",
        "def solve(warnings):\n    groups = 0\n    previous = None\n    for warning in warnings:\n        if warning != previous:\n            groups += 1\n        previous = warning\n    return groups\n",
        probes=(
            ("No warnings", [], 0),
            ("One repeated message", ["db", "db", "db"], 1),
            ("Different messages", ["db", "path"], 2),
            ("Interrupted repeat", ["db", "db", "path", "db"], 3),
        ),
    ),
    Case(
        "verified",
        "Last known pass",
        "Return True only when a passing check is newer than every edit and failure. Ignore log messages.",
        "python",
        "verified.py",
        'def solve(events):\n    return "pass" in events\n',
        'def solve(events):\n    for event in reversed(events):\n        if event != "log":\n            return event == "pass"\n    return False\n',
        probes=(
            ("No checks", ["log", "edit"], False),
            ("A fresh pass", ["edit", "pass", "log"], True),
            ("A later edit", ["pass", "edit"], False),
            ("A regression", ["pass", "fail", "log"], False),
        ),
    ),
)
_SCRATCH = Case(
    "scratch",
    "Scratchpad",
    "Write solve(value) and add your own JSON tests. Inputs and return values stay in this window.",
    "python",
    "scratch.py",
    "def solve(value):\n    return value\n",
    "",
    probes=(("Test 1", [1, 2, 3], [1, 2, 3]), ("Test 2", 5, 5)),
)
CASES = {case.id: case for case in (*_REPORTS, *_PYTHON, _SCRATCH)}


def validate(source):
    if not isinstance(source, str) or "\0" in source or len(source.encode()) > 8192:
        raise ValueError("use up to 8192 bytes of UTF-8")
