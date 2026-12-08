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

    for required in (cargo, lib, source_module):
        if not required.is_file():
            raise SystemExit(f"Required Newton integration input is missing: {required}")

    cargo_text = cargo.read_text(encoding="utf-8")
    dependency = 'rapier2d = { version = "0.36.1", default-features = false, features = ["dim2", "f32", "std", "serde-serialize"] }'
    if "rapier2d =" not in cargo_text:
        anchor = 'effectcraft-track = { workspace = true }'
        if cargo_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique engine tracking dependency for Rapier insertion")
        cargo_text = cargo_text.replace(anchor, anchor + "\\n" + dependency, 1)
        cargo.write_text(cargo_text, encoding="utf-8")
    elif dependency not in cargo_text:
        raise SystemExit("A different Rapier dependency is already declared; refusing to overwrite it")

    lib_text = lib.read_text(encoding="utf-8")
    if "pub mod physics2d;" not in lib_text:
        anchor = "mod output_guard;"
        if lib_text.count(anchor) != 1:
            raise SystemExit("Cannot locate the unique engine module declaration anchor")
        lib_text = lib_text.replace(anchor, anchor + "\\npub mod physics2d;", 1)
        lib.write_text(lib_text, encoding="utf-8")

    shutil.copyfile(source_module, module)

    notice = root / "NOTICE"
    if notice.is_file():
        notice_text = notice.read_text(encoding="utf-8")
        marker = "Rapier 2D physics engine"
        if marker not in notice_text:
            notice.write_text(
                notice_text.rstrip()
                + "\\n\\nRapier 2D physics engine\\n"
                  "https://github.com/dimforge/rapier — Apache-2.0 license.\\n"
                  "Used by the Newton-style 2D rigid-body simulation in crates/engine/src/physics2d.rs.\\n",
                encoding="utf-8",
            )

    if dependency not in cargo.read_text(encoding="utf-8") or "pub mod physics2d;" not in lib.read_text(encoding="utf-8") or not module.is_file():
        raise SystemExit("Newton/Rapier integration verification failed")
    print("EFFECTCRAFT_NEWTON_RAPIER_2D_V1: solver source, engine module and dependency integrated")


if __name__ == "__main__":
    main()
