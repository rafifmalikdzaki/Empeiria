import gzip
import io
import tarfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desktop.scripts import release


class LinuxRelease(unittest.TestCase):
    def test_preserves_user_flags_and_encodes_build_paths_with_spaces(self):
        env = {
            "HOME": "/home/build user",
            "CARGO_HOME": "/opt/custom cargo",
            "RUSTFLAGS": "-C opt-level=2",
        }
        repo = Path("/home/build user/sources/Empeiria")
        clean, paths = release.environment(repo, env)
        args = clean["CARGO_ENCODED_RUSTFLAGS"].split("\x1f")
        self.assertEqual(args[:2], ["-C", "opt-level=2"])
        self.assertIn("--remap-path-prefix=/home/build user=/builder", args)
        self.assertIn("--remap-path-prefix=/opt/custom cargo=/rust/cargo", args)
        self.assertIn("--remap-path-prefix=" + str(repo) + "=/empeiria", args)
        self.assertIn(b"/home/build user", paths)
        self.assertEqual(clean["CARGO_NET_OFFLINE"], "true")
        self.assertEqual(env["RUSTFLAGS"], "-C opt-level=2")
        env["CARGO_ENCODED_RUSTFLAGS"] = "-C\x1flink-arg=with spaces"
        encoded, _ = release.environment(repo, env)
        self.assertTrue(
            encoded["CARGO_ENCODED_RUSTFLAGS"].startswith(
                "-C\x1flink-arg=with spaces\x1f"
            )
        )

    def test_checks_standalone_and_decompressed_members_without_disclosing_the_match(
        self,
    ):
        def archive(name, data):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as out:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                out.addfile(info, io.BytesIO(data))
            return buf.getvalue()

        private = b"/home/test-account"
        control = archive("control", b"Package: empeiria")
        executable = b"header-BUNDLE_TYPE_VAR_UNK"
        payload = b"header-BUNDLE_TYPE_VAR_DEB"
        clean = archive("usr/bin/empeiria", payload)
        with patch.object(
            release.subprocess, "check_output", side_effect=[control, clean]
        ):
            release.verify(executable, Path("app.deb"), [private])
        for binary, metadata, contents in (
            (executable + private, control, clean),
            (executable, archive("control", private), clean),
            (executable, control, archive("usr/bin/empeiria", payload + private)),
            (executable, control, archive("usr/bin/empeiria", b"wrong build")),
            (executable, control, archive("usr/bin/other", payload)),
            (executable, control, gzip.compress(b"not a tar file")),
        ):
            with (
                self.subTest(size=len(binary)),
                patch.object(
                    release.subprocess, "check_output", side_effect=[metadata, contents]
                ),
                self.assertRaises(ValueError) as raised,
            ):
                release.verify(binary, Path("app.deb"), [private])
            self.assertNotIn("test-account", str(raised.exception))
