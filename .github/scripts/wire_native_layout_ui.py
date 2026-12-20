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
    """Poll Activity results without changing Ae's existing editor toolbar layout."""
    path = root / "crates/ui-egui/src/header.rs"
    source = path.read_text(encoding="utf-8")
    marker = "AE_NATIVE_LAYOUT_RESULT_POLLING_V1"
    if marker in source:
        return
    anchor = "pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {\\n"
    polling = """pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {
    // AE_NATIVE_LAYOUT_RESULT_POLLING_V1
    // Returning from a genuine AM/CapCraft Activity may request another host layout.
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
    source = once(source, anchor, polling, "native Activity result polling")
    path.write_text(source, encoding="utf-8")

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
    hooks = effectcraft / "crates/ui-egui/src/hooks.rs"
    header = effectcraft / "crates/ui-egui/src/header.rs"
    generator = builder / "lib/launcher_generator.py"
    if MARKER not in hooks.read_text(encoding="utf-8"):
        raise SystemExit(f"Native layout hook fields are missing from {hooks}")
    if "AE_NATIVE_LAYOUT_RESULT_POLLING_V1" not in header.read_text(encoding="utf-8"):
        raise SystemExit(f"Native Activity result polling is missing from {header}")
    if MARKER not in generator.read_text(encoding="utf-8"):
        raise SystemExit(f"Native layout JNI closures are missing from {generator}")
    if "native_layout_buttons" in header.read_text(encoding="utf-8"):
        raise SystemExit("Native layout buttons must stay on Home; the Ae editor toolbar must remain unchanged.")
    print("Native Activity result handling is wired; Ae's existing editor toolbar is unchanged.")

if __name__ == "__main__":
    main()
