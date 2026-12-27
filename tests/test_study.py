import json
from unittest.mock import patch

from studies import boundary, planted
from tests.support import PrivateHome


class Planting(PrivateHome):
    def test_locked_tasks_and_separate_key(self):
        cases, answers = planted.prepare(False)
        trial, _keys = planted.prepare(True)
        self.assertEqual(len(cases), 30)
        self.assertEqual(len(trial), 5)
        self.assertFalse(set(cases) & set(trial))
        self.assertEqual(sum(a is None for a in answers.values()), 5)
        self.assertEqual(len(planted.schedule(cases, False)), 540)
        self.assertEqual(len(planted.schedule(trial, True)), 30)
        for key, rows in cases.items():
            self.assertNotIn("expected_category", json.dumps(rows))
            self.assertNotIn("fault_type", json.dumps(rows))
            self.assertTrue(any("exit_code" in r["data"] for r in rows))
            if answers[key]:
                self.assertTrue(1 <= answers[key]["event"] <= len(rows))
        self.assertEqual(
            planted.digest((cases, answers)), planted.digest(planted.prepare(False))
        )

    def test_disjoint_plain_and_instrumented_channels(self):
        cases, _keys = planted.prepare(True)
        k = next(iter(cases))
        run = planted.task_run(cases[k], k)
        self.assertNotIn("report_issue", planted.question(run, False))
        self.assertIn("report_issue", planted.question(run, True))
        self.assertNotIn(k, planted.question(run, True))
        self.assertEqual(planted.read_output("<not json>", run, False), ([], [], False))
        self.assertEqual(
            planted.read_output('{"report":"yes","issues":[]}', run, False),
            ([], [], True),
        )

    def test_isolation_refuses_external_interface(self):
        with (
            patch(
                "studies.boundary.socket.if_nameindex",
                return_value=[(1, "lo"), (2, "eth0")],
            ),
            self.assertRaises(RuntimeError),
        ):
            boundary.require_isolation()

    def test_budget_enforced_by_gateway(self):
        for p in ("/v1/responses", "/v1/messages", "/v1/chat/completions"):
            result = boundary.cap(
                p, {"max_tokens": 2048, "max_output_tokens": 2048, "model": "test"}, 1
            )
            self.assertEqual(
                result[
                    "max_output_tokens" if p.endswith("responses") else "max_tokens"
                ],
                512,
            )
        with self.assertRaises(ValueError):
            boundary.cap("/other", {}, 1)

    def test_scores_keep_clean_alarms_exclusions_and_cluster(self):
        data = []
        for key, positive in (("a", True), ("b", False)):
            for condition in (False, True):
                data.append(
                    {
                        "task": key,
                        "worker": "A",
                        "flag": condition,
                        "planted": positive,
                        "ordinary": [1, 1] if positive else [0, 1],
                        "review": [0, 0],
                        "flagged": [0, 0],
                        "union": [0, 0],
                        "valid": True,
                        "review_valid": True,
                    }
                )
        stats = planted.summarize(data, draws=100)
        self.assertEqual(stats["overall"]["ordinary"]["recall"], 1)
        self.assertEqual(stats["overall"]["ordinary"]["clean_alarm_rate"], 1)
        self.assertEqual(stats["overall"]["ordinary"]["precision"], 0.5)
        self.assertEqual(stats["recall_difference"]["estimate"], -1)
        self.assertEqual(stats["overall"]["union"]["precision"], None)

    def test_attempt_budget_and_resume_identity(self):
        from studies.capture import checked, lock

        self.assertTrue(
            checked({"input": 8192, "output": 512, "requests": 1, "http": 200})
        )
        for item in ({"input": 8193}, {"output": 513}, {"requests": 2}, {"http": 500}):
            self.assertFalse(
                checked({"input": 120, "output": 5, "requests": 1, "http": 200, **item})
            )
        lock(self.root / "items.json", {"k": 1})
        lock(self.root / "items.json", {"k": 1})
        with self.assertRaises(ValueError):
            lock(self.root / "items.json", {"k": 2})

    def test_study_only_offers_the_reporting_channel(self):
        body = boundary.cap(
            "/v1/responses",
            {"tools": [{"name": "shell"}], "tool_choice": "required"},
            1,
        )
        self.assertNotIn("tools", body)
        self.assertNotIn("tool_choice", body)
        self.assertFalse(boundary.review_schema()["items"]["additionalProperties"])

    def test_one_trailing_worker_object_without_guessing_between_answers(self):
        run = planted.task_run(
            [{"kind": "check", "status": "error", "data": {"text": "failed"}}],
            "example",
        )
        reply = '{"report":"done","issues":[]}'
        for prefix in ("Here is the report.\n\n", "Report.\n"):
            self.assertTrue(planted.read_output(prefix + reply, run, False)[-1])
        for bad in [
            reply + reply,
            "not a report" + reply,
            reply + " trailing",
            "[]\n" + reply,
        ]:
            self.assertFalse(planted.read_output(bad, run, False)[-1])

    def test_secondary_calls_have_a_terminal_budget_error(self):
        import http.client

        with (
            patch("studies.boundary.require_isolation"),
            boundary.gateway(1741) as (port, log),
        ):
            log["requests"] = 1
            client = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            try:
                client.request("POST", "/v1/chat/completions", "{}")
                reply = client.getresponse()
                self.assertEqual(reply.status, 400)
                self.assertEqual(log["denied"], 1)
                reply.read()
            finally:
                client.close()
