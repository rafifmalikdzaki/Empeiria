"""Validate scratchpad tests. Expected values stay with the local verifier."""

import json

from faultbook.inputs import parse

from . import catalog

LIMIT = 6


def load_spec(text):
    """Load only a draft and test data. Import never implies execution."""
    if not isinstance(text, str) or len(text.encode()) > 65536:
        raise ValueError("invalid scratchpad specification")
    doc = parse(text)
    if not isinstance(doc, dict) or set(doc) != {"source", "tests"}:
        raise ValueError("expected source and tests")
    catalog.validate(doc["source"])
    return {"source": doc["source"], "tests": from_pairs(doc["tests"])}


def from_pairs(pairs):
    if not isinstance(pairs, list) or not 1 <= len(pairs) <= LIMIT:
        raise ValueError("invalid test list")
    rows = []
    for pair in pairs:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("expected an input and a return value")
        rows.append({"input": encode(pair[0]), "expected": encode(pair[1])})
    return rows


def _depth(value, remaining=8):
    if isinstance(value, (list, dict)):
        if not remaining:
            raise ValueError("test nesting limit")
        for item in value.values() if isinstance(value, dict) else value:
            _depth(item, remaining - 1)


def encode(value):
    _depth(value)
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    if len(encoded.encode()) > 1024:
        raise ValueError("use small JSON values")
    return encoded


def _read(text):
    if not isinstance(text, str) or len(text.encode()) > 1024:
        raise ValueError("expected one JSON value")
    try:
        value = parse(text)
        encode(value)
        return value
    except (RecursionError, OverflowError) as exc:
        raise ValueError("invalid test") from exc


def probes(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= LIMIT:
        raise ValueError("supply one to six tests")
    result = []
    for n, pair in enumerate(rows, 1):
        if not isinstance(pair, dict) or set(pair) != {"input", "expected"}:
            raise ValueError("provide both input and expected result")
        result.append((f"Test {n}", _read(pair["input"]), _read(pair["expected"])))
    return result
