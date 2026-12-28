"""Redact the private copy of a trace before it reaches the ledger."""

import hashlib
import re
from bisect import bisect_left, bisect_right
from itertools import accumulate

LIMIT = 20_000
MASK = "[REDACTED]"
# Only match credential names, not counters such as prompt_tokens.
_CREDENTIAL = r"(?:api[_-]?key|[_-]api|access[_-]?key|token|secret|passphrase|passw(?:or)?d|authorization|cookie|private[_-]?key)"
_SECRET_KEY = re.compile(
    r"(?i)(?:api[_-]?key|[_-]api$|access[_-]?key|secret|passw|passphrase|authorization|cookie|private[_-]?key|(?:access|refresh|auth|bearer|session|id|^|[_-])[_-]?token$)"
)
# Only start matching an identifier at its left edge. A retry at every
# hyphen in a long line would take quadratic time.
_ASSIGNMENT = re.compile(
    rf"""(?ix)
    (?P<prefix>
        (?<![\w-])(?:[\w-]*{_CREDENTIAL}\\?["']?\s*[:=]\s*
        |--?[\w-]*{_CREDENTIAL}\s+)
    )
    (?:
        \\"[^\r\n]*?(?:\\"|(?=[\r\n]|\Z))
        |"(?:\\.|[^"\\\r\n])*(?:"|(?=[\r\n]|\Z))
        |'(?:\\.|[^'\\\r\n])*(?:'|(?=[\r\n]|\Z))
        |[^\s"',}}]+
    )
    """
)
_HEADER = re.compile(r"(?i)(\b(?:authorization|cookie)[ \t]*:[ \t]*)[^\r\n]*")
_AUTH = re.compile(r"(?i)\b(bearer)[ \t]+[^\s\"',}]+")
_URL = re.compile(r"(?i)((?<![a-z0-9+.-])[a-z][a-z0-9+.-]*://)[^/\s@]+@")
_TOKEN = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[\w]{20,}|AKIA[0-9A-Z]{16})\b"
)
KEY_START = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
KEY_END = re.compile(r"-----END [A-Z0-9 ]*PRIVATE KEY-----")
_PEM = re.compile(KEY_START.pattern + ".*?(?:" + KEY_END.pattern + r"|\Z)", re.DOTALL)


def text(value, *, truncate=True):
    # Skip impossible matches on common event fields. Do not memoize values:
    # a cache of unredacted input would retain exactly the data we mask.
    if "-----BEGIN " in value:
        value = _PEM.sub(MASK, value)
    if "://" in value:
        value = _URL.sub(r"\1" + MASK + "@", value)
    if ":" in value:
        value = _HEADER.sub(r"\1" + MASK, value)
    spaced = " " in value or "\t" in value
    if spaced and (not value.isascii() or "bearer" in value.lower()):
        value = _AUTH.sub(r"\1 " + MASK, value)
    if ":" in value or "=" in value or "-" in value:
        # Non-ASCII case folding and whitespace always take the full path.
        lower = value.lower() if value.isascii() else None
        if lower is None or any(
            part in lower
            for part in ("key", "api", "token", "secret", "pass", "auth", "cookie")
        ):
            value = _ASSIGNMENT.sub(r"\g<prefix>" + MASK, value)
    if len(value) >= 19 and (
        "sk-" in value or "gh" in value or "github_pat_" in value or "AKIA" in value
    ):
        value = _TOKEN.sub(MASK, value)
    if truncate and len(value) > LIMIT:
        digest = hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()
        return value[:LIMIT] + f"...[cut, sha256={digest}]"
    return value


def redact_slices(parts):
    """Mask fragments if a credential spans multiple streamed text parts."""
    if len(parts) < 2:
        return
    values = [part["text"] for part in parts]
    joined = "".join(values)
    ends = list(accumulate(len(v) for v in values))
    for pattern in (_PEM, _URL, _HEADER, _AUTH, _ASSIGNMENT, _TOKEN):
        for match in pattern.finditer(joined):
            first = bisect_right(ends, match.start())
            last = bisect_left(ends, match.end())
            if first != last:
                for part in parts[first : last + 1]:
                    part["text"] = MASK


def clean(value, *, truncate=True):
    if isinstance(value, dict):
        return {
            text(k, truncate=truncate): MASK
            if _SECRET_KEY.search(k)
            else clean(v, truncate=truncate)
            for k, v in value.items()
        }
    if isinstance(value, list):
        result = []
        mask_next = False
        for item in value:
            result.append(MASK if mask_next else clean(item, truncate=truncate))
            mask_next = (
                isinstance(item, str)
                and item.startswith("-")
                and "=" not in item
                and _SECRET_KEY.search(item) is not None
            )
        return result
    if isinstance(value, str):
        return text(value, truncate=truncate)
    return value
