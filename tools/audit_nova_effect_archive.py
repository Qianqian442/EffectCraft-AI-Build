#!/usr/bin/env python3
"""Read-only structural audit for the Nova effects archive.

This tool does not copy, compile, execute, or import shader/script payloads.
It emits an inventory and provenance/licensing review flags for human review.
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ARCHIVE = Path(sys.argv[1] if len(sys.argv) > 1 else "vendor/nova-effects-source/Nova效果库-完整提取.zip")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "nova-archive-audit.json")

def read_text(zf: zipfile.ZipFile, name: str) -> str:
    try:
        return zf.read(name).decode("utf-8", "replace")
    except KeyError:
        return ""

def main() -> int:
    if not ARCHIVE.is_file():
        raise SystemExit(f"Archive not found: {ARCHIVE}")
    digest = hashlib.sha256()
    with ARCHIVE.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    sha256 = digest.hexdigest()

    with zipfile.ZipFile(ARCHIVE) as zf:
        bad_member = zf.testzip()
        if bad_member:
            raise SystemExit(f"ZIP CRC failure: {bad_member}")
        names = [n for n in zf.namelist() if not n.endswith("/")]
        name_set = set(names)
        readme = read_text(zf, "README.md")
        license_text = read_text(zf, "LICENSE")
        catalog_name = next((n for n in names if n.lower().endswith("effects_catalog.json")), None)
        catalog = json.loads(read_text(zf, catalog_name)) if catalog_name else []
        if not isinstance(catalog, list):
            raise SystemExit("effects_catalog.json is not a JSON array")

        xml_names = [n for n in names if n.startswith("effects_xml/") and n.lower().endswith(".xml")]
        js_names = [n for n in names if n.startswith("scripts_js/") and n.lower().endswith((".js", ".mjs"))]
        shader_names = [n for n in names if n.startswith("shaders/") and n.lower().endswith((".frag", ".vert", ".glsl", ".comp"))]
        runtime_names = [n for n in names if n.startswith("shaders_runtime/") and n.lower().endswith((".frag", ".vert", ".glsl", ".comp"))]

        stages, implementations, categories = Counter(), Counter(), Counter()
        parameter_total = 0
        xml_errors = []
        unresolved_assets = []
        decomp_markers = []
        for name in xml_names:
            raw = zf.read(name)
            head = raw[:6000].decode("utf-8", "replace").lower()
            if any(marker in head for marker in ("decompiled", "apktool", "data.unity3d", "extracted from", "reverse engineered")):
                decomp_markers.append(name)
            try:
                root = ET.fromstring(raw)
            except ET.ParseError as exc:
                xml_errors.append({"file": name, "error": str(exc)})
                continue
            stages[root.attrib.get("stage", "unspecified")] += 1
            categories[root.attrib.get("category", "uncategorized")] += 1
            parameter_total += sum(1 for e in root.iter() if e.tag.lower() in {"slider", "color", "point", "switch", "selector", "xyz", "angle", "vector", "texture"})
            if root.find(".//script") is not None:
                implementations["script-tagged"] += 1
            if root.find(".//shader") is not None:
                implementations["shader-tagged"] += 1
            for element in root.iter():
                for attr in ("src", "file", "path", "thumb"):
                    value = element.attrib.get(attr)
                    if value and not value.startswith(("http://", "https://", "content:")):
                        candidate = value.lstrip("./")
                        if candidate not in name_set and not any(n.endswith("/" + candidate) for n in name_set):
                            unresolved_assets.append({"file": name, "attribute": attr, "reference": value})

        impl_catalog = Counter(str(item.get("impl", "unspecified")) for item in catalog if isinstance(item, dict))
        stage_catalog = Counter(str(item.get("stage", "unspecified")) for item in catalog if isinstance(item, dict))
        category_catalog = Counter(str(item.get("category", "uncategorized")) for item in catalog if isinstance(item, dict))
        duplicate_ids = []
        ids = [str(item.get("id", "")) for item in catalog if isinstance(item, dict)]
        seen = set()
        for effect_id in ids:
            if effect_id in seen:
                duplicate_ids.append(effect_id)
            seen.add(effect_id)

        report = {
            "archive": str(ARCHIVE),
            "archive_size_bytes": ARCHIVE.stat().st_size,
            "sha256": sha256,
            "zip_entries": len(zf.infolist()),
            "zip_file_entries": len(names),
            "zip_crc_check": "passed",
            "license_file_present": bool(license_text.strip()),
            "license_notice": "A bundled LICENSE file is present; its scope and authority over extracted third-party code/assets are not established by this structural audit.",
            "readme_provenance_excerpt": [line.strip() for line in readme.splitlines() if any(k in line.lower() for k in ("apk", "decompil", "extracted", "license", "licence"))][:20],
            "catalog_effects": len(catalog),
            "unique_catalog_ids": len(set(ids)),
            "duplicate_catalog_ids": duplicate_ids[:100],
            "xml_effect_files": len(xml_names),
            "xml_parse_errors": xml_errors,
            "xml_parameter_elements": parameter_total,
            "javascript_files": len(js_names),
            "shader_files": len(shader_names),
            "runtime_shader_files": len(runtime_names),
            "catalog_implementation_counts": dict(impl_catalog),
            "catalog_stage_counts": dict(stage_catalog),
            "catalog_category_counts": dict(category_catalog),
            "xml_stage_counts": dict(stages),
            "xml_category_counts": dict(categories),
            "xml_implementation_markers": dict(implementations),
            "xml_decompilation_markers": len(decomp_markers),
            "decompilation_marker_examples": decomp_markers[:30],
            "unresolved_local_asset_references": len(unresolved_assets),
            "unresolved_asset_examples": unresolved_assets[:100],
            "integration_status": "NOT_IMPORTED",
            "runtime_validation": "NOT_PERFORMED",
            "legal_review_required": True,
            "legal_review_reason": "README describes extraction from an APK and XML contains decompilation provenance markers. A bundled MIT notice alone does not establish authority to redistribute third-party/decompiled code, shaders, scripts, or assets.",
            "limitations": [
                "This audit reads metadata and parses XML only; it does not compile or execute GLSL, JS, native stages, or GPU multipass graphs.",
                "Catalog presence is not proof of runnable effects.",
                "No Android APK embedding, GPU pixel validation, or device testing is performed."
            ]
        }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("archive_size_bytes", "sha256", "zip_entries", "catalog_effects", "unique_catalog_ids", "xml_effect_files", "xml_parse_errors", "xml_parameter_elements", "javascript_files", "shader_files", "runtime_shader_files", "xml_decompilation_markers", "unresolved_local_asset_references", "integration_status", "legal_review_required")}, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
