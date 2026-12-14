#!/usr/bin/env python3
"""Port twelve MIT purzOS OFX algorithms into native AM SkSL and CapCraft WGSL packages."""
from __future__ import annotations

import json
import os
import re
import shutil
import tomllib
from pathlib import Path

UPSTREAM = "https://github.com/purzbeats/purzos-ofx"
COMMIT = "a7adb40f5be5c5c26afdfed08de3b5ce6ec4990c"
SOURCES = {
    "pixel-sort": "pixelsort/pixelsort.cpp",
    "bloom": "bloom/bloom.cpp",
    "chromatic-aberration": "chromaticaberration/chromaticaberration.cpp",
    "gradient-map": "gradientmap/gradientmap.cpp",
    "duotone": "duotone/duotone.cpp",
    "halation": "halation/halation.cpp",
    "twirl": "twirl/twirl.cpp",
    "ripple": "ripple/ripple.cpp",
    "fisheye": "fisheye/fisheye.cpp",
    "bulge": "bulge/bulge.cpp",
    "mosaic": "mosaic/mosaic.cpp",
    "posterize": "posterize/posterize.cpp",
}

# Each parameter is key, Chinese label, min, max, default, step.
EFFECTS = [
    {
        "slug":"pixel-sort","name":"局部像素排序","category":"像素与绘制",
        "description":"对邻近像素按亮度排序，提供横向或纵向方向、阈值及反向控制。移动端使用短邻域排序以控制渲染开销。",
        "aliases":["Pixel Sort","像素排序","purzOS OFX"],
        "params":[("direction","排序方向",0,1,0,1),("threshold","亮度阈值",0,1,0.5,0.01),("descending","反向排序",0,1,0,1),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn luma_p(c: vec3<f32>) -> f32 { return dot(c, vec3<f32>(0.299, 0.587, 0.114)); }
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c = sample(uv);
    let axis = select(vec2<f32>(1.0,0.0), vec2<f32>(0.0,1.0), params.direction > 0.5) / frame.size;
    let a = sample(clamp(uv-axis*2.0,vec2<f32>(0.0),vec2<f32>(1.0)));
    let b = sample(clamp(uv-axis,vec2<f32>(0.0),vec2<f32>(1.0)));
    let d = sample(clamp(uv+axis,vec2<f32>(0.0),vec2<f32>(1.0)));
    let e = sample(clamp(uv+axis*2.0,vec2<f32>(0.0),vec2<f32>(1.0)));
    var v = c;
    let lc = luma_p(c.rgb);
    if (lc >= params.threshold) {
        var m0 = a; var m1 = b; var m2 = d; var m3 = e;
        if (luma_p(m0.rgb) > luma_p(m1.rgb)) { let t=m0; m0=m1; m1=t; }
        if (luma_p(m2.rgb) > luma_p(m3.rgb)) { let t=m2; m2=m3; m3=t; }
        if (luma_p(m0.rgb) > luma_p(m2.rgb)) { let t=m0; m0=m2; m2=t; }
        if (luma_p(m1.rgb) > luma_p(m3.rgb)) { let t=m1; m1=m3; m3=t; }
        if (luma_p(m1.rgb) > luma_p(m2.rgb)) { let t=m1; m1=m2; m2=t; }
        v = select(m2, m1, params.descending > 0.5);
    }
    return mix(c, v, clamp(params.blend/100.0,0.0,1.0));
}
""",
        "sksl":r"""
float luma_p(float3 c) { return dot(c, float3(0.299,0.587,0.114)); }
half4 main(float2 coord) {
    float2 axis = (direction > 0.5 ? float2(0.0,1.0) : float2(1.0,0.0));
    half4 c = image.eval(coord);
    half4 a = image.eval(coord-axis*2.0);
    half4 b = image.eval(coord-axis);
    half4 d = image.eval(coord+axis);
    half4 e = image.eval(coord+axis*2.0);
    half4 m0=a,m1=b,m2=d,m3=e;
    if(luma_p(m0.rgb)>luma_p(m1.rgb)){half4 t=m0;m0=m1;m1=t;}
    if(luma_p(m2.rgb)>luma_p(m3.rgb)){half4 t=m2;m2=m3;m3=t;}
    if(luma_p(m0.rgb)>luma_p(m2.rgb)){half4 t=m0;m0=m2;m2=t;}
    if(luma_p(m1.rgb)>luma_p(m3.rgb)){half4 t=m1;m1=m3;m3=t;}
    if(luma_p(m1.rgb)>luma_p(m2.rgb)){half4 t=m1;m1=m2;m2=t;}
    half4 sorted = descending > 0.5 ? m1 : m2;
    half4 v = luma_p(c.rgb)>=threshold ? sorted : c;
    return mix(c,v,clamp(blend,0.0,1.0));
}
""",
    },
    {
        "slug":"bloom","name":"柔光泛光","category":"光效",
        "description":"提取高光区域并向周围扩散，形成可调阈值、半径与强度的柔光泛光。",
        "aliases":["Bloom","辉光","purzOS OFX"],
        "params":[("threshold","高光阈值",0,1,0.6,0.01),("radius","扩散半径",1,80,12,1),("glow_strength","泛光强度",0,4,1,0.01),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv); let r=params.radius/frame.size;
    let offsets=array<vec2<f32>,8>(vec2<f32>(1.0,0.0),vec2<f32>(-1.0,0.0),vec2<f32>(0.0,1.0),vec2<f32>(0.0,-1.0),vec2<f32>(0.707,0.707),vec2<f32>(-0.707,0.707),vec2<f32>(0.707,-0.707),vec2<f32>(-0.707,-0.707));
    var glow=vec3<f32>(0.0);
    for(var i=0;i<8;i=i+1){let s=sample(clamp(uv+offsets[i]*r,vec2<f32>(0.0),vec2<f32>(1.0)));glow+=max(s.rgb-vec3<f32>(params.threshold),vec3<f32>(0.0));}
    let outc=c.rgb+glow*(params.glow_strength/8.0);
    return vec4<f32>(mix(c.rgb,outc,clamp(params.blend/100.0,0.0,1.0)),c.a);
}
""",
        "sksl":r"""
half4 main(float2 coord) {
    half4 c=image.eval(coord); float2 r=float2(radius);
    float3 g=float3(0.0);
    g += max(image.eval(coord+float2(r.x,0)).rgb-float3(threshold),float3(0));
    g += max(image.eval(coord-float2(r.x,0)).rgb-float3(threshold),float3(0));
    g += max(image.eval(coord+float2(0,r.y)).rgb-float3(threshold),float3(0));
    g += max(image.eval(coord-float2(0,r.y)).rgb-float3(threshold),float3(0));
    g += max(image.eval(coord+float2(r.x,r.y)*0.707).rgb-float3(threshold),float3(0));
    g += max(image.eval(coord-float2(r.x,r.y)*0.707).rgb-float3(threshold),float3(0));
    float3 outc=c.rgb+g*(glow_strength*0.25);
    return half4(mix(c.rgb,outc,clamp(blend,0.0,1.0)),c.a);
}
""",
    },
    {
        "slug":"chromatic-aberration","name":"镜头色差","category":"镜头与扭曲",
        "description":"沿画面中心向外分离红蓝通道，边缘色散更明显。",
        "aliases":["Chromatic Aberration","色差","purzOS OFX"],
        "params":[("amount","色散幅度",0,80,14,0.1),("edge_bias","边缘递增",0.2,5,2,0.01),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let c=sample(uv);let d=uv-vec2<f32>(0.5);let k=pow(clamp(length(d)*2.0,0.0,1.0),params.edge_bias)*params.amount;
    let off=d*k/max(frame.size,vec2<f32>(1.0));
    let r=sample(clamp(uv+off,vec2<f32>(0.0),vec2<f32>(1.0))).r;
    let b=sample(clamp(uv-off,vec2<f32>(0.0),vec2<f32>(1.0))).b;
    return mix(c,vec4<f32>(r,c.g,b,c.a),clamp(params.blend/100.0,0.0,1.0));
}
""",
        "sksl":r"""
half4 main(float2 coord) {
    half4 c=image.eval(coord);float2 d=coord-size*0.5;
    float k=pow(clamp(length(d)/max(length(size)*0.5,1.0),0.0,1.0),edge_bias)*amount;
    float2 off=d*k/max(size,float2(1.0));
    half4 r=image.eval(coord+off*max(size.x,size.y));
    half4 b=image.eval(coord-off*max(size.x,size.y));
    return mix(c,half4(r.r,c.g,b.b,c.a),clamp(blend,0.0,1.0));
}
""",
    },
    {
        "slug":"gradient-map","name":"三段渐变映射","category":"颜色校正",
        "description":"按画面亮度将阴影、中间调和高光映射到三段颜色渐变。",
        "aliases":["Gradient Map","渐变映射","purzOS OFX"],
        "params":[("low_r","阴影红色",0,1,0,0.01),("low_g","阴影绿色",0,1,0,0.01),("low_b","阴影蓝色",0,1,0,0.01),("mid_r","中间红色",0,1,0.7,0.01),("mid_g","中间绿色",0,1,0.2,0.01),("mid_b","中间蓝色",0,1,0.5,0.01),("high_r","高光红色",0,1,1,0.01),("high_g","高光绿色",0,1,0.8,0.01),("high_b","高光蓝色",0,1,0.2,0.01),("contrast","亮度对比",0.1,3,1,0.01),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn lum(c:vec3<f32>)->f32{return dot(c,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv:vec2<f32>)->vec4<f32>{
 let c=sample(uv);let l=clamp((lum(c.rgb)-0.5)*params.contrast+0.5,0.0,1.0);
 let low=vec3<f32>(params.low_r,params.low_g,params.low_b);let mid=vec3<f32>(params.mid_r,params.mid_g,params.mid_b);let high=vec3<f32>(params.high_r,params.high_g,params.high_b);
 var mapped=vec3<f32>(0.0);if(l<0.5){mapped=mix(low,mid,l*2.0);}else{mapped=mix(mid,high,(l-0.5)*2.0);}
 return vec4<f32>(mix(c.rgb,mapped,clamp(params.blend/100.0,0.0,1.0)),c.a);
}
""",
        "sksl":r"""
float lum(float3 c){return dot(c,float3(0.299,0.587,0.114));}
half4 main(float2 coord){
 half4 c=image.eval(coord);float l=clamp((lum(c.rgb)-0.5)*contrast+0.5,0.0,1.0);
 float3 lo=float3(low_r,low_g,low_b),mi=float3(mid_r,mid_g,mid_b),hi=float3(high_r,high_g,high_b);
 float3 mapped=l<0.5?mix(lo,mi,l*2.0):mix(mi,hi,(l-0.5)*2.0);
 return half4(mix(c.rgb,mapped,clamp(blend,0.0,1.0)),c.a);
}
""",
    },
    {
        "slug":"duotone","name":"双色油墨","category":"颜色校正",
        "description":"将亮度映射到阴影色与高光色之间，可控制亮度平衡与对比度。",
        "aliases":["Duotone","双色调","purzOS OFX"],
        "params":[("shadow_r","阴影红色",0,1,0,0.01),("shadow_g","阴影绿色",0,1,0,0.01),("shadow_b","阴影蓝色",0,1,0,0.01),("high_r","高光红色",0,1,1,0.01),("high_g","高光绿色",0,1,0.72,0.01),("high_b","高光蓝色",0,1,0.38,0.01),("contrast","对比度",0.1,3,1,0.01),("gamma","亮度平衡",0.2,3,1,0.01),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn lum(c:vec3<f32>)->f32{return dot(c,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv:vec2<f32>)->vec4<f32>{
 let c=sample(uv);let sh=vec3<f32>(params.shadow_r,params.shadow_g,params.shadow_b);let hi=vec3<f32>(params.high_r,params.high_g,params.high_b);
 let l=pow(clamp((lum(c.rgb)-0.5)*params.contrast+0.5,0.0,1.0),1.0/params.gamma);let t=l*l*(3.0-2.0*l);let v=mix(sh,hi,t);
 return vec4<f32>(mix(c.rgb,v,clamp(params.blend/100.0,0.0,1.0)),c.a);
}
""",
        "sksl":r"""
float lum(float3 c){return dot(c,float3(0.299,0.587,0.114));}
half4 main(float2 coord){half4 c=image.eval(coord);float3 sh=float3(shadow_r,shadow_g,shadow_b),hi=float3(high_r,high_g,high_b);float l=pow(clamp((lum(c.rgb)-0.5)*contrast+0.5,0.0,1.0),1.0/gamma);float t=l*l*(3.0-2.0*l);return half4(mix(c.rgb,mix(sh,hi,t),clamp(blend,0.0,1.0)),c.a);}
""",
    },
    {
        "slug":"halation","name":"胶片卤化光晕","category":"光效",
        "description":"提取高亮区域并扩散为带有暖色的胶片光晕。",
        "aliases":["Halation","胶片光晕","purzOS OFX"],
        "params":[("threshold","高光阈值",0,1.5,0.65,0.01),("amount","光晕强度",0,4,0.8,0.01),("radius","光晕半径",1,80,18,1),("warmth","暖色程度",0,1,0.7,0.01),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn effect(uv:vec2<f32>)->vec4<f32>{
 let c=sample(uv);let r=params.radius/frame.size;let dirs=array<vec2<f32>,8>(vec2<f32>(1,0),vec2<f32>(-1,0),vec2<f32>(0,1),vec2<f32>(0,-1),vec2<f32>(0.707,0.707),vec2<f32>(-0.707,0.707),vec2<f32>(0.707,-0.707),vec2<f32>(-0.707,-0.707));
 var glow=vec3<f32>(0.0);for(var i=0;i<8;i=i+1){let s=sample(clamp(uv+dirs[i]*r,vec2<f32>(0),vec2<f32>(1)));glow+=max(s.rgb-vec3<f32>(params.threshold),vec3<f32>(0.0));}
 let tint=mix(vec3<f32>(1.0,0.28,0.08),vec3<f32>(1.0,0.78,0.4),params.warmth);let halo=glow/8.0*params.amount*tint;
 return vec4<f32>(mix(c.rgb,c.rgb+halo,clamp(params.blend/100.0,0.0,1.0)),c.a);
}
""",
        "sksl":r"""
half4 main(float2 coord){half4 c=image.eval(coord);float2 r=float2(radius);float3 g=float3(0);
 g+=max(image.eval(coord+float2(r.x,0)).rgb-float3(threshold),float3(0));g+=max(image.eval(coord-float2(r.x,0)).rgb-float3(threshold),float3(0));
 g+=max(image.eval(coord+float2(0,r.y)).rgb-float3(threshold),float3(0));g+=max(image.eval(coord-float2(0,r.y)).rgb-float3(threshold),float3(0));
 float3 tint=mix(float3(1.0,0.28,0.08),float3(1.0,0.78,0.4),warmth);return half4(mix(c.rgb,c.rgb+g*0.25*amount*tint,clamp(blend,0.0,1.0)),c.a);}
""",
    },
    {
        "slug":"twirl","name":"漩涡旋转","category":"镜头与扭曲",
        "description":"围绕画面中心旋转采样坐标，旋转角度随离中心距离平滑衰减。",
        "aliases":["Twirl","Swirl","purzOS OFX"],
        "params":[("radius","旋涡半径",0.05,1.5,0.5,0.01),("angle","旋转角度",-720,720,180,1),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn effect(uv:vec2<f32>)->vec4<f32>{
 let aspect=frame.size.x/frame.size.y;let q=(uv-vec2<f32>(0.5))*vec2<f32>(aspect,1.0);let r=length(q);let radius=params.radius;
 let t=clamp(1.0-r/max(radius,0.001),0.0,1.0);let a=params.angle*0.017453292519943295*t*t;let cs=cos(a);let sn=sin(a);
 let p=vec2<f32>(q.x*cs-q.y*sn,q.x*sn+q.y*cs)/vec2<f32>(aspect,1.0)+vec2<f32>(0.5);let v=sample(clamp(p,vec2<f32>(0),vec2<f32>(1)));
 return mix(sample(uv),v,clamp(params.blend/100.0,0.0,1.0));
}
""",
        "sksl":r"""
half4 main(float2 coord){float2 uv=coord/size;float2 q=(uv-float2(0.5))*float2(size.x/size.y,1.0);float r=length(q);float t=clamp(1.0-r/max(radius,0.001),0.0,1.0);float a=angle*0.017453292519943295*t*t;float cs=cos(a),sn=sin(a);float2 p=float2(q.x*cs-q.y*sn,q.x*sn+q.y*cs)/float2(size.x/size.y,1.0)+float2(0.5);half4 v=image.eval(clamp(p*size,float2(0),size));return mix(image.eval(coord),v,clamp(blend,0.0,1.0));}
""",
    },
    {
        "slug":"ripple","name":"池塘波纹","category":"镜头与扭曲",
        "description":"从指定中心向外传播正弦位移波，随距离衰减并可按时间循环。",
        "aliases":["Ripple","水波纹","purzOS OFX"],
        "params":[("amplitude","波纹振幅",0,0.16,0.025,0.001),("frequency","波纹密度",1,40,12,0.1),("speed","传播速度",-8,8,1,0.01),("decay","距离衰减",0,6,1,0.01),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn effect(uv:vec2<f32>)->vec4<f32>{
 let d=uv-vec2<f32>(0.5);let r=length(d);let phase=params.frequency*r*6.28318530718-frame.time*params.speed*6.28318530718;
 let disp=params.amplitude*sin(phase)*exp(-params.decay*r);let off=normalize(d+vec2<f32>(0.00001))*disp;
 let v=sample(clamp(uv+off,vec2<f32>(0),vec2<f32>(1)));
 return mix(sample(uv),v,clamp(params.blend/100.0,0.0,1.0));
}
""",
        "sksl":r"""
half4 main(float2 coord){float2 uv=coord/size;float2 d=uv-float2(0.5);float r=length(d);float phase=frequency*r*6.28318530718-time*speed*6.28318530718;float disp=amplitude*sin(phase)*exp(-decay*r);float2 off=normalize(d+float2(0.00001))*disp;half4 v=image.eval(clamp((uv+off)*size,float2(0),size));return mix(image.eval(coord),v,clamp(blend,0.0,1.0));}
""",
    },
    {
        "slug":"fisheye","name":"鱼眼镜头","category":"镜头与扭曲",
        "description":"将图像按半径进行桶形或枕形重映射，可调整畸变和画面放大。",
        "aliases":["Fisheye","鱼眼","purzOS OFX"],
        "params":[("amount","镜头畸变",-0.8,1.8,0.35,0.01),("zoom","画面放大",0.5,2,1,0.01),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn effect(uv:vec2<f32>)->vec4<f32>{let q=(uv-vec2<f32>(0.5))*2.0;let r=dot(q,q);let p=vec2<f32>(0.5)+q*(1.0+params.amount*r)/(2.0*params.zoom);let v=sample(clamp(p,vec2<f32>(0),vec2<f32>(1)));return mix(sample(uv),v,clamp(params.blend/100.0,0.0,1.0));}
""",
        "sksl":r"""
half4 main(float2 coord){float2 uv=coord/size;float2 q=(uv-float2(0.5))*2.0;float r=dot(q,q);float2 p=float2(0.5)+q*(1.0+amount*r)/(2.0*zoom);half4 v=image.eval(clamp(p*size,float2(0),size));return mix(image.eval(coord),v,clamp(blend,0.0,1.0));}
""",
    },
    {
        "slug":"bulge","name":"局部膨胀","category":"镜头与扭曲",
        "description":"在指定中心形成局部放大或收缩的镜头效果。",
        "aliases":["Bulge","膨胀","purzOS OFX"],
        "params":[("center_x","中心横向位置",0,1,0.5,0.001),("center_y","中心纵向位置",0,1,0.5,0.001),("radius","影响半径",0.02,1,0.35,0.01),("strength","膨胀强度",-1,1,0.45,0.01),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn effect(uv:vec2<f32>)->vec4<f32>{let center=vec2<f32>(params.center_x,params.center_y);let d=uv-center;let r=length(d);let t=clamp(1.0-r/max(params.radius,0.001),0.0,1.0);let p=center+d*(1.0-params.strength*t*t);let v=sample(clamp(p,vec2<f32>(0),vec2<f32>(1)));return mix(sample(uv),v,clamp(params.blend/100.0,0.0,1.0));}
""",
        "sksl":r"""
half4 main(float2 coord){float2 uv=coord/size;float2 center=float2(center_x,center_y);float2 d=uv-center;float r=length(d);float t=clamp(1.0-r/max(radius,0.001),0.0,1.0);float2 p=center+d*(1.0-strength*t*t);half4 v=image.eval(clamp(p*size,float2(0),size));return mix(image.eval(coord),v,clamp(blend,0.0,1.0));}
""",
    },
    {
        "slug":"mosaic","name":"几何马赛克","category":"像素与绘制",
        "description":"将图像重采样为规则色块，可选择方形、圆形和菱形网格。",
        "aliases":["Mosaic","马赛克","purzOS OFX"],
        "params":[("cell_size","色块大小",2,80,10,1),("shape","色块形状",0,2,0,1),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn effect(uv:vec2<f32>)->vec4<f32>{let px=uv*frame.size;let size=max(params.cell_size,2.0);let base=floor(px/size)*size;let center=(base+vec2<f32>(size*0.5))/frame.size;let local=fract(px/size)-vec2<f32>(0.5);let inside=select(select(abs(local.x)+abs(local.y)<=0.5,length(local)<=0.5,params.shape<1.5),true,params.shape<0.5);let v=sample(clamp(center,vec2<f32>(0),vec2<f32>(1)));return mix(sample(uv),v,clamp(params.blend/100.0,0.0,1.0)*select(0.0,1.0,inside));}
""",
        "sksl":r"""
half4 main(float2 coord){float2 base=floor(coord/max(cell_size,2.0))*max(cell_size,2.0);float2 center=(base+float2(cell_size*0.5));float2 local=fract(coord/max(cell_size,2.0))-float2(0.5);bool inside=shape<0.5?true:(shape<1.5?length(local)<=0.5:abs(local.x)+abs(local.y)<=0.5);half4 v=image.eval(center);return mix(image.eval(coord),v,clamp(blend,0.0,1.0)*(inside?1.0:0.0));}
""",
    },
    {
        "slug":"posterize","name":"色阶压缩","category":"颜色校正",
        "description":"按通道减少颜色阶数，制作复古硬件和印刷海报效果。",
        "aliases":["Posterize","色调分离","purzOS OFX"],
        "params":[("levels","颜色阶数",2,32,5,1),("dither","抖动强度",0,1,0,0.01),("blend","混合强度",0,100,100,1)],
        "wgsl":r"""
fn hash_p(p:vec2<f32>)->f32{let q=fract(p*vec2<f32>(123.34,456.21));return fract(q.x*q.y*45.32);}
fn effect(uv:vec2<f32>)->vec4<f32>{let c=sample(uv);let n=max(2.0,floor(params.levels));let noise=(hash_p(floor(uv*frame.size))-0.5)*params.dither/n;let q=clamp(floor((c.rgb+vec3<f32>(noise))*(n-1.0)+0.5)/(n-1.0),vec3<f32>(0),vec3<f32>(1));return vec4<f32>(mix(c.rgb,q,clamp(params.blend/100.0,0.0,1.0)),c.a);}
""",
        "sksl":r"""
float hash_p(float2 p){p=fract(p*float2(123.34,456.21));return fract(p.x*p.y*45.32);}
half4 main(float2 coord){half4 c=image.eval(coord);float n=max(2.0,floor(levels));float noise=(hash_p(floor(coord))-0.5)*dither/n;float3 q=clamp(floor((c.rgb+float3(noise))*(n-1.0)+0.5)/(n-1.0),float3(0),float3(1));return mix(c,half4(mix(c.rgb,q,clamp(blend,0.0,1.0)),c.a),1.0);}
""",
    },
]

def quote(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)

def toml_number(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else repr(float(v))

def validate_source(source_root: Path) -> str:
    readme = (source_root / "README.md").read_text(encoding="utf-8")
    license_text = (source_root / "LICENSE").read_text(encoding="utf-8")
    if "64" not in readme or "MIT License" not in license_text:
        raise SystemExit("purzOS 上游或 MIT 许可证校验失败")
    cpp = [p for p in source_root.rglob("*.cpp")]
    if len(cpp) != 64:
        raise SystemExit(f"purzOS 源码项数不匹配：预期 64，实际 {len(cpp)}")
    missing = [v for v in SOURCES.values() if not (source_root / v).is_file()]
    if missing:
        raise SystemExit("缺少上游效果源码：" + ", ".join(missing))
    return license_text

def capcraft_manifest(effect: dict, order: int) -> str:
    slug = effect["slug"]
    lines = [
        "format = 2", "",
        "[effect]",
        # CapCraft built-ins reserve capcraft.*; preserve upstream IDs as aliases.
        f"id = {quote('capcraft.purzos-' + slug)}",
        f"name = {quote(effect['name'])}",
        # CapCraft aliases are stable IDs, never human-readable display labels.
        "aliases = [" + ", ".join(quote(alias) for alias in
            ("purzos." + slug, slug)) + "]",
        "version = 1",
        'kind = "effect"',
        f"category = {quote(effect['category'])}",
        f"order = {order}",
        'intensity = "blend"',
        f"description = {quote(effect['description'])}",
        "",
    ]
    for key,label,lo,hi,default,step in effect["params"]:
        lines += [
            "[[param]]",
            f"key = {quote(key)}",
            f"label = {quote(label)}",
            'type = "float"',
            f"min = {toml_number(lo)}",
            f"max = {toml_number(hi)}",
            f"default = {toml_number(default)}",
            f"step = {toml_number(step)}",
            "animate = true",
            "",
        ]
    lines += ["[wgsl]", 'entry = "effect.wgsl"', 'space = "display"', ""]
    return "\n".join(lines)

def am_json(effect: dict) -> dict:
    slug=effect["slug"]
    params=[]
    for key,label,lo,hi,default,step in effect["params"]:
        params.append({"id":key,"label":label,"type":"float","default":default,"min":lo,"max":hi,"step":step})
    am_categories = {"像素与绘制":"drawing", "光效":"drawing", "镜头与扭曲":"distort", "颜色校正":"color"}
    # The AM SkSL source is a separately maintained native shader, not a WASM wrapper.
    return {
        "id":"purzos-"+slug,
        "name":effect["name"],
        "category":am_categories[effect["category"]],
        "description":effect["description"],
        "aliases":effect["aliases"] + ["MIT", "purzOS OFX"],
        "author":"purzOS contributors",
        "licence":"MIT",
        "source":UPSTREAM,
        "sourceCommit":COMMIT,
        "params":params,
        "sksl":"\n".join(["uniform shader image;","uniform float2 size;","uniform float time;"] + [f"uniform float {p[0]};" for p in effect["params"]] + [effect["sksl"].strip()]),
    }

def main() -> None:
    capcraft=Path(os.environ["CAPCRAFT_DIR"]).resolve()
    absent=Path(os.environ["ABSENTMOTION_DIR"]).resolve()
    source=Path(os.environ["PURZOS_OFX_DIR"]).resolve()
    license_text=validate_source(source)

    # CapCraft: its concat-effects build.rs discovers every package folder,
    # and the Android Effect browser reads this native catalogue.
    packages=capcraft/"src/crates/concat-effects/packages"
    packages.mkdir(parents=True,exist_ok=True)
    # Remove stale output from the two earlier, invalid package namespaces.
    for pattern in ("purzos.*", "capcraft.purzos.*"):
        for stale in packages.glob(pattern):
            if stale.is_dir():
                shutil.rmtree(stale)
    for order,effect in enumerate(EFFECTS, start=900):
        package_id = "capcraft.purzos-" + effect["slug"]
        folder=packages/package_id
        folder.mkdir(parents=True,exist_ok=True)
        manifest=capcraft_manifest(effect,order)
        shader="struct Params { "+", ".join(f"{p[0]}: f32" for p in effect["params"])+" }\n"+effect["wgsl"].strip()+"\n"
        (folder/"effect.toml").write_text(manifest,encoding="utf-8")
        (folder/"effect.wgsl").write_text(shader,encoding="utf-8")
        # Pin the shader at defaults and at both complete parameter bounds.
        # Constant black is invariant for spatial effects. Tone-map effects
        # use black shadow defaults and become white when every stop is maxed.
        max_expect = "[1.0, 1.0, 1.0, 1.0]" if effect["slug"] in {"gradient-map", "duotone"} else "[0.0, 0.0, 0.0, 1.0]"
        fixture = (
            '[[probe]]\nname = "默认值"\nat = "default"\n'
            'input = [0.0, 0.0, 0.0, 1.0]\nexpect = [0.0, 0.0, 0.0, 1.0]\n\n'
            '[[probe]]\nname = "全部参数最小值"\nat = "min"\n'
            'input = [0.0, 0.0, 0.0, 1.0]\nexpect = [0.0, 0.0, 0.0, 1.0]\n\n'
            '[[probe]]\nname = "全部参数最大值"\nat = "max"\n'
            f'input = [0.0, 0.0, 0.0, 1.0]\nexpect = {max_expect}\n\n'
            '[[probe]]\nname = "零混合强度保持原图"\nparams = { blend = 0.0 }\n'
            'input = [0.2, 0.3, 0.4, 1.0]\nexpect = [0.2, 0.3, 0.4, 1.0]\n'
        )
        (folder/"fixtures.toml").write_text(fixture,encoding="utf-8")
        parsed_fixtures=tomllib.loads(fixture)
        probe_bounds={p.get("at", "default") for p in parsed_fixtures["probe"] if not p.get("params")}
        assert {"default", "min", "max"} <= probe_bounds
        assert len(parsed_fixtures["probe"]) >= 4
        parsed=tomllib.loads(manifest)
        assert parsed["effect"]["id"]==package_id
        assert "purzos."+effect["slug"] in parsed["effect"]["aliases"]
        assert parsed["wgsl"]["entry"]=="effect.wgsl"
        assert all(p[0] in shader.split("fn effect")[0] for p in effect["params"])
    
    (capcraft/"LICENSE-PURZOS-MIT.txt").write_text(license_text,encoding="utf-8")
    (capcraft/"PURZOS-OFX-NOTICE.md").write_text(
        f"MIT-licensed effect algorithms ported from {UPSTREAM} at commit {COMMIT}.\n"
        "The original OpenFX binaries and host are not included. Native CapCraft packages are WGSL shaders.\n",
        encoding="utf-8",
    )

    # AbsentMotion: its homegrown EffectCatalog loads indexed JSON + SkSL.
    am_assets=absent/"shared/assets/effects"
    index_path=am_assets/"index.json"
    index=json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(index,list) or not all(isinstance(x,str) for x in index):
        raise SystemExit("AbsentMotion effects/index.json 格式无效")
    for effect in EFFECTS:
        item=am_json(effect)
        key=item["id"]
        (am_assets/(key+".json")).write_text(json.dumps(item,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        if key not in index: index.append(key)
    index_path.write_text(json.dumps(index,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    lic_dir=am_assets/"licenses"
    lic_dir.mkdir(parents=True,exist_ok=True)
    (lic_dir/"PURZOS-MIT.txt").write_text(license_text,encoding="utf-8")
    (am_assets/"PURZOS-OFX-NOTICE.txt").write_text(
        f"MIT-licensed effect algorithms ported into native AbsentMotion SkSL from {UPSTREAM} at commit {COMMIT}.\n"
        "The original OpenFX binaries and host are not included.\n",
        encoding="utf-8",
    )

    # Read back every entry to make the browser inventory deterministic.
    check_index=json.loads(index_path.read_text(encoding="utf-8"))
    for effect in EFFECTS:
        key="purzos-"+effect["slug"]
        item=json.loads((am_assets/(key+".json")).read_text(encoding="utf-8"))
        if key not in check_index or not item.get("sksl") or "half4 main(float2 coord)" not in item["sksl"]:
            raise SystemExit(f"AbsentMotion 原生效果条目校验失败：{key}")
        if len(item["params"]) != len(effect["params"]):
            raise SystemExit(f"AbsentMotion 参数数目不匹配：{key}")

    print(f"已将 {len(EFFECTS)} 个 purzOS MIT 效果分别写入 CapCraft WGSL 原生包和 AbsentMotion SkSL EffectCatalog。")
    print("两套布局均可通过各自的原生效果浏览器发现；实际构建/渲染测试仍由各自 CI 完成。")
    print("上游共 64 个效果，当前此脚本在两套原生引擎中各移植 12 个；剩余 52 个仍未移植。")

if __name__=="__main__":
    main()
