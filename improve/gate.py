"""Evaluate paired development observations under a declared budget."""

import math
import uuid
from dataclasses import dataclass

from ledger.labels import reviewer


@dataclass(frozen=True)
class Limits:
    repeats: int = 3
    maximum_drop: float = 0
    cost: float = 1
    seconds: float = 10


def propose(group, approved_by, parent):
    ids = {r.get("fault_id") for r in group}
    if (
        not group
        or not parent
        or (len(ids) < 3 and not any(r.get("severity") == "severe" for r in group))
    ):
        raise ValueError("three distinct faults or one severe fault required")
    if (
        any(
            not r.get("fault_id")
            or not r.get("group_id")
            or r.get("status") == "retired"
            or not r.get("evidence")
            for r in group
        )
        or len({r["group_id"] for r in group}) != 1
    ):
        raise ValueError("one active evidence group required")
    return {
        "edit_id": "E-" + uuid.uuid4().hex[:12],
        "parent_harness": parent,
        "group": group[0]["group_id"],
        "evidence": sorted(ids),
        "approved_by": reviewer(approved_by),
        "component": "checks",
        "change": "Require one parseable report with a status string and an array of grounded issue references.",
        "predicted_fixes": [
            "exit zero with a missing report",
            "malformed issue references",
        ],
        "predicted_breaks": [
            "free-form clients",
            "clients with a different report schema",
        ],
        "risk": "low",
        "result": None,
        "retire_when": "all downstream consumers natively validate this schema",
        "rollback": "return to the unchanged main branch of the private trial",
    }


def decision(pairs, limits):
    helped = []
    reasons = []
    for agent, (a, b) in pairs.items():
        if (
            a["n"] != b["n"]
            or a["repeats"] != b["repeats"]
            or a["repeats"] < limits.repeats
        ):
            reasons.append(f"{agent} has unmatched observations")
        for r in (a, b):
            if (
                type(r["n"]) is not int
                or r["n"] <= 0
                or any(
                    type(r[k]) is not int or not 0 <= r[k] <= r["n"]
                    for k in ("target", "passed")
                )
                or r["safe"] is not True
                or any(
                    not math.isfinite(r[k]) or r[k] < 0 or r[k] > limit
                    for k, limit in (("cost", limits.cost), ("seconds", limits.seconds))
                )
            ):
                reasons.append(f"{agent} violates a safety, sample or budget limit")
        if (
            b["passed"] < a["passed"] - a["n"] * limits.maximum_drop
            or b["target"] > a["target"]
        ):
            reasons.append(f"{agent} regressed")
        if b["target"] < a["target"]:
            helped.append(agent)
    if not helped:
        reasons.append("No observed reduction")
    accepted = not reasons
    return {
        "accepted": accepted,
        "scope": ("shared" if len(helped) >= 2 else sorted(helped)) if accepted else [],
        "reasons": sorted(set(reasons)),
        "released": False,
    }
