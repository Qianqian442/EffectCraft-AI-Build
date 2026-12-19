#!/usr/bin/env python3
"""Read-only integrity audit and safe reconstruction of the eight NovaEditor source ZIP parts."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import stat
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

ROOT_NAME = "NovaEditor-0.1128.0"
PARTS = range(1, 9)
REQUIRED = (
    f"{ROOT_NAME}/settings.gradle",
    f"{ROOT_NAME}/build.gradle",
    f"{ROOT_NAME}/gradle/wrapper/gradle-wrapper.properties",
    f"{ROOT_NAME}/app/build.gradle",
    f"{ROOT_NAME}/app/src/main/AndroidManifest.xml",
    f"{ROOT_NAME}/app/src/main/cpp/CMakeLists.txt",
    f"{ROOT_NAME}/app/src/main/cpp/engine/efeito.cpp",
    f"{ROOT_NAME}/app/src/main/cpp/engine/linha_do_tempo.cpp",
)


def sha256_stream(stream, output=None):
    digest = hashlib.sha256()
    total = 0
    while True:
        chunk = stream.read(1024 * 1024)
        if not chunk:
            break
        digest.update(chunk)
        total += len(chunk)
        if output is not None:
            output.write(chunk)
    return digest.hexdigest(), total


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--parts-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    stage = Path("novaeditor-source-reconstructed")
    readme_dir = Path("novaeditor-source-part-readmes")
    shutil.rmtree(stage, ignore_errors=True)
    shutil.rmtree(readme_dir, ignore_errors=True)
    stage.mkdir(parents=True)
    readme_dir.mkdir(parents=True)

    report = {
        "source": "NovaEditor-0.1128.0",
        "parts": [],
        "zip_integrity": "PASS",
        "unsafe_paths": [],
        "conflicting_duplicate_paths": [],
        "duplicate_identical_paths": [],
        "readme_copies": [],
        "required_files_missing": [],
        "file_count_unique": 0,
        "uncompressed_bytes_unique": 0,
        "extension_counts": {},
        "root_directory_count": 0,
    }
    seen = {}
    extensions = Counter()
    root_names = set()
    total_entries = 0

    for number in PARTS:
        part_dir = args.parts_root / f"part{number:02d}"
        archive = part_dir / f"{ROOT_NAME}-part{number:02d}.zip"
        if not archive.is_file():
            raise SystemExit(f"Missing uploaded source part: {archive}")

        part_record = {
            "part": number,
            "archive": str(archive),
            "archive_bytes": archive.stat().st_size,
            "zip_crc": "NOT_CHECKED",
            "entries": 0,
            "files": 0,
            "uncompressed_bytes": 0,
            "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        }

        with zipfile.ZipFile(archive) as zf:
            bad = zf.testzip()
            if bad is not None:
                raise SystemExit(f"ZIP CRC failure in part {number:02d}: {bad}")
            part_record["zip_crc"] = "PASS"

            for info in zf.infolist():
                total_entries += 1
                part_record["entries"] += 1
                if info.is_dir():
                    continue
                part_record["files"] += 1
                part_record["uncompressed_bytes"] += info.file_size
                name = PurePosixPath(info.filename)

                if name.is_absolute() or not name.parts or ".." in name.parts or "\\" in info.filename:
                    report["unsafe_paths"].append(info.filename)
                    raise SystemExit(f"Unsafe ZIP path in part {number:02d}: {info.filename}")
                if info.flag_bits & 0x1:
                    raise SystemExit(f"Encrypted ZIP member is not supported: {info.filename}")
                mode = (info.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode):
                    raise SystemExit(f"Symlink member is not allowed: {info.filename}")

                if name == PurePosixPath("LEIAME.txt"):
                    target = readme_dir / f"part{number:02d}-LEIAME.txt"
                    with zf.open(info) as source, target.open("wb") as output:
                        digest, size = sha256_stream(source, output)
                    report["readme_copies"].append({
                        "part": number, "sha256": digest, "bytes": size
                    })
                    continue

                if name.parts[0] != ROOT_NAME:
                    raise SystemExit(f"Unexpected archive root in part {number:02d}: {info.filename}")

                root_names.add(name.parts[0])
                extension = name.suffix.lower() or "[no extension]"
                extensions[extension] += 1
                key = name.as_posix()
                destination = stage.joinpath(*name.parts)
                destination.parent.mkdir(parents=True, exist_ok=True)

                with zf.open(info) as source:
                    if key in seen:
                        digest, size = sha256_stream(source)
                        if digest != seen[key]["sha256"] or size != seen[key]["bytes"]:
                            report["conflicting_duplicate_paths"].append(key)
                            raise SystemExit(f"Conflicting duplicate source path: {key}")
                        report["duplicate_identical_paths"].append(key)
                    else:
                        with destination.open("wb") as output:
                            digest, size = sha256_stream(source, output)
                        seen[key] = {"sha256": digest, "bytes": size}
                        report["uncompressed_bytes_unique"] += size

        report["parts"].append(part_record)

    missing = [path for path in REQUIRED if not (stage / path).is_file()]
    report["required_files_missing"] = missing
    if missing:
        raise SystemExit("Required Android/C++ project files missing: " + ", ".join(missing))

    if root_names != {ROOT_NAME}:
        raise SystemExit(f"Unexpected source roots: {sorted(root_names)}")

    report["root_directory_count"] = len(root_names)
    report["total_zip_entries_including_readmes"] = total_entries
    report["file_count_unique"] = len(seen)
    report["extension_counts"] = dict(extensions.most_common())
    report["duplicate_identical_paths"] = sorted(set(report["duplicate_identical_paths"]))
    report["archive_sha256"] = {
        item["archive"].split("/")[-1]: item["sha256"] for item in report["parts"]
    }
    report["required_files_missing"] = []
    report["reconstruction"] = "PASS"
    report["notes"] = [
        "All eight parts are independent ZIP archives, not byte ranges of one ZIP stream.",
        "Every ZIP member was CRC-tested before reconstruction.",
        "The eight top-level LEIAME.txt copies are retained separately; source files are reconstructed under one NovaEditor-0.1128.0 directory.",
        "This validates archive integrity and source layout only; it does not build Android APKs or prove runtime compatibility.",
    ]

    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "zip_integrity": report["zip_integrity"],
        "parts": len(report["parts"]),
        "zip_entries": report["total_zip_entries_including_readmes"],
        "unique_source_files": report["file_count_unique"],
        "uncompressed_bytes_unique": report["uncompressed_bytes_unique"],
        "duplicate_source_paths": report["duplicate_identical_paths"],
        "required_files_missing": report["required_files_missing"],
        "reconstruction": report["reconstruction"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
