#!/usr/bin/env python3
from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path, PurePosixPath

from run_nova_effect_batch import extract_declared_assets, safe_asset_path


class NovaBatchPackagingTests(unittest.TestCase):
    def test_extracts_only_declared_assets_and_reports_missing_or_unsafe_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive_path = root / "effects.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("shaders/effect.frag", "#version 300 es\nvoid main(){}")
                archive.writestr("thumbs/effect.webp", b"webp-data")
                archive.writestr("../outside.txt", "must never be extracted")

            catalog = {
                "effects": [
                    {
                        "assets": [
                            {"path": "shaders/effect.frag"},
                            {"path": "missing/required.frag"},
                            {"path": "../outside.txt"},
                        ],
                        "thumbnail": "thumbs/effect.webp",
                    }
                ]
            }
            output = root / "assets"
            report = extract_declared_assets(archive_path, catalog, output)

            self.assertEqual(report["declared"], 4)
            self.assertEqual(report["extracted"], 2)
            self.assertEqual(report["missing"], ["missing/required.frag"])
            self.assertEqual(report["rejected"], ["../outside.txt"])
            self.assertTrue((output / "shaders/effect.frag").is_file())
            self.assertTrue((output / "thumbs/effect.webp").is_file())
            self.assertFalse((root / "outside.txt").exists())

    def test_rejects_absolute_traversal_and_windows_paths(self) -> None:
        for path in ["", "/absolute.frag", "../escape.frag", "shaders/../../escape.frag", "shaders\\escape.frag", "C:/escape.frag"]:
            self.assertIsNone(safe_asset_path(path), path)
        self.assertEqual(safe_asset_path("shaders/effect.frag"), PurePosixPath("shaders/effect.frag"))


if __name__ == "__main__":
    unittest.main()
