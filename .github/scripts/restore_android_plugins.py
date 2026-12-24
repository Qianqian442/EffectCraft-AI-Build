#!/usr/bin/env python3
"""Restore the upstream EffectCraft plug-in startup behavior in the Android launcher.

The upstream host already ships the Wasmi runtime, effect.plugins.load/list commands,
the normal Effect menu entry, and script-install commands. The Android builder creates
the same host-backed session and supplies SAF file dialogs. The missing desktop parity
is scanning <settings>/Plug-ins on Android startup.
"""
from __future__ import annotations

import os
from pathlib import Path


MARKER = "EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V1"


def require_text(path: Path, snippets: tuple[str, ...], label: str) -> str:
    if not path.is_file():
        raise SystemExit(f"Missing {label}: {path}")
    content = path.read_text(encoding="utf-8")
    missing = [snippet for snippet in snippets if snippet not in content]
    if missing:
        raise SystemExit(
            f"{label} does not contain the expected upstream integration: "
            + "; ".join(repr(item) for item in missing)
        )
    return content


def main() -> None:
    effectcraft = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    artcraft = Path(os.environ.get("ARTCRAFT_DIR", "")).resolve()
    if not effectcraft.is_dir() or not artcraft.is_dir():
        raise SystemExit("EFFECTCRAFT_DIR and ARTCRAFT_DIR must point to the checked-out build sources")

    # Confirm the Android target will use the original sandboxed Wasmi plug-in runtime.
    require_text(
        effectcraft / "crates/host/Cargo.toml",
        (
            'effectcraft-plugin = { workspace = true, features = ["wasm"] }',
            '[target.\'cfg(not(target_arch = "wasm32"))\'.dependencies]',
        ),
        "EffectCraft host manifest",
    )
    require_text(
        effectcraft / "crates/host/src/lib.rs",
        (
            "effectcraft_plugin::wasm_available()",
            "effectcraft_plugin::loader",
        ),
        "EffectCraft host session",
    )
    require_text(
        effectcraft / "crates/engine/src/cmd/effect.rs",
        ('"effect.plugins.list"', '"effect.plugins.load"', "fn plugins_load("),
        "EffectCraft plug-in commands",
    )
    require_text(
        effectcraft / "crates/ui-egui/src/menus/frontend.rs",
        (
            '"effect.plugins.load"',
            'Ask::Open(&["wasm", "wat"])',
            '"file.installScript" | "file.installScriptUIPanel"',
            'Ask::Open(&["jsx", "js"])',
        ),
        "EffectCraft plug-in and script menus",
    )

    # ArtCraft's current builder moved launcher generation out of build-common.sh
    # into lib/launcher_generator.py. Keep compatibility with both generator layouts.
    launcher_generator = artcraft / "lib/launcher_generator.py"
    if launcher_generator.is_file():
        generator = require_text(
            launcher_generator,
            (
                "PERSIST_RECIPES = {",
                '"effectcraft": {',
                "EffectcraftApp::new(effectcraft_host::session())",
                "inner.session.load_settings();",
            ),
            "ArtCraft modular Android launcher generator",
        )
        if MARKER in generator:
            expected_frei0r = (
                "EFFECTCRAFT_ANDROID_FREI0R_GPL_SOURCE_V1",
                'include_bytes!("../../../assets/frei0r/ec_frei0r_brightness.wasm")',
                'include_bytes!("../../../assets/frei0r/ec_frei0r_invert0r.wasm")',
                'include_bytes!("../../../assets/frei0r/ec_frei0r_posterize.wasm")',
                'include_bytes!("../../../assets/frei0r/ec_frei0r_threshold0r.wasm")',
                'include_bytes!("../../../assets/frei0r/ec_frei0r_saturat0r.wasm")',
                'include_bytes!("../../../assets/frei0r/ec_frei0r_contrast0r.wasm")',
                'include_bytes!("../../../assets/frei0r/GPL-2.0-source.tar.gz")',
            )
            missing = [item for item in expected_frei0r if item not in generator]
            if missing:
                raise SystemExit("Android launcher has stale built-in WASM modules without complete Frei0r GPL source: " + "; ".join(missing))
            print("Android WASM plug-in auto-loading and Frei0r GPL source are already patched.")
            return

        materials = effectcraft / "assets/free-materials"
        required_materials = (
            "light_leak.png", "film_burn.png", "anamorphic_flare.png", "halftone.png",
            "gradient_wipe.png", "bokeh.png", "dust_scratches.png", "film_grain.png",
            "manifest.json", "LICENSE.txt",
        )
        missing_materials = [name for name in required_materials if not (materials / name).is_file()]
        if missing_materials:
            raise SystemExit("Free CC0 materials must be generated before Android startup patching: " + ", ".join(missing_materials))

        # Patch the EffectCraft persistence recipe. This is the source template from which
        # apps/effectcraft-android/src/lib.rs is generated on every build.
        anchor = (
            '    inner.session.config = Some(std::sync::Arc::new(@ENGINE@::config::DirConfig::new(dir)));\n'
            '    inner.session.load_settings();'
        )
        if generator.count(anchor) != 1:
            raise SystemExit(
                "Could not uniquely locate PERSIST_RECIPES['effectcraft'] in "
                "lib/launcher_generator.py; refusing to patch an unexpected upstream version."
            )

        startup = r'''    // Keep the plug-in folder before DirConfig takes ownership of the path.
    let plugins_dir = dir.join("Plug-ins");
    let private_materials_dir = dir.join("素材库").join("Ae免费素材包");
    if let Err(error) = std::fs::create_dir_all(&plugins_dir) {
        log::warn!("Could not create EffectCraft plug-in folder {}: {error}", plugins_dir.display());
    } else {
        // EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V1
        // Match desktop startup: load every API-v1 WASM effect in <settings>/Plug-ins.
        const BUILTIN_EFFECTS_VERSION: &str = "5.6.0";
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
        let legacy_rsmb_module = plugins_dir.join("ec_sapphire_motion.wasm");
        if legacy_rsmb_module.exists() {
            if let Err(error) = std::fs::remove_file(&legacy_rsmb_module) {
                log::warn!("Could not remove legacy Sapphire-namespaced RSMB module: {error}");
            }
        }
        let module_marker = plugins_dir.join(".effectcraft-builtin-effects-version");
        let marker_matches = std::fs::read_to_string(&module_marker)
            .map(|value| value.trim() == BUILTIN_EFFECTS_VERSION)
            .unwrap_or(false);
        let module_missing = bundled_modules.iter().any(|(name, _)| !plugins_dir.join(*name).is_file());
        if !marker_matches || module_missing {
            let mut all_written = true;
            for (name, bytes) in bundled_modules.iter() {
                if let Err(error) = std::fs::write(plugins_dir.join(*name), *bytes) {
                    all_written = false;
                    log::warn!("Could not install built-in effect module {name}: {error}");
                }
            }
            if all_written {
                if let Err(error) = std::fs::write(&module_marker, BUILTIN_EFFECTS_VERSION) {
                    log::warn!("Could not record built-in effect pack version: {error}");
                }
            }
        }

        // EFFECTCRAFT_ANDROID_FREI0R_GPL_SOURCE_V1
        // Distribute the complete GPL license and Corresponding Source beside the bundled modules.
        for (name, bytes) in [
            ("Frei0r-GPL-2.0.txt", include_bytes!("../../../assets/frei0r/GPL-2.0.txt")),
            ("Frei0r-GPL-2.0-source.tar.gz", include_bytes!("../../../assets/frei0r/GPL-2.0-source.tar.gz")),
        ] {
            if let Err(error) = std::fs::write(plugins_dir.join(name), bytes) {
                log::warn!("Could not install Frei0r GPL compliance file {name}: {error}");
            }
        }
        // EFFECTCRAFT_ANDROID_FREE_MATERIALS_CC0_V1
        // Install original CC0 overlays without network access; the normal media importer
        // can add each file as an independent timeline layer.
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
        let mut public_materials_installed = false;
        for materials_dir in public_roots.iter() {
            if let Err(error) = std::fs::create_dir_all(materials_dir) {
                log::warn!("Could not create Ae free materials folder {}: {error}", materials_dir.display());
                continue;
            }
            let marker = materials_dir.join(".ae-free-materials-version");
            let marker_matches = std::fs::read_to_string(&marker)
                .map(|value| value.trim() == FREE_MATERIALS_VERSION)
                .unwrap_or(false);
            let missing = free_materials.iter().any(|(name, _)| !materials_dir.join(*name).is_file());
            let mut all_written = true;
            if !marker_matches || missing {
                for (name, bytes) in free_materials.iter() {
                    if let Err(error) = std::fs::write(materials_dir.join(*name), *bytes) {
                        all_written = false;
                        log::warn!("Could not install Ae material {name} to {}: {error}", materials_dir.display());
                    }
                }
            }
            if all_written {
                if let Err(error) = std::fs::write(&marker, FREE_MATERIALS_VERSION) {
                    log::warn!("Could not record Ae free materials version: {error}");
                    continue;
                }
                public_materials_installed = true;
                log::info!("EFFECTCRAFT_ANDROID_FREE_MATERIALS_CC0_V1: installed at {}", materials_dir.display());
                break;
            }
        }
        if !public_materials_installed {
            if let Err(error) = std::fs::create_dir_all(&private_materials_dir) {
                log::warn!("Could not create private Ae free materials folder {}: {error}", private_materials_dir.display());
            } else {
                let marker = private_materials_dir.join(".ae-free-materials-version");
                let marker_matches = std::fs::read_to_string(&marker)
                    .map(|value| value.trim() == FREE_MATERIALS_VERSION)
                    .unwrap_or(false);
                let missing = free_materials.iter().any(|(name, _)| !private_materials_dir.join(*name).is_file());
                if !marker_matches || missing {
                    let mut all_written = true;
                    for (name, bytes) in free_materials.iter() {
                        if let Err(error) = std::fs::write(private_materials_dir.join(*name), *bytes) {
                            all_written = false;
                            log::warn!("Could not install private Ae free material {name}: {error}",);
                        }
                    }
                    if all_written {
                        let _ = std::fs::write(&marker, FREE_MATERIALS_VERSION);
                    }
                }
                log::info!("EFFECTCRAFT_ANDROID_FREE_MATERIALS_CC0_V1: installed privately at {}", private_materials_dir.display());
            }
        }
        log::info!("EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V1: scanning {}", plugins_dir.display());
        match inner.session.execute(
            "effect.plugins.load",
            serde_json::json!({"folder": plugins_dir.to_string_lossy()}),
        ) {
            Ok(report) => {
                let loaded = report.get("loaded").and_then(|value| value.as_array()).map_or(0, |items| items.len());
                log::info!("EffectCraft Android: loaded {loaded} WASM effect plug-in(s)");
                if let Some(errors) = report.get("errors").and_then(|value| value.as_array()) {
                    for error in errors {
                        log::warn!("EffectCraft WASM plug-in was not loaded: {error}");
                    }
                }
            }
            Err(error) => log::warn!("EffectCraft WASM plug-in folder scan failed: {error}"),
        }
    }
'''
        patched_anchor = anchor.replace(
            "    inner.session.load_settings();",
            startup + "    inner.session.load_settings();",
        )
        generator = generator.replace(anchor, patched_anchor, 1)
        launcher_generator.write_text(generator, encoding="utf-8")
        print("Validated the original WASM runtime and patched the modular Android launcher generator.")
        print("Restored Android startup scanning of <app settings>/Plug-ins.")
        print("Bundled effect modules and CC0 overlays are installed from app assets.")
        print("The upstream Wasmi sandbox, fuel limit, memory allowance, and parallel rendering are unchanged.")
        return

    builder_file = artcraft / "lib/build-common.sh"
    builder = require_text(
        builder_file,
        (
            '"effectcraft": {',
            "effectcraft_host::session()",
            "inner.session.load_settings();",
        ),
        "ArtCraft Android EffectCraft launcher generator",
    )
    if MARKER in builder:
        expected_frei0r = (
            "EFFECTCRAFT_ANDROID_FREI0R_GPL_SOURCE_V1",
            'include_bytes!("../../../assets/frei0r/ec_frei0r_brightness.wasm")',
            'include_bytes!("../../../assets/frei0r/ec_frei0r_invert0r.wasm")',
            'include_bytes!("../../../assets/frei0r/ec_frei0r_posterize.wasm")',
            'include_bytes!("../../../assets/frei0r/ec_frei0r_threshold0r.wasm")',
            'include_bytes!("../../../assets/frei0r/ec_frei0r_saturat0r.wasm")',
            'include_bytes!("../../../assets/frei0r/ec_frei0r_contrast0r.wasm")',
            'include_bytes!("../../../assets/frei0r/GPL-2.0-source.tar.gz")',
        )
        missing = [item for item in expected_frei0r if item not in builder]
        if missing:
            raise SystemExit("Android builder has stale built-in WASM modules without complete Frei0r GPL source: " + "; ".join(missing))
        print("Android WASM plug-in auto-loading and Frei0r GPL source are already patched.")
        return
    materials = effectcraft / "assets/free-materials"
    required_materials = (
        "light_leak.png", "film_burn.png", "anamorphic_flare.png", "halftone.png",
        "gradient_wipe.png", "bokeh.png", "dust_scratches.png", "film_grain.png",
        "manifest.json", "LICENSE.txt",
    )
    missing_materials = [name for name in required_materials if not (materials / name).is_file()]
    if missing_materials:
        raise SystemExit("Free CC0 materials must be generated before Android startup patching: " + ", ".join(missing_materials))

    anchor = (
        "    inner.session.config = Some(std::sync::Arc::new("
        "@ENGINE@::config::DirConfig::new(dir)));\n"
        "    inner.session.load_settings();"
    )
    if builder.count(anchor) != 1:
        raise SystemExit(
            "Could not uniquely locate the EffectCraft Android startup settings block "
            "in lib/build-common.sh; refusing to patch an unexpected builder version."
        )

    replacement = """    // Keep the plug-in folder before DirConfig takes ownership of the path.
    let plugins_dir = dir.join("Plug-ins");
    let private_materials_dir = dir.join("素材库").join("Ae免费素材包");
    inner.session.config = Some(std::sync::Arc::new(@ENGINE@::config::DirConfig::new(dir)));
    // EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V1
    // Match desktop startup: load every API-v1 WASM effect in <settings>/Plug-ins.
    if let Err(error) = std::fs::create_dir_all(&plugins_dir) {
        log::warn!("Could not create EffectCraft plug-in folder {}: {error}", plugins_dir.display());
    } else {
        // EFFECTCRAFT_ANDROID_BUILTIN_EFFECTS_V1
        // Ship original compatibility and color-grading modules in the host APK itself.
        const BUILTIN_EFFECTS_VERSION: &str = "5.6.0";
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
        // Remove the legacy RSMB file that older builds incorrectly stored in the Sapphire pack.
        let legacy_rsmb_module = plugins_dir.join("ec_sapphire_motion.wasm");
        if legacy_rsmb_module.exists() {
            if let Err(error) = std::fs::remove_file(&legacy_rsmb_module) {
                log::warn!("Could not remove legacy Sapphire-namespaced RSMB module: {error}");
            }
        }
        let marker_path = plugins_dir.join(".effectcraft-builtin-effects-version");
        let marker_matches = std::fs::read_to_string(&marker_path)
            .map(|value| value.trim() == BUILTIN_EFFECTS_VERSION)
            .unwrap_or(false);
        let module_missing = bundled_modules.iter().any(|(name, _)| !plugins_dir.join(*name).is_file());
        if !marker_matches || module_missing {
            let mut all_written = true;
            for (name, bytes) in bundled_modules.iter() {
                if let Err(error) = std::fs::write(plugins_dir.join(*name), *bytes) {
                    all_written = false;
                    log::warn!("Could not install built-in effect module {name}: {error}");
                }
            }
            if all_written {
                if let Err(error) = std::fs::write(&marker_path, BUILTIN_EFFECTS_VERSION) {
                    log::warn!("Could not record built-in effect pack version: {error}");
                }
            }
        }
        // EFFECTCRAFT_ANDROID_FREI0R_GPL_SOURCE_V1
        // Distribute the complete GPL license and Corresponding Source beside the bundled modules.
        for (name, bytes) in [
            ("Frei0r-GPL-2.0.txt", include_bytes!("../../../assets/frei0r/GPL-2.0.txt")),
            ("Frei0r-GPL-2.0-source.tar.gz", include_bytes!("../../../assets/frei0r/GPL-2.0-source.tar.gz")),
        ] {
            if let Err(error) = std::fs::write(plugins_dir.join(name), bytes) {
                log::warn!("Could not install Frei0r GPL compliance file {name}: {error}");
            }
        }
        // EFFECTCRAFT_ANDROID_FREE_MATERIALS_CC0_V1
        // Install original CC0 procedural overlays into Pictures so the normal media
        // importer can add them as independent timeline layers without network access.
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
        let mut public_materials_installed = false;
        let public_material_roots = [
            std::path::PathBuf::from("/storage/emulated/0/Pictures/Ae免费素材包"),
            std::path::PathBuf::from("/storage/emulated/0/Download/Ae免费素材包"),
        ];
        for materials_dir in public_material_roots.iter() {
            if let Err(error) = std::fs::create_dir_all(materials_dir) {
                log::warn!("Could not create Ae free materials folder {}: {error}", materials_dir.display());
                continue;
            }
            let marker = materials_dir.join(".ae-free-materials-version");
            let marker_matches = std::fs::read_to_string(&marker)
                .map(|value| value.trim() == FREE_MATERIALS_VERSION)
                .unwrap_or(false);
            let missing = free_materials.iter().any(|(name, _)| !materials_dir.join(*name).is_file());
            let mut all_written = true;
            if !marker_matches || missing {
                for (name, bytes) in free_materials.iter() {
                    if let Err(error) = std::fs::write(materials_dir.join(*name), *bytes) {
                        all_written = false;
                        log::warn!("Could not install free Ae material {name} to {}: {error}", materials_dir.display());
                    }
                }
            }
            if all_written {
                if let Err(error) = std::fs::write(&marker, FREE_MATERIALS_VERSION) {
                    log::warn!("Could not record Ae free materials version: {error}");
                    continue;
                }
                public_materials_installed = true;
                log::info!("EFFECTCRAFT_ANDROID_FREE_MATERIALS_CC0_V1: installed at {}", materials_dir.display());
            }
        }
        if !public_materials_installed {
            let materials_dir = private_materials_dir;
            if let Err(error) = std::fs::create_dir_all(&materials_dir) {
                log::warn!("Could not create private Ae free materials folder {}: {error}", materials_dir.display());
            } else {
                let marker = materials_dir.join(".ae-free-materials-version");
                let marker_matches = std::fs::read_to_string(&marker)
                    .map(|value| value.trim() == FREE_MATERIALS_VERSION)
                    .unwrap_or(false);
                let missing = free_materials.iter().any(|(name, _)| !materials_dir.join(*name).is_file());
                if !marker_matches || missing {
                    let mut all_written = true;
                    for (name, bytes) in free_materials.iter() {
                        if let Err(error) = std::fs::write(materials_dir.join(*name), *bytes) {
                            all_written = false;
                            log::warn!("Could not install private Ae free material {name}: {error}");
                        }
                    }
                    if all_written {
                        let _ = std::fs::write(&marker, FREE_MATERIALS_VERSION);
                    }
                }
                log::info!("EFFECTCRAFT_ANDROID_FREE_MATERIALS_CC0_V1: installed privately at {}", materials_dir.display());
            }
        }
        log::info!("EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V1: scanning {}", plugins_dir.display());
        match inner.session.execute(
            "effect.plugins.load",
            serde_json::json!({"folder": plugins_dir.to_string_lossy()}),
        ) {
            Ok(report) => {
                let loaded = report.get("loaded").and_then(|value| value.as_array()).map_or(0, |items| items.len());
                log::info!("EffectCraft Android: loaded {loaded} WASM effect plug-in(s)");
                if let Some(errors) = report.get("errors").and_then(|value| value.as_array()) {
                    for error in errors {
                        log::warn!("EffectCraft WASM plug-in was not loaded: {error}");
                    }
                }
            }
            Err(error) => log::warn!("EffectCraft WASM plug-in folder scan failed: {error}"),
        }
    }
    inner.session.load_settings();"""

    builder = builder.replace(anchor, replacement, 1)
    builder_file.write_text(builder, encoding="utf-8")
    print("Validated the original WASM runtime, plugin commands, and script-install commands.")
    print("Restored Android startup scanning of <app settings>/Plug-ins.")
    print("The upstream Wasmi sandbox, fuel limit, memory allowance, and parallel rendering are unchanged.")


if __name__ == "__main__":
    main()
