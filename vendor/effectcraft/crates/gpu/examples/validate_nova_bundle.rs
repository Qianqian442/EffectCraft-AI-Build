//! Batch-compile every GLSL effect in a prepared API-v2 catalog.
//! This validates shader translation and separates render candidates from effects that still
//! require unsupported host textures, JavaScript, or native stages. It does not claim rendering.
use std::{
    collections::{BTreeMap, HashSet},
    env,
    fs,
    path::Path,
    sync::Arc,
};

use effectcraft_effects::{
    effect_bundle::{EffectAssetKind, EffectBundleCatalog, EffectCapability},
    effect_runtime::{PreparedEffect, RuntimeCapabilities},
};

fn supported_host_source(source: &str) -> bool {
    matches!(source, "content" | "buffer" | "backdrop" | "history")
        || source.starts_with("layer:")
        || source.starts_with("layer_masks:")
        || source.starts_with("audio_spectrum:")
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 4 {
        return Err("usage: validate_nova_bundle <catalog.json> <assets_dir> <report.json>".into());
    }
    let catalog_path = Path::new(&args[1]);
    let assets_dir = Path::new(&args[2]);
    let report_path = Path::new(&args[3]);
    let bytes = fs::read(catalog_path)?;
    let catalog: EffectBundleCatalog = serde_json::from_slice(&bytes)?;
    catalog.validate().map_err(std::io::Error::other)?;

    let mut assets = BTreeMap::<String, Arc<str>>::new();
    let mut missing_assets = Vec::<String>::new();
    for manifest in &catalog.effects {
        for asset in &manifest.assets {
            if !matches!(
                asset.kind,
                EffectAssetKind::FragmentShader
                    | EffectAssetKind::VertexShader
                    | EffectAssetKind::ComputeShader
                    | EffectAssetKind::JavaScript
                    | EffectAssetKind::ShaderInclude
            ) {
                continue;
            }
            let path = assets_dir.join(&asset.path);
            match fs::read_to_string(path) {
                Ok(source) => { assets.insert(asset.path.clone(), Arc::<str>::from(source)); }
                Err(_) => missing_assets.push(format!("{}:{}", manifest.id, asset.path)),
            }
        }
    }

    let capabilities = RuntimeCapabilities {
        features: HashSet::from([
            EffectCapability::Gles30,
            EffectCapability::MultiPass,
            EffectCapability::BackdropTexture,
            EffectCapability::FrameHistory,
            EffectCapability::MultiLayerInput,
            EffectCapability::AudioSpectrum,
        ]),
        native_handlers: HashSet::new(),
    };

    let mut prepared = 0usize;
    let mut compiled = 0usize;
    let mut total_passes = 0usize;
    let mut bindable_candidates = 0usize;
    let mut rejected = Vec::<serde_json::Value>::new();

    for manifest in &catalog.effects {
        if !manifest.review_flags.is_empty() {
            rejected.push(serde_json::json!({
                "id": manifest.id,
                "stage": manifest.stage,
                "reason": "rights/security review flags require manual clearance before runtime integration",
                "review_flags": manifest.review_flags,
            }));
            continue;
        }
        let effect = match PreparedEffect::prepare(manifest, &assets, &capabilities) {
            Ok(effect) => effect,
            Err(error) => {
                rejected.push(serde_json::json!({"id": manifest.id, "stage": manifest.stage, "reason": error}));
                continue;
            }
        };
        prepared += 1;
        match effectcraft_gpu::effect_bundle_shader::compile_prepared_effect(&effect) {
            Ok(groups) => {
                compiled += 1;
                total_passes += groups.iter().map(|group| group.passes.len()).sum::<usize>();
                let textures_supported = manifest.textures.iter().all(|texture| {
                    texture.asset.is_none() && (supported_host_source(&texture.source)
                        || (texture.id == "inputImg" && texture.source.is_empty()))
                });
                if manifest.stage == "image"
                    && textures_supported
                    && matches!(effect.controller, effectcraft_effects::effect_runtime::PreparedController::None)
                {
                    bindable_candidates += 1;
                } else {
                    rejected.push(serde_json::json!({
                        "id": manifest.id,
                        "stage": manifest.stage,
                        "reason": "shader compiled, but stage/controller/texture source is not fully supported by the current GPU host"
                    }));
                }
            }
            Err(error) => rejected.push(serde_json::json!({
                "id": manifest.id,
                "stage": manifest.stage,
                "reason": format!("GLSL/WGSL compile failed: {error}")
            })),
        }
    }

    let rejected_count = rejected.len();
    let report = serde_json::json!({
        "catalog_effects": catalog.effects.len(),
        "prepared": prepared,
        "compiled_glsl_effects": compiled,
        "compiled_shader_passes": total_passes,
        "source_compatible_shader_candidates": bindable_candidates,
        "rejected_or_host_blocked": rejected.len(),
        "missing_text_assets": missing_assets,
        "rejected": rejected,
        "note": "Shader compilation and supported host-source classification are not proof of correct rendered pixels or Android device execution."
    });
    if let Some(parent) = report_path.parent() { fs::create_dir_all(parent)?; }
    fs::write(report_path, serde_json::to_vec_pretty(&report)?)?;
    println!(
        "Catalog: {}; prepared: {}; compiled GLSL effects: {}; compiled passes: {}; source-compatible candidates: {}; rejected/host-blocked: {}",
        catalog.effects.len(), prepared, compiled, total_passes, bindable_candidates, rejected_count
    );
    Ok(())
}
