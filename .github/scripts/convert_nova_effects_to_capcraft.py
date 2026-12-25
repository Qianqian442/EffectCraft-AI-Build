#!/usr/bin/env python3
"""Conservative Nova GLSL -> Naga WGSL -> native CapCraft package conversion."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

RESERVED = {"intensity", "index", "frame", "params", "source", "source_sampler", "sample",
            "sample_premultiplied", "effect", "uv", "size", "time"}
COLOR = re.compile(r"^#?([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def number(value: str | None, default: float) -> float:
    result = default if value is None or not value.strip() else float(value)
    if not math.isfinite(result):
        raise ValueError(f"non-finite numeric value {value!r}")
    return result


def slug(source_id: str) -> str:
    value = re.sub(r"^nova\.effect\.", "", source_id.strip().lower())
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return (value or "unnamed")[:48].strip("-") or "unnamed"


def source_key(source_id: str) -> str:
    digest = hashlib.sha1(source_id.encode("utf-8")).hexdigest()[:10]
    return f"{slug(source_id)}-{digest}"


def package_id(source_id: str) -> str:
    # Built-ins use a supported namespace and the folder name equals the ID.
    return f"capcraft.nova-{source_key(source_id)}"


def make_param(node: ET.Element) -> dict:
    tag = node.tag.lower()
    source_key = str(node.get("id") or "").strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", source_key):
        raise ValueError(f"unsupported parameter identifier {source_key!r}")
    key = f"nova_{source_key}" if source_key in RESERVED else source_key
    common = {"source_id": source_key, "key": key, "label": str(node.get("label") or source_key), "tag": tag}

    if tag == "color":
        raw = str(node.get("default") or "#FFFFFFFF").strip()
        found = COLOR.fullmatch(raw)
        if not found:
            raise ValueError(f"{source_key}: invalid colour default {raw!r}")
        digits = found.group(1)
        if len(digits) == 6:
            digits += "ff"
        return {**common, "glsl_type": "vec4", "type": "color", "default": float(int(digits, 16)),
                "min": 0.0, "max": 4294967295.0, "step": 0.0}

    if tag == "point":
        x, y = number(node.get("defaultX"), 0.5), number(node.get("defaultY"), 0.5)
        if abs(x - 0.5) > 1e-6 or abs(y - 0.5) > 1e-6:
            raise ValueError(f"{source_key}: non-centre point defaults are not yet representable by the native manifest")
        return {**common, "glsl_type": "vec2", "type": "point", "default": 0.5,
                "min": 0.0, "max": 1.0, "step": 0.0}

    if tag in {"checkbox", "switch"}:
        default = 1.0 if number(node.get("default"), 0.0) >= 0.5 else 0.0
        return {**common, "glsl_type": "float", "type": "bool", "default": default,
                "min": 0.0, "max": 1.0, "step": 1.0}

    if tag == "selector":
        labels = [part.strip() for part in str(node.get("options") or "").split("|") if part.strip()]
        if not labels:
            raise ValueError(f"{source_key}: selector has no options")
        default = number(node.get("default"), 0.0)
        if not default.is_integer() or default < 0 or default >= len(labels):
            raise ValueError(f"{source_key}: selector default is outside the options")
        return {**common, "glsl_type": "float", "type": "enum", "default": default,
                "min": 0.0, "max": float(len(labels) - 1), "step": 1.0,
                "values": list(range(len(labels))), "labels": labels}

    if tag == "slider":
        minimum, maximum = number(node.get("min"), 0.0), number(node.get("max"), 1.0)
        default, step = number(node.get("default"), minimum), number(node.get("step"), 0.0)
        if minimum > maximum or default < minimum or default > maximum or step < 0:
            raise ValueError(f"{source_key}: invalid slider bounds")
        return {**common, "glsl_type": "float", "type": "float", "default": default,
                "min": minimum, "max": maximum, "step": step, "unit": str(node.get("unit") or "")}

    raise ValueError(f"{source_key}: unsupported native parameter type {tag!r}")


def matching_brace(source: str, start: int) -> int:
    depth = 1
    index = start
    while index < len(source) and depth:
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
        index += 1
    if depth:
        raise ValueError("main() has unbalanced braces")
    return index - 1


def normalize_shader(xml_path: Path, source_id: str) -> tuple[str, dict]:
    root = ET.parse(xml_path).getroot()
    params_node = root.find("params")
    nodes = list(params_node) if params_node is not None else []
    textures = [item for item in nodes if item.tag.lower() == "texture"]
    if len(textures) != 1 or textures[0].get("id") != "inputImg" or textures[0].get("src") != "content":
        raise ValueError("requires one content texture named inputImg")
    if any(item.tag.lower() not in {"texture", "slider", "color", "point", "selector", "checkbox", "switch"} for item in nodes):
        raise ValueError("unsupported additional texture, audio, state or parameter resource")
    if root.get("blend") not in (None, "", "normal", "source-over"):
        raise ValueError(f"host-specific layer blend mode {root.get('blend')!r}")
    pass_node = root.find("passes")
    if pass_node is not None and len(list(pass_node)):
        raise ValueError("multi-pass effect needs the dedicated CapCraft pass adapter")

    params = [make_param(node) for node in nodes if node.tag.lower() != "texture"]
    keys = [param["key"] for param in params]
    if len(keys) != len(set(keys)):
        raise ValueError("parameter identifier collision")
    shader_node = root.find("shader")
    shader = (shader_node.text or "") if shader_node is not None else ""
    if not shader.strip():
        raise ValueError("missing fragment shader")
    if re.search(r"\b(?:texelFetch|textureGrad|textureGather|imageLoad|imageStore|dFdx|dFdy|fwidth)\s*\(", shader):
        raise ValueError("explicit fetch, derivative or storage-image operation is not supported")
    if re.search(r"\b(?:samplerCube|sampler3D|sampler2DArray|samplerExternalOES)\b", shader):
        raise ValueError("non-2D texture resource is not supported")
    if re.search(r"^\s*#\s*extension\b", shader, re.M):
        raise ValueError("GLSL extension dependency is not supported")

    shader = re.sub(r"^\s*#\s*version[^\n]*\n?", "", shader, flags=re.M)
    shader = re.sub(r"^\s*precision\s+\w+\s+\w+\s*;\s*\n?", "", shader, flags=re.M)
    shader = re.sub(r"^\s*layout\s*\([^)]*\)\s*out\s+\w+\s+\w+\s*;\s*\n?", "", shader, flags=re.M)
    shader = re.sub(r"^\s*out\s+\w+\s+\w+\s*;\s*\n?", "", shader, flags=re.M)

    shader, sample_count = re.subn(r"\btexture(?:2D)?\s*\(\s*inputImg\s*,", "novaSample(", shader)
    if sample_count == 0:
        raise ValueError("no texture(inputImg, uv) call found")
    shader = re.sub(r"\bacScreenNorm\b", "uv", shader)
    shader = re.sub(r"\bacResolution\b", "frame.size", shader)
    shader = re.sub(r"\bacTexelSize\b", "(vec2(1.0) / frame.size)", shader)
    shader = re.sub(r"\bacTime\b", "frame.time", shader)
    shader = re.sub(r"\bacAspect\b", "(frame.size.x / max(frame.size.y, 1.0))", shader)
    shader = re.sub(r"\bgl_FragCoord\.xy\b", "(uv * frame.size)", shader)
    if re.search(r"\b(?:gl_FragCoord|ac[A-Z]\w*|iResolution|iTime)\b", shader):
        raise ValueError("unsupported host global remains")

    param_by_id = {param["source_id"]: param for param in params}

    def strip_uniform(match: re.Match[str]) -> str:
        glsl_type, name = match.group(1), match.group(2)
        if name == "inputImg" and glsl_type in {"sampler2D", "sampler2DShadow"}:
            return ""
        param = param_by_id.get(name)
        if param and glsl_type == param["glsl_type"]:
            return ""
        raise ValueError(f"additional uniform/resource {glsl_type} {name} is not supported")

    shader = re.sub(r"\buniform\s+(?:(?:lowp|mediump|highp)\s+)?([A-Za-z_]\w*)\s+([A-Za-z_]\w*)\s*;", strip_uniform, shader)
    if re.search(r"\binputImg\b", shader):
        raise ValueError("inputImg is referenced outside the supported sample call")
    for param in params:
        shader = re.sub(rf"\b{re.escape(param['source_id'])}\b", f"params.{param['key']}", shader)

    main = re.search(r"\bvoid\s+main\s*\(\s*\)\s*\{", shader)
    if not main:
        raise ValueError("shader has no void main()")
    begin = main.end()
    end = matching_brace(shader, begin)
    body = shader[begin:end]
    if re.search(r"\b(?:return|discard)\b", body):
        raise ValueError("early return/discard in main() is not supported")
    shader = (
        shader[:main.start()]
        + "vec4 effect(vec2 uv) {\n    vec4 fragColor = vec4(0.0);\n"
        + body
        + "\n    return fragColor;\n}"
        + shader[end + 1:]
    )
    shader = shader.replace("gl_FragColor", "fragColor")

    fields = "\n".join(f"    {param['glsl_type']} {param['key']};" for param in params) or "    float _pad;"
    prelude = f"""
layout(set = 1, binding = 1, std140) uniform Params {{
{fields}
}} params;

layout(set = 1, binding = 0, std140) uniform Frame {{
    vec2 size;
    float time;
    float intensity;
    float clip_time;
    float clip_length;
}} frame;

vec4 novaSample(vec2 coord) {{ return vec4(0.0); }}
"""
    shader = "#version 450 core\n" + prelude + "\n" + shader
    if re.search(r"\buniform\s+(?!Params\b|Frame\b)|\bsampler\w*\b", shader):
        raise ValueError("untranslated uniform/sampler remains outside the two host contract blocks")
    metadata = {
        "source_id": source_id,
        "source_file": xml_path.name,
        "source_name": str(root.get("name-en") or root.get("name") or source_id),
        "source_category": str(root.get("category") or "other"),
        "source_params": [{"id": p["source_id"], "label": p["label"], "type": p["tag"]} for p in params],
        "params": params,
        "native_id": package_id(source_id),
        "description": str(root.get("desc-en") or root.get("desc") or ""),
        "license": "MIT",
        "author": "ArtCraft Team and the EffectCraft contributors",
    }
    return shader, metadata


def strip_struct(source: str, name: str) -> str:
    match = re.search(rf"\bstruct\s+{re.escape(name)}\s*\{{", source)
    if not match:
        return source
    start = match.start()
    brace = source.find("{", start)
    end = matching_brace(source, brace + 1)
    if end + 1 < len(source) and source[end + 1] == ";":
        end += 1
    return source[:start] + source[end + 1:]


def make_package(metadata: dict, wgsl_path: Path, output_root: Path) -> None:
    shader = wgsl_path.read_text(encoding="utf-8")
    shader = re.sub(r"@group\(1\)\s*@binding\(0\)\s*var<uniform>\s*frame\s*:\s*Frame\s*;\s*", "", shader)
    shader = re.sub(r"@group\(1\)\s*@binding\(1\)\s*var<uniform>\s*params\s*:\s*Params\s*;\s*", "", shader)
    shader = strip_struct(shader, "Frame")
    shader, n = re.subn(
        r"fn\s+novaSample\s*\(\s*coord\s*:\s*vec2<f32>\s*\)\s*->\s*vec4<f32>\s*\{\s*return\s+vec4<f32>\s*\(\s*0(?:\.0)?\s*\)\s*;\s*\}",
        "fn novaSample(coord: vec2<f32>) -> vec4<f32> { return sample(coord); }",
        shader,
    )
    if n != 1:
        raise ValueError("Naga output does not contain the sample bridge")
    if "fn effect(uv: vec2<f32>) -> vec4<f32>" not in shader or "struct Params" not in shader:
        raise ValueError("Naga output does not meet the CapCraft effect/Params contract")
    if "@group(" in shader or "@binding(" in shader or "@fragment" in shader:
        raise ValueError("Naga output still owns host bindings or a fragment entrypoint")

    folder = output_root / metadata["native_id"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "effect.wgsl").write_text(shader, encoding="utf-8")
    lines = [
        "format = 2", "", "[effect]",
        f"id = {toml_string(metadata['native_id'])}",
        f"name = {toml_string(metadata['source_name'])}",
        'kind = "effect"',
        f"category = {toml_string('Nova · ' + metadata['source_category'])}",
        "version = 1",
        f"description = {toml_string(metadata['description'])}",
        "", "[wgsl]", 'entry = "effect.wgsl"', 'space = "linear"',
    ]
    for param in metadata["params"]:
        lines.extend([
            "", "[[param]]", f"key = {toml_string(param['key'])}",
            f"label = {toml_string(param['label'])}",
            f"type = {toml_string(param['type'])}",
            f"min = {param['min']!r}", f"max = {param['max']!r}",
            f"default = {param['default']!r}", f"step = {param['step']!r}",
        ])
        if param.get("unit"):
            lines.append(f"unit = {toml_string(param['unit'])}")
        if param.get("values") is not None:
            lines.append("values = [" + ", ".join(str(v) for v in param["values"]) + "]")
            lines.append("labels = [" + ", ".join(toml_string(v) for v in param["labels"]) + "]")
    (folder / "effect.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / "nova-source.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepare(args: argparse.Namespace) -> int:
    rows = []
    input_dir = args.work_dir / "normalized-glsl"
    input_dir.mkdir(parents=True, exist_ok=True)
    xml_dir = args.source_root / "effects_xml"
    csv_path = args.source_root / "effects_catalog.csv"
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        csv_rows = {row["file"]: row for row in csv.DictReader(handle)}
    for xml_path in sorted(xml_dir.glob("*.xml")):
        try:
            root = ET.parse(xml_path).getroot()
            source_id = str(root.get("id") or "").strip()
            if not source_id:
                raise ValueError("missing source ID")
            if str(root.get("category") or "").strip().lower() == "expressao":
                rows.append({"id": source_id, "file": xml_path.name, "status": "non_visual"})
                continue
            if xml_path.name not in csv_rows:
                raise ValueError("file is absent from the source CSV")
            shader, metadata = normalize_shader(xml_path, source_id)
            key = source_key(source_id)
            (input_dir / f"{key}.glsl").write_text(shader, encoding="utf-8")
            rows.append({"id": source_id, "file": xml_path.name, "status": "normalized", "key": key, "metadata": metadata})
        except Exception as error:
            rows.append({"id": xml_path.stem, "file": xml_path.name, "status": "rejected", "reason": str(error)})
    args.work_dir.mkdir(parents=True, exist_ok=True)
    (args.work_dir / "normalization-report.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {"source_xml_rows": len(rows), "normalized_for_naga": sum(r["status"] == "normalized" for r in rows),
               "rejected_or_unsupported": sum(r["status"] == "rejected" for r in rows),
               "non_visual": sum(r["status"] == "non_visual" for r in rows)}
    print(json.dumps(summary, ensure_ascii=False))
    if summary["normalized_for_naga"] == 0:
        raise SystemExit("no Nova source shader passed the conservative CapCraft normalization gate")
    return 0


def finalize(args: argparse.Namespace) -> int:
    normalized = json.loads((args.work_dir / "normalization-report.json").read_text(encoding="utf-8"))
    naga = json.loads((args.wgsl_dir / "naga-report.json").read_text(encoding="utf-8"))
    naga_by_id = {row["id"]: row for row in naga}
    if args.output_dir.exists():
        shutil.rmtree(args.output_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report = []
    accepted = rejected = 0
    for row in normalized:
        if row["status"] != "normalized":
            report.append(row)
            continue
        result = naga_by_id.get(row["key"])
        if not result or result.get("status") != "translated":
            rejected += 1
            report.append({"id": row["id"], "file": row["file"], "status": "rejected",
                           "reason": (result or {}).get("reason", "Naga did not translate the shader")})
            continue
        try:
            make_package(row["metadata"], args.wgsl_dir / f"{row['key']}.wgsl", args.output_dir)
            accepted += 1
            report.append({"id": row["id"], "file": row["file"], "status": "naga_translated_pending_native_validation",
                           "package_id": row["metadata"]["native_id"]})
        except Exception as error:
            rejected += 1
            report.append({"id": row["id"], "file": row["file"], "status": "rejected", "reason": str(error)})
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {
        "source_xml_rows": len(report),
        "naga_translated_pending_native_validation": accepted,
        "rejected_or_unsupported": rejected,
        "native_capcraft_package_validation": "not_run",
        "note": "Only packages accepted by the native CapCraft Package::from_sources/Shader::compile loader are runnable.",
    }
    (args.output_dir / "conversion-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    if accepted == 0:
        raise SystemExit("no Nova shader survived Naga translation and host-contract packaging")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--source-root", type=Path, required=True)
    prepare_parser.add_argument("--work-dir", type=Path, required=True)
    prepare_parser.set_defaults(func=prepare)
    finalize_parser = commands.add_parser("finalize")
    finalize_parser.add_argument("--work-dir", type=Path, required=True)
    finalize_parser.add_argument("--wgsl-dir", type=Path, required=True)
    finalize_parser.add_argument("--output-dir", type=Path, required=True)
    finalize_parser.add_argument("--report", type=Path, required=True)
    finalize_parser.set_defaults(func=finalize)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
