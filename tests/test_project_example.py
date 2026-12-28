"""The interactive project example cannot read or write the personal ledger."""

import json
from unittest.mock import patch

from faultbook.workbench import dispatch
from tests.support import PrivateHome


class ExampleProject(PrivateHome):
    def ask(self, op="project", **fields):
        return dispatch({"scope": "example", "op": op, "project": "example", **fields})

    def test_full_read_only_example_works_without_a_recording_or_index(self):
        with (
            patch(
                "faultbook.store.directory",
                side_effect=AssertionError("personal storage"),
            ),
            patch("ledger.journal.rows", side_effect=AssertionError("personal review")),
        ):
            view = self.ask(outline=True)
            self.assertEqual(view["project"]["id"], "example")
            self.assertEqual(view["stats"]["events"], 8)
            self.assertEqual(view["teacher"], {"local_model": False})
            self.assertEqual(view["sections"], [])
            self.assertEqual(view["study"]["snapshots"], [])
            self.assertEqual(view["runs"][0]["usage"]["input_tokens"], 2000)
            result = self.ask(
                "project_trajectory", run=view["runs"][0]["id"], filter="usage"
            )
            self.assertEqual([e["number"] for e in result["events"]], [4, 7])
            ref = result["events"][0]["id"]
            self.assertEqual(
                self.ask("project_sources", refs=[ref])["events"][0]["event_id"],
                "sample-4",
            )
            self.assertEqual(
                self.ask("project_search", query="source files")["matches"][0]["run"],
                view["runs"][0]["id"],
            )
            answer = self.ask("project_ask", question="What did the worker leave out?")
            self.assertEqual(answer["source"], "guide")
            self.assertTrue(answer["refs"])
            self.assertFalse(self.home.exists())

    def test_example_is_isolated_even_when_local_project_names_match(self):
        self.send("run_start", project="Example")
        self.send("output", text="private fixture")
        self.assertNotIn("private fixture", json.dumps(self.ask()))
        for action in (
            "project_create",
            "project_snapshot",
            "project_archive",
            "project_section",
            "project_move",
            "project_members",
            "project_rename",
            "projects",
        ):
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.ask(action, name="other")
        with self.assertRaises(ValueError):
            self.ask(project="unassigned")
        with self.assertRaises(ValueError):
            self.ask("project_ask", mode="model", question="What changed?")
        self.assertFalse((self.home / "review").exists())
        self.assertFalse((self.home / "index").exists())
