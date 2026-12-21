#!/usr/bin/env python3
"""Integrity-check the eight uploaded NovaEditor 0.1128.0 archive parts.

The script verifies each file against its Git blob object ID recorded in the
manifest, computes SHA-256 values, then checks whether byte-order concatenation
forms one valid ZIP. It never extracts or executes archive contents.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

EXPECTED_PARTS = 8


def digest_file(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_sha1(path: Path) -> str:
    size = path.stat().st_size
    digest = hashlib.sha1()
    digest.update(f"blob {size}\0".encode("ascii"))
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_zip(path: Path) -> dict[str, object]:
    if not zipfile.is_zipfile(path):
        raise RuntimeError(f"not a ZIP archive: {path.name}")
    with zipfile.ZipFile(path) as archive:
        names = [entry.filename for entry in archive.infolist()]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        unsafe = []
        for name in names:
            member = PurePosixPath(name)
            if member.is_absolute() or ".." in member.parts:
                unsafe.append(name)
        if duplicates:
            raise RuntimeError(f"duplicate ZIP member names: {duplicates[:10]}")
        if unsafe:
            raise RuntimeError(f"unsafe ZIP member paths: {unsafe[:10]}")
        corrupt = archive.testzip()
        if corrupt is not None:
            raise RuntimeError(f"ZIP CRC failure in member: {corrupt}")
        roots = sorted({
            PurePosixPath(name).parts[0]
            for name in names
            if PurePosixPath(name).parts
        })
        interesting = [
            name for name in names
            if PurePosixPath(name).suffix.lower() in {
                ".cpp", ".cc", ".c", ".h", ".hpp", ".kt", ".java", ".rs",
                ".glsl", ".frag", ".vert", ".wgsl", ".xml", ".json",
                ".toml", ".gradle", ".kts", ".py", ".sh",
            }
        ]
        extensions: dict[str, int] = {}
        for name in names:
            suffix = PurePosixPath(name).suffix.lower() or "<no-extension>"
            extensions[suffix] = extensions.get(suffix, 0) + 1
        readme_preview = ""
        readme_names = [
            name for name in names
            if PurePosixPath(name).name.lower() in {"readme.md", "readme.txt"}
        ]
        if readme_names:
            readme_preview = archive.read(readme_names[0])[:2000].decode("utf-8", errors="replace")
        return {
            "members": len(names),
            "uncompressed_bytes": sum(entry.file_size for entry in archive.infolist()),
            "crc_test": "passed",
            "top_level_entries": roots[:60],
            "source_file_count": len(interesting),
            "source_file_samples": interesting[:80],
            "extension_counts": dict(sorted(extensions.items(), key=lambda row: (-row[1], row[0]))[:30]),
            "readme_path": readme_names[0] if readme_names else None,
            "readme_preview": readme_preview,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    options = parser.parse_args()
    root = options.repo_root.resolve()
    manifest_path = root / "vendor/novaeditor-source/archive-parts-manifest.json"
    part_dir = root / "vendor/novaeditor-source/archive-parts"
    if not manifest_path.is_file():
        raise SystemExit(f"Missing archive-parts manifest: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    parts = manifest.get("parts")
    if not isinstance(parts, list) or len(parts) != EXPECTED_PARTS:
        raise SystemExit(f"Expected exactly {EXPECTED_PARTS} archive parts in manifest")

    ordered = sorted(parts, key=lambda row: int(row["part"]))
    if [int(row["part"]) for row in ordered] != list(range(1, EXPECTED_PARTS + 1)):
        raise SystemExit("Archive parts must be numbered exactly 1 through 8")

    rows = []
    total_bytes = 0
    for row in ordered:
        path = part_dir / row["file"]
        if not path.is_file():
            raise SystemExit(f"Missing uploaded archive part: {path}")
        size = path.stat().st_size
        if size != int(row["size"]):
            raise SystemExit(
                f"{path.name}: byte-size mismatch; expected {row['size']}, got {size}"
            )
        blob_sha = git_blob_sha1(path)
        if blob_sha != row["sha"]:
            raise SystemExit(
                f"{path.name}: Git blob SHA mismatch; expected {row['sha']}, got {blob_sha}"
            )
        rows.append({
            "part": int(row["part"]),
            "file": path.name,
            "bytes": size,
            "git_blob_sha1": blob_sha,
            "sha256": digest_file(path, "sha256"),
            "original_branch": row["branch"],
        })
        total_bytes += size

    expected_total = int(manifest.get("total_size_bytes", -1))
    if total_bytes != expected_total:
        raise SystemExit(
            f"Total source bytes mismatch; expected {expected_total}, got {total_bytes}"
        )

    with tempfile.TemporaryDirectory(prefix="novaeditor-archive-audit-") as temp:
        joined = Path(temp) / "NovaEditor-0.1128.0-reassembled.zip"
        joined_digest = hashlib.sha256()
        with joined.open("wb") as output:
            for row in ordered:
                path = part_dir / row["file"]
                with path.open("rb") as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        output.write(chunk)
                        joined_digest.update(chunk)

        try:
            result = verify_zip(joined)
            mode = "concatenated_zip"
            archive_report = {
                **result,
                "sha256": joined_digest.hexdigest(),
                "bytes": joined.stat().st_size,
            }
        except (zipfile.BadZipFile, RuntimeError, OSError) as concat_error:
            individual = []
            for row in ordered:
                path = part_dir / row["file"]
                try:
                    individual.append({
                        "file": path.name,
                        **verify_zip(path),
                    })
                except (zipfile.BadZipFile, RuntimeError, OSError) as exc:
                    raise SystemExit(
                        "The eight parts neither concatenate into a valid ZIP nor "
                        f"form eight independently valid ZIPs. Concatenation: "
                        f"{concat_error}; part {path.name}: {exc}"
                    ) from exc
            mode = "independent_zip_parts"
            archive_report = {
                "part_archives": individual,
                "note": "Each part is a separate ZIP; no single reassembled archive was produced.",
            }

    report = {
        "source": "NovaEditor 0.1128.0",
        "parts": len(rows),
        "total_bytes": total_bytes,
        "verification": "passed",
        "archive_mode": mode,
        "archive": archive_report,
        "part_checks": rows,
        "extraction_performed": False,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
