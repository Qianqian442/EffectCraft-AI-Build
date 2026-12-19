#!/usr/bin/env python3
"""Find safe next Nova GLES adapter batches from actual XML/shader source."""
from __future__ import annotations
import importlib.util
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

if len(sys.argv) != 3:
    raise SystemExit("usage: inspect_nova_adapter_opportunities.py <archive.zip> <runtime-report.json>")
archive_path = Path(sys.argv[1])
report_path = Path(sys.argv[2])
module_path = Path("project/.github/scripts/build_nova_effect_runtime.py")
spec = importlib.util.spec_from_file_location("nova_runtime_builder", module_path)
builder = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = builder
spec.loader.exec_module(builder)
report = json.loads(report_path.read_text(encoding="utf-8"))
plan_path = report_path.with_name("nova-effect-execution-plan.json")
execution_plan = json.loads(plan_path.read_text(encoding="utf-8"))
rejected = report.get("single_pass_gles_rejection_ids", {})
catalog_only = set()
for ids in rejected.values():
    catalog_only.update(ids)

out = {
    "archive": archive_path.name,
    "candidate_count": len(catalog_only),
    "reason_counts": report.get("single_pass_gles_rejection_counts", {}),
    "candidate_groups": {},
    "safe_adapter_shortlist": [],
    "must_remain_blocked": [],
}
with zipfile.ZipFile(archive_path) as zf:
    catalog = json.loads(zf.read("effects_catalog.json"))
    by_id = {item.get("id"): item for item in catalog}
    for reason, ids in rejected.items():
        rows = []
        for effect_id in ids:
            item = by_id.get(effect_id, {})
            xml_name = item.get("file")
            root = None
            shader = ""
            params = []
            if xml_name:
                try:
                    root = ET.fromstring(zf.read("effects_xml/" + xml_name))
                    shader = (root.findtext("shader") or "").strip()
                    params_node = root.find("params")
                    params = list(params_node) if params_node is not None else []
                except (KeyError, ET.ParseError, UnicodeDecodeError):
                    pass
            controls = [n for n in params if n.tag.lower() not in {"texture", "section", "tip"}]
            textures = [n for n in params if n.tag.lower() == "texture"]
            tags = sorted({n.tag.lower() for n in controls})
            host_tokens = sorted(builder.unresolved_gles_host_tokens(shader)) if shader else []
            sampler_calls = sorted(set(re.findall(
                r"\b(?:texture|textureLod|textureGrad|textureGather|texelFetch|textureSize)\s*\(\s*([A-Za-z_]\w*)\s*,",
                builder.strip_glsl_comments(shader)
            ))) if shader else []
            unknown_samplers = sorted(set(sampler_calls) - {n.get("id", "") for n in textures})
            row = {
                "id": effect_id,
                "name": item.get("name_en") or item.get("name") or effect_id,
                "xml": xml_name,
                "stage": (item.get("stage") or "image").lower(),
                "implementation": (item.get("impl") or "none").lower(),
                "pass_count": len(list(root.find("passes"))) if root is not None and root.find("passes") is not None else 0,
                "xml_catalog": root.get("catalog", "true") if root is not None else None,
                "control_types": tags,
                "parameter_count": len(controls),
                "texture_inputs": [dict(n.attrib) for n in textures],
                "unresolved_host_tokens": host_tokens,
                "sampler_calls": sampler_calls,
                "undeclared_samplers": unknown_samplers,
                "shader_chars": len(shader),
                "vertex_stage": bool(shader and builder.is_vertex_stage_shader_source(shader)),
            }
            rows.append(row)
            structurally_simple = (
                row["stage"] == "image"
                and row["implementation"] == "glsl"
                and row["pass_count"] == 0
                and bool(shader)
                and root is not None
                and root.get("catalog", "true").strip().lower() != "false"
                and not host_tokens
                and not unknown_samplers
                and not row["vertex_stage"]
                and builder.single_pass_content_texture_ids(textures) is not None
                and not ({"uniform"} & set(re.findall(r"\buniform\b", builder.strip_glsl_comments(shader))))
            )
            if reason == "unsupported_parameter_control_type" and structurally_simple:
                out["safe_adapter_shortlist"].append({"reason": reason, **row})
            elif reason in {"shader_version_or_extension_directive", "source_declares_uniforms", "unsupported_host_uniform", "unknown_private_symbol", "undeclared_external_sampler"}:
                out["must_remain_blocked"].append({"reason": reason, **row})
        out["candidate_groups"][reason] = rows


def multipass_rejection_reason(effect_id, item, zf):
    if (item.get("stage") or "image").lower() != "image" or (item.get("impl") or "none").lower() != "glsl":
        return "not_image_glsl"
    xml_name = item.get("file")
    if not xml_name:
        return "missing_xml_file"
    try:
        root = ET.fromstring(zf.read("effects_xml/" + xml_name))
        shader = (root.findtext("shader") or "").strip()
    except (KeyError, ET.ParseError, UnicodeDecodeError):
        return "missing_or_invalid_xml"
    if root.get("catalog", "true").strip().lower() == "false":
        return "xml_catalog_disabled"
    params = root.find("params")
    nodes = list(params) if params is not None else []
    textures = [n for n in nodes if n.tag.lower() == "texture"]
    controls = [n for n in nodes if n.tag.lower() not in {"texture", "section", "tip"}]
    passes_node = root.find("passes")
    passes = list(passes_node) if passes_node is not None else []
    if len(passes) < 2 or len(passes) > 8:
        return "pass_count_outside_2_to_8"
    if len(textures) < 2:
        return "requires_multiple_texture_inputs"
    texture_ids = [n.get("id", "") for n in textures]
    if len(set(texture_ids)) != len(texture_ids) or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", x) for x in texture_ids):
        return "invalid_or_duplicate_texture_ids"
    inputs = [n for n in textures if n.get("id") == "inputImg" and builder.texture_source_type(n) == "content"]
    buffers = [n for n in textures if n.get("id") != "inputImg" and builder.texture_source_type(n) == "buffer"]
    if len(inputs) != 1 or len(buffers) != len(textures) - 1 or not buffers:
        return "external_or_nonbuffer_texture"
    allowed_texture_attrs = {
        "id", "src", "srcType", "scale", "downsample", "width", "height",
        "filter", "precision", "label", "group", "empty",
    }
    if any(set(n.attrib) - allowed_texture_attrs for n in textures):
        return "texture_attributes_need_runtime_mapping"
    try:
        for node in textures:
            builder.texture_runtime_scale(node)
            builder.texture_runtime_dimensions(node)
            builder.texture_runtime_filter(node)
            builder.texture_runtime_requires_float(node)
    except (ValueError, TypeError):
        return "invalid_texture_metadata"
    if any(set(n.attrib) - {"target", "skipIfZero", "skipIfEqual", "skipIfDifferent"} for n in passes):
        return "pass_attributes_need_runtime_mapping"
    buffer_ids = {n.get("id") for n in buffers}
    targets = []
    for index, node in enumerate(passes):
        raw = (node.get("target") or "").strip()
        values = [x.strip() for x in re.split(r"[,|]", raw) if x.strip()]
        if len(values) > 1:
            return "multiple_render_targets_need_mrt"
        value = values[0] if values else ""
        if index == len(passes) - 1:
            if value:
                return "final_pass_has_intermediate_target"
        elif value not in buffer_ids:
            return "intermediate_target_not_declared_buffer"
        targets.append(value)
    if set(targets[:-1]) != buffer_ids:
        return "buffer_target_not_written_by_pass"
    if any(n.tag.lower() not in builder.GLSL_CONTROL_UNIFORMS for n in controls):
        return "unsupported_parameter_control_type"
    ids = [n.get("id") for n in controls]
    if any(not x or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", x) for x in ids) or len(set(ids)) != len(ids):
        return "invalid_or_duplicate_parameter_ids"
    shader = builder.normalize_gles_host_symbols(builder.strip_glsl_comments(shader))
    if "acPass" not in shader:
        return "shader_does_not_use_pass_index"
    if re.search(r"\buniform\b", shader):
        return "shader_declares_uniforms"
    if re.search(r"^\s*#(?:version|extension)\b", shader, re.MULTILINE):
        return "shader_version_or_extension"
    if re.search(r"\bvs_(?:COLOR\d+|TEXCOORD[1-9]\d*)\b", shader):
        return "mesh_vertex_attribute_dependency"
    if re.search(r"\bhlslcc_mtx[A-Za-z0-9_]*\b", shader):
        return "unity_matrix_dependency"
    if re.search(r"\b(?:samplerCube|sampler2DArray|imageStore|imageLoad)\b", shader):
        return "unsupported_texture_type_or_image_ops"
    host = builder.unresolved_gles_host_tokens(shader)
    if host - set(builder.GLSL_HOST_UNIFORMS) - {"acScreenNorm"}:
        return "unsupported_host_uniform"
    sampler_calls = set(re.findall(r"\b(?:texture|textureLod|textureGrad|textureGather|texelFetch|textureSize)\s*\(\s*([A-Za-z_]\w*)\s*,", shader))
    sampler_params = re.findall(r"(?:\(|,)\s*(?:in\s+)?sampler2D\s+([A-Za-z_]\w*)\s*(?=[,)])", shader)
    if len(re.findall(r"\bsampler2D\b", shader)) != len(sampler_params):
        return "sampler_declaration_needs_runtime_mapping"
    allowed = set(texture_ids) | set(sampler_params)
    if not sampler_calls or sampler_calls - allowed:
        return "undeclared_external_sampler"
    return "unknown_multipass_rejection"

multipass_groups = Counter()
multipass_examples = defaultdict(list)
multipass_runnable = []
with zipfile.ZipFile(archive_path) as zf:
    catalog = json.loads(zf.read("effects_catalog.json"))
    by_id = {item.get("id"): item for item in catalog}
    for row in execution_plan.get("effects", []):
        if row.get("execution_class") != "glsl_image_multipass":
            continue
        effect_id = row.get("source_id")
        item = by_id.get(effect_id, {})
        reason = multipass_rejection_reason(effect_id, item, zf)
        if effect_id in report.get("runnable_multipass_source_ids", []):
            multipass_runnable.append(effect_id)
        else:
            multipass_groups[reason] += 1
            if len(multipass_examples[reason]) < 20:
                multipass_examples[reason].append(effect_id)
out["multipass"] = {
    "total_candidates": sum(1 for row in execution_plan.get("effects", []) if row.get("execution_class") == "glsl_image_multipass"),
    "currently_runnable": len(multipass_runnable),
    "currently_runnable_ids": multipass_runnable,
    "rejection_counts": dict(multipass_groups.most_common()),
    "rejection_examples": dict(multipass_examples),
}

out["safe_adapter_shortlist"].sort(key=lambda x: (x["parameter_count"], x["id"]))
Path("nova-adapter-opportunity-report.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(json.dumps({
    "candidate_count": out["candidate_count"],
    "safe_adapter_shortlist_count": len(out["safe_adapter_shortlist"]),
    "safe_adapter_shortlist": out["safe_adapter_shortlist"],
    "reason_counts": out["reason_counts"],
    "multipass": out.get("multipass", {}),
    "groups": {
        k: {
            "count": len(v),
            "common_control_types": Counter(t for row in v for t in row["control_types"]).most_common(12),
            "common_host_tokens": Counter(t for row in v for t in row["unresolved_host_tokens"]).most_common(12),
            "examples": [row["id"] for row in v[:10]],
        }
        for k, v in out["candidate_groups"].items()
    }
}, ensure_ascii=False, indent=2))
