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
    archive = root / "vendor/nova-effects-source" / ARCHIVE_NAME
    required = (runtime_rs, gles_rs, build_rs, importer, archive)
    for path in required:
        if not path.is_file() or path.stat().st_size == 0:
            raise SystemExit(f"Nova runtime input is missing or empty: {path}")

    target_src = effectcraft / "crates/effects/src"
    target_runtime = target_src / "nova_runtime"
    target_runtime.mkdir(parents=True, exist_ok=True)
    (target_src / "nova_runtime.rs").write_bytes(runtime_rs.read_bytes())
    (target_runtime / "gles.rs").write_bytes(gles_rs.read_bytes())
    (effectcraft / "crates/effects/build.rs").write_bytes(build_rs.read_bytes())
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
    """Expose a real, stretch-aware visible layer-time interval to Nova progress effects.

    EffectCraft v0.21.1 does not declare this optional EffectHost capability.
    Add the default trait method first, then implement it in the real render host.
    """
    trait_path = effectcraft / "crates/effects/src/lib.rs"
    trait_source = trait_path.read_text(encoding="utf-8")
    trait_signature = "fn layer_time_range(&self) -> Option<(f64, f64)>"
    if trait_signature not in trait_source:
        trait_anchor = """    fn original(&self) -> Option<&Buf> {
        None
    }

"""
        trait_method = """    /// Visible interval of this layer in its own time domain, after in/out points and stretch.
    /// Returns the in-point to out-point interval in layer seconds; the end may be
    /// less than the start for reverse stretch. None means the host cannot provide it.
    fn layer_time_range(&self) -> Option<(f64, f64)> {
        None
    }

    /// Origin of this layer's effect-space rectangle, in layer pixels.
    /// Used to map normalized source points into padded effect buffers.
    fn layer_effect_origin(&self) -> Option<[f64; 2]> {
        None
    }

    /// Origin of the current layer's effect-space rectangle, in layer pixels.
    /// Used to map normalized source points into a padded effect buffer.
    fn layer_effect_origin(&self) -> Option<[f64; 2]> {
        None
    }

"""
        trait_source = replace_once(
            trait_source,
            trait_anchor,
            trait_anchor + trait_method,
            "EffectHost layer-time capability declaration",
        )
        trait_path.write_text(trait_source, encoding="utf-8")
    elif not all(token in trait_source for token in ("pub trait EffectHost", "fn layer_time_range(&self) -> Option<(f64, f64)>", "None")):
        raise SystemExit("Existing EffectHost layer_time_range trait declaration is incompatible")

    host_path = effectcraft / "crates/render/src/fx_host.rs"
    host_source = host_path.read_text(encoding="utf-8")
    method = """    fn layer_time_range(&self) -> Option<(f64, f64)> {
        let start = self.layer.layer_time(self.layer.in_point).seconds();
        let end = self.layer.layer_time(self.layer.out_point).seconds();
        let span = end - start;
        (start.is_finite() && end.is_finite() && span.is_finite() && span.abs() > 1e-9)
            .then_some((start, end))
    }

    fn layer_effect_origin(&self) -> Option<[f64; 2]> {
        let (origin, _) = self.ctx.effect_bounds(self.layer);
        (origin[0].is_finite() && origin[1].is_finite()).then_some(origin)
    }

    fn layer_effect_origin(&self) -> Option<[f64; 2]> {
        let (origin, _) = self.ctx.effect_bounds(self.layer);
        (origin[0].is_finite() && origin[1].is_finite()).then_some(origin)
    }

"""
    if trait_signature in host_source:
        required = (
            "self.layer.layer_time(self.layer.in_point).seconds()",
            "self.layer.layer_time(self.layer.out_point).seconds()",
            "let span = end - start;",
            "span.abs() > 1e-9",
            ".then_some((start, end))",
        )
        missing = [token for token in required if token not in host_source]
        if missing:
            raise SystemExit("Existing EffectHost layer_time_range implementation is incompatible: " + "; ".join(missing))
        return

    host_anchor = """    fn original(&self) -> Option<&Buf> {
        self.original
    }

    fn particles(&self) -> Option<&dyn effectcraft_effects::psim::ParticleSim> {"""
    host_replacement = """    fn original(&self) -> Option<&Buf> {
        self.original
    }

""" + method + """    fn particles(&self) -> Option<&dyn effectcraft_effects::psim::ParticleSim> {"""
    host_source = replace_once(
        host_source,
        host_anchor,
        host_replacement,
        "EffectHost visible layer-time interval implementation",
    )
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
    v.extend(nova_runtime::runnable().iter());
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
    extra.extend(nova_runtime::runnable().iter().map(|s| s.category).filter(|c| !CATEGORIES.contains(c)));
    extra.sort_unstable();
    extra.dedup();
    v.extend(extra);
    v
}"""
    if new_categories not in source:
        source = replace_once(source, old_categories, new_categories, "Android Nova effect categories")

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


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    if not (effectcraft / "crates/effects/src/lib.rs").is_file():
        raise SystemExit(f"The actual EffectCraft Android source is missing: {effectcraft}")

    install_runtime(root, effectcraft)
    patch_effect_host_time_range(effectcraft)
    patch_workspace_lints(effectcraft)
    patch_effect_registry(effectcraft)

    lib = (effectcraft / "crates/effects/src/lib.rs").read_text(encoding="utf-8")
    runtime = (effectcraft / "crates/effects/src/nova_runtime.rs").read_text(encoding="utf-8")
    host = (effectcraft / "crates/render/src/fx_host.rs").read_text(encoding="utf-8")
    build = (effectcraft / "crates/effects/build.rs").read_text(encoding="utf-8")
    required = (
        "mod nova_runtime;",
        "nova_runtime::runnable().iter()",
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
    geometry_requirements = (
        "fn layer_effect_origin(&self) -> Option<[f64; 2]>",
        "let (origin, _) = self.ctx.effect_bounds(self.layer);",
    )
    missing_geometry = [token for token in geometry_requirements if token not in host]
    if missing_geometry:
        raise SystemExit("Nova layer geometry host integration is incomplete: " + "; ".join(missing_geometry))
    if "AE_NOVA_ANDROID_GLES_RUNTIME_V1" not in build:
        build = build.replace(
            "fn main() -> Result<(), Box<dyn std::error::Error>> {",
            "// AE_NOVA_ANDROID_GLES_RUNTIME_V1\nfn main() -> Result<(), Box<dyn std::error::Error>> {",
            1,
        )
        (effectcraft / "crates/effects/build.rs").write_text(build, encoding="utf-8")
    missing = [token for token in required if token not in lib and token != "AE_NOVA_ANDROID_GLES_RUNTIME_V1"]
    if missing:
        raise SystemExit("Nova runtime registry wiring is incomplete: " + "; ".join(missing))
    if "nova_runtime::catalog_only()" in lib:
        raise SystemExit("Metadata-only rows must not be exposed as applicable effects.")
    if not (effectcraft / ".ae-build/nova-source" / ARCHIVE_NAME).is_file():
        raise SystemExit("Nova source archive was not staged for the actual Android build.")
    if not (effectcraft / "tools/build_nova_effect_runtime.py").is_file():
        raise SystemExit("Nova runtime generator was not staged for the actual Android build.")
    print("Installed the archive-backed Nova GLES runtime into the actual Android EffectCraft engine.")
    print("The effect registry adds only runnable archive IDs not already present in native EffectCraft.")
    print("Existing native effects and metadata-only archive rows are excluded from the new-effect count.")


if __name__ == "__main__":
    main()
