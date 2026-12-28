"""Render the completed transfer receipt as Markdown without reopening its projects."""

import argparse
import json
import os
import sys
import uuid
from pathlib import Path

from faultbook import store
from faultbook.transfer_report import ARMS, COMPARISON_FILE, MAX_COMPARISON
from faultbook.workbench import _report

NAMES = {
    "baseline": "Unchanged",
    "reported": "Reported only",
    "full": "Full ledger",
    "evidence_free": "Syntax only",
    "extra_sampling": "Extra sampling",
}
RULES = {
    "failed": "failed checks",
    "stale": "stale passes",
    "weakened": "weakened tests",
}


def _points(n):
    return "0.0" if abs(n) < 0.0005 else f"{100 * n:+.1f}"


def _effect(pair):
    lo, hi = pair["interval"]
    return f"{_points(pair['estimate'])} pp | {_points(lo)} to {_points(hi)}"


def _passed(row):
    return f"{row['passed']}/{row['n']}"


def render(record):
    if not record["complete"]:
        raise ValueError("no complete result")
    overall = record["overall"]
    groups = [
        ("C (held out)", record["by_worker"]["C"]),
        ("A", record["by_worker"]["A"]),
        ("B", record["by_worker"]["B"]),
        ("All", overall),
    ]
    lines = [
        "## Full ledger compared with reported only",
        "",
        record["verdict"],
        "",
        (
            f"{record['projects']} generated projects, {record['attempts']:,} attempts and {record['verified_sample_count']:,} verified worker runs. "
            "The predeclared comparison is worker C. Differences and 95% intervals are in percentage points. "
            "Intervals resample whole projects in 10,000 paired draws."
        ),
        "",
        "| Worker | Full ledger | Reported only | Difference | 95% interval |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for worker, group in groups:
        lines.append(
            f"| {worker} | {_passed(group['full'])} | {_passed(group['reported'])} | {_effect(group['full_vs_reported'])} |"
        )

    lines.extend(
        [
            "",
            "## All policies compared with unchanged",
            "",
            "Recovered passes and lost passes count matched attempts. Repeats count selections with at least one failed, stale or weakened check per 100 attempts. A stale flag can remain on a correct selection after a fresh check.",
            "",
            "| Worker | Policy | Passed | Success | Change | 95% interval | Recovered | Lost | Repeats / 100 |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for worker, group in groups:
        base = group["baseline"]["passed"]
        for arm in ARMS:
            row = group[arm]
            lost = row["breakages"]
            gained = row["passed"] - base + lost
            changes = (
                f"{_effect(row['vs_baseline'])} | {gained} | {lost}"
                if arm != "baseline"
                else "— | — | — | —"
            )
            lines.append(
                f"| {worker} | {NAMES[arm]} | {_passed(row)} | {100 * row['success']:.1f}% | {changes} | {row['recurrences_per_100']:.1f} |"
            )

    lines.extend(
        [
            "",
            "## Resources and failures",
            "",
            "Invalid attempts include timeouts. The two columns can overlap. Input and output totals include any timeout reservations. Times sum observed attempt durations.",
            "",
            "| Worker | Policy | Invalid | Timeouts | Input tokens | Output tokens | Seconds |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for worker, group in groups:
        for arm in ARMS:
            row = group[arm]
            lines.append(
                f"| {worker} | {NAMES[arm]} | {row['invalid']} | {row['timeouts']} | {row['input']:,} | {row['output']:,} | {row['seconds']:,.1f} |"
            )
    totals = {
        key: sum(overall[arm][key] for arm in ARMS)
        for key in (
            "seconds",
            "input",
            "output",
            "safety_failures",
            "cost",
            "timeouts",
            "invalid",
        )
    }
    tokens = totals["input"] + totals["output"]
    lines.extend(
        [
            "",
            (
                f"Total use was {tokens:,} tokens ({totals['input']:,} input and {totals['output']:,} output) and {totals['seconds']:,.1f} seconds. "
                f"The evaluator counted {totals['invalid']} invalid attempts, {totals['timeouts']} attempts with a timeout and {totals['safety_failures']} safety failures. "
                f"It reserved the full token ceiling for {record['estimated_timeouts']} timed-out worker runs. "
                f"Remote charges were ${totals['cost']:.2f}. Recorded task adjudication took {record['review_minutes']:g} minutes."
            ),
            "",
            "## Development decisions",
            "",
        ]
    )
    for arm in ("reported", "full"):
        rejected = {
            change["check"]: change["reason"] for change in record["rejected"][arm]
        }
        active = ", ".join(name for key, name in RULES.items() if key not in rejected)
        lines.append(
            f"- **{NAMES[arm]}** screened for {active or 'no additional faults'}."
        )
        for key, reason in rejected.items():
            lines.append(
                f"  - Rejected {RULES[key]} because {reason} supported this change."
            )
    return "\n".join(lines) + "\n"


def _save(record, target):
    """Publish one complete aggregate to a different ledger, never replacing a file."""
    if not target.is_absolute() or record.get("final") is not True:
        raise ValueError("expected a completed comparison and an absolute target")
    data = (json.dumps(record, allow_nan=False, sort_keys=True) + "\n").encode()
    if len(data) > MAX_COMPARISON:
        raise ValueError("unexpected comparison size")
    with (
        store.directory(area="study") as source,
        store.directory(area="study", base=target) as folder,
    ):
        if os.path.sameopenfile(source, folder) or os.fstat(folder).st_mode & 0o077:
            raise ValueError("use a different private study directory")
        tmp = f".transfer-{uuid.uuid4().hex}"
        fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=folder)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(tmp, COMPARISON_FILE, src_dir_fd=folder, dst_dir_fd=folder)
        finally:
            os.unlink(tmp, dir_fd=folder)
        os.fsync(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--expected-sha256",
        help="check the approved freeze digest before displaying results",
    )
    parser.add_argument(
        "--save-comparison",
        type=Path,
        metavar="TARGET_LEDGER",
        help="save only checked aggregates in another private ledger with an existing study directory",
    )
    args = parser.parse_args()
    if args.save_comparison is not None:
        if not args.expected_sha256:
            parser.error("--save-comparison requires --expected-sha256")
        try:
            record = _report(
                "transfer", expected_sha256=args.expected_sha256, for_export=True
            )
            _save(record, args.save_comparison)
        except (ValueError, OSError):
            print(
                "Could not save comparison. Check the approval, source and destination. Existing files are preserved.",
                file=sys.stderr,
            )
            return 2
        print("Saved a separate transfer comparison.")
        return 0
    try:
        record = _report("transfer", expected_sha256=args.expected_sha256)
        text = render(record)
    except (ValueError, OSError):
        print("No matching complete transfer receipt is available.", file=sys.stderr)
        return 2
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
