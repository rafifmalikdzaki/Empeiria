"""Compare runtime token counts on the same five generated questions.

Collect in each source revision, then measure both with the same current
runtime and weights. Only the explicit measure command starts a local model.
"""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from contextlib import contextmanager
from unittest.mock import patch

from faultbook.workbench import dispatch
from teach import local
from tests.bench_projects import QUESTIONS, seed


def template():
    data = json.dumps([local._PROMPT, local._SCHEMA]).encode()
    return hashlib.sha256(data).hexdigest()


@contextmanager
def isolated():
    with (
        tempfile.TemporaryDirectory() as home,
        patch.dict(os.environ, FAULT_LEDGER_HOME=home),
    ):
        os.environ.pop("FAULT_RUN_ID", None)
        yield


def collect():
    with isolated():
        seed(48, 64)
        key = dispatch({"op": "projects"})["projects"][0]["id"]
        inputs = []
        for question in QUESTIONS:
            with patch.object(local, "answer", return_value=None) as call:
                dispatch(
                    {
                        "op": "project_ask",
                        "project": key,
                        "question": question,
                        "mode": "model",
                    }
                )
            call.assert_called_once()
            inputs.append(list(call.call_args.args))
    return {"template": template(), "inputs": inputs}


def measure(samples, weights):
    inputs = samples.get("inputs")
    if (
        samples.get("template") != template()
        or not isinstance(inputs, list)
        or len(inputs) != len(QUESTIONS)
        or any(
            not isinstance(args, list)
            or len(args) != 4
            or args[0] != question
            or args[1] != []
            or not isinstance(args[2], str)
            or not isinstance(args[3], list)
            for args, question in zip(inputs, QUESTIONS)
        )
    ):
        raise ValueError("expected a matching five-question sample")
    rows = []
    with isolated():
        local.configure(weights)
        for args in inputs:
            _, counts = local.answer(*args)
            if counts is None:
                raise ValueError("this runtime did not supply token counts")
            rows.append(counts)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("collect", help="write synthetic inputs to stdout")
    run = commands.add_parser("measure", help="read your collected sample from stdin")
    run.add_argument("weights", help="absolute path to trusted local GGUF weights")
    args = parser.parse_args()
    if args.command == "collect":
        result = collect()
    else:
        sample = sys.stdin.buffer.read(32769)
        if len(sample) > 32768:
            parser.error("sample too large")
        result = measure(json.loads(sample), args.weights)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
