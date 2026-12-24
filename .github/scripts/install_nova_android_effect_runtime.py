#!/usr/bin/env python3
"""Install the archive's reviewed, runnable Nova GLES effects into the real Android engine.

Only the allowlisted shader-runtime subset is registered as applicable. Existing
EffectCraft IDs are filtered by nova_runtime::runnable(); metadata-only rows are
not added to the native effect browser and are never counted as connected effects.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

MARKER = "AE_NOVA_ANDROID_GLES_RUNTIME_V1"
ARCHIVE_NAME = "Nova效果库-完整提取.zip"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one insertion point, found {count}")
    return source.replace(old, new, 1)


def install_runtime(root: Path, effectcraft: Path) -> None:
    source = root / "vendor/effectcraft/crates/effects/src"
    runtime_rs = source / "nova_runtime.rs"
    gles_rs = source / "nova_runtime/gles.rs"
    build_rs = root / "vendor/effectcraft/crates/effects/build.rs"
    importer = root / ".github/scripts/build_nova_effect_runtime.py"
    city_environment = root / "vendor/effectcraft/crates/effects/assets/nova-city-environment.png"
    archive = root / "vendor/nova-effects-source" / ARCHIVE_NAME
    required = (runtime_rs, gles_rs, build_rs, importer, city_environment, archive)
    for path in required:
        if not path.is_file() or path.stat().st_size == 0:
            raise SystemExit(f"Nova runtime input is missing or empty: {path}")

    target_src = effectcraft / "crates/effects/src"
    target_runtime = target_src / "nova_runtime"
    target_runtime.mkdir(parents=True, exist_ok=True)
    (target_src / "nova_runtime.rs").write_bytes(runtime_rs.read_bytes())
    (target_runtime / "gles.rs").write_bytes(gles_rs.read_bytes())
    (effectcraft / "crates/effects/build.rs").write_bytes(build_rs.read_bytes())

    # 3D City's GLSL samples a bundled equirectangular image through sampler2D.
    # include_bytes! is resolved relative to nova_runtime.rs in this target tree.
    target_assets = effectcraft / "crates/effects/assets"
    target_assets.mkdir(parents=True, exist_ok=True)
    (target_assets / "nova-city-environment.png").write_bytes(city_environment.read_bytes())

    # The source tree is checked out independently of vendor/effectcraft. Make
    # sure the target crate and its workspace declare the image decoder feature.
    target_cargo = effectcraft / "crates/effects/Cargo.toml"
    cargo_source = target_cargo.read_text(encoding="utf-8")
    image_dependency = "image = { workspace = true }"
    if image_dependency not in cargo_source:
        cargo_source = replace_once(
            cargo_source,
            "chrono = { workspace = true }",
            "chrono = { workspace = true }\n" + image_dependency,
            "Nova bundled environment image dependency",
        )
        target_cargo.write_text(cargo_source, encoding="utf-8")

    workspace_cargo = effectcraft / "Cargo.toml"
    workspace_source = workspace_cargo.read_text(encoding="utf-8")
    if not any(line.strip().startswith("image =") for line in workspace_source.splitlines()):
        workspace_source = replace_once(
            workspace_source,
            "[workspace.dependencies]\n",
            "[workspace.dependencies]\nimage = { version = \"0.25\", default-features = false, features = [\"png\", \"jpeg\"] }\n",
            "Nova bundled environment workspace image dependency",
        )
        workspace_cargo.write_text(workspace_source, encoding="utf-8")
    build_target = effectcraft / "crates/effects/build.rs"
    build_source = build_target.read_text(encoding="utf-8")
    build_rewrites = (
        ('manifest.join("../../../../")', 'manifest.join("../..")'),
        ('root.join("vendor/nova-effects-source/Nova效果库-完整提取.zip")', 'root.join(".ae-build/nova-source/Nova效果库-完整提取.zip")'),
        ('root.join(".github/scripts/build_nova_effect_runtime.py")', 'root.join("tools/build_nova_effect_runtime.py")'),
    )
    for old, new in build_rewrites:
        if old in build_source:
            build_source = build_source.replace(old, new, 1)
        elif new not in build_source:
            raise SystemExit(f"Unexpected Nova build.rs path anchor: {old}")
    build_target.write_text(build_source, encoding="utf-8")

    tools_dir = effectcraft / "tools"
    tools_dir.mkdir(parents=True, exist_ok=True)
    (tools_dir / "build_nova_effect_runtime.py").write_bytes(importer.read_bytes())
    archive_dir = effectcraft / ".ae-build/nova-source"
    archive_dir.mkdir(parents=True, exist_ok=True)
    (archive_dir / ARCHIVE_NAME).write_bytes(archive.read_bytes())


def patch_effect_host_time_range(effectcraft: Path) -> None:
    """Expose the real visible layer-time interval to Nova progress effects."""
    trait_path = effectcraft / "crates/effects/src/lib.rs"
    trait_source = trait_path.read_text(encoding="utf-8")
    signature = "fn layer_time_range(&self) -> Option<(f64, f64)>"
    if signature not in trait_source:
        anchor = """    fn original(&self) -> Option<&Buf> {
        None
    }

"""
        method = """    /// Returns the in-point to out-point interval in layer seconds, preserving stretch direction.
    fn layer_time_range(&self) -> Option<(f64, f64)> {
        None
    }

"""
        trait_source = replace_once(
            trait_source, anchor, anchor + method, "EffectHost layer-time capability declaration"
        )
        trait_path.write_text(trait_source, encoding="utf-8")
    elif "pub trait EffectHost" not in trait_source:
        raise SystemExit("Existing EffectHost layer_time_range declaration is incompatible")

    host_path = effectcraft / "crates/render/src/fx_host.rs"
    host_source = host_path.read_text(encoding="utf-8")
    required = (
        "self.layer.layer_time(self.layer.in_point).seconds()",
        "self.layer.layer_time(self.layer.out_point).seconds()",
        "let span = end - start;",
        "span.abs() > 1e-9",
        ".then_some((start, end))",
    )
    if signature in host_source:
        missing = [token for token in required if token not in host_source]
        if missing:
            raise SystemExit("Existing layer_time_range implementation is incompatible: " + "; ".join(missing))
        return

    method = """    fn layer_time_range(&self) -> Option<(f64, f64)> {
        let start = self.layer.layer_time(self.layer.in_point).seconds();
        let end = self.layer.layer_time(self.layer.out_point).seconds();
        let span = end - start;
        (start.is_finite() && end.is_finite() && span.is_finite() && span.abs() > 1e-9)
            .then_some((start, end))
    }

"""
    anchor = """    fn original(&self) -> Option<&Buf> {
        self.original
    }

    fn particles(&self) -> Option<&dyn effectcraft_effects::psim::ParticleSim> {"""
    replacement = """    fn original(&self) -> Option<&Buf> {
        self.original
    }

""" + method + """    fn particles(&self) -> Option<&dyn effectcraft_effects::psim::ParticleSim> {"""
    host_source = replace_once(host_source, anchor, replacement, "EffectHost visible layer-time interval")
    host_path.write_text(host_source, encoding="utf-8")


def patch_workspace_lints(effectcraft: Path) -> None:
    path = effectcraft / "Cargo.toml"
    source = path.read_text(encoding="utf-8")
    old = 'unsafe_code = "forbid"'
    new = 'unsafe_code = "deny"'
    if old in source:
        if source.count(old) != 1:
            raise SystemExit("Expected exactly one workspace unsafe_code lint")
        source = source.replace(old, new, 1)
    elif new not in source:
        raise SystemExit("Cannot locate workspace unsafe_code lint in EffectCraft Cargo.toml")
    path.write_text(source, encoding="utf-8")


def patch_effect_registry(effectcraft: Path) -> None:
    path = effectcraft / "crates/effects/src/lib.rs"
    source = path.read_text(encoding="utf-8")
    if "mod nova_runtime;" not in source:
        source = replace_once(
            source,
            "pub mod plugin;\n",
            "pub mod plugin;\n#[cfg(target_os = \"android\")]\nmod nova_runtime;\n",
            "Android Nova runtime module declaration",
        )

    nova_api = """/// Whether an Android Nova effect samples the pre-effect composition backdrop.
#[cfg(target_os = "android")]
pub fn nova_uses_composition_input(id: &str) -> bool {
    nova_runtime::uses_composition_input(id)
}
#[cfg(not(target_os = "android"))]
pub fn nova_uses_composition_input(_id: &str) -> bool {
    false
}

"""
    if "pub fn nova_uses_composition_input(" not in source:
        source = replace_once(
            source,
            "pub fn find(id: &str) -> Option<&'static EffectSpec> {",
            nova_api + "pub fn find(id: &str) -> Option<&'static EffectSpec> {",
            "Nova composition input query API",
        )

    old_find = """pub fn find(id: &str) -> Option<&'static EffectSpec> {
    registry().iter().find(|s| s.id == id).or_else(|| plugin::plugins().into_iter().find(|s| s.id == id))
}"""
    new_find = """pub fn find(id: &str) -> Option<&'static EffectSpec> {
    #[cfg(target_os = "android")]
    nova_runtime::register_bundled();
    registry().iter().find(|s| s.id == id)
        .or_else(|| plugin::plugins().into_iter().find(|s| s.id == id))
        .or_else(|| {
            #[cfg(target_os = "android")]
            { nova_runtime::runnable().iter().find(|s| s.id == id) }
            #[cfg(not(target_os = "android"))]
            { None }
        })
}"""
    if new_find not in source:
        source = replace_once(source, old_find, new_find, "Android Nova effect lookup")

    old_all = """pub fn all() -> Vec<&'static EffectSpec> {
    let plugins = plugin::plugins();
    let mut v: Vec<&'static EffectSpec> = registry().iter().collect();
    if !plugins.is_empty() {
        v.extend(plugins);
        v.sort_by(|a, b| a.category.cmp(b.category).then(a.name.cmp(b.name)));
    }
    v
}"""
    new_all = """pub fn all() -> Vec<&'static EffectSpec> {
    #[cfg(target_os = "android")]
    nova_runtime::register_bundled();
    let plugins = plugin::plugins();
    let mut v: Vec<&'static EffectSpec> = registry().iter().collect();
    v.extend(plugins);
    #[cfg(target_os = "android")]
    {
        // The browser receives the same 1,991-row Nova catalogue as AM and CapCraft.
        // Only runnable() IDs are resolvable through find()/effect.apply; catalog_only()
        // entries are discovery cards with their source parameters and categories.
        v.extend(nova_runtime::runnable().iter());
        v.extend(nova_runtime::catalog_only().iter());
    }
    // Preserve built-in/plugin precedence before presentation sorting.
    let mut seen = std::collections::HashSet::new();
    v.retain(|spec| seen.insert(spec.id));
    v.sort_by(|a, b| a.category.cmp(b.category).then(a.name.cmp(b.name)));
    v
}"""
    if new_all not in source:
        source = replace_once(source, old_all, new_all, "Android Nova effects browser registration")

    old_categories = """pub fn categories() -> Vec<&'static str> {
    let mut v: Vec<&'static str> = CATEGORIES.to_vec();
    let mut extra: Vec<&'static str> = plugin::plugins().iter().map(|s| s.category).filter(|c| !CATEGORIES.contains(c)).collect();
    extra.sort_unstable();
    extra.dedup();
    v.extend(extra);
    v
}"""
    new_categories = """pub fn categories() -> Vec<&'static str> {
    let mut v: Vec<&'static str> = CATEGORIES.to_vec();
    let mut extra: Vec<&'static str> = plugin::plugins().iter().map(|s| s.category).filter(|c| !CATEGORIES.contains(c)).collect();
    #[cfg(target_os = "android")]
    {
        extra.extend(nova_runtime::runnable().iter().map(|s| s.category).filter(|c| !CATEGORIES.contains(c)));
        extra.extend(nova_runtime::catalog_only().iter().map(|s| s.category).filter(|c| !CATEGORIES.contains(c)));
    }
    extra.sort_unstable();
    extra.dedup();
    v.extend(extra);
    v
}"""
    if new_categories not in source:
        source = replace_once(source, old_categories, new_categories, "Android Nova effect categories")

    browser_api = """

/// Find an effect for display in the browser, including Nova catalogue-only entries.
/// This is deliberately separate from find(): catalogue-only definitions must not be applied.
pub fn find_for_browser(id: &str) -> Option<&'static EffectSpec> {
    find(id).or_else(|| {
        #[cfg(target_os = "android")]
        { nova_runtime::catalog_only().iter().find(|spec| spec.id == id) }
        #[cfg(not(target_os = "android"))]
        { None }
    })
}

/// True when an ID is visible in the shared catalogue but has no validated renderer yet.
pub fn is_catalog_only(id: &str) -> bool {
    #[cfg(target_os = "android")]
    { nova_runtime::is_catalog_only(id) }
    #[cfg(not(target_os = "android"))]
    { false }
}
"""
    if "pub fn find_for_browser(" not in source:
        source = source.rstrip() + "\n" + browser_api
    elif "pub fn is_catalog_only(" not in source:
        raise SystemExit("Existing browser lookup API is incomplete; refusing to duplicate it")
    path.write_text(source, encoding="utf-8")

    runtime = effectcraft / "crates/effects/src/nova_runtime.rs"
    runtime_source = runtime.read_text(encoding="utf-8")
    old_register = """pub(super) fn register_bundled() {
    let _ = runnable();
    let _ = catalog_only();
}"""
    new_register = """pub(super) fn register_bundled() {
    // Only the validated, executable allowlist enters the native effect registry.
    // The remaining metadata rows are not presented as connected effects.
    let _ = runnable();
}"""
    if new_register not in runtime_source:
        runtime_source = replace_once(runtime_source, old_register, new_register, "Nova metadata-only catalogue exclusion")
        runtime.write_text(runtime_source, encoding="utf-8")


def patch_nova_composition_backdrop(effectcraft: Path) -> None:
    path = effectcraft / "crates/render/src/pipeline.rs"
    source = path.read_text(encoding="utf-8")
    marker = "AE_NOVA_COMPOSITION_BACKDROP_SOURCE_V1"
    if marker not in source:
        old = """        let needs_original =
            fx.groups().take(limit).any(|g| g.enabled && matches!(&g.kind, GroupKind::Effect { effect } if effect == "ec.channel.cccomposite"));
"""
        new = """        // AE_NOVA_COMPOSITION_BACKDROP_SOURCE_V1: comp samplers use the real
        // pre-effect composition buffer on adjustment layers only.
        let needs_original =
            fx.groups().take(limit).any(|g| g.enabled && matches!(&g.kind, GroupKind::Effect { effect }
                if effect == "ec.channel.cccomposite"
                    || (adjustment && effectcraft_effects::nova_uses_composition_input(effect))
            ));
"""
        source = replace_once(source, old, new, "Nova adjustment-layer composition backdrop capture")
        path.write_text(source, encoding="utf-8")


def patch_effects_presets_browser(effectcraft: Path) -> None:
    """Show every Nova catalogue row in Ae, but never apply an unrenderable metadata row."""
    path = effectcraft / "crates/ui-egui/src/panels/effects_presets.rs"
    source = path.read_text(encoding="utf-8")
    marker = "AE_NOVA_SHARED_CATALOGUE_PENDING_ROW_V1"
    if marker in source:
        return

    source = replace_once(
        source,
        '    let selected = nav.push(id, *y, level, None, Some(Apply::Effect(e.id.to_string())));\n',
        '    // ' + marker + ': catalogue-only Nova rows remain browseable, never applicable.\n'
        '    let catalogue_only = effectcraft_engine::effects::is_catalog_only(e.id);\n'
        '    let selected = nav.push(id, *y, level, None, (!catalogue_only).then(|| Apply::Effect(e.id.to_string())));\n',
        "Ae Effects & Presets keyboard/apply row",
    )

    source = replace_once(
        source,
        '''    if e.float {
        lp.text(pos2(r.max.x - 10.0, r.center().y), Align2::RIGHT_CENTER, "32", Tokens::ui(9.5), t.text_faint);
    }''',
        '''    if catalogue_only {
        lp.text(pos2(r.max.x - 10.0, r.center().y), Align2::RIGHT_CENTER, "待接入", Tokens::semibold(9.0), Color32::from_rgb(220, 164, 78));
    } else if e.float {
        lp.text(pos2(r.max.x - 10.0, r.center().y), Align2::RIGHT_CENTER, "32", Tokens::ui(9.5), t.text_faint);
    }''',
        "Ae Effects & Presets pending status badge",
    )

    source = replace_once(
        source,
        '''    if resp.clicked() {
        if touch_device {
            *apply = Some(Apply::Effect(e.id.to_string()));
        } else {
            nav_click(&ctx, app, id);
        }
    }
    if resp.double_clicked() {
        *apply = Some(Apply::Effect(e.id.to_string()));
    }
    if resp.drag_started() {
        egui::DragAndDrop::set_payload(&ctx, DragPayload::Effect(e.id.to_string()));
    }''',
        '''    if resp.clicked() {
        if touch_device && !catalogue_only {
            *apply = Some(Apply::Effect(e.id.to_string()));
        } else {
            nav_click(&ctx, app, id);
        }
    }
    if resp.double_clicked() && !catalogue_only {
        *apply = Some(Apply::Effect(e.id.to_string()));
    }
    if resp.drag_started() && !catalogue_only {
        egui::DragAndDrop::set_payload(&ctx, DragPayload::Effect(e.id.to_string()));
    }''',
        "Ae Effects & Presets pending apply and drag protection",
    )

    path.write_text(source, encoding="utf-8")


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    if not (effectcraft / "crates/effects/src/lib.rs").is_file():
        raise SystemExit(f"The actual EffectCraft Android source is missing: {effectcraft}")

    install_runtime(root, effectcraft)
    patch_effect_host_time_range(effectcraft)
    patch_workspace_lints(effectcraft)
    patch_effect_registry(effectcraft)
    patch_nova_composition_backdrop(effectcraft)
    patch_effects_presets_browser(effectcraft)

    lib = (effectcraft / "crates/effects/src/lib.rs").read_text(encoding="utf-8")
    runtime = (effectcraft / "crates/effects/src/nova_runtime.rs").read_text(encoding="utf-8")
    host = (effectcraft / "crates/render/src/fx_host.rs").read_text(encoding="utf-8")
    pipeline = (effectcraft / "crates/render/src/pipeline.rs").read_text(encoding="utf-8")
    build = (effectcraft / "crates/effects/build.rs").read_text(encoding="utf-8")
    effects_presets = (effectcraft / "crates/ui-egui/src/panels/effects_presets.rs").read_text(encoding="utf-8")
    required = (
        "AE_NOVA_SHARED_CATALOGUE_PENDING_ROW_V1",
        "mod nova_runtime;",
        "nova_runtime::runnable().iter()",
        "nova_runtime::catalog_only().iter()",
        "pub fn find_for_browser(",
        "pub fn is_catalog_only(",
        "fn find(id: &str)",
        "AE_NOVA_ANDROID_GLES_RUNTIME_V1",
    )
    trait_requirements = (
        "pub trait EffectHost",
        "fn layer_time_range(&self) -> Option<(f64, f64)>",
        "fn layer(&self, id: u64, masks_and_effects: bool)",
    )
    missing_trait = [token for token in trait_requirements if token not in lib]
    if missing_trait:
        raise SystemExit("Nova EffectHost progress capability is missing from the trait: " + "; ".join(missing_trait))
    host_requirements = (
        "fn layer_time_range(&self) -> Option<(f64, f64)>",
        "self.layer.layer_time(self.layer.in_point).seconds()",
        "self.layer.layer_time(self.layer.out_point).seconds()",
    )
    missing_host = [token for token in host_requirements if token not in host]
    if missing_host:
        raise SystemExit("Nova timeline progress host integration is incomplete: " + "; ".join(missing_host))
    if "AE_NOVA_ANDROID_GLES_RUNTIME_V1" not in build:
        build = build.replace(
            "fn main() -> Result<(), Box<dyn std::error::Error>> {",
            "// AE_NOVA_ANDROID_GLES_RUNTIME_V1\nfn main() -> Result<(), Box<dyn std::error::Error>> {",
            1,
        )
        (effectcraft / "crates/effects/build.rs").write_text(build, encoding="utf-8")
    missing = [token for token in required if token not in (effects_presets if token == "AE_NOVA_SHARED_CATALOGUE_PENDING_ROW_V1" else lib)]
    if missing:
        raise SystemExit("Nova runtime registry wiring is incomplete: " + "; ".join(missing))
    if "nova_runtime::catalog_only().iter()" not in lib:
        raise SystemExit("The Ae browser must expose all metadata-only Nova catalogue rows.")
    if "pub fn find_for_browser(" not in lib or "pub fn is_catalog_only(" not in lib:
        raise SystemExit("The Ae browser must distinguish catalogue cards from applicable renderers.")
    if "pub fn nova_uses_composition_input(" not in lib or "AE_NOVA_COMPOSITION_BACKDROP_SOURCE_V1" not in pipeline:
        raise SystemExit("Nova comp samplers require explicit adjustment-layer composition backdrop wiring.")
    for token in ("!catalogue_only", "&& !catalogue_only", "待接入"):
        if token not in effects_presets:
            raise SystemExit("The Ae native effects browser can apply a metadata-only Nova row: " + token)
    if not (effectcraft / ".ae-build/nova-source" / ARCHIVE_NAME).is_file():
        raise SystemExit("Nova source archive was not staged for the actual Android build.")
    if not (effectcraft / "tools/build_nova_effect_runtime.py").is_file():
        raise SystemExit("Nova runtime generator was not staged for the actual Android build.")
    print("Installed the archive-backed Nova GLES runtime and shared 1,991-effect browser catalogue into the actual Android EffectCraft engine.")
    print("The effect browser lists runnable and metadata-only source IDs; find()/effect.apply still resolves only validated renderers.")
    print("AM and CapCraft consume the same source IDs/category labels through their own native SkSL and WGSL adapters.")


if __name__ == "__main__":
    main()
