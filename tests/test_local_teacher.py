import http.client
import json
import os
import socket
from pathlib import Path
from unittest.mock import MagicMock, patch

from teach import local, transport
from tests.support import PrivateHome


class LocalRuntime(PrivateHome):
    def test_no_config_no_execution_and_invalid_models_do_not_create_settings(self):
        with patch("subprocess.Popen") as start:
            self.assertFalse(local.available())
            with self.assertRaises(ValueError):
                local.answer("Question", [], "Observed", [])
            self.assertFalse(start.called)
        invalid = self.root / "not-weights"
        invalid.write_bytes(b"text")
        for source in (
            str(invalid),
            "https://invalid.example/model",
            "../file",
            str(self.root),
        ):
            with self.assertRaises((ValueError, OSError)):
                local.configure(source)
        self.assertFalse(self.home.exists())

    def test_only_a_local_socket_with_model_config_and_explicitly_clean_environment(
        self,
    ):
        child = MagicMock()
        child.poll.return_value = None
        with (
            patch.object(
                local,
                "_settings",
                return_value=(
                    Path("/local/bin/llama-server"),
                    Path("/known-model"),
                    True,
                ),
            ),
            patch.dict(os.environ, PRIVATE_EXAMPLE="fake-value"),
            patch("subprocess.Popen", return_value=child) as spawn,
            patch.object(transport, "request", side_effect=TimeoutError),
            self.assertRaises(TimeoutError),
        ):
            local.answer("Question", [], "Observed", [])
        args, kwargs = spawn.call_args
        cmd = list(map(str, args[0]))
        for flag in (
            "--offline",
            "--no-webui",
            "--no-slots",
            "--no-mmproj",
            "--log-disable",
        ):
            self.assertIn(flag, cmd)
        self.assertTrue(cmd[cmd.index("--host") + 1].endswith(".sock"))
        self.assertNotIn("fake-value", str(kwargs))
        self.assertNotIn("Question", str(args))
        child.terminate.assert_called_once()
        child.wait.assert_called_once()
        self.assertFalse(Path(kwargs["cwd"]).exists())

    def test_usage_comes_only_from_valid_runtime_counts(self):
        child = MagicMock()
        child.poll.return_value = None
        data = {
            "choices": [
                {"message": {"content": json.dumps({"lesson": "Check the input."})}}
            ]
        }
        valid = {"prompt_tokens": 380, "completion_tokens": 62}
        for raw, expected in (
            ({**valid, "debug": "sensitive"}, valid),
            ({}, None),
            (None, None),
            ({**valid, "completion_tokens": True}, None),
            ({**valid, "prompt_tokens": -100}, None),
            ({**valid, "completion_tokens": "5"}, None),
            ({**valid, "prompt_tokens": 10**24}, None),
        ):
            with self.subTest(raw=raw), patch.object(transport, "Connection") as link:
                reply = link.return_value.getresponse.return_value
                reply.status = 200
                reply.read.return_value = json.dumps({**data, "usage": raw}).encode()
                result = transport.request("/private/server.sock", child, b"{}")
                self.assertEqual(result, ({"lesson": "Check the input."}, expected))

    def test_connection_does_not_resolve_or_use_tcp(self):
        with (
            patch("socket.socket") as create,
            patch.object(http.client.HTTPConnection, "connect") as tcp,
        ):
            link = transport.Connection("/private/server.sock", timeout=10)
            link.connect()
            create.assert_called_once_with(socket.AF_UNIX, socket.SOCK_STREAM)
            create.return_value.connect.assert_called_once_with("/private/server.sock")
            self.assertFalse(tcp.called)

    def test_permission_checks_reject_world_writable_files(self):
        path = self.root / "model"
        path.write_bytes(b"GGUF")
        path.chmod(0o666)
        with self.assertRaises((OSError, ValueError)):
            local._trusted(path)
