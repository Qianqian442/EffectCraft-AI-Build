#!/usr/bin/env python3
"""Regression tests for repairing stale native-runtime hook markers."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).with_name("integrate_windows_compat_runtime.py")
SPEC = importlib.util.spec_from_file_location("windows_runtime_integration", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

ANCHOR = "# Package and sign APK with Gradle, verify file bridge\npackage_and_sign_apk"
BLOCK = '''# EFFECTCRAFT_ANDROID_WINDOWS_COMPAT_NATIVE_V1
if [[ "$APP" == "effectcraft" ]]; then
    WINDOWS_COMPAT_NATIVE_SOURCE="$ROOT/templates/windows-compat-native/arm64-v8a/libeffectcraft-exec.so"
    [[ -s "$WINDOWS_COMPAT_NATIVE_SOURCE" ]] || fail "The ARM64 Windows compatibility exec bridge is missing."
    mkdir -p "$ANDROID_DIR/jniLibs/arm64-v8a"
    install -m 0755 "$WINDOWS_COMPAT_NATIVE_SOURCE" "$ANDROID_DIR/jniLibs/arm64-v8a/libeffectcraft-exec.so"
    echo "  -> installed the Android ARM64 Bionic exec interception bridge"
fi

# Package and sign APK with Gradle, verify file bridge
package_and_sign_apk'''


class NativeHookRepairTests(unittest.TestCase):
    def test_inserts_hook_when_missing(self) -> None:
        source = "prepare_native_library\n" + ANCHOR + "\n"
        result = MODULE.ensure_native_copy_hook(source, ANCHOR, BLOCK)
        self.assertIn(MODULE.NATIVE_HOOK_PATH, result)
        self.assertEqual(result.count(MODULE.NATIVE_HOOK_MARKER), 1)

    def test_repairs_stale_marker_without_copy_hook(self) -> None:
        source = (
            "prepare_native_library\n"
            "# EFFECTCRAFT_ANDROID_WINDOWS_COMPAT_NATIVE_V1\n"
            + ANCHOR + "\n"
        )
        result = MODULE.ensure_native_copy_hook(source, ANCHOR, BLOCK)
        self.assertIn(MODULE.NATIVE_HOOK_PATH, result)
        self.assertEqual(result.count(MODULE.NATIVE_HOOK_MARKER), 1)
        self.assertEqual(result.count("package_and_sign_apk"), 1)

    def test_existing_complete_hook_is_idempotent(self) -> None:
        source = "prepare_native_library\n" + BLOCK + "\n"
        result = MODULE.ensure_native_copy_hook(source, ANCHOR, BLOCK)
        self.assertEqual(result, source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
