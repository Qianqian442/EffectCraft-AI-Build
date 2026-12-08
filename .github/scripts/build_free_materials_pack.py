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
VERSION = "1.0.0"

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
    dust = [(rng.randrange(SIZE), rng.randrange(SIZE), rng.uniform(0.4, 2.4), rng.uniform(0.2, 0.9)) for _ in range(500)]
    scratches = [(rng.randrange(SIZE), rng.randrange(SIZE), rng.randrange(20, 180), rng.uniform(0.15, 0.7)) for _ in range(55)]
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
                for cx, cy, radius, opacity in dust[:90]:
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
