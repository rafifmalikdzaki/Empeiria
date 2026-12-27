import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from faultbook import store


class PrivateHome(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "home"
        env = patch.dict(os.environ, FAULT_LEDGER_HOME=str(self.home))
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("FAULT_RUN_ID", None)
        self.rows = []

    def send(
        self,
        kind,
        status="unknown",
        *,
        agent="demo",
        run="sample",
        capture="event",
        **data,
    ):
        row = store.event(agent, run, kind, status, capture, data=data)
        self.rows.append(row)
        store.append(row)
        return row
