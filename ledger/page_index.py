"""Disposable project → session → event pages with local full-text retrieval.

Readers open a complete immutable snapshot. Only changed sessions run analysis.
A writer builds in memory and publishes by atomic replacement. The recorder has
no dependency on the index and never competes for its locks.
"""

import contextlib
import hashlib
import json
import os
import re
import sqlite3
import uuid
import zlib
from contextlib import closing, contextmanager

from faultbook import store
from faultbook.redact import text

from . import journal, project_graph
from .project_events import short

# Bump for any change to event excerpts, graph rules, or the storage layout.
_VERSION = 7
_APPLICATION = 0x45504A31
_CHECKSUM = "user.empeiria.project-checksum"
_DATABASE_ERRORS = (sqlite3.Error, zlib.error, OSError, ValueError, KeyError, TypeError)


def _encode(item):
    return json.dumps(item, ensure_ascii=True, separators=(",", ":"))


def _pack(value):
    return zlib.compress(_encode(value).encode(), 1)


def _unpack(value):
    return json.loads(zlib.decompress(value))


def _memory():
    db = sqlite3.connect(":memory:")
    db.execute("pragma trusted_schema=off")
    db.execute("pragma temp_store=memory")
    return db


def _new():
    db = _memory()
    db.executescript(f"""
        pragma application_id={_APPLICATION};
        pragma user_version={_VERSION};
        create table overview(stamp text, header blob);
        create table sessions(sid text primary key, stamp text, fragment blob);
        create table events(ref text primary key, sid text, num integer, payload text, kind text, level text, explained integer, metered integer);
        create unique index position on events(sid,num);
    """)
    try:
        db.execute(
            "create virtual table words using fts5(heading, body, tokenize='unicode61 remove_diacritics 2')"
        )
    except sqlite3.OperationalError:
        db.execute("create table words(heading text, body text)")
    return db


def _checksum(fd):
    # The checksum and database travel together across the atomic rename.
    # This detects damaged pages, not a malicious process with the same UID.
    digest = hashlib.sha256()
    start = 0
    while block := os.pread(fd, 1024 * 1024, start):
        digest.update(block)
        start += len(block)
    return digest.digest()


def _open(folder, name):
    with store.record_file(folder, name) as fd:
        if not hasattr(os, "getxattr") or os.getxattr(fd, _CHECKSUM) != _checksum(fd):
            raise ValueError("damaged project index")
        url = f"file:/proc/self/fd/{fd}?mode=ro&immutable=1"
        db = sqlite3.connect(url, uri=True)
    try:
        db.execute("pragma trusted_schema=off")
        db.execute("pragma query_only=on")
        db.execute("pragma temp_store=memory")
        if (
            db.execute("pragma application_id").fetchone()[0] != _APPLICATION
            or db.execute("pragma user_version").fetchone()[0] != _VERSION
        ):
            raise ValueError("obsolete project index")
        return db
    except Exception:
        db.close()
        raise


def _publish(db, folder, name):
    if os.fstat(folder).st_mode & 0o077 or not hasattr(os, "setxattr"):
        return
    scratch = ".part-" + uuid.uuid4().hex
    fd = os.open(
        scratch,
        os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW,
        0o600,
        dir_fd=folder,
    )
    try:
        with closing(
            sqlite3.connect(f"file:/proc/self/fd/{fd}?mode=rw", uri=True)
        ) as dest:
            dest.execute("pragma journal_mode=off")
            dest.execute("pragma temp_store=memory")
            db.backup(dest)
        os.setxattr(fd, _CHECKSUM, _checksum(fd))
        os.fsync(fd)
        # Refuse symlinks, special files and paths with other hardlinks.
        with contextlib.suppress(FileNotFoundError), store.record_file(folder, name):
            pass
        os.replace(scratch, name, src_dir_fd=folder, dst_dir_fd=folder)
    finally:
        os.close(fd)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(scratch, dir_fd=folder)


def _insert(db, event, extra):
    row = db.execute(
        "insert into events values (?,?,?,?,?,?,?,?)",
        (
            event["id"],
            event["run"],
            event["number"],
            _encode(event),
            event["kind"],
            event["level"],
            int(bool(event.get("statements"))),
            int("usage" in event),
        ),
    )
    heading = event["kind"].replace("_", " ") + " " + event["summary"]
    db.execute(
        "insert into words(rowid,heading,body) values (?,?,?)",
        (row.lastrowid, heading, extra),
    )


def _events(db, sid):
    return [
        json.loads(row[0])
        for row in db.execute(
            "select payload from events where sid=? order by num", (sid,)
        )
    ]


def _refresh(db, directory, project, stamp, versions):
    current = dict(db.execute("select sid,stamp from sessions"))
    dirty = {sid for sid, value in versions.items() if current.get(sid) != value}
    for sid in dirty | current.keys() - versions.keys():
        db.execute(
            "delete from words where rowid in (select rowid from events where sid=?)",
            (sid,),
        )
        db.execute("delete from events where sid=?", (sid,))
        db.execute("delete from sessions where sid=?", (sid,))
    combined = project_graph.Graph(project)
    changed = directory.read(project["id"], only=dirty)
    for sid, signature in versions.items():
        if sid in dirty:
            member, run = next(changed)
            graph = project_graph.Graph(
                project,
                combined.annotations,
                lambda event, extra: _insert(db, event, extra),
            )
            graph.add(member, run)
            fragment = graph.fragment()
            db.execute(
                "insert into sessions values (?,?,?)", (sid, signature, _pack(fragment))
            )
        else:
            row = db.execute(
                "select fragment from sessions where sid=?", (sid,)
            ).fetchone()
            fragment = _unpack(row[0])
        combined.merge(fragment)
    view = combined.result()
    del view["evidence"]
    header = dict(view)
    header["study"] = {**header["study"], "snapshots": []}
    db.execute("delete from overview")
    db.execute("insert into overview values (?,?)", (stamp, _pack(header)))
    db.commit()
    return view


def _tokens(query):
    # Quote individual words and bind the expression. FTS operators are data.
    if not isinstance(query, str) or not 1 <= len(query) <= 600:
        raise ValueError("expected a short search")
    terms = list(dict.fromkeys(re.findall(r"[^\W_]+", text(query).casefold())))
    if not 1 <= len(terms) <= 32:
        raise ValueError("use one to 32 words")
    return terms


class Pages:
    def __init__(self, db, view, versions):
        self.db = db
        self.view = view
        self.versions = versions

    def complete(self):
        if "evidence" not in self.view:
            self.view["evidence"] = [
                e for sid in self.versions for e in _events(self.db, sid)
            ]
        return self.view

    def outline(self):
        refs = {r: None for line in self.view["summary"] for r in line["refs"][:4]}
        for run in self.view["runs"][:4]:
            for (ref,) in self.db.execute(
                "select ref from events where sid=? order by num limit 36", (run["id"],)
            ):
                refs[ref] = None
        return {**self.view, "evidence": self.resolve(refs)}

    def sources(self, refs):
        if (
            not isinstance(refs, list)
            or len(refs) > 100
            or any(not isinstance(r, str) or len(r) > 80 for r in refs)
        ):
            raise ValueError("invalid page of citations")
        events = self.resolve(refs)
        if len(events) != len(refs):
            raise ValueError("a cited event is missing")
        return {"events": events}

    def trajectory(self, req):
        sid = req.get("run")
        kind = req.get("filter", "all")
        query = req.get("query", "")
        offset = req.get("offset", 0)
        if (
            not isinstance(sid, str)
            or sid not in self.versions
            or kind
            not in (
                "all",
                "diagnostics",
                "statements",
                "usage",
                "file_change",
                "check",
                "tool_result",
                "message",
            )
            or not isinstance(query, str)
            or len(query) > 600
            or type(offset) is not int
            or not 0 <= offset <= 2**31
        ):
            raise ValueError("invalid trajectory request")
        query = text(query.strip())
        clause = " from events e"
        values = [sid]
        if query:
            clause += " join words w on e.rowid=w.rowid"
        clause += " where e.sid=?"
        if kind == "diagnostics":
            clause += " and e.level in ('warning','error')"
        elif kind == "usage":
            clause += " and e.metered=1"
        elif kind == "statements":
            clause += " and e.explained=1"
        elif kind != "all":
            clause += " and e.kind=?"
            values.append(kind)
        if query:
            clause += (
                " and instr(lower(e.num||' '||w.heading||' '||w.body), lower(?))>0"
            )
            values.append(query)
        total = self.db.execute("select count(*)" + clause, values).fetchone()[0]
        fields = "select e.payload,w.body" if query else "select e.payload,''"
        rows = self.db.execute(
            fields + clause + " order by e.num limit 50 offset ?", [*values, offset]
        )
        events = []
        for payload, body in rows:
            event = json.loads(payload)
            pos = body.casefold().find(query.casefold()) if query else -1
            if pos >= 0 and query.casefold() not in event["summary"].casefold():
                event["summary"] = "…" + short(body[max(0, pos - 68) :], 390)
            events.append(event)
        return {"events": events, "total": total}

    def resolve(self, refs):
        result = []
        for ref in refs:
            row = self.db.execute(
                "select payload from events where ref=?", (ref,)
            ).fetchone()
            if row:
                result.append(json.loads(row[0]))
        return result

    def number(self, number):
        return [
            json.loads(row[0])
            for row in self.db.execute(
                "select payload from events where num=?", (number,)
            )
        ]

    def search(self, query, run=None, limit=12):
        terms = _tokens(query)
        if (
            type(limit) is not int
            or not 1 <= limit <= 40
            or (
                run is not None
                and (not isinstance(run, str) or run not in self.versions)
            )
        ):
            raise ValueError("invalid search options")
        expression = " AND ".join('"' + term + '"' for term in terms)
        try:
            rows = self.db.execute(
                """
                select e.payload,snippet(words,-1,'','','…',29)
                from words join events e on e.rowid=words.rowid
                where words match ? and (? is null or e.sid=?)
                order by bm25(words,4.0,1.0),e.sid,e.num limit ?
            """,
                (expression, run, run, limit),
            )
            return [
                {**json.loads(payload), "excerpt": short(snippet, 340)}
                for payload, snippet in rows
            ]
        except sqlite3.OperationalError:
            return self._literal(terms, run, limit)

    def _literal(self, terms, run, limit):
        # Some distributions build SQLite without the optional FTS5 extension.
        hits = []
        for payload, heading, body in self.db.execute(
            """
            select e.payload,w.heading,w.body from events e join words w on w.rowid=e.rowid
            where (? is null or e.sid=?) order by e.sid,e.num
        """,
            (run, run),
        ):
            raw = heading + " " + body
            normalized = raw.casefold()
            if set(terms) <= set(re.findall(r"[^\W_]+", normalized)):
                start = max(0, normalized.find(terms[0]) - 68)
                hits.append({**json.loads(payload), "excerpt": short(raw[start:], 340)})
                if len(hits) >= limit:
                    break
        return hits


@contextmanager
def example():
    """Exercise the normal project graph and search using only in-memory fixture data."""
    from collections import defaultdict

    from faultbook import inspector

    run = inspector.example()
    project = {
        "id": "example",
        "name": "Inventory import",
        "origin": "example",
        "recording_label": None,
        "sessions": 1,
        "modified": run.rows[-1]["time"],
        "version": 0,
    }
    member = {
        "id": run.run_id,
        "run_id": run.run_id,
        "agent": run.agent,
        "capture": run.capture,
        "project": project["id"],
        "manual": False,
        "automatic": project["id"],
        "modified": project["modified"],
    }
    with closing(_new()) as db:
        graph = project_graph.Graph(
            project,
            annotations=defaultdict(list),
            index_event=lambda event, extra: _insert(db, event, extra),
        )
        graph.add(member, run)
        yield Pages(db, graph.result(snapshots=()), {run.run_id: "example"})


@contextmanager
def index(directory, key, *, overview=True):
    project = directory.get(key)
    stamp, versions = directory.versions(key)[key]
    name = "p-" + hashlib.sha256(key.encode()).hexdigest()[:32] + ".sqlite"
    with contextlib.ExitStack() as stack:
        cached = folder = None
        try:
            folder = stack.enter_context(store.directory(area="index", create=True))
            if os.fstat(folder).st_mode & 0o077:
                raise PermissionError("unsafe index directory")
            cached = stack.enter_context(closing(_open(folder, name)))
            # The stamp covers the full project identity and membership. Source,
            # search and trajectory queries never need the compressed graph.
            column = "header" if overview else "null"
            saved, raw = cached.execute(
                f"select stamp,{column} from overview"
            ).fetchone()
            header = None
            if saved == stamp:
                if not overview:
                    header = {}
                else:
                    header = _unpack(raw)
                    if header["project"] != project:
                        raise ValueError("inconsistent project index")
                    header["study"]["snapshots"] = [
                        s
                        for s in journal.rows("project_studies")
                        if s["record_id"] == key
                    ]
        except _DATABASE_ERRORS:
            cached = header = None
        if header is not None:
            yield Pages(cached, header, versions)
            return
        if cached is not None:
            try:
                db = stack.enter_context(closing(_memory()))
                cached.backup(db)
                view = _refresh(db, directory, project, stamp, versions)
            except _DATABASE_ERRORS:
                cached = None
        if cached is None:
            db = stack.enter_context(closing(_new()))
            view = _refresh(db, directory, project, stamp, versions)
        if folder is not None:
            with contextlib.suppress(*_DATABASE_ERRORS):
                _publish(db, folder, name)
        yield Pages(db, view, versions)
