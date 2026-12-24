#!/usr/bin/env python3
"""Batch-import Nova manifests and copy only their declared runtime assets.

The output is ready for API-v2 catalog preparation; the separate Rust batch
compiler reports shader translation and host-resource blockers without claiming
that every effect renders correctly on a device.
"""
from __future__ import annotations

import argparse
import json
import stat
import sys
import zipfile
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import import_nova_effect_bundle as importer  # noqa: E402


def safe_asset_path(value: str) -> PurePosixPath | None:
    if not isinstance(value, str) or not value or "\\" in value or "\0" in value or ":" in value:
        return None
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        return None
    return path


def normalize_api_v2_shader_dialects(catalog: dict) -> dict:
    """Normalize importer dialect spellings to the exact Rust API-v2 serde enum tags."""
    aliases = {
        "glsl_es_100": "glsl_es100",
        "glsl_es_300": "glsl_es300",
        "glsl_es_310": "glsl_es310",
    }
    changed: dict[str, int] = {}
    for effect in catalog.get("effects", []):
        runtime = effect.get("runtime")
        renderer = runtime.get("renderer") if isinstance(runtime, dict) else None
        if not isinstance(renderer, dict) or renderer.get("kind") != "glsl":
            continue
        dialect = renderer.get("dialect")
        normalized = aliases.get(dialect)
        if normalized is not None and normalized != dialect:
            renderer["dialect"] = normalized
            changed[dialect] = changed.get(dialect, 0) + 1
    return changed


def normalize_api_v2_controller_tags(catalog: dict) -> dict:
    """Normalize JavaScript controller/asset tags to the Rust API-v2 serde enum names."""
    normalized = {"controllers": 0, "javascript_assets": 0}
    for effect in catalog.get("effects", []):
        runtime = effect.get("runtime")
        controller = runtime.get("controller") if isinstance(runtime, dict) else None
        if isinstance(controller, dict) and controller.get("kind") == "javascript":
            controller["kind"] = "java_script"
            normalized["controllers"] += 1
        for asset in effect.get("assets", []):
            if isinstance(asset, dict) and asset.get("kind") == "javascript":
                asset["kind"] = "java_script"
                normalized["javascript_assets"] += 1
    return normalized


def extract_declared_assets(archive_path: Path, catalog: dict, assets_dir: Path) -> dict:
    """Copy only manifest-declared assets from the ZIP; never extract arbitrary ZIP paths."""
    assets_dir.mkdir(parents=True, exist_ok=True)
    root = assets_dir.resolve()
    declared: set[str] = set()
    rights_review_blocked: list[dict] = []
    for effect in catalog.get("effects", []):
        review_flags = effect.get("review_flags") or []
        paths = [
            asset.get("path") for asset in effect.get("assets", [])
            if isinstance(asset, dict) and isinstance(asset.get("path"), str)
        ]
        thumbnail = effect.get("thumbnail")
        if isinstance(thumbnail, str) and thumbnail:
            paths.append(thumbnail)
        if review_flags:
            rights_review_blocked.append({
                "effect": effect.get("id", ""),
                "flags": review_flags,
                "assets_not_packaged": paths,
            })
        else:
            declared.update(paths)

    extracted, missing, rejected = [], [], []
    with zipfile.ZipFile(archive_path) as archive:
        members = set(archive.namelist())
        for name in sorted(declared):
            relative = safe_asset_path(name)
            if relative is None:
                rejected.append(name)
                continue
            if name not in members:
                missing.append(name)
                continue
            info = archive.getinfo(name)
            mode = (info.external_attr >> 16) & 0xFFFF
            if info.is_dir() or stat.S_ISLNK(mode) or info.file_size > 64 * 1024 * 1024:
                rejected.append(name)
                continue
            destination = assets_dir.joinpath(*relative.parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            resolved = destination.resolve()
            if not resolved.is_relative_to(root):
                rejected.append(name)
                continue
            destination.write_bytes(archive.read(info))
            extracted.append(name)
    return {
        "declared": len(declared),
        "extracted": len(extracted),
        "missing": missing,
        "rejected": rejected,
        "rights_review_blocked": rights_review_blocked,
        "assets_dir": str(assets_dir),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--expected-effects", type=int, default=1997)
    args = parser.parse_args()

    if not args.archive.is_file():
        parser.error(f"archive does not exist: {args.archive}")
    args.output_dir.mkdir(parents=True, exist_ok=True)

    catalog, report = importer.import_archive(str(args.archive))
    dialect_normalization = normalize_api_v2_shader_dialects(catalog)
    controller_normalization = normalize_api_v2_controller_tags(catalog)
    report["api_v2_dialect_normalization"] = dialect_normalization
    report["api_v2_controller_normalization"] = controller_normalization
    effects = catalog.get("effects", [])
    if len(effects) != args.expected_effects:
        raise SystemExit(
            f"batch import stopped: expected {args.expected_effects} effects, "
            f"but importer produced {len(effects)}"
        )

    # Recheck stable IDs at the batch boundary before publishing artifacts.
    ids = [effect.get("id") for effect in effects]
    if any(not isinstance(value, str) or not value.strip() for value in ids):
        raise SystemExit("batch import stopped: one or more effects have no stable ID")
    if len(ids) != len(set(ids)):
        raise SystemExit("batch import stopped: duplicate stable effect IDs detected")

    assets_dir = args.output_dir / "assets"
    asset_report = extract_declared_assets(args.archive, catalog, assets_dir)
    report["asset_packaging"] = asset_report

    catalog_path = args.output_dir / "effect-bundle-catalog.json"
    report_path = args.output_dir / "effect-bundle-import-report.json"
    catalog_path.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    counts = report.get("counts", {})
    print(f"Imported manifests: {len(effects)}")
    for key in sorted(counts):
        print(f"{key}: {counts[key]}")
    print(f"Declared assets: {asset_report['declared']}")
    print(f"Packaged assets: {asset_report['extracted']}")
    print(f"Missing assets: {len(asset_report['missing'])}")
    print(f"Rejected unsafe assets: {len(asset_report['rejected'])}")
    print(f"Effects blocked for rights/security review: {len(asset_report['rights_review_blocked'])}")
    print(f"Catalog: {catalog_path}")
    print(f"Assets: {assets_dir}")
    print(f"Report: {report_path}")
    print("NOTE: packaging assets and preparing manifests is not proof of successful runtime rendering.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
