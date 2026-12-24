//! Explicit texture/sampler binding and ordered render-pass submission for API-v2 effects.
//!
//! The caller owns source texture selection and target lifetime. This module provides
//! a typed texture+sampler bind-group contract and records every pass in order into one command
//! encoder, then submits once. Intermediate outputs become later inputs when the caller builds
//! the later pass's bind group from the earlier pass's target view; no resource is guessed by name.
use std::collections::HashSet;

use crate::effect_bundle_plan::GroupExecutionPlan;

/// One sampled 2D input in a bind group. Binding numbers must match the WGSL shader exactly.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct EffectTextureSlot {
    pub texture_binding: u32,
    pub sampler_binding: u32,
}

/// Optional uniform-buffer binding in the same bind group.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct EffectUniformSlot {
    pub binding: u32,
}

fn validate_texture_slots(
    texture_slots: &[EffectTextureSlot],
    uniform_slot: Option<EffectUniformSlot>,
) -> Result<(), String> {
    let mut used = HashSet::new();
    for slot in texture_slots {
        if slot.texture_binding == slot.sampler_binding {
            return Err(format!("texture and sampler use the same binding {}", slot.texture_binding));
        }
        if !used.insert(slot.texture_binding) || !used.insert(slot.sampler_binding) {
            return Err("duplicate effect binding index".to_owned());
        }
    }
    if let Some(slot) = uniform_slot {
        if !used.insert(slot.binding) {
            return Err(format!("duplicate effect binding {}", slot.binding));
        }
    }
    Ok(())
}

/// Create a fragment-visible bind-group layout for explicit sampled textures and an optional
/// uniform buffer. Texture/sampler pairs use filterable float 2D textures and filtering samplers.
pub fn create_effect_bind_group_layout(
    device: &wgpu::Device,
    texture_slots: &[EffectTextureSlot],
    uniform_slot: Option<EffectUniformSlot>,
) -> Result<wgpu::BindGroupLayout, String> {
    let uniforms: Vec<_> = uniform_slot.into_iter().collect();
    create_effect_bind_group_layout_with_uniforms(device, texture_slots, &uniforms)
}

/// Create a fragment-visible bind-group layout with multiple explicit uniform buffers.
pub fn create_effect_bind_group_layout_with_uniforms(
    device: &wgpu::Device,
    texture_slots: &[EffectTextureSlot],
    uniform_slots: &[EffectUniformSlot],
) -> Result<wgpu::BindGroupLayout, String> {
    create_effect_bind_group_layout_with_options(device, texture_slots, uniform_slots, true)
}

/// Create a layout for filterable or nearest-only float textures, plus typed uniform buffers.
pub fn create_effect_bind_group_layout_with_options(
    device: &wgpu::Device,
    texture_slots: &[EffectTextureSlot],
    uniform_slots: &[EffectUniformSlot],
    filterable: bool,
) -> Result<wgpu::BindGroupLayout, String> {
    validate_texture_slots(texture_slots, None)?;
    let mut used = HashSet::new();
    for slot in uniform_slots {
        if !used.insert(slot.binding) {
            return Err(format!("duplicate effect uniform binding {}", slot.binding));
        }
    }
    for slot in texture_slots {
        if !used.insert(slot.texture_binding) || !used.insert(slot.sampler_binding) {
            return Err("duplicate effect binding index".to_owned());
        }
    }
    let mut entries = Vec::with_capacity(texture_slots.len() * 2 + uniform_slots.len());
    for slot in texture_slots {
        entries.push(wgpu::BindGroupLayoutEntry {
            binding: slot.texture_binding,
            visibility: wgpu::ShaderStages::FRAGMENT,
            ty: wgpu::BindingType::Texture {
                sample_type: wgpu::TextureSampleType::Float { filterable },
                view_dimension: wgpu::TextureViewDimension::D2,
                multisampled: false,
            },
            count: None,
        });
        entries.push(wgpu::BindGroupLayoutEntry {
            binding: slot.sampler_binding,
            visibility: wgpu::ShaderStages::FRAGMENT,
            ty: wgpu::BindingType::Sampler(if filterable { wgpu::SamplerBindingType::Filtering } else { wgpu::SamplerBindingType::NonFiltering }),
            count: None,
        });
    }
    for slot in uniform_slots {
        entries.push(wgpu::BindGroupLayoutEntry {
            binding: slot.binding,
            visibility: wgpu::ShaderStages::FRAGMENT,
            ty: wgpu::BindingType::Buffer {
                ty: wgpu::BufferBindingType::Uniform,
                has_dynamic_offset: false,
                min_binding_size: None,
            },
            count: None,
        });
    }
    entries.sort_by_key(|entry| entry.binding);
    Ok(device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor {
        label: Some("Nova effect input bindings"),
        entries: &entries,
    }))
}

/// Create a render pipeline for an effect fragment shader using the supplied explicit bind-group
/// layouts. WGSL must expose a fragment entry point named "main".
pub fn create_effect_render_pipeline(
    device: &wgpu::Device,
    label: &str,
    fragment_wgsl: &str,
    bind_group_layouts: &[&wgpu::BindGroupLayout],
    target_format: wgpu::TextureFormat,
) -> wgpu::RenderPipeline {
    create_effect_render_pipeline_with_targets(
        device,
        label,
        fragment_wgsl,
        bind_group_layouts,
        &[target_format],
    )
}

/// Create a render pipeline with one color target for each declared GLSL fragment output.
pub fn create_effect_render_pipeline_with_targets(
    device: &wgpu::Device,
    label: &str,
    fragment_wgsl: &str,
    bind_group_layouts: &[&wgpu::BindGroupLayout],
    target_formats: &[wgpu::TextureFormat],
) -> wgpu::RenderPipeline {
    const VERTEX: &str = r#"
        struct VertexOut {
            @builtin(position) position: vec4<f32>,
            @location(0) uv: vec2<f32>,
        };
        @vertex
        fn vs_main(@builtin(vertex_index) index: u32) -> VertexOut {
            var positions = array<vec2<f32>, 3>(
                vec2<f32>(-1.0, -1.0),
                vec2<f32>( 3.0, -1.0),
                vec2<f32>(-1.0,  3.0)
            );
            let position = positions[index];
            var output: VertexOut;
            output.position = vec4<f32>(position, 0.0, 1.0);
            output.uv = vec2<f32>(position.x * 0.5 + 0.5, 0.5 - position.y * 0.5);
            return output;
        }
    "#;
    debug_assert!(!target_formats.is_empty(), "fragment pipeline needs at least one color target");
    let vertex = device.create_shader_module(wgpu::ShaderModuleDescriptor {
        label: Some("Nova effect fullscreen vertex"),
        source: wgpu::ShaderSource::Wgsl(VERTEX.into()),
    });
    let fragment = device.create_shader_module(wgpu::ShaderModuleDescriptor {
        label: Some(label),
        source: wgpu::ShaderSource::Wgsl(fragment_wgsl.into()),
    });
    let layout_entries: Vec<Option<&wgpu::BindGroupLayout>> =
        bind_group_layouts.iter().copied().map(Some).collect();
    let layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
        label: Some(label),
        bind_group_layouts: &layout_entries,
        immediate_size: 0,
    });
    let targets: Vec<Option<wgpu::ColorTargetState>> = target_formats.iter().map(|format| {
        Some(wgpu::ColorTargetState {
            format: *format,
            blend: None,
            write_mask: wgpu::ColorWrites::ALL,
        })
    }).collect();
    device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
        label: Some(label),
        layout: Some(&layout),
        vertex: wgpu::VertexState {
            module: &vertex,
            entry_point: Some("vs_main"),
            compilation_options: Default::default(),
            buffers: &[],
        },
        primitive: Default::default(),
        depth_stencil: None,
        multisample: Default::default(),
        fragment: Some(wgpu::FragmentState {
            module: &fragment,
            entry_point: Some("main"),
            compilation_options: Default::default(),
            targets: &targets,
        }),
        multiview_mask: None,
        cache: None,
    })
}

/// Allocate an intermediate/final effect render target that can be rendered into and sampled
/// by later passes. The caller retains the texture for the lifetime of every referencing bind group.
pub fn create_effect_render_target(
    device: &wgpu::Device,
    label: &str,
    width: u32,
    height: u32,
    format: wgpu::TextureFormat,
) -> Result<wgpu::Texture, String> {
    if width == 0 || height == 0 {
        return Err("effect render target dimensions must be non-zero".to_owned());
    }
    Ok(device.create_texture(&wgpu::TextureDescriptor {
        label: Some(label),
        size: wgpu::Extent3d { width, height, depth_or_array_layers: 1 },
        mip_level_count: 1,
        sample_count: 1,
        dimension: wgpu::TextureDimension::D2,
        format,
        usage: wgpu::TextureUsages::RENDER_ATTACHMENT
            | wgpu::TextureUsages::TEXTURE_BINDING
            | wgpu::TextureUsages::STORAGE_BINDING
            | wgpu::TextureUsages::COPY_SRC
            | wgpu::TextureUsages::COPY_DST,
        view_formats: &[],
    }))
}

/// An allocated target for one scheduled pass. Keeping the texture alongside its view
/// guarantees the resource remains alive while later passes sample it.
pub struct EffectRenderTarget {
    /// Logical manifest target name (or group-scoped final name); later versions may share it.
    pub id: String,
    pub width: u32,
    pub height: u32,
    pub texture: wgpu::Texture,
    pub view: wgpu::TextureView,
}

const MAX_EFFECT_GROUP_TARGET_BYTES: u64 = 128 * 1024 * 1024;

fn validate_effect_group_target_budget(
    plan: &GroupExecutionPlan,
    format: wgpu::TextureFormat,
) -> Result<u64, String> {
    let bytes_per_pixel = match format {
        wgpu::TextureFormat::Rgba32Float => 16u64,
        wgpu::TextureFormat::Rgba16Float => 8u64,
        wgpu::TextureFormat::Rgba8Unorm | wgpu::TextureFormat::Rgba8UnormSrgb => 4u64,
        other => return Err(format!("effect group {} uses unsupported render target format {:?}", plan.group_id, other)),
    };
    let mut total = 0u64;
    for pass in &plan.passes {
        let attachment_count = pass.output_attachment_count as u64;
        let pixels = (pass.output_size.width as u64)
            .checked_mul(pass.output_size.height as u64)
            .ok_or_else(|| format!("effect group {} pass {} target size overflow", plan.group_id, pass.pass_id))?;
        let bytes = pixels
            .checked_mul(bytes_per_pixel)
            .and_then(|value| value.checked_mul(attachment_count))
            .ok_or_else(|| format!("effect group {} pass {} attachment memory overflow", plan.group_id, pass.pass_id))?;
        total = total.checked_add(bytes)
            .ok_or_else(|| format!("effect group {} target memory total overflow", plan.group_id))?;
        if total > MAX_EFFECT_GROUP_TARGET_BYTES {
            return Err(format!(
                "effect group {} needs {} bytes of render targets, exceeding the 128 MiB mobile budget",
                plan.group_id, total
            ));
        }
    }
    Ok(total)
}

/// Allocate every intermediate and final target for a planned group in pass order.
/// Logical intermediate target IDs come from the manifest and may repeat; each pass occurrence
/// still receives its own physical texture version. The final output gets a group-scoped ID.
pub fn allocate_effect_group_targets(
    device: &wgpu::Device,
    plan: &GroupExecutionPlan,
    format: wgpu::TextureFormat,
) -> Result<Vec<Vec<EffectRenderTarget>>, String> {
    validate_effect_group_target_budget(plan, format)?;
    let max_color_attachments = device.limits().max_color_attachments as usize;
    let mut pass_targets = Vec::with_capacity(plan.passes.len());
    for scheduled in &plan.passes {
        if scheduled.output_attachment_count == 0
            || scheduled.output_attachment_count > max_color_attachments
            || scheduled.output_attachment_count > effectcraft_effects::effect_bundle::MAX_EFFECT_COLOR_OUTPUTS
        {
            return Err(format!(
                "effect group {} pass {} needs {} color attachments; this device supports at most {}",
                plan.group_id, scheduled.pass_id, scheduled.output_attachment_count, max_color_attachments
            ));
        }
        let mut output_names = if scheduled.output_target_names.is_empty() {
            vec![format!("{}::final", plan.group_id)]
        } else {
            scheduled.output_target_names.clone()
        };
        if output_names.len() > scheduled.output_attachment_count {
            return Err(format!("effect group {} pass {} declares more logical targets than shader attachments", plan.group_id, scheduled.pass_id));
        }
        while output_names.len() < scheduled.output_attachment_count {
            let index = output_names.len();
            output_names.push(format!("{}::{}::transient_{}", plan.group_id, scheduled.pass_id, index));
        }
        let mut targets = Vec::with_capacity(output_names.len());
        for id in output_names {
            let texture = create_effect_render_target(
                device,
                &format!("Nova effect {} target {}", plan.group_id, id),
                scheduled.output_size.width,
                scheduled.output_size.height,
                format,
            )?;
            let view = texture.create_view(&wgpu::TextureViewDescriptor::default());
            targets.push(EffectRenderTarget {
                id,
                width: scheduled.output_size.width,
                height: scheduled.output_size.height,
                texture,
                view,
            });
        }
        pass_targets.push(targets);
    }
    Ok(pass_targets)
}

/// Create a sampler suitable for the filterable texture binding layout.
pub fn create_effect_sampler(device: &wgpu::Device, filter: wgpu::FilterMode) -> wgpu::Sampler {
    device.create_sampler(&wgpu::SamplerDescriptor {
        label: Some("Nova effect texture sampler"),
        address_mode_u: wgpu::AddressMode::ClampToEdge,
        address_mode_v: wgpu::AddressMode::ClampToEdge,
        address_mode_w: wgpu::AddressMode::ClampToEdge,
        mag_filter: filter,
        min_filter: filter,
        mipmap_filter: match filter {
            wgpu::FilterMode::Nearest => wgpu::MipmapFilterMode::Nearest,
            wgpu::FilterMode::Linear => wgpu::MipmapFilterMode::Linear,
        },
        ..Default::default()
    })
}

/// A concrete texture input. Bindings are explicit and may point to a prior pass's output view.
#[derive(Clone, Copy)]
pub struct EffectTextureInput<'a> {
    pub texture_binding: u32,
    pub sampler_binding: u32,
    pub view: &'a wgpu::TextureView,
    pub sampler: &'a wgpu::Sampler,
}

/// Create a bind group containing the supplied texture/sampler pairs and optional uniform buffer.
/// This is the actual GPU resource binding step; the supplied layout must be the pipeline's
/// matching layout at the requested group index.
pub fn create_effect_bind_group(
    device: &wgpu::Device,
    label: &str,
    layout: &wgpu::BindGroupLayout,
    textures: &[EffectTextureInput<'_>],
    uniform: Option<(u32, &wgpu::Buffer)>,
) -> Result<wgpu::BindGroup, String> {
    let uniforms: Vec<_> = uniform.into_iter().collect();
    create_effect_bind_group_with_uniforms(device, label, layout, textures, &uniforms)
}

/// Create a bind group containing explicit texture/sampler pairs and any number of uniform buffers.
pub fn create_effect_bind_group_with_uniforms(
    device: &wgpu::Device,
    label: &str,
    layout: &wgpu::BindGroupLayout,
    textures: &[EffectTextureInput<'_>],
    uniforms: &[(u32, &wgpu::Buffer)],
) -> Result<wgpu::BindGroup, String> {
    let mut used = HashSet::new();
    let mut entries = Vec::with_capacity(textures.len() * 2 + uniforms.len());
    for input in textures {
        if !used.insert(input.texture_binding) || !used.insert(input.sampler_binding) {
            return Err("duplicate effect texture/sampler resource binding".to_owned());
        }
        entries.push(wgpu::BindGroupEntry {
            binding: input.texture_binding,
            resource: wgpu::BindingResource::TextureView(input.view),
        });
        entries.push(wgpu::BindGroupEntry {
            binding: input.sampler_binding,
            resource: wgpu::BindingResource::Sampler(input.sampler),
        });
    }
    for (binding, buffer) in uniforms {
        if !used.insert(*binding) {
            return Err(format!("duplicate effect bind-group resource binding {binding}"));
        }
        entries.push(wgpu::BindGroupEntry {
            binding: *binding,
            resource: buffer.as_entire_binding(),
        });
    }
    entries.sort_by_key(|entry| entry.binding);
    Ok(device.create_bind_group(&wgpu::BindGroupDescriptor {
        label: Some(label),
        layout,
        entries: &entries,
    }))
}

/// One concrete GPU render pass prepared for ordered command encoding. Output target names
/// are logical buffer identities and may repeat across passes; each draw receives one view per color output.
pub struct EffectPassDraw<'a> {
    pub group_id: &'a str,
    pub id: &'a str,
    pub output_target: Option<&'a str>,
    pub pipeline: &'a wgpu::RenderPipeline,
    pub bind_groups: &'a [(u32, &'a wgpu::BindGroup)],
    pub outputs: &'a [&'a wgpu::TextureView],
    pub clear: Option<wgpu::Color>,
}

/// Validate that executable draws exactly match the planner's pass order and IDs.
fn validate_planned_pass_order(plan: &GroupExecutionPlan, draws: &[EffectPassDraw<'_>]) -> Result<(), String> {
    if plan.passes.len() != draws.len() {
        return Err(format!(
            "effect group {} planned {} passes but received {} executable draws",
            plan.group_id, plan.passes.len(), draws.len()
        ));
    }
    for (scheduled, draw) in plan.passes.iter().zip(draws) {
        if draw.group_id != plan.group_id.as_str() {
            return Err(format!(
                "expected group {} but received group {} for pass {}",
                plan.group_id, draw.group_id, draw.id
            ));
        }
        if scheduled.pass_id.as_str() != draw.id {
            return Err(format!(
                "effect group {} expected pass {} but received {}",
                plan.group_id, scheduled.pass_id, draw.id
            ));
        }
        if scheduled.output_target.as_deref() != draw.output_target {
            return Err(format!(
                "effect group {} pass {} target mismatch: planned {:?}, received {:?}",
                plan.group_id, draw.id, scheduled.output_target, draw.output_target
            ));
        }
        let expected_outputs = scheduled.output_attachment_count;
        if draw.outputs.len() != expected_outputs {
            return Err(format!(
                "effect group {} pass {} planned {} color outputs but received {}",
                plan.group_id, draw.id, expected_outputs, draw.outputs.len()
            ));
        }
    }
    Ok(())
}

/// Execute one planner-produced group. This closes the handoff between metadata scheduling and
/// GPU submission: a caller cannot accidentally submit a differently ordered or partial group.
pub fn encode_planned_effect_group(
    encoder: &mut wgpu::CommandEncoder,
    plan: &GroupExecutionPlan,
    draws: &[EffectPassDraw<'_>],
) -> Result<(), String> {
    validate_planned_pass_order(plan, draws)?;
    encode_effect_pass_chain(encoder, draws)
}

/// Submit one planner-produced group using a dedicated command encoder.
pub fn execute_planned_effect_group(
    device: &wgpu::Device,
    queue: &wgpu::Queue,
    plan: &GroupExecutionPlan,
    draws: &[EffectPassDraw<'_>],
) -> Result<(), String> {
    let mut encoder = device.create_command_encoder(&wgpu::CommandEncoderDescriptor {
        label: Some("Nova multi-pass effect encoder"),
    });
    encode_planned_effect_group(&mut encoder, plan, draws)?;
    queue.submit([encoder.finish()]);
    Ok(())
}

/// Encode and submit an ordered full-screen-triangle pass chain.
///
/// Pass N's output is not magically rebound: construct pass N+1's bind group with the view of
/// pass N's output (or another declared input) and pass it here. All commands are encoded in
/// order and submitted together, so GPU queue ordering preserves producer/consumer dependencies.
pub fn execute_effect_pass_chain(
    device: &wgpu::Device,
    queue: &wgpu::Queue,
    passes: &[EffectPassDraw<'_>],
) -> Result<(), String> {
    let mut encoder = device.create_command_encoder(&wgpu::CommandEncoderDescriptor {
        label: Some("Nova multi-pass effect encoder"),
    });
    encode_effect_pass_chain(&mut encoder, passes)?;
    queue.submit([encoder.finish()]);
    Ok(())
}

/// Encode an ordered chain into the caller's command encoder. This keeps bundle draws ordered
/// with the surrounding compositor's compute/copy work instead of submitting a racing queue
/// operation from inside a frame.
pub fn encode_effect_pass_chain(
    encoder: &mut wgpu::CommandEncoder,
    passes: &[EffectPassDraw<'_>],
) -> Result<(), String> {
    if passes.is_empty() {
        return Err("effect execution contains no render passes".to_owned());
    }
    let mut ids = HashSet::new();
    for pass in passes {
        if pass.id.trim().is_empty() {
            return Err("effect execution contains a pass with an empty id".to_owned());
        }
        if !ids.insert(pass.id) {
            return Err(format!("effect execution contains duplicate pass id {}", pass.id));
        }
        if pass.outputs.is_empty() {
            return Err(format!("effect pass {} has no color output attachments", pass.id));
        }
        let mut groups = HashSet::new();
        for (index, _) in pass.bind_groups {
            if !groups.insert(*index) {
                return Err(format!("effect pass {} binds group {} more than once", pass.id, index));
            }
        }
    }

    for pass in passes {
        {
            let attachments: Vec<Option<wgpu::RenderPassColorAttachment<'_>>> = pass.outputs.iter().map(|view| {
                Some(wgpu::RenderPassColorAttachment {
                    view: *view,
                    depth_slice: None,
                    resolve_target: None,
                    ops: wgpu::Operations {
                        load: pass.clear.map_or(wgpu::LoadOp::Load, wgpu::LoadOp::Clear),
                        store: wgpu::StoreOp::Store,
                    },
                })
            }).collect();
            let mut render = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
                label: Some(pass.id),
                color_attachments: &attachments,
                depth_stencil_attachment: None,
                timestamp_writes: None,
                occlusion_query_set: None,
                multiview_mask: None,
            });
            render.set_pipeline(pass.pipeline);
            for (index, group) in pass.bind_groups {
                render.set_bind_group(*index, *group, &[]);
            }
            render.draw(0..3, 0..1);
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn enforces_mobile_render_target_budget_including_mrt_attachments() {
        let plan = GroupExecutionPlan {
            group_id: "budget".into(),
            passes: vec![
                crate::effect_bundle_plan::ScheduledPass {
                    group_id: "budget".into(),
                    pass_id: "mrt".into(),
                    output_target: Some("left,right".into()),
                    output_target_names: vec!["left".into(), "right".into()],
                    output_attachment_count: 2,
                    output_size: crate::effect_bundle_plan::PassTargetSize { width: 3840, height: 2160 },
                    is_final_output: false,
                },
            ],
        };
        let error = validate_effect_group_target_budget(&plan, wgpu::TextureFormat::Rgba32Float)
            .expect_err("two full-resolution FP32 attachments exceed the mobile budget");
        assert!(error.contains("128 MiB mobile budget"));

        let mut safe_plan = plan;
        safe_plan.passes[0].output_size = crate::effect_bundle_plan::PassTargetSize {
            width: 1280,
            height: 720,
        };
        let safe_bytes = validate_effect_group_target_budget(
            &safe_plan,
            wgpu::TextureFormat::Rgba32Float,
        ).expect("two HD FP32 attachments fit the 128 MiB mobile budget");
        assert_eq!(safe_bytes, 1280 * 720 * 16 * 2);
    }

    #[test]
    fn rejects_texture_sampler_binding_collision() {
        let slots = [EffectTextureSlot { texture_binding: 0, sampler_binding: 0 }];
        assert!(validate_texture_slots(&slots, None).unwrap_err().contains("same binding"));
    }

    #[test]
    fn rejects_duplicate_bindings_across_inputs_and_uniforms() {
        let slots = [
            EffectTextureSlot { texture_binding: 0, sampler_binding: 1 },
            EffectTextureSlot { texture_binding: 2, sampler_binding: 3 },
        ];
        assert!(validate_texture_slots(&slots, Some(EffectUniformSlot { binding: 3 })).is_err());
    }

    #[test]
    fn accepts_explicit_non_overlapping_texture_and_uniform_slots() {
        let slots = [EffectTextureSlot { texture_binding: 0, sampler_binding: 1 }];
        assert!(validate_texture_slots(&slots, Some(EffectUniformSlot { binding: 2 })).is_ok());
    }

    #[test]
    fn rejects_missing_or_reordered_planned_draws() {
        let plan = GroupExecutionPlan {
            group_id: "blur".into(),
            passes: vec![
                crate::effect_bundle_plan::ScheduledPass {
                    group_id: "blur".into(), pass_id: "downsample".into(),
                    output_target: Some("half".into()),
                    output_target_names: vec!["half".into()],
                    output_attachment_count: 1,
                    output_size: crate::effect_bundle_plan::PassTargetSize { width: 10, height: 10 },
                    is_final_output: false,
                },
                crate::effect_bundle_plan::ScheduledPass {
                    group_id: "blur".into(), pass_id: "finish".into(),
                    output_target: None,
                    output_target_names: vec![],
                    output_attachment_count: 1,
                    output_size: crate::effect_bundle_plan::PassTargetSize { width: 20, height: 20 },
                    is_final_output: true,
                },
            ],
        };
        assert!(validate_planned_pass_order(&plan, &[]).unwrap_err().contains("planned 2 passes"));
    }
}


#[cfg(all(test, not(target_arch = "wasm32")))]
mod gpu_texture_handoff_tests {
    use super::*;
    use crate::effect_bundle_plan::{GroupExecutionPlan, PassTargetSize, ScheduledPass};

    /// Exercises real MRT producer attachments -> sampled textures -> consumer on an available adapter.
    /// Headless machines without a wgpu adapter skip; CI can require hardware/software GPU by
    /// setting EFFECTCRAFT_REQUIRE_GPU=1.
    #[test]
    fn second_pass_samples_both_first_pass_mrt_outputs() {
        crate::tests::hold_gpu_lock();
        pollster::block_on(async {
            let instance = wgpu::Instance::new(
                wgpu::InstanceDescriptor::new_without_display_handle().with_env()
            );
            let adapter = match instance.request_adapter(&wgpu::RequestAdapterOptions::default()).await {
                Ok(adapter) => adapter,
                Err(error) => {
                    assert!(
                        !std::env::var("EFFECTCRAFT_REQUIRE_GPU").is_ok_and(|v| v == "1"),
                        "required GPU adapter unavailable: {error}"
                    );
                    eprintln!("multi-pass texture handoff test skipped: no adapter ({error})");
                    return;
                }
            };
            let (device, queue) = match adapter.request_device(&wgpu::DeviceDescriptor::default()).await {
                Ok(pair) => pair,
                Err(error) => {
                    assert!(
                        !std::env::var("EFFECTCRAFT_REQUIRE_GPU").is_ok_and(|v| v == "1"),
                        "required GPU device unavailable: {error}"
                    );
                    eprintln!("multi-pass texture handoff test skipped: no device ({error})");
                    return;
                }
            };

            let validation_scope = device.push_error_scope(wgpu::ErrorFilter::Validation);
            let format = wgpu::TextureFormat::Rgba32Float;
            let plan = GroupExecutionPlan {
                group_id: "texture_handoff".into(),
                passes: vec![
                    ScheduledPass {
                        group_id: "texture_handoff".into(),
                        pass_id: "producer".into(),
                        output_target: Some("intermediate,metadata".into()),
                        output_target_names: vec!["intermediate".into(), "metadata".into()],
                        output_attachment_count: 2,
                        output_size: PassTargetSize { width: 8, height: 8 },
                        is_final_output: false,
                    },
                    ScheduledPass {
                        group_id: "texture_handoff".into(),
                        pass_id: "consumer".into(),
                        output_target: None,
                        output_target_names: vec![],
                        output_attachment_count: 1,
                        output_size: PassTargetSize { width: 8, height: 8 },
                        is_final_output: true,
                    },
                ],
            };
            let targets = allocate_effect_group_targets(&device, &plan, format)
                .expect("all planned render targets allocate");
            assert_eq!(targets.len(), 2);
            assert_eq!(targets[0].len(), 2);
            assert_eq!(targets[0][0].id, "intermediate");
            assert_eq!(targets[0][1].id, "metadata");

            let producer_source = r#"
                struct ProducerOutput {
                    @location(0) primary: vec4<f32>,
                    @location(1) metadata: vec4<f32>,
                };
                @fragment
                fn main() -> ProducerOutput {
                    var output: ProducerOutput;
                    output.primary = vec4<f32>(0.25, 0.5, 0.75, 1.0);
                    output.metadata = vec4<f32>(0.75, 0.25, 0.25, 1.0);
                    return output;
                }
            "#;
            let consumer_source = r#"
                @group(0) @binding(0) var source_texture: texture_2d<f32>;
                @group(0) @binding(1) var source_sampler: sampler;
                @group(0) @binding(2) var second_texture: texture_2d<f32>;
                @group(0) @binding(3) var second_sampler: sampler;
                @group(0) @binding(4) var<uniform> tint: vec4<f32>;
                @fragment
                fn main(@location(0) uv: vec2<f32>) -> @location(0) vec4<f32> {
                    return ((textureSample(source_texture, source_sampler, uv)
                        + textureSample(second_texture, second_sampler, uv)) * 0.5) * tint;
                }
            "#;
            let producer_formats = [format, format];
            let producer = create_effect_render_pipeline_with_targets(
                &device, "producer", producer_source, &[], &producer_formats,
            );
            let texture_slots = [
                EffectTextureSlot { texture_binding: 0, sampler_binding: 1 },
                EffectTextureSlot { texture_binding: 2, sampler_binding: 3 },
            ];
            let uniform_slots = [EffectUniformSlot { binding: 4 }];
            let consumer_layout = create_effect_bind_group_layout_with_options(
                &device, &texture_slots, &uniform_slots, false,
            ).expect("nearest-only multi-texture and uniform consumer layout");
            let consumer = create_effect_render_pipeline(
                &device, "consumer", consumer_source, &[&consumer_layout], format
            );
            let sampler = create_effect_sampler(&device, wgpu::FilterMode::Nearest);
            let handoff = [
                EffectTextureInput {
                    texture_binding: 0,
                    sampler_binding: 1,
                    view: &targets[0][0].view,
                    sampler: &sampler,
                },
                EffectTextureInput {
                    texture_binding: 2,
                    sampler_binding: 3,
                    view: &targets[0][1].view,
                    sampler: &sampler,
                },
            ];
            let tint = device.create_buffer(&wgpu::BufferDescriptor {
                label: Some("consumer tint uniform"),
                size: 16,
                usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
                mapped_at_creation: false,
            });
            queue.write_buffer(&tint, 0, bytemuck::cast_slice(&[1.0f32, 1.0, 1.0, 1.0]));
            let uniform_bindings = [(4, &tint)];
            let consumer_bind_group = create_effect_bind_group_with_uniforms(
                &device, "producer output -> consumer input", &consumer_layout,
                &handoff, &uniform_bindings,
            ).expect("the second pass binds both source textures and its parameter uniform");

            let producer_outputs = [&targets[0][0].view, &targets[0][1].view];
            let consumer_outputs = [&targets[1][0].view];
            let draws = [
                EffectPassDraw {
                    group_id: "texture_handoff",
                    id: "producer",
                    output_target: Some("intermediate,metadata"),
                    pipeline: &producer,
                    bind_groups: &[],
                    outputs: &producer_outputs,
                    clear: Some(wgpu::Color::BLACK),
                },
                EffectPassDraw {
                    group_id: "texture_handoff",
                    id: "consumer",
                    output_target: None,
                    pipeline: &consumer,
                    bind_groups: &[(0, &consumer_bind_group)],
                    outputs: &consumer_outputs,
                    clear: Some(wgpu::Color::BLACK),
                },
            ];

            execute_planned_effect_group(&device, &queue, &plan, &draws)
                .expect("the two passes encode and submit in declared order");
            let _ = device.poll(wgpu::PollType::Wait {
                submission_index: None,
                timeout: Some(std::time::Duration::from_secs(5)),
            });

            // Read back the consumer output and assert that it contains the producer's colour.
            // A validation-only check would miss a broken handoff that rendered black.
            let bytes_per_row = 256u32; // wgpu copy rows are aligned to COPY_BYTES_PER_ROW_ALIGNMENT.
            let readback = device.create_buffer(&wgpu::BufferDescriptor {
                label: Some("Nova multi-pass output readback"),
                size: (bytes_per_row * 8) as u64,
                usage: wgpu::BufferUsages::COPY_DST | wgpu::BufferUsages::MAP_READ,
                mapped_at_creation: false,
            });
            let mut copy_encoder = device.create_command_encoder(&wgpu::CommandEncoderDescriptor {
                label: Some("Nova multi-pass output readback encoder"),
            });
            copy_encoder.copy_texture_to_buffer(
                wgpu::TexelCopyTextureInfo {
                    texture: &targets[1][0].texture,
                    mip_level: 0,
                    origin: wgpu::Origin3d::ZERO,
                    aspect: wgpu::TextureAspect::All,
                },
                wgpu::TexelCopyBufferInfo {
                    buffer: &readback,
                    layout: wgpu::TexelCopyBufferLayout {
                        offset: 0,
                        bytes_per_row: Some(bytes_per_row),
                        rows_per_image: Some(8),
                    },
                },
                wgpu::Extent3d { width: 8, height: 8, depth_or_array_layers: 1 },
            );
            queue.submit([copy_encoder.finish()]);
            let (mapped_tx, mapped_rx) = std::sync::mpsc::channel();
            readback.slice(..).map_async(wgpu::MapMode::Read, move |result| {
                let _ = mapped_tx.send(result);
            });
            let _ = device.poll(wgpu::PollType::Wait {
                submission_index: None,
                timeout: Some(std::time::Duration::from_secs(5)),
            });
            mapped_rx.recv().expect("readback mapping callback").expect("GPU output maps for reading");
            {
                let pixels = readback.slice(..).get_mapped_range().expect("GPU output readback range is available");
                let actual: Vec<f32> = pixels[0..16].chunks_exact(4)
                    .map(|bytes| f32::from_ne_bytes([bytes[0], bytes[1], bytes[2], bytes[3]]))
                    .collect();
                let expected = [0.5f32, 0.375, 0.5, 1.0];
                for (channel, (actual, expected)) in actual.iter().zip(expected).enumerate() {
                    assert!(
                        (actual - expected).abs() <= 0.001,
                        "consumer pixel channel {channel} should preserve producer output: got {actual}, expected {expected}"
                    );
                }
            }
            readback.unmap();

            assert!(
                pollster::block_on(validation_scope.pop()).is_none(),
                "wgpu reported a validation error in the real multi-pass handoff"
            );
        });
    }
}
