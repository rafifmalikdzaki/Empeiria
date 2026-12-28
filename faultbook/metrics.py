"""Numeric evidence for local displays. Never parse prices or timings from prose."""

import math

_LIMIT = 2**53 - 1  # exact integers in the webview
_TOKENS = {
    "input_tokens": ("input_tokens", "prompt_tokens"),
    "output_tokens": ("output_tokens", "completion_tokens"),
    "cache_read_tokens": ("cache_read_tokens", "cached_tokens", "cached_input_tokens"),
    "cache_write_tokens": ("cache_write_tokens",),
}
_FIELDS = (*_TOKENS, "cost_usd")


def _number(n):
    return type(n) in (int, float) and 0 <= n <= _LIMIT


def _check_cache(values):
    if values.get("cache_read_tokens", 0) + values.get(
        "cache_write_tokens", 0
    ) > values.get("input_tokens", -1):
        values.pop("cache_read_tokens", None)
        values.pop("cache_write_tokens", None)


def normalize(raw, *, totals=False):
    """Allowlist scalar fields only. Cached tokens are a subset of input."""
    if not isinstance(raw, dict):
        return {}
    prefix = "total_" if totals else ""
    out = {}
    for key, names in _TOKENS.items():
        n = next((raw[prefix + k] for k in names if prefix + k in raw), None)
        if type(n) is int and _number(n):
            out[key] = n
    _check_cache(out)
    cost = raw.get(prefix + "cost_usd")
    if _number(cost):
        out["cost_usd"] = cost
        source = raw.get("cost_source")
        out["cost_source"] = (
            source if source in ("reported", "estimated") else "unspecified"
        )
    return out


def _aggregate(items):
    """Prefer each explicit final counter to the sum of its parts, even for zero."""
    if not items:
        return {}
    totals = {}
    calls = []
    for item in items:
        if item.get("scope") == "total":
            totals.update(item)
        else:
            calls.append(item)
    out = {}
    partial = []
    # A final input counter can include work missing from the step reports.
    # Preserve recorded cache amounts, but don't divide unlike populations.
    unmatched_input = "input_tokens" in totals and totals["input_tokens"] != sum(
        item.get("input_tokens", 0) for item in calls
    )
    for key in _FIELDS:
        if key in totals:
            out[key] = totals[key]
            continue
        values = [item[key] for item in calls if key in item]
        if values:
            n = math.fsum(values) if key == "cost_usd" else sum(values)
            if _number(n):
                out[key] = n
                if (
                    len(values) != len(calls)
                    or any(key in item.get("partial", ()) for item in calls)
                    or (
                        unmatched_input
                        and key in ("cache_read_tokens", "cache_write_tokens")
                    )
                ):
                    partial.append(key)
    _check_cache(out)
    if not out:
        return {}
    if "cost_usd" in out:
        sources = {item["cost_source"] for item in calls if "cost_usd" in item}
        out["cost_source"] = totals.get("cost_source") or (
            next(iter(sources)) if len(sources) == 1 else "mixed"
        )
    out["partial"] = [key for key in partial if key in out]
    out["reports"] = sum(item.get("reports", 1) for item in calls)
    out["scope"] = "total" if totals else "observed"
    return out


def _clock(value):
    return type(value) in (int, float) and -62135596800 <= value < 253402300800


def event(raw, facts):
    data = raw["data"]
    when = raw["time"]
    source = data.get("source")
    if not _clock(when) or (
        raw["capture"] == "import"
        and (not isinstance(source, dict) or not source.get("timestamp"))
    ):
        when = None
    out = {"time": when}
    span = data.get("span")
    if (
        isinstance(span, list)
        and len(span) == 2
        and all(map(_clock, span))
        and span[0] < span[1]
    ):
        out["span"] = span
    elif when is not None and raw["kind"] in ("tool_result", "check"):
        duration = data.get("duration_ms")
        if _number(duration) and duration > 0:
            start = when - duration / 1000
            if _clock(start) and start < when:
                out["span"] = [start, when]
    items = []
    for fact in facts:
        values = fact["data"]
        if usage := normalize(values.get("usage")):
            if values.get("usage_scope") == "total":
                usage["scope"] = "total"
            items.append(usage)
    if usage := _aggregate(items):
        out["usage"] = usage
    return out


def summary(events):
    start = end = None
    items = []
    for event in events:
        for point in (event["time"], *event.get("span", ())):
            if point is not None:
                start = point if start is None else min(start, point)
                end = point if end is None else max(end, point)
        if "usage" in event:
            items.append(event["usage"])
    return {
        "bounds": None if start is None else [start, end],
        "usage": _aggregate(items),
    }
