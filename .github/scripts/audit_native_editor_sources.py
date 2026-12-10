#!/usr/bin/env python3
"""Audit the exact native Android editor source trees selected for separate editor surfaces."""
from __future__ import annotations

import json
import os
from pathlib import Path


def require(path: Path, label: str) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        raise SystemExit(f"{label} is missing: {path}")


def find_one(root: Path, pattern: str, label: str) -> Path:
    matches = sorted(root.rglob(pattern))
    if not matches:
        raise SystemExit(f"{label} was not found under {root}")
    return matches[0]


def find_any(root: Path, patterns: tuple[str, ...], label: str) -> Path:
    for pattern in patterns:
        matches = sorted(root.rglob(pattern))
        if matches:
            return matches[0]
    raise SystemExit(f"{label} was not found under {root}")


def main() -> None:
    workspace = Path(os.environ.get("GITHUB_WORKSPACE", ".")).resolve()
    am = Path(os.environ.get("ABSENTMOTION_DIR", workspace / "absentmotion")).resolve()
    cap = Path(os.environ.get("CAPCRAFT_ANDROID_DIR", workspace / "capcraft-android")).resolve()
    output = Path(os.environ.get("NATIVE_EDITOR_AUDIT_OUT", workspace / "native-editor-source-audit.json")).resolve()

    # AbsentMotion: independent Compose editor and its own native rendering source.
    require(am / "LICENSE", "AbsentMotion Apache license")
    am_manifest = find_one(am / "android", "AndroidManifest.xml", "AbsentMotion Android manifest")
    am_activity = find_one(am / "android", "MainActivity.kt", "AbsentMotion native activity")
    am_compose = find_one(am / "android", "*.kt", "AbsentMotion Kotlin UI")
    am_native = list((am / "shared").rglob("*.cpp")) + list((am / "shared").rglob("*.cc")) + list((am / "shared").rglob("*.rs"))
    if not am_native:
        # Some native sources live under the platform module rather than shared.
        am_native = list((am / "android").rglob("*.cpp")) + list((am / "android").rglob("*.cc"))
    if not am_native:
        raise SystemExit("AbsentMotion native renderer source was not found; do not substitute the Ae renderer.")
    am_settings = find_any(am, ("settings.gradle.kts", "settings.gradle"), "AbsentMotion Gradle settings")

    # CapCraft Android: independent Compose Activity plus its own Rust engine and Gradle app.
    require(cap / "LICENSE", "CapCraft Android AGPL license")
    cap_manifest = cap / "src/crates/capcraft-android/android/app/src/main/AndroidManifest.xml"
    cap_gradle = cap / "src/crates/capcraft-android/android/app/build.gradle.kts"
    cap_settings = cap / "src/crates/capcraft-android/android/settings.gradle.kts"
    cap_cargo = cap / "src/crates/capcraft-android/Cargo.toml"
    for path, label in (
        (cap_manifest, "CapCraft Android manifest"),
        (cap_gradle, "CapCraft Android Gradle app"),
        (cap_settings, "CapCraft Android Gradle settings"),
        (cap_cargo, "CapCraft Android Rust crate"),
    ):
        require(path, label)
    cap_activity = find_one(cap / "src/crates/capcraft-android/android/app/src/main", "MainActivity.kt", "CapCraft native activity")
    cap_rust = list((cap / "src/crates").rglob("*.rs"))
    if not cap_rust:
        raise SystemExit("CapCraft Rust engine source was not found.")

    report = {
        "schema_version": 1,
        "policy": "native independent editor surfaces; no Ae dock-tree imitation or style mixing",
        "sources": {
            "am": {
                "repository": "Comett1225/AbsentMotion",
                "commit": "5eac10104630ba40706b825e6ff6878e0e804a61",
                "license": "Apache-2.0",
                "manifest": am_manifest.relative_to(am).as_posix(),
                "activity": am_activity.relative_to(am).as_posix(),
                "gradle_settings": am_settings.relative_to(am).as_posix(),
                "native_source_files": len(am_native),
                "integration": "native_source_audited_not_yet_embedded_in_Ae",
            },
            "capcraft": {
                "repository": "bearcraft-studios/capcraft-android",
                "commit": "31b4109dbee216612c5416eb400532e4d01a8a16",
                "license": "AGPL-3.0-or-later",
                "manifest": cap_manifest.relative_to(cap).as_posix(),
                "activity": cap_activity.relative_to(cap).as_posix(),
                "gradle_app": cap_gradle.relative_to(cap).as_posix(),
                "gradle_settings": cap_settings.relative_to(cap).as_posix(),
                "rust_crate": cap_cargo.relative_to(cap).as_posix(),
                "rust_source_files": len(cap_rust),
                "integration": "native_source_audited_not_yet_embedded_in_Ae",
            },
        },
        "not_yet_resolved": {
            "nova": "Exact Nova video-editor source repository is not verified; no similarly named code editor will be substituted.",
            "shared_effect_runtime": "The shared catalogue inventory is being built; source-only effects remain unavailable until renderer adapters pass Android preview/export tests.",
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Audited independent AM and CapCraft Android source trees.")
    print("Both are native editor applications, not Ae layout skins.")
    print("This audit confirms source structure only; it does not claim either editor is embedded in the Ae APK.")


if __name__ == "__main__":
    main()
