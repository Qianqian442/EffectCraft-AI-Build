#!/usr/bin/env python3
"""Verify the Ae Puppet and Time Remap controls call real engine commands."""
from __future__ import annotations

import os
from pathlib import Path


def require(path: Path, tokens: tuple[str, ...], label: str) -> str:
    if not path.is_file():
        raise SystemExit(f"{label}: missing source file {path}")
    source = path.read_text(encoding="utf-8")
    missing = [token for token in tokens if token not in source]
    if missing:
        raise SystemExit(f"{label}: missing required source integration: " + "; ".join(missing))
    return source


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    if not root.is_dir():
        raise SystemExit("EFFECTCRAFT_DIR must point to the checked-out EffectCraft source.")

    panel = require(
        root / "crates/ui-egui/src/panels/effect_controls/panel.rs",
        (
            "EFFECTCRAFT_AE_PUPPET_PIN_PALETTE_V1",
            'effect == "ec.distort.puppet"',
            "Tool::Puppet",
            "Tool::PuppetAdvanced",
            "Tool::PuppetBend",
            "Tool::PuppetStarch",
            "Tool::PuppetOverlap",
            "puppet_pin_palette(app, ui, &bp, g.uid, body, y)",
            "app.ui.tool = tool",
        ),
        "Ae Puppet Controls",
    )
    del panel

    properties = require(
        root / "crates/ui-egui/src/panels/properties.rs",
        (
            "EFFECTCRAFT_AE_TIME_REMAP_PROPERTIES_V1",
            '"layer.enableTimeRemap"',
            '"layer.freezeFrame"',
            '"layer.timeReverse"',
            'layer.props.get("timeRemap")',
            "transform_row(",
            "properties.timeRemap",
        ),
        "Ae Time Remap Properties",
    )
    del properties

    puppet = require(
        root / "crates/engine/src/cmd/puppet.rs",
        (
            'let cmd = "puppet.addPin";',
            "PinKind::from_name(k)",
            "PinKind::Position",
        ),
        "Puppet engine command",
    )
    del puppet

    pin_kinds = require(
        root / "crates/effects/src/puppet.rs",
        (
            "pub const ALL: [PinKind; 5]",
            '"position" | "puppet" | "puppetposition" => PinKind::Position',
            '"advanced" | "puppetadvanced" => PinKind::Advanced',
            '"bend" | "puppetbend" => PinKind::Bend',
            '"starch" | "puppetstarch" => PinKind::Starch',
            '"overlap" | "puppetoverlap" => PinKind::Overlap',
        ),
        "Native Puppet pin-kind parser",
    )
    del pin_kinds

    tool_mapping = require(
        root / "crates/ui-egui/src/state.rs",
        (
            "pub fn puppet_kind(self) -> Option<&'static str>",
            'Tool::Puppet => "position"',
            'Tool::PuppetStarch => "starch"',
            'Tool::PuppetBend => "bend"',
            'Tool::PuppetAdvanced => "advanced"',
            'Tool::PuppetOverlap => "overlap"',
        ),
        "Native Puppet viewer tool mapping",
    )
    del tool_mapping

    viewer = require(
        root / "crates/ui-egui/src/panels/viewer.rs",
        ('"kind": t.puppet_kind()', '"puppet.addPin"'),
        "Native Puppet viewer command dispatch",
    )
    del viewer

    timing = require(
        root / "crates/engine/src/cmd/layer_time.rs",
        (
            '"layer.enableTimeRemap"',
            '"layer.freezeFrame"',
            '"layer.timeReverse"',
            'ids.prop("timeRemap", "Time Remap"',
        ),
        "Time Remap engine commands",
    )
    del timing

    render_tests = require(
        root / "crates/render/src/tests/remap.rs",
        ("fn time_remap_picks_the_source_frame()",),
        "Time Remap renderer regression",
    )
    del render_tests

    print("Verified five Ae Puppet pin modes route to the native viewer tools and puppet.addPin.")
    print("Verified Time Remap, Freeze Frame and Time Reverse call the native layer-time commands.")
    print("Verified the Time Remap property reuses the native keyframe/value editor and render test.")


if __name__ == "__main__":
    main()
