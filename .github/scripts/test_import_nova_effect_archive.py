#!/usr/bin/env python3
"""Unit tests for the Nova effect archive importer; no proprietary archive required."""
from __future__ import annotations

import importlib.util
import json
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("import_nova_effect_archive.py")
SPEC = importlib.util.spec_from_file_location("nova_importer", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class NovaArchiveImporterTests(unittest.TestCase):
    def make_archive(self, path: Path, extra=None):
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("effects_xml/test.xml", '<effect id="nova.test" name="Test"><params><slider id="amount"/></params><shader><![CDATA[void main(){fragColor=texture(inputImg,acScreenNorm);}]]></shader></effect>')
            z.writestr("shaders/nova.test.frag", "#version 300 es\nvoid main(){}")
            z.writestr("effects_catalog.json", json.dumps([{"id": "nova.test", "name_en": "Test"}]))
            z.writestr("LICENSE", "MIT")
            z.writestr("README.md", "archive readme")
            if extra:
                for name, value in extra:
                    z.writestr(name, value)

    def test_inventory_and_stage_preserve_catalogue_and_license(self):
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "fixture.zip"
            out = Path(td) / "out"
            self.make_archive(archive)
            manifest = MODULE.stage_archive(archive, out)
            self.assertEqual(manifest["effects_xml_count"], 1)
            self.assertEqual(manifest["catalogue_count"], 1)
            self.assertEqual(manifest["catalogue_xml_id_overlap"], 1)
            self.assertTrue((out / "effects_catalog.json").is_file())
            self.assertTrue((out / "LICENSE").is_file())
            self.assertTrue((out / "shaders/nova.test.frag").is_file())
            self.assertTrue((out / "nova_effects_import_manifest.json").is_file())

    def test_path_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "bad.zip"
            self.make_archive(archive, [("../escape.txt", "bad")])
            with self.assertRaisesRegex(ValueError, "unsafe archive paths"):
                MODULE.inspect_archive(archive)

    def test_duplicate_entries_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "dup.zip"
            self.make_archive(archive, [("LICENSE", "second")])
            with self.assertRaisesRegex(ValueError, "duplicate archive paths"):
                MODULE.inspect_archive(archive)


if __name__ == "__main__":
    unittest.main()
