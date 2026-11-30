#!/usr/bin/env python3
"""AM effect stack: paired reverse slide layers and direct vertical parameter scrubbing."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_AM_EFFECT_STACK_REVERSE_SLIDE_V1"
WIDGET_MARKER = "EFFECTCRAFT_AM_EFFECT_VALUE_VERTICAL_SCRUB_V1"

REVERSE_SLIDE = r'''
    // EFFECTCRAFT_AM_EFFECT_STACK_NAV_V1
    // EFFECTCRAFT_AM_EFFECT_STACK_REVERSE_SLIDE_V1
    if section == "effects" {
        let params_open = ctx.data(|d| d.get_temp::<bool>(Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_OPEN")).unwrap_or(false));
        // Both layers animate at the same time in opposite directions. The list's ScrollArea
        // keeps its stable id_salt, so its scroll offset survives opening/closing parameters.
        let progress = ctx.animate_value_with_time(
            Id::new("EFFECTCRAFT_AM_EFFECT_REVERSE_SLIDE"),
            if params_open { 1.0 } else { 0.0 },
            0.24,
        );
        let list_body = Rect::from_min_max(
            pos2(center.min.x + 3.0, center.min.y + 36.0),
            center.max,
        );
        if progress < 0.999 {
            let list_rect = list_body.translate(vec2(0.0, progress * list_body.height()));
            let items: Vec<(u64, String)> = app.session.active_comp()
                .and_then(|comp| comp.layers.iter().find(|layer| layer.id.0 == layer_id))
                .and_then(|layer| layer.effects())
                .map(|stack| stack.groups().filter_map(|g| {
                    if let effectcraft_engine::project::GroupKind::Effect { effect } = &g.kind {
                        Some((g.uid, crate::i18n::effects::group(effect, &g.name)))
                    } else { None }
                }).collect())
                .unwrap_or_default();
            let mut list = ui.new_child(egui::UiBuilder::new().max_rect(list_rect));
            egui::ScrollArea::vertical()
                .id_salt("am-effect-stack-list")
                .auto_shrink([false, false])
                .show(&mut list, |list_ui| {
                    if items.is_empty() {
                        list_ui.label("尚未添加效果");
                    }
                    for (uid, name) in &items {
                        let response = list_ui.add_sized(
                            [list_body.width() - 8.0, 42.0],
                            egui::Button::new(name),
                        );
                        app.auto.add_response(&format!("am.motion.effect.select.{uid}"), &response, name);
                        if response.clicked() {
                            ctx.data_mut(|d| {
                                d.insert_temp(Id::new("EFFECTCRAFT_AM_SELECTED_EFFECT_ID"), *uid);
                                d.insert_temp(Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_OPEN"), true);
                            });
                        }
                    }
                });
        }

        // The parameter sheet rises from the bottom while the effect stack moves down.
        if params_open || progress > 0.001 {
            let sheet_base = Rect::from_min_max(
                pos2(center.min.x + 3.0, center.min.y + 3.0),
                rect.max,
            );
            let params_rect = sheet_base.translate(vec2(0.0, (1.0 - progress) * sheet_base.height()));
            let header = Rect::from_min_size(params_rect.min, vec2(params_rect.width(), 34.0));
            let back = ui.put(
                Rect::from_min_size(pos2(header.min.x + 5.0, header.min.y + 3.0), vec2(118.0, 27.0)),
                egui::Button::new("‹ 返回效果列表"),
            );
            app.auto.add_response("am.motion.effect_params.back", &back, "向下收起参数面板，返回效果列表");
            if back.clicked() {
                ctx.data_mut(|d| d.insert_temp(Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_OPEN"), false));
            }
            // A downward swipe on the free part of the handle also dismisses the parameter layer.
            let swipe_area = Rect::from_min_max(
                pos2(header.min.x + 128.0, header.min.y),
                header.right_bottom(),
            );
            let swipe = ui.interact(swipe_area, Id::new("am-effect-params-dismiss-swipe"), Sense::drag());
            if swipe.dragged() && swipe.drag_delta().y > 34.0 {
                ctx.data_mut(|d| d.insert_temp(Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_OPEN"), false));
            }
            let controls_rect = Rect::from_min_max(pos2(params_rect.min.x, header.max.y), params_rect.max);
            ctx.data_mut(|d| {
                d.insert_temp(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"), true);
                d.insert_temp(Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY"), true);
            });
            // The AM parameter view owns exactly two shared keyframe actions in a fixed side rail.
            // The native property rows remain scrollable and no longer draw three controls per row.
            let rail_width = 42.0_f32.min((controls_rect.width() * 0.22).max(34.0));
            let rail = Rect::from_min_max(
                controls_rect.min,
                pos2(controls_rect.min.x + rail_width, controls_rect.max.y),
            );
            am_effect_parameter_keyframe_rail(app, ui, rail, layer_id, &ctx);
            let parameter_rect = Rect::from_min_max(pos2(rail.max.x + 1.0, controls_rect.min.y), controls_rect.max);
            let mut child = ui.new_child(egui::UiBuilder::new().max_rect(parameter_rect));
            crate::panels::show(app, &mut child, PanelKind::EffectControls, parameter_rect);
            ctx.data_mut(|d| {
                d.remove::<bool>(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"));
                d.remove::<bool>(Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY"));
            });
        }

        if progress < 0.001 && !params_open {
            let add = ui.put(
                Rect::from_min_size(pos2(footer.max.x - 105.0, footer.min.y + 5.0), vec2(98.0, 32.0)),
                egui::Button::new("＋ 加入效果"),
            );
            app.auto.add_response("am.motion.effects.add", &add, "打开效果浏览器");
            if add.clicked() {
                am_open_effect_browser(&ctx, Some(layer_id));
            }
            let back = ui.put(
                Rect::from_min_size(pos2(center.min.x + 5.0, center.min.y + 3.0), vec2(94.0, 28.0)),
                egui::Button::new("‹ 返回变换"),
            );
            app.auto.add_response("am.motion.effects.back", &back, "关闭效果面板并返回移动与变换");
            if back.clicked() {
                ctx.data_mut(|d| {
                    d.insert_temp(Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_OPEN"), false);
                    d.insert_temp(Id::new(AM_MOTION_TAB_ID), "transform".to_string());
                });
                section = "transform".into();
            }
        }
        return;
    }
'''

def replace_effect_view(source: str) -> str:
    if MARKER in source:
        return source
    start = source.find("    // EFFECTCRAFT_AM_EFFECT_STACK_NAV_V1")
    if start < 0:
        raise SystemExit("AM effect stack navigation anchor was not found")
    end = source.find("\n    let time = app.session.time();", start)
    if end < 0:
        raise SystemExit("AM transform workspace end anchor was not found")
    return source[:start] + REVERSE_SLIDE + source[end:]

// EFFECTCRAFT_AM_EFFECT_PARAMETER_SIDE_RAIL_V1
fn am_effect_keyframe_group_contains(group: &effectcraft_engine::project::PropGroup, uid: u64) -> bool {
    group.children.iter().any(|node| match node {
        effectcraft_engine::project::Node::Prop(prop) => prop.uid == uid,
        effectcraft_engine::project::Node::Group(child) => am_effect_keyframe_group_contains(child, uid),
    })
}

fn am_effect_parameter_keyframe_rail(
    app: &mut EffectcraftApp,
    ui: &mut egui::Ui,
    rail: Rect,
    layer_id: u64,
    ctx: &egui::Context,
) {
    let selected_effect_uid = ctx.data(|d| d.get_temp::<u64>(Id::new("EFFECTCRAFT_AM_SELECTED_EFFECT_ID")));
    let current_time = app.session.time();
    let selected: Vec<(u64, bool)> = app.session.active_comp()
        .and_then(|comp| {
            let layer = comp.layers.iter().find(|layer| layer.id.0 == layer_id)?;
            let effect_uid = selected_effect_uid?;
            let effect_group = layer.props.find_group(effect_uid)?;
            let half_frame = comp.frame_duration().0 / 2;
            Some(app.session.state.selected_props.iter().filter_map(|(selected_layer, uid)| {
                if selected_layer.0 != layer_id || !am_effect_keyframe_group_contains(effect_group, *uid) {
                    return None;
                }
                let prop = layer.props.find(*uid)?;
                if prop.static_only { return None; }
                let layer_time = layer.layer_time(current_time);
                let on_key = prop.keys.iter().any(|key| (key.time.0 - layer_time.0).abs() <= half_frame);
                Some((*uid, on_key))
            }).collect())
        })
        .unwrap_or_default();

    let t = app.tokens;
    let painter = ui.painter().with_clip_rect(rail);
    painter.rect_filled(rail, 0.0, t.header_bg);
    painter.line_segment([rail.right_top(), rail.right_bottom()], Stroke::new(1.0, t.separator));
    let button_w = (rail.width() - 8.0).max(24.0);
    let add_rect = Rect::from_min_size(pos2(rail.min.x + 4.0, rail.min.y + 10.0), vec2(button_w, 32.0));
    let remove_rect = Rect::from_min_size(pos2(rail.min.x + 4.0, add_rect.max.y + 8.0), vec2(button_w, 32.0));
    let add = ui.put(add_rect, egui::Button::new("＋").min_size(add_rect.size()))
        .on_hover_text("添加关键帧");
    let remove = ui.put(remove_rect, egui::Button::new("－").min_size(remove_rect.size()))
        .on_hover_text("删除当前关键帧");
    app.auto.add_response("am.effects.keyframe.add", &add, "添加关键帧");
    app.auto.add_response("am.effects.keyframe.remove", &remove, "删除当前关键帧");

    let requested = if add.clicked() { Some(true) } else if remove.clicked() { Some(false) } else { None };
    if let Some(want_key) = requested {
        if selected.is_empty() {
            app.ui.status = "先点击一个效果参数，再使用侧边的关键帧按钮。".into();
            return;
        }
        let mut changed = 0usize;
        for (uid, on_key) in &selected {
            if *on_key == want_key { continue; }
            match crate::menus::invoke(app, ctx, "prop.toggleKey", serde_json::json!({
                "layer": layer_id,
                "prop": uid,
                "selected": true
            })) {
                Ok(_) => changed += 1,
                Err(error) => app.ui.status = format!("关键帧操作失败：{error}"),
            }
        }
        if changed > 0 {
            app.ui.status = if want_key { "已为选中的效果参数添加关键帧。".into() }
                else { "已删除当前时间的选中关键帧。".into() };
            ctx.request_repaint();
        } else if app.ui.status.is_empty() {
            app.ui.status = if want_key { "所选参数在当前时间已有关键帧。".into() }
                else { "所选参数在当前时间没有可删除的关键帧。".into() };
        }
    }
}


def patch_vertical_scrub(source: str) -> str:
    if WIDGET_MARKER in source:
        return source
    # Upstream may place pointer tracking on the next line or omit it in some builds.
    # Anchor on the unique interaction statement, preserving any following tracking call.
    anchor = '    let resp = ui.interact(rect, id, Sense::click_and_drag());'
    if source.count(anchor) != 1:
        raise SystemExit(f"hot_number_at interaction anchor: expected once, found {source.count(anchor)}")
    source = source.replace(anchor, anchor + r'''
    // EFFECTCRAFT_AM_EFFECT_VALUE_VERTICAL_SCRUB_V1
    // In AM effect parameters, require a deliberate press-hold before vertical scrubbing.
    // The classic Ae workspace retains its original horizontal hot-number behavior.
    let am_vertical_scrub = ui.ctx().data(|d| {
        d.get_temp::<bool>(egui::Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY")).unwrap_or(false)
    });
''', 1)
    source = source.replace(
        '    if resp.hovered() || resp.dragged() {\n        ui.ctx().set_cursor_icon(egui::CursorIcon::ResizeHorizontal);\n    }',
        '''    if resp.hovered() || resp.dragged() {
        ui.ctx().set_cursor_icon(if am_vertical_scrub {
            egui::CursorIcon::ResizeVertical
        } else {
            egui::CursorIcon::ResizeHorizontal
        });
    }''',
        1,
    )
    # Upstream widgets.rs can change the surrounding drag block (for example by
    # adding pointer-wrap tracking or changing local variable formatting). Patch
    # only the stable horizontal-delta expression, keeping the rest of the native
    # hot-number implementation intact.
    # The preceding Android safety patch changes egui's cumulative drag_delta into
    # a per-frame pointer.delta. Support that canonical implementation and the
    # unmodified upstream form without weakening the unique-anchor check.
    pointer_dx = "let dx = ui.input(|i| i.pointer.delta().x as f64);"
    drag_dx = "let dx = resp.drag_delta().x as f64;"
    if source.count(pointer_dx) == 1:
        new_dx = """let dx = if am_vertical_scrub {
            ui.input(|i| -(i.pointer.delta().y as f64))
        } else {
            ui.input(|i| i.pointer.delta().x as f64)
        };"""
        source = source.replace(pointer_dx, new_dx, 1)
    elif source.count(drag_dx) == 1:
        new_dx = """let dx = if am_vertical_scrub {
            ui.input(|i| -(i.pointer.delta().y as f64))
        } else {
            resp.drag_delta().x as f64
        };"""
        source = source.replace(drag_dx, new_dx, 1)
    else:
        raise SystemExit(
            "hot_number_at delta anchor: expected one incremental pointer-delta "
            f"or upstream drag-delta line, found pointer={source.count(pointer_dx)}, "
            f"drag={source.count(drag_dx)}"
        )
    return source


def patch_parameter_list_touch_scroll(source: str) -> str:
    marker = "EFFECTCRAFT_AM_PARAMS_LIST_TOUCH_SCROLL_V1"
    if marker in source:
        return source
    anchor = """        if ui.rect_contains_pointer(area) {
            offset -= ui.input(|i| i.smooth_scroll_delta.y);
        }
"""
    if source.count(anchor) != 1:
        raise SystemExit("PanelScroll touch-scroll anchor was not found exactly once")
    replacement = anchor + r'''        // EFFECTCRAFT_AM_PARAMS_LIST_TOUCH_SCROLL_V1
        // In the AM effect-parameter sheet, a normal finger drag scrolls the list.
        // A direct vertical drag on a numeric value adjusts that value immediately.
        let am_effect_params = ui.ctx().data(|d| {
            d.get_temp::<bool>(egui::Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY")).unwrap_or(false)
        });
        if am_effect_params && ui.input(|i| i.has_touch_screen()) {
            let touch_scroll = ui.interact(area, id.with("am-params-touch-scroll"), egui::Sense::drag());
            if touch_scroll.dragged() {
                offset = (offset - ui.input(|i| i.pointer.delta().y)).max(0.0);
                ui.ctx().request_repaint();
            }
        }
'''
    return source.replace(anchor, replacement, 1)

def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    editor = root / "crates/ui-egui/src/am_editor.rs"
    widgets = root / "crates/ui-egui/src/widgets.rs"
    if not editor.is_file() or not widgets.is_file():
        raise SystemExit("AM editor or shared widgets source not found")
    editor_source = replace_effect_view(editor.read_text(encoding="utf-8"))
    if "EFFECTCRAFT_AM_EFFECT_PARAMETER_SIDE_RAIL_V1" not in editor_source:
        editor_source = once(editor_source, "fn tool_drawer(", 
            "// EFFECTCRAFT_AM_EFFECT_PARAMETER_SIDE_RAIL_V1\nfn am_effect_keyframe_group_contains(group: &effectcraft_engine::project::PropGroup, uid: u64) -> bool {\n    group.children.iter().any(|node| match node {\n        effectcraft_engine::project::Node::Prop(prop) => prop.uid == uid,\n        effectcraft_engine::project::Node::Group(child) => am_effect_keyframe_group_contains(child, uid),\n    })\n}\n\nfn am_effect_parameter_keyframe_rail(\n    app: &mut EffectcraftApp,\n    ui: &mut egui::Ui,\n    rail: Rect,\n    layer_id: u64,\n    ctx: &egui::Context,\n) {\n    let selected_effect_uid = ctx.data(|d| d.get_temp::<u64>(Id::new(\"EFFECTCRAFT_AM_SELECTED_EFFECT_ID\")));\n    let current_time = app.session.time();\n    let selected: Vec<(u64, bool)> = app.session.active_comp()\n        .and_then(|comp| {\n            let layer = comp.layers.iter().find(|layer| layer.id.0 == layer_id)?;\n            let effect_uid = selected_effect_uid?;\n            let effect_group = layer.props.find_group(effect_uid)?;\n            let half_frame = comp.frame_duration().0 / 2;\n            Some(app.session.state.selected_props.iter().filter_map(|(selected_layer, uid)| {\n                if selected_layer.0 != layer_id || !am_effect_keyframe_group_contains(effect_group, *uid) {\n                    return None;\n                }\n                let prop = layer.props.find(*uid)?;\n                if prop.static_only { return None; }\n                let layer_time = layer.layer_time(current_time);\n                let on_key = prop.keys.iter().any(|key| (key.time.0 - layer_time.0).abs() <= half_frame);\n                Some((*uid, on_key))\n            }).collect())\n        })\n        .unwrap_or_default();\n\n    let t = app.tokens;\n    let painter = ui.painter().with_clip_rect(rail);\n    painter.rect_filled(rail, 0.0, t.header_bg);\n    painter.line_segment([rail.right_top(), rail.right_bottom()], Stroke::new(1.0, t.separator));\n    let button_w = (rail.width() - 8.0).max(24.0);\n    let add_rect = Rect::from_min_size(pos2(rail.min.x + 4.0, rail.min.y + 10.0), vec2(button_w, 32.0));\n    let remove_rect = Rect::from_min_size(pos2(rail.min.x + 4.0, add_rect.max.y + 8.0), vec2(button_w, 32.0));\n    let add = ui.put(add_rect, egui::Button::new(\"＋\").min_size(add_rect.size()))\n        .on_hover_text(\"添加关键帧\");\n    let remove = ui.put(remove_rect, egui::Button::new(\"－\").min_size(remove_rect.size()))\n        .on_hover_text(\"删除当前关键帧\");\n    app.auto.add_response(\"am.effects.keyframe.add\", &add, \"添加关键帧\");\n    app.auto.add_response(\"am.effects.keyframe.remove\", &remove, \"删除当前关键帧\");\n\n    let requested = if add.clicked() { Some(true) } else if remove.clicked() { Some(false) } else { None };\n    if let Some(want_key) = requested {\n        if selected.is_empty() {\n            app.ui.status = \"先点击一个效果参数，再使用侧边的关键帧按钮。\".into();\n            return;\n        }\n        let mut changed = 0usize;\n        for (uid, on_key) in &selected {\n            if *on_key == want_key { continue; }\n            match crate::menus::invoke(app, ctx, \"prop.toggleKey\", serde_json::json!({\n                \"layer\": layer_id,\n                \"prop\": uid,\n                \"selected\": true\n            })) {\n                Ok(_) => changed += 1,\n                Err(error) => app.ui.status = format!(\"关键帧操作失败：{error}\"),\n            }\n        }\n        if changed > 0 {\n            app.ui.status = if want_key { \"已为选中的效果参数添加关键帧。\".into() }\n                else { \"已删除当前时间的选中关键帧。\".into() };\n            ctx.request_repaint();\n        } else if app.ui.status.is_empty() {\n            app.ui.status = if want_key { \"所选参数在当前时间已有关键帧。\".into() }\n                else { \"所选参数在当前时间没有可删除的关键帧。\".into() };\n        }\n    }\n}\n\n" + "\nfn tool_drawer(", "install AM effect-parameter keyframe side rail")
    widgets_source = patch_vertical_scrub(widgets.read_text(encoding="utf-8"))
    widgets_source = patch_parameter_list_touch_scroll(widgets_source)
    editor.write_text(editor_source, encoding="utf-8")
    widgets.write_text(widgets_source, encoding="utf-8")
    print("Installed reverse AM effect/parameter slide and direct vertical value scrubbing.")

if __name__ == "__main__":
    main()
