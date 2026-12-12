#!/usr/bin/env python3
"""Generate native AM SkSL and CapCraft WGSL entries for eight Ae clean-room mobile effects."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

PORTS = {
"glass_sphere": {
 "name":"玻璃球面","category":"distort","description":"在指定位置生成带折射、环境光和镜面高光的玻璃球形透镜。",
 "params":[("center_x","中心横向位置",0.5,0,1,0.001),("center_y","中心纵向位置",0.5,0,1,0.001),("radius","球体半径",0.32,0.05,0.8,0.001),("refraction","折射强度",0.35,0,1.5,0.01),("highlight","镜面高光",0.45,0,1,0.01),("blend","混合强度",100,0,100,1)],
 "sksl":"""
float2 p=(uv-float2(center_x,center_y))*float2(size.x/size.y,1.0);
float r=length(p);
if(r>radius) return half4(0.0);
float d=r/max(radius,0.001);
float z=sqrt(max(0.0,1.0-d*d));
float3 n=normalize(float3(p/max(radius,0.001),z));
float3 rv=2.0*refract(float3(0.0,0.0,-1.0),n,refraction);
rv.xy=-rv.xy;
float2 q=clamp((rv.xy+1.0)*0.5,float2(0.0),float2(1.0));
half4 c=sourceAt(q);
float rim=2.5*(1.0-pow(clamp(n.z,0.0,1.0),0.25));
float spec=pow(clamp(dot(normalize(float3(-0.5,0.5,1.0)),n),0.0,1.0),15.0);
c.rgb=clamp(c.rgb+float3(rim*0.25)+float3(0.8)*spec*highlight,0.0,1.0);
half4 original=sourceAt(uv);
return half4(mix(original.rgb,c.rgb,mix*step(r,radius)),mix(original.a,c.a,mix*step(r,radius)));
""",
 "wgsl":"""
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let center = vec2<f32>(params.center_x, params.center_y);
    let p = (uv - center) * vec2<f32>(frame.size.x / frame.size.y, 1.0);
    let r = length(p);
    if (r > params.radius) { return vec4<f32>(0.0); }
    let d = r / max(params.radius, 0.001);
    let z = sqrt(max(0.0, 1.0 - d * d));
    let n = normalize(vec3<f32>(p / max(params.radius, 0.001), z));
    var rv = 2.0 * refract(vec3<f32>(0.0, 0.0, -1.0), n, params.refraction);
    rv = vec3<f32>(-rv.x, -rv.y, rv.z);
    let q = clamp((rv.xy + vec2<f32>(1.0)) * 0.5, vec2<f32>(0.0), vec2<f32>(1.0));
    var c = sample(q);
    let rim = 2.5 * (1.0 - pow(clamp(n.z, 0.0, 1.0), 0.25));
    let spec = pow(clamp(dot(normalize(vec3<f32>(-0.5, 0.5, 1.0)), n), 0.0, 1.0), 15.0);
    c = vec4<f32>(clamp(c.rgb + vec3<f32>(rim * 0.25) + vec3<f32>(0.8) * spec * params.highlight, vec3<f32>(0.0), vec3<f32>(1.0)), c.a);
    return mix(sample(uv), c, params.mix / 100.0);
}
"""
},
"kuwahara": {
 "name":"Kuwahara油画滤镜","category":"drawing","description":"比较局部四个象限的颜色方差，选取最平滑区域形成保边油画笔触。",
 "params":[("radius","笔触半径",2,1,3,1),("blend","混合强度",100,0,100,1)],
 "sksl":"""
int rad=int(clamp(radius,1.0,3.0));
float3 sums[4]; float3 sqs[4]; float counts[4];
for(int k=0;k<4;k++){sums[k]=float3(0.0);sqs[k]=float3(0.0);counts[k]=0.0;}
for(int y=-3;y<=3;y++){for(int x=-3;x<=3;x++){
 if(abs(x)>rad||abs(y)>rad) continue;
 int q=(x>0?1:0)+(y>0?2:0);
 float3 c=sourceAt(clamp(uv+float2(x,y)/size,float2(0.0),float2(1.0))).rgb;
 sums[q]+=c;sqs[q]+=c*c;counts[q]+=1.0;
}}
float best=1e9;float3 chosen=sourceAt(uv).rgb;
for(int k=0;k<4;k++){
 float3 m=sums[k]/max(counts[k],1.0);
 float3 v=abs(sqs[k]/max(counts[k],1.0)-m*m);
 float variance=v.r+v.g+v.b;
 if(variance<best){best=variance;chosen=m;}
}
half4 orig=sourceAt(uv);
return half4(mix(orig.rgb,chosen,blend*0.01),orig.a);
""",
 "wgsl":"""
fn effect(uv: vec2<f32>) -> vec4<f32> {
    let rad = i32(clamp(floor(params.radius + 0.5), 1.0, 3.0));
    var sums = array<vec3<f32>, 4>(vec3<f32>(0.0), vec3<f32>(0.0), vec3<f32>(0.0), vec3<f32>(0.0));
    var sqs = array<vec3<f32>, 4>(vec3<f32>(0.0), vec3<f32>(0.0), vec3<f32>(0.0), vec3<f32>(0.0));
    var counts = array<f32, 4>(0.0,0.0,0.0,0.0);
    for (var y:i32=-3; y<=3; y=y+1) {
        for (var x:i32=-3; x<=3; x=x+1) {
            if (abs(x)>rad || abs(y)>rad) { continue; }
            let q = select(0,1,x>0) + select(0,2,y>0);
            let d = vec2<f32>(f32(x),f32(y)) / frame.size;
            let c = sample(clamp(uv+d,vec2<f32>(0.0),vec2<f32>(1.0))).rgb;
            sums[q] += c; sqs[q] += c*c; counts[q] += 1.0;
        }
    }
    var best = 1.0e9;
    var chosen = sample(uv).rgb;
    for (var k:i32=0; k<4; k=k+1) {
        let n=max(counts[k],1.0);
        let m=sums[k]/n;
        let v=abs(sqs[k]/n-m*m);
        let variance=v.r+v.g+v.b;
        if(variance<best){best=variance;chosen=m;}
    }
    let orig=sample(uv);
    return vec4<f32>(mix(orig.rgb,chosen,params.blend/100.0),orig.a);
}
"""
},
"adaptive_threshold": {
 "name":"局部自适应阈值","category":"drawing","description":"对比局部平均亮度计算黑白阈值，适合扫描线稿与高反差图形。",
 "params":[("radius","局部采样半径",2,1,6,1),("threshold","阈值偏移",0.04,-0.4,0.4,0.001),("softness","边缘柔和度",0.04,0.001,0.3,0.001),("blend","混合强度",100,0,100,1)],
 "sksl":"""
int rad=int(clamp(radius,1.0,6.0));float sum=0.0;float n=0.0;
for(int y=-6;y<=6;y++){for(int x=-6;x<=6;x++){
 if(abs(x)>rad||abs(y)>rad) continue;
 float3 c=sourceAt(clamp(uv+float2(x,y)/size,float2(0.0),float2(1.0))).rgb;
 sum+=dot(c,float3(0.299,0.587,0.114));n+=1.0;
}}
float local=sum/max(n,1.0);float v=sourceAt(uv).r*0.299+sourceAt(uv).g*0.587+sourceAt(uv).b*0.114;
float b=smoothstep(local+threshold-softness,local+threshold+softness,v);
half4 o=sourceAt(uv);return half4(mix(o.rgb,float3(b),blend*0.01),o.a);
""",
 "wgsl":"""
fn lum(c:vec3<f32>)->f32{return dot(c,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv:vec2<f32>)->vec4<f32>{
 let rad=i32(clamp(floor(params.radius+0.5),1.0,6.0));var sum=0.0;var n=0.0;
 for(var y:i32=-6;y<=6;y=y+1){for(var x:i32=-6;x<=6;x=x+1){
  if(abs(x)>rad||abs(y)>rad){continue;}
  let c=sample(clamp(uv+vec2<f32>(f32(x),f32(y))/frame.size,vec2<f32>(0.0),vec2<f32>(1.0)));
  sum+=lum(c.rgb);n+=1.0;
 }}
 let local=sum/max(n,1.0);let o=sample(uv);
 let b=smoothstep(local+params.threshold-params.softness,local+params.threshold+params.softness,lum(o.rgb));
 return vec4<f32>(mix(o.rgb,vec3<f32>(b),params.blend/100.0),o.a);
}
"""
},
"lbp": {
 "name":"局部二值纹理","category":"drawing","description":"比较中心像素与八邻域，生成局部纹理编码或二值轮廓。",
 "params":[("radius","采样半径",1,1,8,0.1),("threshold","比较阈值",0,0,0.3,0.001),("view","显示方式",0,0,2,1),("blend","混合强度",100,0,100,1)],
 "sksl":"""
float c=sourceAt(uv).r*0.299+sourceAt(uv).g*0.587+sourceAt(uv).b*0.114;
float code=0.0;float2 off[8]=float2[8](float2(-1,-1),float2(0,-1),float2(1,-1),float2(1,0),float2(1,1),float2(0,1),float2(-1,1),float2(-1,0));
for(int i=0;i<8;i++){float3 n=sourceAt(clamp(uv+off[i]*radius/size,float2(0.0),float2(1.0))).rgb;float l=dot(n,float3(0.299,0.587,0.114));code+=step(c+threshold,l)*exp2(float(i));}
float v=code/255.0;float m=clamp(floor(view+0.5),0.0,2.0);
float3 outc=m<0.5?float3(v): (m<1.5?float3(step(0.5,v)):float3(fract(v*7.0),fract(v*13.0),fract(v*23.0)));
half4 o=sourceAt(uv);return half4(mix(o.rgb,outc,blend*0.01),o.a);
""",
 "wgsl":"""
fn effect(uv:vec2<f32>)->vec4<f32>{
 let center=sample(uv);let c=dot(center.rgb,vec3<f32>(0.299,0.587,0.114));
 let offs=array<vec2<f32>,8>(vec2<f32>(-1.0,-1.0),vec2<f32>(0.0,-1.0),vec2<f32>(1.0,-1.0),vec2<f32>(1.0,0.0),vec2<f32>(1.0,1.0),vec2<f32>(0.0,1.0),vec2<f32>(-1.0,1.0),vec2<f32>(-1.0,0.0));
 var code=0.0;
 for(var i:i32=0;i<8;i=i+1){let q=sample(clamp(uv+offs[i]*params.radius/frame.size,vec2<f32>(0.0),vec2<f32>(1.0)));let l=dot(q.rgb,vec3<f32>(0.299,0.587,0.114));if(l>c+params.threshold){code+=exp2(f32(i));}}
 let v=code/255.0;let m=floor(params.view+0.5);
 var outc=vec3<f32>(v);
 if(m>0.5&&m<1.5){outc=vec3<f32>(step(0.5,v));}
 if(m>1.5){outc=vec3<f32>(fract(v*7.0),fract(v*13.0),fract(v*23.0));}
 return vec4<f32>(mix(center.rgb,outc,params.blend/100.0),center.a);
}
"""
},
"polka_dot": {
 "name":"波点网屏","category":"drawing","description":"把画面转换为按亮度变化大小的规则圆点网屏。",
 "params":[("cell_size","网格间距",12,3,64,1),("dot_scale","圆点大小",0.9,0.1,1,0.01),("angle","网格角度",0,-180,180,1),("contrast","点阵对比度",1.2,0.2,3,0.01),("blend","混合强度",100,0,100,1)],
 "sksl":"""
float a=angle*0.017453292519943295;float2 px=uv*size;
float2 rot=float2(cos(a)*px.x-sin(a)*px.y,sin(a)*px.x+cos(a)*px.y)/cell_size;
float2 cell=floor(rot);float2 f=fract(rot)-0.5;
float2 centerPx=float2(cos(a)*(cell.x+0.5)+sin(a)*(cell.y+0.5),-sin(a)*(cell.x+0.5)+cos(a)*(cell.y+0.5))*cell_size;
float2 cuv=clamp(centerPx/size,float2(0.0),float2(1.0));
half4 sampleColor=sourceAt(cuv);float lum=dot(sampleColor.rgb,float3(0.299,0.587,0.114));
float radius=sqrt(max(0.0,1.0-lum))*0.62*dot_scale*contrast;
float dotv=1.0-smoothstep(radius-0.04,radius+0.04,length(f));
half4 orig=sourceAt(uv);return half4(mix(orig.rgb,mix(float3(1.0),sampleColor.rgb,dotv),blend*0.01),orig.a);
""",
 "wgsl":"""
fn effect(uv:vec2<f32>)->vec4<f32>{
 let a=params.angle*0.017453292519943295;let cs=cos(a);let sn=sin(a);
 let px=uv*frame.size;let q=vec2<f32>(cs*px.x-sn*px.y,sn*px.x+cs*px.y)/params.cell_size;
 let cell=floor(q);let f=fract(q)-vec2<f32>(0.5);
 let centerPx=vec2<f32>(cs*(cell.x+0.5)+sn*(cell.y+0.5),-sn*(cell.x+0.5)+cs*(cell.y+0.5))*params.cell_size;
 let c=sample(clamp(centerPx/frame.size,vec2<f32>(0.0),vec2<f32>(1.0)));
 let lum=dot(c.rgb,vec3<f32>(0.299,0.587,0.114));
 let radius=sqrt(max(0.0,1.0-lum))*0.62*params.dot_scale*params.contrast;
 let dotv=1.0-smoothstep(radius-0.04,radius+0.04,length(f));
 let orig=sample(uv);
 return vec4<f32>(mix(orig.rgb,mix(vec3<f32>(1.0),c.rgb,dotv),params.blend/100.0),orig.a);
}
"""
},
"perlin": {
 "name":"程序化云雾纹理","category":"procedural","description":"生成多层平滑随机噪声，可制作云雾、石纹和抽象纹理。",
 "params":[("scale","纹理尺度",5,1,32,0.1),("octaves","细节层数",3,1,5,1),("seed","随机种子",23,0,1000,1),("amount","纹理强度",0.55,0,1,0.01),("blend","混合强度",65,0,100,1)],
 "sksl":"""
float hash2(float2 p){p=fract(p*float2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float valueNoise(float2 p){float2 i=floor(p);float2 f=fract(p);f=f*f*(3.0-2.0*f);float a=hash2(i+seed);float b=hash2(i+float2(1,0)+seed);float c=hash2(i+float2(0,1)+seed);float d=hash2(i+float2(1,1)+seed);return mix(mix(a,b,f.x),mix(c,d,f.x),f.y);}
float2 p=uv*scale;float n=0.0;float amp=0.5;float freq=1.0;
for(int i=0;i<5;i++){if(float(i)>=octaves) break;n+=valueNoise(p*freq)*amp;freq*=2.0;amp*=0.5;}
float v=clamp(n*2.0,0.0,1.0);half4 orig=sourceAt(uv);half4 outc=half4(float3(v),orig.a);return half4(mix(orig.rgb,mix(orig.rgb,outc.rgb,amount),blend*0.01),orig.a);
""",
 "wgsl":"""
fn hashNoise2(p0:vec2<f32>,seed:f32)->f32{var p=fract(p0*vec2<f32>(123.34,456.21));p+=dot(p,p+vec2<f32>(45.32+seed));return fract(p.x*p.y);}
fn valueNoise2(p:vec2<f32>,seed:f32)->f32{let i=floor(p);var f=fract(p);f=f*f*(vec2<f32>(3.0)-2.0*f);let a=hashNoise2(i,seed);let b=hashNoise2(i+vec2<f32>(1.0,0.0),seed);let c=hashNoise2(i+vec2<f32>(0.0,1.0),seed);let d=hashNoise2(i+vec2<f32>(1.0,1.0),seed);return mix(mix(a,b,f.x),mix(c,d,f.x),f.y);}
fn effect(uv:vec2<f32>)->vec4<f32>{
 let p=uv*params.scale;var n=0.0;var amp=0.5;var freq=1.0;
 for(var i:i32=0;i<5;i=i+1){if(f32(i)>=params.octaves){break;}n+=valueNoise2(p*freq,params.seed)*amp;freq*=2.0;amp*=0.5;}
 let v=clamp(n*2.0,0.0,1.0);let orig=sample(uv);return vec4<f32>(mix(orig.rgb,mix(orig.rgb,vec3<f32>(v),params.amount),params.blend/100.0),orig.a);
}
"""
},
"threshold_sketch": {
 "name":"阈值素描","category":"drawing","description":"通过亮度梯度提取边缘并转换为黑白素描线稿。",
 "params":[("threshold","边缘阈值",0.12,0.001,1,0.001),("strength","线条强度",1.4,0.1,4,0.01),("invert","反相线稿",0,0,1,1),("blend","混合强度",100,0,100,1)],
 "sksl":"""
float lum(float2 p){return dot(sourceAt(clamp(p,float2(0.0),float2(1.0))).rgb,float3(0.299,0.587,0.114));}
float2 px=1.0/size;
float tl=lum(uv+px*float2(-1,1));float t=lum(uv+px*float2(0,1));float tr=lum(uv+px);
float l=lum(uv-px*float2(1,0));float r=lum(uv+px*float2(1,0));
float bl=lum(uv-px);float b=lum(uv-px*float2(0,1));float br=lum(uv+px*float2(1,-1));
float gx=-tl-2.0*l-bl+tr+2.0*r+br;float gy=-bl-2.0*b-br+tl+2.0*t+tr;
float e=clamp(length(float2(gx,gy))*strength,0.0,1.0);float v=1.0-step(threshold,e);
v=mix(v,1.0-v,step(0.5,invert));half4 orig=sourceAt(uv);return half4(mix(orig.rgb,float3(v),blend*0.01),orig.a);
""",
 "wgsl":"""
fn lumSketch(p:vec2<f32>)->f32{return dot(sample(clamp(p,vec2<f32>(0.0),vec2<f32>(1.0))).rgb,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv:vec2<f32>)->vec4<f32>{
 let px=vec2<f32>(1.0)/frame.size;
 let tl=lumSketch(uv+px*vec2<f32>(-1.0,1.0));let t=lumSketch(uv+px*vec2<f32>(0.0,1.0));let tr=lumSketch(uv+px);
 let l=lumSketch(uv-px*vec2<f32>(1.0,0.0));let r=lumSketch(uv+px*vec2<f32>(1.0,0.0));
 let bl=lumSketch(uv-px);let b=lumSketch(uv-px*vec2<f32>(0.0,1.0));let br=lumSketch(uv+px*vec2<f32>(1.0,-1.0));
 let gx=-tl-2.0*l-bl+tr+2.0*r+br;let gy=-bl-2.0*b-br+tl+2.0*t+tr;
 var v=1.0-step(params.threshold,length(vec2<f32>(gx,gy))*params.strength);
 v=mix(v,1.0-v,step(0.5,params.invert));let orig=sample(uv);
 return vec4<f32>(mix(orig.rgb,vec3<f32>(v),params.blend/100.0),orig.a);
}
"""
},
"tilt_shift": {
 "name":"移轴景深","category":"blur","description":"保留横向焦平面清晰度，并对上下区域施加渐变模糊和色彩增强。",
 "params":[("focus_y","焦平面位置",0.5,0,1,0.001),("band","清晰带宽",0.25,0.02,0.8,0.01),("softness","过渡柔和度",0.25,0.01,0.8,0.01),("blur_radius","模糊半径",10,1,40,0.1),("saturation","饱和增强",1.2,0,2,0.01),("blend","混合强度",100,0,100,1)],
 "sksl":"""
float d=max(0.0,abs(uv.y-focus_y)-band*0.5);float blur=clamp(d/max(softness,0.001),0.0,1.0);
float2 px=blur_radius/size;float4 acc=float4(0.0);float total=0.0;
for(int y=-2;y<=2;y++){for(int x=-2;x<=2;x++){float w=exp(-0.5*float(x*x+y*y));acc+=sourceAt(clamp(uv+float2(x,y)*px*0.5,float2(0.0),float2(1.0)))*w;total+=w;}}
float4 blurred=acc/max(total,0.001);float4 orig=sourceAt(uv);float4 c=mix(orig,blurred,blur);
float lum=dot(c.rgb,float3(0.299,0.587,0.114));c.rgb=mix(float3(lum),c.rgb,saturation);return half4(mix(orig.rgb,c.rgb,blend*0.01),orig.a);
""",
 "wgsl":"""
fn lumTilt(c:vec3<f32>)->f32{return dot(c,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv:vec2<f32>)->vec4<f32>{
 let d=max(0.0,abs(uv.y-params.focus_y)-params.band*0.5);let amount=clamp(d/max(params.softness,0.001),0.0,1.0);
 let px=params.blur_radius/frame.size;var acc=vec4<f32>(0.0);var total=0.0;
 for(var y:i32=-2;y<=2;y=y+1){for(var x:i32=-2;x<=2;x=x+1){let w=exp(-0.5*f32(x*x+y*y));acc+=sample(clamp(uv+vec2<f32>(f32(x),f32(y))*px*0.5,vec2<f32>(0.0),vec2<f32>(1.0)))*w;total+=w;}}
 let orig=sample(uv);var c=mix(orig,acc/max(total,0.001),amount);c=vec4<f32>(mix(vec3<f32>(lumTilt(c.rgb)),c.rgb,params.saturation),c.a);
 return vec4<f32>(mix(orig.rgb,c.rgb,params.blend/100.0),orig.a);
}
"""
}
}

def make_definition(key: str, data: dict) -> dict:
    params=[]
    for pid,label,default,lo,hi,step in data["params"]:
        params.append({"id":pid,"label":label,"type":"float","default":default,"min":lo,"max":hi,"step":step})
    shader=f"""// AE_MOBILE_PORT_V1: independent renderer; no third-party binaries or shaders embedded.
uniform shader image;
uniform float2 size;
uniform float time;
{chr(10).join('uniform float '+p['id']+';' for p in params)}
half4 sourceAt(float2 p) {{ return image.eval(p * size); }}
half4 main(float2 coord) {{
    float2 uv=coord/size;
{data['sksl']}
}}
"""
    return {
        "id":"ae-mobile-"+key,
        "name":data["name"],
        "category":data["category"],
        "description":data["description"],
        "aliases":[key,"Ae Mobile Effects"],
        "author":"Ae mobile effects",
        "licence":"Independent implementation",
        "source":"Qianqian442/EffectCraft-AI-Build",
        "params":params,
        "sksl":shader,
    }

def toml_quote(value:str)->str:
    return json.dumps(value,ensure_ascii=False)

def make_capcraft_package(key:str,data:dict,order:int)->tuple[str,str]:
    lines=[
        "format = 2","",
        "[effect]",
        f"id = {toml_quote('ae.mobile.'+key)}",
        f"name = {toml_quote(data['name'])}",
        "version = 1",
        'kind = "effect"',
        f"category = {toml_quote(data['category'])}",
        f"order = {order}",
        f"description = {toml_quote(data['description'])}",
        "","[wgsl]",'entry = "effect.wgsl"','space = "display"',"",
    ]
    for pid,label,default,lo,hi,step in data["params"]:
        lines += ["","[[param]]",f"key = {toml_quote(pid)}",f"label = {toml_quote(label)}",'type = "float"',
                  f"min = {lo}",f"max = {hi}",f"default = {default}",f"step = {step}","animate = true"]
    # Reorder wgsl header after the parameter tables: TOML's [wgsl] applies only after its declaration.
    lines.remove("")
    # Make the effect shader section the last table; package parser reads it after [[param]] arrays.
    lines=[x for x in lines if x not in ("[wgsl]",'entry = "effect.wgsl"','space = "display"')]
    lines += ["","[wgsl]",'entry = "effect.wgsl"','space = "display"',""]

    return "\n".join(lines),data["wgsl"].strip()+"\n"

def main()->None:
    am=Path(os.environ["ABSENTMOTION_DIR"]).resolve()
    cap=Path(os.environ["CAPCRAFT_DIR"]).resolve()
    assets=am/"shared/assets/effects"
    index_path=assets/"index.json"
    index=json.loads(index_path.read_text(encoding="utf-8"))
    license_dir=assets/"licenses";license_dir.mkdir(parents=True,exist_ok=True)
    (assets/"AE-MOBILE-EFFECTS-NOTICE.txt").write_text(
        "Eight additional Ae-authored mobile effect renderers. They are independent implementations, not copied GPUImage binaries or shaders.\n",
        encoding="utf-8")
    packages=cap/"src/crates/concat-effects/packages"
    for i,(key,data) in enumerate(PORTS.items(),start=940):
        definition=make_definition(key,data)
        file=assets/f"ae-mobile-{key}.json"
        file.write_text(json.dumps(definition,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        if definition["id"] not in index:index.append(definition["id"])
        manifest,shader=make_capcraft_package(key,data,i)
        folder=packages/f"ae-mobile-{key}";folder.mkdir(parents=True,exist_ok=True)
        (folder/"effect.toml").write_text(manifest,encoding="utf-8")
        (folder/"effect.wgsl").write_text(shader,encoding="utf-8")
    index_path.write_text(json.dumps(index,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    print(f"Generated and indexed {len(PORTS)} additional Ae-authored effects in AM and CapCraft.")
    print("SkSL/Naga render validation is required before phone-ready status.")

if __name__=="__main__":
    main()
