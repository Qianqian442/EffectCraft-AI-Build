#!/usr/bin/env python3
"""Verify that the checked-out Nova archive has the exact uploaded file payloads.

ZIP container metadata may differ between the Library copy and the repository copy.
This canonical fingerprint covers every extracted file path, byte length, and SHA-256.
It does not decompile or reverse-engineer the effects.
"""
from __future__ import annotations

import hashlib
import sys
import zipfile
from pathlib import Path

EXPECTED_SEMANTIC_SHA256 = "5a54fbf791370cccd687455a2f827ed57ae72c98edc45f9152524a0c91ba7860"
EXPECTED_FILES = 4445
EXPECTED_XML = 1997
EXPECTED_FRAG = 2095
EXPECTED_UNCOMPRESSED_BYTES = 32124609


def fingerprint(path: Path) -> tuple[str, int, int, int, int]:
    records: list[tuple[str, int, str]] = []
    xml_count = 0
    frag_count = 0
    total_bytes = 0
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            payload = archive.read(info)
            records.append((info.filename, len(payload), hashlib.sha256(payload).hexdigest()))
            total_bytes += len(payload)
            xml_count += info.filename.lower().endswith(".xml")
            frag_count += info.filename.lower().endswith(".frag")
    records.sort(key=lambda item: item[0])
    digest = hashlib.sha256()
    for name, size, file_hash in records:
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(size).encode("ascii"))
        digest.update(b"\0")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest(), len(records), xml_count, frag_count, total_bytes


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: verify_nova_archive_semantic.py ARCHIVE.zip", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    if not path.is_file():
        print(f"archive not found: {path}", file=sys.stderr)
        return 2
    try:
        semantic, files, xml_count, frag_count, total = fingerprint(path)
    except (OSError, zipfile.BadZipFile, RuntimeError) as error:
        print(f"archive read failed: {error}", file=sys.stderr)
        return 2
    print(f"semantic_sha256={semantic}")
    print(f"files={files}")
    print(f"xml_effect_descriptors={xml_count}")
    print(f"fragment_shaders={frag_count}")
    print(f"uncompressed_bytes={total}")
    expected = (EXPECTED_SEMANTIC_SHA256, EXPECTED_FILES, EXPECTED_XML, EXPECTED_FRAG, EXPECTED_UNCOMPRESSED_BYTES)
    actual = (semantic, files, xml_count, frag_count, total)
    if actual != expected:
        print("ERROR: repository archive payload does not match the verified Library archive.", file=sys.stderr)
        return 1
    print("PASS: archive payload matches the original Library archive entry-for-entry.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
