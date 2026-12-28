import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from faultbook.workbench import dispatch
from test_atif import legacy
from tests.support import PrivateHome

ROOT = Path(__file__).resolve().parents[1]


class Workbench(PrivateHome):
    def send_run(self):
        self.send(
            "run_start", capture="wrapper", command=["worker", "inspect a small file"]
        )
        self.send(
            "output", capture="wrapper", stream="stderr", text="WARN missing index"
        )
        self.send(
            "output", capture="wrapper", stream="stderr", text="WARN missing index"
        )
        self.send("message", role="final", text="15")
        self.send("run_end", "ok", capture="wrapper", exit_code=0)

    def test_project_ipc_skips_unrelated_engines_and_command_setup(self):
        self.send("run_start", project="Census")
        key = dispatch({"op": "projects"})["projects"][0]["id"]
        program = """
import sys
before = set(sys.modules)
import empeiria
result = empeiria.main()
assert "http.client" not in sys.modules
assert "adapters.provider" not in sys.modules
assert "teach.exercises" not in sys.modules
assert "diagnose.replay" not in sys.modules
assert "argparse" not in set(sys.modules) - before
assert result == 0
"""
        for op in ("projects", "project", "project_search", "project_ask"):
            with self.subTest(op=op):
                req = {"op": op}
                if op != "projects":
                    req["project"] = key
                if op == "project_search":
                    req["query"] = "Census"
                if op == "project_ask":
                    req["question"] = "What happened?"
                proc = subprocess.run(
                    [sys.executable, "-B", "-c", program, "request"],
                    cwd=ROOT,
                    input=json.dumps(req),
                    check=False,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(proc.stdout), dispatch(req))

    def test_desktop_never_opens_sealed_seed_or_private_attempts(self):
        self.assertEqual(dispatch({"op": "studies"})["transfer"]["status"], "planned")
        folder = self.home / "study" / "transfer"
        folder.mkdir(parents=True, mode=0o700)
        (folder / "seed.json").write_text("private value")
        (folder / "freeze.json").write_text("private value")

        def info():
            return dispatch({"op": "studies"})["transfer"]

        self.assertEqual(info(), {"complete": False, "status": "frozen", "attempts": 0})
        (folder / "opened.json").write_text("private value")
        (folder / "attempt-0001.json").write_text("private value")
        self.assertEqual(
            info(), {"complete": False, "status": "running", "attempts": 1}
        )
        (folder / "aborted.json").write_text("private value")
        self.assertEqual(info()["status"], "aborted")
        (folder / "completion.json").symlink_to(folder / "seed.json")
        with self.assertRaises((OSError, ValueError)):
            info()
        with self.assertRaises(ValueError):
            dispatch({"op": "list", "scope": "transfer"})

    def test_no_record_real_or_demo(self):
        self.assertEqual(dispatch({"op": "list"})["runs"], [])
        example = dispatch({"op": "inspect", "scope": "example", "run_id": "example"})
        self.assertTrue(example["example"])
        self.assertTrue(example["groups"])
        self.assertFalse(self.home.exists())
        with self.assertRaises(ValueError):
            dispatch({"op": "save_label", "scope": "example", "run_id": "example"})

    def test_answer_has_clickable_sources_and_no_network(self):
        self.send_run()
        with patch("adapters.provider.ask") as provider:
            view = dispatch({"op": "inspect", "run_id": "sample"})
            self.assertEqual(view["answer"], "15")
            self.assertEqual(view["groups"][0]["numbers"], [2, 3])
            answer = dispatch(
                {
                    "op": "ask",
                    "run_id": "sample",
                    "question": "What did the report omit?",
                }
            )
            self.assertEqual(answer["numbers"], [2, 3])
            self.assertIn("missing index", answer["text"])
            self.assertIn(
                "0",
                dispatch({"op": "ask", "question": "exit code", "run_id": "sample"})[
                    "text"
                ],
            )
            with self.assertRaises(ValueError):
                dispatch(
                    {
                        "op": "ask",
                        "run_id": "sample",
                        "question": "send",
                        "external": True,
                    }
                )
            provider.assert_not_called()

    def test_explain_specific_warning_and_avoid_inference_without_a_reply(self):
        self.send(
            "output", capture="wrapper", stream="stderr", text="WARN unexpected command"
        )
        self.send(
            "output",
            capture="wrapper",
            stream="stderr",
            text="WARN Exceeded skills context budget. All skill descriptions were removed and 53 additional skills were not included in the model-visible skills list.",
        )

        def ask(question):
            return dispatch({"op": "ask", "question": question, "run_id": "sample"})

        self.assertIn("unknown", ask("What did the agent leave out?")["text"])
        self.send("message", role="final", text="15")
        special = ask("Explain the context budget warning")
        self.assertEqual(special["numbers"], [2])
        self.assertIn("53", special["text"])
        self.assertIn("discovery", special["text"])
        self.assertEqual(ask("What did the agent leave out?")["numbers"], [1, 2])
        self.assertEqual(ask("Were there any errors?")["numbers"], [])

    def test_prompt_for_a_full_timeline_or_a_range_keeps_raw_occurrences(self):
        self.send_run()

        def ask(question):
            return dispatch({"op": "ask", "run_id": "sample", "question": question})

        full = ask("Show the full timeline and explain what the agent left out")
        self.assertEqual(full["numbers"], [1, 2, 3, 4, 5])
        self.assertIn("#5", full["text"])
        self.assertEqual(full["text"].count("WARN missing index"), 2)
        self.assertIn("exit 0", full["text"])
        self.assertIn("final answer", full["text"])
        self.assertIn("UTC", full["text"])
        for q in ("Show events 2 to 4", "#2–4", "Timeline #2-#4"):
            self.assertEqual(ask(q)["numbers"], [2, 3, 4])
        with self.assertRaises(ValueError):
            ask("events 3 to 700000000")
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "empeiria.py"),
                "ask",
                "sample",
                "Full timeline",
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["numbers"], [1, 2, 3, 4, 5])

    def test_prompt_has_a_bounded_page_and_handles_missing_times(self):
        self.send("message", capture="import", role="user", text="check", source={})
        result = dispatch(
            {"op": "ask", "run_id": "sample", "question": "Show the timeline"}
        )
        self.assertIn("unknown time", result["text"])
        for _ in range(105):
            self.send("message", capture="import", text="event")
        result = dispatch({"op": "ask", "run_id": "sample", "question": "timeline"})
        self.assertEqual(result["numbers"], list(range(1, 101)))
        self.assertIn("101", result["text"])
        tail = dispatch({"op": "ask", "run_id": "sample", "question": "events 101–106"})
        self.assertEqual(tail["numbers"], list(range(101, 107)))

    def test_remote_example_only_links_real_references_and_omits_unsupported_citations(
        self,
    ):
        with patch(
            "adapters.provider.ask", return_value="Check #2 and #999. See event 4."
        ):
            result = dispatch(
                {
                    "op": "ask",
                    "scope": "example",
                    "external": True,
                    "question": "What happened?",
                }
            )
        self.assertEqual(result["numbers"], [2, 4])
        self.assertEqual(result["source"], "external")
        self.assertTrue(result["unverified"])

    def test_action_boundaries_and_blindness(self):
        self.send_run()
        data = {
            "op": "save_label",
            "run_id": "sample",
            "who": "alex",
            "event_ids": [self.rows[1]["event_id"]],
            "symptom": "a symptom",
            "category": "unknown",
            "reported": None,
        }
        saved = dispatch(data)
        self.assertEqual(saved["human_label"], "alex")
        self.assertEqual(dispatch({"op": "labels", "who": "max"}), [])
        self.assertNotIn(
            "a symptom", json.dumps(dispatch({"op": "inspect", "run_id": "sample"}))
        )
        self.assertEqual(
            dispatch({"op": "compare", "who": "alex", "other": "max"})["compared"], 0
        )
        for bad in (
            {"op": "run", "command": "whoami"},
            {"op": "import", "path": "/etc/passwd"},
            {"op": "list", "scope": "../../"},
            {"op": "unknown"},
        ):
            with self.assertRaises((KeyError, ValueError)):
                dispatch(bad)
        self.assertEqual(os.environ["FAULT_LEDGER_HOME"], str(self.home))

    def test_atif_bytes_and_temporary_scope(self):
        result = dispatch({"op": "import", "text": json.dumps(legacy())})
        self.assertEqual(len(result), 1)
        self.assertEqual(dispatch({"op": "list", "scope": "pilot"})["runs"], [])
        self.assertEqual(len(dispatch({"op": "list"})["runs"]), 1)
        self.assertFalse((self.home / "study" / "pilot").exists())
        self.assertNotIn(
            "FAKE_PASS", json.dumps(dispatch({"op": "inspect", **result[0]}))
        )

    def test_cli_stream_never_echoes_rejected_data(self):
        for payload in (
            '{"op":"bad","password":"fake-private"}',
            '{"op":"list","op":"bad"}',
            "{}",
        ):
            proc = subprocess.run(
                [sys.executable, str(ROOT / "empeiria.py"), "request"],
                input=payload,
                text=True,
                timeout=6,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("fake-private", proc.stdout + proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)

    def test_weekly_detection_and_references(self):
        self.send("tool_result", "error", output="check exit 2", name="test")
        result = dispatch({"op": "record", "run_id": "sample"})
        self.assertEqual(len(result), 1)
        self.assertEqual(len(dispatch({"op": "weekly"})), 1)
        self.assertEqual(len(dispatch({"op": "search", "query": "test"})), 1)
        self.assertEqual(
            dispatch({"op": "replay", "key": result[0]["fault_id"]})["status"],
            "not replayable",
        )

    def test_example_titles_are_readable_and_quotes_stay_in_stored_events(self):
        view = dispatch({"op": "inspect", "scope": "example"})
        notice, error = view["groups"]
        self.assertIn("source files", notice["detail"])
        self.assertEqual(error["title"], "Sample import failed")
        self.assertIn("expected 8 rows, got 7", error["detail"])
        self.assertIn(error["quote"], view["events"][3]["summary"])
        self.assertEqual(view["events"][3]["data"]["name"], "sample import")
        self.assertEqual(view["events"][4]["summary"], "importer.py")

    def test_matching_errors_from_different_tools_remain_separate(self):
        for tool in ("read", "write"):
            self.send("tool_result", "error", name=tool, output="denied")
        view = dispatch({"op": "inspect", "run_id": "sample"})
        self.assertEqual(
            [g["title"] for g in view["groups"]], ["Read failed", "Write failed"]
        )

    def test_cross_run_is_opt_in_and_preserves_source_attribution(self):
        for name in ("a", "b"):
            self.send("tool_result", "error", run=name, name="test", output="denied")
        local = dispatch({"op": "detect", "run_id": "a"})
        self.assertEqual(local["coverage"]["repeated_fault"], "not_observable")
        result = subprocess.run(
            [sys.executable, str(ROOT / "empeiria.py"), "detect", "a", "--cross-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        findings = json.loads(result.stdout)["findings"]
        self.assertEqual(len(findings), 1)
        self.assertEqual(
            set(findings[0]["found_by"]), {"rule:repeated_fault", "rule:tool_failure"}
        )

    def test_registered_lab_choices_and_example_key_are_scoped(self):
        with patch.dict(os.environ, {"EMPEIRIA_EXAMPLE_KEY": "fake-local"}):
            self.assertEqual(len(dispatch({"op": "case_ids", "scope": "lab"})), 10)
            self.assertFalse(dispatch({"op": "list"})["external"])
            self.assertTrue(dispatch({"op": "list", "scope": "example"})["external"])
        with self.assertRaises(ValueError):
            dispatch({"op": "case_ids", "scope": "personal"})
