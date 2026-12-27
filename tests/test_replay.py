from unittest.mock import patch

from detect.rules import analyze
from diagnose import replay
from diagnose.examples import CASES
from faultbook import runs
from ledger import journal, library
from tests.support import PrivateHome


class Replay(PrivateHome):
    def test_no_manifest_never_executes_trace(self):
        self.send("tool_result", "error", output="ignored", command="do not run")
        run = runs.read("sample")
        item = library.record(run, analyze(run)["findings"][0])
        with patch("diagnose.replay.subprocess.run") as mock:
            result = replay.inspect(item["fault_id"])
        self.assertEqual(result["status"], "not replayable")
        self.assertIn("image", result["missing"])
        mock.assert_not_called()
        self.assertFalse(library.get(item["fault_id"])["cause"]["tested_by_replay"])

    def test_ten_different_examples_and_failure_at_checkpoint(self):
        self.assertGreaterEqual(len(CASES), 10)
        for case in CASES.values():
            self.assertNotEqual(case.broken, case.working)
            self.assertNotEqual(case.related, case.title)
            self.assertEqual(len(case.probes), 3)
            self.assertIn(case.related, CASES)
            manifest = replay.manifest(case, "sha256:" + "a" * 64)
            self.assertEqual(
                manifest["environment"], {"network": "none", "user": "65534:65534"}
            )
            self.assertIn("interpreter", manifest)
            self.assertIn("checkpoint", manifest)
            self.assertTrue(manifest["input_hash"])
        cmd = replay.container_command("sha256:" + "a" * 64)
        for x in (
            "--read-only",
            "--network=none",
            "--cap-drop=ALL",
            "--pull=never",
            "--user=65534:65534",
            "--security-opt=no-new-privileges",
        ):
            self.assertIn(x, cmd)
        for x in ("--mount", "-v", "--privileged"):
            self.assertNotIn(x, cmd)
        with self.assertRaises(ValueError):
            replay.container_command("latest")

    def test_comparison_requires_paired_observations(self):
        self.assertGreater(replay.rate([False, False, False])["interval"][1], 0)
        self.assertLess(replay.rate([True] * 3)["interval"][0], 1)
        self.assertFalse(
            replay.compare([True] * 3, [True] * 3, [True] * 3)["supported"]
        )
        self.assertTrue(
            replay.compare([True] * 3, [False] * 3, [True] * 3)["supported"]
        )
        for x in ([], [False, False, None], [False]):
            with self.assertRaises(ValueError):
                replay.compare([True] * 3, x, [True] * 3)

    def test_supported_replay_links_every_trial_and_prevents_unchecked_reveal(self):
        with (
            patch("diagnose.replay.resolve_image", return_value="sha256:" + "a" * 64),
            patch(
                "diagnose.replay.execute",
                side_effect=[
                    {"exit_code": 0, "output": "ok"},
                    {"exit_code": 1, "output": "different"},
                    {"exit_code": 0, "output": "ok"},
                ]
                * 3,
            ),
        ):
            result = replay.practice(next(iter(CASES)), 3)
        self.assertTrue(result["supported"])
        fault = library.get(result["fault_id"])
        self.assertEqual(fault["status"], "fix verified")
        self.assertTrue(fault["cause"]["tested_by_replay"])
        self.assertEqual(len(result["trials"]), 9)
        ids = {r["event_id"] for r in runs.read(fault["run"]["session_id"]).rows}
        self.assertTrue(all(x["event_id"] in ids for x in result["trials"]))
        self.assertEqual(len(journal.rows("replays")), 1)
        self.assertEqual(len(journal.rows("faults")), 3)

    def test_docker_failure_is_never_a_reproduction(self):
        with (
            patch("diagnose.replay.resolve_image", return_value="sha256:" + "a" * 64),
            patch("diagnose.replay.execute", side_effect=OSError("unavailable")),
        ):
            result = replay.practice(next(iter(CASES)), 3)
        self.assertEqual(result["status"], "not replayable")
        self.assertFalse(journal.rows("faults"))
        with self.assertRaises(ValueError):
            replay.practice("../test", 3)
