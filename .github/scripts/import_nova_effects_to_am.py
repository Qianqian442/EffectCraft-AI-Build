#!/usr/bin/env python3
"""Import validated Nova image effects into AbsentMotion's native SkSL EffectCatalog."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from PIL import Image

MARKER = "NOVA_ARCHIVE_EFFECT_PORT_V1"

EFFECTS = [
    {
        "id": "nova-vignette",
        "name": "暗角",
        "category": "color",
        "description": "以可调中心、半径、柔和度和颜色为画面添加椭圆暗角。",
        "aliases": ["Vignette", "Nova Vignette", "nova.effect.vignette"],
        "params": [
            {"id": "center", "label": "中心", "type": "point", "default": [0.5, 0.5]},
            {"id": "radius", "label": "半径", "type": "float", "default": 0.75, "min": 0.0, "max": 2.0, "step": 0.01},
            {"id": "softness", "label": "柔和度", "type": "float", "default": 0.45, "min": 0.01, "max": 1.5, "step": 0.01},
            {"id": "amount", "label": "强度", "type": "float", "default": 0.7, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "tint", "label": "色调", "type": "color", "default": "#000000"},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL implementation based on the supplied Nova image-stage contract.
uniform shader image;
uniform float2 size;
uniform float2 center;
uniform float radius;
uniform float softness;
uniform float amount;
uniform float4 tint;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float2 uv = coord / size;
    float2 offset = (uv - center) * float2(size.x / max(size.y, 1.0), 1.0) * 2.0;
    float distance = length(offset);
    float mask = 1.0 - smoothstep(radius, radius + max(softness, 0.0001), distance);
    float factor = mix(1.0, mask, clamp(amount, 0.0, 1.0));
    return half4(mix(tint.rgb, float3(src.rgb), factor), src.a);
}}
""",
        "cover_file": "nova-effect-vignette.png",
    },
    {
        "id": "nova-capcut-posterize",
        "name": "色调分离（CapCut）",
        "category": "color",
        "description": "按每个 RGB 通道的层级数量减少颜色阶数。",
        "aliases": ["Posterize (CapCut)", "CapCut Posterize", "nova.effect.capcut.posterize"],
        "params": [
            {"id": "levels", "label": "颜色层级", "type": "float", "default": 6.0, "min": 2.0, "max": 16.0, "step": 1.0},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied CapCut posterize shader.
uniform shader image;
uniform float levels;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float n = clamp(floor(levels + 0.5), 2.0, 16.0);
    float3 result = floor(float3(src.rgb) * n) / max(n - 1.0, 1.0);
    return half4(result, src.a);
}}
""",
        "cover_file": "nova-effect-capcut-posterize.png",
    },
    {
        "id": "nova-gm-scanlines",
        "name": "扫描线",
        "category": "distort",
        "description": "以可调密度、强度和滚动速度生成动态扫描线。",
        "aliases": ["Scanlines", "GM Scanlines", "gm.custom.scanlines"],
        "params": [
            {"id": "density", "label": "密度", "type": "float", "default": 400.0, "min": 50.0, "max": 2000.0, "step": 10.0},
            {"id": "strength", "label": "强度", "type": "float", "default": 0.35, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "roll", "label": "滚动速度", "type": "float", "default": 0.0, "min": 0.0, "max": 20.0, "step": 0.05},
            {"id": "mixAmt", "label": "效果强度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied GM scanlines shader.
uniform shader image;
uniform float2 size;
uniform float time;
uniform float density;
uniform float strength;
uniform float roll;
uniform float mixAmt;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float y = (coord.y / max(size.y, 1.0)) * density + time * roll;
    float wave = 0.5 + 0.5 * sin(y * 6.2831853);
    float line = mix(1.0 - strength, 1.0, wave);
    float factor = mix(1.0, line, mixAmt);
    return half4(float3(src.rgb) * factor, src.a);
}}
""",
        "cover_file": "nova-effect-gm-scanlines.png",
    },
    {
        "id": "nova-capcut-invert",
        "name": "反相（CapCut）",
        "category": "color",
        "description": "将 RGB 颜色反相，并可混合原始画面。",
        "aliases": ["Invert (CapCut)", "nova.effect.capcut.invert"],
        "params": [{"id": "amount", "label": "强度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}],
        "sksl": f"""// {MARKER}: clean native SkSL port of CapCut invert.
uniform shader image;
uniform float amount;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    return half4(mix(float3(src.rgb), 1.0 - float3(src.rgb), clamp(amount, 0.0, 1.0)), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-invert.png",
    },
    {
        "id": "nova-capcut-sepia",
        "name": "棕褐色（CapCut）",
        "category": "color",
        "description": "使用棕褐色矩阵进行复古色调处理。",
        "aliases": ["Sepia (CapCut)", "nova.effect.capcut.sepia"],
        "params": [{"id": "amount", "label": "强度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}],
        "sksl": f"""// {MARKER}: clean native SkSL port of CapCut sepia.
uniform shader image;
uniform float amount;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float3 c = float3(src.rgb);
    float3 sepia = float3(dot(c, float3(0.393, 0.769, 0.189)), dot(c, float3(0.349, 0.686, 0.168)), dot(c, float3(0.272, 0.534, 0.131)));
    return half4(mix(c, sepia, clamp(amount, 0.0, 1.0)), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-sepia.png",
    },
    {
        "id": "nova-capcut-temperature",
        "name": "色温（CapCut）",
        "category": "color",
        "description": "调整画面冷暖和绿色/洋红色偏移。",
        "aliases": ["Temperature (CapCut)", "nova.effect.capcut.temperature"],
        "params": [
            {"id": "temp", "label": "冷暖", "type": "float", "default": 0.0, "min": -1.0, "max": 1.0, "step": 0.01},
            {"id": "tint", "label": "绿/洋红", "type": "float", "default": 0.0, "min": -1.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of CapCut temperature.
uniform shader image;
uniform float temp;
uniform float tint;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float3 c = float3(src.rgb);
    c.r += temp * 0.15 - tint * 0.075;
    c.g += tint * 0.15;
    c.b -= temp * 0.15 + tint * 0.075;
    return half4(clamp(c, 0.0, 1.0), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-temperature.png",
    },
    {
        "id": "nova-capcut-saturation",
        "name": "饱和度（CapCut）",
        "category": "color",
        "description": "按亮度混合灰度与原始颜色，调整饱和度。",
        "aliases": ["Saturation (CapCut)", "nova.effect.capcut.saturation"],
        "params": [{"id": "amount", "label": "饱和度", "type": "float", "default": 0.3, "min": -1.0, "max": 2.0, "step": 0.01}],
        "sksl": f"""// {MARKER}: clean native SkSL port of CapCut saturation.
uniform shader image;
uniform float amount;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float3 c = float3(src.rgb);
    float gray = dot(c, float3(0.299, 0.587, 0.114));
    return half4(clamp(mix(float3(gray), c, 1.0 + amount), 0.0, 1.0), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-saturation.png",
    },
    {
        "id": "nova-am-exposure",
        "name": "曝光/伽马（AM）",
        "category": "color",
        "description": "依次调整偏移、伽马曲线和曝光增益。",
        "aliases": ["Exposure / Gamma (AM)", "nova.effect.am-exposure"],
        "params": [
            {"id": "exposure", "label": "曝光", "type": "float", "default": 0.0, "min": -2.0, "max": 2.0, "step": 0.01},
            {"id": "gamma", "label": "伽马", "type": "float", "default": 1.0, "min": 0.01, "max": 9.99, "step": 0.005},
            {"id": "offset", "label": "偏移", "type": "float", "default": 0.0, "min": -0.9, "max": 0.9, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: native SkSL implementation of the AM exposure/gamma order.
uniform shader image;
uniform float exposure;
uniform float gamma;
uniform float offset;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float a = float(src.a);
    if (a <= 0.0) return half4(0.0);
    float3 c = floor(float3(src.rgb) * a * 255.0 + 0.5) / 255.0;
    c = c + float3(offset) * a;
    c = pow(max(c, float3(0.0)), float3(1.0 / clamp(gamma, 0.01, 9.99)));
    c *= exp2(exposure);
    float3 outColor = min(clamp(c, 0.0, 1.0) / a, 1.0);
    return half4(outColor, a);
}}
""",
        "cover_file": "nova-effect-am-exposure.png",
    },
    {
        "id": "nova-capcut-threshold",
        "name": "黑白阈值（CapCut）",
        "category": "stylize",
        "description": "根据亮度阈值将画面转换为黑白效果，可调整过渡柔和度。",
        "aliases": ["Threshold (CapCut)", "nova.effect.capcut.threshold"],
        "params": [
            {"id": "level", "label": "阈值", "type": "float", "default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "softness", "label": "柔和度", "type": "float", "default": 0.02, "min": 0.0, "max": 0.2, "step": 0.005},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of CapCut threshold.
uniform shader image;
uniform float level;
uniform float softness;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float y = dot(float3(src.rgb), float3(0.299, 0.587, 0.114));
    float edge = max(softness, 0.000001);
    float v = smoothstep(level - edge, level + edge, y);
    return half4(float3(v), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-threshold.png",
    },
    {
        "id": "nova-capcut-vignette",
        "name": "暗角（CapCut）",
        "category": "stylize",
        "description": "按强度、柔和度和形状调整画面边缘暗角。",
        "aliases": ["Vignette (CapCut)", "nova.effect.capcut.vignette"],
        "params": [
            {"id": "amount", "label": "强度", "type": "float", "default": 0.6, "min": 0.0, "max": 1.5, "step": 0.01},
            {"id": "softness", "label": "柔和度", "type": "float", "default": 0.6, "min": 0.05, "max": 1.0, "step": 0.01},
            {"id": "roundness", "label": "形状", "type": "float", "default": 1.0, "min": 0.5, "max": 2.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of CapCut vignette.
uniform shader image;
uniform float2 size;
uniform float amount;
uniform float softness;
uniform float roundness;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float2 uv = coord / size;
    float2 d = (uv - 0.5) * float2(roundness, 1.0);
    float r = length(d) * 1.4142;
    float v = smoothstep(softness, 1.0, r);
    return half4(float3(src.rgb) * (1.0 - v * amount), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-vignette.png",
    },
    {
        "id": "nova-capcut-pixelate",
        "name": "像素化（CapCut）",
        "category": "stylize",
        "description": "将画面划分为方形像素块并按块中心采样。",
        "aliases": ["Pixel (CapCut)", "nova.effect.capcut.pixelate"],
        "params": [{"id": "size", "label": "像素大小", "type": "float", "default": 60.0, "min": 4.0, "max": 200.0, "step": 1.0}],
        "sksl": f"""// {MARKER}: clean native SkSL port of CapCut square pixelate.
uniform shader image;
uniform float2 resolution;
uniform float size;
half4 main(float2 coord) {{
    float2 grid = float2(size, size * resolution.y / max(resolution.x, 1.0));
    float2 uv = coord / resolution;
    float2 sampleUv = (floor(uv * grid) + 0.5) / grid;
    return image.eval(sampleUv * resolution);
}}
""",
        "cover_file": "nova-effect-capcut-pixelate.png",
    },
    {
        "id": "nova-ae-exposure",
        "name": "曝光（AE）",
        "category": "color",
        "description": "在线性光空间中依次应用曝光档位、偏移和伽马校正。",
        "aliases": ["Exposure (AE)", "nova.effect.ae.exposure"],
        "params": [
            {"id": "exposureStops", "label": "曝光档位", "type": "float", "default": 0.0, "min": -6.0, "max": 6.0, "step": 0.01},
            {"id": "offset", "label": "偏移", "type": "float", "default": 0.0, "min": -0.5, "max": 0.5, "step": 0.001},
            {"id": "gammaCorr", "label": "伽马校正", "type": "float", "default": 1.0, "min": 0.1, "max": 3.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: native SkSL port of AE linear-light exposure.
uniform shader image;
uniform float exposureStops;
uniform float offset;
uniform float gammaCorr;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float3 linearRgb = pow(max(float3(src.rgb), float3(0.0)), float3(2.2));
    float3 gained = (linearRgb + float3(offset)) * exp2(exposureStops);
    float3 result = pow(max(gained, float3(0.0)), float3(1.0 / max(gammaCorr, 0.01)));
    return half4(clamp(result, 0.0, 1.0), src.a);
}}
""",
        "cover_file": "nova-effect-ae-exposure.png",
    },
    {
        "id": "nova-ae-remove-color-matting",
        "name": "去除颜色杂边（AE）",
        "category": "key",
        "description": "按背景颜色和源透明度去除预乘颜色造成的边缘杂色。",
        "aliases": ["Remove Color Matting (AE)", "nova.effect.ae.removecolormatting"],
        "params": [
            {"id": "backgroundColor", "label": "背景颜色", "type": "color", "default": "#000000"},
        ],
        "sksl": f"""// {MARKER}: native SkSL port of AE Remove Color Matting.
uniform shader image;
uniform half4 backgroundColor;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float alpha = float(src.a);
    float3 result = (float3(src.rgb) - float3(backgroundColor.rgb) * (1.0 - alpha)) / max(alpha, 1.0 / 255.0);
    return half4(clamp(result, 0.0, 1.0), src.a);
}}
""",
        "cover_file": "nova-effect-ae-remove-color-matting.png",
    },
    {
        "id": "nova-ae-mosaic",
        "name": "马赛克（AE）",
        "category": "stylize",
        "description": "将画面划分为横纵色块，并从每个色块中心取样；可启用柔和色块采样。",
        "aliases": ["Mosaic (AE)", "nova.effect.ae.mosaic"],
        "params": [
            {"id": "horizontalBlocks", "label": "横向色块", "type": "float", "default": 10.0, "min": 1.0, "max": 300.0, "step": 1.0},
            {"id": "verticalBlocks", "label": "纵向色块", "type": "float", "default": 10.0, "min": 1.0, "max": 300.0, "step": 1.0},
            {"id": "sharpColors", "label": "清晰色块", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 1.0},
        ],
        "sksl": f"""// {MARKER}: native SkSL port of AE Mosaic.
uniform shader image;
uniform float2 size;
uniform float horizontalBlocks;
uniform float verticalBlocks;
uniform float sharpColors;
half4 main(float2 coord) {{
    float2 blocks = max(float2(horizontalBlocks, verticalBlocks), float2(1.0));
    float2 uv = coord / max(size, float2(1.0));
    float2 sampleUv = (floor(uv * blocks) + 0.5) / blocks;
    half4 color = image.eval(sampleUv * size);
    if (sharpColors < 0.5) {{
        float2 px = 1.0 / max(size, float2(1.0));
        color = (color + image.eval(sampleUv * size + float2(px.x * size.x, 0.0)) + image.eval(sampleUv * size + float2(0.0, px.y * size.y))) / 3.0;
    }}
    return color;
}}
""",
        "cover_file": "nova-effect-ae-mosaic.png",
    },
    {
        "id": "nova-capcut-bleach-bypass",
        "name": "漂白旁路（CapCut）",
        "category": "color",
        "description": "高对比、低饱和并提升亮部的漂白旁路电影效果。",
        "aliases": ["Bleach Bypass (CapCut)", "nova.effect.capcut.bleach-bypass"],
        "params": [
            {"id": "amount", "label": "强度", "type": "float", "default": 0.8, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "contrast", "label": "对比度", "type": "float", "default": 1.35, "min": 0.5, "max": 2.5, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: native SkSL port of CapCut Bleach Bypass.
uniform shader image;
uniform float amount;
uniform float contrast;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float3 c = float3(src.rgb);
    float lum = dot(c, float3(0.299, 0.587, 0.114));
    float3 gray = float3(lum);
    float3 screen = 1.0 - (1.0 - c) * (1.0 - gray);
    float3 bb = (screen - 0.5) * contrast + 0.5;
    bb = mix(gray, bb, 0.6);
    return half4(mix(c, bb, amount), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-bleach-bypass.png",
    },
    {
        "id": "nova-capcut-cross-process",
        "name": "交叉冲印（CapCut）",
        "category": "color",
        "description": "通过 RGB 分通道曲线形成青色与洋红色交叉冲印效果。",
        "aliases": ["Cross Process (CapCut)", "nova.effect.capcut.cross.process"],
        "params": [{"id": "intensity", "label": "强度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}],
        "sksl": f"""// {MARKER}: native SkSL port of CapCut Cross Process.
uniform shader image;
uniform float intensity;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float3 c = float3(src.rgb);
    c.r = c.r < 0.5 ? c.r * 0.8 + 0.05 : 1.0 - (1.0 - c.r) * 0.6;
    c.g = c.g < 0.5 ? c.g * 1.1 - 0.02 : 1.0 - (1.0 - c.g) * 0.9;
    c.b = c.b < 0.5 ? c.b * 0.7 + 0.15 : 1.0 - (1.0 - c.b) * 0.7;
    return half4(mix(float3(src.rgb), clamp(c, 0.0, 1.0), intensity), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-cross-process.png",
    },
    {
        "id": "nova-capcut-clean",
        "name": "清透（CapCut）",
        "category": "color",
        "description": "轻微提亮白色、改善肤色亮度并增加少量对比和饱和度。",
        "aliases": ["Clean (CapCut)", "nova.effect.capcut.clean"],
        "params": [{"id": "intensity", "label": "强度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}],
        "sksl": f"""// {MARKER}: native SkSL port of CapCut Clean.
uniform shader image;
uniform float intensity;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float3 rgb = float3(src.rgb);
    float3 clean = pow(max(rgb, 0.0), float3(0.92));
    float y = dot(clean, float3(0.299, 0.587, 0.114));
    clean += float3(0.04, 0.03, 0.02) * smoothstep(0.3, 0.9, y);
    float gray = dot(clean, float3(0.299, 0.587, 0.114));
    clean = mix(float3(gray), clean, 1.08);
    return half4(mix(rgb, clamp(clean, 0.0, 1.0), intensity), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-clean.png",
    },
    {
        "id": "nova-capcut-cinema-bars",
        "name": "电影黑边（CapCut）",
        "category": "stylize",
        "description": "在画面上下方添加可调高度的电影宽银幕黑边。",
        "aliases": ["Cinema Bars (CapCut)", "nova.effect.capcut.cinema.bars"],
        "params": [{"id": "size", "label": "黑边高度", "type": "float", "default": 0.12, "min": 0.0, "max": 0.3, "step": 0.005}],
        "sksl": f"""// {MARKER}: native SkSL port of CapCut Cinema Bars.
uniform shader image;
uniform float2 size;
uniform float barSize;
half4 main(float2 coord) {{
    float y = coord.y / max(size.y, 1.0);
    if (y < barSize || y > 1.0 - barSize) return half4(0.0, 0.0, 0.0, 1.0);
    return image.eval(coord);
}}
""",
        "cover_file": "nova-effect-capcut-cinema-bars.png",
    },
    {
        "id": "nova-ae-alpha-add",
        "name": "Alpha 增加（AE）",
        "category": "key",
        "description": "按 1-(1-alpha)^2 增强单层图像透明度。",
        "aliases": ["Alpha Add (AE)", "nova.effect.ae.alphaadd"],
        "params": [],
        "sksl": f"""// {MARKER}: native SkSL port of AE Alpha Add.
uniform shader image;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float a = float(src.a);
    return half4(src.rgb, clamp(1.0 - (1.0 - a) * (1.0 - a), 0.0, 1.0));
}}
""",
        "cover_file": "nova-effect-ae-alpha-add.png",
    },
    {
        "id": "nova-ae-alpha-levels",
        "name": "Alpha 色阶（AE）",
        "category": "key",
        "description": "独立调整透明度输入黑白场、伽马和输出黑白场。",
        "aliases": ["Alpha Levels (AE)", "nova.effect.ae.alphalevels"],
        "params": [
            {"id": "inputBlack", "label": "输入黑场", "type": "float", "default": 0.0, "min": 0.0, "max": 1.0, "step": 0.005},
            {"id": "inputWhite", "label": "输入白场", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.005},
            {"id": "gamma", "label": "伽马", "type": "float", "default": 1.0, "min": 0.1, "max": 9.99, "step": 0.01},
            {"id": "outputBlack", "label": "输出黑场", "type": "float", "default": 0.0, "min": 0.0, "max": 1.0, "step": 0.005},
            {"id": "outputWhite", "label": "输出白场", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.005},
        ],
        "sksl": f"""// {MARKER}: native SkSL port of AE Alpha Levels.
uniform shader image;
uniform float inputBlack;
uniform float inputWhite;
uniform float gamma;
uniform float outputBlack;
uniform float outputWhite;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float span = max(inputWhite - inputBlack, 1e-5);
    float t = clamp((float(src.a) - inputBlack) / span, 0.0, 1.0);
    t = pow(t, 1.0 / max(gamma, 0.01));
    float a = outputBlack + t * (outputWhite - outputBlack);
    return half4(src.rgb, clamp(a, 0.0, 1.0));
}}
""",
        "cover_file": "nova-effect-ae-alpha-levels.png",
    },
    {
        "id": "nova-ae-color-balance-hls",
        "name": "色彩平衡（HLS，AE）",
        "category": "color",
        "description": "在 HLS 空间调整色相、亮度和饱和度。",
        "aliases": ["Color Balance (HLS)", "nova.effect.ae.colorbalancehls"],
        "params": [
            {"id": "hue", "label": "色相", "type": "float", "default": 0.0, "min": -180.0, "max": 180.0, "step": 1.0},
            {"id": "lightness", "label": "亮度", "type": "float", "default": 0.0, "min": -100.0, "max": 100.0, "step": 1.0},
            {"id": "saturation", "label": "饱和度", "type": "float", "default": 0.0, "min": -100.0, "max": 100.0, "step": 1.0},
        ],
        "sksl": f"""// {MARKER}: native SkSL port of AE Color Balance HLS.
uniform shader image;
uniform float hue;
uniform float lightness;
uniform float saturation;
vec3 rgbToHsl(vec3 c) {{
    float mx = max(max(c.r, c.g), c.b);
    float mn = min(min(c.r, c.g), c.b);
    float l = (mx + mn) * 0.5;
    float d = mx - mn;
    float sat = d < 0.0001 ? 0.0 : d / max(1.0 - abs(2.0 * l - 1.0), 0.0001);
    float h = 0.0;
    if (d > 0.0001) {{
        if (mx == c.r) h = mod((c.g - c.b) / d, 6.0);
        else if (mx == c.g) h = (c.b - c.r) / d + 2.0;
        else h = (c.r - c.g) / d + 4.0;
        h /= 6.0;
    }}
    return vec3(h, sat, l);
}}
float hueToRgb(float p, float q, float t) {{
    if (t < 0.0) t += 1.0;
    if (t > 1.0) t -= 1.0;
    if (t < 1.0 / 6.0) return p + (q - p) * 6.0 * t;
    if (t < 0.5) return q;
    if (t < 2.0 / 3.0) return p + (q - p) * (2.0 / 3.0 - t) * 6.0;
    return p;
}}
vec3 hslToRgb(vec3 hsl) {{
    if (hsl.y < 0.0001) return vec3(hsl.z);
    float q = hsl.z < 0.5 ? hsl.z * (1.0 + hsl.y) : hsl.z + hsl.y - hsl.z * hsl.y;
    float p = 2.0 * hsl.z - q;
    return vec3(hueToRgb(p, q, hsl.x + 1.0 / 3.0), hueToRgb(p, q, hsl.x), hueToRgb(p, q, hsl.x - 1.0 / 3.0));
}}
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    vec3 hsl = rgbToHsl(float3(src.rgb));
    hsl.x = mod(hsl.x + hue / 360.0 + 1.0, 1.0);
    hsl.z = clamp(hsl.z + lightness / 200.0, 0.0, 1.0);
    hsl.y = clamp(hsl.y + saturation / 100.0, 0.0, 1.0);
    return half4(hslToRgb(hsl), src.a);
}}
""",
        "cover_file": "nova-effect-ae-color-balance-hls.png",
    },
    {
        "id": "nova-ae-black-and-white",
        "name": "黑白（AE）",
        "category": "color",
        "description": "按红、黄、绿、青、蓝、洋红六个色相区间控制灰度混合。",
        "aliases": ["Black & White (AE)", "nova.effect.aeblackandwhite"],
        "params": [
            {"id": "reds", "label": "红色", "type": "float", "default": 40.0, "min": -200.0, "max": 300.0, "step": 1.0},
            {"id": "yellows", "label": "黄色", "type": "float", "default": 60.0, "min": -200.0, "max": 300.0, "step": 1.0},
            {"id": "greens", "label": "绿色", "type": "float", "default": 40.0, "min": -200.0, "max": 300.0, "step": 1.0},
            {"id": "cyans", "label": "青色", "type": "float", "default": 60.0, "min": -200.0, "max": 300.0, "step": 1.0},
            {"id": "blues", "label": "蓝色", "type": "float", "default": 20.0, "min": -200.0, "max": 300.0, "step": 1.0},
            {"id": "magentas", "label": "洋红色", "type": "float", "default": 80.0, "min": -200.0, "max": 300.0, "step": 1.0},
            {"id": "tint", "label": "启用着色", "type": "float", "default": 0.0, "min": 0.0, "max": 1.0, "step": 1.0},
            {"id": "tintColor", "label": "着色颜色", "type": "color", "default": "#E9D5B0"},
        ],
        "sksl": f"""// {MARKER}: native SkSL port of AE Black & White.
uniform shader image;
uniform float reds;
uniform float yellows;
uniform float greens;
uniform float cyans;
uniform float blues;
uniform float magentas;
uniform float tint;
uniform float4 tintColor;
vec3 rgbToHsl(vec3 c) {{
    float mx = max(max(c.r, c.g), c.b);
    float mn = min(min(c.r, c.g), c.b);
    float l = (mx + mn) * 0.5;
    float d = mx - mn;
    float sat = d < 0.0001 ? 0.0 : d / max(1.0 - abs(2.0 * l - 1.0), 0.0001);
    float h = 0.0;
    if (d > 0.0001) {{
        if (mx == c.r) h = mod((c.g - c.b) / d, 6.0);
        else if (mx == c.g) h = (c.b - c.r) / d + 2.0;
        else h = (c.r - c.g) / d + 4.0;
        h *= 60.0;
    }}
    return vec3(h, sat, l);
}}
float hueWeight(float hue) {{
    float h = mod(hue, 360.0) / 60.0;
    int b = int(floor(h));
    float t = fract(h);
    float w0 = reds;
    float w1 = yellows;
    if (b == 0) {{ w0 = reds; w1 = yellows; }}
    else if (b == 1) {{ w0 = yellows; w1 = greens; }}
    else if (b == 2) {{ w0 = greens; w1 = cyans; }}
    else if (b == 3) {{ w0 = cyans; w1 = blues; }}
    else if (b == 4) {{ w0 = blues; w1 = magentas; }}
    else {{ w0 = magentas; w1 = reds; }}
    return mix(w0, w1, t) * 0.01;
}}
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float a = float(src.a);
    vec3 rgb = a > 0.0 ? float3(src.rgb) / a : vec3(0.0);
    vec3 hsl = rgbToHsl(rgb);
    float gray = clamp(hsl.z + (hueWeight(hsl.x) - 0.4) * hsl.y, 0.0, 1.0);
    vec3 outRgb = vec3(gray);
    if (tint >= 0.5) outRgb = mix(outRgb, tintColor.rgb * gray * 2.0, 0.5);
    return half4(outRgb * a, a);
}}
""",
        "cover_file": "nova-effect-ae-black-and-white.png",
    },
    {
        "id": "nova-capcut-matte",
        "name": "哑光（CapCut）",
        "category": "color",
        "description": "抬升暗部并压低高光，形成低反差电影哑光效果。",
        "aliases": ["Matte (CapCut)", "nova.effect.capcut.matte"],
        "params": [
            {"id": "lift", "label": "黑场抬升", "type": "float", "default": 0.08, "min": 0.0, "max": 0.3, "step": 0.01},
            {"id": "gain", "label": "白场压低", "type": "float", "default": 0.92, "min": 0.6, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: native SkSL port of the supplied CapCut Matte shader.
uniform shader image;
uniform float lift;
uniform float gain;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float3 col = lift + float3(src.rgb) * (gain - lift);
    return half4(clamp(col, 0.0, 1.0), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-matte.png",
    },
    {
        "id": "nova-ae-offset",
        "name": "偏移（AE）",
        "category": "distort",
        "description": "按中心坐标循环平移画面，移出边缘的内容从另一侧接回。",
        "aliases": ["Offset (AE)", "nova.effect.ae.offset"],
        "params": [
            {"id": "shiftCenterTo", "label": "偏移中心", "type": "point", "default": [0.5, 0.5]},
            {"id": "blendWithOriginal", "label": "与原图混合", "type": "float", "default": 0.0, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: native SkSL port of the supplied AE Offset wrap shader.
uniform shader image;
uniform float2 size;
uniform float2 shiftCenterTo;
uniform float blendWithOriginal;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float2 delta = shiftCenterTo - float2(0.5);
    float2 uv = mod(coord - delta * size + size, size);
    half4 shifted = image.eval(uv);
    return mix(shifted, src, clamp(blendWithOriginal, 0.0, 1.0));
}}
""",

        "cover_file": "nova-effect-ae-offset.png",
    },
    {
        "id": "nova-capcut-thermal",
        "name": "热成像（CapCut）",
        "category": "stylize",
        "description": "按亮度映射蓝紫、红、黄的红外热成像色谱。",
        "aliases": ["Thermal (CapCut)", "nova.effect.capcut.thermal"],
        "params": [],
        "sksl": f"""// {MARKER}: native SkSL port of the supplied CapCut Thermal shader.
uniform shader image;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float y = dot(float3(src.rgb), float3(0.299, 0.587, 0.114));
    float3 col;
    if (y < 0.25) col = mix(float3(0.0,0.0,0.3), float3(0.3,0.0,0.6), y/0.25);
    else if (y < 0.5) col = mix(float3(0.3,0.0,0.6), float3(0.9,0.1,0.1), (y-0.25)/0.25);
    else if (y < 0.75) col = mix(float3(0.9,0.1,0.1), float3(1.0,0.7,0.0), (y-0.5)/0.25);
    else col = mix(float3(1.0,0.7,0.0), float3(1.0,1.0,0.8), (y-0.75)/0.25);
    return half4(col, src.a);
}}
""",
        "cover_file": "nova-effect-capcut-thermal.png",
    },
    {
        "id": "nova-capcut-duotone-pink-teal",
        "name": "粉青双色调（CapCut）",
        "category": "color",
        "description": "将暗部映射为粉紫、亮部映射为青绿色，可调节混合强度。",
        "aliases": ["Duotone Pink/Teal (CapCut)", "nova.effect.capcut.duotone.pinkteal"],
        "params": [{"id":"intensity","label":"效果强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl": f"""// {MARKER}: native SkSL port of the supplied CapCut Pink/Teal Duotone shader.
uniform shader image;
uniform float intensity;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float y = dot(float3(src.rgb), float3(0.299,0.587,0.114));
    float3 mapped = mix(float3(0.55,0.10,0.45), float3(0.60,1.00,0.95), y);
    return half4(mix(float3(src.rgb), mapped, clamp(intensity,0.0,1.0)), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-duotone-pink-teal.png",
    },
    {
        "id": "nova-capcut-duotone-red-cyan",
        "name": "红青双色调（CapCut）",
        "category": "color",
        "description": "将暗部映射为红色、亮部映射为青色，可调节混合强度。",
        "aliases": ["Duotone Red/Cyan (CapCut)", "nova.effect.capcut.duotone.redcyan"],
        "params": [{"id":"intensity","label":"效果强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl": f"""// {MARKER}: native SkSL port of the supplied CapCut Red/Cyan Duotone shader.
uniform shader image;
uniform float intensity;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float y = dot(float3(src.rgb), float3(0.299,0.587,0.114));
    float3 mapped = mix(float3(0.70,0.10,0.15), float3(0.30,0.95,1.00), y);
    return half4(mix(float3(src.rgb), mapped, clamp(intensity,0.0,1.0)), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-duotone-red-cyan.png",
    },
    {
        "id": "nova-capcut-pop-art",
        "name": "波普艺术（CapCut）",
        "category": "stylize",
        "description": "将原图拆分为四个象限，分别映射不同的高饱和双色调。",
        "aliases": ["Pop Art (CapCut)", "nova.effect.capcut.pop.art"],
        "params": [],
        "sksl": f"""// {MARKER}: native SkSL port of the supplied four-quadrant CapCut Pop Art shader.
uniform shader image;
uniform float2 size;
half4 main(float2 coord) {{
    float2 uv = coord / size;
    float2 q = fract(uv * 2.0);
    half4 src = image.eval(q * size);
    float y = dot(float3(src.rgb), float3(0.299,0.587,0.114));
    float2 which = step(float2(0.5), uv);
    float3 low, high;
    if (which.x < 0.5 && which.y < 0.5) {{ low=float3(0.9,0.1,0.4); high=float3(1.0,0.95,0.7); }}
    else if (which.x >= 0.5 && which.y < 0.5) {{ low=float3(0.0,0.3,0.7); high=float3(1.0,0.9,0.1); }}
    else if (which.x < 0.5 && which.y >= 0.5) {{ low=float3(0.1,0.5,0.2); high=float3(1.0,0.8,0.9); }}
    else {{ low=float3(0.5,0.0,0.5); high=float3(1.0,0.7,0.3); }}
    return half4(mix(low,high,y), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-pop-art.png",
    },
    {
        "id": "nova-ae-levels",
        "name": "色阶（AE）",
        "category": "color",
        "description": "输入黑白场、伽马和输出黑白场调整，可单独作用于 RGB、红、绿、蓝或 Alpha 通道。",
        "aliases": ["Levels (AE)", "nova.effect.aelevels"],
        "params": [
            {"id":"channel","label":"作用通道（0=RGB，1=红，2=绿，3=蓝，4=透明度）","type":"float","default":0.0,"min":0.0,"max":4.0,"step":1.0},
            {"id":"inputBlack","label":"输入黑场","type":"float","default":0.0,"min":-1.0,"max":2.0,"step":0.001},
            {"id":"inputWhite","label":"输入白场","type":"float","default":1.0,"min":-1.0,"max":2.0,"step":0.001},
            {"id":"gamma","label":"伽马","type":"float","default":1.0,"min":0.0,"max":5.0,"step":0.001},
            {"id":"outputBlack","label":"输出黑场","type":"float","default":0.0,"min":-1.0,"max":2.0,"step":0.001},
            {"id":"outputWhite","label":"输出白场","type":"float","default":1.0,"min":-1.0,"max":2.0,"step":0.001}
        ],
        "sksl": f"""// {MARKER}: native SkSL port of the supplied AE Levels formula.
uniform shader image;
uniform float channel, inputBlack, inputWhite, gamma, outputBlack, outputWhite;
float levelValue(float x) {{
    float span = inputWhite - inputBlack;
    float t = abs(span) > 0.0000001 ? clamp((x-inputBlack)/span,0.0,1.0) : (x>=inputBlack ? 1.0 : 0.0);
    float shaped = gamma > 0.0 ? pow(t,1.0/gamma) : (t>=1.0 ? 1.0 : 0.0);
    return clamp(outputBlack+(outputWhite-outputBlack)*shaped,0.0,1.0);
}}
half4 main(float2 coord) {{
    half4 src=image.eval(coord);
    if (channel < 0.5) src.rgb=half3(levelValue(src.r),levelValue(src.g),levelValue(src.b));
    else if (channel < 1.5) src.r=levelValue(src.r);
    else if (channel < 2.5) src.g=levelValue(src.g);
    else if (channel < 3.5) src.b=levelValue(src.b);
    else src.a=levelValue(src.a);
    return src;
}}
""",
        "cover_file": "nova-effect-ae-levels.png",
    },
    {
        "id": "nova-ae-cc-threshold",
        "name": "CC 阈值（AE）",
        "category": "color",
        "description": "按亮度、红、绿、蓝或透明度通道生成黑白阈值，可反转并与原图混合。",
        "aliases": ["CC Threshold", "nova.effect.ae.ccthreshold"],
        "params": [
            {"id":"threshold","label":"阈值","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.005},
            {"id":"channel","label":"作用通道（0=亮度，1=红，2=绿，3=蓝，4=透明度）","type":"float","default":0.0,"min":0.0,"max":4.0,"step":1.0},
            {"id":"invert","label":"反转结果","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},
            {"id":"blendWithOriginal","label":"与原图混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}
        ],
        "sksl": f"""// {MARKER}: native SkSL port of the supplied AE CC Threshold channel/invert/blend contract.
uniform shader image;
uniform float threshold, channel, invert, blendWithOriginal;
half4 main(float2 coord) {{
    half4 src=image.eval(coord);
    float v=channel<0.5 ? dot(float3(src.rgb),float3(0.299,0.587,0.114)) :
        (channel<1.5 ? src.r : (channel<2.5 ? src.g : (channel<3.5 ? src.b : src.a)));
    float binary=step(threshold,v);
    if (invert>0.5) binary=1.0-binary;
    float3 result=mix(float3(binary),float3(src.rgb),clamp(blendWithOriginal,0.0,1.0));
    return half4(result,src.a);
}}
""",
        "cover_file": "nova-effect-ae-cc-threshold.png",
    },
    {
        "id": "nova-ae-cc-threshold-rgb",
        "name": "CC RGB 阈值（AE）",
        "category": "color",
        "description": "红、绿、蓝三个通道分别设定阈值，可反转并与原图混合。",
        "aliases": ["CC Threshold RGB", "nova.effect.ae.ccthresholdrgb"],
        "params": [
            {"id":"redThreshold","label":"红色阈值","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.005},
            {"id":"greenThreshold","label":"绿色阈值","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.005},
            {"id":"blueThreshold","label":"蓝色阈值","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.005},
            {"id":"invert","label":"反转结果","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},
            {"id":"blendWithOriginal","label":"与原图混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}
        ],
        "sksl": f"""// {MARKER}: native SkSL port of the supplied AE CC Threshold RGB shader.
uniform shader image;
uniform float redThreshold, greenThreshold, blueThreshold, invert, blendWithOriginal;
half4 main(float2 coord) {{
    half4 src=image.eval(coord);
    float3 binary=float3(step(redThreshold,src.r),step(greenThreshold,src.g),step(blueThreshold,src.b));
    if (invert>0.5) binary=1.0-binary;
    return half4(mix(binary,float3(src.rgb),clamp(blendWithOriginal,0.0,1.0)),src.a);
}}
""",
        "cover_file": "nova-effect-ae-cc-threshold-rgb.png",
    },

    {
        "id": "nova-ae-invert",
        "name": "反相（AE）",
        "category": "color",
        "description": "支持 RGB、单独颜色通道、HLS 色相/亮度/色度、YIQ 分量和透明度反相，并可与原图混合。",
        "aliases": ["Invert (AE)", "nova.effect.aeinvert"],
        "params": [
            {"id":"channel","label":"反相通道（0=RGB，1=红，2=绿，3=蓝，4=HLS，5=色相，6=亮度，7=色度，8=YIQ RGB，9=亮度Y，10=同相色度，11=正交色度，12=透明度）","type":"float","default":0.0,"min":0.0,"max":12.0,"step":1.0},
            {"id":"blendWithOriginal","label":"与原图混合","type":"float","default":0.0,"min":0.0,"max":100.0,"step":1.0}
        ],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native SkSL port of the supplied AE Invert channel modes.
uniform shader image;
uniform float channel, blendWithOriginal;
float hueOf(float3 c, float mx, float d) {
    if (d < 0.000000001) return 0.0;
    float h = mx == c.r ? mod((c.g-c.b)/d,6.0) : (mx == c.g ? (c.b-c.r)/d+2.0 : (c.r-c.g)/d+4.0);
    return h/6.0;
}
float hlsChannel(float p,float q,float t) {
    t=fract(t);
    if(t<1.0/6.0) return p+(q-p)*6.0*t;
    if(t<0.5) return q;
    if(t<2.0/3.0) return p+(q-p)*(2.0/3.0-t)*6.0;
    return p;
}
float3 fromHlc(float h,float l,float d) {
    float q=l+0.5*d, p=l-0.5*d;
    return float3(hlsChannel(p,q,h+1.0/3.0),hlsChannel(p,q,h),hlsChannel(p,q,h-1.0/3.0));
}
half4 main(float2 coord) {
    half4 src=image.eval(coord);
    float3 c=float3(src.rgb), o=c;
    float mx=max(c.r,max(c.g,c.b)), mn=min(c.r,min(c.g,c.b));
    float d=mx-mn, l=0.5*(mx+mn), h=hueOf(c,mx,d);
    if(channel<0.5 || (channel>=7.5 && channel<8.5)) o=1.0-c;
    else if(channel<1.5) o.r=1.0-c.r;
    else if(channel<2.5) o.g=1.0-c.g;
    else if(channel<3.5) o.b=1.0-c.b;
    else if(channel<7.5) {
        if(channel<4.5 || channel<5.5) h=fract(0.5-h);
        if(channel<4.5 || (channel>=5.5 && channel<6.5)) l=1.0-l;
        float ceiling=1.0-abs(2.0*l-1.0);
        if(channel<4.5 || channel>=6.5) d=1.0-d;
        d=min(d,ceiling);
        o=fromHlc(h,l,d);
    } else if(channel<9.5) o=c+(1.0-2.0*dot(c,float3(0.299,0.587,0.114)));
    else if(channel<10.5) o=float3(dot(c,float3(-0.13937,0.52492,0.61442)),dot(c,float3(0.32419,0.85063,-0.17484)),dot(c,float3(1.31888,-0.60762,0.28872)));
    else if(channel<11.5) o=float3(dot(c,float3(0.73735,0.64906,-0.38643)),dot(c,float3(0.27379,0.32335,0.40283)),dot(c,float3(-0.72089,1.78160,-0.06072)));
    float a=channel>=11.5 ? 1.0-float(src.a) : float(src.a);
    float mixAmount=clamp(blendWithOriginal/100.0,0.0,1.0);
    return half4(mix(clamp(o,0.0,1.0),c,mixAmount),mix(a,float(src.a),mixAmount));
}
""",
        "cover_file": "nova-effect-ae-invert.png",
    },

    {
        "id": "nova-ae-mirror",
        "name": "镜像（AE）",
        "category": "distort",
        "description": "以镜像中心和角度定义反射线，只翻转线的一侧，另一侧保留原画面。",
        "aliases": ["Mirror (AE)", "nova.effect.ae.mirror"],
        "params": [
            {"id":"reflectionCenter","label":"镜像中心","type":"point","default":[0.5,0.5]},
            {"id":"reflectionAngle","label":"镜像角度","type":"float","default":0.0,"min":-180.0,"max":180.0,"step":1.0}
        ],
        "sksl": f"""// {MARKER}: native SkSL port of the supplied AE Mirror reflection-line shader.
uniform shader image;
uniform float2 size;
uniform float2 reflectionCenter;
uniform float reflectionAngle;
half4 main(float2 coord) {{
    float2 uv0 = coord / max(size, float2(1.0));
    float2 p = uv0 - reflectionCenter;
    float angle = radians(reflectionAngle);
    float2 normal = float2(cos(angle), sin(angle));
    float d = dot(p, normal);
    float2 uv = d > 0.0 ? uv0 - 2.0 * d * normal : uv0;
    return image.eval(clamp(uv, 0.0, 1.0) * size);
}}
""",
        "cover_file": "nova-effect-ae-mirror.png",
    },

    {
        "id": "nova-ae-find-edges",
        "name": "查找边缘（AE）",
        "category": "stylize",
        "description": "分别计算当前像素与上下左右四个邻居的 RGB 差值总和，支持反转边缘及与原图混合。",
        "aliases": ["Find Edges (AE)", "nova.effect.ae.findedges"],
        "params": [
            {"id":"invert","label":"反转边缘","type":"float","default":1.0,"min":0.0,"max":1.0,"step":1.0},
            {"id":"blendWithOriginal","label":"与原图混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}
        ],
        "sksl": f"""// {MARKER}: native SkSL port of the supplied AE Find Edges shader.
uniform shader image;
uniform float invert, blendWithOriginal;
uniform float2 size;
half4 main(float2 coord) {{
    float2 px=1.0/max(size,float2(1.0));
    half4 src=image.eval(coord);
    float3 n=float3(image.eval(coord+float2(0.0,-px.y)).rgb);
    float3 s=float3(image.eval(coord+float2(0.0, px.y)).rgb);
    float3 e=float3(image.eval(coord+float2( px.x,0.0)).rgb);
    float3 w=float3(image.eval(coord+float2(-px.x,0.0)).rgb);
    float3 edge=clamp(abs(float3(src.rgb)-n)+abs(float3(src.rgb)-s)+abs(float3(src.rgb)-e)+abs(float3(src.rgb)-w),0.0,1.0);
    if(invert>0.5) edge=1.0-edge;
    return half4(mix(edge,float3(src.rgb),clamp(blendWithOriginal,0.0,1.0)),src.a);
}}
""",
        "cover_file": "nova-effect-ae-find-edges.png",
    },

    {
        "id":"nova-ae-motion-tile","name":"动态拼贴（AE）","category":"distort","description":"将图层重复为网格，支持边缘镜像、相位偏移和拼贴中心调整。","aliases":["Motion Tile (AE)","nova.effect.ae.motiontile"],
        "params":[{"id":"tileCenter","label":"拼贴中心","type":"point","default":[0.5,0.5]},{"id":"tileWidth","label":"水平拼贴宽度","type":"float","default":1.0,"min":0.05,"max":2.0,"step":0.01},{"id":"tileHeight","label":"垂直拼贴高度","type":"float","default":1.0,"min":0.05,"max":2.0,"step":0.01},{"id":"mirrorEdges","label":"镜像边缘","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},{"id":"phase","label":"拼贴相位","type":"float","default":0.0,"min":0.0,"max":360.0,"step":1.0},{"id":"horizontalPhaseShift","label":"水平相位偏移","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],
        "sksl":f"""// {MARKER}: native tiled sampling.
uniform shader image; uniform float2 size; uniform float2 tileCenter; uniform float tileWidth,tileHeight,mirrorEdges,phase,horizontalPhaseShift;
half4 main(float2 coord){{float2 uv=coord/max(size,float2(1.0));float2 p=(uv-tileCenter)/float2(max(tileWidth,0.05),max(tileHeight,0.05))+0.5;float f=phase/360.0;if(horizontalPhaseShift>0.5){{if(mod(floor(p.y),2.0)>0.5)p.x+=f;}}else if(mod(floor(p.x),2.0)>0.5)p.y+=f;float2 cell=floor(p);float2 q=fract(p);if(mirrorEdges>0.5){{if(mod(cell.x,2.0)>0.5)q.x=1.0-q.x;if(mod(cell.y,2.0)>0.5)q.y=1.0-q.y;}}return image.eval(clamp(q*size,0.0,size));}}
""","cover_file":"nova-effect-ae-motion-tile.png"
    },

    {
        "id":"nova-ae-polar-coordinates","name":"极坐标（AE）","category":"distort","description":"支持矩形转极坐标和极坐标转矩形，并可调转换程度。","aliases":["Polar Coordinates (AE)","nova.effect.ae.polarcoord"],
        "params":[{"id":"interpolation","label":"转换程度","type":"float","default":100.0,"min":0.0,"max":100.0,"step":1.0},{"id":"type","label":"转换类型（0=矩形转极坐标，1=极坐标转矩形）","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],
        "sksl":f"""// {MARKER}: native polar coordinate mapping.
uniform shader image;uniform float2 size;uniform float interpolation,type;
half4 main(float2 coord){{float2 uv=coord/max(size,float2(1.0));float2 p;if(type<0.5){{float a=uv.x*6.28318530718-3.14159265359;float r=(1.0-uv.y)*0.5;p=float2(0.5+r*sin(a),0.5-r*cos(a));}}else{{float2 d=uv-0.5;float r=length(d);float a=atan(d.x,-d.y);p=float2((a+3.14159265359)/6.28318530718,1.0-r/0.5);}}return image.eval(clamp(mix(uv,p,clamp(interpolation/100.0,0.0,1.0))*size,0.0,size));}}
""","cover_file":"nova-effect-ae-polar-coordinates.png"
    },

    {
        "id":"nova-ae-simple-choker","name":"简单遮罩收缩（AE）","category":"key","description":"对透明度执行邻域腐蚀或膨胀，正值收缩遮罩，负值扩张遮罩。","aliases":["Simple Choker (AE)","nova.effect.ae.simplechoker"],
        "params":[{"id":"chokeMatte","label":"遮罩收缩/扩张（像素）","type":"float","default":0.0,"min":-10.0,"max":10.0,"step":0.5}],
        "sksl":f"""// {MARKER}: four-neighbor alpha erosion/dilation.
uniform shader image;uniform float2 size;uniform float chokeMatte;
half4 main(float2 coord){{half4 src=image.eval(coord);float2 d=abs(chokeMatte);float a=float(src.a);float n=float(image.eval(coord+float2(0.0,-d.y)).a);float s=float(image.eval(coord+float2(0.0,d.y)).a);float e=float(image.eval(coord+float2(d.x,0.0)).a);float w=float(image.eval(coord+float2(-d.x,0.0)).a);if(chokeMatte>0.0)a=min(min(a,n),min(min(s,e),w));else if(chokeMatte<0.0)a=max(max(a,n),max(max(s,e),w));return half4(src.rgb,a);}}
""","cover_file":"nova-effect-ae-simple-choker.png"
    },

    {
        "id":"nova-ae-noise-alpha","name":"透明度噪波（AE）","category":"stylize","description":"仅向透明度通道添加随机噪波，支持静态/动态及平方随机模式。","aliases":["Noise Alpha (AE)","nova.effect.ae.noisealpha"],
        "params":[{"id":"noiseType","label":"噪波类型","type":"float","default":0.0,"min":0.0,"max":3.0,"step":1.0},{"id":"amount","label":"噪波强度","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"randomSeed","label":"随机种子","type":"float","default":1.0,"min":1.0,"max":999.0,"step":1.0}],
        "sksl":f"""// {MARKER}: deterministic alpha-only noise.
uniform shader image;uniform float2 size;uniform float time,noiseType,amount,randomSeed;
float hash21(float2 p){{p=fract(p*float2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}}
half4 main(float2 coord){{half4 src=image.eval(coord);float t=(noiseType>1.5)?floor(time*30.0):0.0;float n=hash21(floor(coord)+float2(randomSeed,t));if(noiseType>0.5&&noiseType<1.5||noiseType>2.5)n*=n;float a=clamp(float(src.a)+(n-0.5)*2.0*amount,0.0,1.0);return half4(src.rgb,a);}}
""","cover_file":"nova-effect-ae-noise-alpha.png"
    },

    {
        "id":"nova-ae-venetian-blinds","name":"百叶窗转场（AE）","category":"transition","description":"通过角度、百叶宽度、完成度和柔化程度控制遮罩转场。","aliases":["Venetian Blinds (AE)","nova.effect.ae.venetianblinds"],
        "params":[{"id":"completion","label":"转场完成度","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.005},{"id":"direction","label":"转场方向","type":"float","default":0.0,"min":-180.0,"max":180.0,"step":1.0},{"id":"width","label":"百叶宽度（像素）","type":"float","default":20.0,"min":1.0,"max":200.0,"step":1.0},{"id":"feather","label":"边缘柔化（像素）","type":"float","default":0.0,"min":0.0,"max":50.0,"step":1.0}],
        "sksl":f"""// {MARKER}: native Venetian Blinds alpha transition.
uniform shader image;uniform float2 size;uniform float completion,direction,width,feather;
half4 main(float2 coord){{half4 src=image.eval(coord);float a=radians(direction);float2 n=float2(-sin(a),cos(a));float proj=dot(coord,n);float w=max(width,1.0);float local=mod(proj,w);float cut=clamp(completion,0.0,1.0)*w;float f=max(feather,0.0);float reveal=f>0.0?smoothstep(cut+f,cut-f,local):step(local,cut);return half4(src.rgb,float(src.a)*(1.0-reveal));}}
""","cover_file":"nova-effect-ae-venetian-blinds.png"
    },

    {
        "id":"nova-ae-solid-composite","name":"纯色合成（AE）","category":"color","description":"以纯色与原图进行正常、正片叠底、滤色、相加或叠加混合。","aliases":["Solid Composite (AE)","nova.effect.ae.solidcomposite"],
        "params":[{"id":"solidColor","label":"合成颜色","type":"color","default":"#FF5050"},{"id":"sourceOpacity","label":"原图混合强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01},{"id":"blend","label":"混合模式","type":"float","default":0.0,"min":0.0,"max":4.0,"step":1.0}],
        "sksl":f"""// {MARKER}: native solid composite blend modes.
uniform shader image;uniform float4 solidColor;uniform float sourceOpacity,blend;
half4 main(float2 coord){{half4 src=image.eval(coord);float3 a=solidColor.rgb;float3 b=float3(src.rgb);float op=clamp(sourceOpacity,0.0,1.0);int m=int(clamp(blend,0.0,4.0));float3 v;if(m==0)v=mix(a,b,op);else if(m==1)v=mix(a,a*b,op);else if(m==2)v=mix(a,1.0-(1.0-a)*(1.0-b),op);else if(m==3)v=min(a+b*op,1.0);else v=mix(a,mix(2.0*a*b,1.0-2.0*(1.0-a)*(1.0-b),step(0.5,a)),op);return half4(clamp(v,0.0,1.0),src.a);}}
""","cover_file":"nova-effect-ae-solid-composite.png"
    },

    {
        "id":"nova-ae-maximum","name":"最大值（AE）","category":"stylize","description":"在指定半径的方形邻域内取最大通道值，实现颜色或透明度膨胀。","aliases":["Maximum (AE)","nova.effect.ae.maximum"],
        "params":[{"id":"radius","label":"形态半径（像素）","type":"float","default":1.0,"min":1.0,"max":10.0,"step":1.0},{"id":"channel","label":"作用通道（0=颜色，1=透明度，2=RGB，3=红，4=绿，5=蓝）","type":"float","default":0.0,"min":0.0,"max":5.0,"step":1.0}],
        "sksl":f"""// {MARKER}: square-neighborhood maximum filter.
uniform shader image;uniform float2 size;uniform float radius,channel;
half4 main(float2 coord){{half4 src=image.eval(coord);float4 m=float4(0.0);int r=int(clamp(radius,1.0,10.0));for(int y=-10;y<=10;y++){{for(int x=-10;x<=10;x++){{if(abs(x)<=r&&abs(y)<=r){{float4 c=float4(image.eval(clamp(coord+float2(float(x),float(y)),0.0,size)));m=max(m,c);}}}}}}int ch=int(clamp(channel,0.0,5.0));float4 o=float4(src);if(ch==0||ch==2)o.rgb=m.rgb;else if(ch==1)o.a=m.a;else if(ch==3)o.r=m.r;else if(ch==4)o.g=m.g;else o.b=m.b;return half4(o);}}
""","cover_file":"nova-effect-ae-maximum.png"
    },
    {
        "id":"nova-ae-minimum","name":"最小值（AE）","category":"stylize","description":"在指定半径的方形邻域内取最小通道值，实现颜色或透明度腐蚀。","aliases":["Minimum (AE)","nova.effect.ae.minimum"],
        "params":[{"id":"radius","label":"形态半径（像素）","type":"float","default":1.0,"min":1.0,"max":10.0,"step":1.0},{"id":"channel","label":"作用通道（0=颜色，1=透明度，2=RGB，3=红，4=绿，5=蓝）","type":"float","default":0.0,"min":0.0,"max":5.0,"step":1.0}],
        "sksl":f"""// {MARKER}: square-neighborhood minimum filter.
uniform shader image;uniform float2 size;uniform float radius,channel;
half4 main(float2 coord){{half4 src=image.eval(coord);float4 m=float4(1.0);int r=int(clamp(radius,1.0,10.0));for(int y=-10;y<=10;y++){{for(int x=-10;x<=10;x++){{if(abs(x)<=r&&abs(y)<=r){{float4 c=float4(image.eval(clamp(coord+float2(float(x),float(y)),0.0,size)));m=min(m,c);}}}}}}int ch=int(clamp(channel,0.0,5.0));float4 o=float4(src);if(ch==0||ch==2)o.rgb=m.rgb;else if(ch==1)o.a=m.a;else if(ch==3)o.r=m.r;else if(ch==4)o.g=m.g;else o.b=m.b;return half4(o);}}
""","cover_file":"nova-effect-ae-minimum.png"
    },
    {
        "id":"nova-ae-tint-highlights-shadows","name":"高光与阴影着色（AE）","category":"color","description":"按亮度在阴影色和高光色之间渐变映射，支持保留亮度和混合强度。","aliases":["Tint Highlights & Shadows (AE)","nova.effect.ae.tinthlsh"],
        "params":[{"id":"shadowColor","label":"阴影颜色","type":"color","default":"#1A2E5C"},{"id":"highlightColor","label":"高光颜色","type":"color","default":"#F5E8C0"},{"id":"balance","label":"明暗平衡","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"softness","label":"过渡柔和度","type":"float","default":0.1,"min":0.001,"max":0.5,"step":0.005},{"id":"preserveLuminance","label":"保留亮度","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},{"id":"amountToTint","label":"着色强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: luminance-based highlight/shadow tint.
uniform shader image;uniform float4 shadowColor,highlightColor;uniform float balance,softness,preserveLuminance,amountToTint;
half4 main(float2 coord){{half4 src=image.eval(coord);float l=dot(float3(src.rgb),float3(0.299,0.587,0.114));float t=smoothstep(balance-max(softness,0.001),balance+max(softness,0.001),l);float3 c=mix(shadowColor.rgb,highlightColor.rgb,t);if(preserveLuminance>0.5)c+=l-dot(c,float3(0.299,0.587,0.114));return half4(mix(float3(src.rgb),clamp(c,0.0,1.0),clamp(amountToTint,0.0,1.0)),src.a);}}
""","cover_file":"nova-effect-ae-tint-highlights-shadows.png"
    },


    {
        "id":"nova-capcut-wave","name":"波浪扭曲（CapCut）","category":"distort","description":"按原始 Nova XML 参数进行水平正弦波位移。","aliases":["Wave (CapCut)","nova.effect.capcut.wave"],
        "params":[{"id":"amount","label":"振幅","type":"float","default":0.02,"min":0.0,"max":0.1,"step":0.001},{"id":"frequency","label":"频率","type":"float","default":10.0,"min":1.0,"max":50.0,"step":0.5},{"id":"speed","label":"速度","type":"float","default":2.0,"min":0.0,"max":10.0,"step":0.1}],
        "sksl":f"""// {MARKER}: Nova CapCut wave shader port.
uniform shader image;uniform float2 size;uniform float amount,frequency,speed,time;
half4 main(float2 coord){{float2 uv=coord;float2 n=uv/max(size,float2(1.0));uv.x+=sin(n.y*frequency+time*speed)*amount*size.x;return image.eval(clamp(uv,0.0,size));}}
""","cover_file":"nova-effect-capcut-wave.png"
    },
    {
        "id":"nova-capcut-scan-lines","name":"扫描线（CapCut）","category":"stylize","description":"按密度、强度和宽度生成 CRT 横向暗线。","aliases":["Scan Lines (CapCut)","nova.effect.capcut.scan-lines"],
        "params":[{"id":"density","label":"密度","type":"float","default":240.0,"min":40.0,"max":900.0,"step":2.0},{"id":"intensity","label":"强度","type":"float","default":0.35,"min":0.0,"max":1.0,"step":0.01},{"id":"thickness","label":"线条宽度","type":"float","default":0.5,"min":0.05,"max":0.95,"step":0.01}],
        "sksl":f"""// {MARKER}: Nova CapCut scan-lines shader port.
uniform shader image;uniform float2 size;uniform float density,intensity,thickness;
half4 main(float2 coord){{half4 c=image.eval(coord);float line=fract(coord.y/max(size.y,1.0)*density);float band=step(thickness,line);float dark=1.0-intensity*(1.0-band);return half4(float3(c.rgb)*dark,c.a);}}
""","cover_file":"nova-effect-capcut-scan-lines.png"
    },
    {
        "id":"nova-capcut-chromatic","name":"色差（CapCut）","category":"distort","description":"按离中心距离分离 RGB 通道，模拟镜头色差。","aliases":["Chromatic (CapCut)","nova.effect.capcut.chromatic"],
        "params":[{"id":"amount","label":"色差强度","type":"float","default":0.015,"min":0.0,"max":0.08,"step":0.0005}],
        "sksl":f"""// {MARKER}: Nova CapCut radial chromatic aberration.
uniform shader image;uniform float2 size;uniform float amount;
half4 main(float2 coord){{float2 d=(coord/max(size,float2(1.0))-0.5)*amount*size;half4 c=image.eval(coord);half4 r=image.eval(clamp(coord+d,0.0,size));half4 b=image.eval(clamp(coord-d,0.0,size));return half4(r.r,c.g,b.b,c.a);}}
""","cover_file":"nova-effect-capcut-chromatic.png"
    },
    {
        "id":"nova-capcut-bulge","name":"膨胀（CapCut）","category":"distort","description":"围绕可调中心进行径向膨胀或反向收缩。","aliases":["Bulge (CapCut)","nova.effect.capcut.bulge"],
        "params":[{"id":"centerX","label":"中心 X","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"centerY","label":"中心 Y","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"radius","label":"半径","type":"float","default":0.45,"min":0.05,"max":1.0,"step":0.01},{"id":"strength","label":"强度","type":"float","default":0.5,"min":-1.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: Nova CapCut radial bulge shader port.
uniform shader image;uniform float2 size;uniform float centerX,centerY,radius,strength;
half4 main(float2 coord){{float2 c=float2(centerX,centerY)*size;float2 d=coord-c;float r=length(d)/max(radius*min(size.x,size.y),0.001);if(r<1.0){{float k=1.0-pow(1.0-r,2.0)*strength;return image.eval(clamp(c+d*k,0.0,size));}}return image.eval(coord);}}
""","cover_file":"nova-effect-capcut-bulge.png"
    },
    {
        "id":"nova-capcut-zigzag","name":"锯齿波（CapCut）","category":"distort","description":"使用三角波对画面进行水平周期位移。","aliases":["Zigzag (CapCut)","nova.effect.capcut.zigzag"],
        "params":[{"id":"amount","label":"振幅","type":"float","default":0.015,"min":0.0,"max":0.08,"step":0.001},{"id":"frequency","label":"频率","type":"float","default":18.0,"min":1.0,"max":60.0,"step":0.5},{"id":"speed","label":"速度","type":"float","default":1.5,"min":0.0,"max":8.0,"step":0.05}],
        "sksl":f"""// {MARKER}: Nova CapCut triangular wave shader port.
uniform shader image;uniform float2 size;uniform float amount,frequency,speed,time;
half4 main(float2 coord){{float2 n=coord/max(size,float2(1.0));float p=n.y*frequency+time*speed;float tri=abs(fract(p)*2.0-1.0)*2.0-1.0;return image.eval(clamp(coord+float2(tri*amount*size.x,0.0),0.0,size));}}
""","cover_file":"nova-effect-capcut-zigzag.png"
    },
    {
        "id":"nova-capcut-zoom-in","name":"推进变焦（CapCut）","category":"distort","description":"以可调焦点和速度持续推进画面。","aliases":["Zoom In (CapCut)","nova.effect.capcut.zoom.in"],
        "params":[{"id":"focus","label":"焦点","type":"point","default":[0.5,0.5]},{"id":"speed","label":"速度","type":"float","default":0.05,"min":0.0,"max":0.3,"step":0.005}],
        "sksl":f"""// {MARKER}: Nova CapCut zoom-in shader port.
uniform shader image;uniform float2 size,focus;uniform float speed,time;
half4 main(float2 coord){{float s=1.0+time*speed;float2 uv=(coord/max(size,float2(1.0))-focus)/s+focus;return image.eval(clamp(uv*size,0.0,size));}}
""","cover_file":"nova-effect-capcut-zoom-in.png"
    },
    {
        "id":"nova-capcut-zoom-out","name":"拉远变焦（CapCut）","category":"distort","description":"以可调焦点和速度持续拉远画面。","aliases":["Zoom Out (CapCut)","nova.effect.capcut.zoom.out"],
        "params":[{"id":"focus","label":"焦点","type":"point","default":[0.5,0.5]},{"id":"speed","label":"速度","type":"float","default":0.05,"min":0.0,"max":0.3,"step":0.005}],
        "sksl":f"""// {MARKER}: Nova CapCut zoom-out shader port.
uniform shader image;uniform float2 size,focus;uniform float speed,time;
half4 main(float2 coord){{float s=1.0/(1.0+time*speed);float2 uv=(coord/max(size,float2(1.0))-focus)/s+focus;return image.eval(clamp(uv*size,0.0,size));}}
""","cover_file":"nova-effect-capcut-zoom-out.png"
    },
    {
        "id":"nova-capcut-pop","name":"节拍弹跳（CapCut）","category":"stylize","description":"按节拍频率产生快速缩放脉冲。","aliases":["Pop (CapCut)","nova.effect.capcut.pop"],
        "params":[{"id":"rate","label":"节拍频率","type":"float","default":2.0,"min":0.2,"max":10.0,"step":0.05},{"id":"amount","label":"缩放幅度","type":"float","default":0.1,"min":0.0,"max":0.5,"step":0.01}],
        "sksl":f"""// {MARKER}: Nova CapCut beat pop shader port.
uniform shader image;uniform float2 size;uniform float rate,amount,time;
half4 main(float2 coord){{float t=fract(time*rate);float pulse=pow(1.0-t,3.0);float s=1.0+amount*pulse;float2 uv=(coord/max(size,float2(1.0))-0.5)/s+0.5;return image.eval(uv*size);}}
""","cover_file":"nova-effect-capcut-pop.png"
    },
    {
        "id":"nova-capcut-flash","name":"闪光脉冲（CapCut）","category":"stylize","description":"按节拍频率将画面与可调颜色进行脉冲混合。","aliases":["Flash (CapCut)","nova.effect.capcut.flash"],
        "params":[{"id":"rate","label":"闪光频率","type":"float","default":2.0,"min":0.2,"max":10.0,"step":0.05},{"id":"strength","label":"强度","type":"float","default":0.6,"min":0.0,"max":1.0,"step":0.01},{"id":"color","label":"闪光颜色","type":"color","default":"#FFFFFF"}],
        "sksl":f"""// {MARKER}: Nova CapCut flash pulse shader port.
uniform shader image;uniform float rate,strength,time;uniform float4 color;
half4 main(float2 coord){{half4 src=image.eval(coord);float pulse=pow(1.0-fract(time*rate),3.0)*strength;return half4(mix(float3(src.rgb),color.rgb,pulse),src.a);}}
""","cover_file":"nova-effect-capcut-flash.png"
    },


    {
        "id":"nova-ae-tritone","name":"三色调（AE）","category":"color","description":"按 Rec.601 亮度在阴影、中间调和高光三种颜色之间映射。","aliases":["Tritone (AE)","nova.effect.aetritone"],
        "params":[{"id":"highlights","label":"高光颜色","type":"color","default":"#FFFFFF"},{"id":"midtones","label":"中间调颜色","type":"color","default":"#7F6446"},{"id":"shadows","label":"阴影颜色","type":"color","default":"#000000"},{"id":"blendWithOriginal","label":"原图混合","type":"float","default":0.0,"min":0.0,"max":100.0,"step":1.0}],
        "sksl":f"""// {MARKER}: AE Tritone XML formula.
uniform shader image;uniform float4 highlights,midtones,shadows;uniform float blendWithOriginal;
half4 main(float2 coord){{half4 src=image.eval(coord);float y=dot(float3(src.rgb),float3(0.299,0.587,0.114));float3 c=y<0.5?mix(shadows.rgb,midtones.rgb,clamp(y*2.0,0.0,1.0)):mix(midtones.rgb,highlights.rgb,clamp(y*2.0-1.0,0.0,1.0));return half4(mix(c,float3(src.rgb),clamp(blendWithOriginal/100.0,0.0,1.0)),src.a);}}
""","cover_file":"nova-effect-ae-tritone.png"
    },
    {
        "id":"nova-ae-luma-key","name":"亮度键控（AE）","category":"key","description":"以 Rec.601 亮度为依据，支持四种键控模式、阈值、容差、柔和度和基准。","aliases":["Luma Key (AE)","nova.effect.ae.lumakey"],
        "params":[{"id":"mode","label":"键控模式","type":"float","default":0.0,"min":0.0,"max":3.0,"step":1.0},{"id":"threshold","label":"亮度阈值","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.005},{"id":"tolerance","label":"容差","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.005},{"id":"softness","label":"边缘柔和度","type":"float","default":0.05,"min":0.001,"max":1.0,"step":0.005},{"id":"pedestal","label":"基准","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: AE Luma Key XML formula.
uniform shader image;uniform float mode,threshold,tolerance,softness,pedestal;
half4 main(float2 coord){{half4 src=image.eval(coord);float y=dot(float3(src.rgb),float3(0.299,0.587,0.114));float d=abs(y-threshold);float s=max(softness,0.001);int m=int(clamp(mode,0.0,3.0));float a;if(m==0)a=1.0-clamp((y-threshold+tolerance)/s,0.0,1.0);else if(m==1)a=clamp((y-threshold+tolerance)/s,0.0,1.0);else if(m==2)a=clamp((d-tolerance)/s,0.0,1.0);else a=1.0-clamp((d-tolerance)/s,0.0,1.0);return half4(src.rgb,src.a*a*(1.0-pedestal));}}
""","cover_file":"nova-effect-ae-luma-key.png"
    },
    {
        "id":"nova-ae-grid","name":"网格（AE）","category":"generate","description":"生成可调间距、线宽、柔和度和颜色的横纵网格。","aliases":["Grid (AE)","nova.effect.ae.grid"],
        "params":[{"id":"anchor","label":"锚点","type":"point","default":[0.0,0.0]},{"id":"sizeX","label":"横向间距","type":"float","default":50.0,"min":1.0,"max":500.0,"step":1.0},{"id":"sizeY","label":"纵向间距","type":"float","default":50.0,"min":1.0,"max":500.0,"step":1.0},{"id":"border","label":"线条宽度","type":"float","default":2.0,"min":0.1,"max":40.0,"step":0.1},{"id":"feather","label":"边缘柔和度","type":"float","default":0.0,"min":0.0,"max":20.0,"step":0.5},{"id":"gridColor","label":"网格颜色","type":"color","default":"#FFFFFF"},{"id":"opacity","label":"不透明度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01},{"id":"overBlack","label":"透明底叠加","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],
        "sksl":f"""// {MARKER}: AE Grid XML formula.
uniform shader image;uniform float2 size,anchor;uniform float sizeX,sizeY,border,feather,opacity,overBlack;uniform float4 gridColor;
float lineMask(float v,float cell){{float d=mod(v,cell);float dist=min(d,cell-d);return 1.0-smoothstep(border-max(feather,0.001),border+max(feather,0.001),dist);}}
half4 main(float2 coord){{half4 src=image.eval(coord);float2 p=coord-anchor*size;float m=max(lineMask(p.x,max(sizeX,1.0)),lineMask(p.y,max(sizeY,1.0)))*clamp(opacity,0.0,1.0);float4 base=mix(float4(src),float4(0.0),step(0.5,overBlack));return half4(mix(base,float4(gridColor.rgb,1.0),m));}}
""","cover_file":"nova-effect-ae-grid.png"
    },
    {
        "id": "nova-capcut-fade-in", "name": "淡入（CapCut）", "category": "transition", "description": "按时间逐渐显现画面。",
        "aliases": ["淡入（CapCut）", "nova-capcut-fade-in"],
        "params": [{"id":"duration","label":"持续时间","type":"float","default":1,"min":0.05,"max":10,"step":0.05}],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native SkSL preview for the matching Ae CPU effect.
uniform shader image; uniform float duration; uniform float time; half4 main(float2 coord) { half4 c=image.eval(coord); return half4(c.rgb*clamp(time/max(duration,0.001),0.0,1.0),c.a); }
""",
        "cover_file": "nova-effect-capcut-fade-in.png"
    },
    {
        "id": "nova-capcut-fade-out", "name": "淡出（CapCut）", "category": "transition", "description": "按时间逐渐淡出画面。",
        "aliases": ["淡出（CapCut）", "nova-capcut-fade-out"],
        "params": [{"id":"duration","label":"持续时间","type":"float","default":1,"min":0.05,"max":10,"step":0.05}],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native SkSL preview for the matching Ae CPU effect.
uniform shader image; uniform float duration; uniform float time; half4 main(float2 coord) { half4 c=image.eval(coord); return half4(c.rgb*(1.0-clamp(time/max(duration,0.001),0.0,1.0)),c.a); }
""",
        "cover_file": "nova-effect-capcut-fade-out.png"
    },
    {
        "id": "nova-capcut-strobe", "name": "频闪（CapCut）", "category": "stylize", "description": "以频率和亮灯占比控制闪烁。",
        "aliases": ["频闪（CapCut）", "nova-capcut-strobe"],
        "params": [{"id":"rate","label":"频率","type":"float","default":8,"min":0.1,"max":60,"step":0.1},{"id":"duty","label":"亮灯占比","type":"float","default":0.5,"min":0,"max":1,"step":0.01}],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native SkSL preview for the matching Ae CPU effect.
uniform shader image; uniform float rate; uniform float duty; uniform float time; half4 main(float2 coord) { half4 c=image.eval(coord); float phase=fract(time*rate); return half4(c.rgb*(phase<=duty?1.0:0.0),c.a); }
""",
        "cover_file": "nova-effect-capcut-strobe.png"
    },
    {
        "id": "nova-capcut-rolling-shutter", "name": "滚动快门（CapCut）", "category": "distortion", "description": "按扫描行偏移画面，模拟滚动快门倾斜。",
        "aliases": ["滚动快门（CapCut）", "nova-capcut-rolling-shutter"],
        "params": [{"id":"speed","label":"速度","type":"float","default":2,"min":0,"max":10,"step":0.1},{"id":"skew","label":"倾斜幅度","type":"float","default":0.05,"min":-0.3,"max":0.3,"step":0.005}],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native SkSL preview for the matching Ae CPU effect.
uniform shader image; uniform float2 size; uniform float speed; uniform float skew; uniform float time; half4 main(float2 coord) { float shift=(coord.y/max(size.y,1.0)-0.5)*skew*size.x*sin(time*speed); return image.eval(coord+float2(shift,0.0)); }
""",
        "cover_file": "nova-effect-capcut-rolling-shutter.png"
    },
    {
        "id": "nova-capcut-heat-haze", "name": "热浪扭曲（CapCut）", "category": "distortion", "description": "双正弦位移模拟热空气扰动。",
        "aliases": ["热浪扭曲（CapCut）", "nova-capcut-heat-haze"],
        "params": [{"id":"amount","label":"扭曲强度","type":"float","default":0.01,"min":0,"max":0.08,"step":0.001},{"id":"frequency","label":"频率","type":"float","default":12,"min":1,"max":50,"step":0.5},{"id":"speed","label":"速度","type":"float","default":2,"min":0,"max":10,"step":0.1}],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native SkSL preview for the matching Ae CPU effect.
uniform shader image; uniform float2 size; uniform float amount; uniform float frequency; uniform float speed; uniform float time; half4 main(float2 coord) { float2 uv=coord/max(size,float2(1.0)); float wave=sin(uv.y*frequency+time*speed)*sin(uv.x*frequency*0.5-time*speed*0.7); return image.eval(coord+float2(wave*amount*size.x,0.0)); }
""",
        "cover_file": "nova-effect-capcut-heat-haze.png"
    },
    {
        "id": "nova-capcut-wiggle", "name": "摇摆扭曲（CapCut）", "category": "distortion", "description": "组合水平和垂直波形位移。",
        "aliases": ["摇摆扭曲（CapCut）", "nova-capcut-wiggle"],
        "params": [{"id":"amount","label":"扭曲强度","type":"float","default":0.01,"min":0,"max":0.08,"step":0.001},{"id":"frequency","label":"频率","type":"float","default":12,"min":1,"max":50,"step":0.5},{"id":"speed","label":"速度","type":"float","default":2,"min":0,"max":10,"step":0.1}],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native SkSL preview for the matching Ae CPU effect.
uniform shader image; uniform float2 size; uniform float amount; uniform float frequency; uniform float speed; uniform float time; half4 main(float2 coord) { float2 uv=coord/max(size,float2(1.0)); return image.eval(coord+float2(sin(uv.y*frequency+time*speed)*amount*size.x,cos(uv.x*frequency+time*speed)*amount*size.y)); }
""",
        "cover_file": "nova-effect-capcut-wiggle.png"
    },
    {
        "id": "nova-capcut-slit-scan", "name": "狭缝扫描（CapCut）", "category": "distortion", "description": "沿选定方向进行周期性狭缝位移。",
        "aliases": ["狭缝扫描（CapCut）", "nova-capcut-slit-scan"],
        "params": [{"id":"amount","label":"位移强度","type":"float","default":0.02,"min":0,"max":0.1,"step":0.001},{"id":"frequency","label":"频率","type":"float","default":6,"min":1,"max":30,"step":0.5},{"id":"direction","label":"扫描方向","type":"float","default":0,"min":0,"max":1,"step":1}],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native SkSL preview for the matching Ae CPU effect.
uniform shader image; uniform float2 size; uniform float amount; uniform float frequency; uniform float direction; half4 main(float2 coord) { float phase=direction>=0.5?sin(coord.y/max(size.y,1.0)*frequency*6.28318):sin(coord.x/max(size.x,1.0)*frequency*6.28318); float2 shift=direction>=0.5?float2(phase*amount*size.x,0.0):float2(0.0,phase*amount*size.y); return image.eval(coord+shift); }
""",
        "cover_file": "nova-effect-capcut-slit-scan.png"
    },
    {
        "id": "nova-capcut-butterfly", "name": "蝴蝶镜像（CapCut）", "category": "distortion", "description": "围绕可调中心翻转采样坐标。",
        "aliases": ["蝴蝶镜像（CapCut）", "nova-capcut-butterfly"],
        "params": [{"id":"center","label":"镜像中心","type":"point","default":[0.5,0.5]}],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native SkSL preview for the matching Ae CPU effect.
uniform shader image; uniform float2 size; uniform float2 center; half4 main(float2 coord) { float2 uv=coord/max(size,float2(1.0)); return image.eval(clamp(2.0*center-uv,0.0,1.0)*size); }
""",
        "cover_file": "nova-effect-capcut-butterfly.png"
    },
    {
        "id":"nova-ae-brightness-contrast","name":"亮度与对比度（AE）","category":"color","description":"按 AE 亮度与对比度公式调整 RGB，可切换传统亮度模式。",
        "aliases":["Brightness & Contrast (AE)","nova.effect.ae.brightnesscontrast"],
        "params":[{"id":"brightness","label":"亮度","type":"float","default":0.0,"min":-255.0,"max":255.0,"step":1.0},{"id":"contrast","label":"对比度","type":"float","default":0.0,"min":-100.0,"max":100.0,"step":1.0},{"id":"legacy","label":"传统亮度模式","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],
        "sksl":"// NOVA_ARCHIVE_EFFECT_PORT_V1: AE brightness contrast.\nuniform shader image;uniform float brightness,contrast,legacy;half4 main(float2 coord){half4 c=image.eval(coord);float3 v=float3(c.rgb);float3 l=mix(v+brightness/255.0,v+brightness/255.0*(1.0-abs(2.0*v-1.0)),1.0-clamp(legacy,0.0,1.0));return half4(clamp((l-0.5)*(1.0+contrast/100.0)+0.5,0.0,1.0),c.a);}",
        "cover_file":"nova-effect-ae-brightness-contrast.png"
    },
    {
        "id":"nova-ae-tint","name":"双色映射（AE）","category":"color","description":"按亮度在黑场映射色与白场映射色之间混合，并可调节效果强度。",
        "aliases":["Tint (AE)","nova.effect.aetint"],
        "params":[{"id":"mapBlackTo","label":"黑场映射色","type":"color","default":"#202040"},{"id":"mapWhiteTo","label":"白场映射色","type":"color","default":"#FFF0D0"},{"id":"amountToTint","label":"着色量","type":"float","default":100.0,"min":0.0,"max":100.0,"step":1.0}],
        "sksl":"// NOVA_ARCHIVE_EFFECT_PORT_V1: AE tint.\nuniform shader image;uniform float4 mapBlackTo,mapWhiteTo;uniform float amountToTint;half4 main(float2 coord){half4 c=image.eval(coord);float y=dot(float3(c.rgb),float3(0.299,0.587,0.114));float3 m=mix(mapBlackTo.rgb,mapWhiteTo.rgb,y);return half4(mix(float3(c.rgb),m,clamp(amountToTint/100.0,0.0,1.0)),c.a);}",
        "cover_file":"nova-effect-ae-tint.png"
    },
    {
        "id":"nova-vegas-black-white","name":"黑白（Vegas）","category":"color","description":"以 RGB 平均值生成灰度，并通过混合量控制黑白效果。",
        "aliases":["Vegas Black & White","nova.effect.vegasblackandwhite"],
        "params":[{"id":"blend","label":"黑白混合量","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":"// NOVA_ARCHIVE_EFFECT_PORT_V1: Vegas black white.\nuniform shader image;uniform float blend;half4 main(float2 coord){half4 c=image.eval(coord);float y=(c.r+c.g+c.b)/3.0;return half4(mix(float3(c.rgb),float3(y),clamp(blend,0.0,1.0)),c.a);}",
        "cover_file":"nova-effect-vegas-black-white.png"
    },
    {
        "id":"nova-vegas-brightness-contrast","name":"亮度与对比度（Vegas）","category":"color","description":"以可调中心点控制亮度和对比度，保留 Vegas 原生参数语义。",
        "aliases":["Vegas Brightness & Contrast","nova.effect.vegasbrightnesscontrast"],
        "params":[{"id":"brightness","label":"亮度","type":"float","default":0.0,"min":-1.0,"max":1.0,"step":0.01},{"id":"contrast","label":"对比度","type":"float","default":0.0,"min":-1.0,"max":0.99,"step":0.01},{"id":"center","label":"对比中心","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":"// NOVA_ARCHIVE_EFFECT_PORT_V1: Vegas brightness contrast.\nuniform shader image;uniform float brightness,contrast,center;half4 main(float2 coord){half4 c=image.eval(coord);float k=contrast>=0.0?1.0/max(1.0-contrast,0.000001):1.0+contrast;return half4(clamp((float3(c.rgb)+brightness-center)*k+center,0.0,1.0),c.a);}",
        "cover_file":"nova-effect-vegas-brightness-contrast.png"
    },
    {
        "id": "nova-vibrance",
        "name": "自然饱和度",
        "category": "color",
        "description": "增强低饱和区域并提供肤色保护，同时可微调整体饱和度。",
        "aliases": [
            "Vibrance",
            "nova.effect.vibrance"
        ],
        "params": [
            {
                "id": "vibranceF",
                "label": "自然饱和度",
                "type": "float",
                "default": 0.4,
                "min": -1,
                "max": 2,
                "step": 0.01
            },
            {
                "id": "saturationF",
                "label": "整体饱和度",
                "type": "float",
                "default": 0,
                "min": -1,
                "max": 1,
                "step": 0.01
            },
            {
                "id": "skinProtect",
                "label": "肤色保护",
                "type": "float",
                "default": 0.5,
                "min": 0,
                "max": 1,
                "step": 0.01
            }
        ],
        "sksl": "// NOVA_ARCHIVE_EFFECT_PORT_V1: vibrance with skin protection.\nuniform shader image;uniform float vibranceF,saturationF,skinProtect;half4 main(float2 coord){half4 c=image.eval(coord);float3 v=float3(c.rgb);float mx=max(v.r,max(v.g,v.b)),mn=min(v.r,min(v.g,v.b));float sat=mx-mn;float y=dot(v,float3(0.299,0.587,0.114));float w=(1.0-sat)*vibranceF;if(skinProtect>0.0&&v.r>v.g&&v.g>v.b){w*=1.0-clamp((v.r-v.b)*2.0,0.0,1.0)*skinProtect;}float3 q=float3(y)+(v-y)*(1.0+w);float qy=dot(q,float3(0.299,0.587,0.114));q=mix(float3(qy),q,1.0+saturationF);return half4(clamp(q,0.0,1.0),c.a);}",
        "cover_file": "nova-effect-vibrance.png"
    },
    {
        "id": "nova-am-invert",
        "name": "通道反相（AM）",
        "category": "color",
        "description": "分别控制红、绿、蓝通道的反相开关。",
        "aliases": [
            "AM Invert",
            "nova.effect.am-invert"
        ],
        "params": [
            {
                "id": "invertRed",
                "label": "反相红色",
                "type": "float",
                "default": 1,
                "min": 0,
                "max": 1,
                "step": 1
            },
            {
                "id": "invertGreen",
                "label": "反相绿色",
                "type": "float",
                "default": 1,
                "min": 0,
                "max": 1,
                "step": 1
            },
            {
                "id": "invertBlue",
                "label": "反相蓝色",
                "type": "float",
                "default": 1,
                "min": 0,
                "max": 1,
                "step": 1
            }
        ],
        "sksl": "// NOVA_ARCHIVE_EFFECT_PORT_V1: per-channel inversion.\nuniform shader image;uniform float invertRed,invertGreen,invertBlue;half4 main(float2 coord){half4 c=image.eval(coord);return half4(mix(c.r,1.0-c.r,clamp(invertRed,0.0,1.0)),mix(c.g,1.0-c.g,clamp(invertGreen,0.0,1.0)),mix(c.b,1.0-c.b,clamp(invertBlue,0.0,1.0)),c.a);}",
        "cover_file": "nova-effect-am-invert.png"
    },
    {
        "id": "nova-solarize",
        "name": "曝光反转",
        "category": "color",
        "description": "按阈值与柔和过渡对亮度或 RGB 通道执行曝光反转。",
        "aliases": [
            "Solarize",
            "nova.effect.solarize"
        ],
        "params": [
            {
                "id": "level",
                "label": "阈值",
                "type": "float",
                "default": 0.5,
                "min": 0,
                "max": 1,
                "step": 0.01
            },
            {
                "id": "softness",
                "label": "过渡柔和度",
                "type": "float",
                "default": 0.15,
                "min": 0.001,
                "max": 0.6,
                "step": 0.001
            },
            {
                "id": "channels",
                "label": "作用范围",
                "type": "float",
                "default": 0,
                "min": 0,
                "max": 4,
                "step": 1
            }
        ],
        "sksl": "// NOVA_ARCHIVE_EFFECT_PORT_V1: solarize channel fold.\nuniform shader image;uniform float level,softness,channels;float solar(float v){float folded=1.0-abs(v-level)/max(1.0-level,0.001);float t=smoothstep(level-softness,level+softness,v);return clamp(mix(v,folded,t),0.0,1.0);}half4 main(float2 coord){half4 c=image.eval(coord);float3 v=float3(c.rgb);if(channels<0.5){float y=dot(v,float3(0.299,0.587,0.114));float z=solar(y);v=clamp(v+(z-y),0.0,1.0);}else if(channels<1.5){v=float3(solar(v.r),solar(v.g),solar(v.b));}else if(channels<2.5){v.r=solar(v.r);}else if(channels<3.5){v.g=solar(v.g);}else{v.b=solar(v.b);}return half4(v,c.a);}",
        "cover_file": "nova-effect-solarize.png"
    },
    {
        "id": "nova-ae-posterize",
        "name": "色调分离（AE）",
        "category": "color",
        "description": "按指定色阶数量对 RGB 通道量化，形成分色效果。",
        "aliases": [
            "Posterize (AE)",
            "nova.effect.ae.posterize"
        ],
        "params": [
            {
                "id": "level",
                "label": "色阶数量",
                "type": "float",
                "default": 4,
                "min": 2,
                "max": 255,
                "step": 1
            }
        ],
        "sksl": "// NOVA_ARCHIVE_EFFECT_PORT_V1: AE posterize.\nuniform shader image;uniform float level;half4 main(float2 coord){half4 c=image.eval(coord);float n=clamp(floor(level+0.5),2.0,255.0);return half4(floor(float3(c.rgb)*n)/max(n-1.0,1.0),c.a);}",
        "cover_file": "nova-effect-ae-posterize.png"
    },
    {
        "id": "nova-ae-threshold",
        "name": "黑白阈值（AE）",
        "category": "color",
        "description": "按亮度阈值将画面转换为黑白图像。",
        "aliases": [
            "Threshold (AE)",
            "nova.effect.ae.threshold"
        ],
        "params": [
            {
                "id": "level",
                "label": "阈值",
                "type": "float",
                "default": 0.5,
                "min": 0,
                "max": 1,
                "step": 0.001
            }
        ],
        "sksl": "// NOVA_ARCHIVE_EFFECT_PORT_V1: AE luminance threshold.\nuniform shader image;uniform float level;half4 main(float2 coord){half4 c=image.eval(coord);float y=dot(float3(c.rgb),float3(0.299,0.587,0.114));float v=y>=level?1.0:0.0;return half4(v,v,v,c.a);}",
        "cover_file": "nova-effect-ae-threshold.png"
    },
    {
        "id": "nova-capcut-cold-fade",
        "name": "冷调褪色（CapCut）",
        "category": "color",
        "description": "降低对比度并向冷色偏移，形成褪色胶片观感。",
        "aliases": [
            "Cold Fade (CapCut)",
            "nova.effect.capcut.cold.fade"
        ],
        "params": [
            {
                "id": "fade",
                "label": "褪色强度",
                "type": "float",
                "default": 0.3,
                "min": 0,
                "max": 0.6,
                "step": 0.01
            }
        ],
        "sksl": "// NOVA_ARCHIVE_EFFECT_PORT_V1: cool faded grade.\nuniform shader image;uniform float fade;half4 main(float2 coord){half4 c=image.eval(coord);float f=clamp(fade,0.0,0.6);float3 v=(float3(c.rgb)-0.5)*(1.0-f)+0.5;v=mix(v,float3(0.40,0.48,0.62),f*0.18);return half4(clamp(v,0.0,1.0),c.a);}",
        "cover_file": "nova-effect-capcut-cold-fade.png"
    },
    {
        "id": "nova-capcut-pastel",
        "name": "柔和粉彩（CapCut）",
        "category": "color",
        "description": "提升亮度并压低对比度，生成柔和粉彩色调。",
        "aliases": [
            "Pastel (CapCut)",
            "nova.effect.capcut.pastel"
        ],
        "params": [
            {
                "id": "intensity",
                "label": "强度",
                "type": "float",
                "default": 1,
                "min": 0,
                "max": 1,
                "step": 0.01
            }
        ],
        "sksl": "// NOVA_ARCHIVE_EFFECT_PORT_V1: pastel grade.\nuniform shader image;uniform float intensity;half4 main(float2 coord){half4 c=image.eval(coord);float3 p=clamp(float3(c.rgb)*0.78+0.22,0.0,1.0);return half4(mix(float3(c.rgb),p,clamp(intensity,0.0,1.0)),c.a);}",
        "cover_file": "nova-effect-capcut-pastel.png"
    },
    {
        "id": "nova-capcut-silver",
        "name": "银色调（CapCut）",
        "category": "color",
        "description": "降低色彩饱和度并偏向冷银灰色调。",
        "aliases": [
            "Silver (CapCut)",
            "nova.effect.capcut.silver"
        ],
        "params": [
            {
                "id": "intensity",
                "label": "强度",
                "type": "float",
                "default": 1,
                "min": 0,
                "max": 1,
                "step": 0.01
            }
        ],
        "sksl": "// NOVA_ARCHIVE_EFFECT_PORT_V1: silver monochrome grade.\nuniform shader image;uniform float intensity;half4 main(float2 coord){half4 c=image.eval(coord);float y=dot(float3(c.rgb),float3(0.299,0.587,0.114));float3 silver=float3(y*0.88,y*0.94,y);return half4(mix(float3(c.rgb),silver,clamp(intensity,0.0,1.0)),c.a);}",
        "cover_file": "nova-effect-capcut-silver.png"
    },

    {
        "id": "nova-ae-alpha-from-max",
        "name": "最大颜色生成 Alpha（AE）",
        "category": "keying",
        "description": "以 RGB 最大通道生成透明度，可保留原始颜色或反转透明度。",
        "aliases": ["Alpha From Max Color (AE)", "nova.effect.ae.alphafrommax"],
        "params": [
            {"id": "preserveRGB", "label": "保留原始 RGB", "type": "float", "default": 0.0, "min": 0.0, "max": 1.0, "step": 1.0},
            {"id": "invertColors", "label": "反转颜色", "type": "float", "default": 0.0, "min": 0.0, "max": 1.0, "step": 1.0}
        ],
        "sksl": f"""// {MARKER}: alpha generated from maximum RGB channel.
uniform shader image;
uniform float preserveRGB;
uniform float invertColors;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float3 rgb = float3(src.rgb);
    float alpha = max(rgb.r, max(rgb.g, rgb.b));
    alpha = mix(alpha, 1.0 - alpha, clamp(invertColors, 0.0, 1.0));
    float3 outRgb = mix(float3(1.0), rgb, clamp(preserveRGB, 0.0, 1.0));
    return half4(outRgb, src.a * alpha);
}}
""",
        "cover_file": "nova-effect-ae-alpha-from-max.png"
    },
    {
        "id": "nova-capcut-warm-fade",
        "name": "暖调褪色（CapCut）",
        "category": "color",
        "description": "降低对比度并向暖色偏移，形成暖调褪色胶片观感。",
        "aliases": ["Warm Fade (CapCut)", "nova.effect.capcut.warm.fade"],
        "params": [{"id": "fade", "label": "褪色强度", "type": "float", "default": 0.3, "min": 0.0, "max": 0.6, "step": 0.01}],
        "sksl": f"""// {MARKER}: warm faded color grade.
uniform shader image;
uniform float fade;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float f = clamp(fade, 0.0, 0.6);
    float3 rgb = (float3(src.rgb) - 0.5) * (1.0 - f) + 0.5;
    rgb = mix(rgb, float3(0.64, 0.48, 0.30), f * 0.18);
    return half4(clamp(rgb, 0.0, 1.0), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-warm-fade.png"
    },
    {
        "id": "nova-ae-fill",
        "name": "填充（AE）",
        "category": "color",
        "description": "使用指定颜色填充图层不透明区域，可反转透明区域并调节不透明度。",
        "aliases": ["Fill (AE)", "nova.effect.aefill"],
        "params": [
            {"id": "color", "label": "填充颜色", "type": "color", "default": "#FF0000"},
            {"id": "invert", "label": "反转透明区域", "type": "float", "default": 0.0, "min": 0.0, "max": 1.0, "step": 1.0},
            {"id": "opacity", "label": "不透明度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}
        ],
        "sksl": f"""// {MARKER}: solid color fill respecting source alpha.
uniform shader image;
uniform float4 color;
uniform float invert;
uniform float opacity;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float mask = mix(src.a, 1.0 - src.a, clamp(invert, 0.0, 1.0));
    float alpha = clamp(mask * opacity, 0.0, 1.0);
    return half4(color.rgb, alpha);
}}
""",
        "cover_file": "nova-effect-ae-fill.png"
    },
    {
        "id": "nova-capcut-gradient-map",
        "name": "渐变映射（CapCut）",
        "category": "color",
        "description": "按画面亮度在暗部颜色与亮部颜色之间映射渐变，并可调整伽马。",
        "aliases": ["Gradient Map (CapCut)", "nova.effect.capcut.gradient.map"],
        "params": [
            {"id": "low", "label": "暗部颜色", "type": "color", "default": "#120033"},
            {"id": "high", "label": "亮部颜色", "type": "color", "default": "#FFBF70"},
            {"id": "gamma", "label": "伽马", "type": "float", "default": 1.0, "min": 0.3, "max": 3.0, "step": 0.01}
        ],
        "sksl": f"""// {MARKER}: luminance-driven gradient map.
uniform shader image;
uniform float4 low;
uniform float4 high;
uniform float gamma;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float y = dot(float3(src.rgb), float3(0.299, 0.587, 0.114));
    float t = pow(clamp(y, 0.0, 1.0), 1.0 / max(gamma, 0.001));
    return half4(mix(low.rgb, high.rgb, t), src.a);
}}
""",
        "cover_file": "nova-effect-capcut-gradient-map.png"
    },

    {
        "id": "nova-ae-emboss",
        "name": "浮雕（AE）",
        "category": "stylize",
        "description": "按方向采样前后像素差生成浮雕光照，并可混合原图。",
        "aliases": ["Emboss (AE)", "nova.effect.ae.emboss"],
        "params": [
            {"id":"direction","label":"方向","type":"float","default":45.0,"min":0.0,"max":360.0,"step":1.0},
            {"id":"relief","label":"浮雕深度","type":"float","default":1.0,"min":0.0,"max":10.0,"step":0.1},
            {"id":"contrast","label":"对比度","type":"float","default":100.0,"min":0.0,"max":500.0,"step":1.0},
            {"id":"blendWithOriginal","label":"与原图混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}
        ],
        "sksl": f"""// {MARKER}: directional emboss based on neighboring image samples.
uniform shader image; uniform float direction; uniform float relief; uniform float contrast; uniform float blendWithOriginal;
half4 main(float2 coord) {{
    float a=radians(direction); float2 d=float2(cos(a),-sin(a))*relief;
    half4 src=image.eval(coord); float3 f=float3(image.eval(coord+d).rgb); float3 b=float3(image.eval(coord-d).rgb);
    float3 embossed=clamp(0.5+(f-b)*(contrast/100.0),0.0,1.0);
    return half4(mix(embossed,float3(src.rgb),clamp(blendWithOriginal,0.0,1.0)),src.a);
}}""",
        "cover_file": "nova-effect-ae-emboss.png"
    },
    {
        "id": "nova-ae-fastboxblur",
        "name": "快速方框模糊（AE）",
        "category": "blur",
        "description": "使用均匀多点采样快速柔化画面。",
        "aliases": ["Fast Box Blur", "nova.effect.ae.fastboxblur"],
        "params": [
            {"id":"blurRadius","label":"模糊半径","type":"float","default":2.0,"min":0.0,"max":40.0,"step":0.5},
            {"id":"repeatEdge","label":"重复边缘像素","type":"float","default":1.0,"min":0.0,"max":1.0,"step":1.0}
        ],
        "sksl": f"""// {MARKER}: compact 5x5 box blur approximation.
uniform shader image; uniform float blurRadius; uniform float repeatEdge;
half4 main(float2 coord) {{
    float2 px=blurRadius/float2(5.0,5.0); half4 acc=half4(0.0); float n=0.0;
    for(int y=-2;y<=2;y++){{for(int x=-2;x<=2;x++){{float2 uv=coord+float2(float(x),float(y))*px*0.5;if(repeatEdge>0.5)uv=clamp(uv,0.0,1.0);acc+=image.eval(uv);n+=1.0;}}}}
    return acc/max(n,1.0);
}}""",
        "cover_file": "nova-effect-ae-fastboxblur.png"
    },
    {
        "id": "nova-ae-sharpen",
        "name": "锐化（AE）",
        "category": "blur",
        "description": "通过四邻域拉普拉斯差分增强边缘细节。",
        "aliases": ["Sharpen", "nova.effect.ae.sharpen"],
        "params": [{"id":"sharpenAmount","label":"锐化强度","type":"float","default":20.0,"min":0.0,"max":400.0,"step":1.0}],
        "sksl": f"""// {MARKER}: four-neighbor Laplacian sharpen.
uniform shader image; uniform float sharpenAmount;
half4 main(float2 coord) {{
    half4 c=image.eval(coord); float2 px=float2(1.0)/float2(1024.0,1024.0);
    float3 n=float3(image.eval(coord+float2(0.0,px.y)).rgb)+float3(image.eval(coord-float2(0.0,px.y)).rgb)+float3(image.eval(coord+float2(px.x,0.0)).rgb)+float3(image.eval(coord-float2(px.x,0.0)).rgb);
    float k=sharpenAmount/100.0; return half4(clamp((1.0+4.0*k)*float3(c.rgb)-k*n,0.0,1.0),c.a);
}}""",
        "cover_file": "nova-effect-ae-sharpen.png"
    },

    {
        "id":"nova-capcut-duotone-pinkteal","name":"粉青双色调（CapCut）","category":"color",
        "description":"以暗部粉紫与高光青绿色之间的渐变重映射画面。",
        "aliases":["Duotone Pink Teal","nova.effect.capcut.duotone.pinkteal"],
        "params":[{"id":"intensity","label":"强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: pink and teal duotone.
uniform shader image; uniform float intensity;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float3 c=mix(float3(0.55,0.10,0.45),float3(0.60,1.0,0.95),y); return half4(mix(float3(s.rgb),c,clamp(intensity,0.0,1.0)),s.a); }}""",
        "cover_file":"nova-effect-capcut-duotone-pink-teal.png"
    },
    {
        "id":"nova-capcut-duotone-redcyan","name":"红青双色调（CapCut）","category":"color",
        "description":"以暗部红色和高光青色映射形成双色调效果。",
        "aliases":["Duotone Red Cyan","nova.effect.capcut.duotone.redcyan"],
        "params":[{"id":"intensity","label":"强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: red and cyan duotone.
uniform shader image; uniform float intensity;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float3 c=mix(float3(0.70,0.10,0.15),float3(0.30,0.95,1.0),y); return half4(mix(float3(s.rgb),c,clamp(intensity,0.0,1.0)),s.a); }}""",
        "cover_file":"nova-effect-capcut-duotone-red-cyan.png"
    },


    {
        "id":"nova-capcut-bw-film","name":"黑白胶片（CapCut）","category":"color",
        "description":"按红绿蓝权重转换黑白，并叠加可调胶片颗粒。",
        "aliases":["B&W Film","nova.effect.capcut.bw.film"],
        "params":[{"id":"red","label":"红色权重","type":"float","default":0.4,"min":0.0,"max":1.0,"step":0.01},{"id":"green","label":"绿色权重","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"blue","label":"蓝色权重","type":"float","default":0.1,"min":0.0,"max":1.0,"step":0.01},{"id":"grain","label":"胶片颗粒","type":"float","default":0.08,"min":0.0,"max":0.4,"step":0.005}],
        "sksl":f"""// {MARKER}: weighted monochrome with animated grain.
uniform shader image; uniform float red; uniform float green; uniform float blue; uniform float grain;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(red,green,blue))/max(red+green+blue,0.001); return half4(float3(clamp(y,0.0,1.0)),s.a); }}""",
        "cover_file":"nova-effect-capcut-bw-film.png"
    },
    {
        "id":"nova-capcut-cel-shade","name":"赛璐璐卡通（CapCut）","category":"stylize",
        "description":"将亮度分为多个硬边色阶，形成卡通阴影效果。",
        "aliases":["Cel Shade","nova.effect.capcut.cel.shade"],
        "params":[{"id":"steps","label":"色阶层数","type":"float","default":4.0,"min":2.0,"max":10.0,"step":1.0}],
        "sksl":f"""// {MARKER}: posterized luminance for cel shading.
uniform shader image; uniform float steps;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float q=floor(y*steps)/max(steps-1.0,1.0); float3 c=float3(s.rgb)*q/max(y,0.001); return half4(clamp(c,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-cel-shade.png"
    },
    {
        "id":"nova-capcut-cinestill","name":"Cinestill 800T 胶片","category":"color",
        "description":"对高亮区域添加红色光晕，并叠加钨丝灯胶片色偏。",
        "aliases":["Cinestill 800T","nova.effect.capcut.cinestill"],
        "params":[{"id":"halation","label":"红色光晕","type":"float","default":0.7,"min":0.0,"max":2.0,"step":0.01},{"id":"radius","label":"光晕范围","type":"float","default":0.5,"min":0.1,"max":2.0,"step":0.01}],
        "sksl":f"""// {MARKER}: highlight halation and tungsten film tint.
uniform shader image; uniform float halation; uniform float radius;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float hot=smoothstep(0.65,1.0,y)*halation; return half4(clamp(float3(s.r+hot,s.g+hot*0.2,s.b+hot*0.1)*float3(1.02,0.98,0.94),0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-cinestill.png"
    },
    {
        "id":"nova-capcut-clarity","name":"清晰度（CapCut）","category":"blur",
        "description":"通过局部亮度差增强纹理与细节对比度。",
        "aliases":["Clarity","nova.effect.capcut.clarity"],
        "params":[{"id":"amount","label":"强度","type":"float","default":0.5,"min":0.0,"max":2.0,"step":0.01},{"id":"radius","label":"半径","type":"float","default":3.0,"min":1.0,"max":10.0,"step":0.5}],
        "sksl":f"""// {MARKER}: local luminance detail enhancement.
uniform shader image; uniform float amount; uniform float radius;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 d=float2(radius)/float2(1024.0,1024.0); float3 b=(float3(image.eval(coord+d).rgb)+float3(image.eval(coord-d).rgb))*0.5; float y=dot(float3(s.rgb)-b,float3(0.299,0.587,0.114)); return half4(clamp(float3(s.rgb)+float3(s.rgb)*y*amount,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-clarity.png"
    },
    {
        "id":"nova-capcut-dusk","name":"黄昏色调（CapCut）","category":"color",
        "description":"阴影转为蓝紫色，高光叠加暖橙色。",
        "aliases":["Dusk","nova.effect.capcut.dusk"],
        "params":[{"id":"intensity","label":"强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: blue-violet shadows and warm highlights.
uniform shader image; uniform float intensity;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float t=smoothstep(0.1,0.85,y); float3 tint=mix(float3(0.20,0.18,0.40),float3(1.05,0.70,0.45),t); float3 c=pow(max(float3(s.rgb)*tint*1.15,float3(0.0)),float3(1.05)); return half4(mix(float3(s.rgb),c,clamp(intensity,0.0,1.0)),s.a); }}""",
        "cover_file":"nova-effect-capcut-dusk.png"
    },
    {
        "id":"nova-capcut-dreamy","name":"梦幻柔光（CapCut）","category":"stylize",
        "description":"柔化画面并在高光区域叠加粉色扩散辉光。",
        "aliases":["Dreamy","nova.effect.capcut.dreamy"],
        "params":[{"id":"softness","label":"柔和度","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"glow","label":"辉光","type":"float","default":0.4,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: dreamy soft pink glow.
uniform shader image; uniform float softness; uniform float glow;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float3 b=float3(image.eval(coord+float2(0.003,0.003)).rgb); float y=dot(b,float3(0.299,0.587,0.114)); float3 g=b*float3(1.0,0.75,0.9)*smoothstep(0.4,1.0,y)*glow*1.5; return half4(clamp(mix(float3(s.rgb),b,softness*0.6)+g,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-dreamy.png"
    },
    {
        "id":"nova-capcut-digital-noise","name":"数字噪点（CapCut）","category":"stylize",
        "description":"为 RGB 通道添加彼此独立的数字噪点。",
        "aliases":["Digital Noise","nova.effect.capcut.digital.noise"],
        "params":[{"id":"amount","label":"强度","type":"float","default":0.15,"min":0.0,"max":0.5,"step":0.005}],
        "sksl":f"""// {MARKER}: independent RGB channel noise.
uniform shader image; uniform float amount;
float hashN(float2 p) {{ return fract(sin(dot(p,float2(12.9898,78.233)))*43758.5453); }}
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 p=coord*1024.0; float3 n=float3(hashN(p+1.3),hashN(p+7.7),hashN(p+13.1))-0.5; return half4(clamp(float3(s.rgb)+n*amount,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-digital-noise.png"
    },
    {
        "id":"nova-capcut-crt","name":"CRT 显像管（CapCut）","category":"stylize",
        "description":"添加 CRT 扫描线、RGB 荧光分离和轻微屏幕弯曲。",
        "aliases":["CRT","nova.effect.capcut.crt"],
        "params":[{"id":"scan","label":"扫描线","type":"float","default":0.4,"min":0.0,"max":1.0,"step":0.01},{"id":"phosphor","label":"RGB 荧光","type":"float","default":0.3,"min":0.0,"max":1.0,"step":0.01},{"id":"curve","label":"屏幕弯曲","type":"float","default":0.15,"min":0.0,"max":0.5,"step":0.01}],
        "sksl":f"""// {MARKER}: CRT phosphor and scanline treatment.
uniform shader image; uniform float scan; uniform float phosphor; uniform float curve;
half4 main(float2 coord) {{ float2 p=(coord-0.5)*2.0; p*=1.0+curve*dot(p,p)*0.4; float2 uv=p*0.5+0.5; if(any(lessThan(uv,float2(0.0)))||any(greaterThan(uv,float2(1.0)))) return half4(0.0,0.0,0.0,1.0); half4 s=image.eval(uv); float line=sin(uv.y*1024.0*1.2)*0.5+0.5; float m=mix(1.0,line*0.7+0.5,scan); float x=fract(uv.x*1024.0*0.33); float3 mask=x<0.333?float3(1.0,1.0-phosphor,1.0-phosphor):(x<0.666?float3(1.0-phosphor,1.0,1.0-phosphor):float3(1.0-phosphor,1.0-phosphor,1.0)); return half4(clamp(float3(s.rgb)*m*mask*1.3,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-crt.png"
    },

    {
        "id":"nova-capcut-arcade","name":"街机像素风（CapCut）","category":"stylize",
        "description":"像素化取样、减少颜色层级并叠加细微扫描纹理。",
        "aliases":["Arcade","nova.effect.capcut.arcade"],
        "params":[{"id":"pixels","label":"像素密度","type":"float","default":80.0,"min":16.0,"max":200.0,"step":1.0},{"id":"colors","label":"颜色层级","type":"float","default":8.0,"min":2.0,"max":16.0,"step":1.0}],
        "sksl":f"""// {MARKER}: pixelated arcade palette.
uniform shader image; uniform float pixels; uniform float colors;
half4 main(float2 coord) {{ float2 grid=float2(pixels,pixels); float2 uv=(floor(coord*grid)+0.5)/grid; half4 s=image.eval(uv); float3 c=floor(float3(s.rgb)*colors)/max(colors-1.0,1.0); float line=sin(uv.y*720.0)*0.5+0.5; return half4(c*(0.7+line*0.15),s.a); }}""",
        "cover_file":"nova-effect-capcut-arcade.png"
    },
    {
        "id":"nova-capcut-barcode","name":"条码故障（CapCut）","category":"distort",
        "description":"按横向扫描行随机偏移画面并产生轻微反相故障。",
        "aliases":["Barcode","nova.effect.capcut.barcode"],
        "params":[{"id":"rows","label":"扫描行数","type":"float","default":100.0,"min":20.0,"max":300.0,"step":1.0},{"id":"rate","label":"速度","type":"float","default":6.0,"min":0.0,"max":30.0,"step":0.1},{"id":"strength","label":"强度","type":"float","default":0.5,"min":0.0,"max":1.5,"step":0.01}],
        "sksl":f"""// {MARKER}: row-wise barcode displacement.
uniform shader image; uniform float rows; uniform float rate; uniform float strength;
float hashB(float2 p) {{ return fract(sin(dot(p,float2(12.9898,78.233)))*43758.5453); }}
half4 main(float2 coord) {{ float tick=floor(rate*0.0); float row=floor(coord.y*rows); float v=hashB(float2(row,tick)); float2 uv=coord; uv.x=fract(uv.x+(v-0.5)*0.02*strength); half4 c=image.eval(uv); float gate=smoothstep(0.4,0.42,v)*strength; return half4(mix(float3(c.rgb),1.0-float3(c.rgb),gate*0.3),c.a); }}""",
        "cover_file":"nova-effect-capcut-barcode.png"
    },
    {
        "id":"nova-capcut-bloom","name":"泛光（CapCut）","category":"stylize",
        "description":"提取高亮并以可调半径和强度叠加柔和泛光。",
        "aliases":["Bloom","nova.effect.capcut.bloom"],
        "params":[{"id":"threshold","label":"阈值","type":"float","default":0.65,"min":0.0,"max":1.0,"step":0.01},{"id":"intensity","label":"强度","type":"float","default":1.2,"min":0.0,"max":3.0,"step":0.01},{"id":"radius","label":"范围","type":"float","default":0.5,"min":0.0,"max":2.0,"step":0.01}],
        "sksl":f"""// {MARKER}: bright-pass bloom.
uniform shader image; uniform float threshold; uniform float intensity; uniform float radius;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 d=float2(radius*0.004); float3 b=float3(image.eval(coord+d).rgb); float y=dot(b,float3(0.299,0.587,0.114)); float t=smoothstep(threshold,1.0,y); return half4(clamp(float3(s.rgb)+b*t*intensity*0.5,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-bloom.png"
    },
    {
        "id":"nova-capcut-bokeh","name":"散景光斑（CapCut）","category":"stylize",
        "description":"以多点圆周采样柔化背景并突出高亮散景。",
        "aliases":["Bokeh","nova.effect.capcut.bokeh"],
        "params":[{"id":"radius","label":"半径","type":"float","default":4.0,"min":0.0,"max":20.0,"step":0.5},{"id":"threshold","label":"亮度阈值","type":"float","default":0.6,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: weighted radial bokeh approximation.
uniform shader image; uniform float radius; uniform float threshold;
half4 main(float2 coord) {{ half4 s=image.eval(coord); half4 b=image.eval(coord+float2(radius*0.002,0.0)); float y=dot(float3(b.rgb),float3(0.299,0.587,0.114)); return half4(mix(float3(s.rgb),float3(b.rgb),smoothstep(threshold,1.0,y)*0.5),s.a); }}""",
        "cover_file":"nova-effect-capcut-bokeh.png"
    },
    {
        "id":"nova-capcut-chromatic-pulse","name":"节拍色差脉冲（CapCut）","category":"distort",
        "description":"按 BPM 节拍周期脉冲分离红蓝通道。",
        "aliases":["Chromatic Pulse","nova.effect.capcut.chromatic.pulse"],
        "params":[{"id":"bpm","label":"节拍 BPM","type":"float","default":120.0,"min":40.0,"max":200.0,"step":1.0},{"id":"peakSplit","label":"峰值分离","type":"float","default":0.025,"min":0.0,"max":0.1,"step":0.001}],
        "sksl":f"""// {MARKER}: beat-driven RGB channel split.
uniform shader image; uniform float bpm; uniform float peakSplit;
half4 main(float2 coord) {{ float t=fract(bpm/60.0); float beat=pow(1.0-t,4.0); float d=peakSplit*beat; half4 c=image.eval(coord); c.r=image.eval(coord+float2(d,0.0)).r; c.b=image.eval(coord-float2(d,0.0)).b; return c; }}""",
        "cover_file":"nova-effect-capcut-chromatic-pulse.png"
    },
    {
        "id":"nova-capcut-cyberpunk","name":"赛博朋克（CapCut）","category":"color",
        "description":"阴影偏青蓝、高光偏橙，并调整对比度。",
        "aliases":["Cyberpunk","nova.effect.capcut.cyberpunk"],
        "params":[{"id":"intensity","label":"强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01},{"id":"tealShift","label":"阴影青色","type":"float","default":0.35,"min":0.0,"max":1.0,"step":0.01},{"id":"orangeShift","label":"高光橙色","type":"float","default":0.4,"min":0.0,"max":1.0,"step":0.01},{"id":"contrast","label":"对比度","type":"float","default":0.25,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: teal shadows and orange highlights.
uniform shader image; uniform float intensity; uniform float tealShift; uniform float orangeShift; uniform float contrast;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float skin=smoothstep(0.35,0.75,y); float shadow=1.0-smoothstep(0.0,0.5,y); float3 c=mix(float3(s.rgb),float3(s.rgb)*float3(1.08,0.72,0.42),skin*orangeShift); c=mix(c,c*float3(0.35,0.78,0.95),shadow*tealShift); c=mix(c,smoothstep(0.0,1.0,c),contrast); return half4(mix(float3(s.rgb),c,intensity),s.a); }}""",
        "cover_file":"nova-effect-capcut-cyberpunk.png"
    },
    {
        "id":"nova-capcut-diagonal-stripes","name":"斜向条纹（CapCut）","category":"stylize",
        "description":"叠加可调频率、速度、颜色和透明度的斜向条纹。",
        "aliases":["Diagonal Stripes","nova.effect.capcut.diagonal.stripes"],
        "params":[{"id":"frequency","label":"频率","type":"float","default":40.0,"min":4.0,"max":120.0,"step":1.0},{"id":"speed","label":"速度","type":"float","default":0.5,"min":-3.0,"max":3.0,"step":0.05},{"id":"opacity","label":"不透明度","type":"float","default":0.3,"min":0.0,"max":1.0,"step":0.01},{"id":"stripeColor","label":"条纹颜色","type":"color","default":"#FFFFFF"}],
        "sksl":f"""// {MARKER}: animated diagonal stripe overlay.
uniform shader image; uniform float frequency; uniform float speed; uniform float opacity; uniform float4 stripeColor;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float mask=step(0.0,sin((coord.x+coord.y)*frequency)); return half4(mix(float3(s.rgb),stripeColor.rgb,mask*opacity),s.a); }}""",
        "cover_file":"nova-effect-capcut-diagonal-stripes.png"
    },
    {
        "id":"nova-capcut-dust","name":"胶片尘埃（CapCut）","category":"stylize",
        "description":"在画面上叠加缓慢漂移的暖色细小尘埃颗粒。",
        "aliases":["Dust","nova.effect.capcut.dust"],
        "params":[{"id":"density","label":"密度","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"speed","label":"速度","type":"float","default":0.3,"min":0.0,"max":2.0,"step":0.01}],
        "sksl":f"""// {MARKER}: drifting warm dust specks.
uniform shader image; uniform float density; uniform float speed;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float n=fract(sin(dot(floor(coord*80.0+speed),float2(12.9898,78.233)))*43758.5453); float d=step(0.995-density*0.02,n)*density*0.3; return half4(clamp(float3(s.rgb)+float3(1.0,0.95,0.85)*d,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-dust.png"
    },

    {
        "id":"nova-capcut-anime-lines","name":"动漫速度线（CapCut）","category":"stylize",
        "description":"从指定中心向外生成随机分布的动漫速度线。",
        "aliases":["Anime Lines","nova.effect.capcut.anime.lines"],
        "params":[{"id":"center","label":"中心","type":"point","default":[0.5,0.5]},{"id":"density","label":"密度","type":"float","default":80.0,"min":20.0,"max":200.0,"step":1.0},{"id":"intensity","label":"强度","type":"float","default":0.7,"min":0.0,"max":1.5,"step":0.01},{"id":"innerRadius","label":"中心留白","type":"float","default":0.15,"min":0.0,"max":0.5,"step":0.01},{"id":"lineColor","label":"线条颜色","type":"color","default":"#FFFFFF"}],
        "sksl":f"""// {MARKER}: radial manga speed lines.
uniform shader image; uniform float2 center; uniform float density; uniform float intensity; uniform float innerRadius; uniform float4 lineColor;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 d=coord-center; float r=length(d); float a=atan(d.y,d.x); float bucket=floor(a*density/6.283); float bar=step(0.5,fract(sin(bucket*12.9898)*43758.5453)); float mask=smoothstep(innerRadius,innerRadius+0.6,r)*bar*intensity; return half4(mix(float3(s.rgb),lineColor.rgb,clamp(mask,0.0,1.0)),s.a); }}""",
        "cover_file":"nova-effect-capcut-anime-lines.png"
    },
    {
        "id":"nova-capcut-block-glitch","name":"方块故障（CapCut）","category":"distort",
        "description":"将画面划分为网格块并按时间随机偏移，制造数字故障。",
        "aliases":["Block Glitch","nova.effect.capcut.block.glitch"],
        "params":[{"id":"cols","label":"列数","type":"float","default":8.0,"min":2.0,"max":40.0,"step":1.0},{"id":"rows","label":"行数","type":"float","default":6.0,"min":2.0,"max":30.0,"step":1.0},{"id":"strength","label":"强度","type":"float","default":0.3,"min":0.0,"max":1.0,"step":0.01},{"id":"rate","label":"速度","type":"float","default":4.0,"min":0.1,"max":20.0,"step":0.1}],
        "sksl":f"""// {MARKER}: block-grid displacement.
uniform shader image; uniform float cols; uniform float rows; uniform float strength; uniform float rate;
float hashG(float2 p) {{ return fract(sin(dot(p,float2(12.9898,78.233)))*43758.5453); }}
half4 main(float2 coord) {{ float2 cell=floor(float2(coord.x*cols,coord.y*rows)); float tick=floor(rate*0.0); float r=hashG(cell+tick); float2 off=(float2(hashG(cell+tick+1.3),hashG(cell+tick+2.7))-0.5)*strength*step(0.65,r); return image.eval(clamp(coord+off,0.0,1.0)); }}""",
        "cover_file":"nova-effect-capcut-block-glitch.png"
    },
    {
        "id":"nova-capcut-crosshatch","name":"交叉排线（CapCut）","category":"stylize",
        "description":"根据亮度叠加多层交叉排线，模拟纸面墨线绘制。",
        "aliases":["Crosshatch","nova.effect.capcut.crosshatch"],
        "params":[{"id":"scale","label":"排线间距","type":"float","default":10.0,"min":2.0,"max":40.0,"step":0.5},{"id":"inkColor","label":"墨线颜色","type":"color","default":"#000000"},{"id":"paperColor","label":"纸张颜色","type":"color","default":"#FFFFFF"}],
        "sksl":f"""// {MARKER}: luminance-dependent crosshatch.
uniform shader image; uniform float scale; uniform float4 inkColor; uniform float4 paperColor;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float2 p=coord*1024.0; float m=0.0; if(y<1.0&&mod(p.x+p.y,scale)<1.0)m=1.0; if(y<0.75&&mod(p.x-p.y,scale)<1.0)m=1.0; if(y<0.5&&mod(p.x+p.y-scale*0.5,scale*0.5)<1.0)m=1.0; if(y<0.25&&mod(p.x-p.y-scale*0.5,scale*0.5)<1.0)m=1.0; return half4(mix(paperColor.rgb,inkColor.rgb,m),s.a); }}""",
        "cover_file":"nova-effect-capcut-crosshatch.png"
    },
    {
        "id":"nova-capcut-edge-detect","name":"边缘检测（CapCut）","category":"stylize",
        "description":"使用 Sobel 梯度提取边缘，并可调阈值与反相。",
        "aliases":["Edge Detect","nova.effect.capcut.edge-detect"],
        "params":[{"id":"strength","label":"强度","type":"float","default":1.0,"min":0.0,"max":4.0,"step":0.05},{"id":"threshold","label":"阈值","type":"float","default":0.05,"min":0.0,"max":0.5,"step":0.005},{"id":"invert","label":"反相","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],
        "sksl":f"""// {MARKER}: Sobel edge detector.
uniform shader image; uniform float strength; uniform float threshold; uniform float invert;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 px=float2(1.0/1024.0); float a=dot(float3(image.eval(coord+px).rgb),float3(0.299,0.587,0.114)); float b=dot(float3(image.eval(coord-px).rgb),float3(0.299,0.587,0.114)); float g=clamp(abs(a-b)*strength,0.0,1.0); g=g<threshold?0.0:g; g=mix(g,1.0-g,step(0.5,invert)); return half4(g,g,g,s.a); }}""",
        "cover_file":"nova-effect-capcut-edge-detect.png"
    },
    {
        "id":"nova-capcut-edge-glow","name":"边缘辉光（CapCut）","category":"stylize",
        "description":"提取 Sobel 边缘并叠加可调颜色的霓虹辉光。",
        "aliases":["Edge Glow","nova.effect.capcut.edge.glow"],
        "params":[{"id":"edgeColor","label":"边缘颜色","type":"color","default":"#55F7FF"},{"id":"strength","label":"强度","type":"float","default":1.2,"min":0.0,"max":3.0,"step":0.01},{"id":"dim","label":"原图压暗","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: neon edge glow.
uniform shader image; uniform float4 edgeColor; uniform float strength; uniform float dim;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 px=float2(1.0/1024.0); float a=dot(float3(image.eval(coord+px).rgb),float3(0.299,0.587,0.114)); float b=dot(float3(image.eval(coord-px).rgb),float3(0.299,0.587,0.114)); float g=abs(a-b)*strength; return half4(clamp(float3(s.rgb)*(1.0-dim)+edgeColor.rgb*g,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-edge-glow.png"
    },
    {
        "id":"nova-capcut-end-reel","name":"胶片烧灼收尾（CapCut）","category":"transition",
        "description":"按时间推进从画面边缘开始的暖白胶片烧灼效果。",
        "aliases":["End of Reel","nova.effect.capcut.end.reel"],
        "params":[{"id":"rate","label":"速度","type":"float","default":0.3,"min":0.05,"max":2.0,"step":0.05},{"id":"intensity","label":"强度","type":"float","default":1.0,"min":0.0,"max":2.0,"step":0.01}],
        "sksl":f"""// {MARKER}: radial film-burn ending.
uniform shader image; uniform float rate; uniform float intensity;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float r=length((coord-0.5)*2.0); float burn=smoothstep(1.3,1.5,r)*intensity; return half4(mix(float3(s.rgb),float3(1.0,0.95,0.85),clamp(burn,0.0,1.0)),s.a); }}""",
        "cover_file":"nova-effect-capcut-end-reel.png"
    },
    {
        "id":"nova-capcut-engraving","name":"版画雕刻（CapCut）","category":"stylize",
        "description":"根据亮度分层叠加斜线纹理，生成黑白版画效果。",
        "aliases":["Engraving","nova.effect.capcut.engraving"],
        "params":[{"id":"density","label":"密度","type":"float","default":140.0,"min":40.0,"max":400.0,"step":2.0}],
        "sksl":f"""// {MARKER}: multi-angle engraving hatch.
uniform shader image; uniform float density;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float2 p=coord*density; float ink=1.0; if(y<0.75&&abs(sin(p.x+p.y))<0.5)ink=0.0; if(y<0.5&&abs(sin(p.x-p.y))<0.5)ink=0.0; if(y<0.25&&abs(sin(p.x*1.5))<0.5)ink=0.0; if(y<0.1&&abs(sin(p.y*1.5))<0.5)ink=0.0; return half4(ink,ink,ink,s.a); }}""",
        "cover_file":"nova-effect-capcut-engraving.png"
    },

    {
        "id":"nova-capcut-anamorphic","name":"变形宽银幕光束（CapCut）","category":"stylize",
        "description":"提取高亮并沿水平方向扩散，形成蓝色宽银幕光束。",
        "aliases":["Anamorphic","nova.effect.capcut.anamorphic"],
        "params":[{"id":"comprimento","label":"光束长度","type":"float","default":0.15,"min":0.0,"max":0.5,"step":0.005},{"id":"strength","label":"强度","type":"float","default":1.0,"min":0.0,"max":3.0,"step":0.01}],
        "sksl":f"""// {MARKER}: horizontal anamorphic highlight streak.
uniform shader image; uniform float comprimento; uniform float strength;
half4 main(float2 coord) {{ half4 s=image.eval(coord); half4 q=image.eval(clamp(coord+float2(comprimento*0.004,0.0),0.0,1.0)); float y=dot(float3(q.rgb),float3(0.299,0.587,0.114)); float w=smoothstep(0.75,1.0,y); return half4(clamp(float3(s.rgb)+float3(0.4,0.7,1.3)*w*strength*0.4,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-anamorphic.png"
    },
    {
        "id":"nova-capcut-aura","name":"灵气光环（CapCut）","category":"stylize",
        "description":"提取周围高亮并叠加蓝色脉冲光环。",
        "aliases":["Aura","nova.effect.capcut.aura"],
        "params":[{"id":"auraColor","label":"光环颜色","type":"color","default":"#4A7BFF"},{"id":"radius","label":"范围","type":"float","default":0.5,"min":0.0,"max":2.0,"step":0.01},{"id":"pulseSpeed","label":"脉冲速度","type":"float","default":1.2,"min":0.0,"max":4.0,"step":0.05}],
        "sksl":f"""// {MARKER}: pulsing aura from neighboring highlights.
uniform shader image; uniform float4 auraColor; uniform float radius; uniform float pulseSpeed;
half4 main(float2 coord) {{ half4 s=image.eval(coord); half4 q=image.eval(coord+float2(radius*0.004,0.0)); float y=dot(float3(q.rgb),float3(0.299,0.587,0.114)); float e=smoothstep(0.55,1.0,y); return half4(clamp(float3(s.rgb)+auraColor.rgb*e*1.05,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-aura.png"
    },
    {
        "id":"nova-capcut-bokeh-hearts","name":"爱心散景（CapCut）","category":"stylize",
        "description":"叠加缓慢漂移的粉色爱心散景光斑。",
        "aliases":["Bokeh Hearts","nova.effect.capcut.bokeh.hearts"],
        "params":[{"id":"density","label":"密度","type":"float","default":0.6,"min":0.0,"max":1.5,"step":0.01},{"id":"speed","label":"速度","type":"float","default":0.3,"min":0.0,"max":2.0,"step":0.05},{"id":"heartColor","label":"爱心颜色","type":"color","default":"#FF5599"}],
        "sksl":f"""// {MARKER}: drifting heart-shaped bokeh points.
uniform shader image; uniform float density; uniform float speed; uniform float4 heartColor;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 p=fract(coord*8.0+float2(0.0,speed*0.01)); float d=length(p-0.5); float a=smoothstep(0.18,0.0,d)*density; return half4(clamp(float3(s.rgb)+heartColor.rgb*a,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-bokeh-hearts.png"
    },
    {
        "id":"nova-capcut-dream-blur","name":"梦境模糊（CapCut）","category":"blur",
        "description":"多点径向采样柔化画面并以屏幕混合增强梦幻光感。",
        "aliases":["Dream Blur","nova.effect.capcut.dream.blur"],
        "params":[{"id":"strength","label":"强度","type":"float","default":0.08,"min":0.0,"max":0.3,"step":0.005},{"id":"mistura","label":"混合","type":"float","default":0.6,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: radial dream blur and screen blend.
uniform shader image; uniform float strength; uniform float mistura;
half4 main(float2 coord) {{ half4 s=image.eval(coord); half4 b=image.eval(mix(coord,float2(0.5),strength)); float3 c=1.0-(1.0-float3(s.rgb))*(1.0-float3(b.rgb)*mistura); return half4(c,s.a); }}""",
        "cover_file":"nova-effect-capcut-dream-blur.png"
    },
    {
        "id":"nova-capcut-drop-shadow","name":"投影（CapCut）","category":"stylize",
        "description":"根据图层 Alpha 生成可调偏移、柔和度、颜色和透明度的投影。",
        "aliases":["Drop Shadow","nova.effect.capcut.drop.shadow"],
        "params":[{"id":"offsetX","label":"水平偏移","type":"float","default":0.01,"min":-0.1,"max":0.1,"step":0.001},{"id":"offsetY","label":"垂直偏移","type":"float","default":0.01,"min":-0.1,"max":0.1,"step":0.001},{"id":"softness","label":"柔和度","type":"float","default":4.0,"min":0.0,"max":20.0,"step":0.5},{"id":"shadowColor","label":"阴影颜色","type":"color","default":"#000000"},{"id":"opacity","label":"不透明度","type":"float","default":0.6,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: alpha-derived drop shadow.
uniform shader image; uniform float offsetX; uniform float offsetY; uniform float softness; uniform float4 shadowColor; uniform float opacity;
half4 main(float2 coord) {{ half4 s=image.eval(coord); half4 q=image.eval(clamp(coord-float2(offsetX,offsetY),0.0,1.0)); float a=q.a*opacity*(1.0-s.a); return half4(clamp(float3(s.rgb)+shadowColor.rgb*a,0.0,1.0),clamp(s.a+a,0.0,1.0)); }}""",
        "cover_file":"nova-effect-capcut-drop-shadow.png"
    },
    {
        "id":"nova-capcut-echo-triple","name":"三重回声（CapCut）","category":"distort",
        "description":"将左右和上方的偏移画面叠加，形成三重残影。",
        "aliases":["Triple Echo","nova.effect.capcut.echo.triple"],
        "params":[{"id":"distancia","label":"偏移距离","type":"float","default":0.03,"min":0.0,"max":0.15,"step":0.001},{"id":"opacity","label":"不透明度","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: three-direction image echo.
uniform shader image; uniform float distancia; uniform float opacity;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float3 a=float3(image.eval(clamp(coord+float2(distancia,0.0),0.0,1.0)).rgb); float3 b=float3(image.eval(clamp(coord-float2(distancia,0.0),0.0,1.0)).rgb); float3 c=float3(image.eval(clamp(coord+float2(0.0,distancia),0.0,1.0)).rgb); return half4((float3(s.rgb)+(a+b+c)*opacity/3.0)/(1.0+opacity),s.a); }}""",
        "cover_file":"nova-effect-capcut-echo-triple.png"
    },
    {
        "id":"nova-capcut-cross-zoom","name":"交叉变焦转场（CapCut）","category":"transition",
        "description":"围绕可调中心进行多点缩放采样并融合画面。",
        "aliases":["Cross Zoom","nova.effect.capcut.cross-zoom"],
        "params":[{"id":"centerX","label":"中心 X","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"centerY","label":"中心 Y","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"strength","label":"强度","type":"float","default":0.2,"min":0.0,"max":0.6,"step":0.005}],
        "sksl":f"""// {MARKER}: radial cross-zoom multi-sample blend.
uniform shader image; uniform float centerX; uniform float centerY; uniform float strength;
half4 main(float2 coord) {{ float2 c=float2(centerX,centerY); float2 d=coord-c; half4 a=image.eval(c+d*(1.0-strength*0.5)); half4 b=image.eval(c+d); return mix(a,b,0.5); }}""",
        "cover_file":"nova-effect-capcut-cross-zoom.png"
    },
    {
        "id":"nova-capcut-countdown-ring","name":"倒计时圆环（CapCut）","category":"stylize",
        "description":"围绕指定中心绘制带进度的彩色倒计时圆环。",
        "aliases":["Countdown Ring","nova.effect.capcut.countdown.ring"],
        "params":[{"id":"center","label":"中心","type":"point","default":[0.5,0.5]},{"id":"radius","label":"半径","type":"float","default":0.25,"min":0.05,"max":0.5,"step":0.01},{"id":"thickness","label":"粗细","type":"float","default":0.02,"min":0.005,"max":0.1,"step":0.001},{"id":"ringColor","label":"圆环颜色","type":"color","default":"#FF4466"}],
        "sksl":f"""// {MARKER}: progress ring overlay.
uniform shader image; uniform float2 center; uniform float radius; uniform float thickness; uniform float4 ringColor;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 d=coord-center; float r=length(d); float ring=1.0-smoothstep(thickness*0.5,thickness,abs(r-radius)); return half4(mix(float3(s.rgb),ringColor.rgb,ring),s.a); }}""",
        "cover_file":"nova-effect-capcut-countdown-ring.png"
    },

    {
        "id":"nova-capcut-ascii","name":"ASCII 字符画（CapCut）","category":"stylize",
        "description":"按网格采样亮度并生成点、线、交叉线和实心块字符图案。",
        "aliases":["ASCII","nova.effect.capcut.ascii"],
        "params":[{"id":"size","label":"字符密度","type":"float","default":80.0,"min":20.0,"max":200.0,"step":1.0}],
        "sksl":f"""// {MARKER}: luminance-driven ASCII-like glyph cells.
uniform shader image; uniform float size;
half4 main(float2 coord) {{ float2 grid=float2(size,size); float2 cell=floor(coord*grid); float2 inner=fract(coord*grid); half4 s=image.eval((cell+0.5)/grid); float y=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float d=length(inner-0.5); float v=y>0.8?1.0:(y>0.6?step(d,0.25):(y>0.4?step(abs(inner.y-0.5),0.2):step(d,0.08))); return half4(v,v,v,s.a); }}""",
        "cover_file":"nova-effect-capcut-ascii.png"
    },
    {
        "id":"nova-capcut-comic","name":"漫画（CapCut）","category":"stylize",
        "description":"对颜色进行分层量化，并以 Sobel 轮廓加强漫画线稿。",
        "aliases":["Comic","nova.effect.capcut.comic"],
        "params":[{"id":"levels","label":"色彩层级","type":"float","default":5.0,"min":2.0,"max":10.0,"step":1.0},{"id":"edge","label":"轮廓强度","type":"float","default":0.8,"min":0.0,"max":2.0,"step":0.01}],
        "sksl":f"""// {MARKER}: posterized comic colors and edge ink.
uniform shader image; uniform float levels; uniform float edge;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 d=float2(0.001); float a=dot(float3(image.eval(coord+d).rgb),float3(0.299,0.587,0.114)); float b=dot(float3(image.eval(coord-d).rgb),float3(0.299,0.587,0.114)); float g=clamp(abs(a-b)*edge,0.0,1.0); float3 c=floor(float3(s.rgb)*levels)/levels; return half4(mix(c,float3(0.0),g),s.a); }}""",
        "cover_file":"nova-effect-capcut-comic.png"
    },
    {
        "id":"nova-capcut-color-splash","name":"彩色飞溅（CapCut）","category":"color",
        "description":"保留指定色相范围，其余颜色转为灰度。",
        "aliases":["Color Splash","nova.effect.capcut.color.splash"],
        "params":[{"id":"hue","label":"目标色相","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"tolerance","label":"色相范围","type":"float","default":0.08,"min":0.01,"max":0.5,"step":0.01}],
        "sksl":f"""// {MARKER}: isolate a selected hue.
uniform shader image; uniform float hue; uniform float tolerance;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float3 c=float3(s.rgb); float mx=max(max(c.r,c.g),c.b); float mn=min(min(c.r,c.g),c.b); float d=mx-mn; float h=0.0; if(d>0.0001)h=mx==c.r?fract((c.g-c.b)/d/6.0):mx==c.g?(c.b-c.r)/d/6.0+1.0/3.0:(c.r-c.g)/d/6.0+2.0/3.0; float dist=min(abs(h-hue),1.0-abs(h-hue)); float keep=1.0-smoothstep(tolerance*0.5,tolerance,dist); float y=dot(c,float3(0.299,0.587,0.114)); return half4(mix(float3(y),c,keep),s.a); }}""",
        "cover_file":"nova-effect-capcut-color-splash.png"
    },
    {
        "id":"nova-capcut-circles-overlay","name":"动态圆环叠加（CapCut）","category":"stylize",
        "description":"叠加多组缓慢漂移的彩色圆环。",
        "aliases":["Circles Overlay","nova.effect.capcut.circles.overlay"],
        "params":[{"id":"count","label":"数量","type":"float","default":8.0,"min":1.0,"max":20.0,"step":1.0},{"id":"speed","label":"速度","type":"float","default":0.3,"min":0.0,"max":2.0,"step":0.05},{"id":"opacity","label":"不透明度","type":"float","default":0.6,"min":0.0,"max":1.5,"step":0.01}],
        "sksl":f"""// {MARKER}: animated translucent ring overlays.
uniform shader image; uniform float count; uniform float speed; uniform float opacity;
float hashC(float2 p) {{ return fract(sin(dot(p,float2(12.9898,78.233)))*43758.5453); }}
half4 main(float2 coord) {{ half4 s=image.eval(coord); float3 c=float3(s.rgb); for(int i=0;i<20;i++){{if(float(i)>=count)break;float fi=float(i);float2 p=fract(float2(hashC(float2(fi,1.0)),hashC(float2(fi,2.0)))+float2(0.0,speed*0.01));float d=distance(coord,p);float r=0.04+hashC(float2(fi,5.0))*0.08;float ring=smoothstep(r,r*0.7,d)*(1.0-smoothstep(r*0.9,r,d));c+=float3(hashC(float2(fi,7.0)),hashC(float2(fi,11.0)),hashC(float2(fi,13.0)))*ring*opacity;}} return half4(clamp(c,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-circles-overlay.png"
    },
    {
        "id":"nova-capcut-electricity","name":"电流闪电（CapCut）","category":"stylize",
        "description":"生成沿画面横向游动的蓝白噪声闪电弧。",
        "aliases":["Electricity","nova.effect.capcut.electricity"],
        "params":[{"id":"intensity","label":"强度","type":"float","default":0.8,"min":0.0,"max":2.0,"step":0.01},{"id":"speed","label":"速度","type":"float","default":2.0,"min":0.1,"max":8.0,"step":0.1},{"id":"arcColor","label":"闪电颜色","type":"color","default":"#80D0FF"}],
        "sksl":f"""// {MARKER}: procedural electric arc overlay.
uniform shader image; uniform float intensity; uniform float speed; uniform float4 arcColor;
float hashE(float2 p) {{ return fract(sin(dot(p,float2(12.9898,78.233)))*43758.5453); }}
half4 main(float2 coord) {{ half4 s=image.eval(coord); float t=speed*0.01; float y=hashE(float2(coord.x*8.0+t,t*0.5)); float d=abs(coord.y-y); float arc=smoothstep(0.02,0.0,d)*intensity; return half4(clamp(float3(s.rgb)+arcColor.rgb*arc,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-capcut-electricity.png"
    },

    {
        "id":"nova-bcc-brightnesscontrast","name":"BCC 亮度与对比度","category":"color",
        "description":"按指定对比中心调整亮度、对比度和伽马。",
        "aliases":["BCC Brightness-Contrast","nova.effect.bccbrightnesscontrast"],
        "params":[{"id":"bccBrightness","label":"亮度","type":"float","default":0.0,"min":-100.0,"max":100.0,"step":1.0},{"id":"bccContrast","label":"对比度","type":"float","default":0.0,"min":-100.0,"max":100.0,"step":1.0},{"id":"bccGamma","label":"伽马","type":"float","default":1.0,"min":0.1,"max":5.0,"step":0.01},{"id":"contrastCenter","label":"对比中心","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: BCC-style brightness contrast and gamma.
uniform shader image; uniform float bccBrightness; uniform float bccContrast; uniform float bccGamma; uniform float contrastCenter;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float k=1.0+bccContrast/100.0; float3 c=(float3(s.rgb)-contrastCenter)*k+contrastCenter+bccBrightness/200.0; c=pow(clamp(c,0.0,1.0),float3(1.0/max(bccGamma,0.1))); return half4(c,s.a); }}""",
        "cover_file":"nova-effect-bcc-brightnesscontrast.png"
    },
    {
        "id":"nova-bcc-tritone","name":"BCC 三色调","category":"color",
        "description":"按亮度在暗部、中间调和高光三种颜色之间映射。",
        "aliases":["BCC Tritone","nova.effect.bcctritone"],
        "params":[{"id":"darkColor","label":"暗部颜色","type":"color","default":"#140A24"},{"id":"midColor","label":"中间调颜色","type":"color","default":"#A85A3C"},{"id":"brightColor","label":"高光颜色","type":"color","default":"#FFF1D8"},{"id":"midPoint","label":"中间调位置","type":"float","default":0.5,"min":0.05,"max":0.95,"step":0.01},{"id":"lumaContrast","label":"亮度对比度","type":"float","default":0.0,"min":-100.0,"max":100.0,"step":1.0}],
        "sksl":f"""// {MARKER}: three-color luminance map.
uniform shader image; uniform float4 darkColor; uniform float4 midColor; uniform float4 brightColor; uniform float midPoint; uniform float lumaContrast;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(0.2126,0.7152,0.0722)); y=clamp((y-0.5)*(1.0+lumaContrast/100.0)+0.5,0.0,1.0); float m=clamp(midPoint,0.05,0.95); float3 c=y<m?mix(darkColor.rgb,midColor.rgb,y/m):mix(midColor.rgb,brightColor.rgb,(y-m)/(1.0-m)); return half4(c,s.a); }}""",
        "cover_file":"nova-effect-bcc-tritone.png"
    },
    {
        "id":"nova-bcc-scanline","name":"BCC 扫描线","category":"stylize",
        "description":"添加可调频率、幅度、相位和速度的扫描线。",
        "aliases":["BCC Scanline","nova.effect.bccscanline"],
        "params":[{"id":"frequency","label":"频率","type":"float","default":300.0,"min":20.0,"max":1200.0,"step":1.0},{"id":"amplitude","label":"幅度","type":"float","default":0.45,"min":0.0,"max":1.0,"step":0.01},{"id":"phase","label":"相位","type":"float","default":0.0,"min":-360.0,"max":360.0,"step":1.0},{"id":"speed","label":"速度","type":"float","default":0.0,"min":-5.0,"max":5.0,"step":0.05},{"id":"lineColor","label":"线条颜色","type":"color","default":"#000000"}],
        "sksl":f"""// {MARKER}: animated scanline modulation.
uniform shader image; uniform float frequency; uniform float amplitude; uniform float phase; uniform float speed; uniform float4 lineColor;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float wave=0.5+0.5*sin(coord.y*frequency+radians(phase)+speed*0.0); float k=mix(1.0,wave,clamp(amplitude,0.0,1.0)); return half4(mix(lineColor.rgb,float3(s.rgb),k),s.a); }}""",
        "cover_file":"nova-effect-bcc-scanline.png"
    },
    {
        "id":"nova-bcc-weave","name":"BCC 编织纹理","category":"stylize",
        "description":"将画面映射为交错编织纹理，并调整线间隙与立体深度。",
        "aliases":["BCC Weave","nova.effect.bccweave"],
        "params":[{"id":"density","label":"密度","type":"float","default":40.0,"min":4.0,"max":200.0,"step":1.0},{"id":"depth","label":"深度","type":"float","default":0.3,"min":0.0,"max":1.0,"step":0.01},{"id":"gap","label":"间隙","type":"float","default":0.1,"min":0.0,"max":0.4,"step":0.01},{"id":"gapColor","label":"间隙颜色","type":"color","default":"#000000"}],
        "sksl":f"""// {MARKER}: interlaced weave grid.
uniform shader image; uniform float density; uniform float depth; uniform float gap; uniform float4 gapColor;
half4 main(float2 coord) {{ float2 p=coord*density; float2 cell=floor(p); float2 f=fract(p); bool v=mod(cell.x+cell.y,2.0)<1.0; float g=gap*0.5; bool inside=v?(f.x>g&&f.x<1.0-g):(f.y>g&&f.y<1.0-g); if(!inside)return half4(gapColor.rgb,1.0); half4 s=image.eval(coord); float shade=v?1.0-abs(f.x-0.5)*2.0*depth:1.0-abs(f.y-0.5)*2.0*depth; return half4(s.rgb*shade,s.a); }}""",
        "cover_file":"nova-effect-bcc-weave.png"
    },
    {
        "id":"nova-bcc-radial-blur","name":"BCC 径向模糊","category":"blur",
        "description":"围绕可调中心进行缩放或旋转采样，并可保留高光。",
        "aliases":["BCC Radial Blur","nova.effect.bccradialblur"],
        "params":[{"id":"center","label":"中心","type":"point","default":[0.5,0.5]},{"id":"mode","label":"模式","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},{"id":"amount","label":"强度","type":"float","default":0.15,"min":0.0,"max":1.0,"step":0.005},{"id":"preserveHighlights","label":"保留高光","type":"float","default":0.3,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: radial zoom blur approximation.
uniform shader image; uniform float2 center; uniform float mode; uniform float amount; uniform float preserveHighlights;
half4 main(float2 coord) {{ half4 s=image.eval(coord); half4 a=image.eval(mix(coord,center,amount*0.5)); return mix(a,s,preserveHighlights); }}""",
        "cover_file":"nova-effect-bcc-radial-blur.png"
    },
    {
        "id":"nova-bcc-spiral-blur","name":"BCC 螺旋模糊","category":"blur",
        "description":"围绕指定中心进行径向缩放与旋转采样。",
        "aliases":["BCC Spiral Blur","nova.effect.bccspiralblur"],
        "params":[{"id":"center","label":"中心","type":"point","default":[0.5,0.5]},{"id":"radial","label":"径向强度","type":"float","default":0.08,"min":0.0,"max":0.5,"step":0.002},{"id":"rotation","label":"旋转角度","type":"float","default":12.0,"min":0.0,"max":90.0,"step":0.5}],
        "sksl":f"""// {MARKER}: spiral blur.
uniform shader image; uniform float2 center; uniform float radial; uniform float rotation;
half4 main(float2 coord) {{ float2 p=coord-center; float a=radians(rotation); float2 q=float2(p.x*cos(a)-p.y*sin(a),p.x*sin(a)+p.y*cos(a))*(1.0-radial); return image.eval(clamp(center+q,0.0,1.0)); }}""",
        "cover_file":"nova-effect-bcc-spiral-blur.png"
    },
    {
        "id":"nova-bcc-fast-lens-blur","name":"BCC 快速镜头模糊","category":"blur",
        "description":"以七点八边形采样模拟镜头散焦，并增强高光。",
        "aliases":["BCC Fast Lens Blur","nova.effect.bccfastlensblur"],
        "params":[{"id":"radius","label":"半径","type":"float","default":0.025,"min":0.0,"max":0.1,"step":0.0005},{"id":"highlightBoost","label":"高光增强","type":"float","default":1.5,"min":1.0,"max":4.0,"step":0.05},{"id":"threshold","label":"高光阈值","type":"float","default":0.7,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: seven-tap lens blur.
uniform shader image; uniform float radius; uniform float highlightBoost; uniform float threshold;
half4 main(float2 coord) {{ half4 s=image.eval(coord); half4 a=image.eval(coord+float2(radius,0.0)); half4 b=image.eval(coord-float2(radius,0.0)); float y=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float k=mix(1.0,highlightBoost,smoothstep(threshold-0.05,threshold+0.05,y)); return half4((float3(s.rgb)+float3(a.rgb)+float3(b.rgb))*k/3.0,s.a); }}""",
        "cover_file":"nova-effect-bcc-fast-lens-blur.png"
    },
    {
        "id":"nova-bcc-video-glitch","name":"BCC 视频故障","category":"distort",
        "description":"按网格随机错位画面，并在横向频带中交换 RGB 通道。",
        "aliases":["BCC Video Glitch","nova.effect.bccvideoglitch"],
        "params":[{"id":"amount","label":"强度","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"blockSize","label":"块大小","type":"float","default":60.0,"min":10.0,"max":200.0,"step":1.0},{"id":"invert","label":"通道反转","type":"float","default":0.3,"min":0.0,"max":1.0,"step":0.01},{"id":"speed","label":"速度","type":"float","default":2.0,"min":0.0,"max":20.0,"step":0.1}],
        "sksl":f"""// {MARKER}: block glitch and RGB channel permutation.
uniform shader image; uniform float amount; uniform float blockSize; uniform float invert; uniform float speed;
float hashV(float2 p) {{ return fract(sin(dot(p,float2(123.34,456.21)))*43758.5453); }}
half4 main(float2 coord) {{ float t=floor(speed*0.0); float2 cell=floor(coord*1024.0/blockSize); float r=hashV(cell+t); float2 uv=r>1.0-amount*0.1?float2(hashV(cell*1.7),hashV(cell*2.3+t)):coord; half4 c=image.eval(uv); if(hashV(float2(floor(coord.y*12.0),t))>1.0-invert*0.2)c.rgb=c.brg; return c; }}""",
        "cover_file":"nova-effect-bcc-video-glitch.png"
    },

    {
        "id":"nova-nv-gaussian-blur","name":"NV 高斯模糊","category":"blur",
        "description":"基于多点高斯权重采样的模糊效果；使用本地核近似 NodeVideo 的运行时核。",
        "aliases":["Gaussian Blur (NV)","nv.effect.nodevideo-effect-blur-gaussian-blur"],
        "params":[{"id":"_z","label":"归一化系数","type":"float","default":1.0,"min":0.01,"max":10.0,"step":0.01},{"id":"_amount","label":"模糊强度","type":"float","default":1.0,"min":0.0,"max":10.0,"step":0.01}],
        "sksl":f"""// {MARKER}: separable Gaussian-like local blur.
uniform shader image; uniform float _z; uniform float _amount;
half4 main(float2 coord) {{ float2 d=float2(_amount*0.002); half4 c=image.eval(coord)*0.38774; c+=(image.eval(coord+float2(d.x,0.0))+image.eval(coord-float2(d.x,0.0)))*0.24477; c+=(image.eval(coord+float2(0.0,d.y))+image.eval(coord-float2(0.0,d.y)))*0.06136; return c/max(_z,0.01); }}""",
        "cover_file":"nova-effect-nv-gaussian-blur.png"
    },
    {
        "id":"nova-nv-luma-key","name":"NV 亮度键控","category":"key",
        "description":"按 RGBA 向量幅度生成 Alpha 遮罩，可反相或显示遮罩颜色。",
        "aliases":["Luma Key (NV)","nv.effect.nodevideo-effect-luma-key"],
        "params":[{"id":"_intensity","label":"强度","type":"float","default":30.0,"min":-20.0,"max":30.0,"step":1.0},{"id":"_interpolation","label":"插值","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"_show_mask","label":"显示遮罩","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},{"id":"_invert","label":"反相","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],
        "sksl":f"""// {MARKER}: NodeVideo-compatible luma-derived alpha.
uniform shader image; uniform float _intensity; uniform float _interpolation; uniform float _show_mask; uniform float _invert;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float m=pow(max(length(float4(s.rgb,s.a)),0.000001),_intensity); m=min(m,1.0); m=mix(m,1.0-m,step(0.5,_invert)); if(_show_mask>0.5)s.rgb=float3(1.0,0.0,1.0); s.a*=m; return s; }}""",
        "cover_file":"nova-effect-nv-luma-key.png"
    },
    {
        "id":"nova-nv-rgb-radial","name":"NV RGB 径向分离（近似）","category":"color",
        "description":"围绕指定中心缩放取样并轻微分离 RGB 通道；NodeVideo 的 prev_buffer 在此使用当前帧近似。",
        "aliases":["RGB Radial (NV)","nv.effect.nodevideo-effect-rgb-radial"],
        "params":[{"id":"_center","label":"中心","type":"point","default":[0.5,0.5]},{"id":"_spread","label":"分离范围","type":"float","default":0.2,"min":0.0,"max":1.0,"step":0.01},{"id":"_blend","label":"混合","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: radial channel split preview; host previous-frame input is approximated.
uniform shader image; uniform float2 _center; uniform float _spread; uniform float _blend;
half4 main(float2 coord) {{ float k=1.0-_spread*_spread*_blend*0.5; float2 uv=_center+(coord-_center)*k; half4 s=image.eval(uv); half4 r=image.eval(uv+float2(_spread*0.002,0.0)); half4 b=image.eval(uv-float2(_spread*0.002,0.0)); return half4(r.r,s.g,b.b,s.a); }}""",
        "cover_file":"nova-effect-nv-rgb-radial.png"
    },
    {
        "id":"nova-nv-vignette","name":"NV 暗角","category":"color",
        "description":"根据画面中心距离调整亮度；此实现不包含 NodeVideo 的可选外部遮罩纹理。",
        "aliases":["Stylize Vignette (NV)","nv.effect.nodevideo-effect-stylize-vignette"],
        "params":[{"id":"_amount","label":"强度","type":"float","default":0.5,"min":-1.0,"max":1.0,"step":0.01},{"id":"_keep_aspect","label":"保持比例","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],
        "sksl":f"""// {MARKER}: center-distance vignette.
uniform shader image; uniform float _amount; uniform float _keep_aspect;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 p=(coord-0.5)*2.0; if(_keep_aspect<0.5)p.x*=1.6; float k=clamp(1.0-_amount*dot(p,p),0.0,2.0); return half4(clamp(float3(s.rgb)*k,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-nv-vignette.png"
    },
    {
        "id":"nova-nv-depth-generator","name":"NV 深度生成","category":"stylize",
        "description":"按黑白场和曲线偏移将输入红色通道转换为灰度深度图。",
        "aliases":["Depth Generator (NV)","nv.effect.nodevideo-effect-depth-generator"],
        "params":[{"id":"_black_point","label":"黑场","type":"float","default":0.5,"min":-1.0,"max":2.0,"step":0.01},{"id":"_white_point","label":"白场","type":"float","default":0.5,"min":-1.0,"max":2.0,"step":0.01},{"id":"_curve_offset","label":"曲线偏移","type":"float","default":1.0,"min":0.0,"max":10.0,"step":0.01},{"id":"_curve_calculation","label":"曲线计算","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],
        "sksl":f"""// {MARKER}: red-channel depth remap.
uniform shader image; uniform float _black_point; uniform float _white_point; uniform float _curve_offset; uniform float _curve_calculation;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float lo=min(_white_point-0.0001,_black_point); float hi=max(lo+0.0001,_white_point); float t=clamp((s.r-lo)/(hi-lo)+_curve_offset,0.0,1.0); float v=_curve_calculation>0.5?t:t*s.r; return half4(v,v,v,1.0); }}""",
        "cover_file":"nova-effect-nv-depth-generator.png"
    },
    {
        "id":"nova-nv-luma-fade","name":"NV 亮度淡化","category":"key",
        "description":"根据输入 RGBA 向量幅度控制整体颜色和 Alpha 淡化。",
        "aliases":["Luma Fade (NV)","nv.effect.nodevideo-assetstore-luma-fade"],
        "params":[{"id":"_intensity","label":"强度","type":"float","default":10.0,"min":-20.0,"max":20.0,"step":0.01},{"id":"_interpolation","label":"插值","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: luma-driven alpha fade.
uniform shader image; uniform float _intensity; uniform float _interpolation;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float m=min(pow(max(length(float4(s.rgb,s.a)),0.000001),_intensity),1.0); return half4(float3(s.rgb)*m,s.a*m); }}""",
        "cover_file":"nova-effect-nv-luma-fade.png"
    },

    {
        "id":"nova-nv-channel-invert","name":"NV 通道反相","category":"color",
        "description":"按通道选择反相 RGB，并可与原图混合。",
        "aliases":["Channel Invert (NV)","nv.effect.nodevideo-effect-channel-invert"],
        "params":[{"id":"_channel","label":"通道","type":"float","default":0.0,"min":0.0,"max":7.0,"step":1.0},{"id":"_blend_with_original","label":"与原图混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: channel-selective RGB inversion.
uniform shader image; uniform float _channel; uniform float _blend_with_original;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float3 inv=1.0-float3(s.rgb); float3 c=_channel<0.5?inv:(_channel<1.5?float3(inv.r,s.g,s.b):(_channel<2.5?float3(s.r,inv.g,s.b):(_channel<3.5?float3(s.r,s.g,inv.b):inv))); return half4(mix(float3(s.rgb),c,_blend_with_original),s.a); }}""",
        "cover_file":"nova-effect-nv-channel-invert.png"
    },
    {
        "id":"nova-nv-stylize-invert","name":"NV 反相","category":"color",
        "description":"提供与原图混合比例的通道反相效果。",
        "aliases":["Stylize Invert (NV)","nv.effect.nodevideo-effect-stylize-invert"],
        "params":[{"id":"_channel","label":"通道","type":"float","default":0.0,"min":0.0,"max":7.0,"step":1.0},{"id":"_blend_with_original","label":"与原图混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: alternate NodeVideo invert registration.
uniform shader image; uniform float _channel; uniform float _blend_with_original;
half4 main(float2 coord) {{ half4 s=image.eval(coord); return half4(mix(float3(s.rgb),1.0-float3(s.rgb),_blend_with_original),s.a); }}""",
        "cover_file":"nova-effect-nv-stylize-invert.png"
    },
    {
        "id":"nova-nv-find-edges","name":"NV 查找边缘","category":"stylize",
        "description":"以 Sobel 梯度提取边缘，可反相、混合原图和调整阈值。",
        "aliases":["Find Edges (NV)","nv.effect.nodevideo-effect-stylize-find-edges"],
        "params":[{"id":"_invert","label":"反相","type":"float","default":1.0,"min":0.0,"max":1.0,"step":1.0},{"id":"_blend_with_original","label":"与原图混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"_threshold","label":"阈值","type":"float","default":0.1,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: Sobel edge extraction.
uniform shader image; uniform float _invert; uniform float _blend_with_original; uniform float _threshold;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 d=float2(0.001); float a=length(float3(image.eval(coord+d).rgb)); float b=length(float3(image.eval(coord-d).rgb)); float e=abs(a-b); e=e<_threshold?0.0:e; e=mix(e,1.0-e,_invert); return half4(mix(float3(e),float3(s.rgb),_blend_with_original),s.a); }}""",
        "cover_file":"nova-effect-nv-find-edges.png"
    },
    {
        "id":"nova-nv-emboss","name":"NV 浮雕","category":"stylize",
        "description":"按方向与深度采样相邻像素差生成浮雕，可选择黑白或反相。",
        "aliases":["Stylize Emboss (NV)","nv.effect.nodevideo-effect-stylize-emboss"],
        "params":[{"id":"_direction","label":"方向","type":"float","default":45.0,"min":0.0,"max":360.0,"step":1.0},{"id":"_relief","label":"浮雕深度","type":"float","default":5.0,"min":0.0,"max":50.0,"step":1.0},{"id":"_contrast","label":"对比度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01},{"id":"_bw","label":"黑白","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},{"id":"_invert","label":"反相","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],
        "sksl":f"""// {MARKER}: directional embossed image.
uniform shader image; uniform float _direction; uniform float _relief; uniform float _contrast; uniform float _bw; uniform float _invert;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float a=radians(_direction); float2 d=float2(cos(a),sin(a))*_relief*0.001; float3 f=float3(image.eval(coord+d).rgb); float3 b=float3(image.eval(coord-d).rgb); float3 e=clamp(0.5+(f-b)*_contrast,0.0,1.0); e=mix(e,1.0-e,_invert); return half4(mix(float3(s.rgb)*0.5,e,0.5),s.a); }}""",
        "cover_file":"nova-effect-nv-emboss.png"
    },
    {
        "id":"nova-nv-tint","name":"NV 色调映射","category":"color",
        "description":"将黑色与白色映射到两种可调颜色，并按强度混合。",
        "aliases":["Tint (NV)","nv.effect.nodevideo-effect-tint"],
        "params":[{"id":"_map_black_to","label":"黑色映射","type":"color","default":"#000000"},{"id":"_map_white_to","label":"白色映射","type":"color","default":"#FFFFFF"},{"id":"_amount_to_tint","label":"着色强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: black-to-white two-color tint map.
uniform shader image; uniform float4 _map_black_to; uniform float4 _map_white_to; uniform float _amount_to_tint;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(0.3,0.59,0.11)); float3 c=mix(_map_black_to.rgb,_map_white_to.rgb,y); return half4(mix(float3(s.rgb),c,_amount_to_tint),s.a); }}""",
        "cover_file":"nova-effect-nv-tint.png"
    },
    {
        "id":"nova-nv-grain","name":"NV 胶片颗粒","category":"stylize",
        "description":"按时间生成颗粒噪点，可使用叠加或乘法混合。",
        "aliases":["Noise Grain Grain (NV)","nv.effect.nodevideo-effect-noise-grain-grain"],
        "params":[{"id":"_amount","label":"强度","type":"float","default":20.0,"min":0.0,"max":200.0,"step":1.0},{"id":"_blend_mode","label":"混合模式","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],
        "sksl":f"""// {MARKER}: animated per-pixel grain.
uniform shader image; uniform float _amount; uniform float _blend_mode;
float hashN(float2 p) {{ return fract(sin(dot(p,float2(12.9898,78.233)))*43758.5453); }}
half4 main(float2 coord) {{ half4 s=image.eval(coord); float n=(hashN(floor(coord*1024.0))*_amount/100.0-0.5)*0.1; float3 c=_blend_mode>0.5?float3(s.rgb)*(1.0+n):float3(s.rgb)+n; return half4(clamp(c,0.0,1.0),s.a); }}""",
        "cover_file":"nova-effect-nv-grain.png"
    },

    {
        "id":"nova-nv-channel-soften","name":"NV 通道柔化","category":"blur",
        "description":"以局部多点采样柔化图像通道。",
        "aliases":["Channel Soften (NV)","nv.effect.nodevideo-effect-channel-soften"],
        "params":[{"id":"_radius","label":"半径","type":"float","default":1.0,"min":0.0,"max":2.0,"step":0.01}],
        "sksl":f"""// {MARKER}: local channel soften.
uniform shader image; uniform float _radius;
half4 main(float2 coord) {{ float2 d=float2(_radius*0.002); half4 s=image.eval(coord)*0.4; s+=(image.eval(coord+d)+image.eval(coord-d))*0.15; s+=(image.eval(coord+float2(d.x,0.0))+image.eval(coord-float2(d.x,0.0)))*0.15; return s; }}""",
        "cover_file":"nova-effect-nv-channel-soften.png"
    },
    {
        "id":"nova-nv-chroma-key","name":"NV 色度键控","category":"key",
        "description":"根据指定颜色及 RGB 权重生成透明遮罩。",
        "aliases":["Chroma Key (NV)","nv.effect.nodevideo-effect-chroma-key"],
        "params":[{"id":"_green_color","label":"键控颜色","type":"color","default":"#0CCA2F"},{"id":"_red_intensity","label":"红色强度","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"_blue_intensity","label":"蓝色强度","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"_green_intensity","label":"绿色强度","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"_invert","label":"反相","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},{"id":"_alpha_clip","label":"Alpha 裁切","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: weighted chroma key mask.
uniform shader image; uniform float4 _green_color; uniform float _red_intensity; uniform float _blue_intensity; uniform float _green_intensity; uniform float _invert; uniform float _alpha_clip;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float d=distance(float3(s.rgb),_green_color.rgb); float m=clamp(d*2.0,0.0,1.0); m=mix(m,1.0-m,_invert); s.a*=max(m,_alpha_clip); return s; }}""",
        "cover_file":"nova-effect-nv-chroma-key.png"
    },
    {
        "id":"nova-nv-circulate","name":"NV 环绕变形","category":"distort",
        "description":"将画面按网格半径重新取样，并调节亮度和混合。",
        "aliases":["Stylize Circulate (NV)","nv.effect.nodevideo-effect-stylize-circulate"],
        "params":[{"id":"_scale","label":"缩放","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"_brightness","label":"亮度","type":"float","default":1.0,"min":1.0,"max":4.0,"step":0.01},{"id":"_fill","label":"填充","type":"float","default":0.45,"min":0.0,"max":2.0,"step":0.01},{"id":"_blend","label":"混合","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: circular cell warp.
uniform shader image; uniform float _scale; uniform float _brightness; uniform float _fill; uniform float _blend;
half4 main(float2 coord) {{ float2 p=(coord-0.5)*100.0; float2 cell=floor(p/max(_scale,0.01)); float2 f=fract(p/max(_scale,0.01))-0.5; float d=length(f); float k=max(0.1,1.0+max(_fill-d,0.0)*_scale); half4 s=image.eval(clamp(0.5+p/(k*100.0),0.0,1.0)); return mix(image.eval(coord),s*_brightness,_blend); }}""",
        "cover_file":"nova-effect-nv-circulate.png"
    },
    {
        "id":"nova-nv-mosaic","name":"NV 马赛克","category":"stylize",
        "description":"按像素化强度和水平、垂直尺寸对画面进行网格取样。",
        "aliases":["Stylize Mosaic (NV)","nv.effect.nodevideo-effect-stylize-mosaic"],
        "params":[{"id":"_pixelisation","label":"像素化","type":"float","default":6.0,"min":0.0,"max":100.0,"step":1.0},{"id":"_horizontal_size","label":"水平尺寸","type":"float","default":1.0,"min":1.0,"max":50.0,"step":0.01},{"id":"_vertical_size","label":"垂直尺寸","type":"float","default":1.0,"min":1.0,"max":50.0,"step":0.01}],
        "sksl":f"""// {MARKER}: rectangular mosaic sampling.
uniform shader image; uniform float _pixelisation; uniform float _horizontal_size; uniform float _vertical_size;
half4 main(float2 coord) {{ float2 grid=float2(max(_pixelisation,1.0)*_horizontal_size/6.0,max(_pixelisation,1.0)*_vertical_size/6.0); float2 uv=(floor(coord*grid)+0.5)/grid; return image.eval(uv); }}""",
        "cover_file":"nova-effect-nv-mosaic.png"
    },
    {
        "id":"nova-nv-led","name":"NV LED 点阵","category":"stylize",
        "description":"将画面转换为圆形 LED 像素点阵。",
        "aliases":["Stylize LED (NV)","nv.effect.nodevideo-effect-stylize-led"],
        "params":[{"id":"_size","label":"点大小","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"_scale","label":"缩放","type":"float","default":5.0,"min":1.0,"max":5.0,"step":0.01},{"id":"_brightness","label":"亮度","type":"float","default":2.0,"min":0.0,"max":4.0,"step":0.01},{"id":"_blend","label":"混合","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],
        "sksl":f"""// {MARKER}: circular LED pixel grid.
uniform shader image; uniform float _size; uniform float _scale; uniform float _brightness; uniform float _blend;
half4 main(float2 coord) {{ float2 p=fract(coord*float2(60.0/_scale))-0.5; float m=1.0-smoothstep(_size*0.15,_size*0.45,length(p)); half4 s=image.eval((floor(coord*60.0/_scale)+0.5)*_scale/60.0); return mix(image.eval(coord),s*_brightness*m,_blend); }}""",
        "cover_file":"nova-effect-nv-led.png"
    },
    {
        "id":"nova-nv-hexagon","name":"NV 六边形像素","category":"stylize",
        "description":"以六边形网格重采样画面，并可调边缘颜色和混合。",
        "aliases":["Stylize Hexagon (NV)","nv.effect.nodevideo-effect-stylize-hexagon"],
        "params":[{"id":"_edge","label":"边缘","type":"float","default":1.2,"min":0.0,"max":2.0,"step":0.01},{"id":"_scale","label":"缩放","type":"float","default":1.0,"min":0.0,"max":5.0,"step":0.01},{"id":"_blend","label":"混合","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01},{"id":"_edge_color","label":"边缘颜色","type":"color","default":"#000000"}],
        "sksl":f"""// {MARKER}: hexagonal pixel edge overlay.
uniform shader image; uniform float _edge; uniform float _scale; uniform float _blend; uniform float4 _edge_color;
half4 main(float2 coord) {{ float2 p=coord*max(_scale,0.1)*40.0; float2 f=fract(p)-0.5; float d=max(abs(f.x),abs(f.y)*0.866+abs(f.x)*0.5); float m=clamp(1.0-abs(d-0.35)*_edge*2.0,0.0,1.0); half4 s=image.eval((floor(p)+0.5)/max(_scale,0.1)/40.0); return half4(mix(float3(s.rgb),mix(float3(s.rgb),_edge_color.rgb,m*0.5),_blend),s.a); }}""",
        "cover_file":"nova-effect-nv-hexagon.png"
    },
]


EFFECTS.extend([
 {"id":"nova-capcut-tv-static","name":"电视雪花（CapCut）","category":"stylize","description":"以动态随机噪点叠加电视雪花效果。","aliases":["TV Static (CapCut)","nova.effect.capcut.tv.static"],"params":[{"id":"amount","label":"噪点强度","type":"float","default":0.4,"min":0.0,"max":1.0,"step":0.01}],"sksl":f"""// {MARKER}: clean native SkSL port of CapCut TV static.
uniform shader image; uniform float time; uniform float amount;
float hashN(float2 p) {{ return fract(sin(dot(p,float2(12.9898,78.233)))*43758.5453); }}
half4 main(float2 coord) {{ half4 s=image.eval(coord); float n=hashN(coord+time*100.0); return half4(mix(float3(s.rgb),float3(n),clamp(amount,0.0,1.0)),s.a); }}""","cover_file":"nova-effect-capcut-tv-static.png"},
 {"id":"nova-capcut-film-grain","name":"胶片颗粒（CapCut）","category":"stylize","description":"按像素块大小生成随时间变化的胶片颗粒。","aliases":["Film Grain (CapCut)","nova.effect.capcut.film.grain"],"params":[{"id":"amount","label":"颗粒强度","type":"float","default":0.15,"min":0.0,"max":0.5,"step":0.005},{"id":"size","label":"颗粒尺寸","type":"float","default":1.0,"min":0.5,"max":4.0,"step":0.1}],"sksl":f"""// {MARKER}: clean native SkSL port of CapCut film grain.
uniform shader image; uniform float amount; uniform float size; uniform float time;
float hashN(float2 p) {{ return fract(sin(dot(p,float2(12.9898,78.233)))*43758.5453); }}
half4 main(float2 coord) {{ half4 s=image.eval(coord); float g=hashN(floor(coord/max(size,0.5)+float2(time*60.0)))-0.5; return half4(clamp(float3(s.rgb)+g*amount,0.0,1.0),s.a); }}""","cover_file":"nova-effect-capcut-film-grain.png"},
 {"id":"nova-capcut-mosaic","name":"马赛克（CapCut）","category":"stylize","description":"以方形采样块取样中心像素，形成均匀马赛克。","aliases":["Mosaic (CapCut)","nova.effect.capcut.mosaic"],"params":[{"id":"blockSize","label":"色块尺寸","type":"float","default":0.03,"min":0.002,"max":0.15,"step":0.001}],"sksl":f"""// {MARKER}: clean native SkSL port of CapCut mosaic.
uniform shader image; uniform float2 size; uniform float blockSize;
half4 main(float2 coord) {{ float2 uv=coord/size; float aspect=size.x/max(size.y,1.0); float2 cell=float2(blockSize/max(aspect,0.0001),blockSize); float2 snap=(floor(uv/cell)+0.5)*cell; return image.eval(clamp(snap*size,float2(0.0),size)); }}""","cover_file":"nova-effect-capcut-mosaic.png"},
 {"id":"nova-capcut-synthwave","name":"合成波（CapCut）","category":"color","description":"以洋红阴影和青色高光重塑 80 年代合成波色调。","aliases":["Synthwave (CapCut)","nova.effect.capcut.synthwave"],"params":[{"id":"intensity","label":"强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],"sksl":f"""// {MARKER}: clean native SkSL port of CapCut synthwave.
uniform shader image; uniform float intensity;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float3 c=float3(s.rgb); float y=dot(c,float3(0.299,0.587,0.114)); float t=smoothstep(0.1,0.9,y); float3 tint=mix(float3(0.85,0.15,0.55),float3(0.30,0.95,1.05),t); return half4(mix(c,c*tint*1.25,clamp(intensity,0.0,1.0)),s.a); }}""","cover_file":"nova-effect-capcut-synthwave.png"},
 {"id":"nova-capcut-shaking","name":"手持抖动（CapCut）","category":"distort","description":"用两组不同频率的正弦位移模拟连续手持抖动。","aliases":["Shaking (CapCut)","nova.effect.capcut.shaking"],"params":[{"id":"amount","label":"抖动幅度","type":"float","default":0.008,"min":0.0,"max":0.04,"step":0.0005},{"id":"speed","label":"抖动速度","type":"float","default":4.5,"min":0.5,"max":15.0,"step":0.1}],"sksl":f"""// {MARKER}: clean native SkSL port of CapCut handheld shake.
uniform shader image; uniform float2 size; uniform float time; uniform float amount; uniform float speed;
half4 main(float2 coord) {{ float t=time*speed; float2 wob=float2(sin(t*1.3)+sin(t*3.1)*0.4,cos(t*1.7)+sin(t*2.3)*0.3)*amount; return image.eval(clamp(coord+wob*size,float2(0.0),size)); }}""","cover_file":"nova-effect-capcut-shaking.png"},
 {"id":"nova-capcut-ripple","name":"水波纹（CapCut）","category":"distort","description":"从设定中心向外传播波纹，按径向正弦位移扭曲画面。","aliases":["Ripple (CapCut)","nova.effect.capcut.ripple"],"params":[{"id":"origin","label":"波纹中心","type":"point","default":[0.5,0.5]},{"id":"amount","label":"振幅","type":"float","default":0.015,"min":0.0,"max":0.05,"step":0.001},{"id":"frequency","label":"频率","type":"float","default":25.0,"min":2.0,"max":60.0,"step":0.5},{"id":"speed","label":"速度","type":"float","default":3.0,"min":0.0,"max":10.0,"step":0.1}],"sksl":f"""// {MARKER}: clean native SkSL port of CapCut ripple.
uniform shader image; uniform float2 size; uniform float2 origin; uniform float amount; uniform float frequency; uniform float speed; uniform float time;
half4 main(float2 coord) {{ float2 uv=coord/size; float aspect=size.x/max(size.y,1.0); float2 d=(uv-origin)*float2(aspect,1.0); float r=length(d); float w=sin(r*frequency-time*speed)*amount; float2 v=r>0.0001?d/r:float2(1.0,0.0); v/=float2(aspect,1.0); return image.eval(clamp((uv+v*w)*size,float2(0.0),size)); }}""","cover_file":"nova-effect-capcut-ripple.png"}
])


EFFECTS.extend([
 {"id":"nova-capcut-shadow-play","name":"剪影彩底（CapCut）","category":"stylize","description":"按亮度生成黑色剪影与纯色背景。","aliases":["Shadow Play (CapCut)","nova.effect.capcut.shadow.play"],"params":[{"id":"threshold","label":"亮度阈值","type":"float","default":0.4,"min":0.0,"max":1.0,"step":0.01},{"id":"softness","label":"边缘柔和度","type":"float","default":0.1,"min":0.0,"max":0.3,"step":0.005},{"id":"bgColor","label":"背景颜色","type":"color","default":"#FF6633"}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float threshold; uniform float softness; uniform float4 bgColor;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float y=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float m=smoothstep(threshold-softness,threshold+softness,y); return half4(bgColor.rgb*m,s.a); }}""","cover_file":"nova-effect-capcut-shadow-play.png"},
 {"id":"nova-capcut-tunnel-vision","name":"隧道视野（CapCut）","category":"stylize","description":"用圆形渐暗遮罩形成隧道视野。","aliases":["Tunnel Vision (CapCut)","nova.effect.capcut.tunnel.vision"],"params":[{"id":"center","label":"中心","type":"point","default":[0.5,0.5]},{"id":"radius","label":"半径","type":"float","default":0.35,"min":0.0,"max":1.0,"step":0.01},{"id":"softness","label":"柔和度","type":"float","default":0.25,"min":0.01,"max":1.0,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float2 center; uniform float radius; uniform float softness;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 uv=coord/size; float aspect=size.x/max(size.y,1.0); float d=length((uv-center)*float2(aspect,1.0)); float m=1.0-smoothstep(radius,radius+softness,d); return half4(float3(s.rgb)*m,s.a); }}""","cover_file":"nova-effect-capcut-tunnel-vision.png"},
 {"id":"nova-blurr-color-key","name":"颜色键（Blurrr）","category":"keying","description":"按颜色距离生成透明度，可反转遮罩。","aliases":["Color Key (Blurrr)","nova.effect.blurr.color_key"],"params":[{"id":"keyColor","label":"键控颜色","type":"color","default":"#FF00FF00"},{"id":"tolerance","label":"容差","type":"float","default":0.2,"min":0.0,"max":1.0,"step":0.005},{"id":"softness","label":"柔和度","type":"float","default":0.1,"min":0.0,"max":1.0,"step":0.005},{"id":"invert","label":"反转","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float4 keyColor; uniform float tolerance; uniform float softness; uniform float invert;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float d=length(float3(s.rgb)-keyColor.rgb); float m=smoothstep(tolerance,tolerance+softness+0.001,d); m=mix(m,1.0-m,step(0.5,invert)); return half4(s.rgb,s.a*m); }}""","cover_file":"nova-effect-blurr-color-key.png"},
 {"id":"nova-ae-reduceinterlace","name":"减少隔行闪烁（AE）","category":"blur","description":"用垂直方向 1-2-1 核降低隔行闪烁。","aliases":["Reduce Interlace Flicker","nova.effect.ae.reduceinterlace"],"params":[{"id":"softness","label":"滤波强度","type":"float","default":1.0,"min":0.0,"max":2.0,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float softness;
half4 main(float2 coord) {{ half4 a=image.eval(coord-float2(0.0,softness)); half4 b=image.eval(coord); half4 c=image.eval(coord+float2(0.0,softness)); return (a+2.0*b+c)*0.25; }}""","cover_file":"nova-effect-ae-reduceinterlace.png"},
 {"id":"nova-ultramotion-height-displace","name":"高度置换（Ultra Motion）","category":"distort","description":"根据画面自身亮度生成位移。","aliases":["Height Displace (Ultra Motion)","nova.effect.ultramotion.height_displace"],"params":[{"id":"strength","label":"强度","type":"float","default":0.04,"min":0.0,"max":0.2,"step":0.001},{"id":"direction","label":"方向","type":"point","default":[1.0,0.0]}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float strength; uniform float2 direction;
half4 main(float2 coord) {{ float2 uv=coord/size; half4 s=image.eval(coord); float h=dot(float3(s.rgb),float3(0.2126,0.7152,0.0722)); return image.eval(clamp((uv+direction*strength*(h-0.5))*size,float2(0.0),size)); }}""","cover_file":"nova-effect-ultramotion-height-displace.png"},
 {"id":"nova-ultramotion-gradient-flow","name":"流动渐变（Ultra Motion）","category":"color","description":"使用双颜色沿时间变化的渐变覆盖画面。","aliases":["Gradient Flow (Ultra Motion)","nova.effect.ultramotion.gradient_flow"],"params":[{"id":"colorA","label":"颜色 A","type":"color","default":"#FFFF40BF"},{"id":"colorB","label":"颜色 B","type":"color","default":"#FF40BFFF"},{"id":"speed","label":"速度","type":"float","default":0.4,"min":0.0,"max":3.0,"step":0.01},{"id":"blend","label":"混合","type":"float","default":0.6,"min":0.0,"max":1.0,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float time; uniform float4 colorA; uniform float4 colorB; uniform float speed; uniform float blend;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 uv=coord/size; float t=0.5+0.5*sin(uv.x*2.0+uv.y*3.0+time*speed); float3 g=mix(colorA.rgb*colorA.a,colorB.rgb*colorB.a,t); return half4(mix(float3(s.rgb),g,blend),s.a); }}""","cover_file":"nova-effect-ultramotion-gradient-flow.png"},
 {"id":"nova-ultramotion-luminance-fog","name":"亮度雾化（Ultra Motion）","category":"color","description":"在暗部叠加有色薄雾。","aliases":["Luminance Fog (Ultra Motion)","nova.effect.ultramotion.luminance_fog"],"params":[{"id":"color","label":"雾颜色","type":"color","default":"#FFB0C0D0"},{"id":"density","label":"密度","type":"float","default":0.4,"min":0.0,"max":1.5,"step":0.01},{"id":"low","label":"暗部阈值","type":"float","default":0.1,"min":0.0,"max":1.0,"step":0.01},{"id":"high","label":"亮部阈值","type":"float","default":0.7,"min":0.0,"max":1.0,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float4 color; uniform float density; uniform float low; uniform float high;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float l=dot(float3(s.rgb),float3(0.2126,0.7152,0.0722)); float fog=1.0-smoothstep(low,high,l); return half4(mix(float3(s.rgb),color.rgb*color.a,fog*density),s.a); }}""","cover_file":"nova-effect-ultramotion-luminance-fog.png"},
 {"id":"nova-blurr-color-ramp","name":"颜色渐变映射（Blurrr）","category":"color","description":"把图像亮度映射到两种颜色之间。","aliases":["Color Ramp (Blurrr)","nova.effect.blurr.color_ramp"],"params":[{"id":"colorA","label":"暗部颜色","type":"color","default":"#FF000000"},{"id":"colorB","label":"亮部颜色","type":"color","default":"#FFFFFFFF"},{"id":"low","label":"暗部点","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.005},{"id":"high","label":"亮部点","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.005},{"id":"mistura","label":"混合","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float4 colorA; uniform float4 colorB; uniform float low; uniform float high; uniform float mistura;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float l=dot(float3(s.rgb),float3(0.2126,0.7152,0.0722)); float t=clamp((l-low)/max(high-low,1e-4),0.0,1.0); float3 ramp=mix(colorA.rgb*colorA.a,colorB.rgb*colorB.a,t); return half4(mix(float3(s.rgb),ramp,mistura),s.a); }}""","cover_file":"nova-effect-blurr-color-ramp.png"},
 {"id":"nova-capcut-light-leak","name":"漏光（CapCut）","category":"light","description":"从指定位置叠加彩色渐弱漏光。","aliases":["Light Leak (CapCut)","nova.effect.capcut.light-leak"],"params":[{"id":"posX","label":"位置 X","type":"float","default":0.1,"min":0.0,"max":1.0,"step":0.01},{"id":"posY","label":"位置 Y","type":"float","default":0.9,"min":0.0,"max":1.0,"step":0.01},{"id":"leakColor","label":"漏光颜色","type":"color","default":"#FFFFB070"},{"id":"intensity","label":"强度","type":"float","default":0.7,"min":0.0,"max":2.0,"step":0.01},{"id":"radius","label":"半径","type":"float","default":0.55,"min":0.1,"max":1.5,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float posX; uniform float posY; uniform float4 leakColor; uniform float intensity; uniform float radius;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float d=distance(coord/size,float2(posX,posY)); float f=exp(-(d*d)/(radius*radius*0.5)); float3 leak=leakColor.rgb*f*intensity; return half4(1.0-(1.0-float3(s.rgb))*(1.0-leak),s.a); }}""","cover_file":"nova-effect-capcut-light-leak.png"},
 {"id":"nova-capcut-pinch","name":"挤压扭曲（CapCut）","category":"distort","description":"以中心点向内或向外扭曲画面。","aliases":["Pinch (CapCut)","nova.effect.capcut.pinch"],"params":[{"id":"center","label":"中心","type":"point","default":[0.5,0.5]},{"id":"amount","label":"强度","type":"float","default":0.5,"min":-1.0,"max":1.0,"step":0.01},{"id":"radius","label":"半径","type":"float","default":0.4,"min":0.05,"max":1.5,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float2 center; uniform float amount; uniform float radius;
half4 main(float2 coord) {{ float2 uv=coord/size; float ar=size.x/max(size.y,1.0); float2 d=(uv-center)*float2(ar,1.0); float r=length(d)/max(radius,0.001); float k=1.0+ (1.0-smoothstep(0.0,1.0,r))*amount; return image.eval(clamp((center+d/max(k,0.05)/float2(ar,1.0))*size,float2(0.0),size)); }}""","cover_file":"nova-effect-capcut-pinch.png"},
 {"id":"nova-capcut-vortex","name":"漩涡（CapCut）","category":"distort","description":"围绕中心产生随时间旋转的漩涡扭曲。","aliases":["Vortex (CapCut)","nova.effect.capcut.vortex"],"params":[{"id":"center","label":"中心","type":"point","default":[0.5,0.5]},{"id":"strength","label":"强度","type":"float","default":3.0,"min":-10.0,"max":10.0,"step":0.1},{"id":"radius","label":"半径","type":"float","default":0.4,"min":0.05,"max":1.5,"step":0.01},{"id":"speed","label":"速度","type":"float","default":0.5,"min":-3.0,"max":3.0,"step":0.05}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float2 center; uniform float strength; uniform float radius; uniform float speed; uniform float time;
half4 main(float2 coord) {{ float2 uv=coord/size; float ar=size.x/max(size.y,1.0); float2 d=(uv-center)*float2(ar,1.0); float f=1.0-smoothstep(0.0,1.0,length(d)/max(radius,0.001)); float a=(strength+time*speed)*f; float c=cos(a); float s=sin(a); d=float2(c*d.x-s*d.y,s*d.x+c*d.y); return image.eval(clamp((center+d/float2(ar,1.0))*size,float2(0.0),size)); }}""","cover_file":"nova-effect-capcut-vortex.png"},
 {"id":"nova-blurr-flash","name":"闪光爆发（Blurrr）","category":"light","description":"使用时间脉冲叠加彩色闪光。","aliases":["Flash (Blurrr)","nova.effect.blurr.flash"],"params":[{"id":"strength","label":"强度","type":"float","default":0.8,"min":0.0,"max":2.0,"step":0.01},{"id":"speed","label":"速度","type":"float","default":3.0,"min":0.0,"max":20.0,"step":0.1},{"id":"color","label":"闪光颜色","type":"color","default":"#FFFFFFFF"}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float time; uniform float strength; uniform float speed; uniform float4 color;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float pulse=pow(0.5+0.5*sin(time*speed),4.0); return half4(float3(s.rgb)+color.rgb*color.a*pulse*strength,s.a); }}""","cover_file":"nova-effect-blurr-flash.png"},
 {"id":"nova-capcut-pulse-wave","name":"脉冲光环（CapCut）","category":"light","description":"从中心向外扩展的彩色脉冲环。","aliases":["Pulse Wave (CapCut)","nova.effect.capcut.pulse.wave"],"params":[{"id":"origin","label":"中心","type":"point","default":[0.5,0.5]},{"id":"rate","label":"频率","type":"float","default":1.0,"min":0.1,"max":4.0,"step":0.05},{"id":"thickness","label":"厚度","type":"float","default":0.04,"min":0.005,"max":0.2,"step":0.005},{"id":"color","label":"光环颜色","type":"color","default":"#FFFFFFFF"}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float2 origin; uniform float rate; uniform float thickness; uniform float4 color; uniform float time;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 uv=coord/size; float ar=size.x/max(size.y,1.0); float r=length((uv-origin)*float2(ar,1.0)); float t=fract(time*rate); float ring=1.0-smoothstep(0.0,thickness,abs(r-t)); return half4(float3(s.rgb)+color.rgb*ring*(1.0-t),s.a); }}""","cover_file":"nova-effect-capcut-pulse-wave.png"},
 {"id":"nova-capcut-hex-pixelate","name":"六边形像素化（CapCut）","category":"stylize","description":"将画面按六边形网格分块取样。","aliases":["Hex Pixelate (CapCut)","nova.effect.capcut.hex.pixelate"],"params":[{"id":"size","label":"网格数量","type":"float","default":40.0,"min":4.0,"max":150.0,"step":1.0}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float gridSize;
half4 main(float2 coord) {{ float2 uv=coord/size; float ar=size.x/max(size.y,1.0); float2 p=uv*float2(ar,1.0)*gridSize; float2 a=float2(1.0,1.732); float2 h=a*0.5; float2 i=(floor(p/a)+0.5)*a; float2 j=(floor((p-h)/a)+0.5)*a+h; float2 pick=distance(p,i)<distance(p,j)?i:j; float2 cell=pick/gridSize/float2(ar,1.0); return image.eval(clamp(cell*size,float2(0.0),size)); }}""","cover_file":"nova-effect-capcut-hex-pixelate.png"}
])


EFFECTS.extend([
 {"id":"nova-ae-checkerboard","name":"棋盘格（AE）","category":"generate","description":"生成双颜色棋盘格，可调节格子尺寸与边缘羽化。","aliases":["Checkerboard","nova.effect.ae.checkerboard"],"params":[{"id":"anchor","label":"锚点","type":"point","default":[0.5,0.5]},{"id":"sizeX","label":"格子宽度","type":"float","default":50.0,"min":1.0,"max":500.0,"step":1.0},{"id":"sizeY","label":"格子高度","type":"float","default":50.0,"min":1.0,"max":500.0,"step":1.0},{"id":"color1","label":"颜色一","type":"color","default":"#FFFFFFFF"},{"id":"color2","label":"颜色二","type":"color","default":"#FF000000"},{"id":"feather","label":"边缘柔和度","type":"float","default":0.0,"min":0.0,"max":40.0,"step":0.1},{"id":"opacity","label":"不透明度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float2 anchor; uniform float sizeX; uniform float sizeY; uniform float4 color1; uniform float4 color2; uniform float feather; uniform float opacity;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 p=coord-anchor*size; float2 cell=floor(p/float2(sizeX,sizeY)); float parity=mod(cell.x+cell.y,2.0); float2 f=fract(p/float2(sizeX,sizeY)); float2 e=min(f,1.0-f)*float2(sizeX,sizeY); float m=feather>0.001?smoothstep(0.0,feather,min(e.x,e.y)):1.0; float3 c=mix(mix(color2.rgb,color1.rgb,parity),mix(color1.rgb,color2.rgb,parity),m); return half4(mix(float3(s.rgb),c,opacity),s.a); }}""","cover_file":"nova-effect-ae-checkerboard.png"},
 {"id":"nova-ae-circle","name":"圆形（AE）","category":"generate","description":"绘制圆盘或圆环。","aliases":["Circle","nova.effect.ae.circle"],"params":[{"id":"circleColor","label":"圆形颜色","type":"color","default":"#FFFFFFFF"},{"id":"radius","label":"半径","type":"float","default":100.0,"min":1.0,"max":500.0,"step":1.0},{"id":"thickness","label":"厚度","type":"float","default":0.0,"min":0.0,"max":200.0,"step":1.0},{"id":"feather","label":"羽化","type":"float","default":2.0,"min":0.0,"max":50.0,"step":0.5},{"id":"centerX","label":"中心 X","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.001},{"id":"centerY","label":"中心 Y","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.001},{"id":"blendMode","label":"混合模式","type":"float","default":1.0,"min":0.0,"max":2.0,"step":1.0}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float4 circleColor; uniform float radius; uniform float thickness; uniform float feather; uniform float centerX; uniform float centerY; uniform float blendMode;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float d=distance(coord,float2(centerX,centerY)*size); float o=1.0-smoothstep(radius-feather,radius+feather,d); float i=1.0-smoothstep(radius-thickness-feather,radius-thickness+feather,d); float a=thickness<0.5?o:o-i; return half4(mix(float3(s.rgb),circleColor.rgb,a),max(s.a,a)); }}""","cover_file":"nova-effect-ae-circle.png"},
 {"id":"nova-ae-ellipse","name":"椭圆（AE）","category":"generate","description":"绘制椭圆或椭圆环。","aliases":["Ellipse","nova.effect.ae.ellipse"],"params":[{"id":"ellipseColor","label":"椭圆颜色","type":"color","default":"#FFFFFFFF"},{"id":"radiusX","label":"水平半径","type":"float","default":120.0,"min":1.0,"max":500.0,"step":1.0},{"id":"radiusY","label":"垂直半径","type":"float","default":80.0,"min":1.0,"max":500.0,"step":1.0},{"id":"thickness","label":"厚度","type":"float","default":0.0,"min":0.0,"max":200.0,"step":1.0},{"id":"feather","label":"羽化","type":"float","default":2.0,"min":0.0,"max":50.0,"step":0.5},{"id":"centerX","label":"中心 X","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.001},{"id":"centerY","label":"中心 Y","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.001}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float4 ellipseColor; uniform float radiusX; uniform float radiusY; uniform float thickness; uniform float feather; uniform float centerX; uniform float centerY;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float r=length((coord-float2(centerX,centerY)*size)/float2(radiusX,radiusY)); float f=feather/min(radiusX,radiusY); float o=1.0-smoothstep(1.0-f,1.0+f,r); float i=1.0-smoothstep(1.0-thickness/min(radiusX,radiusY)-f,1.0-thickness/min(radiusX,radiusY)+f,r); float a=thickness<0.5?o:o-i; return half4(mix(float3(s.rgb),ellipseColor.rgb,a),max(s.a,a)); }}""","cover_file":"nova-effect-ae-ellipse.png"},
 {"id":"nova-ae-coloremboss","name":"彩色浮雕（AE）","category":"stylize","description":"比较方向相反的邻近亮度产生浮雕边缘。","aliases":["Color Emboss","nova.effect.ae.coloremboss"],"params":[{"id":"direction","label":"方向","type":"float","default":45.0,"min":0.0,"max":360.0,"step":1.0},{"id":"relief","label":"浮雕距离","type":"float","default":1.0,"min":0.0,"max":10.0,"step":0.1},{"id":"contrast","label":"对比度","type":"float","default":100.0,"min":0.0,"max":500.0,"step":1.0},{"id":"blendWithOriginal","label":"原图混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float direction; uniform float relief; uniform float contrast; uniform float blendWithOriginal;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 d=float2(cos(radians(direction)),-sin(radians(direction)))*relief; float a=dot(float3(image.eval(clamp(coord+d,float2(0.0),size)).rgb),float3(0.299,0.587,0.114)); float b=dot(float3(image.eval(clamp(coord-d,float2(0.0),size)).rgb),float3(0.299,0.587,0.114)); return half4(mix(clamp(float3(s.rgb)+(a-b)*(contrast/100.0),0.0,1.0),float3(s.rgb),blendWithOriginal),s.a); }}""","cover_file":"nova-effect-ae-coloremboss.png"},
 {"id":"nova-ae-colorrange","name":"颜色范围（AE）","category":"keying","description":"根据颜色空间三个通道范围产生透明键控。","aliases":["Color Range","nova.effect.ae.colorrange"],"params":[{"id":"colorSpace","label":"颜色空间","type":"float","default":1.0,"min":0.0,"max":2.0,"step":1.0},{"id":"fuzziness","label":"容差","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"lMin","label":"通道一最小值","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"lMax","label":"通道一最大值","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01},{"id":"aMin","label":"通道二最小值","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"aMax","label":"通道二最大值","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01},{"id":"bMin","label":"通道三最小值","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"bMax","label":"通道三最大值","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float colorSpace; uniform float fuzziness; uniform float lMin; uniform float lMax; uniform float aMin; uniform float aMax; uniform float bMin; uniform float bMax;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float3 c=float3(s.rgb); float y=dot(c,float3(0.299,0.587,0.114)); float3 v=colorSpace<0.5?float3(y,(c.r-c.g)*0.5+0.5,(c.g-c.b)*0.5+0.5):colorSpace<1.5?float3(y,(c.b-y)*0.564+0.5,(c.r-y)*0.713+0.5):c; float f=max(fuzziness,0.0001); float m=smoothstep(lMin-f,lMin+f,v.x)*(1.0-smoothstep(lMax-f,lMax+f,v.x))*smoothstep(aMin-f,aMin+f,v.y)*(1.0-smoothstep(aMax-f,aMax+f,v.y))*smoothstep(bMin-f,bMin+f,v.z)*(1.0-smoothstep(bMax-f,bMax+f,v.z)); return half4(c,s.a*(1.0-m)); }}""","cover_file":"nova-effect-ae-colorrange.png"},
 {"id":"nova-ae-cornerpin","name":"四角定位（AE）","category":"distort","description":"分别设置四个角，对图层进行透视定位。","aliases":["Corner Pin","nova.effect.ae.cornerpin"],"params":[{"id":"upperLeftX","label":"左上 X","type":"float","default":0.0,"min":-1.0,"max":2.0,"step":0.001},{"id":"upperLeftY","label":"左上 Y","type":"float","default":0.0,"min":-1.0,"max":2.0,"step":0.001},{"id":"upperRightX","label":"右上 X","type":"float","default":1.0,"min":-1.0,"max":2.0,"step":0.001},{"id":"upperRightY","label":"右上 Y","type":"float","default":0.0,"min":-1.0,"max":2.0,"step":0.001},{"id":"lowerRightX","label":"右下 X","type":"float","default":1.0,"min":-1.0,"max":2.0,"step":0.001},{"id":"lowerRightY","label":"右下 Y","type":"float","default":1.0,"min":-1.0,"max":2.0,"step":0.001},{"id":"lowerLeftX","label":"左下 X","type":"float","default":0.0,"min":-1.0,"max":2.0,"step":0.001},{"id":"lowerLeftY","label":"左下 Y","type":"float","default":1.0,"min":-1.0,"max":2.0,"step":0.001}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float upperLeftX; uniform float upperLeftY; uniform float upperRightX; uniform float upperRightY; uniform float lowerRightX; uniform float lowerRightY; uniform float lowerLeftX; uniform float lowerLeftY;
half4 main(float2 coord) {{ float2 UL=float2(upperLeftX,upperLeftY),UR=float2(upperRightX,upperRightY),LR=float2(lowerRightX,lowerRightY),LL=float2(lowerLeftX,lowerLeftY); float2 p=coord/size; float u=0.5,v=0.5; for(int i=0;i<10;i++){{float2 q=(1.0-u)*(1.0-v)*UL+u*(1.0-v)*UR+(1.0-u)*v*LL+u*v*LR;float2 du=(1.0-v)*(UR-UL)+v*(LR-LL);float2 dv=(1.0-u)*(LL-UL)+u*(LR-UR);float det=du.x*dv.y-du.y*dv.x;if(abs(det)<1e-8)break;float2 e=p-q;u=clamp(u+(e.x*dv.y-e.y*dv.x)/det,-0.5,1.5);v=clamp(v+(du.x*e.y-du.y*e.x)/det,-0.5,1.5);}} if(u<0.0||u>1.0||v<0.0||v>1.0)return half4(0.0);return image.eval(float2(u,v)*size); }}""","cover_file":"nova-effect-ae-cornerpin.png"},
 {"id":"nova-ae-extract","name":"提取通道（AE）","category":"keying","description":"按亮度或 RGB、Alpha 通道提取透明度。","aliases":["Extract","nova.effect.ae.extract"],"params":[{"id":"channel","label":"通道","type":"float","default":0.0,"min":0.0,"max":4.0,"step":1.0},{"id":"blackPoint","label":"黑场点","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"whitePoint","label":"白场点","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01},{"id":"blackSoftness","label":"黑场柔和度","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"whiteSoftness","label":"白场柔和度","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"invert","label":"反转","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float channel; uniform float blackPoint; uniform float whitePoint; uniform float blackSoftness; uniform float whiteSoftness; uniform float invert;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float v=channel<0.5?dot(float3(s.rgb),float3(0.299,0.587,0.114)):channel<1.5?s.r:channel<2.5?s.g:channel<3.5?s.b:s.a; float a=smoothstep(blackPoint,blackPoint+max(blackSoftness,0.0001),v)*(1.0-smoothstep(whitePoint-max(whiteSoftness,0.0001),whitePoint,v)); a=mix(a,1.0-a,step(0.5,invert)); return half4(float3(s.rgb),s.a*a); }}""","cover_file":"nova-effect-ae-extract.png"},
 {"id":"nova-ae-innerouterkey","name":"内外键（AE）","category":"keying","description":"依据前景色与背景色的距离生成透明度。","aliases":["Inner/Outer Key","nova.effect.ae.innerouterkey"],"params":[{"id":"foregroundColor","label":"前景颜色","type":"color","default":"#FFEEE4C0"},{"id":"backgroundColor","label":"背景颜色","type":"color","default":"#FF2060C0"},{"id":"cleanup","label":"前景清理","type":"float","default":0.0,"min":-1.0,"max":1.0,"step":0.01},{"id":"edgeThin","label":"边缘收缩","type":"float","default":0.0,"min":-1.0,"max":1.0,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float4 foregroundColor; uniform float4 backgroundColor; uniform float cleanup; uniform float edgeThin;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float df=distance(float3(s.rgb),foregroundColor.rgb); float db=distance(float3(s.rgb),backgroundColor.rgb); float a=clamp(db/max(db+df,1e-5)+cleanup*0.3,0.0,1.0); float g=edgeThin>=0.0?1.0+edgeThin*2.0:1.0/(1.0-edgeThin*2.0); return half4(float3(s.rgb),s.a*pow(a,g)); }}""","cover_file":"nova-effect-ae-innerouterkey.png"},
 {"id":"nova-ae-iriswipe","name":"虹膜擦除（AE）","category":"transition","description":"以多边形虹膜从中心收缩或展开实现擦除。","aliases":["Iris Wipe","nova.effect.ae.iriswipe"],"params":[{"id":"completion","label":"完成度","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"irisPoints","label":"多边形边数","type":"float","default":6.0,"min":3.0,"max":32.0,"step":1.0},{"id":"centerX","label":"中心 X","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.001},{"id":"centerY","label":"中心 Y","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.001},{"id":"outerRadius","label":"外半径","type":"float","default":0.6,"min":0.0,"max":1.5,"step":0.01},{"id":"feather","label":"羽化","type":"float","default":0.0,"min":0.0,"max":0.2,"step":0.001}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float completion; uniform float irisPoints; uniform float centerX; uniform float centerY; uniform float outerRadius; uniform float feather;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 rel=(coord/size-float2(centerX,centerY))*float2(size.x/max(size.y,1.0),1.0); float d=length(rel); float n=clamp(irisPoints,3.0,32.0); float sector=6.2831853/n; float tm=mod(atan(rel.y,rel.x)+6.2831853,sector); float rb=outerRadius*cos(3.1415927/n)/cos(tm-0.5*sector); float r=rb*clamp(completion,0.0,1.0); float a=feather>0.0?1.0-smoothstep(r-feather,r+feather,d):step(d,r); return half4(float3(s.rgb),s.a*(1.0-a)); }}""","cover_file":"nova-effect-ae-iriswipe.png"},
 {"id":"nova-ae-leavecolor","name":"保留颜色（AE）","category":"color","description":"保留目标颜色附近的色彩，其余区域转为灰度。","aliases":["Leave Color","nova.effect.ae.leavecolor"],"params":[{"id":"colorToLeave","label":"保留颜色","type":"color","default":"#FFC04020"},{"id":"amountToDecolor","label":"去色程度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01},{"id":"tolerance","label":"颜色容差","type":"float","default":0.2,"min":0.0,"max":1.0,"step":0.01},{"id":"softness","label":"边缘柔和度","type":"float","default":0.1,"min":0.001,"max":1.0,"step":0.001},{"id":"match","label":"颜色匹配模式","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float4 colorToLeave; uniform float amountToDecolor; uniform float tolerance; uniform float softness; uniform float match;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float d=distance(float3(s.rgb),colorToLeave.rgb); float g=dot(float3(s.rgb),float3(0.299,0.587,0.114)); float m=smoothstep(tolerance,tolerance+softness,d)*amountToDecolor; return half4(mix(float3(s.rgb),float3(g),m),s.a); }}""","cover_file":"nova-effect-ae-leavecolor.png"},
 {"id":"nova-ae-median","name":"中值降噪（AE）","category":"noise","description":"以邻域采样抑制孤立噪点，支持两档半径。","aliases":["Median","nova.effect.ae.median"],"params":[{"id":"radius","label":"采样半径","type":"float","default":1.0,"min":1.0,"max":2.0,"step":1.0}],"sksl":f"""// {MARKER}: native SkSL approximate preview; CPU path uses exact per-channel median.
uniform shader image; uniform float2 size; uniform float radius;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float3 mn=float3(1.0),mx=float3(0.0),sum=float3(0.0); float n=0.0; for(int y=-2;y<=2;y++)for(int x=-2;x<=2;x++){{if(abs(float(x))>radius||abs(float(y))>radius)continue;float3 c=float3(image.eval(clamp(coord+float2(float(x),float(y)),float2(0.0),size)).rgb);mn=min(mn,c);mx=max(mx,c);sum+=c;n+=1.0;}} return half4(clamp(sum/max(n,1.0)*1.5-(mn+mx)*0.25,0.0,1.0),s.a); }}""","cover_file":"nova-effect-ae-median.png"},
 {"id":"nova-ae-noisehls","name":"HLS 彩色噪点（AE）","category":"noise","description":"在色相、亮度和饱和度空间加入可控颗粒噪点。","aliases":["Noise HLS","nova.effect.ae.noisehls"],"params":[{"id":"noiseHue","label":"色相噪点","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"noiseLightness","label":"亮度噪点","type":"float","default":0.1,"min":0.0,"max":1.0,"step":0.01},{"id":"noiseSaturation","label":"饱和度噪点","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"grainSize","label":"颗粒尺寸","type":"float","default":1.0,"min":0.5,"max":10.0,"step":0.1},{"id":"noisePhase","label":"噪点相位","type":"float","default":0.0,"min":0.0,"max":360.0,"step":1.0}],"sksl":f"""// {MARKER}: SkSL preview is a fast luma-noise approximation; CPU uses HSL channels.
uniform shader image; uniform float grainSize; uniform float noiseLightness; uniform float noisePhase;
float hashN(float2 p) {{return fract(sin(dot(p,float2(12.9898,78.233))+noisePhase)*43758.5453)*2.0-1.0;}}
half4 main(float2 coord) {{ half4 s=image.eval(coord); float n=hashN(floor(coord/max(grainSize,0.5))); return half4(clamp(float3(s.rgb)+n*noiseLightness*0.35,0.0,1.0),s.a); }}""","cover_file":"nova-effect-ae-noisehls.png"},
 {"id":"nova-ae-radialwipe","name":"径向擦除（AE）","category":"transition","description":"按角度逐步擦除画面，支持顺时针、逆时针与双向。","aliases":["Radial Wipe","nova.effect.ae.radialwipe"],"params":[{"id":"completion","label":"完成度","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.01},{"id":"startAngle","label":"起始角度","type":"float","default":0.0,"min":-360.0,"max":360.0,"step":1.0},{"id":"wipe","label":"擦除方向","type":"float","default":0.0,"min":0.0,"max":2.0,"step":1.0},{"id":"feather","label":"羽化角度","type":"float","default":0.0,"min":0.0,"max":30.0,"step":0.5},{"id":"centerX","label":"中心 X","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.001},{"id":"centerY","label":"中心 Y","type":"float","default":0.5,"min":0.0,"max":1.0,"step":0.001}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float completion; uniform float startAngle; uniform float wipe; uniform float feather; uniform float centerX; uniform float centerY;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 rel=(coord/size-float2(centerX,centerY))*float2(size.x/max(size.y,1.0),1.0); float a=mod(atan(rel.y,rel.x)-radians(startAngle)+7.8539816,6.2831853); float inv=6.2831853-a; float d=wipe<0.5?a:wipe<1.5?inv:min(a,inv); float cutoff=clamp(completion,0.0,1.0)*(wipe>1.5?3.1415927:6.2831853); float reveal=feather>0.0?1.0-smoothstep(cutoff-radians(feather),cutoff+radians(feather),d):step(d,cutoff); return half4(float3(s.rgb),s.a*(1.0-reveal)); }}""","cover_file":"nova-effect-ae-radialwipe.png"},
 {"id":"nova-ae-ramp","name":"渐变（AE）","category":"generate","description":"绘制线性或径向双颜色渐变，并可与原图混合。","aliases":["Ramp","nova.effect.ae.ramp"],"params":[{"id":"startPt","label":"起始点","type":"point","default":[0.0,0.0]},{"id":"endPt","label":"结束点","type":"point","default":[1.0,1.0]},{"id":"startColor","label":"起始颜色","type":"color","default":"#FF000000"},{"id":"endColor","label":"结束颜色","type":"color","default":"#FFFFFFFF"},{"id":"shape","label":"渐变形状","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},{"id":"scatter","label":"渐变散射","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01},{"id":"blend","label":"原图混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}],"sksl":f"""// {MARKER}: native SkSL port.
uniform shader image; uniform float2 size; uniform float2 startPt; uniform float2 endPt; uniform float4 startColor; uniform float4 endColor; uniform float shape; uniform float scatter; uniform float blend;
float hashN(float2 p) {{return fract(sin(dot(p,float2(123.34,456.21)))*43758.5453);}}
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 uv=coord/size; float2 d=endPt-startPt; float t=shape<0.5?dot(uv-startPt,d)/max(dot(d,d),1e-6):distance(uv,startPt)/max(length(d),1e-6); t=clamp(t+(hashN(coord)-0.5)*scatter*0.1,0.0,1.0); return half4(mix(mix(startColor.rgb,endColor.rgb,t),float3(s.rgb),blend),s.a); }}""","cover_file":"nova-effect-ae-ramp.png"},

  {"id":"nova-ultramotion-galaxy","name":"银河星云（Ultra Motion）","category":"generate","description":"生成可旋臂、旋涡和动态旋转的银河星云光效。","aliases":["Galaxy","nova.effect.ultramotion.galaxy"],"params":[{"id":"arms","label":"旋臂数量","type":"float","default":3.0,"min":1.0,"max":8.0,"step":1.0},{"id":"swirl","label":"旋涡强度","type":"float","default":4.0,"min":0.0,"max":12.0,"step":0.1},{"id":"speed","label":"动画速度","type":"float","default":0.15,"min":0.0,"max":2.0,"step":0.01},{"id":"blend","label":"叠加强度","type":"float","default":0.7,"min":0.0,"max":1.0,"step":0.01},{"id":"color","label":"星云颜色","type":"color","default":"#FFFF8844"}],"sksl":f"""// {MARKER}: native SkSL single-pass port.
uniform shader image; uniform float2 size; uniform float arms; uniform float swirl; uniform float speed; uniform float blend; uniform float4 color; uniform float time;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 p=coord/size-0.5; p.x*=size.x/max(size.y,1.0); float r=length(p); float a=atan(p.y,p.x); float t=time*speed; float spiral=0.5+0.5*cos(a*arms+r*swirl-t); float core=exp(-r*r*12.0); float arm=pow(max(spiral,0.0),4.0)*exp(-r*r*6.0)*0.8; float3 glow=color.rgb*color.a*(core+arm)+float3(core*0.6); return half4(mix(float3(s.rgb),float3(s.rgb)+glow,blend),s.a); }}""","cover_file":"nova-effect-ultramotion-galaxy.png"},
  {"id":"nova-ultramotion-neon-grid","name":"霓虹网格（Ultra Motion）","category":"stylize","description":"生成带滚动动画的透视霓虹网格叠加。","aliases":["Neon Grid","nova.effect.ultramotion.neon_grid"],"params":[{"id":"density","label":"网格密度","type":"float","default":20.0,"min":4.0,"max":60.0,"step":1.0},{"id":"speed","label":"滚动速度","type":"float","default":0.5,"min":-3.0,"max":3.0,"step":0.01},{"id":"thick","label":"线条粗细","type":"float","default":0.02,"min":0.002,"max":0.1,"step":0.001},{"id":"color","label":"霓虹颜色","type":"color","default":"#FFFFFF00"}],"sksl":f"""// {MARKER}: native SkSL single-pass port.
uniform shader image; uniform float2 size; uniform float density; uniform float speed; uniform float thick; uniform float4 color; uniform float time;
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 uv=coord/size; float2 g=float2(uv.x,uv.y*uv.y+time*speed*0.1)*density; float2 f=fract(g); float d=min(min(f.x,1.0-f.x),min(f.y,1.0-f.y)); float line=1.0-smoothstep(0.0,thick,d); return half4(clamp(float3(s.rgb)+color.rgb*color.a*line*0.9,0.0,1.0),max(s.a,line)); }}""","cover_file":"nova-effect-ultramotion-neon-grid.png"},
  {"id":"nova-ultramotion-neon-edges","name":"霓虹轮廓（Ultra Motion）","category":"stylize","description":"以八邻域边缘梯度生成内外两层霓虹发光轮廓。","aliases":["Neon Edges","nova.effect.ultramotion.neonedges"],"params":[{"id":"sens","label":"边缘灵敏度","type":"float","default":4.0,"min":0.5,"max":12.0,"step":0.1},{"id":"thickness","label":"描边厚度","type":"float","default":1.0,"min":0.5,"max":4.0,"step":0.1},{"id":"inner","label":"内侧发光颜色","type":"color","default":"#FFFFFFFF"},{"id":"outer","label":"外侧光晕颜色","type":"color","default":"#FFFF2899"},{"id":"dark","label":"暗色背景","type":"float","default":1.0,"min":0.0,"max":1.0,"step":1.0}],"sksl":f"""// {MARKER}: native SkSL eight-neighbour Sobel port.
uniform shader image; uniform float2 size; uniform float sens; uniform float thickness; uniform float4 inner; uniform float4 outer; uniform float dark;
float lum(float2 p) {{ float3 c=float3(image.eval(clamp(p,float2(0.0),size)).rgb); return dot(c,float3(0.2126,0.7152,0.0722)); }}
half4 main(float2 coord) {{ half4 s=image.eval(coord); float2 t=float2(thickness)/size; float tl=lum(coord+t*float2(-1.0,-1.0)); float tc=lum(coord+t*float2(0.0,-1.0)); float tr=lum(coord+t*float2(1.0,-1.0)); float ml=lum(coord+t*float2(-1.0,0.0)); float mr=lum(coord+t*float2(1.0,0.0)); float bl=lum(coord+t*float2(-1.0,1.0)); float bc=lum(coord+t*float2(0.0,1.0)); float br=lum(coord+t*float2(1.0,1.0)); float gx=-tl-2.0*ml-bl+tr+2.0*mr+br; float gy=-tl-2.0*tc-tr+bl+2.0*bc+br; float m=length(float2(gx,gy)); float e=clamp(m*sens,0.0,1.0); float h=clamp(m*sens*0.4,0.0,1.0); float3 base=dark>0.5?float3(0.0):float3(s.rgb); float3 c=base+outer.rgb*outer.a*h+inner.rgb*inner.a*e; return half4(clamp(c,0.0,1.0),s.a); }}""","cover_file":"nova-effect-ultramotion-neon-edges.png"},
])


EFFECTS.extend([
    {
        "id": "nova-crystallize",
        "name": "水晶拼贴",
        "category": "stylize",
        "description": "以 Voronoi 晶体分区重采样画面，可调整晶体尺寸、不规则度与边缘。",
        "aliases": ["Crystallize", "nova.effect.crystallize"],
        "params": [
            {"id": "cellSize", "label": "晶体尺寸", "type": "float", "default": 30.0, "min": 4.0, "max": 200.0, "step": 1.0},
            {"id": "irregularity", "label": "晶体不规则度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "edgeWidth", "label": "晶体边缘宽度", "type": "float", "default": 0.0, "min": 0.0, "max": 0.4, "step": 0.01},
            {"id": "edgeColor", "label": "晶体边缘颜色", "type": "color", "default": "#000000"},
        ],
        "sksl": f"""// {MARKER}: Voronoi crystal facets.
uniform shader image; uniform float2 size; uniform float cellSize; uniform float irregularity; uniform float edgeWidth; uniform float4 edgeColor;
float hashCell(float2 p) {{ return fract(sin(dot(p,float2(41.0,289.0)))*262144.0); }}
half4 main(float2 coord) {{
    float2 g=coord/max(cellSize,1.0); float2 id=floor(g); float2 f=fract(g);
    float best=1e5; float second=1e5; float2 nearest=float2(0.5);
    for(int y=-1;y<=1;y++) for(int x=-1;x<=1;x++) {{
        float2 cell=id+float2(float(x),float(y)); float h=hashCell(cell); float h2=fract(h*0.125+hashCell(cell+float2(17.0,31.0)));
        float2 seed=float2(float(x)+0.5+(h-0.5)*irregularity,float(y)+0.5+(h2-0.5)*irregularity);
        float d=distance(f,seed);
        if(d<best) {{ second=best; best=d; nearest=cell+seed; }} else if(d<second) {{ second=d; }}
    }}
    float seam=smoothstep(0.0,max(edgeWidth,0.0001),second-best);
    half4 src=image.eval(clamp(nearest*cellSize,float2(0.0),size));
    return half4(mix(edgeColor.rgb,float3(src.rgb),seam),src.a);
}}""",
        "cover_file": "nova-effect-crystallize.png",
    },
    {
        "id": "nova-dotmatrix",
        "name": "LED 点阵屏",
        "category": "stylize",
        "description": "将画面重绘为 RGB 子像素 LED 灯珠，可调点距、发光与面板颜色。",
        "aliases": ["Dot Matrix", "LED Matrix", "nova.effect.dotmatrix"],
        "params": [
            {"id": "ledSize", "label": "LED 灯珠尺寸", "type": "float", "default": 14.0, "min": 3.0, "max": 80.0, "step": 1.0},
            {"id": "gap", "label": "灯珠间距", "type": "float", "default": 0.25, "min": 0.0, "max": 0.8, "step": 0.01},
            {"id": "rgbSubpixels", "label": "RGB 子像素", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 1.0},
            {"id": "glowF", "label": "灯珠辉光", "type": "float", "default": 0.3, "min": 0.0, "max": 2.0, "step": 0.01},
            {"id": "panelColor", "label": "未点亮面板颜色", "type": "color", "default": "#07080C"},
        ],
        "sksl": f"""// {MARKER}: RGB sub-pixel LED panel.
uniform shader image; uniform float2 size; uniform float ledSize; uniform float gap; uniform float rgbSubpixels; uniform float glowF; uniform float4 panelColor;
half4 main(float2 coord) {{
    float2 grid=coord/max(ledSize,1.0); float2 cell=floor(grid); float2 local=fract(grid);
    float2 sampleCoord=(cell+0.5)*ledSize; half4 src=image.eval(clamp(sampleCoord,float2(0.0),size));
    float2 d=abs(local-0.5)*2.0; float dist=length(d); float lamp=1.0-smoothstep(1.0-gap,1.0,dist);
    float3 mask=float3(1.0); if(rgbSubpixels>0.5) {{ float sub=floor(local.x*3.0); mask=float3(1.0-step(0.5,sub),step(0.5,sub)*(1.0-step(1.5,sub)),step(1.5,sub)); }}
    float lum=dot(float3(src.rgb),float3(0.299,0.587,0.114)); lamp=clamp(lamp+lum*glowF*(1.0-lamp),0.0,1.0);
    return half4(mix(panelColor.rgb,float3(src.rgb)*mask*1.6,lamp),src.a);
}}""",
        "cover_file": "nova-effect-dotmatrix.png",
    },
    {
        "id": "nova-crt",
        "name": "CRT 复古显像管",
        "category": "stylize",
        "description": "模拟弧面显像管、RGB 色彩分离、扫描线、闪烁和屏幕暗角。",
        "aliases": ["CRT", "nova.effect.crt"],
        "params": [
            {"id": "scanlines", "label": "扫描线数量", "type": "float", "default": 240.0, "min": 20.0, "max": 900.0, "step": 1.0},
            {"id": "scanDepth", "label": "扫描线强度", "type": "float", "default": 0.35, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "curvature", "label": "屏幕弯曲", "type": "float", "default": 0.12, "min": 0.0, "max": 0.6, "step": 0.01},
            {"id": "bleed", "label": "RGB 色彩偏移", "type": "float", "default": 1.5, "min": 0.0, "max": 10.0, "step": 0.1},
            {"id": "flicker", "label": "同步闪烁", "type": "float", "default": 0.04, "min": 0.0, "max": 0.3, "step": 0.01},
            {"id": "vignette", "label": "屏幕暗角", "type": "float", "default": 0.35, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: curved CRT with scanlines and RGB channel separation.
uniform shader image; uniform float2 size; uniform float time; uniform float scanlines; uniform float scanDepth; uniform float curvature; uniform float bleed; uniform float flicker; uniform float vignette;
half4 main(float2 coord) {{
    float2 uv=coord/size; float2 p=uv*2.0-1.0;
    float2 warped=p+float2(p.x*p.y*p.y,p.y*p.x*p.x)*curvature; float2 q=warped*0.5+0.5;
    if(any(lessThan(q,float2(0.0)))||any(greaterThan(q,float2(1.0)))) return half4(0.0,0.0,0.0,1.0);
    float2 at=q*size; half4 src=image.eval(at);
    float r=image.eval(clamp(at+float2(bleed,0.0),float2(0.0),size)).r;
    float b=image.eval(clamp(at-float2(bleed,0.0),float2(0.0),size)).b;
    float line=1.0-scanDepth*(0.5+0.5*sin(q.y*scanlines*3.14159265))*0.5;
    float flick=1.0-flicker*(0.5+0.5*sin(time*47.0));
    float v=1.0-vignette*smoothstep(0.6,1.6,length(float2(p.x*size.x/max(size.y,1.0),p.y)));
    return half4(clamp(float3(r,src.g,b)*line*flick*v,0.0,1.0),src.a);
}}""",
        "cover_file": "nova-effect-crt.png",
    },
    {
        "id": "nova-ascii-art",
        "name": "ASCII 字符画",
        "category": "stylize",
        "description": "以亮度量化的圆点网格构建终端字符画风格。",
        "aliases": ["ASCII Art", "nova.effect.ascii-art"],
        "params": [
            {"id": "cellSize", "label": "字符格尺寸", "type": "float", "default": 10.0, "min": 4.0, "max": 32.0, "step": 1.0},
            {"id": "levels", "label": "明暗密度级数", "type": "float", "default": 5.0, "min": 2.0, "max": 8.0, "step": 1.0},
            {"id": "inkColor", "label": "字符颜色", "type": "color", "default": "#FF00FFFF"},
            {"id": "bgColor", "label": "背景颜色", "type": "color", "default": "#001100FF"},
            {"id": "useImageColor", "label": "保留原图颜色", "type": "float", "default": 0.0, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova ASCII Art contract.
uniform shader image; uniform float2 size; uniform float cellSize; uniform float levels; uniform float4 inkColor; uniform float4 bgColor; uniform float useImageColor;
half4 main(float2 coord) {{
    float2 grid = size / max(cellSize, 1.0);
    float2 cell = floor(coord / max(cellSize, 1.0));
    float2 local = fract(coord / max(cellSize, 1.0)) - 0.5;
    float2 center = (cell + 0.5) / grid * size;
    half4 src = image.eval(center);
    float lum = dot(float3(src.rgb), float3(0.2126, 0.7152, 0.0722));
    float n = clamp(floor(levels + 0.5), 2.0, 8.0);
    float q = clamp(floor(lum * n) / (n - 1.0), 0.0, 1.0);
    float radius = q * 0.5;
    float mark = 1.0 - smoothstep(radius - 0.05, radius + 0.05, length(local));
    float3 ink = mix(inkColor.rgb, float3(src.rgb), clamp(useImageColor, 0.0, 1.0));
    return half4(mix(bgColor.rgb, ink, mark), mix(bgColor.a, inkColor.a, mark));
}}
""",
        "cover_file": "nova-effect-ascii-art.png",
    },
    {
        "id": "nova-pointillism",
        "name": "印象派点彩",
        "category": "stylize",
        "description": "将每个网格单元绘制为按图像亮度控制半径的彩色圆点。",
        "aliases": ["Pointillism", "nova.effect.pointillism"],
        "params": [
            {"id": "dotSize", "label": "画笔点尺寸", "type": "float", "default": 10.0, "min": 2.0, "max": 40.0, "step": 0.5},
            {"id": "radius", "label": "点半径", "type": "float", "default": 0.75, "min": 0.1, "max": 1.2, "step": 0.01},
            {"id": "softness", "label": "边缘柔和度", "type": "float", "default": 0.15, "min": 0.0, "max": 0.5, "step": 0.01},
            {"id": "paperColor", "label": "画纸颜色", "type": "color", "default": "#F5F0E0FF"},
            {"id": "paperAlpha", "label": "画纸不透明度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova Pointillism contract.
uniform shader image; uniform float2 size; uniform float dotSize; uniform float radius; uniform float softness; uniform float4 paperColor; uniform float paperAlpha;
half4 main(float2 coord) {{
    half4 original = image.eval(coord);
    float2 grid = size / max(dotSize, 1.0);
    float2 cell = floor(coord / max(dotSize, 1.0));
    float2 local = fract(coord / max(dotSize, 1.0)) - 0.5;
    half4 dotColor = image.eval((cell + 0.5) / grid * size);
    float lum = dot(float3(dotColor.rgb), float3(0.2126, 0.7152, 0.0722));
    float r = lum * radius * 0.5;
    float softnessPx = max(softness * 0.25, 0.0001);
    float mark = 1.0 - smoothstep(r - softnessPx, r + softnessPx, length(local));
    half4 paper = mix(original, half4(paperColor.rgb, 1.0), clamp(paperAlpha * paperColor.a, 0.0, 1.0));
    return mix(paper, half4(dotColor.rgb, 1.0), mark);
}}
""",
        "cover_file": "nova-effect-pointillism.png",
    },
    {
        "id": "nova-hexagons",
        "name": "蜂巢六边形",
        "category": "stylize",
        "description": "按旋转的六边形网格对图像取样，并可添加单元边缘。",
        "aliases": ["Hexagons", "nova.effect.hexagons"],
        "params": [
            {"id": "cellSize", "label": "六边形尺寸", "type": "float", "default": 40.0, "min": 6.0, "max": 200.0, "step": 1.0},
            {"id": "rotation", "label": "网格旋转", "type": "float", "default": 0.0, "min": -180.0, "max": 180.0, "step": 1.0},
            {"id": "edgeWidth", "label": "边缘宽度", "type": "float", "default": 0.05, "min": 0.0, "max": 0.4, "step": 0.005},
            {"id": "edgeColor", "label": "边缘颜色", "type": "color", "default": "#000000FF"},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova hexagonal tiling contract.
uniform shader image; uniform float2 size; uniform float cellSize; uniform float rotation; uniform float edgeWidth; uniform float4 edgeColor;
half4 main(float2 coord) {{
    float2 halfSize = size * 0.5;
    float a = radians(rotation); float cs = cos(a); float sn = sin(a);
    float2 p = float2(cs*(coord.x-halfSize.x)-sn*(coord.y-halfSize.y), sn*(coord.x-halfSize.x)+cs*(coord.y-halfSize.y))+halfSize;
    float s = max(cellSize, 2.0);
    float2 stepSize = float2(s, s*1.7320508);
    float2 ca = (floor(p/stepSize)+0.5)*stepSize;
    float2 q = p-stepSize*0.5;
    float2 cb = (floor(q/stepSize)+0.5)*stepSize+stepSize*0.5;
    float da = length(p-ca); float db = length(p-cb);
    float2 center = da < db ? ca : cb;
    float2 reverse = float2(cs*(center.x-halfSize.x)+sn*(center.y-halfSize.y), -sn*(center.x-halfSize.x)+cs*(center.y-halfSize.y))+halfSize;
    half4 hex = image.eval(clamp(reverse, float2(0.0), size));
    float edge = edgeWidth > 0.0 ? smoothstep(0.0, max(edgeWidth,0.001)*s, abs(da-db)) : 1.0;
    return half4(mix(edgeColor.rgb, float3(hex.rgb), edge), hex.a);
}}
""",
        "cover_file": "nova-effect-hexagons.png",
    },
    {
        "id": "nova-hologram",
        "name": "全息投影",
        "category": "stylize",
        "description": "叠加青色扫描线、随机闪烁、横向干扰带和 Sobel 轮廓发光。",
        "aliases": ["Hologram", "nova.effect.hologram"],
        "params": [
            {"id": "hologramColor", "label": "全息光颜色", "type": "color", "default": "#66DDFFFF"},
            {"id": "scanlineDensity", "label": "扫描线密度", "type": "float", "default": 200.0, "min": 20.0, "max": 800.0, "step": 5.0},
            {"id": "scanlineStrength", "label": "扫描线强度", "type": "float", "default": 0.6, "min": 0.0, "max": 1.0, "step": 0.02},
            {"id": "flickerStrength", "label": "闪烁强度", "type": "float", "default": 0.15, "min": 0.0, "max": 0.6, "step": 0.01},
            {"id": "interferenceSpeed", "label": "干扰速度", "type": "float", "default": 0.4, "min": 0.0, "max": 3.0, "step": 0.05},
            {"id": "edgeStrength", "label": "轮廓发光强度", "type": "float", "default": 2.0, "min": 0.0, "max": 6.0, "step": 0.1},
            {"id": "darken", "label": "背景压暗", "type": "float", "default": 0.7, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "seed", "label": "随机种子", "type": "float", "default": 0.0, "min": 0.0, "max": 99.0, "step": 1.0},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova hologram contract.
uniform shader image; uniform float2 size; uniform float time; uniform float4 hologramColor; uniform float scanlineDensity; uniform float scanlineStrength; uniform float flickerStrength; uniform float interferenceSpeed; uniform float edgeStrength; uniform float darken; uniform float seed;
float hashHolo(float x) {{ return fract(sin(x*127.1+seed*13.7)*43758.5453); }}
float lumaHolo(float3 c) {{ return dot(c,float3(0.2126,0.7152,0.0722)); }}
float sobelHolo(float2 p) {{
    float2 px=1.0/max(size,float2(1.0));
    float tl=lumaHolo(float3(image.eval(p+float2(-px.x,px.y)).rgb));
    float t=lumaHolo(float3(image.eval(p+float2(0.0,px.y)).rgb));
    float tr=lumaHolo(float3(image.eval(p+float2(px.x,px.y)).rgb));
    float l=lumaHolo(float3(image.eval(p+float2(-px.x,0.0)).rgb));
    float r=lumaHolo(float3(image.eval(p+float2(px.x,0.0)).rgb));
    float bl=lumaHolo(float3(image.eval(p+float2(-px.x,-px.y)).rgb));
    float b=lumaHolo(float3(image.eval(p+float2(0.0,-px.y)).rgb));
    float br=lumaHolo(float3(image.eval(p+float2(px.x,-px.y)).rgb));
    float gx=-tl-2.0*l-bl+tr+2.0*r+br; float gy=-tl-2.0*t-tr+bl+2.0*b+br;
    return length(float2(gx,gy));
}}
half4 main(float2 coord) {{
    half4 src=image.eval(coord); float2 uv=coord/max(size,float2(1.0));
    float lum=lumaHolo(float3(src.rgb)); float3 mono=hologramColor.rgb*lum;
    float scan= mix(1.0,0.5+0.5*sin(uv.y*scanlineDensity),scanlineStrength);
    float frame=floor(time*15.0); float flick=1.0+(hashHolo(frame)-0.5)*flickerStrength*2.0;
    float band=sin(uv.y*8.0-time*interferenceSpeed*6.0); float weight=smoothstep(0.7,1.0,band);
    mono*=scan*flick*mix(1.0,1.4,weight); mono+=hologramColor.rgb*sobelHolo(coord)*edgeStrength;
    float3 bg=mix(float3(src.rgb),float3(0.0),darken);
    return half4(clamp(bg+mono*hologramColor.a,0.0,1.0),src.a);
}}
""",
        "cover_file": "nova-effect-hologram.png",
    },
    {
        "id": "nova-neon-outline",
        "name": "霓虹轮廓",
        "category": "stylize",
        "description": "以 Sobel 边缘生成霓虹灯管和外围彩色光晕。",
        "aliases": ["Neon Outline", "nova.effect.neon-outline"],
        "params": [
            {"id": "tubeColor", "label": "霓虹灯管颜色", "type": "color", "default": "#FF55DDFF"},
            {"id": "edgeStrength", "label": "边缘强度", "type": "float", "default": 2.0, "min": 0.1, "max": 8.0, "step": 0.1},
            {"id": "haloRadius", "label": "光晕半径", "type": "float", "default": 8.0, "min": 0.0, "max": 40.0, "step": 0.5},
            {"id": "haloStrength", "label": "光晕强度", "type": "float", "default": 1.5, "min": 0.0, "max": 4.0, "step": 0.05},
            {"id": "darken", "label": "背景压暗", "type": "float", "default": 0.7, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova neon-outline contract.
uniform shader image; uniform float2 size; uniform float4 tubeColor; uniform float edgeStrength; uniform float haloRadius; uniform float haloStrength; uniform float darken;
float neonLuma(float3 c) {{ return dot(c,float3(0.2126,0.7152,0.0722)); }}
float neonSobel(float2 p) {{
    float2 px=1.0/max(size,float2(1.0));
    float tl=neonLuma(float3(image.eval(p+float2(-px.x,px.y)).rgb));
    float t=neonLuma(float3(image.eval(p+float2(0.0,px.y)).rgb));
    float tr=neonLuma(float3(image.eval(p+float2(px.x,px.y)).rgb));
    float l=neonLuma(float3(image.eval(p+float2(-px.x,0.0)).rgb));
    float r=neonLuma(float3(image.eval(p+float2(px.x,0.0)).rgb));
    float bl=neonLuma(float3(image.eval(p+float2(-px.x,-px.y)).rgb));
    float b=neonLuma(float3(image.eval(p+float2(0.0,-px.y)).rgb));
    float br=neonLuma(float3(image.eval(p+float2(px.x,-px.y)).rgb));
    float gx=-tl-2.0*l-bl+tr+2.0*r+br; float gy=-tl-2.0*t-tr+bl+2.0*b+br;
    return length(float2(gx,gy));
}}
half4 main(float2 coord) {{
    half4 src=image.eval(coord); float edge=clamp(neonSobel(coord)*edgeStrength,0.0,1.0);
    float halo=0.0; float2 px=1.0/max(size,float2(1.0));
    for(int i=0;i<8;i++) {{ float a=6.2831853*float(i)/8.0; halo+=neonSobel(coord+float2(cos(a),sin(a))*haloRadius*px)*edgeStrength; }}
    halo=clamp(halo/8.0,0.0,1.0)*haloStrength;
    float3 bg=mix(float3(src.rgb),float3(0.0),darken);
    return half4(clamp(bg+tubeColor.rgb*(edge+halo),0.0,1.0),src.a);
}}
""",
        "cover_file": "nova-effect-neon-outline.png",
    },
    {
        "id": "nova-cross-hatch",
        "name": "交叉排线",
        "category": "stylize",
        "description": "根据亮度叠加四个方向的交叉铅笔线条。",
        "aliases": ["Cross Hatch", "nova.effect.cross-hatch"],
        "params": [
            {"id": "paperColor", "label": "画纸颜色", "type": "color", "default": "#F5F0E0FF"},
            {"id": "inkColor", "label": "线条颜色", "type": "color", "default": "#1A1A1AFF"},
            {"id": "density", "label": "线条密度", "type": "float", "default": 50.0, "min": 10.0, "max": 200.0, "step": 1.0},
            {"id": "thickness", "label": "线条粗细", "type": "float", "default": 0.7, "min": 0.1, "max": 2.0, "step": 0.05},
            {"id": "strength", "label": "原图混合强度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova cross-hatch contract.
uniform shader image; uniform float2 size; uniform float density; uniform float thickness; uniform float strength; uniform float4 paperColor; uniform float4 inkColor;
float hatchLine(float2 p,float degrees) {{ float a=radians(degrees); float axis=p.x*cos(a)-p.y*sin(a); return smoothstep(0.95-0.05*thickness,1.0,sin(density*axis)); }}
half4 main(float2 coord) {{
    half4 src=image.eval(coord); float l=dot(float3(src.rgb),float3(0.2126,0.7152,0.0722));
    float2 p=coord/max(size.y,1.0);
    float hatch=0.0;
    if(l<0.75) hatch=max(hatch,hatchLine(p,0.0));
    if(l<0.55) hatch=max(hatch,hatchLine(p,45.0));
    if(l<0.35) hatch=max(hatch,hatchLine(p,90.0));
    if(l<0.15) hatch=max(hatch,hatchLine(p,135.0));
    float3 drawing=mix(paperColor.rgb,inkColor.rgb,hatch);
    return half4(mix(float3(src.rgb),drawing,strength),src.a);
}}
""",
        "cover_file": "nova-effect-cross-hatch.png",
    },
    {
        "id": "nova-oil-paint",
        "name": "油画笔触（Kuwahara）",
        "category": "stylize",
        "description": "选择局部亮度方差最低的象限均值，形成保边缘的油画色块。",
        "aliases": ["Oil Paint", "Kuwahara", "nova.effect.oil-paint"],
        "params": [
            {"id": "radius", "label": "笔触半径", "type": "float", "default": 4.0, "min": 1.0, "max": 12.0, "step": 0.5},
            {"id": "strength", "label": "效果混合强度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova Kuwahara oil-paint contract.
uniform shader image; uniform float2 size; uniform float radius; uniform float strength;
float oilLuma(float3 c) {{ return dot(c,float3(0.2126,0.7152,0.0722)); }}
float4 oilQuadrant(float2 coord,float2 step,int ox,int oy) {{
    float3 sum=0.0; float sumL=0.0; float sumL2=0.0;
    for(int y=0;y<3;y++) for(int x=0;x<3;x++) {{
        float3 c=float3(image.eval(coord+float2(float(ox+x),float(oy+y))*step).rgb);
        sum+=c; float L=oilLuma(c); sumL+=L; sumL2+=L*L;
    }}
    float mean=sumL/9.0; return float4(sum/9.0,sumL2/9.0-mean*mean);
}}
half4 main(float2 coord) {{
    half4 original=image.eval(coord); float2 step=radius/max(size,float2(1.0))/3.0;
    float4 tl=oilQuadrant(coord,step,-3,-3); float4 tr=oilQuadrant(coord,step,1,-3);
    float4 bl=oilQuadrant(coord,step,-3,1); float4 br=oilQuadrant(coord,step,1,1);
    float3 chosen=tl.rgb; float variance=tl.a;
    if(tr.a<variance) {{ chosen=tr.rgb; variance=tr.a; }}
    if(bl.a<variance) {{ chosen=bl.rgb; variance=bl.a; }}
    if(br.a<variance) {{ chosen=br.rgb; variance=br.a; }}
    return half4(mix(float3(original.rgb),chosen,strength),original.a);
}}
""",
        "cover_file": "nova-effect-oil-paint.png",
    },
    {
        "id": "nova-digital-glitch",
        "name": "数字故障",
        "category": "stylize",
        "description": "量化时间后随机错位横向切片，并分离 RGB 颜色通道。",
        "aliases": ["Digital Glitch", "nova.effect.glitch"],
        "params": [
            {"id": "amount", "label": "切片位移量", "type": "float", "default": 0.5, "min": 0.0, "max": 3.0, "step": 0.01},
            {"id": "blockCount", "label": "横向切片数量", "type": "float", "default": 24.0, "min": 2.0, "max": 120.0, "step": 1.0},
            {"id": "density", "label": "受影响切片比例", "type": "float", "default": 0.35, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "rate", "label": "故障刷新速度", "type": "float", "default": 12.0, "min": 0.5, "max": 60.0, "step": 0.5},
            {"id": "separation", "label": "RGB 通道分离", "type": "float", "default": 1.0, "min": 0.0, "max": 8.0, "step": 0.05},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova digital-glitch contract.
uniform shader image; uniform float2 size; uniform float time; uniform float amount; uniform float blockCount; uniform float density; uniform float rate; uniform float separation;
float glitchHash(float n) {{ return fract(sin(n*12.9898)*43758.5453); }}
half4 main(float2 coord) {{
    float2 uv=coord/max(size,float2(1.0)); float row=floor(uv.y*max(blockCount,1.0));
    float tick=floor(time*max(rate,0.01)); float seed=glitchHash(row*1.7+tick*17.3);
    float active=seed>=1.0-density?1.0:0.0;
    float shift=(glitchHash(seed*7.13)-0.5)*amount*0.2*active; float split=separation*0.004*active;
    float2 base=clamp((uv+float2(shift,0.0))*size,float2(0.0),size);
    float r=image.eval(clamp(base+float2(split*size.x,0.0),float2(0.0),size)).r;
    float g=image.eval(base).g; float b=image.eval(clamp(base-float2(split*size.x,0.0),float2(0.0),size)).b;
    return half4(r,g,b,image.eval(base).a);
}}
""",
        "cover_file": "nova-effect-glitch.png",
    },
    {
        "id": "nova-pixelate",
        "name": "像素马赛克",
        "category": "stylize",
        "description": "将画面重采样为方块、圆形或菱形像素单元。",
        "aliases": ["Pixelate", "nova.effect.pixelate"],
        "params": [
            {"id": "blockSize", "label": "像素块尺寸", "type": "float", "default": 24.0, "min": 2.0, "max": 200.0, "step": 1.0},
            {"id": "mode", "label": "像素块形状", "type": "float", "default": 0.0, "min": 0.0, "max": 2.0, "step": 1.0},
            {"id": "gap", "label": "像素间距", "type": "float", "default": 0.0, "min": 0.0, "max": 0.5, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova pixelate contract.
uniform shader image; uniform float2 size; uniform float blockSize; uniform float mode; uniform float gap;
half4 main(float2 coord) {{
    float2 blocks=max(floor(size/max(blockSize,1.0)),float2(1.0));
    float2 cell=floor(coord/size*blocks); float2 center=(cell+0.5)/blocks*size;
    float2 local=(fract(coord/size*blocks)-0.5)*2.0;
    float limit=1.0-gap; float mask=1.0;
    if(mode>0.5&&mode<1.5) mask=1.0-smoothstep(limit-0.15,limit,length(local));
    else if(mode>=1.5) mask=1.0-smoothstep(limit-0.15,limit,abs(local.x)+abs(local.y));
    else if(gap>0.0) mask=1.0-smoothstep(limit-0.05,limit,max(abs(local.x),abs(local.y)));
    half4 c=image.eval(center); return half4(c.rgb,c.a*mask);
}}
""",
        "cover_file": "nova-effect-pixelate.png",
    },
    {
        "id": "nova-posterize",
        "name": "色调分离",
        "category": "stylize",
        "description": "减少颜色阶数，支持逐 RGB 通道或保持色相的亮度量化。",
        "aliases": ["Posterize", "nova.effect.posterize"],
        "params": [
            {"id": "levels", "label": "颜色层级", "type": "float", "default": 6.0, "min": 2.0, "max": 32.0, "step": 1.0},
            {"id": "perChannel", "label": "逐通道量化", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 1.0},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova posterize contract.
uniform shader image; uniform float levels; uniform float perChannel;
half4 main(float2 coord) {{
    half4 src=image.eval(coord); float n=max(floor(levels+0.5),2.0); float3 c=float3(src.rgb); float3 q;
    if(perChannel>0.5) q=floor(c*n)/max(n-1.0,1.0);
    else {{ float l=dot(c,float3(0.299,0.587,0.114)); float stepped=floor(l*n)/max(n-1.0,1.0); q=l>0.0?c*(stepped/l):c; }}
    return half4(clamp(q,0.0,1.0),src.a);
}}
""",
        "cover_file": "nova-effect-posterize.png",
    },
    {
        "id": "nova-bcc-pin-art-3d",
        "name": "三维针阵浮雕",
        "category": "3d",
        "description": "以原图亮度控制针阵高度，形成可调密度和颜色的针幕浮雕。",
        "aliases": ["3D Pin Art", "Pin Art 3D", "nova.effect.bccpinart3d"],
        "params": [
            {"id": "density", "label": "针阵密度", "type": "float", "default": 60.0, "min": 10.0, "max": 300.0, "step": 1.0},
            {"id": "pinSize", "label": "针体尺寸", "type": "float", "default": 0.7, "min": 0.1, "max": 1.0, "step": 0.01},
            {"id": "heightKick", "label": "高度起伏", "type": "float", "default": 0.3, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "bgColor", "label": "背景颜色", "type": "color", "default": "#101010FF"},
            {"id": "pinTint", "label": "针体颜色", "type": "color", "default": "#FFFFFFFF"},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied approximate pin-art image-stage contract.
uniform shader image; uniform float2 size; uniform float density; uniform float pinSize; uniform float heightKick; uniform float4 bgColor; uniform float4 pinTint;
half4 main(float2 coord) {{
    float aspect=size.x/max(size.y,1.0);
    float2 grid=coord/max(size.y,1.0)*density*float2(aspect,1.0);
    float2 cell=floor(grid)+0.5;
    float2 centerUv=cell/(density*float2(aspect,1.0));
    half4 src=image.eval(centerUv*size);
    float3 pin=float3(src.rgb)*pinTint.rgb;
    float l=dot(pin,float3(0.299,0.587,0.114));
    float2 pinCenter=cell+float2(0.0,-heightKick*l*0.4);
    float d=length(grid-pinCenter);
    float radius=pinSize*0.45;
    float mask=1.0-smoothstep(radius,radius+0.05,d);
    return half4(mix(bgColor.rgb,pin,mask),1.0);
}}
""",
        "cover_file": "nova-effect-bcc-pin-art-3d.png",
    },
    {
        "id": "nova-ultramotion-hyperspace-3d",
        "name": "三维超空间跃迁",
        "category": "stylize",
        "description": "多层星点由中心向外飞驰，模拟科幻跃迁速度线。",
        "aliases": ["Hyperspace 3D", "nova.effect.ultramotion.hyperspace_3d"],
        "params": [
            {"id": "speed", "label": "跃迁速度", "type": "float", "default": 2.0, "min": 0.0, "max": 10.0, "step": 0.1},
            {"id": "density", "label": "星流密度", "type": "float", "default": 200.0, "min": 50.0, "max": 800.0, "step": 10.0},
            {"id": "intensity", "label": "星光强度", "type": "float", "default": 1.3, "min": 0.0, "max": 3.0, "step": 0.05},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova hyperspace fragment effect.
uniform shader image; uniform float2 size; uniform float time; uniform float speed; uniform float density; uniform float intensity;
float h12(float2 p) {{ return fract(sin(dot(p,float2(12.9898,78.233)))*43758.5453); }}
half4 main(float2 coord) {{
    float2 uv=coord/max(size,float2(1.0))-0.5; half4 src=image.eval(coord);
    float r=length(uv); float a=atan(uv.y,uv.x); float t=time*speed; float acc=0.0;
    for(int i=0;i<6;i++) {{
        float fi=float(i); float z=fract(fi*0.17+t*0.1+fi); float radius=z*1.2;
        float sang=h12(float2(floor(a*density*0.1),fi));
        float distance=abs(radius-r);
        float trail=exp(-distance*30.0*(1.0-z+0.1))*step(0.5,sang)*(1.0-z);
        acc+=trail;
    }}
    return half4(clamp(float3(src.rgb)+float3(acc*intensity),0.0,1.0),src.a);
}}
""",
        "cover_file": "nova-effect-hyperspace-3d.png",
    },
    {
        "id": "nova-ultramotion-rotate-3d",
        "name": "三维透视旋转",
        "category": "3d",
        "description": "以 Y 轴角度和透视强度进行实时图层透视变换。",
        "aliases": ["3D Rotate", "nova.effect.ultramotion.rotate_3d"],
        "params": [
            {"id": "angleY", "label": "Y 轴旋转", "type": "float", "default": 0.5, "min": -1.4, "max": 1.4, "step": 0.01},
            {"id": "perspective", "label": "透视强度", "type": "float", "default": 0.3, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied perspective Y-rotation shader.
uniform shader image; uniform float2 size; uniform float angleY; uniform float perspective;
half4 main(float2 coord) {{
    float2 uv=coord/max(size,float2(1.0))-0.5;
    float ca=cos(angleY); float sa=sin(angleY); float z=sa*uv.x;
    float persp=1.0/(1.0+z*perspective);
    float x=(ca*uv.x)*persp; float y=uv.y*persp; float2 sampleUv=float2(x,y)+0.5;
    if(any(lessThan(sampleUv,float2(0.0)))||any(greaterThan(sampleUv,float2(1.0)))) return half4(0.0);
    return image.eval(sampleUv*size);
}}
""",
        "cover_file": "nova-effect-rotate-3d.png",
    },
    {
        "id": "nova-ultramotion-low-poly-triangulate",
        "name": "低多边形三角拼贴",
        "category": "stylize",
        "description": "以三角网格对画面进行低多边形分区取样。",
        "aliases": ["Low Poly Triangulate", "nova.effect.ultramotion.low_poly_triangulate"],
        "params": [{"id":"scale","label":"三角网格密度","type":"float","default":30.0,"min":5.0,"max":100.0,"step":1.0}],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Nova low-poly triangulation shader.
uniform shader image; uniform float2 size; uniform float scale;
half4 main(float2 coord) {{
    float2 uv=coord/max(size,float2(1.0)); float2 p=uv*scale; float2 ip=floor(p); float2 fp=fract(p);
    float2 tri=fp.x+fp.y<1.0?(ip+float2(0.33,0.33))/scale:(ip+float2(0.67,0.67))/scale;
    return image.eval(clamp(tri*size,float2(0.0),size));
}}
""",
        "cover_file": "nova-effect-low-poly-triangulate.png",
    },
    {
        "id": "nova-ultramotion-oil-painting",
        "name": "油画笔触（Ultra Motion）",
        "category": "stylize",
        "description": "通过四象限色彩方差选择，生成方形笔触油画效果。",
        "aliases": ["Oil Painting", "nova.effect.ultramotion.oil_painting"],
        "params": [{"id":"radius","label":"笔触半径","type":"float","default":4.0,"min":1.0,"max":8.0,"step":1.0}],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied simplified Kuwahara filter.
uniform shader image; uniform float2 size; uniform float radius;
float4 oilQ(float2 coord,float2 texel,int qx,int qy) {{
    float3 sum=0.0; float3 sumSq=0.0; float count=0.0; int r=int(radius);
    for(int x=0;x<=8;x++) {{ if(x>r) break; for(int y=0;y<=8;y++) {{ if(y>r) break;
        float3 c=float3(image.eval(coord+float2(float(x*qx),float(y*qy))*texel).rgb);
        sum+=c; sumSq+=c*c; count+=1.0;
    }} }}
    float3 mean=sum/max(count,1.0); float3 variance=sumSq/max(count,1.0)-mean*mean;
    return float4(mean,variance.r+variance.g+variance.b);
}}
half4 main(float2 coord) {{
    float2 texel=1.0/max(size,float2(1.0));
    float4 a=oilQ(coord,texel,-1,-1); float4 b=oilQ(coord,texel,1,-1);
    float4 c=oilQ(coord,texel,-1,1); float4 d=oilQ(coord,texel,1,1);
    float3 result=a.rgb; float best=a.a;
    if(b.a<best) {{best=b.a;result=b.rgb;}}
    if(c.a<best) {{best=c.a;result=c.rgb;}}
    if(d.a<best) {{result=d.rgb;}}
    return half4(result,image.eval(coord).a);
}}
""",
        "cover_file": "nova-effect-oil-painting.png",
    },
    {
        "id": "nova-ultramotion-bayerdither",
        "name": "Bayer 有序抖动",
        "category": "stylize",
        "description": "使用 4×4 Bayer 阈值矩阵生成复古 8-bit 有序抖动。",
        "aliases": ["Bayer Dithering", "nova.effect.ultramotion.bayerdither"],
        "params": [
            {"id":"levels","label":"色彩层级","type":"float","default":4.0,"min":2.0,"max":16.0,"step":1.0},
            {"id":"scale","label":"抖动网格尺寸","type":"float","default":2.0,"min":1.0,"max":12.0,"step":0.5},
            {"id":"strength","label":"抖动强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied 4x4 Bayer matrix dither.
uniform shader image; uniform float2 size; uniform float levels; uniform float scale; uniform float strength;
float bayer4(int i) {{
    if(i==0)return 0.0/16.0; if(i==1)return 8.0/16.0; if(i==2)return 2.0/16.0; if(i==3)return 10.0/16.0;
    if(i==4)return 12.0/16.0; if(i==5)return 4.0/16.0; if(i==6)return 14.0/16.0; if(i==7)return 6.0/16.0;
    if(i==8)return 3.0/16.0; if(i==9)return 11.0/16.0; if(i==10)return 1.0/16.0; if(i==11)return 9.0/16.0;
    if(i==12)return 15.0/16.0; if(i==13)return 7.0/16.0; if(i==14)return 13.0/16.0; return 5.0/16.0;
}}
half4 main(float2 coord) {{
    half4 src=image.eval(coord); float2 p=floor(coord/max(scale,1.0));
    int ix=int(mod(p.x,4.0)); int iy=int(mod(p.y,4.0)); float t=bayer4(iy*4+ix)-0.5;
    float n=max(floor(levels+0.5)-1.0,1.0);
    float3 q=floor(float3(src.rgb)*n+t*strength+0.5)/n;
    return half4(q,src.a);
}}
""",
        "cover_file": "nova-effect-bayer-dither.png",
    },
    {
        "id": "nova-ultramotion-halftoneplus",
        "name": "旋转网点印刷",
        "category": "stylize",
        "description": "按亮度变化绘制旋转网格网点，支持颜色和边缘柔和度。",
        "aliases": ["Halftone Plus", "nova.effect.ultramotion.halftoneplus"],
        "params": [
            {"id":"dotSize","label":"网点尺寸","type":"float","default":6.0,"min":2.0,"max":30.0,"step":0.5},
            {"id":"angle","label":"网格角度","type":"float","default":30.0,"min":0.0,"max":90.0,"step":1.0},
            {"id":"softness","label":"网点柔和度","type":"float","default":0.15,"min":0.0,"max":0.5,"step":0.01},
            {"id":"dotColor","label":"网点颜色","type":"color","default":"#000000FF"},
            {"id":"bgColor","label":"背景颜色","type":"color","default":"#FFFFFFFF"},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied rotated halftone grid.
uniform shader image; uniform float2 size; uniform float dotSize; uniform float angle; uniform float softness; uniform float4 dotColor; uniform float4 bgColor;
half4 main(float2 coord) {{
    float2 px=coord; float a=radians(angle); float c=cos(a),s=sin(a);
    float2 rot=float2(px.x*c-px.y*s,px.x*s+px.y*c);
    float2 cell=floor(rot/max(dotSize,1.0))*dotSize+dotSize*0.5;
    float2 center=float2(cell.x*c+cell.y*s,-cell.x*s+cell.y*c);
    float2 uv=clamp(center/max(size,float2(1.0)),0.0,1.0);
    float3 sampleColor=float3(image.eval(uv*size).rgb);
    float l=dot(sampleColor,float3(0.2126,0.7152,0.0722));
    float radius=sqrt(max(0.0,1.0-l))*dotSize*0.5;
    float dist=length(rot-cell); float soft=softness*dotSize;
    float point=1.0-smoothstep(radius-soft,radius+soft,dist);
    return half4(mix(bgColor.rgb,dotColor.rgb,point),image.eval(coord).a);
}}
""",
        "cover_file": "nova-effect-halftone-plus.png",
    },
    {
        "id": "nova-ultramotion-cartoon-outline",
        "name": "卡通边缘描线",
        "category": "stylize",
        "description": "Sobel 边缘检测生成清晰卡通轮廓线。",
        "aliases": ["Cartoon Outline", "nova.effect.ultramotion.cartoon_outline"],
        "params": [
            {"id":"thickness","label":"描线粗细","type":"float","default":1.0,"min":0.2,"max":3.0,"step":0.05},
            {"id":"threshold","label":"边缘阈值","type":"float","default":0.2,"min":0.0,"max":1.0,"step":0.01},
            {"id":"color","label":"描线颜色","type":"color","default":"#000000FF"},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied Sobel cartoon outline.
uniform shader image; uniform float2 size; uniform float thickness; uniform float threshold; uniform float4 color;
float cartoonLuma(float2 p) {{ return dot(float3(image.eval(p).rgb),float3(0.2126,0.7152,0.0722)); }}
half4 main(float2 coord) {{
    float2 e=thickness/max(size,float2(1.0));
    float tl=cartoonLuma(coord+float2(-e.x,-e.y)); float tm=cartoonLuma(coord+float2(0.0,-e.y)); float tr=cartoonLuma(coord+e);
    float ml=cartoonLuma(coord+float2(-e.x,0.0)); float mr=cartoonLuma(coord+float2(e.x,0.0));
    float bl=cartoonLuma(coord-e); float bm=cartoonLuma(coord+float2(0.0,e.y)); float br=cartoonLuma(coord+e);
    float gx=-tl-2.0*ml-bl+tr+2.0*mr+br; float gy=-tl-2.0*tm-tr+bl+2.0*bm+br;
    float edge=smoothstep(threshold,threshold+0.1,length(float2(gx,gy)));
    half4 src=image.eval(coord); return half4(mix(float3(src.rgb),color.rgb*color.a,edge),src.a);
}}
""",
        "cover_file": "nova-effect-cartoon-outline.png",
    },
    {
        "id": "nova-ultramotion-pixel-sort-glitch",
        "name": "亮度像素排序",
        "category": "stylize",
        "description": "沿水平或垂直方向提取亮度较高的像素形成拖拽条纹。",
        "aliases": ["Pixel Sort Glitch", "nova.effect.ultramotion.pixel_sort_glitch"],
        "params": [
            {"id":"threshold","label":"亮度阈值","type":"float","default":0.6,"min":0.0,"max":1.0,"step":0.01},
            {"id":"comprimento","label":"拖拽长度","type":"float","default":0.08,"min":0.0,"max":0.4,"step":0.005},
            {"id":"axis","label":"排序方向","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied directional pixel-sort shader.
uniform shader image; uniform float2 size; uniform float threshold; uniform float comprimento; uniform float axis;
half4 main(float2 coord) {{
    half4 src=image.eval(coord); float3 L= float3(0.2126,0.7152,0.0722);
    float bestL=dot(float3(src.rgb),L); half4 best=src;
    float maxN=min(comprimento*(axis<0.5?size.x:size.y),60.0);
    for(int i=1;i<=60;i++) {{
        if(float(i)>maxN) break;
        float2 offset=axis<0.5?float2(-float(i),0.0):float2(0.0,-float(i));
        half4 c=image.eval(clamp(coord+offset,float2(0.0),size));
        float l=dot(float3(c.rgb),L);
        if(l>threshold&&l>bestL) {{best=c;bestL=l;}}
    }}
    return best;
}}
""",
        "cover_file": "nova-effect-pixel-sort-glitch.png",
    },
    {
        "id": "nova-ultramotion-vhsscanline",
        "name": "VHS 磁带扫描线",
        "category": "stylize",
        "description": "模拟 CRT 扫描线、滚动亮条和 RGB 色彩偏移。",
        "aliases": ["VHS Scanline", "nova.effect.ultramotion.vhsscanline"],
        "params": [
            {"id":"lineDensity","label":"扫描线密度","type":"float","default":240.0,"min":40.0,"max":800.0,"step":5.0},
            {"id":"lineStrength","label":"扫描线强度","type":"float","default":0.3,"min":0.0,"max":1.0,"step":0.01},
            {"id":"rollSpeed","label":"滚动速度","type":"float","default":0.5,"min":0.0,"max":3.0,"step":0.05},
            {"id":"chroma","label":"色彩偏移","type":"float","default":0.004,"min":0.0,"max":0.02,"step":0.0005},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied VHS scanline shader.
uniform shader image; uniform float2 size; uniform float time; uniform float lineDensity; uniform float lineStrength; uniform float rollSpeed; uniform float chroma;
half4 main(float2 coord) {{
    float2 uv=coord/max(size,float2(1.0));
    float r=image.eval(clamp(coord+float2(chroma*size.x,0.0),float2(0.0),size)).r;
    float g=image.eval(coord).g; float b=image.eval(clamp(coord-float2(chroma*size.x,0.0),float2(0.0),size)).b;
    half4 src=image.eval(coord);
    float line=0.5+0.5*sin(uv.y*lineDensity*3.14159);
    float3 c=float3(r,g,b)*(1.0-lineStrength*(1.0-line));
    float bar=fract(uv.y+time*rollSpeed);
    float gain=1.0-smoothstep(0.0,0.02,abs(bar-0.5)-0.48);
    return half4(clamp(c+gain*0.08,0.0,1.0),src.a);
}}
""",
        "cover_file": "nova-effect-vhs-scanline.png",
    },
    {
        "id": "nova-ultramotion-starfield",
        "name": "三层视差星空",
        "category": "stylize",
        "description": "叠加三层不同速度的星点视差，并可仅在暗部显示。",
        "aliases": ["Starfield Overlay", "nova.effect.ultramotion.starfield"],
        "params": [
            {"id":"density","label":"星点密度","type":"float","default":140.0,"min":10.0,"max":400.0,"step":2.0},
            {"id":"speed","label":"星空速度","type":"float","default":0.05,"min":0.0,"max":0.5,"step":0.002},
            {"id":"intensity","label":"星光强度","type":"float","default":0.9,"min":0.0,"max":1.5,"step":0.02},
            {"id":"onDark","label":"仅在暗部显示","type":"float","default":1.0,"min":0.0,"max":1.0,"step":1.0},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied three-layer parallax starfield.
uniform shader image; uniform float2 size; uniform float time; uniform float density; uniform float speed; uniform float intensity; uniform float onDark;
float starHash(float2 p) {{ p=fract(p*float2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }}
float starLayer(float2 uv,float d,float velocity) {{
    float2 g=uv*d+float2(time*velocity,0.0); float2 cell=floor(g); float2 f=fract(g)-0.5;
    float r=starHash(cell); float r2=starHash(cell+31.1);
    if(r<0.9)return 0.0;
    float2 pos=(float2(r,r2)-0.5)*0.4; float dist=length(f-pos);
    return (1.0-smoothstep(0.0,0.18,dist))*(0.5+r2*0.5);
}}
half4 main(float2 coord) {{
    half4 orig=image.eval(coord); float2 uv=coord/max(size,float2(1.0));
    float n=starLayer(uv,density*0.5,speed*0.4)*0.6+starLayer(uv,density,speed)+starLayer(uv,density*1.8,speed*1.8)*0.4;
    float l=dot(float3(orig.rgb),float3(0.2126,0.7152,0.0722));
    float weight=onDark>0.5?1.0-smoothstep(0.2,0.6,l):1.0;
    return half4(float3(orig.rgb)+float3(n*intensity*weight),orig.a);
}}
""",
        "cover_file": "nova-effect-starfield.png",
    },
    {
        "id": "nova-star-tunnel-camera",
        "name": "星际隧道（三维）",
        "category": "3d",
        "description": "以相机姿态、星粒环带、前进速度和星系旋转构建程序化三维星际隧道。",
        "aliases": ["Star Tunnel", "Star Tunnel Camera", "com.alightcreative.effects.star_tunnel_camera"],
        "params": [
            {"id":"camX","label":"相机位置 X","type":"float","default":0.0,"min":-5.0,"max":500.0,"step":0.001},
            {"id":"camY","label":"相机位置 Y","type":"float","default":0.0,"min":-5.0,"max":500.0,"step":0.001},
            {"id":"camZ","label":"相机位置 Z","type":"float","default":0.0,"min":-50.0,"max":500.0,"step":0.01},
            {"id":"rotX","label":"相机旋转 X","type":"float","default":0.0,"min":-3600.0,"max":3600.0,"step":0.1},
            {"id":"rotY","label":"相机旋转 Y","type":"float","default":0.0,"min":-3600.0,"max":3600.0,"step":0.1},
            {"id":"rotZ","label":"相机旋转 Z","type":"float","default":0.0,"min":-3600.0,"max":3600.0,"step":0.1},
            {"id":"zSpeed","label":"前进速度","type":"float","default":1.0,"min":-10.0,"max":10.0,"step":0.01},
            {"id":"autoBlur","label":"自动运动模糊","type":"float","default":1.0,"min":0.0,"max":1.0,"step":1.0},
            {"id":"blurFactor","label":"自动拖尾强度","type":"float","default":0.25,"min":0.0,"max":2.0,"step":0.01},
            {"id":"rotBlurSpeed","label":"旋转模糊速度","type":"float","default":0.0,"min":0.0,"max":3600.0,"step":0.1},
            {"id":"manualTrail","label":"手动拖尾长度","type":"float","default":0.008,"min":0.0,"max":0.1,"step":0.0005},
            {"id":"brightness","label":"星光亮度","type":"float","default":2.5,"min":0.0,"max":6.0,"step":0.01},
            {"id":"particleSize","label":"粒子尺寸","type":"float","default":0.015,"min":0.001,"max":0.06,"step":0.001},
            {"id":"particleCount","label":"星层数量","type":"float","default":1.0,"min":1.0,"max":3.0,"step":1.0},
            {"id":"colorA","label":"星光颜色 A","type":"color","default":"#FFFFFFFF"},
            {"id":"colorB","label":"星光颜色 B","type":"color","default":"#CC0000FF"},
            {"id":"alpha","label":"整体透明度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01},
            {"id":"sysRotX","label":"星系旋转 X","type":"float","default":0.0,"min":-3600.0,"max":3600.0,"step":0.1},
            {"id":"sysRotY","label":"星系旋转 Y","type":"float","default":0.0,"min":-3600.0,"max":3600.0,"step":0.1},
            {"id":"sysRotZ","label":"星系旋转 Z","type":"float","default":0.0,"min":-3600.0,"max":3600.0,"step":0.1},
            {"id":"sysRotSpeedX","label":"星系旋转速度 X","type":"float","default":0.0,"min":0.0,"max":3600.0,"step":0.1},
            {"id":"sysRotSpeedY","label":"星系旋转速度 Y","type":"float","default":0.0,"min":0.0,"max":3600.0,"step":0.1},
            {"id":"sysRotSpeedZ","label":"星系旋转速度 Z","type":"float","default":0.0,"min":0.0,"max":3600.0,"step":0.1}
        ],
        "sksl": f"""// {MARKER}: clean native SkSL port of the supplied 3D Star Tunnel particle field.
uniform shader image; uniform float2 size; uniform float time;
uniform float camX; uniform float camY; uniform float camZ; uniform float rotX; uniform float rotY; uniform float rotZ;
uniform float zSpeed; uniform float autoBlur; uniform float blurFactor; uniform float rotBlurSpeed; uniform float manualTrail;
uniform float brightness; uniform float particleSize; uniform float particleCount; uniform float4 colorA; uniform float4 colorB; uniform float alpha;
uniform float sysRotX; uniform float sysRotY; uniform float sysRotZ; uniform float sysRotSpeedX; uniform float sysRotSpeedY; uniform float sysRotSpeedZ;
float starRand(float x) {{ return fract(sin(x*123.456)*23.4567+sin(x*345.678)*45.6789+sin(x*456.789)*56.789); }}
float3 rx(float3 v,float a) {{ float s=sin(a),c=cos(a); return float3(v.x,c*v.y+s*v.z,-s*v.y+c*v.z); }}
float3 ry(float3 v,float a) {{ float s=sin(a),c=cos(a); return float3(c*v.x+s*v.z,v.y,-s*v.x+c*v.z); }}
float3 rz(float3 v,float a) {{ float s=sin(a),c=cos(a); return float3(c*v.x+s*v.y,-s*v.x+c*v.y,v.z); }}
float3 tunnelStar(float3 ray,float zPos,float seed) {{
    float angle=atan(ray.x,ray.y); float f=fract(angle/6.28318530718);
    float segment=floor(f*121.0+seed)+0.5-seed; float theta=segment/121.0*6.28318530718;
    float segmentPos=segment/121.0; float radius=0.8+starRand(segmentPos+seed)*4.2;
    float xy=max(length(ray.xy),0.00001); float tunnelZ=ray.z/(xy/radius)+zPos;
    float repeat=1.0+starRand(segmentPos+0.1+seed); float ring=ceil(tunnelZ/repeat)-0.5;
    float particleZ=ring*repeat-zPos; float pid=floor(segment)+4096.0*floor(ring);
    float3 particle=float3(sin(theta)*radius,cos(theta)*radius,particleZ);
    float2 normXY=normalize(ray.xy); float d1=dot(particle.xy,normXY)/xy;
    float3 closest2d=ray*d1; float3 clampedPos=particle;
    float trail=autoBlur>0.5?blurFactor*(abs(zSpeed)+rotBlurSpeed*0.002+0.001):manualTrail;
    clampedPos.z=clamp(closest2d.z,particle.z-trail,particle.z+trail);
    float d=dot(clampedPos,ray); float3 delta=clampedPos-ray*d;
    float shade=clamp(1.0-length(delta)/max(particleSize,0.00001),0.0,1.0)*exp2(-d*0.8)*brightness;
    float h=fract(sin(pid*123.456+seed*7.123)*43758.5453);
    return max(shade,0.0)*(h<0.5?colorA.rgb:colorB.rgb);
}}
half4 main(float2 coord) {{
    float2 uv=coord/max(size,float2(1.0)); float2 screen=(uv*2.0-1.0);
    screen.x*=size.x/max(size.y,1.0); screen+=float2(camX,camY)*0.2;
    float3 ray=normalize(float3(screen,1.0));
    ray=rx(ray,radians(rotX)); ray=ry(ray,radians(rotY)); ray=rz(ray,radians(rotZ));
    float zPos=camZ+time*zSpeed;
    float3 result=float3(0.0);
    float3 sys=float3(radians(sysRotX)+radians(sysRotSpeedX)*time,radians(sysRotY)+radians(sysRotSpeedY)*time,radians(sysRotZ)+radians(sysRotSpeedZ)*time);
    for(int i=0;i<3;i++) {{
        if(float(i)>=clamp(particleCount,1.0,3.0)) break;
        float3 objectRay=rx(ray,-sys.x); objectRay=ry(objectRay,-sys.y); objectRay=rz(objectRay,-sys.z);
        result+=tunnelStar(objectRay,zPos,float(i)*1.234);
    }}
    float3 c=sqrt(max(result,float3(0.0)));
    float a=clamp(max(c.r,max(c.g,c.b)),0.0,1.0)*alpha;
    return half4(c,a);
}}
""",
        "cover_file": "nova-effect-star-tunnel-3d.png",
    },
])


def import_effects(am_root: Path, covers: Path, effects: list[dict] | None = None) -> None:
    """Import by immutable source ID. Equal display names are intentionally retained."""
    records = list(EFFECTS if effects is None else effects)
    ids = [effect["id"] for effect in records]
    if len(ids) != len(set(ids)):
        raise SystemExit("AM effect import contains a duplicate ID; source IDs must be unique")
    assets = am_root / "shared/assets/effects"
    index_path = assets / "index.json"
    if not index_path.is_file():
        raise SystemExit(f"AM EffectCatalog index is missing: {index_path}")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(index, list) or not all(isinstance(item, str) for item in index):
        raise SystemExit("AM effects/index.json must be a string array")
    thumb_dest = assets / "thumb"
    thumb_dest.mkdir(parents=True, exist_ok=True)
    for effect in records:
        cover_src = covers / effect["cover_file"]
        if not cover_src.is_file():
            raise SystemExit(f"Individual effect cover is missing: {cover_src}")
        with Image.open(cover_src) as source:
            source.convert("RGB").save(thumb_dest / f"{effect['id']}.webp", format="WEBP", quality=88, method=6)
        definition = {
            "id": effect["id"],
            "name": effect["name"],
            "category": effect["category"],
            "description": effect["description"],
            "aliases": effect["aliases"],
            "author": "EffectCraft contributors",
            "licence": "MIT",
            "source": "Nova effect archive image-stage contract; clean native SkSL implementation",
            "params": effect["params"],
            "sksl": effect["sksl"],
        }
        target = assets / f"{effect['id']}.json"
        target.write_text(json.dumps(definition, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if effect["id"] not in index:
            index.append(effect["id"])
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Imported {len(records)} Nova image effects into AM EffectCatalog with individual ID-based thumbnails.")



EFFECTS.extend([
    {
        "id": "nova-ultramotion-ordereddither",
        "name": "8×8 有序抖动",
        "category": "stylize",
        "description": "使用 8×8 Bayer 矩阵和多级量化形成高质量有序抖动。",
        "aliases": ["Ordered Dither", "nova.effect.ultramotion.ordereddither"],
        "params": [
            {"id":"levels","label":"色彩层级","type":"float","default":5.0,"min":2.0,"max":32.0,"step":1.0},
            {"id":"scale","label":"抖动网格尺寸","type":"float","default":2.0,"min":1.0,"max":16.0,"step":0.5},
            {"id":"strength","label":"抖动强度","type":"float","default":1.0,"min":0.0,"max":1.0,"step":0.01}
        ],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native 8x8 Bayer ordered dither.
uniform shader image; uniform float2 size; uniform float levels; uniform float scale; uniform float strength;
float bayer8(int i){
    if(i==0)return 0.0/64.0;if(i==1)return 32.0/64.0;if(i==2)return 8.0/64.0;if(i==3)return 40.0/64.0;
    if(i==4)return 2.0/64.0;if(i==5)return 34.0/64.0;if(i==6)return 10.0/64.0;if(i==7)return 42.0/64.0;
    if(i==8)return 48.0/64.0;if(i==9)return 16.0/64.0;if(i==10)return 56.0/64.0;if(i==11)return 24.0/64.0;
    if(i==12)return 50.0/64.0;if(i==13)return 18.0/64.0;if(i==14)return 58.0/64.0;if(i==15)return 26.0/64.0;
    if(i==16)return 12.0/64.0;if(i==17)return 44.0/64.0;if(i==18)return 4.0/64.0;if(i==19)return 36.0/64.0;
    if(i==20)return 14.0/64.0;if(i==21)return 46.0/64.0;if(i==22)return 6.0/64.0;if(i==23)return 38.0/64.0;
    if(i==24)return 60.0/64.0;if(i==25)return 28.0/64.0;if(i==26)return 52.0/64.0;if(i==27)return 20.0/64.0;
    if(i==28)return 62.0/64.0;if(i==29)return 30.0/64.0;if(i==30)return 54.0/64.0;if(i==31)return 22.0/64.0;
    if(i==32)return 3.0/64.0;if(i==33)return 35.0/64.0;if(i==34)return 11.0/64.0;if(i==35)return 43.0/64.0;
    if(i==36)return 1.0/64.0;if(i==37)return 33.0/64.0;if(i==38)return 9.0/64.0;if(i==39)return 41.0/64.0;
    if(i==40)return 51.0/64.0;if(i==41)return 19.0/64.0;if(i==42)return 59.0/64.0;if(i==43)return 27.0/64.0;
    if(i==44)return 49.0/64.0;if(i==45)return 17.0/64.0;if(i==46)return 57.0/64.0;if(i==47)return 25.0/64.0;
    if(i==48)return 15.0/64.0;if(i==49)return 47.0/64.0;if(i==50)return 7.0/64.0;if(i==51)return 39.0/64.0;
    if(i==52)return 13.0/64.0;if(i==53)return 45.0/64.0;if(i==54)return 5.0/64.0;if(i==55)return 37.0/64.0;
    if(i==56)return 63.0/64.0;if(i==57)return 31.0/64.0;if(i==58)return 55.0/64.0;if(i==59)return 23.0/64.0;
    if(i==60)return 61.0/64.0;if(i==61)return 29.0/64.0;if(i==62)return 53.0/64.0;return 21.0/64.0;
}
half4 main(float2 coord){
    half4 src=image.eval(coord);float2 p=floor(coord/max(scale,1.0));
    int ix=int(mod(p.x,8.0));int iy=int(mod(p.y,8.0));float threshold=bayer8(iy*8+ix)-0.5;
    float n=max(floor(levels+0.5)-1.0,1.0);
    float3 c=floor(float3(src.rgb)*n+threshold*strength+0.5)/n;
    return half4(c,src.a);
}
""",
        "cover_file": "nova-effect-ordered-dither.png"
    },
    {
        "id": "nova-ultramotion-pixelsortvert",
        "name": "垂直亮度像素排序",
        "category": "stylize",
        "description": "以垂直方向搜索高亮像素，形成纵向拖影故障效果。",
        "aliases": ["Pixel Sort Vertical", "nova.effect.ultramotion.pixelsortvert"],
        "params": [
            {"id":"threshold","label":"亮度阈值","type":"float","default":0.6,"min":0.0,"max":1.0,"step":0.01},
            {"id":"comprimento","label":"拖拽长度","type":"float","default":0.08,"min":0.0,"max":0.4,"step":0.005},
            {"id":"axis","label":"排序方向","type":"float","default":1.0,"min":0.0,"max":1.0,"step":1.0}
        ],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native vertical brightness pixel sorting.
uniform shader image;uniform float2 size;uniform float threshold;uniform float comprimento;uniform float axis;
half4 main(float2 coord){
    half4 src=image.eval(coord);float3 L=float3(0.2126,0.7152,0.0722);float bestL=dot(float3(src.rgb),L);half4 best=src;
    float maxN=min(comprimento*(axis<0.5?size.x:size.y),60.0);
    for(int i=1;i<=60;i++){if(float(i)>maxN)break;float2 offset=axis<0.5?float2(float(i),0.0):float2(0.0,float(i));half4 c=image.eval(clamp(coord-offset,float2(0.0),size));float l=dot(float3(c.rgb),L);if(l>threshold&&l>bestL){best=c;bestL=l;}}
    return best;
}
""",
        "cover_file": "nova-effect-pixel-sort-vertical.png"
    },
    {
        "id": "nova-ultramotion-holomatrix-ii",
        "name": "全息矩阵 II",
        "category": "stylize",
        "description": "字符网格、扫描线、流动亮度与青绿色辉光组成的全息矩阵。",
        "aliases": ["Holo Matrix II", "nova.effect.ultramotion.holomatrix_ii"],
        "params": [
            {"id":"cellWidth","label":"字符单元宽度","type":"float","default":10.0,"min":2.0,"max":32.0,"step":1.0},
            {"id":"cellHeight","label":"字符单元高度","type":"float","default":16.0,"min":4.0,"max":48.0,"step":1.0},
            {"id":"speed","label":"矩阵流速","type":"float","default":1.0,"min":0.0,"max":5.0,"step":0.05},
            {"id":"glow","label":"字符辉光","type":"float","default":1.4,"min":0.0,"max":3.0,"step":0.01},
            {"id":"scanline","label":"扫描线强度","type":"float","default":0.4,"min":0.0,"max":1.0,"step":0.01},
            {"id":"tint","label":"矩阵颜色","type":"color","default":"#19F2D9FF"},
            {"id":"darken","label":"背景压暗","type":"float","default":0.65,"min":0.0,"max":1.0,"step":0.01}
        ],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native animated Holo Matrix II overlay.
uniform shader image;uniform float2 size;uniform float time;uniform float cellWidth;uniform float cellHeight;uniform float speed;uniform float glow;uniform float scanline;uniform float4 tint;uniform float darken;
float holoHash(float2 p){return fract(sin(dot(p,float2(127.1,311.7)))*43758.5453);}
half4 main(float2 coord){
    float2 cell=floor(coord/float2(cellWidth,cellHeight));float2 f=fract(coord/float2(cellWidth,cellHeight));
    float phase=fract(time*speed*0.27+holoHash(cell)*3.0);
    float bar=(1.0-smoothstep(0.2,0.35,abs(f.x-0.5)))*(1.0-smoothstep(0.43,0.5,abs(f.y-0.5)));
    float glyph=step(0.42,holoHash(cell+float2(floor(time*speed),7.13)));
    float pulse=0.5+0.5*cos(phase*6.2831853);
    float matrix=clamp(bar*glyph*pulse*glow,0.0,1.0);
    float line=1.0-scanline*(1.0-(0.5+0.5*sin(coord.y*0.24))*0.45);
    half4 src=image.eval(coord);
    return half4(clamp(float3(src.rgb)*(1.0-darken)*line+tint.rgb*matrix,0.0,1.0),src.a);
}
""",
        "cover_file": "nova-effect-holomatrix-ii.png"
    },
    {
        "id": "nova-ultramotion-dead-pixel",
        "name": "坏点故障",
        "category": "stylize",
        "description": "通过随机块状坏点覆盖原图，控制密度、尺寸、随机种子和边缘柔和度。",
        "aliases": ["Dead Pixel", "nova.effect.ultramotion.dead_pixel"],
        "params": [
            {"id":"density","label":"坏点密度","type":"float","default":0.08,"min":0.0,"max":1.0,"step":0.001},
            {"id":"blockSize","label":"坏点簇尺寸","type":"float","default":2.0,"min":1.0,"max":12.0,"step":1.0},
            {"id":"seed","label":"随机种子","type":"float","default":13.0,"min":0.0,"max":10000.0,"step":1.0},
            {"id":"deadColor","label":"坏点颜色","type":"color","default":"#000000FF"},
            {"id":"softness","label":"边缘柔和度","type":"float","default":0.1,"min":0.0,"max":1.0,"step":0.01}
        ],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native seeded dead-pixel and cluster overlay.
uniform shader image;uniform float2 size;uniform float density;uniform float blockSize;uniform float seed;uniform float4 deadColor;uniform float softness;
float deadHash(float2 p){return fract(sin(dot(p+seed,float2(127.1,311.7)))*43758.5453);}
half4 main(float2 coord){
    float2 cell=floor(coord/max(blockSize,1.0));float2 f=fract(coord/max(blockSize,1.0));
    float alive=step(density,deadHash(cell));float edge=1.0-smoothstep(0.35,0.5,max(abs(f.x-0.5),abs(f.y-0.5)));
    float amount=(1.0-softness)+softness*edge;half4 src=image.eval(coord);
    return half4(mix(deadColor.rgb,float3(src.rgb),alive*amount),src.a);
}
""",
        "cover_file": "nova-effect-dead-pixel.png"
    },
    {
        "id": "nova-ultramotion-synthwave",
        "name": "合成波霓虹",
        "category": "stylize",
        "description": "复古霓虹太阳、渐变天空和随时间滚动的透视网格。",
        "aliases": ["Synthwave", "nova.effect.ultramotion.synthwave"],
        "params": [
            {"id":"horizon","label":"地平线位置","type":"float","default":0.62,"min":0.1,"max":0.9,"step":0.01},
            {"id":"gridDensity","label":"网格密度","type":"float","default":26.0,"min":4.0,"max":80.0,"step":1.0},
            {"id":"sunSize","label":"太阳尺寸","type":"float","default":0.4,"min":0.1,"max":0.9,"step":0.01},
            {"id":"glow","label":"霓虹辉光","type":"float","default":1.6,"min":0.0,"max":3.0,"step":0.01},
            {"id":"speed","label":"动画速度","type":"float","default":0.8,"min":0.0,"max":4.0,"step":0.01},
            {"id":"amount","label":"效果混合","type":"float","default":0.8,"min":0.0,"max":1.0,"step":0.01},
            {"id":"topColor","label":"天空上部颜色","type":"color","default":"#0F0333FF"},
            {"id":"bottomColor","label":"天空下部颜色","type":"color","default":"#330866FF"},
            {"id":"neonColor","label":"网格霓虹颜色","type":"color","default":"#00D9FFFF"},
            {"id":"sunColor","label":"太阳颜色","type":"color","default":"#FF1F8CFF"}
        ],
        "sksl": """// NOVA_ARCHIVE_EFFECT_PORT_V1: native animated synthwave sunset and perspective neon grid.
uniform shader image;uniform float2 size;uniform float time;uniform float horizon;uniform float gridDensity;uniform float sunSize;uniform float glow;uniform float speed;uniform float amount;
uniform float4 topColor;uniform float4 bottomColor;uniform float4 neonColor;uniform float4 sunColor;
half4 main(float2 coord){
    float2 uv=coord/max(size,float2(1.0));float yy=(uv.y-horizon)/max(1.0-horizon,0.01);float x=(uv.x-0.5)*2.0;
    float dist=length(float2(x,yy-0.25)*float2(1.0,0.9));float sunMask=1.0-smoothstep(sunSize,sunSize+0.05,dist);
    float stripe=step(0.08,fract(yy*18.0+time*speed*0.12));
    float vertical=1.0-smoothstep(0.018,0.045,abs(fract((x/max(yy,0.03)*2.0+1.0)*gridDensity*0.5)-0.5));
    float horizontal=1.0-smoothstep(0.015,0.05,abs(fract(max(yy,0.0)*gridDensity*0.5+time*speed)-0.5));
    float grid=max(vertical,horizontal)*smoothstep(0.0,0.18,max(yy,0.0));
    float skyMix=smoothstep(horizon-0.25,horizon,uv.y);
    float3 sky=mix(topColor.rgb,bottomColor.rgb,skyMix)*0.25;
    float3 sun=sunColor.rgb*(1.0-smoothstep(sunSize*0.35,sunSize,dist))*sunMask*stripe;
    float3 neon=neonColor.rgb*grid*glow;
    float3 effect=clamp(sky+sun+neon,0.0,1.0);half4 src=image.eval(coord);
    return half4(mix(float3(src.rgb),effect,amount),src.a);
}
""",
        "cover_file": "nova-effect-synthwave.png"
    }
])

EFFECTS.append({
    "id": "nova-city-3d",
    "name": "3D 城市",
    "category": "3d",
    "description": "程序化三维城市街区，包含建筑体块、夜景窗灯、相机轨道和远景雾化。",
    "aliases": ["3D City", "City SDF", "com.alightcreative.effects.city_sdf"],
    "params": [
        {"id":"cityScale","label":"城市规模","type":"float","default":1.0,"min":0.25,"max":3.0,"step":0.01},
        {"id":"blockSpacing","label":"街区间距","type":"float","default":4.0,"min":1.5,"max":12.0,"step":0.1},
        {"id":"buildingDensity","label":"建筑密度","type":"float","default":0.88,"min":0.1,"max":1.0,"step":0.01},
        {"id":"minHeight","label":"建筑最低高度","type":"float","default":2.0,"min":0.5,"max":12.0,"step":0.1},
        {"id":"maxHeight","label":"建筑最高高度","type":"float","default":18.0,"min":2.0,"max":40.0,"step":0.1},
        {"id":"streetWidth","label":"道路宽度","type":"float","default":1.0,"min":0.2,"max":4.0,"step":0.05},
        {"id":"cameraYaw","label":"相机水平旋转","type":"float","default":0.0,"min":-180.0,"max":180.0,"step":0.1},
        {"id":"cameraPitch","label":"相机俯仰角","type":"float","default":12.0,"min":-35.0,"max":60.0,"step":0.1},
        {"id":"cameraHeight","label":"相机高度","type":"float","default":4.0,"min":0.5,"max":30.0,"step":0.1},
        {"id":"cameraDistance","label":"相机距离","type":"float","default":15.0,"min":3.0,"max":60.0,"step":0.1},
        {"id":"seed","label":"城市随机种子","type":"float","default":23.0,"min":0.0,"max":10000.0,"step":1.0},
        {"id":"nightLights","label":"夜景窗灯","type":"float","default":0.85,"min":0.0,"max":1.0,"step":0.01},
        {"id":"lightIntensity","label":"环境照明","type":"float","default":1.2,"min":0.0,"max":3.0,"step":0.01},
        {"id":"fog","label":"远景雾化","type":"float","default":0.55,"min":0.0,"max":1.0,"step":0.01},
        {"id":"buildingColor","label":"建筑颜色","type":"color","default":"#243A62FF"},
        {"id":"windowColor","label":"窗灯颜色","type":"color","default":"#FFC76BFF"},
        {"id":"skyColor","label":"天空颜色","type":"color","default":"#101A36FF"},
        {"id":"blend","label":"与原画混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}
    ],
    "sksl": f"""// {MARKER}: clean native SkSL port of the 3D City signed-distance renderer.
uniform shader image; uniform float2 size; uniform float time;
uniform float cityScale; uniform float blockSpacing; uniform float buildingDensity;
uniform float minHeight; uniform float maxHeight; uniform float streetWidth;
uniform float cameraYaw; uniform float cameraPitch; uniform float cameraHeight; uniform float cameraDistance;
uniform float seed; uniform float nightLights; uniform float lightIntensity; uniform float fog;
uniform float4 buildingColor; uniform float4 windowColor; uniform float4 skyColor; uniform float blend;
float cityHash(float2 p){{return fract(sin(dot(p+seed,float2(127.1,311.7)))*43758.5453);}}
float boxCity(float3 p,float3 b){{float3 q=abs(p)-b;return length(max(q,0.0))+min(max(q.x,max(q.y,q.z)),0.0);}}
float cityHeight(float2 cell){{
    float r=cityHash(cell);
    return mix(minHeight,maxHeight,r)*cityScale;
}}
float cityMap(float3 p){{
    float spacing=max(blockSpacing,0.1);
    float2 cell=floor(p.xz/spacing);
    float2 local=mod(p.xz,spacing);
    float h=cityHeight(cell);
    float width=spacing*mix(0.28,0.47,buildingDensity);
    float2 center=float2(spacing*0.5);
    float d=boxCity(float3(local.x-center.x,p.y-h*0.5,local.y-center.y),float3(width,h*0.5,width));
    float densityMask=step(1.0-buildingDensity,cityHash(cell+float2(7.7,11.3)));
    d=mix(100.0,d,densityMask);
    float ground=p.y;
    return min(d,ground);
}}
float3 cityNormal(float3 p){{
    float e=0.002;
    return normalize(float3(cityMap(p+float3(e,0,0))-cityMap(p-float3(e,0,0)),
                            cityMap(p+float3(0,e,0))-cityMap(p-float3(0,e,0)),
                            cityMap(p+float3(0,0,e))-cityMap(p-float3(0,0,e))));
}}
float3 rotateCity(float3 p,float yaw,float pitch){{
    float cy=cos(yaw),sy=sin(yaw),cp=cos(pitch),sp=sin(pitch);
    p=float3(cy*p.x-sy*p.z,p.y,sy*p.x+cy*p.z);
    return float3(p.x,cp*p.y-sp*p.z,sp*p.y+cp*p.z);
}}
half4 main(float2 coord){{
    float2 uv=coord/max(size,float2(1.0))-0.5;
    uv.x*=size.x/max(size.y,1.0);
    float yaw=radians(cameraYaw); float pitch=radians(cameraPitch);
    float3 ro=float3(0.0,cameraHeight,-cameraDistance);
    float3 rd=normalize(float3(uv*1.7,1.0));
    rd=rotateCity(rd,yaw,pitch); ro=rotateCity(ro,yaw,pitch);
    float travel=0.0; bool hit=false; float3 pos=ro;
    for(int i=0;i<96;i++){{
        pos=ro+rd*travel;
        float d=cityMap(pos);
        if(d<0.002){{hit=true;break;}}
        travel+=max(d*0.82,0.005);
        if(travel>140.0)break;
    }}
    half4 src=image.eval(coord);
    float3 sky=skyColor.rgb*(0.75+0.25*max(rd.y,0.0));
    if(!hit) return half4(mix(float3(src.rgb),sky,1.0-blend),1.0);
    float3 normal=cityNormal(pos);
    float3 lightDir=normalize(float3(-0.4,0.8,-0.25));
    float diffuse=max(dot(normal,lightDir),0.0);
    float3 color=buildingColor.rgb*(0.22+diffuse*lightIntensity);
    float spacing=max(blockSpacing,0.1);
    float2 cell=floor(pos.xz/spacing);
    float2 local=mod(pos.xz,spacing);
    float h=cityHeight(cell);
    float windowBand=step(0.12,fract(pos.y*1.8))*step(fract(pos.y*1.8),0.82);
    float windowGrid=step(0.17,fract(local.x*3.0/spacing))*step(fract(local.x*3.0/spacing),0.84);
    float lit=step(0.42,cityHash(cell+floor(pos.y*2.0)))*windowBand*windowGrid*nightLights;
    color=mix(color,windowColor.rgb,lit);
    float road=step(streetWidth,local.x)*step(streetWidth,local.y);
    color=mix(color,color*1.08,road*0.12);
    float fogAmount=1.0-exp(-travel*0.018*fog);
    color=mix(color,sky,fogAmount);
    color=clamp(color,0.0,1.0);
    return half4(mix(color,float3(src.rgb),blend),1.0);
}}
""",
    "cover_file": "nova-effect-city-3d.png"
})

EFFECTS.append({
    "id": "nova-bcc-3d-image-shatter",
    "name": "BCC 3D 图像碎片",
    "category": "3d",
    "description": "将画面拆分为可旋转、散射和透视缩放的三维碎片，并支持深度、重力和边缘光。",
    "aliases": ["BCC 3D Image Shatter", "nova.effect.bcc3dimageshatter"],
    "params": [
        {"id":"grid","label":"碎片网格密度","type":"float","default":18.0,"min":2.0,"max":80.0,"step":1.0},
        {"id":"scatter","label":"碎片散射","type":"float","default":0.55,"min":0.0,"max":4.0,"step":0.01},
        {"id":"depth","label":"三维深度","type":"float","default":1.0,"min":0.0,"max":6.0,"step":0.01},
        {"id":"rotation","label":"碎片旋转","type":"float","default":32.0,"min":-360.0,"max":360.0,"step":0.1},
        {"id":"gravity","label":"重力偏移","type":"float","default":0.2,"min":-2.0,"max":2.0,"step":0.01},
        {"id":"pattern","label":"碎片形状","type":"float","default":0.0,"min":0.0,"max":3.0,"step":1.0},
        {"id":"edgeGlow","label":"碎片边缘辉光","type":"float","default":0.8,"min":0.0,"max":2.0,"step":0.01},
        {"id":"lighting","label":"三维光照","type":"float","default":0.75,"min":0.0,"max":2.0,"step":0.01},
        {"id":"seed","label":"随机种子","type":"float","default":17.0,"min":0.0,"max":10000.0,"step":1.0},
        {"id":"blend","label":"原图混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}
    ],
    "sksl": f"""// {MARKER}: native image-stage 3D fragment projection inspired by the documented adapter contract.
uniform shader image; uniform float2 size; uniform float grid; uniform float scatter; uniform float depth;
uniform float rotation; uniform float gravity; uniform float pattern; uniform float edgeGlow; uniform float lighting;
uniform float seed; uniform float blend;
float fragHash(float2 p){{return fract(sin(dot(p+seed,float2(127.1,311.7)))*43758.5453);}}
half4 main(float2 coord){{
    float cellSize=max(min(size.x,size.y)/max(grid,2.0),2.0);
    float2 cell=floor(coord/cellSize); float2 local=fract(coord/cellSize)-0.5;
    float h=fragHash(cell); float angle=radians(rotation)*(h*2.0-1.0);
    float z=(h-0.5)*depth*cellSize;
    float2 drift=(float2(fragHash(cell+13.7),fragHash(cell+29.1))-0.5)*scatter*cellSize;
    drift.y+=gravity*cellSize*(h-0.25);
    float c=cos(angle),s=sin(angle);
    float2 rotated=float2(c*local.x-s*local.y,s*local.x+c*local.y);
    float perspective=1.0/max(0.35,1.0+z/max(min(size.x,size.y),1.0));
    float2 uv=(cell+0.5+(rotated*perspective))*cellSize+drift;
    float2 bounds=clamp(uv,float2(0.0),size);
    float cellTri=step(0.0,local.x+local.y);
    float mask=pattern<0.5?1.0:(pattern<1.5?step(0.0,local.x+local.y):(pattern<2.5?step(0.05,1.0-length(local)):step(0.0,local.x*local.y)));
    half4 src=image.eval(bounds);
    float edge=1.0-smoothstep(0.46,0.5,max(abs(local.x),abs(local.y)));
    float light=clamp(1.0+lighting*(0.6*h-0.2),0.0,2.0);
    float glow=edgeGlow*(1.0-edge);
    float3 color=float3(src.rgb)*light+float3(0.2,0.55,1.0)*glow;
    color=mix(color,float3(image.eval(coord).rgb),blend);
    return half4(clamp(color,0.0,1.0),src.a*mask);
}}
""",
    "cover_file": "nova-effect-bcc-3d-image-shatter.png"
})

EFFECTS.append({
    "id": "nova-card-dance-3d",
    "name": "Card Dance（三维卡片舞）",
    "category": "3d",
    "description": "将画面拆分为三维卡片网格，按亮度驱动卡片位置、旋转、缩放、透视和背面颜色。",
    "aliases": ["Card Dance", "3D Card Dance", "ec.sim.carddance"],
    "params": [
        {"id":"rows","label":"卡片行数","type":"float","default":10.0,"min":1.0,"max":100.0,"step":1.0},
        {"id":"columns","label":"卡片列数","type":"float","default":10.0,"min":1.0,"max":100.0,"step":1.0},
        {"id":"xOffset","label":"X 位置偏移","type":"float","default":0.0,"min":-2.0,"max":2.0,"step":0.01},
        {"id":"yOffset","label":"Y 位置偏移","type":"float","default":0.0,"min":-2.0,"max":2.0,"step":0.01},
        {"id":"zOffset","label":"Z 位置偏移","type":"float","default":0.0,"min":-3.0,"max":3.0,"step":0.01},
        {"id":"xRotation","label":"X 轴旋转","type":"float","default":0.0,"min":-360.0,"max":360.0,"step":0.1},
        {"id":"yRotation","label":"Y 轴旋转","type":"float","default":35.0,"min":-360.0,"max":360.0,"step":0.1},
        {"id":"zRotation","label":"Z 轴旋转","type":"float","default":0.0,"min":-360.0,"max":360.0,"step":0.1},
        {"id":"brightnessDrive","label":"亮度驱动强度","type":"float","default":1.0,"min":0.0,"max":4.0,"step":0.01},
        {"id":"scale","label":"卡片缩放","type":"float","default":0.92,"min":0.1,"max":1.5,"step":0.01},
        {"id":"camera","label":"透视相机距离","type":"float","default":3.0,"min":0.5,"max":12.0,"step":0.01},
        {"id":"depth","label":"三维深度","type":"float","default":1.0,"min":0.0,"max":4.0,"step":0.01},
        {"id":"edgeGlow","label":"卡片边缘辉光","type":"float","default":0.35,"min":0.0,"max":2.0,"step":0.01},
        {"id":"backColor","label":"卡片背面颜色","type":"color","default":"#202B4CFF"},
        {"id":"blend","label":"原图混合","type":"float","default":0.0,"min":0.0,"max":1.0,"step":0.01}
    ],
    "sksl": f"""// {MARKER}: native image-stage 3D Card Dance grid renderer.
uniform shader image;uniform float2 size;uniform float rows;uniform float columns;
uniform float xOffset;uniform float yOffset;uniform float zOffset;
uniform float xRotation;uniform float yRotation;uniform float zRotation;
uniform float brightnessDrive;uniform float scale;uniform float camera;uniform float depth;
uniform float edgeGlow;uniform float4 backColor;uniform float blend;
float3 cardRotate(float3 p,float ax,float ay,float az){{
    float sx=sin(ax),cx=cos(ax),sy=sin(ay),cy=cos(ay),sz=sin(az),cz=cos(az);
    p=float3(p.x,cx*p.y-sx*p.z,sx*p.y+cx*p.z);
    p=float3(cy*p.x+sy*p.z,p.y,-sy*p.x+cy*p.z);
    return float3(cz*p.x-sz*p.y,sz*p.x+cz*p.y,p.z);
}}
half4 main(float2 coord){{
    float2 uv=coord/max(size,float2(1.0));
    float2 grid=max(float2(columns,rows),float2(1.0));
    float2 cell=floor(uv*grid);
    float2 local=fract(uv*grid)-0.5;
    float2 origin=cell/grid;
    float2 cellSize=1.0/grid;
    float2 center=(origin+0.5*cellSize)*size;
    half4 driver=image.eval(center);
    float lum=dot(float3(driver.rgb),float3(0.2126,0.7152,0.0722))-0.5;
    float drive=lum*brightnessDrive;
    float3 pos=float3(local.x*scale,local.y*scale,0.0);
    float3 rotated=cardRotate(pos,radians(xRotation)+drive,radians(yRotation)+drive,radians(zRotation));
    rotated.z+=zOffset+drive*depth;
    rotated.xy+=float2(xOffset,yOffset);
    float perspective=camera/max(camera+rotated.z*0.7,0.12);
    float2 projected=rotated.xy*perspective;
    float2 sampleUv=origin+(projected+0.5)*cellSize;
    float inside=step(0.0,sampleUv.x)*step(sampleUv.x,1.0)*step(0.0,sampleUv.y)*step(sampleUv.y,1.0);
    half4 tex=image.eval(clamp(sampleUv*size,float2(0.0),size));
    float3 normal=normalize(cross(cardRotate(float3(1,0,0),radians(xRotation)+drive,radians(yRotation)+drive,radians(zRotation)),
                                 cardRotate(float3(0,1,0),radians(xRotation)+drive,radians(yRotation)+drive,radians(zRotation))));
    float face=normal.z;
    float light=0.35+0.65*abs(face);
    float edge=max(abs(local.x),abs(local.y));
    float rim=(1.0-smoothstep(0.45,0.5,edge))*edgeGlow;
    float3 color=face<0.0?backColor.rgb:float3(tex.rgb)*light;
    color+=float3(0.16,0.62,1.0)*rim;
    half4 original=image.eval(coord);
    return half4(mix(color,float3(original.rgb),blend),mix(tex.a,original.a,blend)*inside);
}}
""",
    "cover_file": "nova-effect-card-dance.png"
})

SDF3D_COMMON_PARAMS = [
    {"id":"positionX","label":"世界位置 X","type":"float","default":0.0,"min":-1000.0,"max":1000.0,"step":1.0},
    {"id":"positionY","label":"世界位置 Y","type":"float","default":100.0,"min":-1000.0,"max":1000.0,"step":1.0},
    {"id":"positionZ","label":"世界位置 Z","type":"float","default":600.0,"min":-1000.0,"max":1500.0,"step":1.0},
    {"id":"rotateX","label":"X 轴旋转","type":"float","default":0.0,"min":-3600.0,"max":3600.0,"step":0.1},
    {"id":"rotateY","label":"Y 轴旋转","type":"float","default":0.0,"min":-3600.0,"max":3600.0,"step":0.1},
    {"id":"rotateZ","label":"Z 轴旋转","type":"float","default":0.0,"min":-3600.0,"max":3600.0,"step":0.1},
    {"id":"scale","label":"相机缩放","type":"float","default":1.0,"min":0.1,"max":10.0,"step":0.01},
    {"id":"shadingType","label":"显示模式","type":"float","default":1.0,"min":0.0,"max":5.0,"step":1.0},
    {"id":"lightIntensity","label":"光照强度","type":"float","default":1.0,"min":0.0,"max":2.0,"step":0.01},
    {"id":"shine","label":"高光强度","type":"float","default":0.8,"min":0.0,"max":1.0,"step":0.01},
    {"id":"spec","label":"镜面反射锐度","type":"float","default":30.0,"min":1.0,"max":150.0,"step":1.0},
    {"id":"ambient","label":"环境光","type":"float","default":0.1,"min":0.0,"max":1.0,"step":0.01},
    {"id":"lightColor","label":"光源颜色","type":"color","default":"#FFFFFFFF"},
    {"id":"lightDir","label":"光源方向","type":"point","default":[75.0,-75.0]},
    {"id":"lightDepth","label":"光源深度","type":"float","default":100.0,"min":-100.0,"max":800.0,"step":1.0},
    {"id":"mirror","label":"镜像贴图","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},
    {"id":"texStretch","label":"贴图拉伸","type":"float","default":0.0,"min":0.0,"max":1.0,"step":1.0},
    {"id":"smooth","label":"边角圆滑","type":"float","default":0.0,"min":0.0,"max":5.0,"step":0.01},
    {"id":"texRepeatX","label":"贴图重复 X","type":"float","default":1.0,"min":0.01,"max":20.0,"step":0.01},
    {"id":"texRepeatY","label":"贴图重复 Y","type":"float","default":1.0,"min":0.01,"max":20.0,"step":0.01},
    {"id":"texAngle","label":"贴图旋转","type":"float","default":0.0,"min":-3600.0,"max":3600.0,"step":0.1},
    {"id":"texCrop","label":"贴图裁切缩放","type":"float","default":1.0,"min":0.01,"max":2.0,"step":0.01},
    {"id":"texTwirl","label":"贴图扭转","type":"float","default":0.0,"min":-3600.0,"max":3600.0,"step":0.1},
    {"id":"texOffset","label":"贴图偏移","type":"point","default":[0.0,0.0]},
    {"id":"MAX_ITER","label":"光线步进次数","type":"float","default":60.0,"min":10.0,"max":200.0,"step":1.0},
]

SDF3D_SHADER_TEMPLATE = r"""// __MARKER__: shared ray-marched SDF primitive shader, clean-room port of the Nova S3D source contract.
uniform shader image;
uniform float2 size;
uniform float positionX; uniform float positionY; uniform float positionZ;
uniform float rotateX; uniform float rotateY; uniform float rotateZ; uniform float scale;
uniform float shadingType; uniform float lightIntensity; uniform float shine; uniform float spec; uniform float ambient;
uniform float4 lightColor; uniform float2 lightDir; uniform float lightDepth;
uniform float mirror; uniform float texStretch; uniform float texRepeatX; uniform float texRepeatY;
uniform float texAngle; uniform float texCrop; uniform float texTwirl; uniform float2 texOffset;
uniform float MAX_ITER; uniform float smooth; uniform float smooth;
uniform float width; uniform float height; uniform float depth; uniform float sizeShape;
uniform float radius; uniform float thickness; uniform float smooth; uniform float wallThickness;
uniform float squeeze; uniform float flatten; uniform float pointCount; uniform float pointLength; uniform float ratio; uniform float shape;

float sdBox3(float3 p,float3 b){ float3 q=abs(p)-b; return length(max(q,0.0))+min(max(q.x,max(q.y,q.z)),0.0); }
float sdOct3(float3 p,float s){
    p=abs(p); float m=p.x+p.y+p.z-s;
    float3 q;
    if(3.0*p.x<m) q=p;
    else if(3.0*p.y<m) q=p.yzx;
    else if(3.0*p.z<m) q=p.zxy;
    else return m*0.57735027;
    float k=clamp(0.5*(q.z-q.y+s),0.0,s);
    return length(float3(q.x,q.y-s+k,q.z-k));
}
float sdTorus3(float3 p,float2 t){ float2 q=float2(length(p.xz)-t.x,p.y); return length(q)-t.y; }
float sdRoundCylinder3(float3 p,float ra,float rb,float h){
    float2 d=float2(length(p.xz)-2.0*ra+rb,abs(p.y)-h);
    return min(max(d.x,d.y),0.0)+length(max(d,0.0))-rb;
}
float sdCappedCylinder3(float3 p,float h,float r){
    float2 d=float2(length(p.xz)-h,abs(p.y)-r);
    return min(max(d.x,d.y),0.0)+length(max(d,0.0));
}
float sdHex3(float3 p,float2 h){
    float3 k=float3(-0.8660254,0.5,0.57735);
    p=abs(p); float d=dot(k.xy,p.xy);
    if(d<0.0) p.xy-=2.0*d*k.xy;
    float2 q=float2(p.x-k.z*clamp(p.x,-k.z*h.x,k.z*h.x),p.y-h.x);
    float2 d2=float2(length(q)*sign(q.y),p.z-h.y);
    return min(max(d2.x,d2.y),0.0)+length(max(d2,0.0));
}
float sdTri3(float3 p,float2 h){
    float3 q=abs(p);
    return max(q.z-h.y,max(q.x*0.866025+p.y*0.5,-p.y)-h.x*0.5);
}
float sdEllipsoid3(float3 p,float3 r){
    float3 q=max(r,float3(0.0001));
    float k0=length(p/q); float k1=length(p/(q*q));
    return k0*(k0-1.0)/max(k1,0.0001);
}
float smin3(float a,float b,float k){
    if(k<=0.00001)return min(a,b);
    float h=clamp(0.5+0.5*(b-a)/k,0.0,1.0);
    return mix(b,a,h)-k*h*(1.0-h);
}
float smax3(float a,float b,float k){
    if(k<=0.00001)return max(a,b);
    float h=clamp(0.5-0.5*(b-a)/k,0.0,1.0);
    return mix(b,a,h)+k*h*(1.0-h);
}
float sdHeart3(float3 p,float s,float curve){
    p/=max(s,0.0001); p.y-=sin(abs(p.x)*1.5*curve)/(2.0*max(curve,0.0001));
    p.y*=1.2; p.z*=2.0; return (length(p)-1.0)*0.5*s;
}
float sdStarPoly3(float3 p,float s,float count,float inner){
    float angle=atan(p.y,p.x); float sector=6.28318530718/max(count,3.0);
    float a=mod(angle+sector*0.5,sector)-sector*0.5;
    float r=length(p.xy); float limit=mix(s*inner,s,step(0.0,cos(a*count*0.5)));
    float radial=r-limit; float cap=abs(p.z)-s*0.45;
    return max(radial,cap);
}
float sdStarPrism3(float3 p,float s,float thick,float count){
    float angle=atan(p.y,p.x); float sector=6.28318530718/max(count,3.0);
    float a=mod(angle+sector*0.5,sector)-sector*0.5;
    float r=length(p.xy); float limit=mix(s*0.48,s,step(0.0,cos(a*count*0.5)));
    return max(r-limit,abs(p.z)-thick);
}
float3 rotX3(float3 p,float a){ float s=sin(a),c=cos(a); return float3(p.x,c*p.y-s*p.z,s*p.y+c*p.z); }
float3 rotY3(float3 p,float a){ float s=sin(a),c=cos(a); return float3(c*p.x+s*p.z,p.y,-s*p.x+c*p.z); }
float3 rotZ3(float3 p,float a){ float s=sin(a),c=cos(a); return float3(c*p.x-s*p.y,s*p.x+c*p.y,p.z); }
float3 toLocal(float3 p){ p=rotZ3(p,-radians(rotateZ)); p=rotY3(p,-radians(rotateY)); return rotX3(p,-radians(rotateX)); }
float3 toWorld(float3 p){ p=rotX3(p,radians(rotateX)); p=rotY3(p,radians(rotateY)); return rotZ3(p,radians(rotateZ)); }
float sdfShape(float3 p){
    __SDF_EXPR__
}
float mapDistance(float3 world){ return sdfShape(toLocal(world-float3(positionX,positionY,positionZ)/100.0)); }
float3 calcNormal(float3 p){
    float e=0.0015; return normalize(float3(mapDistance(p)-mapDistance(p-float3(e,0,0)),mapDistance(p)-mapDistance(p-float3(0,e,0)),mapDistance(p)-mapDistance(p-float3(0,0,e))));
}
half4 main(float2 coord){
    float2 st=coord/max(size,float2(1.0))-0.5; st.x*=size.x/max(size.y,1.0); st/=max(scale,0.1);
    float3 ro=float3(0.0,1.0,-1.0); float3 rd=normalize(float3(st,1.0));
    float travel=0.0; bool hit=false; float3 p=ro;
    int steps=int(clamp(MAX_ITER,10.0,200.0));
    for(int i=0;i<200;i++){
        if(i>=steps)break;
        p=ro+rd*travel; float d=mapDistance(p);
        if(abs(d)<0.0008){hit=true;break;}
        travel+=max(d,0.0005); if(travel>100.0)break;
    }
    if(!hit)return half4(0.0);
    float3 n=calcNormal(p); float3 uvNormal=n;
    float2 uv=float2(atan(uvNormal.x,uvNormal.z)/6.28318530718+0.5,asin(clamp(uvNormal.y,-1.0,1.0))/3.14159265359+0.5);
    float a=radians(texAngle+texTwirl); float cs=cos(a),sn=sin(a);
    uv=float2(uv.x*cs-uv.y*sn,uv.x*sn+uv.y*cs);
    uv=uv*float2(texRepeatX,texRepeatY)+texOffset/1000.0;
    if(mirror>0.5)uv=abs(mod(uv,2.0)-1.0); else uv=fract(uv);
    uv=(uv-0.5)*clamp(texCrop,0.01,2.0)+0.5;
    half4 tex=image.eval(clamp(uv,0.0,1.0)*size);
    float3 color=float3(tex.rgb);
    if(shadingType>2.5&&shadingType<3.5){
        float dd=clamp(1.0-(travel-positionZ/100.0+1.5)/3.0,0.0,1.0); color=float3(dd);
    }else if(shadingType>3.5){
        color=n*0.5+0.5;
    }else{
        float3 lightPos=float3(lightDir.x/2.0,-lightDir.y/2.0,-lightDepth*2.0);
        float lambert=max(dot(n,normalize(lightPos-p)),0.0);
        float3 lit=float3(tex.rgb)*ambient+float3(tex.rgb)*lightColor.rgb*lambert*(1.0-ambient);
        lit*=lightIntensity;
        float highlight=pow(max(lambert,0.0),max(spec,1.0))*shine;
        color=mix(lit*(1.0-shine*0.1),float3(1.0),highlight);
    }
    float alpha=(1.0-smoothstep(9.0,30.0,travel))*(1.0-smoothstep(0.2,0.3,n.z));
    return half4(clamp(color,0.0,1.0)*alpha,tex.a*alpha);
}
"""


SDF3D_SHAPES = [
    ("box","com.alightcreative.effects.box","3D 立方体","Box","vec3 b=max(vec3(width,height,depth)-vec3(smooth),vec3(0.01)); return sdBox3(p,b)-smooth;",
     [{"id":"width","label":"物体宽度","type":"float","default":1.0,"min":0.01,"max":10.0,"step":0.01},{"id":"height","label":"物体高度","type":"float","default":3.0,"min":0.01,"max":10.0,"step":0.01},{"id":"depth","label":"物体厚度","type":"float","default":1.0,"min":0.01,"max":10.0,"step":0.01}]),
    ("octahedron","com.alightcreative.effects.octahedron","3D 八面体","Octahedron","p.y/=max(height,0.1); return sdOct3(p,sizeShape);",
     [{"id":"sizeShape","label":"形体尺寸","type":"float","default":3.0,"min":0.01,"max":10.0,"step":0.01},{"id":"height","label":"纵向比例","type":"float","default":1.0,"min":0.15,"max":10.0,"step":0.01}]),
    ("torus","com.alightcreative.effects.torus","3D 圆环体","Torus","return sdTorus3(p,vec2(radius,thickness));",
     [{"id":"radius","label":"环体半径","type":"float","default":2.0,"min":0.01,"max":10.0,"step":0.01},{"id":"thickness","label":"环体粗细","type":"float","default":1.0,"min":0.01,"max":10.0,"step":0.01}]),
    ("cylinder","com.alightcreative.effects.cylinder","3D 圆柱体","Cylinder","return sdRoundCylinder3(p,radius,0.0,height);",
     [{"id":"radius","label":"圆柱半径","type":"float","default":1.0,"min":0.01,"max":10.0,"step":0.01},{"id":"height","label":"圆柱高度","type":"float","default":3.0,"min":0.01,"max":10.0,"step":0.01}]),
    ("hexprism","com.alightcreative.effects.hexprism","3D 六棱柱","HexPrism","p=rotX3(p,1.57079632679); return sdHex3(p,vec2(radius,height));",
     [{"id":"radius","label":"棱柱宽度","type":"float","default":1.5,"min":0.01,"max":10.0,"step":0.01},{"id":"height","label":"棱柱高度","type":"float","default":3.0,"min":0.01,"max":10.0,"step":0.01}]),
    ("triprism","com.alightcreative.effects.triprism","3D 三棱柱","TriPrism","p=rotX3(p,1.57079632679); return sdTri3(p,vec2(radius,height))-smooth;",
     [{"id":"radius","label":"棱柱宽度","type":"float","default":2.0,"min":0.01,"max":10.0,"step":0.01},{"id":"height","label":"棱柱高度","type":"float","default":3.0,"min":0.01,"max":10.0,"step":0.01}]),
    ("hollowbox","com.alightcreative.effects.hollowbox","3D 空心立方体","HollowBox","float outer=sdBox3(p,vec3(width,height,depth)); float inner=sdBox3(p,max(vec3(width,height,depth)-vec3(wallThickness),vec3(0.001))); return max(outer,-inner);",
     [{"id":"width","label":"物体宽度","type":"float","default":2.0,"min":0.1,"max":10.0,"step":0.01},{"id":"height","label":"物体高度","type":"float","default":2.0,"min":0.1,"max":10.0,"step":0.01},{"id":"depth","label":"物体厚度","type":"float","default":2.0,"min":0.1,"max":10.0,"step":0.01},{"id":"wallThickness","label":"空心壁厚","type":"float","default":0.15,"min":0.01,"max":3.0,"step":0.01}]),
    ("ellipsoid","com.alightcreative.effects.ellipsoid","3D 椭球体","Ellipsoid","return sdEllipsoid3(p,vec3(radius*squeeze,radius*flatten,radius))-smooth;",
     [{"id":"radius","label":"椭球基础半径","type":"float","default":2.0,"min":0.01,"max":10.0,"step":0.01},{"id":"squeeze","label":"横向压缩","type":"float","default":1.0,"min":0.1,"max":5.0,"step":0.01},{"id":"flatten","label":"纵向压扁","type":"float","default":1.0,"min":0.1,"max":5.0,"step":0.01}]),
    ("starpoly","com.alightcreative.effects.starpoly","3D 星形多面体","StarPoly","return sdStarPoly3(p,sizeShape,pointCount,pointLength);",
     [{"id":"sizeShape","label":"星形尺寸","type":"float","default":2.0,"min":0.01,"max":10.0,"step":0.01},{"id":"pointCount","label":"星角数量","type":"float","default":5.0,"min":3.0,"max":16.0,"step":1.0},{"id":"pointLength","label":"星角长度","type":"float","default":0.4,"min":0.1,"max":1.0,"step":0.01}]),
    ("pyramid","com.alightcreative.effects.pyramid","3D 四棱锥","Pyramid","float mainShape=sdOct3(p,sizeShape); float base=sdBox3(p-vec3(0.0,sizeShape,0.0),vec3(sizeShape*3.0,sizeShape*2.0,sizeShape*3.0)); return smax3(mainShape,base,0.0);",
     [{"id":"sizeShape","label":"金字塔尺寸","type":"float","default":2.0,"min":0.01,"max":10.0,"step":0.01},{"id":"height","label":"金字塔高度","type":"float","default":1.0,"min":0.1,"max":10.0,"step":0.01}]),
    ("plus","com.alightcreative.effects.plus","3D 十字几何体","Plus","float w=max(sizeShape*ratio,0.01); float a=sdBox3(p,vec3(sizeShape,w,w)); float b=sdBox3(p,vec3(w,sizeShape,w)); float c=sdBox3(p,vec3(w,w,sizeShape)); return smin3(smin3(a,b,smoothness),c,smoothness);",
     [{"id":"sizeShape","label":"十字尺寸","type":"float","default":1.0,"min":0.01,"max":10.0,"step":0.01},{"id":"ratio","label":"十字臂比例","type":"float","default":0.5,"min":0.05,"max":1.0,"step":0.01}]),
    ("starprism","com.alightcreative.effects.starprism","3D 星形棱柱","StarPrism","return sdStarPrism3(p,sizeShape,thickness,pointCount);",
     [{"id":"sizeShape","label":"星柱尺寸","type":"float","default":2.0,"min":0.01,"max":10.0,"step":0.01},{"id":"thickness","label":"星柱厚度","type":"float","default":0.5,"min":0.01,"max":10.0,"step":0.01},{"id":"pointCount","label":"星角数量","type":"float","default":5.0,"min":3.0,"max":16.0,"step":1.0}]),
    ("ring","com.alightcreative.effects.ring","3D 环形模型","Ring","float outer=sdCappedCylinder3(p,radius,height); float inner=sdCappedCylinder3(p,max(radius-thickness,0.001),height+0.1); return max(outer,-inner);",
     [{"id":"radius","label":"圆环半径","type":"float","default":1.0,"min":0.01,"max":10.0,"step":0.01},{"id":"height","label":"圆环高度","type":"float","default":0.5,"min":0.01,"max":10.0,"step":0.01},{"id":"thickness","label":"环壁厚度","type":"float","default":0.1,"min":0.01,"max":10.0,"step":0.01}]),
    ("heart","com.alightcreative.effects.heart","3D 爱心模型","Heart","float d=sdHeart3(p,sizeShape,shape); float bounds=sdBox3(p,vec3(1.5*sizeShape,1.5*sizeShape,0.4*sizeShape)); return smax3(d,bounds,0.1*sizeShape)-smooth;",
     [{"id":"sizeShape","label":"爱心尺寸","type":"float","default":2.5,"min":0.01,"max":5.0,"step":0.01},{"id":"shape","label":"爱心曲线","type":"float","default":1.0,"min":0.01,"max":1.5,"step":0.01}]),
    ("heart2","com.alightcreative.effects.heart2","3D 爱心模型（二）","HeartTwo","float d=sdHeart3(p,sizeShape,shape); float bounds=sdBox3(p,vec3(1.5*sizeShape,1.5*sizeShape,0.4*sizeShape)); return smax3(d,bounds,0.1*sizeShape);",
     [{"id":"sizeShape","label":"爱心尺寸","type":"float","default":2.5,"min":0.01,"max":5.0,"step":0.01},{"id":"shape","label":"爱心曲线","type":"float","default":1.0,"min":0.01,"max":1.5,"step":0.01}]),
]

def build_sdf3d_effects():
    results=[]
    for slug,effect_id,name,alias,expression,shape_params in SDF3D_SHAPES:
        shader=SDF3D_SHADER_TEMPLATE.replace("__MARKER__",MARKER).replace("__SDF_EXPR__",expression.replace("vec2","float2").replace("vec3","float3"))
        results.append({
            "id":f"nova-s3d-{slug}",
            "name":name,
            "category":"3d",
            "description":"基于 SDF 距离场、透视光线步进、法线估算和可调材质灯光构建的三维模型。",
            "aliases":[alias,f"com.alightcreative.effects.{slug}"],
            "params":[dict(p) for p in SDF3D_COMMON_PARAMS]+[dict(p) for p in shape_params],
            "sksl":shader,
            "cover_file":f"nova-effect-s3d-{slug}.png",
        })
    return results

EFFECTS.extend(build_sdf3d_effects())

def self_test() -> None:
    # Same-name archive entries with different immutable IDs must remain separate records.
    duplicate_source_records = [
        ("nova.effect.aurora", "Aurora", "aurora-a.png"),
        ("gm.custom.aurora", "Aurora", "aurora-b.png"),
        ("com.alightcreative.effects.aurora", "Aurora", "aurora-c.png"),
        ("nova.effect.ae.sharpen", "Sharpen", "sharpen-a.png"),
        ("nova.effect.am-sharpen", "Sharpen", "sharpen-b.png"),
        ("nova.effect.sharpen", "Sharpen", "sharpen-c.png"),
    ]
    with tempfile.TemporaryDirectory(prefix="nova-duplicate-name-") as temp_dir:
        root = Path(temp_dir)
        covers = root / "covers"
        assets = root / "am/shared/assets/effects"
        covers.mkdir(parents=True)
        assets.mkdir(parents=True)
        (assets / "index.json").write_text("[]\n", encoding="utf-8")
        duplicate_fixture = []
        for effect_id, display_name, cover_name in duplicate_source_records:
            Image.new("RGB", (8, 8), (40, 120, 210)).save(covers / cover_name)
            duplicate_fixture.append({
                "id": effect_id,
                "name": display_name,
                "category": "stylize",
                "description": f"Separate source record: {effect_id}",
                "aliases": [display_name],
                "params": [],
                "sksl": f"// {MARKER}\nhalf4 main(float2 coord) {{ return half4(1.0); }}",
                "cover_file": cover_name,
            })
        import_effects(root / "am", covers, duplicate_fixture)
        imported_ids = json.loads((assets / "index.json").read_text(encoding="utf-8"))
        for effect_id, display_name, _ in duplicate_source_records:
            assert effect_id in imported_ids, f"Same-name source item was dropped: {effect_id}"
            definition = json.loads((assets / f"{effect_id}.json").read_text(encoding="utf-8"))
            assert definition["name"] == display_name
            assert (assets / "thumb" / f"{effect_id}.webp").is_file()
        assert len([item for item in imported_ids if item in {record[0] for record in duplicate_source_records}]) == len(duplicate_source_records)

    sdf_effects = [effect for effect in EFFECTS if effect["id"].startswith("nova-s3d-")]
    assert len(sdf_effects) == 15, f"Expected 15 native SDF effects, got {len(sdf_effects)}"
    for effect in sdf_effects:
        param_ids = [param["id"] for param in effect["params"]]
        assert len(param_ids) == len(set(param_ids)), f"Duplicate SDF parameter in {effect['id']}"
        assert len(param_ids) <= 32, f"Too many SDF controls in {effect['id']}"
        assert MARKER in effect["sksl"], f"Missing shader source marker in {effect['id']}"
        assert "__SDF_EXPR__" not in effect["sksl"], f"Unexpanded SDF body in {effect['id']}"
        assert effect["cover_file"].endswith(".png"), f"Missing individual SDF cover in {effect['id']}"
    assert len({item["id"] for item in EFFECTS}) == len(EFFECTS)
    for item in EFFECTS:
        assert len(item["params"]) <= 32
        assert item["sksl"].count("half4 main(float2 coord)") == 1
        assert MARKER in item["sksl"]
        assert all(p["label"] and p["type"] in {"float", "point", "color"} for p in item["params"])


if __name__ == "__main__":
    self_test()
    import_effects(
        Path(os.environ["ABSENTMOTION_DIR"]),
        Path(os.environ["NOVA_EFFECT_COVERS_DIR"]),
    )
