//! Metadata-only Nova entries for the Android Effects & Presets browser.
//!
//! The supplied archive has unresolved per-file redistribution provenance. This module imports
//! only effect IDs, display names, categories and parameter metadata. It deliberately does not
//! embed or execute any supplied GLSL, JavaScript, texture, preview, or binary payload.
use std::sync::OnceLock;

use crate::plugin::{self, PluginManifest};

include!(concat!(env!("OUT_DIR"), "/nova_catalog_only_generated.rs"));

fn catalog_only_render(_ctx: &crate::EffectCtx, buf: crate::Buf) -> crate::Buf {
    // Metadata-only rows are blocked from Apply/drag by is_catalog_only().
    // This pass-through is only a defensive fallback for older project files.
    buf
}

/// Return Nova metadata rows once. Existing native IDs win; same display names do not collide,
/// because the catalog may legitimately contain distinct implementations sharing a name.
pub(super) fn catalog_only() -> Vec<&'static crate::EffectSpec> {
    static SPECS: OnceLock<Vec<&'static crate::EffectSpec>> = OnceLock::new();
    SPECS.get_or_init(|| {
        let existing_ids: std::collections::HashSet<String> =
            crate::registry().iter().map(|spec| spec.id.to_string()).collect();
        let mut specs = Vec::new();
        let mut invalid = 0usize;

        for manifest_json in NOVA_CATALOG_ONLY_MANIFESTS {
            let manifest = match serde_json::from_str::<PluginManifest>(manifest_json) {
                Ok(value) => value,
                Err(error) => {
                    invalid += 1;
                    log::warn!("Nova catalogue metadata could not be decoded: {error}");
                    continue;
                }
            };
            if let Err(error) = manifest.validate() {
                invalid += 1;
                log::warn!("Nova catalogue metadata {} failed validation: {error}", manifest.id);
                continue;
            }
            if existing_ids.contains(&manifest.id) {
                continue;
            }

            let id = manifest.id.clone();
            let spec: &'static crate::EffectSpec = Box::leak(Box::new(crate::EffectSpec {
                id: Box::leak(id.into_boxed_str()),
                name: Box::leak(manifest.name.clone().into_boxed_str()),
                category: Box::leak(manifest.category.clone().into_boxed_str()),
                params: manifest.params.iter().map(plugin::param_spec).collect(),
                render: catalog_only_render,
                gpu: false,
                float: true,
            }));
            specs.push(spec);
        }

        if invalid > 0 {
            log::warn!("Nova catalogue skipped {invalid} invalid metadata entries");
        }
        specs.sort_by(|a, b| a.category.cmp(b.category).then(a.name.cmp(b.name)));
        log::info!("Nova metadata catalogue: {} discoverable, apply disabled pending licensed renderers", specs.len());
        specs
    }).clone()
}

pub(super) fn is_catalog_only(id: &str) -> bool {
    catalog_only().iter().any(|spec| spec.id == id)
}

/// No executable Nova shaders are bundled. Retain the hook used by the shared registry.
pub(super) fn register_bundled() {}
