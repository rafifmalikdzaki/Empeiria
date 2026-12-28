"""Project identities are labels. Never use a trace-supplied value as a path."""

import hashlib
import os
import re
import unicodedata

from .redact import MASK, text

UNASSIGNED = "unassigned"


def label(value, limit=80):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError("use a short project or section name")
    name = unicodedata.normalize("NFC", value.strip())
    if (
        name.casefold() in ("", ".", "..", "unknown", UNASSIGNED)
        or not name.isprintable()
        or any(c in name for c in ("/", "\\", MASK, "\ufffd"))
        or text(name) != name
    ):
        raise ValueError("use a plain label without paths or credentials")
    return name


def tag(value):
    try:
        return {"project": label(value)}
    except ValueError:
        return {}


def checkout(path):
    """Only the recorder's own Git invocation supplies a checkout path."""
    if not path or not os.path.isabs(path):
        return {}
    root = path.removesuffix("\n")
    result = tag(os.path.basename(root))
    if result:
        result["checkout_id"] = hashlib.sha256(os.fsencode(root)).hexdigest()[:24]
    return result


def named(name):
    return "p-" + hashlib.sha256(label(name).casefold().encode()).hexdigest()[:24]


def identify(data):
    name = tag(data.get("project")).get("project")
    if not name:
        return UNASSIGNED, "Unassigned", "unassigned"
    code = data.get("checkout_id")
    if isinstance(code, str) and re.fullmatch("[a-f0-9]{24}", code):
        return "git-" + code, name, "git"
    return named(name), name, "tag"
