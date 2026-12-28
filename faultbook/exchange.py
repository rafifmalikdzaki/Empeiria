"""Export the observable parts of one local run as an ATIF v2 trajectory."""

import json
import uuid
from datetime import datetime, timezone

from . import project_id
from .atif import CURRENT, NAMESPACE
from .redact import clean, text
from .runs import describe


def _time(row):
    if row["capture"] == "import" and not row["data"].get("source", {}).get(
        "timestamp"
    ):
        return None
    return (
        datetime.fromtimestamp(row["time"], timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _string(value):
    if isinstance(value, str):
        return text(value)
    return text(json.dumps(clean(value), ensure_ascii=False, allow_nan=False))


def _step(row, number, stamp):
    role = row["data"].get("role")
    data = row["data"]
    details = {"step_id": number, "event_ids": [row["event_id"]]}
    if stamp:
        details["start_time"] = stamp
    if row["kind"] == "message" and role in (
        "user",
        "agent",
        "system",
        "final",
        "assistant",
    ):
        details["source"] = role if role in ("user", "system") else "agent"
        details["content"] = [{"type": "text", "text": _string(data.get("text", ""))}]
        details["extensions"] = {NAMESPACE: {"role": role}}
    elif row["kind"] == "tool_result":
        key = f"action-{number}"
        action = {
            "action_id": key,
            "name": _string(data.get("name") or "unknown"),
            "event_ids": [row["event_id"]],
            "output": [{"type": "text", "text": _string(data.get("output", ""))}],
        }
        if row["status"] in ("error", "ok"):
            action["errored"] = row["status"] == "error"
        details.update(
            source="agent",
            content=[{"type": "action", "action_id": key}],
            actions=[action],
            extensions={
                NAMESPACE: {
                    "projection": "action only",
                    "inference_boundary_known": False,
                }
            },
        )
    else:
        return None
    return details


def render(run):
    """Keep recorder observations out of the message context visible to the worker."""
    if run.damaged:
        raise ValueError("repair damaged input before export")
    tid = uuid.uuid5(
        uuid.NAMESPACE_URL, NAMESPACE + "/" + run.agent + "/" + run.run_id
    ).hex
    records = []
    count = 0
    for row in run.facts:
        if row["kind"] in ("run_start", "run_end"):
            continue
        stamp = _time(row)
        step = _step(row, count + 1, stamp)
        if step:
            records.append({"type": "step", "trajectory_id": tid, "step": step})
            count += 1
        else:
            data = {
                "format": "observation/1",
                "kind": row["kind"],
                "event_id": row["event_id"],
                "status": row["status"],
                "text": describe(row),
            }
            if stamp:
                data["timestamp"] = stamp
            if row["data"].get("stream") in ("stdout", "stderr"):
                data["stream"] = row["data"]["stream"]
            records.append(
                {
                    "type": "extension",
                    "trajectory_id": tid,
                    "extension": {"namespace": NAMESPACE, "data": data},
                }
            )
    meta = {
        "type": "meta",
        "meta": {"schema_version": CURRENT, "document_type": "trajectories"},
    }
    origin = {
        "capture": run.capture,
        "incomplete": run.incomplete,
        "source_format": "fault-event/1",
    }
    if run.exit_code is not None:
        origin["process_exit"] = run.exit_code
    if run.rows:
        origin.update(project_id.tag(run.rows[0]["data"].get("project")))
    trajectory = {
        "agent": {"name": run.agent},
        "step_count": count,
        "extensions": {NAMESPACE: origin},
    }
    if count:
        trajectory["first_step_id"] = 1
    start = {"type": "trajectory", "trajectory_id": tid, "trajectory": trajectory}
    return "".join(
        json.dumps(
            clean(obj, truncate=False),
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
        for obj in [meta, start, *records]
    )
