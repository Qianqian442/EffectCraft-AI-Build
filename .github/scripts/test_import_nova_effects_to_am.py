#!/usr/bin/env python3
"""Regression tests for AbsentMotion's native parameter schema conversion."""
from __future__ import annotations

import importlib.util
import json
import pathlib
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).with_name("import_nova_effects_to_am.py")
SPEC = importlib.util.spec_from_file_location("import_nova_effects_to_am", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class AMEffectDisplayLabelTests(unittest.TestCase):
    def test_name_and_category_hide_source_badges(self):
        self.assertEqual(module.clean_effect_ui_name("Nova · 柔光（移植）", "nova.effect.softglow"), "柔光")
        self.assertEqual(module.clean_effect_ui_label("【第三方】色彩校正"), "色彩校正")
        self.assertEqual(module.clean_effect_ui_label("开源", "其他"), "其他")

    def test_provenance_notice_is_not_shown_as_effect_description(self):
        self.assertEqual(module.clean_effect_ui_description("此效果为第三方移植版本"), "")


class AMEffectDisplayLabelTests(unittest.TestCase):
    def test_names_categories_and_descriptions_hide_source_badges(self):
        self.assertEqual(module.clean_effect_ui_name("Nova · 柔光（移植）", "nova.effect.softglow"), "柔光")
        self.assertEqual(module.clean_effect_ui_label("【第三方】色彩校正"), "色彩校正")
        self.assertEqual(module.clean_effect_ui_label("开源", "其他"), "其他")
        self.assertEqual(module.clean_effect_ui_description("此效果为第三方移植版本"), "")


class SourceIdentityTests(unittest.TestCase):
    def test_punctuation_variants_remain_distinct_immutable_ids(self):
        self.assertEqual(
            module.norm("nova.effect.example-a"),
            module.norm("nova.effect.example_a"),
        )
        self.assertFalse(module.source_id_matches(
            "nova.effect.example-a", "nova.effect.example_a"
        ))

    def test_exact_source_id_match_is_case_insensitive(self):
        self.assertTrue(module.source_id_matches(
            "Nova.Effect.Example-A", "nova.effect.example-a"
        ))

    def test_empty_source_ids_never_match(self):
        self.assertFalse(module.source_id_matches("", "nova.effect.example-a"))
        self.assertFalse(module.source_id_matches("nova.effect.example-a", ""))


class AMShaderAvailabilityMetadataTests(unittest.TestCase):
    def test_shader_source_presence_does_not_mark_effect_runnable(self):
        present = module.source_shader_adaptation_metadata({"source_shader_available": True})
        missing = module.source_shader_adaptation_metadata({"source_shader_available": False})
        self.assertTrue(present["novaSourceShaderAvailable"])
        self.assertEqual(present["novaShaderAdaptationState"], "source-present-pending-adapter")
        self.assertIn("已有着色器", present["description"])
        self.assertFalse(missing["novaSourceShaderAvailable"])
        self.assertEqual(missing["novaShaderAdaptationState"], "source-shader-missing")
        self.assertIn("补齐渲染实现", missing["description"])


class AMSourceShaderBackfillTests(unittest.TestCase):
    def test_backfill_distinguishes_existing_shader_from_native_readiness(self):
        with tempfile.TemporaryDirectory() as temporary:
            effects = pathlib.Path(temporary)
            definitions = {
                "native": {
                    "novaSourceId": "source.native", "status": "ok", "native": True,
                    "description": "已有原生渲染"
                },
                "pending": {
                    "novaSourceId": "source.pending", "status": "pending",
                    "description": "该效果当前暂不可用。"
                },
                "missing": {
                    "novaSourceId": "source.missing", "status": "pending",
                    "description": "该效果当前暂不可用。"
                },
            }
            for key, definition in definitions.items():
                (effects / f"{key}.json").write_text(
                    json.dumps(definition, ensure_ascii=False), encoding="utf-8"
                )
            report = module.synchronize_source_shader_metadata(
                effects, ["native", "pending", "missing"], [
                    {"source_id": "source.native", "source_shader_available": False},
                    {"source_id": "source.pending", "source_shader_available": True},
                    {"source_id": "source.missing", "source_shader_available": False},
                ]
            )
            native = json.loads((effects / "native.json").read_text(encoding="utf-8"))
            pending = json.loads((effects / "pending.json").read_text(encoding="utf-8"))
            missing = json.loads((effects / "missing.json").read_text(encoding="utf-8"))
            self.assertEqual(native["novaShaderAdaptationState"], "native-adapter-ready")
            self.assertFalse(native["novaSourceShaderAvailable"])
            self.assertEqual(native["description"], "已有原生渲染")
            self.assertEqual(pending["novaShaderAdaptationState"], "source-present-pending-adapter")
            self.assertTrue(pending["novaSourceShaderAvailable"])
            self.assertIn("已有着色器", pending["description"])
            self.assertEqual(missing["novaShaderAdaptationState"], "source-shader-missing")
            self.assertFalse(missing["novaSourceShaderAvailable"])
            self.assertIn("补齐渲染实现", missing["description"])
            self.assertEqual(report["indexed_source_effects"], 3)
            self.assertEqual(report["native_adapter_ready"], 1)
            self.assertEqual(report["source_shader_pending_adapter"], 2)


class AMParameterSchemaTests(unittest.TestCase):
    def test_xml_aarrggbb_stays_aarrggbb(self):
        self.assertEqual(module.color_value("#80402010"), "#80402010")

    def test_rgb_xml_default_gets_opaque_alpha_prefix(self):
        self.assertEqual(module.color_value("#112233"), "#ff112233")

    def test_rgba_array_is_reordered_to_am_aarrggbb(self):
        result = module.convert_shared_params([{
            "id": "tint",
            "name": "Tint",
            "type": "color",
            "default": [1.0, 0.25, 0.5, 0.75],
        }])
        self.assertEqual(result[0]["default"], "#bfff4080")

    def test_checkbox_selector_and_point_keep_am_native_types(self):
        result = module.convert_shared_params([
            {"id": "enabled", "name": "启用", "type": "checkbox", "default": True},
            {"id": "mode", "name": "模式", "type": "popup", "default": 1, "options": ["A", "B"]},
            {"id": "center", "name": "中心", "type": "point", "default": [0.2, 0.8]},
        ])
        self.assertEqual([p["type"] for p in result], ["switch", "choice", "point"])
        self.assertEqual(result[1]["options"], ["A", "B"])
        self.assertEqual(result[2]["default"], [0.2, 0.8])


if __name__ == "__main__":
    unittest.main()
