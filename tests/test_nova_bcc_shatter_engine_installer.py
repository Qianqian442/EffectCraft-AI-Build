from __future__ import annotations

import importlib.util
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github" / "scripts" / "integrate_nova_native_effects.py"
SPEC = importlib.util.spec_from_file_location("integrate_nova_native_effects_bcc_test", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class BccShatterInstallerTests(unittest.TestCase):
    def test_installer_copies_helper_core_and_full_registry_idempotently(self):
        source_effects = ROOT / "vendor" / "effectcraft" / "crates" / "effects" / "src"
        with tempfile.TemporaryDirectory(prefix="ae-bcc-shatter-install-") as tmp:
            temp_root = Path(tmp)
            assets_repo = temp_root / "assets"
            target_engine = temp_root / "engine"

            for relative in (
                "sim2.rs",
                "sim2/shatter.rs",
                "sim2/registry.rs",
                "sim2/tests.rs",
            ):
                target = assets_repo / "vendor" / "effectcraft" / "crates" / "effects" / "src" / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_effects / relative, target)

            target_src = target_engine / "crates" / "effects" / "src"
            (target_src / "sim2").mkdir(parents=True)
            (target_src / "sim2.rs").write_text(
                "use rayon::prelude::*;\n"
                "use crate::{Buf, EffectCtx, EffectSpec, col, num, p, popup, slider};\n\n"
                "#[cfg(test)]\nmod tests;\n",
                encoding="utf-8",
            )
            (target_src / "sim2" / "shatter.rs").write_text(
                "fn shatter_impl() {}\n",
                encoding="utf-8",
            )
            (target_src / "sim2" / "registry.rs").write_text(
                "fn specs() {}\n",
                encoding="utf-8",
            )
            (target_src / "sim2" / "tests.rs").write_text(
                "// pinned engine test placeholder\n",
                encoding="utf-8",
            )

            MODULE.patch_bcc_adapter(target_engine, assets_repo)
            MODULE.patch_bcc_adapter(target_engine, assets_repo)

            installed_sim2 = (target_src / "sim2.rs").read_text(encoding="utf-8")
            installed_shatter = (target_src / "sim2" / "shatter.rs").read_text(encoding="utf-8")
            installed_registry = (target_src / "sim2" / "registry.rs").read_text(encoding="utf-8")
            installed_tests = (target_src / "sim2" / "tests.rs").read_text(encoding="utf-8")

            self.assertEqual(installed_sim2.count("pub(crate) fn bcc_shatter_repetition_limit("), 1)
            self.assertEqual(installed_sim2.count("// NOVA_BCC_IMAGE_SHATTER_ADAPTER_V1"), 1)
            self.assertEqual(installed_sim2.count("pub(crate) fn bcc_image_shatter("), 1)
            self.assertIn("fn bcc_pattern_cells(", installed_shatter)
            self.assertIn("let bcc_velocity_angle = if bcc_mode", installed_shatter)
            self.assertIn("let piece_alpha = if bcc_mode", installed_shatter)
            self.assertEqual(installed_registry.count('id: "nova.effect.bcc3dimageshatter"'), 1)
            self.assertIn('name: "BCC 三维图像碎片"', installed_registry)
            self.assertIn('p("mixWithOriginal", "与原画面混合"', installed_registry)
            self.assertIn("fn bcc_3d_image_shatter_is_registered_with_its_native_controls()", installed_tests)
            self.assertIn("assert_eq!(spec.params.len(), 44", installed_tests)


if __name__ == "__main__":
    unittest.main()
