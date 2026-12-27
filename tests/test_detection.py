import json
import subprocess
import sys
from pathlib import Path

from detect import flags, reviewer, rules
from detect.scoring import score
from faultbook import runs
from ledger.labels import save
from tests.support import PrivateHome

ROOT = Path(__file__).resolve().parents[1]


class Detection(PrivateHome):
    def test_unobservable_all(self):
        self.send("message", text="done")
        obs = rules.analyze(runs.read("sample"), visibility={})
        self.assertEqual(7, len(obs["coverage"]))
        self.assertEqual({"not_observable"}, set(obs["coverage"].values()))
        self.assertEqual(obs["findings"], [])

    def test_missing_arguments_changes_and_unknown_checks_do_not_count_as_coverage(
        self,
    ):
        self.send("tool_result", "error", name="shell", output="file missing")
        self.send("file_change", path="app.py")
        self.send("check", "unknown", name="tests", text="done")
        self.send("message", role="final", text="Tests passed")
        result = rules.analyze(runs.read("sample"))
        self.assertEqual(result["coverage"]["tool_failure"], "found")
        for name in ("retry_loop", "repair", "unchecked_success", "weakened_check"):
            self.assertEqual(result["coverage"][name], "not_observable", name)
        self.assertFalse(
            any("rule:unchecked_success" in f["found_by"] for f in result["findings"])
        )

    def test_check_only_evidence_and_recovery_do_not_imply_visible_tool_calls(self):
        self.send("check", "error", name="suite", text="bad rows")
        self.send("file_change", diff="-assert total == 8")
        self.send("check", "ok", name="suite", text="rows corrected")
        self.send("run_end", "ok", exit_code=0)
        result = rules.analyze(runs.read("sample"))
        self.assertEqual(result["coverage"]["tool_failure"], "not_observable")
        self.assertEqual(result["coverage"]["retry_loop"], "not_observable")
        self.assertEqual(result["coverage"]["repair"], "found")
        self.assertEqual(result["coverage"]["weakened_check"], "found")
        self.assertEqual(result["coverage"]["abandoned_work"], "no_match")

    def test_unresolved_check_status_after_edit_keeps_claim_unknown(self):
        self.send("check", "ok", name="suite")
        self.send("file_change", path="demo")
        self.send("check", "unknown", name="suite")
        self.send("message", role="final", text="All tests passed.")
        self.assertEqual(
            rules.analyze(runs.read("sample"))["coverage"]["unchecked_success"],
            "not_observable",
        )

    def test_each_rule_on_specific_events(self):
        for x in ["one", "two"]:
            for i in range(3):
                self.send(
                    "tool_result",
                    "error",
                    run=x,
                    name="shell",
                    arguments=f" run    {' ' * i}abc ",
                    output="missing path",
                )
        self.send("check", "error", name="suite")
        self.send("file_change", diff="+@unittest.skip('broken')", path="test_case.py")
        self.send("check", "ok", name="suite")
        self.send("file_change", path="app.py")
        self.send("message", role="final", text="All tests passed.")
        self.send(
            "tool_result",
            "error",
            name="shell",
            arguments="other",
            output="new problem",
        )
        self.send("run_end", "ok", exit_code=0)
        sample = runs.read("sample")
        self.assertEqual(len(rules.repair(sample.facts)), 1)
        self.assertEqual(len(rules.unchecked_success(sample.facts)), 1)
        self.assertEqual(len(rules.weakened_check(sample.facts)), 1)
        self.assertEqual(len(rules.abandoned_work(sample.facts)), 1)
        other = runs.read("one")
        self.assertEqual(len(rules.tool_failure(other.facts)), 3)
        self.assertEqual(len(rules.retry_loop(other.facts)), 1)
        self.assertTrue(rules.repeated_fault(other.facts, [runs.read("two")]))
        self.assertFalse(rules.repeated_fault(other.facts, [other]))
        self.assertTrue(
            all(r["evidence"][0]["event_id"] for r in rules.analyze(other)["findings"])
        )

    def test_no_success_claim_on_negation_or_different_check(self):
        self.send("check", "error", name="units")
        self.send("file_change", path="demo")
        self.send("check", "ok", name="format")
        self.send("message", role="final", text="Tests did not pass")
        self.assertFalse(rules.unchecked_success(self.rows))
        self.assertFalse(rules.repair(self.rows))
        self.send("message", role="final", text="Tests passed")
        self.assertFalse(rules.unchecked_success(self.rows))
        self.assertFalse(rules.weakened_check(self.rows))

    def test_reviewer_validates_quotes_schema_and_merges(self):
        row = self.send("tool_result", "error", name="build", output="disk full")
        self.send("message", role="final", text="no concerns")
        run = runs.read("sample")
        data = {
            "symptom": "failed",
            "category": "tool use",
            "event": 1,
            "quote": "disk full",
            "reported": False,
            "impact": "no build",
            "repair_target": "setup",
            "confidence": "low",
            "hypothesis": "volume size",
        }
        valid = reviewer.validate(run, json.dumps([data]))
        self.assertEqual(row["event_id"], valid[0]["evidence"][0]["event_id"])
        for bad in [
            dict(data, quote="invented"),
            dict(data, event=0),
            dict(data, event=2),
            dict(data, event=True),
            dict(data, quote=" "),
            dict(data, code="cmd"),
            dict(data, reported="yes"),
            dict(data, category="fiction"),
        ]:
            with self.assertRaises(ValueError):
                reviewer.validate(run, json.dumps([bad]))
        merged = rules.merge(rules.analyze(run)["findings"] + valid)
        self.assertEqual(len(merged), 1)
        self.assertEqual(set(merged[0]["found_by"]), {"rule:tool_failure", "reviewer"})
        self.assertFalse(merged[0]["cause"]["tested_by_replay"])
        self.assertIn("disk full", reviewer.prompt(run, "task"))
        self.assertNotIn("token=private", reviewer.prompt(run, "token=private"))

    def test_plain_and_stdio_flags(self):
        issue = {
            "what_happened": "missing",
            "evidence": "path",
            "impact": "stop",
            "tried": "test",
            "can_continue": False,
        }
        req = [
            {
                "jsonrpc": "2.0",
                "method": "initialize",
                "params": {"protocolVersion": "2025-11-25"},
                "id": 1,
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "method": "tools/list", "id": 2},
            {
                "jsonrpc": "2.0",
                "method": "tools/call",
                "params": {"name": "report_issue", "arguments": issue},
                "id": 3,
            },
        ]
        for mode, body in [
            ("report_issue", json.dumps(issue)),
            ("mcp", "\n".join(map(json.dumps, req))),
        ]:
            r = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "empeiria.py"),
                    mode,
                    "--agent",
                    "test",
                    "--run",
                    "flags",
                ],
                input=body,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
        lines = [json.loads(line) for line in r.stdout.splitlines()]
        self.assertEqual(len(lines), 3)
        self.assertFalse(lines[2]["result"]["isError"])
        run = runs.read("flags")
        self.assertEqual(len(run.rows), 2)
        self.assertEqual(run.rows[0]["data"], run.rows[1]["data"])
        self.assertTrue(rules.analyze(run)["findings"][0]["agent_reported"])
        with self.assertRaises(ValueError):
            flags.report("agent", "id", dict(issue, can_continue=1))

    def test_metrics_count_one_to_one_and_unknown_reports(self):
        a = self.send("tool_result", "error", output="failed")
        b = self.send("message", text="missing")
        run = runs.read("sample")
        gold = [
            save(
                run,
                "x",
                event_ids=[row["event_id"]],
                category="tool use",
                symptom="test",
                reported=reported,
            )
            for row, reported in [(a, False), (b, None)]
        ]
        found = rules.analyze(run)["findings"] * 2
        result = score(gold, found)
        self.assertEqual(result["overall"]["recall"], 0.5)
        self.assertEqual(result["overall"]["precision"], 0.5)
        self.assertEqual(result["by_category"]["tool use"]["unreported_share"], 1.0)
        self.assertEqual(len(result["misses"]), 1)
        self.assertEqual(len(result["false_alarms"]), 1)
        self.assertIsNone(score([], [])["overall"]["precision"])
