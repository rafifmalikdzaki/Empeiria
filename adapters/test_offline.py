import unittest
from unittest.mock import patch

from adapters.offline import command


class Offline(unittest.TestCase):
    def test_no_writable_host_bind_and_no_inherited_secrets(self):
        for worker in "ABC":
            with patch("adapters.offline.shutil.which", return_value="/bin/echo"):
                argv = command(worker, "read sample", 17761)
            self.assertIn("--clearenv", argv)
            self.assertIn("--unshare-pid", argv)
            self.assertNotIn("--bind", argv)
            self.assertNotIn("--dev-bind", argv)
            self.assertNotIn("/home", argv)
            self.assertNotIn("/var/run", argv)
            self.assertIn("read sample", argv)
            self.assertIn("127.0.0.1:17761", " ".join(argv))
        with self.assertRaises(ValueError):
            command("../", "x", 8000)
