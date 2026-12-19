#!/usr/bin/env python3
"""Wire the Android native-layout Activity bridge into EffectCraft's real egui UI."""
from __future__ import annotations
import os
from pathlib import Path

MARKER = "AE_NATIVE_LAYOUT_UI_WIRING_V1"

def once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {count}")
    return source.replace(old, new, 1)

def patch_hooks(root: Path) -> None:
    path = root / "crates/ui-egui/src/hooks.rs"
    s = path.read_text(encoding="utf-8")
    if MARKER in s:
        return
    anchor = "    pub app_action: Option<Box<dyn Fn(&str) -> bool>>,\n"
    fields = anchor + """    // AE_NATIVE_LAYOUT_UI_WIRING_V1
    /// Launch a separately namespaced native Android editor Activity (AM or CapCraft).
    pub open_native_layout: Option<Box<dyn Fn(&str) -> Result<(), String>>>,
    /// Drain a layout request returned by a child Activity after it finishes.
    pub poll_native_layout_result: Option<Box<dyn Fn() -> Result<Option<String>, String>>>,
"""
    s = once(s, anchor, fields, "native layout host hooks")
    path.write_text(s, encoding="utf-8")

def patch_header(root: Path) -> None:
    path = root / "crates/ui-egui/src/header.rs"
    s = path.read_text(encoding="utf-8")
    if MARKER in s:
        return
    s = once(
        s,
        "pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {\n",
        """pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {
    // AE_NATIVE_LAYOUT_UI_WIRING_V1
    // A child editor returns its next requested layout through the Android Activity result queue.
    let returned = app.hooks.poll_native_layout_result.as_ref().and_then(|poll| match poll() {
        Ok(value) => value,
        Err(error) => { app.ui.status = error; None }
    });
    if let Some(layout) = returned {
        if let Some(open) = app.hooks.open_native_layout.as_ref() {
            if let Err(error) = open(&layout) { app.ui.status = error; }
        }
    }
""",
        "native layout result polling",
    )
    s = once(
        s,
        "    let rx = community_buttons(app, ui, p, rect.max.x - 10.0, cy);\n    let mut rx = appearance_button(app, ui, rx, cy);\n",
        """    // Keep Export visible on compact Android screens without replacing native layout controls.
    let export_rect = Rect::from_min_max(pos2(rect.max.x - 58.0, cy - 13.0), pos2(rect.max.x - 6.0, cy + 13.0));
    let export_response = ui.interact(export_rect, egui::Id::new("header-export-render-queue"), Sense::click());
    p.rect_filled(export_rect, 7.0, if export_response.hovered() { t.accent.gamma_multiply(1.15) } else { t.accent });
    p.text(export_rect.center(), Align2::CENTER_CENTER, tr("Export"), Tokens::semibold(12.0), Color32::WHITE);
    app.auto.add_response("header.export", &export_response, "Export");
    if export_response.clicked() {
        app.show_panel(crate::dock::PanelKind::RenderQueue);
    }
    let mut rx = community_buttons(app, ui, p, export_rect.min.x - 6.0, cy);
    rx = native_layout_buttons(app, ui, p, rx, cy);
    rx = appearance_button(app, ui, rx, cy);
""",
        "native layout and Export button placement",
    )
    anchor = "/// The Discord pill and the GitHub and website buttons, right to left from `rx`; returns the new `rx`.\n"
    helper = r'''/// Native Android editor layouts. The selected Ae surface remains the current host;
/// AM and CapCraft are launched as their own native Activities, never as a visual imitation.
fn native_layout_buttons(app: &mut EffectcraftApp, ui: &mut egui::Ui, p: &egui::Painter, mut rx: f32, cy: f32) -> f32 {
    let t = app.tokens;
    for (label, layout, width) in [("CapCraft", "CapCraft", 58.0), ("AM", "AM", 34.0), ("Ae", "Ae", 34.0)] {
        let r = Rect::from_min_max(pos2(rx - width, cy - 12.0), pos2(rx, cy + 12.0));
        let selected = layout == "Ae";
        let response = ui.interact(r, egui::Id::new(("native-layout", layout)), Sense::click());
        p.rect_filled(r, 7.0, if selected { t.accent } else if response.hovered() { t.hover } else { t.panel_bg });
        p.text(r.center(), Align2::CENTER_CENTER, label, Tokens::semibold(10.0), t.text);
        if response.clicked() && !selected {
            match app.hooks.open_native_layout.as_ref() {
                Some(open) => if let Err(error) = open(layout) { app.ui.status = error; },
                None => app.ui.status = "当前构建未包含原生布局模块".to_owned(),
            }
        }
        app.auto.add(&format!("header.nativeLayout.{layout}"), r, label);
        rx = r.min.x - 3.0;
    }
    rx
}

'''
    s = once(s, anchor, helper + anchor, "native layout button renderer")
    path.write_text(s, encoding="utf-8")

def patch_generator(builder: Path) -> None:
    path = builder / "lib/launcher_generator.py"
    s = path.read_text(encoding="utf-8")
    if MARKER in s:
        return
    anchor = '    let save_file_bridge = bridge.clone_ref();\n    let save_file_state = Arc::clone(&state);\n    Hooks {\n'
    replacement = '''    let save_file_bridge = bridge.clone_ref();
    let save_file_state = Arc::clone(&state);
    // AE_NATIVE_LAYOUT_UI_WIRING_V1
    let native_layout_open_bridge = bridge.clone_ref();
    let native_layout_poll_bridge = bridge.clone_ref();
    Hooks {
        open_native_layout: Some(Box::new(move |layout: &str| native_layout_open_bridge.open_native_layout(layout))),
        poll_native_layout_result: Some(Box::new(move || native_layout_poll_bridge.poll_native_layout_result())),
'''
    s = once(s, anchor, replacement, "EffectCraft Android SAF Hooks native layout closures")
    path.write_text(s, encoding="utf-8")

def main() -> None:
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    builder = Path(os.environ["ARTCRAFT_BUILDER_DIR"]).resolve()
    patch_hooks(effectcraft)
    patch_header(effectcraft)
    patch_generator(builder)
    for path in (effectcraft / "crates/ui-egui/src/hooks.rs", effectcraft / "crates/ui-egui/src/header.rs", builder / "lib/launcher_generator.py"):
        if MARKER not in path.read_text(encoding="utf-8"):
            raise SystemExit(f"Native layout UI marker missing from {path}")
    print("Native AM/CapCraft layout requests are wired from the EffectCraft toolbar to the Android JNI bridge.")
    print("This is source-level UI routing; module inclusion and a successful APK build remain separate gates.")

if __name__ == "__main__":
    main()
