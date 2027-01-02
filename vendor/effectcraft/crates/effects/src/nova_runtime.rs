//! Nova effect runtime and metadata-only discovery catalogue for Android.
// [reuse-runtime-artifacts] Reuse verified Box64, Box86, FEXCore, QEMU and AEX runtime artifacts from run 52939311910.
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
    Image(&'static [u8]),
}

/// Actual composition mapping for source effects that operate in screen space.
/// The matrix is column-major for GLES and maps current input-buffer UV to composition UV.
#[derive(Clone, Copy)]
pub(super) struct ScreenGeometry {
    pub transform: [f32; 9],
    pub composition_size: [f32; 2],
    pub layer_center_buffer: [f32; 2],
    /// Animated anchor / location in composition pixels and normalized Y-up coordinates.
    pub layer_location_pixels: Option<[f32; 2]>,
    pub layer_location_norm: Option<[f32; 2]>,
    pub layer_size_pixels: [f32; 2],
    pub layer_size_norm: [f32; 2],
    /// Composition-pixel displacement of the anchor over one composition frame (Y down).
    pub layer_velocity: Option<[f32; 2]>,
    pub input_expansion: [f32; 2],
    pub input_upright: bool,
    /// Current animated glyph bounds normalized to this input buffer: left, top, width, height.
    pub text_box_norm: Option<[f32; 4]>,
    pub text_size: Option<f32>,
    /// Whether the composition has an active camera layer; None means the host could not confirm.
    pub active_camera_layer: Option<bool>,
}

#[derive(Clone, Copy, Debug, Eq, Hash, PartialEq)]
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
    Mat3,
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

/// Return one initial RGBA32F input texture per distinct Buffer sampler filter.
///
/// GLES texture filtering is object state, not per-uniform state. Before a
/// named buffer is first written, its source is the current input frame; two
/// sampler names with different filters therefore need distinct texture IDs.
pub(super) fn nova_initial_buffer_filters(
    definition: &NovaDefinition,
    input_filter: TextureFilter,
) -> Vec<TextureFilter> {
    let mut filters = vec![input_filter];
    for texture in definition.textures.iter()
        .filter(|texture| matches!(texture.source, TextureSource::Buffer))
    {
        if !filters.contains(&texture.filter) {
            filters.push(texture.filter);
        }
    }
    filters
}

/// High precision is a framebuffer requirement only when a declared pass
/// writes a high-precision Buffer target. The input image is already RGBA32F.
pub(super) fn nova_requires_float_fbo(definition: &NovaDefinition) -> bool {
    definition.passes.iter()
        .flat_map(|pass| pass.targets.iter())
        .any(|target| definition.textures.iter().any(|texture| {
            texture.name == *target
                && texture.requires_float
                && matches!(texture.source, TextureSource::Buffer)
        }))
}

/// Evaluate the source archive's per-pass conditional execution rules.
pub(super) fn nova_pass_should_skip(pass: &PassSpec, params: &PluginParams) -> bool {
    if pass.skip_if_zero.iter().any(|id| params.f(id).abs() <= 1e-12) {
        return true;
    }
    if pass.skip_if_equal.len() >= 2 {
        let first = params.f(pass.skip_if_equal[0]);
        if pass.skip_if_equal.iter().skip(1).all(|id| (params.f(id) - first).abs() <= 1e-9) {
            return true;
        }
    }
    if pass.skip_if_different.len() >= 2 {
        let first = params.f(pass.skip_if_different[0]);
        if pass.skip_if_different.iter().skip(1).any(|id| (params.f(id) - first).abs() > 1e-9) {
            return true;
        }
    }
    false
}

/// Bound actual input and intermediate texture allocations, including fixed-size data buffers.
pub(super) fn nova_texture_allocation_is_safe(
    input_width: u32,
    input_height: u32,
    output_dimensions: &[(u32, u32)],
    image_dimensions: &[(u32, u32)],
    input_texture_count: usize,
    input_bytes_per_pixel: u64,
    output_bytes_per_pixel: u64,
) -> bool {
    const MAX_PASSES: usize = 16;
    const MAX_GPU_BYTES: u64 = 128 * 1024 * 1024;
    if input_width == 0 || input_height == 0
        || input_texture_count == 0
        || input_bytes_per_pixel == 0 || output_bytes_per_pixel == 0
        || output_dimensions.is_empty() || output_dimensions.len() > MAX_PASSES {
        return false;
    }
    let Some(input_bytes) = u64::from(input_width)
        .checked_mul(u64::from(input_height))
        .and_then(|pixels| pixels.checked_mul(input_bytes_per_pixel))
    else {
        return false;
    };
    let Some(input_texture_count) = u64::try_from(input_texture_count).ok() else {
        return false;
    };
    let Some(mut total) = input_bytes.checked_mul(input_texture_count) else {
        return false;
    };
    if total > MAX_GPU_BYTES {
        return false;
    }
    for (width, height) in output_dimensions {
        if *width == 0 || *height == 0 {
            return false;
        }
        let Some(bytes) = u64::from(*width)
            .checked_mul(u64::from(*height))
            .and_then(|pixels| pixels.checked_mul(output_bytes_per_pixel))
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
    for (width, height) in image_dimensions {
        if *width == 0 || *height == 0 || *width > 2048 || *height > 2048
            || u64::from(*width) * u64::from(*height) > 4 * 1024 * 1024 {
            return false;
        }
        let Some(bytes) = u64::from(*width)
            .checked_mul(u64::from(*height))
            .and_then(|pixels| pixels.checked_mul(4))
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
    const MAX_PASSES: usize = 16;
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

fn multiply_mat3(a: [[f64; 3]; 3], b: [[f64; 3]; 3]) -> [[f64; 3]; 3] {
    std::array::from_fn(|row| {
        std::array::from_fn(|column| {
            (0..3).map(|k| a[row][k] * b[k][column]).sum()
        })
    })
}

fn transform_point_mat3(m: [[f64; 3]; 3], p: [f64; 2]) -> Option<[f64; 2]> {
    let x = m[0][0] * p[0] + m[0][1] * p[1] + m[0][2];
    let y = m[1][0] * p[0] + m[1][1] * p[1] + m[1][2];
    let w = m[2][0] * p[0] + m[2][1] * p[1] + m[2][2];
    if !x.is_finite() || !y.is_finite() || !w.is_finite() || w.abs() <= 1e-9 {
        return None;
    }
    let result = [x / w, y / w];
    result.iter().all(|v| v.is_finite()).then_some(result)
}

/// Build the real buffer-UV → composition-UV mapping from the renderer's effect-space
/// transform. Missing dimensions, non-finite transforms, or a singular projective center
/// reject the adapter instead of silently substituting an identity camera.
fn screen_geometry(
    layer_to_screen: Option<[[f64; 3]; 3]>,
    composition_size: Option<[u32; 2]>,
    layer_size: [f64; 2],
    offset: [f64; 2],
    scale: f64,
    buffer_size: [u32; 2],
) -> Option<ScreenGeometry> {
    screen_geometry_with_motion(
        layer_to_screen, composition_size, layer_size, offset, scale, buffer_size, None, None, None,
    )
}

fn text_metrics_in_buffer(
    bounds: [f64; 4],
    font_size: f64,
    offset: [f64; 2],
    scale: f64,
    buffer_size: [u32; 2],
) -> Option<([f32; 4], f32)> {
    let [width, height] = buffer_size;
    let [left, top, right, bottom] = bounds;
    if width == 0 || height == 0 || !scale.is_finite() || scale <= 0.0
        || !font_size.is_finite() || font_size <= 0.0
        || bounds.iter().chain(offset.iter()).any(|v| !v.is_finite())
        || right <= left || bottom <= top
    {
        return None;
    }
    let box_norm = [
        (left * scale + offset[0]) / f64::from(width),
        (top * scale + offset[1]) / f64::from(height),
        (right - left) * scale / f64::from(width),
        (bottom - top) * scale / f64::from(height),
    ];
    let size = font_size * scale;
    if box_norm.iter().any(|v| !v.is_finite() || v.abs() > 64.0)
        || box_norm[2] <= 0.0 || box_norm[3] <= 0.0
        || !size.is_finite() || size <= 0.0 || size > 65536.0
    {
        return None;
    }
    let out = box_norm.map(|v| v as f32);
    let scaled_size = size as f32;
    (out.iter().all(|v| v.is_finite()) && scaled_size.is_finite())
        .then_some((out, scaled_size))
}

fn screen_geometry_with_motion(
    layer_to_screen: Option<[[f64; 3]; 3]>,
    composition_size: Option<[u32; 2]>,
    layer_size: [f64; 2],
    offset: [f64; 2],
    scale: f64,
    buffer_size: [u32; 2],
    layer_location: Option<[f64; 2]>,
    layer_velocity: Option<[f64; 2]>,
    active_camera_layer: Option<bool>,
) -> Option<ScreenGeometry> {
    let transform = layer_to_screen?;
    let comp = composition_size?;
    let [width, height] = buffer_size;
    let [comp_width, comp_height] = comp;
    if width == 0 || height == 0 || comp_width == 0 || comp_height == 0
        || !scale.is_finite() || scale <= 0.0
        || layer_size.iter().chain(offset.iter()).any(|v| !v.is_finite())
        || layer_size.iter().any(|v| *v <= 0.0)
        || transform.iter().flatten().any(|v| !v.is_finite())
    {
        return None;
    }

    // Buffer UV → effect-space pixels, accounting for padded/rebased input buffers.
    let buffer_to_effect = [
        [f64::from(width) / scale, 0.0, -offset[0] / scale],
        [0.0, f64::from(height) / scale, -offset[1] / scale],
        [0.0, 0.0, 1.0],
    ];
    // Composition pixels → normalized composition UV.
    let comp_to_uv = [
        [1.0 / f64::from(comp_width), 0.0, 0.0],
        [0.0, 1.0 / f64::from(comp_height), 0.0],
        [0.0, 0.0, 1.0],
    ];
    let uv_matrix = multiply_mat3(comp_to_uv, multiply_mat3(transform, buffer_to_effect));
    if uv_matrix.iter().flatten().any(|v| !v.is_finite()) {
        return None;
    }

    let layer_center_buffer = [
        (offset[0] + layer_size[0] * scale * 0.5) / f64::from(width),
        (offset[1] + layer_size[1] * scale * 0.5) / f64::from(height),
    ];
    let center_screen = transform_point_mat3(uv_matrix, layer_center_buffer)?;
    // Measure the actual input-buffer footprint after the effect-to-composition
    // transform. A source rectangle's size cannot reveal an upstream Tiles expansion.
    let corners = [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]];
    let mut min_screen = [f64::INFINITY; 2];
    let mut max_screen = [f64::NEG_INFINITY; 2];
    for corner in corners {
        let point = transform_point_mat3(uv_matrix, corner)?;
        for axis in 0..2 {
            min_screen[axis] = min_screen[axis].min(point[axis]);
            max_screen[axis] = max_screen[axis].max(point[axis]);
        }
    }
    let input_expansion = [
        max_screen[0] - min_screen[0],
        max_screen[1] - min_screen[1],
    ];
    if layer_center_buffer.iter().chain(input_expansion.iter()).any(|v| !v.is_finite())
        || input_expansion.iter().any(|v| *v <= 0.0 || *v > 64.0)
        || center_screen.iter().any(|v| !v.is_finite() || *v < -64.0 || *v > 64.0)
    {
        return None;
    }

    // A unit mapping means the input is already aligned with the composition frame.
    let identity = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]];
    let input_upright = uv_matrix.iter().flatten().zip(identity.iter().flatten())
        .all(|(actual, expected)| (actual - expected).abs() <= 1e-6);

    // GLES consumes matrices in column-major order; keep the math above row-major.
    let gl_matrix = [
        uv_matrix[0][0] as f32, uv_matrix[1][0] as f32, uv_matrix[2][0] as f32,
        uv_matrix[0][1] as f32, uv_matrix[1][1] as f32, uv_matrix[2][1] as f32,
        uv_matrix[0][2] as f32, uv_matrix[1][2] as f32, uv_matrix[2][2] as f32,
    ];
    if gl_matrix.iter().any(|v| !v.is_finite()) {
        return None;
    }
    Some(ScreenGeometry {
        transform: gl_matrix,
        composition_size: [comp_width as f32, comp_height as f32],
        layer_center_buffer: [layer_center_buffer[0] as f32, layer_center_buffer[1] as f32],
        layer_location_pixels: layer_location.map(|p| [p[0] as f32, (f64::from(comp_height) - p[1]) as f32]),
        layer_location_norm: layer_location.map(|p| [
            p[0] / f64::from(comp_width),
            1.0 - p[1] / f64::from(comp_height),
        ].map(|v| v as f32)),
        layer_size_pixels: [layer_size[0] as f32, layer_size[1] as f32],
        layer_size_norm: [
            (layer_size[0] / f64::from(comp_width)) as f32,
            (layer_size[1] / f64::from(comp_height)) as f32,
        ],
        layer_velocity: layer_velocity.map(|v| [v[0] as f32, v[1] as f32]),
        input_expansion: [input_expansion[0] as f32, input_expansion[1] as f32],
        input_upright,
        text_box_norm: None,
        text_size: None,
        active_camera_layer,
    })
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
    let needs_vox_camera = definition.uniforms.iter().any(|binding| binding.name == "acCamera3D");
    let needs_markr_text = definition.uniforms.iter().any(|binding| matches!(
        binding.name, "acCaixaDoTexto" | "acTamanhoDoTexto"
    ));
    let screen_geometry = ctx.env.host.and_then(|host| {
        let active_camera_layer = if needs_vox_camera {
            host.comp_scene().map(|scene| scene.camera_layer)
        } else {
            None
        };
        let mut geometry = screen_geometry_with_motion(
            host.layer_to_screen(),
            host.comp_size(),
            ctx.layer_size,
            buf.offset,
            buf.scale,
            [width, height],
            host.layer_location(),
            host.layer_velocity(),
            active_camera_layer,
        );
        if needs_markr_text {
            if let (Some(g), Some((bounds, font_size))) = (geometry.as_mut(), host.text_metrics()) {
                if let Some((box_norm, size)) =
                    text_metrics_in_buffer(bounds, font_size, buf.offset, buf.scale, [width, height])
                {
                    g.text_box_norm = Some(box_norm);
                    g.text_size = Some(size);
                }
            }
        }
        geometry
    });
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
            screen_geometry,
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
        // Sixteen-pass chains are admitted only under the explicit small-frame memory cap.
        assert!(nova_multipass_allocation_is_safe(320, 180, 16, 4));
        // Seventeen-pass chains remain blocked even at thumbnail resolution.
        assert!(!nova_multipass_allocation_is_safe(320, 180, 17, 4));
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
    fn screen_geometry_maps_buffer_uv_through_the_real_effect_transform() {
        let geometry = screen_geometry(
            Some([[1.0, 0.0, 10.0], [0.0, 1.0, 20.0], [0.0, 0.0, 1.0]]),
            Some([100, 100]),
            [100.0, 100.0],
            [50.0, 50.0],
            1.0,
            [200, 200],
        ).expect("valid host transform");
        assert!((geometry.layer_center_buffer[0] - 0.5).abs() < 1e-6);
        assert!((geometry.layer_center_buffer[1] - 0.5).abs() < 1e-6);
        let location_norm = geometry.layer_location_norm.expect("valid host location");
        assert!((location_norm[0] - 0.6).abs() < 1e-6);
        assert!((location_norm[1] - 0.3).abs() < 1e-6);
        assert_eq!(geometry.composition_size, [100.0, 100.0]);
        assert_eq!(geometry.layer_size_pixels, [100.0, 100.0]);
        assert_eq!(geometry.input_expansion, [2.0, 2.0]);
        assert!(!geometry.input_upright);
        assert!((geometry.transform[6] + 0.4).abs() < 1e-6);
        assert!((geometry.transform[7] + 0.3).abs() < 1e-6);
    }

    #[test]
    fn screen_geometry_keeps_anchor_location_and_velocity_in_real_comp_space() {
        let geometry = screen_geometry_with_motion(
            Some([[1.0, 0.0, 10.0], [0.0, 1.0, 20.0], [0.0, 0.0, 1.0]]),
            Some([100, 100]),
            [100.0, 100.0],
            [50.0, 50.0],
            1.0,
            [200, 200],
            Some([40.0, 30.0]),
            Some([2.0, -3.0]),
            Some(false),
        ).expect("valid host geometry");
        assert_eq!(geometry.layer_location_pixels, Some([40.0, 70.0]));
        assert_eq!(geometry.layer_location_norm, Some([0.4, 0.7]));
        assert_eq!(geometry.layer_size_norm, [1.0, 1.0]);
        assert_eq!(geometry.layer_velocity, Some([2.0, -3.0]));
        assert_eq!(geometry.active_camera_layer, Some(false));
    }

    #[test]
    fn text_metrics_map_animated_glyph_bounds_into_the_scaled_input_buffer() {
        let mapped = text_metrics_in_buffer(
            [10.0, 20.0, 110.0, 70.0],
            40.0,
            [5.0, 7.0],
            0.5,
            [200, 100],
        ).expect("valid text geometry");
        assert_eq!(mapped.0, [0.05, 0.17, 0.25, 0.25]);
        assert_eq!(mapped.1, 20.0);
    }

    #[test]
    fn text_metrics_reject_empty_nonfinite_and_oversized_geometry() {
        assert!(text_metrics_in_buffer([1.0, 1.0, 1.0, 10.0], 20.0, [0.0; 2], 1.0, [100, 100]).is_none());
        assert!(text_metrics_in_buffer([0.0, 0.0, 10.0, 10.0], f64::NAN, [0.0; 2], 1.0, [100, 100]).is_none());
        assert!(text_metrics_in_buffer([0.0, 0.0, 10000.0, 10000.0], 20.0, [0.0; 2], 1.0, [100, 100]).is_none());
    }

    #[test]
    fn screen_geometry_preserves_active_camera_state_without_fabricating_a_view_matrix() {
        let no_camera = screen_geometry_with_motion(
            Some([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]),
            Some([1920, 1080]), [1920.0, 1080.0], [0.0, 0.0], 1.0, [1920, 1080],
            None, None, Some(false),
        ).expect("confirmed no active camera");
        let active_camera = screen_geometry_with_motion(
            Some([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]),
            Some([1920, 1080]), [1920.0, 1080.0], [0.0, 0.0], 1.0, [1920, 1080],
            None, None, Some(true),
        ).expect("confirmed active camera");
        let unknown_camera = screen_geometry_with_motion(
            Some([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]),
            Some([1920, 1080]), [1920.0, 1080.0], [0.0, 0.0], 1.0, [1920, 1080],
            None, None, None,
        ).expect("unknown camera state");
        assert_eq!(no_camera.active_camera_layer, Some(false));
        assert_eq!(active_camera.active_camera_layer, Some(true));
        assert_eq!(unknown_camera.active_camera_layer, None);
    }

    #[test]
    fn screen_geometry_marks_an_already_aligned_composition_input_upright() {
        let geometry = screen_geometry(
            Some([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]),
            Some([1920, 1080]),
            [1920.0, 1080.0],
            [0.0, 0.0],
            1.0,
            [1920, 1080],
        ).expect("aligned composition input");
        assert!(geometry.input_upright);
        assert_eq!(geometry.input_expansion, [1.0, 1.0]);
        assert_eq!(geometry.transform, [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]);
    }

    #[test]
    fn screen_geometry_rejects_missing_or_invalid_host_context() {
        assert!(screen_geometry(None, Some([1920, 1080]), [100.0, 100.0], [0.0; 2], 1.0, [100, 100]).is_none());
        assert!(screen_geometry(Some([[1.0; 3]; 3]), Some([0, 1080]), [100.0, 100.0], [0.0; 2], 1.0, [100, 100]).is_none());
        assert!(screen_geometry(Some([[f64::NAN; 3]; 3]), Some([1920, 1080]), [100.0, 100.0], [0.0; 2], 1.0, [100, 100]).is_none());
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
        assert!(nova_texture_allocation_is_safe(1920, 1080, &[(64, 65), (960, 540)], &[], 1, 16, 4));
        assert!(!nova_texture_allocation_is_safe(4096, 4096, &[(4096, 4096); 8], &[], 1, 16, 16));
        assert!(!nova_texture_allocation_is_safe(1920, 1080, &[(0, 64)], &[], 1, 16, 4));
        assert!(nova_texture_allocation_is_safe(1920, 1080, &[(64, 64); 16], &[], 1, 16, 4));
        assert!(!nova_texture_allocation_is_safe(1920, 1080, &[(64, 64); 17], &[], 1, 16, 4));
        assert!(nova_texture_allocation_is_safe(1920, 1080, &[(64, 64)], &[(2048, 2048)], 1, 16, 4));
        assert!(nova_texture_allocation_is_safe(1920, 1080, &[(64, 64)], &[(2048, 2048); 2], 1, 16, 4));
        assert!(!nova_texture_allocation_is_safe(1920, 1080, &[(64, 64)], &[(2049, 2048)], 1, 16, 4));
        assert!(!nova_texture_allocation_is_safe(1920, 1080, &[(64, 64)], &[(2048, 2048); 9], 1, 16, 4));
        assert!(nova_texture_allocation_is_safe(1920, 1080, &[(64, 64)], &[(1024, 1024); 9], 1, 16, 4));
        assert!(!nova_texture_allocation_is_safe(1920, 1080, &[(64, 64)], &[(1024, 1024); 33], 1, 16, 4));
        // The source texture is always uploaded as RGBA32F, even when pass
        // render targets must fall back to RGBA8 on devices without float FBOs.
        assert!(!nova_texture_allocation_is_safe(4096, 4096, &[(64, 64)], &[], 1, 16, 4));
        assert!(nova_texture_allocation_is_safe(1920, 1080, &[(64, 64)], &[], 1, 16, 4));
        // Intermediate allocations use the selected FBO format, independently
        // from the float input texture's storage cost.
        assert!(nova_texture_allocation_is_safe(1920, 1080, &[(3072, 3072)], &[], 1, 16, 4));
        assert!(!nova_texture_allocation_is_safe(1920, 1080, &[(3072, 3072)], &[], 1, 16, 16));
        assert!(!nova_texture_allocation_is_safe(1920, 1080, &[(64, 64)], &[], 1, 0, 4));
        // Different initial Buffer filters require separate RGBA32F input
        // texture objects. Their combined storage is part of the same budget.
        assert!(!nova_texture_allocation_is_safe(2560, 1440, &[(64, 64)], &[], 3, 16, 4));
        assert!(nova_texture_allocation_is_safe(1280, 720, &[(64, 64)], &[], 3, 16, 4));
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
    #[test]
    fn per_pass_conditional_execution_matches_source_rules() {
        let manifest = PluginManifest {
            api: plugin::PLUGIN_API_VERSION,
            id: "org.example.nova-pass-conditions".to_string(),
            name: "Nova pass conditions".to_string(),
            category: "Stylize".to_string(),
            version: String::new(),
            author: String::new(),
            description: String::new(),
            params: vec![
                plugin::PluginParam {
                    id: "amount".to_string(),
                    name: "Amount".to_string(),
                    kind: plugin::PluginParamKind::Slider {
                        default: 0.0, min: 0.0, max: 1.0,
                        slider_min: None, slider_max: None, decimals: 2,
                    },
                },
                plugin::PluginParam {
                    id: "threshold".to_string(),
                    name: "Threshold".to_string(),
                    kind: plugin::PluginParamKind::Slider {
                        default: 0.5, min: 0.0, max: 1.0,
                        slider_min: None, slider_max: None, decimals: 2,
                    },
                },
                plugin::PluginParam {
                    id: "bias".to_string(),
                    name: "Bias".to_string(),
                    kind: plugin::PluginParamKind::Slider {
                        default: 0.5, min: 0.0, max: 1.0,
                        slider_min: None, slider_max: None, decimals: 2,
                    },
                },
            ],
        };
        static TARGETS: [&str; 1] = ["blurA"];
        static ZERO: [&str; 1] = ["amount"];
        static EQUAL: [&str; 2] = ["threshold", "bias"];
        static DIFFERENT: [&str; 2] = ["threshold", "bias"];
        let zero_pass = PassSpec {
            scale: 1.0, targets: &TARGETS,
            skip_if_zero: &ZERO, skip_if_equal: &[], skip_if_different: &[],
        };
        let equal_pass = PassSpec {
            scale: 1.0, targets: &TARGETS,
            skip_if_zero: &[], skip_if_equal: &EQUAL, skip_if_different: &[],
        };
        let different_pass = PassSpec {
            scale: 1.0, targets: &TARGETS,
            skip_if_zero: &[], skip_if_equal: &[], skip_if_different: &DIFFERENT,
        };

        let zero_values = [0.0, 0.4, 0.4];
        let zero_params = PluginParams { manifest: &manifest, flat: &zero_values };
        assert!(nova_pass_should_skip(&zero_pass, &zero_params));
        assert!(nova_pass_should_skip(&equal_pass, &zero_params));
        assert!(!nova_pass_should_skip(&different_pass, &zero_params));

        let active_values = [0.8, 0.4, 0.4];
        let active_params = PluginParams { manifest: &manifest, flat: &active_values };
        assert!(!nova_pass_should_skip(&zero_pass, &active_params));
        assert!(nova_pass_should_skip(&equal_pass, &active_params));
        assert!(!nova_pass_should_skip(&different_pass, &active_params));

        let different_values = [0.8, 0.4, 0.6];
        let different_params = PluginParams { manifest: &manifest, flat: &different_values };
        assert!(!nova_pass_should_skip(&equal_pass, &different_params));
        assert!(nova_pass_should_skip(&different_pass, &different_params));
    }

    #[test]
    fn initial_buffer_sampler_filters_get_separate_input_texture_variants() {
        static TEXTURES: [TextureSpec; 4] = [
            TextureSpec {
                name: "inputImg", source: TextureSource::Buffer, scale: 1.0,
                width: 0, height: 0, filter: TextureFilter::Default, requires_float: false,
            },
            TextureSpec {
                name: "blurA", source: TextureSource::Buffer, scale: 0.5,
                width: 0, height: 0, filter: TextureFilter::Nearest, requires_float: false,
            },
            TextureSpec {
                name: "blurB", source: TextureSource::Buffer, scale: 1.0,
                width: 0, height: 0, filter: TextureFilter::Linear, requires_float: false,
            },
            TextureSpec {
                name: "lut", source: TextureSource::Image(&[]), scale: 1.0,
                width: 8, height: 8, filter: TextureFilter::Linear, requires_float: false,
            },
        ];
        let definition = NovaDefinition {
            shader: "",
            passes: &[],
            textures: &TEXTURES,
            uniforms: &[],
        };
        assert_eq!(
            nova_initial_buffer_filters(&definition, TextureFilter::Default),
            vec![TextureFilter::Default, TextureFilter::Nearest, TextureFilter::Linear],
        );
        assert_eq!(
            nova_initial_buffer_filters(&definition, TextureFilter::Nearest),
            vec![TextureFilter::Nearest, TextureFilter::Default, TextureFilter::Linear],
        );
    }

    #[test]
    fn float_fbo_is_required_only_for_high_precision_pass_targets() {
        static INPUT_ONLY: [TextureSpec; 1] = [TextureSpec {
            name: "inputImg", source: TextureSource::Buffer, scale: 1.0,
            width: 0, height: 0, filter: TextureFilter::Default, requires_float: true,
        }];
        let input_definition = NovaDefinition {
            shader: "",
            passes: &[],
            textures: &INPUT_ONLY,
            uniforms: &[],
        };
        assert!(!nova_requires_float_fbo(&input_definition));

        static TARGETS: [&str; 1] = ["highBuffer"];
        static PASSES: [PassSpec; 1] = [PassSpec {
            scale: 1.0, targets: &TARGETS,
            skip_if_zero: &[], skip_if_equal: &[], skip_if_different: &[],
        }];
        static OUTPUT_TEXTURES: [TextureSpec; 2] = [
            TextureSpec {
                name: "inputImg", source: TextureSource::Buffer, scale: 1.0,
                width: 0, height: 0, filter: TextureFilter::Default, requires_float: false,
            },
            TextureSpec {
                name: "highBuffer", source: TextureSource::Buffer, scale: 1.0,
                width: 0, height: 0, filter: TextureFilter::Default, requires_float: true,
            },
        ];
        let output_definition = NovaDefinition {
            shader: "",
            passes: &PASSES,
            textures: &OUTPUT_TEXTURES,
            uniforms: &[],
        };
        assert!(nova_requires_float_fbo(&output_definition));
    }

}
