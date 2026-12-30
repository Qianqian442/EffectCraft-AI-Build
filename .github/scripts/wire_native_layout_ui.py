#!/usr/bin/env python3
"""Wire Android native editor switching into Ae's existing Settings dialog."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_NATIVE_LAYOUT_SETTINGS_UI_V2"


def once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {count}")
    return source.replace(old, new, 1)


def patch_hooks(root: Path) -> None:
    path = root / "crates/ui-egui/src/hooks.rs"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        return
    anchor = "    pub app_action: Option<Box<dyn Fn(&str) -> bool>>,\n"
    replacement = anchor + """    // AE_NATIVE_LAYOUT_SETTINGS_UI_V2
    /// Launch a separately namespaced native Android editor Activity (AM or CapCraft).
    pub open_native_layout: Option<Box<dyn Fn(&str) -> Result<(), String>>>,
    /// Drain a layout request returned by a child Activity after it finishes.
    pub poll_native_layout_result: Option<Box<dyn Fn() -> Result<Option<String>, String>>>,
"""
    path.write_text(once(source, anchor, replacement, "native layout host hooks"), encoding="utf-8")


def patch_settings(root: Path) -> None:
    path = root / "crates/ui-egui/src/panels/settings.rs"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        return

    render_anchor = """                    page_ui(app, ui, p, &cur, t, &mut acts);
                });"""
    render_replacement = """                    page_ui(app, ui, p, &cur, t, &mut acts);
                    // Keep the layout chooser inside the existing Settings dialog, after
                    // the page's normal controls so their positions and sizes are unchanged.
                    if p.id == "general" {
                        native_layout_settings_ui(app, ui);
                    }
                });"""
    source = once(source, render_anchor, render_replacement, "Settings page layout chooser")

    helper_anchor = "/// Draw the Settings dialog, including its translated page list and the selected page's controls.\n"
    helper = r'''// AE_NATIVE_LAYOUT_SETTINGS_UI_V2
/// Native editor choices live in Settings, not in the editing toolbar or Home.
/// The controls are appended after the existing General-page controls, so they do
/// not move or cover any existing Settings buttons.
fn native_layout_settings_ui(app: &mut EffectcraftApp, ui: &mut egui::Ui) {
    // Capture the existing Settings content before adding this new section.
    let existing_content_bottom = ui.min_rect().bottom();
    let parent_bounds = ui.max_rect();

    // Child Activities can return a request to switch back through the same Settings host.
    let returned = app.hooks.poll_native_layout_result.as_ref().and_then(|poll| match poll() {
        Ok(value) => value,
        Err(error) => {
            app.ui.status = format!("读取布局返回状态失败：{error}");
            None
        }
    });
    if let Some(layout) = returned {
        if let Some(message) = layout.strip_prefix("ERROR:") {
            app.ui.status = format!("原生布局启动失败：{message}");
        } else if layout == "AM" || layout == "CapCraft" {
            if let Some(open) = app.hooks.open_native_layout.as_ref() {
                if let Err(error) = open(&layout) {
                    app.ui.status = format!("无法切换原生布局：{error}");
                }
            }
        }
        // "Ae" means the host Activity is already showing the Ae Settings dialog.
    }

    ui.add_space(12.0);
    ui.separator();
    ui.label(RichText::new("布局切换").font(Tokens::semibold(12.5)));
    ui.add_space(4.0);
    let mut button_rects: Vec<egui::Rect> = Vec::with_capacity(4);
    ui.horizontal_wrapped(|ui| {
        let ae = ui.add_enabled(false, egui::Button::new("Ae（当前）"));
        app.auto.add("settings.layout.Ae", ae.rect, "Ae（当前）");
        button_rects.push(ae.rect);

        let am = ui.button("am布局");
        app.auto.add("settings.layout.AM", am.rect, "am布局");
        button_rects.push(am.rect);
        if am.clicked() {
            match app.hooks.open_native_layout.as_ref() {
                Some(open) => {
                    if let Err(error) = open("AM") {
                        app.ui.status = format!("无法打开 am布局：{error}");
                    }
                }
                None => app.ui.status = "当前 APK 未包含 am布局模块".to_owned(),
            }
        }

        let capcraft = ui.button("CapCraft");
        app.auto.add("settings.layout.CapCraft", capcraft.rect, "CapCraft");
        button_rects.push(capcraft.rect);
        if capcraft.clicked() {
            match app.hooks.open_native_layout.as_ref() {
                Some(open) => {
                    if let Err(error) = open("CapCraft") {
                        app.ui.status = format!("无法打开 CapCraft：{error}");
                    }
                }
                None => app.ui.status = "当前 APK 未包含 CapCraft 模块".to_owned(),
            }
        }

        let nv = ui.add_enabled(false, egui::Button::new("NV（暂不可用）"));
        app.auto.add("settings.layout.NV", nv.rect, "NV（暂不可用）");
        button_rects.push(nv.rect);
    });

    if !native_layout_rects_valid(parent_bounds, existing_content_bottom, &button_rects) {
        app.ui.status = "布局切换按钮布局验收失败：检测到重叠或超出设置区域".to_owned();
    }
}

/// Check real egui response rectangles: every control must stay in the Settings
/// content bounds, with at least four points between neighboring control bounds.
fn native_layout_rects_valid(bounds: egui::Rect, previous_content_bottom: f32, rects: &[egui::Rect]) -> bool {
    rects.iter().all(|rect| {
        bounds.contains_rect(*rect) && rect.min.y >= previous_content_bottom + 4.0
    })
        && (0..rects.len()).all(|i| {
            ((i + 1)..rects.len()).all(|j| !rects[i].expand(2.0).intersects(rects[j]))
        })
}

#[cfg(test)]
mod native_layout_geometry_tests {
    use super::native_layout_rects_valid;
    use egui::{pos2, Rect};

    #[test]
    fn layout_controls_must_not_overlap() {
        let bounds = Rect::from_min_max(pos2(0.0, 0.0), pos2(320.0, 80.0));
        let rects = [
            Rect::from_min_max(pos2(8.0, 48.0), pos2(52.0, 76.0)),
            Rect::from_min_max(pos2(60.0, 48.0), pos2(104.0, 76.0)),
            Rect::from_min_max(pos2(112.0, 48.0), pos2(180.0, 76.0)),
        ];
        assert!(native_layout_rects_valid(bounds, 40.0, &rects));
    }

    #[test]
    fn layout_controls_reject_overlap_and_out_of_bounds() {
        let bounds = Rect::from_min_max(pos2(0.0, 0.0), pos2(320.0, 80.0));
        let overlap = [
            Rect::from_min_max(pos2(8.0, 8.0), pos2(72.0, 36.0)),
            Rect::from_min_max(pos2(68.0, 8.0), pos2(112.0, 36.0)),
        ];
        let outside = [Rect::from_min_max(pos2(280.0, 8.0), pos2(340.0, 36.0))];
        assert!(!native_layout_rects_valid(bounds, 0.0, &overlap));
        assert!(!native_layout_rects_valid(bounds, 0.0, &outside));
        let overlaps_existing_control = [
            Rect::from_min_max(pos2(8.0, 38.0), pos2(52.0, 66.0)),
        ];
        assert!(!native_layout_rects_valid(bounds, 40.0, &overlaps_existing_control));
    }
}

'''
    source = once(source, helper_anchor, helper + helper_anchor, "Settings layout chooser renderer")
    path.write_text(source, encoding="utf-8")


def patch_generator(builder: Path) -> None:
    path = builder / "lib/build-common.sh"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        return
    anchor = '    let save_file_bridge = bridge.clone_ref();\n    let save_file_state = Arc::clone(&state);\n    Hooks {\n'
    replacement = '''    let save_file_bridge = bridge.clone_ref();
    let save_file_state = Arc::clone(&state);
    // AE_NATIVE_LAYOUT_SETTINGS_UI_V2
    let native_layout_open_bridge = bridge.clone_ref();
    let native_layout_poll_bridge = bridge.clone_ref();
    Hooks {
        open_native_layout: Some(Box::new(move |layout: &str| native_layout_open_bridge.open_native_layout(layout))),
        poll_native_layout_result: Some(Box::new(move || native_layout_poll_bridge.poll_native_layout_result())),
'''
    path.write_text(once(source, anchor, replacement, "Android SAF Hooks native layout closures"), encoding="utf-8")


def main() -> None:
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    builder = Path(os.environ["ARTCRAFT_BUILDER_DIR"]).resolve()
    patch_hooks(effectcraft)
    patch_settings(effectcraft)
    patch_generator(builder)

    hooks = effectcraft / "crates/ui-egui/src/hooks.rs"
    settings = effectcraft / "crates/ui-egui/src/panels/settings.rs"
    generator = builder / "lib/build-common.sh"
    for path in (hooks, settings, generator):
        if MARKER not in path.read_text(encoding="utf-8"):
            raise SystemExit(f"Native layout Settings marker missing from {path}")
    header = effectcraft / "crates/ui-egui/src/header.rs"
    if header.is_file() and "native_layout_buttons" in header.read_text(encoding="utf-8"):
        raise SystemExit("Native layout controls are still wired into the editing toolbar.")
    print("Native layout controls are appended to Ae Settings after existing General-page controls.")
    print("Actual egui response rectangles are checked for overlap and Settings-content bounds.")
    print("AM and CapCraft use the Android Activity bridge; NV remains disabled.")
    print("This is a source/UI gate; final APK packaging and device interaction remain separate gates.")


if __name__ == "__main__":
    main()
