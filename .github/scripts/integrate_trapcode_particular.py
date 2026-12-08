#!/usr/bin/env python3
"""Overlay the native Trapcode-Particular-style particle engine into the pinned Android checkout."""
from __future__ import annotations

import os
import shutil
from pathlib import Path


FILES = (
    "sim/engine.rs",
    "sim/particle_fx.rs",
    "sim/registry.rs",
    "sim/tests.rs",
    "sim.rs",
)
MARKERS = {
    "sim/engine.rs": "EFFECTCRAFT_TRAPCODE_PARTICULAR_PHYSICS_V1",
    "sim/particle_fx.rs": "EFFECTCRAFT_TRAPCODE_PARTICULAR_ENGINE_V1",
    "sim/registry.rs": "EFFECTCRAFT_TRAPCODE_PARTICULAR_SPEC_V1",
    "sim/tests.rs": "EFFECTCRAFT_TRAPCODE_PARTICULAR_REGRESSION_V1",
    "sim.rs": "Trapcode-style Particular",
}


def main() -> None:
    build_assets = Path(os.environ["BUILD_ASSETS_DIR"]).resolve()
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    source_root = build_assets / "vendor/effectcraft/crates/effects/src"
    target_root = effectcraft / "crates/effects/src"

    for relative in FILES:
        source = source_root / relative
        target = target_root / relative
        if not source.is_file() or not target.is_file():
            raise SystemExit(f"Particular integration source is missing: {source if not source.is_file() else target}")
        marker = MARKERS[relative]
        if marker not in source.read_text(encoding="utf-8"):
            raise SystemExit(f"Particular source marker missing from {source}: {marker}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        copied = target.read_text(encoding="utf-8")
        if marker not in copied:
            raise SystemExit(f"Particular source overlay failed for {target}")

    # The timeline-keyframe regression test uses Tick directly. The upstream effects
    # manifest intentionally does not depend on effectcraft-time, so overlay the matching
    # workspace dependency alongside the test source instead of relying on transitive deps.
    source_manifest = build_assets / "vendor/effectcraft/crates/effects/Cargo.toml"
    target_manifest = effectcraft / "crates/effects/Cargo.toml"
    if not source_manifest.is_file() or not target_manifest.is_file():
        raise SystemExit("Particular integration is missing the effects Cargo manifest.")
    manifest = source_manifest.read_text(encoding="utf-8")
    dependency = 'effectcraft-time = { workspace = true }'
    if dependency not in manifest:
        raise SystemExit("Particular test dependency marker is missing from the vendor effects manifest.")
    shutil.copyfile(source_manifest, target_manifest)
    copied_manifest = target_manifest.read_text(encoding="utf-8")
    if dependency not in copied_manifest:
        raise SystemExit("Particular effects manifest overlay did not add effectcraft-time.")

    registry = (target_root / "sim/registry.rs").read_text(encoding="utf-8")
    renderer = (target_root / "sim/particle_fx.rs").read_text(encoding="utf-8")
    engine = (target_root / "sim/engine.rs").read_text(encoding="utf-8")
    tests = (target_root / "sim/tests.rs").read_text(encoding="utf-8")
    required = (
        ('"ec.sim.trapcodeparticular"', registry),
        ("pub(super) fn particular_plan", renderer),
        ("pub(super) fn particular_phys", renderer),
        ("pub emitter_shape: u32", engine),
        ("pub turbulence_scale: f32", engine),
        ("pub turbulence_strength: f32", engine),
        ("pub turbulence_directional: bool", engine),
        ("pub collision_mode: u32", engine),
        ("pub collision_sub_emitters: u32", engine),
        ("physics/collisionMode", registry),
        ("physics/collisionY", registry),
        ("physics/subEmitterCount", registry),
        ("physics/subEmitterVelocity", registry),
        ("particular_turbulence_is_additive_and_keeps_the_selected_base_motion_model", tests),
        ("particular_collision_plane_supports_bounce_slide_and_kill", tests),
        ("particular_collision_sub_emitters_spawn_stable_children", tests),
        ("particular_controls_are_real_animatable_properties_for_the_timeline", tests),
        ("particular_box_emitter_stays_within_its_configured_volume", tests),
        ("particular_ring_emitter_stays_on_its_ring_at_birth", tests),
        ("trapcode_particular_renders_with_its_own_emitter_and_turbulence_controls", tests),
    )
    missing = [token for token, source in required if token not in source]
    if missing:
        raise SystemExit("Particular engine integration is incomplete: " + "; ".join(missing))

    print("EFFECTCRAFT_TRAPCODE_PARTICULAR_V2: deterministic CPU particle state, 3D emitters, additive turbulence, collision responses, impact sub-emitters and mobile Chinese controls integrated")
    print("Particular regression tests are present; Rust tests must pass before this effect is marked verified.")


if __name__ == "__main__":
    main()
