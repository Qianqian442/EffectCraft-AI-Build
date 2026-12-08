#!/usr/bin/env python3
"""Expose rfd's XDG Portal backend only to Linux-host validation commands.

The Android application uses the custom SAF implementation in the vendored rfd crate.
Do not enable rfd desktop defaults globally: that would leak desktop dialog backends into
Android target builds. This helper adds a named package feature that CI opts into only
when it runs tests/compile checks on the Linux host.
"""
from __future__ import annotations

import os
import re
import tomllib
from pathlib import Path

FEATURE = "linux-host-test-xdg-portal"
FEATURE_VALUE = 'linux-host-test-xdg-portal = ["rfd/xdg-portal"]'


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    cargo = root / "crates/ui-egui/Cargo.toml"
    if not cargo.is_file():
        raise SystemExit(f"EffectCraft UI Cargo manifest does not exist: {cargo}")

    source = cargo.read_text(encoding="utf-8")
    try:
        manifest = tomllib.loads(source)
    except tomllib.TOMLDecodeError as error:
        raise SystemExit(f"Could not parse {cargo}: {error}") from error

    dependency = manifest.get("dependencies", {}).get("rfd")
    if not isinstance(dependency, dict) or dependency.get("default-features") is not False:
        raise SystemExit(
            "Expected the Android Photo Picker dependency to keep rfd default-features=false; "
            "refusing to alter desktop/Android backend selection."
        )
    if manifest.get("features", {}).get(FEATURE) == ["rfd/xdg-portal"]:
        print(f"{FEATURE} is already configured.")
        return

    section = re.search(r"(?m)^\\[features\\]\\s*$", source)
    if section:
        next_section = re.search(r"(?m)^\\[", source[section.end():])
        end = section.end() + next_section.start() if next_section else len(source)
        feature_block = source[section.end():end]
        if re.search(rf"(?m)^\\s*{re.escape(FEATURE)}\\s*=", feature_block):
            raise SystemExit(f"{FEATURE} exists but has an unexpected definition.")
        source = source[:end].rstrip() + "\\n" + FEATURE_VALUE + "\\n" + source[end:]
    else:
        source = source.rstrip() + "\\n\\n[features]\\n" + FEATURE_VALUE + "\\n"

    parsed = tomllib.loads(source)
    if parsed.get("features", {}).get(FEATURE) != ["rfd/xdg-portal"]:
        raise SystemExit("Failed to register the Linux-only XDG Portal forwarding feature.")
    cargo.write_text(source, encoding="utf-8")
    print(f"Exposed {FEATURE} for Linux host tests; Android continues using its SAF backend.")


if __name__ == "__main__":
    main()
