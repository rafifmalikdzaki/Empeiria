"""A private Unix-socket client, loaded only for local model inference."""

import http.client
import socket
import time

from faultbook.inputs import parse


class Connection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def _usage(value):
    fields = ("prompt_tokens", "completion_tokens")
    if isinstance(value, dict) and all(
        type(value.get(k)) is int and 0 <= value[k] <= 2**31 - 1 for k in fields
    ):
        return {k: value[k] for k in fields}
    return None


def request(path, child, payload):
    deadline = time.monotonic() + 30
    while child.poll() is None and time.monotonic() < deadline:
        conn = Connection(path, timeout=75)
        try:
            conn.request(
                "POST",
                "/v1/chat/completions",
                payload,
                {"Content-Type": "application/json"},
            )
            response = conn.getresponse()
            if response.status == 200:
                raw = response.read(65537)
                if len(raw) > 65536:
                    raise ValueError("unexpected response size")
                response_data = parse(raw)
                proposal = parse(response_data["choices"][0]["message"]["content"])
                # Runtime counters are separate from the model's JSON proposal.
                return proposal, _usage(response_data.get("usage"))
            if response.status != 503:
                raise ValueError("local model rejected request")
        except (ConnectionRefusedError, FileNotFoundError):
            pass
        except (KeyError, IndexError, http.client.HTTPException) as exc:
            raise ValueError("unexpected response") from exc
        finally:
            conn.close()
        time.sleep(0.08)
    raise TimeoutError("local teacher did not start")
