from __future__ import annotations

import importlib.util
import struct
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "build_nova_effect_runtime.py"
SPEC = importlib.util.spec_from_file_location("build_nova_effect_runtime_city_asset", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


CITY_ID = "com.alightcreative.effects.city_sdf"
ROOT = Path(__file__).resolve().parents[1]
CITY_ASSET = ROOT / "vendor" / "effectcraft" / "crates" / "effects" / "assets" / "nova-city-environment.png"


def texture_nodes(environment_path: str = "textures/cubemaps.png") -> list[ET.Element]:
    root = ET.fromstring(
        f"""
        <effect><params>
          <texture id="inputImg" srcType="content" />
          <texture id="envTex" srcType="image" src="{environment_path}" />
        </params></effect>
        """
    )
    return [node for node in list(root.find("params")) if node.tag.lower() == "texture"]


class CityEnvironmentTextureContractTests(unittest.TestCase):
    def test_bundled_environment_is_the_original_lossless_png(self):
        data = CITY_ASSET.read_bytes()
        self.assertEqual(data[:8], b"\\x89PNG\\r\\n\\x1a\\n")
        self.assertEqual(struct.unpack(">II", data[16:24]), (181, 93))
    def test_only_the_original_city_effect_accepts_the_pinned_environment_image(self):
        nodes = texture_nodes()
        self.assertEqual(
            MODULE.single_pass_runtime_texture_ids(nodes, CITY_ID),
            ["inputImg", "envTex"],
        )
        self.assertIsNone(
            MODULE.single_pass_runtime_texture_ids(nodes, "nova.effect.some-other-effect")
        )

    def test_external_or_changed_image_paths_remain_blocked(self):
        nodes = texture_nodes("../private/image.png")
        self.assertIsNone(MODULE.single_pass_runtime_texture_ids(nodes, CITY_ID))

    def test_extra_or_renamed_samplers_remain_blocked(self):
        nodes = texture_nodes()
        nodes.append(ET.fromstring('<texture id="extra" srcType="image" src="textures/other.png"/>'))
        self.assertIsNone(MODULE.single_pass_runtime_texture_ids(nodes, CITY_ID))

        renamed = texture_nodes()
        renamed[1].set("id", "environment")
        self.assertIsNone(MODULE.single_pass_runtime_texture_ids(renamed, CITY_ID))

    def test_environment_resource_is_not_mistaken_for_the_content_frame(self):
        nodes = texture_nodes()
        self.assertEqual(MODULE.runtime_texture_source(CITY_ID, nodes[0]), "Buffer")
        self.assertEqual(MODULE.runtime_texture_source(CITY_ID, nodes[1]), "CityEnvironment")
        self.assertEqual(MODULE.runtime_texture_source("other.effect", nodes[1]), "Buffer")

    def test_original_wrapped_image_sampler_syntax_is_lowered(self):
        source = """
            vec3 env = texture2DCv(envTex.texture, uv).xyz;
            vec4 source = texture2DCv(inputImg.texture, uv);
        """
        lowered = MODULE.normalize_single_pass_gles_shader_source(
            source, {"inputImg", "envTex"}
        )
        self.assertIn("texture(envTex, uv)", lowered)
        self.assertIn("texture(inputImg, uv)", lowered)


if __name__ == "__main__":
    unittest.main()
