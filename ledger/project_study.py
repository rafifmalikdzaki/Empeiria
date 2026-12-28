"""Descriptive studies of recorded work, independent of controlled evaluations."""

from collections import Counter

from faultbook.project_id import UNASSIGNED

from . import journal
from .project_events import short
from .projects import version


def _count(value, noun):
    return f"{value} {noun}" + ("" if value == 1 else "s")


def _quote(text):
    excerpt = short(text, 144)
    stop = "" if excerpt.endswith((".", "?", "!", "…", "。", "？", "！")) else "."
    return f"“{excerpt}”{stop}"


def check_totals(stats):
    failures = stats["failed_checks"]
    uncertain = stats["unknown_checks"]
    if not (failures or uncertain):
        return f"{_count(stats['checks'], 'check')} passed."
    parts = []
    if passed := stats["checks"] - failures - uncertain:
        parts.append(f"{_count(passed, 'check')} passed")
    if failures:
        parts.append(f"{_count(failures, 'check')} failed")
    if uncertain:
        parts.append(f"{_count(uncertain, 'check')} returned no verifiable result")
    return (", ".join(parts[:-1]) + " and " if len(parts) > 1 else "") + parts[-1] + "."


def _summary(view, nodes, topics):
    stats = view["stats"]
    sessions = view["runs"]
    study = view["study"]
    if not sessions:
        return
    last = sessions[0]
    evidence = {e["id"]: e for e in view["evidence"]}
    task = next(
        (
            e
            for e in reversed(view["evidence"])
            if e["run"] == last["id"] and e["role"] == "user"
        ),
        None,
    )
    if task:
        yield {
            "kind": "request",
            "text": f"The latest request was {_quote(task['summary'])}",
            "refs": [task["id"]],
        }
    files = [n for n in nodes.values() if n["kind"] == "file"]
    if files:
        names = " and ".join(n["label"] for n in files[:2])
        if len(files) > 2:
            names += f", plus {_count(len(files) - 2, 'other file')}"
        yield {
            "kind": "files",
            "text": f"Recorded edits touched {names}.",
            "refs": [r for n in files for r in n["refs"]],
        }
    if last["answer"]:
        answer = evidence[last["answer"]]
        yield {
            "kind": "answer",
            "text": f"The worker’s latest answer was {_quote(answer['summary'])}",
            "refs": [last["answer"]],
        }

    result = (
        f"exited with code {last['exit_code']}"
        if last["exit_code"] is not None
        else "has no recorded process exit"
    )
    if len(sessions) == 1:
        intro = f"The only recorded session {result}."
    else:
        intro = f"Of {len(sessions)} sessions, {stats['passed']} exited cleanly, {stats['failed']} failed and {stats['unknown']} have no verified exit. The latest session {result}."
    yield {"kind": "outcome", "text": intro, "refs": [s["end"] for s in sessions]}

    if study["topics"]:
        top = study["topics"][0]
        topic = nodes[top["node"]]
        refs = list(topic["refs"])
        count = top["occurrences"]
        times = "once" if count == 1 else f"{count} times"
        where = f"in {_count(top['runs'], 'session')}"
        line = f"“{topic['label']}” appeared {times} {where}."
        if top["runs"] == 1 and count > 1:
            line = f"“{topic['label']}” appeared {times}, all in the same session."
        elif top["runs"] > 1 and stats["passed"]:
            affected = topics[top["node"]]["runs"]
            example = next(
                (
                    s
                    for s in sessions
                    if s["outcome"] == "passed" and s["node"] in affected
                ),
                None,
            )
            if example:
                line += " It also occurred during a run that exited with code 0."
                refs.append(example["end"])
        yield {"kind": "diagnostic", "text": line, "refs": refs, "node": topic["id"]}

    check = next((c for c in study["checks"] if c["recovered"]), None)
    if check:
        node = nodes[check["node"]]
        yield {
            "kind": "checks",
            "text": f"“{node['label']}” failed and later passed in the same session. The order alone cannot establish what fixed it.",
            "refs": [v for pair in check["pairs"] for v in pair],
            "node": node["id"],
        }
    elif stats["checks"]:
        yield {
            "kind": "checks",
            "text": check_totals(stats),
            "refs": [ref for c in study["checks"] for ref in nodes[c["node"]]["refs"]],
        }
    elif stats["files"]:
        yield {
            "kind": "checks",
            "text": "The traces contain no check results for these edits. Verification is unknown.",
            "refs": [
                r for n in nodes.values() if n["kind"] == "file" for r in n["refs"]
            ],
        }

    missing = [t for t in study["topics"] if t["unmatched"]]
    if missing:
        n = stats["unmatched"]
        line = (
            ("One diagnostic has" if n == 1 else f"{n} diagnostics have")
            + " no exact wording match in the corresponding final answer. The worker may have paraphrased."
        )
        yield {
            "kind": "disclosure",
            "text": line,
            "refs": list(
                dict.fromkeys(r for t in missing for r in t["unmatched"] + t["answers"])
            ),
        }
    if stats["incomplete"]:
        yield {
            "kind": "gaps",
            "text": f"Recording gaps affect {_count(stats['incomplete'], 'session')}. The trace may omit actions.",
            "refs": [s["end"] for s in sessions if s["incomplete"]],
        }


def overview(view, topic_sessions, *, snapshots=None):
    study = view["study"]
    sessions = view["runs"]
    checks = study["checks"]
    topics = study["topics"]
    outcomes = Counter(s["outcome"] for s in sessions)
    nodes = {n["id"]: n for n in view["graph"]["nodes"]}
    kinds = Counter(n["kind"] for n in nodes.values())
    view["stats"] = {
        "sessions": len(sessions),
        "agents": kinds["agent"],
        "events": sum(s["events"] for s in sessions),
        "passed": outcomes["passed"],
        "failed": outcomes["failed"],
        "unknown": outcomes["unknown"],
        "incomplete": sum(s["incomplete"] for s in sessions),
        "warnings": sum(s["warnings"] for s in sessions),
        "errors": sum(s["errors"] for s in sessions),
        "files": kinds["file"],
        "tools": kinds["tool"],
        "findings": kinds["fault"],
        "checks": sum(c["passed"] + c["failed"] + c["unknown"] for c in checks),
        "failed_checks": sum(c["failed"] for c in checks),
        "unknown_checks": sum(c["unknown"] for c in checks),
        "recovered": sum(c["recovered"] for c in checks),
        "statements": sum(
            len(n["refs"]) for n in nodes.values() if n["kind"] == "explanation"
        ),
        "reports": sum(s["answer"] is not None for s in sessions),
        "repeated": sum(t["runs"] > 1 for t in topics),
        "unmatched": sum(len(t["unmatched"]) for t in topics),
        "comparable": sum(t["comparable"] for t in topics),
    }
    view["summary"] = list(_summary(view, nodes, topic_sessions))
    if snapshots is None:
        snapshots = journal.rows("project_studies")
    study["snapshots"] = [
        r for r in snapshots if r["record_id"] == view["project"]["id"]
    ]
    return view


def snapshot(view, req):
    key = view["project"]["id"]
    study = view["study"]
    previous = study["snapshots"]
    fingerprint = study["fingerprint"]
    if (
        not view["runs"]
        or key == UNASSIGNED
        or req.get("fingerprint") != fingerprint
        or previous
        and previous[-1]["fingerprint"] == fingerprint
    ):
        raise ValueError("select a changed project and review its current evidence")
    return journal.add(
        "project_studies",
        key,
        {"fingerprint": fingerprint, "stats": view["stats"]},
        expected=version(req),
    )
