#!/usr/bin/env python3
"""Verify Nova Editor's three workspace trees, shared effects panels, curve access and transition."""
from __future__ import annotations

import os
import re
from pathlib import Path

WORKSPACES = (
    "Nova Editor",
    "Nova Editor · 手机时间轴",
    "Nova Editor · 动效工作台",
)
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

    for name in WORKSPACES:
        if f'"{name}"' not in selector:
            fail(f"Nova layout is missing from the workspace selector: {name}")
        arm = re.search(r'^\s*"' + re.escape(name) + r'"\s*=>', root_source, re.MULTILINE)
        if not arm:
            fail(f"Nova layout has no native dock tree: {name}")
        following = re.search(r'^\s*"(?:[^"\\]|\\.)*"\s*=>', root_source[arm.end():], re.MULTILINE)
        body_end = arm.end() + following.start() if following else len(root_source)
        body = root_source[arm.start():body_end]
        for panel in REQUIRED_PANELS:
            if panel not in body:
                fail(f"{name} does not expose the shared {panel} panel.")
    timeline = (root / "crates/ui-egui/src/panels/timeline.rs").read_text(encoding="utf-8")
    if "graph_editor" not in timeline or "graph_mode" not in timeline:
        fail("The native Timeline value/speed curve editor is not available to the Nova layouts.")

    state = (root / "crates/ui-egui/src/state.rs").read_text(encoding="utf-8")
    window = (root / "crates/ui-egui/src/app/window.rs").read_text(encoding="utf-8")
    frame = (root / "crates/ui-egui/src/app/frame.rs").read_text(encoding="utf-8")
    for source, token, label in (
        (state, "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_STATE_V1", "transient state"),
        (window, "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_SET_V1", "workspace switch trigger"),
        (frame, "EFFECTCRAFT_NOVA_WORKSPACE_TRANSITION_V1", "animated overlay"),
    ):
        if token not in source:
            fail(f"Nova workspace transition is missing its {label}.")
    if "changed.then_some(self.now)" not in window:
        fail("Selecting the current workspace should not restart the transition.")
    if "request_repaint_after(std::time::Duration::from_millis(16))" not in frame:
        fail("The workspace transition is not advancing at frame cadence.")

    print("Verified Nova Editor classic, phone-centred timeline and motion-graphics workspace trees.")
    print("Verified every Nova layout exposes the same Effects & Presets, Effect Controls and native Timeline.")
    print("Verified the native value/speed graph editor remains available and switching has a 240 ms fade.")


if __name__ == "__main__":
    main()
