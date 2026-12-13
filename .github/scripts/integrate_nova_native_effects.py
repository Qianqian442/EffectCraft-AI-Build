#!/usr/bin/env python3
"""Install the audited native Nova image-stage effects into the pinned Android EffectCraft source."""
from __future__ import annotations

import os
from pathlib import Path


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one insertion anchor, found {count}")
    return source.replace(old, new, 1)


def integrate(effectcraft: Path, assets_repo: Path) -> None:
    source = assets_repo / "vendor/effectcraft/crates/effects/src/nova_native.rs"
    target = effectcraft / "crates/effects/src/nova_native.rs"
    registry = effectcraft / "crates/effects/src/lib.rs"
    if not source.is_file():
        raise SystemExit(f"Nova native effect source is missing: {source}")
    text = source.read_text(encoding="utf-8")
    required = ('nova.effect.vignette', 'nova.effect.capcut.posterize', 'gm.custom.scanlines', 'fn vignette(', 'fn capcut_posterize(', 'fn scanlines(')
    missing = [token for token in required if token not in text]
    if missing:
        raise SystemExit(f"Nova native effect source is incomplete: {missing}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")

    # The Ae browser keeps its existing row geometry and interaction; only the 18 px
    # effect glyph is replaced by a cached, generated dog-photo cover when present.
    for relative in (
        "crates/ui-egui/src/panels/effects_presets.rs",
        "crates/ui-egui/build.rs",
    ):
        from_path = assets_repo / "vendor/effectcraft" / relative
        to_path = effectcraft / relative
        if not from_path.is_file():
            raise SystemExit(f"Nova effect cover UI source is missing: {from_path}")
        to_path.parent.mkdir(parents=True, exist_ok=True)
        to_path.write_text(from_path.read_text(encoding="utf-8"), encoding="utf-8")

    current = registry.read_text(encoding="utf-8")
    current = replace_once(current, "mod noise3;\n", "mod noise3;\nmod nova_native;\n", "declare Nova native effect module")
    current = replace_once(current, "        v.extend(noise3::specs());\n", "        v.extend(noise3::specs());\n        v.extend(nova_native::specs());\n", "register Nova native effects")
    registry.write_text(current, encoding="utf-8")
    check = registry.read_text(encoding="utf-8")
    for token in ("mod nova_native;", "v.extend(nova_native::specs());"):
        if check.count(token) != 1:
            raise SystemExit(f"Nova native effects were not registered exactly once: {token}")
    print("Integrated three native archive image effects: Vignette, CapCut Posterize and GM Scanlines.")


if __name__ == "__main__":
    integrate(Path(os.environ["EFFECTCRAFT_DIR"]), Path(os.environ["BUILD_ASSETS_DIR"]))
