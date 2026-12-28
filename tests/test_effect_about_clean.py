from __future__ import annotations

# UI-only agreement/effect-browser changes reuse the pinned compatibility runtime bundle.

import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "remove_effect_about_license_label.py"
SPEC = importlib.util.spec_from_file_location("remove_effect_about_license_label", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

AM_FIXTURE = """@Composable
internal fun AddedEffectDialogs(importer: AddedEffectImport) {
            if (effect.author.isNotBlank()) Text(stringResource(R.string.added_effect_author, effect.author), color = Am.HomeMid)
            if (effect.licence.isNotBlank()) Text(effect.licence, color = Am.HomeMid)
    Text(stringResource(R.string.added_effect_version, definition.addedVersion), color = Am.HomeMid)
    if (definition.description.isNotBlank()) Text(definition.description, color = Am.HomeMid)
}
"""

FIXTURE = """fn about_button(app: &mut EffectcraftApp) {
    let lines = vec![
        effect_name,
        category_name,
            "EffectCraft built-in effect (MIT OR Apache-2.0)".to_string(),
    ];
}
"""



AM_BROWSER_FIXTURE = """    val categoryNames = catalog.categories.toMap()
    val heading = detail?.let { categoryNames[it.category] ?: it.name } ?: when {
                        val categoryName = catalog.categories.firstOrNull { it.first == effect.category }?.second
        Text(preset?.name ?: effect.name, Modifier.fillMaxWidth().padding(top = 4.dp),
                Text(effect.name, color = Am.OnDark, fontSize = 26.sp, fontWeight = FontWeight.Bold, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text(effect.description, Modifier.padding(top = 4.dp), color = Am.OnDark, fontSize = 15.sp)
@Composable
private fun EffectHero(catalog: EffectCatalog, effect: EffectDefinition) {
}
"""

class EffectAboutCleanTests(unittest.TestCase):
    def test_removes_license_source_label_only(self):
        patched = MODULE.patch_source(FIXTURE)
        self.assertNotIn("MIT OR Apache-2.0", patched)
        self.assertIn("effect_name", patched)
        self.assertIn("category_name", patched)
        self.assertIn("AE_EFFECT_ABOUT_NO_SOURCE_LABELS_V1", patched)

    def test_patch_is_idempotent(self):
        once = MODULE.patch_source(FIXTURE)
        self.assertEqual(MODULE.patch_source(once), once)


    def test_am_effect_browser_hides_provenance_in_names_categories_and_descriptions(self):
        patched = MODULE.patch_am_browser_source(AM_BROWSER_FIXTURE)
        self.assertIn("AE_AM_EFFECT_BROWSER_NO_SOURCE_LABELS_V1", patched)
        self.assertIn("aeCleanEffectDisplayLabel(label)", patched)
        self.assertIn("aeCleanEffectDisplayLabel(preset?.name ?: effect.name)", patched)
        self.assertIn("aeCleanEffectDescription(effect.description)", patched)
        self.assertNotIn("Text(preset?.name ?: effect.name", patched)
        self.assertNotIn("Text(effect.name, color = Am.OnDark", patched)
        self.assertNotIn("Text(effect.description, Modifier.padding(top = 4.dp)", patched)
        self.assertEqual(MODULE.patch_am_browser_source(patched), patched)

    def test_rejects_unexpected_upstream_shape(self):
        with self.assertRaises(SystemExit):
            MODULE.patch_source("fn about_button() {}")

    def test_removes_am_author_and_license_rows_but_keeps_functional_details(self):
        patched = MODULE.patch_am_details_source(AM_FIXTURE)
        self.assertNotIn("effect.author", patched)
        self.assertNotIn("effect.licence", patched)
        self.assertIn("added_effect_version", patched)
        self.assertIn("definition.description", patched)
        self.assertIn("AE_AM_EFFECT_DETAILS_NO_SOURCE_LABELS_V1", patched)
        self.assertIn("// AE_AM_EFFECT_DETAILS_NO_SOURCE_LABELS_V1\n@Composable", patched)
        self.assertEqual(MODULE.patch_am_details_source(patched), patched)


if __name__ == "__main__":
    unittest.main()
