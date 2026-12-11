#!/usr/bin/env python3
"""Wire the separately built upstream editor AARs into ArtCraft's generated Android host."""
from __future__ import annotations

import os
from pathlib import Path


def once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one insertion anchor, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    root = Path(os.environ["ARTCRAFT_DIR"]).resolve()
    common = root / "lib/build-common.sh"
    generator = root / "lib/android_project.py"
    wrapper = root / "templates/gradle/gradle/wrapper/gradle-wrapper.properties"
    for path in (common, generator, wrapper):
        if not path.is_file():
            raise SystemExit(f"ArtCraft Android builder input missing: {path}")

    source = generator.read_text(encoding="utf-8")
    source = once(source, 'GRADLE_PLUGIN_VERSION = "8.7.3"', 'GRADLE_PLUGIN_VERSION = "9.2.1"',
                  "host AGP needed for Android SDK 37 native editor libraries")
    generator.write_text(source, encoding="utf-8")

    source = wrapper.read_text(encoding="utf-8")
    if "gradle-9.5.1-bin.zip" not in source:
        source = once(
            source,
            "https\\://services.gradle.org/distributions/gradle-8.11.1-bin.zip",
            "https\\://services.gradle.org/distributions/gradle-9.5.1-bin.zip",
            "host Gradle wrapper compatible with AGP 9.2.1",
        )
    wrapper.write_text(source, encoding="utf-8")

    source = common.read_text(encoding="utf-8")
    anchor = 'python3 "$ROOT/lib/android_project.py" "$ROOT" "$ANDROID_DIR" "$APP" "$APP_VERSION"\n'
    helper = anchor + r'''
# EFFECTCRAFT_GENUINE_NATIVE_EDITORS_AAR_V1
# AM, CapCraft and NV were built as independent upstream Android Library modules.
NATIVE_EDITOR_MODULES_DIR="\${NATIVE_EDITOR_MODULES_DIR:-$ROOT/../native-editor-modules}"
if [[ -d "$NATIVE_EDITOR_MODULES_DIR" ]]; then
    python3 "$ROOT/../build-assets/.github/scripts/configure_native_editor_host.py" \
        "$ROOT" "$ANDROID_DIR" "$NATIVE_EDITOR_MODULES_DIR"
else
    echo "Native editor AAR bundle missing: $NATIVE_EDITOR_MODULES_DIR" >&2
    exit 1
fi
'''
    source = once(source, anchor, helper, "generated Android host native editor integration")
    common.write_text(source, encoding="utf-8")

    print("Configured ArtCraft's generated Android host for AGP 9.2.1 / Gradle 9.5.1.")
    print("The main APK build will require the three independently compiled native editor AARs; it will not silently fall back to imitation screens.")


if __name__ == "__main__":
    main()
