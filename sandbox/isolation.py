"""One disposable Linux container per Python draft, with independent host checks."""

from __future__ import annotations

import json
import os
import re
import selectors
import subprocess
import time
import uuid
from dataclasses import dataclass

from faultbook.inputs import parse

from . import catalog, guest, scratch
from .catalog import Check

IMAGE = "python@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de"
DOCKER = ["/usr/bin/docker", "--host=unix:///run/docker.sock"]
ENV = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "LANG": "C.UTF-8"}
OUTPUT_LIMIT = 16384


@dataclass(frozen=True)
class Result:
    checks: list[Check]
    process_exit: int | None
    note: str = ""
    returns: list[str | None] | None = None


class OutputLimit(Exception):
    pass


class CleanupError(Exception):
    pass


def command(token):
    if not re.fullmatch("[a-f0-9]{32}", token):
        raise ValueError("invalid container name")
    return [
        *DOCKER,
        "run",
        "--name=empeiria-" + token,
        "--label=io.empeiria.sandbox=1",
        "--rm",
        "--interactive",
        "--pull=never",
        "--network=none",
        "--read-only",
        "--log-driver=none",
        "--no-healthcheck",
        "--cap-drop=ALL",
        "--user=65534:65534",
        "--security-opt=no-new-privileges",
        "--cgroupns=private",
        "--ipc=none",
        "--pids-limit=16",
        "--cpus=0.5",
        "--memory=96m",
        "--memory-swap=96m",
        "--ulimit=nofile=64:64",
        "--ulimit=core=0:0",
        "--ulimit=cpu=3:3",
        "--ulimit=fsize=1048576:1048576",
        "--stop-timeout=1",
        "--init",
        "--entrypoint=/usr/bin/timeout",
        IMAGE,
        "--signal=KILL",
        "4s",
        "/usr/local/bin/python3",
        "-I",
        "-B",
        "-S",
        "-c",
        guest.PROGRAM,
    ]


def _communicate(cmd, data, timeout):
    """Bound both pipes, including a guest that never reads its input."""
    stop = time.monotonic() + timeout
    received = bytearray()
    with (
        subprocess.Popen(
            cmd,
            cwd="/",
            env=ENV,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        ) as proc,
        selectors.DefaultSelector() as poll,
    ):
        try:
            poll.register(proc.stdout, selectors.EVENT_READ)
            poll.register(proc.stdin, selectors.EVENT_WRITE)
            while poll.get_map():
                if time.monotonic() >= stop:
                    raise TimeoutError()
                for key, _ in poll.select(max(0, stop - time.monotonic())):
                    if key.fileobj is proc.stdin:
                        try:
                            # Linux guarantees one PIPE_BUF write when the pipe is ready.
                            data = data[os.write(key.fd, data[:4096]) :]
                        except BrokenPipeError:
                            data = b""
                        if not data:
                            poll.unregister(proc.stdin)
                            proc.stdin.close()
                    else:
                        part = os.read(key.fd, 4096)
                        if not part:
                            poll.unregister(proc.stdout)
                        received.extend(part)
                        if len(received) > OUTPUT_LIMIT:
                            raise OutputLimit()
            try:
                return proc.wait(timeout=max(0, stop - time.monotonic())), bytes(
                    received
                )
            except subprocess.TimeoutExpired as exc:
                raise TimeoutError() from exc
        finally:
            if proc.poll() is None:
                proc.kill()


def _cleanup(token):
    # Docker --rm may already be removing a container when the CLI closes.
    stop = time.monotonic() + 3
    while time.monotonic() < stop:
        try:
            result = subprocess.run(
                [*DOCKER, "rm", "--force", "empeiria-" + token],
                cwd="/",
                env=ENV,
                check=False,
                timeout=max(0.01, stop - time.monotonic()),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CleanupError() from exc
        if not result.returncode or b"No such container" in result.stderr:
            return
        if b"already in progress" not in result.stderr:
            break
        time.sleep(0.1)
    raise CleanupError()


def _run(data):
    token = uuid.uuid4().hex
    try:
        return _communicate(command(token), data, 8)
    except FileNotFoundError:
        raise
    except BaseException:
        # A client-side timeout can leave the engine running after the CLI dies.
        # Only remove this invocation. The in-container deadline is independent.
        _cleanup(token)
        raise


def _error(data):
    if not isinstance(data, dict) or set(data) != {"error", "line"}:
        return None
    kind = data["error"]
    if kind not in (
        "SyntaxError",
        "IndentationError",
        "TabError",
        "TypeError",
        "NameError",
        "ZeroDivisionError",
        "ValueError",
        "KeyError",
        "IndexError",
        "ImportError",
        "ModuleNotFoundError",
        "AttributeError",
        "UnboundLocalError",
        "AssertionError",
        "RecursionError",
        "MemoryError",
        "PermissionError",
        "InvalidReturn",
        "InvalidJSON",
        "RuntimeError",
    ):
        return None
    if kind == "InvalidJSON":
        return "Return a JSON value of at most 1,024 bytes."
    if kind == "InvalidReturn":
        return "Return a boolean or an integer between −9999 and 9999."
    line = data["line"]
    if line is None:
        return "Define a function named solve." if kind == "NameError" else kind
    if type(line) is not int or not 1 <= line <= 8193:
        return None
    return f"{kind} on line {line}."


def _verify(probes, values):
    if not isinstance(values, list) or len(values) != len(probes):
        raise ValueError("wrong number of answers")
    checks = []
    for (name, _, expected), actual in zip(probes, values):
        if type(actual) in (int, bool) and abs(actual) <= 9999:
            passed = type(expected) is type(actual) and actual == expected
            detail = f"Expected {expected}, received {actual}."
        else:
            passed = False
            detail = _error(actual)
            if not detail:
                raise ValueError("unsupported answer")
        checks.append(Check(name, passed, detail))
    return checks


def _scratch_result(probes, values):
    if not isinstance(values, list) or len(values) != len(probes):
        raise ValueError("wrong number of answers")
    checks = []
    returns = []
    for (name, _, expected), response in zip(probes, values):
        if isinstance(response, dict) and set(response) == {"value"}:
            actual = scratch.encode(response["value"])
            passed = actual == scratch.encode(expected)
            returns.append(actual)
            detail = (
                "The return matched."
                if passed
                else "The return differed in type or value."
            )
        elif detail := _error(response):
            passed = False
            returns.append(None)
        else:
            raise ValueError("invalid return")
        checks.append(Check(name, passed, detail))
    return Result(checks, 0, returns=returns)


def evaluate(case, source, tests=None):
    if case.language != "python" or catalog.CASES.get(case.id) is not case:
        raise ValueError("unknown exercise")
    catalog.validate(source)
    if tests is not None and case.id != "scratch":
        raise ValueError("fixed exercise")
    custom = case.id == "scratch"
    probes = scratch.probes(tests) if custom else case.probes
    status = None

    def incomplete(note):
        return Result(
            [Check(name, None, "No verified result.") for name, _, _ in probes],
            status,
            note,
        )

    payload = json.dumps(
        {
            "source": source,
            "inputs": [p[1] for p in probes],
            **({"scratch": True} if custom else {}),
        }
    ).encode()
    try:
        status, response = _run(payload)
    except TimeoutError:
        return incomplete("The runtime exceeded its time limit.")
    except OutputLimit:
        return incomplete("The program exceeded the output limit.")
    except CleanupError:
        return incomplete(
            "Could not verify container removal. Inspect local Docker containers."
        )
    except OSError:
        return incomplete(
            "Local Docker is unavailable. Check the engine and socket access."
        )
    if status in (125, 126, 127):
        return incomplete(
            "Could not start the pinned Python image. Check Docker and the local image."
        )
    if status == 78:
        return incomplete(
            "Container isolation checks failed. The draft was not started."
        )
    if status in (124, 137, 152):
        return incomplete("The program stopped at a time or resource limit.")
    try:
        data = parse(response)
        if status == 0:
            if custom:
                return _scratch_result(probes, data)
            return Result(_verify(probes, data), status)
        if status == 1 and (message := _error(data)):
            return Result(
                [Check(name, False, message) for name, _, _ in probes],
                status,
                message,
            )
    except (ValueError, TypeError, RecursionError, OverflowError):
        pass
    return incomplete(
        "No complete set of results. Define solve and return one value per input."
    )
