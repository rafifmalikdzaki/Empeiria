"""Generate a local, deliberately failing wrapper example with no user-supplied command."""

import os
import re
import subprocess
import sys
from pathlib import Path

from . import runs

_AGENT = "sample-check"
_EXAMPLE = """import os, sys
print(os.environ["FAULT_RUN_ID"], flush=True)
expected, rows = 8, list(range(7))
if len(rows) != expected:
    print(f"WARN Expected {expected} rows, found {len(rows)}", file=sys.stderr)
    raise SystemExit(3)
"""
_RUNNER = """import sys
sys.path.insert(0,sys.argv[1])
from faultbook import capture, sample
sys.exit(capture.run(sample._AGENT, [sys.executable,"-I","-B","-c",sample._EXAMPLE]))
"""


def record():
    env = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "LANG": "C.UTF-8"}
    if "FAULT_LEDGER_HOME" in os.environ:
        location = os.environ["FAULT_LEDGER_HOME"]
        if not location:
            raise ValueError("missing ledger")
        env["FAULT_LEDGER_HOME"] = str(Path(location).absolute())
    process = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            _RUNNER,
            str(Path(__file__).absolute().parents[1]),
        ],
        cwd="/",
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=12,
        check=False,
    )
    rid = process.stdout.decode("ascii").strip()
    if process.returncode != 3 or not re.fullmatch("[a-f0-9]{32}", rid):
        raise OSError("sample failed to start")
    result = runs.read(rid, _AGENT)
    if result.exit_code != 3 or result.incomplete:
        raise OSError("incomplete capture")
    return {"agent": _AGENT, "run_id": rid}
