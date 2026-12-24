from __future__ import annotations

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "import_nova_effects_to_am.py"
SPEC = importlib.util.spec_from_file_location("import_nova_effects_to_am", SCRIPT)
assert SPEC and SPEC.loader
IMPORTER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(IMPORTER)


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class NativeAmNovaSkSLImportTests(unittest.TestCase):
    def test_only_compiler_validated_conversions_become_native_am_effects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            effects = root / "shared/assets/effects"
            converted = root / "nova-am-sksl"
            effects.mkdir(parents=True)
            converted.mkdir(parents=True)
            (root / "NOVA-EFFECTS-MIT-LICENSE.txt").write_text("MIT source archive notice\n", encoding="utf-8")

            write_json(effects / "nova_a.json", {
                "id": "nova_a",
                "name": "甲",
                "category": "nova_color",
                "description": "原始分类卡片",
                "params": [{"id": "amount", "label": "强度", "type": "float", "default": 0.5}],
                "status": "pending",
                "novaSourceId": "nova.effect.a",
            })
            write_json(effects / "nova_b.json", {
                "id": "nova_b",
                "name": "乙",
                "category": "nova_blur",
                "params": [],
                "status": "pending",
                "novaSourceId": "nova.effect.b",
            })
            write_json(effects / "nova_a_alias.json", {
                "id": "nova_a_alias",
                "name": "甲的十六进制 ID 别名",
                "category": "nova_color",
                "params": [{"id": "amount", "label": "强度", "type": "float", "default": 0.5}],
                "status": "pending",
                "novaSourceId": "636f6d2e616c6967687463726561746976652e656666656374732e736861726564",
            })
            write_json(effects / "nova_d.json", {
                "id": "nova_d",
                "name": "丁无参数效果",
                "category": "nova_color",
                "params": [],
                "status": "pending",
                "novaSourceId": "nova.effect.d",
            })
            write_json(effects / "native_c.json", {
                "id": "native_c",
                "name": "丙原生",
                "category": "nova_distort",
                "params": [{"id": "strength", "label": "强度", "type": "float", "default": 1.0}],
                "sksl": "half4 main(float2 coord) { return half4(1.0); }",
                "status": "ok",
                "novaSourceId": "nova.effect.c",
                "novaCompatibilityKind": "reused-existing-native",
            })

            (effects / "index.json").write_text(
                json.dumps(["nova_a", "nova_b", "nova_a_alias", "nova_d", "native_c"]),
                encoding="utf-8",
            )

            definitions = {
                "converted_a": {
                    "id": "converted_a",
                    "name": "A converted",
                    "category": "color",
                    "author": "ArtCraft Team and the EffectCraft contributors",
                    "licence": "MIT",
                    "params": [{"id": "amount", "label": "Amount", "type": "float", "default": 0.7, "min": 0.0, "max": 1.0}],
                    "sksl": "half4 main(float2 coord) { return half4(amount); }",
                    "passes": [{"target": "b0", "sksl": "half4 main(float2 coord) { return half4(1.0); }"}],
                    "images": {"i0": "AAAA"},
                },
                "converted_alias_a": {
                    "id": "converted_alias_a",
                    "name": "A hex-ID alias converted",
                    "category": "color",
                    "author": "ArtCraft Team and the EffectCraft contributors",
                    "licence": "MIT",
                    "params": [{"id": "amount", "label": "Amount", "type": "float", "default": 0.6, "min": 0.0, "max": 1.0}],
                    "sksl": "half4 main(float2 coord) { return half4(amount * 0.5); }",
                },
                "converted_d": {
                    "id": "converted_d",
                    "name": "D zero-parameter conversion",
                    "category": "color",
                    "author": "ArtCraft Team and the EffectCraft contributors",
                    "licence": "MIT",
                    "params": [],
                    "sksl": "half4 main(float2 coord) { return half4(coord.x, coord.y, 0.0, 1.0); }",
                },
                "converted_c": {
                    "id": "converted_c",
                    "name": "C regenerated",
                    "category": "distort",
                    "author": "ArtCraft Team and the EffectCraft contributors",
                    "licence": "MIT",
                    "params": [],
                    "sksl": "half4 main(float2 coord) { return half4(0.0); }",
                },
            }
            for key, definition in definitions.items():
                write_json(converted / f"{key}.json", definition)
            (root / "convert.json").write_text(json.dumps([
                {"source_id": "com.alightcreative.effects.shared", "file": "a.xml", "key": "converted_a", "status": "converted"},
                {"source_id": "com.alightcreative.effects.shared", "file": "alias-a.xml", "key": "converted_alias_a", "status": "converted"},
                {"source_id": "nova.effect.b", "file": "b.xml", "status": "dropped", "reason": "history texture"},
                {"source_id": "nova.effect.d", "file": "d.xml", "key": "converted_d", "status": "converted"},
                {"source_id": "nova.effect.c", "file": "c.xml", "key": "converted_c", "status": "converted"},
            ]), encoding="utf-8")

            items = [
                {
                    "source_id": "nova.effect.a",
                    "source_file": "a.xml",
                    "source_xml_id": "com.alightcreative.effects.shared",
                    "name": "源效果 A",
                    "category_id": "nova_color",
                    "category_label": "Nova · 颜色",
                    "source_category": "color",
                    "source_stage": "image",
                    "source_implementation": "glsl",
                    "pass_count": 1,
                    "params": [{"id": "sourceAmount", "name": "Source Amount", "type": "slider"}],
                    "notice_zh": "已转换",
                },
                {"source_id": "nova.effect.b", "source_file": "b.xml", "source_xml_id": "nova.effect.b", "category_id": "nova_blur"},
                {"source_id": "636f6d2e616c6967687463726561746976652e656666656374732e736861726564", "source_file": "alias-a.xml", "source_xml_id": "com.alightcreative.effects.shared", "name": "十六进制别名", "category_id": "nova_color", "category_label": "Nova · 颜色", "source_category": "color", "source_stage": "image", "source_implementation": "glsl", "pass_count": 1, "params": []},
                {"source_id": "nova.effect.d", "source_file": "d.xml", "source_xml_id": "nova.effect.d", "category_id": "nova_color", "category_label": "Nova · 颜色", "source_category": "color", "source_stage": "image", "source_implementation": "glsl", "pass_count": 1, "params": []},
                {"source_id": "nova.effect.c", "source_file": "c.xml", "source_xml_id": "nova.effect.c", "category_id": "nova_distort"},
            ]
            with patch.dict(os.environ, {"NOVA_AM_SKSL_VALIDATED": "1"}):
                first = IMPORTER.apply_native_am_sksl_conversion(effects, items, converted)

            self.assertEqual(first["native_sksl_converted_entries"], 3)
            self.assertEqual(first["native_sksl_preserved_existing_entries"], 1)
            self.assertEqual(first["visual_rows_without_native_sksl_conversion"], 1)
            self.assertEqual(first["native_sksl_validation_gate"], "passed")

            a = json.loads((effects / "nova_a.json").read_text(encoding="utf-8"))
            b = json.loads((effects / "nova_b.json").read_text(encoding="utf-8"))
            c = json.loads((effects / "native_c.json").read_text(encoding="utf-8"))
            d = json.loads((effects / "nova_d.json").read_text(encoding="utf-8"))
            self.assertEqual(a["status"], "ok")
            self.assertEqual(a["sksl"], definitions["converted_a"]["sksl"])
            self.assertEqual(a["params"], definitions["converted_a"]["params"])
            self.assertEqual(a["passes"], definitions["converted_a"]["passes"])
            self.assertEqual(a["images"], definitions["converted_a"]["images"])
            self.assertEqual(a["category"], "nova_color")
            self.assertEqual(a["novaSourceId"], "nova.effect.a")
            self.assertEqual(a["novaSourceName"], "源效果 A")
            self.assertEqual(a["novaSourceCategoryId"], "nova_color")
            self.assertEqual(a["novaSourceCategoryLabel"], "Nova · 颜色")
            self.assertEqual(a["novaSourceCategory"], "color")
            self.assertEqual(a["novaSourceStage"], "image")
            self.assertEqual(a["novaSourceImplementation"], "glsl")
            self.assertEqual(a["novaSourcePassCount"], 1)
            self.assertEqual(a["novaSourceParams"], items[0]["params"])
            self.assertEqual(a["novaCompatibilityKind"], "source-converted-sksl")
            self.assertTrue(a["novaSkSLValidated"])
            alias = json.loads((effects / "nova_a_alias.json").read_text(encoding="utf-8"))
            self.assertEqual(alias["status"], "ok")
            self.assertEqual(alias["novaSourceId"], "636f6d2e616c6967687463726561746976652e656666656374732e736861726564")
            self.assertEqual(alias["novaConversionDefinitionKey"], "converted_alias_a")
            self.assertEqual(b["status"], "pending")
            self.assertNotIn("sksl", b)
            self.assertEqual(c["sksl"], "half4 main(float2 coord) { return half4(1.0); }")
            self.assertEqual(c["novaCompatibilityKind"], "reused-existing-native")
            self.assertEqual(d["status"], "ok")
            self.assertEqual(d["params"], [])
            self.assertTrue(d["novaSkSLValidated"])
            self.assertEqual(d["novaCompatibilityKind"], "source-converted-sksl")
            self.assertTrue(d["sksl"])
            self.assertEqual(
                (effects / "licenses/NOVA-EFFECTS-MIT.txt").read_text(encoding="utf-8"),
                "MIT source archive notice\n",
            )

            with patch.dict(os.environ, {"NOVA_AM_SKSL_VALIDATED": "1"}):
                second = IMPORTER.apply_native_am_sksl_conversion(effects, items, converted)
            self.assertEqual(second["native_sksl_converted_entries"], 0)
            self.assertEqual(second["native_sksl_preserved_existing_entries"], 4)
            self.assertEqual(json.loads((effects / "nova_a.json").read_text())["novaCompatibilityKind"], "source-converted-sksl")
            self.assertEqual(json.loads((effects / "nova_d.json").read_text())["novaCompatibilityKind"], "source-converted-sksl")

    def test_stale_source_conversion_marker_is_not_treated_as_compiled_skSL(self) -> None:
        stale_native = {
            "id": "legacy_native",
            "native": True,
            "status": "ok",
            "novaCompatibilityKind": "source-converted-sksl",
            "novaSkSLValidated": True,
            "novaConversionDefinitionKey": "old_conversion",
        }
        self.assertFalse(IMPORTER.is_validated_source_sksl(stale_native))
        self.assertTrue(IMPORTER.clear_stale_source_sksl_metadata(stale_native))
        self.assertTrue(stale_native["native"])
        self.assertEqual(stale_native["novaCompatibilityKind"], "reused-existing-native")
        self.assertEqual(stale_native["novaAmRendererOrigin"], "existing-absentmotion-native")
        self.assertNotIn("novaSkSLValidated", stale_native)
        self.assertNotIn("novaConversionDefinitionKey", stale_native)

    def test_validated_source_conversion_requires_shader_and_parameter_array(self) -> None:
        complete = {
            "novaCompatibilityKind": "source-converted-sksl",
            "novaSkSLValidated": True,
            "sksl": "half4 main(float2 p) { return half4(1.0); }",
            "params": [],
        }
        self.assertTrue(IMPORTER.is_validated_source_sksl(complete))
        for field in ("sksl", "params"):
            incomplete = dict(complete)
            incomplete.pop(field)
            self.assertFalse(IMPORTER.is_validated_source_sksl(incomplete))

    def test_stray_validation_bit_on_existing_native_is_not_promoted_to_source_sksl(self) -> None:
        stale_native = {
            "id": "legacy_native",
            "native": True,
            "status": "ok",
            "novaCompatibilityKind": "reused-existing-native",
            "novaSkSLValidated": True,
            "novaConversionDefinitionKey": "old_conversion",
        }
        self.assertFalse(IMPORTER.has_validated_source_sksl_payload(stale_native))
        self.assertTrue(IMPORTER.clear_stale_source_sksl_metadata(stale_native))
        self.assertEqual(stale_native["novaCompatibilityKind"], "reused-existing-native")
        self.assertNotIn("novaSkSLValidated", stale_native)
        self.assertNotIn("novaConversionDefinitionKey", stale_native)

    def test_valid_payload_requires_nonempty_skSL_and_parameter_array_even_if_native(self) -> None:
        base = {
            "native": True,
            "novaSkSLValidated": True,
            "sksl": "half4 main(float2 coord) { return half4(1.0); }",
            "params": [],
        }
        self.assertTrue(IMPORTER.has_validated_source_sksl_payload(base))
        for mutation in (
            {"sksl": ""},
            {"sksl": None},
            {"params": None},
            {"params": {}},
        ):
            invalid = dict(base)
            invalid.update(mutation)
            self.assertFalse(IMPORTER.has_validated_source_sksl_payload(invalid))

    def test_import_fails_closed_without_a_successful_native_validation_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            effects = root / "effects"
            effects.mkdir()
            with patch.dict(os.environ, {"NOVA_AM_SKSL_VALIDATED": "0"}):
                with self.assertRaises(SystemExit):
                    IMPORTER.apply_native_am_sksl_conversion(effects, [], root / "converted")


if __name__ == "__main__":
    unittest.main()
