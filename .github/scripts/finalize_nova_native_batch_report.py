#!/usr/bin/env python3
"""Keep only CapCraft packages accepted by the native Package/Naga loader."""
from __future__ import annotations

import json
import os
from pathlib import Path

root = Path(os.environ["CAPCRAFT_DIR"]).resolve()
report_path = root / "NOVA-NATIVE-BATCH-IMPORT-REPORT.json"
all_packages_path = root / "NOVA-NATIVE-BATCH-PACKAGES.txt"
accepted_path = Path(os.environ["NOVA_BATCH_ACCEPTED_LIST"]).resolve()
report = json.loads(report_path.read_text(encoding="utf-8"))
all_packages = report.get("capcraft_packages", [])
accepted = []
for line in accepted_path.read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    source_id, package_id = line.split("\t", 1)
    accepted.append({"source_id": source_id, "package_id": package_id})

all_pairs = {(item["source_id"], item["package_id"]) for item in all_packages}
accepted_pairs = {(item["source_id"], item["package_id"]) for item in accepted}
if len(accepted_pairs) != len(accepted) or not accepted_pairs.issubset(all_pairs):
    raise SystemExit("Naga accepted package list is duplicate or contains an ungenerated package")

rejected = [item for item in all_packages if (item["source_id"], item["package_id"]) not in accepted_pairs]
report["capcraft_packages"] = accepted
report["capcraft_source_ids"] = [item["source_id"] for item in accepted]
report["capcraft_wgsl_effects_generated"] = len(accepted)
report["capcraft_naga_accepted"] = len(accepted)
report["capcraft_naga_rejected"] = len(rejected)
report["capcraft_naga_rejected_source_ids"] = [item["source_id"] for item in rejected]
report["capcraft_naga_gate"] = "Package::from_folder and Naga accepted"
all_packages_path.write_text(
    "".join(f"{item['source_id']}\t{item['package_id']}\n" for item in accepted),
    encoding="utf-8",
)
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({
    "capcraft_naga_accepted": len(accepted),
    "capcraft_naga_rejected": len(rejected),
    "capcraft_wgsl_effects_generated": report["capcraft_wgsl_effects_generated"],
}, ensure_ascii=False))
