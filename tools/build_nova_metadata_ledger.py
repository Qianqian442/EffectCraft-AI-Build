#!/usr/bin/env python3
"""Build a metadata-only review ledger from the uploaded Nova archive.

This tool never extracts executable payloads, copies shaders/scripts/assets, or
executes archive content. Its output is a triage aid, not redistribution approval.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import PurePosixPath
from pathlib import Path

ARCHIVE = Path(sys.argv[1] if len(sys.argv) > 1 else "vendor/nova-effects-source/Nova效果库-完整提取.zip")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "nova-effect-review-ledger.json")
PARAM_TAGS = {"slider", "color", "point", "switch", "selector", "xyz", "angle", "vector", "texture", "input", "parameter"}
PROVENANCE_MARKERS = ("decompiled", "apktool", "data.unity3d", "reverse engineered", "extracted from")
SAFE_RUNTIME_ALIASES = {"content", "buffer", "layer", "spectrum", "waveform", "transparent", "input", "source"}

def norm(value: object) -> str:
    return re.sub(r"\\s+", " ", str(value or "")).strip()

def local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

if not ARCHIVE.is_file():
    raise SystemExit(f"Archive not found: {ARCHIVE}")

with zipfile.ZipFile(ARCHIVE) as archive:
    bad = archive.testzip()
    if bad:
        raise SystemExit(f"ZIP CRC failure: {bad}")
    names = [name for name in archive.namelist() if not name.endswith("/")]
    name_set = set(names)
    catalog_path = next((n for n in names if n.lower().endswith("effects_catalog.json")), None)
    if not catalog_path:
        raise SystemExit("effects_catalog.json was not found")
    catalog = json.loads(archive.read(catalog_path).decode("utf-8-sig"))
    if not isinstance(catalog, list):
        raise SystemExit("effects catalog must be a JSON array")

    xml_paths = [n for n in names if n.lower().endswith(".xml") and "effects_xml/" in n.lower()]
    by_stem = {PurePosixPath(n).stem.lower(): n for n in xml_paths}
    by_id = {}
    parsed = {}
    for path in xml_paths:
        try:
            root = ET.fromstring(archive.read(path))
        except ET.ParseError:
            continue
        parsed[path] = root
        for node in root.iter():
            for key in ("id", "effectId", "effect_id"):
                value = norm(node.attrib.get(key))
                if value:
                    by_id.setdefault(value.lower(), path)

    records = []
    missing_xml = 0
    provenance_count = 0
    for item in catalog:
        if not isinstance(item, dict):
            continue
        effect_id = norm(item.get("id") or item.get("effectId") or item.get("effect_id"))
        name = norm(item.get("name") or item.get("title") or item.get("displayName"))
        xml_path = by_id.get(effect_id.lower()) if effect_id else None
        if not xml_path and effect_id:
            xml_path = by_stem.get(effect_id.lower())
        root = parsed.get(xml_path) if xml_path else None
        if root is None:
            missing_xml += 1
        xml_text = archive.read(xml_path).decode("utf-8", "replace").lower() if xml_path else ""
        provenance_hits = [marker for marker in PROVENANCE_MARKERS if marker in xml_text[:20000]]
        if provenance_hits:
            provenance_count += 1

        parameter_count = 0
        stages = Counter()
        references = []
        if root is not None:
            for node in root.iter():
                tag = local_tag(node.tag)
                if tag in PARAM_TAGS:
                    parameter_count += 1
                if tag in {"stage", "pass"}:
                    stages[norm(node.attrib.get("type") or node.attrib.get("name") or tag)] += 1
                for attr in ("file", "path", "thumb", "src"):
                    value = norm(node.attrib.get(attr))
                    if not value or value.lower() in SAFE_RUNTIME_ALIASES or value.startswith(("http://", "https://", "content:")):
                        continue
                    if attr == "src" and "/" not in value and "." not in value:
                        continue
                    candidate = value.lstrip("./")
                    if candidate not in name_set and not any(p.endswith("/" + candidate) for p in name_set):
                        references.append({"attribute": attr, "value": value})

        # This is deliberately a conservative gate. Metadata is retained for review,
        # but no payload is approved for import by this report.
        if provenance_hits:
            status = "HOLD_PROVENANCE_REVIEW"
        elif not xml_path:
            status = "HOLD_XML_NOT_MAPPED"
        elif references:
            status = "HOLD_ASSET_REVIEW"
        else:
            status = "HOLD_LICENSE_AND_RUNTIME_REVIEW"

        records.append({
            "id": effect_id,
            "name": name,
            "category": norm(item.get("category")),
            "implementation_hint": norm(item.get("impl") or item.get("implementation")),
            "xml_path": xml_path,
            "parameter_elements": parameter_count,
            "stage_hints": dict(stages),
            "unresolved_asset_references": references,
            "provenance_markers": provenance_hits,
            "review_status": status,
            "imported": False
        })

    ids = [r["id"] for r in records if r["id"]]
    report = {
        "schema_version": 1,
        "archive": str(ARCHIVE),
        "archive_size_bytes": ARCHIVE.stat().st_size,
        "archive_sha256": sha256_file(ARCHIVE),
        "zip_entries": len(archive.infolist()),
        "catalog_path": catalog_path,
        "catalog_records": len(records),
        "unique_ids": len(set(ids)),
        "duplicate_ids": sorted(k for k, v in Counter(ids).items() if v > 1),
        "xml_files": len(xml_paths),
        "xml_mapped_records": len(records) - missing_xml,
        "xml_unmapped_records": missing_xml,
        "provenance_flagged_records": provenance_count,
        "review_status_counts": dict(Counter(r["review_status"] for r in records)),
        "integration_status": "METADATA_ONLY_NOT_IMPORTED",
        "payload_extracted": False,
        "payload_executed": False,
        "records": records,
        "notice": "This ledger is not legal approval, renderer compatibility proof, or evidence that any effect runs in Ae."
    }

OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
print(json.dumps({k: report[k] for k in (
    "archive_sha256", "catalog_records", "unique_ids", "xml_mapped_records",
    "xml_unmapped_records", "provenance_flagged_records", "review_status_counts",
    "integration_status"
)}, ensure_ascii=False, indent=2))
