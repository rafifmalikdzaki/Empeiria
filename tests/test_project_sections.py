"""A section is an annotation or a bounded, read-only A2UI surface."""

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

from faultbook.workbench import dispatch
from tests.support import PrivateHome

ROOT = Path(__file__).resolve().parents[1]


class Sections(PrivateHome):
    def setUp(self):
        super().setUp()
        self.send("run_start", project="Garden")
        self.send("check", "error", name="missing seed")
        self.send("run_start", run="two", project="Kitchen")
        self.projects = {
            p["name"]: p["id"] for p in dispatch({"op": "projects"})["projects"]
        }

    def ask(self, op="project", name="Garden", **kwargs):
        return dispatch({"op": op, "project": self.projects[name], **kwargs})

    def test_automatic_sections_follow_evidence_and_manual_sections_persist(self):
        before = self.ask()
        available = {s["filter"] for s in before["collections"]}
        self.assertIn("check", available)
        self.assertNotIn("file", available)
        check = next(n for n in before["graph"]["nodes"] if n["kind"] == "check")
        saved = self.ask(
            "project_section",
            version=0,
            title="Review the setup",
            body="Compare against the log.",
            pins=[check["id"]],
            filter="file",
        )
        self.assertEqual(self.ask()["sections"], [saved])
        self.send("file_change", path="notes.txt")
        self.assertIn("file", [s["filter"] for s in self.ask()["collections"]])
        self.assertEqual(self.ask()["sections"], [saved])
        self.assertEqual(self.ask(name="Kitchen")["sections"], [])
        self.assertNotIn("Compare against", json.dumps(self.ask()["summary"]))
        with self.assertRaises(ValueError):
            self.ask(
                "project_section",
                name="Kitchen",
                version=0,
                title="Test",
                pins=[check["id"]],
            )
        with self.assertRaises(ValueError):
            self.ask(
                "project_archive", name="Kitchen", version=1, section=saved["record_id"]
            )
        changed = self.ask(
            "project_section",
            section=saved["record_id"],
            version=1,
            title="New heading",
            body="Another note",
        )
        self.assertEqual(changed["version"], 2)
        with self.assertRaises(ValueError):
            self.ask("project_archive", section=saved["record_id"], version=1)
        self.ask("project_archive", section=saved["record_id"], version=2)
        self.assertFalse(self.ask()["sections"])
        self.assertEqual(self.ask()["evidence"][:2], before["evidence"])

    def test_reject_invalid_or_secret_notes_and_duplicate_names(self):
        for params in (
            {"title": " "},
            {"title": "Overview"},
            {"title": "Draft", "body": "password=fake-value"},
            {"title": "Next", "filter": "../folder"},
            {"title": "More", "pins": ["unknown"]},
            {"title": "Draft", "body": "x" * 3001},
        ):
            with self.assertRaises(ValueError):
                self.ask("project_section", version=0, **params)
        self.assertFalse((self.home / "review").exists())
        self.ask("project_section", version=0, title="Plan", body="Review")
        with self.assertRaises(ValueError):
            self.ask("project_section", version=0, title="plan", body="Review")

    def test_catalog_and_live_projection_can_be_used_from_stdin(self):
        def call(*args, stdin=""):
            return subprocess.run(
                [sys.executable, "-B", str(ROOT / "empeiria.py"), *args],
                capture_output=True,
                text=True,
                input=stdin,
                timeout=6,
                check=True,
            ).stdout

        catalog = json.loads(call("project-catalog"))
        doc = json.loads(call("project-catalog", "--example"))
        self.assertEqual(catalog["protocolVersion"], "1.0")
        self.assertEqual(catalog["catalogId"], doc["createSurface"]["catalogId"])
        self.assertEqual(catalog["functions"], {})
        preview = self.ask("project_preview", document=json.dumps(doc))
        self.assertEqual(preview["surface"], doc)
        self.assertFalse((self.home / "review").exists())
        result = json.loads(
            call(
                "project-view",
                self.projects["Garden"],
                "Daily checks",
                stdin=json.dumps(doc),
            )
        )
        self.assertEqual(result["surface"], doc)
        self.assertEqual(self.ask()["sections"][0]["surface"], doc)
        self.assertEqual(self.ask(name="Kitchen")["sections"], [])

    def test_published_catalog_and_example_are_exactly_the_supported_profile(self):
        profile = dispatch({"op": "project_catalog"})
        for key, filename in (
            ("catalog", "project-v1.json"),
            ("example", "check-review.json"),
        ):
            self.assertEqual(
                json.loads((ROOT / "docs" / "a2ui" / filename).read_bytes()),
                profile[key],
            )

    def test_component_id_is_an_identifier_in_the_v1_schema(self):
        doc = dispatch({"op": "project_catalog"})["example"]
        doc["createSurface"]["components"] = [
            {"id": "root", "component": "Column", "children": ["bad-id"]},
            {"id": "bad-id", "component": "Text", "text": "Test"},
        ]
        with self.assertRaises(ValueError):
            self.ask("project_preview", document=doc)

    def test_preview_and_save_reject_dangerous_or_invalid_surfaces_without_writing(
        self,
    ):
        good = dispatch({"op": "project_catalog"})["example"]
        root = {"id": "root", "component": "Column", "children": ["text"]}
        text = {"id": "text", "component": "Text", "text": "Some advice"}
        invalid = [
            {**good, "version": "0.9"},
            {**good, "updateDataModel": {}},
            '{"version":"1.0","version":"1.0","createSurface":{}}',
            "x" * 32769,
        ]
        for extra in (
            {"catalogId": "file:///bad"},
            {"surfaceId": "../../demo"},
            {"sendDataModel": True},
            {"dataModel": {"secret": 1}},
            {"@metadata": {}},
            {"components": []},
        ):
            invalid.append(
                {**good, "createSurface": {**good["createSurface"], **extra}}
            )
        for components in (
            [root, text, text],
            [root],
            [text],
            [root, text, {**text, "id": "unused"}],
            [{**root, "children": ["root"]}],
            [{**root, "children": ["text", "text"]}, text],
            [root, {**text, "text": {"@path": "/a"}}],
            [root, {**text, "text": {"@call": "x"}}],
            [root, {**text, "text": "password=fake-value"}],
            [root, {**text, "text": "<script>bad()</script>"}],
            [
                root,
                {**text, "component": "Image", "url": "https://invalid.example/a.png"},
            ],
            [root, {**text, "onClick": "go"}],
            [root, {**text, "component": "Button"}],
            [
                root,
                {"id": "text", "component": "Metric", "metric": "passed", "value": 42},
            ],
            [root, {"id": "text", "component": "Metric", "metric": "unrecognised"}],
            [
                root,
                {
                    "id": "text",
                    "component": "EvidenceList",
                    "kind": "all",
                    "limit": True,
                },
            ],
            [
                root,
                {
                    "id": "text",
                    "component": "EvidenceList",
                    "kind": "check",
                    "limit": 500,
                },
            ],
            [
                {"id": "root", "component": "Column", "children": ["l1"]},
                *[
                    {"id": f"l{i}", "component": "Column", "children": [f"l{i + 1}"]}
                    for i in range(1, 8)
                ],
                {**text, "id": "l8"},
            ],
        ):
            candidate = deepcopy(good)
            candidate["createSurface"]["components"] = components
            invalid.append(candidate)
        for i, doc in enumerate(invalid):
            for op in ("project_preview", "project_section"):
                with self.subTest(case=i, op=op), self.assertRaises(ValueError):
                    self.ask(op, title="Draft", version=0, document=doc)
        self.assertFalse((self.home / "review").exists())
