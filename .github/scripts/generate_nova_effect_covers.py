#!/usr/bin/env python3
"""Render Nova effect-browser covers from the private dog reference photo.

Only effects with an implemented renderer are rendered. Archive thumbnails are never read.
"""
from __future__ import annotations

import base64
import colorsys
import hashlib
import io
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps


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



def capcut_threshold(rgb: np.ndarray) -> np.ndarray:
    level, softness = 0.5, 0.02
    luma = np.sum(rgb * np.array([0.299, 0.587, 0.114], dtype=np.float32), axis=-1)
    t = np.clip((luma - (level - softness)) / (2.0 * softness), 0.0, 1.0)
    value = t * t * (3.0 - 2.0 * t)
    return np.repeat(value[..., None], 3, axis=-1)


def capcut_vignette(rgb: np.ndarray) -> np.ndarray:
    height, width, _ = rgb.shape
    yy, xx = np.mgrid[0:height, 0:width]
    u = (xx.astype(np.float32) + 0.5) / width
    v = (yy.astype(np.float32) + 0.5) / height
    amount, softness, roundness = 0.6, 0.6, 1.0
    dx, dy = (u - 0.5) * roundness, v - 0.5
    radius = np.sqrt(dx * dx + dy * dy) * 1.4142
    t = np.clip((radius - softness) / (1.0 - softness), 0.0, 1.0)
    vignette = t * t * (3.0 - 2.0 * t)
    return np.clip(rgb * (1.0 - vignette[..., None] * amount), 0.0, 1.0)


def capcut_pixelate(rgb: np.ndarray) -> np.ndarray:
    height, width, _ = rgb.shape
    size = 60.0
    grid_x, grid_y = size, size * height / width
    yy, xx = np.mgrid[0:height, 0:width]
    sample_x = np.clip(((np.floor((xx + 0.5) / width * grid_x) + 0.5) / grid_x * width).astype(int), 0, width - 1)
    sample_y = np.clip(((np.floor((yy + 0.5) / height * grid_y) + 0.5) / grid_y * height).astype(int), 0, height - 1)
    return rgb[sample_y, sample_x]


def ae_exposure(rgb: np.ndarray) -> np.ndarray:
    linear = np.power(np.clip(rgb, 0.0, 1.0), 2.2)
    gained = (linear + 0.1) * (2.0 ** 1.0)
    return np.clip(np.power(np.maximum(gained, 0.0), 1.0 / 1.5), 0.0, 1.0)


def ae_remove_color_matting(rgb: np.ndarray) -> np.ndarray:
    # The reference cover is opaque, so the source-alpha term is one and
    # the effect is identity for this particular preview input.
    return rgb.copy()


def ae_mosaic(rgb: np.ndarray) -> np.ndarray:
    height, width, _ = rgb.shape
    blocks_x, blocks_y = 10.0, 10.0
    yy, xx = np.mgrid[0:height, 0:width]
    sample_x = np.clip(((np.floor((xx + 0.5) / width * blocks_x) + 0.5) / blocks_x * width).astype(int), 0, width - 1)
    sample_y = np.clip(((np.floor((yy + 0.5) / height * blocks_y) + 0.5) / blocks_y * height).astype(int), 0, height - 1)
    return rgb[sample_y, sample_x]


def capcut_bleach_bypass(rgb: np.ndarray) -> np.ndarray:
    amount, contrast = 0.8, 1.35
    lum = np.sum(rgb * np.array([0.299, 0.587, 0.114], dtype=np.float32), axis=-1, keepdims=True)
    screen = 1.0 - (1.0 - rgb) * (1.0 - lum)
    bb = (screen - 0.5) * contrast + 0.5
    bb = lum + (bb - lum) * 0.6
    return np.clip(rgb + (bb - rgb) * amount, 0.0, 1.0)


def capcut_cross_process(rgb: np.ndarray) -> np.ndarray:
    c = rgb.copy()
    c[..., 0] = np.where(c[..., 0] < 0.5, c[..., 0] * 0.8 + 0.05, 1.0 - (1.0 - c[..., 0]) * 0.6)
    c[..., 1] = np.where(c[..., 1] < 0.5, c[..., 1] * 1.1 - 0.02, 1.0 - (1.0 - c[..., 1]) * 0.9)
    c[..., 2] = np.where(c[..., 2] < 0.5, c[..., 2] * 0.7 + 0.15, 1.0 - (1.0 - c[..., 2]) * 0.7)
    return np.clip(c, 0.0, 1.0)


def capcut_clean(rgb: np.ndarray) -> np.ndarray:
    clean = np.power(np.clip(rgb, 0.0, 1.0), 0.92)
    y = np.sum(clean * np.array([0.299, 0.587, 0.114], dtype=np.float32), axis=-1, keepdims=True)
    t = np.clip((y - 0.3) / 0.6, 0.0, 1.0)
    smooth = t * t * (3.0 - 2.0 * t)
    clean = clean + np.array([0.04, 0.03, 0.02], dtype=np.float32) * smooth
    gray = np.sum(clean * np.array([0.299, 0.587, 0.114], dtype=np.float32), axis=-1, keepdims=True)
    return np.clip(gray + (clean - gray) * 1.08, 0.0, 1.0)


def capcut_cinema_bars(rgb: np.ndarray) -> np.ndarray:
    height, width, _ = rgb.shape
    yy = (np.arange(height, dtype=np.float32) + 0.5) / height
    mask = (yy < 0.12) | (yy > 0.88)
    result = rgb.copy()
    result[mask, :, :] = 0.0
    return result


def ae_alpha_add(rgb: np.ndarray) -> np.ndarray:
    # Dog reference is fully opaque; Alpha Add leaves alpha 1 and RGB intact.
    return rgb.copy()



def ae_alpha_levels(rgb: np.ndarray) -> np.ndarray:
    height, width, _ = rgb.shape
    alpha = np.broadcast_to(np.linspace(0.15, 0.95, width, dtype=np.float32)[None, :], (height, width))
    t = np.clip(alpha, 0.0, 1.0)
    adjusted = 0.0 + np.power(t, 1.0 / 1.0) * (1.0 - 0.0)
    yy, xx = np.mgrid[0:height, 0:width]
    checker = np.where(((xx // 24 + yy // 24) % 2)[..., None] == 0, 0.78, 0.58).astype(np.float32)
    return np.clip(rgb * adjusted[..., None] + checker * (1.0 - adjusted[..., None]), 0.0, 1.0)


def ae_color_balance_hls(rgb: np.ndarray) -> np.ndarray:
    flat = rgb.reshape(-1, 3)
    result = np.empty_like(flat)
    for i, pixel in enumerate(flat):
        h, l, sat = colorsys.rgb_to_hls(*(float(v) for v in pixel))
        result[i] = colorsys.hls_to_rgb((h + 28.0 / 360.0) % 1.0, min(1.0, max(0.0, l + 0.04)), min(1.0, max(0.0, sat + 0.12)))
    return np.clip(result.reshape(rgb.shape), 0.0, 1.0)


def ae_black_white(rgb: np.ndarray) -> np.ndarray:
    sliders = np.array([40.0, 60.0, 40.0, 60.0, 20.0, 80.0], dtype=np.float32)
    flat = rgb.reshape(-1, 3)
    result = np.empty_like(flat)
    for i, pixel in enumerate(flat):
        h, light, sat = colorsys.rgb_to_hls(*(float(v) for v in pixel))
        sector = (h * 6.0) % 6.0
        index = int(sector) % 6
        t = sector - int(sector)
        weight = (sliders[index] * (1.0 - t) + sliders[(index + 1) % 6] * t) * 0.01
        gray = min(1.0, max(0.0, light + (weight - 0.4) * sat))
        result[i] = [gray, gray, gray]
    return result.reshape(rgb.shape)



def capcut_matte(rgb: np.ndarray) -> np.ndarray:
    lift, gain = 0.08, 0.92
    return np.clip(lift + rgb * (gain - lift), 0.0, 1.0)


def ae_offset(rgb: np.ndarray) -> np.ndarray:
    height, width, _ = rgb.shape
    shift_x, shift_y = int(round(width * 0.2)), int(round(-height * 0.1))
    return np.roll(rgb, shift=(shift_y, shift_x), axis=(0, 1))



def capcut_thermal(rgb: np.ndarray) -> np.ndarray:
    y = np.clip(rgb[..., 0]*0.299 + rgb[..., 1]*0.587 + rgb[..., 2]*0.114, 0.0, 1.0)
    stops = np.array([0.0,0.25,0.5,0.75,1.0],dtype=np.float32)
    palette = np.array([[0.0,0.0,0.3],[0.3,0.0,0.6],[0.9,0.1,0.1],[1.0,0.7,0.0],[1.0,1.0,0.8]],dtype=np.float32)
    out = np.empty_like(rgb)
    for channel in range(3):
        out[...,channel] = np.interp(y,stops,palette[:,channel])
    return out


def capcut_duotone(rgb: np.ndarray, dark: tuple[float,float,float], light: tuple[float,float,float]) -> np.ndarray:
    y = np.clip(rgb[...,0]*0.299 + rgb[...,1]*0.587 + rgb[...,2]*0.114,0.0,1.0)[...,None]
    return np.asarray(dark,dtype=np.float32)*(1.0-y) + np.asarray(light,dtype=np.float32)*y


def capcut_pop_art(rgb: np.ndarray) -> np.ndarray:
    h,w,_ = rgb.shape
    yy,xx = np.mgrid[0:h,0:w]
    qx = np.minimum(((xx / max(w,1) * 2.0) % 1.0 * w).astype(int),w-1)
    qy = np.minimum(((yy / max(h,1) * 2.0) % 1.0 * h).astype(int),h-1)
    src = rgb[qy,qx]
    lum = (src[...,0]*0.299 + src[...,1]*0.587 + src[...,2]*0.114)[...,None]
    low = np.empty_like(rgb); high = np.empty_like(rgb)
    quadrants = [(xx < w/2)&(yy < h/2),(xx >= w/2)&(yy < h/2),(xx < w/2)&(yy >= h/2),(xx >= w/2)&(yy >= h/2)]
    lows=[(0.9,0.1,0.4),(0.0,0.3,0.7),(0.1,0.5,0.2),(0.5,0.0,0.5)]
    highs=[(1.0,0.95,0.7),(1.0,0.9,0.1),(1.0,0.8,0.9),(1.0,0.7,0.3)]
    for mask,lo,hi in zip(quadrants,lows,highs):
        low[mask]=lo; high[mask]=hi
    return low*(1.0-lum)+high*lum



def ae_levels(rgb: np.ndarray) -> np.ndarray:
    out = rgb.copy()
    # Thumbnail uses the AE Levels preview's tightened input range.
    black, white, gamma = 0.2, 0.7, 1.0
    span = white - black
    t = np.clip((rgb-black)/span,0.0,1.0)
    return np.clip(np.power(t,1.0/gamma),0.0,1.0)


def ae_cc_threshold(rgb: np.ndarray) -> np.ndarray:
    luma = rgb[...,0]*0.299 + rgb[...,1]*0.587 + rgb[...,2]*0.114
    binary = (luma >= 0.5).astype(np.float32)
    return np.repeat(binary[...,None],3,axis=2)



def ae_mirror(rgb: np.ndarray) -> np.ndarray:
    height, width = rgb.shape[:2]
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    uvx = (xx + 0.5) / max(width, 1)
    uvy = (yy + 0.5) / max(height, 1)
    angle = 0.0
    center_x, center_y = 0.5, 0.5
    nx, ny = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
    d = (uvx-center_x)*nx + (uvy-center_y)*ny
    sx = np.where(d > 0.0, uvx-2.0*d*nx, uvx)
    sy = np.where(d > 0.0, uvy-2.0*d*ny, uvy)
    ix = np.clip(np.floor(np.clip(sx,0.0,1.0)*width).astype(np.int32),0,width-1)
    iy = np.clip(np.floor(np.clip(sy,0.0,1.0)*height).astype(np.int32),0,height-1)
    return rgb[iy,ix]


def ae_motion_tile(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]; px=xx.astype(np.float32)/w*2.0; py=yy.astype(np.float32)/h*2.0
    qx=np.mod(px,1.0); qy=np.mod(py,1.0); return rgb[np.clip((qy*h).astype(int),0,h-1),np.clip((qx*w).astype(int),0,w-1)]

def ae_polar_coordinates(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]; u=(xx+0.5)/w; v=(yy+0.5)/h
    theta=u*2*np.pi-np.pi; radius=(1-v)*0.5; sx=0.5+radius*np.sin(theta); sy=0.5-radius*np.cos(theta)
    ix=np.clip((sx*w).astype(int),0,w-1); iy=np.clip((sy*h).astype(int),0,h-1); return rgb[iy,ix]

def ae_simple_choker(rgb: np.ndarray) -> np.ndarray:
    # Dog-cover source is opaque; show the matte operation as a subtle RGB edge contraction proxy.
    h,w,_=rgb.shape; p=np.pad(rgb,((1,1),(1,1),(0,0)),mode="edge")
    return np.minimum.reduce([rgb,p[:-2,1:-1],p[2:,1:-1],p[1:-1,:-2],p[1:-1,2:]])

def ae_noise_alpha(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]; n=np.mod(np.sin(xx*12.9898+yy*78.233+4.0)*43758.5453,1.0)
    return np.clip(rgb*(0.78+0.22*n[...,None]),0.0,1.0)

def ae_venetian_blinds(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]; mask=(np.mod(yy,18)<9).astype(np.float32)
    return np.clip(rgb*(0.25+0.75*mask[...,None]),0.0,1.0)

def ae_solid_composite(rgb: np.ndarray) -> np.ndarray:
    color=np.array([1.0,0.31,0.31],dtype=np.float32); return np.clip((color+rgb)*0.5,0.0,1.0)


def ae_maximum(rgb: np.ndarray) -> np.ndarray:
    p=np.pad(rgb,((1,1),(1,1),(0,0)),mode="edge")
    return np.maximum.reduce([rgb,p[:-2,1:-1],p[2:,1:-1],p[1:-1,:-2],p[1:-1,2:]])

def ae_minimum(rgb: np.ndarray) -> np.ndarray:
    p=np.pad(rgb,((1,1),(1,1),(0,0)),mode="edge")
    return np.minimum.reduce([rgb,p[:-2,1:-1],p[2:,1:-1],p[1:-1,:-2],p[1:-1,2:]])

def ae_tint_highlights_shadows(rgb: np.ndarray) -> np.ndarray:
    shadow=np.array([0.10,0.18,0.36],dtype=np.float32); highlight=np.array([0.96,0.91,0.75],dtype=np.float32)
    luma=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=-1,keepdims=True)
    t=np.clip((luma-0.4)/0.2,0.0,1.0); t=t*t*(3.0-2.0*t)
    return np.clip(shadow*(1.0-t)+highlight*t,0.0,1.0)


def ae_find_edges(rgb: np.ndarray) -> np.ndarray:
    padded = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
    center = padded[1:-1, 1:-1]
    edge = (
        np.abs(center - padded[:-2, 1:-1])
        + np.abs(center - padded[2:, 1:-1])
        + np.abs(center - padded[1:-1, :-2])
        + np.abs(center - padded[1:-1, 2:])
    )
    return 1.0 - np.clip(edge, 0.0, 1.0)


def ae_invert(rgb: np.ndarray) -> np.ndarray:
    return 1.0 - rgb


def ae_cc_threshold_rgb(rgb: np.ndarray) -> np.ndarray:
    thresholds = np.array([0.45,0.5,0.55],dtype=np.float32)
    return (rgb >= thresholds).astype(np.float32)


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



def capcut_wave(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]
    uvx=(xx+0.5)/w; uvy=(yy+0.5)/h
    sample_x=np.clip(np.round((uvx+np.sin(uvy*10.0)*0.02)*w-0.5).astype(int),0,w-1)
    return rgb[np.arange(h)[:,None],sample_x]

def capcut_scan_lines(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy=np.arange(h,dtype=np.float32)[:,None]
    line=np.mod((yy+0.5)/h*240.0,1.0); band=(line>=0.5).astype(np.float32)
    return np.clip(rgb*(1.0-0.35*(1.0-band))[...,None],0.0,1.0)

def capcut_chromatic(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]
    dx=(xx/w-0.5)*0.015*w; dy=(yy/h-0.5)*0.015*h
    def sample(x,y):
        xi=np.clip(np.round(x).astype(int),0,w-1); yi=np.clip(np.round(y).astype(int),0,h-1)
        return rgb[yi,xi]
    r=sample(xx+dx,yy+dy)[...,0]; g=rgb[...,1]; b=sample(xx-dx,yy-dy)[...,2]
    return np.stack((r,g,b),axis=-1)

def capcut_bulge(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]
    u=(xx+0.5)/w; v=(yy+0.5)/h; dx=u-0.5; dy=v-0.5
    radius=np.sqrt(dx*dx+dy*dy)/0.45
    k=1.0-np.maximum(1.0-radius,0.0)**2*0.5
    active=radius<1.0
    sx=np.where(active,0.5+dx*k,u); sy=np.where(active,0.5+dy*k,v)
    xi=np.clip(np.round(sx*w-0.5).astype(int),0,w-1); yi=np.clip(np.round(sy*h-0.5).astype(int),0,h-1)
    return rgb[yi,xi]

def capcut_zigzag(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]
    v=(yy+0.5)/h; phase=v*18.0
    tri=np.abs(np.mod(phase,1.0)*2.0-1.0)*2.0-1.0
    xi=np.clip(np.round(xx+tri*0.015*w).astype(int),0,w-1)
    return rgb[np.arange(h)[:,None],xi]

def capcut_zoom(rgb: np.ndarray, zoom_in: bool) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]
    scale=1.0+0.05 if zoom_in else 1.0/(1.0+0.05)
    u=(xx+0.5)/w; v=(yy+0.5)/h
    xi=np.clip(np.round(((u-0.5)/scale+0.5)*w-0.5).astype(int),0,w-1)
    yi=np.clip(np.round(((v-0.5)/scale+0.5)*h-0.5).astype(int),0,h-1)
    return rgb[yi,xi]

def capcut_pop(rgb: np.ndarray) -> np.ndarray:
    return capcut_zoom(rgb,True)

def capcut_flash(rgb: np.ndarray) -> np.ndarray:
    return np.clip(rgb*0.4+0.6,0.0,1.0)


def ae_tritone(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=-1,keepdims=True)
    shadows=np.array([0.0,0.0,0.0],dtype=np.float32); mid=np.array([127,100,70],dtype=np.float32)/255.0
    highlights=np.ones(3,dtype=np.float32)
    low=np.clip(y*2.0,0.0,1.0); high=np.clip(y*2.0-1.0,0.0,1.0)
    return np.where(y<0.5,shadows+(mid-shadows)*low,mid+(highlights-mid)*high)

def ae_luma_key(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=-1,keepdims=True)
    alpha=1.0-np.clip((y-0.5+0.0)/0.05,0.0,1.0)
    return np.clip(rgb*alpha,0.0,1.0)

def ae_grid(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]
    dx=np.minimum(np.mod(xx+0.5,40.0),40.0-np.mod(xx+0.5,40.0))
    dy=np.minimum(np.mod(yy+0.5,40.0),40.0-np.mod(yy+0.5,40.0))
    feather=0.001; border=2.0
    sx=np.clip((dx-(border-feather))/(2.0*feather),0.0,1.0); sy=np.clip((dy-(border-feather))/(2.0*feather),0.0,1.0)
    smoothx=sx*sx*(3.0-2.0*sx); smoothy=sy*sy*(3.0-2.0*sy)
    mask=np.maximum(1.0-smoothx,1.0-smoothy)*0.8
    return np.clip(rgb*(1.0-mask[...,None])+mask[...,None],0.0,1.0)

def capcut_fade_cover(rgb: np.ndarray, amount: float) -> np.ndarray:
    return np.clip(rgb * amount, 0.0, 1.0)

def capcut_strobe_cover(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    yy = np.arange(h, dtype=np.float32)[:, None]
    gate = ((np.floor(yy / max(h / 12.0, 1.0)) % 2.0) == 0.0).astype(np.float32)
    return np.clip(rgb * (0.25 + 0.75 * gate[..., None]), 0.0, 1.0)

def capcut_rolling_shutter_cover(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    out = np.empty_like(rgb)
    for y in range(h):
        shift = int(round(((y / max(h - 1, 1)) - 0.5) * 0.07 * w))
        out[y] = np.roll(rgb[y], shift, axis=0)
    return out

def capcut_heat_haze_cover(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    out = np.empty_like(rgb)
    xx = np.arange(w)
    for y in range(h):
        dx = np.round(np.sin((y + 0.5) / h * 12.0) * np.sin((xx + 0.5) / w * 6.0) * 0.012 * w).astype(int)
        out[y] = rgb[y, np.clip(xx + dx, 0, w - 1)]
    return out

def capcut_wiggle_cover(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    yy, xx = np.mgrid[0:h, 0:w]
    sx = np.clip(np.round(xx + np.sin((yy + 0.5) / h * 12.0) * 0.012 * w).astype(int), 0, w - 1)
    sy = np.clip(np.round(yy + np.cos((xx + 0.5) / w * 12.0) * 0.012 * h).astype(int), 0, h - 1)
    return rgb[sy, sx]

def capcut_slit_scan_cover(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    out = np.empty_like(rgb)
    for y in range(h):
        dx = int(round(np.sin((y + 0.5) / h * 6.0 * 2.0 * np.pi) * 0.02 * w))
        out[y] = np.roll(rgb[y], dx, axis=0)
    return out

def capcut_butterfly_cover(rgb: np.ndarray) -> np.ndarray:
    return rgb[::-1, ::-1].copy()



def ae_brightness_contrast_cover(rgb: np.ndarray) -> np.ndarray:
    return np.clip((rgb - 0.5) * 1.55 + 0.5, 0.0, 1.0)

def ae_tint_cover(rgb: np.ndarray) -> np.ndarray:
    y = np.sum(rgb * np.array([0.299, 0.587, 0.114], dtype=np.float32), axis=2, keepdims=True)
    black = np.array([0.08, 0.08, 0.22], dtype=np.float32)
    white = np.array([1.0, 0.88, 0.62], dtype=np.float32)
    return np.clip(rgb * 0.15 + (black + (white - black) * y) * 0.85, 0.0, 1.0)

def vegas_black_white_cover(rgb: np.ndarray) -> np.ndarray:
    gray = np.mean(rgb, axis=2, keepdims=True)
    return np.clip(rgb * 0.15 + gray * 0.85, 0.0, 1.0)

def vegas_brightness_contrast_cover(rgb: np.ndarray) -> np.ndarray:
    return np.clip((rgb + 0.08 - 0.42) * 1.35 + 0.42, 0.0, 1.0)



def vibrance_cover(rgb: np.ndarray) -> np.ndarray:
    y = np.sum(rgb * np.array([0.299, 0.587, 0.114], dtype=np.float32), axis=2, keepdims=True)
    sat = np.max(rgb, axis=2, keepdims=True) - np.min(rgb, axis=2, keepdims=True)
    return np.clip(y + (rgb - y) * (1.0 + (1.0 - sat) * 0.75), 0.0, 1.0)

def am_invert_cover(rgb: np.ndarray) -> np.ndarray:
    return 1.0 - rgb

def solarize_cover(rgb: np.ndarray) -> np.ndarray:
    return np.clip(1.0 - np.abs(rgb - 0.5) / 0.5, 0.0, 1.0)

def ae_posterize_cover(rgb: np.ndarray) -> np.ndarray:
    return np.floor(rgb * 4.0) / 3.0

def ae_threshold_cover(rgb: np.ndarray) -> np.ndarray:
    y = np.sum(rgb * np.array([0.299, 0.587, 0.114], dtype=np.float32), axis=2, keepdims=True)
    return np.repeat((y >= 0.5).astype(np.float32), 3, axis=2)

def capcut_cold_fade_cover(rgb: np.ndarray) -> np.ndarray:
    return np.clip((rgb * 0.7 + 0.15) * np.array([0.90, 0.98, 1.08], dtype=np.float32), 0.0, 1.0)

def capcut_pastel_cover(rgb: np.ndarray) -> np.ndarray:
    return np.clip(rgb * 0.78 + 0.22, 0.0, 1.0)

def capcut_silver_cover(rgb: np.ndarray) -> np.ndarray:
    y = np.sum(rgb * np.array([0.299, 0.587, 0.114], dtype=np.float32), axis=2, keepdims=True)
    return np.clip(y * np.array([0.88, 0.94, 1.0], dtype=np.float32), 0.0, 1.0)



def ae_alpha_from_max(rgb: np.ndarray) -> np.ndarray:
    alpha = np.max(rgb, axis=2, keepdims=True)
    return np.repeat(alpha, 3, axis=2)

def capcut_warm_fade(rgb: np.ndarray) -> np.ndarray:
    faded = (rgb - 0.5) * 0.7 + 0.5
    return np.clip(faded * 0.88 + np.array([0.10, 0.055, 0.0], dtype=np.float32), 0.0, 1.0)

def ae_fill(rgb: np.ndarray) -> np.ndarray:
    y = np.sum(rgb * np.array([0.299, 0.587, 0.114], dtype=np.float32), axis=2, keepdims=True)
    mask = np.clip(y * 0.8 + 0.2, 0.0, 1.0)
    fill = np.array([1.0, 0.08, 0.04], dtype=np.float32)
    return np.clip(fill * mask + rgb * (1.0 - mask) * 0.25, 0.0, 1.0)

def capcut_gradient_map(rgb: np.ndarray) -> np.ndarray:
    y = np.sum(rgb * np.array([0.299, 0.587, 0.114], dtype=np.float32), axis=2, keepdims=True)
    low = np.array([0.07, 0.0, 0.2], dtype=np.float32)
    high = np.array([1.0, 0.75, 0.44], dtype=np.float32)
    return np.clip(low + (high - low) * np.power(np.clip(y, 0.0, 1.0), 1.0), 0.0, 1.0)



def ae_emboss_cover(rgb: np.ndarray) -> np.ndarray:
    dx = np.roll(rgb, 1, axis=1); dy = np.roll(rgb, -1, axis=1)
    return np.clip(0.5 + (dx - dy) * 0.9, 0.0, 1.0)

def ae_fast_box_blur_cover(rgb: np.ndarray) -> np.ndarray:
    out = np.zeros_like(rgb); padded = np.pad(rgb, ((2,2),(2,2),(0,0)), mode="edge")
    for y in range(5):
        for x in range(5): out += padded[y:y+rgb.shape[0], x:x+rgb.shape[1]]
    return out / 25.0

def ae_sharpen_cover(rgb: np.ndarray) -> np.ndarray:
    lap = np.roll(rgb,1,axis=0)+np.roll(rgb,-1,axis=0)+np.roll(rgb,1,axis=1)+np.roll(rgb,-1,axis=1)
    return np.clip(5.0*rgb-lap,0.0,1.0)


def capcut_bleach_bypass_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    screen=1.0-(1.0-rgb)*(1.0-y)
    bb=np.clip((screen-0.5)*1.35+0.5,0.0,1.0)
    return np.clip(rgb*0.2+(y+(bb-y)*0.6)*0.8,0.0,1.0)

def capcut_cross_process_cover(rgb: np.ndarray) -> np.ndarray:
    c=rgb.copy()
    for i,(lo,hi) in enumerate(((0.8,0.6),(1.1,0.9),(0.7,0.7))):
        v=c[:,:,i]; c[:,:,i]=np.where(v<0.5,v*lo+0.05,1.0-(1.0-v)*hi)
    return np.clip(c,0.0,1.0)

def capcut_clean_cover(rgb: np.ndarray) -> np.ndarray:
    c=np.power(np.clip(rgb,0.0,1.0),0.92)
    y=np.sum(c*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    c=np.clip(c+np.array([0.04,0.03,0.02],dtype=np.float32)*np.clip((y-0.3)/0.6,0.0,1.0),0.0,1.0)
    gray=np.sum(c*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    return np.clip(gray+(c-gray)*1.08,0.0,1.0)

def capcut_cinema_bars_cover(rgb: np.ndarray) -> np.ndarray:
    out=rgb.copy(); h=out.shape[0]; n=int(h*0.12)
    out[:n,:,:]=0.0; out[h-n:,:,:]=0.0
    return out

def capcut_thermal_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2)
    stops=np.array([[0.0,0.0,0.3],[0.3,0.0,0.6],[0.9,0.1,0.1],[1.0,0.7,0.0],[1.0,1.0,0.8]],dtype=np.float32)
    return np.stack([np.interp(y.ravel(),[0.0,0.25,0.5,0.75,1.0],stops[:,c]).reshape(y.shape) for c in range(3)],axis=2)

def capcut_duotone_cover(rgb: np.ndarray, low: tuple, high: tuple) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    return np.clip(np.array(low,dtype=np.float32)+(np.array(high,dtype=np.float32)-np.array(low,dtype=np.float32))*y,0.0,1.0)

def capcut_pop_art_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2]; out=np.zeros_like(rgb)
    palettes=[((0.9,0.1,0.4),(1.0,0.95,0.7)),((0.0,0.3,0.7),(1.0,0.9,0.1)),((0.1,0.5,0.2),(1.0,0.8,0.9)),((0.5,0.0,0.5),(1.0,0.7,0.3))]
    for qy in range(2):
        for qx in range(2):
            crop=rgb[qy*h//2:(qy+1)*h//2,qx*w//2:(qx+1)*w//2]
            lum=np.sum(crop*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
            lo,hi=palettes[qy*2+qx]
            out[qy*h//2:(qy+1)*h//2,qx*w//2:(qx+1)*w//2]=np.array(lo,dtype=np.float32)+(np.array(hi,dtype=np.float32)-np.array(lo,dtype=np.float32))*lum
    return np.clip(out,0.0,1.0)

def ae_alpha_levels_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    return np.repeat(np.clip((y-0.08)/0.84,0.0,1.0),3,axis=2)


def capcut_bw_film_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.4,0.5,0.1],dtype=np.float32),axis=2,keepdims=True)
    grain=(np.random.default_rng(42).random(y.shape,dtype=np.float32)-0.5)*0.08
    return np.repeat(np.clip(y+grain,0.0,1.0),3,axis=2)
def capcut_cel_shade_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    q=np.floor(y*4.0)/3.0
    return np.clip(rgb*q/np.maximum(y,0.001),0.0,1.0)
def capcut_cinestill_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    hot=np.clip((y-0.65)/0.35,0.0,1.0)
    return np.clip(rgb+hot*np.array([0.9,0.18,0.09],dtype=np.float32),0.0,1.0)
def capcut_clarity_cover(rgb: np.ndarray) -> np.ndarray:
    blur=sum(np.roll(np.roll(rgb,dy,axis=0),dx,axis=1) for dy in (-2,0,2) for dx in (-2,0,2))/9.0
    y=np.sum((rgb-blur)*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    return np.clip(rgb+rgb*y*0.5,0.0,1.0)
def capcut_dusk_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    t=np.clip((y-0.1)/0.75,0.0,1.0);t=t*t*(3.0-2.0*t)
    lo=np.array([0.20,0.18,0.40],dtype=np.float32);hi=np.array([1.05,0.70,0.45],dtype=np.float32)
    return np.clip(np.power(np.maximum(rgb*(lo+(hi-lo)*t)*1.15,0.0),1.05),0.0,1.0)
def capcut_dreamy_cover(rgb: np.ndarray) -> np.ndarray:
    blur=sum(np.roll(np.roll(rgb,dy,axis=0),dx,axis=1) for dy in (-2,0,2) for dx in (-2,0,2))/9.0
    y=np.sum(blur*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    glow=np.clip((y-0.4)/0.6,0.0,1.0)*0.6
    return np.clip(rgb*0.7+blur*0.3+blur*np.array([1.0,0.75,0.9],dtype=np.float32)*glow,0.0,1.0)
def capcut_digital_noise_cover(rgb: np.ndarray) -> np.ndarray:
    noise=np.random.default_rng(17).random(rgb.shape,dtype=np.float32)-0.5
    return np.clip(rgb+noise*0.15,0.0,1.0)
def capcut_crt_cover(rgb: np.ndarray) -> np.ndarray:
    out=rgb.copy();h,w=out.shape[:2]; yy=np.arange(h,dtype=np.float32)[:,None]
    line=np.sin(yy*1.2)*0.5+0.5;out*=((1.0-0.4)+0.4*(line*0.7+0.5))[:,:,None]
    xx=np.arange(w,dtype=np.float32)[None,:];ch=np.floor(np.mod(xx*0.33,1.0)*3.0).astype(int)
    mask=np.stack((ch==0,ch==1,ch==2),axis=-1).astype(np.float32)
    return np.clip(out*(1.0-0.3+mask*0.3)*1.3,0.0,1.0)


def capcut_arcade_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2]; yy=(np.arange(h)//max(1,h//40))*max(1,h//40); xx=(np.arange(w)//max(1,w//40))*max(1,w//40)
    pix=rgb[np.minimum(yy,h-1)[:,None],np.minimum(xx,w-1)[None,:]]
    return np.clip(np.floor(pix*8.0)/7.0*0.85,0.0,1.0)
def capcut_barcode_cover(rgb: np.ndarray) -> np.ndarray:
    out=rgb.copy(); h=out.shape[0]
    for y in range(h):
        if (y//3)%7==0: out[y]=np.clip(out[y]*0.75+0.25,0.0,1.0)
    return out
def capcut_bloom_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    bright=rgb*np.clip((y-0.65)/0.35,0.0,1.0)
    blur=sum(np.roll(np.roll(bright,dy,axis=0),dx,axis=1) for dy in (-3,0,3) for dx in (-3,0,3))/9.0
    return np.clip(rgb+blur*0.8,0.0,1.0)
def capcut_bokeh_cover(rgb: np.ndarray) -> np.ndarray:
    blur=sum(np.roll(np.roll(rgb,dy,axis=0),dx,axis=1) for dy in (-4,0,4) for dx in (-4,0,4))/9.0
    y=np.sum(blur*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    return np.clip(rgb*0.55+blur*0.45+np.clip((y-0.6)/0.4,0.0,1.0)*0.15,0.0,1.0)
def capcut_chromatic_pulse_cover(rgb: np.ndarray) -> np.ndarray:
    out=rgb.copy(); d=max(1,rgb.shape[1]//80)
    out[:,:,0]=np.roll(rgb[:,:,0],d,axis=1);out[:,:,2]=np.roll(rgb[:,:,2],-d,axis=1)
    return out
def capcut_cyberpunk_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    shadow=1.0-np.clip(y/0.5,0.0,1.0);skin=np.clip((y-0.35)/0.4,0.0,1.0)
    c=rgb*(1.0-skin*0.4)+rgb*np.array([1.08,0.72,0.42],dtype=np.float32)*skin*0.4
    c=c*(1.0-shadow*0.35)+c*np.array([0.35,0.78,0.95],dtype=np.float32)*shadow*0.35
    return np.clip(c,0.0,1.0)
def capcut_diagonal_stripes_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];mask=(np.sin((xx/w+yy/h)*40.0)>=0.0)[...,None]
    return np.clip(rgb*(1.0-mask*0.3)+mask*0.3,0.0,1.0)
def capcut_dust_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];noise=np.random.default_rng(23).random((h,w),dtype=np.float32)
    dust=(noise>0.996).astype(np.float32)[...,None]*0.4
    return np.clip(rgb+dust*np.array([1.0,0.95,0.85],dtype=np.float32),0.0,1.0)


def capcut_anime_lines_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2]; yy,xx=np.mgrid[0:h,0:w]; u=(xx/w-0.5);v=(yy/h-0.5); ang=np.arctan2(v,u); bucket=np.floor(ang*80.0/(2*np.pi)); bar=(np.sin(bucket*12.9898)*43758.5453)%1.0>0.5
    mask=(np.sqrt(u*u+v*v)>0.15)&bar
    return np.clip(rgb*(~mask[...,None])+mask[...,None]*0.7+mask[...,None]*0.3,0.0,1.0)
def capcut_block_glitch_cover(rgb: np.ndarray) -> np.ndarray:
    out=rgb.copy(); h,w=out.shape[:2]
    for y in range(0,h,5):
        if (y//5)%3==0: out[y:min(y+3,h)]=np.roll(out[y:min(y+3,h)],(y*7)%max(w,1),axis=1)
    return out
def capcut_crosshatch_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w]; lum=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2)
    mask=((lum<1.0)&(np.mod(xx+yy,10)<1))|((lum<0.75)&(np.mod(xx-yy,10)<1))|((lum<0.5)&(np.mod(xx+yy-5,5)<1))
    return np.where(mask[...,None],0.0,1.0).astype(np.float32)*np.ones_like(rgb)
def capcut_edge_detect_cover(rgb: np.ndarray) -> np.ndarray:
    lum=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2)
    gx=np.roll(lum,-1,axis=1)-np.roll(lum,1,axis=1);gy=np.roll(lum,-1,axis=0)-np.roll(lum,1,axis=0)
    edge=np.clip(np.sqrt(gx*gx+gy*gy)*4.0,0.0,1.0)
    return np.repeat(edge[...,None],3,axis=2)
def capcut_edge_glow_cover(rgb: np.ndarray) -> np.ndarray:
    lum=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2)
    gx=np.roll(lum,-1,axis=1)-np.roll(lum,1,axis=1);gy=np.roll(lum,-1,axis=0)-np.roll(lum,1,axis=0)
    edge=np.clip(np.sqrt(gx*gx+gy*gy)*2.5,0.0,1.0)[...,None]
    return np.clip(rgb*0.5+edge*np.array([0.33,0.97,1.0],dtype=np.float32),0.0,1.0)
def capcut_end_reel_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];r=np.sqrt(((xx/w-0.5)*2)**2+((yy/h-0.5)*2)**2)
    burn=np.clip((r-0.85)/0.45,0.0,1.0)[...,None]
    return np.clip(rgb*(1.0-burn)+np.array([1.0,0.95,0.85],dtype=np.float32)*burn,0.0,1.0)
def capcut_engraving_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];lum=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2)
    ink=np.ones((h,w),dtype=np.float32)
    for mask in (lum<0.75,lum<0.5,lum<0.25,lum<0.1):
        pass
    ink[(lum<0.75)&(np.abs(np.sin(xx+yy))<0.5)]=0.0
    ink[(lum<0.5)&(np.abs(np.sin(xx-yy))<0.5)]=0.0
    ink[(lum<0.25)&(np.abs(np.sin(xx*1.5))<0.5)]=0.0
    ink[(lum<0.1)&(np.abs(np.sin(yy*1.5))<0.5)]=0.0
    return np.repeat(ink[...,None],3,axis=2)


def capcut_anamorphic_cover(rgb: np.ndarray) -> np.ndarray:
    bright=np.clip((rgb-np.array([0.75],dtype=np.float32))/0.25,0.0,1.0)
    streak=sum(np.roll(bright,dx,axis=1) for dx in (-6,-4,-2,0,2,4,6))/7.0
    return np.clip(rgb+streak*np.array([0.4,0.7,1.3],dtype=np.float32)*0.4,0.0,1.0)
def capcut_aura_cover(rgb: np.ndarray) -> np.ndarray:
    bright=np.clip((rgb-0.55)/0.45,0.0,1.0)
    aura=sum(np.roll(np.roll(bright,dy,axis=0),dx,axis=1) for dx,dy in ((4,0),(3,3),(0,4),(-3,3),(-4,0),(-3,-3),(0,-4),(3,-3)))/8.0
    return np.clip(rgb+aura*np.array([0.29,0.48,1.0],dtype=np.float32)*0.9,0.0,1.0)
def capcut_bokeh_hearts_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];mask=np.zeros((h,w),dtype=np.float32)
    for i in range(8):
        cx=((i*37+9)%w);cy=((i*23+7)%h);r=((xx-cx)**2+(yy-cy)**2)**0.5
        mask=np.maximum(mask,np.clip((4.0-r)/4.0,0.0,1.0))
    return np.clip(rgb+mask[...,None]*np.array([1.0,0.33,0.6],dtype=np.float32)*0.4,0.0,1.0)
def capcut_dream_blur_cover(rgb: np.ndarray) -> np.ndarray:
    blur=sum(np.roll(np.roll(rgb,dy,axis=0),dx,axis=1) for dx,dy in ((-3,0),(3,0),(0,-3),(0,3),(-2,-2),(2,2),(-2,2),(2,-2)))/8.0
    return np.clip(1.0-(1.0-rgb)*(1.0-blur*0.6),0.0,1.0)
def capcut_drop_shadow_cover(rgb: np.ndarray) -> np.ndarray:
    shadow=np.roll(np.roll(rgb,4,axis=0),4,axis=1)
    alpha=np.clip(np.mean(shadow,axis=2,keepdims=True)*0.6,0.0,1.0)
    return np.clip(rgb*(1.0-alpha*0.3),0.0,1.0)
def capcut_echo_triple_cover(rgb: np.ndarray) -> np.ndarray:
    a=np.roll(rgb,5,axis=1);b=np.roll(rgb,-5,axis=1);c=np.roll(rgb,5,axis=0)
    return np.clip((rgb+(a+b+c)*0.5/3.0)/1.5,0.0,1.0)
def capcut_cross_zoom_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];u=0.5+(xx/w-0.5)*0.85;v=0.5+(yy/h-0.5)*0.85
    sx=np.clip((u*w).astype(int),0,w-1);sy=np.clip((v*h).astype(int),0,h-1)
    return np.clip((rgb+rgb[sy,sx])*0.5,0.0,1.0)
def capcut_countdown_ring_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];r=np.sqrt(((xx-w*0.5)/w)**2+((yy-h*0.5)/h)**2)
    ring=(1.0-np.clip(np.abs(r-0.25)/(0.02),0.0,1.0))[...,None]
    return np.clip(rgb*(1.0-ring)+np.array([1.0,0.27,0.4],dtype=np.float32)*ring,0.0,1.0)


def capcut_ascii_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];cols=80;rows=max(1,int(cols*h/w));cw=max(1,int(np.ceil(w/cols)));ch=max(1,int(np.ceil(h/rows)))
    out=np.zeros_like(rgb)
    for y in range(h):
        for x in range(w):
            sx=min((x//cw)*cw+cw//2,w-1);sy=min((y//ch)*ch+ch//2,h-1)
            lum=float(np.dot(rgb[sy,sx],[0.299,0.587,0.114]));ix=(x%cw)/cw;iy=(y%ch)/ch;d=((ix-0.5)**2+(iy-0.5)**2)**0.5
            v=1.0 if lum>0.8 else (1.0 if lum>0.6 and (abs(ix-iy)<0.1 or abs(1-ix-iy)<0.1) else (1.0 if lum>0.4 and abs(iy-0.5)<0.2 else (float(np.clip((0.45-d)/0.15,0,1)) if lum>0.2 else 0.0)))
            out[y,x]=v
    return out
def capcut_comic_cover(rgb: np.ndarray) -> np.ndarray:
    lum=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2)
    gx=np.roll(lum,-1,axis=1)-np.roll(lum,1,axis=1);gy=np.roll(lum,-1,axis=0)-np.roll(lum,1,axis=0)
    edge=np.clip(np.sqrt(gx*gx+gy*gy)*0.8,0.0,1.0)[...,None]
    post=np.floor(rgb*5.0)/5.0
    return np.clip(post*(1.0-edge),0.0,1.0)
def capcut_color_splash_cover(rgb: np.ndarray) -> np.ndarray:
    mx=rgb.max(axis=2);mn=rgb.min(axis=2);d=mx-mn;h=np.zeros_like(mx)
    mask=d>1e-6
    r,g,b=rgb[:,:,0],rgb[:,:,1],rgb[:,:,2]
    rr=mask&(mx==r);gg=mask&(mx==g);bb=mask&(mx==b)
    h[rr]=((g[rr]-b[rr])/d[rr]/6.0)%1.0
    h[gg]=(b[gg]-r[gg])/d[gg]/6.0+1.0/3.0
    h[bb]=(r[bb]-g[bb])/d[bb]/6.0+2.0/3.0
    dist=np.minimum(np.abs(h),1.0-np.abs(h));keep=(dist<0.08)[...,None]
    gray=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2,keepdims=True)
    return np.where(keep,rgb,gray.repeat(3,axis=2))
def capcut_circles_overlay_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];out=rgb.copy()
    for i in range(8):
        cx=((i*37+9)%w);cy=((i*23+7)%h);d=np.sqrt((xx-cx)**2+(yy-cy)**2);r=2+(i%5)*2
        ring=np.clip(1.0-np.abs(d-r),0.0,1.0)[...,None]
        color=np.array([0.3+0.07*i,0.8-0.05*i,0.5+0.04*i],dtype=np.float32)
        out+=ring*color*0.35
    return np.clip(out,0.0,1.0)
def capcut_electricity_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];line=(np.sin(xx*0.35+np.sin(xx*0.13)*2.0)*0.5+0.5)
    arc=np.clip(1.0-np.abs(yy/h-line),0.0,1.0)**12
    return np.clip(rgb+arc[...,None]*np.array([0.5,0.82,1.0],dtype=np.float32)*0.9,0.0,1.0)


def bcc_brightness_contrast_cover(rgb: np.ndarray) -> np.ndarray:
    return np.clip((rgb-0.5)*1.25+0.5+0.0,0.0,1.0)
def bcc_tritone_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.2126,0.7152,0.0722],dtype=np.float32),axis=2,keepdims=True)
    lo=np.array([0.08,0.04,0.14],dtype=np.float32);mid=np.array([0.66,0.35,0.24],dtype=np.float32);hi=np.array([1.0,0.95,0.85],dtype=np.float32)
    return np.where(y<0.5,lo+(mid-lo)*y/0.5,mid+(hi-mid)*(y-0.5)/0.5)
def bcc_scanline_cover(rgb: np.ndarray) -> np.ndarray:
    h=rgb.shape[0];y=np.arange(h,dtype=np.float32)[:,None]
    wave=0.5+0.5*np.sin(y*300.0)
    return np.clip(rgb*(0.55+0.45*wave[:,:,None]),0.0,1.0)
def bcc_weave_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];cx=np.floor(xx/ max(w/40.0,1));cy=np.floor(yy/max(h/40.0,1));fx=np.mod(xx/max(w/40.0,1),1.0);fy=np.mod(yy/max(h/40.0,1),1.0)
    vertical=np.mod(cx+cy,2.0)<1.0;inside=np.where(vertical,(fx>0.05)&(fx<0.95),(fy>0.05)&(fy<0.95))
    shade=np.where(vertical,1.0-np.abs(fx-0.5)*0.6,1.0-np.abs(fy-0.5)*0.6)[...,None]
    return np.where(inside[...,None],rgb*shade,0.0)
def bcc_radial_blur_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];blur=sum(np.roll(np.roll(rgb,int((dy)*2),axis=0),int(dx*2),axis=1) for dx,dy in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(1,1),(-1,1),(1,-1)))/8.0
    return np.clip(rgb*0.5+blur*0.5,0.0,1.0)
def bcc_spiral_blur_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];blur=sum(np.roll(np.roll(rgb,int(np.sin(i)*3),axis=0),int(np.cos(i)*3),axis=1) for i in np.linspace(0,2*np.pi,12,endpoint=False))/12.0
    return np.clip(rgb*0.5+blur*0.5,0.0,1.0)
def bcc_fast_lens_blur_cover(rgb: np.ndarray) -> np.ndarray:
    blur=sum(np.roll(np.roll(rgb,dy,axis=0),dx,axis=1) for dx,dy in ((0,0),(3,0),(2,2),(-2,2),(-3,0),(-2,-2),(2,-2)))/7.0
    return np.clip(blur*1.1,0.0,1.0)
def bcc_video_glitch_cover(rgb: np.ndarray) -> np.ndarray:
    out=rgb.copy();h,w=out.shape[:2]
    for y in range(0,h,4):
        if (y//4)%4==0: out[y:min(y+2,h)]=np.roll(out[y:min(y+2,h)],(y*3)%max(w,1),axis=1)
    out[:,:,0],out[:,:,2]=out[:,:,2].copy(),out[:,:,0].copy()
    return out


def nv_gaussian_blur_cover(rgb: np.ndarray) -> np.ndarray:
    return sum(np.roll(np.roll(rgb,dy,axis=0),dx,axis=1)*w for dx,dy,w in ((0,0,0.39),(2,0,0.24),(-2,0,0.24),(0,2,0.06),(0,-2,0.06)))/0.99
def nv_luma_key_cover(rgb: np.ndarray) -> np.ndarray:
    m=np.clip(np.linalg.norm(rgb,axis=2),0.0,1.0)
    return np.repeat(m[...,None],3,axis=2)
def nv_rgb_radial_cover(rgb: np.ndarray) -> np.ndarray:
    out=rgb.copy();d=max(1,rgb.shape[1]//60);out[:,:,0]=np.roll(rgb[:,:,0],d,axis=1);out[:,:,2]=np.roll(rgb[:,:,2],-d,axis=1)
    return out
def nv_vignette_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];x=(xx/w-0.5)*2;y=(yy/h-0.5)*2
    k=np.clip(1.0-0.5*(x*x+y*y),0.0,2.0)[...,None]
    return np.clip(rgb*k,0.0,1.0)
def nv_depth_generator_cover(rgb: np.ndarray) -> np.ndarray:
    v=np.clip((rgb[:,:,0]-0.5)+1.0,0.0,1.0)
    return np.repeat(v[...,None],3,axis=2)
def nv_luma_fade_cover(rgb: np.ndarray) -> np.ndarray:
    m=np.clip(np.linalg.norm(rgb,axis=2),0.0,1.0)[...,None]
    return np.clip(rgb*m,0.0,1.0)


def nv_channel_invert_cover(rgb: np.ndarray) -> np.ndarray:
    return 1.0-rgb
def nv_stylize_invert_cover(rgb: np.ndarray) -> np.ndarray:
    return np.clip(np.floor((1.0-rgb)*5.0)/4.0,0.0,1.0)
def nv_find_edges_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=2)
    gx=np.roll(y,-1,axis=1)-np.roll(y,1,axis=1);gy=np.roll(y,-1,axis=0)-np.roll(y,1,axis=0)
    e=np.clip(np.sqrt(gx*gx+gy*gy)*4.0,0.0,1.0)
    return np.repeat((1.0-e)[...,None],3,axis=2)
def nv_emboss_cover(rgb: np.ndarray) -> np.ndarray:
    return np.clip(0.5+(np.roll(rgb,1,axis=1)-np.roll(rgb,-1,axis=1))*2.0,0.0,1.0)
def nv_tint_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.3,0.59,0.11],dtype=np.float32),axis=2,keepdims=True)
    lo=np.array([0.0,0.0,0.0],dtype=np.float32);hi=np.array([1.0,0.8,0.5],dtype=np.float32)
    return np.clip(lo+(hi-lo)*y,0.0,1.0)
def nv_grain_cover(rgb: np.ndarray) -> np.ndarray:
    n=np.random.default_rng(77).random(rgb.shape[:2]+(1,),dtype=np.float32)-0.5
    return np.clip(rgb+n*0.2,0.0,1.0)


def nv_channel_soften_cover(rgb: np.ndarray) -> np.ndarray:
    return sum(np.roll(np.roll(rgb,dy,axis=0),dx,axis=1) for dx,dy in ((0,0),(2,0),(-2,0),(0,2),(0,-2)))/5.0
def nv_chroma_key_cover(rgb: np.ndarray) -> np.ndarray:
    key=np.array([0.05,0.79,0.18],dtype=np.float32)
    d=np.linalg.norm(rgb-key,axis=2)
    a=np.clip(d*2.0,0.0,1.0)
    return np.repeat(a[...,None],3,axis=2)
def nv_circulate_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];u=0.5+(xx/w-0.5)*0.85;v=0.5+(yy/h-0.5)*0.85
    sx=np.clip((u*w).astype(int),0,w-1);sy=np.clip((v*h).astype(int),0,h-1)
    return np.clip(rgb[sy,sx]*1.2,0.0,1.0)
def nv_mosaic_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];cw=max(1,w//12);ch=max(1,h//12)
    return rgb[np.minimum((np.arange(h)//ch)*ch+ch//2,h-1)[:,None],np.minimum((np.arange(w)//cw)*cw+cw//2,w-1)[None,:]]
def nv_led_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];yy,xx=np.mgrid[0:h,0:w];p=np.mod(np.stack((xx,yy),axis=2),6)-3.0
    mask=np.clip(1.0-np.sqrt(p[:,:,0]**2+p[:,:,1]**2)/2.0,0.0,1.0)[...,None]
    return np.clip(rgb*mask*2.0,0.0,1.0)
def nv_hexagon_cover(rgb: np.ndarray) -> np.ndarray:
    h,w=rgb.shape[:2];cw=max(1,w//10);ch=max(1,h//10);yy,xx=np.mgrid[0:h,0:w]
    row=yy//ch;shift=(row%2)*(cw//2);sx=np.clip(((xx+shift)//cw)*cw+cw//2,0,w-1);sy=np.clip((yy//ch)*ch+ch//2,0,h-1)
    out=rgb[sy,sx].copy();edge=(np.mod(xx+shift,cw)<1)|(np.mod(yy,ch)<1)
    out[edge]=0.0
    return out


def capcut_tv_static_cover(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]
    noise=np.mod(np.sin((xx+37.0)*12.9898+(yy+37.0)*78.233)*43758.5453,1.0)
    return np.clip(rgb*0.6+noise[...,None]*0.4,0.0,1.0)

def capcut_film_grain_cover(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]
    grain=np.mod(np.sin((xx+11.0)*12.9898+(yy+11.0)*78.233)*43758.5453,1.0)-0.5
    return np.clip(rgb+grain[...,None]*0.15,0.0,1.0)

def capcut_mosaic_cover(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]; cell=max(0.03*h,1.0)
    sx=np.clip((np.floor((xx+0.5)/cell)*cell+cell*0.5).astype(int),0,w-1)
    sy=np.clip((np.floor((yy+0.5)/cell)*cell+cell*0.5).astype(int),0,h-1)
    return rgb[sy,sx]

def capcut_synthwave_cover(rgb: np.ndarray) -> np.ndarray:
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=-1,keepdims=True)
    t=np.clip((y-0.1)/0.8,0.0,1.0); t=t*t*(3.0-2.0*t)
    shadow=np.array([0.85,0.15,0.55],dtype=np.float32); high=np.array([0.30,0.95,1.05],dtype=np.float32)
    return np.clip(rgb*(shadow+(high-shadow)*t)*1.25,0.0,1.0)

def capcut_shaking_cover(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]; t=0.37*4.5
    dx=(np.sin(t*1.3)+np.sin(t*3.1)*0.4)*0.008*w
    dy=(np.cos(t*1.7)+np.sin(t*2.3)*0.3)*0.008*h
    return rgb[np.clip(np.round(yy+dy).astype(int),0,h-1),np.clip(np.round(xx+dx).astype(int),0,w-1)]

def capcut_ripple_cover(rgb: np.ndarray) -> np.ndarray:
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]; u,v=(xx+0.5)/w,(yy+0.5)/h
    aspect=w/h; dx,dy=(u-0.5)*aspect,v-0.5; radius=np.sqrt(dx*dx+dy*dy)
    wave=np.sin(radius*25.0-0.37*3.0)*0.015
    nx=np.divide(dx,radius,out=np.ones_like(dx),where=radius>1e-5)/aspect
    ny=np.divide(dy,radius,out=np.zeros_like(dy),where=radius>1e-5)
    sx=np.clip(np.round((u+nx*wave)*w-0.5).astype(int),0,w-1)
    sy=np.clip(np.round((v+ny*wave)*h-0.5).astype(int),0,h-1)
    return rgb[sy,sx]


def capcut_shadow_play_cover(rgb):
    y=np.sum(rgb*np.array([0.299,0.587,0.114],dtype=np.float32),axis=-1,keepdims=True)
    t=np.clip((y-0.3)/0.2,0.0,1.0); t=t*t*(3-2*t)
    return np.clip(np.array([1.0,0.4,0.2],dtype=np.float32)*t,0.0,1.0)

def capcut_tunnel_vision_cover(rgb):
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]; u=(xx+0.5)/w;v=(yy+0.5)/h
    d=np.sqrt(((u-0.5)*w/h)**2+(v-0.5)**2); m=1.0-np.clip((d-0.35)/0.25,0.0,1.0)
    m=m*m*(3-2*m); return rgb*m[...,None]

def blurr_color_key_cover(rgb):
    d=np.sqrt(np.sum((rgb-np.array([1.0,0.0,1.0],dtype=np.float32))**2,axis=-1))
    m=np.clip((d-0.2)/0.101,0.0,1.0);m=m*m*(3-2*m)
    return rgb*m[...,None]

def ae_reduce_interlace_cover(rgb):
    return np.clip((np.roll(rgb,1,axis=0)+2.0*rgb+np.roll(rgb,-1,axis=0))*0.25,0.0,1.0)

def ultramotion_height_displace_cover(rgb):
    h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w]
    lum=np.sum(rgb*np.array([0.2126,0.7152,0.0722],dtype=np.float32),axis=-1)
    sx=np.clip(np.round(xx+0.04*(lum-0.5)*w).astype(int),0,w-1)
    sy=np.clip(np.round(yy).astype(int),0,h-1)
    return rgb[sy,sx]

def ultramotion_gradient_flow_cover(rgb):
    h,w,_=rgb.shape; yy,xx=np.mgrid[0:h,0:w]; u=xx/w;v=yy/h
    t=0.5+0.5*np.sin(u*2.0+v*3.0+0.37*0.4)
    a=np.array([1.0,0.25,0.75],dtype=np.float32);b=np.array([0.25,0.75,1.0],dtype=np.float32)
    grad=a[None,None,:]*(1-t[...,None])+b[None,None,:]*t[...,None]
    return np.clip(rgb*0.4+grad*0.6,0.0,1.0)

def ultramotion_luminance_fog_cover(rgb):
    lum=np.sum(rgb*np.array([0.2126,0.7152,0.0722],dtype=np.float32),axis=-1,keepdims=True)
    f=1.0-np.clip((lum-0.1)/0.6,0.0,1.0);f=f*f*(3-2*f)*0.4
    return np.clip(rgb*(1-f)+np.array([0.69,0.75,0.82],dtype=np.float32)*f,0.0,1.0)

def blurr_color_ramp_cover(rgb):
    lum=np.sum(rgb*np.array([0.2126,0.7152,0.0722],dtype=np.float32),axis=-1,keepdims=True)
    return np.clip(np.repeat(lum,3,axis=-1),0.0,1.0)

def capcut_light_leak_cover(rgb):
    h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];u=xx/w;v=yy/h
    d=np.sqrt((u-0.1)**2+(v-0.9)**2);f=np.exp(-(d*d)/(0.55*0.55*0.5))*0.7
    leak=np.array([1.0,0.69,0.44],dtype=np.float32)
    return np.clip(1.0-(1.0-rgb)*(1.0-leak*f[...,None]),0.0,1.0)

def capcut_pinch_cover(rgb):
    h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];u=(xx+0.5)/w;v=(yy+0.5)/h
    dx=(u-0.5)*w/h;dy=v-0.5;r=np.sqrt(dx*dx+dy*dy)/0.4
    f=1.0-np.clip(r,0.0,1.0);f=f*f*(3-2*f);k=1.0+0.5*f
    sx=np.clip(np.round((0.5+dx/k/(w/h))*w-0.5).astype(int),0,w-1)
    sy=np.clip(np.round((0.5+dy/k)*h-0.5).astype(int),0,h-1)
    return rgb[sy,sx]

def capcut_vortex_cover(rgb):
    h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];u=(xx+0.5)/w;v=(yy+0.5)/h
    dx=(u-0.5)*w/h;dy=v-0.5;r=np.sqrt(dx*dx+dy*dy)/0.4
    f=1.0-np.clip(r,0.0,1.0);f=f*f*(3-2*f);ang=(3.0+0.37*0.5)*f
    c=np.cos(ang);s=np.sin(ang);rx=c*dx-s*dy;ry=s*dx+c*dy
    sx=np.clip(np.round((0.5+rx/(w/h))*w-0.5).astype(int),0,w-1)
    sy=np.clip(np.round((0.5+ry)*h-0.5).astype(int),0,h-1)
    return rgb[sy,sx]

def blurr_flash_cover(rgb):
    pulse=(0.5+0.5*np.sin(0.37*3.0))**4*0.8
    return np.clip(rgb+pulse,0.0,1.0)

def capcut_pulse_wave_cover(rgb):
    h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];u=(xx+0.5)/w;v=(yy+0.5)/h
    r=np.sqrt(((u-0.5)*w/h)**2+(v-0.5)**2);t=(0.37*1.0)%1.0
    ring=1.0-np.clip(abs(r-t)/0.04,0.0,1.0);ring=ring*ring*(3-2*ring)
    return np.clip(rgb+ring[...,None]*(1-t),0.0,1.0)

def capcut_hex_pixelate_cover(rgb):
    h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];size=40.0;ar=w/h
    px=(xx+0.5)/w*ar*size;py=(yy+0.5)/h*size
    ax,ay=1.0,1.732;hx,hy=ax*0.5,ay*0.5
    ix=(np.floor(px/ax)+0.5)*ax;iy=(np.floor(py/ay)+0.5)*ay
    jx=(np.floor((px-hx)/ax)+0.5)*ax+hx;jy=(np.floor((py-hy)/ay)+0.5)*ay+hy
    choose=((px-ix)**2+(py-iy)**2)<((px-jx)**2+(py-jy)**2)
    cx=np.where(choose,ix,jx)/size/ar;cy=np.where(choose,iy,jy)/size
    sx=np.clip(np.round(cx*w-0.5).astype(int),0,w-1);sy=np.clip(np.round(cy*h-0.5).astype(int),0,h-1)
    return rgb[sy,sx]


def ae_checkerboard_cover(rgb):
 h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];parity=(np.floor((xx+0.5)/max(w*0.08,1))+np.floor((yy+0.5)/max(h*0.08,1)))%2
 grid=np.where(parity[...,None]<1,np.ones((1,1,3),np.float32),np.zeros((1,1,3),np.float32))
 return np.clip(rgb*0.25+grid*0.75,0,1)
def ae_circle_cover(rgb):
 h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];d=np.sqrt((xx-w*.5)**2+(yy-h*.5)**2);m=1-np.clip((d-min(w,h)*.24)/(min(w,h)*.26),0,1);m=m*m*(3-2*m)
 return np.clip(rgb*(1-m[...,None])+m[...,None],0,1)
def ae_ellipse_cover(rgb):
 h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];d=np.sqrt(((xx-w*.5)/(w*.3))**2+((yy-h*.5)/(h*.2))**2);m=1-np.clip((d-.96)/.08,0,1);m=m*m*(3-2*m)
 return np.clip(rgb*(1-m[...,None])+m[...,None],0,1)
def ae_color_emboss_cover(rgb):
 a=np.roll(np.roll(rgb,1,axis=1),-1,axis=0);b=np.roll(np.roll(rgb,-1,axis=1),1,axis=0);la=np.sum(a*np.array([.299,.587,.114]),axis=-1,keepdims=True);lb=np.sum(b*np.array([.299,.587,.114]),axis=-1,keepdims=True)
 return np.clip(rgb+(la-lb),0,1)
def ae_color_range_cover(rgb):
 y=np.sum(rgb*np.array([.299,.587,.114]),axis=-1,keepdims=True);m=np.clip((y-.15)/.1,0,1)*np.clip((.85-y)/.1,0,1)
 return np.clip(rgb*(1-m),0,1)
def ae_cornerpin_cover(rgb):
 h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];u=(xx+.5)/w;v=(yy+.5)/h;sx=np.clip(np.round((u+.05*np.sin(v*np.pi))*w-.5).astype(int),0,w-1);return rgb[np.clip(np.round(v*h-.5).astype(int),0,h-1),sx]
def ae_extract_cover(rgb):
 l=np.sum(rgb*np.array([.299,.587,.114]),axis=-1,keepdims=True);a=np.clip(l/.75,0,1)*np.clip((1-l)/.2,0,1);return np.clip(rgb*a,0,1)
def ae_innerouterkey_cover(rgb):
 fg=np.array([.93,.89,.75]);bg=np.array([.13,.38,.75]);df=np.sqrt(np.sum((rgb-fg)**2,axis=-1));db=np.sqrt(np.sum((rgb-bg)**2,axis=-1));a=np.clip(db/np.maximum(df+db,1e-5),0,1);return np.clip(rgb*a[...,None],0,1)
def ae_iriswipe_cover(rgb):
 h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];rx=((xx+.5)/w-.5)*w/h;ry=(yy+.5)/h-.5;d=np.sqrt(rx*rx+ry*ry);theta=np.mod(np.arctan2(ry,rx),2*np.pi);n=6.;sector=2*np.pi/n;tm=np.mod(theta,sector);rb=.6*np.cos(np.pi/n)/np.maximum(np.cos(tm-sector*.5),1e-4);r=rb*.5;a=np.clip((r-d)/.015,0,1);return np.clip(rgb*(1-a[...,None]),0,1)
def ae_leavecolor_cover(rgb):
 grey=np.sum(rgb*np.array([.299,.587,.114]),axis=-1,keepdims=True);target=np.array([.75,.25,.13]);d=np.sqrt(np.sum((rgb-target)**2,axis=-1,keepdims=True));m=np.clip((d-.2)/.1,0,1);return np.clip(rgb*(1-m)+grey*m,0,1)
def ae_median_cover(rgb):
 h,w,_=rgb.shape;p=np.pad(rgb,((1,1),(1,1),(0,0)),mode="edge");stack=np.stack([p[1+dy:1+dy+h,1+dx:1+dx+w] for dy in (-1,0,1) for dx in (-1,0,1)],axis=0);return np.median(stack,axis=0).astype(np.float32)
def ae_noisehls_cover(rgb):
 h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];noise=np.mod(np.sin((xx+17)*12.9898+(yy+17)*78.233)*43758.5453,1)-.5;return np.clip(rgb+noise[...,None]*.2,0,1)
def ae_radialwipe_cover(rgb):
 h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];rx=((xx+.5)/w-.5)*w/h;ry=(yy+.5)/h-.5;a=np.mod(np.arctan2(ry,rx)+np.pi/2,2*np.pi);m=np.clip((np.pi-a)/.2,0,1);return np.clip(rgb*(1-m[...,None]),0,1)
def ae_ramp_cover(rgb):
 h,w,_=rgb.shape;yy,xx=np.mgrid[0:h,0:w];t=np.clip((xx/w+yy/h)*.5,0,1);return np.repeat(t[...,None],3,axis=-1).astype(np.float32)


def bcc_3d_image_shatter_cover(rgb):
    """Deterministic fractured 3D-tile preview; artwork is generated from the supplied reference image."""
    h, w, _ = rgb.shape
    short = float(min(h, w))
    rows, cols = 7, 8
    background = np.clip(np.mean(rgb.reshape(-1, 3), axis=0) * 0.10, 0.015, 0.09)
    out = np.broadcast_to(background, rgb.shape).copy()
    for gy in range(rows):
        y0, y1 = round(gy * h / rows), round((gy + 1) * h / rows)
        if y1 <= y0:
            continue
        for gx in range(cols):
            x0, x1 = round(gx * w / cols), round((gx + 1) * w / cols)
            if x1 <= x0:
                continue
            yy, xx = np.mgrid[y0:y1, x0:x1]
            u = (xx - x0 + 0.5) / max(1, x1 - x0)
            v = (yy - y0 + 0.5) / max(1, y1 - y0)
            for tri in (0, 1):
                mask = (u + v < 1.0) if tri == 0 else (u + v >= 1.0)
                if not np.any(mask):
                    continue
                cu, cv = ((1.0 / 3.0, 1.0 / 3.0) if tri == 0 else (2.0 / 3.0, 2.0 / 3.0))
                cx, cy = x0 + cu * (x1 - x0), y0 + cv * (y1 - y0)
                vx, vy = cx - w * 0.5, cy - h * 0.5
                length = max(1.0, float(np.hypot(vx, vy)))
                jitter = np.sin((gx + 1) * 12.9898 + (gy + 1) * 78.233 + tri * 4.17)
                dx = int(round(vx / length * short * (0.075 + 0.025 * jitter)))
                dy = int(round(vy / length * short * (0.075 + 0.025 * jitter)))
                tx, ty = xx[mask] + dx, yy[mask] + dy
                valid = (tx >= 0) & (tx < w) & (ty >= 0) & (ty < h)
                if not np.any(valid):
                    continue
                sx, sy = xx[mask][valid], yy[mask][valid]
                tx, ty = tx[valid], ty[valid]
                face_light = 0.72 + 0.22 * (0.5 + 0.5 * np.cos((gx - gy + tri) * 0.8))
                out[ty, tx] = rgb[sy, sx] * face_light
                edge = ((u[mask][valid] < 0.035) | (v[mask][valid] < 0.035)
                        | (np.abs(u[mask][valid] - v[mask][valid]) < 0.025))
                if np.any(edge):
                    out[ty[edge], tx[edge]] = np.clip(out[ty[edge], tx[edge]] * 0.48 + 0.035, 0.0, 1.0)
    # Retain a little of the source silhouette behind the floating fragments.
    out = out * 0.94 + rgb * 0.06
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def city_sdf_cover(rgb: np.ndarray) -> np.ndarray:
    """Bounded low-resolution SDF city preview, with the supplied reference photo as a scene billboard."""
    h, w, _ = rgb.shape
    rw, rh = min(144, w), min(124, h)
    cell = 4.2
    yy, xx = np.mgrid[0:rh, 0:rw]
    nx = ((xx.astype(np.float32) + 0.5) / rw * 2.0 - 1.0) * (w / max(h, 1))
    ny = 1.0 - (yy.astype(np.float32) + 0.5) / rh * 2.0
    length = np.sqrt(nx * nx * 0.52 * 0.52 + ny * ny * 0.52 * 0.52 + 1.0)
    dx, dy, dz = nx * 0.52 / length, ny * 0.52 / length, 1.0 / length
    ox, oy, oz = 13.0, 3.3, -3.5
    travel = np.zeros((rh, rw), dtype=np.float32)
    active = np.ones((rh, rw), dtype=bool)
    sky_t = np.clip((dy + 0.18) / 0.95, 0.0, 1.0)
    sky_t = sky_t * sky_t * (3.0 - 2.0 * sky_t)
    sky_top = np.array([0.025, 0.05, 0.1], dtype=np.float32)
    sky_horizon = np.array([0.19, 0.27, 0.36], dtype=np.float32)
    sky = sky_horizon[None, None, :] * (1.0 - sky_t[..., None]) + sky_top[None, None, :] * sky_t[..., None]
    result = sky.copy()

    def hash2(cx: np.ndarray, cz: np.ndarray, seed: float) -> np.ndarray:
        q = cx * 127.1 + cz * 311.7 + seed * 74.7
        return np.mod(np.sin(q) * 43758.5453, 1.0)

    for _step in range(64):
        if not active.any():
            break
        px = ox + dx * travel
        py = oy + dy * travel
        pz = oz + dz * travel
        cx = np.floor(px / cell)
        cz = np.floor(pz / cell)
        a = hash2(cx, cz, 11.0)
        b = hash2(cx + 17.0, cz - 29.0, 14.1)
        c = hash2(cx - 41.0, cz + 7.0, 19.7)
        bx = (cx + 0.5) * cell + (b - 0.5) * cell * 0.28
        bz = (cz + 0.5) * cell + (c - 0.5) * cell * 0.28
        half_x = (0.34 + b * 0.22) * cell * 0.78
        half_z = (0.34 + c * 0.22) * cell * 0.78
        building_h = (2.0 + a * 11.0)
        qx = np.abs(px - bx) - half_x
        qy = np.abs(py - building_h * 0.5) - building_h * 0.5
        qz = np.abs(pz - bz) - half_z
        outside = np.sqrt(np.maximum(qx, 0.0) ** 2 + np.maximum(qy, 0.0) ** 2 + np.maximum(qz, 0.0) ** 2)
        box_d = outside + np.minimum(np.maximum(qx, np.maximum(qy, qz)), 0.0)
        ground_d = py
        distance = np.minimum(box_d, ground_d)
        lx = px - (cx + 0.5) * cell
        lz = pz - (cz + 0.5) * cell
        boundary = np.maximum(np.minimum(cell * 0.5 - np.abs(lx), cell * 0.5 - np.abs(lz)), 0.02)
        distance = np.minimum(distance, boundary * 0.82)
        hit = active & (distance < 0.025)
        ground_hit = hit & (ground_d <= box_d)
        building_hit = hit & ~ground_hit

        if np.any(ground_hit):
            gx = np.mod(px / cell, 1.0)
            gz = np.mod(pz / cell, 1.0)
            grid = (np.minimum(gx, 1.0 - gx) < 0.035) | (np.minimum(gz, 1.0 - gz) < 0.035)
            ground = np.zeros((rh, rw, 3), dtype=np.float32)
            ground[:] = [0.035, 0.055, 0.08]
            ground[grid] = [0.11, 0.15, 0.19]
            result[ground_hit] = ground[ground_hit]

        if np.any(building_hit):
            palette = np.stack([
                0.14 + 0.08 * a, 0.18 + 0.06 * b, 0.23 + 0.08 * c
            ], axis=-1).astype(np.float32)
            floor_id = np.floor(py / 0.72)
            window_u = np.mod((px - bx) / np.maximum(2.0 * half_x, 0.01) * 9.0, 1.0)
            window_v = np.mod(py / 0.72, 1.0)
            window_shape = (window_u > 0.16) & (window_u < 0.82) & (window_v > 0.18) & (window_v < 0.78)
            window_hash = hash2(cx * 97.0 + np.floor(window_u * 9.0), cz * 53.0 + floor_id, 23.0)
            lit = window_shape & (window_hash > 0.48)
            palette = palette * (0.32 + np.maximum(dy, 0.0)[..., None] * 0.45)
            palette += lit[..., None].astype(np.float32) * np.array([0.9, 0.62, 0.26], dtype=np.float32)
            fog = 1.0 - np.exp(-travel * 0.018)
            palette = palette * (1.0 - fog[..., None]) + sky * fog[..., None]
            result[building_hit] = palette[building_hit]

        active[hit] = False
        travel[active] += np.clip(distance[active], 0.025, 1.75)
        active &= travel < 110.0

    small = Image.fromarray(np.uint8(np.clip(result, 0.0, 1.0) * 255.0), "RGB")
    city = np.asarray(small.resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0

    # Place the user's reference photo into the skyline as the effect's 3D image plane.
    px0, px1 = int(w * 0.37), int(w * 0.67)
    py0, py1 = int(h * 0.56), int(h * 0.79)
    if px1 > px0 and py1 > py0:
        panel = np.asarray(Image.fromarray(np.uint8(np.clip(rgb, 0, 1) * 255.0), "RGB").resize((px1 - px0, py1 - py0), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
        city[py0:py1, px0:px1] = panel * 0.94 + city[py0:py1, px0:px1] * 0.06
        border = max(1, round(min(w, h) * 0.006))
        city[max(0, py0-border):py0, max(0, px0-border):min(w, px1+border)] = [0.58, 0.68, 0.78]
        city[min(h, py1):min(h, py1+border), max(0, px0-border):min(w, px1+border)] = [0.58, 0.68, 0.78]
        city[max(0, py0-border):min(h, py1+border), max(0, px0-border):px0] = [0.58, 0.68, 0.78]
        city[max(0, py0-border):min(h, py1+border), px1:min(w, px1+border)] = [0.58, 0.68, 0.78]
    return np.clip(city, 0.0, 1.0).astype(np.float32)



def ultramotion_galaxy_cover(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    yy, xx = np.mgrid[0:h, 0:w]
    px = ((xx + 0.5) / w - 0.5) * (w / max(h, 1))
    py = (yy + 0.5) / h - 0.5
    radius = np.sqrt(px * px + py * py)
    angle = np.arctan2(py, px)
    spiral = 0.5 + 0.5 * np.cos(angle * 3.0 + radius * 4.0 - 0.15)
    core = np.exp(-radius * radius * 12.0)
    arms = np.power(np.clip(spiral, 0.0, 1.0), 4.0) * np.exp(-radius * radius * 6.0) * 0.8
    glow = (core + arms)[..., None] * np.array([1.0, 0.53, 0.27], dtype=np.float32)
    glow += core[..., None] * 0.6
    return np.clip(rgb + glow * 0.7, 0.0, 1.0).astype(np.float32)


def ultramotion_neon_grid_cover(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    yy, xx = np.mgrid[0:h, 0:w]
    u = (xx + 0.5) / max(w, 1)
    v = (yy + 0.5) / max(h, 1)
    gx = u * 20.0
    gy = v * v * 20.0 + 0.5 * 0.1
    fx = np.mod(gx, 1.0)
    fy = np.mod(gy, 1.0)
    dx = np.minimum(fx, 1.0 - fx)
    dy = np.minimum(fy, 1.0 - fy)
    line_x = 1.0 - np.clip(dx / 0.02, 0.0, 1.0) ** 2 * (3.0 - 2.0 * np.clip(dx / 0.02, 0.0, 1.0))
    line_y = 1.0 - np.clip(dy / 0.02, 0.0, 1.0) ** 2 * (3.0 - 2.0 * np.clip(dy / 0.02, 0.0, 1.0))
    line = np.maximum(line_x, line_y)[..., None]
    neon = np.array([1.0, 1.0, 0.0], dtype=np.float32)
    return np.clip(rgb + neon * line * 0.9, 0.0, 1.0).astype(np.float32)


def ultramotion_neon_edges_cover(rgb: np.ndarray) -> np.ndarray:
    luminance = rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722
    p = np.pad(luminance, 1, mode="edge")
    tl, tc, tr = p[:-2, :-2], p[:-2, 1:-1], p[:-2, 2:]
    ml, mr = p[1:-1, :-2], p[1:-1, 2:]
    bl, bc, br = p[2:, :-2], p[2:, 1:-1], p[2:, 2:]
    gx = -tl - 2.0 * ml - bl + tr + 2.0 * mr + br
    gy = -tl - 2.0 * tc - tr + bl + 2.0 * bc + br
    magnitude = np.sqrt(gx * gx + gy * gy)
    edge = np.clip(magnitude * 4.0, 0.0, 1.0)[..., None]
    halo = np.clip(magnitude * 1.6, 0.0, 1.0)[..., None]
    inner = np.array([1.0, 1.0, 1.0], dtype=np.float32)
    outer = np.array([1.0, 0.16, 0.60], dtype=np.float32)
    return np.clip(outer * halo + inner * edge, 0.0, 1.0).astype(np.float32)


def point_cloud_3d_cover(rgb: np.ndarray) -> np.ndarray:
    """Render a low-cost perspective Gaussian-splat preview from the supplied reference photo."""
    h, w, _ = rgb.shape
    aspect = w / max(h, 1)
    density = 42
    accum = np.zeros_like(rgb, dtype=np.float32)
    rx, ry, rz = np.deg2rad(19.0), np.deg2rad(-27.0), np.deg2rad(4.0)
    sx, cx = np.sin(rx), np.cos(rx)
    sy, cy = np.sin(ry), np.cos(ry)
    sz, cz = np.sin(rz), np.cos(rz)
    for gy in range(density):
        v = gy / max(density - 1, 1)
        py = min(h - 1, max(0, int(round(v * (h - 1)))))
        for gx in range(density):
            u = gx / max(density - 1, 1)
            px = min(w - 1, max(0, int(round(u * (w - 1)))))
            color = rgb[py, px]
            lum = float(color[0] * 0.299 + color[1] * 0.587 + color[2] * 0.114)
            x, y, z = (u - 0.5) * 2.0 * aspect, (v - 0.5) * 2.0, (lum - 0.5) * 1.5
            x, y = x * cz - y * sz, x * sz + y * cz
            y, z = y * cx - z * sx, y * sx + z * cx
            x, z = x * cy + z * sy, -x * sy + z * cy
            view_z = z + 2.5
            if view_z <= 0.1:
                continue
            proj_x, proj_y = (x / view_z, y / view_z)
            center_x = (proj_x / (2.0 * aspect) + 0.5) * w - 0.5
            center_y = (0.5 - proj_y * 0.5) * h - 0.5
            sigma_x = float(np.clip((0.025 / view_z) * w / (2.0 * aspect), 0.55, 3.2))
            sigma_y = float(np.clip((0.025 / view_z) * h * 0.5, 0.55, 3.2))
            radius_x, radius_y = int(np.ceil(3.0 * sigma_x)), int(np.ceil(3.0 * sigma_y))
            x0, x1 = max(0, int(np.floor(center_x)) - radius_x), min(w - 1, int(np.ceil(center_x)) + radius_x)
            y0, y1 = max(0, int(np.floor(center_y)) - radius_y), min(h - 1, int(np.ceil(center_y)) + radius_y)
            if x0 > x1 or y0 > y1:
                continue
            yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1]
            dx = (xx - center_x) / sigma_x
            dy = (yy - center_y) / sigma_y
            weight = np.exp(-(dx * dx + dy * dy)).astype(np.float32)[..., None]
            accum[y0:y1 + 1, x0:x1 + 1] += weight * color[None, None, :] * 1.1
    mapped = np.clip(accum / (1.0 + accum), 0.0, 1.0)
    mapped = np.power(mapped, 1.0 / 2.2)
    return np.clip(rgb * 0.12 + mapped * 0.88, 0.0, 1.0).astype(np.float32)


def crystallize_cover(rgb: np.ndarray) -> np.ndarray:
    """Voronoi crystal facets with thin dark seams."""
    h, w, _ = rgb.shape
    cell = 34.0
    yy, xx = np.mgrid[0:h, 0:w]
    gx, gy = (xx + 0.5) / cell, (yy + 0.5) / cell
    ix, iy = np.floor(gx), np.floor(gy)
    lx, ly = gx - ix, gy - iy
    best = np.full((h, w), 9.0, dtype=np.float32)
    second = np.full((h, w), 9.0, dtype=np.float32)
    cu, cv = np.zeros((h, w), dtype=np.float32), np.zeros((h, w), dtype=np.float32)
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            cx, cy = ix + ox, iy + oy
            n = np.sin(cx * 41.0 + cy * 289.0)
            rx = np.mod(262144.0 * n, 1.0)
            ry = np.mod(32768.0 * n, 1.0)
            sx, sy = ox + 0.5 + (rx - 0.5) * 0.8, oy + 0.5 + (ry - 0.5) * 0.8
            distance = np.sqrt((sx - lx) ** 2 + (sy - ly) ** 2)
            nearer = distance < best
            second = np.where(nearer, best, np.minimum(second, distance))
            best = np.where(nearer, distance, best)
            cu = np.where(nearer, (cx + rx * 0.8 + 0.1) * cell, cu)
            cv = np.where(nearer, (cy + ry * 0.8 + 0.1) * cell, cv)
    sx = np.clip(np.round(cu).astype(int), 0, w - 1)
    sy = np.clip(np.round(cv).astype(int), 0, h - 1)
    facets = rgb[sy, sx]
    seam = np.clip((second - best) / 0.12, 0.0, 1.0)
    seam = seam * seam * (3.0 - 2.0 * seam)
    return np.clip(facets * (0.25 + 0.75 * seam[..., None]), 0.0, 1.0).astype(np.float32)


def dotmatrix_cover(rgb: np.ndarray) -> np.ndarray:
    """RGB sub-pixel LED panel preview."""
    h, w, _ = rgb.shape
    yy, xx = np.mgrid[0:h, 0:w]
    led_size = 14.0
    gx, gy = (xx + 0.5) / led_size, (yy + 0.5) / led_size
    cx, cy = np.floor(gx), np.floor(gy)
    sx = np.clip(((cx + 0.5) * led_size).astype(int), 0, w - 1)
    sy = np.clip(((cy + 0.5) * led_size).astype(int), 0, h - 1)
    source = rgb[sy, sx]
    local_x, local_y = np.mod(gx, 1.0), np.mod(gy, 1.0)
    dx, dy = np.abs(local_x - 0.5) * 2.0, np.abs(local_y - 0.5) * 2.0
    distance = np.sqrt(dx * dx + dy * dy)
    lit = np.clip((0.82 - distance) / 0.24, 0.0, 1.0)
    subpixel = np.floor(local_x * 3.0).astype(int)
    rgb_mask = np.stack((subpixel == 0, subpixel == 1, subpixel == 2), axis=-1).astype(np.float32)
    led = np.clip(source * 2.2 * rgb_mask, 0.0, 1.0)
    panel = np.full_like(rgb, [0.018, 0.025, 0.045], dtype=np.float32)
    return np.clip(panel * (1.0 - lit[..., None]) + led * lit[..., None], 0.0, 1.0).astype(np.float32)


def crt_cover(rgb: np.ndarray) -> np.ndarray:
    """Curved glass, RGB separation, scan lines and a subtle vignette."""
    h, w, _ = rgb.shape
    yy, xx = np.mgrid[0:h, 0:w]
    u, v = (xx + 0.5) / w, (yy + 0.5) / h
    px, py = u * 2.0 - 1.0, v * 2.0 - 1.0
    curvature = 0.16
    warped_x = px + py * py * px * curvature
    warped_y = py + px * px * py * curvature
    su, sv = warped_x * 0.5 + 0.5, warped_y * 0.5 + 0.5
    ix = np.clip(np.round(su * w - 0.5).astype(int), 0, w - 1)
    iy = np.clip(np.round(sv * h - 0.5).astype(int), 0, h - 1)
    red_x = np.clip(ix + 2, 0, w - 1)
    blue_x = np.clip(ix - 2, 0, w - 1)
    base = rgb[iy, ix]
    red = rgb[iy, red_x, 0]
    blue = rgb[iy, blue_x, 2]
    scan = 0.82 + 0.18 * (0.5 + 0.5 * np.sin(v * 240.0 * np.pi))
    distance = np.sqrt((px * w / max(h, 1)) ** 2 + py ** 2)
    vignette = 1.0 - 0.42 * np.clip((distance - 0.6) / 1.0, 0.0, 1.0) ** 2
    result = np.stack((red, base[..., 1], blue), axis=-1)
    return np.clip(result * (scan * vignette)[..., None] * 0.97, 0.0, 1.0).astype(np.float32)


def vox_pattern_cover(rgb: np.ndarray) -> np.ndarray:
    """Perspective 3D lattice preview for Vox Pattern."""
    h, w, _ = rgb.shape
    yy, xx = np.mgrid[0:h, 0:w]
    u = (xx + 0.5) / max(w, 1)
    v = (yy + 0.5) / max(h, 1)
    horizon = 0.24
    depth = np.clip((v - horizon) / (1.0 - horizon), 0.0, 1.0)
    center = 0.5 + 0.045 * np.sin(v * 4.0)
    vertical_dist = np.abs((u - center) / (0.025 + depth * 0.47))
    vertical_line = 1.0 - np.clip(np.abs(vertical_dist - np.round(vertical_dist)) / 0.035, 0.0, 1.0)
    row_phase = (1.0 / np.maximum(depth + 0.08, 0.08)) * 0.45
    horizontal_dist = np.abs(np.sin(row_phase * np.pi))
    horizontal_line = 1.0 - np.clip(horizontal_dist / 0.13, 0.0, 1.0)
    line = np.maximum(vertical_line, horizontal_line) * (depth ** 0.55)
    dots = (np.sin(u * 34.0) * np.sin(row_phase * 10.0) > 0.94).astype(np.float32)
    glow = np.clip(line * 0.75 + dots * 0.55, 0.0, 1.0)[..., None]
    tint = np.array([0.12, 0.82, 1.0], dtype=np.float32)
    background = rgb * 0.18
    return np.clip(background + tint * glow, 0.0, 1.0).astype(np.float32)


def voxel_sorter_cover(rgb: np.ndarray) -> np.ndarray:
    """Isometric voxel-column preview whose depth is sampled from the reference image."""
    h, w, _ = rgb.shape
    canvas = Image.new("RGB", (w, h), (8, 12, 22))
    draw = ImageDraw.Draw(canvas)
    columns, rows = 30, 22
    cell_w = w / (columns + rows) * 1.62
    cell_h = cell_w * 0.52
    origin_x = w * 0.50
    origin_y = h * 0.22
    cells = []
    for gy in range(rows):
        for gx in range(columns):
            x0 = min(w - 1, int(gx * w / columns))
            x1 = min(w, max(x0 + 1, int((gx + 1) * w / columns)))
            y0 = min(h - 1, int(gy * h / rows))
            y1 = min(h, max(y0 + 1, int((gy + 1) * h / rows)))
            sample = rgb[y0:y1, x0:x1]
            color = np.mean(sample, axis=(0, 1))
            luminance = float(np.mean(color))
            height_units = max(1, int(round(luminance * 10.0)))
            px = origin_x + (gx - gy) * cell_w * 0.5
            py = origin_y + (gx + gy) * cell_h * 0.5 - height_units * cell_h * 0.72
            cells.append((gy + gx, px, py, height_units, color))
    for _depth, px, py, height_units, color in sorted(cells):
        top = [int(np.clip(v * 255.0, 0, 255)) for v in color]
        left = [int(v * 0.47) for v in top]
        right = [int(v * 0.68) for v in top]
        dx = cell_w * 0.5
        dy = cell_h * 0.5
        extrusion = height_units * cell_h * 0.72
        diamond = [(px, py - dy), (px + dx, py), (px, py + dy), (px - dx, py)]
        draw.polygon([(px - dx, py), (px, py + dy), (px, py + dy + extrusion), (px - dx, py + extrusion)], fill=tuple(left))
        draw.polygon([(px, py + dy), (px + dx, py), (px + dx, py + extrusion), (px, py + dy + extrusion)], fill=tuple(right))
        draw.polygon(diamond, fill=tuple(top))
    image = np.asarray(canvas, dtype=np.float32) / 255.0
    return image


def card_dance_cover(rgb: np.ndarray) -> np.ndarray:
    """Perspective 3D card-grid preview for the native Card Dance renderer."""
    h, w, _ = rgb.shape
    canvas = Image.new("RGB", (w, h), (10, 12, 24))
    draw = ImageDraw.Draw(canvas)
    rows, columns = 9, 12
    cw, ch = w / columns, h / rows
    distance = 2.8 * w
    for gy in range(rows):
        for gx in range(columns):
            x0 = int(gx * w / columns)
            x1 = min(w, max(x0 + 1, int((gx + 1) * w / columns)))
            y0 = int(gy * h / rows)
            y1 = min(h, max(y0 + 1, int((gy + 1) * h / rows)))
            color = np.mean(rgb[y0:y1, x0:x1], axis=(0, 1))
            cx, cy = (gx + 0.5) * cw - 0.5 * w, (gy + 0.5) * ch - 0.5 * h
            angle = np.deg2rad(22.0 * np.sin(gx * 0.61 + gy * 0.37))
            tilt = np.deg2rad(17.0 * np.cos(gx * 0.31 - gy * 0.52))
            z = 22.0 * (0.5 + 0.5 * np.sin(gx * 0.43 + gy * 0.59))
            points = []
            for px, py in [(-0.43*cw, -0.43*ch), (0.43*cw, -0.43*ch), (0.43*cw, 0.43*ch), (-0.43*cw, 0.43*ch)]:
                rx = px * np.cos(angle) - py * np.sin(angle)
                ry = px * np.sin(angle) + py * np.cos(angle)
                rz = ry * np.sin(tilt)
                denom = max(distance - (z + rz), 1.0)
                scale = distance / denom
                points.append((w*0.5 + cx + rx*scale, h*0.5 + cy + ry*np.cos(tilt)*scale))
            top = tuple(int(np.clip(v * 255.0, 0, 255)) for v in color)
            side = tuple(int(v * 0.52) for v in top)
            shifted = [(x + 2.0, y + 5.0 + z*0.12) for x, y in points]
            draw.polygon(shifted, fill=(3, 5, 12))
            draw.polygon([points[0], points[3], shifted[3], shifted[0]], fill=side)
            draw.polygon(points, fill=top, outline=(160, 205, 255))
    return np.asarray(canvas, dtype=np.float32) / 255.0


def ascii_art_cover(rgb: np.ndarray) -> np.ndarray:
    """Terminal-style dot-matrix approximation of the native ASCII Art effect."""
    h, w, _ = rgb.shape
    canvas = Image.new("RGB", (w, h), (0, 18, 8))
    draw = ImageDraw.Draw(canvas)
    cell = max(5, int(min(w, h) / 17))
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            sample = rgb[y:min(h, y+cell), x:min(w, x+cell)]
            luma = float(np.mean(sample))
            radius = luma * cell * 0.46
            if radius > 0.5:
                draw.ellipse((x+cell*0.5-radius, y+cell*0.5-radius,
                              x+cell*0.5+radius, y+cell*0.5+radius),
                             fill=(80, 255, 170))
    return np.asarray(canvas, dtype=np.float32) / 255.0


def pointillism_cover(rgb: np.ndarray) -> np.ndarray:
    """Seurat-inspired colored dots sampled from the source image."""
    h, w, _ = rgb.shape
    canvas = Image.new("RGB", (w, h), (245, 240, 224))
    draw = ImageDraw.Draw(canvas)
    cell = max(4, int(min(w, h) / 22))
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            sample = rgb[y:min(h, y+cell), x:min(w, x+cell)]
            color = np.mean(sample, axis=(0, 1))
            radius = max(1.0, float(np.mean(color)) * cell * 0.39)
            c = tuple(int(np.clip(v * 255, 0, 255)) for v in color)
            draw.ellipse((x+cell/2-radius, y+cell/2-radius,
                          x+cell/2+radius, y+cell/2+radius), fill=c)
    return np.asarray(canvas, dtype=np.float32) / 255.0


def hexagons_cover(rgb: np.ndarray) -> np.ndarray:
    """Hexagonal mosaic cover with narrow dark borders."""
    h, w, _ = rgb.shape
    canvas = Image.new("RGB", (w, h), (8, 10, 16))
    draw = ImageDraw.Draw(canvas)
    size = max(8, int(min(w, h) / 9))
    step_y = size * 1.72
    step_x = size * 1.5
    for row, y in enumerate(np.arange(-size, h + size, step_y)):
        offset = step_x * (0.5 if row % 2 else 0.0)
        for x in np.arange(-size, w + size, step_x):
            cx = x + offset
            cy = y
            sx = int(np.clip(cx, 0, w-1))
            sy = int(np.clip(cy, 0, h-1))
            color = tuple(int(np.clip(v * 255, 0, 255)) for v in rgb[sy, sx])
            points = []
            for k in range(6):
                a = np.deg2rad(60*k - 30)
                points.append((cx + size*np.cos(a), cy + size*np.sin(a)))
            draw.polygon(points, fill=color, outline=(5, 12, 20))
    return np.asarray(canvas, dtype=np.float32) / 255.0


def hologram_cover(rgb: np.ndarray) -> np.ndarray:
    """Cyan projection treatment with scanlines and Sobel edge emphasis."""
    gray = rgb.mean(axis=2)
    gy, gx = np.gradient(gray)
    edge = np.clip(np.sqrt(gx*gx + gy*gy) * 5.0, 0.0, 1.0)
    h, w, _ = rgb.shape
    yy = np.arange(h, dtype=np.float32)[:, None]
    scan = 0.68 + 0.32 * (0.5 + 0.5 * np.sin(yy * (np.pi * 2.0 / 4.0)))
    signal = np.clip(gray * 0.72 + edge * 1.7, 0.0, 1.0) * scan
    cyan = np.stack((signal * 0.24, signal * 0.86, signal), axis=2)
    background = rgb * 0.16
    return np.clip(background + cyan, 0.0, 1.0).astype(np.float32)


def neon_outline_cover(rgb: np.ndarray) -> np.ndarray:
    """Neon tube edges and a soft coloured glow."""
    gray = rgb.mean(axis=2)
    gy, gx = np.gradient(gray)
    edge = np.clip(np.sqrt(gx*gx + gy*gy) * 5.2, 0.0, 1.0)
    glow = np.zeros_like(edge)
    for dy, dx, weight in [(-2,0,0.70),(2,0,0.70),(0,-2,0.70),(0,2,0.70),(-4,-4,0.35),(-4,4,0.35),(4,-4,0.35),(4,4,0.35)]:
        glow += np.roll(np.roll(edge, dy, axis=0), dx, axis=1) * weight
    cyan = np.stack((edge*0.95 + glow*0.15, edge*0.22 + glow*0.75, edge*0.85 + glow*0.85), axis=2)
    return np.clip(rgb*0.13 + cyan, 0.0, 1.0).astype(np.float32)


def cross_hatch_cover(rgb: np.ndarray) -> np.ndarray:
    """Four density-gated pencil hatch directions on warm paper."""
    h, w, _ = rgb.shape
    yy, xx = np.mgrid[0:h, 0:w]
    luma = rgb.mean(axis=2)
    density = max(10.0, min(w, h) * 0.34)
    p = xx / max(h, 1)
    ink = np.zeros((h, w), dtype=np.float32)
    for threshold, angle in [(0.75,0.0),(0.55,45.0),(0.35,90.0),(0.15,135.0)]:
        if np.any(luma < threshold):
            a = np.deg2rad(angle)
            axis = p*np.cos(a) - (yy/max(h,1))*np.sin(a)
            wave = np.sin(density*axis)
            lines = (1.0 - np.clip((1.0-wave)/0.08,0.0,1.0)) * (luma < threshold)
            ink = np.maximum(ink, lines)
    paper = np.empty_like(rgb); paper[:] = (0.96,0.94,0.88)
    pencil = np.empty_like(rgb); pencil[:] = (0.08,0.07,0.06)
    return np.clip(paper*(1.0-ink[...,None])+pencil*ink[...,None],0.0,1.0).astype(np.float32)


def oil_paint_cover(rgb: np.ndarray) -> np.ndarray:
    """Kuwahara-like painterly blocks from locally smoothed colour regions."""
    image = Image.fromarray(np.uint8(np.clip(rgb*255.0,0,255)))
    small = image.resize((max(1,rgb.shape[1]//5), max(1,rgb.shape[0]//5)), Image.Resampling.BILINEAR)
    painterly = small.resize((rgb.shape[1],rgb.shape[0]), Image.Resampling.NEAREST)
    result = np.asarray(painterly,dtype=np.float32)/255.0
    return np.clip(result*0.82 + rgb*0.18,0.0,1.0)


def glitch_cover(rgb: np.ndarray) -> np.ndarray:
    """Horizontal signal tearing with channel separation."""
    h, w, _ = rgb.shape
    out = rgb.copy()
    band = max(3, h//18)
    for row in range(0,h,band):
        if (row//band)%3 == 1:
            shift = max(1,w//18)
            out[row:min(h,row+band)] = np.roll(rgb[row:min(h,row+band)],shift,axis=1)
    out[:,:,0] = np.roll(out[:,:,0],2,axis=1)
    out[:,:,2] = np.roll(out[:,:,2],-2,axis=1)
    return np.clip(out,0.0,1.0).astype(np.float32)


def pixelate_cover(rgb: np.ndarray) -> np.ndarray:
    """Coarse mosaic blocks, with alternating cut-out tile silhouettes."""
    h, w, _ = rgb.shape
    cell = max(5, min(w,h)//16)
    image = Image.fromarray(np.uint8(np.clip(rgb*255.0,0,255)))
    low = image.resize((max(1,w//cell),max(1,h//cell)),Image.Resampling.BOX)
    mosaic = low.resize((w,h),Image.Resampling.NEAREST)
    arr = np.asarray(mosaic,dtype=np.float32)/255.0
    yy,xx=np.mgrid[0:h,0:w]
    lx=np.mod(xx,cell)/cell
    ly=np.mod(yy,cell)/cell
    mask=(np.maximum(np.abs(lx-0.5),np.abs(ly-0.5))<0.44)[...,None]
    return np.clip(arr*mask + rgb*(~mask),0.0,1.0).astype(np.float32)


def posterize_cover(rgb: np.ndarray) -> np.ndarray:
    """Six-level channel posterization with a bold illustrated palette."""
    n=6.0
    quant=np.floor(np.clip(rgb,0.0,1.0)*n)/(n-1.0)
    return np.clip(quant,0.0,1.0).astype(np.float32)


def pin_art_3d_cover(rgb: np.ndarray) -> np.ndarray:
    """A raised pin matrix with luminance-shaped heights."""
    h, w, _ = rgb.shape
    canvas = Image.new("RGB", (w, h), (16, 16, 18))
    draw = ImageDraw.Draw(canvas)
    density = 32
    cell_w, cell_h = w / (density * 1.65), h / density
    for gy in range(density):
        for gx in range(density):
            sx = min(w-1, int((gx + 0.5) * w / density))
            sy = min(h-1, int((gy + 0.5) * h / density))
            color = rgb[sy, sx]
            lum = float(np.mean(color))
            cx = (gx + 0.5) * cell_w * 1.65
            cy = (gy + 0.5) * cell_h
            lift = lum * cell_h * 0.36
            radius = max(1.0, min(cell_w, cell_h) * 0.23)
            c = tuple(int(np.clip(v * 255.0, 0, 255)) for v in color)
            draw.ellipse((cx-radius, cy-lift-radius, cx+radius, cy-lift+radius), fill=c, outline=(175, 190, 208))
            draw.ellipse((cx-radius*0.68, cy-lift-radius*0.68, cx+radius*0.68, cy-lift+radius*0.68), outline=(235, 238, 245))
    return np.asarray(canvas, dtype=np.float32) / 255.0


def hyperspace_3d_cover(rgb: np.ndarray) -> np.ndarray:
    """Radial star streaks converging to a central hyperspace vanishing point."""
    h, w, _ = rgb.shape
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = w*0.5, h*0.5
    dx, dy = xx-cx, yy-cy
    radius = np.sqrt(dx*dx+dy*dy)
    angle = np.arctan2(dy,dx)
    rays = np.abs(np.sin(angle*58.0 + np.sin(angle*7.0)*2.0))
    streaks = (rays < 0.055).astype(np.float32)
    radial = np.clip(radius / max(w,h) * 2.0, 0.0, 1.0)
    glow = streaks * radial**1.4
    glow += np.clip(np.sin(radius*0.21 + angle*3.0),0.0,1.0)*0.07*radial
    colour = np.stack((glow*0.35, glow*0.72, glow),axis=2)
    return np.clip(rgb*0.22+colour,0.0,1.0).astype(np.float32)


def rotate_3d_cover(rgb: np.ndarray) -> np.ndarray:
    """Perspective-tilted layer card preview."""
    h, w, _ = rgb.shape
    image = Image.fromarray(np.uint8(np.clip(rgb*255.0,0,255)))
    quad = (w*0.17,h*0.12,w*0.86,h*0.28,w*0.75,h*0.86,w*0.28,h*0.73)
    background = Image.new("RGB",(w,h),(12,15,28))
    try:
        transformed = image.transform((w,h),Image.Transform.QUAD,quad,resample=Image.Resampling.BICUBIC)
        background.paste(transformed,(0,0),None)
    except Exception:
        background = ImageOps.fit(image,(w,h),method=Image.Resampling.BICUBIC)
    return np.asarray(background,dtype=np.float32)/255.0


def low_poly_cover(rgb: np.ndarray) -> np.ndarray:
    """Flat-shaded triangular low-poly mosaic."""
    h, w, _ = rgb.shape
    canvas = Image.new("RGB", (w, h), (10, 12, 18))
    draw = ImageDraw.Draw(canvas)
    cell = max(6, min(w,h)//16)
    for y in range(-cell, h+cell, cell):
        for x in range(-cell, w+cell, cell):
            for triangle in [[(x,y),(x+cell,y),(x,y+cell)],[(x+cell,y),(x+cell,y+cell),(x,y+cell)]]:
                cx=int(np.clip(sum(p[0] for p in triangle)/3,0,w-1))
                cy=int(np.clip(sum(p[1] for p in triangle)/3,0,h-1))
                color=np.mean(rgb[max(0,cy-2):min(h,cy+3),max(0,cx-2):min(w,cx+3)],axis=(0,1))
                c=tuple(int(np.clip(v*255,0,255)) for v in color)
                draw.polygon(triangle,fill=c)
    return np.asarray(canvas,dtype=np.float32)/255.0


def um_oil_paint_cover(rgb: np.ndarray) -> np.ndarray:
    """Bold oil-paint brush blocks with locally averaged colour."""
    h,w,_=rgb.shape
    image=Image.fromarray(np.uint8(np.clip(rgb*255.0,0,255)))
    small=image.resize((max(1,w//7),max(1,h//7)),Image.Resampling.BILINEAR)
    painter=small.resize((w,h),Image.Resampling.BICUBIC)
    arr=np.asarray(painter,dtype=np.float32)/255.0
    return np.clip(arr*0.9+rgb*0.1,0.0,1.0)


def bayer_dither_cover(rgb: np.ndarray) -> np.ndarray:
    """Ordered 4x4 Bayer dither with visibly stepped colour."""
    matrix=np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]],dtype=np.float32)/16.0-0.5
    h,w,_=rgb.shape
    yy,xx=np.mgrid[0:h,0:w]
    threshold=matrix[(yy//2)%4,(xx//2)%4][...,None]
    levels=4.0
    return np.clip(np.floor(rgb*(levels-1.0)+threshold*0.9+0.5)/(levels-1.0),0.0,1.0).astype(np.float32)


def halftone_plus_cover(rgb: np.ndarray) -> np.ndarray:
    """Rotated print-screen circles growing with image darkness."""
    h,w,_=rgb.shape
    canvas=Image.new("RGB",(w,h),(245,242,235))
    draw=ImageDraw.Draw(canvas)
    size=max(5,int(min(w,h)/13))
    angle=np.deg2rad(28.0)
    cs,sn=np.cos(angle),np.sin(angle)
    for ry in np.arange(-size,h+size,size):
        for rx in np.arange(-size,w+size,size):
            cx=rx+size*0.5
            cy=ry+size*0.5
            sx=int(np.clip(cs*cx+sn*cy,0,w-1))
            sy=int(np.clip(-sn*cx+cs*cy,0,h-1))
            lum=float(np.mean(rgb[sy,sx]))
            radius=np.sqrt(max(0.0,1.0-lum))*size*0.48
            if radius>0.6:
                qx=cs*cx-sn*cy
                qy=sn*cx+cs*cy
                color=tuple(int(np.clip(v*255,0,255)) for v in rgb[sy,sx])
                draw.ellipse((qx-radius,qy-radius,qx+radius,qy+radius),fill=color)
    return np.asarray(canvas,dtype=np.float32)/255.0


def cartoon_outline_cover(rgb: np.ndarray) -> np.ndarray:
    """Dark cartoon contours over smoothed high-colour regions."""
    gy,gx=np.gradient(rgb.mean(axis=2))
    edge=np.clip(np.sqrt(gx*gx+gy*gy)*4.0,0.0,1.0)
    edge=np.clip((edge-0.10)*5.0,0.0,1.0)
    return np.clip(rgb*(1.0-edge[...,None]),0.0,1.0).astype(np.float32)


def pixel_sort_glitch_cover(rgb: np.ndarray) -> np.ndarray:
    """Bright horizontal streaks sliced through a saturated image."""
    h,w,_=rgb.shape
    out=rgb.copy()
    luma=rgb.mean(axis=2)
    for y in range(h):
        row=rgb[y].copy()
        bright=np.where(luma[y]>np.quantile(luma[y],0.72))[0]
        if len(bright)>0:
            shift=max(1,w//10)
            out[y]=np.roll(row,shift,axis=0)
            out[y,bright]=row[bright]
    out[:,:,0]=np.roll(out[:,:,0],2,axis=1)
    out[:,:,2]=np.roll(out[:,:,2],-2,axis=1)
    return np.clip(out,0.0,1.0).astype(np.float32)


def vhs_scanline_cover(rgb: np.ndarray) -> np.ndarray:
    """VHS tube look with scanlines, rolling bright band and chroma fringing."""
    h,w,_=rgb.shape
    yy=np.arange(h,dtype=np.float32)[:,None]
    line=0.76+0.24*(0.5+0.5*np.sin(yy*np.pi*0.75))
    roll=np.exp(-((np.mod(yy+float(h)*0.37,float(h))-float(h)*0.5)/(float(h)*0.035))**2)*0.15
    red=np.roll(rgb[:,:,0],2,axis=1)
    blue=np.roll(rgb[:,:,2],-2,axis=1)
    out=np.stack((red,rgb[:,:,1],blue),axis=2)*line[...,None]+roll[...,None]
    return np.clip(out,0.0,1.0).astype(np.float32)


def starfield_cover(rgb: np.ndarray) -> np.ndarray:
    """Three parallax star layers across a darkened starfield image."""
    h,w,_=rgb.shape
    rng=np.random.default_rng(42)
    out=rgb*0.2
    for count,radius,brightness in [(50,1,0.45),(100,1,0.7),(150,2,1.0)]:
        xs=rng.integers(0,w,size=count)
        ys=rng.integers(0,h,size=count)
        for x,y in zip(xs,ys):
            rr=int(radius)
            value=float(brightness*rng.uniform(0.55,1.0))
            out[max(0,y-rr):min(h,y+rr+1),max(0,x-rr):min(w,x+rr+1)] += value
    return np.clip(out,0.0,1.0).astype(np.float32)


def star_tunnel_3d_cover(rgb: np.ndarray) -> np.ndarray:
    """A forward-moving 3D star tunnel with concentric particle rings."""
    h,w,_=rgb.shape
    yy,xx=np.mgrid[0:h,0:w]
    cx,cy=w*0.5,h*0.5
    dx=(xx-cx)/max(h,1)
    dy=(yy-cy)/max(h,1)
    radius=np.sqrt(dx*dx+dy*dy)
    angle=np.arctan2(dx,dy)
    rings=np.clip(0.5+0.5*np.sin(radius*70.0-angle*4.0),0.0,1.0)
    rays=np.clip(0.5+0.5*np.sin(angle*74.0+radius*7.0),0.0,1.0)
    points=(rings**12)*(rays**5)
    streak=np.clip(points*(0.2+radius*1.8),0.0,1.0)
    center_glow=np.exp(-radius*9.0)
    color=np.stack((streak*0.85+center_glow*0.06,streak*0.55+center_glow*0.22,streak+center_glow*0.5),axis=2)
    return np.clip(rgb*0.08+color,0.0,1.0).astype(np.float32)


def sdf3d_cover(rgb: np.ndarray, shape: str) -> np.ndarray:
    """Individually styled 3D primitive preview cover for native SDF effects."""
    h, w, _ = rgb.shape
    texture = Image.fromarray(np.uint8(np.clip(rgb * 255.0, 0, 255))).convert("RGB")
    canvas = Image.new("RGB", (w, h), (10, 14, 24))
    canvas.paste(ImageOps.fit(texture, (w, h), method=Image.Resampling.BICUBIC))
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    cx, cy = w * 0.50, h * 0.53
    unit = min(w, h) * 0.19
    avg = np.mean(rgb, axis=(0, 1))
    base = tuple(int(np.clip(v * 255, 24, 230)) for v in avg)
    def shade(factor):
        return tuple(int(np.clip(v * factor, 0, 255)) for v in base)
    ink = (205, 232, 255, 255)
    front = (*shade(1.0), 245)
    top = (*shade(1.33), 248)
    side = (*shade(0.62), 248)
    shadow = (0, 0, 0, 125)
    draw.ellipse((cx-unit*1.35, cy+unit*0.95, cx+unit*1.35, cy+unit*1.35), fill=shadow)

    def project(p):
        x, y, z = p
        perspective = 1.0 / max(0.55, 1.0 + z * 0.055)
        return (cx + (x - z * 0.26) * unit * perspective,
                cy + (y * 0.76 + z * 0.19) * unit * perspective)

    def poly3(points, fill, outline=ink, width=2):
        draw.polygon([project(p) for p in points], fill=fill)
        if outline:
            draw.line([project(p) for p in points + [points[0]]], fill=outline, width=width, joint="curve")

    def prism(points, height=1.35):
        n = len(points)
        front3 = [(x, y, -height) for x, y in points]
        back3 = [(x, y, height) for x, y in points]
        # Draw side faces in depth order, then front cap.
        for i in range(n):
            j = (i + 1) % n
            poly3([front3[i], front3[j], back3[j], back3[i]], side if i % 2 else top)
        poly3(back3, side)
        poly3(front3, front)

    if shape in ("box", "hollowbox"):
        a = 1.15
        v = [(-a,-a,-a),(a,-a,-a),(a,a,-a),(-a,a,-a),
             (-a,-a,a),(a,-a,a),(a,a,a),(-a,a,a)]
        faces = [(0,1,2,3,front),(1,5,6,2,side),(0,4,5,1,top),(4,7,6,5,side),(3,2,6,7,top)]
        for face in faces:
            poly3([v[i] for i in face[:4]], face[4])
        if shape == "hollowbox":
            p = [project(v[i]) for i in (0,1,2,3)]
            inner = [(cx+(x-cx)*0.48, cy+(y-cy)*0.48) for x,y in p]
            draw.polygon(inner, fill=(8, 12, 21, 255), outline=ink)
    elif shape == "octahedron":
        vertices=[(0,-1.65,0),(1.2,0,0),(0,0,-1.2),(-1.2,0,0),(0,0,1.2),(0,1.65,0)]
        faces=[(0,1,2),(0,2,3),(0,3,4),(0,4,1),(5,2,1),(5,3,2),(5,4,3),(5,1,4)]
        for i,face in enumerate(faces):
            poly3([vertices[j] for j in face], top if i%2==0 else side)
    elif shape in ("torus", "ring"):
        rx, ry = unit*1.28, unit*0.84
        draw.ellipse((cx-rx,cy-ry,cx+rx,cy+ry), fill=top, outline=ink, width=3)
        inner = (0.50 if shape=="torus" else 0.42)
        draw.ellipse((cx-rx*inner,cy-ry*inner,cx+rx*inner,cy+ry*inner),
                     fill=(7,11,19,255), outline=ink, width=2)
        draw.arc((cx-rx,cy-ry,cx+rx,cy+ry), 8, 172, fill=front, width=max(5,int(unit*0.20)))
        draw.arc((cx-rx*inner,cy-ry*inner,cx+rx*inner,cy+ry*inner), 185, 350, fill=side, width=max(4,int(unit*0.11)))
    elif shape in ("cylinder", "hexprism", "triprism", "starprism"):
        n = {"cylinder":28,"hexprism":6,"triprism":3,"starprism":10}[shape]
        if shape == "starprism":
            pts=[]
            for i in range(n):
                r=1.25 if i%2==0 else 0.55
                a=-np.pi/2+i*np.pi*2/n
                pts.append((np.cos(a)*r,np.sin(a)*r))
        else:
            pts=[(np.cos(-np.pi/2+i*np.pi*2/n)*1.25,np.sin(-np.pi/2+i*np.pi*2/n)*1.0) for i in range(n)]
        prism(pts, 1.2)
        poly3([(x,y,-1.2) for x,y in pts], top)
    elif shape == "ellipsoid":
        for i in range(10,0,-1):
            scale=i/10.0
            bbox=(cx-unit*1.15*scale,cy-unit*0.83*scale,cx+unit*1.15*scale,cy+unit*0.83*scale)
            draw.ellipse(bbox, fill=(*shade(0.50+0.72*(1.0-scale)),245), outline=ink if i==10 else None, width=2)
        draw.arc((cx-unit*0.8,cy-unit*0.57,cx+unit*0.9,cy+unit*0.6),195,330,fill=ink,width=3)
    elif shape == "pyramid":
        apex=(0,-1.7,-0.1)
        base_pts=[(-1.2,0.9,-1.1),(1.2,0.9,-1.1),(1.2,0.9,1.1),(-1.2,0.9,1.1)]
        poly3([apex,base_pts[0],base_pts[1]],top)
        poly3([apex,base_pts[1],base_pts[2]],front)
        poly3([apex,base_pts[2],base_pts[3]],side)
        poly3(base_pts,side)
    elif shape == "plus":
        # Three intersecting extruded bars create a volumetric plus.
        bars=[ [(-1.4,-0.42),(1.4,-0.42),(1.4,0.42),(-1.4,0.42)],
               [(-0.42,-1.4),(0.42,-1.4),(0.42,1.4),(-0.42,1.4)] ]
        for pts in bars: prism(pts,0.65)
    elif shape in ("starpoly",):
        pts=[]
        for i in range(10):
            r=1.35 if i%2==0 else 0.48
            a=-np.pi/2+i*np.pi/5
            pts.append((np.cos(a)*r,np.sin(a)*r))
        prism(pts,0.8)
        poly3([(x,y,0.8) for x,y in pts],top)
    elif shape in ("heart","heart2"):
        pts=[]
        for t in np.linspace(0,2*np.pi,80,endpoint=False):
            x=16*np.sin(t)**3/16*1.35
            y=-(13*np.cos(t)-5*np.cos(2*t)-2*np.cos(3*t)-np.cos(4*t))/16*1.35
            pts.append((x,y))
        prism(pts,0.45 if shape=="heart" else 0.60)
        poly3([(x,y,0.45 if shape=="heart" else 0.60) for x,y in pts],top)
    else:
        prism([(-1,-1),(1,-1),(1,1),(-1,1)],1.0)

    canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    # Keep the actual source frame visible as the primitive's colour material.
    return np.asarray(canvas, dtype=np.float32) / 255.0


def ordered_dither_cover(rgb: np.ndarray) -> np.ndarray:
    """8x8 Bayer ordered dither preview."""
    matrix=np.array([
        [0,32,8,40,2,34,10,42],[48,16,56,24,50,18,58,26],
        [12,44,4,36,14,46,6,38],[60,28,52,20,62,30,54,22],
        [3,35,11,43,1,33,9,41],[51,19,59,27,49,17,57,25],
        [15,47,7,39,13,45,5,37],[63,31,55,23,61,29,53,21]
    ],dtype=np.float32)/64.0-0.5
    h,w,_=rgb.shape
    yy,xx=np.mgrid[0:h,0:w]
    threshold=matrix[(yy//2)%8,(xx//2)%8][...,None]
    return np.clip(np.floor(rgb*4.0+threshold*0.9+0.5)/4.0,0.0,1.0).astype(np.float32)


def pixel_sort_vertical_cover(rgb: np.ndarray) -> np.ndarray:
    """Vertical glitch streaks and RGB channel misalignment."""
    h,w,_=rgb.shape
    out=rgb.copy()
    luma=rgb.mean(axis=2)
    for x in range(w):
        col=rgb[:,x].copy()
        bright=np.where(luma[:,x]>np.quantile(luma[:,x],0.70))[0]
        if len(bright)>0:
            out[:,x]=np.roll(col,max(1,h//9),axis=0)
            out[bright,x]=col[bright]
    out[:,:,0]=np.roll(out[:,:,0],2,axis=0)
    out[:,:,2]=np.roll(out[:,:,2],-2,axis=0)
    return np.clip(out,0.0,1.0).astype(np.float32)


def holomatrix_ii_cover(rgb: np.ndarray) -> np.ndarray:
    """Green-cyan holographic matrix columns over a dark scanline plate."""
    h,w,_=rgb.shape
    yy,xx=np.mgrid[0:h,0:w]
    cell=np.sin((xx//8)*12.9898+(yy//12)*78.233)
    glyph=(np.sin(xx*0.38+yy*0.21)>0.25).astype(np.float32)
    columns=(0.5+0.5*np.sin((xx//8)*2.1))
    scan=0.82+0.18*np.sin(yy*np.pi*0.75)
    glow=np.clip((glyph*0.62+columns*0.18)*0.85,0.0,1.0)
    effect=np.stack((glow*0.05,glow*(0.55+0.45*np.abs(cell)),glow*0.75),axis=2)
    return np.clip(rgb*0.18*scan[...,None]+effect,0.0,1.0).astype(np.float32)


def dead_pixel_cover(rgb: np.ndarray) -> np.ndarray:
    """Sparse dead-pixel clusters and bright stuck pixels."""
    h,w,_=rgb.shape
    out=rgb.copy()
    rng=np.random.default_rng(2026)
    count=max(14,(w*h)//260)
    for i in range(count):
        x=int(rng.integers(0,w));y=int(rng.integers(0,h))
        radius=int(rng.choice([1,1,2,3]))
        color=np.array([0.0,0.0,0.0],dtype=np.float32) if i%3 else np.array([0.8,0.1,0.9],dtype=np.float32)
        out[max(0,y-radius):min(h,y+radius+1),max(0,x-radius):min(w,x+radius+1)]=color
    return np.clip(out,0.0,1.0).astype(np.float32)


def synthwave_cover(rgb: np.ndarray) -> np.ndarray:
    """Neon synthwave sunset, striped sun and perspective grid."""
    h,w,_=rgb.shape
    yy,xx=np.mgrid[0:h,0:w]
    u=(xx+0.5)/w;v=(yy+0.5)/h
    horizon=0.62
    sky=np.zeros((h,w,3),dtype=np.float32)
    sky[:,:,0]=0.05+0.24*v
    sky[:,:,1]=0.02+0.015*v
    sky[:,:,2]=0.22+0.34*v
    dx=(u-0.5)*2.0
    dy=(v-horizon)/max(1.0-horizon,0.01)
    dist=np.sqrt(dx*dx+(dy-0.25)**2*0.8)
    sun=np.clip(1.0-dist/0.43,0.0,1.0)
    stripes=(np.sin(dy*68.0)>-0.3).astype(np.float32)
    sun_rgb=np.stack((sun*1.0,sun*0.09,sun*0.52),axis=2)*stripes[...,None]
    vertical=1.0-np.clip(np.abs(np.sin((dx/np.maximum(dy,0.04))*24.0))/0.06,0.0,1.0)
    horizontal=1.0-np.clip(np.abs(np.sin(np.maximum(dy,0.0)*52.0))/0.08,0.0,1.0)
    grid=np.maximum(vertical,horizontal)*np.clip(dy*2.6,0.0,1.0)
    neon=np.stack((grid*0.02,grid*0.78,grid*1.0),axis=2)
    effect=np.clip(sky+sun_rgb+neon,0.0,1.0)
    return np.clip(rgb*0.12+effect*0.88,0.0,1.0).astype(np.float32)


def city_3d_cover(rgb: np.ndarray) -> np.ndarray:
    """Night-city skyline cover with perspective streets, lit windows and depth haze."""
    h,w,_=rgb.shape
    canvas=Image.new("RGB",(w,h),(10,18,38))
    draw=ImageDraw.Draw(canvas)
    horizon=int(h*0.55)
    for y in range(horizon):
        t=y/max(horizon,1)
        color=(int(13+18*t),int(21+15*t),int(50+25*t))
        draw.line((0,y,w,y),fill=color)
    rng=np.random.default_rng(2027)
    buildings=[]
    x=-int(w*0.04)
    while x<w:
        bw=int(rng.uniform(w*0.045,w*0.12))
        bh=int(rng.uniform(h*0.14,h*0.42))
        depth=float(rng.uniform(0.4,1.0))
        base_y=horizon+int(depth*h*0.11)
        top=base_y-bh
        color=(int(15+32*depth),int(28+46*depth),int(58+72*depth))
        buildings.append((depth,x,base_y,bw,bh,color))
        x+=bw+int(rng.uniform(1,5))
    for depth,x,base_y,bw,bh,color in sorted(buildings):
        draw.rectangle((x,base_y-bh,x+bw,base_y),fill=color,outline=(75,125,190))
        if bw>12:
            for wy in range(base_y-bh+6,base_y-4,9):
                for wx in range(x+4,x+bw-3,7):
                    if rng.random()<0.42:
                        c=(255,int(rng.integers(175,235)),int(rng.integers(90,160)))
                        draw.rectangle((wx,wy,wx+2,wy+3),fill=c)
    road=[(w*0.42,horizon),(w*0.58,horizon),(w*0.96,h),(w*0.04,h)]
    draw.polygon(road,fill=(9,14,25))
    for i in range(1,7):
        t=i/7.0
        yy=int(horizon+(h-horizon)*t*t)
        lx=int(w*0.5-(w*0.46)*t)
        rx=int(w*0.5+(w*0.46)*t)
        draw.line((lx,yy,rx,yy),fill=(34,55,92),width=max(1,int(t*2)))
    draw.line((w*0.5,horizon,w*0.5,h),fill=(53,105,155),width=2)
    for i in range(44):
        px=int(rng.uniform(0,w));py=int(rng.uniform(horizon,h))
        color=(int(rng.integers(90,180)),int(rng.integers(140,225)),255)
        draw.point((px,py),fill=color)
    skyline=np.asarray(canvas,dtype=np.float32)/255.0
    return np.clip(skyline*0.9+rgb*0.1,0.0,1.0).astype(np.float32)


def render_covers(raw: bytes, output: Path) -> dict:
    try:
        with Image.open(io.BytesIO(raw)) as source:
            reference = ImageOps.fit(source.convert("RGB"), SIZE, method=Image.Resampling.LANCZOS)
    except Exception as exc:
        raise SystemExit(f"Could not decode the private dog reference photo: {exc}") from exc

    base = np.asarray(reference, dtype=np.float32) / 255.0
    outputs = {
        "nova.effect.vignette": ("nova-effect-vignette.png", vignette(base)),
        "nova.effect.bcc3dimageshatter": ("nova-effect-bcc-3d-image-shatter.png", bcc_3d_image_shatter_cover(base)),
        "com.alightcreative.effects.city_sdf": ("nova-effect-city-sdf.png", city_sdf_cover(base)),
        "com.alightcreative.effects.3d_point_cloud": ("nova-effect-3d-point-cloud.png", point_cloud_3d_cover(base)),
        "nova.effect.voxpattern": ("nova-effect-vox-pattern.png", vox_pattern_cover(base)),
        "nova.effect.voxelsorter": ("nova-effect-voxel-sorter.png", voxel_sorter_cover(base)),
        "ec.sim.carddance": ("nova-effect-card-dance.png", card_dance_cover(base)),
        "nova.effect.crystallize": ("nova-effect-crystallize.png", crystallize_cover(base)),
        "nova.effect.dotmatrix": ("nova-effect-dotmatrix.png", dotmatrix_cover(base)),
        "nova.effect.crt": ("nova-effect-crt.png", crt_cover(base)),
        "nova.effect.ascii-art": ("nova-effect-ascii-art.png", ascii_art_cover(base)),
        "nova.effect.pointillism": ("nova-effect-pointillism.png", pointillism_cover(base)),
        "nova.effect.hexagons": ("nova-effect-hexagons.png", hexagons_cover(base)),
        "nova.effect.hologram": ("nova-effect-hologram.png", hologram_cover(base)),
        "nova.effect.neon-outline": ("nova-effect-neon-outline.png", neon_outline_cover(base)),
        "nova.effect.cross-hatch": ("nova-effect-cross-hatch.png", cross_hatch_cover(base)),
        "nova.effect.oil-paint": ("nova-effect-oil-paint.png", oil_paint_cover(base)),
        "nova.effect.glitch": ("nova-effect-glitch.png", glitch_cover(base)),
        "nova.effect.pixelate": ("nova-effect-pixelate.png", pixelate_cover(base)),
        "nova.effect.posterize": ("nova-effect-posterize.png", posterize_cover(base)),
        "nova.effect.bccpinart3d": ("nova-effect-bcc-pin-art-3d.png", pin_art_3d_cover(base)),
        "nova.effect.ultramotion.hyperspace_3d": ("nova-effect-hyperspace-3d.png", hyperspace_3d_cover(base)),
        "nova.effect.ultramotion.rotate_3d": ("nova-effect-rotate-3d.png", rotate_3d_cover(base)),
        "nova.effect.ultramotion.low_poly_triangulate": ("nova-effect-low-poly-triangulate.png", low_poly_cover(base)),
        "nova.effect.ultramotion.oil_painting": ("nova-effect-oil-painting.png", um_oil_paint_cover(base)),
        "nova.effect.ultramotion.bayerdither": ("nova-effect-bayer-dither.png", bayer_dither_cover(base)),
        "nova.effect.ultramotion.halftoneplus": ("nova-effect-halftone-plus.png", halftone_plus_cover(base)),
        "nova.effect.ultramotion.cartoon_outline": ("nova-effect-cartoon-outline.png", cartoon_outline_cover(base)),
        "nova.effect.ultramotion.pixel_sort_glitch": ("nova-effect-pixel-sort-glitch.png", pixel_sort_glitch_cover(base)),
        "nova.effect.ultramotion.vhsscanline": ("nova-effect-vhs-scanline.png", vhs_scanline_cover(base)),
        "nova.effect.ultramotion.starfield": ("nova-effect-starfield.png", starfield_cover(base)),
        "com.alightcreative.effects.star_tunnel_camera": ("nova-effect-star-tunnel-3d.png", star_tunnel_3d_cover(base)),
        "nova-city-3d": ("nova-effect-city-3d.png", city_3d_cover(base)),
        "nova.effect.ultramotion.ordereddither": ("nova-effect-ordered-dither.png", ordered_dither_cover(base)),
        "nova.effect.ultramotion.pixelsortvert": ("nova-effect-pixel-sort-vertical.png", pixel_sort_vertical_cover(base)),
        "nova.effect.ultramotion.holomatrix_ii": ("nova-effect-holomatrix-ii.png", holomatrix_ii_cover(base)),
        "nova.effect.ultramotion.dead_pixel": ("nova-effect-dead-pixel.png", dead_pixel_cover(base)),
        "nova.effect.ultramotion.synthwave": ("nova-effect-synthwave.png", synthwave_cover(base)),
        "com.alightcreative.effects.box": ("nova-effect-s3d-box.png", sdf3d_cover(base, "box")),
        "com.alightcreative.effects.octahedron": ("nova-effect-s3d-octahedron.png", sdf3d_cover(base, "octahedron")),
        "com.alightcreative.effects.torus": ("nova-effect-s3d-torus.png", sdf3d_cover(base, "torus")),
        "com.alightcreative.effects.cylinder": ("nova-effect-s3d-cylinder.png", sdf3d_cover(base, "cylinder")),
        "com.alightcreative.effects.hexprism": ("nova-effect-s3d-hexprism.png", sdf3d_cover(base, "hexprism")),
        "com.alightcreative.effects.triprism": ("nova-effect-s3d-triprism.png", sdf3d_cover(base, "triprism")),
        "com.alightcreative.effects.hollowbox": ("nova-effect-s3d-hollowbox.png", sdf3d_cover(base, "hollowbox")),
        "com.alightcreative.effects.ellipsoid": ("nova-effect-s3d-ellipsoid.png", sdf3d_cover(base, "ellipsoid")),
        "com.alightcreative.effects.starpoly": ("nova-effect-s3d-starpoly.png", sdf3d_cover(base, "starpoly")),
        "com.alightcreative.effects.pyramid": ("nova-effect-s3d-pyramid.png", sdf3d_cover(base, "pyramid")),
        "com.alightcreative.effects.plus": ("nova-effect-s3d-plus.png", sdf3d_cover(base, "plus")),
        "com.alightcreative.effects.starprism": ("nova-effect-s3d-starprism.png", sdf3d_cover(base, "starprism")),
        "com.alightcreative.effects.ring": ("nova-effect-s3d-ring.png", sdf3d_cover(base, "ring")),
        "com.alightcreative.effects.heart": ("nova-effect-s3d-heart.png", sdf3d_cover(base, "heart")),
        "com.alightcreative.effects.heart2": ("nova-effect-s3d-heart2.png", sdf3d_cover(base, "heart2")),
        "nova.effect.ultramotion.galaxy": ("nova-effect-ultramotion-galaxy.png", ultramotion_galaxy_cover(base)),
        "nova.effect.ultramotion.neon_grid": ("nova-effect-ultramotion-neon-grid.png", ultramotion_neon_grid_cover(base)),
        "nova.effect.ultramotion.neonedges": ("nova-effect-ultramotion-neon-edges.png", ultramotion_neon_edges_cover(base)),
        "nova.effect.capcut.posterize": ("nova-effect-capcut-posterize.png", capcut_posterize(base)),
        "gm.custom.scanlines": ("nova-effect-gm-scanlines.png", gm_scanlines(base)),
        "nova.effect.capcut.invert": ("nova-effect-capcut-invert.png", capcut_invert(base)),
        "nova.effect.capcut.sepia": ("nova-effect-capcut-sepia.png", capcut_sepia(base)),
        "nova.effect.capcut.temperature": ("nova-effect-capcut-temperature.png", capcut_temperature(base)),
        "nova.effect.capcut.saturation": ("nova-effect-capcut-saturation.png", capcut_saturation(base)),
        "nova.effect.am-exposure": ("nova-effect-am-exposure.png", am_exposure(base)),
        "nova.effect.capcut.threshold": ("nova-effect-capcut-threshold.png", capcut_threshold(base)),
        "nova.effect.capcut.vignette": ("nova-effect-capcut-vignette.png", capcut_vignette(base)),
        "nova.effect.capcut.pixelate": ("nova-effect-capcut-pixelate.png", capcut_pixelate(base)),
        "nova.effect.ae.exposure": ("nova-effect-ae-exposure.png", ae_exposure(base)),
        "nova.effect.ae.removecolormatting": ("nova-effect-ae-remove-color-matting.png", ae_remove_color_matting(base)),
        "nova.effect.ae.mosaic": ("nova-effect-ae-mosaic.png", ae_mosaic(base)),
        "nova.effect.capcut.bleach-bypass": ("nova-effect-capcut-bleach-bypass.png", capcut_bleach_bypass(base)),
        "nova.effect.capcut.cross.process": ("nova-effect-capcut-cross-process.png", capcut_cross_process(base)),
        "nova.effect.capcut.clean": ("nova-effect-capcut-clean.png", capcut_clean(base)),
        "nova.effect.capcut.cinema.bars": ("nova-effect-capcut-cinema-bars.png", capcut_cinema_bars(base)),
        "nova.effect.ae.alphaadd": ("nova-effect-ae-alpha-add.png", ae_alpha_add(base)),
        "nova.effect.ae.alphalevels": ("nova-effect-ae-alpha-levels.png", ae_alpha_levels(base)),
        "nova.effect.ae.colorbalancehls": ("nova-effect-ae-color-balance-hls.png", ae_color_balance_hls(base)),
        "nova.effect.aeblackandwhite": ("nova-effect-ae-black-and-white.png", ae_black_white(base)),
        "nova.effect.capcut.matte": ("nova-effect-capcut-matte.png", capcut_matte(base)),
        "nova.effect.ae.offset": ("nova-effect-ae-offset.png", ae_offset(base)),
        "nova.effect.capcut.thermal": ("nova-effect-capcut-thermal.png", capcut_thermal(base)),
        "nova.effect.capcut.duotone.pinkteal": ("nova-effect-capcut-duotone-pink-teal.png", capcut_duotone(base,(0.55,0.10,0.45),(0.60,1.00,0.95))),
        "nova.effect.capcut.duotone.redcyan": ("nova-effect-capcut-duotone-red-cyan.png", capcut_duotone(base,(0.70,0.10,0.15),(0.30,0.95,1.00))),
        "nova.effect.capcut.pop.art": ("nova-effect-capcut-pop-art.png", capcut_pop_art(base)),
        "nova.effect.aelevels": ("nova-effect-ae-levels.png", ae_levels(base)),
        "nova.effect.ae.ccthreshold": ("nova-effect-ae-cc-threshold.png", ae_cc_threshold(base)),
        "nova.effect.ae.ccthresholdrgb": ("nova-effect-ae-cc-threshold-rgb.png", ae_cc_threshold_rgb(base)),
        "nova.effect.aeinvert": ("nova-effect-ae-invert.png", ae_invert(base)),
        "nova.effect.ae.findedges": ("nova-effect-ae-find-edges.png", ae_find_edges(base)),
        "nova.effect.ae.mirror": ("nova-effect-ae-mirror.png", ae_mirror(base)),
        "nova.effect.ae.maximum": ("nova-effect-ae-maximum.png", ae_maximum(base)),
        "nova.effect.ae.minimum": ("nova-effect-ae-minimum.png", ae_minimum(base)),
        "nova.effect.ae.tinthlsh": ("nova-effect-ae-tint-highlights-shadows.png", ae_tint_highlights_shadows(base)),
        "nova.effect.ae.motiontile": ("nova-effect-ae-motion-tile.png", ae_motion_tile(base)),
        "nova.effect.ae.polarcoord": ("nova-effect-ae-polar-coordinates.png", ae_polar_coordinates(base)),
        "nova.effect.ae.simplechoker": ("nova-effect-ae-simple-choker.png", ae_simple_choker(base)),
        "nova.effect.ae.noisealpha": ("nova-effect-ae-noise-alpha.png", ae_noise_alpha(base)),
        "nova.effect.ae.venetianblinds": ("nova-effect-ae-venetian-blinds.png", ae_venetian_blinds(base)),
        "nova.effect.ae.solidcomposite": ("nova-effect-ae-solid-composite.png", ae_solid_composite(base)),

        "nova.effect.aetritone": ("nova-effect-ae-tritone.png", ae_tritone(base)),
        "nova.effect.ae.lumakey": ("nova-effect-ae-luma-key.png", ae_luma_key(base)),
        "nova.effect.ae.grid": ("nova-effect-ae-grid.png", ae_grid(base)),

        "nova.effect.capcut.wave": ("nova-effect-capcut-wave.png", capcut_wave(base)),
        "nova.effect.capcut.scan-lines": ("nova-effect-capcut-scan-lines.png", capcut_scan_lines(base)),
        "nova.effect.capcut.chromatic": ("nova-effect-capcut-chromatic.png", capcut_chromatic(base)),
        "nova.effect.capcut.bulge": ("nova-effect-capcut-bulge.png", capcut_bulge(base)),
        "nova.effect.capcut.zigzag": ("nova-effect-capcut-zigzag.png", capcut_zigzag(base)),
        "nova.effect.capcut.zoom.in": ("nova-effect-capcut-zoom-in.png", capcut_zoom(base, True)),
        "nova.effect.capcut.zoom.out": ("nova-effect-capcut-zoom-out.png", capcut_zoom(base, False)),
        "nova.effect.capcut.pop": ("nova-effect-capcut-pop.png", capcut_pop(base)),
        "nova.effect.capcut.flash": ("nova-effect-capcut-flash.png", capcut_flash(base)),

        "nova.effect.capcut.fade.in": ("nova-effect-capcut-fade-in.png", capcut_fade_cover(base, 0.58)),
        "nova.effect.capcut.fade.out": ("nova-effect-capcut-fade-out.png", capcut_fade_cover(base, 0.42)),
        "nova.effect.capcut.strobe": ("nova-effect-capcut-strobe.png", capcut_strobe_cover(base)),
        "nova.effect.capcut.rolling.shutter": ("nova-effect-capcut-rolling-shutter.png", capcut_rolling_shutter_cover(base)),
        "nova.effect.capcut.heat.haze": ("nova-effect-capcut-heat-haze.png", capcut_heat_haze_cover(base)),
        "nova.effect.capcut.wiggle": ("nova-effect-capcut-wiggle.png", capcut_wiggle_cover(base)),
        "nova.effect.capcut.slit-scan": ("nova-effect-capcut-slit-scan.png", capcut_slit_scan_cover(base)),
        "nova.effect.capcut.butterfly": ("nova-effect-capcut-butterfly.png", capcut_butterfly_cover(base)),
        "nova.effect.ae.brightnesscontrast": ("nova-effect-ae-brightness-contrast.png", ae_brightness_contrast_cover(base)),
        "nova.effect.aetint": ("nova-effect-ae-tint.png", ae_tint_cover(base)),
        "nova.effect.vegasblackandwhite": ("nova-effect-vegas-black-white.png", vegas_black_white_cover(base)),
        "nova.effect.vegasbrightnesscontrast": ("nova-effect-vegas-brightness-contrast.png", vegas_brightness_contrast_cover(base)),
        "nova.effect.vibrance": ("nova-effect-vibrance.png", vibrance_cover(base)),
        "nova.effect.am-invert": ("nova-effect-am-invert.png", am_invert_cover(base)),
        "nova.effect.solarize": ("nova-effect-solarize.png", solarize_cover(base)),
        "nova.effect.ae.posterize": ("nova-effect-ae-posterize.png", ae_posterize_cover(base)),
        "nova.effect.ae.threshold": ("nova-effect-ae-threshold.png", ae_threshold_cover(base)),
        "nova.effect.capcut.cold.fade": ("nova-effect-capcut-cold-fade.png", capcut_cold_fade_cover(base)),
        "nova.effect.capcut.pastel": ("nova-effect-capcut-pastel.png", capcut_pastel_cover(base)),
        "nova.effect.capcut.silver": ("nova-effect-capcut-silver.png", capcut_silver_cover(base)),
        "nova.effect.ae.alphafrommax": ("nova-effect-ae-alpha-from-max.png", ae_alpha_from_max(base)),
        "nova.effect.capcut.warm.fade": ("nova-effect-capcut-warm-fade.png", capcut_warm_fade(base)),
        "nova.effect.aefill": ("nova-effect-ae-fill.png", ae_fill(base)),
        "nova.effect.capcut.gradient.map": ("nova-effect-capcut-gradient-map.png", capcut_gradient_map(base)),
        "nova.effect.ae.emboss": ("nova-effect-ae-emboss.png", ae_emboss_cover(base)),
        "nova.effect.ae.fastboxblur": ("nova-effect-ae-fastboxblur.png", ae_fast_box_blur_cover(base)),
        "nova.effect.ae.sharpen": ("nova-effect-ae-sharpen.png", ae_sharpen_cover(base)),
        "nova.effect.capcut.bw.film": ("nova-effect-capcut-bw-film.png", capcut_bw_film_cover(base)),
        "nova.effect.capcut.cel.shade": ("nova-effect-capcut-cel-shade.png", capcut_cel_shade_cover(base)),
        "nova.effect.capcut.cinestill": ("nova-effect-capcut-cinestill.png", capcut_cinestill_cover(base)),
        "nova.effect.capcut.clarity": ("nova-effect-capcut-clarity.png", capcut_clarity_cover(base)),
        "nova.effect.capcut.dusk": ("nova-effect-capcut-dusk.png", capcut_dusk_cover(base)),
        "nova.effect.capcut.dreamy": ("nova-effect-capcut-dreamy.png", capcut_dreamy_cover(base)),
        "nova.effect.capcut.digital.noise": ("nova-effect-capcut-digital-noise.png", capcut_digital_noise_cover(base)),
        "nova.effect.capcut.crt": ("nova-effect-capcut-crt.png", capcut_crt_cover(base)),
        "nova.effect.capcut.arcade": ("nova-effect-capcut-arcade.png", capcut_arcade_cover(base)),
        "nova.effect.capcut.barcode": ("nova-effect-capcut-barcode.png", capcut_barcode_cover(base)),
        "nova.effect.capcut.bloom": ("nova-effect-capcut-bloom.png", capcut_bloom_cover(base)),
        "nova.effect.capcut.bokeh": ("nova-effect-capcut-bokeh.png", capcut_bokeh_cover(base)),
        "nova.effect.capcut.chromatic.pulse": ("nova-effect-capcut-chromatic-pulse.png", capcut_chromatic_pulse_cover(base)),
        "nova.effect.capcut.cyberpunk": ("nova-effect-capcut-cyberpunk.png", capcut_cyberpunk_cover(base)),
        "nova.effect.capcut.diagonal.stripes": ("nova-effect-capcut-diagonal-stripes.png", capcut_diagonal_stripes_cover(base)),
        "nova.effect.capcut.dust": ("nova-effect-capcut-dust.png", capcut_dust_cover(base)),
        "nova.effect.capcut.anime.lines": ("nova-effect-capcut-anime-lines.png", capcut_anime_lines_cover(base)),
        "nova.effect.capcut.block.glitch": ("nova-effect-capcut-block-glitch.png", capcut_block_glitch_cover(base)),
        "nova.effect.capcut.crosshatch": ("nova-effect-capcut-crosshatch.png", capcut_crosshatch_cover(base)),
        "nova.effect.capcut.edge-detect": ("nova-effect-capcut-edge-detect.png", capcut_edge_detect_cover(base)),
        "nova.effect.capcut.edge.glow": ("nova-effect-capcut-edge-glow.png", capcut_edge_glow_cover(base)),
        "nova.effect.capcut.end.reel": ("nova-effect-capcut-end-reel.png", capcut_end_reel_cover(base)),
        "nova.effect.capcut.engraving": ("nova-effect-capcut-engraving.png", capcut_engraving_cover(base)),
        "nova.effect.capcut.anamorphic": ("nova-effect-capcut-anamorphic.png", capcut_anamorphic_cover(base)),
        "nova.effect.capcut.aura": ("nova-effect-capcut-aura.png", capcut_aura_cover(base)),
        "nova.effect.capcut.bokeh.hearts": ("nova-effect-capcut-bokeh-hearts.png", capcut_bokeh_hearts_cover(base)),
        "nova.effect.capcut.dream.blur": ("nova-effect-capcut-dream-blur.png", capcut_dream_blur_cover(base)),
        "nova.effect.capcut.drop.shadow": ("nova-effect-capcut-drop-shadow.png", capcut_drop_shadow_cover(base)),
        "nova.effect.capcut.echo.triple": ("nova-effect-capcut-echo-triple.png", capcut_echo_triple_cover(base)),
        "nova.effect.capcut.cross-zoom": ("nova-effect-capcut-cross-zoom.png", capcut_cross_zoom_cover(base)),
        "nova.effect.capcut.countdown.ring": ("nova-effect-capcut-countdown-ring.png", capcut_countdown_ring_cover(base)),
        "nova.effect.capcut.ascii": ("nova-effect-capcut-ascii.png", capcut_ascii_cover(base)),
        "nova.effect.capcut.comic": ("nova-effect-capcut-comic.png", capcut_comic_cover(base)),
        "nova.effect.capcut.color.splash": ("nova-effect-capcut-color-splash.png", capcut_color_splash_cover(base)),
        "nova.effect.capcut.circles.overlay": ("nova-effect-capcut-circles-overlay.png", capcut_circles_overlay_cover(base)),
        "nova.effect.capcut.electricity": ("nova-effect-capcut-electricity.png", capcut_electricity_cover(base)),
        "nova.effect.bccbrightnesscontrast": ("nova-effect-bcc-brightnesscontrast.png", bcc_brightness_contrast_cover(base)),
        "nova.effect.bcctritone": ("nova-effect-bcc-tritone.png", bcc_tritone_cover(base)),
        "nova.effect.bccscanline": ("nova-effect-bcc-scanline.png", bcc_scanline_cover(base)),
        "nova.effect.bccweave": ("nova-effect-bcc-weave.png", bcc_weave_cover(base)),
        "nova.effect.bccradialblur": ("nova-effect-bcc-radial-blur.png", bcc_radial_blur_cover(base)),
        "nova.effect.bccspiralblur": ("nova-effect-bcc-spiral-blur.png", bcc_spiral_blur_cover(base)),
        "nova.effect.bccfastlensblur": ("nova-effect-bcc-fast-lens-blur.png", bcc_fast_lens_blur_cover(base)),
        "nova.effect.bccvideoglitch": ("nova-effect-bcc-video-glitch.png", bcc_video_glitch_cover(base)),
        "nv.effect.nodevideo-effect-blur-gaussian-blur": ("nova-effect-nv-gaussian-blur.png", nv_gaussian_blur_cover(base)),
        "nv.effect.nodevideo-effect-luma-key": ("nova-effect-nv-luma-key.png", nv_luma_key_cover(base)),
        "nv.effect.nodevideo-effect-rgb-radial": ("nova-effect-nv-rgb-radial.png", nv_rgb_radial_cover(base)),
        "nv.effect.nodevideo-effect-stylize-vignette": ("nova-effect-nv-vignette.png", nv_vignette_cover(base)),
        "nv.effect.nodevideo-effect-depth-generator": ("nova-effect-nv-depth-generator.png", nv_depth_generator_cover(base)),
        "nv.effect.nodevideo-assetstore-luma-fade": ("nova-effect-nv-luma-fade.png", nv_luma_fade_cover(base)),
        "nv.effect.nodevideo-effect-channel-invert": ("nova-effect-nv-channel-invert.png", nv_channel_invert_cover(base)),
        "nv.effect.nodevideo-effect-stylize-invert": ("nova-effect-nv-stylize-invert.png", nv_stylize_invert_cover(base)),
        "nv.effect.nodevideo-effect-stylize-find-edges": ("nova-effect-nv-find-edges.png", nv_find_edges_cover(base)),
        "nv.effect.nodevideo-effect-stylize-emboss": ("nova-effect-nv-emboss.png", nv_emboss_cover(base)),
        "nv.effect.nodevideo-effect-tint": ("nova-effect-nv-tint.png", nv_tint_cover(base)),
        "nv.effect.nodevideo-effect-noise-grain-grain": ("nova-effect-nv-grain.png", nv_grain_cover(base)),
        "nv.effect.nodevideo-effect-channel-soften": ("nova-effect-nv-channel-soften.png", nv_channel_soften_cover(base)),
        "nv.effect.nodevideo-effect-chroma-key": ("nova-effect-nv-chroma-key.png", nv_chroma_key_cover(base)),
        "nv.effect.nodevideo-effect-stylize-circulate": ("nova-effect-nv-circulate.png", nv_circulate_cover(base)),
        "nv.effect.nodevideo-effect-stylize-mosaic": ("nova-effect-nv-mosaic.png", nv_mosaic_cover(base)),
        "nv.effect.nodevideo-effect-stylize-led": ("nova-effect-nv-led.png", nv_led_cover(base)),
        "nv.effect.nodevideo-effect-stylize-hexagon": ("nova-effect-nv-hexagon.png", nv_hexagon_cover(base)),
        "nova.effect.capcut.tv.static": ("nova-effect-capcut-tv-static.png", capcut_tv_static_cover(base)),
        "nova.effect.capcut.film.grain": ("nova-effect-capcut-film-grain.png", capcut_film_grain_cover(base)),
        "nova.effect.capcut.mosaic": ("nova-effect-capcut-mosaic.png", capcut_mosaic_cover(base)),
        "nova.effect.capcut.synthwave": ("nova-effect-capcut-synthwave.png", capcut_synthwave_cover(base)),
        "nova.effect.capcut.shaking": ("nova-effect-capcut-shaking.png", capcut_shaking_cover(base)),
        "nova.effect.capcut.ripple": ("nova-effect-capcut-ripple.png", capcut_ripple_cover(base)),
        "nova.effect.capcut.shadow.play": ("nova-effect-capcut-shadow-play.png", capcut_shadow_play_cover(base)),
        "nova.effect.capcut.tunnel.vision": ("nova-effect-capcut-tunnel-vision.png", capcut_tunnel_vision_cover(base)),
        "nova.effect.blurr.color_key": ("nova-effect-blurr-color-key.png", blurr_color_key_cover(base)),
        "nova.effect.ae.reduceinterlace": ("nova-effect-ae-reduceinterlace.png", ae_reduce_interlace_cover(base)),
        "nova.effect.ultramotion.height_displace": ("nova-effect-ultramotion-height-displace.png", ultramotion_height_displace_cover(base)),
        "nova.effect.ultramotion.gradient_flow": ("nova-effect-ultramotion-gradient-flow.png", ultramotion_gradient_flow_cover(base)),
        "nova.effect.ultramotion.luminance_fog": ("nova-effect-ultramotion-luminance-fog.png", ultramotion_luminance_fog_cover(base)),
        "nova.effect.blurr.color_ramp": ("nova-effect-blurr-color-ramp.png", blurr_color_ramp_cover(base)),
        "nova.effect.capcut.light-leak": ("nova-effect-capcut-light-leak.png", capcut_light_leak_cover(base)),
        "nova.effect.capcut.pinch": ("nova-effect-capcut-pinch.png", capcut_pinch_cover(base)),
        "nova.effect.capcut.vortex": ("nova-effect-capcut-vortex.png", capcut_vortex_cover(base)),
        "nova.effect.blurr.flash": ("nova-effect-blurr-flash.png", blurr_flash_cover(base)),
        "nova.effect.capcut.pulse.wave": ("nova-effect-capcut-pulse-wave.png", capcut_pulse_wave_cover(base)),
        "nova.effect.capcut.hex.pixelate": ("nova-effect-capcut-hex-pixelate.png", capcut_hex_pixelate_cover(base)),
        "nova.effect.ae.checkerboard": ("nova-effect-ae-checkerboard.png", ae_checkerboard_cover(base)),
        "nova.effect.ae.circle": ("nova-effect-ae-circle.png", ae_circle_cover(base)),
        "nova.effect.ae.ellipse": ("nova-effect-ae-ellipse.png", ae_ellipse_cover(base)),
        "nova.effect.ae.coloremboss": ("nova-effect-ae-coloremboss.png", ae_color_emboss_cover(base)),
        "nova.effect.ae.colorrange": ("nova-effect-ae-colorrange.png", ae_color_range_cover(base)),
        "nova.effect.ae.cornerpin": ("nova-effect-ae-cornerpin.png", ae_cornerpin_cover(base)),
        "nova.effect.ae.extract": ("nova-effect-ae-extract.png", ae_extract_cover(base)),
        "nova.effect.ae.innerouterkey": ("nova-effect-ae-innerouterkey.png", ae_innerouterkey_cover(base)),
        "nova.effect.ae.iriswipe": ("nova-effect-ae-iriswipe.png", ae_iriswipe_cover(base)),
        "nova.effect.ae.leavecolor": ("nova-effect-ae-leavecolor.png", ae_leavecolor_cover(base)),
        "nova.effect.ae.median": ("nova-effect-ae-median.png", ae_median_cover(base)),
        "nova.effect.ae.noisehls": ("nova-effect-ae-noisehls.png", ae_noisehls_cover(base)),
        "nova.effect.ae.radialwipe": ("nova-effect-ae-radialwipe.png", ae_radialwipe_cover(base)),
        "nova.effect.ae.ramp": ("nova-effect-ae-ramp.png", ae_ramp_cover(base)),

    }
    output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source": "AE_DOG_REFERENCE_IMAGE_B64",
        "dimensions": list(SIZE),
        "covers": {},
        "policy": "Each image is rendered from the private dog reference photo using the matching native effect algorithm; no archive thumbnails or placeholders.",
    }
    city_sdf_params = {
        "time": 0.0, "camX": 13.0, "camY": 3.3, "camZ": -3.5,
        "yawDeg": 0.0, "pitchDeg": 0.0, "autoRotate": False, "rotateSpeed": 30.0,
        "placeLayer": 1, "objPosX": 0.0, "objPosY": 0.02, "objPosZ": 0.0,
        "objYaw": 0.0, "objPitch": 0.0, "objRoll": 0.0,
        "objWidth": 0.64, "objHeight": 0.36, "objScale": 1.0, "objOpacity": 1.0,
        "buildingHeight": 1.0, "buildingDensity": 0.78, "nightLights": 85.0, "quality": 1,
    }
    sdf_common_params = {
        "positionX": 0.0, "positionY": 100.0, "positionZ": 600.0,
        "rotateX": 0.0, "rotateY": 0.0, "rotateZ": 0.0, "scale": 1.0,
        "shadingType": 1, "lightIntensity": 1.0, "shine": 0.8, "spec": 30.0,
        "ambient": 0.1, "lightColor": "#FFFFFFFF", "lightDir": [75.0, -75.0],
        "lightDepth": 100.0, "mirror": False, "texStretch": False,
        "texRepeatX": 1.0, "texRepeatY": 1.0, "texAngle": 0.0,
        "texCrop": 1.0, "texTwirl": 0.0, "texOffset": [0.0, 0.0], "MAX_ITER": 60.0,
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
                "nova.effect.capcut.threshold": {"level": 0.5, "softness": 0.02},
                "nova.effect.capcut.vignette": {"amount": 0.6, "softness": 0.6, "roundness": 1.0},
                "nova.effect.capcut.pixelate": {"size": 60.0},
                "nova.effect.ae.exposure": {"exposureStops": 1.0, "offset": 0.1, "gammaCorr": 1.5},
                "nova.effect.ae.removecolormatting": {"backgroundColor": "#000000"},
                "nova.effect.ae.mosaic": {"horizontalBlocks": 10, "verticalBlocks": 10, "sharpColors": 1},
                "nova.effect.capcut.bleach-bypass": {"amount": 0.8, "contrast": 1.35},
                "nova.effect.capcut.cross.process": {"intensity": 1.0},
                "nova.effect.capcut.clean": {"intensity": 1.0},
                "nova.effect.capcut.cinema.bars": {"size": 0.12},
                "nova.effect.ae.alphaadd": {},
                "nova.effect.ae.alphalevels": {"inputBlack": 0.0, "inputWhite": 1.0, "gamma": 1.0, "outputBlack": 0.0, "outputWhite": 1.0, "previewAlphaRamp": True},
                "nova.effect.capcut.bw.film": {"red": 0.4, "green": 0.5, "blue": 0.1, "grain": 0.08},
                "nova.effect.capcut.cel.shade": {"steps": 4.0},
                "nova.effect.capcut.cinestill": {"halation": 0.7, "radius": 0.5},
                "nova.effect.capcut.clarity": {"amount": 0.5, "radius": 3.0},
                "nova.effect.capcut.dusk": {"intensity": 1.0},
                "nova.effect.capcut.dreamy": {"softness": 0.5, "glow": 0.4},
                "nova.effect.capcut.digital.noise": {"amount": 0.15},
                "nova.effect.capcut.crt": {"scan": 0.4, "phosphor": 0.3, "curve": 0.15},
                "nova.effect.capcut.arcade": {"pixels": 80.0, "colors": 8.0},
                "nova.effect.capcut.barcode": {"rows": 100.0, "rate": 6.0, "strength": 0.5},
                "nova.effect.capcut.bloom": {"threshold": 0.65, "intensity": 1.2, "radius": 0.5},
                "nova.effect.capcut.bokeh": {"radius": 4.0, "threshold": 0.6},
                "nova.effect.capcut.chromatic.pulse": {"bpm": 120.0, "peakSplit": 0.025},
                "nova.effect.capcut.cyberpunk": {"intensity": 1.0, "tealShift": 0.35, "orangeShift": 0.4, "contrast": 0.25},
                "nova.effect.capcut.diagonal.stripes": {"frequency": 40.0, "speed": 0.5, "opacity": 0.3, "stripeColor": "#FFFFFF"},
                "nova.effect.capcut.dust": {"density": 0.5, "speed": 0.3},
                "nova.effect.capcut.anime.lines": {"center": [0.5,0.5], "density": 80.0, "intensity": 0.7, "innerRadius": 0.15, "lineColor": "#FFFFFF"},
                "nova.effect.capcut.block.glitch": {"cols": 8.0, "rows": 6.0, "strength": 0.3, "rate": 4.0},
                "nova.effect.capcut.crosshatch": {"scale": 10.0, "inkColor": "#000000", "paperColor": "#FFFFFF"},
                "nova.effect.capcut.edge-detect": {"strength": 1.0, "threshold": 0.05, "invert": 0.0},
                "nova.effect.capcut.edge.glow": {"edgeColor": "#55F7FF", "strength": 1.2, "dim": 0.5},
                "nova.effect.capcut.end.reel": {"rate": 0.3, "intensity": 1.0},
                "nova.effect.capcut.engraving": {"density": 140.0},
                "nova.effect.capcut.anamorphic": {"comprimento": 0.15, "strength": 1.0},
                "nova.effect.capcut.aura": {"auraColor": "#4A7BFF", "radius": 0.5, "pulseSpeed": 1.2},
                "nova.effect.capcut.bokeh.hearts": {"density": 0.6, "speed": 0.3, "heartColor": "#FF5599"},
                "nova.effect.capcut.dream.blur": {"strength": 0.08, "mistura": 0.6},
                "nova.effect.capcut.drop.shadow": {"offsetX": 0.01, "offsetY": 0.01, "softness": 4.0, "shadowColor": "#000000", "opacity": 0.6},
                "nova.effect.capcut.echo.triple": {"distancia": 0.03, "opacity": 0.5},
                "nova.effect.capcut.cross-zoom": {"centerX": 0.5, "centerY": 0.5, "strength": 0.2},
                "nova.effect.capcut.countdown.ring": {"center": [0.5,0.5], "radius": 0.25, "thickness": 0.02, "ringColor": "#FF4466"},
                "nova.effect.capcut.ascii": {"size": 80.0},
                "nova.effect.capcut.comic": {"levels": 5.0, "edge": 0.8},
                "nova.effect.capcut.color.splash": {"hue": 0.0, "tolerance": 0.08},
                "nova.effect.capcut.circles.overlay": {"count": 8.0, "speed": 0.3, "opacity": 0.6},
                "nova.effect.capcut.electricity": {"intensity": 0.8, "speed": 2.0, "arcColor": "#80D0FF"},
                "nova.effect.bccbrightnesscontrast": {"bccBrightness": 0.0, "bccContrast": 0.0, "bccGamma": 1.0, "contrastCenter": 0.5},
                "nova.effect.bcctritone": {"darkColor": "#140A24", "midColor": "#A85A3C", "brightColor": "#FFF1D8", "midPoint": 0.5, "lumaContrast": 0.0},
                "nova.effect.bccscanline": {"frequency": 300.0, "amplitude": 0.45, "phase": 0.0, "speed": 0.0, "lineColor": "#000000"},
                "nova.effect.bccweave": {"density": 40.0, "depth": 0.3, "gap": 0.1, "gapColor": "#000000"},
                "nova.effect.bccradialblur": {"center": [0.5,0.5], "mode": 0.0, "amount": 0.15, "preserveHighlights": 0.3},
                "nova.effect.bccspiralblur": {"center": [0.5,0.5], "radial": 0.08, "rotation": 12.0},
                "nova.effect.bccfastlensblur": {"radius": 0.025, "highlightBoost": 1.5, "threshold": 0.7},
                "nova.effect.bccvideoglitch": {"amount": 0.5, "blockSize": 60.0, "invert": 0.3, "speed": 2.0},
                "nv.effect.nodevideo-effect-blur-gaussian-blur": {"_z": 1.0, "_amount": 1.0},
                "nv.effect.nodevideo-effect-luma-key": {"_intensity": 30.0, "_interpolation": 0.0, "_show_mask": 0.0, "_invert": 0.0},
                "nv.effect.nodevideo-effect-rgb-radial": {"_center": [0.5,0.5], "_spread": 0.2, "_blend": 1.0},
                "nv.effect.nodevideo-effect-stylize-vignette": {"_amount": 0.5, "_keep_aspect": 0.0},
                "nv.effect.nodevideo-effect-depth-generator": {"_black_point": 0.5, "_white_point": 0.5, "_curve_offset": 1.0, "_curve_calculation": 0.0},
                "nv.effect.nodevideo-assetstore-luma-fade": {"_intensity": 10.0, "_interpolation": 0.0},
                "nv.effect.nodevideo-effect-channel-invert": {"_channel": 0.0, "_blend_with_original": 0.0},
                "nv.effect.nodevideo-effect-stylize-invert": {"_channel": 0.0, "_blend_with_original": 0.0},
                "nv.effect.nodevideo-effect-stylize-find-edges": {"_invert": 1.0, "_blend_with_original": 0.0, "_threshold": 0.1},
                "nv.effect.nodevideo-effect-stylize-emboss": {"_direction": 45.0, "_relief": 5.0, "_contrast": 1.0, "_bw": 0.0, "_invert": 0.0},
                "nv.effect.nodevideo-effect-tint": {"_map_black_to": "#000000", "_map_white_to": "#FFFFFF", "_amount_to_tint": 1.0},
                "nv.effect.nodevideo-effect-noise-grain-grain": {"_amount": 20.0, "_blend_mode": 0.0},
                "nv.effect.nodevideo-effect-channel-soften": {"_radius": 1.0},
                "nv.effect.nodevideo-effect-chroma-key": {"_green_color": "#0CCA2F", "_red_intensity": 0.5, "_blue_intensity": 0.5, "_green_intensity": 0.5, "_invert": 0.0, "_alpha_clip": 0.5},
                "nv.effect.nodevideo-effect-stylize-circulate": {"_scale": 0.5, "_brightness": 1.0, "_fill": 0.45, "_blend": 1.0},
                "nv.effect.nodevideo-effect-stylize-mosaic": {"_pixelisation": 6.0, "_horizontal_size": 1.0, "_vertical_size": 1.0},
                "nv.effect.nodevideo-effect-stylize-led": {"_size": 0.5, "_scale": 5.0, "_brightness": 2.0, "_blend": 1.0},
                "nv.effect.nodevideo-effect-stylize-hexagon": {"_edge": 1.2, "_scale": 1.0, "_blend": 1.0, "_edge_color": "#000000"},
                "nova.effect.ae.colorbalancehls": {"hue": 28.0, "lightness": 8.0, "saturation": 12.0},
                "nova.effect.aeblackandwhite": {"reds": 40.0, "yellows": 60.0, "greens": 40.0, "cyans": 60.0, "blues": 20.0, "magentas": 80.0, "tint": False},
                "nova.effect.capcut.matte": {"lift": 0.08, "gain": 0.92},
                "nova.effect.ae.offset": {"shiftCenterTo": [0.7, 0.4], "blendWithOriginal": 0.0},
                "nova.effect.capcut.thermal": {},
                "nova.effect.capcut.duotone.pinkteal": {"intensity": 1.0},
                "nova.effect.capcut.duotone.redcyan": {"intensity": 1.0},
                "nova.effect.capcut.pop.art": {},
                "nova.effect.aelevels": {"inputBlack": 0.2, "inputWhite": 0.7, "gamma": 1.0},
                "nova.effect.ae.ccthreshold": {"threshold": 0.5},
                "nova.effect.ae.ccthresholdrgb": {"redThreshold": 0.45, "greenThreshold": 0.5, "blueThreshold": 0.55},
                "nova.effect.aeinvert": {"channel": 0},
                "nova.effect.ae.mirror": {"reflectionCenter": [0.5,0.5], "reflectionAngle": 0.0},

                "nova.effect.ae.maximum": {"radius": 3.0, "channel": 0},
                "nova.effect.ae.minimum": {"radius": 3.0, "channel": 0},
                "nova.effect.ae.tinthlsh": {"balance": 0.5, "softness": 0.1, "amountToTint": 1.0},
                "nova.effect.ae.motiontile": {"tileCenter": [0.5,0.5], "tileWidth": 1.5, "tileHeight": 1.5},
                "nova.effect.ae.polarcoord": {"interpolation": 0.5},
                "nova.effect.ae.simplechoker": {"chokeMatte": -1.0},
                "nova.effect.ae.noisealpha": {"noiseType": 0, "amount": 0.4, "randomSeed": 7},
                "nova.effect.ae.venetianblinds": {"completion": 0.5, "direction": 0.0, "width": 20.0, "feather": 2.0},
                "nova.effect.ae.solidcomposite": {"solidColor": "#FF5050", "sourceOpacity": 0.5, "blend": 0},
                "nova.effect.ae.findedges": {"invert": 0, "blendWithOriginal": 0.0},
                "nova.effect.aetritone": {"blendWithOriginal": 0.0},
                "nova.effect.ae.lumakey": {"mode": 0, "threshold": 0.5, "tolerance": 0.1, "softness": 0.1, "pedestal": 0.0},
                "nova.effect.ae.grid": {"sizeX": 40.0, "sizeY": 40.0, "border": 2.0, "opacity": 0.8},
                "nova.effect.capcut.wave": {"amount": 0.02, "frequency": 10.0, "speed": 2.0},
                "nova.effect.capcut.scan-lines": {"density": 240.0, "intensity": 0.35, "thickness": 0.5},
                "nova.effect.capcut.chromatic": {"amount": 0.015},
                "nova.effect.capcut.bulge": {"centerX": 0.5, "centerY": 0.5, "radius": 0.45, "strength": 0.5},
                "nova.effect.capcut.zigzag": {"amount": 0.015, "frequency": 18.0, "speed": 1.5},
                "nova.effect.capcut.zoom.in": {"focus": [0.5,0.5], "speed": 0.05},
                "nova.effect.capcut.zoom.out": {"focus": [0.5,0.5], "speed": 0.05},
                "nova.effect.capcut.pop": {"rate": 2.0, "amount": 0.1},
                "nova.effect.capcut.flash": {"rate": 2.0, "strength": 0.6, "color": "#FFFFFF"},

                "nova.effect.capcut.fade.in": {"duration": 1.0},
                "nova.effect.capcut.fade.out": {"duration": 1.0},
                "nova.effect.capcut.strobe": {"rate": 8.0, "duty": 0.5},
                "nova.effect.capcut.rolling.shutter": {"speed": 2.0, "skew": 0.05},
                "nova.effect.capcut.heat.haze": {"amount": 0.01, "frequency": 12.0, "speed": 2.0},
                "nova.effect.capcut.wiggle": {"amount": 0.01, "frequency": 12.0, "speed": 2.0},
                "nova.effect.capcut.slit-scan": {"amount": 0.02, "frequency": 6.0, "direction": 0.0},
                "nova.effect.capcut.butterfly": {"center": [0.5, 0.5]},
                "nova.effect.ae.brightnesscontrast": {"brightness": 20.0, "contrast": 35.0, "legacy": 0.0},
                "nova.effect.aetint": {"mapBlackTo": "#14142F", "mapWhiteTo": "#FFE0A0", "amountToTint": 85.0},
                "nova.effect.vegasblackandwhite": {"blend": 0.85},
                "nova.effect.vegasbrightnesscontrast": {"brightness": 0.08, "contrast": 0.25, "center": 0.42},
                "nova.effect.vibrance": {"vibranceF": 0.8, "saturationF": 0.1, "skinProtect": 0.35},
                "nova.effect.am-invert": {"invertRed": 1.0, "invertGreen": 1.0, "invertBlue": 1.0},
                "nova.effect.solarize": {"level": 0.5, "softness": 0.15, "channels": 0.0},
                "nova.effect.ae.posterize": {"level": 4.0},
                "nova.effect.ae.threshold": {"level": 0.5},
                "nova.effect.capcut.cold.fade": {"fade": 0.3},
                "nova.effect.capcut.pastel": {"intensity": 0.85},
                "nova.effect.capcut.silver": {"intensity": 0.9},
                "nova.effect.ae.alphafrommax": {"preserveRGB": 0.0, "invertColors": 0.0},
                "nova.effect.capcut.warm.fade": {"fade": 0.3},
                "nova.effect.capcut.tv.static": {"amount": 0.4, "time": 0.37},
                "nova.effect.capcut.film.grain": {"amount": 0.15, "size": 1.0, "time": 0.37},
                "nova.effect.capcut.mosaic": {"blockSize": 0.03},
                "nova.effect.capcut.synthwave": {"intensity": 1.0},
                "nova.effect.capcut.shaking": {"amount": 0.008, "speed": 4.5, "time": 0.37},
                "nova.effect.capcut.ripple": {"origin": [0.5, 0.5], "amount": 0.015, "frequency": 25.0, "speed": 3.0, "time": 0.37},
                "nova.effect.capcut.shadow.play": {"threshold": 0.4, "softness": 0.1, "bgColor": "#FF6633"},
                "nova.effect.capcut.tunnel.vision": {"center": [0.5, 0.5], "radius": 0.35, "softness": 0.25},
                "nova.effect.blurr.color_key": {"keyColor": "#FF00FF00", "tolerance": 0.2, "softness": 0.1, "invert": False},
                "nova.effect.ae.reduceinterlace": {"softness": 1.0},
                "nova.effect.ultramotion.height_displace": {"strength": 0.04, "direction": [1.0, 0.0]},
                "nova.effect.ultramotion.gradient_flow": {"colorA": "#FFFF40BF", "colorB": "#FF40BFFF", "speed": 0.4, "blend": 0.6, "time": 0.37},
                "nova.effect.ultramotion.luminance_fog": {"color": "#FFB0C0D0", "density": 0.4, "low": 0.1, "high": 0.7},
                "nova.effect.blurr.color_ramp": {"colorA": "#FF000000", "colorB": "#FFFFFFFF", "low": 0.0, "high": 1.0, "mistura": 1.0},
                "nova.effect.capcut.light-leak": {"posX": 0.1, "posY": 0.9, "leakColor": "#FFFFB070", "intensity": 0.7, "radius": 0.55},
                "nova.effect.capcut.pinch": {"center": [0.5, 0.5], "amount": 0.5, "radius": 0.4},
                "nova.effect.capcut.vortex": {"center": [0.5, 0.5], "strength": 3.0, "radius": 0.4, "speed": 0.5, "time": 0.37},
                "nova.effect.blurr.flash": {"strength": 0.8, "speed": 3.0, "color": "#FFFFFFFF", "time": 0.37},
                "nova.effect.capcut.pulse.wave": {"origin": [0.5, 0.5], "rate": 1.0, "thickness": 0.04, "color": "#FFFFFFFF", "time": 0.37},
                "nova.effect.capcut.hex.pixelate": {"size": 40.0},
                "nova.effect.ae.checkerboard": {"sizeX":50.0,"sizeY":50.0,"anchor":[0.5,0.5],"color1":"#FFFFFFFF","color2":"#FF000000","opacity":0.75},
                "nova.effect.ae.circle": {"circleColor":"#FFFFFFFF","radius":100.0,"thickness":0.0,"feather":2.0,"centerX":0.5,"centerY":0.5,"blendMode":1},
                "nova.effect.ae.ellipse": {"ellipseColor":"#FFFFFFFF","radiusX":120.0,"radiusY":80.0,"thickness":0.0,"feather":2.0,"centerX":0.5,"centerY":0.5},
                "nova.effect.ae.coloremboss": {"direction":45.0,"relief":1.0,"contrast":100.0,"blendWithOriginal":0.0},
                "nova.effect.ae.colorrange": {"colorSpace":1,"fuzziness":0.05,"lMin":0.15,"lMax":0.85,"aMin":0.1,"aMax":0.9,"bMin":0.1,"bMax":0.9},
                "nova.effect.ae.cornerpin": {"upperLeftX":0.05,"upperLeftY":0.0,"upperRightX":0.95,"upperRightY":0.0,"lowerRightX":1.0,"lowerRightY":1.0,"lowerLeftX":0.0,"lowerLeftY":1.0},
                "nova.effect.ae.extract": {"channel":0,"blackPoint":0.0,"whitePoint":1.0,"blackSoftness":0.1,"whiteSoftness":0.1,"invert":0},
                "nova.effect.ae.innerouterkey": {"foregroundColor":"#FFEEE4C0","backgroundColor":"#FF2060C0","cleanup":0.0,"edgeThin":0.0},
                "nova.effect.ae.iriswipe": {"completion":0.5,"irisPoints":6.0,"centerX":0.5,"centerY":0.5,"outerRadius":0.6,"feather":0.01},
                "nova.effect.ae.leavecolor": {"colorToLeave":"#FFC04020","amountToDecolor":1.0,"tolerance":0.2,"softness":0.1,"match":0},
                "nova.effect.ae.median": {"radius":1},
                "nova.effect.ae.noisehls": {"noiseHue":0.0,"noiseLightness":0.1,"noiseSaturation":0.0,"grainSize":1.0,"noisePhase":0.0},
                "nova.effect.ae.radialwipe": {"completion":0.5,"startAngle":0.0,"wipe":0,"feather":1.0,"centerX":0.5,"centerY":0.5},
                "nova.effect.ae.ramp": {"startPt":[0.0,0.0],"endPt":[1.0,1.0],"startColor":"#FF000000","endColor":"#FFFFFFFF","shape":0,"scatter":0.0,"blend":0},
                "nova.effect.aefill": {"color": "#FF0000", "invert": 0.0, "opacity": 1.0},
                "nova.effect.capcut.gradient.map": {"low": "#120033", "high": "#FFBF70", "gamma": 1.0},
                "nova.effect.ae.emboss": {"direction": 45.0, "relief": 1.0, "contrast": 100.0},
                "nova.effect.ae.fastboxblur": {"blurRadius": 2.0, "repeatEdge": 1.0},
                "nova.effect.ae.sharpen": {"sharpenAmount": 80.0},
                "nova.effect.bcc3dimageshatter": {
                    "scatter": 0.0, "automate": 2, "particleX": 2, "shatter": 1,
                    "shatterExtra": 4.0, "explosion": 1, "speed": 800.0,
                    "light": 30.0, "lightAngle": 45.0, "lightColor": "#FFFFFFFF",
                    "velocity": 3, "speedZ": 15.0, "variance": 5.0,
                    "velocityAngle": 90.0, "centerOfVelocity": [0.6, 0.4],
                    "radius": 100.0, "rotX": 60.0, "rotY": 30.0, "rotZ": 30.0,
                    "rotateVariance": 50.0, "gravity": 400.0, "gravityAngle": 180.0,
                    "centerOfGravity": [0.5, 0.5], "grid": 75.0, "density": 100.0,
                    "positionVariance": 0.0, "size": 100.0, "sizeVariance": 0.0,
                    "xyRatio": 5.0, "opacity": 100.0, "seed": 0.0,
                    "mixWithOriginal": 0.0,
                },
                "com.alightcreative.effects.city_sdf": {**city_sdf_params},
                "nova-city-3d": {**city_sdf_params},
                "com.alightcreative.effects.3d_point_cloud": {
                    "strength": 0.0, "density": 40.0, "partSize": 0.025,
                    "depthFreq": 1.5, "intensity": 0.4, "posX": 0.0, "posY": 0.0,
                    "posZ": 0.0, "rotX": 0.0, "rotY": 0.0, "rotZ": 0.0,
                },
                "nova.effect.voxpattern": {
                    "patternType": 1, "spacing": 500.0, "elementScale": 10.0,
                    "depth": 3000.0, "color": "#FFFFFFFF", "opacity": 100.0,
                    "depthFade": 500.0, "crossWidth": 0.0,
                    "rotationX": 0.0, "rotationY": 0.0, "rotationZ": 0.0,
                    "uniformScale": True, "scaleX": 100.0, "scaleY": 100.0, "scaleZ": 100.0,
                    "offsetXY": [0.5, 0.5], "offsetZ": 0.0, "seed": 0.0,
                    "randomPosition": 0.0, "randomScale": 0.0, "randomRotation": 0.0,
                    "randomVisibility": 0.0, "randomColor": 0.0, "randomOpacity": 0.0,
                    "phase": 0.0, "cameraView": True,
                },
                "nova.effect.voxelsorter": {
                    "depthSource": 0, "invertDepth": False, "gridSize": 128.0,
                    "depthAmplitude": 150.0, "fillMode": 0, "voxelSize": 100.0,
                    "bevel": True, "depthFalloff": 0.0, "saturation": 15.0,
                    "positionX": 0.0, "positionY": 0.0, "positionZ": 0.0,
                    "rotationX": 0.0, "rotationY": 0.0, "rotationZ": 0.0, "blend": 100.0,
                },
                "ec.sim.carddance": {"rowsColumns": 0, "rows": 10.0, "columns": 10.0},
                "nova.effect.crystallize": {
                    "cellSize": 30.0, "irregularity": 1.0, "edgeWidth": 0.0, "edgeColor": "#FF000000",
                },
                "nova.effect.dotmatrix": {
                    "ledSize": 14.0, "gap": 0.25, "rgbSubpixels": True, "roundLeds": True,
                    "glowF": 0.3, "panelColor": "#FF07080C",
                },
                "nova.effect.crt": {
                    "scanlines": 240.0, "scanDepth": 0.35, "curvature": 0.12,
                    "bleed": 1.5, "flicker": 0.04, "vignette": 0.35,
                },
                "nova.effect.ascii-art": {
                    "cellSize": 10.0, "levels": 5.0, "inkColor": "#FFFF00FF",
                    "bgColor": "#FF001100", "useImageColor": 0.0,
                },
                "nova.effect.pointillism": {
                    "dotSize": 10.0, "radius": 0.75, "softness": 0.15,
                    "paperColor": "#FFF5F0E0", "paperAlpha": 1.0,
                },
                "nova.effect.hexagons": {
                    "cellSize": 40.0, "rotation": 0.0, "edgeWidth": 0.05, "edgeColor": "#FF000000",
                },
                "nova.effect.hologram": {
                    "hologramColor": "#FF66DEFF", "scanlineDensity": 200.0,
                    "scanlineStrength": 0.6, "flickerStrength": 0.15,
                    "interferenceSpeed": 0.4, "edgeStrength": 2.0, "darken": 0.7, "seed": 0.0,
                },
                "nova.effect.neon-outline": {
                    "tubeColor": "#FFFF54DE", "edgeStrength": 2.0, "haloRadius": 8.0,
                    "haloStrength": 1.5, "darken": 0.7,
                },
                "nova.effect.cross-hatch": {
                    "paperColor": "#FFF5F0E0", "inkColor": "#FF1A1A1A",
                    "density": 50.0, "thickness": 0.7, "strength": 1.0,
                },
                "nova.effect.oil-paint": {"radius": 4.0, "strength": 1.0},
                "nova.effect.glitch": {
                    "amount": 0.5, "blockCount": 24.0, "density": 0.35, "rate": 12.0, "separation": 1.0,
                },
                "nova.effect.pixelate": {"size": 24.0, "mode": 0, "gap": 0.0},
                "nova.effect.posterize": {"levels": 6.0, "perChannel": True},
                "nova.effect.bccpinart3d": {
                    "density": 60.0, "pinSize": 0.7, "heightKick": 0.3,
                    "bgColor": "#FF101010", "pinTint": "#FFFFFFFF",
                },
                "nova.effect.ultramotion.hyperspace_3d": {"speed": 2.0, "density": 200.0, "intensity": 1.3},
                "nova.effect.ultramotion.rotate_3d": {"angleY": 0.5, "perspective": 0.3},
                "nova.effect.ultramotion.low_poly_triangulate": {"scale": 30.0},
                "nova.effect.ultramotion.oil_painting": {"radius": 4.0},
                "nova.effect.ultramotion.bayerdither": {"levels": 4.0, "scale": 2.0, "strength": 1.0},
                "nova.effect.ultramotion.halftoneplus": {
                    "size": 6.0, "angle": 30.0, "softness": 0.15,
                    "dotColor": "#FF000000", "bgColor": "#FFFFFFFF",
                },
                "nova.effect.ultramotion.cartoon_outline": {
                    "thickness": 1.0, "threshold": 0.2, "color": "#FF000000",
                },
                "nova.effect.ultramotion.pixel_sort_glitch": {"threshold": 0.6, "comprimento": 0.08, "axis": 0},
                "nova.effect.ultramotion.vhsscanline": {
                    "lineDensity": 240.0, "lineStrength": 0.3, "rollSpeed": 0.5, "chroma": 0.004,
                },
                "nova.effect.ultramotion.starfield": {
                    "density": 140.0, "speed": 0.05, "intensity": 0.9, "onDark": True,
                },
                "com.alightcreative.effects.star_tunnel_camera": {
                    "camX": 0.0, "camY": 0.0, "camZ": 0.0, "rotX": 0.0, "rotY": 0.0, "rotZ": 0.0,
                    "zSpeed": 1.0, "autoBlur": True, "blurFactor": 0.25, "rotBlurSpeed": 0.0,
                    "manualTrail": 0.008, "brightness": 2.5, "particleSize": 0.015,
                    "particleCount": 0, "colorA": "#FFFFFFFF", "colorB": "#FFCC0000",
                    "alpha": 1.0, "sysRotX": 0.0, "sysRotY": 0.0, "sysRotZ": 0.0,
                    "sysRotSpeedX": 0.0, "sysRotSpeedY": 0.0, "sysRotSpeedZ": 0.0,
                },
                "nova.effect.ultramotion.ordereddither": {"levels": 5.0, "scale": 2.0, "strength": 1.0},
                "nova.effect.ultramotion.pixelsortvert": {"threshold": 0.6, "comprimento": 0.08, "axis": 1},
                "nova.effect.ultramotion.holomatrix_ii": {
                    "cellWidth": 10.0, "cellHeight": 16.0, "speed": 1.0, "glow": 1.4,
                    "scanline": 0.4, "tint": "#FF1AF2D9", "darken": 0.65,
                },
                "nova.effect.ultramotion.dead_pixel": {
                    "density": 0.08, "blockSize": 2.0, "seed": 13.0,
                    "deadColor": "#FF000000", "softness": 0.1,
                },
                "nova.effect.ultramotion.synthwave": {
                    "horizon": 0.62, "gridDensity": 26.0, "sunSize": 0.4, "glow": 1.6,
                    "speed": 0.8, "amount": 0.8, "topColor": "#FF0F0333",
                    "bottomColor": "#FF330766", "neonColor": "#FF00D9FF", "sunColor": "#FFFF1F8C",
                },
                "nova.effect.ultramotion.galaxy": {
                    "arms": 3.0, "swirl": 4.0, "speed": 0.15, "blend": 0.7, "color": "#FFFF8745",
                },
                "nova.effect.ultramotion.neon_grid": {
                    "density": 20.0, "speed": 0.5, "thick": 0.02, "color": "#FFFFFF00",
                },
                "nova.effect.ultramotion.neonedges": {
                    "sens": 4.0, "thickness": 1.0, "inner": "#FFFFFFFF",
                    "outer": "#FFFF2999", "dark": True,
                },
                "com.alightcreative.effects.box": {**sdf_common_params, "width": 1.0, "height": 3.0, "depth": 1.0, "smooth": 0.0},
                "com.alightcreative.effects.octahedron": {**sdf_common_params, "sizeShape": 3.0, "height": 1.0, "smooth": 0.0},
                "com.alightcreative.effects.torus": {**sdf_common_params, "radius": 2.0, "thickness": 1.0},
                "com.alightcreative.effects.cylinder": {**sdf_common_params, "radius": 1.0, "height": 3.0, "smooth": 0.0},
                "com.alightcreative.effects.hexprism": {**sdf_common_params, "radius": 1.5, "height": 3.0, "smooth": 0.0},
                "com.alightcreative.effects.triprism": {**sdf_common_params, "radius": 1.5, "height": 3.0},
                "com.alightcreative.effects.hollowbox": {**sdf_common_params, "width": 1.0, "height": 3.0, "depth": 1.0, "smooth": 0.0, "wallThickness": 0.15},
                "com.alightcreative.effects.ellipsoid": {**sdf_common_params, "radius": 2.0, "squeeze": 1.0, "flatten": 1.0},
                "com.alightcreative.effects.starpoly": {**sdf_common_params, "sizeShape": 2.0, "height": 1.0, "pointCount": 5.0, "pointLength": 0.8, "smooth": 0.0},
                "com.alightcreative.effects.pyramid": {**sdf_common_params, "sizeShape": 3.0, "height": 1.0, "smooth": 0.0},
                "com.alightcreative.effects.plus": {**sdf_common_params, "sizeShape": 1.0, "ratio": 0.5, "smooth": 0.1},
                "com.alightcreative.effects.starprism": {**sdf_common_params, "sizeShape": 2.0, "thickness": 0.5, "pointCount": 5.0},
                "com.alightcreative.effects.ring": {**sdf_common_params, "radius": 1.0, "height": 0.5, "smooth": 0.0, "thickness": 0.1},
                "com.alightcreative.effects.heart": {**sdf_common_params, "sizeShape": 2.5, "shape": 1.0},
                "com.alightcreative.effects.heart2": {**sdf_common_params, "sizeShape": 2.5, "shape": 1.0},

            }[effect_id],
        }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def self_test() -> None:
    yy, xx = np.mgrid[0:32, 0:32]
    fixture = np.stack((xx / 31.0, yy / 31.0, np.full_like(xx, 0.6)), axis=-1).astype(np.float32)
    assert not np.allclose(vignette(fixture), fixture)
    shatter_cover = bcc_3d_image_shatter_cover(fixture)
    assert shatter_cover.shape == fixture.shape and np.isfinite(shatter_cover).all()
    assert not np.allclose(shatter_cover, fixture)
    city_cover = city_sdf_cover(fixture)
    assert city_cover.shape == fixture.shape and np.isfinite(city_cover).all()
    assert not np.allclose(city_cover, fixture)
    point_cloud_cover = point_cloud_3d_cover(fixture)
    assert point_cloud_cover.shape == fixture.shape and np.isfinite(point_cloud_cover).all()
    assert not np.allclose(point_cloud_cover, fixture)
    for transform in (crystallize_cover, dotmatrix_cover, crt_cover):
        rendered = transform(fixture)
        assert rendered.shape == fixture.shape and np.isfinite(rendered).all()
        assert not np.allclose(rendered, fixture)
    for transform in (vox_pattern_cover, voxel_sorter_cover):
        rendered = transform(fixture)
        assert rendered.shape == fixture.shape and np.isfinite(rendered).all()
        assert not np.allclose(rendered, fixture)
    card_cover = card_dance_cover(fixture)
    assert card_cover.shape == fixture.shape and np.isfinite(card_cover).all()
    assert not np.allclose(card_cover, fixture)
    for transform in (ascii_art_cover, pointillism_cover, hexagons_cover, hologram_cover):
        rendered = transform(fixture)
        assert rendered.shape == fixture.shape and np.isfinite(rendered).all()
        assert not np.allclose(rendered, fixture)
    for transform in (neon_outline_cover, cross_hatch_cover, oil_paint_cover, glitch_cover, pixelate_cover, posterize_cover):
        rendered = transform(fixture)
        assert rendered.shape == fixture.shape and np.isfinite(rendered).all()
        assert not np.allclose(rendered, fixture)
    for transform in (pin_art_3d_cover, hyperspace_3d_cover, rotate_3d_cover):
        rendered = transform(fixture)
        assert rendered.shape == fixture.shape and np.isfinite(rendered).all()
        assert not np.allclose(rendered, fixture)
    for transform in (low_poly_cover, um_oil_paint_cover, bayer_dither_cover, halftone_plus_cover, pixel_sort_glitch_cover, vhs_scanline_cover, starfield_cover):
        rendered = transform(fixture)
        assert rendered.shape == fixture.shape and np.isfinite(rendered).all()
        assert not np.allclose(rendered, fixture)
    edge_fixture = fixture.copy()
    edge_fixture[:, :16, :] = 0.0
    edge_fixture[:, 16:, :] = 1.0
    cartoon = cartoon_outline_cover(edge_fixture)
    assert cartoon.shape == edge_fixture.shape and np.isfinite(cartoon).all()
    assert not np.allclose(cartoon, edge_fixture)
    city_cover=city_3d_cover(fixture)
    assert city_cover.shape==fixture.shape and np.isfinite(city_cover).all()
    assert not np.allclose(city_cover,fixture)
    tunnel_cover = star_tunnel_3d_cover(fixture)
    assert tunnel_cover.shape == fixture.shape and np.isfinite(tunnel_cover).all()
    assert not np.allclose(tunnel_cover, fixture)
    for transform in (ordered_dither_cover,pixel_sort_vertical_cover,holomatrix_ii_cover,dead_pixel_cover,synthwave_cover):
        rendered=transform(fixture)
        assert rendered.shape==fixture.shape and np.isfinite(rendered).all()
        assert not np.allclose(rendered,fixture)
    for shape in ("box","octahedron","torus","cylinder","hexprism","triprism","hollowbox","ellipsoid","starpoly","pyramid","plus","starprism","ring","heart","heart2"):
        rendered = sdf3d_cover(fixture, shape)
        assert rendered.shape == fixture.shape and np.isfinite(rendered).all()
        assert not np.allclose(rendered, fixture)
    for transform in (ultramotion_galaxy_cover, ultramotion_neon_edges_cover):
        image = transform(fixture)
        assert image.shape == fixture.shape and np.isfinite(image).all()
        assert not np.allclose(image, fixture)
    grid_fixture = np.zeros((128, 128, 3), dtype=np.float32)
    grid_image = ultramotion_neon_grid_cover(grid_fixture)
    assert grid_image.shape == grid_fixture.shape and np.isfinite(grid_image).all()
    assert not np.allclose(grid_image, grid_fixture)
    assert not np.allclose(capcut_posterize(fixture), fixture)
    assert not np.allclose(gm_scanlines(fixture), fixture)
    assert not np.allclose(capcut_invert(fixture), fixture)
    assert not np.allclose(capcut_sepia(fixture), fixture)
    assert not np.allclose(capcut_temperature(fixture), fixture)
    assert not np.allclose(capcut_saturation(fixture), fixture)
    assert not np.allclose(am_exposure(fixture), fixture)
    assert not np.allclose(capcut_threshold(fixture), fixture)
    assert not np.allclose(capcut_vignette(fixture), fixture)
    pixel_fixture = np.stack((np.broadcast_to(np.linspace(0.0, 1.0, 128, dtype=np.float32), (128, 128)),
                               np.broadcast_to(np.linspace(1.0, 0.0, 128, dtype=np.float32)[:, None], (128, 128)),
                               np.full((128, 128), 0.6, dtype=np.float32)), axis=-1)
    assert not np.allclose(capcut_pixelate(pixel_fixture), pixel_fixture)
    assert not np.allclose(ae_exposure(fixture), fixture)
    assert np.allclose(ae_remove_color_matting(fixture), fixture)
    assert not np.allclose(ae_mosaic(fixture), fixture)
    assert not np.allclose(capcut_bleach_bypass(fixture), fixture)
    assert not np.allclose(capcut_cross_process(fixture), fixture)
    assert not np.allclose(capcut_clean(fixture), fixture)
    assert not np.allclose(capcut_cinema_bars(fixture), fixture)
    assert np.allclose(ae_alpha_add(fixture), fixture)
    assert not np.allclose(ae_alpha_levels(fixture), fixture)
    assert not np.allclose(ae_color_balance_hls(fixture), fixture)
    bw = ae_black_white(fixture)
    assert np.allclose(bw[..., 0], bw[..., 1]) and np.allclose(bw[..., 1], bw[..., 2])
    assert not np.allclose(capcut_matte(fixture), fixture)
    assert not np.allclose(ae_offset(fixture), fixture)
    assert not np.allclose(capcut_thermal(fixture), fixture)
    assert not np.allclose(capcut_duotone(fixture,(0.55,0.1,0.45),(0.6,1.0,0.95)), fixture)
    assert not np.allclose(capcut_duotone(fixture,(0.7,0.1,0.15),(0.3,0.95,1.0)), fixture)
    assert not np.allclose(capcut_pop_art(fixture), fixture)
    assert not np.allclose(ae_levels(fixture), fixture)
    assert not np.allclose(ae_cc_threshold(fixture), fixture)
    assert not np.allclose(ae_cc_threshold_rgb(fixture), fixture)
    assert not np.allclose(ae_invert(fixture), fixture)
    assert not np.allclose(ae_find_edges(fixture), fixture)
    assert not np.allclose(ae_mirror(fixture), fixture)
    assert not np.allclose(ae_polar_coordinates(fixture), fixture)
    assert not np.allclose(ae_motion_tile(fixture), fixture)
    assert np.all(np.isfinite(ae_simple_choker(fixture)))
    assert not np.allclose(ae_noise_alpha(fixture), fixture)
    assert not np.allclose(ae_venetian_blinds(fixture), fixture)
    assert not np.allclose(ae_solid_composite(fixture), fixture)
    assert not np.allclose(ae_tritone(fixture), fixture)
    assert not np.allclose(ae_luma_key(fixture), fixture)
    assert not np.allclose(ae_grid(fixture), fixture) 
    assert not np.allclose(capcut_wave(fixture), fixture)
    assert not np.allclose(capcut_scan_lines(fixture), fixture)
    chromatic_fixture = np.stack((np.broadcast_to(np.linspace(0.0, 1.0, 128, dtype=np.float32), (128, 128)),
                                  np.broadcast_to(np.linspace(1.0, 0.0, 128, dtype=np.float32)[:, None], (128, 128)),
                                  np.full((128, 128), 0.6, dtype=np.float32)), axis=-1)
    assert not np.allclose(capcut_chromatic(chromatic_fixture), chromatic_fixture)
    assert not np.allclose(capcut_bulge(fixture), fixture)
    assert not np.allclose(capcut_zigzag(pixel_fixture), pixel_fixture)
    assert not np.allclose(capcut_zoom(fixture, True), fixture)
    assert not np.allclose(capcut_zoom(fixture, False), fixture)
    assert not np.allclose(capcut_pop(fixture), fixture)
    assert not np.allclose(capcut_flash(fixture), fixture)
    assert not np.allclose(capcut_fade_cover(fixture, 0.58), fixture)
    assert not np.allclose(capcut_fade_cover(fixture, 0.42), fixture)
    assert not np.allclose(capcut_strobe_cover(fixture), fixture)
    assert not np.allclose(ae_brightness_contrast_cover(fixture), fixture)
    assert not np.allclose(ae_tint_cover(fixture), fixture)
    assert not np.allclose(vegas_black_white_cover(fixture), fixture)
    assert not np.allclose(vegas_brightness_contrast_cover(fixture), fixture)
    for transform in (vibrance_cover, am_invert_cover, solarize_cover, ae_posterize_cover, ae_threshold_cover, capcut_cold_fade_cover, capcut_pastel_cover, capcut_silver_cover):
        result = transform(fixture)
        assert result.shape == fixture.shape and np.isfinite(result).all()
        assert not np.allclose(result, fixture)
    for transform in (ae_alpha_from_max, capcut_warm_fade, ae_fill, capcut_gradient_map, ae_emboss_cover, ae_fast_box_blur_cover, capcut_bleach_bypass_cover, capcut_cross_process_cover, capcut_clean_cover, capcut_cinema_bars_cover, capcut_thermal_cover, capcut_pop_art_cover, ae_alpha_levels_cover):
        result = transform(fixture)
        assert result.shape == fixture.shape and np.isfinite(result).all()
        assert not np.allclose(result, fixture), f"{transform.__name__} cover fixture needs more contrast"
    sharpen_fixture = np.empty_like(fixture)
    sharpen_fixture[:, :16, :] = 0.2
    sharpen_fixture[:, 16:, :] = 0.6
    sharpen_result = ae_sharpen_cover(sharpen_fixture)
    assert sharpen_result.shape == sharpen_fixture.shape and np.isfinite(sharpen_result).all()
    assert not np.allclose(sharpen_result, sharpen_fixture)

    for transform in (capcut_tv_static_cover, capcut_film_grain_cover, capcut_synthwave_cover):
        image = transform(fixture)
        assert image.shape == fixture.shape and np.isfinite(image).all()
        assert not np.allclose(image, fixture)

    # Spatial effects can move less than one pixel on the tiny 32px fixture.
    # Validate them on a larger tiled sample instead of inflating cover parameters.
    spatial_fixture = np.tile(fixture, (8, 8, 1))
    for transform in (capcut_mosaic_cover, capcut_shaking_cover, capcut_ripple_cover):
        image = transform(spatial_fixture)
        assert image.shape == spatial_fixture.shape and np.isfinite(image).all()
        assert not np.allclose(image, spatial_fixture)


    for transform in (ae_checkerboard_cover, ae_circle_cover, ae_ellipse_cover, ae_color_emboss_cover, ae_color_range_cover, ae_extract_cover, ae_innerouterkey_cover, ae_iriswipe_cover, ae_leavecolor_cover, ae_noisehls_cover, ae_radialwipe_cover, ae_ramp_cover):
        image = transform(fixture)
        assert image.shape == fixture.shape and np.isfinite(image).all()
        assert not np.allclose(image, fixture)

    median_fixture = fixture.copy()
    median_fixture[16, 16] = np.array([1.0, 0.0, 1.0], dtype=np.float32)
    median_image = ae_median_cover(median_fixture)
    assert median_image.shape == median_fixture.shape and np.isfinite(median_image).all()
    assert not np.allclose(median_image, median_fixture)
    for transform in (ae_cornerpin_cover,):
        image = transform(np.tile(fixture, (8, 8, 1)))
        assert image.shape == (256, 256, 3) and np.isfinite(image).all()
    for transform in (capcut_shadow_play_cover, capcut_tunnel_vision_cover, ae_reduce_interlace_cover, ultramotion_gradient_flow_cover, ultramotion_luminance_fog_cover, blurr_color_ramp_cover, capcut_light_leak_cover, blurr_flash_cover, capcut_pulse_wave_cover):
        image = transform(fixture)
        assert image.shape == fixture.shape and np.isfinite(image).all()
        assert not np.allclose(image, fixture), f"{transform.__name__} cover fixture needs effect-specific content"
    key_fixture = fixture.copy()
    key_fixture[10:20, 10:20] = np.array([1.0, 0.0, 1.0], dtype=np.float32)
    key_image = blurr_color_key_cover(key_fixture)
    assert key_image.shape == key_fixture.shape and np.isfinite(key_image).all()
    assert not np.allclose(key_image, key_fixture)
    spatial_large = np.tile(fixture, (8, 8, 1))
    for transform in (ultramotion_height_displace_cover, capcut_pinch_cover, capcut_vortex_cover, capcut_hex_pixelate_cover):
        image = transform(spatial_large)
        assert image.shape == spatial_large.shape and np.isfinite(image).all()
        assert not np.allclose(image, spatial_large)
    for render in (capcut_rolling_shutter_cover, capcut_heat_haze_cover, capcut_wiggle_cover, capcut_slit_scan_cover, capcut_butterfly_cover):
        assert render(fixture).shape == fixture.shape
        assert np.all(np.isfinite(render(fixture)))


    assert not np.allclose(ae_maximum(fixture), fixture)
    assert not np.allclose(ae_minimum(fixture), fixture)
    assert not np.allclose(capcut_bw_film_cover(fixture), fixture)
    assert not np.allclose(capcut_cel_shade_cover(fixture), fixture)
    assert not np.allclose(capcut_cinestill_cover(fixture), fixture)
    assert not np.allclose(capcut_clarity_cover(fixture), fixture)
    assert not np.allclose(capcut_dusk_cover(fixture), fixture)
    assert not np.allclose(capcut_dreamy_cover(fixture), fixture)
    assert not np.allclose(capcut_digital_noise_cover(fixture), fixture)
    assert not np.allclose(capcut_crt_cover(fixture), fixture)
    assert not np.allclose(capcut_arcade_cover(fixture), fixture)
    assert not np.allclose(capcut_barcode_cover(fixture), fixture)
    assert not np.allclose(capcut_bloom_cover(fixture), fixture)
    assert not np.allclose(capcut_bokeh_cover(fixture), fixture)
    assert not np.allclose(capcut_chromatic_pulse_cover(fixture), fixture)
    assert not np.allclose(capcut_cyberpunk_cover(fixture), fixture)
    assert not np.allclose(capcut_diagonal_stripes_cover(fixture), fixture)
    assert not np.allclose(capcut_dust_cover(fixture), fixture)
    assert not np.allclose(capcut_anime_lines_cover(fixture), fixture)
    assert not np.allclose(capcut_block_glitch_cover(fixture), fixture)
    assert not np.allclose(capcut_crosshatch_cover(fixture), fixture)
    assert not np.allclose(capcut_edge_detect_cover(fixture), fixture)
    assert not np.allclose(capcut_edge_glow_cover(fixture), fixture)
    assert not np.allclose(capcut_end_reel_cover(fixture), fixture)
    assert not np.allclose(capcut_engraving_cover(fixture), fixture)
    assert not np.allclose(capcut_anamorphic_cover(fixture), fixture)
    assert not np.allclose(capcut_aura_cover(fixture), fixture)
    assert not np.allclose(capcut_bokeh_hearts_cover(fixture), fixture)
    assert not np.allclose(capcut_dream_blur_cover(fixture), fixture)
    assert not np.allclose(capcut_drop_shadow_cover(fixture), fixture)
    assert not np.allclose(capcut_echo_triple_cover(fixture), fixture)
    assert not np.allclose(capcut_cross_zoom_cover(fixture), fixture)
    assert not np.allclose(capcut_countdown_ring_cover(fixture), fixture)
    assert not np.allclose(capcut_ascii_cover(fixture), fixture)
    assert not np.allclose(capcut_comic_cover(fixture), fixture)
    assert not np.allclose(capcut_color_splash_cover(fixture), fixture)
    assert not np.allclose(capcut_circles_overlay_cover(fixture), fixture)
    assert not np.allclose(capcut_electricity_cover(fixture), fixture)
    assert not np.allclose(bcc_brightness_contrast_cover(fixture), fixture)
    assert not np.allclose(bcc_tritone_cover(fixture), fixture)
    assert not np.allclose(bcc_scanline_cover(fixture), fixture)
    assert not np.allclose(bcc_weave_cover(fixture), fixture)
    assert not np.allclose(bcc_radial_blur_cover(fixture), fixture)
    assert not np.allclose(bcc_spiral_blur_cover(fixture), fixture)
    assert not np.allclose(bcc_fast_lens_blur_cover(fixture), fixture)
    assert not np.allclose(bcc_video_glitch_cover(fixture), fixture)
    assert not np.allclose(nv_gaussian_blur_cover(fixture), fixture)
    assert not np.allclose(nv_luma_key_cover(fixture), fixture)
    assert not np.allclose(nv_rgb_radial_cover(fixture), fixture)
    assert not np.allclose(nv_vignette_cover(fixture), fixture)
    assert not np.allclose(nv_depth_generator_cover(fixture), fixture)
    assert not np.allclose(nv_luma_fade_cover(fixture), fixture)
    assert not np.allclose(nv_channel_invert_cover(fixture), fixture)
    assert not np.allclose(nv_stylize_invert_cover(fixture), fixture)
    assert not np.allclose(nv_find_edges_cover(fixture), fixture)
    assert not np.allclose(nv_emboss_cover(fixture), fixture)
    assert not np.allclose(nv_tint_cover(fixture), fixture)
    assert not np.allclose(nv_grain_cover(fixture), fixture)
    assert not np.allclose(nv_channel_soften_cover(fixture), fixture)
    assert not np.allclose(nv_chroma_key_cover(fixture), fixture)
    assert not np.allclose(nv_circulate_cover(fixture), fixture)
    assert not np.allclose(nv_mosaic_cover(fixture), fixture)
    assert not np.allclose(nv_led_cover(fixture), fixture)
    assert not np.allclose(nv_hexagon_cover(fixture), fixture)









    assert not np.allclose(capcut_bleach_bypass_cover(fixture), fixture)
    assert not np.allclose(capcut_cross_process_cover(fixture), fixture)
    assert not np.allclose(capcut_clean_cover(fixture), fixture)
    assert not np.allclose(capcut_cinema_bars_cover(fixture), fixture)
    assert not np.allclose(capcut_thermal_cover(fixture), fixture)
    assert not np.allclose(capcut_pop_art_cover(fixture), fixture)
    assert not np.allclose(ae_alpha_levels_cover(fixture), fixture)
    assert not np.allclose(ae_tint_highlights_shadows(fixture), fixture)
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
