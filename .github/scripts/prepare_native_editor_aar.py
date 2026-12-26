#!/usr/bin/env python3
"""Convert pinned upstream Android editors into embeddable AARs without replacing their engines."""
from __future__ import annotations

import re
import sys
from pathlib import Path

MAIN = "android.intent.action.MAIN"
LAUNCHER = "android.intent.category.LAUNCHER"


def replace_once(text: str, old: str, new: str, label: str) -> str:
    # Empty replacement strings are valid for removal; never treat "" as already present.
    if new and new in text:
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
            # Remove the whole indented filter line, not just its XML token. Leaving
            # the original indentation behind creates whitespace-only lines that
            # fail git diff --check in the native AAR preparation job.
            line_start = text.rfind("\n", 0, match.start()) + 1
            prefix = text[line_start:match.start()]
            start = match.start() if prefix.strip() else line_start
            end = match.end()
            if text[end:end + 2] == "\r\n":
                end += 2
            elif text[end:end + 1] == "\n":
                end += 1
            text = text[:start] + text[end:]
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
    text = re.sub(r"<activity\b[^>]*>", ensure_theme, text)
    # Strip whitespace-only lines left by upstream manifest formatting and ensure
    # the generated library manifest passes the repository's whitespace gate.
    text = re.sub(r"(?m)^[ \t]+$", "", text)
    if re.search(r"(?m)[ \t]+$", text):
        raise SystemExit(f"Generated Android manifest contains trailing whitespace: {path}")
    path.write_text(text, encoding="utf-8")


def patch_am_curve_popup(root: Path) -> None:
    """Remove only the two cyclic-curve mode chips requested for the AM phone editor.

    The cyclic easing itself and all graph editing/preset controls remain untouched.
    """
    path = root / "shared/kotlin/app/absentmotion/ui/editor/panels/EasingPanel.kt"
    source = path.read_text(encoding="utf-8")
    marker = "EFFECTCRAFT_AM_REMOVE_CYCLIC_MODE_CHIPS_V1"
    if marker in source:
        return
    block = """        if (easing.type == "cyclic") {
            val crest = easing.p.getOrNull(2) ?: 0.5f
            Row(Modifier.align(Alignment.TopEnd).padding(8.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                RampChip(stringResource(R.string.loop_repeat), true, crest >= 0.9f) { state.setEasing(easing.with(2, 1f)) }
                RampChip(stringResource(R.string.loop_ping_pong), true, crest < 0.9f) { state.setEasing(easing.with(2, 0.5f)) }
            }
        }
"""
    if source.count(block) != 1:
        raise SystemExit("AM cyclic curve popup: expected the exact Repeat/Ping-pong block once; refusing a broad editor UI edit.")
    source = source.replace(block, f"        // {marker}: cyclic easing remains available without the two popup buttons.\n", 1)
    path.write_text(source, encoding="utf-8")


def patch_am_home_import(root: Path) -> None:
    """Use the native project-file picker as the single AM home import entry."""
    home_import = root / "shared/kotlin/app/absentmotion/ui/home/HomeImport.kt"
    source = home_import.read_text(encoding="utf-8")
    marker = "EFFECTCRAFT_AM_SINGLE_PROJECT_IMPORT_ENTRY_V1"
    if marker not in source:
        old = """    val link = onLink?.takeIf { !assets }
    Row(modifier.fillMaxWidth().height(androidx.compose.foundation.layout.IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        if (onClick != null) HomeImportButton(HomeIcons.ImportFile, stringResource(if (assets) R.string.home_import_asset_row else R.string.home_import_project_row), Modifier.weight(1f), onClick)
        if (link != null) HomeImportButton(HomeIcons.Link, stringResource(R.string.home_import_link_row), Modifier.weight(1f), link)
    }
"""
        new = """    // EFFECTCRAFT_AM_SINGLE_PROJECT_IMPORT_ENTRY_V1
    Row(modifier.fillMaxWidth().height(androidx.compose.foundation.layout.IntrinsicSize.Min)) {
        if (onClick != null) HomeImportButton(
            HomeIcons.ImportFile,
            stringResource(if (assets) R.string.home_import_asset_row else R.string.home_import_project_row),
            Modifier.fillMaxWidth(),
            onClick,
        )
    }
"""
        if source.count(old) != 1:
            raise SystemExit("AM home import: expected the native two-button import row exactly once.")
        source = source.replace(old, new, 1)
        home_import.write_text(source, encoding="utf-8")

    zh = root / "shared/res/values-zh-rCN/strings.xml"
    strings = zh.read_text(encoding="utf-8")
    old_label = '<string name="home_import_project_row">导入项目（XML、.absproj）</string>'
    new_label = '<string name="home_import_project_row">导入工程</string>'
    if new_label not in strings:
        if strings.count(old_label) != 1:
            raise SystemExit("AM Chinese project import label anchor missing or ambiguous.")
        strings = strings.replace(old_label, new_label, 1)
        zh.write_text(strings, encoding="utf-8")


def patch_am(root: Path) -> None:
    build = root / "android/build.gradle.kts"
    source = build.read_text(encoding="utf-8")
    root_build = root / "build.gradle.kts"
    root_source = root_build.read_text(encoding="utf-8")
    root_source = replace_once(root_source, 'id("com.android.application") version "9.4.1" apply false', 'id("com.android.library") version "9.4.1" apply false', "AM root library plugin")
    root_build.write_text(root_source, encoding="utf-8")

    source = replace_once(source, 'id("com.android.application")', 'id("com.android.library")', "AM Android Library plugin")
    source = replace_once(source, '        applicationId = if (testCopy) "app.absentmotion.test" else "app.absentmotion"\n', "", "AM applicationId")
    source = replace_once(source, '            version = "3.31.6"\n', '            version = "3.31.5"\n', "AM CMake version available in the pinned Android SDK")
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
    # The editor-only cyclic-chip change is applied once, later by trim_absentmotion_home.py.
    patch_am_home_import(root)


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
    # \`dependenciesInfo\` belongs to the application packaging DSL. The embedded
    # editor is converted to an Android library above, where AGP 9.5.1 does not
    # expose that application-only block. Remove it explicitly after stripping
    # the app-only buildTypes section; otherwise Kotlin DSL compilation fails.
    source, metadata_blocks = re.subn(
        r"(?m)^    dependenciesInfo \{\n[\s\S]*?^    \}\n?",
        "",
        source,
        count=1,
    )
    if metadata_blocks != 1:
        raise SystemExit("CapCraft application-only dependenciesInfo block was not found exactly once.")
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


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: prepare_native_editor_aar.py AM_DIR CAPCRAFT_FORGE_DIR")
    am, cap = map(lambda value: Path(value).resolve(), sys.argv[1:])
    patch_am(am)
    patch_capcraft(cap)
    print("Prepared the genuine AbsentMotion and CapCraft Forge Android applications as library modules.")
    print("Their original Activities, project storage, timelines, keyframes and renderer source remain in the AARs.")
    print("NV is intentionally not packaged until a genuine NodeVideo editor source/implementation is verified.")


if __name__ == "__main__":
    main()
