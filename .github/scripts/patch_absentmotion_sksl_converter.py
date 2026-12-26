#!/usr/bin/env python3
"""Patch the pinned AbsentMotion converter and verify Nova-to-AM source compatibility.

Use this same script in CI validation and the production Android APK build so both
paths compile the same repaired source set with the same host mappings.
"""
from pathlib import Path
import re
import tempfile

path = Path("absentmotion/tools/alight_fx/convert.py")
source = path.read_text(encoding="utf-8")

# Only remove GLSL interpolation tokens when they precede stage IO declarations.
qualifier = re.compile(
    r"(?m)^(?P<indent> *)if t in QUALIFIERS:\n"
    r"(?P=indent)    i \+= 1\n"
    r"(?P=indent)    continue\n"
)
def keep_identifier_tokens(match):
    indent = match.group("indent")
    return (
        f"{indent}if t in QUALIFIERS:\n"
        f"{indent}    if t in {{'smooth', 'flat'}} and (i + 1 >= len(toks) or toks[i + 1] not in {{'in', 'out', 'varying'}}):\n"
        f"{indent}        out.append(t)\n"
        f"{indent}    i += 1\n"
        f"{indent}    continue\n"
    )
source, count = qualifier.subn(keep_identifier_tokens, source, count=1)
if count != 1:
    raise SystemExit(f"pinned converter qualifier-normalization anchor mismatch: {count}")

# Rename local declarations that collide with SkSL interpolation tokens.
old = 'renames = {n: [n + "_"] for n in declared if n in SKSL_RESERVED and n != "main"}'
new = 'renames = {n: [n + "_"] for n in declared if (n in SKSL_RESERVED or n in {"flat", "smooth", "noperspective"}) and n != "main"}'
if source.count(old) != 1:
    raise SystemExit("pinned converter reserved-local rename anchor changed")
source = source.replace(old, new, 1)

# Parameter IDs that collide with GLSL/SkSL qualifiers must get safe uniform names too.
old = 'new = raw + "_" if raw in SKSL_RESERVED or raw in ENGINE_NAMES or raw in BUILTINS or raw.startswith("ac") and raw[2:3].isupper() else raw'
new = 'new = raw + "_" if raw in SKSL_RESERVED or raw in QUALIFIERS or raw in ENGINE_NAMES or raw in BUILTINS or raw.startswith("ac") and raw[2:3].isupper() else raw'
if source.count(old) != 1:
    raise SystemExit("pinned converter parameter-ID rename anchor changed")
source = source.replace(old, new, 1)

# Remove C-style unused-value suppression (a no-op in GLSL, unsupported by SkSL).
old = "    toks, nls = preprocess(src)\n"
new = r'''    src = re.sub(r"\(\s*void\s*\)\s*[A-Za-z_]\w*\s*;", "", src)
    src = re.sub(r"\bgetTexSize\s*\(\s*([A-Za-z_]\w*)\s*\.\s*size\s*\)", r"\1.size", src)
    src = re.sub(r"\binputImg\s*\.\s*size\b", "acScreenSize", src)
    src = re.sub(r"\btextureSize\s*\(\s*inputImg\s*,\s*0\s*\)", "int2(acScreenSize)", src)
    src = re.sub(r"\btextureSize\s*\(\s*([A-Za-z_]\w*)\s*,\s*0\s*\)", r"int2(getTexSize(\1.size))", src)
    src = re.sub(r"\btextureSize\s*\(\s*0\s*\)", "int2(acScreenSize)", src)
    if re.search(r"\btextureSize\s*\(", src):
        raise OutOfScope("textureSize supports only declared samplers with literal LOD 0")
    src = re.sub(r"\btexelFetch\s*\(", "_ac_texelFetch(", src)
    # Strip GLSL comments before inspecting integer literals: several Nova XML
    # shaders document original 64-bit plug-in function addresses in comments.
    src = strip_comments(src)
    declared_unsigned = set(re.findall(r"\buint\s+([A-Za-z_]\w*)\b", src))
    def normalize_nova_hex_integer(match):
        value = int(match.group(1), 16)
        # Preserve the destination variable's 32-bit type: the same unsuffixed
        # high-bit literal is signed for an int target and unsigned for a uint target.
        statement = re.split(r"[;{}]", src[:match.start()])[-1]
        assignment = re.search(r"(?:(?:uint|int)\s+)?([A-Za-z_]\w*)\s*=\s*[^;]*$", statement)
        target = assignment.group(1) if assignment else ""
        unsigned = bool(match.group(2)) or target in declared_unsigned
        if value > 0xffffffff:
            raise Unsupported(f"Nova hexadecimal integer exceeds 32 bits: {match.group(0)}")
        if unsigned:
            if value <= 0x7fffffff:
                return f"uint({value})"
            # Avoid negative-to-uint constants, which the pinned SkSL compiler
            # rejects as out of range. Two positive 16-bit components preserve
            # every 32-bit bit pattern without overflowing an intermediate.
            return (
                f"(uint({value >> 16}) * uint(65536) + "
                f"uint({value & 0xffff}))"
            )
        return str(value - 0x100000000) if value > 0x7fffffff else str(value)
    # An explicit GLSL int(...) cast controls signedness even when the
    # literal carries a U suffix. Lower the 32-bit bit pattern before the
    # generic unsigned-literal rewrite, preserving intBitsToFloat semantics.
    def normalize_explicit_int_hex(match):
        value = int(match.group(1), 16)
        if value > 0xffffffff:
            raise Unsupported(f"Nova signed int cast exceeds 32 bits: {match.group(0)}")
        return str(value - 0x100000000 if value > 0x7fffffff else value)
    src = re.sub(
        r"\bint\s*\(\s*0[xX]([0-9A-Fa-f]+)[uU]?\s*\)",
        normalize_explicit_int_hex,
        src,
    )
    src = re.sub(r"\b0[xX]([0-9A-Fa-f]+)([uU]?)\b", normalize_nova_hex_integer, src)

    # An explicit GLSL int(uintBits) cast must retain the signed 32-bit bit
    # pattern. The literal normalizer intentionally emits two positive uint
    # words for values above INT32_MAX; SkSL rejects converting that unsigned
    # value directly to int as out of range. Fold only this exact constant
    # construction back to its two's-complement signed value.
    signed_word_cast = re.compile(
        r"\bint\s*\(\s*\(?\s*uint\((\d+)\)\s*\*\s*uint\(65536\)"
        r"\s*\+\s*uint\((\d+)\)\s*\)?\s*\)"
    )
    def normalize_signed_word_cast(match):
        value = (int(match.group(1)) << 16) + int(match.group(2))
        if value > 0xffffffff:
            raise Unsupported(f"Nova signed integer cast exceeds 32 bits: {value}")
        if value > 0x7fffffff:
            value -= 0x100000000
        return str(value)
    src = signed_word_cast.sub(normalize_signed_word_cast, src)

    # Also normalize decimal spellings produced by shader decompilers, but
    # only when they are explicitly narrowed through int(...).
    def normalize_signed_decimal_cast(match):
        value = int(match.group(1))
        if 0x80000000 <= value <= 0xffffffff:
            return str(value - 0x100000000)
        return match.group(0)
    src = re.sub(r"\bint\s*\(\s*(\d+)\s*\)", normalize_signed_decimal_cast, src)

    # These Nova passes use min(iteration, 0), which is exactly zero for the
    # non-negative pass index. Do not invent a missing host iteration uniform.
    src = re.sub(r"\bmin\s*\(\s*acIteration\s*,\s*0(?:\.0+)?\s*\)", "0", src)
    # AM exposes the clip duration through its standard duration input.
    src = re.sub(r"\bacDuracaoDaCamada\b", "duration", src)
    # Preserve the explicit half-precision round-trip used by BCC Prism.
    src = re.sub(r"\bunpackHalf2x16\s*\(\s*packHalf2x16\s*\(([^()]*)\)\s*\)", r"half2(\1)", src)
    # This BCC integer expression is signed throughout; the explicit uint cast
    # on its multiplier creates a GLSL/SkSL mixed-int type mismatch.
    src = re.sub(r"\buint\s*\(\s*32897\s*\)", "32897", src, count=1)

    # GLSL permits decimal unsigned suffixes; SkSL requires an explicit uint cast.
    # Preserve the type and remove the unsupported trailing suffix token.
    src = re.sub(r"(?<!uint\()(?<![\w.])(\d+)[uU]\b", lambda m: f"uint({m.group(1)})", src)

    # Resolve unsigned operand types within the containing GLSL function.
    # A shader may reuse the same local name as int in one function and uint in
    # another; a whole-file name set incorrectly conflates those scopes.
    declaration_pattern = re.compile(
        r"\b(?P<type>uint|uvec[234]|int|ivec[234]|float|vec[234]|half|half[234]|bool|bvec[234])"
        r"\s+(?P<name>[A-Za-z_]\w*)\b"
    )
    function_pattern = re.compile(
        r"\b(?:void|float|half|int|uint|bool|vec[234]|ivec[234]|uvec[234]|half[234]|mat[234])"
        r"\s+[A-Za-z_]\w*\s*\([^{};]*\)\s*\{"
    )
    function_ranges = []
    for function in function_pattern.finditer(src):
        brace = function.end() - 1
        depth = 1
        cursor = brace + 1
        while cursor < len(src) and depth:
            if src[cursor] == "{":
                depth += 1
            elif src[cursor] == "}":
                depth -= 1
            cursor += 1
        function_ranges.append((function.start(), cursor))
    first_function = function_ranges[0][0] if function_ranges else len(src)
    global_source = src[:first_function]

    shift_pattern = re.compile(
        r"(?P<lhs>uint\s*\([^()]*\)|[A-Za-z_]\w*(?:\s*(?:\.[xyzwrgba]{1,4}|\[[^\]]+\]))?)"
        r"\s*(?P<op><<|>>)\s*(?P<rhs>(?:uint|int)\s*\([^()]*\)|\([^()]*\)|[A-Za-z_]\w*|\d+)"
    )
    def normalize_unsigned_shift(match):
        lhs = match.group("lhs").strip()
        root = re.match(r"[A-Za-z_]\w*", lhs)
        if lhs.startswith("uint("):
            is_unsigned = True
        elif root:
            position = match.start()
            region = next(
                ((start, end) for start, end in function_ranges if start <= position < end),
                None,
            )
            context = global_source + src[region[0]:position] if region else src[:position]
            types = {item.group("name"): item.group("type") for item in declaration_pattern.finditer(context)}
            is_unsigned = types.get(root.group(0)) in {"uint", "uvec2", "uvec3", "uvec4"}
        else:
            is_unsigned = False
        rhs = match.group("rhs").strip()
        if not is_unsigned or rhs.startswith("uint("):
            return match.group(0)
        return f"{lhs}{match.group('op')}uint({rhs})"
    src = shift_pattern.sub(normalize_unsigned_shift, src)

    toks, nls = preprocess(src)
'''
if source.count(old) != 1:
    raise SystemExit("pinned converter translate preprocessing anchor changed")
source = source.replace(old, new, 1)

# Resolve getTexSize(texture.size) instead of leaving an invalid call in SkSL.
texture_size = re.compile(
    r"(?m)^(?P<indent> *)if t == \"getTexSize\" and i \+ 1 < len\(toks\) and toks\[i \+ 1\] == \"\(\":\n"
    r"(?P=indent)    i \+= 1\n"
    r"(?P=indent)    continue\n"
)
def resolve_texture_size(match):
    indent = match.group("indent")
    return (
        f'{indent}if t == "getTexSize" and i + 1 < len(toks) and toks[i + 1] == "(":\n'
        f"{indent}    close = match_close(toks, i + 1)\n"
        f'{indent}    args = split_top(toks[i + 2:close], ",")\n'
        f'{indent}    if len(args) != 1 or len(args[0]) != 3 or args[0][1:] != [".", "size"]:\n'
        f'{indent}        raise Unsupported("getTexSize requires a known texture size")\n'
        f'{indent}    texture_name = args[0][0]\n'
        f"{indent}    if texture_name in others and others[texture_name][0] == \"missing\":\n"
        f"{indent}        raise OutOfScope(f\"needs the picture textures/{{others[texture_name][1]}}, which the source does not include\")\n"
        f"{indent}    if texture_name in others:\n"
        f"{indent}        out += others[texture_name][2]\n"
        f"{indent}    elif texture_name in textures:\n"
        f'{indent}        out += ["acScreenSize"]\n'
        f"{indent}    else:\n"
        f'{indent}        raise Unsupported(f"cannot resolve texture size for {{texture_name}}")\n'
        f"{indent}    i = close + 1\n"
        f"{indent}    continue\n"
    )
source, count = texture_size.subn(resolve_texture_size, source, count=1)
if count != 1:
    raise SystemExit(f"pinned converter getTexSize anchor mismatch: {count}")

# Nova fragment shaders commonly write to an undeclared `fragColor` global.
# AM's generated SkSL wrapper owns the render output as `_ac_out`; remove an
# optional bare global declaration and route only undeclared fragColor uses there.
old = '    declared = declared_names(toks)\n'
new = (
    '    clean, i, depth = [], 0, 0\n'
    '    while i < len(toks):\n'
    '        if depth == 0 and toks[i] in ("vec4", "float4") and i + 2 < len(toks) and toks[i + 1] == "fragColor" and toks[i + 2] == ";":\n'
    '            i += 3\n'
    '            continue\n'
    '        token = toks[i]\n'
    '        clean.append(token)\n'
    '        if token == "{":\n'
    '            depth += 1\n'
    '        elif token == "}":\n'
    '            depth = max(0, depth - 1)\n'
    '        i += 1\n'
    '    toks = clean\n'
    '    declared = declared_names(toks)\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter declared-name anchor mismatch for Nova output binding")
source = source.replace(old, new, 1)

old = '        elif t in es3_out or t == "gl_FragColor":\n'
new = '        elif t in es3_out or t == "gl_FragColor" or (t == "fragColor" and t not in declared):\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter fragment-output mapping anchor mismatch")
source = source.replace(old, new, 1)

# Map the source SDK resolution alias to the native AM screen-size input.
alias = re.compile(
    r"(?m)^(?P<indent> *)elif t == \"acProjectSize\" and t not in declared:\n"
    r"(?P=indent)    out\.append\(\"acScreenSize\"\)\n"
)
def map_resolution(match):
    indent = match.group("indent")
    return (
        f'{indent}elif t in {{"acProjectSize", "acResolution", "acTamanhoDaTela"}} and t not in declared:\n'
        f'{indent}    out.append("acScreenSize")\n'
        f'{indent}elif t == "acCentroDaCamadaPx" and t not in declared:\n'
        f'{indent}    out.append("acLayerCenter")\n'
        f'{indent}elif t in {"acCentroDaCamada", "acCentroDaCamadaNorm"} and t not in declared:\n'
        f'{indent}    out.append("acLayerCenterNorm")\n'
    )
source, count = alias.subn(map_resolution, source, count=1)
if count != 1:
    raise SystemExit(f"pinned converter resolution alias anchor mismatch: {count}")

# Initialize source-documented composition dimensions for Nova effects.
old = '            "    acScreenSize = screen.zw;"]'
new = old + '\n    if "acAspect" in used:\n        main.append("    acAspect = screen.z / max(screen.w, 1.0);")\n    if "acTexelSize" in used:\n        main.append("    acTexelSize = 1.0 / max(screen.zw, float2(1.0));")'
if source.count(old) != 1:
    raise SystemExit("pinned converter screen-size initialization anchor changed")
source = source.replace(old, new, 1)

# Add a native Skia-backed integer-pixel fetch helper for Nova/GLSL shaders.
old = '    if reads:\n        head.append("float4 _ac_tex(float2 uv) { return float4(image.eval(screen.xy + clamp(_ac_pixel(uv), float2(0.5), screen.zw - 0.5))); }")\n'
new = old + '    if "_ac_texelFetch" in used:\n        head.append("float4 _ac_texelFetch(int2 p) { float2 px = clamp(float2(p) + 0.5, float2(0.5), screen.zw - 0.5); return float4(image.eval(screen.xy + _ac_pixel(px / screen.zw))); }")\n        head.append("float4 _ac_texelFetch(int2 p, int lod) { return _ac_texelFetch(p); }")\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter image sampler helper anchor changed")
source = source.replace(old, new, 1)

# Add a normalized layer-size host input, derived from native layer geometry.
old = '    "acLayerSize": "float2 acLayerSize;",\n'
new = old + '    "acLayerSizeNorm": "float2 acLayerSizeNorm;",\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter AUTO layer-size anchor changed")
source = source.replace(old, new, 1)

# Add composition aspect and per-pixel UV step host uniforms.
old = '    "acLayerSizeNorm": "float2 acLayerSizeNorm;",\n'
new = old + '    "acProporcaoDoNode": "float2 acProporcaoDoNode;",\n    "acEscalaDePixel": "float acEscalaDePixel;",\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter AUTO layer-size extension anchor changed")
source = source.replace(old, new, 1)

old = '    "acLayerSizeNorm": "float2 acLayerSizeNorm;",\n'
new = old + '    "acAspect": "float acAspect;",\n    "acTexelSize": "float2 acTexelSize;",\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter AUTO layer-size extension anchor changed")
source = source.replace(old, new, 1)

old = 'needs_layer = bool(used & {"acLayerSize", "acLayerCenter", "acLayerCenterNorm", "acLayerNorm", "acLayerPivot", "acLayerToScreen"})'
new = 'needs_layer = bool(used & {"acLayerSize", "acLayerSizeNorm", "acLayerCenter", "acLayerCenterNorm", "acLayerNorm", "acLayerPivot", "acLayerToScreen", "acBufferNoPonto"})'
if source.count(old) != 1:
    raise SystemExit("pinned converter layer-host detection anchor changed")
source = source.replace(old, new, 1)

old = '                 "    acLayerSize = layer * _ac_scale;"]'
new = old + '\n        if "acLayerSizeNorm" in used:\n            main.append("    acLayerSizeNorm = acLayerSize / max(acScreenSize, float2(1.0));")'
if source.count(old) != 1:
    raise SystemExit("pinned converter layer-size assignment anchor changed")
source = source.replace(old, new, 1)

# NovaEditor 0.1128.0 writes the texture kind in `src`, while the pinned
# AbsentMotion converter expects `srcType`. Normalize the legacy content alias
# in both parameter discovery and per-stage resource routing. Without this,
# valid input-image shaders are rejected as "texture None".
old = '            if node.get("srcType") == "content":\n'
new = '            if (node.get("srcType") or node.get("src")) == "content":\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter legacy content-texture anchor mismatch")
source = source.replace(old, new, 1)

old = '        ident, kind = t.get("id"), t.get("srcType")\n'
new = (
    '        ident, kind = t.get("id"), t.get("srcType") or t.get("src")\n'
    '        if kind == "backdrop":\n'
    '            kind = "comp"\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter stage texture-source anchor mismatch")
source = source.replace(old, new, 1)

# Normalize Nova's legacy src="buffer" declaration for pass-target validation.
old = '            if name not in textures or textures[name].get("srcType") != "buffer":\n'
new = '            if name not in textures or (textures[name].get("srcType") or textures[name].get("src")) != "buffer":\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter legacy buffer-target anchor mismatch")
source = source.replace(old, new, 1)

# NovaEditor marks non-catalog Unity mesh shaders explicitly. They can contain a
# shared vertex/fragment wrapper with an unmatched #endif and require vertex-stage
# attributes unavailable to a 2D layer. Preserve them as excluded audit rows instead
# of letting a non-catalog source crash the entire 1,991-effect batch.
old = '    info = {"file": path.name, "source_id": real_id, "name": name, "thumb": root.get("thumb")}\n'
new = old + (
    '    if str(root.get("catalog", "true")).strip().lower() in {"false", "0", "no"}:\n'
    '        info["status"] = "excluded"\n'
    '        info["reason"] = "source XML explicitly marks catalog=false (not a standalone 2D effect)"\n'
    '        return info, None, None\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter catalog=false exclusion anchor mismatch")
source = source.replace(old, new, 1)

# Preserve initialized const arrays; SkSL requires their original initializer.
old = '        if (i + 7 < len(toks) and toks[i] in TYPES and is_ident(toks[i + 1]) and toks[i + 2] == "[" and toks[i + 4] == "]"\n'
new = '        if (not (i > 0 and toks[i - 1] == "const") and i + 7 < len(toks) and toks[i] in TYPES and is_ident(toks[i + 1]) and toks[i + 2] == "[" and toks[i + 4] == "]"\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter array-constructor anchor changed")
source = source.replace(old, new, 1)

# Parse Nova pipe-delimited selector labels and preserve source engine values.
old = (
    '            choices = [c for c in node if c.tag in ("choice", "menu")]\n'
    '            if not choices:\n'
    '                continue\n'
    '            values = [int(num(c.get("value"), k)) for k, c in enumerate(choices)]\n'
    '            options = [(text_of(c.get("label"), strings, fallback=str(v)) or str(v))[:40] for c, v in zip(choices, values)]\n'
)
new = (
    '            choices = [c for c in node if c.tag in ("choice", "menu", "option")]\n'
    '            if choices:\n'
    '                values = [int(num(c.get("value"), k)) for k, c in enumerate(choices)]\n'
    '                options = [(text_of(c.get("label"), strings, fallback=str(v)) or str(v))[:40] for c, v in zip(choices, values)]\n'
    '            else:\n'
    '                raw_options = node.get("options")\n'
    '                if raw_options is None:\n'
    '                    continue\n'
    '                options = [(part.strip() or str(k))[:40] for k, part in enumerate(raw_options.split("|"))]\n'
    '                raw_values = node.get("values")\n'
    '                if raw_values is None:\n'
    '                    values = list(range(len(options)))\n'
    '                else:\n'
    '                    values = [int(num(part, k)) for k, part in enumerate(raw_values.split("|"))]\n'
    '                    if len(values) != len(options) or len(set(values)) != len(values):\n'
    '                        raise Unsupported("selector options/values mismatch")\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter selector choice parsing anchor changed")
source = source.replace(old, new, 1)
# Register Nova layout/canvas inputs already provided by the native AM renderer.
old = '    "acTexelSize": "float2 acTexelSize;",\n'
new = old + (
    '    "acCamada": "float2 acCamada;",\n'
    '    "acTamanhoDaCamada": "float2 acTamanhoDaCamada;",\n'
    '    "acEntradaDePe": "int acEntradaDePe;",\n'
    '    "acFrameDuration": "float acFrameDuration;",\n'
    '    "duration": "float duration;",\n'
    '    "acIterationCount": "int acIterationCount;",\n'
    '    "acRascunho": "int acRascunho;",\n'
    '    "acCamera3D": "int acCamera3D;",\n'
    '    "acCameraInvVP": "float4x4 acCameraInvVP;",\n'
    '    "acCameraOlho": "float3 acCameraOlho;",\n'
    '    "acCameraOlhoNova": "float3 acCameraOlhoNova;",\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter Nova AUTO uniform anchor changed")
source = source.replace(old, new, 1)

old = 'needs_layer = bool(used & {"acLayerSize", "acLayerSizeNorm", "acLayerCenter", "acLayerCenterNorm", "acLayerNorm", "acLayerPivot", "acLayerToScreen", "acBufferNoPonto"})'
new = 'needs_layer = bool(used & {"acLayerSize", "acLayerSizeNorm", "acCamada", "acTamanhoDaCamada", "acLayerCenter", "acLayerCenterNorm", "acLayerNorm", "acLayerPivot", "acLayerToScreen", "acBufferNoPonto"})'
if source.count(old) != 1:
    raise SystemExit("pinned converter Nova layer-host detection anchor changed")
source = source.replace(old, new, 1)

old = '                 "    acLayerSize = layer * _ac_scale;"]'
new = old + '\n        if "acCamada" in used:\n            main.append("    acCamada = acLayerSize / max(acScreenSize, float2(1.0));")\n        if "acTamanhoDaCamada" in used:\n            main.append("    acTamanhoDaCamada = acLayerSize;")'
if source.count(old) != 1:
    raise SystemExit("pinned converter Nova normalized layer assignment anchor changed")
source = source.replace(old, new, 1)

old = '            "    acScreenSize = screen.zw;"]'
new = old + '\n    if "acEntradaDePe" in used:\n        main.append("    acEntradaDePe = 1;" if y_up else "    acEntradaDePe = 0;")'
if source.count(old) != 1:
    raise SystemExit("pinned converter Nova input orientation assignment anchor changed")
source = source.replace(old, new, 1)

# Bind Nova's screen-stage legacy geometry names only when the native AM
# renderer provides equivalent screen/layer transforms. Non-screen stages use
# group-plane transforms that are not exposed through this host contract.
old = '    "acLayerToScreen": "float4x4 acLayerToScreen;",\n'
new = old + '    "acCamadaParaTela": "float3x3 acCamadaParaTela;",\n    "acParaTela": "float3x3 acParaTela;",\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter screen-matrix AUTO anchor changed")
source = source.replace(old, new, 1)

old = 'needs_layer = bool(used & {"acLayerSize", "acLayerSizeNorm", "acCamada", "acTamanhoDaCamada", "acLayerCenter", "acLayerCenterNorm", "acLayerNorm", "acLayerPivot", "acLayerToScreen", "acBufferNoPonto"})'
new = 'needs_layer = bool(used & {"acLayerSize", "acLayerSizeNorm", "acCamada", "acTamanhoDaCamada", "acLayerCenter", "acLayerCenterNorm", "acLayerNorm", "acLayerPivot", "acLayerToScreen", "acBufferNoPonto", "acCamadaParaTela", "acParaTela", "fromLayer", "acCamadaNaTela", "acPontoNoBuffer"})'
if source.count(old) != 1:
    raise SystemExit("pinned converter screen-matrix layer-host detection anchor changed")
source = source.replace(old, new, 1)

old = 'def build_sksl(toks, uniforms, setup, reads, y_up, children=(), vert=None):'
new = 'def build_sksl(toks, uniforms, setup, reads, y_up, children=(), vert=None, screen_stage=False):'
if source.count(old) != 1:
    raise SystemExit("pinned converter build_sksl signature anchor changed")
source = source.replace(old, new, 1)

old = '    used = set(toks) | {w for line in setup for w in re.findall(r"\\w+", line)} | set(vert.toks if vert else ())\n'
new = old + '    screen_geometry = {"acParaTela", "acCamadaParaTela"}\n    if used & screen_geometry and not screen_stage:\n        raise OutOfScope("requires native screen-stage layer geometry")\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter screen-stage guard anchor changed")
source = source.replace(old, new, 1)

old = '    head.append("float2 _ac_pixel(float2 uv) { return float2(uv.x, %suv.y) * screen.zw; }" % fy)\n'
new = old + '    if "acTela" in used:\n        head.append("float2 acTela(float2 uv) { return uv; }")\n    if "acBufferNoPonto" in used:\n        head.append("float2 acBufferNoPonto(float2 uv) { float3 p = toLayer * float3(screen.xy + _ac_pixel(uv), 1.0); float2 n = (p.xy / p.z) / max(layer, float2(1.0)); return float2(n.x, %sn.y); }" % fy)\n    if "acCamadaNaTela" in used:\n        head.append("float2 acCamadaNaTela(float2 uv) { float3 a = fromLayer * float3(float2(uv.x, %suv.y) * layer, 1.0); return _ac_norm(a.xy / a.z - screen.xy); }" % fy)\n    if "acPontoNoBuffer" in used:\n        head.append("float2 acPontoNoBuffer(float2 uv) { float3 a = fromLayer * float3(float2(uv.x, %suv.y) * layer, 1.0); return _ac_norm(a.xy / a.z - screen.xy); }" % fy)\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter acTela helper anchor changed")
source = source.replace(old, new, 1)

old = '        if "acLayerToScreen" in used:\n'
new = '        if "acLayerToScreen" in used or "acCamadaParaTela" in used:\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter layer-to-screen helper anchor changed")
source = source.replace(old, new, 1)

old = '                 "    acLayerSize = layer * _ac_scale;"]\n'
new = old + '        if "acCamadaParaTela" in used:\n            main += ["    float2 _ac_ct_o = _ac_layerToNorm(float2(0.0));",\n                     "    float2 _ac_ct_x = _ac_layerToNorm(float2(1.0, 0.0)) - _ac_ct_o;",\n                     "    float2 _ac_ct_y = _ac_layerToNorm(float2(0.0, 1.0)) - _ac_ct_o;",\n                     "    acCamadaParaTela = float3x3(_ac_ct_x.x, _ac_ct_y.x, _ac_ct_o.x, _ac_ct_x.y, _ac_ct_y.y, _ac_ct_o.y, 0.0, 0.0, 1.0);"]\n        if "acParaTela" in used:\n            main.append("    acParaTela = float3x3(1.0);")\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter screen-stage matrix assignment anchor changed")
source = source.replace(old, new, 1)

old = '            return build_sksl(t.toks, uniforms, setup, t.reads or bool(stage.vert and stage.vert.reads), y_up(stage), children, stage.vert)\n'
new = '            return build_sksl(t.toks, uniforms, setup, t.reads or bool(stage.vert and stage.vert.reads), y_up(stage), children, stage.vert, root.get("stage") == "screen")\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter screen-stage build call anchor changed")
source = source.replace(old, new, 1)

# Unity-style NodeVideo shaders use _Time=(t/20,t,2t,3t). The native
# AM renderer supplies local effect time, so bind this exact built-in vector.
old = '    "acParaTela": "float3x3 acParaTela;",\n'
new = old + '    "_Time": "float4 _Time;",\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter Unity _Time AUTO anchor changed")
source = source.replace(old, new, 1)

old = '    if "acTime" in used:\n        head.append("uniform float time;")\n'
new = '    if "acTime" in used or "_Time" in used:\n        head.append("uniform float time;")\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter native time uniform anchor changed")
source = source.replace(old, new, 1)

old = '    if "acTime" in used:\n        main.append("    acTime = time;")\n'
new = old + '    if "_Time" in used:\n        main.append("    _Time = float4(time * 0.05, time, time * 2.0, time * 3.0);")\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter Unity _Time assignment anchor changed")
source = source.replace(old, new, 1)

# The AM host does not expose motion velocity. Refuse these effects rather than inventing a value.
old = '    if any(t in SAMPLERS for t in toks):\n'
new = '    if "acVelocity" in toks and "acVelocity" not in declared_names(toks):\n        raise OutOfScope("needs motion-velocity host data not exposed by native AM")\n    if any(t in SAMPLERS for t in toks):\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter host-input validation anchor changed")
source = source.replace(old, new, 1)


# Keep internal NodeVideo pipeline commands out of AM's standalone 2D image-effect path.
old = "def convert_file(path, taken, patches=(), library=None, helpers=None, texture_dir=None, all_patches=None, fixed=frozenset(), shrink=None):\n"
new = """NOVA_AM_INTERNAL_NODEVIDEO_STAGES = {
    "nv.effect.nodevideo-camera-skybox": "requires a live 3D camera/view-projection and scene input; the standalone AM 2D image host does not provide them",
    "nv.effect.nodevideo-histogram": "requires the NodeVideo histogram storage buffer and channel-selection host stage",
    "nv.effect.nodevideo-waveform": "requires the NodeVideo waveform storage buffer and audio-frame host stage",
    "nv.effect.nodevideo-rendercommand-blend": "is an internal NodeVideo render-command stage, not a standalone AM 2D effect",
    "nv.effect.nodevideo-rendercommand-blend-trans": "requires the NodeVideo render-command transform matrices and stage context",
    "nv.effect.nodevideo-rendercommand-refine": "requires the NodeVideo dynamic kernel-array stage",
    "nv.effect.nodevideo-rendercommand-time-displacement-blit-arr": "requires the NodeVideo historical-frame texture array; AM standalone image shaders expose one current input image",
    "nv.effect.nodevideo-rendercommand-transform2d": "requires NodeVideo motion-warp parameters and current/previous render-command matrices",
    "nv.effect.nodevideo-rendercommand-transform2d-new": "requires NodeVideo motion-warp, segmentation-mask and camera-tracker stage inputs",
    "nv.effect.nodevideo-rendercommand-transform2d-repe-tile": "requires NodeVideo motion-warp and current/previous render-command matrices",
}

NOVA_AM_NATIVE_HOST_GAPS = {
    "nova.effect.bccrippledissolve": "source shader references rd* controls that are absent from its XML parameter/uniform contract",
    "nova.effect.bccripple": "source shader references rp* controls that are absent from its XML parameter/uniform contract",
    "nova.effect.am-motion-blur": "requires per-frame AM motion velocity, rotation, scale and pivot host data not exposed by AbsentMotion 5.5.4's standalone effect shader host",
    "nova.effect.minimax": "requires a current per-pass acIteration index; AbsentMotion 5.5.4 exposes an iteration count but not the current iteration index",
    "nova.effect.aewarp": "requires undeclared mt* tile-warp controls and an expanded-layer input not exposed by the native AM effect host",
}

def normalize_nova_transform_sample_count(source_id, generated_sksl):
    # Nova Transform exposes sample count as float but consumes it as an integer loop bound.
    if source_id != "nova.effect.transform":
        return generated_sksl
    old = "int n=bicubico?min(acAmostras_,6):acAmostras_;"
    new = "int n=int(bicubico?min(acAmostras_,6.0):acAmostras_);"
    if generated_sksl.count(old) != 1:
        raise Unsupported("Nova Transform sample-count cast anchor changed")
    return generated_sksl.replace(old, new, 1)

def normalize_nova_screen_matrix_aliases(shader_source, source_stage):
    # Use AM's current source-buffer transform for Nova's screen-stage matrix alias.
    if source_stage != "screen":
        return shader_source
    return re.sub(r"\\bacParaTela\\b", "fromLayer", shader_source)

def convert_file(path, taken, patches=(), library=None, helpers=None, texture_dir=None, all_patches=None, fixed=frozenset(), shrink=None):
"""
if(source.count(old)!=1):
    raise SystemExit("pinned converter convert_file insertion anchor changed")
source = source.replace(old, new, 1)
for required in (
    "NOVA_AM_INTERNAL_NODEVIDEO_STAGES",
    "NOVA_AM_NATIVE_HOST_GAPS",
    "def normalize_nova_transform_sample_count",
    "def normalize_nova_screen_matrix_aliases",
):
    if required not in source:
        raise SystemExit(f"pinned converter generated block missing: {required}")

old = '            source = frag.text or ""\n'
new = old + '            source = normalize_nova_screen_matrix_aliases(source, stage.root.get("stage"))\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter screen-stage source mapping anchor changed")
source = source.replace(old, new, 1)

old = '    info["category"] = category_of(root, real_id, name)\n'
new = old + (
    '    if real_id in NOVA_AM_INTERNAL_NODEVIDEO_STAGES:\n'
    '        info["status"] = "out of scope"\n'
    '        info["reason"] = NOVA_AM_INTERNAL_NODEVIDEO_STAGES[real_id]\n'
    '        return info, None, None\n'
    '    if real_id in NOVA_AM_NATIVE_HOST_GAPS:\n'
    '        info["status"] = "out of scope"\n'
    '        info["reason"] = NOVA_AM_NATIVE_HOST_GAPS[real_id]\n'
    '        return info, None, None\n'
    '    special_buffer_specs = []\n'
    '    for texture_node in root.iter("texture"):\n'
    '        source_kind = texture_node.get("srcType") or texture_node.get("src")\n'
    '        if source_kind != "buffer":\n'
    '            continue\n'
    '        try:\n'
    '            margin = int(float(texture_node.get("margin") or "0"))\n'
    '        except (TypeError, ValueError):\n'
    '            special_buffer_specs.append(f"{texture_node.get(\'id\')}: invalid margin")\n'
    '            continue\n'
    '        format_name = (texture_node.get("format") or "").strip().lower()\n'
    '        if margin != 0 or format_name:\n'
    '            details = []\n'
    '            if margin:\n'
    '                details.append(f"margin={margin}")\n'
    '            if format_name:\n'
    '                details.append(f"format={format_name}")\n'
    '            special_buffer_specs.append(f"{texture_node.get(\'id\')}: {\', \'.join(details)}")\n'
    '    if special_buffer_specs:\n'
    '        info["status"] = "out of scope"\n'
    '        info["reason"] = "requires nonstandard intermediate-buffer geometry/format (" + "; ".join(special_buffer_specs) + ")"\n'
    '        return info, None, None\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter NodeVideo internal-stage classification anchor changed")
source = source.replace(old, new, 1)

old = '            return build_sksl(t.toks, uniforms, setup, t.reads or bool(stage.vert and stage.vert.reads), y_up(stage), children, stage.vert, root.get("stage") == "screen")\n'
new = (
    '            generated = build_sksl(t.toks, uniforms, setup, t.reads or bool(stage.vert and stage.vert.reads), y_up(stage), children, stage.vert, root.get("stage") == "screen")\n'
    '            return normalize_nova_transform_sample_count(real_id, generated)\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter source-specific SkSL output anchor changed")
source = source.replace(old, new, 1)

# Native bundled Nova catalogue entries use AM’s dynamic EffectDefinition.params list.
# Keep the stricter 32-control limit for untrusted user-installed packs; this only
# raises the pinned source converter limit for APK-bundled, prevalidated effects.
old = '    if len(params) > 32:\n        raise Unsupported(f"{len(params)} settings (the limit is 32)")\n'
new = '    if len(params) > 256:\n        raise Unsupported(f"{len(params)} settings (the limit is 256)")\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter bundled-effect parameter limit anchor changed")
source = source.replace(old, new, 1)

# Arbitrary selected-layer inputs are supported by Ae's dedicated Nova GLES host,
# not by AbsentMotion 5.5.4 EffectDefinition. Keep them out of the AM SkSL catalog
# until AM exposes a real layer-selector binding; never emit an unbound child shader.
old = (
    '        if kind == "content":\n'
    '            content.add(ident)\n'
    '        elif kind == "comp":\n'
)
new = (
    '        if kind == "content":\n'
    '            content.add(ident)\n'
    '        elif kind == "layer":\n'
    '            raise OutOfScope("requires the selected-layer input bridge in Ae Nova GLES; AM 5.5.4 has no arbitrary layer selector")\n'
    '        elif kind == "comp":\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter selected-layer scope guard anchor changed")
source = source.replace(old, new, 1)

# Nova hue-disc is the same three-component colour-wheel control as AM wheel.
old = '        if tag == "slider" and node.get("bias") == "true":\n            name = pid(ident)\n'
new = '        if tag == "hue-disc" or (tag == "slider" and node.get("bias") == "true"):\n            name = pid(ident)\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter hue-disc wheel mapping anchor changed")
source = source.replace(old, new, 1)

# Composition backdrop reads are supported by AM's native `backdrop` child.
# Resolve its dimensions to the scene size and preserve integer pixel-center sampling.
old = '    src = re.sub(r"\\btextureSize\\s*\\(\\s*inputImg\\s*,\\s*0\\s*\\)", "int2(acScreenSize)", src)\n'
new = old + '    src = re.sub(r"\\btextureSize\\s*\\(\\s*(?:comp|backdrop)\\s*,\\s*0\\s*\\)", "int2(acScreenSize)", src)\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter backdrop-size normalization anchor changed")
source = source.replace(old, new, 1)

old = 'READS = ("texture2DCv", "texture2D", "texture", "texture2DLod", "textureLod")'
new = 'READS = ("texture2DCv", "texture2D", "texture", "texture2DLod", "textureLod", "_ac_texelFetch")'
if source.count(old) != 1:
    raise SystemExit("pinned converter integer-fetch read-list anchor changed")
source = source.replace(old, new, 1)

# A direct texelFetch(coord, lod) is Nova's implicit current-image fetch wrapper.
old = '            if not other and not texture_ref(first, textures):\n'
new = (
    '            if t == "_ac_texelFetch" and not other and not texture_ref(first, textures):\n'
    '                if len(args) not in (1, 2) or (len(args) == 2 and args[1] != ["0"]):\n'
    '                    raise Unsupported("implicit texelFetch only supports LOD 0")\n'
    '                fetch_args = []\n'
    '                for index, argument in enumerate(args):\n'
    '                    if index:\n'
    '                        fetch_args.append(",")\n'
    '                    fetch_args.extend(argument)\n'
    '                out += ["_ac_texelFetch", "("] + fetch_args + [")"]\n'
    '                reads = True\n'
    '                i = close + 1\n'
    '                continue\n'
    + old
)
if source.count(old) != 1:
    raise SystemExit("pinned converter implicit texelFetch anchor changed")
source = source.replace(old, new, 1)

# Backdrop integer reads use a separate child helper; other non-content integer
# samplers remain blocked until their exact coordinate/format contracts exist.
old = '                kind, child, _ = others[other]\n'
new = old + (
    '                if t == "_ac_texelFetch":\n'
    '                    if kind != "comp" or len(args) != 3 or args[2] != ["0"]:\n'
    '                        raise OutOfScope("integer texelFetch is supported only for the composition backdrop at LOD 0")\n'
    '                    out += ["_ac_texelFetch_backdrop", "("] + args[1] + [")"]\n'
    '                    children.add(child)\n'
    '                    i = close + 1\n'
    '                    continue\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter backdrop texelFetch branch anchor changed")
source = source.replace(old, new, 1)

# Preserve input-image integer texelFetch semantics rather than changing them to linear texture().
old = '            else:\n                out += ["_ac_tex", "("] + args[1] + [")"]\n                reads = True\n'
new = (
    '            else:\n'
    '                if t == "_ac_texelFetch":\n'
    '                    if len(args) not in (2, 3) or (len(args) == 3 and args[2] != ["0"]):\n'
    '                        raise Unsupported("content texelFetch only supports LOD 0")\n'
    '                    fetch_args = []\n'
    '                    for index, argument in enumerate(args[1:]):\n'
    '                        if index:\n'
    '                            fetch_args.append(",")\n'
    '                        fetch_args.extend(argument)\n'
    '                    out += ["_ac_texelFetch", "("] + fetch_args + [")"]\n'
    '                else:\n'
    '                    out += ["_ac_tex", "("] + args[1] + [")"]\n'
    '                reads = True\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter input texelFetch preservation anchor changed")
source = source.replace(old, new, 1)

# The generated backdrop child is composition-sized; sample exact pixel centers.
old = '    for kind, child in children:\n        if kind == "image":\n'
new = old
# Insert the helper after both child helper variants have been emitted.
tail = '            head.append(f"float4 _ac_tex_{child}(float2 uv) {{ return float4({child}.eval(screen.xy + clamp(_ac_pixel(uv), float2(0.5), screen.zw - 0.5))); }}")\n'
tail_new = tail + (
    '    if ("texture", "backdrop") in children and "_ac_texelFetch_backdrop" in used:\n'
    '        head.append("float4 _ac_texelFetch_backdrop(int2 p) { return _ac_tex_backdrop((float2(p) + 0.5) / max(screen.zw, float2(1.0))); }")\n'
)
if source.count(tail) != 1:
    raise SystemExit("pinned converter backdrop fetch helper insertion anchor changed")
source = source.replace(tail, tail_new, 1)

# The AM/Nova "pre" buffer is the immutable source layer when no earlier pass
# writes that target. Alias it to AM's real input image; if a pass owns "pre",
# the normal stage-buffer path below still wins.
old = (
    '        if kind == "content":\n'
    '            content.add(ident)\n'
    '        elif kind == "layer":\n'
    '            raise OutOfScope("requires the selected-layer input bridge in Ae Nova GLES; AM 5.5.4 has no arbitrary layer selector")\n'
    '        elif kind == "comp":\n'
)
new = (
    '        if kind == "content":\n'
    '            content.add(ident)\n'
    '        elif kind == "layer":\n'
    '            raise OutOfScope("requires the selected-layer input bridge in Ae Nova GLES; AM 5.5.4 has no arbitrary layer selector")\n'
    '        elif kind == "buffer" and ident == "pre" and ident not in stage.own:\n'
    '            content.add(ident)\n'
    '        elif kind == "comp":\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter source-pre buffer alias anchor changed after selected-layer guard")
source = source.replace(old, new, 1)

old = '    src = re.sub(r"\\btextureSize\\s*\\(\\s*inputImg\\s*,\\s*0\\s*\\)", "int2(acScreenSize)", src)\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter source-input dimensions anchor changed")
source = source.replace(old, old, 1)
# Do not rewrite textureSize(pre, 0) globally: per-stage texture routing decides
# whether pre aliases the original content frame or a downsampled pass buffer.

# Resolve textureSize(name, 0) from the declared source/buffer dimensions.
# This preserves downsampled intermediate sizes instead of assuming full-screen size.
old = '        if t in READS and i + 1 < len(toks) and toks[i + 1] == "(":\n'
new = (
    '        if t == "textureSize" and i + 1 < len(toks) and toks[i + 1] == "(":\n'
    '            close = match_close(toks, i + 1)\n'
    '            args = split_top(toks[i + 2:close], ",")\n'
    '            if len(args) != 2 or args[1] != ["0"]:\n'
    '                raise OutOfScope("textureSize only supports declared texture inputs at LOD 0")\n'
    '            other = texture_ref(args[0], others)\n'
    '            content = texture_ref(args[0], textures)\n'
    '            if other:\n'
    '                dimensions = others[other][2]\n'
    '            elif content:\n'
    '                dimensions = ["acScreenSize"]\n'
    '            else:\n'
    '                raise Unsupported(f"textureSize reads {\'\'.join(args[0])}")\n'
    '            out += ["int2", "("] + dimensions + [")"]\n'
    '            i = close + 1\n'
    '            continue\n'
    + old
)
if source.count(old) != 1:
    raise SystemExit("pinned converter textureSize dimension-resolution anchor changed")
source = source.replace(old, new, 1)

# Preserve exact integer texelFetch for source-declared multipass buffers.
# A buffer becomes a child shader only after its producing pass; before then the
# existing stage_textures constant-zero fallback remains unchanged.
old = (
    'class Translated:\n'
    '    def __init__(self, toks, reads, loops, children, kept):\n'
    '        self.toks, self.reads, self.loops, self.children, self.kept = toks, reads, loops, children, kept\n'
)
new = (
    'class Translated:\n'
    '    def __init__(self, toks, reads, loops, children, kept, texel_fetches=None):\n'
    '        self.toks, self.reads, self.loops, self.children, self.kept = toks, reads, loops, children, kept\n'
    '        self.texel_fetches = texel_fetches or {}\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter Translated metadata anchor changed")
source = source.replace(old, new, 1)

old = '    reads = False\n    children = set()\n'
new = old + '    texel_fetches = {}\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter translate child-state anchor changed")
source = source.replace(old, new, 1)

old = '    return Translated(toks, reads, loops.rewritten, children, kept)\n'
new = '    return Translated(toks, reads, loops.rewritten, children, kept, texel_fetches)\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter translate result anchor changed")
source = source.replace(old, new, 1)

old = 'def build_sksl(toks, uniforms, setup, reads, y_up, children=(), vert=None, screen_stage=False):'
new = 'def build_sksl(toks, uniforms, setup, reads, y_up, children=(), vert=None, screen_stage=False, texel_fetches=None):'
if source.count(old) != 1:
    raise SystemExit("pinned converter build_sksl extended signature anchor changed")
source = source.replace(old, new, 1)

# In an already-produced buffer, integer indices map to the exact center of the
# corresponding buffer pixel, using the pass scale reported by stage_textures().
old = (
    '                kind, child, _ = others[other]\n'
    '                if t == "_ac_texelFetch":\n'
    '                    if kind != "comp" or len(args) != 3 or args[2] != ["0"]:\n'
    '                        raise OutOfScope("integer texelFetch is supported only for the composition backdrop at LOD 0")\n'
    '                    out += ["_ac_texelFetch_backdrop", "("] + args[1] + [")"]\n'
    '                    children.add(child)\n'
    '                    i = close + 1\n'
    '                    continue\n'
)
new = (
    '                kind, child, _ = others[other]\n'
    '                if t == "_ac_texelFetch":\n'
    '                    if len(args) != 3 or args[2] != ["0"]:\n'
    '                        raise Unsupported("non-content texelFetch only supports LOD 0")\n'
    '                    if kind == "comp":\n'
    '                        out += ["_ac_texelFetch_backdrop", "("] + args[1] + [")"]\n'
    '                        children.add(child)\n'
    '                    elif kind == "buffer":\n'
    '                        texel_fetches[child] = others[other][2]\n'
    '                        out += ["_ac_texelFetch_" + child, "("] + args[1] + [")"]\n'
    '                        children.add(child)\n'
    '                    elif kind == "constant":\n'
    '                        out += ["float4", "("] + child + [")"]\n'
    '                    else:\n'
    '                        raise OutOfScope("integer texelFetch requires a declared pass buffer or composition backdrop")\n'
    '                    i = close + 1\n'
    '                    continue\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter integer pass-buffer read anchor changed")
source = source.replace(old, new, 1)

old = (
    '    if ("texture", "backdrop") in children and "_ac_texelFetch_backdrop" in used:\n'
    '        head.append("float4 _ac_texelFetch_backdrop(int2 p) { return _ac_tex_backdrop((float2(p) + 0.5) / max(screen.zw, float2(1.0))); }")\n'
)
new = old + (
    '    for child, dimensions in (texel_fetches or {}).items():\n'
    '        dims = format_tokens(dimensions)\n'
    '        head.append("float4 _ac_texelFetch_" + child + "(int2 p) { return _ac_tex_" + child + "((float2(p) + 0.5) / max(float2(" + dims + "), float2(1.0))); }")\n'
)
if source.count(old) != 1:
    raise SystemExit("pinned converter buffer integer-fetch helper anchor changed")
source = source.replace(old, new, 1)

old = '            generated = build_sksl(t.toks, uniforms, setup, t.reads or bool(stage.vert and stage.vert.reads), y_up(stage), children, stage.vert, root.get("stage") == "screen")\n'
new = '            generated = build_sksl(t.toks, uniforms, setup, t.reads or bool(stage.vert and stage.vert.reads), y_up(stage), children, stage.vert, root.get("stage") == "screen", t.texel_fetches)\n'
if source.count(old) != 1:
    raise SystemExit("pinned converter stage texel-fetch metadata call anchor changed")
source = source.replace(old, new, 1)

old = '        elif prev and (is_ident(prev) or is_number(prev)) and (is_ident(t) or is_number(t)):\n'
new = '        elif prev == "-" and t == "-":\n            out.append(" ")\n' + old
if source.count(old) != 1:
    raise SystemExit("pinned converter negative-literal spacing anchor changed")
source = source.replace(old, new, 1)

path.write_text(source, encoding="utf-8")

import os, re
from pathlib import Path
root = Path(os.environ["NOVA_SOURCE_ROOT"])
for name in ("toji-s3d-heart.xml", "toji-s3d-heart2.xml"):
    path = root / "effects_xml" / name
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(r"float\s+sdHeart\s*\([^)]*\)\s*\{[^{}]*\}")
    updated, count = pattern.subn(lambda m: re.sub(r"\bsize\b", "heartSize", m.group(0)), text, count=1)
    if count != 1:
        raise SystemExit(f"{name}: expected one simple sdHeart function for the local-size rename")
    path.write_text(updated, encoding="utf-8")

flame = root / "effects_xml" / "toji-skexnxxflame.xml"
text = flame.read_text(encoding="utf-8")
bad = "vec4(0.,0.,0.,uv*0.6+vec2(.5,.1)).xyz"
good = "vec4(uv*0.6+vec2(.5,.1),0.,0.).xyz"
if text.count(bad) != 1:
    raise SystemExit("Flame shader constructor repair anchor changed")
flame.write_text(text.replace(bad, good, 1), encoding="utf-8")

# The Nova perspective-transform shader passes a content sampler into a helper.
# Native AM's single input image is the same screen-sized source used by its
# _ac_texelFetch wrapper, so express that sampler-size query through the host's
# actual screen-size uniform rather than leaving textureSize(0) after specialization.
perspective = root / "effects_xml" / "nv-nodevideo-effect-distort-perspective-transform.xml"
perspective_text = perspective.read_text(encoding="utf-8")
size_query = "ivec2 T = textureSize(t, 0);"
size_replacement = "ivec2 T = ivec2(acTamanhoDaTela);"
if perspective_text.count(size_query) != 1:
    raise SystemExit("perspective-transform sampler-size patch anchor changed")
perspective.write_text(perspective_text.replace(size_query, size_replacement, 1), encoding="utf-8")

# Lens Blur's first pass samples the original content layer (not its downsampled
# intermediate buffers), so the same native screen-size contract is exact there.
lens_blur = root / "effects_xml" / "nv-nodevideo-effect-blur-lensblur.xml"
lens_text = lens_blur.read_text(encoding="utf-8")
lens_size_query = "ivec2 T = textureSize(img, 0);"
lens_size_replacement = "ivec2 T = ivec2(acTamanhoDaTela);"
if lens_text.count(lens_size_query) != 1:
    raise SystemExit("lens-blur source sampler-size patch anchor changed")
lens_blur.write_text(lens_text.replace(lens_size_query, lens_size_replacement, 1), encoding="utf-8")

# Sapphire Gradient's buffer pixel -> original layer mapping is the native
# screen-to-layer transform already supplied by AbsentMotion's host.
# NodeVideo's 8-bit bitfield insert is rewritten with unsigned-only operations.
sapphire_gradient = root / "effects_xml" / "sapphire-gradient.xml"
sapphire_text = sapphire_gradient.read_text(encoding="utf-8")
if "acBufferNoPonto" not in sapphire_text:
    raise SystemExit("Sapphire Gradient source no longer requests buffer-to-layer mapping")

bitfield_path = root / "effects_xml" / "nv-nodevideo-effect-8bit.xml"
bitfield_text = bitfield_path.read_text(encoding="utf-8")
old_mask = "uint mask = uint(~(int(~0) << uint(bits)) << uint(offset));"
new_mask = "uint mask = ~(0xffffffffu << uint(bits)) << uint(offset);"
if bitfield_text.count(old_mask) != 1:
    raise SystemExit("NodeVideo 8-bit signed bitfield mask anchor changed")
bitfield_path.write_text(bitfield_text.replace(old_mask, new_mask, 1), encoding="utf-8")

# CapCut's acProgress is a keyframable effect control, not an AM automatic.
# Expose it as a normal 0..1 parameter so users can animate the fade/ring explicitly.
progress_defaults = {
    "capcut-fade-in.xml": "1.0",
    "capcut-fade-out.xml": "0.0",
    "capcut-countdown-ring.xml": "0.0",
}
for name, default in progress_defaults.items():
    path = root / "effects_xml" / name
    text = path.read_text(encoding="utf-8")
    if 'id="progress"' not in text:
        if text.count("</params>") != 1:
            raise SystemExit(f"{name}: expected one params closing element for progress control")
        control = f'        <slider id="progress" label="进度" default="{default}" min="0.0" max="1.0" step="0.001" />\n'
        text = text.replace("</params>", control + "    </params>", 1)
    if "acProgress" in text:
        text = text.replace("acProgress", "progress")
    if "acProgress" in text or 'id="progress"' not in text:
        raise SystemExit(f"{name}: native keyframable progress control was not installed")
    path.write_text(text, encoding="utf-8")

# MARKr decorates rasterized text. AM does not expose a text-layout object to
# RuntimeEffect, so make the box and em size explicit keyframable controls.
markr = root / "effects_xml" / "markr.xml"
markr_text = markr.read_text(encoding="utf-8")
if 'id="textSize"' not in markr_text:
    if markr_text.count("</params>") != 1:
        raise SystemExit("MARKr params insertion anchor changed")
    controls = (
        '        <slider id="textSize" label="文字字号（像素）" default="48" min="1" max="500" step="1" />\n'
        '        <point id="textBoxOrigin" label="文字框左上角" defaultX="0.25" defaultY="0.25" />\n'
        '        <point id="textBoxSize" label="文字框宽高" defaultX="0.5" defaultY="0.3" />\n'
    )
    markr_text = markr_text.replace("</params>", controls + "    </params>", 1)
for old_name, new_name in (
    ("acTamanhoDoTexto", "textSize"),
    ("acCaixaDoTexto.x", "textBoxOrigin.x"),
    ("acCaixaDoTexto.y", "textBoxOrigin.y"),
    ("acCaixaDoTexto.z", "textBoxSize.x"),
    ("acCaixaDoTexto.w", "textBoxSize.y"),
):
    if old_name not in markr_text:
        raise SystemExit(f"MARKr text-layout source alias missing: {old_name}")
    markr_text = markr_text.replace(old_name, new_name)
markr.write_text(markr_text, encoding="utf-8")

# S_BlurMoCurves requires both shutter endpoints. Expose the end transform as
# explicit keyframable controls instead of inventing endpoint values at runtime.
blur_curves = root / "effects_xml" / "sapphire-blur-mo-curves.xml"
blur_text = blur_curves.read_text(encoding="utf-8")
if 'id="centerFim"' not in blur_text:
    if blur_text.count("</params>") != 1:
        raise SystemExit("S_BlurMoCurves params insertion anchor changed")
    endpoints = (
        '        <point id="centerFim" label="中心（结束）" defaultX="0.5" defaultY="0.5" />\n'
        '        <slider id="zDistFim" label="深度（结束）" default="1.0" min="0.01" max="10.0" step="0.001" />\n'
        '        <slider id="rotateFim" label="旋转（结束）" default="0.0" min="-720.0" max="720.0" step="0.1" type="angle" />\n'
        '        <slider id="shiftXFim" label="水平位移（结束）" default="0.0" min="-4000.0" max="4000.0" step="0.1" />\n'
        '        <slider id="shiftYFim" label="垂直位移（结束）" default="0.0" min="-4000.0" max="4000.0" step="0.1" />\n'
    )
    blur_text = blur_text.replace("</params>", endpoints + "    </params>", 1)
blur_curves.write_text(blur_text, encoding="utf-8")

# The Transform shader also supports Motion Tile continuation from a preceding
# effect. AM has no implicit effect-chain hand-off, so surface those inputs as
# explicit advanced controls; mtAtivo defaults off to preserve normal transform.
transform = root / "effects_xml" / "transform.xml"
transform_text = transform.read_text(encoding="utf-8")
if 'id="mtAtivo"' not in transform_text:
    if transform_text.count("</params>") != 1:
        raise SystemExit("Transform Motion Tile controls insertion anchor changed")
    mt_controls = (
        '        <slider id="mtAtivo" type="integer" label="启用前置平铺延续" default="0" min="0" max="1" step="1" />\n'
        '        <point id="mtCentro" label="前置平铺中心" defaultX="0.5" defaultY="0.5" />\n'
        '        <point id="mtTam" label="前置平铺尺寸" defaultX="1.0" defaultY="1.0" />\n'
        '        <point id="mtSaida" label="前置平铺输出范围" defaultX="1.0" defaultY="1.0" />\n'
        '        <slider id="mtEspelhar" type="integer" label="前置平铺镜像边缘" default="0" min="0" max="1" step="1" />\n'
        '        <slider id="mtFase" label="前置平铺相位" default="0.0" min="-2.0" max="2.0" step="0.01" />\n'
        '        <slider id="mtFaseH" type="integer" label="前置平铺相位方向" default="0" min="0" max="1" step="1" />\n'
    )
    transform_text = transform_text.replace("</params>", mt_controls + "    </params>", 1)
if 'id="acAmostras"' not in transform_text:
    if transform_text.count("</params>") != 1:
        raise SystemExit("Transform shutter controls insertion anchor changed")
    shutter_controls = (
        '        <slider id="acAmostras" type="integer" label="运动模糊采样数" default="8" min="1" max="16" step="1" />\n'
        '        <point id="anchorPointFim" label="锚点（结束）" defaultX="0.5" defaultY="0.5" min="-1.0" max="2.0" unit="px" />\n'
        '        <point id="positionFim" label="位置（结束）" defaultX="0.5" defaultY="0.5" min="-1.0" max="2.0" unit="px" />\n'
        '        <slider id="scaleHeightFim" label="纵向缩放（结束）" default="1.0" min="-5.0" max="5.0" step="0.01" type="relative-percent" />\n'
        '        <slider id="scaleWidthFim" label="横向缩放（结束）" default="1.0" min="-5.0" max="5.0" step="0.01" type="relative-percent" />\n'
        '        <slider id="skewFim" label="倾斜（结束）" default="0.0" min="-85.0" max="85.0" step="0.1" type="angle" />\n'
        '        <slider id="skewAxisFim" label="倾斜轴（结束）" default="0.0" min="-360.0" max="360.0" step="0.1" type="angle" />\n'
        '        <slider id="rotationFim" label="旋转（结束）" default="0.0" min="-720.0" max="720.0" step="0.1" type="angle" />\n'
        '        <slider id="opacityFim" label="不透明度（结束）" default="1.0" min="0.0" max="1.0" step="0.01" type="relative-percent" />\n'
    )
    transform_text = transform_text.replace("</params>", shutter_controls + "    </params>", 1)
transform.write_text(transform_text, encoding="utf-8")

# NodeVideo's background-gradient stop arrays are serialized outside the XML
# shader contract, which AM cannot bind as dynamic uniform arrays. Port them to
# eight explicit color/position controls and cap the point count to that size.
gradient_path = root / "effects_xml" / "nv-nodevideo-ui-gradient-bkg.xml"
gradient_text = gradient_path.read_text(encoding="utf-8")
if 'id="stop0Color"' not in gradient_text:
    count_line = '<slider id="_point_count" type="integer" label="Point Count" default="4" min="1" max="32" step="1" />'
    if gradient_text.count(count_line) != 1:
        raise SystemExit("NodeVideo gradient point-count anchor changed")
    gradient_text = gradient_text.replace(count_line, count_line.replace('max="32"', 'max="8"').replace('label="Point Count"', 'label="渐变点数"'), 1)
    stops = []
    defaults = ["#FF000000", "#FF242424", "#FF484848", "#FF6D6D6D", "#FF929292", "#FFB6B6B6", "#FFDADADA", "#FFFFFFFF"]
    for i, color in enumerate(defaults):
        pos = i / 7.0
        stops.append(f'        <color id="stop{i}Color" label="渐变颜色 {i+1}" default="{color}" />')
        stops.append(f'        <slider id="stop{i}Position" label="渐变位置 {i+1}" default="{pos:.6f}" min="0.0" max="1.0" step="0.001" />')
    gradient_text = gradient_text.replace("</params>", "\n".join(stops) + "\n    </params>", 1)

shader_open = "<shader><![CDATA["
shader_close = "]]></shader>"
if gradient_text.count(shader_open) != 1 or gradient_text.count(shader_close) != 1:
    raise SystemExit("NodeVideo gradient shader CDATA boundary changed")
gradient_start = gradient_text.index(shader_open) + len(shader_open)
gradient_end = gradient_text.index(shader_close, gradient_start)
gradient_shader = gradient_text[gradient_start:gradient_end]
helpers = []
helpers.append("vec4 gradientColor(int i) {")
for i in range(8):
    helpers.append(f"    if (i == {i}) return stop{i}Color;")
helpers.extend(["    return stop7Color;", "}"])
helpers.append("float gradientPosition(int i) {")
for i in range(8):
    helpers.append(f"    if (i == {i}) return stop{i}Position;")
helpers.extend(["    return stop7Position;", "}"])
if "vec4 gradientColor(int i)" not in gradient_shader:
    if gradient_shader.count("void main()") != 1:
        raise SystemExit("NodeVideo gradient main-function insertion anchor changed")
    gradient_shader = gradient_shader.replace("void main()", "\n".join(helpers) + "\nvoid main()", 1)
    gradient_shader = re.sub(r"_colors\[([^\]]+)\]", r"gradientColor(\1)", gradient_shader)
    gradient_shader = re.sub(r"_color_pos\[([^\]]+)\]", r"gradientPosition(\1)", gradient_shader)
if "_colors[" in gradient_shader or "_color_pos[" in gradient_shader:
    raise SystemExit("NodeVideo gradient still contains unsupported dynamic uniform arrays")
point_count_expr = "u_xlati0 = _point_count + int(0xFFFFFFFFu);"
point_count_replacement = "u_xlati0 = int(_point_count) - 1;"
if gradient_shader.count(point_count_expr) != 1:
    raise SystemExit("NodeVideo gradient integer point-count anchor changed")
gradient_shader = gradient_shader.replace(point_count_expr, point_count_replacement, 1)
gradient_text = gradient_text[:gradient_start] + gradient_shader + gradient_text[gradient_end:]
gradient_path.write_text(gradient_text, encoding="utf-8")

print("Applied local SDF/vector fixes, keyframable CapCut progress, MARKr text-box controls, S_BlurMoCurves endpoints, Transform Motion Tile controls, and eight-stop native gradient controls.")

import sys
import xml.etree.ElementTree as ET
sys.path.insert(0, "absentmotion/tools/alight_fx")
import convert

params, uniforms, replacements, textures, setup = convert.convert_params(
    ET.fromstring('<effect><params><spinner id="smooth" default="0.5" min="0" max="1"/><spinner id="flat" default="0.5" min="0" max="1"/></params></effect>'),
    {},
)
translated = convert.translate("flat in vec2 uv; void main() { float amount = smooth + flat; }",
                               replacements, textures, setup, {})
joined = " ".join(translated.toks)
if "smooth_" not in joined or "flat_" not in joined or "flat in vec2" in joined:
    raise SystemExit(f"interpolation-token parameters or stage qualifiers were mishandled: {joined}")

local = convert.translate("void main() { vec3 flat = vec3(1.0); _ac_out = float4(flat, 1.0); }",
                          {}, set(), [], {})
if "flat_" not in local.toks:
    raise SystemExit("local variable named flat was not renamed for SkSL")

sizes = convert.translate("void main() { float2 px = 1.0 / getTexSize(inputImg.size); }",
                          {}, {"inputImg"}, [], {})
if "getTexSize" in sizes.toks or "inputImg" in sizes.toks or "acScreenSize" not in sizes.toks:
    raise SystemExit(f"content texture dimensions were not normalized: {sizes.toks}")

nested_sizes = convert.translate(
    "void main() { float2 uv = vec2(acScreenNorm.x + 1.0 / getTexSize(inputImg.size).x, acScreenNorm.y); }",
    {}, {"inputImg"}, [], {},
)
if "getTexSize" in nested_sizes.toks or "inputImg" in nested_sizes.toks or "acScreenSize" not in nested_sizes.toks:
    raise SystemExit(f"nested multi-pass content texture size was not normalized: {nested_sizes.toks}")

direct_sizes = convert.translate(
    "void main() { float dx = 1.0 / inputImg.size.x; float dy = 1.0 / inputImg.size.y; }",
    {}, {"inputImg"}, [], {},
)
if "inputImg" in direct_sizes.toks or "acScreenSize" not in direct_sizes.toks:
    raise SystemExit(f"direct multi-pass input texture dimensions were not normalized: {direct_sizes.toks}")

resolution = convert.translate("void main() { float2 px = acResolution; }", {}, set(), [], {})
if "acResolution" in resolution.toks or "acScreenSize" not in resolution.toks:
    raise SystemExit("acResolution was not mapped to the native screen-size host input")

screen_alias = convert.translate(
    "void main() { float2 px = acTamanhoDaTela; float aspect = acAspect; float2 texel = acTexelSize; float2 ratio = acProporcaoDoNode; float scale = acEscalaDePixel; }",
    {}, set(), [], {},
)
screen_alias_sksl = convert.build_sksl(screen_alias.toks, [], [], False, True)
if "float2 acProporcaoDoNode;" not in screen_alias_sksl:
    raise SystemExit("acProporcaoDoNode automatic uniform was not declared")
if "float acEscalaDePixel;" not in screen_alias_sksl:
    raise SystemExit("acEscalaDePixel automatic uniform was not declared")
if "float2 acTexelSize;" not in screen_alias_sksl or "acTexelSize = 1.0 / max(screen.zw, float2(1.0));" not in screen_alias_sksl:
    raise SystemExit("acTexelSize host variable was not generated from composition dimensions")

texture_fetch = convert.translate(
    "void main() { ivec2 dimensions = textureSize(0); vec4 pixel = texelFetch(ivec2(1, 2), 0); vec4 pixel2 = texelFetch(ivec2(3, 4)); }",
    {}, set(), [], {},
)
if "textureSize" in texture_fetch.toks or "texelFetch" in texture_fetch.toks or "_ac_texelFetch" not in texture_fetch.toks:
    raise SystemExit(f"native implicit texelFetch/textureSize were not normalized: {texture_fetch.toks}")
texture_fetch_sksl = convert.build_sksl(texture_fetch.toks, [], [], False, True)
if "float4 _ac_texelFetch(int2 p)" not in texture_fetch_sksl or "float4 _ac_texelFetch(int2 p, int lod)" not in texture_fetch_sksl or "image.eval" not in texture_fetch_sksl:
    raise SystemExit("native integer texture fetch overloads were not emitted")

hex_literals = convert.translate(
    "void main() { uint h = 0x45d9f3bu; uint allBits = 0xFFFFFFFFu; uint implicitMask = 0x80000000; int small = 0x1234; }",
    {}, set(), [], {},
)
hex_tokens = re.sub(r"\s+", "", " ".join(hex_literals.toks))
if (
    "0x" in hex_tokens.lower()
    or "73244475" not in hex_tokens
    or "uint(65535)*uint(65536)+uint(65535)" not in hex_tokens
    or "uint(32768)*uint(65536)+uint(0)" not in hex_tokens
):
    raise SystemExit(f"Nova hexadecimal integer literals were not normalized with 32-bit semantics: {hex_tokens}")

texture_dimensions = convert.translate(
    "void main() { ivec2 dimensions = textureSize(inputImg, 0); }",
    {}, {"inputImg"}, [], {},
)
if "textureSize" in texture_dimensions.toks or "int2" not in texture_dimensions.toks or "acScreenSize" not in texture_dimensions.toks:
    raise SystemExit(f"textureSize(inputImg, 0) was not normalized to native input dimensions: {texture_dimensions.toks}")

layer = convert.translate("void main() { float2 n = acLayerSizeNorm; }", {}, set(), [], {})
built = convert.build_sksl(layer.toks, [], [], False, True)
if "acLayerSizeNorm = acLayerSize / max(acScreenSize" not in built:
    raise SystemExit("acLayerSizeNorm native host binding was not generated")

cast = convert.translate("void main() { float timeB = 1.0; (void)timeB; }", {}, set(), [], {})
if any(cast.toks[i:i+4] == ["(", "void", ")", "timeB"] for i in range(len(cast.toks))):
    raise SystemExit("C-style unused-value suppression remained in SkSL tokens")

try:
    convert.translate("void main() { float2 v = acVelocity; }", {}, set(), [], {})
except convert.OutOfScope:
    pass
else:
    raise SystemExit("missing native AM motion-velocity host input was incorrectly accepted")

legacy_texture_root = ET.fromstring(
    '<effect><params><texture id="inputImg" src="content" /></params></effect>'
)
_, _, _, legacy_textures, _ = convert.convert_params(legacy_texture_root, {})
if "inputImg" not in legacy_textures:
    raise SystemExit("legacy Nova src=content texture was not registered as an AM input")
legacy_stage = convert.Stage(legacy_texture_root, None, 0, 1, None, {})
legacy_pictures = {"stages": [legacy_stage], "images": {}, "shrink": {}}
legacy_content, legacy_others = convert.stage_textures(legacy_stage, legacy_pictures, None)
if legacy_content != {"inputImg"} or legacy_others:
    raise SystemExit(f"legacy Nova content texture stage mapping is invalid: {legacy_content}, {legacy_others}")
legacy_read = convert.translate(
    "void main() { vec4 sampled = texture2D(inputImg, vec2(0.5)); }",
    {}, legacy_textures, [], {},
)
if "_ac_tex" not in legacy_read.toks or "inputImg" in legacy_read.toks:
    raise SystemExit(f"legacy Nova content texture read was not normalized: {legacy_read.toks}")

buffer_texture_root = ET.fromstring(
    '<effect><params><texture id="intermediate" src="buffer" /></params>'
    '<passes><pass target="intermediate" /><pass /></passes>'
    '<shader>void main() { fragColor = vec4(1.0); }</shader></effect>'
)
buffer_stages = convert.stages_of(buffer_texture_root, {}, (None, 1), [0])
if len(buffer_stages) != 2 or buffer_stages[0].target != "b0":
    raise SystemExit("legacy Nova src=buffer pass target was not registered")
buffer_pictures = {"stages": buffer_stages, "images": {}, "shrink": {}}
_, buffer_others = convert.stage_textures(buffer_stages[1], buffer_pictures, None)
if buffer_others.get("intermediate", (None,))[0] != "buffer":
    raise SystemExit(f"legacy Nova intermediate buffer was not routed: {buffer_others}")

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".xml", delete=False) as fixture:
    fixture.write(
        '<effect catalog="false" id="nv.effect.nodevideo-textmeshprossd" '
        'name="TextMeshProSSD"><params><texture id="inputImg" src="content" /></params>'
        '<shader><![CDATA[#endif\nvoid main() { fragColor = vec4(1.0); }]]></shader></effect>'
    )
    catalog_false_path = Path(fixture.name)
try:
    excluded_info, excluded_effect, excluded_meta = convert.convert_file(catalog_false_path, set())
finally:
    catalog_false_path.unlink(missing_ok=True)
if excluded_info.get("status") != "excluded" or excluded_effect is not None or excluded_meta is not None:
    raise SystemExit(f"catalog=false non-2D source was not explicitly excluded: {excluded_info}")

plain_frag_output = convert.translate(
    "void main() { fragColor = vec4(1.0); }", {}, set(), [], {},
)
if "fragColor" in plain_frag_output.toks or "_ac_out" not in plain_frag_output.toks:
    raise SystemExit(f"undeclared Nova fragColor was not routed to AM render output: {plain_frag_output.toks}")
plain_frag_source_output = convert.translate(
    "vec4 fragColor; void main() { fragColor = vec4(1.0); }", {}, set(), [], {},
)
if "fragColor" in plain_frag_source_output.toks or "_ac_out" not in plain_frag_source_output.toks:
    raise SystemExit(f"declared Nova fragColor was not routed to AM render output: {plain_frag_source_output.toks}")
plain_frag_built = convert.build_sksl(plain_frag_source_output.toks, [], [], False, True)
if plain_frag_built.count("float4 _ac_out;") != 1:
    raise SystemExit("Nova fragment output did not retain exactly one native AM output variable")

# Nova options selectors can use non-contiguous source enum values.
selector_root = ET.fromstring(
    '<effect><params><selector id="transferMode" default="4" options="None|Normal|Add" values="1|2|4" /></params></effect>'
)
selector_params, selector_uniforms, selector_repl, _, selector_setup = convert.convert_params(selector_root, {})
if len(selector_params) != 1 or selector_params[0].get("default") != 2:
    raise SystemExit(f"Nova pipe selector default was not mapped to its index: {selector_params}")
if selector_params[0].get("options") != ["None", "Normal", "Add"]:
    raise SystemExit(f"Nova pipe selector labels were not retained: {selector_params}")
if not any("transferMode_v" in line and "_ac_transferMode" in line for line in selector_setup):
    raise SystemExit(f"Nova source enum values were not mapped into the selector uniform: {selector_setup}")

# Preserve const array constructors as initialized SkSL declarations.
const_array = convert.translate(
    "const float WA[3] = float[3](0.0, 0.5, 1.0); void main() { fragColor = vec4(WA[1]); }",
    {}, set(), [], {},
)
const_array_sksl = convert.build_sksl(const_array.toks, [], [], False, True)
if "const float WA[3]" not in const_array_sksl or "float[3]" not in const_array_sksl:
    raise SystemExit("Nova const array constructor was not preserved in generated SkSL")

# Unsuffixed high-bit literals stay signed; an explicit U suffix stays unsigned.
hex_signed = convert.translate(
    "void main() { int a = 0xFFFFFFFF; int b = 0x80000000; uint c = 0xFFFFFFFFu; }",
    {}, set(), [], {},
)
hex_signed_text = re.sub(r"\s+", "", " ".join(hex_signed.toks))
if "-1" not in hex_signed_text or "-2147483648" not in hex_signed_text:
    raise SystemExit(f"Nova signed 32-bit literals were not preserved: {hex_signed_text}")
if "uint(65535)*uint(65536)+uint(65535)" not in hex_signed_text:
    raise SystemExit(f"Nova unsigned high-bit literal was not preserved: {hex_signed_text}")

# Original Nova shader comments may contain 64-bit plugin addresses; they are not GLSL operands.
comment_address_probe = convert.translate(
    "void main() { uint c = 0xFFFFFFFFu; } // original plug-in function 0x1800d83e0\n"
    "/* original runtime entry 0x181044f6c and helper 0x1810301f0 */",
    {}, set(), [], {},
)
comment_address_text = re.sub(r"\s+", "", " ".join(comment_address_probe.toks))
if "0x" in comment_address_text.lower() or "uint(65535)*uint(65536)+uint(65535)" not in comment_address_text:
    raise SystemExit(f"hex addresses in Nova GLSL comments affected code literal conversion: {comment_address_text}")

# An explicit int(uint(...)) cast of a high-bit word is signed, not an
# out-of-range positive SkSL int constant.
signed_cast = convert.translate(
    "void main() { uint x; uint y; float4 TempArray0; TempArray0.x = intBitsToFloat(int(0xFFFFFFE5)); TempArray0.y = intBitsToFloat(int(0xFFFFFFFF)); uint c = 0xFFFFFFFFu; }",
    {}, set(), [], {},
)
signed_cast_text = re.sub(r"\s+", "", " ".join(signed_cast.toks))
explicit_cast_probe = convert.translate(
    "void main() { float a = intBitsToFloat(int(0xFFFFFFE5)); float b = intBitsToFloat(int(0xFFFFFFFFu)); uint c = 0xFFFFFFFFu; }",
    {}, set(), [], {},
)
explicit_cast_text = re.sub(r"\s+", "", " ".join(explicit_cast_probe.toks))
if "intBitsToFloat(-27)" not in explicit_cast_text or "intBitsToFloat(-1)" not in explicit_cast_text:
    raise SystemExit(f"explicit GLSL int(hex) did not preserve signed 32-bit semantics: {explicit_cast_text}")
if "uint(65535)*uint(65536)+uint(65535)" not in explicit_cast_text:
    raise SystemExit(f"explicit signed cast modified unrelated unsigned hex data: {explicit_cast_text}")
if "intBitsToFloat(-27)" not in signed_cast_text or "intBitsToFloat(-1)" not in signed_cast_text:
    raise SystemExit(f"Nova explicit signed 32-bit casts were not preserved: {signed_cast_text}")
if "uint(65535)*uint(65536)+uint(65535)" not in signed_cast_text:
    raise SystemExit(f"Nova explicit signed casts changed an unrelated unsigned bit pattern: {signed_cast_text}")

# AM host-backed layer and frame uniforms must have concrete declarations and assignments.
host_probe = convert.translate(
    "void main() { float2 a = acCamada; float2 b = acTamanhoDaCamada; int o = acEntradaDePe; float dt = acFrameDuration; int n = acIterationCount; int draft = acRascunho; }",
    {}, set(), [], {},
)
host_sksl = convert.build_sksl(host_probe.toks, [], [], False, True)
for declaration in ("float2 acCamada;", "float2 acTamanhoDaCamada;", "int acEntradaDePe;", "float acFrameDuration;", "int acIterationCount;", "int acRascunho;"):
    if declaration not in host_sksl:
        raise SystemExit(f"Nova AM host uniform declaration missing: {declaration}")
if "acCamada = acLayerSize / max(acScreenSize, float2(1.0));" not in host_sksl:
    raise SystemExit("Nova normalized layer rectangle was not bound to acCamada")
if "acTamanhoDaCamada = acLayerSize;" not in host_sksl:
    raise SystemExit("Nova layer pixel dimensions were not bound to acTamanhoDaCamada")
if "acEntradaDePe = 1;" not in host_sksl:
    raise SystemExit("Nova upright input orientation was not preserved")
host_top_down = convert.build_sksl(host_probe.toks, [], [], False, False)
if "acEntradaDePe = 0;" not in host_top_down:
    raise SystemExit("Nova top-down input orientation was not preserved")

# XML selector <option> entries are a native Nova/AM enum format.
option_root = ET.fromstring(
    '<effect><params><selector id="blend" label="Blend" default="0">'
    '<option value="0" label="Add"/><option value="1" label="Cover"/><option value="2" label="Multiply"/>'
    '</selector></params></effect>'
)
option_params, _, option_repl, _, option_setup = convert.convert_params(option_root, {})
if len(option_params) != 1 or option_params[0].get("id") != "blend":
    raise SystemExit(f"selector option elements were not registered as a native choice control: {option_params}")
if option_params[0].get("options") != ["Add", "Cover", "Multiply"]:
    raise SystemExit(f"selector option labels were not preserved: {option_params}")

# Buffer pixel coordinates map back through the real native screen-to-layer matrix.
layer_alias = convert.translate(
    "void main() { vec2 q = acBufferNoPonto(acScreenNorm); fragColor = vec4(q, 0.0, 1.0); }",
    {}, set(), [], {},
)
layer_sksl = convert.build_sksl(layer_alias.toks, [], [], False, True)
if "float2 acBufferNoPonto(float2 uv)" not in layer_sksl or "toLayer * float3(screen.xy + _ac_pixel(uv), 1.0)" not in layer_sksl:
    raise SystemExit("acBufferNoPonto was not bound to the native toLayer transform")

# The screen-stage perspective input uses AM's screen-bound image dimensions.
perspective_root = Path(os.environ["NOVA_SOURCE_ROOT"]) / "effects_xml" / "nv-nodevideo-effect-distort-perspective-transform.xml"
perspective_xml = ET.parse(perspective_root).getroot()
perspective_shader = perspective_xml.findtext("shader") or ""
if "textureSize(t, 0)" in perspective_shader or "ivec2(acTamanhoDaTela)" not in perspective_shader:
    raise SystemExit("perspective transform still contains an unresolved sampler textureSize query")
lens_xml = ET.parse(Path(os.environ["NOVA_SOURCE_ROOT"]) / "effects_xml" / "nv-nodevideo-effect-blur-lensblur.xml").getroot()
lens_shader = lens_xml.findtext("shader") or ""
if "textureSize(img, 0)" in lens_shader or "ivec2(acTamanhoDaTela)" not in lens_shader:
    raise SystemExit("lens blur content sampler still contains an unresolved textureSize query")

# The NodeVideo 8-bit mask now uses a 32-bit unsigned-only bitfield expression.
bitfield_xml = ET.parse(Path(os.environ["NOVA_SOURCE_ROOT"]) / "effects_xml" / "nv-nodevideo-effect-8bit.xml").getroot()
bitfield_shader = bitfield_xml.findtext("shader") or ""
if "int(~0)" in bitfield_shader or "0xffffffffu << uint(bits)" not in bitfield_shader:
    raise SystemExit("NodeVideo 8-bit mask still mixes signed and unsigned bit operations")

# The NodeVideo background gradient uses eight explicit controls, never a dynamic uniform array.
gradient_xml = ET.parse(Path(os.environ["NOVA_SOURCE_ROOT"]) / "effects_xml" / "nv-nodevideo-ui-gradient-bkg.xml").getroot()
gradient_ids = {node.get("id") for node in list(gradient_xml.find("params") or [])}
for i in range(8):
    if f"stop{i}Color" not in gradient_ids or f"stop{i}Position" not in gradient_ids:
        raise SystemExit(f"NodeVideo gradient stop {i} controls are incomplete")
gradient_shader = gradient_xml.findtext("shader") or ""
if "_colors[" in gradient_shader or "_color_pos[" in gradient_shader:
    raise SystemExit("NodeVideo gradient still relies on unsupported uniform arrays")
if "gradientColor(int i)" not in gradient_shader or "gradientPosition(int i)" not in gradient_shader:
    raise SystemExit("NodeVideo gradient control lookup helpers are missing")
if "u_xlati0 = int(_point_count) - 1;" not in gradient_shader:
    raise SystemExit("NodeVideo gradient point count is not explicitly narrowed to an integer")

# The three CapCut progress controls are imported as normal keyframable sliders.
for filename in ("capcut-fade-in.xml", "capcut-fade-out.xml", "capcut-countdown-ring.xml"):
    cap_xml = ET.parse(Path(os.environ["NOVA_SOURCE_ROOT"]) / "effects_xml" / filename).getroot()
    cap_params = cap_xml.find("params")
    ids = {node.get("id") for node in list(cap_params or [])}
    if "progress" not in ids:
        raise SystemExit(f"{filename}: keyframable progress control is missing")
    shader_text = cap_xml.findtext("shader") or ""
    if "acProgress" in shader_text or "progress" not in shader_text:
        raise SystemExit(f"{filename}: shader does not read the normalized progress parameter")

# MARKr exposes explicit layout controls because AM's raster effect host has no text-layout metadata.
markr_xml = ET.parse(Path(os.environ["NOVA_SOURCE_ROOT"]) / "effects_xml" / "markr.xml").getroot()
markr_ids = {node.get("id") for node in list(markr_xml.find("params") or [])}
if not {"textSize", "textBoxOrigin", "textBoxSize"} <= markr_ids:
    raise SystemExit("MARKr manual text layout controls are missing")
markr_shader = markr_xml.findtext("shader") or ""
if "acTamanhoDoTexto" in markr_shader or "acCaixaDoTexto" in markr_shader:
    raise SystemExit("MARKr still references unavailable native text-layout metadata")
for name in ("textSize", "textBoxOrigin", "textBoxSize"):
    if name not in markr_shader:
        raise SystemExit(f"MARKr shader does not consume the explicit {name} control")

# S_BlurMoCurves exposes every required shutter endpoint.
blur_xml = ET.parse(Path(os.environ["NOVA_SOURCE_ROOT"]) / "effects_xml" / "sapphire-blur-mo-curves.xml").getroot()
blur_ids = {node.get("id") for node in list(blur_xml.find("params") or [])}
if not {"centerFim", "zDistFim", "rotateFim", "shiftXFim", "shiftYFim"} <= blur_ids:
    raise SystemExit("S_BlurMoCurves shutter endpoint controls are incomplete")

# Transform's Motion Tile continuation is opt-in and fully parameterized.
transform_xml = ET.parse(Path(os.environ["NOVA_SOURCE_ROOT"]) / "effects_xml" / "transform.xml").getroot()
transform_ids = {node.get("id") for node in list(transform_xml.find("params") or [])}
if not {"mtAtivo", "mtCentro", "mtTam", "mtSaida", "mtEspelhar", "mtFase", "mtFaseH"} <= transform_ids:
    raise SystemExit("Transform Motion Tile continuation controls are incomplete")
if not {"acAmostras", "anchorPointFim", "positionFim", "scaleHeightFim", "scaleWidthFim", "skewFim", "skewAxisFim", "rotationFim", "opacityFim"} <= transform_ids:
    raise SystemExit("Transform motion-shutter endpoint controls are incomplete")

# Native AM screen-stage coordinate aliases use the renderer's real layer transforms.
screen_source = convert.normalize_nova_screen_matrix_aliases(
    "void main() { vec2 uv = acTela(acScreenNorm); vec3 p = inverse(acCamadaParaTela) * vec3(uv, 1.0); "
    "vec2 centerPx = acCentroDaCamadaPx; vec2 center = acCentroDaCamada; mat3 sourceToScreen = acParaTela; }",
    "screen",
)
if "acParaTela" in screen_source or "fromLayer" not in screen_source:
    raise SystemExit("screen-stage Nova matrix alias was not bound to AM fromLayer")
if convert.normalize_nova_screen_matrix_aliases("mat3 m = acParaTela;", "image") != "mat3 m = acParaTela;":
    raise SystemExit("screen matrix alias rewrite leaked into ordinary image effects")
screen_alias = convert.translate(screen_source, {}, set(), [], {})
screen_sksl = convert.build_sksl(screen_alias.toks, [], [], False, True, screen_stage=True)
for required in (
    "float2 acTela(float2 uv) { return uv; }",
    "uniform float3x3 fromLayer;",
    "float3x3 acCamadaParaTela;",
    "acCamadaParaTela = float3x3(",
    "acLayerCenter = _ac_c.xy / _ac_c.z - screen.xy;",
    "acLayerCenterNorm = _ac_norm(acLayerCenter);",
):
    if required not in screen_sksl:
        raise SystemExit(f"native AM screen-stage host mapping missing: {required}")
if "acCentroDaCamadaPx" in screen_sksl or "acCentroDaCamada" in screen_sksl:
    raise SystemExit("legacy layer-center aliases were not normalized to native AM host inputs")
try:
    convert.build_sksl(screen_alias.toks, [], [], False, True, screen_stage=False)
except convert.OutOfScope:
    pass
else:
    raise SystemExit("screen-only layer matrix aliases were incorrectly accepted outside screen stage")

time_probe = convert.translate(
    "void main() { float phase = _Time.y; float sweep = _Time.x + _Time.z; }",
    {}, set(), [], {},
)
time_sksl = convert.build_sksl(time_probe.toks, [], [], False, True)
if "float4 _Time;" not in time_sksl:
    raise SystemExit("Unity _Time automatic uniform was not declared")
if "uniform float time;" not in time_sksl:
    raise SystemExit("Unity _Time was not bound to the native AM local-time uniform")
if "_Time = float4(time * 0.05, time, time * 2.0, time * 3.0);" not in time_sksl:
    raise SystemExit("Unity-compatible _Time vector was not initialized from native AM time")


# Nova Transform is a standalone visual effect; explicitly narrow its float sample control.
transform_probe = "int n=bicubico?min(acAmostras_,6):acAmostras_;"
normalized_transform_probe = convert.normalize_nova_transform_sample_count("nova.effect.transform", transform_probe)
if normalized_transform_probe != "int n=int(bicubico?min(acAmostras_,6.0):acAmostras_);":
    raise SystemExit(f"Nova Transform sample count was not explicitly narrowed: {normalized_transform_probe}")
if convert.normalize_nova_transform_sample_count("nova.effect.other", transform_probe) != transform_probe:
    raise SystemExit("Nova Transform sample-count normalization leaked into an unrelated effect")

# NodeVideo internal render commands remain explicit out-of-scope records until their
# camera, SSBO, temporal-frame and render-command hosts exist in the app.
internal_stage_files = {
    "nv-nodevideo-camera-skybox.xml": "nv.effect.nodevideo-camera-skybox",
    "nv-nodevideo-histogram.xml": "nv.effect.nodevideo-histogram",
    "nv-nodevideo-waveform.xml": "nv.effect.nodevideo-waveform",
    "nv-nodevideo-rendercommand-blend.xml": "nv.effect.nodevideo-rendercommand-blend",
    "nv-nodevideo-rendercommand-blend-trans.xml": "nv.effect.nodevideo-rendercommand-blend-trans",
    "nv-nodevideo-rendercommand-refine.xml": "nv.effect.nodevideo-rendercommand-refine",
    "nv-nodevideo-rendercommand-time-displacement-blit-arr.xml": "nv.effect.nodevideo-rendercommand-time-displacement-blit-arr",
    "nv-nodevideo-rendercommand-transform2d.xml": "nv.effect.nodevideo-rendercommand-transform2d",
    "nv-nodevideo-rendercommand-transform2d-new.xml": "nv.effect.nodevideo-rendercommand-transform2d-new",
    "nv-nodevideo-rendercommand-transform2d-repe-tile.xml": "nv.effect.nodevideo-rendercommand-transform2d-repe-tile",
}
for filename, expected_source_id in internal_stage_files.items():
    stage_path = Path(os.environ["NOVA_SOURCE_ROOT"]) / "effects_xml" / filename
    if not stage_path.is_file():
        raise SystemExit(f"expected NodeVideo internal-stage source is missing: {filename}")
    stage_info, stage_effect, _ = convert.convert_file(stage_path, set())
    if stage_info.get("source_id") != expected_source_id or stage_info.get("status") != "out of scope" or stage_effect is not None:
        raise SystemExit(f"{filename} was not kept as a non-standalone internal stage: {stage_info}")
    if not stage_info.get("reason"):
        raise SystemExit(f"{filename} is missing its explicit host-dependency reason")

# Built-in AM effect definitions use a dynamic parameter list; allow large official Nova controls.
large_count = 228
large_params_root = ET.fromstring(
    '<effect><params>' + "".join(
        f'<slider id="bulk{i}" label="Control {i}" default="0.5" min="0" max="1" step="0.01" />'
        for i in range(large_count)
    ) + '</params></effect>'
)
large_params, large_uniforms, _, _, _ = convert.convert_params(large_params_root, {})
if len(large_params) != large_count or len(large_uniforms) != large_count:
    raise SystemExit(f"AM built-in Nova effects lost controls above 32: {len(large_params)} params / {len(large_uniforms)} uniforms")

too_many_params_root = ET.fromstring(
    '<effect><params>' + "".join(
        f'<slider id="bulk{i}" label="Control {i}" default="0.5" min="0" max="1" step="0.01" />'
        for i in range(257)
    ) + '</params></effect>'
)
try:
    convert.convert_params(too_many_params_root, {})
except convert.Unsupported as exc:
    if "limit is 256" not in str(exc):
        raise SystemExit(f"Nova parameter upper-bound error changed: {exc}")
else:
    raise SystemExit("Nova converter exceeded the bundled 256-control safety bound")

# A selected-layer source is intentionally out of scope for standard AM 5.5.4.
# Ae's Nova GLES runtime separately binds TextureSource::Layer to the user-selected layer.
layer_root = ET.fromstring(
    '<effect id="nova.effect.layer-bridge"><params>'
    '<texture id="inputImg" src="content"/>'
    '<texture id="layerMask" src="layer" label="Mask Layer" empty="transparent"/>'
    '</params></effect>'
)
layer_stage = convert.Stage(layer_root, None, 0, 1, None, {})
try:
    convert.stage_textures(layer_stage, {"stages": [layer_stage], "images": {}, "shrink": {}}, None)
except convert.OutOfScope as exc:
    if "selected-layer input bridge in Ae Nova GLES" not in str(exc):
        raise SystemExit(f"selected-layer AM scope reason changed: {exc}")
else:
    raise SystemExit("AM converter must not emit an unbound selected-layer shader")

# Nova hue-disc maps losslessly to AM's native wheel parameter.
hue_disc_root = ET.fromstring(
    '<effect><params><hue-disc id="tint" label="Tone" default="120,0.8,0.25" /></params></effect>'
)
hue_params, hue_uniforms, _, _, _ = convert.convert_params(hue_disc_root, {})
if len(hue_params) != 1 or hue_params[0].get("type") != "wheel":
    raise SystemExit(f"Nova hue-disc was not mapped to AM wheel control: {hue_params}")
if hue_params[0].get("default") != [120.0, 0.8, 0.25]:
    raise SystemExit(f"Nova hue-disc default components were not preserved: {hue_params}")
if hue_uniforms != ["uniform float3 tint;"]:
    raise SystemExit(f"Nova hue-disc did not create the expected vec3 uniform: {hue_uniforms}")

# Generic textureSize queries use the real declared AM texture-size mapping.
buffer_dims = convert.translate(
    "void main() { ivec2 dims = textureSize(pre, 0); }",
    {}, set(), [], {},
    {"pre": ("buffer", "b0", ["acScreenSize"])},
)
buffer_text = " ".join(buffer_dims.toks)
if "int2" not in buffer_dims.toks or "acScreenSize" not in buffer_text or "pre" in buffer_text:
    raise SystemExit(f"full-size buffer textureSize did not use host composition dimensions: {buffer_text}")

# Sampler parameters in helpers must specialize to the concrete pass buffer.
# This is the pattern used by AM/Nova blur and glow effects (e.g. desfocar(pre,...)).
buffer_helper = convert.translate(
    "vec4 blurBuffer(sampler2D img, vec2 uv) { vec2 dims = vec2(textureSize(img, 0)); return texture(img, uv) + vec4(1.0 / max(dims.x, 1.0)); } "
    "void main() { fragColor = blurBuffer(pre, vec2(0.5)); }",
    {}, set(), [], {},
    {"pre": ("buffer", "b0", ["acScreenSize"])},
)
buffer_helper_text = " ".join(buffer_helper.toks)
if "sampler2D" in buffer_helper.toks or "pre" in buffer_helper.toks or "_ac_tex_b0" not in buffer_helper_text:
    raise SystemExit(f"sampler2D helper did not specialize to the native pass buffer: {buffer_helper_text}")
if "acScreenSize" not in buffer_helper_text or "textureSize" in buffer_helper.toks:
    raise SystemExit(f"sampler2D helper lost the declared buffer dimensions: {buffer_helper_text}")

scaled_dims = convert.translate(
    "void main() { ivec2 dims = textureSize(downImg, 0); }",
    {}, set(), [], {},
    {"downImg": ("buffer", "b1", ["(", "acScreenSize", "*", "0.5", ")"])},
)
scaled_text = " ".join(scaled_dims.toks)
if "int2" not in scaled_dims.toks or "0.5" not in scaled_text or "downImg" in scaled_text:
    raise SystemExit(f"scaled buffer textureSize lost its pass scale: {scaled_text}")

backdrop_dims = convert.translate(
    "void main() { ivec2 dims = textureSize(comp, 0); }",
    {}, set(), [], {},
    {"comp": ("comp", "backdrop", ["acScreenSize"])},
)
if "int2" not in backdrop_dims.toks or "comp" in backdrop_dims.toks:
    raise SystemExit(f"backdrop textureSize did not use declared host dimensions: {backdrop_dims.toks}")

image_dims = convert.translate(
    "void main() { ivec2 dims = textureSize(grainTex, 0); }",
    {}, set(), [], {},
    {"grainTex": ("image", "i0", ["float2", "(", "512.0", ",", "256.0", ")"])},
)
image_text = " ".join(image_dims.toks)
if "512.0" not in image_text or "256.0" not in image_text or "grainTex" in image_text:
    raise SystemExit(f"bundled image textureSize did not preserve source dimensions: {image_text}")

try:
    convert.translate(
        "void main() { ivec2 dims = textureSize(assetTex, 0); }",
        {}, set(), [], {},
        {"assetTex": ("missing", "textures/missing.png", ["acScreenSize"])},
    )
except convert.OutOfScope as exc:
    if "does not include" not in str(exc):
        raise SystemExit(f"missing external image size was not rejected precisely: {exc}")
else:
    raise SystemExit("missing external image textureSize was accepted")

try:
    convert.translate(
        "void main() { ivec2 dims = textureSize(pre, 1); }",
        {}, set(), [], {},
        {"pre": ("buffer", "b0", ["acScreenSize"])},
    )
except convert.Unsupported as exc:
    if "literal LOD 0" not in str(exc):
        raise SystemExit(f"nonzero textureSize LOD rejection changed: {exc}")
else:
    raise SystemExit("nonzero textureSize LOD was accepted")

# A hue-disc without an explicit source default still produces a valid wheel uniform.
hue_default_root = ET.fromstring(
    '<effect><params><hue-disc id="color" label="Color" /></params></effect>'
)
hue_default_params, hue_default_uniforms, _, _, _ = convert.convert_params(hue_default_root, {})
if len(hue_default_params) != 1 or hue_default_params[0].get("type") != "wheel":
    raise SystemExit(f"Nova hue-disc without a default was not mapped to an AM wheel: {hue_default_params}")
if hue_default_params[0].get("default") != [0, 0, 0]:
    raise SystemExit(f"Nova hue-disc fallback components changed: {hue_default_params}")
if hue_default_uniforms != ["uniform float3 color;"]:
    raise SystemExit(f"Nova default hue-disc did not create one vec3 uniform: {hue_default_uniforms}")

# The existing slider bias wheel path remains unchanged beside hue-disc.
bias_wheel_root = ET.fromstring(
    '<effect><params><slider id="tint" label="Tint" bias="true" default="60,0.9,-0.2" /></params></effect>'
)
bias_wheel_params, bias_wheel_uniforms, _, _, _ = convert.convert_params(bias_wheel_root, {})
if len(bias_wheel_params) != 1 or bias_wheel_params[0].get("type") != "wheel":
    raise SystemExit(f"Legacy bias slider stopped mapping to AM wheel: {bias_wheel_params}")
if bias_wheel_params[0].get("default") != [60.0, 0.9, -0.2]:
    raise SystemExit(f"Legacy bias wheel defaults changed: {bias_wheel_params}")
if bias_wheel_uniforms != ["uniform float3 tint;"]:
    raise SystemExit(f"Legacy bias wheel uniform changed: {bias_wheel_uniforms}")

# AM's composition backdrop is a real child shader. Keep texelFetch pixel-center
# semantics while routing it to the native backdrop child and scene dimensions.
backdrop_translation = convert.translate(
    "void main() { ivec2 T = textureSize(comp, 0); vec4 c = texelFetch(comp, ivec2(3, 2), 0); fragColor = c; }",
    {}, {"inputImg"}, [], {},
    others={"comp": ("comp", "backdrop", ["acScreenSize"])},
)
if "textureSize" in backdrop_translation.toks or "acScreenSize" not in backdrop_translation.toks:
    raise SystemExit(f"backdrop textureSize was not mapped to the scene size: {backdrop_translation.toks}")
if "backdrop" not in backdrop_translation.children or "_ac_texelFetch_backdrop" not in backdrop_translation.toks:
    raise SystemExit(f"backdrop integer fetch did not retain the backdrop child: {backdrop_translation.toks}")
backdrop_sksl = convert.build_sksl(
    backdrop_translation.toks, [], [], backdrop_translation.reads, True,
    [("texture", "backdrop")],
)
if "uniform shader backdrop;" not in backdrop_sksl or "float4 _ac_texelFetch_backdrop(int2 p)" not in backdrop_sksl:
    raise SystemExit("native backdrop integer-fetch uniform/helper was not generated")
if "backdrop.eval(screen.xy" not in backdrop_sksl:
    raise SystemExit("native backdrop integer-fetch helper is not sampling the backdrop child")

# A non-targeted "pre" buffer is the original source frame, not a zero-filled pass buffer.
pre_root = ET.fromstring(
    '<effect><params><texture id="inputImg" src="content"/>'
    '<texture id="pre" src="buffer"/></params></effect>'
)
pre_stage = convert.Stage(pre_root, None, 0, 1, None, {})
pre_content, pre_others = convert.stage_textures(
    pre_stage, {"stages": [pre_stage], "images": {}, "shrink": {}}, None,
)
if pre_content != {"inputImg", "pre"} or "pre" in pre_others:
    raise SystemExit(f"source pre buffer was not aliased to AM image input: {pre_content}, {pre_others}")
pre_translation = convert.translate(
    "void main() { ivec2 T = textureSize(pre, 0); fragColor = texture(pre, vec2(0.5)); }",
    {}, pre_content, [], {},
)
if "pre" in pre_translation.toks or "acScreenSize" not in pre_translation.toks:
    raise SystemExit(f"source pre alias or dimensions were not normalized: {pre_translation.toks}")

# A pass-owned buffer named pre must remain an intermediate, not the main image.
# This example is downsampled, so textureSize(pre, 0) must use its actual 0.5 scale.
pre_buffer_stage = convert.Stage(pre_root, "b0", 0, 2, None, {})
pre_stage_owned = convert.Stage(pre_root, None, 1, 1, None, {"pre": "b0"})
owned_content, owned_others = convert.stage_textures(
    pre_stage_owned, {"stages": [pre_buffer_stage, pre_stage_owned], "images": {}, "shrink": {}}, None,
)
if "pre" in owned_content or owned_others.get("pre", (None,))[0] != "buffer":
    raise SystemExit(f"pass-owned pre buffer was incorrectly aliased to the source image: {owned_content}, {owned_others}")
pre_buffer_size = convert.translate(
    "void main() { ivec2 T = textureSize(pre, 0); }",
    {}, owned_content, [], {}, others=owned_others,
)
if "pre" in pre_buffer_size.toks or "0.5" not in pre_buffer_size.toks:
    raise SystemExit(f"pass-owned pre textureSize ignored its downsample ratio: {pre_buffer_size.toks}, {owned_others}")

# textureSize uses the actual source dimensions: full input, backdrop and scaled buffers.
texture_size_translation = convert.translate(
    "void main() { ivec2 inputSize = textureSize(inputImg, 0); ivec2 downSize = textureSize(downImg, 0); ivec2 backdropSize = textureSize(comp, 0); }",
    {}, {"inputImg"}, [], {},
    others={
        "downImg": ("buffer", "downImg", ["(", "acScreenSize", "*", "0.5", ")"]),
        "comp": ("comp", "backdrop", ["acScreenSize"]),
    },
)
if "textureSize" in texture_size_translation.toks or "downImg" in texture_size_translation.toks or "comp" in texture_size_translation.toks:
    raise SystemExit(f"textureSize texture identifiers were not resolved: {texture_size_translation.toks}")
if "0.5" not in texture_size_translation.toks or "acScreenSize" not in texture_size_translation.toks:
    raise SystemExit(f"scaled textureSize did not preserve the declared buffer dimensions: {texture_size_translation.toks}")
try:
    convert.translate(
        "void main() { ivec2 downSize = textureSize(downImg, 1); }",
        {}, {"inputImg"}, [], {},
        others={"downImg": ("buffer", "downImg", ["acScreenSize"])},
    )
except convert.OutOfScope:
    pass
else:
    raise SystemExit("nonzero textureSize LOD should remain out of scope")

# NodeVideo screen effects use texelFetch through a highp sampler2D helper.
# Verify specialization to a concrete pass target and preserve pixel-center sampling.
node_buffer_fetch = convert.translate(
    "vec4 texelDePe(highp sampler2D img) { "
    "ivec2 T = textureSize(img, 0); "
    "ivec2 p = ivec2(min(floor(acScreenNorm * vec2(T)), vec2(T) - 1.0)); "
    "return texelFetch(img, p, 0); "
    "} "
    "void main() { fragColor = texelDePe(saidaRt); }",
    {}, set(), [], {},
    others={"saidaRt": ("buffer", "b2", ["acScreenSize"])},
)
if "sampler2D" in node_buffer_fetch.toks or "saidaRt" in node_buffer_fetch.toks:
    raise SystemExit(f"highp sampler helper was not specialized to its pass buffer: {node_buffer_fetch.toks}")
if "_ac_texelFetch_b2" not in node_buffer_fetch.toks or node_buffer_fetch.texel_fetches != {"b2": ["acScreenSize"]}:
    raise SystemExit(f"pass-buffer texelFetch did not retain its child and size: {node_buffer_fetch.toks}, {node_buffer_fetch.texel_fetches}")
node_buffer_sksl = convert.build_sksl(
    node_buffer_fetch.toks, [], [], node_buffer_fetch.reads, True,
    [("texture", "b2")], None, False, node_buffer_fetch.texel_fetches,
)
if "uniform shader b2;" not in node_buffer_sksl or "float4 _ac_texelFetch_b2(int2 p)" not in node_buffer_sksl:
    raise SystemExit("native buffer integer-fetch helper was not emitted")
if "(float2(p) + 0.5) / max(float2(acScreenSize), float2(1.0))" not in node_buffer_sksl:
    raise SystemExit("full-size buffer integer fetch lost pixel-center mapping")

# Preserve the declared downsample ratio when mapping integer coordinates to UV.
scaled_buffer_fetch = convert.translate(
    "void main() { fragColor = texelFetch(downImg, ivec2(3, 2), 0); }",
    {}, set(), [], {},
    others={"downImg": ("buffer", "b3", ["(", "acScreenSize", "*", "0.5", ")"])},
)
scaled_buffer_sksl = convert.build_sksl(
    scaled_buffer_fetch.toks, [], [], scaled_buffer_fetch.reads, True,
    [("texture", "b3")], None, False, scaled_buffer_fetch.texel_fetches,
)
scaled_buffer_compact = re.sub(r"\\s+", "", scaled_buffer_sksl)
if "float4 _ac_texelFetch_b3(int2 p)" not in scaled_buffer_sksl or "acScreenSize*0.5" not in scaled_buffer_compact:
    raise SystemExit(f"scaled buffer integer fetch did not preserve pass dimensions: {scaled_buffer_sksl}")

# Before a pass target is produced, it remains the existing transparent/zero fallback.
future_buffer_fetch = convert.translate(
    "void main() { fragColor = texelFetch(saidaRt, ivec2(3, 2), 0); }",
    {}, set(), [], {},
    others={"saidaRt": ("constant", ["0.0", ",", "0.0", ",", "0.0", ",", "0.0"], ["acScreenSize"])},
)
if "_ac_texelFetch_saidaRt" in future_buffer_fetch.toks or "0.0" not in future_buffer_fetch.toks:
    raise SystemExit("future pass buffer did not retain its zero-filled pre-pass fallback")

try:
    convert.translate(
        "void main() { fragColor = texelFetch(saidaRt, ivec2(3, 2), 1); }",
        {}, set(), [], {},
        others={"saidaRt": ("buffer", "b2", ["acScreenSize"])},
    )
except convert.Unsupported as exc:
    if "LOD 0" not in str(exc):
        raise SystemExit(f"nonzero buffer texelFetch LOD rejection changed: {exc}")
else:
    raise SystemExit("nonzero buffer texelFetch LOD was accepted")

# Intermediate render targets with margins or non-default formats must never be
# promoted to AM's ordinary image-child model, even if their shaders only compile.
for attrs, expected in (
    ('margin="256"', "margin=256"),
    ('margin="128"', "margin=128"),
    ('format="srgb"', "format=srgb"),
):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".xml", delete=False) as fixture:
        fixture.write(
            '<effect id="nova.effect.buffer-contract"><params>'
            f'<texture id="bufferIn" src="buffer" {attrs}/>'
            '</params><passes><pass target="bufferIn"/><pass/></passes>'
            '<shader><![CDATA[void main() { fragColor = texelFetch(bufferIn, ivec2(2, 3), 0); }]]></shader></effect>'
        )
        guarded_path = Path(fixture.name)
    try:
        guarded_info, guarded_effect, guarded_meta = convert.convert_file(guarded_path, set())
    finally:
        guarded_path.unlink(missing_ok=True)
    if guarded_info.get("status") != "out of scope" or guarded_effect is not None:
        raise SystemExit(f"buffer with {expected} was incorrectly converted to AM SkSL: {guarded_info}")
    if expected not in guarded_info.get("reason", ""):
        raise SystemExit(f"buffer safety audit omitted {expected}: {guarded_info}")

# Verify unsigned shift operands and the point-to-screen host adapters used by converted Nova effects.
shift_probe = convert.translate(
    "uvec2 a; uint s; int n; void main() { uint x = a.y >> n; uint y = s << (32-n); uint z = uint(n) << 20; uint w = s >> 3u; uvec2 h; uint v = (h.x << 16u) & 255u; }",
    {}, set(), [], {},
)
shift_probe_text = "".join(shift_probe.toks)
for expected in ("a.y>>uint(n)", "s<<uint((32-n))", "uint(n)<<uint(20)", "s>>uint(3)", "h.x<<uint(16)", "&uint(255)"):
    if expected not in shift_probe_text:
        raise SystemExit(f"unsigned shift/constant normalization missing {expected}: {shift_probe_text}")
scope_probe = convert.translate(
    "uvec2 shiftUnsigned(uvec2 a, int n) { return uvec2(a.x >> n, a.y << (32-n)); } int shiftSigned(int a, int n) { return a >> n; } void main() { uvec2 r = shiftUnsigned(uvec2(1), 2); int q = shiftSigned(8, 1); _ac_out = float4(float(r.x) + float(q)); }",
    {}, set(), [], {},
)
scope_probe_text = "".join(scope_probe.toks)
for expected in ("a.x>>uint(n)", "a.y<<uint((32-n))", "returna>>n"):
    if expected not in scope_probe_text:
        raise SystemExit(f"function-scoped shift typing missing {expected}: {scope_probe_text}")
if "returna>>uint(n)" in scope_probe_text:
    raise SystemExit(f"signed shift was incorrectly coerced: {scope_probe_text}")
helper_probe = convert.build_sksl(
    ["void", "main", "(", ")", "{", "vec2", "a", "=", "acCamadaNaTela", "(", "vec2", "(", "0.5", ")", ")", ";",
     "vec2", "b", "=", "acPontoNoBuffer", "(", "a", ")", ";", "_ac_out", "=", "float4", "(", "b", ",", "0.0", ",", "1.0", ")", ";", "}"],
    [], [], True, True,
)
if "float2 acCamadaNaTela(float2 uv)" not in helper_probe or "float2 acPontoNoBuffer(float2 uv)" not in helper_probe:
    raise SystemExit("native AM did not emit the layer-to-screen coordinate helpers")

print("Native AM converter compatibility regressions passed.")

# AM's native choice controls are integer indices; accept int uniforms for choices.
lint_path = Path("absentmotion/tools/effect_lint.py")
lint_source = lint_path.read_text(encoding="utf-8")
old = '"choice": {"float"}'
new = '"choice": {"float", "int"}'
if lint_source.count(old) != 1:
    raise SystemExit("pinned AM choice-uniform lint anchor changed")
lint_source = lint_source.replace(old, new, 1)

# AM has a native three-component colour-wheel control. Keep the metadata linter
# in sync with EffectParam.Kinds and the converter's float3 uniform contract.
wheel_kinds_old = 'KINDS = {"float", "angle", "point", "color", "switch", "choice", "text"}'
wheel_kinds_new = 'KINDS = {"float", "angle", "point", "wheel", "color", "switch", "choice", "text"}'
if lint_source.count(wheel_kinds_old) != 1:
    raise SystemExit("pinned AM wheel-kind lint anchor changed")
lint_source = lint_source.replace(wheel_kinds_old, wheel_kinds_new, 1)

wheel_uniform_old = '"choice": {"float", "int"}, "switch": {"float"}'
wheel_uniform_new = '"choice": {"float", "int"}, "wheel": {"float3"}, "switch": {"float"}'
if lint_source.count(wheel_uniform_old) != 1:
    raise SystemExit("pinned AM wheel-uniform lint anchor changed")
lint_source = lint_source.replace(wheel_uniform_old, wheel_uniform_new, 1)

wheel_validation_anchor = '''        elif kind == "choice":
            options = p.get("options") or []'''
wheel_validation_replacement = '''        elif kind == "wheel":
            if not (
                isinstance(default, list)
                and len(default) == 3
                and all(
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and value == value
                    and abs(value) != float("inf")
                    for value in default
                )
            ):
                here(f"{pid}: wheel default {default!r} is not three finite numbers")
        elif kind == "choice":
            options = p.get("options") or []'''
if lint_source.count(wheel_validation_anchor) != 1:
    raise SystemExit("pinned AM wheel-default lint anchor changed")
lint_source = lint_source.replace(wheel_validation_anchor, wheel_validation_replacement, 1)

for expected in (
    'KINDS = {"float", "angle", "point", "wheel", "color"',
    '"wheel": {"float3"}',
    'wheel default {default!r} is not three finite numbers',
):
    if expected not in lint_source:
        raise SystemExit(f"AM wheel lint patch missing {expected}")
lint_path.write_text(lint_source, encoding="utf-8")
