#!/usr/bin/env python3
"""Regression test for the Nova GLES screen/layer geometry host installer."""
from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
SCRIPT = ROOT / ".github/scripts/install_nova_android_effect_runtime.py"
if not SCRIPT.is_file():
    SCRIPT = ROOT / "build-assets/.github/scripts/install_nova_android_effect_runtime.py"
SOURCE_HOST = ROOT / "vendor/effectcraft/crates/render/src/fx_host.rs"
if not SOURCE_HOST.is_file():
    SOURCE_HOST = ROOT / "build-assets/vendor/effectcraft/crates/render/src/fx_host.rs"
if not SCRIPT.is_file() or not SOURCE_HOST.is_file():
    raise SystemExit("Nova geometry installer or pinned source host is missing.")

SPEC = importlib.util.spec_from_file_location("nova_android_geometry_installer", SCRIPT)
INSTALLER = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = INSTALLER
SPEC.loader.exec_module(INSTALLER)

TRAIT_FIXTURE = """pub trait EffectHost: Sync {
    fn original(&self) -> Option<&Buf> { None }
    fn audio(&self, id: u64, start: f64, frames: usize, rate: u32) -> Option<Vec<f32>>;
}
"""

HOST_FIXTURE = """use super::{Buf, EffectHost, EvalCtx, Layer, LayerPixels, Renderer, Tick};
impl FxHost<'_, '_, '_> {
    fn pixels(&self, other: &Layer, buf: Buf, layer_space: bool) -> LayerPixels {
        let size = [1.0, 1.0];
        let _ = (other, layer_space);
        LayerPixels { buf, size }
    }
}

/// The comp's camera and first light relative to layer.
impl EffectHost for FxHost<'_, '_, '_> {
    fn original(&self) -> Option<&Buf> { self.original }
    fn particles(&self) -> Option<&dyn effectcraft_effects::psim::ParticleSim> { None }
    fn audio(&self, id: u64, start: f64, frames: usize, rate: u32) -> Option<Vec<f32>> {
        let _ = (id, start, frames, rate); None
    }
    fn self_at(&self, layer_time: f64, effects: usize) -> Option<Buf> {
        let _ = (layer_time, effects); None
    }
}
"""

with tempfile.TemporaryDirectory(prefix="nova-geometry-host-") as temp:
    root = Path(temp)
    trait = root / "crates/effects/src/lib.rs"
    trait.parent.mkdir(parents=True)
    trait.write_text(TRAIT_FIXTURE, encoding="utf-8")
    host = root / "crates/render/src/fx_host.rs"
    host.parent.mkdir(parents=True)
    host.write_text(HOST_FIXTURE, encoding="utf-8")

    INSTALLER.patch_effect_host_time_range(root)
    INSTALLER.patch_effect_host_geometry_trait(root)
    INSTALLER.patch_effect_host_spatial_bridge(root, SOURCE_HOST)
    first_trait = trait.read_text(encoding="utf-8")
    first_host = host.read_text(encoding="utf-8")

    INSTALLER.patch_effect_host_time_range(root)
    INSTALLER.patch_effect_host_geometry_trait(root)
    INSTALLER.patch_effect_host_spatial_bridge(root, SOURCE_HOST)
    second_trait = trait.read_text(encoding="utf-8")
    second_host = host.read_text(encoding="utf-8")

    assert first_trait == second_trait
    assert first_host == second_host
    for signature in (
        "fn layer_time_range(",
        "fn audio_at_layer_time(",
        "fn layer_to_screen(",
        "fn comp_size(",
        "fn layer_location(",
        "fn layer_velocity(",
        "fn text_metrics(",
    ):
        assert signature in first_trait, signature
    for signature in (
        "fn anchor_location_at(",
        "fn layer_time_range(",
        "fn audio_at_layer_time(",
        "fn layer_to_screen(",
        "fn comp_size(",
        "fn layer_location(",
        "fn layer_velocity(",
        "fn text_metrics(",
    ):
        assert signature in first_host, signature

print("PASS: live Nova geometry, motion and text host methods install once and remain idempotent.")
