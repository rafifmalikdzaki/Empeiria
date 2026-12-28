"""Check the exact public Pages payload against the generated inventory fixture."""

import html
import json
import re
import shlex
import struct
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

from faultbook.inspector import example
from ledger.project_events import events
from tests.support import PrivateHome

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.raw = (SITE / "index.html").read_text()
        self.feed(self.raw)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class ProductPage(PrivateHome):
    def test_public_walkthrough_matches_the_builtin_run(self):
        rows = [attrs for _, attrs in Page().tags if "data-record" in attrs]
        expected = list(events(example(), "sample"))
        self.assertEqual(len(rows), len(expected))
        for attrs, (record, _) in zip(rows, expected):
            self.assertEqual(attrs["id"], "event-" + str(record["number"]))
            self.assertEqual(attrs["data-record"], record["summary"])
            self.assertEqual(attrs["data-kind"], record["kind"])
            self.assertEqual(attrs["data-level"], record["level"])
            self.assertEqual(
                float(attrs["data-offset"]), record["time"] - expected[0][0]["time"]
            )
            if "span" in record:
                start, end = record["span"]
                self.assertEqual(
                    int(attrs["data-duration"]), round((end - start) * 1000)
                )
            else:
                self.assertNotIn("data-duration", attrs)
            if "usage" in record:
                self.assertEqual(
                    json.loads(attrs["data-usage"]),
                    {
                        k: v
                        for k, v in record["usage"].items()
                        if k not in ("scope", "reports", "partial")
                    },
                )
            else:
                self.assertNotIn("data-usage", attrs)

    def test_no_missing_local_links_or_remote_dependencies(self):
        page = Page()
        self.assertTrue((SITE / ".nojekyll").is_file())
        elements = [a["id"] for _, a in page.tags if "id" in a]
        self.assertEqual(len(elements), len(set(elements)))
        self.assertEqual(sum(tag == "h1" for tag, _ in page.tags), 1)
        for tag, attrs in page.tags:
            self.assertNotIn(tag, ("form", "iframe", "object", "embed"))
            self.assertFalse(any(k.startswith("on") for k in attrs))
            if tag == "script":
                self.assertIn("src", attrs)
            if tag == "img":
                self.assertIn("alt", attrs)
            for ref in (attrs.get("href"), attrs.get("src")):
                if not ref:
                    continue
                if ref.startswith("#"):
                    self.assertIn(ref[1:], elements)
                elif ref.startswith("https://"):
                    self.assertIn(tag, ("a", "link"))
                    if tag == "link":
                        self.assertEqual(attrs.get("rel"), "canonical")
                    prefix = "https://github.com/rafifmalikdzaki/Empeiria/blob/main/"
                    if ref.startswith(prefix):
                        self.assertTrue(
                            (ROOT / ref[len(prefix) :].split("#")[0]).is_file(), ref
                        )
                else:
                    path = (SITE / ref).resolve()
                    self.assertTrue(path.is_relative_to(SITE) and path.is_file(), ref)
        self.assertTrue(
            any(
                tag == "meta" and "connect-src 'none'" in attrs.get("content", "")
                for tag, attrs in page.tags
            )
        )
        self.assertIn("Developed with AI assistance", page.raw)

    def test_gallery_has_all_eight_desktop_screens_at_declared_size(self):
        page = Page()
        screens = [a for tag, a in page.tags if tag == "button" and "data-screen" in a]
        self.assertCountEqual(
            [a["data-screen"] for a in screens],
            [
                "overview",
                "graph",
                "study",
                "trace",
                "waterfall",
                "usage",
                "teacher",
                "sandbox",
            ],
        )
        image = next(a for tag, a in page.tags if a.get("id") == "screen")
        size = (int(image["width"]), int(image["height"]))
        for screen in screens:
            name = screen["data-screen"]
            with self.subTest(name=name):
                self.assertTrue(screen["data-alt"] and screen["data-caption"])
                header = (SITE / f"{name}.png").read_bytes()[:24]
                self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", header[16:24]), size)

    def test_share_preview_matches_the_repository_and_declared_size(self):
        fields = {
            attrs["property"]: attrs["content"]
            for tag, attrs in Page().tags
            if tag == "meta" and "property" in attrs
        }
        self.assertEqual(
            fields["og:url"], "https://rafifmalikdzaki.github.io/Empeiria/"
        )
        self.assertEqual(fields["og:image"], fields["og:url"] + "share.png")
        image = (SITE / "share.png").read_bytes()
        self.assertEqual(image[:8], b"\x89PNG\r\n\x1a\n")
        size = struct.unpack_from(">II", image, 16)
        self.assertEqual(size, (1200, 630))
        self.assertEqual(
            size, tuple(int(fields[f"og:image:{k}"]) for k in ("width", "height"))
        )

    def test_quick_start_records_an_actual_local_warning(self):
        raw = Page().raw
        commands = re.findall(
            r'<code id="(record|inspect)-command">([^<]+)</code>', raw
        )
        self.assertEqual([name for name, _ in commands], ["record", "inspect"])
        for _, text in commands:
            args = shlex.split(html.unescape(text))
            self.assertEqual(args[:2], ["python3", "faultrec.py"])
            output = subprocess.check_output(
                [sys.executable, "-B", *args[1:]],
                cwd=ROOT,
                stderr=subprocess.STDOUT,
                timeout=10,
                text=True,
            )
        self.assertIn("WARN", output)
        self.assertIn("exit 0", output)
