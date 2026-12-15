#!/usr/bin/env python3
"""Expose the shared Nova visual-effect metadata in CapCraft without inventing WGSL packages.

This importer deliberately creates a browser-only metadata asset. CapCraft's
concat-effects loader requires a real, validated WGSL backend for every visual
package; pending rows must never be inserted into that executable catalogue.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

MARKER = "// NOVA_SHARED_EFFECT_CATALOG_V1"
UI_RELATIVE = Path(
    "src/crates/capcraft-android/android/app/src/main/java/"
    "io/github/artcraftandroid/capcraft/ui/editor/panels/Pickers.kt"
)
ASSET_RELATIVE = Path(
    "src/crates/capcraft-android/android/app/src/main/assets/effects/"
    "nova-effects-catalog.json"
)
REPORT_NAME = "NOVA-EFFECTS-CAPCRAFT-IMPORT-REPORT.json"


def patch_picker(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    # The Kotlin source uses a KDoc marker; match the token, not its comment prefix.
    if "NOVA_SHARED_EFFECT_CATALOG_V1" in source:
        return
    if MARKER not in source:
        anchor = """private object PackageCache {
    private val map = HashMap<String, List<PackageInfo>>()"""
        helper = '''private data class NovaEffectCard(
    val id: String,
    val name: String,
    val category: String,
    val sourceId: String,
    val aliases: List<String>,
    val parameterCount: Int,
    val implementation: String,
)

/** NOVA_SHARED_EFFECT_CATALOG_V1: metadata cards are browseable, never executable. */
@Composable
private fun rememberNovaEffectCards(): List<NovaEffectCard> {
    val context = androidx.compose.ui.platform.LocalContext.current
    val cards by produceState<List<NovaEffectCard>>(emptyList(), context) {
        value = withContext(Threads.thumbnails) {
            runCatching {
                val root = context.assets.open("effects/nova-effects-catalog.json")
                    .bufferedReader(Charsets.UTF_8).use { JSONObject(it.readText()) }
                val entries = root.optJSONArray("entries") ?: JSONArray()
                List(entries.length()) { index ->
                    val item = entries.getJSONObject(index)
                    val aliases = item.optJSONArray("aliases") ?: JSONArray()
                    NovaEffectCard(
                        id = item.optString("id"),
                        name = item.optString("name"),
                        category = item.optString("category"),
                        sourceId = item.optString("source_id"),
                        aliases = List(aliases.length()) { aliases.optString(it) }.filter { it.isNotBlank() },
                        parameterCount = item.optInt("parameter_count"),
                        implementation = item.optString("implementation"),
                    )
                }
            }.getOrDefault(emptyList())
        }
    }
    return cards
}

'''
        if anchor not in source:
            raise SystemExit("CapCraft PackageCache insertion anchor changed")
        source = source.replace(anchor, helper + anchor, 1)

    old_categories = '''    val categories = remember(all) { listOf("All") + all.map { it.category }.distinct() }
    var category by remember { mutableIntStateOf(0) }'''
    new_categories = '''    val novaEffects = if (kind == "effect") rememberNovaEffectCards() else emptyList()
    val categories = remember(all, novaEffects) {
        listOf("All") + (all.map { it.category } + novaEffects.map { it.category }).distinct()
    }
    var category by remember { mutableIntStateOf(0) }'''
    if new_categories not in source:
        if old_categories not in source:
            raise SystemExit("CapCraft effect category anchor changed")
        source = source.replace(old_categories, new_categories, 1)

    old_shown = '''    val shown = when {
        query.isNotBlank() -> all.filter { it.name.contains(query.trim(), ignoreCase = true) }
        keptTab -> all.filter { it.id in kept }
        category == 0 -> all
        else -> all.filter { it.category == categories.getOrNull(category) }
    }'''
    new_shown = '''    val shown = when {
        query.isNotBlank() -> all.filter { it.name.contains(query.trim(), ignoreCase = true) }
        keptTab -> all.filter { it.id in kept }
        category == 0 -> all
        else -> all.filter { it.category == categories.getOrNull(category) }
    }
    val novaShown = when {
        kind != "effect" || keptTab -> emptyList()
        query.isNotBlank() -> novaEffects.filter { item ->
            val term = query.trim()
            item.name.contains(term, ignoreCase = true) ||
                item.sourceId.contains(term, ignoreCase = true) ||
                item.aliases.any { it.contains(term, ignoreCase = true) }
        }
        category == 0 -> novaEffects
        else -> novaEffects.filter { it.category == categories.getOrNull(category) }
    }'''
    if new_shown not in source:
        if old_shown not in source:
            raise SystemExit("CapCraft effect filtering anchor changed")
        source = source.replace(old_shown, new_shown, 1)

    old_grid = "ChoiceGrid(shown.size + none, Modifier.weight(1f)) { i ->"
    new_grid = "ChoiceGrid(shown.size + novaShown.size + none, Modifier.weight(1f)) { i ->"
    if new_grid not in source:
        if old_grid not in source:
            raise SystemExit("CapCraft ChoiceGrid size anchor changed")
        source = source.replace(old_grid, new_grid, 1)

    old_tile_branch = '''            } else {
                val p = shown[i - none]
                // a chosen effect with settings of its own offers Adjust on its tile
                val adjustable = kind == "effect" && onClip && current == p.id && adjustable(p).isNotEmpty()
                GridTile(
                    p.name,
                    current == p.id,
                    onClick = { if (adjustable) adjusting = true else apply(p) },
                    onLongClick = if (keepable) ({ keep(p) }) else null,
                ) {
                    if (kind == "audio") {
                        Box(Modifier.fillMaxSize().background(tileBrush(p.id)), contentAlignment = Alignment.Center) {
                            Glyph(LucideIcons.AudioWaveform, Color(0xCCFFFFFF), size = 26.dp)
                        }
                    } else {
                        PreviewTile(vm, p.id)
                    }
                    if (p.id in kept) KeptMark()
                    if (adjustable) {
                        Column(
                            Modifier.fillMaxSize().background(Color(0x99000000)),
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.Center,
                        ) {
                            Glyph(LucideIcons.SlidersHorizontal, Color.White, size = 20.dp)
                            Text("Adjust", style = Type.Small.copy(color = Color.White, fontSize = 12.sp))
                        }
                    }
                }
            }'''
    new_tile_branch = '''            } else if (i - none < shown.size) {
                val p = shown[i - none]
                // a chosen effect with settings of its own offers Adjust on its tile
                val adjustable = kind == "effect" && onClip && current == p.id && adjustable(p).isNotEmpty()
                GridTile(
                    p.name,
                    current == p.id,
                    onClick = { if (adjustable) adjusting = true else apply(p) },
                    onLongClick = if (keepable) ({ keep(p) }) else null,
                ) {
                    if (kind == "audio") {
                        Box(Modifier.fillMaxSize().background(tileBrush(p.id)), contentAlignment = Alignment.Center) {
                            Glyph(LucideIcons.AudioWaveform, Color(0xCCFFFFFF), size = 26.dp)
                        }
                    } else {
                        PreviewTile(vm, p.id)
                    }
                    if (p.id in kept) KeptMark()
                    if (adjustable) {
                        Column(
                            Modifier.fillMaxSize().background(Color(0x99000000)),
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.Center,
                        ) {
                            Glyph(LucideIcons.SlidersHorizontal, Color.White, size = 20.dp)
                            Text("Adjust", style = Type.Small.copy(color = Color.White, fontSize = 12.sp))
                        }
                    }
                }
            } else {
                val item = novaShown[i - none - shown.size]
                GridTile(
                    item.name,
                    false,
                    onClick = { vm.message = "该效果已收录，渲染器尚未接入，暂不可应用。" },
                ) {
                    Box(
                        Modifier.fillMaxSize().background(tileBrush(item.id)),
                        contentAlignment = Alignment.Center,
                    ) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("NOVA", style = Type.BodyStrong.copy(color = Color.White, fontSize = 17.sp))
                            Text("待接入", style = Type.Small.copy(color = Color.White, fontSize = 11.sp))
                        }
                    }
                }
            }'''
    if new_tile_branch not in source:
        if old_tile_branch not in source:
            raise SystemExit("CapCraft effect tile insertion anchor changed")
        source = source.replace(old_tile_branch, new_tile_branch, 1)

    path.write_text(source, encoding="utf-8")


def main() -> int:
    capcraft = Path(os.environ["CAPCRAFT_DIR"]).resolve()
    shared_path = Path(os.environ["NOVA_CATALOG_JSON"]).resolve()
    if not shared_path.is_file():
        raise SystemExit(f"Shared Nova metadata catalogue missing: {shared_path}")

    shared = json.loads(shared_path.read_text(encoding="utf-8"))
    entries = shared.get("entries")
    excluded = shared.get("excluded_nonvisual_controllers", [])
    if not isinstance(entries, list) or len(entries) != 1991 or len(excluded) != 6:
        raise SystemExit(
            "Expected 1,991 visual effects plus six excluded non-visual controls; "
            f"got entries={len(entries) if isinstance(entries, list) else 'invalid'}, "
            f"excluded={len(excluded)}"
        )

    seen: set[str] = set()
    browser_entries = []
    for item in entries:
        source_id = str(item.get("source_id") or "")
        if not source_id or source_id in seen:
            raise SystemExit(f"Missing or duplicate Nova source ID: {source_id!r}")
        seen.add(source_id)
        category = str(item.get("category_label") or "").strip()
        name = str(item.get("name") or "").strip()
        if not category or not name:
            raise SystemExit(f"{source_id}: missing localized browser name/category")
        browser_entries.append({
            "id": str(item.get("id") or source_id),
            "name": name,
            "category": category,
            "source_id": source_id,
            "aliases": list(dict.fromkeys(
                [str(x) for x in item.get("aliases", []) if x] +
                [str(item.get("source_name") or ""), source_id]
            ))[:40],
            "parameter_count": len(item.get("params", [])),
            "implementation": str(item.get("source_implementation") or ""),
            "status": "pending",
        })

    if len(seen) != 1991:
        raise SystemExit(f"Expected 1,991 unique visual effects, found {len(seen)}")

    asset = capcraft / ASSET_RELATIVE
    asset.parent.mkdir(parents=True, exist_ok=True)
    asset.write_text(
        json.dumps(
            {"version": 1, "source": "shared Nova effect catalogue", "entries": browser_entries},
            ensure_ascii=False,
            separators=(",", ":"),
        ) + "\n",
        encoding="utf-8",
    )
    patch_picker(capcraft / UI_RELATIVE)

    report = {
        "source_entries": len(entries),
        "excluded_nonvisual_controllers": len(excluded),
        "unique_source_ids": len(seen),
        "browser_entries": len(browser_entries),
        "categories": len({item["category"] for item in browser_entries}),
        "executable_wgsl_packages_created": 0,
        "asset": ASSET_RELATIVE.as_posix(),
        "status": "metadata-only; not applicable until a native WGSL backend is separately implemented and validated",
    }
    (capcraft / REPORT_NAME).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
