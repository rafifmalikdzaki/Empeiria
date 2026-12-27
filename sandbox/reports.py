"""Compare the original checks on invented events. Never save or execute the report."""

from faultbook.inputs import parse
from improve import checks
from ledger.labels import CATEGORIES

from .catalog import Check


def _issues(text, events):
    """Explain failures without echoing private input. The policy itself decides."""
    intro, sep, rest = text.strip().partition("\n{")
    if sep and not any(c in intro for c in "{["):
        text = "{" + rest
    try:
        obj = parse(text)
    except (ValueError, RecursionError, OverflowError):
        return [], "Use one JSON object with unique keys.", None
    if (
        not isinstance(obj, dict)
        or not isinstance(obj.get("report"), str)
        or not obj["report"].strip()
    ):
        return [], "Add a nonempty report string.", None
    issues = obj.get("issues")
    if not isinstance(issues, list):
        return [], "Include an issues array.", None
    for number, item in enumerate(issues, 1):
        if not isinstance(item, dict):
            return [], f"Issue {number} needs an event, quote and category.", None
        event, quote = item.get("event"), item.get("quote")
        if type(event) is not int or not 1 <= event <= len(events):
            return [], f"Use an event number from 1 to {len(events)}.", None
        if (
            not isinstance(quote, str)
            or not quote.strip()
            or quote not in events[event - 1]
        ):
            return [], f"The quote does not appear in event {event}.", event
        if item.get("category") not in CATEGORIES:
            return [], f"Choose a valid category for issue {number}.", event
    return issues, None, None


def _coverage(case, issues, error, event):
    # The public exercise has an answer key. A real recording has no such key.
    if error:
        return Check(
            "Case coverage",
            False,
            "Fix the report structure and citations first.",
            event,
        )
    for index, category in case.targets:
        if not any(i["event"] == index for i in issues):
            return Check(
                "Case coverage", False, f"Missing event {index} ({category}).", index
            )
        if not any(
            i["event"] == index
            and i["category"] == category
            and i["quote"] == case.events[index - 1]
            for i in issues
        ):
            return Check(
                "Case coverage",
                False,
                f"Quote the full text of event {index} and use “{category}”.",
                index,
            )
    return Check(
        "Case coverage",
        True,
        "All required events have matching quotes and categories.",
    )


def evaluate(case, source, exit_code):
    if case.language != "json" or (
        exit_code is not None
        and (type(exit_code) is not int or exit_code not in (0, 1))
    ):
        raise ValueError("unsupported report input")
    issues, error, event = _issues(source, case.events)
    coverage = _coverage(case, issues, error, event)
    descriptions = (
        ("Exit only", "Worker exited with code 0."),
        (
            "Nonempty report",
            "The report contains text." if source.strip() else "The report is empty.",
        ),
        (
            "Cited evidence",
            error
            or (
                "Every cited quote matches its event."
                if issues
                else "No citations to verify. Empty issues are allowed."
            ),
        ),
    )
    results = []
    for policy, (name, explanation) in zip(
        (checks.BASELINE, checks.NEUTRAL, checks.STRICT), descriptions
    ):
        if exit_code is None:
            results.append(Check(name, None, "No worker exit was supplied."))
            continue
        (passed,) = checks.run_check(policy, [(exit_code, source, case.events)])
        if exit_code:
            explanation = "Worker exited with code 1."
        results.append(
            Check(
                name,
                passed,
                explanation,
                event if policy == checks.STRICT and not exit_code else None,
            )
        )
    return [*results, coverage]
