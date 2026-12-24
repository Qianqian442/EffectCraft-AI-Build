#!/usr/bin/env python3
"""Poll native editor return requests on Ae Home; layout controls live under Home settings."""
from __future__ import annotations

import os
from pathlib import Path

POLL_MARKER = "EFFECTCRAFT_HOME_NATIVE_LAYOUT_RESULT_POLLING_V1"


def once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source anchor, found {count}")
    return source.replace(old, new, 1)


def patch_home(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    if POLL_MARKER not in source:
        show_anchor = "pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {\n"
        show_patch = """pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {
    // EFFECTCRAFT_HOME_NATIVE_LAYOUT_RESULT_POLLING_V1
    // Home is a valid return point for the genuine AM and CapCraft Activities.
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
        source = once(source, show_anchor, show_patch, "Home native Activity result polling")

    # The obsolete repository shortcut is removed; editor layout controls are not drawn
    # in the Home quick-start panel. They are placed under account/plugin settings instead.
    github_entry = '        (Icon::Code, "EffectCraft on GitHub", "help.github"),\n'
    if github_entry in source:
        source = source.replace(github_entry, "", 1)
    elif '"EffectCraft on GitHub"' in source or '"help.github"' in source:
        raise SystemExit("The Home GitHub link changed unexpectedly; refusing a partial removal.")

    if POLL_MARKER not in source:
        raise SystemExit("Native Activity result polling was not installed on Ae Home.")
    if "native_layout_switcher(app, ui, p, x0, y, w)" in source:
        raise SystemExit("Native layout buttons must be placed under Home settings, not the quick-start area.")
    path.write_text(source, encoding="utf-8")


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    path = root / "crates/ui-egui/src/panels/home.rs"
    if not path.is_file():
        raise SystemExit(f"EffectCraft Home panel source is missing: {path}")
    patch_home(path)
    source = path.read_text(encoding="utf-8")
    if POLL_MARKER not in source:
        raise SystemExit("Native Activity result polling is missing from the Ae Home page.")
    if "native_layout_switcher(" in source:
        raise SystemExit("The obsolete quick-start layout switcher is still present.")
    if "EffectCraft on GitHub" in source:
        raise SystemExit("The obsolete EffectCraft code repository shortcut remains on Home.")
    print("Ae Home polls native Activity return requests; layout controls stay under Home account settings.")


if __name__ == "__main__":
    main()
