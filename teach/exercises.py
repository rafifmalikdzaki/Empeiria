"""Do not return an answer key, hint or model response before the learner tests a prediction."""

import time

from diagnose import replay
from diagnose.examples import CASES
from faultbook import runs
from ledger import journal, labels, library

from .alternatives import alternative


def _verified(data, fault, case):
    """Require a complete matched trace, including the passing controls."""
    config = data["manifest"]
    replay.container_command(config["image"])
    if (
        not data["supported"]
        or data["status"] != "fix verified"
        or replay.manifest(case, config["image"]) != config
        or data["run_id"] != fault["run"]["session_id"]
        or fault["run"]["agent"] != "practice"
        or fault["cause"]["hypothesis"] != case.cause
        or fault["working_fix"] != case.working
    ):
        return False
    run = runs.read(data["run_id"], "practice")
    trials = data["trials"]
    n, remainder = divmod(len(trials), 3)
    if (
        remainder
        or not 3 <= n <= 10
        or run.incomplete
        or run.exit_code != 1
        or len(run.rows) != len(trials) + 2
        or run.rows[0]["kind"] != "run_start"
        or run.rows[0]["data"]["checkpoint"] != config
        or run.rows[0]["data"]["example"] != data["case"]
        or run.rows[-1]["kind"] != "run_end"
        or fault["evidence"][0]["event_id"] != trials[1]["event_id"]
    ):
        return False

    expected = replay.compare([True] * n, [False] * n, [True] * n)
    if any(data[key] != value for key, value in expected.items()):
        return False
    for i, (trial, row) in enumerate(zip(trials, run.rows[1:-1])):
        phase = ("before", "after", "fixed")[i % 3]
        code = 1 if phase == "after" else 0
        if (
            row["kind"] != "check"
            or row["status"] != ("error" if code else "ok")
            or trial["event_id"] != row["event_id"]
            or trial["time"] != row["time"]
            or trial["output"] != row["data"]["text"]
            or trial["phase"] != phase
            or trial["repeat"] != i // 3 + 1
            or type(trial["exit_code"]) is not int
            or trial["exit_code"] != code
            or type(trial["process_exit"]) is not int
            or trial["process_exit"] != 0
            or any(
                trial[k] != row["data"][k]
                for k in ("phase", "repeat", "exit_code", "process_exit")
            )
        ):
            return False
    return True


def _available():
    valid = {
        r["fault_id"]: r
        for r in library.active()
        if r["status"] == "fix verified" and r["cause"]["tested_by_replay"]
    }
    available = {}
    seen = set()
    for data in journal.latest("replays"):
        try:
            key = data["fault_id"]
            name = data["case"]
            if name in seen or name not in CASES or key not in valid:
                continue
            if _verified(data, valid[key], CASES[name]):
                available[key] = data
                seen.add(name)
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            # A stale reference must not authorize a reveal or hide other cases.
            continue
    return available


def missing():
    verified = {r["case"] for r in _available().values()}
    return [name for name in CASES if name not in verified]


def _progress(key, who):
    item = labels.uid(key, labels.reviewer(who))
    return next(
        (a for a in journal.latest("answers") if a["record_id"] == item),
        {
            "record_id": item,
            "fault_id": key,
            "learner": who,
            "step": "diagnose",
            "version": 0,
        },
    )


def _slots(who):
    """One original per verified fault, plus one fresh attempt per due pair."""
    labels.reviewer(who)
    available = _available()
    by_name = {data["case"]: data for data in available.values()}
    slots = {key: (data, None) for key, data in available.items()}
    now = time.time()
    for source, data in available.items():
        previous = _progress(source, who)
        due = previous.get("due_at")
        target = by_name.get(CASES[data["case"]].related)
        if previous["step"] == "complete" and due is not None and now >= due and target:
            key = "repeat-" + labels.uid(source, target["fault_id"])
            slots[key] = (target, source)
    return slots


def _get(key, who):
    slot = _slots(who).get(key)
    if slot is None:
        raise ValueError("select a supported case")
    data, source = slot
    return data, CASES[data["case"]], source


def list_cases(who):
    result = []
    for key, (data, source) in _slots(who).items():
        case = CASES[data["case"]]
        state = _progress(key, who)
        result.append(
            {
                "id": key,
                "review_of": source,
                "title": case.title,
                "task": case.task,
                "step": state["step"],
                "due_at": state.get("due_at"),
                "follow_up": state.get("follow_up"),
            }
        )
    return result


def open_case(key, who):
    data, case, source = _get(key, who)
    state = _progress(key, who)
    # Only public registered code and outputs are eligible. Do not show private trace context.
    run = runs.read(data["run_id"], "practice")
    trial = next(t for t in data["trials"] if t["phase"] == "after")
    event = next((r for r in run.rows if r["event_id"] == trial["event_id"]), None)
    if (
        not event
        or event["status"] != "error"
        or event["data"]["text"] != trial["output"]
    ):
        raise ValueError("missing evidence")
    view = {
        "title": case.title,
        "task": case.task,
        "code": case.broken,
        "symptom": trial["output"],
        "event_id": event["event_id"],
        "fault_id": data["fault_id"],
        "review_of": source,
        "step": state["step"],
    }
    if state["step"] != "diagnose":
        view.update(
            answer=state["answer"],
            probes=[f"pick{tuple(args)!r}" for args, _ in case.probes],
        )
    if state["step"] in ("reflect", "complete"):
        view.update(
            test=state["test"],
            solution={
                "cause": case.cause,
                "alternative": alternative(data["case"]),
                "code": case.working,
                "before": data["before"],
                "after": data["after"],
                "fixed": data["fixed"],
            },
        )
    if state["step"] == "complete":
        view.update({k: state[k] for k in ("reflection", "due_at", "follow_up")})
    return view


def _move(key, who, from_step, to_step, **fields):
    data, _, source = _get(key, who)
    previous = _progress(key, who)
    if previous["step"] != from_step:
        raise ValueError("complete the current step first")
    journal.add(
        "answers",
        previous["record_id"],
        {
            **previous,
            **fields,
            "fault_id": data["fault_id"],
            "review_of": source,
            "step": to_step,
        },
        expected=previous["version"],
    )
    return open_case(key, who)


def _answer(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 1600:
        raise ValueError("a short answer is required")
    return value.strip()


def submit(key, who, cause, evidence, next_test):
    answer = {
        "cause": _answer(cause),
        "evidence": _answer(evidence),
        "next_test": _answer(next_test),
    }
    return _move(key, who, "diagnose", "test", answer=answer)


def probe(key, who, index):
    if (
        _progress(key, who)["step"] != "test"
        or type(index) is not int
        or not 0 <= index < 3
    ):
        raise ValueError("choose a test after submitting a diagnosis")
    data, case, _ = _get(key, who)
    outcome = replay.execute(data["manifest"]["image"], case, "after", index)
    return _move(key, who, "test", "reflect", test={"index": index, **outcome})


def reflect(key, who, reflection):
    _, case, source = _get(key, who)
    follow_up = None
    if source is None:
        follow_up = next(
            (k for k, d in _available().items() if d["case"] == case.related), None
        )
    return _move(
        key,
        who,
        "reflect",
        "complete",
        reflection=_answer(reflection),
        due_at=time.time() + 7 * 86400 if source is None else None,
        follow_up=follow_up,
    )
