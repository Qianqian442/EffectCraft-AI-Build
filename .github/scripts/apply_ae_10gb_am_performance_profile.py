#!/usr/bin/env python3
"""Uncapped application RAM profile plus AM touch navigation and preview framing."""
from __future__ import annotations
import os
from pathlib import Path

MARKER = "EFFECTCRAFT_AE_MEMORY_PROFILE_UNCAPPED_V1"
def once(src: str, old: str, new: str, label: str) -> str:
    if new in src:
        return src
    n = src.count(old)
    if n != 1:
        raise SystemExit(f"{label}: expected one anchor, found {n}")
    return src.replace(old, new, 1)

def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"])
    am_path = root / "crates/ui-egui/src/am_editor.rs"
    frames_path = root / "crates/ui-egui/src/frames.rs"
    if not am_path.is_file() or not frames_path.is_file():
        raise SystemExit("AM editor or frame cache source is missing")
    am = am_path.read_text(encoding="utf-8")
    if MARKER not in am:
        am = once(am,
'''const AM_TIMELINE_CLIP_MOVE_HOLD_SECS: f64 = 0.42;''',
'''const AM_TIMELINE_CLIP_MOVE_HOLD_SECS: f64 = 0.42;
// EFFECTCRAFT_AM_TIMELINE_INERTIA_V1
const AM_TIMELINE_INERTIA_FRICTION: f32 = 6.2;
const AM_TIMELINE_INERTIA_MIN_SPEED: f32 = 18.0;
''', "timeline inertia constants")
        am = once(am,
'''    mode: TimelineGestureMode,
}''',
'''    mode: TimelineGestureMode,
    last_pos: egui::Pos2,
    last_time: f64,
    velocity_x: f32,
}

#[derive(Clone, Copy)]
struct TimelineInertia {
    velocity_px_s: f32,
    last_time: f64,
}

#[derive(Clone, Copy)]
struct EffectBrowserInertia {
    velocity_px_s: f32,
    last_time: f64,
}
''', "gesture state")
        am = once(am,
'''    let pan_state = Id::new("am-effect-browser-touch-pan-state");
    if pan.drag_started() {
        ui.ctx().data_mut(|d| d.insert_temp(pan_state, scroll.offset));
    }
    if pan.dragged() {
        if let Some(start_offset) = ui.ctx().data(|d| d.get_temp::<f32>(pan_state)) {
            scroll.offset = (start_offset - pan.drag_delta().y).max(0.0);
            ui.ctx().request_repaint();
        }
    }''',
'''    let pan_state = Id::new("am-effect-browser-touch-pan-state");
    let inertia_id = Id::new("am-effect-browser-scroll-inertia");
    if pan.drag_started() {
        let now = ui.input(|i| i.time);
        ui.ctx().data_mut(|d| {
            d.remove::<EffectBrowserInertia>(inertia_id);
            d.insert_temp(pan_state, (scroll.offset, now));
        });
    }
    if pan.dragged() {
        if let Some((start_offset, _)) = ui.ctx().data(|d| d.get_temp::<(f32, f64)>(pan_state)) {
            scroll.offset = (start_offset - pan.drag_delta().y).max(0.0);
            ui.ctx().request_repaint();
        }
    }''', "effect browser pan state")
        am = once(am,
'''        let delta = ui.input(|i| i.smooth_scroll_delta.y);
        if delta.abs() > 0.0 {
            scroll.offset = (scroll.offset - delta).max(0.0);
            ui.ctx().request_repaint();
        }
    }
    if pan.drag_stopped() {
        ui.ctx().data_mut(|d| d.remove::<f32>(pan_state));
    }''',
'''        let delta = ui.input(|i| i.smooth_scroll_delta.y);
        if delta.abs() > 0.0 {
            scroll.offset = (scroll.offset - delta).max(0.0);
            ui.ctx().data_mut(|d| d.remove::<EffectBrowserInertia>(inertia_id));
            ui.ctx().request_repaint();
        }
    }
    if pan.drag_stopped() {
        let now = ui.input(|i| i.time);
        if let Some((_, started)) = ui.ctx().data(|d| d.get_temp::<(f32, f64)>(pan_state)) {
            let elapsed = (now - started).clamp(0.04, 0.8) as f32;
            let velocity = -pan.drag_delta().y / elapsed;
            if velocity.abs() > 45.0 {
                ui.ctx().data_mut(|d| d.insert_temp(inertia_id, EffectBrowserInertia { velocity_px_s: velocity, last_time: now }));
            }
        }
        ui.ctx().data_mut(|d| d.remove::<(f32, f64)>(pan_state));
    }
    if let Some(mut inertia) = ui.ctx().data(|d| d.get_temp::<EffectBrowserInertia>(inertia_id)) {
        let now = ui.input(|i| i.time);
        let dt = (now - inertia.last_time).clamp(0.0, 0.05) as f32;
        if dt > 0.0 {
            scroll.offset = (scroll.offset + inertia.velocity_px_s * dt).max(0.0);
            inertia.velocity_px_s *= (-7.5 * dt).exp();
            inertia.last_time = now;
            if inertia.velocity_px_s.abs() < 16.0 || scroll.offset <= 0.0 {
                ui.ctx().data_mut(|d| d.remove::<EffectBrowserInertia>(inertia_id));
            } else {
                ui.ctx().data_mut(|d| d.insert_temp(inertia_id, inertia));
                ui.ctx().request_repaint_after(std::time::Duration::from_millis(16));
            }
        }
    }''', "effect browser inertia")
        if "EFFECTCRAFT_AM_TIMELINE_LAYER_REORDER_V1" not in am:
            am = once(am,
'''        if let Some(origin) = ui.input(|i| i.pointer.press_origin()).filter(|pt| tracks.contains(*pt)) {
            let row_index = ((origin.y - content.min.y + view.scroll_y) / ROW_H).floor() as usize;
            let row_layer = comp.layers.get(row_index);''',
'''        // Start a viewport pan from the blank/name portion of the left track header too.
        // The eye and layer-color controls remain independently tappable.
        if let Some(origin) = ui.input(|i| i.pointer.press_origin()).filter(|pt| {
            tracks.contains(*pt) || (labels.contains(*pt) && pt.x >= labels.min.x + 42.0)
        }) {
            let row_index = ((origin.y - content.min.y + view.scroll_y) / ROW_H).floor() as usize;
            let row_layer = tracks.contains(origin).then(|| comp.layers.get(row_index)).flatten();''', "timeline pan hit region")
        am = once(am,
'''                        clip_layer,
                        mode: TimelineGestureMode::Undecided,
                    });''',
'''                        clip_layer,
                        mode: TimelineGestureMode::Undecided,
                        last_pos: origin,
                        last_time: gesture_now,
                        velocity_x: 0.0,
                    });''', "timeline gesture initialization")
        am = once(am,
'''            if let Some(current) = ui.input(|i| i.pointer.interact_pos()) {
                let delta = current - gesture.origin;
                match gesture.mode {''',
'''            if let Some(current) = ui.input(|i| i.pointer.interact_pos()) {
                let delta = current - gesture.origin;
                let sample_dt = (gesture_now - gesture.last_time).clamp(0.001, 0.08) as f32;
                if gesture.mode == TimelineGestureMode::PanX {
                    gesture.velocity_x = (current.x - gesture.last_pos.x) / sample_dt;
                }
                gesture.last_pos = current;
                gesture.last_time = gesture_now;
                match gesture.mode {''', "timeline velocity sampling")
        am = once(am,
'''    // Horizontal finger movement scrolls clips beneath the fixed playhead and updates''',
'''    if primary_released {
        if let Some(gesture) = ui.ctx().data(|d| d.get_temp::<TimelineGesture>(gesture_id)) {
            if gesture.mode == TimelineGestureMode::PanX && gesture.velocity_x.abs() > 65.0 {
                ui.ctx().data_mut(|d| d.insert_temp(
                    Id::new("am-independent-timeline-inertia"),
                    TimelineInertia { velocity_px_s: gesture.velocity_x, last_time: gesture_now },
                ));
            }
        }
        ui.ctx().data_mut(|d| d.remove::<TimelineGesture>(gesture_id));
    }
    let inertia_id = Id::new("am-independent-timeline-inertia");
    if timeline_touch_active {
        ui.ctx().data_mut(|d| d.remove::<TimelineInertia>(inertia_id));
    } else if let Some(mut inertia) = ui.ctx().data(|d| d.get_temp::<TimelineInertia>(inertia_id)) {
        let dt = (gesture_now - inertia.last_time).clamp(0.0, 0.05) as f32;
        if dt > 0.0 {
            let previous = view.start;
            view.start = (view.start - inertia.velocity_px_s as f64 * dt as f64 / pps).clamp(min_start, max_start);
            inertia.velocity_px_s *= (-AM_TIMELINE_INERTIA_FRICTION * dt).exp();
            inertia.last_time = gesture_now;
            if (view.start - previous).abs() < 0.000001 || inertia.velocity_px_s.abs() < AM_TIMELINE_INERTIA_MIN_SPEED {
                ui.ctx().data_mut(|d| d.remove::<TimelineInertia>(inertia_id));
            } else {
                ui.ctx().data_mut(|d| d.insert_temp(inertia_id, inertia));
                ui.ctx().request_repaint_after(std::time::Duration::from_millis(16));
            }
            let center_time = (view.start + center_offset_secs).clamp(0.0, duration);
            seek_to(app, center_time);
            timeline_pan_active = true;
        }
    }
    if timeline_pan_active {
        ui.ctx().request_repaint();
    }

    // Horizontal finger movement scrolls clips beneath the fixed playhead and updates''', "timeline inertia application")
        am = once(am,
'''const NAME_W: f32 = 88.0;''',
'''// The clip body already displays the media name; keep the left rail for visibility and color only.
const NAME_W: f32 = 52.0;''', "compact duplicate layer label rail")
        # EFFECTCRAFT_AM_VIEWPORT_RATIO_HEADER_V2: place the ratio control immediately left of Undo.
        am = once(am,
'''    let title_left = layout_rect.max.x + 7.0;
    let title_right = (undo_rect.min.x - 6.0).max(title_left);''',
'''    // EFFECTCRAFT_AM_VIEWPORT_RATIO_HEADER_V2
    let ratio_id = Id::new("am-preview-frame-ratio");
    let ratio_menu_id = Id::new("am-preview-frame-ratio-menu");
    let current_ratio = ui.ctx().data(|d| d.get_temp::<String>(ratio_id)).unwrap_or_else(|| "自适应".to_string());
    let ratio_rect = Rect::from_min_size(pos2(undo_rect.min.x - 58.0, rect.min.y + 7.0), vec2(52.0, 30.0));
    let ratio_button = button(ui, ratio_rect, &format!("{current_ratio} ▾"), "am-preview-ratio");
    app.auto.add_response("am.header.preview.ratio", &ratio_button, "调整预览画布比例");
    if ratio_button.clicked() {
        crate::widgets::open_popup(ui, ratio_menu_id);
    }
    let ratio_choices = vec![
        "自适应".to_string(), "16:9".to_string(), "9:16".to_string(),
        "4:3".to_string(), "3:4".to_string(), "1:1".to_string(), "2.39:1".to_string(),
    ];
    let current_index = ratio_choices.iter().position(|value| value == &current_ratio).unwrap_or(0);
    if let Some(choice) = crate::widgets::popup_menu(ui, ratio_menu_id, ratio_rect.left_bottom(), &ratio_choices, Some(current_index)) {
        if let Some(selected) = ratio_choices.get(choice).cloned() {
            ui.ctx().data_mut(|d| d.insert_temp(ratio_id, selected));
        }
    }
    let title_left = layout_rect.max.x + 7.0;
    let title_right = (ratio_rect.min.x - 6.0).max(title_left);''',
"move the ratio selector to the left of Undo");

        # EFFECTCRAFT_AM_PREVIEW_RATIO_LAYOUT_V2: resizing the preview bay moves playback and timeline together.
        am = once(am,
'''    let preview_h = (available * 0.28).clamp(112.0, 210.0).min((available - 190.0).max(92.0));
    let preview_rect = Rect::from_min_size(pos2(rect.min.x, top_rect.max.y + 4.0), vec2(rect.width(), preview_h));''',
'''    // EFFECTCRAFT_AM_PREVIEW_RATIO_LAYOUT_V2
    let ratio_label = ui.ctx().data(|d| d.get_temp::<String>(Id::new("am-preview-frame-ratio"))).unwrap_or_else(|| "自适应".to_string());
    let selected_aspect = match ratio_label.as_str() {
        "16:9" => Some(16.0 / 9.0),
        "9:16" => Some(9.0 / 16.0),
        "4:3" => Some(4.0 / 3.0),
        "3:4" => Some(3.0 / 4.0),
        "1:1" => Some(1.0),
        "2.39:1" => Some(2.39),
        _ => None,
    };
    let timeline_floor = (available * 0.16).clamp(120.0, 220.0);
    let max_preview_h = (available - timeline_floor).max(92.0);
    let preview_h = selected_aspect
        .map(|aspect| (rect.width() / aspect).min(max_preview_h))
        .unwrap_or_else(|| (available * 0.28).clamp(112.0, 210.0).min(max_preview_h))
        .max(92.0);
    let preview_rect = Rect::from_min_size(pos2(rect.min.x, top_rect.max.y + 4.0), vec2(rect.width(), preview_h));
    let viewer_rect = selected_aspect.map(|aspect| {
        let canvas_width = (preview_h * aspect).min(rect.width());
        Rect::from_center_size(preview_rect.center(), vec2(canvas_width, preview_h))
    }).unwrap_or(preview_rect);''',
"reflow the preview, playback bar and timeline from the selected aspect");
        am = once(am,
'''    let comp_id = app.session.active_comp_id();
    if comp_id.is_some() {
        let mut viewer_ui = ui.new_child(egui::UiBuilder::new().max_rect(preview_rect));
        let viewer_id = app.ui.active_viewer;
        // EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1 also scopes camera-tracker tap-to-toggle selection.
        viewer_ui.ctx().data_mut(|d| d.insert_temp(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"), true));
        crate::panels::viewers::show(app, &mut viewer_ui, viewer_id, preview_rect);''',
'''    let comp_id = app.session.active_comp_id();
    // EFFECTCRAFT_AM_PREVIEW_FRAME_RATIO_V1: viewer framing only; comp/source dimensions never change.
    // The preview bay stays separate; only the framed viewer area is resized.
    let preview_painter = ui.painter().with_clip_rect(preview_rect);
    preview_painter.rect_filled(preview_rect, 0.0, Color32::from_rgb(15, 17, 21));
    if comp_id.is_some() {
        let mut viewer_ui = ui.new_child(egui::UiBuilder::new().max_rect(viewer_rect));
        let viewer_id = app.ui.active_viewer;
        // Keep native mask editing and camera-tracker touch gestures scoped to this mobile viewer.
        viewer_ui.ctx().data_mut(|d| d.insert_temp(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"), true));
        crate::panels::viewers::show(app, &mut viewer_ui, viewer_id, viewer_rect);''',
"draw the native composition in the selected aspect window");
        am = once(am,
'''        let p = ui.painter().with_clip_rect(preview_rect);
        p.rect_filled(preview_rect, 0.0, Color32::from_rgb(15, 17, 21));
        p.text(preview_rect.center(), Align2::CENTER_CENTER, "请打开或新建一个工程", Tokens::ui(12.0), t.text_dim);
    }''',
'''        preview_painter.rect_filled(viewer_rect, 0.0, Color32::from_rgb(15, 17, 21));
        preview_painter.text(viewer_rect.center(), Align2::CENTER_CENTER, "请打开或新建一个工程", Tokens::ui(12.0), t.text_dim);
    }
    preview_painter.rect_stroke(viewer_rect, 0.0, Stroke::new(1.0, t.separator), egui::StrokeKind::Outside);''',
"keep empty viewer state inside the selected canvas");
        am = am.replace("EFFECTCRAFT_AM_TIMELINE_PAN_ANYWHERE_V1", "EFFECTCRAFT_AM_TIMELINE_PAN_ANYWHERE_V1\n// EFFECTCRAFT_AM_TIMELINE_INERTIA_V1")
        am = am.replace("EFFECTCRAFT_AM_EFFECT_BROWSER_TOUCH_SCROLL_V2", "EFFECTCRAFT_AM_EFFECT_BROWSER_TOUCH_SCROLL_V2\n    // EFFECTCRAFT_AM_EFFECT_BROWSER_INERTIA_V1")
        am = am.replace("EFFECTCRAFT_AM_PREVIEW_FRAME_RATIO_V1", "EFFECTCRAFT_AM_PREVIEW_FRAME_RATIO_V1")
        am = am.replace("EFFECTCRAFT_AM_TIMELINE_PAN_ANYWHERE_V1\n// EFFECTCRAFT_AM_TIMELINE_INERTIA_V1", "EFFECTCRAFT_AM_TIMELINE_PAN_ANYWHERE_V1\n// EFFECTCRAFT_AM_TIMELINE_INERTIA_V1")
        am = am.replace("EFFECTCRAFT_AM_TIMELINE_INERTIA_V1\n", "EFFECTCRAFT_AM_TIMELINE_INERTIA_V1\n", 1)
        am = am.replace("EFFECTCRAFT_AM_TIMELINE_INERTIA_V1", MARKER, 1)
        am_path.write_text(am, encoding="utf-8")
    frames = frames_path.read_text(encoding="utf-8")
    if "EFFECTCRAFT_AE_MEMORY_PROFILE_UNCAPPED_V1" not in frames:
        frames = once(frames,
'''const MAX_KEEPERS: usize = 64;''',
'''const MAX_KEEPERS: usize = 48;
// EFFECTCRAFT_AE_MEMORY_PROFILE_UNCAPPED_V1
// No minimum RAM requirement and no application-imposed CPU preview-cache ceiling.
// The cache follows the user's configured value; Android remains responsible for
// process memory pressure and the renderer falls back when GPU allocation fails.
const RAM_PREVIEW_DEFAULT_BUDGET: usize = usize::MAX;''', "uncapped RAM profile constants")
        frames = once(frames, "budget: 3 << 30, gpu_budget: GPU_BUDGET", "budget: RAM_PREVIEW_DEFAULT_BUDGET, gpu_budget: GPU_BUDGET", "uncapped CPU preview cache default")
        frames_path.write_text(frames, encoding="utf-8")
    print("Applied AM touch inertia and preview controls with no fixed application CPU RAM/cache ceiling.")
if __name__ == "__main__":
    main()
