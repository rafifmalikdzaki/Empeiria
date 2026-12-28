#!/usr/bin/env python3
"""Empeiria analysis and review. Workers only need report_issue or mcp."""

import json
import subprocess
import sys

from faultbook.inputs import bounded_read, parse


def _parser():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for mode in ("report_issue", "mcp"):
        sub = commands.add_parser(mode)
        sub.add_argument("--agent", required=True)
        sub.add_argument("--run", required=True)
    commands.add_parser("request", help="workbench request on stdin")
    search = commands.add_parser(
        "project_search",
        help="find recorded events in one project's local full-text index",
    )
    search.add_argument("project")
    search.add_argument("query")
    search.add_argument("--run", help="session key from project_members")
    search.add_argument("--limit", type=int, default=12)
    teacher = commands.add_parser(
        "enable-teacher", help="use local GGUF weights with the offline teacher"
    )
    teacher.add_argument("path")
    teacher.add_argument("--cpu", action="store_true")
    commands.add_parser("disable-teacher", help="switch to the built-in evidence guide")
    ask = commands.add_parser("project_ask", help="ask a question about one project")
    ask.add_argument("project")
    ask.add_argument("question")
    ask.add_argument("--mode", choices=["guide", "model"], default="guide")
    commands.add_parser(
        "project-catalog", help="print the local A2UI catalog"
    ).add_argument("--example", action="store_true")
    layout = commands.add_parser(
        "project-view", help="save a read-only project section from A2UI on stdin"
    )
    layout.add_argument("project")
    layout.add_argument("title")
    commands.add_parser(
        "project-here",
        help="register the current Git checkout before its first recording",
    )
    commands.add_parser("projects", help="list local projects and their identifiers")
    commands.add_parser(
        "project", help="view a project overview and evidence graph"
    ).add_argument("project")
    commands.add_parser("project_members", help="list session assignments")
    commands.add_parser("project_create").add_argument("name")
    move = commands.add_parser(
        "project_move", help="move sessions or restore auto grouping"
    )
    move.add_argument("project")
    move.add_argument("version", type=int)
    move.add_argument("sessions", nargs="+")
    sandbox = commands.add_parser(
        "sandbox", help="list exercises or run a sandbox check"
    )
    sandbox.add_argument("case", nargs="?", help="exercise identifier")
    drafts = sandbox.add_mutually_exclusive_group()
    drafts.add_argument("--stdin", action="store_true", help="read a draft from stdin")
    drafts.add_argument(
        "--solution", action="store_true", help="check the bundled repair"
    )
    drafts.add_argument(
        "--spec",
        action="store_true",
        help="read scratchpad source and JSON test pairs from stdin",
    )
    sandbox.add_argument(
        "--worker-exit",
        choices=("0", "1", "unknown"),
        help="simulated worker exit for reports",
    )
    export = commands.add_parser(
        "export-atif", help="print an ATIF 2.0 projection to stdout"
    )
    export.add_argument("run_id")
    export.add_argument("--agent")
    for mode in (
        "inspect",
        "ask",
        "detect",
        "record",
        "review_prompt",
        "review",
        "save_label",
    ):
        sub = commands.add_parser(mode)
        sub.add_argument("run_id")
        sub.add_argument("--agent")
        if mode == "ask":
            sub.add_argument(
                "question", help="local search, including timeline or events 1-20"
            )
        if mode in ("detect", "record"):
            sub.add_argument(
                "--cross-run",
                action="store_true",
                help="compare error signatures with other local runs",
            )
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
    replay = commands.add_parser("replay")
    replay.add_argument("key")
    replay.add_argument("--at", help="recorded checkpoint event ID")
    replay.add_argument("--manifest")
    replay.add_argument("--sha256", help="independently approved manifest digest")
    commands.add_parser(
        "pin", help="display a restart descriptor without executing it"
    ).add_argument("manifest")
    commands.add_parser("prepare-lab")
    commands.add_parser(
        "report-fault", help="verify a linked task report"
    ).add_argument("task")
    trial = commands.add_parser(
        "trial", help="test the approved report check on an isolated branch"
    )
    trial.add_argument("group_id")
    trial.add_argument("--approved-by", required=True)
    commands.add_parser("rollback").add_argument("edit_id")
    return parser


def main():
    # Desktop invocations already carry a structured request on stdin.
    if sys.argv[1:] == ["request"]:
        from types import SimpleNamespace

        args = SimpleNamespace(command="request")
    else:
        parser = _parser()
        args = parser.parse_args()
    if args.command in ("mcp", "report_issue"):
        from detect import flags

    if args.command == "mcp":
        flags.serve(args.agent, args.run)
        return 0
    try:
        from faultbook.workbench import dispatch

        if args.command == "export-atif":
            from faultbook import exchange, runs

            sys.stdout.write(exchange.render(runs.read(args.run_id, args.agent)))
            return 0
        if args.command in {"enable-teacher", "disable-teacher"}:
            from teach import local

            result = (
                local.configure(args.path, args.cpu)
                if args.command == "enable-teacher"
                else local.configure()
            )
        elif args.command == "project-catalog":
            result = dispatch({"op": "project_catalog"})[
                "example" if args.example else "catalog"
            ]
        elif args.command == "project-view":
            from ledger.surfaces import MAX_BYTES

            result = dispatch(
                {
                    "op": "project_section",
                    "project": args.project,
                    "title": args.title,
                    "version": 0,
                    "document": sys.stdin.buffer.read(MAX_BYTES + 1).decode("utf-8"),
                }
            )
        elif args.command == "project-here":
            from ledger.projects import register_checkout

            result = register_checkout()
        elif args.command == "report_issue":
            result = flags.report(
                args.agent, args.run, parse(bounded_read(sys.stdin.buffer))
            )
        elif args.command == "sandbox":
            from sandbox.catalog import CASES

            if not args.case:
                if args.solution or args.stdin or args.worker_exit or args.spec:
                    parser.error("choose an exercise")
                result = dispatch({"op": "sandbox_cases", "scope": "sandbox"})
            else:
                case = CASES[args.case]
                draft = case.solution if args.solution else case.starter
                if args.stdin:
                    draft = sys.stdin.buffer.read(8193).decode("utf-8")
                req = {"scope": "sandbox", "case": case.id, "source": draft}
                if args.spec and case.id != "scratch":
                    raise ValueError("custom tests require the scratchpad")
                if case.id == "scratch":
                    from sandbox import scratch

                    if args.solution:
                        parser.error("the scratchpad has no bundled repair")
                    if args.spec:
                        raw = sys.stdin.buffer.read(65537)
                        req.update(scratch.load_spec(raw.decode("utf-8")))
                    else:
                        req["tests"] = scratch.from_pairs(
                            [list(p[1:]) for p in case.probes]
                        )
                if case.language == "json":
                    code = args.worker_exit or "0"
                    req.update(
                        op="sandbox_report",
                        exit_code=None if code == "unknown" else int(code),
                    )
                elif args.worker_exit:
                    parser.error("worker exit applies only to reports")
                else:
                    req.update(op="sandbox_python")
                result = dispatch(req)
        elif args.command == "pin":
            from diagnose import restart

            result = restart.pin(args.manifest)
        elif args.command == "replay" and any([args.at, args.manifest, args.sha256]):
            if not all([args.at, args.manifest, args.sha256]):
                parser.error("restart requires --at, --manifest and --sha256")
            from diagnose import restart

            result = restart.resume(args.key, args.at, args.manifest, args.sha256)
        elif args.command == "prepare-lab":
            result = [
                dispatch({"op": "prepare_case", "scope": "lab", "case": k})
                for k in dispatch({"op": "case_ids", "scope": "lab"})
            ]
        elif args.command in ("report-fault", "trial", "rollback"):
            from faultbook import runs
            from improve import trials

            if args.command == "report-fault":
                result = trials.record_invalid(runs.read(args.task, "task"))
            elif args.command == "trial":
                result = trials.execute(args.group_id, args.approved_by)
            else:
                result = trials.rollback(args.edit_id)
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
        if args.command == "sandbox" and args.case:
            return 2 if result["exit_code"] is None else result["exit_code"]
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RecursionError,
        OverflowError,
        subprocess.SubprocessError,
    ):
        print(
            "Empeiria could not process the request. Check the input and local ledger.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
