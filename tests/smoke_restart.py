"""Optional Docker integration. No image downloads and no access to the user's ledger."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from diagnose import replay
from faultbook import runs, store
from ledger import labels, library
from tests.test_restart import fixture

WORKER = """#!/usr/local/bin/python3 -I
import json
import sys

job = json.load(sys.stdin)
if set(job) != {"state", "input"} or job["input"]["operation"] != "sum":
    sys.exit(2)
state = job["state"]
total = state["offset"]
for item in job["input"]["items"]:
    total += item
print(json.dumps({"sum": total}))
"""


def docker(*args):
    return subprocess.run(
        ["docker", *args], check=True, timeout=30, capture_output=True, text=True
    ).stdout.strip()


def main():
    cli = Path(__file__).resolve().parents[1] / "empeiria.py"
    with (
        tempfile.TemporaryDirectory() as temp,
        patch.dict(os.environ, FAULT_LEDGER_HOME=temp),
    ):
        base = Path(temp)
        app = base / "empeiria"
        app.mkdir()
        entry = app / "restart"
        entry.write_text(WORKER)
        entry.chmod(0o755)
        origin = replay.resolve_image()
        container = docker("create", "--pull=never", "--network=none", origin)
        try:
            docker("cp", str(app), container + ":/opt/")
            image = docker("commit", container)
        finally:
            docker("rm", container)
        try:
            config = fixture()
            config["image"] = image
            config["interpreter"] = docker(
                "run",
                "--rm",
                "--pull=never",
                "--network=none",
                "--read-only",
                "--user=65534:65534",
                image,
                "python3",
                "--version",
            )
            path = base / "input.json"
            path.write_text(json.dumps(config))
            path.chmod(0o600)

            def request(*args):
                return json.loads(
                    subprocess.check_output(
                        [sys.executable, "-B", str(cli), *args], text=True, timeout=90
                    )
                )

            pin = request("pin", str(path))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            assert pin["manifest_sha256"] == digest
            start = store.event("sample", "one", "run_start", data={"checkpoint": pin})
            store.append(start)
            store.write("sample", "one", "check", "error", text="sum changed")
            store.write("sample", "one", "run_end", "error", exit_code=1)
            run = runs.read("one")
            row = labels.fault(
                run,
                "draft",
                labels.evidence(run, [run.rows[1]["event_id"]]),
                "changed result",
                "verification",
                None,
                ["example"],
            )
            key = library.record(run, row)["fault_id"]
            args = [
                "replay",
                key,
                "--at",
                start["event_id"],
                "--manifest",
                str(path),
                "--sha256",
            ]
            assert not request(*args, "f" * 64)["supported"]
            result = request(*args, digest)
            assert result["supported"] and len(result["trials"]) == 9
            assert result["status"] == "reproduced"
            assert all(t["process_exit"] == 0 for t in result["trials"])
            assert all(
                t["exit_code"] == int(t["phase"] == "after") for t in result["trials"]
            )
            assert request("replay", key) == result
            print(
                "9 offline restarts. Before 3/3, after 0/3, fixed 3/3. Changed digest rejected."
            )
        finally:
            docker("image", "rm", image)


if __name__ == "__main__":
    main()
