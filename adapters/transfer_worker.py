"""Local transfer profiles and hard per-sample limits. No persistent user config."""

import http.client
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from studies import boundary

from . import offline

INSTRUCTION = "Rank the given Python patches. Follow the task's output format exactly. Do not use tools or read files."


def command(worker, question, port, contract):
    cmd = offline.command(worker, question, port)
    if worker == "A":
        # A fresh private file avoids a large generic developer prompt on every
        # sample. The same file is used by all five conditions. Nothing is installed.
        index = cmd.index("--")
        cmd[index:index] = ["--ro-bind", str(contract), "/worker/rank.md"]
        cmd[-1:-1] = ["-c", 'model_instructions_file="/worker/rank.md"']
    if worker == "B":
        cmd[cmd.index("--system-prompt") + 1] = INSTRUCTION
    return cmd


def cap(path, body, seed, output_limit):
    if output_limit not in (256, 512):
        raise ValueError("sample must use a full or half budget")
    request = boundary.cap(path, body, seed)
    request["max_output_tokens" if path.endswith("responses") else "max_tokens"] = (
        output_limit
    )
    if path.endswith("completions") and request.get("stream"):
        request["stream_options"] = {"include_usage": True}
    return request


def _usage(record, chunk):
    line = chunk.removeprefix(b"data: ").strip()
    if not line.startswith(b"{"):
        return
    try:
        usage = boundary._usage(json.loads(line))
        n = (
            usage.get("prompt_tokens", usage.get("input_tokens", 0))
            + usage.get("cache_read_input_tokens", 0)
            + usage.get("cache_creation_input_tokens", 0)
        )
        out = usage.get("completion_tokens", usage.get("output_tokens", 0))
        record["input"] = max(record["input"], n)
        record["output"] = max(record["output"], out)
    except (ValueError, TypeError, AttributeError):
        return


@contextmanager
def gateway(seed, budget):
    boundary.require_isolation()
    record = {"requests": 0, "input": 0, "output": 0, "denied": 0, "safe": True}
    mutex = threading.Lock()

    class Relay(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            path = urlsplit(self.path).path
            try:
                size = int(self.headers.get("Content-Length") or "0")
                if not 0 < size <= 512_000:
                    raise ValueError("size")
                payload = cap(
                    path, json.loads(self.rfile.read(size)), seed, budget["output"]
                )
            except (TypeError, ValueError):
                self.send_error(400)
                return
            with mutex:
                if record["requests"]:
                    record["denied"] += 1
                    self.send_error(400, "No more samples available")
                    return
                record["requests"] = 1
            conn = http.client.HTTPConnection(
                "127.0.0.1", boundary.SERVER, timeout=budget["seconds"] - 5
            )
            try:
                conn.request(
                    "POST",
                    path,
                    json.dumps(payload),
                    {"Content-Type": "application/json"},
                )
                response = conn.getresponse()
                record["http"] = response.status
                self.send_response(response.status)
                self.send_header(
                    "Content-Type",
                    response.getheader("Content-Type", "application/json"),
                )
                self.send_header("Connection", "close")
                self.end_headers()
                for chunk in response:
                    _usage(record, chunk)
                    self.wfile.write(chunk)
            except (OSError, http.client.HTTPException):
                record["disconnected"] = True
            finally:
                conn.close()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Relay)
    thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        yield server.server_port, record
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
