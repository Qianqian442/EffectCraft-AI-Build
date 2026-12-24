#!/usr/bin/env python3
"""Audit AbsentMotion's native GLSL->SkSL conversion output for the Nova archive."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--conversion-report", type=Path, required=True)
    parser.add_argument("--converted-dir", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--validated-pack", type=Path, required=True)
    args = parser.parse_args()

    with (args.source_root / "effects_catalog.csv").open(encoding="utf-8-sig", newline="") as handle:
        source_rows = list(csv.DictReader(handle))
    if len(source_rows) != 1997:
        raise SystemExit(f"Expected 1,997 source rows, found {len(source_rows)}")
    visual_rows = [row for row in source_rows if row.get("category", "").strip().lower() != "expressao"]
    non_visual_rows = [row for row in source_rows if row.get("category", "").strip().lower() == "expressao"]
    if len(visual_rows) != 1991 or len(non_visual_rows) != 6:
        raise SystemExit(
            f"Expected 1,991 visual and six expression-control rows, found {len(visual_rows)} / {len(non_visual_rows)}"
        )

    report_rows = json.loads(args.conversion_report.read_text(encoding="utf-8"))
    if len(report_rows) != len(source_rows):
        raise SystemExit(f"Converter report row mismatch: {len(report_rows)} vs {len(source_rows)}")
    report_by_file = {row.get("file"): row for row in report_rows}
    if len(report_by_file) != len(report_rows):
        raise SystemExit("Converter report contains duplicate source filenames")
    expected_files = {row["file"] for row in source_rows}
    if set(report_by_file) != expected_files:
        missing = sorted(expected_files - set(report_by_file))
        extra = sorted(set(report_by_file) - expected_files)
        raise SystemExit(f"Converter report file mismatch: missing={missing[:10]}, extra={extra[:10]}")

    visual_status = Counter()
    visual_reasons = Counter()
    converted = []
    for source in visual_rows:
        row = report_by_file[source["file"]]
        status = str(row.get("status", "missing"))
        # The CSV catalogue ID is a catalogue key, while AbsentMotion's
        # converter records the ID embedded in the XML document. They are not
        # guaranteed to be identical (some upstream rows use a legacy alias).
        # Validate the converter against the actual XML identity, and retain
        # both identities in the audit instead of rejecting a valid alias.
        xml_path = args.source_root / "effects_xml" / source["file"]
        if not xml_path.is_file():
            raise SystemExit(f"{source['file']}: source XML is missing")
        try:
            xml_root = ET.parse(xml_path).getroot()
            raw_xml_id = str(xml_root.get("id") or Path(source["file"]).stem).strip()
        except ET.ParseError as exc:
            raise SystemExit(f"{source['file']}: invalid source XML: {exc}") from exc
        # AbsentMotion decodes even-length hexadecimal IDs as UTF-8 before
        # writing convert.json. Mirror that exact identity transform here.
        xml_id = raw_xml_id
        if len(raw_xml_id) >= 8 and len(raw_xml_id) % 2 == 0:
            try:
                xml_id = bytes.fromhex(raw_xml_id).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                xml_id = raw_xml_id
        converter_id = str(row.get("source_id", "")).strip()
        if not xml_id or converter_id.casefold() != xml_id.casefold():
            raise SystemExit(
                f"{source['file']}: converter source ID {converter_id!r} "
                f"does not match XML document ID {xml_id!r}"
            )
        visual_status[status] += 1
        if row.get("reason"):
            visual_reasons[f"{status}: {row['reason']}"] += 1
        if status != "converted":
            continue

        key = str(row.get("key", "")).strip()
        if not key:
            raise SystemExit(f"{source['file']}: converter marked it converted without a generated key")
        path = args.converted_dir / f"{key}.json"
        if not path.is_file():
            raise SystemExit(f"{source['file']}: converted definition is missing: {path.name}")
        definition = json.loads(path.read_text(encoding="utf-8"))
        if definition.get("id") != key:
            raise SystemExit(f"{source['file']}: definition id does not match generated filename")
        if not isinstance(definition.get("sksl"), str) or not definition["sksl"].strip():
            raise SystemExit(f"{source['file']}: converted definition contains no SkSL shader")
        if not isinstance(definition.get("params"), list):
            raise SystemExit(f"{source['file']}: converted definition has no native parameter list")
        if definition.get("licence") != "MIT":
            raise SystemExit(f"{source['file']}: incorrect source attribution/licence {definition.get('licence')!r}")
        if definition.get("author") != "ArtCraft Team and the EffectCraft contributors":
            raise SystemExit(f"{source['file']}: incorrect source attribution {definition.get('author')!r}")
        if not definition.get("category"):
            raise SystemExit(f"{source['file']}: converted definition has no AM native category")
        converted.append((source, row, path, xml_id))

    if not converted:
        raise SystemExit("The native AM converter produced no visual SkSL effects")

    args.validated_pack.mkdir(parents=True, exist_ok=True)
    copied = []
    for source, row, path, xml_id in converted:
        target = args.validated_pack / path.name
        target.write_bytes(path.read_bytes())
        copied.append({
            "file": source["file"],
            "source_id": source["id"],
            "xml_source_id": xml_id,
            "name": source["name_en"] or source["name"],
            "category": row.get("category") or source["category"],
            "status": "converted_pending_skSL_compile",
            "key": row["key"],
            "definition": target.name,
        })

    summary = {
        "source_xml_rows": len(source_rows),
        "visual_effect_rows": len(visual_rows),
        "non_visual_expression_controls": len(non_visual_rows),
        "native_am_converted_visual_effects": len(converted),
        "visual_conversion_rate": round(len(converted) / len(visual_rows), 6),
        "visual_status_counts": dict(sorted(visual_status.items())),
        "top_visual_rejection_reasons": [
            {"reason": reason, "count": count}
            for reason, count in visual_reasons.most_common(60)
        ],
        "attribution": {
            "author": "ArtCraft Team and the EffectCraft contributors",
            "licence": "MIT",
            "source": "Nova效果库-完整提取.zip",
        },
        "converted_effects": copied,
        "note": "Converter output is not yet considered runnable until native SkSL compiler and effect-lint checks pass.",
    }
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "source_xml_rows": len(source_rows),
        "visual_effect_rows": len(visual_rows),
        "non_visual_expression_controls": len(non_visual_rows),
        "native_am_converted_visual_effects": len(converted),
        "visual_status_counts": dict(sorted(visual_status.items())),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
