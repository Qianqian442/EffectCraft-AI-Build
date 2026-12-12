#![allow(unexpected_cfgs)]
use std::cell::RefCell;
use std::vec::Vec;

#[cfg(purz_pixel_sort)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.pixel-sort","name":"像素排序","category":"故障与像素","version":"1.0.0","author":"purzOS / 效果工坊","description":"按亮度阈值把连续像素段按明暗重新排序，支持横向和纵向排序。基于 MIT 许可公开算法移植。","params":[{"id":"direction","name":"排序方向","type":"popup","default":0,"options":["横向","纵向"]},{"id":"threshold","name":"亮度阈值","type":"slider","default":0.55,"min":0,"max":1,"decimals":3},{"id":"bright","name":"处理亮部","type":"checkbox","default":true},{"id":"descending","name":"反向排序","type":"checkbox","default":false},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(purz_bloom)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.bloom","name":"柔光泛光","category":"光效","version":"1.0.0","author":"purzOS / 效果工坊","description":"提取高亮区域，进行双向盒式模糊，再把柔光叠加回画面。","params":[{"id":"threshold","name":"高光阈值","type":"slider","default":0.62,"min":0,"max":1.5,"decimals":3},{"id":"radius","name":"扩散半径","type":"slider","default":12,"min":1,"max":64,"decimals":0},{"id":"intensity","name":"泛光强度","type":"slider","default":1,"min":0,"max":4,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(purz_chromatic_aberration)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.chromatic-aberration","name":"镜头色差","category":"镜头与扭曲","version":"1.0.0","author":"purzOS / 效果工坊","description":"沿画面中心向外分离红蓝通道，边缘色散更明显。","params":[{"id":"amount","name":"色散幅度","type":"slider","default":0.025,"min":0,"max":0.15,"decimals":3},{"id":"edge_bias","name":"边缘递增","type":"slider","default":2,"min":0.2,"max":5,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(purz_gradient_map)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.gradient-map","name":"三段渐变映射","category":"颜色校正","version":"1.0.0","author":"purzOS / 效果工坊","description":"按画面亮度将阴影、中间调和高光映射到三段颜色渐变。","params":[{"id":"low","name":"阴影颜色","type":"color","default":[0.08,0.04,0.2,1]},{"id":"mid","name":"中间调颜色","type":"color","default":[0.7,0.2,0.5,1]},{"id":"high","name":"高光颜色","type":"color","default":[0.4,0.9,0.95,1]},{"id":"contrast","name":"亮度对比","type":"slider","default":1,"min":0.1,"max":3,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(purz_duotone)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.duotone","name":"双色油墨","category":"颜色校正","version":"1.0.0","author":"purzOS / 效果工坊","description":"将亮度映射到阴影色与高光色之间，可控制交叉点和渐变强度。","params":[{"id":"shadow","name":"阴影油墨","type":"color","default":[0.08,0.06,0.22,1]},{"id":"highlight","name":"高光油墨","type":"color","default":[1,0.72,0.38,1]},{"id":"contrast","name":"对比度","type":"slider","default":1,"min":0.1,"max":3,"decimals":2},{"id":"gamma","name":"亮度平衡","type":"slider","default":1,"min":0.2,"max":3,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(purz_halation)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.halation","name":"胶片卤化光晕","category":"光效","version":"1.0.0","author":"purzOS / 效果工坊","description":"提取高亮区域，柔化扩散并以胶片色调叠加，模拟乳剂卤化。","params":[{"id":"threshold","name":"高光阈值","type":"slider","default":0.68,"min":0,"max":1.5,"decimals":3},{"id":"amount","name":"光晕强度","type":"slider","default":0.8,"min":0,"max":4,"decimals":2},{"id":"radius","name":"光晕半径","type":"slider","default":18,"min":1,"max":72,"decimals":0},{"id":"tint","name":"光晕色调","type":"popup","default":0,"options":["胶片红","暖琥珀","冷磷光","绿色荧光","毒性黄绿"]},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(purz_twirl)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.twirl","name":"漩涡旋转","category":"镜头与扭曲","version":"1.0.0","author":"purzOS / 效果工坊","description":"围绕画面中心旋转采样坐标，旋转角度随离中心距离平滑衰减。","params":[{"id":"radius","name":"旋涡半径","type":"slider","default":0.48,"min":0.05,"max":1.5,"decimals":2},{"id":"angle","name":"旋转角度","type":"angle","default":180},{"id":"spin","name":"动画速度","type":"slider","default":0,"min":-8,"max":8,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(purz_ripple)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.ripple","name":"池塘波纹","category":"镜头与扭曲","version":"1.0.0","author":"purzOS / 效果工坊","description":"从指定中心向外传播正弦位移波，随距离衰减并可按时间循环。","params":[{"id":"amplitude","name":"波纹振幅","type":"slider","default":0.025,"min":0,"max":0.16,"decimals":3},{"id":"frequency","name":"波纹密度","type":"slider","default":12,"min":1,"max":40,"decimals":1},{"id":"speed","name":"传播速度","type":"slider","default":1,"min":-8,"max":8,"decimals":2},{"id":"decay","name":"距离衰减","type":"slider","default":1,"min":0,"max":6,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(purz_fisheye)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.fisheye","name":"鱼眼镜头","category":"镜头与扭曲","version":"1.0.0","author":"purzOS / 效果工坊","description":"将图像按半径进行桶形或枕形重映射，可调整畸变和画面放大。","params":[{"id":"amount","name":"镜头畸变","type":"slider","default":0.35,"min":-0.8,"max":1.8,"decimals":2},{"id":"zoom","name":"画面放大","type":"slider","default":1,"min":0.5,"max":2,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(purz_bulge)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.bulge","name":"局部膨胀","category":"镜头与扭曲","version":"1.0.0","author":"purzOS / 效果工坊","description":"在指定中心形成局部放大或收缩的镜头效果。","params":[{"id":"center_x","name":"中心横向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"center_y","name":"中心纵向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"radius","name":"影响半径","type":"slider","default":0.35,"min":0.02,"max":1,"decimals":2},{"id":"strength","name":"膨胀强度","type":"slider","default":0.45,"min":-1,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(purz_mosaic)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.mosaic","name":"几何马赛克","category":"像素与绘制","version":"1.0.0","author":"purzOS / 效果工坊","description":"将图像重采样为规则色块，可选择方形、圆形和菱形网格。","params":[{"id":"cell_size","name":"色块大小","type":"slider","default":10,"min":2,"max":80,"decimals":0},{"id":"shape","name":"色块形状","type":"popup","default":0,"options":["方形","圆形","菱形"]},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(purz_posterize)]
const MANIFEST: &str = r#"{"api":1,"id":"org.purzbeats.ofx.posterize","name":"色阶压缩","category":"像素与绘制","version":"1.0.0","author":"purzOS / 效果工坊","description":"按通道减少颜色阶数，制作复古硬件和印刷海报效果。","params":[{"id":"levels","name":"颜色阶数","type":"slider","default":5,"min":2,"max":32,"decimals":0},{"id":"dither","name":"抖动强度","type":"slider","default":0,"min":0,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

thread_local! { static BUF: RefCell<Vec<u64>> = const { RefCell::new(Vec::new()) }; }

#[unsafe(no_mangle)]
pub extern "C" fn ec_api_version() -> i32 { 1 }
#[unsafe(no_mangle)]
pub extern "C" fn ec_manifest_ptr() -> i32 { MANIFEST.as_ptr() as i32 }
#[unsafe(no_mangle)]
pub extern "C" fn ec_manifest_len() -> i32 { MANIFEST.len() as i32 }
#[unsafe(no_mangle)]
pub extern "C" fn ec_alloc(bytes: i32) -> i32 {
    BUF.with(|cell| {
        let mut b=cell.borrow_mut();
        let n=(bytes.max(0) as usize).div_ceil(8);
        if b.len()<n { b.resize(n,0); }
        b.as_mut_ptr() as i32
    })
}
fn clamp01(v:f32)->f32 { if v.is_finite(){v.clamp(0.0,1.0)}else{0.0} }
fn sample(p:&[[f32;4]],w:usize,h:usize,x:f32,y:f32)->[f32;4] {
    let x=if x.is_finite(){x.clamp(0.0,w.saturating_sub(1) as f32)}else{0.0};
    let y=if y.is_finite(){y.clamp(0.0,h.saturating_sub(1) as f32)}else{0.0};
    let x0=x.floor() as usize; let y0=y.floor() as usize;
    let x1=(x0+1).min(w-1); let y1=(y0+1).min(h-1);
    let tx=x-x0 as f32; let ty=y-y0 as f32;
    let a=p[y0*w+x0]; let b=p[y0*w+x1]; let c=p[y1*w+x0]; let d=p[y1*w+x1];
    let mut o=[0.0;4];
    for k in 0..4 { let t=a[k]+(b[k]-a[k])*tx; let q=c[k]+(d[k]-c[k])*tx; o[k]=t+(q-t)*ty; }
    o
}
fn luma(p:[f32;4])->f32 { p[0]*0.299+p[1]*0.587+p[2]*0.114 }
fn hash(x:u32,y:u32,seed:u32)->f32 {
    let mut n=x.wrapping_mul(0x9E3779B1)^y.wrapping_mul(0x85EBCA77)^seed.wrapping_mul(0xC2B2AE3D);
    n^=n>>16; n=n.wrapping_mul(0x7FEB352D); n^=n>>15; n=n.wrapping_mul(0x846CA68B); n^=n>>16;
    n as f32/u32::MAX as f32
}
fn smooth(a:f32,b:f32,x:f32)->f32 {
    let t=clamp01((x-a)/(b-a).abs().max(1.0e-6));
    t*t*(3.0-2.0*t)
}
fn mix_pixel(a:[f32;4],b:[f32;4],t:f32)->[f32;4] {
    let mut o=[0.0;4]; for c in 0..4 {o[c]=a[c]+(b[c]-a[c])*t.clamp(0.0,1.0);} o
}
fn box_blur_rgb(src:&[[f32;4]],w:usize,h:usize,r:usize)->Vec<[f32;4]> {
    let r=r.max(1).min(96);
    let mut tmp=vec![[0.0;4];w*h];
    let mut out=vec![[0.0;4];w*h];
    for y in 0..h {
        for c in 0..3 {
            let mut sum=0.0;
            for k in 0..=(r*2) {sum+=src[y*w+k.saturating_sub(r).min(w-1)][c];}
            for x in 0..w {
                let left=x.saturating_sub(r); let right=(x+r+1).min(w-1);
                tmp[y*w+x][c]=sum/((x+r).min(w-1)-left+1) as f32;
                sum+=src[y*w+right][c]-src[y*w+left][c];
            }
        }
        tmp[y*w..(y+1)*w].iter_mut().for_each(|p|p[3]=src[y*w].get(3).copied().unwrap_or(1.0));
    }
    for x in 0..w {
        for c in 0..3 {
            let mut sum=0.0;
            for k in 0..=(r*2){sum+=tmp[k.saturating_sub(r).min(h-1)*w+x][c];}
            for y in 0..h {
                let top=y.saturating_sub(r); let bottom=(y+r+1).min(h-1);
                out[y*w+x][c]=sum/((y+r).min(h-1)-top+1) as f32;
                sum+=tmp[bottom*w+x][c]-tmp[top*w+x][c];
            }
        }
    }
    for i in 0..w*h {out[i][3]=src[i][3];}
    out
}

#[cfg(purz_pixel_sort)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let vertical=p[0] as i32==1;
    let threshold=p[1].clamp(0.0,1.0) as f32; let bright=p[2]>=0.5;
    let desc=p[3]>=0.5; let mix=(p[4]/100.0).clamp(0.0,1.0) as f32;
    let lines=if vertical{w}else{h}; let length=if vertical{h}else{w};
    for line in 0..lines {
        let mut pos=0usize;
        while pos<length {
            let idx=if vertical{pos*w+line}else{line*w+pos};
            let eligible=if bright{luma(src[idx])>=threshold}else{luma(src[idx])<=threshold};
            if !eligible {pos+=1;continue;}
            let start=pos;
            let mut run:Vec<[f32;4]>=Vec::new();
            while pos<length {
                let i=if vertical{pos*w+line}else{line*w+pos};
                let ok=if bright{luma(src[i])>=threshold}else{luma(src[i])<=threshold};
                if !ok{break;} run.push(src[i]);pos+=1;
            }
            run.sort_by(|a,b|{
                let ord=luma(a).total_cmp(&luma(b));
                if desc{ord.reverse()}else{ord}
            });
            for (k,color) in run.iter().enumerate(){
                let i=if vertical{(start+k)*w+line}else{line*w+start+k};
                frame[i]=mix_pixel(src[i],*color,mix);
            }
        }
    }
    0
}

#[cfg(purz_bloom)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let threshold=p[0] as f32;
    let radius=p[1].round().clamp(1.0,64.0) as usize;
    let intensity=p[2].clamp(0.0,4.0) as f32;
    let mix=(p[3]/100.0).clamp(0.0,1.0) as f32;
    let mut bright=src.clone();
    for i in 0..bright.len(){let m=(luma(src[i])-threshold).max(0.0);for c in 0..3{bright[i][c]*=m;}}
    let blur=box_blur_rgb(&bright,w,h,radius);
    for i in 0..frame.len(){for c in 0..3{frame[i][c]=(src[i][c]+blur[i][c]*intensity*mix).clamp(0.0,16.0);}frame[i][3]=src[i][3];}
    0
}
#[cfg(purz_chromatic_aberration)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();let amount=p[0].clamp(0.0,0.15) as f32;let bias=p[1].clamp(0.2,5.0) as f32;let mix=(p[2]/100.0).clamp(0.0,1.0) as f32;
    let cx=(w as f32-1.0)*0.5;let cy=(h as f32-1.0)*0.5;let half=((w*w+h*h) as f32).sqrt()*0.5;
    for y in 0..h{for x in 0..w{
        let i=y*w+x;let dx=x as f32+0.5-cx;let dy=y as f32+0.5-cy;let r=((dx*dx+dy*dy).sqrt()/half.max(1.0)).clamp(0.0,1.0);
        let k=amount*r.powf(bias);let rr=sample(&src,w,h,cx+dx*(1.0+k)-0.5,cy+dy*(1.0+k)-0.5);
        let bb=sample(&src,w,h,cx+dx*(1.0-k)-0.5,cy+dy*(1.0-k)-0.5);
        frame[i][0]=src[i][0]*(1.0-mix)+rr[0]*mix;frame[i][1]=src[i][1];frame[i][2]=src[i][2]*(1.0-mix)+bb[2]*mix;frame[i][3]=src[i][3];
    }}0
}
#[cfg(purz_gradient_map)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let low=[p[0] as f32,p[1] as f32,p[2] as f32];let mid=[p[4] as f32,p[5] as f32,p[6] as f32];let high=[p[8] as f32,p[9] as f32,p[10] as f32];
    let contrast=p[12].clamp(0.1,3.0) as f32;let mix=(p[13]/100.0).clamp(0.0,1.0) as f32;
    for px in frame.iter_mut(){let l=clamp01((luma(*px)-0.5)*contrast+0.5);let mut color=[0.0;3];if l<0.5{let t=l*2.0;for c in 0..3{color[c]=low[c]+(mid[c]-low[c])*t;}}else{let t=(l-0.5)*2.0;for c in 0..3{color[c]=mid[c]+(high[c]-mid[c])*t;}}
        for c in 0..3{px[c]=px[c]*(1.0-mix)+color[c]*mix;}}
    let _=(w,h);0
}
#[cfg(purz_duotone)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let sh=[p[0] as f32,p[1] as f32,p[2] as f32];let hi=[p[4] as f32,p[5] as f32,p[6] as f32];
    let contrast=p[8].clamp(0.1,3.0) as f32;let gamma=p[9].clamp(0.2,3.0) as f32;let mix=(p[10]/100.0).clamp(0.0,1.0) as f32;
    for px in frame.iter_mut(){let l=clamp01((luma(*px)-0.5)*contrast+0.5).powf(1.0/gamma);let t=l*l*(3.0-2.0*l);for c in 0..3{let d=sh[c]+(hi[c]-sh[c])*t;px[c]=px[c]*(1.0-mix)+d*mix;}}
    0
}
#[cfg(purz_halation)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();let threshold=p[0] as f32;let amount=p[1].clamp(0.0,4.0) as f32;let radius=p[2].round().clamp(1.0,72.0) as usize;
    let tint=match p[3].round() as i32{1=>[1.0,0.62,0.22],2=>[0.88,0.94,1.0],3=>[0.45,1.0,0.55],4=>[0.75,1.0,0.2],_=>[1.0,0.32,0.12]};
    let mix=(p[4]/100.0).clamp(0.0,1.0) as f32;let mut bright=src.clone();
    for i in 0..bright.len(){let m=(luma(src[i])-threshold).max(0.0);for c in 0..3{bright[i][c]*=m;}}
    let blur=box_blur_rgb(&bright,w,h,radius);
    for i in 0..frame.len(){for c in 0..3{let glow=blur[i][c]*tint[c]*amount;let screened=1.0-(1.0-src[i][c])*(1.0-glow.clamp(0.0,1.0));frame[i][c]=src[i][c]*(1.0-mix)+screened*mix;}frame[i][3]=src[i][3];}
    0
}
#[cfg(purz_twirl)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64],time:f64)->i32 {
    let src=frame.to_vec();let radius=(p[0].clamp(0.05,1.5) as f32)*w.min(h) as f32;
    let angle=(p[1] as f32).to_radians();let spin=p[2] as f32*time as f32*std::f32::consts::TAU;let mix=(p[3]/100.0).clamp(0.0,1.0) as f32;
    let cx=(w as f32-1.0)*0.5;let cy=(h as f32-1.0)*0.5;
    for y in 0..h{for x in 0..w{let dx=x as f32+0.5-cx;let dy=y as f32+0.5-cy;let r=(dx*dx+dy*dy).sqrt();let t=(1.0-r/radius.max(1.0)).clamp(0.0,1.0);let a=(angle+spin)*t*t;let (s,c)=a.sin_cos();let sx=cx+dx*c-dy*s-0.5;let sy=cy+dx*s+dy*c-0.5;let moved=sample(&src,w,h,sx,sy);let i=y*w+x;frame[i]=mix_pixel(src[i],moved,mix);}}
    0
}
#[cfg(purz_ripple)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64],time:f64)->i32 {
    let src=frame.to_vec();let amp=p[0].clamp(0.0,0.16) as f32*w.min(h) as f32;let freq=p[1].clamp(1.0,40.0) as f32;let speed=p[2] as f32;let decay=p[3].clamp(0.0,6.0) as f32;let mix=(p[4]/100.0).clamp(0.0,1.0) as f32;
    let cx=(w as f32-1.0)*0.5;let cy=(h as f32-1.0)*0.5;let half=w.min(h).max(1) as f32;
    for y in 0..h{for x in 0..w{let dx=x as f32+0.5-cx;let dy=y as f32+0.5-cy;let dist=(dx*dx+dy*dy).sqrt();let r=dist/half;let phase=freq*r*std::f32::consts::TAU-time as f32*speed*std::f32::consts::TAU;let disp=amp*phase.sin()*(-decay*r).exp();let inv=1.0/dist.max(1.0);let moved=sample(&src,w,h,x as f32+dx*inv*disp,y as f32+dy*inv*disp);let i=y*w+x;frame[i]=mix_pixel(src[i],moved,mix);}}
    0
}
#[cfg(purz_fisheye)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();let amount=p[0].clamp(-0.8,1.8) as f32;let zoom=p[1].clamp(0.5,2.0) as f32;let mix=(p[2]/100.0).clamp(0.0,1.0) as f32;
    let cx=(w as f32-1.0)*0.5;let cy=(h as f32-1.0)*0.5;let scale=w.min(h).max(1) as f32*0.5;
    for y in 0..h{for x in 0..w{let nx=(x as f32-cx)/scale;let ny=(y as f32-cy)/scale;let r=(nx*nx+ny*ny).sqrt();let factor=1.0+amount*r*r;let sx=cx+nx*scale*factor/zoom;let sy=cy+ny*scale*factor/zoom;let moved=sample(&src,w,h,sx,sy);let i=y*w+x;frame[i]=mix_pixel(src[i],moved,mix);}}
    0
}
#[cfg(purz_bulge)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();let cx=p[0].clamp(0.0,1.0) as f32*(w-1) as f32;let cy=p[1].clamp(0.0,1.0) as f32*(h-1) as f32;let radius=p[2].clamp(0.02,1.0) as f32*w.min(h) as f32;let strength=p[3].clamp(-1.0,1.0) as f32;let mix=(p[4]/100.0).clamp(0.0,1.0) as f32;
    for y in 0..h{for x in 0..w{let dx=x as f32-cx;let dy=y as f32-cy;let r=(dx*dx+dy*dy).sqrt();let t=(1.0-r/radius.max(1.0)).clamp(0.0,1.0);let scale=1.0-strength*t*t;let moved=sample(&src,w,h,cx+dx*scale,cy+dy*scale);let i=y*w+x;frame[i]=mix_pixel(src[i],moved,mix);}}
    0
}
#[cfg(purz_mosaic)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();let size=p[0].round().clamp(2.0,80.0) as usize;let shape=p[1].round() as i32;let mix=(p[2]/100.0).clamp(0.0,1.0) as f32;
    for y in 0..h{for x in 0..w{let bx=(x/size)*size;let by=(y/size)*size;let sx=(bx+size/2).min(w-1);let sy=(by+size/2).min(h-1);let dx=x as f32-bx as f32-size as f32*0.5;let dy=y as f32-by as f32-size as f32*0.5;let inside=match shape{1=>(dx*dx+dy*dy)<=(size as f32*0.5).powi(2),2=>dx.abs()+dy.abs()<=size as f32*0.5,_=>true};let i=y*w+x;if inside{frame[i]=mix_pixel(src[i],src[sy*w+sx],mix);}}}
    0
}
#[cfg(purz_posterize)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let levels=p[0].round().clamp(2.0,32.0) as f32;let dither=p[1].clamp(0.0,1.0) as f32;let mix=(p[2]/100.0).clamp(0.0,1.0) as f32;
    for (i,px) in frame.iter_mut().enumerate(){let noise=(hash(i as u32,0,17)-0.5)*dither/levels;for c in 0..3{let q=((px[c]+noise).clamp(0.0,1.0)*(levels-1.0)).round()/(levels-1.0);px[c]=px[c]*(1.0-mix)+q*mix;}}
    0
}

#[cfg(test)]
mod tests {
    fn source(w:usize,h:usize)->Vec<[f32;4]>{let mut v=Vec::new();for y in 0..h{for x in 0..w{v.push([x as f32/w as f32,y as f32/h as f32,(x+y) as f32/(w+h) as f32,1.0]);}}v}
    fn check(a:&[[f32;4]],b:&[[f32;4]]){assert!(a.iter().flatten().all(|v|v.is_finite()));assert!(a.iter().zip(b).any(|(x,y)|(0..4).any(|c|(x[c]-y[c]).abs()>1e-4)));}
    #[test] fn render_changes_pixels(){let(w,h)=(32,32);let before=source(w,h);let mut frame=before.clone();
        #[cfg(purz_pixel_sort)]{render(&mut frame,w,h,&[0.0,0.4,1.0,0.0,100.0]);}
        #[cfg(purz_bloom)]{render(&mut frame,w,h,&[0.2,4.0,2.0,100.0]);}
        #[cfg(purz_chromatic_aberration)]{render(&mut frame,w,h,&[0.1,2.0,100.0]);}
        #[cfg(purz_gradient_map)]{render(&mut frame,w,h,&[0.05,0.1,0.3,1.0,0.7,0.2,0.5,1.0,1.0,0.8,0.2,1.0,1.0,100.0]);}
        #[cfg(purz_duotone)]{render(&mut frame,w,h,&[0.05,0.02,0.2,1.0,0.9,0.7,0.3,1.0,1.0,1.0,100.0]);}
        #[cfg(purz_halation)]{render(&mut frame,w,h,&[0.2,1.5,4.0,0.0,100.0]);}
        #[cfg(purz_twirl)]{render(&mut frame,w,h,&[0.7,160.0,0.0,100.0],0.5);}
        #[cfg(purz_ripple)]{render(&mut frame,w,h,&[0.08,12.0,1.0,1.0,100.0],0.5);}
        #[cfg(purz_fisheye)]{render(&mut frame,w,h,&[0.8,0.9,100.0]);}
        #[cfg(purz_bulge)]{render(&mut frame,w,h,&[0.5,0.5,0.8,0.7,100.0]);}
        #[cfg(purz_mosaic)]{render(&mut frame,w,h,&[6.0,0.0,100.0]);}
        #[cfg(purz_posterize)]{render(&mut frame,w,h,&[3.0,0.2,100.0]);}
        check(&frame,&before);
    }
}
#[unsafe(no_mangle)]
pub unsafe extern "C" fn ec_render(pixels:i32,width:i32,height:i32,params:i32,nparams:i32,time:f64,_scale:f64)->i32 {
    if width<=0||height<=0||nparams<1{return 1;}
    let Some(count)=(width as usize).checked_mul(height as usize) else{return 1;};
    if count==0||count>16_000_000{return 1;}
    let needed={
        #[cfg(purz_pixel_sort)]{5}
        #[cfg(purz_bloom)]{4}
        #[cfg(purz_chromatic_aberration)]{3}
        #[cfg(purz_gradient_map)]{14}
        #[cfg(purz_duotone)]{11}
        #[cfg(purz_halation)]{5}
        #[cfg(purz_twirl)]{4}
        #[cfg(purz_ripple)]{5}
        #[cfg(purz_fisheye)]{3}
        #[cfg(purz_bulge)]{5}
        #[cfg(purz_mosaic)]{3}
        #[cfg(purz_posterize)]{3}
    };
    if nparams<needed{return 1;}
    let values=unsafe{std::slice::from_raw_parts(params as *const f64,nparams as usize)};
    let frame=unsafe{std::slice::from_raw_parts_mut(pixels as *mut [f32;4],count)};
    let w=width as usize;let h=height as usize;
    #[cfg(purz_pixel_sort)]{render(frame,w,h,values)}
    #[cfg(purz_bloom)]{render(frame,w,h,values)}
    #[cfg(purz_chromatic_aberration)]{render(frame,w,h,values)}
    #[cfg(purz_gradient_map)]{render(frame,w,h,values)}
    #[cfg(purz_duotone)]{render(frame,w,h,values)}
    #[cfg(purz_halation)]{render(frame,w,h,values)}
    #[cfg(purz_twirl)]{render(frame,w,h,values,time)}
    #[cfg(purz_ripple)]{render(frame,w,h,values,time)}
    #[cfg(purz_fisheye)]{render(frame,w,h,values)}
    #[cfg(purz_bulge)]{render(frame,w,h,values)}
    #[cfg(purz_mosaic)]{render(frame,w,h,values)}
    #[cfg(purz_posterize)]{render(frame,w,h,values)}
}
