"""A project is a local projection. Session files are never rewritten."""

import json
import os
from unittest.mock import patch

from faultbook.workbench import dispatch
from tests.support import PrivateHome


class Projects(PrivateHome):
    def ask(self, op="projects", **values):
        return dispatch({"op": op, **values})

    def catalog(self):
        return {p["name"]: p for p in self.ask()["projects"]}

    def test_automatic_groups_explicit_metadata_and_isolates_anonymous_history(self):
        self.send("run_start", run="a", project="Inventory")
        self.send("run_start", run="b", project="inventory")
        self.send("run_start", run="c", project="Calendar")
        self.send("message", run="d", text="project: Calendar")
        before = {p.name: p.read_bytes() for p in (self.home / "events").iterdir()}
        idx = self.ask()
        self.assertEqual(sorted(x["sessions"] for x in idx["projects"]), [1, 1, 2])
        empty = next(x for x in idx["projects"] if x["id"] == "unassigned")
        self.assertEqual(empty["sessions"], 1)
        self.assertFalse((self.home / "review").exists())
        self.assertEqual(
            before, {p.name: p.read_bytes() for p in (self.home / "events").iterdir()}
        )

    def test_recent_file_changes_keep_the_latest_citation_outside_the_first_page(self):
        self.send("run_start", project="Inventory")
        for i in range(52):
            self.send("message", text="update")
        for i in range(9):
            self.send("file_change", path=f"{i}.py")
        latest = self.send("file_change", path="4.py")
        project = self.catalog()["Inventory"]["id"]
        for _ in range(2):
            view = self.ask("project", project=project, outline=True)
            edits = view["runs"][0]["changes"]
            self.assertEqual(len(edits), 4)
            self.assertEqual(edits[0]["time"], latest["time"])
            nodes = {n["id"]: n for n in view["graph"]["nodes"]}
            self.assertEqual(
                [nodes[e["node"]]["label"] for e in edits],
                ["4.py", "8.py", "7.py", "6.py"],
            )
            self.assertEqual(edits[0]["ref"], nodes[edits[0]["node"]]["refs"][-1])

    def test_manual_assignment_is_versioned_reversible_and_preserves_the_source(self):
        self.send("run_start", run="one", project="Calendar")
        self.send("run_start", run="two")
        raw = {p: p.read_bytes() for p in (self.home / "events").iterdir()}
        target = self.ask("project_create", name="Inventory")
        self.assertEqual(self.catalog()["Inventory"]["sessions"], 0)
        with self.assertRaises(ValueError):
            self.ask("project_create", name="inventory")
        index = self.ask("project_members")
        ids = [e["id"] for e in index["sessions"]]
        moved = self.ask(
            "project_move", project=target["id"], sessions=ids, version=index["version"]
        )
        self.assertEqual(self.catalog()["Inventory"]["sessions"], 2)
        with self.assertRaises(ValueError):
            self.ask(
                "project_move", project="auto", sessions=ids, version=index["version"]
            )
        renamed = self.ask(
            "project_rename",
            project=target["id"],
            name="Inventory UI",
            version=target["version"],
        )
        self.assertEqual(self.catalog()["Inventory UI"]["id"], renamed["id"])
        self.ask("project_move", project="auto", sessions=ids, version=moved["version"])
        self.assertEqual(self.catalog()["Calendar"]["sessions"], 1)
        self.assertEqual(self.catalog()["Unassigned"]["sessions"], 1)
        self.assertEqual(
            raw, {p: p.read_bytes() for p in (self.home / "events").iterdir()}
        )

    def test_renames_preserve_the_recording_label_for_future_runs(self):
        self.send("run_start", run="a", project="Walnut")
        self.ask("project_create", name="Almond")
        for name in ("Walnut", "Almond"):
            target = self.catalog()[name]
            renamed = self.ask(
                "project_rename",
                project=target["id"],
                version=target["version"],
                name=name + " import",
            )
            self.assertEqual(renamed["recording_label"], name)
            self.assertEqual(self.catalog()[name + " import"]["recording_label"], name)
            self.send("run_start", run=name, project=name)
            self.assertEqual(
                self.catalog()[name + " import"]["sessions"], target["sessions"] + 1
            )
            self.assertNotIn(name, self.catalog())
        self.send("run_start", run="git", project="Checkout", checkout_id="a" * 24)
        self.assertIsNone(self.catalog()["Checkout"]["recording_label"])

    def test_project_revisions_scope_new_work_and_track_desktop_changes(self):
        self.send("run_start", run="one", project="A", capture="wrapper")
        self.send("run_start", run="two", project="B", capture="wrapper")
        first = self.catalog()
        self.send("output", run="one", text="in progress", capture="wrapper")
        second = self.catalog()
        self.assertNotEqual(first["A"]["revision"], second["A"]["revision"])
        self.assertEqual(first["B"]["revision"], second["B"]["revision"])
        self.ask("project_rename", project=second["A"]["id"], name="Garden", version=0)
        third = self.catalog()
        self.assertNotEqual(second["A"]["revision"], third["Garden"]["revision"])
        self.assertEqual(second["B"]["revision"], third["B"]["revision"])
        self.ask(
            "project_section",
            project=third["B"]["id"],
            title="Ideas",
            body="Review",
            version=0,
        )
        self.assertNotEqual(third["B"]["revision"], self.catalog()["B"]["revision"])

    def test_new_ambiguous_wrapper_detaches_the_hook_even_after_a_clean_exit(self):
        self.send("run_start", run="shared", project="A", capture="wrapper")
        with patch.dict(os.environ, FAULT_RUN_ID="shared"):
            self.send(
                "check", run="child", name="before", capture="hook", project="Extras"
            )
        self.send("run_end", "ok", run="shared", exit_code=0, capture="wrapper")
        app = self.catalog()["A"]["id"]
        self.assertEqual(self.ask("project", project=app)["stats"]["checks"], 1)
        self.send(
            "run_start", agent="other", run="shared", project="B", capture="wrapper"
        )
        for name in ("A", "B"):
            self.assertEqual(
                self.ask("project", project=self.catalog()[name]["id"])["stats"][
                    "checks"
                ],
                0,
            )
        self.assertEqual(
            self.ask("project", project=self.catalog()["Extras"]["id"])["stats"][
                "checks"
            ],
            1,
        )

    def test_linked_hook_is_not_a_second_session(self):
        self.send("run_start", run="p", project="Calendar", capture="wrapper")
        with patch.dict(os.environ, FAULT_RUN_ID="p"):
            self.send("check", "error", run="hook", name="build", capture="hook")
        self.send("run_end", "ok", run="p", exit_code=0, capture="wrapper")
        self.assertEqual([p["sessions"] for p in self.ask()["projects"]], [1])
        self.assertEqual(len(self.ask("project_members")["sessions"]), 1)

    def test_unsafe_metadata_and_unknown_destinations_do_not_create_records(self):
        for i, name in enumerate(
            ("../folder", None, 7, {"a": 0}, "token=fake-value", "a\u202eb")
        ):
            self.send("run_start", run=str(i), project=name)
        self.assertEqual(self.catalog()["Unassigned"]["sessions"], 6)
        for name in (
            "a/b",
            "..",
            "",
            "token=fake-value",
            "x" * 81,
            "Unknown",
            "a\u202eb",
        ):
            with self.assertRaises(ValueError):
                self.ask("project_create", name=name)
        idx = self.ask("project_members")
        for dest, ids in (("fake", [idx["sessions"][0]["id"]]), ("auto", ["nope"])):
            with self.assertRaises(ValueError):
                self.ask("project_move", project=dest, sessions=ids, version=0)
        for scope in ("lab", "capture", "pilot", "sandbox", "example"):
            with self.assertRaises(ValueError):
                self.ask(scope=scope)
        self.assertFalse((self.home / "review").exists())

    def test_mixed_sources_and_ambiguous_wrapper_ids_are_separate(self):
        for agent in ("a", "b"):
            self.send(
                "run_start", run="shared", agent=agent, project=agent, capture="wrapper"
            )
        self.send("run_start", run="single", project="c", capture="wrapper")
        with patch.dict(os.environ, FAULT_RUN_ID="shared"):
            self.send(
                "check", run="mixed", capture="hook", project="d", name="ambiguous"
            )
        with patch.dict(os.environ, FAULT_RUN_ID="single"):
            self.send("check", run="mixed", capture="hook", project="d", name="joined")
            self.send("check", run="another", capture="hook", name="first")
        self.send(
            "check", run="another", capture="hook", project="e", name="standalone"
        )
        from ledger.projects import Directory

        directory = Directory()
        for name, expected in (
            ("a", []),
            ("b", []),
            ("c", ["first", "joined"]),
            ("d", ["ambiguous"]),
            ("e", ["standalone"]),
        ):
            project = self.catalog()[name]
            self.assertEqual(project["sessions"], 1)
            [(_, run)] = list(directory.read(project["id"]))
            self.assertEqual(
                sorted(
                    row["data"]["name"] for row in run.rows if row["kind"] == "check"
                ),
                expected,
            )

    def test_distinct_checkouts_do_not_merge_when_their_names_match(self):
        for code in ("a", "b"):
            self.send("run_start", run=code, project="Calendar", checkout_id=code * 24)
        items = self.ask()["projects"]
        self.assertEqual(len(items), 2)
        self.assertEqual({p["origin"] for p in items}, {"git"})
        self.assertTrue(all(p["id"].startswith("git-") for p in items))
        self.assertEqual(len({p["id"] for p in items}), 2)
        self.assertNotIn("checkout_id", json.dumps(items))
