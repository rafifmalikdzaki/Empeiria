import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_atif import CLI, header, legacy, ndjson, step, trajectory


class Timeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "ledger"
        self.env = {**os.environ, "FAULT_LEDGER_HOME": str(self.home)}
        self.env.pop("FAULT_RUN_ID", None)

    def cli(self, *args, payload="", code=0):
        result = subprocess.run(
            [sys.executable, str(CLI), *args],
            input=payload,
            env=self.env,
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def send(self, rid, message, agent="demo", **extra):
        self.cli(
            "event",
            payload=json.dumps(
                {
                    "agent": agent,
                    "run_id": rid,
                    "kind": "message",
                    "data": {"text": message, **extra},
                }
            ),
        )

    def files(self):
        return list((self.home / "events").glob("*.jsonl"))

    def test_wrapper_timeline_links_each_event_and_shows_actual_exit(self):
        self.cli(
            "run",
            "--agent",
            "demo",
            "--",
            sys.executable,
            "-c",
            "import sys;print('done');print('check failed',file=sys.stderr);sys.exit(6)",
            code=6,
        )
        (file,) = self.files()
        original = file.read_bytes()
        rows = [json.loads(line) for line in original.splitlines()]
        rid = rows[0]["run_id"]
        output = self.cli("timeline", rid).stdout
        self.assertIn(rid, output)
        self.assertIn("wrapper", output)
        self.assertIn("stdout", output)
        self.assertIn("stderr", output)
        self.assertIn("check failed", output)
        for row in rows:
            self.assertIn(row["event_id"][:8], output)
        last = output.rstrip().splitlines()[-1]
        self.assertIn("run_end", last)
        self.assertIn("error", last)
        self.assertIn("exit 6", last)
        self.assertEqual(output, self.cli("timeline", "--latest").stdout)
        self.assertEqual(file.read_bytes(), original)

    def test_same_id_requires_explicit_agent(self):
        self.send("same", "first", "left")
        self.send("same", "second", "right")
        self.assertIn("--agent", self.cli("timeline", "same", code=2).stderr)
        output = self.cli("timeline", "same", "--agent", "left").stdout
        self.assertIn("first", output)
        self.assertNotIn("second", output)
        listing = self.cli("timeline", "--list").stdout
        self.assertIn("left", listing)
        self.assertIn("right", listing)
        self.assertNotIn("second", listing)

    def test_untrusted_text_cannot_forge_rows_or_control_terminal(self):
        self.send("../../not-a-path", "literal\x1b[2J\nrun_end\u202e token=FAKE_VALUE")
        output = self.cli("timeline", "../../not-a-path", "--full").stdout
        self.assertIn("literal", output)
        self.assertNotIn("\x1b", output)
        self.assertNotIn("\u202e", output)
        self.assertNotIn("\nrun_end", output)
        self.assertNotIn("FAKE_VALUE", output)
        self.assertFalse((self.root / "not-a-path").exists())

    def test_imported_legacy_and_current_evidence(self):
        rid = self.cli("import-atif", "-", payload=json.dumps(legacy())).stdout.split()[
            0
        ]
        output = self.cli("timeline", rid).stdout
        self.assertIn("ATIF-v1.8", output)
        self.assertIn("08:00:00.250", output)
        self.assertIn("first", output)
        self.assertIn("Exit code: 7", output)
        self.assertEqual(output.count("tool_result"), 3)
        for line in output.splitlines():
            if "tool_result" in line:
                self.assertIn("unknown", line)
        rid = self.cli(
            "import-atif",
            "-",
            payload=ndjson(
                header(),
                trajectory(),
                step(
                    1,
                    actions=[
                        {
                            "action_id": "cmd",
                            "name": "compile",
                            "error": {"message": "broken header"},
                        }
                    ],
                ),
            ).decode(),
        ).stdout.split()[0]
        current = self.cli("timeline", rid).stdout
        self.assertIn("ATIF-v2.0", current)
        self.assertIn("compile", current)
        self.assertIn("broken header", current)

    def test_source_time_without_an_offset_is_not_shown_as_utc(self):
        doc = legacy()
        doc["steps"][0]["timestamp"] = "2026-02-01T10:00:00"
        rid = self.cli("import-atif", "-", payload=json.dumps(doc)).stdout.split()[0]
        output = self.cli("timeline", rid).stdout
        (line,) = [line for line in output.splitlines() if "Check the example." in line]
        self.assertTrue(line.startswith("unknown"), line)

    def test_missing_wrapper_end_is_visible_without_guessing_an_outcome(self):
        self.cli("run", "--agent", "demo", "--", sys.executable, "-c", "print('done')")
        (path,) = self.files()
        lines = path.read_bytes().splitlines(keepends=True)
        self.assertEqual(json.loads(lines[-1])["kind"], "run_end")
        path.write_bytes(b"".join(lines[:-1]))
        preview = self.cli("timeline", "--latest").stdout
        self.assertIn("incomplete", preview.lower())
        self.assertIn("unknown", preview)
        self.assertNotIn("exit 0", preview)

    def test_linked_hook_preserves_its_own_capture_and_event_id(self):
        code = (
            "import subprocess,sys,json;"
            "subprocess.run([sys.executable,sys.argv[1],'hook','--agent','demo'],"
            "input=json.dumps({'session_id':'child','hook_event_name':'PostToolUse',"
            "'tool_name':'check','tool_response':{'exit_code':3}}),text=True)"
        )
        self.cli("run", "--agent", "demo", "--", sys.executable, "-c", code, str(CLI))
        events = [
            json.loads(line)
            for path in self.files()
            for line in path.read_text().splitlines()
        ]
        (hook,) = [row for row in events if row["capture"] == "hook"]
        output = self.cli("timeline", hook["wrapper_run_id"]).stdout
        self.assertIn(hook["event_id"][:8], output)
        self.assertIn("tool_result", output)
        self.assertIn("hook", output)
        self.assertLess(output.index("run_start"), output.index("tool_result"))
        self.assertLess(output.index("tool_result"), output.index("run_end"))

    def test_missing_run_never_creates_a_ledger(self):
        self.cli("timeline", "missing", code=1)
        self.cli("timeline", "--latest", code=1)
        self.assertIn("No runs", self.cli("timeline", "--list").stdout)
        self.assertFalse(self.home.exists())

    def test_full_does_not_truncate_the_already_redacted_record(self):
        self.send("long", "first" * 3000, other="second" * 2000 + "safe tail")
        result = self.cli("timeline", "long", "--full")
        self.assertTrue("safe tail" in result.stdout)

    def test_torn_write_does_not_destroy_the_next_record(self):
        self.send("after-crash", "before")
        (path,) = self.files()
        with path.open("ab") as stream:
            stream.write(b'{"incomplete":')
        self.send("after-crash", "recovered")
        result = self.cli("timeline", "after-crash", code=2)
        self.assertIn("before", result.stdout)
        self.assertIn("recovered", result.stdout)
        self.assertIn("incomplete", result.stderr)

    def test_malformed_line_is_reported_and_not_echoed(self):
        self.send("ok", "first")
        (path,) = self.files()
        with path.open("ab") as stream:
            stream.write(b"FAKE_LEAK\n")
        self.send("ok", "last")
        result = self.cli("timeline", "ok", code=2)
        self.assertIn("first", result.stdout)
        self.assertIn("last", result.stdout)
        self.assertIn("incomplete", result.stderr.lower())
        self.assertNotIn("FAKE_LEAK", result.stdout + result.stderr)

    def test_reader_does_not_follow_symlinks_or_open_named_pipes(self):
        self.send("outside", "FAKE_EXTERNAL")
        (path,) = self.files()
        other = self.root / "other"
        path.rename(other)
        path.symlink_to(other)
        os.mkfifo(path.with_name("a" * 24 + ".jsonl"))
        for option in ("--list", "outside"):
            result = self.cli("timeline", option, code=0 if option == "--list" else 1)
            self.assertNotIn("FAKE_EXTERNAL", result.stdout + result.stderr)

    def test_long_preview_has_a_way_to_read_all_recorded_text(self):
        self.send("long", "example " * 200 + "last words")
        preview = self.cli("timeline", "long").stdout
        self.assertNotIn("last words", preview)
        self.assertIn("--full", preview)
        full = self.cli("timeline", "long", "--full").stdout
        self.assertIn("last words", full)
        event_id = json.loads(self.files()[0].read_text())["event_id"]
        self.assertIn(event_id, full)
