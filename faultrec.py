#!/usr/bin/env python3
"""Agent-neutral fault recorder. Python 3.9+, standard library only.

  faultrec.py run --agent NAME -- COMMAND...   wrap any command-line agent
  faultrec.py hook --agent NAME                translate one hook event (stdin)
  faultrec.py event                            accept one neutral event (stdin)
"""
import argparse, hashlib, json, os, re, subprocess, sys, threading, time, uuid
from pathlib import Path

KINDS = {"run_start", "run_end", "message", "tool_result", "check", "file_change",
         "issue_reported", "output"}
STATUSES = {"ok", "error", "unknown"}
LIMIT = 20_000
SECRET_KEY = re.compile(r"(?i)api[_-]?key|secret|passw|authorization|(^|[_-])token$")
SECRETS = [
    (re.compile(r"(?i)([\w-]*(?:api[_-]?key|token|secret|password|passwd))(\"?\s*[:=]\s*\"?)[^\s\"',}]+"),
     r"\1\2[REDACTED]"),
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}"), r"\1[REDACTED]"),
    (re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"),
     "[REDACTED]"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
     "[REDACTED]"),
]

def clean(value):
    if isinstance(value, dict):
        return {k: "[REDACTED]" if SECRET_KEY.search(str(k)) else clean(v)
                for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, str):
        for pattern, replacement in SECRETS:
            value = pattern.sub(replacement, value)
        if len(value) > LIMIT:
            digest = hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()
            value = value[:LIMIT] + f"...[cut, sha256={digest}]"
    return value

def write(agent, run_id, kind, status="unknown", capture="event", **data):
    if kind not in KINDS or status not in STATUSES:
        raise ValueError(f"bad kind or status: {kind}, {status}")
    row = {"schema": "fault-event/1", "event_id": uuid.uuid4().hex, "time": time.time(),
           "run_id": str(run_id), "agent": agent, "capture": capture,
           "wrapper_run_id": os.environ.get("FAULT_RUN_ID"),
           "harness_version": os.environ.get("HARNESS_VERSION", "unset"),
           "kind": kind, "status": status, "data": clean(data)}
    home = Path(os.environ.get("FAULT_LEDGER_HOME", Path.home() / ".fault-ledger")) / "events"
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    name = hashlib.sha256(f"{agent}\0{run_id}".encode()).hexdigest()[:24] + ".jsonl"
    fd = os.open(home / name, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
    try:
        os.write(fd, (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8", "replace"))
    finally:
        os.close(fd)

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
        if result.get("error") or result.get("is_error") or result.get("isError"):
            return "error"
        for key in ("exit_code", "exitCode"):
            if isinstance(result.get(key), int):
                return "error" if result[key] else "ok"
    text = result if isinstance(result, str) else json.dumps(result)
    code = re.search(r"(?i)\bexit(?:ed with)? code:? (\d+)", text)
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
            write(raw["agent"], raw["run_id"], raw["kind"], raw.get("status", "unknown"),
                  "event", **raw.get("data", {}))
    except Exception as error:
        print(f"faultrec: {error}", file=sys.stderr)
        return 0 if args.mode == "hook" else 2
    return 0

if __name__ == "__main__":
    sys.exit(main())
