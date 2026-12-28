#!/usr/bin/env python3
"""Remove source/license classification text from the effect About popover."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_EFFECT_ABOUT_NO_SOURCE_LABELS_V1"
LICENSE_LABEL = '            "EffectCraft built-in effect (MIT OR Apache-2.0)".to_string(),\n'


def patch_source(source: str) -> str:
    if MARKER in source:
        return source
    count = source.count(LICENSE_LABEL)
    if count != 1:
        raise SystemExit(
            "Effect About cleanup: expected exactly one built-in license/source label, "
            f"found {count}"
        )
    source = source.replace(LICENSE_LABEL, "", 1)
    anchor = "fn about_button("
    if source.count(anchor) != 1:
        raise SystemExit("Effect About cleanup: expected one about_button implementation")
    return source.replace(anchor, f"// {MARKER}\n{anchor}", 1)


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    path = root / "crates/ui-egui/src/panels/effect_controls/panel.rs"
    if not root.is_dir() or not path.is_file():
        raise SystemExit(f"EFFECTCRAFT_DIR must point to EffectCraft source; missing {path}")
    original = path.read_text(encoding="utf-8")
    updated = patch_source(original)
    if updated != original:
        path.write_text(updated, encoding="utf-8")
    checked = path.read_text(encoding="utf-8")
    if LICENSE_LABEL.strip() in checked:
        raise SystemExit("Effect About cleanup failed: source/license label remains")
    if MARKER not in checked:
        raise SystemExit("Effect About cleanup failed: marker missing")
    print("Verified effect About shows only the formal effect name and category.")


if __name__ == "__main__":
    main()
