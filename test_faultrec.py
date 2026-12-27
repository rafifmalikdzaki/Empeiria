import hashlib
import json
import os
import select
import signal
import stat
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().with_name("faultrec.py")


class Recorder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.env = {**os.environ, "FAULT_LEDGER_HOME": str(self.home)}
        self.env.pop("FAULT_RUN_ID", None)
        self.env.pop("HARNESS_VERSION", None)

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, *args, data=None):
        text = data if isinstance(data, str) or data is None else json.dumps(data)
        return subprocess.run(
            [sys.executable, str(HERE), *args],
            input=text,
            text=True,
            timeout=8,
            capture_output=True,
            check=False,
            cwd=self.home,
            env=self.env,
        )

    def rows(self):
        return [
            json.loads(line)
            for path in (self.home / "events").glob("*.jsonl")
            for line in path.read_text().splitlines()
        ]

    def hook(self, agent, **event):
        r = self.call("hook", "--agent", agent, data=event)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        return self.rows()[-1]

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
                row = self.hook(
                    "demo",
                    session_id="status",
                    hook_event_name="PostToolUse",
                    tool_response=result,
                )
                self.assertEqual(row["status"], expected)

    def test_event_rejects_invalid_input_without_echoing_it(self):
        base = {"agent": "test", "run_id": "safe", "kind": "check"}
        for patch in (
            {"agent": None},
            {"agent": ""},
            {"run_id": []},
            {"run_id": "  "},
            {"run_id": "a\0b"},
            {"data": []},
            {"status": "token=FAKE_TEST_VALUE"},
            {"kind": "token=FAKE_TEST_VALUE"},
            {"data": {"n": float("nan")}},
        ):
            with self.subTest(patch=patch):
                result = self.call("event", data={**base, **patch})
                self.assertEqual(result.returncode, 2)
                self.assertNotIn("FAKE_TEST_VALUE", result.stderr + result.stdout)
        self.assertEqual(self.rows(), [])

    def test_neutral_data_can_contain_envelope_field_names(self):
        data = {
            "agent": "inner",
            "status": "reported",
            "capture": "arbitrary",
            "run_id": "subtask",
            "kind": "tool",
        }
        r = self.call(
            "event",
            data={
                "agent": "external",
                "run_id": "outer",
                "kind": "message",
                "data": data,
            },
        )
        self.assertEqual(r.returncode, 0)
        (row,) = self.rows()
        self.assertEqual(
            (row["run_id"], row["capture"], row["data"]), ("outer", "event", data)
        )

    def test_redaction_covers_metadata_arguments_and_free_text(self):
        self.env.update(
            FAULT_RUN_ID="token=FAKE_PARENT", HARNESS_VERSION="password=FAKE_BUILD"
        )
        sample = {
            "agent": "api_key=FAKE_AGENT",
            "run_id": "secret=FAKE_RUN",
            "kind": "output",
            "data": {
                "command": ["program", "--token", "FAKE_ARG", "--debug"],
                "nested": [{"accessToken": "FAKE_CAMEL", "prompt_tokens": 17}],
                "line": "password='FAKE_SPACE value' --api-key FAKE_FLAG",
                "auth": "Authorization: Basic FAKE_BASIC",
                "url": "https://user:FAKE_URL@example.invalid/page",
                "token=FAKE_KEY": "label",
            },
        }
        self.assertEqual(self.call("event", data=sample).returncode, 0)
        (row,) = self.rows()
        self.assertNotIn("FAKE_", json.dumps(row))
        self.assertEqual(row["data"]["nested"][0]["prompt_tokens"], 17)
        self.assertEqual(row["data"]["command"][-1], "--debug")

    def test_redact_credentials_in_logs_even_when_the_line_is_incomplete(self):
        data = {
            "command": ["program", "--access-key", "FAKE_ARG"],
            "access_key": "FAKE_FIELD",
            "logs": [
                "passphrase=FAKE_PHRASE",
                "Cookie: a=one; b=FAKE_COOKIE",
                'API_KEY="FAKE_UNTERMINATED',
                "secret = 'FAKE_BROKEN",
                '{"arguments":"{\\"api_key\\": \\"FAKE_ESCAPED\\"}"}',
                "basic checks are passing.",
            ],
        }
        r = self.call(
            "event",
            data={"agent": "demo", "run_id": "log", "kind": "output", "data": data},
        )
        self.assertEqual(r.returncode, 0)
        logged = json.dumps(self.rows())
        self.assertNotIn("FAKE_", logged)
        self.assertIn("basic checks are passing.", logged)

    def test_path_traversal_and_private_file_modes(self):
        row = {"agent": "../agent", "run_id": "/../../outside", "kind": "message"}
        self.assertEqual(self.call("event", data=row).returncode, 0)
        events = self.home / "events"
        (path,) = events.iterdir()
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
            "agent-a": {
                "session_id": "1",
                "hook_event_name": "PostToolUseFailure",
                "tool_name": "Bash",
                "error": "Exit code 1\nboom",
            },
            "agent-b": {
                "session_id": "2",
                "hook_event_name": "PostToolUse",
                "tool_name": "Bash",
                "tool_response": "Exit code: 1\nboom",
            },
            "agent-c": {
                "session_id": "3",
                "hook_event_name": "AfterTool",
                "tool_name": "run_shell_command",
                "tool_response": {"llmContent": "x", "error": "boom"},
            },
            "agent-d": {
                "conversation_id": "4",
                "hook_event_name": "postToolUseFailure",
                "tool_name": "Shell",
            },
        }
        for agent, event in cases.items():
            self.hook(agent, **event)
        self.assertEqual(
            {(r["agent"], r["kind"], r["status"]) for r in self.rows()},
            {(a, "tool_result", "error") for a in cases},
        )

    def test_no_evidence_is_unknown_not_ok(self):
        self.assertEqual(
            self.hook(
                "agent-b",
                session_id="1",
                hook_event_name="PostToolUse",
                tool_response="done",
            )["status"],
            "unknown",
        )
        self.assertEqual(
            self.hook(
                "agent-b",
                session_id="1",
                hook_event_name="PostToolUse",
                tool_response={"exit_code": 0},
            )["status"],
            "ok",
        )

    def test_wrapper_passes_through_and_records(self):
        r = self.call(
            "run",
            "--agent",
            "any",
            "--",
            sys.executable,
            "-c",
            "import sys;print('out');print('err',file=sys.stderr);sys.exit(3)",
        )
        self.assertEqual((r.returncode, r.stdout, r.stderr), (3, "out\n", "err\n"))
        self.assertEqual(next(r["kind"] for r in self.rows()), "run_start")
        self.assertEqual(
            (
                self.rows()[-1]["kind"],
                self.rows()[-1]["status"],
                self.rows()[-1]["data"]["exit_code"],
            ),
            ("run_end", "error", 3),
        )
        self.assertEqual(len({r["run_id"] for r in self.rows()}), 1)

    def wrapped_python(self, code):
        return [
            sys.executable,
            str(HERE),
            "run",
            "--agent",
            "demo",
            "--",
            sys.executable,
            "-c",
            code,
        ]

    def test_no_newline_handshake(self):
        command = self.wrapped_python(
            "import os; os.write(1,b'ready'); os.read(0,1); os.write(2,b'finished')"
        )
        with subprocess.Popen(
            command,
            cwd=self.home,
            env=self.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as child:
            try:
                ready, _, _ = select.select([child.stdout], [], [], 1.5)
                self.assertTrue(
                    ready, "the agent is waiting for input, output was withheld"
                )
                self.assertEqual(os.read(child.stdout.fileno(), 5), b"ready")
            finally:
                out, err = child.communicate(b"x", timeout=3)
        self.assertEqual((child.returncode, out, err), (0, b"", b"finished"))

    def test_recording_failure_never_writes_child_stderr(self):
        (self.home / "events").touch()
        r = subprocess.run(
            self.wrapped_python("import os;os.write(2,b'original');os._exit(7)"),
            capture_output=True,
            check=False,
            cwd=self.home,
            env=self.env,
            timeout=3,
        )
        self.assertEqual((r.returncode, r.stdout, r.stderr), (7, b"", b"original"))

    def test_slow_ledger_does_not_block_child_or_exit(self):
        delayed_writer = """
import runpy, sys, time
from unittest.mock import patch
sys.argv = sys.argv[1:]
with patch('faultbook.store.append', side_effect=lambda row: time.sleep(4)):
    runpy.run_path(sys.argv[0], run_name='__main__')
"""
        command = self.wrapped_python("print('out');raise SystemExit(3)")
        r = subprocess.run(
            [sys.executable, "-c", delayed_writer, *command[1:]],
            cwd=HERE.parent,
            env=self.env,
            capture_output=True,
            check=False,
            timeout=2,
        )
        self.assertEqual((r.returncode, r.stdout, r.stderr), (3, b"out\n", b""))

    def test_git_cannot_consume_stdin_or_stall_agent(self):
        git = self.home / "git"
        git.write_text("#!/bin/sh\nread discard\nexec sleep 4\n")
        git.chmod(0o700)
        self.env["PATH"] = str(self.home) + os.pathsep + self.env["PATH"]
        r = subprocess.run(
            self.wrapped_python("print(input())"),
            input=b"hello\n",
            cwd=self.home,
            env=self.env,
            capture_output=True,
            check=False,
            timeout=2,
        )
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"hello\n", b""))

    def test_descendant_holding_output_pipe_does_not_delay_exit(self):
        code = (
            "import sys,subprocess;subprocess.Popen([sys.executable,'-c',"
            "'import time;time.sleep(3)']);print('parent finished')"
        )
        r = subprocess.run(
            self.wrapped_python(code),
            cwd=self.home,
            env=self.env,
            capture_output=True,
            check=False,
            timeout=2,
        )
        self.assertEqual(
            (r.returncode, r.stdout, r.stderr), (0, b"parent finished\n", b"")
        )

    def test_output_redacts_multiline_key_and_preserves_stream_bytes(self):
        payload = (
            b"before\n-----BEGIN PRIVATE KEY-----\nFAKE_KEY_BODY\n"
            b"-----END PRIVATE KEY-----\nafter\n--token FAKE_LAST"
        )
        r = subprocess.run(
            self.wrapped_python(
                "import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())"
            ),
            cwd=self.home,
            env=self.env,
            input=payload,
            capture_output=True,
            check=False,
            timeout=3,
        )
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, payload, b""))
        recorded = "".join(
            row["data"]["text"] for row in self.rows() if row["kind"] == "output"
        )
        self.assertNotIn("FAKE_", recorded)
        self.assertIn("before", recorded)
        self.assertIn("after", recorded)

    def test_long_binary_streams_match_direct_execution(self):
        code = (
            "import os;os.write(1,b'A'*350000+b'\\xff\\x00');"
            "os.write(2,b'B'*300000+b'\\n');raise SystemExit(9)"
        )
        command = self.wrapped_python(code)
        direct = subprocess.run(
            command[-3:], capture_output=True, check=False, timeout=3
        )
        wrapped = subprocess.run(
            command,
            cwd=self.home,
            env=self.env,
            capture_output=True,
            check=False,
            timeout=5,
        )
        self.assertEqual(
            (wrapped.returncode, wrapped.stdout, wrapped.stderr),
            (direct.returncode, direct.stdout, direct.stderr),
        )
        rows = self.rows()
        outputs = [row["data"] for row in rows if row["kind"] == "output"]
        self.assertEqual({r["stream"] for r in outputs}, {"stdout", "stderr"})
        self.assertTrue(
            all(len(r["text"]) < 20100 and "[cut" in r["text"] for r in outputs)
        )
        self.assertEqual(
            (rows[-1]["kind"], rows[-1]["data"]["exit_code"]), ("run_end", 9)
        )

    def test_dense_short_lines_are_preserved_in_order(self):
        payload = b"line\n" * 90_000
        command = self.wrapped_python(
            "import sys;sys.stdout.buffer.write(sys.stdin.buffer.read());print('tail',file=sys.stderr)"
        )
        result = subprocess.run(
            command,
            cwd=self.home,
            env=self.env,
            input=payload,
            capture_output=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(
            (result.returncode, result.stdout, result.stderr), (0, payload, b"tail\n")
        )
        rows = self.rows()
        self.assertEqual(rows[-1]["kind"], "run_end")
        self.assertNotIn("dropped_bytes", rows[-1]["data"])
        for stream, expected in (("stdout", payload), ("stderr", b"tail\n")):
            captured = "".join(
                r["data"]["text"]
                for r in rows
                if r["kind"] == "output" and r["data"]["stream"] == stream
            )
            self.assertEqual(len(captured), len(expected))
            self.assertEqual(captured.encode(), expected)

    def test_long_punctuated_output_is_bounded(self):
        payload = b"ab-" * 40_000 + b"\n" + b"-" * 120_000 + b"\n"
        r = subprocess.run(
            self.wrapped_python(
                "import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())"
            ),
            cwd=self.home,
            env=self.env,
            input=payload,
            capture_output=True,
            check=False,
            timeout=3,
        )
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, payload, b""))
        self.assertEqual(self.rows()[-1]["kind"], "run_end")

    def test_overlong_key_header_cannot_expose_next_line(self):
        payload = (
            b"-----BEGIN PRIVATE KEY-----" + b" " * 600_000 + b"\n"
            b"FAKE_ON_NEXT_LINE\n-----END PRIVATE KEY-----\n"
        )
        r = subprocess.run(
            self.wrapped_python(
                "import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())"
            ),
            cwd=self.home,
            env=self.env,
            input=payload,
            capture_output=True,
            check=False,
            timeout=3,
        )
        self.assertEqual((r.returncode, r.stdout), (0, payload))
        outputs = [
            row["data"]["text"] for row in self.rows() if row["kind"] == "output"
        ]
        self.assertNotIn("FAKE_ON_NEXT_LINE", "".join(outputs))

    def test_wrapper_relays_termination_and_records_child_response(self):
        command = self.wrapped_python(
            "import os,signal;signal.signal(signal.SIGTERM,lambda *_:os._exit(44));"
            "print('ready',flush=True);signal.alarm(4);signal.pause()"
        )
        with subprocess.Popen(
            command,
            cwd=self.home,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as proc:
            try:
                self.assertTrue(select.select([proc.stdout], [], [], 2)[0])
                self.assertEqual(proc.stdout.readline(), b"ready\n")
            finally:
                proc.terminate()
                proc.communicate(timeout=2)
        self.assertEqual(proc.returncode, 44)
        self.assertEqual(self.rows()[-1]["data"]["exit_code"], 44)

    def test_terminated_child_preserves_signal(self):
        code = "import os,signal;os.kill(os.getpid(),signal.SIGTERM)"
        result = subprocess.run(
            self.wrapped_python(code),
            cwd=self.home,
            env=self.env,
            capture_output=True,
            check=False,
            timeout=3,
        )
        self.assertEqual(result.returncode, -signal.SIGTERM)
        end = self.rows()[-1]
        self.assertEqual(
            (end["kind"], end["status"], end["data"]["exit_code"]),
            ("run_end", "error", -signal.SIGTERM),
        )

    def test_hook_inside_wrapper_is_linked(self):
        code = (
            "import json,subprocess,sys;subprocess.run([sys.executable,sys.argv[1],'hook','--agent','x'],"
            "input=json.dumps({'session_id':'s','hook_event_name':'Stop'}),text=True)"
        )
        self.call("run", "--agent", "x", "--", sys.executable, "-c", code, str(HERE))
        hooked = next(r for r in self.rows() if r["capture"] == "hook")
        start = next(r for r in self.rows() if r["kind"] == "run_start")
        self.assertEqual(hooked["wrapper_run_id"], start["run_id"])

    def test_git_sample_includes_child_changes_without_creating_an_index(self):
        workspace = self.home / "repo"
        workspace.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=workspace, env=self.env, check=True)
        cmd = self.wrapped_python(
            "from pathlib import Path; Path('created.txt').write_text('demo')"
        )
        result = subprocess.run(
            cmd,
            cwd=workspace,
            env=self.env,
            capture_output=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("created.txt", self.rows()[-1]["data"]["changes"])
        self.assertEqual((workspace / "created.txt").read_text(), "demo")
        self.assertFalse((workspace / ".git" / "index").exists())

    def test_wrapper_missing_command(self):
        self.assertEqual(
            self.call("run", "--agent", "any", "--", "no-such-agent-xyz").returncode,
            127,
        )
        self.assertEqual(self.rows()[-1]["status"], "error")

    def test_wrapper_survives_unwritable_ledger(self):
        (self.home / "events").write_text("not a folder")
        r = self.call(
            "run", "--agent", "any", "--", sys.executable, "-c", "print('ok')"
        )
        self.assertEqual((r.returncode, r.stdout), (0, "ok\n"))

    def test_secrets(self):
        self.hook(
            "x",
            session_id="1",
            hook_event_name="PostToolUse",
            tool_input={
                "password": "hunter2",
                "command": "SERVICE_API_KEY=abc123 run",
                "prompt_tokens": 5,
            },
            tool_response="Authorization: Bearer abcdefghijkl sk-abcdefghijklmnopqrst",
        )
        text = json.dumps(self.rows())
        for secret in ("hunter2", "abc123", "abcdefghijkl"):
            self.assertNotIn(secret, text)
        self.assertIn('"prompt_tokens": 5', text)

    def test_neutral_event_and_bad_input(self):
        good = {
            "agent": "mine",
            "run_id": "../../x",
            "kind": "issue_reported",
            "data": {"what": "blocked"},
        }
        self.assertEqual(self.call("event", data=good).returncode, 0)
        self.assertEqual(self.rows()[0]["data"], {"what": "blocked"})
        self.assertEqual(
            self.call("event", data={**good, "kind": "nonsense"}).returncode, 2
        )
        self.assertEqual(
            self.call("hook", "--agent", "x", data="not json").returncode, 0
        )
        self.assertEqual(len(self.rows()), 1)

    def test_parallel_writes(self):
        def send(i):
            return self.call(
                "event",
                data={
                    "agent": "a",
                    "run_id": "r",
                    "kind": "output",
                    "data": {"i": i, "text": str(i) + "x" * 12000},
                },
            ).returncode

        with ThreadPoolExecutor(12) as pool:
            self.assertEqual(list(pool.map(send, range(60))), [0] * 60)
        rows = self.rows()
        self.assertEqual(len(rows), 60)
        self.assertEqual(len({r["event_id"] for r in rows}), 60)
        self.assertEqual({r["data"]["i"] for r in rows}, set(range(60)))
        for row in rows:
            self.assertEqual(row["data"]["text"], str(row["data"]["i"]) + "x" * 12000)


if __name__ == "__main__":
    unittest.main()
