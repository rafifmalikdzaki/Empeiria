"""Ground teaching in project events. Never give a tutor tools or write access."""

import re

from faultbook.redact import text
from ledger.project_events import short
from ledger.project_study import check_totals

from . import local

_ALLOWED = {"op", "scope", "project", "mode", "question", "history", "focus"}
_GENERAL = (
    "Separate the observable result from any explanation. A process exit, a check result and a worker’s message answer different questions.",
    "Which event would you use to verify the outcome independently?",
)
_LESSONS = {
    "check": (
        "A later pass is evidence about that named check. Review what changed between attempts and repeat it on the same input before attributing the recovery to a particular edit.",
        "What would you hold constant if you ran the check again?",
    ),
    "file": (
        "A recorded edit shows which file changed. To assess its effect, compare the last check before the edit with the first one after it.",
        "Which input could expose a regression in this file?",
    ),
    "diagnostic": (
        "Count events and affected sessions separately. Repeated messages can come from retries in one process. Read the surrounding events before assigning a cause.",
        "What would distinguish a repeated warning from a new failure?",
    ),
    "explanation": (
        "A worker statement is one proposed explanation. Look for a change, a prediction and a check that could have disproved it.",
        "What observation would make that explanation less plausible?",
    ),
    "report": (
        "Compare the final message with the preceding diagnostics and the actual exit. A missing literal phrase can still be a paraphrase.",
        "What caveat would you add to the final answer?",
    ),
    "fault": (
        "A flagged pattern is a reason to inspect the source. Establish the first failing observation before proposing a repair.",
        "How would you reproduce this symptom with the smallest input?",
    ),
    "tool": (
        "A tool response describes one operation. A later process exit can hide an earlier error.",
        "What evidence shows whether the operation was retried?",
    ),
}


def _reply(observation, refs, kind="", focus=None):
    principle, practice = _LESSONS.get(kind, _GENERAL)
    return {
        "source": "guide",
        "text": observation,
        "refs": list(dict.fromkeys(refs))[:30],
        "lesson": principle,
        "practice": practice,
        "focus": focus,
        "unverified": False,
        "fallback": False,
        "model_refs": [],
    }


def _describe(node, pages, *, brief=False):
    view = pages.view
    what = node["label"]
    kind = node["kind"]
    detail = node["detail"]
    refs = node["refs"]
    if kind == "diagnostic":
        topic = next(t for t in view["study"]["topics"] if t["node"] == node["id"])
        count = topic["occurrences"]
        scope = (
            "in the same session"
            if count > 1 and topic["runs"] == 1
            else f"across {topic['runs']} sessions"
            if topic["runs"] > 1
            else "in one session"
        )
        times = "once" if count == 1 else f"{count} times"
        observation = f"“{what}” appeared {times} {scope}. {detail}"
        if not brief and topic["runs"] == 1 and node["level"] == "warning":
            sid = pages.resolve([refs[0]])[0]["run"]
            run = next(s for s in view["runs"] if s["id"] == sid)
            status = (
                f"The process exited with code {run['exit_code']}."
                if run["exit_code"] is not None
                else "The process exit is unknown."
            )
            observation += " A warning alone cannot prove task failure. " + status
            refs = (
                [refs[0], run["end"], *refs[1:]]
                if len(refs) > 7
                else [*refs, run["end"]]
            )
    elif kind == "check":
        check = next(c for c in view["study"]["checks"] if c["node"] == node["id"])
        failed, passed, unknown = check["failed"], check["passed"], check["unknown"]
        observation = (
            f"“{what}” recorded {failed} failure{'s' if failed != 1 else ''}, "
            f"{passed} pass{'es' if passed != 1 else ''} and "
            f"{unknown} unknown result{'s' if unknown != 1 else ''}."
        )
        if check["recovered"]:
            observation += " A failure was followed by a pass within the same session."
    elif kind == "file":
        observation = f"The trace records an edit to {what}. The edit’s effect is unknown from the file event alone."
    elif kind == "fault":
        observation = "Flagged for review. " + detail
    else:
        observation = f"“{what}” · {detail}"
    return _reply(observation, refs, kind, node["id"])


def _vocabulary(words):
    return frozenset(words.split())


_QUESTION_WORDS = _vocabulary("""
    what which who how when where why did does the with can could teach about is
    there are was it explain an and show tell of me this you summary give for overview
    project happened my from they have has that please
""")
_KIND_WORDS = _vocabulary("""
    worker agent do we our their your its these those any all many often more were
    could would should matters matter mean event events find list shown occurred
    warning warnings warn error errors check checks test tests results result
    repeat repeated repeating repeats recur recurring multiple affect affected
    fail failed failing failures failure pass passes passed succeed succeeded
    recover recovered recovery verify verification mean means see there latest first
    last most common get got on in to here recorded
""")


def _keywords(question, *, named=False):
    if named:
        # A second question can concern the effect of the first observation.
        question = re.split(r"[?!]|\.(?:\s|$)", question, maxsplit=1)[0]
    ignored = _QUESTION_WORDS | _KIND_WORDS if named else _QUESTION_WORDS
    return [
        word
        for word in re.findall(r"[^\W_]+", question)
        if len(word) > 1 and word not in ignored
    ]


def _match(question, nodes):
    terms = set(_keywords(question))
    matches = []
    for node in nodes.values():
        if node["kind"] in {"session", "agent", "project", "report"}:
            continue
        name = node["label"].casefold()
        shared = set(re.findall(r"[^\W_]+", name)) & terms
        if shared:
            matches.append(
                (
                    name in question,
                    len(shared),
                    node["kind"] == "diagnostic",
                    len(node["refs"]),
                    node["id"],
                )
            )
    return nodes[max(matches)[-1]] if matches else None


def _describe_set(nodes, pages):
    if len(nodes) == 1:
        return _describe(nodes[0], pages)
    # Each observation gets at least one citation ahead of repeated examples.
    items = [_describe(n, pages, brief=True) for n in nodes[:4]]
    notes = list(dict.fromkeys(item["text"] for item in items))
    if len(nodes) > len(items):
        notes.append(
            f"Showing {len(items)} of {len(nodes)} groups. Open Study for the full list."
        )
    refs = [item["refs"][0] for item in items]
    refs.extend(r for item in items for r in item["refs"][1:])
    return _reply(" ".join(notes), refs, nodes[0]["kind"])


def _named(pages, q, pool):
    words = _keywords(q, named=True)
    if not words:
        return None
    groups = [
        set(_keywords(part, named=True))
        for part in re.split(r"\s+(?:and|versus|vs)\s+|,", q, maxsplit=3)
    ]
    groups = [g for g in groups if g]
    candidates = []
    for node in pool.values():
        name = node["label"].casefold()
        vocabulary = set(re.findall(r"[^\W_]+", name))
        if any(group <= vocabulary for group in groups) or (
            name in q and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", q)
        ):
            candidates.append(node)
    if candidates:
        return _describe_set(candidates, pages)
    # A diagnostic title can be a shorter form of the observed wording.
    hits = pages.search(" ".join(words[:10])[:600], limit=12)
    for hit in hits:
        for node in pool.values():
            if hit["id"] in node["refs"]:
                return _describe(node, pages)
    return _reply(
        "That result is unknown. No matching item was found in the recorded evidence.",
        [],
    )


def _guide(pages, q, focus):
    view = pages.view
    nodes = {n["id"]: n for n in view["graph"]["nodes"]}
    if focus is not None and (not isinstance(focus, str) or focus not in nodes):
        raise ValueError("select a node from the current project")
    sessions = view["runs"]
    if not sessions:
        return _reply(
            "No sessions are recorded in this project yet. The outcome is unknown.", []
        )
    if selected := re.search(r"(?:#|\bevent\s+)(\d{1,10})\b", q):
        number = int(selected[1])
        items = [
            e
            for e in pages.number(number)
            if not focus or e["id"] in nodes[focus]["refs"]
        ]
        if len(items) != 1:
            return _reply(
                "That event number is unknown or ambiguous. Select a session or graph item first.",
                [],
            )
        item = items[0]
        node = next(
            (
                n
                for n in nodes.values()
                if n["kind"] == "diagnostic" and item["id"] in n["refs"]
            ),
            None,
        )
        if node:
            return _describe(node, pages)
        return _reply(
            f"Event {number} records “{item['summary']}”.", [item["id"]], item["kind"]
        )
    if focus and focus != view["graph"]["root"]:
        return _describe(nodes[focus], pages)
    study = view["study"]
    stats = view["stats"]
    if re.search(
        r"\b(omit\w*|unreported|missing from|left out|leave out|missed|not mention\w*|disclos\w*)\b",
        q,
    ):
        if not stats["comparable"]:
            return _reply(
                "Disclosure is unknown. A literal comparison needs a recorded final answer and a diagnostic with visible wording.",
                [s["end"] for s in sessions],
                "report",
            )
        unmatched = [t for t in study["topics"] if t["unmatched"]]
        names = ", ".join(nodes[t["node"]]["label"] for t in unmatched[:4])
        detail = f" Examples include {names}." if names else ""
        # Give each example a diagnostic and its own answer before the citation cap.
        refs = [r for t in unmatched for r in (t["unmatched"][0], t["answers"][0])]
        refs.extend(r for t in unmatched for r in (t["unmatched"] + t["answers"]))
        if not refs:
            refs = [s["answer"] for s in sessions if s["answer"]] + [
                r for t in study["topics"] for r in nodes[t["node"]]["refs"]
            ]
        return _reply(
            f"{stats['unmatched']} of {stats['comparable']} comparable diagnostics had no exact wording match in the corresponding final answer.{detail} The comparison cannot show intent.",
            refs,
            "report",
        )
    requested = (
        "warning"
        if re.search(r"\bwarn\w*", q)
        else "error"
        if re.search(r"\berrors?\b", q)
        else None
    )
    if requested:
        pool = {
            t["node"]: nodes[t["node"]]
            for t in study["topics"]
            if nodes[t["node"]]["level"] == requested
        }
        if not pool:
            return _reply(
                f"No {requested} is visible in the recorded events. Unobserved problems are unknown.",
                [s["end"] for s in sessions],
                "diagnostic",
            )
        named = _named(pages, q, pool)
        if named:
            return named
        if re.search(r"\b(warnings|errors)\b", q):
            return _describe_set(list(pool.values()), pages)
        return _describe(next(iter(pool.values())), pages)
    if re.search(
        r"\b(explain\w*|reason\w*|decisions?|rationale|thinking)\b", q
    ) and re.search(r"\b(worker|agent|reason\w*|decisions?|rationale|thinking)\b", q):
        statements = [n for n in nodes.values() if n["kind"] == "explanation"]
        if not statements:
            return _reply(
                "The worker’s reasoning is unknown. No explicit decision or explanation was shared in the recorded events.",
                [s["end"] for s in sessions],
                "explanation",
            )
        return _reply(
            "The worker shared the following statements. "
            + " ".join("“" + n["label"] + "”" for n in statements[:3]),
            [r for n in statements[:3] for r in n["refs"]],
            "explanation",
        )
    match = _match(q, nodes)
    if re.search(r"\b(checks?|tests?|recover\w*|verif\w*)\b", q):
        if not study["checks"]:
            return _reply(
                "No check result is visible. Verification is unknown.",
                [s["end"] for s in sessions],
                "check",
            )
        pool = {c["node"]: nodes[c["node"]] for c in study["checks"]}
        named = _named(pages, q, pool)
        if named:
            return named
        if re.search(r"\brecover\w*", q):
            recovered = [c for c in study["checks"] if c["recovered"]]
            if recovered:
                return _describe_set([pool[c["node"]] for c in recovered], pages)
            return _reply(
                "No named check has a recorded failure followed by a pass in the same session.",
                [r for node in pool.values() for r in node["refs"]],
                "check",
            )
        if len(pool) == 1:
            return _describe(next(iter(pool.values())), pages)
        return _reply(
            check_totals(stats),
            [r for node in pool.values() for r in node["refs"]],
            "check",
        )
    if match and match["kind"] == "check" and match["label"].casefold() in q:
        return _describe(match, pages)
    if re.search(r"\b(exit|pass\w*|success\w*|outcome|process|succeed\w*)\b", q):
        last = sessions[0]
        what = (
            f"The latest session exited with code {last['exit_code']}."
            if last["exit_code"] is not None
            else "The latest process outcome is unknown because no exit code was recorded."
        )
        return _reply(
            what
            + f" Project totals are {stats['passed']} clean exits, {stats['failed']} failed exits and {stats['unknown']} unknown outcomes.",
            [s["end"] for s in sessions],
        )
    keywords = _keywords(q)
    if keywords and not re.search(
        r"\b(repeat\w*|recur\w*|problem\w*|issue\w*|diagnostic\w*|faults?)\b", q
    ):
        if match and (
            match["label"].casefold() in q
            or all(w in match["label"].casefold() for w in keywords)
        ):
            return _describe(match, pages)
        hits = pages.search(" ".join(keywords[:10])[:600], limit=4)
        if hits:
            reply = _reply(
                "The closest recorded passage reads “" + hits[0]["excerpt"] + "”.",
                [h["id"] for h in hits],
            )
            reply["excerpts"] = {h["id"]: h["excerpt"] for h in hits}
            return reply
    if match:
        return _describe(match, pages)
    if re.search(
        r"\b(warn\w*|problems?|issues?|repeat\w*|errors?|fail\w*|diagnostic\w*|recur\w*|faults?)\b",
        q,
    ):
        level = (
            "warning"
            if "warn" in q
            else "error"
            if "error" in q or "fail" in q
            else None
        )
        node = next(
            (
                nodes[t["node"]]
                for t in study["topics"]
                if not level or nodes[t["node"]]["level"] == level
            ),
            None,
        )
        if node:
            return _describe(node, pages)
        return _reply(
            "No matching diagnostic is visible in this recording. Unobserved problems are unknown.",
            [s["end"] for s in sessions],
            "diagnostic",
        )
    if keywords and re.search(r"\b(?:about|on the subject of)\b", q):
        return _reply(
            "That subject is unknown. Try a file name, a check name or words from the recording.",
            [],
        )
    return _reply(
        " ".join(p["text"] for p in view["summary"]),
        [r for p in view["summary"] for r in p["refs"]],
    )


def _apply(guide, result, evidence):
    if not isinstance(result, dict) or set(result) != {"lesson", "practice", "sources"}:
        raise ValueError("unexpected lesson")
    refs = result["sources"]
    if (
        not isinstance(refs, list)
        or not 1 <= len(refs) <= 8
        or any(type(i) is not int or not 1 <= i <= len(evidence) for i in refs)
    ):
        raise ValueError("invalid sources")
    for key, size in (("lesson", 1200), ("practice", 360)):
        value = result[key]
        if (
            not short(value)
            or len(value) > size
            or text(value) != value
            or re.search(r"[<>]|https?://", value)
            or re.search(
                r"(?i)\b(?:task|work|project|solution)\s+(?:(?:was|is|has|had|fully|clearly)\s+)*(?:success\w*|succeeded|passed|correct|complete\w*|failed)\b",
                value,
            )
            or (key == "practice" and not value.strip().endswith(("?", "？", "؟")))
        ):
            raise ValueError("unsupported lesson")
    guide.update(
        source="model",
        principle=guide["lesson"],
        unverified=True,
        lesson=result["lesson"].strip(),
        practice=result["practice"].strip(),
        model_refs=list(dict.fromkeys(evidence[i - 1]["id"] for i in refs)),
    )


def ask(pages, req):
    q = req.get("question")
    history = req.get("history", [])
    mode = req.get("mode", "guide")
    if (
        req.keys() - _ALLOWED
        or mode not in ("guide", "model")
        or not isinstance(history, list)
        or len(history) > 4
    ):
        raise ValueError("unsupported tutor request")
    if any(
        not isinstance(v, str) or not v.strip() or len(v) > 1200 for v in [q, *history]
    ):
        raise ValueError("expected a short question")
    query = text(q.strip())
    previous = [text(v.strip()) for v in history]
    followup = re.compile(
        r"(?i)(why|how|then what|what next|explain( that| more)?|tell me more|and then|go on|what about that)[?!. ]*"
    )
    context = next(
        (s for s in reversed([*previous, query]) if not followup.fullmatch(s)), query
    )
    guide = _guide(pages, context.casefold(), req.get("focus"))
    passages = guide.pop("excerpts", {})
    if mode == "model" and guide["refs"]:
        evidence = []
        seen = set()
        for e in pages.resolve(guide["refs"]):
            excerpt = passages.get(e["id"], e["summary"])[:240]
            key = (e["kind"], e["status"], excerpt)
            if key in seen:
                continue
            seen.add(key)
            evidence.append({**e, "excerpt": excerpt})
            if len(evidence) == 4:
                break
        excerpts = [
            {
                "source": i,
                "kind": e["kind"],
                "status": e["status"],
                "excerpt": e["excerpt"],
            }
            for i, e in enumerate(evidence, 1)
        ]
        try:
            result, usage = local.answer(
                query, [p[:256] for p in previous[-2:]], guide["text"][:900], excerpts
            )
            if usage:
                guide["usage"] = usage
            _apply(guide, result, evidence)
        except (OSError, ValueError, TypeError, RecursionError, OverflowError):
            guide["fallback"] = True
    return guide
