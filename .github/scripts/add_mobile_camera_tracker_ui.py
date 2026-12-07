#!/usr/bin/env python3
"""Make the existing 3D Camera Tracker usable from the Ae AM touch workspace."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_AM_CAMERA_TRACKER_TOUCH_ACTIONS_V1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    path = root / "crates/ui-egui/src/panels/camera_tracker_ui.rs"
    if not path.is_file():
        raise SystemExit(f"3D Camera Tracker UI source is missing: {path}")
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        print("AM touch actions for 3D Camera Tracker are already applied.")
        return

    old_select = """    let mods = ui.input(|i| i.modifiers);
    if resp.drag_started()"""
    new_select = """    // EFFECTCRAFT_AM_CAMERA_TRACKER_TOUCH_ACTIONS_V1
    // AM taps toggle point selection; tapping blank space still clears the selection.
    // Desktop Ae retains Shift-click selection exactly as before.
    let mods = ui.input(|i| i.modifiers);
    let am_touch = ui.ctx().data(|d| d.get_temp::<bool>(egui::Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"))).unwrap_or(false);
    if resp.drag_started()"""
    source = replace_once(source, old_select, new_select, "AM touch point-selection mode")

    old_click = """            (Some(id), _) => run(app, &ctx, "camera.selectPoints", json!({"points": [id], "toggle": mods.shift})),
            (None, Some(t3)) => run(app, &ctx, "camera.selectPoints", json!({"points": t3, "add": mods.shift})),"""
    new_click = """            (Some(id), _) => run(app, &ctx, "camera.selectPoints", json!({"points": [id], "toggle": mods.shift || am_touch})),
            (None, Some(t3)) => run(app, &ctx, "camera.selectPoints", json!({"points": t3, "add": mods.shift || am_touch})),"""
    source = replace_once(source, old_click, new_click, "AM tap-to-toggle track points")

    early_touch = """    let dy = if partial.is_some() { PARTIAL_LINE } else { 0.0 };"""
    early_touch_new = early_touch + """
    let am_touch = ui.ctx().data(|d| d.get_temp::<bool>(egui::Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"))).unwrap_or(false);"""
    source = replace_once(source, early_touch, early_touch_new, "AM touch mode before camera tracker controls")

    old_editor = """    let status = match app.session.camera_progress() {"""
    new_editor = """    // AM replaces the desktop right-click action menu with a thumb-sized touch menu.
    // The actions operate on the same native camera solve and preserve ordinary project data.
    if am_touch && solve.is_some() {
        let selected_points = app.session.state.camera_points.clone();
        let action_rect = Rect::from_min_size(
            pos2(r.min.x + 24.0, r.min.y + 68.0 + dy),
            vec2((r.width() - 48.0).max(144.0), 28.0),
        );
        let action_button = widgets::text_button(
            ui, action_rect, "跟踪点操作", false, &t,
            egui::Id::unique(("ct-am-touch-actions", g.uid)),
        );
        app.auto.add_response("effectControls.cameraTracker.touchActions", &action_button, "3D跟踪点操作");
        if !selected_points.is_empty() && action_button.clicked() {
            crate::widgets::open_popup(ui, egui::Id::new(("ct-am-touch-actions-menu", g.uid)));
        }
        if !selected_points.is_empty() {
            let choices = vec![
                "设为地面与原点".to_string(),
                "创建文字与相机".to_string(),
                "创建实体与相机".to_string(),
                "创建空对象与相机".to_string(),
                "创建阴影接收器".to_string(),
                "删除选中跟踪点".to_string(),
                "导出场景到 Blender".to_string(),
            ];
            if let Some(choice) = crate::widgets::popup_menu(
                ui,
                egui::Id::new(("ct-am-touch-actions-menu", g.uid)),
                action_rect.left_bottom(),
                &choices,
                None,
            ) {
                let payload = json!({"layer": layer.id.0, "effect": g.uid, "points": selected_points});
                let (command, value) = match choice {
                    0 => ("camera.setGroundPlane", payload),
                    1 => ("camera.createFromSolve", { let mut v = payload; v["kind"] = json!("text"); v }),
                    2 => ("camera.createFromSolve", { let mut v = payload; v["kind"] = json!("solid"); v }),
                    3 => ("camera.createFromSolve", { let mut v = payload; v["kind"] = json!("null"); v }),
                    4 => ("camera.createFromSolve", { let mut v = payload; v["kind"] = json!("shadowCatcher"); v }),
                    5 => ("camera.deletePoints", payload),
                    6 => ("camera.exportBlender", payload),
                    _ => ("", json!({})),
                };
                if !command.is_empty() {
                    actions.push((command.into(), value));
                }
            }
        }
    }

    let status = match app.session.camera_progress() {"""
    source = replace_once(source, old_editor, new_editor, "AM touch action sheet")

    old_export = """        let export = Rect::from_min_size(pos2(r.min.x + 24.0, r.min.y + 70.0 + dy), vec2(218.0, 22.0));
        if widgets::text_button(ui, export, tr("Export Scene to Blender..."), false, &t, egui::Id::unique(("ct-blender", g.uid))).clicked() && !busy {
            actions.push(("camera.exportBlender".into(), me.clone()));
        }
        app.auto.add(&format!("effectControls.cameraTracker.{}.exportBlender", g.uid), export, "Export Scene to Blender...");"""
    new_export = """        if !am_touch {
            let export = Rect::from_min_size(pos2(r.min.x + 24.0, r.min.y + 70.0 + dy), vec2(218.0, 22.0));
            if widgets::text_button(ui, export, tr("Export Scene to Blender..."), false, &t, egui::Id::unique(("ct-blender", g.uid))).clicked() && !busy {
                actions.push(("camera.exportBlender".into(), me.clone()));
            }
            app.auto.add(&format!("effectControls.cameraTracker.{}.exportBlender", g.uid), export, "Export Scene to Blender...");
        }"""
    source = replace_once(source, old_export, new_export, "hide desktop export button inside AM touch sheet")

    required = (
        MARKER,
        "mods.shift || am_touch",
        "camera.setGroundPlane",
        "camera.createFromSolve",
        "camera.deletePoints",
        "camera.exportBlender",
        "跟踪点操作",
        "EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1",
    )
    missing = [token for token in required if token not in source]
    if missing:
        raise SystemExit("AM camera tracker touch integration is incomplete: " + "; ".join(missing))
    path.write_text(source, encoding="utf-8")
    print("Added AM tap-to-toggle 3D track-point selection and a touch action menu.")
    print("Desktop Shift-click and right-click actions remain unchanged.")


if __name__ == "__main__":
    main()
