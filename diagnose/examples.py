"""Small public, deterministic Python programs. Never load code from a recorded event."""

from typing import NamedTuple


class Case(NamedTuple):
    title: str
    task: str
    broken: str
    working: str
    probes: list
    cause: str
    related: str


CASES = {
    "window": Case(
        "Recent readings",
        "Return exactly the last n readings, oldest first. Zero requests no readings.",
        "def pick(xs, n):\n    return xs[-n:]",
        "def pick(xs, n):\n    return xs[-n:] if n else []",
        [([[3, 5, 7], 0], []), ([[1], 1], [1]), ([[8, 6, 4], 2], [6, 4])],
        "Negative zero is zero. The slice starts at the first element and returns the whole list.",
        "prefix",
    ),
    "prefix": Case(
        "Remove a header",
        "Remove the first n entries and preserve every remaining entry.",
        "def pick(xs, n):\n    return xs[n+1:]",
        "def pick(xs, n):\n    return xs[n:]",
        [([[4, 8, 9], 1], [8, 9]), ([[5], 0], [5]), ([[5], 1], [])],
        "The extra increment discards the first item after the header.",
        "window",
    ),
    "price": Case(
        "Price overrides",
        "Use the fallback price only when a price was not supplied.",
        "def pick(value, default):\n    return value or default",
        "def pick(value, default):\n    return default if value is None else value",
        [([0, 25], 0), ([None, 19], 19), ([5, 8], 5)],
        "Zero is a valid price. The truth test confuses it with missing data.",
        "switch",
    ),
    "switch": Case(
        "Feature settings",
        "A user's explicit choice takes precedence over the team setting.",
        "def pick(user, team):\n    return user.get('enabled') or team",
        "def pick(user, team):\n    return user.get('enabled', team)",
        [
            ([{"enabled": False}, True], False),
            ([{}, True], True),
            ([{"enabled": True}, False], True),
        ],
        "A false value is an explicit choice. The fallback must depend on key presence.",
        "price",
    ),
    "buckets": Case(
        "Event buckets",
        "Group event names by numeric channel. Preserve arrival order.",
        "def pick(count, events):\n    groups = [[]] * count\n    for k, v in events:\n        groups[k].append(v)\n    return groups",
        "def pick(count, events):\n    groups = [[] for _ in range(count)]\n    for k, v in events:\n        groups[k].append(v)\n    return groups",
        [
            ([2, [[1, "b"]]], [[], ["b"]]),
            ([1, [[0, "a"]]], [["a"]]),
            ([2, []], [[], []]),
        ],
        "List repetition shares the same inner list across all channels.",
        "grid",
    ),
    "grid": Case(
        "Grid updates",
        "Set exactly one cell of a new square grid to 1.",
        "def pick(n, i, j):\n    row = [0] * n\n    grid = [row for _ in range(n)]\n    grid[i][j] = 1\n    return grid",
        "def pick(n, i, j):\n    row = [0] * n\n    grid = [row.copy() for _ in range(n)]\n    grid[i][j] = 1\n    return grid",
        [
            ([2, 0, 0], [[1, 0], [0, 0]]),
            ([1, 0, 0], [[1]]),
            ([2, 1, 1], [[0, 0], [0, 1]]),
        ],
        "Each row points to the same mutable list. Writing one cell changes every row.",
        "buckets",
    ),
    "days": Case(
        "Delivery windows",
        "Count complete 24-hour periods in a nonnegative duration.",
        "def pick(hours):\n    return round(hours / 24)",
        "def pick(hours):\n    return hours // 24",
        [([23], 0), ([24], 1), ([47], 1)],
        "Rounding up counts unfinished days. Integer division keeps complete periods only.",
        "packs",
    ),
    "packs": Case(
        "Packing orders",
        "Return the number of boxes needed to hold all items, allowing a partly filled last box.",
        "def pick(items, size):\n    return items // size",
        "def pick(items, size):\n    return (items + size - 1) // size",
        [([9, 4], 3), ([8, 4], 2), ([0, 4], 0)],
        "Floor division drops the last box when items remain.",
        "days",
    ),
    "suffix": Case(
        "Archive names",
        "Remove one exact .log suffix. Preserve the rest of the name.",
        "def pick(s):\n    return s.rstrip('.log')",
        "def pick(s):\n    return s.removesuffix('.log')",
        [(["catalog.log"], "catalog"), (["note.log"], "note"), (["log"], "log")],
        "rstrip removes any trailing character from a set. It cannot remove exactly one substring.",
        "tag",
    ),
    "tag": Case(
        "Ticket labels",
        "Remove a single leading tag followed by a colon. Preserve every other character.",
        "def pick(s):\n    return s.lstrip('tag:')",
        "def pick(s):\n    return s.removeprefix('tag:')",
        [(["tag:gate"], "gate"), (["tag:bird"], "bird"), (["ant"], "ant")],
        "lstrip consumes individual characters in the set, including the start of the label.",
        "suffix",
    ),
}
