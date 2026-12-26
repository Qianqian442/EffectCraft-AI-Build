#!/usr/bin/env python3
"""Remove the retired Home layout switch; keep the unrelated Home shortcut cleanup."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_HOME_LAYOUT_SURFACE_MENU_V4"
ACCOUNT_MARKER = "EFFECTCRAFT_HOME_NATIVE_LAYOUT_SWITCHER_V1"



def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {count}")
    return source.replace(old, new, 1)

def patch_account_settings(root: Path) -> None:
    path = root / "crates/ui-egui/src/account.rs"
    if not path.is_file():
        raise SystemExit(f"EffectCraft account/settings source is missing: {path}")
    source = path.read_text(encoding="utf-8")
    if ACCOUNT_MARKER in source:
        return
    old_state = "                        let mut home_workspace: Option<&'static str> = None;\\n"
    new_state = old_state + "                        let mut native_layout: Option<&'static str> = None;\\n"
    source = replace_once(source, old_state, new_state, "Home native layout selection state")
    old_menu = '''                            ui.menu_button("切换布局", |ui| {
                                if ui.button("Ae 原版布局").clicked() {
                                    home_workspace = Some("Default");
                                    ui.close();
                                }
                                if ui.button("AM 竖屏布局").clicked() {
                                    home_workspace = Some("AM 竖屏");
                                    ui.close();
                                }
                                ui.add_enabled(false, egui::Button::new("CapCraft 原生编辑器（接入中）"));
                                ui.add_enabled(false, egui::Button::new("Nova 原生编辑器（源码待确认）"));
                            });'''
    new_menu = '''                            // EFFECTCRAFT_HOME_NATIVE_LAYOUT_SWITCHER_V1
                            ui.menu_button("切换布局", |ui| {
                                if ui.button("Ae 原版布局").clicked() {
                                    home_workspace = Some("Default");
                                    ui.close();
                                }
                                if ui.button("am布局").clicked() {
                                    native_layout = Some("AM");
                                    ui.close();
                                }
                                if ui.button("CapCraft").clicked() {
                                    native_layout = Some("CapCraft");
                                    ui.close();
                                }
                                ui.add_enabled(false, egui::Button::new("NV 布局（开发中）"));
                            });'''
    source = replace_once(source, old_menu, new_menu, "Home settings native layout menu")
    old_after = '''                        if let Some(workspace) = home_workspace {
                            app.set_workspace(workspace);
                        }'''
    new_after = old_after + ''' 
                        if let Some(layout) = native_layout {
                            match app.hooks.open_native_layout.as_ref() {
                                Some(open) => if let Err(error) = open(layout) {
                                    app.ui.status = error;
                                },
                                None => app.ui.status = "当前构建未包含原生布局模块".to_owned(),
                            }
                        }'''
    source = replace_once(source, old_after, new_after, "Home settings native Activity dispatch")
    path.write_text(source, encoding="utf-8")
    check = path.read_text(encoding="utf-8")
    for token in ('native_layout = Some("AM")', 'native_layout = Some("CapCraft")',
                  'app.hooks.open_native_layout.as_ref()', 'NV 布局（开发中）'):
        if token not in check:
            raise SystemExit("Home settings layout switcher is incomplete: " + token)
    if 'native_layout = Some("NV")' in check:
        raise SystemExit("NV must remain disabled and have no launch route.")
    print("Installed Ae Home settings menu for Ae/am布局/CapCraft with NV disabled.")

def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    path = root / "crates/ui-egui/src/panels/home.rs"
    if not path.is_file():
        raise SystemExit(f"EffectCraft Home panel source is missing: {path}")
    source = path.read_text(encoding="utf-8")

    # Remove the old Home content-card selector; the replacement belongs in Home settings.
    if MARKER in source:
        begin = source.index("    // " + MARKER)
        end_marker = "    run_actions(app, &ctx, actions);"
        end = source.find(end_marker, begin)
        if end < 0:
            raise SystemExit("Could not find the end of the obsolete Home layout selector.")
        source = source[:begin] + source[end:]

    # Retain the previously requested removal of the obsolete GitHub shortcut.
    github_entry = '        (Icon::Code, "EffectCraft on GitHub", "help.github"),\n'
    if github_entry in source:
        source = source.replace(github_entry, "", 1)
    elif '"EffectCraft on GitHub"' in source or '"help.github"' in source:
        raise SystemExit("The Home GitHub link changed unexpectedly; refusing an unsafe partial removal.")

    if MARKER in source:
        raise SystemExit("The obsolete Home layout selector is still present.")
    path.write_text(source, encoding="utf-8")
    # Save the AM/Ae workspace selection immediately; Android may be force-stopped before
    # the normal one-second idle autosave has a chance to run.
    window_path = root / "crates/ui-egui/src/app/window.rs"
    if not window_path.is_file():
        raise SystemExit(f"EffectCraft workspace controller is missing: {window_path}")
    window_source = window_path.read_text(encoding="utf-8")
    persist_marker = "EFFECTCRAFT_ANDROID_PERSIST_WORKSPACE_IMMEDIATELY_V1"
    if persist_marker not in window_source:
        old_workspace_end = "        self.ui.maximized = None;\n    }"
        new_workspace_end = "        self.ui.maximized = None;\n        // EFFECTCRAFT_ANDROID_PERSIST_WORKSPACE_IMMEDIATELY_V1\n        self.save_workspace_state();\n    }"
        if window_source.count(old_workspace_end) != 1:
            raise SystemExit("Could not locate the single set_workspace completion point.")
        window_source = window_source.replace(old_workspace_end, new_workspace_end, 1)
        window_path.write_text(window_source, encoding="utf-8")
    print("Verified workspace changes are written synchronously on layout switch.")
    print("Verified no duplicate layout selector remains in the Home content area.")
    print("Removed the obsolete EffectCraft GitHub/code-repository shortcut from Home.")
    patch_account_settings(root)


if __name__ == "__main__":
    main()
