from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("convert_nova_effects_to_capcraft.py")
SPEC = importlib.util.spec_from_file_location("convert_nova_effects_to_capcraft", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class NovaCapCraftSubsetTests(unittest.TestCase):
    def write_xml(self, text: str) -> Path:
        root = Path(tempfile.mkdtemp())
        path = root / "effect.xml"
        path.write_text(text, encoding="utf-8")
        self.addCleanup(lambda: root.rmdir() if root.exists() else None)
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        return path

    def test_single_input_single_stage_shader_normalizes(self) -> None:
        path = self.write_xml("""<effect id="nova.effect.safe-brightness" name-en="Safe Brightness" category="color">
<params><texture id="inputImg" src="content"/><slider id="amount" label="Amount" min="0" max="2" default="1" step="0.1"/></params>
<shader><![CDATA[#version 300 es
precision highp float;
uniform sampler2D inputImg;
uniform float amount;
void main() { gl_FragColor = texture2D(inputImg, acScreenNorm) * amount; }
]]></shader></effect>""")
        shader, metadata = MODULE.normalize_shader(path, "nova.effect.safe-brightness")
        self.assertIn("vec4 effect(vec2 uv)", shader)
        self.assertIn("novaSample(", shader)
        self.assertIn("uv)", shader)
        self.assertIn("params.amount", shader)
        self.assertTrue(metadata["native_id"].startswith("capcraft.nova-"))

    def test_additional_texture_is_rejected(self) -> None:
        path = self.write_xml("""<effect id="nova.effect.two-inputs" name-en="Two Inputs" category="distort">
<params><texture id="inputImg" src="content"/><texture id="mask" src="buffer"/></params>
<shader><![CDATA[void main() { gl_FragColor = texture2D(inputImg, acScreenNorm); }]]></shader></effect>""")
        with self.assertRaisesRegex(ValueError, "requires one content texture"):
            MODULE.normalize_shader(path, "nova.effect.two-inputs")

    def test_multipass_is_rejected(self) -> None:
        path = self.write_xml("""<effect id="nova.effect.two-pass" name-en="Two Pass" category="blur">
<params><texture id="inputImg" src="content"/></params><passes><pass/></passes>
<shader><![CDATA[void main() { gl_FragColor = texture2D(inputImg, acScreenNorm); }]]></shader></effect>""")
        with self.assertRaisesRegex(ValueError, "multi-pass"):
            MODULE.normalize_shader(path, "nova.effect.two-pass")

    def test_package_id_uses_capcraft_namespace_and_is_stable(self) -> None:
        first = MODULE.package_id("nova.effect.safe-brightness")
        self.assertTrue(first.startswith("capcraft.nova-"))
        self.assertEqual(first, MODULE.package_id("nova.effect.safe-brightness"))
        self.assertNotEqual(first, MODULE.package_id("nova.effect.safe_brightness"))

    def test_non_finite_parameters_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "non-finite"):
            MODULE.number("nan", 0.0)


if __name__ == "__main__":
    unittest.main()
