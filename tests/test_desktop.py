import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

from tests.support import PrivateHome

DESKTOP = Path(__file__).resolve().parents[1] / "desktop"


class DesktopEngine(PrivateHome):
    def test_frozen_archive_works_without_checkout_or_environment(self):
        bundle = self.root / "engine.pyz"
        args = [
            sys.executable,
            "-I",
            "-B",
            str(DESKTOP / "scripts/pack.py"),
            str(bundle),
        ]
        subprocess.run(args, check=True, cwd=self.root, capture_output=True)
        with ZipFile(bundle) as archive:
            entries = archive.namelist()
            self.assertNotIn(".env", entries)
            self.assertFalse(
                any(
                    "test_" in p or "studies/" in p or p.startswith("/")
                    for p in entries
                )
            )
            self.assertIn("adapters/claude/visibility.json", entries)
        self.send("output", capture="wrapper", text="WARN trial")

        def request(req):
            return subprocess.run(
                [sys.executable, "-I", "-B", str(bundle), "request"],
                cwd=self.root,
                env={
                    "PATH": "/bin:/usr/bin",
                    "HOME": str(self.root),
                    "FAULT_LEDGER_HOME": str(self.home),
                },
                capture_output=True,
                text=True,
                input=json.dumps(req),
                check=False,
                timeout=6,
            )

        response = request({"op": "inspect", "run_id": "sample"})
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual(json.loads(response.stdout)["events"][0]["level"], "warning")
        self.assertEqual(request({"op": "run", "command": "pwd"}).returncode, 2)
