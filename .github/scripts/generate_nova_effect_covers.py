#!/usr/bin/env python3
"""Render Nova effect-browser covers from the private dog reference photo.

Only effects with an implemented renderer are rendered. Archive thumbnails are never read.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


SIZE = (480, 416)


def vignette(rgb: np.ndarray) -> np.ndarray:
    height, width, _ = rgb.shape
    yy, xx = np.mgrid[0:height, 0:width]
    u = (xx.astype(np.float32) + 0.5) / width
    v = (yy.astype(np.float32) + 0.5) / height
    aspect = width / height
    distance = np.sqrt(((u - 0.5) * aspect * 2.0) ** 2 + ((v - 0.5) * 2.0) ** 2)
    radius, softness, amount = 0.45, 0.5, 1.0
    t = np.clip((distance - radius) / softness, 0.0, 1.0)
    smooth = t * t * (3.0 - 2.0 * t)
    factor = 1.0 - amount * smooth
    return np.clip(rgb * factor[..., None], 0.0, 1.0)


def capcut_posterize(rgb: np.ndarray) -> np.ndarray:
    levels = 6.0
    return np.clip(np.floor(rgb * levels) / max(levels - 1.0, 1.0), 0.0, 1.0)


def gm_scanlines(rgb: np.ndarray) -> np.ndarray:
    height, width, _ = rgb.shape
    yy, _xx = np.mgrid[0:height, 0:width]
    uv_y = (yy.astype(np.float32) + 0.5) / height
    density, strength, roll, mix_amount, time = 60.0, 0.8, 6.0, 1.0, 0.0
    phase = uv_y * density + time * roll
    wave = 0.5 + 0.5 * np.sin(phase * 2.0 * np.pi)
    line = (1.0 - strength) + strength * wave
    factor = 1.0 + (line - 1.0) * mix_amount
    return np.clip(rgb * factor[..., None], 0.0, 1.0)


def decode_reference() -> bytes:
    value = os.environ.get("AE_DOG_REFERENCE_IMAGE_B64", "").strip()
    if not value:
        raise SystemExit(
            "AE_DOG_REFERENCE_IMAGE_B64 is not configured. Refusing to substitute archive thumbnails or placeholders."
        )
    if value.startswith("data:") and "," in value:
        value = value.split(",", 1)[1]
    try:
        raw = base64.b64decode(value, validate=True)
    except Exception as exc:
        raise SystemExit(f"AE_DOG_REFERENCE_IMAGE_B64 is not valid base64: {exc}") from exc
    if not raw:
        raise SystemExit("AE_DOG_REFERENCE_IMAGE_B64 decoded to an empty image.")
    return raw


def render_covers(raw: bytes, output: Path) -> dict:
    try:
        with Image.open(io.BytesIO(raw)) as source:
            reference = ImageOps.fit(source.convert("RGB"), SIZE, method=Image.Resampling.LANCZOS)
    except Exception as exc:
        raise SystemExit(f"Could not decode the private dog reference photo: {exc}") from exc

    base = np.asarray(reference, dtype=np.float32) / 255.0
    outputs = {
        "nova.effect.vignette": ("nova-effect-vignette.png", vignette(base)),
        "nova.effect.capcut.posterize": ("nova-effect-capcut-posterize.png", capcut_posterize(base)),
        "gm.custom.scanlines": ("nova-effect-gm-scanlines.png", gm_scanlines(base)),
    }
    output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source": "AE_DOG_REFERENCE_IMAGE_B64",
        "dimensions": list(SIZE),
        "covers": {},
        "policy": "Each image is rendered from the private dog reference photo using the matching native effect algorithm; no archive thumbnails or placeholders.",
    }
    for effect_id, (filename, pixels) in outputs.items():
        path = output / filename
        image = Image.fromarray(np.round(np.clip(pixels, 0.0, 1.0) * 255.0).astype(np.uint8), "RGB")
        image.save(path, format="PNG", optimize=True)
        manifest["covers"][effect_id] = {
            "file": filename,
            "effect_params": {
                "nova.effect.vignette": {"center": [0.5, 0.5], "radius": 0.45, "softness": 0.5, "amount": 1.0, "tint": "#000000"},
                "nova.effect.capcut.posterize": {"levels": 6},
                "gm.custom.scanlines": {"density": 60.0, "strength": 0.8, "roll": 6.0, "mixAmt": 1.0, "time": 0.0},
            }[effect_id],
        }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def self_test() -> None:
    yy, xx = np.mgrid[0:32, 0:32]
    fixture = np.stack((xx / 31.0, yy / 31.0, np.full_like(xx, 0.6)), axis=-1).astype(np.float32)
    assert not np.allclose(vignette(fixture), fixture)
    assert not np.allclose(capcut_posterize(fixture), fixture)
    assert not np.allclose(gm_scanlines(fixture), fixture)
    assert vignette(fixture)[16, 16, 0] > vignette(fixture)[0, 0, 0]
    assert np.all(np.isfinite(capcut_posterize(fixture)))


if __name__ == "__main__":
    import sys

    if "--self-test" in sys.argv:
        self_test()
        print("Nova cover renderer self-test passed.")
    else:
        effectcraft = Path(os.environ["EFFECTCRAFT_DIR"])
        target = effectcraft / "crates/ui-egui/assets/nova-effect-covers"
        result = render_covers(decode_reference(), target)
        print(f"Rendered {len(result['covers'])} dog-photo effect covers into {target}.")
