#!/usr/bin/env python3
"""Regression tests for the final native-editor APK packaging gate."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("verify_native_editor_apk.py")
SPEC = importlib.util.spec_from_file_location("verify_native_editor_apk", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class NativeEditorApkGateTests(unittest.TestCase):
    def make_apk(self, entries: dict[str, bytes]) -> Path:
        temp = tempfile.NamedTemporaryFile(suffix=".apk", delete=False)
        temp.close()
        path = Path(temp.name)
        with zipfile.ZipFile(path, "w") as archive:
            for name, data in entries.items():
                archive.writestr(name, data)
        self.addCleanup(path.unlink, missing_ok=True)
        return path

    def test_accepts_both_editor_classes_in_multidex_arm64_apk(self) -> None:
        apk = self.make_apk({
            "classes.dex": b"host classes",
            "classes2.dex": b"Lapp/absentmotion/MainActivity;",
            "classes10.dex": b"Lio/github/artcraftandroid/capcraft/MainActivity;",
            "lib/arm64-v8a/libamengine.so": b"AM",
            "lib/arm64-v8a/libamengine.so": b"AM",
            "lib/arm64-v8a/libcapcraft_android.so": b"CapCraft",
        })
        self.assertEqual([], MODULE.inspect_apk(apk))

    def test_rejects_missing_am_activity(self) -> None:
        apk = self.make_apk({
            "classes.dex": b"Lio/github/artcraftandroid/capcraft/MainActivity;",
            "lib/arm64-v8a/libcapcraft_android.so": b"CapCraft",
        })
        errors = MODULE.inspect_apk(apk)
        self.assertTrue(any("AbsentMotion native Activity class is absent" in e for e in errors))

    def test_rejects_missing_capcraft_activity(self) -> None:
        apk = self.make_apk({
            "classes.dex": b"Lapp/absentmotion/MainActivity;",
            "lib/arm64-v8a/libamengine.so": b"AM",
        })
        errors = MODULE.inspect_apk(apk)
        self.assertTrue(any("CapCraft native Activity class is absent" in e for e in errors))

    def test_rejects_arm64_missing_even_when_other_native_abi_exists(self) -> None:
        apk = self.make_apk({
            "classes.dex": (
                b"Lapp/absentmotion/MainActivity;"
                b"Lio/github/artcraftandroid/capcraft/MainActivity;"
            ),
            "lib/x86_64/libamengine.so": b"AM",
            "lib/x86_64/libcapcraft_android.so": b"CapCraft",
        })
        errors = MODULE.inspect_apk(apk)
        self.assertTrue(any("arm64-v8a" in e for e in errors))


    def test_rejects_missing_capcraft_engine_library(self) -> None:
        apk = self.make_apk({
            "classes.dex": (
                b"Lapp/absentmotion/MainActivity;"
                b"Lio/github/artcraftandroid/capcraft/MainActivity;"
            ),
            "lib/arm64-v8a/libamengine.so": b"AM",
        })
        errors = MODULE.inspect_apk(apk)
        self.assertTrue(any("libcapcraft_android.so" in e for e in errors))

    def test_rejects_missing_am_engine_library(self) -> None:
        apk = self.make_apk({
            "classes.dex": (
                b"Lapp/absentmotion/MainActivity;"
                b"Lio/github/artcraftandroid/capcraft/MainActivity;"
            ),
            "lib/arm64-v8a/libcapcraft_android.so": b"CapCraft",
        })
        errors = MODULE.inspect_apk(apk)
        self.assertTrue(any("libamengine.so" in e for e in errors))

    def test_rejects_invalid_zip(self) -> None:
        path = Path(tempfile.NamedTemporaryFile(suffix=".apk", delete=False).name)
        path.write_bytes(b"not an apk")
        self.addCleanup(path.unlink, missing_ok=True)
        self.assertTrue(any("Cannot inspect APK archive" in e for e in MODULE.inspect_apk(path)))


if __name__ == "__main__":
    unittest.main()
