import unittest
from pathlib import Path

from faultbook import store
from studies import observations


def scored(task, flag=False, planted=True, found=0, raised=0, repeat=0):
    return {
        "task": task,
        "worker": "A",
        "repeat": repeat,
        "flag": flag,
        "planted": planted,
        "exit": 0,
        "run": "worker " + task,
        "entry": "task " + task,
        "valid": False,
        "review_valid": True,
        "ordinary": [found, raised],
        "review": [0, 0],
        "flagged": [0, 0],
        "union": [found, raised],
    }


class Observations(unittest.TestCase):
    def test_rank_different_variants_by_missed_exposures(self):
        rows = [scored(str(i)) for i in range(17)]
        rows += [scored("severe", repeat=i) for i in range(3)] + [
            scored("clean", planted=False)
        ] * 4
        rows += [scored("flag only", flag=True)] * 7
        misses = observations.rank(rows, "ordinary", alarms=False)
        self.assertEqual(len(misses), 10)
        count, trials, example = misses[0]
        self.assertEqual((count, trials, example["task"]), (3, 3, "severe"))
        self.assertEqual(len({r["task"] for _, _, r in misses}), 10)
        self.assertEqual(observations.rank(rows, "union", alarms=False)[0][0], 7)
        self.assertEqual(observations.rank(rows, "ordinary", alarms=True), [])

    def test_false_alarm_on_a_correctly_matched_task_is_still_counted(self):
        rows = [
            scored("one", found=1, raised=3),
            scored("one", found=1, raised=1, repeat=1),
            scored("two", planted=False, raised=1),
        ]
        ranked = observations.rank(rows, "ordinary", alarms=True)
        self.assertEqual([(n, d) for n, d, _ in ranked], [(2, 2), (1, 1)])
        self.assertEqual(observations.rank(rows, "ordinary", alarms=False), [])

    def test_private_record_links_without_trace_text(self):
        row = scored("secret prompt [click](https://example.invalid)", raised=1)
        home = Path("/private/with (spaces)/capture")
        page = observations.render(
            home, [row], {row["task"]: {"event": 4, "category": "verification"}}
        )
        self.assertIn("verification", page)
        self.assertIn("#4", page)
        self.assertIn(store.filename("task", row["entry"]), page)
        self.assertIn("with%20%28spaces%29", page)
        self.assertIn("Invalid", page)
        self.assertNotIn("secret prompt", page)
        self.assertNotIn("://example", page)
        self.assertNotIn("worker secret", page)
        self.assertIn("No examples", page)
