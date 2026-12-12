#!/usr/bin/env python3
"""Fail closed unless the packaged Ae APK contains both real native editor entry points.

This is an APK-level acceptance gate, not a source-tree or UI-label check. It deliberately
requires the Android Activity classes for the pinned AM and CapCraft projects to be present
in DEX, plus packaged native libraries. A host-side button or JNI intent string alone cannot
satisfy this check.
"""
from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

REQUIRED_CLASSES = {
    "AbsentMotion": b"app/absentmotion/MainActivity",
    "CapCraft": b"io/github/artcraftandroid/capcraft/MainActivity",
}
# These are the actual native targets declared by the pinned upstream build files:
# shared/cpp/CMakeLists.txt -> add_library(amengine SHARED ...)
# capcraft-android/android/app/build.gradle.kts -> libcapcraft_android.so
REQUIRED_NATIVE_LIBS = {"libamengine.so", "libcapcraft_android.so"}


def inspect_apk(apk: Path) -> list[str]:
    errors: list[str] = []
    if not apk.is_file():
        return [f"APK does not exist: {apk}"]

    try:
        with zipfile.ZipFile(apk) as archive:
            names = archive.namelist()
            dex_names = sorted(
                name for name in names
                if re.fullmatch(r"classes(?:[2-9]|[1-9][0-9]+)?\.dex", name)
            )
            if not dex_names:
                errors.append("APK contains no DEX bytecode")
                return errors

            dex = b"".join(archive.read(name) for name in dex_names)
            for editor, descriptor in REQUIRED_CLASSES.items():
                if descriptor not in dex:
                    errors.append(
                        f"{editor} native Activity class is absent from packaged DEX: "
                        f"{descriptor.decode()}"
                    )

            native_libs = [
                name for name in names
                if name.startswith("lib/") and name.endswith(".so")
            ]
            if not native_libs:
                errors.append("APK contains no packaged native shared libraries")

            packaged_lib_names = {Path(name).name for name in native_libs}
            for library in sorted(REQUIRED_NATIVE_LIBS - packaged_lib_names):
                errors.append(f"Required native editor library is absent from APK: {library}")

            abi_dirs = {
                name.split("/", 2)[1]
                for name in native_libs
                if len(name.split("/", 2)) == 3
            }
            if "arm64-v8a" not in abi_dirs:
                errors.append("APK does not contain arm64-v8a native libraries")
    except (OSError, zipfile.BadZipFile) as exc:
        errors.append(f"Cannot inspect APK archive: {exc}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path, help="built Ae APK to inspect")
    args = parser.parse_args()

    errors = inspect_apk(args.apk)
    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        return 1

    print("PASS: AM and CapCraft Activity bytecode, engine libraries, and ARM64 ABI are packaged.")
    print("Note: runtime launch, rendering, project round-trip and device tests are still required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
