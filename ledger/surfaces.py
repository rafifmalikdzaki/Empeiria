"""A2UI 1.0 single-message, read-only catalog for project sections."""

import json
import re

from faultbook.inputs import parse
from faultbook.redact import text

CATALOG_ID = "https://raw.githubusercontent.com/rafifmalikdzaki/Empeiria/main/docs/a2ui/project-v1.json"
COLLECTIONS = {
    "fault": "Findings",
    "diagnostic": "Diagnostics",
    "check": "Checks",
    "file": "Files",
    "tool": "Tools",
    "explanation": "Worker explanations",
    "report": "Final answers",
    "commit": "Commits",
    "agent": "Workers",
    "session": "Sessions",
}
METRICS = (
    "sessions",
    "passed",
    "failed",
    "unknown",
    "incomplete",
    "events",
    "warnings",
    "errors",
    "files",
    "checks",
    "failed_checks",
    "findings",
    "reports",
    "repeated",
    "statements",
    "recovered",
)
_IDENTIFIER = r"^[A-Za-z_][A-Za-z0-9_]{0,39}$"
_ID = {"type": "string", "pattern": _IDENTIFIER}
MAX_BYTES = 32768


def _component(name, description, **properties):
    fields = {"id": _ID, "component": {"const": name}, **properties}
    return {
        "type": "object",
        "description": description,
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }


def _layout(name, limit):
    return _component(
        name,
        "Arrange child components in order.",
        children={
            "type": "array",
            "items": _ID,
            "minItems": 1,
            "maxItems": limit,
            "uniqueItems": True,
        },
    )


_COMPONENTS = {
    "Row": _layout("Row", 3),
    "Column": _layout("Column", 10),
    "Text": _component(
        "Text",
        "A plain annotation attributed to the view author.",
        text={
            "type": "string",
            "minLength": 1,
            "maxLength": 600,
            "pattern": "^[^<>]+$",
        },
    ),
    "Metric": _component(
        "Metric",
        "Show a count calculated from the current project.",
        metric={"type": "string", "enum": list(METRICS)},
    ),
    "EvidenceList": _component(
        "EvidenceList",
        "Show linked project items and source events.",
        kind={"type": "string", "enum": list(COLLECTIONS)},
        limit={"type": "integer", "minimum": 1, "maximum": 12},
    ),
    "OutcomeChart": _component(
        "OutcomeChart", "Process outcomes across recorded sessions."
    ),
    "ProjectSummary": _component(
        "ProjectSummary", "The local written summary, including evidence links."
    ),
}


def catalog():
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": CATALOG_ID,
        "catalogId": CATALOG_ID,
        "protocolVersion": "1.0",
        "title": "Empeiria project sections",
        "instructions": (
            "Send one v1.0 createSurface with surfaceId, catalogId and components. "
            "Use a tree rooted at id root. Use each component once, at most 48 components, "
            "six levels and 32768 UTF-8 bytes. Use literal arguments only. Use Text for notes, "
            "Metric for computed values and EvidenceList for links to the recorded evidence."
        ),
        "components": _COMPONENTS,
        "functions": {},
        "$defs": {
            "anyComponent": {
                "oneOf": [{"$ref": "#/components/" + key} for key in _COMPONENTS]
            },
            "anyFunction": False,
        },
    }


def example():
    return {
        "version": "1.0",
        "createSurface": {
            "surfaceId": "health",
            "catalogId": CATALOG_ID,
            "components": [
                {
                    "id": "root",
                    "component": "Column",
                    "children": ["prompt", "stats", "chart", "issues"],
                },
                {
                    "id": "prompt",
                    "component": "Text",
                    "text": "Which checks need another look?",
                },
                {
                    "id": "stats",
                    "component": "Row",
                    "children": ["checks", "misses", "recovered"],
                },
                {"id": "checks", "component": "Metric", "metric": "checks"},
                {"id": "misses", "component": "Metric", "metric": "failed_checks"},
                {"id": "recovered", "component": "Metric", "metric": "recovered"},
                {"id": "chart", "component": "OutcomeChart"},
                {
                    "id": "issues",
                    "component": "EvidenceList",
                    "kind": "diagnostic",
                    "limit": 6,
                },
            ],
        },
    }


def _identifier(value):
    return isinstance(value, str) and re.fullmatch(_IDENTIFIER, value) is not None


def _validate_component(item):
    if not isinstance(item, dict) or not _identifier(item.get("id")):
        raise ValueError("invalid component identifier")
    kind = item.get("component")
    if not isinstance(kind, str) or kind not in _COMPONENTS:
        raise ValueError("unsupported project component")
    properties = _COMPONENTS[kind]["properties"]
    if properties.keys() != item.keys():
        raise ValueError("unexpected or missing component properties")
    for field, spec in properties.items():
        value = item[field]
        if "enum" in spec and value not in spec["enum"]:
            raise ValueError("unknown collection or metric")
        if field == "children" and (
            not isinstance(value, list)
            or not 1 <= len(value) <= spec["maxItems"]
            or not all(_identifier(v) for v in value)
        ):
            raise ValueError("invalid child list")
        if field == "limit" and (
            type(value) is not int or not 1 <= value <= spec["maximum"]
        ):
            raise ValueError("invalid list limit")
        if field == "text" and (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > spec["maxLength"]
            or not re.fullmatch(spec["pattern"], value)
            or text(value) != value
            or not all(c.isprintable() or c == "\n" for c in value)
        ):
            raise ValueError("expected a short plain annotation")


def validate(document):
    if isinstance(document, str):
        if len(document.encode()) > MAX_BYTES:
            raise ValueError("layout too large")
        document = parse(document)
    elif (
        len(json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode())
        > MAX_BYTES
    ):
        raise ValueError("layout too large")
    if (
        not isinstance(document, dict)
        or set(document) != {"version", "createSurface"}
        or document["version"] != "1.0"
    ):
        raise ValueError("expected one createSurface message")
    surface = document["createSurface"]
    if (
        not isinstance(surface, dict)
        or set(surface) != {"catalogId", "surfaceId", "components"}
        or surface["catalogId"] != CATALOG_ID
        or not _identifier(surface["surfaceId"])
    ):
        raise ValueError("invalid project surface")
    components = surface["components"]
    if not isinstance(components, list) or not 1 <= len(components) <= 48:
        raise ValueError("invalid component count")
    pending = {}
    for item in components:
        _validate_component(item)
        key = item["id"]
        if key in pending:
            raise ValueError("duplicate component")
        pending[key] = item

    def visit(key, depth):
        if depth > 6 or key not in pending:
            raise ValueError("too deep, missing or reused component")
        for child in pending.pop(key).get("children", []):
            visit(child, depth + 1)

    visit("root", 1)
    if pending:
        raise ValueError("unreachable component")
    return document
