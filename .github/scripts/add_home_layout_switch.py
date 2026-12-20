#!/usr/bin/env python3
"""Add genuine native AM/CapCraft Activity launchers to the Ae Home page."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_HOME_NATIVE_LAYOUT_SWITCHER_V1"
POLL_MARKER = "EFFECTCRAFT_HOME_NATIVE_LAYOUT_RESULT_POLLING_V1"


def once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source anchor, found {count}")
    return source.replace(old, new, 1)


def patch_home(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    if POLL_MARKER not in source:
        show_anchor = "pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {\n"
        show_patch = """pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {
    // EFFECTCRAFT_HOME_NATIVE_LAYOUT_RESULT_POLLING_V1
    // Home is a valid return point for the genuine AM and CapCraft Activities.
    let returned = app.hooks.poll_native_layout_result.as_ref().and_then(|poll| match poll() {
        Ok(value) => value,
        Err(error) => { app.ui.status = error; None }
    });
    if let Some(layout) = returned {
        if layout.starts_with("ERROR:") {
            app.ui.status = layout;
        } else if layout == "AM" || layout == "CapCraft" {
            if let Some(open) = app.hooks.open_native_layout.as_ref() {
                if let Err(error) = open(&layout) { app.ui.status = error; }
            }
        }
    }
"""
        source = once(source, show_anchor, show_patch, "Home Activity result polling")

    helper_anchor = "/// The Home page: the welcome, quick-start tiles and the recent projects table.\n"
    helper = r'''/// Launch the original AM and CapCraft Android Activities packaged as real AAR dependencies.
/// This is navigation only; no AM/CapCraft editor surface is redrawn inside the Ae workspace.
fn native_layout_switcher(
    app: &mut EffectcraftApp,
    ui: &mut egui::Ui,
    p: &egui::Painter,
    x: f32,
    y: f32,
    width: f32,
) -> f32 {
    let t = app.tokens;
    p.text(pos2(x, y + 9.0), Align2::LEFT_CENTER, "布局", Tokens::medium(12.0), t.text_dim);
    let top = y + 22.0;
    let height = 34.0;
    let gap = 8.0;
    let button_width = ((width - gap * 3.0) / 4.0).max(58.0);
    for (index, (label, layout, enabled)) in [
        ("Ae", "Ae", false),
        ("am布局", "AM", true),
        ("CapCraft", "CapCraft", true),
        ("NV", "NV", false),
    ].into_iter().enumerate() {
        let rect = Rect::from_min_size(
            pos2(x + index as f32 * (button_width + gap), top),
            vec2(button_width, height),
        );
        let response = ui.interact(
            rect,
            egui::Id::new(("home-native-layout", layout)),
            Sense::click(),
        );
        let selected = layout == "Ae";
        let fill = if selected {
            t.accent.gamma_multiply(0.24)
        } else if !enabled {
            t.panel_bg.gamma_multiply(0.55)
        } else if response.hovered() {
            t.hover
        } else {
            t.panel_bg
        };
        let stroke = if selected { t.accent } else { t.separator };
        p.rect_filled(rect, 7.0, fill);
        p.rect_stroke(rect, 7.0, Stroke::new(1.0, stroke), StrokeKind::Inside);
        let color = if enabled { t.text } else { t.text_faint };
        p.text(rect.center(), Align2::CENTER_CENTER, label, Tokens::semibold(12.0), color);
        app.auto.add(&format!("home.nativeLayout.{layout}"), rect, label);
        if enabled && response.clicked() {
            match app.hooks.open_native_layout.as_ref() {
                Some(open) => {
                    if let Err(error) = open(layout) { app.ui.status = error; }
                }
                None => app.ui.status = "当前构建未包含原生布局模块".to_owned(),
            }
        }
    }
    top + height + 24.0
}

'''
    if MARKER not in source:
        source = once(source, helper_anchor, helper + helper_anchor, "native Home layout renderer")
        quick_start_anchor = "    y += 36.0;\n    // Quick start.\n"
        quick_start_replacement = (
            "    y += 36.0;\n"
            f"    y = native_layout_switcher(app, ui, p, x0, y, w); // {MARKER}\n"
            "    // Quick start.\n"
        )
        source = once(source, quick_start_anchor, quick_start_replacement, "Home native layout switcher position")

    # Keep the requested Home cleanup: remove only the obsolete repository shortcut.
    github_entry = '        (Icon::Code, "EffectCraft on GitHub", "help.github"),\n'
    if github_entry in source:
        source = source.replace(github_entry, "", 1)
    elif '"EffectCraft on GitHub"' in source or '"help.github"' in source:
        raise SystemExit("The Home GitHub link changed unexpectedly; refusing a partial removal.")

    if MARKER not in source or POLL_MARKER not in source:
        raise SystemExit("The genuine native Home layout switcher did not install completely.")
    path.write_text(source, encoding="utf-8")


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    path = root / "crates/ui-egui/src/panels/home.rs"
    if not path.is_file():
        raise SystemExit(f"EffectCraft Home panel source is missing: {path}")
    patch_home(path)
    source = path.read_text(encoding="utf-8")
    if "native_layout_switcher(app, ui, p, x0, y, w)" not in source:
        raise SystemExit("Native layout launchers are not displayed on the Ae Home page.")
    if "EffectCraft on GitHub" in source:
        raise SystemExit("The obsolete EffectCraft code repository shortcut remains on Home.")
    print("Ae Home now launches the genuine AbsentMotion and CapCraft Android Activities.")
    print("NV remains disabled; editor toolbar positions and the Ae workspace rendering are unchanged.")


if __name__ == "__main__":
    main()
