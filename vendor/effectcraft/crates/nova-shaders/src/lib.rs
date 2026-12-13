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
            let details = errors.iter().map(|e| format!("{e:?}")).collect::<Vec<_>>().join("\n");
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
    pub id: String, pub name: String, pub category: String, pub description: String,
    pub tags: Vec<String>, pub stage: Option<String>, pub parameters: Vec<NovaParameter>,
    pub passes: Vec<NovaPass>, pub shader_source: Option<String>, pub metadata_only: bool,
}
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq)]
pub struct NovaParameter {
    pub kind: String, pub id: String, pub label: String, pub default_value: Option<String>,
    pub minimum: Option<String>, pub maximum: Option<String>, pub step: Option<String>,
}
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq, Eq)]
pub struct NovaPass { pub target: Option<String>, pub effect: Option<String> }

/// Parse one archive effect XML document without executing embedded code.
/// Unknown parameter kinds are retained by name rather than silently discarded.
pub fn parse_effect_xml(source: &str) -> Result<NovaEffectDefinition, ShaderImportError> {
    let doc = roxmltree::Document::parse(source)
        .map_err(|e| ShaderImportError::Parse(format!("effect XML parse failed: {e}")))?;
    let root = doc.root_element();
    if root.tag_name().name() != "effect" {
        return Err(ShaderImportError::Parse("effect XML root must be <effect>".into()));
    }
    let attr = |name: &str| root.attribute(name).unwrap_or_default().to_owned();
    let mut parameters = Vec::new();
    if let Some(params) = root.children().find(|n| n.has_tag_name("params")) {
        for node in params.children().filter(roxmltree::Node::is_element) {
            let Some(id) = node.attribute("id") else { continue };
            parameters.push(NovaParameter {
                kind: node.tag_name().name().to_owned(), id: id.to_owned(),
                label: node.attribute("label").unwrap_or(id).to_owned(),
                default_value: node.attribute("default").map(str::to_owned),
                minimum: node.attribute("min").map(str::to_owned),
                maximum: node.attribute("max").map(str::to_owned),
                step: node.attribute("step").map(str::to_owned),
            });
        }
    }
    let mut passes = Vec::new();
    if let Some(pass_list) = root.children().find(|n| n.has_tag_name("passes")) {
        for node in pass_list.children().filter(|n| n.has_tag_name("pass")) {
            passes.push(NovaPass {
                target: node.attribute("target").map(str::to_owned),
                effect: node.attribute("effect").map(str::to_owned),
            });
        }
    }
    let shader_source = root.children().find(|n| n.has_tag_name("shader"))
        .and_then(|n| n.text()).map(str::trim).filter(|s| !s.is_empty()).map(str::to_owned);
    let stage = root.attribute("stage").map(str::to_owned);
    let metadata_only = shader_source.is_none()
        || stage.as_deref().is_some_and(|s| matches!(s, "bccshatter" | "extrude3d" | "element3d" | "shatter3d" | "particle"));
    Ok(NovaEffectDefinition {
        id: attr("id"),
        name: root.attribute("name-en").or_else(|| root.attribute("name")).unwrap_or_default().to_owned(),
        category: attr("category"),
        description: root.attribute("desc-en").or_else(|| root.attribute("desc")).unwrap_or_default().to_owned(),
        tags: root.attribute("tags").unwrap_or_default().split(',').map(str::trim)
            .filter(|s| !s.is_empty()).map(str::to_owned).collect(),
        stage, parameters, passes, shader_source, metadata_only,
    })
}

#[cfg(test)]
mod archive_xml_tests {
    use super::*;
    #[test]
    fn parses_parameters_and_multipass_targets() {
        let xml = r##"<effect id="fx.glow" name="Glow" name-en="Glow" category="light">
          <params><slider id="radius" default="2" min="0" max="10" step="0.5"/><color id="tint" default="#ffffff"/></params>
          <passes><pass target="blur"/><pass/></passes>
          <shader><![CDATA[void main(){ fragColor=vec4(1.0); }]]></shader>
        </effect>"##;
        let fx = parse_effect_xml(xml).expect("well-formed effect XML");
        assert_eq!(fx.id, "fx.glow"); assert_eq!(fx.parameters.len(), 2);
        assert_eq!(fx.parameters[0].kind, "slider"); assert_eq!(fx.passes.len(), 2);
        assert_eq!(fx.passes[0].target.as_deref(), Some("blur"));
        assert!(!fx.metadata_only);
        assert!(fx.shader_source.as_deref().is_some_and(|s| s.contains("fragColor")));
    }
    #[test]
    fn marks_host_side_shatter_as_metadata_only() {
        let xml = r#"<effect id="fx.shatter" name="Shatter" stage="bccshatter"><shader>void main(){}</shader></effect>"#;
        let fx = parse_effect_xml(xml).expect("well-formed effect XML");
        assert!(fx.metadata_only);
    }
    #[test]
    fn rejects_non_effect_xml() { assert!(parse_effect_xml("<effects/>").is_err()); }
}
