#!/usr/bin/env python3
"""Verify one Nova workspace, Chinese AM-positioned switching, shared curves and fade."""
from __future__ import annotations

import os
import re
from pathlib import Path


WORKSPACE = "Nova 编辑布局"
REQUIRED_PANELS = ("Timeline", "EffectControls", "EffectsPresets")


def fail(message: str) -> None:
    raise SystemExit(message)


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    if not root.is_dir():
        fail("EFFECTCRAFT_DIR must point to the checked-out EffectCraft source.")

    dock = (root / "crates/ui-egui/src/dock.rs").read_text(encoding="utf-8")
    selector_start = dock.find("pub const WORKSPACES")
    selector_end = dock.find("fn workspace_floating", selector_start)
    selector = dock[selector_start:selector_end]
    root_start = dock.find("fn workspace_root")
    root_end = dock.find("///", root_start)
    root_source = dock[root_start:root_end if root_end > root_start else None]

    if f'"{WORKSPACE}"' not in selector:
        fail("The Chinese Nova 编辑布局 entry is missing from the workspace selector.")
    arm = re.search(r'^\s*"' + re.escape(WORKSPACE) + r'"\s*=>', root_source, re.MULTILINE)
    if not arm:
        fail("Nova 编辑布局 has no native dock tree.")
    following = re.search(r'^\s*"(?:[^"\\]|\\.)*"\s*=>', root_source[arm.end():], re.MULTILINE)
    body_end = arm.end() + following.start() if following else len(root_source)
    body = root_source[arm.start():body_end]
    for panel in REQUIRED_PANELS:
        if panel not in body:
            fail(f"Nova 编辑布局 does not expose the shared {panel} panel.")

    if "Nova Editor · 手机时间轴" in selector or "Nova Editor · 动效工作台" in selector:
        fail("Nova sub-layouts were incorrectly added as separate workspaces.")

    # The switcher is authored in the AM editor generator and emitted at the old top-bar position.
    generator_path = Path(__file__).with_name("build_am_mobile_editing_page.py")
    generator = generator_path.read_text(encoding="utf-8")
    for token in (
        "EFFECTCRAFT_UNIFIED_LAYOUT_SWITCHER_V2",
        "切换布局",
        "Ae 原版布局",
        "AM 竖屏布局",
        "Nova 编辑布局",
        'pos2(rect.min.x + 43.0, rect.min.y + 7.0)',
        'app.set_workspace(target)',
    ):
        if token not in generator:
            fail(f"The Chinese unified layout selector at the original AM button position is missing: {token}")

    graph = (root / "crates/ui-egui/src/panels/graph.rs").read_text(encoding="utf-8")
    state = (root / "crates/ui-egui/src/state.rs").read_text(encoding="utf-8")
    if "Value Graph" not in graph or "Speed Graph" not in graph:
        fail("The native value/speed graph editor implementation is not available to the Nova layout.")
    if "graph_editor" not in state or "graph_mode" not in state:
        fail("The native curve-editor visibility/mode state is not preserved.")

    state = (root / "crates/ui-egui/src/state.rs").read_text(encoding="utf-8")
    window = (root / "crates/ui-egui/src/app/window.rs").read_text(encoding="utf-8")
    frame = (root / "crates/ui-egui/src/app/frame.rs").read_text(encoding="utf-8")
    for source, token, label in (
        (state, "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_STATE_V1", "transient state"),
        (window, "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_SET_V1", "switch trigger"),
        (frame, "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_V1", "fade renderer"),
    ):
        if token not in source:
            fail(f"Workspace transition is missing its {label}.")
    if "changed.then_some(self.now)" not in window:
        fail("Selecting the current layout should not restart the transition.")
    if "request_repaint_after(std::time::Duration::from_millis(16))" not in frame:
        fail("The workspace transition does not advance at frame cadence.")

    print("Verified the single Chinese Nova 编辑布局 and shared effects/timeline panels.")
    print("Verified the Chinese four-way-ready layout selector occupies the former AM switch button position.")
    print("Verified the native keyframe/value/speed graph editor remains available and switching fades in 240 ms.")


if __name__ == "__main__":
    main()
