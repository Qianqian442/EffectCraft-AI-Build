#!/usr/bin/env python3
"""Batch-import a Nova effects archive into an API-v2 catalog artifact.

The importer itself is restored by the workflow from the checked-in compressed
source. This wrapper deliberately emits metadata only; it does not claim that
every imported effect has a working renderer.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import import_nova_effect_bundle as importer  # noqa: E402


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
    print(f"Catalog: {catalog_path}")
    print(f"Report: {report_path}")
    print("NOTE: catalog import is not proof of successful runtime rendering.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
