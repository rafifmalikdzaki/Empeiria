"""Synthetic examples for the two published ATIF wire formats."""

import gzip
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).with_name("faultrec.py")
AGENT = {"name": "demo", "version": "1"}
AT = "2026-02-01T10:00:00.25+02:00"


def legacy():
    return {
        "schema_version": "ATIF-v1.8",
        "session_id": "example",
        "agent": AGENT,
        "steps": [
            {
                "step_id": 1,
                "source": "user",
                "message": "Check the example.",
                "timestamp": AT,
            },
            {
                "step_id": 2,
                "source": "agent",
                "message": "done",
                "tool_calls": [
                    {
                        "tool_call_id": "a",
                        "function_name": "first",
                        "arguments": {"password": "FAKE_PASS"},
                    },
                    {"tool_call_id": "b", "function_name": "second", "arguments": {}},
                    {"tool_call_id": "c", "function_name": "third", "arguments": {}},
                ],
                "observation": {
                    "results": [
                        {"source_call_id": "b", "content": "exit code 0"},
                        {"source_call_id": "a", "content": "Exit code: 7\nfailed"},
                    ]
                },
            },
        ],
    }


def header(mode="trajectories"):
    return {
        "type": "meta",
        "meta": {"schema_version": "ATIF-v2.0", "document_type": mode},
    }


def trajectory(identifier="root", **fields):
    return {
        "type": "trajectory",
        "trajectory_id": identifier,
        "session_id": "example",
        "trajectory": {"agent": AGENT, **fields},
    }


def step(number, identifier="root", **fields):
    return {
        "type": "step",
        "trajectory_id": identifier,
        "step": {"source": "agent", "step_id": number, **fields},
    }


def event(eid, **fields):
    return {
        "type": "event",
        "trajectory_id": "stream",
        "event": {"event_id": eid, "timestamp": AT, **fields},
    }


def ndjson(*records):
    return b"".join(json.dumps(r).encode() + b"\n" for r in records)


class Import(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = {**os.environ, "FAULT_LEDGER_HOME": str(self.home)}

    def load(self, content, *, stdin=False, ok=True):
        path = self.home / "example.data"  # Dispatch on the header, not the extension.
        if not stdin:
            path.write_bytes(content)
        result = subprocess.run(
            [sys.executable, str(CLI), "import-atif", "-" if stdin else str(path)],
            capture_output=True,
            input=content if stdin else None,
            env=self.env,
            timeout=8,
            check=False,
        )
        self.assertEqual(result.returncode, 0 if ok else 2, result.stderr)
        self.assertNotIn(b"FAKE_", result.stderr + result.stdout)
        self.assertNotIn(b"Traceback", result.stderr)
        return result.stdout.decode()

    def runs(self):
        groups = {}
        for path in (self.home / "events").glob("*.jsonl"):
            rows = [json.loads(line) for line in path.read_bytes().splitlines()]
            self.assertEqual(rows[0]["kind"], "run_start")
            self.assertEqual(rows[-1]["kind"], "run_end")
            self.assertTrue(
                all(
                    r["capture"] == "import" and r["schema"] == "fault-event/1"
                    for r in rows
                )
            )
            self.assertEqual(len({r["run_id"] for r in rows}), 1)
            self.assertNotIn("FAKE_", json.dumps(rows))
            self.assertEqual(len({r["event_id"] for r in rows}), len(rows))
            groups[rows[0]["run_id"]] = rows
        return groups

    def test_18_joins_by_call_id_and_does_not_infer_from_prose(self):
        summary = self.load(json.dumps(legacy(), indent=2).encode())
        ((rid, rows),) = self.runs().items()
        self.assertIn(rid, summary)
        self.assertTrue(all(r["status"] == "unknown" for r in rows))
        self.assertEqual(rows[1]["time"], 1769932800.25)
        self.assertEqual(rows[1]["data"]["source"]["session_id"], "example")
        tools = {
            r["data"]["name"]: r["data"] for r in rows if r["kind"] == "tool_result"
        }
        self.assertEqual(set(tools), {"first", "second", "third"})
        self.assertIn("Exit code: 7", str(tools["first"]["output"]))
        self.assertIn("exit code 0", str(tools["second"]["output"]))
        self.assertFalse(tools["third"].get("output"))

    def test_18_embedded_and_external_references(self):
        doc = legacy()
        doc.pop("session_id")
        doc["subagent_trajectories"] = [{**legacy(), "trajectory_id": "../../child"}]
        doc["steps"][0]["message"] = [
            {"type": "text", "text": "Look here"},
            {
                "type": "image",
                "source": {
                    "path": "https://example.invalid/x",
                    "media_type": "image/png",
                },
            },
        ]
        doc["continued_trajectory_ref"] = "../../absent"
        doc["steps"][1]["reasoning_content"] = "FAKE_PRIVATE_REASONING"
        self.load(json.dumps(doc).encode(), stdin=True)
        runs = self.runs()
        self.assertEqual(len(runs), 2)
        self.assertIn("Look here", str(runs))
        self.assertIn("../../child", str(runs))
        self.assertEqual(list(self.home.iterdir()), [self.home / "events"])

    def test_20_action_status_and_interleaved_content(self):
        actions = [
            {"action_id": "a", "name": "read", "errored": False},
            {"action_id": "b", "name": "compile", "errored": True},
            {"action_id": "c", "name": "run", "error": {"message": "token=FAKE_TOKEN"}},
            {
                "action_id": "d",
                "name": "print",
                "output": [{"type": "text", "text": "Exit code: 0"}],
            },
            {"action_id": "e", "name": "test", "error": {}, "errored": False},
        ]
        content = [
            {"type": "text", "text": "before"},
            {"type": "action", "action_id": "a"},
            {"type": "text", "text": "after"},
        ]
        self.load(
            ndjson(
                header(),
                trajectory(status="completed", step_count=1),
                step("1", content=content, actions=actions, start_time=AT),
            )
        )
        (rows,) = self.runs().values()
        self.assertEqual(
            [r["kind"] for r in rows[1:4]], ["message", "tool_result", "message"]
        )
        self.assertEqual(
            [r["status"] for r in rows if r["kind"] == "tool_result"],
            ["ok", "error", "error", "unknown", "error"],
        )
        self.assertEqual(rows[-1]["status"], "unknown")
        self.assertEqual(rows[2]["data"]["source"]["step_id"], 1)
        self.assertEqual(rows[1]["data"]["source"]["line"], 3)
        self.assertEqual(rows[1]["time"], 1769932800.25)

    def test_20_interleaved_trajectories_and_step_errors(self):
        records = [
            header(),
            {"type": "session", "session_id": "example", "session": {}},
            trajectory(),
            trajectory("child", parent_trajectory_id="root", error={"code": "x"}),
            step(1, content=[{"type": "text", "text": "one"}]),
            step(1, "child", error={"message": "boom"}),
            {"type": "future-record", "extension": {}},
            step(2, content=[{"type": "text", "text": "two"}]),
        ]
        self.load(gzip.compress(ndjson(*records)))
        runs = {
            rows[0]["data"]["source"]["trajectory_id"]: rows
            for rows in self.runs().values()
        }
        self.assertEqual(set(runs), {"child", "root"})
        self.assertEqual(
            [r["data"]["text"] for r in runs["root"][1:-1]], ["one", "two"]
        )
        self.assertEqual(runs["child"][1]["status"], "error")
        self.assertEqual(runs["child"][-1]["status"], "error")

    def test_20_event_stream_keeps_updates_branches_and_source_ids(self):
        self.load(
            ndjson(
                header("events"),
                {
                    "type": "event",
                    "session_id": "s",
                    "event": {"event_id": "s1", "timestamp": AT, "session": {}},
                },
                event("e0", trajectory={"agent": AGENT}),
                event("e1", step={"source": "user", "content": [{"text": "check"}]}),
                event(
                    "e2",
                    step={
                        "source": "agent",
                        "actions": [{"action_id": "cmd", "name": "build"}],
                    },
                ),
                event(
                    "e3",
                    action={
                        "action_id": "cmd",
                        "output": [{"text": "failed"}],
                        "errored": True,
                    },
                ),
                event("e4", branch={"after_event_id": "e1"}),
                event("e5", step={"source": "agent", "content": [{"text": "done"}]}),
                event("e6", trajectory={"status": "completed"}),
            ),
            stdin=True,
        )
        (rows,) = self.runs().values()
        by_id = {r["data"]["source"].get("event_id"): r for r in rows}
        self.assertEqual(by_id["e3"]["status"], "error")
        self.assertEqual(by_id["e3"]["data"]["name"], "build")
        self.assertEqual(by_id["e3"]["data"]["action_id"], "cmd")
        self.assertEqual(by_id["e4"]["data"]["branch"]["after_event_id"], "e1")
        self.assertEqual(by_id["e5"]["status"], "unknown")
        self.assertEqual(rows[-1]["status"], "unknown")

    def test_bad_input_has_no_partial_import_or_diagnostic_leak(self):
        valid = ndjson(header(), trajectory(), step(1))
        for data in (
            b"not JSON FAKE_TOKEN",
            b"",
            b"[]",
            json.dumps({**legacy(), "schema_version": "ATIF-v1.7"}).encode(),
            json.dumps({**legacy(), "steps": ["invalid"]}).encode(),
            valid + b'{"type":"step","step":"FAKE_CONTENT"',
            valid + ndjson(step(3)),
            ndjson(header(), step(1)),
            ndjson(
                header(),
                trajectory(),
                step(1, actions=[{"action_id": "a", "name": "x", "errored": "false"}]),
            ),
            ndjson(
                header("events"),
                event("one", step={"source": "agent"}),
                event("one", step={"source": "user"}),
            ),
        ):
            with self.subTest(size=len(data)):
                self.load(data, ok=False)
                self.assertEqual(self.runs(), {})

    def test_invalid_or_ambiguous_numbers_cannot_leave_partial_imports(self):
        doc = ndjson(
            header(),
            trajectory(),
            step(
                1,
                actions=[
                    {"action_id": "x", "name": "demo", "arguments": {"value": 12345}}
                ],
            ),
        )
        self.load(doc.replace(b"12345", b"1e999"), ok=False)
        self.assertEqual(self.runs(), {})
        self.load(ndjson(header(), trajectory(step_count=True), step(1)), ok=False)
        self.assertEqual(self.runs(), {})

    def test_stream_boundary_is_not_assigned_the_header_time(self):
        record = event("e1", step={"source": "user", "content": [{"text": "verify"}]})
        record["event"]["timestamp"] = "2026-02-01T09:03:01.123456789Z"
        self.load(
            ndjson(header("events"), event("e0", trajectory={"agent": AGENT}), record)
        )
        (rows,) = self.runs().values()
        self.assertEqual(rows[-1]["status"], "unknown")
        self.assertNotEqual(rows[-1]["data"]["source"].get("event_id"), "e0")
        self.assertGreaterEqual(rows[-1]["time"], rows[-2]["time"])

    def test_atif_20_supports_a_16_mib_line(self):
        agent = {
            **AGENT,
            "tools": [{"name": "x", "description": "A" * (16 * 1024 * 1024)}],
        }
        self.load(ndjson(header(), trajectory(agent=agent), step(1)))
        (rows,) = self.runs().values()
        self.assertLess(len(json.dumps(rows)), 5000)

    def test_zstandard_archive_without_extracting_blobs(self):
        # The extension is optional even on interpreters that provide compression.
        try:
            from compression import zstd
        except ImportError:
            self.load(b"\x28\xb5\x2f\xfd", stdin=True, ok=False)
            self.assertEqual(list(self.home.iterdir()), [])
            return

        content = ndjson(header(), trajectory(), step(1))
        raw = io.BytesIO()
        with tarfile.open(mode="w", fileobj=raw) as archive:
            info = tarfile.TarInfo("atif.jsonl")
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
        self.load(zstd.compress(raw.getvalue()), stdin=True)
        self.assertEqual(len(self.runs()), 1)
        self.assertEqual(list(self.home.iterdir()), [self.home / "events"])

    def test_split_stream_credentials_do_not_escape_per_event_redaction(self):
        self.load(
            ndjson(
                header("events"),
                event("meta", trajectory={"agent": AGENT}),
                event(
                    "e1",
                    action={
                        "action_id": "x",
                        "name": "read",
                        "output": [{"text": "api_"}],
                    },
                ),
                event(
                    "e2",
                    action={"action_id": "x", "output": [{"text": "key=FAKE_SPLIT"}]},
                ),
                event(
                    "e3",
                    step={
                        "source": "agent",
                        "content": [{"text": "-----BEGIN PRIVATE KEY-----\n"}],
                    },
                    response_id="r",
                ),
                event(
                    "e4",
                    step={
                        "source": "agent",
                        "content": [{"text": "FAKE_PEM\n-----END PRIVATE KEY-----"}],
                    },
                    response_id="r",
                ),
                event(
                    "e5",
                    step={
                        "source": "agent",
                        "content": [{"text": "unrelated response"}],
                    },
                    response_id="other",
                ),
            )
        )
        (rows,) = self.runs().values()
        self.assertIn("unrelated response", str(rows))

    def test_import_twice_never_splices_runs(self):
        payload = json.dumps(legacy()).encode()
        self.load(payload)
        self.load(payload)
        runs = self.runs()
        self.assertEqual(len(runs), 2)
        self.assertEqual(len({len(r) for r in runs.values()}), 1)

    def test_archive_reads_only_the_document_and_rejects_unsafe_entries(self):
        doc = ndjson(
            header(), trajectory(), step(1, content=[{"type": "text", "text": "hello"}])
        )
        for name in ("../escape", "/absolute", "link", "blobs/sha256/00/" + "0" * 64):
            archive = io.BytesIO()
            with tarfile.open(mode="w", fileobj=archive) as target:
                for path, data in (("atif.jsonl", doc), (name, b"FAKE_BLOB")):
                    member = tarfile.TarInfo(path)
                    if name == "link" and path == name:
                        member.type = tarfile.SYMTYPE
                        member.linkname = "/dev/null"
                    member.size = len(data)
                    target.addfile(member, io.BytesIO(data))
            good = name.startswith("blobs/")
            self.load(archive.getvalue(), ok=good)
            self.assertEqual(len(self.runs()), int(good))
