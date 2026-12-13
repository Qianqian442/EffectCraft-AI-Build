#!/usr/bin/env python3
"""Add the two implemented Nova image effects to AbsentMotion's native SkSL EffectCatalog."""
from __future__ import annotations

import json
import os
import shutil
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
            {"id": "centerX", "label": "中心横坐标", "type": "float", "default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "centerY", "label": "中心纵坐标", "type": "float", "default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "radius", "label": "半径", "type": "float", "default": 0.75, "min": 0.0, "max": 2.0, "step": 0.01},
            {"id": "softness", "label": "柔和度", "type": "float", "default": 0.45, "min": 0.01, "max": 1.5, "step": 0.01},
            {"id": "amount", "label": "强度", "type": "float", "default": 0.7, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "tintR", "label": "色调红", "type": "float", "default": 0.0, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "tintG", "label": "色调绿", "type": "float", "default": 0.0, "min": 0.0, "max": 1.0, "step": 0.01},
            {"id": "tintB", "label": "色调蓝", "type": "float", "default": 0.0, "min": 0.0, "max": 1.0, "step": 0.01},
        ],
        "sksl": f"""// {MARKER}: clean native SkSL implementation based on the supplied Nova image-stage contract.
uniform shader image;
uniform float2 size;
uniform float centerX;
uniform float centerY;
uniform float radius;
uniform float softness;
uniform float amount;
uniform float tintR;
uniform float tintG;
uniform float tintB;
half4 main(float2 coord) {{
    half4 src = image.eval(coord);
    float2 uv = coord / size;
    float2 offset = (uv - float2(centerX, centerY)) * float2(size.x / max(size.y, 1.0), 1.0) * 2.0;
    float distance = length(offset);
    float mask = 1.0 - smoothstep(radius, radius + max(softness, 0.0001), distance);
    float factor = mix(1.0, mask, clamp(amount, 0.0, 1.0));
    float3 tint = float3(tintR, tintG, tintB);
    return half4(mix(tint, float3(src.rgb), factor), src.a);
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
]


def import_effects(am_root: Path, covers: Path) -> None:
    assets = am_root / "shared/assets/effects"
    index_path = assets / "index.json"
    if not index_path.is_file():
        raise SystemExit(f"AM EffectCatalog index is missing: {index_path}")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(index, list) or not all(isinstance(item, str) for item in index):
        raise SystemExit("AM effects/index.json must be a string array")
    thumb_dest = assets / "thumb"
    thumb_dest.mkdir(parents=True, exist_ok=True)
    for effect in EFFECTS:
        cover_src = covers / effect["cover_file"]
        if not cover_src.is_file():
            raise SystemExit(f"Rendered dog-photo cover is missing: {cover_src}")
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
    print("Imported two Nova image effects into AM EffectCatalog with correctly indexed dog-photo WebP thumbnails.")


def self_test() -> None:
    assert len({item["id"] for item in EFFECTS}) == 2
    for item in EFFECTS:
        assert len(item["params"]) <= 8
        assert item["sksl"].count("half4 main(float2 coord)") == 1
        assert MARKER in item["sksl"]
        assert all(p["label"] and p["type"] == "float" for p in item["params"])


if __name__ == "__main__":
    self_test()
    import_effects(
        Path(os.environ["ABSENTMOTION_DIR"]),
        Path(os.environ["NOVA_EFFECT_COVERS_DIR"]),
    )
