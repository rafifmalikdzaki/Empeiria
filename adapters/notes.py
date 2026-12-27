"""Interpret specific diagnostics without guessing the underlying database state."""

import re


def note(text):
    if (
        "state db discrepancy during find_thread_path_by_id_str_in_subdir: falling_back"
        in text
    ):
        return (
            "State database fallback",
            "The database gave no verified path. A disk search found the session file and the CLI tried to repair the lookup. This gives no count of affected sessions or evidence of data loss.",
        )
    if "Exceeded skills context budget" in text:
        count = re.search(r"(\d+) additional skills", text)
        if count and "All skill descriptions were removed" in text:
            return (
                "Skills context budget exceeded",
                f"The list shown to the model lost all descriptions and {count[1]} skills. This limits discovery. The warning says nothing about truncating the task or answer.",
            )
        return (
            "Skills context budget exceeded",
            "The CLI shortened the list of skills presented to the model. Inspect the original diagnostic for the extent of the reduction.",
        )
    if "immediately rejects approval requests" in text:
        return (
            "Non-interactive approvals",
            "Human approval requests would be rejected in this mode. This message alone does not record a denial.",
        )
    return None
