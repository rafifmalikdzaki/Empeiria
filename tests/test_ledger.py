from concurrent.futures import ThreadPoolExecutor

from detect.rules import analyze
from faultbook import runs
from ledger import journal, library
from tests.support import PrivateHome


class Library(PrivateHome):
    def candidate(self, n="sample", error="target not found"):
        self.send("run_start", run=n, project="demo")
        self.send("tool_result", "error", run=n, name="test", output=error)
        self.send("run_end", "ok", run=n, exit_code=0)
        run = runs.read(n)
        result = analyze(run)["findings"][0]
        return run, result

    def test_validate_refs_append_version_and_rebuild_index(self):
        run, item = self.candidate()
        first = library.record(run, item)
        again = library.record(run, item)
        self.assertEqual(first, again)
        self.assertEqual(len(journal.rows("faults")), 1)
        self.assertEqual(library.search("target")[0]["fault_id"], first["fault_id"])
        second = library.revise(
            first["fault_id"],
            1,
            {"symptom": "reported missing target", "agent_reported": False},
        )
        self.assertEqual(second["version"], 2)
        self.assertEqual(len(journal.rows("faults")), 2)
        self.assertEqual(len(library.search("reported missing")), 1)
        self.assertEqual(library.search("'% OR 2--"), [])
        self.assertEqual(library.rebuild(), 1)
        self.assertEqual(len(library.search("target")), 1)
        with self.assertRaises(ValueError):
            library.revise(first["fault_id"], 1, {"symptom": "stale"})
        for change in (
            {"status": "fix verified"},
            {"cause": {"tested_by_replay": True}},
            {"run": {}},
            {"group_id": "x"},
        ):
            with self.assertRaises(ValueError):
                library.revise(first["fault_id"], 2, change)
        item["evidence"][0]["quote"] = "never happened"
        with self.assertRaises(ValueError):
            library.record(run, item)

    def test_weekly_groups_uncertain_denominators_and_links(self):
        for i in range(6):
            run, item = self.candidate(
                str(i), "failed fixture" if i < 3 else f"fault {i}"
            )
            item["agent_reported"] = None if i == 0 else i == 1
            library.record(run, item)
        report = library.weekly()
        self.assertEqual(len(report), 3)
        top = report[0]
        self.assertEqual(top["count"], 3)
        self.assertEqual(top["unreported_share"], 0.5)
        self.assertEqual(top["reported_known"], 2)
        self.assertEqual(top["projects"], ["demo"])
        self.assertEqual(len(top["links"]), 3)
        self.assertTrue(
            all(link["event_id"] and link["run_id"] for link in top["links"])
        )
        self.assertEqual(library.weekly(now=0), [])

    def test_rejected_unsafe_index_and_racing_changes(self):
        run, item = self.candidate()
        one = library.record(run, item)

        def update(n):
            try:
                return library.revise(one["fault_id"], 1, {"symptom": str(n)})
            except ValueError:
                return None

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(x is not None for x in pool.map(update, range(8))), 1)
        outside = self.root / "outside"
        outside.write_text("keep")
        path = self.home / "review" / "search.sqlite"
        path.unlink(missing_ok=True)
        path.symlink_to(outside)
        library.rebuild()
        self.assertEqual(outside.read_text(), "keep")
        self.assertFalse(path.is_symlink())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertTrue(path.read_bytes().startswith(b"SQLite format 3\0"))

    def test_merge_is_opt_in_and_preserves_original_signatures(self):
        for i in ["a", "b"]:
            run, item = self.candidate(i, "permission denied in project " + i)
            library.record(run, item)
        self.assertEqual(len(library.weekly()), 2)
        pair = library.suggestions()[0]
        library.approve_merge(*pair["groups"], "reader")
        self.assertEqual(len(library.weekly()), 1)
        self.assertEqual(len({r["group_id"] for r in journal.latest("faults")}), 2)

    def test_deduplicate_repeated_recording_and_retire(self):
        run, item = self.candidate()
        one = library.record(run, item)
        retired = library.revise(one["fault_id"], 1, {"status": "retired"})
        self.assertEqual(retired["status"], "retired")
        self.assertEqual(library.record(run, item)["status"], "retired")
        self.assertEqual(library.weekly(), [])
        self.assertEqual(library.search("target"), [])
