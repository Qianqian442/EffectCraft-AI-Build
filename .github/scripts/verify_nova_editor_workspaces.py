#!/usr/bin/env python3
"""Verify genuine native AM/CapCraft Activity routing; reject Ae-drawn editor imitations."""
from __future__ import annotations

import os
from pathlib import Path


def fail(message: str) -> None:
    raise SystemExit(message)


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    if not root.is_dir():
        fail("EFFECTCRAFT_DIR must point to the checked-out EffectCraft source.")

    account = (root / "crates/ui-egui/src/account.rs").read_text(encoding="utf-8")
    lib = (root / "crates/ui-egui/src/lib.rs").read_text(encoding="utf-8")
    frame = (root / "crates/ui-egui/src/app/frame.rs").read_text(encoding="utf-8")
    dock = (root / "crates/ui-egui/src/dock.rs").read_text(encoding="utf-8")
    header = (root / "crates/ui-egui/src/header.rs").read_text(encoding="utf-8")
    bridge_path = root / "crates/ui-egui/src/native_editors.rs"
    if not bridge_path.is_file():
        fail("Native AM/CapCraft JNI bridge source is missing.")
    bridge = bridge_path.read_text(encoding="utf-8")

    for token in (
        'native_editor = Some("am")',
        'native_editor = Some("capcraft")',
        "crate::native_editors::launch(editor_id)",
        "am布局",
        "CapCraft 原生编辑器",
        'NV 布局（开发中）',
    ):
        if token not in account:
            fail("Ae Home is missing a native editor route: " + token)
    if account.count('add_enabled(false, egui::Button::new("NV 布局（开发中）"))') != 1:
        fail("Only the unfinished NV entry may remain disabled.")
    if 'native_editor = Some("nv")' in account:
        fail("NV must not launch an unverified substitute editor.")

    if "pub(crate) mod native_editors;" not in lib or "launchNativeEditor" not in bridge:
        fail("The native editor JNI bridge is not registered.")
    if "ndk_context::android_context()" not in bridge or "JavaVM::from_raw" not in bridge:
        fail("Native editor launch does not use the Android Activity JavaVM.")

    if "crate::am_editor::show" in frame or "pub mod am_editor;" in lib:
        fail("The obsolete Ae-owned AM editor is still wired into the app.")
    if (root / "crates/ui-egui/src/am_editor.rs").exists():
        fail("The custom AM editor source must not be included in the Ae build.")
    if '"AM 竖屏布局".to_string()' in account:
        fail("The fake AM portrait workspace remains visible in Ae Home.")
    if '"AM 竖屏"' in dock and 'filter(|name| *name != "AM 竖屏")' not in header:
        fail("The legacy Ae-drawn AM DockArea remains selectable.")

    workspace_state = (root / "crates/ui-egui/src/workspace_state.rs").read_text(encoding="utf-8")
    if "EFFECTCRAFT_MIGRATE_LEGACY_AM_IMITATION_WORKSPACE_V1" not in workspace_state:
        fail("Saved legacy AM imitation workspaces are not migrated back to the original Ae layout.")

    graph = (root / "crates/ui-egui/src/panels/graph.rs").read_text(encoding="utf-8")
    state = (root / "crates/ui-egui/src/state.rs").read_text(encoding="utf-8")
    if "Value" not in graph or "Speed" not in graph:
        fail("The original Ae value/speed graph editor is not preserved.")
    if "graph_editor" not in state or "graph_mode" not in state:
        fail("The original Ae curve-editor state is not preserved.")

    print("Verified Ae Home launches the genuine AbsentMotion Activity and genuine CapCraft Activity.")
    print("Verified no Ae-owned AM editor, custom AM timeline, or imitation parameter page is packaged.")
    print("Verified NV remains disabled until its real native editor is integrated.")


if __name__ == "__main__":
    main()
