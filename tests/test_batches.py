import json
from unittest.mock import patch

from faultbook import runs, workbench
from faultbook.workbench import dispatch
from ledger import journal
from tests.support import PrivateHome


class Batches(PrivateHome):
    def case(self, name, agent="demo"):
        return self.send(
            "tool_result",
            "error",
            run=name,
            agent=agent,
            output="check exit 2",
            name="test",
        )

    def call(self, op="batch", who="first", **options):
        return dispatch({"op": op, "who": who, **options})

    def mark(self, who, choice, session, **changes):
        fields = {"choice": choice, "proof": session["proof"], "faults": []}
        if choice == "fault":
            fields["faults"] = [
                {
                    "event_ids": [session["events"][0]["event_id"]],
                    "symptom": "observed failure",
                    "category": "tool use",
                    "reported": False,
                }
            ]
        return self.call("mark", who, **{**fields, **changes})

    def test_snapshot_order_peer_subset_and_no_draft_access(self):
        self.assertEqual(self.call()["total"], 0)
        self.assertFalse(self.home.exists())
        with self.assertRaises(ValueError):
            self.call("sample")
        for i in range(58):
            self.case(str(i))
        sampled = self.call("sample")
        self.assertEqual(sampled["total"], 50)
        self.assertFalse(sampled["peer"])
        left = self.call("next")
        self.assertNotIn("findings", json.dumps(left))
        self.assertNotIn("groups", left)
        self.mark("first", "fault", left)
        self.case("arrived-late")
        self.assertEqual(self.call()["done"], 1)
        self.assertEqual(self.call()["faults"], 1)
        self.assertEqual(self.call(who="peer")["total"], 10)
        self.assertEqual(self.call("next", "peer"), left)
        self.assertEqual(self.call("agreement", other="peer")["compared"], 0)
        self.assertNotIn("observed failure", json.dumps(self.call("next", "peer")))
        with self.assertRaises(ValueError):
            self.call("sample")
        self.mark("peer", "clean", left)
        diff = self.call("agreement", other="peer")
        self.assertEqual((diff["compared"], diff["agreement"]), (1, 0))
        self.assertEqual(diff["disagreements"][0]["run_id"], left["run_id"])
        self.assertNotIn("observed failure", json.dumps(diff))
        with self.assertRaises(ValueError):
            self.call("agreement", other="first")

    def test_clean_runs_count_and_uncertain_runs_are_excluded(self):
        for i in range(3):
            self.case(str(i))
        self.call("sample")
        for choice in ("fault", "clean", "uncertain"):
            item = self.call("next")
            for who in ("first", "peer"):
                self.mark(who, choice, item)
        self.assertTrue(self.call()["complete"])
        result = self.call("batch_score")
        self.assertEqual((result["scored"], result["uncertain"]), (2, 1))
        self.assertEqual(result["overall"]["raised"], 2)
        self.assertEqual(result["overall"]["precision"], 0.5)
        self.assertEqual(result["overall"]["recall"], 1)
        self.assertEqual(result["clean_alarm_rate"], 1)
        self.assertEqual(self.call("agreement", other="peer")["agreement"], 1)
        self.assertEqual(self.call("agreement", other="peer")["compared"], 2)
        self.assertEqual(self.call("next"), None)
        self.assertEqual(len(journal.latest("decisions")), 6)
        self.assertEqual(len(self.call("labels")), 0)
        promoted = self.call(
            "promote_batch", key=self.call("batch_labels")[0]["fault_id"]
        )
        self.assertEqual(promoted["human_label"], "first")

    def test_stale_duplicate_invalid_and_incomplete_decisions_fail_closed(self):
        for i in range(2):
            self.case(str(i))
        self.call("sample")
        item = self.call("next")
        for overrides in [
            {"proof": "tampered"},
            {"faults": []},
            {"faults": [{"symptom": "no refs"}]},
        ]:
            with self.assertRaises((KeyError, ValueError)):
                self.mark("first", "fault", item, **overrides)
        self.mark("first", "fault", item)
        with self.assertRaises(ValueError):
            self.mark("first", "fault", item)
        with self.assertRaises(ValueError):
            self.call("batch_score")
        second = self.call("next")
        self.send("message", run=second["run_id"], text="now changed")
        with self.assertRaises(ValueError):
            self.mark("first", "clean", second)
        self.mark("first", "clean", self.call("next"))
        self.send("message", run=item["run_id"], text="another change")
        with self.assertRaises(ValueError):
            self.call("batch_score")

    def test_hide_outside_review_and_only_sample_finished_study_tasks(self):
        with workbench.scope("pilot"):
            self.case("task-one", "task")
            self.send(
                "output",
                run="task-one",
                agent="task",
                role="review",
                text="outside answer",
            )
            self.case("worker", "other")
        with self.assertRaises(ValueError):
            self.call("sample", scope="pilot")
        with patch("faultbook.workbench._report", return_value={"complete": True}):
            self.assertEqual(self.call("sample", scope="pilot")["total"], 1)
        row = self.call("next", scope="pilot")
        self.assertEqual(len(row["events"]), 1)
        self.assertNotIn("outside answer", json.dumps(row))
        self.assertEqual(self.call()["total"], 0)
        self.assertEqual(self.call("batch", scope="pilot")["done"], 0)
        with self.assertRaises(ValueError):
            self.call("sample", scope="lab")

    def test_extend_without_resampling_or_dropping_the_peer_subset(self):
        self.case("first")
        self.call("sample")
        item = self.call("next")
        self.mark("first", "clean", item)
        with self.assertRaises(ValueError):
            self.call("sample")
        self.case("second")
        with self.assertRaises(ValueError):
            self.call("sample", "peer")
        self.assertEqual(self.call("sample")["total"], 2)
        self.assertEqual(self.call("next")["run_id"], "second")
        self.assertEqual(self.call("next", who="peer"), item)

    def test_reject_incomplete_clean_and_invalid_duplicate_findings(self):
        self.send("run_start", capture="wrapper")
        self.call("sample")
        row = self.call("next")
        with self.assertRaises(ValueError):
            self.mark("first", "clean", row)
        bad = {
            "event_ids": [row["events"][0]["event_id"]],
            "symptom": "x",
            "category": "unknown",
            "reported": None,
        }
        with self.assertRaises(ValueError):
            self.mark("first", "fault", row, faults=[bad, bad])
        self.mark("first", "uncertain", row)
        self.assertIsNone(self.call("batch_score")["overall"]["recall"])

    def test_shared_reader_lists_the_catalog_once(self):
        for i in range(3):
            self.case(str(i))
        with patch("faultbook.timeline._entries", wraps=runs.timeline._entries) as scan:
            values = list(runs.read_many([(str(i), "demo") for i in range(3)]))
        self.assertEqual([v.run_id for v in values], ["0", "1", "2"])
        self.assertEqual(scan.call_count, 1)
        with self.assertRaises(ValueError):
            list(runs.read_many([("missing", "demo")]))
