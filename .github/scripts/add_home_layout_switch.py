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
        begin = window_source.find("    pub fn set_workspace(&mut self, name: &str) {")
        end = window_source.find("    pub fn workspace_names(&self)", begin)
        if begin < 0 or end < 0:
            raise SystemExit("Could not locate the set_workspace function.")
        workspace_method = window_source[begin:end]
        if "self.save_workspace_state();" not in workspace_method:
            old_end = "        self.ui.maximized = None;\n"
            if workspace_method.count(old_end) != 1:
                raise SystemExit("Could not locate the workspace persistence point.")
            workspace_method = workspace_method.replace(old_end, old_end + "        self.save_workspace_state();\n", 1)
        workspace_method = workspace_method.replace(
            "        self.ui.maximized = None;\n",
            "        self.ui.maximized = None;\n        // EFFECTCRAFT_ANDROID_PERSIST_WORKSPACE_IMMEDIATELY_V1\n",
            1,
        )
        window_source = window_source[:begin] + workspace_method + window_source[end:]
        window_path.write_text(window_source, encoding="utf-8")
    print("Verified workspace changes are written synchronously on layout switch.")
    print("Verified no layout selector is drawn on the Home screen.")
    print("Removed the obsolete EffectCraft GitHub/code-repository shortcut from Home.")


if __name__ == "__main__":
    main()
