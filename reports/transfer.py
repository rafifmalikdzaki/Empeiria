"""Render an aggregate transfer report or chart without reopening any project."""

import argparse
import json
import math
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


def _groups(record):
    if not record["complete"]:
        raise ValueError("no complete result")
    return [
        ("C (held out)", record["by_worker"]["C"]),
        ("A", record["by_worker"]["A"]),
        ("B", record["by_worker"]["B"]),
        ("All", record["overall"]),
    ]


def chart(record):
    """Use fixed labels and checked numbers only. All rows share a zero and scale."""
    groups = _groups(record)
    pairs = [scores["full_vs_reported"] for _, scores in groups]
    limit = max(abs(v) for p in pairs for v in (p["estimate"], *p["interval"]))
    span = max(1, math.ceil(10 * limit)) * 10
    ink, quiet, green = "#192522", "#50645d", "#125e50"
    svg = [
        (
            '<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="364" '
            'viewBox="0 0 1060 364" role="img" aria-labelledby="title desc" '
            f'font-family="system-ui, sans-serif" fill="{ink}">'
        ),
        '<title id="title">Full ledger vs reported only</title>',
        (
            '<desc id="desc">Patch selection success on twelve generated projects. '
            "Points are paired differences in percentage points. Lines show 95% "
            "project bootstrap intervals. The first row is the primary comparison.</desc>"
        ),
        '<rect x="1" y="1" width="1058" height="362" rx="14" fill="white" stroke="#dce5e1"/>',
        '<rect x="14" y="103" width="1032" height="52" rx="6" fill="#eaf5f0"/>',
    ]

    def label(x, y, text, *, anchor="start", fill=quiet, size=15, weight=400):
        svg.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}">{text}</text>'
        )

    label(30, 39, "Full ledger vs reported only", fill=ink, size=23, weight=650)
    label(1030, 37, "Patch selection on 12 generated projects", anchor="end")
    label(30, 86, "Worker")
    label(234, 86, "Full", anchor="end")
    label(347, 86, "Reported", anchor="end")
    label(814, 86, "Change", anchor="end")
    label(1030, 86, "95% interval", anchor="end")
    label(566, 70, "Difference in percentage points", anchor="middle", size=14)
    for i in (-1, 0, 1):
        x = 566 + i * 163
        label(x, 93, f"{span * i:+d}" if i else "0", anchor="middle", size=14)
        color = "#dbe5e1" if i else "#829e95"
        svg.append(f'<path d="M{x} 103V309" stroke="{color}"/>')
    for i, (name, scores) in enumerate(groups):
        y = 129 + i * 51
        color = ink if i else green
        pair = scores["full_vs_reported"]
        diff = pair["estimate"]
        lo, hi = pair["interval"]
        label(
            30,
            y + 5,
            "All workers" if i == 3 else f"Worker {name}",
            fill=color,
            weight=600,
        )
        label(234, y + 5, _passed(scores["full"]), anchor="end", fill=color)
        label(347, y + 5, _passed(scores["reported"]), anchor="end", fill=color)
        label(814, y + 5, _points(diff), anchor="end", fill=color, weight=650)
        label(1030, y + 5, f"{_points(lo)} to {_points(hi)}", anchor="end")
        left, point, right = (566 + 16300 * v / span for v in (lo, diff, hi))
        svg.append(
            f'<path d="M{left:.2f} {y}H{right:.2f}M{left:.2f} {y - 6}v12M{right:.2f} {y - 6}v12" '
            f'stroke="{green}" stroke-width="2" fill="none"/>'
            f'<circle cx="{point:.2f}" cy="{y}" r="6" fill="{green}" stroke="white"/>'
        )
    label(
        30,
        338,
        "Positive differences favor the full ledger. Worker C is the primary comparison.",
    )
    label(1030, 338, "10,000 project resamples", anchor="end", size=14)
    return "\n".join([*svg, "</svg>", ""])


def render(record):
    groups = _groups(record)
    overall = record["overall"]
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
    output = parser.add_mutually_exclusive_group()
    output.add_argument(
        "--chart",
        action="store_true",
        help="print the paired success differences as a standalone SVG",
    )
    output.add_argument(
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
        text = chart(record) if args.chart else render(record)
    except (ValueError, OSError):
        print("No matching complete transfer receipt is available.", file=sys.stderr)
        return 2
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
