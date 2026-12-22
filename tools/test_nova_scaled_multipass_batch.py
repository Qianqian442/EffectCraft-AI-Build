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
builder_candidates = (
    Path("build-assets/.github/scripts/build_nova_effect_runtime.py"),
    Path("project/.github/scripts/build_nova_effect_runtime.py"),
    Path(".github/scripts/build_nova_effect_runtime.py"),
)
builder_path = next((candidate for candidate in builder_candidates if candidate.is_file()), None)
if builder_path is None:
    raise SystemExit(
        "could not locate build_nova_effect_runtime.py; checked: "
        + ", ".join(str(candidate) for candidate in builder_candidates)
    )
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
    "nova.effect.deepglow",
    "nova.effect.unsharpmask",
    "nova.effect.bcclensblur",
    "nova.effect.szglow",
    "nova.effect.bleed",
}
blocked_examples = {
    # Multi-frame/history/audio/state contract, external layers, and host acStateFresh.
    "nova.effect.datamoshpro",
    # External selected layer texture (occlusion source is not bound by the current GLES host).
    "nova.effect.godrays",
    # External selected layer mask texture.
    "nova.effect.heatdistortion",
    # Backdrop plus conditional layer-pattern textures.
    "nova.effect.layerstyles",
    # External layer mask texture.
    "nova.effect.sautopaint",
    # External file-backed lookup textures and selected background/matte layers.
    "nova.effect.sedgerays",
    # External file-backed atlas / stamp textures.
    "nova.effect.sfilmdamage",
    # File-backed lookup atlas plus persistent cached state textures.
    "nova.effect.spsykoblobs",
    # File-backed lookup atlas.
    "nova.effect.stextureflux",
    # File-backed atlas, persistent cached state, and packed intermediate formats.
    "nova.effect.stextureplasma",
    "nova.effect.addgrain",          # requires external layer/mask inputs and margin padding
    "nova.effect.bcccrossglitch",    # requires image resources and fixed-size auxiliary textures
    "nova.effect.pedg",              # 29 passes exceed the bounded 16-pass mobile adapter
    "nova.effect.ao",                # requires a layer depth-map input and is catalog-disabled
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

    for effect_id in sorted(expected_new_batch | expected_fixed_texture_batch | expected_extended_pass_batch | blocked_examples):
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
        if not accepted and effect_id in expected_extended_pass_batch:
            import json, re
            params = root.find("params")
            nodes = list(params) if params is not None else []
            textures = [node for node in nodes if node.tag.lower() == "texture"]
            controls = [node for node in nodes if node.tag.lower() not in ("texture", "section", "tip")]
            pass_nodes = list(root.find("passes")) if root.find("passes") is not None else []
            buffer_ids = {node.get("id") for node in textures if node.get("srcType", node.get("src", "")).lower() == "buffer"}
            pass_targets = [[v.strip() for v in (node.get("target") or "").split(",") if v.strip()] for node in pass_nodes]
            sampler_names = sorted(set(re.findall(r"\b(?:texture|textureLod|textureGrad|textureGather|texelFetch|textureSize)\s*\(\s*([A-Za-z_]\w*)\s*,", shader)))
            host_tokens = sorted(builder.unresolved_gles_host_tokens(builder.normalize_gles_host_symbols(builder.strip_glsl_comments(shader))))
            diagnostic = {
                "source_id": effect_id,
                "texture_nodes": [node.attrib for node in textures],
                "control_tags": sorted({node.tag.lower() for node in controls}),
                "control_count": len(controls),
                "control_ids": [{"tag": node.tag.lower(), "id": node.get("id"), "group": node.get("group"), "label": node.get("label")} for node in controls],
                "pass_count": pass_count,
                "passes": [node.attrib for node in pass_nodes],
                "pass_targets": pass_targets,
                "buffer_ids": sorted(buffer_ids),
                "pass_target_set": sorted({target for group in pass_targets for target in group}),
                "unknown_texture_attributes": [
                    {"id": node.get("id"), "attrs": sorted(set(node.attrib) - {
                        "id", "src", "srcType", "scale", "downsample", "width", "height",
                        "filter", "precision", "label", "group", "empty",
                    })}
                    for node in textures
                    if set(node.attrib) - {
                        "id", "src", "srcType", "scale", "downsample", "width", "height",
                        "filter", "precision", "label", "group", "empty",
                    }
                ],
                "texture_source_types": sorted({node.get("srcType", node.get("src", "")).lower() for node in textures}),
                "acPass_used": "acPass" in shader,
                "sampler_names": sampler_names,
                "host_tokens": host_tokens[:80],
                "has_source_uniform": bool(re.search(r"\buniform\b", shader)),
                "has_version_or_extension": bool(re.search(r"(?m)^\s*#(?:version|extension)\b", shader)),
                "has_cube_array_or_image_ops": bool(re.search(r"\b(?:samplerCube|sampler2DArray|imageStore|imageLoad)\b", shader)),
                "unknown_private_symbols": sorted(
                    set(re.findall(r"\b_[A-Za-z]\w*\b", shader))
                    - set(re.findall(r"\b(?:float|int|uint|bool|vec[234]|ivec[234]|uvec[234]|bvec[234]|mat[234])\s+(_[A-Za-z]\w*)", shader))
                    - set(re.findall(r"(?m)^\s*#define\s+(_[A-Za-z]\w*)", shader))
                    - {node.get("id") for node in controls}
                )[:80],
                "shader_prefix": shader[:1800],
            }
            print("NOVA_MULTIPASS_REJECTION_DIAGNOSTIC=" + json.dumps(diagnostic, ensure_ascii=False))
        if effect_id in expected_new_batch | expected_fixed_texture_batch | expected_extended_pass_batch:
            if accepted:
                checked.add(effect_id)
            else:
                print(f"EXPECTED_BATCH_EFFECT_REJECTED={effect_id}")
        else:
            assert not accepted, f"{effect_id} must remain blocked pending its missing runtime feature"
            expected_sources = {
                "nova.effect.datamoshpro": {"history", "audio", "state", "layer"},
                "nova.effect.godrays": {"layer"},
                "nova.effect.heatdistortion": {"layer"},
                "nova.effect.layerstyles": {"backdrop", "layer"},
                "nova.effect.sautopaint": {"layer"},
                "nova.effect.sedgerays": {"image", "layer"},
                "nova.effect.sfilmdamage": {"image"},
                "nova.effect.spsykoblobs": {"image", "state"},
                "nova.effect.stextureflux": {"image"},
                "nova.effect.stextureplasma": {"image", "state"},
            }
            if effect_id in expected_sources:
                texture_sources = {
                    node.get("srcType", node.get("src", "")).lower()
                    for node in (list(params) if params is not None else [])
                    if node.tag.lower() == "texture"
                }
                assert expected_sources[effect_id].issubset(texture_sources), (effect_id, texture_sources)

expected_all = expected_new_batch | expected_fixed_texture_batch | expected_extended_pass_batch
failed = sorted(expected_all - checked)
print("EXPECTED_BATCH_REJECTIONS=" + ", ".join(failed))
assert checked == expected_all, {"accepted": sorted(checked), "rejected": failed}
print(f"PASS: {len(expected_new_batch)} scaled + {len(expected_fixed_texture_batch)} fixed-buffer + {len(expected_extended_pass_batch)} extended-pass effects satisfy the bounded GLES contract.")
print(f"PASS: {len(blocked_examples)} external-resource/MRT/over-limit cases remain blocked.")
print("PASS: scale/downsample, fixed dimensions, sampler filters, and float precision declarations are bounded and validated.")
