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
