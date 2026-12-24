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
    "sim/sprites.rs",
    "sim.rs",
)
MARKERS = {
    "sim/engine.rs": "EFFECTCRAFT_TRAPCODE_PARTICULAR_PHYSICS_V1",
    "sim/particle_fx.rs": "EFFECTCRAFT_TRAPCODE_PARTICULAR_ENGINE_V1",
    "sim/registry.rs": "EFFECTCRAFT_TRAPCODE_PARTICULAR_SPEC_V1",
    "sim/tests.rs": "EFFECTCRAFT_TRAPCODE_PARTICULAR_REGRESSION_V1",
    "sim/sprites.rs": "EFFECTCRAFT_TRAPCODE_PARTICULAR_SPHERE_LIGHTING_V1",
    "sim.rs": "Trapcode-style Particular",
}


SPHERE_LIT_GPU_FALLBACK_MARKER = "EFFECTCRAFT_TRAPCODE_PARTICULAR_SPHERE_LIT_GPU_FALLBACK_V1"
SPHERE_LIT_GPU_FALLBACK_ARM = "            Shape::SphereLit { .. } => return None,"
SPHERE_GPU_ANCHOR = "            Shape::Sphere => (2.0, 0.0, 0.0),"


def ensure_sphere_lit_gpu_cpu_fallback(effectcraft: Path) -> str:
    """Make the pinned GPU sprite path decline custom-lit spheres so the frame uses the CPU oracle."""
    path = effectcraft / "crates/gpu/src/fx_sim.rs"
    if not path.is_file():
        raise SystemExit(f"Particular GPU sprite adapter is missing: {path}")
    source = path.read_text(encoding="utf-8")
    if SPHERE_LIT_GPU_FALLBACK_MARKER in source:
        if source.count(SPHERE_LIT_GPU_FALLBACK_ARM) != 1:
            raise SystemExit("SphereLit fallback marker exists without exactly one matching GPU fallback arm")
        return source
    if source.count(SPHERE_LIT_GPU_FALLBACK_ARM) > 1:
        raise SystemExit("GPU sprite contains duplicate SphereLit fallback arms")
    if SPHERE_LIT_GPU_FALLBACK_ARM in source:
        source = source.replace(
            SPHERE_LIT_GPU_FALLBACK_ARM,
            "            // " + SPHERE_LIT_GPU_FALLBACK_MARKER + "\n" + SPHERE_LIT_GPU_FALLBACK_ARM,
            1,
        )
    else:
        if "Shape::SphereLit" in source:
            raise SystemExit("GPU sprite has an unrecognized SphereLit implementation; refusing to overwrite it")
        if source.count(SPHERE_GPU_ANCHOR) != 1:
            raise SystemExit("GPU sprite Shape::Sphere match anchor changed; cannot add safe SphereLit CPU fallback")
        source = source.replace(
            SPHERE_GPU_ANCHOR,
            SPHERE_GPU_ANCHOR + "\n"
            "            // " + SPHERE_LIT_GPU_FALLBACK_MARKER + "\n"
            "            // Preserve the effect's custom light rig through the CPU reference shader.\n"
            + SPHERE_LIT_GPU_FALLBACK_ARM,
            1,
        )
    if source.count(SPHERE_LIT_GPU_FALLBACK_MARKER) != 1 or source.count(SPHERE_LIT_GPU_FALLBACK_ARM) != 1:
        raise SystemExit("SphereLit GPU fallback patch did not produce one uniquely marked match arm")
    path.write_text(source, encoding="utf-8")
    return source


def main() -> None:
    build_assets = Path(os.environ["BUILD_ASSETS_DIR"]).resolve()
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    source_root = build_assets / "vendor/effectcraft/crates/effects/src"
    target_root = effectcraft / "crates/effects/src"
    effects_cargo = effectcraft / "crates/effects/Cargo.toml"
    if not effects_cargo.is_file():
        raise SystemExit(f"Particular effects Cargo manifest is missing: {effects_cargo}")
    effects_cargo_text = effects_cargo.read_text(encoding="utf-8")
    dev_dependency = 'effectcraft-time = { workspace = true }'
    if dev_dependency not in effects_cargo_text:
        if "[dev-dependencies]" in effects_cargo_text:
            effects_cargo_text = effects_cargo_text.replace(
                "[dev-dependencies]",
                "[dev-dependencies]\n" + dev_dependency,
                1,
            )
        else:
            effects_cargo_text = effects_cargo_text.rstrip() + "\n\n[dev-dependencies]\n" + dev_dependency + "\n"
        effects_cargo.write_text(effects_cargo_text, encoding="utf-8")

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

    gpu_fx_sim = ensure_sphere_lit_gpu_cpu_fallback(effectcraft)

    registry = (target_root / "sim/registry.rs").read_text(encoding="utf-8")
    renderer = (target_root / "sim/particle_fx.rs").read_text(encoding="utf-8")
    sprites = (target_root / "sim/sprites.rs").read_text(encoding="utf-8")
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
        ("pub collision_plane_y: Option<f32>", engine),
        ("pub sub_emitter_count: u32", engine),
        ("collision_plane_y = (pr.e(\"collision/enabled\") == 1)", renderer),
        ("Shape::SphereLit", sprites),
        (SPHERE_LIT_GPU_FALLBACK_MARKER, gpu_fx_sim),
        (SPHERE_LIT_GPU_FALLBACK_ARM, gpu_fx_sim),
        ("lighting/direction", registry),
        ("particular_sphere_lighting_parameters_change_the_rendered_frame", tests),
        ("subEmitter/trigger", registry),
        ("particular_collision_plane_bounces_and_emits_secondary_particles", tests),
        ("particular_turbulence_is_additive_and_keeps_the_selected_base_motion_model", tests),
        ("particular_controls_are_real_animatable_properties_for_the_timeline", tests),
        ("particular_box_emitter_stays_within_its_configured_volume", tests),
        ("particular_ring_emitter_stays_on_its_ring_at_birth", tests),
        ("trapcode_particular_renders_with_its_own_emitter_and_turbulence_controls", tests),
    )
    missing = [token for token, source in required if token not in source]
    if missing:
        raise SystemExit("Particular engine integration is incomplete: " + "; ".join(missing))

    print("EFFECTCRAFT_TRAPCODE_PARTICULAR_V1: independent CPU particle state, emitter geometries, turbulence, collision plane, secondary emitters, adjustable sphere lighting, 3D camera and mobile Chinese controls integrated")
    print("Particular regression tests are present; Rust tests must pass before this effect is marked verified.")


if __name__ == "__main__":
    main()
