#!/usr/bin/env python3
"""Regression tests for the structural Nova GLES multipass adapter."""
from __future__ import annotations

import importlib.util
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / ".github/scripts/build_nova_effect_runtime.py"
SPEC = importlib.util.spec_from_file_location("build_nova_effect_runtime", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class StructuralMultipassAdapterTests(unittest.TestCase):
    def setUp(self):
        self.xml = ET.fromstring("""
        <effect catalog="true">
          <params>
            <texture id="inputImg" src="content"/>
            <texture id="blurA" src="buffer"/>
            <texture id="blurB" src="buffer"/>
            <slider id="radius" default="4" min="0" max="40"/>
          </params>
          <passes>
            <pass target="blurA"/>
            <pass target="blurB"/>
            <pass/>
          </passes>
        </effect>
        """)
        self.shader = """
        void main() {
            vec2 uv = acScreenNorm;
            vec4 color = texture(inputImg, uv);
            if (acPass == 1) color = texture(blurA, uv);
            if (acPass == 2) color = texture(blurB, uv);
            fragColor = color;
        }
        """

    def test_accepts_unknown_id_with_valid_three_pass_chain(self):
        self.assertTrue(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.unlisted.safechain", "image", "glsl", 3, self.xml, self.shader
        ))

    def test_rejects_missing_or_extra_pass(self):
        self.assertFalse(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.unlisted.safechain", "image", "glsl", 2, self.xml, self.shader
        ))

    def test_rejects_undeclared_sampler(self):
        shader = self.shader.replace(
            "fragColor = color;", "color *= texture(externalTex, uv); fragColor = color;"
        )
        self.assertFalse(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.unlisted.safechain", "image", "glsl", 3, self.xml, shader
        ))

    def test_rejects_unknown_host_uniform(self):
        shader = self.shader.replace("vec2 uv", "float t = acUnknownHost; vec2 uv")
        self.assertFalse(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.unlisted.safechain", "image", "glsl", 3, self.xml, shader
        ))

    def test_rejects_non_buffer_target(self):
        xml = ET.fromstring(ET.tostring(self.xml, encoding="unicode").replace(
            'target="blurB"', 'target="notDeclared"'
        ))
        self.assertFalse(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.unlisted.safechain", "image", "glsl", 3, xml, self.shader
        ))


if __name__ == "__main__":
    unittest.main()
