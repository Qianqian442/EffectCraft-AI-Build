#!/usr/bin/env python3
"""Add one Nova Editor-inspired workspace, localized switching and a short transition."""
from __future__ import annotations

import os
from pathlib import Path

DOCK_MARKER = "EFFECTCRAFT_NOVA_EDITOR_LAYOUT_V2"
CAPCRAFT_DOCK_MARKER = "EFFECTCRAFT_CAPCRAFT_LAYOUT_V1"
STATE_MARKER = "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_STATE_V1"
WINDOW_MARKER = "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_SET_V1"
FRAME_MARKER = "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_V1"

WORKSPACE = "Nova 编辑布局"
CAPCRAFT_WORKSPACE = "CapCraft 布局"


CAPCRAFT_DOCK_ARM = r'''
        // EFFECTCRAFT_CAPCRAFT_LAYOUT_V1
        // CapCraft-inspired mobile editing arrangement. It shares Ae's project, effect
        // registry, preview/export pipeline and native animated-property timeline.
        "CapCraft 布局" => vsplit(
            Ratio(0.52),
            tabs(&[Composition, Layer], 0),
            vsplit(
                Ratio(0.62),
                tabs(&[Timeline, RenderQueue, Markers], 0),
                hsplit(
                    FixedFirst(224.0),
                    tabs(&[EffectsPresets, EffectControls, Properties], 0),
                    tabs(&[Project, MediaBrowser, Audio, Preview], 0),
                ),
            ),
        ),
'''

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
        workspace_anchor = '    "Small Screen",\\n'
        source = replace_once(
            source,
            workspace_anchor,
            workspace_anchor + f'    "{WORKSPACE}",\\n',
            "Nova workspace selector entry",
        )
        root_anchor = '        "Small Screen" => vsplit(\\n'
        source = replace_once(source, root_anchor, DOCK_ARM + root_anchor, "Nova workspace dock tree")

    if CAPCRAFT_DOCK_MARKER not in source:
        nova_selector_anchor = f'    "{WORKSPACE}",\\n'
        source = replace_once(
            source,
            nova_selector_anchor,
            f'    "{CAPCRAFT_WORKSPACE}",\\n' + nova_selector_anchor,
            "CapCraft workspace selector entry",
        )
        nova_root_anchor = f'        "{WORKSPACE}" => vsplit(\\n'
        source = replace_once(
            source,
            nova_root_anchor,
            CAPCRAFT_DOCK_ARM + nova_root_anchor,
            "CapCraft workspace dock tree",
        )

    for name in (WORKSPACE, CAPCRAFT_WORKSPACE):
        if f'"{name}"' not in source:
            raise SystemExit(f"{name} was not registered.")
    path.write_text(source, encoding="utf-8")
    print("Registered CapCraft 布局 and Nova 编辑布局; Nova's internal layout modes remain reference only.")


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
    patch_state(root)
    patch_workspace_controller(root)
    patch_frame(root)
    print("Installed the CapCraft and Nova workspaces; the Chinese four-layout switcher is wired by the AM editor generator.")


if __name__ == "__main__":
    main()
