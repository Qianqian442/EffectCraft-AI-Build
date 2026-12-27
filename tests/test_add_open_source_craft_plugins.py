from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / ".github" / "scripts" / "add_open_source_craft_plugins.py"

MODULES = (
    ("craft_glow.wasm", "org.craftplugins.glow"),
    ("craft_chromatic.wasm", "org.craftplugins.chromatic"),
    ("craft_camera_shake.wasm", "org.craftplugins.shake"),
    ("craft_displacer.wasm", "org.craftplugins.displacer"),
    ("craft_halftone_dither.wasm", "org.craftplugins.halftone"),
    ("craft_vhs_glitch.wasm", "org.craftplugins.vhs"),
    ("craft_pixel_sort.wasm", "org.craftplugins.pixelsort"),
    ("craft_anamorphic_flare.wasm", "org.craftplugins.anamorphic"),
    ("craft_motion_blur_curves.wasm", "org.craftplugins.motionblurcurves"),
    ("craft_reveal.wasm", "org.craftplugins.reveal"),
)

# Match the indentation of the Rust startup block embedded by
# restore_android_plugins.py. The production insertion anchor is deliberately
# indentation-sensitive so we do not patch an unrelated similarly named row.
STARTUP = '''        const BUILTIN_EFFECTS_VERSION: &str = "5.6.0";
        let bundled_modules: [(&str, &[u8]); 19] = [
            ("ec_sapphire_textureflux.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_textureflux.wasm")),
            ("ec_frei0r_contrast0r.wasm", include_bytes!("../../../assets/frei0r/ec_frei0r_contrast0r.wasm")),
        ];
        log::info!("EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V1: scanning {}", plugins_dir.display());
'''


class CraftPluginsBuilderIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.effectcraft = self.root / "effectcraft"
        self.artcraft = self.root / "artcraft"
        self.upstream = self.root / "craft-plugins"
        (self.effectcraft / "assets").mkdir(parents=True)
        (self.artcraft / "lib").mkdir(parents=True)
        (self.upstream / "dist").mkdir(parents=True)
        (self.upstream / "README.md").write_text("CraftPlugins API-v1 source fixture", encoding="utf-8")
        (self.upstream / "LICENSE").write_text("MIT License\nfixture", encoding="utf-8")
        symbols = b"ec_api_version ec_manifest_ptr ec_manifest_len ec_alloc ec_render"
        for filename, effect_id in MODULES:
            payload = b"\\x00asm\\x01\\x00\\x00\\x00" + symbols + effect_id.encode("utf-8")
            payload += b"\\x00" * max(0, 1100 - len(payload))
            (self.upstream / "dist" / filename).write_bytes(payload)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_script(self) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env.update({
            "EFFECTCRAFT_DIR": str(self.effectcraft),
            "ARTCRAFT_DIR": str(self.artcraft),
            "CRAFT_PLUGINS_DIR": str(self.upstream),
        })
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )

    def assert_bundle_installed(self, builder: str) -> None:
        self.assertIn("let bundled_modules: &[(&str, &[u8])] = &[", builder)
        self.assertIn("CraftPlugins-MIT-LICENSE.txt", builder)
        self.assertIn("../../../assets/craft-plugins/LICENSE", builder)
        for filename, _ in MODULES:
            self.assertIn(f"../../../assets/craft-plugins/{filename}", builder)
            self.assertTrue((self.effectcraft / "assets" / "craft-plugins" / filename).is_file())

    def test_patches_modern_launcher_generator_and_is_idempotent(self) -> None:
        generator = self.artcraft / "lib" / "launcher_generator.py"
        generator.write_text("PERSIST_RECIPES = {\\n    \\"effectcraft\\": {\\n" + STARTUP + "    },\\n}\\n", encoding="utf-8")

        first = self.run_script()
        self.assertEqual(first.returncode, 0, first.stdout)
        patched = generator.read_text(encoding="utf-8")
        self.assert_bundle_installed(patched)
        self.assertEqual(patched.count("EFFECTCRAFT_ANDROID_CRAFTPLUGINS_BUNDLE_V1"), 1)
        self.assertIn("ec_frei0r_contrast0r.wasm", patched)

        second = self.run_script()
        self.assertEqual(second.returncode, 0, second.stdout)
        self.assertEqual(generator.read_text(encoding="utf-8"), patched)

    def test_keeps_legacy_build_common_fallback(self) -> None:
        builder = self.artcraft / "lib" / "build-common.sh"
        builder.write_text(STARTUP, encoding="utf-8")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout)
        patched = builder.read_text(encoding="utf-8")
        self.assert_bundle_installed(patched)


if __name__ == "__main__":
    unittest.main()
