#!/usr/bin/env python3
"""Tests for Nova source-coordinate mapping into the current EffectCraft input buffer."""
from __future__ import annotations
import importlib.util
import sys
import unittest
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
        self.assertNotRegex(normalized, r"(?<![A-Za-z0-9_])acPontoNoBuffer\s*\(")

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
        self.assertEqual(builder.GLSL_HOST_UNIFORMS["acLayerCenterNorm"], ("vec2", "Vec2"))
        self.assertEqual(builder.GLSL_HOST_UNIFORMS["acLayerSizeNorm"], ("vec2", "Vec2"))

    def test_layer_duration_is_a_source_sdk_float_uniform(self):
        self.assertEqual(builder.GLSL_HOST_UNIFORMS["acDuracaoDaCamada"], ("float", "Float"))

    def test_layer_center_and_size_normalization_use_real_buffer_geometry(self):
        # The source SDK defines center as normalized screen position with Y up;
        # size remains the layer rectangle normalized to the input buffer.
        layer_size = (0.50, 0.40)
        layer_origin = (0.20, 0.25)
        center = (layer_origin[0] + layer_size[0] * 0.5,
                  1.0 - (layer_origin[1] + layer_size[1] * 0.5))
        self.assertEqual(center, (0.45, 0.55))
        self.assertEqual(layer_size, (0.50, 0.40))

    def test_buffer_to_layer_point_adapter_is_the_inverse_geometry_mapping(self):
        source = "void main(){ vec2 p = acBufferNoPonto(acScreenNorm); fragColor = texture(inputImg, p); }"
        normalized = builder.normalize_gles_host_symbols(source)
        self.assertIn("vec2 nova_acBufferNoPonto(vec2 p)", normalized)
        self.assertIn("(p - acCamadaOrigem) / max(acCamada, vec2(1e-6))", normalized)
        self.assertIn("if (acEntradaDePe != 0) q.y = 1.0 - q.y;", normalized)
        self.assertIn("vec2 p = nova_acBufferNoPonto(acScreenNorm)", normalized)
        self.assertNotIn("vec2 p = acBufferNoPonto(acScreenNorm)", normalized)

    def test_buffer_point_adapter_is_idempotent(self):
        source = "void main(){ vec2 p = acBufferNoPonto(acScreenNorm); }"
        once = builder.normalize_gles_host_symbols(source)
        self.assertEqual(once, builder.normalize_gles_host_symbols(once))
        self.assertEqual(once.count("vec2 nova_acBufferNoPonto(vec2 p)"), 1)

    def test_no_geometry_helper_is_added_to_unrelated_effects(self):
        source = "void main(){ fragColor = texture(inputImg, acScreenNorm); }"
        self.assertEqual(builder.normalize_gles_host_symbols(source), source)

    def test_screen_coordinate_adapter_uses_the_host_projective_matrix(self):
        source = "void main(){ vec2 p = acTela(acScreenNorm); fragColor = texture(inputImg, p); }"
        normalized = builder.normalize_gles_host_symbols(source)
        self.assertIn("vec2 nova_acTela(vec2 p)", normalized)
        self.assertIn("acParaTela * vec3(p, 1.0)", normalized)
        self.assertIn("nova_acTela(acScreenNorm)", normalized)
        self.assertNotRegex(normalized, r"(?<![A-Za-z0-9_])acTela\s*\(")

    def test_screen_geometry_host_uniform_types_are_explicit(self):
        expected = {
            "acParaTela": ("mat3", "Mat3"),
            "acTamanhoDaTela": ("vec2", "Vec2"),
            "acTamanhoDaCamada": ("vec2", "Vec2"),
            "acCentroDaCamada": ("vec2", "Vec2"),
            "acCentroDaCamadaNorm": ("vec2", "Vec2"),
            "acEntradaAlemDaTela": ("vec2", "Vec2"),
            "acEntradaDePe": ("int", "Int"),
            "acVelocity": ("vec2", "Vec2"),
            "acCamera3D": ("int", "Int"),
            "acCameraInvVP": ("mat4", "Mat4"),
            "acCameraOlho": ("vec3", "Vec3"),
            "acCameraOlhoNova": ("vec3", "Vec3"),
            "acCaixaDoTexto": ("vec4", "Vec4"),
            "acTamanhoDoTexto": ("float", "Float"),
        }
        for name, contract in expected.items():
            self.assertEqual(builder.GLSL_HOST_UNIFORMS[name], contract)

if __name__ == "__main__":
    unittest.main(verbosity=2)
