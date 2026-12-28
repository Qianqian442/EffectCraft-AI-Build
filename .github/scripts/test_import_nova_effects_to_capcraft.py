#!/usr/bin/env python3
"""Regression tests for CapCraft's native parameter adjustment adapter."""
from __future__ import annotations

import importlib.util
import pathlib
import unittest

SCRIPT = pathlib.Path(__file__).with_name("import_nova_effects_to_capcraft.py")
SPEC = importlib.util.spec_from_file_location("import_nova_effects_to_capcraft", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class CapCraftDisplayLabelTests(unittest.TestCase):
    def test_effect_name_and_category_hide_provenance_badges(self):
        self.assertEqual(module.clean_effect_display_label("Nova · 柔光（移植）"), "柔光")
        self.assertEqual(module.clean_effect_display_label("Open Source: Color"), "Color")
        self.assertEqual(module.clean_effect_display_label("第三方", "其他"), "其他")


class CapCraftAdjustmentTests(unittest.TestCase):
    def test_native_adjustment_keeps_all_numeric_effect_parameters(self):
        source = (
            "internal fun adjustable(p: PackageInfo) = "
            "p.params.filter { it.max > it.min && it.max < 1e6 }.take(4)"
        )
        patched = module.patch_adjustable_parameter_list(source)
        self.assertIn("p.params.filter { it.max > it.min && it.max < 1e6 }", patched)
        self.assertNotIn(".take(4)", patched)

    def test_patch_is_idempotent(self):
        source = (
            "internal fun adjustable(p: PackageInfo) = "
            "p.params.filter { it.max > it.min && it.max < 1e6 }.take(4)"
        )
        once = module.patch_adjustable_parameter_list(source)
        self.assertEqual(module.patch_adjustable_parameter_list(once), once)

    def test_unknown_upstream_contract_fails_closed(self):
        with self.assertRaises(SystemExit):
            module.patch_adjustable_parameter_list(
                "internal fun adjustable(p: PackageInfo) = p.params"
            )


if __name__ == "__main__":
    unittest.main()
