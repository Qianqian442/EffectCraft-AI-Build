#!/usr/bin/env python3
"""Read-only structural audit; never copies, compiles, or executes archive payloads."""
from __future__ import annotations
import hashlib, json, sys, zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

archive = Path(sys.argv[1] if len(sys.argv) > 1 else "vendor/nova-effects-source/Nova效果库-完整提取.zip")
output = Path(sys.argv[2] if len(sys.argv) > 2 else "nova-archive-audit.json")
if not archive.is_file():
    raise SystemExit(f"Archive not found: {archive}")
h = hashlib.sha256()
with archive.open("rb") as f:
    for chunk in iter(lambda: f.read(1024 * 1024), b""):
        h.update(chunk)
sha256 = h.hexdigest()

with zipfile.ZipFile(archive) as z:
    bad = z.testzip()
    if bad:
        raise SystemExit(f"ZIP CRC failure: {bad}")
    names = [n for n in z.namelist() if not n.endswith("/")]
    name_set = set(names)
    def read(name):
        try: return z.read(name).decode("utf-8", "replace")
        except KeyError: return ""
    readme, license_text = read("README.md"), read("LICENSE")
    catalog_name = next((n for n in names if n.lower().endswith("effects_catalog.json")), None)
    catalog = json.loads(read(catalog_name)) if catalog_name else []
    if not isinstance(catalog, list):
        raise SystemExit("effects_catalog.json must be a JSON array")
    xmls = [n for n in names if n.startswith("effects_xml/") and n.lower().endswith(".xml")]
    js = [n for n in names if n.startswith("scripts_js/") and n.lower().endswith((".js", ".mjs"))]
    shaders = [n for n in names if n.startswith("shaders/") and n.lower().endswith((".frag", ".vert", ".glsl", ".comp"))]
    runtime = [n for n in names if n.startswith("shaders_runtime/") and n.lower().endswith((".frag", ".vert", ".glsl", ".comp"))]
    stage_counts, category_counts, impl_counts = Counter(), Counter(), Counter()
    xml_errors, decomp_files, missing = [], [], []
    parameter_elements = 0
    reserved_sources = {"content", "buffer", "layer", "spectrum", "waveform", "transparent", "input", "source"}
    for name in xmls:
        raw = z.read(name)
        head = raw[:10000].decode("utf-8", "replace").lower()
        if any(s in head for s in ("decompiled", "apktool", "data.unity3d", "reverse engineered", "extracted from")):
            decomp_files.append(name)
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as exc:
            xml_errors.append({"file": name, "error": str(exc)})
            continue
        stage_counts[root.attrib.get("stage", "unspecified")] += 1
        category_counts[root.attrib.get("category", "uncategorized") or "uncategorized"] += 1
        parameter_elements += sum(1 for e in root.iter() if e.tag.lower() in {
            "slider", "color", "point", "switch", "selector", "xyz", "angle", "vector", "texture"
        })
        if any(e.tag.lower() == "script" for e in root.iter()): impl_counts["script-tagged"] += 1
        if any(e.tag.lower() == "shader" for e in root.iter()): impl_counts["shader-tagged"] += 1
        for e in root.iter():
            for attr in ("file", "path", "thumb", "src"):
                value = e.attrib.get(attr, "").strip()
                if not value or value.lower() in reserved_sources or value.startswith(("http://", "https://", "content:")):
                    continue
                # Runtime texture aliases are not packaged assets; only path-like references are checked.
                if attr == "src" and "/" not in value and "." not in value:
                    continue
                candidate = value.lstrip("./")
                if candidate not in name_set and not any(n.endswith("/" + candidate) for n in name_set):
                    missing.append({"file": name, "attribute": attr, "reference": value})
    ids = [str(x.get("id", "")) for x in catalog if isinstance(x, dict)]
    duplicate_ids = sorted({x for x in ids if ids.count(x) > 1})
    impl_catalog = Counter(str(x.get("impl", "unspecified")) for x in catalog if isinstance(x, dict))
    report = {
        "archive": str(archive), "archive_size_bytes": archive.stat().st_size, "sha256": sha256,
        "zip_entries": len(z.infolist()), "zip_file_entries": len(names), "zip_crc_check": "passed",
        "catalog_effects": len(catalog), "unique_catalog_ids": len(set(ids)), "duplicate_catalog_ids": duplicate_ids,
        "xml_effect_files": len(xmls), "xml_parse_errors": xml_errors, "xml_parameter_elements": parameter_elements,
        "javascript_files": len(js), "shader_files": len(shaders), "runtime_shader_files": len(runtime),
        "catalog_implementation_counts": dict(impl_catalog), "xml_stage_counts": dict(stage_counts),
        "xml_category_counts": dict(category_counts), "xml_implementation_markers": dict(impl_counts),
        "xml_decompilation_markers": len(decomp_files), "decompilation_marker_examples": decomp_files[:50],
        "unresolved_path_like_asset_references": len(missing), "unresolved_asset_examples": missing[:100],
        "license_file_present": bool(license_text.strip()),
        "readme_provenance_excerpt": [x.strip() for x in readme.splitlines() if any(k in x.lower() for k in ("apk", "decompil", "extracted", "license", "licence"))][:30],
        "source_provenance_status": "MIXED_OR_UNVERIFIED",
        "legal_review_required": True,
        "legal_review_reason": "A bundled MIT notice is present, but the README describes APK extraction and XML files contain decompilation markers. The notice alone does not establish redistribution rights for third-party code, shaders, scripts, or assets.",
        "integration_status": "NOT_IMPORTED",
        "runtime_validation": "NOT_PERFORMED",
        "limitations": [
            "Metadata/XML structural audit only; GLSL, JS, native stages, multipass graphs and GPU output were not compiled or executed.",
            "Catalog presence is not proof of runnable effects.",
            "No APK embedding, export validation, or Android device testing was performed."
        ]
    }
output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({k: report[k] for k in (
    "archive_size_bytes", "sha256", "zip_entries", "catalog_effects", "unique_catalog_ids",
    "xml_effect_files", "xml_parse_errors", "xml_parameter_elements", "javascript_files",
    "shader_files", "runtime_shader_files", "xml_decompilation_markers",
    "unresolved_path_like_asset_references", "source_provenance_status", "integration_status"
)}, ensure_ascii=False, indent=2))
