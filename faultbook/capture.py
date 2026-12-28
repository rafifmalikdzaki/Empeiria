"""Best-effort capture for noninteractive POSIX commands.

The child never waits for the ledger. Only the byte forwarders touch its pipes.
A single background writer owns the private trace and the optional Git samples.
"""

import os
import queue
import re
import select
import signal
import subprocess
import sys
import threading
import time
import uuid

from . import project_id, store
from .redact import MASK

CHUNK = 32 * 1024
MAX_LINE = 512 * 1024
FINALIZE = 0.5
_KEY_MARKER = re.compile(rb"-----(BEGIN|END) [A-Z0-9 ]{0,64}PRIVATE KEY-----")


def _git(*args):
    """Sample a local checkout with no prompts, optional index writes or filters."""
    command = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args]
    try:
        with subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        ) as process:
            try:
                deadline = time.monotonic() + 0.1
                output = bytearray()
                poll = select.poll()
                poll.register(process.stdout, select.POLLIN)
                while len(output) <= MAX_LINE:
                    left = deadline - time.monotonic()
                    if left <= 0 or not poll.poll(int(left * 1000)):
                        break
                    block = os.read(process.stdout.fileno(), CHUNK)
                    if not block:
                        if process.wait(timeout=left) == 0:
                            return output.decode("utf-8", "replace")
                        break
                    output.extend(block)
            finally:
                if process.poll() is None:
                    process.kill()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def _snapshot(include_diff=False):
    # This is a sample taken concurrently with launch, not an atomic before-image.
    status = _git("status", "--porcelain=v2", "--branch", "--ignore-submodules=all")
    commit = changes = None
    if status is not None:
        lines = status.splitlines(keepends=True)
        commit = next(
            (line.split()[-1] for line in lines if line.startswith("# branch.oid ")),
            None,
        )
        if commit == "(initial)":
            commit = None
        changes = "".join(line for line in lines if not line.startswith("# "))
    sample = {"commit": commit, "changes": changes, "git_sampled_at": time.time()}
    if include_diff:
        sample["diff"] = (
            _git(
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                "--no-color",
                "--ignore-submodules=all",
                "HEAD",
                "--",
            )
            if commit and changes
            else None
        )
    return sample


def _batches(block):
    """Retain separate lines for ordinary output, coalesce bursts at LF boundaries."""
    if block.count(b"\n") <= 8:
        yield from block.splitlines(keepends=True)
        return
    # Finish the previous partial line by itself. Then group short lines well
    # below the string limit so no redacted text is cut merely due to batching.
    start = block.index(b"\n") + 1
    yield block[:start]
    while start < len(block):
        end = block.rfind(b"\n", start, start + 16 * 1024)
        if end == -1:
            end = block.find(b"\n", start)
        if end == -1:
            yield block[start:]
            return
        yield block[start : end + 1]
        start = end + 1


class _Lines:
    """Join split credentials in the private copy, never buffering an unbounded line."""

    def __init__(self):
        self.pending = bytearray()
        self.length = 0
        self.in_key = False
        self.hidden = False
        self.tail = b""

    def feed(self, block):
        for part in _batches(block):
            # Check even the discarded part of a long line. Keep enough overlap
            # to see delimiters that straddle two reads.
            scan = self.tail + part
            for match in _KEY_MARKER.finditer(scan):
                self.in_key = match[1] == b"BEGIN"
                self.hidden = True
            self.tail = scan[-96:]
            self.length += len(part)
            if self.length <= MAX_LINE:
                self.pending.extend(part)
            if part.endswith(b"\n"):
                yield self.finish()

    def finish(self):
        value = self.pending.decode("utf-8", "replace")
        if self.length > MAX_LINE:
            # Avoid storing a partial secret from an overlong record.
            value = f"...[cut, {self.length} bytes]\n"
        self.pending.clear()
        self.length = 0
        self.tail = b""
        hidden, self.hidden = self.hidden, self.in_key
        return MASK + "\n" if hidden else value


class _Trace:
    def __init__(self, agent, command, project=None):
        self.agent = agent
        self.project = project
        self.command = command
        self.run_id = uuid.uuid4().hex
        self.start = time.time()
        self.blocks = queue.Queue(maxsize=512)
        self.dropped = {"stdout": 0, "stderr": 0}
        self.finished = threading.Event()
        self.failed_writes = 0
        self.writer = threading.Thread(target=self._record, daemon=True)

    def offer(self, stream, block):
        # Stop capturing a stream after a gap, so a split secret cannot leak
        # through the remaining suffix. The caller still gets the original bytes.
        if not self.dropped[stream]:
            try:
                self.blocks.put_nowait((stream, block, time.time()))
                return
            except queue.Full:
                pass
        self.dropped[stream] += len(block)

    def finish(self, code, **extra):
        self.code = code
        self.extra = extra
        self.end = time.time()
        self.deadline = time.monotonic() + FINALIZE / 2
        self.finished.set()
        self.writer.join(timeout=FINALIZE)

    def _emit(self, kind, when, status="unknown", **data):
        try:
            store.append(
                store.event(
                    self.agent,
                    self.run_id,
                    kind,
                    status,
                    "wrapper",
                    data=data,
                    when=when,
                )
            )
        except (OSError, ValueError, TypeError, RecursionError, OverflowError):
            # Never inject diagnostics into the child's stdout or stderr.
            self.failed_writes += 1

    def _record(self):
        info = _snapshot()
        if self.project is not None:
            info.update(project_id.tag(self.project))
        elif info["changes"] is not None:
            info.update(project_id.checkout(_git("rev-parse", "--show-toplevel")))
        self._emit("run_start", self.start, command=self.command, **info)
        lines = {stream: _Lines() for stream in self.dropped}
        while not self.finished.is_set() or not self.blocks.empty():
            try:
                stream, block, when = self.blocks.get(timeout=0.02)
            except queue.Empty:
                continue
            if self.finished.is_set() and time.monotonic() >= self.deadline:
                self.dropped[stream] += len(block)
                continue
            for value in lines[stream].feed(block):
                if self.finished.is_set() and time.monotonic() >= self.deadline:
                    self.dropped[stream] += len(value.encode())
                else:
                    self._emit("output", when, stream=stream, text=value)
        for stream, state in lines.items():
            if self.dropped[stream]:
                self.dropped[stream] += state.length
            elif state.length:
                self._emit("output", self.end, stream=stream, text=state.finish())
        if any(self.dropped.values()):
            self.extra["dropped_bytes"] = self.dropped
        if self.failed_writes:
            self.extra["failed_writes"] = self.failed_writes
        self._emit(
            "run_end",
            self.end,
            "error" if self.code else "ok",
            exit_code=self.code,
            **self.extra,
            **_snapshot(include_diff=True),
        )


def _forward(source, destination, stream, trace, exited):
    with source:
        poll = select.poll()
        poll.register(source, select.POLLIN)
        drain_until = None
        while True:
            if exited.is_set():
                if drain_until is None:
                    drain_until = time.monotonic() + 0.15
                elif time.monotonic() > drain_until:
                    return
            # A background descendant may keep a pipe open after the agent exits.
            if not poll.poll(30):
                if exited.is_set() and not poll.poll(0):
                    return
                continue
            block = os.read(source.fileno(), CHUNK)
            if not block:
                return
            remaining = memoryview(block)
            try:
                while remaining:
                    written = os.write(destination, remaining)
                    if not written:
                        return
                    remaining = remaining[written:]
            except OSError:
                # Closing the read end propagates a broken pipe to the child.
                return
            trace.offer(stream, block)


def _wait(child):
    def relay(signum, _frame):
        try:
            if child.returncode is None:
                os.kill(child.pid, signum)
        except ProcessLookupError:
            pass

    previous = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
            if signal.getsignal(sig) != signal.SIG_IGN:
                previous[sig] = signal.signal(sig, relay)
        return child.wait()
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def run(agent, command, project=None):
    trace = _Trace(agent, command, project)
    trace.writer.start()
    try:
        child = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
            env={**os.environ, "FAULT_RUN_ID": trace.run_id},
        )
    except OSError as error:
        code = 127 if isinstance(error, FileNotFoundError) else 126
        trace.finish(code, launch_error=error.errno)
        print("faultrec: could not start command", file=sys.stderr)
        return code

    exited = threading.Event()
    pumps = []
    for name, fd in (("stdout", 1), ("stderr", 2)):
        pump = threading.Thread(
            target=_forward,
            args=(getattr(child, name), fd, name, trace, exited),
            daemon=True,
        )
        pump.start()
        pumps.append(pump)
    code = _wait(child)
    exited.set()
    for pump in pumps:
        pump.join()
    trace.finish(code)
    if code < 0:
        # A shell will see 128 + signum, just as if it launched the child.
        if -code != signal.SIGKILL:
            signal.signal(-code, signal.SIG_DFL)
        os.kill(os.getpid(), -code)
    return code
