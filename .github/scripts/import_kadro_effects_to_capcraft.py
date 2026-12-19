#!/usr/bin/env python3
"""Port the same licensed Kadro effect catalogue to CapCraft's native WGSL packages."""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path

KADRO_COMMIT = "4074a1e84d81f3b0c1b0b8d97376ad12bdcac31a"
PACKS = {
"fx.pixelate": ("像素化", "扭曲", "将画面重采样为可调大小的像素单元。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let cell = vec2<f32>(max(1.0, params.size)) / frame.size;
    let q = (floor(uv / cell) + vec2<f32>(0.5)) * cell;
    return sample(clamp(q, vec2<f32>(0.0), vec2<f32>(1.0)));
}
"""),
"fx.rgbSplit": ("RGB色散", "扭曲", "沿指定方向分离红蓝通道，形成彩色边缘色散。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let a = params.angle * 0.017453292519943295;
    let off = vec2<f32>(cos(a), sin(a)) * params.amount / frame.size;
    let c = sample(uv);
    return vec4<f32>(sample(clamp(uv + off, vec2<f32>(0.0), vec2<f32>(1.0))).r, c.g,
                     sample(clamp(uv - off, vec2<f32>(0.0), vec2<f32>(1.0))).b, c.a);
}
"""),
"fx.glitch": ("数字故障", "扭曲", "动画化水平切片错位、通道分离和色块故障。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let k = params.amount;
    let tick = floor(frame.time * params.speed);
    let band = floor(uv.y * 26.0);
    let r = hash(vec2<f32>(band, tick), 11.0);
    var shift = 0.0;
    if (r > 1.0 - k * 0.6) { shift = (hash(vec2<f32>(tick, band + 7.0), 13.0) - 0.5) * 0.18 * k; }
    let q = vec2<f32>(fract(uv.x + shift), uv.y);
    let split = k * 0.015 * (hash(vec2<f32>(tick, 3.0), 17.0) - 0.5);
    var c = sample(clamp(q, vec2<f32>(0.0), vec2<f32>(1.0)));
    c.r = sample(clamp(q + vec2<f32>(split, 0.0), vec2<f32>(0.0), vec2<f32>(1.0))).r;
    c.b = sample(clamp(q - vec2<f32>(split, 0.0), vec2<f32>(0.0), vec2<f32>(1.0))).b;
    let block = step(1.0 - k * 0.12, hash(floor(uv * vec2<f32>(18.0, 10.0)) + vec2<f32>(tick), 19.0));
    return vec4<f32>(mix(c.rgb, c.gbr, block), c.a);
}
"""),
"fx.grain": ("胶片颗粒", "风格化", "叠加随时间变化的细腻胶片颗粒。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let p = floor(uv * frame.size / max(params.size, 1.0)) + vec2<f32>(fract(frame.time * 13.7));
    let n = hash(p, 31.0) - 0.5;
    var c = sample(uv);
    c = vec4<f32>(clamp(c.rgb + n * params.amount * 0.5, vec3<f32>(0.0), vec3<f32>(1.0)), c.a);
    return c;
}
"""),
"fx.oldFilm": ("老电影", "风格化", "组合暖色调、画面抖动、颗粒、划痕和暗角，模拟旧胶片。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let t = frame.time;
    let jitter = (hash(vec2<f32>(floor(t * 12.0), 1.0), 3.0) - 0.5) * 0.004 * params.amount;
    var c = sample(uv + vec2<f32>(0.0, jitter));
    let l = dot(c.rgb, vec3<f32>(0.299, 0.587, 0.114));
    c = vec4<f32>(mix(c.rgb, l * vec3<f32>(1.07, 0.88, 0.68), 0.8 * params.amount), c.a);
    c = vec4<f32>(c.rgb + (hash(uv * frame.size + vec2<f32>(fract(t)), 5.0) - 0.5) * 0.18 * params.amount, c.a);
    c = vec4<f32>(c.rgb * (1.0 + (hash(vec2<f32>(floor(t * 24.0), 9.0), 7.0) - 0.5) * 0.12 * params.amount), c.a);
    let sx = hash(vec2<f32>(floor(t * 8.0), 4.0), 11.0);
    let scratch = (1.0 - smoothstep(0.0, 0.0015, abs(uv.x - sx))) * step(0.6, hash(vec2<f32>(floor(t * 8.0), 5.0), 13.0));
    c = vec4<f32>(mix(c.rgb, vec3<f32>(0.95), scratch * params.amount * 0.7), c.a);
    let vignette = 1.0 - params.amount * 0.6 * smoothstep(0.45, 1.0, length(uv - vec2<f32>(0.5)) * 1.3);
    return vec4<f32>(c.rgb * vignette, c.a);
}
"""),
"fx.vhs": ("VHS磁带", "风格化", "模拟磁带扫描线、色彩偏移、噪声和画面撕裂。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let t = frame.time;
    let line = floor(uv.y * frame.size.y);
    let jitter = (hash(vec2<f32>(line, floor(t * 30.0)), 1.0) - 0.5) * 0.004 * params.amount;
    let tear = step(0.985, hash(vec2<f32>(floor(t * 5.0), 1.0), 2.0)) *
        (1.0 - smoothstep(0.0, 0.02, abs(uv.y - fract(t * 0.7)))) * 0.03;
    let q = vec2<f32>(uv.x + jitter + tear * params.amount, uv.y);
    var c = sample(clamp(q, vec2<f32>(0.0), vec2<f32>(1.0)));
    c.r = sample(clamp(q + vec2<f32>(0.003 * params.amount, 0.0), vec2<f32>(0.0), vec2<f32>(1.0))).r;
    c.b = sample(clamp(q - vec2<f32>(0.003 * params.amount, 0.0), vec2<f32>(0.0), vec2<f32>(1.0))).b;
    let scan = 1.0 - params.amount * 0.18 * (0.5 + 0.5 * sin(uv.y * frame.size.y * 3.14159265));
    c = vec4<f32>(c.rgb * scan, c.a);
    c = vec4<f32>(c.rgb + (hash(uv * frame.size + vec2<f32>(t), 17.0) - 0.5) * 0.1 * params.amount, c.a);
    let lum = dot(c.rgb, vec3<f32>(0.299, 0.587, 0.114));
    return vec4<f32>(mix(c.rgb, vec3<f32>(lum), 0.25 * params.amount), c.a);
}
"""),
"fx.glow": ("辉光", "光效", "提取高光并向周围扩散，形成柔和辉光。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    var c = sample(uv);
    var acc = vec3<f32>(0.0);
    for (var i = 0; i < 32; i = i + 1) {
        let fi = f32(i);
        let r = sqrt((fi + 0.5) / 32.0) * params.radius;
        let a = fi * 2.39996;
        let s = sample(clamp(uv + vec2<f32>(cos(a), sin(a)) * r / frame.size, vec2<f32>(0.0), vec2<f32>(1.0)));
        acc += max(s.rgb - vec3<f32>(params.threshold), vec3<f32>(0.0)) / max(0.001, 1.0 - params.threshold);
    }
    c = vec4<f32>(c.rgb + acc / 32.0 * params.amount, c.a);
    return c;
}
"""),
"fx.mirror": ("镜像", "扭曲", "沿水平、垂直或中心轴镜像画面。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    var q = uv;
    let m = i32(params.mode + 0.5);
    if (m == 0) { q.x = select(1.0 - q.x, q.x, q.x < 0.5); }
    else if (m == 1) { q.x = select(1.0 - q.x, q.x, q.x > 0.5); }
    else if (m == 2) { q.y = select(1.0 - q.y, q.y, q.y > 0.5); }
    else { q = vec2<f32>(0.5) - abs(q - vec2<f32>(0.5)); }
    return sample(clamp(q, vec2<f32>(0.0), vec2<f32>(1.0)));
}
"""),
"fx.kaleidoscope": ("万花筒", "扭曲", "将画面围绕中心分段重复并旋转。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let aspect = frame.size.x / frame.size.y;
    let p = (uv - vec2<f32>(0.5)) * vec2<f32>(aspect, 1.0);
    let r = length(p);
    let seg = 6.28318530718 / max(2.0, floor(params.segments));
    let raw = atan2(p.y, p.x) + params.rotate * 0.017453292519943295;
    let a0 = raw - seg * floor(raw / seg);
    let a = abs(a0 - seg * 0.5);
    let q = vec2<f32>(cos(a), sin(a)) * r / vec2<f32>(aspect, 1.0) + vec2<f32>(0.5);
    return sample(clamp(q, vec2<f32>(0.0), vec2<f32>(1.0)));
}
"""),
"fx.fisheye": ("鱼眼", "扭曲", "对画面施加可调鱼眼镜头畸变。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    var q = uv * 2.0 - vec2<f32>(1.0);
    q *= 1.0 + params.amount * (dot(q, q) - 1.0) * 0.5;
    let r = q * 0.5 + vec2<f32>(0.5);
    if (any(r < vec2<f32>(0.0)) || any(r > vec2<f32>(1.0))) { return vec4<f32>(0.0, 0.0, 0.0, 0.0); }
    return sample(r);
}
"""),
"fx.swirl": ("漩涡", "扭曲", "围绕中心将画面扭转为漩涡。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let aspect = frame.size.x / frame.size.y;
    var q = (uv - vec2<f32>(0.5)) * vec2<f32>(aspect, 1.0);
    let r = length(q);
    if (r < params.radius) {
        let k = (params.radius - r) / params.radius;
        let a = params.angle * 0.017453292519943295 * k * k;
        q = vec2<f32>(q.x * cos(a) - q.y * sin(a), q.x * sin(a) + q.y * cos(a));
    }
    return sample(clamp(q / vec2<f32>(aspect, 1.0) + vec2<f32>(0.5), vec2<f32>(0.0), vec2<f32>(1.0)));
}
"""),
"fx.wave": ("波浪扭曲", "扭曲", "按时间和频率对画面施加波浪位移。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let dx = sin(uv.y * params.frequency * 6.28318530718 + frame.time * params.speed) * params.amplitude / frame.size.x;
    return sample(clamp(uv + vec2<f32>(dx, 0.0), vec2<f32>(0.0), vec2<f32>(1.0)));
}
"""),
"fx.shake": ("镜头抖动", "运动", "按时间产生可重复的镜头抖动位移。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let t = frame.time * params.speed;
    let k = floor(t);
    let a = vec2<f32>(hash(vec2<f32>(k, 1.0), 1.0), hash(vec2<f32>(k, 2.0), 2.0)) - vec2<f32>(0.5);
    let b = vec2<f32>(hash(vec2<f32>(k + 1.0, 1.0), 1.0), hash(vec2<f32>(k + 1.0, 2.0), 2.0)) - vec2<f32>(0.5);
    let off = mix(a, b, smoothstep(0.0, 1.0, fract(t))) * 2.0 * params.amplitude / frame.size;
    let zoom = 1.0 - 2.0 * params.amplitude / min(frame.size.x, frame.size.y);
    return sample(clamp((uv - vec2<f32>(0.5)) * zoom + vec2<f32>(0.5) + off, vec2<f32>(0.0), vec2<f32>(1.0)));
}
"""),
"fx.zoomBlur": ("径向缩放模糊", "模糊", "围绕指定中心沿径向叠加多次采样，形成缩放模糊。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let center = vec2<f32>(params.cx, params.cy);
    var acc = vec4<f32>(0.0);
    for (var i = 0; i < 24; i = i + 1) {
        let t = f32(i) / 23.0;
        acc += sample(clamp(center + (uv - center) * (1.0 - params.amount * 0.25 * t), vec2<f32>(0.0), vec2<f32>(1.0)));
    }
    return acc / 24.0;
}
"""),
"fx.posterize": ("色调分离", "色彩", "减少颜色层级，形成色调分离效果。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let n = max(2.0, floor(params.levels));
    return vec4<f32>(min(floor(c.rgb * n) / (n - 1.0), vec3<f32>(1.0)), c.a);
}
"""),
"fx.sketch": ("素描", "绘制", "通过亮度边缘检测生成素描线条。", """
fn lumaSketch(c: vec3<f32>) -> f32 { return dot(c, vec3<f32>(0.299, 0.587, 0.114)); }
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px = vec2<f32>(1.0) / frame.size;
    let tl = lumaSketch(sample(uv + px * vec2<f32>(-1.0, 1.0)).rgb);
    let t = lumaSketch(sample(uv + px * vec2<f32>(0.0, 1.0)).rgb);
    let tr = lumaSketch(sample(uv + px * vec2<f32>(1.0, 1.0)).rgb);
    let l = lumaSketch(sample(uv - px * vec2<f32>(1.0, 0.0)).rgb);
    let r = lumaSketch(sample(uv + px * vec2<f32>(1.0, 0.0)).rgb);
    let bl = lumaSketch(sample(uv + px * vec2<f32>(-1.0, -1.0)).rgb);
    let b = lumaSketch(sample(uv - px * vec2<f32>(0.0, 1.0)).rgb);
    let br = lumaSketch(sample(uv + px * vec2<f32>(1.0, -1.0)).rgb);
    let gx = -tl - 2.0 * l - bl + tr + 2.0 * r + br;
    let gy = -bl - 2.0 * b - br + tl + 2.0 * t + tr;
    let e = clamp(length(vec2<f32>(gx, gy)) * params.strength, 0.0, 1.0);
    let c = sample(uv);
    return vec4<f32>(mix(c.rgb, vec3<f32>(1.0 - e), params.amount), c.a);
}
"""),
"fx.halftone": ("半调网点", "绘制", "将画面转换为可调角度和尺寸的半调网点。", """
fn lumaHalf(c: vec3<f32>) -> f32 { return dot(c, vec3<f32>(0.299, 0.587, 0.114)); }
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let a = params.angle * 0.017453292519943295;
    let cs = cos(a); let sn = sin(a);
    let pixel = uv * frame.size;
    let q = vec2<f32>(cs * pixel.x - sn * pixel.y, sn * pixel.x + cs * pixel.y) / params.size;
    let cell = floor(q);
    let rotated = (cell + vec2<f32>(0.5)) * params.size;
    let centrePx = vec2<f32>(cs * rotated.x + sn * rotated.y, -sn * rotated.x + cs * rotated.y);
    let centre = centrePx / frame.size;
    let c = sample(clamp(centre, vec2<f32>(0.0), vec2<f32>(1.0)));
    let rad = sqrt(max(0.0, 1.0 - lumaHalf(c.rgb))) * 0.62;
    let f = fract(q) - vec2<f32>(0.5);
    let dotv = 1.0 - smoothstep(rad - 0.06, rad + 0.06, length(f));
    let result = mix(vec3<f32>(1.0), mix(vec3<f32>(0.0), c.rgb, params.color), dotv);
    return vec4<f32>(result, c.a);
}
"""),
"fx.invert": ("反相", "色彩", "按强度反相画面颜色。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    return vec4<f32>(mix(c.rgb, vec3<f32>(1.0) - c.rgb, params.amount), c.a);
}
"""),
"fx.threshold": ("黑白阈值", "色彩", "根据亮度阈值将画面转换为黑白效果。", """
fn lumaThreshold(c: vec3<f32>) -> f32 { return dot(c, vec3<f32>(0.299, 0.587, 0.114)); }
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let v = smoothstep(params.level - params.softness, params.level + params.softness + 0.0001, lumaThreshold(c.rgb));
    return vec4<f32>(vec3<f32>(v), c.a);
}
"""),
"fx.emboss": ("浮雕", "绘制", "通过邻域亮度差生成浮雕质感。", """
fn lumaEmboss(c: vec3<f32>) -> f32 { return dot(c, vec3<f32>(0.299, 0.587, 0.114)); }
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px = vec2<f32>(1.0) / frame.size;
    let d = sample(uv - px).rgb - sample(uv + px).rgb;
    let v = 0.5 + lumaEmboss(d) * params.amount * 2.0;
    return vec4<f32>(vec3<f32>(v), sample(uv).a);
}
"""),
"fx.motionBlur": ("动态模糊", "模糊", "沿指定角度对画面进行方向性多次采样。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let a = params.angle * 0.017453292519943295;
    let dir = vec2<f32>(cos(a), sin(a)) * params.amount / frame.size;
    var acc = vec4<f32>(0.0);
    for (var i = 0; i < 24; i = i + 1) {
        let t = f32(i) / 23.0 - 0.5;
        acc += sample(clamp(uv + dir * t, vec2<f32>(0.0), vec2<f32>(1.0)));
    }
    return acc / 24.0;
}
"""),
"fx.tiltShift": ("移轴模糊", "模糊", "保留指定焦平面并对上下区域施加渐变模糊。", """
fn lumaTilt(c: vec3<f32>) -> f32 { return dot(c, vec3<f32>(0.299, 0.587, 0.114)); }
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let d = max(0.0, abs(uv.y - params.center) - params.band * 0.5);
    let radius = clamp(d / 0.25, 0.0, 1.0) * params.amount;
    var acc = vec4<f32>(0.0);
    var total = 0.0;
    for (var x = -3; x <= 3; x = x + 1) {
        for (var y = -3; y <= 3; y = y + 1) {
            let w = max(0.0, 1.0 - length(vec2<f32>(f32(x), f32(y))) / 4.5);
            let offset = vec2<f32>(f32(x), f32(y)) * radius / 3.0 / frame.size;
            acc += sample(clamp(uv + offset, vec2<f32>(0.0), vec2<f32>(1.0))) * w;
            total += w;
        }
    }
    var c = acc / max(total, 0.0001);
    let saturation = 1.0 + 0.25 * clamp(params.amount / 8.0, 0.0, 1.0);
    c = vec4<f32>(mix(vec3<f32>(lumaTilt(c.rgb)), c.rgb, saturation), c.a);
    return c;
}
"""),
"fx.prism": ("棱镜色散", "扭曲", "按画面中心分离色彩通道，模拟棱镜折射。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let d = uv - vec2<f32>(0.5);
    let k = params.amount * 0.035 * mix(1.0, 0.5 + 0.5 * sin(frame.time * params.speed * 6.2831853), params.pulse);
    let c = sample(uv);
    let red = sample(clamp(vec2<f32>(0.5) + d * (1.0 + k), vec2<f32>(0.0), vec2<f32>(1.0))).r;
    let blue = sample(clamp(vec2<f32>(0.5) + d * (1.0 - k), vec2<f32>(0.0), vec2<f32>(1.0))).b;
    return vec4<f32>(red, c.g, blue, c.a);
}
"""),
"fx.flicker": ("闪烁", "运动", "按指定频率改变画面亮度，模拟闪烁。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let n = hash(vec2<f32>(floor(frame.time * params.speed), 1.7), 23.0);
    let c = sample(uv);
    return vec4<f32>(c.rgb * (1.0 + (n - 0.5) * params.amount * 1.2), c.a);
}
"""),
"fx.rainbow": ("彩虹色偏", "色彩", "按时间和画面位置连续旋转色相。", """
fn hueTurn(c: vec3<f32>, a: f32) -> vec3<f32> {
    let k = vec3<f32>(0.57735);
    let cs = cos(a);
    return c * cs + cross(k, c) * sin(a) + k * dot(k, c) * (1.0 - cs);
}
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let turned = clamp(hueTurn(c.rgb, frame.time * params.speed * 2.0 + uv.x * 3.0), vec3<f32>(0.0), vec3<f32>(1.0));
    return vec4<f32>(mix(c.rgb, turned, params.amount), c.a);
}
"""),
"fx.doubleVision": ("重影", "扭曲", "叠加偏移画面，形成动态重影。", """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let off = vec2<f32>(sin(frame.time * params.speed), cos(frame.time * params.speed * 0.7)) * params.amount * 30.0 / frame.size;
    return mix(sample(uv), sample(clamp(uv + off, vec2<f32>(0.0), vec2<f32>(1.0))), 0.45);
}
"""),
}

# Actual Mesa Vulkan GPU outputs captured from the 26 imported WGSL shaders.
# Every package has default/min/max probes for the same fixed RGBA input.
GPU_PROBE_EXPECTED = json.loads(r'''{"capcraft.kadro-doublevision":{"default":[0.5996094,0.35009766,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-emboss":{"default":[0.18945313,0.18945313,0.18945313,1],"min":[0.18945313,0.18945313,0.18945313,1],"max":[0.18945313,0.18945313,0.18945313,1]},"capcraft.kadro-fisheye":{"default":[0.5996094,0.35009766,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-flicker":{"default":[0.52685547,0.30737305,0.21960449,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.4814453,0.28076172,0.20056152,1]},"capcraft.kadro-glitch":{"default":[0.5996094,0.35009766,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-glow":{"default":[1.6269531,0.48120117,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-grain":{"default":[0.5136719,0.2878418,0.19934082,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.40820313,0.21386719,0.14038086,1]},"capcraft.kadro-halftone":{"default":[1,1,1,1],"min":[0,0,0,1],"max":[1,1,1,1]},"capcraft.kadro-invert":{"default":[0.018966675,0.08282471,0.13842773,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.018966675,0.08282471,0.13842773,1]},"capcraft.kadro-kaleidoscope":{"default":[0.5996094,0.35009766,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-mirror":{"default":[0.5996094,0.35009766,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-motionblur":{"default":[0.5996094,0.34985352,0.24987793,1],"min":[0.5996094,0.34985352,0.24987793,1],"max":[0.5996094,0.34985352,0.24987793,1]},"capcraft.kadro-oldfilm":{"default":[0.56884766,0.35424805,0.2220459,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.55859375,0.3557129,0.21325684,1]},"capcraft.kadro-pixelate":{"default":[0.5996094,0.35009766,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-posterize":{"default":[1,0.50097656,0.18945313,1],"min":[1,1,1,1],"max":[0.58496094,0.37768555,0.2211914,1]},"capcraft.kadro-prism":{"default":[0.5996094,0.35009766,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-rainbow":{"default":[0.40722656,0.49829102,0.2697754,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.30200195,0.6147461,0.28344727,1]},"capcraft.kadro-rgbsplit":{"default":[0.5996094,0.35009766,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-shake":{"default":[0.5996094,0.35009766,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-sketch":{"default":[0.8256836,0.6928711,0.62890625,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.9995117,0.9995117,0.9995117,1]},"capcraft.kadro-swirl":{"default":[0.5996094,0.35009766,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-threshold":{"default":[1,1,1,1],"min":[1,1,1,1],"max":[0.0030708313,0.0030708313,0.0030708313,1]},"capcraft.kadro-tiltshift":{"default":[0.65625,0.33740234,0.21813965,1],"min":[0.5996094,0.35009766,0.25,1],"max":[0.65625,0.33740234,0.21813965,1]},"capcraft.kadro-vhs":{"default":[0.3659668,0.22851563,0.17150879,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.28759766,0.18493652,0.14172363,1]},"capcraft.kadro-wave":{"default":[0.5996094,0.35009766,0.24987793,1],"min":[0.5996094,0.35009766,0.24987793,1],"max":[0.5996094,0.35009766,0.24987793,1]},"capcraft.kadro-zoomblur":{"default":[0.5996094,0.34985352,0.24987793,1],"min":[0.5996094,0.34985352,0.24987793,1],"max":[0.5996094,0.34985352,0.24987793,1]}}''')
GPU_PROBE_INPUT = [0.6, 0.35, 0.25, 1.0]

PARAM_RU_TO_ZH = {
    "Сила":"强度","Смещение":"偏移","Угол":"角度","Скорость":"速度",
    "Размер":"尺寸","Порог":"阈值","Радиус":"半径","Режим":"模式",
    "Сегменты":"分段数量","Поворот":"旋转","Амплитуда":"振幅","Частота":"频率",
    "Уровни":"颜色层级","Толщина линий":"线条粗细","Размер точек":"网点尺寸",
    "Центр X":"中心横坐标","Центр Y":"中心纵坐标","Цвет":"颜色",
    "Мягкость":"柔和度","Положение":"位置","Ширина фокуса":"焦平面宽度",
    "Пульсация":"脉冲","Макс. ячейка":"最大像素单元","Длина":"长度",
}

def toml_quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)

def make_package(key: str, definition: dict, order: int) -> tuple[str, str, str]:
    source_id = next((a for a in definition["aliases"] if a.startswith("fx.")), None)
    if source_id not in PACKS:
        raise ValueError(f"No native WGSL port exists for {key} ({source_id})")
    name, category, description, wgsl = PACKS[source_id]
    suffix = key.removeprefix("kadro-")
    effect_id = "capcraft.kadro-" + suffix
    legacy_id = "kadro." + suffix
    # CapCraft requires aliases to use the same lowercase ID grammar as package IDs.
    source_alias = source_id.lower()
    # Derive the WGSL parameter contract from the actual shader. Double Vision
    # has a speed uniform in the pinned upstream source; older AM snapshots may
    # omit that control, so restore it whenever the shader requires it.
    referenced = set(re.findall(r"params\.([A-Za-z_][A-Za-z0-9_]*)", wgsl))
    # CapCraft's typed parameter struct is limited to eight fields. Retain only
    # controls actually consumed by this WGSL package before restoring any
    # missing shader controls; unused legacy AM controls must not crowd them out.
    definition["params"] = [
        parameter for parameter in definition["params"]
        if parameter.get("id") in referenced
    ]
    declared = {p["id"] for p in definition["params"]}
    if "speed" in referenced and "speed" not in declared:
        definition["params"].append({
            "id": "speed", "label": "速度", "type": "float",
            "min": 0.0, "max": 10.0, "default": 3.0, "step": 0.1
        })
        declared.add("speed")
    missing = sorted(referenced - declared)
    if missing:
        raise ValueError(f"{key}: WGSL references undeclared parameters: {missing}")
    lines = [
        "format = 2", "",
        "[effect]",
        f"id = {toml_quote(effect_id)}",
        f"aliases = [{toml_quote(legacy_id)}, {toml_quote(source_alias)}]",
        f"name = {toml_quote(name)}",
        "version = 1",
        'kind = "effect"',
        f"category = {toml_quote(category)}",
        f"order = {order}",
        f"description = {toml_quote(description)}",
    ]
    if any(p["id"] == "amount" for p in definition["params"]):
        lines.append('intensity = "amount"')
    for p in definition["params"]:
        label = p["label"]
        lines.extend([
            "",
            "[[param]]",
            f"key = {toml_quote(p['id'])}",
            f"label = {toml_quote(label)}",
            'type = "float"',
            f"min = {p['min']}",
            f"max = {p['max']}",
            f"default = {p['default']}",
            f"step = {p['step']}",
            "animate = true",
        ])
    lines.extend(["", "[wgsl]", 'entry = "effect.wgsl"', 'space = "display"', ""])
    # CapCraft's shader compiler reads the WGSL Params struct directly; TOML
    # declarations alone do not create uniform fields. Emit the exact typed
    # contract from the manifest so every params.<key> accessor is valid.
    params_fields = ", ".join(f"{parameter['id']}: f32" for parameter in definition["params"])
    params_struct = f"struct Params {{ {params_fields} }}\n" if params_fields else "struct Params { _unused: f32 }\n"
    shader_source = params_struct + wgsl.strip() + "\n"
    samples = GPU_PROBE_EXPECTED.get(effect_id)
    if samples is None:
        raise ValueError(f"{effect_id}: no GPU-calibrated regression samples")
    fixture_lines = []
    for label in ("default", "min", "max"):
        rgba = samples[label]
        if len(rgba) != 4 or not all(math.isfinite(float(channel)) for channel in rgba):
            raise ValueError(f"{effect_id}: invalid {label} GPU reference sample")
        fixture_lines.extend([
            "[[probe]]",
            f"name = {toml_quote('gpu-' + label)}",
            *([f"at = {toml_quote(label)}"] if label != "default" else []),
            "input = [" + ", ".join(f"{value:.9g}" for value in GPU_PROBE_INPUT) + "]",
            "expect = [" + ", ".join(f"{float(value):.9g}" for value in rgba) + "]",
            "tolerance = 0.004",
            "",
        ])
    fixtures_source = "\n".join(fixture_lines) + "\n"
    return "\n".join(lines), shader_source, fixtures_source

def main() -> None:
    capcraft = Path(os.environ["CAPCRAFT_DIR"]).resolve()
    am = Path(os.environ["ABSENTMOTION_DIR"]).resolve()
    assets = am / "shared/assets/effects"
    package_root = capcraft / "src/crates/concat-effects/packages"
    package_root.mkdir(parents=True, exist_ok=True)
    # Remove obsolete generated packages from the former three-part namespace.
    # CapCraft accepts only author.name IDs; stale folders can invalidate the built-in catalogue.
    for pattern in ("capcraft.kadro.*", "kadro.*"):
        for stale in package_root.glob(pattern):
            if stale.is_dir():
                shutil.rmtree(stale)
    records = sorted(assets.glob("kadro-*.json"))
    if len(records) != 26:
        raise SystemExit(f"AM canonical Kadro inventory not ready: expected 26 definitions, found {len(records)}")
    expected_package_ids = {"capcraft.kadro-" + record.stem.removeprefix("kadro-") for record in records}
    if set(GPU_PROBE_EXPECTED) != expected_package_ids:
        raise SystemExit("GPU regression sample inventory does not match the 26 canonical Kadro packages")
    notice_lines = [
        "Kadro shader effects ported to CapCraft WGSL.",
        "Source: https://github.com/kadro-studio/kadro",
        f"Commit: {KADRO_COMMIT}",
        "Copyright (c) 2026 Kadro contributors. Licensed under MIT.",
        "See LICENSE-KADRO-MIT.txt for the full licence text.",
        "The original Kadro application is not included.",
        "",
    ]
    for order, record in enumerate(records, start=900):
        definition = json.loads(record.read_text(encoding="utf-8"))
        manifest, shader, fixtures = make_package(record.stem, definition, order)
        # Preserve fully transparent pixels exactly, in addition to the calibrated
        # opaque-pixel GPU probes generated by make_package().
        shader = re.sub(
            r"(fn effect\([^)]*\)\s*->\s*vec4<f32>\s*\{)",
            r"\1\n    let source_pixel = sample(uv);\n    if (source_pixel.a <= 0.0) { return source_pixel; }",
            shader,
            count=1,
        )
        if "let source_pixel = sample(uv);" not in shader:
            raise SystemExit(f"{record.stem}: could not install transparent-pixel guard")
            '\n[[probe]]\nname = "透明像素默认值"\nat = "default"\ninput = [0.0, 0.0, 0.0, 0.0]\nexpect = [0.0, 0.0, 0.0, 0.0]\ntolerance = 0.004\n'
            '\n[[probe]]\nname = "透明像素最小参数"\nat = "min"\ninput = [0.0, 0.0, 0.0, 0.0]\nexpect = [0.0, 0.0, 0.0, 0.0]\ntolerance = 0.004\n'
            '\n[[probe]]\nname = "透明像素最大参数"\nat = "max"\ninput = [0.0, 0.0, 0.0, 0.0]\nexpect = [0.0, 0.0, 0.0, 0.0]\ntolerance = 0.004\n'
            '\\n[[probe]]\\nname = "透明像素最大参数"\\nat = "max"\\ninput = [0.0, 0.0, 0.0, 0.0]\\nexpect = [0.0, 0.0, 0.0, 0.0]\\ntolerance = 0.004\\n'
        )
        # Built-in IDs are owned by CapCraft's namespace. Preserve both source spellings
        # as aliases so existing AM/Kadro project links still resolve.
        package_id = "capcraft.kadro-" + record.stem.removeprefix("kadro-")
        folder = package_root / package_id
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "effect.toml").write_text(manifest, encoding="utf-8")
        (folder / "effect.wgsl").write_text(shader, encoding="utf-8")
        (folder / "fixtures.toml").write_text(fixtures, encoding="utf-8")
        if folder.name != package_id:
            raise SystemExit(f"CapCraft package folder does not match manifest ID: {folder} != {package_id}")
    cap_licence = capcraft / "LICENSE"
    if not cap_licence.is_file():
        raise SystemExit("CapCraft licence file is missing")
    kadro_licence = am / "shared/assets/effects/licenses/KADRO-MIT.txt"
    if not kadro_licence.is_file():
        raise SystemExit("Kadro MIT licence was not staged by the canonical AM importer")
    (capcraft / "LICENSE-KADRO-MIT.txt").write_text(kadro_licence.read_text(encoding="utf-8"), encoding="utf-8")
    (capcraft / "KADRO-EFFECTS-NOTICE.txt").write_text("\n".join(notice_lines), encoding="utf-8")
    print(f"Generated {len(records)} native CapCraft WGSL effect packages from the canonical Kadro inventory.")
    print("Naga/Cargo validation is required before these packages are counted as CapCraft-renderable.")

if __name__ == "__main__":
    main()
