import fcntl
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from faultbook import store, workbench
from sandbox.catalog import CASES
from tests.support import PrivateHome

ROOT = Path(__file__).resolve().parents[1]


def request(op, **params):
    return workbench.dispatch({"op": "sandbox_" + op, "scope": "sandbox", **params})


class SandboxSessions(PrivateHome):
    def report(self, source, code=0):
        return request("report", case="misquote", source=source, exit_code=code)

    def test_catalog_is_public_while_histories_are_private_and_independent(self):
        cases = request("cases")["cases"]
        self.assertEqual(len(cases), 7)
        self.assertEqual(len({i["id"] for i in cases}), len(cases))
        self.assertFalse(self.home.exists())
        self.assertEqual(request("history", case="misquote"), [])
        self.send("run_end", "ok", exit_code=0)
        with patch.dict(os.environ, FAULT_RUN_ID="must-not-link"):
            run = self.report(CASES["misquote"].starter)
        self.assertEqual(run["outcome"], "failed")
        self.assertEqual(run["exit_code"], 1)
        self.assertEqual(run["worker_exit"], 0)
        self.assertEqual((run["passed"], run["total"]), (2, 4))
        self.assertEqual(len(workbench.dispatch({"op": "list"})["runs"]), 1)
        self.assertEqual(os.environ["FAULT_LEDGER_HOME"], str(self.home))
        self.assertEqual(request("history", case="omission"), [])
        self.assertEqual(request("history", case="misquote"), [run])
        refs = {"agent": run["agent"], "run_id": run["run_id"], "scope": "sandbox"}
        events = workbench.dispatch({"op": "inspect", **refs})["events"]
        self.assertEqual(
            [e["kind"] for e in events],
            ["run_start", *["output"] * 3, *["check"] * 4, "run_end"],
        )
        self.assertEqual(events[-1]["data"]["exit_code"], 1)
        self.assertEqual(
            [e["event_id"] for e in events if e["kind"] == "check"],
            [c["event_id"] for c in run["checks"]],
        )
        self.assertEqual(events[-3]["data"]["evidence"], events[2]["event_id"])
        reply = workbench.dispatch({"op": "ask", **refs, "question": "full timeline"})
        self.assertIn(9, reply["numbers"])
        with self.assertRaises(ValueError):
            workbench.dispatch(
                {"op": "ask", **refs, "question": "summary", "external": True}
            )
        with self.assertRaises(ValueError):
            workbench.dispatch({"op": "trial_start", **refs})
        self.assertEqual(
            workbench.dispatch({"op": "list", "scope": "capture"})["runs"], []
        )

    def test_report_preview_uses_only_the_unchanged_starter_and_never_records(self):
        preview = request("preview", case="misquote")
        self.assertEqual([c["passed"] for c in preview], [True, True, False, False])
        for req in ({"case": "exits"}, {"case": "misquote", "source": "ignore"}):
            with self.assertRaises(ValueError):
                request("preview", **req)
        self.assertFalse(self.home.exists())

    def test_real_verifier_exit_and_trace_survive_restart_without_draft_or_secrets(
        self,
    ):
        private = "unique-local-note"
        source = CASES["misquote"].solution.replace("The import", private)
        good = self.report(source)
        self.assertEqual(good["outcome"], "passed")
        self.assertEqual(good["exit_code"], 0)
        self.assertEqual(
            good["source_sha256"], hashlib.sha256(source.encode()).hexdigest()
        )
        broken = self.report('{"password":"fake-private-value"}')
        self.assertEqual(broken["exit_code"], 1)
        latest = request("history", case="misquote")
        self.assertEqual(
            [row["run_id"] for row in latest], [broken["run_id"], good["run_id"]]
        )
        self.assertTrue(all(r["duration_ms"] >= 0 for r in latest))
        for file in (self.home / "study" / "sandbox" / "events").glob("*.jsonl"):
            text = file.read_text()
            self.assertNotIn(private, text)
            self.assertNotIn("fake-private-value", text)
            for line in text.splitlines():
                row = json.loads(line)
                self.assertIsNone(row["wrapper_run_id"])
                self.assertEqual(row["schema"], "fault-event/1")

    def test_missing_exit_and_failed_launch_do_not_look_like_passing_reports(self):
        missing = self.report(CASES["misquote"].solution, None)
        self.assertIsNone(missing["exit_code"])
        self.assertEqual(missing["outcome"], "unknown")
        with patch(
            "sandbox.sessions.subprocess.run", side_effect=OSError("never-log-this")
        ):
            failure = self.report(CASES["misquote"].solution)
        self.assertEqual(failure["outcome"], "unknown")
        self.assertTrue(failure["note"])
        self.assertNotIn("never-log-this", str(failure))
        self.assertEqual(request("history", case="misquote")[0], failure)

    def test_no_execution_from_preview_bad_inputs_or_other_scopes(self):
        python = {
            "op": "sandbox_python",
            "scope": "sandbox",
            "source": "a",
            "case": "exits",
        }
        with (
            patch.dict(os.environ, EMPEIRIA_PREVIEW="1"),
            self.assertRaises(ValueError),
        ):
            workbench.dispatch(python)
        report = {
            "op": "sandbox_report",
            "scope": "sandbox",
            "case": "misquote",
            "source": "a",
            "exit_code": 0,
        }
        for payload in (
            {**python, "case": "misquote"},
            {**python, "image": "some-image"},
            {**python, "source": 1},
            {**python, "external": True},
            {**python, "source": "a" * 8193},
            {**report, "case": "exits"},
            {**report, "case": "../a"},
            {**report, "source": "bad\x00"},
            {**report, "exit_code": True},
            {**report, "exit_code": 200},
            {**report, "command": "ls"},
            {**python, "scope": "personal"},
            {**report, "scope": "capture"},
            {"op": "sandbox_history", "scope": "sandbox", "case": "../../transfer"},
        ):
            with self.subTest(keys=payload.keys()), self.assertRaises(ValueError):
                workbench.dispatch(payload)
        self.assertFalse(self.home.exists())

    def test_symlinked_collection_is_refused_before_sending_draft(self):
        self.home.mkdir()
        (self.home / "study").mkdir()
        dest = self.root / "other"
        dest.mkdir()
        (self.home / "study" / "sandbox").symlink_to(dest, target_is_directory=True)
        with patch("subprocess.run") as process, self.assertRaises(OSError):
            self.report("local")
        process.assert_not_called()
        self.assertEqual(list(dest.iterdir()), [])

    def test_check_questions_link_the_verifier_and_sample_evidence_separately(self):
        run = self.report(CASES["misquote"].starter)
        ref = {"run_id": run["run_id"], "scope": "sandbox"}
        result = workbench.dispatch({"op": "inspect", **ref})
        self.assertIn("2 of 4", result["sandbox"]["summary"])
        with patch("adapters.provider.ask") as provider:
            reply = workbench.dispatch(
                {"op": "ask", **ref, "question": "Why did the report fail with exit 0?"}
            )
            provider.assert_not_called()
        self.assertEqual(reply["source"], "local")
        self.assertIn("simulated worker exit was 0", reply["text"])
        self.assertIn("verifier exited with code 1", reply["text"])
        self.assertIn("Expected 8 rows, got 7", reply["text"])
        self.assertNotIn("All 8 rows verified", reply["text"])
        self.assertEqual(reply["numbers"], [1, 3, 7, 8, 9])
        for number in reply["numbers"]:
            self.assertIn(f"#{number}", reply["text"])
        self.assertEqual(
            workbench.dispatch({"op": "ask", **ref, "question": "check #5"})["numbers"],
            [5],
        )
        self.assertEqual(
            workbench.dispatch({"op": "ask", **ref, "question": "full timeline"})[
                "numbers"
            ],
            list(range(1, 10)),
        )

    def test_check_questions_never_turn_missing_exits_into_valid_outcomes(self):
        run = self.report(CASES["misquote"].solution, None)
        answer = workbench.dispatch(
            {
                "op": "ask",
                "scope": "sandbox",
                "run_id": run["run_id"],
                "question": "Which checks passed?",
            }
        )
        self.assertIn("unknown", answer["text"])
        self.assertNotIn("verifier exited with code 0", answer["text"])
        self.assertIn(9, answer["numbers"])

    def test_one_run_per_ledger_and_no_partial_trace_while_busy(self):
        folder = self.home / "study" / "sandbox" / "review"
        folder.mkdir(parents=True)
        with open(
            folder / "sandbox.lock",
            "x",
            opener=lambda name, flags: os.open(name, flags, 0o600),
        ) as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                self.report("a")
        self.assertEqual(request("history", case="misquote"), [])

    def test_python_fixture_includes_inputs_and_uses_local_titles_in_timeline(self):
        result = {
            "checks": [
                {"passed": True, "detail": "Matched.", "event": None, "name": p[0]}
                for p in CASES["exits"].probes
            ],
            "note": "",
            "process_exit": 0,
        }
        with patch("sandbox.sessions._evaluate", return_value=(0, result)):
            run = request("python", case="exits", source="discard")
        events = workbench.dispatch(
            {"op": "inspect", "scope": "sandbox", "run_id": run["run_id"]}
        )["events"]
        self.assertEqual(events[3]["data"]["input"], [2, None, 0, 1])
        self.assertIn("Incomplete run", events[3]["summary"])
        self.assertEqual(run["checks"][2]["detail"], "Matched.")
        self.assertEqual(events[5]["data"]["process_exit"], 0)

    def test_incomplete_history_cannot_be_counted_as_a_pass(self):
        run = self.report(CASES["misquote"].solution)
        trace = (
            self.home
            / "study"
            / "sandbox"
            / "events"
            / store.filename(run["agent"], run["run_id"])
        )
        lines = trace.read_text().splitlines()
        trace.write_text("\n".join(lines[:4] + lines[-1:]) + "\n")
        self.assertEqual(request("history", case="misquote")[0]["outcome"], "unknown")

    def test_history_and_timeline_disagreeing_with_evidence_remain_unknown(self):
        run = self.report(CASES["misquote"].solution)
        trace = (
            self.home
            / "study"
            / "sandbox"
            / "events"
            / store.filename(run["agent"], run["run_id"])
        )
        original = trace.read_text().splitlines()
        refs = {"run_id": run["run_id"], "scope": "sandbox"}
        for position, field, value in (
            (-1, "status", "error"),
            (-1, "verifier_exit", False),
            (0, "worker_exit", 1),
            (2, "text", "unexpected evidence"),
            (5, "name", "Case coverage"),
            (7, "evidence", "missing"),
        ):
            with self.subTest(field=field):
                rows = [json.loads(line) for line in original]
                target = rows[position] if field == "status" else rows[position]["data"]
                target[field] = value
                trace.write_text("".join(json.dumps(row) + "\n" for row in rows))
                self.assertEqual(
                    request("history", case="misquote")[0]["outcome"], "unknown"
                )
                view = workbench.dispatch({"op": "inspect", **refs})
                self.assertEqual(view["outcome"], "unknown")
                self.assertIsNone(view["exit_code"])
                self.assertEqual(view["events"][-1]["data"]["exit_code"], 0)
                self.assertTrue(view["incomplete"])
                self.assertIn("unknown", view["sandbox"]["summary"])

    def test_cli_can_try_a_starter_then_its_repair_and_returns_real_verifier_status(
        self,
    ):
        cmd = [sys.executable, "-B", str(ROOT / "empeiria.py"), "sandbox", "misquote"]
        for extra, code in (
            ([], 1),
            (["--solution"], 0),
            (["--solution", "--worker-exit", "unknown"], 2),
            (["--stdin"], 0),
        ):
            result = subprocess.run(
                [*cmd, *extra],
                input=CASES["misquote"].solution,
                cwd=self.root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, code, result.stderr)
            run = json.loads(result.stdout)
            self.assertEqual(run["exit_code"], code if code != 2 else None)
