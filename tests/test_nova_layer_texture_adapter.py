from __future__ import annotations

import importlib.util
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "build_nova_effect_runtime.py"
SPEC = importlib.util.spec_from_file_location("build_nova_effect_runtime_layer_texture", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def make_textures(*layer_attributes: str) -> list[ET.Element]:
    root = ET.fromstring(
        "<effect><params>"
        '<texture id="inputImg" srcType="content" />'
        + "".join(f"<texture {attrs} />" for attrs in layer_attributes)
        + "</params></effect>"
    )
    return list(root.find("params"))


class NovaLayerTextureContractTests(unittest.TestCase):
    def test_single_pass_accepts_real_layer_inputs_and_keeps_each_sampler_id(self):
        textures = make_textures(
            'id="maskImg" src="layer" label="Mask Layer" empty="transparent"',
            'id="backLayer" srcType="layer" label="Background Layer"',
        )
        self.assertEqual(
            MODULE.single_pass_runtime_texture_ids(textures, "nova.effect.layer_contract"),
            ["inputImg", "maskImg", "backLayer"],
        )
        self.assertEqual(MODULE.runtime_texture_source("nova.effect.layer_contract", textures[1]), "Layer")
        self.assertEqual(MODULE.runtime_texture_source("nova.effect.layer_contract", textures[0]), "Buffer")
        self.assertTrue(MODULE.texture_uses_transparent_fallback(textures[1]))
        self.assertFalse(MODULE.texture_uses_transparent_fallback(textures[2]))

    def test_hidden_optional_layer_inputs_are_kept_hidden_and_default_transparent(self):
        textures = make_textures(
            'id="pixelsLayer" src="layer" label="Pixels Layer" hidden="true" empty="transparent"',
        )
        self.assertTrue(MODULE.is_supported_layer_texture(textures[1]))
        rows = MODULE.layer_texture_param_rows(textures)
        self.assertEqual(
            rows,
            ['LayerParamSpec { id: "pixelsLayer", name: "图层输入（pixelsLayer）", hidden: true }'],
        )

    def test_common_source_layer_names_are_localized(self):
        cases = {
            "maskImg": ("Mask Layer", "蒙版图层"),
            "layerMask": ("Layer Mask", "图层蒙版"),
            "backLayer": ("Back Layer", "背景图层"),
            "gradientLayer1": ("Gradient Layer 1", "渐变图层 1"),
            "mapImg": ("Displacement Map Layer", "置换贴图图层"),
            "imagem3": ("Imagem 3", "图像 3"),
        }
        for ident, (label, expected) in cases.items():
            with self.subTest(ident=ident):
                node = ET.fromstring(f'<texture id="{ident}" src="layer" label="{label}" empty="transparent"/>')
                self.assertEqual(MODULE.layer_texture_param_name(node), expected)

    def test_hidden_required_layer_is_rejected_because_the_ui_cannot_select_it(self):
        node = ET.fromstring('<texture id="internal" src="layer" hidden="true"/>')
        self.assertFalse(MODULE.is_supported_layer_texture(node))
        self.assertIsNone(
            MODULE.single_pass_runtime_texture_ids([ET.fromstring('<texture id="inputImg" src="content"/>'), node],
                                                   "nova.effect.hidden_required")
        )

    def test_conditional_and_unknown_layer_contracts_remain_blocked(self):
        content = ET.fromstring('<texture id="inputImg" src="content"/>')
        cases = [
            '<texture id="layerA" src="layer" showIf="enabled=true" empty="transparent"/>',
            '<texture id="layerA" src="layer" srcType="content" empty="transparent"/>',
            '<texture id="layerA" src="layer" path="../external.png" empty="transparent"/>',
            '<texture id="layerA" src="comp" empty="transparent"/>',
            '<texture id="layerA" src="history" empty="transparent"/>',
            '<texture id="layerA" src="layer" empty="opaque"/>',
        ]
        for raw in cases:
            with self.subTest(raw=raw):
                node = ET.fromstring(raw)
                self.assertFalse(MODULE.is_supported_layer_texture(node))
                self.assertIsNone(MODULE.single_pass_runtime_texture_ids([content, node], "nova.effect.unsupported_layer"))

    def test_multipass_accepts_layer_inputs_without_treating_them_as_fbo_targets(self):
        root = ET.fromstring(
            """
            <effect catalog="true">
              <params>
                <texture id="inputImg" src="content"/>
                <texture id="scratch" src="buffer" scale="0.5"/>
                <texture id="maskImg" src="layer" empty="transparent" label="Mask Layer"/>
              </params>
              <passes>
                <pass target="scratch"/>
                <pass/>
              </passes>
            </effect>
            """
        )
        shader = """
            void main() {
                if (acPass == 0) {
                    fragColor = texture(inputImg, vec2(0.5));
                } else {
                    fragColor = texture(scratch, vec2(0.5)) * texture(maskImg, vec2(0.5));
                }
            }
        """
        self.assertTrue(
            MODULE.is_auto_gles_multipass_candidate(
                "nova.effect.layer_multipass", "image", "glsl", 2, root, shader
            )
        )
        params = [node for node in root.find("params") if node.tag.lower() == "texture"]
        self.assertEqual(MODULE.runtime_texture_source("nova.effect.layer_multipass", params[2]), "Layer")

    def test_only_exact_black_and_white_image_assets_are_bundled(self):
        content = ET.fromstring('<texture id="inputImg" src="content"/>')
        black = ET.fromstring('<texture id="black" srcType="image" src="textures/black.png"/>')
        white = ET.fromstring('<texture id="white" srcType="image" src="textures/white.png"/>')
        self.assertEqual(MODULE.bundled_image_texture_source(black), "SolidBlack")
        self.assertEqual(MODULE.bundled_image_texture_source(white), "SolidWhite")
        self.assertEqual(
            MODULE.single_pass_runtime_texture_ids([content, black, white], "nova.effect.solid_assets"),
            ["inputImg", "black", "white"],
        )
        self.assertEqual(MODULE.runtime_texture_source("nova.effect.solid_assets", black), "SolidBlack")
        self.assertEqual(MODULE.runtime_texture_source("nova.effect.solid_assets", white), "SolidWhite")

    def test_unknown_or_extended_image_texture_contracts_remain_blocked(self):
        content = ET.fromstring('<texture id="inputImg" src="content"/>')
        cases = [
            '<texture id="noise" srcType="image" src="textures/noise.png"/>',
            '<texture id="black" srcType="image" src="textures/black.png" files="black.png"/>',
            '<texture id="white" srcType="image" src="../textures/white.png"/>',
            '<texture id="black" srcType="image" src="textures/black.png" optional="true"/>',
        ]
        for raw in cases:
            with self.subTest(raw=raw):
                node = ET.fromstring(raw)
                self.assertIsNone(MODULE.bundled_image_texture_source(node))
                self.assertIsNone(
                    MODULE.single_pass_runtime_texture_ids([content, node], "nova.effect.external_asset")
                )

    def test_comp_sampler_is_a_distinct_pre_effect_composition_source(self):
        content = ET.fromstring('<texture id="inputImg" src="content"/>')
        comp = ET.fromstring('<texture id="comp" srcType="comp"/>')
        self.assertTrue(MODULE.is_supported_composition_texture(comp))
        self.assertEqual(
            MODULE.single_pass_runtime_texture_ids([content, comp], "nova.effect.blend_color_burn"),
            ["inputImg", "comp"],
        )
        self.assertEqual(
            MODULE.runtime_texture_source("nova.effect.blend_color_burn", comp),
            "Composition",
        )

    def test_comp_sampler_rejects_external_paths_and_unknown_attributes(self):
        cases = [
            '<texture id="comp" srcType="comp" path="../background.png"/>',
            '<texture id="comp" src="comp" srcType="content"/>',
            '<texture id="comp" srcType="comp" optional="true"/>',
        ]
        for raw in cases:
            with self.subTest(raw=raw):
                self.assertFalse(MODULE.is_supported_composition_texture(ET.fromstring(raw)))
        content = ET.fromstring('<texture id="inputImg" src="content"/>')
        external = ET.fromstring(cases[0])
        self.assertIsNone(
            MODULE.single_pass_runtime_texture_ids([content, external], "nova.effect.external_comp")
        )

    def test_comp_only_sampler_is_valid_for_composition_generator(self):
        comp = ET.fromstring('<texture id="inputImg" srcType="comp"/>')
        shader = "void main() { fragColor = texture(inputImg, acScreenNorm); }"
        self.assertEqual(
            MODULE.single_pass_runtime_texture_ids(
                [comp], "com.alightcreative.effects.rays_generate", shader
            ),
            ["inputImg"],
        )
        self.assertEqual(
            MODULE.runtime_texture_source("com.alightcreative.effects.rays_generate", comp),
            "Composition",
        )
        invalid = ET.fromstring('<texture id="inputImg" srcType="comp" external="true"/>')
        self.assertIsNone(
            MODULE.single_pass_runtime_texture_ids([invalid], "com.alightcreative.effects.rays_generate", shader)
        )

    def test_comp_effect_is_adjustment_layer_only(self):
        root = Path(__file__).resolve().parents[1]
        pipeline = (root / "vendor/effectcraft/crates/render/src/pipeline.rs").read_text(encoding="utf-8")
        installer = (root / ".github/scripts/install_nova_android_effect_runtime.py").read_text(encoding="utf-8")
        self.assertIn("adjustment && effectcraft_effects::nova_uses_composition_input(effect)", pipeline)
        self.assertIn("AE_NOVA_COMPOSITION_BACKDROP_SOURCE_V1", pipeline)
        self.assertIn("def patch_nova_composition_backdrop", installer)
        self.assertIn("Nova comp samplers require explicit adjustment-layer composition backdrop wiring", installer)

    def test_layer_texture_source_requires_unique_ids_and_exact_content_input(self):
        duplicate = make_textures(
            'id="inputImg" src="layer" empty="transparent"',
        )
        self.assertIsNone(MODULE.single_pass_runtime_texture_ids(duplicate, "nova.effect.duplicate"))
        no_content = [
            ET.fromstring('<texture id="maskImg" src="layer" empty="transparent"/>'),
        ]
        self.assertIsNone(MODULE.single_pass_runtime_texture_ids(no_content, "nova.effect.no_input"))


    def test_sautopaint_uses_actual_buffer_origin_instead_of_center_assumption(self):
        source = """
            void preparar() {
                gInicio = (gT - gN) / 2;
            }
        """
        normalized = MODULE.normalize_sautopaint_layer_origin("nova.effect.sautopaint", source)
        self.assertIn("acCamadaOrigem * vec2(gT)", normalized)
        self.assertNotIn("gInicio = (gT - gN) / 2;", normalized)
        self.assertIn("gInicio = clamp(ivec2(floor(", normalized)

        # The exact rewrite is source-ID scoped and remains idempotent.
        self.assertEqual(
            MODULE.normalize_sautopaint_layer_origin("nova.effect.other", source),
            source,
        )
        self.assertEqual(
            MODULE.normalize_sautopaint_layer_origin("nova.effect.sautopaint", normalized),
            normalized,
        )
        with self.assertRaises(ValueError):
            MODULE.normalize_sautopaint_layer_origin("nova.effect.sautopaint", "void main() {}")

    def test_multipass_layer_fixture_reports_exact_rejected_gate(self):
        root = ET.fromstring("""
        <effect catalog="true"><params>
          <texture id="inputImg" src="content"/>
          <texture id="scratch" src="buffer" scale="0.5"/>
          <texture id="maskImg" src="layer" empty="transparent" label="Mask Layer"/>
        </params><passes><pass target="scratch"/><pass/></passes></effect>
        """)
        shader = """
        void main() {
            if (acPass == 0) {
                fragColor = texture(inputImg, vec2(0.5));
            } else {
                fragColor = texture(scratch, vec2(0.5)) * texture(maskImg, vec2(0.5));
            }
        }
        """
        code = MODULE.normalize_gles_host_symbols(MODULE.strip_glsl_comments(shader))
        params = root.find("params")
        nodes = list(params) if params is not None else []
        textures = [n for n in nodes if n.tag.lower() == "texture"]
        controls = [n for n in nodes if n.tag.lower() not in ("texture", "section", "tip")]
        ids = [n.get("id", "") for n in textures]
        inputs = [n for n in textures if n.get("id") == "inputImg"]
        layers = [n for n in textures if n.get("id") != "inputImg" and MODULE.texture_source_type(n) == "layer"]
        buffers = [n for n in textures if n.get("id") != "inputImg" and MODULE.texture_source_type(n) == "buffer"]
        failures = {}
        def check(name, condition):
            failures[name] = bool(condition)

        check("root_and_call_arguments", root.get("catalog", "true").strip().lower() != "false"
              and len(textures) >= 2 and len(ids) == len(set(ids))
              and all(__import__("re").fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", x) for x in ids))
        check("content_and_resource_partition", len(inputs) == 1
              and MODULE.texture_source_type(inputs[0]) == "content"
              and len(buffers) + len(layers) == len(textures) - 1 and bool(buffers))
        check("layer_contract", len(layers) == 1 and all(MODULE.is_supported_layer_texture(n) for n in layers))
        allowed = {"id", "src", "srcType", "scale", "downsample", "width", "height",
                   "filter", "precision", "label", "group", "empty"}
        check("texture_attributes", all(
            not (n.get("src") and n.get("srcType") and n.get("src") != n.get("srcType"))
            and (n in layers or not (set(n.attrib) - allowed)) for n in textures))
        texture_runtime_ok = True
        try:
            texture_runtime_ok = MODULE.texture_runtime_scale(inputs[0]) == 1.0
            texture_runtime_ok = texture_runtime_ok and MODULE.texture_runtime_dimensions(inputs[0]) == (0, 0)
            for n in buffers:
                MODULE.texture_runtime_scale(n)
                MODULE.texture_runtime_dimensions(n)
                MODULE.texture_runtime_filter(n)
                MODULE.texture_runtime_requires_float(n)
            for n in inputs:
                MODULE.texture_runtime_dimensions(n)
                MODULE.texture_runtime_filter(n)
                MODULE.texture_runtime_requires_float(n)
            for n in layers:
                MODULE.texture_runtime_filter(n)
                MODULE.texture_runtime_requires_float(n)
        except (ValueError, TypeError):
            texture_runtime_ok = False
        check("texture_runtime_bounds", texture_runtime_ok)
        passes = list(root.find("passes"))
        targets = []
        pass_ok = len(passes) == 2
        buffer_ids = {n.get("id") for n in buffers}
        for index, n in enumerate(passes):
            values = [v.strip() for v in (n.get("target") or "").split(",") if v.strip()]
            target = values[0] if values else ""
            if len(values) > 1 or (index == len(passes) - 1 and bool(target)) or (
                index < len(passes) - 1 and target not in buffer_ids
            ):
                pass_ok = False
            targets.append(target)
        pass_ok = pass_ok and set(targets[:-1]) == buffer_ids
        check("pass_targets", pass_ok)
        check("controls", all(n.tag.lower() in MODULE.GLSL_CONTROL_UNIFORMS for n in controls))
        check("acPass_and_shader_shape", "acPass" in code and not __import__("re").search(r"\buniform\b", code)
              and not __import__("re").search(r"^\s*#(?:version|extension)\b", code, __import__("re").MULTILINE)
              and not __import__("re").search(r"\b(?:samplerCube|sampler2DArray|imageStore|imageLoad)\b", code))
        host = MODULE.unresolved_gles_host_tokens(code)
        check("host_tokens", not (host - set(MODULE.GLSL_HOST_UNIFORMS) - {"acScreenNorm"}))
        re = __import__("re")
        calls = set(re.findall(r"\b(?:texture|textureLod|textureGrad|textureGather|texelFetch|textureSize)\s*\(\s*([A-Za-z_]\w*)\s*,", code))
        parameters = re.findall(r"(?:\(|,)\s*(?:in\s+)?sampler2D\s+([A-Za-z_]\w*)\s*(?=[,)])", code)
        sampler_count = len(re.findall(r"\bsampler2D\b", code))
        check("sampler_contract", bool(calls) and not (calls - set(ids) - set(parameters))
              and sampler_count == len(parameters))
        coord_ok = True
        for sampler in ids:
            for call in re.finditer(rf"\b(?:texture|textureLod|textureGrad|textureGather|texelFetch)\s*\(\s*{re.escape(sampler)}\s*,([^;]+?)\)", code):
                if re.search(r"\bvec[34]\s*\(|\.(?:xyz|xyzw|zyx|xzy|yzx|yzw|wzyx)\b", call.group(1)):
                    coord_ok = False
        check("sampler_coordinates", coord_ok)
        declared = set(re.findall(r"\b(?:float|int|uint|bool|vec[234]|ivec[234]|uvec[234]|bvec[234]|mat[234])\s+(_[A-Za-z]\w*)", code))
        macros = set(re.findall(r"^\s*#define\s+(_[A-Za-z]\w*)", code, re.MULTILINE))
        private = set(re.findall(r"\b_[A-Za-z]\w*\b", code))
        check("private_identifiers", not (private - declared - macros - {n.get("id") for n in controls}))
        rejected = [name for name, ok in failures.items() if not ok]
        self.assertEqual(rejected, [], f"Rejected multipass gate(s): {rejected}; details={failures}; shader={code!r}")


if __name__ == "__main__":
    unittest.main()
