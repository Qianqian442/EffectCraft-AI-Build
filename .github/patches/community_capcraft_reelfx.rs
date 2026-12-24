// EFFECTCRAFT_CAPCRAFT_FORGE_REELFX_V1
// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 CapCraft Forge contributors
// SPDX-FileCopyrightText: 2026 Vibha Ramprakash (claude-video-effects, MIT)
//
// Adapter: CapCraft Forge's 51 ReelFX routines become ordinary Ae effects.
// Ae still owns project data, evaluated/keyframed parameters, undo, preview and export.
// The shared effect registry makes these adapters discoverable from all editor surfaces.

use std::collections::{BTreeMap, HashSet};
use std::sync::{Arc, OnceLock};

use tiny_skia::{IntSize, Pixmap};

use crate::plugin::{
    self, EffectPlugin, PluginFrame, PluginManifest, PluginParam, PluginParamKind, PluginParams,
};

struct CapCraftReelFx {
    source_effect: &'static capcraft_reelfx::Effect,
    setting_ids: Vec<(capcraft_reelfx::Setting, String)>,
    manifest: PluginManifest,
}

fn chinese_effect_name(id: &str, fallback: &str) -> String {
    let name = match id {
        "noise" => "短片叠影",
        "lineup" => "卡片阵列",
        "locked-on" => "人脸锁定",
        "orbit" => "环绕卡片",
        "lean-in" => "快速推近",
        "backdrop-word" => "背景大字",
        "spotlight" => "人物聚光",
        "the-bill" => "清单票据",
        "moody" => "电影氛围调色",
        "swipe" => "前后对比滑动",
        "todo" => "待办清单",
        "tap" => "关注按钮",
        "pause-point" => "定格指示",
        "uninstall" => "故障卸载条",
        "reel-frame" => "短片画框",
        "shortcut-rain" => "快捷键雨",
        "reject-stamp" => "红色拒绝印章",
        "countdown-flip" => "翻页倒计时",
        "rabbit-hole" => "旋转隧道",
        "cover-star" => "杂志封面",
        "scribble" => "手绘涂鸦",
        "glass-widgets" => "玻璃浮窗",
        "red-collage" => "红色拼贴",
        "split-headline" => "分屏标题",
        "pastel-word" => "粉彩文字",
        "check-pills" => "清单胶囊",
        "timeline" => "剪辑时间线",
        "headline-box" => "双行标题框",
        "profile-wall" => "作品墙",
        "tier-list" => "等级榜单",
        "broll-split" => "画中画分割",
        "phone-fan" => "手机扇形展开",
        "dot-reveal" => "点阵显影",
        "headline-wall" => "标题墙",
        "checklist" => "逐项核对",
        "liquid-glass-graph" => "液态玻璃图表",
        "comment-box" => "评论卡片",
        "carousel-spin" => "三维旋转轮播",
        "match-cut" => "匹配剪辑",
        "apple-toggles" => "开关面板",
        "led-sign" => "霓虹灯牌",
        "slow-push" => "电影慢推",
        "over-the-shoulder-zoom" => "双角放大图表",
        "messages" => "消息通知",
        "place-in-grid" => "九宫格排布",
        "tape-label" => "胶带标签",
        "select-resize" => "选框缩放",
        "wave-trim" => "静音剪除",
        "huge-strike" => "巨型划线文字",
        "crayon-write" => "蜡笔书写",
        "fan-build" => "扇形展开",
        _ => return fallback.to_string(),
    };
    name.to_string()
}

fn chinese_description(id: &str, fallback: &str) -> String {
    let description = match id {
        "noise" => "多张短片画面依次叠加，形成动态卡片墙。",
        "lineup" => "多张编号卡片按弧线展开。",
        "locked-on" => "为主体添加取景框和锁定提示。",
        "orbit" => "卡片围绕画面主体旋转排列。",
        "lean-in" => "快速推近并突出重点文字。",
        "backdrop-word" => "在主体后方显示醒目的大字。",
        "spotlight" => "压暗环境并突出主体光照。",
        "the-bill" => "生成逐行展开的票据式文字卡。",
        "moody" => "应用偏暗、柔和的电影色调。",
        "swipe" => "以滑动分界线展示前后画面对比。",
        "todo" => "显示逐项勾选的任务卡片。",
        "tap" => "弹出关注按钮并播放状态变化。",
        "pause-point" => "定格画面并添加指示箭头。",
        "uninstall" => "播放故障风格的卸载进度动画。",
        "reel-frame" => "将画面收进竖屏短片卡片。",
        "shortcut-rain" => "在背景中生成下落的快捷键。",
        "reject-stamp" => "添加醒目的红色印章动画。",
        "countdown-flip" => "显示翻页式倒计时。",
        "rabbit-hole" => "生成旋转、缩放的隧道效果。",
        "cover-star" => "将画面设计成杂志封面。",
        "scribble" => "绘制环绕主体的手绘线条。",
        "glass-widgets" => "生成半透明玻璃信息卡片。",
        "red-collage" => "组合黑白画面、红色文字和拼贴层。",
        "split-headline" => "以分屏版式显示标题卡片。",
        "pastel-word" => "生成粉彩背景和醒目文字。",
        "check-pills" => "生成网格背景和逐项点选胶囊。",
        "timeline" => "叠加电影时间码、录制标记和播放头。",
        "headline-box" => "以双行版式强调标题。",
        "profile-wall" => "生成作品墙和动态计数。",
        "tier-list" => "将选中内容放入等级列表。",
        "broll-split" => "将辅助画面和主体分屏呈现。",
        "phone-fan" => "以扇形方式展开多张手机画面。",
        "dot-reveal" => "通过动态点阵显现画面。",
        "headline-wall" => "堆叠多条标题并显示统计数字。",
        "checklist" => "逐项旋转并勾选任务。",
        "liquid-glass-graph" => "显示玻璃质感图表和动态数值。",
        "comment-box" => "生成评论卡片、输入和回应动画。",
        "carousel-spin" => "以三维轮播方式排列画面卡片。",
        "match-cut" => "通过标题标记形成匹配剪辑视觉。",
        "apple-toggles" => "生成逐项开启的设置开关卡片。",
        "led-sign" => "生成逐字点亮的霓虹灯牌。",
        "slow-push" => "缓慢推近主体并柔化背景。",
        "over-the-shoulder-zoom" => "在主体两侧依次显示放大图表。",
        "messages" => "依次弹出消息通知卡片。",
        "place-in-grid" => "将画面缩小并布置在九宫格中。",
        "tape-label" => "添加胶带质感的文字标签。",
        "select-resize" => "显示选区并播放拖动缩放动画。",
        "wave-trim" => "显示静音区段被剪除的过程。",
        "huge-strike" => "以巨型文字和划线突出重点。",
        "crayon-write" => "用蜡笔笔触绘制文字和下划线。",
        "fan-build" => "将多张画面卡片逐一扇形展开。",
        _ => fallback,
    };
    description.to_string()
}

fn chinese_param_label(key: &str, index: usize) -> String {
    let known = match key {
        "text" => "显示文字",
        "images" => "图片素材",
        "size" => "卡片大小",
        "zoom" => "缩放倍率",
        "look" => "视觉风格",
        "color" | "colour" => "颜色",
        "strength" => "效果强度",
        "push" => "推近幅度",
        "duration" => "持续时间",
        "speed" => "动画速度",
        "angle" => "旋转角度",
        "position" => "位置",
        "width" => "宽度",
        "height" => "高度",
        "count" => "数量",
        "font" => "字体",
        "headline" => "主标题",
        "subtitle" => "副标题",
        "label" => "标签文字",
        "before" => "前景文字",
        "after" => "后景文字",
        "opacity" => "不透明度",
        "blur" => "模糊程度",
        "glow" => "发光强度",
        "delay" => "延迟时间",
        "gap" => "间距",
        "rows" => "行数",
        "columns" => "列数",
        "color1" => "颜色一",
        "color2" => "颜色二",
        "color3" => "颜色三",
        "background" => "背景颜色",
        "accent" => "强调颜色",
        "mode" => "显示模式",
        "style" => "样式",
        "seed" => "随机种子",
        _ => "",
    };
    if !known.is_empty() {
        return known.to_string();
    }
    let tokens = key
        .split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|s| !s.is_empty())
        .map(|s| match s.to_ascii_lowercase().as_str() {
            "text" | "word" | "title" => "文字",
            "image" | "images" | "photo" | "picture" => "图片",
            "size" | "scale" => "大小",
            "zoom" => "缩放",
            "color" | "colour" => "颜色",
            "look" | "style" => "风格",
            "speed" => "速度",
            "time" | "duration" => "时长",
            "angle" | "rotation" => "角度",
            "width" => "宽度",
            "height" => "高度",
            "count" | "number" => "数量",
            "position" | "offset" => "位置",
            "opacity" => "不透明度",
            "strength" | "amount" => "强度",
            "blur" => "模糊",
            "glow" => "发光",
            "line" => "线条",
            "font" => "字体",
            "background" | "backdrop" => "背景",
            "foreground" => "前景",
            "delay" => "延迟",
            "gap" | "spacing" => "间距",
            "rows" => "行数",
            "columns" | "cols" => "列数",
            "radius" => "半径",
            "threshold" => "阈值",
            "intensity" => "强度",
            _ => "",
        })
        .filter(|s| !s.is_empty())
        .collect::<Vec<_>>();
    if tokens.is_empty() {
        format!("自定义参数{}", index + 1)
    } else {
        tokens.join("")
    }
}

fn parameter_id(key: &str, index: usize, used: &mut HashSet<String>) -> String {
    let mut id = key
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() { c.to_ascii_lowercase() } else { '_' })
        .collect::<String>();
    while id.starts_with('_') {
        id.remove(0);
    }
    while id.ends_with('_') {
        id.pop();
    }
    if id.is_empty() {
        id = format!("setting_{}", index + 1);
    }
    if !used.insert(id.clone()) {
        id = format!("{id}_{}", index + 1);
        used.insert(id.clone());
    }
    id
}

fn color_from_hex(value: &str) -> [f64; 4] {
    let s = value.trim().trim_start_matches('#');
    if s.len() == 6 {
        if let Ok(n) = u32::from_str_radix(s, 16) {
            return [
                ((n >> 16) & 255) as f64 / 255.0,
                ((n >> 8) & 255) as f64 / 255.0,
                (n & 255) as f64 / 255.0,
                1.0,
            ];
        }
    }
    [1.0, 1.0, 1.0, 1.0]
}

fn hex_from_color(c: [f64; 4]) -> String {
    let r = (c[0].clamp(0.0, 1.0) * 255.0).round() as u8;
    let g = (c[1].clamp(0.0, 1.0) * 255.0).round() as u8;
    let b = (c[2].clamp(0.0, 1.0) * 255.0).round() as u8;
    format!("#{r:02x}{g:02x}{b:02x}")
}

fn slider_kind(default: f64, key: &str) -> PluginParamKind {
    let default = if default.is_finite() { default.clamp(-1.0e9, 1.0e9) } else { 0.0 };
    if key.to_ascii_lowercase().contains("angle") || key.to_ascii_lowercase().contains("rotation") {
        return PluginParamKind::Angle { default };
    }
    let (min, max, slider_min, slider_max, decimals) = if (0.0..=1.0).contains(&default) {
        (0.0, 1.0, 0.0, 1.0, 2)
    } else if default > 1.0 {
        let suggested = (default * 3.0).max(default + 1.0).min(100_000.0);
        let max = suggested.max(default);
        (0.0, max, 0.0, suggested.min(max), 2)
    } else {
        let suggested = (default * 3.0).min(-1.0).max(-100_000.0);
        let min = suggested.min(default);
        (min, 0.0, suggested.max(min), 0.0, 2)
    };
    PluginParamKind::Slider {
        default,
        min,
        max,
        slider_min: Some(slider_min),
        slider_max: Some(slider_max),
        decimals,
    }
}

const REELFX_MAX_FRAME_PIXELS: usize = 8_294_400;
const REELFX_MAX_FRAME_WIDTH: usize = 7_680;
const REELFX_MAX_FRAME_HEIGHT: usize = 4_320;

fn checked_reelfx_frame_pixels(width: u32, height: u32, buffer_len: usize) -> Result<usize, String> {
    let (w, h) = (width as usize, height as usize);
    let pixels = w.checked_mul(h)
        .ok_or_else(|| "CapCraft ReelFX 画面尺寸溢出".to_string())?;
    if w == 0 || h == 0 || w > REELFX_MAX_FRAME_WIDTH || h > REELFX_MAX_FRAME_HEIGHT
        || pixels > REELFX_MAX_FRAME_PIXELS || buffer_len != pixels
    {
        return Err("画面超过此效果的移动端安全处理上限（最大 4K）".into());
    }
    Ok(pixels)
}

impl CapCraftReelFx {
    fn new(effect: &'static capcraft_reelfx::Effect) -> Self {
        let mut used = HashSet::new();
        used.insert("face_x".to_string());
        used.insert("face_y".to_string());
        used.insert("face_width".to_string());
        used.insert("fx_duration".to_string());
        used.insert("fx_strength".to_string());
        let mut params = vec![
            PluginParam {
                id: "face_x".into(),
                name: "主体水平位置".into(),
                kind: PluginParamKind::Slider {
                    default: 0.5,
                    min: 0.0,
                    max: 1.0,
                    slider_min: Some(0.0),
                    slider_max: Some(1.0),
                    decimals: 3,
                },
            },
            PluginParam {
                id: "face_y".into(),
                name: "主体垂直位置".into(),
                kind: PluginParamKind::Slider {
                    default: 0.33,
                    min: 0.0,
                    max: 1.0,
                    slider_min: Some(0.0),
                    slider_max: Some(1.0),
                    decimals: 3,
                },
            },
            PluginParam {
                id: "face_width".into(),
                name: "主体宽度".into(),
                kind: PluginParamKind::Slider {
                    default: 0.15,
                    min: 0.01,
                    max: 0.8,
                    slider_min: Some(0.01),
                    slider_max: Some(0.8),
                    decimals: 3,
                },
            },
            PluginParam {
                id: "fx_duration".into(),
                name: "持续时间".into(),
                kind: PluginParamKind::Slider {
                    default: 3.0,
                    min: 0.25,
                    max: 300.0,
                    slider_min: Some(0.5),
                    slider_max: Some(30.0),
                    decimals: 2,
                },
            },
            PluginParam {
                id: "fx_strength".into(),
                name: "效果强度".into(),
                kind: PluginParamKind::Slider {
                    default: 1.0,
                    min: 0.0,
                    max: 1.0,
                    slider_min: Some(0.0),
                    slider_max: Some(1.0),
                    decimals: 2,
                },
            },
        ];
        let mut setting_ids = Vec::new();
        for (index, setting) in capcraft_reelfx::settings(effect.name).into_iter().enumerate() {
            let id = parameter_id(&setting.key, index, &mut used);
            let name = chinese_param_label(&setting.key, index);
            let kind = match setting.kind {
                capcraft_reelfx::Kind::Text => PluginParamKind::Text {
                    default: setting.default.clone(),
                },
                capcraft_reelfx::Kind::Color => PluginParamKind::Color {
                    default: color_from_hex(&setting.default),
                },
                capcraft_reelfx::Kind::Number => {
                    let parsed = setting.default.parse::<f64>().unwrap_or(0.0);
                    let default = if parsed.is_finite() { parsed.clamp(-1.0e9, 1.0e9) } else { 0.0 };
                    slider_kind(default, &setting.key)
                }
            };
            params.push(PluginParam { id: id.clone(), name, kind });
            setting_ids.push((setting, id));
        }
        let manifest = PluginManifest {
            api: plugin::PLUGIN_API_VERSION,
            id: format!("org.capcraftforge.reelfx.{}", effect.name),
            name: chinese_effect_name(effect.name, effect.title),
            category: "Stylize".into(),
            version: "0.0.9".into(),
            author: "CapCraft Forge contributors; Vibha Ramprakash (claude-video-effects, MIT)".into(),
            description: chinese_description(effect.name, effect.desc),
            params,
        };
        Self { source_effect: effect, setting_ids, manifest }
    }
}

impl EffectPlugin for CapCraftReelFx {
    fn manifest(&self) -> &PluginManifest {
        &self.manifest
    }

    // ReelFX stages through RGBA8 buffers and must never advertise HDR/float preservation.
    fn supports_float(&self) -> bool {
        false
    }

    fn source(&self) -> String {
        "CapCraft Forge 0.0.9 · ReelFX · AGPL-3.0-or-later".into()
    }

    fn render(&self, frame: &mut PluginFrame, params: &PluginParams, time: f64) -> Result<(), String> {
        // EFFECTCRAFT_REELFX_MOBILE_FRAME_BUDGET_V1
        // Bound transient CPU copies on Android; 4K UHD-equivalent pixel budget.
        let (w, h) = (frame.width as usize, frame.height as usize);
        let pixel_count = checked_reelfx_frame_pixels(frame.width, frame.height, frame.pixels.len())?;
        let duration = params.f("fx_duration").clamp(0.25, 300.0) as f32;
        let strength = params.f("fx_strength").clamp(0.0, 1.0) as f32;
        if time < 0.0 || time as f32 >= duration || strength <= 0.0 {
            return Ok(());
        }

        let has_alpha_mask = frame.pixels.iter().any(|pixel| pixel[3] < 0.999);
        let mut alpha_mask = Vec::new();
        if has_alpha_mask {
            alpha_mask.try_reserve_exact(pixel_count)
                .map_err(|_| "CapCraft ReelFX 无法为透明度蒙版分配安全内存".to_string())?;
        }
        let rgba_bytes = pixel_count.checked_mul(4)
            .ok_or_else(|| "CapCraft ReelFX 图像缓冲区尺寸溢出".to_string())?;
        let mut rgba = Vec::new();
        rgba.try_reserve_exact(rgba_bytes)
            .map_err(|_| "CapCraft ReelFX 无法分配图像缓冲区，请降低预览分辨率".to_string())?;
        for pixel in frame.pixels.iter() {
            let alpha = pixel[3].clamp(0.0, 1.0);
            if has_alpha_mask {
                alpha_mask.push(alpha);
            }
            let inv = if alpha > 1e-6 { 1.0 / alpha } else { 0.0 };
            for channel in 0..3 {
                let straight = (pixel[channel] * inv).clamp(0.0, 1.0);
                rgba.push((straight * 255.0 + 0.5) as u8);
            }
            rgba.push((alpha * 255.0 + 0.5) as u8);
        }

        let mut options = BTreeMap::<String, String>::new();
        for (setting, id) in &self.setting_ids {
            let value = match setting.kind {
                capcraft_reelfx::Kind::Text => params.text(id).to_string(),
                capcraft_reelfx::Kind::Color => hex_from_color(params.color(id)),
                capcraft_reelfx::Kind::Number => format!("{:.6}", params.f(id)),
            };
            options.insert(setting.key.clone(), value);
        }

        let end = duration.max(0.25);
        let mut run = capcraft_reelfx::Run::new(self.source_effect.name, 0.0, end, options)
            .ok_or_else(|| format!("CapCraft ReelFX {} 不存在", self.source_effect.name))?;
        run.strength = vec![(0.0, strength), (end, strength)];

        if self.source_effect.cards {
            let size = IntSize::from_wh(w as u32, h as u32)
                .ok_or_else(|| "CapCraft ReelFX 画面尺寸无效".to_string())?;
            let mut card_rgba = Vec::new();
            card_rgba.try_reserve_exact(rgba.len())
                .map_err(|_| "CapCraft ReelFX 无法为卡片素材分配安全内存".to_string())?;
            card_rgba.extend_from_slice(&rgba);
            if let Some(card) = Pixmap::from_vec(card_rgba, size) {
                run.cards = Arc::new(vec![card]);
            }
        }

        let mut runs = vec![run];
        let face = capcraft_reelfx::Face {
            x: params.f("face_x") as f32,
            y: params.f("face_y") as f32,
            w: params.f("face_width").clamp(0.01, 0.8) as f32,
        };
        let mask = has_alpha_mask.then_some(alpha_mask.as_slice());
        let drew = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            capcraft_reelfx::draw(&mut rgba, w, h, mask, Some(face), &mut runs, time as f32)
        }))
        .map_err(|_| format!("CapCraft ReelFX {} 处理失败", self.source_effect.name))?;

        if drew {
            for (pixel, bytes) in frame.pixels.iter_mut().zip(rgba.chunks_exact(4)) {
                let alpha = (bytes[3] as f32 / 255.0).clamp(0.0, 1.0);
                pixel[0] = (bytes[0] as f32 / 255.0) * alpha;
                pixel[1] = (bytes[1] as f32 / 255.0) * alpha;
                pixel[2] = (bytes[2] as f32 / 255.0) * alpha;
                pixel[3] = alpha;
            }
        }
        Ok(())
    }
}

/// Register all CapCraft Forge ReelFX entries as ordinary Ae effect instances.
pub fn register() -> Result<usize, String> {
    static REGISTERED: OnceLock<Result<usize, String>> = OnceLock::new();
    REGISTERED
        .get_or_init(|| {
            let mut count = 0usize;
            for effect in capcraft_reelfx::effects() {
                let plugin = CapCraftReelFx::new(effect);
                plugin.manifest.validate()?;
                plugin::register_plugin(Arc::new(plugin))?;
                count += 1;
            }
            // EFFECTCRAFT_NATIVE_COLOR_EFFECTS_V1: fourteen additional real pixel-processing effects.
            for kind in NativeColorKind::ALL {
                let effect = NativeColorEffect::new(kind);
                effect.manifest.validate()?;
                plugin::register_plugin(Arc::new(effect))?;
                count += 1;
            }
            Ok(count)
        })
        .clone()
}


#[cfg(test)]
mod tests {
    use super::*;
    use effectcraft_keyframe::Value;

    #[test]
    fn mobile_frame_budget_accepts_landscape_and_portrait_4k() {
        assert_eq!(checked_reelfx_frame_pixels(3840, 2160, 3840 * 2160), Ok(3840 * 2160));
        assert_eq!(checked_reelfx_frame_pixels(2160, 3840, 2160 * 3840), Ok(2160 * 3840));
    }

    #[test]
    fn mobile_frame_budget_rejects_oversized_or_malformed_frames() {
        assert!(checked_reelfx_frame_pixels(7680, 4320, 7680usize * 4320).is_err());
        assert!(checked_reelfx_frame_pixels(0, 1080, 0).is_err());
        assert!(checked_reelfx_frame_pixels(1920, 1080, 1920usize * 1080 - 1).is_err());
        assert!(checked_reelfx_frame_pixels(8192, 1, 8192).is_err());
    }

    #[test]
    fn all_capcraft_reelfx_effects_register_with_unique_ids_and_chinese_names() {
        assert_eq!(capcraft_reelfx::effects().len(), 51);
        let result = register();
        assert!(result.is_ok(), "CapCraft ReelFX registration failed: {result:?}");
        assert_eq!(result.unwrap_or_default(), 65);

        let all = crate::all();
        let (test_width, test_height) = (270usize, 480usize);
        let mut ids = HashSet::new();
        for effect in capcraft_reelfx::effects() {
            let id = format!("org.capcraftforge.reelfx.{}", effect.name);
            assert!(ids.insert(id.clone()), "duplicate CapCraft effect id: {id}");
            let spec = all.iter().find(|spec| spec.id == id);
            assert!(spec.is_some(), "CapCraft effect is missing from Ae's registry: {id}");
            if let Some(spec) = spec {
                assert!(spec.name.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c)), "effect name is not Chinese: {id}");
                assert!(spec.params.iter().any(|p| p.id == "fx_duration"));
                assert!(spec.params.iter().any(|p| p.id == "fx_strength"));
                assert!(spec.params.iter().any(|p| p.id == "face_x"));
                assert!(spec.params.iter().any(|p| p.id == "face_y"));
                assert!(spec.params.iter().any(|p| p.id == "face_width"));

                // Every imported effect's controls must instantiate as ordinary Ae properties.
                // This is the contract that gives them saved values, undo and keyframe/curve UI.
                let mut next_uid = 1u64;
                let mut ids = effectcraft_project::build::Ids(&mut next_uid);
                let mut group = crate::instantiate(spec, &mut ids, "ReelFX 参数", [test_width as f64, test_height as f64]);
                let strength = group.prop_mut("fx_strength");
                assert!(strength.is_some(), "native project property fx_strength missing: {id}");
                if let Some(strength) = strength {
                    strength.set_animated(true, effectcraft_time::Tick::ZERO);
                    strength.set_value_at(effectcraft_time::Tick::from_seconds_f64(1.0), Value::Scalar(0.0));
                    assert_eq!(strength.keys.len(), 2, "strength needs two saved keyframes: {id}");
                    strength.keys[0] = strength.keys[0].clone().eased();
                    let eased = strength.value_at(effectcraft_time::Tick::from_seconds_f64(0.25));
                    assert!(eased.as_f64().is_finite());
                    assert!((eased.as_f64() - 0.25).abs() > 0.01, "Bezier easing is not evaluated for {id}");
                }

                // Text values must persist as hold keys; colours must interpolate as animatable RGBA values.
                for parameter in &spec.params {
                    match &parameter.default {
                        Value::Str(initial) => {
                            let property = group.prop_mut(parameter.id);
                            assert!(property.is_some(), "text property {} missing from {id}", parameter.id);
                            if let Some(property) = property {
                                assert!(property.hold_only, "text parameter {} must be hold-keyframed", parameter.id);
                                property.set_animated(true, effectcraft_time::Tick::ZERO);
                                property.set_value_at(
                                    effectcraft_time::Tick::from_seconds_f64(1.0),
                                    Value::Str("Ae changed".into()),
                                );
                                assert_eq!(property.value_at(effectcraft_time::Tick::from_seconds_f64(0.5)), Value::Str(initial.clone()));
                                assert_eq!(property.value_at(effectcraft_time::Tick::from_seconds_f64(1.0)), Value::Str("Ae changed".into()));
                            }
                        }
                        Value::Color(initial) => {
                            let property = group.prop_mut(parameter.id);
                            assert!(property.is_some(), "colour property {} missing from {id}", parameter.id);
                            if let Some(property) = property {
                                property.set_animated(true, effectcraft_time::Tick::ZERO);
                                property.set_value_at(
                                    effectcraft_time::Tick::from_seconds_f64(1.0),
                                    Value::Color([0.0, 1.0, 0.0, 1.0]),
                                );
                                let middle = property.value_at(effectcraft_time::Tick::from_seconds_f64(0.5)).as_color();
                                let expected = [
                                    initial[0] * 0.5,
                                    initial[1] * 0.5 + 0.5,
                                    initial[2] * 0.5,
                                    initial[3] * 0.5 + 0.5,
                                ];
                                assert!(middle.iter().zip(expected).all(|(a, b)| (*a - b as f32).abs() < 1e-5), "RGBA interpolation failed for {} in {id}", parameter.id);
                            }
                        }
                        _ => {}
                    }
                }
            }

            let instance = plugin::plugin(&id);
            assert!(instance.is_some(), "CapCraft plug-in instance is missing: {id}");
            if let Some(instance) = instance {
                let manifest = instance.manifest();
                let mut flat = Vec::new();
                let mut texts = std::collections::HashMap::new();
                for param in &manifest.params {
                    match &param.kind {
                        PluginParamKind::Slider { default, .. } | PluginParamKind::Angle { default } => flat.push(*default),
                        PluginParamKind::Checkbox { default } => flat.push(if *default { 1.0 } else { 0.0 }),
                        PluginParamKind::Popup { default, .. } => flat.push(*default as f64),
                        PluginParamKind::Point { default } => flat.extend([default[0] * test_width as f64, default[1] * test_height as f64]),
                        PluginParamKind::Color { default } => flat.extend(default.iter().copied()),
                        PluginParamKind::Text { default } => {
                            texts.insert(param.id.clone(), default.clone());
                        }
                    }
                }
                let params = PluginParams { manifest, flat: &flat, texts: &texts };
                let (width, height) = (test_width, test_height);
                let mut pixels = vec![[0.25, 0.32, 0.4, 1.0]; width * height];
                // A transparent cut-out region exercises the optional alpha-mask bridge.
                for pixel in pixels.iter_mut().take(width * height / 4) {
                    *pixel = [0.0, 0.0, 0.0, 0.0];
                }
                let mut frame = PluginFrame {
                    width: width as u32,
                    height: height as u32,
                    pixels: &mut pixels,
                    scale: 1.0,
                };
                let render_result = instance.render(&mut frame, &params, 0.35);
                assert!(render_result.is_ok(), "CapCraft effect {id} failed its render smoke test: {render_result:?}");
            }
        }
    }
}


// EFFECTCRAFT_NATIVE_COLOR_EFFECTS_V1
// Small, deterministic CPU effects that use Ae's ordinary plugin/property pipeline.
#[derive(Clone, Copy)]
enum NativeColorKind {
    Invert,
    Monochrome,
    Sepia,
    Exposure,
    Posterize,
    Threshold,
    Brightness,
    Contrast,
    Saturation,
    Gamma,
    Vibrance,
    Temperature,
    Solarize,
    HueShift,
}

impl NativeColorKind {
    const ALL: [Self; 14] = [
        Self::Invert, Self::Monochrome, Self::Sepia,
        Self::Exposure, Self::Posterize, Self::Threshold,
        Self::Brightness, Self::Contrast, Self::Saturation, Self::Gamma,
        Self::Vibrance, Self::Temperature, Self::Solarize, Self::HueShift,
    ];

    fn id(self) -> &'static str {
        match self {
            Self::Invert => "invert",
            Self::Monochrome => "monochrome",
            Self::Sepia => "sepia",
            Self::Exposure => "exposure",
            Self::Posterize => "posterize",
            Self::Threshold => "threshold",
            Self::Brightness => "brightness",
            Self::Contrast => "contrast",
            Self::Saturation => "saturation",
            Self::Gamma => "gamma",
            Self::Vibrance => "vibrance",
            Self::Temperature => "temperature",
            Self::Solarize => "solarize",
            Self::HueShift => "hue_shift",
        }
    }

    fn name(self) -> &'static str {
        match self {
            Self::Invert => "颜色反相",
            Self::Monochrome => "黑白影调",
            Self::Sepia => "复古棕褐",
            Self::Exposure => "曝光校正",
            Self::Posterize => "色阶压缩",
            Self::Threshold => "双色阈值",
            Self::Brightness => "亮度调整",
            Self::Contrast => "对比度",
            Self::Saturation => "饱和度",
            Self::Gamma => "伽马校正",
            Self::Vibrance => "自然饱和度",
            Self::Temperature => "色温",
            Self::Solarize => "曝光反转",
            Self::HueShift => "色相偏移",
        }
    }

    fn description(self) -> &'static str {
        match self {
            Self::Invert => "反转画面 RGB 色彩，保留原始透明度。",
            Self::Monochrome => "按感知亮度转换为黑白画面，可调混合强度。",
            Self::Sepia => "使用棕褐色矩阵生成复古照片色调。",
            Self::Exposure => "按曝光档位进行线性亮度补偿。",
            Self::Posterize => "将 RGB 通道量化为可调色阶数量。",
            Self::Threshold => "按亮度阈值生成黑白双色画面。",
            Self::Brightness => "按亮度档位提升或压低 RGB 亮度。",
            Self::Contrast => "以中灰为中心调整画面对比度。",
            Self::Saturation => "围绕感知亮度调整整体色彩饱和度。",
            Self::Gamma => "使用伽马曲线调整中间调亮度。",
            Self::Vibrance => "优先提升低饱和区域，减少高饱和颜色过度增强。",
            Self::Temperature => "在暖色与冷色之间调整白平衡倾向。",
            Self::Solarize => "对超过阈值的色彩通道执行反相。",
            Self::HueShift => "在 HSV 色彩空间旋转色相。",
        }
    }
}

struct NativeColorEffect {
    kind: NativeColorKind,
    manifest: PluginManifest,
}

impl NativeColorEffect {
    fn new(kind: NativeColorKind) -> Self {
        let mix = PluginParam {
            id: "mix".into(),
            name: "混合强度".into(),
            kind: PluginParamKind::Slider {
                default: 1.0, min: 0.0, max: 1.0,
                slider_min: Some(0.0), slider_max: Some(1.0), decimals: 2,
            },
        };
        let mut params = vec![mix];
        match kind {
            NativeColorKind::Exposure => params.push(PluginParam {
                id: "exposure".into(), name: "曝光档位".into(),
                kind: PluginParamKind::Slider {
                    default: 0.0, min: -4.0, max: 4.0,
                    slider_min: Some(-4.0), slider_max: Some(4.0), decimals: 2,
                },
            }),
            NativeColorKind::Posterize => params.push(PluginParam {
                id: "levels".into(), name: "色阶数量".into(),
                kind: PluginParamKind::Slider {
                    default: 6.0, min: 2.0, max: 32.0,
                    slider_min: Some(2.0), slider_max: Some(32.0), decimals: 0,
                },
            }),
            NativeColorKind::Threshold => params.push(PluginParam {
                id: "threshold".into(), name: "亮度阈值".into(),
                kind: PluginParamKind::Slider {
                    default: 0.5, min: 0.0, max: 1.0,
                    slider_min: Some(0.0), slider_max: Some(1.0), decimals: 2,
                },
            }),
            NativeColorKind::Brightness => params.push(PluginParam {
                id: "amount".into(), name: "亮度幅度".into(),
                kind: PluginParamKind::Slider { default: 0.0, min: -1.0, max: 1.0, slider_min: Some(-1.0), slider_max: Some(1.0), decimals: 2 },
            }),
            NativeColorKind::Contrast => params.push(PluginParam {
                id: "contrast".into(), name: "对比度倍率".into(),
                kind: PluginParamKind::Slider { default: 1.0, min: 0.0, max: 3.0, slider_min: Some(0.0), slider_max: Some(3.0), decimals: 2 },
            }),
            NativeColorKind::Saturation => params.push(PluginParam {
                id: "saturation".into(), name: "饱和度倍率".into(),
                kind: PluginParamKind::Slider { default: 1.0, min: 0.0, max: 3.0, slider_min: Some(0.0), slider_max: Some(3.0), decimals: 2 },
            }),
            NativeColorKind::Gamma => params.push(PluginParam {
                id: "gamma".into(), name: "伽马值".into(),
                kind: PluginParamKind::Slider { default: 1.0, min: 0.1, max: 4.0, slider_min: Some(0.1), slider_max: Some(4.0), decimals: 2 },
            }),
            NativeColorKind::Vibrance => params.push(PluginParam {
                id: "amount".into(), name: "自然饱和度幅度".into(),
                kind: PluginParamKind::Slider { default: 0.8, min: 0.0, max: 2.0, slider_min: Some(0.0), slider_max: Some(2.0), decimals: 2 },
            }),
            NativeColorKind::Temperature => params.push(PluginParam {
                id: "amount".into(), name: "冷暖偏移".into(),
                kind: PluginParamKind::Slider { default: 0.0, min: -1.0, max: 1.0, slider_min: Some(-1.0), slider_max: Some(1.0), decimals: 2 },
            }),
            NativeColorKind::Solarize => params.push(PluginParam {
                id: "threshold".into(), name: "反相阈值".into(),
                kind: PluginParamKind::Slider { default: 0.5, min: 0.0, max: 1.0, slider_min: Some(0.0), slider_max: Some(1.0), decimals: 2 },
            }),
            NativeColorKind::HueShift => params.push(PluginParam {
                id: "degrees".into(), name: "色相角度".into(),
                kind: PluginParamKind::Slider { default: 90.0, min: -180.0, max: 180.0, slider_min: Some(-180.0), slider_max: Some(180.0), decimals: 1 },
            }),
            _ => {}
        }
        let manifest = PluginManifest {
            api: plugin::PLUGIN_API_VERSION,
            id: format!("org.effectcraft.native.color.{}", kind.id()),
            name: kind.name().into(),
            category: "颜色".into(),
            version: "1.0.0".into(),
            author: "Ae 效果工坊".into(),
            description: kind.description().into(),
            params,
        };
        Self { kind, manifest }
    }
}

impl EffectPlugin for NativeColorEffect {
    fn manifest(&self) -> &PluginManifest { &self.manifest }

    fn source(&self) -> String { "Ae 原生 CPU 色彩效果".into() }

    fn render(&self, frame: &mut PluginFrame, params: &PluginParams, _time: f64) -> Result<(), String> {
        let mix = params.f("mix").clamp(0.0, 1.0) as f32;
        if !mix.is_finite() { return Err("混合强度无效".into()); }
        for pixel in frame.pixels.iter_mut() {
            let original = *pixel;
            let alpha = original[3].clamp(0.0, 1.0);
            if alpha <= 0.0 { continue; }
            let rgb = [
                (original[0] / alpha).clamp(0.0, 1.0),
                (original[1] / alpha).clamp(0.0, 1.0),
                (original[2] / alpha).clamp(0.0, 1.0),
            ];
            let luma = rgb[0] * 0.2126 + rgb[1] * 0.7152 + rgb[2] * 0.0722;
            let changed = match self.kind {
                NativeColorKind::Invert => [1.0-rgb[0], 1.0-rgb[1], 1.0-rgb[2]],
                NativeColorKind::Monochrome => [luma, luma, luma],
                NativeColorKind::Sepia => [
                    (rgb[0]*0.393 + rgb[1]*0.769 + rgb[2]*0.189).clamp(0.0,1.0),
                    (rgb[0]*0.349 + rgb[1]*0.686 + rgb[2]*0.168).clamp(0.0,1.0),
                    (rgb[0]*0.272 + rgb[1]*0.534 + rgb[2]*0.131).clamp(0.0,1.0),
                ],
                NativeColorKind::Exposure => {
                    let gain = 2.0_f32.powf(params.f("exposure").clamp(-4.0,4.0) as f32);
                    [(rgb[0]*gain).clamp(0.0,1.0),(rgb[1]*gain).clamp(0.0,1.0),(rgb[2]*gain).clamp(0.0,1.0)]
                },
                NativeColorKind::Posterize => {
                    let levels = params.f("levels").round().clamp(2.0,32.0) as f32 - 1.0;
                    [
                        (rgb[0]*levels).round()/levels,
                        (rgb[1]*levels).round()/levels,
                        (rgb[2]*levels).round()/levels,
                    ]
                },
                NativeColorKind::Threshold => {
                    let value = if luma >= params.f("threshold").clamp(0.0,1.0) as f32 { 1.0 } else { 0.0 };
                    [value,value,value]
                },
                NativeColorKind::Brightness => {
                    let amount = params.f("amount").clamp(-1.0, 1.0) as f32;
                    [(rgb[0]+amount).clamp(0.0,1.0),(rgb[1]+amount).clamp(0.0,1.0),(rgb[2]+amount).clamp(0.0,1.0)]
                },
                NativeColorKind::Contrast => {
                    let contrast = params.f("contrast").clamp(0.0,3.0) as f32;
                    [((rgb[0]-0.5)*contrast+0.5).clamp(0.0,1.0),((rgb[1]-0.5)*contrast+0.5).clamp(0.0,1.0),((rgb[2]-0.5)*contrast+0.5).clamp(0.0,1.0)]
                },
                NativeColorKind::Saturation => {
                    let saturation = params.f("saturation").clamp(0.0,3.0) as f32;
                    [(luma+(rgb[0]-luma)*saturation).clamp(0.0,1.0),(luma+(rgb[1]-luma)*saturation).clamp(0.0,1.0),(luma+(rgb[2]-luma)*saturation).clamp(0.0,1.0)]
                },
                NativeColorKind::Gamma => {
                    let inv_gamma = 1.0 / params.f("gamma").clamp(0.1,4.0) as f32;
                    [rgb[0].powf(inv_gamma),rgb[1].powf(inv_gamma),rgb[2].powf(inv_gamma)]
                },
                NativeColorKind::Vibrance => {
                    let amount = params.f("amount").clamp(0.0,2.0) as f32;
                    let max_channel = rgb[0].max(rgb[1]).max(rgb[2]);
                    let boost = 1.0 + (1.0-max_channel)*amount;
                    [(luma+(rgb[0]-luma)*boost).clamp(0.0,1.0),(luma+(rgb[1]-luma)*boost).clamp(0.0,1.0),(luma+(rgb[2]-luma)*boost).clamp(0.0,1.0)]
                },
                NativeColorKind::Temperature => {
                    let amount = params.f("amount").clamp(-1.0,1.0) as f32;
                    [(rgb[0]+amount*0.18).clamp(0.0,1.0),(rgb[1]+amount*0.025).clamp(0.0,1.0),(rgb[2]-amount*0.18).clamp(0.0,1.0)]
                },
                NativeColorKind::Solarize => {
                    let threshold = params.f("threshold").clamp(0.0,1.0) as f32;
                    [if rgb[0] >= threshold {1.0-rgb[0]} else {rgb[0]},if rgb[1] >= threshold {1.0-rgb[1]} else {rgb[1]},if rgb[2] >= threshold {1.0-rgb[2]} else {rgb[2]}]
                },
                NativeColorKind::HueShift => {
                    let degrees = params.f("degrees").clamp(-180.0,180.0) as f32;
                    let max = rgb[0].max(rgb[1]).max(rgb[2]);
                    let min = rgb[0].min(rgb[1]).min(rgb[2]);
                    let delta = max-min;
                    let mut hue = if delta <= 1e-6 { 0.0 } else if max == rgb[0] { 60.0 * (((rgb[1]-rgb[2])/delta).rem_euclid(6.0)) } else if max == rgb[1] { 60.0 * (((rgb[2]-rgb[0])/delta)+2.0) } else { 60.0 * (((rgb[0]-rgb[1])/delta)+4.0) };
                    let saturation = if max <= 1e-6 { 0.0 } else { delta/max };
                    hue = (hue+degrees).rem_euclid(360.0);
                    let chroma = max*saturation;
                    let x = chroma*(1.0-(((hue/60.0).rem_euclid(2.0))-1.0).abs());
                    let (r1,g1,b1) = if hue < 60.0 {(chroma,x,0.0)} else if hue < 120.0 {(x,chroma,0.0)} else if hue < 180.0 {(0.0,chroma,x)} else if hue < 240.0 {(0.0,x,chroma)} else if hue < 300.0 {(x,0.0,chroma)} else {(chroma,0.0,x)};
                    let m = max-chroma;
                    [(r1+m).clamp(0.0,1.0),(g1+m).clamp(0.0,1.0),(b1+m).clamp(0.0,1.0)]
                },
            };
            for channel in 0..3 {
                let result = rgb[channel] * (1.0-mix) + changed[channel] * mix;
                pixel[channel] = result.clamp(0.0,1.0) * alpha;
            }
            pixel[3] = original[3];
        }
        Ok(())
    }
}


#[cfg(test)]
mod native_color_effect_tests {
    use super::*;

    #[test]
    fn fourteen_native_color_effects_are_registered_and_change_pixels() {
        for kind in NativeColorKind::ALL {
            let effect = NativeColorEffect::new(kind);
            effect.manifest.validate().expect("native color manifest");
            let mut flat = effect.manifest.params.iter().map(|param| match &param.kind {
                PluginParamKind::Slider { default, .. } | PluginParamKind::Angle { default } => *default,
                PluginParamKind::Checkbox { default } => if *default { 1.0 } else { 0.0 },
                PluginParamKind::Popup { default, .. } => *default as f64,
                PluginParamKind::Point { default } => default[0],
                PluginParamKind::Color { default } => default[0],
                PluginParamKind::Text { .. } => 0.0,
            }).collect::<Vec<_>>();
            for (index, param) in effect.manifest.params.iter().enumerate() {
                if param.id == "mix" { flat[index] = 1.0; }
                if param.id == "exposure" { flat[index] = 1.0; }
                if param.id == "threshold" { flat[index] = if kind.id() == "solarize" { 0.25 } else { 0.5 }; }
                if param.id == "amount" { flat[index] = if kind.id() == "brightness" { 0.25 } else if kind.id() == "temperature" { 0.5 } else { 1.5 }; }
                if param.id == "contrast" { flat[index] = 1.5; }
                if param.id == "saturation" { flat[index] = 1.5; }
                if param.id == "gamma" { flat[index] = 0.7; }
                if param.id == "degrees" { flat[index] = 90.0; }
            }
            let texts = std::collections::HashMap::new();
            let params = PluginParams { manifest: &effect.manifest, flat: &flat, texts: &texts };
            let mut pixels = vec![[0.2, 0.3, 0.4, 1.0]; 4];
            let before = pixels[0];
            let mut frame = PluginFrame { width: 2, height: 2, pixels: &mut pixels, scale: 1.0 };
            effect.render(&mut frame, &params, 0.0).expect("native color render");
            assert!(frame.pixels.iter().flatten().all(|value| value.is_finite()));
            assert_ne!(frame.pixels[0], before, "{} must alter pixels", kind.id());
        }
    }
}
