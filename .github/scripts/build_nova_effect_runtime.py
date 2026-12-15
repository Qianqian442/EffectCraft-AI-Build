#!/usr/bin/env python3
"""Build-time importer for the bundled Nova GLSL ES effect archive.

This is an asset adapter, not a decompiler. It reads the supplied XML/GLSL SDK
files, emits immutable Rust descriptors, and leaves unsupported stages out of
the executable registry instead of advertising pass-through effects as live.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

KNOWN_PARAM_TAGS = {
    "slider", "spinner", "selector", "switch", "point", "color",
    "xyz", "orient", "float", "hue-disc",
}
BUILTINS = {
    "acScreenNorm", "acScreenSize", "acResolution", "acTexelSize",
    "acTime", "acProgress", "acAspect", "acEscalaDePixel",
    "acPass", "acRascunho", "acLayerToScreen", "acLayerSize",
    "acLayerCenter", "iResolution",
}
UNIFORM_RE = re.compile(
    r"\buniform\s+(?:(?:lowp|mediump|highp)\s+)?([A-Za-z_]\w*)\s+([A-Za-z_]\w*)\s*(?:\[[^\]]+\])?\s*;"
)
UNIFORM_ARRAY_RE = re.compile(
    r"\buniform\s+(?:(?:lowp|mediump|highp)\s+)?[A-Za-z_]\w*\s+[A-Za-z_]\w*\s*\[[^\]]+\]\s*;"
)
OUTPUT_RE = re.compile(
    r"^\s*(?:layout\s*\(\s*location\s*=\s*(\d+)\s*\)\s*)?"
    r"out\s+([A-Za-z_]\w*)\s+([A-Za-z_]\w*)\s*;",
    re.MULTILINE,
)
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
CATEGORY_ZH = {
    "stylize": "风格化",
    "procedural": "程序化效果",
    "key": "键控与抠像",
    "color": "色彩校正",
    "generate": "生成效果",
    "blur": "模糊与锐化",
    "distort": "扭曲与变形",
    "transition": "转场",
    "matte": "遮罩与蒙版",
    "3d": "三维效果",
    "3D": "三维效果",
    "text": "文字效果",
    "noise": "噪点与颗粒",
    "motion": "运动效果",
    "lighting": "光照与镜头",
    "light": "光照与镜头",
    "transform": "变换",
    "opacity": "不透明度",
    "repeat": "重复与阵列",
    "capcut": "剪映兼容效果",
    "nodevideo": "NodeVideo 兼容效果",
    "custom": "自定义效果",
    "other": "其他效果",
    "looks": "调色风格",
    "drawing": "绘画与笔触",
    "time": "时间效果",
    "video": "视频效果",
    "utility": "工具",
    "cc": "CC 效果",
    "distortion": "图像失真",
    "warp": "变形",
    "expressao": "表达式控制",
    "Generative": "生成效果",
    "": "其他效果",
}

def rust_raw(value: str) -> str:
    for count in range(1, 12):
        marker = "#" * count
        if f'"{marker}' not in value:
            return f'r{marker}"{value}"{marker}'
    raise ValueError("could not quote Rust raw string")

def number(value: str | None, fallback: float) -> float:
    if value is None or value.strip() == "":
        return fallback
    v = float(value.replace(",", "."))
    if not math.isfinite(v):
        raise ValueError("non-finite numeric parameter")
    return v

def parse_color(value: str | None) -> list[float]:
    if not value:
        return [1.0, 1.0, 1.0, 1.0]
    raw = value.strip().lstrip("#")
    if len(raw) == 8:  # SDK notation is #AARRGGBB.
        a, r, g, b = raw[0:2], raw[2:4], raw[4:6], raw[6:8]
    elif len(raw) == 6:
        r, g, b = raw[0:2], raw[2:4], raw[4:6]
        a = "FF"
    else:
        raise ValueError("unsupported color literal")
    return [int(r, 16) / 255.0, int(g, 16) / 255.0,
            int(b, 16) / 255.0, int(a, 16) / 255.0]

def parse_options(node: ET.Element) -> list[str]:
    raw = node.get("options")
    if raw:
        return [part.strip() for part in raw.split("|") if part.strip()]
    return [
        child.get("label-en") or child.get("label") or child.get("value", "")
        for child in list(node)
        if child.tag.lower() in ("choice", "option") and
        (child.get("label-en") or child.get("label") or child.get("value"))
    ]

def rust_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)

def rust_f32(value: float) -> str:
    rendered = format(float(value), ".8g")
    if "." not in rendered and "e" not in rendered.lower():
        rendered += ".0"
    return rendered

def parse_param(node: ET.Element, uniform_type: str):
    tag = node.tag.lower()
    ident = node.get("id")
    if not ident or not IDENT_RE.match(ident):
        raise ValueError("invalid parameter id")
    label = node.get("label-en") or node.get("label") or ident
    group = node.get("group")
    if group:
        label = f"{group} · {label}"
    if tag in ("slider", "spinner", "float"):
        default = number(node.get("default", node.get("value")), 0.0)
        low = number(node.get("min"), min(default - 100.0, 0.0))
        high = number(node.get("max"), max(default + 100.0, 100.0))
        if high < low:
            raise ValueError("invalid slider range")
        default = min(max(default, low), high)
        decimals = 0 if node.get("type") == "integer" or uniform_type == "int" else 3
        step = number(node.get("step"), 0.01)
        if decimals:
            decimals = min(5, max(0, int(round(-math.log10(step)))) if step > 0 else 3)
        kind = {"type": "slider", "default": default, "min": low,
                "max": high, "decimals": decimals}
        return [{"id": ident, "name": label, **kind}], [ident]
    if tag == "hue-disc":
        default = number(node.get("default"), 0.0)
        return [{"id": ident, "name": label, "type": "angle",
                 "default": default}], [ident]
    if tag == "switch":
        default = (node.get("default", "false").strip().lower() in ("1", "true", "yes"))
        return [{"id": ident, "name": label, "type": "checkbox",
                 "default": default}], [ident]
    if tag == "selector":
        options = parse_options(node)
        if not options:
            raise ValueError("selector has no options")
        raw_default = node.get("default", "0")
        try:
            default = int(raw_default)
        except ValueError:
            default = next((i for i, option in enumerate(options)
                            if option == raw_default), 0)
        default = min(max(default, 0), len(options) - 1)
        return [{"id": ident, "name": label, "type": "popup",
                 "options": options, "default": default}], [ident]
    if tag == "point":
        x = number(node.get("defaultX"), 0.5)
        y = number(node.get("defaultY"), 0.5)
        return [{"id": ident, "name": label, "type": "point",
                 "default": [x, y]}], [ident]
    if tag == "color":
        color = parse_color(node.get("default", node.get("color")))
        return [{"id": ident, "name": label, "type": "color",
                 "default": color}], [ident]
    if tag in ("xyz", "orient"):
        defaults = [
            number(node.get("defaultX"), 0.0),
            number(node.get("defaultY"), 0.0),
            number(node.get("defaultZ"), 0.0),
        ]
        low = number(node.get("min"), -180.0 if tag == "orient" else -10000.0)
        high = number(node.get("max"), 180.0 if tag == "orient" else 10000.0)
        ids = [f"{ident}_{axis}" for axis in ("x", "y", "z")]
        names = [f"{label} X", f"{label} Y", f"{label} Z"]
        params = []
        for pid, pname, default in zip(ids, names, defaults):
            if not IDENT_RE.match(pid):
                raise ValueError("invalid vector parameter id")
            params.append({"id": pid, "name": pname, "type": "slider",
                           "default": min(max(default, low), high),
                           "min": low, "max": high, "decimals": 3})
        return params, ids
    raise ValueError(f"unsupported control tag {tag}")

def shader_source(archive: zipfile.ZipFile, xml_name: str) -> str:
    path = "shaders/" + Path(xml_name).with_suffix(".frag").name
    source = archive.read(path).decode("utf-8-sig")
    match = re.search(r"#version\s+300\s+es", source)
    if not match:
        raise ValueError("shader is not GLSL ES 3.00")
    source = source[match.start():]
    source = re.sub(
        r"(^\s*)uniform\s+vec2\s+acScreenNorm\s*;",
        r"\1in vec2 acScreenNorm;",
        source,
        count=1,
        flags=re.MULTILINE,
    )
    if not re.search(r"^\s*in\s+vec2\s+acScreenNorm\s*;", source, re.MULTILINE):
        raise ValueError("shader has no per-pixel acScreenNorm input")
    return source

def rust_slice_strings(values: list[str]) -> str:
    return "&[" + ", ".join(rust_str(v) for v in values) + "]"

def main() -> int:
    if len(sys.argv) != 3:
        print("usage: build_nova_effect_runtime.py <archive.zip> <out-dir>", file=sys.stderr)
        return 2
    archive_path = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]).resolve()
    shader_dir = out / "nova-shaders"
    shader_dir.mkdir(parents=True, exist_ok=True)
    generated: list[str] = []
    supported_ids: set[str] = set()
    catalog_only_manifests: list[str] = []
    skipped: dict[str, int] = {}
    reused_catalog = 0

    with zipfile.ZipFile(archive_path) as archive:
        catalog = json.loads(archive.read("effects_catalog.json"))
        for item in catalog:
            reason = None
            try:
                if item.get("impl") != "glsl" or item.get("stage") != "image":
                    reason = "non_image_or_non_glsl"
                    raise ValueError(reason)
                xml_name = item.get("file")
                xml_root = ET.fromstring(metadata_archive.read("effects_xml/" + xml_name))
                params_node = xml_root.find("params")
                control_nodes = {
                    node.get("id"): node for node in (list(params_node) if params_node is not None else [])
                    if node.get("id")
                }
                texture_nodes = xml_root.findall(".//texture")
                textures = []
                for texture in texture_nodes:
                    ident = texture.get("id")
                    source = (texture.get("src") or texture.get("srcType") or
                              ("content" if ident == "inputImg" else "buffer"))
                    if not ident or not IDENT_RE.match(ident):
                        raise ValueError("invalid texture identifier")
                    if source not in ("content", "buffer"):
                        raise ValueError("unsupported texture source: " + source)
                    texture_scale = float(texture.get("scale", "1"))
                    if not math.isfinite(texture_scale) or texture_scale <= 0.0 or texture_scale > 1.0:
                        raise ValueError("unsupported texture scale")
                    textures.append((ident, source, texture_scale))
                if not any(name == "inputImg" and source == "content"
                           for name, source, _ in textures):
                    raise ValueError("no content input texture")

                source = shader_source(archive, xml_name)
                shader_metadata = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
                shader_metadata = re.sub(r"//[^\n]*", "", shader_metadata)
                if UNIFORM_ARRAY_RE.search(shader_metadata):
                    raise ValueError("uniform arrays are not supported by the runtime")
                uniforms = UNIFORM_RE.findall(shader_metadata)
                if not uniforms:
                    raise ValueError("shader has no uniform declarations")
                uniform_types = {name: typ for typ, name in uniforms}
                if len(uniform_types) != len(uniforms):
                    raise ValueError("duplicate uniform declarations")

                passes_node = xml_root.find("passes")
                pass_nodes = list(passes_node.findall("pass")) if passes_node is not None else [None]
                pass_condition_ids = set()
                for pass_node in pass_nodes:
                    if pass_node is not None:
                        for attribute in ("skipIfZero", "skipIfEqual", "skipIfDifferent"):
                            pass_condition_ids.update(
                                part.strip() for part in pass_node.get(attribute, "").split(",")
                                if part.strip()
                            )
                plugin_params = []
                param_sources = {}
                for ident, node in control_nodes.items():
                    tag = node.tag.lower()
                    if tag == "texture":
                        continue
                    if tag not in KNOWN_PARAM_TAGS:
                        if ident in uniform_types:
                            raise ValueError("unsupported control: " + tag)
                        continue
                    if ident not in uniform_types and ident not in pass_condition_ids:
                        continue
                    parsed, source_ids = parse_param(node, uniform_types.get(ident, "float"))
                    plugin_params.extend(parsed)
                    param_sources[ident] = source_ids

                # Effects that use acProgress outside its declaration need an animatable
                # 0..1 control; the host plugin ABI has layer time but no clip-duration value.
                progress_body = re.sub(
                    r"^\s*uniform\s+float\s+acProgress\s*;",
                    "",
                    source,
                    count=1,
                    flags=re.MULTILINE,
                )
                if re.search(r"\bacProgress\b", progress_body) and "acProgress" not in param_sources:
                    plugin_params.append({
                        "id": "acProgress",
                        "name": "进度",
                        "type": "slider",
                        "default": 0.0,
                        "min": 0.0,
                        "max": 1.0,
                        "decimals": 3,
                    })
                    param_sources["acProgress"] = ["acProgress"]

                texture_map = {name: (source_kind, scale) for name, source_kind, scale in textures}
                uniform_defs = []
                for uniform_type, ident in uniforms:
                    if ident == "acScreenNorm":
                        continue
                    if ident in BUILTINS:
                        uniform_defs.append((
                            ident,
                            uniform_type,
                            param_sources.get(ident, []) if ident == "acProgress" else [],
                        ))
                        continue
                    if uniform_type == "sampler2D":
                        if ident not in texture_map:
                            raise ValueError("sampler has no declared texture input: " + ident)
                        uniform_defs.append((ident, uniform_type, [texture_map[ident][0]]))
                        continue
                    if ident not in param_sources:
                        raise ValueError("unmapped uniform: " + ident)
                    uniform_defs.append((ident, uniform_type, param_sources[ident]))

                outputs = OUTPUT_RE.findall(source)
                if not outputs or any(typ != "vec4" for _, typ, _ in outputs):
                    raise ValueError("unsupported fragment output")
                if len(outputs) != 1:
                    raise ValueError("multiple fragment outputs not yet supported")
                output_name = outputs[0][2]
                if output_name != "fragColor":
                    raise ValueError("unexpected fragment output name")

                if not pass_nodes:
                    pass_nodes = [None]
                buffer_ids = {name for name, source_kind, _ in textures if source_kind == "buffer"}
                plugin_param_ids = {param["id"] for param in plugin_params}
                pass_defs = []
                for pass_node in pass_nodes:
                    target_text = pass_node.get("target", "") if pass_node is not None else ""
                    targets = [part.strip() for part in target_text.split(",") if part.strip()]
                    if not set(targets).issubset(buffer_ids):
                        raise ValueError("pass writes to an undeclared buffer")
                    if len(targets) > 4:
                        raise ValueError("too many pass targets")
                    declared_scales = {texture_map[name][1] for name in targets}
                    if len(declared_scales) > 1:
                        raise ValueError("a multi-target pass has mixed buffer scales")
                    default_scale = next(iter(declared_scales), 1.0)
                    scale = float(pass_node.get("scale", str(default_scale))) if pass_node is not None else 1.0
                    if not math.isfinite(scale) or scale <= 0.0 or scale > 1.0:
                        raise ValueError("unsupported pass scale")
                    if not targets and pass_node is not pass_nodes[-1]:
                        raise ValueError("non-final pass writes to output")
                    conditions = {}
                    for attribute in ("skipIfZero", "skipIfEqual", "skipIfDifferent"):
                        values = [part.strip() for part in (pass_node.get(attribute, "") if pass_node is not None else "").split(",") if part.strip()]
                        if any(value not in plugin_param_ids for value in values):
                            raise ValueError("pass condition references an unknown parameter")
                        conditions[attribute] = values
                    pass_defs.append((targets, scale, conditions["skipIfZero"], conditions["skipIfEqual"], conditions["skipIfDifferent"]))
                if pass_defs and pass_defs[-1][0]:
                    raise ValueError("the final render pass must write to the output")

                manifest = {
                    "api": 1,
                    "id": item.get("id", ""),
                    "name": item.get("name_en") or item.get("name") or item.get("id"),
                    "category": CATEGORY_ZH.get(item.get("category", ""), "其他"),
                    "version": "bundled",
                    "author": "Nova Effect SDK archive",
                    "description": item.get("desc_en") or item.get("desc") or "",
                    "params": plugin_params,
                }
                # The engine validates all manifests once again on registration.
                if not manifest["id"] or manifest["id"].startswith("ec."):
                    raise ValueError("invalid or reserved effect id")
                if len(plugin_params) > 256:
                    raise ValueError("too many parameters")
                if len({p["id"] for p in plugin_params}) != len(plugin_params):
                    raise ValueError("duplicate parameter id")

                safe_name = re.sub(r"[^A-Za-z0-9_]", "_", manifest["id"])
                shader_file = safe_name + ".frag"
                (shader_dir / shader_file).write_text(source, encoding="utf-8")
                uniform_lines = []
                kind_map = {
                    "float": "Float", "int": "Int", "bool": "Bool",
                    "vec2": "Vec2", "vec3": "Vec3", "vec4": "Vec4",
                    "mat4": "Mat4", "sampler2D": "Sampler2D",
                }
                for name, uniform_type, source_ids in uniform_defs:
                    if uniform_type not in kind_map:
                        raise ValueError("unsupported uniform type: " + uniform_type)
                    if uniform_type == "sampler2D":
                        source_kind = source_ids[0]
                        uniform_lines.append(
                            "UniformBinding { name: %s, kind: UniformKind::Sampler2D, "
                            "params: &[], texture_source: Some(TextureSource::%s) }" %
                            (rust_str(name), "Content" if source_kind == "content" else "Buffer")
                        )
                    else:
                        uniform_lines.append(
                            "UniformBinding { name: %s, kind: UniformKind::%s, params: %s, "
                            "texture_source: None }" %
                            (rust_str(name), kind_map[uniform_type], rust_slice_strings(source_ids))
                        )
                texture_lines = []
                for name, source_kind, texture_scale in textures:
                    texture_lines.append(
                        "TextureBinding { name: %s, source: TextureSource::%s, scale: %s }" %
                        (rust_str(name), "Content" if source_kind == "content" else "Buffer", rust_f32(texture_scale))
                    )
                pass_lines = []
                for targets, scale, skip_zero, skip_equal, skip_different in pass_defs:
                    pass_lines.append(
                        "PassSpec { targets: %s, scale: %s, skip_if_zero: %s, skip_if_equal: %s, skip_if_different: %s }" %
                        (rust_slice_strings(targets), rust_f32(scale), rust_slice_strings(skip_zero),
                         rust_slice_strings(skip_equal), rust_slice_strings(skip_different))
                    )
                supported_ids.add(manifest["id"])
                generated.append(
                    "NovaDefinition { manifest_json: %s, "
                    "shader: include_str!(concat!(env!(\"OUT_DIR\"), \"/nova-shaders/%s\")), "
                    "uniforms: &[%s], textures: &[%s], passes: &[%s] }" %
                    (rust_raw(json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))),
                     shader_file, ", ".join(uniform_lines),
                     ", ".join(texture_lines), ", ".join(pass_lines))
                )
            except (KeyError, ValueError, ET.ParseError, UnicodeDecodeError) as error:
                reason = reason or str(error)
            if reason:
                skipped[reason] = skipped.get(reason, 0) + 1

    # Keep every archive item discoverable in all Effects & Presets layouts.
    # Effects with a validated image shader use the real GLES plugin above. Other stages,
    # JS effects and effects requiring host-owned inputs are added as visibly catalog-only
    # entries; the UI blocks applying them instead of silently rendering a pass-through.
    with zipfile.ZipFile(archive_path) as metadata_archive:
        for item in catalog:
            effect_id = item.get("id", "")
            if effect_id in supported_ids or not effect_id or effect_id.startswith("ec.") or not re.fullmatch(r"[A-Za-z0-9._-]+", effect_id):
                continue
            xml_root = None
            try:
                xml_name = item.get("file")
                if xml_name:
                    xml_root = ET.fromstring(metadata_archive.read("effects_xml/" + xml_name))
            except (KeyError, ET.ParseError, UnicodeDecodeError):
                xml_root = None
    
            params = []
            params_node = xml_root.find("params") if xml_root is not None else None
            if params_node is not None:
                seen_params = set()
                for node in list(params_node):
                    if node.tag.lower() not in KNOWN_PARAM_TAGS:
                        continue
                    try:
                        parsed, _ = parse_param(node, "float")
                    except (ValueError, KeyError, TypeError):
                        continue
                    for param in parsed:
                        if param["id"] in seen_params:
                            continue
                        seen_params.add(param["id"])
                        params.append(param)
                        if len(params) >= 256:
                            break
                    if len(params) >= 256:
                        break
    
            metadata = {
                "api": 1,
                "id": effect_id,
                "name": item.get("name_en") or item.get("name") or effect_id,
                "category": CATEGORY_ZH.get(item.get("category", ""), "其他效果"),
                "version": "bundled",
                "author": "Nova Effect SDK archive",
                "description": item.get("desc_en") or item.get("desc") or "This archive effect needs a dedicated runtime stage.",
                "params": params,
            }
            try:
                # Mirror the plugin API's structural constraints before generating a manifest.
                if not metadata["name"].strip() or not metadata["category"].strip():
                    continue
                if len({p["id"] for p in params}) != len(params):
                    continue
                catalog_only_manifests.append(
                    rust_raw(json.dumps(metadata, ensure_ascii=False, separators=(",", ":")))
                )
            except (KeyError, ValueError, TypeError):
                continue
    
    source_lines = [
        "// Generated from Nova效果库-完整提取.zip; do not edit by hand.",
        "pub(super) static NOVA_DEFINITIONS: &[NovaDefinition] = &[",
        *[line + "," for line in generated],
        "];",
        "",
    ]
    catalog_lines = [
        "// Catalog-only metadata: these effects are discoverable but blocked from apply until their native stage exists.",
        "pub(super) static NOVA_CATALOG_ONLY_MANIFESTS: &[&str] = &[",
        *[line + "," for line in catalog_only_manifests],
        "];",
        "",
    ]
    (out / "nova_catalog_only_generated.rs").write_text("\n".join(catalog_lines), encoding="utf-8")
    (out / "nova_effects_generated.rs").write_text("\n".join(source_lines), encoding="utf-8")
    report = {
        "archive": archive_path.name,
        "catalog_entries": len(catalog),
        "runtime_glsl_image_effects": len(generated),
        "catalog_only_effects": len(catalog_only_manifests),
        "discoverable_effect_entries": len(generated) + len(catalog_only_manifests),
        "skipped": dict(sorted(skipped.items())),
    }
    (out / "nova-import-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Nova GLSL runtime import:", json.dumps(report, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
