//! The effect plug-in API, version [`PLUGIN_API_VERSION`].
//!
//! A plug-in is anything implementing [`EffectPlugin`]: a [`PluginManifest`] (stable id,
//! display name, Effects & Presets category, typed parameters) and a `render` that processes a
//! [`PluginFrame`] in place. [`register_plugin`] turns it into an ordinary [`EffectSpec`]:
//! instances are property groups like every built-in effect, so plug-in parameters animate,
//! take expressions, show in Effect Controls and are addressable by agents, and the effect is
//! applied by id (`effect.apply {"effect": "org.example.posterize"}`) like a built-in.
//!
//! Plug-ins come from Rust code (implement the trait and register it at start-up) or from
//! sandboxed WebAssembly modules (`effectcraft-plugin`, see `docs/plugins.md`), which implement
//! the same contract through a small C-like ABI.
//!
//! The contract (stable within an API version):
//! * pixels are premultiplied RGBA `f32` (0–1, may exceed 1 in 32 bpc projects), row-major,
//!   in the layer's buffer, which may be scaled (preview resolution) and padded;
//! * numeric parameters are flattened to `f64`s in declaration order: slider / angle / mask
//!   / hidden / checkbox (0 or 1) / popup (0-based index) take one value, point two (**frame
//!   pixels**, already mapped to the buffer), XYZ three, and colour four (RGBA 0–1);
//! * text, file, layer and gradient parameters keep their native project `Value` and are
//!   available through `PluginParams::value` / `typed_values`; WASM modules receive them through
//!   the optional `ec_render_v2` JSON payload rather than the numeric buffer;
//! * `time` is layer time in seconds; `scale` is the buffer's pixels per layer pixel (scale
//!   pixel distances like blur radii by it);
//! * rendering must be deterministic (same inputs, same output) and may run on several threads
//!   at once.

use std::collections::BTreeMap;
use std::sync::{Arc, OnceLock, RwLock};

use effectcraft_keyframe::{Gradient, ShapePath, Value};
use effectcraft_project::ParamUi;
use serde::{Deserialize, Serialize};

use crate::{Buf, EffectCtx, EffectSpec, ParamSpec, RenderFn};

/// The plug-in API version this build implements.
pub const PLUGIN_API_VERSION: u32 = 1;

/// The most plug-in effects one process can register.
///
/// This is deliberately larger than the original 64-slot table so a single
/// installation can load complete open-source effect packs (e.g. Frei0r)
/// alongside the built-in and user-imported WebAssembly effects.
pub const MAX_PLUGINS: usize = 512;

/// A plug-in parameter's kind, default and range.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "lowercase")]
pub enum PluginParamKind {
    Slider {
        default: f64,
        #[serde(default)]
        min: f64,
        #[serde(default = "hundred")]
        max: f64,
        /// Slider range (defaults to min..max).
        #[serde(default, rename = "sliderMin")]
        slider_min: Option<f64>,
        #[serde(default, rename = "sliderMax")]
        slider_max: Option<f64>,
        #[serde(default = "two")]
        decimals: u8,
    },
    Angle {
        #[serde(default)]
        default: f64,
    },
    /// A generic scalar control (for numeric/spinner controls without slider styling).
    Number {
        #[serde(default)]
        default: f64,
    },
    /// Scalar displayed and edited as a percentage.
    Percent {
        #[serde(default)]
        default: f64,
    },
    /// Scalar displayed and edited in pixels.
    Pixels {
        #[serde(default)]
        default: f64,
    },
    /// A UTF-8 text field.
    Text {
        #[serde(default)]
        default: String,
    },
    /// A file path selected by the host file picker.
    File {
        #[serde(default)]
        default: String,
        #[serde(default)]
        filters: Vec<String>,
    },
    /// Optional reference to another layer in the active composition.
    Layer {
        #[serde(default)]
        default: Option<u64>,
    },
    /// A native multi-stop RGBA colour/opacity gradient.
    Gradient {
        #[serde(default)]
        default: Gradient,
    },
    /// Native vector path (vertices and Bezier tangents in layer coordinates).
    Path {
        #[serde(default)]
        default: ShapePath,
    },
    /// Mask selector (0 = none, 1-based mask index).
    Mask {
        #[serde(default)]
        default: f64,
    },
    /// Internal scalar which is stored but not shown in Effect Controls.
    Hidden {
        #[serde(default)]
        default: f64,
    },
    Checkbox {
        #[serde(default)]
        default: bool,
    },
    Popup {
        options: Vec<String>,
        /// 0-based index.
        #[serde(default)]
        default: u32,
    },
    /// Default as fractions of the layer size (`[0.5, 0.5]` = centre).
    Point {
        #[serde(default = "centre")]
        default: [f64; 2],
    },
    /// XYZ vector in layer/world units (not scaled like a 2D screen-space point).
    #[serde(rename = "xyz")]
    Point3 {
        #[serde(default = "origin3")]
        default: [f64; 3],
    },
    /// RGBA, 0–1.
    Color {
        #[serde(default = "white")]
        default: [f64; 4],
    },
}

fn hundred() -> f64 {
    100.0
}
fn two() -> u8 {
    2
}
fn centre() -> [f64; 2] {
    [0.5, 0.5]
}
fn origin3() -> [f64; 3] {
    [0.0; 3]
}
fn white() -> [f64; 4] {
    [1.0; 4]
}

impl PluginParamKind {
    /// How many `f64`s the parameter flattens to.
    pub fn width(&self) -> usize {
        match self {
            PluginParamKind::Text { .. }
            | PluginParamKind::File { .. }
            | PluginParamKind::Layer { .. }
            | PluginParamKind::Gradient { .. }
            | PluginParamKind::Path { .. } => 0,
            PluginParamKind::Point { .. } => 2,
            PluginParamKind::Point3 { .. } => 3,
            PluginParamKind::Color { .. } => 4,
            _ => 1,
        }
    }

    /// Whether this value needs the optional structured WASM render ABI.
    pub fn requires_structured_abi(&self) -> bool {
        matches!(
            self,
            PluginParamKind::Text { .. }
                | PluginParamKind::File { .. }
                | PluginParamKind::Layer { .. }
                | PluginParamKind::Gradient { .. }
                | PluginParamKind::Path { .. }
        )
    }
}

/// One parameter of a plug-in effect.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct PluginParam {
    /// Stable id (the property's match name; letters, digits, `_`).
    pub id: String,
    pub name: String,
    #[serde(flatten)]
    pub kind: PluginParamKind,
}

/// Optional GPU compute extension version. CPU plug-ins remain API v1 compatible.
pub const PLUGIN_GPU_API_VERSION: u32 = 1;
/// Bound source size and pass count so a malformed plug-in cannot inject unbounded GPU work.
pub const MAX_PLUGIN_GPU_SHADER_BYTES: usize = 256 * 1024;
pub const MAX_PLUGIN_GPU_PASSES: usize = 16;

/// One compute pass in a plug-in's GPU program. All pass entry points are declared in the
/// program's shared WGSL module and use the same fixed resource layout.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct PluginGpuPass {
    pub entry: String,
}

/// A WGSL compute implementation for a plug-in effect.
///
/// The source is appended to EffectCraft's shared GPU kernel prelude. Every pass entry point
/// must use a 16×16 workgroup and write every output pixel. Each pass can read `src` (the
/// original effect input) and `aux` (the preceding pass output; a transparent image on pass 0).
/// The fixed bindings are `P` (uniform block), `src` and `aux` (read-only RGBA32F textures),
/// `out` (write-only RGBA32F storage texture), and `data` (read-only f32 storage buffer).
/// Flattened parameters are available as `data[0..]` in manifest declaration order.
/// `P.u[0]` contains width, height, GPU API version and zero-based pass index.
/// `P.f[0]` contains (layer_time_seconds, buffer_scale, width, height).
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct PluginGpuProgram {
    pub api: u32,
    pub wgsl: String,
    pub passes: Vec<PluginGpuPass>,
}

impl PluginGpuProgram {
    pub fn validate(&self) -> Result<(), String> {
        if self.api != PLUGIN_GPU_API_VERSION {
            return Err(format!("GPU plug-in API {} is unsupported (this build implements {})", self.api, PLUGIN_GPU_API_VERSION));
        }
        if self.wgsl.trim().is_empty() || self.wgsl.len() > MAX_PLUGIN_GPU_SHADER_BYTES {
            return Err(format!("GPU plug-in WGSL must be non-empty and at most {MAX_PLUGIN_GPU_SHADER_BYTES} bytes"));
        }
        if self.passes.is_empty() || self.passes.len() > MAX_PLUGIN_GPU_PASSES {
            return Err(format!("GPU plug-in must declare between 1 and {MAX_PLUGIN_GPU_PASSES} passes"));
        }
        for pass in &self.passes {
            if pass.entry.is_empty() || !pass.entry.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
                return Err("GPU plug-in pass entry point must contain only ASCII letters, digits or underscores".into());
            }
        }
        Ok(())
    }
}

/// What a plug-in declares about itself.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct PluginManifest {
    /// The plug-in API version it was written for (must be [`PLUGIN_API_VERSION`]).
    pub api: u32,
    /// Stable, reverse-domain effect id (`org.example.posterize`); `ec.` is reserved.
    pub id: String,
    pub name: String,
    /// Effects & Presets category: one of [`crate::CATEGORIES`] or a new one.
    pub category: String,
    #[serde(default)]
    pub version: String,
    #[serde(default)]
    pub author: String,
    #[serde(default)]
    pub description: String,
    #[serde(default)]
    pub params: Vec<PluginParam>,
}

impl PluginManifest {
    /// Check the manifest against this API version.
    pub fn validate(&self) -> Result<(), String> {
        const MAX_PARAMS: usize = 256;
        if self.api != PLUGIN_API_VERSION {
            return Err(format!("plug-in `{}` targets plug-in API {} but this build implements API {PLUGIN_API_VERSION}", self.id, self.api));
        }
        let ok_id = |s: &str| !s.is_empty() && s.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'));
        if !ok_id(&self.id) || self.id.starts_with("ec.") {
            return Err(format!("bad plug-in id `{}` (reverse-domain, letters, digits, `.`, `_`, `-`; `ec.` is reserved)", self.id));
        }
        if self.name.trim().is_empty() || self.category.trim().is_empty() {
            return Err(format!("plug-in `{}` needs a name and a category", self.id));
        }
        if self.params.len() > MAX_PARAMS {
            return Err(format!("plug-in `{}` has {} parameters (at most {MAX_PARAMS})", self.id, self.params.len()));
        }
        let mut seen = std::collections::HashSet::new();
        for p in &self.params {
            if p.id.is_empty() || !p.id.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') || !seen.insert(p.id.as_str()) {
                return Err(format!("plug-in `{}`: bad or duplicate parameter id `{}`", self.id, p.id));
            }
            if let PluginParamKind::Popup { options, default } = &p.kind
                && (options.is_empty()
                    || options.len() > 256
                    || *default as usize >= options.len()
                    || options.iter().any(|s| s.trim().is_empty() || s.len() > 128))
            {
                return Err(format!("plug-in `{}`: popup `{}` needs 1–256 non-empty options and a default index in range", self.id, p.id));
            }
            let finite = |values: &[f64]| values.iter().all(|v| v.is_finite());
            match &p.kind {
                PluginParamKind::Slider { default, min, max, slider_min, slider_max, decimals } => {
                    let (lo, hi) = (slider_min.unwrap_or(*min), slider_max.unwrap_or(*max));
                    if !finite(&[*default, *min, *max, lo, hi])
                        || min > max
                        || lo > hi
                        || lo < *min
                        || hi > *max
                        || default < min
                        || default > max
                        || *decimals > 8
                    {
                        return Err(format!("plug-in `{}`: slider `{}` needs finite min ≤ sliderMin ≤ sliderMax ≤ max, min ≤ default ≤ max, and at most 8 decimals", self.id, p.id));
                    }
                }
                PluginParamKind::Angle { default }
                | PluginParamKind::Number { default }
                | PluginParamKind::Percent { default }
                | PluginParamKind::Pixels { default }
                | PluginParamKind::Mask { default }
                | PluginParamKind::Hidden { default }
                    if !default.is_finite() =>
                {
                    return Err(format!("plug-in `{}`: parameter `{}` has a non-finite default", self.id, p.id));
                }
                PluginParamKind::Point { default } if !finite(default) => {
                    return Err(format!("plug-in `{}`: point `{}` has a non-finite default", self.id, p.id));
                }
                PluginParamKind::Point3 { default } if !finite(default) => {
                    return Err(format!("plug-in `{}`: xyz `{}` has a non-finite default", self.id, p.id));
                }
                PluginParamKind::Color { default }
                    if !finite(default) || default.iter().any(|v| !(0.0..=1.0).contains(v)) =>
                {
                    return Err(format!("plug-in `{}`: colour `{}` must use finite RGBA values in 0..1", self.id, p.id));
                }
                PluginParamKind::Text { default } if default.len() > 65_536 => {
                    return Err(format!("plug-in {}: text {} exceeds 64 KiB", self.id, p.id));
                }
                PluginParamKind::File { default, filters }
                    if default.len() > 65_536
                        || filters.len() > 32
                        || filters.iter().any(|f| f.is_empty() || f.len() > 64 || !f.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '*' | '?' | '_' | '+' | '-'))) =>
                {
                    return Err(format!("plug-in {}: file {} has an invalid default path or file filter list", self.id, p.id));
                }
                PluginParamKind::Path { default } => {
                    let n = default.vertices.len();
                    let paths_ok = n <= 16_384
                        && (default.in_tangents.is_empty() || default.in_tangents.len() == n)
                        && (default.out_tangents.is_empty() || default.out_tangents.len() == n)
                        && default.vertices.iter().chain(default.in_tangents.iter()).chain(default.out_tangents.iter())
                            .all(|p| p.iter().all(|v| v.is_finite() && v.abs() <= 1.0e7))
                        && default.feather.len() <= 16_384
                        && default.feather.iter().all(|p| {
                            p.segment < n.max(1) && p.t.is_finite() && (0.0..=1.0).contains(&p.t)
                                && p.radius.is_finite() && p.radius.abs() <= 1.0e7
                                && p.tension.is_finite() && (0.0..=1.0).contains(&p.tension)
                        });
                    if !paths_ok {
                        return Err(format!("plug-in {}: path {} has invalid vertex/tangent/feather data", self.id, p.id));
                    }
                }
                PluginParamKind::Gradient { default } => {
                    let colors_ok = !default.colors.is_empty()
                        && default.colors.len() <= 256
                        && default.colors.iter().all(|(at, rgba)| {
                            at.is_finite()
                                && (0.0..=1.0).contains(at)
                                && rgba.iter().all(|v| v.is_finite() && (0.0..=1.0).contains(v))
                        })
                        && default.colors.windows(2).all(|w| w[0].0 <= w[1].0);
                    let opacities_ok = !default.opacities.is_empty()
                        && default.opacities.len() <= 256
                        && default.opacities.iter().all(|(at, alpha)| {
                            at.is_finite() && (0.0..=1.0).contains(at)
                                && alpha.is_finite() && (0.0..=1.0).contains(alpha)
                        })
                        && default.opacities.windows(2).all(|w| w[0].0 <= w[1].0);
                    if !colors_ok || !opacities_ok {
                        return Err(format!("plug-in {}: gradient {} needs ordered finite colour and opacity stops in 0..1", self.id, p.id));
                    }
                }
                _ => {}
            }
        }
        Ok(())
    }

    /// Total flattened parameter count.
    pub fn flat_len(&self) -> usize {
        self.params.iter().map(|p| p.kind.width()).sum()
    }
}

/// The pixels a plug-in renders, in place.
pub struct PluginFrame<'a> {
    pub width: u32,
    pub height: u32,
    /// Premultiplied RGBA, row-major, `width * height` pixels.
    pub pixels: &'a mut [[f32; 4]],
    /// Buffer pixels per layer pixel (preview resolution).
    pub scale: f64,
}

/// Parameter values for one render, flattened (see the module docs) with typed accessors.
pub struct PluginParams<'a> {
    pub manifest: &'a PluginManifest,
    /// Numeric values flattened in manifest order for the v1 CPU/GPU ABI.
    pub flat: &'a [f64],
    /// Full evaluated project values. Structured values are available through value()/typed_values().
    pub values: &'a crate::Params,
}

impl PluginParams<'_> {
    fn slot(&self, id: &str) -> Option<&[f64]> {
        let mut at = 0;
        for p in &self.manifest.params {
            let w = p.kind.width();
            if p.id == id {
                return self.flat.get(at..at + w);
            }
            at += w;
        }
        None
    }
    /// Slider / angle / popup index / checkbox (0 or 1).
    pub fn f(&self, id: &str) -> f64 {
        self.slot(id).and_then(|s| s.first().copied()).unwrap_or(0.0)
    }
    pub fn b(&self, id: &str) -> bool {
        self.f(id) != 0.0
    }
    /// Point in frame pixels.
    pub fn point(&self, id: &str) -> [f64; 2] {
        self.slot(id).map(|s| [s[0], s[1]]).unwrap_or([0.0; 2])
    }
    /// XYZ vector in layer/world units.
    pub fn point3(&self, id: &str) -> [f64; 3] {
        self.slot(id).map(|s| [s[0], s[1], s[2]]).unwrap_or([0.0; 3])
    }
    pub fn color(&self, id: &str) -> [f64; 4] {
        self.slot(id).map(|s| [s[0], s[1], s[2], s[3]]).unwrap_or([1.0; 4])
    }

    /// Get the complete evaluated value for any declared parameter.
    pub fn value(&self, id: &str) -> Option<&Value> {
        if !self.manifest.params.iter().any(|p| p.id == id) {
            return None;
        }
        self.values.values.get(id)
    }

    /// Convenience accessors for structured controls.
    pub fn string(&self, id: &str) -> Option<&str> {
        match self.value(id)? {
            Value::Str(value) => Some(value),
            _ => None,
        }
    }
    pub fn layer(&self, id: &str) -> Option<Option<u64>> {
        match self.value(id)? {
            Value::Layer(value) => Some(*value),
            _ => None,
        }
    }
    pub fn gradient(&self, id: &str) -> Option<&Gradient> {
        match self.value(id)? {
            Value::Gradient(value) => Some(value),
            _ => None,
        }
    }
    pub fn path(&self, id: &str) -> Option<&ShapePath> {
        match self.value(id)? {
            Value::Path(value) => Some(value),
            _ => None,
        }
    }

    /// Structured values, keyed by stable parameter id, for the optional WASM render v2 ABI.
    pub fn typed_values(&self) -> BTreeMap<String, Value> {
        self.manifest.params.iter()
            .filter(|p| p.kind.requires_structured_abi())
            .map(|p| {
                let value = self.values.values.get(&p.id).cloned().unwrap_or_else(|| param_spec(p).default);
                (p.id.clone(), value)
            })
            .collect()
    }
}

/// An effect plug-in.
pub trait EffectPlugin: Send + Sync {
    fn manifest(&self) -> &PluginManifest;
    /// Process `frame` in place. `time` is layer time in seconds. An error leaves the frame as
    /// it was (the error is logged once). This remains the reference/fallback implementation.
    fn render(&self, frame: &mut PluginFrame, params: &PluginParams, time: f64) -> Result<(), String>;
    /// Optional GPU implementation. Returning `None` preserves the CPU-only plug-in contract.
    /// GPU plug-ins must keep the CPU implementation above as their fallback/reference path.
    fn gpu_program(&self) -> Option<&PluginGpuProgram> {
        None
    }
    /// Where the plug-in came from (a file path, `built-in`…), for listings.
    fn source(&self) -> String {
        "built-in".into()
    }
}

static SLOTS: [OnceLock<Arc<dyn EffectPlugin>>; MAX_PLUGINS] = [const { OnceLock::new() }; MAX_PLUGINS];

/// Registered plug-in effects, in registration order.
fn plugin_specs() -> &'static RwLock<Vec<&'static EffectSpec>> {
    static P: OnceLock<RwLock<Vec<&'static EffectSpec>>> = OnceLock::new();
    P.get_or_init(|| RwLock::new(vec![]))
}

/// The registered plug-in effects.
pub fn plugins() -> Vec<&'static EffectSpec> {
    plugin_specs().read().map(|v| v.clone()).unwrap_or_default()
}

/// The plug-in behind a registered effect id.
pub fn plugin(id: &str) -> Option<Arc<dyn EffectPlugin>> {
    SLOTS.iter().filter_map(|s| s.get()).find(|p| p.manifest().id == id).cloned()
}

/// The registered plug-in for an ID, only when it declares the optional GPU extension.
pub fn gpu_plugin(id: &str) -> Option<Arc<dyn EffectPlugin>> {
    plugin(id).filter(|p| p.gpu_program().is_some())
}

fn leak(s: &str) -> &'static str {
    Box::leak(s.to_string().into_boxed_str())
}

fn param_spec(p: &PluginParam) -> ParamSpec {
    let (default, ui) = match &p.kind {
        PluginParamKind::Slider { default, min, max, slider_min, slider_max, decimals } => (
            Value::Scalar(*default),
            ParamUi::Slider { min: *min, max: *max, slider_min: slider_min.unwrap_or(*min), slider_max: slider_max.unwrap_or(*max), decimals: *decimals },
        ),
        PluginParamKind::Angle { default } => (Value::Scalar(*default), ParamUi::Angle),
        PluginParamKind::Number { default } => (Value::Scalar(*default), ParamUi::Number),
        PluginParamKind::Percent { default } => (Value::Scalar(*default), ParamUi::Percent),
        PluginParamKind::Pixels { default } => (Value::Scalar(*default), ParamUi::Pixels),
        PluginParamKind::Text { default } => (Value::Str(default.clone()), ParamUi::Text),
        PluginParamKind::File { default, filters } => (Value::Str(default.clone()), ParamUi::File { filters: filters.clone() }),
        PluginParamKind::Layer { default } => (Value::Layer(*default), ParamUi::Layer),
        PluginParamKind::Gradient { default } => (Value::Gradient(default.clone()), ParamUi::Gradient),
        PluginParamKind::Path { default } => (Value::Path(default.clone()), ParamUi::Path),
        PluginParamKind::Mask { default } => (Value::Scalar(*default), ParamUi::Mask),
        PluginParamKind::Hidden { default } => (Value::Scalar(*default), ParamUi::Hidden),
        PluginParamKind::Checkbox { default } => (Value::Bool(*default), ParamUi::Checkbox),
        PluginParamKind::Popup { options, default } => (Value::Enum(*default), ParamUi::Popup { options: options.clone() }),
        PluginParamKind::Point { default } => (Value::Vec2(*default), ParamUi::Point),
        PluginParamKind::Point3 { default } => (Value::Vec3(*default), ParamUi::Point3),
        PluginParamKind::Color { default } => (Value::Color(*default), ParamUi::Color),
    };
    ParamSpec { id: leak(&p.id), name: leak(&p.name), default, ui }
}

/// Register a plug-in effect: it appears in Effects & Presets under its category and is
/// applied by id like a built-in. Fails for a bad manifest, a taken id or when
/// [`MAX_PLUGINS`] are registered.
pub fn register_plugin(plugin: Arc<dyn EffectPlugin>) -> Result<&'static EffectSpec, String> {
    let m = plugin.manifest().clone();
    m.validate()?;
    if let Some(program) = plugin.gpu_program() {
        program.validate()?;
        if m.params.iter().any(|p| p.kind.requires_structured_abi()) {
            return Err(format!("plug-in {}: structured parameters require the CPU/WASM render v2 path and cannot use the numeric-only GPU ABI", m.id));
        }
    }
    let has_gpu = plugin.gpu_program().is_some();
    let mut specs = plugin_specs().write().map_err(|_| "plug-in registry poisoned".to_string())?;
    if crate::registry().iter().any(|s| s.id == m.id) || specs.iter().any(|s| s.id == m.id) {
        return Err(format!("an effect with id `{}` is already registered", m.id));
    }
    let slot = SLOTS.iter().position(|s| s.get().is_none()).ok_or_else(|| format!("too many plug-ins (at most {MAX_PLUGINS})"))?;
    SLOTS[slot].set(plugin).map_err(|_| "plug-in slot taken".to_string())?;
    let spec: &'static EffectSpec = Box::leak(Box::new(EffectSpec {
        id: leak(&m.id),
        name: leak(&m.name),
        category: leak(&m.category),
        params: m.params.iter().map(param_spec).collect(),
        render: TRAMPOLINES[slot],
        gpu: has_gpu,
        float: true,
    }));
    specs.push(spec);
    Ok(spec)
}

/// Each slot needs its own `fn` (effect render functions are plain function pointers).
fn trampoline<const I: usize>(ctx: &EffectCtx, buf: Buf) -> Buf {
    run_slot(I, ctx, buf)
}

macro_rules! trampolines {
    ($($i:literal)*) => { [$(trampoline::<$i> as RenderFn),*] };
}

const TRAMPOLINES: [RenderFn; MAX_PLUGINS] = trampolines!(
0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15
16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31
32 33 34 35 36 37 38 39 40 41 42 43 44 45 46 47
48 49 50 51 52 53 54 55 56 57 58 59 60 61 62 63
64 65 66 67 68 69 70 71 72 73 74 75 76 77 78 79
80 81 82 83 84 85 86 87 88 89 90 91 92 93 94 95
96 97 98 99 100 101 102 103 104 105 106 107 108 109 110 111
112 113 114 115 116 117 118 119 120 121 122 123 124 125 126 127
128 129 130 131 132 133 134 135 136 137 138 139 140 141 142 143
144 145 146 147 148 149 150 151 152 153 154 155 156 157 158 159
160 161 162 163 164 165 166 167 168 169 170 171 172 173 174 175
176 177 178 179 180 181 182 183 184 185 186 187 188 189 190 191
192 193 194 195 196 197 198 199 200 201 202 203 204 205 206 207
208 209 210 211 212 213 214 215 216 217 218 219 220 221 222 223
224 225 226 227 228 229 230 231 232 233 234 235 236 237 238 239
240 241 242 243 244 245 246 247 248 249 250 251 252 253 254 255
256 257 258 259 260 261 262 263 264 265 266 267 268 269 270 271
272 273 274 275 276 277 278 279 280 281 282 283 284 285 286 287
288 289 290 291 292 293 294 295 296 297 298 299 300 301 302 303
304 305 306 307 308 309 310 311 312 313 314 315 316 317 318 319
320 321 322 323 324 325 326 327 328 329 330 331 332 333 334 335
336 337 338 339 340 341 342 343 344 345 346 347 348 349 350 351
352 353 354 355 356 357 358 359 360 361 362 363 364 365 366 367
368 369 370 371 372 373 374 375 376 377 378 379 380 381 382 383
384 385 386 387 388 389 390 391 392 393 394 395 396 397 398 399
400 401 402 403 404 405 406 407 408 409 410 411 412 413 414 415
416 417 418 419 420 421 422 423 424 425 426 427 428 429 430 431
432 433 434 435 436 437 438 439 440 441 442 443 444 445 446 447
448 449 450 451 452 453 454 455 456 457 458 459 460 461 462 463
464 465 466 467 468 469 470 471 472 473 474 475 476 477 478 479
480 481 482 483 484 485 486 487 488 489 490 491 492 493 494 495
496 497 498 499 500 501 502 503 504 505 506 507 508 509 510 511
);

/// Flatten an instance's evaluated parameters for the CPU plug-in (points mapped to frame pixels).
pub fn flatten(m: &PluginManifest, ctx: &EffectCtx, buf: &Buf) -> Vec<f64> {
    flatten_with_geometry(m, ctx, buf.offset, buf.scale)
}

/// The same parameter flattening for a GPU-resident buffer, without allocating a throwaway CPU image.
pub fn flatten_with_geometry(m: &PluginManifest, ctx: &EffectCtx, offset: [f64; 2], scale: f64) -> Vec<f64> {
    let mut out = Vec::with_capacity(m.flat_len());
    for p in &m.params {
        let v = ctx.params.get(&p.id);
        match &p.kind {
            PluginParamKind::Point { .. } => {
                let q = v.map(Value::as_vec2).unwrap_or([0.0; 2]);
                out.extend([q[0] * scale + offset[0], q[1] * scale + offset[1]]);
            }
            PluginParamKind::Point3 { .. } => {
                let q = match v {
                    Some(Value::Vec3(q)) => *q,
                    _ => [0.0; 3],
                };
                out.extend(q);
            }
            PluginParamKind::Color { .. } => {
                let c = v.map(Value::as_color).unwrap_or([1.0; 4]);
                out.extend(c.iter().map(|x| *x as f64));
            }
            PluginParamKind::Text { .. }
            | PluginParamKind::File { .. }
            | PluginParamKind::Layer { .. }
            | PluginParamKind::Gradient { .. }
            | PluginParamKind::Path { .. } => {}
            PluginParamKind::Checkbox { .. } => out.push(if v.map(Value::as_bool).unwrap_or(false) { 1.0 } else { 0.0 }),
            PluginParamKind::Popup { .. } => out.push(v.map(Value::as_enum).unwrap_or(0) as f64),
            _ => out.push(v.map(Value::as_f64).unwrap_or(0.0)),
        }
    }
    out
}

fn run_slot(slot: usize, ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let Some(plugin) = SLOTS[slot].get() else { return buf };
    let m = plugin.manifest();
    let flat = flatten(m, ctx, &buf);
    let params = PluginParams { manifest: m, flat: &flat, values: ctx.params };
    let (width, height) = (buf.img.width, buf.img.height);
    let before = buf.img.data.clone();
    let mut frame = PluginFrame { width, height, pixels: &mut buf.img.data, scale: buf.scale };
    if let Err(e) = plugin.render(&mut frame, &params, ctx.time) {
        log::warn!("plug-in `{}`: {e}", m.id);
        buf.img.data = before;
    }
    buf
}


#[cfg(test)]
mod gpu_api_tests {
    use super::*;

    #[test]
    fn gpu_program_checks_pass_entries_and_source_budget() {
        let valid = PluginGpuProgram {
            api: PLUGIN_GPU_API_VERSION,
            wgsl: "@compute @workgroup_size(16, 16) fn plugin_main() {}".into(),
            passes: vec![PluginGpuPass { entry: "plugin_main".into() }],
        };
        assert!(valid.validate().is_ok());

        let mut bad = valid.clone();
        bad.api = PLUGIN_GPU_API_VERSION + 1;
        assert!(bad.validate().is_err());

        let mut bad = valid.clone();
        bad.passes[0].entry = "not valid".into();
        assert!(bad.validate().is_err());

        let mut bad = valid.clone();
        bad.passes.clear();
        assert!(bad.validate().is_err());

        let mut bad = valid.clone();
        bad.passes.resize(MAX_PLUGIN_GPU_PASSES + 1, PluginGpuPass { entry: "plugin_main".into() });
        assert!(bad.validate().is_err());

        let mut bad = valid;
        bad.wgsl = " ".into();
        assert!(bad.validate().is_err());
    }

    #[test]
    fn flatten_geometry_maps_point_parameters_without_a_cpu_buffer() {
        let manifest = PluginManifest {
            api: PLUGIN_API_VERSION,
            id: "org.example.point".into(),
            name: "Point".into(),
            category: "Stylize".into(),
            version: String::new(),
            author: String::new(),
            description: String::new(),
            params: vec![PluginParam {
                id: "centre".into(),
                name: "Centre".into(),
                kind: PluginParamKind::Point { default: [0.5, 0.5] },
            }],
        };
        let mut values = crate::Params::default();
        values.values.insert("centre".into(), Value::Vec2([0.25, 0.75]));
        let ctx = EffectCtx {
            params: &values,
            time: 0.0,
            layer_size: [100.0, 100.0],
            seed: 1,
            adjustment: false,
            env: Default::default(),
        };
        assert_eq!(flatten_with_geometry(&manifest, &ctx, [4.0, 8.0], 2.0), vec![4.5, 9.5]);
    }

    #[test]
    fn typed_xyz_and_scalar_controls_keep_their_ui_types() {
        let manifest = PluginManifest {
            api: PLUGIN_API_VERSION,
            id: "org.example.typed-controls".into(),
            name: "Typed controls".into(),
            category: "Stylize".into(),
            version: String::new(),
            author: String::new(),
            description: String::new(),
            params: vec![
                PluginParam { id: "amount".into(), name: "Amount".into(), kind: PluginParamKind::Number { default: 2.0 } },
                PluginParam { id: "opacity".into(), name: "Opacity".into(), kind: PluginParamKind::Percent { default: 50.0 } },
                PluginParam { id: "radius".into(), name: "Radius".into(), kind: PluginParamKind::Pixels { default: 8.0 } },
                PluginParam { id: "position".into(), name: "Position".into(), kind: PluginParamKind::Point3 { default: [0.0, 0.0, 0.0] } },
            ],
        };
        assert!(manifest.validate().is_ok());
        assert_eq!(manifest.flat_len(), 6);
        assert!(matches!(param_spec(&manifest.params[0]).ui, ParamUi::Number));
        assert!(matches!(param_spec(&manifest.params[1]).ui, ParamUi::Percent));
        assert!(matches!(param_spec(&manifest.params[2]).ui, ParamUi::Pixels));
        assert!(matches!(param_spec(&manifest.params[3]).ui, ParamUi::Point3));

        let mut values = crate::Params::default();
        values.values.insert("amount".into(), Value::Scalar(1.25));
        values.values.insert("opacity".into(), Value::Scalar(72.0));
        values.values.insert("radius".into(), Value::Scalar(14.0));
        values.values.insert("position".into(), Value::Vec3([1.0, 2.0, 3.0]));
        let ctx = EffectCtx {
            params: &values,
            time: 0.0,
            layer_size: [100.0, 100.0],
            seed: 1,
            adjustment: false,
            env: Default::default(),
        };
        assert_eq!(flatten_with_geometry(&manifest, &ctx, [0.0, 0.0], 1.0), vec![1.25, 72.0, 14.0, 1.0, 2.0, 3.0]);
    }

    #[test]
    fn structured_controls_map_to_native_ui_and_preserve_project_values() {
        let manifest = PluginManifest {
            api: PLUGIN_API_VERSION,
            id: "org.example.structured-controls".into(),
            name: "Structured controls".into(),
            category: "Stylize".into(),
            version: String::new(),
            author: String::new(),
            description: String::new(),
            params: vec![
                PluginParam { id: "title".into(), name: "Title".into(), kind: PluginParamKind::Text { default: "Title".into() } },
                PluginParam { id: "lut".into(), name: "LUT".into(), kind: PluginParamKind::File { default: String::new(), filters: vec!["cube".into(), "3dl".into()] } },
                PluginParam { id: "source".into(), name: "Source layer".into(), kind: PluginParamKind::Layer { default: None } },
                PluginParam { id: "ramp".into(), name: "Ramp".into(), kind: PluginParamKind::Gradient { default: Gradient::default() } },
                PluginParam { id: "path".into(), name: "Path".into(), kind: PluginParamKind::Path { default: ShapePath::polygon(&[[0.0, 0.0], [1.0, 1.0]], true) } },
                PluginParam { id: "mask".into(), name: "Mask".into(), kind: PluginParamKind::Mask { default: 0.0 } },
                PluginParam { id: "internal".into(), name: "Internal".into(), kind: PluginParamKind::Hidden { default: 1.0 } },
            ],
        };
        assert!(manifest.validate().is_ok());
        assert_eq!(manifest.flat_len(), 2);
        assert!(matches!(param_spec(&manifest.params[0]).ui, ParamUi::Text));
        assert!(matches!(param_spec(&manifest.params[1]).ui, ParamUi::File { .. }));
        assert!(matches!(param_spec(&manifest.params[2]).ui, ParamUi::Layer));
        assert!(matches!(param_spec(&manifest.params[3]).ui, ParamUi::Gradient));
        assert!(matches!(param_spec(&manifest.params[4]).ui, ParamUi::Path));
        assert!(matches!(param_spec(&manifest.params[5]).ui, ParamUi::Mask));
        assert!(matches!(param_spec(&manifest.params[6]).ui, ParamUi::Hidden));

        let mut values = crate::Params::default();
        values.values.insert("title".into(), Value::Str("Ae plugin".into()));
        values.values.insert("lut".into(), Value::Str("warm.cube".into()));
        values.values.insert("source".into(), Value::Layer(Some(77)));
        values.values.insert("ramp".into(), Value::Gradient(Gradient::default()));
        values.values.insert("path".into(), Value::Path(ShapePath::polygon(&[[0.0, 0.0], [3.0, 4.0]], true)));
        values.values.insert("mask".into(), Value::Scalar(2.0));
        values.values.insert("internal".into(), Value::Scalar(0.5));
        let params = PluginParams { manifest: &manifest, flat: &[2.0, 0.5], values: &values };

        assert_eq!(params.string("title"), Some("Ae plugin"));
        assert_eq!(params.string("lut"), Some("warm.cube"));
        assert_eq!(params.layer("source"), Some(Some(77)));
        assert!(params.gradient("ramp").is_some());
        assert_eq!(params.path("path").unwrap().vertices.len(), 2);
        assert_eq!(params.typed_values().len(), 5);
        assert!(params.value("not-declared").is_none());

        // Older project files may omit new properties; the structured ABI still receives
        // their manifest defaults rather than silently falling back to ec_render v1.
        let empty_values = crate::Params::default();
        let defaults = PluginParams { manifest: &manifest, flat: &[], values: &empty_values };
        // Text, file, layer, gradient and path defaults are all preserved.
        assert_eq!(defaults.typed_values().len(), 5);
        assert_eq!(defaults.typed_values().get("title"), Some(&Value::Str("Title".into())));
    }

    #[test]
    fn structured_control_defaults_are_bounded_and_validated() {
        let mut manifest = PluginManifest {
            api: PLUGIN_API_VERSION,
            id: "org.example.structured-validation".into(),
            name: "Structured validation".into(),
            category: "Stylize".into(),
            version: String::new(),
            author: String::new(),
            description: String::new(),
            params: vec![PluginParam {
                id: "ramp".into(),
                name: "Ramp".into(),
                kind: PluginParamKind::Gradient { default: Gradient { colors: vec![(f64::NAN, [1.0; 4])], opacities: vec![(0.0, 1.0)] } },
            }],
        };
        assert!(manifest.validate().is_err());
        manifest.params[0].kind = PluginParamKind::File {
            default: String::new(),
            filters: vec!["../../secret".into()],
        };
        assert!(manifest.validate().is_err());
    }

    #[test]
    fn manifest_rejects_non_finite_xyz_defaults() {
        let mut manifest = PluginManifest {
            api: PLUGIN_API_VERSION,
            id: "org.example.bad-xyz".into(),
            name: "Bad XYZ".into(),
            category: "Stylize".into(),
            version: String::new(),
            author: String::new(),
            description: String::new(),
            params: vec![PluginParam {
                id: "position".into(),
                name: "Position".into(),
                kind: PluginParamKind::Point3 { default: [0.0, f64::NAN, 1.0] },
            }],
        };
        assert!(manifest.validate().is_err());
        manifest.params[0].kind = PluginParamKind::Point3 { default: [0.0, 0.0, 1.0] };
        assert!(manifest.validate().is_ok());
    }
}
