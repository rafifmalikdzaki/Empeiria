"""Verify each visible claim and graph relationship against local evidence."""

import json
import os

from faultbook import store
from faultbook.workbench import dispatch
from ledger import journal
from tests.support import PrivateHome


class ProjectGraph(PrivateHome):
    def index(self):
        return {p["name"]: p["id"] for p in dispatch({"op": "projects"})["projects"]}

    def project(self, name="Inventory", op="project", **req):
        return dispatch({"op": op, "project": self.index()[name], **req})

    def record(self):
        self.send(
            "run_start",
            run="one",
            project="Inventory",
            command=["worker", "Check the item totals"],
        )
        for _ in range(3):
            self.send("output", run="one", stream="stderr", text="WARN Slow scan")
        self.send("check", "error", run="one", name="rows", text="expected 8, got 7")
        self.send(
            "message", run="one", role="decision", text="Keep the header separate."
        )
        self.send(
            "file_change",
            run="one",
            path="tables.py",
            rationale="The first row names the columns.",
        )
        self.send("check", "ok", run="one", name="rows", text="got 8")
        self.send("message", run="one", role="final", text="Done.")
        self.send("run_end", "ok", run="one", exit_code=0)
        self.send("run_start", run="two", project="Inventory")
        self.send("output", run="two", stream="stderr", text="WARN Slow scan")
        self.send(
            "tool_result", "error", run="two", name="lint", output="unknown field"
        )
        self.send("file_change", run="two", paths=["tables.py", "sample.py"])
        self.send("run_end", "error", run="two", exit_code=2)
        self.send(
            "run_start", agent="other", run="one", project="Inventory", capture="import"
        )
        self.send(
            "message",
            agent="other",
            run="one",
            role="final",
            text="Done",
            capture="import",
        )
        self.send("run_end", agent="other", run="one", exit_code=0, capture="import")
        self.send(
            "run_start", run="three", project="Elsewhere", command=["unrelated-example"]
        )

    def test_exits_diagnostics_and_recurrence_are_distinct(self):
        self.record()
        view = self.project()
        self.assertNotIn("unrelated-example", json.dumps(view))
        st = view["stats"]
        for key, n in {
            "sessions": 3,
            "agents": 2,
            "events": 18,
            "passed": 1,
            "failed": 1,
            "unknown": 1,
            "warnings": 4,
            "checks": 2,
            "failed_checks": 1,
            "files": 2,
            "statements": 2,
        }.items():
            self.assertEqual(st[key], n, key)
        self.assertEqual(len(view["runs"]), 3)
        first = next(
            r for r in view["runs"] if r["run_id"] == "one" and r["agent"] == "demo"
        )
        self.assertEqual(first["label"], "worker 'Check the item totals'")
        self.assertEqual(len(view["evidence"]), 18)
        nodes = {n["id"]: n for n in view["graph"]["nodes"]}
        kinds = {n["kind"] for n in nodes.values()}
        self.assertFalse(
            {
                "project",
                "agent",
                "session",
                "diagnostic",
                "check",
                "file",
                "tool",
                "fault",
                "explanation",
            }
            - kinds
        )
        [topic] = [
            t
            for t in view["study"]["topics"]
            if nodes[t["node"]]["label"] == "Slow scan"
        ]
        self.assertEqual(
            (topic["runs"], topic["occurrences"], len(topic["unmatched"])), (2, 4, 3)
        )
        self.assertEqual(topic["comparable"], 3)
        self.assertEqual(view["study"]["checks"][0]["recovered"], 1)
        self.assertIn("Slow scan", " ".join(p["text"] for p in view["summary"]))
        repeated = next(p for p in view["summary"] if "Slow scan" in p["text"])
        clean = next(s for s in view["runs"] if s["exit_code"] == 0)
        self.assertIn(clean["end"], repeated["refs"])
        self.assertFalse((self.home / "review").exists())

    def test_graph_and_written_summary_resolve_to_actual_events(self):
        self.record()
        view = self.project()
        graph = view["graph"]
        nodes = {n["id"]: n for n in graph["nodes"]}
        refs = {r["id"]: r for r in view["evidence"]}
        self.assertEqual(len(nodes), len(graph["nodes"]))
        self.assertEqual(len(refs), len(view["evidence"]))
        self.assertTrue(view["summary"])
        for item in [*nodes.values(), *graph["edges"], *view["summary"]]:
            self.assertTrue(item["refs"], item)
            self.assertFalse(set(item["refs"]) - set(refs))
        for e in graph["edges"]:
            self.assertIn(e["source"], nodes)
            self.assertIn(e["target"], nodes)
        [file] = [
            n
            for n in nodes.values()
            if n["kind"] == "file" and n["label"] == "tables.py"
        ]
        self.assertEqual(len(file["refs"]), 2)
        self.assertEqual(len({refs[ref]["run"] for ref in file["refs"]}), 2)
        self.assertEqual(
            {ref["event_id"] for ref in refs.values()},
            {r["event_id"] for r in self.rows[:-1]},
        )
        self.assertEqual(self.project(), view)

    def test_private_or_missing_reasoning_is_never_reconstructed(self):
        self.send("run_start", project="Inventory", capture="wrapper")
        self.send("message", role="reasoning", text="hidden-1")
        self.send(
            "message", role="agent", text="I checked the file", reasoning="hidden-2"
        )
        self.send("output", text='{"type":"reasoning","content":"hidden-3"}')
        self.send("check", "error", name="lint", native={"thought": "hidden-4"})
        self.send("message", role="final", text="Done.", scratchpad="hidden-5")
        view = self.project()
        self.assertNotIn("hidden-", json.dumps(view))
        self.assertEqual(view["stats"]["unknown"], 1)
        self.assertEqual(view["stats"]["incomplete"], 1)
        self.assertEqual(view["stats"]["statements"], 1)
        self.assertIn("I checked the file", json.dumps(view))

    def test_report_matching_uses_only_verbatim_diagnostics_and_no_titles(self):
        self.send("run_start", project="Inventory")
        self.send("check", "error", name="lint")
        self.send("check", "error", name="rows", text="missing header")
        self.send("output", text="WARN " + "l" * 600)
        self.send(
            "message",
            role="final",
            text="Lint failed. We saw missing header and WARN " + "l" * 600,
        )
        view = self.project()
        self.assertEqual(view["stats"]["unmatched"], 0)
        self.assertEqual(view["stats"]["comparable"], 2)

    def test_summary_names_work_and_cites_the_report_separately(self):
        self.send("run_start", project="Inventory")
        self.send("message", role="user", text="Check row counts")
        self.send("file_change", path="inventory.py")
        self.send("message", role="final", text="Ready to ship")
        view = self.project()
        prose = " ".join(p["text"] for p in view["summary"])
        for phrase in (
            "Check row counts",
            "inventory.py",
            "Ready to ship",
            "no recorded process exit",
        ):
            self.assertIn(phrase, prose)
        reported = next(p for p in view["summary"] if "Ready to ship" in p["text"])
        self.assertIn(view["runs"][0]["answer"], reported["refs"])

    def test_summary_identifies_recorded_results_without_reading_worker_prose_as_metadata(
        self,
    ):
        self.send("run_start", project="Inventory")
        self.send("message", role="user", text="Has this exited?")
        self.send("message", role="final", text="The process exited.")
        self.send("check", "ok", name="total")
        parts = self.project()["summary"]
        self.assertEqual(
            [p["kind"] for p in parts], ["request", "answer", "outcome", "checks"]
        )
        self.assertTrue(parts[0]["text"].endswith("?”"))
        self.assertTrue(parts[1]["text"].endswith(".”"))
        self.assertIn("no recorded process exit", parts[2]["text"])
        self.assertIn("1 check passed", parts[3]["text"])
        self.assertNotIn("1 recorded check, 0 failed", parts[3]["text"])

    def test_empty_and_damaged_runs_do_not_turn_into_success(self):
        dispatch({"op": "project_create", "name": "Inventory"})
        view = self.project()
        self.assertEqual(view["stats"]["sessions"], 0)
        self.assertEqual(view["summary"], [])
        self.assertEqual(view["study"]["topics"], [])
        self.send("run_start", project="Inventory")
        self.send("output", text="token=fake-value " + "x" * 20000)
        with open(self.home / "events" / store.filename("demo", "sample"), "ab") as f:
            f.write(b"broken\n")
        view = self.project()
        self.assertEqual(
            (view["stats"]["incomplete"], view["stats"]["unknown"]), (1, 1)
        )
        self.assertNotIn("fake-value", json.dumps(view))
        self.assertLess(len(view["evidence"][1]["summary"]), 600)

    def test_saved_symptom_needs_matching_evidence_and_retiring_it_removes_the_annotation(
        self,
    ):
        self.record()
        self.project()
        req = {"run_id": "one", "agent": "demo", "who": "person"}
        label = dispatch(
            {
                "op": "save_label",
                **req,
                "event_ids": [self.rows[3]["event_id"]],
                "symptom": "Need a smaller scan",
                "category": "planning",
                "reported": False,
            }
        )
        self.assertIn("Need a smaller scan", json.dumps(self.project()))
        journal.add(
            "labels",
            "other",
            {
                **label,
                "evidence": [{"event_id": "bogus"}],
                "symptom": "unsupported symptom",
            },
        )
        self.assertNotIn("unsupported symptom", json.dumps(self.project()))
        journal.add(
            "faults",
            "example",
            {**label, "symptom": "Retired symptom", "status": "retired"},
        )
        self.assertNotIn("Retired symptom", json.dumps(self.project()))

    def test_snapshot_rechecks_membership_and_preserves_history(self):
        self.record()
        first = self.project()

        def save(view, version):
            return self.project(
                op="project_snapshot",
                version=version,
                fingerprint=view["study"]["fingerprint"],
            )

        saved = save(first, 0)
        self.assertEqual(saved["version"], 1)
        self.assertEqual(saved["stats"], first["stats"])
        with self.assertRaises(ValueError):
            save(first, 0)
        with self.assertRaises(ValueError):
            save(first, 1)
        self.send("message", run="three", role="user", text="another project")
        self.assertEqual(
            first["study"]["fingerprint"], self.project()["study"]["fingerprint"]
        )
        self.send("run_start", run="new", project="Inventory")
        with self.assertRaises(ValueError):
            save(first, 1)
        second = save(self.project(), 1)
        self.assertEqual(second["version"], 2)
        self.assertEqual(len(self.project()["study"]["snapshots"]), 2)
        self.assertEqual(self.project("Elsewhere")["study"]["snapshots"], [])
        self.assertNotIn("The first row", json.dumps(journal.rows("project_studies")))

    def test_snapshot_fingerprint_covers_changes_even_if_counts_stay_equal(self):
        self.send("run_start", project="Inventory")
        self.send("message", role="user", text="table one")
        old = self.project()["study"]["fingerprint"]
        name = self.home / "events" / store.filename("demo", "sample")
        with open(name, "r+b") as f:
            raw = f.read().replace(b"table one", b"table two")
            f.seek(0)
            f.write(raw)
            os.fsync(f.fileno())
        self.assertNotEqual(old, self.project()["study"]["fingerprint"])
