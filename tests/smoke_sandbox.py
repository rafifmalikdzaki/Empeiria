"""Exercise the real pinned runtime. Requires prior permission to use local Docker."""

import os
import subprocess
import time
from unittest.mock import patch

from sandbox import catalog, isolation


def containers():
    return set(
        subprocess.check_output(
            [*isolation.DOCKER, "ps", "-aq", "--filter=label=io.empeiria.sandbox=1"],
            env=isolation.ENV,
            cwd="/",
            text=True,
            timeout=4,
        ).splitlines()
    )


def main():
    existing = containers()
    for case in catalog.CASES.values():
        if case.language != "python" or case.id == "scratch":
            continue
        first = isolation.evaluate(case, case.starter)
        last = isolation.evaluate(case, case.solution)
        assert first.process_exit == last.process_exit == 0
        assert not first.note and not last.note
        assert any(x.passed is False for x in first.checks) and all(
            x.passed for x in last.checks
        )
        print(
            case.id,
            sum(x.passed for x in first.checks),
            "to",
            len(last.checks),
            "of",
            len(last.checks),
            flush=True,
        )

    custom = catalog.CASES["scratch"]
    values = [
        {"input": "[1,2]", "expected": "[1,2]"},
        {"input": "true", "expected": "1"},
        {"input": '{"n":1,"v":null}', "expected": '{"v":null,"n":1}'},
    ]
    attempt = isolation.evaluate(custom, custom.starter, values)
    assert attempt.process_exit == 0 and [c.passed for c in attempt.checks] == [
        True,
        False,
        True,
    ]
    assert attempt.returns == ["[1,2]", "true", '{"n":1,"v":null}']
    print("Private inputs and typed returns verified.", flush=True)
    # A later call must not rewrite a previous observation through a shared list.
    accumulating = """
seen = {"items": []}

def solve(value):
    seen["items"].append(value)
    return seen
"""
    snapshots = ['{"items":[1]}', '{"items":[1,2]}']
    attempt = isolation.evaluate(
        custom,
        accumulating,
        [
            {"input": str(index), "expected": expected}
            for index, expected in enumerate(snapshots, 1)
        ],
    )
    assert attempt.returns == snapshots, attempt.returns
    assert all(c.passed for c in attempt.checks)
    print("Each mutable result captured at return time.", flush=True)
    case = catalog.CASES["exits"]
    sample = """
import os, socket

def solve(exits):
    assert os.getuid() == 65534
    assert os.statvfs("/").f_flag & os.ST_RDONLY
    assert [name for _, name in socket.if_nameindex()] == ["lo"]
    assert "EMPEIRIA_PRIVATE_TEST" not in os.environ
    assert not os.path.exists("/run/docker.sock")
    assert not os.path.exists("/.env")
    assert not os.path.exists("/work")
    return sum(x is not None and x != 0 for x in exits)
"""
    with patch.dict(os.environ, EMPEIRIA_PRIVATE_TEST="example-value"):
        result = isolation.evaluate(case, sample)
    assert result.process_exit == 0 and all(x.passed for x in result.checks)
    print("Isolation and independent verification passed.", flush=True)
    syntax = isolation.evaluate(case, "def solve(broken:\n")
    assert (
        syntax.process_exit == 1
        and "SyntaxError" in syntax.note
        and "line 1" in syntax.note
    )
    assert all(c.passed is False for c in syntax.checks)
    timeout = isolation.evaluate(
        case, "import time\ndef solve(x):\n    time.sleep(30)\n"
    )
    assert timeout.process_exit in (124, 137) and all(
        c.passed is None for c in timeout.checks
    )
    print("Syntax error and deadline verified.", flush=True)
    oversized = isolation.evaluate(case, "import os\nos.write(1, b'x' * 32768)\n")
    assert "output limit" in oversized.note and all(
        c.passed is None for c in oversized.checks
    )
    for _ in range(30):
        if not (containers() - existing):
            print("Output capped. No additional containers remain.")
            return
        time.sleep(0.1)
    raise AssertionError("Container cleanup incomplete")


if __name__ == "__main__":
    main()
