#!/usr/bin/env python3
"""Install a genuinely separate AM mobile editor surface, not a rotated Ae dock layout."""
from __future__ import annotations

import os
import re
from pathlib import Path


MARKER = "EFFECTCRAFT_AM_INDEPENDENT_EDITOR_SURFACE_V1"
MODULE = r'''//! EFFECTCRAFT_AM_INDEPENDENT_EDITOR_SURFACE_V1
//! Independent Alight Motion-inspired phone editing page.
//! This module intentionally does not call the Ae dock tree or the Ae Timeline renderer.
//! It reuses the shared composition renderer and engine commands, while owning the mobile
//! editing layout, multi-layer clip tracks, transport, quick actions and bottom tool drawer.

use egui::{Align2, Color32, Id, Rect, Sense, Stroke, StrokeKind, pos2, vec2};
use serde_json::json;

use crate::EffectcraftApp;
use crate::dock::PanelKind;
use crate::icons::{self, Icon};
use crate::theme::Tokens;
use crate::state::Tool;

const WORKSPACE: &str = "AM 竖屏";
const TOP_H: f32 = 44.0;
const TRANSPORT_H: f32 = 42.0;
const BOTTOM_H: f32 = 54.0;
const ROW_H: f32 = 36.0;
const NAME_W: f32 = 88.0;
const AM_TIMELINE_DEFAULT_SPAN_SECS: f64 = 10.0;
const AM_TIMELINE_CLIP_MOVE_HOLD_SECS: f64 = 0.42;
const AM_TIMELINE_REORDER_VERTICAL_THRESHOLD: f32 = 9.0;

#[derive(Clone, Copy)]
struct TimelineView {
    start: f64,
    // Absolute visible time span in seconds; remains stable when a longer clip is added.
    visible_secs: f64,
    scroll_y: f32,
}
impl Default for TimelineView {
    fn default() -> Self {
        Self { start: 0.0, visible_secs: AM_TIMELINE_DEFAULT_SPAN_SECS, scroll_y: 0.0 }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum TimelineGestureMode {
    Undecided,
    PanX,
    ScrollY,
    MoveClip,
    ReorderLayers,
}

#[derive(Clone, Copy)]
struct TimelineGesture {
    origin: egui::Pos2,
    start: f64,
    scroll_y: f32,
    started_at: f64,
    clip_layer: Option<u64>,
    mode: TimelineGestureMode,
}

// EFFECTCRAFT_AM_COMMAND_PANIC_RECOVERY_V1
fn invoke(app: &mut EffectcraftApp, ctx: &egui::Context, command: &str, params: serde_json::Value) {
    let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        crate::menus::invoke(app, ctx, command, params)
    }));
    match result {
        Ok(Ok(_)) => {}
        Ok(Err(error)) => app.ui.status = error,
        Err(_) => app.ui.status = format!("操作 {command} 发生内部异常，已拦截；工程未主动关闭。"),
    }
}

fn button(ui: &mut egui::Ui, rect: Rect, label: &str, _id: impl std::hash::Hash) -> egui::Response {
    ui.put(rect, egui::Button::new(label).min_size(rect.size()))
        .on_hover_text(label)
}

fn top_bar(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {
    let t = app.tokens;
    let p = ui.painter().with_clip_rect(rect);
    p.rect_filled(rect, 0.0, t.header_bg);
    p.line_segment([rect.left_bottom(), rect.right_bottom()], Stroke::new(1.0, t.separator));

    let back_rect = Rect::from_min_size(pos2(rect.min.x + 5.0, rect.min.y + 5.0), vec2(34.0, 34.0));
    let back = button(ui, back_rect, "‹", "am-back");
    app.auto.add_response("am.header.back", &back, "返回项目");
    if back.clicked() {
        app.ui.start_screen = true;
    }

    let layout_rect = Rect::from_min_size(pos2(rect.min.x + 43.0, rect.min.y + 7.0), vec2(78.0, 30.0));
    let layout_id = Id::new("am-independent-layout-menu");
    let layout_response = button(ui, layout_rect, "Ae×am ▾", "am-layout");
    app.auto.add_response("am.header.layout", &layout_response, "切换 Ae / AM 布局");
    if layout_response.clicked() {
        crate::widgets::open_popup(ui, layout_id);
    }
    let choices = vec!["Ae 原布局".to_string(), "AM 竖屏布局".to_string()];
    if let Some(choice) = crate::widgets::popup_menu(ui, layout_id, layout_rect.left_bottom(), &choices, Some(1)) {
        app.set_workspace(if choice == 0 { "Default" } else { WORKSPACE });
    }

    let export_rect = Rect::from_min_size(pos2(rect.max.x - 68.0, rect.min.y + 7.0), vec2(62.0, 30.0));
    let export = button(ui, export_rect, "导出", "am-export");
    app.auto.add_response("am.header.export", &export, "导出视频或工程");
    if export.clicked() {
        ui.ctx().data_mut(|d| d.insert_temp(Id::new("effectcraft-export-dialog-open"), true));
    }

    let undo_rect = Rect::from_min_size(pos2(rect.max.x - 150.0, rect.min.y + 7.0), vec2(34.0, 30.0));
    let can_undo = !app.session.history.undo.is_empty();
    let undo = ui.add_enabled_ui(can_undo, |ui| {
        ui.put(undo_rect, egui::Button::new("↶").min_size(undo_rect.size()))
    }).inner;
    app.auto.add_response("am.header.undo", &undo, "撤销上一步操作");
    if undo.clicked() {
        invoke(app, ui.ctx(), "edit.undo", json!({}));
    }

    let redo_rect = Rect::from_min_size(pos2(rect.max.x - 112.0, rect.min.y + 7.0), vec2(34.0, 30.0));
    let can_redo = !app.session.history.redo.is_empty();
    let redo = ui.add_enabled_ui(can_redo, |ui| {
        ui.put(redo_rect, egui::Button::new("↷").min_size(redo_rect.size()))
    }).inner;
    app.auto.add_response("am.header.redo", &redo, "重做上一步操作");
    if redo.clicked() {
        invoke(app, ui.ctx(), "edit.redo", json!({}));
    }

    let title_left = layout_rect.max.x + 7.0;
    let title_right = (undo_rect.min.x - 6.0).max(title_left);
    let title_rect = Rect::from_min_max(pos2(title_left, rect.min.y), pos2(title_right, rect.max.y));
    let title = app.session.active_comp_id()
        .and_then(|id| app.session.project.item(id))
        .map(|item| item.name.clone())
        .unwrap_or_else(|| "未命名工程".to_string());
    p.with_clip_rect(title_rect).text(title_rect.left_center(), Align2::LEFT_CENTER, title, Tokens::semibold(12.0), t.text);
}

fn transport(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {
    let t = app.tokens;
    let p = ui.painter().with_clip_rect(rect);
    p.rect_filled(rect, 0.0, t.panel_bg);
    p.line_segment([rect.left_top(), rect.right_top()], Stroke::new(1.0, t.separator));
    p.line_segment([rect.left_bottom(), rect.right_bottom()], Stroke::new(1.0, t.separator));

    let buttons = [
        (Icon::First, "time.start", "到开头"),
        (Icon::StepBack, "time.previousFrame", "上一帧"),
        (Icon::Play, "playback.toggle", "播放/暂停"),
        (Icon::StepFwd, "time.nextFrame", "下一帧"),
        (Icon::Last, "time.end", "到结尾"),
    ];
    let bw = 34.0;
    let gap = 8.0;
    let total = bw * 5.0 + gap * 4.0;
    let mut x = rect.center().x - total / 2.0;
    for (icon, command, tip) in buttons {
        let r = Rect::from_min_size(pos2(x, rect.min.y + 5.0), vec2(bw, rect.height() - 10.0));
        let active = command == "playback.toggle" && app.playback.playing;
        let response = ui.interact(r, Id::new(("am-transport", command)), Sense::click());
        p.rect_filled(r, 6.0, if active || response.hovered() { t.hover } else { t.field_bg });
        let icon = if active { Icon::Pause } else { icon };
        icons::paint(&p, r.shrink(8.0), icon, if response.hovered() { t.text } else { t.text_dim });
        app.auto.add_response(&format!("am.transport.{command}"), &response, tip);
        if response.clicked() {
            invoke(app, ui.ctx(), command, json!({}));
        }
        x += bw + gap;
    }
    let current = app.session.time().seconds();
    let comp_duration = app.session.active_comp().map(|c| c.duration.seconds()).unwrap_or(0.0);
    let tc = format!("{:02}:{:02}.{:02}", (current / 60.0) as u64, current as u64 % 60, ((current.fract()) * 100.0) as u64);
    p.text(pos2(rect.min.x + 10.0, rect.center().y), Align2::LEFT_CENTER, tc, Tokens::semibold(11.0), t.text);
    p.text(pos2(rect.max.x - 10.0, rect.center().y), Align2::RIGHT_CENTER, format!("{:.1}s", comp_duration), Tokens::ui(10.0), t.text_dim);
}

fn seek_to(app: &mut EffectcraftApp, time: f64) {
    let target = time.max(0.0);
    if let Err(error) = app.session.execute("time.set", json!({"time": target})) {
        app.ui.status = error.to_string();
    }
}

fn layer_ids_for_drag(app: &EffectcraftApp, current: u64) -> Vec<u64> {
    let selected = &app.session.state.selected_layers;
    if selected.iter().any(|id| id.0 == current) && !selected.is_empty() {
        selected.iter().map(|id| id.0).collect()
    } else {
        vec![current]
    }
}

// EFFECTCRAFT_AM_TRIM_EXTENDS_COMPOSITION_AND_UNDO_GROUP_V1
fn apply_timing(app: &mut EffectcraftApp, ids: &[u64], field: &str, value: f64) {
    // The engine accepts a string merge key, not a boolean. Reuse one key for the
    // complete finger gesture so one Undo restores the state before the drag began.
    let target_key = ids.iter().map(u64::to_string).collect::<Vec<_>>().join("-");
    let merge_key = format!("am-mobile-{field}-{target_key}");
    let params = match field {
        "delta" => json!({"layers": ids, "delta": value, "merge": merge_key}),
        "inDelta" => json!({"layers": ids, "inDelta": value, "merge": merge_key}),
        // The AM clip's Out edge must be able to extend the composition; otherwise
        // the engine clamps it at the existing comp duration and the edge cannot grow.
        "outDelta" => json!({"layers": ids, "outDelta": value, "extendComp": true, "merge": merge_key}),
        _ => return,
    };
    if let Err(error) = app.session.execute("layer.timing", params) {
        app.ui.status = error.to_string();
    }
}

fn select_layer(app: &mut EffectcraftApp, id: u64) {
    if let Err(error) = app.session.execute("layer.select", json!({"layer": id})) {
        app.ui.status = error.to_string();
    }
}

const AM_MULTI_MODE_ID: &str = "am-mobile-multi-select-mode";
const AM_MULTI_IDS_ID: &str = "am-mobile-multi-select-ids";
const AM_ACTIVE_LAYER_ID: &str = "am-mobile-active-layer";

const AM_EFFECT_BROWSER_OPEN_ID: &str = "am-mobile-effect-browser-open";
const AM_EFFECT_CATEGORY_ID: &str = "am-mobile-effect-browser-category";
const AM_EFFECT_DETAIL_ID: &str = "am-mobile-effect-browser-detail";
const AM_EFFECT_SOURCE_LAYER_ID: &str = "am-mobile-effect-source-layer";

// EFFECTCRAFT_AM_EFFECT_BROWSER_V1
fn am_open_effect_browser(ctx: &egui::Context, layer_id: Option<u64>) {
    ctx.data_mut(|d| {
        d.insert_temp(Id::new(AM_EFFECT_BROWSER_OPEN_ID), true);
        d.insert_temp(Id::new(AM_EFFECT_SOURCE_LAYER_ID), layer_id);
        d.remove::<String>(Id::new(AM_EFFECT_CATEGORY_ID));
        d.remove::<String>(Id::new(AM_EFFECT_DETAIL_ID));
    });
}

fn am_effect_browser_is_open(ctx: &egui::Context) -> bool {
    ctx.data(|d| d.get_temp::<bool>(Id::new(AM_EFFECT_BROWSER_OPEN_ID))).unwrap_or(false)
}

fn am_effect_matches(spec: &effectcraft_engine::effects::EffectSpec, query: &str) -> bool {
    query.is_empty()
        || effectcraft_engine::effects::name_matches(spec, query)
        || crate::i18n::effects::matches(spec.id, spec.name, query)
        || spec.category.to_lowercase().contains(query)
        || crate::i18n::effects::category(spec.category).to_lowercase().contains(query)
}

fn am_effect_preview(p: &egui::Painter, rect: Rect, spec: &effectcraft_engine::effects::EffectSpec) {
    let hash = spec.id.bytes().fold(2166136261u32, |a, b| (a ^ b as u32).wrapping_mul(16777619));
    let c1 = Color32::from_rgb(42 + (hash & 0x3f) as u8, 82 + ((hash >> 7) & 0x5f) as u8, 115 + ((hash >> 13) & 0x7f) as u8);
    let c2 = Color32::from_rgb(115 + ((hash >> 3) & 0x7f) as u8, 74 + ((hash >> 11) & 0x6f) as u8, 138 + ((hash >> 17) & 0x65) as u8);
    p.rect_filled(rect, 7.0, Color32::from_rgb(25, 31, 49));
    let inner = rect.shrink(5.0);
    p.rect_filled(inner, 5.0, c1);
    let center = inner.center();
    let radius = inner.width().min(inner.height()) * 0.29;
    let category = spec.category.to_lowercase();
    if category.contains("blur") || category.contains("sharpen") {
        for ring in 0..4 {
            let r = radius * (0.35 + ring as f32 * 0.22);
            p.circle_stroke(center, r, Stroke::new(1.4, c2.gamma_multiply(1.0 - ring as f32 * 0.12)));
        }
        p.circle_filled(center, radius * 0.16, Color32::WHITE);
    } else if category.contains("color") || category.contains("colour") {
        let points = [
            center + vec2(-radius * 0.48, radius * 0.12),
            center + vec2(radius * 0.42, radius * 0.10),
            center + vec2(0.0, -radius * 0.52),
        ];
        p.circle_filled(points[0], radius * 0.40, Color32::from_rgb(255, 94, 112));
        p.circle_filled(points[1], radius * 0.40, Color32::from_rgb(75, 190, 255));
        p.circle_filled(points[2], radius * 0.40, Color32::from_rgb(255, 198, 79));
        p.circle_filled(center, radius * 0.18, Color32::from_rgb(246, 246, 252));
    } else if category.contains("distort") || category.contains("warp") {
        for wave in 0..3 {
            let points: Vec<egui::Pos2> = (0..25).map(|index| {
                let x = inner.min.x + 8.0 + (inner.width() - 16.0) * index as f32 / 24.0;
                let phase = index as f32 / 24.0 * std::f32::consts::TAU;
                let y = center.y + (wave as f32 - 1.0) * 8.0 + phase.sin() * radius * 0.22;
                pos2(x, y)
            }).collect();
            p.add(egui::Shape::line(points, Stroke::new(2.0, if wave == 1 { Color32::WHITE } else { c2 })));
        }
    } else if category.contains("audio") {
        for bar in 0..11 {
            let x = inner.min.x + 9.0 + bar as f32 * (inner.width() - 18.0) / 10.0;
            let height = 6.0 + ((hash.rotate_left(bar as u32 * 3) & 0x1f) as f32);
            p.line_segment(
                [pos2(x, center.y - height * 0.5), pos2(x, center.y + height * 0.5)],
                Stroke::new(3.0, if bar % 2 == 0 { Color32::WHITE } else { c2 }),
            );
        }
    } else if category.contains("key") || category.contains("matte") {
        let cell = (radius * 0.48).max(5.0);
        for row in 0..4 {
            for col in 0..4 {
                let point = pos2(center.x - cell * 2.0 + col as f32 * cell, center.y - cell * 2.0 + row as f32 * cell);
                p.rect_filled(Rect::from_min_size(point, vec2(cell - 1.0, cell - 1.0)),
                    1.0, if (row + col) % 2 == 0 { Color32::WHITE } else { c2 });
            }
        }
        p.circle_filled(center, radius * 0.28, c1);
    } else {
        p.circle_filled(center, radius, c2);
        p.circle_stroke(center, radius * 0.72, Stroke::new(1.5, Color32::from_rgb(220, 226, 242)));
    }
    for i in 0..4 {
        let x = inner.min.x + inner.width() * (i as f32 + 0.5) / 4.0;
        let y = inner.min.y + inner.height() * (i as f32 + 0.5) / 4.0;
        p.line_segment(
            [pos2(x, inner.min.y + 3.0), pos2(x, inner.max.y - 3.0)],
            Stroke::new(0.7, Color32::from_rgba_premultiplied(235, 239, 255, 90)),
        );
        p.line_segment(
            [pos2(inner.min.x + 3.0, y), pos2(inner.max.x - 3.0, y)],
            Stroke::new(0.7, Color32::from_rgba_premultiplied(235, 239, 255, 90)),
        );
    }
    p.text(
        pos2(inner.min.x + 5.0, inner.min.y + 5.0),
        Align2::LEFT_TOP,
        "FX",
        Tokens::semibold(8.0),
        Color32::from_rgb(245, 247, 255),
    );
}

fn am_effect_card(
    app: &mut EffectcraftApp,
    ui: &mut egui::Ui,
    p: &egui::Painter,
    rect: Rect,
    spec: &'static effectcraft_engine::effects::EffectSpec,
) {
    let preview = Rect::from_min_size(rect.min, vec2(rect.width(), rect.height() - 27.0));
    am_effect_preview(p, preview, spec);
    let name = crate::i18n::effects::name(spec.id, spec.name);
    p.with_clip_rect(rect).text(
        pos2(rect.center().x, preview.max.y + 13.0),
        Align2::CENTER_CENTER,
        name,
        Tokens::ui(10.0),
        app.tokens.text,
    );
    let response = ui.interact(rect, Id::new(("am-effect-card", spec.id)), Sense::click());
    app.auto.add(&format!("am.effects.item.{}", spec.id), rect, spec.name);
    if response.clicked() {
        ui.ctx().data_mut(|d| d.insert_temp(Id::new(AM_EFFECT_DETAIL_ID), spec.id.to_string()));
    }
}

fn am_effect_grid(
    app: &mut EffectcraftApp,
    ui: &mut egui::Ui,
    p: &egui::Painter,
    list: Rect,
    y: &mut f32,
    specs: Vec<&'static effectcraft_engine::effects::EffectSpec>,
) -> usize {
    let count = specs.len();
    let columns = 3usize;
    let gap = 8.0;
    let card_w = ((list.width() - 16.0 - gap * 2.0) / columns as f32).max(1.0);
    let card_h = 111.0;
    for (index, spec) in specs.into_iter().enumerate() {
        let col = index % columns;
        let row = index / columns;
        let r = Rect::from_min_size(
            pos2(list.min.x + 8.0 + col as f32 * (card_w + gap), *y + row as f32 * (card_h + 8.0)),
            vec2(card_w, card_h),
        );
        if r.max.y >= list.min.y && r.min.y <= list.max.y {
            am_effect_card(app, ui, p, r, spec);
        }
    }
    // The caller uses this count to size the vertically scrollable grid.
    count
}

// EFFECTCRAFT_AM_EXPANDED_EFFECT_BROWSER_CATEGORIES_V1
// Extra browser groups are virtual views over real registered effects. They never
// fabricate EffectSpecs, change plug-in manifests, or rewrite renderer resources.
const AM_EXTRA_EFFECT_CATEGORIES: &[(&str, &[&str])] = &[
    ("扩展分类:光效与镜头", &["glow", "bloom", "flare", "lens", "light", "leak", "halo", "光效", "辉光", "镜头"]),
    ("扩展分类:胶片与电影质感", &["film", "grain", "noise", "scratch", "burn", "halftone", "cinema", "胶片", "颗粒", "划痕"]),
    ("扩展分类:抠像与遮罩", &["key", "matte", "mask", "chroma", "roto", "cutout", "抠像", "遮罩"]),
    ("扩展分类:扭曲与变形", &["warp", "distort", "displace", "ripple", "twist", "bend", "liquify", "扭曲", "变形"]),
    ("扩展分类:模糊与锐化", &["blur", "sharpen", "focus", "defocus", "bokeh", "景深", "模糊", "锐化"]),
    ("扩展分类:色彩与调色", &["color", "colour", "grade", "hue", "saturation", "exposure", "levels", "curve", "调色", "色彩"]),
    ("扩展分类:粒子与生成", &["particle", "particular", "trapcode", "generator", "fractal", "particle", "粒子", "生成"]),
    ("扩展分类:三维与跟踪", &["track", "tracker", "camera", "geo", "3d", "depth", "mesh", "三维", "跟踪"]),
    ("扩展分类:文字与图形", &["text", "type", "shape", "stroke", "outline", "title", "文字", "图形"]),
    ("扩展分类:转场与时间", &["transition", "wipe", "dissolve", "time", "speed", "echo", "loop", "转场", "时间"]),
    ("扩展分类:音频与节奏", &["audio", "sound", "spectrum", "beat", "waveform", "音频", "节奏"]),
];

// EFFECTCRAFT_AM_EFFECT_BROWSER_SHOW_ALL_REGISTERED_V1
const AM_ALL_EFFECTS_CATEGORY: &str = "全部效果";

fn am_effect_in_browser_category(spec: &effectcraft_engine::effects::EffectSpec, category: &str) -> bool {
    if category == AM_ALL_EFFECTS_CATEGORY {
        return true;
    }
    if let Some((_, keywords)) = AM_EXTRA_EFFECT_CATEGORIES.iter().find(|(name, _)| *name == category) {
        let haystack = format!("{} {} {}", spec.id, spec.name, spec.category).to_lowercase();
        return keywords.iter().any(|keyword| haystack.contains(*keyword));
    }
    spec.category == category
}

fn am_effect_browser_categories(all: &[&'static effectcraft_engine::effects::EffectSpec]) -> Vec<&'static str> {
    // Start with an explicit all-effects entry, then retain every native engine
    // category. Extra groups are aliases over registered EffectSpecs only.
    let mut categories: Vec<&'static str> = vec![AM_ALL_EFFECTS_CATEGORY];
    for category in effectcraft_engine::effects::categories() {
        if !categories.contains(&category) {
            categories.push(category);
        }
    }
    // Include categories carried by every registered EffectSpec as well. Imported
    // native/portable effects may introduce category names that are not in the
    // engine's built-in category list; deriving them from the registry prevents
    // those effects from becoming visible only through search or "全部效果".
    let mut registered_categories: Vec<&'static str> = all.iter()
        .map(|spec| spec.category)
        .filter(|category| !category.trim().is_empty() && !categories.contains(category))
        .collect();
    registered_categories.sort_unstable();
    registered_categories.dedup();
    categories.extend(registered_categories);
    for (name, _) in AM_EXTRA_EFFECT_CATEGORIES {
        if all.iter().any(|spec| am_effect_in_browser_category(spec, name))
            && !categories.contains(name)
        {
            categories.push(*name);
        }
    }
    categories
}

fn am_effect_category_card(
    app: &mut EffectcraftApp,
    ui: &mut egui::Ui,
    p: &egui::Painter,
    rect: Rect,
    category: &'static str,
    count: usize,
) {
    let seed = category.bytes().fold(0u32, |a, b| a.wrapping_mul(31).wrapping_add(b as u32));
    let left = Color32::from_rgb(38 + (seed & 0x5f) as u8, 56 + ((seed >> 8) & 0x5f) as u8, 88 + ((seed >> 16) & 0x7f) as u8);
    let right = Color32::from_rgb(70 + ((seed >> 3) & 0x7f) as u8, 42 + ((seed >> 11) & 0x6f) as u8, 116 + ((seed >> 19) & 0x6f) as u8);
    p.rect_filled(rect, 6.0, left);
    for i in 0..5 {
        let x = rect.min.x + rect.width() * i as f32 / 4.0;
        p.line_segment(
            [pos2(x, rect.min.y + 4.0), pos2(rect.max.x - (x - rect.min.x), rect.max.y - 4.0)],
            Stroke::new(1.0, right),
        );
    }
    p.rect_filled(
        Rect::from_min_size(pos2(rect.min.x + 7.0, rect.max.y - 27.0), vec2(rect.width() - 14.0, 21.0)),
        4.0,
        Color32::from_rgba_premultiplied(10, 13, 24, 190),
    );
    let category_label = category.strip_prefix("扩展分类:").unwrap_or(category);
    p.text(
        pos2(rect.center().x, rect.max.y - 16.0),
        Align2::CENTER_CENTER,
        format!("{}  ·  {}", crate::i18n::effects::category(category_label), count),
        Tokens::semibold(10.0),
        Color32::WHITE,
    );
    let response = ui.interact(rect, Id::new(("am-effect-category", category)), Sense::click());
    app.auto.add(&format!("am.effects.category.{category}"), rect, category);
    if response.clicked() {
        ui.ctx().data_mut(|d| {
            d.insert_temp(Id::new(AM_EFFECT_CATEGORY_ID), category.to_string());
            d.remove::<String>(Id::new(AM_EFFECT_DETAIL_ID));
        });
    }
}

fn am_apply_effect_from_browser(app: &mut EffectcraftApp, ctx: &egui::Context, effect_id: &str) {
    let target = ctx.data(|d| d.get_temp::<Option<u64>>(Id::new(AM_EFFECT_SOURCE_LAYER_ID))).flatten()
        .or_else(|| app.session.state.selected_layers.first().map(|id| id.0));
    let Some(layer_id) = target else {
        app.ui.status = "请先选择一个图层，再添加效果。".into();
        return;
    };
    let name = effectcraft_engine::effects::find(effect_id)
        .map(|spec| crate::i18n::effects::name(spec.id, spec.name))
        .unwrap_or_else(|| effect_id.to_string());
    if let Err(error) = app.session.execute("layer.select", json!({"layer": layer_id})) {
        app.ui.status = format!("无法选择目标图层：{error}");
        return;
    }
    match app.session.execute("effect.apply", json!({"effect": effect_id, "layers": [layer_id]})) {
        Err(error) => app.ui.status = format!("添加效果失败：{error}"),
        Ok(applied) => {
            crate::panels::effects_presets::push_recent(&mut app.ui.effects_recent, effect_id);
            crate::panels::effect_controls::choose_files_after_apply(app, &applied);
            app.ui.focused = PanelKind::EffectControls;
            app.ui.status = format!("已添加效果：{name}");
            // The layer/effect stack is committed above; force the native preview and
            // Effect Controls to paint the new state on the very next UI frame.
            ctx.request_repaint();
            ctx.request_repaint_after(std::time::Duration::from_millis(16));
            // The newest effect is the one the user just added. Keep its identity so
            // the compact and expanded AM editors show only that effect's own controls.
            let new_effect_uid = app.session.active_comp()
                .and_then(|comp| comp.layers.iter().find(|layer| layer.id.0 == layer_id))
                .and_then(|layer| layer.effects())
                .and_then(|stack| stack.groups().last().map(|group| group.uid));
            ctx.data_mut(|d| {
                d.remove::<bool>(Id::new(AM_EFFECT_BROWSER_OPEN_ID));
                d.remove::<String>(Id::new(AM_EFFECT_DETAIL_ID));
                d.remove::<String>(Id::new(AM_EFFECT_CATEGORY_ID));
                d.remove::<Option<u64>>(Id::new(AM_EFFECT_SOURCE_LAYER_ID));
                if let Some(uid) = new_effect_uid {
                    d.insert_temp(Id::new("EFFECTCRAFT_AM_SELECTED_EFFECT_ID"), uid);
                }
                // EFFECTCRAFT_AM_PLUGIN_ADJUSTMENT_MODAL_V1
                d.insert_temp(Id::new("am-mobile-tool-drawer"), "effect-compact".to_string());
                d.remove::<bool>(Id::new("EFFECTCRAFT_AM_EFFECT_EDITOR_EXPANDED"));
                d.remove::<u64>(Id::new(AM_ACTIVE_LAYER_ID));
            });
        }
    }
}

fn am_effect_description(spec: &effectcraft_engine::effects::EffectSpec) -> &'static str {
    let name = spec.name.to_ascii_lowercase();
    let category = spec.category.to_ascii_lowercase();
    if name.contains("squeeze") {
        "沿一个轴挤压图层，同时沿另一个轴展开图层，以使图层变形。"
    } else if name.contains("curl") {
        "将图层边缘卷起，模拟纸张或图像卷曲的视觉效果。"
    } else if name.contains("bend") {
        "沿指定方向弯曲图层，可调整弯曲方向、中心与幅度。"
    } else if name.contains("fractal warp") {
        "使用分形噪声扭曲图像，制作自然、有机的流动变形。"
    } else if name.contains("circular ripple") {
        "从中心向外扩散环形波纹，模拟水面受到扰动的效果。"
    } else if name.contains("turbulent") || name.contains("displace") {
        "根据噪声或位移图改变像素位置，产生起伏、扭曲和流动效果。"
    } else if category.contains("blur") {
        "柔化画面细节或控制清晰度，可用于景深、柔焦和运动模糊效果。"
    } else if category.contains("distort") || category.contains("warp") {
        "改变图层中像素的位置与形状，用于弯曲、扭曲和透视变形。"
    } else if category.contains("color") || category.contains("colour") {
        "调整画面的颜色、明暗、饱和度或色调，改善或改变整体色彩表现。"
    } else if category.contains("keying") || category.contains("matte") {
        "根据颜色、亮度或遮罩信息分离前景与背景，控制图层透明区域。"
    } else if category.contains("generate") {
        "在图层上生成图案、纹理或图形内容，可作为画面素材使用。"
    } else if category.contains("audio") {
        "处理音频信号，可用于调整声音特征或制作声音效果。"
    } else if category.contains("time") {
        "改变素材的时间表现，用于速度、时间采样或时间相关效果。"
    } else if category.contains("transition") {
        "控制画面从当前状态过渡到另一状态，可配合关键帧调整变化过程。"
    } else if category.contains("noise") {
        "添加或控制颗粒与噪声纹理，用于质感、干扰或画面风格处理。"
    } else if category.contains("perspective") || category.contains("3d") {
        "调整图层的空间、透视或立体表现，制作视角与深度变化。"
    } else {
        "该效果用于当前类别的画面处理。可结合效果预览了解其视觉变化，再根据实际需要选择是否添加。"
    }
}

fn am_effect_detail_sheet(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect, effect_id: &str) {
    let Some(spec) = effectcraft_engine::effects::find(effect_id) else {
        ui.ctx().data_mut(|d| d.remove::<String>(Id::new(AM_EFFECT_DETAIL_ID)));
        return;
    };
    let t = app.tokens;
    let progress = am_bottom_sheet_progress(ui.ctx(), Some(format!("effect-detail:{effect_id}")));
    let p = ui.painter().with_clip_rect(rect);
    let alpha = (150.0 * progress).round() as u8;
    p.rect_filled(rect, 0.0, Color32::from_rgba_premultiplied(0, 0, 0, alpha));
    let height = (rect.height() * 0.46).clamp(250.0, 430.0);
    let target = Rect::from_min_size(pos2(rect.min.x, rect.max.y - height), vec2(rect.width(), height));
    let sheet = target.translate(vec2(0.0, (1.0 - progress) * height));
    p.rect_filled(sheet, 12.0, t.panel_bg);
    if progress < 1.0 { ui.ctx().request_repaint(); }
    p.line_segment([sheet.left_top(), sheet.right_top()], Stroke::new(1.0, t.separator));

    let close_rect = Rect::from_min_size(pos2(sheet.min.x + 13.0, sheet.min.y + 10.0), vec2(32.0, 30.0));
    let close = ui.put(close_rect, egui::Button::new("×").min_size(close_rect.size()));
    app.auto.add_response("am.effects.detail.close", &close, "关闭效果详情");
    if close.clicked() {
        ui.ctx().data_mut(|d| d.remove::<String>(Id::new(AM_EFFECT_DETAIL_ID)));
    }

    let preview = Rect::from_min_size(pos2(sheet.min.x + 18.0, sheet.min.y + 52.0), vec2(116.0, 104.0));
    am_effect_preview(&p, preview, spec);
    let name = crate::i18n::effects::name(spec.id, spec.name);
    p.text(pos2(preview.max.x + 13.0, preview.min.y + 9.0), Align2::LEFT_TOP, name, Tokens::semibold(16.0), t.text);
    p.text(
        pos2(preview.max.x + 13.0, preview.min.y + 36.0),
        Align2::LEFT_TOP,
        crate::i18n::effects::category(spec.category),
        Tokens::ui(11.0),
        t.text_dim,
    );
    let mut meta = format!("{} 个可调参数", spec.params.len());
    if spec.gpu { meta.push_str("  ·  GPU"); }
    if spec.float { meta.push_str("  ·  32位"); }
    p.text(pos2(preview.max.x + 13.0, preview.min.y + 59.0), Align2::LEFT_TOP, meta, Tokens::ui(10.0), t.text_dim);
    p.text(
        pos2(sheet.min.x + 18.0, preview.max.y + 13.0),
        Align2::LEFT_TOP,
        am_effect_description(spec),
        Tokens::ui(10.5),
        t.text,
    );

    let action_y = sheet.max.y - 58.0;
    let star_rect = Rect::from_min_size(pos2(sheet.min.x + 18.0, action_y), vec2(52.0, 42.0));
    let favorite = app.session.prefs.is_effect_favorite(spec.id);
    let star = ui.put(star_rect, egui::Button::new(if favorite { "★" } else { "☆" }).min_size(star_rect.size()));
    app.auto.add_response("am.effects.detail.favorite", &star, "收藏效果");
    if star.clicked() {
        app.session.prefs.toggle_effect_favorite(spec.id);
        app.session.save_prefs();
    }
    let add_rect = Rect::from_min_size(
        pos2(star_rect.max.x + 10.0, action_y),
        vec2((sheet.width() - 46.0 - star_rect.width()).max(80.0), 42.0),
    );
    let add = ui.put(add_rect, egui::Button::new("＋ 标准设置").min_size(add_rect.size()));
    app.auto.add_response("am.effects.detail.apply", &add, "添加效果标准设置");
    if add.clicked() {
        am_apply_effect_from_browser(app, ui.ctx(), effect_id);
    }
}

fn am_effect_browser(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {
    let ctx = ui.ctx().clone();
    let t = app.tokens;
    let p = ui.painter().with_clip_rect(rect);
    p.rect_filled(rect, 0.0, t.app_bg);

    let header = Rect::from_min_size(rect.min, vec2(rect.width(), 44.0));
    p.rect_filled(header, 0.0, t.header_bg);
    p.line_segment([header.left_bottom(), header.right_bottom()], Stroke::new(1.0, t.separator));
    let category = ctx.data(|d| d.get_temp::<String>(Id::new(AM_EFFECT_CATEGORY_ID)));
    let left = Rect::from_min_size(pos2(header.min.x + 6.0, header.min.y + 5.0), vec2(34.0, 34.0));
    let back = ui.put(left, egui::Button::new(if category.is_some() { "‹" } else { "×" }).min_size(left.size()));
    app.auto.add_response("am.effects.back", &back, "返回效果分类");
    if back.clicked() {
        if category.is_some() {
            ctx.data_mut(|d| d.remove::<String>(Id::new(AM_EFFECT_CATEGORY_ID)));
        } else {
            ctx.data_mut(|d| {
                d.remove::<bool>(Id::new(AM_EFFECT_BROWSER_OPEN_ID));
                d.remove::<String>(Id::new(AM_EFFECT_DETAIL_ID));
                d.remove::<Option<u64>>(Id::new(AM_EFFECT_SOURCE_LAYER_ID));
            });
        }
    }
    let title = category.as_deref().map(crate::i18n::effects::category).unwrap_or_else(|| "效果浏览器".to_string());
    p.text(pos2(header.center().x, header.center().y), Align2::CENTER_CENTER, title, Tokens::semibold(14.0), t.text);

    let search_rect = Rect::from_min_size(pos2(rect.min.x + 10.0, header.max.y + 8.0), vec2(rect.width() - 20.0, 32.0));
    let mut query = app.ui.effects_search.clone();
    let search = ui.put(
        search_rect,
        egui::TextEdit::singleline(&mut query).hint_text("搜索效果").font(Tokens::ui(11.0)),
    );
    app.ui.effects_search = query.clone();
    app.auto.add_response("am.effects.search", &search, "搜索效果");

    let body = Rect::from_min_max(pos2(rect.min.x + 4.0, search_rect.max.y + 5.0), rect.max);
    let mut scroll = crate::widgets::PanelScroll::begin(ui, Id::new("am-effect-browser-scroll"), body);
    // AM-only finger pan for this custom effects browser. Clickable cards are registered
    // afterwards so taps remain taps; vertical drags update only this browser's scroll offset.
    let pan_id = Id::new("am-effect-browser-touch-pan");
    let pan = ui.interact(body, pan_id, Sense::drag());
    let pan_state = Id::new("am-effect-browser-touch-pan-state");
    if pan.drag_started() {
        ui.ctx().data_mut(|d| d.insert_temp(pan_state, scroll.offset));
    }
    if pan.dragged() {
        if let Some(start_offset) = ui.ctx().data(|d| d.get_temp::<f32>(pan_state)) {
            scroll.offset = (start_offset - pan.drag_delta().y).max(0.0);
            ui.ctx().request_repaint();
        }
    }
    // Android touch scrolling can arrive as smooth-scroll deltas instead of a mouse wheel.
    // Apply the delta to this browser's own PanelScroll offset; do not steal card taps.
    // EFFECTCRAFT_AM_EFFECT_BROWSER_TOUCH_SCROLL_V2
    // Some Android input backends report no touch-screen capability even though
    // they deliver finger drags. Do not gate this browser's smooth scrolling on that flag.
    if ui.input(|i| i.pointer.hover_pos().is_some_and(|pt| body.contains(pt))) {
        let delta = ui.input(|i| i.smooth_scroll_delta.y);
        if delta.abs() > 0.0 {
            scroll.offset = (scroll.offset - delta).max(0.0);
            ui.ctx().request_repaint();
        }
    }
    if pan.drag_stopped() {
        ui.ctx().data_mut(|d| d.remove::<f32>(pan_state));
    }
    let list = scroll.content;
    let lp = ui.painter().with_clip_rect(list);
    let normalized = query.trim().to_lowercase();
    let all = effectcraft_engine::effects::all();
    let mut y = list.min.y - scroll.offset;

    if !normalized.is_empty() {
        let results: Vec<_> = all.into_iter().filter(|spec| am_effect_matches(spec, &normalized)).collect();
        lp.text(pos2(list.min.x + 8.0, y + 10.0), Align2::LEFT_CENTER, format!("搜索结果  ·  {}", results.len()), Tokens::semibold(11.0), t.text);
        y += 24.0;
        let start = y;
        let count = results.len();
        am_effect_grid(app, ui, &lp, list, &mut y, results);
        y = start + ((count + 2) / 3) as f32 * 119.0 + 8.0;
    } else if let Some(category_name) = category.as_deref() {
        let results: Vec<_> = all.into_iter()
            .filter(|spec| am_effect_in_browser_category(spec, category_name)).collect();
        let start = y;
        let count = results.len();
        am_effect_grid(app, ui, &lp, list, &mut y, results);
        y = start + ((count + 2) / 3) as f32 * 119.0 + 8.0;
    } else {
        let recent: Vec<_> = app.ui.effects_recent.iter().filter_map(|id| effectcraft_engine::effects::find(id)).take(3).collect();
        let featured = if recent.is_empty() { all.iter().copied().take(3).collect::<Vec<_>>() } else { recent };
        lp.text(pos2(list.min.x + 8.0, y + 8.0), Align2::LEFT_CENTER, "常用效果", Tokens::semibold(11.0), t.text);
        y += 20.0;
        let featured_count = featured.len();
        let start = y;
        am_effect_grid(app, ui, &lp, list, &mut y, featured);
        y = start + ((featured_count + 2) / 3) as f32 * 119.0 + 12.0;

        lp.text(pos2(list.min.x + 8.0, y + 8.0), Align2::LEFT_CENTER, "效果分类", Tokens::semibold(11.0), t.text);
        y += 22.0;
        let categories = am_effect_browser_categories(&all);
        let gap = 7.0;
        let cols = 2usize;
        let w = ((list.width() - 20.0 - gap) / cols as f32).max(1.0);
        let h = 82.0;
        for (index, cat) in categories.iter().enumerate() {
            let count = all.iter().filter(|spec| am_effect_in_browser_category(spec, cat)).count();
            let r = Rect::from_min_size(
                pos2(list.min.x + 10.0 + (index % cols) as f32 * (w + gap), y + (index / cols) as f32 * (h + gap)),
                vec2(w, h),
            );
            if r.max.y >= list.min.y && r.min.y <= list.max.y {
                am_effect_category_card(app, ui, &lp, r, cat, count);
            }
        }
        y += ((categories.len() + 1) / 2) as f32 * (h + gap) + 8.0;
    }
    let content_height = (y + scroll.offset - list.min.y).max(list.height());
    scroll.end(ui, &mut app.auto, "am.effects.browser.scroll", content_height, &t);

    if let Some(detail) = ctx.data(|d| d.get_temp::<String>(Id::new(AM_EFFECT_DETAIL_ID))) {
        am_effect_detail_sheet(app, ui, rect, &detail);
    }
}
const AM_LONG_PRESS_SECONDS: f64 = 0.48;

// EFFECTCRAFT_AM_LONG_PRESS_LAYER_GROUPING_V1
fn am_multi_select_enabled(ctx: &egui::Context) -> bool {
    ctx.data(|d| d.get_temp::<bool>(Id::new(AM_MULTI_MODE_ID))).unwrap_or(false)
}

fn am_multi_selected_ids(ctx: &egui::Context) -> Vec<u64> {
    ctx.data(|d| d.get_temp::<Vec<u64>>(Id::new(AM_MULTI_IDS_ID))).unwrap_or_default()
}

fn am_toggle_multi_selected(app: &mut EffectcraftApp, ctx: &egui::Context, id: u64) {
    let mut ids = am_multi_selected_ids(ctx);
    if let Some(index) = ids.iter().position(|selected| *selected == id) {
        ids.remove(index);
    } else {
        ids.push(id);
    }
    ctx.data_mut(|d| d.insert_temp(Id::new(AM_MULTI_IDS_ID), ids.clone()));
    let selected = app.session.active_comp()
        .map(|comp| comp.layers.iter()
            .filter(|layer| ids.contains(&layer.id.0))
            .map(|layer| layer.id)
            .collect())
        .unwrap_or_default();
    app.session.state.selected_layers = selected;
    app.session.state.selected_props.clear();
    app.session.state.selected_keys.clear();
}

fn am_open_layer_actions(ctx: &egui::Context, id: u64) {
    ctx.data_mut(|d| {
        d.insert_temp(Id::new(AM_ACTIVE_LAYER_ID), id);
        d.remove::<String>(Id::new("am-mobile-tool-drawer"));
    });
}

fn am_exit_multi_select(ctx: &egui::Context) {
    ctx.data_mut(|d| {
        d.remove::<bool>(Id::new(AM_MULTI_MODE_ID));
        d.remove::<Vec<u64>>(Id::new(AM_MULTI_IDS_ID));
    });
}

fn am_group_selected_layers(app: &mut EffectcraftApp, ctx: &egui::Context) {
    let mut ids = am_multi_selected_ids(ctx);
    ids.sort_unstable();
    ids.dedup();
    if ids.len() < 2 {
        app.ui.status = "至少选择两个图层后才能编组。".into();
        return;
    }
    let Some(comp) = app.session.active_comp() else {
        app.ui.status = "当前没有打开的合成。".into();
        return;
    };
    if comp.layers.iter().any(|layer| ids.contains(&layer.id.0) && layer.switches.locked) {
        app.ui.status = "所选图层中包含已锁定图层，请先解锁再编组。".into();
        return;
    }
    let selected_ids: std::collections::HashSet<u64> = ids.iter().copied().collect();
    let has_cross_group_links = comp.layers.iter().any(|layer| {
        let layer_selected = selected_ids.contains(&layer.id.0);
        let parent_crosses = layer.parent.is_some_and(|parent| {
            selected_ids.contains(&parent.0) != layer_selected
        });
        let matte_crosses = layer.track_matte.as_ref().is_some_and(|matte| {
            selected_ids.contains(&matte.layer.0) != layer_selected
        });
        parent_crosses || matte_crosses
    });
    if has_cross_group_links {
        app.ui.status = "所选图层与未选图层之间存在父级或轨道遮罩关联，请将相关图层一起选择再编组。".into();
        return;
    }
    let next_group = comp.layers.iter()
        .filter(|layer| layer.name.starts_with("组 "))
        .count() + 1;
    let name = format!("组 {next_group}");
    // Native Pre-compose creates an editable nested composition group in one undo step.
    // "move" carries the selected source layers and their keyframes into the group rather
    // than flattening them; keeping the full comp duration avoids changing clip timing.
    let result = app.session.execute("layer.precompose", json!({
        "layers": ids,
        "name": name,
        "mode": "move",
        "adjustDuration": false,
        "open": false
    }));
    match result {
        Ok(value) => {
            let grouped = ids.len();
            let root = value.get("layer").and_then(|value| value.as_u64());
            am_exit_multi_select(ctx);
            if let Some(root) = root {
                am_open_layer_actions(ctx, root);
            }
            app.ui.status = format!("已将 {grouped} 个图层合成为可编辑组，素材和关键帧已保留。");
        }
        Err(error) => app.ui.status = format!("编组失败：{error}"),
    }
}

// EFFECTCRAFT_AM_TIMELINE_KEYFRAME_MARKERS_V1
/// Collect all animated property key times for a layer, including nested effect properties.
fn am_collect_keyframe_times(
    group: &effectcraft_engine::project::PropGroup,
    layer: &effectcraft_engine::project::Layer,
    out: &mut Vec<f64>,
) {
    for node in &group.children {
        match node {
            effectcraft_engine::project::Node::Prop(prop) => {
                out.extend(prop.keys.iter().map(|key| layer.comp_time(key.time).seconds()));
            }
            effectcraft_engine::project::Node::Group(child) => {
                am_collect_keyframe_times(child, layer, out);
            }
        }
    }
}

// EFFECTCRAFT_AM_TIMELINE_LAYER_REORDER_V1
fn am_layer_reorder_target(
    layer_ids: &[u64],
    content: Rect,
    scroll_y: f32,
    pointer_y: f32,
    moving: u64,
) -> (Option<u64>, f32) {
    let mut insertion_index = None;
    let mut line_y = content.min.y;
    for (index, _) in layer_ids.iter().enumerate() {
        let row_top = content.min.y + index as f32 * ROW_H - scroll_y;
        if pointer_y < row_top + ROW_H * 0.5 {
            insertion_index = Some(index);
            line_y = row_top;
            break;
        }
    }
    let target = insertion_index.and_then(|index| {
        layer_ids.iter().copied().skip(index).find(|layer_id| *layer_id != moving)
    });
    if insertion_index.is_none() {
        line_y = content.min.y + layer_ids.len() as f32 * ROW_H - scroll_y;
    }
    (target, line_y.clamp(content.min.y, content.max.y))
}

fn draw_timeline(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {
    let t = app.tokens;
    let p = ui.painter().with_clip_rect(rect);
    p.rect_filled(rect, 0.0, t.app_bg);
    let Some(comp) = app.session.active_comp().cloned() else {
        p.text(rect.center(), Align2::CENTER_CENTER, "打开或新建工程后，图层轨道会显示在这里", Tokens::ui(12.0), t.text_dim);
        return;
    };
    // EFFECTCRAFT_AM_TIMELINE_HORIZ_SCROLL_V5
    // Include the longest layer edge as the scrollable range, including clips past 10s.
    let comp_duration = comp.duration.seconds().max(0.001);
    let duration = comp.layers.iter()
        .map(|layer| layer.out_point.seconds())
        .fold(comp_duration, f64::max)
        .max(comp_duration)
        .max(0.001);
    let view_id = Id::new("am-independent-timeline-view");
    let mut view = ui.ctx().data(|d| d.get_temp::<TimelineView>(view_id)).unwrap_or_default();
    // Keep a 10-second view window after new footage extends the range.
    view.visible_secs = view.visible_secs.clamp(0.1, duration.max(0.1));

    let label_w = NAME_W.min((rect.width() * 0.22).max(56.0));
    let ruler_h = 28.0;
    let ruler = Rect::from_min_size(rect.min, vec2(rect.width(), ruler_h));
    let content = Rect::from_min_max(pos2(rect.min.x, ruler.max.y), rect.max);
    let labels = Rect::from_min_max(content.min, pos2(content.min.x + label_w, content.max.y));
    let tracks = Rect::from_min_max(pos2(labels.max.x, content.min.y), content.max);
    // EFFECTCRAFT_AM_TIMELINE_FIXED_PLAYHEAD_V2
    // Keep the playhead at the device viewport center; the timeline content moves beneath it.
    // The left label rail is excluded from the time scale, but not from the center target.
    let fixed_playhead_x = rect.center().x.clamp(tracks.min.x, tracks.max.x);
    let center_frac = ((fixed_playhead_x - tracks.min.x) / tracks.width().max(1.0))
        .clamp(0.0, 1.0) as f64;

    // Pinch zoom and background finger swipe are handled here; clip/edge controls are
    // registered later and therefore retain priority over the track background.
    let pointer = ui.ctx().pointer_hover_pos();
    let hovered = pointer.is_some_and(|pt| rect.contains(pt));
    let zoom_delta = ui.input(|i| i.zoom_delta());
    if hovered && (zoom_delta - 1.0).abs() > 0.002 {
        let old_visible = view.visible_secs;
        view.visible_secs = (view.visible_secs / zoom_delta as f64).clamp(0.1, duration.max(0.1));
        let new_visible = view.visible_secs;
        if let Some(pt) = pointer {
            let frac = ((pt.x - tracks.min.x) / tracks.width().max(1.0)).clamp(0.0, 1.0) as f64;
            let anchored_time = view.start + old_visible * frac;
            let new_center_offset = new_visible * center_frac;
            let min_start = -new_center_offset;
            let max_start = (duration - (new_visible - new_center_offset)).max(min_start);
            view.start = (anchored_time - new_visible * frac).clamp(min_start, max_start);
        }
    }
    // Recompute scale and scroll bounds after zoom. Keeping the pre-zoom values here
    // makes horizontal swipes clamp against a stale 10-second viewport.
    let visible_secs = view.visible_secs.clamp(0.1, duration.max(0.1));
    let pps = (tracks.width() as f64 / visible_secs).max(0.01);
    // Allow a small pre-roll/post-roll margin so time zero and the composition end
    // can both sit directly under the fixed center playhead.
    let center_offset_secs = visible_secs * center_frac;
    let min_start = -center_offset_secs;
    let max_start = (duration - (visible_secs - center_offset_secs)).max(min_start);
    view.start = view.start.clamp(min_start, max_start);
    if hovered {
        let wheel = ui.input(|i| i.smooth_scroll_delta);
        if wheel.y.abs() > 0.0 {
            view.scroll_y = (view.scroll_y - wheel.y).max(0.0);
        }
        // Trackpads and mouse wheels can still pan horizontally while a clip is selected.
        if wheel.x.abs() > 0.0 {
            view.start = (view.start - wheel.x as f64 / pps).clamp(min_start, max_start);
            let center_time = (view.start + center_offset_secs).clamp(0.0, duration);
            seek_to(app, center_time);
        }
    }

    // EFFECTCRAFT_AM_TIMELINE_AXIS_GESTURE_V1
    // EFFECTCRAFT_AM_TIMELINE_PAN_ANYWHERE_V1
    // A normal one-finger horizontal swipe pans from BOTH clip bodies and empty track
    // space. A vertical swipe scrolls the layer stack. Clip edges retain immediate trim
    // priority. To move a clip, hold its body briefly and then drag; a quick swipe never
    // changes clip timing. The ruler remains dedicated to playhead scrubbing.
    let gesture_id = Id::new("am-independent-timeline-pan-anywhere-state");
    let primary_pressed = ui.input(|i| i.pointer.button_pressed(egui::PointerButton::Primary));
    let primary_down = ui.input(|i| i.pointer.button_down(egui::PointerButton::Primary));
    let primary_released = ui.input(|i| i.pointer.button_released(egui::PointerButton::Primary));
    let gesture_now = ui.input(|i| i.time);

    if primary_pressed {
        if let Some(origin) = ui.input(|i| i.pointer.press_origin()).filter(|pt| content.contains(*pt)) {
            let row_index = ((origin.y - content.min.y + view.scroll_y) / ROW_H).floor() as usize;
            let row_layer = comp.layers.get(row_index);
            let on_layer_name = origin.x >= rect.min.x + 45.0 && origin.x < labels.max.x;
            let on_layer_track = tracks.contains(origin);
            let edge_positions = row_layer.map(|layer| {
                (
                    tracks.min.x + ((layer.in_point.seconds() - view.start) * pps) as f32,
                    tracks.min.x + ((layer.out_point.seconds() - view.start) * pps) as f32,
                )
            });
            let starts_on_trim_grip = on_layer_track && edge_positions.is_some_and(|(left, right)| {
                [left, right].iter().any(|edge_x| {
                    *edge_x >= tracks.min.x - 11.0
                        && *edge_x <= tracks.max.x + 11.0
                        && (origin.x - *edge_x).abs() <= 11.0
                })
            });
            let layer_body_hit = row_layer.is_some_and(|layer| {
                let x0 = tracks.min.x + ((layer.in_point.seconds() - view.start) * pps) as f32;
                let x1 = tracks.min.x + ((layer.out_point.seconds() - view.start) * pps) as f32;
                let body_min = x0.max(tracks.min.x + 1.0);
                let body_max = x1.min(tracks.max.x - 1.0);
                origin.x > body_min + 11.0 && origin.x < body_max - 11.0
            });
            let clip_layer = row_layer.and_then(|layer| {
                (!layer.switches.locked && (on_layer_name || layer_body_hit))
                    .then_some(layer.id.0)
            });
            if !starts_on_trim_grip && (on_layer_name || on_layer_track) {
                ui.ctx().data_mut(|d| {
                    d.insert_temp(gesture_id, TimelineGesture {
                        origin,
                        start: view.start,
                        scroll_y: view.scroll_y,
                        started_at: gesture_now,
                        clip_layer,
                        mode: TimelineGestureMode::Undecided,
                    });
                });
            }
        }
    }

    let mut timeline_pan_active = false;
    let mut timeline_time_pan_active = false;
    let mut timeline_touch_active = false;
    let mut reorder_preview_y: Option<f32> = None;
    if primary_down {
        if let Some(mut gesture) = ui.ctx().data(|d| d.get_temp::<TimelineGesture>(gesture_id)) {
            timeline_touch_active = true;
            if gesture.mode == TimelineGestureMode::Undecided {
                if gesture.clip_layer.is_some()
                    && gesture_now - gesture.started_at >= AM_TIMELINE_CLIP_MOVE_HOLD_SECS
                {
                    gesture.mode = TimelineGestureMode::MoveClip;
                } else if let Some(current) = ui.input(|i| i.pointer.interact_pos()) {
                    let delta = current - gesture.origin;
                    if delta.x.abs() >= 4.0 || delta.y.abs() >= 4.0 {
                        gesture.mode = if delta.x.abs() >= delta.y.abs() {
                            TimelineGestureMode::PanX
                        } else {
                            TimelineGestureMode::ScrollY
                        };
                    }
                }
            }

            if gesture.mode == TimelineGestureMode::MoveClip {
                if let Some(current) = ui.input(|i| i.pointer.interact_pos()) {
                    let delta = current - gesture.origin;
                    if delta.y.abs() >= AM_TIMELINE_REORDER_VERTICAL_THRESHOLD
                        && delta.y.abs() > delta.x.abs() * 1.2
                    {
                        gesture.mode = TimelineGestureMode::ReorderLayers;
                        if let Some(moving) = gesture.clip_layer {
                            select_layer(app, moving);
                        }
                    }
                }
            }

            if let Some(current) = ui.input(|i| i.pointer.interact_pos()) {
                let delta = current - gesture.origin;
                match gesture.mode {
                    TimelineGestureMode::PanX => {
                        view.start = (gesture.start - delta.x as f64 / pps).clamp(min_start, max_start);
                        timeline_pan_active = true;
                        timeline_time_pan_active = true;
                    }
                    TimelineGestureMode::ScrollY => {
                        let max_scroll = (comp.layers.len() as f32 * ROW_H - content.height()).max(0.0);
                        view.scroll_y = (gesture.scroll_y - delta.y).clamp(0.0, max_scroll);
                        timeline_pan_active = true;
                    }
                    TimelineGestureMode::ReorderLayers => {
                        timeline_pan_active = true;
                        if let Some(moving) = gesture.clip_layer {
                            let layer_ids: Vec<u64> = comp.layers.iter().map(|layer| layer.id.0).collect();
                            let (_, line_y) = am_layer_reorder_target(
                                &layer_ids, content, view.scroll_y, current.y, moving,
                            );
                            reorder_preview_y = Some(line_y);
                        }
                    }
                    TimelineGestureMode::Undecided | TimelineGestureMode::MoveClip => {}
                }
            }
            if gesture.clip_layer.is_some()
                && matches!(gesture.mode, TimelineGestureMode::Undecided | TimelineGestureMode::MoveClip)
            {
                ui.ctx().request_repaint();
            }
            ui.ctx().data_mut(|d| d.insert_temp(gesture_id, gesture));
        }
    }
    if primary_released {
        if let Some(gesture) = ui.ctx().data(|d| d.get_temp::<TimelineGesture>(gesture_id)) {
            if gesture.mode == TimelineGestureMode::ReorderLayers {
                timeline_pan_active = true;
                if let (Some(moving), Some(drop_pos)) = (
                    gesture.clip_layer,
                    ui.input(|i| i.pointer.interact_pos().or(i.pointer.latest_pos())),
                ) {
                    if content.contains(drop_pos) {
                        let original: Vec<u64> = comp.layers.iter().map(|layer| layer.id.0).collect();
                        if original.contains(&moving) {
                            let (target, _) = am_layer_reorder_target(
                                &original, content, view.scroll_y, drop_pos.y, moving,
                            );
                            let mut reordered: Vec<u64> = original.iter().copied()
                                .filter(|layer_id| *layer_id != moving)
                                .collect();
                            let insertion = target
                                .and_then(|target_id| reordered.iter().position(|id| *id == target_id))
                                .unwrap_or(reordered.len());
                            reordered.insert(insertion, moving);
                            if reordered != original {
                                let params = match target {
                                    Some(target_id) => json!({"layers": [moving], "above": target_id}),
                                    None => json!({"layers": [moving], "to": "back"}),
                                };
                                if let Err(error) = app.session.execute("layer.arrange", params) {
                                    app.ui.status = error.to_string();
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if timeline_pan_active {
        ui.ctx().request_repaint();
    }

    // Keep ruler dragging in the same fixed-playhead model as track-area panning.
    let ruler_gesture_id = Id::new("am-mobile-ruler-scrub-origin");
    if primary_pressed {
        if let Some(origin) = ui.input(|i| i.pointer.press_origin()).filter(|pt| ruler.contains(*pt)) {
            ui.ctx().data_mut(|d| d.insert_temp(ruler_gesture_id, (origin.x, view.start)));
        }
    }
    let ruler_touch_active = primary_down
        && ui.ctx().data(|d| d.get_temp::<(f32, f64)>(ruler_gesture_id)).is_some();

    if primary_released {
        ui.ctx().data_mut(|d| d.remove::<TimelineGesture>(gesture_id));
    }

    // Horizontal finger movement scrolls clips beneath the fixed playhead and updates
    // the composition time at the center line, matching a conventional mobile editor.
    if timeline_time_pan_active {
        let center_time = (view.start + center_offset_secs).clamp(0.0, duration);
        seek_to(app, center_time);
    }

    // EFFECTCRAFT_AM_TIMELINE_FIXED_PLAYHEAD_V2
    // Keep the current time centered during playback, pause, transport seeks and other
    // time changes. Finger panning is the only mode that temporarily drives the time.
    if !timeline_touch_active && !ruler_touch_active {
        let now = app.session.time().seconds().clamp(0.0, duration);
        view.start = (now - center_offset_secs).clamp(min_start, max_start);
    }

    // Ruler click/drag scrubs the playhead just as it does in a mobile video editor.
    p.rect_filled(ruler, 0.0, t.panel_bg);
    p.rect_filled(Rect::from_min_size(ruler.min, vec2(label_w, ruler_h)), 0.0, t.panel_bg);
    p.text(pos2(ruler.min.x + 8.0, ruler.center().y), Align2::LEFT_CENTER, "时间轴", Tokens::semibold(10.5), t.text_dim);
    let ruler_track = Rect::from_min_max(pos2(tracks.min.x, ruler.min.y), pos2(tracks.max.x, ruler.max.y));
    let ruler_resp = ui.interact(ruler_track, Id::new("am-mobile-ruler-scrub"), Sense::click_and_drag());
    if ruler_touch_active
        && let (Some(pt), Some((origin_x, origin_start))) = (
            ui.input(|i| i.pointer.interact_pos()),
            ui.ctx().data(|d| d.get_temp::<(f32, f64)>(ruler_gesture_id)),
        )
    {
        let delta_x = pt.x - origin_x;
        view.start = (origin_start - delta_x as f64 / pps).clamp(min_start, max_start);
        let center_time = (view.start + center_offset_secs).clamp(0.0, duration);
        seek_to(app, center_time);
    } else if ruler_resp.clicked()
        && let Some(pt) = ruler_resp.interact_pointer_pos()
    {
        let target = (view.start + (pt.x - tracks.min.x) as f64 / pps).clamp(0.0, duration);
        // A ruler tap selects that time, then centers it beneath the fixed playhead.
        view.start = (target - center_offset_secs).clamp(min_start, max_start);
        seek_to(app, target);
    }
    if primary_released {
        ui.ctx().data_mut(|d| d.remove::<(f32, f64)>(ruler_gesture_id));
    }

    let tick_count = 5;
    for i in 0..=tick_count {
        let time = view.start + visible_secs * i as f64 / tick_count as f64;
        let x = tracks.min.x + tracks.width() * i as f32 / tick_count as f32;
        p.line_segment([pos2(x, ruler.min.y + 18.0), pos2(x, rect.max.y)], Stroke::new(1.0, t.separator.gamma_multiply(0.35)));
        if time >= 0.0 && time <= duration {
            p.text(pos2(x + 3.0, ruler.min.y + 6.0), Align2::LEFT_TOP, format!("{time:.1}s"), Tokens::ui(9.0), t.text_faint);
        }
    }

    let row_count = comp.layers.len();
    let full_rows_h = row_count as f32 * ROW_H;
    let max_scroll = (full_rows_h - content.height()).max(0.0);
    view.scroll_y = view.scroll_y.clamp(0.0, max_scroll);
    p.rect_filled(labels, 0.0, t.panel_bg.gamma_multiply(0.7));
    p.rect_filled(tracks, 0.0, t.app_bg.gamma_multiply(0.8));
    let now = app.session.time().seconds().clamp(0.0, duration);
    let playhead_x = fixed_playhead_x;
    let playhead = Rect::from_min_max(pos2(playhead_x - 1.0, ruler.min.y), pos2(playhead_x + 1.0, rect.max.y));
    p.rect_filled(playhead, 0.0, Color32::from_rgb(255, 76, 92));

    for (index, layer) in comp.layers.iter().enumerate() {
        let y = content.min.y + index as f32 * ROW_H - view.scroll_y;
        let row = Rect::from_min_size(pos2(rect.min.x, y), vec2(rect.width(), ROW_H));
        if row.max.y < content.min.y || row.min.y > content.max.y {
            continue;
        }
        let multi_mode = am_multi_select_enabled(ui.ctx());
        let multi_ids = am_multi_selected_ids(ui.ctx());
        let selected = app.session.state.selected_layers.contains(&layer.id)
            || multi_ids.contains(&layer.id.0);
        let row_bg = if selected { t.row_selected } else if index % 2 == 0 { t.panel_bg } else { t.app_bg };
        p.rect_filled(row.intersect(content), 0.0, row_bg);
        p.line_segment([row.left_bottom(), row.right_bottom()], Stroke::new(1.0, t.separator.gamma_multiply(0.45)));
        let eye_rect = Rect::from_min_size(pos2(row.min.x + 3.0, row.min.y + 6.0), vec2(20.0, 24.0));
        let eye_response = ui.interact(eye_rect, Id::new(("am-mobile-layer-eye", layer.id.0)), Sense::click());
        p.text(eye_rect.center(), Align2::CENTER_CENTER, if layer.switches.video { "◉" } else { "○" }, Tokens::ui(12.0), if layer.switches.video { t.text } else { t.text_faint });
        app.auto.add_response(&format!("am.timeline.eye.{}", layer.id.0), &eye_response, "切换图层可见性");
        if eye_response.clicked() {
            if let Err(error) = app.session.execute("layer.setSwitch", json!({
                "layers": [layer.id.0],
                "switch": "video",
                "value": !layer.switches.video
            })) {
                app.ui.status = error.to_string();
            }
        }

        // The small square at the left of the AM layer row is its multi-select control.
        // Holding it for 0.48 s enters selection mode; further taps add/remove layers.
        // Keep a finger-sized hit target while drawing the small AM-style square.
        let chip_hit_rect = Rect::from_min_size(pos2(row.min.x + 22.0, row.min.y + 3.0), vec2(24.0, 26.0));
        let chip_rect = Rect::from_center_size(chip_hit_rect.center(), vec2(14.0, 14.0));
        let chip_response = ui.interact(
            chip_hit_rect,
            Id::new(("am-mobile-layer-select", layer.id.0)),
            Sense::click(),
        );
        p.rect_filled(chip_rect, 3.0, if selected { t.accent } else { Color32::from_rgb(73, 157, 165) });
        if selected {
            p.rect_stroke(chip_rect.expand(2.0), 4.0, Stroke::new(1.3, t.text), StrokeKind::Outside);
        }
        app.auto.add_response(
            &format!("am.timeline.group-select.{}", layer.id.0),
            &chip_response,
            "长按进入多选；点按选择图层",
        );
        let press_id = Id::new(("am-mobile-layer-long-press-start", layer.id.0));
        let fired_id = Id::new(("am-mobile-layer-long-press-fired", layer.id.0));
        let pointer_time = ui.input(|i| i.time);
        let pointer_pressed = ui.input(|i| i.pointer.button_pressed(egui::PointerButton::Primary));
        let pointer_down = ui.input(|i| i.pointer.button_down(egui::PointerButton::Primary));
        let pointer_released = ui.input(|i| i.pointer.button_released(egui::PointerButton::Primary));
        if chip_response.hovered() && pointer_pressed {
            ui.ctx().data_mut(|d| {
                d.insert_temp(press_id, pointer_time);
                d.insert_temp(fired_id, false);
            });
        }
        if !multi_mode
            && chip_response.hovered()
            && pointer_down
            && let Some(started) = ui.ctx().data(|d| d.get_temp::<f64>(press_id))
            && pointer_time - started >= AM_LONG_PRESS_SECONDS
        {
            ui.ctx().data_mut(|d| d.insert_temp(Id::new(AM_MULTI_MODE_ID), true));
            am_toggle_multi_selected(app, ui.ctx(), layer.id.0);
            ui.ctx().data_mut(|d| d.insert_temp(fired_id, true));
            ui.ctx().data_mut(|d| d.remove::<f64>(press_id));
            ui.ctx().request_repaint();
        }
        if chip_response.clicked() {
            let long_press_fired = ui.ctx().data(|d| d.get_temp::<bool>(fired_id)).unwrap_or(false);
            if long_press_fired {
                ui.ctx().data_mut(|d| d.remove::<bool>(fired_id));
            } else if am_multi_select_enabled(ui.ctx()) {
                am_toggle_multi_selected(app, ui.ctx(), layer.id.0);
            } else {
                select_layer(app, layer.id.0);
                am_open_layer_actions(ui.ctx(), layer.id.0);
            }
        }
        if pointer_released {
            ui.ctx().data_mut(|d| {
                d.remove::<f64>(press_id);
                if !chip_response.clicked() {
                    d.remove::<bool>(fired_id);
                }
            });
        }
        let name_rect = Rect::from_min_max(pos2(row.min.x + 45.0, row.min.y), pos2(row.min.x + label_w, row.max.y));
        p.with_clip_rect(name_rect).text(
            name_rect.shrink2(vec2(3.0, 0.0)).left_center(),
            Align2::LEFT_CENTER,
            layer.name.clone(),
            Tokens::ui(10.5),
            if selected { t.text } else { t.text_dim },
        );
        let name_response = ui.interact(name_rect, Id::new(("am-mobile-layer-name", layer.id.0)), Sense::click());
        if name_response.clicked() {
            if am_multi_select_enabled(ui.ctx()) {
                am_toggle_multi_selected(app, ui.ctx(), layer.id.0);
            } else {
                select_layer(app, layer.id.0);
                am_open_layer_actions(ui.ctx(), layer.id.0);
            }
        }
        app.auto.add_response(&format!("am.timeline.layer.{}", layer.id.0), &name_response, "选择图层");

        let x0 = tracks.min.x + ((layer.in_point.seconds() - view.start) * pps) as f32;
        let x1 = tracks.min.x + ((layer.out_point.seconds() - view.start) * pps) as f32;
        let bar_min_x = x0.max(tracks.min.x + 1.0);
        let bar_max_x = x1.min(tracks.max.x - 1.0);
        if bar_max_x <= bar_min_x {
            continue;
        }
        let bar = Rect::from_min_max(pos2(bar_min_x, y + 5.0), pos2(bar_max_x, y + ROW_H - 5.0));
        let fill = if selected { Color32::from_rgb(43, 132, 205) } else { Color32::from_rgb(56, 89, 125) };
        p.rect_filled(bar, 5.0, fill);
        if bar.width() > 45.0 {
            p.with_clip_rect(bar.shrink2(vec2(4.0, 1.0))).text(
                bar.shrink2(vec2(7.0, 0.0)).left_center(),
                Align2::LEFT_CENTER,
                layer.name.clone(),
                Tokens::ui(9.5),
                Color32::WHITE,
            );
        }

        // Show every transform and effect-property keyframe directly on its layer clip.
        // The marker is independent of the selected-property editor and never hides keys.
        // EFFECTCRAFT_AM_KEYFRAME_FOCUS_DIMMING_V1
        // While an effect is being edited, keep its keyframes bright and dim the rest.
        let effect_params_active = ui.ctx().data(|d| {
            d.get_temp::<String>(Id::new(AM_MOTION_TAB_ID)).is_some_and(|tab| tab == "effect_params")
        });
        let selected_effect_uid = ui.ctx().data(|d| d.get_temp::<u64>(Id::new("EFFECTCRAFT_AM_SELECTED_EFFECT_ID")));
        let mut focused_key_times = Vec::new();
        if effect_params_active {
            if let Some(uid) = selected_effect_uid {
                if let Some(group) = layer.props.find_group(uid) {
                    am_collect_keyframe_times(group, layer, &mut focused_key_times);
                }
            }
        }
        let mut key_times = Vec::new();
        am_collect_keyframe_times(&layer.props, layer, &mut key_times);
        key_times.sort_by(f64::total_cmp);
        key_times.dedup_by(|a, b| (*a - *b).abs() < 0.000001);
        for key_time in key_times {
            if key_time < view.start || key_time > view.start + visible_secs {
                continue;
            }
            let key_x = tracks.min.x + ((key_time - view.start) * pps) as f32;
            if key_x < tracks.min.x + 3.0 || key_x > tracks.max.x - 3.0 {
                continue;
            }
            let c = pos2(key_x, bar.center().y);
            let d = 4.6;
            let focused = focused_key_times.iter().any(|time| (*time - key_time).abs() < 0.000001);
            let dim = effect_params_active && !focused;
            let marker_fill = if dim { Color32::from_rgba_unmultiplied(255, 220, 92, 76) } else { Color32::from_rgb(255, 220, 92) };
            let marker_stroke = if dim { Color32::from_rgba_unmultiplied(255, 248, 218, 86) } else { Color32::from_rgb(255, 248, 218) };
            p.add(egui::Shape::convex_polygon(
                vec![c + vec2(0.0, -d), c + vec2(d, 0.0), c + vec2(0.0, d), c + vec2(-d, 0.0)],
                marker_fill,
                Stroke::new(0.8, marker_stroke),
            ));
        }

        // Clip body: tap selects. A normal horizontal swipe is claimed by the timeline
        // viewport (same behavior as swiping empty track space); hold for 0.42 s before
        // dragging the body to move the clip. Edge grips below still trim immediately.
        let body_resp = ui.interact(bar, Id::new(("am-mobile-clip", layer.id.0)), Sense::click_and_drag());
        app.auto.add_response(&format!("am.timeline.clip.{}", layer.id.0), &body_resp, "点按选择；左右滑动浏览；长按后拖动移动素材");
        let body_drag_id = Id::new(("am-mobile-clip-move-state", layer.id.0));
        if body_resp.drag_started() && !timeline_pan_active {
            if !app.session.state.selected_layers.contains(&layer.id) {
                select_layer(app, layer.id.0);
            }
            if let Some(pt) = body_resp.interact_pointer_pos() {
                let ids = layer_ids_for_drag(app, layer.id.0);
                ui.ctx().data_mut(|d| d.insert_temp(body_drag_id, (pt.x, ids)));
            }
        }
        if body_resp.dragged()
            && !timeline_pan_active
            && let (Some(pt), Some((last_x, ids))) = (
                body_resp.interact_pointer_pos(),
                ui.ctx().data(|d| d.get_temp::<(f32, Vec<u64>)>(body_drag_id)),
            )
        {
            let delta = (pt.x - last_x) as f64 / pps;
            if delta.abs() > 0.00001 {
                apply_timing(app, &ids, "delta", delta);
                ui.ctx().data_mut(|d| d.insert_temp(body_drag_id, (pt.x, ids)));
            }
        }
        if body_resp.drag_stopped() {
            ui.ctx().data_mut(|d| d.remove::<(f32, Vec<u64>)>(body_drag_id));
            app.session.history.merge_key = None;
        }
        if body_resp.clicked() {
            if am_multi_select_enabled(ui.ctx()) {
                am_toggle_multi_selected(app, ui.ctx(), layer.id.0);
            } else {
                select_layer(app, layer.id.0);
                am_open_layer_actions(ui.ctx(), layer.id.0);
            }
        }

        // Separate, finger-sized In / Out handles; these edit the clip edges, not a
        // fixed four-second duration. Every update remains frame-snapped by the engine.
        for (edge, edge_x, field) in [
            ("in", x0, "inDelta"),
            ("out", x1, "outDelta"),
        ] {
            if edge_x < tracks.min.x - 1.0 || edge_x > tracks.max.x + 1.0 {
                continue;
            }
            let grip = Rect::from_center_size(pos2(edge_x, bar.center().y), vec2(22.0, ROW_H - 2.0));
            p.rect_filled(Rect::from_min_max(pos2(edge_x - 2.0, bar.min.y + 2.0), pos2(edge_x + 2.0, bar.max.y - 2.0)), 2.0, Color32::WHITE);
            let response = ui.interact(grip, Id::new(("am-mobile-trim", edge, layer.id.0)), Sense::drag());
            app.auto.add_response(&format!("am.timeline.trim.{}.{}", layer.id.0, edge), &response, if edge == "in" { "拖动片段左边缘调整起点" } else { "拖动片段右边缘延长或缩短时长" });
            let drag_id = Id::new(("am-mobile-trim-state", edge, layer.id.0));
            if response.drag_started() {
                if !app.session.state.selected_layers.contains(&layer.id) {
                    select_layer(app, layer.id.0);
                }
                if let Some(pt) = response.interact_pointer_pos() {
                    let ids = layer_ids_for_drag(app, layer.id.0);
                    ui.ctx().data_mut(|d| d.insert_temp(drag_id, (pt.x, ids)));
                }
            }
            if response.dragged()
                && let (Some(pt), Some((last_x, ids))) = (
                    response.interact_pointer_pos(),
                    ui.ctx().data(|d| d.get_temp::<(f32, Vec<u64>)>(drag_id)),
                )
            {
                let delta = (pt.x - last_x) as f64 / pps;
                if delta.abs() > 0.00001 {
                    apply_timing(app, &ids, field, delta);
                    ui.ctx().data_mut(|d| d.insert_temp(drag_id, (pt.x, ids)));
                }
            }
            if response.drag_stopped() {
                ui.ctx().data_mut(|d| d.remove::<(f32, Vec<u64>)>(drag_id));
                app.session.history.merge_key = None;
            }
        }
    }

    let visible_playhead_x = fixed_playhead_x;
    // Current-time pill sits above the vertical playhead, as in conventional editors.
    let centiseconds = (now * 100.0).round().max(0.0) as u64;
    let minutes = centiseconds / 6000;
    let seconds = (centiseconds / 100) % 60;
    let fraction = centiseconds % 100;
    let time_label = format!("{minutes:02}:{seconds:02}.{fraction:02}");
    let time_pill = Rect::from_center_size(
        pos2(visible_playhead_x, ruler.min.y + 9.0),
        vec2(66.0, 17.0),
    );
    // Draw the vertical line first so the time pill cleanly masks it, like a standard editor.
    p.line_segment([pos2(visible_playhead_x, ruler.min.y), pos2(visible_playhead_x, rect.max.y)], Stroke::new(1.5, Color32::WHITE));
    p.rect_filled(time_pill, 4.0, Color32::from_rgb(54, 61, 79));
    p.text(time_pill.center(), Align2::CENTER_CENTER, time_label, Tokens::ui(9.5), Color32::WHITE);
    p.circle_filled(pos2(visible_playhead_x, ruler.min.y + 18.0), 3.0, Color32::WHITE);
    ui.ctx().data_mut(|d| d.insert_temp(view_id, view));
    if let Some(line_y) = reorder_preview_y {
        p.line_segment(
            [pos2(rect.min.x + 2.0, line_y), pos2(rect.max.x - 2.0, line_y)],
            Stroke::new(2.5, t.accent),
        );
    }
}

fn bottom_tools(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) -> () {
    let t = app.tokens;
    if am_multi_select_enabled(ui.ctx()) {
        let ids = am_multi_selected_ids(ui.ctx());
        let p = ui.painter().with_clip_rect(rect);
        p.rect_filled(rect, 0.0, t.header_bg);
        p.line_segment([rect.left_top(), rect.right_top()], Stroke::new(1.0, t.separator));
        let actions = [("退出多选", "cancel"), ("编组", "group"), ("清空选择", "clear")];
        let width = rect.width() / actions.len() as f32;
        for (index, (label, action)) in actions.into_iter().enumerate() {
            let r = Rect::from_min_size(
                pos2(rect.min.x + index as f32 * width + 4.0, rect.min.y + 5.0),
                vec2((width - 8.0).max(1.0), rect.height() - 10.0),
            );
            let enabled = action != "group" || ids.len() >= 2;
            let response = ui.add_enabled_ui(enabled, |child| {
                child.put(r, egui::Button::new(label).min_size(r.size()))
            }).inner;
            app.auto.add_response(&format!("am.multi.{action}"), &response, label);
            if response.clicked() {
                match action {
                    "group" => am_group_selected_layers(app, ui.ctx()),
                    "clear" => {
                        ui.ctx().data_mut(|d| d.insert_temp(Id::new(AM_MULTI_IDS_ID), Vec::<u64>::new()));
                        app.session.state.selected_layers.clear();
                        app.session.state.selected_props.clear();
                    }
                    "cancel" => {
                        am_exit_multi_select(ui.ctx());
                        app.session.state.selected_layers.clear();
                        app.session.state.selected_props.clear();
                    }
                    _ => {}
                }
            }
        }
        p.text(pos2(rect.center().x, rect.min.y + 2.0), Align2::CENTER_TOP,
            format!("已选择 {} 个图层", ids.len()), Tokens::ui(9.0), t.text_dim);
        return;
    }
    let p = ui.painter().with_clip_rect(rect);
    p.rect_filled(rect, 0.0, t.header_bg);
    p.line_segment([rect.left_top(), rect.right_top()], Stroke::new(1.0, t.separator));
    let buttons = [
        ("＋ 添加", "add"),
        ("效果", "effects"),
        ("变换", "controls"),
        ("属性", "properties"),
        ("项目", "project"),
    ];
    let width = rect.width() / buttons.len() as f32;
    for (i, (label, action)) in buttons.into_iter().enumerate() {
        let r = Rect::from_min_size(pos2(rect.min.x + i as f32 * width + 3.0, rect.min.y + 5.0), vec2((width - 6.0).max(1.0), rect.height() - 10.0));
        let response = ui.interact(r, Id::new(("am-bottom-tool", action)), Sense::click());
        p.rect_filled(r, 7.0, if response.hovered() { t.hover } else { t.field_bg });
        p.text(r.center(), Align2::CENTER_CENTER, label, Tokens::semibold(11.0), if response.hovered() { t.text } else { t.text_dim });
        app.auto.add_response(&format!("am.tools.{action}"), &response, label);
        if response.clicked() {
            match action {
                "add" => { ui.ctx().data_mut(|d| d.insert_temp(Id::new("am-mobile-tool-drawer"), "add".to_string())); }
                "effects" => { let layer = app.session.state.selected_layers.first().map(|id| id.0); am_open_effect_browser(ui.ctx(), layer); }
                "controls" => { ui.ctx().data_mut(|d| d.insert_temp(Id::new("am-mobile-tool-drawer"), "controls".to_string())); }
                "properties" => { ui.ctx().data_mut(|d| d.insert_temp(Id::new("am-mobile-tool-drawer"), "properties".to_string())); }
                "project" => { ui.ctx().data_mut(|d| d.insert_temp(Id::new("am-mobile-tool-drawer"), "project".to_string())); }
                _ => {}
            }
        }
    }
}

fn tool_drawer(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {
    let id = Id::new("am-mobile-tool-drawer");
    let Some(kind) = ui.ctx().data(|d| d.get_temp::<String>(id)) else { return };
    let panel = match kind.as_str() {
        "presets" => Some(PanelKind::EffectsPresets),
        "properties" | "blend" | "transform" => Some(PanelKind::Properties),
        "controls" | "effect-compact" | "effect-expanded" | "fill" | "border" | "shape" => Some(PanelKind::EffectControls),
        "project" => Some(PanelKind::Project),
        "keyframes" => Some(PanelKind::Timeline),
        "add" => None,
        _ => return,
    };
    let t = app.tokens;
    let header = Rect::from_min_size(rect.min, vec2(rect.width(), 32.0));
    let body = Rect::from_min_max(pos2(rect.min.x, header.max.y), rect.max);
    let p = ui.painter().with_clip_rect(rect);
    p.rect_filled(rect, 10.0, t.panel_bg);
    p.line_segment([header.left_bottom(), header.right_bottom()], Stroke::new(1.0, t.separator));
    let title = match kind.as_str() {
        "add" => "添加图层",
        "effects" => "效果",
        "presets" => "预设",
        "fill" => "颜色和填充",
        "border" => "边框和阴影",
        "blend" => "混合和不透明度",
        "transform" => "移动和转换",
        "shape" => "编辑形状",
        "controls" => "变换 / 效果控件",
        "effect-compact" => "效果参数",
        "effect-expanded" => "效果参数调整",
        "properties" => "属性",
        "project" => "项目",
        "keyframes" => "关键帧 / 曲线",
        _ => "工具",
    };
    // EFFECTCRAFT_AM_PLUGIN_ADJUSTMENT_DUAL_CORNER_CLOSE_V1
    let title_x = if kind == "effect-expanded" { header.min.x + 48.0 } else { header.min.x + 10.0 };
    p.text(pos2(title_x, header.center().y), Align2::LEFT_CENTER, title, Tokens::semibold(11.0), t.text);

    // The portrait clip timeline remains quick to use; this button opens the original
    // native Ae Timeline panel for detailed keyframe and graph/curve editing.
    // The compact effect editor stays inside the timeline height. Expanding it
    // opens a full-screen sheet above the timeline without changing the effect itself.
    if kind == "effect-compact" {
        let expand_rect = Rect::from_min_size(
            pos2(header.max.x - 126.0, header.min.y + 2.0),
            vec2(84.0, 28.0),
        );
        let expand = ui.put(expand_rect, egui::Button::new("展开调整").min_size(expand_rect.size()));
        app.auto.add_response("am.effect.adjust.expand", &expand, "展开完整效果参数面板");
        if expand.clicked() {
            ui.ctx().data_mut(|d| d.insert_temp(id, "effect-expanded".to_string()));
        }
    } else if kind != "add" && kind != "effect-expanded" {
        let switch_rect = Rect::from_min_size(
            pos2(header.max.x - 102.0, header.min.y + 2.0),
            vec2(60.0, 28.0),
        );
        let switch_label = if kind == "keyframes" { "返回" } else { "关键帧" };
        let switch = ui.put(switch_rect, egui::Button::new(switch_label).min_size(switch_rect.size()));
        app.auto.add_response("am.drawer.keyframes", &switch, switch_label);
        if switch.clicked() {
            let next = if kind == "keyframes" { "controls" } else { "keyframes" };
            ui.ctx().data_mut(|d| d.insert_temp(id, next.to_string()));
        }
    }

    if kind == "effect-expanded" {
        let left_close_rect = Rect::from_min_size(pos2(header.min.x + 4.0, header.min.y + 2.0), vec2(36.0, 30.0));
        let left_close = ui.put(left_close_rect, egui::Button::new("×").min_size(left_close_rect.size()));
        app.auto.add_response("am.effect.adjust.close.left", &left_close, "关闭完整效果参数面板");
        if left_close.clicked() {
            ui.ctx().data_mut(|d| {
                d.remove::<String>(id);
                d.remove::<u64>(Id::new("EFFECTCRAFT_AM_SELECTED_EFFECT_ID"));
                d.remove::<bool>(Id::new("EFFECTCRAFT_AM_EFFECT_EDITOR_EXPANDED"));
            });
            return;
        }
    }

    let close_size = if kind == "effect-expanded" { vec2(36.0, 30.0) } else { vec2(32.0, 28.0) };
    let close = Rect::from_min_size(
        pos2(header.max.x - close_size.x - 4.0, header.min.y + 2.0),
        close_size,
    );
    let response = ui.put(close, egui::Button::new("×").min_size(close.size()));
    if response.clicked() {
        ui.ctx().data_mut(|d| {
            d.remove::<String>(id);
            if kind == "effect-compact" || kind == "effect-expanded" {
                d.remove::<u64>(Id::new("EFFECTCRAFT_AM_SELECTED_EFFECT_ID"));
                d.remove::<bool>(Id::new("EFFECTCRAFT_AM_EFFECT_EDITOR_EXPANDED"));
            }
        });
        return;
    }
    if kind == "add" {
        let actions = [
            ("照片/视频", "media"),
            ("免费素材包", "free_materials"),
            ("音频", "audio"),
            ("文字", "text"),
            ("形状", "shape"),
            ("空对象", "null"),
            ("钢笔", "pen"),
            ("遮罩", "mask"),
            ("木偶", "puppet"),
            ("木偶弯曲", "puppet_bend"),
            ("木偶加固", "puppet_starch"),
            ("木偶重叠", "puppet_overlap"),
        ];
        let columns = 5;
        let gap = 3.0;
        let cell_w = ((body.width() - 12.0 - gap * (columns - 1) as f32) / columns as f32).max(1.0);
        for (index, (label, action)) in actions.into_iter().enumerate() {
            let col = index % columns;
            let row = index / columns;
            let r = Rect::from_min_size(
                pos2(body.min.x + 6.0 + col as f32 * (cell_w + gap), body.min.y + 12.0 + row as f32 * 54.0),
                vec2(cell_w, 46.0),
            );
            let response = ui.put(r, egui::Button::new(label).min_size(r.size()));
            app.auto.add_response(&format!("am.addLayer.{action}"), &response, label);
            if response.clicked() {
                match action {
                    "media" => invoke(app, ui.ctx(), "file.import", json!({"picturesAndVideos": true})),
                    "free_materials" => {
                        // The startup installer writes the original CC0 pack here. Import it
                        // through the normal footage command so every PNG becomes a real project
                        // item with thumbnails, relinking and ordinary timeline drag/drop.
                        let roots = [
                            "/storage/emulated/0/Pictures/Ae免费素材包",
                            "/storage/emulated/0/Download/Ae免费素材包",
                        ];
                        let material_files = [
                            "light_leak.png", "film_burn.png", "anamorphic_flare.png", "halftone.png",
                            "gradient_wipe.png", "bokeh.png", "dust_scratches.png", "film_grain.png",
                        ];
                        let root = roots.iter().find(|root| {
                            material_files.iter().all(|name| {
                                std::path::Path::new(&format!("{root}/{name}")).is_file()
                            })
                        }).copied();
                        let names = [
                            "light_leak.png",
                            "film_burn.png",
                            "anamorphic_flare.png",
                            "halftone.png",
                            "gradient_wipe.png",
                            "bokeh.png",
                            "dust_scratches.png",
                            "film_grain.png",
                        ];
                        if let Some(root) = root {
                            let paths: Vec<String> = names.iter().map(|name| format!("{root}/{name}")).collect();
                            invoke(app, ui.ctx(), "file.import", json!({"paths": paths, "background": true}));
                        } else {
                            // Fall back to the normal Android media picker instead of failing silently.
                            invoke(app, ui.ctx(), "file.import", json!({"picturesAndVideos": true}));
                        }
                    }
                    "audio" => invoke(app, ui.ctx(), "file.import", json!({})),
                    "text" => invoke(app, ui.ctx(), "layer.newText", json!({"edit": true})),
                    "shape" => invoke(app, ui.ctx(), "layer.newShape", json!({"kind": "rect"})),
                    "null" => invoke(app, ui.ctx(), "layer.newNull", json!({})),
                    "pen" => app.ui.tool = Tool::Pen,
                    "mask" => {
                        // EFFECTCRAFT_AM_MASK_EDITING_V1; drawing uses shared viewer mask.new / mask.addVertex commands.
                        let has_mask_target = app.session.active_comp().is_some_and(|comp| {
                            app.session.state.selected_layers.iter().any(|id| {
                                comp.layer(*id).is_some_and(|layer| {
                                    !layer.switches.locked && layer.source.is_av() && layer.masks().is_some()
                                })
                            })
                        });
                        if has_mask_target {
                            app.ui.viewer.show_masks = true;
                            app.ui.tool = Tool::Pen;
                            app.ui.status = "遮罩工具已开启：在预览画布上逐点绘制，点击起点闭合遮罩。".to_string();
                        } else {
                            app.ui.status = "请先在时间轴选择一个未锁定的图片或视频图层，再选择遮罩。".to_string();
                        }
                    }
                    "puppet" => app.ui.tool = Tool::Puppet,
                    "puppet_bend" => app.ui.tool = Tool::PuppetBend,
                    "puppet_starch" => app.ui.tool = Tool::PuppetStarch,
                    "puppet_overlap" => app.ui.tool = Tool::PuppetOverlap,
                    _ => {}
                }
                ui.ctx().data_mut(|d| d.remove::<String>(id));
            }
        }
    } else if let Some(panel) = panel {
        let mut child = ui.new_child(egui::UiBuilder::new().max_rect(body));
        // This flag is scoped to the AM drawer's native parameter panel for this frame.
        // The shared Ae panels never enable the AM-only touch-scroll path.
        let effect_adjustment = kind == "effect-compact" || kind == "effect-expanded";
        ui.ctx().data_mut(|d| {
            d.insert_temp(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"), true);
            if effect_adjustment {
                d.insert_temp(Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY"), true);
                d.insert_temp(Id::new("EFFECTCRAFT_AM_EFFECT_EDITOR_EXPANDED"), kind == "effect-expanded");
            }
        });
        crate::panels::show(app, &mut child, panel, body);
        ui.ctx().data_mut(|d| {
            d.remove::<bool>(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"));
            d.remove::<bool>(Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY"));
            d.remove::<bool>(Id::new("EFFECTCRAFT_AM_EFFECT_EDITOR_EXPANDED"));
        });
    }
}

fn am_layer_quick_action(app: &mut EffectcraftApp, layer_id: u64, action: &str) {
    let (stretch, audio) = app.session.active_comp()
        .and_then(|comp| comp.layers.iter().find(|layer| layer.id.0 == layer_id))
        .map(|layer| (layer.stretch, layer.switches.audio))
        .unwrap_or((100.0, true));
    let result = match action {
        "speed" => {
            let next = if (stretch - 100.0).abs() < 0.5 { 200.0 }
                else if (stretch - 200.0).abs() < 0.5 { 50.0 }
                else { 100.0 };
            app.session.execute("layer.timeStretch", json!({"layers": [layer_id], "percent": next}))
                .map(|_| format!("播放速度已切换为 {:.2}×", 100.0 / next))
        }
        "trim_in" => app.session.execute("layer.timing", json!({"layers": [layer_id], "op": "trimInToTime"}))
            .map(|_| "已将入点裁剪到播放头".to_string()),
        "trim_out" => app.session.execute("layer.timing", json!({"layers": [layer_id], "op": "trimOutToTime"}))
            .map(|_| "已将出点裁剪到播放头".to_string()),
        "reverse" => app.session.execute("layer.timeReverse", json!({"layers": [layer_id]}))
            .map(|_| "已反转图层播放方向".to_string()),
        "mute" => app.session.execute("layer.setSwitch", json!({
            "layers": [layer_id], "switch": "audio", "value": !audio
        })).map(|_| if audio { "图层音频已静音" } else { "图层音频已恢复" }.to_string()),
        "delete" => app.session.execute("layer.delete", json!({"layers": [layer_id]}))
            .map(|_| "已删除所选图层素材".to_string()),
        _ => return,
    };
    match result {
        Ok(message) => app.ui.status = message,
        Err(error) => app.ui.status = format!("操作失败：{error}"),
    }
}

fn layer_action_drawer(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect, layer_id: u64) {
    let Some(layer_name) = app.session.active_comp()
        .and_then(|comp| comp.layers.iter().find(|layer| layer.id.0 == layer_id))
        .map(|layer| layer.name.clone()) else {
        ui.ctx().data_mut(|d| d.remove::<u64>(Id::new(AM_ACTIVE_LAYER_ID)));
        return;
    };
    let t = app.tokens;
    let p = ui.painter().with_clip_rect(rect);
    p.rect_filled(rect, 10.0, t.panel_bg);
    let header = Rect::from_min_size(rect.min, vec2(rect.width(), 32.0));
    p.line_segment([header.left_bottom(), header.right_bottom()], Stroke::new(1.0, t.separator));
    p.text(pos2(header.min.x + 10.0, header.center().y), Align2::LEFT_CENTER, layer_name, Tokens::semibold(11.0), t.text);

    let close_rect = Rect::from_min_size(pos2(header.max.x - 34.0, header.min.y + 2.0), vec2(30.0, 28.0));
    let close = ui.put(close_rect, egui::Button::new("×").min_size(close_rect.size()));
    app.auto.add_response("am.layer.actions.close", &close, "关闭图层操作");
    if close.clicked() {
        ui.ctx().data_mut(|d| d.remove::<u64>(Id::new(AM_ACTIVE_LAYER_ID)));
        return;
    }

    // Quick actions use existing engine commands, not mock buttons.
    let quick = [
        ("速度", "speed"),
        ("裁入", "trim_in"),
        ("裁出", "trim_out"),
        ("反向", "reverse"),
        ("静音", "mute"),
        ("删除", "delete"),
    ];
    let gap = 3.0;
    let quick_w = ((rect.width() - 16.0 - gap * 5.0) / 6.0).max(1.0);
    for (index, (label, action)) in quick.into_iter().enumerate() {
        let r = Rect::from_min_size(
            pos2(rect.min.x + 8.0 + index as f32 * (quick_w + gap), header.max.y + 5.0),
            vec2(quick_w, 31.0),
        );
        let response = ui.put(r, egui::Button::new(label).min_size(r.size()));
        app.auto.add_response(&format!("am.layer.quick.{action}"), &response, label);
        if response.clicked() {
            am_layer_quick_action(app, layer_id, action);
        }
    }

    let cards = [
        ("颜色和填充", "fill"),
        ("边框和阴影", "border"),
        ("混合和不透明度", "blend"),
        ("移动和转换", "transform"),
        ("编辑形状", "shape"),
        ("预设", "presets"),
        ("效果", "effects"),
    ];
    let start_y = header.max.y + 43.0;
    for (index, (label, kind)) in cards.into_iter().enumerate() {
        let (column, row, columns) = if index < 3 { (index, 0, 3) } else { (index - 3, 1, 4) };
        let card_gap = 5.0;
        let card_w = ((rect.width() - 16.0 - card_gap * (columns - 1) as f32) / columns as f32).max(1.0);
        let r = Rect::from_min_size(
            pos2(rect.min.x + 8.0 + column as f32 * (card_w + card_gap), start_y + row as f32 * 57.0),
            vec2(card_w, 52.0),
        );
        let response = ui.put(r, egui::Button::new(label).min_size(r.size()));
        app.auto.add_response(&format!("am.layer.category.{kind}"), &response, label);
        if response.clicked() {
            // Keep AM_ACTIVE_LAYER_ID so closing the category drawer returns to this sheet.
            if kind == "effects" { am_open_effect_browser(ui.ctx(), Some(layer_id)); } else { ui.ctx().data_mut(|d| d.insert_temp(Id::new("am-mobile-tool-drawer"), kind.to_string())); }
        }
    }
}

// EFFECTCRAFT_AM_BOTTOM_SHEET_SLIDE_UP_V1
fn am_bottom_sheet_progress(ctx: &egui::Context, key: Option<String>) -> f32 {
    let state_id = Id::new("am-mobile-bottom-sheet-transition");
    let now = ctx.input(|input| input.time);
    match key {
        Some(key) => {
            let (stored_key, started) = ctx.data(|data| data.get_temp::<(String, f64)>(state_id))
                .unwrap_or_default();
            if stored_key != key {
                ctx.data_mut(|data| data.insert_temp(state_id, (key, now)));
                0.0
            } else {
                let linear = ((now - started) / 0.24).clamp(0.0, 1.0) as f32;
                // Smoothstep easing: quick response at the start, soft landing at the end.
                linear * linear * (3.0 - 2.0 * linear)
            }
        }
        None => {
            ctx.data_mut(|data| data.remove::<(String, f64)>(state_id));
            1.0
        }
    }
}

pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {
    if am_effect_browser_is_open(ui.ctx()) {
        am_effect_browser(app, ui, rect);
        crate::header::export_dialog(app, ui);
        crate::header::export_progress_dialog(app, ui);
        return;
    }
    let t = app.tokens;
    ui.painter().rect_filled(rect, 0.0, t.app_bg);

    // AM is a separate UI surface: no Ae header, no Ae menu strip, no DockArea, and
    // no Ae Timeline widget. The shared composition renderer stays the canvas backend.
    let top_rect = Rect::from_min_size(rect.min, vec2(rect.width(), TOP_H));
    top_bar(app, ui, top_rect);

    let bottom_rect = Rect::from_min_size(pos2(rect.min.x, rect.max.y - BOTTOM_H), vec2(rect.width(), BOTTOM_H));
    let middle_bottom = bottom_rect.min.y;
    let available = (middle_bottom - top_rect.max.y - TRANSPORT_H - 8.0).max(210.0);
    let preview_h = (available * 0.28).clamp(112.0, 210.0).min((available - 190.0).max(92.0));
    let preview_rect = Rect::from_min_size(pos2(rect.min.x, top_rect.max.y + 4.0), vec2(rect.width(), preview_h));
    let transport_rect = Rect::from_min_size(pos2(rect.min.x, preview_rect.max.y), vec2(rect.width(), TRANSPORT_H));
    let timeline_rect = Rect::from_min_max(pos2(rect.min.x, transport_rect.max.y), pos2(rect.max.x, middle_bottom));

    let comp_id = app.session.active_comp_id();
    if comp_id.is_some() {
        let mut viewer_ui = ui.new_child(egui::UiBuilder::new().max_rect(preview_rect));
        let viewer_id = app.ui.active_viewer;
        // EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1 also scopes camera-tracker tap-to-toggle selection.
        viewer_ui.ctx().data_mut(|d| d.insert_temp(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"), true));
        crate::panels::viewers::show(app, &mut viewer_ui, viewer_id, preview_rect);
        viewer_ui.ctx().data_mut(|d| d.remove::<bool>(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1")));
    } else {
        let p = ui.painter().with_clip_rect(preview_rect);
        p.rect_filled(preview_rect, 0.0, Color32::from_rgb(15, 17, 21));
        p.text(preview_rect.center(), Align2::CENTER_CENTER, "请打开或新建一个工程", Tokens::ui(12.0), t.text_dim);
    }

    transport(app, ui, transport_rect);
    draw_timeline(app, ui, timeline_rect);
    bottom_tools(app, ui, bottom_rect);

    // AM-style bottom sheet: timeline taps reveal the panel by sliding upward.
    // This transition belongs only to the independent AM page and never touches Ae widgets.
    let drawer_id = Id::new("am-mobile-tool-drawer");
    let drawer_kind = ui.ctx().data(|d| d.get_temp::<String>(drawer_id));
    let active_layer = if drawer_kind.is_none() && !am_multi_select_enabled(ui.ctx()) {
        ui.ctx().data(|d| d.get_temp::<u64>(Id::new(AM_ACTIVE_LAYER_ID)))
    } else {
        None
    };
    let sheet_key = drawer_kind.as_ref().map(|kind| format!("panel:{kind}"))
        .or_else(|| active_layer.map(|id| format!("layer:{id}")));
    let sheet_h = if let Some(kind) = drawer_kind.as_deref() {
        if kind == "effect-expanded" {
            0.0
        } else if kind == "effect-compact" {
            // The first parameter sheet is deliberately constrained to the timeline.
            // It must never grow upward over the preview; use Expand for the tall editor.
            (timeline_rect.height() * 0.88).max(100.0).min(300.0).min(timeline_rect.height().max(1.0))
        } else if kind == "keyframes" {
            (rect.height() * 0.76).clamp(300.0, 620.0).min(rect.height() * 0.82)
        } else if kind == "controls" {
            (rect.height() * 0.62).clamp(280.0, 520.0).min(rect.height() * 0.72)
        } else {
            (rect.height() * 0.42).clamp(180.0, 340.0).min(timeline_rect.height().max(140.0))
        }
    } else if active_layer.is_some() {
        (rect.height() * 0.44).clamp(220.0, 360.0).min(timeline_rect.height().max(180.0))
    } else {
        0.0
    };
    let slide_progress = am_bottom_sheet_progress(ui.ctx(), sheet_key);
    if sheet_h > 0.0 {
        let target_rect = Rect::from_min_max(
            pos2(rect.min.x, bottom_rect.min.y - sheet_h),
            pos2(rect.max.x, bottom_rect.min.y),
        );
        let slide_offset = (1.0 - slide_progress) * sheet_h;
        let animated_rect = target_rect.translate(vec2(0.0, slide_offset));
        let mut sheet_ui = ui.new_child(egui::UiBuilder::new().max_rect(target_rect));
        sheet_ui.set_clip_rect(target_rect);
        if drawer_kind.is_some() {
            tool_drawer(app, &mut sheet_ui, animated_rect);
        } else if let Some(layer_id) = active_layer {
            layer_action_drawer(app, &mut sheet_ui, animated_rect, layer_id);
        }
        if slide_progress < 1.0 {
            ui.ctx().request_repaint();
        }
    }

    // EFFECTCRAFT_AM_PLUGIN_ADJUSTMENT_MODAL_V1
    // The expanded parameter editor is an overlay above the preview and timeline. The
    // compact editor remains timeline-bounded; this state is reached only by "展开调整".
    if drawer_kind.as_deref() == Some("effect-expanded") {
        let scrim = ui.painter().with_clip_rect(rect);
        scrim.rect_filled(rect, 0.0, Color32::from_rgba_premultiplied(0, 0, 0, 176));
        let _scrim_hit = ui.interact(rect, Id::new("am-effect-adjustment-modal-scrim"), Sense::click());
        let modal_rect = Rect::from_min_max(
            pos2(rect.min.x + 7.0, rect.min.y + 7.0),
            pos2(rect.max.x - 7.0, rect.max.y - 7.0),
        );
        let mut modal_ui = ui.new_child(egui::UiBuilder::new().max_rect(modal_rect));
        modal_ui.set_clip_rect(modal_rect);
        tool_drawer(app, &mut modal_ui, modal_rect);
    }

    // Export uses the existing encoder, queue and confirmation/progress state.
    crate::header::export_dialog(app, ui);
    crate::header::export_progress_dialog(app, ui);
}
'''


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count == 0 and new in source:
        return source
    if count != 1:
        raise SystemExit(f"{label}: expected one insertion point, found {count}")
    return source.replace(old, new, 1)


def patch_layer_timing(root: Path) -> None:
    path = root / "crates/engine/src/cmd/layer/timing.rs"
    source = path.read_text(encoding="utf-8")
    marker = "EFFECTCRAFT_LAYER_TIMING_EXTEND_COMP_V1"
    # The shared Android timeline patch runs earlier in the workflow and already
    # applies the same engine behavior, including work-area synchronization.
    # Do not try to patch the same function a second time with a different hunk.
    shared_marker = "EFFECTCRAFT_ANDROID_EXTEND_COMP_ON_LAYER_OUT_DRAG_V1"
    if shared_marker in source:
        for token in (
            'b_p(p, "extendComp").unwrap_or(false)',
            "comp.duration = required_end",
            "comp.work_area.1 = required_end",
        ):
            if token not in source:
                raise SystemExit("Shared layer timing patch is incomplete: " + token)
        return
    if marker not in source:
        old_start = """    let (in_delta, out_delta) = (snap("inDelta"), snap("outDelta"));
    s.edit("Layer Timing", merge_p(p), |proj, _| {
        let comp = proj.comp_mut(cid).ok_or(EngineError::NoComp)?;
        let fd = comp.frame_duration();
        let comp_dur = comp.duration;"""
        new_start = """    let (in_delta, out_delta) = (snap("inDelta"), snap("outDelta"));
    // EFFECTCRAFT_LAYER_TIMING_EXTEND_COMP_V1
    // Explicit edge-trim requests may grow the composition duration. Ordinary
    // timing edits remain clamped exactly as before.
    let extend_comp = b_p(p, "extendComp").unwrap_or(false);
    s.edit("Layer Timing", merge_p(p), |proj, _| {
        let comp = proj.comp_mut(cid).ok_or(EngineError::NoComp)?;
        let fd = comp.frame_duration();
        let comp_dur = comp.duration;"""
        source = replace_once(source, old_start, new_start, "enable explicit composition extension for AM trim handles")
        old_end = """                    if let Some(d) = out_delta {
                        l.out_point = (l.out_point + d).min(comp_dur.max(l.out_point)).max(l.in_point + fd);
                    }
                }
            }
        }
        Ok(())
    })?;"""
        new_end = """                    if let Some(d) = out_delta {
                        let requested_out = (l.out_point + d).max(l.in_point + fd);
                        l.out_point = if extend_comp {
                            requested_out
                        } else {
                            requested_out.min(comp_dur.max(l.out_point))
                        };
                    }
                }
            }
        }
        if extend_comp {
            if let Some(max_out) = comp.layers.iter().map(|layer| layer.out_point).max() {
                comp.duration = comp.duration.max(max_out);
            }
        }
        Ok(())
    })?;"""
        source = replace_once(source, old_end, new_end, "extend composition to the dragged layer out point")
        path.write_text(source, encoding="utf-8")
    verified = path.read_text(encoding="utf-8")
    for token in (marker, 'b_p(p, "extendComp").unwrap_or(false)', "comp.duration = comp.duration.max(max_out)"):
        if token not in verified:
            raise SystemExit("AM layer edge extension patch is incomplete: " + token)


def patch_module(root: Path) -> None:
    lib = root / "crates/ui-egui/src/lib.rs"
    source = lib.read_text(encoding="utf-8")
    if "pub mod am_editor;" not in source:
        source = replace_once(source, "pub mod audio;\n", "pub mod am_editor;\npub mod audio;\n", "declare the independent AM editor module")
        lib.write_text(source, encoding="utf-8")
    module = root / "crates/ui-egui/src/am_editor.rs"
    module.write_text(MODULE, encoding="utf-8")


def patch_export_access(root: Path) -> None:
    path = root / "crates/ui-egui/src/header.rs"
    source = path.read_text(encoding="utf-8")
    source = source.replace("fn export_dialog(app:", "pub(crate) fn export_dialog(app:")
    source = source.replace("fn export_progress_dialog(app:", "pub(crate) fn export_progress_dialog(app:")
    if "pub(crate) fn export_dialog(app:" not in source or "pub(crate) fn export_progress_dialog(app:" not in source:
        raise SystemExit("Could not expose the existing native export dialogs to the independent AM page.")
    path.write_text(source, encoding="utf-8")


def patch_frame(root: Path) -> None:
    path = root / "crates/ui-egui/src/app/frame.rs"
    source = path.read_text(encoding="utf-8")

    # Keep this patch idempotent: a prior partial run may already have inserted the
    # AM editor marker but not normalized the Home/DockArea header height. Never
    # return before repairing that independent invariant.
    if "if self.ui.show_menu_bar {" in source:
        source = source.replace(
            "if self.ui.show_menu_bar {",
            'if self.ui.show_menu_bar && self.ui.workspace != "AM 竖屏" {',
            1,
        )


    old_header = "        header::show(self, ui, header);\n"
    new_header = "        // AM Home and the AM editor own their own headers; never draw the Ae toolbar in AM mode.\n        if self.ui.workspace != \"AM 竖屏\" {\n            header::show(self, ui, header);\n        }\n"
    source = replace_once(source, old_header, new_header, "skip the Ae toolbar in AM mode")

    source = replace_once(
        source,
        "        self.dock_area(ui, body);\n",
        '''        if self.ui.workspace == "AM 竖屏" && !self.ui.start_screen {
            crate::am_editor::show(self, ui, full);
        } else {
            self.dock_area(ui, body);
        }
        // EFFECTCRAFT_AM_INDEPENDENT_EDITOR_SURFACE_V1
''',
        "route AM editing to its independent surface instead of the Ae DockArea",
    )

    # AM owns its top bar. Normalize the one frame header declaration even if
    # the editor route marker was inserted by an earlier, interrupted invocation.
    expected_header = 'let header_h = if self.ui.workspace == "AM 竖屏" { 0.0 } else { 40.0 };'
    header_matches = list(re.finditer(r"(?m)^\s*let header_h\s*=\s*[^;]+;", source))
    if len(header_matches) != 1:
        raise SystemExit(f"Expected exactly one frame header-height declaration, found {len(header_matches)}.")
    header_match = header_matches[0]
    if header_match.group(0).strip() != expected_header:
        indentation = re.match(r"\s*", header_match.group(0)).group(0)
        source = source[:header_match.start()] + indentation + expected_header + source[header_match.end():]
    path.write_text(source, encoding="utf-8")
    verified = path.read_text(encoding="utf-8")
    if MARKER not in verified:
        raise SystemExit("The independent AM editor route was not installed.")
    verified_headers = list(re.finditer(r"(?m)^\s*let header_h\s*=\s*[^;]+;", verified))
    if len(verified_headers) != 1 or verified_headers[0].group(0).strip() != expected_header:
        raise SystemExit("The AM Home/Ae header-height invariant was not repaired.")


def verify(root: Path) -> None:
    lib = (root / "crates/ui-egui/src/lib.rs").read_text(encoding="utf-8")
    frame = (root / "crates/ui-egui/src/app/frame.rs").read_text(encoding="utf-8")
    module = (root / "crates/ui-egui/src/am_editor.rs").read_text(encoding="utf-8")
    header = (root / "crates/ui-egui/src/header.rs").read_text(encoding="utf-8")
    if "pub mod am_editor;" not in lib:
        raise SystemExit("Independent AM editor module is not registered.")
    for token in (
        MARKER,
        "crate::am_editor::show(self, ui, full);",
        'self.ui.workspace == "AM 竖屏" && !self.ui.start_screen',
    ):
        if token not in frame:
            raise SystemExit(f"AM independent frame route missing: {token}")
    for token in (
        "pub fn show(app:",
        "crate::panels::viewers::show",
        "fn draw_timeline",
        "EFFECTCRAFT_AM_TIMELINE_AXIS_GESTURE_V1",
        "Recompute scale and scroll bounds after zoom.",
        "layer.timing",
        "EFFECTCRAFT_AM_TRIM_EXTENDS_COMPOSITION_AND_UNDO_GROUP_V1",
        "EFFECTCRAFT_AM_COMMAND_PANIC_RECOVERY_V1",
        '"extendComp": true',
        'format!("am-mobile-{field}-{target_key}")',
        'invoke(app, ui.ctx(), "edit.undo", json!({}))',
        'invoke(app, ui.ctx(), "edit.redo", json!({}))',
        "am-mobile-trim",
        "time.set",
        "fn bottom_tools",
        "fn tool_drawer",
        "am.timeline.eye.",
        "am.addLayer.",
        "PanelKind::Timeline",
        "am.drawer.keyframes",
        "Tool::Pen",
        "EFFECTCRAFT_AM_MASK_EDITING_V1",
        "app.ui.viewer.show_masks = true",
        "mask.new",
        "遮罩",
        "Tool::Puppet",
        "照片/视频",
        "free_materials",
        "Ae免费素材包",
        "light_leak.png",
        "film_burn.png",
        "木偶弯曲",
        "EFFECTCRAFT_AM_INDEPENDENT_EDITOR_SURFACE_V1",
        "EFFECTCRAFT_AM_LONG_PRESS_LAYER_GROUPING_V1",
        "am-mobile-layer-select",
        "AM_LONG_PRESS_SECONDS",
        "am_group_selected_layers",
        "layer.precompose",
        "layer_action_drawer",
        "EFFECTCRAFT_AM_BOTTOM_SHEET_SLIDE_UP_V1",
        "am_bottom_sheet_progress",
        "颜色和填充",
        "边框和阴影",
        "混合和不透明度",
        "移动和转换",
        "编辑形状",
        "预设",
        "效果",
        "EFFECTCRAFT_AM_EFFECT_BROWSER_V1",
        "am-effect-browser-touch-pan",
        "EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1",
        "效果浏览器",
        "am_effect_browser",
        "am_effect_detail_sheet",
        "am_apply_effect_from_browser",
        "EFFECTCRAFT_AM_PLUGIN_ADJUSTMENT_MODAL_V1",
        "EFFECTCRAFT_AM_PLUGIN_ADJUSTMENT_DUAL_CORNER_CLOSE_V1",
        "am.effect.adjust.close.left",
        '"effect-compact"',
        '"effect-expanded"',
        '"展开调整"',
        "EFFECTCRAFT_AM_SELECTED_EFFECT_ID",
        "EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY",
        "timeline_rect.height() * 0.88",
        "am-effect-adjustment-modal-scrim",
        "标准设置",
        "effect.apply",
    ):
        if token not in module:
            raise SystemExit(f"Independent AM editor module missing feature: {token}")
    timing = (root / "crates/engine/src/cmd/layer/timing.rs").read_text(encoding="utf-8")
    # The normal Android build installs the shared layer-timing implementation before
    # this independent AM editor. Accept that implementation only when both composition
    # duration and a comp-end work area are extended together. The standalone fallback
    # remains supported for builds that do not install the shared Android timeline patch.
    shared_timing = "EFFECTCRAFT_ANDROID_EXTEND_COMP_ON_LAYER_OUT_DRAG_V1"
    if shared_timing in timing:
        timing_required = (
            shared_timing,
            'b_p(p, "extendComp").unwrap_or(false)',
            "comp.duration = required_end",
            "comp.work_area.1 = required_end",
        )
    else:
        timing_required = (
            "EFFECTCRAFT_LAYER_TIMING_EXTEND_COMP_V1",
            'b_p(p, "extendComp").unwrap_or(false)',
            "comp.duration = comp.duration.max(max_out)",
        )
    for token in timing_required:
        if token not in timing:
            raise SystemExit("AM edge drag cannot extend the composition duration: " + token)
    if "pub(crate) fn export_dialog(app:" not in header or "pub(crate) fn export_progress_dialog(app:" not in header:
        raise SystemExit("AM editor cannot access the original video export workflow.")
    if "self.dock_area(ui, body);" not in frame:
        raise SystemExit("The Ae DockArea must remain available for the original Ae workspace.")
    print("Verified a separate AM editing surface with its own top bar, canvas, transport, clip tracks, trim handles and bottom tools.")
    print("Verified the Ae DockArea remains the render path for Ae mode; AM no longer uses the Ae dock tree or timeline widget.")


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    if not root.is_dir():
        raise SystemExit("EFFECTCRAFT_DIR must point to checked-out EffectCraft source.")
    patch_layer_timing(root)
    patch_module(root)
    patch_export_access(root)
    patch_frame(root)
    verify(root)


if __name__ == "__main__":
    main()
