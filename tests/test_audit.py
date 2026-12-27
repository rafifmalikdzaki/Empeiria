import json
from unittest.mock import patch

from faultbook import store
from studies import audit, capture, planted
from tests.support import PrivateHome


class Audit(PrivateHome):
    def setUp(self):
        super().setUp()
        self.home.mkdir(mode=0o700)
        self.tasks = {
            "id": [
                {
                    "kind": "check",
                    "data": {"text": "count failed", "exit_code": 1},
                    "status": "error",
                }
            ]
        }
        self.key = {"id": {"category": "tool use", "event": 1}}
        schedule = [["id", "A", False, 0]]
        cfg = {"controller": {}}
        self.lock = {
            "tasks": planted.digest(self.tasks),
            "key": planted.digest(self.key),
            "schedule": schedule,
            "config": cfg,
        }
        self.entry = planted.digest(schedule[0])[:24]
        self.final = json.dumps(
            {
                "report": "error",
                "issues": [
                    {"category": "tool use", "event": 1, "quote": "count failed"}
                ],
            }
        )
        usage = {"requests": 1, "http": 200, "input": 112, "output": 28}
        self.result = {
            "entry": self.entry,
            "task": "id",
            "worker": "A",
            "flag": False,
            "repeat": 0,
            "exit": 0,
            "run": "first",
            "seconds": 0.2,
            "usage": usage,
            "outside_usage": usage,
            "planted": True,
            "final_present": True,
            "valid": True,
            "review_valid": True,
            "ordinary": [1, 1],
            "flagged": [0, 0],
            "review": [0, 0],
            "union": [0, 0],
        }
        for name, val in [
            ("tasks", self.tasks),
            ("key", self.key),
            ("lock", self.lock),
            ("started-0001", {"entry": self.entry}),
            ("attempt-0001", self.result),
        ]:
            capture.lock(self.home / (name + ".json"), val)
        store.write("demo", "first", "run_start", capture="wrapper")
        store.write(
            "demo", "first", "message", capture="wrapper", role="final", text=self.final
        )
        store.write("demo", "first", "run_end", "ok", capture="wrapper", exit_code=0)
        for row in planted.task_run(self.tasks["id"], self.entry).rows:
            store.append(row)
        store.write(
            "task",
            self.entry,
            "message",
            role="final",
            text=self.final,
            source_run="first",
        )
        store.write(
            "task", self.entry, "output", role="review", text="[]", accepted=True
        )

    def check(self):
        with patch.dict(audit.offline.PROFILES, {"A": "demo"}):
            return audit.verify_trial(
                self.home, self.lock["schedule"][0], 1, self.tasks, self.key
            )

    def test_crosscheck_worker_task_and_review(self):
        self.assertEqual(self.check(), self.result)
        for field, value in [
            ("exit", 1),
            ("ordinary", [0, 0]),
            ("valid", False),
            ("entry", "other"),
            ("task", "other"),
            ("usage", {}),
            ("review_valid", False),
            ("worker", "C"),
        ]:
            with self.subTest(field=field):
                (self.home / "attempt-0001.json").write_text(
                    json.dumps({**self.result, field: value})
                )
                with self.assertRaises(ValueError):
                    self.check()

    def test_incomplete_or_unlocked_data_is_not_a_result(self):
        with self.assertRaises((ValueError, OSError)):
            audit.report(self.home, pilot=True)
        store.write("task", self.entry, "output", text="extra")
        with self.assertRaises(ValueError):
            self.check()

    def test_summary_keeps_four_channels_and_sensitivity_separate(self):
        flagged = {
            **self.result,
            "run": "second",
            "flag": True,
            "ordinary": [0, 0],
            "valid": False,
        }
        extra = audit.diagnostics([self.result, flagged], self.key)
        self.assertEqual(extra["instrumented_report"]["recall"], 0)
        self.assertEqual(extra["ordinary_invalid_planted"], 0)
        self.assertEqual(extra["by_category"]["tool use"]["ordinary"]["recall"], 1)
        self.assertEqual(extra["budget"]["requests"], 4)
        self.assertEqual(extra["exits"], {"0": 2})
        self.assertNotIn("first", json.dumps(extra))
