from unittest.mock import patch

from faultbook import runs, store, timeline
from tests.support import PrivateHome


class SharedRead(PrivateHome):
    def produce(self, agent, run_id, kind, capture, parent=None, when=20):
        row = store.event(agent, run_id, kind, "unknown", capture, data={}, when=when)
        if parent is not None:
            row["wrapper_run_id"] = parent
        store.append(row)
        return row

    def test_join_multiple_wrappers_visits_other_streams_once(self):
        expected = []
        for n in range(9):
            run = f"w{n}"
            self.produce("process", run, "run_start", "wrapper")
            self.produce("native", str(n), "output", "hook", run)
            self.produce("neutral", "linked", "message", "event", run)
            self.produce("neutral", "linked", "message", "event", "unrelated")
            self.produce("neutral", "other", "message", "event", ["bad shape"])
            self.produce("process", run, "run_end", "wrapper", when=40)
            expected.append((run, "process"))
        # Every record at t=20 must keep its original tie break.
        expected.reverse()
        direct = [runs.read(*pair) for pair in expected]
        with patch("faultbook.timeline._read", wraps=timeline._read) as read:
            joined = list(runs.read_many(iter(expected)))
        self.assertEqual(direct, joined)
        self.assertEqual([len(r.rows) for r in joined], [4] * len(expected))
        self.assertLessEqual(
            read.call_count, 2 * len(list((self.home / "events").iterdir()))
        )

    def test_preserve_mixed_request_duplicates_and_import_order(self):
        self.produce("process", "first", "run_start", "wrapper")
        self.produce("process", "second", "run_start", "wrapper")
        self.produce("native", "both", "output", "hook", "first")
        self.produce("native", "both", "output", "hook", "second")
        self.produce("native", "both", "output", "hook")
        self.produce("imported", "first", "message", "import", when=35)
        self.produce("imported", "first", "message", "import", when=1)
        refs = [
            ("first", "process"),
            ("both", None),
            ("first", "imported"),
            ("second", None),
            ("first", "process"),
        ]
        batch = list(runs.read_many(refs))
        self.assertEqual([len(r.rows) for r in batch], [2, 3, 2, 2, 2])
        self.assertEqual([r["time"] for r in batch[2].rows], [35, 1])
        self.assertEqual(batch, [runs.read(*pair) for pair in refs])
        with self.assertRaises(ValueError):
            list(runs.read_many([("first", None)]))

    def test_only_direct_corruption_marks_run_damaged(self):
        self.produce("process", "one", "run_start", "wrapper")
        self.produce("process", "two", "run_start", "wrapper")
        self.produce("native", "both", "message", "hook", "two")
        for agent, key in (("native", "both"), ("process", "one")):
            with (self.home / "events" / store.filename(agent, key)).open(
                "a"
            ) as stream:
                stream.write("malformed\n")
        first, second = list(runs.read_many([("one", None), ("two", None)]))
        self.assertTrue(first.damaged)
        self.assertFalse(second.damaged)
        self.assertEqual(len(second.rows), 2)
