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
        # Keep the executable gate closed until a separately reviewed bool-uniform
        # adapter and per-file redistribution provenance are available.
        self.assertFalse(runtime.is_auto_gles_candidate("image", "glsl", 0, root, shader))


if __name__ == "__main__":
    unittest.main()
