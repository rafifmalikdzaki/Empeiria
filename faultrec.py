#!/usr/bin/env python3
"""Empeiria | Faultbook, agent-neutral recorder. Python 3.9+, standard library only.

faultrec.py run --agent NAME -- COMMAND...   wrap any command-line agent
faultrec.py hook --agent NAME                translate one hook event (stdin)
faultrec.py event                            accept one neutral event (stdin)
faultrec.py import-atif PATH                 import ATIF 1.8 or 2.0 (- for stdin)
faultrec.py timeline RUN_ID                  inspect a run (--latest or --list)
"""

import argparse
import re
import sys
import zlib

from faultbook import project_id
from faultbook.capture import run
from faultbook.inputs import bounded_read, parse
from faultbook.store import append, event, write

# Hook names that mean the same thing in different agents.
END = {"SessionEnd", "sessionEnd"}
TURN = {"Stop", "stop", "AfterAgent", "SubagentStop", "subagentStop"}
FAILED = {"PostToolUseFailure", "postToolUseFailure"}
TOOL = {"PostToolUse", "postToolUse", "AfterTool"} | FAILED


def tool_status(name, result):
    """Return error only on explicit evidence; otherwise ok or unknown."""
    if name in FAILED:
        return "error"
    if isinstance(result, dict):
        if (
            result.get("error")
            or result.get("is_error") is True
            or result.get("isError") is True
        ):
            return "error"
        for key in ("exit_code", "exitCode"):
            if type(result.get(key)) is int:
                return "error" if result[key] else "ok"
    if isinstance(result, str):
        # Some hooks use a dedicated first line instead of a structured code.
        code = re.fullmatch(
            r"(?i)exit(?:ed with)? code:?\s+(-?\d+)", result.partition("\n")[0].strip()
        )
        if code:
            return "error" if int(code[1]) else "ok"
    return "unknown"


def hook(agent, raw, project=None):
    tag = project_id.tag(project)
    name = raw.get("hook_event_name", "")
    run_id = raw.get("session_id") or raw.get("conversation_id")
    if not run_id:
        raise ValueError("hook event has no session id")
    if name in TOOL:
        result = raw.get("tool_response", raw.get("tool_output", raw.get("error")))
        from adapters import hook_fields

        status = tool_status(name, result)
        fields, changed = hook_fields(raw, status)
        write(agent, run_id, "tool_result", status, "hook", **fields, **tag)
        if changed:
            write(agent, run_id, "file_change", "unknown", "hook", paths=changed, **tag)
    elif name in TURN:
        message = raw.get("last_assistant_message")
        fields = {"native": raw}
        if isinstance(message, str):
            fields.update(
                text=message,
                role="assistant" if "subagent" in name.lower() else "final",
            )
        write(agent, run_id, "message", "unknown", "hook", **fields, **tag)
    elif name in END:
        write(agent, run_id, "run_end", "unknown", "hook", native=raw, **tag)
    else:
        write(agent, run_id, "output", "unknown", "hook", native=raw, **tag)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="mode", required=True)
    for mode in ("run", "hook"):
        commands.add_parser(mode).add_argument("--agent", required=True)
        commands.choices[mode].add_argument(
            "--project", help="group under a local project name"
        )
    commands.choices["run"].add_argument("command", nargs=argparse.REMAINDER)
    commands.add_parser("event")
    commands.add_parser("import-atif", help="import local ATIF sessions").add_argument(
        "path", help="local file, or - for standard input"
    )
    view = commands.add_parser("timeline", help="read recorded evidence")
    choice = view.add_mutually_exclusive_group(required=True)
    choice.add_argument("run_id", nargs="?")
    choice.add_argument("--latest", action="store_true", help="last modified run")
    choice.add_argument(
        "--list", action="store_true", help="list local runs, newest first"
    )
    view.add_argument("--agent", help="filter by agent or disambiguate a shared ID")
    view.add_argument(
        "--full", action="store_true", help="show complete stored event data"
    )
    args = parser.parse_args()
    if args.mode == "run":
        command = args.command[1:] if args.command[:1] == ["--"] else args.command
        if not command:
            parser.error("run needs a command after --")
        return run(args.agent, command, args.project)
    try:
        if args.mode == "timeline":
            from faultbook.timeline import timeline

            return timeline(args)
        if args.mode == "import-atif":
            from faultbook.atif import import_atif

            import_atif(args.path)
            return 0
        raw = parse(bounded_read(sys.stdin.buffer))
        if args.mode == "hook":
            hook(args.agent, raw, args.project)
        else:
            data = raw.get("data", {})
            if not isinstance(data, dict):
                raise ValueError("expected event data object")
            append(
                event(
                    raw["agent"],
                    raw["run_id"],
                    raw["kind"],
                    raw.get("status", "unknown"),
                    data=data,
                )
            )
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OSError,
        RecursionError,
        OverflowError,
        EOFError,
        zlib.error,
    ):
        if args.mode == "hook":
            return 0
        print(
            f"faultrec: invalid {args.mode} input or unavailable ledger",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
