#!/usr/bin/env python3
"""Apply narrow AM packaging trims and the sole permitted cyclic-curve chip edit."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_AM_HOME_TRIM_V1"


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
        'Text("AbsentMotion", color = Am.Navy, fontSize = 22.sp, fontWeight = FontWeight.Medium)',
        'Text("Ae×am", color = Am.Navy, fontSize = 22.sp, fontWeight = FontWeight.Medium)',
        "use Ae×am in the native AM home header",
    )

    # The editor implementation is deliberately outside this patch.
    if "CommunityTab(fill" in source or "TemplatesTab(version" in source or "ToolsTab(fill" in source:
        raise SystemExit("A removed home destination is still reachable in HomeScreen.")
    if "AE_AM_HOME_TRIM_V1" not in source:
        raise SystemExit("Home trim marker missing after patch.")
    path.write_text(source, encoding="utf-8")
    print("Patched native AbsentMotion home navigation; editor/timeline source was not modified.")



# This function is the single owner of the two-chip editor change; AAR preparation must not edit EasingPanel.kt.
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

def main() -> None:
    root_value = os.environ.get("ABSENTMOTION_DIR")
    if not root_value:
        raise SystemExit("ABSENTMOTION_DIR must point to the pinned AbsentMotion checkout.")
    root = Path(root_value).resolve()
    if not (root / "LICENSE").is_file():
        raise SystemExit("AbsentMotion source checkout is incomplete or missing its licence.")
    # The native editor build uses editor-only mode: its editing page must remain
    # byte-for-byte upstream except for the two explicitly removed cyclic chips.
    if os.environ.get("ABSENTMOTION_EDITOR_ONLY") == "1":
        patch_cyclic_curve_chips(root)
        return
    patch_home(root)
    patch_cyclic_curve_chips(root)


if __name__ == "__main__":
    main()
