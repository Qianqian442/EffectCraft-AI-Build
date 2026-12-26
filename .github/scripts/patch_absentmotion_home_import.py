#!/usr/bin/env python3
"""Make the native AbsentMotion home expose one project import action, not link import."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_AM_SINGLE_PROJECT_IMPORT_ENTRY_V1"

OLD = """    val link = onLink?.takeIf { !assets }
    Row(modifier.fillMaxWidth().height(androidx.compose.foundation.layout.IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        if (onClick != null) HomeImportButton(HomeIcons.ImportFile, stringResource(if (assets) R.string.home_import_asset_row else R.string.home_import_project_row), Modifier.weight(1f), onClick)
        if (link != null) HomeImportButton(HomeIcons.Link, stringResource(R.string.home_import_link_row), Modifier.weight(1f), link)
    }
"""

NEW = """    // AE_AM_SINGLE_PROJECT_IMPORT_ENTRY_V1
    Row(modifier.fillMaxWidth().height(androidx.compose.foundation.layout.IntrinsicSize.Min)) {
        if (onClick != null) HomeImportButton(
            HomeIcons.ImportFile,
            stringResource(if (assets) R.string.home_import_asset_row else R.string.home_import_project_row),
            Modifier.fillMaxWidth(),
            onClick,
        )
    }
"""


def patch(root: Path) -> None:
    path = root / "shared/kotlin/app/absentmotion/ui/home/HomeImport.kt"
    if not path.is_file():
        raise SystemExit(f"AbsentMotion home import source is missing: {path}")
    source = path.read_text(encoding="utf-8")
    if MARKER not in source:
        count = source.count(OLD)
        if count != 1:
            raise SystemExit(
                "AM home import row: expected the exact file/link row once; "
                f"found {count}. Refusing a broad UI edit."
            )
        source = source.replace(OLD, NEW, 1)
        path.write_text(source, encoding="utf-8")

    verified = path.read_text(encoding="utf-8")
    if MARKER not in verified:
        raise SystemExit("AM single project import marker was not installed.")
    if "R.string.home_import_link_row" in verified or "val link = onLink?.takeIf { !assets }" in verified:
        raise SystemExit("The native AM home still exposes the link-import row.")
    if "HomeIcons.ImportFile" not in verified or "R.string.home_import_project_row" not in verified:
        raise SystemExit("The native AM project-file picker was unexpectedly removed.")
    print("Native AM home now has one project-file import action; link import is hidden.")


def main() -> None:
    value = os.environ.get("ABSENTMOTION_DIR")
    if not value:
        raise SystemExit("ABSENTMOTION_DIR must point to the pinned AbsentMotion checkout.")
    root = Path(value).resolve()
    if not (root / "LICENSE").is_file():
        raise SystemExit("Pinned AbsentMotion checkout is incomplete or missing its licence.")
    patch(root)


if __name__ == "__main__":
    main()
