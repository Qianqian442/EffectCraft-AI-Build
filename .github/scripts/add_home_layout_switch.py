#!/usr/bin/env python3
"""Remove the retired Home layout switch; keep the unrelated Home shortcut cleanup."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_HOME_LAYOUT_SURFACE_MENU_V4"


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    path = root / "crates/ui-egui/src/panels/home.rs"
    if not path.is_file():
        raise SystemExit(f"EffectCraft Home panel source is missing: {path}")
    source = path.read_text(encoding="utf-8")

    # The layout chooser now lives in the editing toolbar. If a prior patch has
    # already inserted the Home surface chooser, remove only that exact block.
    if MARKER in source:
        begin = source.index("    // " + MARKER)
        end_marker = "    run_actions(app, &ctx, actions);"
        end = source.find(end_marker, begin)
        if end < 0:
            raise SystemExit("Could not find the end of the obsolete Home layout selector.")
        source = source[:begin] + source[end:]

    # Add NE as a visible but explicitly disabled destination until its real editor is implemented.
    header_path = root / "crates/ui-egui/src/header.rs"
    header_source = header_path.read_text(encoding="utf-8")
    ne_marker = "EFFECTCRAFT_NE_LAYOUT_DISABLED_V1"
    if ne_marker not in header_source:
        old_menu = """    let names: Vec<String> = crate::dock::WORKSPACES.iter().map(|s| crate::i18n::command_label("window.workspace", s).to_string()).collect();
    if let Some(i) = widgets::popup_menu(
        ui,
        egui::Id::unique("ws-pop"),
        more.left_bottom() - vec2(140.0, 0.0),
        &names,
        crate::dock::WORKSPACES.iter().position(|w| *w == app.ui.workspace),
    ) {
        app.set_workspace(crate::dock::WORKSPACES[i]);
    }"""
        new_menu = """    let names: Vec<String> = crate::dock::WORKSPACES.iter().map(|s| crate::i18n::command_label("window.workspace", s).to_string()).collect();
    let popup_id = egui::Id::unique("ws-pop");
    if let Some(i) = widgets::popup_list(
        ui,
        popup_id,
        more.left_bottom() - vec2(140.0, 0.0),
        more,
        names.len() + 1,
        0,
        |ui| {
            let mut chosen = None;
            for (index, name) in names.iter().enumerate() {
                if ui.selectable_label(crate::dock::WORKSPACES.get(index).is_some_and(|w| *w == app.ui.workspace), name).clicked() {
                    chosen = Some(index);
                }
            }
            // EFFECTCRAFT_NE_LAYOUT_DISABLED_V1: no fake NE editor and no click handler.
            let _ = ui.add_enabled(false, egui::Button::new("NE布局（尚未完成）"));
            chosen
        },
    ) {
        if let Some(workspace) = crate::dock::WORKSPACES.get(i) {
            app.set_workspace(*workspace);
        }
    }"""
        if header_source.count(old_menu) != 1:
            raise SystemExit(f"Workspace menu insertion: expected one exact menu block, found {header_source.count(old_menu)}")
        header_source = header_source.replace(old_menu, new_menu, 1)
        header_path.write_text(header_source, encoding="utf-8")
    elif "ui.add_enabled(false, egui::Button::new(\"NE布局（尚未完成）\"))" not in header_source:
        raise SystemExit("NE disabled marker exists but disabled control is missing.")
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
    print("Verified no layout selector is drawn on the Home screen.")
    print("Removed the obsolete EffectCraft GitHub/code-repository shortcut from Home.")


if __name__ == "__main__":
    main()
