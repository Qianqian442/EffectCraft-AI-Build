#!/usr/bin/env python3
"""Build a licensed clean-room GPUImage-compatible WASM effect pack for Ae."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

UPSTREAM_COMMIT = "ceea576ec931c2968431ad46f1fb2e6d68a542e2"
MARKER = "EFFECTCRAFT_ANDROID_GPUIMAGE_COMPAT_PACK_V1"
BUILTIN_VERSION = "5.5.0"
WIDTH = {"slider": 1, "angle": 1, "checkbox": 1, "popup": 1, "point": 2, "color": 4}

# Each portable Rust/WASM renderer is a clean-room implementation of the documented filter
# behaviour. The upstream Java/GLSL sources are audited for attribution and API semantics; they
# are not copied into the Ae renderer or represented as a binary-compatible Android library.
MODULES = {
    "brightness": ("org.gpuimage.brightness", "GPUImageBrightnessFilter.java", 1),
    "contrast": ("org.gpuimage.contrast", "GPUImageContrastFilter.java", 1),
    "saturation": ("org.gpuimage.saturation", "GPUImageSaturationFilter.java", 1),
    "gamma": ("org.gpuimage.gamma", "GPUImageGammaFilter.java", 1),
    "exposure": ("org.gpuimage.exposure", "GPUImageExposureFilter.java", 1),
    "rgb": ("org.gpuimage.rgb", "GPUImageRGBFilter.java", 3),
    "hue": ("org.gpuimage.hue", "GPUImageHueFilter.java", 1),
    "white_balance": ("org.gpuimage.white-balance", "GPUImageWhiteBalanceFilter.java", 2),
    "monochrome": ("org.gpuimage.monochrome", "GPUImageMonochromeFilter.java", 5),
    "false_color": ("org.gpuimage.false-color", "GPUImageFalseColorFilter.java", 9),
    "invert": ("org.gpuimage.invert", "GPUImageColorInvertFilter.java", 1),
    "solarize": ("org.gpuimage.solarize", "GPUImageSolarizeFilter.java", 2),
    "vibrance": ("org.gpuimage.vibrance", "GPUImageVibranceFilter.java", 1),
    "luminance_threshold": ("org.gpuimage.luminance-threshold", "GPUImageLuminanceThresholdFilter.java", 2),
    "posterize": ("org.gpuimage.posterize", "GPUImagePosterizeFilter.java", 1),
    "emboss": ("org.gpuimage.emboss", "GPUImageEmbossFilter.java", 2),
    "halftone": ("org.gpuimage.halftone", "GPUImageHalftoneFilter.java", 2),
    "crosshatch": ("org.gpuimage.crosshatch", "GPUImageCrosshatchFilter.java", 2),
    "sobel": ("org.gpuimage.sobel", "GPUImageSobelEdgeDetectionFilter.java", 2),
    "sketch": ("org.gpuimage.sketch", "GPUImageSketchFilter.java", 2),
    "toon": ("org.gpuimage.toon", "GPUImageToonFilter.java", 3),
    "box_blur": ("org.gpuimage.box-blur", "GPUImageBoxBlurFilter.java", 2),
    "gaussian_blur": ("org.gpuimage.gaussian-blur", "GPUImageGaussianBlurFilter.java", 2),
    "zoom_blur": ("org.gpuimage.zoom-blur", "GPUImageZoomBlurFilter.java", 5),
    "swirl": ("org.gpuimage.swirl", "GPUImageSwirlFilter.java", 4),
    "bulge": ("org.gpuimage.bulge", "GPUImageBulgeDistortionFilter.java", 4),
    "sphere_refraction": ("org.gpuimage.sphere-refraction", "GPUImageSphereRefractionFilter.java", 4),
    "sepia": ("org.gpuimage.sepia", "GPUImageSepiaToneFilter.java", 1),
    "levels": ("org.gpuimage.levels", "GPUImageLevelsFilter.java", 5),
    "haze": ("org.gpuimage.haze", "GPUImageHazeFilter.java", 2),
    "highlight_shadow": ("org.gpuimage.highlight-shadow", "GPUImageHighlightShadowFilter.java", 2),
    "cga": ("org.gpuimage.cga", "GPUImageCGAColorspaceFilter.java", 2),
    "laplacian": ("org.gpuimage.laplacian", "GPUImageLaplacianFilter.java", 2),
    "dilation": ("org.gpuimage.dilation", "GPUImageDilationFilter.java", 1),
    "grayscale": ("org.gpuimage.grayscale", "GPUImageGrayscaleFilter.java", 1),
    "pixelation": ("org.gpuimage.pixelation", "GPUImagePixelationFilter.java", 2),
    "vignette": ("org.gpuimage.vignette", "GPUImageVignetteFilter.java", 3),
    "sharpen": ("org.gpuimage.sharpen", "GPUImageSharpenFilter.java", 3),
    "color_balance": ("org.gpuimage.color-balance", "GPUImageColorBalanceFilter.java", 3),
    "smooth_toon": ("org.gpuimage.smooth-toon", "GPUImageSmoothToonFilter.java", 3),
    "glass_sphere": ("org.gpuimage.glass-sphere", "GPUImageGlassSphereFilter.java", 5),
    "bilateral_blur": ("org.gpuimage.bilateral-blur", "GPUImageBilateralBlurFilter.java", 3),
    "kuwahara": ("org.gpuimage.kuwahara", "GPUImageKuwaharaFilter.java", 2),
    "transform": ("org.gpuimage.transform", "GPUImageTransformFilter.java", 5),
}
EXPORTS = (b"ec_api_version", b"ec_manifest_ptr", b"ec_manifest_len", b"ec_alloc", b"ec_render")
RUST_FILE = Path(__file__).with_name("gpuimage_compat_effects_pack.rs")


def fail(message: str) -> None:
    raise SystemExit(message)


def parse_manifest(source: str, slug: str, effect_id: str, width: int) -> dict:
    pattern = rf'#\[cfg\(gpuimage_{re.escape(slug)}\)\]\s*const MANIFEST: &str = r#"(.*?)"#;'
    match = re.search(pattern, source, re.S)
    if not match:
        fail(f"缺少 GPUImage 兼容效果清单：{slug}")
    data = json.loads(match.group(1))
    if data.get("api") != 1 or data.get("id") != effect_id:
        fail(f"效果接口版本或标识错误：{slug}")
    params = data.get("params")
    if not isinstance(params, list) or not params:
        fail(f"效果缺少参数：{slug}")
    flattened = 0
    ids: set[str] = set()
    labels = [data.get("name"), data.get("category"), data.get("description"), data.get("author")]
    names: set[str] = set()
    for param in params:
        pid = param.get("id")
        name = param.get("name")
        kind = param.get("type")
        if not isinstance(pid, str) or not pid or pid in ids:
            fail(f"参数标识为空或重复：{slug}/{pid}")
        if not isinstance(name, str) or not name or name in names:
            fail(f"参数名称为空或重复：{slug}/{name}")
        ids.add(pid)
        names.add(name)
        labels.append(name)
        labels.extend(param.get("options", []))
        if kind not in WIDTH:
            fail(f"不支持的参数类型：{slug}/{kind}")
        flattened += WIDTH[kind]
        if kind == "slider":
            lo, hi, default = param.get("min"), param.get("max"), param.get("default")
            if not all(isinstance(v, (int, float)) for v in (lo, hi, default)) or lo > hi or not lo <= default <= hi:
                fail(f"滑块数值范围无效：{slug}/{pid}")
        if kind == "popup":
            options, default = param.get("options"), param.get("default")
            if not isinstance(options, list) or len(options) < 2 or not isinstance(default, int) or not 0 <= default < len(options):
                fail(f"下拉选项或默认值无效：{slug}/{pid}")
        if kind == "point":
            default = param.get("default", [0.5, 0.5])
            if not isinstance(default, list) or len(default) != 2 or not all(isinstance(v, (int, float)) for v in default):
                fail(f"坐标默认值无效：{slug}/{pid}")
        if kind == "color":
            default = param.get("default")
            if not isinstance(default, list) or len(default) != 4 or not all(isinstance(v, (int, float)) for v in default):
                fail(f"颜色默认值无效：{slug}/{pid}")
    if flattened != width:
        fail(f"渲染参数布局不匹配：{slug}，清单={flattened}，渲染器={width}")
    if any(not isinstance(label, str) or not label.strip() or re.search(r"[A-Za-z]", label) for label in labels):
        fail(f"效果浏览器中存在未汉化文字：{slug}")
    return data


def main() -> None:
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    artcraft = Path(os.environ["ARTCRAFT_DIR"]).resolve()
    upstream = Path(os.environ["GPUIMAGE_DIR"]).resolve()
    if not all(p.is_dir() for p in (effectcraft, artcraft, upstream)):
        fail("EFFECTCRAFT_DIR、ARTCRAFT_DIR 和 GPUIMAGE_DIR 必须指向有效源码目录")

    readme_path = upstream / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    if "Apache License, Version 2.0" not in readme or "Copyright 2018 CyberAgent, Inc." not in readme:
        fail("GPUImage 上游 README 缺少预期的 Apache-2.0 许可与版权声明")

    source_dir = upstream / "library/src/main/java/jp/co/cyberagent/android/gpuimage/filter"
    missing_sources = [filename for _, filename, _ in MODULES.values() if not (source_dir / filename).is_file()]
    if missing_sources:
        fail("GPUImage 上游源码缺少选定滤镜文件：" + ", ".join(missing_sources))
    # The pinned repository is Apache-2.0 licensed at project level. Some older
    # individual filter classes do not repeat the SPDX/header block, which does not
    # change the repository licence. We only inspect these files as references and
    # ship clean-room Rust/WASM implementations, not the Java or GLSL source itself.
    missing_file_headers = []
    for _, filename, _ in MODULES.values():
        java_source = (source_dir / filename).read_text(encoding="utf-8", errors="replace")
        if "Licensed under the Apache License, Version 2.0" not in java_source:
            missing_file_headers.append(filename)
    print(
        f"Verified all {len(MODULES)} pinned upstream filter reference files; "
        f"{len(missing_file_headers)} omit a repeated per-file notice and inherit the repository-level Apache-2.0 licence."
    )

    source = RUST_FILE.read_text(encoding="utf-8")
    rustc = os.environ.get("RUSTC", "rustc")
    output = effectcraft / "assets" / "gpuimage-compat"
    output.mkdir(parents=True, exist_ok=True)
    records = []
    for slug, (effect_id, _, width) in MODULES.items():
        manifest = parse_manifest(source, slug, effect_id, width)
        wasm_path = output / f"ec_gpuimage_{slug}.wasm"
        command = [
            rustc, "--edition=2024", "--target=wasm32-unknown-unknown",
            "--crate-type=cdylib", "-C", "opt-level=3", "-C", "panic=abort",
            "--cfg", f"gpuimage_{slug}", str(RUST_FILE), "-o", str(wasm_path),
        ]
        print("编译开源兼容滤镜：", slug)
        subprocess.run(command, check=True)
        blob = wasm_path.read_bytes()
        if len(blob) < 1024 or blob[:8] != b"\x00asm\x01\x00\x00\x00":
            fail(f"WASM 文件无效：{wasm_path.name}")
        if effect_id.encode() not in blob:
            fail(f"WASM 效果标识缺失：{slug}")
        missing_exports = [symbol.decode() for symbol in EXPORTS if symbol not in blob]
        if missing_exports:
            fail(f"WASM 接口导出缺失：{slug}/{missing_exports}")
        records.append({
            "id": effect_id, "file": wasm_path.name, "name": manifest["name"],
            "category": manifest["category"], "parameters": len(manifest["params"]),
            "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(),
            "upstream_filter": MODULES[slug][1],
        "upstream_source_reference_only": True,
        })

    # Keep the upstream license text and a source-specific notice beside the effect pack.
    license_text = readme.split("## License", 1)[-1].strip()
    if "Apache License, Version 2.0" not in license_text or "CyberAgent, Inc." not in license_text:
        fail("无法从上游 README 中提取完整 Apache-2.0 许可文本")
    (output / "LICENSE-APACHE-2.0.txt").write_text(license_text + "\n", encoding="utf-8")
    notice = (
        "GPUImage-compatible effect pack for Ae\n"
        f"Reference source: https://github.com/wasabeef/android-gpuimage/tree/{UPSTREAM_COMMIT}\n"
        "Copyright (C) 2018 CyberAgent, Inc. for the referenced GPUImage project.\n"
        "The included Rust/WASM renderers are clean-room compatibility implementations; "
        "the upstream Android Java/GLSL implementation is not bundled.\n"
        "Some individual upstream reference files omit repeated licence headers; the pinned repository-level Apache-2.0 notice applies.\n"
        "See LICENSE-APACHE-2.0.txt for the upstream licence text.\n"
    )
    (output / "NOTICE.txt").write_text(notice, encoding="utf-8")
    bundle = {
        "name": "开源兼容滤镜包", "version": "1.0.0", "api": 1,
        "upstream": "wasabeef/android-gpuimage", "upstream_commit": UPSTREAM_COMMIT,
        "licence": "Apache-2.0", "implementation": "clean-room Rust/WASM CPU renderer",
        "effects": records,
    }
    (output / "bundle.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    builder_path = artcraft / "lib" / "build-common.sh"
    builder = builder_path.read_text(encoding="utf-8")
    required_version = f'const BUILTIN_EFFECTS_VERSION: &str = "{BUILTIN_VERSION}";'
    if required_version not in builder:
        fail(f"Android 内置效果安装版本必须为 {BUILTIN_VERSION}")
    if MARKER not in builder:
        # Accept both the fixed-size production array and the slice declaration used by CI
        # fixtures. Locate the declaration structurally; indentation and array length may vary.
        declarations = list(re.finditer(
            r'(?m)^(?P<indent>[ \t]*)let\s+bundled_modules:[^\n]*=\s*&?\[\s*\n',
            builder,
        ))
        if len(declarations) != 1:
            fail(f"应恰好找到一个 bundled_modules 数组，实际找到 {len(declarations)} 个；拒绝盲目修改")
        declaration = declarations[0]

        line_end = builder.find("\n", declaration.start())
        if line_end < 0:
            fail("bundled_modules 声明行不完整")
        declaration_line = builder[declaration.start():line_end]
        size_match = re.search(r';\s*(\d+)\s*\]\s*=\s*&?\[\s*$', declaration_line)
        if size_match:
            current_count = int(size_match.group(1))
            declaration_line = (
                declaration_line[:size_match.start(1)]
                + str(current_count + len(MODULES))
                + declaration_line[size_match.end(1):]
            )
            builder = builder[:declaration.start()] + declaration_line + builder[line_end:]
            declarations = list(re.finditer(
                r'(?m)^(?P<indent>[ \t]*)let\s+bundled_modules:[^\n]*=\s*&?\[\s*\n',
                builder,
            ))
            if len(declarations) != 1:
                fail("更新 bundled_modules 固定数组长度后无法重新定位声明")
            declaration = declarations[0]

        body = builder[declaration.end():]
        first_entry = re.search(r'(?m)^(?P<indent>[ \t]*)\(', body)
        entry_indent = first_entry.group("indent") if first_entry else declaration.group("indent") + "    "
        entries = "".join(
            f'{entry_indent}("ec_gpuimage_{slug}.wasm", include_bytes!("../../../assets/gpuimage-compat/ec_gpuimage_{slug}.wasm")),\n'
            for slug in MODULES
        )
        builder = builder[:declaration.end()] + entries + builder[declaration.end():]
        marker_line = f'{declaration.group("indent")}// {MARKER}\n'
        builder = builder[:declaration.start()] + marker_line + builder[declaration.start():]
        builder_path.write_text(builder, encoding="utf-8")
    else:
        missing = [
            f'include_bytes!("../../../assets/gpuimage-compat/ec_gpuimage_{slug}.wasm")'
            for slug in MODULES
            if f'include_bytes!("../../../assets/gpuimage-compat/ec_gpuimage_{slug}.wasm")' not in builder
        ]
        if missing:
            fail("GPUImage 插件包标记存在但内置模块引用不完整：" + "; ".join(missing))

    print(f"已编译并登记 {len(records)} 个 GPUImage 兼容滤镜。")
    print("许可：Apache-2.0；实现：独立 Rust/WASM 渲染器；清单及 NOTICE 已写入效果资源目录。")


if __name__ == "__main__":
    main()
, declaration_line)
        if size_match:
            current_count = int(size_match.group(1))
            declaration_line = (
                declaration_line[:size_match.start(1)]
                + str(current_count + len(MODULES))
                + declaration_line[size_match.end(1):]
            )
            builder = builder[:declaration.start()] + declaration_line + builder[line_end:]
            declarations = list(re.finditer(
                r'(?m)^(?P<indent>[ \\t]*)let\\s+bundled_modules:[^\\n]*=\\s*&?\\[\\s*\\n',
                builder,
            ))
            if len(declarations) != 1:
                fail("更新 bundled_modules 固定数组长度后无法重新定位声明")
            declaration = declarations[0]

        body = builder[declaration.end():]
        first_entry = re.search(r'(?m)^(?P<indent>[ \\t]*)\\(', body)
        entry_indent = first_entry.group("indent") if first_entry else declaration.group("indent") + "    "
        entries = "".join(
            f'{entry_indent}("ec_gpuimage_{slug}.wasm", include_bytes!("../../../assets/gpuimage-compat/ec_gpuimage_{slug}.wasm")),\\n'
            for slug in MODULES
        )
        builder = builder[:declaration.end()] + entries + builder[declaration.end():]
        # Put the marker directly above the declaration so a second invocation can verify
        # completeness instead of inserting a duplicate module set.
        marker_line = f'{declaration.group("indent")}// {MARKER}\\n'
        builder = builder[:declaration.start()] + marker_line + builder[declaration.start():]
        builder_path.write_text(builder, encoding="utf-8")
    else:
        missing = [
            f'include_bytes!("../../../assets/gpuimage-compat/ec_gpuimage_{slug}.wasm")'
            for slug in MODULES
            if f'include_bytes!("../../../assets/gpuimage-compat/ec_gpuimage_{slug}.wasm")' not in builder
        ]
        if missing:
            fail("GPUImage 插件包标记存在但内置模块引用不完整：" + "; ".join(missing))

    print(f"已编译并登记 {len(records)} 个 GPUImage 兼容滤镜。")
    print("许可：Apache-2.0；实现：独立 Rust/WASM 渲染器；清单及 NOTICE 已写入效果资源目录。")


if __name__ == "__main__":
    main()
