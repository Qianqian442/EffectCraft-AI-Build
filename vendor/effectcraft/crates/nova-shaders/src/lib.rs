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

/// Rewrite the first argument of a GLSL texture function when it refers to an archive
/// sampler2D parameter. Naga's GLSL frontend models textures and samplers as separate
/// resources, so texture2D(input, uv) becomes
/// texture(sampler2D(input_texture, input_sampler), uv).
fn rewrite_texture_call_first_argument(
    source: &str,
    function: &str,
    argument: &str,
    replacement: &str,
) -> String {
    let needle = format!("{function}(");
    let mut output = String::with_capacity(source.len() + replacement.len());
    let mut cursor = 0usize;

    while let Some(relative) = source[cursor..].find(&needle) {
        let call_start = cursor + relative;
        let argument_start = call_start + needle.len();
        let after_open = &source[argument_start..];
        let leading_ws = after_open.len() - after_open.trim_start().len();
        let name_start = argument_start + leading_ws;

        if source[name_start..].starts_with(argument) {
            let after_name = &source[name_start + argument.len()..];
            let after_name_ws = after_name.len() - after_name.trim_start().len();
            if after_name[after_name_ws..].starts_with(',') {
                output.push_str(&source[cursor..name_start]);
                output.push_str(replacement);
                cursor = name_start + argument.len();
                continue;
            }
        }

        // This call uses a different first argument. Advance past its opening parenthesis
        // so a nested texture function inside the argument can still be considered.
        output.push_str(&source[cursor..argument_start]);
        cursor = argument_start;
    }

    output.push_str(&source[cursor..]);
    output
}

fn rewrite_archive_texture_inputs(source: &str, texture_ids: &[String]) -> String {
    let mut output = source.to_string();
    for id in texture_ids {
        let combined = format!("sampler2D({id}_texture, {id}_sampler)");
        for function in [
            "texture", "textureLod", "textureGrad", "textureProj", "textureOffset",
            "textureLodOffset", "textureProjOffset", "textureGather", "textureGatherOffset",
            "textureQueryLod",
        ] {
            output = rewrite_texture_call_first_argument(&output, function, id, &combined);
        }
        let texture_only = format!("{id}_texture");
        for function in ["textureSize", "texelFetch", "textureQueryLevels", "textureSamples"] {
            output = rewrite_texture_call_first_argument(&output, function, id, &texture_only);
        }
    }
    output
}

/// Normalize common Nova archive fragment syntax into a standalone GLSL 450 module.
/// This prepares a shader for Naga; it does not allocate GPU resources or schedule passes.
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

    let texture_inputs: Vec<String> = effect.parameters.iter()
        .filter(|param| param.kind == "texture" && !param.id.is_empty()
            && param.id.chars().all(|ch| ch.is_ascii_alphanumeric() || ch == '_'))
        .map(|param| param.id.clone())
        .collect();
    let mut body = String::new();
    let mut has_version = false;
    for line in source.lines() {
        let trimmed = line.trim();
        let declared_name = trimmed.trim_end_matches(';').split_whitespace().last().unwrap_or("");
        if trimmed.contains("sampler2D") && texture_inputs.iter().any(|id| id == declared_name) {
            // Replace old combined sampler declarations with the split texture/sampler pair
            // generated below. Keep unrelated samplers untouched for explicit adapters.
            continue;
        }
        if trimmed.starts_with("#version") {
            if !has_version {
                body.push_str("#version 450\n");
                has_version = true;
            }
            continue;
        }
        if trimmed.starts_with("precision ") && trimmed.ends_with(';') {
            continue;
        }
        body.push_str(line);
        body.push('\n');
    }
    if !has_version {
        body.insert_str(0, "#version 450\n");
    }
    body = body.replace("texture2D(", "texture(");
    body = body.replace("gl_FragColor", "fragColor");

    let has_uniform = |name: &str| -> bool {
        body.lines().any(|line| {
            let t = line.trim();
            t.starts_with("uniform ") && t.split_whitespace()
                .last().unwrap_or("").trim_end_matches(';') == name
        })
    };
    let mut declarations = String::new();
    let mut binding = 0u32;
    let mut add_uniform = |ty: &str, name: &str| {
        if !has_uniform(name) {
            declarations.push_str(&format!("layout(set = 0, binding = {binding}) uniform {ty} {name};\n"));
            binding += 1;
        }
    };

    for param in &effect.parameters {
        if param.id.is_empty() || !param.id.chars().all(|ch| ch.is_ascii_alphanumeric() || ch == '_') {
            continue;
        }
        match param.kind.as_str() {
            "texture" => {
                let texture_name = format!("{}_texture", param.id);
                let sampler_name = format!("{}_sampler", param.id);
                add_uniform("texture2D", &texture_name);
                add_uniform("sampler", &sampler_name);
            }
            "slider" | "spinner" | "angle" => add_uniform("float", &param.id),
            "selector" | "checkbox" => add_uniform("int", &param.id),
            "point" | "position" => add_uniform("vec2", &param.id),
            "color" => add_uniform("vec4", &param.id),
            _ => {}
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
        add_uniform(ty, name);
    }

    drop(add_uniform);
    drop(has_uniform);
    body = rewrite_archive_texture_inputs(&body, &texture_inputs);

    if !body.contains("fragColor") {
        return Err(ShaderImportError::Parse(format!(
            "effect {} shader has no fragment output",
            effect.id
        )));
    }
    if !body.contains("out vec4 fragColor") && !body.contains("out highp vec4 fragColor") {
        declarations.push_str("layout(location = 0) out vec4 fragColor;\n");
    }
    Ok(format!("#version 450\n{declarations}{}", body.lines()
        .filter(|line| !line.trim().starts_with("#version"))
        .collect::<Vec<_>>().join("\n")))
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
            uniform sampler2D inputImg;
            void main() {
              vec4 src = texture2D(inputImg, acScreenNorm);
              fragColor = vec4(src.rgb * strength + glowColor.rgb, src.a);
            }
          ]]></shader>
        </effect>"##;
        let effect = parse_effect_xml(xml).unwrap();
        let normalized = normalize_archive_fragment_glsl(&effect).unwrap();
        assert!(normalized.starts_with("#version 450"));
        assert!(normalized.contains("uniform texture2D inputImg_texture"));
        assert!(normalized.contains("uniform sampler inputImg_sampler"));
        assert!(normalized.contains("sampler2D(inputImg_texture, inputImg_sampler)"));
        assert!(!normalized.contains("uniform sampler2D inputImg"));
        assert!(normalized.contains("uniform vec4 glowColor"));
        assert!(normalized.contains("uniform float strength"));
        assert!(normalized.contains("layout(location = 0) out vec4 fragColor"));
        assert!(normalized.contains("texture(sampler2D(inputImg_texture, inputImg_sampler)"));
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
