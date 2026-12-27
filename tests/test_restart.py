import hashlib
import json
import os
from unittest.mock import patch

from diagnose import restart
from faultbook import runs
from ledger import journal, labels, library
from tests.support import PrivateHome


def fixture():
    return {
        "format": "empeiria-restart/1",
        "image": "sha256:" + "a" * 64,
        "worker": "sample worker 1.0",
        "model": "deterministic",
        "interpreter": "Python 3.12.13",
        "input": {"operation": "sum", "items": [5, 7]},
        "states": {
            "before": {"offset": 0},
            "after": {"offset": 3},
            "fixed": {"offset": 0},
        },
        "expected": {"sum": 12},
        "repeats": 3,
    }


class Restart(PrivateHome):
    def make(self, config):
        self.manifest = self.root / "manifest.json"
        raw = json.dumps(config).encode()
        self.manifest.write_bytes(raw)
        self.manifest.chmod(0o600)
        self.sha = hashlib.sha256(raw).hexdigest()
        self.pin = restart.pin(self.manifest)
        self.assertNotIn("expected", self.pin)
        self.assertNotIn("items", json.dumps(self.pin))
        self.assertEqual(self.pin["manifest_sha256"], self.sha)
        point = self.send("run_start", checkpoint=self.pin)
        self.at = point["event_id"]
        error = self.send("check", "error", text="sum failed")
        self.send("run_end", "error", exit_code=1)
        run = runs.read("sample")
        item = labels.fault(
            run,
            "new",
            labels.evidence(run, [error["event_id"]]),
            "sum differs",
            "verification",
            None,
            ["rule:tool_failure"],
        )
        self.key = library.record(run, item)["fault_id"]

    def test_no_run_from_trace_alone_or_changed_state(self):
        self.make(fixture())
        with patch.object(restart, "_one") as execute:
            for digest, point in (("b" * 64, self.at), (self.sha, "missing")):
                result = restart.resume(self.key, point, self.manifest, digest)
                self.assertFalse(result["supported"])
                self.assertTrue(result["missing"])
            self.manifest.write_text(json.dumps({**fixture(), "worker": "other"}))
            self.assertFalse(
                restart.resume(self.key, self.at, self.manifest, self.sha)["supported"]
            )
            digest = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
            self.assertFalse(
                restart.resume(self.key, self.at, self.manifest, digest)["supported"]
            )
            execute.assert_not_called()
        self.assertFalse(journal.rows("replays"))
        self.assertFalse(library.get(self.key)["cause"]["tested_by_replay"])

    def test_reject_scripts_links_out_of_range_and_incomplete_metadata(self):
        path = self.root / "manifest.json"
        for fields in [
            {"image": "latest"},
            {"repeats": 1},
            {"repeats": True},
            {"states": {}},
            {"command": ["anything"]},
            {"model": ""},
            {"input": {"password": "fake-password"}},
        ]:
            path.write_text(json.dumps({**fixture(), **fields}))
            path.chmod(0o600)
            with self.assertRaises(ValueError):
                restart.pin(path)
        path.write_text(json.dumps(fixture()))
        link = self.root / "link.json"
        link.symlink_to(path)
        with self.assertRaises(OSError):
            restart.pin(link)
        link.unlink()
        os.link(path, link)
        with self.assertRaises(OSError):
            restart.pin(path)

    def test_protocol_is_stdin_only_and_verifier_never_enters_container(self):
        config = fixture()
        cmd = restart.command(config["image"])
        self.assertNotIn("12", cmd)
        for option in [
            "--network=none",
            "--pull=never",
            "--read-only",
            "--user=65534:65534",
            "--log-driver=none",
        ]:
            self.assertIn(option, cmd)
        for option in ["-v", "--mount", "--privileged"]:
            self.assertNotIn(option, cmd)
        self.assertIn("/opt/empeiria/restart", cmd)
        with patch.object(restart, "_invoke", return_value=(0, b'{"sum":12}')) as proc:
            self.assertEqual(restart._one(config, "before")["exit_code"], 0)
            sent = json.loads(proc.call_args.args[1])
            self.assertEqual(set(sent), {"input", "state"})
            self.assertNotIn("expected", sent)
        with patch.object(restart, "_invoke", return_value=(1, b'{"sum":12}')):
            self.assertEqual(restart._one(config, "before")["exit_code"], 1)
        with patch.object(restart, "_invoke", return_value=(0, b'{"sum":true}')):
            self.assertEqual(restart._one(config, "before")["exit_code"], 1)

    def test_records_restarts_and_links_verifier_outcome_to_each_event(self):
        self.make(fixture())

        def fake(_, phase):
            return {
                "exit_code": int(phase == "after"),
                "process_exit": 0,
                "output_sha256": "b" * 64,
            }

        with patch.object(restart, "_one", side_effect=fake) as execute:
            report = restart.resume(self.key, self.at, self.manifest, self.sha)
        self.assertEqual(execute.call_count, 9)
        self.assertTrue(report["supported"])
        self.assertEqual(report["source_event_id"], self.at)
        self.assertEqual(report["after"]["passed"], 0)
        self.assertEqual(report["fixed"]["attempts"], 3)
        self.assertEqual(library.get(self.key)["status"], "reproduced")
        replay = runs.read(report["run_id"], "restart")
        self.assertEqual(
            {r["event_id"] for r in replay.rows if r["kind"] == "check"},
            {t["event_id"] for t in report["trials"]},
        )
        self.assertEqual(len(journal.rows("replays")), 1)
        self.assertNotIn("items", json.dumps(replay.rows))

    def test_infrastructure_failure_does_not_turn_into_causal_support(self):
        self.make(fixture())
        with patch.object(restart, "_one", side_effect=OSError()):
            report = restart.resume(self.key, self.at, self.manifest, self.sha)
        self.assertFalse(report["supported"])
        self.assertEqual(report["status"], "not replayable")
        self.assertTrue(report["missing"])
        self.assertEqual(library.get(self.key)["status"], "hypothesis")
        self.assertEqual(journal.latest("replays")[0]["status"], "not replayable")
