//! Versioned, runtime-neutral effect bundle contract.
//!
//! API v1 (plugin) remains untouched for existing WASM/Rust plug-ins. API v2 separates the
//! controller from the renderer so a manifest can describe GLSL image passes, JavaScript
//! animation controllers, or native CPU/3D stages without pretending they are interchangeable.

use std::collections::{BTreeMap, HashSet};

use serde::{Deserialize, Serialize};
use serde_json::Value;

pub const EFFECT_BUNDLE_API_VERSION: u32 = 2;
pub const MAX_BUNDLE_EFFECTS: usize = 4096;
pub const MAX_EFFECT_PARAMETERS: usize = 512;
pub const MAX_EFFECT_PASSES: usize = 128;
pub const MAX_EFFECT_COLOR_OUTPUTS: usize = 8;

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct EffectBundleCatalog {
    pub api: u32,
    pub source_archive: String,
    pub effects: Vec<EffectBundleManifest>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct EffectBundleManifest {
    pub api: u32,
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub name_en: Option<String>,
    pub category: String,
    #[serde(default = "default_image_stage")]
    pub stage: String,
    #[serde(default)]
    pub description: String,
    #[serde(default)]
    pub description_en: Option<String>,
    pub runtime: EffectRuntimeSpec,
    #[serde(default)]
    pub capabilities: Vec<EffectCapability>,
    #[serde(default)]
    pub params: Vec<EffectParameter>,
    #[serde(default)]
    pub textures: Vec<EffectTextureInput>,
    #[serde(default)]
    pub hints: Vec<String>,
    #[serde(default)]
    pub assets: Vec<EffectAsset>,
    #[serde(default)]
    pub thumbnail: Option<String>,
    #[serde(default)]
    pub presets: Vec<EffectPreset>,
    pub license: EffectLicense,
    #[serde(default)]
    pub review_flags: Vec<String>,
}

fn default_image_stage() -> String {
    "image".to_string()
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct EffectRuntimeSpec {
    pub renderer: EffectRenderer,
    #[serde(default)]
    pub controller: EffectController,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum EffectRenderer {
    Glsl {
        dialect: ShaderDialect,
        #[serde(default)]
        compatibility: Vec<ShaderCompatibility>,
        groups: Vec<EffectShaderGroup>,
    },
    NativeStage {
        stage: String,
        handler: String,
    },
    ControllerOnly,
}

#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum EffectController {
    #[default]
    None,
    JavaScript {
        entry: String,
        api: String,
    },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ShaderDialect {
    GlslEs100,
    GlslEs300,
    GlslEs310,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ShaderCompatibility {
    Native,
    AlightMotion,
    Shadertoy,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct EffectShaderGroup {
    pub id: String,
    pub passes: Vec<EffectPass>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct EffectPass {
    pub id: String,
    pub source: String,
    #[serde(default)]
    pub target: Option<String>,
    #[serde(default = "default_pass_scale")]
    pub scale: f32,
    /// Source-side conditional pass guard. Preserved exactly; the current GPU executor
    /// rejects guarded passes until conditional scheduling is implemented.
    #[serde(default)]
    pub skip_if_zero: Option<String>,
}

impl EffectPass {
    /// The logical output texture names written by this pass. Nova source manifests declare
    /// MRT targets as a comma-separated list in fragment location order; extra shader outputs are
    /// allocated as transient attachments by the GPU host.
    pub fn output_targets(&self) -> impl Iterator<Item = &str> {
        self.target
            .as_deref()
            .into_iter()
            .flat_map(|targets| targets.split(',').map(str::trim))
    }

    pub fn requires_multiple_render_targets(&self) -> bool {
        self.output_targets().count() > 1
    }
}

fn default_pass_scale() -> f32 {
    1.0
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EffectCapability {
    Gles30,
    Gles31,
    CpuGeometry,
    Scene3d,
    FrameHistory,
    PersistentState,
    BackdropTexture,
    AudioSpectrum,
    MultiLayerInput,
    JavascriptVm,
    Timewarp,
    TextPerLetter,
    MultiPass,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct EffectTextureInput {
    pub id: String,
    pub source: String,
    #[serde(default)]
    pub asset: Option<String>,
    #[serde(default)]
    pub scale: Option<f32>,
    #[serde(default)]
    pub downsample: Option<f32>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct EffectParameter {
    pub id: String,
    pub label: String,
    #[serde(default)]
    pub label_en: Option<String>,
    pub source_tag: String,
    pub kind: EffectParameterKind,
    #[serde(default)]
    pub group: Option<String>,
    #[serde(default)]
    pub default: Option<Value>,
    #[serde(default)]
    pub source_default: Option<Value>,
    #[serde(default)]
    pub warnings: Vec<String>,
    #[serde(default)]
    pub min: Option<f64>,
    #[serde(default)]
    pub max: Option<f64>,
    #[serde(default)]
    pub step: Option<f64>,
    #[serde(default)]
    pub options: Vec<String>,
    #[serde(default)]
    pub choices: Vec<EffectChoice>,
    #[serde(default)]
    pub dynamic_options: bool,
    #[serde(default)]
    pub texture_source: Option<String>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct EffectChoice {
    pub label: String,
    pub value: Value,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EffectParameterKind {
    Float,
    Integer,
    Angle,
    Boolean,
    Choice,
    Point2,
    Vector3,
    Orientation3,
    ColorRgba,
    Texture,
    Curve,
    Lut,
    Informational,
    Path,
    Cycle,
    NodeGrading,
    Mesh,
    Flare,
    Opaque,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct EffectAsset {
    pub path: String,
    pub kind: EffectAssetKind,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EffectAssetKind {
    FragmentShader,
    VertexShader,
    ComputeShader,
    JavaScript,
    Texture,
    Thumbnail,
    Lut,
    Model,
    Data,
    WasmModule,
    ShaderInclude,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct EffectPreset {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub name_en: Option<String>,
    #[serde(default)]
    pub values: BTreeMap<String, Value>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct EffectLicense {
    pub spdx: String,
    pub origin: String,
    #[serde(default)]
    pub source_url: Option<String>,
    #[serde(default)]
    pub notices: Vec<String>,
}

impl EffectBundleCatalog {
    /// Validate the complete catalog before it is exposed to the editor.
    pub fn validate(&self) -> Result<(), String> {
        if self.api != EFFECT_BUNDLE_API_VERSION {
            return Err(format!("effect catalog API {} is not supported (expected {})", self.api, EFFECT_BUNDLE_API_VERSION));
        }
        if self.source_archive.trim().is_empty() {
            return Err("effect catalog must identify its source archive".to_string());
        }
        if self.effects.len() > MAX_BUNDLE_EFFECTS {
            return Err(format!("effect catalog has {} entries (limit {})", self.effects.len(), MAX_BUNDLE_EFFECTS));
        }
        let mut ids = HashSet::new();
        for effect in &self.effects {
            effect.validate()?;
            if !ids.insert(effect.id.as_str()) {
                return Err(format!("duplicate effect id {} in catalog", effect.id));
            }
        }
        Ok(())
    }
}

impl EffectBundleManifest {
    /// Validate manifest metadata, runtime routing and all referenced bundle paths.
    pub fn validate(&self) -> Result<(), String> {
        if self.api != EFFECT_BUNDLE_API_VERSION {
            return Err(format!("effect {} targets API {}, expected {}", self.id, self.api, EFFECT_BUNDLE_API_VERSION));
        }
        if !valid_identifier(&self.id) {
            return Err(format!("effect has an invalid stable id {}", self.id));
        }
        if self.name.trim().is_empty() || self.category.trim().is_empty() || self.stage.trim().is_empty() {
            return Err(format!("effect {} needs a name, category and stage", self.id));
        }
        if self.params.len() > MAX_EFFECT_PARAMETERS {
            return Err(format!("effect {} exceeds the {}-parameter limit", self.id, MAX_EFFECT_PARAMETERS));
        }
        if self.license.spdx.trim().is_empty() || self.license.origin.trim().is_empty() {
            return Err(format!("effect {} is missing license provenance", self.id));
        }

        let mut asset_paths = HashSet::new();
        for asset in &self.assets {
            if !safe_asset_path(&asset.path) {
                return Err(format!("effect {} contains an unsafe asset path {}", self.id, asset.path));
            }
            if !asset_paths.insert(asset.path.as_str()) {
                return Err(format!("effect {} declares asset {} more than once", self.id, asset.path));
            }
        }

        if let Some(thumbnail) = &self.thumbnail {
            require_asset(&self.id, thumbnail, &self.assets, &[EffectAssetKind::Thumbnail])?;
        }

        let mut texture_ids = HashSet::new();
        for texture in &self.textures {
            if !valid_identifier(&texture.id) || !texture_ids.insert(texture.id.as_str()) || texture.source.trim().is_empty() {
                return Err(format!("effect {} has an invalid or duplicate texture input {}", self.id, texture.id));
            }
            if texture.scale.is_some_and(|scale| !scale.is_finite() || !(0.00390625..=1.0).contains(&scale)) {
                return Err(format!("effect {} texture {} has an invalid scale", self.id, texture.id));
            }
            if texture.downsample.is_some_and(|factor| !factor.is_finite() || factor < 1.0 || factor > 256.0) {
                return Err(format!("effect {} texture {} has an invalid downsample factor", self.id, texture.id));
            }
            if let Some(asset) = &texture.asset {
                require_asset(&self.id, asset, &self.assets, &[EffectAssetKind::Texture])?;
            }

            // Layer references are stable numeric IDs, never display labels or array
            // indices. Reject malformed references here instead of deferring ambiguity
            // until the compositor tries to resolve the host input.
            if let Some(layer_id) = texture.source.strip_prefix("layer_masks:")
                .or_else(|| texture.source.strip_prefix("layer:"))
            {
                if layer_id.is_empty()
                    || !layer_id.bytes().all(|byte| byte.is_ascii_digit())
                    || layer_id.parse::<u64>().is_err()
                {
                    return Err(format!(
                        "effect {} texture {} has an invalid layer source {}",
                        self.id, texture.id, texture.source
                    ));
                }
            }

            // Host-owned inputs are capability-gated at import time as well as at render
            // time. This prevents a bundle from silently requesting compositor data that
            // its manifest did not declare, even if the current device later rejects it.
            let required_capability = match texture.source.as_str() {
                "backdrop" => Some(EffectCapability::BackdropTexture),
                "history" => Some(EffectCapability::FrameHistory),
                source if source.starts_with("audio_spectrum:") => Some(EffectCapability::AudioSpectrum),
                source if source.starts_with("layer:") || source.starts_with("layer_masks:") => {
                    Some(EffectCapability::MultiLayerInput)
                }
                _ => None,
            };
            if let Some(layer_id) = texture.source.strip_prefix("audio_spectrum:") {
                if layer_id.is_empty() || !layer_id.bytes().all(|byte| byte.is_ascii_digit())
                    || layer_id.parse::<u64>().is_err()
                {
                    return Err(format!("effect {} texture {} has an invalid audio spectrum source {}", self.id, texture.id, texture.source));
                }
            }

            if let Some(capability) = required_capability {
                if !self.capabilities.contains(&capability) {
                    return Err(format!(
                        "effect {} texture {} source {} requires capability {:?}",
                        self.id, texture.id, texture.source, capability
                    ));
                }
                if texture.asset.is_some() {
                    return Err(format!(
                        "effect {} host texture {} cannot also reference an external asset",
                        self.id, texture.id
                    ));
                }
            }
        }

        let mut parameter_ids = HashSet::new();
        let mut parameter_labels = HashSet::new();
        let mut parameter_labels_en = HashSet::new();
        for parameter in &self.params {
            if !valid_identifier(&parameter.id) || !parameter_ids.insert(parameter.id.as_str()) {
                return Err(format!("effect {} has an invalid or duplicate parameter id {}", self.id, parameter.id));
            }
            if parameter.label.trim().is_empty() || !parameter_labels.insert(parameter.label.as_str()) {
                return Err(format!("effect {} has an empty or duplicate parameter label {}", self.id, parameter.label));
            }
            if let Some(label_en) = &parameter.label_en {
                if label_en.trim().is_empty() || !parameter_labels_en.insert(label_en.as_str()) {
                    return Err(format!("effect {} has an empty or duplicate English parameter label {}", self.id, label_en));
                }
            }
            if parameter.min.is_some_and(|value| !value.is_finite())
                || parameter.max.is_some_and(|value| !value.is_finite())
            {
                return Err(format!("effect {} parameter {} has a non-finite range", self.id, parameter.id));
            }
            if let (Some(min), Some(max)) = (parameter.min, parameter.max) {
                if min > max {
                    return Err(format!("effect {} parameter {} has an invalid range", self.id, parameter.id));
                }
            }
            if let Some(default) = parameter.default.as_ref().and_then(Value::as_f64) {
                if !default.is_finite()
                    || parameter.min.is_some_and(|min| default < min)
                    || parameter.max.is_some_and(|max| default > max)
                {
                    return Err(format!("effect {} parameter {} default is outside its range", self.id, parameter.id));
                }
            }
            if parameter.step.is_some_and(|step| !step.is_finite() || step <= 0.0) {
                return Err(format!("effect {} parameter {} has an invalid step", self.id, parameter.id));
            }
            if parameter.kind == EffectParameterKind::Choice {
                if parameter.options.is_empty() && parameter.choices.is_empty() && !parameter.dynamic_options {
                    return Err(format!("effect {} choice {} has no options", self.id, parameter.id));
                }
                if !parameter.choices.is_empty() {
                    let mut choice_values = HashSet::new();
                    for choice in &parameter.choices {
                        let key = choice.value.to_string();
                        if choice.label.trim().is_empty() || !choice_values.insert(key) {
                            return Err(format!("effect {} choice {} has an empty label or duplicate value", self.id, parameter.id));
                        }
                    }
                    if let Some(default) = &parameter.default {
                        if !parameter.choices.iter().any(|choice| &choice.value == default) {
                            return Err(format!("effect {} choice {} default is not one of its declared values", self.id, parameter.id));
                        }
                    }
                }
            }
        }

        let mut preset_ids = HashSet::new();
        for preset in &self.presets {
            if !valid_identifier(&preset.id) || preset.name.trim().is_empty() || !preset_ids.insert(preset.id.as_str()) {
                return Err(format!("effect {} has an invalid or duplicate preset {}", self.id, preset.id));
            }
            for parameter_id in preset.values.keys() {
                if !valid_identifier(parameter_id) {
                    return Err(format!("effect {} preset {} contains an invalid parameter key {}", self.id, preset.id, parameter_id));
                }
            }
        }

        match &self.runtime.renderer {
            EffectRenderer::Glsl { groups, .. } => {
                if groups.is_empty() || groups.len() > MAX_EFFECT_PASSES {
                    return Err(format!("effect {} must have 1..{} GLSL shader groups", self.id, MAX_EFFECT_PASSES));
                }
                let mut group_ids = HashSet::new();
                for group in groups {
                    if !valid_identifier(&group.id) || !group_ids.insert(group.id.as_str()) || group.passes.is_empty() {
                        return Err(format!("effect {} has an invalid or empty GLSL shader group {}", self.id, group.id));
                    }
                    if group.passes.len() > MAX_EFFECT_PASSES {
                        return Err(format!("effect {} shader group {} exceeds the pass limit", self.id, group.id));
                    }
                    let mut pass_ids = HashSet::new();
                    for (index, pass) in group.passes.iter().enumerate() {
                        if !valid_identifier(&pass.id) || !pass_ids.insert(pass.id.as_str()) {
                            return Err(format!("effect {} has an invalid or duplicate pass id {}", self.id, pass.id));
                        }
                        require_asset(&self.id, &pass.source, &self.assets, &[EffectAssetKind::FragmentShader])?;
                        if !pass.scale.is_finite() || !(0.00390625..=1.0).contains(&pass.scale) {
                            return Err(format!("effect {} pass {} has an unsafe resolution scale", self.id, pass.id));
                        }
                        if pass.target.is_some() {
                            if index + 1 == group.passes.len() {
                                return Err(format!("effect {} pass {} has an invalid or repeated target", self.id, pass.id));
                            }
                            let output_targets: Vec<&str> = pass.output_targets().collect();
                            if output_targets.is_empty() || output_targets.len() > MAX_EFFECT_COLOR_OUTPUTS {
                                return Err(format!("effect {} pass {} must declare 1..{} output targets", self.id, pass.id, MAX_EFFECT_COLOR_OUTPUTS));
                            }
                            let mut pass_targets = HashSet::new();
                            if output_targets.iter().any(|target| !valid_identifier(target) || !pass_targets.insert(*target)) {
                                return Err(format!("effect {} pass {} has an invalid or repeated target", self.id, pass.id));
                            }
                        } else if index + 1 != group.passes.len() {
                            return Err(format!("effect {} only the final pass in a shader group may omit a target", self.id));
                        }
                    }
                }
            }
            EffectRenderer::NativeStage { stage, handler } => {
                if stage != &self.stage || !valid_identifier(handler) {
                    return Err(format!("effect {} has an invalid native stage route", self.id));
                }
            }
            EffectRenderer::ControllerOnly => {}
        }

        if let EffectController::JavaScript { entry, api } = &self.runtime.controller {
            if api.trim().is_empty() {
                return Err(format!("effect {} has no JavaScript controller API version", self.id));
            }
            require_asset(&self.id, entry, &self.assets, &[EffectAssetKind::JavaScript])?;
            if !self.capabilities.contains(&EffectCapability::JavascriptVm) {
                return Err(format!("effect {} declares JavaScript without the JavaScript VM capability", self.id));
            }
        }
        Ok(())
    }
}

fn require_asset(
    effect_id: &str,
    path: &str,
    assets: &[EffectAsset],
    allowed: &[EffectAssetKind],
) -> Result<(), String> {
    if !safe_asset_path(path) {
        return Err(format!("effect {effect_id} references unsafe asset {path}"));
    }
    match assets.iter().find(|asset| asset.path == path) {
        Some(asset) if allowed.contains(&asset.kind) => Ok(()),
        Some(_) => Err(format!("effect {effect_id} references {path} with the wrong asset type")),
        None => Err(format!("effect {effect_id} references undeclared asset {path}")),
    }
}

fn valid_identifier(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 180
        && value.chars().all(|character| character.is_ascii_alphanumeric() || matches!(character, '.' | '_' | '-'))
}

fn safe_asset_path(value: &str) -> bool {
    if value.is_empty() || value.starts_with('/') || value.contains('\\') || value.contains('\0') || value.contains(':') {
        return false;
    }
    value.split('/').all(|segment| !segment.is_empty() && segment != "." && segment != "..")
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn valid_manifest() -> EffectBundleManifest {
        EffectBundleManifest {
            api: EFFECT_BUNDLE_API_VERSION,
            id: "org.ae.test.blur".to_string(),
            name: "测试模糊".to_string(),
            name_en: Some("Test Blur".to_string()),
            category: "blur".to_string(),
            stage: "image".to_string(),
            description: String::new(),
            description_en: None,
            runtime: EffectRuntimeSpec {
                renderer: EffectRenderer::Glsl {
                    dialect: ShaderDialect::GlslEs300,
                    compatibility: vec![ShaderCompatibility::Native],
                    groups: vec![EffectShaderGroup {
                        id: "default".to_string(),
                        passes: vec![EffectPass {
                            id: "main".to_string(),
                            source: "shaders/test.frag".to_string(),
                            target: None,
                            scale: 1.0,
                        skip_if_zero: None,
}],
                    }],
                },
                controller: EffectController::None,
            },
            capabilities: vec![EffectCapability::Gles30],
            params: vec![EffectParameter {
                id: "amount".to_string(),
                label: "强度".to_string(),
                label_en: Some("Amount".to_string()),
                source_tag: "slider".to_string(),
                kind: EffectParameterKind::Float,
                group: None,
                default: Some(json!(0.5)),
                source_default: None,
                warnings: vec![],
                min: Some(0.0),
                max: Some(1.0),
                step: Some(0.01),
                options: vec![],
                choices: vec![],
                dynamic_options: false,
                texture_source: None,
            }],
            textures: vec![],
            hints: vec![],
            assets: vec![EffectAsset {
                path: "shaders/test.frag".to_string(),
                kind: EffectAssetKind::FragmentShader,
            }],
            thumbnail: None,
            presets: vec![],
            license: EffectLicense {
                spdx: "MIT".to_string(),
                origin: "unit-test fixture".to_string(),
                source_url: None,
                notices: vec![],
            },
            review_flags: vec![],
        }
    }

    #[test]
    fn accepts_a_valid_glsl_manifest() {
        assert!(valid_manifest().validate().is_ok());
    }

    #[test]
    fn rejects_duplicate_parameter_ids_and_labels() {
        let mut manifest = valid_manifest();
        let mut duplicate = manifest.params[0].clone();
        duplicate.label = "另一個名称".to_string();
        manifest.params.push(duplicate);
        assert!(manifest.validate().is_err());

        let mut manifest = valid_manifest();
        let mut duplicate = manifest.params[0].clone();
        duplicate.id = "another_id".to_string();
        manifest.params.push(duplicate);
        assert!(manifest.validate().is_err());
    }

    #[test]
    fn requires_declared_capabilities_for_host_texture_sources() {
        let mut manifest = valid_manifest();
        manifest.textures.push(EffectTextureInput {
            id: "scene_backdrop".to_string(),
            source: "backdrop".to_string(),
            asset: None,
            scale: None,
            downsample: None,
        });
        assert!(manifest.validate().is_err());

        manifest.capabilities.push(EffectCapability::BackdropTexture);
        assert!(manifest.validate().is_ok());

        manifest.textures[0].source = "history".to_string();
        assert!(manifest.validate().is_err());
        manifest.capabilities.push(EffectCapability::FrameHistory);
        assert!(manifest.validate().is_ok());

        manifest.textures[0].source = "layer:42".to_string();
        assert!(manifest.validate().is_err());
        manifest.capabilities.push(EffectCapability::MultiLayerInput);
        assert!(manifest.validate().is_ok());

        for malformed in ["layer:", "layer:abc", "layer:-1", "layer_masks:12x", "layer:18446744073709551616"] {
            manifest.textures[0].source = malformed.to_string();
            assert!(manifest.validate().is_err(), "accepted malformed source {malformed}");
        }
        manifest.textures[0].source = "layer_masks:9001".to_string();
        assert!(manifest.validate().is_ok());

        manifest.textures[0].asset = Some("textures/input.png".to_string());
        manifest.assets.push(EffectAsset {
            path: "textures/input.png".to_string(),
            kind: EffectAssetKind::Texture,
        });
        assert!(manifest.validate().is_err());
    }

    #[test]
    fn rejects_path_traversal_and_unregistered_shader_assets() {
        let mut manifest = valid_manifest();
        manifest.assets[0].path = "shaders/../../outside.frag".to_string();
        assert!(manifest.validate().is_err());

        let mut manifest = valid_manifest();
        if let EffectRenderer::Glsl { groups, .. } = &mut manifest.runtime.renderer {
            groups[0].passes[0].source = "shaders/missing.frag".to_string();
        }
        assert!(manifest.validate().is_err());
    }

    #[test]
    fn validates_mult_pass_output_target_order() {
        let mut manifest = valid_manifest();
        manifest.assets.push(EffectAsset {
            path: "shaders/second.frag".to_string(),
            kind: EffectAssetKind::FragmentShader,
        });
        if let EffectRenderer::Glsl { groups, .. } = &mut manifest.runtime.renderer {
            groups[0].passes[0].target = Some("half_res".to_string());
            groups[0].passes.push(EffectPass {
                id: "composite".to_string(),
                source: "shaders/second.frag".to_string(),
                target: None,
                scale: 1.0,
            skip_if_zero: None,
});
        }
        assert!(manifest.validate().is_ok());

        if let EffectRenderer::Glsl { groups, .. } = &mut manifest.runtime.renderer {
            groups[0].passes[0].target = None;
        }
        assert!(manifest.validate().is_err());
    }

    #[test]
    fn validates_multiple_render_target_names_and_output_limits() {
        let mut manifest = valid_manifest();
        if let EffectRenderer::Glsl { groups, .. } = &mut manifest.runtime.renderer {
            groups[0].passes[0].target = Some("agN0,agN1".to_string());
            groups[0].passes.push(EffectPass {
                id: "finish".to_string(),
                source: "shaders/test.frag".to_string(),
                target: None,
                scale: 1.0,
            skip_if_zero: None,
});
        }
        assert!(manifest.validate().is_ok());
        let EffectRenderer::Glsl { groups, .. } = &manifest.runtime.renderer else {
            panic!("test manifest must be GLSL");
        };
        let pass = &groups[0].passes[0];
        assert!(pass.requires_multiple_render_targets());
        assert_eq!(pass.output_targets().collect::<Vec<_>>(), vec!["agN0", "agN1"]);

        if let EffectRenderer::Glsl { groups, .. } = &mut manifest.runtime.renderer {
            groups[0].passes[0].target = Some(
                (0..=MAX_EFFECT_COLOR_OUTPUTS)
                    .map(|index| format!("target{index}"))
                    .collect::<Vec<_>>()
                    .join(",")
            );
        }
        assert!(
            manifest.validate().unwrap_err().contains("must declare 1..8 output targets"),
            "an effect must not request more color attachments than the API limit"
        );

        if let EffectRenderer::Glsl { groups, .. } = &mut manifest.runtime.renderer {
            groups[0].passes[0].target = Some("agN0,agN0".to_string());
        }
        assert!(manifest.validate().is_err(), "duplicate MRT target names must be rejected");
    }

    #[test]
    fn preserves_repeated_target_names_between_sequential_passes() {
        let mut manifest = valid_manifest();
        manifest.assets.push(EffectAsset {
            path: "shaders/second.frag".to_string(),
            kind: EffectAssetKind::FragmentShader,
        });
        if let EffectRenderer::Glsl { groups, .. } = &mut manifest.runtime.renderer {
            groups[0].passes[0].target = Some("buffer0".to_string());
            groups[0].passes.push(EffectPass {
                id: "rewrite_buffer0".to_string(),
                source: "shaders/second.frag".to_string(),
                target: Some("buffer0".to_string()),
                scale: 1.0,
            skip_if_zero: None,
});
            groups[0].passes.push(EffectPass {
                id: "finish".to_string(),
                source: "shaders/second.frag".to_string(),
                target: None,
                scale: 1.0,
            skip_if_zero: None,
});
        }
        // Source formats may intentionally write the same named buffer more than once.
        // The API model preserves that information; the runtime host decides whether it
        // knows how to allocate/alias such a target chain.
        assert!(manifest.validate().is_ok());

        if let EffectRenderer::Glsl { groups, .. } = &mut manifest.runtime.renderer {
            groups[0].passes[0].target = Some("buffer0,buffer0".to_string());
        }
        assert!(manifest.validate().is_err(), "duplicate targets within one MRT pass are invalid");
    }

    #[test]
    fn accepts_the_77_pass_nova_chain_without_truncation() {
        let mut manifest = valid_manifest();
        if let EffectRenderer::Glsl { groups, .. } = &mut manifest.runtime.renderer {
            let mut passes = Vec::with_capacity(77);
            for index in 0..77 {
                let id = format!("pass_{index:02}");
                let target = if index == 76 { None } else { Some(format!("buffer_{index:02}")) };
                passes.push(EffectPass {
                    id,
                    source: "shaders/test.frag".to_string(),
                    target,
                    scale: 0.00390625,
                skip_if_zero: None,
});
            }
            groups[0].passes = passes;
        }
        assert!(manifest.validate().is_ok());
    }

    #[test]
    fn shader_dialect_json_tags_match_the_compact_api_v2_names() {
        for (encoded, expected) in [
            (r#""glsl_es100""#, ShaderDialect::GlslEs100),
            (r#""glsl_es300""#, ShaderDialect::GlslEs300),
            (r#""glsl_es310""#, ShaderDialect::GlslEs310),
        ] {
            let decoded = serde_json::from_str::<ShaderDialect>(encoded)
                .expect("the normalized dialect tag must deserialize");
            assert_eq!(decoded, expected, "unexpected dialect value for {encoded}");
        }
        assert!(
            serde_json::from_str::<ShaderDialect>(r#""glsl_es_300""#).is_err(),
            "the importer-only spelling must be normalized before Rust deserialization"
        );
    }

    #[test]
    fn javascript_controller_json_tag_uses_java_script_spelling() {
        let valid = serde_json::from_str::<EffectController>(
            r#"{"kind":"java_script","entry":"control.js","api":"alight_motion_v1"}"#,
        )
        .expect("the normalized controller tag must deserialize");
        assert_eq!(
            valid,
            EffectController::JavaScript {
                entry: "control.js".to_string(),
                api: "alight_motion_v1".to_string(),
            }
        );
        assert!(
            serde_json::from_str::<EffectController>(
                r#"{"kind":"javascript","entry":"control.js","api":"alight_motion_v1"}"#
            )
            .is_err(),
            "the importer spelling must be normalized before Rust deserialization"
        );
    }

    #[test]
    fn javascript_asset_json_tag_uses_java_script_spelling() {
        let valid = serde_json::from_str::<EffectAssetKind>(r#""java_script""#)
            .expect("the normalized asset tag must deserialize");
        assert_eq!(valid, EffectAssetKind::JavaScript);
        assert!(
            serde_json::from_str::<EffectAssetKind>(r#""javascript""#).is_err(),
            "the importer spelling must be normalized before Rust deserialization"
        );
    }

    #[test]
    fn round_trips_manifest_json_without_losing_runtime_metadata() {
        let mut manifest = valid_manifest();
        manifest.runtime.controller = EffectController::JavaScript {
            entry: "scripts/control.js".to_string(),
            api: "alight_motion_v1".to_string(),
        };
        manifest.assets.push(EffectAsset {
            path: "scripts/control.js".to_string(),
            kind: EffectAssetKind::JavaScript,
        });
        manifest.capabilities.push(EffectCapability::JavascriptVm);
        let encoded_result = serde_json::to_string(&manifest);
        assert!(encoded_result.is_ok(), "manifest serialization must succeed");
        let encoded = match encoded_result {
            Ok(value) => value,
            Err(_) => String::new(),
        };
        let decoded_result: Result<EffectBundleManifest, _> = serde_json::from_str(&encoded);
        assert!(decoded_result.is_ok(), "manifest deserialization must succeed");
        let decoded = match decoded_result {
            Ok(value) => value,
            Err(_) => manifest.clone(),
        };
        assert_eq!(decoded, manifest);
        assert!(decoded.validate().is_ok());
    }

    #[test]
    fn validates_javascript_controller_separately_from_shader_renderer() {
        let mut manifest = valid_manifest();
        manifest.assets.push(EffectAsset {
            path: "scripts/control.js".to_string(),
            kind: EffectAssetKind::JavaScript,
        });
        manifest.capabilities.push(EffectCapability::JavascriptVm);
        manifest.runtime.controller = EffectController::JavaScript {
            entry: "scripts/control.js".to_string(),
            api: "alight_motion_v1".to_string(),
        };
        assert!(manifest.validate().is_ok());
    }

    #[test]
    fn rejects_missing_javascript_runtime_capability() {
        let mut manifest = valid_manifest();
        manifest.assets.push(EffectAsset {
            path: "scripts/control.js".to_string(),
            kind: EffectAssetKind::JavaScript,
        });
        manifest.runtime.controller = EffectController::JavaScript {
            entry: "scripts/control.js".to_string(),
            api: "alight_motion_v1".to_string(),
        };
        assert!(manifest.validate().is_err());
    }

    #[test]
    fn routes_native_geometry_stages_without_fake_glsl_execution() {
        let mut manifest = valid_manifest();
        manifest.stage = "bccshatter".to_string();
        manifest.runtime.renderer = EffectRenderer::NativeStage {
            stage: "bccshatter".to_string(),
            handler: "bccshatter".to_string(),
        };
        assert!(manifest.validate().is_ok());
    }
    #[test]
    fn requires_audio_spectrum_capability_and_valid_layer_id() {
        let mut manifest = valid_manifest();
        manifest.textures.push(EffectTextureInput {
            id: "audio_input".to_string(),
            source: "audio_spectrum:42".to_string(),
            asset: None,
            scale: None,
            downsample: None,
        });
        assert!(manifest.validate().is_err());
        manifest.capabilities.push(EffectCapability::AudioSpectrum);
        assert!(manifest.validate().is_ok());
        for malformed in ["audio_spectrum:", "audio_spectrum:abc", "audio_spectrum:-1", "audio_spectrum:18446744073709551616"] {
            manifest.textures[0].source = malformed.to_string();
            assert!(manifest.validate().is_err(), "accepted malformed source {malformed}");
        }
    }

}
