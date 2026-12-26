#!/usr/bin/env python3
"""Regression tests for the pinned Android CraftPlugins launcher-template patch."""
from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("add_open_source_craft_plugins.py")
SPEC = importlib.util.spec_from_file_location("add_open_source_craft_plugins", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class CraftPluginsLauncherPatchTest(unittest.TestCase):
    def test_patches_generator_preserves_existing_modules_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            effectcraft = root / "effectcraft"
            artcraft = root / "artcraft"
            upstream = root / "craft-plugins"
            (effectcraft / "assets").mkdir(parents=True)
            (artcraft / "lib").mkdir(parents=True)
            (upstream / "dist").mkdir(parents=True)

            (upstream / "README.md").write_text("CraftPlugins API-v1\n", encoding="utf-8")
            (upstream / "LICENSE").write_text("MIT License\n", encoding="utf-8")
            for filename, effect_id in MODULE.MODULES:
                payload = (
                    b"\x00asm\x01\x00\x00\x00"
                    + b"x" * 1100
                    + b"ec_api_version ec_manifest_ptr ec_manifest_len ec_alloc ec_render "
                    + effect_id.encode("utf-8")
                )
                (upstream / "dist" / filename).write_bytes(payload)

            old_entries = [
                f'            ("builtin_{index}.wasm", include_bytes!("../../../assets/builtin_{index}.wasm")),\n'
                for index in range(11)
            ]
            old_entries.extend([
                '            ("ec_looks_studio.wasm", include_bytes!("../../../assets/looks-compat/ec_looks_studio.wasm")),\n',
                '            ("ec_sapphire_textureflux.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_textureflux.wasm")),\n',
            ])
            template = (
                "const BUILTIN_EFFECTS_VERSION: &str = \"5.5.0\";\n"
                "let bundled_modules: [(&str, &[u8]); 13] = [\n"
                + "".join(old_entries)
                + "];\n"
                '        log::info!("EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V1: scanning {}", plugins_dir.display());\n'
            )
            generator = artcraft / "lib" / "launcher_generator.py"
            generator.write_text(template, encoding="utf-8")
            decoy = artcraft / "lib" / "build-common.sh"
            decoy.write_text("# build driver only\n", encoding="utf-8")

            environment = {
                "EFFECTCRAFT_DIR": str(effectcraft),
                "ARTCRAFT_DIR": str(artcraft),
                "CRAFT_PLUGINS_DIR": str(upstream),
            }
            with patch.dict(os.environ, environment, clear=False):
                MODULE.main()
                first = generator.read_text(encoding="utf-8")
                MODULE.main()
                second = generator.read_text(encoding="utf-8")

            self.assertEqual(first, second)
            self.assertIn("let bundled_modules: &[(&str, &[u8])] = &[", second)
            self.assertNotIn("let bundled_modules: [(&str, &[u8]); 13] = [", second)
            self.assertEqual(second.count(MODULE.MARKER), 1)
            self.assertEqual(second.count("EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V1"), 1)
            for filename, _ in MODULE.MODULES:
                self.assertEqual(second.count(f"../../../assets/craft-plugins/{filename}"), 1)
            for index in range(11):
                self.assertIn(f"builtin_{index}.wasm", second)
            self.assertEqual(decoy.read_text(encoding="utf-8"), "# build driver only\n")
            self.assertTrue((effectcraft / "assets" / "craft-plugins" / "LICENSE").is_file())


if __name__ == "__main__":
    unittest.main()
