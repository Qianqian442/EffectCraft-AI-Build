#!/usr/bin/env python3
"""Add eight clean-room GPUImage-family shaders to the native AM and CapCraft catalogues.

Glass Sphere and Kuwahara are based on publicly documented GPUImage filter behaviour.
The remaining six are independent Ae shader implementations. No upstream Java/GLSL
source or binaries are copied into either native layout.
"""
from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path

UPSTREAM = "https://github.com/wasabeef/android-gpuimage"
UPSTREAM_COMMIT = "ceea576ec931c2968431ad46f1fb2e6d68a542e2"

EFFECTS = [
{
"slug":"glass-sphere","name":"玻璃球面","category":"扭曲","am_category":"distort",
"description":"在指定位置生成带有折射和镜面高光的玻璃球形透镜。",
"params":[("center_x","中心横向位置",0,1,.5,.001),("center_y","中心纵向位置",0,1,.5,.001),("radius","球体半径",.05,.8,.32,.001),("refraction","折射强度",0,1.5,.35,.01),("highlight","镜面高光",0,1,.45,.01),("blend","混合强度",0,100,100,1)],
"wgsl":r"""
fn effect(uv:vec2<f32>)->vec4<f32>{
 let c=sample(uv);let center=vec2<f32>(params.center_x,params.center_y);let radius=params.radius;
 let q=(uv-center)/max(radius,0.001);let r2=dot(q,q);if(r2>=1.0){return c;}
 let z=sqrt(max(1.0-r2,0.04));let bend=(1.0/z-1.0)*params.refraction*radius*0.22;
 let v=sample(clamp(uv-q*bend,vec2<f32>(0.0),vec2<f32>(1.0)));
 let spot=length(q-vec2<f32>(-0.38,-0.42));let shine=pow(clamp((0.24-spot)/0.24,0.0,1.0),2.0)*params.highlight;
 let edge=clamp((1.0-r2)/0.18,0.0,1.0);let glass=v.rgb*(1.0+0.12*(1.0-z))+vec3<f32>(shine);
 return vec4<f32>(mix(c.rgb, mix(c.rgb,glass,edge),clamp(params.blend/100.0,0.0,1.0)),c.a);
}
""",
"sksl":r"""
half4 main(float2 coord){half4 c=image.eval(coord);float2 center=float2(center_x,center_y)*size;float radius_px=max(0.05,min(size.x,size.y)*radius);float2 q=(coord-center)/max(radius_px,1.0);float r2=dot(q,q);if(r2>=1.0)return c;float z=sqrt(max(1.0-r2,0.04));float bend=(1.0/z-1.0)*refraction*radius*0.22;half4 v=image.eval(clamp(coord-q*bend,float2(0),size));float shine=pow(clamp((0.24-length(q-float2(-0.38,-0.42)))/0.24,0.0,1.0),2.0)*highlight;float edge=clamp((1.0-r2)/0.18,0.0,1.0);float3 glass=v.rgb*(1.0+0.12*(1.0-z))+float3(shine);return half4(mix(c.rgb,mix(c.rgb,glass,edge),clamp(blend,0.0,1.0)),c.a);}
"""
},
{
"slug":"kuwahara","name":"区域方差油画","category":"风格化","am_category":"drawing",
"description":"比较四个邻近区域的亮度方差，以纹理变化较少的区域均值形成油画笔触。",
"params":[("radius","笔触半径",1,3,2,1),("blend","混合强度",0,100,100,1)],
"wgsl":r"""
fn lum_k(c:vec3<f32>)->f32{return dot(c,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv:vec2<f32>)->vec4<f32>{
 let r=i32(params.radius);let c=sample(uv);var best=vec4<f32>(0.0);var best_var=1e20;
 for(var q=0;q<4;q=q+1){var sum=vec4<f32>(0.0);var sy=0.0;var sy2=0.0;var n=0.0;
  for(var y=-3;y<=3;y=y+1){for(var x=-3;x<=3;x=x+1){
   let ok=abs(x)<=r&&abs(y)<=r&&(select(x<=0,x>=0,(q%2)==1))&&(select(y<=0,y>=0,(q/2)==1));
   if(ok){let p=sample(clamp(uv+vec2<f32>(f32(x),f32(y))/frame.size,vec2<f32>(0),vec2<f32>(1)));let l=lum_k(p.rgb);sum+=p;sy+=l;sy2+=l*l;n+=1.0;}
  }}
  let m=sy/max(n,1.0);let v=max(sy2/max(n,1.0)-m*m,0.0);if(v<best_var){best_var=v;best=sum/max(n,1.0);}
 }
 return mix(c,best,clamp(params.blend/100.0,0.0,1.0));
}
""",
"sksl":r"""
float lum_k(float3 c){return dot(c,float3(0.299,0.587,0.114));}
half4 main(float2 coord){half4 c=image.eval(coord);int r=int(clamp(floor(radius),1.0,3.0));float bestv=1e20;float4 best=float4(0);
for(int q=0;q<4;q++){float4 sum=float4(0);float sy=0,sy2=0,n=0;
for(int y=-3;y<=3;y++){for(int x=-3;x<=3;x++){bool ok=abs(x)<=r&&abs(y)<=r&&((q%2==1)?x>=0:x<=0)&&((q/2==1)?y>=0:y<=0);if(ok){float4 p=image.eval(clamp(coord+float2(x,y),float2(0),size));float l=lum_k(p.rgb);sum+=p;sy+=l;sy2+=l*l;n+=1;}}}
float m=sy/max(n,1.0);float v=max(sy2/max(n,1.0)-m*m,0.0);if(v<bestv){bestv=v;best=sum/max(n,1.0);}}
return half4(mix(c.rgb,best.rgb,clamp(blend,0.0,1.0)),c.a);}
"""
},
{
"slug":"adaptive-threshold","name":"局部自适应阈值","category":"绘制与边缘","am_category":"drawing",
"description":"根据周围局部亮度自动调整黑白分界，适合扫描线稿和高反差图形。",
"params":[("radius","局部采样半径",1,6,2,1),("threshold","阈值偏移",-.4,.4,.04,.001),("softness","边缘柔和度",.001,.3,.04,.001),("blend","混合强度",0,100,100,1)],
"wgsl":r"""
fn lum_a(c:vec3<f32>)->f32{return dot(c,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv:vec2<f32>)->vec4<f32>{let c=sample(uv);let r=params.radius;var total=0.0;var n=0.0;
for(var y=-6;y<=6;y=y+1){for(var x=-6;x<=6;x=x+1){if(abs(f32(x))<=r&&abs(f32(y))<=r){total+=lum_a(sample(clamp(uv+vec2<f32>(f32(x),f32(y))/frame.size,vec2<f32>(0),vec2<f32>(1))).rgb);n+=1.0;}}}
let v=lum_a(c.rgb)-total/max(n,1.0)-params.threshold;let bw=smoothstep(-params.softness,params.softness,v);return vec4<f32>(mix(c.rgb,vec3<f32>(bw),clamp(params.blend/100.0,0.0,1.0)),c.a);}
""",
"sksl":r"""
float lum_a(float3 c){return dot(c,float3(0.299,0.587,0.114));}
half4 main(float2 coord){half4 c=image.eval(coord);float total=0,n=0;int r=int(clamp(floor(radius),1.0,6.0));
for(int y=-6;y<=6;y++){for(int x=-6;x<=6;x++){if(abs(x)<=r&&abs(y)<=r){total+=lum_a(image.eval(clamp(coord+float2(x,y),float2(0),size)).rgb);n+=1;}}}
float v=lum_a(c.rgb)-total/max(n,1.0)-threshold;float bw=smoothstep(-softness,softness,v);return half4(mix(c.rgb,float3(bw),clamp(blend,0.0,1.0)),c.a);}
"""
},
{
"slug":"local-binary-pattern","name":"局部二值纹理","category":"绘制与边缘","am_category":"drawing",
"description":"比较中心像素与八邻域，生成局部纹理编码，可显示编码灰度或彩色分区。",
"params":[("radius","采样半径",1,8,1,1),("threshold","比较阈值",0,.3,0,.001),("view","显示方式",0,2,0,1),("blend","混合强度",0,100,100,1)],
"wgsl":r"""
fn lum_l(c:vec3<f32>)->f32{return dot(c,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv:vec2<f32>)->vec4<f32>{let c=sample(uv);let o=array<vec2<f32>,8>(vec2<f32>(-1,-1),vec2<f32>(0,-1),vec2<f32>(1,-1),vec2<f32>(1,0),vec2<f32>(1,1),vec2<f32>(0,1),vec2<f32>(-1,1),vec2<f32>(-1,0));let center=lum_l(c.rgb);var code=0.0;
for(var i=0;i<8;i=i+1){let l=lum_l(sample(clamp(uv+o[i]*params.radius/frame.size,vec2<f32>(0),vec2<f32>(1))).rgb);if(l>=center+params.threshold){code+=exp2(f32(i));}}
let v=code/255.0;var rgb=vec3<f32>(v);if(params.view>0.5&&params.view<1.5){let b=select(0.0,1.0,code>0.0&&code<255.0);rgb=vec3<f32>(b);}else if(params.view>=1.5){rgb=vec3<f32>(v,(1.0-v)*0.65,0.35+v*0.65);}
return vec4<f32>(mix(c.rgb,rgb,clamp(params.blend/100.0,0.0,1.0)),c.a);}
""",
"sksl":r"""
float lum_l(float3 c){return dot(c,float3(0.299,0.587,0.114));}
half4 main(float2 coord){half4 c=image.eval(coord);float center=lum_l(c.rgb);float r=radius;float2 off[8]=float2[8](float2(-1,-1),float2(0,-1),float2(1,-1),float2(1,0),float2(1,1),float2(0,1),float2(-1,1),float2(-1,0));float code=0;
for(int i=0;i<8;i++){float l=lum_l(image.eval(clamp(coord+off[i]*r,float2(0),size)).rgb);if(l>=center+threshold)code+=pow(2.0,float(i));}
float v=code/255.0;float3 rgb=float3(v);if(view>0.5&&view<1.5){float b=(code>0.0&&code<255.0)?1.0:0.0;rgb=float3(b);}else if(view>=1.5){rgb=float3(v,(1.0-v)*0.65,0.35+v*0.65);}
return half4(mix(c.rgb,rgb,clamp(blend,0.0,1.0)),c.a);}
"""
},
{
"slug":"polka-dot","name":"波点网屏","category":"风格化","am_category":"drawing",
"description":"按画面亮度绘制规则圆点网屏，可调整网格密度、角度和圆点大小。",
"params":[("cell_size","网格间距",3,64,12,1),("dot_scale","圆点大小",.1,1,.9,.01),("angle","网格角度",-180,180,0,1),("contrast","点阵对比度",.2,3,1.2,.01),("blend","混合强度",0,100,100,1)],
"wgsl":r"""
fn lum_d(c:vec3<f32>)->f32{return dot(c,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv:vec2<f32>)->vec4<f32>{let c=sample(uv);let a=params.angle*0.017453292519943295;let cs=cos(a);let sn=sin(a);let p=uv*frame.size;let rx=cs*p.x-sn*p.y;let ry=sn*p.x+cs*p.y;let cell=max(params.cell_size,3.0);let cx=floor(rx/cell)*cell+cell*.5;let cy=floor(ry/cell)*cell+cell*.5;let sx=cs*cx+sn*cy;let sy=-sn*cx+cs*cy;let v=sample(clamp(vec2<f32>(sx,sy)/frame.size,vec2<f32>(0),vec2<f32>(1)));let r=sqrt(1.0-pow(lum_d(v.rgb),params.contrast))*cell*.5*params.dot_scale;let dist=length(vec2<f32>(rx-cx,ry-cy));let inside=clamp(r-dist+.75,0.0,1.0);return vec4<f32>(mix(c.rgb,v.rgb*inside,clamp(params.blend/100.0,0.0,1.0)),c.a);}
""",
"sksl":r"""
float lum_d(float3 c){return dot(c,float3(0.299,0.587,0.114));}
half4 main(float2 coord){half4 c=image.eval(coord);float a=angle*0.017453292519943295;float cs=cos(a),sn=sin(a);float rx=cs*coord.x-sn*coord.y,ry=sn*coord.x+cs*coord.y;float cell=max(cell_size,3.0);float cx=floor(rx/cell)*cell+cell*.5,cy=floor(ry/cell)*cell+cell*.5;float sx=cs*cx+sn*cy,sy=-sn*cx+cs*cy;half4 v=image.eval(clamp(float2(sx,sy),float2(0),size));float r=sqrt(1.0-pow(lum_d(v.rgb),contrast))*cell*.5*dot_scale;float inside=clamp(r-length(float2(rx-cx,ry-cy))+.75,0.0,1.0);return half4(mix(c.rgb,v.rgb*inside,clamp(blend,0.0,1.0)),c.a);}
"""
},
{
"slug":"perlin-noise","name":"程序化云雾纹理","category":"纹理生成","am_category":"procedural",
"description":"生成多层平滑随机纹理，可用于云雾、石纹和抽象背景。",
"params":[("scale","纹理尺度",1,32,5,.1),("octaves","细节层数",1,5,3,1),("seed","随机种子",0,1000,23,1),("amount","纹理强度",0,1,.55,.01),("low_r","暗部红色",0,1,.04,.01),("low_g","暗部绿色",0,1,.08,.01),("low_b","暗部蓝色",0,1,.18,.01),("high_r","亮部红色",0,1,.9,.01),("high_g","亮部绿色",0,1,.72,.01),("high_b","亮部蓝色",0,1,.46,.01),("blend","混合强度",0,100,65,1)],
"wgsl":r"""
fn hash_n(p:vec2<f32>,seed:f32)->f32{let q=fract(p*vec2<f32>(123.34,456.21)+seed);return fract(q.x*q.y*(q.x+q.y+45.32));}
fn noise_n(p:vec2<f32>,seed:f32)->f32{let i=floor(p);let f=fract(p);let u=f*f*(3.0-2.0*f);let a=hash_n(i,seed);let b=hash_n(i+vec2<f32>(1,0),seed);let c=hash_n(i+vec2<f32>(0,1),seed);let d=hash_n(i+vec2<f32>(1,1),seed);return mix(mix(a,b,u.x),mix(c,d,u.x),u.y);}
fn effect(uv:vec2<f32>)->vec4<f32>{let c=sample(uv);var n=0.0;var amp=.5;var freq=1.0;var norm=0.0;for(var i=0;i<5;i=i+1){if(f32(i)<params.octaves){n+=noise_n(uv*params.scale*freq,params.seed+f32(i)*101.0)*amp;norm+=amp;amp*=.5;freq*=2.0;}}n=n/max(norm,.001);let low=vec3<f32>(params.low_r,params.low_g,params.low_b);let high=vec3<f32>(params.high_r,params.high_g,params.high_b);let tint=mix(low,high,n);let rgb=mix(c.rgb,tint,params.amount*params.blend/100.0);return vec4<f32>(rgb,c.a);}
""",
"sksl":r"""
float hash_n(float2 p,float seed){p=fract(p*float2(123.34,456.21)+seed);return fract(p.x*p.y*(p.x+p.y+45.32));}
float noise_n(float2 p,float seed){float2 i=floor(p),f=fract(p),u=f*f*(3.0-2.0*f);float a=hash_n(i,seed),b=hash_n(i+float2(1,0),seed),c=hash_n(i+float2(0,1),seed),d=hash_n(i+float2(1,1),seed);return mix(mix(a,b,u.x),mix(c,d,u.x),u.y);}
half4 main(float2 coord){half4 c=image.eval(coord);float2 uv=coord/size;float n=0,amp=.5,freq=1,norm=0;for(int i=0;i<5;i++){if(float(i)<octaves){n+=noise_n(uv*scale*freq,seed+float(i)*101.0)*amp;norm+=amp;amp*=.5;freq*=2.0;}}n/=max(norm,.001);float3 lo=float3(low_r,low_g,low_b),hi=float3(high_r,high_g,high_b);float3 tint=mix(lo,hi,n);return half4(mix(c.rgb,tint,amount*blend),c.a);}
"""
},
{
"slug":"threshold-sketch","name":"阈值素描","category":"绘制与边缘","am_category":"drawing",
"description":"使用亮度梯度提取边缘并生成黑白素描线稿，可调整阈值和线条强度。",
"params":[("threshold","边缘阈值",.001,1,.12,.001),("strength","线条强度",.1,4,1.4,.01),("invert","反相线稿",0,1,0,1),("blend","混合强度",0,100,100,1)],
"wgsl":r"""
fn lum_s(c:vec3<f32>)->f32{return dot(c,vec3<f32>(0.299,0.587,0.114));}
fn effect(uv:vec2<f32>)->vec4<f32>{let c=sample(uv);let px=1.0/frame.size;let a=lum_s(sample(uv+px*vec2<f32>(-1,1)).rgb);let b=lum_s(sample(uv+px*vec2<f32>(0,1)).rgb);let d=lum_s(sample(uv+px*vec2<f32>(1,1)).rgb);let e=lum_s(sample(uv-px*vec2<f32>(1,0)).rgb);let f=lum_s(sample(uv+px*vec2<f32>(1,0)).rgb);let g=lum_s(sample(uv+px*vec2<f32>(-1,-1)).rgb);let h=lum_s(sample(uv-px*vec2<f32>(0,1)).rgb);let j=lum_s(sample(uv+px*vec2<f32>(1,-1)).rgb);let gx=-a+d-2.0*e+2.0*f-g+j;let gy=-a-2.0*b-d+g+2.0*h+j;let edge=sqrt(gx*gx+gy*gy)*params.strength;let line=smoothstep(params.threshold,params.threshold*1.7,edge);let v=select(1.0-line,line,params.invert>.5);return vec4<f32>(mix(c.rgb,vec3<f32>(v),params.blend/100.0),c.a);}
""",
"sksl":r"""
float lum_s(float3 c){return dot(c,float3(0.299,0.587,0.114));}
half4 main(float2 coord){half4 c=image.eval(coord);float2 p=float2(1.0);float a=lum_s(image.eval(coord+float2(-1,1)*p).rgb),b=lum_s(image.eval(coord+float2(0,1)*p).rgb),d=lum_s(image.eval(coord+float2(1,1)*p).rgb),e=lum_s(image.eval(coord-float2(1,0)*p).rgb),f=lum_s(image.eval(coord+float2(1,0)*p).rgb),g=lum_s(image.eval(coord+float2(-1,-1)*p).rgb),h=lum_s(image.eval(coord-float2(0,1)*p).rgb),j=lum_s(image.eval(coord+float2(1,-1)*p).rgb);float gx=-a+d-2*e+2*f-g+j,gy=-a-2*b-d+g+2*h+j;float edge=sqrt(gx*gx+gy*gy)*strength;float line=smoothstep(threshold,threshold*1.7,edge);float v=invert>.5?line:1.0-line;return half4(mix(c.rgb,float3(v),clamp(blend,0.0,1.0)),c.a);}
"""
},
{
"slug":"tilt-shift","name":"移轴景深","category":"模糊与锐化","am_category":"blur",
"description":"保留横向焦平面清晰度，并对上下区域施加渐变模糊和色彩增强。",
"params":[("focus_y","焦平面位置",0,1,.5,.001),("band","清晰带宽",.02,.8,.25,.01),("softness","过渡柔和度",.01,.8,.25,.01),("blur_radius","模糊半径",1,40,10,.1),("saturation","饱和增强",0,2,1.2,.01),("blend","混合强度",0,100,100,1)],
"wgsl":r"""
fn effect(uv:vec2<f32>)->vec4<f32>{let c=sample(uv);let dist=abs(uv.y-params.focus_y);let t=clamp((dist-params.band*.5)/max(params.softness,.001),0.0,1.0);let blur=t*t*(3.0-2.0*t);let d=vec2<f32>(params.blur_radius)/frame.size;let a=sample(clamp(uv+vec2<f32>(-d.x,-d.y),vec2<f32>(0),vec2<f32>(1)));let b=sample(clamp(uv+vec2<f32>(d.x,-d.y),vec2<f32>(0),vec2<f32>(1)));let e=sample(clamp(uv+vec2<f32>(-d.x,d.y),vec2<f32>(0),vec2<f32>(1)));let f=sample(clamp(uv+vec2<f32>(d.x,d.y),vec2<f32>(0),vec2<f32>(1)));let soft=(a+b+e+f)*.25;let l=dot(c.rgb,vec3<f32>(.299,.587,.114));let sat=mix(vec3<f32>(l),c.rgb,params.saturation);let outc=mix(sat,soft.rgb,blur);return vec4<f32>(mix(c.rgb,outc,params.blend/100.0),c.a);}
""",
"sksl":r"""
half4 main(float2 coord){half4 c=image.eval(coord);float2 uv=coord/size;float dist=abs(uv.y-focus_y);float t=clamp((dist-band*.5)/max(softness,.001),0.0,1.0);float blur=t*t*(3.0-2.0*t);float2 d=float2(blur_radius);half4 a=image.eval(clamp(coord+d*float2(-1,-1),float2(0),size)),b=image.eval(clamp(coord+d*float2(1,-1),float2(0),size)),e=image.eval(clamp(coord+d*float2(-1,1),float2(0),size)),f=image.eval(clamp(coord+d,float2(0),size));float3 soft=(a.rgb+b.rgb+e.rgb+f.rgb)*.25;float l=dot(c.rgb,float3(.299,.587,.114));float3 sat=mix(float3(l),c.rgb,saturation);float3 outc=mix(sat,soft,blur);return half4(mix(c.rgb,outc,clamp(blend,0.0,1.0)),c.a);}
"""
}
]

def quote(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)

def toml_number(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else repr(float(v))

def capcraft_manifest(effect: dict, order: int) -> str:
    lines=["format = 2","","[effect]",f"id = {quote('capcraft.gpuimage-extra-'+effect['slug'])}",f"name = {quote(effect['name'])}","version = 1",'kind = "effect"',f"category = {quote(effect['category'])}",f"order = {order}",'intensity = "blend"',f"description = {quote(effect['description'])}",""]
    for key,label,lo,hi,default,step in effect["params"]:
        lines += ["[[param]]",f"key = {quote(key)}",f"label = {quote(label)}",'type = "float"',f"min = {toml_number(lo)}",f"max = {toml_number(hi)}",f"default = {toml_number(default)}",f"step = {toml_number(step)}","animate = true",""]
    lines += ["[wgsl]",'entry = "effect.wgsl"','space = "display"',""] 
    return "\n".join(lines)

def am_json(effect: dict) -> dict:
    categories={"扭曲":"distort","风格化":"drawing","绘制与边缘":"drawing","纹理生成":"procedural","模糊与锐化":"blur"}
    params=[{"id":k,"label":label,"type":"float","default":default,"min":lo,"max":hi,"step":step} for k,label,lo,hi,default,step in effect["params"]]
    return {"id":"ae-gpuimage-"+effect["slug"],"name":effect["name"],"category":categories[effect["category"]],"description":effect["description"],"aliases":["GPUImage兼容","开源滤镜"],"author":"Ae 开源兼容移植","licence":"独立实现","source":UPSTREAM,"sourceCommit":UPSTREAM_COMMIT,"params":params,"sksl":"\n".join(["uniform shader image;","uniform float2 size;","uniform float time;"]+[f"uniform float {p[0]};" for p in effect["params"]]+[effect["sksl"].strip()])}

def validate_upstream(gpuimage: Path) -> str:
    readme=(gpuimage/"README.md").read_text(encoding="utf-8")
    license_section=readme.split("## License",1)
    if len(license_section)!=2:
        raise SystemExit("GPUImage README 缺少 Apache-2.0 许可证文本")
    license_text=license_section[1].strip()
    if "Apache License, Version 2.0" not in license_text or "CyberAgent, Inc." not in license_text:
        raise SystemExit("GPUImage 上游 Apache-2.0 许可证或版权声明不完整")
    source_dir=gpuimage/"library/src/main/java/jp/co/cyberagent/android/gpuimage/filter"
    for filename in ("GPUImageGlassSphereFilter.java","GPUImageKuwaharaFilter.java"):
        if not (source_dir/filename).is_file():
            raise SystemExit("缺少上游可核验参考滤镜源码："+filename)
    return license_text

def main() -> None:
    capcraft=Path(os.environ["CAPCRAFT_DIR"]).resolve()
    absent=Path(os.environ["ABSENTMOTION_DIR"]).resolve()
    gpuimage=Path(os.environ["GPUIMAGE_DIR"]).resolve()
    license_text=validate_upstream(gpuimage)
    packages=capcraft/"src/crates/concat-effects/packages"
    packages.mkdir(parents=True,exist_ok=True)
    for order,effect in enumerate(EFFECTS,start=930):
        folder=packages/("capcraft.gpuimage-extra-"+effect["slug"])
        folder.mkdir(parents=True,exist_ok=True)
        manifest=capcraft_manifest(effect,order)
        shader="struct Params { "+", ".join(f"{p[0]}: f32" for p in effect["params"])+" }\n"+effect["wgsl"].strip()+"\n"
        (folder/"effect.toml").write_text(manifest,encoding="utf-8")
        (folder/"effect.wgsl").write_text(shader,encoding="utf-8")
        (folder/"fixtures.toml").write_text('''[[probe]]
name = "零强度保持原图"
params = { blend = 0.0 }
input = [0.2, 0.3, 0.4, 1.0]
expect = [0.2, 0.3, 0.4, 1.0]
''',encoding="utf-8")
        parsed=tomllib.loads(manifest)
        assert parsed["effect"]["id"]=="capcraft.gpuimage-extra-"+effect["slug"]
        assert parsed["wgsl"]["entry"]=="effect.wgsl"
        assert all(p[0] in shader.split("fn effect")[0] for p in effect["params"])
    (capcraft/"LICENSE-GPUIMAGE-APACHE-2.0.txt").write_text(license_text,encoding="utf-8")
    (capcraft/"GPUIMAGE-EXTRAS-NOTICE.md").write_text(f"Clean-room shader ports for Ae by reference to {UPSTREAM} at {UPSTREAM_COMMIT}. The Glass Sphere and Kuwahara filter concepts follow documented GPUImage behaviour; all shader source in these extra packages is independently authored. Apache-2.0 reference source is credited in LICENSE-GPUIMAGE-APACHE-2.0.txt.\n",encoding="utf-8")
    am_assets=absent/"shared/assets/effects"
    index_path=am_assets/"index.json"
    index=json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(index,list) or not all(isinstance(x,str) for x in index):
        raise SystemExit("AbsentMotion effects/index.json 格式无效")
    for effect in EFFECTS:
        item=am_json(effect);key=item["id"]
        (am_assets/(key+".json")).write_text(json.dumps(item,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        if key not in index:index.append(key)
    index_path.write_text(json.dumps(index,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    lic_dir=am_assets/"licenses";lic_dir.mkdir(parents=True,exist_ok=True)
    (lic_dir/"GPUIMAGE-APACHE-2.0.txt").write_text(license_text,encoding="utf-8")
    (am_assets/"GPUIMAGE-EXTRAS-NOTICE.txt").write_text(f"Eight clean-room shaders by Ae, informed by the public GPUImage filter catalogue at {UPSTREAM}, commit {UPSTREAM_COMMIT}. No upstream Java, GLSL or binary is included.\n",encoding="utf-8")
    for effect in EFFECTS:
        key="ae-gpuimage-"+effect["slug"];item=json.loads((am_assets/(key+".json")).read_text(encoding="utf-8"))
        if key not in index or "half4 main(float2 coord)" not in item.get("sksl",""):
            raise SystemExit("AM 原生 shader 条目校验失败："+key)
        if len(item["params"])!=len(effect["params"]):
            raise SystemExit("AM 原生参数数量不匹配："+key)
    print(f"已将 {len(EFFECTS)} 个额外效果加入 AM SkSL 和 CapCraft WGSL 原生效果浏览器。")

if __name__=="__main__":
    main()
