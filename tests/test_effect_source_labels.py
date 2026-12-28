from __future__ import annotations

import json
import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".github" / "scripts"
MANIFEST_RE = re.compile(r'const MANIFEST: &str = r#"(.*?)"#;', re.S)
SOURCE_LABEL_RE = re.compile(r"开源|第三方|移植|版权|GPUImage\s*兼容|purzOS OFX|Kadro contributors")


def manifests(path: str) -> list[dict]:
    source = (SCRIPTS / path).read_text(encoding="utf-8")
    return [json.loads(match.group(1)) for match in MANIFEST_RE.finditer(source)]


class EffectSourceLabelTests(unittest.TestCase):
    def assert_visible_fields_clean(self, path: str, fields: tuple[str, ...]) -> None:
        rows = manifests(path)
        self.assertTrue(rows, f"no manifests found in {path}")
        for row in rows:
            for field in fields:
                value = row.get(field)
                if isinstance(value, str):
                    self.assertIsNone(SOURCE_LABEL_RE.search(value), f"{path} {row.get('id')} {field}: {value}")

    def test_gpuimage_manifests_show_only_effect_names_and_categories(self) -> None:
        self.assert_visible_fields_clean("gpuimage_compat_effects_pack.rs", ("name", "category", "author", "description"))

    def test_purzos_and_advanced_manifests_hide_provenance(self) -> None:
        self.assert_visible_fields_clean("purzos_mobile_effects_pack.rs", ("name", "category", "author", "description"))
        self.assert_visible_fields_clean("advanced_mobile_effects_pack.rs", ("name", "category", "author", "description"))

    def test_gpuimage_am_and_capcraft_importers_use_clean_display_text(self) -> None:
        am = (SCRIPTS / "import_gpuimage_effects_to_am.py").read_text(encoding="utf-8")
        aliases = am.split("ALIASES = {", 1)[1].split("\n}", 1)[0]
        new_effects = am.split("NEW_EFFECTS = {", 1)[1].split("\n}", 1)[0]
        self.assertNotIn("开源滤镜", aliases)
        self.assertNotIn("开源兼容", new_effects)
        self.assertNotIn("GPUImage 兼容目录项", am)
        cap = (SCRIPTS / "import_gpuimage_effects_to_capcraft.py").read_text(encoding="utf-8")
        self.assertNotIn('category = "GPUImage 兼容"', cap)
        self.assertNotIn('shelves = ["颜色与光效", "GPUImage 兼容"]', cap)

    def test_native_importers_do_not_expose_source_author_or_alias_badges(self) -> None:
        extra = (SCRIPTS / "import_gpuimage_extra_effects_to_native_layouts.py").read_text(encoding="utf-8")
        self.assertNotIn('"aliases":["GPUImage兼容","开源滤镜"]', extra)
        self.assertNotIn('"author":"Ae 开源兼容移植"', extra)
        purzos = (SCRIPTS / "import_purzOS_effects_to_native_layouts.py").read_text(encoding="utf-8")
        self.assertNotIn("purzOS OFX", purzos)
        self.assertNotIn('"author":"purzOS contributors"', purzos)
        kadro = (SCRIPTS / "import_kadro_effects_to_am.py").read_text(encoding="utf-8")
        self.assertNotIn('"Kadro"]', kadro)
        self.assertNotIn('"author": "Kadro contributors"', kadro)

    def test_distribution_license_checks_are_kept(self) -> None:
        gpu = (SCRIPTS / "build_gpuimage_compat_pack.py").read_text(encoding="utf-8")
        self.assertIn("LICENSE-APACHE-2.0.txt", gpu)
        self.assertIn("(output / \"LICENSE-APACHE-2.0.txt\").write_text", gpu)
        self.assertIn("(output / \"NOTICE.txt\").write_text", gpu)
        purz = (SCRIPTS / "import_purzOS_effects_to_native_layouts.py").read_text(encoding="utf-8")
        self.assertIn('"licence":"MIT"', purz)


if __name__ == "__main__":
    unittest.main()
