//! Native CPU SDF renderers for the Nova archive's native 3D primitives.
//!
//! The supplied S3D XML/GLSL contracts share one signed-distance ray marcher, camera and
//! lighting model. This clean-room implementation preserves their shape families and core
//! controls while using a bounded CPU preview path. It does not claim binary or pixel parity
//! with a proprietary renderer.

use effectcraft_keyframe::Value;
use effectcraft_project::ParamUi;

use crate::{Buf, EffectCtx, EffectSpec, col, num, p, popup, slider};

const MAX_SDF_PIXELS: usize = 96_000;
const PI: f64 = std::f64::consts::PI;
type V3 = [f64; 3];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum SdfShape {
    Box,
    Octahedron,
    Torus,
    Cylinder,
    HexPrism,
    TriPrism,
    HollowBox,
    Ellipsoid,
    StarPoly,
    Pyramid,
    Plus,
    StarPrism,
    Ring,
    Heart,
}

#[inline]
fn vadd(a: V3, b: V3) -> V3 { [a[0]+b[0], a[1]+b[1], a[2]+b[2]] }
#[inline]
fn vsub(a: V3, b: V3) -> V3 { [a[0]-b[0], a[1]-b[1], a[2]-b[2]] }
#[inline]
fn vmul(a: V3, s: f64) -> V3 { [a[0]*s, a[1]*s, a[2]*s] }
#[inline]
fn vdot(a: V3, b: V3) -> f64 { a[0]*b[0]+a[1]*b[1]+a[2]*b[2] }
#[inline]
fn vlen(a: V3) -> f64 { vdot(a,a).max(0.0).sqrt() }
#[inline]
fn vnorm(a: V3) -> V3 { vmul(a,1.0/vlen(a).max(1e-12)) }
#[inline]
fn vabs(a: V3) -> V3 { [a[0].abs(),a[1].abs(),a[2].abs()] }
#[inline]
fn vmax(a: V3, s: f64) -> V3 { [a[0].max(s),a[1].max(s),a[2].max(s)] }
#[inline]
fn vmin(a: V3, s: f64) -> V3 { [a[0].min(s),a[1].min(s),a[2].min(s)] }
#[inline]
fn fract(x: f64) -> f64 { x-x.floor() }

fn rot_x(v: V3, a: f64) -> V3 {
    let (s,c)=a.sin_cos();
    [v[0],c*v[1]-s*v[2],s*v[1]+c*v[2]]
}
fn rot_y(v: V3, a: f64) -> V3 {
    let (s,c)=a.sin_cos();
    [c*v[0]+s*v[2],v[1],-s*v[0]+c*v[2]]
}
fn rot_z(v: V3, a: f64) -> V3 {
    let (s,c)=a.sin_cos();
    [c*v[0]-s*v[1],s*v[0]+c*v[1],v[2]]
}
fn rotate(v: V3, angles: V3) -> V3 {
    rot_z(rot_y(rot_x(v,angles[0]),angles[1]),angles[2])
}
fn inverse_rotate(v: V3, angles: V3) -> V3 {
    rot_x(rot_y(rot_z(v,-angles[2]),-angles[1]),-angles[0])
}

#[inline]
fn smooth_min(a: f64,b: f64,k: f64)->f64 {
    if k <= 1e-8 { return a.min(b); }
    let h=(0.5+0.5*(b-a)/k).clamp(0.0,1.0);
    b+(a-b)*h-k*h*(1.0-h)
}
#[inline]
fn smooth_subtract(d1:f64,d2:f64,k:f64)->f64 {
    if k<=1e-8 { return (-d1).max(d2); }
    let h=(0.5-0.5*(d2+d1)/k).clamp(0.0,1.0);
    d2+( -d1-d2)*h+k*h*(1.0-h)
}
#[inline]
fn smooth_intersect(d1:f64,d2:f64,k:f64)->f64 {
    if k<=1e-8 { return d1.max(d2); }
    let h=(0.5-0.5*(d2-d1)/k).clamp(0.0,1.0);
    d2+(d1-d2)*h+k*h*(1.0-h)
}

fn sd_box(p:V3,b:V3)->f64 {
    let q=[p[0].abs()-b[0],p[1].abs()-b[1],p[2].abs()-b[2]];
    vlen(vmax(q,0.0))+q[0].max(q[1].max(q[2])).min(0.0)
}
fn sd_octahedron(p:V3,s:f64)->f64 {
    let p=vabs(p);
    let m=p[0]+p[1]+p[2]-s;
    let q=if 3.0*p[0]<m {p}
        else if 3.0*p[1]<m {[p[1],p[2],p[0]]}
        else if 3.0*p[2]<m {[p[2],p[0],p[1]]}
        else {return m*0.57735027;};
    let k=(0.5*(q[2]-q[1]+s)).clamp(0.0,s);
    vlen([q[0],q[1]-s+k,q[2]-k])
}
fn sd_torus(p:V3,r:f64,t:f64)->f64 {
    ((p[0]*p[0]+p[2]*p[2]).sqrt()-r).hypot(p[1])-t
}
fn sd_rounded_cylinder(p:V3,ra:f64,rb:f64,h:f64)->f64 {
    let d=[(p[0]*p[0]+p[2]*p[2]).sqrt()-2.0*ra+rb,p[1].abs()-h];
    d[0].max(d[1]).min(0.0)+d[0].max(0.0).hypot(d[1].max(0.0))-rb
}
fn sd_capped_cylinder(p:V3,h:f64,r:f64)->f64 {
    let d=[(p[0]*p[0]+p[2]*p[2]).sqrt()-h,p[1].abs()-r];
    d[0].max(d[1]).min(0.0)+d[0].max(0.0).hypot(d[1].max(0.0))
}
fn sd_hex_prism(mut p:V3,h:V3)->f64 {
    const K:[f64;3]=[-0.8660254,0.5,0.57735];
    p=vabs(p);
    let d=K[0]*p[0]+K[1]*p[1];
    if d<0.0 { p[0]-=2.0*d*K[0]; p[1]-=2.0*d*K[1]; }
    let x=(p[0]-p[0].clamp(-K[2]*h[0],K[2]*h[0])).hypot(p[1]-h[0])*(if p[1]-h[0]<0.0{-1.0}else{1.0});
    let y=p[2]-h[1];
    x.max(y).min(0.0)+x.max(0.0).hypot(y.max(0.0))
}
fn sd_tri_prism(p:V3,h:V3)->f64 {
    let q=vabs(p);
    q[2]-h[1].max((q[0]*0.866025+p[1]*0.5).max(-p[1])-h[0]*0.5)
}
fn sd_ellipsoid(p:V3,r:V3)->f64 {
    let r=[r[0].max(1e-4),r[1].max(1e-4),r[2].max(1e-4)];
    let k0=vlen([p[0]/r[0],p[1]/r[1],p[2]/r[2]]);
    let k1=vlen([p[0]/(r[0]*r[0]),p[1]/(r[1]*r[1]),p[2]/(r[2]*r[2])]).max(1e-8);
    k0*(k0-1.0)/k1
}
fn sd_heart(mut p:V3,size:f64,shape:f64)->f64 {
    let size=size.max(1e-4);
    p=vmul(p,1.0/size);
    let apx=p[0].abs();
    p[1]-=(apx*(1.5*shape)).sin()/(2.0*shape.max(1e-4));
    p[1]*=1.2;
    p[2]*=2.0;
    (vlen(p)-1.0)*0.5*size
}
fn sd_star_poly(mut p:V3,size:f64,points:u32,elongation:f64)->f64 {
    let points=points.clamp(3,16);
    let step=2.0*PI/points as f64;
    let mut best=f64::INFINITY;
    for _ in 0..points {
        let q=[p[0],p[1]/elongation.max(0.1),p[2]];
        let mut d=sd_octahedron(q,size);
        d=d.max((-q[1]+0.02).clamp(0.0,1.0))*elongation.min(1.0);
        best=best.min(d);
        p=rot_z(p,step);
    }
    best
}
fn sd_star_prism(mut p:V3,size:f64,thickness:f64,points:u32)->f64 {
    let points=points.clamp(3,16);
    let step=2.0*PI/points as f64;
    let mut best=f64::INFINITY;
    let offset=[0.0,-size*0.5,0.0];
    for _ in 0..points {
        let q=vadd(p,offset);
        best=best.min(sd_tri_prism(q,[size,thickness]));
        p=rot_z(p,step);
    }
    best
}

fn distance(shape:SdfShape,mut p:V3,ctx:&EffectCtx)->f64 {
    let smooth=ctx.params.f("smooth").clamp(0.0,5.0);
    let a=ctx.params.f("size").clamp(0.01,10.0);
    let b=ctx.params.f("height").clamp(0.01,10.0);
    let c=ctx.params.f("depth").clamp(0.01,10.0);
    let radius=ctx.params.f("radius").clamp(0.01,10.0);
    let thickness=ctx.params.f("thickness").clamp(0.01,10.0);
    match shape {
        SdfShape::Box => sd_box(p,[(ctx.params.f("width").clamp(0.01,10.0)-smooth).max(0.001),
            (b-smooth).max(0.001),(c-smooth).max(0.001)])-smooth,
        SdfShape::Octahedron => {
            p[1]/=b;
            (sd_octahedron(p,(a-smooth).max(0.001))-smooth)*b.min(1.0)
        }
        SdfShape::Torus => sd_torus(p,radius,thickness),
        SdfShape::Cylinder => sd_rounded_cylinder(p,radius,smooth,b),
        SdfShape::HexPrism => {
            p=rot_x(p,PI*0.5);
            sd_hex_prism(p,[(radius-smooth).max(0.001),(b-smooth*0.5).max(0.001)])-smooth
        }
        SdfShape::TriPrism => {
            p=rot_x(p,PI*0.5);
            sd_tri_prism(p,[radius,b])
        }
        SdfShape::HollowBox => {
            let outer=sd_box(p,[ctx.params.f("width").clamp(0.1,10.0),b,c])-smooth;
            let wall=ctx.params.f("wallThickness").clamp(0.01,3.0);
            let inner=sd_box(p,[(ctx.params.f("width")-wall).max(0.001),(b-wall).max(0.001),(c-wall).max(0.001)]);
            smooth_subtract(inner,outer,smooth)
        }
        SdfShape::Ellipsoid => {
            let squeeze=ctx.params.f("squeeze").clamp(0.1,5.0);
            let flatten=ctx.params.f("flatten").clamp(0.1,5.0);
            sd_ellipsoid(p,[radius*squeeze,radius*flatten,radius])
        }
        SdfShape::StarPoly => {
            p[2]/=b.max(0.1);
            sd_star_poly(p,(a-smooth).max(0.01),ctx.params.f("pointCount").round().clamp(3.0,16.0) as u32,ctx.params.f("pointLength").clamp(0.1,4.0))*b.min(1.0)-smooth
        }
        SdfShape::Pyramid => {
            p[1]/=b.max(0.1);
            let oct=sd_octahedron(p,(a-smooth).max(0.01))-smooth;
            let base=sd_box([p[0],p[1]-2.0*a,p[2]],[3.0*a,2.0*a,3.0*a]);
            smooth_intersect(oct,base,smooth)*b.min(1.0)
        }
        SdfShape::Plus => {
            let ratio=ctx.params.f("ratio").clamp(0.05,1.0);
            let e=[(a-smooth).max(0.001),((a*ratio)-smooth).max(0.001)];
            let d1=sd_box(p,[e[0],e[1],e[1]])-smooth;
            let d2=sd_box(p,[e[1],e[0],e[1]])-smooth;
            let d3=sd_box(p,[e[1],e[1],e[0]])-smooth;
            smooth_min(smooth_min(d1,d2,smooth),d3,smooth)
        }
        SdfShape::StarPrism => sd_star_prism(p,a,thickness,ctx.params.f("pointCount").round().clamp(3.0,16.0) as u32),
        SdfShape::Ring => {
            let outer=sd_capped_cylinder(p,(radius-smooth).max(0.001),(b-smooth).max(0.001))-smooth;
            let inner=sd_capped_cylinder(p,(radius-thickness).max(0.001),b+0.1);
            smooth_subtract(inner,outer,smooth)
        }
        SdfShape::Heart => {
            let d=sd_heart(p,a,ctx.params.f("shape").clamp(0.01,1.5));
            let bounds=sd_box(p,[1.5*a,1.5*a,0.4*a]);
            smooth_intersect(d,bounds,0.1*a)
        }
    }
}

fn sdf_normal(shape:SdfShape,p:V3,ctx:&EffectCtx,epsilon:f64)->V3 {
    let e=epsilon.max(0.0005);
    vnorm([
        distance(shape,p,ctx)-distance(shape,[p[0]-e,p[1],p[2]],ctx),
        distance(shape,p,ctx)-distance(shape,[p[0],p[1]-e,p[2]],ctx),
        distance(shape,p,ctx)-distance(shape,[p[0],p[1],p[2]-e],ctx),
    ])
}

fn sample_image(image:&[[f32;4]],width:usize,height:usize,u:f64,v:f64)->[f32;4] {
    if width==0||height==0||image.len()!=width.saturating_mul(height){return [0.0;4];}
    let x=u.clamp(0.0,1.0)*width as f64-0.5;
    let y=v.clamp(0.0,1.0)*height as f64-0.5;
    let x=x.clamp(0.0,width.saturating_sub(1) as f64);
    let y=y.clamp(0.0,height.saturating_sub(1) as f64);
    let x0=x.floor() as usize; let y0=y.floor() as usize;
    let x1=(x0+1).min(width-1); let y1=(y0+1).min(height-1);
    let fx=(x-x0 as f64) as f32; let fy=(y-y0 as f64) as f32;
    let a=image[y0*width+x0]; let b=image[y0*width+x1];
    let c=image[y1*width+x0]; let d=image[y1*width+x1];
    std::array::from_fn(|i| {
        let top=a[i]*(1.0-fx)+b[i]*fx;
        let bottom=c[i]*(1.0-fx)+d[i]*fx;
        top*(1.0-fy)+bottom*fy
    })
}
fn map_texture(mut uv:[f64;2],ctx:&EffectCtx)->[f64;2] {
    let angle=ctx.params.f("texAngle").to_radians();
    let (s,c)=angle.sin_cos();
    uv=[uv[0]*c-uv[1]*s,uv[0]*s+uv[1]*c];
    let offset=ctx.params.v2("texOffset");
    uv[0]+=(offset[0]/1000.0);
    uv[1]+=(offset[1]/1000.0);
    uv[0]*=ctx.params.f("texRepeatX").clamp(0.01,20.0);
    uv[1]*=ctx.params.f("texRepeatY").clamp(0.01,20.0);
    if ctx.params.b("mirror") {
        uv=[(uv[0].rem_euclid(2.0)-1.0).abs(),(uv[1].rem_euclid(2.0)-1.0).abs()];
    } else {
        uv=[fract(uv[0]),fract(uv[1])];
    }
    uv=[(uv[0]-0.5)*ctx.params.f("texCrop").clamp(0.01,2.0)+0.5,
        (uv[1]-0.5)*ctx.params.f("texCrop").clamp(0.01,2.0)+0.5];
    let twirl=ctx.params.f("texTwirl").to_radians();
    let (ts,tc)=twirl.sin_cos();
    [(uv[0]-0.5)*tc-(uv[1]-0.5)*ts+0.5,(uv[0]-0.5)*ts+(uv[1]-0.5)*tc+0.5]
}

fn texture_uv(shape:SdfShape,local:V3,normal:V3,ctx:&EffectCtx)->[f64;2] {
    let size=ctx.params.f("size").max(0.01);
    let radius=ctx.params.f("radius").max(0.01);
    let width=ctx.params.f("width").max(0.01);
    let height=ctx.params.f("height").max(0.01);
    let depth=ctx.params.f("depth").max(0.01);
    let n=vabs(normal);
    let mut uv=match shape {
        SdfShape::Box|SdfShape::HollowBox => {
            if n[0]>=n[1]&&n[0]>=n[2] { [local[2]/(depth*2.0)+0.5,local[1]/(height*2.0)+0.5] }
            else if n[1]>=n[2] { [local[0]/(width*2.0)+0.5,local[2]/(depth*2.0)+0.5] }
            else { [local[0]/(width*2.0)+0.5,local[1]/(height*2.0)+0.5] }
        }
        SdfShape::Cylinder|SdfShape::Ring => {
            if n[1]>0.75 { [local[0]/(radius*2.0)+0.5,local[2]/(radius*2.0)+0.5] }
            else { [0.5+(local[0].atan2(local[2])/(2.0*PI)),local[1]/(height*2.0)+0.5] }
        }
        SdfShape::Torus => {
            let theta=local[0].atan2(local[2]);
            let minor=(local[0]*local[0]+local[2]*local[2]).sqrt()-radius;
            [theta/(2.0*PI)+0.5,0.5+minor.atan2(local[1])/(2.0*PI)]
        }
        SdfShape::HexPrism|SdfShape::TriPrism => {
            [0.5+local[0]/(radius*2.0),0.5+local[1]/(height*2.0)]
        }
        SdfShape::Ellipsoid|SdfShape::Octahedron|SdfShape::Pyramid|SdfShape::StarPoly|SdfShape::StarPrism|SdfShape::Heart|SdfShape::Plus => {
            [normal[0].atan2(normal[2])/(2.0*PI)+0.5,normal[1].clamp(-1.0,1.0).asin()/PI+0.5]
        }
    };
    if ctx.params.b("texStretch") {
        // For primitive families whose source contract exposes texture stretch, use a stable
        // face-space mapping rather than changing the geometry coordinates.
        uv[0]=(uv[0]-0.5)*ctx.params.f("texStretchAmount").clamp(0.1,5.0)+0.5;
    }
    map_texture(uv,ctx)
}

fn shade(tex:[f32;4],world:V3,normal:V3,depth:f64,ctx:&EffectCtx)->[f32;4] {
    let shading=ctx.params.e("shadingType").min(5);
    if shading==3 {
        let ds=ctx.params.f("depthRange").max(0.1);
        let dd=(1.0-(depth-(ctx.params.f("positionZ")/100.0)+ds*0.5)/ds).clamp(0.0,1.0) as f32;
        return [dd,dd,dd,tex[3]];
    }
    if shading==4||shading==5 {
        let mut n=normal;
        if shading==5 {
            let ds=ctx.params.f("depthRange").max(0.1);
            let dd=(1.0-(depth-(ctx.params.f("positionZ")/100.0)+ds*0.5)/ds).clamp(0.0,1.0);
            n=vmul(n,dd);
        }
        return [(n[0]*0.5+0.5) as f32,(n[1]*0.5+0.5) as f32,(n[2]*0.5+0.5) as f32,tex[3]];
    }
    let light_dir=ctx.params.v2("lightDir");
    let light_pos=[light_dir[0]/2.0,-light_dir[1]/2.0,-ctx.params.f("lightDepth")*2.0];
    let lvec=vnorm(vsub(light_pos,world));
    let lambert=vdot(normal,lvec).max(0.0);
    let ambient=ctx.params.f("ambient").clamp(0.0,1.0);
    let light=ctx.params.color("lightColor");
    let intensity=ctx.params.f("lightIntensity").clamp(0.0,2.0);
    let shine=ctx.params.f("shine").clamp(0.0,1.0);
    let spec=ctx.params.f("spec").clamp(1.0,150.0);
    let mut out=[0.0f32;4];
    for channel in 0..3 {
        let surface=tex[channel] as f64*ambient+
            tex[channel] as f64*light[channel] as f64*lambert*(1.0-ambient);
        let surface=surface*intensity;
        let specular=lambert.powf(spec)*shine;
        out[channel]=(surface*(1.0-shine*0.1)*(1.0-specular)+specular).clamp(0.0,1.0) as f32;
    }
    out[3]=tex[3];
    out
}

fn render_sdf(shape:SdfShape,ctx:&EffectCtx,mut buf:Buf)->Buf {
    let out_w=buf.img.width as usize;
    let out_h=buf.img.height as usize;
    if out_w==0||out_h==0||buf.img.data.len()!=out_w.saturating_mul(out_h){return buf;}
    let area=out_w.saturating_mul(out_h);
    let scale_factor=if area>MAX_SDF_PIXELS{(MAX_SDF_PIXELS as f64/area as f64).sqrt()}else{1.0};
    let low_w=((out_w as f64*scale_factor).floor() as usize).max(1);
    let low_h=((out_h as f64*scale_factor).floor() as usize).max(1);
    let source=buf.img.data.clone();
    let mut low=vec![[0.0f32;4];low_w*low_h];
    let layer_w=ctx.layer_size[0].max(1.0);
    let layer_h=ctx.layer_size[1].max(1.0);
    let aspect=layer_w/layer_h;
    let object_center=[ctx.params.f("positionX")/100.0,ctx.params.f("positionY")/100.0,ctx.params.f("positionZ")/100.0];
    let rotation=[ctx.params.f("rotateX").to_radians(),ctx.params.f("rotateY").to_radians(),ctx.params.f("rotateZ").to_radians()];
    let camera_scale=ctx.params.f("scale").clamp(0.1,10.0);
    let steps=ctx.params.f("MAX_ITER").round().clamp(10.0,200.0) as usize;
    let mut light_background=0.0f64;
    let camera=[0.0,1.0,-1.0];
    for y in 0..low_h {
        let py=((y as f64+0.5)*out_h as f64/low_h as f64-0.5-buf.offset[1])/buf.scale.max(0.01);
        let v=py/layer_h-0.5;
        for x in 0..low_w {
            let px=((x as f64+0.5)*out_w as f64/low_w as f64-0.5-buf.offset[0])/buf.scale.max(0.01);
            let u=(px/layer_h)*1.0-0.5*aspect;
            let st=[u/camera_scale,v/camera_scale];
            let ray=vnorm([st[0],st[1],1.0]);
            let mut travel=0.0;
            let mut hit=false;
            let mut world=[0.0;3];
            for _ in 0..steps {
                world=vadd(camera,vmul(ray,travel));
                let local=inverse_rotate(vsub(world,object_center),rotation);
                let d=distance(shape,local,ctx);
                if d.abs()<0.0008 {
                    hit=true;
                    break;
                }
                travel+=d.max(0.0005);
                if travel>100.0 {break;}
            }
            if !hit {
                low[y*low_w+x]=[0.0;4];
                continue;
            }
            world=vadd(camera,vmul(ray,travel));
            let local=inverse_rotate(vsub(world,object_center),rotation);
            let local_normal=sdf_normal(shape,local,ctx,0.002);
            let normal=vnorm(rotate(local_normal,rotation));
            let mut tex_uv=texture_uv(shape,local,local_normal,ctx);
            tex_uv[0]=tex_uv[0].clamp(0.0,1.0);
            tex_uv[1]=tex_uv[1].clamp(0.0,1.0);
            let tex=sample_image(&source,out_w,out_h,tex_uv[0],tex_uv[1]);
            let alpha_front=(1.0-((travel-9.0)/21.0).clamp(0.0,1.0));
            let face_alpha=1.0-(normal[2]-0.2).clamp(0.0,0.1)/0.1;
            let alpha=(alpha_front*face_alpha).clamp(0.0,1.0);
            let mut out=shade(tex,world,normal,travel,ctx);
            for channel in 0..3 {out[channel]*=alpha as f32;}
            out[3]*=alpha as f32;
            low[y*low_w+x]=out;
        }
    }
    if low_w==out_w&&low_h==out_h {
        buf.img.data=low;
    } else {
        for y in 0..out_h {
            let sy=((y as f64+0.5)*low_h as f64/out_h as f64-0.5).clamp(0.0,low_h.saturating_sub(1) as f64);
            for x in 0..out_w {
                let sx=((x as f64+0.5)*low_w as f64/out_w as f64-0.5).clamp(0.0,low_w.saturating_sub(1) as f64);
                buf.img.data[y*out_w+x]=sample_image(&low,low_w,low_h,sx/low_w as f64,sy/low_h as f64);
            }
        }
    }
    let _=light_background;
    buf
}

fn render_box(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::Box,c,b)}
fn render_octahedron(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::Octahedron,c,b)}
fn render_torus(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::Torus,c,b)}
fn render_cylinder(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::Cylinder,c,b)}
fn render_hexprism(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::HexPrism,c,b)}
fn render_triprism(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::TriPrism,c,b)}
fn render_hollowbox(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::HollowBox,c,b)}
fn render_ellipsoid(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::Ellipsoid,c,b)}
fn render_starpoly(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::StarPoly,c,b)}
fn render_pyramid(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::Pyramid,c,b)}
fn render_plus(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::Plus,c,b)}
fn render_starprism(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::StarPrism,c,b)}
fn render_ring(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::Ring,c,b)}
fn render_heart(c:&EffectCtx,b:Buf)->Buf{render_sdf(SdfShape::Heart,c,b)}

fn common_params(shape:SdfShape)->Vec<crate::ParamSpec>{
    let mut params=vec![
        p("positionX","世界位置 X",num(0.0),slider(-1000.0,1000.0,-1000.0,1000.0,1)),
        p("positionY","世界位置 Y",num(100.0),slider(-1000.0,1000.0,-1000.0,1000.0,1)),
        p("positionZ","世界位置 Z",num(600.0),slider(-1000.0,1500.0,-1000.0,1500.0,1)),
        p("rotateX","X 轴旋转",num(0.0),ParamUi::Angle),
        p("rotateY","Y 轴旋转",num(0.0),ParamUi::Angle),
        p("rotateZ","Z 轴旋转",num(0.0),ParamUi::Angle),
        p("scale","相机缩放",num(1.0),slider(0.1,10.0,0.1,5.0,2)),
        p("shadingType","显示模式",Value::Enum(1),popup(&["平涂颜色","点光源","方向光","深度图","法线图","法线加深度"])),
        p("lightIntensity","光照强度",num(1.0),slider(0.0,2.0,0.0,2.0,2)),
        p("shine","高光强度",num(0.8),slider(0.0,1.0,0.0,1.0,2)),
        p("spec","镜面反射锐度",num(30.0),slider(1.0,150.0,1.0,150.0,1)),
        p("ambient","环境光",num(0.1),slider(0.0,1.0,0.0,1.0,2)),
        p("lightColor","光源颜色",col(1.0,1.0,1.0),ParamUi::Color),
        p("lightDir","光源方向",Value::Vec2([75.0,-75.0]),ParamUi::Point),
        p("lightDepth","光源深度",num(100.0),slider(-100.0,800.0,-100.0,800.0,1)),
        p("mirror","镜像贴图",Value::Bool(false),ParamUi::Checkbox),
        p("texStretch","贴图拉伸",Value::Bool(false),ParamUi::Checkbox),
        p("texRepeatX","贴图重复 X",num(1.0),slider(0.01,20.0,0.01,20.0,2)),
        p("texRepeatY","贴图重复 Y",num(1.0),slider(0.01,20.0,0.01,20.0,2)),
        p("texAngle","贴图旋转",num(0.0),ParamUi::Angle),
        p("texCrop","贴图裁切缩放",num(1.0),slider(0.01,2.0,0.01,2.0,2)),
        p("texTwirl","贴图扭转",num(0.0),ParamUi::Angle),
        p("texOffset","贴图偏移",Value::Vec2([0.0,0.0]),ParamUi::Point),
        p("MAX_ITER","光线步进次数",num(60.0),slider(10.0,200.0,10.0,200.0,0)),
    ];
    if matches!(shape,SdfShape::Box|SdfShape::HollowBox) {
        params.push(p("width","物体宽度",num(1.0),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("height","物体高度",num(3.0),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("depth","物体厚度",num(1.0),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("smooth","边角圆滑",num(0.0),slider(0.0,5.0,0.0,5.0,2)));
        if shape==SdfShape::HollowBox {
            params.push(p("wallThickness","空心壁厚",num(0.15),slider(0.01,3.0,0.01,3.0,2)));
        }
    } else if matches!(shape,SdfShape::Octahedron|SdfShape::Pyramid) {
        params.push(p("size","形体尺寸",num(3.0),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("height","纵向比例",num(1.0),slider(0.15,10.0,0.15,10.0,2)));
        params.push(p("smooth","边缘圆滑",num(0.0),slider(0.0,5.0,0.0,5.0,2)));
    } else if matches!(shape,SdfShape::Torus) {
        params.push(p("radius","环体半径",num(2.0),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("thickness","环体粗细",num(1.0),slider(0.01,10.0,0.01,10.0,2)));
    } else if matches!(shape,SdfShape::Cylinder|SdfShape::Ring) {
        params.push(p("radius","圆柱半径",num(1.0),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("height","圆柱高度",num(if shape==SdfShape::Ring{0.5}else{3.0}),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("smooth","边缘圆滑",num(0.0),slider(0.0,5.0,0.0,5.0,2)));
        if shape==SdfShape::Ring {
            params.push(p("thickness","环壁厚度",num(0.1),slider(0.01,10.0,0.01,10.0,2)));
        }
    } else if matches!(shape,SdfShape::HexPrism|SdfShape::TriPrism) {
        params.push(p("radius","棱柱宽度",num(1.5),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("height","棱柱高度",num(3.0),slider(0.01,10.0,0.01,10.0,2)));
        if shape==SdfShape::HexPrism {params.push(p("smooth","边缘圆滑",num(0.0),slider(0.0,5.0,0.0,5.0,2));}
    } else if matches!(shape,SdfShape::Ellipsoid) {
        params.push(p("radius","椭球基础半径",num(2.0),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("squeeze","横向压缩",num(1.0),slider(0.1,5.0,0.1,5.0,2)));
        params.push(p("flatten","纵向压扁",num(1.0),slider(0.1,5.0,0.1,5.0,2)));
    } else if matches!(shape,SdfShape::StarPoly) {
        params.push(p("size","星形尺寸",num(2.0),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("height","星形高度",num(1.0),slider(0.1,10.0,0.1,10.0,2)));
        params.push(p("pointCount","星角数量",num(5.0),slider(3.0,16.0,3.0,16.0,0)));
        params.push(p("pointLength","星角长度",num(0.8),slider(0.1,4.0,0.1,4.0,2)));
        params.push(p("smooth","边缘圆滑",num(0.0),slider(0.0,5.0,0.0,5.0,2)));
    } else if matches!(shape,SdfShape::Plus) {
        params.push(p("size","十字尺寸",num(1.0),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("ratio","十字臂比例",num(0.5),slider(0.05,1.0,0.05,1.0,2)));
        params.push(p("smooth","连接圆滑",num(0.1),slider(0.0,2.0,0.0,2.0,2)));
    } else if matches!(shape,SdfShape::StarPrism) {
        params.push(p("size","星柱尺寸",num(2.0),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("thickness","星柱厚度",num(0.5),slider(0.01,10.0,0.01,10.0,2)));
        params.push(p("pointCount","星角数量",num(5.0),slider(3.0,16.0,3.0,16.0,0)));
    } else if matches!(shape,SdfShape::Heart) {
        params.push(p("size","爱心尺寸",num(2.5),slider(0.01,5.0,0.01,5.0,2)));
        params.push(p("shape","爱心曲线",num(1.0),slider(0.01,1.5,0.01,1.5,2)));
    }
    params
}

fn spec(id:&'static str,name:&'static str,shape:SdfShape,render:fn(&EffectCtx,Buf)->Buf)->EffectSpec {
    EffectSpec {
        id,
        name,
        category:"三维",
        params:common_params(shape),
        render,
        gpu:false,
        float:true,
    }
}

pub fn specs()->Vec<EffectSpec> {
    vec![
        spec("com.alightcreative.effects.box","3D 立方体",SdfShape::Box,render_box),
        spec("com.alightcreative.effects.octahedron","3D 八面体",SdfShape::Octahedron,render_octahedron),
        spec("com.alightcreative.effects.torus","3D 圆环体",SdfShape::Torus,render_torus),
        spec("com.alightcreative.effects.cylinder","3D 圆柱体",SdfShape::Cylinder,render_cylinder),
        spec("com.alightcreative.effects.hexprism","3D 六棱柱",SdfShape::HexPrism,render_hexprism),
        spec("com.alightcreative.effects.triprism","3D 三棱柱",SdfShape::TriPrism,render_triprism),
        spec("com.alightcreative.effects.hollowbox","3D 空心立方体",SdfShape::HollowBox,render_hollowbox),
        spec("com.alightcreative.effects.ellipsoid","3D 椭球体",SdfShape::Ellipsoid,render_ellipsoid),
        spec("com.alightcreative.effects.starpoly","3D 星形多面体",SdfShape::StarPoly,render_starpoly),
        spec("com.alightcreative.effects.pyramid","3D 四棱锥",SdfShape::Pyramid,render_pyramid),
        spec("com.alightcreative.effects.plus","3D 十字几何体",SdfShape::Plus,render_plus),
        spec("com.alightcreative.effects.starprism","3D 星形棱柱",SdfShape::StarPrism,render_starprism),
        spec("com.alightcreative.effects.ring","3D 环形模型",SdfShape::Ring,render_ring),
        spec("com.alightcreative.effects.heart","3D 爱心模型",SdfShape::Heart,render_heart),
        spec("com.alightcreative.effects.heart2","3D 爱心模型（二）",SdfShape::Heart,render_heart),
    ]
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;
    use crate::{EffectEnv,Params};

    fn ctx(params:&Params)->EffectCtx<'_>{
        EffectCtx{params,time:0.0,layer_size:[80.0,64.0],seed:11,adjustment:false,env:EffectEnv::default()}
    }
    fn image()->effectcraft_raster::Image{
        let mut img=effectcraft_raster::Image::new(80,64);
        for y in 0..64usize{for x in 0..80usize{
            let v=((x*7+y*13)%80) as f32/79.0;
            img.data[y*80+x]=[v,1.0-v,v*0.6,1.0];
        }}
        img
    }
    fn params_for(id:&str)->Params{
        match crate::find(id){
            Some(s)=>Params{values:s.params.iter().map(|p|(p.id.to_string(),p.default.clone())).collect::<HashMap<_,_>>()},
            None=>Params{values:HashMap::new()},
        }
    }
    #[test]
    fn all_s3d_primitives_register_with_unique_named_controls(){
        for s in specs(){
            assert_eq!(s.category,"三维");
            assert!(s.params.len()>=20);
            let mut ids=std::collections::HashSet::new();
            assert!(s.params.iter().all(|p|!p.name.is_empty()&&ids.insert(p.id)));
        }
    }
    #[test]
    fn all_s3d_primitives_render_finite_nonempty_geometry(){
        for s in specs(){
            let input=image();
            let original=input.data.clone();
            let output=(s.render)(&ctx(&params_for(s.id)),Buf{img:input,offset:[0.0,0.0],scale:1.0});
            assert!(output.img.data.iter().flatten().all(|v|v.is_finite()),"{} non-finite",s.id);
            assert!(output.img.data.iter().any(|p|p[3]>0.05),"{} did not render alpha",s.id);
            assert_ne!(output.img.data,original,"{} should transform the source",s.id);
        }
    }
}
