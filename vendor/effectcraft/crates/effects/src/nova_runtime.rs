//! Embedded Nova GLSL effects. Definitions are generated from the source archive at Android build time.
use std::collections::HashSet;
use std::sync::{Arc, OnceLock};

use crate::plugin::{self, EffectPlugin, PluginFrame, PluginManifest, PluginParams};

#[derive(Clone, Copy)]
pub(super) enum UniformKind {
    Float,
    Int,
    Bool,
    Vec2,
    Vec3,
    Vec4,
    Mat4,
    Sampler2D,
}

#[derive(Clone, Copy)]
pub(super) enum TextureSource {
    Content,
    Buffer,
}

pub(super) struct UniformBinding {
    pub name: &'static str,
    pub kind: UniformKind,
    pub params: &'static [&'static str],
    pub texture_source: Option<TextureSource>,
}

pub(super) struct TextureBinding {
    pub name: &'static str,
    pub source: TextureSource,
    pub scale: f32,
}

pub(super) struct PassSpec {
    pub targets: &'static [&'static str],
    pub scale: f32,
    pub skip_if_zero: &'static [&'static str],
    pub skip_if_equal: &'static [&'static str],
    pub skip_if_different: &'static [&'static str],
}

pub(super) struct NovaDefinition {
    pub manifest_json: &'static str,
    pub shader: &'static str,
    pub uniforms: &'static [UniformBinding],
    pub textures: &'static [TextureBinding],
    pub passes: &'static [PassSpec],
}

include!(concat!(env!("OUT_DIR"), "/nova_effects_generated.rs"));

struct NovaGlslPlugin {
    manifest: PluginManifest,
    definition: &'static NovaDefinition,
}

impl EffectPlugin for NovaGlslPlugin {
    fn manifest(&self) -> &PluginManifest {
        &self.manifest
    }

    fn render(
        &self,
        frame: &mut PluginFrame,
        params: &PluginParams,
        time: f64,
    ) -> Result<(), String> {
        gles::render(self.definition, frame, params, time)
    }

    fn source(&self) -> String {
        "Nova GLSL ES 3.00 bundled effect".to_string()
    }
}

fn normalize_name(value: &str) -> String {
    value
        .chars()
        .flat_map(char::to_lowercase)
        .filter(|character| character.is_alphanumeric())
        .collect()
}

/// Register embedded definitions exactly once. An existing effect with the same stable ID or
/// normalized display name wins; this keeps the previous 197 connected effects intact.
pub(super) fn register_bundled() {
    static REGISTERED: OnceLock<()> = OnceLock::new();
    REGISTERED.get_or_init(|| {
        let mut existing_ids = HashSet::new();
        let mut existing_names = HashSet::new();

        for spec in crate::registry() {
            existing_ids.insert(spec.id.to_string());
            existing_names.insert(normalize_name(spec.name));
        }
        for spec in plugin::plugins() {
            existing_ids.insert(spec.id.to_string());
            existing_names.insert(normalize_name(spec.name));
        }

        let mut added = 0usize;
        let mut reused = 0usize;
        let mut failed = 0usize;

        for definition in NOVA_DEFINITIONS {
            let manifest = match serde_json::from_str::<PluginManifest>(definition.manifest_json) {
                Ok(value) => value,
                Err(error) => {
                    failed += 1;
                    log::warn!("Nova effect manifest could not be decoded: {error}");
                    continue;
                }
            };
            let normalized = normalize_name(&manifest.name);
            if existing_ids.contains(&manifest.id) || existing_names.contains(&normalized) {
                reused += 1;
                continue;
            }

            let id = manifest.id.clone();
            let plugin = Arc::new(NovaGlslPlugin { manifest, definition });
            match plugin::register_plugin(plugin) {
                Ok(spec) => {
                    existing_ids.insert(id);
                    existing_names.insert(normalize_name(spec.name));
                    added += 1;
                }
                Err(error) => {
                    failed += 1;
                    log::warn!("Nova effect {} was not registered: {error}", id);
                }
            }
        }

        log::info!(
            "Nova GLSL bundle: {} registered, {} reused from existing effects, {} skipped/failed",
            added,
            reused,
            failed
        );
    });
}

mod gles;
