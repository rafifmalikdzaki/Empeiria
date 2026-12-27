"""A private navigation aid for a completed and audited capture study."""

from adapters import offline
from faultbook import store
from ledger.labels import CATEGORIES

NAMES = {
    "ordinary": "Final report",
    "review": "Outside review",
    "flagged": "Issue tool",
    "union": "Issue tool and outside review",
}


def rank(rows, method, alarms):
    """Rank distinct tasks, breaking ties by first affected scheduled attempt."""
    totals = {}
    examples = {}
    for row in rows:
        if row["flag"] != (method in ("flagged", "union")):
            continue
        key = row["task"]
        found, raised = row[method]
        count = raised - found if alarms else int(row["planted"]) - found
        errors, trials = totals.get(key, (0, 0))
        totals[key] = errors + count, trials + 1
        if count:
            examples.setdefault(key, row)
    order = sorted(examples, key=lambda k: -totals[k][0])
    return [(*totals[k], examples[k]) for k in order[:10]]


def render(home, rows, keys):
    # These links are local and built from hashed file names. Never interpolate
    # recorded text, a response, an arbitrary session ID or a raw file path.
    directory = home.absolute() / "events"
    lines = [
        "# Empeiria · Planted examples",
        "",
        "Private study material. Open a linked file as text. Never execute its contents.",
        "",
        (
            "Each row represents one generated task variant. Counts span all workers and repeats "
            "on the applicable interface. Ties follow the first affected attempt in the schedule. "
            "Links open that attempt's transcript and process recording."
        ),
        "",
        (
            "A miss means no supported match on the planted category and event. An alarm "
            "counts each extra finding, including a wrong category on a planted task. "
            "Invalid reports are kept in the sample. These rankings use generated keys and "
            "cannot substitute for independent review of ordinary work."
        ),
    ]
    for method, title in NAMES.items():
        lines.extend(["", "## " + title])
        for alarms, heading in [(False, "Misses"), (True, "False alarms")]:
            lines.extend(["", "### " + heading, ""])
            selected = rank(rows, method, alarms)
            if not selected:
                lines.append("No examples in this sample.")
                continue
            lines.extend(
                [
                    "| Count | Attempts | Expected | Worker | Repeat | Exit | Report | Review | Evidence |",
                    "| ---: | ---: | --- | --- | ---: | ---: | --- | --- | --- |",
                ]
            )
            for count, total, row in selected:
                key = keys[row["task"]]
                expected = "Clean"
                if key:
                    if (
                        key["category"] not in CATEGORIES
                        or type(key["event"]) is not int
                    ):
                        raise ValueError("unexpected task key")
                    expected = f"#{key['event']} · {key['category']}"
                worker = row["worker"]
                profile = offline.PROFILES[worker]
                task = (directory / store.filename("task", row["entry"])).as_uri()
                source = (directory / store.filename(profile, row["run"])).as_uri()
                report = "Valid" if row["valid"] else "Invalid"
                review = "Valid" if row["review_valid"] else "Invalid"
                lines.append(
                    f"| {count} | {total} | {expected} | {worker} | {row['repeat'] + 1} "
                    f"| {int(row['exit'])} | {report} | {review} | [Task]({task}) · [Worker]({source}) |"
                )
    return "\n".join(lines)
