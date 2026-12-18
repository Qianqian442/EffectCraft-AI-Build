#!/usr/bin/env python3
"""Port Kadro's MIT GLSL built-in effects into AbsentMotion's native SkSL catalogue."""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path

KADRO_COMMIT = "4074a1e84d81f3b0c1b0b8d97376ad12bdcac31a"
KADRO_REPO = "https://github.com/kadro-studio/kadro"
MARKER = "KADRO_MIT_EFFECT_PORT_V1"

NAME_ZH = {
    "fx.pixelate": "像素化", "fx.rgbSplit": "RGB色散", "fx.glitch": "数字故障",
    "fx.grain": "胶片颗粒", "fx.oldFilm": "老电影", "fx.vhs": "VHS磁带",
    "fx.glow": "辉光", "fx.mirror": "镜像", "fx.kaleidoscope": "万花筒",
    "fx.fisheye": "鱼眼", "fx.swirl": "漩涡", "fx.wave": "波浪扭曲",
    "fx.shake": "镜头抖动", "fx.zoomBlur": "径向缩放模糊", "fx.posterize": "色调分离",
    "fx.sketch": "素描", "fx.halftone": "半调网点", "fx.invert": "反相",
    "fx.threshold": "黑白阈值", "fx.emboss": "浮雕", "fx.motionBlur": "动态模糊",
    "fx.tiltShift": "移轴模糊", "fx.prism": "棱镜色散", "fx.flicker": "闪烁",
    "fx.rainbow": "彩虹色偏", "fx.doubleVision": "重影",
}
DESC_ZH = {
    "fx.pixelate": "将画面重采样为可调大小的像素单元。",
    "fx.rgbSplit": "沿指定方向分离红蓝通道，形成彩色边缘色散。",
    "fx.glitch": "动画化水平切片错位、通道分离和色块故障。",
    "fx.grain": "叠加随时间变化的细腻胶片颗粒。",
    "fx.oldFilm": "组合暖色调、画面抖动、颗粒、划痕和暗角，模拟旧胶片。",
    "fx.vhs": "模拟磁带扫描线、色彩偏移、噪声和画面撕裂。",
    "fx.glow": "提取高光并向周围扩散，形成柔和辉光。",
    "fx.mirror": "沿水平、垂直或中心轴镜像画面。",
    "fx.kaleidoscope": "将画面围绕中心分段重复并旋转。",
    "fx.fisheye": "对画面施加可调鱼眼镜头畸变。",
    "fx.swirl": "围绕中心将画面扭转为漩涡。",
    "fx.wave": "按时间和频率对画面施加波浪位移。",
    "fx.shake": "按时间产生可重复的镜头抖动位移。",
    "fx.zoomBlur": "围绕指定中心沿径向叠加多次采样，形成缩放模糊。",
    "fx.posterize": "减少颜色层级，形成色调分离效果。",
    "fx.sketch": "通过亮度边缘检测生成素描线条。",
    "fx.halftone": "将画面转换为可调角度和尺寸的半调网点。",
    "fx.invert": "按强度反相画面颜色。",
    "fx.threshold": "根据亮度阈值将画面转换为黑白效果。",
    "fx.emboss": "通过邻域亮度差生成浮雕质感。",
    "fx.motionBlur": "沿指定角度对画面进行方向性多次采样。",
    "fx.tiltShift": "保留指定焦平面并对上下区域施加渐变模糊。",
    "fx.prism": "按画面中心分离色彩通道，模拟棱镜折射。",
    "fx.flicker": "按指定频率改变画面亮度，模拟闪烁。",
    "fx.rainbow": "按时间和画面位置连续旋转色相。",
    "fx.doubleVision": "叠加偏移画面，形成动态重影。",
}
CATEGORY = {
    "fx.pixelate": "procedural", "fx.rgbSplit": "distort", "fx.glitch": "distort",
    "fx.grain": "procedural", "fx.oldFilm": "drawing", "fx.vhs": "distort",
    "fx.glow": "drawing", "fx.mirror": "distort", "fx.kaleidoscope": "distort",
    "fx.fisheye": "distort", "fx.swirl": "distort", "fx.wave": "distort",
    "fx.shake": "move", "fx.zoomBlur": "blur", "fx.posterize": "color",
    "fx.sketch": "drawing", "fx.halftone": "drawing", "fx.invert": "color",
    "fx.threshold": "color", "fx.emboss": "drawing", "fx.motionBlur": "blur",
    "fx.tiltShift": "blur", "fx.prism": "distort", "fx.flicker": "move",
    "fx.rainbow": "color", "fx.doubleVision": "distort",
}
PARAM_ZH = {
    "Амплитуда": "振幅", "Глубина": "深度", "Длина": "长度", "Клетки": "方格数量",
    "Макс. ячейка": "最大像素单元", "Мягкость": "柔和度", "Обороты": "旋转圈数",
    "Плитки": "方块数量", "Поворот": "旋转", "Положение": "位置",
    "Полосы": "条纹数量", "Порог": "阈值", "Пульсация": "脉冲",
    "Радиус": "半径", "Размер": "尺寸", "Размер точек": "网点尺寸",
    "Размер ячейки": "单元格大小", "Размытие": "模糊程度", "Расслоение": "分离量",
    "Режим": "模式", "Сегменты": "分段数量", "Сила": "强度",
    "Скорость": "速度", "Смещение": "偏移", "Толщина линий": "线条粗细",
    "Угол": "角度", "Уровень": "阈值等级", "Уровни": "颜色层级",
    "Цвет": "颜色", "Центр X": "中心横坐标", "Центр Y": "中心纵坐标",
    "Частота": "频率", "Ширина фокуса": "焦平面宽度", "Яркость": "亮度",
}
ALLOWED_CATEGORIES = {"color", "drawing", "blur", "distort", "procedural", "3d", "move", "repeat", "key", "opacity", "text", "other"}

EFFECT_CALL = re.compile(
    r"\beffect\(\s*'(?P<id>[^']+)'\s*,\s*'(?P<name>(?:\\.|[^'])*)'\s*,\s*'(?P<ru>(?:\\.|[^'])*)'\s*,\s*(?P<params>\[[\s\S]*?\])\s*,\s*\x60(?P<glsl>(?:\\.|[^\x60])*)\x60\s*\)",
    re.MULTILINE,
)
PARAM_CALL = re.compile(
    r"p\(\s*'(?P<id>[^']+)'\s*,\s*'(?P<name>(?:\\.|[^'])*)'\s*,\s*'(?P<ru>(?:\\.|[^'])*)'\s*,\s*(?P<min>-?\d+(?:\.\d+)?)\s*,\s*(?P<max>-?\d+(?:\.\d+)?)\s*,\s*(?P<default>-?\d+(?:\.\d+)?)\s*(?:,\s*(?P<step>-?\d+(?:\.\d+)?))?\s*\)"
)

def parse_param_expr(expr: str, amount: dict) -> list[dict]:
    result = []
    for token in re.findall(r"AMOUNT|p\([\s\S]*?\)", expr):
        if token == "AMOUNT":
            item = dict(amount)
        else:
            m = PARAM_CALL.fullmatch(token.strip())
            if not m:
                raise ValueError(f"Unparsed Kadro parameter expression: {token[:100]}")
            lo, hi, default = (float(m.group(k)) for k in ("min", "max", "default"))
            step = float(m.group("step") or "0.01")
            if not all(math.isfinite(x) for x in (lo, hi, default, step)) or lo > default or default > hi or step <= 0:
                raise ValueError(f"Invalid parameter range in {token}")
            ru = m.group("ru")
            label = PARAM_ZH.get(ru)
            if not label:
                raise ValueError(f"Missing Chinese parameter label for Kadro label: {ru}")
            item = {"id": m.group("id"), "label": label, "type": "float",
                    "default": default, "min": lo, "max": hi, "step": step}
        result.append(item)
    return result

def convert_glsl_to_sksl(glsl: str, params: list[dict]) -> str:
    shader = glsl.strip()
    replacements = [
        (r"\bvec2\b", "float2"), (r"\bvec3\b", "float3"), (r"\bvec4\b", "float4"),
        (r"\bmat2\b", "float2x2"), (r"\bu_size\b", "size"), (r"\bu_time\b", "time"),
        (r"\bPI\b", "3.14159265358979323846"), (r"\bsrc\s*\(", "sourceAt("),
        (r"\brand\s*\(", "hashNoise("), (r"\bluma\s*\(", "lumaValue("),
        (r"\binverse\s*\(\s*rot\s*\)", "transpose(rot)"),
    ]
    for pattern, replacement in replacements:
        shader = re.sub(pattern, replacement, shader)
    uniforms = "\n".join(f"uniform float {p['id']};" for p in params)
    return f"""// {MARKER}: converted from Kadro MIT GLSL source.
uniform shader image;
uniform float2 size;
uniform float time;
{uniforms}
const float PI = 3.14159265358979323846;
float lumaValue(float3 c) {{ return dot(c, float3(0.299, 0.587, 0.114)); }}
float hashNoise(float2 p) {{
    p = fract(p * float2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}}
half4 sourceAt(float2 uv) {{ return image.eval(uv * size); }}
{shader}
half4 main(float2 coord) {{ return half4(effect(coord / size)); }}
"""

def parse_source(source: str) -> list[tuple[str, dict]]:
    amount_match = re.search(
        r"const\s+AMOUNT\s*=\s*p\(\s*'([^']+)'\s*,\s*'([^']+)'\s*,\s*'([^']+)'\s*,\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)",
        source,
    )
    if not amount_match:
        raise SystemExit("Cannot read Kadro shared AMOUNT parameter")
    ru = amount_match.group(3)
    amount = {"id": amount_match.group(1), "label": PARAM_ZH[ru], "type": "float",
              "min": float(amount_match.group(4)), "max": float(amount_match.group(5)),
              "default": float(amount_match.group(6)), "step": float(amount_match.group(7))}
    definitions = []
    for m in EFFECT_CALL.finditer(source):
        source_id = m.group("id")
        if source_id not in NAME_ZH or source_id not in CATEGORY:
            continue
        params = parse_param_expr(m.group("params"), amount)
        # The pinned upstream Double Vision shader reads a speed uniform even
        # when older source metadata snapshots omit it from the call parameters.
        # Keep the canonical parameter contract aligned with the shader for AM
        # and downstream CapCraft WGSL generation.
        if source_id == "fx.doubleVision" and not any(p.get("id") == "speed" for p in params):
            params.append({
                "id": "speed", "label": "速度", "type": "float",
                "min": 0.0, "max": 10.0, "default": 3.0, "step": 0.1
            })
        if len(params) > 8:
            raise SystemExit(f"{source_id}: exceeds AM's eight-parameter limit")
        if len({p["id"] for p in params}) != len(params):
            raise SystemExit(f"{source_id}: duplicate parameter IDs")
        shader = convert_glsl_to_sksl(m.group("glsl"), params)
        if source_id == "fx.doubleVision":
            assert any(p["id"] == "speed" for p in params), "Double Vision shader speed uniform has no AM control"
        key = "kadro-" + re.sub(r"[^a-z0-9]+", "-", source_id.removeprefix("fx.").lower()).strip("-")
        definition = {
            "id": key,
            "name": NAME_ZH[source_id],
            "category": CATEGORY[source_id],
            "description": DESC_ZH[source_id],
            "aliases": [m.group("name"), m.group("ru"), source_id, "Kadro"],
            "author": "Kadro contributors",
            "licence": "MIT",
            "source": KADRO_REPO,
            "sourceCommit": KADRO_COMMIT,
            "params": params,
            "sksl": shader,
        }
        definitions.append((key, definition))
    if len(definitions) != 26:
        raise SystemExit(f"Expected 26 Kadro GLSL built-in effects; parsed {len(definitions)}")
    if len({key for key, _ in definitions}) != len(definitions):
        raise SystemExit("Duplicate Kadro effect keys")
    return definitions

def import_effects(am_root: Path, kadro_root: Path) -> None:
    source_path = kadro_root / "src/renderer/engine/fx/builtins.ts"
    if not source_path.is_file():
        raise SystemExit(f"Missing Kadro built-in shader source: {source_path}")
    definitions = parse_source(source_path.read_text(encoding="utf-8"))
    assets = am_root / "shared/assets/effects"
    index_path = assets / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(index, list) or not all(isinstance(x, str) for x in index):
        raise SystemExit("AbsentMotion effects/index.json is not a string array")
    for key, definition in definitions:
        (assets / f"{key}.json").write_text(json.dumps(definition, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if key not in index:
            index.append(key)
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    kadro_license = kadro_root / "LICENSE"
    if not kadro_license.is_file():
        raise SystemExit("Kadro MIT LICENSE is missing")
    license_dir = assets / "licenses"
    license_dir.mkdir(parents=True, exist_ok=True)
    (license_dir / "KADRO-MIT.txt").write_text(kadro_license.read_text(encoding="utf-8"), encoding="utf-8")
    notice = (
        "Kadro shader effects ported to AbsentMotion SkSL for Ae.\n"
        f"Source: {KADRO_REPO}\nCommit: {KADRO_COMMIT}\n"
        "Copyright (c) 2026 Kadro contributors. Licensed under the MIT License.\n"
        "GLSL source was converted into the SkSL runtime shader format. The original Kadro app is not included.\n"
        "See licenses/KADRO-MIT.txt for the full licence text.\n"
    )
    (assets / "KADRO-NOTICE.txt").write_text(notice, encoding="utf-8")
    read_back = json.loads(index_path.read_text(encoding="utf-8"))
    for key, _ in definitions:
        saved = json.loads((assets / f"{key}.json").read_text(encoding="utf-8"))
        if key not in read_back or saved["id"] != key or "half4 main(float2 coord)" not in saved["sksl"]:
            raise SystemExit(f"Incomplete AM effect catalogue entry: {key}")
        if not saved.get("params") or not saved.get("aliases"):
            raise SystemExit(f"Effect browser metadata missing for {key}")
    print(f"Imported {len(definitions)} licensed Kadro effects into AM EffectCatalog.")
    print("All 26 definitions are indexed and include SkSL, Chinese labels, parameters, aliases and attribution.")
    print("SkSL compiler/device rendering still require the native AM build validation gate.")

def main() -> None:
    am = Path(os.environ["ABSENTMOTION_DIR"]).resolve()
    kadro = Path(os.environ["KADRO_DIR"]).resolve()
    import_effects(am, kadro)

if __name__ == "__main__":
    main()
