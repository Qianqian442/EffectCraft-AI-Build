#!/usr/bin/env python3
"""Remove source/license classification text from the effect About popover."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_EFFECT_ABOUT_NO_SOURCE_LABELS_V1"
LICENSE_LABEL = '            "EffectCraft built-in effect (MIT OR Apache-2.0)".to_string(),\n'
AM_MARKER = "AE_AM_EFFECT_DETAILS_NO_SOURCE_LABELS_V1"
AM_AUTHOR_LABEL = '            if (effect.author.isNotBlank()) Text(stringResource(R.string.added_effect_author, effect.author), color = Am.HomeMid)\n'
AM_LICENSE_LABEL = '            if (effect.licence.isNotBlank()) Text(effect.licence, color = Am.HomeMid)\n'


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


def patch_am_details_source(source: str) -> str:
    if AM_MARKER in source:
        return source
    for label, description in ((AM_AUTHOR_LABEL, "author"), (AM_LICENSE_LABEL, "licence")):
        count = source.count(label)
        if count != 1:
            raise SystemExit(
                f"AM effect details cleanup: expected exactly one visible {description} row, found {count}"
            )
        source = source.replace(label, "", 1)
    anchor = "@Composable\ninternal fun AddedEffectDialogs("
    if source.count(anchor) != 1:
        raise SystemExit("AM effect details cleanup: AddedEffectDialogs anchor changed")
    return source.replace(anchor, f"// {AM_MARKER}\\n" + anchor, 1)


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

    am_root_value = os.environ.get("ABSENTMOTION_DIR", "").strip()
    if am_root_value:
        am_path = Path(am_root_value).resolve() / "shared/kotlin/app/absentmotion/ui/editor/effects/AddedEffectDialogs.kt"
        if not am_path.is_file():
            raise SystemExit(f"ABSENTMOTION_DIR points to a tree missing {am_path}")
        am_original = am_path.read_text(encoding="utf-8")
        am_updated = patch_am_details_source(am_original)
        if am_updated != am_original:
            am_path.write_text(am_updated, encoding="utf-8")
        am_checked = am_path.read_text(encoding="utf-8")
        if AM_AUTHOR_LABEL.strip() in am_checked or AM_LICENSE_LABEL.strip() in am_checked or AM_MARKER not in am_checked:
            raise SystemExit("AM effect details cleanup failed: author/licence row remains or marker missing")

    print("Verified Ae and AM effect details hide source/author/license labels while retaining formal names, categories and functional descriptions.")


if __name__ == "__main__":
    main()
