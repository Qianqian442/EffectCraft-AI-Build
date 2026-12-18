#!/usr/bin/env python3
"""Verify the effect-bearing payload of the checked-out Nova archive.

The Library ZIP and GitHub ZIP may differ in harmless ZIP/document metadata.
This fingerprint checks the actual effect XML, shaders, runtime shaders, JS
controllers, thumbnails, catalog files, and license byte-for-byte.
"""
from __future__ import annotations

import hashlib
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

EXPECTED = {
    "LICENSE": (1, 1124, "89eb04a561634e6baecb3673131dfe7fbf7bc275da052c97ed321c7c8d22f329"),
    "effects_catalog.csv": (1, 598234, "3f6047ef9291e061e1f378a60dbb3dbb8576524d7d178d309a1bd063502e13b8"),
    "effects_catalog.json": (1, 1148549, "1808096ced37af1dc42d403d4b9b476005b2c3795437678c2b4168a82a06ab47"),
    "effects_xml": (1997, 15394743, "f305a890073a30e37f7c5fa016cbfb85e582a009f38857aa25fdbe0279a49549"),
    "scripts_js": (104, 52702, "5a66095df1bb1976f930cd1c61c5a2891f633e7ba32cc9125f1d15ad1e1286a4"),
    "shaders": (1997, 12411310, "e1939ce079efa49659edbe40cde257eb244972a38e3f6ef28caa6df8c345505e"),
    "shaders_runtime": (128, 290438, "69e9bfeb2deea30384dc461059d15170e0320c4abbe83cdbb5f95844dcfd19e4"),
    "thumbs": (210, 2025718, "7c2c0161f71478c4fabd577f356ec5f9b93f74df8b2397e0b033222c1b051fcf"),
}


def group_fingerprint(records: list[tuple[str, int, str]]) -> tuple[int, int, str]:
    digest = hashlib.sha256()
    total = 0
    for name, size, file_hash in sorted(records):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(size).encode("ascii"))
        digest.update(b"\0")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\n")
        total += size
    return len(records), total, digest.hexdigest()


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: verify_nova_archive_semantic.py ARCHIVE.zip", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    if not path.is_file():
        print(f"archive not found: {path}", file=sys.stderr)
        return 2
    groups: dict[str, list[tuple[str, int, str]]] = defaultdict(list)
    try:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                payload = archive.read(info)
                top = info.filename.split("/", 1)[0]
                groups[top].append((info.filename, len(payload), hashlib.sha256(payload).hexdigest()))
    except (OSError, zipfile.BadZipFile, RuntimeError) as error:
        print(f"archive read failed: {error}", file=sys.stderr)
        return 2

    failed = []
    for group, expected in EXPECTED.items():
        actual = group_fingerprint(groups.get(group, []))
        print(f"{group}: files={actual[0]} bytes={actual[1]} semantic_sha256={actual[2]}")
        if actual != expected:
            failed.append(group)
    total_files = sum(len(items) for items in groups.values())
    xml_count = len(groups.get("effects_xml", []))
    shader_count = len(groups.get("shaders", []))
    print(f"archive_total_files={total_files}")
    print(f"xml_effect_descriptors={xml_count}")
    print(f"shader_files={shader_count}")
    if failed:
        print("ERROR: effect-bearing archive payload differs from the recovered Library original in: " + ", ".join(failed), file=sys.stderr)
        return 1
    print("PASS: effect XML, shader payloads, JS controllers, covers, catalog data, and LICENSE match the recovered Library original.")
    print("Non-effect documentation/ZIP metadata may differ; no shader or effect descriptor was modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
