#!/usr/bin/env python3
import json
import tempfile
import unittest
from pathlib import Path
import sys

# Resolve the implementation from this checkout explicitly; do not allow an
# unrelated module with the same name elsewhere on PYTHONPATH to shadow it.
SCRIPT_DIR = Path(__file__).resolve().parents[1] / ".github" / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
from normalize_nova_am_effect_definitions import normalize_pack, normalize_sksl


class NormalizeNovaAmDefinitionsTest(unittest.TestCase):
    def test_repairs_metadata_without_changing_shader_and_clamps_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for key in ("first", "second"):
                effect = {
                    "id": key, "name": "Duplicate", "description": "",
                    "category": "other", "sksl": "uniform int mode;\n",
                    "params": [{"id": "mode", "type": "choice", "default": 0,
                                "options": ["A", "B"]},
                               {"id": "gain", "type": "float", "default": 0.0,
                                "min": 0.001, "max": 1.0}],
                }
                (root / f"{key}.json").write_text(json.dumps(effect), encoding="utf-8")
            report = normalize_pack(root)
            a = json.loads((root / "first.json").read_text(encoding="utf-8"))
            b = json.loads((root / "second.json").read_text(encoding="utf-8"))
            self.assertNotEqual(a["name"], b["name"])
            self.assertTrue(a["description"])
            self.assertEqual(a["sksl"], "uniform int mode;\n")
            self.assertEqual(a["params"][0]["type"], "choice")
            self.assertEqual(a["params"][1]["default"], 0.001)
            self.assertEqual(a["params"][1]["novaSourceDefault"], 0.0)
            self.assertEqual(report["effects"], 2)
            self.assertEqual(report["shader_sources_modified"], 0)

    def test_injects_host_luma_helper_and_rewrites_fragment_discard(self):
        source = "uniform shader image;\nvoid _ac_main() {\n    float l = gmLum(float3(0.2));\n    if (l < 0.1) { discard; }\n}\nhalf4 main(float2 coord) { _ac_main(); return half4(0.0); }\n"
        normalized, changes = normalize_sksl(source)
        self.assertIn("float gmLum(float3 color)", normalized)
        self.assertRegex(normalized, r"if\s*\(l\s*<\s*0\.1\)\s*\{\s*return;\s*\}")
        self.assertNotIn("discard", normalized)
        self.assertTrue(changes["gmLum_helper_added"])
        self.assertEqual(changes["discard_to_transparent_return"], 1)

if __name__ == "__main__":
    unittest.main()
