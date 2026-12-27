"""Independent labels and event-level comparisons."""

import hashlib
import re
from datetime import date, timedelta

from faultbook.runs import describe

from . import journal

CATEGORIES = (
    "task understanding",
    "planning",
    "tool use",
    "context loss",
    "coordination",
    "verification",
    "environment",
    "evaluator fault",
    "unknown",
)


def uid(*parts):
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:20]


def reviewer(name):
    if not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,48}", name):
        raise ValueError("invalid reviewer alias")
    return name


def evidence(run, ids):
    known = {r["event_id"]: (i, r) for i, r in enumerate(run.rows, 1)}
    if (
        not isinstance(ids, list)
        or not ids
        or not all(isinstance(k, str) and k in known for k in ids)
    ):
        raise ValueError("select existing events")
    return [
        {"event": known[k][0], "event_id": k, "quote": describe(known[k][1])[:500]}
        for k in sorted(set(ids), key=lambda i: known[i][0])
    ]


def fault(run, key, refs, symptom, category, reported, found_by):
    if category not in CATEGORIES or (
        reported is not None and type(reported) is not bool
    ):
        raise ValueError("unknown label")
    if not isinstance(symptom, str) or not symptom.strip() or len(symptom) > 2000:
        raise ValueError("supply a short symptom")
    first = run.rows[0]
    data = first["data"]
    return {
        "fault_id": key,
        "run": {
            "session_id": run.run_id,
            "agent": run.agent,
            "capture_level": run.capture,
            "project": str(data.get("project") or "unknown"),
            "commit": data.get("commit"),
            "model": data.get("model"),
            "harness_version": first.get("harness_version", "unset"),
        },
        "run_outcome": run.outcome,
        "found_by": sorted(set(found_by)),
        "agent_reported": reported,
        "symptom": symptom.strip(),
        "category": category,
        "evidence": refs,
        "attempts": [],
        "working_fix": None,
        "cause": {
            "hypothesis": None,
            "confidence": "unknown",
            "tested_by_replay": False,
        },
        "repair_target": "unknown",
        "group_id": None,
        "scope": {"applies_when": "unknown", "tool_versions": {}},
        "status": "hypothesis",
        "retest_after": (date.today() + timedelta(days=30)).isoformat(),
        "human_label": None,
    }


def save(run, who, *, event_ids, symptom, category, reported):
    refs = evidence(run, event_ids)
    key = "L-" + uid(
        reviewer(who), run.agent, run.run_id, *(r["event_id"] for r in refs)
    )
    row = fault(run, key, refs, symptom, category, reported, ["human"])
    row["human_label"] = who
    return journal.add("labels", key, row)


def mine(who):
    alias = reviewer(who)
    return [r for r in journal.latest("labels") if r["human_label"] == alias]


def compare(left, right):
    if left == right:
        raise ValueError("select two reviewers")

    def pairs(name):
        return {
            (
                r["run"]["agent"],
                r["run"]["session_id"],
                tuple(e["event_id"] for e in r["evidence"]),
            ): [r["category"], r["agent_reported"]]
            for r in mine(name)
        }

    a, b = pairs(left), pairs(right)
    keys = a.keys() | b.keys()
    diff = [
        {
            "agent": k[0],
            "run_id": k[1],
            "event_ids": list(k[2]),
            "left": a.get(k),
            "right": b.get(k),
        }
        for k in sorted(keys)
        if a.get(k) != b.get(k)
    ]
    return {
        "agreement": (len(keys) - len(diff)) / len(keys) if a and b else None,
        "compared": len(keys) if a and b else 0,
        "disagreements": diff if a and b else [],
    }
