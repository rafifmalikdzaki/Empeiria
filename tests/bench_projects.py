"""Measure project reads on generated data. No user recordings or model calls."""

import argparse
import hashlib
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from faultbook import store
from faultbook.workbench import dispatch
from teach import local

QUESTIONS = [
    "Explain the index warning",
    "What did the worker leave out?",
    "Did the checks pass?",
    "What about the violet canary?",
    "Was the process exit recorded?",
]


def seed(number, length):
    for i in range(number):
        rows = [
            (
                "run_start",
                "unknown",
                {"project": "Census", "command": ["worker", "Review", str(i)]},
            )
        ]
        for j in range(length - 7):
            message = f"Read table {i:04}-{j:04} from a local fixture. " + (
                "row data " * 12
            )
            if i == number // 2 and j == 5:
                message = "The violet canary did not include the last customer."
            rows.append(("output", "unknown", {"text": message}))
        rows.extend(
            [
                (
                    "output",
                    "unknown",
                    {
                        "stream": "stderr",
                        "text": "WARN Local index unavailable, reading source files",
                    },
                ),
                ("check", "error", {"name": "row count", "text": "missing header"}),
                (
                    "file_change",
                    "unknown",
                    {"path": "etl/columns.py", "decision": "Preserve the header row"},
                ),
                ("check", "ok", {"name": "row count", "text": "matches"}),
                (
                    "message",
                    "unknown",
                    {"role": "final", "text": "The totals now agree."},
                ),
                ("run_end", "ok", {"exit_code": 0}),
            ]
        )
        record(f"sample{i}", rows, i * length)


def record(sid, rows, offset):
    path = Path(os.environ["FAULT_LEDGER_HOME"]) / "events"
    path.mkdir(exist_ok=True, mode=0o700)
    name = path / store.filename("reader", sid)
    with name.open("ab") as stream:
        name.chmod(0o600)
        for index, (kind, status, fields) in enumerate(rows):
            event = store.event(
                "reader",
                sid,
                kind,
                status,
                "event",
                data=fields,
                when=1798380000 + offset + index,
            )
            event["event_id"] = hashlib.sha256(
                f"{sid}.{index}.{offset}".encode()
            ).hexdigest()[:32]
            stream.write((json.dumps(event) + "\n").encode())


def timed(op, **values):
    start = time.perf_counter()
    raw = subprocess.check_output(
        [sys.executable, "-B", "empeiria.py", "request"],
        input=json.dumps({"op": op, **values}).encode(),
        timeout=180,
    )
    elapsed = (time.perf_counter() - start) * 1000
    return round(elapsed, 1), json.loads(raw), len(raw)


def bench(n, length, reps):
    seed(n, length)
    listing, index, _ = timed("projects")
    key = index["projects"][0]["id"]
    cold, view, size = timed("project", project=key)
    assert view["stats"]["events"] == n * length
    opened = [timed("project", project=key)[0] for _ in range(reps)]
    outlines = []
    for _ in range(reps):
        elapsed, outline, outline_size = timed("project", project=key, outline=True)
        assert outline["stats"] == view["stats"]
        outlines.append(elapsed)
    lookup = []
    if Path("ledger/page_index.py").is_file():
        for _ in range(reps):
            elapsed, result, _ = timed(
                "project_search", project=key, query="violet canary"
            )
            assert len(result["matches"]) == 1
            assert "violet canary" in result["matches"][0]["excerpt"]
            lookup.append(elapsed)
    content_sizes = []
    latency = []
    prompts = []
    hit = False
    for question in QUESTIONS:
        values = {"project": key, "question": question}
        elapsed, answer, _ = timed("project_ask", **values)
        latency.append(elapsed)
        if "violet" in question:
            hit = any(
                e["id"] in answer["refs"] and "violet canary" in e["summary"]
                for e in view["evidence"]
            )
        with patch.object(local, "answer", return_value=None) as fake:
            dispatch({"op": "project_ask", **values, "mode": "model"})
            if fake.called:
                args = fake.call_args.args
                prompts.append(len(json.dumps(args, ensure_ascii=False).encode()))
                # Same JSON content field as the offline teacher at both revisions.
                fields = ("question", "previous_questions", "observation", "sources")
                assert len(args) == len(fields)
                content = json.dumps(dict(zip(fields, args)), ensure_ascii=False)
                content_sizes.append(len(content.encode("utf-8")))
    assert len(prompts) == len(QUESTIONS), "compare the same number of questions"
    index_dir = Path(os.environ["FAULT_LEDGER_HOME"]) / "index"
    index_bytes = sum(p.stat().st_size for p in index_dir.glob("*.sqlite"))
    record(
        "sample0",
        [("output", "unknown", {"text": "WARN Additional diagnostic"})],
        n * length + 1,
    )
    update, new, _ = timed("project", project=key)
    assert new["stats"]["events"] == n * length + 1
    assert new["stats"]["warnings"] == n + 1
    edits = []
    for i in range(reps):
        record(
            f"sample{i % n}",
            [("output", "unknown", {"text": f"WARN Updated row {i}"})],
            n * length + i + 2,
        )
        elapsed, changed, _ = timed("project", project=key, outline=True)
        assert changed["stats"]["events"] == n * length + i + 2
        assert changed["stats"]["warnings"] == n + i + 2
        edits.append(elapsed)
    return {
        "sessions": n,
        "events": n * length,
        "repeats": reps,
        "list_ms": listing,
        "first_open_ms": cold,
        "reopen_ms": opened,
        "median_reopen_ms": statistics.median(opened),
        "ask_ms": latency,
        "median_ask_ms": statistics.median(latency),
        "one_change_ms": update,
        "detail_bytes": size,
        "outline_bytes": outline_size,
        "index_bytes": index_bytes,
        "outline_ms": outlines,
        "median_outline_ms": statistics.median(outlines),
        "indexed_lookup_ms": lookup,
        "changed_outline_ms": edits,
        "median_changed_outline_ms": statistics.median(edits),
        "teacher_content_bytes": sum(content_sizes),
        "per_question_content_bytes": content_sizes,
        "question_input_bytes": prompts,
        "canary_cited": hit,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", type=int, default=48)
    parser.add_argument("--events", type=int, default=64)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.sessions < 1 or args.events < 14 or args.repeats < 1:
        parser.error(
            "at least one session, fourteen events and one repeat are required"
        )
    with (
        tempfile.TemporaryDirectory() as home,
        patch.dict(os.environ, FAULT_LEDGER_HOME=home),
    ):
        os.environ.pop("FAULT_RUN_ID", None)
        print(json.dumps(bench(args.sessions, args.events, args.repeats), indent=2))


if __name__ == "__main__":
    main()
