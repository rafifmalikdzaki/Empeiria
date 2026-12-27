"""Translate agent-specific evidence. No dynamic imports from trace values."""

import json
from importlib.resources import files
from pathlib import Path

from faultbook.inputs import parse

from . import streams

_PROFILES = {
    "codex": streams.codex,
    "claude": streams.claude,
    "opencode": streams.opencode,
}


def profile_for(rows):
    for row in rows:
        cmd = row["data"].get("command")
        if (
            row["kind"] == "run_start"
            and isinstance(cmd, list)
            and cmd
            and isinstance(cmd[0], str)
        ):
            name = Path(cmd[0]).name
            if name in _PROFILES:
                return name
    return rows[0]["agent"] if rows else ""


def visibility(name):
    if name not in _PROFILES:
        return {}
    return json.loads(
        files("adapters").joinpath(name).joinpath("visibility.json").read_text()
    )["can_see"]


def project(rows, profile=None):
    """Keep original event IDs. A packed output event can yield several lines."""
    decoder = _PROFILES.get(profile if profile is not None else profile_for(rows))
    if not decoder:
        return rows
    output = []
    for row in rows:
        data = row["data"]
        if (
            row["kind"] != "output"
            or row["capture"] != "wrapper"
            or data.get("stream") != "stdout"
            or not isinstance(data.get("text"), str)
        ):
            output.append(row)
            continue
        for line in data["text"].splitlines() or [""]:
            try:
                fields = decoder(streams.obj(parse(line)))
            except (ValueError, RecursionError, OverflowError):
                fields = None
            if fields:
                kind, status, detail = fields
                output.append(dict(row, kind=kind, status=status, data=detail))
            else:
                output.append(dict(row, data=dict(data, text=line)))
    return output


def hook_fields(raw, status):
    tool = raw.get("tool_name")
    response = raw.get("tool_response", raw.get("tool_output", raw.get("error")))
    fields = {
        "native": raw,
        "name": tool,
        "arguments": raw.get("tool_input"),
        "output": response,
    }
    changed = []
    if status != "error":
        if (
            tool in ("Write", "Edit", "MultiEdit")
            and isinstance(response, dict)
            and response.get("filePath")
        ):
            changed = [response["filePath"]]
        elif (
            tool == "apply_patch"
            and isinstance(response, str)
            and response.startswith("Success. Updated the following files:\n")
        ):
            changed = [
                s[2:]
                for s in response.splitlines()[1:]
                if s.startswith(("M ", "A ", "D "))
            ]
    return fields, changed
