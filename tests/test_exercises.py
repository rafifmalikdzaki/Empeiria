import json
from unittest.mock import patch

from diagnose import replay
from diagnose.examples import CASES
from faultbook import store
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
                    {"exit_code": 0, "process_exit": 0, "output": "ok"},
                    {"exit_code": 1, "process_exit": 0, "output": "unexpected result"},
                    {"exit_code": 0, "process_exit": 0, "output": "ok"},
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
            return_value={
                "exit_code": 1,
                "process_exit": 0,
                "output": "unexpected result",
            },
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

    def test_missing_passing_trial_invalidates_exercise_and_allows_recovery(self):
        one = self.case("price")
        path = self.home / "events" / store.filename("practice", one["run_id"])
        lines = path.read_text().splitlines(keepends=True)
        missing = one["trials"][-1]["event_id"]
        path.write_text("".join(s for s in lines if missing not in s))
        self.assertFalse(exercises.list_cases("me"))
        self.assertIn("price", exercises.missing())
        with self.assertRaises(ValueError):
            exercises.submit(one["fault_id"], "me", "x", "y", "z")
        self.assertFalse(journal.latest("answers"))

    def test_duplicate_trial_or_inconsistent_summary_excluded(self):
        one = self.case("price")
        two = self.case("window")
        journal.add(
            "replays", one["fault_id"], dict(one, before=replay.rate([False] * 3))
        )
        trials = list(two["trials"])
        trials[3] = dict(trials[0])
        journal.add("replays", two["fault_id"], dict(two, trials=trials))
        self.assertFalse(exercises.list_cases("me"))

    def test_unique_by_registered_case_and_skip_unrelated_damage(self):
        self.case("price")
        self.case("price")
        case = self.case("window")
        path = self.home / "events" / store.filename("practice", case["run_id"])
        path.write_text("")
        self.assertEqual(len(exercises.list_cases("me")), 1)
        self.assertIn("window", exercises.missing())
        self.assertNotIn("price", exercises.missing())

    def test_redact_local_answers(self):
        key = self.case("price")["fault_id"]
        exercises.submit(key, "me", "token=not-real", "event 2", "probe zero")
        self.assertNotIn("not-real", json.dumps(journal.latest("answers")))

    def complete(self, key, when):
        exercises.submit(key, "me", "proposed reason", "the output", "try the boundary")
        with patch(
            "diagnose.replay.execute",
            return_value={
                "exit_code": 1,
                "process_exit": 0,
                "output": "unexpected result",
            },
        ):
            exercises.probe(key, "me", 0)
        with patch("teach.exercises.time.time", return_value=when):
            return exercises.reflect(key, "me", "observed the difference")

    def test_due_attempt_starts_blind_even_if_related_case_already_done(self):
        first = self.case("price")["fault_id"]
        second = self.case("switch")["fault_id"]
        start = 100_000
        due = self.complete(first, start)["due_at"]
        self.complete(second, start + 60)
        with patch("teach.exercises.time.time", return_value=due):
            self.assertEqual(len(exercises.list_cases("other")), 2)
            reviews = [r for r in exercises.list_cases("me") if r.get("review_of")]
            self.assertEqual(len(reviews), 1)
            slot = reviews[0]["id"]
            self.assertEqual(reviews[0]["review_of"], first)
            self.assertEqual(reviews[0]["title"], CASES["switch"].title)
            self.assertNotIn(slot, (first, second))
            with self.assertRaises(ValueError):
                exercises.open_case(slot, "other")
            with patch("teach.exercises.time.time", return_value=due - 1):
                self.assertEqual(len(exercises.list_cases("me")), 2)
                with self.assertRaises(ValueError):
                    exercises.submit(slot, "me", "cause", "evidence", "test")
            fresh = exercises.open_case(slot, "me")
            self.assertEqual(fresh["fault_id"], second)
            self.assertEqual(fresh["step"], "diagnose")
            for name in ("answer", "solution", "test", "reflection"):
                self.assertNotIn(name, fresh)
            done = self.complete(slot, due)
            self.assertEqual(done["step"], "complete")
            self.assertIsNone(done["due_at"])
            self.assertIsNone(done["follow_up"])
            self.assertEqual(exercises.open_case(second, "me")["due_at"], due + 60)
            self.assertEqual(len(journal.latest("answers")), 3)
            self.assertEqual(
                sum(a["fault_id"] == second for a in journal.latest("answers")), 2
            )
        with patch("teach.exercises.time.time", return_value=due + 8 * 86400):
            self.assertEqual(len(exercises.list_cases("me")), 4)

    def test_due_case_can_be_prepared_later_and_requires_both_replays(self):
        first = self.case("price")
        completed = self.complete(first["fault_id"], 10)
        with patch("teach.exercises.time.time", return_value=completed["due_at"]):
            self.assertEqual(len(exercises.list_cases("me")), 1)
            self.case("switch")
            reviews = [r for r in exercises.list_cases("me") if r.get("review_of")]
            self.assertEqual(len(reviews), 1)
            journal.add("replays", first["fault_id"], dict(first, supported=False))
            with self.assertRaises(ValueError):
                exercises.open_case(reviews[0]["id"], "me")

    def test_alternative_diagnosis_only_shown_after_a_real_probe(self):
        for name, case in CASES.items():
            with self.subTest(name=name):
                key = self.case(name)["fault_id"]
                view = exercises.open_case(key, "me")
                prediction = exercises.submit(
                    key, "me", "a cause", "a symptom", "try a boundary"
                )
                with patch(
                    "diagnose.replay.execute",
                    return_value={
                        "exit_code": 1,
                        "process_exit": 0,
                        "output": "unexpected result",
                    },
                ):
                    outcome = exercises.probe(key, "me", 0)
                alternative = outcome["solution"]["alternative"]
                self.assertTrue(alternative["claim"].strip())
                self.assertTrue(alternative["reason"].strip())
                self.assertNotEqual(alternative["claim"], case.cause)
                for text in alternative.values():
                    self.assertNotIn(text, json.dumps(view))
                    self.assertNotIn(text, json.dumps(prediction))
