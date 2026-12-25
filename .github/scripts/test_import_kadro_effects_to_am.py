#!/usr/bin/env python3
"""Regression tests for Kadro GLSL to AM SkSL uniform naming."""
from import_kadro_effects_to_am import convert_glsl_to_sksl

def test_size_parameter_does_not_collide_with_frame_size_uniform():
    shader = convert_glsl_to_sksl(
        "vec2 cell = vec2(max(1.0, size)) / u_size; return src((floor(uv / cell) + 0.5) * cell);",
        [{"id": "size", "label": "尺寸", "type": "float", "min": 2, "max": 120, "default": 18, "step": 1}],
    )
    assert "uniform float2 imageSize;" in shader
    assert "uniform float size;" in shader
    assert "uniform float2 size;" not in shader
    assert " / imageSize;" in shader
    assert "image.eval(uv * imageSize)" in shader
    assert "effect(coord / imageSize)" in shader
    assert "float2(max(1.0, size)) / imageSize" in shader

def test_halftone_size_parameter_uses_frame_size_alias():
    shader = convert_glsl_to_sksl(
        "vec2 q = rot * (uv * u_size) / size; vec2 centre = inverse(rot) * ((floor(q) + 0.5) * size) / u_size;",
        [{"id": "size", "label": "尺寸", "type": "float", "min": 2, "max": 120, "default": 18, "step": 1}],
    )
    assert shader.count("uniform float size;") == 1
    assert "uv * imageSize" in shader
    assert ") / imageSize;" in shader

if __name__ == "__main__":
    test_size_parameter_does_not_collide_with_frame_size_uniform()
    test_halftone_size_parameter_uses_frame_size_alias()
    print("Kadro SkSL uniform collision regression tests passed.")
