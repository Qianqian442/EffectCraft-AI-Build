#!/usr/bin/env python3
"""Prune the three online/secondary AM home tabs and replace the home link row.

This patches the pinned Android app source, not a mock UI. Project/assets tabs,
project management, local file import, project editor, and the central new-project
action remain. Desktop import-link handling is intentionally left untouched.
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

MARKER = "AE_AM_HOME_PRUNE_LAYOUT_SWITCH_V1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new and new in source and old not in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source match, found {count}")
    return source.replace(old, new, 1)


def patch_home_screen(root: Path) -> None:
    path = root / "shared/kotlin/app/absentmotion/ui/home/HomeScreen.kt"
    s = path.read_text(encoding="utf-8")
    if MARKER in s:
        print("AM home tabs already pruned")
        return

    s = replace_once(
        s,
        "    onImportLink: (() -> Unit)? = null,\n",
        "    onSwitchLayout: (() -> Unit)? = null,\n",
        "replace mobile home link callback with layout switch callback",
    )
    s = replace_once(
        s,
        "    var page by rememberSaveable { mutableIntStateOf(lastPage) }",
        "    var page by rememberSaveable { mutableIntStateOf(0) }",
        "pin mobile home to project page",
    )
    s = replace_once(
        s,
        "    DisposableEffect(Unit) { onDispose { lastTab = tab; lastPage = page } }",
        "    DisposableEffect(Unit) { onDispose { lastTab = tab; lastPage = 0 } }",
        "do not persist removed home tabs",
    )
    s = replace_once(
        s,
        "        if (page != 2) page = if (imported.all { it.template }) 1 else 0",
        "        page = 0",
        "route imported projects back to project list",
    )
    old_branch = """                if (page == 3) CommunityTab(fill, engine) { onImportFile(Uri.fromFile(it)) }
                else if (page == 2) ToolsTab(fill, store, settings, customizingTools, { customizingTools = it }, onImportLink = { onImportLink?.invoke() }) { id -> version++; onOpen(id) }
                else if (page == 1) TemplatesTab(version + changes, onTemplate, onTemplateProject, fill, query, engine) else {
                    val assets = tab == 1
                    val drop = homeFileDropArea(dropEnabled && !drawer.isOpen && !settingsOpen && !creating && deletingMany == null && toReport.isEmpty()) {
                        pills.receive(it, assets, onHomeImport)
                    }
                    ProjectsPane(
                        fill.then(drop), shown, loaded, tab, { tab = it }, settings, version + changes, onOpen, onExport, query,
                        onUpload = { pickerAssets = assets; picker.launch(HomeProjectFileTypes) },
                        onImportLink = onImportLink,
                        onDuplicate = { id -> duplicate(listOf(id)) },
                        onDelete = { id -> delete(setOf(id)) },
                        onHistory = onHistory,
                        onCollect = onCollect,
                        wide = wide,
                        usedBy = store::linkedBy,
                        chosen = chosen,
                        onChosen = { chosen = it },
                    )
                }"""
    new_branch = """                // """ + MARKER + """: only Projects and Assets remain on the mobile home.
                val assets = tab == 1
                val drop = homeFileDropArea(dropEnabled && !drawer.isOpen && !settingsOpen && !creating && deletingMany == null && toReport.isEmpty()) {
                    pills.receive(it, assets, onHomeImport)
                }
                ProjectsPane(
                    fill.then(drop), shown, loaded, tab, { tab = it }, settings, version + changes, onOpen, onExport, query,
                    onUpload = { pickerAssets = assets; picker.launch(HomeProjectFileTypes) },
                    onSwitchLayout = onSwitchLayout,
                    onDuplicate = { id -> duplicate(listOf(id)) },
                    onDelete = { id -> delete(setOf(id)) },
                    onHistory = onHistory,
                    onCollect = onCollect,
                    wide = wide,
                    usedBy = store::linkedBy,
                    chosen = chosen,
                    onChosen = { chosen = it },
                )"""
    s = replace_once(s, old_branch, new_branch, "remove community/templates/tools page routes")
    s = replace_once(
        s,
        "    onImportLink: (() -> Unit)?,\n",
        "    onSwitchLayout: (() -> Unit)?,\n",
        "replace ProjectsPane link callback",
    )
    s = replace_once(
        s,
        "            Chips(tab, onTab, wide, onImportLink)",
        "            Chips(tab, onTab, wide)",
        "remove unused home link argument from project/assets chips",
    )
    s = replace_once(
        s,
        "            if (settings.xmlUpload || (tab == 0 && onImportLink != null)) HomeImportRow(\n                tab == 1, onUpload.takeIf { settings.xmlUpload }, Modifier.padding(start = 16.dp, end = 16.dp, top = 8.dp).then(if (wide) WideCard else Modifier), onImportLink,\n            )",
        "            if (settings.xmlUpload || (tab == 0 && onSwitchLayout != null)) HomeImportRow(\n                tab == 1, onUpload.takeIf { settings.xmlUpload }, Modifier.padding(start = 16.dp, end = 16.dp, top = 8.dp).then(if (wide) WideCard else Modifier), onSwitchLayout,\n            )",
        "replace import-link row with layout switch row",
    )
    s = replace_once(
        s,
        "private fun Chips(tab: Int, onTab: (Int) -> Unit, crisp: Boolean, onImportLink: (() -> Unit)?) {",
        "private fun Chips(tab: Int, onTab: (Int) -> Unit, crisp: Boolean) {",
        "remove stale Chips link parameter",
    )
    s = replace_once(
        s,
        """        return when {
            at < side / 2f -> 0
            at < side -> 3
            at <= side + gap -> null
            at < side + gap + side / 2f -> 1
            tools -> 2
            else -> null
        }""",
        """        return if (at < side / 2f) 0 else null""",
        "make removed tab regions non-interactive",
    )
    s = replace_once(
        s,
        '                BarItem(stringResource(R.string.home_tab_community), if (page == 3) HomeIcons.CommunityTabOn else HomeIcons.CommunityTab, held && page == 3) { onPage(3) }',
        '                // ' + MARKER + ': community tab removed.',
        "remove community bottom tab",
    )
    s = replace_once(
        s,
        '                BarItem(stringResource(R.string.home_tab_templates), if (page == 1) HomeIcons.TemplatesTabOn else HomeIcons.TemplatesTab, held && page == 1) { onPage(1) }',
        '                // ' + MARKER + ': templates tab removed.',
        "remove templates bottom tab",
    )
    s = replace_once(
        s,
        '                if (tools) BarItem(stringResource(R.string.home_tab_tools), if (page == 2) HomeIcons.ToolsTabOn else HomeIcons.ToolsTab, held && page == 2) { onPage(2) }',
        '                // ' + MARKER + ': tools tab removed.',
        "remove tools bottom tab",
    )
    s = replace_once(
        s,
        "    onImportFile: (Uri) -> Unit = {},\n",
        "",
        "remove mobile-only community file callback after Community tab removal",
    )
    s = replace_once(
        s,
        "    onTemplateProject: (app.absentmotion.model.Scene) -> Unit = {},\n",
        "",
        "remove template-project callback after Templates tab removal",
    )
    s = replace_once(
        s,
        "    engine: (() -> app.absentmotion.engine.EngineThread)? = null,\n",
        "",
        "remove engine callback used only by removed home modules",
    )
    s = replace_once(s, "    var customizingTools by remember { mutableStateOf(false) }\n", "", "remove tools customization state")
    s = replace_once(
        s,
        "                ) else TopBar(onMenu = { scope.launch { drawer.open() } }, onSettings = { settingsOpen = true }, search, page, { search = it }, settings, onCustomizeTools = { customizingTools = true })",
        "                ) else TopBar(onMenu = { scope.launch { drawer.open() } }, onSettings = { settingsOpen = true }, search, page, { search = it }, settings)",
        "remove hidden tools customization entry from mobile TopBar",
    )
    s = replace_once(
        s,
        "            BottomBar(onNew = newProject, page, { page = it; if (it >= 2) search = null; if (it != 2) customizingTools = false }, Modifier.align(Alignment.BottomCenter), navInset, wide, settings.vibration)",
        "            BottomBar(onNew = newProject, page, { page = 0 }, Modifier.align(Alignment.BottomCenter), navInset, wide, settings.vibration)",
        "lock removed mobile home tabs to Projects",
    )
    s = replace_once(
        s,
        "private fun TopBar(onMenu: () -> Unit, onSettings: () -> Unit, search: String?, page: Int, onSearch: (String?) -> Unit, settings: AppSettings, onCustomizeTools: () -> Unit) {",
        "private fun TopBar(onMenu: () -> Unit, onSettings: () -> Unit, search: String?, page: Int, onSearch: (String?) -> Unit, settings: AppSettings) {",
        "remove TopBar callback for removed Tools page",
    )
    s = replace_once(
        s,
        "        if (page < 2) SearchButton(search, onSearch, Modifier.align(Alignment.CenterEnd))\n        else if (page == 2) ToolsCustomizeButton(onCustomizeTools, Modifier.align(Alignment.CenterEnd))",
        "        SearchButton(search, onSearch, Modifier.align(Alignment.CenterEnd))",
        "remove Tools customize button from mobile TopBar",
    )
    path.write_text(s, encoding="utf-8")
    print("Removed Community/Templates/Tools home routes and tabs; retained Projects/Assets and New Project.")


def patch_home_import(root: Path) -> None:
    path = root / "shared/kotlin/app/absentmotion/ui/home/HomeImport.kt"
    s = path.read_text(encoding="utf-8")
    s = replace_once(
        s,
        "onLink: (() -> Unit)? = null",
        "onSwitchLayout: (() -> Unit)? = null",
        "replace HomeImportRow link callback with layout switch callback",
    )
    s = replace_once(
        s,
        "    val link = onLink?.takeIf { !assets }",
        "    val switchLayout = onSwitchLayout?.takeIf { !assets }",
        "replace link row state with layout switch state",
    )
    s = replace_once(
        s,
        "        if (link != null) HomeImportButton(HomeIcons.Link, stringResource(R.string.home_import_link_row), Modifier.weight(1f), link)",
        "        if (switchLayout != null) HomeImportButton(HomeIcons.Devices, stringResource(R.string.home_switch_layout), Modifier.weight(1f), switchLayout)",
        "replace link icon and action with layout switch button",
    )
    path.write_text(s, encoding="utf-8")
    home = root / "shared/kotlin/app/absentmotion/ui/home/HomeScreen.kt"
    home_source = home.read_text(encoding="utf-8")
    home_source = replace_once(
        home_source,
        "tab == 1, onUpload.takeIf { settings.xmlUpload }, Modifier.padding(start = 16.dp, end = 16.dp, top = 8.dp).then(if (wide) WideCard else Modifier), onSwitchLayout,",
        "tab == 1, onUpload.takeIf { settings.xmlUpload }, Modifier.padding(start = 16.dp, end = 16.dp, top = 8.dp).then(if (wide) WideCard else Modifier), onSwitchLayout = onSwitchLayout,",
        "name mobile home layout switch argument explicitly",
    )
    home.write_text(home_source, encoding="utf-8")
    print("The former project-link row is now a Devices icon layout switch; no link/QR import UI remains.")


def patch_main_activity(root: Path) -> None:
    path = root / "android/src/main/kotlin/app/absentmotion/MainActivity.kt"
    s = path.read_text(encoding="utf-8")
    marker = "AE_AM_SWITCH_TO_AE_LAUNCHER_V1"
    if marker not in s:
        anchor = "    internal var afterImport: () -> Unit = {}\n"
        method = """    // """ + marker + """: return to the APK's launcher activity (Ae layout).
    private fun switchToAeLayout() {
        val launch = packageManager.getLaunchIntentForPackage(packageName)
        if (launch == null || launch.component?.className == MainActivity::class.java.name) {
            Toast.makeText(this, getString(R.string.home_layout_switch_unavailable), Toast.LENGTH_SHORT).show()
            return
        }
        launch.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        startActivity(launch)
        finish()
    }

"""
        s = replace_once(s, anchor, method + anchor, "add layout switch route back to Ae launcher")
    old = """                                onImportLink = { if (!opening && !openingProject) projectLinkInput = "" },
                                dropEnabled = projectLinkInput == null && editingTemplate == null && exportingFromList == null && !opening,"""
    new = """                                onSwitchLayout = ::switchToAeLayout,
                                dropEnabled = projectLinkInput == null && editingTemplate == null && exportingFromList == null && !opening,"""
    s = replace_once(s, old, new, "wire mobile home layout switch to app launcher")
    s = replace_once(s, "onImportFile = { importUris(listOf(it)) }, onHomeImport = ::importHomeFiles,\n                                onTemplate = ::openTemplate, onTemplateProject = ::projectFromTemplate,", "onHomeImport = ::importHomeFiles,\n                                onTemplate = ::openTemplate,", "remove mobile community and template callback arguments")
    s = replace_once(s, "onHistory = { historyFor = Triple(it.id, it.title, it.damaged) }, onCollect = ::collectMedia, changes = projectsChanged, engine = { engine },", "onHistory = { historyFor = Triple(it.id, it.title, it.damaged) }, onCollect = ::collectMedia, changes = projectsChanged,", "remove engine callback from removed home tabs")
    path.write_text(s, encoding="utf-8")
    print("Wired the home layout switch to the APK launcher activity.")


def patch_strings(root: Path) -> None:
    targets = (
        (root / "shared/res/values/strings.xml", "Switch layout", "Ae 主布局不可用"),
        (root / "shared/res/values-zh-rCN/strings.xml", "切换布局", "Ae 主布局暂不可用"),
    )
    for path, label, unavailable in targets:
        s = path.read_text(encoding="utf-8")
        if path.name == "strings.xml" and "values-zh-rCN" in str(path):
            s = replace_once(
                s,
                '<string name="home_import_project_row">导入项目（XML、.absproj）</string>',
                '<string name="home_import_project_row">导入工程（XML、.absproj）</string>',
                "rename AM home button from import project to import project file (工程)",
            )
        if 'name="home_switch_layout"' not in s:
            anchor = '    <string name="home_import_link_row">'
            start = s.find(anchor)
            if start < 0:
                raise SystemExit(f"Cannot find home_import_link_row in {path}")
            end = s.find("</string>", start)
            if end < 0:
                raise SystemExit(f"Malformed home_import_link_row in {path}")
            end += len("</string>")
            # Add the localized action label beside the now-unused legacy string.
            s = s[:end] + f'\n    <string name="home_switch_layout">{label}</string>' + s[end:]
        if 'name="home_layout_switch_unavailable"' not in s:
            end = s.rfind("</resources>")
            if end < 0:
                raise SystemExit(f"Malformed resources file: {path}")
            s = s[:end] + f'    <string name="home_layout_switch_unavailable">{unavailable}</string>\n' + s[end:]
        path.write_text(s, encoding="utf-8")
    print("Added translated home layout switch strings.")



def patch_branding_and_icon(root: Path) -> None:
    build_assets = Path(os.environ.get("BUILD_ASSETS_DIR", "")).resolve()
    home = root / "shared/kotlin/app/absentmotion/ui/home/HomeScreen.kt"
    home_source = home.read_text(encoding="utf-8")
    home_source = replace_once(
        home_source,
        'Text("AbsentMotion", color = Am.Navy, fontSize = 22.sp, fontWeight = FontWeight.Medium)',
        'Text("Ae布局", color = Am.Navy, fontSize = 22.sp, fontWeight = FontWeight.Medium)',
        "replace visible AM home title",
    )
    home.write_text(home_source, encoding="utf-8")

    about = root / "shared/kotlin/app/absentmotion/ui/home/AboutScreen.kt"
    about_source = about.read_text(encoding="utf-8")
    about_source = replace_once(
        about_source,
        'Text("AbsentMotion", color = Am.Navy, fontSize = 26.sp, fontWeight = FontWeight.Bold)',
        'Text("Ae布局", color = Am.Navy, fontSize = 26.sp, fontWeight = FontWeight.Bold)',
        "replace visible AM About title",
    )
    about.write_text(about_source, encoding="utf-8")

    adaptive = root / "shared/kotlin/app/absentmotion/ui/adaptive/Adaptive.kt"
    adaptive_source = adaptive.read_text(encoding="utf-8")
    old_logo = '''private val LogoOrange = Color(0xFFFF5A36)

private val LogoMark: ImageVector = ImageVector.Builder("AbsentMotionLogo", 108.dp, 108.dp, 108f, 108f).apply {
    listOf(
        "M31.447,45.792 A24,24 0 0 1 74.785,42",
        "M44.238,75.925 A24,24 0 0 1 30.131,56.509",
        "M64.521,75.571 A24,24 0 0 1 54.838,77.985",
    ).forEach { addPath(addPathNodes(it), stroke = SolidColor(Color.White), strokeLineWidth = 7f, strokeLineCap = StrokeCap.Round) }
    addPath(addPathNodes("M69.412,68.776 a3.5,3.5 0 1 0 7,0 a3.5,3.5 0 1 0 -7,0 z"), fill = SolidColor(Color.White))
    addPath(addPathNodes("M47,54 a7,7 0 1 0 14,0 a7,7 0 1 0 -14,0 z"), fill = SolidColor(Color.White))
}.build()

@Composable
fun AppLogo(size: Dp, modifier: Modifier = Modifier) {
    Box(modifier.size(size).clip(RoundedCornerShape(size * 0.22f)).background(LogoOrange)) {
        Image(LogoMark, null, Modifier.fillMaxSize())
    }
}'''
    new_logo = '''@Composable
fun AppLogo(size: Dp, modifier: Modifier = Modifier) {
    Image(
        painter = painterResource(app.absentmotion.R.drawable.ic_launcher_foreground),
        contentDescription = null,
        modifier = modifier.size(size).clip(RoundedCornerShape(size * 0.22f)),
    )
}'''
    adaptive_source = replace_once(adaptive_source, old_logo, new_logo, "replace built-in AbsentMotion logo with Ae launcher asset")
    adaptive_source = adaptive_source.replace("import androidx.compose.ui.graphics.SolidColor\n", "")
    adaptive_source = adaptive_source.replace("import androidx.compose.ui.graphics.StrokeCap\n", "")
    adaptive_source = adaptive_source.replace("import androidx.compose.ui.graphics.vector.ImageVector\n", "")
    adaptive_source = adaptive_source.replace("import androidx.compose.ui.graphics.vector.addPathNodes\n", "")
    if "import androidx.compose.ui.res.painterResource\n" not in adaptive_source:
        adaptive_source = adaptive_source.replace("import androidx.compose.ui.Modifier\n", "import androidx.compose.ui.Modifier\nimport androidx.compose.ui.res.painterResource\n", 1)
    adaptive.write_text(adaptive_source, encoding="utf-8")
    icon_source = build_assets / "assets/ae-avatar.png"
    if not icon_source.is_file():
        raise SystemExit(f"Missing Ae icon asset: {icon_source}")

    # The Android launcher name is the user-visible application identity.
    gradle = root / "android/build.gradle.kts"
    s = gradle.read_text(encoding="utf-8")
    s = replace_once(
        s,
        'manifestPlaceholders["appLabel"] = if (testCopy) "AbsentMotion Test" else "AbsentMotion"',
        'manifestPlaceholders["appLabel"] = if (testCopy) "Ae布局 Test" else "Ae布局"',
        "replace Android launcher application label",
    )
    gradle.write_text(s, encoding="utf-8")

    # Rebrand user-facing copy while preserving source/license statements,
    # package/file paths, and the original source project identity in About.
    protected_ids = {
        "about_independent_note",
        "about_compatibility_note",
    }
    for strings in sorted((root / "shared/res").glob("values*/strings.xml")):
        content = strings.read_text(encoding="utf-8")
        def rebrand(match: re.Match[str]) -> str:
            name, body = match.group(1), match.group(2)
            if name in protected_ids or name.startswith("about_"):
                return match.group(0)
            if any(token in body for token in ("Documents/AbsentMotion", "Music/AbsentMotion", "absentmotion.com", "com.absentmotion")):
                return match.group(0)
            updated = body.replace("AbsentMotion", "Ae布局")
            return f'<string name="{name}">{updated}</string>'
        updated = re.sub(r'<string name="([^"]+)">(.*?)</string>', rebrand, content, flags=re.DOTALL)
        if updated != content:
            strings.write_text(updated, encoding="utf-8")

    # Keep Android's adaptive-icon resource name, replace only its artwork.
    old_vector = root / "android/src/main/res/drawable/ic_launcher_foreground.xml"
    if old_vector.exists():
        old_vector.unlink()
    icon_dir = root / "android/src/main/res/drawable-nodpi"
    icon_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(icon_source, icon_dir / "ic_launcher_foreground.png")
    print("Rebranded Android UI strings and installed Ae launcher artwork; source/license notices remain attributed.")

def main() -> None:
    root_value = os.environ.get("ABSENTMOTION_DIR")
    if not root_value:
        raise SystemExit("ABSENTMOTION_DIR must point to the pinned AbsentMotion checkout.")
    root = Path(root_value).resolve()
    for required in (
        root / "LICENSE",
        root / "shared/kotlin/app/absentmotion/ui/home/HomeScreen.kt",
        root / "shared/kotlin/app/absentmotion/ui/home/HomeImport.kt",
        root / "android/src/main/kotlin/app/absentmotion/MainActivity.kt",
    ):
        if not required.is_file():
            raise SystemExit(f"Missing expected AbsentMotion Android source: {required}")
    patch_home_screen(root)
    patch_home_import(root)
    patch_main_activity(root)
    patch_strings(root)
    patch_branding_and_icon(root)


if __name__ == "__main__":
    main()
