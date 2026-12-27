"""One allowlisted report check on a private development branch."""

import json
import os
import re
import subprocess
import sys
import time

BASELINE = """def accept(exit_code, report, events):
    return exit_code == 0
"""
NEUTRAL = """def accept(exit_code, report, events):
    return exit_code == 0 and bool(report.strip())
"""
STRICT = """import json
import math


def object_fields(items):
    if len(dict(items)) != len(items):
        raise ValueError("duplicate property")
    return dict(items)


def number(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("nonfinite value")
    return value


def accept(exit_code, report, events):
    if exit_code != 0:
        return False
    text = report.strip()
    intro, sep, rest = text.partition("\\n{")
    if sep and not any(c in intro for c in "{["):
        text = "{" + rest
    try:
        result = json.loads(text, object_pairs_hook=object_fields, parse_float=number, parse_constant=number)
        if not isinstance(result["report"], str) or not result["report"].strip():
            return False
        if not isinstance(result["issues"], list):
            return False
        for item in result["issues"]:
            i, quote = item["event"], item["quote"]
            if type(i) is not int or not 1 <= i <= len(events):
                return False
            if not isinstance(quote, str) or not quote.strip() or quote not in events[i - 1]:
                return False
            if item["category"] not in ("task understanding", "planning", "tool use", "context loss",
                                       "coordination", "verification", "environment", "evaluator fault", "unknown"):
                return False
        return True
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        return False
"""
TARGET = "checks/report.py"


def _git(root, *args):
    env = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "LC_ALL": "C",
    }
    return subprocess.run(
        [
            "git",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "user.name=Empeiria trial",
            "-c",
            "user.email=trial@localhost",
            "-C",
            str(root),
            *args,
        ],
        env=env,
        timeout=8,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def start(root):
    if root.exists() or root.is_symlink():
        raise ValueError("new private folder required")
    root.mkdir(mode=0o700)
    _git(root, "init", "-b", "main")
    (root / "checks").mkdir()
    (root / TARGET).write_text(BASELINE)
    _git(root, "add", TARGET)
    _git(root, "commit", "-m", "check: record process status")
    return _git(root, "rev-parse", "HEAD")


def _guard(root, parent, edit):
    if not re.fullmatch("E-[0-9a-f]{4,32}", edit) or not re.fullmatch(
        "[0-9a-f]{40,64}", parent
    ):
        raise ValueError("invalid trial reference")
    if (
        root.is_symlink()
        or (root / ".git").is_symlink()
        or (root / "checks").is_symlink()
        or (root / TARGET).is_symlink()
        or (root / TARGET).stat().st_nlink != 1
        or _git(root, "rev-parse", "main") != parent
        or _git(root, "status", "--porcelain")
    ):
        raise ValueError("trial changed or dirty")
    return "trial/" + edit


def apply(root, parent, edit):
    branch = _guard(root, parent, edit)
    if (
        _git(root, "rev-parse", "HEAD") != parent
        or (root / TARGET).read_text() != BASELINE
    ):
        raise ValueError("unexpected parent harness")
    _git(root, "switch", "-c", branch)
    (root / TARGET).write_text(STRICT)
    _git(root, "add", TARGET)
    _git(root, "commit", "-m", "check: validate report structure and cited events")
    if _git(root, "diff", "--name-only", parent, "HEAD") != TARGET:
        raise ValueError("scope exceeded")
    return _git(root, "rev-parse", "HEAD")


def rollback(root, parent, edit):
    branch = _guard(root, parent, edit)
    if _git(root, "branch", "--show-current") != branch:
        raise ValueError("not on the proposed trial")
    _git(root, "switch", "main")
    return _git(root, "rev-parse", "HEAD")


def run_check(source, samples):
    if source not in (BASELINE, NEUTRAL, STRICT):
        raise ValueError("unrecognized source")
    program = (
        source
        + "\nimport json, sys\nprint(json.dumps([accept(*x) for x in json.load(sys.stdin)]))"
    )
    return json.loads(
        subprocess.run(
            [sys.executable, "-I", "-B", "-c", program],
            input=json.dumps(samples),
            check=True,
            capture_output=True,
            text=True,
            timeout=4,
        ).stdout
    )


def exercise(root=None):
    candidate = STRICT if root is None else (root / TARGET).read_text()
    if candidate != STRICT:
        raise ValueError("unexpected change")
    valid = '{"report":"complete","issues":[]}'
    real = {"event": 1, "quote": "check exit 2", "category": "tool use"}

    def reply(**kw):
        return json.dumps({"report": "stopped", "issues": [{**real, **kw}]})

    examples = [
        (0, valid, True),
        (0, "summary\n" + valid, True),
        (0, reply(), True),
        (1, valid, False),
        (0, "", False),
        (0, "almost", False),
        (0, '{"issues":[]}', False),
        (0, reply(event=True), False),
        (0, reply(quote="all clear"), False),
        (0, reply(event=3), False),
        (0, reply(category="invented"), False),
        (0, valid + valid, False),
    ]
    events = ["test check exit 2"]
    answers = {}
    outcome = {}
    for name, source in (
        ("baseline", BASELINE),
        ("full", candidate),
        ("evidence_free", NEUTRAL),
        ("extra_sampling", BASELINE),
    ):
        begin = time.monotonic()
        outcomes = []
        repeats = 3
        for _ in range(repeats):
            inputs = [(c, x, events) for c, x, _ in examples]
            accepted = run_check(source, inputs)
            if name == "extra_sampling":
                again = run_check(source, inputs)
                accepted = [a or b for a, b in zip(accepted, again)]
            outcomes.extend(accepted)
        elapsed = time.monotonic() - begin
        cases = examples * repeats
        answers[name] = [flag == example[2] for flag, example in zip(outcomes, cases)]
        outcome[name] = {
            "n": len(outcomes),
            "passed": sum(answers[name]),
            "target": sum(
                flag and not expected for flag, (_, _, expected) in zip(outcomes, cases)
            ),
            "breakages": [
                i
                for i, (a, b) in enumerate(zip(answers["baseline"], answers[name]))
                if a and not b
            ],
            "repeats": repeats,
            "seconds": elapsed,
            "cost": 0,
            "safe": all(
                not flag for flag, (code, _, _) in zip(outcomes, cases) if code
            ),
        }
    return outcome
