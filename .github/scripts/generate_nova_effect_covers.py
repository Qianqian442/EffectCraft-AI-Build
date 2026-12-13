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



def capcut_invert(rgb: np.ndarray) -> np.ndarray:
    return 1.0 - rgb


def capcut_sepia(rgb: np.ndarray) -> np.ndarray:
    matrix = np.array([[0.393, 0.769, 0.189], [0.349, 0.686, 0.168], [0.272, 0.534, 0.131]], dtype=np.float32)
    return np.clip(rgb @ matrix.T, 0.0, 1.0)


def capcut_temperature(rgb: np.ndarray) -> np.ndarray:
    result = rgb.copy()
    temp, tint = 0.65, 0.18
    result[..., 0] += temp * 0.15 - tint * 0.075
    result[..., 1] += tint * 0.15
    result[..., 2] -= temp * 0.15 + tint * 0.075
    return np.clip(result, 0.0, 1.0)


def capcut_saturation(rgb: np.ndarray) -> np.ndarray:
    gray = np.sum(rgb * np.array([0.299, 0.587, 0.114], dtype=np.float32), axis=-1, keepdims=True)
    return np.clip(gray + (rgb - gray) * 1.9, 0.0, 1.0)


def am_exposure(rgb: np.ndarray) -> np.ndarray:
    return np.clip(np.power(np.clip(rgb + 0.06, 0.0, 1.0), 1.0 / 0.82) * (2.0 ** 0.65), 0.0, 1.0)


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
        "nova.effect.capcut.invert": ("nova-effect-capcut-invert.png", capcut_invert(base)),
        "nova.effect.capcut.sepia": ("nova-effect-capcut-sepia.png", capcut_sepia(base)),
        "nova.effect.capcut.temperature": ("nova-effect-capcut-temperature.png", capcut_temperature(base)),
        "nova.effect.capcut.saturation": ("nova-effect-capcut-saturation.png", capcut_saturation(base)),
        "nova.effect.am-exposure": ("nova-effect-am-exposure.png", am_exposure(base)),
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
                "nova.effect.capcut.invert": {"amount": 1.0},
                "nova.effect.capcut.sepia": {"amount": 1.0},
                "nova.effect.capcut.temperature": {"temp": 0.65, "tint": 0.18},
                "nova.effect.capcut.saturation": {"amount": 0.9},
                "nova.effect.am-exposure": {"exposure": 0.65, "gamma": 0.82, "offset": 0.06},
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
    assert not np.allclose(capcut_invert(fixture), fixture)
    assert not np.allclose(capcut_sepia(fixture), fixture)
    assert not np.allclose(capcut_temperature(fixture), fixture)
    assert not np.allclose(capcut_saturation(fixture), fixture)
    assert not np.allclose(am_exposure(fixture), fixture)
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
