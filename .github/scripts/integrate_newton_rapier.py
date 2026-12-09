#!/usr/bin/env python3
"""Integrate the Rapier-backed Newton solver into the pinned Android source checkout."""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"])
    assets = Path(os.environ["BUILD_ASSETS_DIR"])
    engine = root / "crates" / "engine"
    cargo = engine / "Cargo.toml"
    lib = engine / "src" / "lib.rs"
    module = engine / "src" / "physics2d.rs"
    source_module = assets / "vendor" / "effectcraft" / "crates" / "engine" / "src" / "physics2d.rs"
    engine_pose_module = engine / "src" / "object_pose.rs"
    source_engine_pose_module = assets / "vendor" / "effectcraft" / "crates" / "engine" / "src" / "object_pose.rs"
    cmd_root = engine / "src" / "cmd.rs"
    cmd_module = engine / "src" / "cmd" / "newton.rs"
    source_cmd_module = assets / "vendor" / "effectcraft" / "crates" / "engine" / "src" / "cmd" / "newton.rs"
    cmd_geotracker = engine / "src" / "cmd" / "geotracker.rs"
    source_cmd_geotracker = assets / "vendor" / "effectcraft" / "crates" / "engine" / "src" / "cmd" / "geotracker.rs"
    track = root / "crates" / "track"
    track_lib = track / "src" / "lib.rs"
    track_module = track / "src" / "object_pose.rs"
    source_track_module = assets / "vendor" / "effectcraft" / "crates" / "track" / "src" / "object_pose.rs"
    loopflow_module = track / "src" / "loopflow.rs"
    source_loopflow_module = assets / "vendor" / "effectcraft" / "crates" / "track" / "src" / "loopflow.rs"
    surface_lock_module = track / "src" / "surface_lock.rs"
    source_surface_lock_module = assets / "vendor" / "effectcraft" / "crates" / "track" / "src" / "surface_lock.rs"
    effects = root / "crates" / "effects"
    effects_lib = effects / "src" / "lib.rs"
    source_effects_lib = assets / "vendor" / "effectcraft" / "crates" / "effects" / "src" / "lib.rs"
    motion_plugins_module = effects / "src" / "motion_plugins.rs"
    source_motion_plugins_module = assets / "vendor" / "effectcraft" / "crates" / "effects" / "src" / "motion_plugins.rs"

    for required in (cargo, lib, source_module, source_engine_pose_module, cmd_root, source_cmd_module, source_cmd_geotracker, track_lib, source_track_module, source_loopflow_module, source_surface_lock_module, effects_lib, source_effects_lib, source_motion_plugins_module):
        if not required.is_file():
            raise SystemExit(f"Required Newton integration input is missing: {required}")

    cargo_text = cargo.read_text(encoding="utf-8")
    dependency = 'rapier2d = { version = "0.36.1", default-features = false, features = ["dim2", "f32", "std", "block-solver", "serde-serialize", "enhanced-determinism"] }'
    if "rapier2d =" not in cargo_text:
        anchor = 'effectcraft-track = { workspace = true }'
        if cargo_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique engine tracking dependency for Rapier insertion")
        cargo_text = cargo_text.replace(anchor, anchor + "\n" + dependency, 1)
        cargo.write_text(cargo_text, encoding="utf-8")
    elif dependency not in cargo_text:
        raise SystemExit("A different Rapier dependency is already declared; refusing to overwrite it")

    lib_text = lib.read_text(encoding="utf-8")
    if "pub mod physics2d;" not in lib_text:
        anchor = "mod output_guard;"
        if lib_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique engine module declaration anchor")
        lib_text = lib_text.replace(anchor, anchor + "\npub mod physics2d;", 1)
        lib.write_text(lib_text, encoding="utf-8")

    shutil.copyfile(source_module, module)
    lib_text = lib.read_text(encoding="utf-8")
    if "pub mod object_pose;" not in lib_text:
        anchor = "pub mod physics2d;"
        if lib_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique engine module declaration anchor for GeoTracker")
        lib_text = lib_text.replace(anchor, anchor + "\npub mod object_pose;", 1)
    lib.write_text(lib_text, encoding="utf-8")
    shutil.copyfile(source_engine_pose_module, engine_pose_module)
    cmd_root_text = cmd_root.read_text(encoding="utf-8")
    if "mod newton;" not in cmd_root_text:
        anchor = "mod nav_more;"
        if cmd_root_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique command module declaration anchor")
        cmd_root_text = cmd_root_text.replace(anchor, anchor + "\nmod newton;", 1)
    if "v.extend(newton::specs());" not in cmd_root_text:
        anchor = "        v.extend(warp_cmds::specs());"
        if cmd_root_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique command registry insertion anchor")
        cmd_root_text = cmd_root_text.replace(anchor, anchor + "\n        v.extend(newton::specs());", 1)
    cmd_root.write_text(cmd_root_text, encoding="utf-8")
    shutil.copyfile(source_cmd_module, cmd_module)
    if "mod geotracker;" not in cmd_root_text:
        anchor = "mod newton;"
        if cmd_root_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique command module declaration anchor for GeoTracker")
        cmd_root_text = cmd_root_text.replace(anchor, anchor + "\nmod geotracker;", 1)
    if "v.extend(geotracker::specs());" not in cmd_root_text:
        anchor = "        v.extend(newton::specs());"
        if cmd_root_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique command registry insertion anchor for GeoTracker")
        cmd_root_text = cmd_root_text.replace(anchor, anchor + "\n        v.extend(geotracker::specs());", 1)
    cmd_root.write_text(cmd_root_text, encoding="utf-8")
    shutil.copyfile(source_cmd_geotracker, cmd_geotracker)
    track_lib_text = track_lib.read_text(encoding="utf-8")
    if "pub mod object_pose;" not in track_lib_text:
        anchor = "pub mod mask;"
        if track_lib_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique tracking module declaration anchor")
        track_lib_text = track_lib_text.replace(anchor, anchor + "\npub mod object_pose;", 1)
    track_lib.write_text(track_lib_text, encoding="utf-8")
    shutil.copyfile(source_track_module, track_module)
    track_lib_text = track_lib.read_text(encoding="utf-8")
    if "pub mod loopflow;" not in track_lib_text:
        anchor = "pub mod klt;"
        if track_lib_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique tracking module insertion anchor for LoopFlow")
        track_lib_text = track_lib_text.replace(anchor, anchor + "\npub mod loopflow;", 1)
    track_lib.write_text(track_lib_text, encoding="utf-8")
    shutil.copyfile(source_loopflow_module, loopflow_module)
    track_lib_text = track_lib.read_text(encoding="utf-8")
    if "pub mod surface_lock;" not in track_lib_text:
        anchor = "pub mod subspace;"
        if track_lib_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique tracking module insertion anchor for surface locking")
        track_lib_text = track_lib_text.replace(anchor, anchor + "\npub mod surface_lock;", 1)
    track_lib.write_text(track_lib_text, encoding="utf-8")
    shutil.copyfile(source_surface_lock_module, surface_lock_module)

    effects_lib_text = effects_lib.read_text(encoding="utf-8")
    if "mod motion_plugins;" not in effects_lib_text:
        anchor = "mod misc;"
        if effects_lib_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique effects module declaration anchor for LoopFlow/Lockdown")
        effects_lib_text = effects_lib_text.replace(anchor, anchor + "\\nmod motion_plugins;", 1)
    if "v.extend(motion_plugins::specs());" not in effects_lib_text:
        anchor = "v.extend(misc::specs());"
        if effects_lib_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique effects registry insertion anchor for LoopFlow/Lockdown")
        effects_lib_text = effects_lib_text.replace(anchor, anchor + "\\n        v.extend(motion_plugins::specs());", 1)
    effects_lib.write_text(effects_lib_text, encoding="utf-8")
    shutil.copyfile(source_motion_plugins_module, motion_plugins_module)

    notice = root / "NOTICE"
    if notice.is_file():
        notice_text = notice.read_text(encoding="utf-8")
        marker = "Rapier 2D physics engine"
        if marker not in notice_text:
            notice.write_text(
                notice_text.rstrip()
                + "\n\nRapier 2D physics engine\n"
                  "https://github.com/dimforge/rapier — Apache-2.0 license.\n"
                  "Used by the Newton-style 2D rigid-body simulation in crates/engine/src/physics2d.rs.\n",
                encoding="utf-8",
            )

    if dependency not in cargo.read_text(encoding="utf-8") or "pub mod physics2d;" not in lib.read_text(encoding="utf-8") or not module.is_file() or "pub mod object_pose;" not in lib.read_text(encoding="utf-8") or not engine_pose_module.is_file() or "mod newton;" not in cmd_root.read_text(encoding="utf-8") or "mod geotracker;" not in cmd_root.read_text(encoding="utf-8") or "v.extend(geotracker::specs());" not in cmd_root.read_text(encoding="utf-8") or not cmd_geotracker.is_file() or "v.extend(newton::specs());" not in cmd_root.read_text(encoding="utf-8") or not cmd_module.is_file() or "pub mod object_pose;" not in track_lib.read_text(encoding="utf-8") or not track_module.is_file() or "pub mod loopflow;" not in track_lib.read_text(encoding="utf-8") or not loopflow_module.is_file() or "pub mod surface_lock;" not in track_lib.read_text(encoding="utf-8") or not surface_lock_module.is_file() or "mod motion_plugins;" not in effects_lib.read_text(encoding="utf-8") or "v.extend(motion_plugins::specs());" not in effects_lib.read_text(encoding="utf-8") or not motion_plugins_module.is_file():
        raise SystemExit("Newton/Rapier integration verification failed")
    print("EFFECTCRAFT_NEWTON_RAPIER_2D_V1: Newton, GeoTracker, LoopFlow, Lockdown and their editor render commands integrated")


if __name__ == "__main__":
    main()
