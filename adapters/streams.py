"""Read-only projections for structured wrapper output."""


def obj(value):
    return value if isinstance(value, dict) else {}


def result(name, args, output, code=None, error=False):
    status = "error" if error else "unknown"
    data = {"name": name, "arguments": args, "output": output}
    if type(code) is int:
        data["exit_code"] = code
        status = "error" if error or code else "ok"
    return "tool_result", status, data


def message(text, role="final"):
    if isinstance(text, str) and text.strip():
        return "message", "unknown", {"text": text, "role": role}


def codex(raw):
    item = obj(raw.get("item"))
    if raw.get("type") == "item.completed":
        kind = item.get("type")
        if kind == "agent_message":
            return message(
                item.get("text"),
                "final" if item.get("phase") in (None, "final_answer") else "assistant",
            )
        if kind == "command_execution":
            return result(
                "shell",
                item.get("command"),
                item.get("aggregated_output"),
                item.get("exit_code"),
                item.get("status") == "failed",
            )
        if kind == "error":
            return (
                "output",
                "unknown",
                {
                    "severity": item.get("severity", "error"),
                    "text": item.get("message"),
                },
            )
        if kind == "file_change" and item.get("status") == "completed":
            return "file_change", "unknown", {"changes": item.get("changes")}
    if raw.get("type") == "turn.completed":
        return "output", "unknown", {"usage": obj(raw.get("usage"))}


def _inclusive(base, *extra):
    values = [base, *(n for n in extra if n is not None)]
    if all(type(n) is int and n >= 0 for n in values):
        return sum(values)


def claude(raw):
    if raw.get("type") == "result":
        reply = None if raw.get("is_error") else message(raw.get("result"))
        usage = obj(raw.get("usage"))
        if not usage and raw.get("total_cost_usd") is None:
            return reply
        read = usage.get("cache_read_input_tokens")
        written = usage.get("cache_creation_input_tokens")
        kind, status, data = reply or ("output", "unknown", {})
        return (
            kind,
            status,
            {
                **data,
                "usage_scope": "total",
                "usage": {
                    "input_tokens": _inclusive(
                        usage.get("input_tokens"), read, written
                    ),
                    "cache_read_tokens": read,
                    "cache_write_tokens": written,
                    "output_tokens": usage.get("output_tokens"),
                    "cost_usd": raw.get("total_cost_usd"),
                },
            },
        )
    content = obj(raw.get("message")).get("content")
    if isinstance(content, list):
        for block in content:
            if obj(block).get("type") == "tool_result":
                return result(
                    block.get("tool_use_id", "tool"),
                    None,
                    block.get("content"),
                    error=block.get("is_error") is True,
                )


def opencode(raw):
    part = obj(raw.get("part"))
    if raw.get("type") == "step_finish":
        tokens = obj(part.get("tokens"))
        cache = obj(tokens.get("cache"))
        read, written = cache.get("read"), cache.get("write")
        return (
            "output",
            "unknown",
            {
                "usage": {
                    "input_tokens": _inclusive(tokens.get("input"), read, written),
                    "cache_read_tokens": read,
                    "cache_write_tokens": written,
                    "output_tokens": _inclusive(
                        tokens.get("output"), tokens.get("reasoning")
                    ),
                    "cost_usd": part.get("cost"),
                }
            },
        )
    if raw.get("type") == "text":
        return message(part.get("text"))
    if raw.get("type") == "tool_use":
        state = obj(part.get("state"))
        meta = obj(state.get("metadata"))
        return result(
            part.get("tool"),
            state.get("input"),
            state.get("error") or state.get("output"),
            meta.get("exit"),
            state.get("status") == "error",
        )
