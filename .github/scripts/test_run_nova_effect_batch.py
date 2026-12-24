#!/usr/bin/env python3
from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path, PurePosixPath

from run_nova_effect_batch import extract_declared_assets, normalize_api_v2_controller_tags, normalize_api_v2_shader_dialects, safe_asset_path


class NovaBatchPackagingTests(unittest.TestCase):
    def test_normalizes_glsl_dialect_tags_to_rust_serde_variants(self) -> None:
        catalog = {
            "effects": [
                {"runtime": {"renderer": {"kind": "glsl", "dialect": "glsl_es_100"}}},
                {"runtime": {"renderer": {"kind": "glsl", "dialect": "glsl_es_300"}}},
                {"runtime": {"renderer": {"kind": "glsl", "dialect": "glsl_es_310"}}},
                {"runtime": {"renderer": {"kind": "native_stage", "stage": "3d"}}},
            ]
        }
        changed = normalize_api_v2_shader_dialects(catalog)
        self.assertEqual(changed, {"glsl_es_100": 1, "glsl_es_300": 1, "glsl_es_310": 1})
        self.assertEqual(
            [item["runtime"]["renderer"].get("dialect") for item in catalog["effects"]],
            ["glsl_es100", "glsl_es300", "glsl_es310", None],
        )

    def test_normalizes_javascript_controller_and_asset_tags_for_rust_serde(self) -> None:
        catalog = {
            "effects": [
                {
                    "runtime": {"controller": {"kind": "javascript", "entry": "controls/main.js"}},
                    "assets": [{"kind": "javascript", "path": "controls/main.js"}],
                },
                {
                    "runtime": {"controller": {"kind": "none"}},
                    "assets": [{"kind": "fragment_shader", "path": "shaders/main.frag"}],
                },
                {
                    "runtime": {"controller": {"kind": "java_script"}},
                    "assets": [{"kind": "java_script", "path": "controls/old.js"}],
                },
            ]
        }
        self.assertEqual(
            normalize_api_v2_controller_tags(catalog),
            {"controllers": 1, "javascript_assets": 1},
        )
        self.assertEqual(
            [item["runtime"]["controller"]["kind"] for item in catalog["effects"]],
            ["java_script", "none", "java_script"],
        )
        self.assertEqual(
            [item["assets"][0]["kind"] for item in catalog["effects"]],
            ["java_script", "fragment_shader", "java_script"],
        )

    def test_extracts_only_declared_assets_and_reports_missing_or_unsafe_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive_path = root / "effects.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("shaders/effect.frag", "#version 300 es\nvoid main(){}")
                archive.writestr("thumbs/effect.webp", b"webp-data")
                archive.writestr("../outside.txt", "must never be extracted")
                archive.writestr("shaders/restricted.frag", "pending rights review")

            catalog = {
                "effects": [
                    {
                        "assets": [
                            {"path": "shaders/effect.frag"},
                            {"path": "missing/required.frag"},
                            {"path": "../outside.txt"},
                        ],
                        "thumbnail": "thumbs/effect.webp",
                    },
                    {
                        "id": "org.test.review",
                        "review_flags": ["third_party_algorithm_rights_review"],
                        "assets": [{"path": "shaders/restricted.frag"}],
                        "thumbnail": None,
                    },
                ]
            }
            output = root / "assets"
            report = extract_declared_assets(archive_path, catalog, output)

            self.assertEqual(report["declared"], 4)
            self.assertEqual(report["extracted"], 2)
            self.assertEqual(report["missing"], ["missing/required.frag"])
            self.assertEqual(report["rejected"], ["../outside.txt"])
            self.assertEqual(len(report["rights_review_blocked"]), 1)
            self.assertEqual(report["rights_review_blocked"][0]["effect"], "org.test.review")
            self.assertTrue((output / "shaders/effect.frag").is_file())
            self.assertFalse((output / "shaders/restricted.frag").exists())
            self.assertTrue((output / "thumbs/effect.webp").is_file())
            self.assertFalse((root / "outside.txt").exists())

    def test_rejects_absolute_traversal_and_windows_paths(self) -> None:
        for path in ["", "/absolute.frag", "../escape.frag", "shaders/../../escape.frag", "shaders\\escape.frag", "C:/escape.frag"]:
            self.assertIsNone(safe_asset_path(path), path)
        self.assertEqual(safe_asset_path("shaders/effect.frag"), PurePosixPath("shaders/effect.frag"))


if __name__ == "__main__":
    unittest.main()
