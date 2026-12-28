from __future__ import annotations

import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


AM = load_module("import_nova_effects_to_am", ROOT / ".github/scripts/import_nova_effects_to_am.py")
CAP = load_module("import_nova_effects_to_capcraft", ROOT / ".github/scripts/import_nova_effects_to_capcraft.py")


class NovaEffectUiLabelsTests(unittest.TestCase):
    def test_am_names_and_descriptions_are_clean(self):
        self.assertEqual(
            AM.clean_effect_ui_name("Nova · 高斯模糊 (blur)", "org.nova.blur"),
            "高斯模糊",
        )
        self.assertEqual(AM.clean_effect_ui_label("开源 · 高斯模糊"), "高斯模糊")
        self.assertEqual(AM.clean_effect_ui_label("高斯模糊（第三方）"), "高斯模糊")
        self.assertEqual(AM.clean_effect_ui_label("版权 - 高斯模糊"), "高斯模糊")
        self.assertEqual(CAP.clean_effect_display_label("移植 · 高斯模糊"), "高斯模糊")
        self.assertEqual(CAP.clean_effect_display_label("高斯模糊 (open source)"), "高斯模糊")
        self.assertEqual(
            AM.clean_effect_ui_description("该效果需要单独授权实现，且并非来源效果逐像素复刻。"),
            "",
        )
        self.assertEqual(AM.clean_effect_ui_description("可调节模糊强度。"), "可调节模糊强度。")

    def test_capcraft_v2_tiles_are_migrated_without_source_badges(self):
        source = """internal fun adjustable(p: PackageInfo) = p.params.filter { it.max > it.min && it.max < 1e6 }.take(4)
/** NOVA_SHARED_EFFECT_CATALOG_V2: matched cards route into CapCraft native WGSL packages. */
                    Box(
                        Modifier.fillMaxSize().background(tileBrush(item.id)),
                        contentAlignment = Alignment.Center,
                    ) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("NOVA", style = Type.BodyStrong.copy(color = Color.White, fontSize = 17.sp))
                            Text(
                                if (adapter != null) "兼容实现" else "待接入",
                                style = Type.Small.copy(color = Color.White, fontSize = 11.sp),
                            )
                        }
                    }
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Pickers.kt"
            path.write_text(source, encoding="utf-8")
            CAP.patch_picker(path)
            patched = path.read_text(encoding="utf-8")
        self.assertIn("NOVA_SHARED_EFFECT_CATALOG_V3", patched)
        self.assertNotIn('Text("NOVA"', patched)
        self.assertNotIn("兼容实现", patched)
        self.assertNotIn("待接入", patched)
        self.assertIn("暂不可用", patched)
        self.assertNotIn(".take(4)", patched)

    def test_am_v1_pending_badges_are_removed(self):
        source = """            Thumbnail(catalog, preset?.let(effect::thumbnail) ?: effect.thumbnail, Modifier.size((width - 7).dp).clip(RoundedCornerShape(5.dp)))
            // NOVA_PENDING_EFFECT_BADGE_V1
            if (!effect.available) Text("待接入", Modifier.align(Alignment.TopEnd).padding(3.dp)
                .clip(RoundedCornerShape(3.dp)).background(Am.Field.copy(alpha = 0.92f))
                .padding(horizontal = 4.dp, vertical = 2.dp), color = Am.OnDark, fontSize = 8.sp, maxLines = 1)
            if (effect.isAdded) {"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "EffectBrowser.kt"
            path.write_text(source, encoding="utf-8")
            AM.patch_browser_source(path)
            patched = path.read_text(encoding="utf-8")
        self.assertIn("NOVA_PENDING_EFFECT_BADGE_V2", patched)
        self.assertNotIn('Text("待接入"', patched)
        self.assertIn('Text("暂不可用"', patched)
        self.assertIn('Text("暂不可用"', patched)

    def test_runtime_and_importers_do_not_generate_source_labels(self):
        builder = (ROOT / ".github/scripts/build_nova_effect_runtime.py").read_text(encoding="utf-8")
        am_importer = (ROOT / ".github/scripts/import_nova_effects_to_am.py").read_text(encoding="utf-8")
        cap_importer = (ROOT / ".github/scripts/import_nova_effects_to_capcraft.py").read_text(encoding="utf-8")
        self.assertIn("category_label = clean_effect_display_label(CATEGORY_ZH.get(raw_category", builder)
        self.assertIn("display_name = clean_effect_display_label(", builder)
        self.assertNotIn('"author": "Nova effect catalogue metadata"', builder)
        self.assertNotIn('"Nova · " + CATEGORY_NAMES', am_importer)
        self.assertIn('description = "该效果当前暂不可用。"', am_importer)
        self.assertIn("category_label = clean_effect_ui_name(", am_importer)
        self.assertIn("clean_effect_ui_name(", am_importer)
        self.assertIn('target["description"] = clean_effect_ui_description(', am_importer)
        self.assertIn("display_name = clean_effect_display_label(display_name)", cap_importer)
        self.assertIn('"availability_note": "可用" if adapter_package else "暂不可用"', cap_importer)
        self.assertEqual(cap_importer.count('Text("NOVA"'), 2)  # legacy migration matcher and fail-closed guard


if __name__ == "__main__":
    unittest.main()
