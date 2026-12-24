#!/usr/bin/env python3
"""Audit community editor effect sources without misreporting inventories as ports."""
from __future__ import annotations

import json
import os
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


def fail(message: str) -> None:
    raise SystemExit(message)


def audit_absentmotion(root: Path) -> dict:
    index_path = root / "app/src/main/assets/effects/index.json"
    if not index_path.is_file():
        fail(f"AbsentMotion Pro index missing: {index_path}")
    ids = json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(ids, list) or not ids or len(ids) != len(set(ids)):
        fail("AbsentMotion Pro effect index is empty or contains duplicate IDs")
    missing, malformed = [], []
    native = 0
    for effect_id in ids:
        path = root / "app/src/main/assets/effects" / f"{effect_id}.json"
        if not path.is_file():
            missing.append(effect_id)
            continue
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            if item.get("id") != effect_id or not isinstance(item.get("params"), list):
                malformed.append(effect_id)
            if item.get("native") is True:
                native += 1
        except (ValueError, OSError):
            malformed.append(effect_id)
    if missing or malformed:
        fail(f"AbsentMotion Pro effect definitions: missing={missing[:10]}, malformed={malformed[:10]}")
    return {"indexed_effect_definitions": len(ids), "native_flagged_definitions": native,
            "missing_definitions": 0, "malformed_definitions": 0,
            "note": "Definition inventory only; not counted as Ae-rendered effects."}


def audit_520_pack(root: Path) -> dict:
    path = root / "app/src/main/assets/packs/absent_motion_pro_520_ultimate.effectspack"
    if not path.is_file():
        fail(f"520 effect pack missing: {path}")
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        names = [i.filename for i in infos]
        if len(names) != len(set(names)):
            fail("520 pack contains duplicate ZIP entry names")
        total_uncompressed = 0
        for info in infos:
            p = Path(info.filename)
            if p.is_absolute() or ".." in p.parts or "\\" in info.filename:
                fail(f"Unsafe ZIP path in 520 pack: {info.filename}")
            total_uncompressed += info.file_size
            if info.file_size > 2 * 1024 * 1024 and info.filename.endswith(".xml"):
                fail(f"XML exceeds 2 MiB limit: {info.filename}")
            if info.file_size > 5 * 1024 * 1024 and info.filename.lower().endswith((".png", ".webp")):
                fail(f"Thumbnail exceeds 5 MiB limit: {info.filename}")
        if total_uncompressed > 100 * 1024 * 1024:
            fail("520 pack exceeds 100 MiB uncompressed safety limit")
        manifest_info = archive.getinfo("manifest.json")
        manifest = json.loads(archive.read(manifest_info).decode("utf-8"))
        effects = manifest.get("effects", [])
        if manifest.get("id") != "amp.pro.ultimate520" or len(effects) != 520:
            fail(f"520 pack manifest mismatch: id={manifest.get('id')!r}, effects={len(effects)}")
        ids, xml_count, shader_count, bad = set(), 0, 0, []
        for effect in effects:
            effect_id, rel = effect.get("id"), effect.get("file")
            if not effect_id or effect_id in ids:
                bad.append(f"duplicate/empty id: {effect_id}")
                continue
            ids.add(effect_id)
            if not rel or rel not in names or not rel.startswith("effects/") or not rel.endswith(".xml"):
                bad.append(f"invalid/missing XML path: {rel}")
                continue
            try:
                xml = archive.read(rel)
                root_xml = ET.fromstring(xml)
                if root_xml.tag != "effect":
                    bad.append(f"not an effect root: {rel}")
                if not any(node.tag in {"shader", "glsl", "sksl"} and (node.text or "").strip()
                           for node in root_xml.iter()):
                    bad.append(f"missing shader source: {rel}")
                else:
                    shader_count += 1
                xml_count += 1
            except Exception as exc:
                bad.append(f"invalid XML {rel}: {exc}")
        if bad:
            fail("520 pack validation failed: " + "; ".join(bad[:12]))
        return {"pack_effects": len(effects), "effect_xml_files": xml_count,
                "xmls_with_shader_source": shader_count, "zip_entries": len(infos),
                "upstream_pack_importer_compatible": len(infos) <= 500,
                "upstream_pack_importer_warning": ("Archive exceeds PackStore.MAX_ENTRIES=500 and is rejected by the current upstream importer" if len(infos) > 500 else None),
                "uncompressed_bytes": total_uncompressed, "author": manifest.get("author"),
                "license_status": "QUARANTINED: pack-level author/licence grant not verified",
                "note": "Not eligible for Ae integration/counting until pack author rights are verified."}


def audit_capcraft(root: Path) -> dict:
    packages = root / "src/crates/concat-effects/packages"
    if not packages.is_dir():
        fail(f"CapCraft Android effect package directory missing: {packages}")
    manifests = sorted(packages.glob("*/effect.toml"))
    shaders = sorted(packages.glob("*/effect.wgsl"))
    fixtures = sorted(packages.glob("*/fixtures.toml"))
    license_text = (root / "LICENSE").read_text(encoding="utf-8", errors="replace")
    if "GNU AFFERO GENERAL PUBLIC LICENSE" not in license_text:
        fail("CapCraft Android license could not be verified as AGPL")
    if not manifests:
        fail("CapCraft Android has no effect package manifests")
    return {"effect_package_manifests": len(manifests), "wgsl_shader_files": len(shaders),
            "fixture_files": len(fixtures), "license": "AGPL-3.0-or-later",
            "note": "Source inventory only; AGPL obligations must be resolved before code redistribution."}


def main() -> None:
    am = Path(os.environ["ABSENTMOTION_PRO_DIR"]).resolve()
    cc = Path(os.environ["CAPCRAFT_ANDROID_DIR"]).resolve()
    result = {
        "absentmotion_pro": audit_absentmotion(am),
        "absentmotion_pro_520_pack": audit_520_pack(am),
        "capcraft_android": audit_capcraft(cc),
        "nv_node_video": "No verified reusable Node Video engine/source repository identified yet.",
        "nova_editor": "Exact video-editor repository/fork not yet verified; do not substitute unrelated code editors.",
        "counting_policy": "All values above are upstream source inventories, not Ae-integrated/render-tested effects."
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
