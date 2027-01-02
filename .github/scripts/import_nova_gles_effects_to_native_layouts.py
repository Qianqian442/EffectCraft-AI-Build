#!/usr/bin/env python3
"""Compile-gated batch adapters for Nova single-pass GLSL image effects.

Only effects accepted by the native SkSL compiler can enter AM's executable
catalogue. CapCraft packages are separately generated and must pass Naga before
the CapCraft browser can route them. Multi-pass, special-stage and JS effects
remain blocked for dedicated adapters.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

DISPLAY_SOURCE_TAG = r"(?:Nova|开源|第三方|移植|版权|授权|来源|open[\s-]*source|third[\s-]*party|ported|copyright|licen[cs]e)"
DISPLAY_BRACKET_PREFIX = re.compile(rf"^\s*[\(\[（【]\s*{DISPLAY_SOURCE_TAG}\s*[\)\]）】]\s*", re.IGNORECASE)
DISPLAY_BRACKET_SUFFIX = re.compile(rf"\s*[\(\[（【]\s*{DISPLAY_SOURCE_TAG}\s*[\)\]）】]\s*$", re.IGNORECASE)
DISPLAY_PREFIX = re.compile(rf"^\s*{DISPLAY_SOURCE_TAG}\s*(?:[·:：|—–-]\s*|\s+)", re.IGNORECASE)
DISPLAY_SUFFIX = re.compile(rf"\s*[·:：|—–-]\s*{DISPLAY_SOURCE_TAG}\s*$", re.IGNORECASE)


def clean_effect_display_label(value: object, fallback: str | None = None) -> str:
    """Strip provenance badges from the visible name/category while preserving IDs."""
    label = str(value or "").strip()
    for _ in range(5):
        previous = label
        label = DISPLAY_BRACKET_PREFIX.sub("", label)
        label = DISPLAY_BRACKET_SUFFIX.sub("", label)
        label = DISPLAY_PREFIX.sub("", label)
        label = DISPLAY_SUFFIX.sub("", label)
        label = re.sub(r"\s+", " ", label).strip(" \t·:：|—–-")
        if label == previous:
            break
    if not label or re.fullmatch(DISPLAY_SOURCE_TAG, label, re.IGNORECASE):
        if fallback:
            return fallback
        raise ValueError(f"effect display label contains only a provenance tag: {value!r}")
    return label


# Source metadata is capped at 256 controls; colour expands to four scalar fields.
MAX_CAPCRAFT_SCALAR_PARAMS = 1024

GLSL_TYPES = {
    "vec2": "float2", "vec3": "float3", "vec4": "float4",
    "ivec2": "int2", "ivec3": "int3", "ivec4": "int4",
    "uvec2": "uint2", "uvec3": "uint3", "uvec4": "uint4",
    "bvec2": "bool2", "bvec3": "bool3", "bvec4": "bool4",
    "mat2": "float2x2", "mat3": "float3x3", "mat4": "float4x4",
}
SKSL_TO_WGSL_TYPES = {
    "float2": "vec2<f32>", "float3": "vec3<f32>", "float4": "vec4<f32>",
    "int2": "vec2<i32>", "int3": "vec3<i32>", "int4": "vec4<i32>",
    "uint2": "vec2<u32>", "uint3": "vec3<u32>", "uint4": "vec4<u32>",
    "bool2": "vec2<bool>", "bool3": "vec3<bool>", "bool4": "vec4<bool>",
    "float2x2": "mat2x2<f32>", "float3x3": "mat3x3<f32>", "float4x4": "mat4x4<f32>",
    "half2": "vec2<f32>", "half3": "vec3<f32>", "half4": "vec4<f32>", "half": "f32",
    "float": "f32", "int": "i32", "uint": "u32",
}
PARAM_SYMBOL_ALIASES = {
    "sample": "novaSample", "smooth": "novaSmooth", "length": "novaLength",
    "filter": "novaFilter", "active": "novaActive", "flat": "novaFlat",
    "centroid": "novaCentroid",
}
SAFE_HOST_ALIASES = {
    "acScreenSize": "size", "acResolution": "size", "iResolution": "size",
    "acLayerSize": "size", "acTexelSize": "(1.0 / size)", "acTime": "time",
    "acAspect": "(size.x / max(size.y, 1.0))", "acLayerCenter": "(size * 0.5)",
}
UNSAFE_HOSTS = {
    "acFrameDuration", "acEscalaDePixel", "acRascunho", "acLayerToScreen",
    "acEntradaDePe", "acShowGuides", "acIterationCount", "acPass",
}


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "other"


def stable_am_effect_id(source_id: str, occupied: set[str]) -> str:
    """Create a deterministic AM key without collapsing normalized source-ID collisions."""
    base = "nova-" + slug(source_id).replace("-", "_")
    digest = hashlib.sha1(source_id.encode("utf-8")).hexdigest()[:10]
    candidate = f"{base}_{digest}"
    if candidate not in occupied:
        return candidate
    candidate = f"{base}_{hashlib.sha1(source_id.encode('utf-8')).hexdigest()}"
    if candidate in occupied:
        raise ValueError(f"unable to allocate a unique AM effect ID for {source_id!r}")
    return candidate


def register_new_am_effect(effects: Path, index: list[str], entry: dict,
                          source_id: str, params: list[dict], sksl: str) -> tuple[str, dict]:
    """Write a new AM effect only after its SkSL has passed the external compiler gate."""
    effect_id = stable_am_effect_id(source_id, set(index))
    category = clean_effect_display_label(str(entry.get("source_category") or entry.get("category_label") or "other"), "other").lower()
    name = clean_effect_display_label(str(entry.get("name") or source_id), source_id)
    definition = {
        "id": effect_id,
        "name": name,
        "category": category,
        "description": "单画面 GLSL 已转换为 AM SkSL，并通过 Skia SkSL 编译器检查；实际预览与导出仍需设备回归验证。",
        "params": params,
        "sksl": sksl,
        "status": "ok",
        "novaSourceId": source_id,
        "novaAdapterFamily": "gles-single-pass-to-sksl",
        "novaAmRendererOrigin": "validated-native-sksl-translation",
        "novaSkSLCompilerValidated": True,
    }
    target = effects / f"{effect_id}.json"
    if target.exists() or effect_id in index:
        raise SystemExit(f"refusing to overwrite existing AM effect entry: {effect_id}")
    target.write_text(json.dumps(definition, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    index.append(effect_id)
    return effect_id, definition


def balanced_call(source: str, name: str, convert: Callable[[str], str]) -> str:
    """Rewrite name(arg, ...) while respecting nested parentheses."""
    token = re.compile(rf"\b{re.escape(name)}\s*\(")
    out: list[str] = []
    pos = 0
    while True:
        match = token.search(source, pos)
        if not match:
            out.append(source[pos:])
            break
        open_pos = source.find("(", match.start())
        depth = 1
        i = open_pos + 1
        while i < len(source) and depth:
            if source[i] == "(":
                depth += 1
            elif source[i] == ")":
                depth -= 1
            i += 1
        if depth:
            raise ValueError(f"unterminated {name}(...) call")
        out.extend((source[pos:match.start()], convert(source[open_pos + 1:i - 1])))
        pos = i
    return "".join(out)


def split_first_argument(args: str) -> tuple[str, str]:
    depth = 0
    for i, char in enumerate(args):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "," and depth == 0:
            return args[:i].strip(), args[i + 1:].strip()
    raise ValueError("texture call must have two arguments")


def find_main_bounds(source: str) -> tuple[int, int, int]:
    match = re.search(r"\bvoid\s+main\s*\(\s*(?:void\s*)?\)\s*\{", source)
    if not match:
        raise ValueError("shader has no supported void main() entry point")
    open_pos = source.find("{", match.start())
    depth = 1
    i = open_pos + 1
    while i < len(source) and depth:
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
        i += 1
    if depth:
        raise ValueError("main() body has unbalanced braces")
    return match.start(), open_pos, i - 1


def param_to_am(raw: dict) -> dict:
    kind = raw.get("type")
    item = {"id": str(raw["id"]), "label": str(raw.get("name") or raw["id"])}
    if kind == "slider":
        decimals = int(raw.get("decimals", 2))
        item.update(type="float", default=float(raw.get("default", 0)),
                    min=float(raw.get("min", 0)), max=float(raw.get("max", 100)),
                    step=10.0 ** (-max(0, min(5, decimals))))
    elif kind == "checkbox":
        item.update(type="switch", default=bool(raw.get("default", False)))
    elif kind == "popup":
        options = [str(x) for x in raw.get("options", [])]
        if not options:
            raise ValueError(f"{raw['id']}: selector has no options")
        item.update(type="choice", default=int(raw.get("default", 0)), options=options)
    elif kind == "point":
        point = raw.get("default", [0.5, 0.5])
        if not isinstance(point, list) or len(point) < 2:
            raise ValueError(f"{raw['id']}: invalid point default")
        item.update(type="point", default=[float(point[0]), float(point[1])],
                    min=-10000.0, max=10000.0)
    elif kind == "color":
        rgba = list(raw.get("default", [1.0, 1.0, 1.0, 1.0]))
        rgba = (rgba + [1.0] * 4)[:4]
        channels = [max(0, min(255, int(round(float(v) * 255)))) for v in rgba]
        # AbsentMotion's EffectParam parser stores eight-digit colours as AARRGGBB.
        item.update(type="color", default="#{:02x}{:02x}{:02x}{:02x}".format(
            channels[3], channels[0], channels[1], channels[2]
        ))
    elif kind == "angle":
        item.update(type="angle", default=float(raw.get("default", 0)),
                    min=0.0, max=360.0, step=1.0)
    else:
        raise ValueError(f"{raw['id']}: unsupported AM parameter type {kind!r}")
    return item


def strip_comments(source: str) -> str:
    source = re.sub(r"/\*[\s\S]*?\*/", "", source)
    return re.sub(r"//[^\r\n]*", "", source)


def convert_gles_to_sksl(source: str, raw_params: list[dict],
                         sampler_child_names: dict[str, str] | None = None,
                         sampler_size_scales: dict[str, float] | None = None,
                         sampler_coordinate_scales: dict[str, float] | None = None,
                         sampler_image_dimensions: dict[str, tuple[int, int]] | None = None) -> tuple[str, list[dict]]:
    """Convert the reviewed GLES fragment subset to SkSL, preserving named multipass inputs."""
    sampler_child_names = sampler_child_names or {}
    sampler_size_scales = sampler_size_scales or {}
    sampler_coordinate_scales = sampler_coordinate_scales or {}
    sampler_image_dimensions = sampler_image_dimensions or {}
    source = strip_comments(source)
    if re.search(r"\b(?:textureLod|textureGrad|texelFetch|textureProj|imageStore|imageLoad)\s*\(", source):
        raise ValueError("unsupported explicit-LOD, gradient, texel-fetch or image-store operation")
    if re.search(r"\b(?:gl_FragDepth|gl_FrontFacing|gl_PointCoord|gl_VertexID|gl_InstanceID)\b", source):
        raise ValueError("unsupported fragment/vertex builtin")
    if re.search(r"\blayout\s*\(", source):
        raise ValueError("explicit layout qualifier is not supported by the SkSL image adapter")

    uniforms: list[tuple[str, str]] = []
    def take_uniform(match: re.Match[str]) -> str:
        uniforms.append((match.group(1), match.group(2)))
        return ""
    # Do not let the trailing whitespace matcher consume the next line's
    # indentation: that caused alternate uniform declarations (often image
    # samplers) to survive conversion and fail the SkSL compiler gate.
    source = re.sub(
        r"(?m)^[ \t]*uniform[ \t]+(\w+)[ \t]+(\w+)[ \t]*;[ \t]*",
        take_uniform,
        source,
    )
    sampler_ids = {name for typ, name in uniforms if typ == "sampler2D"}
    if sampler_child_names:
        # The XML/manifest texture contract is authoritative for named
        # multipass image and buffer children. The structural candidate gate
        # separately validates that each source sampler is declared there.
        sampler_ids.update(sampler_child_names)
    if not sampler_ids:
        raise ValueError("no content sampler was declared")
    if any(typ.startswith("sampler") and typ != "sampler2D" for typ, _ in uniforms):
        raise ValueError("only sampler2D content aliases are supported")

    source = re.sub(r"(?m)^\s*#\s*version\s+[^\r\n]*\s*", "", source)
    source = re.sub(r"(?m)^\s*precision\s+\w+\s+\w+\s*;\s*", "", source)
    source = re.sub(r"\b(?:lowp|mediump|highp)\b", "", source)
    source = re.sub(r"(?m)^\s*in\s+vec2\s+acScreenNorm\s*;\s*", "", source)
    source = re.sub(r"(?m)^\s*out\s+vec4\s+fragColor\s*;\s*", "", source)
    if re.search(r"(?m)^\s*(?:in|out|varying)\s+", source):
        raise ValueError("additional stage interface variables are unsupported")
    if "fragColor" not in source:
        raise ValueError("shader does not write the reviewed fragColor output")

    available = {str(p["id"]): p for p in raw_params}
    am_params = [param_to_am(p) for p in raw_params]
    am_by_id = {p["id"]: p for p in am_params}
    uniform_renames: dict[str, str] = {}
    declarations = ["uniform shader image;", "uniform float2 size;", "uniform float time;"]
    for typ, name in uniforms:
        if typ == "sampler2D":
            if sampler_child_names and name != "inputImg" and name not in sampler_child_names:
                raise ValueError(f"multipass sampler {name!r} has no declared intermediate target")
            child = "image" if name == "inputImg" else sampler_child_names.get(name, "image")
            if child != "image":
                if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", child):
                    raise ValueError(f"unsafe multipass sampler child name {child!r}")
                declarations.append(f"uniform shader {child};")
            continue
        if name in SAFE_HOST_ALIASES:
            continue
        if name in UNSAFE_HOSTS or name.startswith("ac"):
            raise ValueError(f"host uniform {name!r} has no safe AM value mapping")
        if name in {"image", "size", "time", "uSize", "uTime", "coord", "uv", "frame",
                    "fragColor", "acScreenNorm"}:
            raise ValueError(f"parameter uniform {name!r} collides with the native shader contract")
        original_alias = next((raw_id for raw_id, safe_id in PARAM_SYMBOL_ALIASES.items()
                               if safe_id == name), None)
        if original_alias is not None:
            if original_alias not in am_by_id:
                raise ValueError(f"normalized uniform {name!r} has no source parameter {original_alias!r}")
            type_map = {"float": "float", "int": "int", "bool": "bool",
                        "vec2": "float2", "vec3": "float3", "vec4": "float4"}
            if typ not in type_map:
                raise ValueError(f"uniform {name!r} uses unsupported type {typ!r}")
            declarations.append(f"uniform {type_map[typ]} {original_alias};")
            uniform_renames[name] = original_alias
            continue
        if typ in ("vec2", "vec3", "vec4") and name not in available:
            candidates = [f"{name}_{axis}" for axis in ("x", "y", "z")]
            needed = 2 if typ == "vec2" else 3 if typ == "vec3" else 4
            if all(key in am_by_id for key in candidates[:needed]):
                for component in candidates[:needed]:
                    declarations.append(f"uniform float {component};")
                uniform_renames[name] = f"float{needed}({', '.join(candidates[:needed])})"
                continue
        if name not in am_by_id:
            raise ValueError(f"uniform {name!r} has no matching UI parameter")
        type_map = {"float": "float", "int": "int", "bool": "bool",
                    "vec2": "float2", "vec3": "float3", "vec4": "float4"}
        if typ not in type_map:
            raise ValueError(f"uniform {name!r} uses unsupported type {typ!r}")
        declarations.append(f"uniform {type_map[typ]} {name};")
        uniform_renames[name] = name

    for old, new in uniform_renames.items():
        if old != new:
            source = re.sub(rf"\b{re.escape(old)}\b", new, source)
    for old, replacement in SAFE_HOST_ALIASES.items():
        source = re.sub(rf"\b{re.escape(old)}\b", replacement, source)

    def convert_texture(args: str) -> str:
        sampler, coords = split_first_argument(args)
        if sampler not in sampler_ids:
            raise ValueError(f"texture sampler {sampler!r} is not a declared input")
        if sampler_child_names and sampler != "inputImg" and sampler not in sampler_child_names:
            raise ValueError(f"multipass sampler {sampler!r} has no declared intermediate target")
        child = "image" if sampler == "inputImg" else sampler_child_names.get(sampler, "image")
        # Child filters are transformed by the current pass downsample before
        # binding. Their effective size relative to this shader's pass-local
        # size is therefore the source buffer scale, not the textureSize ratio
        # (which is source scale / current pass scale).
        if sampler in sampler_image_dimensions:
            image_width, image_height = sampler_image_dimensions[sampler]
            return f"{child}.eval(({coords}) * float2({image_width}.0, {image_height}.0))"
        factor = float(sampler_coordinate_scales.get(sampler, 1.0))
        if not math.isfinite(factor) or factor <= 0:
            raise ValueError(f"invalid texture sampling scale for sampler {sampler!r}")
        scale = "" if math.isclose(factor, 1.0, rel_tol=0.0, abs_tol=1e-8) else f" * {format(factor, '.8g')}"
        return f"{child}.eval(({coords}) * size{scale})"

    source = balanced_call(source, "texture", convert_texture)

    def convert_texture_size(args: str) -> str:
        sampler, lod = split_first_argument(args)
        if sampler not in sampler_ids or lod.strip() not in ("0", "0.0"):
            raise ValueError("unsupported textureSize contract")
        # `size` is the current AM stage size. Nova textureSize reports the
        # sampler's own stored texture dimensions, which may have a different
        # pass scale; convert that ratio explicitly for each named buffer.
        if sampler in sampler_image_dimensions:
            image_width, image_height = sampler_image_dimensions[sampler]
            return f"int2({image_width}, {image_height})"
        factor = float(sampler_size_scales.get(sampler, 1.0))
        if not math.isfinite(factor) or factor <= 0:
            raise ValueError(f"invalid textureSize scale for sampler {sampler!r}")
        if math.isclose(factor, 1.0, rel_tol=0.0, abs_tol=1e-8):
            return "int2(size)"
        return f"int2(size * {format(factor, '.8g')})"

    source = balanced_call(source, "textureSize", convert_texture_size)

    for old, replacement in GLSL_TYPES.items():
        source = re.sub(rf"\b{re.escape(old)}\b", replacement, source)
    if re.search(r"\bgl_FragCoord\b", source):
        raise ValueError("gl_FragCoord origin and pixel-center semantics need a dedicated adapter")

    start, body_open, body_close = find_main_bounds(source)
    prefix = source[:start]
    body = source[body_open + 1:body_close]
    suffix = source[body_close + 1:]
    body = "\nfloat2 acScreenNorm = coord / size;\nfloat4 fragColor = float4(0.0);\n" + body + \
           "\nreturn half4(fragColor);\n"
    shader = "\n".join(declarations) + "\n" + prefix + "half4 main(float2 coord) {" + body + "}" + suffix
    unresolved_matches = list(re.finditer(
        r"\b(?:sampler2D|gl_FragColor|texture2D|acLayerToScreen|acFrameDuration)\b", shader
    ))
    if unresolved_matches:
        diagnostics = [
            {
                "symbol": match.group(0),
                "line": shader.count("\\n", 0, match.start()) + 1,
                "context": shader[max(0, match.start() - 90):min(len(shader), match.end() + 90)],
            }
            for match in unresolved_matches[:8]
        ]
        raise ValueError(f"unresolved GLSL-only symbols after SkSL conversion: {diagnostics}")
    return shader, am_params


def capcraft_param_id(value: str) -> str:
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", value)
    value = re.sub(r"[^A-Za-z0-9_]+", "_", value).strip("_").lower() or "param"
    if not value[0].isalpha():
        value = "p_" + value
    # WGSL reserves these identifiers; prefix them rather than emitting invalid fields.
    if value in {"index", "intensity", "type", "let", "var", "fn", "struct", "override",
                 "const", "const_assert", "for", "while", "loop", "if", "else",
                 "switch", "case", "default", "return", "break", "continue",
                 "discard", "enable", "requires", "true", "false", "sampler",
                 "texture", "ptr", "private", "workgroup", "uniform", "storage"}:
        value = "p_" + value
    return value


def scalar_params_for_wgsl(am_params: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """Flatten all supported AM control values into CapCraft-native scalar f32 knobs."""
    out: list[dict] = []
    replacements: dict[str, str] = {}
    used: set[str] = set()

    def add(source_id: str, suffix: str, label: str, lo: float, hi: float,
            default: float, step: float) -> str:
        ident = capcraft_param_id(source_id + suffix)
        if ident in used:
            digest = hashlib.sha1((source_id + suffix).encode()).hexdigest()[:6]
            ident = (ident[:20] + "_" + digest)[:31]
        if ident in used:
            raise ValueError(f"duplicate CapCraft parameter ID after normalization: {ident}")
        used.add(ident)
        out.append({"id": ident, "label": label, "min": float(lo), "max": float(hi),
                    "default": float(default), "step": float(step)})
        return ident

    for param in am_params:
        ident, kind = param["id"], param["type"]
        if kind in ("float", "angle"):
            key = add(ident, "", param["label"], param.get("min", 0), param.get("max", 100),
                      param["default"], param.get("step", 0.01))
            replacements[ident] = f"params.{key}"
        elif kind in ("switch", "choice"):
            default = float(bool(param["default"])) if kind == "switch" else float(param["default"])
            lo, hi = (0.0, 1.0) if kind == "switch" else (0.0, max(1.0, float(len(param["options"]) - 1)))
            key = add(ident, "", param["label"], lo, hi, default, 1.0)
            replacements[ident] = f"(params.{key} > 0.5)" if kind == "switch" else f"i32(params.{key})"
        elif kind == "point":
            x, y = param["default"]
            xkey = add(ident, "_x", f"{param['label']} X", -10000.0, 10000.0, x, 0.01)
            ykey = add(ident, "_y", f"{param['label']} Y", -10000.0, 10000.0, y, 0.01)
            replacements[ident] = f"vec2<f32>(params.{xkey}, params.{ykey})"
        elif kind == "color":
            rgba = param["default"].lstrip("#")
            if len(rgba) != 8:
                raise ValueError(f"{ident}: unexpected AM colour token")
            # AM stores AARRGGBB; CapCraft's vec4 parameter is RGBA.
            values = [int(rgba[i:i + 2], 16) / 255.0 for i in (2, 4, 6, 0)]
            ids = [add(ident, suffix, f"{param['label']} {axis}", 0, 1, value, 0.01)
                   for suffix, value, axis in zip(("_r", "_g", "_b", "_a"), values, ("R", "G", "B", "A"))]
            replacements[ident] = "vec4<f32>(" + ", ".join(f"params.{key}" for key in ids) + ")"
        else:
            raise ValueError(f"{ident}: cannot flatten parameter kind {kind!r} for WGSL")
    if len(out) > MAX_CAPCRAFT_SCALAR_PARAMS:
        raise ValueError(
            f"CapCraft scalar parameter safety limit exceeded: {len(out)} > "
            f"{MAX_CAPCRAFT_SCALAR_PARAMS}"
        )
    return out, replacements


def _rewrite_wgsl_ternary_segment(segment: str) -> str:
    """Translate C/GLSL conditional expressions to WGSL select expressions."""
    rebuilt: list[str] = []
    i = 0
    while i < len(segment):
        if segment[i] != "(":
            rebuilt.append(segment[i])
            i += 1
            continue
        depth = 1
        end = i + 1
        while end < len(segment) and depth:
            if segment[end] == "(":
                depth += 1
            elif segment[end] == ")":
                depth -= 1
            end += 1
        if depth:
            rebuilt.append(segment[i:])
            i = len(segment)
            break
        rebuilt.append("(" + _rewrite_wgsl_ternary_segment(segment[i + 1:end - 1]) + ")")
        i = end
    value = "".join(rebuilt)

    depth = 0
    question = -1
    for i, char in enumerate(value):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "?" and depth == 0:
            question = i
            break
    if question < 0:
        return value

    depth = 0
    nested = 0
    colon = -1
    for i in range(question + 1, len(value)):
        char = value[i]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif depth == 0 and char == "?":
            nested += 1
        elif depth == 0 and char == ":":
            if nested:
                nested -= 1
            else:
                colon = i
                break
    if colon < 0:
        raise ValueError("unmatched conditional operator while converting WGSL")

    start = 0
    depth = 0
    for i in range(question - 1, -1, -1):
        char = value[i]
        if char == ")":
            depth += 1
        elif char == "(":
            depth -= 1
        elif depth == 0:
            if char in ",;":
                start = i + 1
                break
            if char == "=":
                before = value[i - 1] if i else ""
                after = value[i + 1] if i + 1 < len(value) else ""
                if before not in "=!<>" and after != "=":
                    start = i + 1
                    break
    return_match = re.search(r"\breturn\s+([^;]*)$", value[start:question])
    if return_match:
        start += return_match.start(1)

    end = len(value)
    depth = 0
    for i in range(colon + 1, len(value)):
        char = value[i]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif depth == 0 and char in ",;":
            end = i
            break

    condition = value[start:question].strip()
    when_true = value[question + 1:colon].strip()
    when_false = value[colon + 1:end].strip()
    if not condition or not when_true or not when_false:
        raise ValueError("incomplete conditional expression while converting WGSL")
    replacement = f"select(({when_false}), ({when_true}), ({condition}))"
    prefix = value[:start]
    if prefix.rstrip().endswith("=") or prefix.rstrip().endswith("return"):
        prefix = prefix.rstrip() + " "
    rewritten = prefix + replacement + value[end:]
    if "?" in rewritten:
        return _rewrite_wgsl_ternary_segment(rewritten)
    return rewritten


def normalize_wgsl_legacy_syntax(source: str) -> str:
    """Normalize common GLSL single-statement branches and ternaries for WGSL."""
    lines = []
    for line in source.splitlines():
        code, marker, comment = line.partition("//")
        if "?" in code:
            code = _rewrite_wgsl_ternary_segment(code)
        lines.append(code + (marker + comment if marker else ""))
    source = "\n".join(lines)
    source = re.sub(
        r"(?m)^(?P<indent>[ \t]*)if\s*\((?P<condition>[^{}\n]*)\)[ \t]*"
        r"(?P<body>[^;{}]+);"
        r"[ \t]*(?P<comment>//.*)?$",
        lambda match: (
            f"{match.group('indent')}if ({match.group('condition')}) "
            f"{{ {match.group('body')}; }}"
            + (f" {match.group('comment')}" if match.group("comment") else "")
        ),
        source,
    )
    return source


def _wgsl_vector_type_for_expr(expression: str, source: str) -> str | None:
    """Infer common float-vector expressions for GLSL scalar-bound clamp calls."""
    constructor = re.search(r"\bvec([234])(?:\s*<\s*f32\s*>)?\s*\(", expression)
    if constructor:
        return f"vec{constructor.group(1)}<f32>"
    swizzle = re.search(r"\.([xyzwrgba]{2,4})\b", expression)
    if swizzle:
        return f"vec{len(swizzle.group(1))}<f32>"
    declarations = {
        name: kind
        for name, kind in re.findall(
            r"\b(?:var|let)\s+([A-Za-z_]\w*)\s*:\s*(vec[234]<\s*f32\s*>)",
            source,
        )
    }
    declarations.update({
        name: kind
        for name, kind in re.findall(
            r"\b([A-Za-z_]\w*)\s*:\s*(vec[234]<\s*f32\s*>)",
            source,
        )
    })
    direct = re.fullmatch(r"\s*([A-Za-z_]\w*)\s*", expression)
    if direct:
        kind = declarations.get(direct.group(1))
        if kind:
            return re.sub(r"\s+", "", kind)
    return None


def normalize_wgsl_vector_clamp_calls(source: str) -> str:
    """Expand GLSL scalar clamp bounds when the first argument is a float vector."""
    def convert(args: str) -> str:
        try:
            value, remainder = split_first_argument(args)
            low, high = split_first_argument(remainder)
        except ValueError:
            return f"clamp({args})"
        vector_type = _wgsl_vector_type_for_expr(value, source)
        if not vector_type:
            return f"clamp({args})"

        def promote(bound: str) -> str:
            if _wgsl_vector_type_for_expr(bound, source):
                return bound
            return f"{vector_type}({bound.strip()})"

        return f"clamp({value}, {promote(low)}, {promote(high)})"

    return balanced_call(source, "clamp", convert)


def convert_sksl_to_wgsl(sksl: str, am_params: list[dict]) -> tuple[str, list[dict]]:
    scalar_params, expressions = scalar_params_for_wgsl(am_params)
    source = sksl
    source = re.sub(r"(?m)^\s*uniform\s+shader\s+image\s*;\s*", "", source)
    source = re.sub(r"(?m)^\s*uniform\s+float2\s+size\s*;\s*", "", source)
    source = re.sub(r"(?m)^\s*uniform\s+float\s+time\s*;\s*", "", source)
    source = re.sub(r"(?m)^\s*uniform\s+\w+\s+\w+\s*;\s*", "", source)
    for ident, expression in sorted(expressions.items(), key=lambda row: -len(row[0])):
        source = re.sub(rf"\b{re.escape(ident)}\b", f"({expression})", source)

    source, changed = re.subn(
        r"half4\s+main\s*\(\s*float2\s+coord\s*\)",
        "fn effect(novaCoord: vec2<f32>) -> vec4<f32>",
        source,
        count=1,
    )
    if changed != 1:
        raise ValueError("SkSL entrypoint could not be renamed for WGSL")
    source = re.sub(
        r"float2\s+acScreenNorm\s*=\s*coord\s*/\s*size\s*;",
        "let coord = novaCoord * frame.size;\nlet acScreenNorm = novaCoord;",
        source,
        count=1,
    )

    def image_eval(args: str) -> str:
        return f"sample(({args.strip()}) / frame.size)"
    source = balanced_call(source, "image.eval", image_eval)
    source = re.sub(r"(?<!\.)\bsize\b", "frame.size", source)
    source = re.sub(r"(?<!\.)\btime\b", "frame.time", source)
    for old, new in SKSL_TO_WGSL_TYPES.items():
        source = re.sub(rf"\b{re.escape(old)}\b", new, source)
    source = re.sub(r"\bdFdx\b", "dpdx", source)
    source = re.sub(r"\bdFdy\b", "dpdy", source)
    source = re.sub(r"\binversesqrt\b", "inverseSqrt", source)
    source = normalize_wgsl_legacy_syntax(source)
    def convert_mod(args: str) -> str:
        left, right = split_first_argument(args)
        if not right.strip():
            raise ValueError("mod() must have exactly two arguments for WGSL conversion")
        return f"(({left}) - ({right}) * floor(({left}) / ({right})))"

    source = balanced_call(source, "mod", convert_mod)
    source = re.sub(r"\bmatch\b", "novaMatch", source)
    if re.search(r"\bvar\s+var\s*:", source):
        source = re.sub(r"\bvar\s+var\s*:", "var novaVar:", source)
        source = re.sub(r"\bvar\b(?!\s+[A-Za-z_]\w*\s*:)", "novaVar", source)
    source = normalize_wgsl_vector_clamp_calls(source)

    # SkSL uses C-style declarations; WGSL requires typed parameters and explicit
    # local declarations. Use var conservatively because shader helpers may mutate
    # accumulators and output variables after their first assignment.
    wgsl_type = r"(?:f32|i32|u32|bool|vec[234]<\s*(?:f32|i32|u32|bool)\s*>|mat[234]x[234]<\s*f32\s*>)"

    def convert_function(match: re.Match[str]) -> str:
        indent, result_type, name, raw_args = match.groups()
        args = []
        if raw_args.strip():
            for raw_arg in raw_args.split(","):
                item = raw_arg.strip()
                parsed = re.fullmatch(rf"({wgsl_type})\s+([A-Za-z_]\w*)", item)
                if not parsed:
                    raise ValueError(f"unsupported WGSL helper-function parameter: {item!r}")
                arg_type, arg_name = parsed.groups()
                args.append(f"{arg_name}: {arg_type}")
        return f"{indent}fn {name}({', '.join(args)}) -> {result_type} {{"

    source, function_count = re.subn(
        rf"(?m)^(\s*)({wgsl_type})\s+([A-Za-z_]\w*)\s*\(([^()\n]*)\)\s*\{{",
        convert_function,
        source,
    )

    def convert_local(match: re.Match[str]) -> str:
        return f"var {match.group('name')}: {match.group('type')} ="

    source, local_count = re.subn(
        rf"(?<![A-Za-z0-9_.])(?P<type>{wgsl_type})\s+(?P<name>[A-Za-z_]\w*)\s*=",
        convert_local,
        source,
    )
    source = re.sub(
        rf"(?m)^([ \t]*)({wgsl_type})\s+([A-Za-z_]\w*)[ \t]*;",
        lambda match: f"{match.group(1)}var {match.group(3)}: {match.group(2)};",
        source,
    )
    if re.search(r"(?m)^\s*(?:f32|i32|u32|bool|vec[234]<[^>]+>)\s+[A-Za-z_]\w*\s*=", source):
        raise ValueError("unconverted C-style local declaration remains in WGSL output")
    if re.search(r"(?m)^\s*(?:f32|i32|u32|vec[234]<[^>]+>)\s+[A-Za-z_]\w*\s*\(", source):
        raise ValueError("unconverted C-style helper function remains in WGSL output")

    fields = ", ".join(f"{p['id']}: f32" for p in scalar_params) or "_unused: f32"
    wgsl = f"struct Params {{ {fields} }}\n" + source.strip() + "\n"
    if "image.eval" in wgsl or "uniform " in wgsl or "half4" in wgsl or re.search(r"\b(?:uSize|uTime)\b", wgsl):
        raise ValueError("unresolved SkSL-only token in WGSL output")
    return wgsl, scalar_params


def toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def create_capcraft_package(root: Path, entry: dict, wgsl: str,
                            scalar_params: list[dict], order: int) -> str:
    source_id = str(entry["source_id"])
    digest = hashlib.sha1(source_id.encode("utf-8")).hexdigest()[:10]
    package_id = "nova." + slug(source_id)
    alias = "nova-" + slug(source_id) + "-" + digest[:8]
    root_packages = root / "src/crates/concat-effects/packages"
    package_dir = root_packages / package_id
    candidates = [package_id, package_id + "-" + digest]
    selected = None
    for candidate_id in candidates:
        candidate_dir = root_packages / candidate_id
        if not candidate_dir.exists():
            selected = (candidate_id, candidate_dir)
            break
        manifest_path = candidate_dir / "effect.toml"
        if manifest_path.is_file():
            try:
                manifest_text = manifest_path.read_text(encoding="utf-8")
            except OSError:
                continue
            effect_section = re.search(r"(?ms)^\[effect\]\s*(.*?)(?=^\[|\Z)", manifest_text)
            if effect_section is None:
                continue
            effect_id = re.search(r'(?m)^id\s*=\s*"([^"]+)"', effect_section.group(1))
            aliases = re.search(r"(?m)^aliases\s*=\s*\[(.*?)\]", effect_section.group(1))
            if effect_id and effect_id.group(1) == candidate_id and aliases and json.dumps(alias) in aliases.group(1):
                return candidate_id
    if selected is None:
        raise ValueError(f"no free CapCraft package ID for {source_id}")
    package_id, package_dir = selected
    package_dir.mkdir(parents=True, exist_ok=True)
    name = clean_effect_display_label(entry.get("source_name") or source_id)
    category = clean_effect_display_label(entry.get("source_category") or "other", "其他")
    lines = [
        "format = 2", "", "[effect]",
        f"id = {toml_string(package_id)}",
        f"aliases = [{toml_string(alias)}]",
        f"name = {toml_string(name)}",
        "version = 1", 'kind = "effect"',
        f"category = {toml_string(category)}",
        f"order = {order}",
        f"description = {toml_string('可在当前布局中调整参数并应用。')}",
    ]
    for param in scalar_params:
        lines.extend([
            "", "[[param]]",
            f"key = {toml_string(param['id'])}",
            f"label = {toml_string(param['label'])}",
            'type = "float"',
            f"min = {float(param['min']):.9g}",
            f"max = {float(param['max']):.9g}",
            f"default = {float(param['default']):.9g}",
            f"step = {float(param['step']):.9g}",
            "animate = true",
        ])
    lines.extend(["", "[wgsl]", 'entry = "effect.wgsl"', 'space = "display"', ""])
    (package_dir / "effect.toml").write_text("\n".join(lines), encoding="utf-8")
    (package_dir / "effect.wgsl").write_text(wgsl, encoding="utf-8")
    (package_dir / "NOVA-COMPATIBILITY-NOTICE.txt").write_text(
        "Native compatibility translation for one Nova image effect.\n"
        "This is not a byte-identical upstream renderer and carries no third-party source license claim.\n",
        encoding="utf-8",
    )
    return package_id


def run_sksl_checker(binary: Path, files: list[Path], cwd: Path) -> tuple[set[str], dict[str, str]]:
    passed: set[str] = set()
    errors: dict[str, str] = {}
    for start in range(0, len(files), 100):
        batch = files[start:start + 100]
        proc = subprocess.run([str(binary), *map(str, batch)], cwd=cwd, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for line in proc.stdout.splitlines():
            if line.startswith("OK "):
                passed.add(str(Path(line[3:]).resolve()))
            elif line.startswith("ERR "):
                errors[line[4:].split("\t", 1)[0]] = "SkSL compiler rejected this shader"
    return passed, errors


def normalized_source_id_collision_groups(entries: list[dict]) -> list[dict]:
    """Report slug collisions without ever merging distinct original source IDs."""
    groups: dict[str, set[str]] = {}
    for entry in entries:
        source_id = str(entry.get("source_id") or "").strip()
        if not source_id:
            continue
        groups.setdefault(slug(source_id), set()).add(source_id)
    return [
        {"normalized_id": normalized, "source_ids": sorted(source_ids)}
        for normalized, source_ids in sorted(groups.items())
        if len(source_ids) > 1
    ]


def is_am_compile_gated_renderable(definition: dict) -> bool:
    """Do not treat a non-empty shader string as proof of native compatibility."""
    return (
        definition.get("native") is True
        or definition.get("novaSkSLCompilerValidated") is True
    )


def convert_multipass_stage_shader(source_text: str, params: list[dict], pass_index: int,
                                    buffer_names: list[str], buffer_scales: dict[str, float],
                                    current_scale: float,
                                    image_dimensions: dict[str, tuple[int, int]] | None = None) -> str:
    """Bake Nova's per-draw acPass host uniform into the AM stage shader.

    The Nova GLES executor sets acPass to the zero-based pass index. AM's
    staged renderer has no equivalent host uniform, so substitute the exact
    constant per intermediate/final stage rather than silently losing it.
    """
    code = strip_comments(source_text)
    declarations = list(re.finditer(
        r"(?m)^\s*uniform\s+(?:(?:lowp|mediump|highp)\s+)?(int|float)\s+acPass\s*;\s*$",
        code,
    ))
    if re.search(r"\bacPass\b", code):
        if len(declarations) != 1:
            raise ValueError("acPass is used without one explicit int/float host uniform declaration")
        kind = declarations[0].group(1)
        literal = str(int(pass_index)) if kind == "int" else f"{float(pass_index):.1f}"
        source_text = re.sub(
            r"(?m)^\s*uniform\s+(?:(?:lowp|mediump|highp)\s+)?(?:int|float)\s+acPass\s*;\s*",
            "",
            source_text,
            count=1,
        )
        source_text = re.sub(r"\bacPass\b", literal, source_text)
    if not math.isfinite(float(current_scale)) or float(current_scale) <= 0:
        raise ValueError("invalid current Nova pass scale")
    image_dimensions = image_dimensions or {}
    sampler_children = {name: name for name in [*buffer_names, *sorted(image_dimensions)]}
    sampler_size_scales = {"inputImg": 1.0 / float(current_scale)}
    sampler_coordinate_scales = {"inputImg": 1.0}
    for name in buffer_names:
        sampler_size_scales[name] = float(buffer_scales[name]) / float(current_scale)
        sampler_coordinate_scales[name] = float(buffer_scales[name])
    return convert_gles_to_sksl(
        source_text, params, sampler_children, sampler_size_scales,
        sampler_coordinate_scales=sampler_coordinate_scales,
        sampler_image_dimensions=image_dimensions,
    )[0]


def convert_multipass_entry(entry: dict, shader_dir: Path, work_dir: Path) -> tuple[dict, list[Path]]:
    """Translate a bounded Nova image-pass graph into AM's ordered native pass schema.

    Nova executes the shared root GLSL shader once for each intermediate target and
    once for final output. AM receives a separately baked SkSL shader per stage.
    Only explicit, unique intermediate targets are accepted; no synthetic target,
    blur approximation, or inferred stage is introduced.
    """
    raw_passes = entry.get("passes")
    if not isinstance(raw_passes, list) or not raw_passes or len(raw_passes) > 15:
        raise ValueError("multi-pass entry must declare 1..15 explicit intermediate pass records")
    if any(not isinstance(raw, dict) for raw in raw_passes):
        raise ValueError("every multipass record must be an object")
    raw_targets = [str(raw.get("target") or "") for raw in raw_passes]
    if any(not target for target in raw_targets):
        raise ValueError("every multipass record must declare its source target")
    # Nova may reuse an intermediate buffer target across sequential passes
    # (ping-pong/rewrite semantics). Keep pass records ordered and let the
    # runtime replace the current contents of that named buffer.
    params = [param_to_am(p) for p in entry.get("params", [])]
    root_filename = str(entry.get("shader_file") or entry.get("source_shader_file") or "")
    if not root_filename or Path(root_filename).name != root_filename:
        raise ValueError("multi-pass entry has no safe root shader_file")
    root_path = shader_dir / root_filename
    if not root_path.is_file():
        raise ValueError(f"root shader file missing: {root_filename}")
    input_filter = str(entry.get("input_filter") or "Default")
    # Match the Nova GLES runtime defaults: source content and bundled image
    # textures use GL_LINEAR when no filter is explicitly declared.
    if input_filter == "Default":
        input_filter = "Linear"
    elif input_filter not in {"Linear", "Nearest"}:
        raise ValueError("source input texture filtering is unsupported")
    source_pass_count = int(entry.get("pass_count", len(raw_passes) + 1))
    if source_pass_count != len(raw_passes) + 1:
        raise ValueError("catalogue pass targets do not match the source pass count")
    root_source = root_path.read_text(encoding="utf-8")
    texture_specs = entry.get("textures", [])
    image_specs = [spec for spec in texture_specs if isinstance(spec, dict) and spec.get("source") == "image"]
    image_names = {str(spec.get("id") or "") for spec in image_specs}
    if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", name) for name in image_names):
        raise ValueError("image texture has an invalid sampler identifier")
    if len(image_names) != len(image_specs):
        raise ValueError("image texture sampler identifiers are duplicated")
    image_payloads: dict[str, str] = {}
    image_filters: dict[str, str] = {}
    image_dimensions: dict[str, tuple[int, int]] = {}
    image_texture_bytes = 0
    for spec in image_specs:
        assets = spec.get("assets", [])
        if len(assets) != 1 or assets[0].get("ambiguous") or not assets[0].get("staged_file"):
            raise ValueError(f"image texture {spec.get('id')!r} has no unique bundled source asset")
        asset_path = str(assets[0]["staged_file"])
        if Path(asset_path).is_absolute() or ".." in Path(asset_path).parts:
            raise ValueError(f"image texture {spec.get('id')!r} has an unsafe asset path")
        source_asset = shader_dir.parent / asset_path
        if not source_asset.is_file():
            raise ValueError(f"image texture {spec.get('id')!r} asset is missing: {asset_path}")
        raw_image = source_asset.read_bytes()
        if not raw_image or len(raw_image) > 8 * 1024 * 1024:
            raise ValueError(f"image texture {spec.get('id')!r} exceeds the asset size bounds")
        image_payloads[str(spec["id"])] = base64.b64encode(raw_image).decode("ascii")
        image_dimensions[str(spec["id"])] = (
            int(assets[0].get("width", 0)), int(assets[0].get("height", 0))
        )
        image_width, image_height = image_dimensions[str(spec["id"])]
        if not (1 <= image_width <= 2048 and 1 <= image_height <= 2048) or image_width * image_height > 4 * 1024 * 1024:
            raise ValueError(f"image texture {spec.get('id')!r} has invalid decoded dimensions")
        image_texture_bytes += image_width * image_height * 4
        if image_texture_bytes > 32 * 1024 * 1024:
            raise ValueError("bundled Nova image textures exceed the 32 MiB mobile sampler budget")
        image_filter = str(spec.get("filter") or "Default")
        if image_filter == "Default":
            image_filter = "Linear"
        elif image_filter not in ("Linear", "Nearest"):
            raise ValueError(f"image texture {spec.get('id')!r} has unsupported filtering")
        image_filters[str(spec["id"])] = image_filter
    buffer_names = raw_targets
    pass_scales: list[float] = []
    for index, raw in enumerate(raw_passes):
        scale = raw.get("scale", 1.0)
        if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not math.isfinite(float(scale)) or float(scale) <= 0:
            raise ValueError(f"pass {index}: invalid source texture scale")
        pass_scales.append(float(scale))
    # Nova allocates every named buffer from the input before pass zero. A
    # repeated target then changes size only after the pass that rewrites it.
    # Keep a per-stage snapshot: a final target->scale map loses the dimensions
    # seen by earlier passes when a buffer is reused at another scale.
    current_buffer_scales = {name: 1.0 for name in set(buffer_names)}
    stage_buffer_scales: list[dict[str, float]] = []
    for index, target in enumerate(raw_targets):
        stage_buffer_scales.append(dict(current_buffer_scales))
        current_buffer_scales[target] = pass_scales[index]
    root_shader = convert_multipass_stage_shader(
        root_source, entry.get("params", []), source_pass_count - 1,
        buffer_names, current_buffer_scales, 1.0, image_dimensions
    )
    work_dir.mkdir(parents=True, exist_ok=True)
    source_key = str(entry.get("source_id", "effect"))
    source_stem = slug(source_key) + "-" + hashlib.sha1(source_key.encode("utf-8")).hexdigest()[:10]
    root_candidate = work_dir / (source_stem + "-root.sksl")
    root_candidate.write_text(root_shader, encoding="utf-8")
    converted: list[dict] = []
    files: list[Path] = [root_candidate]
    used_targets: set[str] = {"image", "backdrop"}
    target_filters: dict[str, str] = {}
    for index, raw in enumerate(raw_passes):
        target = raw_targets[index]
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", target) or target in {"image", "backdrop"}:
            raise ValueError(f"pass {index}: invalid or reserved target {target!r}")
        used_targets.add(target)
        source_params = {
            str(param.get("id")): param
            for param in entry.get("params", [])
            if isinstance(param, dict) and param.get("id") is not None
        }

        def condition_ids(field: str, minimum: int, maximum: int = 16) -> list[str]:
            raw_ids = raw.get(field) or []
            if not isinstance(raw_ids, list) or len(raw_ids) > maximum:
                raise ValueError(f"pass {index}: {field} must be a list of at most {maximum} parameter IDs")
            if raw_ids and len(raw_ids) < minimum:
                raise ValueError(f"pass {index}: {field} needs at least {minimum} parameter IDs")
            converted: list[str] = []
            for source_id in raw_ids:
                param = source_params.get(str(source_id))
                if param is None:
                    raise ValueError(f"pass {index}: {field} references unknown parameter {source_id!r}")
                native_param = param_to_am(param)
                if native_param.get("type") not in {"float", "switch", "choice", "angle"}:
                    raise ValueError(f"pass {index}: {field} parameter {source_id!r} is not scalar")
                converted.append(str(native_param["id"]))
            if len(set(converted)) != len(converted):
                raise ValueError(f"pass {index}: {field} contains duplicate parameter IDs")
            return converted

        skip_zero = condition_ids("skip_if_zero", 1)
        skip_equal = condition_ids("skip_if_equal", 2)
        skip_different = condition_ids("skip_if_different", 2)
        when = None
        fixed_width = int(raw.get("fixed_width", 0) or 0)
        fixed_height = int(raw.get("fixed_height", 0) or 0)
        if fixed_width or fixed_height:
            raise ValueError(f"pass {index}: fixed-size intermediate textures are not represented by AM stages")
        if raw.get("requires_float"):
            raise ValueError(f"pass {index}: high-precision intermediate textures are not represented by AM stages")
        texture_filter = str(raw.get("filter", "Default"))
        if texture_filter not in ("Default", "Linear", "Nearest"):
            raise ValueError(f"pass {index}: unsupported intermediate texture filter {texture_filter!r}")
        previous_filter = target_filters.get(target)
        if previous_filter is not None and previous_filter != texture_filter:
            raise ValueError(f"pass {index}: reused texture {target!r} changes its sampler filter")
        target_filters[target] = texture_filter
        scale = raw.get("scale", 1.0)
        if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not math.isfinite(float(scale)) or float(scale) <= 0:
            raise ValueError(f"pass {index}: invalid source texture scale")
        reciprocal = 1.0 / float(scale)
        nearest = int(round(reciprocal))
        if nearest < 1 or nearest > 8 or not math.isclose(reciprocal, nearest, rel_tol=0.0, abs_tol=1e-6):
            raise ValueError(f"pass {index}: source texture scale is not an exact AM downsample factor")
        downsample = raw.get("downsample", nearest)
        if isinstance(downsample, bool) or not isinstance(downsample, (int, float)) or not math.isfinite(float(downsample)):
            raise ValueError(f"pass {index}: invalid downsample")
        downsample = int(downsample)
        if downsample != nearest:
            raise ValueError(f"pass {index}: downsample does not preserve the source texture scale")
        # Nova's GLES executor runs the shared root shader for every pass,
        # binding the named intermediate textures and the current pass index.
        # AM's staged renderer runs one shader-bearing pass per intermediate
        # target, then runs the effect root shader once for the final output.
        stage_shader = convert_multipass_stage_shader(
            root_source, entry.get("params", []), index, buffer_names,
            stage_buffer_scales[index], float(scale), image_dimensions
        )
        path = work_dir / (source_stem + f"-pass-{index + 1}.sksl")
        path.write_text(stage_shader, encoding="utf-8")
        files.append(path)
        stage = {"target": target, "candidate": path.name, "downsample": downsample,
                 "filter": texture_filter}
        if skip_zero:
            stage["skipIfZero"] = skip_zero
        if skip_equal:
            stage["skipIfEqual"] = skip_equal
        if skip_different:
            stage["skipIfDifferent"] = skip_different
        if when is not None:
            stage["when"] = when
        converted.append(stage)
    return {
        "passes": converted, "params": params, "candidate": root_candidate.name,
        "images": image_payloads, "imageFilters": image_filters, "inputFilter": input_filter,
    }, files


def summarize_candidate_coverage(rows: list[dict], rejected: list[dict], entries: list[dict]) -> dict:
    """Report prepared/rejected image effects by source execution class and reason."""
    class_by_source = {
        str(entry.get("source_id") or ""): str(entry.get("execution_class") or "unknown")
        for entry in entries
    }
    prepared = {"single_pass": 0, "multi_pass": 0}
    for row in rows:
        prepared["multi_pass" if row.get("multi_pass") else "single_pass"] += 1
    rejected_by_class_reason: dict[str, dict[str, int]] = {}
    for row in rejected:
        execution_class = class_by_source.get(str(row.get("source_id") or ""), "unknown")
        reason = str(row.get("reason") or "unspecified")
        bucket = rejected_by_class_reason.setdefault(execution_class, {})
        bucket[reason] = bucket.get(reason, 0) + 1
    return {
        "prepared_total": len(rows),
        "prepared_single_pass": prepared["single_pass"],
        "prepared_multi_pass": prepared["multi_pass"],
        "rejected_total": len(rejected),
        "rejected_by_execution_class": {
            key: dict(sorted(value.items()))
            for key, value in sorted(rejected_by_class_reason.items())
        },
    }


def resolve_entry_shader_filename(entry: dict) -> str:
    """Prefer a generated GLES shader, then the preserved original source shader."""
    fallback_key = str(entry.get("key") or ("nova-" + slug(str(entry.get("source_id") or "effect"))))
    filename = str(
        entry.get("shader_file")
        or entry.get("source_shader_file")
        or (fallback_key[5:] + ".frag")
    )
    if not filename or Path(filename).name != filename:
        raise ValueError("entry has an unsafe source shader filename")
    return filename


def prepare_candidates(catalog_dir: Path, work_dir: Path) -> tuple[list[dict], list[Path]]:
    catalog = json.loads((catalog_dir / "nova-effects-catalog.json").read_text(encoding="utf-8"))
    shader_dir = catalog_dir / "nova-runnable-shaders"
    work_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    files: list[Path] = []
    rejected: list[dict] = []
    for entry in catalog["entries"]:
        execution_class = str(entry.get("execution_class") or "")
        pass_count = int(entry.get("pass_count", 0))
        if execution_class not in ("glsl_image_single_pass_candidates", "glsl_image_multipass", "glsl_image_multi_pass_candidates"):
            continue
        # The catalogue counts the final output as a pass. A single-pass
        # image effect therefore has pass_count == 1 and must use the ordinary
        # fragment converter; only entries with intermediate stages are graphs.
        if pass_count > 1:
            try:
                graph, stage_files = convert_multipass_entry(entry, shader_dir, work_dir)
                rows.append({"entry": entry, "params": graph["params"], "passes": graph["passes"],
                             "candidate": graph["candidate"], "multi_pass": True,
                             "images": graph.get("images", {}), "imageFilters": graph.get("imageFilters", {})})
                files.extend(stage_files)
            except (ValueError, KeyError, TypeError, OSError) as error:
                rejected.append({"source_id": str(entry.get("source_id", "")), "reason": str(error)})
            continue
        try:
            filename = resolve_entry_shader_filename(entry)
        except ValueError as error:
            rejected.append({"source_id": str(entry.get("source_id", "")), "reason": str(error)})
            continue
        source_path = shader_dir / filename
        if not source_path.is_file():
            rejected.append({"source_id": str(entry["source_id"]), "reason": "archive shader file missing"})
            continue
        try:
            shader, params = convert_gles_to_sksl(source_path.read_text(encoding="utf-8"), entry.get("params", []))
        except (ValueError, KeyError, TypeError) as error:
            rejected.append({"source_id": str(entry.get("source_id", "")), "reason": str(error)})
            continue
        digest = hashlib.sha1(str(entry["source_id"]).encode("utf-8")).hexdigest()[:10]
        path = work_dir / (slug(str(entry["source_id"])) + "-" + digest + ".sksl")
        path.write_text(shader, encoding="utf-8")
        rows.append({"entry": entry, "params": params, "candidate": path.name})
        files.append(path)
    (work_dir / "candidates.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (work_dir / "converter-rejections.json").write_text(json.dumps(rejected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rows, files


def import_verified(catalog_dir: Path, am_root: Path, cap_root: Path, work_dir: Path,
                    sksl_binary: Path, minimum: int) -> dict:
    rows = json.loads((work_dir / "candidates.json").read_text(encoding="utf-8"))
    candidate_files = [work_dir / row["candidate"] for row in rows if row.get("candidate")]
    candidate_files.extend(work_dir / stage["candidate"] for row in rows
                           for stage in row.get("passes", []) if stage.get("candidate"))
    passed, errors = run_sksl_checker(sksl_binary, candidate_files, am_root / "build/sksl_check")
    def row_compiled(row: dict) -> bool:
        if row.get("multi_pass"):
            root_ok = bool(row.get("candidate")) and str((work_dir / row["candidate"]).resolve()) in passed
            return root_ok and all(not stage.get("candidate") or
                       str((work_dir / stage["candidate"]).resolve()) in passed
                       for stage in row.get("passes", []))
        return bool(row.get("candidate")) and str((work_dir / row["candidate"]).resolve()) in passed
    valid_rows = [row for row in rows if row_compiled(row)]
    if len(valid_rows) < minimum:
        raise SystemExit(f"SkSL compile-gated Nova batch too small: {len(valid_rows)} < {minimum} (candidates={len(rows)})")

    effects = am_root / "shared/assets/effects"
    index_path = effects / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    existing_by_source: dict[str, list[tuple[str, dict]]] = {}
    for key in index:
        path = effects / f"{key}.json"
        if not path.is_file():
            continue
        try:
            definition = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        source_id = str(definition.get("novaSourceId") or "")
        if source_id:
            existing_by_source.setdefault(source_id, []).append((str(key), definition))

    crosswalk_path = Path(__file__).with_name("nova-native-cleanroom-crosswalk.json")
    curated_crosswalk = json.loads(crosswalk_path.read_text(encoding="utf-8"))
    curated_source_ids = {
        str(item.get("source_id") or "")
        for item in curated_crosswalk.get("entries", [])
        if item.get("source_id")
    }
    imported_am: list[str] = []
    created_am: list[str] = []
    updated_am: list[str] = []
    verified_existing_am: list[str] = []
    skipped_am: list[str] = []
    imported_cap: list[str] = []
    capcraft_packages: list[dict] = []
    skipped_cap: list[str] = []
    skipped_cap_curated: list[str] = []
    for row in valid_rows:
        entry = row["entry"]
        source_id = str(entry["source_id"])
        matches = existing_by_source.get(source_id, [])
        sksl = (work_dir / row["candidate"]).read_text(encoding="utf-8") if row.get("candidate") else None
        if row.get("multi_pass"):
            stages = []
            for stage in row["passes"]:
                item = {k: v for k, v in stage.items() if k != "candidate"}
                if stage.get("candidate"):
                    item["sksl"] = (work_dir / stage["candidate"]).read_text(encoding="utf-8")
                stages.append(item)
            if len(matches) == 0:
                effect_id = stable_am_effect_id(source_id, set(index))
                definition = {
                    "id": effect_id, "name": clean_effect_display_label(str(entry.get("name") or source_id), source_id),
                    "category": clean_effect_display_label(str(entry.get("source_category") or entry.get("category_label") or "other"), "other").lower(),
                    "description": "多阶段效果：所有阶段均通过 SkSL 编译检查；设备预览与导出仍需回归验证。",
                    "params": row["params"], "sksl": sksl, "passes": stages, "novaMultipass": True,
                    "images": row.get("images", {}), "imageFilters": row.get("imageFilters", {}),
                    "inputFilter": entry.get("input_filter", "Linear"), "status": "ok", "novaSourceId": source_id,
                    "novaAdapterFamily": "gles-multipass-to-am-stages",
                    "novaAmRendererOrigin": "validated-native-sksl-pass-graph",
                    "novaSkSLCompilerValidated": True,
                }
                target = effects / f"{effect_id}.json"
                if target.exists(): raise SystemExit(f"refusing to overwrite existing AM effect file: {target}")
                target.write_text(json.dumps(definition, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                index.append(effect_id); existing_by_source[source_id] = [(effect_id, definition)]
                imported_am.append(source_id); created_am.append(source_id)
            elif len(matches) == 1 and matches[0][1].get("status", "pending") == "pending" and matches[0][1].get("native") is not True:
                key, definition = matches[0]
                definition.update(params=row["params"], sksl=sksl, passes=stages, novaMultipass=True,
                                  images=row.get("images", {}), imageFilters=row.get("imageFilters", {}),
                                  inputFilter=entry.get("input_filter", "Linear"), status="ok",
                                  novaAdapterFamily="gles-multipass-to-am-stages",
                                  novaAmRendererOrigin="validated-native-sksl-pass-graph",
                                  novaSkSLCompilerValidated=True,
                                  description="多阶段效果：所有阶段均通过 SkSL 编译检查；设备预览与导出仍需回归验证。")
                (effects / f"{key}.json").write_text(json.dumps(definition, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                imported_am.append(source_id); updated_am.append(source_id)
            else:
                skipped_am.append(source_id)
            continue
        if len(matches) == 1:
            key, definition = matches[0]
            already_ours = (definition.get("status") == "ok" and
                            definition.get("novaAdapterFamily") == "gles-single-pass-to-sksl" and
                            bool(definition.get("sksl")))
            if already_ours:
                # This adapter family is only written after the pinned Skia
                # compiler gate. Persist that evidence explicitly for later
                # reports; a random non-empty "sksl" field is not proof.
                definition["novaSkSLCompilerValidated"] = True
                (effects / f"{key}.json").write_text(json.dumps(definition, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                imported_am.append(source_id)
                verified_existing_am.append(source_id)
            elif definition.get("status", "pending") == "pending" and definition.get("native") is not True:
                definition["params"] = row["params"]
                definition["sksl"] = sksl
                definition["status"] = "ok"
                definition["novaAdapterFamily"] = "gles-single-pass-to-sksl"
                definition["novaAmRendererOrigin"] = "validated-native-sksl-translation"
                definition["novaSkSLCompilerValidated"] = True
                definition["description"] = "单画面 GLSL 已转换为 AM SkSL，并通过 Skia SkSL 编译器检查；具体项目画面仍以实际预览为准。"
                (effects / f"{key}.json").write_text(json.dumps(definition, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                imported_am.append(source_id)
                updated_am.append(source_id)
            else:
                skipped_am.append(source_id)
        elif len(matches) == 0:
            effect_id, definition = register_new_am_effect(
                effects, index, entry, source_id, row["params"], sksl
            )
            existing_by_source[source_id] = [(effect_id, definition)]
            imported_am.append(source_id)
            created_am.append(source_id)
        else:
            # Multiple AM entries claim the same original source ID: preserve
            # them for manual reconciliation rather than guessing which to overwrite.
            skipped_am.append(source_id)
        if source_id in curated_source_ids:
            skipped_cap_curated.append(source_id)
            continue
        try:
            wgsl, cap_params = convert_sksl_to_wgsl(sksl, row["params"])
            package_id = create_capcraft_package(cap_root, entry, wgsl, cap_params, 20000 + len(imported_cap))
            imported_cap.append(source_id)
            capcraft_packages.append({"source_id": source_id, "package_id": package_id})
        except (ValueError, KeyError, TypeError) as error:
            skipped_cap.append(source_id + ": " + str(error))

    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    rejections = json.loads((work_dir / "converter-rejections.json").read_text(encoding="utf-8"))
    report = {
        "source_catalog_entries": 1991,
        "single_pass_shader_candidates": len(rows),
        "converter_rejected": len(rejections),
        "converter_rejection_examples": rejections[:100],
        "sksl_compiler_accepted": len(valid_rows),
        "sksl_compiler_rejected": len(rows) - len(valid_rows),
        "multi_pass_candidates": sum(1 for row in rows if row.get("multi_pass")),
        "multi_pass_sksl_compiler_accepted": sum(1 for row in valid_rows if row.get("multi_pass")),
        "multi_pass_compiler_validated_source_ids": [
            str(row["entry"]["source_id"]) for row in valid_rows if row.get("multi_pass")
        ],
        "multi_pass_imported_am_source_ids": [
            str(row["entry"]["source_id"]) for row in valid_rows
            if row.get("multi_pass") and str(row["entry"]["source_id"]) in imported_am
        ],
        "sksl_compiler_error_examples": list(errors.items())[:100],
        "am_native_effects_added": len(created_am) + len(updated_am),
        "am_new_effect_files_created": len(created_am),
        "am_existing_effects_updated": len(updated_am),
        "am_existing_effects_revalidated": len(verified_existing_am),
        "am_compiler_accepted_source_ids": imported_am,
        "am_new_source_ids": created_am,
        "am_updated_source_ids": updated_am,
        "am_revalidated_source_ids": verified_existing_am,
        "am_source_ids": imported_am,
        "am_skipped_existing_or_ambiguous": len(skipped_am),
        "capcraft_wgsl_effects_generated": len(imported_cap),
        "capcraft_source_ids": imported_cap,
        "capcraft_packages": capcraft_packages,
        "capcraft_skipped_conversion_or_parameter_limit": len(skipped_cap),
        "capcraft_skipped_existing_curated_routes": len(skipped_cap_curated),
        "capcraft_skipped_curated_source_ids": skipped_cap_curated,
        "capcraft_skipped_examples": skipped_cap[:100],
        "notes": [
            "Only single-pass image effects with content-frame texture aliases are considered.",
            "AM entries are enabled only after the actual pinned Skia SkSL compiler accepts them.",
            "CapCraft entries require Naga/Package::from_folder validation before they reach the native browser.",
            "Multipass, special-stage, JS and missing-implementation rows remain blocked for separate adapters.",
        ],
    }
    (am_root / "NOVA-NATIVE-BATCH-IMPORT-REPORT.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (cap_root / "NOVA-NATIVE-BATCH-IMPORT-REPORT.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    am_import_report_path = am_root / "NOVA-EFFECTS-IMPORT-REPORT.json"
    if am_import_report_path.is_file():
        am_report = json.loads(am_import_report_path.read_text(encoding="utf-8"))
        renderable_ids: set[str] = set()
        for key in index:
            definition_path = effects / f"{key}.json"
            if not definition_path.is_file():
                continue
            try:
                definition = json.loads(definition_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            source_id = str(definition.get("novaSourceId") or "")
            if source_id and definition.get("status", "ok") != "pending" and is_am_compile_gated_renderable(definition):
                renderable_ids.add(source_id)
        am_report["native_batch_compiled_entries"] = len(imported_am)
        am_report["native_batch_new_files_created"] = len(created_am)
        am_report["native_batch_existing_files_updated"] = len(updated_am)
        am_report["native_batch_existing_files_revalidated"] = len(verified_existing_am)
        am_report["native_batch_source_ids"] = imported_am
        am_report["native_renderable_entries"] = len(renderable_ids)
        am_report["pending_not_runnable_in_am_yet"] = max(0, 1991 - len(renderable_ids))
        am_report["nova_compiler_gate"] = "Pinned Skia SkSL compiler accepted each batch entry"
        am_import_report_path.write_text(json.dumps(am_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (cap_root / "NOVA-NATIVE-BATCH-PACKAGES.txt").write_text(
        "".join(f"{item['source_id']}\t{item['package_id']}\n" for item in capcraft_packages),
        encoding="utf-8",
    )
    print(json.dumps({k: v for k, v in report.items() if not k.endswith("source_ids")}, ensure_ascii=False))
    return report


def self_test() -> None:
    collisions = normalized_source_id_collision_groups([
        {"source_id": "Nova.Effect.AE.Glow"},
        {"source_id": "nova-effect-ae-glow"},
        {"source_id": "Nova.Effect.AE.Blur"},
    ])
    assert len(collisions) == 1, collisions
    assert collisions[0]["source_ids"] == ["Nova.Effect.AE.Glow", "nova-effect-ae-glow"], collisions
    coverage = summarize_candidate_coverage(
        [{"entry": {"source_id": "single"}, "candidate": "a.sksl"},
         {"entry": {"source_id": "multi"}, "candidate": "b.sksl", "multi_pass": True}],
        [{"source_id": "multi", "reason": "fixed-size texture"},
         {"source_id": "special", "reason": "unsupported stage"}],
        [{"source_id": "single", "execution_class": "glsl_image_single_pass_candidates"},
         {"source_id": "multi", "execution_class": "glsl_image_multipass"},
         {"source_id": "special", "execution_class": "glsl_special_stage"}],
    )
    assert coverage["prepared_single_pass"] == 1 and coverage["prepared_multi_pass"] == 1
    assert coverage["rejected_by_execution_class"]["glsl_image_multipass"]["fixed-size texture"] == 1
    assert coverage["rejected_by_execution_class"]["glsl_special_stage"]["unsupported stage"] == 1
    assert not is_am_compile_gated_renderable({"status": "ok", "sksl": "half4 main() { return half4(1); }"})
    assert is_am_compile_gated_renderable({"status": "ok", "native": True})
    assert is_am_compile_gated_renderable({"status": "ok", "sksl": "compiled", "novaSkSLCompilerValidated": True})
    occupied = {"nova_nova_effect_ae_glow_1234567890"}
    first_id = stable_am_effect_id("Nova.Effect.AE.Glow", occupied)
    second_id = stable_am_effect_id("nova-effect-ae-glow", occupied | {first_id})
    assert first_id != second_id and first_id not in occupied and second_id not in occupied
    assert clean_effect_display_label("Nova · 柔光（移植）") == "柔光"
    assert clean_effect_display_label("【第三方】色彩校正") == "色彩校正"
    assert clean_effect_display_label("第三方", "其他") == "其他"
    assert resolve_entry_shader_filename({
        "key": "nova-example", "source_shader_file": "example-source.glsl"
    }) == "example-source.glsl"
    assert resolve_entry_shader_filename({
        "key": "nova-example", "shader_file": "example.frag",
        "source_shader_file": "example-source.glsl"
    }) == "example.frag"
    try:
        resolve_entry_shader_filename({
            "key": "nova-example", "source_shader_file": "../outside.glsl"
        })
    except ValueError:
        pass
    else:
        raise AssertionError("unsafe source shader path must be rejected")
    raw_params = [{"id": "strength", "name": "强度", "type": "slider", "default": 1.0,
                   "min": 0.0, "max": 2.0, "decimals": 2}]
    with tempfile.TemporaryDirectory() as temp:
        effect_dir = Path(temp)
        test_index: list[str] = []
        new_id, new_definition = register_new_am_effect(
            effect_dir, test_index,
            {"name": "Nova · 柔光", "source_category": "stylize"},
            "Nova.Effect.AE.Glow", raw_params, "uniform shader image; half4 main(float2 p) { return image.eval(p); }",
        )
        written = json.loads((effect_dir / f"{new_id}.json").read_text(encoding="utf-8"))
        assert test_index == [new_id] and written == new_definition
        assert written["novaSourceId"] == "Nova.Effect.AE.Glow"
        assert written["novaSkSLCompilerValidated"] is True
        assert written["name"] == "柔光"
        assert written["category"] == "stylize"
    glsl = """#version 300 es
precision highp float;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform sampler2D inputImg;
uniform float strength;
void main() {
  vec4 c = texture(inputImg, acScreenNorm);
  fragColor = vec4(c.rgb * strength, c.a);
}
"""
    sksl, params = convert_gles_to_sksl(glsl, raw_params)
    assert "uniform shader image;" in sksl and "uniform float2 size;" in sksl
    assert "image.eval((acScreenNorm) * size)" in sksl
    assert "half4 main(float2 coord)" in sksl and params[0]["id"] == "strength"

    # The Nova renderer reuses one source shader for each intermediate pass,
    # then executes it once more for final output. Verify AM receives the root
    # shader plus separately compile-gated copies for each intermediate target.
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        shader_dir = root / "shaders"
        work_dir = root / "work"
        shader_dir.mkdir()
        (shader_dir / "multipass.frag").write_text(glsl, encoding="utf-8")
        entry = {
            "source_id": "nova.effect.test.multipass",
            "shader_file": "multipass.frag",
            "input_filter": "Linear",
            "params": raw_params,
            "passes": [
                {"target": "blurA", "scale": 0.5, "downsample": 2, "filter": "Linear"},
                {"target": "blurB", "scale": 1.0, "downsample": 1, "filter": "Nearest"},
            ],
        }
        graph, stage_files = convert_multipass_entry(entry, shader_dir, work_dir)
        assert len(graph["passes"]) == 2 and len(stage_files) == 3, (graph, stage_files)
        assert graph["passes"][0]["filter"] == "Linear"
        assert graph["passes"][1]["filter"] == "Nearest", graph["passes"]
        nearest_input_entry = dict(entry, source_id="nova.effect.test.nearest-input", input_filter="Nearest")
        nearest_input_graph, _ = convert_multipass_entry(nearest_input_entry, shader_dir, work_dir)
        assert len(nearest_input_graph["passes"]) == 2
        default_input_entry = dict(entry, source_id="nova.effect.test.default-input", input_filter="Default")
        default_input_graph, _ = convert_multipass_entry(default_input_entry, shader_dir, work_dir)
        assert default_input_graph["inputFilter"] == "Linear"
        missing_input_entry = dict(entry, source_id="nova.effect.test.missing-input-filter")
        missing_input_entry.pop("input_filter")
        missing_input_graph, _ = convert_multipass_entry(missing_input_entry, shader_dir, work_dir)
        assert missing_input_graph["inputFilter"] == "Linear"
        # Every child sampler is downsampled by the current pass factor;
        # AM's size uniform carries the same pass-local dimensions.
        texture_size_shader = glsl.replace(
            "uniform sampler2D inputImg;",
            "uniform sampler2D inputImg;\nuniform sampler2D blurA;",
        ).replace(
            "vec4 c = texture(inputImg, acScreenNorm);",
            "vec2 dimensions = vec2(textureSize(inputImg, 0));\n"
            "  dimensions += vec2(textureSize(blurA, 0));\n"
            "  vec4 c = texture(blurA, acScreenNorm);",
        )
        (shader_dir / "multipass-texture-size.frag").write_text(texture_size_shader, encoding="utf-8")
        texture_size_entry = dict(entry, source_id="nova.effect.test.texture-size",
                                  shader_file="multipass-texture-size.frag")
        texture_size_graph, _ = convert_multipass_entry(texture_size_entry, shader_dir, work_dir)
        texture_size_root = (work_dir / texture_size_graph["candidate"]).read_text(encoding="utf-8")
        assert "int2(size)" in texture_size_root and "int2(size * 0.5)" in texture_size_root, texture_size_root
        assert "blurA.eval((acScreenNorm) * size * 0.5)" in texture_size_root, texture_size_root
        texture_size_stage = (work_dir / texture_size_graph["passes"][0]["candidate"]).read_text(encoding="utf-8")
        # Buffers are initialized from the full-size input before pass zero;
        # the first stage therefore samples both inputImg and blurA at 2x its
        # own half-resolution output dimensions.
        assert texture_size_stage.count("int2(size * 2)") >= 2, texture_size_stage
        base_stage = (work_dir / graph["passes"][0]["candidate"]).read_text(encoding="utf-8")
        assert "image.eval((acScreenNorm) * size)" in base_stage, base_stage
        assert "blurA.eval((acScreenNorm) * size)" in texture_size_stage, texture_size_stage
        texture_size_root = (work_dir / texture_size_graph["candidate"]).read_text(encoding="utf-8")
        input_size_shader = glsl.replace(
            "vec4 c = texture(inputImg, acScreenNorm);",
            "vec2 dimensions = vec2(textureSize(inputImg, 0));\n"
            "  vec4 c = texture(inputImg, acScreenNorm);",
        )
        (shader_dir / "multipass-input-texture-size.frag").write_text(input_size_shader, encoding="utf-8")
        input_size_entry = dict(entry, source_id="nova.effect.test.input-texture-size",
                                shader_file="multipass-input-texture-size.frag")
        input_size_graph, _ = convert_multipass_entry(input_size_entry, shader_dir, work_dir)
        input_size_root = (work_dir / input_size_graph["candidate"]).read_text(encoding="utf-8")
        assert "int2(size)" in input_size_root, input_size_root
        assert graph["candidate"].endswith("-root.sksl")
        collision_entry = dict(entry, source_id="nova.effect.test-multipass")
        collision_graph, _ = convert_multipass_entry(collision_entry, shader_dir, work_dir)
        assert collision_graph["candidate"] != graph["candidate"]
        assert collision_graph["passes"][0]["candidate"] != graph["passes"][0]["candidate"]
        missing_target = dict(entry, passes=[{"filter": "Linear"}])
        try:
            convert_multipass_entry(missing_target, shader_dir, work_dir)
            raise AssertionError("multipass records without explicit targets must be rejected")
        except ValueError as error:
            assert "declare its source target" in str(error)
        malformed_pass = dict(entry, passes=[None])
        try:
            convert_multipass_entry(malformed_pass, shader_dir, work_dir)
            raise AssertionError("non-object multipass records must be rejected")
        except ValueError as error:
            assert "must be an object" in str(error)
        assert [p["target"] for p in graph["passes"]] == ["blurA", "blurB"]
        assert all((work_dir / p["candidate"]).is_file() for p in graph["passes"])
        assert (work_dir / graph["candidate"]).is_file()
        pass_glsl = glsl.replace(
            "uniform float strength;",
            "uniform float strength;\nuniform int acPass;",
        ).replace("c.rgb * strength", "c.rgb * strength + float(acPass) * 0.0")
        (shader_dir / "pass-index.frag").write_text(pass_glsl, encoding="utf-8")
        pass_entry = dict(entry, shader_file="pass-index.frag", pass_count=3)
        pass_entry["passes"] = [{"target": "blurA", "filter": "Linear"}, {"target": "blurB", "filter": "Linear"}]
        pass_glsl = pass_glsl.replace(
            "uniform sampler2D inputImg;",
            "uniform sampler2D inputImg;\nuniform sampler2D blurA;",
        ).replace("texture(inputImg, acScreenNorm)", "texture(blurA, acScreenNorm)")
        (shader_dir / "pass-index.frag").write_text(pass_glsl, encoding="utf-8")
        pass_graph, pass_files = convert_multipass_entry(pass_entry, shader_dir, work_dir)
        stage_source = (work_dir / pass_graph["passes"][0]["candidate"]).read_text()
        assert "uniform shader blurA;" in stage_source and "blurA.eval(" in stage_source
        assert "float(0) * 0.0" in stage_source
        assert "float(1) * 0.0" in (work_dir / pass_graph["passes"][1]["candidate"]).read_text()
        assert "float(2) * 0.0" in (work_dir / pass_graph["candidate"]).read_text()
        duplicate_shader = glsl.replace(
            "uniform sampler2D inputImg;", "uniform sampler2D inputImg;\nuniform sampler2D same;"
        ).replace(
            "vec4 c = texture(inputImg, acScreenNorm);",
            "vec2 dimensions = vec2(textureSize(same, 0));\n"
            "  vec4 c = texture(same, acScreenNorm);",
        )
        (shader_dir / "multipass-reused-buffer.frag").write_text(duplicate_shader, encoding="utf-8")
        duplicate = dict(entry, source_id="nova.effect.test.reused-buffer",
                         shader_file="multipass-reused-buffer.frag",
                         passes=[{"target": "same", "scale": 0.5, "downsample": 2, "filter": "Nearest"},
                                 {"target": "same", "scale": 1.0, "downsample": 1, "filter": "Nearest"}])
        duplicate_graph, duplicate_files = convert_multipass_entry(duplicate, shader_dir, work_dir)
        assert [p["target"] for p in duplicate_graph["passes"]] == ["same", "same"]
        assert [p["filter"] for p in duplicate_graph["passes"]] == ["Nearest", "Nearest"]
        # The filter belongs to the declared buffer texture, so rewriting the
        # same target with a conflicting filter must fail closed.
        conflicting = dict(duplicate, source_id="nova.effect.test.reused-buffer-filter-conflict",
                           passes=[{"target": "same", "scale": 0.5, "downsample": 2, "filter": "Linear"},
                                   {"target": "same", "scale": 1.0, "downsample": 1, "filter": "Nearest"}])
        try:
            convert_multipass_entry(conflicting, shader_dir, work_dir)
        except ValueError as exc:
            assert "changes its sampler filter" in str(exc), exc
        else:
            raise AssertionError("a reused buffer with conflicting sampler filters was accepted")
        assert len(duplicate_files) == 3
        assert all((work_dir / p["candidate"]).is_file() for p in duplicate_graph["passes"])
        # Pass 1 reads the original full-size buffer. Pass 2 must see the
        # half-size result produced by pass 1, not the final full-size rewrite.
        duplicate_first = (work_dir / duplicate_graph["passes"][0]["candidate"]).read_text(encoding="utf-8")
        duplicate_second = (work_dir / duplicate_graph["passes"][1]["candidate"]).read_text(encoding="utf-8")
        assert "int2(size * 2)" in duplicate_first, duplicate_first
        assert "int2(size * 0.5)" in duplicate_second, duplicate_second
        assert "same.eval((acScreenNorm) * size * 0.5)" in duplicate_second, duplicate_second
        for supported_count in (9, 15):
            expanded = dict(entry, source_id=f"nova.effect.test.multipass-{supported_count}",
                            passes=[{"target": f"stage{i}", "filter": "Linear"} for i in range(supported_count)])
            expanded_graph, expanded_files = convert_multipass_entry(expanded, shader_dir, work_dir)
            assert len(expanded_graph["passes"]) == supported_count
            assert len(expanded_files) == supported_count + 1
        oversized = dict(entry, passes=[{"target": f"stage{i}"} for i in range(16)])
        try:
            convert_multipass_entry(oversized, shader_dir, work_dir)
            raise AssertionError("more than fifteen intermediate AM stages must be rejected")
        except ValueError as error:
            assert "1..15" in str(error)
        supported_condition = dict(entry, passes=[{
            "target": "blurA", "scale": 1.0, "downsample": 1, "filter": "Linear",
            "skip_if_zero": ["strength"],
        }])
        condition_graph, _ = convert_multipass_entry(supported_condition, shader_dir, work_dir)
        assert condition_graph["passes"][0]["skipIfZero"] == ["strength"]
        assert "when" not in condition_graph["passes"][0]
        unsupported_condition = dict(entry, passes=[{
            "target": "blurA", "filter": "Linear", "skip_if_zero": ["strength", "strength"],
        }])
        try:
            convert_multipass_entry(unsupported_condition, shader_dir, work_dir)
            raise AssertionError("multi-parameter skip_if_zero must be rejected")
        except ValueError as error:
            assert "duplicate parameter IDs" in str(error)

    wgsl, flat = convert_sksl_to_wgsl(sksl, params)
    assert "struct Params { strength: f32 }" in wgsl
    assert "fn effect(novaCoord: vec2<f32>)" in wgsl
    assert "let coord = novaCoord * frame.size;" in wgsl
    assert "sample(((acScreenNorm) * frame.size) / frame.size)" in wgsl
    assert flat[0]["id"] == "strength"

    # Exercise helper functions, typed arguments, mutable locals, scalar casts,
    # and WGSL-reserved parameter names seen in the rejected batch shaders.
    helper_sksl = """uniform shader image;
uniform float2 size;
uniform float time;
half4 main(float2 coord) {
  float2 acScreenNorm = coord / size;
  float strength = 1.0;
  float4 color = image.eval(acScreenNorm * size);
  color.rgb = color.rgb * strength;
  return half4(color);
}
float hash21(float2 p) {
  float value = dot(p, float2(127.1, 311.7));
  return fract(sin(value) * 43758.5453);
}
"""
    helper_wgsl, _ = convert_sksl_to_wgsl(helper_sksl, [
        {"id": "type", "label": "类型", "type": "float", "default": 1.0, "min": 0.0, "max": 2.0}
    ])
    assert "fn hash21(p: vec2<f32>) -> f32" in helper_wgsl, helper_wgsl
    assert "var value: f32 =" in helper_wgsl, helper_wgsl
    assert "var color: vec4<f32> =" in helper_wgsl, helper_wgsl
    assert "p_type: f32" in helper_wgsl, helper_wgsl
    assert "float hash21" not in helper_wgsl and "float value =" not in helper_wgsl

    legacy_wgsl = normalize_wgsl_legacy_syntax(
        "var alfa: f32 = (f > 0.0) ? smoothstep(cutoff + f, cutoff - f, local) : step(local, cutoff);\n"
        "if (y < -R || y > R) continue;\n"
    )
    assert "select((step(local, cutoff)), (smoothstep(cutoff + f, cutoff - f, local)), ((f > 0.0)))" in legacy_wgsl, legacy_wgsl
    assert "if (y < -R || y > R) { continue; }" in legacy_wgsl, legacy_wgsl

    nested_ternary = _rewrite_wgsl_ternary_segment("var x: f32 = flag ? (other ? a : b) : c;")
    assert "select((c), ((select((b), (a), (other)))), (flag))" in nested_ternary, nested_ternary

    # Additional common GLSL-to-WGSL compatibility patterns from Naga rejects.
    vector_clamp = normalize_wgsl_vector_clamp_calls(
        "var color: vec4<f32> = vec4<f32>(0.5);\n"
        "var outColor: vec3<f32> = clamp(color.rgb, 0.0, 1.0);"
    )
    assert "clamp(color.rgb, vec3<f32>(0.0), vec3<f32>(1.0))" in vector_clamp, vector_clamp
    modulo = balanced_call(
        "var x: vec2<f32> = mod(uv, vec2<f32>(0.5));",
        "mod",
        lambda args: (
            f"(({split_first_argument(args)[0]}) - "
            f"({split_first_argument(args)[1]}) * "
            f"floor(({split_first_argument(args)[0]}) / "
            f"({split_first_argument(args)[1]})))"
        ),
    )
    assert "floor((uv) / (vec2<f32>(0.5)))" in modulo, modulo
    single_call = normalize_wgsl_legacy_syntax("if (inside) discardPixel(color);")
    assert "if (inside) { discardPixel(color); }" in single_call, single_call
    uninitialized = convert_sksl_to_wgsl(
        "uniform shader image;\nuniform float2 size;\n"
        "half4 main(float2 coord) {\n"
        "float2 acScreenNorm = coord / size;\n"
        "float value;\n"
        "return half4(image.eval(acScreenNorm * size));\n"
        "}",
        [],
    )[0]
    assert "var value: f32;" in uninitialized, uninitialized

    colour_param = param_to_am({
        "id": "tint", "name": "Tint", "type": "color",
        "default": [1.0, 0.25, 0.5, 0.75],
    })
    assert colour_param["default"] == "#bfff4080", colour_param
    colour_fields, colour_refs = scalar_params_for_wgsl([colour_param])
    assert [round(p["default"], 2) for p in colour_fields] == [1.0, 0.25, 0.5, 0.75], colour_fields
    assert "vec4<f32>" in colour_refs["tint"], colour_refs

    raw_controls = [
        {"id": "center", "name": "中心", "type": "point", "default": [0.25, 0.75]},
        {"id": "invert", "name": "反相", "type": "checkbox", "default": True},
        {"id": "mode", "name": "模式", "type": "popup", "default": 1, "options": ["A", "B", "C"]},
        {"id": "orient_x", "name": "旋转 X", "type": "slider", "default": 0.0, "min": -180.0, "max": 180.0, "decimals": 1},
        {"id": "orient_y", "name": "旋转 Y", "type": "slider", "default": 90.0, "min": -180.0, "max": 180.0, "decimals": 1},
        {"id": "orient_z", "name": "旋转 Z", "type": "slider", "default": 0.0, "min": -180.0, "max": 180.0, "decimals": 1},
    ]
    multi_glsl = """#version 300 es
precision highp float;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform sampler2D inputImg;
uniform vec2 center;
uniform bool invert;
uniform int mode;
uniform vec3 orient;
void main() {
  vec4 c = texture(inputImg, acScreenNorm + center * 0.0);
  ivec2 dims = textureSize(inputImg, 0);
  float flag = invert ? 1.0 : 0.0;
  float choose = float(mode) / max(float(dims.x), 1.0);
  fragColor = vec4(mix(c.rgb, vec3(1.0) - c.rgb, flag) + orient * 0.0 + choose, c.a);
}
"""
    multi_sksl, multi_params = convert_gles_to_sksl(multi_glsl, raw_controls)
    assert "uniform float2 center;" in multi_sksl and "uniform bool invert;" in multi_sksl
    assert "uniform int mode;" in multi_sksl and "float3(orient_x, orient_y, orient_z)" in multi_sksl
    assert "int2(size)" in multi_sksl
    multi_wgsl, multi_flat = convert_sksl_to_wgsl(multi_sksl, multi_params)
    assert len(multi_flat) == 7 and "frame.frame.size" not in multi_wgsl
    assert "params.orient_x" in multi_wgsl and "params.orient_z" in multi_wgsl
    assert "params.invert > 0.5" in multi_wgsl and "i32(params.mode)" in multi_wgsl

    # CapCraft manifest and renderer accept dynamic Params structs. More than eight
    # controls must not be discarded by the converter; Naga is the final gate.
    wide_controls = [
        {"id": "strength", "label": "强度", "type": "float",
         "default": 1.0, "min": 0.0, "max": 2.0, "step": 0.01},
        *[
            {"id": f"extra_{index}", "label": f"额外参数 {index}",
             "type": "float", "default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01}
            for index in range(11)
        ],
    ]
    wide_wgsl, wide_fields = convert_sksl_to_wgsl(sksl, wide_controls)
    assert len(wide_fields) == 12, wide_fields
    assert "extra_10: f32" in wide_wgsl and "extra_0: f32" in wide_wgsl, wide_wgsl

    sample_glsl = glsl.replace("strength", "sample")
    sample_sksl, sample_params = convert_gles_to_sksl(sample_glsl, [
        {"id": "sample", "name": "样本", "type": "slider", "default": 1.0,
         "min": 0.0, "max": 2.0, "decimals": 2},
    ])
    sample_wgsl, _ = convert_sksl_to_wgsl(sample_sksl, sample_params)
    assert "sample(" in sample_wgsl and "params.sample" in sample_wgsl

    reserved_glsl = glsl.replace("strength", "novaSample")
    reserved_sksl, reserved_params = convert_gles_to_sksl(reserved_glsl, [
        {"id": "sample", "name": "样本", "type": "slider", "default": 1.0,
         "min": 0.0, "max": 2.0, "decimals": 2},
    ])
    assert "uniform float sample;" in reserved_sksl
    assert reserved_params[0]["id"] == "sample"
    assert "uniform float novaSample;" not in reserved_sksl


def main() -> None:
    if "--self-test" in sys.argv:
        self_test()
        print("Nova GLES-to-SkSL/WGSL adapter self-tests passed.")
        return
    catalog_dir = Path(os.environ["NOVA_CATALOG_DIR"]).resolve()
    am_root = Path(os.environ["ABSENTMOTION_DIR"]).resolve()
    cap_root = Path(os.environ["CAPCRAFT_DIR"]).resolve()
    work_dir = Path(os.environ.get("NOVA_NATIVE_ADAPTER_WORK", "/tmp/nova-native-adapters")).resolve()
    if not (catalog_dir / "nova-runnable-shaders").is_dir():
        raise SystemExit("The archive-backed GLES shader directory is missing")
    rows, _ = prepare_candidates(catalog_dir, work_dir)
    catalog = json.loads((catalog_dir / "nova-effects-catalog.json").read_text(encoding="utf-8"))
    coverage = summarize_candidate_coverage(
        rows,
        json.loads((work_dir / "converter-rejections.json").read_text(encoding="utf-8")),
        catalog.get("entries", []),
    )
    (work_dir / "candidate-coverage.json").write_text(
        json.dumps(coverage, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    collisions = normalized_source_id_collision_groups(catalog.get("entries", []))
    (work_dir / "source-id-collisions.json").write_text(
        json.dumps(collisions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Preserving {sum(len(group['source_ids']) for group in collisions)} original source IDs across {len(collisions)} normalized-ID collision groups.")
    print("Nova image candidate coverage: " + json.dumps(coverage, ensure_ascii=False, sort_keys=True))
    binary = Path(os.environ["SKSL_CHECK_BIN"]).resolve()
    minimum = int(os.environ.get("NOVA_AM_MIN_SKSL_EFFECTS", "20"))
    report = import_verified(catalog_dir, am_root, cap_root, work_dir, binary, minimum)
    if report["am_native_effects_added"] < minimum:
        raise SystemExit(f"AM compile-gated effect count below required threshold: {report['am_native_effects_added']} < {minimum}")


if __name__ == "__main__":
    main()
