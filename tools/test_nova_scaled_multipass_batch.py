#!/usr/bin/env python3
"""Regression tests for the first scale-aware Nova GLES multipass expansion batch."""
from __future__ import annotations
import importlib.util
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

if len(sys.argv) != 2:
    raise SystemExit("usage: test_nova_scaled_multipass_batch.py <nova-effects.zip>")
builder_path = Path("project/.github/scripts/build_nova_effect_runtime.py")
spec = importlib.util.spec_from_file_location("nova_runtime_builder", builder_path)
builder = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = builder
spec.loader.exec_module(builder)

expected_new_batch = {
    "nova.effect.am-feather",
    "nova.effect.am-smooth-edges",
    "nova.effect.bccraysring",
    "nova.effect.bccrain",
    "nova.effect.holomatrix",
    "nova.effect.lightrays",
    "nova.effect.mosaic",
    "nova.effect.shadowstudio",
    "nova.effect.sl-stardust",
    "nova.effect.tc-3d-stroke",
    "nova.effect.tc-mir",
    "nova.effect.tc-particular",
    "nova.effect.tc-shine",
    "nova.effect.tc-starglow",
    "nova.effect.tc-tao",
    "nova.effect.textbox2",
    "nova.effect.tonecraft",
    "nova.effect.uniedgeglow",
}
blocked_examples = {
    "nova.effect.addgrain",          # requires an external layer/mask input and margin padding
    "nova.effect.bcccrossglitch",    # requires image resources and fixed-size auxiliary textures
    "nova.effect.szglow",            # exceeds the current eight-pass mobile bound
    "nova.effect.ao",                # source XML is explicitly catalog-disabled
}

for xml, expected in (
    ('<texture id="a" src="buffer" scale="0.5"/>', 0.5),
    ('<texture id="a" srcType="buffer" downsample="2"/>', 0.5),
    ('<texture id="a" src="buffer" scale="0.25" downsample="4"/>', 0.25),
    ('<texture id="a" src="buffer"/>', 1.0),
):
    node = ET.fromstring(xml)
    actual = builder.texture_runtime_scale(node)
    assert abs(actual - expected) < 1e-7, (xml, actual, expected)

for xml in (
    '<texture id="a" src="buffer" scale="0"/>',
    '<texture id="a" src="buffer" scale="2"/>',
    '<texture id="a" src="buffer" downsample="0"/>',
    '<texture id="a" src="buffer" scale="0.5" downsample="4"/>',
    '<texture id="a" src="buffer" downsample="1.5"/>',
):
    try:
        builder.texture_runtime_scale(ET.fromstring(xml))
    except ValueError:
        pass
    else:
        raise AssertionError(f"unsafe scale was accepted: {xml}")

archive = Path(sys.argv[1])
checked = set()
with zipfile.ZipFile(archive) as zf:
    catalog = __import__("json").loads(zf.read("effects_catalog.json"))
    by_id = {row.get("id"): row for row in catalog}
    missing = expected_new_batch - set(by_id)
    if missing:
        raise SystemExit(f"Expected source IDs missing from archive: {sorted(missing)}")

    for effect_id in sorted(expected_new_batch | blocked_examples):
        row = by_id[effect_id]
        xml_name = row.get("file")
        root = ET.fromstring(zf.read("effects_xml/" + xml_name))
        shader = (root.findtext("shader") or "").strip()
        params = root.find("params")
        pass_count = len(list(root.find("passes"))) if root.find("passes") is not None else 0
        accepted = builder.is_auto_gles_multipass_candidate(
            effect_id,
            (row.get("stage") or "image").strip().lower(),
            (row.get("impl") or "none").strip().lower(),
            pass_count,
            root,
            shader,
        )
        if effect_id in expected_new_batch:
            assert accepted, f"{effect_id} did not enter the scaled multipass adapter"
            checked.add(effect_id)
        else:
            assert not accepted, f"{effect_id} must remain blocked pending its missing runtime feature"

assert checked == expected_new_batch
print(f"PASS: {len(checked)} new scaled multipass source effects satisfy the bounded GLES contract.")
print(f"PASS: {len(blocked_examples)} external-resource/MRT/over-limit cases remain blocked.")
print("PASS: scale and downsample declarations are finite, bounded, and conflict-checked.")
