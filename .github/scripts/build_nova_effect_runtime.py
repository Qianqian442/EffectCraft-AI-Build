#!/usr/bin/env python3
"""Build the shared Nova catalogue and the explicitly allowlisted Android GLES runtime batch.

Only source IDs with a reviewed parameter/texture contract are emitted as native
runnable definitions. Every other row remains discoverable metadata and blocked
from application; JavaScript, multipass and special-stage effects need adapters.
"""
from __future__ import annotations

import json
import math
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

KNOWN_PARAM_TAGS = {
    "slider", "spinner", "selector", "switch", "point", "color",
    "xyz", "orient", "float", "hue-disc",
}
CATEGORY_ZH = {
    "stylize": "风格化", "procedural": "程序化", "key": "抠像与键控",
    "color": "颜色校正", "generate": "生成", "generative": "生成",
    "blur": "模糊与锐化", "distort": "扭曲与变形", "distortion": "失真",
    "warp": "变形", "transition": "转场", "matte": "遮罩",
    "3d": "三维", "text": "文字", "noise": "噪点与颗粒",
    "motion": "运动", "lighting": "光照", "light": "光照",
    "expressao": "表达式控制", "time": "时间", "utility": "工具",
    "opacity": "不透明度", "repeat": "重复", "custom": "自定义",
    "looks": "调色风格", "drawing": "绘画与边缘", "video": "视频",
    "capcut": "剪映兼容", "nodevideo": "NodeVideo兼容", "cc": "CC效果",
    "transform": "变换", "other": "其他效果",
}
# Source IDs with an explicitly reviewed single-texture / single-pass GLES contract.
# IDs and control types are pinned so archive changes cannot silently change uniform bindings.
RUNNABLE_PARAM_CONTRACTS = {
    "nova.effect.ae.alphafrommax": (
        "slider:preserveRGB", "slider:invertColors",
    ),
    "nova.effect.ae.alphaadd": (),
    "nova.effect.ae.alphalevels": (
        "slider:inputBlack", "slider:inputWhite", "slider:gamma",
        "slider:outputBlack", "slider:outputWhite",
    ),
    "nova.effect.ae.exposure": (
        "slider:exposureStops", "slider:offset", "slider:gammaCorr",
    ),
    "nova.effect.ae.extract": (
        "slider:channel", "slider:blackPoint", "slider:whitePoint",
        "slider:blackSoftness", "slider:whiteSoftness", "slider:invert",
    ),
    "nova.effect.ae.posterize": ("slider:level",),
    "nova.effect.ae.emboss": (
        "slider:direction", "slider:relief", "slider:contrast",
        "slider:blendWithOriginal",
    ),
    "nova.effect.ae.noisealpha": (
        "slider:noiseType", "slider:amount", "slider:randomSeed",
    ),
    "nova.effect.ae.noisehls": (
        "slider:noiseHue", "slider:noiseLightness", "slider:noiseSaturation",
        "slider:grainSize", "slider:noisePhase",
    ),
    "nova.effect.ae.mosaic": (
        "slider:horizontalBlocks", "slider:verticalBlocks", "slider:sharpColors",
    ),
    "nova.effect.ae.colorbalancehls": (
        "slider:hue", "slider:lightness", "slider:saturation",
    ),
    "nova.effect.ae.brightnesscontrast": (
        "slider:brightness", "slider:contrast", "slider:legacy",
    ),
    "nova.effect.aeblackandwhite": (
        "slider:reds", "slider:yellows", "slider:greens", "slider:cyans",
        "slider:blues", "slider:magentas", "switch:tint", "color:tintColor",
    ),
}
RUNNABLE_SOURCE_IDS = frozenset(RUNNABLE_PARAM_CONTRACTS)


GLSL_RESERVED_IDENTIFIERS = frozenset({
    "attribute", "const", "uniform", "varying", "buffer", "shared",
    "coherent", "volatile", "restrict", "readonly", "writeonly",
    "atomic_uint", "layout", "centroid", "flat", "smooth",
    "noperspective", "patch", "sample", "break", "continue", "do",
    "for", "while", "switch", "case", "default", "if", "else",
    "subroutine", "in", "out", "inout", "float", "double", "int",
    "void", "bool", "true", "false", "invariant", "precise", "length", "active",
})


def glsl_uniform_name(identifier: str) -> str:
    return f"acParam_{identifier}" if identifier in GLSL_RESERVED_IDENTIFIERS else identifier


def rename_glsl_identifiers(source: str, aliases: dict[str, str]) -> str:
    for original, replacement in sorted(aliases.items(), key=lambda item: -len(item[0])):
        if original != replacement:
            # A parameter may share a spelling with a GLSL builtin function
            # (for example the uniform "length"). Alias value references and
            # declarations, but leave function-call tokens such as length(vec2).
            pattern = rf"\b{re.escape(original)}\b(?!\s*\()"
            source = re.sub(pattern, replacement, source)
    return source

def has_compatible_source_uniform_declarations(xml_root: ET.Element | None, shader_source: str) -> bool:
    """Accept only source uniforms that exactly mirror the XML/host bindings we generate."""
    lines = re.findall(r"(?m)^[ \t]*uniform\b[^\n]*$", shader_source)
    if not lines:
        return True
    expected = {"acScreenNorm": "vec2"}
    params_node = xml_root.find("params") if xml_root is not None else None
    for node in list(params_node) if params_node is not None else []:
        tag = node.tag.lower()
        ident = node.get("id", "")
        if tag == "texture":
            expected[ident] = "sampler2D"
        elif tag in GLSL_CONTROL_UNIFORMS:
            expected[ident] = GLSL_CONTROL_UNIFORMS[tag][0]
    expected.update({name: value[0] for name, value in GLSL_HOST_UNIFORMS.items()})
    seen: set[str] = set()
    for line in lines:
        match = re.fullmatch(
            r"\s*uniform\s+([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z_][A-Za-z0-9_]*)\s*;\s*(?://.*)?",
            line,
        )
        if not match:
            return False
        glsl_type, ident = match.groups()
        if ident in seen or expected.get(ident) != glsl_type:
            return False
        seen.add(ident)
    return True


def strip_compatible_source_uniform_declarations(shader_source: str) -> str:
    """Remove declarations already regenerated from the reviewed XML/host contract."""
    return re.sub(r"(?m)^[ \t]*uniform\b[^\n]*(?:\n|$)", "", shader_source)

def _mask_glsl_comments(source: str) -> str:
    """Replace comments with spaces while preserving offsets for safe source rewrites."""
    return re.sub(r"//[^\n]*|/\*.*?\*/", lambda m: " " * len(m.group(0)), source, flags=re.DOTALL)


def normalize_legacy_glsl_reserved_identifiers(shader_source: str) -> str:
    """Rename legacy user identifiers that are reserved by GLES 3.0."""
    code = _mask_glsl_comments(shader_source)
    replacements = {"sample": "sampleColor", "active": "activeValue"}
    matches = []
    for original, renamed in replacements.items():
        matches.extend(
            (match.start(), match.end(), renamed)
            for match in re.finditer(rf"\b{re.escape(original)}\b", code)
        )
    normalized = shader_source
    for match_start, match_end, renamed in sorted(matches, reverse=True):
        normalized = normalized[:match_start] + renamed + normalized[match_end:]
    return normalized


def _split_glsl_call_arguments(source: str) -> list[str]:
    arguments: list[str] = []
    start = 0
    depth = 0
    for index, char in enumerate(source):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == "," and depth == 0:
            arguments.append(source[start:index].strip())
            start = index + 1
    arguments.append(source[start:].strip())
    return arguments


def normalize_legacy_texture2dcv(xml_root: ET.Element | None, shader_source: str) -> str | None:
    """Translate legacy Alight sampler wrappers only when their sampler bindings are declared."""
    code = _mask_glsl_comments(shader_source)
    calls = list(re.finditer(r"\btexture2DCv\s*\(", code))
    if not calls:
        return shader_source
    params_node = xml_root.find("params") if xml_root is not None else None
    declared = {
        node.get("id", "")
        for node in list(params_node) if params_node is not None
        if node.tag.lower() == "texture"
    }
    declared.update(re.findall(
        r"\b(?:uniform\s+)?(?:lowp\s+|mediump\s+|highp\s+)?sampler2D\s+([A-Za-z_][A-Za-z0-9_]*)\b",
        code,
    ))
    rewrites: list[tuple[int, int, str]] = []
    for call in calls:
        open_paren = code.find("(", call.start(), call.end())
        depth = 1
        close_paren = open_paren + 1
        while close_paren < len(code) and depth:
            if code[close_paren] == "(":
                depth += 1
            elif code[close_paren] == ")":
                depth -= 1
            close_paren += 1
        if depth != 0:
            return None
        args = _split_glsl_call_arguments(code[open_paren + 1:close_paren - 1])
        if len(args) != 2:
            return None
        sampler_match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)(?:\.texture)?", args[0])
        if not sampler_match:
            return None
        sampler = sampler_match.group(1)
        if sampler not in declared:
            return None
        rewrites.append((call.start(), close_paren, f"texture({sampler}, {args[1]})"))
    normalized = shader_source
    for start, end, replacement in reversed(rewrites):
        normalized = normalized[:start] + replacement + normalized[end:]
    if re.search(r"\btexture2DCv\s*\(|\b[A-Za-z_][A-Za-z0-9_]*\.texture\b", _mask_glsl_comments(normalized)):
        return None
    return normalized



def normalize_gles_shader_source(shader_source: str) -> str | None:
    """Translate a small, semantics-preserving legacy sampler/output dialect to GLES 3."""
    normalized = re.sub(
        r"\btexture2DCv\s*\(\s*([A-Za-z_]\w*)\.texture\s*,",
        r"texture(\1,",
        shader_source,
    )
    if "texture2DCv" in normalized or re.search(r"\b[A-Za-z_]\w*\.texture\b", normalized):
        return None
    normalized = re.sub(
        r"\bgetTexSize\s*\(\s*([A-Za-z_]\w*)\.size\s*\)",
        r"vec2(textureSize(\1, 0))",
        normalized,
    )
    if "getTexSize" in normalized or re.search(r"\b[A-Za-z_]\w*\.size\b", normalized):
        return None
    normalized = re.sub(r"\btexture2D\s*\(", "texture(", normalized)
    normalized = re.sub(r"\bgl_FragColor\b", "fragColor", normalized)
    # C-style unused-value casts are not valid GLSL expressions. Removing the
    # standalone `(void)identifier;` statement is semantics-preserving.
    normalized = re.sub(r"(?<![A-Za-z0-9_])\(\s*void\s*\)\s*[A-Za-z_]\w*\s*;", "", normalized)
    # GLSL ES 3.00 reserves inverse as a built-in; rename only when the source
    # declares its own inverse function so its calls keep targeting that helper.
    if re.search(r"\b(?:mat[234]|float|vec[234])\s+inverse\s*\(", normalized):
        normalized = re.sub(r"\binverse\b", "inverseMatrix", normalized)
    # A legacy varying may be a fragment-local writable global or a true
    # vertex-to-fragment input. Strip the qualifier only when this shader writes
    # the declared identifier; leave read-only varyings for the interface gate.
    varying_pattern = re.compile(
        r"(?m)^(?P<indent>\s*)varying(?P<space>\s+)"
        r"(?P<type>mat[234]|vec[234]|float|int|bool)\s+"
        r"(?P<name>[A-Za-z_]\w*)\s*;"
    )

    def normalize_varying(match: re.Match[str]) -> str:
        identifier = match.group("name")
        assignment = re.search(
            rf"\b{re.escape(identifier)}\s*(?:=(?!=)|\+=|-=|\*=|/=|\+\+|--)",
            normalized[match.end():],
        )
        if assignment is None:
            return match.group(0)
        return f"{match.group('indent')}{match.group('type')} {identifier};"

    normalized = varying_pattern.sub(normalize_varying, normalized)
    # sample and filter are reserved in GLSL ES 3.00; rename standalone
    # identifiers while preserving all call sites and local-variable references.
    normalized = re.sub(r"\bsample\b", "sampleValue", normalized)
    normalized = re.sub(r"\bactive\b", "activeValue", normalized)
    # flat is a GLES interpolation qualifier; preserve `flat in` but alias legacy locals.
    normalized = re.sub(r"\bflat\b(?!\s+in\b)", "flatValue", normalized)
    normalized = re.sub(r"\bfilter\b", "filterValue", normalized)
    # centroid is a GLES interpolation qualifier and cannot be used as a local identifier.
    # Preserve the legal `centroid in` interface qualifier, but rename variable uses.
    normalized = re.sub(r"\bcentroid\b(?!\s+(?:in|varying)\b)", "centroidValue", normalized)
    # Nova's gmLum helper is part of the host shader convention, not a GLSL builtin.
    # The source archive omits this shared helper from individual XML shaders.
    masked = _mask_glsl_comments(normalized)
    if re.search(r"\bgmLum\s*\(", masked) and not re.search(
        r"\bfloat\s+gmLum\s*\(\s*vec3\b", masked
    ):
        helper = (
            "float gmLum(vec3 c) { "
            "return dot(c, vec3(0.2126, 0.7152, 0.0722)); "
            "}\n"
        )
        main_match = re.search(r"\bvoid\s+main\s*\(", normalized)
        if main_match is None:
            return None
        normalized = normalized[:main_match.start()] + helper + normalized[main_match.start():]
    # saturate is common in legacy shader dialects but is not a GLSL ES builtin.
    # Supply type-correct overloads only when the source has calls but no helper.
    masked = _mask_glsl_comments(normalized)
    if re.search(r"\bsaturate\s*\(", masked) and not re.search(
        r"\b(?:float|vec[234])\s+saturate\s*\(", masked
    ):
        helpers = (
            "float saturate(float x) { return clamp(x, 0.0, 1.0); }\n"
            "vec2 saturate(vec2 x) { return clamp(x, 0.0, 1.0); }\n"
            "vec3 saturate(vec3 x) { return clamp(x, 0.0, 1.0); }\n"
            "vec4 saturate(vec4 x) { return clamp(x, 0.0, 1.0); }\n"
        )
        main_match = re.search(r"\bvoid\s+main\s*\(", normalized)
        if main_match is None:
            return None
        normalized = normalized[:main_match.start()] + helpers + normalized[main_match.start():]
    return normalized

def texture_source_type(node: ET.Element) -> str | None:
    """Read both legacy Nova `src` and Alight Motion `srcType` texture attributes."""
    return node.get("src") or node.get("srcType")


def prune_unreferenced_pass_buffers(
    source_stage: str,
    source_impl: str,
    xml_root: ET.Element | None,
    shader_source: str,
) -> list[str]:
    """Remove dead buffer-only prepasses when the shader has no dependency on them.

    This is deliberately narrower than general multipass support: every pass must
    only write one declared buffer, no pass may invoke a nested effect or blend
    mode, the shader must not branch on acPass, and none of the buffer names may
    appear in executable shader text. Removing such writes preserves the final
    image while allowing the remaining shader to use the normal single-pass path.
    """
    if source_stage != "image" or source_impl != "glsl" or xml_root is None or not shader_source:
        return []
    code = _mask_glsl_comments(shader_source)
    if re.search(r"\bacPass\b", code):
        return []
    # The generated GLES wrapper owns the global fragColor output. Do not admit
    # sources that declare a same-named local and then write gl_FragColor.
    if re.search(r"\b(?:vec4|float|int|bool)\s+fragColor\b", code):
        return []

    params_node = xml_root.find("params")
    passes_node = xml_root.find("passes")
    if params_node is None or passes_node is None:
        return []
    pass_nodes = list(passes_node)
    if len(pass_nodes) < 2 or len(pass_nodes) > 16:
        return []
    textures = [node for node in list(params_node) if node.tag.lower() == "texture"]
    texture_ids = [node.get("id", "") for node in textures]
    if not texture_ids or len(set(texture_ids)) != len(texture_ids):
        return []
    input_nodes = [
        node for node in textures
        if node.get("id") == "inputImg" and texture_source_type(node) == "content"
    ]
    buffer_nodes = [
        node for node in textures
        if node.get("id") != "inputImg" and texture_source_type(node) == "buffer"
    ]
    if len(input_nodes) != 1 or len(buffer_nodes) != len(textures) - 1 or not buffer_nodes:
        return []
    if any(
        node.get("src") and node.get("srcType") and node.get("src") != node.get("srcType")
        for node in textures
    ):
        return []
    if any(set(node.attrib) - {"id", "src", "srcType", "label", "group", "empty"} for node in buffer_nodes):
        return []

    buffer_ids = {node.get("id", "") for node in buffer_nodes}
    targets = []
    for index, node in enumerate(pass_nodes):
        if node.tag.lower() != "pass" or list(node):
            return []
        if index == len(pass_nodes) - 1:
            # The final pass writes the effect output, not an intermediate texture.
            if node.attrib:
                return []
            continue
        if set(node.attrib) != {"target"}:
            return []
        target = (node.get("target") or "").strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", target):
            return []
        targets.append(target)
    if len(set(targets)) != len(targets) or set(targets) != buffer_ids:
        return []
    if any(re.search(rf"\b{re.escape(ident)}\b", code) for ident in buffer_ids):
        return []

    for node in buffer_nodes:
        params_node.remove(node)
    xml_root.remove(passes_node)
    return sorted(buffer_ids)


def texture_runtime_scale(node: ET.Element) -> float:
    """Resolve a declared intermediate-buffer scale or downsample factor.

    The GLES executor already sizes pass FBOs by PassSpec.scale. This helper
    only accepts explicit, bounded buffer scales and rejects padding, external
    resources, and ambiguous/conflicting scale metadata at the caller.
    """
    raw_scale = node.get("scale")
    raw_downsample = node.get("downsample")
    scale = number(raw_scale, 1.0) if raw_scale is not None else 1.0
    if raw_downsample is not None:
        downsample = number(raw_downsample, 0.0)
        if downsample < 1.0 or downsample > 256.0 or not downsample.is_integer():
            raise ValueError("downsample must be an integer from 1 to 256")
        downsample_scale = 1.0 / downsample
        if raw_scale is not None and abs(scale - downsample_scale) > 1e-6:
            raise ValueError("scale and downsample declarations conflict")
        scale = downsample_scale
    if not math.isfinite(scale) or scale <= 0.0 or scale > 1.0:
        raise ValueError("intermediate texture scale must be finite and in (0, 1]")
    return scale


def texture_runtime_dimensions(node: ET.Element) -> tuple[int, int]:
    """Read an explicitly fixed-size pass texture, bounded for mobile GPUs."""
    raw_width = node.get("width")
    raw_height = node.get("height")
    if raw_width is None and raw_height is None:
        return 0, 0
    if raw_width is None or raw_height is None:
        raise ValueError("fixed texture requires both width and height")
    if node.get("scale") is not None or node.get("downsample") is not None:
        raise ValueError("fixed width/height cannot be combined with scale/downsample")
    width_value = number(raw_width, 0.0)
    height_value = number(raw_height, 0.0)
    if (
        not width_value.is_integer()
        or not height_value.is_integer()
        or width_value < 1
        or height_value < 1
        or width_value > 4096
        or height_value > 4096
        or width_value * height_value > 4_194_304
    ):
        raise ValueError("fixed texture dimensions exceed the safe mobile bounds")
    return int(width_value), int(height_value)


def texture_runtime_filter(node: ET.Element) -> str:
    raw = (node.get("filter") or "").strip().lower()
    if not raw:
        return "Default"
    if raw in {"nearest", "point"}:
        return "Nearest"
    if raw in {"linear", "bilinear"}:
        return "Linear"
    raise ValueError(f"unsupported texture filter {raw!r}")


def texture_runtime_requires_float(node: ET.Element) -> bool:
    raw = (node.get("precision") or "").strip().lower()
    if not raw:
        return False
    if raw == "highp":
        return True
    if raw in {"mediump", "lowp"}:
        return False
    raise ValueError(f"unsupported texture precision {raw!r}")


def texture_uses_transparent_fallback(node: ET.Element) -> bool:
    """Whether an optional content/layer sampler explicitly defaults to transparency."""
    source = node.get("src") if node.get("src") is not None else node.get("srcType")
    return source in {"content", "layer"} and node.get("empty") == "transparent"


LAYER_TEXTURE_ALLOWED_ATTRS = {
    "id", "src", "srcType", "filter", "precision", "label", "group", "empty", "hidden",
}

LAYER_TEXTURE_LABELS_ZH = {
    "mask layer": "蒙版图层",
    "layer mask": "图层蒙版",
    "matte layer": "遮罩图层",
    "mask from layer": "图层蒙版",
    "matte from layer": "图层遮罩",
    "back layer": "背景图层",
    "background": "背景图层",
    "background layer": "背景图层",
    "front layer": "前景图层",
    "side layer": "侧面纹理图层",
    "gradient layer": "渐变图层",
    "gradient layer 1": "渐变图层 1",
    "gradient layer 2": "渐变图层 2",
    "displacement map layer": "置换贴图图层",
    "map layer": "映射图层",
    "source b": "源图层 B",
    "texture layer": "纹理图层",
    "layer to reveal": "待显现图层",
    "occluder layer": "遮挡图层",
    "custom shatter map": "自定义碎片贴图",
    "png layer": "PNG 图层",
    "custom mask layer": "自定义蒙版图层",
    "reflection layer": "反射图层",
}


def layer_texture_param_name(node: ET.Element) -> str:
    """Return a Chinese layer-control label without changing the source parameter ID."""
    ident = node.get("id", "layer")
    label = (node.get("label") or "").strip()
    normalized = re.sub(r"\s+", " ", label).casefold()
    known = LAYER_TEXTURE_LABELS_ZH.get(normalized)
    if known:
        return known
    image_number = re.fullmatch(r"Imagem\s*(\d+)", label, flags=re.IGNORECASE)
    if image_number:
        return f"图像 {image_number.group(1)}"
    return f"图层输入（{ident}）"


def is_supported_layer_texture(node: ET.Element) -> bool:
    """Accept an external layer sampler only when its input contract is fully modeled."""
    if texture_source_type(node) != "layer":
        return False
    ident = node.get("id", "")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident):
        return False
    if set(node.attrib) - LAYER_TEXTURE_ALLOWED_ATTRS:
        return False
    if node.get("src") is not None and node.get("srcType") is not None and node.get("src") != node.get("srcType"):
        return False
    if node.get("empty") not in (None, "transparent"):
        return False
    hidden = node.get("hidden", "").strip().lower()
    if hidden not in ("", "true", "false"):
        return False
    if hidden == "true" and node.get("empty") != "transparent":
        return False
    try:
        texture_runtime_filter(node)
        texture_runtime_requires_float(node)
    except (ValueError, TypeError):
        return False
    return True


def layer_texture_param_rows(textures: list[ET.Element]) -> list[str]:
    rows = []
    for node in textures:
        if texture_source_type(node) != "layer":
            continue
        rows.append(
            f'LayerParamSpec {{ id: {rust_str(node.get("id"))}, '
            f'name: {rust_str(layer_texture_param_name(node))}, '
            f'hidden: {str(node.get("hidden", "").strip().lower() == "true").lower()} }}'
        )
    return rows


CITY_SDF_SOURCE_ID = "com.alightcreative.effects.city_sdf"
# These source IDs are already registered in a native renderer module. They must
# not also be emitted as metadata-only catalogue manifests.
NATIVE_RENDERED_SOURCE_IDS = {
    "nova.effect.bcc3dimageshatter",
}
# Source IDs which intentionally retain their original stable ID in shared catalogue rows.
NATIVE_SOURCE_ID_OVERRIDES = {
    "nova.effect.bcc3dimageshatter": "nova.effect.bcc3dimageshatter",
    "com.alightcreative.effects.city_sdf": "com.alightcreative.effects.city_sdf",
}

TEXTURELESS_PROCEDURAL_SOURCE_IDS = {
    "com.alightcreative.effects.polygon_tunnel_arrow",
    "com.alightcreative.effects.noise_tunnel_blue",
    "com.alightcreative.effects.split_cubes_raymarch",
    "com.alightcreative.effects.tiles_rot_glow",
    "com.alightcreative.effects.warpedGrid",
    "com.alightcreative.effects.wobble_rail_streaks",
}
CITY_SDF_PARAM_LABELS = {
    "time": "时间",
    "camX": "摄像机位置 X",
    "camY": "摄像机位置 Y",
    "camZ": "摄像机位置 Z",
    "yawDeg": "摄像机水平角度",
    "pitchDeg": "摄像机俯仰角度",
    "autoRotate": "自动旋转",
    "rotateSpeed": "自动旋转速度",
    "placeLayer": "在场景中放置当前图层",
    "objPosX": "图层位置 X",
    "objPosY": "图层位置 Y",
    "objPosZ": "图层位置 Z",
    "objYaw": "图层水平旋转",
    "objPitch": "图层俯仰旋转",
    "objRoll": "图层翻滚旋转",
    "objWidth": "图层宽度",
    "objHeight": "图层高度",
    "objScale": "图层缩放",
    "objOpacity": "图层不透明度",
}


def is_supported_composition_texture(node: ET.Element) -> bool:
    """A comp sampler reads the pre-effect composition backdrop, never the current input alias."""
    source = texture_source_type(node)
    return (
        source == "comp"
        and not (node.get("src") and node.get("srcType") and node.get("src") != node.get("srcType"))
        and not (set(node.attrib) - {"id", "src", "srcType", "label"})
    )


def effect_requires_composition_input(xml_root: ET.Element | None) -> bool:
    if xml_root is None:
        return False
    params_node = xml_root.find("params")
    return any(
        node.tag.lower() == "texture" and is_supported_composition_texture(node)
        for node in (list(params_node) if params_node is not None else [])
    )


def bundled_image_texture_source(node: ET.Element) -> str | None:
    """Map only the source SDK's fixed black/white image constants; no arbitrary paths."""
    if node.get("srcType") != "image":
        return None
    if set(node.attrib) - {"id", "src", "srcType", "label"}:
        return None
    path = node.get("src")
    return {
        "textures/black.png": "SolidBlack",
        "textures/white.png": "SolidWhite",
    }.get(path)


def single_pass_runtime_texture_ids(
    textures: list[ET.Element],
    effect_id: str,
    shader_source: str | None = None,
) -> list[str] | None:
    """Return exact sampler IDs accepted by the single-pass GLES host.

    Besides ordinary content aliases, the original 3D City shader is allowed one
    bundled equirectangular environment image. Its filename, sampler ID, source
    type, and control input are pinned; arbitrary external paths remain blocked.
    """
    if effect_id != CITY_SDF_SOURCE_ID:
        if not textures:
            # These six source effects are pure procedural generators. An empty
            # sampler list is safe only for the explicit source-ID allowlist and
            # only when the shader contains no sampler type or texture-read call.
            if effect_id not in TEXTURELESS_PROCEDURAL_SOURCE_IDS or shader_source is None:
                return None
            textureless_source = strip_glsl_comments(shader_source)
            if (
                re.search(r"\bsampler[A-Za-z0-9_]*\b|\bAC_ImageInfo\b", textureless_source)
                or re.search(
                    r"\b(?:texture|texture2D|texture2DCv|textureLod|texture2DLod|textureGrad|textureGather|texelFetch|textureSize|getTexSize)\s*\(",
                    textureless_source,
                )
            ):
                return None
            return []
        ids = [node.get("id", "") for node in textures]
        if not ids or len(set(ids)) != len(ids):
            return None
        if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) for ident in ids):
            return None
        content_nodes = [
            node for node in textures
            if texture_source_type(node) == "content"
        ]
        layer_nodes = [
            node for node in textures
            if texture_source_type(node) == "layer"
        ]
        solid_image_nodes = [
            node for node in textures
            if bundled_image_texture_source(node) is not None
        ]
        composition_nodes = [
            node for node in textures
            if is_supported_composition_texture(node)
        ]
        # A fragment shader may legitimately declare multiple aliases of the
        # current content frame (including srcType="content" from AM-style XML).
        # Each alias is independently validated, uniquely named, and bound by
        # the GLES host to the current frame; only explicit transparent-empty
        # aliases receive a transparent 1x1 fallback.
        if content_nodes:
            if single_pass_content_texture_ids(content_nodes) is None:
                return None
        elif not composition_nodes or len(composition_nodes) != len(textures):
            # A comp-only effect is valid only when every declared sampler reads
            # the real pre-effect composition backdrop; the host still gates it
            # to adjustment layers and requires the original composition buffer.
            return None
        if len(content_nodes) + len(layer_nodes) + len(solid_image_nodes) + len(composition_nodes) != len(textures):
            return None
        if any(not is_supported_layer_texture(node) for node in layer_nodes):
            return None
        return ids
    if len(textures) != 2:
        return None
    by_id = {node.get("id"): node for node in textures}
    if set(by_id) != {"inputImg", "envTex"}:
        return None
    content_ids = single_pass_content_texture_ids([by_id["inputImg"]])
    if content_ids != ["inputImg"]:
        return None
    environment = by_id["envTex"]
    if (
        environment.get("srcType") != "image"
        or environment.get("src") != "textures/cubemaps.png"
        or set(environment.attrib) - {"id", "src", "srcType", "label"}
    ):
        return None
    return ["inputImg", "envTex"]


def runtime_texture_source(effect_id: str, node: ET.Element) -> str:
    if effect_id == CITY_SDF_SOURCE_ID and node.get("id") == "envTex":
        return "CityEnvironment"
    solid_image = bundled_image_texture_source(node)
    if solid_image is not None:
        return solid_image
    if is_supported_composition_texture(node):
        return "Composition"
    if texture_source_type(node) == "layer":
        return "Layer"
    return "Buffer"


def single_pass_content_texture_ids(textures: list[ET.Element]) -> list[str] | None:
    """Return sampler IDs for content inputs with explicitly modeled empty fallbacks."""
    if not textures:
        return None
    ids = [node.get("id", "") for node in textures]
    if (
        len(set(ids)) != len(ids)
        or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) for ident in ids)
    ):
        return None
    for node in textures:
        source = node.get("src")
        source_type = node.get("srcType")
        if source is not None and source_type is not None and source != source_type:
            return None
        effective_source = source if source is not None else source_type
        if effective_source != "content":
            return None
        extra = set(node.attrib) - {"id", "src", "srcType", "label"}
        # A content sampler with an explicit transparent empty fallback is a
        # real, deterministic optional input. The GLES host binds a transparent
        # 1x1 texture for that sampler instead of aliasing the main frame.
        transparent_fallback = extra == {"empty"} and node.get("empty") == "transparent"
        if len(textures) > 1 and extra and not transparent_fallback:
            return None
        if source is None and extra and not transparent_fallback:
            return None
    return ids


def normalize_gles_reserved_identifiers(shader_source: str) -> str:
    """Rename reserved GLSL identifiers while preserving interpolation qualifiers."""
    # 'smooth' is also a valid interpolation qualifier in declarations such as
    # 'smooth in vec2 uv'; preserve that exact qualifier form.
    shader_source = re.sub(r"\bsmooth\b(?!\s+(?:in|out)\b)", "novaSmooth", shader_source)
    # GLSL reserves several legacy/common identifiers for language extensions.
    # Rename them consistently in declarations and all references.
    shader_source = re.sub(r"\bfilter\b", "novaFilter", shader_source)
    # `active` is rejected as a reserved identifier by the GLES 3.00 compiler.
    shader_source = re.sub(r"\bactive\b", "novaActive", shader_source)
    # `flat` is a reserved interpolation qualifier; preserve legal qualifier declarations.
    shader_source = re.sub(r"\bflat\b(?!\s+(?:in|out)\b)", "novaFlat", shader_source)
    # "centroid" is also a reserved fragment interpolation qualifier. Preserve
    # legal declarations such as "centroid in vec2 uv", but rename plain
    # variable/function identifiers across declarations and references.
    shader_source = re.sub(r"\bcentroid\b(?!\s+(?:in|out)\b)", "novaCentroid", shader_source)
    # `sample` is reserved in GLES 3.00. Preserve sample interpolation qualifiers,
    # but rename ordinary uniforms, locals and function identifiers.
    shader_source = re.sub(r"\bsample\b(?!\s+(?:in|out)\b)", "novaSample", shader_source)
    return shader_source


GLSL_RESERVED_PARAMETER_SYMBOLS = {
    "sample": "novaSample",
    "smooth": "novaSmooth",
    "length": "novaLength",
    "filter": "novaFilter",
    "active": "novaActive",
    "flat": "novaFlat",
    "centroid": "novaCentroid",
}


def normalize_gles_parameter_symbol(identifier: str) -> str:
    """Return a legal GLES symbol while leaving the visible native parameter ID unchanged."""
    return GLSL_RESERVED_PARAMETER_SYMBOLS.get(identifier, identifier)


def normalize_gles_parameter_symbols(shader_source: str, parameter_ids: set[str]) -> str:
    """Rename XML parameters whose source names are reserved GLSL identifiers."""
    for identifier in sorted(parameter_ids, key=len, reverse=True):
        replacement = normalize_gles_parameter_symbol(identifier)
        if replacement != identifier:
            if identifier == "length":
                # Preserve GLSL's built-in length(vec*) call while renaming the
                # source parameter uniform and its bare variable references.
                shader_source = re.sub(
                    r"\blength\b(?!\s*\()",
                    replacement,
                    shader_source,
                )
            else:
                shader_source = re.sub(rf"\b{re.escape(identifier)}\b", replacement, shader_source)
    return shader_source


def strip_glsl_comments(shader_source: str) -> str:
    """Remove GLSL comments before structural capability checks.

    Archive comments often document host variables from another renderer. They
    are not shader inputs and must never make an otherwise valid GLES shader
    look as though it depends on an unavailable uniform or vertex stage.
    Preserve line breaks so preprocessor directive checks retain their meaning.
    """
    def blank(match: re.Match[str]) -> str:
        return re.sub(r"[^\r\n]", " ", match.group(0))

    shader_source = re.sub(r"/\*[\s\S]*?\*/", blank, shader_source)
    return re.sub(r"//[^\r\n]*", "", shader_source)

def unresolved_gles_host_tokens(shader_source: str) -> set[str]:
    """Return host-style identifiers that are referenced but not locally declared.

    Local intermediates in Nova/AM shaders can share the ``ac`` prefix used by
    injected host uniforms. Exclude typed local declarations; leave unresolved
    symbols to this structural gate and the GLES compiler.
    """
    source = normalize_gles_host_symbols(strip_glsl_comments(shader_source))
    used = set(re.findall(r"\bac[A-Z][A-Za-z0-9_]*\b", source))
    declared = set(re.findall(
        r"\b(?:float|double|int|uint|bool|vec[234]|ivec[234]|uvec[234]|bvec[234]|mat[234]|sampler[A-Za-z0-9_]*|AC_ImageInfo)\s+(ac[A-Z][A-Za-z0-9_]*)\b",
        source,
    ))
    return used - declared - set(GLSL_HOST_UNIFORMS) - {"acScreenNorm"}

def normalize_reorient_sphere_orientation(shader_source: str, xml_root: ET.Element | None) -> str:
    """Convert a native three-axis Euler control into a real GLSL mat4 expression.

    Some source shaders multiply a vec4 by a vec3 orient control. That is
    invalid GLSL; retain the original three-axis UI contract and build the
    equivalent rotation matrix inside main instead of changing the control type.
    """
    if xml_root is None:
        return shader_source
    params = xml_root.find("params")
    if not any(node.tag.lower() == "orient" and node.get("id") == "orient"
               for node in (list(params) if params is not None else [])):
        return shader_source
    operand = re.compile(r"(\bvec4\s*\([^)]*\)\s*)\*\s*orient\b", re.DOTALL)
    if not operand.search(shader_source):
        return shader_source
    main = re.search(r"\bvoid\s+main\s*\(\s*\)\s*\{", shader_source)
    if not main:
        return shader_source
    # A source effect may use the same Euler control for multiple branches
    # (for example flat and perspective projections); replace every vec4 operand.
    shader_source = operand.sub(r"\1* novaOrientMatrix", shader_source)

    if "rotationAxisAngle" in shader_source:
        matrix = (
            "mat4 novaOrientMatrix = "
            "rotationAxisAngle(vec3(0.0, 0.0, 1.0), radians(orient.z)) * "
            "rotationAxisAngle(vec3(1.0, 0.0, 0.0), radians(orient.x)) * "
            "rotationAxisAngle(vec3(0.0, 1.0, 0.0), radians(orient.y));"
        )
    else:
        # GLSL constructors are column-major. Keep the same Z-X-Y application
        # order used by the rotationAxisAngle-backed 360-degree shader adapter.
        matrix = """float novaOrientX = radians(orient.x);
    float novaOrientY = radians(orient.y);
    float novaOrientZ = radians(orient.z);
    float novaOrientCx = cos(novaOrientX);
    float novaOrientSx = sin(novaOrientX);
    float novaOrientCy = cos(novaOrientY);
    float novaOrientSy = sin(novaOrientY);
    float novaOrientCz = cos(novaOrientZ);
    float novaOrientSz = sin(novaOrientZ);
    mat4 novaOrientRotX = mat4(
        1.0, 0.0, 0.0, 0.0,
        0.0, novaOrientCx, novaOrientSx, 0.0,
        0.0, -novaOrientSx, novaOrientCx, 0.0,
        0.0, 0.0, 0.0, 1.0);
    mat4 novaOrientRotY = mat4(
        novaOrientCy, 0.0, -novaOrientSy, 0.0,
        0.0, 1.0, 0.0, 0.0,
        novaOrientSy, 0.0, novaOrientCy, 0.0,
        0.0, 0.0, 0.0, 1.0);
    mat4 novaOrientRotZ = mat4(
        novaOrientCz, novaOrientSz, 0.0, 0.0,
        -novaOrientSz, novaOrientCz, 0.0, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.0, 0.0, 1.0);
    mat4 novaOrientMatrix = novaOrientRotZ * novaOrientRotX * novaOrientRotY;"""
    local = "\n    " + matrix.replace("\n", "\n    ")
    return shader_source[:main.end()] + local + shader_source[main.end():]

def is_vertex_stage_shader_source(shader_source: str) -> bool:
    """Identify vertex-stage snippets that cannot be compiled as fragment shaders."""
    shader_source = strip_glsl_comments(shader_source)
    return bool(
        re.search(r"\bvertShaderInit\s*\(", shader_source)
        or re.search(r"\bgl_Position\b", shader_source)
        or re.search(r"^\s*attribute\s+", shader_source, re.MULTILINE)
        or re.search(r"^\s*varying\s+", shader_source, re.MULTILINE)
    )


def normalize_single_pass_gles_shader_source(shader_source: str, texture_ids: set[str] | None = None) -> str:
    """Translate the reviewed Alight Motion content-image dialect to GLES3."""
    texture_ids = texture_ids or {"inputImg"}
    # GLSL ES has no C-style (void)value expression used to silence unused-variable warnings.
    # Drop only standalone casts of a simple identifier; the variable declaration and
    # all effect calculations remain unchanged, and GLSL does not require this cast.
    shader_source = re.sub(
        r"(?m)^[ \t]*\(\s*void\s*\)\s*[A-Za-z_]\w*\s*;[ \t]*(?://[^\n]*)?$",
        "",
        shader_source,
    )
    # Some legacy Alight Motion helpers accept AC_ImageInfo while this
    # adapter binds the content image as a plain sampler2D. In the reviewed
    # dialect the only consumed field is texture, so lower the type and
    # its texture sampling expression without inventing an image-size contract.
    if re.search(r"\bAC_ImageInfo\b", shader_source):
        shader_source = re.sub(r"\bAC_ImageInfo\b", "sampler2D", shader_source)
        shader_source = re.sub(
            r"\btexture2DCv\s*\(\s*([A-Za-z_]\w*)\s*\.\s*texture\s*,",
            r"texture(\1,",
            shader_source,
        )
        shader_source = re.sub(
            r"\btexture2D\s*\(\s*([A-Za-z_]\w*)\s*\.\s*texture\s*,",
            r"texture(\1,",
            shader_source,
        )
    # Only adapt the single content input. Intermediate/multipass textures
    # must use their separately reviewed FBO binding contract.
    for texture_id in sorted(texture_ids, key=len, reverse=True):
        escaped = re.escape(texture_id)
        shader_source = re.sub(
            rf"\btexture2DCv\s*\(\s*{escaped}\s*\.\s*texture\s*,",
            f"texture({texture_id},",
            shader_source,
        )
        shader_source = re.sub(
            rf"\btexture2D\s*\(\s*{escaped}\s*\.\s*texture\s*,",
            f"texture({texture_id},",
            shader_source,
        )
        # Legacy helper calls may pass a wrapped image as a sampler argument,
        # e.g. BlurH(inputImg.texture, uv, ...). The host binds this input as
        # sampler2D, so lower the wrapper field at the call site as well.
        shader_source = re.sub(
            rf"\b{escaped}\s*\.\s*texture\b",
            texture_id,
            shader_source,
        )
    # Legacy helper calls also occur inside functions that accept a sampler2D
    # parameter (for example BlurH(sampler2D source, ...)). Normalize those
    # sampler arguments too, rather than assuming every call names inputImg.
    shader_source = re.sub(
        r"\btexture2DCv\s*\(\s*([A-Za-z_]\w*)\s*,",
        r"texture(\1,",
        shader_source,
    )
    # \`sample\` is reserved by GLSL ES 3.00; rename the legacy helper and calls.
    # Translate declared content-alias dimensions to GLES3 sampler queries.
    # All aliases resolve to the same current frame and therefore share dimensions.
    for texture_id in sorted(texture_ids, key=len, reverse=True):
        escaped = re.escape(texture_id)
        shader_source = re.sub(
            rf"\bgetTexSize\s*\(\s*{escaped}\s*\.\s*size\s*\)",
            f"vec2(textureSize({texture_id}, 0))",
            shader_source,
        )
        shader_source = re.sub(
            rf"\b{escaped}\s*\.\s*size\b",
            f"vec2(textureSize({texture_id}, 0))",
            shader_source,
        )
    # GLES 3 uses texture() for both ordinary and wrapped 2D inputs.
    shader_source = re.sub(r"\btexture2D\s*\(", "texture(", shader_source)
    # Nova legacy shaders use saturate(x); GLSL ES provides clamp() instead.
    # Keep an effect's own saturate() helper intact rather than macro-expanding
    # its function declaration (for example: float saturate(float x)).
    has_saturate_function = re.search(
        r"\b(?:float|double|int|uint|bool|vec[234]|ivec[234]|uvec[234])\s+saturate\s*\(",
        shader_source,
    )
    if re.search(r"\bsaturate\s*\(", shader_source) and not has_saturate_function:
        shader_source = "#define saturate(x) clamp((x), 0.0, 1.0)\n" + shader_source
    shader_source = re.sub(r"\bsample\b", "novaSample", shader_source)
    # `smooth` is a reserved interpolation qualifier in GLSL ES.
    # Rename only the exact identifier, leaving smoothstep() untouched.
    shader_source = re.sub(r"\bsmooth\b", "novaSmooth", shader_source)
    # A small subset of imported custom effects calls gmLum(vec3) without
    # shipping its helper definition. Supply the conventional Rec.601 luma
    # helper only for that unresolved call; preserve any native definition.
    if re.search(r"\bgmLum\s*\(", shader_source) and not re.search(
        r"\bfloat\s+gmLum\s*\(", shader_source
    ):
        shader_source = (
            "float gmLum(vec3 color) { return dot(color, vec3(0.299, 0.587, 0.114)); }\n"
            + shader_source
        )
    # GLES 3.00 requires an explicitly declared fragment output.
    shader_source = re.sub(r"\bgl_FragColor\b", "fragColor", shader_source)
    return shader_source

# Original reviewed multipass regression baseline. The structural gate below also
# admits 2–16 pass chains only when texture, parameter, sampler, and mobile-memory contracts pass.
RUNNABLE_MULTIPASS_SOURCE_IDS = frozenset({
    "nova.effect.bccfastfilmglow",
    "nova.effect.gaussianblur",
    "nova.effect.blurrr.box",
    "nova.effect.blurrr.channel",
    "nova.effect.blurrr.defocus",
    "nova.effect.blurrr.dream",
    "nova.effect.blurrr.edgesoftness",
    "nova.effect.blurrr.focuspull",
    "nova.effect.blurrr.frostedglass",
    "nova.effect.blurrr.grain",
    "nova.effect.blurrr.highpass",
    "nova.effect.blurrr.mirror",
    "nova.effect.blurrr.tilt",
    "nova.effect.blurrr.usm",
    "nova.effect.ultramotion.anamorphic",
    "nova.effect.ultramotion.circularmaskgauss",
    "nova.effect.ultramotion.deepbloom",
    "nova.effect.ultramotion.dreambloom",
    "nova.effect.ultramotion.fakehdr",
    "nova.effect.ultramotion.glowclassic",
    "nova.effect.ultramotion.halation",
    "nova.effect.ultramotion.chromaticglow",
    "nova.effect.ultramotion.edgeblur",
    "nova.effect.aeradialblur",
    "nova.effect.bccpyramidblur",
    "nova.effect.bccultraglow",
    "nova.effect.dropshadow",
    "nova.effect.glow",
    "nova.effect.sglow",
    "nova.effect.sultraglow",
    "nova.effect.szglow",
    "nova.effect.ultramotion.hexagonblur",
    "nova.effect.vegasunsharpmask",
})

# Control types map to the actual GLSL type and the GLES uniform setter.
GLSL_CONTROL_UNIFORMS = {
    "slider": ("float", "Float"),
    "spinner": ("float", "Float"),
    "float": ("float", "Float"),
    "switch": ("bool", "Bool"),
    "selector": ("int", "Int"),
    "color": ("vec4", "Vec4"),
    "point": ("vec2", "Vec2"),
    # Hue-disc values are lowered to three native animatable sliders
    # (hue, saturation, strength) and rebound as a source-compatible vec3.
    "hue-disc": ("vec3", "Vec3"),
    "xyz": ("vec3", "Vec3"),
    "orient": ("vec3", "Vec3"),
}

GLSL_HOST_UNIFORMS = {
    "acScreenSize": ("vec2", "Vec2"),
    # The shared GLES host renders the current preview/export buffer directly, so its
    # dimensions are the source SDK's preview-size contract.
    "acPreviewSize": ("vec2", "Vec2"),
    "acProgress": ("float", "Float"),
    "acResolution": ("vec2", "Vec2"),
    "iResolution": ("vec2", "Vec2"),
    "acTexelSize": ("vec2", "Vec2"),
    "acTime": ("float", "Float"),
    "acFrameDuration": ("float", "Float"),
    # Visible layer duration in source-layer seconds, including reverse-stretched clips.
    "acDuracaoDaCamada": ("float", "Float"),
    "acIterationCount": ("int", "Int"),
    "acAspect": ("float", "Float"),
    "acEscalaDePixel": ("float", "Float"),
    "acPass": ("int", "Int"),
    "acRascunho": ("int", "Int"),
    "acLayerSize": ("vec2", "Vec2"),
    "acLayerCenter": ("vec2", "Vec2"),
    # Normalized layer rectangle in the current input buffer (center uses source Y-up coordinates).
    "acLayerCenterNorm": ("vec2", "Vec2"),
    "acLayerSizeNorm": ("vec2", "Vec2"),
    "acVelocity": ("vec2", "Vec2"),
    # Effect-space and composition-space geometry, derived from the live renderer host.
    "acTamanhoDaTela": ("vec2", "Vec2"),
    "acTamanhoDaCamada": ("vec2", "Vec2"),
    "acCentroDaCamada": ("vec2", "Vec2"),
    "acCentroDaCamadaNorm": ("vec2", "Vec2"),
    "acEntradaAlemDaTela": ("vec2", "Vec2"),
    "acEntradaDePe": ("int", "Int"),
    "acParaTela": ("mat3", "Mat3"),
    # Vox Pattern camera uniforms are bound only in its confirmed built-in-camera mode.
    "acCamera3D": ("int", "Int"),
    "acCameraInvVP": ("mat4", "Mat4"),
    "acCameraOlho": ("vec3", "Vec3"),
    "acCameraOlhoNova": ("vec3", "Vec3"),
    # MARKr uses current animated glyph paths, not a guessed text box.
    "acCaixaDoTexto": ("vec4", "Vec4"),
    "acTamanhoDoTexto": ("float", "Float"),
    "acLayerToScreen": ("mat4", "Mat4"),
    # Nova CC effects use the layer rectangle within the current input buffer.
    "acCamada": ("vec2", "Vec2"),
    "acCamadaOrigem": ("vec2", "Vec2"),
    # Host values with a well-defined 2D GLES meaning in the shared image pipeline.
    "acEntradaDePe": ("int", "Int"),
    "acShowGuides": ("bool", "Bool"),
}

# These source-SDK names are exact aliases of values already provided by the Ae GLES host.
# Normalize identifiers before classification and source generation so no fake uniforms are emitted.
GLSL_HOST_ALIASES = {
    "acLayerNorm": "acScreenNorm",
    "acProporcaoDoNode": "acAspect",
    # Source SDK iteration index is the current GLES pass index.
    "acIteration": "acPass",
}

def normalize_sautopaint_layer_origin(effect_id: str, shader_source: str) -> str:
    """Use the host's measured input-buffer origin instead of assuming a centered layer."""
    if effect_id != "nova.effect.sautopaint":
        return shader_source
    pattern = r"\bgInicio\s*=\s*\(\s*gT\s*-\s*gN\s*\)\s*/\s*2\s*;"
    replacement = (
        "gInicio = clamp(ivec2(floor(acCamadaOrigem * vec2(gT) + vec2(0.5))), "
        "ivec2(0), max(gT - gN, ivec2(0)));"
    )
    rewritten, count = re.subn(pattern, replacement, shader_source)
    if count == 1:
        return rewritten
    if count == 0 and "acCamadaOrigem" in shader_source:
        return shader_source
    raise ValueError(
        f"{effect_id}: expected exactly one centered gInicio expression or an existing acCamadaOrigem binding; found {count}"
    )


def normalize_nodevideo_viewport_ratio(shader_source: str) -> str:
    """Lower NodeVideo's scalar aspect alias to its 2D viewport-ratio contract.

    The host exposes acAspect as a scalar width/height ratio. NodeVideo sources
    may still swizzle the alias as a vec2 (for example .xy or .yx). Lower only
    x/y swizzles to the corresponding scalar components; unsupported z/w
    swizzles remain unchanged and will fail the GLES compiler instead of being
    silently assigned fabricated values.
    """
    if not re.search(r"(?m)^\s*#\s*define\s+_viewport_ratio\s+acAspect\s*$", shader_source):
        return shader_source
    if not re.search(r"\b_viewport_ratio\.[xy]{1,4}\b", shader_source):
        return shader_source

    def lower_swizzle(match: re.Match[str]) -> str:
        swizzle = match.group(1)
        components = ["acAspect" if component == "x" else "1.0" for component in swizzle]
        if len(components) == 1:
            return components[0]
        return f"vec{len(components)}({', '.join(components)})"

    return re.sub(r"\b_viewport_ratio\.([xy]{1,4})\b", lower_swizzle, shader_source)


def normalize_gles_host_symbols(shader_source: str) -> str:
    for source_name, host_name in GLSL_HOST_ALIASES.items():
        shader_source = re.sub(rf"\b{re.escape(source_name)}\b", host_name, shader_source)

    # Source SDK screen queries use a projective buffer-UV → composition-UV matrix.
    # This helper is injected only where requested and never substitutes an identity transform.
    if re.search(r"\bacTela\s*\(", shader_source):
        shader_source = re.sub(r"\bacTela\s*\(", "nova_acTela(", shader_source)
        helper = """
vec2 nova_acTela(vec2 p) {
    vec3 q = acParaTela * vec3(p, 1.0);
    float w = abs(q.z) < 1e-6 ? -1e-6 : q.z;
    return q.xy / w;
}
"""
        if "vec2 nova_acTela(vec2 p)" not in shader_source:
            shader_source = helper + "\n" + shader_source

    # Nova's CC effects accept points in normalized layer space. Map them into
    # the actual current input buffer using the layer size and Buf.offset,
    # which is updated together with cover/rebase/padding, including non-centered growth.
    if re.search(r"\bacPontoNoBuffer\s*\(", shader_source):
        shader_source = re.sub(r"\bacPontoNoBuffer\s*\(", "nova_acPontoNoBuffer(", shader_source)
        helper = """
vec2 nova_acPontoNoBuffer(vec2 p) {
    vec2 q = p;
    if (acEntradaDePe != 0) q.y = 1.0 - q.y;
    return acCamadaOrigem + q * acCamada;
}
"""
        if "vec2 nova_acPontoNoBuffer(vec2 p)" not in shader_source:
            shader_source = helper + "\n" + shader_source

    if re.search(r"\bacBufferNoPonto\s*\(", shader_source):
        shader_source = re.sub(r"\bacBufferNoPonto\s*\(", "nova_acBufferNoPonto(", shader_source)
        helper = """
vec2 nova_acBufferNoPonto(vec2 p) {
    vec2 q = (p - acCamadaOrigem) / max(acCamada, vec2(1e-6));
    if (acEntradaDePe != 0) q.y = 1.0 - q.y;
    return q;
}
"""
        if "vec2 nova_acBufferNoPonto(vec2 p)" not in shader_source:
            shader_source = helper + "\n" + shader_source

    if "nova_acPontoNoBuffer" in shader_source or "nova_acBufferNoPonto" in shader_source or re.search(r"\bacCamada\b", shader_source):
        shader_source = re.sub(
            r"(?m)^([ \t]*)inicio\s*=\s*\(\s*buf\s*-\s*tam\s*\)\s*/\s*2\s*;",
            r"\1inicio = ivec2(floor(acCamadaOrigem * vec2(buf) + 0.5));",
            shader_source,
        )
    return shader_source

def has_non_2d_sampler_helper_coordinate(shader_source: str) -> bool:
    """Reject sampler helpers that pass a vec3/vec4 parameter to texture()."""
    code = _mask_glsl_comments(shader_source)
    pattern = re.compile(r"\b[A-Za-z_]\w*\s*\((?P<params>[^{};]*)\)\s*\{(?P<body>[^{}]*)\}")
    for function in pattern.finditer(code):
        params = _split_glsl_call_arguments(function.group("params"))
        sampler_names = set()
        vector_types = {}
        for param in params:
            sampler = re.fullmatch(r"\s*(?:(?:in|const)\s+)?sampler2D\s+([A-Za-z_]\w*)\s*", param)
            vector = re.fullmatch(r"\s*(?:(?:in|out|inout|const)\s+)?(vec[234])\s+([A-Za-z_]\w*)\s*", param)
            if sampler:
                sampler_names.add(sampler.group(1))
            if vector:
                vector_types[vector.group(2)] = vector.group(1)
        for sampler_name in sampler_names:
            calls = re.finditer(rf"\btexture\s*\(\s*{re.escape(sampler_name)}\s*,\s*([A-Za-z_]\w*)\s*\)", function.group("body"))
            if any(vector_types.get(call.group(1)) in {"vec3", "vec4"} for call in calls):
                return True
    return False

SOURCE_UNIFORM_RUNTIME_CONTRACTS = {
    # These effects carry a small, reviewed set of source-side uniforms. Motion-tile
    # continuation inputs default to zero when no preceding Motion Tile stage exists.
    "nova.effect.aewarp": {
        "mtAtivo": "int", "mtCentro": "vec2", "mtTam": "vec2", "mtSaida": "vec2",
        "mtEspelhar": "int", "mtFase": "float", "mtFaseH": "int",
    },
    "nova.effect.transform": {
        "mtAtivo": "int", "mtCentro": "vec2", "mtTam": "vec2", "mtSaida": "vec2",
        "mtEspelhar": "int", "mtFase": "float", "mtFaseH": "int",
    },
}

def source_uniform_contract_supported(effect_id: str, shader_source: str) -> bool:
    shader_source = strip_glsl_comments(shader_source)
    expected = SOURCE_UNIFORM_RUNTIME_CONTRACTS.get(effect_id)
    if expected is None:
        return not re.search(r"\buniform\b", shader_source)
    declarations = re.findall(
        r"\buniform\s+(float|int|bool|vec2)\s+([A-Za-z_]\w*)\s*;",
        shader_source,
    )
    actual = {name: kind for kind, name in declarations}
    return actual == expected and len(declarations) == len(expected)


def is_auto_gles_candidate(
    source_stage: str,
    source_impl: str,
    pass_count: int,
    xml_root: ET.Element | None,
    shader_source: str,
    effect_id: str = "",
) -> bool:
    """Conservative structural gate for one-input, one-pass GLES3 image shaders."""
    if source_stage != "image" or source_impl != "glsl" or pass_count != 0 or not shader_source:
        return False
    shader_source = normalize_sautopaint_layer_origin(effect_id, shader_source)
    shader_source = normalize_gles_host_symbols(strip_glsl_comments(shader_source))
    # Some catalogue rows are tagged as image effects but embed vertex-stage code.
    # The Android renderer currently compiles only fragment-stage image shaders.
    if is_vertex_stage_shader_source(shader_source):
        return False
    if xml_root is None or xml_root.get("catalog", "true").strip().lower() == "false":
        return False
    params_node = xml_root.find("params") if xml_root is not None else None
    nodes = list(params_node) if params_node is not None else []
    textures = [node for node in nodes if node.tag.lower() == "texture"]
    controls = [
        node for node in nodes
        if node.tag.lower() not in ("texture", "section", "tip")
    ]
    texture_ids = single_pass_runtime_texture_ids(textures, effect_id, shader_source)
    if texture_ids is None:
        return False
    if any(node.tag.lower() not in GLSL_CONTROL_UNIFORMS for node in controls):
        return False
    ids = [node.get("id") for node in controls]
    if any(not ident or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) for ident in ids):
        return False
    if len(set(ids)) != len(ids):
        return False
    # This runtime generates the host and parameter uniform declarations itself.
    # Extension/version directives would be placed after generated precision declarations.
    if not source_uniform_contract_supported(effect_id, shader_source):
        return False
    if re.search(r"^\s*#(?:version|extension)\b", shader_source, re.MULTILINE):
        return False
    # 3D mesh vertex attributes are not present in the 2D fullscreen-quad path.
    if re.search(r"\bvs_(?:COLOR\d+|TEXCOORD[1-9]\d*)\b", shader_source):
        return False
    host_tokens = unresolved_gles_host_tokens(shader_source)
    if host_tokens - set(GLSL_HOST_UNIFORMS) - {"acScreenNorm"}:
        return False
    sampler_names = set(re.findall(r"\btexture\s*\(\s*([A-Za-z_]\w*)\s*,", shader_source))
    # Legacy helper functions may accept a sampler2D parameter and receive the
    # already-bound content sampler (for example BlurH(inputImg, uv, ...)).
    # Such local function parameters are not additional host textures.
    function_sampler_names = set(re.findall(
        r"\b[A-Za-z_]\w*\s*\([^;{}]*?\bsampler2D\s+([A-Za-z_]\w*)\s*(?=[,)])", shader_source
    ))
    if sampler_names - set(texture_ids) - function_sampler_names:
        return False
    if has_non_2d_sampler_helper_coordinate(shader_source):
        return False
    # Every declared sampler is an alias of the same 2D current-frame input.
    for texture_id in set(texture_ids) | function_sampler_names:
        for call in re.finditer(
            rf"\btexture\s*\(\s*{re.escape(texture_id)}\s*,([^;]+?)\)",
            shader_source,
        ):
            coordinate = call.group(1)
            if re.search(r"\bvec[34]\s*\(|\.(?:xyz|xyzw|zyx|xzy|yzx|yzw|wzyx)\b", coordinate):
                return False
    # Reject source globals that are not declared in the shader or XML controls.
    declared_private = set(re.findall(
        r"\b(?:float|int|uint|bool|vec[234]|ivec[234]|uvec[234]|bvec[234]|mat[234]|sampler2D)\s+(_[A-Za-z]\w*)",
        shader_source,
    ))
    macro_private = set(re.findall(r"^\s*#define\s+(_[A-Za-z]\w*)", shader_source, re.MULTILINE))
    parameter_ids = {node.get("id") for node in controls}
    unknown_private = set(re.findall(r"\b_[A-Za-z]\w*\b", shader_source)) - declared_private - macro_private - parameter_ids
    if unknown_private:
        return False
    # Some NodeVideo snippets depend on host-injected Unity matrix globals.
    if re.search(r"\bhlslcc_mtx[A-Za-z0-9_]*\b", shader_source):
        return False
    return True


def auto_gles_candidate_rejection_reason(
    source_stage: str,
    source_impl: str,
    pass_count: int,
    xml_root: ET.Element | None,
    shader_source: str,
    effect_id: str = "",
) -> str:
    """Explain why a single-pass image GLSL candidate is not in the GLES runtime."""
    if source_stage != "image" or source_impl != "glsl" or pass_count != 0 or not shader_source:
        return "not_single_pass_image_glsl"
    shader_source = normalize_gles_host_symbols(strip_glsl_comments(shader_source))
    if re.search(r"\bvertShaderInit\s*\(", shader_source):
        return "unsupported_vertex_stage_helper"
    if is_vertex_stage_shader_source(shader_source):
        return "unsupported_vertex_interface"
    if xml_root is None or xml_root.get("catalog", "true").strip().lower() == "false":
        return "missing_or_disabled_xml_catalog"
    params_node = xml_root.find("params")
    nodes = list(params_node) if params_node is not None else []
    textures = [node for node in nodes if node.tag.lower() == "texture"]
    controls = [node for node in nodes if node.tag.lower() not in ("texture", "section", "tip")]
    texture_ids = single_pass_runtime_texture_ids(textures, effect_id, shader_source)
    if texture_ids is None:
        return "texture_contract_not_content_alias_inputs"
    if any(node.tag.lower() not in GLSL_CONTROL_UNIFORMS for node in controls):
        return "unsupported_parameter_control_type"
    ids = [node.get("id") for node in controls]
    if any(not ident or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) for ident in ids):
        return "invalid_parameter_id"
    if len(set(ids)) != len(ids):
        return "duplicate_parameter_id"
    if not source_uniform_contract_supported(effect_id, shader_source):
        return "source_declares_uniforms"
    if re.search(r"^\s*#(?:version|extension)\b", shader_source, re.MULTILINE):
        return "shader_version_or_extension_directive"
    if re.search(r"\bvs_(?:COLOR\d+|TEXCOORD[1-9]\d*)\b", shader_source):
        return "mesh_vertex_attribute_dependency"
    host_tokens = unresolved_gles_host_tokens(shader_source)
    if host_tokens - set(GLSL_HOST_UNIFORMS) - {"acScreenNorm"}:
        return "unsupported_host_uniform"
    sampler_names = set(re.findall(r"\btexture\s*\(\s*([A-Za-z_]\w*)\s*,", shader_source))
    function_sampler_names = set(re.findall(
        r"\b[A-Za-z_]\w*\s*\([^;{}]*?\bsampler2D\s+([A-Za-z_]\w*)\s*(?=[,)])", shader_source
    ))
    if sampler_names - set(texture_ids) - function_sampler_names:
        return "undeclared_external_sampler"
    if has_non_2d_sampler_helper_coordinate(shader_source):
        return "unsupported_texture_coordinate_shape"
    for texture_id in set(texture_ids) | function_sampler_names:
        for call in re.finditer(
            rf"\btexture\s*\(\s*{re.escape(texture_id)}\s*,([^;]+?)\)",
            shader_source,
        ):
            if re.search(r"\bvec[34]\s*\(|\.(?:xyz|xyzw|zyx|xzy|yzx|yzw|wzyx)\b", call.group(1)):
                return "unsupported_texture_coordinate_shape"
    declared_private = set(re.findall(
        r"\b(?:float|int|uint|bool|vec[234]|ivec[234]|uvec[234]|bvec[234]|mat[234]|sampler2D)\s+(_[A-Za-z]\w*)",
        shader_source,
    ))
    macro_private = set(re.findall(r"^\s*#define\s+(_[A-Za-z]\w*)", shader_source, re.MULTILINE))
    parameter_ids = {node.get("id") for node in controls}
    unknown_private = set(re.findall(r"\b_[A-Za-z]\w*\b", shader_source)) - declared_private - macro_private - parameter_ids
    if unknown_private:
        return "unknown_private_symbol"
    if re.search(r"\bhlslcc_mtx[A-Za-z0-9_]*\b", shader_source):
        return "unity_matrix_dependency"
    return "unknown_gles_candidate_rejection"


def is_auto_gles_multipass_candidate(
    effect_id: str,
    source_stage: str,
    source_impl: str,
    pass_count: int,
    xml_root: ET.Element | None,
    shader_source: str,
) -> bool:
    """Strict adapter gate for bounded 2–16-pass GLES chains with selected layer inputs."""
    if (
        source_stage != "image"
        or source_impl != "glsl"
        or pass_count < 2
        or pass_count > 16
        or not shader_source
        or xml_root is None
        or xml_root.get("catalog", "true").strip().lower() == "false"
    ):
        return False

    shader_source = normalize_gles_host_symbols(strip_glsl_comments(shader_source))
    params_node = xml_root.find("params")
    nodes = list(params_node) if params_node is not None else []
    textures = [node for node in nodes if node.tag.lower() == "texture"]
    controls = [
        node for node in nodes
        if node.tag.lower() not in ("texture", "section", "tip")
    ]
    if len(textures) < 2:
        return False

    texture_ids = [node.get("id", "") for node in textures]
    if (
        len(set(texture_ids)) != len(texture_ids)
        or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) for ident in texture_ids)
    ):
        return False
    input_nodes = [node for node in textures if node.get("id") == "inputImg"]
    layer_nodes = [
        node for node in textures
        if node.get("id") != "inputImg" and texture_source_type(node) == "layer"
    ]
    buffer_nodes = [
        node for node in textures
        if node.get("id") != "inputImg" and texture_source_type(node) == "buffer"
    ]
    if len(input_nodes) != 1 or texture_source_type(input_nodes[0]) != "content":
        return False
    # The bounded multipass GLES host may bind supported explicit layer inputs
    # alongside the main content frame and renderer-owned intermediate buffers.
    # Reject unsupported external resources using the per-texture contract below;
    # do not reject a valid layer input merely because it is not an FBO target.
    if len(buffer_nodes) + len(layer_nodes) != len(textures) - 1 or not buffer_nodes:
        return False

    # The executor supports one content input, validated layer inputs supplied
    # through the selected-layer bridge, and bounded scaled/fixed-size intermediate
    # buffers. Unsupported layer metadata, history/comp/backdrop, external files,
    # cubemaps, formats, and MRT remain blocked.
    allowed_buffer_attrs = {
        "id", "src", "srcType", "scale", "downsample", "width", "height",
        "filter", "precision", "label", "group", "empty",
    }
    for node in textures:
        if node.get("src") and node.get("srcType") and node.get("src") != node.get("srcType"):
            return False
        if node in layer_nodes:
            if not is_supported_layer_texture(node):
                return False
        elif set(node.attrib) - allowed_buffer_attrs:
            return False
    try:
        if texture_runtime_scale(input_nodes[0]) != 1.0:
            return False
        if texture_runtime_dimensions(input_nodes[0]) != (0, 0):
            return False
        texture_scales = {
            node.get("id", ""): texture_runtime_scale(node)
            for node in buffer_nodes
        }
        for node in input_nodes + buffer_nodes:
            texture_runtime_dimensions(node)
            texture_runtime_filter(node)
            texture_runtime_requires_float(node)
        for node in layer_nodes:
            texture_runtime_filter(node)
            texture_runtime_requires_float(node)
    except (ValueError, TypeError):
        return False

    passes_node = xml_root.find("passes")
    pass_nodes = list(passes_node) if passes_node is not None else []
    if len(pass_nodes) < 2 or len(pass_nodes) != pass_count:
        return False
    allowed_pass_attrs = {"target", "skipIfZero", "skipIfEqual", "skipIfDifferent"}
    if any(set(node.attrib) - allowed_pass_attrs for node in pass_nodes):
        return False
    buffer_ids = {node.get("id") for node in buffer_nodes}
    pass_targets = []
    for index, pass_node in enumerate(pass_nodes):
        targets = [
            value.strip() for value in (pass_node.get("target") or "").split(",")
            if value.strip()
        ]
        if len(targets) > 1:
            return False
        target = targets[0] if targets else ""
        if index == len(pass_nodes) - 1:
            if target:
                return False
        elif target not in buffer_ids:
            return False
        pass_targets.append(target)
    if set(pass_targets[:-1]) != buffer_ids:
        return False
    if any(node.tag.lower() not in GLSL_CONTROL_UNIFORMS for node in controls):
        return False
    control_ids = [node.get("id") for node in controls]
    if (
        any(not ident or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) for ident in control_ids)
        or len(set(control_ids)) != len(control_ids)
    ):
        return False

    if "acPass" not in shader_source:
        return False
    if re.search(r"\buniform\b", shader_source):
        return False
    if re.search(r"^\s*#(?:version|extension)\b", shader_source, re.MULTILINE):
        return False
    if re.search(r"\bvs_(?:COLOR\d+|TEXCOORD[1-9]\d*)\b", shader_source):
        return False
    if re.search(r"\bhlslcc_mtx[A-Za-z0-9_]*\b", shader_source):
        return False
    if re.search(r"\b(?:samplerCube|sampler2DArray|imageStore|imageLoad)\b", shader_source):
        return False

    host_tokens = unresolved_gles_host_tokens(shader_source)
    if host_tokens - set(GLSL_HOST_UNIFORMS) - {"acScreenNorm"}:
        return False
    sampler_calls = set(re.findall(
        r"\b(?:texture|textureLod|textureGrad|textureGather|texelFetch|textureSize)\s*\(\s*([A-Za-z_]\w*)\s*,",
        shader_source,
    ))
    # GLSL permits sampler parameters on helper functions; those are not
    # additional textures. All actual texture() calls must resolve to one of
    # the declared textures or one of these explicitly declared sampler inputs.
    sampler_parameter_names = re.findall(
        r"(?:\(|,)\s*(?:in\s+)?sampler2D\s+([A-Za-z_]\w*)\s*(?=[,)])",
        shader_source,
    )
    sampler_type_count = len(re.findall(r"\bsampler2D\b", shader_source))
    if sampler_type_count != len(sampler_parameter_names):
        return False
    allowed_sampler_names = set(texture_ids) | set(sampler_parameter_names)
    if not sampler_calls or sampler_calls - allowed_sampler_names:
        return False
    for sampler_name in texture_ids:
        for call in re.finditer(
            rf"\b(?:texture|textureLod|textureGrad|textureGather|texelFetch)\s*\(\s*{re.escape(sampler_name)}\s*,([^;]+?)\)",
            shader_source,
        ):
            coordinate = call.group(1)
            if re.search(r"\bvec[34]\s*\(|\.(?:xyz|xyzw|zyx|xzy|yzx|yzw|wzyx)\b", coordinate):
                return False

    declared_private = set(re.findall(
        r"\b(?:float|int|uint|bool|vec[234]|ivec[234]|uvec[234]|bvec[234]|mat[234])\s+(_[A-Za-z]\w*)",
        shader_source,
    ))
    macro_private = set(re.findall(r"^\s*#define\s+(_[A-Za-z]\w*)", shader_source, re.MULTILINE))
    unknown_private = (
        set(re.findall(r"\b_[A-Za-z]\w*\b", shader_source))
        - declared_private - macro_private - set(control_ids)
    )
    if unknown_private:
        return False
    return True


PARAM_LABELS = {
    "amount": "强度", "intensity": "强度", "opacity": "不透明度",
    "blend": "混合", "radius": "半径", "size": "大小", "scale": "缩放",
    "angle": "角度", "rotation": "旋转", "speed": "速度", "time": "时间",
    "progress": "进度", "threshold": "阈值", "blur": "模糊", "brightness": "亮度",
    "contrast": "对比度", "saturation": "饱和度", "hue": "色相",
    "strength": "强度", "width": "宽度", "height": "高度",
    "center": "中心", "position": "位置", "color": "颜色",
    "tint": "着色", "seed": "随机种子", "quality": "质量",
    "iterations": "迭代次数",
}

def rust_raw(value: str) -> str:
    for count in range(1, 12):
        marker = "#" * count
        if f'"{marker}' not in value:
            return f'r{marker}"{value}"{marker}'
    raise ValueError("could not quote Rust raw string")

def norm(value: str) -> str:
    return "".join(ch.lower() for ch in value if ch.isalnum())

def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "other"

def number(value: str | None, fallback: float) -> float:
    if value is None or value.strip() == "":
        return fallback
    result = float(value.strip().replace(",", "."))
    if not math.isfinite(result):
        raise ValueError("non-finite numeric parameter")
    return result

def rust_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)

def parse_color(value: str | None) -> list[float]:
    raw = (value or "#FFFFFF").strip().lstrip("#")
    if len(raw) == 8:  # Source notation: #AARRGGBB.
        alpha, red, green, blue = raw[:2], raw[2:4], raw[4:6], raw[6:8]
    elif len(raw) == 6:
        red, green, blue, alpha = raw[:2], raw[2:4], raw[4:6], "FF"
    else:
        raise ValueError("unsupported color literal")
    return [int(red, 16) / 255.0, int(green, 16) / 255.0,
            int(blue, 16) / 255.0, int(alpha, 16) / 255.0]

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

def add_sblurmocurves_endpoint_controls(effect_id: str, xml_root: ET.Element | None, shader_source: str) -> list[str]:
    """Expose independent end-of-shutter controls required by the S_BlurMoCurves shader.

    The bundled XML snapshot contains the start controls but the shader consumes
    matching *Fim uniforms for the shutter end. Clone the source control schema,
    including bounds/defaults, while giving every endpoint its own parameter ID
    and localized label. This preserves real start/end motion instead of aliasing
    the end values to the start values.
    """
    if effect_id != "nova.effect.sblurmocurves" or xml_root is None:
        return []
    params = xml_root.find("params")
    if params is None:
        raise ValueError(f"{effect_id}: missing params node for shutter endpoint controls")

    endpoint_specs = (
        ("centerFim", "center", "中心（结束）"),
        ("zDistFim", "zDist", "缩放距离（结束）"),
        ("rotateFim", "rotate", "旋转角度（结束）"),
        ("shiftXFim", "shiftX", "水平偏移（结束）"),
        ("shiftYFim", "shiftY", "垂直偏移（结束）"),
    )
    by_id = {
        node.get("id"): node
        for node in list(params)
        if node.get("id")
    }
    added: list[str] = []
    for endpoint_id, start_id, label in endpoint_specs:
        if not re.search(rf"\b{re.escape(endpoint_id)}\b", shader_source):
            continue
        if endpoint_id in by_id:
            continue
        source = by_id.get(start_id)
        if source is None or source.tag.lower() not in ("point", "slider", "spinner", "float"):
            raise ValueError(
                f"{effect_id}: cannot create {endpoint_id}; native start control {start_id} is missing"
            )
        attrs = dict(source.attrib)
        attrs["id"] = endpoint_id
        attrs["label"] = label
        attrs["label-en"] = label
        clone = ET.SubElement(params, source.tag, attrs)
        by_id[endpoint_id] = clone
        added.append(endpoint_id)
    return added


def parse_param(node: ET.Element):
    tag = node.tag.lower()
    ident = node.get("id")
    if not ident or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident):
        raise ValueError("invalid parameter id")
    label = node.get("label-en") or node.get("label") or PARAM_LABELS.get(norm(ident), ident)
    group = node.get("group")
    if group:
        label = f"{group} · {label}"
    if tag in ("slider", "spinner", "float"):
        default = number(node.get("default", node.get("value")), 0.0)
        low = number(node.get("min"), min(default - 100.0, 0.0))
        high = number(node.get("max"), max(default + 100.0, 100.0))
        if low >= high:
            raise ValueError("invalid slider range")
        step = abs(number(node.get("step"), 0.01)) or 0.01
        decimals = min(5, max(0, int(round(-math.log10(step))))) if step > 0 else 3
        return [{"id": ident, "name": label, "type": "slider",
                 "default": min(max(default, low), high), "min": low,
                 "max": high, "decimals": decimals}]
    if tag in ("switch",):
        default = node.get("default", "false").strip().lower() in ("1", "true", "yes")
        return [{"id": ident, "name": label, "type": "checkbox", "default": default}]
    if tag == "selector":
        options = parse_options(node)
        if not options:
            raise ValueError("selector has no options")
        raw = node.get("default", "0")
        try:
            default = int(raw)
        except ValueError:
            default = next((i for i, option in enumerate(options) if option == raw), 0)
        return [{"id": ident, "name": label, "type": "popup",
                 "options": options, "default": min(max(default, 0), len(options)-1)}]
    if tag == "point":
        return [{"id": ident, "name": label, "type": "point",
                 "default": [number(node.get("defaultX"), 0.5),
                             number(node.get("defaultY"), 0.5)]}]
    if tag == "color":
        return [{"id": ident, "name": label, "type": "color",
                 "default": parse_color(node.get("default", node.get("color")))}]
    if tag == "hue-disc":
        raw = node.get("default")
        if raw is None or not raw.strip():
            defaults = [0.0, 1.0, 0.0]
        else:
            parts = [part for part in re.split(r"[\s,;]+", raw.strip()) if part]
            if len(parts) != 3:
                raise ValueError("hue-disc default must contain hue, saturation, and strength")
            defaults = [number(part, 0.0) for part in parts]
        ranges = ((0.0, 360.0), (0.0, 1.0), (-1.0, 1.0))
        suffixes = ("色相", "饱和度", "强度")
        return [
            {
                "id": f"{ident}_{axis}",
                "name": f"{label} {suffix}",
                "type": "slider",
                "default": min(max(value, low), high),
                "min": low,
                "max": high,
                "decimals": 2 if index else 1,
            }
            for index, (axis, suffix, value, (low, high)) in enumerate(zip(
                ("hue", "saturation", "strength"), suffixes, defaults, ranges
            ))
        ]
    if tag in ("xyz", "orient"):
        defaults = [number(node.get("defaultX"), 0.0),
                    number(node.get("defaultY"), 0.0),
                    number(node.get("defaultZ"), 0.0)]
        low, high = (-180.0, 180.0) if tag == "orient" else (-10000.0, 10000.0)
        return [
            {"id": f"{ident}_{axis}", "name": f"{label} {axis.upper()}",
             "type": "slider", "default": min(max(default, low), high),
             "min": low, "max": high, "decimals": 3}
            for axis, default in zip(("x", "y", "z"), defaults)
        ]
    raise ValueError(f"unsupported control tag {tag}")

def main() -> int:
    if len(sys.argv) != 3:
        print("usage: build_nova_effect_runtime.py <archive.zip> <out-dir>", file=sys.stderr)
        return 2
    archive_path = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]).resolve()
    out.mkdir(parents=True, exist_ok=True)

    catalog_only_manifests: list[str] = []
    runnable_manifests: list[str] = []
    runnable_definitions: list[str] = []
    runnable_renderer_functions: list[str] = []
    runnable_source_ids: list[str] = []
    runnable_multipass_source_ids: list[str] = []
    native_renderer_source_ids: list[str] = []
    single_pass_rejection_counts: dict[str, int] = {}
    single_pass_rejection_ids: dict[str, list[str]] = {}
    shared_entries: list[dict] = []
    excluded_controllers: list[dict] = []
    execution_plan: list[dict] = []
    execution_groups: dict[str, int] = {}
    skipped: dict[str, int] = {}
    seen_ids: set[str] = set()
    seen_keys: set[str] = set()

    with zipfile.ZipFile(archive_path) as archive:
        catalog = json.loads(archive.read("effects_catalog.json"))
        for item in catalog:
            effect_id = item.get("id", "")
            native_renderer_already_registered = effect_id in NATIVE_RENDERED_SOURCE_IDS
            source_category = (item.get("category") or "").strip().lower()
            # The six expressao helpers are parameter/expression controls whose descriptions explicitly say they draw nothing.
            if source_category == "expressao":
                excluded_controllers.append({
                    "id": effect_id,
                    "name": item.get("name_en") or item.get("name") or effect_id,
                })
                continue
            try:
                if not effect_id or effect_id.startswith("ec.") or not re.fullmatch(r"[A-Za-z0-9._-]+", effect_id):
                    raise ValueError("invalid or reserved effect id")
                if effect_id in seen_ids:
                    raise ValueError("duplicate source effect id")
                seen_ids.add(effect_id)

                params = []
                seen_params = set()
                xml_name = item.get("file")
                xml_root = None
                shader_source = ""
                pass_count = 0
                if xml_name:
                    try:
                        xml_root = ET.fromstring(archive.read("effects_xml/" + xml_name))
                        shader_source = (xml_root.findtext("shader") or "").strip()
                        shader_source = normalize_sautopaint_layer_origin(effect_id, shader_source)
                        add_sblurmocurves_endpoint_controls(effect_id, xml_root, shader_source)
                        if shader_source:
                            shader_source = normalize_gles_reserved_identifiers(shader_source)
                            shader_source = normalize_gles_host_symbols(shader_source)
                            shader_source = normalize_nodevideo_viewport_ratio(shader_source)
                            shader_source = normalize_reorient_sphere_orientation(shader_source, xml_root)
                        # Delete only provably dead buffer prepasses. These passes are
                        # never referenced by the shader and have no nested effect/blend side effects.
                        prune_unreferenced_pass_buffers(
                            (item.get("stage") or "image").strip().lower(),
                            (item.get("impl") or "none").strip().lower(),
                            xml_root,
                            shader_source,
                        )
                        passes_node = xml_root.find("passes")
                        pass_count = len(list(passes_node)) if passes_node is not None else 0
                        # Normalize only the single-pass, one-content-input contract.
                        # Never rewrite intermediate-buffer or multipass sampler calls here.
                        if pass_count == 0:
                            params_for_textures = xml_root.find("params")
                            texture_inputs = [
                                node for node in (list(params_for_textures) if params_for_textures is not None else [])
                                if node.tag.lower() == "texture"
                            ]
                            alias_ids = single_pass_runtime_texture_ids(texture_inputs, effect_id, shader_source)
                            if alias_ids is not None:
                                shader_source = normalize_single_pass_gles_shader_source(
                                    shader_source, set(alias_ids)
                                )
                        params_node = xml_root.find("params")
                        for node in list(params_node) if params_node is not None else []:
                            if node.tag.lower() not in KNOWN_PARAM_TAGS:
                                continue
                            try:
                                parsed = parse_param(node)
                            except (ValueError, KeyError, TypeError):
                                continue
                            for param in parsed:
                                if effect_id == CITY_SDF_SOURCE_ID:
                                    param["name"] = CITY_SDF_PARAM_LABELS.get(param["id"], param["name"])
                                    if param["id"] == "placeLayer":
                                        param["options"] = ["关闭", "开启"]
                                if param["id"] in seen_params:
                                    continue
                                seen_params.add(param["id"])
                                params.append(param)
                                if len(params) >= 256:
                                    break
                            if len(params) >= 256:
                                break
                    except (KeyError, ET.ParseError, UnicodeDecodeError):
                        pass

                source_name = (
                    "三维城市"
                    if effect_id == CITY_SDF_SOURCE_ID
                    else item.get("name_en") or item.get("name") or effect_id
                )
                raw_category = (item.get("category") or "other").strip().lower()
                source_stage = (item.get("stage") or "image").strip().lower()
                source_impl = (item.get("impl") or "none").strip().lower()
                category_label = "Nova · " + CATEGORY_ZH.get(raw_category, "其他效果")
                if source_impl == "glsl" and source_stage == "image" and pass_count <= 1 and shader_source:
                    execution_class = "glsl_image_single_pass_candidates"
                elif source_impl == "glsl" and source_stage == "image" and pass_count > 1 and shader_source:
                    execution_class = "glsl_image_multipass"
                elif source_impl == "glsl":
                    execution_class = "glsl_special_stage"
                elif source_impl == "js":
                    execution_class = "javascript_runtime_needed"
                else:
                    execution_class = "no_implementation"
                execution_groups[execution_class] = execution_groups.get(execution_class, 0) + 1
                execution_plan.append({
                    "source_id": effect_id,
                    "name": source_name,
                    "stage": source_stage,
                    "implementation": source_impl,
                    "pass_count": pass_count,
                    "has_shader": bool(shader_source),
                    "parameter_count": len(params),
                    "execution_class": execution_class,
                })
                key = "nova-" + slug(effect_id)
                if key in seen_keys:
                    import hashlib
                    key += "-" + hashlib.sha1(effect_id.encode("utf-8")).hexdigest()[:8]
                seen_keys.add(key)
                display_name = (
                    "三维城市（环境映射）"
                    if effect_id == CITY_SDF_SOURCE_ID
                    else f"Nova · {source_name} ({effect_id.split('.')[-1]})"
                )
                manifest = {
                    "api": 1,
                    "id": NATIVE_SOURCE_ID_OVERRIDES.get(effect_id, "nova." + key[5:]),
                    "name": display_name,
                    "category": category_label,
                    "version": "catalogue",
                    "author": "Nova effect catalogue metadata",
                    "description": ("需要添加到调整图层；此效果读取效果栈之前的下方合成画面。" if effect_requires_composition_input(xml_root) else "已收录到统一目录；渲染后端尚待单独授权实现与验证。"),
                    "params": params,
                }
                if len({p["id"] for p in params}) != len(params):
                    raise ValueError("duplicate parameter id")

                manifest_json = json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))
                is_single_pass_runtime = (
                    not native_renderer_already_registered
                    and is_auto_gles_candidate(
                        source_stage, source_impl, pass_count, xml_root, shader_source,
                        effect_id=effect_id,
                    )
                )
                is_multipass_runtime = (
                    not native_renderer_already_registered
                    and is_auto_gles_multipass_candidate(
                        effect_id, source_stage, source_impl, pass_count, xml_root, shader_source
                    )
                )
                if (
                    execution_class == "glsl_image_single_pass_candidates"
                    and effect_id not in RUNNABLE_SOURCE_IDS
                    and not is_single_pass_runtime
                ):
                    rejection_reason = auto_gles_candidate_rejection_reason(
                        source_stage, source_impl, pass_count, xml_root, shader_source,
                        effect_id=effect_id,
                    )
                    single_pass_rejection_counts[rejection_reason] = single_pass_rejection_counts.get(rejection_reason, 0) + 1
                    single_pass_rejection_ids.setdefault(rejection_reason, []).append(effect_id)
                if effect_id in RUNNABLE_SOURCE_IDS or is_single_pass_runtime or is_multipass_runtime:
                    if not shader_source or execution_class not in (
                        "glsl_image_single_pass_candidates", "glsl_image_multipass"
                    ):
                        raise ValueError(f"{effect_id}: runnable entry is not a supported image GLSL effect")
                    if is_multipass_runtime and execution_class != "glsl_image_multipass":
                        raise ValueError(f"{effect_id}: multipass entry has an unexpected execution class")
                    if not is_multipass_runtime and execution_class != "glsl_image_single_pass_candidates":
                        raise ValueError(f"{effect_id}: only the bounded GLES multipass adapter accepts multipass effects")

                    param_node = xml_root.find("params") if xml_root is not None else None
                    param_nodes = list(param_node) if param_node is not None else []
                    texture_nodes = [node for node in param_nodes if node.tag.lower() == "texture"]
                    control_nodes = [
                        node for node in param_nodes
                        if node.tag.lower() not in ("texture", "section", "tip")
                    ]
                    actual_contract = tuple(
                        f"{node.tag.lower()}:{node.get('id', '')}" for node in control_nodes
                    )
                    expected_contract = RUNNABLE_PARAM_CONTRACTS.get(effect_id, actual_contract)
                    if actual_contract != expected_contract:
                        raise ValueError(
                            f"{effect_id}: parameter contract changed; "
                            f"expected {expected_contract!r}, got {actual_contract!r}"
                        )
                    texture_scale_by_id = {}
                    texture_dimensions_by_id = {
                        node.get("id", ""): texture_runtime_dimensions(node)
                        for node in texture_nodes
                    }
                    texture_filter_by_id = {
                        node.get("id", ""): texture_runtime_filter(node)
                        for node in texture_nodes
                    }
                    texture_requires_float_by_id = {
                        node.get("id", ""): texture_runtime_requires_float(node)
                        for node in texture_nodes
                    }
                    if is_multipass_runtime:
                        input_texture_nodes = [
                            node for node in texture_nodes
                            if node.get("id") == "inputImg" and texture_source_type(node) == "content"
                        ]
                        buffer_texture_nodes = [
                            node for node in texture_nodes
                            if node.get("id") != "inputImg" and texture_source_type(node) == "buffer"
                        ]
                        layer_texture_nodes = [
                            node for node in texture_nodes
                            if node.get("id") != "inputImg" and texture_source_type(node) == "layer"
                        ]
                        if (
                            len(texture_nodes) < 2
                            or len(input_texture_nodes) != 1
                            or len(buffer_texture_nodes) + len(layer_texture_nodes) != len(texture_nodes) - 1
                            or not buffer_texture_nodes
                            or any(not is_supported_layer_texture(node) for node in layer_texture_nodes)
                        ):
                            raise ValueError(f"{effect_id}: reviewed multipass buffer/layer texture contract changed")
                        if any(
                            node.get("src") and node.get("srcType") and node.get("src") != node.get("srcType")
                            for node in texture_nodes
                        ):
                            raise ValueError(f"{effect_id}: conflicting src/srcType texture declarations")
                        texture_scale_by_id = {
                            node.get("id", ""): texture_runtime_scale(node)
                            for node in buffer_texture_nodes
                        }
                        if texture_runtime_scale(input_texture_nodes[0]) != 1.0:
                            raise ValueError(f"{effect_id}: scaled content input is not supported")
                    elif single_pass_runtime_texture_ids(texture_nodes, effect_id, shader_source) is None:
                        raise ValueError(f"{effect_id}: single-pass textures must be unique aliases of the current content frame")
                    expected_param_ids = []
                    for node in control_nodes:
                        ident = node.get("id", "")
                        if node.tag.lower() in ("xyz", "orient"):
                            expected_param_ids.extend(f"{ident}_{axis}" for axis in ("x", "y", "z"))
                        elif node.tag.lower() == "hue-disc":
                            expected_param_ids.extend(f"{ident}_{axis}" for axis in ("hue", "saturation", "strength"))
                        else:
                            expected_param_ids.append(ident)
                    if [p["id"] for p in params] != expected_param_ids:
                        raise ValueError(f"{effect_id}: parsed UI parameter list does not match its GLES uniform contract")

                    shader_source = normalize_gles_host_symbols(shader_source)
                    shader_source = normalize_gles_parameter_symbols(
                        shader_source, {node.get("id", "") for node in control_nodes}
                    )
                    declarations = []
                    uniform_rows = []
                    for texture_node in texture_nodes:
                        texture_name = texture_node.get("id")
                        declarations.append(f"uniform sampler2D {texture_name};")
                        sampler_source = runtime_texture_source(effect_id, texture_node)
                        uniform_rows.append(
                            f'UniformBinding {{ name: "{texture_name}", kind: UniformKind::Sampler2D, texture_source: Some(TextureSource::{sampler_source}), params: &[] }}'
                        )
                    for node in control_nodes:
                        control_type = node.tag.lower()
                        glsl_type, rust_kind = GLSL_CONTROL_UNIFORMS[control_type]
                        ident = node.get("id")
                        # Keep the public parameter id unchanged for the UI, but
                        # use the normalized GLSL symbol in the shader/uniform binding.
                        uniform_ident = normalize_gles_parameter_symbol(ident)
                        declarations.append(f"uniform {glsl_type} {uniform_ident};")
                        if control_type in ("xyz", "orient"):
                            vector_params = [f"{ident}_{axis}" for axis in ("x", "y", "z")]
                            params_source = ", ".join(rust_str(value) for value in vector_params)
                            uniform_rows.append(
                                f'UniformBinding {{ name: "{uniform_ident}", kind: UniformKind::Vec3, texture_source: None, params: &[{params_source}] }}'
                            )
                        elif control_type == "hue-disc":
                            vector_params = [f"{ident}_{axis}" for axis in ("hue", "saturation", "strength")]
                            params_source = ", ".join(rust_str(value) for value in vector_params)
                            uniform_rows.append(
                                f'UniformBinding {{ name: "{uniform_ident}", kind: UniformKind::Vec3, texture_source: None, params: &[{params_source}] }}'
                            )
                        else:
                            uniform_rows.append(
                                f'UniformBinding {{ name: "{uniform_ident}", kind: UniformKind::{rust_kind}, texture_source: None, params: &["{ident}"] }}'
                            )

                    # Source-declared uniforms are admitted only for exact reviewed
                    # effect contracts; never infer arbitrary host state from a GLSL name.
                    source_contract = SOURCE_UNIFORM_RUNTIME_CONTRACTS.get(effect_id, {})
                    source_kinds = {
                        "float": "Float", "int": "Int", "bool": "Bool", "vec2": "Vec2",
                    }
                    for uniform_name, source_type in source_contract.items():
                        uniform_rows.append(
                            f'UniformBinding {{ name: "{uniform_name}", kind: UniformKind::{source_kinds[source_type]}, texture_source: None, params: &[] }}'
                        )

                    host_names = [
                        name for name in GLSL_HOST_UNIFORMS
                        if re.search(rf"\b{re.escape(name)}\b", shader_source)
                    ]
                    unknown_host_uniforms = sorted(unresolved_gles_host_tokens(shader_source) - set(GLSL_HOST_UNIFORMS) - {"acScreenNorm"})
                    if unknown_host_uniforms:
                        raise ValueError(
                            f"{effect_id}: unsupported host uniforms {unknown_host_uniforms!r}"
                        )
                    for name in host_names:
                        glsl_type, rust_kind = GLSL_HOST_UNIFORMS[name]
                        declarations.append(f"uniform {glsl_type} {name};")
                        uniform_rows.append(
                            f'UniformBinding {{ name: "{name}", kind: UniformKind::{rust_kind}, texture_source: None, params: &[] }}'
                        )

                    manifest["description"] = (
                        "GLES3 双 Pass 执行入口已接入；仍需设备像素验收。"
                        if is_multipass_runtime
                        else "GLES3 单 Pass 执行入口已接入；仍需设备像素验收。"
                    )
                    manifest_json = json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))
                    shader = "\n".join([
                        "#version 300 es",
                        "precision highp float;",
                        "precision highp int;",
                        "precision highp sampler2D;",
                        "in vec2 acScreenNorm;",
                        "out vec4 fragColor;",
                        *declarations,
                        shader_source,
                        "",
                    ])
                    shader_dir = out / "nova-runnable-shaders"
                    shader_dir.mkdir(parents=True, exist_ok=True)
                    (shader_dir / (slug(effect_id) + ".frag")).write_text(shader, encoding="utf-8")

                    if is_multipass_runtime:
                        pass_nodes = list(xml_root.find("passes"))
                        pass_rows = []
                        for pass_node in pass_nodes:
                            targets = [
                                value.strip() for value in (pass_node.get("target") or "").split(",")
                                if value.strip()
                            ]
                            if len(targets) > 1:
                                raise ValueError(f"{effect_id}: multi-target FBO passes are not supported")
                            def pass_ids(attribute):
                                raw = pass_node.get(attribute, "")
                                return [value.strip() for value in re.split(r"[,|]", raw) if value.strip()]
                            # An intermediate FBO inherits the scale declared by
                            # its target texture. The final pass remains full-resolution.
                            pass_scale = texture_scale_by_id.get(targets[0], 1.0) if targets else 1.0
                            if targets and texture_dimensions_by_id.get(targets[0], (0, 0)) != (0, 0):
                                pass_scale = 1.0
                            pass_rows.append(
                                f"PassSpec {{ scale: {pass_scale!r}, "
                                f"targets: &[{', '.join(rust_str(value) for value in targets)}], "
                                f"skip_if_zero: &[{', '.join(rust_str(value) for value in pass_ids('skipIfZero'))}], "
                                f"skip_if_equal: &[{', '.join(rust_str(value) for value in pass_ids('skipIfEqual'))}], "
                                f"skip_if_different: &[{', '.join(rust_str(value) for value in pass_ids('skipIfDifferent'))}] }}"
                            )
                        pass_source = "    passes: &[\n" + "".join(f"        {row},\n" for row in pass_rows) + "    ],\n"
                        texture_rows = [
                            f'TextureSpec {{ name: {rust_str(node.get("id"))}, source: TextureSource::{runtime_texture_source(effect_id, node)}, '
                            f'scale: {texture_scale_by_id.get(node.get("id", ""), 1.0)!r}, '
                            f'width: {texture_dimensions_by_id.get(node.get("id", ""), (0, 0))[0]}, '
                            f'height: {texture_dimensions_by_id.get(node.get("id", ""), (0, 0))[1]}, '
                            f'filter: TextureFilter::{texture_filter_by_id.get(node.get("id", ""), "Default")}, '
                            f'requires_float: {str(texture_requires_float_by_id.get(node.get("id", ""), False)).lower()}, '
                            f'empty_transparent: {str(texture_uses_transparent_fallback(node)).lower()} }}'
                            for node in texture_nodes
                        ]
                        runnable_multipass_source_ids.append(effect_id)
                    else:
                        pass_source = "    passes: &[PassSpec { scale: 1.0, targets: &[], skip_if_zero: &[], skip_if_equal: &[], skip_if_different: &[] }],\n"
                        texture_rows = [
                            f'TextureSpec {{ name: {rust_str(node.get("id"))}, source: TextureSource::{runtime_texture_source(effect_id, node)}, '
                            f'scale: 1.0, width: 0, height: 0, filter: TextureFilter::Default, requires_float: false, '
                            f'empty_transparent: {str(texture_uses_transparent_fallback(node)).lower()} }}'
                            for node in texture_nodes
                        ]

                    layer_param_rows = layer_texture_param_rows(texture_nodes)
                    runnable_manifests.append(rust_raw(manifest_json))
                    runnable_definitions.append(
                        "NovaDefinition {\n"
                        f"    shader: {rust_raw(shader)},\n"
                        + pass_source
                        + "    textures: &[\n"
                        + "".join(f"        {row},\n" for row in texture_rows)
                        + "    ],\n"
                        + "    uniforms: &[\n"
                        + "".join(f"        {row},\n" for row in uniform_rows)
                        + "    ],\n"
                        + "    layer_params: &[\n"
                        + "".join(f"        {row},\n" for row in layer_param_rows)
                        + "    ],\n"
                        + "}"
                    )
                    runnable_source_ids.append(effect_id)
                    render_index = len(runnable_source_ids) - 1
                    runnable_renderer_functions.append(
                        f"fn nova_render_{render_index}(ctx: &EffectCtx, buf: Buf) -> Buf {{ render_definition({render_index}, ctx, buf) }}"
                    )
                elif native_renderer_already_registered:
                    # The native EffectCraft registry already supplies this renderer.
                    # Keep the source row in the cross-layout shared catalogue, but
                    # do not emit a duplicate Nova catalog-only/runtime manifest.
                    native_renderer_source_ids.append(effect_id)
                else:
                    catalog_only_manifests.append(rust_raw(manifest_json))

                # The shared catalogue includes pending/metadata-only rows too; do not
                # depend on texture_nodes being initialized only in the runnable branch.
                shared_param_node = xml_root.find("params") if xml_root is not None else None
                shared_texture_nodes = [
                    node for node in (list(shared_param_node) if shared_param_node is not None else [])
                    if node.tag.lower() == "texture"
                ]

                shared_entries.append({
                    "id": manifest["id"],
                    "key": key,
                    "source_id": effect_id,
                    "source_file": str(item.get("file") or ""),
                    "source_xml_id": str(item.get("decoded_id") or effect_id),
                    "source_name": source_name,
                    "name": display_name,
                    "category_id": "nova_" + slug(raw_category),
                    "category_label": category_label,
                    "source_category": raw_category,
                    "capcraft_category": category_label,
                    "source_stage": source_stage,
                    "source_implementation": source_impl,
                    "pass_count": pass_count,
                    "execution_class": execution_class,
                    "params": params,
                    "requires_adjustment_layer": effect_requires_composition_input(xml_root),
                    "layer_params": [
                        {
                            "id": node.get("id", ""),
                            "name": layer_texture_param_name(node),
                            "hidden": node.get("hidden", "").strip().lower() == "true",
                            "empty_transparent": texture_uses_transparent_fallback(node),
                        }
                        for node in shared_texture_nodes if texture_source_type(node) == "layer"
                    ],
                    "runtime_provider": (
                        "native_effectcraft" if native_renderer_already_registered
                        else "nova_gles" if (is_single_pass_runtime or is_multipass_runtime)
                        else "catalog_only"
                    ),
                    "status": "pending",
                })
            except (KeyError, ValueError, TypeError) as error:
                reason = str(error)
                skipped[reason] = skipped.get(reason, 0) + 1

    generated_runtime = [
        "// Generated by build_nova_effect_runtime.py. Do not edit.",
        "pub(super) static NOVA_RUNNABLE_MANIFESTS: &[&str] = &[",
        *[line + "," for line in runnable_manifests],
        "];",
        "pub(super) static NOVA_DEFINITIONS: &[NovaDefinition] = &[",
        *[line + "," for line in runnable_definitions],
        "];",
        *runnable_renderer_functions,
        "pub(super) static NOVA_RENDERERS: &[RenderFn] = &[",
        *[f"    nova_render_{i}," for i in range(len(runnable_renderer_functions))],
        "];",
        "",
    ]
    (out / "nova_effects_generated.rs").write_text("\n".join(generated_runtime), encoding="utf-8")
    catalog_lines = [
        "// Metadata only: render is disabled until a separately licensed native stage is added.",
        "pub(super) static NOVA_CATALOG_ONLY_MANIFESTS: &[&str] = &[",
        *[line + "," for line in catalog_only_manifests],
        "];",
        "",
    ]
    (out / "nova_catalog_only_generated.rs").write_text("\n".join(catalog_lines), encoding="utf-8")
    if len(catalog) != 1997 or len(shared_entries) != 1991 or len(excluded_controllers) != 6:
        raise SystemExit(
            "Nova source count changed: expected 1,997 catalogue rows = "
            "1,991 visual effects + six non-visual expression controls; "
            f"got {len(catalog)} / {len(shared_entries)} / {len(excluded_controllers)}; "
            f"runtime={len(runnable_manifests)}, multipass={runnable_multipass_source_ids!r}, skipped={skipped!r}"
        )
    if len(runnable_manifests) < 616 or len(runnable_multipass_source_ids) < 33:
        raise SystemExit(
            "Nova GLES runtime fell below the reviewed baseline of at least 583 single-pass + 33 multipass effects; "
            f"got total={len(runnable_manifests)}, single-pass={len(runnable_manifests) - len(runnable_multipass_source_ids)}, "
            f"multipass={len(runnable_multipass_source_ids)}"
        )
    (out / "nova-effects-catalog.json").write_text(
        json.dumps({
            "version": 1,
            "source": "Nova effects archive metadata",
            "entries": shared_entries,
            "excluded_nonvisual_controllers": excluded_controllers,
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    expected_groups = {
        "glsl_image_single_pass_candidates": 1414,
        "glsl_image_multipass": 265,
        "glsl_special_stage": 196,
        "javascript_runtime_needed": 103,
        "no_implementation": 13,
    }
    if execution_groups != expected_groups:
        raise SystemExit(f"Nova execution-class totals changed: {execution_groups!r}")
    (out / "nova-effect-execution-plan.json").write_text(
        json.dumps({
            "version": 1,
            "total_visual_effects": len(execution_plan),
            "groups": dict(sorted(execution_groups.items())),
            "effects": execution_plan,
            "notes": [
                "single-pass image GLSL rows are candidates only; they still require shader/uniform validation and pixel tests",
                "multi-pass rows require pass-target/FBO/texture binding validation",
                "special stages, JS controllers, and missing implementations need dedicated runtime adapters",
            ],
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report = {
        "archive": archive_path.name,
        "catalog_entries": len(catalog),
        "catalog_only_effects": len(catalog_only_manifests),
        "runnable_effects": len(runnable_manifests),
        "runnable_source_ids": runnable_source_ids,
        "runnable_multipass_source_ids": runnable_multipass_source_ids,
        "runnable_single_pass_effects": len(runnable_manifests) - len(runnable_multipass_source_ids),
        "runnable_multipass_effects": len(runnable_multipass_source_ids),
        "native_renderer_effects": len(native_renderer_source_ids),
        "native_renderer_source_ids": native_renderer_source_ids,
        "discoverable_effect_entries": len(shared_entries),
        "excluded_controller_effects": len(excluded_controllers),
        "excluded_controller_ids": [item["id"] for item in excluded_controllers],
        "embedded_source_shaders": len(runnable_manifests),
        "runnable_shader_files": len(runnable_manifests),
        "execution_groups": dict(sorted(execution_groups.items())),
        "single_pass_gles_rejection_counts": dict(sorted(single_pass_rejection_counts.items())),
        "single_pass_gles_rejection_ids": {key: sorted(value) for key, value in sorted(single_pass_rejection_ids.items())},
        "skipped": dict(sorted(skipped.items())),
    }
    (out / "nova-import-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Nova metadata catalogue import:", json.dumps(report, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
