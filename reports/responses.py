"""Describe the shape of rejected responses without changing any study score."""

import json
import os
from pathlib import Path

from faultbook.inputs import parse
from studies import audit


def _shape(raw):
    if not raw:
        return "missing"
    # Mirror the frozen controller's limited envelope handling. Only a single
    # object after a prose preface and simple Markdown fences are recognized.
    text = raw.strip()
    preface, marker, body = text.partition("\n{")
    if marker and not any(c in preface for c in "{["):
        text = "{" + body
    try:
        value = parse(
            text.strip()
            .removeprefix("```json")
            .removeprefix("```")
            .removesuffix("```")
            .strip()
        )
    except (TypeError, ValueError):
        return "unparsed"
    if isinstance(value, list):
        return "array"
    if (
        not isinstance(value, dict)
        or not isinstance(value.get("report"), str)
        or not isinstance(value.get("issues"), list)
    ):
        return "schema"
    return "structured"


def count(records):
    fields = (
        "attempts",
        "valid",
        "missing",
        "unparsed",
        "array",
        "schema",
        "invalid_fields",
        "invalid_exit_zero",
        "invalid_at_limit",
        "mentions",
        "unparsed_mentions",
        "issue_events",
    )
    result = {k: dict.fromkeys(fields, 0) for k in ("ordinary", "instrumented")}
    for row, raw in records:
        section = result["instrumented" if row["flag"] else "ordinary"]
        shape = _shape(raw)
        if shape == "structured":
            reason = "valid" if row["valid"] else "invalid_fields"
        elif row["valid"]:
            raise ValueError("unexpected envelope for a validated response")
        else:
            reason = shape
        section["attempts"] += 1
        section[reason] += 1
        section["invalid_exit_zero"] += not row["valid"] and row["exit"] == 0
        section["invalid_at_limit"] += (
            not row["valid"] and row["usage"]["output"] == 512
        )
        section["mentions"] += "report_issue" in raw
        section["unparsed_mentions"] += reason == "unparsed" and "report_issue" in raw
        section["issue_events"] += row["flagged"][1]
    return result


def _records(home, attempts):
    for index in range(1, attempts + 1):
        row = audit.load(home / f"attempt-{index:04d}.json")
        run = audit.stream(home, "task", row["entry"], "event")
        answer = run.rows[-2]["data"]
        if answer.get("source_run") != row["run"] or answer.get("role") != "final":
            raise ValueError("unlinked response")
        yield row, answer["text"]


def report(home):
    verified = audit.report(home)
    data = count(_records(home, verified["attempts"]))
    if (
        any(group["attempts"] != 270 for group in data.values())
        or sum(g["attempts"] - g["valid"] for g in data.values())
        != verified["stats"]["invalid_worker"]
        or data["instrumented"]["issue_events"]
        != verified["stats"]["overall"]["flagged"]["raised"]
    ):
        raise ValueError("response totals differ from the audited study")
    return {"lock_sha256": verified["lock_sha256"], "responses": data}


if __name__ == "__main__":
    root = Path(os.environ.get("FAULT_LEDGER_HOME", Path.home() / ".fault-ledger"))
    print(json.dumps(report(root / "study" / "capture"), indent=2))
