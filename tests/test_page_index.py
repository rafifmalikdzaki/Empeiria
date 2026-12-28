"""Generated-only checks of the disposable, project-scoped retrieval index."""

import contextlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from faultbook import store
from faultbook.workbench import dispatch
from ledger import project_graph, projects
from tests.support import PrivateHome


class GeneratedWorkload(PrivateHome):
    def test_token_comparison_uses_temporary_data_and_measured_runtime_counts(self):
        from teach import local
        from tests import bench_teacher

        self.send("run_start", project="Residents", command=["marker-private"])
        with patch.object(
            local, "answer", side_effect=AssertionError("unexpected model call")
        ):
            samples = bench_teacher.collect()
        self.assertEqual(len(samples["inputs"]), 5)
        self.assertNotIn("marker-private", json.dumps(samples))
        self.assertNotIn("cache_path", json.dumps(samples))
        counts = {"prompt_tokens": 123, "completion_tokens": 55}
        with (
            patch.object(local, "configure") as setup,
            patch.object(local, "answer", return_value=({}, counts)) as generate,
        ):
            result = bench_teacher.measure(samples, "/trusted/file.gguf")
            self.assertEqual(result, [counts] * 5)
            self.assertEqual(generate.call_count, 5)
            setup.assert_called_once_with("/trusted/file.gguf")
            with self.assertRaises(ValueError):
                bench_teacher.measure(
                    {**samples, "template": "other"}, "/trusted/file.gguf"
                )
        self.assertEqual(os.environ["FAULT_LEDGER_HOME"], str(self.home))
        self.assertFalse((self.home / "review").exists())

    def test_benchmark_checks_citations_bytes_and_incremental_edits(self):
        from tests import bench_projects

        self.home.mkdir(mode=0o700)

        def local_request(op, **values):
            result = dispatch({"op": op, **values})
            return 1, result, len(json.dumps(result).encode())

        with patch.object(bench_projects, "timed", local_request):
            result = bench_projects.bench(6, 44, 2)
        self.assertTrue(result["canary_cited"])
        self.assertEqual(result["indexed_lookup_ms"], [1, 1])
        self.assertEqual(result["changed_outline_ms"], [1, 1])
        self.assertEqual(result["events"], 264)
        self.assertEqual(len(result["question_input_bytes"]), 5)
        self.assertGreater(
            result["teacher_content_bytes"], sum(result["question_input_bytes"])
        )
        self.assertLess(result["outline_bytes"], result["detail_bytes"])


class Pages(PrivateHome):
    def setUp(self):
        super().setUp()
        for run in ("one", "two", "three"):
            self.send("run_start", run=run, project="Census")
            self.send(
                "check", "error", run=run, name="row count", text="header missing"
            )
            self.send("file_change", run=run, path="columns.py")
            self.send("check", "ok", run=run, name="row count", text="8 rows")
        self.send(
            "output",
            run="two",
            text="Padding " * 128 + "The violet canary found ten empty bins.",
        )
        self.send(
            "message", run="two", role="reasoning", text="omitted private example"
        )
        self.send(
            "message",
            run="two",
            role="final",
            text="Done",
            native={"other": "hidden factory"},
        )
        self.send("output", run="one", text="WARN password=fake-value")
        self.send("output", run="three", text="WARN check the violet import")
        self.send("run_start", run="elsewhere", project="Garden")
        self.send("output", run="elsewhere", text="outside-project violet canary")
        self.key = next(
            p["id"]
            for p in dispatch({"op": "projects"})["projects"]
            if p["name"] == "Census"
        )

    def ask(self, op="project", **kw):
        return dispatch({"op": op, "project": self.key, **kw})

    def scan(self, q, **kw):
        return self.ask("project_search", query=q, **kw)["matches"]

    def test_search_returns_actual_deep_event_and_tutor_cites_it(self):
        view = self.ask()
        hits = self.scan("violet canary")
        self.assertEqual(len(hits), 1)
        hit = hits[0]
        self.assertIn("violet canary", hit["excerpt"])
        ref = next(e for e in view["evidence"] if e["id"] == hit["id"])
        self.assertEqual((ref["event_id"], ref["run"]), (hit["event_id"], hit["run"]))
        answer = self.ask("project_ask", question="What about the violet canary?")
        self.assertIn(hit["id"], answer["refs"])
        self.assertIn("ten empty bins", answer["text"])
        self.assertNotIn("outside-project", json.dumps(hits))
        self.assertEqual(
            self.scan(
                "canary",
                run=next(s["id"] for s in view["runs"] if s["run_id"] == "one"),
            ),
            [],
        )
        self.assertEqual(self.scan("canary", limit=1), hits)
        self.assertIn("header missing", json.dumps(self.scan('"header missing"')))
        self.assertTrue(self.scan("columns.py"))

    def test_local_lesson_receives_the_exact_index_passage_for_long_events(self):
        question = "What about the violet canary?"
        with patch("teach.local.answer", return_value=None) as local:
            answer = self.ask("project_ask", question=question, mode="model")
        self.assertEqual(len(answer["refs"]), 1)
        self.assertNotIn("excerpts", answer)
        sources = local.call_args.args[-1]
        self.assertEqual(len(sources), 1)
        self.assertLessEqual(len(sources[0]["excerpt"]), 240)
        self.assertIn("violet canary found ten empty bins", sources[0]["excerpt"])
        self.assertNotIn("outside-project", str(local.call_args))

    def test_warm_page_queries_skip_the_project_graph(self):
        view = self.ask(outline=True)
        first = view["evidence"][0]
        with patch(
            "ledger.page_index._unpack", side_effect=AssertionError("read overview")
        ):
            self.assertTrue(self.scan("violet canary"))
            found = self.ask("project_sources", refs=[first["id"]])
            self.assertEqual(found["events"], [first])
            page = self.ask("project_trajectory", run=first["run"])
            self.assertTrue(page["total"])

    def test_outline_updates_merge_summaries_without_decoding_unchanged_trajectories(
        self,
    ):
        self.ask(outline=True)
        self.send("output", run="two", text="WARN Damaged record")
        with patch(
            "ledger.page_index._events", side_effect=AssertionError("read full session")
        ):
            view = self.ask(outline=True)
        raw = project_graph.build(projects.Directory(), self.key)
        for key in ("stats", "summary", "runs", "study", "graph"):
            self.assertEqual(view[key], raw[key], key)
        self.assertEqual(self.ask()["evidence"], raw["evidence"])

    def test_newest_request_and_answer_remain_paired_after_an_older_session_changes(
        self,
    ):
        self.send("run_start", run="latest", project="Census")
        self.send("message", run="latest", role="user", text="First question")
        self.send("message", run="latest", role="user", text="Last question")
        self.send("message", run="latest", role="final", text="Last observation")
        self.send("run_end", "ok", run="latest", exit_code=0)
        self.ask(outline=True)
        self.send("output", run="one", text="WARN Late line")
        view = self.ask(outline=True)
        prose = {line["kind"]: line["text"] for line in view["summary"]}
        self.assertIn("Last question", prose["request"])
        self.assertIn("Last observation", prose["answer"])
        self.assertNotIn("First question", prose["request"])
        self.assertEqual(
            view["summary"],
            project_graph.build(projects.Directory(), self.key)["summary"],
        )

    def test_cached_read_skips_analysis_only_reanalyses_changed_sessions(self):
        old = self.ask()
        self.assertEqual(old["stats"]["recovered"], 3)
        original = project_graph.Graph.add
        touched = []

        def record(graph, member, run):
            touched.append(run.run_id)
            return original(graph, member, run)

        with patch.object(project_graph.Graph, "add", record):
            self.assertEqual(self.ask(), old)
            self.ask("project_ask", question="Did it pass?")
            self.assertEqual(touched, [])
            self.send("output", run="two", text="WARN Damaged record")
            new = self.ask()
            self.assertEqual(touched, ["two"])
            self.assertEqual(new["stats"]["warnings"], 3)
            self.assertNotEqual(
                new["study"]["fingerprint"], old["study"]["fingerprint"]
            )
            self.assertEqual(
                self.scan("damaged")[0]["event_id"], self.rows[-1]["event_id"]
            )
            self.assertEqual(touched, ["two"])
        raw = project_graph.build(projects.Directory(), self.key)
        for key in ("stats", "summary", "runs", "study", "graph", "evidence"):
            self.assertEqual(new[key], raw[key], key)

    def test_settings_snapshots_and_sections_are_fresh_and_never_in_search(self):
        initial = self.ask()
        self.ask(
            "project_snapshot", version=0, fingerprint=initial["study"]["fingerprint"]
        )
        self.ask(
            "project_section", title="Notebook", version=0, body="impossible sentinel"
        )
        view = self.ask()
        self.assertEqual(len(view["study"]["snapshots"]), 1)
        self.assertEqual(len(view["sections"]), 1)
        for q in ("sentinel", "omitted", "factory", "fake-value", "outside-project"):
            self.assertEqual(self.scan(q), [])
        for file in (self.home / "index").iterdir():
            self.assertFalse(file.stat().st_mode & 0o077)
            for secret in (
                b"omitted private",
                b"hidden factory",
                b"fake-value",
                b"impossible sentinel",
                b"outside-project",
            ):
                self.assertNotIn(secret, file.read_bytes())

    def test_versions_detect_same_size_rewrites_and_moved_members(self):
        old = self.ask()
        path = self.home / "events" / store.filename("demo", "two")
        stamp = path.stat()
        path.write_bytes(path.read_bytes().replace(b"violet canary", b"yellow canary"))
        os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.assertTrue(self.scan("yellow canary"))
        two = next(s for s in old["runs"] if s["run_id"] == "two")
        other = next(
            p["id"]
            for p in dispatch({"op": "projects"})["projects"]
            if p["name"] == "Garden"
        )
        dispatch(
            {
                "op": "project_move",
                "project": other,
                "sessions": [two["id"]],
                "version": 0,
            }
        )
        self.assertEqual(self.scan("yellow"), [])
        self.assertEqual(self.ask()["stats"]["sessions"], 2)
        other_view = dispatch({"op": "project", "project": other})
        self.assertEqual(other_view["stats"]["sessions"], 2)

    def test_a_damaged_index_is_disposable_even_if_only_an_event_page_is_bad(self):
        import sqlite3

        with contextlib.closing(sqlite3.connect(self._cache())) as db:
            db.execute("update events set payload='broken' where num=2")
            db.commit()
        self.assertEqual(self.ask()["stats"]["events"], 17)
        self.assertEqual(len(self.ask()["evidence"]), 17)
        name = self._cache()
        name.write_bytes(b"broken")
        self.assertIn("canary", self.scan("canary")[0]["excerpt"])

    def _cache(self):
        self.ask()
        [path] = (self.home / "index").glob("*.sqlite")
        return path

    def test_outline_reads_sources_on_demand_and_session_pages_are_bounded(self):
        for i in range(211):
            self.send("output", run="two", text=f"Record number {i}")
        full = self.ask()
        compact = self.ask(outline=True)
        self.assertEqual(full["summary"], compact["summary"])
        self.assertEqual(full["stats"], compact["stats"])
        self.assertLess(len(compact["evidence"]), 100)
        first = next(s for s in full["runs"] if s["run_id"] == "two")
        page = self.ask("project_trajectory", run=first["id"], offset=50)
        self.assertEqual(page["total"], first["events"])
        self.assertEqual(page["events"][0]["number"], 51)
        self.assertEqual(len(page["events"]), 50)
        hit = self.ask(
            "project_trajectory", run=first["id"], offset=0, query="violet canary"
        )
        self.assertEqual(hit["total"], 1)
        self.assertIn("violet canary", hit["events"][0]["summary"])
        checks = self.ask("project_trajectory", run=first["id"], filter="check")
        self.assertEqual(checks["total"], 2)
        refs = [e["id"] for e in reversed(page["events"][:4])]
        found = self.ask("project_sources", refs=refs)
        self.assertEqual([e["id"] for e in found["events"]], refs)
        for args in ({"refs": ["bad"]}, {"refs": refs * 26}, {"refs": "bad"}):
            with self.assertRaises(ValueError):
                self.ask("project_sources", **args)
        for args in (
            {"run": "bad"},
            {"run": first["id"], "filter": "oops"},
            {"run": first["id"], "offset": -1},
        ):
            with self.assertRaises(ValueError):
                self.ask("project_trajectory", **args)

    def test_unsafe_cache_is_bypassed_and_concurrent_queries_agree(self):
        outsider = self.root / "outside"
        outsider.mkdir()
        (self.home / "index").symlink_to(outsider, target_is_directory=True)
        self.assertTrue(self.scan("canary"))
        self.assertEqual(list(outsider.iterdir()), [])
        (self.home / "index").unlink()
        with ThreadPoolExecutor(max_workers=4) as pool:
            answers = list(pool.map(self.scan, ["violet canary"] * 8))
        self.assertTrue(all(items == answers[0] for items in answers))
        self.assertTrue(answers[0])

    def test_untrusted_search_is_literal_bounded_and_never_a_filter_language(self):
        for q in ("*", "  ", "x" * 601, None, []):
            with self.assertRaises(ValueError):
                self.scan(q)
        for args in ({"limit": 500}, {"limit": True}, {"run": "outside"}):
            with self.assertRaises(ValueError):
                self.scan("canary", **args)
        self.assertEqual(self.scan("violet OR outsideproject"), [])
        self.assertEqual(self.scan('NOT column : ((*"'), [])
