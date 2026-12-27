import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from adapters.provider import ask, credential


class MockReply:
    status = 200

    def read(self, _n):
        return b'{"choices":[{"message":{"content":"token=private"}}]}'


class Provider(unittest.TestCase):
    def test_dotenv_reads_only_one_key_and_no_expansion(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {}, clear=True),
        ):
            p = Path(tmp) / ".env"
            p.write_text('OTHER="test"\nMISTRAL_API="fake-value"\n')
            self.assertEqual(credential(p), "fake-value")
            q = Path(tmp) / "other"
            q.symlink_to(p)
            with self.assertRaises(OSError):
                credential(q)

    def test_no_tools_fixed_destination_and_redaction(self):
        with patch("adapters.provider.http.client.HTTPSConnection") as cls:
            instance = cls.return_value
            instance.getresponse.return_value = MockReply()
            value = ask("inspect password=secret", "fake-key")
            self.assertNotIn("private", value)
            self.assertEqual(cls.call_args.args[0], "api.mistral.ai")
            method, path, raw, headers = instance.request.call_args.args
            body = json.loads(raw)
            self.assertNotIn("secret", raw)
            self.assertNotIn("fake-key", raw)
            self.assertNotIn("tools", body)
            self.assertIn(body["model"], {"mistral-5-nano", "mistral-5-flash"})
            self.assertEqual(headers["Authorization"], "Bearer fake-key")
            self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
            instance.getresponse.return_value.status = 302
            with self.assertRaises(OSError):
                ask("inspect", "fake-key")
            instance.getresponse.return_value.status = 200

    def test_empty_key_skips_request(self):
        with (
            patch("adapters.provider.http.client.HTTPSConnection") as cls,
            self.assertRaises(ValueError),
        ):
            ask("inspect", "")
        cls.assert_not_called()

    def test_typed_response_only_final_text(self):
        with patch("adapters.provider.http.client.HTTPSConnection") as cls:
            reply = cls.return_value.getresponse.return_value
            reply.status = 200
            reply.read.return_value = json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": [
                                    {"type": "thinking", "text": "internal"},
                                    {"type": "text", "text": "ok"},
                                ]
                            }
                        }
                    ]
                }
            )
            self.assertEqual(ask("inspect", "fake-key"), "ok")
            self.assertNotIn(
                "temperature", json.loads(cls.return_value.request.call_args.args[2])
            )
