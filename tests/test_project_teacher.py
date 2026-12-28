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
        with patch("teach.local.answer", return_value=answer) as generate:
            self.ask("Did it pass?")
            self.assertFalse(generate.called)
            out = self.ask("Did it pass? token=fake-value", mode="model")
            self.assertEqual(out["source"], "model")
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
            with self.subTest(bad=bad), patch("teach.local.answer", return_value=bad):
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
