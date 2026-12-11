#!/usr/bin/env python3
"""Merge the three genuine editor AARs into the generated Ae Android host project."""
from __future__ import annotations

import re
import shutil
import sys
import tomllib
from pathlib import Path

DEPENDENCIES = r"""
    // Genuine upstream Android editors, built as AARs in their own pinned Gradle builds.
    implementation fileTree(dir: 'libs', include: ['*.aar'])

    // AbsentMotion and CapCraft Forge (Compose + lifecycle + JNA/UniFFI).
    implementation 'androidx.core:core-ktx:1.17.0'
    implementation 'androidx.activity:activity-compose:1.13.0'
    implementation 'androidx.lifecycle:lifecycle-runtime-compose:2.9.4'
    implementation 'androidx.lifecycle:lifecycle-viewmodel-compose:2.9.4'
    implementation platform('androidx.compose:compose-bom:2026.09.00')
    implementation 'androidx.compose.ui:ui'
    implementation 'androidx.compose.ui:ui-graphics'
    implementation 'androidx.compose.foundation:foundation'
    implementation 'androidx.compose.material3:material3'
    implementation 'org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2'
    implementation 'net.java.dev.jna:jna:5.19.1@aar'
    implementation 'androidx.camera:camera-camera2:1.6.2'
    implementation 'androidx.camera:camera-view:1.6.2'
    implementation 'androidx.exifinterface:exifinterface:1.4.2'
    implementation 'com.google.zxing:core:3.5.4'
    implementation 'org.brotli:dec:0.1.2'

    // OpenEditz (NV) Android editor dependencies. Its original FFmpeg / Rajawali /
    // IndicatorSeekbar AARs are copied alongside the editor AAR, not nested inside it.
    implementation 'androidx.appcompat:appcompat:1.7.1'
    implementation 'com.google.android.material:material:1.14.0'
    implementation 'com.google.code.gson:gson:2.13.2'
    implementation 'org.jsoup:jsoup:1.21.2'
    implementation 'com.google.android.gms:play-services-ads:24.9.0'
    implementation 'androidx.swiperefreshlayout:swiperefreshlayout:1.2.0'
    implementation 'androidx.preference:preference:1.2.1'
    implementation 'com.squareup.okhttp3:okhttp:5.3.2'
    implementation 'androidx.media3:media3-exoplayer:1.9.0'
    implementation 'androidx.media3:media3-ui:1.9.0'
    implementation 'com.arthenica:smart-exception-java:0.2.1'
    implementation 'com.squareup.retrofit2:retrofit:2.9.0'
    implementation 'com.squareup.retrofit2:converter-gson:2.9.0'
    implementation 'com.squareup.okhttp3:logging-interceptor:4.9.0'
    implementation 'com.squareup.okhttp3:okhttp-urlconnection:4.9.0'
    implementation 'com.google.android.gms:play-services-auth:20.7.0'
    implementation 'com.google.mlkit:segmentation-selfie:16.0.0-beta6'
"""


def once(text: str, old: str, new: str, label: str) -> str:
    if new in text:
        return text
    if text.count(old) != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {text.count(old)}")
    return text.replace(old, new, 1)


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit("usage: configure_native_editor_host.py ARTCRAFT_DIR ANDROID_DIR MODULES_DIR")
    artcraft, android_dir, modules = map(lambda value: Path(value).resolve(), sys.argv[1:])
    for name in ("am-editor.aar", "capcraft-editor.aar", "nv-editor.aar"):
        if not (modules / name).is_file():
            raise SystemExit(f"Native editor AAR missing: {modules / name}")

    gradle_dir = android_dir / "android"
    libs = gradle_dir / "libs"
    libs.mkdir(parents=True, exist_ok=True)
    for name in ("am-editor.aar", "capcraft-editor.aar", "nv-editor.aar"):
        shutil.copy2(modules / name, libs / name)
    nv_libs = modules / "nv-libs"
    if not nv_libs.is_dir():
        raise SystemExit("OpenEditz local FFmpeg/Rajawali/IndicatorSeekbar AARs are missing.")
    for item in nv_libs.glob("*.aar"):
        shutil.copy2(item, libs / item.name)

    settings_gradle = gradle_dir / "settings.gradle"
    settings_source = settings_gradle.read_text(encoding="utf-8")
    if "https://jitpack.io" not in settings_source:
        settings_source = settings_source.replace(
            "mavenCentral()",
            "mavenCentral()\n        maven { url 'https://jitpack.io' }",
        )
    settings_gradle.write_text(settings_source, encoding="utf-8")

    build_gradle = gradle_dir / "build.gradle"
    gradle = build_gradle.read_text(encoding="utf-8")
    if "Genuine upstream Android editors" not in gradle:
        anchor = "    implementation 'androidx.games:games-activity:4.4.0'\n"
        gradle = once(gradle, anchor, anchor + DEPENDENCIES, "host native editor dependencies")
    gradle = re.sub(r"(?m)^\s*compileSdk\s+\d+\s*$", "    compileSdk 37", gradle, count=1)
    gradle = re.sub(r"(?m)^\s*minSdk\s+\d+\s*$", "        minSdk 33", gradle, count=1)
    gradle = re.sub(r"(?m)^\s*targetSdk\s+\d+\s*$", "        targetSdk 37", gradle, count=1)
    if "pickFirsts" not in gradle:
        packaging_anchor = "    sourceSets {\n"
        packaging = """    packaging {
        jniLibs {
            pickFirsts += ['**/libc++_shared.so']
        }
    }

"""
        gradle = once(gradle, packaging_anchor, packaging + packaging_anchor, "shared C++ runtime packaging")
    build_gradle.write_text(gradle, encoding="utf-8")

    meta = tomllib.loads((android_dir / "Cargo.toml").read_text(encoding="utf-8"))
    package_name = meta["package"]["metadata"]["android"]["package"]
    java_package = Path(*package_name.split("."))
    java_dir = android_dir / "java" / java_package
    java_dir.mkdir(parents=True, exist_ok=True)
    application_class = java_dir / "NativeEditorsApplication.java"
    application_class.write_text(
        f"""package {package_name};

/**
 * CapCraft's genuine Application base is reused so its MainActivity can await the original
 * Rust engine. Do not initialize the engine while Ae itself starts: MainActivity accesses
 * the lazy engine property only when the user enters the CapCraft editor.
 */
public final class NativeEditorsApplication
        extends io.github.artcraftandroid.capcraft.CapCraftApplication {{
    @Override
    public void onCreate() {{
        // Intentionally defer CapCraftApplication.onCreate(), which eagerly touches its
        // engine property. The original CapCraft MainActivity awaits app.engine on entry.
    }}
}}
""",
        encoding="utf-8",
    )

    manifest_path = android_dir / "AndroidManifest.xml"
    manifest = manifest_path.read_text(encoding="utf-8")
    app = re.search(r"<application\b[^>]*>", manifest)
    if not app:
        raise SystemExit("Generated Ae AndroidManifest.xml has no application element.")
    application_tag = app.group(0)
    if "android:name=" in application_tag:
        application_tag = re.sub(r'\s+android:name="[^"]*"', "", application_tag)
    application_tag = application_tag[:-1] + f' android:name="{package_name}.NativeEditorsApplication">'
    manifest = manifest[:app.start()] + application_tag + manifest[app.end():]
    manifest_path.write_text(manifest, encoding="utf-8")

    # The generated NativeActivity stays Ae's host. The original editor Activities are
    # launched explicitly, so they keep their own home, project, timeline and renderer.
    activity_files = [
        path for path in (android_dir / "java").rglob("*.java")
        if "extends NativeActivity" in path.read_text(encoding="utf-8", errors="ignore")
    ]
    if len(activity_files) != 1:
        raise SystemExit(f"Expected one generated Ae NativeActivity, found {len(activity_files)}")
    activity_path = activity_files[0]
    source = activity_path.read_text(encoding="utf-8")
    class_match = re.search(r"public final class\s+(\w+)\s+extends NativeActivity\s*\{", source)
    if not class_match:
        raise SystemExit("Could not identify the generated Ae NativeActivity class.")
    class_name = class_match.group(1)
    field = "    private static volatile " + class_name + " nativeEditorHost;\n"
    if "nativeEditorHost" not in source:
        source = source[:class_match.end()] + "\n" + field + source[class_match.end():]

    on_create = re.search(r"protected void onCreate\(Bundle savedInstanceState\)\s*\{\s*super\.onCreate\(savedInstanceState\);", source)
    if not on_create:
        raise SystemExit("Could not identify the host Activity onCreate entry point.")
    if "nativeEditorHost = this;" not in source:
        at = on_create.end()
        source = source[:at] + "\n        nativeEditorHost = this;" + source[at:]

    on_destroy = re.search(r"protected void onDestroy\(\)\s*\{", source)
    if not on_destroy:
        raise SystemExit("Could not identify the host Activity onDestroy entry point.")
    if "if (nativeEditorHost == this) nativeEditorHost = null;" not in source:
        at = on_destroy.end()
        source = source[:at] + "\n        if (nativeEditorHost == this) nativeEditorHost = null;" + source[at:]

    method_marker = "public static boolean launchNativeEditor(String editorId)"
    method = r'''
    /** Launch a genuine upstream editor Activity in this same APK. */
    public static boolean launchNativeEditor(String editorId) {
        final __CLASS__ activity = nativeEditorHost;
        if (activity == null || activity.isFinishing()) return false;
        final String activityName;
        if ("am".equals(editorId)) {
            activityName = "app.absentmotion.MainActivity";
        } else if ("capcraft".equals(editorId)) {
            activityName = "io.github.artcraftandroid.capcraft.MainActivity";
        } else if ("nv".equals(editorId)) {
            activityName = "com.vanvatcorporation.doubleclips.activities.MainActivity";
        } else {
            return false;
        }
        activity.runOnUiThread(() -> {
            try {
                Intent intent = new Intent();
                intent.setClassName(activity, activityName);
                activity.startActivity(intent);
            } catch (Throwable error) {
                Log.e(TAG, "Could not launch native editor " + editorId, error);
                android.widget.Toast.makeText(activity,
                    "编辑器启动失败：" + error.getMessage(), android.widget.Toast.LENGTH_LONG).show();
            }
        });
        return true;
    }

'''.replace("__CLASS__", class_name)
    if method_marker not in source:
        anchor = "    @Override\n    public void onWindowFocusChanged(boolean hasFocus) {"
        source = once(source, anchor, method + anchor, "native editor Activity launcher")
    activity_path.write_text(source, encoding="utf-8")

    # Every AAR ships its upstream LICENSE/NOTICE or a link to the exact pinned source archive.
    assets = android_dir / "assets" / "native-editors"
    assets.mkdir(parents=True, exist_ok=True)
    notice = modules / "NOTICE.md"
    if not notice.is_file():
        raise SystemExit("Native editor license/notice bundle is missing.")
    shutil.copy2(notice, assets / "NOTICE.md")

    # Keep a local source copy of the exact Rust bridge in the APK source checkout.
    effectcraft = artcraft / "source/effectcraft"
    ui_lib = effectcraft / "crates/ui-egui/src/lib.rs"
    ui_source = ui_lib.read_text(encoding="utf-8")
    if "pub(crate) mod native_editors;" not in ui_source:
        ui_source = once(ui_source, "mod pointer_wrap;\n", "mod pointer_wrap;\npub(crate) mod native_editors;\n", "native editor Rust module registration")
        ui_lib.write_text(ui_source, encoding="utf-8")
    bridge = effectcraft / "crates/ui-egui/src/native_editors.rs"
    if not bridge.exists():
        bridge.write_text("""#[cfg(target_os = "android")]
pub(crate) fn launch(editor_id: &str) -> Result<(), String> {
    let vm = jni::vm::JavaVM::singleton().map_err(|error| error.to_string())?;
    let launched = vm.attach_current_thread(|env| -> jni::errors::Result<bool> {
        let activity = env.load_class(jni::jni_str!("com.artcraft.effectcraft.EffectCraftActivity"))?;
        let editor = env.new_string(editor_id)?;
        Ok(env.call_static_method(
            &activity,
            jni::jni_str!("launchNativeEditor"),
            jni::jni_sig!("(Ljava/lang/String;)Z"),
            &[jni::objects::JValue::Object(&editor)],
        )?.z()?)
    }).map_err(|error| error.to_string())?;
    if launched { Ok(()) } else { Err("Ae 主编辑器尚未就绪，无法启动原生编辑器。".into()) }
}

#[cfg(not(target_os = "android"))]
pub(crate) fn launch(_editor_id: &str) -> Result<(), String> {
    Err("原生 Android 编辑器只能从 Ae Android APK 启动。".into())
}
""", encoding="utf-8")
    print("Configured one Ae APK with independent AM, CapCraft and NV Activities, native render engines and license notices.")


if __name__ == "__main__":
    main()
