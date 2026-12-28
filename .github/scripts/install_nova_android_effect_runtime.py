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
    host_rs = root / "vendor/effectcraft/crates/render/src/fx_host.rs"
    importer = root / ".github/scripts/build_nova_effect_runtime.py"
    archive = root / "vendor/nova-effects-source" / ARCHIVE_NAME
    required = (runtime_rs, gles_rs, build_rs, host_rs, importer, archive)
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
    """Expose the real visible layer-time interval to Nova progress effects."""
    trait_path = effectcraft / "crates/effects/src/lib.rs"
    trait_source = trait_path.read_text(encoding="utf-8")
    signature = "fn layer_time_range(&self) -> Option<(f64, f64)>"
    if signature not in trait_source:
        # The pinned v0.21.1 trait carries documentation between default methods.
        # Locate the end of original() rather than assuming a blank-line-only anchor.
        import re
        match = re.search(r"(?m)^    fn original\(&self\) -> Option<&Buf>\s*\{", trait_source)
        if match is None:
            raise SystemExit("Cannot locate EffectHost::original method in pinned EffectCraft source")
        depth = 0
        end = None
        for index in range(match.end() - 1, len(trait_source)):
            if trait_source[index] == "{":
                depth += 1
            elif trait_source[index] == "}":
                depth -= 1
                if depth == 0:
                    end = index + 1
                    break
        if end is None:
            raise SystemExit("EffectHost::original method has an unterminated body")
        method = """    /// Returns the in-point to out-point interval in layer seconds, preserving stretch direction.
    fn layer_time_range(&self) -> Option<(f64, f64)> {
        None
    }"""
        trait_source = trait_source[:end] + "\n\n" + method + trait_source[end:]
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
    # Do not depend on the next method being particles(): upstream versions may
    # insert documentation or other default methods after original().
    import re
    match = re.search(r"(?m)^    fn original\(&self\) -> Option<&Buf>\s*\{", host_source)
    if match is None:
        raise SystemExit("Cannot locate FxHost::original implementation for layer-time interval")
    depth = 0
    end = None
    for index in range(match.end() - 1, len(host_source)):
        if host_source[index] == "{":
            depth += 1
        elif host_source[index] == "}":
            depth -= 1
            if depth == 0:
                end = index + 1
                break
    if end is None:
        raise SystemExit("FxHost::original implementation has an unterminated body")
    host_source = host_source[:end] + "\n\n" + method + host_source[end:]
    host_path.write_text(host_source, encoding="utf-8")




def patch_effect_host_geometry_trait(effectcraft: Path) -> None:
    """Expose the real composition/layer geometry needed by Nova screen-space shaders."""
    path = effectcraft / "crates/effects/src/lib.rs"
    source = path.read_text(encoding="utf-8")
    anchor = "    fn audio(&self, id: u64, start: f64, frames: usize, rate: u32) -> Option<Vec<f32>>;\n"
    methods = (
        ("fn audio_at_layer_time(", """    /// Audio for a window expressed in the running effect's layer-time domain.
    fn audio_at_layer_time(&self, _id: u64, _layer_time: f64, _frames: usize, _rate: u32) -> Option<Vec<f32>> {
        None
    }

"""),
        ("fn layer_to_screen(", """    /// Effect-space to composition-pixel transform for screen-space effect uniforms.
    fn layer_to_screen(&self) -> Option<[[f64; 3]; 3]> {
        None
    }

"""),
        ("fn comp_size(", """    /// Composition dimensions in pixels.
    fn comp_size(&self) -> Option<[u32; 2]> {
        None
    }

"""),
        ("fn layer_location(", """    /// Animated layer anchor in composition pixels (Y down).
    fn layer_location(&self) -> Option<[f64; 2]> {
        None
    }

"""),
        ("fn layer_velocity(", """    /// Anchor displacement over one composition frame in composition pixels (Y down).
    fn layer_velocity(&self) -> Option<[f64; 2]> {
        None
    }

"""),
        ("fn text_metrics(", """    /// Animated text glyph bounds [left, top, right, bottom] and maximum active font size.
    fn text_metrics(&self) -> Option<([f64; 4], f64)> {
        None
    }

"""),
    )
    missing = [block for signature, block in methods if signature not in source]
    if not missing:
        return
    if source.count(anchor) != 1:
        raise SystemExit("Cannot uniquely locate EffectHost::audio declaration for screen geometry methods")
    source = source.replace(anchor, anchor + "".join(missing), 1)
    path.write_text(source, encoding="utf-8")


def patch_effect_host_spatial_bridge(effectcraft: Path, source_host_path: Path) -> None:
    """Install live transform, anchor velocity, text bounds and layer-time audio bridges."""
    target = effectcraft / "crates/render/src/fx_host.rs"
    host = target.read_text(encoding="utf-8")
    reference = source_host_path.read_text(encoding="utf-8")

    def extract(start: str, end: str, label: str) -> str:
        a = reference.find(start)
        b = reference.find(end, a + len(start)) if a >= 0 else -1
        if a < 0 or b < 0:
            raise SystemExit(f"Cannot extract {label} from the pinned renderer source")
        return reference[a:b].rstrip() + "\n\n"

    helper_signature = "    fn anchor_location_at("
    if helper_signature not in host:
        anchor_method = extract(
            helper_signature,
            "\n}\n\n/// The comp's camera",
            "animated layer anchor transform helper",
        )
        insertion = "        LayerPixels { buf, size }\n    }\n}\n\n/// The comp's camera"
        replacement = "        LayerPixels { buf, size }\n    }\n\n" + anchor_method + "}\n\n/// The comp's camera"
        if host.count(insertion) != 1:
            raise SystemExit("Cannot uniquely locate FxHost::pixels for animated anchor helper")
        host = host.replace(insertion, replacement, 1)

    method_specs = (
        ("fn layer_to_screen(", "    fn layer_to_screen(", "    fn comp_size(", "composition transform"),
        ("fn comp_size(", "    fn comp_size(", "    fn layer_location(", "composition dimensions"),
        ("fn layer_location(", "    fn layer_location(", "    fn layer_velocity(", "animated layer location"),
        ("fn layer_velocity(", "    fn layer_velocity(", "    fn text_metrics(", "animated layer velocity"),
        ("fn text_metrics(", "    fn text_metrics(", "    fn particles(", "animated text bounds"),
    )
    missing_methods = []
    for signature, start, end, label in method_specs:
        if signature not in host:
            missing_methods.append(extract(start, end, label))
    if missing_methods:
        anchor = "    fn particles(&self) -> Option<&dyn effectcraft_effects::psim::ParticleSim> {"
        if host.count(anchor) != 1:
            raise SystemExit("Cannot uniquely locate FxHost::particles for screen geometry methods")
        host = host.replace(anchor, "".join(missing_methods) + anchor, 1)

    if "fn audio_at_layer_time(" not in host:
        audio_method = extract(
            "    fn audio_at_layer_time(",
            "    fn self_at(",
            "layer-time audio mapping",
        )
        anchor = "    fn self_at("
        if host.count(anchor) != 1:
            raise SystemExit("Cannot uniquely locate FxHost::self_at for layer-time audio method")
        host = host.replace(anchor, audio_method + anchor, 1)

    required = (
        "fn anchor_location_at(",
        "fn layer_time_range(",
        "fn layer_to_screen(",
        "fn comp_size(",
        "fn layer_location(",
        "fn layer_velocity(",
        "fn text_metrics(",
        "fn audio_at_layer_time(",
    )
    missing = [signature for signature in required if signature not in host]
    if missing:
        raise SystemExit("Nova spatial host bridge is incomplete: " + "; ".join(missing))
    target.write_text(host, encoding="utf-8")


def patch_effect_cache_dependencies(root: Path, effectcraft: Path) -> None:
    """Merge Nova's time- and composition-dependent effect IDs into the real cache keys."""
    import re
    source_path = root / "vendor/effectcraft/crates/effects/src/lib.rs"
    target_path = effectcraft / "crates/effects/src/lib.rs"
    reference = source_path.read_text(encoding="utf-8")
    target = target_path.read_text(encoding="utf-8")
    for name in ("READS_COMP_SCENE", "TIME_DEPENDENT"):
        pattern = re.compile(
            rf"(pub const {name}: &\[&str\] = &\[)([\s\S]*?)(\];)"
        )
        source_match = pattern.search(reference)
        target_match = pattern.search(target)
        if source_match is None or target_match is None:
            raise SystemExit(f"Cannot locate {name} cache dependency table")
        source_ids = list(dict.fromkeys(re.findall(r'"([^"]+)"', source_match.group(2))))
        target_ids = set(re.findall(r'"([^"]+)"', target_match.group(2)))
        missing = [effect_id for effect_id in source_ids if effect_id not in target_ids]
        if missing:
            existing_items = target_match.group(2)
            # The pinned renderer may format the final existing ID without a
            # trailing comma. Add one before appending new entries so both
            # single-line and multi-line tables remain valid Rust.
            separator = "" if existing_items.rstrip().endswith(",") else ","
            addition = separator + "".join(f'\n    "{effect_id}",' for effect_id in missing)
            insert_at = target_match.end(2)
            target = target[:insert_at] + addition + target[insert_at:]
    target_path.write_text(target, encoding="utf-8")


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
    patch_effect_host_geometry_trait(effectcraft)
    patch_effect_host_spatial_bridge(effectcraft, root / "vendor/effectcraft/crates/render/src/fx_host.rs")
    patch_effect_cache_dependencies(root, effectcraft)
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
        "fn anchor_location_at(",
        "fn layer_to_screen(&self)",
        "fn comp_size(&self)",
        "fn layer_location(&self)",
        "fn layer_velocity(&self)",
        "fn text_metrics(&self)",
        "fn audio_at_layer_time(&self",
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
    missing = [token for token in required if token not in lib and token != "AE_NOVA_ANDROID_GLES_RUNTIME_V1"]
    if missing:
        raise SystemExit("Nova runtime registry wiring is incomplete: " + "; ".join(missing))
    if "nova_runtime::catalog_only()" in lib:
        raise SystemExit("Metadata-only rows must not be exposed as applicable effects.")
    for token in (
        "struct ScreenGeometry",
        "MAX_PASSES: usize = 16",
        "MAX_GPU_BYTES: u64 = 128 * 1024 * 1024",
        "nova_multipass_allocation_is_safe",
    ):
        if token not in runtime:
            raise SystemExit("Bounded Nova multipass runtime is incomplete: " + token)
    if not (effectcraft / ".ae-build/nova-source" / ARCHIVE_NAME).is_file():
        raise SystemExit("Nova source archive was not staged for the actual Android build.")
    if not (effectcraft / "tools/build_nova_effect_runtime.py").is_file():
        raise SystemExit("Nova runtime generator was not staged for the actual Android build.")
    print("Installed the archive-backed Nova GLES runtime into the actual Android EffectCraft engine.")
    print("The effect registry adds only runnable archive IDs not already present in native EffectCraft.")
    print("Existing native effects and metadata-only archive rows are excluded from the new-effect count.")


if __name__ == "__main__":
    main()
