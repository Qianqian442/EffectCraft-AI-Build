#!/usr/bin/env python3
"""Patch the pinned modular ArtCraft launcher to restore Android WASM plug-in autoload."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V2"

def require_text(path: Path, snippets: tuple[str, ...], label: str) -> str:
    if not path.is_file():
        raise SystemExit(f"Missing {label}: {path}")
    content = path.read_text(encoding="utf-8")
    missing = [snippet for snippet in snippets if snippet not in content]
    if missing:
        raise SystemExit(
            f"{label} does not contain the expected pinned integration: "
            + "; ".join(repr(item) for item in missing)
        )
    return content

def main() -> None:
    effectcraft = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    artcraft = Path(os.environ.get("ARTCRAFT_DIR", "")).resolve()
    if not effectcraft.is_dir() or not artcraft.is_dir():
        raise SystemExit("EFFECTCRAFT_DIR and ARTCRAFT_DIR must point to checked-out build sources")

    require_text(effectcraft / "crates/host/Cargo.toml", (
        'effectcraft-plugin = { workspace = true, features = ["wasm"] }',
        "[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
    ), "EffectCraft host manifest")
    require_text(effectcraft / "crates/host/src/lib.rs", (
        "effectcraft_plugin::wasm_available()", "effectcraft_plugin::loader",
        "pub fn config_dir()",
    ), "EffectCraft host session")
    require_text(effectcraft / "crates/engine/src/cmd/effect.rs", (
        '"effect.plugins.list"', '"effect.plugins.load"', "fn plugins_load(",
    ), "EffectCraft plug-in commands")
    require_text(effectcraft / "crates/ui-egui/src/menus/frontend.rs", (
        '"effect.plugins.load"', 'Ask::Open(&["wasm", "wat"])',
        '"file.installScript" | "file.installScriptUIPanel"', 'Ask::Open(&["jsx", "js"])',
    ), "EffectCraft plug-in and script menus")

    generator_file = artcraft / "lib/launcher_generator.py"
    generator = require_text(generator_file, (
        ' "effectcraft": {"app_type": "EffectcraftApp", "construct": "{app}::new(effectcraft_host::session())"},',
        '"construct_expr": "EffectcraftApp::new(effectcraft_host::session())"',
        '    theme_line = (',
        '{use_block}{platform}{saf_block}{shell}',
        '{persist_env_call}    system_fonts::install_font_env(&android_app);',
    ), "pinned ArtCraft launcher generator")
    if MARKER in generator:
        print("Android WASM plug-in autoload is already patched.")
        return

    assets = effectcraft / "assets"
    required_assets = (
        "sapphire-compat/ec_sapphire_glow.wasm",
        "sapphire-compat/ec_sapphire_aura.wasm",
        "sapphire-compat/ec_sapphire_lensflare.wasm",
        "sapphire-compat/ec_sapphire_blur.wasm",
        "sapphire-compat/ec_sapphire_distort.wasm",
        "sapphire-compat/ec_sapphire_stylize.wasm",
        "sapphire-compat/ec_sapphire_glint.wasm",
        "sapphire-compat/ec_sapphire_rays.wasm",
        "sapphire-compat/ec_sapphire_halftone.wasm",
        "sapphire-compat/ec_sapphire_pixelsort.wasm",
        "rsmb-compat/ec_rsmb_motion_blur.wasm",
        "looks-compat/ec_looks_studio.wasm",
        "sapphire-compat/ec_sapphire_textureflux.wasm",
        "frei0r/ec_frei0r_brightness.wasm",
        "frei0r/ec_frei0r_invert0r.wasm",
        "frei0r/ec_frei0r_posterize.wasm",
        "frei0r/ec_frei0r_threshold0r.wasm",
        "frei0r/ec_frei0r_saturat0r.wasm",
        "frei0r/ec_frei0r_contrast0r.wasm",
        "free-materials/light_leak.png",
        "free-materials/film_burn.png",
        "free-materials/anamorphic_flare.png",
        "free-materials/halftone.png",
        "free-materials/gradient_wipe.png",
        "free-materials/bokeh.png",
        "free-materials/dust_scratches.png",
        "free-materials/film_grain.png",
        "free-materials/manifest.json",
        "free-materials/LICENSE.txt",
    )
    missing = [name for name in required_assets if not (assets / name).is_file()]
    if missing:
        raise SystemExit("Required bundled plug-in/material assets are missing: " + ", ".join(missing))

    # The pinned builder moved launcher generation from build-common.sh into this Python
    # generator. Patch the EffectCraft-specific constructor and generated Android entry point.
    generator = generator.replace(
        '"effectcraft": {"app_type": "EffectcraftApp", "construct": "{app}::new(effectcraft_host::session())"},',
        '"effectcraft": {"app_type": "EffectcraftApp", "construct": "{app}::new(effectcraft_android_session())"},',
        1,
    )
    generator = generator.replace(
        '"construct_expr": "EffectcraftApp::new(effectcraft_host::session())"',
        '"construct_expr": "EffectcraftApp::new(effectcraft_android_session())"',
        1,
    )

    helper = r'''
    # EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V2
    effectcraft_plugin_bootstrap = r"""
fn effectcraft_android_session() -> effectcraft_engine::Session {
    let mut session = effectcraft_host::session();
    let Some(config_dir) = effectcraft_host::config_dir() else {
        log::warn!("EffectCraft Android: no writable configuration directory; plug-in autoload skipped");
        return session;
    };
    let plugins_dir = config_dir.join("Plug-ins");
    if let Err(error) = std::fs::create_dir_all(&plugins_dir) {
        log::warn!("EffectCraft Android: cannot create plug-in directory {}: {error}", plugins_dir.display());
        return session;
    }
    session.config = Some(std::sync::Arc::new(
        effectcraft_engine::config::DirConfig::new(config_dir.clone())
    ));
    session.load_settings();

    const BUILTIN_EFFECTS_VERSION: &str = "5.2.0";
    let bundled_modules: [(&str, &[u8]); 19] = [
        ("ec_sapphire_glow.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_glow.wasm")),
        ("ec_sapphire_aura.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_aura.wasm")),
        ("ec_sapphire_lensflare.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_lensflare.wasm")),
        ("ec_sapphire_blur.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_blur.wasm")),
        ("ec_sapphire_distort.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_distort.wasm")),
        ("ec_sapphire_stylize.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_stylize.wasm")),
        ("ec_sapphire_glint.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_glint.wasm")),
        ("ec_sapphire_rays.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_rays.wasm")),
        ("ec_sapphire_halftone.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_halftone.wasm")),
        ("ec_sapphire_pixelsort.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_pixelsort.wasm")),
        ("ec_rsmb_motion_blur.wasm", include_bytes!("../../../assets/rsmb-compat/ec_rsmb_motion_blur.wasm")),
        ("ec_looks_studio.wasm", include_bytes!("../../../assets/looks-compat/ec_looks_studio.wasm")),
        ("ec_sapphire_textureflux.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_textureflux.wasm")),
        ("ec_frei0r_brightness.wasm", include_bytes!("../../../assets/frei0r/ec_frei0r_brightness.wasm")),
        ("ec_frei0r_invert0r.wasm", include_bytes!("../../../assets/frei0r/ec_frei0r_invert0r.wasm")),
        ("ec_frei0r_posterize.wasm", include_bytes!("../../../assets/frei0r/ec_frei0r_posterize.wasm")),
        ("ec_frei0r_threshold0r.wasm", include_bytes!("../../../assets/frei0r/ec_frei0r_threshold0r.wasm")),
        ("ec_frei0r_saturat0r.wasm", include_bytes!("../../../assets/frei0r/ec_frei0r_saturat0r.wasm")),
        ("ec_frei0r_contrast0r.wasm", include_bytes!("../../../assets/frei0r/ec_frei0r_contrast0r.wasm")),
    ];
    let legacy = plugins_dir.join("ec_sapphire_motion.wasm");
    if legacy.exists() {
        if let Err(error) = std::fs::remove_file(&legacy) {
            log::warn!("Could not remove legacy RSMB module {}: {error}", legacy.display());
        }
    }
    let marker = plugins_dir.join(".effectcraft-builtin-effects-version");
    let current = std::fs::read_to_string(&marker)
        .map(|value| value.trim() == BUILTIN_EFFECTS_VERSION)
        .unwrap_or(false);
    let missing = bundled_modules.iter().any(|(name, _)| !plugins_dir.join(*name).is_file());
    if !current || missing {
        let mut all_written = true;
        for (name, bytes) in bundled_modules {
            if let Err(error) = std::fs::write(plugins_dir.join(name), bytes) {
                all_written = false;
                log::warn!("Could not install built-in effect module {name}: {error}");
            }
        }
        if all_written {
            if let Err(error) = std::fs::write(&marker, BUILTIN_EFFECTS_VERSION) {
                log::warn!("Could not write built-in effect version marker: {error}");
            }
        }
    }

    const FREE_MATERIALS_VERSION: &str = "1.0.0";
    let free_materials: [(&str, &[u8]); 10] = [
        ("light_leak.png", include_bytes!("../../../assets/free-materials/light_leak.png")),
        ("film_burn.png", include_bytes!("../../../assets/free-materials/film_burn.png")),
        ("anamorphic_flare.png", include_bytes!("../../../assets/free-materials/anamorphic_flare.png")),
        ("halftone.png", include_bytes!("../../../assets/free-materials/halftone.png")),
        ("gradient_wipe.png", include_bytes!("../../../assets/free-materials/gradient_wipe.png")),
        ("bokeh.png", include_bytes!("../../../assets/free-materials/bokeh.png")),
        ("dust_scratches.png", include_bytes!("../../../assets/free-materials/dust_scratches.png")),
        ("film_grain.png", include_bytes!("../../../assets/free-materials/film_grain.png")),
        ("manifest.json", include_bytes!("../../../assets/free-materials/manifest.json")),
        ("LICENSE.txt", include_bytes!("../../../assets/free-materials/LICENSE.txt")),
    ];
    let public_roots = [
        std::path::PathBuf::from("/storage/emulated/0/Pictures/Ae免费素材包"),
        std::path::PathBuf::from("/storage/emulated/0/Download/Ae免费素材包"),
    ];
    let mut installed_public = false;
    for dir in public_roots {
        if std::fs::create_dir_all(&dir).is_err() { continue; }
        let stamp = dir.join(".ae-free-materials-version");
        let current = std::fs::read_to_string(&stamp)
            .map(|value| value.trim() == FREE_MATERIALS_VERSION)
            .unwrap_or(false);
        let missing = free_materials.iter().any(|(name, _)| !dir.join(*name).is_file());
        let mut ok = true;
        if !current || missing {
            for (name, bytes) in free_materials {
                if let Err(error) = std::fs::write(dir.join(name), bytes) {
                    ok = false;
                    log::warn!("Could not install free Ae material {name}: {error}");
                }
            }
        }
        if ok && std::fs::write(&stamp, FREE_MATERIALS_VERSION).is_ok() {
            installed_public = true;
            break;
        }
    }
    if !installed_public {
        let dir = config_dir.join("素材库").join("Ae免费素材包");
        if let Err(error) = std::fs::create_dir_all(&dir) {
            log::warn!("Could not create private Ae material folder {}: {error}", dir.display());
        } else {
            for (name, bytes) in free_materials {
                if let Err(error) = std::fs::write(dir.join(name), bytes) {
                    log::warn!("Could not install private Ae material {name}: {error}");
                }
            }
            let _ = std::fs::write(dir.join(".ae-free-materials-version"), FREE_MATERIALS_VERSION);
        }
    }

    log::info!("EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V2: scanning {}", plugins_dir.display());
    match session.execute(
        "effect.plugins.load",
        serde_json::json!({"folder": plugins_dir.to_string_lossy()}),
    ) {
        Ok(report) => {
            let loaded = report.get("loaded").and_then(|v| v.as_array()).map_or(0, |v| v.len());
            log::info!("EffectCraft Android: loaded {loaded} WASM effect plug-in(s)");
            if let Some(errors) = report.get("errors").and_then(|v| v.as_array()) {
                for error in errors {
                    log::warn!("EffectCraft WASM plug-in was not loaded: {error}");
                }
            }
        }
        Err(error) => log::warn!("EffectCraft WASM plug-in scan failed: {error}"),
    }
    session
}
"""
    effectcraft_config_env = r"""
    if let Some(path) = android_app.internal_data_path().or_else(|| android_app.external_data_path()) {
        let config_dir = path.join("effectcraft");
        if let Err(error) = std::fs::create_dir_all(&config_dir) {
            log::warn!("Could not create EffectCraft Android config directory {}: {error}", config_dir.display());
        } else {
            unsafe { std::env::set_var("EFFECTCRAFT_CONFIG_DIR", &config_dir); }
        }
    }
"""
'''
    anchor = "    theme_line = (\n"
    if generator.count(anchor) != 1:
        raise SystemExit("Pinned launcher generator theme hook changed; refusing a broad text patch.")
    generator = generator.replace(anchor, helper + "\n" + anchor, 1)
    generator = generator.replace(
        "{use_block}{platform}{saf_block}{shell}",
        "{use_block}{effectcraft_plugin_bootstrap}{platform}{saf_block}{shell}",
    )
    generator = generator.replace(
        "{persist_env_call}    system_fonts::install_font_env(&android_app);",
        "{persist_env_call}{effectcraft_config_env}    system_fonts::install_font_env(&android_app);",
    )
    if generator.count("{effectcraft_plugin_bootstrap}") != 2 or generator.count("{effectcraft_config_env}") != 2:
        raise SystemExit("Could not wire EffectCraft bootstrap into both pinned launcher templates.")
    if "EffectcraftApp::new(effectcraft_android_session())" not in generator:
        raise SystemExit("EffectCraft constructor was not redirected to the Android session bootstrap.")

    generator_file.write_text(generator, encoding="utf-8")
    print("Validated the pinned modular launcher generator and original Wasmi runtime.")
    print("Patched EffectCraft's generated Android session to load settings and scan Plug-ins at startup.")
    print("Preserved bundled compatibility effects, CC0 materials, and the original Wasmi sandbox.")

if __name__ == "__main__":
    main()
