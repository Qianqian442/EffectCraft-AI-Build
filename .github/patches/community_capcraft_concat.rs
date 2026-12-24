// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 CapCraft Forge contributors
//
// EFFECTCRAFT_CAPCRAFT_CONCAT_WGSL_V1
//
// The Concat packages remain the source of truth: this adapter keeps their
// original ShaderPass, WGSL source, parameter byte layout and multi-stage
// passes. Ae's native EffectPlugin call path invokes Concat's GPU compositor.
// The bridge currently converts Ae's premultiplied float frame to Concat's
// SDR RGBA8 frame and back; HDR/extended-range input is explicitly rejected.

use std::collections::BTreeMap;
use std::sync::{Arc, Mutex, OnceLock};

use concat_core::frame::Frame;
use concat_core::time::Rational;
use concat_effects::{Catalogue, Kind, Package, ParamType};
use concat_render::{
    Compositor, FramePlan, PlannedLayer, WgpuCompositor, detached_clip,
};
use crate::plugin::{
    EffectPlugin, PluginManifest, PluginParam, PluginParamKind, PluginParams, PluginFrame,
    PLUGIN_API_VERSION, register_plugin,
};

const MAX_CURVE_POINTS: usize = 8;
const MODULE_MARKER: &str = "EFFECTCRAFT_CAPCRAFT_CONCAT_WGSL_V1";

#[derive(Clone)]
enum ParamBinding {
    Scalar { key: String, id: String },
    Bool { key: String, id: String },
    Enum { key: String, id: String, values: Vec<f64> },
    Color { key: String, id: String },
    Point { key: String, x: String, y: String },
    Wheel { key: String, x: String, y: String, master: String },
    Curve { key: String, count: String, points: Vec<(String, String)> },
}

struct ConcatEffect {
    package: Package,
    manifest: PluginManifest,
    bindings: Vec<ParamBinding>,
}

fn color_from_packed(value: f64) -> [f64; 4] {
    let packed = value.max(0.0) as u32;
    [
        f64::from((packed >> 24) & 0xff) / 255.0,
        f64::from((packed >> 16) & 0xff) / 255.0,
        f64::from((packed >> 8) & 0xff) / 255.0,
        f64::from(packed & 0xff) / 255.0,
    ]
}

fn decimals_for_step(step: f64) -> u8 {
    if !step.is_finite() || step <= 0.0 || step >= 1.0 {
        return 0;
    }
    (-step.log10()).ceil().clamp(0.0, 4.0) as u8
}

fn slider(
    params: &mut Vec<PluginParam>,
    id: String,
    name: String,
    default: f64,
    min: f64,
    max: f64,
    step: f64,
) {
    params.push(PluginParam {
        id,
        name,
        kind: PluginParamKind::Slider {
            default: default.clamp(min, max),
            min,
            max,
            slider_min: Some(min),
            slider_max: Some(max),
            decimals: decimals_for_step(step),
        },
    });
}

fn translated_word(word: &str) -> Option<&'static str> {
    Some(match word.to_ascii_lowercase().as_str() {
        "amount" => "强度",
        "intensity" => "强度",
        "strength" => "强度",
        "mix" => "混合",
        "opacity" => "不透明度",
        "speed" => "速度",
        "size" => "大小",
        "radius" => "半径",
        "angle" => "角度",
        "direction" => "方向",
        "position" => "位置",
        "scale" => "缩放",
        "width" => "宽度",
        "height" => "高度",
        "threshold" => "阈值",
        "frequency" => "频率",
        "phase" => "相位",
        "time" => "时间",
        "duration" => "时长",
        "blur" => "模糊",
        "color" | "colour" => "颜色",
        "hue" => "色相",
        "saturation" => "饱和度",
        "brightness" => "亮度",
        "contrast" => "对比度",
        "exposure" => "曝光",
        "temperature" => "色温",
        "tint" => "色调",
        "red" => "红色",
        "green" => "绿色",
        "blue" => "蓝色",
        "x" => "横向",
        "y" => "纵向",
        "seed" => "随机种子",
        "count" => "数量",
        "levels" => "色阶",
        "steps" => "阶数",
        "mode" => "模式",
        "type" => "类型",
        "offset" => "偏移",
        "falloff" => "衰减",
        "blend" => "混合",
        "start" => "起点",
        "end" => "终点",
        "left" => "左侧",
        "right" => "右侧",
        "top" => "顶部",
        "bottom" => "底部",
        "softness" => "柔和度",
        "hardness" => "硬度",
        "noise" => "噪波",
        "grain" => "颗粒",
        "octaves" => "层数",
        "quality" => "质量",
        "bias" => "偏差",
        "gain" => "增益",
        "white" => "白点",
        "black" => "黑点",
        "fade" => "淡化",
        "lift" => "阴影",
        "gamma" => "伽马",
        "vibrance" => "自然饱和度",
        "detail" => "细节",
        "smooth" => "平滑",
        "amounts" => "强度",
        "distance" => "距离",
        "spread" => "扩散",
        "ratio" => "比例",
        "aspect" => "宽高比",
        "rotation" => "旋转",
        "pivot" => "轴心",
        "中心" => "中心",
        _ => return None,
    })
}

fn chinese_label(raw: &str, fallback: String) -> String {
    let mut translated = Vec::new();
    for token in raw.split(|c: char| !c.is_ascii_alphanumeric()) {
        if token.is_empty() {
            continue;
        }
        let Some(word) = translated_word(token) else {
            return fallback;
        };
        translated.push(word);
    }
    if translated.is_empty() {
        fallback
    } else {
        translated.join("")
    }
}

fn chinese_effect_name(raw: &str, id: &str) -> String {
    match raw.to_ascii_lowercase().as_str() {
        "invert" => "反相".to_owned(),
        "color wheels" | "colour wheels" => "颜色分级色轮".to_owned(),
        "posterize" => "色调分离".to_owned(),
        "adjust+" => "高级调整".to_owned(),
        "clean picture" => "画面净化".to_owned(),
        "camera shake" => "摄像机抖动".to_owned(),
        "chromatic aberration" => "色差".to_owned(),
        _ => format!("CapCraft 效果 {}", id.rsplit('.').next().unwrap_or("")),
    }
}

fn chinese_category(raw: &str) -> String {
    let lower = raw.to_ascii_lowercase();
    let value = match lower.as_str() {
        "color" | "colour" | "color & light" => "颜色与光效",
        "light" | "lighting" => "光效",
        "blur" => "模糊",
        "distort" | "distortion" => "扭曲",
        "stylize" | "stylise" => "风格化",
        "film" | "retro" => "胶片与复古",
        "motion" | "shake" => "运动",
        "noise" | "texture" => "噪波与纹理",
        "keying" | "matte" => "抠像与遮罩",
        "transition" | "transitions" => "转场",
        _ => "CapCraft 效果",
    };
    value.to_owned()
}

impl ConcatEffect {
    fn from_package(package: Package) -> Result<Option<Self>, String> {
        if !matches!(package.kind(), Kind::Effect | Kind::Filter | Kind::Generator)
            || package.shader().is_none()
        {
            return Ok(None);
        }

        let mut ui_params = Vec::new();
        let mut bindings = Vec::new();

        for (index, param) in package.manifest.params.iter().enumerate() {
            let base_id = format!("p{index}");
            let label = chinese_label(
                &param.label,
                format!("参数{}", index + 1),
            );
            match param.kind {
                ParamType::Float | ParamType::Int => {
                    if !param.min.is_finite()
                        || !param.max.is_finite()
                        || !param.default.is_finite()
                        || param.min > param.max
                    {
                        return Err(format!("{}: invalid numeric range for {}", package.id(), param.key));
                    }
                    slider(
                        &mut ui_params,
                        base_id.clone(),
                        format!("{label} {}", index + 1),
                        param.default,
                        param.min,
                        param.max,
                        param.step,
                    );
                    bindings.push(ParamBinding::Scalar {
                        key: param.key.clone(),
                        id: base_id,
                    });
                }
                ParamType::Bool => {
                    ui_params.push(PluginParam {
                        id: base_id.clone(),
                        name: format!("{label} {}", index + 1),
                        kind: PluginParamKind::Checkbox {
                            default: param.default >= 0.5,
                        },
                    });
                    bindings.push(ParamBinding::Bool {
                        key: param.key.clone(),
                        id: base_id,
                    });
                }
                ParamType::Enum => {
                    if param.values.is_empty() {
                        return Err(format!("{}: enum {} has no values", package.id(), param.key));
                    }
                    let options: Vec<String> = (0..param.values.len())
                        .map(|option_index| {
                            param.labels.get(option_index)
                                .map(|label| chinese_label(label, format!("选项{}", option_index + 1)))
                                .unwrap_or_else(|| format!("选项{}", option_index + 1))
                        })
                        .collect();
                    let default_index = param.values.iter()
                        .enumerate()
                        .min_by(|(_, a), (_, b)| {
                            (*a - param.default).abs().total_cmp(&(*b - param.default).abs())
                        })
                        .map(|(i, _)| i)
                        .unwrap_or(0) as u32;
                    ui_params.push(PluginParam {
                        id: base_id.clone(),
                        name: format!("{label} {}", index + 1),
                        kind: PluginParamKind::Popup {
                            options,
                            default: default_index,
                        },
                    });
                    bindings.push(ParamBinding::Enum {
                        key: param.key.clone(),
                        id: base_id,
                        values: param.values.clone(),
                    });
                }
                ParamType::Color => {
                    ui_params.push(PluginParam {
                        id: base_id.clone(),
                        name: format!("{label} {}", index + 1),
                        kind: PluginParamKind::Color {
                            default: color_from_packed(param.default),
                        },
                    });
                    bindings.push(ParamBinding::Color {
                        key: param.key.clone(),
                        id: base_id,
                    });
                }
                ParamType::Point => {
                    let x = format!("{base_id}_x");
                    let y = format!("{base_id}_y");
                    slider(&mut ui_params, x.clone(), format!("{label} 横向"), 0.5, 0.0, 1.0, 0.001);
                    slider(&mut ui_params, y.clone(), format!("{label} 纵向"), 0.5, 0.0, 1.0, 0.001);
                    bindings.push(ParamBinding::Point {
                        key: param.key.clone(),
                        x,
                        y,
                    });
                }
                ParamType::Wheel => {
                    let x = format!("{base_id}_x");
                    let y = format!("{base_id}_y");
                    let master = format!("{base_id}_m");
                    slider(&mut ui_params, x.clone(), format!("{label} 色轮横向"), 0.0, -1.0, 1.0, 0.001);
                    slider(&mut ui_params, y.clone(), format!("{label} 色轮纵向"), 0.0, -1.0, 1.0, 0.001);
                    slider(
                        &mut ui_params,
                        master.clone(),
                        format!("{label} 明暗"),
                        param.default,
                        param.min,
                        param.max,
                        param.step,
                    );
                    bindings.push(ParamBinding::Wheel {
                        key: param.key.clone(),
                        x,
                        y,
                        master,
                    });
                }
                ParamType::Curve => {
                    let count = format!("{base_id}_count");
                    slider(
                        &mut ui_params,
                        count.clone(),
                        format!("{label} 控制点数量"),
                        2.0,
                        2.0,
                        MAX_CURVE_POINTS as f64,
                        1.0,
                    );
                    let mut points = Vec::with_capacity(MAX_CURVE_POINTS);
                    for point_index in 0..MAX_CURVE_POINTS {
                        let x = format!("{base_id}_pt{point_index}_x");
                        let y = format!("{base_id}_pt{point_index}_y");
                        let (default_x, default_y) = match point_index {
                            0 => (0.0, 0.0),
                            1 => (1.0, 1.0),
                            _ => (0.5, 0.5),
                        };
                        slider(
                            &mut ui_params,
                            x.clone(),
                            format!("{label} 点{}横向", point_index + 1),
                            default_x,
                            0.0,
                            1.0,
                            0.001,
                        );
                        slider(
                            &mut ui_params,
                            y.clone(),
                            format!("{label} 点{}纵向", point_index + 1),
                            default_y,
                            0.0,
                            1.0,
                            0.001,
                        );
                        points.push((x, y));
                    }
                    bindings.push(ParamBinding::Curve {
                        key: param.key.clone(),
                        count,
                        points,
                    });
                }
            }
        }

        let id = format!("capcraft.concat.{}", package.id());
        let manifest = PluginManifest {
            api: PLUGIN_API_VERSION,
            id,
            name: chinese_effect_name(&package.manifest.effect.name, package.id()),
            category: chinese_category(&package.manifest.effect.category),
            version: package.manifest.effect.version.to_string(),
            author: format!("CapCraft Forge / {}", package.id().split('.').next().unwrap_or("community")),
            description: "来自 CapCraft Forge 的原生 WGSL 效果；沿用原始着色器和参数定义。".to_owned(),
            params: ui_params,
        };
        manifest.validate()?;

        Ok(Some(Self {
            package,
            manifest,
            bindings,
        }))
    }

    fn values(&self, params: &PluginParams<'_>) -> BTreeMap<String, f64> {
        let mut values = BTreeMap::new();
        for binding in &self.bindings {
            match binding {
                ParamBinding::Scalar { key, id } => {
                    values.insert(key.clone(), params.f(id));
                }
                ParamBinding::Bool { key, id } => {
                    values.insert(key.clone(), if params.b(id) { 1.0 } else { 0.0 });
                }
                ParamBinding::Enum { key, id, values: choices } => {
                    let index = params.f(id).round().max(0.0) as usize;
                    values.insert(
                        key.clone(),
                        choices.get(index).copied().unwrap_or_else(|| choices[0]),
                    );
                }
                ParamBinding::Color { key, id } => {
                    let rgba = params.color(id);
                    let channel = |value: f64| (value.clamp(0.0, 1.0) * 255.0).round() as u32;
                    let packed = (channel(rgba[0]) << 24)
                        | (channel(rgba[1]) << 16)
                        | (channel(rgba[2]) << 8)
                        | channel(rgba[3]);
                    values.insert(key.clone(), f64::from(packed));
                }
                ParamBinding::Point { key, x, y } => {
                    values.insert(format!("{key}.x"), params.f(x));
                    values.insert(format!("{key}.y"), params.f(y));
                }
                ParamBinding::Wheel { key, x, y, master } => {
                    values.insert(format!("{key}.x"), params.f(x));
                    values.insert(format!("{key}.y"), params.f(y));
                    values.insert(format!("{key}.m"), params.f(master));
                }
                ParamBinding::Curve { key, count, points } => {
                    let used = params.f(count).round().clamp(2.0, MAX_CURVE_POINTS as f64) as usize;
                    for (point_index, (x, y)) in points.iter().enumerate().take(used) {
                        values.insert(format!("{key}.{point_index}.x"), params.f(x));
                        values.insert(format!("{key}.{point_index}.y"), params.f(y));
                    }
                }
            }
        }
        values
    }
}

impl EffectPlugin for ConcatEffect {
    fn manifest(&self) -> &PluginManifest {
        &self.manifest
    }

    fn supports_float(&self) -> bool {
        false
    }

    fn render(
        &self,
        frame: &mut PluginFrame<'_>,
        params: &PluginParams<'_>,
        time: f64,
    ) -> Result<(), String> {
        if frame.width == 0 || frame.height == 0 {
            return Err("Concat shader received an empty frame.".to_owned());
        }
        let pixel_count = (frame.width as usize)
            .checked_mul(frame.height as usize)
            .ok_or_else(|| "Concat frame dimensions overflowed.".to_owned())?;
        if pixel_count != frame.pixels.len() {
            return Err("Concat frame storage does not match its dimensions.".to_owned());
        }

        let mut rgba = Vec::new();
        rgba.try_reserve_exact(pixel_count.saturating_mul(4))
            .map_err(|error| format!("Cannot allocate Concat frame: {error}"))?;
        for pixel in frame.pixels.iter() {
            let alpha = pixel[3];
            if !alpha.is_finite() || !(0.0..=1.0).contains(&alpha) {
                return Err("Concat WGSL bridge currently accepts SDR alpha in 0..1 only.".to_owned());
            }
            for channel in 0..3 {
                let premultiplied = pixel[channel];
                if !premultiplied.is_finite() || premultiplied < -0.00001 || premultiplied > alpha + 0.0001 {
                    return Err("Concat WGSL bridge rejects HDR or non-premultiplied extended-range pixels.".to_owned());
                }
                let straight = if alpha > 0.000001 { premultiplied / alpha } else { 0.0 };
                if !(0.0..=1.0).contains(&straight) {
                    return Err("Concat WGSL bridge currently accepts SDR RGB in 0..1 only.".to_owned());
                }
                rgba.push(linear_to_srgb8(straight));
            }
            rgba.push((alpha * 255.0).round() as u8);
        }

        let input = Frame::from_rgba(frame.width, frame.height, rgba)
            .ok_or_else(|| "Concat could not create its input frame.".to_owned())?;
        let mut layer = PlannedLayer::picture(detached_clip(), Arc::new(input));
        let pass = self.package.pass(&self.values(params), None)
            .ok_or_else(|| format!("{} has no renderable WGSL pass.", self.package.id()))?;
        layer.effects.push(pass);

        let mut plan = FramePlan::empty(frame.width, frame.height);
        plan.canvas = [0, 0, 0, 0];
        let seconds = if time.is_finite() { time.clamp(-1_000_000.0, 1_000_000.0) } else { 0.0 };
        plan.time = Rational::new((seconds * 1_000_000.0).round() as i64, 1_000_000);
        plan.layers.push(layer);

        let rendered = render_concat_plan(&plan)?;
        let output = rendered.pixels();
        if output.len() != pixel_count.saturating_mul(4) {
            return Err("Concat returned a malformed RGBA frame.".to_owned());
        }
        for (destination, source) in frame.pixels.iter_mut().zip(output.chunks_exact(4)) {
            let alpha = f32::from(source[3]) / 255.0;
            let convert = |value: u8| srgb8_to_linear(value) * alpha;
            *destination = [
                convert(source[0]),
                convert(source[1]),
                convert(source[2]),
                alpha,
            ];
        }
        Ok(())
    }

    fn source(&self) -> String {
        "CapCraft Forge Concat / original WGSL".to_owned()
    }
}

fn linear_to_srgb8(value: f32) -> u8 {
    let encoded = if value <= 0.0031308 {
        12.92 * value
    } else {
        1.055 * value.powf(1.0 / 2.4) - 0.055
    };
    (encoded.clamp(0.0, 1.0) * 255.0).round() as u8
}

fn srgb8_to_linear(value: u8) -> f32 {
    let encoded = f32::from(value) / 255.0;
    if encoded <= 0.04045 {
        encoded / 12.92
    } else {
        ((encoded + 0.055) / 1.055).powf(2.4)
    }
}

static CONCAT_RENDERER: OnceLock<Mutex<Option<WgpuCompositor>>> = OnceLock::new();

fn renderer_lock() -> &'static Mutex<Option<WgpuCompositor>> {
    CONCAT_RENDERER.get_or_init(|| Mutex::new(None))
}

fn renderer_available() -> bool {
    let mut guard = match renderer_lock().lock() {
        Ok(guard) => guard,
        Err(_) => return false,
    };
    if guard.is_none() {
        *guard = WgpuCompositor::new();
    }
    guard.is_some()
}

fn render_concat_plan(plan: &FramePlan) -> Result<Frame, String> {
    let mut guard = renderer_lock()
        .lock()
        .map_err(|_| "Concat GPU renderer lock is poisoned.".to_owned())?;
    if guard.is_none() {
        *guard = WgpuCompositor::new();
    }
    let compositor = guard.as_mut()
        .ok_or_else(|| "No compatible Concat GPU adapter is available.".to_owned())?;
    let max_side = compositor.max_side();
    if plan.width > max_side || plan.height > max_side {
        return Err(format!(
            "Concat GPU device limit is {max_side}px per side; frame is {}x{}.",
            plan.width,
            plan.height
        ));
    }
    Ok(compositor.render(plan))
}

fn register_inner() -> Result<usize, String> {
    let mut registered = 0usize;
    let mut rejected = Vec::new();

    for package in Catalogue::builtin().packages() {
        let adapter = match ConcatEffect::from_package(package.clone()) {
            Ok(Some(adapter)) => adapter,
            Ok(None) => continue,
            Err(error) => {
                rejected.push(error);
                continue;
            }
        };
        match register_plugin(Arc::new(adapter)) {
            Ok(_) => registered += 1,
            Err(error) => rejected.push(error),
        }
    }

    if !rejected.is_empty() {
        log::warn!(
            "CapCraft Concat WGSL registration: {registered} accepted, {} skipped; first: {}",
            rejected.len(),
            rejected[0]
        );
    }
    if registered == 0 {
        return Err("No CapCraft Concat WGSL effects could be registered.".to_owned());
    }
    log::info!("Registered {registered} CapCraft Concat WGSL effects in Ae's shared effect registry.");
    Ok(registered)
}

static REGISTERED: OnceLock<Result<usize, String>> = OnceLock::new();

pub fn register() -> Result<usize, String> {
    REGISTERED.get_or_init(register_inner).clone()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;

    fn default_flat(manifest: &PluginManifest) -> Vec<f64> {
        let mut flat = Vec::new();
        for param in &manifest.params {
            match &param.kind {
                PluginParamKind::Slider { default, .. } | PluginParamKind::Angle { default } => flat.push(*default),
                PluginParamKind::Checkbox { default } => flat.push(if *default { 1.0 } else { 0.0 }),
                PluginParamKind::Popup { default, .. } => flat.push(f64::from(*default)),
                PluginParamKind::Point { default } => flat.extend(default.iter().copied()),
                PluginParamKind::Color { default } => flat.extend(default.iter().copied()),
                PluginParamKind::Text { .. } => {}
            }
        }
        flat
    }

    #[test]
    fn supported_concat_shader_packages_map_to_valid_native_parameters() {
        let catalogue = Catalogue::builtin();
        let mut supported = 0usize;
        let mut ids = std::collections::HashSet::new();
        for package in catalogue.packages() {
            let Ok(Some(adapter)) = ConcatEffect::from_package(package.clone()) else {
                continue;
            };
            adapter.manifest.validate().expect("native schema");
            assert!(ids.insert(adapter.manifest.id.clone()), "duplicate {}", adapter.manifest.id);
            assert!(!adapter.manifest.params.is_empty() || package.manifest.params.is_empty());
            supported += 1;
        }
        assert_eq!(supported, 199, "all 199 source-inventoried Concat effect/filter WGSL packages must adapt; got {supported}");
    }

    #[test]
    fn color_wheels_keep_compound_wheel_values() {
        let package = Catalogue::builtin()
            .get("concat.color-wheels")
            .expect("pinned colour wheels package")
            .clone();
        let adapter = ConcatEffect::from_package(package).expect("adapter builds").expect("WGSL filter");
        let lift = adapter.bindings.iter().find_map(|binding| match binding {
            ParamBinding::Wheel { key, x, y, master } if key == "lift" => Some((x.clone(), y.clone(), master.clone())),
            _ => None,
        }).expect("lift wheel maps as x/y/master");
        let mut flat = default_flat(&adapter.manifest);
        for (index, param) in adapter.manifest.params.iter().enumerate() {
            let base = adapter.manifest.params[..index].iter().map(|p| p.kind.width()).sum::<usize>();
            if param.id == lift.0 { flat[base] = 0.25; }
            if param.id == lift.1 { flat[base] = -0.5; }
            if param.id == lift.2 { flat[base] = 0.75; }
        }
        let texts = HashMap::new();
        let params = PluginParams { manifest: &adapter.manifest, flat: &flat, texts: &texts };
        let values = adapter.values(&params);
        assert_eq!(values.get("lift.x"), Some(&0.25));
        assert_eq!(values.get("lift.y"), Some(&-0.5));
        assert_eq!(values.get("lift.m"), Some(&0.75));
    }

    #[test]
    fn invert_shader_changes_pixels_through_concat_renderer_when_gpu_is_available() {
        let package = Catalogue::builtin().get("capcraft.invert")
            .expect("pinned invert WGSL package").clone();
        let adapter = ConcatEffect::from_package(package).expect("adapter builds").expect("WGSL effect");
        if !renderer_available() {
            eprintln!("Skipping WGSL pixel smoke: this runner has no supported wgpu adapter.");
            return;
        }
        let flat = default_flat(&adapter.manifest);
        let texts = HashMap::new();
        let params = PluginParams { manifest: &adapter.manifest, flat: &flat, texts: &texts };
        let mut pixels = [[0.2, 0.2, 0.2, 1.0]];
        let original = pixels[0];
        let mut frame = PluginFrame { width: 1, height: 1, pixels: &mut pixels, scale: 1.0 };
        adapter.render(&mut frame, &params, 0.0).expect("Concat WGSL render");
        assert_ne!(frame.pixels[0], original, "the native Concat shader must alter the input pixels");
    }
}
