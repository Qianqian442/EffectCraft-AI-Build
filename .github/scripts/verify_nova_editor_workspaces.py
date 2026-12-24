#!/usr/bin/env python3
"""Verify Ae, AM and CapCraft routes and require NV to remain disabled pending NodeVideo."""
from __future__ import annotations

import os
from pathlib import Path


def fail(message: str) -> None:
    raise SystemExit(message)


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    if not root.is_dir():
        fail("EFFECTCRAFT_DIR must point to the checked-out EffectCraft source.")

    dock = (root / "crates/ui-egui/src/dock.rs").read_text(encoding="utf-8")
    for token in (
        "EFFECTCRAFT_NOVA_EDITOR_LAYOUT_V2",
        "EFFECTCRAFT_CAPCRAFT_LAYOUT_V1",
        '"Nova 编辑布局" =>',
        '"CapCraft 布局" =>',
    ):
        if token in dock:
            fail("A non-native CapCraft/NV DockArea alias must not be selectable: " + token)
    if "Default" not in dock:
        fail("The original Ae workspace is not retained.")

    switcher = (Path(__file__).with_name("add_native_editor_workspace_switch.py")).read_text(encoding="utf-8")
    for token in (
        'native_editor = Some("am")',
        'native_editor = Some("capcraft")',
        "crate::native_editors::launch(editor_id)",
        "am布局",
        "CapCraft 原生编辑器",
        'NV 布局（开发中）',
        'add_enabled(false, egui::Button::new("NV 布局（开发中）"))',
    ):
        if token not in switcher:
            fail("Genuine upstream editor switching is missing: " + token)

    account = (root / "crates/ui-egui/src/account.rs").read_text(encoding="utf-8")
    if 'native_editor = Some("nv")' in account:
        fail("The unfinished NV button must not launch an unverified substitute editor.")
    if switcher.count('add_enabled(false, egui::Button::new("NV 布局（开发中）"))') < 1:
        fail("Ae Home must show the unfinished NV button disabled; native AM owns its own Home UI.")
    for token in ('native_editor = Some("am")', 'native_editor = Some("capcraft")'):
        if token not in switcher:
            fail("AM and CapCraft must remain enabled.")

    graph = (root / "crates/ui-egui/src/panels/graph.rs").read_text(encoding="utf-8")
    state = (root / "crates/ui-egui/src/state.rs").read_text(encoding="utf-8")
    if "Value" not in graph or "Speed" not in graph:
        fail("The original Ae value/speed graph editor implementation is not available.")
    if "graph_editor" not in state or "graph_mode" not in state:
        fail("The native Ae curve-editor visibility/mode state is not preserved.")

    window = (root / "crates/ui-egui/src/app/window.rs").read_text(encoding="utf-8")
    frame = (root / "crates/ui-egui/src/app/frame.rs").read_text(encoding="utf-8")
    for source, token, label in (
        (state, "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_STATE_V1", "transient state"),
        (window, "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_SET_V1", "switch trigger"),
        (frame, "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_V1", "fade renderer"),
    ):
        if token not in source:
            fail("Ae/AM workspace transition is missing its " + label)
    if "changed.then_some(self.now)" not in window:
        fail("Selecting the current layout should not restart the transition.")
    if "request_repaint_after(std::time::Duration::from_millis(16))" not in frame:
        fail("The workspace transition does not advance at frame cadence.")

    am_generator = (Path(__file__).with_name("build_am_mobile_editing_page.py")).read_text(encoding="utf-8")
    am_motion_generator = (Path(__file__).with_name("add_am_single_motion_surface.py")).read_text(encoding="utf-8")
    for token in (
        "EFFECTCRAFT_AM_INDEPENDENT_EDITOR_SURFACE_V1",
        'crate::am_editor::show(self, ui, full);',
    ):
        if token not in am_generator:
            fail("The separate Ae×am research surface generator is missing: " + token)
    for token in ("EFFECTCRAFT_AM_SINGLE_MOTION_WORKSPACE_V1", "滑动此处以移动图层"):
        if token not in am_motion_generator:
            fail("The AM single-motion research surface is missing: " + token)

    print("Verified Ae remains; AM and CapCraft route to independent upstream Activities; only NV is disabled.")
    print("Verified no CapCraft/NV Ae DockArea imitation or AM imitation layout is offered as a real editor.")
    print("Verified Ae keyframe/value/speed graph access and the existing workspace transition.")
    

if __name__ == "__main__":
    main()
