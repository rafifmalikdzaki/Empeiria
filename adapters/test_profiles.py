"""Contract cases exercise the adapters with synthetic, intentionally short inputs."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import faultrec
from adapters import project, visibility
from faultbook import runs, store, timeline

ROOT = Path(__file__).parent


class AdapterTest(unittest.TestCase):
    def test_shared_hook_contract_and_wrapper_complement(self):
        for name in ("codex", "claude"):
            with (
                self.subTest(name=name),
                tempfile.TemporaryDirectory() as tmp,
                patch.dict(os.environ, FAULT_LEDGER_HOME=tmp, FAULT_RUN_ID="wrapped"),
            ):
                for raw in json.loads((ROOT / name / "sample.json").read_text()):
                    faultrec.hook(name, dict(raw, session_id="detached"))
                with store.directory() as d:
                    rows = list(timeline._read(d, store.filename(name, "detached")))
                tools = [r for r in rows if r["kind"] == "tool_result"]
                self.assertEqual(["ok", "error"], [r["status"] for r in tools[:2]])
                self.assertIn("name", tools[1]["data"])
                self.assertTrue(all(r["wrapper_run_id"] == "wrapped" for r in rows))
                self.assertNotIn("pretend-private", json.dumps(rows))
                self.assertIn("file_change", [r["kind"] for r in rows])
                self.assertFalse(any(r["kind"] == "issue_reported" for r in rows))
                self.assertNotIn("exit_code", rows[-1]["data"])
                self.assertEqual("unknown", rows[-1]["status"])
                self.assertTrue(visibility(name)["tool_calls"])
                self.assertFalse(visibility(name)["reasoning"])
                self.assertFalse(visibility(name)["subagents"])

    def test_wrapper_remains_raw_and_each_derived_signal_has_a_source(self):
        for name in ("codex", "claude", "opencode"):
            with self.subTest(name=name):
                lines = json.loads((ROOT / name / "stdout.json").read_text())
                rows = [
                    store.event(
                        "alias",
                        "one",
                        "run_start",
                        capture="wrapper",
                        data={"command": ["/bin/" + name]},
                    ),
                    store.event(
                        "alias",
                        "one",
                        "output",
                        capture="wrapper",
                        data={
                            "stream": "stdout",
                            "text": "\n".join(map(json.dumps, lines)),
                        },
                    ),
                ]
                before = json.dumps(rows)
                projected = project(rows)
                self.assertEqual(before, json.dumps(rows))
                self.assertEqual(projected[-1]["data"]["role"], "final")
                self.assertEqual(projected[-1]["data"]["text"], "Result")
                self.assertTrue(
                    all(r["event_id"] == rows[1]["event_id"] for r in projected[1:])
                )
                self.assertTrue(any(r["status"] == "error" for r in projected))
                self.assertFalse(any(r["kind"] == "run_end" for r in projected))

    def test_packed_usage_is_normalized_without_changing_wrapper_output(self):
        cases = {
            "codex": [
                {
                    "type": "turn.completed",
                    "usage": {
                        "input_tokens": 40,
                        "cached_input_tokens": 10,
                        "output_tokens": 5,
                    },
                }
            ]
            * 2,
            "claude": [
                {
                    "type": "result",
                    "result": "answer",
                    "total_cost_usd": 0.012,
                    "usage": {
                        "input_tokens": 50,
                        "cache_read_input_tokens": 20,
                        "cache_creation_input_tokens": 10,
                        "output_tokens": 10,
                    },
                }
            ],
            "opencode": [
                {
                    "type": "step_finish",
                    "part": {
                        "cost": 0.012,
                        "tokens": {
                            "input": 50,
                            "output": 7,
                            "reasoning": 3,
                            "cache": {"read": 20, "write": 10},
                        },
                    },
                }
            ],
        }
        for name, lines in cases.items():
            with self.subTest(name=name):
                row = store.event(
                    name,
                    "one",
                    "output",
                    capture="wrapper",
                    data={
                        "stream": "stdout",
                        "text": "\n".join(map(json.dumps, lines)),
                    },
                )
                before = json.dumps(row)
                view = runs.Run("one", name, "wrapper", [row]).view()
                self.assertEqual(before, json.dumps(row))
                self.assertEqual(view["usage"]["input_tokens"], 80)
                self.assertEqual(view["usage"]["cache_read_tokens"], 20)
                self.assertEqual(view["usage"]["output_tokens"], 10)
                if name != "codex":
                    self.assertEqual(view["usage"]["cost_usd"], 0.012)
                    self.assertEqual(view["usage"]["cache_write_tokens"], 10)
                else:
                    self.assertNotIn("cost_usd", view["usage"])
                    self.assertEqual(view["usage"]["reports"], 2)
                if name == "claude":
                    self.assertEqual(view["answer"], "answer")
                    self.assertEqual(view["events"][0]["usage"]["scope"], "total")

    def test_warning_with_error_envelope_and_missing_status(self):
        raw = {
            "type": "item.completed",
            "item": {"type": "error", "severity": "warning", "message": "budget"},
        }
        one = store.event(
            "codex",
            "a",
            "output",
            capture="wrapper",
            data={"stream": "stdout", "text": json.dumps(raw)},
        )
        self.assertEqual(project([one])[0]["status"], "unknown")
        self.assertEqual(project([one])[0]["data"]["severity"], "warning")
        self.assertFalse(any(visibility("../codex").values()))
        self.assertEqual([one], project([dict(one, agent="codex")], profile="none"))
        for data in ({"text": "not-json"}, {"text": '{"item":9}'}, {"text": "[]"}):
            self.assertEqual("output", project([dict(one, data=data)])[0]["kind"])

    def test_untrusted_tool_input_alone_does_not_prove_a_file_changed(self):
        for result in ("", "failed", {"is_error": True}, {"exit_code": 2}):
            with (
                tempfile.TemporaryDirectory() as tmp,
                patch.dict(os.environ, FAULT_LEDGER_HOME=tmp),
            ):
                faultrec.hook(
                    "claude",
                    {
                        "session_id": "detached",
                        "hook_event_name": "PostToolUse",
                        "tool_name": "Write",
                        "tool_input": {"file_path": "a.py"},
                        "tool_response": result,
                    },
                )
                with store.directory() as d:
                    rows = list(timeline._read(d, store.filename("claude", "detached")))
                self.assertEqual(len(rows), 1)
