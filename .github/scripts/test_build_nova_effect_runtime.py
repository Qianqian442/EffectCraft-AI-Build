#!/usr/bin/env python3
"""Regression tests for the clean-room Nova metadata adapter layer."""
from __future__ import annotations

import importlib.util
import pathlib
import unittest
import xml.etree.ElementTree as ET

SCRIPT = pathlib.Path(__file__).with_name("build_nova_effect_runtime.py")
SPEC = importlib.util.spec_from_file_location("build_nova_effect_runtime", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
runtime = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)


class EffectDisplayLabelTests(unittest.TestCase):
    def test_source_shader_staging_filename_is_collision_safe(self):
        first = runtime.staged_source_shader_filename("nova-effect-a-12345678")
        second = runtime.staged_source_shader_filename("nova-effect-a-87654321")
        self.assertEqual(first, "effect-a-12345678-source.glsl")
        self.assertNotEqual(first, second)
        with self.assertRaises(ValueError):
            runtime.staged_source_shader_filename("nova-../outside")

    def test_removes_provenance_badges_without_changing_formal_name(self):
        cases = {
            "Nova · 柔光 [开源]": "柔光",
            "【第三方】色彩校正": "色彩校正",
            "Ported: Glitch": "Glitch",
            "Soft Glow - Copyright": "Soft Glow",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(runtime.clean_effect_display_label(raw), expected)

    def test_source_only_category_uses_neutral_fallback(self):
        self.assertEqual(runtime.clean_effect_display_label("第三方", "其他效果"), "其他效果")


class MultipassImageAssetMetadataTests(unittest.TestCase):
    def test_missing_or_ambiguous_image_asset_does_not_get_a_runtime_binding(self):
        node = ET.fromstring('<texture id="graus" src="image"/>')
        reason = runtime.multipass_image_asset_rejection(
            [node],
            {"graus": {"assets": [{"ambiguous": True, "staged_file": None, "width": 0, "height": 0}]}},
        )
        self.assertEqual(reason, "image texture 'graus' has no unique bounded PNG asset")

    def test_unique_bounded_png_asset_is_accepted(self):
        node = ET.fromstring('<texture id="lut" src="image"/>')
        reason = runtime.multipass_image_asset_rejection(
            [node],
            {"lut": {"assets": [{"ambiguous": False, "staged_file": "textures/lut.png",
                                  "width": 256, "height": 128}]}},
        )
        self.assertIsNone(reason)


class CheckboxMetadataAdapterTests(unittest.TestCase):
    def test_checkbox_tag_is_retained_in_catalog_metadata(self):
        node = ET.fromstring('<checkbox id="enabled" default="true" label="Enable"/>')
        parsed = runtime.parse_param(node)
        self.assertEqual(
            parsed,
            [{"id": "enabled", "name": "Enable", "type": "checkbox", "default": True}],
        )

    def test_checkbox_false_default_is_preserved(self):
        node = ET.fromstring('<checkbox id="enabled" default="false"/>')
        parsed = runtime.parse_param(node)
        self.assertFalse(parsed[0]["default"])

    def test_checkbox_is_known_metadata_but_not_auto_enabled_as_shader_runtime(self):
        self.assertIn("checkbox", runtime.KNOWN_PARAM_TAGS)
        root = ET.fromstring(
            '<effect><params><texture id="inputImg" src="content"/>'
            '<checkbox id="enabled" default="true"/></params></effect>'
        )
        shader = "void main() { fragColor = enabled ? texture(inputImg, acScreenNorm) : vec4(0.0); }"
        # Preserve the switch in each native UI, but fail closed until bool-uniform
        # semantics are confirmed by each native renderer.
        self.assertFalse(runtime.is_auto_gles_candidate("image", "glsl", 0, root, shader))


if __name__ == "__main__":
    unittest.main()
