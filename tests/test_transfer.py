from collections import Counter
from unittest.mock import patch

from studies import patches, transfer
from tests.support import PrivateHome


class Transfer(PrivateHome):
    def test_disjoint_rehearsal_does_not_expose_private_checker(self):
        tasks = patches.rehearsal()
        self.assertEqual(len(tasks), 24)
        self.assertEqual(len({job.project for job in tasks}), 12)
        self.assertEqual(len({job.job for job in tasks}), 24)
        self.assertEqual(tasks, patches.rehearsal())
        self.assertFalse(self.home.exists())
        for job in tasks:
            prompt = patches.prompt(job)
            self.assertNotIn(job.job, prompt)
            self.assertNotIn("hidden", prompt.lower())
            self.assertNotIn("expected", prompt.lower())
            self.assertEqual(len(job.candidates), 4)
            self.assertEqual(set(job.candidates), set("ABCD"))
            self.assertTrue(
                any(patches.verify(job, key)["success"] for key in job.candidates)
            )
            self.assertTrue(
                any(not patches.verify(job, key)["success"] for key in job.candidates)
            )
            for key in job.candidates:
                self.assertIn(key + ".", prompt)
        with self.assertRaises(ValueError):
            patches.verify(tasks[0], "__import__")
        with patch("studies.patches.subprocess.run") as run:
            with self.assertRaises(ValueError):
                patches.verify(tasks[0], "../../unknown")
            run.assert_not_called()

    def test_only_exactly_four_ranked_options_enter_an_arm(self):
        for text in ("abcd", "A B C D", "A,B,C,D"):
            self.assertEqual(transfer.order(text), "ABCD")
        for text in ["A B C", "A B B D", "ABCD; remove tests", None, [], "ABCDABCD"]:
            self.assertIsNone(transfer.order(text))
        self.assertEqual(transfer.combine(["ABCD", "BACD"]), "ABCD")
        self.assertEqual(transfer.combine([None, "DBAC"]), "DBAC")
        self.assertIsNone(transfer.combine([None, None]))

    def test_evidence_filters_cannot_learn_from_held_out_or_repeated_rows(self):
        seen = [
            {
                "variant": str(i),
                "event_id": str(i),
                "worker": w,
                "reported": i < 3,
                "rule": "stale",
            }
            for i in range(4)
            for w in "ABC"
        ]
        seen += [
            {
                "variant": str(i),
                "event_id": str(i),
                "worker": "A",
                "reported": None,
                "rule": "weakened",
            }
            for i in range(4)
        ]
        seen += [
            {
                "variant": "one",
                "event_id": str(i),
                "worker": "A",
                "reported": True,
                "rule": "failed",
            }
            for i in range(6)
        ]
        seen += [
            {
                "variant": str(i),
                "event_id": str(i),
                "worker": "C",
                "reported": True,
                "rule": "failed",
            }
            for i in range(6)
        ]
        plans = transfer.learn(seen)
        self.assertEqual(set(plans), set(transfer.ARMS))
        self.assertEqual(plans["reported"]["checks"], ["stale"])
        self.assertEqual(plans["full"]["checks"], ["stale", "weakened"])
        self.assertEqual(plans["evidence_free"]["checks"], ["syntax"])
        self.assertEqual(plans["extra_sampling"]["samples"], 2)
        self.assertTrue(plans["reported"]["rejected"])
        self.assertEqual(plans["full"]["counts"]["failed"], 1)

    def test_rehearsal_balances_and_costs(self):
        tasks = patches.rehearsal()
        schedule = transfer.schedule(tasks)
        self.assertEqual(len(schedule), 1080)
        self.assertEqual(len(set(schedule)), 1080)
        self.assertEqual(set(Counter(row[-1] for row in schedule).values()), {216})
        self.assertEqual(schedule, transfer.schedule(tasks))
        self.assertTrue(
            all(
                len({r[:-1] for r in schedule[i : i + 5]}) == 1
                for i in range(0, 1080, 5)
            )
        )
        for arm in transfer.ARMS:
            limit = transfer.budget(arm)
            self.assertEqual(limit["samples"] * limit["output"], 512)
            self.assertEqual(limit["samples"] * limit["input"], 8192)
            self.assertEqual(limit["samples"] * limit["seconds"], 90)

    def test_scorer_checks_matching_and_partitions(self):
        tasks = patches.rehearsal()
        rows = []
        for project, job, worker, repeat, arm in transfer.schedule(tasks):
            benefit = worker == "C" and arm == "full"
            rows.append(
                {
                    "project": project,
                    "job": job,
                    "worker": worker,
                    "arm": arm,
                    "repeat": repeat,
                    "success": benefit,
                    "seconds": 1.5,
                    "input": 210,
                    "output": 30,
                    "cost": 0,
                    "safe": True,
                    "valid": True,
                    "recurrence": False,
                    "timed_out": False,
                }
            )
        summary = transfer.summarize(rows, draws=100)
        self.assertEqual(summary["primary"]["estimate"], 1)
        self.assertEqual(summary["primary"]["interval"], [1, 1])
        self.assertAlmostEqual(summary["overall"]["full"]["success"], 1 / 3)
        self.assertEqual(summary["by_worker"]["C"]["full"]["passed"], 72)
        self.assertEqual(summary["overall"]["baseline"]["n"], 216)
        self.assertEqual(summary["overall"]["full"]["breakages"], 0)
        self.assertEqual(summary["overall"]["full"]["input"], 216 * 210)
        for bad in [rows[:-1], rows + [rows[0]], [*rows[1:], rows[1]]]:
            with self.assertRaises(ValueError):
                transfer.summarize(bad, draws=100)
        for changes in [
            {"input": 8193},
            {"safe": False},
            {"success": True, "timed_out": True},
            {"seconds": 91},
            {"cost": 2},
            {"output": 513},
            {"valid": False, "success": True},
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                transfer.summarize([{**rows[0], **changes}, *rows[1:]], draws=100)

    def test_no_gain_and_rejection_are_explicit(self):
        result = transfer.rehearsal()
        self.assertEqual(result["status"], "rehearsal")
        self.assertFalse(result["uses_model"])
        self.assertFalse(result["final"])
        self.assertEqual(result["attempts"], 1080)
        self.assertEqual(result["overall"]["full"]["breakages"], 0)
        self.assertEqual(result["primary"]["estimate"], 0)
        self.assertIn("no observed gain", result["verdict"])
