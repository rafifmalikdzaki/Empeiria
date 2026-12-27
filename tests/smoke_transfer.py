"""Test the full transfer writer and verifier with fake workers in a temporary directory."""

import contextlib
import io
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from adapters import offline
from faultbook import store
from faultbook.workbench import dispatch
from studies import audit, capture, patches, planted, transfer, transfer_run


def main():
    tasks = patches.rehearsal()
    manifest = {"review_minutes": 0, "policies": transfer.learn([])}
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        home = transfer_run._folder(base, create=True)
        capture.lock(home / "schedule.json", transfer.schedule(tasks))
        index = 0

        def fake_worker(root, question, worker, seed, limits):
            nonlocal index
            index += 1
            rid = f"fixture{index}"
            name = offline.PROFILES[worker]
            timed_out = index % 131 == 0
            code = 124 if timed_out else int(index % 67 == 0)
            text = "invalid" if index % 37 == 0 else "ABCD"
            with (
                capture._home(root),
                patch.dict(os.environ, HARNESS_VERSION="transfer-1"),
            ):
                store.write(
                    name,
                    rid,
                    "run_start",
                    capture="wrapper",
                    command=["fixture", question],
                )
                store.write(
                    name, rid, "message", capture="wrapper", role="final", text=text
                )
                store.write(
                    name,
                    rid,
                    "run_end",
                    "error" if code else "ok",
                    capture="wrapper",
                    exit_code=code,
                )
            return {
                "run_id": rid,
                "exit": code,
                "safe": True,
                "http": 200,
                "requests": 1,
                "input": limits["input"] if timed_out else 111,
                "output": limits["output"] if timed_out else 4,
                "estimated": timed_out,
                "seconds": 0,
                "timed_out": timed_out,
                "order": transfer.order(text) if not code else None,
            }

        with (
            patch.object(transfer_run, "open_once", return_value=(manifest, tasks)),
            patch.object(transfer_run, "sample", side_effect=fake_worker),
            patch.object(patches, "generate", side_effect=AssertionError("sealed")),
            patch.object(
                transfer_run, "fingerprint", side_effect=AssertionError("no model")
            ),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            result = transfer_run.run(base, planted.digest(manifest))
        if (
            result != audit.load(home / "completion.json")
            or index != 1296
            or result["verified_sample_count"] != index
            or result["attempts"] != 1080
            or result["estimated_timeouts"] != index // 131
        ):
            raise ValueError("fixture count or output mismatch")
        with capture._home(base):
            report = dispatch({"op": "studies"})["transfer"]
            if not report["complete"] or report["primary"] != result["primary"]:
                raise ValueError("desktop summary mismatch")
    print(
        "Rehearsal passed. 1,080 synthetic rows, 1,296 mock streams, no model or final material."
    )


if __name__ == "__main__":
    main()
