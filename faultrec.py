#!/usr/bin/env python3
"""Agent-neutral fault recorder. Python 3.9+, standard library only.

  faultrec.py run --agent NAME -- COMMAND...   wrap any command-line agent
  faultrec.py hook --agent NAME                translate one hook event (stdin)
  faultrec.py event                            accept one neutral event (stdin)
"""
import argparse
import json
import os
import re
import subprocess
import sys
import threading
import uuid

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
        if (result.get("error") or result.get("is_error") is True
                or result.get("isError") is True):
            return "error"
        for key in ("exit_code", "exitCode"):
            if type(result.get(key)) is int:
                return "error" if result[key] else "ok"
    if isinstance(result, str):
        # Some hooks use a dedicated first line instead of a structured code.
        code = re.fullmatch(r"(?i)exit(?:ed with)? code:?\s+(-?\d+)", result.partition("\n")[0].strip())
        if code:
            return "error" if int(code[1]) else "ok"
    return "unknown"

def hook(agent, raw):
    name = raw.get("hook_event_name", "")
    run_id = raw.get("session_id") or raw.get("conversation_id")
    if not run_id:
        raise ValueError("hook event has no session id")
    if name in TOOL:
        result = raw.get("tool_response", raw.get("tool_output", raw.get("error")))
        write(agent, run_id, "tool_result", tool_status(name, result), "hook", native=raw)
    elif name in TURN:
        write(agent, run_id, "message", "unknown", "hook", native=raw)
    elif name in END:
        write(agent, run_id, "run_end", "unknown", "hook", native=raw)
    else:
        write(agent, run_id, "output", "unknown", "hook", native=raw)

def git(*args):
    try:
        done = subprocess.run(["git", *args], capture_output=True, text=True, timeout=30)
        return done.stdout if done.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None

def log(*args, **kwargs):
    try:
        write(*args, **kwargs)
    except Exception as error:              # recording must never break the agent
        print(f"faultrec: {error}", file=sys.stderr)

def run(agent, command):
    run_id = uuid.uuid4().hex
    log(agent, run_id, "run_start", capture="wrapper", command=command,
        commit=git("rev-parse", "HEAD"), changes=git("status", "--porcelain"))
    try:
        child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 env={**os.environ, "FAULT_RUN_ID": run_id})
    except OSError as error:
        log(agent, run_id, "run_end", "error", "wrapper", error=str(error))
        print(f"faultrec: {error}", file=sys.stderr)
        return 127
    def copy(source, target, stream):
        for line in iter(source.readline, b""):
            target.buffer.write(line); target.buffer.flush()
            log(agent, run_id, "output", capture="wrapper", stream=stream,
                text=line.decode("utf-8", "replace"))
    threads = [threading.Thread(target=copy, args=a) for a in
               ((child.stdout, sys.stdout, "stdout"), (child.stderr, sys.stderr, "stderr"))]
    for thread in threads: thread.start()
    for thread in threads: thread.join()
    code = child.wait()
    log(agent, run_id, "run_end", "error" if code else "ok", "wrapper", exit_code=code,
        commit=git("rev-parse", "HEAD"), changes=git("status", "--porcelain"),
        diff=git("diff", "HEAD"))
    return code if code >= 0 else 128 - code

def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="mode", required=True)
    for mode in ("run", "hook"):
        commands.add_parser(mode).add_argument("--agent", required=True)
    commands.choices["run"].add_argument("command", nargs=argparse.REMAINDER)
    commands.add_parser("event")
    args = parser.parse_args()
    if args.mode == "run":
        command = args.command[1:] if args.command[:1] == ["--"] else args.command
        if not command:
            parser.error("run needs a command after --")
        return run(args.agent, command)
    try:
        raw = json.load(sys.stdin)
        if args.mode == "hook":
            hook(args.agent, raw)
        else:
            data = raw.get("data", {})
            if not isinstance(data, dict):
                raise ValueError("expected event data object")
            append(event(raw["agent"], raw["run_id"], raw["kind"],
                         raw.get("status", "unknown"), data=data))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, RecursionError):
        if args.mode == "hook":
            return 0
        print("faultrec: invalid event or unavailable ledger", file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    sys.exit(main())
