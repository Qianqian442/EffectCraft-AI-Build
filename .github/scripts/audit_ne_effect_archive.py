#!/usr/bin/env python3
"""Audit a user-supplied NE/Portal-style effect ZIP without extracting or executing it."""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

MAX_ENTRIES = 100_000
MAX_UNCOMPRESSED = 500 * 1024 * 1024
MAX_ENTRY = 20 * 1024 * 1024
PARAMS = {"slider", "spinner", "texture", "switch", "selector", "color", "point", "xyz", "checkbox"}


def safe_infos(zf: zipfile.ZipFile):
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise ValueError("ZIP entry limit exceeded")
    if sum(x.file_size for x in infos) > MAX_UNCOMPRESSED:
        raise ValueError("ZIP uncompressed-size limit exceeded")
    names = set()
    for info in infos:
        p = PurePosixPath(info.filename)
        if p.is_absolute() or ".." in p.parts or "\\" in info.filename:
            raise ValueError(f"Unsafe archive path: {info.filename}")
        if info.file_size > MAX_ENTRY or info.flag_bits & 1:
            raise ValueError(f"Unsupported/oversized archive entry: {info.filename}")
        if info.filename in names:
            raise ValueError(f"Duplicate ZIP path: {info.filename}")
        names.add(info.filename)
    return infos, names


def noop_main(source: str) -> bool:
    source = re.sub(r"/\*.*?\*/|//[^\n]*", "", source, flags=re.S)
    match = re.search(r"void\s+main\s*\(\s*\)\s*\{", source, flags=re.I)
    if not match:
        return False
    pos, depth = match.end(), 1
    end = pos
    while end < len(source) and depth:
        if source[end] == "{":
            depth += 1
        elif source[end] == "}":
            depth -= 1
        end += 1
    if depth:
        return False
    body = re.sub(r"\s+", "", source[pos:end - 1]).lower()
    return body == "fragcolor=texture(inputimg,acscreennorm);"


def audit(archive: Path) -> dict:
    with zipfile.ZipFile(archive) as zf:
        _, names = safe_infos(zf)
        roots = [n.split("/", 1)[0] + "/" for n in names if "/01_效果定义_XML/" in n]
        if not roots:
            raise ValueError("01_效果定义_XML directory was not found")
        root = Counter(roots).most_common(1)[0][0]
        xml_dir, glsl_dir = root + "01_效果定义_XML/", root + "03_GLSL抽取/"
        xmls = sorted(n for n in names if n.startswith(xml_dir) and n.lower().endswith(".xml"))
        glsls = {PurePosixPath(n).stem.lower(): n for n in names
                 if n.startswith(glsl_dir) and n.lower().endswith((".glsl", ".frag", ".fs"))}
        standalones = [n for n in names if n.startswith(root + "02_独立Shader文件/") and not n.endswith("/")]
        java = [n for n in names if n.endswith(".java") and
                (n.startswith(root + "04_Java_效果系统/") or n.startswith(root + "05_Java_渲染引擎/"))]
        licenses = [n for n in names if re.search(r"(^|/)(license|notice|copying|copyright)(\.|$)", n, re.I)]
        result, malformed = [], []
        param_types, categories = Counter(), Counter()
        for filename in xmls:
            try:
                raw = zf.read(filename)
                element = ET.fromstring(raw)
                if element.tag.lower().split("}")[-1] != "effect":
                    raise ValueError("root element is not <effect>")
                params = []
                for item in element.iter():
                    tag = item.tag.lower().split("}")[-1]
                    if tag in PARAMS:
                        params.append(item)
                        param_types[tag] += 1
                shaders = [(item.text or "").strip() for item in element.iter()
                           if item.tag.lower().split("}")[-1] in {"shader", "glsl", "sksl"}
                           and (item.text or "").strip()]
                scripts = [item for item in element.iter()
                           if item.tag.lower().split("}")[-1] == "script"]
                stem = PurePosixPath(filename).stem.lower()
                shader_file = glsls.get(stem)
                passthrough = bool(shader_file and noop_main(zf.read(shader_file).decode("utf-8", "replace")))
                category = element.attrib.get("category", "")
                categories[category or "<未分类>"] += 1
                record = {
                    "file": PurePosixPath(filename).name,
                    "id": element.attrib.get("id", ""),
                    "name": element.attrib.get("name", ""),
                    "category": category,
                    "parameters": len(params),
                    "missing_parameter_labels": sum(
                        1 for p in params if p.tag.lower().split("}")[-1] not in {"texture", "layer"}
                        and not (p.attrib.get("label") or p.attrib.get("name"))
                    ),
                    "shader_blocks": len(shaders),
                    "passes": sum(1 for x in element.iter() if x.tag.lower().split("}")[-1] == "pass"),
                    "scripts": len(scripts),
                    "glsl_file": shader_file,
                    "passthrough_shader": passthrough,
                }
                if not shaders:
                    record["status"] = "script_or_native_backend_review" if scripts else "backend_unidentified"
                elif passthrough:
                    record["status"] = "passthrough_shader_native_or_plugin_backend_required"
                else:
                    record["status"] = "glsl_needs_translation_and_runtime_validation"
                result.append(record)
            except Exception as exc:
                malformed.append({"file": PurePosixPath(filename).name, "error": str(exc)})

        ids = defaultdict(list)
        for item in result:
            if item["id"]:
                ids[item["id"]].append(item["file"])
        duplicate_ids = {k: v for k, v in sorted(ids.items()) if len(v) > 1}
        status_counts = Counter(x["status"] for x in result)
        return {
            "schema": "ne-portal-effect-source-audit-v1",
            "source_note": "The supplied archive README says the contents were extracted from Portal Editor 0.1125.0 APK.",
            "license_status": "unverified_no_license_or_notice_file_found" if not licenses else "license_like_files_present_require_review",
            "redistribution": "Do not copy extracted Java, GLSL, assets or presets to a public repository until source and per-file licenses are verified.",
            "counts": {
                "xml_files": len(xmls), "parsed_definitions": len(result), "malformed_xml": len(malformed),
                "unique_nonempty_ids": len(ids), "duplicate_id_groups": len(duplicate_ids),
                "glsl_extract_files": len(glsls), "standalone_shader_files": len(standalones),
                "java_files": len(java), "shader_blocks": sum(x["shader_blocks"] for x in result),
                "effects_with_shader": sum(bool(x["shader_blocks"]) for x in result),
                "effects_without_shader": sum(not x["shader_blocks"] for x in result),
                "pass_nodes": sum(x["passes"] for x in result), "script_nodes": sum(x["scripts"] for x in result),
                "effects_with_scripts": sum(bool(x["scripts"]) for x in result),
                "parameters": sum(x["parameters"] for x in result),
                "parameters_missing_label": sum(x["missing_parameter_labels"] for x in result),
                "passthrough_shaders": sum(x["passthrough_shader"] for x in result),
                "license_notice_files": len(licenses),
            },
            "categories": dict(categories.most_common()),
            "parameter_types": dict(param_types.most_common()),
            "statuses": dict(status_counts),
            "duplicate_effect_ids": duplicate_ids,
            "malformed_xml": malformed,
            "effects": result,
            "validation_limit": "No GLSL/WGSL compile, Android preview, keyframe or export validation is performed by this inventory tool.",
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    try:
        report = audit(args.archive)
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(output, encoding="utf-8")
    print(json.dumps({"counts": report["counts"], "statuses": report["statuses"],
                      "duplicate_effect_ids": report["duplicate_effect_ids"],
                      "license_status": report["license_status"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
