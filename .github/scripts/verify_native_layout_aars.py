#!/usr/bin/env python3
"""Verify the genuine native-editor AARs and stage them for the single Ae APK."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import zipfile


def newest_aar(root: Path, pattern: str) -> Path:
    matches = sorted(root.rglob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    matches = [p for p in matches if p.is_file() and p.stat().st_size > 100_000]
    if not matches:
        raise SystemExit(f"No built Android library AAR found under {root} matching {pattern}")
    return matches[0]


def verify_aar(path: Path, expected_class: str, expected_native: tuple[str, ...], forbid_launcher: bool) -> dict:
    if not zipfile.is_zipfile(path):
        raise SystemExit(f"Android library output is not a ZIP/AAR: {path}")
    with zipfile.ZipFile(path) as aar:
        bad = aar.testzip()
        if bad:
            raise SystemExit(f"AAR CRC failure in {path.name}: {bad}")
        names = set(aar.namelist())
        if "classes.jar" not in names:
            raise SystemExit(f"AAR is missing classes.jar: {path.name}")
        manifest_name = "AndroidManifest.xml"
        if manifest_name not in names:
            raise SystemExit(f"AAR is missing AndroidManifest.xml: {path.name}")
        manifest = aar.read(manifest_name).decode("utf-8", "replace")
        with zipfile.ZipFile(__import__("io").BytesIO(aar.read("classes.jar"))) as classes:
            class_names = set(classes.namelist())
        if expected_class not in class_names:
            raise SystemExit(f"{path.name} does not contain its real native Activity: {expected_class}")
        if forbid_launcher and ("android.intent.action.MAIN" in manifest or "android.intent.category.LAUNCHER" in manifest):
            raise SystemExit(f"{path.name} still declares itself as a separate launcher app.")
        native_entries = sorted(n for n in names if n.startswith("jni/arm64-v8a/") and n.endswith(".so"))
        for native in expected_native:
            if not any(n.endswith("/" + native) for n in native_entries):
                raise SystemExit(f"{path.name} is missing ARM64 native renderer/runtime library {native}")
        return {
            "file": path.name,
            "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "activity_class": expected_class,
            "native_libraries": [Path(n).name for n in native_entries],
            "manifest_application_class": "CapCraftApplication" if "CapCraftApplication" in manifest else None,
        }


def main() -> None:
    absentmotion = Path(os.environ["ABSENTMOTION_DIR"]).resolve()
    capcraft = Path(os.environ["CAPCRAFT_DIR"]).resolve()
    builder = Path(os.environ["ARTCRAFT_BUILDER_DIR"]).resolve()

    am_aar = newest_aar(absentmotion / "android/build/outputs/aar", "*foss-release.aar")
    cc_aar = newest_aar(
        capcraft / "src/crates/capcraft-android/android/app/build/outputs/aar",
        "*release.aar",
    )
    am_report = verify_aar(
        am_aar,
        "app/absentmotion/MainActivity.class",
        ("libamengine.so", "libamtool.so", "libabsent_ai.so"),
        True,
    )
    forbidden_permissions = (
        "android.permission.CAMERA",
        "android.permission.RECORD_AUDIO",
        "android.permission.FOREGROUND_SERVICE_MICROPHONE",
        "android.permission.ACCESS_LOCAL_NETWORK",
    )
    with zipfile.ZipFile(am_aar) as aar:
        am_manifest = aar.read("AndroidManifest.xml").decode("utf-8", "replace")
    leaked = [permission for permission in forbidden_permissions if permission in am_manifest]
    if leaked:
        raise SystemExit("AbsentMotion AAR carries forbidden camera/microphone/local-network permissions: " + ", ".join(leaked))
    with zipfile.ZipFile(am_aar) as aar:
        names = set(aar.namelist())
        manifest = aar.read("AndroidManifest.xml").decode("utf-8", "replace")
        if "Theme.DeviceDefault.NoActionBar" not in manifest:
            raise SystemExit("The original AbsentMotion Activity theme was not preserved in the AAR.")
        if "android.intent.action.MAIN" in manifest or "android.intent.category.LAUNCHER" in manifest:
            raise SystemExit("AbsentMotion AAR still declares a separate launcher app.")
        if "absentmotion.files" not in manifest or "@xml/am_file_paths" not in manifest:
            raise SystemExit("AbsentMotion FileProvider was not isolated from the Ae/CapCraft providers.")
        if "res/xml/am_file_paths.xml" not in names:
            raise SystemExit("AbsentMotion namespaced FileProvider resource is missing from AAR.")
        with zipfile.ZipFile(__import__("io").BytesIO(aar.read("classes.jar"))) as classes:
            if "app/absentmotion/AeAbsentMotionFileProvider.class" not in classes.namelist():
                raise SystemExit("AbsentMotion AAR is missing its unique embedded FileProvider subclass.")
    cc_report = verify_aar(
        cc_aar,
        "io/github/artcraftandroid/capcraft/MainActivity.class",
        ("libcapcraft_android.so", "libonnxruntime.so", "libsherpa-onnx-c-api.so"),
        True,
    )
    with zipfile.ZipFile(cc_aar) as aar:
        cc_manifest_precheck = aar.read("AndroidManifest.xml").decode("utf-8", "replace")
    leaked = [permission for permission in forbidden_permissions if permission in cc_manifest_precheck]
    if leaked:
        raise SystemExit("CapCraft AAR carries forbidden camera/microphone/local-network permissions: " + ", ".join(leaked))
    with zipfile.ZipFile(cc_aar) as aar:
        names = set(aar.namelist())
        manifest = aar.read("AndroidManifest.xml").decode("utf-8", "replace")
        if "CapCraftApplication" not in manifest:
            raise SystemExit("CapCraft AAR does not merge its lazy native-engine Application class.")
        screen_service = re.search(r'<service[^>]*android:name="[^"]*ScreenRecordService"[^>]*>', manifest)
        if not screen_service:
            raise SystemExit("CapCraft AAR is missing its original screen recording service.")
        service_tag = screen_service.group(0)
        if 'android:foregroundServiceType="mediaProjection"' not in service_tag or "microphone" in service_tag.lower():
            raise SystemExit("CapCraft screen recording service must be mediaProjection-only in Ae.")
        if "FOREGROUND_SERVICE_MICROPHONE" in manifest or "RECORD_AUDIO" in manifest:
            raise SystemExit("CapCraft AAR still declares a microphone permission or microphone service type.")
        with zipfile.ZipFile(__import__("io").BytesIO(aar.read("classes.jar"))) as classes:
            class_names = set(classes.namelist())
        if "io/github/artcraftandroid/capcraft/CapCraftApplication.class" not in class_names:
            raise SystemExit("CapCraftApplication class is missing from the AAR's bytecode.")
        if "capcraft.files" not in manifest or "@xml/capcraft_file_paths" not in manifest:
            raise SystemExit("CapCraft FileProvider was not isolated from the Ae/AM providers.")
        if "res/xml/capcraft_file_paths.xml" not in names:
            raise SystemExit("CapCraft namespaced FileProvider resource is missing from AAR.")
        with zipfile.ZipFile(__import__("io").BytesIO(aar.read("classes.jar"))) as classes:
            if "io/github/artcraftandroid/capcraft/AeCapCraftFileProvider.class" not in classes.namelist():
                raise SystemExit("CapCraft AAR is missing its unique embedded FileProvider subclass.")

    dest = builder / "templates/gradle/libs"
    dest.mkdir(parents=True, exist_ok=True)
    am_dest = dest / "absentmotion-foss-release.aar"
    cc_dest = dest / "capcraft-release.aar"
    shutil.copy2(am_aar, am_dest)
    shutil.copy2(cc_aar, cc_dest)
    for target in (am_dest, cc_dest):
        if not target.is_file() or target.stat().st_size < 100_000:
            raise SystemExit(f"Failed to stage Android library: {target}")

    report = {
        "status": "verified-and-staged",
        "am": am_report,
        "capcraft": cc_report,
        "staged": {
            "absentmotion": str(am_dest.relative_to(builder)),
            "capcraft": str(cc_dest.relative_to(builder)),
        },
        "note": "The original AbsentMotion and CapCraft Activities are embedded as libraries; no imitation editor page is used.",
    }
    out = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "native-editor-aars-report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
