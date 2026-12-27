import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from faultbook import runs
from faultbook.workbench import dispatch
from improve import checks, trials
from ledger import journal, library
from tests.support import PrivateHome


class Trial(PrivateHome):
    def linked(self, n, answer="report absent", code=0):
        key, task = f"worker-{n}", f"item-{n}"
        self.send("run_start", run=key)
        self.send("message", run=key, role="final", text=answer)
        self.send("run_end", "ok" if not code else "error", run=key, exit_code=code)
        self.send("check", "error", run=task, agent="task", text="observed failure")
        self.send(
            "message", run=task, agent="task", role="final", text=answer, source_run=key
        )
        return runs.read(task)

    def group(self):
        invalid = [trials.record_invalid(self.linked(i)) for i in range(3)]
        self.assertEqual(len({i["group_id"] for i in invalid}), 1)
        self.assertTrue(
            all(i["agent_reported"] is None and not i["human_label"] for i in invalid)
        )
        return invalid[0]["group_id"]

    def test_ignore_success_and_mismatched_or_ambiguous_links(self):
        good = self.linked("good", '{"report":"done","issues":[]}')
        failed = self.linked("failed", code=2)
        for task in (failed, good):
            with self.assertRaises(ValueError):
                trials.record_invalid(task)
        other = self.linked("other")
        other.rows[-1]["data"]["text"] = "different"
        with self.assertRaises(ValueError):
            trials.record_invalid(other)
        self.assertEqual(library.active(), [])

    def test_explicit_approval_and_verified_source_only(self):
        key = self.group()
        with self.assertRaises(ValueError):
            trials.execute(key, "")
        row = library.active()[0]
        library.revise(row["fault_id"], row["version"], {"status": "retired"})
        with self.assertRaises(ValueError):
            trials.execute(key, "operator")
        self.assertFalse((self.home / "study").exists())

    def test_isolated_branch_records_all_conditions_and_cli_rollback(self):
        key = self.group()
        edit = trials.execute(key, "tester")
        self.assertEqual(edit["version"], 2)
        self.assertNotEqual(edit["candidate"], edit["parent_harness"])
        self.assertEqual(
            set(edit["conditions"]),
            {"baseline", "full", "extra_sampling", "evidence_free"},
        )
        self.assertFalse(edit["result"]["released"])
        self.assertNotEqual(edit["result"]["scope"], "shared")
        self.assertIn("def accept", edit["editor_input"])
        self.assertEqual(len(edit["references"]), 3)
        self.assertTrue(all(len(r["events"]) == 2 for r in edit["references"]))
        self.assertEqual(journal.rows("edits")[0]["result"], None)
        driver = Path(__file__).resolve().parents[1] / "empeiria.py"
        reply = subprocess.run(
            [sys.executable, str(driver), "rollback", edit["edit_id"]],
            check=True,
            capture_output=True,
            env=os.environ,
        )
        self.assertEqual(json.loads(reply.stdout)["state"], "rolled back")
        self.assertEqual(journal.latest("edits")[0]["version"], 3)
        self.assertEqual(
            (self.home / "study" / edit["edit_id"] / checks.TARGET).read_text(),
            checks.BASELINE,
        )
        with self.assertRaises(ValueError):
            trials.rollback(edit["edit_id"])

    def test_desktop_collects_only_linked_invalid_reports_and_requires_fresh_approval(
        self,
    ):
        for i in range(3):
            task = self.linked(i)
            saved = dispatch({"op": "check_report", "run_id": task.run_id})
            self.assertEqual(saved["source_task"], task.run_id)
            (draft,) = dispatch({"op": "plans"})
            self.assertEqual(draft["ready"], i == 2)
            self.assertEqual(len(draft["references"]), i + 1)
        self.assertFalse(journal.rows("edits"))
        self.assertFalse((self.home / "study").exists())
        group = draft["group"]
        proof = draft["proof"]
        request = {
            "op": "trial_start",
            "who": "tester",
            "group": group,
            "proof": proof,
            "confirmation": group,
        }
        for bad in (
            {"confirmation": ""},
            {"who": ""},
            {"proof": "stale"},
            {"scope": "lab"},
            {"scope": "example"},
            {"component": "permissions"},
            {"command": "exit 0"},
        ):
            with self.assertRaises(ValueError):
                dispatch({**request, **bad})
        self.assertFalse(journal.rows("edits"))
        first = library.active()[0]
        library.revise(first["fault_id"], first["version"], {"severity": "normal"})
        with self.assertRaises(ValueError):
            dispatch(request)
        self.assertFalse((self.home / "study").exists())
        (plan,) = dispatch({"op": "plans"})
        result = dispatch({**request, "proof": plan["proof"]})
        self.assertEqual(result["approved_by"], "tester")
        self.assertFalse(result["result"]["released"])
        self.assertEqual(result["version"], 2)
        self.assertEqual(len(result["conditions"]), 4)
        self.assertEqual(
            (self.home / "study" / result["edit_id"] / checks.TARGET).read_text(),
            checks.STRICT,
        )
        with self.assertRaises(ValueError):
            dispatch({"op": "merge", "key": result["edit_id"]})

    def test_no_activity_in_studies_before_collection_finishes(self):
        for scope in ("capture", "pilot"):
            for op in ("trial_start", "check_report"):
                with self.assertRaises(ValueError):
                    dispatch({"op": op, "scope": scope})
        self.assertFalse(self.home.exists())

    def test_never_discards_failed_observation(self):
        with patch.object(checks, "exercise", side_effect=OSError("not available")):
            item = trials.execute(self.group(), "tester")
        self.assertFalse(item["result"]["accepted"])
        self.assertEqual(item["state"], "failed")
        self.assertIn("trial execution failed", item["result"]["reasons"])
        self.assertEqual(len(journal.rows("edits")), 2)
        with self.assertRaises(ValueError):
            trials.rollback("../outside")
