#!/usr/bin/env python3
"""Build and register isolated Chinese advanced effects for the Android Ae renderer."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

MODULES = {
    "vignette": "org.effectcraft.advanced.vignette",
    "chromatic": "org.effectcraft.advanced.chromatic",
    "kaleidoscope": "org.effectcraft.advanced.kaleidoscope",
    "grain": "org.effectcraft.advanced.film-grain",
    "pixelate": "org.effectcraft.advanced.pixelate",
    "edge": "org.effectcraft.advanced.edge",
    "scanlines": "org.effectcraft.advanced.scanlines",
    "glitch": "org.effectcraft.advanced.glitch",
    "cube3d": "org.effectcraft.advanced.3d-cube",
    "sphere3d": "org.effectcraft.advanced.3d-sphere",
    "cylinder3d": "org.effectcraft.advanced.3d-cylinder",
    "particles": "org.effectcraft.advanced.cinematic-particles",
    "ne_deep_glow": "org.effectcraft.necompat.deep-glow",
    "ne_radial_rays": "org.effectcraft.necompat.radial-rays",
    "ne_linear_streaks": "org.effectcraft.necompat.linear-streaks",
    "ne_magic_sharp": "org.effectcraft.necompat.magic-sharp",
    "ne_gradient_ramp": "org.effectcraft.necompat.gradient-ramp",
    "ne_camera_shake": "org.effectcraft.necompat.camera-shake",
    "ne_ripple": "org.effectcraft.necompat.ripple",
    "gpuimage_adaptive_threshold": "org.effectcraft.gpuimage.adaptive-threshold",
    "gpuimage_lbp": "org.effectcraft.gpuimage.local-binary-pattern",
    "gpuimage_polka_dot": "org.effectcraft.gpuimage.polka-dot",
    "gpuimage_perlin": "org.effectcraft.gpuimage.perlin-noise",
    "gpuimage_threshold_sketch": "org.effectcraft.gpuimage.threshold-sketch",
    "gpuimage_tilt_shift": "org.effectcraft.gpuimage.tilt-shift",
}
MARKER = "EFFECTCRAFT_ANDROID_ADVANCED_MOBILE_EFFECTS_V1"
ANCHOR = '            ("ec_sapphire_textureflux.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_textureflux.wasm")),\n'
WIDTH = {"slider": 1, "angle": 1, "checkbox": 1, "popup": 1, "point": 2, "color": 4}
EXPECTED_ANGLE_CONTROLS = {
    "chromatic": {"angle"},
    "kaleidoscope": {"rotation"},
    "cube3d": {"rotation_x", "rotation_y", "rotation_z", "light_angle"},
    "sphere3d": {"rotation_x", "rotation_y", "rotation_z", "light_angle"},
    "cylinder3d": {"rotation_x", "rotation_y", "rotation_z", "light_angle"},
    "particles": {"angle"},
    "ne_radial_rays": {"phase"},
    "ne_linear_streaks": {"angle"},
    "ne_gradient_ramp": {"angle"},
    "ne_camera_shake": {"angle"},
    "gpuimage_polka_dot": {"angle"},
}

def load_manifest(source: str, name: str, expected_id: str) -> dict:
    pattern = rf'#\[cfg\(advanced_{re.escape(name)}\)\]\s*const MANIFEST: &str = r#"(.*?)"#;'
    match = re.search(pattern, source, re.S)
    if not match:
        raise SystemExit(f"缺少高级效果清单：{name}")
    data = json.loads(match.group(1))
    if data.get("api") != 1 or data.get("id") != expected_id:
        raise SystemExit(f"效果标识或接口版本错误：{name}")
    labels = [data.get("name"), data.get("category"), data.get("description"), data.get("author")]
    params = data.get("params")
    if not isinstance(params, list) or not params:
        raise SystemExit(f"效果没有参数：{name}")
    ids = []
    flattened = 0
    for item in params:
        labels.append(item.get("name"))
        labels.extend(item.get("options", []))
        ids.append(item.get("id"))
        kind = item.get("type")
        if kind not in WIDTH:
            raise SystemExit(f"不支持的参数类型：{name}/{kind}")
        flattened += WIDTH[kind]
        if kind == "slider":
            lo, hi, default = item.get("min"), item.get("max"), item.get("default")
            if not all(isinstance(v, (int, float)) for v in (lo, hi, default)) or lo > hi or not lo <= default <= hi:
                raise SystemExit(f"参数范围无效：{name}/{item.get('id')}")
        if kind == "popup":
            options, default = item.get("options"), item.get("default")
            if not isinstance(options, list) or len(options) < 2 or any(not isinstance(v, str) or not v for v in options):
                raise SystemExit(f"下拉选项缺失或无效：{name}/{item.get('id')}")
            if not isinstance(default, int) or not 0 <= default < len(options):
                raise SystemExit(f"下拉默认值超出选项范围：{name}/{item.get('id')}")
    expected_angles = EXPECTED_ANGLE_CONTROLS.get(name, set())
    actual_params = {item.get("id"): item for item in params}
    for param_id in expected_angles:
        if param_id not in actual_params or actual_params[param_id].get("type") != "angle":
            raise SystemExit(f"方向/旋转参数必须使用原生角度盘：{name}/{param_id}")
    if any(not isinstance(v, str) or not v.strip() or re.search(r"[A-Za-z]", v) for v in labels):
        raise SystemExit(f"效果界面含有未汉化文字：{name}")
    if len(ids) != len(set(ids)) or any(not isinstance(v, str) or not v for v in ids):
        raise SystemExit(f"参数标识为空或重复：{name}")
    parameter_names = [item.get("name") for item in params]
    if len(parameter_names) != len(set(parameter_names)):
        raise SystemExit(f"同一效果中存在重复参数名称，拒绝生成含糊的控制项：{name}")
    expected_flattened = {"vignette": 6, "chromatic": 4, "kaleidoscope": 4, "grain": 5,
                          "pixelate": 2, "edge": 4, "scanlines": 5, "glitch": 5,
                          "cube3d": 8, "sphere3d": 8, "cylinder3d": 8, "particles": 25,
                          "ne_deep_glow": 5, "ne_radial_rays": 7, "ne_linear_streaks": 5,
                          "ne_magic_sharp": 4, "ne_gradient_ramp": 11, "ne_camera_shake": 6,
                          "ne_ripple": 6,
                          "gpuimage_adaptive_threshold": 4, "gpuimage_lbp": 4,
                          "gpuimage_polka_dot": 5, "gpuimage_perlin": 13,
                          "gpuimage_threshold_sketch": 4, "gpuimage_tilt_shift": 6}
    if flattened != expected_flattened[name]:
        raise SystemExit(f"参数布局不匹配：{name}，清单={flattened}，渲染器={expected_flattened}")
    return data

def main() -> None:
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    artcraft = Path(os.environ["ARTCRAFT_DIR"]).resolve()
    source = Path(__file__).with_name("advanced_mobile_effects_pack.rs")
    rustc = os.environ.get("RUSTC", "rustc")
    text = source.read_text(encoding="utf-8")
    output = effectcraft / "assets" / "advanced-mobile-compat"
    output.mkdir(parents=True, exist_ok=True)
    records = []
    for name, effect_id in MODULES.items():
        manifest = load_manifest(text, name, effect_id)
        target = output / f"ec_advanced_{name}.wasm"
        command = [rustc, "--edition=2024", "--target=wasm32-unknown-unknown",
                   "--crate-type=cdylib", "-C", "opt-level=3", "-C", "panic=abort",
                   "--cfg", f"advanced_{name}", str(source), "-o", str(target)]
        print("编译高级移动效果：", " ".join(command))
        subprocess.run(command, check=True)
        blob = target.read_bytes()
        if len(blob) < 1024 or blob[:8] != b"\x00asm\x01\x00\x00\x00":
            raise SystemExit(f"WASM 文件无效：{target}")
        if effect_id.encode() not in blob:
            raise SystemExit(f"WASM 效果标识缺失：{name}")
        for symbol in (b"ec_api_version", b"ec_manifest_ptr", b"ec_manifest_len", b"ec_alloc", b"ec_render"):
            if symbol not in blob:
                raise SystemExit(f"WASM 接口缺失：{name}/{symbol.decode()}")
        records.append({"id": effect_id, "file": target.name, "bytes": len(blob),
                        "sha256": hashlib.sha256(blob).hexdigest(), "api": 1,
                        "name": manifest["name"], "parameter_count": len(manifest["params"])})
    bundle = {"name": "高级移动视觉效果包", "version": "1.4.0",
              "format": "效果工坊安全隔离效果模块", "desktop_binary_support": False, "effects": records}
    (output / "bundle.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    builder = artcraft / "lib" / "build-common.sh"
    if not builder.is_file():
        raise SystemExit(f"找不到 Android 内置插件清单：{builder}")
    build_text = builder.read_text(encoding="utf-8")
    required_version = 'const BUILTIN_EFFECTS_VERSION: &str = "5.5.0";'
    if required_version not in build_text:
        raise SystemExit("Android built-in effect cache version must be 5.5.0 so updated WASM modules overwrite older installations")
    entries = "".join(
        f'            ("ec_advanced_{name}.wasm", include_bytes!("../../../assets/advanced-mobile-compat/ec_advanced_{name}.wasm")),\n'
        for name in MODULES
    )
    if MARKER not in build_text:
        if build_text.count(ANCHOR) != 1:
            raise SystemExit("无法唯一定位内置效果数组，拒绝盲目修改构建脚本")

        # The original Android startup patch declares a fixed-size array. Later
        # licensed-pack integration widens it to a slice. Accept both forms and
        # always normalize to a slice before adding the 25-module batch.
        declarations = (
            'let bundled_modules: &[(&str, &[u8])] = &[',
            'let bundled_modules: [(&str, &[u8]); 13] = [',
        )
        found = [item for item in declarations if item in build_text]
        if len(found) != 1:
            raise SystemExit(
                "无法唯一识别 Android 内置 WASM 模块表声明；拒绝把效果追加到未知结构。"
            )
        declaration = found[0]
        if declaration != declarations[0]:
            build_text = build_text.replace(declaration, declarations[0], 1)

        build_text = build_text.replace(ANCHOR, entries + ANCHOR, 1)
        if build_text.count(declarations[0]) != 1:
            raise SystemExit("内置 WASM 模块表规范化失败，未写入高级效果注册标记。")
        build_text = build_text.replace(
            declarations[0],
            f'// {MARKER}\n{declarations[0]}',
            1,
        )
        if MARKER not in build_text:
            raise SystemExit("高级效果注册标记写入失败。")
        builder.write_text(build_text, encoding="utf-8")
    else:
        missing = [f'include_bytes!("../../../assets/advanced-mobile-compat/ec_advanced_{name}.wasm")'
                   for name in MODULES if f'include_bytes!("../../../assets/advanced-mobile-compat/ec_advanced_{name}.wasm")' not in build_text]
        if missing:
            raise SystemExit("高级效果标记存在，但内置列表不完整：" + "；".join(missing))
    print(f"已编译并注册 {len(records)} 个简体中文高级效果模块。")
    print("所有效果均使用 Ae 的隔离 WASM 接口；未加载或执行外部电脑原生插件。")

if __name__ == "__main__":
    main()
