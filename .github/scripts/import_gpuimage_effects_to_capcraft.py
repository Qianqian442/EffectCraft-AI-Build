#!/usr/bin/env python3
"""Build a native WGSL GPUImage-compatible catalogue for CapCraft."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

UPSTREAM_COMMIT = "ceea576ec931c2968431ad46f1fb2e6d68a542e2"
GPU_SOURCE_DIR = Path("library/src/main/java/jp/co/cyberagent/android/gpuimage/filter")
NOTICE_FILE = "GPUIMAGE-CAPCRAFT-NOTICE.txt"
LICENSE_FILE = "LICENSE-GPUIMAGE-REFERENCE.txt"

# Each entry is a distinct built-in package in CapCraft's own WGSL catalogue.
# The port is clean-room compatibility code; no upstream Android Java/GLSL is copied.
# Every effect defaults to zero intensity so adding a filter is non-destructive.
EFFECTS = {
    "brightness": ("亮度调整", "调整画面整体明暗。", [("amount","效果强度",0,100,0,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    return vec4<f32>(c.rgb + vec3<f32>(params.amount / 100.0 * 0.5), c.a);
}
"""),
    "contrast": ("对比度调整", "以中灰为中心提升或降低明暗反差。", [("amount","效果强度",0,100,0,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let factor = 1.0 + params.amount / 100.0 * 2.0;
    return vec4<f32>((c.rgb - vec3<f32>(0.5)) * factor + vec3<f32>(0.5), c.a);
}
"""),
    "saturation": ("饱和度调整", "增强或降低颜色饱和程度。", [("amount","效果强度",0,100,0,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let y = dot(c.rgb, vec3<f32>(0.299, 0.587, 0.114));
    return vec4<f32>(mix(vec3<f32>(y), c.rgb, 1.0 + params.amount / 100.0 * 2.0), c.a);
}
"""),
    "gamma": ("伽马校正", "调整画面中间调亮度。", [("amount","效果强度",0,100,0,1),("gamma","伽马值",0.2,3.0,1.4,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let g = max(0.1, params.gamma);
    let adjusted = pow(max(c.rgb, vec3<f32>(0.0)), vec3<f32>(1.0 / g));
    return vec4<f32>(mix(c.rgb, adjusted, params.amount / 100.0), c.a);
}
"""),
    "exposure": ("曝光调整", "按曝光档位整体提升或降低画面亮度。", [("amount","效果强度",0,100,0,1),("stops","曝光档位",-4,4,1.0,0.05)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    return vec4<f32>(c.rgb * exp2(params.stops * params.amount / 100.0), c.a);
}
"""),
    "rgb": ("三原色通道调整", "分别调整红、绿、蓝三个颜色通道。", [("amount","效果强度",0,100,0,1),("red","红色增益",0,2,1.2,0.01),("green","绿色增益",0,2,1.0,0.01),("blue","蓝色增益",0,2,0.8,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let gain = vec3<f32>(params.red, params.green, params.blue);
    return vec4<f32>(c.rgb * mix(vec3<f32>(1.0), gain, params.amount / 100.0), c.a);
}
"""),
    "hue": ("色相旋转", "围绕色环旋转画面颜色。", [("amount","效果强度",0,100,0,1),("angle","色相角度",-180,180,90,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let a = params.angle * 0.01745329252 * params.amount / 100.0;
    let m = mat3x3<f32>(
        0.213 + cos(a) * 0.787 - sin(a) * 0.213, 0.213 - cos(a) * 0.213 + sin(a) * 0.143, 0.213 - cos(a) * 0.213 - sin(a) * 0.787,
        0.715 - cos(a) * 0.715 - sin(a) * 0.715, 0.715 + cos(a) * 0.285 + sin(a) * 0.140, 0.715 - cos(a) * 0.715 + sin(a) * 0.715,
        0.072 - cos(a) * 0.072 + sin(a) * 0.928, 0.072 - cos(a) * 0.072 - sin(a) * 0.283, 0.072 + cos(a) * 0.928 + sin(a) * 0.072
    );
    return vec4<f32>(m * c.rgb, c.a);
}
"""),
    "white_balance": ("白平衡", "调整画面色温和色调，修正偏冷或偏暖。", [("amount","效果强度",0,100,0,1),("temperature","色温偏移",-1,1,0.3,0.01),("tint","色调偏移",-1,1,0,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let warm = vec3<f32>(1.0 + params.temperature * 0.2, 1.0 - params.tint * 0.1, 1.0 - params.temperature * 0.2);
    return vec4<f32>(c.rgb * mix(vec3<f32>(1.0), warm, params.amount / 100.0), c.a);
}
"""),
    "monochrome": ("单色着色", "将画面转换为指定色调的单色效果。", [("amount","效果强度",0,100,0,1),("red","色调红",0,1,0.3,0.01),("green","色调绿",0,1,0.5,0.01),("blue","色调蓝",0,1,0.8,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let y = dot(c.rgb, vec3<f32>(0.299, 0.587, 0.114));
    let tint = vec3<f32>(params.red, params.green, params.blue);
    return vec4<f32>(mix(c.rgb, tint * y, params.amount / 100.0), c.a);
}
"""),
    "false_color": ("双色亮度映射", "按亮度将阴影和高光映射为两种颜色。", [("amount","效果强度",0,100,0,1),("shadow","阴影色相",0,1,0.2,0.01),("highlight","高光色相",0,1,0.8,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let y = dot(c.rgb, vec3<f32>(0.299, 0.587, 0.114));
    let lo = vec3<f32>(params.shadow, 0.1, 1.0 - params.shadow);
    let hi = vec3<f32>(1.0, params.highlight, 0.1);
    return vec4<f32>(mix(c.rgb, mix(lo, hi, y), params.amount / 100.0), c.a);
}
"""),
    "invert": ("颜色反相", "反转画面颜色。", [("amount","效果强度",0,100,0,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    return vec4<f32>(mix(c.rgb, vec3<f32>(1.0) - c.rgb, params.amount / 100.0), c.a);
}
"""),
    "solarize": ("曝光反转", "超过阈值的亮部反转，形成胶片曝光效果。", [("amount","效果强度",0,100,0,1),("threshold","反转阈值",0,1,0.45,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let inv = select(c.rgb, vec3<f32>(1.0) - c.rgb, c.rgb > vec3<f32>(params.threshold));
    return vec4<f32>(mix(c.rgb, inv, params.amount / 100.0), c.a);
}
"""),
    "vibrance": ("自然饱和度", "优先增强低饱和颜色。", [("amount","效果强度",0,100,0,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let y = dot(c.rgb, vec3<f32>(0.299, 0.587, 0.114));
    let hi = max(c.r, max(c.g, c.b));
    let lo = min(c.r, min(c.g, c.b));
    let sat = clamp(hi - lo, 0.0, 1.0);
    let gain = 1.0 + (1.0 - sat) * params.amount / 100.0;
    return vec4<f32>(mix(c.rgb, vec3<f32>(y) + (c.rgb - vec3<f32>(y)) * gain, params.amount / 100.0), c.a);
}
"""),
    "luminance_threshold": ("亮度阈值", "根据亮度阈值生成黑白遮罩。", [("amount","效果强度",0,100,0,1),("threshold","阈值",0,1,0.5,0.01),("softness","边缘柔和度",0.001,0.5,0.08,0.001)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let y = dot(c.rgb, vec3<f32>(0.299, 0.587, 0.114));
    let v = smoothstep(params.threshold - params.softness, params.threshold + params.softness, y);
    return vec4<f32>(mix(c.rgb, vec3<f32>(v), params.amount / 100.0), c.a);
}
"""),
    "posterize": ("色阶海报化", "减少每个颜色通道的色阶数量。", [("amount","效果强度",0,100,0,1),("levels","色阶数量",2,32,6,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let n = max(2.0, floor(params.levels));
    let mapped = round(c.rgb * (n - 1.0)) / (n - 1.0);
    return vec4<f32>(mix(c.rgb, mapped, params.amount / 100.0), c.a);
}
"""),
    "emboss": ("浮雕", "利用方向性像素差生成浮雕明暗和立体边缘。", [("amount","效果强度",0,100,0,1),("angle","光照方向",0,360,135,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let a = params.angle * 0.01745329252;
    let offset = vec2<f32>(cos(a), sin(a)) / frame.size;
    let d = sample(clamp(uv + offset, vec2<f32>(0.0), vec2<f32>(1.0))).rgb -
            sample(clamp(uv - offset, vec2<f32>(0.0), vec2<f32>(1.0))).rgb;
    let embossed = vec3<f32>(0.5) + d * 1.5;
    return vec4<f32>(mix(c.rgb, embossed, params.amount / 100.0), c.a);
}
"""),
    "halftone": ("半调网点", "按亮度生成可调尺寸的半色调网点。", [("amount","效果强度",0,100,0,1),("size","网点尺寸",2,32,8,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let cell = uv * frame.size / max(2.0, params.size);
    let f = fract(cell) - vec2<f32>(0.5);
    let y = dot(c.rgb, vec3<f32>(0.299, 0.587, 0.114));
    let radius = sqrt(max(0.0, 1.0 - y)) * 0.55;
    let dotv = 1.0 - smoothstep(radius - 0.04, radius + 0.04, length(f));
    return vec4<f32>(mix(c.rgb, vec3<f32>(dotv), params.amount / 100.0), c.a);
}
"""),
    "crosshatch": ("交叉排线", "叠加两组交叉排线，生成素描印刷效果。", [("amount","效果强度",0,100,0,1),("spacing","线条间距",2,32,7,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let y = dot(c.rgb, vec3<f32>(0.299, 0.587, 0.114));
    let p = uv * frame.size / max(2.0, params.spacing);
    let a = 1.0 - smoothstep(0.42, 0.5, abs(fract(p.x + p.y) - 0.5));
    let b = 1.0 - smoothstep(0.42, 0.5, abs(fract(p.x - p.y) - 0.5));
    let lines = max(a * (1.0 - y), b * max(0.0, 0.6 - y));
    let mapped = c.rgb * (1.0 - lines);
    return vec4<f32>(mix(c.rgb, mapped, params.amount / 100.0), c.a);
}
"""),
    "sobel": ("梯度边缘检测", "提取画面横向和纵向的明暗边缘。", [("amount","效果强度",0,100,0,1),("threshold","边缘阈值",0,1,0.08,0.005)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px = 1.0 / frame.size;
    let l = dot(sample(uv - vec2<f32>(px.x, 0.0)).rgb, vec3<f32>(0.299,0.587,0.114));
    let r = dot(sample(uv + vec2<f32>(px.x, 0.0)).rgb, vec3<f32>(0.299,0.587,0.114));
    let t = dot(sample(uv - vec2<f32>(0.0, px.y)).rgb, vec3<f32>(0.299,0.587,0.114));
    let b = dot(sample(uv + vec2<f32>(0.0, px.y)).rgb, vec3<f32>(0.299,0.587,0.114));
    let edge = clamp(length(vec2<f32>(r-l,b-t)) * 3.0 - params.threshold, 0.0, 1.0);
    let c = sample(uv);
    return vec4<f32>(mix(c.rgb, vec3<f32>(edge), params.amount / 100.0), c.a);
}
"""),
    "sketch": ("铅笔素描", "结合亮度反相和邻域边缘响应生成素描线稿。", [("amount","效果强度",0,100,0,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px = 1.0 / frame.size;
    let c = sample(uv);
    let a = dot(sample(uv + vec2<f32>(px.x,0.0)).rgb, vec3<f32>(0.299,0.587,0.114));
    let b = dot(sample(uv + vec2<f32>(0.0,px.y)).rgb, vec3<f32>(0.299,0.587,0.114));
    let y = dot(c.rgb, vec3<f32>(0.299,0.587,0.114));
    let edge = clamp(abs(a-y) + abs(b-y), 0.0, 1.0);
    let paper = clamp(1.0 - edge * 5.0, 0.0, 1.0);
    return vec4<f32>(mix(c.rgb, vec3<f32>(paper), params.amount / 100.0), c.a);
}
"""),
    "toon": ("卡通描边", "降低颜色层次并强化轮廓。", [("amount","效果强度",0,100,0,1),("levels","颜色层次",2,16,6,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let px = 1.0 / frame.size;
    let y = dot(c.rgb, vec3<f32>(0.299,0.587,0.114));
    let a = dot(sample(uv + vec2<f32>(px.x,0.0)).rgb, vec3<f32>(0.299,0.587,0.114));
    let b = dot(sample(uv + vec2<f32>(0.0,px.y)).rgb, vec3<f32>(0.299,0.587,0.114));
    let edge = clamp((abs(a-y)+abs(b-y))*4.0,0.0,1.0);
    let n=max(2.0,floor(params.levels));
    let poster=round(c.rgb*(n-1.0))/(n-1.0);
    let mapped=poster*(1.0-edge);
    return vec4<f32>(mix(c.rgb,mapped,params.amount/100.0),c.a);
}
"""),
    "box_blur": ("方框模糊", "使用邻域平均柔化画面。", [("amount","效果强度",0,100,0,1),("radius","模糊半径",1,12,3,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px = params.radius / frame.size;
    let c = sample(uv);
    let blur = (sample(uv+vec2<f32>(px.x,0.0))+sample(uv-vec2<f32>(px.x,0.0))+
                sample(uv+vec2<f32>(0.0,px.y))+sample(uv-vec2<f32>(0.0,px.y))+c)/5.0;
    return mix(c, blur, params.amount/100.0);
}
"""),
    "gaussian_blur": ("高斯模糊", "使用高斯权重采样平滑细节和边缘。", [("amount","效果强度",0,100,0,1),("radius","模糊半径",0.5,10,2.5,0.1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px = params.radius / frame.size;
    let c = sample(uv)*0.4;
    let x = sample(uv+vec2<f32>(px.x,0.0))*0.15 + sample(uv-vec2<f32>(px.x,0.0))*0.15;
    let y = sample(uv+vec2<f32>(0.0,px.y))*0.15 + sample(uv-vec2<f32>(0.0,px.y))*0.15;
    let blur = c+x+y;
    return mix(sample(uv), blur, params.amount/100.0);
}
"""),
    "zoom_blur": ("缩放模糊", "围绕画面中心多次采样形成速度感缩放拖影。", [("amount","效果强度",0,100,0,1),("center_x","中心横坐标",0,1,0.5,0.01),("center_y","中心纵坐标",0,1,0.5,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let centre=vec2<f32>(params.center_x,params.center_y);
    var acc=vec4<f32>(0.0);
    for(var i=0;i<8;i=i+1){
        let t=f32(i)/7.0;
        acc += sample(mix(uv,centre,t*0.25));
    }
    let c=sample(uv);
    return mix(c,acc/8.0,params.amount/100.0);
}
"""),
    "swirl": ("旋涡扭曲", "围绕指定中心旋转局部画面。", [("amount","效果强度",0,100,0,1),("radius","作用半径",0.05,1,0.5,0.01),("angle","旋转角度",-360,360,120,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let p=uv-vec2<f32>(0.5);
    let r=length(p);
    let fall=clamp(1.0-r/max(0.01,params.radius),0.0,1.0);
    let a=params.angle*0.01745329252*fall*fall*params.amount/100.0;
    let q=vec2<f32>(p.x*cos(a)-p.y*sin(a),p.x*sin(a)+p.y*cos(a))+vec2<f32>(0.5);
    return sample(clamp(q,vec2<f32>(0.0),vec2<f32>(1.0)));
}
"""),
    "bulge": ("鱼眼膨胀", "以指定中心向外扩张像素，模拟鱼眼透镜。", [("amount","效果强度",0,100,0,1),("strength","膨胀强度",0,1.5,0.8,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let p=uv-vec2<f32>(0.5);
    let r=length(p);
    let fall=clamp(1.0-r*2.0,0.0,1.0);
    let scale=1.0-params.strength*fall*fall*params.amount/100.0;
    return sample(clamp(vec2<f32>(0.5)+p*scale,vec2<f32>(0.0),vec2<f32>(1.0)));
}
"""),
    "sphere_refraction": ("球面折射", "模拟透明球体的局部折射和放大。", [("amount","效果强度",0,100,0,1),("radius","球体半径",0.05,0.8,0.28,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let p=uv-vec2<f32>(0.5);
    let r=length(p);
    let radius=max(0.05,params.radius);
    if(r>=radius){return sample(uv);}
    let n=r/radius;
    let z=sqrt(max(0.0,1.0-n*n));
    let scale=1.0+(1.0-z)*0.35*params.amount/100.0;
    return sample(clamp(vec2<f32>(0.5)+p*scale,vec2<f32>(0.0),vec2<f32>(1.0)));
}
"""),
    "sepia": ("棕褐色调", "通过经典棕褐色矩阵营造复古照片色调。", [("amount","效果强度",0,100,0,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let r=dot(c.rgb,vec3<f32>(0.393,0.769,0.189));
    let g=dot(c.rgb,vec3<f32>(0.349,0.686,0.168));
    let b=dot(c.rgb,vec3<f32>(0.272,0.534,0.131));
    return vec4<f32>(mix(c.rgb,vec3<f32>(r,g,b),params.amount/100.0),c.a);
}
"""),
    "levels": ("色阶", "调整输入黑白场、中间调和输出范围。", [("amount","效果强度",0,100,0,1),("black","输入黑场",0,0.5,0.03,0.01),("white","输入白场",0.5,1,0.94,0.01),("gamma","中间调伽马",0.1,4,1.1,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let span=max(0.01,params.white-params.black);
    let v=pow(clamp((c.rgb-vec3<f32>(params.black))/span,vec3<f32>(0.0),vec3<f32>(1.0)),vec3<f32>(1.0/max(0.1,params.gamma)));
    return vec4<f32>(mix(c.rgb, v, params.amount / 100.0), c.a);
}
"""),
    "haze": ("薄雾", "模拟空气雾化并降低远景局部对比。", [("amount","效果强度",0,100,0,1),("distance","雾化距离",0,1,0.2,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let y=dot(c.rgb,vec3<f32>(0.299,0.587,0.114));
    let f=clamp(params.distance*(1.0-y),0.0,1.0)*params.amount/100.0;
    return vec4<f32>(mix(c.rgb,vec3<f32>(0.88,0.91,0.94),f),c.a);
}
"""),
    "highlight_shadow": ("高光与阴影", "分别提升暗部和调整亮部细节。", [("amount","效果强度",0,100,0,1),("shadows","阴影调整",-1,1,0.3,0.01),("highlights","高光调整",-1,1,-0.2,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let y=dot(c.rgb,vec3<f32>(0.299,0.587,0.114));
    let adj=(1.0-y)*(1.0-y)*params.shadows-y*y*params.highlights;
    return vec4<f32>(c.rgb+vec3<f32>(adj*params.amount/100.0),c.a);
}
"""),
    "cga": ("复古四彩映射", "将画面映射到低色数复古显示器调色板。", [("amount","效果强度",0,100,0,1),("palette","调色板",0,3,0,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let y=dot(c.rgb,vec3<f32>(0.299,0.587,0.114));
    let n=floor(y*4.0)/3.0;
    let p=select(vec3<f32>(n,0.0,1.0-n),vec3<f32>(n,1.0-n,0.0),params.palette>1.5);
    return vec4<f32>(mix(c.rgb,p,params.amount/100.0),c.a);
}
"""),
    "laplacian": ("拉普拉斯轮廓", "提取局部明暗变化和细节轮廓。", [("amount","效果强度",0,100,0,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px=1.0/frame.size;
    let c=sample(uv);
    let n=sample(uv+vec2<f32>(px.x,0.0)).rgb+sample(uv-vec2<f32>(px.x,0.0)).rgb+
          sample(uv+vec2<f32>(0.0,px.y)).rgb+sample(uv-vec2<f32>(0.0,px.y)).rgb-4.0*c.rgb;
    let edge=clamp(length(n)*2.0,0.0,1.0);
    return vec4<f32>(mix(c.rgb,vec3<f32>(edge),params.amount/100.0),c.a);
}
"""),
    "grayscale": ("灰度转换", "将画面转换为标准亮度灰度。", [("amount","效果强度",0,100,0,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let y=dot(c.rgb,vec3<f32>(0.299,0.587,0.114));
    return vec4<f32>(mix(c.rgb,vec3<f32>(y),params.amount/100.0),c.a);
}
"""),
    "pixelation": ("像素块重采样", "将画面重采样为可调大小的像素单元。", [("amount","效果强度",0,100,0,1),("size","像素单元",2,64,10,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let cell=max(params.size,2.0);
    let centre=(floor(uv*frame.size/cell)+vec2<f32>(0.5))*cell/frame.size;
    return mix(c,sample(clamp(centre,vec2<f32>(0.0),vec2<f32>(1.0))),params.amount/100.0);
}
"""),
    "vignette": ("镜头暗角", "从画面中心向四周平滑压暗。", [("amount","效果强度",0,100,0,1),("radius","暗角半径",0.1,1.2,0.72,0.01),("softness","边缘柔和度",0.01,0.8,0.25,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let p=(uv-vec2<f32>(0.5))*vec2<f32>(frame.size.x/max(frame.size.y,1.0),1.0);
    let d=length(p);
    let mask=smoothstep(params.radius-params.softness,params.radius+params.softness,d);
    let gain=1.0-mask*params.amount/100.0;
    return vec4<f32>(c.rgb*gain,c.a);
}
"""),
    "sharpen": ("细节锐化", "提升邻域高频细节并强化画面边缘。", [("amount","效果强度",0,100,0,1),("radius","细节半径",0.5,6,1.2,0.1),("threshold","细节阈值",0,0.3,0.01,0.005)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px=params.radius/frame.size;
    let c=sample(uv);
    let blur=(sample(uv+vec2<f32>(px.x,0.0)).rgb+sample(uv-vec2<f32>(px.x,0.0)).rgb+
              sample(uv+vec2<f32>(0.0,px.y)).rgb+sample(uv-vec2<f32>(0.0,px.y)).rgb)*0.25;
    let detail=c.rgb-blur;
    let filtered=sign(detail)*max(abs(detail)-vec3<f32>(params.threshold),vec3<f32>(0.0));
    return vec4<f32>(clamp(c.rgb+filtered*params.amount/100.0*2.0,vec3<f32>(0.0),vec3<f32>(1.0)),c.a);
}
"""),
    "color_balance": ("三通道色彩平衡", "分别调整红、绿、蓝三个颜色通道增益。", [("amount","效果强度",0,100,0,1),("red","红色增益",0,2,1.2,0.01),("green","绿色增益",0,2,1.0,0.01),("blue","蓝色增益",0,2,0.8,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let gain=vec3<f32>(params.red,params.green,params.blue);
    return vec4<f32>(clamp(c.rgb*mix(vec3<f32>(1.0),gain,params.amount/100.0),vec3<f32>(0.0),vec3<f32>(1.0)),c.a);
}
"""),
    "smooth_toon": ("平滑卡通", "量化颜色层次并以邻域梯度强化轮廓。", [("amount","效果强度",0,100,0,1),("levels","颜色层次",2,20,7,1),("edge_strength","描边强度",0,6,1.4,0.1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px=1.0/frame.size;
    let c=sample(uv);
    let y=dot(c.rgb,vec3<f32>(0.299,0.587,0.114));
    let a=dot(sample(uv+vec2<f32>(px.x,0.0)).rgb,vec3<f32>(0.299,0.587,0.114));
    let b=dot(sample(uv+vec2<f32>(0.0,px.y)).rgb,vec3<f32>(0.299,0.587,0.114));
    let edge=clamp(abs(a-y)+abs(b-y),0.0,1.0);
    let n=max(2.0,floor(params.levels));
    let poster=round(c.rgb*(n-1.0))/(n-1.0);
    let toon=poster*(1.0-clamp(edge*params.edge_strength,0.0,1.0));
    return vec4<f32>(mix(c.rgb,toon,params.amount/100.0),c.a);
}
"""),
    "bilateral_blur": ("保边双边模糊", "根据空间距离和亮度差异加权平滑并尽量保留边缘。", [("amount","效果强度",0,100,0,1),("radius","采样半径",1,6,2,1),("sigma","颜色保边强度",0.01,0.8,0.12,0.01)], """
fn lum_b(c:vec3<f32>)->f32{return dot(c,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    var sum=c.rgb;
    var total=1.0;
    let sigma=max(params.sigma,0.01);
    let px=params.radius/frame.size;
    for(var y=-1;y<=1;y=y+1){for(var x=-1;x<=1;x=x+1){
        if(x!=0||y!=0){
            let q=sample(clamp(uv+vec2<f32>(f32(x),f32(y))*px,vec2<f32>(0.0),vec2<f32>(1.0)));
            let delta=lum_b(q.rgb)-lum_b(c.rgb);
            let weight=exp(-0.5*delta*delta/(sigma*sigma))*exp(-0.25*f32(x*x+y*y));
            sum+=q.rgb*weight;
            total+=weight;
        }
    }}
    let blur=sum/max(total,0.0001);
    return vec4<f32>(mix(c.rgb,blur,params.amount/100.0),c.a);
}
"""),
    "transform": ("二维画面变换", "在滤镜链中执行缩放、旋转和平移。", [("amount","效果强度",0,100,0,1),("scale","缩放比例",0.2,2.5,1.15,0.01),("rotation","旋转角度",-180,180,0,1),("offset_x","水平偏移",-0.5,0.5,0,0.01),("offset_y","垂直偏移",-0.5,0.5,0,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let a=params.rotation*0.01745329252;
    let cs=cos(a);let sn=sin(a);
    let p=(uv-vec2<f32>(0.5)-vec2<f32>(params.offset_x,params.offset_y))/max(params.scale,0.05);
    let q=vec2<f32>(cs*p.x+sn*p.y,-sn*p.x+cs*p.y)+vec2<f32>(0.5);
    let moved=sample(clamp(q,vec2<f32>(0.0),vec2<f32>(1.0)));
    return mix(c,moved,params.amount/100.0);
}
"""),
    "grayscale": ("灰度转换", "将画面转换为标准亮度灰度。", [("amount","效果强度",0,100,0,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let y=dot(c.rgb,vec3<f32>(0.299,0.587,0.114));
    return vec4<f32>(mix(c.rgb,vec3<f32>(y),params.amount/100.0),c.a);
}
"""),
    "pixelation": ("像素块重采样", "将画面重采样为可调大小的像素单元。", [("amount","效果强度",0,100,0,1),("size","像素单元",2,64,10,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let cell=max(params.size,2.0);
    let centre=(floor(uv*frame.size/cell)+vec2<f32>(0.5))*cell/frame.size;
    return mix(c,sample(clamp(centre,vec2<f32>(0.0),vec2<f32>(1.0))),params.amount/100.0);
}
"""),
    "vignette": ("镜头暗角", "从画面中心向四周平滑压暗。", [("amount","效果强度",0,100,0,1),("radius","暗角半径",0.1,1.2,0.72,0.01),("softness","边缘柔和度",0.01,0.8,0.25,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let p=(uv-vec2<f32>(0.5))*vec2<f32>(frame.size.x/max(frame.size.y,1.0),1.0);
    let d=length(p);
    let mask=smoothstep(params.radius-params.softness,params.radius+params.softness,d);
    let gain=1.0-mask*params.amount/100.0;
    return vec4<f32>(c.rgb*gain,c.a);
}
"""),
    "sharpen": ("细节锐化", "提升邻域高频细节并强化画面边缘。", [("amount","效果强度",0,100,0,1),("radius","细节半径",0.5,6,1.2,0.1),("threshold","细节阈值",0,0.3,0.01,0.005)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px=params.radius/frame.size;
    let c=sample(uv);
    let blur=(sample(uv+vec2<f32>(px.x,0.0)).rgb+sample(uv-vec2<f32>(px.x,0.0)).rgb+
              sample(uv+vec2<f32>(0.0,px.y)).rgb+sample(uv-vec2<f32>(0.0,px.y)).rgb)*0.25;
    let detail=c.rgb-blur;
    let filtered=sign(detail)*max(abs(detail)-vec3<f32>(params.threshold),vec3<f32>(0.0));
    return vec4<f32>(clamp(c.rgb+filtered*params.amount/100.0*2.0,vec3<f32>(0.0),vec3<f32>(1.0)),c.a);
}
"""),
    "color_balance": ("三通道色彩平衡", "分别调整红、绿、蓝三个颜色通道增益。", [("amount","效果强度",0,100,0,1),("red","红色增益",0,2,1.2,0.01),("green","绿色增益",0,2,1.0,0.01),("blue","蓝色增益",0,2,0.8,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let gain=vec3<f32>(params.red,params.green,params.blue);
    return vec4<f32>(clamp(c.rgb*mix(vec3<f32>(1.0),gain,params.amount/100.0),vec3<f32>(0.0),vec3<f32>(1.0)),c.a);
}
"""),
    "smooth_toon": ("平滑卡通", "量化颜色层次并以邻域梯度强化轮廓。", [("amount","效果强度",0,100,0,1),("levels","颜色层次",2,20,7,1),("edge_strength","描边强度",0,6,1.4,0.1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px=1.0/frame.size;
    let c=sample(uv);
    let y=dot(c.rgb,vec3<f32>(0.299,0.587,0.114));
    let a=dot(sample(uv+vec2<f32>(px.x,0.0)).rgb,vec3<f32>(0.299,0.587,0.114));
    let b=dot(sample(uv+vec2<f32>(0.0,px.y)).rgb,vec3<f32>(0.299,0.587,0.114));
    let edge=clamp(abs(a-y)+abs(b-y),0.0,1.0);
    let n=max(2.0,floor(params.levels));
    let poster=round(c.rgb*(n-1.0))/(n-1.0);
    let toon=poster*(1.0-clamp(edge*params.edge_strength,0.0,1.0));
    return vec4<f32>(mix(c.rgb,toon,params.amount/100.0),c.a);
}
"""),
    "bilateral_blur": ("保边双边模糊", "根据空间距离和亮度差异加权平滑并尽量保留边缘。", [("amount","效果强度",0,100,0,1),("radius","采样半径",1,6,2,1),("sigma","颜色保边强度",0.01,0.8,0.12,0.01)], """
fn lum_b(c:vec3<f32>)->f32{return dot(c,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    var sum=c.rgb;
    var total=1.0;
    let sigma=max(params.sigma,0.01);
    let px=params.radius/frame.size;
    for(var y=-1;y<=1;y=y+1){for(var x=-1;x<=1;x=x+1){
        if(x!=0||y!=0){
            let q=sample(clamp(uv+vec2<f32>(f32(x),f32(y))*px,vec2<f32>(0.0),vec2<f32>(1.0)));
            let delta=lum_b(q.rgb)-lum_b(c.rgb);
            let weight=exp(-0.5*delta*delta/(sigma*sigma))*exp(-0.25*f32(x*x+y*y));
            sum+=q.rgb*weight;
            total+=weight;
        }
    }}
    let blur=sum/max(total,0.0001);
    return vec4<f32>(mix(c.rgb,blur,params.amount/100.0),c.a);
}
"""),
    "transform": ("二维画面变换", "在滤镜链中执行缩放、旋转和平移。", [("amount","效果强度",0,100,0,1),("scale","缩放比例",0.2,2.5,1.15,0.01),("rotation","旋转角度",-180,180,0,1),("offset_x","水平偏移",-0.5,0.5,0,0.01),("offset_y","垂直偏移",-0.5,0.5,0,0.01)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);
    let a=params.rotation*0.01745329252;
    let cs=cos(a);let sn=sin(a);
    let p=(uv-vec2<f32>(0.5)-vec2<f32>(params.offset_x,params.offset_y))/max(params.scale,0.05);
    let q=vec2<f32>(cs*p.x+sn*p.y,-sn*p.x+cs*p.y)+vec2<f32>(0.5);
    let moved=sample(clamp(q,vec2<f32>(0.0),vec2<f32>(1.0)));
    return mix(c,moved,params.amount/100.0);
}
"""),
    "dilation": ("形态膨胀", "扩张邻域中的亮色区域，增强亮线和高亮细节。", [("amount","效果强度",0,100,0,1),("radius","扩张半径",1,6,2,1)], """
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let px=params.radius/frame.size;
    let c=sample(uv);
    let a=sample(clamp(uv+vec2<f32>(px.x,0.0),vec2<f32>(0.0),vec2<f32>(1.0)));
    let b=sample(clamp(uv-vec2<f32>(px.x,0.0),vec2<f32>(0.0),vec2<f32>(1.0)));
    let d=sample(clamp(uv+vec2<f32>(0.0,px.y),vec2<f32>(0.0),vec2<f32>(1.0)));
    let e=sample(clamp(uv-vec2<f32>(0.0,px.y),vec2<f32>(0.0),vec2<f32>(1.0)));
    return mix(c, max(max(a,b),max(d,e)), params.amount/100.0);
}
"""),
}

SOURCE_FILES = {
    "brightness":"GPUImageBrightnessFilter.java","contrast":"GPUImageContrastFilter.java",
    "saturation":"GPUImageSaturationFilter.java","gamma":"GPUImageGammaFilter.java",
    "exposure":"GPUImageExposureFilter.java","rgb":"GPUImageRGBFilter.java",
    "hue":"GPUImageHueFilter.java","white_balance":"GPUImageWhiteBalanceFilter.java",
    "monochrome":"GPUImageMonochromeFilter.java","false_color":"GPUImageFalseColorFilter.java",
    "invert":"GPUImageColorInvertFilter.java","solarize":"GPUImageSolarizeFilter.java",
    "vibrance":"GPUImageVibranceFilter.java","luminance_threshold":"GPUImageLuminanceThresholdFilter.java",
    "posterize":"GPUImagePosterizeFilter.java","emboss":"GPUImageEmbossFilter.java",
    "halftone":"GPUImageHalftoneFilter.java","crosshatch":"GPUImageCrosshatchFilter.java",
    "sobel":"GPUImageSobelEdgeDetectionFilter.java","sketch":"GPUImageSketchFilter.java",
    "toon":"GPUImageToonFilter.java","box_blur":"GPUImageBoxBlurFilter.java",
    "gaussian_blur":"GPUImageGaussianBlurFilter.java","zoom_blur":"GPUImageZoomBlurFilter.java",
    "swirl":"GPUImageSwirlFilter.java","bulge":"GPUImageBulgeDistortionFilter.java",
    "sphere_refraction":"GPUImageSphereRefractionFilter.java","sepia":"GPUImageSepiaToneFilter.java",
    "levels":"GPUImageLevelsFilter.java","haze":"GPUImageHazeFilter.java",
    "highlight_shadow":"GPUImageHighlightShadowFilter.java","cga":"GPUImageCGAColorspaceFilter.java",
    "laplacian":"GPUImageLaplacianFilter.java","dilation":"GPUImageDilationFilter.java",
    "grayscale":"GPUImageGrayscaleFilter.java","pixelation":"GPUImagePixelationFilter.java",
    "vignette":"GPUImageVignetteFilter.java","sharpen":"GPUImageSharpenFilter.java",
    "color_balance":"GPUImageColorBalanceFilter.java","smooth_toon":"GPUImageSmoothToonFilter.java",
    "bilateral_blur":"GPUImageBilateralBlurFilter.java","transform":"GPUImageTransformFilter.java",
}

CATEGORY_BY_SLUG = {
    "brightness": "颜色校正",
    "contrast": "颜色校正",
    "saturation": "颜色校正",
    "gamma": "颜色校正",
    "exposure": "颜色校正",
    "rgb": "颜色校正",
    "hue": "颜色校正",
    "white_balance": "颜色校正",
    "monochrome": "颜色校正",
    "false_color": "颜色校正",
    "invert": "颜色校正",
    "solarize": "颜色校正",
    "vibrance": "颜色校正",
    "sepia": "颜色校正",
    "levels": "颜色校正",
    "haze": "光效",
    "highlight_shadow": "颜色校正",
    "cga": "风格化",
    "grayscale": "颜色校正",
    "color_balance": "颜色校正",
    "luminance_threshold": "绘制与边缘",
    "posterize": "风格化",
    "emboss": "风格化",
    "halftone": "风格化",
    "crosshatch": "绘制与边缘",
    "sobel": "绘制与边缘",
    "sketch": "绘制与边缘",
    "toon": "风格化",
    "laplacian": "绘制与边缘",
    "dilation": "绘制与边缘",
    "box_blur": "模糊与锐化",
    "gaussian_blur": "模糊与锐化",
    "zoom_blur": "模糊与锐化",
    "bilateral_blur": "模糊与锐化",
    "sharpen": "模糊与锐化",
    "vignette": "光效",
    "pixelation": "风格化",
    "smooth_toon": "风格化",
    "swirl": "镜头与扭曲",
    "bulge": "镜头与扭曲",
    "sphere_refraction": "镜头与扭曲",
    "transform": "镜头与扭曲"
}

def toml_quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)

def build_manifest(slug: str, definition: tuple) -> tuple[str,str]:
    name, description, params, shader = definition
    effect_id = f"gpuimage.{slug.replace('_','-')}"
    category = CATEGORY_BY_SLUG.get(slug, "其他")
    lines = [
        "format = 2", "",
        "[effect]",
        f"id = {toml_quote(effect_id)}",
        f"name = {toml_quote(name)}",
        'kind = "effect"',
        f"category = {toml_quote(category)}",
        f"shelves = [{toml_quote(category)}]",
        f"order = {100 + list(EFFECTS).index(slug)}",
        'intensity = "amount"',
        f"description = {toml_quote(description)}",
        "",
    ]
    for key,label,lo,hi,default,step in params:
        lines.extend([
            "[[param]]",
            f"key = {toml_quote(key)}",
            f"label = {toml_quote(label)}",
            f"min = {lo}",
            f"max = {hi}",
            f"default = {default}",
            f"step = {step}",
            'unit = "%"' if key == "amount" else 'unit = ""',
            "animate = true",
            "",
        ])
    lines.extend(["[wgsl]", 'entry = "effect.wgsl"', ""])
    fixture = """[[probe]]
name = "默认强度保持原始画面"
input = [0.6, 0.3, 0.1, 1.0]
expect = [0.6, 0.3, 0.1, 1.0]
"""
    params_struct = "struct Params { " + ", ".join(f"{key}: f32" for key, *_ in params) + " }\n"
    # CapCraft mixes the filter over the untouched image using the manifest intensity parameter.
    # Keep amount as that master control rather than multiplying it again inside the shader.
    body = shader.strip().replace("params.amount / 100.0", "1.0").replace("params.amount/100.0", "1.0")
    if "params.amount" in body:
        raise SystemExit(f"Unhandled nested intensity reference in GPUImage shader: {slug}")
    return "\n".join(lines), params_struct + body + "\n"

def main() -> None:
    capcraft = Path(os.environ["CAPCRAFT_DIR"]).resolve()
    upstream = Path(os.environ["GPUIMAGE_DIR"]).resolve()
    if not capcraft.is_dir() or not upstream.is_dir():
        raise SystemExit("CAPCRAFT_DIR and GPUIMAGE_DIR must point to checked-out source")
    readme = (upstream / "README.md").read_text(encoding="utf-8")
    if "Apache License, Version 2.0" not in readme:
        raise SystemExit("Pinned GPUImage checkout has no repository-level Apache-2.0 statement")
    src_root = upstream / GPU_SOURCE_DIR
    missing = [v for v in SOURCE_FILES.values() if not (src_root / v).is_file()]
    if missing:
        raise SystemExit("GPUImage reference sources missing: " + ", ".join(missing))

    packages = capcraft / "src/crates/concat-effects/packages"
    packages.mkdir(parents=True, exist_ok=True)
    for slug, definition in EFFECTS.items():
        folder = packages / f"gpuimage.{slug.replace('_','-')}"
        folder.mkdir(parents=True, exist_ok=True)
        manifest, shader = build_manifest(slug, definition)
        (folder / "effect.toml").write_text(manifest, encoding="utf-8")
        (folder / "effect.wgsl").write_text(shader, encoding="utf-8")
        (folder / "fixtures.toml").write_text(
            '[[probe]]\nname = "默认强度保持原始画面"\ninput = [0.6, 0.3, 0.1, 1.0]\nexpect = [0.6, 0.3, 0.1, 1.0]\n',
            encoding="utf-8",
        )

    license_text = readme.split("## License",1)[-1].strip()
    if "Apache License, Version 2.0" not in license_text:
        raise SystemExit("Cannot extract upstream Apache-2.0 licence section")
    (capcraft / LICENSE_FILE).write_text(
        "Apache-2.0 repository licence reference for wasabeef/android-gpuimage.\n"
        "The GPUImage Java/GLSL implementation is not bundled into CapCraft; GPUImage effect names are compatibility references.\n"
        + license_text + "\n",
        encoding="utf-8",
    )
    (capcraft / NOTICE_FILE).write_text(
        "GPUImage-compatible WGSL packages for CapCraft\n"
        f"Reference repository: https://github.com/wasabeef/android-gpuimage/tree/{UPSTREAM_COMMIT}\n"
        "Copyright (C) 2018 CyberAgent, Inc. for the referenced GPUImage project.\n"
        "The effect.wgsl files are clean-room compatibility implementations written for CapCraft's WGSL compositor.\n"
        "The original GPUImage Android Java/GLSL source is not bundled.\n"
        f"All {len(EFFECTS)} packages use CapCraft's native concat-effects renderer and are indexed from packages/ at build time.\n"
        "See LICENSE-GPUIMAGE-REFERENCE.txt for the Apache-2.0 licence reference.\n",
        encoding="utf-8",
    )
    # Fail closed if any package did not produce both a manifest and executable shader.
    for slug in EFFECTS:
        folder = packages / f"gpuimage.{slug.replace('_','-')}"
        manifest = (folder / "effect.toml").read_text(encoding="utf-8")
        shader = (folder / "effect.wgsl").read_text(encoding="utf-8")
        if f'id = "gpuimage.{slug.replace("_","-")}"' not in manifest or "fn effect(uv: vec2<f32>) -> vec4<f32>" not in shader:
            raise SystemExit(f"Incomplete CapCraft GPUImage WGSL package: {slug}")
    print(f"Generated {len(EFFECTS)} GPUImage-compatible native WGSL packages for CapCraft.")
    print("Every package is a distinct catalogue entry with parameter controls, a preview fixture and attribution.")

if __name__ == "__main__":
    main()
