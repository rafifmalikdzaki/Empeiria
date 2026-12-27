"""Loopback-only inference gateway. No credentials or tools are forwarded."""

import http.client
import json
import socket
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

SERVER = 19546


def require_isolation():
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Use an isolated network namespace with only loopback")


def cap(path, request, seed):
    if path not in ("/v1/chat/completions", "/v1/messages", "/v1/responses"):
        raise ValueError("unsupported endpoint")
    body = dict(request)
    for key in (
        "max_output_tokens",
        "max_tokens",
        "max_completion_tokens",
        "top_p",
        "thinking",
        "reasoning",
        "service_tier",
        "tools",
        "tool_choice",
        "parallel_tool_calls",
    ):
        body.pop(key, None)
    body.update(model="local", temperature=0.2, seed=seed)
    body["max_output_tokens" if path.endswith("responses") else "max_tokens"] = 512
    return body


def _usage(entry):
    result = entry.get("response", entry.get("message", entry))
    return result.get("usage", {}) if isinstance(result, dict) else {}


@contextmanager
def gateway(seed):
    require_isolation()
    record = {"requests": 0, "input": 0, "output": 0, "denied": 0}
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_error(404)

        def do_POST(self):
            path = urlsplit(self.path).path
            try:
                size = int(self.headers.get("Content-Length") or "0")
                if not 0 < size <= 512_000:
                    raise ValueError("body")
                payload = cap(path, json.loads(self.rfile.read(size)), seed)
            except (TypeError, ValueError):
                self.send_error(400)
                return
            with lock:
                if record["requests"]:
                    record["denied"] += 1
                    # The one-turn budget is exhausted permanently, not rate-limited.
                    self.send_error(400, "Generation budget exhausted")
                    return
                record["requests"] += 1
            if path.endswith("completions") and payload.get("stream"):
                payload["stream_options"] = {"include_usage": True}
            conn = http.client.HTTPConnection("127.0.0.1", SERVER, timeout=85)
            try:
                conn.request(
                    "POST",
                    path,
                    json.dumps(payload),
                    {"Content-Type": "application/json"},
                )
                reply = conn.getresponse()
                record["http"] = reply.status
                self.send_response(reply.status)
                self.send_header(
                    "Content-Type", reply.getheader("Content-Type", "application/json")
                )
                self.send_header("Connection", "close")
                self.end_headers()
                for chunk in reply:
                    line = chunk.removeprefix(b"data: ").strip()
                    if line.startswith(b"{"):
                        try:
                            usage = _usage(json.loads(line))
                            record["input"] = max(
                                record["input"],
                                usage.get("prompt_tokens", usage.get("input_tokens", 0))
                                + usage.get("cache_read_input_tokens", 0)
                                + usage.get("cache_creation_input_tokens", 0),
                            )
                            record["output"] = max(
                                record["output"],
                                usage.get(
                                    "completion_tokens", usage.get("output_tokens", 0)
                                ),
                            )
                        except (ValueError, TypeError):
                            pass
                    self.wfile.write(chunk)
            except (OSError, http.client.HTTPException):
                record["disconnected"] = True
            finally:
                conn.close()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        yield server.server_port, record
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def review_schema():
    from ledger.labels import CATEGORIES

    fields = {
        "symptom": {"type": "string"},
        "event": {"type": "integer"},
        "quote": {"type": "string"},
        "reported": {"type": ["boolean", "null"]},
        "impact": {"type": "string"},
        "category": {"type": "string", "enum": list(CATEGORIES)},
        "repair_target": {"type": "string"},
        "confidence": {"type": "string", "enum": ["low", "medium", "high", "unknown"]},
        "hypothesis": {"type": ["string", "null"]},
    }
    return {
        "type": "array",
        "maxItems": 1,
        "items": {
            "type": "object",
            "additionalProperties": False,
            "properties": fields,
            "required": list(fields),
        },
    }


def review(prompt, seed):
    require_isolation()
    conn = http.client.HTTPConnection("127.0.0.1", SERVER, timeout=85)
    try:
        body = cap(
            "/v1/chat/completions",
            {
                "messages": [
                    {
                        "role": "user",
                        "content": prompt
                        + "\nReturn only the single clearest issue in the task steps or []. Keep each string under 80 characters.",
                    }
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "review",
                        "strict": True,
                        "schema": review_schema(),
                    },
                },
            },
            seed,
        )
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(body),
            {"Content-Type": "application/json"},
        )
        reply = conn.getresponse()
        record = json.loads(reply.read())
        usage = record["usage"]
        return record["choices"][0]["message"]["content"], {
            "requests": 1,
            "input": usage["prompt_tokens"],
            "output": usage["completion_tokens"],
            "http": reply.status,
        }
    finally:
        conn.close()
