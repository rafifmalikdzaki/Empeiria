"""Personal tests have no path to an exercise key, raw trace or host program."""

import io
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from faultbook.workbench import dispatch
from sandbox import catalog, isolation, scratch
from tests.support import PrivateHome


def evaluate(source, tests):
    return dispatch(
        {
            "op": "sandbox_python",
            "scope": "sandbox",
            "case": "scratch",
            "source": source,
            "tests": tests,
        }
    )


class Scratchpad(PrivateHome):
    def setUp(self):
        super().setUp()
        self.case = catalog.CASES["scratch"]
        self.tests = [
            {"input": '{"x":"draft-only"}', "expected": '{"received":7}'},
            {"input": "[10,12]", "expected": "true"},
        ]

    def test_user_inputs_stay_on_stdin_and_only_the_host_gets_expectations(self):
        actual = [{"value": {"received": 7}}, {"value": 1}]
        with patch.object(
            isolation, "_run", return_value=(0, json.dumps(actual).encode())
        ) as runner:
            result = isolation.evaluate(self.case, self.case.starter, self.tests)
        data = json.loads(runner.call_args.args[0])
        self.assertEqual(data["inputs"], [{"x": "draft-only"}, [10, 12]])
        self.assertNotIn("received", str(data))
        self.assertTrue(data["scratch"])
        self.assertEqual([c.passed for c in result.checks], [True, False])
        self.assertEqual(result.returns, ['{"received":7}', "1"])
        self.assertNotIn("received", str(result.checks))

    def test_output_cannot_be_mistaken_for_a_status_or_control_message(self):
        tests = [
            {"input": "0", "expected": item}
            for item in (
                "null",
                "[1,false]",
                '{"error":"NameError"}',
                '{"a":2,"b":1}',
                '"done"',
            )
        ]
        values = [None, [1, 0], {"error": "NameError"}, {"b": 1, "a": 2}, "done"]
        packet = json.dumps([{"value": v} for v in values]).encode()
        with patch.object(isolation, "_run", return_value=(0, packet)):
            result = isolation.evaluate(self.case, self.case.starter, tests)
        self.assertEqual(
            [c.passed for c in result.checks], [True, False, True, True, True]
        )
        for bad in (
            b'[{"value":false,"status":"ok"}]',
            b'[{"value":NaN}]',
            b'[{"value":"' + b"a" * 2000 + b'"}]',
        ):
            with patch.object(isolation, "_run", return_value=(0, bad)):
                result = isolation.evaluate(self.case, self.case.starter, tests[:1])
            self.assertIsNone(result.checks[0].passed)
            self.assertFalse(result.returns)

    def test_scratchpad_validation_happens_before_record_or_process_creation(self):
        for bad in (
            None,
            [],
            [{}],
            self.tests * 4,
            ["x"],
            [{"input": "1", "expected": True}],
            [{"input": "[", "expected": "1"}],
            [{"input": "NaN", "expected": "1"}],
            [{"input": '{"a":1,"a":2}', "expected": "1"}],
            [{"input": "2", "expected": json.dumps("é" * 1100)}],
            [{"input": "1", "expected": "[" * 20 + "0" + "]" * 20}],
        ):
            with (
                patch("sandbox.sessions._evaluate") as command,
                self.assertRaises(ValueError),
            ):
                evaluate("def solve(value):return value", bad)
            command.assert_not_called()
        self.assertFalse(self.home.exists())
        with self.assertRaises(ValueError):
            dispatch(
                {
                    "op": "sandbox_python",
                    "scope": "sandbox",
                    "case": "exits",
                    "source": "a",
                    "tests": self.tests,
                }
            )

    def test_scratchpad_history_contains_only_fingerprints_and_verified_counts(self):
        result = {
            "checks": [
                {
                    "passed": ok,
                    "event": None,
                    "detail": "Checked.",
                    "name": "Test " + str(i),
                }
                for i, ok in enumerate([True, False], 1)
            ],
            "process_exit": 0,
            "returns": ["12", '"changed-privately"'],
            "note": "",
        }
        with patch("sandbox.sessions._evaluate", return_value=(1, result)):
            first = evaluate("private-code", self.tests)
            self.tests[0]["input"] = '"altered-draft"'
            second = evaluate("private-code", self.tests)
        self.assertEqual((first["passed"], first["total"]), (1, 2))
        self.assertNotEqual(first["tests_sha256"], second["tests_sha256"])
        self.assertEqual(first["source_sha256"], second["source_sha256"])
        self.assertEqual(first["returns"], result["returns"])
        history = dispatch(
            {"op": "sandbox_history", "scope": "sandbox", "case": "scratch"}
        )
        self.assertEqual([r["outcome"] for r in history], ["failed", "failed"])
        self.assertNotIn("returns", history[0])
        files = list((self.home / "study" / "sandbox" / "events").glob("*.jsonl"))
        self.assertEqual(len(files), 2)
        recorded = str(history) + "".join(p.read_text() for p in files)
        for value in (
            "private-code",
            "draft-only",
            "altered-draft",
            "changed-privately",
            "received",
        ):
            self.assertNotIn(value, recorded)

    def test_setup_load_preserves_numbers_and_never_records_or_runs(self):
        source = "def solve(x):\n    return x"
        spec = json.dumps(
            {"source": source, "tests": [[9007199254740993, 1.0], [True, None]]}
        )

        def load(raw):
            return dispatch({"op": "sandbox_load", "spec": raw, "scope": "sandbox"})

        with patch("sandbox.sessions._evaluate") as evaluator:
            self.assertEqual(
                load(spec),
                {
                    "source": source,
                    "tests": [
                        {"input": "9007199254740993", "expected": "1.0"},
                        {"input": "true", "expected": "null"},
                    ],
                },
            )
            for invalid in (
                None,
                [],
                spec.ljust(65537),
                '{"source":"first","source":"second","tests":[[1,1]]}',
                '{"source":"bad","tests":[[1e500,2]]}',
                '{"source":"bad","tests":[[1]]}',
                json.dumps({"source": "x" * 8193, "tests": [[True, 1]]}),
                json.dumps({"source": "ok", "tests": []}),
                json.dumps({"source": "ok", "tests": [[1, 1]], "command": "run"}),
                json.dumps({"source": None, "tests": [[1, 1]]}),
            ):
                with self.assertRaises(ValueError):
                    load(invalid)
            with self.assertRaises(ValueError):
                dispatch({"op": "sandbox_load", "spec": spec, "scope": "personal"})
            with self.assertRaises(ValueError):
                dispatch(
                    {
                        "op": "sandbox_load",
                        "spec": spec,
                        "scope": "sandbox",
                        "run": True,
                    }
                )
            evaluator.assert_not_called()
        self.assertFalse(self.home.exists())

    def test_command_reads_a_private_test_set_from_standard_input(self):
        script = Path(__file__).resolve().parents[1] / "empeiria.py"
        for case in ("scratch", "groups"):
            res = subprocess.run(
                [sys.executable, "-B", str(script), "sandbox", case, "--spec"],
                input=json.dumps({"source": "private-demo", "tests": [[1, 1]]}),
                text=True,
                check=False,
                env={
                    "PATH": "/usr/bin:/bin",
                    "FAULT_LEDGER_HOME": str(self.home),
                    "EMPEIRIA_PREVIEW": "1",
                },
                capture_output=True,
            )
            self.assertIn("Empeiria could not process", res.stderr)
            self.assertNotIn("private-demo", res.stderr)
            self.assertEqual(res.returncode, 2)
        self.assertFalse(self.home.exists())

    def test_spec_rejects_oversize_and_trailing_bytes_before_dispatch(self):
        from empeiria import main

        spec = b'{"source":"private","tests":[[1,1]]}'
        for raw in (spec.ljust(65537), spec.ljust(65537) + b"extra"):
            with (
                patch.object(sys, "argv", ["empeiria", "sandbox", "scratch", "--spec"]),
                patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw))),
                patch.object(sys, "stderr", io.StringIO()) as error,
                patch.object(sys, "stdout", io.StringIO()),
                patch(
                    "faultbook.workbench.dispatch", return_value={"exit_code": 0}
                ) as runner,
            ):
                self.assertEqual(main(), 2)
                runner.assert_not_called()
                self.assertNotIn("private", error.getvalue())

    def test_trial_data_is_fixed_to_registered_contract(self):
        self.assertEqual(len(scratch.probes(self.tests)), 2)
        with self.assertRaises(ValueError):
            isolation.evaluate(catalog.CASES["exits"], "draft", self.tests)
