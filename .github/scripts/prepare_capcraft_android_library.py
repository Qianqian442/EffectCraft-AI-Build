#!/usr/bin/env python3
"""Turn the genuine CapCraft Android editor into an embeddable ARM64 Maven AAR."""
from __future__ import annotations
import re
import sys
from pathlib import Path

def once(s: str, old: str, new: str, label: str) -> str:
    n = s.count(old)
    if n == 0 and new in s: return s
    if n != 1: raise SystemExit(f"{label}: expected one anchor, found {n}")
    return s.replace(old, new, 1)

def sub_once(s: str, pattern: str, replacement: str, label: str) -> str:
    out, n = re.subn(pattern, replacement, s, count=1, flags=re.S)
    if n != 1: raise SystemExit(f"{label}: expected one block, found {n}")
    return out

def prepare_gradle(root: Path) -> None:
    catalog = root / "android/gradle/libs.versions.toml"
    s = catalog.read_text()
    s = once(s,
        'android-application = { id = "com.android.application", version.ref = "agp" }\n',
        'android-application = { id = "com.android.application", version.ref = "agp" }\n'
        'android-library = { id = "com.android.library", version.ref = "agp" }\n',
        "Android library plugin catalog")
    catalog.write_text(s)

    root_gradle = root / "android/build.gradle.kts"
    s = root_gradle.read_text()
    s = once(s,
        '    alias(libs.plugins.android.application) apply false\n',
        '    alias(libs.plugins.android.application) apply false\n'
        '    alias(libs.plugins.android.library) apply false\n',
        "root Android library plugin")
    root_gradle.write_text(s)

    module = root / "android/app/build.gradle.kts"
    s = module.read_text()
    s = once(s,
        'plugins {\n    alias(libs.plugins.android.application)\n    alias(libs.plugins.kotlin.compose)\n}',
        'plugins {\n    alias(libs.plugins.android.library)\n'
        '    alias(libs.plugins.kotlin.compose)\n    id("maven-publish")\n}',
        "convert CapCraft application plugin to library")
    s = re.sub(r'(?m)^val releaseKeystore: String\?.*\n', "", s, count=1)
    s = re.sub(r'(?m)^val unsignedRelease: Boolean = .*\n', "", s, count=1)
    s = once(s,
        '        // the code keeps the original\\'s package; the app is its own, so both can be installed\n'
        '        applicationId = "io.github.praveenkrishna16nsys.capcraftforge"\n'
        '        minSdk = minApi\n'
        '        targetSdk = 36\n'
        '        versionCode = appVersionCode\n'
        '        versionName = appVersion\n',
        '        minSdk = minApi\n',
        "remove application-only SDK and package fields")
    s = sub_once(s,
        r'\n    signingConfigs \{.*?\n    \}\n\n    buildTypes \{.*?\n    \}\n',
        "\n", "remove application signing/build types")
    s = sub_once(s,
        r'\n    // reproducible builds: no dependency metadata signing block.*?\n    // the graphics are deflated already, and read from the middle of their file\n',
        '\n    // the graphics are deflated already, and read from the middle of their file\n',
        "remove application-only dependency metadata")
    s = once(s, "\nandroidComponents {\n",
        '\nandroid {\n    publishing { singleVariant("release") }\n}\n\nandroidComponents {\n',
        "publish release library variant")
    publication = '''
// AE_CAPCRAFT_EMBEDDED_AAR_V1
afterEvaluate {
    publishing {
        publications {
            create<org.gradle.api.publish.maven.MavenPublication>("release") {
                from(components["release"])
                groupId = "io.github.artcraftandroid"
                artifactId = "capcraft-android"
                version = "0.0.10"
            }
        }
        repositories { mavenLocal() }
    }
}
'''
    if "AE_CAPCRAFT_EMBEDDED_AAR_V1" not in s: s = s.rstrip() + "\n" + publication
    module.write_text(s)

def prepare_manifest(root: Path) -> None:
    manifest = root / "android/app/src/main/AndroidManifest.xml"
    s = manifest.read_text()
    if "AE_CAPCRAFT_EMBEDDED_AAR_V1" in s: return
    s = re.sub(r'(?m)^\s*<uses-permission android:name="android\.permission\.(?:RECORD_AUDIO|FOREGROUND_SERVICE_MICROPHONE)"\s*/>\s*\n', "", s)
    s = s.replace('android:name=".CapCraftApplication"\n', "")
    s = sub_once(s, r'(?s)<application\s+.*?>', "<application>", "strip CapCraft Application attributes")
    s = sub_once(s,
        r'(?s)\s*<intent-filter>\s*<action android:name="android\.intent\.action\.MAIN"\s*/>\s*'
        r'<category android:name="android\.intent\.category\.LAUNCHER"\s*/>\s*</intent-filter>',
        "", "remove CapCraft launcher entry")
    s = sub_once(s, r'(?s)\s*<!-- the Home screen widget:.*?</receiver>', "", "remove standalone widget receiver")
    s = once(s, 'android:authorities="${applicationId}.files"',
        'android:authorities="${applicationId}.capcraft.files"', "unique CapCraft FileProvider authority")
    s = once(s, 'android:resource="@xml/file_paths"',
        'android:resource="@xml/capcraft_file_paths"', "unique CapCraft FileProvider resource")
    s = once(s, 'android:foregroundServiceType="mediaProjection|microphone"',
        'android:foregroundServiceType="mediaProjection"', "silent screen-record service type")
    if "android.permission.RECORD_AUDIO" in s or "FOREGROUND_SERVICE_MICROPHONE" in s:
        raise SystemExit("CapCraft manifest still requests microphone")
    s = s.replace("</manifest>", "    <!-- AE_CAPCRAFT_EMBEDDED_AAR_V1 -->\n</manifest>")
    manifest.write_text(s)
    paths = root / "android/app/src/main/res/xml"
    src = paths / "file_paths.xml"
    if not src.is_file(): raise SystemExit("missing CapCraft FileProvider paths")
    p = src.read_text()
    p = once(p, 'path="exports/"', 'path="capcraft/exports/"', "namespace CapCraft export directory")
    p = once(p, 'path="captures/"', 'path="capcraft/captures/"', "namespace CapCraft capture directory")
    (paths / "capcraft_file_paths.xml").write_text(p)

def prepare_runtime(root: Path) -> None:
    java = root / "android/app/src/main/java/io/github/artcraftandroid/capcraft"
    (java / "CapCraftApplication.kt").write_text("""package io.github.artcraftandroid.capcraft

import android.content.ComponentCallbacks2
import android.content.Context
import android.content.res.Configuration
import android.os.Os
import io.github.artcraftandroid.capcraft.core.init
import io.github.artcraftandroid.capcraft.core.trimMemory
import java.io.File
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.launch

/** Ae owns Application; CapCraft owns only its isolated storage and native engine lifecycle. */
object CapCraftRuntime {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    @Volatile private var engineLoaded = false
    private var task: Deferred<Result<Unit>>? = null

    @Synchronized
    fun engine(context: Context): Deferred<Result<Unit>> {
        task?.let { return it }
        val app = context.applicationContext
        val files = File(app.filesDir, "capcraft").apply { mkdirs() }
        val cache = File(app.cacheDir, "capcraft").apply { mkdirs() }
        File(cache, "exports").mkdirs()
        CrashReport.install(app)
        val work = scope.async {
            runCatching {
                Os.setenv("TMPDIR", cache.absolutePath, true)
                Os.setenv("HOME", files.absolutePath, true)
                init(files.absolutePath, cache.absolutePath)
                NativeContext.start(app)
                engineLoaded = true
            }
        }
        task = work
        app.registerComponentCallbacks(object : ComponentCallbacks2 {
            override fun onConfigurationChanged(newConfig: Configuration) = Unit
            override fun onLowMemory() = trim()
            override fun onTrimMemory(level: Int) {
                if (level >= ComponentCallbacks2.TRIM_MEMORY_UI_HIDDEN) trim()
            }
            private fun trim() {
                if (engineLoaded) scope.launch { runCatching { trimMemory() } }
            }
        })
        return work
    }
}

object CrashReport {
    private const val FILE = "last-crash.txt"
    private fun file(context: Context) =
        File(File(context.filesDir, "capcraft").apply { mkdirs() }, FILE)

    fun install(context: Context) {
        val previous = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, error ->
            runCatching {
                val version = runCatching {
                    context.packageManager.getPackageInfo(context.packageName, 0).versionName
                }.getOrNull()
                file(context).writeText(
                    "CapCraft $version · Android ${android.os.Build.VERSION.RELEASE} (API ${android.os.Build.VERSION.SDK_INT}) · " +
                        "${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL}\\nThread: ${thread.name}\\n\\n" +
                        error.stackTraceToString(),
                )
            }
            previous?.uncaughtException(thread, error)
        }
    }

    fun pending(context: Context): String? = runCatching { file(context).takeIf { it.exists() }?.readText() }.getOrNull()
    fun dismiss(context: Context) { runCatching { file(context).delete() } }
}
""", encoding="utf-8")
    activity = java / "MainActivity.kt"
    s = activity.read_text()
    s = once(s, "        val app = application as CapCraftApplication\n",
        "        val engine = CapCraftRuntime.engine(applicationContext)\n", "use host Application")
    s = once(s, "LaunchedEffect(Unit) { ready = app.engine.await() }",
        "LaunchedEffect(Unit) { ready = engine.await() }", "await embedded engine")
    activity.write_text(s)

def prepare_silent_recording(root: Path) -> None:
    java = root / "android/app/src/main/java/io/github/artcraftandroid/capcraft"
    home = java / "ui/home/HomeScreen.kt"
    s = home.read_text()
    s = once(s, 'homeContext.packageName + ".files"',
        'homeContext.packageName + ".capcraft.files"', "camera FileProvider authority")
    s = once(s, 'File(homeContext.cacheDir, "captures")',
        'File(homeContext.cacheDir, "capcraft/captures")', "isolated camera cache")
    s = once(s,
        "io.github.artcraftandroid.capcraft.engine.ScreenRecordService.start(homeContext, answer.resultCode, data, mic = true)",
        "io.github.artcraftandroid.capcraft.engine.ScreenRecordService.start(homeContext, answer.resultCode, data)",
        "silent screen recorder call")
    s = once(s,
'''    // the microphone and the notification its Stop is on, asked for first; refused, it records without sound
    val recordAllowed = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { askScreen() }
    fun recordScreen() {
        val wanted = buildList {
            add(android.Manifest.permission.RECORD_AUDIO)
            if (android.os.Build.VERSION.SDK_INT >= 33) add(android.Manifest.permission.POST_NOTIFICATIONS)
        }.filter { androidx.core.content.ContextCompat.checkSelfPermission(homeContext, it) != android.content.pm.PackageManager.PERMISSION_GRANTED }
        if (wanted.isEmpty()) askScreen() else recordAllowed.launch(wanted.toTypedArray())
    }
''',
'''    // Android shows its own screen-capture consent UI; the embedded editor never requests camera or microphone access.
    fun recordScreen() = askScreen()
''', "remove runtime microphone/notification permission prompts")
    s = once(s,
'''            ToolsSheet("Audio tools", AUDIO_TOOLS, onClose = { audioTools = false }) { id ->
                audioTools = false
                shortcut(id, videoOnly = true)
            }''',
'''            ToolsSheet("Audio tools", AUDIO_TOOLS, onClose = { audioTools = false }) { id ->
                audioTools = false
                if (id == "record") {
                    message = "麦克风录音未启用"
                } else {
                    shortcut(id, videoOnly = true)
                }
            }''', "disable voice-over recorder")
    home.write_text(s)

    service = java / "engine/ScreenRecordService.kt"
    s = service.read_text()
    s = s.replace("import android.Manifest\n", "").replace("import android.content.pm.PackageManager\n", "")
    s = once(s,
'''        val mic = intent.getBooleanExtra(MIC, false) &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
        val started = runCatching {
''', "        val started = runCatching {\n", "remove mic capture state")
    s = once(s,
'''                var type = ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION
                if (mic && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) type = type or ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
                startForeground(ID, note, type)
''',
'''                startForeground(ID, note, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
''', "screen-record foreground type")
    s = s.replace('File(File(cacheDir, "captures").apply { mkdirs() }',
                  'File(File(cacheDir, "capcraft/captures").apply { mkdirs() }')
    s = s.replace("            if (mic) r.setAudioSource(MediaRecorder.AudioSource.MIC)\n", "")
    s = s.replace('''            if (mic) {
                r.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
                r.setAudioEncodingBitRate(128_000)
                r.setAudioSamplingRate(44_100)
            }
''', "")
    s = once(s, 'FileProvider.getUriForFile(this, "$packageName.files", recorded)',
        'FileProvider.getUriForFile(this, "$packageName.capcraft.files", recorded)', "screen capture URI authority")
    s = s.replace('        private const val MIC = "mic"\n', "")
    s = once(s, "fun start(context: Context, code: Int, data: Intent, mic: Boolean) {",
        "fun start(context: Context, code: Int, data: Intent) {", "remove mic start argument")
    s = once(s, '.putExtra(CODE, code).putExtra(DATA, data).putExtra(MIC, mic)',
        '.putExtra(CODE, code).putExtra(DATA, data)', "remove mic intent extra")
    if "RECORD_AUDIO" in s or "MICROPHONE" in s or "mic = " in s:
        raise SystemExit("screen recorder still contains microphone code")
    service.write_text(s)

def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    for p in ("android/settings.gradle.kts", "android/app/build.gradle.kts",
              "android/app/src/main/AndroidManifest.xml", "src/lib.rs"):
        if not (root / p).is_file(): raise SystemExit(f"not a CapCraft source checkout: {root}")
    prepare_gradle(root)
    prepare_manifest(root)
    prepare_runtime(root)
    prepare_silent_recording(root)
    manifest = (root / "android/app/src/main/AndroidManifest.xml").read_text()
    home = (root / "android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/home/HomeScreen.kt").read_text()
    service = (root / "android/app/src/main/java/io/github/artcraftandroid/capcraft/engine/ScreenRecordService.kt").read_text()
    if "android.permission.RECORD_AUDIO" in manifest or "FOREGROUND_SERVICE_MICROPHONE" in manifest:
        raise SystemExit("CapCraft manifest still requests microphone permission")
    if "RECORD_AUDIO" in home or "RequestMultiplePermissions()" in home:
        raise SystemExit("CapCraft home still requests runtime permissions")
    if "RECORD_AUDIO" in service or "MICROPHONE" in service:
        raise SystemExit("CapCraft screen recording still contains microphone capture")
    if 'android:name=".CapCraftApplication"' in manifest or "android.intent.action.MAIN" in manifest:
        raise SystemExit("CapCraft AAR still owns the Application or launcher")
    print("Prepared real CapCraft Android sources as an embeddable ARM64 library.")
    print("Engine files/cache are isolated under capcraft; no camera or microphone permission is requested.")
    print("Screen recording remains silent; voice-over recording is disabled.")

if __name__ == "__main__":
    main()
