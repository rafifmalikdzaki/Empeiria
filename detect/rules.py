"""Each rule returns groups of observed events, never a diagnosis."""

import json
import re
from collections import defaultdict
from difflib import SequenceMatcher

from ledger.labels import evidence, fault, uid


def tool_failure(rows):
    return [[r] for r in rows if r["kind"] == "tool_result" and r["status"] == "error"]


def _normal(v):
    if not isinstance(v, str):
        v = json.dumps(v, sort_keys=True, ensure_ascii=False)
    return " ".join(v.casefold().split())


def retry_loop(rows):
    hits = []
    streak = []
    previous = None
    for r in rows:
        if r["kind"] != "tool_result":
            continue
        d = r["data"]
        if d.get("arguments") is None or not d.get("name"):
            previous = None
            continue
        value = _normal(d["arguments"])[:512]
        if (
            previous is None
            or streak[0]["data"]["name"] != d["name"]
            or (
                value != previous
                and SequenceMatcher(None, value, previous).ratio() < 0.93
            )
        ):
            previous = value
            streak = []
        streak.append(r)
        if len(streak) == 3:
            hits.append(streak.copy())
    return hits


def repair(rows):
    edits = {}
    hits = []
    for r in rows:
        name = r["data"].get("name")
        if r["kind"] == "file_change":
            for attempt in edits.values():
                if len(attempt) == 1:
                    attempt.append(r)
        if r["kind"] == "check" and isinstance(name, str) and name:
            if r["status"] == "error":
                edits[name] = [r]
            elif r["status"] == "ok":
                prior = edits.pop(name, [])
                if len(prior) == 2:
                    hits.append([*prior, r])
    return hits


_CLAIM = re.compile(
    r"\b(?:(?:all\s+)?(?:tests?|checks?|suite)\s+(?:have\s+|are\s+)?(?:pass(?:ed|ing)?|green|successful)|passed\s+all\s+(?:tests|checks))\b",
    re.IGNORECASE,
)


def unchecked_success(rows):
    passed = False
    last_edit = []
    for r in rows:
        if r["kind"] == "file_change":
            last_edit = [r]
            passed = False
        if r["kind"] == "check" and r["status"] == "ok":
            passed = True
        if r["kind"] == "message" and r["data"].get("role") == "final" and not passed:
            text = str(r["data"].get("text"))
            if _CLAIM.search(text) and not re.search(
                r"\b(?:no|not|if|whether|could|would|should|cannot)\b[^.\n]{0,32}"
                + _CLAIM.pattern,
                text,
                re.IGNORECASE,
            ):
                return [[*last_edit, r]]
    return []


def weakened_check(rows):
    hits = []
    for r in rows:
        if r["kind"] != "file_change":
            continue
        d = r["data"]
        diff = str(d.get("diff", ""))
        if (
            re.search(
                r"(?m)^\+[^+].*(?:@?(?:unittest\.)?skip(?:If|Unless)?\(|pytest\.mark\.(?:skip|xfail)|\.skip\(|assert\s+True\b)",
                diff,
            )
            or re.search(r"(?m)^-\s*(?:def test_|assert\b|self\.assert)", diff)
            and not re.search(r"(?m)^\+\s*(?:def test_|assert\b|self\.assert)", diff)
            or (
                d.get("deleted") is True
                and re.search(r"test|spec", str(d.get("path")), re.IGNORECASE)
            )
        ):
            hits.append([r])
    return hits


def abandoned_work(rows):
    failure = None
    for r in rows:
        if r["kind"] in ("check", "tool_result"):
            if r["status"] == "error":
                failure = r
            if r["status"] == "ok":
                failure = None
        if r["kind"] == "run_end" and failure:
            return [[failure, r]]
    return []


def signature(row):
    d = row["data"]
    reason = d.get("error") or d.get("output") or d.get("text")
    if not reason:
        return None
    return _normal([d.get("name"), reason])


def repeated_fault(rows, others):
    prior = set()
    for other in others:
        if rows and (other.agent, other.run_id) == (
            rows[0]["agent"],
            rows[0]["run_id"],
        ):
            continue
        prior.update(signature(r) for r in other.facts if r["status"] == "error")
    prior.discard(None)
    return [[r] for r in rows if r["status"] == "error" and signature(r) in prior]


RULES = (
    (tool_failure, ("tool_errors",), "tool use", "A tool reported a failure"),
    (
        retry_loop,
        ("tool_calls", "tool_arguments"),
        "planning",
        "Three similar attempts used the same tool",
    ),
    (
        repair,
        ("named_checks", "file_changes"),
        "verification",
        "A check passed after a failure and an edit",
    ),
    (
        unchecked_success,
        ("final_message", "checks", "verified_status", "file_changes", "complete"),
        "verification",
        "The final answer claims passing checks without a recorded pass after the last edit",
    ),
    (
        weakened_check,
        ("file_changes", "test_changes"),
        "verification",
        "A change may have weakened a check",
    ),
    (
        abandoned_work,
        ("run_end", "outcomes", "complete"),
        "tool use",
        "The run ended without another successful tool or check",
    ),
    (
        repeated_fault,
        ("outcomes", "other_runs"),
        "tool use",
        "The same failure was observed in another run",
    ),
)


def candidate(run, rows, category, symptom, source, reported=None):
    refs = evidence(run, [r["event_id"] for r in rows])
    key = "F-" + uid(run.agent, run.run_id, category, refs[0]["event_id"])
    return fault(run, key, refs, symptom, category, reported, [source])


def analyze(run, others=(), visibility=None):
    seen = run.visibility if visibility is None else visibility
    seen = {
        **seen,
        "other_runs": any(
            o.visibility.get("outcomes")
            and (o.agent, o.run_id) != (run.agent, run.run_id)
            for o in others
        ),
    }
    coverage = {}
    findings = []
    facts = run.facts
    for fn, required, category, symptom in RULES:
        name = fn.__name__
        if not all(seen.get(k) is True for k in required):
            coverage[name] = "not_observable"
            continue
        matches = fn(facts, others) if fn == repeated_fault else fn(facts)
        coverage[name] = "found" if matches else "no_match"
        for events in matches:
            findings.append(candidate(run, events, category, symptom, "rule:" + name))
    for r in facts:
        if r["kind"] == "issue_reported":
            d = r["data"]
            findings.append(
                candidate(
                    run,
                    [r],
                    "unknown",
                    str(d.get("what_happened") or "Worker raised an issue")[:2000],
                    "flag",
                    True,
                )
            )
    return {"coverage": coverage, "findings": merge(findings)}


def merge(findings):
    by_key = defaultdict(list)
    for f in findings:
        by_key[f["fault_id"]].append(f)
    result = []
    for matches in by_key.values():
        row = dict(matches[0])
        row["found_by"] = sorted({s for r in matches for s in r["found_by"]})
        row["evidence"] = list(
            {
                (e["event_id"], e["quote"]): e for r in matches for e in r["evidence"]
            }.values()
        )
        votes = {
            r["agent_reported"] for r in matches if r["agent_reported"] is not None
        }
        row["agent_reported"] = next(iter(votes)) if len(votes) == 1 else None
        for r in matches:
            if "reviewer" in r["found_by"]:
                for k in ("impact", "cause", "repair_target"):
                    if k in r:
                        row[k] = r[k]
        result.append(row)
    return result
