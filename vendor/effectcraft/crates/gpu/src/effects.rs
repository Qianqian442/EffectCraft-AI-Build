//! GPU effects: the same steps as the CPU effects in `effectcraft-effects` (padding, blur
//! radii, parameter conversions), with the pixel loops as compute kernels.

use effectcraft_effects::{Buf, EffectCtx};
use effectcraft_raster::Sampling;
use effectcraft_render::FxStep;

use crate::context::{Enc, GpuImage, Params};
use crate::ops;

/// Effects with a GPU implementation (must equal `effectcraft_effects::GPU_EFFECTS`), plus the
/// expression controls (pass-throughs).
pub fn supports(id: &str) -> bool {
    effectcraft_effects::GPU_EFFECTS.contains(&id) || id.starts_with("ec.control.")
}

/// A layer buffer on the GPU (see [`Buf`]).
pub(crate) struct GBuf {
    pub img: GpuImage,
    pub offset: [f64; 2],
    pub scale: f64,
}

impl GBuf {
    /// [`effectcraft_effects::Buf::cover`] on the device; `None` when it can't hold it.
    pub fn cover(&mut self, e: &mut Enc, size: [f64; 2]) -> Option<()> {
        let Some((dx, dy, w, h)) = effectcraft_effects::cover_plan(self.offset, self.scale, size, self.img.width, self.img.height) else { return Some(()) };
        if !e.g.fits(w, h) {
            return None;
        }
        let out = e.image(w, h);
        e.copy_into(&self.img, &out, dx, dy);
        self.img = out;
        self.offset[0] += dx as f64;
        self.offset[1] += dy as f64;
        Some(())
    }

    pub fn to_px(&self, p: [f64; 2]) -> (f64, f64) {
        (p[0] * self.scale + self.offset[0], p[1] * self.scale + self.offset[1])
    }

    /// Buf::pad_sides: grow by transparent pixels (left, top, right, bottom).
    pub fn pad_sides(&mut self, e: &mut Enc, sides: [u32; 4]) -> Option<()> {
        let [l, t, r, b] = sides;
        if l == 0 && t == 0 && r == 0 && b == 0 {
            return Some(());
        }
        let (w, h) = (self.img.width.checked_add(l)?.checked_add(r)?, self.img.height.checked_add(t)?.checked_add(b)?);
        if !e.g.fits(w, h) {
            return None;
        }
        let out = e.image(w, h);
        e.copy_into(&self.img, &out, l, t);
        self.img = out;
        self.offset[0] += l as f64;
        self.offset[1] += t as f64;
        Some(())
    }

    /// Buf::pad: grow by `pad` transparent pixels on every side.
    pub fn pad(&mut self, e: &mut Enc, pad: u32) -> Option<()> {
        let pad = effectcraft_effects::pad_within_budget(self.img.width, self.img.height, pad);
        if pad == 0 {
            return Some(());
        }
        let (w, h) = (self.img.width + 2 * pad, self.img.height + 2 * pad);
        if !e.g.fits(w, h) {
            return None;
        }
        let out = e.image(w, h);
        e.copy_into(&self.img, &out, pad, pad);
        self.img = out;
        self.offset[0] += pad as f64;
        self.offset[1] += pad as f64;
        Some(())
    }
}

/// A scalar/vector field in a translated GLSL uniform buffer.
#[derive(Clone)]
struct BundleUniformField {
    name: String,
    offset: usize,
    components: usize,
    kind: naga::ScalarKind,
    /// (columns, rows, byte stride per column) for WGSL matrices.
    matrix: Option<(usize, usize, usize)>,
}

/// One WGSL uniform resource and the manifest parameter fields packed into it.
#[derive(Clone)]
struct BundleUniform {
    binding: u32,
    size: usize,
    fields: Vec<BundleUniformField>,
}

#[derive(Clone)]
struct BundleTextureBinding {
    name: String,
    texture: u32,
    sampler: u32,
}

struct BundleShaderBindings {
    textures: Vec<BundleTextureBinding>,
    uniforms: Vec<BundleUniform>,
}

fn scalar_components(inner: &naga::TypeInner) -> Option<(usize, naga::ScalarKind, u8)> {
    match inner {
        naga::TypeInner::Scalar(scalar) => Some((1, scalar.kind, scalar.width)),
        naga::TypeInner::Vector { size, scalar } => {
            let count = match size {
                naga::VectorSize::Bi => 2,
                naga::VectorSize::Tri => 3,
                naga::VectorSize::Quad => 4,
            };
            Some((count, scalar.kind, scalar.width))
        }
        _ => None,
    }
}

fn uniform_shape(
    inner: &naga::TypeInner,
) -> Option<(usize, naga::ScalarKind, u8, Option<(usize, usize, usize)>)> {
    if let Some((components, kind, width)) = scalar_components(inner) {
        return Some((components, kind, width, None));
    }
    let naga::TypeInner::Matrix { columns, rows, scalar } = inner else {
        return None;
    };
    let columns = match columns {
        naga::VectorSize::Bi => 2,
        naga::VectorSize::Tri => 3,
        naga::VectorSize::Quad => 4,
    };
    let rows = match rows {
        naga::VectorSize::Bi => 2,
        naga::VectorSize::Tri => 3,
        naga::VectorSize::Quad => 4,
    };
    // WGSL uniform matrices are arrays of column vectors. vec3 columns are padded to 16 bytes.
    let stride = if rows == 2 { 8 } else { 16 };
    Some((columns * rows, scalar.kind, scalar.width, Some((columns, rows, stride))))
}

/// Reflect every sampled 2D image/sampler pair and scalar/vector uniform from translated WGSL.
/// Sampler names follow Naga's GLSL convention (<texture-name>_sampler); a single unnamed
/// pairing is accepted only when there is exactly one texture and one sampler.
fn bundle_shader_bindings(wgsl: &str) -> Option<BundleShaderBindings> {
    let module = naga::front::wgsl::parse_str(wgsl).ok()?;
    let mut images = std::collections::BTreeMap::<String, u32>::new();
    let mut samplers = std::collections::BTreeMap::<String, u32>::new();
    let mut uniforms = Vec::new();
    for (_, global) in module.global_variables.iter() {
        let Some(binding) = global.binding else { continue };
        if binding.group != 0 { return None; }
        match &module.types[global.ty].inner {
            naga::TypeInner::Image {
                dim: naga::ImageDimension::D2,
                arrayed: false,
                class: naga::ImageClass::Sampled { kind: naga::ScalarKind::Float, multi: false },
            } => {
                let name = global.name.clone()?;
                if images.insert(name, binding.binding).is_some() { return None; }
            }
            naga::TypeInner::Sampler { comparison: false } => {
                let name = global.name.clone()?;
                if samplers.insert(name, binding.binding).is_some() { return None; }
            }
            inner if global.space == naga::AddressSpace::Uniform => {
                let mut fields = Vec::new();
                let size = match inner {
                    naga::TypeInner::Struct { members, span } => {
                        for member in members {
                            let name = member.name.clone()?;
                            let (components, kind, width, matrix) = uniform_shape(&module.types[member.ty].inner)?;
                            if width != 4 { return None; }
                            fields.push(BundleUniformField {
                                name, offset: member.offset as usize, components, kind, matrix,
                            });
                        }
                        *span as usize
                    }
                    _ => {
                        let name = global.name.clone()?;
                        let (components, kind, width, matrix) = uniform_shape(inner)?;
                        if width != 4 { return None; }
                        let size = matrix.map_or(16, |(columns, _, stride)| columns * stride);
                        fields.push(BundleUniformField { name, offset: 0, components, kind, matrix });
                        size
                    }
                };
                if fields.is_empty() || size == 0 { return None; }
                uniforms.push(BundleUniform { binding: binding.binding, size, fields });
            }
            _ => return None,
        }
    }
    if images.is_empty() || images.len() != samplers.len() { return None; }
    let mut textures = Vec::with_capacity(images.len());
    for (name, texture) in images {
        let sampler_name = format!("{name}_sampler");
        let resolved_sampler = if samplers.contains_key(&sampler_name) {
            sampler_name
        } else if samplers.len() == 1 {
            samplers.keys().next()?.clone()
        } else {
            return None;
        };
        let sampler = samplers.remove(&resolved_sampler)?;
        textures.push(BundleTextureBinding { name, texture, sampler });
    }
    if !samplers.is_empty() { return None; }
    Some(BundleShaderBindings { textures, uniforms })
}

/// Count dense @location fragment outputs in the translated WGSL. A bundle target list
/// must map one-to-one to these outputs before a pipeline is constructed.
fn bundle_fragment_output_count(wgsl: &str) -> Option<usize> {
    let module = naga::front::wgsl::parse_str(wgsl).ok()?;
    let entry = module.entry_points.iter().find(|entry|
        entry.name == "main" && entry.stage == naga::ShaderStage::Fragment
    )?;
    let result = entry.function.result.as_ref()?;
    let mut locations = Vec::<u32>::new();
    if let Some(binding) = &result.binding {
        if let naga::Binding::Location { location, .. } = binding {
            locations.push(*location);
        }
    } else if let naga::TypeInner::Struct { members, .. } = &module.types[result.ty].inner {
        for member in members {
            if let Some(naga::Binding::Location { location, .. }) = &member.binding {
                locations.push(*location);
            }
        }
    }
    if locations.is_empty() {
        return None;
    }
    locations.sort_unstable();
    locations.dedup();
    let count = locations.len();
    if locations.iter().copied().enumerate().any(|(index, location)| index as u32 != location) {
        return None;
    }
    Some(count)
}

fn layer_to_screen_components(matrix: [[f64; 3]; 3]) -> Vec<f64> {
    vec![
        matrix[0][0], matrix[0][1], 0.0, matrix[0][2],
        matrix[1][0], matrix[1][1], 0.0, matrix[1][2],
        0.0, 0.0, 1.0, 0.0,
        matrix[2][0], matrix[2][1], 0.0, matrix[2][2],
    ]
}

fn bundle_builtin_value(
    name: &str,
    ctx: &EffectCtx<'_>,
    pass_index: usize,
    output_size: [u32; 2],
    pixel_scale: f64,
) -> Option<Vec<f64>> {
    let width = output_size[0].max(1) as f64;
    let height = output_size[1].max(1) as f64;
    match name {
        "acTime" | "time" | "u_time" | "iTime" | "compTime" | "u_compTime" => Some(vec![ctx.time]),
        "acProgress" => {
            let (start, end) = ctx.env.host?.layer_time_range()?;
            Some(vec![((ctx.time - start) / (end - start)).clamp(0.0, 1.0)])
        }
        "acLayerToScreen" => {
            let matrix = ctx.env.host?.layer_to_screen()?;
            // WGSL matrix storage is column-major. The GLSL source multiplies row vectors,
            // so pack the row-major layer-to-comp matrix as columns of its transpose.
            Some(layer_to_screen_components(matrix))
        }
        "acLayerSize" => Some(ctx.layer_size.to_vec()),
        "acLayerCenter" => Some(vec![
            ctx.layer_size[0] * 0.5,
            ctx.layer_size[1] * 0.5,
        ]),
        "acResolution" | "acScreenSize" => Some(vec![width, height]),
        "acTexelSize" => Some(vec![1.0 / width, 1.0 / height]),
        "acAspect" => Some(vec![width / height]),
        "acEscalaDePixel" => Some(vec![pixel_scale]),
        "acPass" => Some(vec![pass_index as f64]),
        "acRascunho" => Some(vec![1.0]),
        "iResolution" => Some(vec![width, height]),
        "resolution" | "u_resolution" | "layerSize" | "u_layerSize" => {
            Some(ctx.layer_size.to_vec())
        },
        "width" | "u_width" => Some(vec![ctx.layer_size[0]]),
        "height" | "u_height" => Some(vec![ctx.layer_size[1]]),
        "seed" | "u_seed" => Some(vec![ctx.seed as f64]),
        _ => None,
    }
}

fn bundle_param_components(
    effect: &effectcraft_effects::effect_runtime::PreparedEffect,
    ctx: &EffectCtx<'_>,
    name: &str,
) -> Option<Vec<f64>> {
    if let Some(value) = ctx.params.get(name) {
        return Some(value.components());
    }
    let normalized = name.strip_prefix("u_")
        .or_else(|| name.strip_prefix("i_"))
        .or_else(|| name.strip_prefix("param_"))
        .unwrap_or(name);
    let parameter = effect.params.iter().find(|parameter|
        parameter.id == name || parameter.source_tag == name
            || parameter.id.eq_ignore_ascii_case(normalized)
            || parameter.source_tag.eq_ignore_ascii_case(normalized)
    )?;
    ctx.params.get(&parameter.id).map(|value| value.components())
}

fn encode_bundle_uniform_value(kind: naga::ScalarKind, value: f64) -> Option<[u8; 4]> {
    if !value.is_finite() {
        return None;
    }
    match kind {
        naga::ScalarKind::Float => {
            let encoded = value as f32;
            encoded.is_finite().then(|| encoded.to_ne_bytes())
        }
        naga::ScalarKind::Sint => {
            if value.fract() != 0.0 || value < i32::MIN as f64 || value > i32::MAX as f64 {
                return None;
            }
            Some((value as i32).to_ne_bytes())
        }
        naga::ScalarKind::Uint => {
            if value.fract() != 0.0 || value < 0.0 || value > u32::MAX as f64 {
                return None;
            }
            Some((value as u32).to_ne_bytes())
        }
        _ => None,
    }
}

fn bundle_builtin_uniform_supported(name: &str) -> bool {
    matches!(
        name,
        "acTime" | "time" | "u_time" | "iTime" | "compTime" | "u_compTime"
            | "acProgress" | "acLayerToScreen" | "acLayerSize" | "acLayerCenter"
            | "acResolution" | "acScreenSize" | "acTexelSize" | "acAspect"
            | "acEscalaDePixel" | "acPass" | "acRascunho" | "iResolution"
            | "resolution" | "u_resolution" | "layerSize" | "u_layerSize"
            | "width" | "u_width" | "height" | "u_height" | "seed" | "u_seed"
    )
}

/// Validate the same texture/sampler/uniform contract used by the live API-v2 GPU binder.
pub fn validate_effect_bundle_wgsl_bindings(
    effect: &effectcraft_effects::effect_runtime::PreparedEffect,
    wgsl: &str,
) -> Result<(), String> {
    let bindings = bundle_shader_bindings(wgsl)
        .ok_or_else(|| "shader uses an unsupported texture, sampler, or uniform layout".to_owned())?;
    for uniform in bindings.uniforms {
        for field in uniform.fields {
            if bundle_builtin_uniform_supported(&field.name) {
                continue;
            }
            let normalized = field.name.strip_prefix("u_")
                .or_else(|| field.name.strip_prefix("i_"))
                .or_else(|| field.name.strip_prefix("param_"))
                .unwrap_or(field.name.as_str());
            if !effect.params.iter().any(|parameter|
                parameter.id == field.name || parameter.source_tag == field.name
                    || parameter.id.eq_ignore_ascii_case(normalized)
                    || parameter.source_tag.eq_ignore_ascii_case(normalized)
            ) {
                return Err(format!("uniform '{}' has no manifest parameter or host built-in", field.name));
            }
        }
    }
    Ok(())
}
fn create_bundle_uniform_buffers(
    device: &wgpu::Device,
    queue: &wgpu::Queue,
    uniforms: &[BundleUniform],
    effect: &effectcraft_effects::effect_runtime::PreparedEffect,
    ctx: &EffectCtx<'_>,
    pass_index: usize,
    output_size: [u32; 2],
    pixel_scale: f64,
) -> Option<Vec<(u32, wgpu::Buffer)>> {
    let mut buffers = Vec::with_capacity(uniforms.len());
    for uniform in uniforms {
        let mut bytes = vec![0u8; uniform.size.max(16)];
        for field in &uniform.fields {
            let values = bundle_param_components(effect, ctx, &field.name)
                .or_else(|| bundle_builtin_value(&field.name, ctx, pass_index, output_size, pixel_scale))?;
            if values.len() != field.components { return None; }
            if let Some((columns, rows, stride)) = field.matrix {
                if values.len() != columns.checked_mul(rows)? { return None; }
                for column in 0..columns {
                    for row in 0..rows {
                        let value = values[column * rows + row];
                        let offset = field.offset
                            .checked_add(column.checked_mul(stride)?)?
                            .checked_add(row.checked_mul(4)?)?;
                        let end = offset.checked_add(4)?;
                        if end > bytes.len() { return None; }
                        let encoded = encode_bundle_uniform_value(field.kind, value)?;
                        bytes[offset..end].copy_from_slice(&encoded);
                    }
                }
            } else {
                for (index, value) in values.iter().enumerate() {
                    let offset = field.offset.checked_add(index.checked_mul(4)?)?;
                    let end = offset.checked_add(4)?;
                    if end > bytes.len() { return None; }
                    let encoded = encode_bundle_uniform_value(field.kind, *value)?;
                    bytes[offset..end].copy_from_slice(&encoded);
                }
            }
        }
        let buffer = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some(&format!("{} API-v2 uniforms", effect.id)),
            size: bytes.len() as u64,
            usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        queue.write_buffer(&buffer, 0, &bytes);
        buffers.push((uniform.binding, buffer));
    }
    Some(buffers)
}

/// Parse an explicit layer texture reference. The numeric ID is the stable project layer ID;
/// `layer:` reads source pixels, while `layer_masks:` reads the layer with masks and effects.
fn parse_layer_texture_source(source: &str) -> Option<(u64, bool)> {
    let (id, masks_and_effects) = if let Some(id) = source.strip_prefix("layer_masks:") {
        (id, true)
    } else if let Some(id) = source.strip_prefix("layer:") {
        (id, false)
    } else {
        return None;
    };
    if id.is_empty() || !id.bytes().all(|byte| byte.is_ascii_digit()) {
        return None;
    }
    id.parse::<u64>().ok().map(|id| (id, masks_and_effects))
}

/// Parse an explicit audio spectrum texture reference (stable decimal project layer ID).
fn parse_audio_spectrum_texture_source(source: &str) -> Option<u64> {
    let id = source.strip_prefix("audio_spectrum:")?;
    if id.is_empty() || !id.bytes().all(|byte| byte.is_ascii_digit()) {
        return None;
    }
    id.parse::<u64>().ok()
}

/// Build a two-row, linear-magnitude spectrum texture (left channel on row 0, right on row 1).
/// The input is 512 interleaved stereo frames at 22.05 kHz. A Hann window limits spectral leakage;
/// the radix-2 FFT keeps per-frame work O(N log N), and the red channel stores normalized magnitude.
fn audio_spectrum_image(samples: &[f32]) -> Option<effectcraft_raster::Image> {
    const FFT_SIZE: usize = 512;
    const BINS: usize = FFT_SIZE / 2;
    if samples.len() < FFT_SIZE.checked_mul(2)? || samples[..FFT_SIZE * 2].iter().any(|v| !v.is_finite()) {
        return None;
    }

    let window: Vec<f32> = (0..FFT_SIZE)
        .map(|n| 0.5 - 0.5 * (std::f32::consts::TAU * n as f32 / (FFT_SIZE - 1) as f32).cos())
        .collect();
    let window_sum: f32 = window.iter().sum();
    if !window_sum.is_finite() || window_sum <= 0.0 { return None; }

    let mut image = effectcraft_raster::Image::new(BINS as u32, 2);
    for channel in 0..2 {
        let mut values: Vec<[f32; 2]> = (0..FFT_SIZE)
            .map(|n| [samples[n * 2 + channel] * window[n], 0.0])
            .collect();

        // In-place bit-reversal permutation for the iterative radix-2 FFT.
        let mut reversed = 0usize;
        for index in 1..FFT_SIZE {
            let mut bit = FFT_SIZE >> 1;
            while reversed & bit != 0 {
                reversed ^= bit;
                bit >>= 1;
            }
            reversed ^= bit;
            if index < reversed {
                values.swap(index, reversed);
            }
        }

        let mut span = 2usize;
        while span <= FFT_SIZE {
            let angle = -std::f32::consts::TAU / span as f32;
            let root = (angle.cos(), angle.sin());
            for start in (0..FFT_SIZE).step_by(span) {
                let (mut wr, mut wi) = (1.0f32, 0.0f32);
                for offset in 0..span / 2 {
                    let even = values[start + offset];
                    let odd = values[start + offset + span / 2];
                    let vr = odd[0] * wr - odd[1] * wi;
                    let vi = odd[0] * wi + odd[1] * wr;
                    values[start + offset] = [even[0] + vr, even[1] + vi];
                    values[start + offset + span / 2] = [even[0] - vr, even[1] - vi];
                    (wr, wi) = (wr * root.0 - wi * root.1, wr * root.1 + wi * root.0);
                }
            }
            span *= 2;
        }

        for bin in 0..BINS {
            let value = values[bin];
            let one_sided_scale = if bin == 0 { 1.0 } else { 2.0 };
            let magnitude = ((value[0] * value[0] + value[1] * value[1]).sqrt()
                * one_sided_scale / window_sum).clamp(0.0, 1.0);
            image.data[channel * BINS + bin] = [magnitude, magnitude, magnitude, 1.0];
        }
    }
    Some(image)
}

/// Execute one prepared API-v2 GLSL effect on a resident layer buffer.
/// This renderer slice supports ordered groups/passes with content, prior-pass buffers, and
/// host-provided backdrop/history/layer/audio-spectrum textures, plus scalar/vector uniforms mapped to manifest
/// parameter IDs/source tags and known SDK built-ins. Persistent state, matrices, storage resources,
/// and external asset textures still fail closed.
pub(crate) fn run_bundle(
    e: &mut Enc<'_>,
    effect: &effectcraft_effects::effect_runtime::PreparedEffect,
    ctx: &EffectCtx<'_>,
    mut current: GBuf,
    levels: Option<f32>,
) -> Option<GBuf> {
    // Content and pass-buffer textures are the first supported sources. History, backdrop,
    // layer, audio, state and external asset textures need host-owned resources and fail closed.
    if effect.textures.iter().any(|texture| {
        let source = if texture.id == "inputImg" && texture.source.is_empty() {
            "content"
        } else {
            texture.source.as_str()
        };
        !(matches!(source, "content" | "buffer" | "backdrop" | "history")
            || parse_layer_texture_source(source).is_some()
            || parse_audio_spectrum_texture_source(source).is_some()) || texture.asset.is_some()
    }) {
        log::debug!("API-v2 effect {} declares texture sources not yet available in the layer compositor", effect.id);
        return None;
    }

    // Resolve host-owned inputs once per effect invocation and keep their GPU images alive
    // through every pass that samples them. Backdrop is the renderer's input to this effect
    // stack (the comp-below image on adjustment layers); history is the previous layer-time
    // frame with effects evaluated only up to this effect, matching EffectHost::self_at.
    let mut host_images = std::collections::HashMap::<String, GpuImage>::new();
    for texture in &effect.textures {
        let image = match texture.source.as_str() {
            "backdrop" => ctx.env.host.and_then(|host| host.original())
                .and_then(|buf| e.g.upload_image(&buf.img)),
            "history" => ctx.env.host
                .and_then(|host| host.self_at(ctx.time - 1.0 / ctx.fps(), ctx.env.effect_index))
                .and_then(|buf| e.g.upload_image(&buf.img)),
            source if parse_audio_spectrum_texture_source(source).is_some() => {
                let layer_id = parse_audio_spectrum_texture_source(source)?;
                let samples = ctx.env.host?
                    .audio_at_layer_time(layer_id, ctx.time, 512, 22_050)?;
                let spectrum = audio_spectrum_image(&samples)?;
                e.g.upload_image(&spectrum)
            }
            source => parse_layer_texture_source(source)
                .and_then(|(layer_id, masks_and_effects)| ctx.env.host
                    .and_then(|host| host.layer(layer_id, masks_and_effects))
                    .and_then(|pixels| e.g.upload_image(&pixels.buf.img))),

        };
        if matches!(texture.source.as_str(), "backdrop" | "history")
            || parse_layer_texture_source(&texture.source).is_some()
            || parse_audio_spectrum_texture_source(&texture.source).is_some()
        {
            host_images.insert(texture.id.clone(), image?);
        }
    }
    let host_views: std::collections::HashMap<String, wgpu::TextureView> = host_images
        .iter()
        .map(|(id, image)| (id.clone(), image.texture.create_view(&wgpu::TextureViewDescriptor::default())))
        .collect();

    let filterable = e.g.device.features().contains(wgpu::Features::FLOAT32_FILTERABLE);
    let compiled = crate::effect_bundle_shader::compile_prepared_effect(effect).ok()?;
    if compiled.is_empty() { return None; }
    for group in &compiled {
        let plans = crate::effect_bundle_plan::plan_effect_passes(
            std::slice::from_ref(group), current.img.width, current.img.height,
        ).ok()?;
        let plan = plans.first()?;
        let targets = crate::effect_bundle_executor::allocate_effect_group_targets(
            &e.g.device, plan, crate::context::FORMAT,
        ).ok()?;
        // content/inputImg always means the input to this group, not the previous pass output.
        let source_view = current.img.texture.create_view(&wgpu::TextureViewDescriptor::default());
        let sampler = crate::effect_bundle_executor::create_effect_sampler(
            &e.g.device, if filterable { wgpu::FilterMode::Linear } else { wgpu::FilterMode::Nearest },
        );
        let mut pipelines = Vec::with_capacity(group.passes.len());
        let mut bind_groups = Vec::with_capacity(group.passes.len());
        let mut uniform_buffers_per_pass = Vec::with_capacity(group.passes.len());
        for (index, pass) in group.passes.iter().enumerate() {
            let scheduled = plan.passes.get(index)?;
            let bindings = bundle_shader_bindings(&pass.wgsl)?;
            let texture_slots: Vec<_> = bindings.textures.iter().map(|texture|
                crate::effect_bundle_executor::EffectTextureSlot {
                    texture_binding: texture.texture,
                    sampler_binding: texture.sampler,
                }
            ).collect();
            let uniform_slots: Vec<_> = bindings.uniforms.iter().map(|uniform|
                crate::effect_bundle_executor::EffectUniformSlot { binding: uniform.binding }
            ).collect();
            let layout = crate::effect_bundle_executor::create_effect_bind_group_layout_with_options(
                &e.g.device, &texture_slots, &uniform_slots, filterable,
            ).ok()?;
            let mut inputs = Vec::with_capacity(bindings.textures.len());
            for texture in &bindings.textures {
                let declared = effect.textures.iter().find(|input| input.id == texture.name);
                let source = declared.map(|input| {
                    if input.id == "inputImg" && input.source.is_empty() {
                        "content"
                    } else {
                        input.source.as_str()
                    }
                }).or_else(|| {
                    if texture.name == "inputImg" { Some("content") } else { None }
                })?;
                let view = match source {
                    "content" => &source_view,
                    "buffer" => {
                        let (target_index, attachment_index) = crate::effect_bundle_plan::latest_prior_target_writer(
                            plan,
                            texture.name.as_str(),
                            index,
                        )?;
                        &targets.get(target_index)?.get(attachment_index)?.view
                    }
                    "backdrop" | "history" => host_views.get(&texture.name)?,
                    source if parse_layer_texture_source(source).is_some()
                        || parse_audio_spectrum_texture_source(source).is_some() => host_views.get(&texture.name)?,
                    _ => return None,
                };
                inputs.push(crate::effect_bundle_executor::EffectTextureInput {
                    texture_binding: texture.texture,
                    sampler_binding: texture.sampler,
                    view,
                    sampler: &sampler,
                });
            }
            let pixel_scale = current.scale
                * (scheduled.output_size.width as f64 / current.img.width.max(1) as f64);
            let output_size = [scheduled.output_size.width, scheduled.output_size.height];
            let uniform_buffers = create_bundle_uniform_buffers(
                &e.g.device, &e.g.queue, &bindings.uniforms, effect, ctx,
                index, output_size, pixel_scale,
            )?;
            let uniform_refs: Vec<_> = uniform_buffers.iter()
                .map(|(binding, buffer)| (*binding, buffer)).collect();
            let bind_group = crate::effect_bundle_executor::create_effect_bind_group_with_uniforms(
                &e.g.device, &format!("{}:{} inputs", effect.id, pass.id),
                &layout, &inputs, &uniform_refs,
            ).ok()?;
            uniform_buffers_per_pass.push(uniform_buffers);
            let output_count = scheduled.output_target_names.len().max(1);
            if output_count > e.g.device.limits().max_color_attachments as usize
                || bundle_fragment_output_count(&pass.wgsl)? != output_count
            {
                return None;
            }
            let target_formats = vec![crate::context::FORMAT; output_count];
            let pipeline = crate::effect_bundle_executor::create_effect_render_pipeline_with_targets(
                &e.g.device, &format!("{}:{} pipeline", effect.id, pass.id),
                &pass.wgsl, &[&layout], &target_formats,
            );
            bind_groups.push(bind_group);
            pipelines.push(pipeline);
        }
        let binding_refs: Vec<Vec<(u32, &wgpu::BindGroup)>> =
            bind_groups.iter().map(|group| vec![(0, group)]).collect();
        let output_views: Vec<Vec<&wgpu::TextureView>> = targets.iter().map(|pass_targets|
            pass_targets.iter().map(|target| &target.view).collect()
        ).collect();
        let draws: Vec<crate::effect_bundle_executor::EffectPassDraw<'_>> =
            group.passes.iter().enumerate().map(|(index, pass)| {
                let scheduled = &plan.passes[index];
                crate::effect_bundle_executor::EffectPassDraw {
                    group_id: &group.id,
                    id: &pass.id,
                    output_target: scheduled.output_target.as_deref(),
                    pipeline: &pipelines[index],
                    bind_groups: &binding_refs[index],
                    outputs: &output_views[index],
                    clear: Some(wgpu::Color::TRANSPARENT),
                }
            }).collect();
        crate::effect_bundle_executor::encode_planned_effect_group(
            e.record(&[&current.img]), plan, &draws,
        ).ok()?;
        let final_target = targets.into_iter().last()?.into_iter().next()?;
        let output_scale = group.passes.last()?.scale as f64;
        current = GBuf {
            img: GpuImage::new(final_target.texture, final_target.width, final_target.height),
            offset: current.offset,
            scale: current.scale * output_scale,
        };
        if let Some(levels) = levels {
            current.img = ops::quantize(e, &current.img, levels);
        }
    }
    Some(current)
}

/// Run a chain of GPU effects (one upload, one readback), quantising after each when `levels`
/// is set. `None` when anything cannot run here.
pub(crate) fn run_chain(e: &mut Enc, chain: &[FxStep], buf: &Buf, levels: Option<f32>) -> Option<Buf> {
    if !e.g.can_readback() || buf.img.is_empty() {
        return None;
    }
    // Deferred readbacks (a browser worker): served by key once the bytes arrived.
    let deferred = e.g.deferred.clone();
    let key = deferred.as_ref().map(|_| crate::deferred::chain_key(chain, buf, levels));
    if let (Some(d), Some(k)) = (&deferred, key) {
        match d.lookup(k) {
            crate::deferred::Lookup::Ready(r) => return r.and_then(readback_buf),
            crate::deferred::Lookup::InFlight => {
                d.miss();
                return Some(buf.clone());
            }
            crate::deferred::Lookup::Absent => {}
        }
    }
    let misses = deferred.as_ref().map(|d| d.misses());
    let mut b = GBuf { img: e.g.upload_image(&buf.img)?, offset: buf.offset, scale: buf.scale };
    e.take_missing();
    for step in chain {
        b = apply(e, step.spec.id, &step.ctx, b)?;
        e.mem_gate();
        if e.take_missing() {
            return None;
        }
        if let Some(l) = levels {
            b.img = ops::quantize(e, &b.img, l);
        }
    }
    if let (Some(d), Some(k)) = (&deferred, key) {
        // Data the kernels fetched through the effect host missed meanwhile: not genuine.
        if Some(d.misses()) != misses {
            d.miss();
            return Some(buf.clone());
        }
        // The placeholder (the input) keeps this pass cheap; the next pass gets the result.
        return match e.read_keyed(&b.img, k, b.offset, b.scale) {
            Some(r) => r.and_then(readback_buf),
            None => Some(buf.clone()),
        };
    }
    let img = e.download(&b.img)?;
    Some(Buf { img, offset: b.offset, scale: b.scale })
}

/// A layer buffer from deferred readback bytes (RGBA f32).
fn readback_buf(r: crate::deferred::Readback) -> Option<Buf> {
    let mut img = effectcraft_raster::Image::new(r.width, r.height);
    let dst: &mut [u8] = bytemuck::cast_slice_mut(&mut img.data);
    (dst.len() == r.bytes.len()).then(|| dst.copy_from_slice(&r.bytes))?;
    Some(Buf { img, offset: r.offset, scale: r.scale })
}

/// An effect stack running on a GPU-resident image (adjustment layers): GPU chains stay on
/// the device; CPU effects read the image back, run, and upload the result.
pub(crate) struct GpuFx<'e, 'g> {
    e: &'e mut Enc<'g>,
    b: Option<GBuf>,
    levels: Option<f32>,
}

impl<'e, 'g> GpuFx<'e, 'g> {
    pub fn new(e: &'e mut Enc<'g>, img: GpuImage, offset: [f64; 2], scale: f64, levels: Option<f32>) -> Self {
        GpuFx { e, b: Some(GBuf { img, offset, scale }), levels }
    }

    /// The result: (image, offset, scale); `None` when a step failed.
    pub fn finish(self) -> Option<(GpuImage, [f64; 2], f64)> {
        self.b.map(|b| (b.img, b.offset, b.scale))
    }
}

impl effectcraft_render::FxTarget for GpuFx<'_, '_> {
    fn gpu(&mut self, steps: &[FxStep]) -> bool {
        let Some(b) = &self.b else { return false };
        let mut cur = GBuf { img: b.img.clone(), offset: b.offset, scale: b.scale };
        self.e.take_missing();
        for step in steps {
            let Some(next) = apply(self.e, step.spec.id, &step.ctx, cur) else { return false };
            self.e.mem_gate();
            // A kernel the device couldn't build: the effects render on the CPU (#613).
            if self.e.take_missing() {
                return false;
            }
            cur = next;
            if let Some(l) = self.levels {
                cur.img = ops::quantize(self.e, &cur.img, l);
            }
        }
        self.b = Some(cur);
        true
    }

    fn bundle(&mut self, effect: &effectcraft_effects::effect_runtime::PreparedEffect, ctx: &EffectCtx<'_>) -> bool {
        let Some(current) = self.b.as_ref().map(|b| GBuf {
            img: b.img.clone(), offset: b.offset, scale: b.scale,
        }) else { return false };
        match run_bundle(self.e, effect, ctx, current, self.levels) {
            Some(output) => { self.b = Some(output); true }
            None => false,
        }
    }

    fn cpu(&mut self, f: &mut dyn FnMut(Buf) -> Buf) {
        let Some(b) = self.b.take() else { return };
        let Some(img) = self.e.download(&b.img) else { return };
        let out = f(Buf { img, offset: b.offset, scale: b.scale });
        self.b = self.e.g.upload_image(&out.img).map(|img| GBuf { img, offset: out.offset, scale: out.scale });
    }

    /// GBuf::cover, like `pad`: a bigger texture with the old one copied into place, no
    /// readback. A region the device can't allocate leaves the buffer as it is.
    fn cover(&mut self, size: [f64; 2]) {
        let Some(mut b) = self.b.take() else { return };
        let keep = (b.img.clone(), b.offset);
        if b.cover(self.e, size).is_none() {
            (b.img, b.offset) = keep;
        }
        self.b = Some(b);
    }

    /// [`effectcraft_effects::Buf::align`] on the device: a texture grown left/top, the old one
    /// copied in. A size the device can't allocate leaves the buffer as it is.
    fn align(&mut self, size: [f64; 2]) {
        let Some(b) = self.b.take() else { return };
        let out = match effectcraft_effects::align_plan(b.offset, b.scale, size, b.img.width, b.img.height) {
            Some((l, t)) if self.e.g.fits(b.img.width + l, b.img.height + t) => {
                let img = self.e.image(b.img.width + l, b.img.height + t);
                self.e.copy_into(&b.img, &img, l, t);
                GBuf { img, offset: [b.offset[0] + l as f64, b.offset[1] + t as f64], scale: b.scale }
            }
            _ => b,
        };
        self.b = Some(out);
    }
}

fn apply(e: &mut Enc, id: &str, ctx: &EffectCtx, b: GBuf) -> Option<GBuf> {
    // Controls the kernels do not implement render on the CPU.
    if !effectcraft_effects::catalog::gpu_supported(id, ctx) {
        return None;
    }
    match id {
        "ec.blur.gaussian" => gaussian(e, ctx, b),
        "ec.blur.fastbox" => box_blur(e, ctx, b),
        "ec.blur.directional" => directional(e, ctx, b),
        "ec.stylize.glow" if crate::fx_stylize::glow_extra(ctx) => crate::fx_stylize::glow(e, ctx, b),
        "ec.distort.transform" if crate::fx_stylize::transform_blur(ctx) => crate::fx_stylize::transform(e, ctx, b),
        "ec.stylize.glow" => glow(e, ctx, b),
        "ec.perspective.dropshadow" => drop_shadow(e, ctx, b),
        "ec.distort.transform" => transform(e, ctx, b),
        "ec.color.curves" => curves(e, ctx, b),
        "ec.color.huesaturation" if !effectcraft_effects::huesat_ranges_identity(ctx) => crate::fx_tone::hue_saturation(e, ctx, b),
        "ec.color.levels" if !effectcraft_effects::levels_channels_identity(ctx) => crate::fx_tone::levels(e, ctx, b),
        "ec.channel.invert" if (4..=11).contains(&ctx.params.e("channel")) => crate::fx_tone::invert(e, ctx, b),
        "ec.noise.fractal" if crate::fx_noise::fractal_extra(ctx) => crate::fx_noise::fractal(e, ctx, b, false),
        _ if id.starts_with("ec.control.") => Some(b),
        _ if crate::fx_color::IDS.contains(&id) => crate::fx_color::apply(e, id, ctx, b),
        _ if crate::fx_distort::IDS.contains(&id) => crate::fx_distort::apply(e, id, ctx, b),
        _ if crate::fx_generate::IDS.contains(&id) => crate::fx_generate::apply(e, id, ctx, b),
        _ if crate::fx_key::IDS.contains(&id) => crate::fx_key::apply(e, id, ctx, b),
        _ if crate::fx_stylize::IDS.contains(&id) => crate::fx_stylize::apply(e, id, ctx, b),
        _ if crate::fx_noise::IDS.contains(&id) => crate::fx_noise::apply(e, id, ctx, b),
        _ if crate::fx_tone::IDS.contains(&id) => crate::fx_tone::apply(e, id, ctx, b),
        _ if crate::fx_warp::IDS.contains(&id) => crate::fx_warp::apply(e, id, ctx, b),
        _ if crate::fx_extra::IDS.contains(&id) => crate::fx_extra::apply(e, id, ctx, b),
        _ if crate::fx_depth::IDS.contains(&id) => crate::fx_depth::apply(e, id, ctx, b),
        _ if crate::fx_lut::IDS.contains(&id) => crate::fx_lut::apply(e, id, ctx, b),
        _ if crate::fx_sim::IDS.contains(&id) => crate::fx_sim::apply(e, id, ctx, b),
        _ if crate::fx_particles::IDS.contains(&id) => crate::fx_particles::apply(e, id, ctx, b),
        _ if crate::fx_vr::IDS.contains(&id) => crate::fx_vr::apply(e, id, ctx, b),
        _ if crate::fx_light::IDS.contains(&id) => crate::fx_light::apply(e, id, ctx, b),
        _ if crate::fx_transition::IDS.contains(&id) => crate::fx_transition::apply(e, id, ctx, b),
        _ if crate::fx_text::IDS.contains(&id) => crate::fx_text::apply(e, id, ctx, b),
        _ if crate::fx_time::IDS.contains(&id) => crate::fx_time::apply(e, id, ctx, b),
        _ if crate::fx_pixel2::IDS.contains(&id) => crate::fx_pixel2::apply(e, id, ctx, b),
        _ if crate::fx_gen2::IDS.contains(&id) => crate::fx_gen2::apply(e, id, ctx, b),
        _ => pointwise(e, id, ctx, b),
    }
}

// ---------------------------------------------------------------- blurs

/// raster::blur::box_radii.
pub(crate) fn box_radii(sigma: f64, n: usize) -> Vec<usize> {
    if sigma <= 0.0 {
        return vec![0; n];
    }
    let w_ideal = (12.0 * sigma * sigma / n as f64 + 1.0).sqrt();
    let mut wl = w_ideal.floor() as i64;
    if wl % 2 == 0 {
        wl -= 1;
    }
    let wu = wl + 2;
    let m_ideal = (12.0 * sigma * sigma - (n as i64 * wl * wl) as f64 - 4.0 * n as f64 * wl as f64 - 3.0 * n as f64) / (-4.0 * wl as f64 - 4.0);
    let m = m_ideal.round() as i64;
    (0..n as i64).map(|i| (((if i < m { wl } else { wu }) - 1) / 2).max(0) as usize).collect()
}

/// Horizontal passes with radii `rx`, then vertical passes with radii `ry` (raster::blur).
pub(crate) fn box_passes(e: &mut Enc, img: &GpuImage, rx: &[usize], ry: &[usize], repeat: bool) -> GpuImage {
    let mut cur = img.clone();
    let passes = rx.iter().map(|&r| (false, r)).chain(ry.iter().map(|&r| (true, r))).filter(|p| p.1 > 0);
    for (vertical, r) in passes {
        let block = if vertical { (4 * r).clamp(32, 256) } else { 256 } as u32;
        let (lines, n) = if vertical { (cur.width, cur.height) } else { (cur.height, cur.width) };
        let mut p = Params::default();
        p.u[0] = [r as u32, repeat as u32, block, 0];
        let out = e.scratch(cur.width, cur.height);
        e.dispatch(
            if vertical { "box_v" } else { "box_h" },
            &p,
            crate::context::KernelImages { src: &cur, aux: None, out: &out },
            None,
            (lines.div_ceil(64), n.div_ceil(block)),
        );
        cur = out;
    }
    cur
}

/// raster::gaussian_blur (3 box passes per axis).
pub(crate) fn gaussian_blur(e: &mut Enc, img: &GpuImage, sx: f64, sy: f64, repeat: bool) -> GpuImage {
    let rx = if sx > 0.05 { box_radii(sx, 3) } else { vec![] };
    let ry = if sy > 0.05 { box_radii(sy, 3) } else { vec![] };
    box_passes(e, img, &rx, &ry, repeat)
}

fn dims_xy(dim: u32) -> (f64, f64) {
    match dim {
        1 => (1.0, 0.0),
        2 => (0.0, 1.0),
        _ => (1.0, 1.0),
    }
}

fn gaussian(e: &mut Enc, ctx: &EffectCtx, mut b: GBuf) -> Option<GBuf> {
    let s = ctx.params.f("blurriness").max(0.0) * 0.5 * b.scale;
    if s <= 0.0 {
        return Some(b);
    }
    let (kx, ky) = dims_xy(ctx.params.e("dimensions"));
    // Small sigmas use the CPU's sampled kernel (#1939).
    if effectcraft_raster::gaussian_is_exact(s * kx, s * ky) {
        return None;
    }
    let repeat = ctx.params.b("repeatEdge");
    if !repeat && !ctx.adjustment {
        b.pad(e, (s * 3.0).ceil() as u32)?;
    } else if repeat && !ctx.adjustment {
        // The edge it repeats is the layer's, not the painted content's (#1205).
        b.cover(e, ctx.layer_size)?;
    }
    b.img = gaussian_blur(e, &b.img, s * kx, s * ky, repeat || ctx.adjustment);
    Some(b)
}

fn box_blur(e: &mut Enc, ctx: &EffectCtx, mut b: GBuf) -> Option<GBuf> {
    let radius = (ctx.params.f("radius") * b.scale).max(0.0);
    // Fractional radii blend two integer radii on the CPU (#1939).
    if radius - radius.floor() >= 1e-4 {
        return None;
    }
    let r = radius.floor() as usize;
    if r == 0 {
        return Some(b);
    }
    let it = ctx.params.f("iterations").round().clamp(1.0, 50.0) as usize;
    let (kx, ky) = dims_xy(ctx.params.e("dimensions"));
    let repeat = ctx.params.b("repeatEdge");
    if !repeat && !ctx.adjustment {
        b.pad(e, (r * it) as u32 + 1)?;
    } else if repeat && !ctx.adjustment {
        // The edge it repeats is the layer's, not the painted content's (#1205).
        b.cover(e, ctx.layer_size)?;
    }
    b.img = box_passes(e, &b.img, &vec![r * kx as usize; it], &vec![r * ky as usize; it], repeat || ctx.adjustment);
    Some(b)
}

fn directional(e: &mut Enc, ctx: &EffectCtx, mut b: GBuf) -> Option<GBuf> {
    let len = ctx.params.f("length") * b.scale;
    if len < 0.5 {
        return Some(b);
    }
    if !ctx.adjustment {
        b.pad(e, len.ceil() as u32 + 1)?;
    }
    let a = ctx.params.f("direction").to_radians();
    let n = (len.ceil() as usize * 2 + 1).clamp(3, 257);
    let mut p = Params::default();
    p.f[0] = [a.sin() as f32, -a.cos() as f32, len as f32, n as f32];
    let out = e.scratch(b.img.width, b.img.height);
    e.pixels("directional", &p, &b.img, None, &out, None);
    b.img = out;
    Some(b)
}

fn glow(e: &mut Enc, ctx: &EffectCtx, mut b: GBuf) -> Option<GBuf> {
    // Other Glow Operations and the Arbitrary Map render on the CPU.
    if ctx.params.e("colors") == 2 || effectcraft_effects::glow_operation(ctx) != effectcraft_color::BlendMode::Add {
        return None;
    }
    let thr = ctx.params.f("threshold") as f32 / 100.0;
    let radius = ctx.params.f("radius") * b.scale;
    let intensity = ctx.params.f("intensity") as f32;
    let use_colors = ctx.params.e("colors") == 1;
    let ca = ctx.params.color("colorA");
    let cb = ctx.params.color("colorB");
    let (kx, ky) = dims_xy(ctx.params.e("glowDimensions"));
    if !ctx.adjustment {
        b.pad(e, (radius * 1.5).ceil() as u32 + 2)?;
    }
    let mut p = Params::default();
    p.u[0] = [use_colors as u32, (ctx.params.e("based") == 0) as u32, ctx.params.e("colorLooping"), 0];
    p.f[0] = [thr, ctx.params.f("colorLoops") as f32, (ctx.params.f("colorPhase") / 360.0) as f32, ctx.params.f("abMidpoint") as f32 / 100.0];
    p.f[1] = ca;
    p.f[2] = cb;
    let bright = e.image(b.img.width, b.img.height);
    e.pixels("glow_bright", &p, &b.img, None, &bright, None);
    let s = effectcraft_effects::glow_sigma(radius);
    let blurred = gaussian_blur(e, &bright, s * kx, s * ky, false);
    let mut p = Params::default();
    p.u[0][0] = ctx.params.e("operation").min(2);
    p.u[0][1] = (ctx.params.e("based") == 0) as u32;
    p.f[0][0] = intensity;
    let out = e.scratch(b.img.width, b.img.height);
    e.pixels("glow_combine", &p, &b.img, Some(&blurred), &out, None);
    b.img = out;
    Some(b)
}

fn drop_shadow(e: &mut Enc, ctx: &EffectCtx, mut b: GBuf) -> Option<GBuf> {
    let color = ctx.params.color("color");
    let opacity = ctx.params.f("opacity") as f32 / 100.0;
    let dir = ctx.params.f("direction").to_radians();
    let dist = ctx.params.f("distance") * b.scale;
    let soft = ctx.params.f("softness") * b.scale;
    let only = ctx.params.b("shadowOnly");
    let pad = (dist + soft * 1.5).ceil() as u32 + 2;
    if !ctx.adjustment {
        b.pad(e, pad)?;
    }
    let (dx, dy) = (dir.sin() * dist, -dir.cos() * dist);
    let mut p = Params::default();
    p.f[0] = color;
    p.f[1] = [opacity, dx as f32, dy as f32, 0.0];
    let mut sh = e.image(b.img.width, b.img.height);
    e.pixels("shadow_make", &p, &b.img, None, &sh, None);
    if soft > 0.0 {
        sh = gaussian_blur(e, &sh, soft / 2.0, soft / 2.0, false);
    }
    if !only {
        let out = e.scratch(b.img.width, b.img.height);
        e.pixels("shadow_combine", &Params::default(), &sh, Some(&b.img), &out, None);
        sh = out;
    }
    b.img = sh;
    Some(b)
}

fn transform(e: &mut Enc, ctx: &EffectCtx, mut b: GBuf) -> Option<GBuf> {
    // Motion blur (shutter angle) renders on the CPU.
    if ctx.env.host.is_some() && effectcraft_effects::transform_shutter(ctx).is_some() {
        return None;
    }
    let opacity = ctx.params.f("opacity") as f32 / 100.0;
    // As distort::transform: After Effects' matrix, drawn outside the layer's bounds.
    if !ctx.adjustment {
        let m = effectcraft_effects::transform_matrix_px(ctx.params, |p| b.to_px(p));
        let sides = effectcraft_effects::transform_grow(&[m], b.img.width, b.img.height);
        b.pad_sides(e, sides)?;
    }
    let m = effectcraft_effects::transform_matrix_px(ctx.params, |p| b.to_px(p));
    let sampling = if ctx.params.e("sampling") == 1 { Sampling::Bicubic } else { Sampling::Bilinear };
    let empty = e.image(b.img.width, b.img.height);
    b.img = ops::warp(e, &empty, &b.img, &m, ops::WarpOptions { sampling, mode: effectcraft_color::BlendMode::Normal, opacity, seed: 0 }, None);
    Some(b)
}

// ---------------------------------------------------------------- per-pixel

fn curves(e: &mut Enc, ctx: &EffectCtx, b: GBuf) -> Option<GBuf> {
    let parsed = ["rgb", "red", "green", "blue", "alpha"].map(|id| effectcraft_effects::Curve::parse_natural(ctx.params.s(id)));
    if parsed.iter().all(Option::is_none) {
        return Some(b);
    }
    let mut data = vec![];
    let mut offs = [-1.0f32; 5];
    for (i, c) in parsed.iter().enumerate() {
        let Some(c) = c else { continue };
        let (xs, ys, ms, lut) = c.tables();
        offs[i] = data.len() as f32;
        data.push(xs.len() as f32);
        data.extend_from_slice(xs);
        data.extend_from_slice(ys);
        data.extend_from_slice(ms);
        data.extend_from_slice(lut);
    }
    let buf = e.data(&data);
    let mut p = Params::default();
    p.u[0][0] = 8;
    p.f[0] = [offs[0], offs[1], offs[2], offs[3]];
    p.f[1][0] = offs[4];
    let out = e.scratch(b.img.width, b.img.height);
    e.pixels("pointwise", &p, &b.img, None, &out, Some(&buf));
    Some(GBuf { img: out, ..b })
}

fn rgb(c: [f32; 4]) -> [f32; 4] {
    [c[0], c[1], c[2], 0.0]
}

fn pointwise(e: &mut Enc, id: &str, ctx: &EffectCtx, b: GBuf) -> Option<GBuf> {
    let f = |k: &str| ctx.params.f(k);
    let mut p = Params::default();
    match id {
        "ec.color.tint" => {
            p.u[0][0] = 1;
            p.f[0] = rgb(ctx.params.color("black"));
            p.f[1] = rgb(ctx.params.color("white"));
            p.f[2][0] = f("amount") as f32 / 100.0;
        }
        "ec.color.brightnesscontrast" => {
            let br = f("brightness") as f32 / 100.0;
            let ct = f("contrast") as f32 / 100.0;
            let k = if ct >= 0.0 { 1.0 / (1.0 - ct * 0.99) } else { 1.0 + ct };
            let legacy = ctx.params.b("useLegacy");
            // Mode: 0 = identity, 1 = legacy linear, 2 = tone curves (see `bc_modern`).
            let mode = if br == 0.0 && ct == 0.0 {
                0
            } else if legacy {
                1
            } else {
                2
            };
            p.u[0] = [2, mode, 0, 0];
            p.f[0] = [br, k, ct, 0.0];
        }
        "ec.color.huesaturation" => {
            // Colour ranges (Channel Control) render on the CPU.
            if !effectcraft_effects::huesat_ranges_identity(ctx) {
                return None;
            }
            p.u[0] = [3, ctx.params.b("colorize") as u32, 0, 0];
            p.f[0] = [f("hue") as f32 / 360.0, f("saturation") as f32 / 100.0, f("lightness") as f32 / 100.0, 0.0];
            p.f[1] = [f("colorizeHue") as f32 / 360.0, f("colorizeSaturation") as f32 / 100.0, f("colorizeLightness") as f32 / 100.0, 0.0];
        }
        "ec.color.levels" => {
            // Red / Green / Blue / Alpha controls render on the CPU.
            if !effectcraft_effects::levels_channels_identity(ctx) {
                return None;
            }
            let (clip_b, clip_w) = effectcraft_effects::levels_clip(ctx);
            p.u[0] = [4, clip_b as u32, clip_w as u32, 0];
            p.f[0] = [f("inBlack") as f32, f("inWhite") as f32, f("gamma").max(0.01) as f32, f("outBlack") as f32];
            p.f[1][0] = f("outWhite") as f32;
        }
        "ec.color.exposure" => {
            let s = effectcraft_effects::exposure_settings(ctx);
            p.u[0] = [5, ctx.params.b("bypassLinearLight") as u32, 0, 0];
            for i in 0..3 {
                p.f[0][i] = s[i].0;
                p.f[1][i] = s[i].1;
                p.f[2][i] = s[i].2;
            }
        }
        "ec.channel.invert" => {
            // The shader does the RGB channels and Alpha; HLS / YIQ inversions run on the CPU.
            let ch = match ctx.params.e("channel") {
                c @ 0..=3 => c,
                effectcraft_effects::INVERT_ALPHA => 4,
                _ => return None,
            };
            p.u[0] = [6, ch, 0, 0];
            p.f[0][0] = 1.0 - f("blend") as f32 / 100.0;
        }
        "ec.generate.fill" => {
            // Fill Mask / All Masks render on the CPU.
            if effectcraft_effects::fill_uses_masks(ctx) {
                return None;
            }
            p.u[0] = [7, ctx.params.b("invert") as u32, 0, 0];
            p.f[0] = ctx.params.color("color");
            p.f[1][0] = f("opacity") as f32 / 100.0;
        }
        "ec.generate.gradientramp" => {
            let s = b.to_px(ctx.params.v2("start"));
            let en = b.to_px(ctx.params.v2("end"));
            let (dx, dy) = (en.0 - s.0, en.1 - s.1);
            let len2 = (dx * dx + dy * dy).max(1e-9);
            p.u[0] = [9, (ctx.params.e("shape") == 1) as u32, ctx.seed, 0];
            p.f[0] = [s.0 as f32, s.1 as f32, en.0 as f32, en.1 as f32];
            p.f[1] = rgb(ctx.params.color("startColor"));
            p.f[2] = rgb(ctx.params.color("endColor"));
            p.f[3] = [len2 as f32, f("scatter") as f32 / 512.0, f("blend") as f32 / 100.0, 0.0];
        }
        "ec.noise.fractal" => {
            // The shader covers Soft Linear noise, the Basic / Turbulent Smooth / Turbulent Basic
            // types, all Overflow modes, independent width / height scaling, Sub Influence and Sub
            // Scaling, and the None / Normal blending modes; anything else renders on the CPU.
            let pr = ctx.params;
            let kind = pr.e("fractalType");
            let mode = pr.e("blendingMode");
            let sub_offset = pr.v2("subSettings/subOffset");
            if pr.e("noiseType") != 2
                || kind > 2
                || mode > 1
                || pr.b("evolutionOptions/cycleEvolution")
                || pr.b("transform/perspectiveOffset")
                || f("subSettings/subRotation") != 0.0
                || (!pr.b("subSettings/centerSubscale") && sub_offset != [0.0, 0.0])
            {
                return None;
            }
            let octaves = f("complexity").clamp(1.0, 20.0);
            let (sr, cr) = (f("transform/rotation") as f32).to_radians().sin_cos();
            let (ox, oy) = b.to_px(pr.v2("transform/offset"));
            let s = f("transform/scale");
            let (sw, sh) = if pr.b("transform/uniformScaling") { (s, s) } else { (f("transform/scaleWidth"), f("transform/scaleHeight")) };
            let sub = (f("subSettings/subScaling") / 100.0).clamp(0.1, 1.0);
            p.u[0] = [10, kind, octaves.ceil() as u32, f("evolutionOptions/seed") as u32 ^ 0x51ed];
            p.u[1] = [pr.b("invert") as u32, pr.e("overflow"), mode, 0];
            p.f[0] = [
                f("contrast") as f32 / 100.0,
                f("brightness") as f32 / 100.0,
                (sw * effectcraft_effects::NOISE_CELL * b.scale).max(1.0) as f32,
                (octaves - octaves.floor()) as f32,
            ];
            p.f[1] = [ox as f32, oy as f32, sr, cr];
            p.f[2] = [
                f("evolution") as f32 / 360.0,
                f("blend") as f32 / 100.0,
                (f("opacity") as f32 / 100.0).clamp(0.0, 1.0),
                (sh * effectcraft_effects::NOISE_CELL * b.scale).max(1.0) as f32,
            ];
            p.f[3] = [(f("subSettings/subInfluence") as f32 / 100.0).clamp(0.0, 1.0), 1.0 / sub as f32, 0.0, 0.0];
        }
        _ => return None,
    }
    let out = e.scratch(b.img.width, b.img.height);
    e.pixels("pointwise", &p, &b.img, None, &out, None);
    Some(GBuf { img: out, ..b })
}

#[cfg(test)]
mod glsl_texture_binding_translation_tests {
    use super::bundle_shader_bindings;

    #[test]
    fn translated_glsl_sampler2d_exposes_one_bindable_texture_pair() {
        let source = r#"#version 300 es
            precision highp float;
            uniform sampler2D inputImg;
            in vec2 acScreenNorm;
            out vec4 fragColor;
            void main() { fragColor = texture(inputImg, acScreenNorm); }
        "#;
        let wgsl = crate::effect_bundle_shader::compile_glsl_to_wgsl(
            source, crate::effect_bundle_shader::GlslStage::Fragment,
        ).expect("GLSL input sampler should translate");
        assert!(
            bundle_shader_bindings(&wgsl).is_some(),
            "translated shader must expose one texture/sampler pair: {wgsl}"
        );
    }
}

#[cfg(test)]
mod api_v2_bundle_binding_tests {
    use super::{
        audio_spectrum_image, bundle_builtin_uniform_supported, bundle_fragment_output_count,
        bundle_shader_bindings, encode_bundle_uniform_value, layer_to_screen_components,
        parse_audio_spectrum_texture_source, parse_layer_texture_source,
    };

    #[test]
    fn reflects_two_dense_fragment_color_outputs() {
        let source = r#"#version 300 es
            precision highp float;
            out vec4 primaryColor;
            out vec4 auxiliaryColor;
            void main() {
                primaryColor = vec4(0.25, 0.5, 0.75, 1.0);
                auxiliaryColor = vec4(0.75, 0.25, 0.25, 1.0);
            }
        "#;
        let wgsl = crate::effect_bundle_shader::compile_glsl_to_wgsl(
            source, crate::effect_bundle_shader::GlslStage::Fragment,
        ).expect("two declared GLSL outputs should translate to WGSL fragment outputs");
        assert_eq!(bundle_fragment_output_count(&wgsl), Some(2), "translated WGSL: {wgsl}");
    }

    #[test]
    fn rejects_sparse_fragment_output_locations() {
        let wgsl = r#"
            struct FragmentOut {
                @location(0) primary: vec4<f32>,
                @location(2) auxiliary: vec4<f32>,
            };
            @fragment
            fn main() -> FragmentOut {
                var output: FragmentOut;
                output.primary = vec4<f32>(0.0);
                output.auxiliary = vec4<f32>(1.0);
                return output;
            }
        "#;
        assert_eq!(bundle_fragment_output_count(wgsl), None);
    }

    #[test]
    fn rejects_non_finite_and_out_of_range_uniform_values() {
        assert!(encode_bundle_uniform_value(naga::ScalarKind::Float, f64::NAN).is_none());
        assert!(encode_bundle_uniform_value(naga::ScalarKind::Float, f64::INFINITY).is_none());
        assert!(encode_bundle_uniform_value(naga::ScalarKind::Float, f32::MAX as f64 * 2.0).is_none());
        assert!(encode_bundle_uniform_value(naga::ScalarKind::Sint, 1.5).is_none());
        assert!(encode_bundle_uniform_value(naga::ScalarKind::Sint, i32::MAX as f64 + 1.0).is_none());
        assert!(encode_bundle_uniform_value(naga::ScalarKind::Uint, -1.0).is_none());
        assert!(encode_bundle_uniform_value(naga::ScalarKind::Uint, u32::MAX as f64 + 1.0).is_none());
    }

    #[test]
    fn encodes_valid_float_and_integer_uniform_values() {
        assert_eq!(
            encode_bundle_uniform_value(naga::ScalarKind::Float, 1.25),
            Some(1.25f32.to_ne_bytes())
        );
        assert_eq!(
            encode_bundle_uniform_value(naga::ScalarKind::Sint, -7.0),
            Some((-7i32).to_ne_bytes())
        );
        assert_eq!(
            encode_bundle_uniform_value(naga::ScalarKind::Uint, 7.0),
            Some(7u32.to_ne_bytes())
        );
    }

    #[test]
    fn parses_explicit_layer_texture_sources_without_accepting_malformed_ids() {
        assert_eq!(parse_layer_texture_source("layer:42"), Some((42, false)));
        assert_eq!(parse_layer_texture_source("layer_masks:9001"), Some((9001, true)));
        assert_eq!(parse_layer_texture_source("layer:0"), Some((0, false)));
        assert_eq!(parse_layer_texture_source("layer:"), None);
        assert_eq!(parse_layer_texture_source("layer:abc"), None);
        assert_eq!(parse_layer_texture_source("layer:-1"), None);
        assert_eq!(parse_layer_texture_source("layer_masks:12x"), None);
        assert_eq!(parse_layer_texture_source("audio:42"), None);
    }

    #[test]
    fn accepts_one_explicit_sampled_image_and_sampler() {
        let source = r#"
            @group(0) @binding(0) var inputImg: texture_2d<f32>;
            @group(0) @binding(1) var inputImg_sampler: sampler;
            @fragment fn main(@location(0) uv: vec2<f32>) -> @location(0) vec4<f32> {
                return textureSample(inputImg, inputImg_sampler, uv);
            }
        "#;
        let bindings = bundle_shader_bindings(source).expect("sampled input bindings");
        assert_eq!(bindings.textures.len(), 1);
        assert_eq!((bindings.textures[0].texture, bindings.textures[0].sampler), (0, 1));
    }

    #[test]
    fn reflects_multiple_named_texture_sampler_pairs() {
        let source = r#"
            @group(0) @binding(0) var inputImg: texture_2d<f32>;
            @group(0) @binding(1) var inputImg_sampler: sampler;
            @group(0) @binding(2) var meio: texture_2d<f32>;
            @group(0) @binding(3) var meio_sampler: sampler;
            @fragment fn main(@location(0) uv: vec2<f32>) -> @location(0) vec4<f32> {
                return textureSample(inputImg, inputImg_sampler, uv)
                    + textureSample(meio, meio_sampler, uv);
            }
        "#;
        let bindings = bundle_shader_bindings(source).expect("two declared texture inputs");
        assert_eq!(bindings.textures.len(), 2);
        assert!(bindings.textures.iter().any(|binding|
            binding.name == "inputImg" && binding.texture == 0 && binding.sampler == 1
        ));
        assert!(bindings.textures.iter().any(|binding|
            binding.name == "meio" && binding.texture == 2 && binding.sampler == 3
        ));
    }

    #[test]
    fn reflects_scalar_vector_uniforms_for_parameter_packing() {
        let source = r#"
            @group(0) @binding(0) var inputImg: texture_2d<f32>;
            @group(0) @binding(1) var inputImg_sampler: sampler;
            @group(0) @binding(2) var<uniform> effect_params: vec4<f32>;
            @fragment fn main(@location(0) uv: vec2<f32>) -> @location(0) vec4<f32> {
                return textureSample(inputImg, inputImg_sampler, uv) * effect_params;
            }
        "#;
        let bindings = bundle_shader_bindings(source).expect("typed uniform bindings");
        assert_eq!(bindings.uniforms.len(), 1);
        assert_eq!(bindings.uniforms[0].fields[0].name, "effect_params");
        assert_eq!(bindings.uniforms[0].fields[0].components, 4);
    }

    #[test]
    fn reflects_wgsl_struct_uniform_field_offsets_for_packed_parameters() {
        let source = r#"
            struct EffectParams {
                intensity: f32,
                center: vec2<f32>,
                tint: vec4<f32>,
            }
            @group(0) @binding(0) var inputImg: texture_2d<f32>;
            @group(0) @binding(1) var inputImg_sampler: sampler;
            @group(0) @binding(2) var<uniform> effect_params: EffectParams;
            @fragment fn main(@location(0) uv: vec2<f32>) -> @location(0) vec4<f32> {
                return textureSample(inputImg, inputImg_sampler, uv) * effect_params.tint * effect_params.intensity;
            }
        "#;
        let bindings = bundle_shader_bindings(source).expect("structured uniform bindings");
        assert_eq!(bindings.uniforms.len(), 1);
        assert_eq!(bindings.uniforms[0].size, 32);
        let fields = &bindings.uniforms[0].fields;
        assert_eq!(fields.iter().map(|field| (field.name.as_str(), field.offset, field.components)).collect::<Vec<_>>(), vec![
            ("intensity", 0, 1),
            ("center", 8, 2),
            ("tint", 16, 4),
        ]);
    }

    #[test]
    fn reflects_multiple_named_texture_sampler_pairs_for_runtime_binding() {
        let source = r#"
            @group(0) @binding(0) var inputImg: texture_2d<f32>;
            @group(0) @binding(1) var inputImg_sampler: sampler;
            @group(0) @binding(2) var lookupImg: texture_2d<f32>;
            @group(0) @binding(3) var lookupImg_sampler: sampler;
            @fragment fn main(@location(0) uv: vec2<f32>) -> @location(0) vec4<f32> {
                return textureSample(inputImg, inputImg_sampler, uv) + textureSample(lookupImg, lookupImg_sampler, uv);
            }
        "#;
        let bindings = bundle_shader_bindings(source)
            .expect("multiple named texture inputs must be reflected");
        assert_eq!(bindings.textures.len(), 2);
        assert!(bindings.textures.iter().any(|binding|
            binding.name == "inputImg" && binding.texture == 0 && binding.sampler == 1
        ));
        assert!(bindings.textures.iter().any(|binding|
            binding.name == "lookupImg" && binding.texture == 2 && binding.sampler == 3
        ));
    }
    #[test]
    fn parses_audio_spectrum_layer_ids_strictly() {
        assert_eq!(parse_audio_spectrum_texture_source("audio_spectrum:42"), Some(42));
        assert_eq!(parse_audio_spectrum_texture_source("audio_spectrum:0"), Some(0));
        assert_eq!(parse_audio_spectrum_texture_source("audio_spectrum:"), None);
        assert_eq!(parse_audio_spectrum_texture_source("audio_spectrum:-1"), None);
        assert_eq!(parse_audio_spectrum_texture_source("audio_spectrum:abc"), None);
        assert_eq!(parse_audio_spectrum_texture_source("audio:42"), None);
    }

    #[test]
    fn builds_stereo_spectrum_rows_from_audio_samples() {
        const N: usize = 512;
        let mut samples = vec![0.0f32; N * 2];
        let frequency = 10.0f32 * 22_050.0 / N as f32;
        for n in 0..N {
            let wave = (std::f32::consts::TAU * frequency * n as f32 / 22_050.0).sin() * 0.8;
            samples[n * 2] = wave;
            samples[n * 2 + 1] = wave * 0.5;
        }
        let image = audio_spectrum_image(&samples).expect("valid stereo audio window");
        assert_eq!((image.width, image.height), (256, 2));
        let left_peak = (0..256).max_by(|a, b|
            image.data[*a][0].total_cmp(&image.data[*b][0])
        ).expect("left spectrum bins");
        let right_peak = (0..256).max_by(|a, b|
            image.data[256 + *a][0].total_cmp(&image.data[256 + *b][0])
        ).expect("right spectrum bins");
        assert_eq!(left_peak, 10);
        assert_eq!(right_peak, 10);
        assert!(image.data[10][0] > image.data[256 + 10][0]);
        assert!(image.data.iter().all(|pixel| pixel[3] == 1.0));
    }

    #[test]
    fn rejects_incomplete_or_non_finite_audio_windows() {
        assert!(audio_spectrum_image(&vec![0.0; 1023]).is_none());
        let mut samples = vec![0.0f32; 1024];
        samples[17] = f32::NAN;
        assert!(audio_spectrum_image(&samples).is_none());
    }

    #[test]
    fn reflects_mat4_uniform_fields_with_wgsl_column_stride() {
        let source = r#"
            struct EffectParams {
                acLayerToScreen: mat4x4<f32>,
                offset: vec2<f32>,
            }
            @group(0) @binding(0) var inputImg: texture_2d<f32>;
            @group(0) @binding(1) var inputImg_sampler: sampler;
            @group(0) @binding(2) var<uniform> effect_params: EffectParams;
            @fragment fn main(@location(0) uv: vec2<f32>) -> @location(0) vec4<f32> {
                let p = vec4<f32>(uv, 0.0, 1.0) * effect_params.acLayerToScreen;
                return textureSample(inputImg, inputImg_sampler, p.xy + effect_params.offset);
            }
        "#;
        let bindings = bundle_shader_bindings(source).expect("mat4 uniforms are supported");
        assert_eq!(bindings.uniforms.len(), 1);
        assert_eq!(bindings.uniforms[0].size, 80);
        let matrix = bindings.uniforms[0].fields.iter()
            .find(|field| field.name == "acLayerToScreen")
            .expect("matrix field");
        assert_eq!(matrix.matrix, Some((4, 4, 16)));
        let offset = bindings.uniforms[0].fields.iter()
            .find(|field| field.name == "offset")
            .expect("vector field");
        assert_eq!(offset.offset, 64);
        assert_eq!(offset.matrix, None);
    }

    #[test]
    fn recognizes_alight_motion_host_uniforms_for_batch_preflight() {
        assert!(bundle_builtin_uniform_supported("acLayerToScreen"));
        assert!(bundle_builtin_uniform_supported("acLayerSize"));
        assert!(bundle_builtin_uniform_supported("acLayerCenter"));
        assert!(bundle_builtin_uniform_supported("acScreenSize"));
        assert!(!bundle_builtin_uniform_supported("unknownMatrix"));
    }

    #[test]
    fn preserves_projective_terms_in_layer_to_screen_matrix() {
        let packed = layer_to_screen_components([
            [1.0, 0.0, 10.0],
            [0.0, 1.0, 20.0],
            [0.001, 0.002, 1.0],
        ]);
        assert_eq!(&packed[12..16], &[0.001, 0.002, 0.0, 1.0]);
    }

    #[test]
    fn packs_layer_to_screen_for_row_vector_glsl_multiplication() {
        let packed = layer_to_screen_components([
            [2.0, 0.0, 10.0],
            [0.0, 3.0, 20.0],
            [0.0, 0.0, 1.0],
        ]);
        assert_eq!(packed, vec![
            2.0, 0.0, 0.0, 10.0,
            0.0, 3.0, 0.0, 20.0,
            0.0, 0.0, 1.0, 0.0,
            0.0, 0.0, 0.0, 1.0,
        ]);
    }

}
