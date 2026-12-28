"""A reproducible, project-local graph. Edges are observations, never inferred causes."""

import re
from collections import defaultdict

from detect import rules
from faultbook import inspector, metrics, runs

from . import journal, library
from .labels import uid
from .project_events import events, excerpt, paths, searchable, short, statements
from .projects import digest

_RANK = {"error": 3, "warning": 2, "ok": 1, "info": 0}


def _annotations():
    by_run = defaultdict(list)
    for collection in (
        journal.latest("reviews"),
        journal.latest("labels"),
        library.active(),
    ):
        for item in collection:
            source = item["run"]
            by_run[source["agent"], source["session_id"]].append(item)
    return by_run


def _label(run, evidence):
    task = next((e["summary"] for e in evidence if e["role"] == "user"), None)
    command = next((e["summary"] for e in evidence if e["kind"] == "run_start"), None)
    if command == "Session started":
        command = None
    return (
        short(task or command, 120)
        or f"{short(run.agent, 60) or 'Worker'} · {short(run.run_id, 12) or 'Session'}"
    )


class Graph:
    def __init__(self, project, annotations=None, index_event=None):
        self.project = project
        self.nodes = {}
        self.edges = {}
        self.topics = {}
        self.checks = {}
        self.sessions = []
        self.evidence = []
        self.annotations = _annotations() if annotations is None else annotations
        self.index_event = index_event
        self.fingerprints = {}
        self.root = self.node(
            "project",
            project["name"],
            "Sessions assigned to this project.",
            [],
            identity=project["id"],
        )

    def node(self, kind, label, detail, refs, level="info", identity=None):
        nid = "n-" + uid(self.project["id"], kind, identity or label)
        n = self.nodes.setdefault(
            nid,
            {
                "id": nid,
                "kind": kind,
                "label": short(label, 128) or "Recorded item",
                "detail": short(detail, 600),
                "refs": {},
                "level": level,
            },
        )
        if _RANK[level] > _RANK[n["level"]]:
            n["level"] = level
        n["refs"].update(dict.fromkeys(refs))
        return nid

    def edge(self, source, target, relation, refs):
        edge = self.edges.setdefault(
            (source, target, relation),
            {"source": source, "target": target, "relation": relation, "refs": {}},
        )
        edge["refs"].update(dict.fromkeys(refs))

    def _diagnostic(self, session, fact, ref, answer, answer_ref):
        level = runs.level(fact)
        data = fact["data"]
        safe = {k: short(data.get(k), 2000) for k in ("name", "output", "error")}
        safe["exit_code"] = data.get("exit_code")
        title, detail, _ = inspector.diagnostic(
            {**fact, "data": safe, "level": level, "summary": excerpt(fact)}
        )
        if fact["kind"] == "check" and level == "error" and safe["name"]:
            title = safe["name"] + " failed"
            detail = "A named check failed. Look at its next recorded result before concluding it recovered."
        nid = self.node(
            "diagnostic", title, detail, [ref], level, identity=level + ":" + title
        )
        self.edge(session, nid, "recorded", [ref])
        topic = self.topics.setdefault(
            nid,
            {
                "node": nid,
                "runs": set(),
                "occurrences": 0,
                "unmatched": [],
                "comparable": 0,
                "answers": [],
            },
        )
        topic["runs"].add(session)
        topic["occurrences"] += 1
        fields = (
            ("error", "output", "text")
            if fact["kind"] in {"check", "tool_result"}
            else ("text",)
        )
        quote = next(
            (inspector.diagnostic_text(data[k]) for k in fields if short(data.get(k))),
            "",
        )
        # Literal comparison only. Absence of an answer is not an omission.
        if (
            answer
            and answer_ref
            and quote
            and fact["kind"] not in {"run_end", "message"}
        ):
            topic["comparable"] += 1
            if quote.casefold() not in answer.casefold():
                topic["unmatched"].append(ref)
                if answer_ref not in topic["answers"]:
                    topic["answers"].append(answer_ref)
        return nid

    def _fact(self, session, fact, ref, failures):
        kind = fact["kind"]
        data = fact["data"]
        level = runs.level(fact)
        if kind in ("check", "tool_result"):
            check = kind == "check"
            name = short(data.get("name"), 160) or (
                "Unnamed check" if check else "Unnamed tool"
            )
            identity = data.get("name") if short(data.get("name")) else ref
            nid = self.node(
                "check" if check else "tool",
                name,
                "A reported check result." if check else "A recorded tool response.",
                [ref],
                level,
                identity=identity,
            )
            self.edge(session, nid, "checked" if check else "used", [ref])
            if check:
                item = self.checks.setdefault(
                    nid,
                    {
                        "node": nid,
                        "passed": 0,
                        "failed": 0,
                        "unknown": 0,
                        "recovered": 0,
                        "pairs": [],
                    },
                )
                status = fact["status"]
                item[
                    {"ok": "passed", "error": "failed", "unknown": "unknown"}[status]
                ] += 1
                if status == "error":
                    failures[nid] = ref
                if status == "ok" and nid in failures:
                    item["recovered"] += 1
                    item["pairs"].append([failures.pop(nid), ref])
            yield nid
        if kind == "file_change":
            for path in paths(data):
                nid = self.node("file", path, path, [ref], identity=path)
                self.edge(session, nid, "changed", [ref])
                yield nid
        if kind in ("run_start", "run_end"):
            commit = data.get("commit")
            if isinstance(commit, str) and re.fullmatch(r"[0-9a-fA-F]{7,64}", commit):
                nid = self.node("commit", commit[:10], commit, [ref], identity=commit)
                self.edge(
                    session,
                    nid,
                    "started at" if kind == "run_start" else "ended at",
                    [ref],
                )
                yield nid
        for label, statement in statements(fact):
            nid = self.node(
                "explanation",
                statement,
                label + " shared in the trace. This is a statement by the worker.",
                [ref],
            )
            self.edge(session, nid, "reported", [ref])
            yield nid
        if (
            kind == "message"
            and data.get("role") == "final"
            and short(data.get("text"))
        ):
            nid = self.node(
                "report",
                short(data.get("text")),
                "The worker’s final message. Check the process exit and recorded checks separately.",
                [ref],
                identity=ref,
            )
            self.edge(session, nid, "answered", [ref])
            yield nid

    def _findings(self, session, items, refs, entities):
        for item in items:
            evidence = item.get("evidence")
            if not evidence or any(e.get("event_id") not in refs for e in evidence):
                continue
            linked = [refs[e["event_id"]] for e in evidence]
            symptom = short(item.get("symptom"), 480)
            if not symptom:
                continue
            category = item["category"].capitalize()
            nid = self.node(
                "fault",
                symptom,
                f"{category} · {symptom}",
                linked,
                "warning",
                identity=uid(item["category"], linked[0]),
            )
            node = self.nodes[nid]
            sources = node.setdefault("sources", [])
            for source in item["found_by"]:
                if source not in sources:
                    sources.append(source)
            if item.get("agent_reported") is not None:
                node["reported"] = item["agent_reported"]
            if "record_id" in item:
                node.update(label=short(symptom, 128), detail=f"{category} · {symptom}")
            self.edge(session, nid, "flagged for review", linked)
            for ref in linked:
                for target in entities[ref]:
                    self.edge(nid, target, "cites", [ref])

    def add(self, member, run):
        sid = member["id"]
        rows = list(events(run, sid))
        evidence = [e for e, _ in rows]
        self.evidence.extend(evidence)
        refs = {e["event_id"]: e["id"] for e in evidence}
        self.fingerprints[sid] = digest([run.rows, run.damaged])
        label = _label(run, evidence)
        anchor = [evidence[0]["id"]]
        end = evidence[-1]["id"]
        self.nodes[self.root]["refs"][anchor[0]] = None
        agent = self.node(
            "agent", run.agent, "A worker identifier from the recorded session.", anchor
        )
        self.edge(self.root, agent, "includes", anchor)
        session = self.node(
            "session",
            label,
            f"{run.agent} · {run.capture} · {len(rows)} events",
            list(refs.values()),
            {"passed": "ok", "failed": "error", "unknown": "info"}[run.outcome],
            identity=sid,
        )
        self.edge(agent, session, "ran", anchor)
        self.edge(self.root, session, "contains", anchor)
        entities = defaultdict(list)
        failures = {}
        final = run.final
        answer_ref = refs[final["event_id"]] if final else None
        answer = final["data"].get("text") if final else None
        if not isinstance(answer, str) or not short(answer):
            answer = answer_ref = None
        changes = {}
        for event, facts in rows:
            ref = event["id"]
            if self.index_event:
                extra = " ".join(searchable(f) for f in facts)
                self.index_event(
                    event, extra if extra.strip() != event["summary"] else ""
                )
            for fact in facts:
                related = list(self._fact(session, fact, ref, failures))
                for target in related:
                    if self.nodes[target]["kind"] == "file":
                        changes.pop(target, None)
                        changes[target] = {
                            "time": event["time"],
                            "node": target,
                            "ref": ref,
                        }
                        if len(changes) > 4:
                            del changes[next(iter(changes))]
                if runs.level(fact) in {"warning", "error"}:
                    diagnostic = self._diagnostic(
                        session, fact, ref, answer, answer_ref
                    )
                    for target in related:
                        self.edge(diagnostic, target, "observed on", [ref])
                    related.append(diagnostic)
                entities[ref].extend(related)
                if (
                    fact["kind"] == "run_end"
                    and fact["agent"] == run.agent
                    and fact["run_id"] == run.run_id
                    and fact["capture"] == run.capture
                ):
                    end = ref
        analysis = rules.analyze(run)
        self._findings(
            session,
            [*analysis["findings"], *self.annotations[run.agent, run.run_id]],
            refs,
            entities,
        )
        self.sessions.append(
            {
                **member,
                "node": session,
                "label": label,
                "outcome": run.outcome,
                "exit_code": run.exit_code,
                "incomplete": run.incomplete,
                "events": len(evidence),
                **metrics.summary(evidence),
                "changes": list(reversed(changes.values())),
                "started": evidence[0]["time"],
                "ended": evidence[-1]["time"],
                "warnings": sum(e["level"] == "warning" for e in evidence),
                "errors": sum(e["level"] == "error" for e in evidence),
                "answer": answer_ref,
                "end": end,
                "coverage": analysis["coverage"],
            }
        )

    def fragment(self):
        """Persist the contribution of one session, independent of project ordering."""
        # An overview only quotes the latest request and the observed answer.
        # The full trajectory already has its own table in the index.
        answer = self.sessions[0]["answer"]
        question = next(
            (e["id"] for e in reversed(self.evidence) if e["role"] == "user"), None
        )
        return {
            "highlights": [e for e in self.evidence if e["id"] in (question, answer)],
            "sessions": self.sessions,
            "nodes": self.nodes,
            "edges": list(self.edges.values()),
            "topics": {
                key: {**t, "runs": list(t["runs"])} for key, t in self.topics.items()
            },
            "checks": self.checks,
            "fingerprints": self.fingerprints,
        }

    def merge(self, part):
        self.sessions.extend(part["sessions"])
        self.evidence.extend(part["highlights"])
        self.fingerprints.update(part["fingerprints"])
        for key, node in part["nodes"].items():
            old = self.nodes.get(key)
            if old is None:
                self.nodes[key] = node
            else:
                old["refs"].update(node["refs"])
                if _RANK[node["level"]] > _RANK[old["level"]]:
                    old["level"] = node["level"]
        for edge in part["edges"]:
            self.edge(edge["source"], edge["target"], edge["relation"], edge["refs"])
        for key, topic in part["topics"].items():
            old = self.topics.get(key)
            if old is None:
                self.topics[key] = {**topic, "runs": set(topic["runs"])}
            else:
                old["runs"].update(topic["runs"])
                for attr in ("occurrences", "comparable", "unmatched", "answers"):
                    old[attr] += topic[attr]
        for key, check in part["checks"].items():
            if key not in self.checks:
                self.checks[key] = check
            else:
                for attr in ("passed", "failed", "unknown", "recovered", "pairs"):
                    self.checks[key][attr] += check[attr]

    def result(self, *, snapshots=None):
        from .project_study import overview

        nodes = [{**n, "refs": list(n["refs"])} for n in self.nodes.values()]
        edges = [{**e, "refs": list(e["refs"])} for e in self.edges.values()]
        topics = sorted(
            ({**t, "runs": len(t["runs"])} for t in self.topics.values()),
            key=lambda t: (-t["runs"], -t["occurrences"], t["node"]),
        )
        checks = sorted(self.checks.values(), key=lambda c: (-c["failed"], c["node"]))
        self.sessions.sort(
            key=lambda s: (
                s["started"] if s["started"] is not None else s["modified"],
                s["id"],
            ),
            reverse=True,
        )
        graph = {"root": self.root, "nodes": nodes, "edges": edges}
        fingerprint = digest(
            [
                self.project["id"],
                self.fingerprints,
                sorted(digest(n) for n in nodes if n["kind"] == "fault"),
            ]
        )
        view = {
            "project": self.project,
            "runs": self.sessions,
            "evidence": self.evidence,
            "graph": graph,
            "study": {"fingerprint": fingerprint, "topics": topics, "checks": checks},
        }
        return overview(view, self.topics, snapshots=snapshots)


def build(directory, key):
    graph = Graph(directory.get(key))
    for member, run in directory.read(key):
        graph.add(member, run)
    return graph.result()
