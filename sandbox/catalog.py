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
CASES = {case.id: case for case in _REPORTS}
