"""Live collections follow graph nodes. Saved sections belong to one project."""

from collections import Counter
from uuid import uuid4

from faultbook.project_id import UNASSIGNED, label
from faultbook.redact import text

from . import journal, surfaces
from .projects import version

_BUILTINS = {
    "overview",
    "study",
    "knowledge graph",
    "trajectories",
    "sections",
    "ask teacher",
    *(name.casefold() for name in surfaces.COLLECTIONS.values()),
}


def _rows(key):
    rows = []
    for row in journal.latest("sections"):
        if row["project"] == key and not row["archived"]:
            if row.get("surface") is not None:
                try:
                    surfaces.validate(row["surface"])
                except (ValueError, TypeError, RecursionError, OverflowError):
                    # Never render an invalid or obsolete layout from disk.
                    continue
            rows.append(row)
    return rows


def attach(view, *, saved=True):
    counts = Counter(n["kind"] for n in view["graph"]["nodes"])
    view["collections"] = [
        {"filter": kind, "title": title, "items": counts[kind]}
        for kind, title in surfaces.COLLECTIONS.items()
        if counts[kind]
    ]
    view["sections"] = _rows(view["project"]["id"]) if saved else []
    return view


def save(view, req):
    key = view["project"]["id"]
    if key == UNASSIGNED:
        raise ValueError("choose a project first")
    active = {r["record_id"]: r for r in view["sections"]}
    sid = req.get("section")
    previous = active.get(sid)
    expected = version(req)
    if sid is not None and previous is None:
        raise ValueError("unknown section")
    if req["op"] == "project_archive":
        if not previous:
            raise ValueError("unknown section")
        return journal.add(
            "sections", sid, {"project": key, "archived": True}, expected=expected
        )

    title = label(req.get("title"), 60)
    if title.casefold() in _BUILTINS or any(
        title.casefold() == r["title"].casefold() and i != sid
        for i, r in active.items()
    ):
        raise ValueError("choose a distinct section title")
    body = req.get("body", "")
    if (
        not isinstance(body, str)
        or len(body) > 3000
        or text(body) != body
        or not all(c.isprintable() or c in "\n\t" for c in body)
    ):
        raise ValueError("expected a plain section note")
    pins = req.get("pins", [])
    known = {n["id"] for n in view["graph"]["nodes"]}
    if (
        not isinstance(pins, list)
        or len(pins) > 50
        or any(not isinstance(pin, str) or pin not in known for pin in pins)
    ):
        raise ValueError("choose items in the same project")
    kind = req.get("filter")
    if kind is not None and kind not in surfaces.COLLECTIONS:
        raise ValueError("unknown collection")
    surface = surfaces.validate(req["document"]) if "document" in req else None
    if surface and (kind or pins or body):
        raise ValueError("a layout has its own content")
    if not (surface or kind or pins or body.strip()):
        raise ValueError("add a note, collection or layout")
    return journal.add(
        "sections",
        sid or "part-" + uuid4().hex,
        {
            "project": key,
            "archived": False,
            "title": title,
            "body": body.strip(),
            "pins": list(dict.fromkeys(pins)),
            "filter": kind,
            "surface": surface,
        },
        expected=expected,
    )
