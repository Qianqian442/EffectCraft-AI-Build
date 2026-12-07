#![allow(unexpected_cfgs)]
use std::cell::RefCell;
use std::vec::Vec;

#[cfg(advanced_vignette)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.vignette","name":"电影暗角","category":"光效","version":"1.0.0","author":"效果工坊","description":"以可调中心、椭圆度和柔化范围压暗画面边缘，适合电影氛围与主体聚焦。","params":[{"id":"center_x","name":"中心横向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"center_y","name":"中心纵向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"radius","name":"作用半径","type":"slider","default":0.72,"min":0.05,"max":1.5,"decimals":3},{"id":"softness","name":"边缘柔和度","type":"slider","default":0.45,"min":0.001,"max":1,"decimals":3},{"id":"strength","name":"暗角强度","type":"slider","default":0.65,"min":0,"max":1,"decimals":3},{"id":"roundness","name":"椭圆比例","type":"slider","default":1,"min":0.25,"max":3,"decimals":3}]}"#;

#[cfg(advanced_chromatic)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.chromatic","name":"镜头色散","category":"扭曲","version":"1.0.0","author":"效果工坊","description":"按方向分离红蓝通道，中心保持清晰，边缘产生可控彩色折射。","params":[{"id":"shift","name":"色散距离","type":"slider","default":8,"min":0,"max":48,"decimals":2},{"id":"angle","name":"色散方向","type":"slider","default":0,"min":0,"max":360,"decimals":1},{"id":"falloff","name":"边缘递增","type":"slider","default":1,"min":0,"max":3,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_kaleidoscope)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.kaleidoscope","name":"万花筒","category":"风格化","version":"1.0.0","author":"效果工坊","description":"围绕画面中心镜像重复图像，支持扇区数量、旋转和缩放调整。","params":[{"id":"segments","name":"重复扇区","type":"slider","default":8,"min":2,"max":32,"decimals":0},{"id":"rotation","name":"旋转角度","type":"slider","default":0,"min":0,"max":360,"decimals":1},{"id":"zoom","name":"图案缩放","type":"slider","default":1,"min":0.2,"max":3,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_grain)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.film-grain","name":"胶片颗粒","category":"风格化","version":"1.0.0","author":"效果工坊","description":"生成随时间变化的细腻胶片颗粒，可调整颗粒尺寸、强度和彩色噪点比例。","params":[{"id":"amount","name":"颗粒强度","type":"slider","default":0.12,"min":0,"max":0.8,"decimals":3},{"id":"size","name":"颗粒尺寸","type":"slider","default":1,"min":1,"max":12,"decimals":1},{"id":"seed","name":"随机种子","type":"slider","default":17,"min":0,"max":1000,"decimals":0},{"id":"color_noise","name":"彩色颗粒比例","type":"slider","default":0.15,"min":0,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_pixelate)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.pixelate","name":"像素马赛克","category":"风格化","version":"1.0.0","author":"效果工坊","description":"把画面重采样为可调大小的像素块，适合复古像素和数字化风格。","params":[{"id":"block","name":"像素块大小","type":"slider","default":10,"min":2,"max":128,"decimals":0},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_edge)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.edge","name":"轮廓描边","category":"绘制与边缘","version":"1.0.0","author":"效果工坊","description":"检测画面亮度变化并强化轮廓，支持边缘阈值、柔和度和描边强度。","params":[{"id":"strength","name":"描边强度","type":"slider","default":0.8,"min":0,"max":2,"decimals":2},{"id":"threshold","name":"边缘阈值","type":"slider","default":0.12,"min":0,"max":1,"decimals":3},{"id":"softness","name":"边缘柔和度","type":"slider","default":0.2,"min":0,"max":1,"decimals":3},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_scanlines)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.scanlines","name":"复古扫描线","category":"风格化","version":"1.0.0","author":"效果工坊","description":"叠加可动画的显示器扫描线，控制线条密度、暗度、滚动速度和相位。","params":[{"id":"density","name":"扫描线密度","type":"slider","default":0.5,"min":0.02,"max":2,"decimals":3},{"id":"strength","name":"线条暗度","type":"slider","default":0.25,"min":0,"max":0.9,"decimals":3},{"id":"speed","name":"滚动速度","type":"slider","default":1,"min":-8,"max":8,"decimals":2},{"id":"phase","name":"相位偏移","type":"slider","default":0,"min":0,"max":6.283,"decimals":3},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_glitch)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.glitch","name":"数字故障切片","category":"扭曲","version":"1.0.0","author":"效果工坊","description":"随时间变化的水平切片错位效果，支持故障幅度、切片密度、随机种子和动画速度。","params":[{"id":"amount","name":"错位幅度","type":"slider","default":12,"min":0,"max":120,"decimals":1},{"id":"slices","name":"切片密度","type":"slider","default":18,"min":1,"max":120,"decimals":0},{"id":"seed","name":"随机种子","type":"slider","default":31,"min":0,"max":1000,"decimals":0},{"id":"speed","name":"动画速度","type":"slider","default":6,"min":0,"max":30,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;


#[cfg(advanced_cube3d)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.3d-cube","name":"立体方块","category":"三维","version":"1.0.0","author":"效果工坊","description":"将图层贴附到可旋转的透视立方体表面，支持三轴旋转、大小、透视与方向光照。","params":[{"id":"rotation_x","name":"X轴旋转","type":"slider","default":-18,"min":-360,"max":360,"decimals":1},{"id":"rotation_y","name":"Y轴旋转","type":"slider","default":28,"min":-360,"max":360,"decimals":1},{"id":"rotation_z","name":"Z轴旋转","type":"slider","default":0,"min":-360,"max":360,"decimals":1},{"id":"scale","name":"模型大小","type":"slider","default":1,"min":0.3,"max":1.8,"decimals":2},{"id":"perspective","name":"透视强度","type":"slider","default":0.7,"min":0.1,"max":1.5,"decimals":2},{"id":"light_angle","name":"光照方向","type":"slider","default":135,"min":0,"max":360,"decimals":1},{"id":"ambient","name":"环境光","type":"slider","default":0.25,"min":0,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_sphere3d)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.3d-sphere","name":"立体球体","category":"三维","version":"1.0.0","author":"效果工坊","description":"把图层映射到带透视和方向光照的球面，可制作行星、球形屏幕与球面包装效果。","params":[{"id":"rotation_x","name":"X轴旋转","type":"slider","default":0,"min":-360,"max":360,"decimals":1},{"id":"rotation_y","name":"Y轴旋转","type":"slider","default":25,"min":-360,"max":360,"decimals":1},{"id":"rotation_z","name":"Z轴旋转","type":"slider","default":0,"min":-360,"max":360,"decimals":1},{"id":"scale","name":"模型大小","type":"slider","default":1,"min":0.3,"max":1.8,"decimals":2},{"id":"perspective","name":"透视强度","type":"slider","default":0.7,"min":0.1,"max":1.5,"decimals":2},{"id":"light_angle","name":"光照方向","type":"slider","default":135,"min":0,"max":360,"decimals":1},{"id":"ambient","name":"环境光","type":"slider","default":0.25,"min":0,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_cylinder3d)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.3d-cylinder","name":"立体圆柱","category":"三维","version":"1.0.0","author":"效果工坊","description":"将图层映射到圆柱曲面并生成透视、旋转和方向光照，适合立体字牌与包装展示。","params":[{"id":"rotation_x","name":"X轴旋转","type":"slider","default":0,"min":-360,"max":360,"decimals":1},{"id":"rotation_y","name":"Y轴旋转","type":"slider","default":25,"min":-360,"max":360,"decimals":1},{"id":"rotation_z","name":"Z轴旋转","type":"slider","default":0,"min":-360,"max":360,"decimals":1},{"id":"scale","name":"模型大小","type":"slider","default":1,"min":0.3,"max":1.8,"decimals":2},{"id":"perspective","name":"透视强度","type":"slider","default":0.7,"min":0.1,"max":1.5,"decimals":2},{"id":"light_angle","name":"光照方向","type":"slider","default":135,"min":0,"max":360,"decimals":1},{"id":"ambient","name":"环境光","type":"slider","default":0.25,"min":0,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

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
        let mut buffer = cell.borrow_mut();
        let words = (bytes.max(0) as usize).div_ceil(8);
        if buffer.len() < words { buffer.resize(words, 0); }
        buffer.as_mut_ptr() as i32
    })
}

fn sample(p: &[[f32;4]], w: usize, h: usize, x: f32, y: f32) -> [f32;4] {
    let x = if x.is_finite() { x.clamp(0.0, w.saturating_sub(1) as f32) } else { 0.0 };
    let y = if y.is_finite() { y.clamp(0.0, h.saturating_sub(1) as f32) } else { 0.0 };
    let x0=x.floor() as usize; let y0=y.floor() as usize;
    let x1=(x0+1).min(w-1); let y1=(y0+1).min(h-1);
    let tx=x-x0 as f32; let ty=y-y0 as f32;
    let a=p[y0*w+x0]; let b=p[y0*w+x1]; let c=p[y1*w+x0]; let d=p[y1*w+x1];
    let mut out=[0.0;4];
    for k in 0..4 { let top=a[k]+(b[k]-a[k])*tx; let bottom=c[k]+(d[k]-c[k])*tx; out[k]=top+(bottom-top)*ty; }
    out
}
fn luma(p: [f32;4]) -> f32 { p[0]*0.2126 + p[1]*0.7152 + p[2]*0.0722 }
fn mix_frame(dst: &mut [[f32;4]], src: &[[f32;4]], changed: &[[f32;4]], amount: f32) {
    let a=amount.clamp(0.0,1.0);
    for i in 0..dst.len() { for c in 0..3 { dst[i][c]=src[i][c]*(1.0-a)+changed[i][c]*a; } dst[i][3]=src[i][3]; }
}
fn hash(x: u32, y: u32, seed: u32) -> f32 {
    let mut n=x.wrapping_mul(0x9E3779B1) ^ y.wrapping_mul(0x85EBCA77) ^ seed.wrapping_mul(0xC2B2AE3D);
    n ^= n >> 16; n=n.wrapping_mul(0x7FEB352D); n ^= n >> 15; n=n.wrapping_mul(0x846CA68B); n ^= n >> 16;
    (n as f64 / u32::MAX as f64) as f32
}

#[cfg(advanced_vignette)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let cx=p[0].clamp(0.0,1.0) as f32*w as f32;
    let cy=p[1].clamp(0.0,1.0) as f32*h as f32;
    let radius=(p[2].clamp(0.05,1.5) as f32)*(w.min(h) as f32*0.72);
    let softness=p[3].clamp(0.001,1.0) as f32;
    let strength=p[4].clamp(0.0,1.0) as f32;
    let roundness=p[5].clamp(0.25,3.0) as f32;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let i=y*w+x; let dx=(x as f32-cx)/(w.min(h).max(1) as f32);
        let dy=(y as f32-cy)/(w.min(h).max(1) as f32)*roundness;
        let d=(dx*dx+dy*dy).sqrt()*(w.min(h) as f32)/radius.max(1.0);
        let t=((d-(1.0-softness))/softness).clamp(0.0,1.0);
        let smooth=t*t*(3.0-2.0*t);
        let factor=1.0-strength*smooth;
        for c in 0..3 { frame[i][c]=src[i][c]*factor; }
    }}
    0
}
#[cfg(advanced_chromatic)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let shift=p[0].clamp(0.0,48.0) as f32;
    let angle=(p[1] as f32).to_radians(); let fall=p[2].clamp(0.0,3.0) as f32; let mix=(p[3]/100.0).clamp(0.0,1.0) as f32;
    let ux=angle.cos(); let uy=angle.sin(); let cx=(w as f32-1.0)*0.5; let cy=(h as f32-1.0)*0.5;
    let diag=((w as f32).powi(2)+(h as f32).powi(2)).sqrt().max(1.0);
    let mut changed=src.clone();
    for y in 0..h { for x in 0..w {
        let i=y*w+x; let nx=x as f32-cx; let ny=y as f32-cy;
        let radial=((nx*nx+ny*ny).sqrt()/diag*2.0).clamp(0.0,1.0).powf(fall.max(0.01));
        let d=shift*radial;
        let red=sample(&src,w,h,x as f32+ux*d,y as f32+uy*d);
        let blue=sample(&src,w,h,x as f32-ux*d,y as f32-uy*d);
        changed[i][0]=red[0]; changed[i][2]=blue[2]; changed[i][1]=src[i][1];
    }}
    mix_frame(frame,&src,&changed,mix); 0
}
#[cfg(advanced_kaleidoscope)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let segments=p[0].round().clamp(2.0,32.0) as f32;
    let rotation=(p[1] as f32).to_radians(); let zoom=p[2].clamp(0.2,3.0) as f32; let mix=(p[3]/100.0).clamp(0.0,1.0) as f32;
    let cx=(w as f32-1.0)*0.5; let cy=(h as f32-1.0)*0.5; let sector=std::f32::consts::TAU/segments;
    let mut changed=src.clone();
    for y in 0..h { for x in 0..w {
        let i=y*w+x; let dx=(x as f32-cx)/zoom; let dy=(y as f32-cy)/zoom;
        let r=(dx*dx+dy*dy).sqrt(); let a=dy.atan2(dx)-rotation;
        let mut local=a.rem_euclid(sector); if local>sector*0.5 { local=sector-local; }
        let theta=local+rotation; changed[i]=sample(&src,w,h,cx+r*theta.cos(),cy+r*theta.sin());
    }}
    mix_frame(frame,&src,&changed,mix); 0
}
#[cfg(advanced_grain)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64],time:f64)->i32 {
    let amount=p[0].clamp(0.0,0.8) as f32; let size=p[1].clamp(1.0,12.0) as usize;
    let seed=p[2].clamp(0.0,1000.0) as u32 ^ ((time.max(0.0)*24.0).floor() as u32);
    let color=p[3].clamp(0.0,1.0) as f32; let mix=(p[4]/100.0).clamp(0.0,1.0) as f32;
    let src=frame.to_vec(); let mut changed=src.clone();
    for y in 0..h { for x in 0..w {
        let i=y*w+x; let n=hash((x/size) as u32,(y/size) as u32,seed)*2.0-1.0;
        let r=hash((x/size) as u32+19,(y/size) as u32+31,seed^0x12345)*2.0-1.0;
        let g=hash((x/size) as u32+47,(y/size) as u32+11,seed^0x6789A)*2.0-1.0;
        let b=hash((x/size) as u32+73,(y/size) as u32+59,seed^0xABCDE)*2.0-1.0;
        let mono=n*amount; let noise=[mono*(1.0-color)+r*amount*color,mono*(1.0-color)+g*amount*color,mono*(1.0-color)+b*amount*color];
        for c in 0..3 { changed[i][c]=(src[i][c]+noise[c]).clamp(0.0,1.0); }
    }}
    mix_frame(frame,&src,&changed,mix); 0
}
#[cfg(advanced_pixelate)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let block=p[0].round().clamp(2.0,128.0) as usize; let mix=(p[1]/100.0).clamp(0.0,1.0) as f32;
    let mut changed=src.clone();
    for y in 0..h { for x in 0..w {
        let sx=((x/block)*block+block/2).min(w-1); let sy=((y/block)*block+block/2).min(h-1);
        changed[y*w+x]=src[sy*w+sx];
    }}
    mix_frame(frame,&src,&changed,mix); 0
}
#[cfg(advanced_edge)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let strength=p[0].clamp(0.0,2.0) as f32; let threshold=p[1].clamp(0.0,1.0) as f32;
    let softness=p[2].clamp(0.0,1.0) as f32; let mix=(p[3]/100.0).clamp(0.0,1.0) as f32; let mut changed=src.clone();
    for y in 0..h { for x in 0..w {
        let xm=x.saturating_sub(1); let xp=(x+1).min(w-1); let ym=y.saturating_sub(1); let yp=(y+1).min(h-1);
        let gx=luma(src[ym*w+xp])+2.0*luma(src[y*w+xp])+luma(src[yp*w+xp])-luma(src[ym*w+xm])-2.0*luma(src[y*w+xm])-luma(src[yp*w+xm]);
        let gy=luma(src[yp*w+xm])+2.0*luma(src[yp*w+x])+luma(src[yp*w+xp])-luma(src[ym*w+xm])-2.0*luma(src[ym*w+x])-luma(src[ym*w+xp]);
        let edge=(gx*gx+gy*gy).sqrt(); let t=((edge-threshold)/(softness+0.001)).clamp(0.0,1.0);
        let ink=(t*strength).clamp(0.0,1.0); let i=y*w+x;
        for c in 0..3 { changed[i][c]=src[i][c]*(1.0-ink); }
    }}
    mix_frame(frame,&src,&changed,mix); 0
}
#[cfg(advanced_scanlines)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64],time:f64)->i32 {
    let density=p[0].clamp(0.02,2.0) as f32; let strength=p[1].clamp(0.0,0.9) as f32;
    let speed=p[2].clamp(-8.0,8.0) as f32; let phase=p[3] as f32; let mix=(p[4]/100.0).clamp(0.0,1.0) as f32;
    let src=frame.to_vec(); let mut changed=src.clone();
    for y in 0..h { let wave=(0.5+0.5*((y as f32*density*std::f32::consts::TAU+phase+time as f32*speed).cos())).powf(2.0);
        let factor=1.0-strength*wave;
        for x in 0..w { let i=y*w+x; for c in 0..3 { changed[i][c]=src[i][c]*factor; } }
    }
    mix_frame(frame,&src,&changed,mix); 0
}
#[cfg(advanced_glitch)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64],time:f64)->i32 {
    let amount=p[0].clamp(0.0,120.0) as i32; let slices=p[1].round().clamp(1.0,120.0) as usize;
    let seed=p[2].clamp(0.0,1000.0) as u32; let speed=p[3].clamp(0.0,30.0) as f64;
    let mix=(p[4]/100.0).clamp(0.0,1.0) as f32; let src=frame.to_vec(); let mut changed=src.clone();
    let frame_id=(time.max(0.0)*speed).floor() as u32; let band=(h/slices).max(1);
    for y in 0..h {
        let slice=(y/band) as u32; let n=hash(slice,frame_id,seed);
        let offset=((n*2.0-1.0)*amount as f32).round() as isize;
        for x in 0..w {
            let sx=(x as isize+offset).rem_euclid(w as isize) as usize; changed[y*w+x]=src[y*w+sx];
        }
    }
    mix_frame(frame,&src,&changed,mix); 0
}


fn rotate3(v:[f32;3], ax:f32, ay:f32, az:f32)->[f32;3] {
    let (sx,cx)=ax.sin_cos(); let (sy,cy)=ay.sin_cos(); let (sz,cz)=az.sin_cos();
    let x1=v[0]; let y1=v[1]*cx-v[2]*sx; let z1=v[1]*sx+v[2]*cx;
    let x2=x1*cy+z1*sy; let y2=y1; let z2=-x1*sy+z1*cy;
    [x2*cz-y2*sz,x2*sz+y2*cz,z2]
}
fn shade(rgb:[f32;4],normal:[f32;3],light_angle:f32,ambient:f32)->[f32;4] {
    let a=light_angle.to_radians();
    let light=[a.cos()*0.45,0.72,a.sin()*0.45];
    let len=(light[0]*light[0]+light[1]*light[1]+light[2]*light[2]).sqrt().max(1e-5);
    let dot=(normal[0]*light[0]/len+normal[1]*light[1]/len+normal[2]*light[2]/len).max(0.0);
    let factor=(ambient.clamp(0.0,1.0)+(1.0-ambient.clamp(0.0,1.0))*dot).clamp(0.0,1.5);
    [rgb[0]*factor,rgb[1]*factor,rgb[2]*factor,rgb[3]]
}
fn object_ray(x:usize,y:usize,w:usize,h:usize,focal:f32)->([f32;3],[f32;3]) {
    let aspect=w as f32/h.max(1) as f32;
    let sx=(((x as f32+0.5)/w as f32)*2.0-1.0)*aspect/focal.max(0.1);
    let sy=(1.0-((y as f32+0.5)/h as f32)*2.0)/focal.max(0.1);
    let d=[sx,sy,1.0]; let len=(d[0]*d[0]+d[1]*d[1]+d[2]*d[2]).sqrt();
    ([0.0,0.0,-4.0],[d[0]/len,d[1]/len,d[2]/len])
}
fn mix_object(dst:&mut [[f32;4]],original:&[[f32;4]],rendered:&[[f32;4]],mix:f32) {
    let a=mix.clamp(0.0,1.0);
    for i in 0..dst.len() {
        for c in 0..3 { dst[i][c]=original[i][c]*(1.0-a)+rendered[i][c]*a; }
        dst[i][3]=original[i][3]*(1.0-a)+rendered[i][3]*a;
    }
}
#[cfg(advanced_cube3d)]
fn render_cube(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let mut out=vec![[0.0_f32;4];frame.len()];
    let ax=-(p[0] as f32).to_radians(); let ay=-(p[1] as f32).to_radians(); let az=-(p[2] as f32).to_radians();
    let scale=p[3].clamp(0.3,1.8) as f32; let focal=0.7+p[4].clamp(0.1,1.5) as f32*1.1;
    let light=p[5] as f32; let ambient=p[6] as f32; let mix=(p[7]/100.0) as f32;
    for y in 0..h { for x in 0..w {
        let (o,d)=object_ray(x,y,w,h,focal);
        let o=rotate3(o,ax,ay,az); let d=rotate3(d,ax,ay,az);
        let o=[o[0]/scale,o[1]/scale,o[2]/scale]; let d=[d[0]/scale,d[1]/scale,d[2]/scale];
        let mut near=0.0_f32; let mut far=f32::INFINITY; let mut near_axis=0usize; let mut near_sign=1.0_f32;
        let mut valid=true;
        for axis in 0..3 {
            if d[axis].abs()<1e-6 { if o[axis] < -1.0 || o[axis]>1.0 { valid=false; break; } }
            else {
                let t1=(-1.0-o[axis])/d[axis]; let t2=(1.0-o[axis])/d[axis];
                let (lo,hi,sign)=if t1<t2 {(t1,t2,-1.0)} else {(t2,t1,1.0)};
                if lo>near {near=lo;near_axis=axis;near_sign=sign;}
                far=far.min(hi);
            }
        }
        if !valid || far<near || far<=0.0 { continue; }
        let t=if near>0.0 {near} else {far};
        let hit=[o[0]+d[0]*t,o[1]+d[1]*t,o[2]+d[2]*t];
        let mut n=[0.0_f32;3]; n[near_axis]=near_sign;
        if near<=0.0 { let axis=(0..3).max_by(|a,b| hit[*a].abs().total_cmp(&hit[*b].abs())).unwrap_or(2); n=[0.0;3]; n[axis]=hit[axis].signum(); }
        let (u,v)=match near_axis {
            0 => (if n[0]>0.0 {(1.0-hit[2])*0.5} else {(hit[2]+1.0)*0.5},(1.0-hit[1])*0.5),
            1 => ((hit[0]+1.0)*0.5,if n[1]>0.0 {(hit[2]+1.0)*0.5} else {(1.0-hit[2])*0.5}),
            _ => (if n[2]>0.0 {(hit[0]+1.0)*0.5} else {(1.0-hit[0])*0.5},(1.0-hit[1])*0.5),
        };
        let tex=sample(&src,w,h,u.clamp(0.0,1.0)*(w-1) as f32,v.clamp(0.0,1.0)*(h-1) as f32);
        let world_n=rotate3(n,-ax,-ay,-az);
        out[y*w+x]=shade(tex,world_n,light,ambient);
    }}
    mix_object(frame,&src,&out,mix); 0
}
#[cfg(advanced_sphere3d)]
fn render_sphere(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let mut out=vec![[0.0_f32;4];frame.len()];
    let ax=-(p[0] as f32).to_radians(); let ay=-(p[1] as f32).to_radians(); let az=-(p[2] as f32).to_radians();
    let scale=p[3].clamp(0.3,1.8) as f32; let focal=0.7+p[4].clamp(0.1,1.5) as f32*1.1;
    let light=p[5] as f32; let ambient=p[6] as f32; let mix=(p[7]/100.0) as f32;
    for y in 0..h { for x in 0..w {
        let (o,d)=object_ray(x,y,w,h,focal);
        let o=rotate3(o,ax,ay,az); let d=rotate3(d,ax,ay,az);
        let o=[o[0]/scale,o[1]/scale,o[2]/scale]; let d=[d[0]/scale,d[1]/scale,d[2]/scale];
        let b=2.0*(o[0]*d[0]+o[1]*d[1]+o[2]*d[2]); let c=o[0]*o[0]+o[1]*o[1]+o[2]*o[2]-1.0;
        let disc=b*b-4.0*c; if disc<0.0 {continue;}
        let t=(-b-disc.sqrt())*0.5; if t<=0.0 {continue;}
        let hit=[o[0]+d[0]*t,o[1]+d[1]*t,o[2]+d[2]*t];
        let len=(hit[0]*hit[0]+hit[1]*hit[1]+hit[2]*hit[2]).sqrt().max(1e-5);
        let n=[hit[0]/len,hit[1]/len,hit[2]/len];
        let u=n[2].atan2(n[0])/std::f32::consts::TAU+0.5; let v=n[1].clamp(-1.0,1.0).acos()/std::f32::consts::PI;
        let tex=sample(&src,w,h,u*(w-1) as f32,v*(h-1) as f32);
        out[y*w+x]=shade(tex,rotate3(n,-ax,-ay,-az),light,ambient);
    }}
    mix_object(frame,&src,&out,mix); 0
}
#[cfg(advanced_cylinder3d)]
fn render_cylinder(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let mut out=vec![[0.0_f32;4];frame.len()];
    let ax=-(p[0] as f32).to_radians(); let ay=-(p[1] as f32).to_radians(); let az=-(p[2] as f32).to_radians();
    let scale=p[3].clamp(0.3,1.8) as f32; let focal=0.7+p[4].clamp(0.1,1.5) as f32*1.1;
    let light=p[5] as f32; let ambient=p[6] as f32; let mix=(p[7]/100.0) as f32; let radius=0.78_f32;
    for y in 0..h { for x in 0..w {
        let (o,d)=object_ray(x,y,w,h,focal);
        let o=rotate3(o,ax,ay,az); let d=rotate3(d,ax,ay,az);
        let o=[o[0]/scale,o[1]/scale,o[2]/scale]; let d=[d[0]/scale,d[1]/scale,d[2]/scale];
        let aa=d[0]*d[0]+d[2]*d[2]; let bb=2.0*(o[0]*d[0]+o[2]*d[2]); let cc=o[0]*o[0]+o[2]*o[2]-radius*radius;
        let mut best=f32::INFINITY; let mut normal=[0.0_f32;3]; let mut cap=false;
        let disc=bb*bb-4.0*aa*cc;
        if aa>1e-6 && disc>=0.0 {
            for t in [(-bb-disc.sqrt())/(2.0*aa),(-bb+disc.sqrt())/(2.0*aa)] {
                let yy=o[1]+d[1]*t;
                if t>0.0 && t<best && yy>=-1.0 && yy<=1.0 { best=t; let hx=o[0]+d[0]*t; let hz=o[2]+d[2]*t; let l=(hx*hx+hz*hz).sqrt().max(1e-5); normal=[hx/l,0.0,hz/l]; cap=false; }
            }
        }
        if d[1].abs()>1e-6 {
            for sign in [-1.0_f32,1.0] {
                let t=(sign-o[1])/d[1]; let hx=o[0]+d[0]*t; let hz=o[2]+d[2]*t;
                if t>0.0 && t<best && hx*hx+hz*hz<=radius*radius { best=t; normal=[0.0,sign,0.0]; cap=true; }
            }
        }
        if !best.is_finite() {continue;}
        let hit=[o[0]+d[0]*best,o[1]+d[1]*best,o[2]+d[2]*best];
        let (u,v)=if cap { ((hit[0]/radius+1.0)*0.5,(hit[2]/radius+1.0)*0.5) }
                   else { (hit[2].atan2(hit[0])/std::f32::consts::TAU+0.5,(hit[1]+1.0)*0.5) };
        let tex=sample(&src,w,h,u.clamp(0.0,1.0)*(w-1) as f32,v.clamp(0.0,1.0)*(h-1) as f32);
        out[y*w+x]=shade(tex,rotate3(normal,-ax,-ay,-az),light,ambient);
    }}
    mix_object(frame,&src,&out,mix); 0
}


#[cfg(test)]
mod advanced_effect_tests {
    fn source_frame(width:usize,height:usize)->Vec<[f32;4]> {
        let mut result=Vec::with_capacity(width*height);
        for y in 0..height { for x in 0..width {
            result.push([x as f32/width as f32,y as f32/height as f32,(x+y) as f32/(width+height) as f32,1.0]);
        }}
        result
    }
    fn check(frame:Vec<[f32;4]>,before:&[[f32;4]]) {
        assert!(frame.iter().flatten().all(|v|v.is_finite()),"effect output contains non-finite pixels");
        assert!(frame.iter().zip(before).any(|(a,b)|(0..4).any(|c|(a[c]-b[c]).abs()>1e-4)),"effect did not change the test frame");
    }
    #[test]
    fn advanced_effect_renders_a_finite_nontrivial_frame() {
        let (w,h)=(32usize,32usize);
        let before=source_frame(w,h);
        let mut frame=before.clone();
        #[cfg(advanced_vignette)] { super::render(&mut frame,w,h,&[0.5,0.5,0.72,0.45,0.65,1.0]); }
        #[cfg(advanced_chromatic)] { super::render(&mut frame,w,h,&[12.0,45.0,1.0,100.0]); }
        #[cfg(advanced_kaleidoscope)] { super::render(&mut frame,w,h,&[8.0,0.0,1.0,100.0]); }
        #[cfg(advanced_grain)] { super::render(&mut frame,w,h,&[0.25,1.0,17.0,0.3,100.0],1.0); }
        #[cfg(advanced_pixelate)] { super::render(&mut frame,w,h,&[6.0,100.0]); }
        #[cfg(advanced_edge)] { super::render(&mut frame,w,h,&[0.8,0.03,0.2,100.0]); }
        #[cfg(advanced_scanlines)] { super::render(&mut frame,w,h,&[0.5,0.35,1.0,0.0,100.0],1.0); }
        #[cfg(advanced_glitch)] { super::render(&mut frame,w,h,&[18.0,12.0,31.0,6.0,100.0],1.0); }
        #[cfg(advanced_cube3d)] { super::render_cube(&mut frame,w,h,&[-18.0,28.0,0.0,1.0,0.7,135.0,0.25,100.0]); }
        #[cfg(advanced_sphere3d)] { super::render_sphere(&mut frame,w,h,&[0.0,25.0,0.0,1.0,0.7,135.0,0.25,100.0]); }
        #[cfg(advanced_cylinder3d)] { super::render_cylinder(&mut frame,w,h,&[0.0,25.0,0.0,1.0,0.7,135.0,0.25,100.0]); }
        check(frame,&before);
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn ec_render(pixels:i32,width:i32,height:i32,params:i32,nparams:i32,time:f64,_scale:f64)->i32 {
    if width<=0 || height<=0 || nparams<1 { return 1; }
    let Some(count)=(width as usize).checked_mul(height as usize) else { return 1; };
    if count==0 || count>16_000_000 { return 1; }
    let needed = {
        #[cfg(advanced_vignette)] { 6 }
        #[cfg(advanced_chromatic)] { 4 }
        #[cfg(advanced_kaleidoscope)] { 4 }
        #[cfg(advanced_grain)] { 5 }
        #[cfg(advanced_pixelate)] { 2 }
        #[cfg(advanced_edge)] { 4 }
        #[cfg(advanced_scanlines)] { 5 }
        #[cfg(advanced_glitch)] { 5 }
        #[cfg(advanced_cube3d)] { 8 }
        #[cfg(advanced_sphere3d)] { 8 }
        #[cfg(advanced_cylinder3d)] { 8 }
    };
    if nparams<needed { return 1; }
    let values=unsafe { std::slice::from_raw_parts(params as *const f64,nparams as usize) };
    let frame=unsafe { std::slice::from_raw_parts_mut(pixels as *mut [f32;4],count) };
    let w=width as usize; let h=height as usize;
    #[cfg(advanced_vignette)] { render(frame,w,h,values) }
    #[cfg(advanced_chromatic)] { render(frame,w,h,values) }
    #[cfg(advanced_kaleidoscope)] { render(frame,w,h,values) }
    #[cfg(advanced_grain)] { render(frame,w,h,values,time) }
    #[cfg(advanced_pixelate)] { render(frame,w,h,values) }
    #[cfg(advanced_edge)] { render(frame,w,h,values) }
    #[cfg(advanced_scanlines)] { render(frame,w,h,values,time) }
    #[cfg(advanced_glitch)] { render(frame,w,h,values,time) }
    #[cfg(advanced_cube3d)] { render_cube(frame,w,h,values) }
    #[cfg(advanced_sphere3d)] { render_sphere(frame,w,h,values) }
    #[cfg(advanced_cylinder3d)] { render_cylinder(frame,w,h,values) }
}
