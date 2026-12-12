#!/usr/bin/env python3
"""Expand the pinned EffectCraft API-v1 WASM effect registry from 64 to 256 slots.

The pinned upstream source is patched at build time. The script is intentionally
strict and idempotent: unexpected upstream layouts fail the build rather than
silently leaving a 64-plugin runtime in the shipped APK.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

MARKER = "AE_EFFECT_PLUGIN_CAPACITY_256_V1"
EXPECTED_OLD = 64
NEW_CAPACITY = 256


def fail(message: str) -> None:
    raise SystemExit(message)


def trampoline_list(count: int) -> str:
    values = list(range(count))
    rows = [" ".join(str(x) for x in values[i:i + 16]) for i in range(0, count, 16)]
    return "\n".join(rows)


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    target = root / "crates/effects/src/plugin.rs"
    if not root.is_dir() or not target.is_file():
        fail(f"EFFECTCRAFT_DIR must point to an EffectCraft checkout: {target}")

    source = target.read_text(encoding="utf-8")
    cap_matches = list(re.finditer(r"pub const MAX_PLUGINS: usize = (\d+);", source))
    if len(cap_matches) != 1:
        fail("Expected exactly one MAX_PLUGINS declaration; refusing to patch unknown upstream source")

    macro_pattern = re.compile(
        r"const TRAMPOLINES: \[RenderFn; MAX_PLUGINS\] = trampolines!\(\s*(.*?)\s*\);",
        re.S,
    )
    macro_matches = list(macro_pattern.finditer(source))
    if len(macro_matches) != 1:
        fail("Expected exactly one TRAMPOLINES table; refusing to patch unknown upstream source")

    capacity = int(cap_matches[0].group(1))
    numbers = [int(x) for x in re.findall(r"\d+", macro_matches[0].group(1))]
    if MARKER in source:
        if capacity != NEW_CAPACITY or numbers != list(range(NEW_CAPACITY)):
            fail("Capacity marker exists but plugin slots/trampolines are incomplete")
        print("EffectCraft plug-in capacity is already 256; no change needed.")
        return

    if capacity != EXPECTED_OLD or numbers != list(range(EXPECTED_OLD)):
        fail(
            f"Expected pristine upstream capacity {EXPECTED_OLD} with trampolines 0..63; "
            f"found capacity={capacity}, trampoline_count={len(numbers)}"
        )

    source = source.replace(
        f"pub const MAX_PLUGINS: usize = {EXPECTED_OLD};",
        f"/// {MARKER}: each accepted plug-in receives a unique render trampoline.\n"
        f"pub const MAX_PLUGINS: usize = {NEW_CAPACITY};",
        1,
    )
    updated_macro = (
        "const TRAMPOLINES: [RenderFn; MAX_PLUGINS] = trampolines!(\n"
        + trampoline_list(NEW_CAPACITY)
        + "\n);"
    )
    source, count = macro_pattern.subn(updated_macro, source, count=1)
    if count != 1:
        fail("Failed to expand the plug-in trampoline table")
    target.write_text(source, encoding="utf-8")

    # Re-read and validate the on-disk result, including exact contiguous slot coverage.
    verify = target.read_text(encoding="utf-8")
    cap_match = re.search(r"pub const MAX_PLUGINS: usize = (\d+);", verify)
    macro_match = macro_pattern.search(verify)
    if not cap_match or int(cap_match.group(1)) != NEW_CAPACITY or not macro_match:
        fail("Expanded source failed its post-write verification")
    values = [int(x) for x in re.findall(r"\d+", macro_match.group(1))]
    if values != list(range(NEW_CAPACITY)) or MARKER not in verify:
        fail("Expanded source does not contain every trampoline from 0 through 255")
    print("Expanded and verified EffectCraft's WASM plug-in capacity: 64 -> 256.")


if __name__ == "__main__":
    main()
