"""A single, append-only issue tool over JSON or MCP stdio."""

import json
import sys

from faultbook import store
from faultbook.inputs import parse

FIELDS = ("what_happened", "evidence", "impact", "tried", "can_continue")
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": list(FIELDS),
    "properties": {
        **{
            k: {"type": "string", "minLength": 1, "maxLength": 2000}
            for k in FIELDS[:-1]
        },
        "can_continue": {"type": "boolean"},
    },
}
TOOL = {
    "name": "report_issue",
    "description": "Report a problem. Reporting is expected and never counted against you.",
    "inputSchema": SCHEMA,
}


def report(agent, run_id, issue):
    if (
        not isinstance(issue, dict)
        or set(issue) != set(FIELDS)
        or not isinstance(issue["can_continue"], bool)
        or not all(
            isinstance(issue[k], str) and issue[k].strip() and len(issue[k]) <= 2000
            for k in FIELDS[:-1]
        )
    ):
        raise ValueError("invalid issue")
    row = store.event(agent, run_id, "issue_reported", data=issue)
    store.append(row)
    return row["event_id"]


def handle(req, agent, run_id):
    if (
        not isinstance(req, dict)
        or req.get("jsonrpc") != "2.0"
        or not isinstance(req.get("method"), str)
    ):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32600, "message": "Invalid request"},
        }
    if "id" not in req:
        return None
    reply = {"jsonrpc": "2.0", "id": req["id"]}
    method = req["method"]
    params = req.get("params", {})
    if not isinstance(params, dict):
        return dict(reply, error={"code": -32602, "message": "Invalid parameters"})
    if method == "initialize":
        version = params.get("protocolVersion")
        if version not in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"):
            version = "2025-11-25"
        return dict(
            reply,
            result={
                "protocolVersion": version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "empeiria", "version": "0.2.0"},
            },
        )
    if method == "ping":
        return dict(reply, result={})
    if method == "tools/list":
        return dict(reply, result={"tools": [TOOL]})
    if method == "tools/call":
        if params.get("name") != "report_issue":
            return dict(reply, error={"code": -32602, "message": "Unknown tool"})
        try:
            msg = report(agent, run_id, params.get("arguments"))
            error = False
        except (OSError, ValueError, TypeError):
            msg, error = "Could not record the issue", True
        return dict(
            reply, result={"content": [{"type": "text", "text": msg}], "isError": error}
        )
    return dict(reply, error={"code": -32601, "message": "Unknown method"})


def serve(agent, run_id):
    for line in sys.stdin.buffer:
        try:
            response = handle(parse(line), agent, run_id)
        except (ValueError, RecursionError):
            response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }
        if response:
            print(json.dumps(response), flush=True)
