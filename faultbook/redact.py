"""Redact the private copy of a trace before it reaches the ledger."""

import hashlib
import re

LIMIT = 20_000
MASK = "[REDACTED]"
# Only match credential names, not counters such as prompt_tokens.
_CREDENTIAL = r"(?:api[_-]?key|access[_-]?key|token|secret|passw(?:or)?d|authorization|cookie|private[_-]?key)"
_SECRET_KEY = re.compile(
    r"(?i)(?:api[_-]?key|secret|passw|authorization|cookie|private[_-]?key|(?:access|refresh|auth|bearer|session|id|^|[_-])[_-]?token$)"
)
# Anchor long identifiers on a word boundary to avoid rescanning a long line
# at every character. Redact complete quoted values, including embedded spaces.
_ASSIGNMENT = re.compile(
    r"""(?ix)
    (?P<prefix>
        (?<![\w-])(?:[\w-]*"""
    + _CREDENTIAL
    + r"""["']?\s*[:=]\s*
        |--?[\w-]*"""
    + _CREDENTIAL
    + r"""\s+)
    )
    (?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[^\s"',}]+)
    """
)
_AUTH = re.compile(r"(?i)\b(bearer|basic)[ \t]+[^\s\"',}]+")
_URL = re.compile(r"(?i)((?<![a-z0-9+.-])[a-z][a-z0-9+.-]*://)[^/\s@]+@")
_TOKEN = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[\w]{20,}|AKIA[0-9A-Z]{16})\b"
)
KEY_START = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
KEY_END = re.compile(r"-----END [A-Z0-9 ]*PRIVATE KEY-----")
_PEM = re.compile(KEY_START.pattern + ".*?(?:" + KEY_END.pattern + r"|\Z)", re.DOTALL)


def text(value, *, truncate=True):
    value = _PEM.sub(MASK, value)
    if "://" in value:
        value = _URL.sub(r"\1" + MASK + "@", value)
    value = _AUTH.sub(r"\1 " + MASK, value)
    if ":" in value or "=" in value or "-" in value:
        value = _ASSIGNMENT.sub(r"\g<prefix>" + MASK, value)
    value = _TOKEN.sub(MASK, value)
    if truncate and len(value) > LIMIT:
        digest = hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()
        return value[:LIMIT] + f"...[cut, sha256={digest}]"
    return value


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
