#!/usr/bin/env python3
"""Remove source/license classification text from the effect About popover."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_EFFECT_ABOUT_NO_SOURCE_LABELS_V1"
LICENSE_LABEL = '            "EffectCraft built-in effect (MIT OR Apache-2.0)".to_string(),\n'
AM_MARKER = "AE_AM_EFFECT_DETAILS_NO_SOURCE_LABELS_V1"
AM_AUTHOR_LABEL = '            if (effect.author.isNotBlank()) Text(stringResource(R.string.added_effect_author, effect.author), color = Am.HomeMid)\n'
AM_LICENSE_LABEL = '            if (effect.licence.isNotBlank()) Text(effect.licence, color = Am.HomeMid)\n'


def patch_source(source: str) -> str:
    if MARKER in source:
        return source
    count = source.count(LICENSE_LABEL)
    if count != 1:
        raise SystemExit(
            "Effect About cleanup: expected exactly one built-in license/source label, "
            f"found {count}"
        )
    source = source.replace(LICENSE_LABEL, "", 1)
    anchor = "fn about_button("
    if source.count(anchor) != 1:
        raise SystemExit("Effect About cleanup: expected one about_button implementation")
    return source.replace(anchor, f"// {MARKER}\n{anchor}", 1)


def patch_am_details_source(source: str) -> str:
    if AM_MARKER in source:
        return source
    for label, description in ((AM_AUTHOR_LABEL, "author"), (AM_LICENSE_LABEL, "licence")):
        count = source.count(label)
        if count != 1:
            raise SystemExit(
                f"AM effect details cleanup: expected exactly one visible {description} row, found {count}"
            )
        source = source.replace(label, "", 1)
    anchor = "@Composable\ninternal fun AddedEffectDialogs("
    if source.count(anchor) != 1:
        raise SystemExit("AM effect details cleanup: AddedEffectDialogs anchor changed")
    return source.replace(anchor, f"// {AM_MARKER}\n" + anchor, 1)



AM_BROWSER_MARKER = "AE_AM_EFFECT_BROWSER_NO_SOURCE_LABELS_V1"
AM_BROWSER_HELPER = r'''
// AE_AM_EFFECT_BROWSER_NO_SOURCE_LABELS_V1
private const val AE_EFFECT_SOURCE_TAG_PATTERN =
    """(?:Nova|开源|第三方|移植|版权|授权|来源|open[\s-]*source|third[\s-]*party|ported|copyright|licen[cs]e)"""

private fun aeCleanEffectDisplayLabel(value: String): String {
    var label = value.trim()
    val bracketPrefix = Regex("""(?i)^\s*[\(\[（【]\s*$AE_EFFECT_SOURCE_TAG_PATTERN\s*[\)\]）】]\s*""")
    val bracketSuffix = Regex("""(?i)\s*[\(\[（【]\s*$AE_EFFECT_SOURCE_TAG_PATTERN\s*[\)\]）】]\s*$""")
    val prefix = Regex("""(?i)^\s*$AE_EFFECT_SOURCE_TAG_PATTERN\s*(?:[·:：|—–-]\s*|\s+)""")
    val suffix = Regex("""(?i)\s*[·:：|—–-]\s*$AE_EFFECT_SOURCE_TAG_PATTERN\s*$""")
    repeat(5) {
        val previous = label
        label = label.replace(bracketPrefix, "")
            .replace(bracketSuffix, "")
            .replace(prefix, "")
            .replace(suffix, "")
            .replace(Regex("""\s+"""), " ")
            .trim(' ', '\t', '·', ':', '：', '|', '—', '–', '-')
        if (label == previous) return label
    }
    return label
}

private fun aeCleanEffectDescription(value: String): String {
    val lowered = value.lowercase()
    val sourceNotices = listOf(
        "来源效果", "来源", "兼容映射", "授权", "逐像素", "仅供浏览",
        "nova effect catalogue", "nova ·", "third-party", "third party",
        "open-source", "open source", "ported", "copyright", "license", "licence",
        "开源", "第三方", "移植", "版权",
    )
    return if (sourceNotices.any { lowered.contains(it.lowercase()) || value.contains(it) }) "" else value.trim()
}
'''

def patch_am_browser_source(source: str) -> str:
    if AM_BROWSER_MARKER in source:
        return source

    replacements = (
        (
            "    val categoryNames = catalog.categories.toMap()",
            "    val categoryNames = catalog.categories.toMap().mapValues { (_, label) -> aeCleanEffectDisplayLabel(label) }",
            "category labels",
        ),
        (
            "    val heading = detail?.let { categoryNames[it.category] ?: it.name } ?: when {",
            "    val heading = detail?.let { categoryNames[it.category] ?: aeCleanEffectDisplayLabel(it.name) } ?: when {",
            "detail heading",
        ),
        (
            "                        val categoryName = catalog.categories.firstOrNull { it.first == effect.category }?.second",
            "                        val categoryName = catalog.categories.firstOrNull { it.first == effect.category }?.second?.let(::aeCleanEffectDisplayLabel)",
            "category menu label",
        ),
        (
            "        Text(preset?.name ?: effect.name, Modifier.fillMaxWidth().padding(top = 4.dp),",
            "        Text(aeCleanEffectDisplayLabel(preset?.name ?: effect.name), Modifier.fillMaxWidth().padding(top = 4.dp),",
            "effect tile name",
        ),
        (
            "                Text(effect.name, color = Am.OnDark, fontSize = 26.sp, fontWeight = FontWeight.Bold, maxLines = 2, overflow = TextOverflow.Ellipsis)",
            "                Text(aeCleanEffectDisplayLabel(effect.name), color = Am.OnDark, fontSize = 26.sp, fontWeight = FontWeight.Bold, maxLines = 2, overflow = TextOverflow.Ellipsis)",
            "detail title",
        ),
        (
            "                Text(effect.description, Modifier.padding(top = 4.dp), color = Am.OnDark, fontSize = 15.sp)",
            "                aeCleanEffectDescription(effect.description).takeIf { it.isNotBlank() }?.let { description ->\\n                    Text(description, Modifier.padding(top = 4.dp), color = Am.OnDark, fontSize = 15.sp)\\n                }",
            "detail description",
        ),
    )
    for old, new, label in replacements:
        count = source.count(old)
        if count != 1:
            raise SystemExit(f"AM effect browser cleanup: expected exactly one {label} anchor, found {count}")
        source = source.replace(old, new, 1)

    anchor = "@Composable\\nprivate fun EffectHero(catalog: EffectCatalog, effect: EffectDefinition) {"
    if source.count(anchor) != 1:
        raise SystemExit("AM effect browser cleanup: EffectHero insertion anchor changed")
    return source.replace(anchor, AM_BROWSER_HELPER + "\\n" + anchor, 1)


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    path = root / "crates/ui-egui/src/panels/effect_controls/panel.rs"
    if not root.is_dir() or not path.is_file():
        raise SystemExit(f"EFFECTCRAFT_DIR must point to EffectCraft source; missing {path}")
    original = path.read_text(encoding="utf-8")
    updated = patch_source(original)
    if updated != original:
        path.write_text(updated, encoding="utf-8")
    checked = path.read_text(encoding="utf-8")
    if LICENSE_LABEL.strip() in checked:
        raise SystemExit("Effect About cleanup failed: source/license label remains")
    if MARKER not in checked:
        raise SystemExit("Effect About cleanup failed: marker missing")

    am_root_value = os.environ.get("ABSENTMOTION_DIR", "").strip()
    if am_root_value:
        am_path = Path(am_root_value).resolve() / "shared/kotlin/app/absentmotion/ui/editor/effects/AddedEffectDialogs.kt"
        if not am_path.is_file():
            raise SystemExit(f"ABSENTMOTION_DIR points to a tree missing {am_path}")
        am_original = am_path.read_text(encoding="utf-8")
        am_updated = patch_am_details_source(am_original)
        if am_updated != am_original:
            am_path.write_text(am_updated, encoding="utf-8")
        am_checked = am_path.read_text(encoding="utf-8")
        if AM_AUTHOR_LABEL.strip() in am_checked or AM_LICENSE_LABEL.strip() in am_checked or AM_MARKER not in am_checked:
            raise SystemExit("AM effect details cleanup failed: author/licence row remains or marker missing")

        browser_path = Path(am_root_value).resolve() / "shared/kotlin/app/absentmotion/ui/editor/effects/EffectBrowser.kt"
        if not browser_path.is_file():
            raise SystemExit(f"ABSENTMOTION_DIR points to a tree missing {browser_path}")
        browser_original = browser_path.read_text(encoding="utf-8")
        browser_updated = patch_am_browser_source(browser_original)
        if browser_updated != browser_original:
            browser_path.write_text(browser_updated, encoding="utf-8")
        browser_checked = browser_path.read_text(encoding="utf-8")
        if AM_BROWSER_MARKER not in browser_checked:
            raise SystemExit("AM effect browser cleanup failed: marker missing")
        for visible in (
            "Text(preset?.name ?: effect.name",
            "Text(effect.name, color = Am.OnDark",
            "Text(effect.description, Modifier.padding(top = 4.dp)",
        ):
            if visible in browser_checked:
                raise SystemExit(f"AM effect browser cleanup failed: unfiltered UI text remains: {visible}")

    print("Verified Ae and AM effect details hide source/author/license labels while retaining formal names, categories and functional descriptions.")


if __name__ == "__main__":
    main()
