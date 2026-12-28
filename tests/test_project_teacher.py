"""The project tutor may explain evidence but cannot write it or invent references."""

import json
from unittest.mock import patch

from faultbook.workbench import dispatch
from tests.support import PrivateHome


class Teacher(PrivateHome):
    def setUp(self):
        super().setUp()
        self.send("run_start", project="Garden")
        self.send("output", stream="stderr", text="WARN Slow scan")
        self.send("output", stream="stderr", text="WARN Slow scan")
        self.send("check", "error", name="load", text="five rows missing")
        self.send(
            "file_change",
            path="read.py",
            explanation="The import was dropping the last row.",
        )
        self.send("check", "ok", name="load", text="all rows present")
        self.send("message", role="final", text="Done")
        self.send("run_end", "ok", exit_code=0)
        self.send("run_start", run="two", project="Kitchen")
        self.send("message", run="two", role="user", text="other-project-sentinel")
        self.projects = {
            p["name"]: p["id"] for p in dispatch({"op": "projects"})["projects"]
        }

    def ask(self, q, project="Garden", **args):
        return dispatch(
            {
                "op": "project_ask",
                "question": q,
                "project": self.projects[project],
                **args,
            }
        )

    def view(self, project="Garden"):
        return dispatch({"op": "project", "project": self.projects[project]})

    def test_lessons_show_observation_and_practice_separately(self):
        view = self.view()
        refs = {e["id"]: e for e in view["evidence"]}
        for q, expected in (
            ("What was missing from the answer?", "exact"),
            ("Why did the check recover?", "load"),
            ("Did it pass?", "code 0"),
            ("What did the worker explain?", "last row"),
            ("Explain warning #2", "Slow scan"),
            ("What repeated?", "same session"),
            ("Give me a summary", "session"),
        ):
            with self.subTest(q=q):
                out = self.ask(q)
                self.assertEqual(out["source"], "guide")
                self.assertTrue(out["refs"])
                self.assertFalse(set(out["refs"]) - set(refs))
                self.assertIn(expected, out["text"])
                self.assertIn("?", out["practice"])
                self.assertTrue(out["lesson"])
                self.assertNotIn("other-project-sentinel", json.dumps(out))
        self.assertFalse((self.home / "review").exists())

    def test_missing_reports_and_checks_stay_unknown(self):
        for q in (
            "What did the worker leave out?",
            "What was the exit code?",
            "Did the checks pass?",
            "What was their reasoning?",
        ):
            with self.subTest(q=q):
                self.assertIn("unknown", self.ask(q, "Kitchen")["text"].casefold())
        foreign = self.view("Kitchen")["graph"]["root"]
        for req in (
            {"focus": foreign},
            {"focus": "bogus"},
            {"mode": "external"},
            {"history": ["a"] * 8},
            {"model": "file://test"},
            {"server": "http://example.invalid"},
            {"external": True},
        ):
            with self.assertRaises(ValueError):
                self.ask("why?", **req)
        for q in ("", None, " " * 5, "x" * 1201):
            with self.assertRaises(ValueError):
                self.ask(q)
        self.assertIn(
            "unknown", self.ask("What was the result of event #999?")["text"].lower()
        )

    def test_focus_and_followup_stay_with_the_selected_evidence(self):
        view = self.view()
        file = next(n for n in view["graph"]["nodes"] if n["kind"] == "file")
        out = self.ask("Explain this", focus=file["id"])
        self.assertIn("read.py", out["text"])
        self.assertIn(file["refs"][0], out["refs"])
        out = self.ask("Why?", history=["What did the worker explain?"])
        self.assertIn("last row", out["text"])

    def test_local_model_is_explicit_receives_only_evidence_and_cannot_name_foreign_sources(
        self,
    ):
        view = self.view()
        refs = [e["id"] for e in view["evidence"]]
        dispatch(
            {
                "op": "project_section",
                "project": self.projects["Garden"],
                "version": 0,
                "title": "Plans",
                "body": "manual-note-sentinel",
            }
        )
        answer = {
            "lesson": "Use the exit to judge the process.",
            "practice": "Which event records the exit?",
            "sources": [1],
        }
        usage = {"prompt_tokens": 300, "completion_tokens": 41}
        with patch("teach.local.answer", return_value=(answer, usage)) as generate:
            self.ask("Did it pass?")
            self.assertFalse(generate.called)
            out = self.ask("Did it pass? token=fake-value", mode="model")
            self.assertEqual(out["source"], "model")
            self.assertEqual(out["usage"], usage)
            self.assertNotIn("usage", self.ask("Did it pass?"))
            self.assertTrue(out["unverified"])
            self.assertIn("Use the exit", out["lesson"])
            self.assertFalse(set(out["model_refs"]) - set(refs))
            args = str(generate.call_args)
            self.assertNotIn("fake-value", args)
            self.assertNotIn("manual-note-sentinel", args)
            self.assertNotIn("other-project-sentinel", args)
            self.assertIn("Exit code 0", args)
        for bad in (
            {**answer, "sources": [999]},
            {**answer, "sources": [True]},
            {**answer, "sources": []},
            {**answer, "tool": "read"},
            {**answer, "usage": usage},
            {**answer, "lesson": "<think>private</think>"},
            {**answer, "lesson": "token=fake-value"},
            {
                **answer,
                "lesson": "The process exited with code 0, meaning the task succeeded despite the fallback.",
            },
            {**answer, "lesson": "The task failed with certainty."},
            {**answer, "practice": "The task was successful."},
            None,
        ):
            with (
                self.subTest(bad=bad),
                patch("teach.local.answer", return_value=(bad, None)),
            ):
                out = self.ask("Did it pass?", mode="model")
                self.assertEqual(out["source"], "guide")
                self.assertTrue(out["fallback"])
                self.assertNotIn("private", out["text"])
        with patch("teach.local.answer", side_effect=TimeoutError):
            self.assertTrue(self.ask("why?", mode="model")["fallback"])

    def test_repeated_warning_beats_a_different_failure_with_overlapping_words(self):
        self.send(
            "tool_result",
            "error",
            name="sample import",
            output="expected 8 rows, got 7",
        )
        out = self.ask(
            "Teach me about the repeated warning. Did it prove that the import failed?"
        )
        self.assertIn("Slow scan", out["text"])
        self.assertIn("code 0", out["text"])
        self.assertNotIn("Sample import failed", out["text"])
        evidence = {e["id"]: e for e in self.view()["evidence"]}
        self.assertEqual(
            [evidence[r]["kind"] for r in out["refs"]], ["output", "output", "run_end"]
        )
        out = self.ask("Which error affected the import?")
        self.assertIn("Sample import failed", out["text"])
        out = self.ask("Did it pass?", history=["What did the worker explain?"])
        self.assertIn("code 0", out["text"])
        out = self.ask("Explain the agent's warning")
        self.assertIn("Slow scan", out["text"])

    def test_named_question_does_not_silently_pick_an_unrelated_result(self):
        self.send("output", text="WARN Missing archive")
        self.send("check", "ok", name="size")
        for question in (
            "Explain the semaphore warning",
            "Did the semaphore test pass?",
        ):
            with self.subTest(question=question), patch("teach.local.answer") as model:
                reply = self.ask(question, mode="model")
                self.assertIn("unknown", reply["text"].casefold())
                self.assertEqual(reply["refs"], [])
                self.assertFalse(model.called)
        self.assertIn("Missing archive", self.ask("Why the archive warning?")["text"])
        self.assertIn("size", self.ask("Did the size check pass?")["text"])

    def test_clear_named_questions_and_unobserved_subjects(self):
        self.assertIn(
            "1 failure, 1 pass and 0 unknown results",
            self.ask("Did load pass?")["text"],
        )
        self.assertIn(
            "Slow scan", self.ask("Why did the slow scan warning appear today?")["text"]
        )
        for question in ("Tell me about the pinecone", "What about the violet canary?"):
            with self.subTest(question=question), patch("teach.local.answer") as model:
                out = self.ask(question, mode="model")
                self.assertEqual(out["refs"], [])
                self.assertIn("unknown", out["text"].casefold())
                self.assertFalse(model.called)
        self.assertTrue(self.ask("What should I learn from this project?")["refs"])

    def test_aggregate_checks_include_failing_and_unknown_results(self):
        self.send("check", "ok", name="size")
        self.send("check", "unknown", name="signature")
        reply = self.ask("Did the checks pass?")
        self.assertIn("2 checks passed", reply["text"])
        self.assertIn("1 check failed", reply["text"])
        self.assertIn("1 check returned no verifiable result", reply["text"])
        self.assertEqual(len(set(reply["refs"])), 4)
        self.assertNotIn("code 0", reply["text"])

    def test_disclosure_cites_both_sides_before_truncating_any_source_group(self):
        for i in range(32):
            run = f"extra{i}"
            self.send("run_start", run=run, project="Garden")
            self.send("output", run=run, text="WARN Slow scan")
            self.send("message", run=run, role="final", text="Done")
        view = self.view()
        by_id = {e["id"]: e for e in view["evidence"]}
        with patch("teach.local.answer", return_value=None) as model:
            reply = self.ask("What did they leave out?", mode="model")
        self.assertLessEqual(len(reply["refs"]), 30)
        first, second = [by_id[r] for r in reply["refs"][:2]]
        self.assertEqual(first["run"], second["run"])
        self.assertEqual({first["kind"], second["kind"]}, {"message", "output"})
        self.assertIn("Slow scan", str(model.call_args.args[-1]))

    def test_teaches_more_than_one_warning_and_keeps_the_named_followup(self):
        self.send("output", text="WARN Memory budget exceeded")
        self.send("output", text="WARN Unrelated warning")
        evidence = {e["id"]: e["summary"] for e in self.view()["evidence"]}
        for question in (
            "What were the warnings?",
            "Explain the 2 slow scan warnings and the memory budget warning.",
        ):
            out = self.ask(question)
            self.assertIn("Slow scan", out["text"])
            self.assertIn("Memory budget exceeded", out["text"])
            self.assertTrue(any("Memory budget" in evidence[r] for r in out["refs"]))
        self.assertNotIn("Unrelated warning", out["text"])
        named = "Why the memory budget warning?"
        for history in ([named], [named, "Why?"]):
            followup = self.ask("Tell me more", history=history)
            self.assertIn("Memory budget exceeded", followup["text"])
            self.assertNotIn("Slow scan", followup["text"])

    def test_recovery_question_names_only_checks_with_observed_recoveries(self):
        self.send("check", "error", name="size")
        self.send("check", "ok", name="other")
        out = self.ask("Which checks recovered?")
        self.assertIn("load", out["text"])
        self.assertNotIn("size", out["text"])
        view = self.view()
        recovered = next(c for c in view["study"]["checks"] if c["recovered"])
        self.assertEqual(set(out["refs"]), set(recovered["pairs"][0]))

    def test_tutor_settings_are_not_changeable_through_ipc(self):
        for action in (
            "enable-teacher",
            "project_enable_teacher",
            "configure_teacher",
            "teacher_settings",
        ):
            with self.assertRaises(ValueError):
                dispatch({"op": action, "path": "/tmp/invalid"})
        self.assertFalse(self.view()["teacher"]["local_model"])
        self.assertFalse((self.home / "review").exists())
