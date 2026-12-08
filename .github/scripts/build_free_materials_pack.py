#!/usr/bin/env python3
"""Generate an original CC0 procedural overlay pack for Ae (no third-party stock assets)."""
from __future__ import annotations

import json
import math
import os
import random
import struct
import zlib
from pathlib import Path

SIZE = 384
PACK_ID = "org.ae.free-cinema-materials"
VERSION = "1.1.0"

def png_rgba(path: Path, pixels: bytearray) -> None:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    rows = b"".join(b"\x00" + pixels[y * SIZE * 4:(y + 1) * SIZE * 4] for y in range(SIZE))
    raw = b"\x89PNG\r\n\x1a\n"
    raw += chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
    raw += chunk(b"sRGB", b"\x00")
    raw += chunk(b"IDAT", zlib.compress(rows, 9))
    raw += chunk(b"IEND", b"")
    path.write_bytes(raw)

def render(kind: str, seed: int) -> bytearray:
    rng = random.Random(seed)
    out = bytearray(SIZE * SIZE * 4)
    dust = [(rng.randrange(SIZE), rng.randrange(SIZE), rng.uniform(0.4, 2.4), rng.uniform(0.2, 0.9)) for _ in range(50)]
    scratches = [(rng.randrange(SIZE), rng.randrange(SIZE), rng.randrange(20, 180), rng.uniform(0.15, 0.7)) for _ in range(15)]
    rain = [(rng.randrange(-40, SIZE), rng.randrange(-SIZE, SIZE), rng.randrange(60, 220), rng.uniform(-0.22, 0.22), rng.uniform(0.25, 1.25), rng.uniform(0.12, 0.48)) for _ in range(52)]
    stars = [(rng.randrange(24, SIZE - 24), rng.randrange(24, SIZE - 24), rng.uniform(5.0, 18.0), rng.uniform(0.35, 0.95)) for _ in range(14)]
    motes = [(rng.randrange(SIZE), rng.randrange(SIZE), rng.uniform(1.0, 5.0), rng.uniform(0.15, 0.75)) for _ in range(42)]
    for y in range(SIZE):
        for x in range(SIZE):
            nx, ny = (x - SIZE / 2) / (SIZE / 2), (y - SIZE / 2) / (SIZE / 2)
            r = g = b = a = 0.0
            if kind == "light_leak":
                edge = math.exp(-((nx + 0.68) ** 2 / 0.16 + (ny - 0.28) ** 2 / 0.48))
                streak = math.exp(-((ny + 0.15 * nx - 0.15) ** 2) / 0.012) * max(0, 1 - abs(nx) * 0.7)
                a = min(0.92, edge * 0.72 + streak * 0.34)
                r, g, b = 255, 104 + 55 * edge, 34 + 70 * streak
            elif kind == "film_burn":
                edge = math.exp(-((nx - 0.82) ** 2 / 0.055 + ny ** 2 / 0.65))
                wave = 0.5 + 0.5 * math.sin(y * 0.075 + math.sin(x * 0.018) * 3)
                a = min(0.96, edge * (0.55 + 0.4 * wave))
                r, g, b = 255, 72 + 130 * wave, 24 + 45 * wave
            elif kind == "anamorphic_flare":
                line = math.exp(-(ny * ny) / 0.0007) * math.exp(-(nx * nx) / 0.62)
                core = math.exp(-(nx * nx / 0.002 + ny * ny / 0.003))
                a = min(0.95, line * 0.72 + core * 0.5)
                r, g, b = 80 + 120 * core, 160 + 90 * line, 255
            elif kind == "halftone":
                d = math.sqrt(nx * nx + ny * ny)
                dot = max(0.0, math.cos(x * 0.24) * math.cos(y * 0.24))
                a = (0.18 + 0.68 * dot) * max(0.0, 1 - d * 0.65)
                r, g, b = 255, 255, 255
            elif kind == "gradient_wipe":
                value = max(0.0, min(1.0, (nx * 0.7 + ny * 0.3 + 1.0) / 2))
                a = value
                r, g, b = 255, 255, 255
            elif kind == "bokeh":
                for cx, cy, radius, opacity in dust[:20]:
                    d = math.hypot(x - cx, y - cy)
                    ring = math.exp(-((d - radius * 3.2) ** 2) / max(2, radius * radius * 0.55))
                    if ring > a:
                        a = ring * opacity * 0.75
                        r, g, b = 235, 245, 255
            elif kind == "dust_scratches":
                for cx, cy, radius, opacity in dust:
                    d = math.hypot(x - cx, y - cy)
                    if d < radius:
                        a = max(a, opacity * (1 - d / radius))
                for sx, sy, length, opacity in scratches:
                    if x == sx and sy <= y <= min(SIZE - 1, sy + length):
                        a = max(a, opacity * 0.7)
                r, g, b = 245, 239, 220
            elif kind == "film_grain":
                noise = rng.random()
                a = 0.12 + noise * 0.55
                r = g = b = 255 if noise > 0.5 else 0
            elif kind == "fog_overlay":
                cloud = (0.50
                    + 0.18 * math.sin(nx * 5.0 + math.sin(ny * 3.2) * 1.8)
                    + 0.14 * math.sin(ny * 4.5 - nx * 2.0)
                    + 0.10 * math.sin(nx * 10.0 + ny * 7.0))
                edge_fade = max(0.0, 1.0 - 0.16 * (nx * nx + ny * ny))
                a = max(0.0, min(0.62, (cloud - 0.28) * 0.82)) * edge_fade
                r, g, b = 186, 198, 211
            elif kind == "light_rays":
                sx, sy = -0.42, -0.24
                dx, dy = nx - sx, ny - sy
                angle = math.atan2(dy, dx)
                radius = math.hypot(dx, dy)
                beam = max(0.0, math.cos(angle * 10.0 + 0.18 * math.sin(radius * 8.0))) ** 10
                falloff = math.exp(-radius * 1.65) * max(0.0, 1.0 - radius * 0.48)
                a = min(0.82, beam * falloff * 0.78)
                r, g, b = 255, 226, 176
            elif kind == "rain_streaks":
                for sx, sy, length, slope, width, opacity in rain:
                    along = y - sy
                    if 0.0 <= along <= length:
                        distance = abs(x - (sx + slope * along))
                        if distance <= width:
                            a = max(a, opacity * (1.0 - distance / width) * 0.85)
                r, g, b = 194, 216, 235
            elif kind == "vhs_scanlines":
                scan = 0.5 + 0.5 * math.sin(y * math.pi * 0.5)
                jitter_band = 1.0 if (y % 97) < 3 or (y % 173) < 2 else 0.0
                noise = rng.random()
                a = min(0.58, 0.10 + scan * 0.20 + jitter_band * (0.12 + noise * 0.22))
                r, g, b = 170 + 30 * jitter_band, 208 + 20 * scan, 226 + 24 * jitter_band
            elif kind == "paper_grain":
                fiber = 0.5 + 0.5 * math.sin(x * 0.09 + math.sin(y * 0.035) * 2.2)
                fleck = rng.random()
                a = 0.10 + fiber * 0.12 + fleck * 0.10
                r, g, b = 231, 221, 201
            elif kind == "star_glints":
                for sx, sy, radius, intensity in stars:
                    dx, dy = x - sx, y - sy
                    core = math.exp(-(dx * dx + dy * dy) / max(1.0, radius * radius * 0.12))
                    horizontal = math.exp(-(dy * dy) / max(0.5, radius * radius * 0.018)) * math.exp(-abs(dx) / (radius * 3.0))
                    vertical = math.exp(-(dx * dx) / max(0.5, radius * radius * 0.018)) * math.exp(-abs(dy) / (radius * 3.0))
                    a = max(a, min(0.95, intensity * (core * 0.90 + (horizontal + vertical) * 0.24)))
                r, g, b = 240, 247, 255
            elif kind == "dust_motes":
                for cx, cy, radius, opacity in motes:
                    dx, dy = x - cx, y - cy
                    glow = math.exp(-(dx * dx + dy * dy) / max(1.0, radius * radius * 2.4))
                    a = max(a, glow * opacity)
                r, g, b = 247, 229, 187
            elif kind == "chromatic_bloom":
                left = math.exp(-((nx + 0.38) ** 2 + (ny - 0.08) ** 2) / 0.18)
                right = math.exp(-((nx - 0.42) ** 2 + (ny + 0.16) ** 2) / 0.15)
                a = min(0.78, left * 0.48 + right * 0.52)
                r, g, b = 168 + 75 * left, 96 + 45 * right, 205 + 40 * right
            elif kind == "prism_rainbow":
                phase = (nx * 0.82 + ny * 0.48 + 1.3) * math.pi
                band = 0.5 + 0.5 * math.sin(phase)
                edge = math.exp(-((nx * 0.42 - ny * 0.72) ** 2) / 0.055)
                a = min(0.58, edge * (0.18 + 0.42 * band) * max(0.0, 1.0 - 0.18 * (nx * nx + ny * ny)))
                r = 128 + 127 * (0.5 + 0.5 * math.sin(phase))
                g = 128 + 127 * (0.5 + 0.5 * math.sin(phase - 2.094))
                b = 128 + 127 * (0.5 + 0.5 * math.sin(phase + 2.094))
            out_i = (y * SIZE + x) * 4
            out[out_i:out_i + 4] = bytes((int(max(0, min(255, r))), int(max(0, min(255, g))), int(max(0, min(255, b))), int(max(0, min(255, a * 255)))))
    return out

ASSETS = [
    ("light_leak", "暖色漏光", "叠加", "暖色边缘漏光与柔和光带"),
    ("film_burn", "胶片烧灼", "滤色", "胶片过曝与烧片过渡纹理"),
    ("anamorphic_flare", "宽银幕耀斑", "屏幕", "横向蓝白镜头耀斑"),
    ("halftone", "半色调网点", "正片叠底", "可叠加的半色调网点纹理"),
    ("gradient_wipe", "渐变擦除", "线性擦除", "用于转场遮罩的灰度渐变"),
    ("bokeh", "柔焦光斑", "屏幕", "透明圆环散景光斑"),
    ("dust_scratches", "胶片灰尘划痕", "滤色", "灰尘颗粒与细划痕"),
    ("film_grain", "胶片颗粒", "叠加", "程序生成的随机颗粒纹理"),
    ("fog_overlay", "电影薄雾", "屏幕", "程序生成的柔和体积雾层"),
    ("light_rays", "体积光束", "屏幕", "暖色放射光束与柔和衰减"),
    ("rain_streaks", "雨幕线条", "屏幕", "多角度透明雨丝与雨滴"),
    ("vhs_scanlines", "VHS 扫描线", "叠加", "模拟录像扫描线与横向干扰带"),
    ("paper_grain", "复古纸张纹理", "柔光", "暖色纸张纤维与细颗粒"),
    ("star_glints", "星芒耀斑", "屏幕", "多方向星芒、核心高光与细长光线"),
    ("dust_motes", "漂浮尘埃", "屏幕", "透明细尘与柔和空气颗粒"),
    ("chromatic_bloom", "彩色柔光", "屏幕", "青紫色散焦光斑与柔和泛光"),
    ("prism_rainbow", "棱镜彩虹", "屏幕", "彩色棱镜折射带与透明渐隐"),
]

def main() -> None:
    root = Path(__file__).resolve().parents[2]
    output = Path(os.environ.get("EFFECTCRAFT_DIR", root)) / "assets" / "free-materials"
    output.mkdir(parents=True, exist_ok=True)
    records = []
    for index, (key, name, blend, description) in enumerate(ASSETS):
        target = output / f"{key}.png"
        png_rgba(target, render(key, 0xAE2026 + index * 97))
        records.append({
            "id": f"{PACK_ID}.{key}", "name": name, "file": target.name,
            "type": "transparent-overlay" if key != "gradient_wipe" else "transition-matte",
            "blend_mode_hint": blend, "description": description,
            "width": SIZE, "height": SIZE, "license": "CC0-1.0"
        })
    manifest = {
        "id": PACK_ID, "name": "Ae 免费电影素材包", "version": VERSION,
        "license": "CC0-1.0", "origin": "由 Ae 项目使用确定性程序原创生成，不含第三方素材",
        "items": records
    }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "LICENSE.txt").write_text(
        "CC0 1.0 Universal\n"
        "本素材包中的程序生成图像由 Ae 项目原创生成并以 CC0 1.0 方式贡献至公共领域。\n"
        "你可以免费复制、修改、合成、商用和再分发，无需署名。\n"
        "不包含 Red Giant、BIGFILMS 或其他商业插件的专有素材。\n",
        encoding="utf-8"
    )
    for item in records:
        if not (output / item["file"]).is_file() or (output / item["file"]).stat().st_size < 1000:
            raise SystemExit(f"素材生成失败：{item['file']}")
    print(f"Generated {len(records)} original CC0 materials in {output}")

if __name__ == "__main__":
    main()
