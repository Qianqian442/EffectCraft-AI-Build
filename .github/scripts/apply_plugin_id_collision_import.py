#!/usr/bin/env python3
"""Apply duplicate-effect-ID import handling to the pinned Android EffectCraft source."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_IMPORT_ID_COLLISION_V1"


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"])
    vendor_root = Path(os.environ.get(
        "VENDOR_EFFECTCRAFT_DIR",
        str(Path(__file__).resolve().parents[2] / "vendor" / "effectcraft"),
    ))
    target = root / "crates/effects/src/plugin.rs"
    reference = vendor_root / "crates/effects/src/plugin.rs"
    if not target.is_file() or not reference.is_file():
        raise SystemExit(f"plugin source missing: target={target}; reference={reference}")

    source = target.read_text(encoding="utf-8")
    vendor = reference.read_text(encoding="utf-8")
    if MARKER in source:
        for token in ("fn resolve_import_manifest(", "struct ImportedAliasPlugin", "pub fn register_plugin("):
            if token not in source:
                raise SystemExit("Plugin ID collision patch is incomplete: " + token)
        if "mod import_id_tests" not in source:
            raise SystemExit("Plugin ID collision regression tests are missing.")
        print("Plugin ID collision import handling is already installed.")
        return

    start = vendor.index("/// Resolve a manifest id against the registry")
    end = vendor.index("/// Each slot needs its own", start)
    replacement = "// " + MARKER + "\n" + vendor[start:end]

    old_start = source.index("pub fn register_plugin(")
    old_end = source.index("/// Each slot needs its own", old_start)
    # Keep the upstream file's pre-registration helpers and replace only the
    # manifest resolution/registration implementation.
    new_source = source[:old_start]
    helper_start = replacement.index("fn resolve_import_manifest(")
    # The copied helper block contains documentation and types; place it before
    # the existing register function location.
    helper_prefix = replacement[:helper_start]
    helper_body = replacement[helper_start:]
    # Move the marker and helper types before the register function, then append
    # the copied register implementation.
    new_source += helper_prefix + helper_body + source[old_end:]

    test_start = vendor.find("#[cfg(test)]\nmod import_id_tests")
    if test_start < 0:
        raise SystemExit("Reference plugin source is missing import_id_tests.")
    if "mod import_id_tests" not in new_source:
        new_source += "\n" + vendor[test_start:]

    target.write_text(new_source, encoding="utf-8")
    check = target.read_text(encoding="utf-8")
    for token in (MARKER, "fn resolve_import_manifest(", "struct ImportedAliasPlugin",
                  "pub fn register_plugin(", "mod import_id_tests"):
        if token not in check:
            raise SystemExit("Plugin ID collision patch verification failed: " + token)
    if "MAX_PLUGINS: usize = 256" not in check:
        raise SystemExit("Expected the 256-slot plug-in capacity patch before ID collision import patch.")
    print("Installed duplicate-ID import aliases and regression tests in the Android EffectCraft source.")


if __name__ == "__main__":
    main()
