//! GLSL ES ingestion boundary for the supplied Nova effect archive.
//!
//! Translates individual fragment shaders to WGSL for the wgpu compositor.
//! XML controls, multipass scheduling, texture inputs, temporal stages and
//! host-side geometry remain separate runtime features.

use naga::back::wgsl;
use naga::front::glsl;
use naga::{ShaderStage, valid::{Capabilities, ValidationFlags, Validator}};

#[derive(Debug)]
pub enum ShaderImportError {
    Parse(String),
    Validation(String),
    Emit(String),
}

impl std::fmt::Display for ShaderImportError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Parse(s) => write!(f, "GLSL parse failed: {s}"),
            Self::Validation(s) => write!(f, "shader validation failed: {s}"),
            Self::Emit(s) => write!(f, "WGSL emission failed: {s}"),
        }
    }
}

impl std::error::Error for ShaderImportError {}

/// Normalize common Nova archive fragment syntax into a standalone GLSL 450 module.
/// This prepares a shader for Naga; it does not allocate GPU resources or schedule passes.
fn is_glsl_identifier_char(ch: char) -> bool {
    ch.is_ascii_alphanumeric() || ch == '_'
}

fn replace_glsl_identifier(source: &str, identifier: &str, replacement: &str) -> String {
    let mut output = String::with_capacity(source.len() + replacement.len());
    let mut token = String::new();
    for ch in source.chars() {
        if is_glsl_identifier_char(ch) {
            token.push(ch);
        } else {
            if !token.is_empty() {
                if token == identifier {
                    output.push_str(replacement);
                } else {
                    output.push_str(&token);
                }
                token.clear();
            }
            output.push(ch);
        }
    }
    if !token.is_empty() {
        if token == identifier {
            output.push_str(replacement);
        } else {
            output.push_str(&token);
        }
    }
    output
}

fn replace_glsl_call_first_argument(
    source: &str,
    function: &str,
    identifier: &str,
    replacement: &str,
) -> String {
    let mut output = String::with_capacity(source.len() + replacement.len());
    let mut cursor = 0;
    while let Some(relative) = source[cursor..].find(function) {
        let start = cursor + relative;
        let before_is_identifier = source[..start]
            .chars()
            .next_back()
            .map(is_glsl_identifier_char)
            .unwrap_or(false);
        let mut open = start + function.len();
        if before_is_identifier {
            cursor = open;
            continue;
        }
        let bytes = source.as_bytes();
        while open < bytes.len() && bytes[open].is_ascii_whitespace() {
            open += 1;
        }
        if open >= bytes.len() || bytes[open] != b'(' {
            cursor = start + function.len();
            continue;
        }
        let mut arg_start = open + 1;
        while arg_start < bytes.len() && bytes[arg_start].is_ascii_whitespace() {
            arg_start += 1;
        }
        let mut arg_end = arg_start;
        while arg_end < bytes.len()
            && (bytes[arg_end].is_ascii_alphanumeric() || bytes[arg_end] == b'_')
        {
            arg_end += 1;
        }
        if arg_end > arg_start && &source[arg_start..arg_end] == identifier {
            output.push_str(&source[cursor..arg_start]);
            output.push_str(replacement);
            cursor = arg_end;
        } else {
            cursor = start + function.len();
        }
    }
    output.push_str(&source[cursor..]);
    output
}

fn glsl_type_from_parameter_kind(kind: &str) -> Option<&'static str> {
    match kind {
        "slider" | "spinner" | "angle" => Some("float"),
        "selector" | "checkbox" => Some("int"),
        "point" | "position" => Some("vec2"),
        "color" => Some("vec4"),
        _ => None,
    }
}

/// Normalize common Nova archive fragment syntax into a standalone Vulkan-style GLSL 450 module.
/// Naga consumes separate texture/sampler resources and a uniform parameter block; this function
/// prepares those declarations without pretending to implement host-side stages or scheduling.
pub fn normalize_archive_fragment_glsl(
    effect: &NovaEffectDefinition,
) -> Result<String, ShaderImportError> {
    if effect.metadata_only {
        return Err(ShaderImportError::Parse(format!(
            "effect {} uses host-side stage {:?}; it cannot run as a fragment shader",
            effect.id, effect.stage
        )));
    }
    let source = effect.shader_source.as_deref()
        .ok_or_else(|| ShaderImportError::Parse(format!("effect {} has no shader source", effect.id)))?;

    let mut raw_body = String::new();
    let mut has_version = false;
    let mut texture_parameters: Vec<(String, String)> = Vec::new();
    let mut value_fields: Vec<(String, String)> = Vec::new();

    for line in source.lines() {
        let trimmed = line.trim();
        if trimmed.starts_with("#version") {
            if !has_version {
                raw_body.push_str("#version 450\n");
                has_version = true;
            }
            continue;
        }
        if trimmed.starts_with("precision ") && trimmed.ends_with(';') {
            continue;
        }

        // Move simple global uniforms into the generated resource declarations. Complex
        // declarations remain in place and are allowed to fail validation rather than being
        // silently rewritten incorrectly.
        if trimmed.starts_with("uniform ") && trimmed.ends_with(';') {
            let parts: Vec<&str> = trimmed.trim_end_matches(';').split_whitespace().collect();
            if parts.len() == 3 {
                let ty = parts[1];
                let name = parts[2];
                if !name.is_empty() && name.chars().all(is_glsl_identifier_char) {
                    if ty.starts_with("sampler") {
                        if !texture_parameters.iter().any(|(id, _)| id == name) {
                            texture_parameters.push((name.to_owned(), ty.to_owned()));
                        }
                        continue;
                    }
                    if matches!(ty, "float" | "int" | "uint" | "bool" | "vec2" | "vec3" | "vec4" | "ivec2" | "ivec3" | "ivec4" | "mat2" | "mat3" | "mat4") {
                        if !value_fields.iter().any(|(id, _)| id == name) {
                            value_fields.push((name.to_owned(), ty.to_owned()));
                        }
                        continue;
                    }
                }
            }
        }

        raw_body.push_str(line);
        raw_body.push('\n');
    }

    if !has_version {
        raw_body.insert_str(0, "#version 450\n");
    }
    raw_body = raw_body.replace("texture2D(", "texture(");
    raw_body = raw_body.replace("textureCube(", "texture(");
    raw_body = raw_body.replace("gl_FragColor", "fragColor");

    for param in &effect.parameters {
        if param.id.is_empty() || !param.id.chars().all(is_glsl_identifier_char) {
            continue;
        }
        if param.kind == "texture" {
            if !texture_parameters.iter().any(|(id, _)| id == &param.id) {
                texture_parameters.push((param.id.clone(), "sampler2D".to_owned()));
            }
        } else if let Some(ty) = glsl_type_from_parameter_kind(&param.kind) {
            if !value_fields.iter().any(|(id, _)| id == &param.id) {
                value_fields.push((param.id.clone(), ty.to_owned()));
            }
        }
    }

    for (ty, name) in [
        ("vec2", "acScreenNorm"),
        ("vec2", "acTexelSize"),
        ("vec2", "acScreenSize"),
        ("float", "acTime"),
        ("float", "acEscalaDePixel"),
        ("int", "acPass"),
    ] {
        if !value_fields.iter().any(|(id, _)| id == name) {
            value_fields.push((name.to_owned(), ty.to_owned()));
        }
    }

    let mut body = raw_body;
    for (id, sampler_type) in &texture_parameters {
        let texture_type = if sampler_type.contains("Cube") {
            "textureCube"
        } else if sampler_type.contains("3D") {
            "texture3D"
        } else {
            "texture2D"
        };
        let texture_name = format!("{id}_tex");
        let sampler_name = format!("{id}_sampler");
        let combined_sampler_type = if texture_type == "textureCube" {
            "samplerCube"
        } else if texture_type == "texture3D" {
            "sampler3D"
        } else {
            "sampler2D"
        };
        for function in [
            "textureGradOffset", "textureProjGradOffset", "textureProjLodOffset",
            "textureProjGrad", "textureProjLod", "textureProjOffset", "textureGrad",
            "textureLodOffset", "textureLod", "textureOffset", "textureProj", "texture",
        ] {
            let combined = format!("{combined_sampler_type}({texture_name}, {sampler_name})");
            body = replace_glsl_call_first_argument(&body, function, id, &combined);
        }
        for function in ["textureSize", "textureQueryLevels", "texelFetch"] {
            body = replace_glsl_call_first_argument(&body, function, id, &texture_name);
        }
    }

    for (id, _) in &value_fields {
        body = replace_glsl_identifier(&body, id, &format!("aeParams.{id}"));
    }

    let mut declarations = String::new();
    let mut binding = 0u32;
    if !value_fields.is_empty() {
        declarations.push_str(&format!(
            "layout(set = 0, binding = {binding}) uniform AeEffectParams {{\n"
        ));
        for (id, ty) in &value_fields {
            declarations.push_str(&format!("    {ty} {id};\n"));
        }
        declarations.push_str("} aeParams;\n");
        binding += 1;
    }

    for (id, sampler_type) in &texture_parameters {
        let texture_type = if sampler_type.contains("Cube") {
            "textureCube"
        } else if sampler_type.contains("3D") {
            "texture3D"
        } else {
            "texture2D"
        };
        let texture_name = format!("{id}_tex");
        let sampler_name = format!("{id}_sampler");
        declarations.push_str(&format!(
            "layout(set = 0, binding = {binding}) uniform {texture_type} {texture_name};\n"
        ));
        binding += 1;
        declarations.push_str(&format!(
            "layout(set = 0, binding = {binding}) uniform sampler {sampler_name};\n"
        ));
        binding += 1;
    }

    if !body.contains("fragColor") {
        return Err(ShaderImportError::Parse(format!(
            "effect {} shader has no fragment output",
            effect.id
        )));
    }
    if !body.contains("out vec4 fragColor") && !body.contains("out highp vec4 fragColor") {
        declarations.push_str("layout(location = 0) out vec4 fragColor;\n");
    }
    Ok(format!(
        "#version 450\n{declarations}{}",
        body.lines()
            .filter(|line| !line.trim().starts_with("#version"))
            .collect::<Vec<_>>()
            .join("\n")
    ))
}

/// Translate one self-contained GLSL fragment shader to validated WGSL.
/// Archive-specific uniforms, texture aliases, acScreenNorm, precision macros
/// and multipass inputs must be normalized by the archive adapter first.
pub fn fragment_glsl_to_wgsl(source: &str) -> Result<String, ShaderImportError> {
    let mut frontend = glsl::Frontend::default();
    let module = frontend
        .parse(
            &glsl::Options {
                stage: ShaderStage::Fragment,
                defines: Default::default(),
            },
            source,
        )
        .map_err(|errors| {
            let details = errors.errors.iter().map(|e| format!("{e:?}")).collect::<Vec<_>>().join("\n");
            ShaderImportError::Parse(details)
        })?;

    let info = Validator::new(ValidationFlags::all(), Capabilities::all())
        .validate(&module)
        .map_err(|e| ShaderImportError::Validation(e.to_string()))?;

    wgsl::write_string(&module, &info, wgsl::WriterFlags::empty())
        .map_err(|e| ShaderImportError::Emit(e.to_string()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn translates_minimal_fragment_shader() {
        let source = r#"
            #version 450
            layout(location = 0) out vec4 fragColor;
            void main() {
                fragColor = vec4(1.0, 0.0, 0.0, 1.0);
            }
        "#;
        let wgsl = fragment_glsl_to_wgsl(source).expect("valid GLSL should translate");
        assert!(wgsl.contains("@fragment"));
    }

    #[test]
    fn rejects_invalid_glsl() {
        let source = "void main( { this is not GLSL";
        assert!(fragment_glsl_to_wgsl(source).is_err());
    }
}

/// XML-backed effect metadata retained from a Nova archive entry.
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq)]
pub struct NovaEffectDefinition {
    pub id: String,
    pub name: String,
    pub category: String,
    pub description: String,
    pub tags: Vec<String>,
    pub attributes: std::collections::BTreeMap<String, String>,
    pub stage: Option<String>,
    pub parameters: Vec<NovaParameter>,
    pub passes: Vec<NovaPass>,
    pub shader_source: Option<String>,
    pub shader_attributes: std::collections::BTreeMap<String, String>,
    pub metadata_only: bool,
}
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq)]
pub struct NovaParameter {
    pub kind: String,
    pub id: String,
    pub label: String,
    pub default_value: Option<String>,
    pub minimum: Option<String>,
    pub maximum: Option<String>,
    pub step: Option<String>,
    pub attributes: std::collections::BTreeMap<String, String>,
    pub choices: Vec<NovaChoice>,
}
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq, Eq)]
pub struct NovaChoice {
    pub label: Option<String>,
    pub value: Option<String>,
}
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq, Eq)]
pub struct NovaPass {
    pub target: Option<String>,
    pub effect: Option<String>,
    pub attributes: std::collections::BTreeMap<String, String>,
}

fn xml_attributes(node: roxmltree::Node<'_, '_>) -> std::collections::BTreeMap<String, String> {
    node.attributes().map(|a| (a.name().to_owned(), a.value().to_owned())).collect()
}

/// Parse Nova's XML effect manifest without executing embedded code.
/// Preserves arbitrary control attributes, nested selector choices, texture
/// declarations, shader attributes and pass metadata for the renderer adapter.
pub fn parse_effect_xml(source: &str) -> Result<NovaEffectDefinition, ShaderImportError> {
    let doc = roxmltree::Document::parse(source)
        .map_err(|e| ShaderImportError::Parse(format!("effect XML parse failed: {e}")))?;
    let root = doc.root_element();
    if root.tag_name().name() != "effect" {
        return Err(ShaderImportError::Parse("effect XML root must be <effect>".into()));
    }

    let attributes = xml_attributes(root);
    let attr = |name: &str| root.attribute(name).unwrap_or_default().to_owned();
    let mut parameters = Vec::new();
    if let Some(params) = root.children().find(|n| n.has_tag_name("params")) {
        for node in params.children().filter(|n| n.is_element()) {
            let Some(id) = node.attribute("id") else { continue };
            let mut choices: Vec<NovaChoice> = node.children()
                .filter(|n| n.is_element() && (n.has_tag_name("choice") || n.has_tag_name("option")))
                .map(|choice| NovaChoice {
                    label: choice.attribute("label").map(str::to_owned),
                    value: choice.attribute("value").map(str::to_owned),
                })
                .collect();
            if choices.is_empty() {
                if let Some(options) = node.attribute("options") {
                    choices = options.split('|').enumerate().map(|(index, label)| NovaChoice {
                        label: Some(label.trim().to_owned()),
                        value: Some(index.to_string()),
                    }).collect();
                }
            }
            parameters.push(NovaParameter {
                kind: node.tag_name().name().to_owned(),
                id: id.to_owned(),
                label: node.attribute("label").unwrap_or(id).to_owned(),
                default_value: node.attribute("default").or_else(|| node.attribute("defaultX")).map(str::to_owned),
                minimum: node.attribute("min").map(str::to_owned),
                maximum: node.attribute("max").map(str::to_owned),
                step: node.attribute("step").map(str::to_owned),
                attributes: xml_attributes(node),
                choices,
            });
        }
    }

    let mut passes = Vec::new();
    if let Some(pass_list) = root.children().find(|n| n.has_tag_name("passes")) {
        for node in pass_list.children().filter(|n| n.has_tag_name("pass")) {
            passes.push(NovaPass {
                target: node.attribute("target").map(str::to_owned),
                effect: node.attribute("effect").map(str::to_owned),
                attributes: xml_attributes(node),
            });
        }
    }

    let shader_node = root.children().find(|n| n.has_tag_name("shader"));
    let shader_source = shader_node.and_then(|n| n.text()).map(str::trim)
        .filter(|s| !s.is_empty()).map(str::to_owned);
    let shader_attributes = shader_node.map(xml_attributes).unwrap_or_default();
    let stage = root.attribute("stage").map(str::to_owned);
    let host_stage = stage.as_deref().is_some_and(|s| matches!(
        s, "bccshatter" | "extrude3d" | "element3d" | "shatter3d" | "particle"
          | "particle3d" | "warpbubble" | "distortrgb" | "widetime" | "rsmb" | "twixtor"
    ));
    let metadata_only = shader_source.is_none() || host_stage;

    Ok(NovaEffectDefinition {
        id: attr("id"),
        name: root.attribute("name-en").or_else(|| root.attribute("name")).unwrap_or_default().to_owned(),
        category: attr("category"),
        description: root.attribute("desc-en").or_else(|| root.attribute("desc")).unwrap_or_default().to_owned(),
        tags: root.attribute("tags").unwrap_or_default().split(',')
            .map(str::trim).filter(|s| !s.is_empty()).map(str::to_owned).collect(),
        attributes,
        stage,
        parameters,
        passes,
        shader_source,
        shader_attributes,
        metadata_only,
    })
}

#[cfg(test)]
mod archive_xml_tests {
    use super::*;

    #[test]
    fn parses_controls_choices_and_multipass_targets() {
        let xml = r##"<effect id="fx.glow" name="Glow" name-en="Glow" category="light" blend="true">
          <params><slider id="radius" default="2" min="0" max="10" step="0.5"/><selector id="mode" default="1"><choice label="A" value="0"/><choice label="B" value="1"/></selector></params>
          <passes><pass target="blur"/><pass/></passes>
          <shader type="fragment" precision="high"><![CDATA[void main(){ fragColor=vec4(1.0); }]]></shader>
        </effect>"##;
        let fx = parse_effect_xml(xml).expect("well-formed effect XML");
        assert_eq!(fx.id, "fx.glow");
        assert_eq!(fx.parameters.len(), 2);
        assert_eq!(fx.parameters[0].kind, "slider");
        assert_eq!(fx.parameters[1].choices.len(), 2);
        assert_eq!(fx.passes.len(), 2);
        assert_eq!(fx.passes[0].target.as_deref(), Some("blur"));
        assert_eq!(fx.shader_attributes.get("type").map(String::as_str), Some("fragment"));
        assert!(!fx.metadata_only);
        assert!(fx.shader_source.as_deref().is_some_and(|s| s.contains("fragColor")));
    }

    #[test]
    fn preserves_real_archive_parameter_shapes() {
        let xml = r#"<effect id="nova.effect.pixel" name="Pixel Polly" category="distort">
          <params><texture id="inputImg" srcType="content"/><section text="Physics"/>
          <spinner id="force" default="209.0" min="0.0" max="1000.0" step="0.1"/>
          <point id="forceCenter" default="0.5,0.5"/><selector id="objectType" default="1"><choice label="Textured Polygon" value="1"/></selector></params>
          <passes><pass/></passes><shader type="fragment"><![CDATA[void main(){}]]></shader></effect>"#;
        let fx = parse_effect_xml(xml).unwrap();
        assert_eq!(fx.parameters.len(), 4);
        assert_eq!(fx.parameters[0].attributes.get("srcType").map(String::as_str), Some("content"));
        assert_eq!(fx.parameters[3].choices[0].value.as_deref(), Some("1"));
        assert_eq!(fx.parameters[3].choices[0].label.as_deref(), Some("Textured Polygon"));
        assert_eq!(fx.parameters[2].kind, "point");
    }

    #[test]
    fn marks_host_side_shatter_as_metadata_only() {
        let xml = r#"<effect id="fx.shatter" name="Shatter" stage="bccshatter"><shader>void main(){}</shader></effect>"#;
        let fx = parse_effect_xml(xml).expect("well-formed effect XML");
        assert!(fx.metadata_only);
    }

    #[test]
    fn parses_pipe_delimited_selector_options_from_archive_xml() {
        let xml = r#"<effect id="fx.selector" name="Selector"><params>
          <selector id="shape" default="2" options="Rectangles|Triangles|Shredded|Random Cut|Spiral Cut"/>
        </params><shader>void main(){ fragColor=vec4(1.0); }</shader></effect>"#;
        let effect = parse_effect_xml(xml).unwrap();
        let options = &effect.parameters[0].choices;
        assert_eq!(options.len(), 5);
        assert_eq!(options[2].label.as_deref(), Some("Shredded"));
        assert_eq!(options[2].value.as_deref(), Some("2"));
    }

    #[test]
    fn rejects_non_effect_xml() {
        assert!(parse_effect_xml("<effects/>").is_err());
    }
}

/// A deterministic parsed catalog. Duplicate IDs are rejected so a bad archive
/// cannot silently replace an existing effect definition.
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq)]
pub struct NovaEffectCatalog {
    pub effects: Vec<NovaEffectDefinition>,
    pub runnable_fragment_candidates: usize,
    pub metadata_only_count: usize,
}

pub fn parse_effect_catalog<'a, I>(documents: I) -> Result<NovaEffectCatalog, ShaderImportError>
where
    I: IntoIterator<Item = &'a str>,
{
    let mut effects = Vec::new();
    let mut ids = std::collections::BTreeSet::new();
    for document in documents {
        let effect = parse_effect_xml(document)?;
        if effect.id.is_empty() {
            return Err(ShaderImportError::Parse("effect manifest is missing id".into()));
        }
        if !ids.insert(effect.id.clone()) {
            return Err(ShaderImportError::Parse(format!("duplicate effect id: {}", effect.id)));
        }
        effects.push(effect);
    }
    let metadata_only_count = effects.iter().filter(|e| e.metadata_only).count();
    let runnable_fragment_candidates = effects.len() - metadata_only_count;
    Ok(NovaEffectCatalog { effects, runnable_fragment_candidates, metadata_only_count })
}

#[cfg(test)]
mod catalog_tests {
    use super::*;

    #[test]
    fn catalog_rejects_duplicate_ids_and_counts_host_stages() {
        let ordinary = r#"<effect id="fx.a" name="A"><shader>void main(){}</shader></effect>"#;
        let host = r#"<effect id="fx.b" name="B" stage="extrude3d"><shader>void main(){}</shader></effect>"#;
        let catalog = parse_effect_catalog([ordinary, host]).unwrap();
        assert_eq!(catalog.runnable_fragment_candidates, 1);
        assert_eq!(catalog.metadata_only_count, 1);
        assert!(parse_effect_catalog([ordinary, ordinary]).is_err());
    }
    #[test]
    fn normalizes_archive_fragment_dialect_and_declares_parameters() {
        let xml = r##"<effect id="fx.neon" name="Neon" category="light">
          <params><texture id="inputImg" src="content"/><color id="glowColor" default="#ff00ff"/>
          <slider id="strength" default="1" min="0" max="3"/></params>
          <shader><![CDATA[
            precision highp float;
            void main() {
              vec4 src = texture2D(inputImg, acScreenNorm);
              fragColor = vec4(src.rgb * strength + glowColor.rgb, src.a);
            }
          ]]></shader>
        </effect>"##;
        let effect = parse_effect_xml(xml).unwrap();
        let normalized = normalize_archive_fragment_glsl(&effect).unwrap();
        assert!(normalized.starts_with("#version 450"));
        assert!(normalized.contains("uniform texture2D inputImg_tex"));
        assert!(normalized.contains("uniform sampler inputImg_sampler"));
        assert!(normalized.contains("uniform AeEffectParams"));
        assert!(normalized.contains("vec4 glowColor;"));
        assert!(normalized.contains("float strength;"));
        assert!(normalized.contains("layout(location = 0) out vec4 fragColor"));
        assert!(normalized.contains("texture(sampler2D(inputImg_tex, inputImg_sampler)"));
        assert!(normalized.contains("aeParams.strength"));
        assert!(!normalized.contains("precision highp"));
        let translated = fragment_glsl_to_wgsl(&normalized).expect("normalized archive shader should validate");
        assert!(translated.contains("@fragment"));
    }

    #[test]
    fn rejects_host_stage_shader_normalization() {
        let xml = r#"<effect id="fx.shatter" name="Shatter" stage="bccshatter"><shader>void main(){ fragColor=vec4(1.0); }</shader></effect>"#;
        let effect = parse_effect_xml(xml).unwrap();
        assert!(normalize_archive_fragment_glsl(&effect).is_err());
    }

}
