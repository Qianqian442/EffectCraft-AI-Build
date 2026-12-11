#!/usr/bin/env python3
"""Move persisted Ae-drawn AM portrait workspaces back to the original Ae editor on upgrade."""
from __future__ import annotations

import os
from pathlib import Path


MARKER = "EFFECTCRAFT_MIGRATE_LEGACY_AM_IMITATION_WORKSPACE_V1"


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    path = root / "crates/ui-egui/src/workspace_state.rs"
    if not path.is_file():
        raise SystemExit(f"Workspace-state source is missing: {path}")
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        print("Legacy AM imitation workspace migration is already installed.")
        return

    old = """                let snapshot = if legacy::is_legacy(&value) {
                    let (snapshot, windows) = legacy::migrate(value, ui)?;
                    original = Some(text);
                    outer = windows;
                    snapshot
                } else if value.get("version").is_none() {
                    return Err("not a workspace file".to_string());
                } else {
                    serde_json::from_value::<Snapshot>(value).map_err(|e| e.to_string())?
                };
                snapshot.validate()?;"""
    new = """                let mut snapshot = if legacy::is_legacy(&value) {
                    let (snapshot, windows) = legacy::migrate(value, ui)?;
                    original = Some(text.clone());
                    outer = windows;
                    snapshot
                } else if value.get("version").is_none() {
                    return Err("not a workspace file".to_string());
                } else {
                    serde_json::from_value::<Snapshot>(value).map_err(|e| e.to_string())?
                };
                // EFFECTCRAFT_MIGRATE_LEGACY_AM_IMITATION_WORKSPACE_V1
                // Earlier Ae builds persisted an Ae-drawn portrait AM-like screen as "AM 竖屏".
                // It is not the independent upstream AM editor. Restore Ae on upgrade, preserve
                // every user's other saved workspace, and back up the old snapshot before rewriting.
                if snapshot.workspace == "AM 竖屏" {
                    if original.is_none() {
                        original = Some(text.clone());
                    }
                    snapshot.workspace = "Default".into();
                    snapshot.dock = Workspace::new(crate::dock::workspace("Default"));
                    snapshot.saved_workspaces.remove("AM 竖屏");
                }
                snapshot.validate()?;"""
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Workspace migration anchor expected exactly once; found {count}. Refusing a broad edit.")
    source = source.replace(old, new, 1)
    if MARKER not in source:
        raise SystemExit("Legacy AM workspace migration did not install its marker.")
    path.write_text(source, encoding="utf-8")
    print("Installed a one-time migration: the old AM imitation layout restores Ae and is backed up as workspaces.old.json.")


if __name__ == "__main__":
    main()
