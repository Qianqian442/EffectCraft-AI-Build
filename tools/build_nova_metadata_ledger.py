#!/usr/bin/env python3
"""Build a metadata-only review ledger from the uploaded Nova archive.

This tool never extracts executable payloads, copies shaders/scripts/assets, or
executes archive content. Its output is a triage aid, not redistribution approval.
"""
from __future__ import annotations

import difflib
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
NATIVE_REUSE_OUT = OUT.with_name("nova-native-reuse-candidates.json")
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

NATIVE_DOC = Path("vendor/effectcraft/docs/effects.md")
NATIVE_ROW = re.compile(r"^\|\s*(.*?)\s*\|\s*[\x60]([^\x60]+)[\x60]\s*\|\s*(\d+)\s*\|")

def name_key(value: str) -> str:
    return "".join(ch.casefold() for ch in value if ch.isalnum())

def load_native_catalog() -> list[dict]:
    if not NATIVE_DOC.is_file():
        raise SystemExit(f"Native effect catalogue not found: {NATIVE_DOC}")
    effects = []
    for line in NATIVE_DOC.read_text(encoding="utf-8").splitlines():
        match = NATIVE_ROW.match(line)
        if match:
            name, effect_id, params = match.groups()
            effects.append({"name": name.strip(), "id": effect_id.strip(), "parameters": int(params)})
    if len(effects) < 250:
        raise SystemExit(f"Native effect catalogue looks incomplete: {len(effects)} rows")
    return effects

def native_name_candidates(name: str, native_effects: list[dict]) -> list[dict]:
    key = name_key(name)
    if not key:
        return []
    ranked = []
    for effect in native_effects:
        candidate_key = name_key(effect["name"])
        if not candidate_key:
            continue
        ratio = difflib.SequenceMatcher(None, key, candidate_key).ratio()
        left, right = set(key), set(candidate_key)
        overlap = len(left & right) / max(1, len(left | right))
        score = max(ratio, overlap)
        if score >= 0.45:
            ranked.append((score, effect))
    ranked.sort(key=lambda item: (-item[0], item[1]["id"]))
    return [
        {"name": effect["name"], "id": effect["id"], "score": round(score, 3),
         "native_parameter_count": effect["parameters"]}
        for score, effect in ranked[:3]
    ]

if not ARCHIVE.is_file():
    raise SystemExit(f"Archive not found: {ARCHIVE}")
native_effects = load_native_catalog()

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
        parameter_schema = []
        stages = Counter()
        references = []
        if root is not None:
            for node in root.iter():
                tag = local_tag(node.tag)
                if tag in PARAM_TAGS:
                    parameter_count += 1
                    descriptor = {
                        "tag": tag,
                        "attributes": {norm(k): norm(v) for k, v in node.attrib.items()},
                        "children": [
                            {
                                "tag": local_tag(child.tag),
                                "attributes": {norm(k): norm(v) for k, v in child.attrib.items()},
                                "text": norm(child.text)
                            }
                            for child in list(node)
                        ]
                    }
                    if norm(node.text):
                        descriptor["text"] = norm(node.text)
                    parameter_schema.append(descriptor)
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

        candidates = native_name_candidates(name, native_effects)
        best_score = candidates[0]["score"] if candidates else 0.0
        if best_score == 1.0:
            native_match_status = "EXACT_NAME_REQUIRES_BEHAVIOUR_PARITY_CHECK"
        elif best_score >= 0.84:
            native_match_status = "SIMILAR_NAME_REQUIRES_BEHAVIOUR_PARITY_CHECK"
        else:
            native_match_status = "NO_STRONG_NATIVE_NAME_MATCH"

        editable_parameter_count = sum(1 for descriptor in parameter_schema if descriptor["tag"] != "texture")
        records.append({
            "id": effect_id,
            "name": name,
            "category": norm(item.get("category")),
            "implementation_hint": norm(item.get("impl") or item.get("implementation")),
            "xml_path": xml_path,
            "parameter_elements": parameter_count,
            "editable_parameter_elements": editable_parameter_count,
            "parameter_schema": parameter_schema,
            "stage_hints": dict(stages),
            "unresolved_asset_references": references,
            "provenance_markers": provenance_hits,
            "native_match_candidates": candidates,
            "native_match_status": native_match_status,
            "native_match_note": "Name similarity is triage only; it does not prove parameter or pixel-output equivalence.",
            "review_status": status,
            "imported": False
        })

    # Reuse only independently licensed native EffectCraft implementations.
    # This shortlist is not an automatic import: equal names/counts do not prove
    # parameter order, defaults, units, keyframe behavior, or render parity.
    native_reuse_candidates = []
    native_name_review_candidates = []
    for record in records:
        candidates = record["native_match_candidates"]
        best = candidates[0] if candidates else {}
        eligible = (
            record["native_match_status"] == "EXACT_NAME_REQUIRES_BEHAVIOUR_PARITY_CHECK"
            and best.get("score") == 1.0
            and record["review_status"] == "HOLD_LICENSE_AND_RUNTIME_REVIEW"
            and not record["provenance_markers"]
            and not record["unresolved_asset_references"]
            and record["editable_parameter_elements"] == best.get("native_parameter_count")
        )
        if (
            record["native_match_status"] == "EXACT_NAME_REQUIRES_BEHAVIOUR_PARITY_CHECK"
            and best.get("score") == 1.0
            and record["review_status"] == "HOLD_LICENSE_AND_RUNTIME_REVIEW"
            and not record["provenance_markers"]
            and not record["unresolved_asset_references"]
        ):
            native_name_review_candidates.append({
                "nova_effect_id": record["id"],
                "nova_display_name": record["name"],
                "native_effect_id": best["id"],
                "native_display_name": best["name"],
                "xml_parameter_elements_including_input_texture": record["parameter_elements"],
                "nova_editable_parameter_count": record["editable_parameter_elements"],
                "native_parameter_count": best["native_parameter_count"],
                "nova_parameter_schema": record["parameter_schema"],
                "status": (
                    "PARAMETER_COUNT_MISMATCH_AFTER_EXCLUDING_INPUT_TEXTURE"
                    if record["editable_parameter_elements"] != best.get("native_parameter_count")
                    else "REQUIRES_PARAMETER_SCHEMA_AND_RENDER_PARITY"
                ),
                "imported": False,
                "source_payload_copied": False
            })
        record["native_reuse_candidate"] = eligible
        record["native_reuse_candidate_status"] = (
            "CANDIDATE_REQUIRES_PARAMETER_SCHEMA_AND_RENDER_PARITY"
            if eligible else (
                "PARAMETER_COUNT_MISMATCH_AFTER_EXCLUDING_INPUT_TEXTURE"
                if best and record["editable_parameter_elements"] != best.get("native_parameter_count")
                else "NOT_APPROVED_FOR_NATIVE_REUSE"
            )
        )
        if eligible:
            native_reuse_candidates.append({
                "nova_effect_id": record["id"],
                "nova_display_name": record["name"],
                "nova_category": record["category"],
                "native_effect_id": best["id"],
                "native_display_name": best["name"],
                "parameter_elements": record["parameter_elements"],
                "nova_parameter_schema": record["parameter_schema"],
                "native_parameter_count": best["native_parameter_count"],
                "name_score": best["score"],
                "status": "CANDIDATE_REQUIRES_PARAMETER_SCHEMA_AND_RENDER_PARITY",
                "next_checks": [
                    "parameter IDs, order, types and units",
                    "default values and min/max ranges",
                    "keyframe and expression behavior",
                    "representative input-frame render comparison",
                    "Android preview/export parity"
                ],
                "source_payload_copied": False,
                "imported": False
            })

    native_reuse_report = {
        "schema_version": 1,
        "source_archive_sha256": sha256_file(ARCHIVE),
        "native_catalog_effects": len(native_effects),
        "status": "SCHEMA_PREFILTER_COMPLETED_NO_DIRECT_ALIASES",
        "candidate_rule": (
            "Direct reuse requires exact normalized name, no provenance or unresolved assets, "
            "and an equal count of editable controls after excluding the input texture."
        ),
        "metadata_review_count": len(native_name_review_candidates),
        "metadata_reviews": native_name_review_candidates,
        "candidate_count": len(native_reuse_candidates),
        "candidates": native_reuse_candidates,
        "notice": (
            "This shortlist does not prove parameter schema, defaults, visual parity, "
            "redistribution rights for source payloads, or Android runtime verification."
        )
    }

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
        "native_match_status_counts": dict(Counter(r["native_match_status"] for r in records)),
        "native_catalog_effects": len(native_effects),
        "native_reuse_candidate_count": len(native_reuse_candidates),
        "native_name_review_count": len(native_name_review_candidates),
        "native_reuse_candidate_status": "SCHEMA_PREFILTER_COMPLETED_NO_DIRECT_ALIASES",
        "integration_status": "METADATA_ONLY_NOT_IMPORTED",
        "payload_extracted": False,
        "payload_executed": False,
        "records": records,
        "notice": "This ledger is not legal approval, renderer compatibility proof, or evidence that any effect runs in Ae."
    }

OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
NATIVE_REUSE_OUT.write_text(json.dumps(native_reuse_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({k: report[k] for k in (
    "archive_sha256", "catalog_records", "unique_ids", "xml_mapped_records",
    "xml_unmapped_records", "provenance_flagged_records", "review_status_counts",
    "integration_status", "native_reuse_candidate_count", "native_name_review_count"
)}, ensure_ascii=False, indent=2))
