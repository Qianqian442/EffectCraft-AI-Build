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
    "slider", "spinner", "selector", "switch", "checkbox", "point", "color",
    "xyz", "orient", "float", "hue-disc",
}
DISPLAY_SOURCE_TAG = r"(?:Nova|开源|第三方|移植|版权|授权|来源|open[\s-]*source|third[\s-]*party|ported|copyright|licen[cs]e)"
DISPLAY_BRACKET_PREFIX = re.compile(rf"^\s*[\(\[（【]\s*{DISPLAY_SOURCE_TAG}\s*[\)\]）】]\s*", re.IGNORECASE)
DISPLAY_BRACKET_SUFFIX = re.compile(rf"\s*[\(\[（【]\s*{DISPLAY_SOURCE_TAG}\s*[\)\]）】]\s*$", re.IGNORECASE)
DISPLAY_PREFIX = re.compile(rf"^\s*{DISPLAY_SOURCE_TAG}\s*(?:[·:：|—–-]\s*|\s+)", re.IGNORECASE)
DISPLAY_SUFFIX = re.compile(rf"\s*[·:：|—–-]\s*{DISPLAY_SOURCE_TAG}\s*$", re.IGNORECASE)


def clean_effect_display_label(value: object, fallback: str | None = None) -> str:
    """Remove provenance badges from a user-facing effect name/category, not from IDs."""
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


def texture_catalog_metadata(
    xml_root: ET.Element | None,
    archive_members_by_basename: dict[str, list[str]] | None = None,
) -> list[dict]:
    """Preserve the complete source texture contract and resolve bundled image references."""
    if xml_root is None:
        return []
    params = xml_root.find("params")
    nodes = [
        node for node in list(params) if node.tag.lower() == "texture"
    ] if params is not None else []
    result: list[dict] = []
    for node in nodes:
        ident = str(node.get("id") or "")
        source = texture_source_type(node) or "unknown"
        item: dict[str, object] = {
            "id": ident,
            "source": source,
            "attributes": dict(node.attrib),
        }
        try:
            item["scale"] = texture_runtime_scale(node)
            item["dimensions"] = list(texture_runtime_dimensions(node))
            item["filter"] = texture_runtime_filter(node)
            item["requires_float"] = texture_runtime_requires_float(node)
        except (ValueError, TypeError) as error:
            item["metadata_error"] = str(error)

        refs: list[str] = []
        for raw in (node.get("files"), node.get("file"), node.get("src")):
            if not raw:
                continue
            for value in re.split(r"[|;,]", raw):
                value = value.strip().replace("\\", "/")
                if value and value not in {"image", "content", "buffer", "layer", "comp", "history", "state", "video", "audio", "mask"} and value not in refs:
                    refs.append(value)
        assets: list[dict] = []
        for ref_name in refs:
            normalized = ref_name.lstrip("./")
            basename = normalized.rsplit("/", 1)[-1]
            candidates: list[str] = []
            for prefix in ("", "textures/", "resources/", "images/", "effects_textures/"):
                candidate = prefix + normalized
                if candidate not in candidates:
                    candidates.append(candidate)
            exact = [value for value in candidates if value in (archive_members_by_basename or {}).get("__all__", [])]
            suffix = (archive_members_by_basename or {}).get(basename, [])
            if exact:
                matches = exact
            else:
                matches = [
                    value for value in suffix
                    if value == normalized or value.endswith("/" + normalized)
                ]
                if not matches:
                    # Nova source XML often omits the image extension in
                    # <texture files="...">. Resolve extensionless references
                    # only when the archive member stem matches exactly; keep
                    # collisions ambiguous rather than guessing between assets.
                    stem = Path(basename).stem.casefold()
                    for indexed_name, indexed_members in (archive_members_by_basename or {}).items():
                        if indexed_name == "__all__":
                            continue
                        if Path(indexed_name).stem.casefold() == stem:
                            matches.extend(
                                value for value in indexed_members
                                if value == normalized or value.endswith("/" + normalized)
                                or Path(value).stem.casefold() == stem
                            )
            matches = sorted(set(matches))
            assets.append({
                "reference": ref_name,
                "matches": sorted(set(matches))[:20],
                "ambiguous": len(set(matches)) > 1,
            })
        if refs:
            item["assets"] = assets
        for key in ("label", "group", "empty", "margin", "format", "precision", "hidden"):
            if node.get(key) is not None:
                item[key] = node.get(key)
        result.append(item)
    return result


def multipass_image_asset_rejection(texture_nodes: list[ET.Element], texture_specs_by_id: dict[str, dict]) -> str | None:
    """Return a reason when a multipass image sampler cannot be bound to one safe PNG."""
    for node in texture_nodes:
        if texture_source_type(node) != "image":
            continue
        ident = str(node.get("id") or "")
        spec = texture_specs_by_id.get(ident, {})
        assets = spec.get("assets", [])
        if (
            len(assets) != 1
            or assets[0].get("ambiguous")
            or not assets[0].get("staged_file")
            or Path(str(assets[0]["staged_file"])).suffix.lower() != ".png"
            or not (1 <= int(assets[0].get("width", 0)) <= 2048)
            or not (1 <= int(assets[0].get("height", 0)) <= 2048)
            or int(assets[0].get("width", 0)) * int(assets[0].get("height", 0)) > 4 * 1024 * 1024
        ):
            return f"image texture {ident!r} has no unique bounded PNG asset"
    return None


def materialize_texture_assets(
    archive: zipfile.ZipFile,
    texture_specs: list[dict],
    output_dir: Path,
    source_id: str,
) -> None:
    """Decode and stage uniquely resolved images as bounded, orientation-correct PNGs."""
    import hashlib
    from io import BytesIO

    from PIL import Image, ImageOps

    target_dir = output_dir / "nova-texture-assets"
    target_dir.mkdir(parents=True, exist_ok=True)
    for texture in texture_specs:
        if texture.get("source") != "image":
            continue
        for asset in texture.get("assets", []):
            matches = asset.get("matches", [])
            if asset.get("ambiguous") or len(matches) != 1:
                continue
            archive_path = str(matches[0])
            suffix = Path(archive_path).suffix.lower()
            if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}:
                asset["staging_error"] = "unsupported_image_extension"
                continue
            try:
                raw = archive.read(archive_path)
                if not raw or len(raw) > 8 * 1024 * 1024:
                    raise ValueError("image_asset_size_out_of_bounds")
                with Image.open(BytesIO(raw)) as source:
                    source.load()
                    width, height = source.size
                    if width <= 0 or height <= 0 or width > 2048 or height > 2048 or width * height > 4 * 1024 * 1024:
                        raise ValueError("image_asset_dimensions_out_of_bounds")
                    # Keep the source pixel matrix and native dimensions exactly.
                    # Texture assets are sampled data, not EXIF-oriented photos.
                    rgba = source.convert("RGBA")
                    encoded = BytesIO()
                    save_options = {"format": "PNG", "optimize": True}
                    icc_profile = source.info.get("icc_profile")
                    if isinstance(icc_profile, bytes) and len(icc_profile) <= 1024 * 1024:
                        save_options["icc_profile"] = icc_profile
                    rgba.save(encoded, **save_options)
                    png = encoded.getvalue()
            except Exception as error:
                message = str(error)
                asset["staging_error"] = (
                    message if message in {
                        "image_asset_size_out_of_bounds",
                        "image_asset_dimensions_out_of_bounds",
                    } else "image_decode_or_conversion_failed"
                )
                continue
            digest_input = "\\0".join((source_id, str(texture.get("id", "")), archive_path)).encode("utf-8")
            digest = hashlib.sha256(digest_input).hexdigest()[:20]
            relative = f"nova-texture-assets/{digest}.png"
            destination = output_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            if not destination.exists():
                destination.write_bytes(png)
            asset["staged_file"] = relative
            asset["width"] = rgba.width
            asset["height"] = rgba.height
            asset["size_bytes"] = len(png)
            asset["sha256"] = hashlib.sha256(png).hexdigest()


def rust_texture_source_expression(texture_node: ET.Element, texture_specs: list[dict], output_dir: Path) -> str:
    """Emit the exact Rust texture-source binding, embedding only staged PNG bytes."""
    if texture_source_type(texture_node) != "image":
        return "TextureSource::Buffer"
    ident = str(texture_node.get("id") or "")
    spec = next((item for item in texture_specs if item.get("id") == ident), None)
    if spec is None:
        raise ValueError(f"image texture {ident!r} is missing from the source texture manifest")
    assets = spec.get("assets", [])
    if len(assets) != 1 or assets[0].get("ambiguous") or not assets[0].get("staged_file"):
        raise ValueError(f"image texture {ident!r} has no unique, decoded source asset")
    staged = str(assets[0]["staged_file"])
    relative = Path(staged)
    if relative.is_absolute() or ".." in relative.parts or relative.suffix.lower() != ".png":
        raise ValueError(f"image texture {ident!r} has an unsafe staged asset path")
    path = output_dir / relative
    if not path.is_file():
        raise ValueError(f"image texture {ident!r} staged asset is missing")
    width, height = int(assets[0].get("width", 0)), int(assets[0].get("height", 0))
    if not (1 <= width <= 2048 and 1 <= height <= 2048) or width * height > 4 * 1024 * 1024:
        raise ValueError(f"image texture {ident!r} has invalid staged dimensions")
    return f'TextureSource::Image(include_bytes!(concat!(env!("OUT_DIR"), "/", {rust_str(staged)})))'


def multipass_catalog_metadata(xml_root: ET.Element | None) -> list[dict]:
    """Expose every explicit intermediate target to the native adapter's own strict gate.

    Do not hide structurally declared passes merely because the broad source
    candidate gate rejects a texture detail. The AM importer must see the real
    graph and reject unsupported semantics with a precise reason.
    """
    if xml_root is None:
        return []
    params = xml_root.find("params")
    texture_nodes = [
        node for node in list(params) if node.tag.lower() == "texture"
    ] if params is not None else []
    textures = {node.get("id", ""): node for node in texture_nodes}
    passes_node = xml_root.find("passes")
    pass_nodes = list(passes_node) if passes_node is not None else []
    result: list[dict] = []
    for pass_node in pass_nodes:
        targets = [
            value.strip() for value in (pass_node.get("target") or "").split(",")
            if value.strip()
        ]
        # The final output pass has no intermediate target and is represented
        # by the effect root shader, not by an AM intermediate stage.
        if not targets:
            continue
        target = targets[0] if len(targets) == 1 else ",".join(targets)
        texture = textures.get(target)
        try:
            scale = texture_runtime_scale(texture) if texture is not None else 1.0
            width, height = texture_runtime_dimensions(texture) if texture is not None else (0, 0)
            sampling = texture_runtime_filter(texture) if texture is not None else "Default"
            requires_float = texture_runtime_requires_float(texture) if texture is not None else False
        except (ValueError, TypeError):
            # Preserve the source graph; the adapter will reject invalid texture
            # metadata rather than silently replacing it with a supported format.
            scale, width, height, sampling, requires_float = 1.0, 0, 0, "Unsupported", False

        def ids(attribute: str) -> list[str]:
            raw = pass_node.get(attribute, "")
            return [value.strip() for value in re.split(r"[,|]", raw) if value.strip()]

        reciprocal = 1.0 / scale if scale > 0 else 1.0
        result.append({
            "target": target,
            "scale": scale,
            "downsample": max(1, int(round(reciprocal))),
            "fixed_width": width,
            "fixed_height": height,
            "filter": sampling,
            "requires_float": requires_float,
            "skip_if_zero": ids("skipIfZero"),
            "skip_if_equal": ids("skipIfEqual"),
            "skip_if_different": ids("skipIfDifferent"),
        })
    return result


def single_pass_content_texture_ids(textures: list[ET.Element]) -> list[str] | None:
    """Return sampler IDs only when every declared input aliases the current content frame."""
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
        if len(textures) > 1 and extra:
            return None
        if source is None and extra:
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

def is_auto_gles_candidate(
    source_stage: str,
    source_impl: str,
    pass_count: int,
    xml_root: ET.Element | None,
    shader_source: str,
) -> bool:
    """Conservative structural gate for one-input, one-pass GLES3 image shaders."""
    if source_stage != "image" or source_impl != "glsl" or pass_count != 0 or not shader_source:
        return False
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
    texture_ids = single_pass_content_texture_ids(textures)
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
    if re.search(r"\buniform\b", shader_source):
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
    if sampler_names - set(texture_ids):
        return False
    # Every declared sampler is an alias of the same 2D current-frame input.
    for texture_id in texture_ids:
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
    texture_ids = single_pass_content_texture_ids(textures)
    if texture_ids is None:
        return "texture_contract_not_content_alias_inputs"
    if any(node.tag.lower() not in GLSL_CONTROL_UNIFORMS for node in controls):
        return "unsupported_parameter_control_type"
    ids = [node.get("id") for node in controls]
    if any(not ident or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) for ident in ids):
        return "invalid_parameter_id"
    if len(set(ids)) != len(ids):
        return "duplicate_parameter_id"
    if re.search(r"\buniform\b", shader_source):
        return "source_declares_uniforms"
    if re.search(r"^\s*#(?:version|extension)\b", shader_source, re.MULTILINE):
        return "shader_version_or_extension_directive"
    if re.search(r"\bvs_(?:COLOR\d+|TEXCOORD[1-9]\d*)\b", shader_source):
        return "mesh_vertex_attribute_dependency"
    host_tokens = unresolved_gles_host_tokens(shader_source)
    if host_tokens - set(GLSL_HOST_UNIFORMS) - {"acScreenNorm"}:
        return "unsupported_host_uniform"
    sampler_names = set(re.findall(r"\btexture\s*\(\s*([A-Za-z_]\w*)\s*,", shader_source))
    if sampler_names - set(texture_ids):
        return "undeclared_external_sampler"
    for texture_id in texture_ids:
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


def auto_gles_multipass_candidate_rejection_reason(
    effect_id: str,
    source_stage: str,
    source_impl: str,
    pass_count: int,
    xml_root: ET.Element | None,
    shader_source: str,
) -> str | None:
    """Return a precise rejection reason for the bounded Nova multipass adapter."""
    if (
        source_stage != "image"
        or source_impl != "glsl"
        or pass_count < 2
        or pass_count > 16
        or not shader_source
        or xml_root is None
        or xml_root.get("catalog", "true").strip().lower() == "false"
    ):
        return "not_bounded_image_glsl_graph"

    shader_source = normalize_gles_host_symbols(strip_glsl_comments(shader_source))
    params_node = xml_root.find("params")
    nodes = list(params_node) if params_node is not None else []
    textures = [node for node in nodes if node.tag.lower() == "texture"]
    controls = [
        node for node in nodes
        if node.tag.lower() not in ("texture", "section", "tip")
    ]
    if len(textures) < 2:
        return "too_few_textures"

    texture_ids = [node.get("id", "") for node in textures]
    if (
        len(set(texture_ids)) != len(texture_ids)
        or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) for ident in texture_ids)
    ):
        return "invalid_or_duplicate_texture_ids"
    input_nodes = [node for node in textures if node.get("id") == "inputImg"]
    if len(input_nodes) != 1 or texture_source_type(input_nodes[0]) != "content":
        return "missing_or_invalid_content_input"
    buffer_nodes = [
        node for node in textures
        if node is not input_nodes[0] and texture_source_type(node) == "buffer"
    ]
    image_nodes = [
        node for node in textures
        if node is not input_nodes[0] and texture_source_type(node) == "image"
    ]
    other_nodes = [
        node for node in textures
        if node is not input_nodes[0]
        and texture_source_type(node) not in {"buffer", "image"}
    ]
    if not buffer_nodes or other_nodes:
        return "missing_or_invalid_buffer_texture"
    if any(not (node.get("files") or node.get("file")) for node in image_nodes):
        return "missing_or_invalid_image_texture"

    # Only content, bounded buffer, and uniquely resolvable packaged-image
    # samplers are supported by this adapter. Layer/history/comp/audio/state
    # resources remain rejected until their execution contracts are implemented.
    allowed_texture_attrs = {
        "id", "src", "srcType", "scale", "downsample", "width", "height",
        "filter", "precision", "label", "group", "empty", "files", "file",
    }
    for node in textures:
        if node.get("src") and node.get("srcType") and node.get("src") != node.get("srcType"):
            return "conflicting_texture_source_attributes"
        if set(node.attrib) - allowed_texture_attrs:
            return "unsupported_texture_attributes"
    try:
        if texture_runtime_scale(input_nodes[0]) != 1.0:
            return "invalid_input_texture_scale"
        if texture_runtime_dimensions(input_nodes[0]) != (0, 0):
            return "fixed_size_content_input_unsupported"
        texture_scales = {
            node.get("id", ""): texture_runtime_scale(node)
            for node in buffer_nodes
        }
        for node in textures:
            texture_runtime_dimensions(node)
            # Preserve the source SDK's device-dependent default. The native
            # GLES executor maps Default to its tested float-linear fallback.
            texture_runtime_filter(node)
            texture_runtime_requires_float(node)
    except (ValueError, TypeError):
        return "invalid_texture_metadata"

    passes_node = xml_root.find("passes")
    pass_nodes = list(passes_node) if passes_node is not None else []
    if len(pass_nodes) < 2 or len(pass_nodes) != pass_count:
        return "pass_count_mismatch"
    allowed_pass_attrs = {
        "target", "scale", "downsample", "filter",
        "skipIfZero", "skipIfEqual", "skipIfDifferent",
    }
    if any(set(node.attrib) - allowed_pass_attrs for node in pass_nodes):
        return "unsupported_pass_attributes"
    buffer_ids = {node.get("id") for node in buffer_nodes}
    buffer_nodes_by_id = {node.get("id"): node for node in buffer_nodes}
    pass_targets = []
    for index, pass_node in enumerate(pass_nodes):
        targets = [
            value.strip() for value in (pass_node.get("target") or "").split(",")
            if value.strip()
        ]
        if len(targets) > 1:
            return "multiple_pass_targets"
        target = targets[0] if targets else ""
        if index == len(pass_nodes) - 1:
            if target:
                return "final_pass_must_be_untargeted"
        elif target not in buffer_ids:
            return "pass_targets_must_name_declared_buffers"
        pass_targets.append(target)
    if set(pass_targets[:-1]) != buffer_ids:
        return "not_all_intermediate_buffers_written"
    # The source SDK can repeat scale/downsample/filter metadata on a pass.
    # These are accepted only when they agree with the declared target
    # texture; the target texture remains the authoritative allocation contract.
    filter_names = {
        "default": "Default", "linear": "Linear", "bilinear": "Linear",
        "nearest": "Nearest", "point": "Nearest",
    }
    for index, pass_node in enumerate(pass_nodes):
        target = pass_targets[index]
        if not target:
            try:
                if not math.isclose(number(pass_node.get("scale"), 1.0), 1.0, rel_tol=0.0, abs_tol=1e-6):
                    return "final_pass_must_be_full_resolution"
                if not math.isclose(number(pass_node.get("downsample"), 1.0), 1.0, rel_tol=0.0, abs_tol=1e-6):
                    return "final_pass_must_be_full_resolution"
            except (ValueError, TypeError):
                return "invalid_pass_dimensions"
            if pass_node.get("filter") is not None and filter_names.get(pass_node.get("filter", "").strip().lower()) != "Default":
                return "final_pass_filter_not_applicable"
            continue
        target_node = buffer_nodes_by_id[target]
        try:
            target_scale = texture_runtime_scale(target_node)
            target_dimensions = texture_runtime_dimensions(target_node)
            if pass_node.get("scale") is not None and not math.isclose(
                number(pass_node.get("scale"), target_scale), target_scale,
                rel_tol=0.0, abs_tol=1e-6,
            ):
                return "pass_texture_scale_mismatch"
            expected_downsample = 1 if target_dimensions != (0, 0) else int(round(1.0 / target_scale))
            if pass_node.get("downsample") is not None and not math.isclose(
                number(pass_node.get("downsample"), float(expected_downsample)),
                float(expected_downsample), rel_tol=0.0, abs_tol=1e-6,
            ):
                return "pass_texture_downsample_mismatch"
        except (ValueError, TypeError, ZeroDivisionError):
            return "invalid_pass_dimensions"
        if pass_node.get("filter") is not None:
            pass_filter = filter_names.get(pass_node.get("filter", "").strip().lower())
            if pass_filter is None:
                return "unsupported_pass_filter"
            if pass_filter != texture_runtime_filter(target_node):
                return "pass_texture_filter_mismatch"
    if any(node.tag.lower() not in GLSL_CONTROL_UNIFORMS for node in controls):
        return "unsupported_control_type"
    control_ids = [node.get("id") for node in controls]
    # Conditional pass predicates are evaluated against effect controls by the
    # native runtime. Reject typos, non-numeric controls and malformed groups
    # here rather than silently treating missing IDs as zero at render time.
    control_nodes = {node.get("id"): node for node in controls}
    numeric_control_tags = {"slider", "spinner", "float"}
    for pass_node in pass_nodes:
        for attr in ("skipIfZero", "skipIfEqual", "skipIfDifferent"):
            raw = pass_node.get(attr)
            if raw is None:
                continue
            refs = [part.strip() for part in raw.split("|") if part.strip()]
            if not refs or any(ref not in control_nodes for ref in refs):
                return "invalid_pass_condition_reference"
            if any(control_nodes[ref].tag.lower() not in numeric_control_tags for ref in refs):
                return "non_numeric_pass_condition_control"
            if attr in ("skipIfEqual", "skipIfDifferent") and len(refs) < 2:
                return "pass_condition_requires_multiple_controls"
    if (
        any(not ident or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) for ident in control_ids)
        or len(set(control_ids)) != len(control_ids)
    ):
        return "invalid_or_duplicate_control_id"

    if "acPass" not in shader_source:
        return "shader_missing_acpass"
    if re.search(r"\buniform\b", shader_source):
        return "source_uniforms_not_supported"
    if re.search(r"^\s*#(?:version|extension)\b", shader_source, re.MULTILINE):
        return "shader_version_or_extension_not_supported"
    if re.search(r"\bvs_(?:COLOR\d+|TEXCOORD[1-9]\d*)\b", shader_source):
        return "mesh_vertex_attribute_not_supported"
    if re.search(r"\bhlslcc_mtx[A-Za-z0-9_]*\b", shader_source):
        return "unity_matrix_dependency"
    if re.search(r"\b(?:samplerCube|sampler2DArray|imageStore|imageLoad)\b", shader_source):
        return "cubemap_array_or_image_store_not_supported"

    host_tokens = unresolved_gles_host_tokens(shader_source)
    if host_tokens - set(GLSL_HOST_UNIFORMS) - {"acScreenNorm"}:
        return "unsupported_host_uniform"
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
        return "sampler_function_signature_mismatch"
    allowed_sampler_names = set(texture_ids) | set(sampler_parameter_names)
    if not sampler_calls or sampler_calls - allowed_sampler_names:
        return "undeclared_or_missing_sampler"
    for sampler_name in texture_ids:
        for call in re.finditer(
            rf"\b(?:texture|textureLod|textureGrad|textureGather|texelFetch)\s*\(\s*{re.escape(sampler_name)}\s*,([^;]+?)\)",
            shader_source,
        ):
            coordinate = call.group(1)
            if re.search(r"\bvec[34]\s*\(|\.(?:xyz|xyzw|zyx|xzy|yzx|yzw|wzyx)\b", coordinate):
                return "unsupported_texture_coordinate_shape"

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
        return "unknown_private_shader_symbol"
    return None


def is_auto_gles_multipass_candidate(
    effect_id: str,
    source_stage: str,
    source_impl: str,
    pass_count: int,
    xml_root: ET.Element | None,
    shader_source: str,
) -> bool:
    return auto_gles_multipass_candidate_rejection_reason(
        effect_id, source_stage, source_impl, pass_count, xml_root, shader_source
    ) is None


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


def staged_source_shader_filename(key: str) -> str:
    """Return a collision-safe temporary filename for a source shader."""
    if not key.startswith("nova-") or Path(key).name != key or len(key) <= 5:
        raise ValueError("invalid normalized Nova catalogue key for source shader staging")
    return key[5:] + "-source.glsl"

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
    if tag in ("switch", "checkbox"):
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
    single_pass_rejection_counts: dict[str, int] = {}
    single_pass_rejection_ids: dict[str, list[str]] = {}
    multipass_gate_rejection_counts: dict[str, int] = {}
    multipass_gate_rejection_ids: dict[str, list[str]] = {}
    multipass_input_filter_counts: dict[str, int] = {}
    multipass_input_filter_ids: dict[str, list[str]] = {}
    multipass_buffer_source_counts: dict[str, int] = {}
    multipass_rejection_texture_examples: dict[str, list[dict]] = {}
    shared_entries: list[dict] = []
    excluded_controllers: list[dict] = []
    execution_plan: list[dict] = []
    execution_groups: dict[str, int] = {}
    skipped: dict[str, int] = {}
    seen_ids: set[str] = set()
    seen_keys: set[str] = set()

    with zipfile.ZipFile(archive_path) as archive:
        archive_names = archive.namelist()
        archive_members_by_basename: dict[str, list[str]] = {"__all__": archive_names}
        for member in archive_names:
            basename = member.rsplit("/", 1)[-1]
            archive_members_by_basename.setdefault(basename, []).append(member)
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
                        add_sblurmocurves_endpoint_controls(effect_id, xml_root, shader_source)
                        if shader_source:
                            shader_source = normalize_gles_reserved_identifiers(shader_source)
                            shader_source = normalize_gles_host_symbols(shader_source)
                            shader_source = normalize_nodevideo_viewport_ratio(shader_source)
                            shader_source = normalize_reorient_sphere_orientation(shader_source, xml_root)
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
                            alias_ids = single_pass_content_texture_ids(texture_inputs)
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
                category_label = clean_effect_display_label(CATEGORY_ZH.get(raw_category, "其他效果"), "其他效果")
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
                display_name = clean_effect_display_label(item.get("name_zh") or source_name, source_name)
                manifest = {
                    "api": 1,
                    "id": "nova." + key[5:],
                    "name": display_name,
                    "category": category_label,
                    "version": "catalogue",
                    "description": ("已有着色器，待完成当前布局适配。" if shader_source else "等待补齐渲染实现。"),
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
                if execution_class == "glsl_image_multipass":
                    input_params = xml_root.find("params") if xml_root is not None else None
                    input_texture = next((
                        node for node in (list(input_params) if input_params is not None else [])
                        if node.tag.lower() == "texture" and node.get("id") == "inputImg"
                    ), None)
                    try:
                        input_filter_state = texture_runtime_filter(input_texture) if input_texture is not None else "Missing"
                    except (ValueError, TypeError):
                        input_filter_state = "Invalid"
                    multipass_input_filter_counts[input_filter_state] = multipass_input_filter_counts.get(input_filter_state, 0) + 1
                    multipass_input_filter_ids.setdefault(input_filter_state, []).append(effect_id)
                    texture_nodes = [
                        node for node in (list(input_params) if input_params is not None else [])
                        if node.tag.lower() == "texture"
                    ]
                    for texture_node in texture_nodes:
                        if texture_node.get("id") != "inputImg":
                            source_key = (
                                f"src={texture_node.get('src', '')};srcType={texture_node.get('srcType', '')}"
                            )
                            multipass_buffer_source_counts[source_key] = multipass_buffer_source_counts.get(source_key, 0) + 1
                    if not is_multipass_runtime:
                        reason = auto_gles_multipass_candidate_rejection_reason(
                            effect_id, source_stage, source_impl, pass_count, xml_root, shader_source
                        ) or "unknown_multipass_gate_rejection"
                        multipass_gate_rejection_counts[reason] = multipass_gate_rejection_counts.get(reason, 0) + 1
                        ids_for_reason = multipass_gate_rejection_ids.setdefault(reason, [])
                        if len(ids_for_reason) < 100:
                            ids_for_reason.append(effect_id)
                        if reason == "missing_or_invalid_buffer_texture":
                            examples = multipass_rejection_texture_examples.setdefault(reason, [])
                            if len(examples) < 100:
                                examples.append({
                                    "source_id": effect_id,
                                    "textures": [
                                        {
                                            "id": node.get("id", ""),
                                            "src": node.get("src", ""),
                                            "srcType": node.get("srcType", ""),
                                            "attributes": dict(node.attrib),
                                        }
                                        for node in texture_nodes
                                    ],
                                })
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
                texture_specs = texture_catalog_metadata(xml_root, archive_members_by_basename)
                materialize_texture_assets(archive, texture_specs, out, effect_id)
                texture_specs_by_id = {str(item.get("id") or ""): item for item in texture_specs}
                if is_multipass_runtime:
                    image_asset_error = multipass_image_asset_rejection(
                        [
                            node for node in (list((xml_root.find("params") if xml_root is not None else None) or []))
                            if node.tag.lower() == "texture"
                        ],
                        texture_specs_by_id,
                    )
                    if image_asset_error:
                        is_multipass_runtime = False
                        reason = "missing_or_invalid_image_asset"
                        multipass_gate_rejection_counts[reason] = multipass_gate_rejection_counts.get(reason, 0) + 1
                        multipass_gate_rejection_ids.setdefault(reason, []).append(effect_id)
                catalog_passes = []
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
                        image_texture_nodes = [
                            node for node in texture_nodes
                            if node.get("id") != "inputImg" and texture_source_type(node) == "image"
                        ]
                        unsupported_texture_nodes = [
                            node for node in texture_nodes
                            if node.get("id") != "inputImg"
                            and texture_source_type(node) not in {"buffer", "image"}
                        ]
                        if (
                            len(texture_nodes) < 2
                            or len(input_texture_nodes) != 1
                            or not buffer_texture_nodes
                            or unsupported_texture_nodes
                            or len(buffer_texture_nodes) + len(image_texture_nodes) != len(texture_nodes) - 1
                        ):
                            raise ValueError(f"{effect_id}: unsupported multipass texture source contract")
                        if len(image_texture_nodes) > 8:
                            raise ValueError(f"{effect_id}: more than eight bundled image textures are not supported")
                        for image_node in image_texture_nodes:
                            image_spec = texture_specs_by_id.get(image_node.get("id", ""), {})
                            assets = image_spec.get("assets", [])
                            if (
                                len(assets) != 1
                                or assets[0].get("ambiguous")
                                or not assets[0].get("staged_file")
                                or Path(str(assets[0]["staged_file"])).suffix.lower() != ".png"
                                or not (1 <= int(assets[0].get("width", 0)) <= 2048)
                                or not (1 <= int(assets[0].get("height", 0)) <= 2048)
                                or int(assets[0].get("width", 0)) * int(assets[0].get("height", 0)) > 4 * 1024 * 1024
                            ):
                                raise ValueError(
                                    f"{effect_id}: image texture {image_node.get('id')!r} has no unique bounded PNG asset"
                                )
                            if texture_filter_by_id.get(image_node.get("id", ""), "Default") not in {"Linear", "Nearest"}:
                                raise ValueError(
                                    f"{effect_id}: image texture {image_node.get('id')!r} has implicit filtering"
                                )
                            texture_dimensions_by_id[image_node.get("id", "")] = (
                                int(assets[0]["width"]), int(assets[0]["height"])
                            )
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
                    elif single_pass_content_texture_ids(texture_nodes) is None:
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
                    texture_source_by_id: dict[str, str] = {}
                    for texture_node in texture_nodes:
                        texture_name = texture_node.get("id")
                        source_expression = rust_texture_source_expression(texture_node, texture_specs, out)
                        texture_source_by_id[texture_name] = source_expression
                        declarations.append(f"uniform sampler2D {texture_name};")
                        uniform_rows.append(
                            f'UniformBinding {{ name: "{texture_name}", kind: UniformKind::Sampler2D, texture_source: Some({source_expression}), params: &[] }}'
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
                        "已接入渲染入口，效果表现以实际预览为准。"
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
                    shader_file = key[5:] + ".frag"
                    (shader_dir / shader_file).write_text(shader, encoding="utf-8")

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
                            if targets:
                                target_id = targets[0]
                                target_dimensions = texture_dimensions_by_id.get(target_id, (0, 0))
                                catalog_passes.append({
                                    "target": target_id,
                                    "scale": pass_scale,
                                    "downsample": max(1, min(8, int(round(1.0 / pass_scale)))),
                                    "fixed_width": target_dimensions[0],
                                    "fixed_height": target_dimensions[1],
                                    "filter": texture_filter_by_id.get(target_id, "Default"),
                                    "requires_float": texture_requires_float_by_id.get(target_id, False),
                                    "skip_if_zero": pass_ids("skipIfZero"),
                                    "skip_if_equal": pass_ids("skipIfEqual"),
                                    "skip_if_different": pass_ids("skipIfDifferent"),
                                })
                            pass_rows.append(
                                f"PassSpec {{ scale: {pass_scale!r}, "
                                f"targets: &[{', '.join(rust_str(value) for value in targets)}], "
                                f"skip_if_zero: &[{', '.join(rust_str(value) for value in pass_ids('skipIfZero'))}], "
                                f"skip_if_equal: &[{', '.join(rust_str(value) for value in pass_ids('skipIfEqual'))}], "
                                f"skip_if_different: &[{', '.join(rust_str(value) for value in pass_ids('skipIfDifferent'))}] }}"
                            )
                        pass_source = "    passes: &[\n" + "".join(f"        {row},\n" for row in pass_rows) + "    ],\n"
                        texture_rows = [
                            f'TextureSpec {{ name: {rust_str(node.get("id"))}, source: {texture_source_by_id[node.get("id")]}, '
                            f'scale: {texture_scale_by_id.get(node.get("id", ""), 1.0)!r}, '
                            f'width: {texture_dimensions_by_id.get(node.get("id", ""), (0, 0))[0]}, '
                            f'height: {texture_dimensions_by_id.get(node.get("id", ""), (0, 0))[1]}, '
                            f'filter: TextureFilter::{texture_filter_by_id.get(node.get("id", ""), "Default")}, '
                            f'requires_float: {str(texture_requires_float_by_id.get(node.get("id", ""), False)).lower()} }}'
                            for node in texture_nodes
                        ]
                        runnable_multipass_source_ids.append(effect_id)
                    else:
                        pass_source = "    passes: &[PassSpec { scale: 1.0, targets: &[], skip_if_zero: &[], skip_if_equal: &[], skip_if_different: &[] }],\n"
                        texture_rows = [
                            f'TextureSpec {{ name: {rust_str(node.get("id"))}, source: TextureSource::Buffer, '
                            f'scale: 1.0, width: 0, height: 0, filter: TextureFilter::Default, requires_float: false }}'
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

                # Keep raw multipass shader sources and explicit pass metadata available
                # to the dedicated AM compiler gate, even when this builder's
                # narrower GLES allowlist declines the effect.
                staged_shader_file = None
                if source_impl == "glsl" and shader_source:
                    # Keep every existing source shader available to the separate
                    # AM SkSL adapter, including rows rejected by this builder's
                    # narrower GLES allowlist. These temporary inputs are not
                    # packaged into Ae and are never treated as runnable by
                    # source presence alone.
                    shader_dir = out / "nova-runnable-shaders"
                    shader_dir.mkdir(parents=True, exist_ok=True)
                    staged_shader_file = staged_source_shader_filename(key)
                    (shader_dir / staged_shader_file).write_text(shader_source, encoding="utf-8")
                staged_passes = catalog_passes or (
                    multipass_catalog_metadata(xml_root)
                    if execution_class == "glsl_image_multipass" else []
                )
                input_texture = next(
                    (node for node in (list(xml_root.find("params")) if xml_root is not None and xml_root.find("params") is not None else [])
                     if node.tag.lower() == "texture" and node.get("id") == "inputImg"),
                    None,
                )
                try:
                    staged_input_filter = texture_runtime_filter(input_texture) if input_texture is not None else None
                except (ValueError, TypeError):
                    staged_input_filter = str(input_texture.get("filter") or "Unsupported") if input_texture is not None else None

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
                    "shader_file": (key[5:] + ".frag") if effect_id in runnable_source_ids else None,
                    "source_shader_available": bool(shader_source),
                    "source_shader_file": staged_shader_file,
                    "shader_adapter_state": (
                        "gles-runtime-generated" if effect_id in runnable_source_ids
                        else ("source-present-pending-adapter" if shader_source else "source-shader-missing")
                    ),
                    "passes": staged_passes,
                    "textures": texture_specs,
                    "input_filter": (texture_filter_by_id.get("inputImg", "Default")
                                     if effect_id in runnable_source_ids else staged_input_filter),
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
            "Nova GLES runtime fell below the reviewed baseline of at least 583 single-pass + 33 multipass effects; "
            f"got total={len(runnable_manifests)}, single-pass={len(runnable_manifests) - len(runnable_multipass_source_ids)}, "
            f"multipass={len(runnable_multipass_source_ids)}, "
            f"rejected={dict(sorted(multipass_gate_rejection_counts.items()))}, "
            f"input_filters={dict(sorted(multipass_input_filter_counts.items()))}, "
            f"buffer_sources={dict(sorted(multipass_buffer_source_counts.items()))}, "
            f"unsupported_source_examples={multipass_rejection_texture_examples.get('missing_or_invalid_buffer_texture', [])[:15]}"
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
        "source_shader_effects": sum(1 for entry in shared_entries if entry.get("source_shader_available")),
        "source_shader_files_staged": sum(1 for entry in shared_entries if entry.get("source_shader_file")),
        "source_shader_missing_effects": sum(1 for entry in shared_entries if not entry.get("source_shader_available")),
        "source_shader_pending_adapter_effects": sum(
            1 for entry in shared_entries
            if entry.get("source_shader_available") and not entry.get("shader_file")
        ),
        "source_shader_pending_by_execution_class": {
            execution_class: sum(
                1 for entry in shared_entries
                if entry.get("source_shader_available")
                and not entry.get("shader_file")
                and entry.get("execution_class") == execution_class
            )
            for execution_class in sorted({str(entry.get("execution_class") or "unknown") for entry in shared_entries})
        },
        "multipass_gate_rejection_counts": dict(sorted(multipass_gate_rejection_counts.items())),
        "multipass_gate_rejection_ids": {key: value for key, value in sorted(multipass_gate_rejection_ids.items())},
        "multipass_input_filter_counts": dict(sorted(multipass_input_filter_counts.items())),
        "multipass_input_filter_ids": {key: value[:100] for key, value in sorted(multipass_input_filter_ids.items())},
        "multipass_buffer_source_counts": dict(sorted(multipass_buffer_source_counts.items())),
        "multipass_rejection_texture_examples": multipass_rejection_texture_examples,
        "discoverable_effect_entries": len(catalog_only_manifests) + len(runnable_manifests),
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
