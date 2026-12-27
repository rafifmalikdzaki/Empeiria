#!/usr/bin/env python3
"""Empeiria analysis and review. Workers only need report_issue or mcp."""

import argparse
import json
import sys

from detect import flags
from faultbook.inputs import bounded_read, parse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for mode in ("report_issue", "mcp"):
        sub = commands.add_parser(mode)
        sub.add_argument("--agent", required=True)
        sub.add_argument("--run", required=True)
    commands.add_parser("request", help="workbench request on stdin")
    for mode in (
        "inspect",
        "detect",
        "record",
        "review_prompt",
        "review",
        "save_label",
    ):
        sub = commands.add_parser(mode)
        sub.add_argument("run_id")
        sub.add_argument("--agent")
        if mode == "save_label":
            sub.add_argument("--who", required=True)
    for mode in ("weekly", "rebuild", "studies", "suggestions", "edits"):
        commands.add_parser(mode)
    commands.add_parser("search").add_argument("query", nargs="?", default="")
    for mode in ("score", "labels", "compare"):
        sub = commands.add_parser(mode)
        sub.add_argument("who")
        if mode == "compare":
            sub.add_argument("other")
    commands.add_parser("replay").add_argument("key")
    commands.add_parser("prepare-lab")
    args = parser.parse_args()
    if args.command == "mcp":
        flags.serve(args.agent, args.run)
        return 0
    try:
        from faultbook.workbench import dispatch

        if args.command == "report_issue":
            result = flags.report(
                args.agent, args.run, parse(bounded_read(sys.stdin.buffer))
            )
        elif args.command == "prepare-lab":
            from diagnose.examples import CASES

            result = [
                dispatch({"op": "prepare_case", "scope": "lab", "case": k})
                for k in CASES
            ]
        else:
            req = dict(vars(args))
            req["op"] = req.pop("command")
            if args.command == "request":
                req = parse(bounded_read(sys.stdin.buffer))
            elif args.command == "review":
                req["response"] = bounded_read(sys.stdin.buffer)
            elif args.command == "save_label":
                req = {**parse(bounded_read(sys.stdin.buffer)), **req}
            result = dispatch(req)
        print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError):
        print(
            "Empeiria could not process the request. Check the input and local ledger.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
