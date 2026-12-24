#!/usr/bin/env python3
from __future__ import annotations

import csv
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import import_nova_effect_bundle as importer


class NovaImportTests(unittest.TestCase):
    def make_archive(self, path: Path) -> None:
        rows = [
            {"id": "org.test.basic", "file": "basic.xml", "name": "Basic", "name_en": "Basic",
             "category": "stylize", "stage": "image", "impl": "glsl", "desc": "", "desc_en": ""},
            {"id": "org.test.scripted", "file": "scripted.xml", "name": "Scripted", "name_en": "Scripted",
             "category": "motion", "stage": "image", "impl": "js", "desc": "", "desc_en": ""},
            {"id": "org.test.shatter", "file": "shatter.xml", "name": "Shatter", "name_en": "Shatter",
             "category": "3d", "stage": "bccshatter", "impl": "glsl", "desc": "", "desc_en": ""},
        ]
        csv_buffer = io.StringIO()
        writer = csv.DictWriter(csv_buffer, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        basic_xml = b'''<effect id="org.test.basic" name="Basic" category="stylize">
          <params><section text="General"/><slider id="amount" label="Amount" default="0.5" min="0" max="1"/>
          <slider id="amount2" label="Amount" default="0.25" min="0" max="1"/>
          <texture id="inputImg" src="content"/><texture id="half" src="buffer" scale="0.5"/></params>
          <passes><pass target="half"/><pass/></passes><shader group="0"><![CDATA[void main(){}]]></shader>
        </effect>'''
        scripted_xml = b'''<effect id="org.test.scripted" name="Scripted" category="motion">
          <params><slider id="progress" label="Progress" default="0" min="0" max="1"/></params>
          <script external="org.test.script"/><shader><![CDATA[void main(){}]]></shader>
        </effect>'''
        shatter_xml = b'''<!-- Boris FX algorithm review required -->
        <effect id="org.test.shatter" name="Shatter" category="3d" stage="bccshatter">
          <params><slider id="scatter" label="Scatter" default="0" min="-1" max="1"/></params>
          <shader><![CDATA[void main(){}]]></shader></effect>'''
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("effects_catalog.csv", csv_buffer.getvalue())
            archive.writestr("effects_xml/basic.xml", basic_xml)
            archive.writestr("effects_xml/scripted.xml", scripted_xml)
            archive.writestr("effects_xml/shatter.xml", shatter_xml)
            archive.writestr("shaders/basic.frag", "#version 300 es\nvoid main(){}")
            archive.writestr("shaders/scripted.frag", "#version 300 es\nvoid main(){}")
            archive.writestr("shaders/shatter.frag", "#version 300 es\nvoid main(){}")
            archive.writestr("scripts_js/scripted.js", "function animate(env,el,p){return el;}")

    def test_imports_glsl_mult_pass_js_and_native_stage(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            archive_path = Path(temporary) / "fixture.zip"
            self.make_archive(archive_path)
            catalog, report = importer.import_archive(str(archive_path))
        self.assertEqual(len(catalog["effects"]), 3)
        self.assertEqual(report["counts"]["glsl"], 2)
        self.assertEqual(report["counts"]["native_stage"], 1)
        self.assertEqual(report["counts"]["javascript_controller"], 1)
        self.assertEqual(report["counts"]["multi_pass_effects"], 1)
        basic = catalog["effects"][0]
        self.assertEqual(len(basic["params"]), 2)
        self.assertNotEqual(basic["params"][0]["label"], basic["params"][1]["label"])
        self.assertEqual(len(basic["textures"]), 2)
        shatter = catalog["effects"][2]
        self.assertEqual(shatter["runtime"]["renderer"]["kind"], "native_stage")
        self.assertIn("third_party_algorithm_rights_review", shatter["review_flags"])

    def test_selector_numeric_choice_values_match_integer_default(self) -> None:
        element = ET.fromstring(
            '<selector id="rowsColumns" default="1" '
            'options="Independent|Columns Follows Rows" values="1|2" />'
        )
        parameter = importer.parse_param(element, 0, None, set(), set(), set())
        self.assertEqual(parameter["default"], 1)
        self.assertEqual(parameter["choices"], [
            {"label": "Independent", "value": 1},
            {"label": "Columns Follows Rows", "value": 2},
        ])

    def test_nested_choice_numeric_values_match_integer_default(self) -> None:
        element = ET.fromstring(
            '<selector id="mode" default="2"><choice label="First" value="1" />'
            '<choice label="Second" value="2" /></selector>'
        )
        parameter = importer.parse_param(element, 0, None, set(), set(), set())
        self.assertEqual(parameter["default"], 2)
        self.assertEqual(parameter["choices"], [
            {"label": "First", "value": 1},
            {"label": "Second", "value": 2},
        ])

    def test_asset_path_rejects_traversal(self) -> None:
        self.assertFalse(importer.safe_path("../shader.frag"))
        self.assertFalse(importer.safe_path("shaders/../../shader.frag"))
        self.assertFalse(importer.safe_path("/absolute/shader.frag"))
        self.assertFalse(importer.safe_path("shaders\\escape.frag"))
        self.assertTrue(importer.safe_path("shaders/effect.frag"))

    def test_numeric_and_vector_parsing(self) -> None:
        self.assertEqual(importer.parse_scalar("1", integer=True), 1)
        self.assertEqual(importer.parse_scalar("0.25"), 0.25)
        self.assertEqual(importer.parse_vector("0.1, 0.2, 0.3", 3), [0.1, 0.2, 0.3])
        self.assertIsNone(importer.parse_vector("0.1,broken", 2))


if __name__ == "__main__":
    unittest.main()
