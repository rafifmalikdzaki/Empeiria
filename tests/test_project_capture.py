"""Project hints change the private copy only."""

import json
import subprocess
import sys
from pathlib import Path

from faultbook import atif, exchange, runs
from tests.support import PrivateHome

ROOT = Path(__file__).resolve().parents[1]


class ProjectCapture(PrivateHome):
    def wrap(self, cwd, *args):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "faultrec.py"),
                "run",
                "--agent",
                "worker",
                *args,
                "--",
                sys.executable,
                "-c",
                "print(17); raise SystemExit(9)",
            ],
            cwd=cwd,
            capture_output=True,
            check=False,
            timeout=6,
        )
        self.assertEqual(
            (result.returncode, result.stdout, result.stderr), (9, b"17\n", b"")
        )
        return runs.read(runs.catalog()[0]["run_id"])

    def checkout(self, name):
        repo = self.root / name / "Calendar"
        (repo / "lib").mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        return repo

    def test_wrapper_uses_checkout_identity_across_subfolders_without_saving_paths(
        self,
    ):
        repo = self.checkout("one")
        first = self.wrap(repo)
        again = self.wrap(repo / "lib")
        other = self.wrap(self.checkout("two"))
        a, b, c = [r.rows[0]["data"] for r in (first, again, other)]
        self.assertEqual(a["project"], "Calendar")
        self.assertRegex(a["checkout_id"], "^[0-9a-f]{24}$")
        self.assertEqual(a["checkout_id"], b["checkout_id"])
        self.assertNotEqual(a["checkout_id"], c["checkout_id"])
        self.assertNotIn(str(self.root), json.dumps(first.rows))

    def test_register_checkout_before_starting_capture(self):
        repo = self.checkout("registration")

        def register(cwd):
            return subprocess.run(
                [sys.executable, "-B", str(ROOT / "empeiria.py"), "project-here"],
                cwd=cwd,
                capture_output=True,
                check=False,
                timeout=6,
            )

        self.assertEqual(register(self.root).returncode, 2)
        self.assertFalse(self.home.exists())
        result = register(repo)
        self.assertEqual(result.returncode, 0)
        first = json.loads(result.stdout)
        self.assertEqual(first["name"], "Calendar")
        self.assertEqual(first["sessions"], 0)
        self.wrap(repo)
        second = json.loads(register(repo / "lib").stdout)
        self.assertEqual(second["id"], first["id"])
        self.assertEqual(second["sessions"], 1)
        self.assertEqual(second["version"], 1)
        self.assertNotIn(
            str(repo), (self.home / "review" / "projects.jsonl").read_text()
        )
        from faultbook.workbench import dispatch

        with self.assertRaises(ValueError):
            dispatch({"op": "project_here", "path": str(repo)})

    def test_explicit_label_overrides_checkout_and_survives_atif(self):
        run = self.wrap(self.checkout("code"), "--project", "Calendar mobile")
        data = run.rows[0]["data"]
        self.assertEqual(data["project"], "Calendar mobile")
        self.assertNotIn("checkout_id", data)
        (restored,) = atif._read(exchange.render(run).encode())
        start = next(restored.rows())
        self.assertEqual(start["data"]["project"], "Calendar mobile")
        self.assertEqual(run.exit_code, 9)

    def test_absent_or_sensitive_label_never_changes_child_process(self):
        for args in (
            [],
            ["--project", "password=fake-value"],
            ["--project", "../file"],
        ):
            with self.subTest(args=args):
                run = self.wrap(self.root, *args)
                self.assertNotIn("project", run.rows[0]["data"])
                self.assertNotIn("fake-value", json.dumps(run.rows))

    def test_project_for_a_hook_without_a_wrapper_is_explicit(self):
        p = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "faultrec.py"),
                "hook",
                "--agent",
                "worker",
                "--project",
                "Calendar",
            ],
            input=json.dumps(
                {
                    "hook_event_name": "Stop",
                    "session_id": "s",
                    "last_assistant_message": "ready",
                }
            ),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(p.returncode, 0)
        self.assertEqual(runs.read("s").rows[0]["data"]["project"], "Calendar")
