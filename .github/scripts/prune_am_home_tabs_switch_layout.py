#!/usr/bin/env python3
"""Prune the three online/secondary AM home tabs and replace the home link row.

This patches the pinned Android app source, not a mock UI. Project/assets tabs,
project management, local file import, project editor, and the central new-project
action remain. Desktop import-link handling is intentionally left untouched.
"""
from __future__ import annotations

import os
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
    path.write_text(s, encoding="utf-8")
    print("Removed Community/Templates/Tools home routes and tabs; retained Projects/Assets and New Project.")


def patch_home_import(root: Path) -> None:
    path = root / "shared/kotlin/app/absentmotion/ui/home/HomeImport.kt"
    s = path.read_text(encoding="utf-8")
    s = replace_once(
        s,
        "stringResource(R.string.home_import_link_row)",
        "stringResource(R.string.home_switch_layout)",
        "rename home link button to layout switch",
    )
    path.write_text(s, encoding="utf-8")
    print("Home import link button label changed to layout switch.")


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


if __name__ == "__main__":
    main()
