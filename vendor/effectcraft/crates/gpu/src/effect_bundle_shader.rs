//! Runtime GLSL validation and WGSL translation for imported effect shaders.
//!
//! This is a compiler bridge only: the returned WGSL still needs a host render pipeline,
//! bind-group layout, uniforms, and pass scheduling before it can draw a frame.
use naga::{back::wgsl, front::glsl, valid::{Capabilities, ValidationFlags, Validator}, ShaderStage};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlslStage {
    Vertex,
    Fragment,
}

impl From<GlslStage> for ShaderStage {
    fn from(stage: GlslStage) -> Self {
        match stage {
            GlslStage::Vertex => ShaderStage::Vertex,
            GlslStage::Fragment => ShaderStage::Fragment,
        }
    }
}

/// Naga's GLSL frontend accepts desktop GLSL, not the GLSL ES 3.00 profile.
/// Normalize the portable ES 3.00 declaration subset into equivalent desktop GLSL 450
/// declarations before parsing. Unsupported declaration forms are left untouched so the
/// compiler fails closed instead of silently changing shader semantics.
fn normalize_glsl_es300_for_naga(source: &str) -> String {
    let is_es300 = source.lines().any(|line| {
        let line = line.trim();
        line == "#version 300 es" || line == "#version 300es"
    });
    if !is_es300 {
        return source.to_owned();
    }

    let mut next_input_location = 0u32;
    let mut next_output_location = 0u32;
    let mut next_texture_binding = 0u32;
    let mut normalized = Vec::with_capacity(source.lines().count());

    for line in source.lines() {
        let trimmed = line.trim();
        if trimmed == "#version 300 es" || trimmed == "#version 300es" {
            normalized.push("#version 450".to_owned());
        } else if trimmed.starts_with("precision ")
            && (trimmed.ends_with(';') || trimmed.ends_with("; //"))
        {
            // Precision statements are mandatory ES syntax but have no desktop GLSL meaning.
        } else if let Some(declaration) = trimmed.strip_prefix("in ") {
            if declaration.ends_with(';') && !declaration.contains('=') {
                normalized.push(format!(
                    "layout(location = {}) in {}",
                    next_input_location, declaration
                ));
                next_input_location += 1;
            } else {
                normalized.push(line.to_owned());
            }
        } else if let Some(declaration) = trimmed.strip_prefix("out ") {
            if declaration.ends_with(';') && !declaration.contains('=') {
                normalized.push(format!(
                    "layout(location = {}) out {}",
                    next_output_location, declaration
                ));
                next_output_location += 1;
            } else {
                normalized.push(line.to_owned());
            }
        } else if let Some(declaration) = trimmed.strip_prefix("uniform sampler2D ") {
            if declaration.ends_with(';') && !declaration.contains('=') {
                normalized.push(format!(
                    "layout(binding = {}) uniform sampler2D {}",
                    next_texture_binding, declaration
                ));
                next_texture_binding += 1;
            } else {
                normalized.push(line.to_owned());
            }
        } else {
            normalized.push(line.to_owned());
        }
    }

    normalized.join("\\n")
}

/// Parse GLSL, validate its IR, and translate it to WGSL for the wgpu backend.
/// The caller must supply the actual stage; guessing a stage can silently change shader semantics.
pub fn compile_glsl_to_wgsl(source: &str, stage: GlslStage) -> Result<String, String> {
    if source.trim().is_empty() {
        return Err("GLSL source is empty".to_owned());
    }
    let normalized_source = normalize_glsl_es300_for_naga(source);
    let options = glsl::Options {
        stage: stage.into(),
        defines: Default::default(),
    };
    let mut frontend = glsl::Frontend::default();
    let module = frontend
        .parse(&options, &normalized_source)
        .map_err(|errors| format!("GLSL parse failed: {errors:?}"))?;
    let info = Validator::new(ValidationFlags::all(), Capabilities::all())
        .validate(&module)
        .map_err(|error| format!("GLSL validation failed: {error}"))?;
    wgsl::write_string(&module, &info, wgsl::WriterFlags::empty())
        .map_err(|error| format!("WGSL translation failed: {error}"))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn translates_a_valid_fragment_shader() {
        let source = r#"#version 450
            layout(location = 0) out vec4 out_color;
            void main() { out_color = vec4(1.0, 0.0, 0.0, 1.0); }
        "#;
        let wgsl = compile_glsl_to_wgsl(source, GlslStage::Fragment)
            .expect("valid GLSL fragment shader translates");
        assert!(wgsl.contains("@fragment"));
    }

    #[test]
    fn parses_a_texture_sampling_es_fragment_for_runtime_binding_work() {
        let source = r#"#version 300 es
            precision highp float;
            uniform sampler2D inputImg;
            in vec2 acScreenNorm;
            out vec4 fragColor;
            void main() { fragColor = texture(inputImg, acScreenNorm); }
        "#;
        let normalized = normalize_glsl_es300_for_naga(source);
        assert!(normalized.contains("#version 450"));
        assert!(!normalized.contains("precision highp"));
        assert!(normalized.contains("layout(location = 0) in vec2 acScreenNorm;"));
        assert!(normalized.contains("layout(location = 0) out vec4 fragColor;"));
        assert!(normalized.contains("layout(binding = 0) uniform sampler2D inputImg;"));

        let result = compile_glsl_to_wgsl(source, GlslStage::Fragment);
        assert!(result.is_ok(), "ES 3.00 texture shader should translate: {result:?}");
        let wgsl = result.unwrap_or_default();
        assert!(wgsl.contains("@fragment"));
        assert!(wgsl.contains("inputImg"));
        assert!(wgsl.contains("@group(0) @binding(0)"));
    }

    #[test]
    fn rejects_empty_shader_source() {
        assert!(compile_glsl_to_wgsl("  ", GlslStage::Fragment)
            .expect_err("empty shader must be rejected")
            .contains("empty"));
    }
}


/// A shader pass compiled from an API-v2 prepared effect. Pass order and render-target
/// metadata are retained for the render host; this function does not submit GPU commands.
#[derive(Clone, Debug, PartialEq)]
pub struct CompiledEffectPass {
    pub id: String,
    pub target: Option<String>,
    pub scale: f32,
    pub wgsl: String,
}

#[derive(Clone, Debug, PartialEq)]
pub struct CompiledEffectGroup {
    pub id: String,
    pub passes: Vec<CompiledEffectPass>,
}

/// Compile every GLSL fragment pass in a prepared API-v2 effect. Failing any pass rejects the
/// whole effect, so the caller cannot accidentally render a partially compiled multi-pass chain.
pub fn compile_prepared_effect(
    effect: &effectcraft_effects::effect_runtime::PreparedEffect,
) -> Result<Vec<CompiledEffectGroup>, String> {
    let effectcraft_effects::effect_runtime::PreparedRenderer::Glsl { groups, .. } = &effect.renderer
    else {
        return Err(format!("effect {} does not use the GLSL renderer", effect.id));
    };

    let mut compiled_groups = Vec::with_capacity(groups.len());
    for group in groups {
        let mut compiled_passes = Vec::with_capacity(group.passes.len());
        for pass in &group.passes {
            let wgsl = compile_glsl_to_wgsl(&pass.source, GlslStage::Fragment)
                .map_err(|error| format!("effect {} pass {}: {error}", effect.id, pass.id))?;
            compiled_passes.push(CompiledEffectPass {
                id: pass.id.clone(),
                target: pass.target.clone(),
                scale: pass.scale,
                wgsl,
            });
        }
        compiled_groups.push(CompiledEffectGroup {
            id: group.id.clone(),
            passes: compiled_passes,
        });
    }
    Ok(compiled_groups)
}


#[cfg(test)]
mod prepared_effect_tests {
    use super::*;
    use effectcraft_effects::effect_runtime::{
        PreparedController, PreparedEffect, PreparedRenderer, PreparedShaderGroup, PreparedShaderPass,
    };
    use crate::effect_bundle_shader::compile_prepared_effect;
    use std::sync::Arc;

    fn prepared(source: &str) -> PreparedEffect {
        PreparedEffect {
            manifest: Arc::new(serde_json::from_value(serde_json::json!({
                "api": 2,
                "id": "nova.test.chain",
                "name": "测试多通道",
                "category": "测试",
                "runtime": {
                    "renderer": {
                        "kind": "glsl",
                        "dialect": "glsl_es300",
                        "groups": [{"id":"main","passes":[{"id":"first","source":"shader.frag"}]}]
                    }
                },
                "license": {"spdx":"MIT","origin":"test"}
            })).expect("API-v2 manifest fixture")),
            id: "nova.test.chain".to_owned(),
            name: "测试多通道".to_owned(),
            category: "测试".to_owned(),
            description: String::new(),
            stage: "image".to_owned(),
            params: Vec::new(),
            textures: Vec::new(),
            thumbnail: None,
            presets: Vec::new(),
            license: effectcraft_effects::effect_bundle::EffectLicense {
                spdx: "MIT".to_owned(),
                origin: "test".to_owned(),
                source_url: None,
                notices: Vec::new(),
            },
            capabilities: Vec::new(),
            hints: Vec::new(),
            review_flags: Vec::new(),
            renderer: PreparedRenderer::Glsl {
                dialect: effectcraft_effects::effect_bundle::ShaderDialect::GlslEs300,
                groups: vec![PreparedShaderGroup {
                    id: "main".to_owned(),
                    passes: vec![
                        PreparedShaderPass {
                            id: "first".to_owned(),
                            target: Some("intermediate".to_owned()),
                            scale: 0.5,
                            source: Arc::from(source),
                        },
                        PreparedShaderPass {
                            id: "second".to_owned(),
                            target: None,
                            scale: 1.0,
                            source: Arc::from(source),
                        },
                    ],
                }],
            },
            controller: PreparedController::None,
        }
    }

    #[test]
    fn compiles_all_passes_and_preserves_execution_order_metadata() {
        let source = r#"#version 450
            layout(location = 0) out vec4 out_color;
            void main() { out_color = vec4(0.25, 0.5, 0.75, 1.0); }
        "#;
        let compiled = compile_prepared_effect(&prepared(source))
            .expect("every pass should compile");
        assert_eq!(compiled.len(), 1);
        assert_eq!(compiled[0].passes.len(), 2);
        assert_eq!(compiled[0].passes[0].id, "first");
        assert_eq!(compiled[0].passes[0].target.as_deref(), Some("intermediate"));
        assert_eq!(compiled[0].passes[0].scale, 0.5);
        assert_eq!(compiled[0].passes[1].id, "second");
        assert!(compiled[0].passes.iter().all(|pass| pass.wgsl.contains("@fragment")));
    }

    #[test]
    fn rejects_the_entire_chain_when_one_pass_fails_compilation() {
        let effect = prepared("not valid GLSL");
        let error = compile_prepared_effect(&effect).expect_err("invalid pass must fail");
        assert!(error.contains("effect nova.test.chain pass first"));
    }

    #[test]
    fn native_3d_stage_is_never_compiled_as_a_glsl_placeholder() {
        let mut effect = prepared("void main() {}");
        effect.renderer = PreparedRenderer::NativeStage {
            stage: "bccshatter".to_owned(),
            handler: "bccshatter".to_owned(),
        };
        let error = compile_prepared_effect(&effect)
            .expect_err("native 3D stages must use their registered native renderer");
        assert!(error.contains("does not use the GLSL renderer"));
    }
}


/// Detect resource bindings in translated WGSL. The standalone renderer has no input
/// textures, samplers, or uniform bind groups, so reject such passes before creating a
/// pipeline instead of relying on a later wgpu validation failure.
fn has_external_bindings(wgsl_source: &str) -> Result<bool, String> {
    let module = naga::front::wgsl::parse_str(wgsl_source)
        .map_err(|error| format!("WGSL binding inspection failed: {error}"))?;
    Ok(module.global_variables.iter().any(|(_, variable)| variable.binding.is_some()))
}

#[cfg(test)]
mod binding_contract_tests {
    use super::has_external_bindings;

    #[test]
    fn detects_texture_bindings_that_need_a_host_bind_group() {
        let source = r#"
            @group(0) @binding(0) var source_texture: texture_2d<f32>;
            @fragment fn main() -> @location(0) vec4<f32> {
                return textureLoad(source_texture, vec2<i32>(0, 0), 0);
            }
        "#;
        assert!(has_external_bindings(source).expect("valid WGSL should parse"));
    }

    #[test]
    fn accepts_a_procedural_shader_without_external_bindings() {
        let source = r#"
            @fragment fn main() -> @location(0) vec4<f32> {
                return vec4<f32>(0.2, 0.4, 0.6, 1.0);
            }
        "#;
        assert!(!has_external_bindings(source).expect("valid WGSL should parse"));
    }
}

/// Execute a self-contained fragment pass on the supplied wgpu device.
///
/// This first execution path deliberately supports only procedural shaders with no external
/// texture, sampler, or uniform bindings. Such resources need an explicit API-v2 binding
/// contract before they can be safely connected; this function fails closed when the shader
/// requires a bind group. The returned texture is an RGBA8 render target owned by the caller.
pub async fn render_procedural_fragment_pass(
    device: &wgpu::Device,
    queue: &wgpu::Queue,
    pass: &CompiledEffectPass,
    width: u32,
    height: u32,
) -> Result<wgpu::Texture, String> {
    if width == 0 || height == 0 {
        return Err("effect render target dimensions must be non-zero".to_owned());
    }
    if pass.wgsl.trim().is_empty() {
        return Err(format!("effect pass {} has empty WGSL", pass.id));
    }
    if has_external_bindings(&pass.wgsl)? {
        return Err(format!(
            "effect pass {} requires texture, sampler, or uniform bindings not supported by the procedural renderer",
            pass.id
        ));
    }

    const VERTEX: &str = r#"
        @vertex
        fn vs_main(@builtin(vertex_index) index: u32) -> @builtin(position) vec4<f32> {
            var positions = array<vec2<f32>, 3>(
                vec2<f32>(-1.0, -1.0),
                vec2<f32>( 3.0, -1.0),
                vec2<f32>(-1.0,  3.0)
            );
            return vec4<f32>(positions[index], 0.0, 1.0);
        }
    "#;

    let validation_scope = device.push_error_scope(wgpu::ErrorFilter::Validation);
    let vertex = device.create_shader_module(wgpu::ShaderModuleDescriptor {
        label: Some("Nova procedural fullscreen vertex"),
        source: wgpu::ShaderSource::Wgsl(VERTEX.into()),
    });
    let fragment = device.create_shader_module(wgpu::ShaderModuleDescriptor {
        label: Some("Nova effect fragment"),
        source: wgpu::ShaderSource::Wgsl(pass.wgsl.clone().into()),
    });
    let target_format = wgpu::TextureFormat::Rgba8Unorm;
    let targets = [Some(wgpu::ColorTargetState {
        format: target_format,
        blend: None,
        write_mask: wgpu::ColorWrites::ALL,
    })];
    let pipeline = device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
        label: Some("Nova procedural effect pipeline"),
        layout: None,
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
    });

    let texture = device.create_texture(&wgpu::TextureDescriptor {
        label: Some("Nova procedural effect output"),
        size: wgpu::Extent3d { width, height, depth_or_array_layers: 1 },
        mip_level_count: 1,
        sample_count: 1,
        dimension: wgpu::TextureDimension::D2,
        format: target_format,
        usage: wgpu::TextureUsages::RENDER_ATTACHMENT
            | wgpu::TextureUsages::TEXTURE_BINDING
            | wgpu::TextureUsages::COPY_SRC,
        view_formats: &[],
    });
    let view = texture.create_view(&Default::default());
    let mut encoder = device.create_command_encoder(&wgpu::CommandEncoderDescriptor {
        label: Some("Nova procedural effect encoder"),
    });
    {
        let mut render = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
            label: Some("Nova procedural effect pass"),
            color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                view: &view,
                depth_slice: None,
                resolve_target: None,
                ops: wgpu::Operations {
                    load: wgpu::LoadOp::Clear(wgpu::Color::BLACK),
                    store: wgpu::StoreOp::Store,
                },
            })],
            depth_stencil_attachment: None,
            timestamp_writes: None,
            occlusion_query_set: None,
            multiview_mask: None,
        });
        render.set_pipeline(&pipeline);
        render.draw(0..3, 0..1);
    }
    queue.submit([encoder.finish()]);
    if let Some(error) = validation_scope.pop().await {
        return Err(format!(
            "effect pass {} could not execute (shader bindings may require an unsupported input contract): {error}",
            pass.id
        ));
    }
    Ok(texture)
}
