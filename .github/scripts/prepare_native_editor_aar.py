#!/usr/bin/env python3
"""Convert pinned upstream Android editors into embeddable AARs without replacing their engines."""
from __future__ import annotations

import re
import sys
from pathlib import Path

MAIN = "android.intent.action.MAIN"
LAUNCHER = "android.intent.category.LAUNCHER"


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if new in text:
        return text
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one source anchor, found {count}")
    return text.replace(old, new, 1)


def remove_block(text: str, start: str, end: str, label: str) -> str:
    a = text.find(start)
    if a < 0:
        raise SystemExit(f"{label}: start anchor missing")
    b = text.find(end, a + len(start))
    if b < 0:
        raise SystemExit(f"{label}: end anchor missing")
    return text[:a] + text[b:]


def strip_launcher_and_application_metadata(path: Path, activity_name: str, theme: str, exported: bool) -> None:
    text = path.read_text(encoding="utf-8")
    app = re.search(r"<application\b[^>]*>", text)
    if not app:
        raise SystemExit(f"AndroidManifest application element missing: {path}")
    # Application identity, label, theme, backup and icon belong to Ae's host APK.
    text = text[:app.start()] + "<application>" + text[app.end():]
    # The embedded editors must not broaden Ae's baseline camera/microphone/installer permissions.
    denied_permissions = (
        "android.permission.CAMERA",
        "android.permission.RECORD_AUDIO",
        "android.permission.REQUEST_INSTALL_PACKAGES",
        "android.permission.UPDATE_PACKAGES_WITHOUT_USER_ACTION",
        "com.google.android.gms.permission.AD_ID",
    )
    for permission in denied_permissions:
        text = re.sub(rf'<uses-permission\b(?=[^>]*android:name="{re.escape(permission)}")[^>]*/>\s*', "", text)
    blocks = list(re.finditer(r"<intent-filter\b[^>]*>[\s\S]*?</intent-filter>", text))
    removed = 0
    for match in reversed(blocks):
        block = match.group(0)
        if MAIN in block or LAUNCHER in block:
            text = text[:match.start()] + text[match.end():]
            removed += 1
    if removed == 0:
        raise SystemExit(f"Could not identify and remove the upstream launcher filter in {path}")
    tag = re.compile(rf'(<activity\b(?=[^>]*android:name="{re.escape(activity_name)}")[^>]*)(/?>)')
    found = tag.search(text)
    if not found:
        raise SystemExit(f"Native entry Activity {activity_name} not found in {path}")
    attrs = found.group(1)
    attrs = re.sub(r'\s+android:exported="[^"]*"', "", attrs)
    attrs = re.sub(r'\s+android:theme="[^"]*"', "", attrs)
    attrs += f' android:exported="{str(exported).lower()}" android:theme="{theme}"'
    text = text[:found.start()] + attrs + found.group(2) + text[found.end():]
    # The former application-level theme is applied explicitly to every Activity in the AAR.
    def ensure_theme(match: re.Match[str]) -> str:
        tag = match.group(0)
        if "android:theme=" not in tag:
            tag = tag[:-1] + f' android:theme="{theme}">'
        return tag
    text = re.sub(r"<activity\\b[^>]*>", ensure_theme, text)
    path.write_text(text, encoding="utf-8")


def patch_am(root: Path) -> None:
    build = root / "android/build.gradle.kts"
    source = build.read_text(encoding="utf-8")
    root_build = root / "build.gradle.kts"
    root_source = root_build.read_text(encoding="utf-8")
    root_source = replace_once(root_source, 'id("com.android.application") version "9.4.1" apply false', 'id("com.android.library") version "9.4.1" apply false', "AM root library plugin")
    root_build.write_text(root_source, encoding="utf-8")

    source = replace_once(source, 'id("com.android.application")', 'id("com.android.library")', "AM Android Library plugin")
    source = replace_once(source, '        applicationId = if (testCopy) "app.absentmotion.test" else "app.absentmotion"\n', "", "AM applicationId")
    source = replace_once(source, '        targetSdk = 37\n', "", "AM targetSdk")
    source = source.replace('        if (testCopy) versionNameSuffix = "-test"\n', "")
    source = replace_once(source, '        versionCode = appVersion.getProperty("versionCode").toInt()\n', "", "AM versionCode")
    source = replace_once(source, '        versionName = appVersion.getProperty("versionName")\n', "", "AM versionName")
    marker = '        buildConfigField("boolean", "COMPATIBLE", "false")\n'
    fields = marker + '        buildConfigField("int", "VERSION_CODE", appVersion.getProperty("versionCode"))\n        buildConfigField("String", "VERSION_NAME", "\\"" + appVersion.getProperty("versionName") + "\\"")\n'
    source = replace_once(source, marker, fields, "AM library BuildConfig version fields")
    if "val signingFile = rootProject.file(" in source:
        source = remove_block(source, "    val signingFile = rootProject.file(", "    buildTypes {", "AM application signing configuration")
    source = source.replace('            signingConfig = signingConfigs.findByName("release")\n', "")
    source = source.replace('            vcsInfo.include = false\n', "")
    source = source.replace('            isMinifyEnabled = true\n', "")
    source = source.replace('            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), file("proguard-rules.pro"))\n', "")
    source = re.sub(r"\n    dependenciesInfo \{\n[\s\S]*?\n    \}\n", "\n", source, count=1)
    source = source.replace('        dex { useLegacyPackaging = true }\n', "")
    build.write_text(source, encoding="utf-8")
    manifest = root / "android/src/main/AndroidManifest.xml"
    strip_launcher_and_application_metadata(
        manifest, ".MainActivity", "@android:style/Theme.DeviceDefault.NoActionBar", False
    )
    manifest_text = manifest.read_text(encoding="utf-8").replace('${applicationId}.files', '${applicationId}.am.files')
    manifest_text = manifest_text.replace('@xml/file_paths', '@xml/am_file_paths')
    manifest.write_text(manifest_text, encoding="utf-8")
    xml_dir = root / "android/src/main/res/xml"
    (xml_dir / "am_file_paths.xml").write_text((xml_dir / "file_paths.xml").read_text(encoding="utf-8"), encoding="utf-8")
    for folder in (root / "android", root / "shared"):
        for code in folder.rglob("*"):
            if code.suffix in (".kt", ".java"):
                text = code.read_text(encoding="utf-8")
                if '".files"' in text:
                    code.write_text(text.replace('".files"', '".am.files"'), encoding="utf-8")
    if not (root / "LICENSE").is_file():
        raise SystemExit("AbsentMotion Apache-2.0 LICENSE is required.")


def patch_capcraft(root: Path) -> None:
    android = root / "src/crates/capcraft-android/android"
    catalog = android / "gradle/libs.versions.toml"
    source = catalog.read_text(encoding="utf-8")
    source = replace_once(source, 'id = "com.android.application"', 'id = "com.android.library"', "CapCraft library plugin alias")
    catalog.write_text(source, encoding="utf-8")

    app_gradle = android / "app/build.gradle.kts"
    source = app_gradle.read_text(encoding="utf-8")
    source = replace_once(source, '        applicationId = "io.github.praveenkrishna16nsys.capcraftforge"\n', "", "CapCraft applicationId")
    source = replace_once(source, '        targetSdk = 36\n', "", "CapCraft targetSdk")
    source = replace_once(source, '        versionCode = appVersionCode\n', "", "CapCraft versionCode")
    source = replace_once(source, '        versionName = appVersion\n', "", "CapCraft versionName")
    source = source.replace('            applicationIdSuffix = ".debug"\n', "")
    source = source.replace('            isMinifyEnabled = true\n', "")
    source = source.replace('            isShrinkResources = true\n', "")
    source = source.replace('            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")\n', "")
    source = remove_block(source, "    signingConfigs {", "    buildTypes {", "CapCraft application signing configuration")
    source = remove_block(source, "    buildTypes {", "    // reproducible builds: no dependency metadata signing block", "CapCraft app-only build types")
    app_gradle.write_text(source, encoding="utf-8")

    app_file = root / "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/CapCraftApplication.kt"
    app_source = app_file.read_text(encoding="utf-8")
    app_source = replace_once(app_source, "class CapCraftApplication : Application() {", "open class CapCraftApplication : Application() {", "CapCraft Application base class")
    app_file.write_text(app_source, encoding="utf-8")

    manifest = android / "app/src/main/AndroidManifest.xml"
    strip_launcher_and_application_metadata(
        manifest, ".MainActivity", "@style/Theme.CapCraft", True
    )
    text = manifest.read_text(encoding="utf-8")
    text = text.replace('android:authorities="${applicationId}.files"', 'android:authorities="${applicationId}.capcraft.files"')
    text = text.replace('@xml/file_paths', '@xml/capcraft_file_paths')
    manifest.write_text(text, encoding="utf-8")
    xml_dir = android / "app/src/main/res/xml"
    (xml_dir / "capcraft_file_paths.xml").write_text((xml_dir / "file_paths.xml").read_text(encoding="utf-8"), encoding="utf-8")
    for folder in (root / "src/crates/capcraft-android/android/app/src/main/java",):
        for code in folder.rglob("*"):
            if code.suffix in (".kt", ".java"):
                source = code.read_text(encoding="utf-8")
                if '".files"' in source:
                    code.write_text(source.replace('".files"', '".capcraft.files"'), encoding="utf-8")
    if 'android:theme="@style/Theme.CapCraft"' not in text:
        raise SystemExit("CapCraft Activity theme did not survive library conversion.")
    if not (root / "LICENSE").is_file():
        raise SystemExit("CapCraft AGPL-3.0-or-later LICENSE is required.")


def patch_nv(root: Path) -> None:
    app_gradle = root / "app/build.gradle"
    source = app_gradle.read_text(encoding="utf-8")
    source = replace_once(source, "id 'com.android.application'", "id 'com.android.library'", "OpenEditz Android Library plugin")
    source = replace_once(source, '        applicationId "com.vanvatcorporation.doubleclips"\n', "", "OpenEditz applicationId")
    source = replace_once(source, '        versionCode 34\n', "", "OpenEditz versionCode")
    source = replace_once(source, '        versionName "08.11.2026-build-1-v1.6.0-beta.1"\n', '        buildConfigField "String", "VERSION_NAME", \'"08.11.2026-build-1-v1.6.0-beta.1"\'\n', "OpenEditz versionName")
    source = re.sub(r"\n    buildTypes \{\n[\s\S]*?\n    \}\n", "\n", source, count=1)
    source = source.replace("implementation files('libs/ffmpeg-kit-16kb-6.1.1.aar')", "compileOnly files('libs/ffmpeg-kit-16kb-6.1.1.aar')")
    source = source.replace("implementation files('libs/rajawali-1.2.1970.aar')", "compileOnly files('libs/rajawali-1.2.1970.aar')")
    source = source.replace("implementation files('libs/IndicatorSeekbar.aar')", "compileOnly files('libs/IndicatorSeekbar.aar')")
    app_gradle.write_text(source, encoding="utf-8")

    root_gradle = root / "build.gradle"
    source = root_gradle.read_text(encoding="utf-8")
    source = replace_once(source, "id 'com.android.application' version '8.10.0' apply false", "id 'com.android.library' version '8.10.0' apply false", "OpenEditz root Android Library plugin")
    root_gradle.write_text(source, encoding="utf-8")

    manifest = root / "app/src/main/AndroidManifest.xml"
    text = manifest.read_text(encoding="utf-8")
    app = re.search(r"<application\b[^>]*>", text)
    if not app:
        raise SystemExit("OpenEditz application element missing.")
    text = text[:app.start()] + "<application>" + text[app.end():]
    blocks = list(re.finditer(r"<intent-filter\b[^>]*>[\s\S]*?</intent-filter>", text))
    removed = 0
    for match in reversed(blocks):
        block = match.group(0)
        if MAIN in block or LAUNCHER in block:
            text = text[:match.start()] + text[match.end():]
            removed += 1
    if removed == 0:
        raise SystemExit("Could not remove the OpenEditz launcher filter.")
    def theme_activity(match: re.Match[str]) -> str:
        tag = match.group(0)
        if "android:theme=" not in tag:
            tag = tag[:-1] + ' android:theme="@style/Theme.DoubleClips">'
        return tag
    text = re.sub(r"<activity\b[^>]*>", theme_activity, text)
    manifest.write_text(text, encoding="utf-8")
    if not (root / "LICENSE").is_file():
        raise SystemExit("OpenEditz GPL-3.0 LICENSE is required.")


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit("usage: prepare_native_editor_aar.py AM_DIR CAPCRAFT_FORGE_DIR OPENEDITZ_DIR")
    am, cap, nv = map(lambda value: Path(value).resolve(), sys.argv[1:])
    patch_am(am)
    patch_capcraft(cap)
    patch_nv(nv)
    print("Prepared the genuine AbsentMotion, CapCraft Forge and OpenEditz Android applications as library modules.")
    print("Their original Activities, project storage, timelines, keyframes and renderer source remain in the AARs.")
    print("Only launcher ownership, application-level identity and app signing were moved to the Ae host.")


if __name__ == "__main__":
    main()
