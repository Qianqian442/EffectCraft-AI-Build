#!/usr/bin/env python3
"""Remove the fixed application RAM/cache ceiling without imposing a device RAM minimum."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_AE_MEMORY_PROFILE_UNCAPPED_V1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one source anchor, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    frames_path = root / "crates/ui-egui/src/frames.rs"
    if not frames_path.is_file():
        raise SystemExit(f"EffectCraft RAM preview cache source is missing: {frames_path}")

    frames = frames_path.read_text(encoding="utf-8")
    if MARKER not in frames:
        frames = replace_once(
            frames,
            "const MAX_KEEPERS: usize = 64;",
            """const MAX_KEEPERS: usize = 48;
// EFFECTCRAFT_AE_MEMORY_PROFILE_UNCAPPED_V1
// No minimum device RAM requirement and no application-imposed CPU preview-cache ceiling.
// Android still owns process memory pressure; GPU allocation keeps its existing backoff.
const RAM_PREVIEW_DEFAULT_BUDGET: usize = usize::MAX;""",
            "uncapped RAM profile constants",
        )
        frames = replace_once(
            frames,
            "budget: 3 << 30, gpu_budget: GPU_BUDGET",
            "budget: RAM_PREVIEW_DEFAULT_BUDGET, gpu_budget: GPU_BUDGET",
            "uncapped CPU preview cache default",
        )
        frames_path.write_text(frames, encoding="utf-8")

    verified = frames_path.read_text(encoding="utf-8")
    if MARKER not in verified or "const RAM_PREVIEW_DEFAULT_BUDGET: usize = usize::MAX;" not in verified:
        raise SystemExit("Android RAM preview profile did not persist to frames.rs")
    print("Applied Android RAM profile: no fixed 10 GB device minimum or fixed 3 GiB CPU preview-cache ceiling.")


if __name__ == "__main__":
    main()
