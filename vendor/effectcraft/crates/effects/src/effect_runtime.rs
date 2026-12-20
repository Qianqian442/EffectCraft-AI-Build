//! Runtime preparation for versioned effect bundles.
//!
//! This module resolves a validated manifest into an explicit execution handoff.
//! It deliberately does not pretend to compile GLSL, execute JavaScript, or render
//! native geometry: those operations belong to the GPU/VM/native-stage hosts.
use std::collections::{BTreeMap, HashSet};
use std::sync::Arc;

use crate::effect_bundle::{
    EffectBundleManifest, EffectCapability, EffectController, EffectLicense, EffectParameter,
    EffectPreset, EffectRenderer, EffectTextureInput, ShaderDialect,
};

#[derive(Clone, Debug, Default)]
pub struct RuntimeCapabilities {
    /// Capabilities actually exposed by the current renderer/device.
    pub features: HashSet<EffectCapability>,
    /// Native stage handlers registered by the host (e.g. a real 3D renderer).
    pub native_handlers: HashSet<String>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct PreparedEffect {
    /// Original validated manifest retained for native property instantiation and renderer metadata.
    pub manifest: Arc<EffectBundleManifest>,
    pub id: String,
    pub name: String,
    pub category: String,
    pub description: String,
    pub stage: String,
    /// Typed controls and presentation metadata consumed by the editor's parameter panel.
    pub params: Vec<EffectParameter>,
    pub textures: Vec<EffectTextureInput>,
    pub thumbnail: Option<String>,
    pub presets: Vec<EffectPreset>,
    pub license: EffectLicense,
    /// Host requirements retained after preparation for execution-time validation.
    pub capabilities: Vec<EffectCapability>,
    /// Source hints and legal/security review flags remain visible to the editor/host.
    pub hints: Vec<String>,
    pub review_flags: Vec<String>,
    pub renderer: PreparedRenderer,
    pub controller: PreparedController,
}

#[derive(Clone, Debug, PartialEq)]
pub enum PreparedRenderer {
    Glsl {
        dialect: ShaderDialect,
        groups: Vec<PreparedShaderGroup>,
    },
    NativeStage {
        stage: String,
        handler: String,
    },
    ControllerOnly,
}

#[derive(Clone, Debug, PartialEq)]
pub struct PreparedShaderGroup {
    pub id: String,
    pub passes: Vec<PreparedShaderPass>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct PreparedShaderPass {
    pub id: String,
    pub target: Option<String>,
    pub scale: f32,
    /// Resolved source text. The GPU host must still compile it for its backend.
    pub source: Arc<str>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum PreparedController {
    None,
    /// Source is resolved but MUST only be executed by an explicitly sandboxed VM.
    JavaScript {
        api: String,
        source: Arc<str>,
    },
}

impl PreparedEffect {
    /// Validate metadata, check host capabilities, and resolve every executable asset.
    /// No source is evaluated and no GPU/native work is performed by this function.
    pub fn prepare(
        manifest: &EffectBundleManifest,
        assets: &BTreeMap<String, Arc<str>>,
        capabilities: &RuntimeCapabilities,
    ) -> Result<Self, String> {
        manifest.validate()?;

        for required in &manifest.capabilities {
            // JavaScript VM availability is checked with the controller below so callers
            // receive the actionable sandbox-specific error instead of a generic capability
            // failure before controller validation can run.
            if *required == EffectCapability::JavascriptVm {
                continue;
            }
            if !capabilities.features.contains(required) {
                return Err(format!(
                    "effect {} requires unavailable runtime capability {:?}",
                    manifest.id, required
                ));
            }
        }

        let renderer = match &manifest.runtime.renderer {
            EffectRenderer::Glsl { dialect, groups, .. } => {
                let mut prepared_groups = Vec::with_capacity(groups.len());
                for group in groups {
                    let mut passes = Vec::with_capacity(group.passes.len());
                    let mut previous_targets = HashSet::new();
                    for pass in &group.passes {
                        if pass.requires_multiple_render_targets() {
                            return Err(format!(
                                "effect {} pass {} requires multiple render targets ({}); the current GPU host supports one color output per pass",
                                manifest.id,
                                pass.id,
                                pass.target.as_deref().unwrap_or_default()
                            ));
                        }
                        if let Some(target) = &pass.target {
                            if !previous_targets.insert(target.as_str()) {
                                return Err(format!(
                                    "effect {} pass {} reuses render target {} within the same shader group; the current GPU host does not support target aliasing",
                                    manifest.id,
                                    pass.id,
                                    target
                                ));
                            }
                        }
                        let source = assets.get(&pass.source).ok_or_else(|| {
                            format!(
                                "effect {} is missing shader asset {}",
                                manifest.id, pass.source
                            )
                        })?;
                        if source.trim().is_empty() {
                            return Err(format!(
                                "effect {} shader asset {} is empty",
                                manifest.id, pass.source
                            ));
                        }
                        passes.push(PreparedShaderPass {
                            id: pass.id.clone(),
                            target: pass.target.clone(),
                            scale: pass.scale,
                            source: Arc::clone(source),
                        });
                    }
                    prepared_groups.push(PreparedShaderGroup {
                        id: group.id.clone(),
                        passes,
                    });
                }
                PreparedRenderer::Glsl {
                    dialect: *dialect,
                    groups: prepared_groups,
                }
            }
            EffectRenderer::NativeStage { stage, handler } => {
                if !capabilities.native_handlers.contains(handler) {
                    return Err(format!(
                        "effect {} requires unregistered native handler {}",
                        manifest.id, handler
                    ));
                }
                PreparedRenderer::NativeStage {
                    stage: stage.clone(),
                    handler: handler.clone(),
                }
            }
            EffectRenderer::ControllerOnly => PreparedRenderer::ControllerOnly,
        };

        let controller = match &manifest.runtime.controller {
            EffectController::None => PreparedController::None,
            EffectController::JavaScript { entry, api } => {
                if !capabilities.features.contains(&EffectCapability::JavascriptVm) {
                    return Err(format!(
                        "effect {} requires a sandboxed JavaScript VM",
                        manifest.id
                    ));
                }
                let source = assets.get(entry).ok_or_else(|| {
                    format!("effect {} is missing JavaScript asset {}", manifest.id, entry)
                })?;
                if source.trim().is_empty() {
                    return Err(format!(
                        "effect {} JavaScript asset {} is empty",
                        manifest.id, entry
                    ));
                }
                PreparedController::JavaScript {
                    api: api.clone(),
                    source: Arc::clone(source),
                }
            }
        };

        Ok(Self {
            manifest: Arc::new(manifest.clone()),
            id: manifest.id.clone(),
            name: manifest.name.clone(),
            category: manifest.category.clone(),
            description: manifest.description.clone(),
            stage: manifest.stage.clone(),
            params: manifest.params.clone(),
            textures: manifest.textures.clone(),
            thumbnail: manifest.thumbnail.clone(),
            presets: manifest.presets.clone(),
            license: manifest.license.clone(),
            capabilities: manifest.capabilities.clone(),
            hints: manifest.hints.clone(),
            review_flags: manifest.review_flags.clone(),
            renderer,
            controller,
        })
    }
}


/// Process-wide registry of API-v2 bundles that have passed manifest, asset and capability checks.
/// Registration is atomic: a catalog is either fully prepared and published, or not published.
static BUNDLE_REGISTRY: std::sync::OnceLock<std::sync::RwLock<BTreeMap<String, Arc<PreparedEffect>>>> =
    std::sync::OnceLock::new();

fn bundle_registry() -> &'static std::sync::RwLock<BTreeMap<String, Arc<PreparedEffect>>> {
    BUNDLE_REGISTRY.get_or_init(|| std::sync::RwLock::new(BTreeMap::new()))
}

/// Prepare and atomically publish every effect in a catalog.
///
/// The caller must supply the actual host capabilities and resolved asset text. Missing GPU,
/// JS-VM or native-stage capabilities fail closed; this function never registers a placeholder.
pub fn register_catalog(
    catalog: &crate::effect_bundle::EffectBundleCatalog,
    assets: &BTreeMap<String, Arc<str>>,
    capabilities: &RuntimeCapabilities,
) -> Result<Vec<String>, String> {
    catalog.validate()?;
    let mut prepared = BTreeMap::new();
    for manifest in &catalog.effects {
        let effect = PreparedEffect::prepare(manifest, assets, capabilities)?;
        prepared.insert(effect.id.clone(), Arc::new(effect));
    }

    let mut registry = bundle_registry()
        .write()
        .map_err(|_| "API-v2 effect registry lock is poisoned".to_string())?;
    if let Some(id) = prepared.keys().find(|id| registry.contains_key(*id)) {
        return Err(format!("API-v2 effect {id} is already registered"));
    }
    let ids = prepared.keys().cloned().collect::<Vec<_>>();
    registry.extend(prepared);
    Ok(ids)
}

/// Prepare effects independently so a catalog containing unsupported native/JS stages can
/// still publish its fully validated GLSL subset. Every successful effect is inserted atomically;
/// failed entries are returned with their stable IDs and never appear as executable placeholders.
pub fn register_catalog_partial(
    catalog: &crate::effect_bundle::EffectBundleCatalog,
    assets: &BTreeMap<String, Arc<str>>,
    capabilities: &RuntimeCapabilities,
) -> Result<(Vec<String>, Vec<(String, String)>), String> {
    catalog.validate()?;
    let mut prepared = BTreeMap::new();
    let mut rejected = Vec::new();
    for manifest in &catalog.effects {
        match PreparedEffect::prepare(manifest, assets, capabilities) {
            Ok(effect) => { prepared.insert(effect.id.clone(), Arc::new(effect)); }
            Err(error) => rejected.push((manifest.id.clone(), error)),
        }
    }
    let mut registry = bundle_registry().write()
        .map_err(|_| "API-v2 effect registry lock is poisoned".to_string())?;
    for id in prepared.keys().filter(|id| registry.contains_key(*id)) {
        rejected.push((id.clone(), "effect ID is already registered".to_string()));
    }
    prepared.retain(|id, _| !registry.contains_key(id));
    let ids = prepared.keys().cloned().collect::<Vec<_>>();
    registry.extend(prepared);
    Ok((ids, rejected))
}

/// Snapshot of the registered API-v2 effects, sorted by stable id.
pub fn registered_effects() -> Result<Vec<Arc<PreparedEffect>>, String> {
    let registry = bundle_registry()
        .read()
        .map_err(|_| "API-v2 effect registry lock is poisoned".to_string())?;
    Ok(registry.values().cloned().collect())
}

/// Remove only the supplied IDs from the prepared registry. Intended for host-side shader
/// compilation rejection immediately after catalog preparation.
pub fn unregister_effects(ids: &[String]) -> Result<Vec<String>, String> {
    let mut registry = bundle_registry().write()
        .map_err(|_| "API-v2 effect registry lock is poisoned".to_string())?;
    let mut removed = Vec::new();
    for id in ids {
        if registry.remove(id).is_some() { removed.push(id.clone()); }
    }
    Ok(removed)
}

/// Look up a prepared API-v2 effect by its stable id.
pub fn find_registered(id: &str) -> Result<Option<Arc<PreparedEffect>>, String> {
    let registry = bundle_registry()
        .read()
        .map_err(|_| "API-v2 effect registry lock is poisoned".to_string())?;
    Ok(registry.get(id).cloned())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn glsl_manifest() -> EffectBundleManifest {
        serde_json::from_value(json!({
            "api": 2,
            "id": "nova.test.city",
            "name": "测试城市",
            "category": "3d",
            "stage": "image",
            "runtime": {
                "renderer": {
                    "kind": "glsl",
                    "dialect": "glsl_es300",
                    "compatibility": ["native"],
                    "groups": [{
                        "id": "raymarch",
                        "passes": [
                            {"id": "trace", "source": "shaders/city.frag", "target": "scene", "scale": 0.5},
                            {"id": "composite", "source": "shaders/compose.frag", "scale": 1.0}
                        ]
                    }]
                },
                "controller": {"kind": "none"}
            },
            "capabilities": ["gles30", "multi_pass"],
            "hints": ["requires a live frame"],
            "review_flags": ["third_party_algorithm_rights_review"],
            "assets": [
                {"path": "shaders/city.frag", "kind": "fragment_shader"},
                {"path": "shaders/compose.frag", "kind": "fragment_shader"}
            ],
            "license": {"spdx": "MIT", "origin": "runtime test"}
        })).expect("test manifest is valid JSON")
    }

    #[test]
    fn catalog_registration_is_atomic_and_exposes_only_prepared_effects() {
        let manifest = glsl_manifest();
        let catalog = crate::effect_bundle::EffectBundleCatalog {
            api: crate::effect_bundle::EFFECT_BUNDLE_API_VERSION,
            source_archive: "runtime-test-fixture".to_string(),
            effects: vec![manifest.clone()],
        };
        let assets = BTreeMap::from([
            ("shaders/city.frag".to_string(), Arc::<str>::from("void main() {}")),
            ("shaders/compose.frag".to_string(), Arc::<str>::from("void main() {}")),
        ]);
        let capabilities = RuntimeCapabilities {
            features: HashSet::from([EffectCapability::Gles30, EffectCapability::MultiPass]),
            native_handlers: HashSet::new(),
        };
        let ids = register_catalog(&catalog, &assets, &capabilities)
            .expect("valid catalog registers");
        assert_eq!(ids, vec!["nova.test.city"]);
        assert!(find_registered("nova.test.city").expect("registry readable").is_some());

        let duplicate = register_catalog(&catalog, &assets, &capabilities)
            .expect_err("duplicate IDs cannot overwrite an existing registration");
        assert!(duplicate.contains("already registered"));

        let mut invalid = catalog;
        invalid.effects[0].id = "nova.test.unprepared".to_string();
        let missing_assets = BTreeMap::new();
        let error = register_catalog(&invalid, &missing_assets, &capabilities)
            .expect_err("missing executable assets must fail before publication");
        assert!(error.contains("missing shader asset"));
        assert!(find_registered("nova.test.unprepared").expect("registry readable").is_none());
    }

    #[test]
    fn resolves_ordered_shader_passes_without_claiming_to_compile_them() {
        let manifest = glsl_manifest();
        let assets = BTreeMap::from([
            ("shaders/city.frag".to_string(), Arc::<str>::from("void main() {}")),
            ("shaders/compose.frag".to_string(), Arc::<str>::from("void main() {}")),
        ]);
        let capabilities = RuntimeCapabilities {
            features: HashSet::from([EffectCapability::Gles30, EffectCapability::MultiPass]),
            native_handlers: HashSet::new(),
        };
        let prepared = PreparedEffect::prepare(&manifest, &assets, &capabilities)
            .expect("all declared assets and capabilities are available");
        assert_eq!(prepared.category, "3d");
        assert_eq!(prepared.description, "");
        assert!(prepared.params.is_empty());
        assert!(prepared.textures.is_empty());
        assert!(prepared.license.spdx == "MIT");
        assert_eq!(prepared.capabilities, vec![EffectCapability::Gles30, EffectCapability::MultiPass]);
        assert_eq!(prepared.hints, vec!["requires a live frame"]);
        assert_eq!(prepared.review_flags, vec!["third_party_algorithm_rights_review"]);
        let PreparedRenderer::Glsl { groups, .. } = prepared.renderer else {
            panic!("GLSL manifest must prepare as GLSL");
        };
        assert_eq!(groups[0].passes.len(), 2);
        assert_eq!(groups[0].passes[0].id, "trace");
        assert_eq!(groups[0].passes[0].target.as_deref(), Some("scene"));
        assert_eq!(groups[0].passes[1].id, "composite");
    }

    #[test]
    fn refuses_multiple_render_targets_until_the_gpu_host_supports_mrt() {
        let mut manifest = glsl_manifest();
        if let EffectRenderer::Glsl { groups, .. } = &mut manifest.runtime.renderer {
            groups[0].passes[0].target = Some("scene,scene_aux".to_string());
        }
        let assets = BTreeMap::from([
            ("shaders/city.frag".to_string(), Arc::<str>::from("void main() {}")),
            ("shaders/compose.frag".to_string(), Arc::<str>::from("void main() {}")),
        ]);
        let capabilities = RuntimeCapabilities {
            features: HashSet::from([EffectCapability::Gles30, EffectCapability::MultiPass]),
            native_handlers: HashSet::new(),
        };
        let error = PreparedEffect::prepare(&manifest, &assets, &capabilities)
            .expect_err("MRT must not be silently reduced to one output texture");
        assert!(error.contains("requires multiple render targets"));
        assert!(error.contains("scene,scene_aux"));
    }

    #[test]
    fn refuses_sequential_render_target_reuse_until_the_gpu_host_supports_aliasing() {
        let mut manifest = glsl_manifest();
        if let EffectRenderer::Glsl { groups, .. } = &mut manifest.runtime.renderer {
            groups[0].passes[0].target = Some("scene".to_string());
            groups[0].passes[1].target = Some("scene".to_string());
            groups[0].passes.push(crate::effect_bundle::EffectPass {
                id: "finish".to_string(),
                source: "shaders/compose.frag".to_string(),
                target: None,
                scale: 1.0,
            });
        }
        let assets = BTreeMap::from([
            ("shaders/city.frag".to_string(), Arc::<str>::from("void main() {}")),
            ("shaders/compose.frag".to_string(), Arc::<str>::from("void main() {}")),
        ]);
        let capabilities = RuntimeCapabilities {
            features: HashSet::from([EffectCapability::Gles30, EffectCapability::MultiPass]),
            native_handlers: HashSet::new(),
        };
        let error = PreparedEffect::prepare(&manifest, &assets, &capabilities)
            .expect_err("buffer aliasing must not be silently treated as separate targets");
        assert!(error.contains("reuses render target scene"));
        assert!(error.contains("does not support target aliasing"));
    }

    #[test]
    fn refuses_missing_gpu_capability_instead_of_silently_falling_back() {
        let manifest = glsl_manifest();
        let assets = BTreeMap::from([
            ("shaders/city.frag".to_string(), Arc::<str>::from("void main() {}")),
            ("shaders/compose.frag".to_string(), Arc::<str>::from("void main() {}")),
        ]);
        let error = PreparedEffect::prepare(&manifest, &assets, &RuntimeCapabilities::default())
            .expect_err("missing capabilities must be explicit");
        assert!(error.contains("unavailable runtime capability"));
    }

    #[test]
    fn refuses_unregistered_native_3d_handlers() {
        let mut value = serde_json::to_value(glsl_manifest()).expect("serialize test manifest");
        value["stage"] = json!("bccshatter");
        value["runtime"]["renderer"] = json!({
            "kind": "native_stage",
            "stage": "bccshatter",
            "handler": "bccshatter"
        });
        value["capabilities"] = json!(["scene3d"]);
        let manifest: EffectBundleManifest = serde_json::from_value(value).expect("native manifest");
        let capabilities = RuntimeCapabilities {
            features: HashSet::from([EffectCapability::Scene3d]),
            native_handlers: HashSet::new(),
        };
        let error = PreparedEffect::prepare(&manifest, &BTreeMap::new(), &capabilities)
            .expect_err("a native stage must not become a fake shader");
        assert!(error.contains("unregistered native handler"));
    }

    #[test]
    fn javascript_controller_requires_a_sandbox_vm_and_resolved_source() {
        let mut value = serde_json::to_value(glsl_manifest()).expect("serialize test manifest");
        value["runtime"]["controller"] = json!({
            "kind": "java_script",
            "entry": "scripts/controller.js",
            "api": "nova_v1"
        });
        value["capabilities"].as_array_mut().expect("capability array").push(json!("javascript_vm"));
        value["assets"].as_array_mut().expect("asset array").push(json!({
            "path": "scripts/controller.js",
            "kind": "java_script"
        }));
        let manifest: EffectBundleManifest = serde_json::from_value(value).expect("JS manifest");
        let assets = BTreeMap::from([
            ("shaders/city.frag".to_string(), Arc::<str>::from("void main() {}")),
            ("shaders/compose.frag".to_string(), Arc::<str>::from("void main() {}")),
            ("scripts/controller.js".to_string(), Arc::<str>::from("/* inert test source */")),
        ]);
        let capabilities = RuntimeCapabilities {
            features: HashSet::from([EffectCapability::Gles30, EffectCapability::MultiPass]),
            native_handlers: HashSet::new(),
        };
        let error = PreparedEffect::prepare(&manifest, &assets, &capabilities)
            .expect_err("JS must not execute without a sandbox");
        assert!(error.contains("requires a sandboxed JavaScript VM"));
    }
}
