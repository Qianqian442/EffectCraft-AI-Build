#!/usr/bin/env python3
"""Regression tests for the safe same-frame multi-sampler GLES adapter."""
from __future__ import annotations

import importlib.util
import pathlib
import unittest
import xml.etree.ElementTree as ET

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / ".github/scripts/build_nova_effect_runtime.py"
SPEC = importlib.util.spec_from_file_location("build_nova_effect_runtime", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
runtime = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)


class SameFrameMultiSamplerTests(unittest.TestCase):
    def make_xml(self, second_source="content", second_id="maskImg"):
        return ET.fromstring(
            '<effect catalog="true"><params>'
            '<texture id="inputImg" src="content"/>'
            f'<texture id="{second_id}" src="{second_source}"/>'
            '</params></effect>'
        )

    @staticmethod
    def shader(second_sampler="maskImg"):
        return (
            "void main() { "
            "vec2 uv = acScreenNorm; "
            "vec4 base = texture(inputImg, uv); "
            f"vec4 mask = texture({second_sampler}, uv); "
            "fragColor = base * mask; "
            "}"
        )

    def test_normalizes_legacy_sampler_wrapper_and_fragment_output(self):
        source = (
            "void main() { vec4 c = texture2DCv(inputImg.texture, acScreenNorm); "
            "gl_FragColor = c; }"
        )
        normalized = runtime.normalize_gles_shader_source(source)
        self.assertIsNotNone(normalized)
        self.assertIn("texture(inputImg, acScreenNorm)", normalized)
        self.assertIn("fragColor = c", normalized)
        self.assertNotIn("texture2DCv", normalized)
        self.assertNotIn("gl_FragColor", normalized)

    def test_normalizes_wrapped_sampler_passed_to_legacy_helper(self):
        source = (
            "vec4 BlurH(sampler2D source, vec2 uv) { return texture(source, uv); } "
            "void main() { vec2 uv = acScreenNorm; "
            "fragColor = BlurH(inputImg.texture, uv); }"
        )
        normalized = runtime.normalize_single_pass_gles_shader_source(source, {"inputImg"})
        self.assertIn("BlurH(inputImg, uv)", normalized)
        self.assertNotIn("inputImg.texture", normalized)

    def test_normalizes_legacy_texture_size_and_reserved_sample_identifier(self):
        source = (
            "vec4 sample(vec2 uv) { return texture(inputImg, uv); } "
            "void main() { vec2 size = getTexSize(inputImg.size); "
            "gl_FragColor = sample(acScreenNorm); }"
        )
        normalized = runtime.normalize_gles_shader_source(source)
        self.assertIsNotNone(normalized)
        self.assertIn("vec4 sampleValue(vec2 uv)", normalized)
        self.assertIn("vec2(textureSize(inputImg, 0))", normalized)
        self.assertIn("sampleValue(acScreenNorm)", normalized)
        self.assertIn("fragColor", normalized)

    def test_adds_saturate_overloads_for_legacy_shader_calls(self):
        source = (
            "void main() { float p = saturate(0.5); "
            "vec3 c = saturate(vec3(p)); fragColor = vec4(c, 1.0); }"
        )
        normalized = runtime.normalize_gles_shader_source(source)
        self.assertIn("float saturate(float x)", normalized)
        self.assertIn("vec3 saturate(vec3 x)", normalized)
        self.assertIn("saturate(0.5)", normalized)

    def test_renames_reserved_centroid_identifier_and_preserves_interpolation_qualifier(self):
        shader = (
            "void main() { vec2 centroid = vec2(0.5); "
            "fragColor = texture(inputImg, centroid); }"
        )
        rewritten = runtime.normalize_gles_shader_source(shader)
        self.assertIn("vec2 centroidValue", rewritten)
        self.assertIn("texture(inputImg, centroidValue)", rewritten)
        qualifier = "centroid in vec2 stageCoord; void main() { fragColor = vec4(stageCoord, 0.0, 1.0); }"
        self.assertIn("centroid in vec2 stageCoord", runtime.normalize_gles_shader_source(qualifier))

    def test_renames_reserved_flat_local_and_preserves_interpolation_qualifier(self):
        source = "vec3 flat = vec3(1.0); color *= flat; flat in vec2 uv;\n"
        normalized = runtime.normalize_gles_shader_source(source)
        self.assertIn("vec3 flatValue", normalized)
        self.assertIn("color *= flatValue", normalized)
        self.assertIn("flat in vec2 uv", normalized)

    def test_renames_reserved_filter_identifier_without_changing_references(self):
        source = (
            "void main() { vec3 filter = vec3(1.0); "
            "filter = max(filter, vec3(0.0)); fragColor = vec4(filter, 1.0); }"
        )
        normalized = runtime.normalize_gles_shader_source(source)
        self.assertIn("vec3 filterValue", normalized)
        self.assertIn("filterValue = max(filterValue", normalized)
        self.assertNotIn(" filter ", normalized)

    def test_renames_custom_inverse_helper_without_changing_calls(self):
        source = (
            "mat4 inverse(mat4 m) { return m; } "
            "void main() { mat4 result = inverse(mat4(1.0)); fragColor = vec4(1.0); }"
        )
        normalized = runtime.normalize_gles_shader_source(source)
        self.assertIn("mat4 inverseMatrix(mat4 m)", normalized)
        self.assertIn("inverseMatrix(mat4(1.0))", normalized)
        self.assertNotIn("inverse(", normalized)

    def test_normalizes_writable_legacy_varying_global_for_gles3(self):
        source = (
            "varying mat4 invOrient; "
            "void main() { invOrient = mat4(1.0); fragColor = vec4(1.0); }"
        )
        normalized = runtime.normalize_gles_shader_source(source)
        self.assertIsNotNone(normalized)
        self.assertIn("mat4 invOrient;", normalized)
        self.assertNotIn("varying mat4", normalized)
        self.assertIn("invOrient = mat4(1.0)", normalized)

    def test_rejects_unavailable_vertex_stage_initializer(self):
        xml = ET.fromstring(
            '<effect><params><texture id="inputImg" src="content"/></params></effect>'
        )
        shader = (
            "void main() { vertShaderInit(); "
            "fragColor = texture(inputImg, acScreenNorm); }"
        )
        self.assertFalse(runtime.is_auto_gles_candidate("image", "glsl", 0, xml, shader))
        self.assertEqual(
            runtime.auto_gles_candidate_rejection_reason("image", "glsl", 0, xml, shader),
            "unsupported_vertex_stage_helper",
        )

    def test_rejects_varying_vertex_interface(self):
        xml = ET.fromstring(
            '<effect><params><texture id="inputImg" src="content"/></params></effect>'
        )
        shader = (
            "varying mat4 invOrient; "
            "void main() { fragColor = texture(inputImg, acScreenNorm); }"
        )
        self.assertFalse(runtime.is_auto_gles_candidate("image", "glsl", 0, xml, shader))
        self.assertEqual(
            runtime.auto_gles_candidate_rejection_reason("image", "glsl", 0, xml, shader),
            "unsupported_vertex_interface",
        )

    def test_reserved_glsl_uniform_name_is_aliased_without_changing_public_param_id(self):
        self.assertEqual(runtime.glsl_uniform_name("smooth"), "acParam_smooth")
        self.assertEqual(runtime.glsl_uniform_name("strength"), "strength")
        source = "void main() { float edge = smooth; fragColor = vec4(edge); }"
        rewritten = runtime.rename_glsl_identifiers(source, {"smooth": "acParam_smooth"})
        self.assertIn("float edge = acParam_smooth", rewritten)
        self.assertNotIn("= smooth", rewritten)

    def test_reserved_glsl_alias_does_not_change_manifest_parameter_key(self):
        manifest_param_id = "smooth"
        shader_uniform_name = runtime.glsl_uniform_name(manifest_param_id)
        self.assertEqual(shader_uniform_name, "acParam_smooth")
        # UniformBinding reads the aliased shader uniform but fetches the original
        # key from PluginParams, so saved projects and parameter IDs remain stable.
        binding = (
            f'UniformBinding {{ name: "{shader_uniform_name}", '
            f'kind: UniformKind::Float, texture_source: None, params: &["{manifest_param_id}"] }}'
        )
        self.assertIn('name: "acParam_smooth"', binding)
        self.assertIn('params: &["smooth"]', binding)

    def test_aliases_length_uniform_but_preserves_builtin_length_calls(self):
        self.assertEqual(runtime.glsl_uniform_name("length"), "acParam_length")
        source = (
            "uniform float length; "
            "void main() { float span = length; "
            "float magnitude = length(vec2(1.0)); "
            "fragColor = vec4(span + magnitude); }"
        )
        rewritten = runtime.rename_glsl_identifiers(
            source, {"length": runtime.glsl_uniform_name("length")}
        )
        self.assertIn("uniform float acParam_length", rewritten)
        self.assertIn("float span = acParam_length", rewritten)
        self.assertIn("length(vec2(1.0))", rewritten)

    def test_aliases_glsl_active_reserved_identifier(self):
        self.assertEqual(runtime.glsl_uniform_name("active"), "acParam_active")
        rewritten = runtime.rename_glsl_identifiers(
            "float active = 1.0; color *= active;",
            {"active": runtime.glsl_uniform_name("active")},
        )
        self.assertIn("float acParam_active = 1.0", rewritten)
        self.assertIn("color *= acParam_active", rewritten)

    def test_normalizes_reserved_active_local_identifier(self):
        source = "float active = step(0.5, x); color *= active;"
        normalized = runtime.normalize_legacy_glsl_reserved_identifiers(source)
        self.assertIn("float activeValue =", normalized)
        self.assertIn("color *= activeValue", normalized)

    def test_rejects_unknown_texture_wrapper(self):
        self.assertIsNone(
            runtime.normalize_gles_shader_source(
                "void main() { fragColor = texture2DCv(inputImg, acScreenNorm); }"
            )
        )

    def test_accepts_src_type_content_alias_without_src_attribute(self):
        xml = ET.fromstring(
            '<effect><params><texture id="customInput" srcType="content" label="Image"/>'
            '</params></effect>'
        )
        self.assertTrue(
            runtime.is_auto_gles_candidate(
                "image", "glsl", 0, xml,
                "void main() { fragColor = texture(customInput, acScreenNorm); }",
            )
        )

    def test_accepts_two_src_type_content_aliases(self):
        xml = ET.fromstring(
            '<effect><params><texture id="inputA" srcType="content" label="A"/>'
            '<texture id="inputB" srcType="content" label="B"/></params></effect>'
        )
        shader = (
            "void main() { fragColor = texture(inputA, acScreenNorm) "
            "* texture(inputB, acScreenNorm); }"
        )
        self.assertTrue(runtime.is_auto_gles_candidate("image", "glsl", 0, xml, shader))

    def test_rejects_non_content_src_type(self):
        xml = ET.fromstring(
            '<effect><params><texture id="inputImg" srcType="comp"/></params></effect>'
        )
        self.assertFalse(
            runtime.is_auto_gles_candidate(
                "image", "glsl", 0, xml,
                "void main() { fragColor = texture(inputImg, acScreenNorm); }",
            )
        )

    def test_rejects_conflicting_src_and_src_type(self):
        xml = ET.fromstring(
            '<effect><params><texture id="inputImg" src="content" srcType="image"/>'
            '</params></effect>'
        )
        self.assertFalse(
            runtime.is_auto_gles_candidate(
                "image", "glsl", 0, xml,
                "void main() { fragColor = texture(inputImg, acScreenNorm); }",
            )
        )

    def test_accepts_two_unique_content_samplers(self):
        xml = self.make_xml()
        self.assertTrue(
            runtime.is_auto_gles_candidate("image", "glsl", 0, xml, self.shader())
        )
        self.assertEqual(
            runtime.single_pass_content_texture_ids(list(xml.find("params"))),
            ["inputImg", "maskImg"],
        )

    def test_accepts_optional_content_sampler_with_transparent_empty_fallback(self):
        xml = ET.fromstring(
            '<effect><params><texture id="inputImg" src="content"/>'
            '<texture id="Mask" srcType="content" empty="transparent"/>'
            '</params></effect>'
        )
        shader = (
            "void main() { vec4 base = texture(inputImg, acScreenNorm); "
            "vec4 mask = texture(Mask, acScreenNorm); fragColor = base * mask; }"
        )
        textures = list(xml.find("params"))
        self.assertTrue(runtime.is_auto_gles_candidate("image", "glsl", 0, xml, shader))
        self.assertEqual(runtime.single_pass_content_texture_ids(textures), ["inputImg", "Mask"])
        self.assertFalse(runtime.texture_uses_transparent_fallback(textures[0]))
        self.assertTrue(runtime.texture_uses_transparent_fallback(textures[1]))

    def test_rejects_mixed_content_and_buffer_sources(self):
        xml = self.make_xml(second_source="buffer")
        self.assertFalse(
            runtime.is_auto_gles_candidate("image", "glsl", 0, xml, self.shader())
        )
        self.assertEqual(
            runtime.auto_gles_candidate_rejection_reason("image", "glsl", 0, xml, self.shader()),
            "texture_contract_not_content_alias_inputs",
        )

    def test_rejects_duplicate_sampler_ids(self):
        xml = self.make_xml(second_id="inputImg")
        self.assertFalse(
            runtime.is_auto_gles_candidate("image", "glsl", 0, xml, self.shader())
        )

    def test_rejects_undeclared_sampler(self):
        self.assertFalse(
            runtime.is_auto_gles_candidate(
                "image", "glsl", 0, self.make_xml(), self.shader("externalTex")
            )
        )

    def test_accepts_only_allowlisted_sampler_free_procedural_effects(self):
        xml = ET.fromstring(
            '<effect catalog="true"><params>'
            '<spinner id="speed" default="1" min="0" max="5"/>'
            '</params></effect>'
        )
        shader = "void main() { float t = acTime; fragColor = vec4(t); }"
        for effect_id in runtime.TEXTURELESS_PROCEDURAL_SOURCE_IDS:
            with self.subTest(effect_id=effect_id):
                self.assertEqual(
                    runtime.single_pass_runtime_texture_ids([], effect_id, shader),
                    [],
                )
                self.assertTrue(runtime.is_auto_gles_candidate("image", "glsl", 0, xml, shader))
        self.assertIsNone(
            runtime.single_pass_runtime_texture_ids([], "nova.effect.unknown", shader)
        )

    def test_textureless_allowlist_rejects_hidden_sampler_dependencies(self):
        shader_sources = (
            "uniform sampler2D externalTex; void main() { fragColor = vec4(1.0); }",
            "void main() { fragColor = texture(externalTex, acScreenNorm); }",
            "vec4 sampleMain(sampler2D source, vec2 uv) { return texture(source, uv); } "
            "void main() { fragColor = sampleMain(inputImg, acScreenNorm); }",
            "void main() { ivec2 p = texelFetch(externalTex, ivec2(0), 0).xy; }",
        )
        effect_id = "com.alightcreative.effects.polygon_tunnel_arrow"
        for shader in shader_sources:
            with self.subTest(shader=shader):
                self.assertIsNone(runtime.single_pass_runtime_texture_ids([], effect_id, shader))
                self.assertFalse(runtime.is_auto_gles_candidate(
                    "image", "glsl", 0,
                    ET.fromstring("<effect><params/></effect>"), shader
                ))

    def test_accepts_sampler2d_function_parameter_forwarded_from_content_input(self):
        xml = ET.fromstring(
            '<effect catalog="true"><params><texture id="inputImg" src="content"/></params></effect>'
        )
        shader = (
            "vec4 sampleMain(sampler2D source, vec2 uv) { return texture(source, uv); } "
            "void main() { fragColor = sampleMain(inputImg, acScreenNorm); }"
        )
        self.assertTrue(runtime.is_auto_gles_candidate("image", "glsl", 0, xml, shader))
    def test_rejects_non_2d_coordinates_inside_sampler_helper(self):
        xml = ET.fromstring(
            '<effect catalog="true"><params><texture id="inputImg" src="content"/></params></effect>'
        )
        shader = (
            "vec4 sampleMain(sampler2D source, vec3 uv) { return texture(source, uv); } "
            "void main() { fragColor = sampleMain(inputImg, vec3(acScreenNorm, 0.0)); }"
        )
        self.assertFalse(runtime.is_auto_gles_candidate("image", "glsl", 0, xml, shader))
        self.assertEqual(
            runtime.auto_gles_candidate_rejection_reason("image", "glsl", 0, xml, shader),
            "unsupported_texture_coordinate_shape",
        )

    def test_rejects_sampler2d_function_parameter_when_external_texture_is_used_directly(self):
        xml = ET.fromstring(
            '<effect catalog="true"><params><texture id="inputImg" src="content"/></params></effect>'
        )
        shader = (
            "vec4 sampleMain(sampler2D source, vec2 uv) { return texture(source, uv); } "
            "void main() { fragColor = texture(externalTex, acScreenNorm); }"
        )
        self.assertFalse(runtime.is_auto_gles_candidate("image", "glsl", 0, xml, shader))
        self.assertEqual(
            runtime.auto_gles_candidate_rejection_reason("image", "glsl", 0, xml, shader),
            "undeclared_external_sampler",
        )

    def test_does_not_treat_global_sampler_variables_as_forwarded_parameters(self):
        xml = ET.fromstring(
            '<effect catalog="true"><params><texture id="inputImg" src="content"/></params></effect>'
        )
        shader = (
            "sampler2D externalTex, source; "
            "void main() { fragColor = texture(externalTex, acScreenNorm); }"
        )
        self.assertFalse(runtime.is_auto_gles_candidate("image", "glsl", 0, xml, shader))
        self.assertEqual(
            runtime.auto_gles_candidate_rejection_reason("image", "glsl", 0, xml, shader),
            "undeclared_external_sampler",
        )

    def test_preserves_legacy_single_input_attribute_handling(self):
        xml = ET.fromstring(
            '<effect><params><texture id="inputImg" src="content" scale="0.5"/>'
            '</params></effect>'
        )
        self.assertTrue(
            runtime.is_auto_gles_candidate(
                "image", "glsl", 0, xml,
                "void main() { fragColor = texture(inputImg, acScreenNorm); }",
            )
        )

    def test_rejects_extra_attributes_on_multi_alias_inputs(self):
        xml = ET.fromstring(
            '<effect><params><texture id="inputImg" src="content"/>'
            '<texture id="maskImg" src="content" scale="0.5"/></params></effect>'
        )
        self.assertFalse(
            runtime.is_auto_gles_candidate(
                "image", "glsl", 0, xml, self.shader()
            )
        )


    def test_injects_missing_nova_gm_luminance_helper(self):
        shader = (
            "void main() { vec3 c = vec3(0.5); "
            "fragColor = vec4(vec3(gmLum(c)), 1.0); }"
        )
        rewritten = runtime.normalize_gles_shader_source(shader)
        self.assertIsNotNone(rewritten)
        self.assertIn(
            "float gmLum(vec3 c) { return dot(c, vec3(0.2126, 0.7152, 0.0722)); }",
            rewritten,
        )
        self.assertLess(rewritten.index("float gmLum"), rewritten.index("void main"))
        self.assertEqual(rewritten.count("float gmLum"), 1)

    def test_preserves_existing_nova_gm_luminance_helper(self):
        shader = (
            "float gmLum(vec3 c) { return dot(c, vec3(0.2, 0.7, 0.1)); } "
            "void main() { fragColor = vec4(vec3(gmLum(vec3(1.0))), 1.0); }"
        )
        rewritten = runtime.normalize_gles_shader_source(shader)
        self.assertIsNotNone(rewritten)
        self.assertEqual(rewritten.count("float gmLum"), 1)
        self.assertIn("vec3(0.2, 0.7, 0.1)", rewritten)

    def test_strips_c_style_void_unused_variable_statement(self):
        shader = (
            "void main() { float timeB = 1.0; (void)timeB; "
            "fragColor = vec4(timeB); }"
        )
        rewritten = runtime.normalize_gles_shader_source(shader)
        self.assertIsNotNone(rewritten)
        self.assertNotIn("(void)timeB", rewritten)
        self.assertIn("float timeB = 1.0", rewritten)
        self.assertIn("fragColor = vec4(timeB)", rewritten)
        inline = runtime.normalize_gles_shader_source("void main() { float x = 1.0; (void)x; fragColor = vec4(x); }")
        self.assertNotIn("(void)x", inline)

if __name__ == "__main__":
    unittest.main()
