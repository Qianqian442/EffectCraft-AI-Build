from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "build_nova_effect_runtime.py"
SPEC = importlib.util.spec_from_file_location("build_nova_effect_runtime_native_ids", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class NativeSourceIdOverrideTests(unittest.TestCase):
    def test_registered_bcc_image_shatter_keeps_one_stable_shared_catalog_id(self):
        source_id = "nova.effect.bcc3dimageshatter"
        self.assertIn(source_id, MODULE.NATIVE_RENDERED_SOURCE_IDS)
        self.assertEqual(MODULE.NATIVE_SOURCE_ID_OVERRIDES.get(source_id), source_id)

    def test_source_city_keeps_its_original_stable_id_for_the_gles_effect(self):
        source_id = "com.alightcreative.effects.city_sdf"
        self.assertEqual(MODULE.NATIVE_SOURCE_ID_OVERRIDES.get(source_id), source_id)


if __name__ == "__main__":
    unittest.main()
