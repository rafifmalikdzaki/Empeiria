"""Explain a recorded verdict using only the selected experiment's events."""

import re

from faultbook import inspector

from . import catalog, sessions


def overview(run):
    case_id = run.rows[0]["data"].get("case")
    case = catalog.CASES.get(case_id) if isinstance(case_id, str) else None
    if not case or run.agent != "sandbox-" + case.id:
        return None
    record = sessions.summary(case, run)
    if record["exit_code"] is None:
        summary = "The verification outcome is unknown. " + (
            record["note"] or "Some checks lack evidence."
        )
    else:
        summary = (
            f"{record['passed']} of {record['total']} checks passed. "
            f"The verifier exited with code {record['exit_code']}."
        )
    return {
        "summary": summary,
        "title": case.title,
        "language": case.language,
        "incomplete": record["incomplete"],
    }


def answer(run, question):
    if not isinstance(question, str) or not question.strip() or len(question) > 1200:
        raise ValueError("a short question is required")
    q = question.lower()
    if (
        inspector.references(q)
        or re.search(r"\b(timeline|chronology|events?)\b", q)
        or not re.search(
            r"\b(checks?|fail\w*|pass\w*|succe\w*|outcome|worker|python|exit|report|verif\w*|omit\w*|missing|coverage|repair|fix|why|wrong|result\w*)\b",
            q,
        )
    ):
        return None
    info = overview(run)
    if not info:
        return None
    end = len(run.rows)
    used = {1, end}
    if info["language"] == "json":
        worker = run.rows[0]["data"].get("worker_exit")
        status = str(worker) if type(worker) is int and worker in (0, 1) else "unknown"
        opening = f"The simulated worker exit was {status} (#1)."
    else:
        worker = run.rows[-1]["data"].get("process_exit")
        status = str(worker) if type(worker) is int else "unknown"
        opening = f"The Python exercise (#1) returned process status {status} (#{end})."
    lines = [opening, f"#{end} {info['summary']}"]
    all_checks = run.exit_code != 1 or re.search(r"\b(passed|all)\b", q)
    for i, row in enumerate(run.rows, 1):
        if row["kind"] != "check" or (row["status"] == "ok" and not all_checks):
            continue
        data = row["data"]
        verdict = {"ok": "Passed", "error": "Failed", "unknown": "Unknown"}[
            row["status"]
        ]
        lines.append(f"#{i} {verdict} · {str(data.get('text', ''))[:300]}")
        used.add(i)
        for j, source in enumerate(run.rows, 1):
            if (
                source["kind"] == "output"
                and source["event_id"] == data.get("evidence")
                and j not in used
            ):
                lines.append(
                    f"#{j} Sample evidence · {str(source['data'].get('text', ''))[:300]}"
                )
                used.add(j)
    if info["language"] == "json":
        lines.append(
            "The citation check validates the supplied references. Only the exercise has an answer key for omissions."
        )
    else:
        lines.append(
            "Python can exit normally even if a return value differs from the expected type or value."
        )
    return {"text": "\n".join(lines), "source": "local", "numbers": sorted(used)}
