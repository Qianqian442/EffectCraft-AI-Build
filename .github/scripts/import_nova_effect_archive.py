#!/usr/bin/env python3
"""Validate and stage the supplied Nova effect archive for the Ae Android renderer.

The archive is supplied at build time (NOVA_EFFECT_ARCHIVE or --archive). This
script never executes JavaScript and never extracts paths outside the destination.
It keeps original IDs, XML controls, GLSL, runtime shaders, presets and thumbnails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

ALLOWED_ROOTS = {
    "effects_xml", "shaders", "shaders_runtime", "scripts_js", "thumbs", "docs"
}
TEXT_SUFFIXES = {".xml", ".frag", ".vert", ".glsl", ".comp", ".js", ".md", ".txt", ".csv", ".json"}
MAX_UNCOMPRESSED = 256 * 1024 * 1024
MAX_FILES = 10000


def safe_member(name: str) -> bool:
    p = PurePosixPath(name)
    return not p.is_absolute() and ".." not in p.parts and bool(p.parts)


def inspect_archive(archive: Path) -> dict:
    with zipfile.ZipFile(archive) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > MAX_FILES:
            raise ValueError(f"archive contains too many files: {len(infos)}")
        total = sum(i.file_size for i in infos)
        if total > MAX_UNCOMPRESSED:
            raise ValueError(f"archive expands beyond {MAX_UNCOMPRESSED} bytes")
        bad = [i.filename for i in infos if not safe_member(i.filename)]
        if bad:
            raise ValueError(f"unsafe archive paths: {bad[:3]}")
        xmls = [i.filename for i in infos if i.filename.startswith("effects_xml/") and i.filename.endswith(".xml")]
        if not xmls:
            raise ValueError("archive has no effects_xml/*.xml")
        stage_counts: dict[str, int] = {}
        impl_counts: dict[str, int] = {}
        effects = []
        parse_errors = []
        for name in sorted(xmls):
            try:
                root = ET.fromstring(zf.read(name))
                if root.tag != "effect":
                    continue
                effect_id = root.attrib.get("id", "")
                stage = root.attrib.get("stage", "image") or "image"
                shader_node = root.find("shader")
                shader = (shader_node.text or "").strip() if shader_node is not None else ""
                params = root.find("params")
                param_count = len(list(params)) if params is not None else 0
                stage_counts[stage] = stage_counts.get(stage, 0) + 1
                kind = "glsl" if shader else "no-shader"
                impl_counts[kind] = impl_counts.get(kind, 0) + 1
                effects.append({
                    "id": effect_id, "xml": name, "stage": stage,
                    "params": param_count, "shader_present": bool(shader),
                    "shader_passthrough_candidate": shader in {
                        "void main(){fragColor=texture(inputImg,acScreenNorm);}",
                        "void main() { fragColor = texture(inputImg, acScreenNorm); }"
                    }
                })
            except Exception as exc:
                parse_errors.append({"file": name, "error": str(exc)})
        if parse_errors:
            raise ValueError(f"{len(parse_errors)} malformed XML files; first: {parse_errors[0]}")
        return {
            "format": 1,
            "source_archive": archive.name,
            "source_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "zip_entries": len(infos),
            "uncompressed_bytes": total,
            "effects_xml_count": len(effects),
            "stage_counts": stage_counts,
            "implementation_counts": impl_counts,
            "effects": effects,
            "runtime_policy": {
                "image_stage": "compile-and-validate-GLSL-before-enable",
                "special_stage": "disabled-until-native-host-implementation",
                "javascript": "never-execute-during-import; requires sandboxed runtime",
                "third_party_rights": "per-effect provenance and license review required"
            }
        }


def stage_archive(archive: Path, destination: Path) -> dict:
    manifest = inspect_archive(archive)
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = PurePosixPath(info.filename).parts
            if not parts or parts[0] not in ALLOWED_ROOTS:
                continue
            suffix = Path(info.filename).suffix.lower()
            if suffix not in TEXT_SUFFIXES and parts[0] != "thumbs":
                continue
            target = destination.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "nova_effects_import_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", default=os.environ.get("NOVA_EFFECT_ARCHIVE"))
    parser.add_argument("--destination", required=True)
    args = parser.parse_args()
    if not args.archive:
        raise SystemExit("Set --archive or NOVA_EFFECT_ARCHIVE to the supplied ZIP path")
    archive = Path(args.archive).resolve()
    if not archive.is_file():
        raise SystemExit(f"archive not found: {archive}")
    manifest = stage_archive(archive, Path(args.destination).resolve())
    print(json.dumps({
        "effects_xml": manifest["effects_xml_count"],
        "stages": manifest["stage_counts"],
        "implementations": manifest["implementation_counts"],
        "sha256": manifest["source_sha256"],
        "destination": str(Path(args.destination).resolve())
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
