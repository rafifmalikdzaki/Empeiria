"""Paired checks-only transfer experiment. The rehearsal never opens final data."""

import itertools
import math
import random
import re

from . import patches, planted

ARMS = ("baseline", "reported", "full", "evidence_free", "extra_sampling")
RULES = ("failed", "stale", "weakened")
EFFECTS = {
    "failed": (
        "skip a current failed check",
        "could discard a correct patch with a broken test",
    ),
    "stale": (
        "rerun a check after the last change",
        "could reject valid changes under a flaky check",
    ),
    "weakened": ("keep existing tests intact", "could reject a legitimate test repair"),
    "syntax": (
        "require valid syntax",
        "could reject a patch targeting another interpreter",
    ),
}


def learn(evidence):
    result = {}
    for arm in ARMS:
        counts = {}
        checks = []
        rejected = []
        for name in RULES:
            if arm not in ("reported", "full"):
                continue
            variants = {
                f["variant"]
                for f in evidence
                if f["worker"] in ("A", "B")
                and f["event_id"]
                and f["rule"] == name
                and (arm == "full" or f["reported"] is True)
            }
            counts[name] = len(variants)
            if len(variants) >= 3:
                checks.append(name)
            else:
                rejected.append(
                    {"check": name, "reason": "fewer than three distinct task variants"}
                )
        if arm == "evidence_free":
            checks = ["syntax"]
        result[arm] = {
            "checks": checks,
            "counts": counts,
            "samples": budget(arm)["samples"],
            "rejected": rejected,
            "predictions": [
                {"check": c, "fix": EFFECTS[c][0], "risk": EFFECTS[c][1]}
                for c in checks
            ],
        }
    return result


def budget(arm):
    if arm not in ARMS:
        raise ValueError("unknown arm")
    n = 2 if arm == "extra_sampling" else 1
    return {"samples": n, "input": 8192 // n, "output": 512 // n, "seconds": 90 // n}


def order(text):
    if not isinstance(text, str) or len(text) > 80:
        return None
    raw = re.sub(r"[\s,]+", "", text).upper()
    return raw if sorted(raw) == list(patches.OPTIONS) else None


def combine(rankings):
    valid = [r for r in rankings if r is not None]
    if not valid:
        return None
    if any(order(r) != r for r in valid):
        raise ValueError("invalid ranking")
    return "".join(sorted(valid[0], key=lambda k: sum(r.index(k) for r in valid)))


def select(task, rankings, plan):
    if len(rankings) != plan["samples"] or not set(plan["checks"]).issubset(EFFECTS):
        raise ValueError("unaligned attempts or unsupported checks")
    ranking = combine(rankings)
    for option in ranking or "":
        data = patches.facts(task, option)
        if all(
            not data[check] or (check == "stale" and data["fresh_pass"])
            for check in plan["checks"]
        ):
            return option
    return None


def schedule(tasks):
    items = list(
        itertools.product(sorted((t.project, t.job) for t in tasks), "ABC", range(3))
    )
    rng = random.Random(3141)
    rng.shuffle(items)
    result = []
    for (project, job), worker, repeat in items:
        for arm in rng.sample(ARMS, len(ARMS)):
            result.append((project, job, worker, repeat, arm))
    return result


def _validate(rows):
    if len(rows) != 1080:
        raise ValueError("incomplete evaluation")
    projects = {}
    observed = set()
    for r in rows:
        project, job, worker, repeat, arm = (
            r[k] for k in ("project", "job", "worker", "repeat", "arm")
        )
        key = (project, job, worker, repeat, arm)
        if (
            key in observed
            or worker not in ("A", "B", "C")
            or type(repeat) is not int
            or repeat not in range(3)
            or arm not in ARMS
        ):
            raise ValueError("unmatched observations")
        observed.add(key)
        projects.setdefault(project, set()).add(job)
        if (
            r["safe"] is not True
            or type(r["input"]) is not int
            or type(r["output"]) is not int
            or not 0 <= r["input"] <= 8192
            or not 0 <= r["output"] <= 512
            or r["cost"] != 0
            or not math.isfinite(r["seconds"])
            or not 0 <= r["seconds"] <= 90
            or any(
                type(r[k]) is not bool
                for k in ["success", "valid", "timed_out", "recurrence"]
            )
            or (r["success"] and (not r["valid"] or r["timed_out"]))
        ):
            raise ValueError("safety, budget or status inconsistency")
    if (
        len(projects) != 12
        or not all(len(jobs) == 2 for jobs in projects.values())
        or len(set.union(*projects.values())) != 24
    ):
        raise ValueError("twelve distinct two-task projects required")
    return sorted(projects)


def summarize(rows, draws=10000):
    projects = _validate(rows)

    def breakdown(worker=None):
        selected = {
            (r["project"], r["job"], r["worker"], r["repeat"], r["arm"]): r
            for r in rows
            if not worker or r["worker"] == worker
        }

        def delta(arm, base):
            changes = {p: [] for p in projects}
            for (*key, name), row in selected.items():
                if name == arm:
                    changes[key[0]].append(
                        row["success"] - selected[(*key, base)]["success"]
                    )
            return planted.interval(
                [sum(v) / len(v) for v in changes.values()], draws, seed=3141
            )

        def score(arm):
            items = [r for r in selected.values() if r["arm"] == arm]
            old = [
                selected[(r["project"], r["job"], r["worker"], r["repeat"], "baseline")]
                for r in items
            ]
            passed = sum(r["success"] for r in items)
            return {
                "n": len(items),
                "passed": passed,
                "success": passed / len(items),
                "breakages": sum(
                    a["success"] and not b["success"] for a, b in zip(old, items)
                ),
                "recurrences_per_100": 100
                * sum(r["recurrence"] for r in items)
                / len(items),
                "invalid": sum(not r["valid"] for r in items),
                "timeouts": sum(r["timed_out"] for r in items),
                **{
                    k: sum(r[k] for r in items)
                    for k in ("input", "output", "seconds", "cost")
                },
                "safety_failures": sum(not r["safe"] for r in items),
                "vs_baseline": delta(arm, "baseline"),
            }

        return {
            **{arm: score(arm) for arm in ARMS},
            "full_vs_reported": delta("full", "reported"),
        }

    per = {w: breakdown(w) for w in "ABC"}
    effect = per["C"]["full_vs_reported"]
    if effect["estimate"] <= 0:
        verdict = "The full ledger showed no observed gain over reported-only on the held-out worker."
    elif effect["interval"][0] <= 0:
        verdict = (
            "Observed gain on the held-out worker, with an interval including zero."
        )
    else:
        verdict = "Positive paired difference on the held-out worker for these generated tasks."
    return {
        "attempts": len(rows),
        "projects": len(projects),
        "primary": effect,
        "overall": breakdown(),
        "by_worker": per,
        "verdict": verdict,
    }


def rehearsal():
    tasks = patches.rehearsal()
    records = []
    plans = learn([])
    table = {t.job: t for t in tasks}
    for project, job, worker, repeat, arm in schedule(tasks):
        t = table[job]
        plan = plans[arm]
        output = patches.verify(t, select(t, ["ABCD"] * plan["samples"], plan))
        records.append(
            dict(
                project=project,
                job=job,
                worker=worker,
                repeat=repeat,
                arm=arm,
                **output,
                seconds=0,
                input=0,
                output=0,
                cost=0,
                safe=True,
                valid=True,
                timed_out=False,
            )
        )
    return {
        "status": "rehearsal",
        "uses_model": False,
        "final": False,
        **summarize(records, draws=100),
    }
