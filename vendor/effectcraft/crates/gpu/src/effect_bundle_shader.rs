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

/// Naga's GLSL frontend does not accept GLSL ES 3.00's combined sampler2D type.
/// Normalize the portable ES 3.00 subset to desktop GLSL 450 and split every combined
/// sampler into the separate texture and sampler resources expected by wgpu/WGSL.
fn rewrite_combined_sampler_calls(source: &str, sampler_names: &[String]) -> String {
    let bytes = source.as_bytes();
    let mut output = String::with_capacity(source.len());
    let mut cursor = 0usize;
    let mut index = 0usize;

    while index < bytes.len() {
        if bytes[index].is_ascii_alphabetic() || bytes[index] == b'_' {
            let token_start = index;
            index += 1;
            while index < bytes.len()
                && (bytes[index].is_ascii_alphanumeric() || bytes[index] == b'_')
            {
                index += 1;
            }
            let function = &source[token_start..index];
            if function.starts_with("texture") || function.starts_with("texelFetch") || function.starts_with("textureSize") {
                let mut open = index;
                while open < bytes.len() && bytes[open].is_ascii_whitespace() {
                    open += 1;
                }
                if open < bytes.len() && bytes[open] == b'(' {
                    let mut argument_start = open + 1;
                    while argument_start < bytes.len()
                        && bytes[argument_start].is_ascii_whitespace()
                    {
                        argument_start += 1;
                    }
                    if argument_start < bytes.len()
                        && (bytes[argument_start].is_ascii_alphabetic()
                            || bytes[argument_start] == b'_')
                    {
                        let mut argument_end = argument_start + 1;
                        while argument_end < bytes.len()
                            && (bytes[argument_end].is_ascii_alphanumeric()
                                || bytes[argument_end] == b'_')
                        {
                            argument_end += 1;
                        }
                        let argument = &source[argument_start..argument_end];
                        let mut argument_suffix_end = argument_end;
                        // Alight Motion's sampler wrapper exposes the texture as `.texture`.
                        if source[argument_end..].starts_with(".texture") {
                            argument_suffix_end += ".texture".len();
                        }
                        if sampler_names.iter().any(|name| name == argument) {
                            let mut comma = argument_suffix_end;
                            while comma < bytes.len() && bytes[comma].is_ascii_whitespace() {
                                comma += 1;
                            }
                            if comma < bytes.len() && bytes[comma] == b',' {
                                output.push_str(&source[cursor..argument_start]);
                                output.push_str(&format!(
                                    "sampler2D({}_texture, {}_sampler)",
                                    argument, argument
                                ));
                                output.push_str(&source[argument_suffix_end..=comma]);
                                cursor = comma + 1;
                                index = cursor;
                                continue;
                            }
                        }
                    }
                }
            }
        } else {
            index += 1;
        }
    }

    output.push_str(&source[cursor..]);
    output
}

/// Find numbered fragColor outputs referenced by GLSL without counting comments or strings.
fn max_frag_color_suffix(source: &str) -> u32 {
    let bytes = source.as_bytes();
    let mut index = 0usize;
    let mut max_suffix = 0u32;
    while index < bytes.len() {
        if bytes[index..].starts_with(b"//") {
            while index < bytes.len() && bytes[index] != b'\n' { index += 1; }
            continue;
        }
        if bytes[index..].starts_with(b"/*") {
            index += 2;
            while index + 1 < bytes.len() && !bytes[index..].starts_with(b"*/") { index += 1; }
            index = (index + 2).min(bytes.len());
            continue;
        }
        if bytes[index] == b'"' || bytes[index] == b'\'' {
            let quote = bytes[index];
            index += 1;
            while index < bytes.len() {
                if bytes[index] == b'\\' { index = (index + 2).min(bytes.len()); continue; }
                if bytes[index] == quote { index += 1; break; }
                index += 1;
            }
            continue;
        }
        if bytes[index].is_ascii_alphabetic() || bytes[index] == b'_' {
            let start = index;
            index += 1;
            while index < bytes.len() && (bytes[index].is_ascii_alphanumeric() || bytes[index] == b'_') {
                index += 1;
            }
            let token = &source[start..index];
            if let Some(suffix) = token.strip_prefix("fragColor") {
                if !suffix.is_empty() && suffix.bytes().all(|byte| byte.is_ascii_digit()) {
                    if let Ok(value) = suffix.parse::<u32>() {
                        max_suffix = max_suffix.max(value);
                    }
                }
            }
            continue;
        }
        index += 1;
    }
    max_suffix
}

/// Normalize the portable GLSL ES 3.00 declaration subset for Naga.
/// Unsupported declaration forms remain unchanged and therefore fail closed at parsing.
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
    let max_frag_color_output = max_frag_color_suffix(source);
    let mut declared_output_names: std::collections::HashSet<String> = source.lines()
        .filter_map(|line| {
            let code = line.split("//").next()?.trim();
            let declaration = code.strip_prefix("out ")?;
            if !declaration.ends_with(';') || declaration.contains('=') {
                return None;
            }
            declaration.trim_end_matches(';').split_whitespace().last().map(str::to_owned)
        })
        .collect();
    let mut next_texture_binding = 0u32;
    let mut sampler_names = Vec::new();
    let mut normalized = Vec::with_capacity(source.lines().count() + 4);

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
                let output_name = declaration
                    .trim_end_matches(';')
                    .split_whitespace()
                    .last()
                    .unwrap_or_default()
                    .to_owned();
                normalized.push(format!(
                    "layout(location = {}) out {}",
                    next_output_location, declaration
                ));
                next_output_location += 1;
                declared_output_names.insert(output_name.clone());
                if output_name == "fragColor" {
                    for suffix in 1..=max_frag_color_output {
                        let synthetic_name = format!("fragColor{suffix}");
                        if declared_output_names.insert(synthetic_name.clone()) {
                            normalized.push(format!(
                                "layout(location = {}) out vec4 {};",
                                next_output_location, synthetic_name
                            ));
                            next_output_location += 1;
                        }
                    }
                }
            } else {
                normalized.push(line.to_owned());
            }
        } else if let Some(declaration) = trimmed.strip_prefix("uniform vec2") {
            let name = declaration.split(';').next().unwrap_or_default().trim();
            if name == "acScreenNorm" {
                // Alight Motion's normalized screen coordinate is a per-fragment varying, not a
                // constant uniform. The fullscreen effect vertex shader supplies it at location 0.
                normalized.push(format!(
                    "layout(location = {}) in vec2 acScreenNorm;",
                    next_input_location
                ));
                next_input_location += 1;
            } else if !name.is_empty()
                && name.chars().all(|ch| ch.is_ascii_alphanumeric() || ch == '_')
                && !name.as_bytes()[0].is_ascii_digit()
            {
                // Screen dimensions are host-provided uniforms, not vertex inputs.
                // Give them a real binding after the texture/sampler resources.
                normalized.push(format!(
                    "layout(set = 0, binding = {}) uniform vec2 {};",
                    next_texture_binding, name
                ));
                next_texture_binding += 1;
            } else {
                normalized.push(line.to_owned());
            }
        } else if let Some(declaration) = trimmed.strip_prefix("uniform ") {
            let declaration = declaration.split("//").next().unwrap_or_default().trim();
            let declaration = declaration.strip_suffix(';').unwrap_or_default().trim();
            let mut words = declaration.split_whitespace();
            let ty = words.next().unwrap_or_default();
            let name = words.next().unwrap_or_default();
            let valid_name = !name.is_empty()
                && name.chars().all(|ch| ch.is_ascii_alphanumeric() || ch == '_')
                && !name.as_bytes()[0].is_ascii_digit()
                && words.next().is_none();
            if ty == "sampler2D" && valid_name {
                normalized.push(format!(
                    "layout(set = 0, binding = {}) uniform texture2D {}_texture;",
                    next_texture_binding, name
                ));
                normalized.push(format!(
                    "layout(set = 0, binding = {}) uniform sampler {}_sampler;",
                    next_texture_binding + 1, name
                ));
                next_texture_binding += 2;
                sampler_names.push(name.to_owned());
            } else if matches!(
                ty,
                "float" | "int" | "uint" | "bool" | "vec3" | "vec4"
                    | "ivec2" | "ivec3" | "ivec4" | "uvec2" | "uvec3" | "uvec4"
                    | "bvec2" | "bvec3" | "bvec4" | "mat2" | "mat3" | "mat4"
                    | "mat2x3" | "mat2x4" | "mat3x2" | "mat3x4" | "mat4x2" | "mat4x3"
            ) && valid_name {
                normalized.push(format!(
                    "layout(set = 0, binding = {}) uniform {} {};",
                    next_texture_binding, ty, name
                ));
                next_texture_binding += 1;
            } else {
                normalized.push(line.to_owned());
            }
        } else {
            normalized.push(line.to_owned());
        }
    }

    let normalized = rewrite_get_tex_size_calls(&normalized.join("\n"));
    rewrite_combined_sampler_calls(&normalized, &sampler_names)
}

fn rewrite_get_tex_size_calls(source: &str) -> String {
    let bytes = source.as_bytes();
    let mut output = String::with_capacity(source.len());
    let mut cursor = 0usize;
    let mut index = 0usize;

    while index < bytes.len() {
        if bytes[index..].starts_with(b"getTexSize")
            && (index == 0 || !(bytes[index - 1].is_ascii_alphanumeric() || bytes[index - 1] == b'_'))
        {
            let mut open = index + "getTexSize".len();
            while open < bytes.len() && bytes[open].is_ascii_whitespace() {
                open += 1;
            }
            if open < bytes.len() && bytes[open] == b'(' {
                let mut close = open + 1;
                let mut depth = 1usize;
                while close < bytes.len() && depth > 0 {
                    match bytes[close] {
                        b'(' => depth += 1,
                        b')' => depth -= 1,
                        _ => {}
                    }
                    close += 1;
                }
                if depth == 0 {
                    let argument = source[open + 1..close - 1].trim();
                    let replacement = if let Some(texture_name) = argument.strip_suffix(".size") {
                        format!("vec2(textureSize({}, 0))", texture_name.trim())
                    } else {
                        argument.to_owned()
                    };
                    output.push_str(&source[cursor..index]);
                    output.push_str(&replacement);
                    cursor = close;
                    index = close;
                    continue;
                }
            }
        }
        index += 1;
    }

    output.push_str(&source[cursor..]);
    output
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
    fn synthesizes_undeclared_numbered_frag_color_outputs_used_by_nova_passes() {
        let source = r#"#version 300 es
            precision highp float;
            out vec4 fragColor;
            void main() {
                fragColor = vec4(0.25);
                fragColor1 = vec4(0.75);
            }
        "#;
        let normalized = normalize_glsl_es300_for_naga(source);
        assert!(normalized.contains("layout(location = 0) out vec4 fragColor;"));
        assert!(normalized.contains("layout(location = 1) out vec4 fragColor1;"));
        let wgsl = compile_glsl_to_wgsl(source, GlslStage::Fragment)
            .expect("Nova's implicit secondary output must translate to WGSL");
        assert_eq!(fragment_output_count(&wgsl), Some(2), "translated WGSL: {wgsl}");
    }

    #[test]
    fn does_not_duplicate_explicit_numbered_frag_color_declarations() {
        let source = r#"#version 300 es
            precision highp float;
            out vec4 fragColor;
            out vec4 fragColor1;
            void main() {
                fragColor = vec4(0.25);
                fragColor1 = vec4(0.75);
            }
        "#;
        let normalized = normalize_glsl_es300_for_naga(source);
        assert_eq!(normalized.matches("out vec4 fragColor1;").count(), 1);
        let wgsl = compile_glsl_to_wgsl(source, GlslStage::Fragment)
            .expect("explicitly declared numbered outputs must remain valid");
        assert_eq!(fragment_output_count(&wgsl), Some(2));
    }

    #[test]
    fn ignores_numbered_frag_color_names_inside_comments() {
        let source = r#"#version 300 es
            precision highp float;
            out vec4 fragColor;
            // fragColor4 is only a documentation note, not an attachment.
            void main() { fragColor = vec4(1.0); }
        "#;
        let normalized = normalize_glsl_es300_for_naga(source);
        assert!(!normalized.contains("out vec4 fragColor4;"));
        let wgsl = compile_glsl_to_wgsl(source, GlslStage::Fragment)
            .expect("single-output shader with a numbered comment should compile");
        assert_eq!(fragment_output_count(&wgsl), Some(1));
    }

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
        assert!(normalized.contains("layout(set = 0, binding = 0) uniform texture2D inputImg_texture;"));
        assert!(normalized.contains("layout(set = 0, binding = 1) uniform sampler inputImg_sampler;"));
        assert!(normalized.contains("texture(sampler2D(inputImg_texture, inputImg_sampler), acScreenNorm)"));

        let result = compile_glsl_to_wgsl(source, GlslStage::Fragment);
        assert!(result.is_ok(), "ES 3.00 texture shader should translate: {result:?}");
        let wgsl = result.unwrap_or_default();
        assert!(wgsl.contains("@fragment"));
        assert!(wgsl.contains("inputImg_texture"));
        assert!(wgsl.contains("inputImg_sampler"));
        assert!(wgsl.contains("@group(0) @binding(0)"));
        assert!(wgsl.contains("@group(0) @binding(1)"));

        let wrapped_sampler = r#"#version 300 es
            precision highp float;
            uniform sampler2D envTex; // src=textures/env.png
            in vec2 uv;
            out vec4 fragColor;
            void main() { fragColor = texture(envTex.texture, uv); }
        "#;
        let normalized = normalize_glsl_es300_for_naga(wrapped_sampler);
        assert!(normalized.contains("texture(sampler2D(envTex_texture, envTex_sampler), uv)"));
        assert!(compile_glsl_to_wgsl(wrapped_sampler, GlslStage::Fragment).is_ok());
    }

    #[test]
    fn rewrites_texture_size_fields_and_passthrough_screen_size() {
        let source = r#"#version 300 es
            precision highp float;
            uniform sampler2D ds1;
            uniform vec2 acScreenSize;
            in vec2 uv;
            out vec4 fragColor;
            void main() {
                vec2 px = 1.0 / getTexSize(ds1.size);
                vec2 screen = getTexSize(acScreenSize);
                fragColor = texture(ds1, uv + px / max(screen, vec2(1.0)));
            }
        "#;
        let normalized = normalize_glsl_es300_for_naga(source);
        assert!(normalized.contains("vec2(textureSize(sampler2D(ds1_texture, ds1_sampler), 0))"));
        assert!(normalized.contains("layout(set = 0, binding = 2) uniform vec2 acScreenSize;"));
        assert!(normalized.contains("vec2 screen = acScreenSize;"));
        let compiled = compile_glsl_to_wgsl(source, GlslStage::Fragment);
        assert!(compiled.is_ok(), "texture-size GLES fixture failed: {compiled:?}\\n{normalized}");
    }

    #[test]
    fn binds_matrix_and_scalar_host_uniforms_for_wgpu() {
        let source = r#"#version 300 es
            precision highp float;
            uniform sampler2D inputImg;
            uniform mat4 acLayerToScreen;
            uniform float acTime;
            in vec2 uv;
            out vec4 fragColor;
            void main() {
                vec4 pixel = vec4(uv, 0.0, 1.0) * acLayerToScreen;
                fragColor = texture(inputImg, pixel.xy + vec2(acTime * 0.0));
            }
        "#;
        let normalized = normalize_glsl_es300_for_naga(source);
        assert!(normalized.contains("layout(set = 0, binding = 2) uniform mat4 acLayerToScreen;"));
        assert!(normalized.contains("layout(set = 0, binding = 3) uniform float acTime;"));
        assert!(compile_glsl_to_wgsl(source, GlslStage::Fragment).is_ok());
    }

    #[test]
    fn converts_alight_motion_screen_norm_uniform_to_fullscreen_uv_input() {
        let source = r#"#version 300 es
            precision highp float;
            uniform sampler2D inputImg;
            uniform vec2 acScreenNorm;
            out vec4 fragColor;
            void main() { fragColor = texture(inputImg, acScreenNorm); }
        "#;
        let normalized = normalize_glsl_es300_for_naga(source);
        assert!(normalized.contains("layout(location = 0) in vec2 acScreenNorm;"));
        assert!(!normalized.contains("uniform vec2 acScreenNorm"));
        let wgsl = compile_glsl_to_wgsl(source, GlslStage::Fragment)
            .expect("Alight Motion screen coordinates should become a fragment input");
        assert!(wgsl.contains("@location(0) acScreenNorm: vec2<f32>"));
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
    /// Actual number of fragment color outputs declared by the translated shader.
    pub output_count: usize,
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
            let output_count = fragment_output_count(&wgsl).ok_or_else(|| {
                format!("effect {} pass {} has no dense fragment color outputs", effect.id, pass.id)
            })?;
            compiled_passes.push(CompiledEffectPass {
                id: pass.id.clone(),
                target: pass.target.clone(),
                output_count,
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

/// Return the number of dense color outputs on the WGSL fragment entry point `main`.
/// Sparse locations, missing results, and built-in-only returns are rejected so render target
/// metadata can be checked against the actual shader outputs before a GPU pipeline is created.
pub fn fragment_output_count(wgsl: &str) -> Option<usize> {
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
    fn reflects_multiple_dense_fragment_color_outputs() {
        let source = r#"#version 300 es
            precision highp float;
            out vec4 primaryColor;
            out vec4 auxiliaryColor;
            void main() {
                primaryColor = vec4(0.25, 0.5, 0.75, 1.0);
                auxiliaryColor = vec4(0.75, 0.25, 0.25, 1.0);
            }
        "#;
        let wgsl = compile_glsl_to_wgsl(source, GlslStage::Fragment)
            .expect("two GLSL outputs should translate to WGSL");
        assert_eq!(fragment_output_count(&wgsl), Some(2), "translated WGSL: {wgsl}");
    }

    #[test]
    fn rejects_sparse_fragment_color_output_locations() {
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
        assert_eq!(fragment_output_count(wgsl), None);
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
