import json, os, subprocess, sys, tempfile, unittest
import hashlib
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).with_name("faultrec.py")

class Recorder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.home = Path(self.tmp.name)
        self.env = {**os.environ, "FAULT_LEDGER_HOME": str(self.home)}
    def tearDown(self): self.tmp.cleanup()
    def call(self, *args, data=None):
        text = data if isinstance(data, str) or data is None else json.dumps(data)
        return subprocess.run([sys.executable, str(HERE), *args], input=text, text=True,
                              capture_output=True, env=self.env)
    def rows(self):
        return [json.loads(l) for f in (self.home / "events").glob("*.jsonl")
                for l in f.read_text().splitlines()]
    def hook(self, agent, **event):
        r = self.call("hook", "--agent", agent, data=event)
        self.assertEqual((r.returncode, r.stdout), (0, "")); return self.rows()[-1]

    def test_only_explicit_hook_evidence_sets_status(self):
        samples = [
            ({"exit_code": False}, "unknown"),
            ({"exitCode": True}, "unknown"),
            ({"message": "expected exit code 0"}, "unknown"),
            ("They claim exit code 0", "unknown"),
            ("Exit code 0 might be possible", "unknown"),
            ({"is_error": "false"}, "unknown"),
            ({"exit_code": -9}, "error"),
            ({"isError": True, "exit_code": 0}, "error"),
            ("Exit code: 1\nfailed", "error"),
        ]
        for result, expected in samples:
            with self.subTest(result=result):
                row = self.hook("demo", session_id="status", hook_event_name="PostToolUse",
                                tool_response=result)
                self.assertEqual(row["status"], expected)

    def test_event_rejects_invalid_input_without_echoing_it(self):
        base = {"agent": "test", "run_id": "safe", "kind": "check"}
        for patch in ({"agent": None}, {"agent": ""}, {"run_id": []},
                      {"run_id": "  "}, {"run_id": "a\0b"}, {"data": []},
                      {"status": "token=FAKE_TEST_VALUE"}, {"kind": "token=FAKE_TEST_VALUE"},
                      {"data": {"n": float("nan")}}):
            with self.subTest(patch=patch):
                result = self.call("event", data={**base, **patch})
                self.assertEqual(result.returncode, 2)
                self.assertNotIn("FAKE_TEST_VALUE", result.stderr + result.stdout)
        self.assertEqual(self.rows(), [])

    def test_neutral_data_can_contain_envelope_field_names(self):
        data = {"agent": "inner", "status": "reported", "capture": "arbitrary",
                "run_id": "subtask", "kind": "tool"}
        r = self.call("event", data={"agent": "external", "run_id": "outer",
                                    "kind": "message", "data": data})
        self.assertEqual(r.returncode, 0)
        row, = self.rows()
        self.assertEqual((row["run_id"], row["capture"], row["data"]), ("outer", "event", data))

    def test_redaction_covers_metadata_arguments_and_free_text(self):
        self.env.update(FAULT_RUN_ID="token=FAKE_PARENT", HARNESS_VERSION="password=FAKE_BUILD")
        sample = {"agent": "api_key=FAKE_AGENT", "run_id": "secret=FAKE_RUN",
                  "kind": "output", "data": {
                      "command": ["program", "--token", "FAKE_ARG", "--debug"],
                      "nested": [{"accessToken": "FAKE_CAMEL", "prompt_tokens": 17}],
                      "line": "password='FAKE_SPACE value' --api-key FAKE_FLAG",
                      "auth": "Authorization: Basic FAKE_BASIC",
                      "url": "https://user:FAKE_URL@example.invalid/page",
                      "token=FAKE_KEY": "label"}}
        self.assertEqual(self.call("event", data=sample).returncode, 0)
        row, = self.rows()
        self.assertNotIn("FAKE_", json.dumps(row))
        self.assertEqual(row["data"]["nested"][0]["prompt_tokens"], 17)
        self.assertEqual(row["data"]["command"][-1], "--debug")

    def test_path_traversal_and_private_file_modes(self):
        row = {"agent": "../agent", "run_id": "/../../outside", "kind": "message"}
        self.assertEqual(self.call("event", data=row).returncode, 0)
        events = self.home / "events"
        path, = events.iterdir()
        self.assertRegex(path.name, r"^[a-f0-9]{24}\.jsonl$")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(events.stat().st_mode), 0o700)

    def test_event_refuses_linked_files_and_directories(self):
        data = {"agent": "a", "run_id": "r", "kind": "message"}
        name = hashlib.sha256(b"a\0r").hexdigest()[:24] + ".jsonl"
        for link in ("home", "parent", "events", "file", "hardlink"):
            with self.subTest(link=link), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                other = root / "outside"
                other.mkdir()
                dest = other / name
                dest.write_text("untouched")
                dest.chmod(0o600)
                ledger = root / "ledger"
                if link == "home":
                    ledger.symlink_to(other, target_is_directory=True)
                elif link == "parent":
                    ledger.symlink_to(other, target_is_directory=True)
                    ledger = ledger / "child"
                else:
                    ledger.mkdir()
                    events = ledger / "events"
                    if link == "events":
                        events.symlink_to(other, target_is_directory=True)
                    else:
                        events.mkdir()
                        if link == "file":
                            (events / name).symlink_to(dest)
                        else:
                            os.link(dest, events / name)
                self.env["FAULT_LEDGER_HOME"] = str(ledger)
                result = self.call("event", data=data)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(list(other.iterdir()), [dest])
                self.assertEqual(dest.read_text(), "untouched")

    def test_same_failure_from_four_agents_looks_the_same(self):
        cases = {
          "claude-code": dict(session_id="1", hook_event_name="PostToolUseFailure", tool_name="Bash", error="Exit code 1\nboom"),
          "codex": dict(session_id="2", hook_event_name="PostToolUse", tool_name="Bash", tool_response="Exit code: 1\nboom"),
          "gemini-cli": dict(session_id="3", hook_event_name="AfterTool", tool_name="run_shell_command", tool_response={"llmContent": "x", "error": "boom"}),
          "cursor": dict(conversation_id="4", hook_event_name="postToolUseFailure", tool_name="Shell")}
        for agent, event in cases.items(): self.hook(agent, **event)
        self.assertEqual({(r["agent"], r["kind"], r["status"]) for r in self.rows()},
                         {(a, "tool_result", "error") for a in cases})
    def test_no_evidence_is_unknown_not_ok(self):
        self.assertEqual(self.hook("codex", session_id="1", hook_event_name="PostToolUse", tool_response="done")["status"], "unknown")
        self.assertEqual(self.hook("codex", session_id="1", hook_event_name="PostToolUse", tool_response={"exit_code": 0})["status"], "ok")
    def test_wrapper_passes_through_and_records(self):
        r = self.call("run", "--agent", "any", "--", sys.executable, "-c",
                      "import sys;print('out');print('err',file=sys.stderr);sys.exit(3)")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (3, "out\n", "err\n"))
        self.assertEqual([r["kind"] for r in self.rows()][0], "run_start")
        self.assertEqual((self.rows()[-1]["kind"], self.rows()[-1]["status"], self.rows()[-1]["data"]["exit_code"]), ("run_end", "error", 3))
        self.assertEqual(len({r["run_id"] for r in self.rows()}), 1)
    def test_hook_inside_wrapper_is_linked(self):
        code = ("import json,subprocess,sys;subprocess.run([sys.executable,sys.argv[1],'hook','--agent','x'],"
                "input=json.dumps({'session_id':'s','hook_event_name':'Stop'}),text=True)")
        self.call("run", "--agent", "x", "--", sys.executable, "-c", code, str(HERE))
        hooked = [r for r in self.rows() if r["capture"] == "hook"][0]
        start = [r for r in self.rows() if r["kind"] == "run_start"][0]
        self.assertEqual(hooked["wrapper_run_id"], start["run_id"])
    def test_wrapper_missing_command(self):
        self.assertEqual(self.call("run", "--agent", "any", "--", "no-such-agent-xyz").returncode, 127)
        self.assertEqual(self.rows()[-1]["status"], "error")
    def test_wrapper_survives_unwritable_ledger(self):
        (self.home / "events").write_text("not a folder")
        r = self.call("run", "--agent", "any", "--", sys.executable, "-c", "print('ok')")
        self.assertEqual((r.returncode, r.stdout), (0, "ok\n"))
    def test_secrets(self):
        self.hook("x", session_id="1", hook_event_name="PostToolUse", tool_input={"password": "hunter2", "command": "OPENAI_API_KEY=abc123 run", "prompt_tokens": 5},
                  tool_response="Authorization: Bearer abcdefghijkl sk-abcdefghijklmnopqrst")
        text = json.dumps(self.rows())
        for secret in ("hunter2", "abc123", "abcdefghijkl"): self.assertNotIn(secret, text)
        self.assertIn('"prompt_tokens": 5', text)
    def test_neutral_event_and_bad_input(self):
        good = {"agent": "mine", "run_id": "../../x", "kind": "issue_reported", "data": {"what": "blocked"}}
        self.assertEqual(self.call("event", data=good).returncode, 0)
        self.assertEqual(self.rows()[0]["data"], {"what": "blocked"})
        self.assertEqual(self.call("event", data={**good, "kind": "nonsense"}).returncode, 2)
        self.assertEqual(self.call("hook", "--agent", "x", data="not json").returncode, 0)
        self.assertEqual(len(self.rows()), 1)
    def test_parallel_writes(self):
        send = lambda i: self.call("event", data={"agent": "a", "run_id": "r", "kind": "output", "data": {"i": i}})
        with ThreadPoolExecutor(12) as pool: list(pool.map(send, range(60)))
        self.assertEqual({r["data"]["i"] for r in self.rows()}, set(range(60)))

if __name__ == "__main__": unittest.main()
