#!/usr/bin/env python3
"""Add one Nova Editor-inspired workspace, localized switching and a short transition."""
from __future__ import annotations

import os
from pathlib import Path

DOCK_MARKER = "EFFECTCRAFT_NOVA_EDITOR_LAYOUT_V2"
STATE_MARKER = "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_STATE_V1"
WINDOW_MARKER = "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_SET_V1"
FRAME_MARKER = "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_V1"
SWITCH_MARKER = "EFFECTCRAFT_UNIFIED_LAYOUT_SWITCHER_V2"

WORKSPACE = "Nova 编辑布局"

DOCK_ARM = r'''
        // EFFECTCRAFT_NOVA_EDITOR_LAYOUT_V2
        // One Nova-inspired workspace only. NovaVision's own layout chooser is a
        // reference for switching behavior, not a request to reproduce its three modes.
        // This layout continues to use Ae's shared project, Effects & Presets,
        // Effect Controls and native Timeline / value graph / speed graph.
        "Nova 编辑布局" => vsplit(
            Ratio(0.56),
            hsplit(
                FixedFirst(248.0),
                tabs(&[Project, MediaBrowser], 0),
                hsplit(
                    FixedSecond(304.0),
                    tabs(&[Composition, Layer], 0),
                    right(&[EffectControls, Properties], &[EffectsPresets, Preview, Tracker]),
                ),
            ),
            tabs(&[Timeline, RenderQueue, Markers], 0),
        ),
'''

OLD_SWITCH = r'''    let layout_rect = Rect::from_min_size(pos2(rect.min.x + 43.0, rect.min.y + 7.0), vec2(78.0, 30.0));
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
'''

NEW_SWITCH = r'''    // EFFECTCRAFT_UNIFIED_LAYOUT_SWITCHER_V2
    // Keep this control at the original Ae/AM switcher's exact top-left position.
    // The Nova Editor name is localized in the UI; NE is only its abbreviation.
    let layout_rect = Rect::from_min_size(pos2(rect.min.x + 43.0, rect.min.y + 7.0), vec2(78.0, 30.0));
    let layout_id = Id::new("ae-unified-layout-menu");
    let layout_response = button(ui, layout_rect, "切换布局 ▾", "am-layout");
    app.auto.add_response("am.header.layout", &layout_response, "切换编辑布局");
    if layout_response.clicked() {
        crate::widgets::open_popup(ui, layout_id);
    }
    let choices = vec![
        "Ae 原版布局".to_string(),
        "AM 竖屏布局".to_string(),
        "Nova 编辑布局".to_string(),
    ];
    let selected = match app.ui.workspace.as_str() {
        "Default" => Some(0),
        "AM 竖屏" => Some(1),
        "Nova 编辑布局" => Some(2),
        _ => Some(0),
    };
    if let Some(choice) = crate::widgets::popup_menu(ui, layout_id, layout_rect.left_bottom(), &choices, selected) {
        let target = match choice {
            0 => "Default",
            1 => "AM 竖屏",
            2 => "Nova 编辑布局",
            _ => "Default",
        };
        app.set_workspace(target);
    }
'''

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one insertion point, found {count}")
    return source.replace(old, new, 1)


def patch_dock(root: Path) -> None:
    path = root / "crates/ui-egui/src/dock.rs"
    if not path.is_file():
        raise SystemExit(f"EffectCraft dock source is missing: {path}")
    source = path.read_text(encoding="utf-8")
    if DOCK_MARKER not in source:
        workspace_anchor = '    "Small Screen",\n'
        source = replace_once(
            source,
            workspace_anchor,
            workspace_anchor + f'    "{WORKSPACE}",\n',
            "Nova workspace selector entry",
        )
        root_anchor = '        "Small Screen" => vsplit(\n'
        source = replace_once(source, root_anchor, DOCK_ARM + root_anchor, "Nova workspace dock tree")
    if f'"{WORKSPACE}"' not in source:
        raise SystemExit("Nova 编辑布局 was not registered.")
    path.write_text(source, encoding="utf-8")
    print("Registered one Nova 编辑布局 workspace; no extra Nova sub-layouts were added.")


def patch_am_switcher(root: Path) -> None:
    path = root / "crates/ui-egui/src/am_editor.rs"
    if not path.is_file():
        raise SystemExit(f"Generated AM editor source is missing: {path}")
    source = path.read_text(encoding="utf-8")
    if SWITCH_MARKER not in source:
        source = replace_once(source, OLD_SWITCH, NEW_SWITCH, "original AM layout-switch button")
        path.write_text(source, encoding="utf-8")
    source = path.read_text(encoding="utf-8")
    for token in (SWITCH_MARKER, "切换布局", "Ae 原版布局", "AM 竖屏布局", "Nova 编辑布局"):
        if token not in source:
            raise SystemExit(f"Chinese unified workspace selector is missing: {token}")
    if 'pos2(rect.min.x + 43.0, rect.min.y + 7.0)' not in source:
        raise SystemExit("The unified workspace selector moved away from the previous AM switch position.")
    if "Nova Editor · 手机时间轴" in source or "Nova Editor · 动效工作台" in source:
        raise SystemExit("Nova's reference sub-layouts must not become separate Ae workspaces.")
    print("Moved the unified Chinese layout selector to the original AM switch button position.")


def patch_state(root: Path) -> None:
    path = root / "crates/ui-egui/src/state.rs"
    source = path.read_text(encoding="utf-8")
    if STATE_MARKER not in source:
        field_anchor = "    pub workspace: String,\n"
        field = (
            field_anchor
            + "    // EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_STATE_V1\n"
            + "    #[serde(skip)]\n"
            + "    pub workspace_transition_started: Option<f64>,\n"
        )
        source = replace_once(source, field_anchor, field, "transient workspace transition state")
        default_anchor = '            workspace: "Default".into(),\n'
        source = replace_once(
            source, default_anchor,
            default_anchor + "            workspace_transition_started: None,\n",
            "workspace transition default",
        )
        path.write_text(source, encoding="utf-8")


def patch_workspace_controller(root: Path) -> None:
    path = root / "crates/ui-egui/src/app/window.rs"
    source = path.read_text(encoding="utf-8")
    if WINDOW_MARKER in source:
        return
    start = source.find("    pub fn set_workspace(&mut self, name: &str) {")
    end = source.find("    /// Built-in workspaces", start)
    if start < 0 or end < 0:
        raise SystemExit("Could not locate the native set_workspace method.")
    body = source[start:end]
    signature = "    pub fn set_workspace(&mut self, name: &str) {\n"
    body = replace_once(
        body, signature, signature + "        let changed = self.ui.workspace != name;\n",
        "workspace transition change detection",
    )
    body = replace_once(
        body,
        "        self.ui.maximized = None;\n",
        "        self.ui.maximized = None;\n"
        "        // EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_SET_V1\n"
        "        self.ui.workspace_transition_started = changed.then_some(self.now);\n",
        "workspace transition start",
    )
    path.write_text(source[:start] + body + source[end:], encoding="utf-8")


def patch_frame(root: Path) -> None:
    path = root / "crates/ui-egui/src/app/frame.rs"
    source = path.read_text(encoding="utf-8")
    if FRAME_MARKER in source:
        return
    draw_anchor = "        self.draw_toast(ui, full, lift);\n"
    source = replace_once(
        source, draw_anchor,
        draw_anchor + "        self.draw_workspace_switch_transition(ui, full);\n",
        "workspace transition draw call",
    )
    method_anchor = "    /// Workspace-layout auto-save: a background write that also runs while hidden, once the\n"
    method = r'''    // EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_V1
    /// A short, non-blocking fade over the newly selected workspace.
    /// It does not intercept touch input or change project/curve/keyframe data.
    fn draw_workspace_switch_transition(&mut self, ui: &mut egui::Ui, full: egui::Rect) {
        const DURATION: f64 = 0.24;
        if let Some(started) = self.ui.workspace_transition_started {
            let elapsed = (self.now - started).max(0.0);
            if elapsed < DURATION {
                let progress = (elapsed / DURATION) as f32;
                let eased = progress * progress * (3.0 - 2.0 * progress);
                let alpha = (52.0 * (1.0 - eased)).round().clamp(0.0, 52.0) as u8;
                if alpha > 0 {
                    ui.painter().rect_filled(full, 0.0, egui::Color32::from_black_alpha(alpha));
                }
                ui.ctx().request_repaint_after(std::time::Duration::from_millis(16));
            } else {
                self.ui.workspace_transition_started = None;
            }
        }
    }

'''
    source = replace_once(source, method_anchor, method + method_anchor, "workspace transition renderer")
    path.write_text(source, encoding="utf-8")


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    if not root.is_dir():
        raise SystemExit("EFFECTCRAFT_DIR must point to the checked-out EffectCraft source.")
    patch_dock(root)
    patch_am_switcher(root)
    patch_state(root)
    patch_workspace_controller(root)
    patch_frame(root)
    print("Installed one Nova workspace, Chinese layout switching at the former AM button, and a 240 ms fade.")


if __name__ == "__main__":
    main()
