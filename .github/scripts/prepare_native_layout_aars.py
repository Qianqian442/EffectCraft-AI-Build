#!/usr/bin/env python3
"""Convert the real open-source AM and CapCraft Android apps into embeddable AARs.

The generated AARs retain each editor's original Activity, Compose UI, native
renderer and application lifecycle. Launcher/share intents are removed so Ae
remains the only launcher app; Activities are started explicitly by Ae.
"""
from __future__ import annotations

import ast
import json
import os
import re
from pathlib import Path
import xml.etree.ElementTree as ET

ANDROID = "{http://schemas.android.com/apk/res/android}"


def pin_compile_sdk_37(source: str, label: str) -> str:
    """Pin upstream Android modules to API 37 for current AndroidX metadata."""
    pattern = re.compile(r"(?m)^(?P<indent>[ \t]*)compileSdk(?P<space>[ \t]*)=(?P<after>[ \t]*)(?P<version>\d+)(?P<trailing>[ \t]*)$")
    matches = list(pattern.finditer(source))
    if len(matches) != 1:
        raise SystemExit(f"{label}: expected one compileSdk assignment, found {len(matches)}")
    match = matches[0]
    version = int(match.group("version"))
    if version not in (36, 37):
        raise SystemExit(f"{label}: unexpected compileSdk API {version}; expected 36 or 37")
    if version == 37:
        return source
    start, end = match.span("version")
    return source[:start] + "37" + source[end:]


def self_test_native_compile_sdk() -> None:
    upstream = "android {\n    compileSdk = 36\n}\n"
    expected = "android {\n    compileSdk = 37\n}\n"
    patched = pin_compile_sdk_37(upstream, "fixture")
    if patched != expected:
        raise AssertionError(f"compileSdk API 36 was not raised to API 37: {patched!r}")
    if pin_compile_sdk_37(patched, "fixture") != patched:
        raise AssertionError("compileSdk API 37 patch is not idempotent")
    try:
        pin_compile_sdk_37("android {\n    compileSdk = 38\n}\n", "fixture")
    except SystemExit:
        pass
    else:
        raise AssertionError("unexpected compileSdk API versions must fail closed")

    # py_compile cannot detect a stale call to a renamed helper. Check every
    # compileSdk helper call against the functions actually defined in this file.
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    defined = {
        node.name for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    unresolved = {
        node.func.id for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id.startswith("pin_compile_sdk_")
        and node.func.id not in defined
    }
    if unresolved:
        raise AssertionError(
            "compileSdk helper calls reference undefined functions: "
            + ", ".join(sorted(unresolved))
        )


def once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {count}")
    return source.replace(old, new, 1)


def _block_end(source: str, open_brace: int) -> int:
    depth = 0
    i = open_brace
    quote: str | None = None
    triple = False
    escaped = False
    line_comment = False
    block_comment = False
    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if line_comment:
            if ch == "\n":
                line_comment = False
            i += 1
            continue
        if block_comment:
            if ch == "*" and nxt == "/":
                block_comment = False
                i += 2
            else:
                i += 1
            continue
        if quote is not None:
            if triple:
                if source.startswith('"""', i):
                    quote = None
                    triple = False
                    i += 3
                else:
                    i += 1
                continue
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch == "/" and nxt == "/":
            line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            block_comment = True
            i += 2
            continue
        if source.startswith('"""', i):
            quote = '"'
            triple = True
            i += 3
            continue
        if ch in ('"', "'"):
            quote = ch
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise SystemExit("Unbalanced Kotlin/Gradle block while preparing an Android library.")


def remove_block(source: str, marker: str, label: str) -> str:
    if marker not in source:
        return source
    start = source.index(marker)
    brace = source.find("{", start)
    if brace < 0:
        raise SystemExit(f"{label}: opening brace not found")
    end = _block_end(source, brace)
    return source[:start] + source[end:]


def remove_if_block(source: str, marker: str, label: str) -> str:
    """Remove a complete Kotlin if block whose condition contains a lambda."""
    start = source.index(marker) if marker in source else -1
    if start < 0:
        return source
    line_start = source.rfind("\n", 0, start) + 1
    outer = source.find(") {", start)
    if outer < 0:
        raise SystemExit(f"{label}: outer if-block opener not found")
    brace = outer + 2
    end = _block_end(source, brace)
    if end < len(source) and source[end] == "\n":
        end += 1
    return source[:line_start] + source[end:]


def remove_signing_file_block(source: str) -> str:
    """Remove AbsentMotion's complete optional release signing if-block."""
    marker = '    val signingFile = rootProject.file("signing.properties")'
    if marker not in source:
        return source
    line_start = source.rfind("\n", 0, source.index(marker)) + 1
    outer_if = source.find("    if (signingFile.isFile) {", source.index(marker))
    if outer_if < 0:
        raise SystemExit("AbsentMotion release signing if-block was not found")
    brace = source.find("{", outer_if)
    end = _block_end(source, brace)
    if end < len(source) and source[end] == "\n":
        end += 1
    return source[:line_start] + source[end:]


def write_text(path: Path, source: str) -> None:
    path.write_text(source, encoding="utf-8")


def install_file_provider_subclass(java_root: Path, package: str, class_name: str) -> None:
    """Give each embedded editor a distinct provider component while retaining AndroidX behavior."""
    package_path = java_root / Path(*package.split("."))
    package_path.mkdir(parents=True, exist_ok=True)
    source_path = package_path / f"{class_name}.java"
    source = (
        f"package {package};\n\n"
        "import androidx.core.content.FileProvider;\n\n"
        "/** Dedicated FileProvider for the embedded native editor. */\n"
        f"public final class {class_name} extends FileProvider {{\n"
        "}\n"
    )
    if source_path.is_file():
        existing = source_path.read_text(encoding="utf-8")
        if existing != source:
            raise SystemExit(f"Refusing to overwrite an unexpected FileProvider subclass: {source_path}")
        return
    source_path.write_text(source, encoding="utf-8")


def patch_manifest(path: Path, activity_name: str, capcraft: bool) -> None:
    tree = ET.parse(path)
    root = tree.getroot()
    app = root.find("application")
    if app is None:
        raise SystemExit(f"Android library manifest has no application node: {path}")

    # Application-level identity/theme belong to the Ae host. CapCraft's process
    # Application is retained because it lazily owns the original Rust engine.
    app_theme = app.attrib.get(ANDROID + "theme")
    allowed_app_attrs = {ANDROID + "name"} if capcraft else set()
    for key in list(app.attrib):
        if key not in allowed_app_attrs:
            del app.attrib[key]

    # The AbsentMotion app-level theme moves onto its Activity when merged into Ae.
    if not capcraft and not app_theme:
        raise SystemExit(f"AbsentMotion source manifest has no application theme: {path}")

    found = False
    for node in list(app):
        tag = node.tag.rsplit("}", 1)[-1]
        name = node.attrib.get(ANDROID + "name", "")
        if tag == "activity" and name == activity_name:
            found = True
            node.attrib[ANDROID + "exported"] = "false"
            if capcraft:
                node.attrib[ANDROID + "theme"] = "@style/Theme.CapCraft"
            else:
                node.attrib[ANDROID + "theme"] = app_theme
            # Ae owns all launcher and share entry points; it opens the native
            # Activity explicitly in the same process/package.
            for child in list(node):
                if child.tag.rsplit("}", 1)[-1] == "intent-filter":
                    node.remove(child)
        elif tag == "activity" and name.endswith(".ImportActivity"):
            node.attrib[ANDROID + "exported"] = "false"
            for child in list(node):
                if child.tag.rsplit("}", 1)[-1] == "intent-filter":
                    node.remove(child)
        elif tag == "service" and capcraft and name.endswith(".ScreenRecordService"):
            # Ae deliberately has no RECORD_AUDIO permission. Keep the upstream
            # screen capture service, but remove its optional microphone FGS type.
            node.attrib[ANDROID + "foregroundServiceType"] = "mediaProjection"
        elif tag == "provider" and name == "androidx.core.content.FileProvider":
            # The host app also declares AndroidX FileProvider. Give each embedded
            # editor a distinct subclass so manifest merging preserves all three
            # providers, their authorities and their independent path resources.
            provider_class = (
                "io.github.artcraftandroid.capcraft.AeCapCraftFileProvider"
                if capcraft else "app.absentmotion.AeAbsentMotionFileProvider"
            )
            node.attrib[ANDROID + "name"] = provider_class
            suffix = "capcraft.files" if capcraft else "absentmotion.files"
            node.attrib[ANDROID + "authorities"] = "${applicationId}." + suffix
            for child in list(node):
                if child.tag.rsplit("}", 1)[-1] == "meta-data" and child.attrib.get(ANDROID + "name") == "android.support.FILE_PROVIDER_PATHS":
                    resource = "capcraft_file_paths" if capcraft else "am_file_paths"
                    child.attrib[ANDROID + "resource"] = "@xml/" + resource

    if not found:
        raise SystemExit(f"Could not find native editor Activity {activity_name} in {path}")

    # Ae owns account access through Cloudflare and has no LAN/P2P account service.
    # Preserve media/rendering permissions, but strip local-network, camera/microphone,
    # and package-install permissions from embedded standalone editor manifests.
    blocked_permissions = {
        "android.permission.REQUEST_INSTALL_PACKAGES",
        "android.permission.UPDATE_PACKAGES_WITHOUT_USER_ACTION",
        "android.permission.CAMERA",
        "android.permission.RECORD_AUDIO",
        "android.permission.FOREGROUND_SERVICE_MICROPHONE",
        "android.permission.ACCESS_LOCAL_NETWORK",
    }
    for permission in list(root.findall("uses-permission")):
        if permission.attrib.get(ANDROID + "name") in blocked_permissions:
            root.remove(permission)

    # Do not let the upstream AM Vulkan 1.4 feature gate hide Ae from devices
    # which support the renderer's fallback but not that optional API level.
    for feature in list(root.findall("uses-feature")):
        if feature.attrib.get(ANDROID + "name") == "android.hardware.vulkan.version":
            feature.attrib[ANDROID + "required"] = "false"

    ET.register_namespace("android", "http://schemas.android.com/apk/res/android")
    tree.write(path, encoding="utf-8", xml_declaration=True)


def rename_file_paths_resource(source: Path, renamed: Path) -> None:
    if source.is_file():
        if renamed.exists():
            raise SystemExit(f"Both original and renamed FileProvider resources exist: {source}, {renamed}")
        source.rename(renamed)
    elif not renamed.is_file():
        raise SystemExit(f"Native editor FileProvider resource is missing: {source}")


def prepare_absentmotion(root: Path) -> None:
    rename_file_paths_resource(
        root / "android/src/main/res/xml/file_paths.xml",
        root / "android/src/main/res/xml/am_file_paths.xml",
    )
    gradle_root = root / "build.gradle.kts"
    s = gradle_root.read_text(encoding="utf-8")
    s = once(
        s,
        '    id("com.android.application") version "9.4.1" apply false\n',
        '    id("com.android.application") version "9.4.1" apply false\n'
        '    id("com.android.library") version "9.4.1" apply false\n',
        "AbsentMotion root Android library plugin",
    )
    write_text(gradle_root, s)

    version_file = root / "version.properties"
    if not version_file.is_file():
        raise SystemExit("AbsentMotion upstream version.properties is missing.")
    version_match = re.search(r"(?m)^versionCode=(\d+)\s*$",
                              version_file.read_text(encoding="utf-8"))
    if version_match is None:
        raise SystemExit("AbsentMotion upstream version.properties has no numeric versionCode.")
    upstream_version_code = int(version_match.group(1))

    module = root / "android/build.gradle.kts"
    s = module.read_text(encoding="utf-8")
    s = pin_compile_sdk_37(s, "AbsentMotion Android module")
    s = once(s, '    id("com.android.application")\n', '    id("com.android.library")\n',
             "AbsentMotion app-to-library plugin")
    s = re.sub(r'^val appVersion = .*\n', '', s, flags=re.M)
    s = re.sub(r'^val testCopy = .*\n', '', s, flags=re.M)
    s = remove_if_block(
        s,
        'if (toolVerificationOff && gradle.startParameter.taskNames.any',
        "AbsentMotion debug-only tool-verification guard",
    )
    # No applicationId/version/signing belongs in an AAR; the host controls them.
    for pattern in (
        r'^\s*applicationId = .*\n',
        r'^\s*if \(testCopy\) versionNameSuffix = .*\n',
        r'^\s*manifestPlaceholders\["appLabel"\] = .*\n',
        r'^\s*targetSdk = .*\n',
        r'^\s*versionCode = .*\n',
        r'^\s*versionName = .*\n',
    ):
        s = re.sub(pattern, "", s, flags=re.M)
    s = remove_signing_file_block(s)
    # Dependency metadata controls APK/AAB manifests and is not part of an AAR.
    # The upstream AbsentMotion application DSL declares this unconditionally;
    # remove it when converting the original editor to an Android library.
    s = remove_block(s, "    dependenciesInfo {", "AbsentMotion application dependency metadata")
    s = remove_block(s, "    buildTypes {", "AbsentMotion application-only build types")
    build_types = """    buildTypes {
        debug {
            buildConfigField("boolean", "TOOL_VERIFY_OFF", toolVerificationOff.toString())
        }
        release {
            buildConfigField("boolean", "TOOL_VERIFY_OFF", "false")
        }
    }
"""
    # Build variants belong inside the Android extension, not in the top-level
    # androidComponents callback. The pinned AbsentMotion revision declares
    # androidComponents at column zero, so the old indentation-based anchor
    # failed before AAR creation.
    android_match = re.search(r"(?m)^android\s*\{", s)
    if not android_match:
        raise SystemExit("AbsentMotion Android DSL block was not found")
    android_open = s.find("{", android_match.start())
    android_end = _block_end(s, android_open)
    android_close = android_end - 1
    if android_close < android_open or s[android_close] != "}":
        raise SystemExit("AbsentMotion Android DSL block boundary is invalid")
    s = s[:android_close].rstrip() + "\n\n" + build_types + s[android_close:]
    if 'id("com.android.application")' in s or "applicationId =" in s:
        raise SystemExit("AbsentMotion still has application-only Gradle configuration.")
    if "buildConfig = true" not in s:
        raise SystemExit("AbsentMotion AAR needs generated BuildConfig fields.")
    s = add_build_config_version_code(s, upstream_version_code)
    write_text(module, s)

    install_file_provider_subclass(
        root / "android/src/main/java", "app.absentmotion", "AeAbsentMotionFileProvider"
    )
    patch_manifest(root / "android/src/main/AndroidManifest.xml",
                   ".MainActivity", capcraft=False)


def prepare_capcraft(root: Path) -> None:
    ffmpeg_script = root / "src/scripts/ffmpeg-mobile.sh"
    ffmpeg_source = ffmpeg_script.read_text(encoding="utf-8")
    old_jobs = "jobs=$(getconf _NPROCESSORS_ONLN 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)"
    new_jobs = "jobs=${FFMPEG_BUILD_JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)}"
    if old_jobs in ffmpeg_source:
        ffmpeg_source = ffmpeg_source.replace(old_jobs, new_jobs, 1)
        write_text(ffmpeg_script, ffmpeg_source)
    elif new_jobs not in ffmpeg_source:
        raise SystemExit("CapCraft FFmpeg build job limit anchor changed unexpectedly.")
    android = root / "src/crates/capcraft-android/android"
    catalog = android / "gradle/libs.versions.toml"
    s = catalog.read_text(encoding="utf-8")
    s = once(
        s,
        'android-application = { id = "com.android.application", version.ref = "agp" }\n',
        'android-application = { id = "com.android.application", version.ref = "agp" }\n'
        'android-library = { id = "com.android.library", version.ref = "agp" }\n',
        "CapCraft version catalog library plugin",
    )
    write_text(catalog, s)

    root_gradle = android / "build.gradle.kts"
    s = root_gradle.read_text(encoding="utf-8")
    if "libs.plugins.android.library" not in s:
        s = once(
            s,
            '    alias(libs.plugins.android.application) apply false\n',
            '    alias(libs.plugins.android.application) apply false\n'
            '    alias(libs.plugins.android.library) apply false\n',
            "CapCraft root Android library plugin",
        )
    write_text(root_gradle, s)

    module = android / "app/build.gradle.kts"
    s = module.read_text(encoding="utf-8")
    s = pin_compile_sdk_37(s, "CapCraft Android module")
    s = once(s, "    alias(libs.plugins.android.application)\n",
             "    alias(libs.plugins.android.library)\n",
             "CapCraft app-to-library plugin")
    s = re.sub(r'^val appVersion: String = .*\n', '', s, flags=re.M)
    s = remove_block(s, 'val appVersionCode: Int = run {', "CapCraft application version code")
    s = re.sub(r'^val releaseKeystore: String\? = .*\n', '', s, flags=re.M)
    s = re.sub(r'^val unsignedRelease: Boolean = .*\n', '', s, flags=re.M)
    s = re.sub(r'^\s*applicationId = .*\n', '', s, flags=re.M)
    s = re.sub(r'^\s*targetSdk = .*\n', '', s, flags=re.M)
    s = re.sub(r'^\s*versionCode = .*\n', '', s, flags=re.M)
    s = re.sub(r'^\s*versionName = .*\n', '', s, flags=re.M)
    s = remove_block(s, "    signingConfigs {", "CapCraft application signing")
    s = remove_block(s, "    buildTypes {", "CapCraft application-only build types")
    s = remove_block(s, "    dependenciesInfo {", "CapCraft app dependency metadata")
    s = once(
        s,
        "    buildFeatures {\n        compose = true\n    }\n",
        "    buildFeatures {\n        compose = true\n        buildConfig = true\n    }\n",
        "CapCraft AAR BuildConfig generation",
    )
    if "alias(libs.plugins.android.application)" in s or "applicationId =" in s:
        raise SystemExit("CapCraft still has application-only Gradle configuration.")
    write_text(module, s)

    rename_file_paths_resource(
        android / "app/src/main/res/xml/file_paths.xml",
        android / "app/src/main/res/xml/capcraft_file_paths.xml",
    )
    install_file_provider_subclass(
        android / "app/src/main/java",
        "io.github.artcraftandroid.capcraft",
        "AeCapCraftFileProvider",
    )
    manifest = android / "app/src/main/AndroidManifest.xml"
    patch_manifest(manifest, ".MainActivity", capcraft=True)

    # CapCraftApplication remains the merged process Application, but do not
    # boot its native engine when Ae itself starts. MainActivity accesses the
    # lazy engine only after the user enters the CapCraft layout.
    application = android / "app/src/main/java/io/github/artcraftandroid/capcraft/CapCraftApplication.kt"
    s = application.read_text(encoding="utf-8")
    old = "        // begun with the process rather than with the first screen: it is ready the sooner\n        engine\n"
    new = "        // AE_NATIVE_CAPCRAFT_LAZY_ENGINE_V1: start the Rust engine only when its Activity opens.\n"
    if new not in s:
        s = once(s, old, new, "CapCraft lazy native engine startup")
        write_text(application, s)
    activity = android / "app/src/main/java/io/github/artcraftandroid/capcraft/MainActivity.kt"
    a = activity.read_text(encoding="utf-8")
    if "application as CapCraftApplication" not in a or "app.engine.await()" not in a:
        raise SystemExit("CapCraft MainActivity no longer awaits the native Application engine.")


def ensure_cpp_runtime_pick_first(source: str) -> str:
    """Add a single libc++_shared.so pickFirst rule to the generated host Gradle template."""
    function = re.search(
        r"(?ms)^def build_gradle\([^\n]*\):.*?(?=^def settings_gradle\()",
        source,
    )
    if function is None:
        raise SystemExit("Ae Android Gradle build_gradle template was not found.")
    body = function.group(0)
    pick_first = "pickFirsts += ['**/libc++_shared.so']"
    if pick_first in body:
        return source

    open_brace = "{{" if "{{" in body else "{"
    close_brace = "}}" if open_brace == "{{" else "}"

    # Prefer the upstream jniLibs block. It may or may not declare
    # useLegacyPackaging; either way the native-library collision rule is valid.
    jni = re.search(r"(?m)^(?P<indent>[ \t]*)jniLibs[ \t]*(?:\{\{|\{)[ \t]*$", body)
    if jni is not None:
        line_end = body.find("\n", jni.end())
        if line_end < 0:
            raise SystemExit("Ae jniLibs block has no following line.")
        insertion = jni.group("indent") + "    " + pick_first + "\n"
        body = body[:line_end + 1] + insertion + body[line_end + 1:]
    else:
        packaging = re.search(r"(?m)^(?P<indent>[ \t]*)packaging[ \t]*(?:\{\{|\{)[ \t]*$", body)
        if packaging is not None:
            line_end = body.find("\n", packaging.end())
            if line_end < 0:
                raise SystemExit("Ae packaging block has no following line.")
            inner = packaging.group("indent") + "    "
            block = (
                inner + "jniLibs " + open_brace + "\n"
                + inner + "    " + pick_first + "\n"
                + inner + close_brace + "\n"
            )
            body = body[:line_end + 1] + block + body[line_end + 1:]
        else:
            compile_options = re.search(
                r"(?m)^(?P<indent>[ \t]*)compileOptions[ \t]*(?:\{\{|\{)[ \t]*$",
                body,
            )
            if compile_options is None:
                raise SystemExit("Ae Gradle template has neither jniLibs nor a safe packaging insertion point.")
            indent = compile_options.group("indent")
            block = (
                indent + "packaging " + open_brace + "\n"
                + indent + "    jniLibs " + open_brace + "\n"
                + indent + "        " + pick_first + "\n"
                + indent + "    " + close_brace + "\n"
                + indent + close_brace + "\n\n"
            )
            body = body[:compile_options.start()] + block + body[compile_options.start():]

    return source[:function.start()] + body + source[function.end():]


def self_test_cpp_runtime_packaging() -> None:
    """Exercise the Gradle patch against upstream and variant template shapes."""
    pick_first = "pickFirsts += ['**/libc++_shared.so']"
    variants = [
        (
            "def build_gradle():\n"
            '    return f"""android {{\n'
            "    packaging {{\n"
            "        jniLibs {{\n"
            "            useLegacyPackaging = false\n"
            "        }}\n"
            "    }}\n"
            "    compileOptions {{\n"
            "    }}\n"
            "}}\n"
            '"""\n'
            "def settings_gradle():\n",
            True,
        ),
        (
            "def build_gradle():\n"
            '    return f"""android {{\n'
            "    packaging {{\n"
            "        jniLibs {{\n"
            "        }}\n"
            "    }}\n"
            "    compileOptions {{\n"
            "    }}\n"
            "}}\n"
            '"""\n'
            "def settings_gradle():\n",
            False,
        ),
        (
            "def build_gradle():\n"
            '    return f"""android {{\n'
            "    compileOptions {{\n"
            "    }}\n"
            "}}\n"
            '"""\n'
            "def settings_gradle():\n",
            False,
        ),
    ]
    for source, has_legacy in variants:
        patched = ensure_cpp_runtime_pick_first(source)
        if patched.count("pickFirsts += ['**/libc++_shared.so']") != 1:
            raise AssertionError("shared C++ pickFirst rule was not inserted exactly once")
        if has_legacy and "useLegacyPackaging = false" not in patched:
            raise AssertionError("existing jniLibs packaging behavior was not preserved")
        jni_at = patched.find("jniLibs {{")
        if jni_at >= 0:
            rule_at = patched.find(pick_first, jni_at)
            close_at = patched.find("        }}", jni_at)
            if not (jni_at < rule_at < close_at):
                raise AssertionError("shared C++ pickFirst rule escaped its jniLibs block")
        if ensure_cpp_runtime_pick_first(patched) != patched:
            raise AssertionError("shared C++ pickFirst patch is not idempotent")


def patch_ae_gradle_builder(builder: Path) -> None:
    generator = builder / "lib/android_project.py"
    s = generator.read_text(encoding="utf-8")
    s = s.replace('GRADLE_PLUGIN_VERSION = "8.7.3"', 'GRADLE_PLUGIN_VERSION = "9.4.1"', 1)
    if 'GRADLE_PLUGIN_VERSION = "9.4.1"' not in s:
        raise SystemExit("Ae Gradle plugin version could not be aligned with the native AAR toolchains.")
    s = s.replace("compileSdk {target_sdk}", "compileSdk 37", 1)
    s = s.replace(
        '    min_sdk = int(sdk.get("min_sdk_version", 21))',
        '    min_sdk = max(33, int(sdk.get("min_sdk_version", 21)))',
        1,
    )
    if 'min_sdk = max(33, int(sdk.get("min_sdk_version", 21)))' not in s:
        raise SystemExit("Ae host minSdk was not raised to the two native editor modules' supported floor.")

    # The AI service compiles in the host app; align its Kotlin toolchain with the
    # two source projects so the generated application consumes matching metadata.
    # AGP 9.4.1 supplies Kotlin compilation itself. Keep only the Compose
    # compiler plugin; applying org.jetbrains.kotlin.android as well is unsupported.
    s = s.replace("version '2.0.21'", "version '2.4.21'")
    kotlin_android = "id 'org.jetbrains.kotlin.android' version '2.4.21'"
    kotlin_compose = "id 'org.jetbrains.kotlin.plugin.compose' version '2.4.21'"
    if kotlin_android in s:
        s = s.replace(kotlin_android, kotlin_compose, 1)
    elif kotlin_compose not in s:
        raise SystemExit("Ae host Gradle generator is missing the Kotlin/Compose plugin block.")
    s = s.replace("kotlin-bom:2.0.21", "kotlin-bom:2.4.21")
    s = s.replace('agp = "8.7.3"', 'agp = "9.4.1"')
    s = s.replace('kotlin = "2.0.21"', 'kotlin = "2.4.21"')
    dep_anchor = "    implementation 'androidx.games:games-activity:4.4.0'\n"
    deps = """    implementation files('libs/absentmotion-foss-release.aar')
    implementation files('libs/capcraft-release.aar')
    implementation platform('androidx.compose:compose-bom:2026.09.00')
    implementation 'androidx.core:core-ktx:1.17.0'
    implementation 'androidx.activity:activity-compose:1.13.0'
    implementation 'androidx.lifecycle:lifecycle-runtime-compose:2.9.4'
    implementation 'androidx.lifecycle:lifecycle-viewmodel-compose:2.9.4'
    implementation 'androidx.compose.ui:ui'
    implementation 'androidx.compose.ui:ui-graphics'
    implementation 'androidx.compose.foundation:foundation'
    implementation 'androidx.compose.material3:material3'
    implementation 'org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2'
    implementation 'org.jetbrains.kotlin:kotlin-stdlib:2.4.21'
    implementation 'net.java.dev.jna:jna:5.19.1@aar'
    implementation 'androidx.camera:camera-camera2:1.6.2'
    implementation 'androidx.camera:camera-view:1.6.2'
    implementation 'androidx.exifinterface:exifinterface:1.4.2'
    implementation 'com.google.zxing:core:3.5.4'
    implementation 'org.brotli:dec:0.1.2'
"""
    if "absentmotion-foss-release.aar" not in s:
        s = once(s, dep_anchor, dep_anchor + deps, "Ae host native layout AAR dependencies")

    # Preserve one copy of the shared C++ runtime when the two native AARs
    # are merged. The ArtCraft generator has changed its jniLibs formatting
    # across revisions, so patch the generated Gradle template structurally
    # instead of requiring a particular useLegacyPackaging line.
    s = ensure_cpp_runtime_pick_first(s)
    if "pickFirsts += ['**/libc++_shared.so']" not in s:
        raise SystemExit("Ae host shared C++ runtime pickFirst rule was not installed.")
    rules_marker = '    (gradle_dir / "gradle.properties").write_text(GRADLE_PROPERTIES)\n'
    rules_code = """    (gradle_dir / "proguard-rules.pro").write_text(
        "\\n".join([
            "-keep class app.absentmotion.** { *; }",
            "-keep class io.github.artcraftandroid.capcraft.** { *; }",
            "-keep class uniffi.** { *; }",
            "-keep class net.java.dev.jna.** { *; }",
            "-keepclasseswithmembernames,includedescriptorclasses class * {",
            "    native <methods>;",
            "}",
            "-keepattributes *Annotation*,Signature,InnerClasses,EnclosingMethod",
        ]) + "\\n"
    )
"""
    if "app.absentmotion.**" not in s:
        s = once(s, rules_marker, rules_marker + rules_code, "Ae native layout R8 keep rules")
    write_text(generator, s)

    # ArtCraft copies this entire directory to the generated Android Gradle root.
    wrapper = builder / "templates/gradle/gradle/wrapper/gradle-wrapper.properties"
    w = wrapper.read_text(encoding="utf-8")
    w = re.sub(r"^distributionUrl=.*$", "distributionUrl=https\\://services.gradle.org/distributions/gradle-9.8.2-bin.zip", w, flags=re.M)
    w = re.sub(r"^distributionSha256Sum=.*$", "distributionSha256Sum=21bd5da2de49b642904077f38c0efdc7778e92b3ed0889392dca61b97e389607", w, flags=re.M)
    if "gradle-9.8.2-bin.zip" not in w:
        raise SystemExit("Ae host Gradle wrapper was not upgraded for AGP 9.4.1.")
    write_text(wrapper, w)



def verify_vendored_native_sources(repo_root: Path) -> dict[str, object]:
    """Verify the source snapshots for the two native layouts before AAR packaging.

    The build still checks out the same immutable upstream revisions into fresh
    work directories. These vendored snapshots are the repository's traceable
    copies and must match those pins, carry their notices, and contain the full
    source/effect trees; they are not substitutes for the build checkouts.
    """
    am = repo_root / "vendor/absentmotion"
    cc = repo_root / "vendor/capcraft-forge"
    versions = repo_root / "vendor/SOURCE-VERSIONS.md"

    expected = {
        "absentmotion": {
            "tag": "v5.5.4",
            "commit": "5eac10104630ba40706b825e6ff6878e0e804a61",
        },
        "capcraft": {
            "tag": "v0.0.10",
            "commit": "7980a5af89407a95957570f3a0262aabfb9e0f26",
        },
    }

    def require_files(root: Path, paths: tuple[str, ...], label: str) -> None:
        missing = [relative for relative in paths if not (root / relative).is_file()]
        if missing:
            raise SystemExit(f"{label} vendored source is incomplete; missing: {missing}")

    def verify_pin(root: Path, label: str, pin: dict[str, str]) -> None:
        path = root / "AE_SOURCE_PIN.txt"
        if not path.is_file():
            raise SystemExit(f"{label} vendored source pin is missing: {path}")
        content = path.read_text(encoding="utf-8")
        for value in (pin["tag"], pin["commit"]):
            if value not in content:
                raise SystemExit(f"{label} vendored source pin does not contain {value}")

    require_files(
        am,
        (
            "README.md",
            "LICENSE",
            "NOTICE",
            "THIRD_PARTY_NOTICES.md",
            "android/build.gradle.kts",
            "android/src/main/AndroidManifest.xml",
            "android/src/main/kotlin/app/absentmotion/MainActivity.kt",
            "shared/cpp/CMakeLists.txt",
            "shared/assets/effects/index.json",
        ),
        "AbsentMotion",
    )
    require_files(
        cc,
        (
            "README.md",
            "LICENSE",
            "NOTICE",
            "CREDITS.md",
            "THIRD_PARTY_NOTICES.md",
            "src/Cargo.toml",
            "src/crates/concat-effects/Cargo.toml",
            "src/crates/capcraft-android/android/app/build.gradle.kts",
            "src/crates/capcraft-android/android/app/src/main/AndroidManifest.xml",
            "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/CapCraftApplication.kt",
            "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/MainActivity.kt",
            "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/home/HomeScreen.kt",
            "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/editor/EditorScreen.kt",
            "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/editor/Timeline.kt",
            "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/editor/panels/PanelHost.kt",
        ),
        "CapCraft Forge",
    )
    verify_pin(am, "AbsentMotion", expected["absentmotion"])
    verify_pin(cc, "CapCraft Forge", expected["capcraft"])

    if not versions.is_file():
        raise SystemExit("Vendored source provenance file is missing: vendor/SOURCE-VERSIONS.md")
    provenance = versions.read_text(encoding="utf-8")
    for pin in expected.values():
        if pin["commit"] not in provenance:
            raise SystemExit(f"vendor/SOURCE-VERSIONS.md does not record {pin['commit']}")

    am_index_path = am / "shared/assets/effects/index.json"
    am_ids = json.loads(am_index_path.read_text(encoding="utf-8"))
    if not isinstance(am_ids, list) or not all(isinstance(item, str) for item in am_ids):
        raise SystemExit("AbsentMotion effect index must be a JSON array of IDs")
    if len(am_ids) != 242 or len(set(am_ids)) != 242:
        raise SystemExit(
            f"AbsentMotion effect index changed: expected 242 unique IDs, "
            f"got {len(am_ids)} entries / {len(set(am_ids))} unique"
        )
    missing_am = [
        effect_id for effect_id in am_ids
        if not (am / "shared/assets/effects" / f"{effect_id}.json").is_file()
    ]
    if missing_am:
        raise SystemExit(
            "AbsentMotion effect index references missing definitions: "
            + ", ".join(missing_am[:20])
        )

    packages = cc / "src/crates/concat-effects/packages"
    manifests = list(packages.glob("*/effect.toml"))
    shaders = list(packages.glob("*/effect.wgsl"))
    if len(manifests) != 293 or len(shaders) != 244:
        raise SystemExit(
            "CapCraft effect-source inventory changed: "
            f"expected 293 manifests / 244 WGSL shaders, "
            f"got {len(manifests)} manifests / {len(shaders)} shaders"
        )

    report = {
        "absentmotion": {
            **expected["absentmotion"],
            "source_files": sum(1 for path in am.rglob("*") if path.is_file()),
            "effect_definitions": len(am_ids),
            "license": "Apache-2.0",
        },
        "capcraft": {
            **expected["capcraft"],
            "source_files": sum(1 for path in cc.rglob("*") if path.is_file()),
            "effect_manifests": len(manifests),
            "wgsl_shaders": len(shaders),
            "license": "AGPL-3.0-or-later",
        },
    }
    print("Verified vendored native editor source snapshots:")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def locate_ae_source_root() -> Path:
    """Locate the checked-out Ae repository, not the outer Actions workspace.

    The APK job checks the Ae repository out under build-assets/, while
    GITHUB_WORKSPACE points to the parent workspace that also contains the
    isolated upstream source checkouts (AbsentMotion and CapCraft).
    """
    script_root = Path(__file__).resolve().parents[2]
    if (script_root / "vendor/SOURCE-VERSIONS.md").is_file():
        return script_root

    workspace_root = Path(os.environ.get("GITHUB_WORKSPACE", Path.cwd())).resolve()
    if (workspace_root / "vendor/SOURCE-VERSIONS.md").is_file():
        return workspace_root

    raise SystemExit(
        "Could not locate the Ae repository root: expected vendor/SOURCE-VERSIONS.md "
        f"beside the build script or in GITHUB_WORKSPACE (script root: {script_root}, "
        f"workspace: {workspace_root})."
    )


def add_build_config_version_code(source: str, version_code: int) -> str:
    """Keep upstream BuildConfig.VERSION_CODE available after app-to-AAR conversion."""
    if version_code <= 0:
        raise SystemExit(f"AbsentMotion versionCode must be positive, got {version_code}")
    anchor = '        buildConfigField("boolean", "COMPATIBLE", "false")\n'
    field = f'        buildConfigField("int", "VERSION_CODE", "{version_code}")\n'
    if field in source:
        return source
    return once(source, anchor, anchor + field,
                "AbsentMotion library BuildConfig.VERSION_CODE")


def self_test_absentmotion_build_config_version_code() -> None:
    fixture = (
        'android {\n'
        '    defaultConfig {\n'
        '        buildConfigField("boolean", "COMPATIBLE", "false")\n'
        '    }\n'
        '}\n'
    )
    expected = '        buildConfigField("int", "VERSION_CODE", "72")\n'
    patched = add_build_config_version_code(fixture, 72)
    if expected not in patched:
        raise AssertionError("AbsentMotion library BuildConfig.VERSION_CODE was not preserved")
    if add_build_config_version_code(patched, 72) != patched:
        raise AssertionError("AbsentMotion library version-code patch is not idempotent")
    try:
        add_build_config_version_code(fixture, 0)
    except SystemExit:
        pass
    else:
        raise AssertionError("non-positive AbsentMotion versionCode must fail closed")

def self_test_absentmotion_application_metadata() -> None:
    """Ensure app-only dependency metadata is removed from the AAR DSL."""
    source = """android {
    namespace = "app.absentmotion"
    dependenciesInfo {
        includeInApk = false
        includeInBundle = false
    }
    buildFeatures {
        buildConfig = true
    }
}
"""
    patched = remove_block(
        source,
        "    dependenciesInfo {",
        "AbsentMotion application dependency metadata test",
    )
    if "dependenciesInfo" in patched or "includeInApk" in patched or "includeInBundle" in patched:
        raise AssertionError("application dependency metadata remained in the AAR DSL")
    if 'namespace = "app.absentmotion"' not in patched or "buildConfig = true" not in patched:
        raise AssertionError("removing dependency metadata damaged unrelated Android library settings")

def main() -> None:
    self_test_cpp_runtime_packaging()
    self_test_native_compile_sdk()
    self_test_absentmotion_application_metadata()
    self_test_absentmotion_build_config_version_code()
    workspace_root = locate_ae_source_root()
    verify_vendored_native_sources(workspace_root)
    absentmotion = Path(os.environ["ABSENTMOTION_DIR"]).resolve()
    capcraft = Path(os.environ["CAPCRAFT_DIR"]).resolve()
    for root in (absentmotion, capcraft):
        if not root.is_dir():
            raise SystemExit(f"Open-source editor checkout is missing: {root}")

    prepare_absentmotion(absentmotion)
    prepare_capcraft(capcraft)

    # The AARs are built in their own Gradle projects, then copied into this
    # shared template directory before the final Ae app project is generated.
    builder_raw = os.environ.get("ARTCRAFT_BUILDER_DIR")
    if builder_raw:
        builder = Path(builder_raw).resolve()
        patch_ae_gradle_builder(builder)

        # The single-APK DeepSeek runtime uses the same Gradle version catalog
        # as the generated Ae host. Bring it to the exact AGP/Kotlin pair used
        # by the original AbsentMotion module before Gradle configures projects.
        ai_catalog = builder / "effectcraft-ai-libs.versions.toml"
        if not ai_catalog.is_file():
            raise SystemExit("The embedded DeepSeek version catalog is missing; the single-APK AI integration must run first.")
        ai_versions = ai_catalog.read_text(encoding="utf-8")
        ai_versions = ai_versions.replace('agp = "8.13.2"', 'agp = "9.4.1"')
        ai_versions = ai_versions.replace('agp = "8.7.3"', 'agp = "9.4.1"')
        ai_versions = ai_versions.replace('kotlin = "2.3.0"', 'kotlin = "2.4.21"')
        ai_versions = ai_versions.replace('kotlin = "2.0.21"', 'kotlin = "2.4.21"')
        if 'agp = "9.4.1"' not in ai_versions or 'kotlin = "2.4.21"' not in ai_versions:
            raise SystemExit("Embedded DeepSeek runtime Gradle catalog is not aligned with AGP 9.4.1/Kotlin 2.4.21.")
        ai_catalog.write_text(ai_versions, encoding="utf-8")

        libs = builder / "templates/gradle/libs"
        libs.mkdir(parents=True, exist_ok=True)

    report = {
        "absentmotion": {
            "module": "android",
            "gradle_task": ":app:bundleFossReleaseAar",
            "activity": "app.absentmotion.MainActivity",
            "application": None,
        },
        "capcraft": {
            "module": "src/crates/capcraft-android/android",
            "gradle_task": ":app:bundleReleaseAar",
            "activity": "io.github.artcraftandroid.capcraft.MainActivity",
            "application": "io.github.artcraftandroid.capcraft.CapCraftApplication",
            "lazy_engine_start": True,
        },
        "host": {
            "min_sdk": 33,
            "compile_sdk": 37,
            "gradle_plugin": "9.4.1",
            "gradle": "9.8.2",
        },
        "status": "source-prepared; AAR builds and final APK packaging are separate required gates",
    }
    out = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "native-editor-aars-preparation.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
