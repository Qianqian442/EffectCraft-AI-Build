#!/usr/bin/env python3
"""Prepare pinned AbsentMotion Android sources for embedding as an Ae library module."""
from __future__ import annotations
import re
import sys
from pathlib import Path

def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one exact match, found {count}")
    return text.replace(old, new, 1)

def transform_gradle(path: Path) -> None:
    s = path.read_text(encoding="utf-8")
    if "AE_ABSENTMOTION_LIBRARY_PREP_V1" in s:
        return
    s = replace_once(s, '    id("com.android.application")', '    id("com.android.library")', "application-to-library plugin")
    s = replace_once(s, 'val appAbi = providers.gradleProperty("amAbi").getOrElse("arm64-v8a")\n', "", "application ABI selector")
    s = replace_once(s, 'require(appAbi in setOf("arm64-v8a", "x86_64")) { "amAbi must be arm64-v8a or x86_64, not $appAbi" }\n', "", "application ABI validation")
    s = replace_once(s, 'val toolVerificationOff = providers.gradleProperty("toolVerificationOff").orNull == "true"\n', "", "debug override")
    s = replace_once(s, 'val testCopy = providers.gradleProperty("amTest").orNull == "true"\n', "", "test-copy identity")
    s = re.sub(r'if \(toolVerificationOff && gradle\.startParameter\.taskNames\.any \{.*?\n\}\n', "", s, count=1, flags=re.S)
    s = replace_once(s,
        '        applicationId = if (testCopy) "app.absentmotion.test" else "app.absentmotion"\n'
        '        if (testCopy) versionNameSuffix = "-test"\n'
        '        manifestPlaceholders["appLabel"] = if (testCopy) "AbsentMotion Test" else "AbsentMotion"\n',
        "", "library application identity")
    s = replace_once(s,
        '        versionCode = appVersion.getProperty("versionCode").toInt()\n'
        '        versionName = appVersion.getProperty("versionName")\n',
        '        buildConfigField("int", "VERSION_CODE", appVersion.getProperty("versionCode"))\n'
        '        buildConfigField("String", "VERSION_NAME", "\\\"" + appVersion.getProperty("versionName") + "\\\"")\n'
        '        buildConfigField("String", "FLAVOR", "\\\"foss\\\"")\n',
        "library BuildConfig identity")
    abi_filter = '            ndk { abiFilters += appAbi }\n'
    if s.count(abi_filter) != 2:
        raise SystemExit(f"product-flavor ABI filters: expected two, found {s.count(abi_filter)}")
    s = s.replace(abi_filter, "")
    s = replace_once(s, '        minSdk = 33\n', '        minSdk = 33\n        ndk { abiFilters += "arm64-v8a" }\n', "ARM64-only library ABI")
    s = replace_once(s, '        targetSdk = 37\n', '', "remove application-only targetSdk")
    a = s.find('    val signingFile = rootProject.file("signing.properties")')
    b = s.find("\n    buildTypes {", a)
    if a < 0 or b < 0:
        raise SystemExit("release signing block: expected source structure not found")
    s = s[:a] + s[b + 1:]
    # A library is merged into the host APK; remove application-only signing,
    # release shrinking, and build-type overrides instead of inheriting them.
    a = s.find("    buildTypes {")
    b = s.find("\n    lint {", a)
    if a < 0 or b < 0:
        raise SystemExit("application buildTypes block: expected source structure not found")
    s = s[:a] + s[b + 1:]
    s = s.replace('            vcsInfo.include = false\n', "")
    a = s.find('    flavorDimensions += "distribution"')
    b = s.find("\n    sourceSets {", a)
    if a < 0 or b < 0:
        raise SystemExit("product flavor block: expected source structure not found")
    s = s[:a] + s[b + 1:]
    s = replace_once(s,
        '    packaging {\n        jniLibs { useLegacyPackaging = true }\n        dex { useLegacyPackaging = true }\n    }',
        '    packaging {\n        jniLibs { useLegacyPackaging = true }\n    }', "library packaging DSL")
    s = re.sub(r'\n    dependenciesInfo \{\n.*?\n    \}\n', "\n", s, count=1, flags=re.S)
    old = '''    sourceSets {
        named("main") {
            kotlin.directories += "../shared/kotlin"
            res.directories += "../shared/res"
        }
        named("compat") {
            kotlin.directories += "src/foss/kotlin"
            assets.directories += "src/foss/assets"
        }
        named("testCompat") { kotlin.directories += "src/testFoss/kotlin" }
        named("compat32") {
            kotlin.directories += "src/foss/kotlin"
            assets.directories += "src/foss/assets"
            res.directories += "src/compat/res"
            manifest.srcFile("src/compat/AndroidManifest.xml")
        }
        named("testCompat32") { kotlin.directories += "src/testFoss/kotlin" }
    }'''
    new = '''    sourceSets {
        named("main") {
            kotlin.directories += "../shared/kotlin"
            kotlin.directories += "src/foss/kotlin"
            res.directories += "../shared/res"
            assets.directories += "src/foss/assets"
        }
    }'''
    s = replace_once(s, old, new, "single embedded main source set")
    shared_assets = 'rootProject.layout.projectDirectory.dir("shared/assets")'
    if s.count(shared_assets) != 2:
        raise SystemExit(f"shared assets paths: expected two, found {s.count(shared_assets)}")
    s = s.replace(shared_assets, 'project.layout.projectDirectory.dir("../shared/assets")')
    s = s.replace('val pack = if (variant.flavorName?.startsWith("compat") == true) packLanguagesCompat else packLanguages',
                  'val pack = packLanguages')
    path.write_text(s.rstrip() + "\n// AE_ABSENTMOTION_LIBRARY_PREP_V1\n", encoding="utf-8")

def transform_manifest(path: Path) -> None:
    s = path.read_text(encoding="utf-8")
    if "AE_ABSENTMOTION_LIBRARY_PREP_V1" in s:
        return
    s = re.sub(r'^\s*<uses-permission android:name="android\.permission\.(?:CAMERA|RECORD_AUDIO)"\s*/>\s*\n', "", s, flags=re.M)
    s = s.replace(
        '<uses-feature android:name="android.hardware.vulkan.version" android:version="0x401000" android:required="true" />',
        '<uses-feature android:name="android.hardware.vulkan.version" android:version="0x401000" android:required="false" />')
    s = re.sub(r'\s+android:icon="@mipmap/ic_launcher"', "", s, count=1)
    s = s.replace('android:label="' + chr(36) + '{appLabel}"', 'android:label="am布局"')
    s = s.replace('android:authorities="' + chr(36) + '{applicationId}.files"', 'android:authorities="' + chr(36) + '{applicationId}.am.files"')
    s = s.replace('android:resource="@xml/file_paths"', 'android:resource="@xml/am_file_paths"')
    s, n = re.subn(
        r'\s*<intent-filter>\s*<action android:name="android\.intent\.action\.MAIN"\s*/>\s*'
        r'<category android:name="android\.intent\.category\.LAUNCHER"\s*/>\s*</intent-filter>',
        "", s, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("launcher intent filter: expected exactly one MAIN/LAUNCHER filter")
    if 'android:name=".MainActivity"' not in s:
        raise SystemExit("AbsentMotion MainActivity declaration is missing")
    path.write_text(s.replace("</manifest>", "    <!-- AE_ABSENTMOTION_LIBRARY_PREP_V1 -->\n</manifest>"), encoding="utf-8")

def transform_file_provider(root: Path) -> None:
    """Give the embedded AM FileProvider a unique authority and a private path scope."""
    xml_dir = root / "android" / "src" / "main" / "res" / "xml"
    source_path = xml_dir / "file_paths.xml"
    target_path = xml_dir / "am_file_paths.xml"
    if not source_path.is_file():
        raise SystemExit("AbsentMotion FileProvider file_paths.xml is missing")
    source = source_path.read_text(encoding="utf-8")
    expected = '<external-files-path name="files" path="ae_am/" />'
    original = '<external-files-path name="files" path="." />'
    if expected in source:
        target = source
    elif original in source:
        target = source.replace(original, expected, 1)
    else:
        raise SystemExit("Unexpected AM FileProvider external path declaration")
    if target_path.exists() and target_path.read_text(encoding="utf-8") != target:
        raise SystemExit("AM FileProvider resource already exists with unexpected contents")
    target_path.write_text(target, encoding="utf-8")


def transform_effect_runtime(root: Path) -> None:
    """Bind Nova's CPU-defined canvas ratio and pixel-scale uniforms in AM's real renderer."""
    path = root / "shared" / "cpp" / "effects.cpp"
    if not path.is_file():
        raise SystemExit(f"AbsentMotion effect runtime source is missing: {path}")
    source = path.read_text(encoding="utf-8")
    marker = "AE_NOVA_RUNTIME_HOST_UNIFORMS_V1"
    if marker in source:
        return
    anchor = '                    else if (automatic && name == "screen") v = {-area.left() * s, -area.top() * s, scene.width * s, scene.height * s};'
    replacement = '''                    else if (automatic && name == "acProporcaoDoNode" && n == 2) {
                        // Unity Vector2.normalized semantics: normalize the actual composition
                        // pixel dimensions on the CPU using float32, not an approximate shader sqrt.
                        const float width = static_cast<float>(scene.width);
                        const float height = static_cast<float>(scene.height);
                        const float magnitude = std::sqrt(width * width + height * height);
                        if (magnitude > 1e-5f) v = {width / magnitude, height / magnitude};
                        else v = {0.0f, 0.0f};
                    }
                    else if (automatic && name == "acEscalaDePixel") v = {tPixel > 0 ? tPixel : 1.0f};
                    else if (automatic && name == "acFrameDuration") { const float fps = scene.fps > 0 ? static_cast<float>(scene.fps) : 30.0f; v = {1.0f / fps}; }
                    else if (automatic && name == "acIterationCount") v = {1.0f};
                    else if (automatic && name == "acRascunho") v = {0.0f};
                    else if (automatic && name == "acCamera3D") v = {0.0f};
                    else if (automatic && name == "acCameraInvVP" && n == 16) { v.assign(16, 0.0f); v[0] = v[5] = v[10] = v[15] = 1.0f; }
                    else if (automatic && name == "acCameraOlho" && n == 3) v = {0.0f, 0.0f, 0.0f};
                    else if (automatic && name == "acCameraOlhoNova" && n == 3) v = {0.0f, 0.0f, 0.0f};
''' + anchor
    if source.count(anchor) != 1:
        raise SystemExit(f"AbsentMotion effect runtime host uniform anchor mismatch: {source.count(anchor)}")
    source = source.replace(anchor, replacement, 1)
    source = source.rstrip() + "\n\n// " + marker + "\n"
    path.write_text(source, encoding="utf-8")

def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    gradle = root / "android" / "build.gradle.kts"
    manifest = root / "android" / "src" / "main" / "AndroidManifest.xml"
    if not gradle.is_file() or not manifest.is_file():
        raise SystemExit(f"Not an AbsentMotion source tree: {root}")
    transform_gradle(gradle)
    transform_manifest(manifest)
    transform_file_provider(root)
    manifest_text = manifest.read_text(encoding="utf-8")
    if '"${applicationId}.files"' in manifest_text or '@xml/file_paths' in manifest_text:
        raise SystemExit("AM FileProvider authority/resource was not isolated")
    if 'android:authorities="${applicationId}.am.files"' not in manifest_text:
        raise SystemExit("AM FileProvider authority is not unique")
    transform_effect_runtime(root)
    print("Prepared AbsentMotion Android sources as a library candidate.")
    print("Host Gradle inclusion, Activity routing, native build, and APK validation remain required.")

if __name__ == "__main__":
    main()
