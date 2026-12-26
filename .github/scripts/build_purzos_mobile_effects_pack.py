#!/usr/bin/env python3
"""Build a licensed mobile WASM port of selected purzOS OFX effects."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

UPSTREAM_COMMIT = "a7adb40f5be5c5c26afdfed08de3b5ce6ec4990c"
MARKER = "EFFECTCRAFT_ANDROID_PURZOS_OFX_WASM_V1"
CACHE_OLD = 'const BUILTIN_EFFECTS_VERSION: &str = "5.6.0";'
CACHE_NEW = 'const BUILTIN_EFFECTS_VERSION: &str = "5.6.0";'
ANCHOR = '            ("ec_sapphire_textureflux.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_textureflux.wasm")),\n'

MODULES = {
    "pixel_sort": ("org.purzbeats.ofx.pixel-sort", "pixelsort/pixelsort.cpp"),
    "bloom": ("org.purzbeats.ofx.bloom", "bloom/bloom.cpp"),
    "chromatic_aberration": ("org.purzbeats.ofx.chromatic-aberration", "chromaticaberration/chromaticaberration.cpp"),
    "gradient_map": ("org.purzbeats.ofx.gradient-map", "gradientmap/gradientmap.cpp"),
    "duotone": ("org.purzbeats.ofx.duotone", "duotone/duotone.cpp"),
    "halation": ("org.purzbeats.ofx.halation", "halation/halation.cpp"),
    "twirl": ("org.purzbeats.ofx.twirl", "twirl/twirl.cpp"),
    "ripple": ("org.purzbeats.ofx.ripple", "ripple/ripple.cpp"),
    "fisheye": ("org.purzbeats.ofx.fisheye", "fisheye/fisheye.cpp"),
    "bulge": ("org.purzbeats.ofx.bulge", "bulge/bulge.cpp"),
    "mosaic": ("org.purzbeats.ofx.mosaic", "mosaic/mosaic.cpp"),
    "posterize": ("org.purzbeats.ofx.posterize", "posterize/posterize.cpp"),
}
WIDTH = {"slider": 1, "angle": 1, "checkbox": 1, "popup": 1, "point": 2, "color": 4}
EXPECTED_FLAT = {
    "pixel_sort": 5, "bloom": 4, "chromatic_aberration": 3,
    "gradient_map": 14, "duotone": 11, "halation": 5,
    "twirl": 4, "ripple": 5, "fisheye": 3, "bulge": 5,
    "mosaic": 3, "posterize": 3,
}
EXPORTED_SYMBOLS = (b"ec_api_version", b"ec_manifest_ptr", b"ec_manifest_len", b"ec_alloc", b"ec_render")


def load_manifest(source: str, name: str, expected_id: str) -> dict:
    match = re.search(
        rf'#\[cfg\(purz_{re.escape(name)}\)\]\s*const MANIFEST: &str = r#"(.*?)"#;',
        source,
        re.S,
    )
    if not match:
        raise SystemExit(f"缺少 purzOS 效果清单：{name}")
    data = json.loads(match.group(1))
    if data.get("api") != 1 or data.get("id") != expected_id:
        raise SystemExit(f"效果接口或 ID 不匹配：{name}")
    labels = [data.get("name"), data.get("category"), data.get("description"), data.get("author")]
    params = data.get("params")
    if not isinstance(params, list) or not params:
        raise SystemExit(f"效果没有参数：{name}")
    ids, names, flattened = [], [], 0
    for item in params:
        labels.append(item.get("name"))
        labels.extend(item.get("options", []))
        ids.append(item.get("id"))
        names.append(item.get("name"))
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
            if not isinstance(options, list) or len(options) < 2 or not isinstance(default, int) or not 0 <= default < len(options):
                raise SystemExit(f"下拉选项不合法：{name}/{item.get('id')}")
    if len(ids) != len(set(ids)) or len(names) != len(set(names)):
        raise SystemExit(f"参数 ID 或名称重复：{name}")
    if flattened != EXPECTED_FLAT[name]:
        raise SystemExit(f"渲染参数数量错误：{name}，清单={flattened}，渲染器={EXPECTED_FLAT[name]}")
    if any(not isinstance(v, str) or not v.strip() or re.search(r"[A-Za-z]", v) for v in labels):
        raise SystemExit(f"效果界面存在未汉化字段：{name}")
    return data


def main() -> None:
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    artcraft = Path(os.environ["ARTCRAFT_DIR"]).resolve()
    upstream = Path(os.environ["PURZOS_OFX_DIR"]).resolve()
    source = Path(__file__).with_name("purzos_mobile_effects_pack.rs")
    if not effectcraft.is_dir() or not artcraft.is_dir() or not upstream.is_dir() or not source.is_file():
        raise SystemExit("必须同时提供 EffectCraft、ArtCraft、purzOS OFX 源码和移植 Rust 文件")

    readme = (upstream / "README.md").read_text(encoding="utf-8")
    license_text = (upstream / "LICENSE").read_text(encoding="utf-8")
    if "64" not in readme or "MIT License" not in license_text:
        raise SystemExit("purzOS OFX 来源版本或 MIT 许可证校验失败")
    cpp_sources = list(upstream.rglob("*.cpp"))
    if len(cpp_sources) != 64:
        raise SystemExit(f"purzOS 插件源码数量与固定清单不一致：期望 64，实际 {len(cpp_sources)}")

    text = source.read_text(encoding="utf-8")
    output = effectcraft / "assets" / "purzos-ofx-compat"
    output.mkdir(parents=True, exist_ok=True)
    records = []
    for name, (effect_id, source_path) in MODULES.items():
        upstream_source = upstream / source_path
        if not upstream_source.is_file():
            raise SystemExit(f"缺少上游效果源码：{source_path}")
        manifest = load_manifest(text, name, effect_id)
        target = output / f"ec_purz_{name}.wasm"
        command = [
            os.environ.get("RUSTC", "rustc"), "--edition=2024",
            "--target=wasm32-unknown-unknown", "--crate-type=cdylib",
            "-C", "opt-level=3", "-C", "panic=abort",
            "--cfg", f"purz_{name}", str(source), "-o", str(target),
        ]
        subprocess.run(command, check=True)
        blob = target.read_bytes()
        if len(blob) < 1024 or blob[:8] != b"\x00asm\x01\x00\x00\x00":
            raise SystemExit(f"WASM 文件无效：{target.name}")
        if effect_id.encode() not in blob:
            raise SystemExit(f"WASM manifest ID 缺失：{target.name}")
        if any(symbol not in blob for symbol in EXPORTED_SYMBOLS):
            raise SystemExit(f"WASM 缺少 API-v1 导出：{target.name}")
        records.append({
            "id": effect_id, "file": target.name, "bytes": len(blob),
            "sha256": hashlib.sha256(blob).hexdigest(),
            "name": manifest["name"], "category": manifest["category"],
            "parameter_count": len(manifest["params"]), "source": source_path,
        })

    (output / "LICENSE").write_text(license_text, encoding="utf-8")
    (output / "UPSTREAM_README.md").write_text(readme, encoding="utf-8")
    catalog = {
        "name": "purzOS OFX 移动端兼容效果",
        "upstream": "https://github.com/purzbeats/purzos-ofx",
        "upstream_commit": UPSTREAM_COMMIT,
        "upstream_license": "MIT",
        "upstream_effect_count": 64,
        "ported_effect_count": len(records),
        "remaining_effect_count": 64 - len(records),
        "format": "EffectCraft API-v1 WASM",
        "effects": records,
    }
    (output / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    builder_path = artcraft / "lib" / "launcher_generator.py"
    if not builder_path.is_file():
        builder_path = artcraft / "lib" / "build-common.sh"
    if not builder_path.is_file():
        raise SystemExit(f"找不到 Android 内置插件生成器：{builder_path}")
    builder = builder_path.read_text(encoding="utf-8")
    if MARKER not in builder:
        if builder.count(ANCHOR) != 1:
            raise SystemExit("找不到唯一的 Android 内置 WASM 模块插入点")
        entries = "".join(
            f'            ("ec_purz_{name}.wasm", include_bytes!("../../../assets/purzos-ofx-compat/ec_purz_{name}.wasm")),\n'
            for name in MODULES
        )
        builder = builder.replace(ANCHOR, entries + ANCHOR, 1)
        if CACHE_OLD not in builder:
            raise SystemExit("Android 效果缓存版本不是预期的 5.6.0，拒绝继续")
        builder = builder.replace(CACHE_OLD, CACHE_NEW, 1)
        if 'let bundled_modules: &[(&str, &[u8])] = &[' not in builder:
            array_pattern = r'let bundled_modules: \[\(&str, &\[u8\]\); \d+\] = \['
            builder, count = re.subn(
                array_pattern,
                'let bundled_modules: &[(&str, &[u8])] = &[',
                builder,
                count=1,
            )
            if count != 1:
                raise SystemExit("无法把固定长度的 Android 内置模块数组转换为可扩展清单")
        log_statement = 'log::info!("EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V1: scanning {}", plugins_dir.display());'
        if builder.count(log_statement) != 1:
            raise SystemExit("无法唯一定位 Android 插件自动加载入口")
        log_position = builder.index(log_statement)
        line_start = builder.rfind("\\n", 0, log_position) + 1
        indent = builder[line_start:log_position]
        if indent.strip():
            raise SystemExit("Android 插件自动加载日志行缩进异常，拒绝注入")
        license_block = """// EFFECTCRAFT_ANDROID_PURZOS_OFX_WASM_V1
if let Err(error) = std::fs::write(
    plugins_dir.join("PurzOS-OFX-MIT-LICENSE.txt"),
    include_str!("../../../assets/purzos-ofx-compat/LICENSE"),
) {
    log::warn!("Could not install purzOS OFX MIT license: {error}");
}
if let Err(error) = std::fs::write(
    plugins_dir.join("PurzOS-OFX-CATALOG.json"),
    include_str!("../../../assets/purzos-ofx-compat/catalog.json"),
) {
    log::warn!("Could not install purzOS OFX catalog: {error}");
}
""" + log_statement
        replacement = license_block.replace("\\n", "\\n" + indent)
        builder = builder[:line_start] + indent + replacement + builder[log_position + len(log_statement):]
        builder_path.write_text(builder, encoding="utf-8")
    else:
        required = [CACHE_NEW, '(\"ec_purz_pixel_sort.wasm\", include_bytes!(\"../../../assets/purzos-ofx-compat/ec_purz_pixel_sort.wasm\"))',
                    'plugins_dir.join("PurzOS-OFX-MIT-LICENSE.txt")']
        required.extend(
            f'include_bytes!("../../../assets/purzos-ofx-compat/ec_purz_{name}.wasm")'
            for name in MODULES
        )
        missing = [item for item in required if item not in builder]
        if missing:
            raise SystemExit("purzOS WASM 标记已存在，但模块注册不完整：" + "; ".join(missing))

    print(f"从 MIT 许可的 purzOS OFX {UPSTREAM_COMMIT} 移植并编译 {len(records)} 个 Android WASM 效果；上游共有 64 个效果。")
    for item in records:
        print(f"  {item['name']}  {item['id']}  {item['bytes']} bytes")
    print("已保留 MIT LICENSE、原始效果说明和 64 项移植进度清单。")


if __name__ == "__main__":
    main()
