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
    let diag=((w*w+h*h) as f32).sqrt().max(1.0);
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
}
