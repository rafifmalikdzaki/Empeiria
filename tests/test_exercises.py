import json
from unittest.mock import patch

from diagnose import replay
from diagnose.examples import CASES
from ledger import journal
from teach import exercises
from tests.support import PrivateHome


class Exercises(PrivateHome):
    def case(self, key):
        with (
            patch("diagnose.replay.resolve_image", return_value="sha256:" + "a" * 64),
            patch(
                "diagnose.replay.execute",
                side_effect=[
                    {"exit_code": 0, "output": "ok"},
                    {"exit_code": 1, "output": "unexpected result"},
                    {"exit_code": 0, "output": "ok"},
                ]
                * 3,
            ),
        ):
            return replay.practice(key, 3)

    def test_hide_until_submission_and_probe_then_schedule(self):
        one = self.case("price")
        two = self.case(CASES["price"].related)
        key = one["fault_id"]
        initial = exercises.open_case(key, "me")
        self.assertEqual(initial["step"], "diagnose")
        self.assertNotIn(CASES["price"].cause, json.dumps(initial))
        self.assertNotIn("solution", initial)
        self.assertNotIn("fixed", json.dumps(exercises.list_cases("me")))
        with self.assertRaises(ValueError):
            exercises.probe(key, "me", 0)
        for i in range(3):
            values = ["false branch", "used default", "try zero"]
            values[i] = ""
            with self.assertRaises(ValueError):
                exercises.submit(key, "me", *values)
        state = exercises.submit(key, "me", "false branch", "used default", "try zero")
        self.assertEqual(state["step"], "test")
        self.assertNotIn("solution", state)
        with self.assertRaises(ValueError):
            exercises.probe(key, "me", "__import__")
        with patch(
            "diagnose.replay.execute",
            return_value={"exit_code": 1, "output": "unexpected result"},
        ):
            after = exercises.probe(key, "me", 0)
        self.assertEqual(after["step"], "reflect")
        self.assertEqual(after["solution"]["cause"], CASES["price"].cause)
        self.assertNotIn("solution", exercises.open_case(key, "other"))
        with patch("teach.exercises.time.time", return_value=100000):
            done = exercises.reflect(key, "me", "expected a branch, found a truth test")
        self.assertEqual(done["step"], "complete")
        self.assertEqual(done["due_at"], 100000 + 7 * 86400)
        self.assertEqual(done["follow_up"], two["fault_id"])
        with self.assertRaises(ValueError):
            exercises.submit(key, "me", "bad", "bad", "bad")

    def test_no_unverified_or_tampered_cases(self):
        with self.assertRaises(ValueError):
            exercises.open_case("invented", "me")
        one = self.case("window")
        journal.add("replays", one["fault_id"], dict(one, supported=False))
        self.assertFalse(exercises.list_cases("me"))
        with self.assertRaises(ValueError):
            exercises.open_case(one["fault_id"], "me")

    def test_redact_local_answers(self):
        key = self.case("price")["fault_id"]
        exercises.submit(key, "me", "token=not-real", "event 2", "probe zero")
        self.assertNotIn("not-real", json.dumps(journal.latest("answers")))
