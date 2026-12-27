#!/usr/bin/env python3
"""Prepare pinned AbsentMotion 5.5.4 as an Ae-embedded native layout."""
from __future__ import annotations

import re
import os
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


def namespace_local_preferences(root: Path) -> None:
    """Avoid preference collisions with the Ae host after AM becomes an AAR."""
    directories = (
        root / "shared/kotlin",
        root / "android/src/main/kotlin",
        root / "android/src/foss/kotlin",
        root / "android/src/debug/kotlin",
        root / "android/src/release/kotlin",
    )
    files: list[Path] = []
    for directory in directories:
        if not directory.is_dir():
            raise SystemExit(f"AbsentMotion source directory is missing: {directory}")
        files.extend(
            path for path in directory.rglob("*.kt")
            if not any(part in {"test", "androidTest", "build"} for part in path.parts)
        )
    literal_call = re.compile(
        r'(\b(?:getSharedPreferences|preferencesDataStoreFile)\s*\(\s*(?:name\s*=\s*)?)(["\'])([^"\']+)\2'
    )
    declaration = re.compile(
        r'(?m)^([ \t]*(?:(?:private|internal|public|protected)\s+)?(?:const\s+)?val\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*)(["\'])([^"\']+)\3'
    )
    dynamic_call = re.compile(
        r'\b(?:getSharedPreferences|preferencesDataStoreFile)\s*\(\s*(?:name\s*=\s*)?([A-Za-z_][A-Za-z0-9_.]*)'
    )
    changed_calls = 0
    changed_constants = 0
    unresolved: list[str] = []
    for path in files:
        source = path.read_text(encoding="utf-8")

        def prefix_literal(match: re.Match[str]) -> str:
            name = match.group(3)
            return match.group(1) + match.group(2) + (name if name.startswith("ae_am_") else "ae_am_" + name) + match.group(2)

        updated, count = literal_call.subn(prefix_literal, source)
        changed_calls += count
        source = updated

        # Resolve symbolic names within each source file. Do not merge declarations
        # by bare identifier across unrelated Kotlin classes/packages.
        declarations: dict[str, list[str]] = {}
        for match in declaration.finditer(source):
            declarations.setdefault(match.group(2), []).append(match.group(4))
        required: set[str] = set()
        for match in dynamic_call.finditer(source):
            expression = match.group(1)
            key = expression.rsplit(".", 1)[-1]
            if key in declarations:
                required.add(key)
            elif not expression.isdigit():
                unresolved.append(
                    f"{path.relative_to(root)}:{source[:match.start()].count(chr(10))+1}: {expression}"
                )
        for name in sorted(required):
            values = set(declarations[name])
            if len(values) != 1:
                raise SystemExit(
                    f"Ambiguous AM preference constant {name} in {path.relative_to(root)}: {sorted(values)}"
                )
            value = next(iter(values))
            if value.startswith("ae_am_"):
                continue

            def prefix_decl(match: re.Match[str]) -> str:
                return match.group(1) + match.group(3) + "ae_am_" + match.group(4) + match.group(3)

            updated, count = declaration.subn(
                lambda m: prefix_decl(m) if m.group(2) == name and m.group(4) == value else m.group(0),
                source,
            )
            if count and updated != source:
                source = updated
                changed_constants += count

        path.write_text(source, encoding="utf-8")

    unprefixed: list[str] = []
    literal_check = re.compile(
        r'\b(?:getSharedPreferences|preferencesDataStoreFile)\s*\(\s*(?:name\s*=\s*)?(["\'])([^"\']+)\1'
    )
    for path in files:
        source = path.read_text(encoding="utf-8")
        for match in literal_check.finditer(source):
            if not match.group(2).startswith("ae_am_"):
                unprefixed.append(
                    f"{path.relative_to(root)}:{source[:match.start()].count(chr(10))+1}: {match.group(2)}"
                )
    if unprefixed:
        raise SystemExit("Un-namespaced AM preference names remain:\n" + "\n".join(unprefixed[:30]))
    print(f"Namespaced {changed_calls} literal AM preference/data-store calls and {changed_constants} local constants.")
    if unresolved:
        print("Review dynamic preference names that could not be resolved locally:")
        for item in unresolved[:30]:
            print("  " + item)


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
        source = replace_once(
            source,
            "import androidx.compose.ui.platform.LocalUriHandler\n",
            "",
            "remove external support-page link handler",
        )
        source = replace_once(
            source,
            "import app.absentmotion.ui.adaptive.AppLogo\n",
            "",
            "remove independent AM brand logo",
        )
        source = replace_once(
            source,
            "            AppLogo(56.dp)",
            """            Box(Modifier.size(56.dp).clip(RoundedCornerShape(13.dp)).background(Color(0xFF6B39C3)), contentAlignment = Alignment.Center) {
                Text("Ae", color = Color.White, fontSize = 21.sp, fontWeight = FontWeight.Bold)
            } // """ + MARKER,
            "use Ae brand mark in embedded AM settings",
        )
        support_start = "@Composable\nprivate fun SupportCard(onCrashLogs: () -> Unit) {"
        support_end = "\n@Composable\nprivate fun Page("
        a = source.find(support_start)
        b = source.find(support_end, a + len(support_start)) if a >= 0 else -1
        if a < 0 or b < 0:
            raise SystemExit("Cannot safely locate embedded AM SupportCard().")
        if "local-only crash log entry" not in source[a:b]:
            replacement = """@Composable
private fun SupportCard(onCrashLogs: () -> Unit) {
    // """ + MARKER + """: keep local diagnostics; external report/Discord jumps belong to Ae.
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(Am.Card)) {
        Row(Modifier.fillMaxWidth().clickable(onClick = onCrashLogs).padding(horizontal = 16.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
            Badge("alert", Color(0xFF8A8F98), 36)
            Spacer(Modifier.width(14.dp))
            Text(stringResource(R.string.crash_logs), Modifier.weight(1f), color = Am.HomeInk, fontSize = 15.sp)
            Icon(icon("chev"), null, Modifier.size(18.dp), tint = Am.HomeMid)
        }
    }
}

"""
            replacement = replacement.replace(
                "keep local diagnostics; external report/Discord jumps belong to Ae.",
                "local-only crash log entry",
            )
            source = source[:a] + replacement + source[b:]
        settings.write_text(source, encoding="utf-8")
    check = settings.read_text(encoding="utf-8")
    if "openUri(" in check or "LocalUriHandler" in check or "found.discord" in check:
        raise SystemExit("The embedded AM settings page still exposes external support links.")
    if 'Text("AbsentMotion"' in check or "Updates.check(context" in check or "settings.autoUpdateCheck" in check:
        raise SystemExit("The AM SettingsPage still exposes the independent application updater.")

    drawer = root / "shared/kotlin/app/absentmotion/ui/home/SettingsDrawer.kt"
    source = drawer.read_text(encoding="utf-8")
    # Do not use the file-wide MARKER here: AppCard() also carries that marker.
    # Guard this transformation by its own function-specific marker so the
    # drawer updater controls are still removed on a clean, already-branded source.
    if "embedded AM does not own application update delivery." not in source:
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
        source = replace_once(
            source,
            'internal val QuickDefault = listOf("app", "advanced", "theme", "language", "help", "tutorial", "about", "report", "discord", "crash")',
            'internal val QuickDefault = listOf("app", "advanced", "theme", "language", "help", "tutorial", "about", "crash")',
            "remove external support destinations from default settings drawer",
        )
        report_block = '''        "report" -> {
            val links = LocalUriHandler.current
            val found = rememberReportLinks()
            Row(Modifier.padding(horizontal = 6.dp).fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Pill(stringResource(R.string.settings_report_issue), PanelColor, Am.HomeInk, Modifier.weight(1f).fillMaxHeight(), pad = 8.dp) { runCatching { links.openUri(found.form) } }
                Pill(stringResource(R.string.settings_suggest_feature), PanelColor, Am.HomeInk, Modifier.weight(1f).fillMaxHeight(), pad = 8.dp) { runCatching { links.openUri(found.feature) } }
            }
        }
        "discord" -> {
            val links = LocalUriHandler.current
            val found = rememberReportLinks()
            Text(
                stringResource(R.string.join_discord),
                Modifier.padding(horizontal = 6.dp).clickable { runCatching { links.openUri(found.discord) } }.padding(horizontal = 15.dp, vertical = 10.dp),
                color = Am.HomeInk, fontSize = 13.sp, textDecoration = TextDecoration.Underline,
            )
        }
'''
        source = replace_once(source, report_block, "", "remove report/Discord external quick drawer actions")
        source = replace_once(
            source,
            'internal fun quickGap(last: String?, id: String): Boolean = last != null && id != "discord" && last != "discord"',
            'internal fun quickGap(last: String?, id: String): Boolean = last != null',
            "remove Discord-specific drawer spacing",
        )
        if "openUri(" in source or "found.discord" in source:
            raise SystemExit("The embedded AM settings drawer still exposes external support links.")
        drawer.write_text(source, encoding="utf-8")
    drawer_check = drawer.read_text(encoding="utf-8")
    # Audit only the two identity/update surfaces we intentionally replaced.
    # SettingsDrawer also contains unrelated editor preference helpers, so a
    # file-wide search for update-related symbols creates false positives.
    update_start = drawer_check.find("internal fun UpdateSettings(settings: AppSettings) {")
    update_end = drawer_check.find("\n@Composable", update_start)
    app_start = drawer_check.find("@Composable\nprivate fun AppCard(settings: AppSettings, onWhatsNew: () -> Unit) {")
    app_end = drawer_check.find("\n@Composable", app_start)
    if min(update_start, update_end, app_start, app_end) < 0:
        raise SystemExit("Cannot verify the embedded AM drawer identity/update surfaces.")
    update_surface = drawer_check[update_start:update_end]
    app_surface = drawer_check[app_start:app_end]
    # UpdateSettings is already transformed at this point. AppCard is intentionally
    # transformed below, so auditing it here observes pristine upstream controls and
    # fails before the transformation can run. Keep this early audit scoped to the
    # surface that has actually been patched.
    if 'Text("AbsentMotion"' in update_surface or "Updates.check(" in update_surface or "settings.autoUpdateCheck" in update_surface:
        raise SystemExit("The embedded AM settings drawer UpdateSettings() still exposes a standalone updater control.")

    # About screen keeps licence and compatibility information, but all external
    # brand/community destinations are removed from the embedded native layout.
    about = root / "shared/kotlin/app/absentmotion/ui/home/AboutScreen.kt"
    source = about.read_text(encoding="utf-8")
    start = "@Composable\nprivate fun AboutPage(onClose: () -> Unit, onLicences: () -> Unit, onWhatsNew: () -> Unit) {"
    end = "\nprivate val RowShape"
    a = source.find(start)
    b = source.find(end, a + len(start)) if a >= 0 else -1
    if a < 0 or b < 0:
        raise SystemExit("Cannot safely locate embedded AM AboutPage().")
    if "embedded about page" not in source[a:b]:
        replacement = """@Composable
private fun AboutPage(onClose: () -> Unit, onLicences: () -> Unit, onWhatsNew: () -> Unit) {
    val version = appVersion()
    val context = LocalContext.current
    val notes = remember { WhatsNewNotes.currentName(context) }
    val wide = app.absentmotion.ui.adaptive.LocalAdaptiveSpace.current?.wide == true
    Column(Modifier.fillMaxSize().navigationBarsPadding()) {
        TitleBar(stringResource(R.string.settings_about), HomeIcons.Close, stringResource(R.string.action_close), onClose)
        Row(Modifier.weight(1f).fillMaxWidth()) {
            Column(Modifier.weight(1f).fillMaxHeight().verticalScroll(rememberScrollState()).padding(horizontal = if (wide) 28.dp else 16.dp)) {
                Spacer(Modifier.height(24.dp))
                BoxWithConstraints(Modifier.fillMaxWidth()) {
                    val room = maxWidth
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.widthIn(max = room * 0.66f)) {
                            Text("am布局", color = Am.Navy, fontSize = 26.sp, fontWeight = FontWeight.Bold) // """ + MARKER + """
                            if (version.isNotEmpty()) Text(stringResource(if (Tier.compatible) R.string.about_version_compatible else R.string.about_version, version),
                                Modifier.padding(top = 2.dp), color = Am.HomeMid, fontSize = 14.sp)
                            if (notes != null) Box(
                                Modifier.padding(top = 14.dp).heightIn(min = 44.dp).clip(RoundedCornerShape(50)).background(Am.Navy)
                                    .clickable(role = androidx.compose.ui.semantics.Role.Button, onClick = onWhatsNew).padding(horizontal = 20.dp, vertical = 10.dp),
                                Alignment.Center,
                            ) {
                                Text(stringResource(R.string.whats_new_see, WhatsNewNotes.key(version) ?: notes), color = Am.OnNavy, fontSize = 15.sp, fontWeight = FontWeight.Medium)
                            }
                        }
                        BoxWithConstraints(Modifier.weight(1f).padding(start = 16.dp), contentAlignment = Alignment.Center) {
                            Box(Modifier.size(minOf(maxWidth, 104.dp)).clip(RoundedCornerShape(22.dp)).background(Color(0xFF6B39C3)), contentAlignment = Alignment.Center) {
                                Text("Ae", color = androidx.compose.ui.graphics.Color.White, fontSize = 30.sp, fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                }
                Spacer(Modifier.height(20.dp))
                Body(stringResource(R.string.about_licence_line))
                Spacer(Modifier.height(12.dp))
                Body(stringResource(R.string.about_independent_note))
                Spacer(Modifier.height(12.dp))
                Body(stringResource(R.string.about_compatibility_note))
                compatibleNote()?.let {
                    Spacer(Modifier.height(12.dp))
                    Body(it)
                }
                Spacer(Modifier.height(20.dp))
                Row(
                    Modifier.fillMaxWidth().height(44.dp).clip(RowShape).background(Am.Card).clickable(onClick = onLicences).padding(start = 15.dp, end = 7.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(stringResource(R.string.open_source_licences), Modifier.weight(1f), color = Am.HomeInk, fontSize = 14.sp)
                    Icon(HomeIcons.ChevronRight, null, Modifier.size(24.dp), tint = Am.HomeMid)
                }
                Spacer(Modifier.height(24.dp))
            }
        }
    }
}

"""
        replacement = replacement.replace(
            "// " + MARKER,
            "// " + MARKER + ": embedded about page with Ae identity and local licence view only.",
        )
        source = source[:a] + replacement + source[b:]
        about.write_text(source, encoding="utf-8")
    about_check = about.read_text(encoding="utf-8")
    start = about_check.find("@Composable\nprivate fun AboutPage(")
    end = about_check.find("\nprivate val RowShape", start)
    if start < 0 or end < 0:
        raise SystemExit("Cannot verify embedded AboutPage source range.")
    about_page = about_check[start:end]
    if 'Text("AbsentMotion"' in about_page or "DiscordButton()" in about_page or "HOME_PAGE" in about_page or "WEBSITE" in about_page:
        raise SystemExit("The embedded AboutPage still exposes the independent AM identity or external links.")

    # The compact drawer's AppCard is a second entry point to AM release checks.
    drawer = root / "shared/kotlin/app/absentmotion/ui/home/SettingsDrawer.kt"
    source = drawer.read_text(encoding="utf-8")
    app_start = "@Composable\nprivate fun AppCard(settings: AppSettings, onWhatsNew: () -> Unit) {"
    app_end = "\n@Composable\nprivate fun Pill("
    a = source.find(app_start)
    b = source.find(app_end, a + len(app_start)) if a >= 0 else -1
    if a < 0 or b < 0:
        raise SystemExit("Cannot safely locate SettingsDrawer AppCard().")
    if "embedded AM identity card" not in source[a:b]:
        replacement = """@Composable
private fun AppCard(settings: AppSettings, onWhatsNew: () -> Unit) {
    val context = LocalContext.current
    val version = app.absentmotion.platform.appVersion().trim()
    val notes = remember { WhatsNewNotes.currentName(context) != null }
    Column(Modifier.padding(horizontal = 6.dp).fillMaxWidth().clip(PanelShape).background(PanelColor).padding(start = 12.dp, end = 10.dp, top = 10.dp, bottom = 12.dp)) {
        Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            Column(Modifier.widthIn(max = 180.dp).padding(end = 8.dp)) {
                Text("am布局", color = Am.HomeInk, fontSize = 15.sp, fontWeight = FontWeight.Bold, maxLines = 1) // """ + MARKER + """
                if (version.isNotEmpty()) Text(stringResource(R.string.about_version, version), color = Am.HomeMid, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
        if (notes) {
            Spacer(Modifier.height(10.dp))
            Pill(stringResource(R.string.settings_whats_new), Am.Card, Am.HomeInk, onClick = onWhatsNew)
        }
    }
}
"""
        replacement = replacement.replace(
            "// " + MARKER,
            "// " + MARKER + ": embedded AM identity card; no second updater controls.",
        )
        source = source[:a] + replacement + source[b:]
        drawer.write_text(source, encoding="utf-8")

    # Verify AppCard only after its native upstream updater controls have been
    # replaced; this is the correct point for the identity/update audit.
    drawer_check = drawer.read_text(encoding="utf-8")
    app_start = drawer_check.find("@Composable\nprivate fun AppCard(settings: AppSettings, onWhatsNew: () -> Unit) {")
    app_end = drawer_check.find("\n@Composable\nprivate fun Pill(", app_start) if app_start >= 0 else -1
    if app_start < 0 or app_end < 0:
        raise SystemExit("Cannot verify the transformed embedded AM AppCard().")
    app_surface = drawer_check[app_start:app_end]
    if 'Text("AbsentMotion"' in app_surface or "Updates.check(" in app_surface or "settings.autoUpdateCheck" in app_surface:
        raise SystemExit("The transformed embedded AM AppCard still exposes a standalone identity/updater control.")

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
            '            Text("AbsentMotion", Modifier.padding(start = 8.dp), color = if (color.luminance() > 0.5f) Am.Navy else Am.OnDark, fontSize = 15.sp, fontWeight = FontWeight.Bold, maxLines = 1, softWrap = false)',
            '            Text("am布局", Modifier.padding(start = 8.dp), color = if (color.luminance() > 0.5f) Am.Navy else Am.OnDark, fontSize = 15.sp, fontWeight = FontWeight.Bold, maxLines = 1, softWrap = false) // ' + MARKER,
            "rename native desktop/header label for the embedded AM module",
        )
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
        activity.write_text(source, encoding="utf-8")

    # The connectivity helper remains in use by the native font fetch path. Only
    # disable release polling, stale-release hints, and app-update UI actions.
    update = root / "shared/kotlin/app/absentmotion/ui/home/UpdateCheck.kt"
    source = update.read_text(encoding="utf-8")
    if "standalone AM release polling is disabled" not in source:
        source = replace_once(
            source,
            "    fun atStart(context: Context, settings: AppSettings) {\n"
            "        if (checkedAtStart) return\n"
            "        checkedAtStart = true\n"
            "        check(context, settings, manual = false)\n"
            "    }",
            "    // " + MARKER + ": standalone AM release polling is disabled in the Ae host.\n"
            "    @Suppress(\"UNUSED_PARAMETER\")\n"
            "    fun atStart(context: Context, settings: AppSettings) { checkedAtStart = true }",
            "disable AM automatic release polling",
        )
    start = "    fun check(context: Context, settings: AppSettings, manual: Boolean) {"
    end = "\n    private fun fetchLatest"
    a = source.find(start)
    b = source.find(end, a + len(start)) if a >= 0 else -1
    if a < 0 or b < 0:
        raise SystemExit("Cannot safely locate Updates.check() in the pinned source.")
    if "manual and automatic release checks are owned by Ae" not in source[a:b]:
        stub = """    // """ + MARKER + """: manual and automatic release checks are owned by Ae.
    @Suppress("UNUSED_PARAMETER")
    fun check(context: Context, settings: AppSettings, manual: Boolean) { checking = false; answer = null }
"""
        source = source[:a] + stub + source[b:]
    old_outdated_now = """@Composable
internal fun outdatedNow(settings: AppSettings): Outdated? {
    val context = LocalContext.current
    return outdatedHint(settings.autoUpdateCheck, Updates.installed(context), settings.newestVersion, settings.newestLink)
}"""
    new_outdated_now = """// """ + MARKER + """: release notices are managed by Ae.
@Composable
@Suppress("UNUSED_PARAMETER")
internal fun outdatedNow(settings: AppSettings): Outdated? = null"""
    if "release notices are managed by Ae" not in source:
        source = replace_once(source, old_outdated_now, new_outdated_now, "disable cached AM update hints")
    old_hint = """@Composable
internal fun OutdatedHint(outdated: Outdated?, modifier: Modifier = Modifier) {
    outdated ?: return
    val links = LocalUriHandler.current
    Column(modifier.fillMaxWidth()) {
        Text(stringResource(R.string.update_outdated, outdated.installed, outdated.newest), color = Am.Navy)
        DialogPill(stringResource(R.string.update_download), Modifier.align(Alignment.End).padding(top = 8.dp), primary = false) { runCatching { links.openUri(outdated.link) } }
    }
}"""
    new_hint = """@Composable
@Suppress("UNUSED_PARAMETER")
internal fun OutdatedHint(outdated: Outdated?, modifier: Modifier = Modifier) = Unit // """ + MARKER
    if "internal fun OutdatedHint(outdated: Outdated?, modifier: Modifier = Modifier) = Unit" not in source:
        source = replace_once(source, old_hint, new_hint, "disable standalone AM update link hint")
    start = "@Composable\ninternal fun UpdateAskDialog(settings: AppSettings) {"
    end = "\n@Composable\ninternal fun WideUpdateCard"
    # This script is intentionally executed twice by the build workflow. The
    # replacement adds an annotation between @Composable and the function, so
    # the original signature is absent on the second pass. Recognize our exact
    # marked stub before attempting to locate the upstream implementation.
    already_stubbed = (
        MARKER in source
        and "internal fun UpdateAskDialog(settings: AppSettings) = Unit" in source
    )
    if not already_stubbed:
        a = source.find(start)
        b = source.find(end, a + len(start)) if a >= 0 else -1
        if a < 0 or b < 0:
            raise SystemExit("Cannot safely locate UpdateAskDialog() in the pinned source.")
        replacement = """// """ + MARKER + """: Ae owns update preference prompts.
@Composable
@Suppress("UNUSED_PARAMETER")
internal fun UpdateAskDialog(settings: AppSettings) = Unit
"""
        source = source[:a] + replacement + source[b:]
    update.write_text(source, encoding="utf-8")

    dialog = root / "android/src/main/kotlin/app/absentmotion/ui/home/UpdateDialog.kt"
    source = dialog.read_text(encoding="utf-8")
    start = "@Composable\ninternal fun UpdateDialog() {"
    end = "\n@Composable\nprivate fun rememberUpdateNotifyAsk"
    already_stubbed = (
        MARKER in source
        and "internal fun UpdateDialog() = Unit" in source
    )
    if not already_stubbed:
        a = source.find(start)
        b = source.find(end, a + len(start)) if a >= 0 else -1
        if a < 0 or b < 0:
            raise SystemExit("Cannot safely locate UpdateDialog() in the pinned source.")
        replacement = """// """ + MARKER + """: embedded AM does not download or install application APKs.
@Composable
internal fun UpdateDialog() = Unit
"""
        source = source[:a] + replacement + source[b:]
    dialog.write_text(source, encoding="utf-8")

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
    namespace_local_preferences(root)
    patch_home_and_brand(root)
    patch_update_runtime(root)


if __name__ == "__main__":
    main()
