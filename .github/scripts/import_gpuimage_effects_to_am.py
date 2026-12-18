#!/usr/bin/env python3
"""Expose GPUImage-compatible filters in AbsentMotion's native SkSL EffectCatalog."""
from __future__ import annotations

import json
import os
from pathlib import Path

UPSTREAM_COMMIT = "ceea576ec931c2968431ad46f1fb2e6d68a542e2"
SOURCE_DIR = Path("library/src/main/java/jp/co/cyberagent/android/gpuimage/filter")
# Search aliases point to an existing native AM effect. These are native equivalents,
# not copied GPUImage binaries and not claims of pixel-identical rendering.
ALIASES = {
    "brightness": ("brightnesscontrast", ["GPUImageBrightnessFilter", "开源滤镜亮度调整"]),
    "contrast": ("brightnesscontrast", ["GPUImageContrastFilter", "开源滤镜对比度调整"]),
    "saturation": ("saturationvibrance", ["GPUImageSaturationFilter", "开源滤镜饱和度调整"]),
    "gamma": ("levels", ["GPUImageGammaFilter", "开源滤镜伽马校正"]),
    "exposure": ("exposure", ["GPUImageExposureFilter", "开源滤镜曝光调整"]),
    "rgb": ("channelmixer", ["GPUImageRGBFilter", "开源滤镜三原色通道调整"]),
    "hue": ("hueshift", ["GPUImageHueFilter", "开源滤镜色相旋转"]),
    "white_balance": ("temperature", ["GPUImageWhiteBalanceFilter", "开源滤镜白平衡"]),
    "monochrome": ("duotone", ["GPUImageMonochromeFilter", "开源滤镜单色着色"]),
    "false_color": ("gradientmap", ["GPUImageFalseColorFilter", "开源滤镜双色映射"]),
    "invert": ("invert", ["GPUImageColorInvertFilter", "开源滤镜颜色反相"]),
    "vibrance": ("saturationvibrance", ["GPUImageVibranceFilter", "开源滤镜自然饱和度"]),
    "luminance_threshold": ("threshold", ["GPUImageLuminanceThresholdFilter", "开源滤镜亮度阈值"]),
    "posterize": ("posterize", ["GPUImagePosterizeFilter", "开源滤镜色阶海报化"]),
    "emboss": ("emboss", ["GPUImageEmbossFilter", "开源滤镜浮雕"]),
    "halftone": ("halftone", ["GPUImageHalftoneFilter", "开源滤镜网点印刷"]),
    "sobel": ("edgedetect", ["GPUImageSobelEdgeDetectionFilter", "开源滤镜梯度边缘检测"]),
    "toon": ("cartoon", ["GPUImageToonFilter", "开源滤镜卡通描边"]),
    "box_blur": ("boxblur", ["GPUImageBoxBlurFilter", "开源滤镜方框模糊"]),
    "gaussian_blur": ("gaussianblur", ["GPUImageGaussianBlurFilter", "开源滤镜高斯模糊"]),
    "zoom_blur": ("chromaticzoomblur", ["GPUImageZoomBlurFilter", "开源滤镜缩放模糊"]),
    "swirl": ("twirl", ["GPUImageSwirlFilter", "开源滤镜旋涡扭曲"]),
    "bulge": ("bulge", ["GPUImageBulgeDistortionFilter", "开源滤镜鱼眼膨胀"]),
    "sphere_refraction": ("spherize", ["GPUImageSphereRefractionFilter", "开源滤镜球面折射"]),
    "sepia": ("sepia", ["GPUImageSepiaToneFilter", "开源滤镜棕褐色调"]),
    "levels": ("levels", ["GPUImageLevelsFilter", "开源滤镜色阶"]),
    "highlight_shadow": ("highlightshadow", ["GPUImageHighlightShadowFilter", "开源滤镜高光与阴影"]),
    "laplacian": ("edgedetect", ["GPUImageLaplacianFilter", "开源滤镜拉普拉斯轮廓"]),
    "pixelation": ("pixelate", ["GPUImagePixelationFilter", "开源滤镜像素块重采样"]),
    "vignette": ("vignette", ["GPUImageVignetteFilter", "开源滤镜镜头暗角"]),
    "sharpen": ("sharpen", ["GPUImageSharpenFilter", "开源滤镜细节锐化"]),
    "color_balance": ("colorbalance", ["GPUImageColorBalanceFilter", "开源滤镜三通道色彩平衡"]),
    "smooth_toon": ("cartoon", ["GPUImageSmoothToonFilter", "开源滤镜平滑卡通"]),
    "transform": ("rastertransform", ["GPUImageTransformFilter", "开源滤镜二维画面变换"]),
}
NEW_EFFECTS = {
    "gpuimage_solarize": {
        "name": "曝光反转（开源兼容）", "category": "color",
        "description": "超过阈值的亮部反转，形成胶片曝光效果。",
        "aliases": ["GPUImageSolarizeFilter", "开源滤镜曝光反转"],
        "params": [
            {"id": "threshold", "label": "反转阈值", "type": "float", "default": 0.45, "min": 0.0, "max": 1.0, "step": 0.005},
            {"id": "amount", "label": "反转强度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": r"""
uniform shader image;
uniform float2 size;
uniform float threshold;
uniform float amount;
half4 main(float2 coord) {
    half4 c = image.eval(coord);
    if (c.a <= 0.0) return half4(0.0);
    float3 rgb = float3(c.rgb / c.a);
    float3 inverse = 1.0 - rgb;
    float3 solar = mix(rgb, inverse, step(float3(threshold), rgb));
    rgb = clamp(mix(rgb, solar, amount), 0.0, 1.0);
    return half4(half3(rgb) * c.a, c.a);
}
""",
    },
    "gpuimage_crosshatch": {
        "name": "交叉排线（开源兼容）", "category": "drawing",
        "description": "根据亮度叠加两组交叉网线，形成素描印刷效果。",
        "aliases": ["GPUImageCrosshatchFilter", "开源滤镜交叉排线"],
        "params": [
            {"id": "spacing", "label": "线条间距", "type": "float", "default": 7.0, "min": 2.0, "max": 32.0, "step": 0.5},
            {"id": "strength", "label": "线条强度", "type": "float", "default": 0.9, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": r"""
uniform shader image;
uniform float2 size;
uniform float spacing;
uniform float strength;
half4 main(float2 coord) {
    half4 c = image.eval(coord);
    if (c.a <= 0.0) return half4(0.0);
    float3 rgb = float3(c.rgb / c.a);
    float lum = dot(rgb, float3(0.299, 0.587, 0.114));
    float2 p = coord;
    float a = 1.0 - smoothstep(0.04, 0.16, abs(fract((p.x + p.y) / spacing) - 0.5));
    float b = 1.0 - smoothstep(0.04, 0.16, abs(fract((p.x - p.y) / spacing) - 0.5));
    float lines = max(a * step(lum, 0.72), b * step(lum, 0.42));
    rgb *= 1.0 - lines * strength;
    return half4(half3(clamp(rgb, 0.0, 1.0)) * c.a, c.a);
}
""",
    },
    "gpuimage_sketch": {
        "name": "铅笔素描（开源兼容）", "category": "drawing",
        "description": "结合亮度反相和邻域边缘响应生成铅笔素描线条。",
        "aliases": ["GPUImageSketchFilter", "开源滤镜铅笔素描"],
        "params": [
            {"id": "strength", "label": "线稿强度", "type": "float", "default": 1.3, "min": 0.0, "max": 5.0, "step": 0.05},
            {"id": "threshold", "label": "线条阈值", "type": "float", "default": 0.15, "min": 0.0, "max": 1.0, "step": 0.005},
        ],
        "sksl": r"""
uniform shader image;
uniform float2 size;
uniform float strength;
uniform float threshold;
float lumAt(float2 p) {
    half4 c = image.eval(clamp(p, float2(0.0), size));
    if (c.a <= 0.0) return 1.0;
    return dot(float3(c.rgb / c.a), float3(0.299, 0.587, 0.114));
}
half4 main(float2 coord) {
    half4 c = image.eval(coord);
    if (c.a <= 0.0) return half4(0.0);
    float2 px = float2(1.0);
    float gx = lumAt(coord + float2(px.x, 0.0)) - lumAt(coord - float2(px.x, 0.0));
    float gy = lumAt(coord + float2(0.0, px.y)) - lumAt(coord - float2(0.0, px.y));
    float edge = clamp(length(float2(gx, gy)) * strength, 0.0, 1.0);
    float paper = 1.0 - smoothstep(threshold, threshold + 0.2, edge);
    return half4(half3(paper) * c.a, c.a);
}
""",
    },
    "gpuimage_haze": {
        "name": "薄雾（开源兼容）", "category": "color",
        "description": "模拟空气雾化，提升远景亮度并降低局部对比。",
        "aliases": ["GPUImageHazeFilter", "开源滤镜薄雾"],
        "params": [
            {"id": "distance", "label": "雾化距离", "type": "float", "default": 0.2, "min": -1.0, "max": 1.0, "step": 0.01},
            {"id": "slope", "label": "雾化斜率", "type": "float", "default": 0.0, "min": -1.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": r"""
uniform shader image;
uniform float2 size;
uniform float distance;
uniform float slope;
half4 main(float2 coord) {
    half4 c = image.eval(coord);
    if (c.a <= 0.0) return half4(0.0);
    float3 rgb = float3(c.rgb / c.a);
    float y = coord.y / max(1.0, size.y);
    float haze = clamp(distance + slope * (1.0 - y), 0.0, 1.0);
    rgb = mix(rgb, float3(0.9, 0.92, 0.95), haze);
    return half4(half3(clamp(rgb, 0.0, 1.0)) * c.a, c.a);
}
""",
    },
    "gpuimage_cga": {
        "name": "复古四彩映射（开源兼容）", "category": "color",
        "description": "将亮度映射到低色数复古显示器调色板。",
        "aliases": ["GPUImageCGAColorspaceFilter", "开源滤镜复古四色映射"],
        "params": [
            {"id": "palette", "label": "调色板", "type": "choice", "default": 0, "options": ["青紫黑", "绿橙黑", "红黄黑", "蓝绿白"]},
            {"id": "amount", "label": "混合强度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": r"""
uniform shader image;
uniform float2 size;
uniform float palette;
uniform float amount;
half4 main(float2 coord) {
    half4 c = image.eval(coord);
    if (c.a <= 0.0) return half4(0.0);
    float3 rgb = float3(c.rgb / c.a);
    float y = dot(rgb, float3(0.299, 0.587, 0.114));
    int band = int(clamp(floor(y * 4.0), 0.0, 3.0));
    float3 a = float3(0.0);
    float3 b = float3(0.0);
    float3 d = float3(0.0);
    float3 e = float3(1.0);
    if (palette < 0.5) { a=float3(0.0); b=float3(0.0,0.65,0.7); d=float3(0.72,0.25,0.7); }
    else if (palette < 1.5) { a=float3(0.0); b=float3(0.0,0.65,0.0); d=float3(0.8,0.45,0.0); e=float3(1.0,1.0,0.5); }
    else if (palette < 2.5) { a=float3(0.0); b=float3(0.65,0.0,0.0); d=float3(1.0,0.65,0.0); e=float3(1.0,1.0,0.65); }
    else { a=float3(0.0,0.0,0.25); b=float3(0.0,0.65,0.7); d=float3(0.35,0.35,1.0); }
    float3 mapped = band == 0 ? a : (band == 1 ? b : (band == 2 ? d : e));
    return half4(half3(mix(rgb, mapped, amount)) * c.a, c.a);
}
""",
    },
    "gpuimage_grayscale": {
        "name": "灰度转换（开源兼容）", "category": "color",
        "description": "将画面转换为标准亮度灰度，可调灰度混合强度。",
        "aliases": ["GPUImageGrayscaleFilter", "开源滤镜灰度转换"],
        "params": [
            {"id": "amount", "label": "灰度混合强度", "type": "float", "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}
        ],
        "sksl": r"""
uniform shader image;
uniform float2 size;
uniform float amount;
half4 main(float2 coord) {
    half4 c = image.eval(coord);
    if (c.a <= 0.0) return half4(0.0);
    float3 rgb = float3(c.rgb / c.a);
    float y = dot(rgb, float3(0.299, 0.587, 0.114));
    return half4(half3(mix(rgb, float3(y), amount)) * c.a, c.a);
}
""",
    },
    "gpuimage_bilateral_blur": {
        "name": "保边双边模糊（开源兼容）", "category": "blur",
        "description": "根据空间距离和亮度差异进行加权平滑，尽量保留明显边缘。",
        "aliases": ["GPUImageBilateralBlurFilter", "开源滤镜保边双边模糊"],
        "params": [
            {"id": "radius", "label": "采样半径", "type": "float", "default": 2.0, "min": 1.0, "max": 8.0, "step": 0.5},
            {"id": "sigma", "label": "颜色保边强度", "type": "float", "default": 0.12, "min": 0.01, "max": 0.8, "step": 0.01},
            {"id": "amount", "label": "混合强度", "type": "float", "default": 0.85, "min": 0.0, "max": 1.0, "step": 0.01}
        ],
        "sksl": r"""
uniform shader image;
uniform float2 size;
uniform float radius;
uniform float sigma;
uniform float amount;
float lum_b(float3 v) { return dot(v, float3(0.299, 0.587, 0.114)); }
half4 main(float2 coord) {
    half4 centre = image.eval(coord);
    if (centre.a <= 0.0) return half4(0.0);
    float3 base = float3(centre.rgb / centre.a);
    float3 sum = base;
    float total = 1.0;
    float2 stepv = float2(max(radius, 1.0));
    half4 p0 = image.eval(clamp(coord + float2(-stepv.x, 0.0), float2(0.0), size));
    half4 p1 = image.eval(clamp(coord + float2(stepv.x, 0.0), float2(0.0), size));
    half4 p2 = image.eval(clamp(coord + float2(0.0, -stepv.y), float2(0.0), size));
    half4 p3 = image.eval(clamp(coord + float2(0.0, stepv.y), float2(0.0), size));
    float3 a = p0.a > 0.0 ? float3(p0.rgb / p0.a) : base;
    float3 b = p1.a > 0.0 ? float3(p1.rgb / p1.a) : base;
    float3 c = p2.a > 0.0 ? float3(p2.rgb / p2.a) : base;
    float3 d = p3.a > 0.0 ? float3(p3.rgb / p3.a) : base;
    float inv = 1.0 / max(sigma * sigma * 2.0, 0.0001);
    float wa = exp(-pow(lum_b(a) - lum_b(base), 2.0) * inv);
    float wb = exp(-pow(lum_b(b) - lum_b(base), 2.0) * inv);
    float wc = exp(-pow(lum_b(c) - lum_b(base), 2.0) * inv);
    float wd = exp(-pow(lum_b(d) - lum_b(base), 2.0) * inv);
    sum += a * wa + b * wb + c * wc + d * wd;
    total += wa + wb + wc + wd;
    float3 filtered = sum / max(total, 0.0001);
    return half4(half3(mix(base, filtered, amount)) * centre.a, centre.a);
}
""",
    },
    "gpuimage_dilation": {
        "name": "形态膨胀（开源兼容）", "category": "drawing",
        "description": "扩张邻域中的亮色区域，增强亮线和高亮细节。",
        "aliases": ["GPUImageDilationFilter", "开源滤镜形态膨胀"],
        "params": [{"id": "radius", "label": "扩张半径", "type": "float", "default": 2.0, "min": 1.0, "max": 6.0, "step": 1.0}],
        "sksl": r"""
uniform shader image;
uniform float2 size;
uniform float radius;
half4 main(float2 coord) {
    half4 centre = image.eval(coord);
    float2 r = float2(radius);
    half4 a = image.eval(clamp(coord + float2(-r.x, -r.y), float2(0.0), size));
    half4 b = image.eval(clamp(coord + float2(0.0, -r.y), float2(0.0), size));
    half4 d = image.eval(clamp(coord + float2(r.x, -r.y), float2(0.0), size));
    half4 e = image.eval(clamp(coord + float2(-r.x, 0.0), float2(0.0), size));
    half4 f = image.eval(clamp(coord + float2(r.x, 0.0), float2(0.0), size));
    half4 g = image.eval(clamp(coord + float2(-r.x, r.y), float2(0.0), size));
    half4 h = image.eval(clamp(coord + float2(0.0, r.y), float2(0.0), size));
    half4 i = image.eval(clamp(coord + float2(r.x, r.y), float2(0.0), size));
    half3 rgb = max(max(max(a.rgb, b.rgb), max(d.rgb, e.rgb)), max(max(f.rgb, g.rgb), max(h.rgb, i.rgb)));
    return half4(rgb, max(centre.a, max(max(a.a,b.a), max(max(d.a,e.a), max(max(f.a,g.a), max(h.a,i.a))))));
}
""",
    },
}

FILTER_CLASS = {
    "brightness": "GPUImageBrightnessFilter.java", "contrast": "GPUImageContrastFilter.java",
    "saturation": "GPUImageSaturationFilter.java", "gamma": "GPUImageGammaFilter.java",
    "exposure": "GPUImageExposureFilter.java", "rgb": "GPUImageRGBFilter.java",
    "hue": "GPUImageHueFilter.java", "white_balance": "GPUImageWhiteBalanceFilter.java",
    "monochrome": "GPUImageMonochromeFilter.java", "false_color": "GPUImageFalseColorFilter.java",
    "invert": "GPUImageColorInvertFilter.java", "solarize": "GPUImageSolarizeFilter.java",
    "vibrance": "GPUImageVibranceFilter.java", "luminance_threshold": "GPUImageLuminanceThresholdFilter.java",
    "posterize": "GPUImagePosterizeFilter.java", "emboss": "GPUImageEmbossFilter.java",
    "halftone": "GPUImageHalftoneFilter.java", "crosshatch": "GPUImageCrosshatchFilter.java",
    "sobel": "GPUImageSobelEdgeDetectionFilter.java", "sketch": "GPUImageSketchFilter.java",
    "toon": "GPUImageToonFilter.java", "box_blur": "GPUImageBoxBlurFilter.java",
    "gaussian_blur": "GPUImageGaussianBlurFilter.java", "zoom_blur": "GPUImageZoomBlurFilter.java",
    "swirl": "GPUImageSwirlFilter.java", "bulge": "GPUImageBulgeDistortionFilter.java",
    "sphere_refraction": "GPUImageSphereRefractionFilter.java", "sepia": "GPUImageSepiaToneFilter.java",
    "levels": "GPUImageLevelsFilter.java", "haze": "GPUImageHazeFilter.java",
    "highlight_shadow": "GPUImageHighlightShadowFilter.java", "cga": "GPUImageCGAColorspaceFilter.java",
    "laplacian": "GPUImageLaplacianFilter.java", "dilation": "GPUImageDilationFilter.java",
    "grayscale": "GPUImageGrayscaleFilter.java", "pixelation": "GPUImagePixelationFilter.java",
    "vignette": "GPUImageVignetteFilter.java", "sharpen": "GPUImageSharpenFilter.java",
    "color_balance": "GPUImageColorBalanceFilter.java", "smooth_toon": "GPUImageSmoothToonFilter.java",
    "glass_sphere": "GPUImageGlassSphereFilter.java", "bilateral_blur": "GPUImageBilateralBlurFilter.java",
    "kuwahara": "GPUImageKuwaharaFilter.java", "transform": "GPUImageTransformFilter.java",
}

BOX_BLUR_SKSL = r"""
uniform shader image;
uniform float2 size;
uniform float strength;

// Independently authored SkSL compatibility renderer using a square box kernel.
half4 main(float2 coord) {
    float radius = clamp(strength * 64.0, 0.0, 64.0);
    float4 accum = float4(0.0);
    for (int y = -3; y <= 3; y++) {
        for (int x = -3; x <= 3; x++) {
            float2 offset = float2(float(x), float(y)) * (radius / 3.0);
            accum += float4(image.eval(clamp(coord + offset, float2(0.0), size)));
        }
    }
    return half4(accum / 49.0);
}
"""

GAUSSIAN_BLUR_SKSL = r"""
uniform shader image;
uniform float2 size;
uniform float strength;

// Independently authored SkSL compatibility renderer using a normalized Gaussian kernel.
half4 main(float2 coord) {
    float radius = clamp(strength * 48.0, 0.0, 48.0);
    float4 accum = float4(0.0);
    float total = 0.0;
    for (int y = -3; y <= 3; y++) {
        for (int x = -3; x <= 3; x++) {
            float2 tap = float2(float(x), float(y));
            float weight = exp(-0.5 * dot(tap, tap) / 4.0);
            float2 offset = tap * (radius / 3.0);
            accum += float4(image.eval(clamp(coord + offset, float2(0.0), size))) * weight;
            total += weight;
        }
    }
    return half4(accum / max(total, 0.0001));
}
"""

def main() -> None:
    am = Path(os.environ["ABSENTMOTION_DIR"]).resolve()
    upstream = Path(os.environ["GPUIMAGE_DIR"]).resolve()
    if not am.is_dir() or not upstream.is_dir():
        raise SystemExit("ABSENTMOTION_DIR and GPUIMAGE_DIR must point to checked-out source")
    readme = (upstream / "README.md").read_text(encoding="utf-8")
    if "Apache License, Version 2.0" not in readme:
        raise SystemExit("Pinned GPUImage checkout has no Apache-2.0 licence statement")
    source_root = upstream / SOURCE_DIR
    missing = [name for name in FILTER_CLASS.values() if not (source_root / name).is_file()]
    if missing:
        raise SystemExit("GPUImage source is missing filters: " + ", ".join(missing))
    # The pinned Android GPUImage repository is Apache-2.0 licensed at repository
    # level. Individual historical filter classes do not all repeat that header.
    # These Java files are inspected as references only; this importer writes our
    # clean-room SkSL renderers and does not copy upstream Java/GLSL implementation.
    missing_file_headers = []
    for source_name in FILTER_CLASS.values():
        java = (source_root / source_name).read_text(encoding="utf-8", errors="replace")
        if "Licensed under the Apache License, Version 2.0" not in java:
            missing_file_headers.append(source_name)
    print(
        f"Verified all {len(FILTER_CLASS)} upstream reference classes; "
        f"{len(missing_file_headers)} omit repeated per-file notices under the repository-level Apache-2.0 licence."
    )

    assets = am / "shared/assets/effects"
    index_path = assets / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(index, list) or not all(isinstance(item, str) for item in index):
        raise SystemExit("AbsentMotion effects/index.json must be a string array")

    # Attach the public GPUImage names to a real native AM effect so searching by
    # either product/filter name resolves to the same SkSL renderer.
    applied = []
    for slug, (effect_id, aliases) in ALIASES.items():
        path = assets / f"{effect_id}.json"
        if effect_id not in index or not path.is_file():
            raise SystemExit(f"Native AM equivalent does not exist: {effect_id}")
        definition = json.loads(path.read_text(encoding="utf-8"))
        current = definition.get("aliases", [])
        if not isinstance(current, list):
            raise SystemExit(f"Malformed aliases for native AM effect: {effect_id}")
        for alias in aliases:
            if alias not in current:
                current.append(alias)
        definition["aliases"] = current
        path.write_text(json.dumps(definition, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # Create a separate, visible catalogue card for every GPUImage filter.
        # It reuses the matched AM effect's own SkSL passes and parameters, so
        # selecting the card runs the native AM renderer, not an external plugin.
        card_id = f"gpuimage_{slug}"
        card = dict(definition)
        card["id"] = card_id
        card["name"] = aliases[-1]
        if effect_id in {"boxblur", "gaussianblur"} and not definition.get("sksl"):
            # These native-only definitions have no reusable SkSL, and their
            # native renderer is keyed to the original effect id, not this card id.
            # Give each compatibility card a distinct, executable SkSL renderer.
            card["native"] = False
            card["params"] = [p for p in definition.get("params", []) if not p.get("hidden")]
            if card["params"]:
                card["params"][0]["label"] = "模糊强度"
            if effect_id == "boxblur":
                card["sksl"] = BOX_BLUR_SKSL
                card["description"] = "GPUImage 兼容目录项；由独立 SkSL 方框模糊渲染器执行，可调模糊强度。"
            else:
                card["sksl"] = GAUSSIAN_BLUR_SKSL
                card["description"] = "GPUImage 兼容目录项；由独立 SkSL 高斯模糊渲染器执行，可调模糊强度。"
        else:
            card["description"] = (
                f"GPUImage 兼容目录项；使用 AM 原生“{definition.get('name', effect_id)}”渲染路径。" 
                "参数和视觉效果按 AM 原生实现提供，并非逐像素复制上游滤镜。"
            )
        card_aliases = list(card.get("aliases", []))
        for alias in aliases:
            if alias not in card_aliases:
                card_aliases.append(alias)
        card["aliases"] = card_aliases
        card_path = assets / f"{card_id}.json"
        card_path.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if card_id not in index:
            index.append(card_id)
        applied.append({"gpuimage_filter": slug, "native_effect": effect_id, "catalogue_card": card_id})

    # Add independent native SkSL renderers only where AM has no close native match.
    for key, definition in NEW_EFFECTS.items():
        data = {"id": key, **definition}
        encoded = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        (assets / f"{key}.json").write_text(encoded, encoding="utf-8")
        if key not in index:
            index.append(key)
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    license_section = readme.split("## License", 1)[-1].strip()
    if "Apache License, Version 2.0" not in license_section:
        raise SystemExit("Could not extract GPUImage Apache-2.0 licence text")
    license_dir = assets / "licenses"
    license_dir.mkdir(parents=True, exist_ok=True)
    (license_dir / "GPUIMAGE-APACHE-2.0.txt").write_text(license_section + "\n", encoding="utf-8")
    (assets / "GPUIMAGE-NOTICE.txt").write_text(
        "GPUImage filter compatibility mapping for AbsentMotion.\n"
        "Reference: https://github.com/wasabeef/android-gpuimage\n"
        f"Pinned commit: {UPSTREAM_COMMIT}\n"
        "Apache-2.0 is retained for the referenced upstream source.\n"
        "New SkSL snippets in this pack are clean-room compatibility implementations; no GPUImage Java class or binary is bundled.\n"
        "See licenses/GPUIMAGE-APACHE-2.0.txt.\n",
        encoding="utf-8",
    )

    for key in index:
        definition_path = assets / f"{key}.json"
        if not definition_path.is_file():
            continue
        data = json.loads(definition_path.read_text(encoding="utf-8"))
        if data.get("id") != key:
            raise SystemExit(f"Invalid AM effect catalog entry: {key}")
        if key in NEW_EFFECTS and (not data.get("sksl") or not data.get("params")):
            raise SystemExit(f"New GPUImage SkSL effect incomplete: {key}")
    print(f"Added {len(applied)} visible GPUImage-compatible AM cards using native SkSL, plus {len(NEW_EFFECTS)} independent SkSL effects.")
    print("All imported effects are indexed; their rendering remains inside AbsentMotion's native SkSL pipeline.")


if __name__ == "__main__":
    main()
