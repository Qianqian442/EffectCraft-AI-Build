#!/usr/bin/env python3
"""Prepare pinned AbsentMotion 5.5.4 as an Ae-embedded native layout."""
from __future__ import annotations

import os
import re
from pathlib import Path

PIN = "5eac10104630ba40706b825e6ff6878e0e804a61"
MARKER = "AE_AM_AE_HOST_MODE_V1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new and new in source and old not in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source match, found {count}")
    return source.replace(old, new, 1)


def patch_home_and_brand(root: Path) -> None:
    home = root / "shared/kotlin/app/absentmotion/ui/home/HomeScreen.kt"
    source = home.read_text(encoding="utf-8")
    if MARKER not in source:
        source = replace_once(
            source,
            'Text("Ae×am", color = Am.Navy, fontSize = 22.sp, fontWeight = FontWeight.Medium)',
            'Text("am布局", color = Am.Navy, fontSize = 22.sp, fontWeight = FontWeight.Medium) // ' + MARKER,
            "rename native AM home to am布局",
        )
        home.write_text(source, encoding="utf-8")
    if "Text(\"am布局\"" not in home.read_text(encoding="utf-8"):
        raise SystemExit("Native AM home title is not am布局.")

    settings = root / "shared/kotlin/app/absentmotion/ui/home/SettingsPage.kt"
    source = settings.read_text(encoding="utf-8")
    if MARKER not in source:
        source = replace_once(
            source,
            'Text("AbsentMotion", color = Am.HomeInk, fontSize = 19.sp, fontWeight = FontWeight.SemiBold)',
            'Text("am布局", color = Am.HomeInk, fontSize = 19.sp, fontWeight = FontWeight.SemiBold) // ' + MARKER,
            "rename native AM settings identity",
        )
        old = '''        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            CardButton(stringResource(R.string.update_check_now), Modifier.weight(1f), primary = true, busy = Updates.checking) { Updates.check(context, settings, manual = true) }
            if (notes) CardButton(stringResource(R.string.settings_whats_new), Modifier.weight(1f), primary = false, onClick = onWhatsNew)
        }'''
        new = '''        // ''' + MARKER + ''': Ae owns application updates; keep only local release notes.
        if (notes) Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            CardButton(stringResource(R.string.settings_whats_new), Modifier.fillMaxWidth(), primary = false, onClick = onWhatsNew)
        }'''
        source = replace_once(source, old, new, "remove duplicate AM APK update button")
        old_advanced = '''                        SettingsSection.Advanced -> {
                            SwitchRow(stringResource(R.string.update_check_on_open), settings.autoUpdateCheck, enabled = true) { settings.chooseUpdates(it) }
                            Divider(10.dp)
                            PlaybackAdvancedRows(settings)
                            DemoModeRow(settings, onDemoMode)
                            AiGpuRow()
                        }'''
        new_advanced = '''                        SettingsSection.Advanced -> {
                            // ''' + MARKER + ''': update policy is controlled by Ae.
                            PlaybackAdvancedRows(settings)
                            DemoModeRow(settings, onDemoMode)
                            AiGpuRow()
                        }'''
        source = replace_once(source, old_advanced, new_advanced, "remove duplicate AM automatic update setting")
        settings.write_text(source, encoding="utf-8")
    check = settings.read_text(encoding="utf-8")
    if 'Text("AbsentMotion"' in check or "Updates.check(context" in check or "settings.autoUpdateCheck" in check:
        raise SystemExit("The AM SettingsPage still exposes the independent application updater.")

    drawer = root / "shared/kotlin/app/absentmotion/ui/home/SettingsDrawer.kt"
    source = drawer.read_text(encoding="utf-8")
    if MARKER not in source:
        old = '''internal fun UpdateSettings(settings: AppSettings) {
    val context = LocalContext.current
    SwitchRow(stringResource(R.string.update_check_on_open), settings.autoUpdateCheck, enabled = true) { settings.chooseUpdates(it) }
    Divider(10.dp)
    ActionRow(stringResource(R.string.update_check_now), busy = Updates.checking) { Updates.check(context, settings, manual = true) }
    val version = app.absentmotion.platform.appVersion().trim()
    if (version.isNotEmpty()) {
        val spoken = stringResource(R.string.about_version, version)
        Text(
            "V $version", Modifier.fillMaxWidth().padding(start = 15.dp, end = 15.dp, bottom = 8.dp).semantics { contentDescription = spoken },
            color = Am.HomeMid, fontSize = if (DESK) 13.sp else 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
        )
    }
}'''
        new = '''// ''' + MARKER + ''': embedded AM does not own application update delivery.
internal fun UpdateSettings(settings: AppSettings) {
    val version = app.absentmotion.platform.appVersion().trim()
    if (version.isNotEmpty()) {
        val spoken = stringResource(R.string.about_version, version)
        Text(
            "V $version", Modifier.fillMaxWidth().padding(start = 15.dp, end = 15.dp, bottom = 8.dp).semantics { contentDescription = spoken },
            color = Am.HomeMid, fontSize = if (DESK) 13.sp else 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
        )
    }
}'''
        source = replace_once(source, old, new, "remove update controls from embedded AM drawer")
        drawer.write_text(source, encoding="utf-8")


def patch_update_runtime(root: Path) -> None:
    activity = root / "android/src/main/kotlin/app/absentmotion/MainActivity.kt"
    source = activity.read_text(encoding="utf-8")
    if MARKER not in source:
        for line in (
            "import app.absentmotion.ui.home.UpdateAskDialog\n",
            "import app.absentmotion.ui.home.UpdateDialog\n",
            "import app.absentmotion.ui.home.UpdateService\n",
        ):
            source = replace_once(source, line, "", f"remove embedded AM updater import: {line.strip()}")
        source = replace_once(
            source,
            "        Updater.calm = ::updateCalm\n        Updater.atLaunch(applicationContext, open = intent.action == UpdateService.OpenUpdate)\n",
            "        // " + MARKER + ": Ae owns application update delivery.\n",
            "disable AM updater launch/resume restoration",
        )
        source = replace_once(
            source,
            "                    LaunchedEffect(settings.autoUpdateCheck) { if (settings.autoUpdateCheck) Updates.atStart(applicationContext, settings) }\n",
            "                    // " + MARKER + ": no independent AM update polling.\n",
            "disable AM startup update polling",
        )
        source = replace_once(
            source,
            "                if (Updater.fromNotification && !Updater.hidden && Updater.busy) UpdateDialog()\n                else if (problemShown) Unit",
            "                if (problemShown) Unit",
            "remove AM update notification dialog entry point",
        )
        source = replace_once(
            source,
            "                    } else if (settings.updatesAsked) { UpdateDialog(); app.absentmotion.ui.home.PackUpdateAlert(settings) { engine } } else UpdateAskDialog(settings)\n",
            "                    }\n                    // " + MARKER + ": Ae owns application and effect-pack updates.\n",
            "remove duplicate AM app/effect-pack update prompts",
        )
        source = replace_once(
            source,
            "    private fun updateCalm() = updateVisible() && editor == null && !closingEditor && !opening && !openingProject &&\n"
            "        editingTemplate == null && exportingFromList == null && app.absentmotion.ui.export.PresetSharing.preset == null && firstRun == null && recovered == null && crashed == null && !problemShown && whatsNew == null &&\n"
            "        settings.updatesAsked && !app.absentmotion.export.ExportRun.running\n\n"
            "    private fun updateVisible() = lifecycle.currentState.isAtLeast(androidx.lifecycle.Lifecycle.State.RESUMED)\n\n",
            "",
            "remove unused AM updater foreground policy",
        )
        source = replace_once(
            source,
            "        if (intent.action == UpdateService.OpenUpdate) Updater.atLaunch(applicationContext, open = true)\n",
            "",
            "remove notification-driven AM update resume",
        )
        source = replace_once(
            source,
            "        Updater.resumed(this)\n        androidx.core.app.NotificationManagerCompat.from(this).cancel(app.absentmotion.ui.home.UPDATED_NOTIFICATION_ID)\n",
            "",
            "remove AM update installer resume",
        )
        source = source.replace(
            "import app.absentmotion.ui.home.Updater\n",
            "import app.absentmotion.ui.home.Updater\n",
            1,
        )
        activity.write_text(source, encoding="utf-8")

    # The connectivity helper remains in use by the native font fetch path. Only
    # disable release polling, stale-release hints, and app-update UI actions.
    update = root / "shared/kotlin/app/absentmotion/ui/home/UpdateCheck.kt"
    source = update.read_text(encoding="utf-8")
    if MARKER not in source:
        source = replace_once(
            source,
            "    fun atStart(context: Context, settings: AppSettings) {\n"
            "        if (checkedAtStart) return\n"
            "        checkedAtStart = true\n"
            "        check(context, settings, manual = false)\n"
            "    }",
            "    // " + MARKER + ": no standalone AM release polling in the Ae host.\n"
            "    @Suppress(\"UNUSED_PARAMETER\")\n"
            "    fun atStart(context: Context, settings: AppSettings) { checkedAtStart = true }",
            "disable AM automatic release polling",
        )
        source = replace_once(
            source,
            "    fun check(context: Context, settings: AppSettings, manual: Boolean) {\n"
            "        if (manual && Updater.reveal()) return\n"
            "        if (manual && checking) return\n"
            "        if (manual) checking = true\n"
            "        val current = installed(context)\n"
            "        val from = source\n"
            "        val app = context.applicationContext\n"
            "        scope.launch {\n"
            "            val (release, inApp) = withContext(Dispatchers.IO) {\n"
            "                val release = try {\n"
            "                    fetchLatest(from, quiet = !manual, cache = java.io.File(app.cacheDir, \"http\"))\n"
            "                } catch (e: Exception) {\n"
            "                    Log.i(\"AMUpdate\", \"update check failed: $e\")\n"
            "                    null\n"
            "                }\n"
            "                release to (release?.apk == null || Updater.inApp(app, from))\n"
            "            }\n"
            "            release?.let { settings.rememberNewest(it.version, it.link) }\n"
            "            val result = offerFor(answerFor(release, current), inApp)\n"
            "            if (manual) checking = false\n"
            "            if (manual || (result is UpdateAnswer.Available && !quiet)) answer = result\n"
            "        }\n"
            "    }",
            "    // " + MARKER + ": disabled; Ae owns application release delivery.\n"
            "    @Suppress(\"UNUSED_PARAMETER\")\n"
            "    fun check(context: Context, settings: AppSettings, manual: Boolean) { checking = false; answer = null }",
            "disable manual and automatic AM release checks",
        )
        source = replace_once(
            source,
            "internal fun outdatedNow(settings: AppSettings): Outdated? {\n"
            "    val context = LocalContext.current\n"
            "    return outdatedHint(settings.autoUpdateCheck, Updates.installed(context), settings.newestVersion, settings.newestLink)\n"
            "}",
            "// " + MARKER + ": release notices are managed by Ae.\n"
            "@Composable\n"
            "@Suppress(\"UNUSED_PARAMETER\")\n"
            "internal fun outdatedNow(settings: AppSettings): Outdated? = null",
            "disable cached AM update hints",
        )
        source = replace_once(
            source,
            "internal fun OutdatedHint(outdated: Outdated?, modifier: Modifier = Modifier) {\n"
            "    outdated ?: return\n"
            "    val links = LocalUriHandler.current\n"
            "    Column(modifier.fillMaxWidth()) {\n"
            "        Text(stringResource(R.string.update_outdated, outdated.installed, outdated.newest), color = Am.Navy)\n"
            "        DialogPill(stringResource(R.string.update_download), Modifier.align(Alignment.End).padding(top = 8.dp), primary = false) { runCatching { links.openUri(outdated.link) } }\n"
            "    }\n"
            "}",
            "@Composable\n"
            "@Suppress(\"UNUSED_PARAMETER\")\n"
            "internal fun OutdatedHint(outdated: Outdated?, modifier: Modifier = Modifier) = Unit // " + MARKER,
            "disable standalone AM update link hint",
        )
        source = replace_once(
            source,
            "internal fun UpdateAskDialog(settings: AppSettings) {",
            "// " + MARKER + ": Ae owns update preference prompts.\n"
            "@Composable\n"
            "@Suppress(\"UNUSED_PARAMETER\")\n"
            "internal fun UpdateAskDialog(settings: AppSettings) { return }\n\n"
            "/*",
            "disable standalone AM update preference dialog",
        )
        # The previous function body remains inside a closed comment until the
        # next composable so no external update prompt can be rendered.
        end = source.find("\n@Composable\ninternal fun WideUpdateCard")
        start = source.find("/*", source.find("internal fun UpdateAskDialog"))
        if end < 0 or start < 0:
            raise SystemExit("Could not close the disabled AM update preference dialog block.")
        source = source[:end] + "\n*/\n" + source[end:]
        update.write_text(source, encoding="utf-8")

    manifest = root / "android/src/main/AndroidManifest.xml"
    source = manifest.read_text(encoding="utf-8")
    if MARKER not in source:
        for line in (
            '    <uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />\n',
            '    <uses-permission android:name="android.permission.UPDATE_PACKAGES_WITHOUT_USER_ACTION" />\n',
        ):
            source = replace_once(source, line, "", f"remove AM APK installer permission {line.strip()}")
        source = replace_once(
            source,
            '''        <receiver
            android:name=".ui.home.UpdateReceiver"
            android:exported="false" />

        <receiver
            android:name=".ui.home.UpdatedReceiver"
            android:exported="false">
            <intent-filter>
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
            </intent-filter>
        </receiver>

''',
            "",
            "remove standalone AM update receivers",
        )
        source = replace_once(
            source,
            '''        <service
            android:name=".ui.home.UpdateService"
            android:exported="false"
            android:foregroundServiceType="dataSync" />
''',
            "",
            "remove standalone AM update download service",
        )
        source = source.replace("</manifest>", "    <!-- " + MARKER + " -->\n</manifest>")
        manifest.write_text(source, encoding="utf-8")

    # Keep connectivity checking for font downloads, but make all release UI
    # and entry points unreachable in the embedded layout.
    activity_text = activity.read_text(encoding="utf-8")
    if "Updater.online(this@MainActivity)" not in activity_text:
        raise SystemExit("The native font-download connectivity helper was unexpectedly removed.")
    if "Updater.atLaunch(" in activity_text or "Updater.resumed(" in activity_text or "Updates.atStart(" in activity_text:
        raise SystemExit("Standalone AM updater lifecycle hook remains in MainActivity.")
    if "PackUpdateAlert(settings)" in activity_text or "UpdateAskDialog(settings)" in activity_text:
        raise SystemExit("Standalone AM app/effect-pack updater prompt remains in MainActivity.")
    manifest_text = manifest.read_text(encoding="utf-8")
    for token in ("REQUEST_INSTALL_PACKAGES", "UPDATE_PACKAGES_WITHOUT_USER_ACTION", ".ui.home.UpdateReceiver", ".ui.home.UpdatedReceiver", ".ui.home.UpdateService"):
        if token in manifest_text:
            raise SystemExit(f"Standalone AM updater manifest entry remains: {token}")
    print("Configured AM as an embedded Ae layout: no duplicate app updater or community pack auto-update prompt.")


def main() -> None:
    raw = os.environ.get("ABSENTMOTION_DIR")
    if not raw:
        raise SystemExit("ABSENTMOTION_DIR must point to the pinned AbsentMotion checkout.")
    root = Path(raw).resolve()
    if not (root / "LICENSE").is_file() or not (root / "android/src/main/AndroidManifest.xml").is_file():
        raise SystemExit("AbsentMotion checkout is incomplete or missing its license/manifest.")
    patch_home_and_brand(root)
    patch_update_runtime(root)


if __name__ == "__main__":
    main()
