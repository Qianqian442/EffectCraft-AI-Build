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
enum TextureFilter {
    Default,
    Nearest,
    Linear,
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
    width: u32,
    height: u32,
    filter: TextureFilter,
    requires_float: bool,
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

/// Bound actual input and intermediate texture allocations, including fixed-size data buffers.
pub(super) fn nova_texture_allocation_is_safe(
    input_width: u32,
    input_height: u32,
    output_dimensions: &[(u32, u32)],
    bytes_per_pixel: u64,
) -> bool {
    const MAX_PASSES: usize = 8;
    const MAX_GPU_BYTES: u64 = 128 * 1024 * 1024;
    if input_width == 0 || input_height == 0 || output_dimensions.is_empty() || output_dimensions.len() > MAX_PASSES {
        return false;
    }
    let Some(input_bytes) = u64::from(input_width)
        .checked_mul(u64::from(input_height))
        .and_then(|pixels| pixels.checked_mul(bytes_per_pixel))
    else {
        return false;
    };
    let mut total = input_bytes;
    for (width, height) in output_dimensions {
        if *width == 0 || *height == 0 {
            return false;
        }
        let Some(bytes) = u64::from(*width)
            .checked_mul(u64::from(*height))
            .and_then(|pixels| pixels.checked_mul(bytes_per_pixel))
        else {
            return false;
        };
        let Some(next) = total.checked_add(bytes) else {
            return false;
        };
        total = next;
        if total > MAX_GPU_BYTES {
            return false;
        }
    }
    total <= MAX_GPU_BYTES
}

/// Bound the worst-case GLES multi-pass texture allocation before asking mobile drivers for FBOs.
/// Each render pass owns one output texture; the extra slot accounts for the input texture.
pub(super) fn nova_multipass_allocation_is_safe(
    width: u32,
    height: u32,
    pass_count: usize,
    bytes_per_pixel: u64,
) -> bool {
    const MAX_PASSES: usize = 8;
    const MAX_GPU_BYTES: u64 = 128 * 1024 * 1024;

    if pass_count <= 1 {
        return true;
    }
    if width == 0 || height == 0 || pass_count > MAX_PASSES {
        return false;
    }
    let Some(texture_count) = u64::try_from(pass_count).ok().and_then(|count| count.checked_add(1)) else {
        return false;
    };
    let Some(estimated_bytes) = u64::from(width)
        .checked_mul(u64::from(height))
        .and_then(|pixels| pixels.checked_mul(bytes_per_pixel))
        .and_then(|one_texture| one_texture.checked_mul(texture_count))
    else {
        return false;
    };
    estimated_bytes <= MAX_GPU_BYTES
}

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

/// Normalized visible-layer progress for source effects that animate over a clip's duration.
fn normalized_layer_progress(time: f64, range: Option<(f64, f64)>) -> f64 {
    let Some((start, end)) = range else {
        return 0.0;
    };
    let span = end - start;
    if !start.is_finite() || !end.is_finite() || !span.is_finite() || span.abs() <= 1e-9 || !time.is_finite() {
        return 0.0;
    }
    // Preserve in-point to out-point direction: a reversed clip has a negative span,
    // but progress still advances from 0 at the visible in-point to 1 at the out-point.
    let progress = ((time - start) / span).clamp(0.0, 1.0);
    if progress.is_finite() { progress } else { 0.0 }
}

fn layer_progress(ctx: &EffectCtx) -> f64 {
    normalized_layer_progress(
        ctx.time,
        ctx.env.host.and_then(|host| host.layer_time_range()),
    )
}

fn normalized_layer_duration(range: Option<(f64, f64)>) -> f64 {
    let Some((start, end)) = range else { return 0.0 };
    let span = end - start;
    if start.is_finite() && end.is_finite() && span.is_finite() {
        span.abs()
    } else {
        0.0
    }
}

fn layer_duration(ctx: &EffectCtx) -> f64 {
    normalized_layer_duration(ctx.env.host.and_then(|host| host.layer_time_range()))
}

/// Layer rectangle and origin normalized to the current input texture.
fn layer_buffer_geometry(
    layer_size: [f64; 2],
    offset: [f64; 2],
    scale: f64,
    width: u32,
    height: u32,
) -> ([f32; 2], [f32; 2]) {
    if width == 0 || height == 0 || !scale.is_finite() || scale <= 0.0 {
        return ([1.0, 1.0], [0.0, 0.0]);
    }
    let dimensions = [
        layer_size[0] * scale / f64::from(width),
        layer_size[1] * scale / f64::from(height),
    ];
    let origin = [
        offset[0] / f64::from(width),
        offset[1] / f64::from(height),
    ];
    if dimensions.iter().any(|v| !v.is_finite() || *v <= 0.0 || *v > 4.0)
        || origin.iter().any(|v| !v.is_finite() || v.abs() > 4.0)
    {
        return ([1.0, 1.0], [0.0, 0.0]);
    }
    (
        [dimensions[0] as f32, dimensions[1] as f32],
        [origin[0] as f32, origin[1] as f32],
    )
}

/// Convert the input-buffer layer rectangle to the source SDK's normalized center (Y-up).
pub(super) fn normalized_layer_center(layer_size: [f32; 2], layer_origin: [f32; 2]) -> [f32; 2] {
    [
        layer_origin[0] + layer_size[0] * 0.5,
        1.0 - (layer_origin[1] + layer_size[1] * 0.5),
    ]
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
    let progress = layer_progress(ctx);
    let layer_duration = layer_duration(ctx);
    // Buf.offset is the authoritative mapping from layer-space origin to the
    // current effect buffer; cover/rebase/padding operations update it together
    // with the pixel storage, including non-centered left/top growth.
    let (layer_size, layer_origin) =
        layer_buffer_geometry(ctx.layer_size, buf.offset, buf.scale, width, height);
    let result = {
        let mut frame = PluginFrame {
            width,
            height,
            pixels: &mut buf.img.data,
            scale: buf.scale,
        };
        gles::render(
            definition,
            &mut frame,
            &params,
            ctx.time,
            ctx.fps(),
            layer_duration,
            progress,
            layer_size,
            layer_origin,
        )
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
    fn multipass_allocations_are_bounded_for_mobile_gpu_memory() {
        // 1080p with two passes plus the input texture is within the float-FBO budget.
        assert!(nova_multipass_allocation_is_safe(1920, 1080, 2, 16));
        // 4K float FBO chains are rejected before allocating textures.
        assert!(!nova_multipass_allocation_is_safe(3840, 2160, 2, 16));
        // Very long chains are never admitted, even at thumbnail resolution.
        assert!(!nova_multipass_allocation_is_safe(320, 180, 9, 4));
        // Single-pass effects retain the existing allocation path.
        assert!(nova_multipass_allocation_is_safe(3840, 2160, 1, 16));
    }

    #[test]
    fn layer_geometry_uniforms_follow_real_buffer_offset_and_scale() {
        let (size, origin) = layer_buffer_geometry([100.0, 50.0], [20.0, 10.0], 1.0, 200, 100);
        assert_eq!(size, [0.5, 0.5]);
        assert_eq!(origin, [0.1, 0.1]);

        // Rebased/padded buffers move the layer origin with their pixel storage.
        let (padded_size, padded_origin) = layer_buffer_geometry([100.0, 50.0], [40.0, 30.0], 1.0, 220, 120);
        assert!((padded_size[0] - 100.0 / 220.0).abs() < 1e-6);
        assert!((padded_origin[0] - 40.0 / 220.0).abs() < 1e-6);
        assert!((padded_origin[1] - 30.0 / 120.0).abs() < 1e-6);

        // Preview scale is applied before normalizing the source layer rectangle.
        let (preview_size, preview_origin) = layer_buffer_geometry([200.0, 100.0], [10.0, 5.0], 0.5, 120, 70);
        assert!((preview_size[0] - 100.0 / 120.0).abs() < 1e-6);
        assert!((preview_size[1] - 50.0 / 70.0).abs() < 1e-6);
        assert!((preview_origin[0] - 10.0 / 120.0).abs() < 1e-6);
    }

    #[test]
    fn normalized_layer_center_uses_buffer_offset_and_source_y_up_convention() {
        let center = normalized_layer_center([0.5, 0.4], [0.2, 0.25]);
        assert!((center[0] - 0.45).abs() < 1e-6);
        assert!((center[1] - 0.55).abs() < 1e-6);

        // A padded buffer shifts the source-space center without changing the layer size.
        let padded_center = normalized_layer_center([0.5, 0.4], [0.3, 0.1]);
        assert!((padded_center[0] - 0.55).abs() < 1e-6);
        assert!((padded_center[1] - 0.7).abs() < 1e-6);
    }

    #[test]
    fn layer_geometry_uniforms_fail_safe_for_invalid_dimensions() {
        let (size, origin) = layer_buffer_geometry([100.0, 50.0], [0.0, 0.0], f64::NAN, 200, 100);
        assert_eq!(size, [1.0, 1.0]);
        assert_eq!(origin, [0.0, 0.0]);
        let (size, origin) = layer_buffer_geometry([f64::INFINITY, 50.0], [0.0, 0.0], 1.0, 200, 100);
        assert_eq!(size, [1.0, 1.0]);
        assert_eq!(origin, [0.0, 0.0]);
    }

    #[test]
    fn normalized_layer_duration_uses_visible_span_and_reverse_stretch() {
        assert_eq!(normalized_layer_duration(Some((2.0, 6.0))), 4.0);
        assert_eq!(normalized_layer_duration(Some((6.0, 2.0))), 4.0);
        assert_eq!(normalized_layer_duration(None), 0.0);
        assert_eq!(normalized_layer_duration(Some((2.0, 2.0))), 0.0);
        assert_eq!(normalized_layer_duration(Some((f64::NAN, 5.0))), 0.0);
        assert_eq!(normalized_layer_duration(Some((f64::MAX, -f64::MAX))), 0.0);
    }

    #[test]
    fn normalized_layer_progress_uses_visible_trimmed_interval() {
        let range = Some((2.0, 6.0));
        assert_eq!(normalized_layer_progress(2.0, range), 0.0);
        assert!((normalized_layer_progress(4.0, range) - 0.5).abs() < 1e-9);
        assert_eq!(normalized_layer_progress(6.0, range), 1.0);
        assert_eq!(normalized_layer_progress(1.0, range), 0.0);
        assert_eq!(normalized_layer_progress(7.0, range), 1.0);
    }

    #[test]
    fn normalized_layer_progress_follows_reverse_stretched_layer_direction() {
        let range = Some((6.0, 2.0));
        assert_eq!(normalized_layer_progress(6.0, range), 0.0);
        assert!((normalized_layer_progress(4.0, range) - 0.5).abs() < 1e-9);
        assert_eq!(normalized_layer_progress(2.0, range), 1.0);
        assert_eq!(normalized_layer_progress(7.0, range), 0.0);
        assert_eq!(normalized_layer_progress(1.0, range), 1.0);
    }

    #[test]
    fn normalized_layer_progress_is_safe_without_reliable_timing() {
        assert_eq!(normalized_layer_progress(3.0, None), 0.0);
        assert_eq!(normalized_layer_progress(3.0, Some((2.0, 2.0))), 0.0);
        assert_eq!(normalized_layer_progress(f64::NAN, Some((0.0, 5.0))), 0.0);
        assert_eq!(normalized_layer_progress(3.0, Some((f64::NAN, 5.0))), 0.0);
    }

    #[test]
    fn fixed_and_scaled_texture_allocations_are_bounded_by_actual_dimensions() {
        assert!(nova_texture_allocation_is_safe(1920, 1080, &[(64, 65), (960, 540)], 4));
        assert!(!nova_texture_allocation_is_safe(4096, 4096, &[(4096, 4096); 8], 16));
        assert!(!nova_texture_allocation_is_safe(1920, 1080, &[(0, 64)], 4));
        assert!(!nova_texture_allocation_is_safe(1920, 1080, &[(64, 64); 9], 4));
    }

    #[test]
    fn alpha_from_max_is_registered_as_a_runnable_gles_effect() {
        assert!(NOVA_DEFINITIONS.len() >= 616);
        assert_eq!(NOVA_RENDERERS.len(), NOVA_DEFINITIONS.len());
        assert_eq!(runnable_manifests().len(), NOVA_DEFINITIONS.len());
        assert_eq!(runnable().len(), NOVA_DEFINITIONS.len());
        assert!(
            NOVA_DEFINITIONS.iter().filter(|definition| definition.passes.len() > 1).count() >= 33,
            "the structural multipass adapter must preserve the original 33-effect baseline",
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
