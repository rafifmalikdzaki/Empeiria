"""Report experiments use the approved checks, never an edited validator."""

import json
import unittest
from unittest.mock import patch

from improve import checks
from sandbox import catalog, reports


class ReportExperiments(unittest.TestCase):
    def setUp(self):
        self.case = catalog.CASES["misquote"]

    def test_the_example_has_a_real_disagreement_and_a_working_repair(self):
        with patch.object(checks, "run_check", wraps=checks.run_check) as evaluation:
            items = reports.evaluate(self.case, self.case.starter, 0)
        self.assertEqual([c.passed for c in items], [True, True, False, False])
        self.assertEqual(items[2].event, 2)
        self.assertIn("quote", items[2].detail)
        self.assertEqual(
            [args.args[0] for args in evaluation.call_args_list],
            [checks.BASELINE, checks.NEUTRAL, checks.STRICT],
        )
        self.assertTrue(
            all(c.passed for c in reports.evaluate(self.case, self.case.solution, 0))
        )

    def test_empty_issues_pass_the_contract_but_miss_the_exercise(self):
        case = catalog.CASES["omission"]
        items = reports.evaluate(case, case.starter, 0)
        self.assertEqual([c.passed for c in items], [True, True, True, False])
        self.assertIn("missing", items[-1].detail.lower())

    def test_coverage_requires_each_target_with_its_own_quote_and_category(self):
        case = catalog.CASES["stale"]
        good = json.loads(case.solution)
        self.assertGreaterEqual(len(good["issues"]), 2)
        for altered in (
            good["issues"][:1] * 2,
            [{**item, "category": "unknown"} for item in good["issues"]],
        ):
            items = reports.evaluate(case, json.dumps({**good, "issues": altered}), 0)
            self.assertTrue(items[2].passed)
            self.assertFalse(items[3].passed)

    def test_invalid_inputs_do_not_echo_untrusted_content_or_pass_checks(self):
        for bad in (
            "deliberately-private",
            "",
            '{"report":"a","issues":[],"issues":[]}',
            self.case.solution + self.case.solution,
            '{"report":"r","issues":[{"event":true,"quote":"x","category":"unknown"}]}',
            '{"report":"r","issues":[{}]}',
            '{"report":"r","issues":null}',
            "{" * 20,
        ):
            items = reports.evaluate(self.case, bad, 0)
            self.assertFalse(items[2].passed)
            self.assertFalse(items[3].passed)
            self.assertNotIn("deliberately-private", repr(items))

    def test_exit_and_coverage_are_separate_observations(self):
        for code in (1, None):
            items = reports.evaluate(self.case, self.case.solution, code)
            self.assertEqual(
                [i.passed for i in items[:3]], [None if code is None else False] * 3
            )
            self.assertTrue(items[-1].passed)
        intro = "Report follows\n" + self.case.solution
        self.assertTrue(all(c.passed for c in reports.evaluate(self.case, intro, 0)))

    def test_each_bundled_report_starts_with_a_problem_and_has_a_valid_solution(self):
        cases = [case for case in catalog.CASES.values() if case.language == "json"]
        self.assertGreaterEqual(len(cases), 3)
        for case in cases:
            self.assertFalse(
                all(c.passed for c in reports.evaluate(case, case.starter, 0))
            )
            self.assertTrue(
                all(c.passed for c in reports.evaluate(case, case.solution, 0))
            )
            for event, _category in case.targets:
                self.assertIn(event, range(1, len(case.events) + 1))
