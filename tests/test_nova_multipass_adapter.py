#!/usr/bin/env python3
"""Regression tests for the structural Nova GLES adapters."""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from io import BytesIO
from pathlib import Path

from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1] / ".github/scripts/build_nova_effect_runtime.py"
SPEC = importlib.util.spec_from_file_location("build_nova_effect_runtime", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

IMPORTER = Path(__file__).resolve().parents[1] / ".github/scripts/import_nova_gles_effects_to_native_layouts.py"
IMPORTER_SPEC = importlib.util.spec_from_file_location("import_nova_gles_effects_to_native_layouts", IMPORTER)
IMPORTER_MODULE = importlib.util.module_from_spec(IMPORTER_SPEC)
assert IMPORTER_SPEC and IMPORTER_SPEC.loader
IMPORTER_SPEC.loader.exec_module(IMPORTER_MODULE)


class StructuralMultipassAdapterTests(unittest.TestCase):
    def setUp(self):
        self.xml = ET.fromstring("""
        <effect catalog="true">
          <params>
            <texture id="inputImg" src="content" filter="linear"/>
            <texture id="blurA" src="buffer" filter="linear"/>
            <texture id="blurB" src="buffer" filter="linear"/>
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
        self.assertIsNone(MODULE.auto_gles_multipass_candidate_rejection_reason(
            "nova.effect.unlisted.safechain", "image", "glsl", 3, self.xml, self.shader
        ))

    def test_resolves_and_materializes_unique_bundled_image_texture(self):
        xml = ET.fromstring("""
        <effect><params>
          <texture id="inputImg" src="content" filter="linear"/>
          <texture id="patternTex" src="image" files="patterns/lut" filter="nearest"/>
        </params></effect>
        """)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive_path = root / "effects.zip"
            encoded = BytesIO()
            Image.new("RGBA", (8, 4), (220, 30, 60, 255)).save(encoded, format="PNG")
            raw_png = encoded.getvalue()
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("textures/patterns/lut.png", raw_png)
            with zipfile.ZipFile(archive_path) as archive:
                members = {"__all__": archive.namelist()}
                for member in archive.namelist():
                    members.setdefault(member.rsplit("/", 1)[-1], []).append(member)
                specs = MODULE.texture_catalog_metadata(xml, members)
                MODULE.materialize_texture_assets(archive, specs, root / "catalog", "nova.effect.test.image")
            image = next(spec for spec in specs if spec["id"] == "patternTex")
            self.assertEqual(image["source"], "image")
            self.assertEqual(image["filter"], "Nearest")
            self.assertEqual(len(image["assets"]), 1)
            staged = root / "catalog" / image["assets"][0]["staged_file"]
            with Image.open(staged) as staged_image:
                self.assertEqual(staged_image.size, (8, 4))
                self.assertEqual(staged_image.mode, "RGBA")
            self.assertEqual(image["assets"][0]["width"], 8)
            self.assertEqual(image["assets"][0]["height"], 4)
            self.assertEqual(image["assets"][0]["sha256"], hashlib.sha256(staged.read_bytes()).hexdigest())
            image_node = next(
                node for node in list(ET.fromstring(
                    '<effect><params><texture id="patternTex" src="image" files="patterns/lut.png"/></params></effect>'
                ).find("params"))
            )
            source_expression = MODULE.rust_texture_source_expression(image_node, specs, root / "catalog")
            self.assertIn("TextureSource::Image(include_bytes!", source_expression)
            self.assertIn("nova-texture-assets/", source_expression)

    def test_converts_image_texture_to_named_native_sampler(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shader_dir = root / "nova-runnable-shaders"
            work_dir = root / "work"
            asset_dir = root / "nova-texture-assets"
            shader_dir.mkdir()
            asset_dir.mkdir()
            encoded = BytesIO()
            Image.new("RGBA", (4, 4), (20, 180, 90, 255)).save(encoded, format="PNG")
            raw_png = encoded.getvalue()
            (asset_dir / "lut.png").write_bytes(raw_png)
            shader = """
            uniform sampler2D inputImg;
            uniform sampler2D patternTex;
            uniform sampler2D blurA;
            uniform float strength;
            uniform int acPass;
            void main() {
                vec2 uv = acScreenNorm;
                vec2 texSize = vec2(textureSize(patternTex, 0));
                vec4 color = texture(inputImg, uv);
                color += texture(patternTex, uv) * strength;
                if (acPass == 0) color += texture(blurA, uv) / max(texSize.x, 1.0);
                fragColor = color;
            }
            """
            (shader_dir / "multipass-image.frag").write_text(shader, encoding="utf-8")
            entry = {
                "source_id": "nova.effect.test.image-sampler",
                "shader_file": "multipass-image.frag",
                "pass_count": 2,
                "input_filter": "Linear",
                "params": [{"id": "strength", "name": "Strength", "type": "slider",
                            "default": 0.25, "min": 0, "max": 1, "decimals": 2}],
                "textures": [{
                    "id": "patternTex", "source": "image", "filter": "Nearest",
                    "assets": [{"staged_file": "nova-texture-assets/lut.png", "ambiguous": False,
                                "width": 4, "height": 4}],
                }],
                "passes": [{"target": "blurA", "scale": 0.5, "downsample": 2, "filter": "Linear"}],
            }
            graph, files = IMPORTER_MODULE.convert_multipass_entry(entry, shader_dir, work_dir)
            self.assertEqual(base64.b64decode(graph["images"]["patternTex"]), raw_png)
            self.assertEqual(graph["imageFilters"], {"patternTex": "Nearest"})
            root_shader = (work_dir / graph["candidate"]).read_text(encoding="utf-8")
            stage_shader = (work_dir / graph["passes"][0]["candidate"]).read_text(encoding="utf-8")
            self.assertIn("uniform shader patternTex;", root_shader)
            self.assertIn("uniform float strength;", root_shader)
            self.assertNotRegex(root_shader, r"\\bsampler2D\\b")
            self.assertIn("patternTex.eval((uv) * float2(4.0, 4.0))", root_shader)
            self.assertIn("int2(4, 4)", root_shader)
            self.assertIn("patternTex.eval((uv) * float2(4.0, 4.0))", stage_shader)
            self.assertNotIn("novaTextureSize_patternTex", root_shader)
            self.assertEqual(len(files), 2)

    def test_resolves_default_sampling_modes_without_guessing_across_texture_roles(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shader_dir = root / "shaders"
            work_dir = root / "work"
            asset_dir = root / "nova-texture-assets"
            shader_dir.mkdir()
            asset_dir.mkdir()
            encoded = BytesIO()
            Image.new("RGBA", (2, 2), (64, 128, 192, 255)).save(encoded, format="PNG")
            raw_png = encoded.getvalue()
            (asset_dir / "lut.png").write_bytes(raw_png)
            shader = """
            uniform sampler2D inputImg;
            uniform sampler2D patternTex;
            uniform sampler2D blurA;
            uniform int acPass;
            void main() {
                vec4 color = texture(inputImg, acScreenNorm);
                color += texture(patternTex, acScreenNorm);
                if (acPass == 0) color += texture(blurA, acScreenNorm);
                fragColor = color;
            }
            """
            (shader_dir / "default-sampling.frag").write_text(shader, encoding="utf-8")
            entry = {
                "source_id": "nova.effect.test.default-sampling",
                "shader_file": "default-sampling.frag",
                "pass_count": 2,
                "input_filter": "Default",
                "params": [],
                "textures": [{
                    "id": "patternTex", "source": "image", "filter": "Default",
                    "assets": [{"staged_file": "nova-texture-assets/lut.png", "ambiguous": False,
                                "width": 2, "height": 2}],
                }],
                "passes": [{"target": "blurA", "scale": 1.0, "downsample": 1, "filter": "Default"}],
            }
            graph, _ = IMPORTER_MODULE.convert_multipass_entry(entry, shader_dir, work_dir)
            self.assertEqual(graph["inputFilter"], "Linear")
            self.assertEqual(graph["imageFilters"], {"patternTex": "Linear"})
            self.assertEqual(graph["passes"][0]["filter"], "Default")
            self.assertEqual(base64.b64decode(graph["images"]["patternTex"]), raw_png)

    def test_preserves_zero_equal_and_different_pass_conditions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shader_dir = root / "shaders"
            work_dir = root / "work"
            shader_dir.mkdir()
            shader = """
            uniform sampler2D inputImg;
            uniform sampler2D blurA;
            uniform float amount;
            uniform float threshold;
            uniform float bias;
            uniform int acPass;
            void main() {
                vec4 color = texture(inputImg, acScreenNorm);
                color += texture(blurA, acScreenNorm) * amount;
                fragColor = color;
            }
            """
            (shader_dir / "skip-conditions.frag").write_text(shader, encoding="utf-8")
            entry = {
                "source_id": "nova.effect.test.pass-conditions",
                "shader_file": "skip-conditions.frag",
                "pass_count": 2,
                "input_filter": "Linear",
                "params": [
                    {"id": "amount", "name": "Amount", "type": "slider", "default": 0.4,
                     "min": 0, "max": 1, "decimals": 2},
                    {"id": "threshold", "name": "Threshold", "type": "slider", "default": 0.5,
                     "min": 0, "max": 1, "decimals": 2},
                    {"id": "bias", "name": "Bias", "type": "slider", "default": 0.2,
                     "min": 0, "max": 1, "decimals": 2},
                ],
                "passes": [{
                    "target": "blurA", "scale": 0.5, "downsample": 2, "filter": "Linear",
                    "skip_if_zero": ["amount"],
                    "skip_if_equal": ["threshold", "bias"],
                    "skip_if_different": ["amount", "bias"],
                }],
            }
            graph, _ = IMPORTER_MODULE.convert_multipass_entry(entry, shader_dir, work_dir)
            stage = graph["passes"][0]
            self.assertEqual(stage["skipIfZero"], ["amount"])
            self.assertEqual(stage["skipIfEqual"], ["threshold", "bias"])
            self.assertEqual(stage["skipIfDifferent"], ["amount", "bias"])

            invalid = dict(entry, source_id="nova.effect.test.bad-pass-condition",
                           passes=[dict(entry["passes"][0], skip_if_equal=["threshold"])])
            with self.assertRaisesRegex(ValueError, "at least 2"):
                IMPORTER_MODULE.convert_multipass_entry(invalid, shader_dir, work_dir)

    def test_validates_redundant_pass_scale_downsample_and_filter_metadata(self):
        xml = ET.fromstring(ET.tostring(self.xml, encoding="unicode"))
        first = list(xml.find("passes"))[0]
        first.set("scale", "1.0")
        first.set("downsample", "1")
        first.set("filter", "linear")
        self.assertIsNone(MODULE.auto_gles_multipass_candidate_rejection_reason(
            "nova.effect.test.explicit-pass-metadata", "image", "glsl", 3, xml, self.shader
        ))

        bad_scale = ET.fromstring(ET.tostring(xml, encoding="unicode"))
        list(bad_scale.find("passes"))[0].set("scale", "0.5")
        self.assertEqual(MODULE.auto_gles_multipass_candidate_rejection_reason(
            "nova.effect.test.mismatched-pass-scale", "image", "glsl", 3, bad_scale, self.shader
        ), "pass_texture_scale_mismatch")

        bad_filter = ET.fromstring(ET.tostring(xml, encoding="unicode"))
        list(bad_filter.find("passes"))[0].set("filter", "nearest")
        self.assertEqual(MODULE.auto_gles_multipass_candidate_rejection_reason(
            "nova.effect.test.mismatched-pass-filter", "image", "glsl", 3, bad_filter, self.shader
        ), "pass_texture_filter_mismatch")

    def test_validates_conditional_pass_control_references(self):
        valid = ET.fromstring(ET.tostring(self.xml, encoding="unicode"))
        list(valid.find("passes"))[0].set("skipIfZero", "radius")
        list(valid.find("passes"))[1].set("skipIfEqual", "radius|radius")
        self.assertIsNone(MODULE.auto_gles_multipass_candidate_rejection_reason(
            "nova.effect.test.valid-conditions", "image", "glsl", 3, valid, self.shader
        ))

        missing = ET.fromstring(ET.tostring(valid, encoding="unicode"))
        list(missing.find("passes"))[0].set("skipIfZero", "missingControl")
        self.assertEqual(MODULE.auto_gles_multipass_candidate_rejection_reason(
            "nova.effect.test.missing-condition-control", "image", "glsl", 3, missing, self.shader
        ), "invalid_pass_condition_reference")

        malformed = ET.fromstring(ET.tostring(valid, encoding="unicode"))
        list(malformed.find("passes"))[1].set("skipIfEqual", "radius")
        self.assertEqual(MODULE.auto_gles_multipass_candidate_rejection_reason(
            "nova.effect.test.malformed-condition-group", "image", "glsl", 3, malformed, self.shader
        ), "pass_condition_requires_multiple_controls")

        non_numeric = ET.fromstring(ET.tostring(self.xml, encoding="unicode"))
        params = non_numeric.find("params")
        ET.SubElement(params, "switch", id="enabled", default="true")
        list(non_numeric.find("passes"))[0].set("skipIfZero", "enabled")
        self.assertEqual(MODULE.auto_gles_multipass_candidate_rejection_reason(
            "nova.effect.test.non-numeric-condition", "image", "glsl", 3, non_numeric, self.shader
        ), "non_numeric_pass_condition_control")

    def test_accepts_numeric_index_selector_for_pass_condition(self):
        selector_graph = ET.fromstring(ET.tostring(self.xml, encoding="unicode"))
        ET.SubElement(
            selector_graph.find("params"), "selector",
            id="antialias", default="0", options="Low|High"
        )
        list(selector_graph.find("passes"))[0].set("skipIfZero", "antialias")
        self.assertIsNone(MODULE.auto_gles_multipass_candidate_rejection_reason(
            "nova.effect.test.numeric-selector-condition",
            "image", "glsl", 3, selector_graph, self.shader
        ))
        normalized = MODULE.parse_param(
            next(node for node in selector_graph.find("params") if node.get("id") == "antialias")
        )[0]
        self.assertEqual(normalized["type"], "popup")
        self.assertEqual(normalized["default"], 0)
        native = IMPORTER_MODULE.param_to_am(normalized)
        self.assertEqual(native["type"], "choice")
        self.assertEqual(native["default"], 0)
        self.assertEqual(native["options"], ["Low", "High"])

    def test_preserves_device_default_sampling_for_input_and_buffers(self):
        self.assertEqual(MODULE.texture_runtime_filter(
            next(node for node in list(self.xml.find("params")) if node.get("id") == "inputImg")
        ), "Linear")
        xml = ET.fromstring(ET.tostring(self.xml, encoding="unicode").replace(
            'filter="linear"', "", 1
        ))
        self.assertEqual(MODULE.texture_runtime_filter(
            next(node for node in list(xml.find("params")) if node.get("id") == "inputImg")
        ), "Default")
        self.assertTrue(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.test.default-input", "image", "glsl", 3, xml, self.shader
        ))
        xml = ET.fromstring(ET.tostring(self.xml, encoding="unicode").replace(
            'id="blurB" src="buffer" filter="linear"',
            'id="blurB" src="buffer"',
        ))
        self.assertTrue(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.test.default-buffer", "image", "glsl", 3, xml, self.shader
        ))


    def test_reports_specific_multipass_gate_rejection_reasons(self):
        no_pass_uniform = self.shader.replace("acPass", "passIndex")
        self.assertEqual(
            MODULE.auto_gles_multipass_candidate_rejection_reason(
                "nova.effect.test.no-pass", "image", "glsl", 3, self.xml, no_pass_uniform
            ),
            "shader_missing_acpass",
        )
        undeclared = self.shader.replace(
            "fragColor = color;", "color *= texture(externalTex, uv); fragColor = color;"
        )
        self.assertEqual(
            MODULE.auto_gles_multipass_candidate_rejection_reason(
                "nova.effect.test.external-sampler", "image", "glsl", 3, self.xml, undeclared
            ),
            "undeclared_or_missing_sampler",
        )

    def test_rejects_missing_or_extra_pass(self):
        self.assertFalse(MODULE.is_auto_gles_multipass_candidate(
            "nova.effect.unlisted.safechain", "image", "glsl", 2, self.xml, self.shader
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
            "nova.effect.unlisted.longchain", "image", "glsl", 9, xml, self.shader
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
