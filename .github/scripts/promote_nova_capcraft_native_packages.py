#!/usr/bin/env python3
"""Promote only packages accepted by CapCraft's native Package/Shader loader."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--conversion-report", type=Path, required=True)
    parser.add_argument("--package-dir", type=Path, required=True)
    parser.add_argument("--native-validation-tsv", type=Path, required=True)
    parser.add_argument("--crosswalk", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    rows = json.loads(args.conversion_report.read_text(encoding="utf-8"))
    validation = {}
    for line in args.native_validation_tsv.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split("\t", 2)
        validation[parts[0]] = {"status": parts[1], "reason": parts[2] if len(parts) > 2 else ""}

    accepted = []
    accepted_ids = set()
    for row in rows:
        if row.get("status") != "naga_translated_pending_native_validation":
            continue
        package_id = str(row.get("package_id") or "")
        result = validation.get(package_id)
        if not result or result["status"] != "accepted":
            row["status"] = "rejected_by_native_capcraft_loader"
            row["reason"] = result["reason"] if result else "CapCraft native validator did not accept this package"
            continue
        package = args.package_dir / package_id
        sidecar_path = package / "nova-source.json"
        manifest_path = package / "effect.toml"
        shader_path = package / "effect.wgsl"
        if not (sidecar_path.is_file() and manifest_path.is_file() and shader_path.is_file()):
            raise SystemExit(f"{package_id}: native validation report points to an incomplete package")
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        source_id = str(sidecar.get("source_id") or "")
        if not source_id or source_id in accepted_ids:
            raise SystemExit(f"{package_id}: empty or duplicate Nova source ID {source_id!r}")
        accepted_ids.add(source_id)
        row["status"] = "native_capcraft_package_validated"
        row["package_id"] = package_id
        accepted.append({
            "source_id": source_id,
            "adapter_package_id": package_id,
            "name_zh": sidecar.get("source_name") or "",
            "capcraft_license": "MIT",
            "compatibility_kind": "source-converted-naga-wgsl",
            "notice_zh": "Nova 原始 GLSL 经 Naga 转换，并通过 CapCraft 原生 WGSL/参数布局加载验证；颜色与像素等价性仍需设备回归。",
        })

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    crosswalk = {
        "version": 1,
        "native_loader": "concat-effects::Package::from_sources / Shader::compile",
        "validated_packages": len(accepted),
        "entries": accepted,
    }
    args.crosswalk.parent.mkdir(parents=True, exist_ok=True)
    args.crosswalk.write_text(json.dumps(crosswalk, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "naga_translated_candidates": sum(1 for row in rows if row.get("package_id")),
        "native_capcraft_package_validated": len(accepted),
        "rejected_or_unsupported": sum(1 for row in rows if row.get("status") in {"rejected", "rejected_by_native_capcraft_loader"}),
        "crosswalk": str(args.crosswalk),
    }, ensure_ascii=False))
    if not accepted:
        raise SystemExit("No Nova GLSL conversion passed the native CapCraft package loader")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
