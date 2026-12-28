"""Project membership is a reversible index over personal session headers."""

import hashlib
import json
import os
from collections import Counter

from faultbook import project_id, runs, store, timeline
from faultbook.redact import clean

from . import journal

_CHILD = {"hook", "event"}


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=True).encode()
    ).hexdigest()


def version(request):
    expected = request.get("version")
    if type(expected) is not int or expected < 0:
        raise ValueError("expected a project version")
    return expected


def _child(row, parents):
    parent = row.get("wrapper_run_id")
    return isinstance(parent, str) and parent in parents


def _project(key, name, origin, version=0, recording_label=None):
    tag = recording_label or name
    return {
        "id": key,
        "name": name,
        "origin": origin,
        "recording_label": tag
        if origin in {"tag", "manual"} and project_id.named(tag) == key
        else None,
        "version": version,
        "sessions": 0,
        "modified": None,
    }


class Directory:
    def __init__(self):
        self.projects = {
            row["record_id"]: _project(
                row["record_id"],
                row["name"],
                row["origin"],
                row["version"],
                row.get("recording_label"),
            )
            for row in journal.latest("projects")
        }
        self.moves = {}
        self.version = 0
        for change in journal.rows("project_members"):
            self.version = change["version"]
            for session in change["sessions"]:
                if change["project"] == "auto":
                    self.moves.pop(session, None)
                else:
                    self.moves[session] = change["project"]
        self.sessions = {}
        self.entries = {}
        self.parents = set()
        self.files = {}
        self.reviews = []
        self.overlays = []
        stamp = hashlib.sha256()
        try:
            with store.directory() as folder:
                self._index(folder, stamp)
        except FileNotFoundError:
            pass
        try:
            with store.directory(area="review") as folder:
                for name in sorted(os.listdir(folder)):
                    if name.endswith(".jsonl"):
                        info = os.stat(name, dir_fd=folder, follow_symlinks=False)
                        identity = (
                            name,
                            info.st_ino,
                            info.st_mtime_ns,
                            info.st_ctime_ns,
                            info.st_size,
                        )
                        stamp.update(repr(identity).encode())
                        if name in {"labels.jsonl", "faults.jsonl", "reviews.jsonl"}:
                            self.reviews.append(identity)
                        if name in {
                            "teacher_settings.jsonl",
                            "project_studies.jsonl",
                            "sections.jsonl",
                        }:
                            self.overlays.append(identity)
        except FileNotFoundError:
            pass
        self.revision = stamp.hexdigest()[:24]

    def _index(self, folder, stamp):
        heads = sorted(timeline.heads(folder), key=lambda h: h[0], reverse=True)
        self.entries = {e.name: e for e, _ in heads}
        counts = Counter(e.run_id for e, _ in heads if e.capture == "wrapper")
        self.parents = {key for key, n in counts.items() if n == 1}
        latest = {}
        for entry, row in heads:
            info = os.stat(entry.name, dir_fd=folder, follow_symlinks=False)
            identity = (
                entry.name,
                info.st_ino,
                entry.modified,
                info.st_ctime_ns,
                info.st_size,
            )
            self.files[entry.name] = identity
            stamp.update(repr(identity).encode())
            if entry.capture in _CHILD and _child(row, self.parents):
                parent = row["wrapper_run_id"]
                latest[parent] = max(latest.get(parent, 0), entry.modified)
                # A single hook file may contain both linked and standalone turns.
                row = next(
                    (
                        r
                        for r in timeline._read(folder, entry.name)
                        if r and not _child(r, self.parents)
                    ),
                    None,
                )
                if not row:
                    continue
            sid = "s-" + entry.name[:-6]
            key, name, origin = project_id.identify(row["data"])
            self.projects.setdefault(key, _project(key, name, origin))
            self.sessions[sid] = {
                "id": sid,
                "automatic": key,
                "project": key,
                "manual": False,
                "run_id": entry.run_id,
                "agent": entry.agent,
                "modified": entry.modified / 1e9,
                "capture": entry.capture,
            }
        for sid, item in self.sessions.items():
            dest = self.moves.get(sid)
            if dest in self.projects:
                item.update(project=dest, manual=True)
            if item["capture"] == "wrapper":
                item["modified"] = max(
                    item["modified"], latest.get(item["run_id"], 0) / 1e9
                )
            project = self.projects[item["project"]]
            project["sessions"] += 1
            project["modified"] = max(
                project["modified"] or item["modified"], item["modified"]
            )
        bucket = project_id.UNASSIGNED
        if bucket in self.projects and not self.projects[bucket]["sessions"]:
            self.projects.pop(bucket)

    def get(self, key):
        if not isinstance(key, str) or key not in self.projects:
            raise ValueError("unknown project")
        return self.projects[key]

    def versions(self, key=None):
        """Compute cache and desktop revisions from the same dependencies in one pass."""
        groups = {pid: {} for pid in self.projects if key is None or pid == key}
        children = digest(
            [self.files[e.name] for e in self.entries.values() if e.capture in _CHILD]
        )
        parents = digest(sorted(self.parents))
        for sid, member in self.sessions.items():
            pid = member["project"]
            if pid not in groups:
                continue
            # Mixed hook files can contain events attached to several wrappers.
            # Losing a unique parent must remove previously attached records.
            extra = None
            if member["capture"] == "wrapper" and member["run_id"] in self.parents:
                extra = children
            elif member["capture"] in _CHILD:
                extra = parents
            groups[pid][sid] = digest(
                [member, self.files[sid[2:] + ".jsonl"], extra, self.reviews]
            )
        return {
            pid: (digest([self.projects[pid], stamps, list(stamps)]), stamps)
            for pid, stamps in groups.items()
        }

    def index(self):
        versions = self.versions()
        items = [
            {**p, "revision": digest([versions[key][0], self.overlays])[:24]}
            for key, p in self.projects.items()
        ]
        return {
            "projects": sorted(
                items,
                key=lambda p: (
                    p["id"] == project_id.UNASSIGNED,
                    -(p["modified"] or 0),
                    p["name"].casefold(),
                    p["id"],
                ),
            ),
            "revision": self.revision,
        }

    def members(self):
        return {"version": self.version, "sessions": list(self.sessions.values())}

    def read(self, key, only=None):
        """Keep each linked event with exactly one parent, even with reused hook IDs."""
        self.get(key)
        members = [
            s
            for s in self.sessions.values()
            if s["project"] == key and (only is None or s["id"] in only)
        ]
        if not members:
            return
        with store.directory() as folder:
            wrappers = {
                s["run_id"] for s in members if s["capture"] == "wrapper"
            } & self.parents
            links = (
                timeline.index_links(folder, self.entries.values(), wrappers)
                if wrappers
                else {}
            )
            for session in members:
                entry = self.entries[session["id"][2:] + ".jsonl"]
                linked = (
                    links.get(entry.run_id, {}) if entry.capture == "wrapper" else {}
                )
                rows, damaged = timeline.collect(
                    folder, [entry, *linked], entry, linked
                )
                if entry.capture in _CHILD:
                    rows = [r for r in rows if not _child(r, self.parents)]
                if not rows or len({r["event_id"] for r in rows}) != len(rows):
                    raise ValueError("ambiguous session events")
                yield (
                    session,
                    runs.Run(
                        entry.run_id,
                        entry.agent,
                        entry.capture,
                        clean(rows, truncate=False),
                        damaged,
                    ),
                )

    def name(self, req, create):
        name = project_id.label(req.get("name"))
        key = project_id.named(name) if create else req.get("project")
        if key == project_id.UNASSIGNED or (create and key in self.projects):
            raise ValueError("reserved or duplicate project")
        if any(
            p["name"].casefold() == name.casefold() and p["id"] != key
            for p in self.projects.values()
        ):
            raise ValueError("choose a distinct name")
        project = _project(key, name, "manual") if create else self.get(key)
        row = journal.add(
            "projects",
            key,
            {
                "name": name,
                "origin": project["origin"],
                "recording_label": project["recording_label"],
            },
            expected=0 if create else version(req),
        )
        return {
            **project,
            "name": name,
            "version": row["version"],
        }

    def move(self, req):
        key = req.get("project")
        if key != "auto":
            self.get(key)
            if key == project_id.UNASSIGNED:
                raise ValueError("use automatic grouping instead")
        ids = req.get("sessions")
        if (
            not isinstance(ids, list)
            or not ids
            or any(not isinstance(s, str) or s not in self.sessions for s in ids)
        ):
            raise ValueError("unknown sessions")
        changes = {"sessions": sorted(set(ids)), "project": key}
        row = journal.add(
            "project_members", "locations", changes, expected=version(req)
        )
        return {"version": row["version"], "moved": len(changes["sessions"])}


def register_checkout():
    """CLI only. The working directory is never taken from a request."""
    from faultbook.capture import _git

    key, name, origin = project_id.identify(
        project_id.checkout(_git("rev-parse", "--show-toplevel"))
    )
    if origin != "git":
        raise ValueError("no identifiable local checkout")
    directory = Directory()
    if key not in directory.projects:
        journal.add("projects", key, {"name": name, "origin": origin}, expected=0)
        directory = Directory()
    return directory.get(key)


def dispatch(req):
    action = req["op"]
    if action in {"project_catalog", "project_preview"}:
        from . import surfaces

        if action == "project_preview":
            return {"surface": surfaces.validate(req.get("document"))}
        return {"catalog": surfaces.catalog(), "example": surfaces.example()}
    directory = Directory()
    if action == "projects":
        return directory.index()
    if action == "project_members":
        return directory.members()
    if action in {"project_create", "project_rename"}:
        return directory.name(req, action == "project_create")
    if action == "project_move":
        return directory.move(req)
    if action in {
        "project",
        "project_snapshot",
        "project_section",
        "project_archive",
        "project_ask",
        "project_search",
        "project_sources",
        "project_trajectory",
    }:
        from . import page_index

        overview = action not in {
            "project_sources",
            "project_search",
            "project_trajectory",
        }
        with page_index.index(
            directory, req.get("project"), overview=overview
        ) as pages:
            return _respond(pages, req)
    raise ValueError("unknown project action")


def example(req):
    """Allow only non-mutating operations on the fixed inventory project."""
    from . import page_index

    if (
        req.get("project") != "example"
        or req.get("mode", "guide") != "guide"
        or req["op"]
        not in (
            "project",
            "project_sources",
            "project_trajectory",
            "project_search",
            "project_ask",
        )
    ):
        raise ValueError("read-only example")
    with page_index.example() as pages:
        return _respond(pages, req, preview=True)


def _respond(pages, req, *, preview=False):
    action = req["op"]
    if action == "project_sources":
        return pages.sources(req.get("refs"))
    if action == "project_trajectory":
        return pages.trajectory(req)
    if action == "project_search":
        return {
            "matches": pages.search(
                req.get("query"), req.get("run"), req.get("limit", 12)
            )
        }
    if action == "project_ask":
        from teach import projects

        return projects.ask(pages, req)
    if action == "project_snapshot":
        from . import project_study

        return project_study.snapshot(pages.view, req)
    from teach import local

    from . import sections

    sections.attach(pages.view, saved=not preview)
    if action in {"project_section", "project_archive"}:
        return sections.save(pages.view, req)
    pages.view["teacher"] = {"local_model": not preview and local.available()}
    return pages.outline() if req.get("outline") is True else pages.complete()
