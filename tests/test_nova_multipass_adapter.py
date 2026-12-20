#!/usr/bin/env python3
"""Regression tests for the structural Nova GLES adapters."""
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

    def test_renames_legacy_sample_identifier(self):
        source = "vec4 sample(vec2 uv) { return sample(uv); }"
        self.assertEqual(
            MODULE.normalize_legacy_glsl_reserved_identifiers(source),
            "vec4 sampleColor(vec2 uv) { return sampleColor(uv); }",
        )

    def test_leaves_sample_in_comments_unchanged(self):
        source = "// sample is mentioned here\nvoid main() {}"
        self.assertEqual(MODULE.normalize_legacy_glsl_reserved_identifiers(source), source)

    def test_normalizes_declared_legacy_texture2dcv_sampler(self):
        xml = ET.fromstring("""
        <effect><params><texture id="inputImg" src="content"/></params></effect>
        """)
        source = "void main(){ vec4 c = texture2DCv(inputImg.texture, uv); }"
        self.assertEqual(
            MODULE.normalize_legacy_texture2dcv(xml, source),
            "void main(){ vec4 c = texture(inputImg, uv); }",
        )

    def test_normalizes_sampler2d_function_parameter(self):
        xml = ET.fromstring("<effect><params/></effect>")
        source = "vec4 sample(sampler2D t, vec2 uv) { return texture2DCv(t, uv); }"
        self.assertEqual(
            MODULE.normalize_legacy_texture2dcv(xml, source),
            "vec4 sample(sampler2D t, vec2 uv) { return texture(t, uv); }",
        )

    def test_rejects_undeclared_legacy_sampler(self):
        xml = ET.fromstring("<effect><params><texture id='inputImg'/></params></effect>")
        source = "void main(){ vec4 c = texture2DCv(externalTex.texture, uv); }"
        self.assertIsNone(MODULE.normalize_legacy_texture2dcv(xml, source))

    def test_accepts_single_src_type_content_alias(self):
        xml = ET.fromstring("""
        <effect><params><texture id="inputImg" srcType="content"/></params></effect>
        """)
        self.assertEqual(MODULE.single_pass_content_texture_ids(list(xml.find("params"))), ["inputImg"])

    def test_rejects_non_content_src_type_alias(self):
        xml = ET.fromstring("""
        <effect><params><texture id="inputImg" srcType="buffer"/></params></effect>
        """)
        self.assertIsNone(MODULE.single_pass_content_texture_ids(list(xml.find("params"))))

    def test_accepts_unknown_id_with_valid_three_pass_chain(self):
        self.assertTrue(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.unlisted.safechain", "image", "glsl", 3, self.xml, self.shader
        ))

    def test_rejects_missing_or_extra_pass(self):
        self.assertFalse(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.unlisted.safechain", "image", "glsl", 2, self.xml, self.shader
        ))

    def test_prunes_only_unreferenced_buffer_prepasses(self):
        xml = ET.fromstring("""
        <effect catalog="true">
          <params>
            <texture id="inputImg" srcType="content"/>
            <texture id="deadBuffer" srcType="buffer"/>
            <slider id="amount" default="0.5"/>
          </params>
          <passes><pass target="deadBuffer"/><pass/></passes>
        </effect>
        """)
        shader = "void main(){ gl_FragColor = texture2DCv(inputImg.texture, acScreenNorm); }"
        removed = MODULE.prune_unreferenced_pass_buffers("image", "glsl", xml, shader)
        self.assertEqual(removed, ["deadBuffer"])
        self.assertIsNone(xml.find("passes"))
        textures = [n.get("id") for n in list(xml.find("params")) if n.tag.lower() == "texture"]
        self.assertEqual(textures, ["inputImg"])
        normalized = MODULE.normalize_single_pass_gles_shader_source(shader, {"inputImg"})
        self.assertTrue(MODULE.is_auto_gles_candidate("image", "glsl", 0, xml, normalized))

    def test_keeps_prepasses_when_shader_reads_the_buffer(self):
        xml = ET.fromstring("""
        <effect><params>
          <texture id="inputImg" srcType="content"/>
          <texture id="usedBuffer" srcType="buffer"/>
        </params><passes><pass target="usedBuffer"/><pass/></passes></effect>
        """)
        shader = "void main(){ gl_FragColor = texture(usedBuffer, acScreenNorm); }"
        self.assertEqual(
            MODULE.prune_unreferenced_pass_buffers("image", "glsl", xml, shader), []
        )
        self.assertIsNotNone(xml.find("passes"))

    def test_keeps_prepasses_with_nested_effect_or_blend_semantics(self):
        for extra in ('effect="gaussianBlur"', 'blend="add"'):
            xml = ET.fromstring(f"""
            <effect><params>
              <texture id="inputImg" srcType="content"/>
              <texture id="deadBuffer" srcType="buffer"/>
            </params><passes><pass target="deadBuffer" {extra}/><pass/></passes></effect>
            """)
            shader = "void main(){ gl_FragColor = texture(inputImg, acScreenNorm); }"
            self.assertEqual(
                MODULE.prune_unreferenced_pass_buffers("image", "glsl", xml, shader), []
            )
            self.assertIsNotNone(xml.find("passes"))

    def test_keeps_prepasses_when_shader_selects_a_pass_or_shadows_output(self):
        xml = ET.fromstring("""
        <effect><params>
          <texture id="inputImg" srcType="content"/>
          <texture id="deadBuffer" srcType="buffer"/>
        </params><passes><pass target="deadBuffer"/><pass/></passes></effect>
        """)
        for shader in (
            "void main(){ if (acPass == 1) gl_FragColor = texture(inputImg, acScreenNorm); }",
            "void main(){ vec4 fragColor; gl_FragColor = texture(inputImg, acScreenNorm); }",
        ):
            candidate = ET.fromstring(ET.tostring(xml, encoding="unicode"))
            self.assertEqual(
                MODULE.prune_unreferenced_pass_buffers("image", "glsl", candidate, shader), []
            )
            self.assertIsNotNone(candidate.find("passes"))

    def test_accepts_chains_up_to_sixteen_passes(self):
        xml = ET.fromstring(ET.tostring(self.xml, encoding="unicode"))
        passes = xml.find("passes")
        passes.clear()
        for target in ["blurA", "blurB"] * 7 + ["blurA"]:
            ET.SubElement(passes, "pass", target=target)
        ET.SubElement(passes, "pass")
        self.assertEqual(len(list(passes)), 16)
        self.assertTrue(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.unlisted.longchain", "image", "glsl", 16, xml, self.shader
        ))

    def test_rejects_chains_longer_than_sixteen_passes(self):
        xml = ET.fromstring(ET.tostring(self.xml, encoding="unicode"))
        passes = xml.find("passes")
        passes.clear()
        for target in ["blurA", "blurB"] * 8:
            ET.SubElement(passes, "pass", target=target)
        ET.SubElement(passes, "pass")
        self.assertEqual(len(list(passes)), 17)
        self.assertFalse(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.unlisted.longchain", "image", "glsl", 17, xml, self.shader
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

    def test_accepts_matching_source_uniform_declarations(self):
        xml = ET.fromstring("""
        <effect><params>
          <texture id="inputImg" src="content"/>
          <selector id="mode"/>
          <slider id="amount"/>
          <point id="center"/>
        </params></effect>
        """)
        shader = """
        uniform sampler2D inputImg;
        uniform vec2 acScreenNorm;
        uniform float acAspect;
        uniform int mode;
        uniform float amount;
        uniform vec2 center;
        void main() { fragColor = texture(inputImg, acScreenNorm); }
        """
        self.assertTrue(MODULE.has_compatible_source_uniform_declarations(xml, shader))
        self.assertEqual(
            MODULE.strip_compatible_source_uniform_declarations(shader).count("uniform"), 0
        )

    def test_rejects_source_uniform_type_mismatch(self):
        xml = ET.fromstring("""
        <effect><params><slider id="amount"/></params></effect>
        """)
        shader = "uniform int amount; void main() {}"
        self.assertFalse(MODULE.has_compatible_source_uniform_declarations(xml, shader))


if __name__ == "__main__":
    unittest.main()
