#!/usr/bin/env python3
"""Regression tests for injecting the visible stretched layer-time bridge."""
from __future__ import annotations

import importlib.util
import tempfile
import sys
import unittest
from pathlib import Path

SCRIPT = Path("project/.github/scripts/install_nova_android_effect_runtime.py")
if not SCRIPT.is_file():
    SCRIPT = Path(".github/scripts/install_nova_android_effect_runtime.py")
spec = importlib.util.spec_from_file_location("nova_android_installer", SCRIPT)
installer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = installer
spec.loader.exec_module(installer)

TRAIT_FIXTURE = """pub trait EffectHost: Sync {
    fn original(&self) -> Option<&Buf> {
        None
    }

    fn layer(&self, id: u64, masks_and_effects: bool) -> Option<LayerPixels>;
}
"""

UPSTREAM_FIXTURE = """use crate::{Buf, EffectHost};

impl EffectHost for FxHost<'_, '_, '_> {
    fn original(&self) -> Option<&Buf> {
        self.original
    }

    fn particles(&self) -> Option<&dyn effectcraft_effects::psim::ParticleSim> {
        self.r.active_accel().and_then(|a| a.particles())
    }

    fn layer(&self, id: u64, masks_and_effects: bool) -> Option<LayerPixels> {
        let _ = (id, masks_and_effects);
        None
    }
}
"""

class LayerTimeRangeInstallerTests(unittest.TestCase):
    def make_tree(self, source: str) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        trait = root / "crates/effects/src/lib.rs"
        trait.parent.mkdir(parents=True)
        trait.write_text(TRAIT_FIXTURE, encoding="utf-8")
        target = root / "crates/render/src/fx_host.rs"
        target.parent.mkdir(parents=True)
        target.write_text(source, encoding="utf-8")
        return root

    def test_injects_trimmed_stretched_layer_range(self):
        root = self.make_tree(UPSTREAM_FIXTURE)
        installer.patch_effect_host_time_range(root)
        source = (root / "crates/render/src/fx_host.rs").read_text(encoding="utf-8")
        self.assertIn("self.layer.layer_time(self.layer.in_point).seconds()", source)
        self.assertIn("self.layer.layer_time(self.layer.out_point).seconds()", source)
        self.assertIn("let span = end - start;", source)
        self.assertIn(".then_some((start, end))", source)
        self.assertIn("span.abs() > 1e-9", source)
        self.assertEqual(source.count("fn layer_time_range(&self)"), 1)
        trait = (root / "crates/effects/src/lib.rs").read_text(encoding="utf-8")
        self.assertIn("fn layer_time_range(&self) -> Option<(f64, f64)>", trait)
        self.assertIn("Returns the in-point to out-point interval in layer seconds", trait)
        self.assertIn("fn layer_effect_origin(&self) -> Option<[f64; 2]>", trait)
        self.assertIn("fn layer_effect_origin(&self) -> Option<[f64; 2]>", source)
        self.assertIn("self.ctx.effect_bounds(self.layer)", source)

    def test_patch_is_idempotent(self):
        root = self.make_tree(UPSTREAM_FIXTURE)
        installer.patch_effect_host_time_range(root)
        path = root / "crates/render/src/fx_host.rs"
        first = path.read_text(encoding="utf-8")
        installer.patch_effect_host_time_range(root)
        second = path.read_text(encoding="utf-8")
        self.assertEqual(first, second)
        self.assertEqual(second.count("fn layer_time_range(&self)"), 1)

    def test_existing_incompatible_host_bridge_fails_closed(self):
        bad = UPSTREAM_FIXTURE.replace(
            "    fn original(&self) -> Option<&Buf> {",
            "    fn layer_time_range(&self) -> Option<(f64, f64)> { None }\n\n    fn original(&self) -> Option<&Buf> {",
        )
        root = self.make_tree(bad)
        with self.assertRaises(SystemExit):
            installer.patch_effect_host_time_range(root)

    def test_unknown_upstream_layout_fails_closed(self):
        root = self.make_tree("impl EffectHost for FxHost {}")
        with self.assertRaises(SystemExit):
            installer.patch_effect_host_time_range(root)

if __name__ == "__main__":
    unittest.main(verbosity=2)
