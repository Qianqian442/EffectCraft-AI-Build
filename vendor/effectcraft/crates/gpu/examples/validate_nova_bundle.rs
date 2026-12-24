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
    effect_bundle::{EffectAssetKind, EffectBundleCatalog, EffectCapability, MAX_EFFECT_COLOR_OUTPUTS},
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
    let mut resource_binding_validated = 0usize;
    let mut resource_binding_rejected = 0usize;
    let mut fragment_output_contract_validated = 0usize;
    let mut fragment_output_contract_rejected = 0usize;
    let mut transient_fragment_outputs = 0usize;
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
                let resource_binding_errors: Vec<String> = groups.iter()
                    .flat_map(|group| group.passes.iter().filter_map(|pass| {
                        effectcraft_gpu::validate_effect_bundle_wgsl_bindings(&effect, &pass.wgsl)
                            .err()
                            .map(|error| format!("{}:{}: {}", group.id, pass.id, error))
                    }))
                    .collect();
                let mut output_contract_errors: Vec<String> = Vec::new();
                // Keep this as explicit loops: the valid-output branch updates the shared
                // transient-output counter, which cannot be mutated from a returned flat_map
                // iterator borrowing the FnMut closure environment.
                for group in &groups {
                    for pass in &group.passes {
                        let declared_outputs = pass.target.as_deref().map(|target|
                            target.split(',').count()
                        ).unwrap_or(1);
                        match effectcraft_gpu::effect_bundle_shader::fragment_output_count(&pass.wgsl) {
                            Some(actual_outputs) if actual_outputs >= declared_outputs
                                && actual_outputs <= MAX_EFFECT_COLOR_OUTPUTS => {
                                transient_fragment_outputs += actual_outputs - declared_outputs;
                            },
                            Some(actual_outputs) if actual_outputs > MAX_EFFECT_COLOR_OUTPUTS => {
                                output_contract_errors.push(format!(
                                    "{}:{}: shader exposes {} outputs, above the {}-attachment API limit",
                                    group.id, pass.id, actual_outputs, MAX_EFFECT_COLOR_OUTPUTS
                                ));
                            },
                            Some(actual_outputs) => {
                                output_contract_errors.push(format!(
                                    "{}:{}: manifest declares {} persistent output targets but shader exposes only {} fragment outputs",
                                    group.id, pass.id, declared_outputs, actual_outputs
                                ));
                            },
                            None => {
                                output_contract_errors.push(format!(
                                    "{}:{}: shader has no dense, supported fragment color output locations",
                                    group.id, pass.id
                                ));
                            },
                        }
                    }
                }
                let resources_supported = resource_binding_errors.is_empty();
                let output_contract_ok = output_contract_errors.is_empty();
                if output_contract_ok {
                    fragment_output_contract_validated += 1;
                } else {
                    fragment_output_contract_rejected += 1;
                }
                if resources_supported {
                    resource_binding_validated += 1;
                } else {
                    resource_binding_rejected += 1;
                }
                let bindings_supported = resources_supported && output_contract_ok;
                let textures_supported = manifest.textures.iter().all(|texture| {
                    texture.asset.is_none() && (supported_host_source(&texture.source)
                        || (texture.id == "inputImg" && texture.source.is_empty()))
                });
                if manifest.stage == "image"
                    && textures_supported
                    && bindings_supported
                    && matches!(effect.controller, effectcraft_effects::effect_runtime::PreparedController::None)
                {
                    bindable_candidates += 1;
                } else {
                    let reason = if !resources_supported {
                        "shader compiled, but one or more resource/uniform bindings are unsupported"
                    } else if !output_contract_ok {
                        "shader compiled, but declared render targets do not match fragment color outputs"
                    } else {
                        "shader compiled, but stage/controller/texture source is not fully supported by the current GPU host"
                    };
                    rejected.push(serde_json::json!({
                        "id": manifest.id,
                        "stage": manifest.stage,
                        "resource_binding_errors": resource_binding_errors,
                        "fragment_output_contract_errors": output_contract_errors,
                        "reason": reason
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
        "resource_binding_validated_effects": resource_binding_validated,
        "resource_binding_rejected_effects": resource_binding_rejected,
        "fragment_output_contract_validated_effects": fragment_output_contract_validated,
        "fragment_output_contract_rejected_effects": fragment_output_contract_rejected,
        "transient_fragment_outputs": transient_fragment_outputs,
        "source_compatible_shader_candidates": bindable_candidates,
        "rejected_or_host_blocked": rejected.len(),
        "missing_text_assets": missing_assets,
        "rejected": rejected,
        "note": "Shader compilation and supported host-source classification are not proof of correct rendered pixels or Android device execution."
    });
    if let Some(parent) = report_path.parent() { fs::create_dir_all(parent)?; }
    fs::write(report_path, serde_json::to_vec_pretty(&report)?)?;
    println!(
        "Catalog: {}; prepared: {}; compiled GLSL effects: {}; compiled passes: {}; resource bindings validated: {}; resource bindings rejected: {}; fragment output contracts validated: {}; rejected: {}; transient outputs: {}; source-compatible candidates: {}; rejected/host-blocked: {}",
        catalog.effects.len(), prepared, compiled, total_passes, resource_binding_validated, resource_binding_rejected, fragment_output_contract_validated, fragment_output_contract_rejected, transient_fragment_outputs, bindable_candidates, rejected_count
    );
    Ok(())
}
