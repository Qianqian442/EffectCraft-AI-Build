//! Nova effect runtime and metadata-only discovery catalogue for Android.
use std::sync::OnceLock;

use crate::{
    Buf, EffectCtx, EffectSpec, RenderFn,
    plugin::{self, PluginFrame, PluginManifest, PluginParams},
};

#[cfg(target_os = "android")]
mod gles;

#[derive(Clone, Copy)]
enum TextureSource {
    Buffer,
}

#[derive(Clone, Copy)]
#[allow(dead_code)]
enum UniformKind {
    Float,
    Int,
    Bool,
    Vec2,
    Vec3,
    Vec4,
    Mat4,
    Sampler2D,
}

struct PassSpec {
    scale: f32,
    targets: &'static [&'static str],
    skip_if_zero: &'static [&'static str],
    skip_if_equal: &'static [&'static str],
    skip_if_different: &'static [&'static str],
}

struct TextureSpec {
    name: &'static str,
    source: TextureSource,
    scale: f32,
}

struct UniformBinding {
    name: &'static str,
    kind: UniformKind,
    texture_source: Option<TextureSource>,
    params: &'static [&'static str],
}

pub(super) struct NovaDefinition {
    shader: &'static str,
    passes: &'static [PassSpec],
    textures: &'static [TextureSpec],
    uniforms: &'static [UniformBinding],
}

include!(concat!(env!("OUT_DIR"), "/nova_effects_generated.rs"));
include!(concat!(env!("OUT_DIR"), "/nova_catalog_only_generated.rs"));

fn leak(value: String) -> &'static str {
    Box::leak(value.into_boxed_str())
}

fn runnable_manifests() -> &'static Vec<PluginManifest> {
    static MANIFESTS: OnceLock<Vec<PluginManifest>> = OnceLock::new();
    MANIFESTS.get_or_init(|| {
        let mut manifests = Vec::with_capacity(NOVA_RUNNABLE_MANIFESTS.len());
        for raw in NOVA_RUNNABLE_MANIFESTS {
            match serde_json::from_str::<PluginManifest>(raw) {
                Ok(manifest) => {
                    if let Err(error) = manifest.validate() {
                        log::warn!("Nova runnable manifest {} failed validation: {error}", manifest.id);
                    } else {
                        manifests.push(manifest);
                    }
                }
                Err(error) => log::warn!("Nova runnable manifest could not be decoded: {error}"),
            }
        }
        manifests
    })
}

/// Native GLES-backed Nova effects. Each definition has a dedicated render trampoline.
pub(super) fn runnable() -> &'static [EffectSpec] {
    static SPECS: OnceLock<Vec<EffectSpec>> = OnceLock::new();
    SPECS.get_or_init(|| {
        let manifests = runnable_manifests();
        let existing_ids: std::collections::HashSet<String> = crate::registry()
            .iter()
            .map(|spec| spec.id.to_string())
            .chain(plugin::plugins().iter().map(|spec| spec.id.to_string()))
            .collect();
        let mut specs = Vec::with_capacity(manifests.len());
        for (index, manifest) in manifests.iter().enumerate() {
            if index >= NOVA_DEFINITIONS.len() || index >= NOVA_RENDERERS.len() {
                log::warn!("Nova runnable definition/trampoline count mismatch at index {index}");
                continue;
            }
            if existing_ids.contains(&manifest.id) {
                continue;
            }
            specs.push(EffectSpec {
                id: leak(manifest.id.clone()),
                name: leak(manifest.name.clone()),
                category: leak(manifest.category.clone()),
                params: manifest.params.iter().map(plugin::param_spec).collect(),
                render: NOVA_RENDERERS[index],
                gpu: true,
                float: false,
            });
        }
        specs.sort_by(|a, b| a.category.cmp(b.category).then(a.name.cmp(b.name)));
        log::info!("Nova GLES runtime: {} native shader effects wired", specs.len());
        specs
    }).as_slice()
}

fn render_definition(index: usize, ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let (Some(definition), Some(manifest)) =
        (NOVA_DEFINITIONS.get(index), runnable_manifests().get(index))
    else {
        log::warn!("Nova render trampoline index {index} is out of range");
        return buf;
    };
    let flat = plugin::flatten(manifest, ctx, &buf);
    let params = PluginParams { manifest, flat: &flat };
    let original = buf.img.data.clone();
    let width = buf.img.width;
    let height = buf.img.height;
    let result = {
        let mut frame = PluginFrame {
            width,
            height,
            pixels: &mut buf.img.data,
            scale: buf.scale,
        };
        gles::render(definition, &mut frame, &params, ctx.time, ctx.fps())
    };
    if let Err(error) = result {
        buf.img.data = original;
        log::warn!("Nova GLES effect {} failed: {error}", manifest.id);
    }
    buf
}

fn catalog_only_render(_ctx: &EffectCtx, buf: Buf) -> Buf {
    // Metadata-only rows remain blocked from Apply/drag by is_catalog_only().
    buf
}

/// Return Nova metadata rows which do not yet have a validated native renderer.
pub(super) fn catalog_only() -> &'static [EffectSpec] {
    static SPECS: OnceLock<Vec<EffectSpec>> = OnceLock::new();
    SPECS.get_or_init(|| {
        let runnable_ids: std::collections::HashSet<&str> =
            runnable().iter().map(|spec| spec.id).collect();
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
            if runnable_ids.contains(manifest.id.as_str()) {
                continue;
            }

            specs.push(EffectSpec {
                id: leak(manifest.id.clone()),
                name: leak(manifest.name.clone()),
                category: leak(manifest.category.clone()),
                params: manifest.params.iter().map(plugin::param_spec).collect(),
                render: catalog_only_render,
                gpu: false,
                float: false,
            });
        }

        if invalid > 0 {
            log::warn!("Nova catalogue skipped {invalid} invalid metadata entries");
        }
        specs.sort_by(|a, b| a.category.cmp(b.category).then(a.name.cmp(b.name)));
        log::info!(
            "Nova metadata catalogue: {} discoverable, apply disabled pending renderers",
            specs.len()
        );
        specs
    }).as_slice()
}

pub(super) fn is_catalog_only(id: &str) -> bool {
    catalog_only().iter().any(|spec| spec.id == id)
}

pub(super) fn register_bundled() {
    let _ = runnable();
    let _ = catalog_only();
}


#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn alpha_from_max_is_registered_as_a_runnable_gles_effect() {
        assert!(NOVA_DEFINITIONS.len() >= 616);
        assert_eq!(NOVA_RENDERERS.len(), NOVA_DEFINITIONS.len());
        assert_eq!(runnable_manifests().len(), NOVA_DEFINITIONS.len());
        assert_eq!(runnable().len(), NOVA_DEFINITIONS.len());
        assert_eq!(
            NOVA_DEFINITIONS.iter().filter(|definition| definition.passes.len() > 1).count(),
            33,
            "the pinned multipass subset must preserve each intermediate and final pass",
        );
        for expected in [
            "Alpha from Max Color",
            "Alpha Add",
            "Gaussian Blur",
            "Box Blur (Blurrr)",
            "Deep Bloom (Ultra Motion)",
            "Classic Glow (Ultra Motion)",
            "Unsharp Mask (VEGAS)",
        ] {
            assert!(runnable().iter().any(|spec| spec.name.contains(expected)), "missing runnable effect: {expected}");
        }
    }
}
