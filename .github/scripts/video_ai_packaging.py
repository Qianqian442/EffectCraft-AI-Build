#!/usr/bin/env python3
"""Patch the generated Android builder to package the local AI video worker safely."""
from __future__ import annotations

import re
from pathlib import Path

PACKAGE_MARKER = (
    "# Package and sign APK with Gradle, verify file bridge\n"
    "package_and_sign_apk"
)
WORKER_MARKER = "EFFECTCRAFT_AI_VIDEO_WORKER_V1"
WORKER_BLOCK = """# EFFECTCRAFT_AI_VIDEO_WORKER_V1
VIDEO_WORKER_SOURCE="$ROOT/$SRC/native/effectcraft-ai-video-worker"
if [[ ! -s "$VIDEO_WORKER_SOURCE" ]]; then
    fail "The local RIFE/Real-ESRGAN worker is missing: $VIDEO_WORKER_SOURCE"
fi
mkdir -p "$ANDROID_DIR/extra-jniLibs/arm64-v8a"
install -m 0755 "$VIDEO_WORKER_SOURCE" "$ANDROID_DIR/extra-jniLibs/arm64-v8a/libeffectcraft-ai-video-worker.so"
"""


def patch_worker_package_boundary(build_common_path: Path) -> bool:
    """Insert the worker copy after native compilation and before APK packaging.

    Returns True when changed and False when the marker already exists.
    Raises SystemExit rather than guessing if the generated builder is unfamiliar.
    """
    build_common_path = Path(build_common_path)
    source = build_common_path.read_text(encoding="utf-8")
    if WORKER_MARKER in source:
        return False

    if source.count(PACKAGE_MARKER) != 1:
        raise SystemExit("Could not uniquely locate the final APK packaging call")

    package_at = source.index(PACKAGE_MARKER)
    build_calls = list(
        re.finditer(r"(?m)^build_native_library[ \\t]*$", source[:package_at])
    )
    if not build_calls:
        raise SystemExit("Could not locate build_native_library before APK packaging")

    # Use the last executable call before the single package invocation.
    # Function definitions (build_native_library() { ... }) do not match this line.
    native_call = build_calls[-1]
    insert_at = native_call.end()
    patched = source[:insert_at] + "\n\n" + WORKER_BLOCK + "\n" + source[insert_at:]

    if patched.count(WORKER_MARKER) != 1:
        raise SystemExit("AI video worker packaging marker is not unique after patch")
    if patched.index(WORKER_MARKER) < insert_at:
        raise SystemExit("AI video worker packaging insertion did not land after native build")

    build_common_path.write_text(patched, encoding="utf-8")
    return True


__all__ = ["patch_worker_package_boundary"]
