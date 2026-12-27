"""Run one exercise in a clean process. The caller records the actual exit."""

import json
import sys
from dataclasses import asdict

from faultbook.inputs import parse

from . import catalog, isolation, reports


def outcome(checks):
    if not checks or any(c is None for c in checks):
        return 2
    return 0 if all(c is True for c in checks) else 1


def main():
    req = parse(sys.stdin.buffer.read(65536))
    case = catalog.CASES[req["case"]]
    draft = req["source"]
    catalog.validate(draft)
    if case.language == "json":
        checks = reports.evaluate(case, draft, req["exit_code"])
        result = isolation.Result(checks, None)
    else:
        result = isolation.evaluate(case, draft, req.get("tests"))
    print(json.dumps(asdict(result), allow_nan=False))
    return outcome([item.passed for item in result.checks])
