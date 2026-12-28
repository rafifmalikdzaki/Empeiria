"""Only timed spans and metered work belong in the execution and usage views."""

import json

from faultbook import atif, inspector, runs
from faultbook.workbench import dispatch
from test_atif import AT, event, header, legacy, ndjson, step, trajectory
from tests.support import PrivateHome


def imported(content):
    source = next(atif._read(content))
    rows = list(source.rows())
    return runs.Run(source.run_id, "demo", "import", rows).view()


class Metrics(PrivateHome):
    def test_both_views_share_recorded_bounds_and_pageable_usage_sources(self):
        self.send("run_start", project="Inventory")
        self.send("tool_result", "error", duration_ms=957, name="check")
        self.send(
            "message",
            text="cost_usd=10,000",
            usage={"input_tokens": 50, "cache_read_tokens": 30},
        )
        self.send(
            "message",
            usage={"input_tokens": 70, "output_tokens": 13, "cost_usd": 0.001},
        )
        self.send("run_end", "ok", exit_code=0)
        view = runs.read("sample").view()
        usage = view["usage"]
        self.assertEqual(usage["input_tokens"], 120)
        self.assertEqual(usage["output_tokens"], 13)
        self.assertEqual(usage["cache_read_tokens"], 30)
        self.assertEqual(usage["cost_usd"], 0.001)
        self.assertCountEqual(
            usage["partial"], ["cache_read_tokens", "cost_usd", "output_tokens"]
        )
        start, end = view["events"][1]["span"]
        self.assertAlmostEqual(end - start, 0.957, places=6)
        self.assertEqual(
            view["bounds"], [min(start, self.rows[0]["time"]), self.rows[-1]["time"]]
        )
        self.assertNotIn("span", view["events"][0])
        project = dispatch({"op": "projects"})["projects"][0]["id"]
        for _ in range(2):
            outline = dispatch({"op": "project", "project": project, "outline": True})
            session = outline["runs"][0]
            self.assertEqual(session["usage"], usage)
            self.assertEqual(session["bounds"], view["bounds"])
            filtered = dispatch(
                {
                    "op": "project_trajectory",
                    "project": project,
                    "run": session["id"],
                    "filter": "usage",
                }
            )
            self.assertEqual([e["number"] for e in filtered["events"]], [3, 4])
            self.assertEqual(filtered["events"][0]["usage"]["input_tokens"], 50)
            self.assertEqual(
                filtered["events"][0]["event_id"], self.rows[2]["event_id"]
            )

    def test_bad_counters_are_unknown_and_never_prices_or_timings_from_text(self):
        self.send(
            "message",
            text="10 tokens in 25ms, $9.50",
            duration_ms=25,
            usage={
                "input_tokens": True,
                "output_tokens": -50,
                "cache_read_tokens": 20,
                "cost_usd": "1",
                "cache_write_tokens": 10**22,
            },
        )
        self.send("check", "ok", duration_ms=-18, usage=[])
        view = runs.read("sample").view()
        self.assertEqual(view["usage"], {})
        self.assertTrue(
            all("span" not in e and "usage" not in e for e in view["events"])
        )
        self.send(
            "output",
            usage={
                "input_tokens": 5,
                "cache_read_tokens": 4,
                "cache_write_tokens": 2,
                "output_tokens": 0,
                "cost_usd": 0,
            },
        )
        usage = runs.read("sample").view()["usage"]
        self.assertEqual(usage["output_tokens"], 0)
        self.assertEqual(usage["cost_usd"], 0)
        self.assertNotIn("cache_read_tokens", usage)
        self.assertNotIn("cache_write_tokens", usage)

    def test_atif_overlapping_spans_step_counted_once_and_total_takes_precedence(self):
        v = imported(
            ndjson(
                header(),
                trajectory(
                    final_metrics={
                        "total_input_tokens": 200,
                        "total_cost_usd": 0.02,
                        "cost_source": "reported",
                    }
                ),
                step(
                    1,
                    start_time=AT,
                    end_time="2026-02-01T08:00:05Z",
                    metrics={
                        "input_tokens": 120,
                        "cache_read_tokens": 50,
                        "output_tokens": 30,
                        "cost_usd": 0.01,
                        "logprobs": ["DO_NOT_STORE"],
                    },
                    content=[
                        {"text": "First"},
                        {"action_id": "a"},
                        {"text": "Second"},
                        {"action_id": "b"},
                    ],
                    actions=[
                        {
                            "action_id": "a",
                            "name": "build",
                            "start_time": "2026-02-01T08:00:01Z",
                            "end_time": "2026-02-01T08:00:04Z",
                            "metrics": {
                                "input_tokens": 80,
                                "output_tokens": 10,
                                "cache_read_tokens": 0,
                            },
                        },
                        {
                            "action_id": "b",
                            "name": "lint",
                            "start_time": "2026-02-01T08:00:02Z",
                            "end_time": "2026-02-01T08:00:03Z",
                        },
                    ],
                ),
            )
        )
        self.assertNotIn("DO_NOT_STORE", json.dumps(v))
        spans = [e["span"] for e in v["events"] if "span" in e]
        self.assertEqual([end - start for start, end in spans], [4.75, 3, 1])
        self.assertEqual(v["bounds"], spans[0])
        self.assertEqual(v["usage"]["input_tokens"], 200)
        self.assertEqual(v["usage"]["output_tokens"], 40)
        self.assertEqual(v["usage"]["cache_read_tokens"], 50)
        self.assertEqual(v["usage"]["cost_usd"], 0.02)
        self.assertEqual(v["usage"]["cost_source"], "reported")
        self.assertEqual(v["events"][-1]["usage"]["scope"], "total")
        self.assertIsNone(v["events"][0]["time"])

    def test_final_input_can_have_broader_coverage_than_cache_details(self):
        for total, partial in ((100, False), (225, True)):
            with self.subTest(total=total):
                v = imported(
                    ndjson(
                        header(),
                        trajectory(final_metrics={"total_input_tokens": total}),
                        step(1, metrics={"input_tokens": 100, "cache_read_tokens": 80}),
                    )
                )
                self.assertEqual(v["usage"]["input_tokens"], total)
                self.assertEqual(v["usage"]["cache_read_tokens"], 80)
                self.assertEqual("cache_read_tokens" in v["usage"]["partial"], partial)

    def test_atif_stream_replaces_snapshot_fields_by_response_and_action(self):
        v = imported(
            ndjson(
                header("events"),
                event(
                    "a",
                    response_id="one",
                    step={
                        "source": "agent",
                        "metrics": {"input_tokens": 40, "output_tokens": 2},
                    },
                ),
                event(
                    "b",
                    response_id="one",
                    step={
                        "source": "agent",
                        "metrics": {"output_tokens": 3, "cache_read_tokens": 20},
                    },
                ),
                event(
                    "c",
                    action={
                        "action_id": "act",
                        "metrics": {"input_tokens": 10, "output_tokens": 2},
                    },
                ),
                event(
                    "d", action={"action_id": "act", "metrics": {"output_tokens": 9}}
                ),
                event(
                    "e",
                    response_id="two",
                    step={
                        "source": "agent",
                        "metrics": {"input_tokens": 22, "output_tokens": 3},
                    },
                ),
            )
        )
        self.assertEqual(v["usage"]["input_tokens"], 72)
        self.assertEqual(v["usage"]["output_tokens"], 15)
        self.assertEqual(v["usage"]["cache_read_tokens"], 20)
        self.assertEqual(v["usage"]["reports"], 3)

    def test_anonymous_stream_preserves_turns_and_late_counters_after_a_tool(self):
        v = imported(
            ndjson(
                header("events"),
                event(
                    "call",
                    step={
                        "source": "agent",
                        "content": [{"action_id": "a"}],
                        "actions": [{"action_id": "a", "name": "check"}],
                        "metrics": {"input_tokens": 20, "output_tokens": 1},
                    },
                ),
                event("reply", action={"action_id": "a", "output": [{"text": "ok"}]}),
                event(
                    "late", step={"source": "agent", "metrics": {"output_tokens": 5}}
                ),
                event(
                    "answer",
                    step={
                        "source": "agent",
                        "content": [{"text": "Finished"}],
                        "metrics": {"input_tokens": 30, "output_tokens": 2},
                    },
                ),
            )
        )
        self.assertEqual(v["usage"]["input_tokens"], 50)
        self.assertEqual(v["usage"]["output_tokens"], 7)
        self.assertEqual(v["usage"]["reports"], 2)

    def test_late_metrics_without_an_id_replace_the_last_tagged_turn(self):
        v = imported(
            ndjson(
                header("events"),
                event(
                    "start",
                    response_id="turn",
                    step={
                        "source": "agent",
                        "content": [{"text": "First"}],
                        "metrics": {"input_tokens": 9, "output_tokens": 1},
                        "stop_reason": "end_turn",
                    },
                ),
                event(
                    "finish", step={"source": "agent", "metrics": {"output_tokens": 6}}
                ),
                event("new", step={"source": "agent", "content": [{"text": "Next"}]}),
                event(
                    "update", step={"source": "agent", "metrics": {"input_tokens": 12}}
                ),
            )
        )
        self.assertEqual(v["usage"]["input_tokens"], 21)
        self.assertEqual(v["usage"]["output_tokens"], 6)
        self.assertEqual(v["usage"]["reports"], 2)

    def test_trajectory_metric_patches_preserve_prior_fields_and_explicit_zero(self):
        v = imported(
            ndjson(
                header("events"),
                event(
                    "counter",
                    trajectory={
                        "final_metrics": {
                            "total_input_tokens": 42,
                            "total_cost_usd": 0.1,
                        }
                    },
                ),
                event(
                    "update",
                    trajectory={
                        "final_metrics": {
                            "total_input_tokens": None,
                            "total_output_tokens": 6,
                            "total_cost_usd": 0,
                        }
                    },
                ),
            )
        )
        self.assertEqual(v["usage"]["input_tokens"], 42)
        self.assertEqual(v["usage"]["output_tokens"], 6)
        self.assertEqual(v["usage"]["cost_usd"], 0)

    def test_copied_steps_are_excluded_from_project_spend_even_with_final_totals(self):
        v = imported(
            ndjson(
                header(),
                trajectory(final_metrics={"total_input_tokens": 110}),
                step(1, original_trajectory_id="other", metrics={"input_tokens": 100}),
                step(2, metrics={"input_tokens": 10}),
            )
        )
        self.assertEqual(v["usage"]["input_tokens"], 10)
        self.assertEqual(v["bounds"], None)

    def test_atif_legacy_missing_clocks_are_unknown_and_cached_is_a_subset(self):
        doc = legacy()
        del doc["steps"][0]["timestamp"]
        doc["steps"][1]["metrics"] = {
            "prompt_tokens": 200,
            "cached_tokens": 80,
            "completion_tokens": 15,
        }
        doc["final_metrics"] = {
            "total_prompt_tokens": 200,
            "total_completion_tokens": 15,
            "total_cost_usd": 0.032,
        }
        v = imported(json.dumps(doc).encode())
        self.assertEqual(v["usage"]["input_tokens"], 200)
        self.assertEqual(v["usage"]["output_tokens"], 15)
        self.assertEqual(v["usage"]["cache_read_tokens"], 80)
        self.assertEqual(v["usage"]["cost_usd"], 0.032)
        self.assertEqual(v["bounds"], None)
        self.assertTrue(all(e["time"] is None and "span" not in e for e in v["events"]))

    def test_example_usage_and_timing_are_linked_to_source_events(self):
        v = inspector.example().view()
        self.assertEqual(v["usage"]["input_tokens"], 2000)
        self.assertEqual(v["usage"]["cache_read_tokens"], 800)
        self.assertEqual(v["usage"]["output_tokens"], 480)
        self.assertEqual(v["usage"]["cost_source"], "estimated")
        self.assertEqual([e["number"] for e in v["events"] if "span" in e], [4, 6])
        self.assertEqual([e["number"] for e in v["events"] if "usage" in e], [4, 7])
