#!/usr/bin/env python3
"""Disable update-check and public-server navigation surfaces in AM Android UI.

Local editor, project import/export, local help and bundled open-source licences
remain. No app update polling, update prompts, report/Discord links or website
links are shown from the Android AM shell.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
import xml.etree.ElementTree as ET

MARKER = "AE_AM_OFFLINE_EXTERNAL_UI_CLEANUP_V1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new and new in source and old not in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source match, found {count}")
    return source.replace(old, new, 1)


def patch_update_check(root: Path) -> None:
    path = root / "shared/kotlin/app/absentmotion/ui/home/UpdateCheck.kt"
    s = path.read_text(encoding="utf-8")
    if MARKER in s:
        return
    start = s.index("internal object Updates {")
    end = s.index("\n}\n", start) + 3
    block = s[start:end]
    replacement = """// """ + MARKER + """: Android AM update network requests are disabled in Ae layout.
internal object Updates {
    var checking by globalState { mutableStateOf(false) }
        private set
    var answer by globalState { mutableStateOf<UpdateAnswer?>(null) }
    var installedOverride: String? = null
    var source: UpdateSource = GitHubSource

    fun installed(context: Context): String = installedOverride ?: versionName(context)

    fun atStart(context: Context, settings: AppSettings) {
        answer = null
        checking = false
    }

    fun hush() {
        answer = null
        checking = false
    }

    fun check(context: Context, settings: AppSettings, manual: Boolean) {
        // Intentionally offline: no release endpoint, update manifest or download URL is contacted.
        answer = null
        checking = false
    }
}
"""
    s = s[:start] + replacement + s[end:]
    s = replace_once(
        s,
        """internal fun outdatedHint(allowed: Boolean, installed: String, newest: String?, link: String?): Outdated? {
    if (!allowed || newest == null || link == null || !link.startsWith("$HOME_PAGE/", ignoreCase = true)) return null
    return if (isNewer(newest, installed) == true) Outdated(installed, newest, link) else null
}""",
        """internal fun outdatedHint(allowed: Boolean, installed: String, newest: String?, link: String?): Outdated? = null""",
        "disable outdated-release download prompt",
    )
    s = s.replace(
        "return outdatedHint(settings.autoUpdateCheck, Updates.installed(context), settings.newestVersion, settings.newestLink)",
        "return null",
    )
    path.write_text(s, encoding="utf-8")
    print("AM Android update checks and external release prompts disabled.")


def patch_settings_drawer(root: Path) -> None:
    path = root / "shared/kotlin/app/absentmotion/ui/home/SettingsDrawer.kt"
    s = path.read_text(encoding="utf-8")
    s = replace_once(
        s,
        'internal val QuickDefault = listOf("app", "advanced", "theme", "language", "help", "tutorial", "about", "report", "discord", "crash")',
        'internal val QuickDefault = listOf("app", "advanced", "theme", "language", "help", "tutorial", "about", "crash")',
        "remove report and Discord quick links",
    )
    old_app = """@Composable
private fun AppCard(settings: AppSettings, onWhatsNew: () -> Unit) {
    val context = LocalContext.current
    val version = app.absentmotion.platform.appVersion().trim()
    val notes = remember { WhatsNewNotes.currentName(context) != null }
    Column(Modifier.padding(horizontal = 6.dp).fillMaxWidth().clip(PanelShape).background(PanelColor).padding(start = 12.dp, end = 10.dp, top = 10.dp, bottom = 12.dp)) {
        Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            Column(Modifier.widthIn(max = 140.dp).padding(end = 8.dp)) {
                Text("AbsentMotion", color = Am.HomeInk, fontSize = 15.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                if (version.isNotEmpty()) Text(stringResource(R.string.about_version, version), color = Am.HomeMid, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Pill(stringResource(R.string.update_check_now), Am.Navy, Am.OnNavy, Modifier.weight(1f, fill = false), pad = 12.dp, busy = Updates.checking) { Updates.check(context, settings, manual = true) }
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (notes) Pill(stringResource(R.string.settings_whats_new), Am.Card, Am.HomeInk, onClick = onWhatsNew)
            val on = settings.autoUpdateCheck
            Pill(
                stringResource(if (on) R.string.settings_auto_check_on else R.string.settings_auto_check_off), Am.Card, Am.HomeInk,
                Modifier.toggleable(value = on, role = androidx.compose.ui.semantics.Role.Switch) { settings.chooseUpdates(it) },
            )
        }
    }
}"""
    new_app = """@Composable
private fun AppCard(settings: AppSettings, onWhatsNew: () -> Unit) {
    val context = LocalContext.current
    val version = app.absentmotion.platform.appVersion().trim()
    val notes = remember { WhatsNewNotes.currentName(context) != null }
    Column(Modifier.padding(horizontal = 6.dp).fillMaxWidth().clip(PanelShape).background(PanelColor).padding(start = 12.dp, end = 10.dp, top = 10.dp, bottom = 12.dp)) {
        Text("Ae布局", color = Am.HomeInk, fontSize = 15.sp, fontWeight = FontWeight.Bold, maxLines = 1)
        if (version.isNotEmpty()) Text(stringResource(R.string.about_version, version), color = Am.HomeMid, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (notes) Pill(stringResource(R.string.settings_whats_new), Am.Card, Am.HomeInk, Modifier.padding(top = 8.dp), onClick = onWhatsNew)
    }
}"""
    s = replace_once(s, old_app, new_app, "remove update check button and auto-check toggle from settings drawer")
    old_update_settings = """@Composable
internal fun UpdateSettings(settings: AppSettings) {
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
}"""
    new_update_settings = """@Composable
internal fun UpdateSettings(settings: AppSettings) {
    val version = app.absentmotion.platform.appVersion().trim()
    if (version.isNotEmpty()) {
        val spoken = stringResource(R.string.about_version, version)
        Text(
            "V $version", Modifier.fillMaxWidth().padding(start = 15.dp, end = 15.dp, bottom = 8.dp).semantics { contentDescription = spoken },
            color = Am.HomeMid, fontSize = if (DESK) 13.sp else 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
        )
    }
}"""
    s = replace_once(s, old_update_settings, new_update_settings, "remove update controls from update settings panel")
    path.write_text(s, encoding="utf-8")
    print("Settings drawer update, report and Discord controls removed.")


def patch_settings_page(root: Path) -> None:
    path = root / "shared/kotlin/app/absentmotion/ui/home/SettingsPage.kt"
    s = path.read_text(encoding="utf-8")
    old_app = """@Composable
private fun AppCard(settings: AppSettings, onWhatsNew: () -> Unit) {
    val context = LocalContext.current
    val version = app.absentmotion.platform.appVersion().trim()
    val notes = remember { WhatsNewNotes.currentName(context) != null }
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(22.dp)).background(Am.Card).padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            AppLogo(56.dp)
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f)) {
                Text("AbsentMotion", color = Am.HomeInk, fontSize = 19.sp, fontWeight = FontWeight.SemiBold)
                if (version.isNotEmpty()) Text(stringResource(R.string.about_version, version), color = Am.HomeDim, fontSize = 14.sp)
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            CardButton(stringResource(R.string.update_check_now), Modifier.weight(1f), primary = true, busy = Updates.checking) { Updates.check(context, settings, manual = true) }
            if (notes) CardButton(stringResource(R.string.settings_whats_new), Modifier.weight(1f), primary = false, onClick = onWhatsNew)
        }
    }
}"""
    new_app = """@Composable
private fun AppCard(settings: AppSettings, onWhatsNew: () -> Unit) {
    val context = LocalContext.current
    val version = app.absentmotion.platform.appVersion().trim()
    val notes = remember { WhatsNewNotes.currentName(context) != null }
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(22.dp)).background(Am.Card).padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            AppLogo(56.dp)
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f)) {
                Text("Ae布局", color = Am.HomeInk, fontSize = 19.sp, fontWeight = FontWeight.SemiBold)
                if (version.isNotEmpty()) Text(stringResource(R.string.about_version, version), color = Am.HomeDim, fontSize = 14.sp)
            }
        }
        if (notes) CardButton(stringResource(R.string.settings_whats_new), Modifier.fillMaxWidth(), primary = false, onClick = onWhatsNew)
    }
}"""
    s = replace_once(s, old_app, new_app, "remove update check from settings main card")
    old_support = """@Composable
private fun SupportCard(onCrashLogs: () -> Unit) {
    val links = LocalUriHandler.current
    val found = rememberReportLinks()
    val rows = listOf(
        Triple("flag", R.string.settings_report_issue, Color(0xFFE5484D)) to { runCatching { links.openUri(found.form) }; Unit },
        Triple("bulb", R.string.settings_suggest_feature, Color(0xFFE0A100)) to { runCatching { links.openUri(found.feature) }; Unit },
        Triple("chat", R.string.join_discord, Color(0xFF5865F2)) to { runCatching { links.openUri(found.discord) }; Unit },
        Triple("alert", R.string.crash_logs, Color(0xFF8A8F98)) to onCrashLogs,
    )
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(Am.Card)) {
        rows.forEachIndexed { i, (row, action) ->
            val (name, label, tint) = row
            if (i > 0) Box(Modifier.fillMaxWidth().padding(start = 66.dp, end = 16.dp).height(1.dp).background(Am.HomeLine))
            Row(Modifier.fillMaxWidth().clickable(onClick = action).padding(horizontal = 16.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Badge(name, tint, 36)
                Spacer(Modifier.width(14.dp))
                Text(stringResource(label), Modifier.weight(1f), color = Am.HomeInk, fontSize = 15.sp)
                Icon(icon("chev"), null, Modifier.size(18.dp), tint = Am.HomeMid)
            }
        }
    }
}"""
    new_support = """@Composable
private fun SupportCard(onCrashLogs: () -> Unit) {
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(Am.Card)) {
        Row(Modifier.fillMaxWidth().clickable(onClick = onCrashLogs).padding(horizontal = 16.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
            Badge("alert", Color(0xFF8A8F98), 36)
            Spacer(Modifier.width(14.dp))
            Text(stringResource(R.string.crash_logs), Modifier.weight(1f), color = Am.HomeInk, fontSize = 15.sp)
            Icon(icon("chev"), null, Modifier.size(18.dp), tint = Am.HomeMid)
        }
    }
}"""
    s = replace_once(s, old_support, new_support, "remove external report and Discord links from settings support")
    s = replace_once(
        s,
        """                        SettingsSection.Advanced -> {
                            SwitchRow(stringResource(R.string.update_check_on_open), settings.autoUpdateCheck, enabled = true) { settings.chooseUpdates(it) }
                            Divider(10.dp)
                            PlaybackAdvancedRows(settings)""",
        """                        SettingsSection.Advanced -> {
                            PlaybackAdvancedRows(settings)""",
        "remove automatic update toggle from advanced settings",
    )
    path.write_text(s, encoding="utf-8")
    print("Settings main page no longer shows update checks, issue forms or Discord links.")


def patch_about(root: Path) -> None:
    path = root / "shared/kotlin/app/absentmotion/ui/home/AboutScreen.kt"
    s = path.read_text(encoding="utf-8")
    s = replace_once(
        s,
        """            Spacer(Modifier.height(20.dp))
            DiscordButton()
            Spacer(Modifier.height(12.dp))
            Row(""",
        """            Spacer(Modifier.height(20.dp))
            Row(""",
        "remove Discord jump from About page",
    )
    s = replace_once(
        s,
        """            Spacer(Modifier.height(24.dp))
            Link(stringResource(R.string.project_home_page), HOME_PAGE)
            Spacer(Modifier.height(16.dp))
            Link(stringResource(R.string.about_website), WEBSITE)
            Spacer(Modifier.height(24.dp))""",
        """            Spacer(Modifier.height(24.dp))""",
        "remove external repository and website jumps from About page",
    )
    # Keep the Discord helper itself for the upstream desktop shell; the Android About page no longer calls it. Preserve all bundled licence/source notices.
    path.write_text(s, encoding="utf-8")
    print("About page retains upstream attribution and bundled licences but no external links.")


def patch_project_link_manifest(root: Path) -> None:
    path = root / "android/src/main/AndroidManifest.xml"
    s = path.read_text(encoding="utf-8")
    removed_filters = (
        """            <intent-filter>
                <action android:name="android.intent.action.VIEW" />
                <category android:name="android.intent.category.DEFAULT" />
                <category android:name="android.intent.category.BROWSABLE" />
                <data android:scheme="http" />
                <data android:scheme="https" />
                <data android:host="alight.link" />
                <data android:host="alight.page.link" />
            </intent-filter>
""",
        """            <intent-filter>
                <action android:name="android.intent.action.VIEW" />
                <category android:name="android.intent.category.DEFAULT" />
                <category android:name="android.intent.category.BROWSABLE" />
                <data android:scheme="http" />
                <data android:scheme="https" />
                <data android:host="alightcreative.com" />
                <data android:host="www.alightcreative.com" />
                <data android:pathPrefix="/am/share/u/" />
            </intent-filter>
""",
        """            <intent-filter>
                <action android:name="android.intent.action.SEND" />
                <category android:name="android.intent.category.DEFAULT" />
                <data android:mimeType="text/plain" />
            </intent-filter>
""",
    )
    for block in removed_filters:
        if block in s:
            s = s.replace(block, "", 1)
    if "alight.link" in s or "alightcreative.com" in s or 'android:mimeType="text/plain"' in s:
        raise SystemExit("Android manifest still advertises an external project-link intent filter.")
    # Parse the Android manifest instead of relying on whitespace-sensitive XML text.
    try:
        manifest = ET.fromstring(s)
    except ET.ParseError as error:
        raise SystemExit(f"Android manifest is not valid XML after link cleanup: {error}") from error
    android = "{http://schemas.android.com/apk/res/android}"
    application = manifest.find("application")
    if application is None:
        raise SystemExit("Android manifest has no application element.")
    activities = list(application.findall("activity"))
    main_activity = next((a for a in activities if a.attrib.get(android + "name") == ".MainActivity"), None)
    if main_activity is None:
        raise SystemExit("Android MainActivity is missing from the manifest.")
    main_actions = {
        node.attrib.get(android + "name")
        for intent in main_activity.findall("intent-filter")
        for node in intent.findall("action")
    }
    main_categories = {
        node.attrib.get(android + "name")
        for intent in main_activity.findall("intent-filter")
        for node in intent.findall("category")
    }
    if "android.intent.action.MAIN" not in main_actions or "android.intent.category.LAUNCHER" not in main_categories:
        raise SystemExit(
            "Android launcher intent filter is missing: "
            f"actions={sorted(x for x in main_actions if x)}, categories={sorted(x for x in main_categories if x)}"
        )
    import_activity = next((a for a in activities if a.attrib.get(android + "name") == ".ImportActivity"), None)
    if import_activity is None:
        raise SystemExit("Local project-file ImportActivity is missing from the manifest.")
    local_schemes = {
        node.attrib.get(android + "scheme")
        for intent in import_activity.findall("intent-filter")
        for node in intent.findall("data")
    }
    if not {"content", "file"}.intersection(local_schemes):
        raise SystemExit("Local content/file import intents were removed from the manifest.")
    path.write_text(s, encoding="utf-8")
    print("Removed Alight Motion web/share deep links from the Android manifest; local file import intents remain.")


def patch_main_activity(root: Path) -> None:
    path = root / "android/src/main/kotlin/app/absentmotion/MainActivity.kt"
    s = path.read_text(encoding="utf-8")
    # Remove URL/share-link import entirely on Android; local SAF project-file import stays.
    for old in (
        "    private var chooseLinkApp by mutableStateOf<java.net.URI?>(null)\n",
        "    private var openAlightJob: kotlinx.coroutines.Job? = null\n",
        "    private var projectLinkInput by mutableStateOf<String?>(null)\n",
    ):
        if old in s:
            s = s.replace(old, "", 1)

    s = replace_once(
        s,
        "        override val canImportLink: Boolean get() = canStartProject && !opening && !openingProject && projectLinkInput == null",
        "        override val canImportLink: Boolean get() = false",
        "disable link import in Android desktop menu",
    )
    s = replace_once(
        s,
        "        override fun importLink() { projectLinkInput = \"\" }",
        "        override fun importLink() {}",
        "remove Android desktop-menu URL import action",
    )
    s = s.replace("        receiveAlightLink(intent)\n", "")
    # Remove both external-link UI dialogs.
    dialogs = """                chooseLinkApp?.let { link ->
                    AlertDialog(
                        onDismissRequest = { chooseLinkApp = null },
                        title = { Text(stringResource(R.string.project_link_open_with), color = Am.Navy) },
                        text = {
                            androidx.compose.foundation.layout.Column(verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp)) {
                                DialogPill(applicationInfo.loadLabel(packageManager).toString(), Modifier.fillMaxWidth()) { chooseLinkApp = null; projectLinkInput = link.toString() }
                                DialogPill("Alight Motion", Modifier.fillMaxWidth()) { chooseLinkApp = null; openInAlight(link) }
                            }
                        },
                        confirmButton = { DialogPill(stringResource(R.string.cancel), primary = false) { chooseLinkApp = null } },
                        containerColor = Am.Card,
                    )
                }
                projectLinkInput?.let { input ->
                    androidx.compose.runtime.key(input) {
                        app.absentmotion.ui.home.ProjectLinkDialog({ projectLinkInput = null }, input) { uri, alightShare ->
                            importProjectFiles(listOf(uri), asProjects = alightShare, fromLink = true)
                        }
                    }
                }
"""
    if dialogs in s:
        s = s.replace(dialogs, "", 1)
    elif "projectLinkInput?.let { input ->" in s or "chooseLinkApp?.let { link ->" in s:
        raise SystemExit("Project link dialog markup changed; refusing partial removal.")

    # Remove link state from the desktop-home host and the Projects/Assets home.
    s = s.replace("imported = if (projectLinkInput == null) imported else emptyList()", "imported = imported")
    s = s.replace("dropEnabled = projectLinkInput == null && ", "dropEnabled = ")
    s = re.sub(r'^\s*onImportLink = \{ if \(!opening && !openingProject\) projectLinkInput = "" \},\n', "", s, flags=re.M)
    s = s.replace(
        'CompositionLocalProvider(app.absentmotion.ui.home.LocalImportLink provides { if (!opening && !openingProject) projectLinkInput = "" }, app.absentmotion.desk.LocalDeskMenu provides deskBurger)',
        'CompositionLocalProvider(app.absentmotion.desk.LocalDeskMenu provides deskBurger)',
    )
    s = s.replace("                                             onImportLink = { if (!opening && !openingProject) projectLinkInput = \"\" },\n", "")
    s = s.replace("                                onImportLink = { if (!opening && !openingProject) projectLinkInput = \"\" },\n", "")

    # Strip both link resolver methods as a single contiguous block.
    begin = s.find("    private fun receiveAlightLink(intent: Intent) {")
    end = s.find("    private fun importShared() {", begin)
    if begin >= 0 and end > begin:
        s = s[:begin] + s[end:]
    elif begin >= 0 or "openInAlight(link" in s:
        raise SystemExit("Could not safely remove the external project-link resolver methods.")

    for old, label in [
        ("        Updater.atLaunch(applicationContext, open = intent.action == UpdateService.OpenUpdate)\n", "remove startup updater entry"),
        ("                    LaunchedEffect(settings.autoUpdateCheck) { if (settings.autoUpdateCheck) Updates.atStart(applicationContext, settings) }\n", "remove automatic update checking at app resume"),
        ("                if (Updater.fromNotification && !Updater.hidden && Updater.busy) UpdateDialog()\n", "remove notification-driven update dialog"),
        ("        if (intent.action == UpdateService.OpenUpdate) Updater.atLaunch(applicationContext, open = true)\n", "remove notification update deep link"),
        ("        Updater.resumed(this)\n", "remove updater resume hook"),
        ("        Updater.calm = ::updateCalm\n", "remove updater network calm hook"),
    ]:
        if old in s:
            s = s.replace(old, "", 1)

    s = replace_once(
        s,
        """                    } else if (settings.updatesAsked) { UpdateDialog(); app.absentmotion.ui.home.PackUpdateAlert(settings) { engine } } else UpdateAskDialog(settings)""",
        """                    }""",
        "remove update opt-in and update prompt from startup",
    )
    s = replace_once(
        s,
        """                while (editor === state && Updater.online(this@MainActivity) == false) kotlinx.coroutines.delay(5_000)
                editor === state""",
        """                editor === state""",
        "remove updater online polling from missing-font retry loop",
    )
    for token in ("projectLinkInput", "chooseLinkApp", "receiveAlightLink", "openInAlight"):
        if token in s:
            raise SystemExit(f"Android MainActivity still exposes the removed external project-link path: {token}")
    path.write_text(s, encoding="utf-8")
    print("Android MainActivity no longer starts update checks, update dialogs, online polling or external project-link imports.")


def main() -> None:
    value = os.environ.get("ABSENTMOTION_DIR")
    if not value:
        raise SystemExit("ABSENTMOTION_DIR must point to the pinned AbsentMotion checkout.")
    root = Path(value).resolve()
    required = [
        root / "shared/kotlin/app/absentmotion/ui/home/UpdateCheck.kt",
        root / "shared/kotlin/app/absentmotion/ui/home/SettingsDrawer.kt",
        root / "shared/kotlin/app/absentmotion/ui/home/SettingsPage.kt",
        root / "shared/kotlin/app/absentmotion/ui/home/AboutScreen.kt",
        root / "android/src/main/kotlin/app/absentmotion/MainActivity.kt",
    ]
    for path in required:
        if not path.is_file():
            raise SystemExit(f"Missing AM Android source: {path}")
    patch_update_check(root)
    patch_settings_drawer(root)
    patch_settings_page(root)
    patch_about(root)
    patch_main_activity(root)
    patch_project_link_manifest(root)


if __name__ == "__main__":
    main()
