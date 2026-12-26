#!/usr/bin/env python3
"""Keep native editor layout launch controls inside the Ae Settings dialog."""
from __future__ import annotations

import os
from pathlib import Path

HOME_MARKER = "EFFECTCRAFT_HOME_LAYOUT_SURFACE_MENU_V4"
SETTINGS_MARKER = "EFFECTCRAFT_HOME_NATIVE_LAYOUT_SWITCHER_V1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {count}")
    return source.replace(old, new, 1)


def patch_settings_dialog(root: Path) -> None:
    path = root / "crates/ui-egui/src/panels/settings.rs"
    if not path.is_file():
        raise SystemExit(f"EffectCraft Settings dialog source is missing: {path}")
    source = path.read_text(encoding="utf-8")
    if SETTINGS_MARKER in source:
        for token in ('native_layout = Some("AM")', 'native_layout = Some("CapCraft")',
                      "app.hooks.open_native_layout.as_ref()", "NV 布局（开发中）"):
            if token not in source:
                raise SystemExit("Home Settings layout switcher is incomplete: " + token)
        return

    state_anchor = "    let (mut ok, mut cancel) = (false, false);"
    state_new = """    let mut home_workspace: Option<&'static str> = None;
    let mut native_layout: Option<&'static str> = None;
    let (mut ok, mut cancel) = (false, false);"""
    source = replace_once(source, state_anchor, state_new, "Settings layout selection state")

    sidebar_anchor = """                        ctx.memory_mut(|m| m.move_focus(egui::FocusDirection::None));
                    }
                });
            });
            ui.separator();"""
    sidebar_new = """                        ctx.memory_mut(|m| m.move_focus(egui::FocusDirection::None));
                    }
                });
                // EFFECTCRAFT_HOME_NATIVE_LAYOUT_SWITCHER_V1
                ui.separator();
                ui.label(RichText::new("切换布局").color(t.tab_text_active));
                let r = ui.button("Ae 原版布局");
                app.auto.add("settings.layout.ae", r.rect, "Ae 原版布局");
                if r.clicked() {
                    home_workspace = Some("Default");
                    ok = true;
                }
                let r = ui.button("am布局");
                app.auto.add("settings.layout.am", r.rect, "am布局");
                if r.clicked() {
                    native_layout = Some("AM");
                    ok = true;
                }
                let r = ui.button("CapCraft");
                app.auto.add("settings.layout.capcraft", r.rect, "CapCraft");
                if r.clicked() {
                    native_layout = Some("CapCraft");
                    ok = true;
                }
                let r = ui.add_enabled(false, egui::Button::new("NV 布局（开发中）"));
                app.auto.add("settings.layout.nv", r.rect, "NV 布局（开发中）");
            });
            ui.separator();"""
    source = replace_once(source, sidebar_anchor, sidebar_new, "Settings sidebar layout controls")

    dispatch_anchor = "    app.dialog_state.settings_page = page;"
    dispatch_new = """    app.dialog_state.settings_page = page;
    if let Some(workspace) = home_workspace {
        app.set_workspace(workspace);
    }
    if let Some(layout) = native_layout {
        match app.hooks.open_native_layout.as_ref() {
            Some(open) => if let Err(error) = open(layout) {
                app.ui.status = error;
            },
            None => app.ui.status = "当前构建未包含原生布局模块".to_owned(),
        }
    }"""
    source = replace_once(source, dispatch_anchor, dispatch_new, "Settings native Activity dispatch")
    path.write_text(source, encoding="utf-8")

    check = path.read_text(encoding="utf-8")
    for token in (SETTINGS_MARKER, 'native_layout = Some("AM")',
                  'native_layout = Some("CapCraft")', "app.hooks.open_native_layout.as_ref()",
                  "NV 布局（开发中）"):
        if token not in check:
            raise SystemExit("Settings layout switcher verification failed: " + token)
    if 'native_layout = Some("NV")' in check:
        raise SystemExit("NV must remain disabled and have no launch route.")
    print("Installed Ae/am布局/CapCraft choices in the Settings dialog; NV remains disabled.")


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    home_path = root / "crates/ui-egui/src/panels/home.rs"
    if not home_path.is_file():
        raise SystemExit(f"EffectCraft Home panel source is missing: {home_path}")
    source = home_path.read_text(encoding="utf-8")

    # Remove the retired Home content-card selector; the layout choices now live in Settings.
    if HOME_MARKER in source:
        begin = source.index("    // " + HOME_MARKER)
        end_marker = "    run_actions(app, &ctx, actions);"
        end = source.find(end_marker, begin)
        if end < 0:
            raise SystemExit("Could not find the end of the obsolete Home layout selector.")
        source = source[:begin] + source[end:]

    # Retain the requested removal of the obsolete EffectCraft GitHub/code-repository shortcut.
    github_entry = '        (Icon::Code, "EffectCraft on GitHub", "help.github"),\n'
    if github_entry in source:
        source = source.replace(github_entry, "", 1)
    elif '"EffectCraft on GitHub"' in source or '"help.github"' in source:
        raise SystemExit("The Home GitHub link changed unexpectedly; refusing an unsafe partial removal.")

    if HOME_MARKER in source:
        raise SystemExit("The obsolete Home layout selector is still present.")
    home_path.write_text(source, encoding="utf-8")

    # Persist Ae workspace selection immediately in case Android is force-stopped.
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

    patch_settings_dialog(root)
    print("Removed the obsolete Home layout selector and GitHub shortcut.")
    print("Verified workspace changes are written synchronously on layout switch.")


if __name__ == "__main__":
    main()
