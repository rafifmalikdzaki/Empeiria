import json
import subprocess
import sys
from pathlib import Path

from faultbook import atif, exchange, runs
from tests.support import PrivateHome


class Exchange(PrivateHome):
    def test_export_never_turns_diagnostics_into_model_visible_instructions(self):
        self.send(
            "run_start",
            capture="wrapper",
            command=["worker", "private request"],
            cwd="/private/path",
        )
        self.send(
            "output", capture="wrapper", stream="stderr", text="WARN sample failed"
        )
        self.send("output", capture="wrapper", stream="stdout", text="plain text")
        self.send("run_end", "ok", capture="wrapper", exit_code=0)
        encoded = exchange.render(runs.read("sample"))
        parsed = [json.loads(line) for line in encoded.splitlines()]
        self.assertEqual(parsed[0]["meta"]["schema_version"], "ATIF-v2.0")
        self.assertEqual(parsed[1]["trajectory"]["step_count"], 0)
        self.assertNotIn("first_step_id", parsed[1]["trajectory"])
        self.assertEqual(
            parsed[1]["trajectory"]["extensions"][exchange.NAMESPACE]["process_exit"], 0
        )
        self.assertNotIn("private request", encoded)
        self.assertNotIn("/private/path", encoded)
        self.assertEqual([r["type"] for r in parsed[2:]], ["extension", "extension"])
        imported = list(next(atif._read(encoded.encode())).rows())
        self.assertEqual(
            [r["kind"] for r in imported], ["run_start", "output", "output", "run_end"]
        )
        self.assertIn("WARN sample failed", imported[1]["data"]["text"])
        self.assertEqual(imported[-1]["status"], "unknown")
        self.assertTrue(all(r["capture"] == "import" for r in imported))
        self.assertNotIn("exit_code", imported[-1]["data"])

    def test_action_flags_and_message_order(self):
        self.send("message", role="user", text="inspect")
        self.send("tool_result", name="sample", output="secret=FAKE_SECRET")
        self.send("output", stream="stderr", text="warning on stderr")
        self.send("tool_result", "error", name="sample", output="exit 9")
        self.send("tool_result", "ok", name="sample", output="ok")
        self.send("message", role="final", text="complete")
        result = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve().parents[1] / "empeiria.py"),
                "export-atif",
                "sample",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("FAKE_SECRET", result.stdout)
        steps = [
            obj["step"]
            for obj in map(json.loads, result.stdout.splitlines())
            if obj["type"] == "step"
        ]
        self.assertEqual([s["step_id"] for s in steps], [1, 2, 3, 4, 5])
        self.assertEqual(
            [s["source"] for s in steps], ["user", "agent", "agent", "agent", "agent"]
        )
        self.assertNotIn("errored", steps[1]["actions"][0])
        imported = list(next(atif._read(result.stdout.encode())).rows())
        self.assertEqual(
            [r["kind"] for r in imported[1:-1]], [r["kind"] for r in self.rows]
        )
        self.assertEqual(
            [r["status"] for r in imported[1:-1]], [r["status"] for r in self.rows]
        )

    def test_foreign_extensions_have_no_authority(self):
        self.send("output", stream="stderr", text="a message")
        payload = exchange.render(runs.read("sample"))
        lines = payload.splitlines()
        ext = json.loads(lines[-1])
        ext["extension"]["data"].update(
            command="run",
            kind="run_end",
            exit_code=0,
            checkpoint={"worker": "not allowed"},
        )
        lines[-1] = json.dumps(ext)
        records = list(next(atif._read("\n".join(lines).encode())).rows())
        self.assertEqual(records[1]["kind"], "output")
        self.assertEqual(records[1]["status"], "unknown")
        self.assertNotIn("command", records[1]["data"])
        self.assertNotIn("checkpoint", records[1]["data"])
        self.assertNotIn("exit_code", records[1]["data"])
        self.assertEqual(records[-1]["status"], "unknown")
