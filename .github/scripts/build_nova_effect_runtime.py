# [reuse-runtime-artifacts] Reuse the five previously verified Android compatibility runtime artifacts; rebuild the APK from current source.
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

# Reviewed two-pass effects: one content texture, one same-size intermediate buffer,
# one target in pass 0, and a final pass 1. This is intentionally a pinned subset.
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
    # hue-disc remains catalog-only: its shader contract is a two-component
    # (hue, saturation) vector, while PluginParams currently stores it as a
    # scalar angle. Do not emit a broken scalar uniform until that value type
    # is represented end-to-end in the editor and renderer.
    "xyz": ("vec3", "Vec3"),
    "orient": ("vec3", "Vec3"),
}

# GLSL ES reserved words cannot be emitted as generated uniform identifiers.
# Keep the public effect parameter IDs stable and alias only the shader-side name.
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


GLSL_HOST_UNIFORMS = {
    "acScreenSize": ("vec2", "Vec2"),
    "acResolution": ("vec2", "Vec2"),
    "iResolution": ("vec2", "Vec2"),
    "acTexelSize": ("vec2", "Vec2"),
    "acTime": ("float", "Float"),
    "acAspect": ("float", "Float"),
    "acEscalaDePixel": ("float", "Float"),
    "acPass": ("int", "Int"),
    "acRascunho": ("int", "Int"),
    "acLayerSize": ("vec2", "Vec2"),
    "acLayerCenter": ("vec2", "Vec2"),
    "acLayerToScreen": ("mat4", "Mat4"),
}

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


def single_pass_content_texture_ids(textures: list[ET.Element]) -> list[str] | None:
    """Return sampler IDs when every declared input aliases the current content frame."""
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
        # The legacy one-texture path already accepted extra XML attributes.
        # For new multi-sampler and srcType-only paths, only UI labels are ignored.
        extra = set(node.attrib) - {"id", "src", "srcType", "label"}
        if len(textures) > 1 and extra:
            return None
        if source is None and extra:
            return None
    return ids


def is_auto_gles_candidate(
    source_stage: str,
    source_impl: str,
    pass_count: int,
    xml_root: ET.Element | None,
    shader_source: str,
) -> bool:
    """Conservative gate for one-pass GLES3 shaders with same-frame content aliases."""
    if source_stage != "image" or source_impl != "glsl" or pass_count != 0 or not shader_source:
        return False
    original_shader_source = shader_source
    shader_source = normalize_gles_shader_source(shader_source)
    if shader_source is None:
        return False
    # The fullscreen GLES adapter does not provide the source engine's vertex-stage
    # initialization helpers. Do not silently compile these as fragment-only effects.
    if re.search(r"\bvertShaderInit\s*\(", _mask_glsl_comments(shader_source)):
        return False
    # Keep true read-only stage varyings out of the fullscreen fragment path.
    # Writable legacy globals are normalized away by normalize_gles_shader_source.
    original_code = _mask_glsl_comments(original_shader_source)
    for match in re.finditer(
        r"\\bvarying\\s+(?:(?:lowp|mediump|highp)\\s+)?(?:mat[234]|vec[234]|float|int|bool)\\s+([A-Za-z_]\\w*)\\s*;",
        original_code,
    ):
        identifier = match.group(1)
        if not re.search(
            rf"\\b{re.escape(identifier)}\\b\\s*(?:=(?!=)|\\+=|-=|\\*=|/=|\\+\\+|--)",
            original_code[match.end():],
        ):
            return False
    if xml_root is None or xml_root.get("catalog", "true").strip().lower() == "false":
        return False
    params_node = xml_root.find("params") if xml_root is not None else None
    nodes = list(params_node) if params_node is not None else []
    textures = [node for node in nodes if node.tag.lower() == "texture"]
    texture_ids = single_pass_content_texture_ids(textures)
    controls = [
        node for node in nodes
        if node.tag.lower() not in ("texture", "section", "tip")
    ]
    if texture_ids is None:
        return False
    if any(node.tag.lower() not in GLSL_CONTROL_UNIFORMS for node in controls):
        return False
    ids = [node.get("id") for node in controls]
    if any(not ident or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) for ident in ids):
        return False
    if len(set(ids)) != len(ids):
        return False
    if normalize_legacy_texture2dcv(xml_root, shader_source) is None:
        return False
    if not has_compatible_source_uniform_declarations(xml_root, shader_source):
        return False
    if re.search(r"^\s*#(?:version|extension)\b", shader_source, re.MULTILINE):
        return False
    if re.search(r"\bvs_(?:COLOR\d+|TEXCOORD[1-9]\d*)\b", shader_source):
        return False
    # The Android fullscreen quad cannot provide custom varying/attribute interfaces.
    if re.search(r"\b(?:varying|attribute)\b", shader_source):
        return False
    host_tokens = set(re.findall(r"\bac[A-Z][A-Za-z0-9_]*\b", shader_source))
    if host_tokens - set(GLSL_HOST_UNIFORMS) - {"acScreenNorm"}:
        return False
    sampler_names = set(re.findall(r"\btexture\s*\(\s*([A-Za-z_]\w*)\s*,", shader_source))
    if sampler_names - set(texture_ids):
        return False
    # All aliases resolve to the same content frame; reject non-2D sampler coordinates.
    for texture_id in texture_ids:
        for call in re.finditer(rf"\btexture\s*\(\s*{re.escape(texture_id)}\s*,([^;]+?)\)", shader_source):
            coordinate = call.group(1)
            if re.search(r"\bvec[34]\s*\(|\.(?:xyz|xyzw|zyx|xzy|yzx|yzw|wzyx)\b", coordinate):
                return False
    declared_private = set(re.findall(
        r"\b(?:float|int|uint|bool|vec[234]|ivec[234]|uvec[234]|bvec[234]|mat[234]|sampler2D)\s+(_[A-Za-z]\w*)",
        shader_source,
    ))
    macro_private = set(re.findall(r"^\s*#define\s+(_[A-Za-z]\w*)", shader_source, re.MULTILINE))
    parameter_ids = {node.get("id") for node in controls}
    unknown_private = set(re.findall(r"\b_[A-Za-z]\w*\b", shader_source)) - declared_private - macro_private - parameter_ids
    if unknown_private:
        return False
    if re.search(r"\bhlslcc_mtx[A-Za-z0-9_]*\b", shader_source):
        return False
    return True


def auto_gles_candidate_rejection_reason(
    source_stage: str,
    source_impl: str,
    pass_count: int,
    xml_root: ET.Element | None,
    shader_source: str,
) -> str:
    """Explain why a single-pass image GLSL candidate is not in the GLES runtime."""
    if source_stage != "image" or source_impl != "glsl" or pass_count != 0 or not shader_source:
        return "not_single_pass_image_glsl"
    normalized_shader = normalize_gles_shader_source(shader_source)
    if normalized_shader is None:
        return "unsupported_legacy_shader_wrapper"
    if re.search(r"\bvertShaderInit\s*\(", _mask_glsl_comments(normalized_shader)):
        return "unsupported_vertex_stage_helper"
    if xml_root is None or xml_root.get("catalog", "true").strip().lower() == "false":
        return "missing_or_disabled_xml_catalog"
    params_node = xml_root.find("params")
    nodes = list(params_node) if params_node is not None else []
    textures = [node for node in nodes if node.tag.lower() == "texture"]
    controls = [node for node in nodes if node.tag.lower() not in ("texture", "section", "tip")]
    if single_pass_content_texture_ids(textures) is None:
        return "texture_contract_not_content_alias_inputs"
    if any(node.tag.lower() not in GLSL_CONTROL_UNIFORMS for node in controls):
        return "unsupported_parameter_control_type"
    ids = [node.get("id") for node in controls]
    if any(not ident or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) for ident in ids):
        return "invalid_parameter_id"
    if len(set(ids)) != len(ids):
        return "duplicate_parameter_id"
    if not has_compatible_source_uniform_declarations(xml_root, shader_source):
        return "source_declares_uniforms"
    if re.search(r"^\s*#(?:version|extension)\b", shader_source, re.MULTILINE):
        return "shader_version_or_extension_directive"
    if re.search(r"\bvs_(?:COLOR\d+|TEXCOORD[1-9]\d*)\b", shader_source):
        return "mesh_vertex_attribute_dependency"
    if re.search(r"\b(?:varying|attribute)\b", shader_source):
        return "unsupported_vertex_interface"
    host_tokens = set(re.findall(r"\bac[A-Z][A-Za-z0-9_]*\b", shader_source))
    if host_tokens - set(GLSL_HOST_UNIFORMS) - {"acScreenNorm"}:
        return "unsupported_host_uniform"
    texture_ids = single_pass_content_texture_ids(textures) or []
    sampler_names = set(re.findall(r"\btexture\s*\(\s*([A-Za-z_]\w*)\s*,", shader_source))
    if sampler_names - set(texture_ids):
        return "undeclared_external_sampler"
    for texture_id in texture_ids:
        for call in re.finditer(rf"\btexture\s*\(\s*{re.escape(texture_id)}\s*,([^;]+?)\)", shader_source):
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
    """Strict structural adapter gate for any supported multi-pass/single-buffer GLES chain."""
    if (
        source_stage != "image"
        or source_impl != "glsl"
        or pass_count < 2
        or not shader_source
        or xml_root is None
        or xml_root.get("catalog", "true").strip().lower() == "false"
    ):
        return False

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
    buffer_nodes = [node for node in textures if node.get("id") != "inputImg"]
    if len(input_nodes) != 1 or input_nodes[0].get("src") != "content":
        return False
    if not buffer_nodes or any(node.get("src") != "buffer" for node in buffer_nodes):
        return False
    # Current FBO executor is full-resolution and has no margin/array/cubemap allocator.
    for node in textures:
        if set(node.attrib) - {"id", "src"}:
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
    if normalize_legacy_texture2dcv(xml_root, shader_source) is None:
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

    host_tokens = set(re.findall(r"\bac[A-Z][A-Za-z0-9_]*\b", shader_source))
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
        return [{"id": ident, "name": label, "type": "angle",
                 "default": number(node.get("default"), 0.0)}]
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
    single_pass_rejection_counts: dict[str, int] = {}
    single_pass_rejection_ids: dict[str, list[str]] = {}
    texture_contract_rejection_groups: dict[str, int] = {}
    texture_contract_rejection_ids: dict[str, list[str]] = {}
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
                        passes_node = xml_root.find("passes")
                        pass_count = len(list(passes_node)) if passes_node is not None else 0
                        params_node = xml_root.find("params")
                        for node in list(params_node) if params_node is not None else []:
                            if node.tag.lower() not in KNOWN_PARAM_TAGS:
                                continue
                            try:
                                parsed = parse_param(node)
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
                    except (KeyError, ET.ParseError, UnicodeDecodeError):
                        pass

                source_name = item.get("name_en") or item.get("name") or effect_id
                raw_category = (item.get("category") or "other").strip().lower()
                source_stage = (item.get("stage") or "image").strip().lower()
                source_impl = (item.get("impl") or "none").strip().lower()
                if source_impl == "glsl" and source_stage == "image" and shader_source:
                    shader_source = normalize_legacy_glsl_reserved_identifiers(shader_source)
                    normalized_shader = normalize_legacy_texture2dcv(xml_root, shader_source)
                    if normalized_shader is not None:
                        shader_source = normalized_shader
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
                display_name = f"Nova · {source_name} ({effect_id.split('.')[-1]})"
                manifest = {
                    "api": 1,
                    "id": "nova." + key[5:],
                    "name": display_name,
                    "category": category_label,
                    "version": "catalogue",
                    "author": "Nova effect catalogue metadata",
                    "description": "已收录到统一目录；渲染后端尚待单独授权实现与验证。",
                    "params": params,
                }
                if len({p["id"] for p in params}) != len(params):
                    raise ValueError("duplicate parameter id")

                manifest_json = json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))
                is_single_pass_runtime = is_auto_gles_candidate(
                    source_stage, source_impl, pass_count, xml_root, shader_source
                )
                is_multipass_runtime = is_auto_gles_multipass_candidate(
                    effect_id, source_stage, source_impl, pass_count, xml_root, shader_source
                )
                if (
                    execution_class == "glsl_image_single_pass_candidates"
                    and effect_id not in RUNNABLE_SOURCE_IDS
                    and not is_single_pass_runtime
                ):
                    rejection_reason = auto_gles_candidate_rejection_reason(
                        source_stage, source_impl, pass_count, xml_root, shader_source
                    )
                    single_pass_rejection_counts[rejection_reason] = single_pass_rejection_counts.get(rejection_reason, 0) + 1
                    single_pass_rejection_ids.setdefault(rejection_reason, []).append(effect_id)
                    if rejection_reason == "texture_contract_not_content_alias_inputs":
                        params_node = xml_root.find("params") if xml_root is not None else None
                        texture_nodes = [node for node in list(params_node) if node.tag.lower() == "texture"] if params_node is not None else []
                        source_counts: dict[str, int] = {}
                        extra_attributes: set[str] = set()
                        extra_attribute_values: dict[str, set[str]] = {}
                        for texture_node in texture_nodes:
                            source = texture_node.get("src", "<missing>")
                            source_counts[source] = source_counts.get(source, 0) + 1
                            for attribute, value in texture_node.attrib.items():
                                if attribute not in {"id", "src"}:
                                    extra_attributes.add(attribute)
                                    extra_attribute_values.setdefault(attribute, set()).add(value)
                        signature = json.dumps({
                            "texture_count": len(texture_nodes),
                            "sources": dict(sorted(source_counts.items())),
                            "extra_attributes": sorted(extra_attributes),
                            "extra_attribute_values": {
                                key: sorted(values) for key, values in sorted(extra_attribute_values.items())
                            },
                        }, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                        texture_contract_rejection_groups[signature] = texture_contract_rejection_groups.get(signature, 0) + 1
                        texture_contract_rejection_ids.setdefault(signature, []).append(effect_id)
                if effect_id in RUNNABLE_SOURCE_IDS or is_single_pass_runtime or is_multipass_runtime:
                    if not shader_source or execution_class not in (
                        "glsl_image_single_pass_candidates", "glsl_image_multipass"
                    ):
                        raise ValueError(f"{effect_id}: runnable entry is not a supported image GLSL effect")
                    if is_multipass_runtime and execution_class != "glsl_image_multipass":
                        raise ValueError(f"{effect_id}: two-pass entry has an unexpected execution class")
                    if not is_multipass_runtime and execution_class != "glsl_image_single_pass_candidates":
                        raise ValueError(f"{effect_id}: only the pinned two-pass adapter accepts multipass effects")

                    normalized_shader_source = normalize_gles_shader_source(shader_source)
                    if normalized_shader_source is None:
                        raise ValueError(f"{effect_id}: unsupported legacy shader wrapper")
                    shader_source = normalized_shader_source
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
                    if is_multipass_runtime:
                        input_texture_nodes = [
                            node for node in texture_nodes
                            if node.get("id") == "inputImg" and node.get("src") == "content"
                        ]
                        buffer_texture_nodes = [
                            node for node in texture_nodes
                            if node.get("id") != "inputImg" and node.get("src") == "buffer"
                        ]
                        if (
                            len(texture_nodes) < 2
                            or len(input_texture_nodes) != 1
                            or len(buffer_texture_nodes) != len(texture_nodes) - 1
                        ):
                            raise ValueError(f"{effect_id}: reviewed multipass buffer-texture contract changed")
                    elif single_pass_content_texture_ids(texture_nodes) is None:
                        raise ValueError(f"{effect_id}: single-pass textures must be unique aliases of the current content frame")
                    expected_param_ids = []
                    for node in control_nodes:
                        ident = node.get("id", "")
                        if node.tag.lower() in ("xyz", "orient"):
                            expected_param_ids.extend(f"{ident}_{axis}" for axis in ("x", "y", "z"))
                        else:
                            expected_param_ids.append(ident)
                    if [p["id"] for p in params] != expected_param_ids:
                        raise ValueError(f"{effect_id}: parsed UI parameter list does not match its GLES uniform contract")

                    declarations = []
                    uniform_rows = []
                    shader_identifier_aliases = {}
                    for texture_node in texture_nodes:
                        texture_name = texture_node.get("id")
                        shader_texture_name = glsl_uniform_name(texture_name)
                        shader_identifier_aliases[texture_name] = shader_texture_name
                        declarations.append(f"uniform sampler2D {shader_texture_name};")
                        uniform_rows.append(
                            f'UniformBinding {{ name: "{shader_texture_name}", kind: UniformKind::Sampler2D, texture_source: Some(TextureSource::Buffer), params: &[] }}'
                        )
                    for node in control_nodes:
                        control_type = node.tag.lower()
                        glsl_type, rust_kind = GLSL_CONTROL_UNIFORMS[control_type]
                        ident = node.get("id")
                        shader_ident = glsl_uniform_name(ident)
                        shader_identifier_aliases[ident] = shader_ident
                        declarations.append(f"uniform {glsl_type} {shader_ident};")
                        if control_type in ("xyz", "orient"):
                            vector_params = [f"{ident}_{axis}" for axis in ("x", "y", "z")]
                            params_source = ", ".join(rust_str(value) for value in vector_params)
                            uniform_rows.append(
                                f'UniformBinding {{ name: "{shader_ident}", kind: UniformKind::Vec3, texture_source: None, params: &[{params_source}] }}'
                            )
                        else:
                            uniform_rows.append(
                                f'UniformBinding {{ name: "{shader_ident}", kind: UniformKind::{rust_kind}, texture_source: None, params: &["{ident}"] }}'
                            )

                    host_names = [
                        name for name in GLSL_HOST_UNIFORMS
                        if re.search(rf"\b{re.escape(name)}\b", shader_source)
                    ]
                    unknown_host_uniforms = sorted(
                        set(re.findall(r"\bac[A-Z][A-Za-z0-9_]*\b", shader_source))
                        - set(GLSL_HOST_UNIFORMS)
                        - {"acScreenNorm"}
                    )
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

                    if not has_compatible_source_uniform_declarations(xml_root, shader_source):
                        raise ValueError(f"{effect_id}: source uniform declarations do not match the XML/host contract")
                    # Keep manifest/parameter IDs unchanged; only the GLES uniform namespace is aliased.
                    shader_source = rename_glsl_identifiers(shader_source, shader_identifier_aliases)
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
                        strip_compatible_source_uniform_declarations(shader_source),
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
                            pass_rows.append(
                                "PassSpec { scale: 1.0, "
                                f"targets: &[{', '.join(rust_str(value) for value in targets)}], "
                                f"skip_if_zero: &[{', '.join(rust_str(value) for value in pass_ids('skipIfZero'))}], "
                                f"skip_if_equal: &[{', '.join(rust_str(value) for value in pass_ids('skipIfEqual'))}], "
                                f"skip_if_different: &[{', '.join(rust_str(value) for value in pass_ids('skipIfDifferent'))}] }}"
                            )
                        pass_source = "    passes: &[\n" + "".join(f"        {row},\n" for row in pass_rows) + "    ],\n"
                        texture_rows = [
                            f'TextureSpec {{ name: {rust_str(node.get("id"))}, source: TextureSource::Buffer, scale: 1.0 }}'
                            for node in texture_nodes
                        ]
                        # Structural validation above is the allowlist: accept any archive ID
                        # whose complete texture/pass/uniform contract matches this executor.
                        runnable_multipass_source_ids.append(effect_id)
                    else:
                        pass_source = "    passes: &[PassSpec { scale: 1.0, targets: &[], skip_if_zero: &[], skip_if_equal: &[], skip_if_different: &[] }],\n"
                        texture_rows = [
                            f'TextureSpec {{ name: {rust_str(node.get("id"))}, source: TextureSource::Buffer, scale: 1.0 }}'
                            for node in texture_nodes
                        ]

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
                        + "}"
                    )
                    runnable_source_ids.append(effect_id)
                    render_index = len(runnable_source_ids) - 1
                    runnable_renderer_functions.append(
                        f"fn nova_render_{render_index}(ctx: &EffectCtx, buf: Buf) -> Buf {{ render_definition({render_index}, ctx, buf) }}"
                    )
                else:
                    catalog_only_manifests.append(rust_raw(manifest_json))

                shared_entries.append({
                    "id": manifest["id"],
                    "key": key,
                    "source_id": effect_id,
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
            "Nova GLES runtime fell below the reviewed baseline of 583 single-pass + 33 multipass effects; "
            f"got total={len(runnable_manifests)}, single-pass={len(runnable_manifests) - len(runnable_multipass_source_ids)}, "
            f"multipass={len(runnable_multipass_source_ids)}, runnable_ids={runnable_source_ids!r}, skipped={skipped!r}"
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
        "glsl_image_single_pass_candidates": 1412,
        "glsl_image_multipass": 267,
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
        "discoverable_effect_entries": len(catalog_only_manifests) + len(runnable_manifests),
        "excluded_controller_effects": len(excluded_controllers),
        "excluded_controller_ids": [item["id"] for item in excluded_controllers],
        "embedded_source_shaders": len(runnable_manifests),
        "runnable_shader_files": len(runnable_manifests),
        "execution_groups": dict(sorted(execution_groups.items())),
        "single_pass_gles_rejection_counts": dict(sorted(single_pass_rejection_counts.items())),
        "single_pass_gles_rejection_ids": {key: sorted(value) for key, value in sorted(single_pass_rejection_ids.items())},
        "texture_contract_rejection_groups": dict(sorted(texture_contract_rejection_groups.items())),
        "texture_contract_rejection_ids": {key: sorted(value) for key, value in sorted(texture_contract_rejection_ids.items())},
        "skipped": dict(sorted(skipped.items())),
    }
    (out / "nova-import-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Nova metadata catalogue import:", json.dumps({
        "catalog_entries": report["catalog_entries"],
        "visual_effect_entries": report["discoverable_effect_entries"],
        "runnable_effects": report["runnable_effects"],
        "single_pass": report["runnable_single_pass_effects"],
        "multi_pass": report["runnable_multipass_effects"],
        "catalog_only": report["catalog_only_effects"],
        "excluded_nonvisual_controls": report["excluded_controller_effects"],
        "execution_groups": report["execution_groups"],
    }, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
