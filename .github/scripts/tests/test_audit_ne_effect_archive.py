from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "audit_ne_effect_archive.py"
spec = importlib.util.spec_from_file_location("audit_ne_effect_archive", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class AuditTests(unittest.TestCase):
    def make_archive(self, path: Path):
        xml = """<effect id="demo.blur" name="模糊" category="blur">
          <params><slider id="radius" label="半径" default="3"/></params>
          <shader><![CDATA[void main(){fragColor=texture(inputImg,acScreenNorm);}]]></shader>
        </effect>"""
        script_xml = """<effect id="demo.move" name="沿路径移动">
          <params><slider id="speed" default="1"/></params>
          <script lang="js">return 1;</script>
        </effect>"""
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("source/01_效果定义_XML/blur.xml", xml)
            archive.writestr("source/01_效果定义_XML/move.xml", script_xml)
            archive.writestr("source/03_GLSL抽取/blur.glsl",
                             "void main(){fragColor=texture(inputImg,acScreenNorm);}")
            archive.writestr("source/05_Java_渲染引擎/Renderer.java", "class Renderer {}")

    def test_inventory_separates_shader_and_script_backends(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "sample.zip"
            self.make_archive(archive)
            report = module.audit(archive)
            self.assertEqual(report["counts"]["parsed_definitions"], 2)
            self.assertEqual(report["counts"]["passthrough_shaders"], 1)
            self.assertEqual(report["counts"]["effects_without_shader"], 1)
            self.assertEqual(report["counts"]["effects_with_scripts"], 1)
            self.assertIn("unverified", report["license_status"])

    def test_detects_passthrough_even_with_helper_code(self):
        shader = "vec2 helper(vec2 p){return p;} void main(){fragColor=texture(inputImg,acScreenNorm);}"
        self.assertTrue(module.noop_main(shader))

    def test_does_not_mark_real_processing_as_passthrough(self):
        shader = "void main(){vec4 c=texture(inputImg,acScreenNorm);fragColor=c*0.5;}"
        self.assertFalse(module.noop_main(shader))

    def test_rejects_zip_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "unsafe.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("../escape.xml", "<effect/>")
            with zipfile.ZipFile(archive) as zf:
                with self.assertRaises(ValueError):
                    module.safe_infos(zf)


if __name__ == "__main__":
    unittest.main()
