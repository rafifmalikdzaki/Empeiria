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
    args = parser.parse_args()
    if args.command == "mcp":
        flags.serve(args.agent, args.run)
        return 0
    try:
        result = flags.report(
            args.agent, args.run, parse(bounded_read(sys.stdin.buffer))
        )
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
