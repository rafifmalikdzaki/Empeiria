"""Interpret specific diagnostics without guessing the underlying database state."""

import re


def note(text):
    if (
        "state db discrepancy during find_thread_path_by_id_str_in_subdir: falling_back"
        in text
    ):
        return (
            "State database fallback",
            "The CLI found a session file by searching disk after the database did not supply a verified path. It attempts to repair the lookup. The log cannot establish corruption, lost data or the number of affected sessions.",
        )
    if "Exceeded skills context budget" in text:
        count = re.search(r"(\d+) additional skills", text)
        if count and "All skill descriptions were removed" in text:
            return (
                "Skills context budget exceeded",
                f"All skill descriptions were removed. The model-visible list also omitted {count[1]} skills. This limits discovery. It does not show that the task prompt or answer was cut off.",
            )
        return (
            "Skills context budget exceeded",
            "The CLI shortened the list of skills presented to the model. Inspect the original diagnostic for the extent of the reduction.",
        )
    if "immediately rejects approval requests" in text:
        return (
            "Non-interactive approvals",
            "The process warned that a request for human approval would be rejected. This line records a policy warning, not an actual denial.",
        )
    return None
