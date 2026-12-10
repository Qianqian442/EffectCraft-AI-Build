#!/usr/bin/env python3
"""Wire CapCraft Forge ReelFX into the pinned EffectCraft source tree."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

PLUGIN_MARKER = "EFFECTCRAFT_CAPCRAFT_REELFX_PLUGIN_API_V1"
SESSION_MARKER = "EFFECTCRAFT_REGISTER_CAPCRAFT_REELFX_V1"
BROWSER_MARKER = "EFFECTCRAFT_LAYOUT_SCOPED_EFFECT_BROWSER_V1"
MODULE_MARKER = "EFFECTCRAFT_CAPCRAFT_FORGE_REELFX_V1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one insertion point, found {count}")
    return source.replace(old, new, 1)


def expand_plugin_capacity(source: str, capacity: int = 1024) -> str:
    """Keep 51 built-in adapters from consuming the old 64 third-party plug-in slots."""
    source = source.replace("pub const MAX_PLUGINS: usize = 64;", f"pub const MAX_PLUGINS: usize = {capacity};")
    start = source.find("const TRAMPOLINES: [RenderFn; MAX_PLUGINS] = trampolines!(")
    end_marker = ");\n\n/// Flatten an instance's evaluated parameters"
    end = source.find(end_marker, start)
    if start < 0 or end < 0:
        raise SystemExit("Cannot locate the fixed plug-in trampoline table.")
    nums = " ".join(str(i) for i in range(capacity))
    replacement = (
        "const TRAMPOLINES: [RenderFn; MAX_PLUGINS] = trampolines!(\n"
        + nums + "\n);"
    )
    return source[:start] + replacement + source[end + 2:]


def patch_wasm_text_guard(root: Path) -> None:
    path = root / "crates/plugin/src/wasm.rs"
    source = path.read_text(encoding="utf-8")
    marker = "EFFECTCRAFT_WASM_TEXT_PARAM_GUARD_V1"
    if marker in source:
        return
    source = replace_once(
        source,
        "use crate::{EffectPlugin, PLUGIN_API_VERSION, PluginFrame, PluginManifest, PluginParams};",
        "use crate::{EffectPlugin, PLUGIN_API_VERSION, PluginFrame, PluginManifest, PluginParamKind, PluginParams};",
        "WASM native-text guard import",
    )
    source = replace_once(
        source,
        "        manifest.validate()?;\n",
        "        manifest.validate()?;\n"
        "        // EFFECTCRAFT_WASM_TEXT_PARAM_GUARD_V1\n"
        "        if let Some(param) = manifest.params.iter().find(|p| matches!(p.kind, PluginParamKind::Text { .. })) {\n"
        "            return Err(format!(\"WebAssembly plug-ins cannot declare native text parameter {}\", param.id));\n"
        "        }\n",
        "WASM numeric-only ABI text guard",
    )
    path.write_text(source, encoding="utf-8")


def patch_capcraft_settings_probe(forge: Path) -> None:
    path = forge / "src/crates/capcraft-reelfx/src/lib.rs"
    source = path.read_text(encoding="utf-8")
    marker = "EFFECTCRAFT_CAPCRAFT_SETTINGS_PROBE_V1"
    if marker in source:
        return
    source = replace_once(
        source,
        "    let (w, h) = (72, 128);",
        "    // EFFECTCRAFT_CAPCRAFT_SETTINGS_PROBE_V1: some layouts need a minimum 270 px canvas.\n"
        "    let (w, h) = (270, 480);",
        "CapCraft settings discovery preview dimensions",
    )
    path.write_text(source, encoding="utf-8")


def patch_plugin_api(root: Path) -> None:
    path = root / "crates/effects/src/plugin.rs"
    source = path.read_text(encoding="utf-8")
    already_patched = PLUGIN_MARKER in source
    if already_patched:
        source = expand_plugin_capacity(source)
        path.write_text(source, encoding="utf-8")
        return
    source = replace_once(
        source,
        "use std::sync::{Arc, OnceLock, RwLock};\n",
        "use std::collections::HashMap;\nuse std::sync::{Arc, OnceLock, RwLock};\n",
        "plugin API HashMap import",
    )
    source = replace_once(
        source,
        '''    Color {
        #[serde(default = "white")]
        default: [f64; 4],
    },
}''',
        '''    Color {
        #[serde(default = "white")]
        default: [f64; 4],
    },
    /// A native-only, non-keyframed string parameter.
    Text {
        #[serde(default)]
        default: String,
    },
}''',
        "Text parameter kind",
    )
    source = replace_once(
        source,
        '''            PluginParamKind::Point { .. } => 2,
            PluginParamKind::Color { .. } => 4,
            _ => 1,''',
        '''            PluginParamKind::Point { .. } => 2,
            PluginParamKind::Color { .. } => 4,
            PluginParamKind::Text { .. } => 0,
            _ => 1,''',
        "Text parameter width",
    )
    source = replace_once(
        source,
        '''pub struct PluginParams<'a> {
    pub manifest: &'a PluginManifest,
    pub flat: &'a [f64],
}''',
        '''pub struct PluginParams<'a> {
    pub manifest: &'a PluginManifest,
    pub flat: &'a [f64],
    pub texts: &'a HashMap<String, String>,
}''',
        "PluginParams string storage",
    )
    source = replace_once(
        source,
        '''    pub fn color(&self, id: &str) -> [f64; 4] {
        self.slot(id).map(|s| [s[0], s[1], s[2], s[3]]).unwrap_or([1.0; 4])
    }
}''',
        '''    pub fn color(&self, id: &str) -> [f64; 4] {
        self.slot(id).map(|s| [s[0], s[1], s[2], s[3]]).unwrap_or([1.0; 4])
    }
    pub fn text(&self, id: &str) -> &str {
        self.texts.get(id).map(String::as_str).unwrap_or("")
    }
}''',
        "PluginParams text accessor",
    )
    source = replace_once(
        source,
        '''        PluginParamKind::Color { default } => (Value::Color(*default), ParamUi::Color),
    };''',
        '''        PluginParamKind::Color { default } => (Value::Color(*default), ParamUi::Color),
        PluginParamKind::Text { default } => (Value::Str(default.clone()), ParamUi::Text),
    };''',
        "Text UI parameter mapping",
    )
    source = replace_once(
        source,
        '''            PluginParamKind::Color { .. } => {
                let c = v.map(Value::as_color).unwrap_or([1.0; 4]);
                out.extend(c.iter().map(|x| *x as f64));
            }
            PluginParamKind::Checkbox { .. } => out.push(if v.map(Value::as_bool).unwrap_or(false) { 1.0 } else { 0.0 }),''',
        '''            PluginParamKind::Color { .. } => {
                let c = v.map(Value::as_color).unwrap_or([1.0; 4]);
                out.extend(c.iter().map(|x| *x as f64));
            }
            PluginParamKind::Text { .. } => {}
            PluginParamKind::Checkbox { .. } => out.push(if v.map(Value::as_bool).unwrap_or(false) { 1.0 } else { 0.0 }),''',
        "Text flatten handling",
    )
    source = replace_once(
        source,
        '''    out
}

fn run_slot(slot: usize, ctx: &EffectCtx, mut buf: Buf) -> Buf {''',
        '''    out
}

fn flatten_texts(m: &PluginManifest, ctx: &EffectCtx) -> HashMap<String, String> {
    m.params
        .iter()
        .filter_map(|p| match &p.kind {
            PluginParamKind::Text { .. } => {
                let value = match ctx.params.get(&p.id) {
                    Some(Value::Str(value)) => value.clone(),
                    _ => String::new(),
                };
                Some((p.id.clone(), value))
            }
            _ => None,
        })
        .collect()
}

fn run_slot(slot: usize, ctx: &EffectCtx, mut buf: Buf) -> Buf {''',
        "Text value collection",
    )
    source = replace_once(
        source,
        '''    let flat = flatten(m, ctx, &buf);
    let params = PluginParams { manifest: m, flat: &flat };''',
        '''    let flat = flatten(m, ctx, &buf);
    let texts = flatten_texts(m, ctx);
    let params = PluginParams { manifest: m, flat: &flat, texts: &texts };''',
        "PluginParams construction",
    )
    source = source.replace(
        "use std::collections::HashMap;",
        "use std::collections::HashMap;\n// EFFECTCRAFT_CAPCRAFT_REELFX_PLUGIN_API_V1",
        1,
    )
    source = expand_plugin_capacity(source)
    path.write_text(source, encoding="utf-8")


def patch_effects_crate(root: Path, build_assets: Path, forge: Path) -> None:
    cargo = root / "crates/effects/Cargo.toml"
    source = cargo.read_text(encoding="utf-8")
    forge_dependency = os.path.relpath(
        forge / "src/crates/capcraft-reelfx",
        cargo.parent,
    ).replace(os.sep, "/")
    dep = (
        "\n# Community CapCraft Forge ReelFX adapter (AGPL-3.0-or-later).\n"
        f'capcraft-reelfx = {{ path = "{forge_dependency}" }}\n'
        'tiny-skia = { version = "0.12", default-features = false, features = ["std", "simd"] }\n'
    )
    if "capcraft-reelfx =" not in source:
        cargo.write_text(source + dep, encoding="utf-8")
    cargo_source = cargo.read_text(encoding="utf-8")
    if "effectcraft-time = { workspace = true }" not in cargo_source:
        cargo_source += (
            "\\n[dev-dependencies]\\n"
            "effectcraft-time = { workspace = true }\\n"
        )
        cargo.write_text(cargo_source, encoding="utf-8")
    path = root / "crates/effects/src/lib.rs"
    source = path.read_text(encoding="utf-8")
    marker = "pub mod community_capcraft_reelfx;"
    if marker not in source:
        source = replace_once(source, "pub mod plugin;\n", "pub mod plugin;\n" + marker + "\n", "CapCraft module")
        path.write_text(source, encoding="utf-8")
    template = build_assets / ".github/patches/community_capcraft_reelfx.rs"
    module = root / "crates/effects/src/community_capcraft_reelfx.rs"
    if not template.is_file() or MODULE_MARKER not in template.read_text(encoding="utf-8"):
        raise SystemExit(f"CapCraft ReelFX adapter template is missing or unmarked: {template}")
    if not module.is_file() or MODULE_MARKER not in module.read_text(encoding="utf-8"):
        shutil.copyfile(template, module)

    # Keep every licence needed by the adapter and its embedded font assets with the app.
    licence_dir = root / "assets/licenses"
    licence_dir.mkdir(parents=True, exist_ok=True)
    licence_files = {
        forge / "LICENSE": licence_dir / "capcraft-forge-AGPL-3.0.txt",
        forge / "src/crates/capcraft-reelfx/LICENSE-claude-video-effects.txt": licence_dir / "claude-video-effects-MIT.txt",
        forge / "src/crates/capcraft-reelfx/fonts/OFL-PlayfairDisplay.txt": licence_dir / "capcraft-playfair-display-OFL.txt",
        forge / "src/crates/capcraft-reelfx/fonts/OFL-SpaceMono.txt": licence_dir / "capcraft-space-mono-OFL.txt",
    }
    for source, target in licence_files.items():
        if not source.is_file():
            raise SystemExit(f"Required CapCraft ReelFX licence file is missing: {source}")
        shutil.copyfile(source, target)
    notice = licence_dir / "capcraft-forge-reelfx-NOTICE.txt"
    notice.write_text(
        "CapCraft Forge ReelFX adapter for Ae\n"
        "Source: android-forge/capcraft-forge v0.0.9 (commit 6983266305cbbed8930a15f2e7502315504ad460)\n"
        "CapCraft Forge: AGPL-3.0-or-later. ReelFX source attribution: CapCraft Forge contributors.\n"
        "The original claude-video-effects drawing algorithms are credited to Vibha Ramprakash and licensed MIT.\n"
        "Embedded Playfair Display and Space Mono fonts retain their OFL terms. See the adjacent licence files.\n"
        "Ae integrates the rendering routines through its native effect plug-in API; effect instances are stored in Ae projects.\n",
        encoding="utf-8",
    )


def patch_session_registration(root: Path) -> None:
    path = root / "crates/engine/src/lib.rs"
    source = path.read_text(encoding="utf-8")
    if SESSION_MARKER in source:
        return
    anchor = "    fn default() -> Self {\n"
    insertion = (
        anchor
        + "        // EFFECTCRAFT_REGISTER_CAPCRAFT_REELFX_V1\n"
        + "        if let Err(error) = effectcraft_effects::community_capcraft_reelfx::register() {\n"
        + "            log::error!(\"CapCraft Forge ReelFX registration failed: {error}\");\n"
        + "        }\n"
    )
    source = replace_once(source, anchor, insertion, "session startup plugin registration")
    path.write_text(source, encoding="utf-8")


def patch_effect_browser(root: Path) -> None:
    path = root / "crates/ui-egui/src/panels/effects_presets.rs"
    source = path.read_text(encoding="utf-8")
    if BROWSER_MARKER in source:
        return
    old = (
        "    let keep = |e: &effectcraft_engine::effects::EffectSpec| {\n"
        "        depth_keeps(&view.depth, e)\n"
        "            && (query.is_empty() || effectcraft_engine::effects::name_matches(e, &query) || crate::i18n::effects::matches(e.id, e.name, &query))\n"
        "    };\n"
    )
    new = (
        "    // EFFECTCRAFT_LAYOUT_SCOPED_EFFECT_BROWSER_V1\n"
        "    let capcraft_workspace = app.ui.workspace == \"CapCraft 布局\";\n"
        "    let keep = |e: &effectcraft_engine::effects::EffectSpec| {\n"
        "        let capcraft_effect = e.id.starts_with(\"org.capcraftforge.reelfx.\");\n"
        "        (capcraft_workspace == capcraft_effect)\n"
        "            && depth_keeps(&view.depth, e)\n"
        "            && (query.is_empty() || effectcraft_engine::effects::name_matches(e, &query) || crate::i18n::effects::matches(e.id, e.name, &query))\n"
        "    };\n"
    )
    source = replace_once(source, old, new, "workspace-scoped effect browser")
    path.write_text(source, encoding="utf-8")


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    build_assets = Path(os.environ.get("BUILD_ASSETS_DIR", "")).resolve()
    forge = Path(os.environ.get("CAPCRAFT_FORGE_DIR", "")).resolve()
    if not root.is_dir():
        raise SystemExit("EFFECTCRAFT_DIR must point to EffectCraft source.")
    if not build_assets.is_dir():
        raise SystemExit("BUILD_ASSETS_DIR must point to this repository checkout.")
    if not (forge / "src/crates/capcraft-reelfx/Cargo.toml").is_file():
        raise SystemExit("CAPCRAFT_FORGE_DIR must point to the pinned CapCraft Forge checkout.")
    patch_capcraft_settings_probe(forge)
    patch_plugin_api(root)
    patch_wasm_text_guard(root)
    patch_effects_crate(root, build_assets, forge)
    patch_session_registration(root)
    patch_effect_browser(root)
    print("Registered CapCraft Forge ReelFX as native Ae effects with typed, keyframeable parameters.")
    print("The 51 CapCraft effects appear in CapCraft 布局 only; all other workspaces keep their own browser catalogue.")


if __name__ == "__main__":
    main()
