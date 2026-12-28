"""Make a deterministic zipapp containing only runtime files, with no data or credentials."""

import json
import re
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
FILES = {
    "faultbook": [
        "atif",
        "capture",
        "sample",
        "inputs",
        "inspector",
        "metrics",
        "project_id",
        "redact",
        "runs",
        "store",
        "timeline",
        "transfer_report",
        "workbench",
    ],
    "detect": ["flags", "reviewer", "rules", "scoring"],
    "ledger": [
        "journal",
        "labels",
        "library",
        "batches",
        "projects",
        "page_index",
        "project_graph",
        "project_events",
        "project_study",
        "sections",
        "surfaces",
    ],
    "diagnose": ["examples", "replay"],
    "improve": ["checks", "gate", "trials"],
    "sandbox": [
        "catalog",
        "feedback",
        "guest",
        "isolation",
        "reports",
        "scratch",
        "sessions",
        "verifier",
    ],
    "teach": ["alternatives", "exercises", "local", "projects", "transport"],
    "adapters": ["notes", "provider", "streams"],
}


def pack(output):
    entries = {"__main__.py": "empeiria.py"}
    for pkg, names in FILES.items():
        for name in ["__init__", *names]:
            path = f"{pkg}/{name}.py"
            entries[path] = path
    catalog = ROOT / "adapters" / "desktop.json"
    if catalog.resolve() != catalog or not catalog.is_file():
        raise ValueError("invalid adapter list")
    for profile in json.loads(catalog.read_bytes()):
        if not re.fullmatch(r"[a-z0-9_-]+", profile):
            raise ValueError("invalid profile name")
        path = f"adapters/{profile}/visibility.json"
        entries[path] = path
    with ZipFile(output, mode="w") as archive:
        for target, relative in sorted(entries.items()):
            source = ROOT / relative
            if source.resolve() != source or not source.is_file():
                raise ValueError("invalid package input")
            item = ZipInfo(target)
            item.external_attr = 0o600 << 16
            archive.writestr(item, source.read_bytes(), compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    pack(sys.argv[1])
