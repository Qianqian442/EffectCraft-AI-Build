from __future__ import annotations
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / ".github" / "scripts" / "restore_android_plugins.py"


class RestoreAndroidPluginsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.effectcraft = base / "effectcraft"
        self.artcraft = base / "artcraft"
        (self.effectcraft / "crates/host/src").mkdir(parents=True)
        (self.effectcraft / "crates/engine/src/cmd").mkdir(parents=True)
        (self.effectcraft / "crates/ui-egui/src/menus").mkdir(parents=True)
        assets = self.effectcraft / "assets"
        for folder in ("free-materials", "sapphire-compat", "rsmb-compat", "looks-compat", "frei0r"):
            (assets / folder).mkdir(parents=True)
        for name in ("light_leak.png", "film_burn.png", "anamorphic_flare.png", "halftone.png",
                     "gradient_wipe.png", "bokeh.png", "dust_scratches.png", "film_grain.png",
                     "manifest.json", "LICENSE.txt"):
            (assets / "free-materials" / name).write_bytes(b"fixture")
        for name in ("ec_sapphire_glow.wasm", "ec_sapphire_aura.wasm", "ec_sapphire_lensflare.wasm",
                     "ec_sapphire_blur.wasm", "ec_sapphire_distort.wasm", "ec_sapphire_stylize.wasm",
                     "ec_sapphire_glint.wasm", "ec_sapphire_rays.wasm", "ec_sapphire_halftone.wasm",
                     "ec_sapphire_pixelsort.wasm", "ec_sapphire_textureflux.wasm"):
            (assets / "sapphire-compat" / name).write_bytes(b"fixture")
        (assets / "rsmb-compat/ec_rsmb_motion_blur.wasm").write_bytes(b"fixture")
        (assets / "looks-compat/ec_looks_studio.wasm").write_bytes(b"fixture")
        (assets / "frei0r/GPL-2.0.txt").write_text("GNU GENERAL PUBLIC LICENSE", encoding="utf-8")
        (assets / "frei0r/GPL-2.0-source.tar.gz").write_bytes(b"source archive fixture")
        for name in ("ec_frei0r_brightness.wasm", "ec_frei0r_invert0r.wasm", "ec_frei0r_posterize.wasm",
                     "ec_frei0r_threshold0r.wasm", "ec_frei0r_saturat0r.wasm", "ec_frei0r_contrast0r.wasm"):
            (assets / "frei0r" / name).write_bytes(b"fixture")

        (self.effectcraft / "crates/host/Cargo.toml").write_text(
            'effectcraft-plugin = { workspace = true, features = ["wasm"] }\n'
            "[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]\n",
            encoding="utf-8")
        (self.effectcraft / "crates/host/src/lib.rs").write_text(
            "effectcraft_plugin::wasm_available()\neffectcraft_plugin::loader\n", encoding="utf-8")
        (self.effectcraft / "crates/engine/src/cmd/effect.rs").write_text(
            '"effect.plugins.list"\n"effect.plugins.load"\nfn plugins_load(\n', encoding="utf-8")
        (self.effectcraft / "crates/ui-egui/src/menus/frontend.rs").write_text(
            '"effect.plugins.load"\nAsk::Open(&["wasm", "wat"])\n'
            '"file.installScript" | "file.installScriptUIPanel"\nAsk::Open(&["jsx", "js"])\n',
            encoding="utf-8")

        generator = self.artcraft / "lib/launcher_generator.py"
        generator.parent.mkdir(parents=True)
        generator.write_text('''PERSIST_RECIPES = {
    "effectcraft": {
        "load": \'\'\'inner.session.autosave.background = true;
    inner.session.config = Some(std::sync::Arc::new(@ENGINE@::config::DirConfig::new(dir)));
    inner.session.load_settings();
    if let Some(recovery) = inner.session.begin_recovery() {
        inner.offer_recovery(recovery);
    }\'\'\',
        "save": "inner.session.save_prefs();",
    },
}
SPECIAL = {"effectcraft": {"construct": "EffectcraftApp::new(effectcraft_host::session())"}}
''', encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self):
        env = os.environ.copy()
        env["EFFECTCRAFT_DIR"] = str(self.effectcraft)
        env["ARTCRAFT_DIR"] = str(self.artcraft)
        return subprocess.run([sys.executable, str(SCRIPT)], env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def test_patches_modular_launcher_and_is_idempotent(self):
        target = self.artcraft / "lib/launcher_generator.py"
        first = self.run_script()
        self.assertEqual(first.returncode, 0, first.stdout)
        patched = target.read_text(encoding="utf-8")
        self.assertEqual(patched.count("EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V1"), 2)
        self.assertIn('inner.session.execute(\n            "effect.plugins.load"', patched)
        self.assertIn("inner.session.load_settings();", patched)
        self.assertLess(patched.index("effect.plugins.load"), patched.index("inner.session.load_settings();"))
        for name in ("ec_sapphire_glow.wasm", "ec_rsmb_motion_blur.wasm", "ec_looks_studio.wasm",
                     "light_leak.png", "LICENSE.txt"):
            self.assertIn(name, patched)
        for name in ("ec_frei0r_brightness.wasm", "ec_frei0r_invert0r.wasm", "ec_frei0r_posterize.wasm",
                     "ec_frei0r_threshold0r.wasm", "ec_frei0r_saturat0r.wasm", "ec_frei0r_contrast0r.wasm"):
            self.assertIn(name, patched)
        self.assertIn("Frei0r-GPL-2.0.txt", patched)
        self.assertIn("../../../assets/frei0r/GPL-2.0.txt", patched)
        self.assertIn("EFFECTCRAFT_ANDROID_FREI0R_GPL_SOURCE_V1", patched)
        self.assertIn("Frei0r-GPL-2.0-source.tar.gz", patched)
        self.assertIn("../../../assets/frei0r/GPL-2.0-source.tar.gz", patched)
        second = self.run_script()
        self.assertEqual(second.returncode, 0, second.stdout)
        self.assertEqual(target.read_text(encoding="utf-8"), patched)
        self.assertIn("already patched", second.stdout)

    def test_refuses_partial_frei0r_bundle_when_marker_exists(self):
        target = self.artcraft / "lib/launcher_generator.py"
        first = self.run_script()
        self.assertEqual(first.returncode, 0, first.stdout)
        patched = target.read_text(encoding="utf-8")
        damaged = patched.replace(
            'include_bytes!("../../../assets/frei0r/ec_frei0r_brightness.wasm")',
            'include_bytes!("../../../assets/frei0r/missing_brightness.wasm")',
            1,
        )
        self.assertNotEqual(damaged, patched)
        target.write_text(damaged, encoding="utf-8")
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("incomplete Frei0r GPL bundle", result.stdout)

    def test_refuses_unknown_modular_anchor(self):
        target = self.artcraft / "lib/launcher_generator.py"
        target.write_text('PERSIST_RECIPES = {}\n"effectcraft": {}\n'
                          'EffectcraftApp::new(effectcraft_host::session())\n'
                          'inner.session.load_settings();\n', encoding="utf-8")
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("refusing to patch an unexpected upstream version", result.stdout)


if __name__ == "__main__":
    unittest.main()
