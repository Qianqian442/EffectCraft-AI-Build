#!/usr/bin/env python3
"""Turn the genuine CapCraft Android editor into an embeddable ARM64 Maven AAR."""
from __future__ import annotations
import re
import sys
from pathlib import Path

def once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count == 0 and new in source:
        return source
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)

def sub_once(source: str, pattern: str, replacement: str, label: str) -> str:
    result, count = re.subn(pattern, replacement, source, count=1, flags=re.S)
    if count == 0 and replacement and replacement in source:
        return source
    if count != 1:
        raise SystemExit(f"{label}: expected one block, found {count}")
    return result

def prepare_gradle(root: Path) -> None:
    catalog = root / "android/gradle/libs.versions.toml"
    source = catalog.read_text()
    source = once(
        source,
        """android-application = { id = "com.android.application", version.ref = "agp" }
""",
        """android-application = { id = "com.android.application", version.ref = "agp" }
android-library = { id = "com.android.library", version.ref = "agp" }
""",
        "Android library plugin catalog",
    )
    catalog.write_text(source)

    root_gradle = root / "android/build.gradle.kts"
    source = root_gradle.read_text()
    source = once(
        source,
        """    alias(libs.plugins.android.application) apply false
""",
        """    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.android.library) apply false
""",
        "root Android library plugin",
    )
    root_gradle.write_text(source)

    module = root / "android/app/build.gradle.kts"
    source = module.read_text()
    source = once(
        source,
        """plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}""",
        """plugins {
    alias(libs.plugins.android.library)
    alias(libs.plugins.kotlin.compose)
    id("maven-publish")
}""",
        "convert CapCraft application plugin to library",
    )
    source = re.sub(r"(?m)^val releaseKeystore: String?.*\n", "", source, count=1)
    source = re.sub(r"(?m)^val unsignedRelease: Boolean = .*\n", "", source, count=1)
    source = once(
        source,
        """        applicationId = "io.github.praveenkrishna16nsys.capcraftforge"
        minSdk = minApi
        targetSdk = 36
        versionCode = appVersionCode
        versionName = appVersion
""",
        """        minSdk = minApi
        buildConfigField("int", "VERSION_CODE", appVersionCode.toString())
        buildConfigField("String", "VERSION_NAME", "\\"$appVersion\\"")
        buildConfigField("String", "FLAVOR", "\\"\\"")
""",
        "convert application-only defaultConfig and preserve BuildConfig fields",
    )
    source = once(
        source,
        """    signingConfigs {
        if (releaseKeystore != null) {
            create("release") {
                storeFile = file(releaseKeystore)
                storePassword = providers.environmentVariable("CAPCRAFT_KEYSTORE_PASSWORD").orNull
                keyAlias = providers.environmentVariable("CAPCRAFT_KEY_ALIAS").orNull
                keyPassword = providers.environmentVariable("CAPCRAFT_KEY_PASSWORD").orNull
            }
        }
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
        }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = if (unsignedRelease) null else signingConfigs.findByName("release") ?: signingConfigs.getByName("debug")
            // reproducible builds: no record of the checkout in the APK
            vcsInfo { include = false }
        }
    }
""",
        "",
        "remove application signing and build types",
    )
    source = once(
        source,
        """    buildFeatures {
        compose = true
    }""",
        """    buildFeatures {
        compose = true
        buildConfig = true
    }""",
        "enable BuildConfig for the Android library",
    )
    source = sub_once(
        source,
        r"""
    // reproducible builds: no dependency metadata signing block.*?
    // the graphics are deflated already, and read from the middle of their file
""",
        """
    // the graphics are deflated already, and read from the middle of their file
""",
        "remove application-only dependency metadata",
    )
    if 'singleVariant("release")' not in source:
        source = once(
            source,
            """
androidComponents {
""",
            """
android {
    publishing { singleVariant("release") }
}

androidComponents {
""",
            "publish release library variant",
        )
    publication = """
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
"""
    if "AE_CAPCRAFT_EMBEDDED_AAR_V1" not in source:
        source = source.rstrip() + "\n" + publication
    module.write_text(source)

def prepare_manifest(root: Path) -> None:
    manifest = root / "android/app/src/main/AndroidManifest.xml"
    source = manifest.read_text()
    if "AE_CAPCRAFT_EMBEDDED_AAR_V1" in source:
        return
    source = re.sub(
        r'(?m)^[ \t]*<uses-permission android:name="android\.permission\.(?:CAMERA|RECORD_AUDIO|FOREGROUND_SERVICE_MICROPHONE)"[ \t]*/>[ \t]*\n',
        "",
        source,
    )
    source = source.replace('android:name=".CapCraftApplication"\n', "")
    source = sub_once(source, r"(?s)<application\s+.*?>", "<application>", "strip CapCraft Application attributes")
    source = sub_once(
        source,
        r"""(?s)\s*<intent-filter>\s*<action android:name="android\.intent\.action\.MAIN"\s*/>\s*<category android:name="android\.intent\.category\.LAUNCHER"\s*/>\s*</intent-filter>""",
        "",
        "remove CapCraft launcher entry",
    )
    source = sub_once(source, r"(?s)\s*<!-- the Home screen widget:.*?</receiver>", "", "remove standalone widget receiver")
    source = once(
        source,
        'android:authorities="${applicationId}.files"',
        'android:authorities="${applicationId}.capcraft.files"',
        "unique CapCraft FileProvider authority",
    )
    source = once(source, 'android:resource="@xml/file_paths"', 'android:resource="@xml/capcraft_file_paths"', "unique CapCraft FileProvider resource")
    source = once(source, 'android:foregroundServiceType="mediaProjection|microphone"', 'android:foregroundServiceType="mediaProjection"', "silent screen-record service type")
    if "android.permission.CAMERA" in source:
        raise SystemExit("CapCraft manifest still requests camera permission")
    if "android.permission.RECORD_AUDIO" in source or "FOREGROUND_SERVICE_MICROPHONE" in source:
        raise SystemExit("CapCraft manifest still requests microphone")
    source = source.replace("</manifest>", "    <!-- AE_CAPCRAFT_EMBEDDED_AAR_V1 -->\n</manifest>")
    manifest.write_text(source)

    paths = root / "android/app/src/main/res/xml"
    original = paths / "file_paths.xml"
    if not original.is_file():
        raise SystemExit("missing CapCraft FileProvider paths")
    path_xml = original.read_text()
    path_xml = once(path_xml, 'path="exports/"', 'path="capcraft/exports/"', "namespace CapCraft export directory")
    path_xml = once(path_xml, 'path="captures/"', 'path="capcraft/captures/"', "namespace CapCraft capture directory")
    (paths / "capcraft_file_paths.xml").write_text(path_xml)

def prepare_runtime(root: Path) -> None:
    java = root / "android/app/src/main/java/io/github/artcraftandroid/capcraft"
    (java / "CapCraftApplication.kt").write_text("""package io.github.artcraftandroid.capcraft

import android.content.ComponentCallbacks2
import android.content.Context
import android.content.res.Configuration
import android.system.Os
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
                        "${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL}\nThread: ${thread.name}\n\n" +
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
    source = activity.read_text()
    source = once(source, "        val app = application as CapCraftApplication\n", "        val engine = CapCraftRuntime.engine(applicationContext)\n", "use host Application")
    source = once(source, "LaunchedEffect(Unit) { ready = app.engine.await() }", "LaunchedEffect(Unit) { ready = engine.await() }", "await embedded engine")
    activity.write_text(source)

def prepare_isolated_storage(root: Path) -> None:
    """Keep all CapCraft app/cache housekeeping inside its embedded namespace."""
    java = root / "android/app/src/main/java/io/github/artcraftandroid/capcraft"
    home = java / "ui/home/HomeScreen.kt"
    source = home.read_text()
    old_cache = "context.cacheDir.listFiles().orEmpty()"
    new_cache = 'java.io.File(context.cacheDir, "capcraft").apply { mkdirs() }.listFiles().orEmpty()'
    if old_cache in source:
        if source.count(old_cache) != 2:
            raise SystemExit("Expected the two CapCraft cache accounting/deletion roots.")
        source = source.replace(old_cache, new_cache)
    elif source.count(new_cache) != 2:
        raise SystemExit("CapCraft cache accounting/deletion roots are not isolated.")
    old_projects = 'java.io.File(context.filesDir, "projects")'
    new_projects = 'java.io.File(java.io.File(context.filesDir, "capcraft").apply { mkdirs() }, "projects")'
    if old_projects in source:
        if source.count(old_projects) != 2:
            raise SystemExit("Expected the two CapCraft project cache roots.")
        source = source.replace(old_projects, new_projects)
    elif source.count(new_projects) != 2:
        raise SystemExit("CapCraft project cache roots are not isolated.")
    home.write_text(source)

    live_photo = java / "engine/LivePhoto.kt"
    source = live_photo.read_text()
    lines = source.splitlines(keepends=True)
    live_lines = [
        line for line in lines
        if "File(context.cacheDir," in line and "File(File(context.cacheDir," not in line and '"live-' in line and ".mp4" in line
    ]
    isolated_lines = [
        line for line in lines
        if 'File(File(context.cacheDir, "capcraft")' in line and '"live-' in line and ".mp4" in line
    ]
    if len(live_lines) == 1 and not isolated_lines:
        old_line = live_lines[0]
        new_line = old_line.replace(
            "File(context.cacheDir,",
            'File(File(context.cacheDir, "capcraft").apply { mkdirs() },',
            1,
        )
        source = source.replace(old_line, new_line, 1)
        live_photo.write_text(source)
    elif len(isolated_lines) == 1 and not live_lines:
        pass
    else:
        raise SystemExit(
            "Expected one CapCraft Live Photo cache path (unmodified or already isolated); "
            f"found {len(live_lines)} unmodified and {len(isolated_lines)} isolated."
        )
    if any("File(context.cacheDir," in line and "File(File(context.cacheDir," not in line and '"live-' in line for line in live_photo.read_text().splitlines()):
        raise SystemExit("CapCraft Live Photo still writes into the host cache root.")

    zip_file = java / "engine/ProjectZip.kt"
    source = zip_file.read_text()
    old_staging = 'File(context.cacheDir, "import-" + System.nanoTime())'
    new_staging = 'File(File(context.cacheDir, "capcraft").apply { mkdirs() }, "import-" + System.nanoTime())'
    source = once(source, old_staging, new_staging, "isolate CapCraft project import staging")
    zip_file.write_text(source)

    # Guard the embed boundary: no generic cache-clearing code may ever target
    # the host cache root or the host projects directory.
    home_check = home.read_text()
    for token in ('context.cacheDir.listFiles().orEmpty()', 'java.io.File(context.filesDir, "projects")'):
        if token in home_check:
            raise SystemExit(f"CapCraft Home still accesses host storage: {token}")
    if home_check.count('java.io.File(context.cacheDir, "capcraft")') != 2:
        raise SystemExit("CapCraft Home is not scoped to its private cache root.")
    if home_check.count(new_projects) != 2:
        raise SystemExit("CapCraft Home is not scoped to its private project root.")
    if old_staging in zip_file.read_text():
        raise SystemExit("CapCraft project import staging still uses the host cache root.")


def prepare_silent_recording(root: Path) -> None:
    java = root / "android/app/src/main/java/io/github/artcraftandroid/capcraft"
    home = java / "ui/home/HomeScreen.kt"
    source = home.read_text()
    source = once(source, 'homeContext.packageName + ".files"', 'homeContext.packageName + ".capcraft.files"', "camera FileProvider authority")
    source = once(source, 'File(homeContext.cacheDir, "captures")', 'File(homeContext.cacheDir, "capcraft/captures")', "isolated camera cache")
    source = once(
        source,
        "io.github.artcraftandroid.capcraft.engine.ScreenRecordService.start(homeContext, answer.resultCode, data, mic = true)",
        "io.github.artcraftandroid.capcraft.engine.ScreenRecordService.start(homeContext, answer.resultCode, data)",
        "silent screen recorder call",
    )
    source = once(
        source,
        """    // the microphone and the notification its Stop is on, asked for first; refused, it records without sound
    val recordAllowed = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { askScreen() }
    fun recordScreen() {
        val wanted = buildList {
            add(android.Manifest.permission.RECORD_AUDIO)
            if (android.os.Build.VERSION.SDK_INT >= 33) add(android.Manifest.permission.POST_NOTIFICATIONS)
        }.filter { androidx.core.content.ContextCompat.checkSelfPermission(homeContext, it) != android.content.pm.PackageManager.PERMISSION_GRANTED }
        if (wanted.isEmpty()) askScreen() else recordAllowed.launch(wanted.toTypedArray())
    }
""",
        """    // Android shows its own screen-capture consent UI; this editor never requests camera or microphone access.
    fun recordScreen() = askScreen()
""",
        "remove runtime microphone/notification permission prompts",
    )
    source = once(
        source,
        """            ToolsSheet("Audio tools", AUDIO_TOOLS, onClose = { audioTools = false }) { id ->
                audioTools = false
                shortcut(id, videoOnly = true)
            }""",
        """            ToolsSheet("Audio tools", AUDIO_TOOLS, onClose = { audioTools = false }) { id ->
                audioTools = false
                if (id == "record") {
                    message = "麦克风录音未启用"
                } else {
                    shortcut(id, videoOnly = true)
                }
            }""",
        "disable voice-over recorder",
    )
    home.write_text(source)

    service = java / "engine/ScreenRecordService.kt"
    source = service.read_text()
    source = source.replace("import android.Manifest\n", "").replace("import android.content.pm.PackageManager\n", "")
    source = once(
        source,
        """        val mic = intent.getBooleanExtra(MIC, false) &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
        val started = runCatching {
""",
        "        val started = runCatching {\n",
        "remove mic capture state",
    )
    source = once(
        source,
        """                var type = ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION
                if (mic && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) type = type or ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
                startForeground(ID, note, type)
""",
        """                startForeground(ID, note, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
""",
        "screen-record foreground type",
    )
    source = source.replace('File(File(cacheDir, "captures").apply { mkdirs() }', 'File(File(cacheDir, "capcraft/captures").apply { mkdirs() }')
    source = source.replace("            if (mic) r.setAudioSource(MediaRecorder.AudioSource.MIC)\n", "")
    source = source.replace(
        """            if (mic) {
                r.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
                r.setAudioEncodingBitRate(128_000)
                r.setAudioSamplingRate(44_100)
            }
""",
        "",
    )
    source = once(source, 'FileProvider.getUriForFile(this, "$packageName.files", recorded)', 'FileProvider.getUriForFile(this, "$packageName.capcraft.files", recorded)', "screen capture URI authority")
    source = source.replace('        private const val MIC = "mic"\n', "")
    source = once(source, "fun start(context: Context, code: Int, data: Intent, mic: Boolean) {", "fun start(context: Context, code: Int, data: Intent) {", "remove mic start argument")
    source = once(source, '.putExtra(CODE, code).putExtra(DATA, data).putExtra(MIC, mic)', '.putExtra(CODE, code).putExtra(DATA, data)', "remove mic intent extra")
    if "RECORD_AUDIO" in source or "MICROPHONE" in source or "mic = " in source:
        raise SystemExit("screen recorder still contains microphone code")
    service.write_text(source)

def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    for path in ("android/settings.gradle.kts", "android/app/build.gradle.kts", "android/app/src/main/AndroidManifest.xml", "src/lib.rs"):
        if not (root / path).is_file():
            raise SystemExit(f"not a CapCraft source checkout: {root}")
    prepare_gradle(root)
    prepare_manifest(root)
    prepare_runtime(root)
    prepare_isolated_storage(root)
    prepare_silent_recording(root)
    manifest = (root / "android/app/src/main/AndroidManifest.xml").read_text()
    home = (root / "android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/home/HomeScreen.kt").read_text()
    service = (root / "android/app/src/main/java/io/github/artcraftandroid/capcraft/engine/ScreenRecordService.kt").read_text()
    if "android.permission.CAMERA" in manifest:
        raise SystemExit("CapCraft manifest still requests camera permission")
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
