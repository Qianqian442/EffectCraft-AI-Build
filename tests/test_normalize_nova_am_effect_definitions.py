#!/usr/bin/env python3
import json
import tempfile
import unittest
from pathlib import Path

from normalize_nova_am_effect_definitions import normalize_pack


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


if __name__ == "__main__":
    unittest.main()
