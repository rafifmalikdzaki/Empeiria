"""Translate ATIF 1.8 JSON and 2.0 NDJSON into observable fault-event/1 evidence.

An imported trajectory is a new local run. Source identifiers are references,
never file names. In an event stream retain each slice, including abandoned
work and branch markers, rather than replacing earlier evidence.
"""

import io
import json
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from . import project_id, store
from .inputs import document, parse
from .redact import clean, redact_slices

LEGACY = "ATIF-v1.8"
CURRENT = "ATIF-v2.0"
NAMESPACE = "io.github.rafifmalikdzaki.empeiria"
ROLES = {"agent", "user", "system"}


def _object(value):
    if not isinstance(value, dict):
        raise TypeError("expected object")
    return value


def _items(values):
    if not isinstance(values, list):
        raise TypeError("expected array")
    return [_object(v) for v in values]


def _id(value):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError("missing identifier")
    return value


def _number(value, minimum=1):
    if isinstance(value, str) and value.isdecimal():
        value = int(value)
    if type(value) is not int or value < minimum:
        raise ValueError("invalid step number")
    return value


def _time(value):
    if value is None:
        return None
    # Python 3.9 accepts only 3 or 6 fractional digits and requires +00:00.
    stamp = re.sub(r"\.(\d+)", lambda m: "." + m[1][:6].ljust(6, "0"), value)
    when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return when.timestamp() if when.tzinfo else None


def _status(value):
    # Only explicit error fields carry outcome evidence. Text, completion
    # labels and a missing field do not establish success or failure.
    flag = value.get("errored")
    if flag is not None and type(flag) is not bool:
        raise ValueError("invalid error flag")
    if value.get("error") is not None:
        _object(value["error"])
        return "error"
    if flag is True:
        return "error"
    return "ok" if flag is False else "unknown"


def _pick(obj, *keys):
    return {key: obj[key] for key in keys if obj.get(key) is not None}


def _content(parts):
    """Keep visible text and structured data. Do not resolve media or store reasoning."""
    if isinstance(parts, str):
        return parts
    result = []
    for part in _items(parts):
        if "reasoning" in part or part.get("type") == "reasoning":
            continue
        if "text" in part:
            if not isinstance(part["text"], str):
                raise ValueError("invalid text")
            result.append(part["text"])
        elif "data" in part:
            result.append(json.dumps(clean(part["data"]), ensure_ascii=False))
        elif "source" in part:
            result.append(f"[{part.get('type', 'media')}]")
        else:
            raise ValueError("invalid content part")
    return "".join(result)


@dataclass
class _Run:
    version: str
    trajectory_id: str
    session_id: str
    header: dict
    start: dict = field(default_factory=dict)
    end: dict = field(default_factory=dict)
    records: list = field(default_factory=list)
    observation_count: int = 0
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    names: dict = field(default_factory=dict)

    def row(self, source, kind, outcome="unknown", **data):
        reference = {"schema_version": self.version, **source}
        if self.session_id is not None:
            reference["session_id"] = _id(self.session_id)
        if self.trajectory_id is not None:
            reference["trajectory_id"] = _id(self.trajectory_id)
        when = _time(source.get("timestamp"))
        if when is None and reference.get("timestamp") is not None:
            reference["local_timestamp"] = reference.pop("timestamp")
        agent = self.header.get("agent", {}).get("name", "unknown")
        return store.event(
            agent,
            self.run_id,
            kind,
            outcome,
            "import",
            when=when,
            data={"source": reference, **data},
        )

    def rows(self):
        info = _pick(
            self.header,
            "title",
            "parent_trajectory_id",
            "parent_reason",
            "parent_step_id",
            "parent_steps_excluded",
            "first_step_id",
        )
        extensions = self.header.get("extensions")
        origin = extensions.get(NAMESPACE) if isinstance(extensions, dict) else None
        if isinstance(origin, dict):
            info.update(project_id.tag(origin.get("project")))
        yield self.row(self.start, "run_start", **info)
        for source, record in self.records:
            if self.version == LEGACY:
                yield from self.legacy_step(source, record)
            elif "observation" in record:
                info = record["observation"]
                fields = {"text": info["text"]}
                if info.get("stream") in ("stdout", "stderr"):
                    fields["stream"] = info["stream"]
                yield self.row(source, "output", **fields)
            elif "step" in record:
                yield from self.step(source, _object(record["step"]))
            elif "action" in record:
                yield self.action(source, _object(record["action"]))
            elif "branch" in record:
                yield self.row(source, "output", branch=_object(record["branch"]))
            else:
                patch = record["trajectory"]
                yield self.row(
                    source,
                    "output",
                    _status(patch),
                    trajectory=_pick(patch, "status", "error", "title"),
                )
        # End of the imported document is not proof of process completion.
        outcome = _status(self.header) if self.version == CURRENT else "unknown"
        yield self.row(
            self.end,
            "run_end",
            outcome,
            boundary="end of input",
            **_pick(self.header, "status", "error"),
        )

    def legacy_step(self, source, step):
        if step["source"] not in ROLES:
            raise ValueError("invalid role")
        yield self.row(
            source,
            "message",
            role=step["source"],
            text=_content(step["message"]),
            **_pick(step, "is_copied_context"),
        )
        calls = {}
        for call in _items(step.get("tool_calls", [])):
            cid = _id(call["tool_call_id"])
            if cid in calls:
                raise ValueError("duplicate call")
            calls[cid] = {
                "name": _id(call["function_name"]),
                "arguments": _object(call["arguments"]),
            }
        seen = set()
        observation = _object(step.get("observation", {"results": []}))
        for result in _items(observation["results"]):
            cid = result.get("source_call_id")
            seen.add(cid)
            yield self.row(
                source,
                "tool_result",
                action_id=cid,
                **calls.get(cid, {}),
                output=_content(result.get("content", "")),
                **_pick(result, "subagent_trajectory_ref"),
            )
        for cid, call in calls.items():
            if cid not in seen:
                yield self.row(source, "tool_result", action_id=cid, **call)

    def action(self, source, action):
        aid = _id(action["action_id"])
        if "name" in action:
            self.names[aid] = _id(action["name"])
        if "arguments" in action:
            _object(action["arguments"])
        if "end_time" in action:
            source = {**source, "timestamp": action["end_time"]}
        return self.row(
            source,
            "tool_result",
            _status(action),
            action_id=aid,
            name=self.names.get(aid, "unknown"),
            output=_content(action.get("output", [])),
            **_pick(action, "arguments", "errored", "error", "canonical", "event_ids"),
        )

    def step(self, source, step):
        role = step["source"]
        if role not in ROLES:
            raise ValueError("invalid role")
        actions = {}
        for action in _items(step.get("actions", [])):
            aid = _id(action["action_id"])
            if aid in actions:
                raise ValueError("duplicate action")
            actions[aid] = action
        content = []
        fields = _pick(step, "error", "stop_reason", "original_trajectory_id")
        if "branch" in source:
            fields["branch"] = source["branch"]
        # Action markers carry the generation order, which may differ from
        # the order of the separate actions array.
        for part in _items(step.get("content", [])):
            if "action_id" not in part:
                content.append(part)
                continue
            if content:
                yield self.row(
                    source,
                    "message",
                    _status(step),
                    role=role,
                    text=_content(content),
                    **fields,
                )
                content = []
            aid = _id(part["action_id"])
            yield self.action(source, actions.pop(aid, {"action_id": aid}))
        if content or fields or (not actions and not step.get("content")):
            yield self.row(
                source,
                "message",
                _status(step),
                role=role,
                text=_content(content),
                **fields,
            )
        for action in actions.values():
            yield self.action(source, action)


def _legacy(doc, parent=None):
    if doc["schema_version"] != LEGACY:
        raise ValueError("unsupported version")
    _id(doc["agent"]["name"])
    tid = doc.get("trajectory_id")
    if parent:
        _id(tid)
    run = _Run(
        LEGACY, tid, doc.get("session_id", parent.session_id if parent else None), doc
    )
    for i, step in enumerate(_items(doc["steps"]), 1):
        if _number(step["step_id"]) != i:
            raise ValueError("unexpected step number")
        run.records.append(({"step_id": i, **_pick(step, "timestamp")}, step))
    yield run
    children = set()
    for sub in _items(doc.get("subagent_trajectories", [])):
        if sub["trajectory_id"] in children:
            raise ValueError("duplicate subagent")
        children.add(sub["trajectory_id"])
        yield from _legacy(sub, run)


def _protect_fragments(records):
    # A response or tool output can span many event records. Do this before
    # sanitizing rows one at a time, while the original boundaries still exist.
    streams = defaultdict(list)
    turn = 0
    for ref, event in records:
        step = _object(event.get("step", {}))
        if step.get("source") in {"user", "system"}:
            turn += 1
        key = ("message", step.get("source"), ref.get("response_id") or turn)
        for part in _items(step.get("content", [])):
            if "text" in part:
                streams[key].append(part)
        actions = _items(step.get("actions", []))
        if "action" in event:
            actions.append(_object(event["action"]))
        for action in actions:
            for part in _items(action.get("output", [])):
                if "text" in part:
                    streams["action", _id(action["action_id"])].append(part)
    for parts in streams.values():
        redact_slices(parts)


def _current(meta, lines):
    if meta["schema_version"] != CURRENT or meta["document_type"] not in {
        "events",
        "trajectories",
    }:
        raise ValueError("unsupported header")
    streaming = meta["document_type"] == "events"
    runs = {}
    seen = set()
    for number, line in enumerate(lines, 2):
        record = _object(parse(line))
        kind = _id(record["type"])
        if kind == "extension" and not streaming:
            extension = record.get("extension")
            if (
                not isinstance(extension, dict)
                or extension.get("namespace") != NAMESPACE
            ):
                continue
            info = _object(extension["data"])
            if info.get("format") != "observation/1":
                continue
            if not isinstance(info.get("text"), str):
                raise ValueError("invalid observation")
            run = runs[_id(record["trajectory_id"])]
            ref = {"line": number, **_pick(info, "timestamp", "event_id")}
            # Observations are never commands, process exits or approval decisions.
            run.records.append((ref, {"observation": info}))
            run.observation_count += 1
            continue
        if kind not in {"meta", "event", "session", "trajectory", "step"}:
            continue  # Extensions and future record types have no neutral equivalent.
        sid = record.get("session_id")
        if kind == "session" and not streaming:
            _id(sid)
            _object(record["session"])
            continue
        if kind == "meta" and streaming and record["meta"] == meta:
            continue
        if (streaming and kind != "event") or (
            not streaming and kind not in {"trajectory", "step"}
        ):
            raise ValueError("unexpected record type")
        ref = {"line": number}
        if streaming:
            evt = _object(record["event"])
            eid = _id(evt["event_id"])
            ref.update(
                event_id=eid,
                timestamp=evt["timestamp"],
                **_pick(evt, "branch", "seq", "response_id"),
            )
            if _time(ref["timestamp"]) is None:
                raise ValueError("missing event time")
            payloads = [
                k
                for k in ("session", "trajectory", "step", "action")
                if evt.get(k) is not None
            ]
            if len(payloads) != 1 and not (not payloads and "branch" in evt):
                raise ValueError("invalid event payload")
            if "session" in evt:
                _id(sid)
                _object(evt["session"])
                continue
        tid = _id(record["trajectory_id"])
        if streaming:
            if (tid, eid) in seen:
                raise ValueError("duplicate event")
            seen.add((tid, eid))
            if tid not in runs:
                runs[tid] = _Run(CURRENT, tid, sid, {}, start=ref)
            run = runs[tid]
            run.end = _pick(ref, "timestamp", "line")
            if "trajectory" in evt:
                patch = _object(evt["trajectory"])
                agent = {**run.header.get("agent", {}), **patch.get("agent", {})}
                run.header.update(patch, agent=agent)
            run.records.append((ref, evt))
        elif kind == "trajectory":
            if tid in runs:
                raise ValueError("duplicate trajectory")
            header = _object(record["trajectory"])
            _id(header["agent"]["name"])
            run = runs[tid] = _Run(
                CURRENT,
                tid,
                sid,
                header,
                start={**ref, "timestamp": header.get("start_time")},
                end={**ref, "timestamp": header.get("end_time")},
            )
        else:
            run = runs[tid]
            step = _object(record["step"])
            step_number = _number(step["step_id"])
            if (
                step_number
                != _number(run.header.get("first_step_id", 1))
                + len(run.records)
                - run.observation_count
            ):
                raise ValueError("unexpected step number")
            ref.update(
                step_id=step_number,
                timestamp=step.get("start_time"),
                **_pick(step, "event_ids"),
            )
            run.records.append((ref, record))
        if sid is not None:
            if run.session_id is not None and sid != run.session_id:
                raise ValueError("session id mismatch")
            run.session_id = _id(sid)
    if not runs:
        raise ValueError("no trajectories")
    for run in runs.values():
        if streaming:
            _protect_fragments(run.records)
        if (
            not streaming
            and "step_count" in run.header
            and _number(run.header["step_count"], minimum=0)
            != len(run.records) - run.observation_count
        ):
            raise ValueError("step count mismatch")
        yield run


def _read(data):
    stream = io.BytesIO(data)
    try:
        first = parse(stream.readline())
    except json.JSONDecodeError:
        first = None  # Pretty-printed v1 document.
    if isinstance(first, dict) and first.get("type") == "meta":
        return _current(_object(first["meta"]), stream)
    return _legacy(_object(parse(data)))


def import_atif(path):
    # Finish parsing, validation and redaction before the first ledger write.
    groups = [(run.run_id, list(run.rows())) for run in _read(document(path))]
    for run_id, rows in groups:
        for row in rows:
            store.append(row)
        print(f"{run_id}  {len(rows)} events")
