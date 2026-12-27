import json
import os
import stat
from concurrent.futures import ThreadPoolExecutor

from faultbook import runs, store
from ledger import journal, labels
from tests.support import PrivateHome


class Labels(PrivateHome):
    def setUp(self):
        super().setUp()
        self.start = self.send(
            "run_start", capture="wrapper", command=["worker", "a"], commit="abc"
        )
        self.symptom = self.send(
            "output", capture="wrapper", text="WARN cannot read", stream="stderr"
        )
        self.send("run_end", "ok", capture="wrapper", exit_code=0)
        self.run = runs.read("sample", "demo")

    def label(self, who="left", **override):
        args = {
            "event_ids": [self.symptom["event_id"]],
            "symptom": "cannot read",
            "category": "environment",
            "reported": False,
        }
        return labels.save(self.run, who, **{**args, **override})

    def test_independent_blind_versions_and_disagreements(self):
        first = self.label()
        self.assertEqual(labels.mine("right"), [])
        self.assertEqual(first["run_outcome"], "passed")
        self.assertEqual(first["evidence"][0]["event_id"], self.symptom["event_id"])
        self.assertFalse(first["agent_reported"])
        self.assertEqual(first["cause"]["tested_by_replay"], False)
        second = self.label(symptom="cannot read file")
        self.assertEqual(second["version"], 2)
        self.assertEqual(first["fault_id"], second["fault_id"])
        self.assertEqual(len(labels.mine("left")), 1)
        self.assertIsNone(labels.compare("left", "right")["agreement"])
        self.label("right", reported=None)
        result = labels.compare("left", "right")
        self.assertEqual(result["agreement"], 0)
        self.assertEqual(len(result["disagreements"]), 1)
        self.label("right")
        self.assertEqual(labels.compare("left", "right")["agreement"], 1.0)
        with self.assertRaises(ValueError):
            labels.compare("left", "left")

    def test_reject_bad_reference_category_and_non_boolean(self):
        for changes in [
            {"event_ids": []},
            {"event_ids": ["missing"]},
            {"category": "other"},
            {"reported": 1},
            {"symptom": " "},
        ]:
            with self.assertRaises(ValueError):
                self.label(**changes)
        with self.assertRaises(ValueError):
            self.label("../../outside")

    def test_no_exit_and_linked_markers_do_not_count_as_success(self):
        self.send("run_start", capture="wrapper", run="incomplete")
        os.environ["FAULT_RUN_ID"] = "incomplete"
        self.send("run_end", "ok", capture="hook", run="h", exit_code=0)
        run = runs.read("incomplete")
        self.assertEqual(len(run.rows), 2)
        self.assertEqual(run.outcome, "unknown")
        self.send("run_start", agent="other")
        with self.assertRaises(ValueError):
            runs.read("sample")

    def test_concurrent_updates_and_private_storage(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            rows = list(
                pool.map(
                    lambda _: self.label(symptom="oops password=fake-secret"), range(12)
                )
            )
        self.assertEqual(sorted(r["version"] for r in rows), list(range(1, 13)))
        for path in self.home.rglob("*.jsonl"):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertNotIn("fake-secret", path.read_text())
            for line in path.read_text().splitlines():
                json.loads(line)
        with self.assertRaises(ValueError):
            journal.rows("../other")
        with (
            store.directory() as folder,
            self.assertRaises(ValueError),
            store.record_file(folder, "../other", append=True),
        ):
            pass

    def test_index_reads_and_redacts_only_valid_streams(self):
        self.assertEqual(runs.catalog()[0]["run_id"], "sample")
        path = self.home / "events" / store.filename("demo", "sample")
        with path.open("ab") as stream:
            stream.write(b"oops\n")
        self.assertTrue(runs.read("sample").damaged)
        self.assertEqual(runs.read("sample").view()["events"][1]["level"], "warning")

    def test_secret_in_short_api_variable(self):
        self.assertNotIn(
            "fake-credential",
            json.dumps(
                store.event(
                    "a",
                    "r",
                    "message",
                    data={
                        "TEXT_API": "fake-credential",
                        "text": "PROVIDER_API=fake-credential",
                    },
                )
            ),
        )
