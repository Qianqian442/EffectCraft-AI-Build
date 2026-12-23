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
if not builder_path.is_file():
    builder_path = Path(".github/scripts/build_nova_effect_runtime.py")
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
expected_fixed_texture_batch = {
    "nova.effect.aefractalnoise",
    "nova.effect.ccburnfilm",
    "nova.effect.cclens",
    "nova.effect.ccplastic",
    "nova.effect.ccradialblur",
    "nova.effect.ccsmear",
    "nova.effect.lightning",
    "nova.effect.turbulentdisplace",
}

expected_extended_pass_batch = {
    "nova.effect.godrays",  # 9-pass raymarch/glow chain; selected occluder layer is supplied by prepare_layer_textures()
    "nova.effect.sautopaint",  # 9-pass chain; source uses measured buffer origin for its layer geometry
    "nova.effect.heatdistortion",  # 12-pass chain with optional selected layer mask and runtime memory guards
    "nova.effect.deepglow",
    "nova.effect.unsharpmask",
    "nova.effect.bcclensblur",
    "nova.effect.bleed",
    "nova.effect.szglow",  # reviewed 10-pass chain; the renderer enforces the 128 MiB allocation cap
}

expected_dead_prepass_batch = {
    "com.alightcreative.effects.lumakey",
    "com.alightcreative.effects.lumakey2",
}
blocked_examples = {
    "nova.effect.addgrain",          # requires an external layer/mask input and margin padding
    "nova.effect.bcccrossglitch",    # requires image resources and fixed-size auxiliary textures
    "nova.effect.pedg",              # 29 passes exceed the bounded 16-pass mobile adapter
    "nova.effect.sedgerays",         # multi-target FBO pass (MRT) is not supported
    "nova.effect.stextureflux",       # multi-target FBO pass (MRT) is not supported
    "nova.effect.stextureplasma",     # multi-target FBO pass (MRT) is not supported
    "nova.effect.datamoshpro",        # requires history, audio, state, and layer textures
    "nova.effect.spsykoblobs",        # requires image and state textures
    "nova.effect.sfilmdamage",        # requires embedded image assets
    "nova.effect.layerstyles",        # requires backdrop and pattern-layer textures
    "nova.effect.bccmagicsharp",      # 19 passes exceed the bounded 16-pass adapter
    "nova.effect.cosmico",            # 24 passes exceed the bounded 16-pass adapter
    "nova.effect.sdistortchroma",     # 18 passes exceed the bounded 16-pass adapter
    "nova.effect.ssharpen",           # 49 passes exceed the bounded 16-pass adapter
    "nova.effect.sglint",             # 43 passes exceed the bounded 16-pass adapter
    "nova.effect.signal",             # 19 passes exceed the bounded 16-pass adapter
    "nova.effect.datamoshpro",     # requires temporal history, audio texture, and persistent state inputs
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

for xml, expected in (
    ('<texture id="a" src="buffer" width="64" height="65"/>', (64, 65)),
    ('<texture id="a" src="buffer"/>', (0, 0)),
):
    node = ET.fromstring(xml)
    assert builder.texture_runtime_dimensions(node) == expected

for xml in (
    '<texture id="a" src="buffer" width="64"/>',
    '<texture id="a" src="buffer" width="64.5" height="65"/>',
    '<texture id="a" src="buffer" width="4097" height="1"/>',
    '<texture id="a" src="buffer" width="2048" height="2049"/>',
    '<texture id="a" src="buffer" width="64" height="65" scale="0.5"/>',
):
    try:
        builder.texture_runtime_dimensions(ET.fromstring(xml))
    except ValueError:
        pass
    else:
        raise AssertionError(f"unsafe fixed texture dimensions were accepted: {xml}")

assert builder.texture_runtime_filter(ET.fromstring('<texture id="a" src="buffer"/>')) == "Default"
assert builder.texture_runtime_filter(ET.fromstring('<texture id="a" src="buffer" filter="nearest"/>')) == "Nearest"
assert builder.texture_runtime_filter(ET.fromstring('<texture id="a" src="buffer" filter="bilinear"/>')) == "Linear"
assert builder.texture_runtime_requires_float(ET.fromstring('<texture id="a" src="buffer" precision="highp"/>'))
assert not builder.texture_runtime_requires_float(ET.fromstring('<texture id="a" src="buffer" precision="mediump"/>'))

for xml, helper in (
    ('<texture id="a" src="buffer" filter="cubic"/>', builder.texture_runtime_filter),
    ('<texture id="a" src="buffer" precision="fp64"/>', builder.texture_runtime_requires_float),
):
    try:
        helper(ET.fromstring(xml))
    except ValueError:
        pass
    else:
        raise AssertionError(f"unsupported sampler metadata was accepted: {xml}")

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

    # God Rays must retain its selected layer input as a sampler, never as an FBO target.
    godrays_row = by_id["nova.effect.godrays"]
    godrays_xml = ET.fromstring(zf.read("effects_xml/" + godrays_row.get("file")))
    godrays_textures = [n for n in list(godrays_xml.find("params")) if n.tag.lower() == "texture"]
    godrays_layer = [n for n in godrays_textures if n.get("id") == "occLayerImg"]
    assert len(godrays_layer) == 1 and builder.is_supported_layer_texture(godrays_layer[0])
    assert "occLayerImg" not in {p.get("target") for p in list(godrays_xml.find("passes"))}

    # Heat Distortion's source XML declares an optional (transparent by default)
    # layer mask, which the selected-layer bridge now models as a first-class input.
    heat_row = by_id["nova.effect.heatdistortion"]
    heat_root = ET.fromstring(zf.read("effects_xml/" + heat_row.get("file")))
    heat_textures = [n for n in list(heat_root.find("params")) if n.tag.lower() == "texture"]
    heat_layer = [n for n in heat_textures if n.get("id") == "layerMask"]
    heat_buffers = [n for n in heat_textures if n.get("src") == "buffer"]
    heat_passes = list(heat_root.find("passes"))
    assert len(heat_layer) == 1 and builder.is_supported_layer_texture(heat_layer[0])
    assert builder.texture_uses_transparent_fallback(heat_layer[0])
    assert builder.runtime_texture_source("nova.effect.heatdistortion", heat_layer[0]) == "Layer"
    assert len(heat_passes) == 12 and len(heat_buffers) == 8
    assert {p.get("target") for p in heat_passes[:-1]} == {n.get("id") for n in heat_buffers}
    assert builder.layer_texture_param_rows(heat_layer) == [
        'LayerParamSpec { id: "layerMask", name: "图层蒙版", hidden: false }'
    ]
    
    # SAutoPaint's legacy source assumed that the input layer was centered in the
    # effect buffer. Adapt that contract to the host's actual Buf.offset.
    paint_row = by_id["nova.effect.sautopaint"]
    paint_root = ET.fromstring(zf.read("effects_xml/" + paint_row.get("file")))
    paint_shader = (paint_root.findtext("shader") or "").strip()
    paint_textures = [n for n in list(paint_root.find("params")) if n.tag.lower() == "texture"]
    paint_layer = [n for n in paint_textures if n.get("id") == "maskImg"]
    paint_buffers = [n for n in paint_textures if n.get("src") == "buffer"]
    paint_passes = list(paint_root.find("passes"))
    normalized_paint = builder.normalize_sautopaint_layer_origin("nova.effect.sautopaint", paint_shader)
    paint_targets = [p.get("target") for p in paint_passes[:-1] if p.get("target")]
    assert len(paint_layer) == 1 and builder.is_supported_layer_texture(paint_layer[0])
    assert builder.texture_uses_transparent_fallback(paint_layer[0])
    assert len(paint_passes) == 9 and len(paint_buffers) == 8
    assert set(paint_targets) == {n.get("id") for n in paint_buffers}
    assert "acCamadaOrigem" in normalized_paint
    assert "gInicio = (gT - gN) / 2;" not in normalized_paint
    assert "gInicio = clamp(ivec2(floor(acCamadaOrigem * vec2(gT)" in normalized_paint
    assert builder.layer_texture_param_rows(paint_layer) == [
        'LayerParamSpec { id: "maskImg", name: "图层蒙版", hidden: false }'
    ]

    for effect_id in sorted(expected_new_batch | expected_fixed_texture_batch | expected_extended_pass_batch | expected_dead_prepass_batch | blocked_examples):
        row = by_id[effect_id]
        xml_name = row.get("file")
        root = ET.fromstring(zf.read("effects_xml/" + xml_name))
        shader = (root.findtext("shader") or "").strip()
        pass_count = len(list(root.find("passes"))) if root.find("passes") is not None else 0
        if effect_id in expected_dead_prepass_batch:
            removed = builder.prune_unreferenced_pass_buffers(
                (row.get("stage") or "image").strip().lower(),
                (row.get("impl") or "none").strip().lower(),
                root,
                shader,
            )
            assert removed, f"{effect_id} did not prove its prepasses were dead"
            assert root.find("passes") is None, f"{effect_id} retained dead multipass nodes"
            assert pass_count >= 2
            shader = builder.normalize_gles_reserved_identifiers(shader)
            shader = builder.normalize_gles_host_symbols(shader)
            texture_ids = builder.single_pass_content_texture_ids(
                [n for n in list(root.find("params")) if n.tag.lower() == "texture"]
            )
            assert texture_ids is not None, f"{effect_id} has an unsupported input texture contract"
            shader = builder.normalize_single_pass_gles_shader_source(shader, set(texture_ids))
            accepted_single = builder.is_auto_gles_candidate(
                (row.get("stage") or "image").strip().lower(),
                (row.get("impl") or "none").strip().lower(),
                0,
                root,
                shader,
            )
            assert accepted_single, f"{effect_id} dead-prepass shader failed the single-pass GLES contract"
            continue
        accepted = builder.is_auto_gles_multipass_candidate(
            effect_id,
            (row.get("stage") or "image").strip().lower(),
            (row.get("impl") or "none").strip().lower(),
            pass_count,
            root,
            shader,
        )
        if effect_id == "nova.effect.szglow":
            assert pass_count == 10, f"szglow source pass count changed: {pass_count}"
        if effect_id in expected_new_batch | expected_fixed_texture_batch | expected_extended_pass_batch:
            assert accepted, f"{effect_id} did not enter the scale/fixed-buffer multipass adapter"
            checked.add(effect_id)
        else:
            assert not accepted, f"{effect_id} must remain blocked pending its missing runtime feature"

expected_all = expected_new_batch | expected_fixed_texture_batch | expected_extended_pass_batch
assert checked == expected_all
print(f"PASS: {len(expected_new_batch)} scaled + {len(expected_fixed_texture_batch)} fixed-buffer + {len(expected_extended_pass_batch)} extended-pass effects satisfy the bounded GLES contract.")
print(f"PASS: {len(expected_dead_prepass_batch)} source effects with provably dead prepasses pass the single-pass contract.")
print(f"PASS: {len(blocked_examples)} external-resource/MRT/over-limit cases remain blocked.")
print("PASS: scale/downsample, fixed dimensions, sampler filters, and float precision declarations are bounded and validated.")
