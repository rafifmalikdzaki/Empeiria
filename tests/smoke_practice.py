"""Check deferred practice in a disposable copy of a prepared example lab."""

import argparse
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from diagnose.examples import CASES
from ledger import journal
from teach import exercises


def try_case(row, who, index):
    key = row["id"]
    start = exercises.open_case(key, who)
    assert start["step"] == "diagnose"
    assert not {"answer", "solution", "reflection", "test"}.intersection(start)
    state = exercises.submit(
        key, who, "Synthetic prediction", start["event_id"], "Test a registered input"
    )
    assert "solution" not in state and state["step"] == "test"
    assert len(state["probes"]) == 3
    actual = exercises.probe(key, who, index)
    assert actual["step"] == "reflect"
    assert actual["test"]["process_exit"] == 0
    assert actual["test"]["exit_code"] in (0, 1)
    if index == 0:
        assert actual["test"]["exit_code"] == 1
        assert actual["test"]["output"] == start["symptom"]
    assert actual["solution"]["alternative"]["reason"]
    assert actual["solution"]["fixed"]["rate"] == 1
    assert actual["solution"]["after"]["rate"] == 0
    assert actual["solution"]["before"]["rate"] == 1
    done = exercises.reflect(key, who, "Synthetic comparison")
    assert done["step"] == "complete"
    return done


def exercise():
    primary = "workflow-test"
    rows = exercises.list_cases(primary)
    assert len(rows) == len(CASES) == 10 and not exercises.missing()
    assert not journal.latest("answers")
    now = time.time()
    with patch("teach.exercises.time.time", return_value=now):
        for row in rows:
            done = try_case(row, primary, 0)
            assert done["due_at"] == now + 604800
            assert done["follow_up"] and done["follow_up"] != row["id"]
    with patch("teach.exercises.time.time", return_value=now + 604799):
        assert len(exercises.list_cases(primary)) == 10
    with patch("teach.exercises.time.time", return_value=now + 604800):
        due = [r for r in exercises.list_cases(primary) if r["review_of"]]
        assert len(due) == 10
        assert {r["review_of"] for r in due} == {r["id"] for r in rows}
        for row in due:
            done = try_case(row, primary, 1)
            assert done["due_at"] is None and done["follow_up"] is None
    with patch("teach.exercises.time.time", return_value=now + 2 * 604800):
        prior = exercises.list_cases(primary)
        assert len(prior) == 20 and all(r["step"] == "complete" for r in prior)
    for row in rows:
        try_case(row, "independent-test", 2)
    assert len(journal.latest("answers")) == 30
    return {
        "cases": len(rows),
        "rechecked_replay_trials": sum(
            len(r["trials"]) for r in exercises._available().values()
        ),
        "probes": 30,
        "simulated_due_attempts": len(due),
        "human_participants": 0,
    }


def main():
    if not __debug__:
        raise RuntimeError("run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(os.environ.get("FAULT_LEDGER_HOME", Path.home() / ".fault-ledger"))
    parser.add_argument("--lab", type=Path, default=root / "study" / "lab")
    lab = parser.parse_args().lab
    if lab.is_symlink() or not lab.is_dir():
        raise ValueError("prepare a local lab first")
    with tempfile.TemporaryDirectory(prefix="practice-check-") as folder:
        target = Path(folder)
        for area in ("events", "review"):
            if (lab / area).is_symlink():
                raise ValueError("regular source directories required")
            (target / area).mkdir(mode=0o700)
        sources = [lab / "review" / f"{name}.jsonl" for name in ("faults", "replays")]
        sources.extend((lab / "events").glob("*.jsonl"))
        for src in sources:
            if src.is_symlink() or not src.is_file():
                raise ValueError("regular example records required")
            shutil.copy(src, target / src.relative_to(lab))
        with patch.dict(os.environ, FAULT_LEDGER_HOME=folder):
            print(json.dumps(exercise()))


if __name__ == "__main__":
    main()
