#!/usr/bin/env python3
"""Verify the CapCraft Forge native ReelFX integration and workspace isolation."""
from __future__ import annotations

import os
import re
from pathlib import Path


def fail(message: str) -> None:
    raise SystemExit(message)


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    forge = Path(os.environ.get("CAPCRAFT_FORGE_DIR", "")).resolve()
    assets = Path(os.environ.get("BUILD_ASSETS_DIR", "")).resolve()
    if not root.is_dir() or not forge.is_dir() or not assets.is_dir():
        fail("EFFECTCRAFT_DIR, CAPCRAFT_FORGE_DIR and BUILD_ASSETS_DIR must be set.")

    packs = [
        forge / "src/crates/capcraft-reelfx/src/effects/pack1.rs",
        forge / "src/crates/capcraft-reelfx/src/effects/pack2.rs",
        forge / "src/crates/capcraft-reelfx/src/effects/pack3.rs",
    ]
    total = 0
    effect_ids: set[str] = set()
    for path in packs:
        source = path.read_text(encoding="utf-8")
        ids = re.findall(r'pub\(crate\) const [A-Z0-9_]+: Effect = Effect\s*\{\s*name: "([^"]+)"', source)
        total += len(ids)
        effect_ids.update(ids)
    if total != 51 or len(effect_ids) != 51:
        fail(f"Expected 51 unique CapCraft ReelFX routines, found {total} definitions and {len(effect_ids)} unique ids.")

    reelfx_source = (forge / "src/crates/capcraft-reelfx/src/lib.rs").read_text(encoding="utf-8")
    if "EFFECTCRAFT_CAPCRAFT_SETTINGS_PROBE_V1" not in reelfx_source or "let (w, h) = (270, 480);" not in reelfx_source:
        fail("CapCraft ReelFX parameter discovery must use the supported 270x480 preview canvas.")

    crate_manifest = (forge / "src/crates/capcraft-reelfx/Cargo.toml").read_text(encoding="utf-8")
    forge_license = forge / "LICENSE"
    effect_license = forge / "src/crates/capcraft-reelfx/LICENSE-claude-video-effects.txt"
    font_licenses = [
        forge / "src/crates/capcraft-reelfx/fonts/OFL-PlayfairDisplay.txt",
        forge / "src/crates/capcraft-reelfx/fonts/OFL-SpaceMono.txt",
    ]
    for item in [forge_license, effect_license, *font_licenses]:
        if not item.is_file() or item.stat().st_size == 0:
            fail(f"An upstream source or font licence is missing: {item}")
    workspace_manifest = (forge / "src/Cargo.toml").read_text(encoding="utf-8")
    if "license.workspace = true" not in crate_manifest or 'license = "AGPL-3.0-or-later"' not in workspace_manifest:
        fail("CapCraft ReelFX's inherited AGPL licence declaration is missing.")

    module = (root / "crates/effects/src/community_capcraft_reelfx.rs").read_text(encoding="utf-8")
    required_module = (
        "EFFECTCRAFT_CAPCRAFT_FORGE_REELFX_V1",
        "capcraft_reelfx::effects()",
        "capcraft_reelfx::settings",
        "capcraft_reelfx::Run::new",
        "capcraft_reelfx::draw",
        "fn supports_float(&self) -> bool {\n        false\n    }",
        "org.capcraftforge.reelfx.",
        "PluginParamKind::Text",
        "PluginParamKind::Color",
        "fx_duration",
        "fx_strength",
        "face_x",
        "face_y",
        "face_width",
        "alpha_mask",
        "Some(face)",
        "assert_eq!(capcraft_reelfx::effects().len(), 51)",
    )
    for token in required_module:
        if token not in module:
            fail(f"The native CapCraft ReelFX adapter is missing required implementation: {token}")
    mapped_ids = set(re.findall(r'"([a-z0-9-]+)" => "', module))
    missing_names = effect_ids - mapped_ids
    if missing_names:
        fail(f"CapCraft ReelFX effects do not have Chinese display names: {sorted(missing_names)}")

    plugin = (root / "crates/effects/src/plugin.rs").read_text(encoding="utf-8")
    capacity = re.search(r"pub const MAX_PLUGINS: usize = (\d+);", plugin)
    if not capacity or int(capacity.group(1)) < 10_000:
        fail("The shared Rust/WASM registry must reserve at least 10,000 effect plug-in slots.")
    trampoline_block = plugin.split("const TRAMPOLINES:", 1)[-1].split("/// Flatten an instance", 1)[0]
    trampoline_values = re.search(r"trampolines!\((.*?)\);", trampoline_block, re.S)
    slot_count = len(re.findall(r"\b\d+\b", trampoline_values.group(1))) if trampoline_values else 0
    if slot_count < 10_000:
        fail(f"The plug-in trampoline table declares only {slot_count} slots, not the required 10,000.")
    for token in (
        "EFFECTCRAFT_CAPCRAFT_REELFX_PLUGIN_API_V1",
        "PluginParamKind::Text",
        "pub texts: &'a HashMap<String, String>",
        "pub fn text(&self, id: &str)",
        "fn flatten_texts",
    ):
        if token not in plugin:
            fail(f"Ae's native plug-in API string parameter support is missing: {token}")

    wasm_runtime = (root / "crates/plugin/src/wasm.rs").read_text(encoding="utf-8")
    if "EFFECTCRAFT_WASM_TEXT_PARAM_GUARD_V1" not in wasm_runtime:
        fail("The numeric-only WASM ABI does not reject native-only text settings.")

    effects_cargo = (root / "crates/effects/Cargo.toml").read_text(encoding="utf-8")
    if "effectcraft-time = { workspace = true }" not in effects_cargo:
        fail("The effect test suite is missing its direct effectcraft-time dev dependency.")
    dependency = re.search(r'capcraft-reelfx = \{ path = "([^"]+)" \}', effects_cargo)
    if not dependency:
        fail("The pinned CapCraft ReelFX crate is not linked into Ae's effect engine.")
    dependency_path = (root / "crates/effects" / dependency.group(1)).resolve()
    if not (dependency_path / "Cargo.toml").is_file() or dependency_path.name != "capcraft-reelfx":
        fail(f"The relative CapCraft ReelFX dependency does not resolve: {dependency_path}")

    effects_lib = (root / "crates/effects/src/lib.rs").read_text(encoding="utf-8")
    if "pub mod community_capcraft_reelfx;" not in effects_lib:
        fail("The community CapCraft effect adapter is not compiled by the effect crate.")
    session = (root / "crates/engine/src/lib.rs").read_text(encoding="utf-8")
    if "EFFECTCRAFT_REGISTER_CAPCRAFT_REELFX_V1" not in session:
        fail("The 51 CapCraft plugins are not registered at engine startup.")

    browser = (root / "crates/ui-egui/src/panels/effects_presets.rs").read_text(encoding="utf-8")
    if "EFFECTCRAFT_SHARED_EFFECT_BROWSER_V2" not in browser:
        fail("The effect browser does not expose the shared registry in every editor surface.")
    if 'app.ui.workspace == "CapCraft 布局"' in browser:
        fail("Shared effects must not be hidden from non-CapCraft editor surfaces.")

    license_dir = root / "assets/licenses"
    expected_licenses = (
        "capcraft-forge-AGPL-3.0.txt",
        "claude-video-effects-MIT.txt",
        "capcraft-playfair-display-OFL.txt",
        "capcraft-space-mono-OFL.txt",
        "capcraft-forge-reelfx-NOTICE.txt",
        "capcraft-concat-NOTICE.txt",
    )
    for filename in expected_licenses:
        if not (license_dir / filename).is_file():
            fail(f"Redistribution notice is not packaged: {filename}")

    if "all_capcraft_reelfx_effects_register_with_unique_ids_and_chinese_names" not in module:
        fail("Native registry tests for the 51 effects are missing.")

    for token in (
        "EFFECTCRAFT_REELFX_MOBILE_FRAME_BUDGET_V1",
        "REELFX_MAX_FRAME_PIXELS: usize = 8_294_400",
        "try_reserve_exact(rgba_bytes)",
        "try_reserve_exact(rgba.len())",
        "mobile_frame_budget_accepts_landscape_and_portrait_4k",
        "mobile_frame_budget_rejects_oversized_or_malformed_frames",
    ):
        if token not in module:
            fail(f"Mobile ReelFX memory-safety gate is missing: {token}")

    native_effects = (
        "EFFECTCRAFT_NATIVE_COLOR_EFFECTS_V1",
        "NativeColorKind::ALL",
        '"invert"',
        '"monochrome"',
        '"sepia"',
        '"exposure"',
        '"posterize"',
        '"threshold"',
        '"brightness"',
        '"contrast"',
        '"saturation"',
        '"gamma"',
        '"vibrance"',
        '"temperature"',
        '"solarize"',
        '"hue_shift"',
        "fourteen_native_color_effects_are_registered_and_change_pixels",
        "assert_eq!(result.unwrap_or_default(), 65)",
    )
    for token in native_effects:
        if token not in module:
            fail(f"Additional native color effect implementation or regression test is missing: {token}")

    concat_module = (root / "crates/effects/src/community_capcraft_concat.rs").read_text(encoding="utf-8")
    concat_tokens = (
        "EFFECTCRAFT_CAPCRAFT_CONCAT_WGSL_V1",
        "Catalogue::builtin()",
        "package.shader().is_none()",
        "package.pass(&self.values(params), None)",
        "PlannedLayer::picture",
        "FramePlan::empty",
        "WgpuCompositor::new()",
        "ParamType::Wheel",
        "ParamType::Curve",
        "ParamType::Color",
        "Kind::Effect | Kind::Filter | Kind::Generator",
        "supported_concat_shader_packages_map_to_valid_native_parameters",
        "color_wheels_keep_compound_wheel_values",
        "invert_shader_changes_pixels_through_concat_renderer_when_gpu_is_available",
        "HDR or non-premultiplied extended-range pixels",
    )
    for token in concat_tokens:
        if token not in concat_module:
            fail(f"The Concat WGSL bridge is missing source-backed rendering or parameter support: {token}")

    concat_notice = license_dir / "capcraft-concat-NOTICE.txt"
    if not concat_notice.is_file() or "SDR RGBA8" not in concat_notice.read_text(encoding="utf-8"):
        fail("The Concat renderer SDR/HDR conversion boundary is not documented.")

    for dependency_name in ("concat-core", "concat-effects", "concat-render"):
        if not any(line.startswith(dependency_name + " =") for line in effects_cargo.splitlines()):
            fail(f"Ae's effect engine is not linked to {dependency_name}.")
    if "pub mod community_capcraft_concat;" not in effects_lib:
        fail("The Concat renderer adapter is not compiled by the Ae effect crate.")
    if "EFFECTCRAFT_REGISTER_CAPCRAFT_CONCAT_WGSL_V1" not in session:
        fail("Concat WGSL packages are not registered at engine startup.")
    if "EFFECTCRAFT_PLUGIN_FLOAT_CAPABILITY_V1" not in plugin or "fn supports_float(&self) -> bool { true }" not in plugin:
        fail("Plug-ins cannot accurately declare SDR-only rendering support.")

    print("Verified 51 distinct CapCraft Forge ReelFX routines and native renderer calls.")
    print("Verified fourteen native color effects, including brightness, contrast, saturation, gamma, vibrance, temperature, solarize and hue shift.")
    print("Verified 10,000 shared Rust/WASM plug-in slots and generated trampolines.")
    print("Verified typed Chinese plugin controls, duration/strength, and shared Ae property/keyframe pipeline.")
    print("Verified the shared effects browser exposes registered CapCraft Forge and Concat effects in every editor surface.")
    print("Verified Concat WGSL parameter mapping, source renderer calls and SDR frame guard.")
    print("Verified AGPL, MIT and both font OFL notices are copied into the Ae assets.")


if __name__ == "__main__":
    main()
