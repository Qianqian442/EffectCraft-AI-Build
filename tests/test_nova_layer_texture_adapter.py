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

    def test_layer_texture_source_requires_unique_ids_and_exact_content_input(self):
        duplicate = make_textures(
            'id="inputImg" src="layer" empty="transparent"',
        )
        self.assertIsNone(MODULE.single_pass_runtime_texture_ids(duplicate, "nova.effect.duplicate"))
        no_content = [
            ET.fromstring('<texture id="maskImg" src="layer" empty="transparent"/>'),
        ]
        self.assertIsNone(MODULE.single_pass_runtime_texture_ids(no_content, "nova.effect.no_input"))


if __name__ == "__main__":
    unittest.main()
