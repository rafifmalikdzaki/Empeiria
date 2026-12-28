"""The reader trusts no attempt-level data, including during an active evaluation."""

import copy
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from faultbook.workbench import dispatch
from studies import transfer
from tests.support import PrivateHome


class TransferReport(PrivateHome):
    @classmethod
    def setUpClass(cls):
        # Build a synthetic completion in memory, using only public rehearsal tasks.
        scores = transfer.rehearsal()
        del scores["uses_model"]
        scores.update(
            status="complete",
            final=True,
            verified_sample_count=1296,
            review_minutes=0.0,
            estimated_timeouts=0,
            sha256="a" * 64,
            attempts_sha256="b" * 64,
            rejected={
                arm: plan["rejected"] for arm, plan in transfer.learn([]).items()
            },
        )
        cls.fixture = scores

    def setUp(self):
        super().setUp()
        folder = self.home / "study" / "transfer"
        folder.mkdir(parents=True, mode=0o700)
        self.file = folder / "completion.json"
        self.file.touch(mode=0o600)
        (folder / "seed.json").symlink_to(folder / "never-open")
        (folder / "attempt-0001.json").symlink_to(folder / "never-open")

    def report(self, data):
        self.file.write_text(json.dumps(data))
        return dispatch({"op": "studies"})["transfer"]

    def test_completion_exposes_aggregate_sample_counts_and_paired_effects_only(self):
        view = self.report({**self.fixture, "unrelated": "private value"})
        self.assertTrue(view["complete"])
        self.assertEqual(view["verified_sample_count"], 1296)
        self.assertEqual(view["projects"], 12)
        self.assertEqual(view["primary"], view["by_worker"]["C"]["full_vs_reported"])
        self.assertIn("vs_baseline", view["overall"]["evidence_free"])
        self.assertNotIn("private value", str(view))
        self.assertNotIn("sha256", str(view))
        self.assertNotIn("attempt-", str(view))

    def export(self, digest, *args):
        return subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "reports.transfer",
                *(["--expected-sha256", digest] if digest is not None else []),
                *args,
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )

    def test_comparison_copies_only_verified_aggregates_into_a_separate_ledger(self):
        self.report({**self.fixture, "trace": "private attempt text"})
        target = self.root / "target"
        local = target / "study" / "transfer"
        local.mkdir(mode=0o700, parents=True)
        local.parent.chmod(0o700)
        for marker in ("opened", "aborted", "attempt-0001"):
            (local / (marker + ".json")).write_bytes(b"untouched")
        before = sorted((p.name, p.read_bytes()) for p in local.iterdir())
        result = self.export("a" * 64, "--save-comparison", target)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(str(target), result.stdout)
        path = local.parent / "transfer-comparison.json"
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.stat().st_nlink, 1)
        self.assertNotIn("private attempt text", path.read_text())
        self.assertEqual(json.loads(path.read_text()), self.fixture)
        with patch.dict(os.environ, FAULT_LEDGER_HOME=str(target)):
            view = dispatch({"op": "studies"})
            self.assertEqual(view["transfer"]["status"], "aborted")
            self.assertEqual(view["transfer"]["attempts"], 1)
            self.assertTrue(view["comparison"]["complete"])
            self.assertEqual(view["comparison"]["attempts"], 1080)
            self.assertNotIn("sha256", str(view))
        self.assertEqual(
            before, sorted((p.name, p.read_bytes()) for p in local.iterdir())
        )
        self.assertNotIn("comparison", dispatch({"op": "studies"}))
        self.assertEqual(
            self.export("a" * 64, "--save-comparison", target).returncode, 2
        )
        self.assertEqual(json.loads(path.read_text()), self.fixture)

    def test_bad_copy_never_publishes_or_overwrites_a_result(self):
        target = self.root / "target"
        study = target / "study"
        study.mkdir(mode=0o700, parents=True)
        proxy = self.root / "link"
        proxy.symlink_to(target, target_is_directory=True)
        self.report(self.fixture)
        for candidate, expected in (
            (target, "c" * 64),
            (target, None),
            (self.home, "a" * 64),
            (proxy, "a" * 64),
            ("relative", "a" * 64),
        ):
            result = self.export(expected, "--save-comparison", candidate)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(result.stdout)
        self.report({**self.fixture, "attempts": 1079})
        self.assertEqual(
            self.export("a" * 64, "--save-comparison", target).returncode, 2
        )
        self.assertEqual(list(study.iterdir()), [])
        self.report(self.fixture)
        (study / "transfer-comparison.json").symlink_to(self.file)
        original = self.file.read_bytes()
        self.assertEqual(
            self.export("a" * 64, "--save-comparison", target).returncode, 2
        )
        self.assertEqual(self.file.read_bytes(), original)
        self.assertFalse((self.home / "study" / "transfer-comparison.json").exists())

    def test_concurrent_exports_publish_one_complete_copy_without_temp_files(self):
        target = self.root / "target"
        study = target / "study"
        study.mkdir(mode=0o700, parents=True)
        self.report(self.fixture)

        def save():
            return self.export("a" * 64, "--save-comparison", target).returncode

        study.chmod(0o755)
        self.assertEqual(save(), 2)
        study.chmod(0o700)
        with ThreadPoolExecutor(max_workers=3) as pool:
            pending = [pool.submit(save) for _ in range(3)]
        self.assertEqual(sorted(f.result() for f in pending), [0, 2, 2])
        (path,) = study.iterdir()
        self.assertEqual(path.name, "transfer-comparison.json")
        self.assertEqual(json.loads(path.read_text()), self.fixture)
        self.assertEqual(path.stat().st_nlink, 1)

    def test_bad_comparison_cannot_override_local_results(self):
        local = self.report(self.fixture)
        path = self.home / "study" / "transfer-comparison.json"
        bad = {"complete": False, "attempts": 0, "status": "inconsistent"}

        def check():
            result = dispatch({"op": "studies"})
            self.assertEqual(result["transfer"], local)
            self.assertEqual(result.get("comparison"), bad)

        path.symlink_to(self.file)
        check()
        path.unlink()
        path.touch(mode=0o600)
        for text in (
            "{",
            "[" * 1400,
            "x" * 65537,
            json.dumps({**self.fixture, "verified_sample_count": 1295}),
            json.dumps({**self.fixture, "final": False}),
        ):
            path.write_text(text)
            check()
        path.write_text(self.file.read_text())
        path.chmod(0o644)
        check()

    def test_markdown_preserves_worker_and_resource_rows_without_private_data(self):
        self.report({**self.fixture, "instruction": "unrelated private trace"})
        result = self.export("a" * 64)
        self.assertEqual(result.returncode, 0, result.stderr)
        text = result.stdout
        self.assertIn("1,296 verified worker runs", text)
        self.assertIn(self.fixture["verdict"], text)
        self.assertIn("C (held out)", text)
        self.assertIn("0.0 pp", text)
        self.assertIn("21/72", text)
        self.assertIn("63/216", text)
        self.assertEqual(text.count("| Syntax only |"), 8)
        self.assertIn("0 safety failures", text)
        self.assertNotIn("private trace", text)
        self.assertNotIn("a" * 64, text)
        self.assertNotIn("b" * 64, text)

    def test_export_requires_the_expected_approval_and_a_complete_summary(self):
        for data, digest in [
            (self.fixture, "c" * 64),
            ({**self.fixture, "attempts": 99}, "a" * 64),
            (self.fixture, "input"),
        ]:
            self.report(data)
            result = self.export(digest)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn(digest, result.stderr)
        self.file.unlink()
        (self.file.parent / "opened.json").touch(mode=0o600)
        result = self.export("a" * 64)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertFalse(self.file.exists())

    def test_chart_uses_only_aggregate_points_and_keeps_the_held_out_worker_first(self):
        # Exercise gains, losses and a tie on invented counts, with no raw attempts.
        doc = copy.deepcopy(self.fixture)
        doc["private"] = "<script>private trace</script>"
        for group, change in (("C", 12), ("A", -6), ("B", 0), ("All", 6)):
            scores = doc["overall"] if group == "All" else doc["by_worker"][group]
            row = scores["full"]
            n = row["n"]
            row["passed"] += change
            row["success"] = row["passed"] / n
            row["breakages"] = 6 if group in ("A", "All") else 0
            row["vs_baseline"] = scores["full_vs_reported"] = {
                "estimate": change / n,
                "interval": [(change - 6) / n, (change + 6) / n],
            }
        doc["primary"] = doc["by_worker"]["C"]["full_vs_reported"]
        doc["verdict"] = (
            "Positive paired difference on the held-out worker for these generated tasks."
        )
        self.assertTrue(self.report(doc)["complete"])
        result = self.export("a" * 64, "--chart")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, self.export("a" * 64, "--chart").stdout)
        for forbidden in ("private trace", "script>", "href=", "a" * 64, "b" * 64):
            self.assertNotIn(forbidden, result.stdout)
        svg = ET.fromstring(result.stdout)
        ns = "{http://www.w3.org/2000/svg}"
        self.assertEqual(svg.attrib["role"], "img")
        self.assertIn("95%", svg.findtext(ns + "desc"))
        points = [float(dot.attrib["cx"]) for dot in svg.iter(ns + "circle")]
        self.assertEqual(len(points), 4)
        held, dev_a, zero, all_workers = points
        self.assertLess(dev_a, zero)
        self.assertLess(zero, all_workers)
        self.assertLess(all_workers, held)
        self.assertAlmostEqual(held - zero, 2 * (zero - dev_a), places=1)
        text = " ".join(svg.itertext())
        for label in ("33/72", "21/72", "+16.7", "+8.3", "+25.0", "-8.3", "69/216"):
            self.assertIn(label, text)
        self.assertLess(text.index("Worker C"), text.index("Worker A"))

    def test_chart_never_publishes_incomplete_or_mismatched_scores(self):
        for doc, digest in (
            (self.fixture, "c" * 64),
            ({**self.fixture, "attempts": 1079}, "a" * 64),
        ):
            self.report(doc)
            result = self.export(digest, "--chart")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("No matching complete transfer receipt", result.stderr)

    def test_inconsistent_or_unfinished_receipts_never_expose_scores(self):
        rejected = self.fixture["rejected"]["full"][0]
        for path, value in [
            ("verified_sample_count", 1295),
            ("attempts", 1079),
            ("final", 1),
            ("by_worker", ["A", "B", "C"]),
            ("verdict", "All workers agreed with the harness."),
            ("projects", 13),
            ("status", "rehearsal"),
            ("sha256", "invalid"),
            ("primary.estimate", 0.5),
            ("overall.full.n", True),
            ("by_worker.A.reported.n", 71),
            ("by_worker.C.extra_sampling.input", 222),
            ("overall.full.safety_failures", 1),
            ("overall.baseline.timeouts", 220),
            ("overall.baseline.success", 0.99),
            ("overall.full.breakages", 250),
            ("overall.full.vs_baseline.interval", [0.9, -0.8]),
            ("overall.baseline.vs_baseline.interval", [0, 1 / 216]),
            ("by_worker.B.full.vs_baseline.interval", [0, 0.001]),
            ("overall.full_vs_reported.estimate", -0.7),
            ("by_worker.B.evidence_free.seconds", -1),
            ("by_worker.C.full.output", 512 * 72 + 1),
            ("by_worker.B.reported.recurrences_per_100", 20.3),
            ("overall.reported.extra", "secret key"),
            ("rejected.reported", [{"check": "stale", "reason": 1}]),
            ("rejected.reported", []),
            ("rejected.full", [rejected, rejected]),
            ("rejected.extra_sampling", [rejected]),
        ]:
            with self.subTest(path=path):
                result = copy.deepcopy(self.fixture)
                *parents, key = path.split(".")
                node = result
                for field in parents:
                    node = node[field]
                node[key] = value
                self.assertEqual(
                    self.report(result),
                    {"complete": False, "attempts": 0, "status": "inconsistent"},
                )

    def test_invalid_attempts_cannot_contribute_a_selected_patch_to_repeat_counts(self):
        result = copy.deepcopy(self.fixture)
        # Give one invalid attempt a recurrence, preserving the worker sums.
        row = result["by_worker"]["C"]["reported"]
        overall = result["overall"]["reported"]
        invalid = row["n"] - round(row["recurrences_per_100"] * row["n"] / 100) + 1
        row["invalid"] = overall["invalid"] = invalid
        self.assertEqual(self.report(result)["status"], "inconsistent")
        row["invalid"] = overall["invalid"] = invalid - 1
        self.assertTrue(self.report(result)["complete"])

    def test_unreadable_and_conflicting_completion_keep_other_studies_available(self):
        self.file.write_text("{")
        view = dispatch({"op": "studies"})
        self.assertEqual(view["transfer"]["status"], "inconsistent")
        self.assertIn("capture", view)
        (self.file.parent / "aborted.json").touch(mode=0o600)
        self.assertEqual(self.report(self.fixture)["status"], "inconsistent")
