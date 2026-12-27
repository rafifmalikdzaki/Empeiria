import json
import os
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from sandbox import catalog, isolation


class SandboxRuntime(unittest.TestCase):
    def setUp(self):
        self.case = catalog.CASES["exits"]

    def test_local_runtime_never_receives_secrets_mounts_or_a_shell(self):
        cmd = isolation.command("a" * 32)
        self.assertEqual(
            cmd[:3], ["/usr/bin/docker", "--host=unix:///run/docker.sock", "run"]
        )
        for flag in (
            "--network=none",
            "--cap-drop=ALL",
            "--pull=never",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--read-only",
            "--pids-limit=16",
            "--cpus=0.5",
            "--memory=96m",
            "--memory-swap=96m",
            "--log-driver=none",
            "--rm",
            "--interactive",
        ):
            self.assertIn(flag, cmd)
        self.assertRegex(isolation.IMAGE, r"^python@sha256:[a-f0-9]{64}$")
        self.assertIn(isolation.IMAGE, cmd)
        self.assertFalse(
            any(
                arg.startswith(("--mount", "--volume", "--env", "--privileged", "-v"))
                for arg in cmd
            )
        )
        with self.assertRaises(ValueError):
            isolation.command("../not-a-name")
        for key in ("DOCKER_HOST", "DOCKER_CONFIG", "API_KEY", "PYTHONPATH"):
            self.assertNotIn(key, isolation.ENV)

    def test_source_and_arguments_only_on_stdin_no_verifier_answers_in_guest(self):
        with (
            patch.dict(os.environ, {"API_KEY": "must-not-travel"}),
            patch.object(isolation, "_run", return_value=(0, b"[0,1,2,0]")) as runner,
        ):
            result = isolation.evaluate(self.case, "PRIVATE_DRAFT")
        data = json.loads(runner.call_args.args[0])
        self.assertEqual(set(data), {"source", "inputs"})
        self.assertEqual(data["source"], "PRIVATE_DRAFT")
        self.assertNotIn("must-not-travel", str(data))
        self.assertEqual(data["inputs"], [p[1] for p in self.case.probes])
        self.assertTrue(all(c.passed for c in result.checks))
        self.assertEqual(result.process_exit, 0)
        self.assertNotIn("PRIVATE_DRAFT", repr(result))

    def test_output_is_typed_and_never_treated_as_a_verdict(self):
        with patch.object(isolation, "_run", return_value=(0, b"[false,true,2,0]")):
            results = isolation.evaluate(self.case, self.case.solution)
        self.assertEqual([c.passed for c in results.checks], [False, False, True, True])
        for code, data in (
            (0, b"done"),
            (0, b"[]"),
            (0, b"1"),
            (0, b"[0,1,2,0] extra"),
            (0, b"\xff"),
            (0, b'["private-example",1,2,0]'),
            (1, b"[0,1,2,0]"),
            (137, b""),
            (0, b"[{},1,2,0]"),
            (125, b"no runtime"),
        ):
            with patch.object(isolation, "_run", return_value=(code, data)):
                result = isolation.evaluate(self.case, self.case.solution)
            self.assertTrue(all(c.passed is None for c in result.checks))
            self.assertTrue(result.note)
            self.assertNotIn("private-example", repr(result))

    def test_timeouts_and_missing_runtime_remain_unknown(self):
        for exc in (FileNotFoundError(), TimeoutError(), isolation.OutputLimit()):
            with patch.object(isolation, "_run", side_effect=exc):
                result = isolation.evaluate(self.case, self.case.solution)
            self.assertIsNone(result.process_exit)
            self.assertTrue(all(c.passed is None for c in result.checks))
            self.assertTrue(result.note)

    def test_exercise_and_size_limits_apply_before_any_process(self):
        with patch.object(isolation, "_run") as start:
            for case, source in (
                (self.case, "a" * 8193),
                (self.case, "🙂" * 2100),
                (self.case, "\x00"),
                (self.case, 1),
                (catalog.CASES["misquote"], "def solve(x): return x"),
            ):
                with self.assertRaises(ValueError):
                    isolation.evaluate(case, source)
            start.assert_not_called()

    def test_pipe_pump_bounds_time_and_output_and_preserves_exact_input(self):
        def command(script):
            return [sys.executable, "-I", "-B", "-c", script]

        args = command("import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())")
        self.assertEqual(isolation._communicate(args, b"payload", 2), (0, b"payload"))
        now = time.monotonic()
        with self.assertRaises(isolation.OutputLimit):
            isolation._communicate(
                command("import os; os.write(1,b'x'*1000000)"), b"data", 2
            )
        with self.assertRaises(TimeoutError):
            isolation._communicate(
                command("import time; time.sleep(30)"), b"x" * 10000, 0.25
            )
        self.assertLess(time.monotonic() - now, 4)

    def test_automatic_removal_race_waits_for_confirmation_and_keeps_primary_error(
        self,
    ):
        race = subprocess.CompletedProcess(
            [], 1, stderr=b"removal of container is already in progress"
        )
        gone = subprocess.CompletedProcess([], 1, stderr=b"No such container")
        with (
            patch.object(
                isolation, "_communicate", side_effect=isolation.OutputLimit()
            ),
            patch(
                "sandbox.isolation.subprocess.run", side_effect=[race, gone]
            ) as cleanup,
        ):
            result = isolation.evaluate(self.case, self.case.solution)
        self.assertIn("output limit", result.note)
        self.assertEqual(cleanup.call_count, 2)
        self.assertEqual(cleanup.call_args_list[0].args, cleanup.call_args_list[1].args)

    def test_unfinished_container_is_removed_by_its_private_name(self):
        with (
            patch.object(
                isolation, "_communicate", side_effect=TimeoutError()
            ) as invoked,
            patch(
                "sandbox.isolation.subprocess.run",
                return_value=subprocess.CompletedProcess([], 0),
            ) as cleanup,
            self.assertRaises(TimeoutError),
        ):
            isolation._run(b"data")
        name = next(
            arg.split("=", 1)[1]
            for arg in invoked.call_args.args[0]
            if arg.startswith("--name=")
        )
        self.assertRegex(name, "^empeiria-[a-f0-9]{32}$")
        self.assertEqual(cleanup.call_args.args[0][-3:], ["rm", "--force", name])
        self.assertEqual(cleanup.call_args.kwargs["env"], isolation.ENV)
