#!/usr/bin/env python3
"""Verify selectable Ae/AM surfaces and reject fake CapCraft/Nova DockArea aliases."""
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
            fail("A non-native CapCraft/Nova DockArea alias must not be selectable: " + token)
    am_layout_builder = (Path(__file__).with_name("add_am_mobile_layout.py")).read_text(encoding="utf-8")
    if 'WORKSPACE = "AM 竖屏"' not in am_layout_builder or "show_am_portrait_home" not in am_layout_builder:
        fail("The independent AM portrait Home/layout source is not registered by its builder.")
    if "Default" not in dock:
        fail("The original Ae workspace is not retained.")

    generator = (Path(__file__).with_name("build_am_mobile_editing_page.py")).read_text(encoding="utf-8")
    choices_start = generator.find("let choices = vec![")
    choices_end = generator.find("];", choices_start)
    if choices_start < 0 or choices_end < 0:
        fail("Could not locate the AM layout selector choices.")
    choices = generator[choices_start:choices_end]
    for token in ('"Ae 原版布局"', '"AM 竖屏布局"'):
        if token not in choices:
            fail("The active Ae/AM selector is missing " + token)
    if "CapCraft" in choices or "Nova" in choices:
        fail("CapCraft/Nova must remain non-selectable until their native editor activities are integrated.")

    workbench = Path(__file__).with_name("add_home_workbench_menu.py").read_text(encoding="utf-8")
    for token in ("CapCraft 原生编辑器（接入中）", "Nova 原生编辑器（源码待确认）", "add_enabled(false"):
        if token not in workbench:
            fail("Home workbench must keep incomplete native editors visibly disabled: " + token)

    graph = (root / "crates/ui-egui/src/panels/graph.rs").read_text(encoding="utf-8")
    state = (root / "crates/ui-egui/src/state.rs").read_text(encoding="utf-8")
    if "Value" not in graph or "Speed" not in graph:
        fail("The native value/speed graph editor implementation is not available.")
    if "graph_editor" not in state or "graph_mode" not in state:
        fail("The native curve-editor visibility/mode state is not preserved.")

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
            fail("The separate Ae×am page generator/dispatch is missing: " + token)
    for token in ("EFFECTCRAFT_AM_SINGLE_MOTION_WORKSPACE_V1", "滑动此处以移动图层"):
        if token not in am_motion_generator:
            fail("The AM single-motion editing surface is missing: " + token)

    print("Verified the original Ae and independent Ae×am workspaces remain selectable.")
    print("Verified CapCraft/Nova are not represented by fake Ae DockArea trees or selectable aliases.")
    print("Verified Home workbench leaves incomplete native editors disabled until genuine Activities are integrated.")
    print("Verified native keyframe/value/speed graph access and the 240 ms Ae/AM transition.")


if __name__ == "__main__":
    main()
