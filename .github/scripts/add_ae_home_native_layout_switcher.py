#!/usr/bin/env python3
"""Add the native editor layout selector to Ae Home only, never the editor toolbar."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_HOME_NATIVE_LAYOUT_SWITCHER_V1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count == 0 and new in source:
        return source
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {count}")
    return source.replace(old, new, 1)


def patch_home(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    if MARKER not in source:
        anchor = "    // Community links at the foot (below the pages when the window is short).\n"
        switcher = """    // AE_HOME_NATIVE_LAYOUT_SWITCHER_V1
    // Keep layout selection on the Home rail; the Ae editor toolbar remains unchanged.
    p.text(pos2(x0, y + 7.0), Align2::LEFT_CENTER, "编辑布局", Tokens::semibold(11.5), t.text_dim);
    y += 20.0;
    let layout_gap = 5.0;
    let layout_button_w = (w - layout_gap) / 2.0;
    let layout_button_h = 28.0;
    for (index, (label, layout)) in [
        ("Ae", "Ae"),
        ("am布局", "AM"),
        ("CapCraft", "CapCraft"),
        ("NV", "NV"),
    ].into_iter().enumerate() {
        let row = index / 2;
        let col = index % 2;
        let r = Rect::from_min_size(
            pos2(x0 + col as f32 * (layout_button_w + layout_gap), y + row as f32 * (layout_button_h + 4.0)),
            vec2(layout_button_w, layout_button_h),
        );
        let selected = layout == "Ae";
        let disabled = layout == "NV";
        let resp = ui.interact(r, egui::Id::new(("home-editor-layout", layout)), Sense::click());
        let fill = if selected {
            t.accent.gamma_multiply(0.20)
        } else if resp.hovered() && !disabled {
            t.hover
        } else if disabled {
            t.field_bg.gamma_multiply(0.50)
        } else {
            t.field_bg
        };
        let stroke = if selected { t.accent } else { t.separator };
        p.rect_filled(r, 6.0, fill);
        p.rect_stroke(r, 6.0, Stroke::new(1.0, stroke), StrokeKind::Inside);
        let color = if disabled { t.text_faint } else if selected { t.accent } else { t.text };
        p.text(r.center(), Align2::CENTER_CENTER, label, Tokens::medium(11.5), color);
        app.auto.add(&format!("home.layout.{}", layout.to_ascii_lowercase()), r, label);
        if resp.clicked() && !selected && !disabled {
            let has_unsaved_project = app.session.is_dirty()
                || (app.session.path.is_none() && app.session.active_comp().is_some());
            if has_unsaved_project {
                app.ui.status = "请先保存当前工程，再切换布局。".to_string();
            } else if let Some(open) = app.hooks.open_native_layout.as_ref() {
                if let Err(error) = open(layout) {
                    app.ui.status = error;
                }
            } else {
                app.ui.status = "原生布局尚未完成集成。".to_string();
            }
        }
    }
    y += layout_button_h * 2.0 + 4.0 + 10.0;

""" + anchor
        source = replace_once(source, anchor, switcher, "Ae Home native layout selector")
        path.write_text(source, encoding="utf-8")
    test_source = path.read_text(encoding="utf-8")
    test_marker = "AE_HOME_NATIVE_LAYOUT_SWITCHER_TEST_V1"
    if test_marker not in test_source:
        test_anchor = '            "home.tab.learn",\n'
        test_ids = '''            "home.tab.learn",
            // AE_HOME_NATIVE_LAYOUT_SWITCHER_TEST_V1
            "home.layout.ae",
            "home.layout.am",
            "home.layout.capcraft",
            "home.layout.nv",
'''
        test_source = replace_once(test_source, test_anchor, test_ids, "Home layout accessibility regression IDs")
        path.write_text(test_source, encoding="utf-8")
    if MARKER not in path.read_text(encoding="utf-8"):
        raise SystemExit("Ae Home native layout selector marker was not installed.")
    if "app.hooks.open_native_layout" not in path.read_text(encoding="utf-8"):
        raise SystemExit("Ae Home layout buttons are not connected to the native Activity bridge.")
    if "let has_unsaved_project =" not in path.read_text(encoding="utf-8") or "app.session.path.is_none()" not in path.read_text(encoding="utf-8"):
        raise SystemExit("Ae Home layout selector does not guard dirty or new unsaved project state.")
    for control in ("home.layout.ae", "home.layout.am", "home.layout.capcraft", "home.layout.nv"):
        if control not in path.read_text(encoding="utf-8"):
            raise SystemExit(f"Missing layout accessibility/action ID: {control}")
    print("Ae Home has native Ae/AM/CapCraft layout buttons and a disabled NV placeholder.")
    print("Unsaved projects must be saved before opening a native layout.")


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    path = root / "crates/ui-egui/src/panels/home.rs"
    if not path.is_file():
        raise SystemExit(f"EffectCraft Home panel source is missing: {path}")
    patch_home(path)


if __name__ == "__main__":
    main()
