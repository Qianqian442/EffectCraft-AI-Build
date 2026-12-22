#!/usr/bin/env python3
"""Regression tests for lowering Nova hue-disc values to native animatable vec3 controls."""
from __future__ import annotations
import importlib.util
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = next(
    parent for parent in Path(__file__).resolve().parents
    if (parent / ".github/scripts/build_nova_effect_runtime.py").is_file()
)
SCRIPT = REPO_ROOT / ".github/scripts/build_nova_effect_runtime.py"
spec = importlib.util.spec_from_file_location("nova_runtime_builder", SCRIPT)
builder = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = builder
spec.loader.exec_module(builder)

class NovaHueDiscAdapterTests(unittest.TestCase):
    def test_hue_disc_lowers_to_three_native_slider_controls(self):
        node = ET.fromstring('<hue-disc id="color" label="Color" default="60,0.75,-0.25" bias="true"/>')
        params = builder.parse_param(node)
        self.assertEqual([p["id"] for p in params], [
            "color_hue", "color_saturation", "color_strength"
        ])
        self.assertEqual([p["default"] for p in params], [60.0, 0.75, -0.25])
        self.assertEqual([(p["min"], p["max"]) for p in params], [
            (0.0, 360.0), (0.0, 1.0), (-1.0, 1.0)
        ])
        self.assertTrue(all(p["type"] == "slider" for p in params))

    def test_missing_hue_disc_defaults_use_source_widget_defaults(self):
        node = ET.fromstring('<hue-disc id="tint"/>')
        params = builder.parse_param(node)
        self.assertEqual([p["default"] for p in params], [0.0, 1.0, 0.0])

    def test_hue_disc_uniform_is_vec3_backed_by_three_scalar_properties(self):
        self.assertEqual(builder.GLSL_CONTROL_UNIFORMS["hue-disc"], ("vec3", "Vec3"))
        node = ET.fromstring('<hue-disc id="lift" default="25,0.5,0.1"/>')
        params = builder.parse_param(node)
        self.assertEqual([p["id"] for p in params], [
            "lift_hue", "lift_saturation", "lift_strength"
        ])

    def test_invalid_hue_disc_vectors_fail_closed(self):
        for default in ("0,1", "0,1,0,2", "not-a-number,1,0"):
            with self.subTest(default=default):
                node = ET.fromstring(f'<hue-disc id="tint" default="{default}"/>')
                with self.assertRaises(ValueError):
                    builder.parse_param(node)

if __name__ == "__main__":
    unittest.main(verbosity=2)
