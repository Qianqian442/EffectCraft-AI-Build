from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "install_nova_android_effect_runtime.py"
SPEC = importlib.util.spec_from_file_location("install_nova_android_effect_runtime", SCRIPT)
assert SPEC and SPEC.loader
INSTALLER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(INSTALLER)


BASE_LIB = """pub mod plugin;

pub fn find(id: &str) -> Option<&'static EffectSpec> {
    registry().iter().find(|s| s.id == id).or_else(|| plugin::plugins().into_iter().find(|s| s.id == id))
}

pub fn all() -> Vec<&'static EffectSpec> {
    let plugins = plugin::plugins();
    let mut v: Vec<&'static EffectSpec> = registry().iter().collect();
    if !plugins.is_empty() {
        v.extend(plugins);
        v.sort_by(|a, b| a.category.cmp(b.category).then(a.name.cmp(b.name)));
    }
    v
}

pub fn categories() -> Vec<&'static str> {
    let mut v: Vec<&'static str> = CATEGORIES.to_vec();
    let mut extra: Vec<&'static str> = plugin::plugins().iter().map(|s| s.category).filter(|c| !CATEGORIES.contains(c)).collect();
    extra.sort_unstable();
    extra.dedup();
    v.extend(extra);
    v
}
"""


BASE_RUNTIME = """pub(super) fn register_bundled() {
    let _ = runnable();
    let _ = catalog_only();
}
"""


BASE_PANEL = """fn effect_row(
    nav: &mut Nav,
    e: &'static effectcraft_engine::effects::EffectSpec,
) {
    let selected = nav.push(id, *y, level, None, Some(Apply::Effect(e.id.to_string())));
    if e.float {
        lp.text(pos2(r.max.x - 10.0, r.center().y), Align2::RIGHT_CENTER, "32", Tokens::ui(9.5), t.text_faint);
    }
    if resp.clicked() {
        if touch_device {
            *apply = Some(Apply::Effect(e.id.to_string()));
        } else {
            nav_click(&ctx, app, id);
        }
    }
    if resp.double_clicked() {
        *apply = Some(Apply::Effect(e.id.to_string()));
    }
    if resp.drag_started() {
        egui::DragAndDrop::set_payload(&ctx, DragPayload::Effect(e.id.to_string()));
    }
}
"""


class NovaSharedCatalogueRegistryTests(unittest.TestCase):
    def test_all_and_categories_include_all_1991_metadata_rows_but_find_remains_runnable_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            effects = root / "crates/effects/src"
            effects.mkdir(parents=True)
            (effects / "lib.rs").write_text(BASE_LIB, encoding="utf-8")
            (effects / "nova_runtime.rs").write_text(BASE_RUNTIME, encoding="utf-8")

            INSTALLER.patch_effect_registry(root)

            source = (effects / "lib.rs").read_text(encoding="utf-8")
            find_body = source.split("pub fn find(id: &str)", 1)[1].split("/// Find an effect for display", 1)[0]
            all_body = source.split("pub fn all()", 1)[1].split("/// Effects & Presets categories", 1)[0]
            categories_body = source.split("pub fn categories()", 1)[1].split("/// After Effects", 1)[0]

            self.assertIn("nova_runtime::runnable().iter()", find_body)
            self.assertNotIn("catalog_only", find_body)
            self.assertIn("nova_runtime::runnable().iter()", all_body)
            self.assertIn("nova_runtime::catalog_only().iter()", all_body)
            self.assertIn("let mut seen = std::collections::HashSet::new();", all_body)
            self.assertIn("v.retain(|spec| seen.insert(spec.id));", all_body)
            self.assertLess(all_body.index("v.retain(|spec| seen.insert(spec.id));"), all_body.index("v.sort_by"))
            self.assertIn("nova_runtime::runnable().iter().map(|s| s.category)", categories_body)
            self.assertIn("nova_runtime::catalog_only().iter().map(|s| s.category)", categories_body)
            self.assertIn("pub fn find_for_browser(", source)
            self.assertIn("nova_runtime::catalog_only().iter().find(|spec| spec.id == id)", source)
            self.assertIn("pub fn is_catalog_only(", source)
            self.assertIn("nova_runtime::is_catalog_only(id)", source)

    def test_ae_effects_panel_marks_pending_and_disables_touch_apply_double_click_and_drag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            panel = root / "crates/ui-egui/src/panels/effects_presets.rs"
            panel.parent.mkdir(parents=True)
            panel.write_text(BASE_PANEL, encoding="utf-8")

            INSTALLER.patch_effects_presets_browser(root)
            first = panel.read_text(encoding="utf-8")
            INSTALLER.patch_effects_presets_browser(root)
            self.assertEqual(panel.read_text(encoding="utf-8"), first)

            self.assertIn("AE_NOVA_SHARED_CATALOGUE_PENDING_ROW_V1", first)
            self.assertIn("let catalogue_only = effectcraft_engine::effects::is_catalog_only(e.id);", first)
            self.assertIn("(!catalogue_only).then(|| Apply::Effect(e.id.to_string()))", first)
            self.assertIn('"待接入"', first)
            self.assertIn("touch_device && !catalogue_only", first)
            self.assertIn("resp.double_clicked() && !catalogue_only", first)
            self.assertIn("resp.drag_started() && !catalogue_only", first)

    def test_registry_installer_is_idempotent_and_keeps_metadata_out_of_apply_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            effects = root / "crates/effects/src"
            effects.mkdir(parents=True)
            (effects / "lib.rs").write_text(BASE_LIB, encoding="utf-8")
            (effects / "nova_runtime.rs").write_text(BASE_RUNTIME, encoding="utf-8")

            INSTALLER.patch_effect_registry(root)
            first_lib = (effects / "lib.rs").read_text(encoding="utf-8")
            first_runtime = (effects / "nova_runtime.rs").read_text(encoding="utf-8")
            INSTALLER.patch_effect_registry(root)
            self.assertEqual((effects / "lib.rs").read_text(encoding="utf-8"), first_lib)
            self.assertEqual((effects / "nova_runtime.rs").read_text(encoding="utf-8"), first_runtime)
            self.assertEqual(first_lib.count("pub fn find_for_browser("), 1)
            self.assertEqual(first_lib.count("pub fn is_catalog_only("), 1)
            self.assertEqual(first_lib.count("nova_runtime::catalog_only().iter()"), 3)


if __name__ == "__main__":
    unittest.main()
