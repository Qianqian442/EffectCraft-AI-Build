#!/usr/bin/env python3
"""Find safe next Nova GLES adapter batches from actual XML/shader source."""
from __future__ import annotations
import importlib.util
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

if len(sys.argv) != 3:
    raise SystemExit("usage: inspect_nova_adapter_opportunities.py <archive.zip> <runtime-report.json>")
archive_path = Path(sys.argv[1])
report_path = Path(sys.argv[2])
module_path = Path(".github/scripts/build_nova_effect_runtime.py")
spec = importlib.util.spec_from_file_location("nova_runtime_builder", module_path)
builder = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = builder
spec.loader.exec_module(builder)
report = json.loads(report_path.read_text(encoding="utf-8"))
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

out["safe_adapter_shortlist"].sort(key=lambda x: (x["parameter_count"], x["id"]))
Path("nova-adapter-opportunity-report.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(json.dumps({
    "candidate_count": out["candidate_count"],
    "safe_adapter_shortlist_count": len(out["safe_adapter_shortlist"]),
    "safe_adapter_shortlist": out["safe_adapter_shortlist"],
    "reason_counts": out["reason_counts"],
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
