"""Contrasting diagnoses drawn from the first registered symptom of each case."""

# Kept outside the replay manifest and inaccessible in pre-probe responses.
EXPLANATIONS = {
    "window": (
        "The readings arrived in reverse order.",
        "The failing call asks for zero readings. Reversing three entries still leaves three entries.",
    ),
    "prefix": (
        "The input list is missing the first value after the header.",
        "The trace shows 8 in the input at index 1. The slice starts at index 2, skipping 8.",
    ),
    "price": (
        "The caller forgot to pass the price.",
        "The first argument is 0. The returned 25 is the fallback argument, even though a price was supplied.",
    ),
    "switch": (
        "The key is missing from the user's settings.",
        "The input contains the key enabled with value False. The result matches the team choice of True.",
    ),
    "buckets": (
        "The channel index is off by one.",
        "A single event appears in both buckets. A wrong index alone would move the event to just one bucket.",
    ),
    "grid": (
        "The row and column indices were swapped.",
        "Both indices in the failing call are zero. Swapping them leaves the same cell and cannot explain the second changed row.",
    ),
    "days": (
        "The input already counts complete days.",
        "The contract specifies hours. Even if 23 were a day count, preserving it would return 23. The result is 1.",
    ),
    "packs": (
        "The last box can be left out.",
        "Two boxes hold at most eight items at the supplied capacity. A ninth item still needs a place.",
    ),
    "suffix": (
        "The code removes a second .log extension.",
        "The input catalog.log has one dot. The missing letters before that dot belong to the base name.",
    ),
    "tag": (
        "The input contains two tag prefixes.",
        "The input tag:gate has one colon. The letters lost after it belong to the label gate.",
    ),
}


def alternative(name):
    claim, reason = EXPLANATIONS[name]
    return {"claim": claim, "reason": reason}
