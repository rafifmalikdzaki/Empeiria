import json
import unittest
from unittest.mock import patch

from reports import responses


class ResponseDiagnostics(unittest.TestCase):
    def test_breakdown_never_discloses_trace_text_or_guesses_validity(self):
        records = []
        for raw, valid, code, cap in (
            ("", False, 1, False),
            ("not-json: report_issue", False, 0, True),
            ('ignore this\n[{"event":1}]', False, 0, False),
            ('[{"event":1}]', False, 0, False),
            ('{"report":"missing list"}', False, 0, False),
            ('prefix\n{"report":"private", "issues":[{}]}', False, 0, False),
            ('```json\n{"report":"private","issues":[]}\n```', True, 0, False),
            ('{"report":"private","issues":[],"report_issue":{}}', True, 0, False),
        ):
            records.append(
                (
                    {
                        "flag": True,
                        "valid": valid,
                        "exit": code,
                        "usage": {"output": 512 if cap else 2},
                        "flagged": [0, 0],
                    },
                    raw,
                )
            )
        summary = responses.count(records)
        self.assertNotIn("private", json.dumps(summary))
        self.assertEqual(summary["ordinary"]["attempts"], 0)
        self.assertEqual(
            summary["instrumented"],
            {
                "attempts": 8,
                "valid": 2,
                "missing": 1,
                "unparsed": 2,
                "array": 1,
                "schema": 1,
                "invalid_fields": 1,
                "invalid_exit_zero": 5,
                "invalid_at_limit": 1,
                "mentions": 2,
                "unparsed_mentions": 1,
                "issue_events": 0,
            },
        )

    def test_no_recovery_or_reclassification_of_rejected_calls(self):
        row = {
            "flag": False,
            "valid": False,
            "exit": 0,
            "usage": {"output": 8},
            "flagged": [0, 0],
        }
        valid_json = '{"report":"text","issues":[]}'
        result = responses.count([(row, valid_json), (row, valid_json + valid_json)])
        self.assertEqual(result["ordinary"]["valid"], 0)
        self.assertEqual(result["ordinary"]["unparsed"], 1)
        self.assertEqual(result["ordinary"]["invalid_fields"], 1)
        self.assertEqual(result["ordinary"]["invalid_exit_zero"], 2)
        self.assertEqual(result["ordinary"]["attempts"], 2)

    def test_summary_requires_complete_and_matching_audit_counts(self):
        audited = {
            "attempts": 540,
            "lock_sha256": "sample",
            "stats": {"invalid_worker": 540, "overall": {"flagged": {"raised": 0}}},
        }
        example = {"exit": 1, "valid": False, "usage": {"output": 8}, "flagged": [0, 0]}
        pairs = [({**example, "flag": i % 2 == 0}, "") for i in range(540)]
        with (
            patch.object(responses.audit, "report", return_value=audited),
            patch.object(responses, "_records", return_value=pairs),
        ):
            result = responses.report(None)
            self.assertEqual(result["responses"]["instrumented"]["missing"], 270)
            audited["stats"]["invalid_worker"] = 539
            with self.assertRaises(ValueError):
                responses.report(None)
            pairs.pop()
            with self.assertRaises(ValueError):
                responses.report(None)

    def test_rejects_inconsistent_audit(self):
        row = {
            "flag": False,
            "valid": True,
            "exit": 0,
            "usage": {"output": 8},
            "flagged": [0, 0],
        }
        with self.assertRaises(ValueError):
            responses.count([(row, "not valid JSON")])
