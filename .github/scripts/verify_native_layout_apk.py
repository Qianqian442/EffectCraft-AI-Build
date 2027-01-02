#!/usr/bin/env python3
"""Verify the original AM and CapCraft editors are embedded in the final Ae APK."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import zipfile


REQUIRED_LIBRARIES = {
    "libamengine.so",
    "libamtool.so",
    "libabsent_ai.so",
    "libcapcraft_android.so",
    "libonnxruntime.so",
    "libsherpa-onnx-c-api.so",
}
REQUIRED_CLASSES = (
    "app/absentmotion/MainActivity",
    "io/github/artcraftandroid/capcraft/MainActivity",
    "io/github/artcraftandroid/capcraft/CapCraftApplication",
)
REQUIRED_AUTHORITIES = ("absentmotion.files", "capcraft.files")


def main() -> None:
    apk = Path(os.environ.get("AE_APK", "output/effectcraft-0.22.1.apk")).resolve()
    if not apk.is_file() or apk.stat().st_size == 0:
        raise SystemExit(f"Final Ae APK is missing or empty: {apk}")

    with zipfile.ZipFile(apk) as package:
        corrupt = package.testzip()
        if corrupt:
            raise SystemExit(f"APK ZIP CRC failure: {corrupt}")
        names = set(package.namelist())
        dex_files = sorted(
            name for name in names
            if name == "classes.dex" or (name.startswith("classes") and name.endswith(".dex"))
        )
        if not dex_files:
            raise SystemExit("Final APK contains no DEX bytecode.")
        native = {
            Path(name).name
            for name in names
            if name.startswith("lib/arm64-v8a/") and name.endswith(".so")
        }
        missing_libraries = sorted(REQUIRED_LIBRARIES - native)
        if missing_libraries:
            raise SystemExit("Final APK is missing native editor libraries: " + ", ".join(missing_libraries))

        with tempfile.TemporaryDirectory(prefix="ae-native-dex-") as temp:
            root = Path(temp)
            strings = []
            for index, name in enumerate(dex_files):
                dex = root / f"classes-{index}.dex"
                dex.write_bytes(package.read(name))
                result = subprocess.run(
                    ["strings", str(dex)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                strings.append(result.stdout)
            dex_text = "\n".join(strings)

        missing_classes = [token for token in REQUIRED_CLASSES if token not in dex_text]
        if missing_classes:
            raise SystemExit("Final APK is missing native editor DEX classes: " + ", ".join(missing_classes))

    aapt = Path(os.environ["ANDROID_HOME"]) / "build-tools/35.0.0/aapt"
    if not aapt.is_file():
        raise SystemExit(f"Android aapt is missing: {aapt}")
    manifest = subprocess.run(
        [str(aapt), "dump", "xmltree", str(apk), "AndroidManifest.xml"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    missing_authorities = [suffix for suffix in REQUIRED_AUTHORITIES if suffix not in manifest]
    if missing_authorities:
        raise SystemExit(
            "Final APK merged manifest is missing isolated FileProvider authorities: "
            + ", ".join(missing_authorities)
        )

    forbidden_permissions = (
        "android.permission.CAMERA",
        "android.permission.RECORD_AUDIO",
        "android.permission.FOREGROUND_SERVICE_MICROPHONE",
        "android.permission.ACCESS_LOCAL_NETWORK",
    )
    leaked_permissions = [permission for permission in forbidden_permissions if permission in manifest]
    if leaked_permissions:
        raise SystemExit(
            "Final Ae APK unexpectedly requests camera/microphone/local-network permissions: "
            + ", ".join(leaked_permissions)
        )

    print("Verified original AbsentMotion and CapCraft Activity/Application classes in APK DEX.")
    print("Verified six required ARM64 native editor, ONNX and Sherpa libraries in APK.")
    print("Verified unique AbsentMotion and CapCraft FileProvider authorities in merged manifest.")
    print(f"Native editor integration is present in: {apk}")


if __name__ == "__main__":
    main()
