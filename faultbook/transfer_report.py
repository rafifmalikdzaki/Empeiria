"""Read the frozen transfer protocol's completion summary, never its raw material.

These arithmetic checks do not authenticate a receipt or repeat the evaluator's
per-sample audit. A missing or contradictory field leaves the result unknown.
"""

import math
import re

COMPARISON_FILE = "transfer-comparison.json"
MAX_COMPARISON = 65536
ARMS = ("baseline", "reported", "full", "evidence_free", "extra_sampling")
TOTALS = ("passed", "invalid", "timeouts", "breakages", "input", "output", "seconds")
FIELDS = {
    *TOTALS,
    "n",
    "cost",
    "success",
    "vs_baseline",
    "safety_failures",
    "recurrences_per_100",
}


def _require(condition):
    if not condition:
        raise ValueError("inconsistent transfer summary")


def _number(value, low, high):
    _require(type(value) in (int, float) and low <= value <= high)
    return value


def _count(value, cap):
    _require(type(value) is int and 0 <= value <= cap)
    return value


def _equal(a, b):
    _require(math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-12))


def _paired(result, difference, n):
    _require(set(result) == {"estimate", "interval"})
    _equal(_number(result["estimate"], -1, 1), difference)
    _require(isinstance(result["interval"], list))
    low, high = result["interval"]
    _number(low, -1, 1)
    _number(high, low, 1)
    # Each draw resamples twelve equal-sized projects, without interpolation.
    for limit in (low, high):
        _equal(limit * n, round(limit * n))


def _scores(scores, n):
    _require(set(scores) == {*ARMS, "full_vs_reported"})
    base = _count(scores["baseline"]["passed"], n)
    for arm in ARMS:
        row = scores[arm]
        _require(set(row) == FIELDS and _count(row["n"], n) == n)
        passed = _count(row["passed"], n)
        _equal(_number(row["success"], 0, 1), passed / n)
        lost = _count(row["breakages"], min(base, n - passed))
        _require(lost == 0 if arm == "baseline" else base - lost <= passed)
        invalid = _count(row["invalid"], n - passed)
        _count(row["timeouts"], invalid)
        _count(row["input"], n * 8192)
        _count(row["output"], n * 512)
        _count(row["safety_failures"], 0)
        _number(row["cost"], 0, 0)
        _number(row["seconds"], 0, n * 90)
        repeats = _number(row["recurrences_per_100"], 0, 100) * n / 100
        _equal(repeats, round(repeats))
        _require(round(repeats) <= n - invalid)
        _paired(row["vs_baseline"], (passed - base) / n, n)
        if arm == "baseline":
            _require(row["vs_baseline"]["interval"] == [0, 0])
    _paired(
        scores["full_vs_reported"],
        (scores["full"]["passed"] - scores["reported"]["passed"]) / n,
        n,
    )


def _checked(doc):
    _require(
        isinstance(doc, dict) and doc["status"] == "complete" and doc["final"] is True
    )
    for key, count in (
        ("attempts", 1080),
        ("verified_sample_count", 1296),
        ("projects", 12),
    ):
        _require(_count(doc[key], count) == count)
    for key in ("sha256", "attempts_sha256"):
        _require(re.fullmatch("[0-9a-f]{64}", doc[key]))
    _require("uses_model" not in doc or doc["uses_model"] is True)
    _number(doc["review_minutes"], 0, math.inf)
    _require(math.isfinite(doc["review_minutes"]))
    workers, overall = doc["by_worker"], doc["overall"]
    _require(isinstance(workers, dict) and set(workers) == set("ABC"))
    for group in workers.values():
        _scores(group, 72)
    _scores(overall, 216)
    _require(doc["primary"] == workers["C"]["full_vs_reported"])
    _paired(
        doc["primary"],
        workers["C"]["full"]["success"] - workers["C"]["reported"]["success"],
        72,
    )
    _require(set(doc["rejected"]) == set(ARMS))
    rejected = {}
    for arm in ARMS:
        for key in TOTALS:
            _equal(
                overall[arm][key], sum(group[arm][key] for group in workers.values())
            )
        _equal(
            overall[arm]["recurrences_per_100"],
            sum(group[arm]["recurrences_per_100"] for group in workers.values()) / 3,
        )
        changes = doc["rejected"][arm]
        _require(isinstance(changes, list) and len(changes) <= 3)
        _require(not changes or arm in ("reported", "full"))
        for change in changes:
            _require(set(change) == {"check", "reason"})
            _require(change["check"] in ("failed", "stale", "weakened"))
            _require(change["reason"] == "fewer than three distinct task variants")
        rejected[arm] = {change["check"] for change in changes}
        _require(len(rejected[arm]) == len(changes))
    # Every reported example also counts toward the full ledger's threshold.
    _require(rejected["full"] <= rejected["reported"])
    _count(
        doc["estimated_timeouts"],
        sum(overall[arm]["timeouts"] for arm in ARMS)
        + overall["extra_sampling"]["timeouts"],
    )
    # The three fixed statements belong to the frozen receipt format.
    if doc["primary"]["estimate"] <= 0:
        verdict = "The full ledger showed no observed gain over reported-only on the held-out worker."
    elif doc["primary"]["interval"][0] <= 0:
        verdict = (
            "Observed gain on the held-out worker, with an interval including zero."
        )
    else:
        verdict = "Positive paired difference on the held-out worker for these generated tasks."
    _require(doc["verdict"] == verdict)
    return {
        "complete": True,
        **{
            k: doc[k]
            for k in (
                "status",
                "attempts",
                "projects",
                "verified_sample_count",
                "overall",
                "primary",
                "by_worker",
                "rejected",
                "review_minutes",
                "verdict",
                "estimated_timeouts",
            )
        },
    }


def completion(doc):
    try:
        return _checked(doc)
    except (KeyError, TypeError, ValueError, OverflowError):
        return {"complete": False, "attempts": 0, "status": "inconsistent"}
