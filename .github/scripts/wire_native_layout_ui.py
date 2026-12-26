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
    header = (effectcraft / "crates/ui-egui/src/header.rs").read_text(encoding="utf-8")
    if "native_layout_buttons(" in header or "header.nativeLayout." in header:
        raise SystemExit("Native layout launch buttons must stay in Home settings, not the editor toolbar.")
    print("Native Activity return polling is wired into Ae; editor toolbar remains unchanged.")
    print("AM and CapCraft launch controls are installed separately in Home settings.")

if __name__ == "__main__":
    main()
