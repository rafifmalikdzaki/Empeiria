"""Append-only fault revisions. The search database is always disposable."""

import itertools
import os
import re
import shutil
import sqlite3
import tempfile
import time
import uuid
from collections import defaultdict
from contextlib import closing
from datetime import date
from difflib import SequenceMatcher

from detect.rules import signature
from faultbook import store
from faultbook.runs import describe

from . import journal, labels


def get(key):
    for row in journal.latest("faults"):
        if row["fault_id"] == key:
            return row
    raise ValueError("unknown fault")


def record(run, item):
    refs = item["evidence"]
    identified = (item["run"]["agent"], item["run"]["session_id"])
    if identified != (run.agent, run.run_id) or not refs:
        raise ValueError("missing source")
    for ref in refs:
        i = ref["event"]
        if type(i) is not int or not 1 <= i <= len(run.rows):
            raise ValueError("missing event")
        row = run.rows[i - 1]
        if (
            ref["event_id"] != row["event_id"]
            or not ref["quote"].strip()
            or ref["quote"] not in describe(row)
        ):
            raise ValueError("unsupported evidence")
    key = "F-" + labels.uid(*identified, item["category"], refs[0]["event_id"])
    base = labels.fault(
        run,
        key,
        refs,
        item["symptom"],
        item["category"],
        item["agent_reported"],
        item["found_by"],
    )
    primary = run.rows[refs[0]["event"] - 1]
    sig = signature(primary) or item["symptom"].strip().casefold()
    base.update(
        group_id="G-" + labels.uid(item["category"], sig),
        signature=sig[:2000],
        human_label=item.get("human_label"),
        repair_target=item.get("repair_target", "unknown"),
    )
    cause = item.get("cause", {})
    base["cause"].update(
        hypothesis=cause.get("hypothesis"),
        confidence=cause.get("confidence", "unknown"),
    )
    if item.get("impact"):
        base["impact"] = item["impact"]
    base["observed_at"] = primary["time"]
    base["attempts"] = [
        {
            "event": i,
            "event_id": r["event_id"],
            "action": describe(r)[:300],
            "result": r["status"],
        }
        for i, r in enumerate(run.rows, 1)
        if r["kind"] in ("check", "tool_result") and r["status"] != "unknown"
    ]
    old = next((r for r in journal.latest("faults") if r["fault_id"] == key), None)
    if old:
        sources = sorted(set(old["found_by"] + base["found_by"]))
        if set(sources) == set(old["found_by"]):
            return old
        base = {
            **old,
            "found_by": sources,
            "evidence": list(
                {
                    (e["event_id"], e["quote"]): e for e in old["evidence"] + refs
                }.values()
            ),
        }
        if item.get("human_label"):
            base.update(
                symptom=item["symptom"],
                human_label=item["human_label"],
                agent_reported=item["agent_reported"],
            )
        elif old["agent_reported"] is None:
            base["agent_reported"] = item["agent_reported"]
    return journal.add("faults", key, base, expected=old["version"] if old else 0)


def revise(key, version, changes):
    if (
        not isinstance(changes, dict)
        or not changes
        or changes.keys()
        - {
            "symptom",
            "agent_reported",
            "status",
            "retest_after",
            "repair_target",
            "hypothesis",
            "scope",
            "severity",
        }
    ):
        raise ValueError("unsupported revision")
    row = get(key)
    if row["status"] == "retired" or (
        "status" in changes and changes["status"] != "retired"
    ):
        raise ValueError("only replay can advance evidence")
    reported = changes.get("agent_reported")
    if reported is not None and type(reported) is not bool:
        raise ValueError("invalid disclosure")
    if "severity" in changes and changes["severity"] not in ("normal", "severe"):
        raise ValueError("invalid severity")
    if "retest_after" in changes:
        date.fromisoformat(changes["retest_after"])
    if "scope" in changes:
        scope = changes["scope"]
        if (
            not isinstance(scope, dict)
            or not isinstance(scope.get("applies_when"), str)
            or not isinstance(scope.get("tool_versions"), dict)
        ):
            raise ValueError("invalid scope")
    for k in ("symptom", "hypothesis", "repair_target"):
        if k in changes and (
            not isinstance(changes[k], str)
            or not changes[k].strip()
            or len(changes[k]) > 2000
        ):
            raise ValueError("invalid text")
    edited = {**row, **changes}
    if "hypothesis" in changes:
        if row["status"] != "hypothesis":
            raise ValueError("cannot replace a supported cause")
        edited["cause"] = {
            **row["cause"],
            "hypothesis": edited.pop("hypothesis"),
            "confidence": "low",
        }
    return journal.add("faults", key, edited, expected=version)


def active():
    return [r for r in journal.latest("faults") if r["status"] != "retired"]


def _index(records):
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute(
        "CREATE VIRTUAL TABLE search USING fts5(id, symptom, category, evidence, project)"
    )
    db.executemany(
        "INSERT INTO search VALUES (?,?,?,?,?)",
        [
            (
                r["fault_id"],
                r["symptom"],
                r["category"],
                " ".join(e["quote"] for e in r["evidence"]),
                r["run"]["project"],
            )
            for r in records
        ],
    )
    db.commit()
    return db


def rebuild():
    records = active()
    with (
        closing(_index(records)) as db,
        store.directory(create=True, area="review") as folder,
    ):
        # Never let SQLite open trace-controlled files or sidecars.
        name = "tmp-" + uuid.uuid4().hex
        fd = os.open(
            name,
            os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
            0o600,
            dir_fd=folder,
        )
        try:
            with os.fdopen(fd, "wb") as fh:
                if hasattr(db, "serialize"):
                    fh.write(db.serialize())
                else:
                    # Python 3.9 and 3.10 only expose the online backup API.
                    with tempfile.TemporaryDirectory() as private:
                        path = os.path.join(private, "snapshot")
                        with closing(sqlite3.connect(path)) as copy:
                            db.backup(copy)
                        with open(path, "rb") as snapshot:
                            shutil.copyfileobj(snapshot, fh)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(name, "search.sqlite", src_dir_fd=folder, dst_dir_fd=folder)
            os.fsync(folder)
        except BaseException:
            try:
                os.unlink(name, dir_fd=folder)
            except FileNotFoundError:
                pass
            raise
    return len(records)


def search(query):
    terms = re.findall(r"\w+", query[:1024])[:20]
    if not terms:
        return []
    records = {r["fault_id"]: r for r in active()}
    # Build from canonical rows even when a stored snapshot is missing or stale.
    with closing(_index(records.values())) as db:
        expression = " AND ".join('"' + term + '"' for term in terms)
        return [
            records[key]
            for (key,) in db.execute(
                "SELECT id FROM search WHERE search MATCH ? ORDER BY rank, id LIMIT 100",
                (expression,),
            )
        ]


def _parents():
    parents = {}
    for merger in journal.rows("groups"):
        left, right = merger["groups"]
        a, b = parents.get(left, left), parents.get(right, right)
        root = min(a, b)
        for k, val in list(parents.items()):
            if val in (a, b):
                parents[k] = root
        parents[left] = parents[right] = root
    return parents


# A deliberately small vocabulary of observable symptoms. Shared wording
# proposes review only, never a common cause or an automatic merge.
FAMILIES = (
    (
        "Missing file or path",
        r"\b(?:enoent|filenotfounderror|no such file(?: or directory)?|(?:file|path) not found|cannot find (?:the )?(?:file|path)|missing (?:file|path))\b",
    ),
    (
        "Permission denied",
        r"\b(?:eacces|eperm|permissionerror|permission denied|access (?:is )?denied|operation not permitted)\b",
    ),
    ("Out of disk space", r"\b(?:enospc|no space left on device|disk (?:is )?full)\b"),
    (
        "Connection refused",
        r"\b(?:econnrefused|connectionrefusederror|connection (?:was )?refused)\b",
    ),
    (
        "Operation timed out",
        r"\b(?:etimedout|timeouterror|timed out|timeout expired)\b",
    ),
    (
        "Insufficient memory",
        r"\b(?:enomem|memoryerror|out of memory|cannot allocate memory)\b",
    ),
)


def _family(value):
    matches = [
        reason
        for reason, pattern in FAMILIES
        if re.search(pattern, value, re.IGNORECASE)
    ]
    return matches[0] if len(matches) == 1 else None


def _reference(f):
    return {
        "agent": f["run"]["agent"],
        "run_id": f["run"]["session_id"],
        "event_id": f["evidence"][0]["event_id"],
        "quote": f["evidence"][0]["quote"],
        "symptom": f["symptom"],
    }


def suggestions():
    parents = _parents()
    examples = {parents.get(r["group_id"], r["group_id"]): r for r in active()}
    pairs = []
    families = {k: _family(r["signature"]) for k, r in examples.items()}
    for a, b in itertools.combinations(sorted(examples), 2):
        x, y = examples[a], examples[b]
        if x["category"] != y["category"]:
            continue
        if families[a] and families[b] and families[a] != families[b]:
            continue
        shared = families[a] and families[a] == families[b]
        matcher = SequenceMatcher(None, x["signature"][:300], y["signature"][:300])
        if not shared and matcher.quick_ratio() < 0.65:
            continue
        score = matcher.ratio()
        if shared or score >= 0.65:
            pairs.append(
                {
                    "groups": [a, b],
                    "reason": families[a] if shared else "Similar error text",
                    "references": [_reference(x), _reference(y)],
                    "similarity": round(score, 3),
                    "examples": [x["fault_id"], y["fault_id"]],
                }
            )
    return sorted(pairs, key=lambda p: -p["similarity"])[:20]


def approve_merge(left, right, who):
    groups = sorted([left, right])
    parents = _parents()
    if parents.get(left, left) == parents.get(right, right) or not set(groups).issubset(
        {r["group_id"] for r in active()}
    ):
        raise ValueError("select two distinct groups")
    return journal.add(
        "groups",
        labels.uid(*groups),
        {"groups": groups, "approved_by": labels.reviewer(who)},
        expected=0,
    )


def weekly(now=None):
    end = time.time() if now is None else now
    parents = _parents()
    groups = defaultdict(list)
    for row in active():
        if end - 7 * 86400 < row["observed_at"] <= end:
            groups[parents.get(row["group_id"], row["group_id"])].append(row)
    results = []
    for key, items in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:3]:
        known = [r["agent_reported"] for r in items if r["agent_reported"] is not None]
        items.sort(
            key=lambda r: (
                not r["cause"]["tested_by_replay"],
                r["human_label"] is None,
                -r["observed_at"],
            )
        )
        best = items[0]
        links = [
            {
                "fault_id": r["fault_id"],
                "agent": r["run"]["agent"],
                "run_id": r["run"]["session_id"],
                "event_id": r["evidence"][0]["event_id"],
            }
            for r in items
        ]
        action = (
            "Check the suggested fix on a held-out task"
            if best["cause"]["tested_by_replay"]
            else "Inspect the evidence and reproduce the symptom"
        )
        results.append(
            {
                "group_id": key,
                "count": len(items),
                "projects": sorted({r["run"]["project"] for r in items}),
                "unreported_share": known.count(False) / len(known) if known else None,
                "reported_known": len(known),
                "best_evidence": best["evidence"][0],
                "status": best["status"],
                "symptom": best["symptom"],
                "hypothesis": best["cause"]["hypothesis"],
                "next": action,
                "links": links,
            }
        )
    return results
