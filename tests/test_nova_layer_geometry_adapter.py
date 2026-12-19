#!/usr/bin/env python3
"""Tests for Nova source-coordinate mapping into the current EffectCraft input buffer."""
from __future__ import annotations
import importlib.util
import sys
import unittest
from pathlib import Path

SCRIPT = Path(".github/scripts/build_nova_effect_runtime.py")
if not SCRIPT.is_file():
    SCRIPT = Path("project/.github/scripts/build_nova_effect_runtime.py")
spec = importlib.util.spec_from_file_location("nova_runtime_builder", SCRIPT)
builder = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = builder
spec.loader.exec_module(builder)

class NovaLayerGeometryAdapterTests(unittest.TestCase):
    def test_layer_point_adapter_uses_real_layer_rectangle_and_buffer_origin(self):
        source = """
void main() {
    ivec2 buf = textureSize(inputImg, 0);
    ivec2 tam = clamp(ivec2(floor(acCamada * vec2(buf) + 0.5)), ivec2(1), buf);
    inicio = (buf - tam) / 2;
    vec2 uv = acPontoNoBuffer(center);
    fragColor = texture(inputImg, uv);
}
"""
        normalized = builder.normalize_gles_host_symbols(source)
        self.assertIn("vec2 nova_acPontoNoBuffer(vec2 p)", normalized)
        self.assertIn("return acCamadaOrigem + q * acCamada;", normalized)
        self.assertIn("if (acEntradaDePe != 0) q.y = 1.0 - q.y;", normalized)
        self.assertIn("inicio = ivec2(floor(acCamadaOrigem * vec2(buf) + 0.5));", normalized)
        self.assertNotRegex(normalized, r"(?<![A-Za-z0-9_])acPontoNoBuffer\\s*\\(")

    def test_layer_point_adapter_is_idempotent(self):
        source = "void main(){ inicio = (buf - tam) / 2; vec2 p = acPontoNoBuffer(center); }"
        once = builder.normalize_gles_host_symbols(source)
        twice = builder.normalize_gles_host_symbols(once)
        self.assertEqual(once, twice)
        self.assertEqual(once.count("vec2 nova_acPontoNoBuffer(vec2 p)"), 1)

    def test_host_uniform_contract_declares_layer_size_and_origin(self):
        self.assertEqual(builder.GLSL_HOST_UNIFORMS["acCamada"], ("vec2", "Vec2"))
        self.assertEqual(builder.GLSL_HOST_UNIFORMS["acCamadaOrigem"], ("vec2", "Vec2"))
        self.assertEqual(builder.GLSL_HOST_UNIFORMS["acEntradaDePe"], ("int", "Int"))

    def test_no_geometry_helper_is_added_to_unrelated_effects(self):
        source = "void main(){ fragColor = texture(inputImg, acScreenNorm); }"
        self.assertEqual(builder.normalize_gles_host_symbols(source), source)

if __name__ == "__main__":
    unittest.main(verbosity=2)
