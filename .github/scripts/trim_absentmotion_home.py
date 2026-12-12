#!/usr/bin/env python3
"""Trim the AbsentMotion home navigation without touching its native editor."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_AM_HOME_TRIM_V2"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source and old not in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source match, found {count}")
    return source.replace(old, new, 1)


def patch_home(root: Path) -> None:
    path = root / "shared/kotlin/app/absentmotion/ui/home/HomeScreen.kt"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        print("AbsentMotion home trim already applied.")
        return

    source = replace_once(
        source,
        "private var lastPage = 0",
        "private var lastPage = 0 // " + MARKER,
        "pin home navigation to the Projects page",
    )

    old_bar_items = """            Box(Modifier.weight(1f), contentAlignment = Alignment.TopCenter) {
                BarItem(stringResource(R.string.home_tab_projects), if (page == 0) HomeIcons.ProjectsTab else HomeIcons.ProjectsTabOff, held && page == 0) { onPage(0) }
            }
            Box(Modifier.weight(1f), contentAlignment = Alignment.TopCenter) {
                BarItem(stringResource(R.string.home_tab_community), if (page == 3) HomeIcons.CommunityTabOn else HomeIcons.CommunityTab, held && page == 3) { onPage(3) }
            }
            Spacer(Modifier.width(56.dp))
            Box(Modifier.weight(1f), contentAlignment = Alignment.TopCenter) {
                BarItem(stringResource(R.string.home_tab_templates), if (page == 1) HomeIcons.TemplatesTabOn else HomeIcons.TemplatesTab, held && page == 1) { onPage(1) }
            }
            Box(Modifier.weight(1f), contentAlignment = Alignment.TopCenter) {
                if (tools) BarItem(stringResource(R.string.home_tab_tools), if (page == 2) HomeIcons.ToolsTabOn else HomeIcons.ToolsTab, held && page == 2) { onPage(2) }
            }"""
    new_bar_items = """            // """ + MARKER + """: retain only Projects and the existing New Project action.
            Box(Modifier.weight(1f), contentAlignment = Alignment.TopCenter) {
                BarItem(stringResource(R.string.home_tab_projects), HomeIcons.ProjectsTab, held) { onPage(0) }
            }
            Spacer(Modifier.width(56.dp))"""
    source = replace_once(source, old_bar_items, new_bar_items, "remove Community/Templates/Tools home tabs")

    old_pages = """                if (page == 3) CommunityTab(fill, engine) { onImportFile(Uri.fromFile(it)) }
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
    new_pages = """                // """ + MARKER + """: native Projects library remains the only home destination.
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
                )"""
    source = replace_once(source, old_pages, new_pages, "remove Community/Templates/Tools home pages")

    old_bar_slide = """        return when {
            at < side / 2f -> 0
            at < side -> 3
            at <= side + gap -> null
            at < side + gap + side / 2f -> 1
            tools -> 2
            else -> null
        }"""
    source = replace_once(
        source, old_bar_slide,
        "        return 0 // " + MARKER + ": horizontal navigation cannot open removed pages.",
        "disable swipe navigation to removed home pages",
    )

    source = replace_once(
        source,
        "    dropEnabled: Boolean = true,\n) {",
        "    dropEnabled: Boolean = true,\n    onSwitchLayout: (String) -> Unit = {},\n) {",
        "expose native AM home layout switch callback",
    )
    source = replace_once(
        source,
        "    var chosen by remember { mutableStateOf<Set<String>>(emptySet()) }",
        "    var chosen by remember { mutableStateOf<Set<String>>(emptySet()) }\n"
        "    var layoutSwitchOpen by remember { mutableStateOf(false) }",
        "add native layout switch dialog state",
    )

    source = replace_once(
        source,
        'Text("AbsentMotion", color = Am.Navy, fontSize = 22.sp, fontWeight = FontWeight.Medium)',
        'Text("Ae×am", Modifier.clickable { layoutSwitchOpen = true }, color = Am.Navy, fontSize = 22.sp, fontWeight = FontWeight.Medium)',
        "make Ae×am header open the native layout switch",
    )
    source = replace_once(
        source,
        "            Text(\"Ae×am\", Modifier.clickable { layoutSwitchOpen = true }, color = Am.Navy, fontSize = 22.sp, fontWeight = FontWeight.Medium)\n"
        "        }\n"
        "        AnimatedVisibility(\n"
        "            !searching,\n"
        "            Modifier.align(Alignment.CenterEnd).padding(end = 50.dp),",
        "            Text(\"Ae×am\", Modifier.clickable { layoutSwitchOpen = true }, color = Am.Navy, fontSize = 22.sp, fontWeight = FontWeight.Medium)\n"
        "        }\n"
        "        if (layoutSwitchOpen) AlertDialog(\n"
        "            onDismissRequest = { layoutSwitchOpen = false },\n"
        "            title = { Text(\"切换布局\") },\n"
        "            text = { Column {\n"
        "                Text(\"Ae 布局\", Modifier.fillMaxWidth().clickable { layoutSwitchOpen = false; onSwitchLayout(\"Ae\") }.padding(12.dp))\n"
        "                Text(\"CapCraft 布局\", Modifier.fillMaxWidth().clickable { layoutSwitchOpen = false; onSwitchLayout(\"CapCraft\") }.padding(12.dp))\n"
        "                Text(\"NV 布局（开发中）\", Modifier.fillMaxWidth().padding(12.dp), color = Am.Navy.copy(alpha = 0.45f))\n"
        "                Text(\"Nova Editor（开发中）\", Modifier.fillMaxWidth().padding(12.dp), color = Am.Navy.copy(alpha = 0.45f))\n"
        "            } },\n"
        "            confirmButton = { Text(\"取消\", Modifier.clickable { layoutSwitchOpen = false }.padding(12.dp)) },\n"
        "        )\n"
        "        AnimatedVisibility(\n"
        "            !searching,\n"
        "            Modifier.align(Alignment.CenterEnd).padding(end = 50.dp),",
        "add native Ae/AM/CapCraft layout selector while keeping unfinished layouts disabled",
    )

    # The editor implementation is deliberately outside this patch.
    if "CommunityTab(fill" in source or "TemplatesTab(version" in source or "ToolsTab(fill" in source:
        raise SystemExit("A removed home destination is still reachable in HomeScreen.")
    if MARKER not in source:
        raise SystemExit("Home trim marker missing after patch.")
    if 'onSwitchLayout("Ae")' not in source or 'onSwitchLayout("CapCraft")' not in source:
        raise SystemExit("The native AM home layout selector is missing Ae or CapCraft return actions.")
    path.write_text(source, encoding="utf-8")
    print("Patched native AbsentMotion home navigation; editor/timeline source was not modified.")



def patch_cyclic_curve_chips(root: Path) -> None:
    path = root / "shared/kotlin/app/absentmotion/ui/editor/panels/EasingPanel.kt"
    source = path.read_text(encoding="utf-8")
    marker = "AE_AM_REMOVE_DUPLICATE_CYCLIC_CHIPS_V1"
    if marker in source:
        print("Duplicate cyclic Repeat/Ping-Pong chips already removed.")
        return
    old = """        if (easing.type == "cyclic") {
            val crest = easing.p.getOrNull(2) ?: 0.5f
            Row(Modifier.align(Alignment.TopEnd).padding(8.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                RampChip(stringResource(R.string.loop_repeat), true, crest >= 0.9f) { state.setEasing(easing.with(2, 1f)) }
                RampChip(stringResource(R.string.loop_ping_pong), true, crest < 0.9f) { state.setEasing(easing.with(2, 0.5f)) }
            }
        }"""
    if source.count(old) != 1:
        raise SystemExit(f"Remove cyclic curve chips: expected exactly one Repeat/Ping-Pong row, found {source.count(old)}")
    source = source.replace(old, "        // " + marker + ": hide the duplicate Repeat/Ping-Pong chips; keep native cyclic easing.", 1)
    if "RampChip(stringResource(R.string.loop_repeat)" in source or "RampChip(stringResource(R.string.loop_ping_pong)" in source:
        raise SystemExit("The duplicate cyclic Repeat/Ping-Pong chips are still present.")
    if "state.setEasing(live[grabbed].moved(u, v), HANDLE_KEY)" not in source:
        raise SystemExit("The native graph-handle editing path was unexpectedly removed.")
    path.write_text(source, encoding="utf-8")
    print("Removed only the duplicate cyclic Repeat/Ping-Pong chips; native easing behavior remains.")


def patch_activity_return(root: Path) -> None:
    path = root / "android/src/main/kotlin/app/absentmotion/MainActivity.kt"
    source = path.read_text(encoding="utf-8")
    marker = "AE_AM_LAYOUT_RETURN_V1"
    if marker in source:
        print("AbsentMotion host layout return is already wired.")
        return
    source = replace_once(
        source,
        "                                dropEnabled = projectLinkInput == null && editingTemplate == null && exportingFromList == null && !opening,\n",
        "                                dropEnabled = projectLinkInput == null && editingTemplate == null && exportingFromList == null && !opening,\n"
        "                                onSwitchLayout = ::returnToHostLayout,\n",
        "wire AM home layout selector to Activity result",
    )
    source = replace_once(
        source,
        '    @Suppress("OVERRIDE_DEPRECATION", "DEPRECATION")\n    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {',
        "    // " + marker + "\n"
        "    private fun returnToHostLayout(layout: String) {\n"
        "        if (layout != \"Ae\" && layout != \"CapCraft\") return\n"
        "        setResult(RESULT_OK, Intent().putExtra(\"ae.layout.request\", layout))\n"
        "        finish()\n"
        "    }\n\n"
        '    @Suppress("OVERRIDE_DEPRECATION", "DEPRECATION")\n    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {',
        "add AM host layout Activity result",
    )
    if "onSwitchLayout = ::returnToHostLayout" not in source or 'setResult(RESULT_OK, Intent().putExtra("ae.layout.request", layout))' not in source:
        raise SystemExit("AM home layout selector is not connected to the host Activity result.")
    path.write_text(source, encoding="utf-8")
    print("Wired AM home layout selection to return Ae/CapCraft results to the host Activity.")


def main() -> None:
    root_value = os.environ.get("ABSENTMOTION_DIR")
    if not root_value:
        raise SystemExit("ABSENTMOTION_DIR must point to the pinned AbsentMotion checkout.")
    root = Path(root_value).resolve()
    if not (root / "LICENSE").is_file():
        raise SystemExit("AbsentMotion source checkout is incomplete or missing its licence.")
    patch_home(root)
    patch_cyclic_curve_chips(root)
    patch_activity_return(root)


if __name__ == "__main__":
    main()
