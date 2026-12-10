#!/usr/bin/env python3
"""Replace the legacy bespoke AM UI with the AbsentMotion-derived native Ae workspace.

The old AM home, editor surface, effect browser and AM-specific effect panels are not
installed. The only code reused from the old AM layout script is the Android portrait
orientation bridge; all visible AM UI is supplied by absentmotion_native_editor.rs.
"""
from __future__ import annotations

import os
import runpy
from pathlib import Path


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source anchor, found {count}")
    return source.replace(old, new, 1)


def patch_am_editor(effectcraft: Path, repo: Path) -> None:
    ui = effectcraft / "crates/ui-egui/src"
    source_path = repo / ".github/scripts/absentmotion_native_editor.rs"
    if not source_path.is_file():
        raise SystemExit(f"AbsentMotion-derived AM editor source is missing: {source_path}")
    source = source_path.read_text(encoding="utf-8")
    required = (
        "AbsentMotion-derived",
        "crate::panels::viewer::show",
        'exec(app, "prop.select"',
        'exec(app, "prop.addKey"',
        'exec(app, "prop.toggleKey"',
        'exec(app, "prop.set"',
        "KEY_INACTIVE",
        "effectcraft_engine::effects::all()",
        "effectcraft_engine::effects::categories()",
        'exec(app, "keys.setEase"',
        'exec(app, "keys.select"',
        "draw_keyframe_toolbar",
        "draw_curve_handle",
        'exec(app, "layer.setSwitch"',
    )
    missing = [token for token in required if token not in source]
    if missing:
        raise SystemExit("AM port is incomplete: " + ", ".join(missing))
    (ui / "am_editor.rs").write_text(source, encoding="utf-8")

    lib = ui / "lib.rs"
    lib_source = lib.read_text(encoding="utf-8")
    if "pub mod am_editor;" not in lib_source:
        lib_source = replace_once(lib_source, "pub mod panels;\n", "pub mod panels;\npub mod am_editor;\n", "AM module declaration")
        lib.write_text(lib_source, encoding="utf-8")

    dock = ui / "dock.rs"
    dock_source = dock.read_text(encoding="utf-8")
    if '"AM 竖屏"' not in dock_source:
        dock_source = replace_once(
            dock_source,
            '    "Small Screen",\n',
            '    "Small Screen",\n    "AM 竖屏",\n',
            "AM workspace registry",
        )
    if '"AM 竖屏" =>' not in dock_source:
        dock_source = replace_once(
            dock_source,
            '    match name {\n',
            '    match name {\n        "AM 竖屏" => tabs(&[Composition], 0),\n',
            "AM dock fallback",
        )
    dock.write_text(dock_source, encoding="utf-8")

    frame = ui / "app/frame.rs"
    frame_source = frame.read_text(encoding="utf-8")
    marker = "// EFFECTCRAFT_ABSENTMOTION_FULL_WORKSPACE_V1"
    if marker not in frame_source:
        anchor = "        let full = ui.max_rect();\n"
        branch = """        let full = ui.max_rect();
        if self.ui.workspace == "AM 竖屏" {
            // EFFECTCRAFT_ABSENTMOTION_FULL_WORKSPACE_V1
            // Replace the entire old Home/Dock/AM surface; this route also owns the
            // launch Home screen. No legacy AM home, timeline or effect browser is drawn.
            crate::color_picker::note_dialog(&ctx, self.dialog);
            crate::am_editor::show(self, ui, full);
            #[cfg(not(target_arch = "wasm32"))]
            prefs_live::dropped_files(self, ui, full);
            panels::dialogs::show(self, &ctx);
            updates_ui::show(self, &ctx);
            panels::scriptui_view::sync_panels(self);
            panels::scriptui_view::show_windows(self, &ctx);
            panels::learn::coach(self, &ctx);
            let lift = panels::media_panels::import_card(self, ui, full);
            self.draw_toast(ui, full, lift);
            return;
        }
"""
        frame_source = replace_once(frame_source, anchor, branch, "full AM workspace route")
        frame.write_text(frame_source, encoding="utf-8")


def patch_android_portrait_only(effectcraft: Path, builder: Path, repo: Path) -> None:
    # Keep only the established orientation bridge from the retired script. Do not call
    # patch_dock(), patch_home_surface(), patch_native_effect_touch_behavior(), or any
    # other legacy visual mutation function.
    legacy_script = repo / ".github/scripts/add_am_mobile_layout.py"
    if not legacy_script.is_file():
        raise SystemExit("Android portrait bridge source is missing.")
    legacy = runpy.run_path(str(legacy_script))
    legacy["patch_workspace_selection"](effectcraft)
    legacy["patch_android_layout_module"](effectcraft)
    legacy["patch_activity"](builder)


def main() -> None:
    repo = Path(__file__).resolve().parents[2]
    effectcraft = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    builder = Path(os.environ.get("ARTCRAFT_DIR", "")).resolve()
    if not effectcraft.is_dir() or not builder.is_dir():
        raise SystemExit("EFFECTCRAFT_DIR and ARTCRAFT_DIR must point to the checked-out source trees.")
    patch_am_editor(effectcraft, repo)
    patch_android_portrait_only(effectcraft, builder, repo)

    ui = effectcraft / "crates/ui-egui/src"
    home = (ui / "panels/home.rs").read_text(encoding="utf-8")
    frame = (ui / "app/frame.rs").read_text(encoding="utf-8")
    am = (ui / "am_editor.rs").read_text(encoding="utf-8")
    dock = (ui / "dock.rs").read_text(encoding="utf-8")
    if "EFFECTCRAFT_AM_PORTRAIT_HOME_V1" in home or "show_am_portrait_home" in home:
        raise SystemExit("The old bespoke AM Home is still installed.")
    if "EFFECTCRAFT_AM_INDEPENDENT_EDITOR_SURFACE_V1" in am or "EFFECTCRAFT_AM_SINGLE_MOTION_WORKSPACE_V1" in am:
        raise SystemExit("Legacy AM editor surface code remains in the replacement module.")
    for token in (
        "EFFECTCRAFT_ABSENTMOTION_FULL_WORKSPACE_V1",
        'crate::am_editor::show(self, ui, full);',
        '"AM 竖屏"',
    ):
        if token not in frame + dock:
            raise SystemExit(f"Full AM workspace route is missing: {token}")
    if "effectcraft_engine::effects::all()" not in am or "effectcraft_engine::effects::categories()" not in am:
        raise SystemExit("AM effect browser is not backed by Ae's complete effect registry.")
    print("Replaced the entire AM Home/editor/effect-browser surface with the AbsentMotion-derived Ae workspace.")
    print("The old custom AM Home, old AM editor and old AM effect-browser patches are not run.")
    print("Only the Android portrait-orientation bridge is retained from the retired layout script.")
    print("Ae project data, native render preview, EffectCraft commands and the full effect/plugin registry remain the execution backend.")


if __name__ == "__main__":
    main()
