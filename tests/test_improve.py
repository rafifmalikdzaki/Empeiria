import subprocess

from improve import checks, gate
from tests.support import PrivateHome


class Improve(PrivateHome):
    def test_prerequisites_and_rollback(self):
        for group in ([], [{"fault_id": "F-a"}], [{"fault_id": "F-a"}] * 4):
            with self.assertRaises(ValueError):
                gate.propose(group, "reader", "abc")
        evidence = [
            {
                "fault_id": f"F-{i}",
                "group_id": "G-one",
                "evidence": [{"event_id": str(i)}],
                "status": "hypothesis",
            }
            for i in range(3)
        ]
        proposal = gate.propose(evidence, "reader", "abc")
        self.assertEqual(proposal["component"], "checks")
        self.assertTrue(proposal["predicted_breaks"])
        self.assertTrue(proposal["predicted_fixes"])
        self.assertEqual(proposal["group"], "G-one")
        self.assertIsNone(proposal["result"])

    def test_reject_unbalanced_broken_and_over_budget(self):
        limits = gate.Limits()
        base = {
            "target": 4,
            "passed": 10,
            "n": 16,
            "safe": True,
            "cost": 1.0,
            "seconds": 8,
            "repeats": 3,
        }
        edited = {**base, "target": 2, "passed": 12}
        result = gate.decision({"a": (base, edited), "b": (base, edited)}, limits)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["scope"], "shared")
        self.assertEqual(gate.decision({"a": (base, edited)}, limits)["scope"], ["a"])
        for change in (
            {"target": 4},
            {"passed": 0},
            {"safe": False},
            {"cost": 10000},
            {"seconds": 10000},
            {"n": 14},
            {"repeats": 2},
        ):
            self.assertFalse(
                gate.decision({"x": (base, {**edited, **change})}, limits)["accepted"]
            )
        both = gate.decision(
            {"x": (base, {**edited, "passed": 8}), "y": (base, edited)}, limits
        )
        self.assertFalse(both["accepted"])
        self.assertNotEqual(both["scope"], "shared")

    def test_proposals_only_touch_checks(self):
        worktree = self.root / "work"
        parent = checks.start(worktree)
        proposal = checks.apply(worktree, parent, "E-aaaa")
        self.assertNotEqual(parent, proposal)

        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(worktree), *args], text=True
            ).strip()

        self.assertEqual(
            git("diff", "--name-only", parent, proposal), "checks/report.py"
        )
        self.assertEqual(git("rev-parse", "main"), parent)
        checks.rollback(worktree, parent, "E-aaaa")
        self.assertEqual(git("rev-parse", "HEAD"), parent)
        self.assertEqual(git("rev-parse", "trial/E-aaaa"), proposal)
        with self.assertRaises(ValueError):
            checks.apply(worktree, parent, "../other")
        with self.assertRaises(ValueError):
            checks.start(worktree)

    def test_candidate_rejects_duplicate_properties_and_nonfinite_values(self):
        answers = [
            '{"report":"","report":"ok","issues":[]}',
            '{"report":"ok","issues":[],"cost":NaN}',
            '{"report":"ok","issues":[],"cost":1e10000}',
            '{"report":"ok","issues":[{"event":1,"event":1,"quote":"x","category":"unknown"}]}',
            'text\n{"report":"ok","issues":[]}',
        ]
        self.assertEqual(
            checks.run_check(checks.STRICT, [(0, a, ["x"]) for a in answers]),
            [False, False, False, False, True],
        )

    def test_execute_separately_frozen_conditions_and_controls(self):
        observations = checks.exercise()
        self.assertEqual(
            set(observations), {"baseline", "evidence_free", "extra_sampling", "full"}
        )
        self.assertTrue(observations["full"]["safe"])
        self.assertLess(
            observations["full"]["target"], observations["baseline"]["target"]
        )
        self.assertTrue(observations["full"]["breakages"] is not None)
        for row in observations.values():
            self.assertEqual(row["repeats"], 3)
            self.assertGreaterEqual(row["n"], 12)
