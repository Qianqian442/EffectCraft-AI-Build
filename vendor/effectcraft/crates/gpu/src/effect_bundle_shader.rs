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

/// Parse GLSL, validate its IR, and translate it to WGSL for the wgpu backend.
/// The caller must supply the actual stage; guessing a stage can silently change shader semantics.
pub fn compile_glsl_to_wgsl(source: &str, stage: GlslStage) -> Result<String, String> {
    if source.trim().is_empty() {
        return Err("GLSL source is empty".to_owned());
    }
    let options = glsl::Options {
        stage: stage.into(),
        defines: Default::default(),
    };
    let mut frontend = glsl::Frontend::default();
    let module = frontend
        .parse(&options, source)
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
            id: "nova.test.chain".to_owned(),
            name: "测试多通道".to_owned(),
            stage: "image".to_owned(),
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
}
