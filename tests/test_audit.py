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
        sample = planted.task_run(self.tasks["id"], self.entry)
        self.command = [
            "timeout",
            "--kill-after=2s",
            "85s",
            "bwrap",
            "--new-session",
            "--unshare-pid",
            "--clearenv",
            "--",
            "/worker/demo",
            planted.question(sample, False),
        ]
        with patch.dict("os.environ", {"HARNESS_VERSION": "capture-1"}):
            store.write(
                "demo", "first", "run_start", capture="wrapper", command=self.command
            )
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

    def test_launch_must_match_the_scheduled_question_and_interface(self):
        path = self.home / "events" / store.filename("demo", "first")
        rows = [json.loads(line) for line in path.read_bytes().splitlines()]
        start = rows[0]
        self.assertEqual(self.check(), self.result)
        other_interface = planted.question(
            planted.task_run(self.tasks["id"], self.entry), True
        )
        for command in [
            self.command[:-1] + ["unrelated work"],
            self.command[:-1] + [other_interface],
            self.command[:-2] + ["/worker/other", self.command[-1]],
            [v for v in self.command if v != "--clearenv"],
            [v for v in self.command if v != "--unshare-pid"],
            ["timeout", "--kill-after=2s", "999s", *self.command[3:]],
            [],
            None,
        ]:
            with self.subTest(command=command):
                start["data"]["command"] = command
                path.write_text("".join(json.dumps(row) + "\n" for row in rows))
                with self.assertRaisesRegex(ValueError, "launch"):
                    self.check()
        start["data"]["command"] = self.command
        start["harness_version"] = "other"
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        with self.assertRaisesRegex(ValueError, "launch"):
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

    def test_contributions_use_one_instrumented_attempt_for_both_sources(self):
        rows = [self.result]
        for i, (tool, review) in enumerate([(0, 0), (0, 1), (1, 0), (1, 1)]):
            rows.append(
                {
                    **self.result,
                    "flag": True,
                    "repeat": i,
                    "flagged": [tool, tool],
                    "review": [review, review],
                    "union": [max(tool, review)] * 2,
                }
            )
        for i, (tool, review) in enumerate([(0, 1), (0, 1), (1, 0), (1, 1)]):
            rows.append(
                {
                    **self.result,
                    "task": "clean",
                    "planted": False,
                    "flag": True,
                    "repeat": i,
                    "flagged": [0, tool],
                    "review": [0, review],
                    "union": [0, max(tool, review)],
                }
            )
        data = audit.diagnostics(rows, {**self.key, "clean": None})
        self.assertEqual(
            data["instrumented_sources"],
            {
                "planted_matches": {
                    "review_only": 1,
                    "tool_only": 1,
                    "both": 1,
                    "neither": 1,
                },
                "clean_alarms": {
                    "review_only": 2,
                    "tool_only": 1,
                    "both": 1,
                    "neither": 0,
                },
            },
        )
        self.assertEqual(data["instrumented_review"]["found"], 2)
        self.assertEqual(data["instrumented_review"]["clean_alarms"], 3)
        self.assertEqual(data["instrumented_review"]["raised"], 5)

    def test_breakdown_separates_plants_in_the_same_category(self):
        a = {"event": 3, "category": "verification"}
        b = {"event": 5, "category": "verification"}
        keys = {"one": a, "two": b, "three": a, "clean": None}
        rows = [
            {
                **self.result,
                "task": task,
                "planted": bool(key),
                "ordinary": [int(key == a)] * 2,
            }
            for task, key in keys.items()
        ]
        data = audit.diagnostics(rows, keys)
        targets = data["by_target"]
        self.assertEqual(len(targets), 2)
        self.assertEqual(
            [
                (
                    t["event"],
                    t["rates"]["ordinary"]["planted"],
                    t["rates"]["ordinary"]["found"],
                )
                for t in targets
            ],
            [(3, 2, 2), (5, 1, 0)],
        )
        self.assertEqual(data["by_category"]["verification"]["ordinary"]["found"], 2)
        self.assertNotIn("first", json.dumps(targets))

    def test_audit_rejects_implausible_counter_types_and_time(self):
        for change in [
            {"usage": {**self.result["usage"], "input": True}},
            {"outside_usage": {**self.result["outside_usage"], "output": 0.5}},
            {"usage": {**self.result["usage"], "denied": -1}},
            {"seconds": -1},
            {"seconds": 95},
            {"seconds": True},
            {"exit": False},
            {"repeat": False},
            {"flag": 0},
            {"ordinary": [True, 1]},
        ]:
            with self.subTest(change=change):
                (self.home / "attempt-0001.json").write_text(
                    json.dumps({**self.result, **change})
                )
                with self.assertRaises(ValueError):
                    self.check()

    def test_paired_count_keeps_the_original_worker_task_and_repeat(self):
        rows = []
        for index, (left, right) in enumerate(((1, 1), (1, 0), (0, 1), (0, 0))):
            for flag in (True, False):
                rows.append(
                    {
                        **self.result,
                        "task": "a" if index < 2 else "b",
                        "repeat": index % 2,
                        "flag": flag,
                        "ordinary": [left, left] if not flag else [0, 0],
                        "union": [right, right] if flag else [0, 0],
                    }
                )
        self.assertEqual(
            audit.matched(rows),
            {"both": 1, "ordinary_only": 1, "union_only": 1, "neither": 1},
        )
        for incomplete in [rows[1:], rows + rows[:1]]:
            with self.assertRaises(ValueError):
                audit.matched(incomplete)

    def test_stratified_bootstrap_resamples_whole_tasks_and_skips_undefined_ratios(
        self,
    ):
        rows = []
        for task, planted_fault, score in (
            ("a", True, [1, 1]),
            ("b", True, [0, 0]),
            ("c", False, [0, 1]),
        ):
            for worker in "ABC":
                for flag in (True, False):
                    rows.append(
                        {
                            **self.result,
                            "task": task,
                            "planted": planted_fault,
                            "worker": worker,
                            "flag": flag,
                            "ordinary": score,
                            "review": score,
                            "union": score,
                            "flagged": [0, 0],
                        }
                    )
        summary = audit.intervals(rows, draws=300)
        self.assertEqual(summary, audit.intervals(list(reversed(rows)), draws=300))
        self.assertEqual(summary["ordinary"], summary["union"])
        self.assertEqual(summary["review"]["recall"]["interval"], [0, 1])
        self.assertEqual(summary["ordinary"]["clean_alarm_rate"]["interval"], [1, 1])
        self.assertEqual(summary["ordinary"]["precision"]["interval"][0], 0)
        self.assertAlmostEqual(summary["ordinary"]["precision"]["interval"][1], 2 / 3)
        self.assertEqual(
            summary["flagged"]["precision"], {"interval": None, "defined_draws": 0}
        )
        self.assertEqual(summary["ordinary"]["precision"]["defined_draws"], 300)
        for r in rows:
            if r["planted"]:
                r["flagged"] = r["ordinary"]
        few = audit.intervals(rows, draws=300)["flagged"]["precision"]
        self.assertEqual(few["interval"], [1, 1])
        self.assertTrue(0 < few["defined_draws"] < 300)
