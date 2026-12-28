#!/usr/bin/env python3
"""Expose the shared Nova visual-effect metadata in CapCraft without inventing WGSL packages.

This importer deliberately creates a browser-only metadata asset. CapCraft's
concat-effects loader requires a real, validated WGSL backend for every visual
package; pending rows must never be inserted into that executable catalogue.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

DISPLAY_SOURCE_TAG = r"(?:Nova|开源|第三方|移植|版权|授权|来源|open[\s-]*source|third[\s-]*party|ported|copyright|licen[cs]e)"
DISPLAY_BRACKET_PREFIX = re.compile(rf"^\s*[\(\[（【]\s*{DISPLAY_SOURCE_TAG}\s*[\)\]）】]\s*", re.IGNORECASE)
DISPLAY_BRACKET_SUFFIX = re.compile(rf"\s*[\(\[（【]\s*{DISPLAY_SOURCE_TAG}\s*[\)\]）】]\s*$", re.IGNORECASE)
DISPLAY_PREFIX = re.compile(rf"^\s*{DISPLAY_SOURCE_TAG}\s*(?:[·:：|—–-]\s*|\s+)", re.IGNORECASE)
DISPLAY_SUFFIX = re.compile(rf"\s*[·:：|—–-]\s*{DISPLAY_SOURCE_TAG}\s*$", re.IGNORECASE)


def clean_effect_display_label(value: object, fallback: str | None = None) -> str:
    """Keep formal display names/categories free of provenance badges."""
    label = str(value or "").strip()
    for _ in range(5):
        previous = label
        label = DISPLAY_BRACKET_PREFIX.sub("", label)
        label = DISPLAY_BRACKET_SUFFIX.sub("", label)
        label = DISPLAY_PREFIX.sub("", label)
        label = DISPLAY_SUFFIX.sub("", label)
        label = re.sub(r"\s+", " ", label).strip(" \t·:：|—–-")
        if label == previous:
            break
    if not label or re.fullmatch(DISPLAY_SOURCE_TAG, label, re.IGNORECASE):
        if fallback:
            return fallback
        raise ValueError(f"effect display label contains only a provenance tag: {value!r}")
    return label


MARKER = "// NOVA_SHARED_EFFECT_CATALOG_V3"
UI_RELATIVE = Path(
    "src/crates/capcraft-android/android/app/src/main/java/"
    "io/github/artcraftandroid/capcraft/ui/editor/panels/Pickers.kt"
)
ASSET_RELATIVE = Path(
    "src/crates/capcraft-android/android/app/src/main/assets/effects/"
    "nova-effects-catalog.json"
)
REPORT_NAME = "NOVA-EFFECTS-CAPCRAFT-IMPORT-REPORT.json"


def patch_adjustable_parameter_list(source: str) -> str:
    """Keep every scalar knob reachable in CapCraft's own scrollable Adjust panel."""
    old = "internal fun adjustable(p: PackageInfo) = p.params.filter { it.max > it.min && it.max < 1e6 }.take(4)"
    new = "internal fun adjustable(p: PackageInfo) = p.params.filter { it.max > it.min && it.max < 1e6 }"
    if old in source:
        return source.replace(old, new, 1)
    if new in source:
        return source
    raise SystemExit("CapCraft native adjustable-parameter contract changed; refusing to truncate or silently skip controls")


def patch_picker(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    original = source
    source = patch_adjustable_parameter_list(source)
    # Migrate the previous catalogue UI in place: remove the visible source badge
    # while preserving the existing native picker integration.
    if "NOVA_SHARED_EFFECT_CATALOG_V2" in source and "NOVA_SHARED_EFFECT_CATALOG_V3" not in source:
        old_badge = '''                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("NOVA", style = Type.BodyStrong.copy(color = Color.White, fontSize = 17.sp))
                            Text(
                                if (adapter != null) "兼容实现" else "待接入",
                                style = Type.Small.copy(color = Color.White, fontSize = 11.sp),
                            )
                        }'''
        new_badge = '''                        if (adapter == null) {
                            Text("暂不可用", style = Type.Small.copy(color = Color.White, fontSize = 11.sp))
                        }'''
        if old_badge in source:
            source = source.replace(old_badge, new_badge, 1)
        elif 'Text("NOVA"' in source or "兼容实现" in source or "待接入" in source:
            raise SystemExit("CapCraft source badge block changed; refusing to leave a source label visible")
        source = source.replace("NOVA_SHARED_EFFECT_CATALOG_V2", "NOVA_SHARED_EFFECT_CATALOG_V3")
        path.write_text(source, encoding="utf-8")
        return
    if "NOVA_SHARED_EFFECT_CATALOG_V3" in source:
        if source != original:
            path.write_text(source, encoding="utf-8")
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
    val adapterId: String?,
)

/** NOVA_SHARED_EFFECT_CATALOG_V3: matched cards route into CapCraft native WGSL packages. */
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
                        adapterId = item.optString("adapter_id").takeIf { it.isNotBlank() },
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
                val adapter = item.adapterId?.let { adapterId -> all.firstOrNull { it.id == adapterId } }
                GridTile(
                    item.name,
                    adapter != null && current == adapter.id,
                    onClick = {
                        if (adapter != null) apply(adapter)
                        else vm.message = "该效果当前暂不可用。"
                    },
                ) {
                    Box(
                        Modifier.fillMaxSize().background(tileBrush(item.id)),
                        contentAlignment = Alignment.Center,
                    ) {
                        if (adapter == null) {
                            Text("暂不可用", style = Type.Small.copy(color = Color.White, fontSize = 11.sp))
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

    crosswalk_path = Path(__file__).with_name("nova-native-cleanroom-crosswalk.json")
    crosswalk_data = json.loads(crosswalk_path.read_text(encoding="utf-8"))
    crosswalk = {str(row.get("source_id", "")): row for row in crosswalk_data.get("entries", [])}
    if len(crosswalk) != len(crosswalk_data.get("entries", [])):
        raise SystemExit("Nova native crosswalk contains duplicate source IDs")

    package_root = capcraft / "src/crates/concat-effects/packages"
    batch_report_path = capcraft / "NOVA-NATIVE-BATCH-IMPORT-REPORT.json"
    generated_packages: dict[str, str] = {}
    if batch_report_path.is_file():
        batch_report = json.loads(batch_report_path.read_text(encoding="utf-8"))
        for row in batch_report.get("capcraft_packages", []):
            source_id = str(row.get("source_id", "")).strip()
            package_id = str(row.get("package_id", "")).strip()
            package_dir = package_root / package_id
            if not source_id or not package_id or not (package_dir / "effect.toml").is_file() or not (package_dir / "effect.wgsl").is_file():
                raise SystemExit(f"SkSL/Naga batch package report references a missing native WGSL package: {row!r}")
            if source_id in generated_packages:
                raise SystemExit(f"Duplicate generated WGSL package route for Nova ID: {source_id}")
            manifest_text = (package_dir / "effect.toml").read_text(encoding="utf-8")
            effect_section = re.search(r"(?ms)^\[effect\]\s*(.*?)(?=^\[|\Z)", manifest_text)
            effect_id = re.search(r'(?m)^id\s*=\s*"([^"]+)"', effect_section.group(1)) if effect_section else None
            if not effect_id or effect_id.group(1) != package_id:
                raise SystemExit(f"Generated WGSL package manifest ID mismatch: {package_id}")
            generated_packages[source_id] = package_id

    seen: set[str] = set()
    browser_entries = []
    linked_adapters: list[str] = []
    generated_adapter_ids: list[str] = []
    for item in entries:
        source_id = str(item.get("source_id") or "")
        if not source_id or source_id in seen:
            raise SystemExit(f"Missing or duplicate Nova source ID: {source_id!r}")
        seen.add(source_id)
        category = str(item.get("category_label") or "").strip()
        name = str(item.get("name_zh") or item.get("name") or "").strip()
        category = clean_effect_display_label(category, "其他")
        name = clean_effect_display_label(name)
        if not category or not name:
            raise SystemExit(f"{source_id}: missing localized browser name/category")
        mapping = crosswalk.get(source_id)
        display_name = str(mapping.get("name_zh") if mapping else name).strip()
        display_name = re.sub(r"^Nova\s*[·:：-]\s*", "", display_name, flags=re.IGNORECASE)
        adapter_id = None
        adapter_package = None
        generated_adapter = False
        if mapping:
            adapter_id = str(mapping.get("adapter_package_id") or "")
            package_dir = package_root / adapter_id
            if not adapter_id or not (package_dir / "effect.toml").is_file() or not (package_dir / "effect.wgsl").is_file():
                raise SystemExit(f"{source_id}: mapped native CapCraft WGSL package is missing: {package_dir}")
            adapter_package = adapter_id
            linked_adapters.append(source_id)
        elif source_id in generated_packages:
            adapter_id = generated_packages[source_id]
            package_dir = package_root / adapter_id
            adapter_package = adapter_id
            generated_adapter = True
            generated_adapter_ids.append(source_id)
        browser_entries.append({
            "id": str(item.get("id") or source_id),
            "name": display_name,
            "category": category,
            "source_id": source_id,
            "aliases": list(dict.fromkeys(
                [str(x) for x in item.get("aliases", []) if x] +
                [str(item.get("source_name") or ""), source_id]
            ))[:40],
            "parameter_count": len(item.get("params", [])),
            "implementation": str(item.get("source_implementation") or ""),
            "adapter_id": adapter_package,
            "compatibility_license": (
                str(mapping.get("capcraft_license") or "MIT") if mapping
                else None if generated_adapter else None
            ),
            "compatibility_kind": (
                str(mapping.get("compatibility_kind") or "kadro-mit-clean-room") if mapping
                else "skia-sksl-compiled-naga-wgsl-translation" if generated_adapter
                else None
            ),
            "status": "compatible" if adapter_package else "pending",
            "availability_note": "可用" if adapter_package else "暂不可用",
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

    all_linked = linked_adapters + generated_adapter_ids
    pending_entries = len(browser_entries) - len(all_linked)
    report = {
        "source_entries": len(entries),
        "excluded_nonvisual_controllers": len(excluded),
        "unique_source_ids": len(seen),
        "browser_entries": len(browser_entries),
        "categories": len({item["category"] for item in browser_entries}),
        "native_wgsl_adapter_links": len(all_linked),
        "native_wgsl_adapter_source_ids": all_linked,
        "metadata_only_effects": pending_entries,
        "new_wgsl_packages_created": len(generated_adapter_ids),
        "generated_wgsl_source_ids": generated_adapter_ids,
        "reused_native_wgsl_packages": len(linked_adapters),
        "asset": ASSET_RELATIVE.as_posix(),
        "status": "mixed: curated packages and SkSL/Naga-validated native translations are executable; unmatched rows remain blocked",
    }
    (capcraft / REPORT_NAME).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
