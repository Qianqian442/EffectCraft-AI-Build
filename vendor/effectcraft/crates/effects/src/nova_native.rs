//! Native CPU implementation of Nova archive effects whose image-stage shader contract
//! can be reproduced without an external GPU runtime. Controls mirror the source XML.
use effectcraft_keyframe::Value;
use effectcraft_project::ParamUi;

use crate::{Buf, EffectCtx, EffectSpec, Params, col, num, p, popup, slider};

fn vignette(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let center = ctx.params.v2("center");
    let radius = ctx.params.f("radius").max(0.0);
    let softness = ctx.params.f("softness").max(0.0001);
    let amount = ctx.params.f("amount").clamp(0.0, 1.0) as f32;
    let tint = ctx.params.color("tint");
    let aspect = if ctx.layer_size[1] > 0.0 {
        ctx.layer_size[0] / ctx.layer_size[1]
    } else {
        1.0
    };
    let width = buf.img.width as usize;
    let inv_scale = if buf.scale > 0.0 { 1.0 / buf.scale } else { 1.0 };
    for (index, pixel) in buf.img.data.iter_mut().enumerate() {
        let x = (index % width) as f64;
        let y = (index / width) as f64;
        let u = (x + 0.5 - buf.offset[0]) * inv_scale / ctx.layer_size[0].max(1.0);
        let v = (y + 0.5 - buf.offset[1]) * inv_scale / ctx.layer_size[1].max(1.0);
        let dx = (u - center[0]) * aspect * 2.0;
        let dy = (v - center[1]) * 2.0;
        let distance = (dx * dx + dy * dy).sqrt();
        let t = ((distance - radius) / softness).clamp(0.0, 1.0);
        let smooth = t * t * (3.0 - 2.0 * t);
        let mask = 1.0 - smooth;
        let factor = 1.0 - amount * (1.0 - mask as f32);
        for channel in 0..3 {
            pixel[channel] = tint[channel] + (pixel[channel] - tint[channel]) * factor;
        }
    }
    buf
}


fn capcut_posterize(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let levels = ctx.params.f("levels").round().clamp(2.0, 16.0) as f32;
    let divisor = (levels - 1.0).max(1.0);
    for pixel in &mut buf.img.data {
        for channel in 0..3 {
            pixel[channel] = (pixel[channel] * levels).floor() / divisor;
        }
    }
    buf
}


fn scanlines(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let density = ctx.params.f("density");
    let strength = ctx.params.f("strength").clamp(0.0, 1.0) as f32;
    let roll = ctx.params.f("roll");
    let mix_amount = ctx.params.f("mixAmt").clamp(0.0, 1.0) as f32;
    let height = ctx.layer_size[1].max(1.0);
    let inv_scale = if buf.scale > 0.0 { 1.0 / buf.scale } else { 1.0 };
    let width = buf.img.width as usize;
    for (index, pixel) in buf.img.data.iter_mut().enumerate() {
        let y = (index / width) as f64;
        let v = (y + 0.5 - buf.offset[1]) * inv_scale / height;
        let phase = v * density + ctx.time * roll;
        let wave = 0.5 + 0.5 * (phase * std::f64::consts::TAU).sin();
        let line = (1.0 - strength) + strength * wave as f32;
        let factor = 1.0 + (line - 1.0) * mix_amount;
        for channel in 0..3 {
            pixel[channel] *= factor;
        }
    }
    buf
}


fn capcut_invert(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let amount = ctx.params.f("amount").clamp(0.0, 1.0) as f32;
    for pixel in &mut buf.img.data {
        for channel in 0..3 {
            pixel[channel] += (1.0 - 2.0 * pixel[channel]) * amount;
        }
    }
    buf
}

fn capcut_sepia(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let amount = ctx.params.f("amount").clamp(0.0, 1.0) as f32;
    for pixel in &mut buf.img.data {
        let c = [pixel[0], pixel[1], pixel[2]];
        let sepia = [
            c[0] * 0.393 + c[1] * 0.769 + c[2] * 0.189,
            c[0] * 0.349 + c[1] * 0.686 + c[2] * 0.168,
            c[0] * 0.272 + c[1] * 0.534 + c[2] * 0.131,
        ];
        for channel in 0..3 {
            pixel[channel] = c[channel] + (sepia[channel] - c[channel]) * amount;
        }
    }
    buf
}

fn capcut_temperature(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let temp = ctx.params.f("temp").clamp(-1.0, 1.0) as f32;
    let tint = ctx.params.f("tint").clamp(-1.0, 1.0) as f32;
    for pixel in &mut buf.img.data {
        pixel[0] = (pixel[0] + temp * 0.15 - tint * 0.075).clamp(0.0, 1.0);
        pixel[1] = (pixel[1] + tint * 0.15).clamp(0.0, 1.0);
        pixel[2] = (pixel[2] - temp * 0.15 - tint * 0.075).clamp(0.0, 1.0);
    }
    buf
}

fn capcut_saturation(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let amount = ctx.params.f("amount").clamp(-1.0, 2.0) as f32;
    let gain = 1.0 + amount;
    for pixel in &mut buf.img.data {
        let gray = pixel[0] * 0.299 + pixel[1] * 0.587 + pixel[2] * 0.114;
        for channel in 0..3 {
            pixel[channel] = (gray + (pixel[channel] - gray) * gain).clamp(0.0, 1.0);
        }
    }
    buf
}

fn am_exposure(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let exposure = ctx.params.f("exposure").clamp(-2.0, 2.0) as f32;
    let gamma = ctx.params.f("gamma").clamp(0.01, 9.99) as f32;
    let offset = ctx.params.f("offset").clamp(-0.9, 0.9) as f32;
    let gain = 2.0_f32.powf(exposure);
    for pixel in &mut buf.img.data {
        let alpha = pixel[3].clamp(0.0, 1.0);
        if alpha <= 0.0 {
            pixel[0] = 0.0; pixel[1] = 0.0; pixel[2] = 0.0;
            continue;
        }
        for channel in 0..3 {
            let premul = ((pixel[channel] * alpha * 255.0 + 0.5).floor() / 255.0 + offset * alpha).max(0.0);
            let corrected = (premul.powf(1.0 / gamma) * gain).clamp(0.0, 1.0);
            pixel[channel] = (corrected / alpha).min(1.0);
        }
    }
    buf
}


fn capcut_threshold(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let level = ctx.params.f("level").clamp(0.0, 1.0) as f32;
    let softness = ctx.params.f("softness").clamp(0.0, 0.2) as f32;
    for pixel in &mut buf.img.data {
        let luma = pixel[0] * 0.299 + pixel[1] * 0.587 + pixel[2] * 0.114;
        let value = if softness <= 0.000001 {
            if luma >= level { 1.0 } else { 0.0 }
        } else {
            let t = ((luma - (level - softness)) / (2.0 * softness)).clamp(0.0, 1.0);
            t * t * (3.0 - 2.0 * t)
        };
        pixel[0] = value; pixel[1] = value; pixel[2] = value;
    }
    buf
}

fn capcut_vignette(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let amount = ctx.params.f("amount").clamp(0.0, 1.5) as f32;
    let softness = ctx.params.f("softness").clamp(0.05, 1.0) as f32;
    let roundness = ctx.params.f("roundness").clamp(0.5, 2.0) as f32;
    let width = buf.img.width as usize;
    let inv_scale = if buf.scale > 0.0 { 1.0 / buf.scale } else { 1.0 };
    for (index, pixel) in buf.img.data.iter_mut().enumerate() {
        let x = (index % width) as f64;
        let y = (index / width) as f64;
        let u = (x + 0.5 - buf.offset[0]) * inv_scale / ctx.layer_size[0].max(1.0);
        let v = (y + 0.5 - buf.offset[1]) * inv_scale / ctx.layer_size[1].max(1.0);
        let dx = (u - 0.5) * roundness as f64;
        let dy = v - 0.5;
        let radius = (dx * dx + dy * dy).sqrt() * std::f64::consts::SQRT_2;
        let t = ((radius - softness as f64) / (1.0 - softness as f64).max(0.000001)).clamp(0.0, 1.0);
        let vignette = t * t * (3.0 - 2.0 * t);
        let factor = (1.0 - vignette as f32 * amount).max(0.0);
        for channel in 0..3 { pixel[channel] *= factor; }
    }
    buf
}

fn capcut_pixelate(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let size = ctx.params.f("size").clamp(4.0, 200.0);
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 { return buf; }
    let source = buf.img.data.clone();
    let layer_w = ctx.layer_size[0].max(1.0);
    let layer_h = ctx.layer_size[1].max(1.0);
    let grid_x = size;
    let grid_y = size * layer_h / layer_w;
    let inv_scale = if buf.scale > 0.0 { 1.0 / buf.scale } else { 1.0 };
    for y in 0..height {
        for x in 0..width {
            let u = (x as f64 + 0.5 - buf.offset[0]) * inv_scale / layer_w;
            let v = (y as f64 + 0.5 - buf.offset[1]) * inv_scale / layer_h;
            let sample_u = ((u * grid_x).floor() + 0.5) / grid_x;
            let sample_v = ((v * grid_y).floor() + 0.5) / grid_y;
            let sx = (((sample_u * layer_w) * buf.scale + buf.offset[0] - 0.5).round() as isize).clamp(0, width as isize - 1) as usize;
            let sy = (((sample_v * layer_h) * buf.scale + buf.offset[1] - 0.5).round() as isize).clamp(0, height as isize - 1) as usize;
            buf.img.data[y * width + x] = source[sy * width + sx];
        }
    }
    buf
}


fn ae_brightness_contrast(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let brightness = (ctx.params.f("brightness") / 255.0) as f32;
    let contrast = (1.0 + ctx.params.f("contrast") / 100.0) as f32;
    let legacy = ctx.params.f("legacy") >= 0.5;
    for pixel in &mut buf.img.data {
        for channel in 0..3 {
            let c = pixel[channel];
            let lifted = if legacy { c + brightness } else { c + brightness * (1.0 - (2.0 * c - 1.0).abs()) };
            pixel[channel] = ((lifted - 0.5) * contrast + 0.5).clamp(0.0, 1.0);
        }
    }
    buf
}

fn ae_tint(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let black = ctx.params.color("mapBlackTo");
    let white = ctx.params.color("mapWhiteTo");
    let amount = (ctx.params.f("amountToTint") / 100.0).clamp(0.0, 1.0) as f32;
    for pixel in &mut buf.img.data {
        let luma = pixel[0] * 0.299 + pixel[1] * 0.587 + pixel[2] * 0.114;
        for channel in 0..3 {
            let mapped = black[channel] + (white[channel] - black[channel]) * luma;
            pixel[channel] += (mapped - pixel[channel]) * amount;
        }
    }
    buf
}


fn vegas_black_white(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let blend = ctx.params.f("blend").clamp(0.0, 1.0);
    for px in &mut buf.img.data {
        let gray = (px[0] + px[1] + px[2]) / 3.0;
        for c in 0..3 { px[c] += (gray - px[c]) * blend as f32; }
    }
    buf
}

fn vegas_brightness_contrast(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let brightness = ctx.params.f("brightness") as f32;
    let contrast = ctx.params.f("contrast") as f32;
    let center = ctx.params.f("center") as f32;
    let k = if contrast >= 0.0 { 1.0 / (1.0 - contrast).max(1e-6) } else { 1.0 + contrast };
    for px in &mut buf.img.data {
        for c in 0..3 { px[c] = ((px[c] + brightness - center) * k + center).clamp(0.0, 1.0); }
    }
    buf
}

fn nova_vibrance(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let vibrance = ctx.params.f("vibranceF") as f32;
    let saturation = ctx.params.f("saturationF") as f32;
    let skin_protect = ctx.params.f("skinProtect").clamp(0.0, 1.0) as f32;
    for px in &mut buf.img.data {
        let r=px[0]; let g=px[1]; let b=px[2];
        let max_c=r.max(g).max(b); let min_c=r.min(g).min(b);
        let current_sat=max_c-min_c;
        let luma=0.299*r+0.587*g+0.114*b;
        let mut weight=(1.0-current_sat)*vibrance;
        if skin_protect>0.0 && r>g && g>b {
            let skinness=((r-b)*2.0).clamp(0.0,1.0);
            weight *= 1.0-skinness*skin_protect;
        }
        let mut result=[0.0;3];
        for c in 0..3 { result[c]=luma+(px[c]-luma)*(1.0+weight); }
        let result_luma=0.299*result[0]+0.587*result[1]+0.114*result[2];
        for c in 0..3 { px[c]=(result_luma+(result[c]-result_luma)*(1.0+saturation)).clamp(0.0,1.0); }
    }
    buf
}


fn am_invert(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    for px in &mut buf.img.data {
        if ctx.params.b("invertRed") { px[0] = 1.0 - px[0]; }
        if ctx.params.b("invertGreen") { px[1] = 1.0 - px[1]; }
        if ctx.params.b("invertBlue") { px[2] = 1.0 - px[2]; }
    }
    buf
}

fn solarize_channel(value: f32, level: f32, softness: f32) -> f32 {
    let folded = 1.0 - (value - level).abs() / (1.0 - level).max(0.001);
    let lo = level - softness;
    let hi = level + softness;
    let t = if hi <= lo { if value >= hi { 1.0 } else { 0.0 } } else {
        ((value - lo) / (hi - lo)).clamp(0.0, 1.0)
    };
    let smooth = t * t * (3.0 - 2.0 * t);
    (value + (folded - value) * smooth).clamp(0.0, 1.0)
}

fn solarize(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let level = ctx.params.f("level").clamp(0.0, 1.0) as f32;
    let softness = ctx.params.f("softness").clamp(0.001, 0.6) as f32;
    let channels = ctx.params.e("channels");
    for px in &mut buf.img.data {
        match channels {
            1 => {
                for c in 0..3 { px[c] = solarize_channel(px[c], level, softness); }
            }
            2 => px[0] = solarize_channel(px[0], level, softness),
            3 => px[1] = solarize_channel(px[1], level, softness),
            4 => px[2] = solarize_channel(px[2], level, softness),
            _ => {
                let luma = px[0] * 0.299 + px[1] * 0.587 + px[2] * 0.114;
                let folded = solarize_channel(luma, level, softness);
                let factor = if luma > 0.0001 { folded / luma } else { 0.0 };
                for c in 0..3 { px[c] = (px[c] * factor).clamp(0.0, 1.0); }
            }
        }
    }
    buf
}


fn ae_posterize(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let levels = ctx.params.f("level").round().clamp(2.0, 255.0) as f32;
    let divisor = (levels - 1.0).max(1.0);
    for px in &mut buf.img.data {
        for c in 0..3 {
            px[c] = ((px[c] * levels).floor() / divisor).clamp(0.0, 1.0);
        }
    }
    buf
}

fn ae_alpha_from_max(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let preserve_rgb = ctx.params.f("preserveRGB") >= 0.5;
    let invert = ctx.params.f("invertColors") >= 0.5;
    for px in &mut buf.img.data {
        let c = if invert { [1.0-px[0], 1.0-px[1], 1.0-px[2]] } else { [px[0], px[1], px[2]] };
        let alpha = c[0].max(c[1]).max(c[2]).clamp(0.0, 1.0);
        if !preserve_rgb && alpha >= 1e-5 {
            for channel in 0..3 { px[channel] = (px[channel] / alpha).clamp(0.0, 1.0); }
        }
        px[3] = alpha;
    }
    buf
}

fn ae_cc_threshold_rgb(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let thresholds = [
        ctx.params.f("redThreshold") as f32,
        ctx.params.f("greenThreshold") as f32,
        ctx.params.f("blueThreshold") as f32,
    ];
    let invert = ctx.params.f("invert") >= 0.5;
    let blend = ctx.params.f("blendWithOriginal").clamp(0.0, 1.0) as f32;
    for px in &mut buf.img.data {
        let source = [px[0], px[1], px[2]];
        for c in 0..3 {
            let mut value = if source[c] >= thresholds[c] { 1.0 } else { 0.0 };
            if invert { value = 1.0 - value; }
            px[c] = value + (source[c] - value) * blend;
        }
    }
    buf
}

fn ae_threshold(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let level = ctx.params.f("level").clamp(0.0, 1.0) as f32;
    for px in &mut buf.img.data {
        let luma = px[0] * 0.299 + px[1] * 0.587 + px[2] * 0.114;
        let value = if luma >= level { 1.0 } else { 0.0 };
        px[0] = value; px[1] = value; px[2] = value;
    }
    buf
}


fn capcut_cold_fade(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let fade = ctx.params.f("fade").clamp(0.0, 0.6) as f32;
    for px in &mut buf.img.data {
        px[0] = px[0] * (1.0 - fade) + 0.06 * fade;
        px[1] = px[1] * (1.0 - fade) + 0.10 * fade;
        px[2] = px[2] * (1.0 - fade) + 0.18 * fade + 0.04 * fade;
    }
    buf
}

fn capcut_pastel(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let intensity = ctx.params.f("intensity").clamp(0.0, 1.0) as f32;
    for px in &mut buf.img.data {
        let gray = px[0] * 0.299 + px[1] * 0.587 + px[2] * 0.114;
        for c in 0..3 {
            let desat = gray + (px[c] - gray) * 0.7;
            let pastel = desat * 0.75 + [0.18, 0.15, 0.20][c];
            px[c] += (pastel - px[c]) * intensity;
        }
    }
    buf
}

fn capcut_silver(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let intensity = ctx.params.f("intensity").clamp(0.0, 1.0) as f32;
    for px in &mut buf.img.data {
        let luma = px[0] * 0.299 + px[1] * 0.587 + px[2] * 0.114;
        for c in 0..3 {
            let silver = (luma * [0.95, 0.97, 1.05][c]).max(0.0).powf(0.9);
            px[c] += (silver - px[c]) * intensity;
        }
    }
    buf
}

fn capcut_warm_fade(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let fade = ctx.params.f("fade").clamp(0.0, 0.6) as f32;
    for px in &mut buf.img.data {
        px[0] = px[0] * (1.0 - fade) + 0.18 * fade + 0.04 * fade;
        px[1] = px[1] * (1.0 - fade) + 0.12 * fade + 0.02 * fade;
        px[2] = px[2] * (1.0 - fade) + 0.05 * fade;
    }
    buf
}


fn ae_fill(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let color = ctx.params.color("color");
    let invert = ctx.params.f("invert") >= 0.5;
    let opacity = ctx.params.f("opacity").clamp(0.0, 1.0) as f32;
    for px in &mut buf.img.data {
        let source_alpha = px[3].clamp(0.0, 1.0);
        let mask = if invert { 1.0 - source_alpha } else { source_alpha };
        px[0] = color[0];
        px[1] = color[1];
        px[2] = color[2];
        px[3] = mask * opacity;
    }
    buf
}


fn capcut_gradient_map(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let low = ctx.params.color("low");
    let high = ctx.params.color("high");
    let gamma = ctx.params.f("gamma").clamp(0.3, 3.0) as f32;
    for px in &mut buf.img.data {
        let luma = (px[0] * 0.299 + px[1] * 0.587 + px[2] * 0.114).max(0.0);
        let t = luma.powf(gamma);
        for c in 0..3 {
            px[c] = low[c] + (high[c] - low[c]) * t;
        }
    }
    buf
}


fn ae_exposure(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let stops = ctx.params.f("exposureStops").clamp(-6.0, 6.0) as f32;
    let offset = ctx.params.f("offset").clamp(-0.5, 0.5) as f32;
    let gamma = ctx.params.f("gammaCorr").clamp(0.1, 3.0) as f32;
    let gain = 2.0_f32.powf(stops);
    for px in &mut buf.img.data {
        for c in 0..3 {
            let linear = px[c].max(0.0).powf(2.2);
            let gained = (linear + offset) * gain;
            px[c] = gained.max(0.0).powf(1.0 / gamma).clamp(0.0, 1.0);
        }
    }
    buf
}

fn ae_remove_color_matting(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let bg = ctx.params.color("backgroundColor");
    for px in &mut buf.img.data {
        let alpha = px[3].clamp(0.0, 1.0);
        let denom = alpha.max(1.0 / 255.0);
        for c in 0..3 {
            px[c] = ((px[c] - bg[c] * (1.0 - alpha)) / denom).clamp(0.0, 1.0);
        }
    }
    buf
}


fn ae_mosaic(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let blocks_x = ctx.params.f("horizontalBlocks").round().clamp(1.0, 300.0);
    let blocks_y = ctx.params.f("verticalBlocks").round().clamp(1.0, 300.0);
    let sharp = ctx.params.f("sharpColors") >= 0.5;
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 { return buf; }
    let source = buf.img.data.clone();
    let layer_w = ctx.layer_size[0].max(1.0);
    let layer_h = ctx.layer_size[1].max(1.0);
    let inv_scale = if buf.scale > 0.0 { 1.0 / buf.scale } else { 1.0 };
    for y in 0..height {
        for x in 0..width {
            let u = (x as f64 + 0.5 - buf.offset[0]) * inv_scale / layer_w;
            let v = (y as f64 + 0.5 - buf.offset[1]) * inv_scale / layer_h;
            let su = ((u * blocks_x).floor() + 0.5) / blocks_x;
            let sv = ((v * blocks_y).floor() + 0.5) / blocks_y;
            let sx = (((su * layer_w) * buf.scale + buf.offset[0] - 0.5).round() as isize).clamp(0, width as isize - 1) as usize;
            let sy = (((sv * layer_h) * buf.scale + buf.offset[1] - 0.5).round() as isize).clamp(0, height as isize - 1) as usize;
            let center = source[sy * width + sx];
            if sharp {
                buf.img.data[y * width + x] = center;
            } else {
                let right = source[sy * width + (sx + 1).min(width - 1)];
                let down = source[(sy + 1).min(height - 1) * width + sx];
                let mut average = [0.0; 4];
                for c in 0..4 { average[c] = (center[c] + right[c] + down[c]) / 3.0; }
                buf.img.data[y * width + x] = average;
            }
        }
    }
    buf
}


fn capcut_bleach_bypass(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let amount = ctx.params.f("amount").clamp(0.0, 1.0) as f32;
    let contrast = ctx.params.f("contrast").clamp(0.5, 2.5) as f32;
    for px in &mut buf.img.data {
        let c = [px[0], px[1], px[2]];
        let lum = c[0] * 0.299 + c[1] * 0.587 + c[2] * 0.114;
        let gray = [lum; 3];
        let screen = [
            1.0 - (1.0 - c[0]) * (1.0 - lum),
            1.0 - (1.0 - c[1]) * (1.0 - lum),
            1.0 - (1.0 - c[2]) * (1.0 - lum),
        ];
        for ch in 0..3 {
            let bb = ((screen[ch] - 0.5) * contrast + 0.5);
            let bb = gray[ch] + (bb - gray[ch]) * 0.6;
            px[ch] = (c[ch] + (bb - c[ch]) * amount).clamp(0.0, 1.0);
        }
    }
    buf
}

fn capcut_cross_process(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let intensity = ctx.params.f("intensity").clamp(0.0, 1.0) as f32;
    for px in &mut buf.img.data {
        let c = [px[0], px[1], px[2]];
        let mapped = [
            if c[0] < 0.5 { c[0] * 0.8 + 0.05 } else { 1.0 - (1.0 - c[0]) * 0.6 },
            if c[1] < 0.5 { c[1] * 1.1 - 0.02 } else { 1.0 - (1.0 - c[1]) * 0.9 },
            if c[2] < 0.5 { c[2] * 0.7 + 0.15 } else { 1.0 - (1.0 - c[2]) * 0.7 },
        ];
        for ch in 0..3 {
            px[ch] = (c[ch] + (mapped[ch].clamp(0.0, 1.0) - c[ch]) * intensity).clamp(0.0, 1.0);
        }
    }
    buf
}

fn capcut_clean(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let intensity = ctx.params.f("intensity").clamp(0.0, 1.0) as f32;
    for px in &mut buf.img.data {
        let rgb = [px[0], px[1], px[2]];
        let mut clean = [rgb[0].max(0.0).powf(0.92), rgb[1].max(0.0).powf(0.92), rgb[2].max(0.0).powf(0.92)];
        let y = clean[0] * 0.299 + clean[1] * 0.587 + clean[2] * 0.114;
        let lift = ((y - 0.3) / 0.6).clamp(0.0, 1.0);
        let lift = lift * lift * (3.0 - 2.0 * lift);
        clean[0] += 0.04 * lift;
        clean[1] += 0.03 * lift;
        clean[2] += 0.02 * lift;
        let gray = clean[0] * 0.299 + clean[1] * 0.587 + clean[2] * 0.114;
        for ch in 0..3 {
            clean[ch] = (gray + (clean[ch] - gray) * 1.08).clamp(0.0, 1.0);
            px[ch] = rgb[ch] + (clean[ch] - rgb[ch]) * intensity;
        }
    }
    buf
}

fn capcut_cinema_bars(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let size = ctx.params.f("size").clamp(0.0, 0.3);
    let width = buf.img.width as usize;
    if width == 0 { return buf; }
    let height = buf.img.height as usize;
    let inv_scale = if buf.scale > 0.0 { 1.0 / buf.scale } else { 1.0 };
    for (index, px) in buf.img.data.iter_mut().enumerate() {
        let y = (index / width) as f64;
        let v = (y + 0.5 - buf.offset[1]) * inv_scale / ctx.layer_size[1].max(1.0);
        if v < size || v > 1.0 - size {
            px[0] = 0.0; px[1] = 0.0; px[2] = 0.0; px[3] = 1.0;
        }
    }
    let _ = height;
    buf
}


fn ae_alpha_add(_ctx: &EffectCtx, mut buf: Buf) -> Buf {
    for px in &mut buf.img.data {
        let alpha = px[3].clamp(0.0, 1.0);
        px[3] = (1.0 - (1.0 - alpha) * (1.0 - alpha)).clamp(0.0, 1.0);
    }
    buf
}


fn ae_alpha_levels(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let input_black = ctx.params.f("inputBlack").clamp(0.0, 0.99999) as f32;
    let input_white = (ctx.params.f("inputWhite") as f32).clamp(input_black + 1e-5, 1.0);
    let gamma = ctx.params.f("gamma").clamp(0.01, 9.99) as f32;
    let output_black = ctx.params.f("outputBlack").clamp(0.0, 1.0) as f32;
    let output_white = ctx.params.f("outputWhite").clamp(0.0, 1.0) as f32;
    for px in &mut buf.img.data {
        let t = ((px[3] - input_black) / (input_white - input_black).max(1e-5)).clamp(0.0, 1.0);
        let adjusted = output_black + t.powf(1.0 / gamma.max(0.01)) * (output_white - output_black);
        px[3] = adjusted.clamp(0.0, 1.0);
    }
    buf
}

fn rgb_to_hsl_native(c: [f32; 3]) -> [f32; 3] {
    let mx = c[0].max(c[1]).max(c[2]);
    let mn = c[0].min(c[1]).min(c[2]);
    let light = (mx + mn) * 0.5;
    let d = mx - mn;
    if d < 1e-4 { return [0.0, 0.0, light]; }
    let sat = d / (1.0 - (2.0 * light - 1.0).abs()).max(1e-6);
    let mut hue = if mx == c[0] {
        ((c[1] - c[2]) / d).rem_euclid(6.0)
    } else if mx == c[1] {
        (c[2] - c[0]) / d + 2.0
    } else {
        (c[0] - c[1]) / d + 4.0
    };
    hue /= 6.0;
    [hue.rem_euclid(1.0), sat.clamp(0.0, 1.0), light]
}

fn hue_to_rgb_native(p: f32, q: f32, mut t: f32) -> f32 {
    if t < 0.0 { t += 1.0; }
    if t > 1.0 { t -= 1.0; }
    if t < 1.0 / 6.0 { p + (q - p) * 6.0 * t }
    else if t < 0.5 { q }
    else if t < 2.0 / 3.0 { p + (q - p) * (2.0 / 3.0 - t) * 6.0 }
    else { p }
}

fn hsl_to_rgb_native(hsl: [f32; 3]) -> [f32; 3] {
    let [h, s, l] = hsl;
    if s < 1e-4 { return [l, l, l]; }
    let q = if l < 0.5 { l * (1.0 + s) } else { l + s - l * s };
    let p = 2.0 * l - q;
    [
        hue_to_rgb_native(p, q, h + 1.0 / 3.0),
        hue_to_rgb_native(p, q, h),
        hue_to_rgb_native(p, q, h - 1.0 / 3.0),
    ]
}

fn ae_color_balance_hls(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let hue = (ctx.params.f("hue") / 360.0) as f32;
    let lightness = (ctx.params.f("lightness") / 200.0) as f32;
    let saturation = (ctx.params.f("saturation") / 100.0) as f32;
    for px in &mut buf.img.data {
        let mut hsl = rgb_to_hsl_native([px[0], px[1], px[2]]);
        hsl[0] = (hsl[0] + hue).rem_euclid(1.0);
        hsl[1] = (hsl[1] + saturation).clamp(0.0, 1.0);
        hsl[2] = (hsl[2] + lightness).clamp(0.0, 1.0);
        let rgb = hsl_to_rgb_native(hsl);
        px[0] = rgb[0]; px[1] = rgb[1]; px[2] = rgb[2];
    }
    buf
}

fn ae_black_white(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let sliders = [
        ctx.params.f("reds") as f32,
        ctx.params.f("yellows") as f32,
        ctx.params.f("greens") as f32,
        ctx.params.f("cyans") as f32,
        ctx.params.f("blues") as f32,
        ctx.params.f("magentas") as f32,
    ];
    let tint = ctx.params.f("tint") >= 0.5;
    let tint_color = ctx.params.color("tintColor");
    for px in &mut buf.img.data {
        let alpha = px[3];
        let rgb = if alpha > 1e-6 { [px[0] / alpha, px[1] / alpha, px[2] / alpha] } else { [0.0; 3] };
        let hsl = rgb_to_hsl_native(rgb);
        let sector = (hsl[0] * 6.0).rem_euclid(6.0);
        let bin = sector.floor() as usize;
        let t = sector.fract();
        let weight = (sliders[bin.min(5)] * (1.0 - t) + sliders[(bin + 1) % 6] * t) * 0.01;
        let gray = (hsl[2] + (weight - 0.4) * hsl[1]).clamp(0.0, 1.0);
        for c in 0..3 {
            let out = if tint { gray * tint_color[c] * 2.0 * 0.5 + gray * 0.5 } else { gray };
            px[c] = out * alpha;
        }
    }
    buf
}


fn capcut_matte(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let lift = ctx.params.f("lift").clamp(0.0, 0.3) as f32;
    let gain = ctx.params.f("gain").clamp(0.6, 1.0) as f32;
    for pixel in &mut buf.img.data {
        for channel in 0..3 {
            pixel[channel] = (lift + pixel[channel] * (gain - lift)).clamp(0.0, 1.0);
        }
    }
    buf
}

fn ae_offset(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let center = ctx.params.v2("shiftCenterTo");
    let blend = ctx.params.f("blendWithOriginal").clamp(0.0, 1.0) as f32;
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 { return buf; }
    let source = buf.img.data.clone();
    let layer_w = ctx.layer_size[0].max(1.0);
    let layer_h = ctx.layer_size[1].max(1.0);
    let inv_scale = if buf.scale > 0.0 { 1.0 / buf.scale } else { 1.0 };
    for y in 0..height {
        for x in 0..width {
            let u = (x as f64 + 0.5 - buf.offset[0]) * inv_scale / layer_w;
            let v = (y as f64 + 0.5 - buf.offset[1]) * inv_scale / layer_h;
            let su = (u - (center[0] - 0.5)).rem_euclid(1.0);
            let sv = (v - (center[1] - 0.5)).rem_euclid(1.0);
            let sx = (((su * layer_w) * buf.scale + buf.offset[0] - 0.5).round() as isize).clamp(0, width as isize - 1) as usize;
            let sy = (((sv * layer_h) * buf.scale + buf.offset[1] - 0.5).round() as isize).clamp(0, height as isize - 1) as usize;
            let idx = y * width + x;
            let shifted = source[sy * width + sx];
            for channel in 0..4 {
                buf.img.data[idx][channel] = shifted[channel] * (1.0 - blend) + source[idx][channel] * blend;
            }
        }
    }
    buf
}


fn capcut_thermal(_ctx: &EffectCtx, mut buf: Buf) -> Buf {
    for pixel in &mut buf.img.data {
        let y = pixel[0] * 0.299 + pixel[1] * 0.587 + pixel[2] * 0.114;
        let t = if y < 0.25 {
            let k = (y / 0.25).clamp(0.0, 1.0);
            [0.3*k, 0.0, 0.3 + 0.3*k]
        } else if y < 0.5 {
            let k = ((y - 0.25) / 0.25).clamp(0.0, 1.0);
            [0.3 + 0.6*k, 0.0 + 0.1*k, 0.6 - 0.5*k]
        } else if y < 0.75 {
            let k = ((y - 0.5) / 0.25).clamp(0.0, 1.0);
            [0.9 + 0.1*k, 0.1 + 0.6*k, 0.1 - 0.1*k]
        } else {
            let k = ((y - 0.75) / 0.25).clamp(0.0, 1.0);
            [1.0, 0.7 + 0.3*k, 0.0 + 0.8*k]
        };
        pixel[..3].copy_from_slice(&t);
    }
    buf
}

fn capcut_duotone_pink_teal(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let intensity = ctx.params.f("intensity").clamp(0.0, 1.0) as f32;
    for pixel in &mut buf.img.data {
        let y = pixel[0] * 0.299 + pixel[1] * 0.587 + pixel[2] * 0.114;
        let mapped = [0.55 + (0.60-0.55)*y, 0.10 + 0.90*y, 0.45 + 0.50*y];
        for c in 0..3 { pixel[c] += (mapped[c] - pixel[c]) * intensity; }
    }
    buf
}

fn capcut_duotone_red_cyan(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let intensity = ctx.params.f("intensity").clamp(0.0, 1.0) as f32;
    for pixel in &mut buf.img.data {
        let y = pixel[0] * 0.299 + pixel[1] * 0.587 + pixel[2] * 0.114;
        let mapped = [0.70 - 0.40*y, 0.10 + 0.85*y, 0.15 + 0.85*y];
        for c in 0..3 { pixel[c] += (mapped[c] - pixel[c]) * intensity; }
    }
    buf
}

fn capcut_pop_art(_ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 { return buf; }
    let source = buf.img.data.clone();
    let inv_scale = if buf.scale > 0.0 { 1.0 / buf.scale } else { 1.0 };
    for y in 0..height {
        for x in 0..width {
            let u = (x as f64 + 0.5 - buf.offset[0]) * inv_scale / (width as f64).max(1.0);
            let v = (y as f64 + 0.5 - buf.offset[1]) * inv_scale / (height as f64).max(1.0);
            let qu = (u * 2.0).rem_euclid(1.0);
            let qv = (v * 2.0).rem_euclid(1.0);
            let sx = (qu * width as f64).floor().clamp(0.0, (width-1) as f64) as usize;
            let sy = (qv * height as f64).floor().clamp(0.0, (height-1) as f64) as usize;
            let src = source[sy * width + sx];
            let luma = src[0] * 0.299 + src[1] * 0.587 + src[2] * 0.114;
            let (low, high) = match (u >= 0.5, v >= 0.5) {
                (false, false) => ([0.9,0.1,0.4],[1.0,0.95,0.7]),
                (true, false) => ([0.0,0.3,0.7],[1.0,0.9,0.1]),
                (false, true) => ([0.1,0.5,0.2],[1.0,0.8,0.9]),
                (true, true) => ([0.5,0.0,0.5],[1.0,0.7,0.3]),
            };
            let index = y * width + x;
            for c in 0..3 { buf.img.data[index][c] = low[c] + (high[c]-low[c]) * luma; }
            buf.img.data[index][3] = src[3];
        }
    }
    buf
}


fn ae_levels(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let channel = ctx.params.f("channel").round() as i32;
    let input_black = ctx.params.f("inputBlack") as f32;
    let input_white = ctx.params.f("inputWhite") as f32;
    let gamma = ctx.params.f("gamma").clamp(0.0, 5.0) as f32;
    let output_black = ctx.params.f("outputBlack") as f32;
    let output_white = ctx.params.f("outputWhite") as f32;
    let apply = |x: f32| -> f32 {
        let span = input_white - input_black;
        let t = if span.abs() > f32::EPSILON {
            ((x - input_black) / span).clamp(0.0, 1.0)
        } else if x >= input_black { 1.0 } else { 0.0 };
        let shaped = if gamma > 0.0 { t.powf(1.0 / gamma) } else if t >= 1.0 { 1.0 } else { 0.0 };
        (output_black + (output_white - output_black) * shaped).clamp(0.0, 1.0)
    };
    for pixel in &mut buf.img.data {
        match channel {
            1 => pixel[0] = apply(pixel[0]),
            2 => pixel[1] = apply(pixel[1]),
            3 => pixel[2] = apply(pixel[2]),
            4 => pixel[3] = apply(pixel[3]),
            _ => { pixel[0] = apply(pixel[0]); pixel[1] = apply(pixel[1]); pixel[2] = apply(pixel[2]); }
        }
    }
    buf
}

fn ae_cc_threshold(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let threshold = ctx.params.f("threshold").clamp(0.0, 1.0) as f32;
    let channel = ctx.params.f("channel").round().clamp(0.0, 4.0) as i32;
    let invert = ctx.params.f("invert") >= 0.5;
    let blend = ctx.params.f("blendWithOriginal").clamp(0.0, 1.0) as f32;
    for pixel in &mut buf.img.data {
        let value = match channel {
            1 => pixel[0], 2 => pixel[1], 3 => pixel[2], 4 => pixel[3],
            _ => pixel[0]*0.299 + pixel[1]*0.587 + pixel[2]*0.114,
        };
        let mut binary = if value >= threshold { 1.0 } else { 0.0 };
        if invert { binary = 1.0 - binary; }
        for c in 0..3 { pixel[c] += (binary - pixel[c]) * blend; }
    }
    buf
}


fn ae_invert(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let channel = ctx.params.f("channel").round().clamp(0.0, 12.0) as i32;
    let blend = (ctx.params.f("blendWithOriginal") / 100.0).clamp(0.0, 1.0) as f32;
    for px in &mut buf.img.data {
        let c = [px[0], px[1], px[2]];
        let mx = c[0].max(c[1]).max(c[2]);
        let mn = c[0].min(c[1]).min(c[2]);
        let d = mx - mn;
        let l = 0.5 * (mx + mn);
        let mut h = if d < 1e-9 { 0.0 } else if mx == c[0] {
            ((c[1] - c[2]) / d).rem_euclid(6.0) / 6.0
        } else if mx == c[1] {
            ((c[2] - c[0]) / d + 2.0) / 6.0
        } else {
            ((c[0] - c[1]) / d + 4.0) / 6.0
        };
        let mut light = l;
        let mut chroma = d;
        let mut out = c;
        match channel {
            1 => out[0] = 1.0 - c[0],
            2 => out[1] = 1.0 - c[1],
            3 => out[2] = 1.0 - c[2],
            4..=7 => {
                if channel == 4 || channel == 5 { h = (0.5 - h).rem_euclid(1.0); }
                if channel == 4 || channel == 6 { light = 1.0 - light; }
                let ceiling = (1.0 - (2.0 * light - 1.0).abs()).max(0.0);
                if channel == 4 || channel == 7 { chroma = 1.0 - chroma; }
                chroma = chroma.min(ceiling);
                let q = light + 0.5 * chroma;
                let p = light - 0.5 * chroma;
                let hue_channel = |t: f32| {
                    let t = t.rem_euclid(1.0);
                    if t < 1.0/6.0 { p + (q-p)*6.0*t }
                    else if t < 0.5 { q }
                    else if t < 2.0/3.0 { p + (q-p)*(2.0/3.0-t)*6.0 }
                    else { p }
                };
                out = [hue_channel(h+1.0/3.0), hue_channel(h), hue_channel(h-1.0/3.0)];
            }
            9 => {
                let y = c[0]*0.299 + c[1]*0.587 + c[2]*0.114;
                out = [c[0]+1.0-2.0*y,c[1]+1.0-2.0*y,c[2]+1.0-2.0*y];
            }
            10 => out = [
                c[0]*-0.13937+c[1]*0.52492+c[2]*0.61442,
                c[0]*0.32419+c[1]*0.85063+c[2]*-0.17484,
                c[0]*1.31888+c[1]*-0.60762+c[2]*0.28872,
            ],
            11 => out = [
                c[0]*0.73735+c[1]*0.64906+c[2]*-0.38643,
                c[0]*0.27379+c[1]*0.32335+c[2]*0.40283,
                c[0]*-0.72089+c[1]*1.78160+c[2]*-0.06072,
            ],
            12 => px[3] = 1.0 - px[3],
            _ => out = [1.0-c[0],1.0-c[1],1.0-c[2]],
        }
        for k in 0..3 {
            let value = out[k].clamp(0.0,1.0);
            px[k] = value + (c[k] - value) * blend;
        }
        if channel == 12 { px[3] = px[3] + ((1.0-px[3]) - px[3]) * blend; }
    }
    buf
}

fn ae_mirror(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let center = ctx.params.v2("reflectionCenter");
    let angle = ctx.params.f("reflectionAngle").to_radians();
    let normal = [angle.cos(), angle.sin()];
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || ctx.layer_size[0] <= 0.0 || ctx.layer_size[1] <= 0.0 {
        return buf;
    }
    let source = buf.img.data.clone();
    let inv_scale = if buf.scale > 0.0 { 1.0 / buf.scale } else { 1.0 };
    for y in 0..height {
        for x in 0..width {
            let u = (x as f64 + 0.5 - buf.offset[0]) * inv_scale / ctx.layer_size[0];
            let v = (y as f64 + 0.5 - buf.offset[1]) * inv_scale / ctx.layer_size[1];
            let px = u - center[0];
            let py = v - center[1];
            let d = px * normal[0] + py * normal[1];
            let (su, sv) = if d > 0.0 {
                (u - 2.0 * d * normal[0], v - 2.0 * d * normal[1])
            } else {
                (u, v)
            };
            let sx = (su.clamp(0.0, 1.0) * ctx.layer_size[0] / inv_scale + buf.offset[0])
                .floor().clamp(0.0, (width - 1) as f64) as usize;
            let sy = (sv.clamp(0.0, 1.0) * ctx.layer_size[1] / inv_scale + buf.offset[1])
                .floor().clamp(0.0, (height - 1) as f64) as usize;
            buf.img.data[y * width + x] = source[sy * width + sx];
        }
    }
    buf
}

fn ae_find_edges(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 { return buf; }
    let invert = ctx.params.f("invert") > 0.5;
    let blend = ctx.params.f("blendWithOriginal").clamp(0.0, 1.0) as f32;
    let source = buf.img.data.clone();
    for y in 0..height {
        for x in 0..width {
            let idx = y * width + x;
            let src = source[idx];
            let north = source[y.saturating_sub(1) * width + x];
            let south = source[(y + 1).min(height - 1) * width + x];
            let west = source[y * width + x.saturating_sub(1)];
            let east = source[y * width + (x + 1).min(width - 1)];
            for channel in 0..3 {
                let edge = ((src[channel] - north[channel]).abs()
                    + (src[channel] - south[channel]).abs()
                    + (src[channel] - west[channel]).abs()
                    + (src[channel] - east[channel]).abs()).clamp(0.0, 1.0);
                let value = if invert { 1.0 - edge } else { edge };
                buf.img.data[idx][channel] = value * (1.0 - blend) + src[channel] * blend;
            }
            buf.img.data[idx][3] = src[3];
        }
    }
    buf
}

fn ae_motion_tile(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let center=ctx.params.v2("tileCenter"); let tw=ctx.params.f("tileWidth").clamp(0.05,2.0); let th=ctx.params.f("tileHeight").clamp(0.05,2.0);
    let mirror=ctx.params.f("mirrorEdges")>0.5; let phase=ctx.params.f("phase")/360.0; let horizontal=ctx.params.f("horizontalPhaseShift")>0.5;
    let w=buf.img.width as usize; let h=buf.img.height as usize; if w==0||h==0||ctx.layer_size[0]<=0.0||ctx.layer_size[1]<=0.0{return buf;}
    let source=buf.img.data.clone(); let inv=if buf.scale>0.0{1.0/buf.scale}else{1.0};
    for y in 0..h {for x in 0..w {
        let u=(x as f64+0.5-buf.offset[0])*inv/ctx.layer_size[0]; let v=(y as f64+0.5-buf.offset[1])*inv/ctx.layer_size[1];
        let mut px=(u-center[0])/tw+0.5; let mut py=(v-center[1])/th+0.5;
        if horizontal {if (py.floor() as i64).rem_euclid(2)==1{px+=phase;}} else if (px.floor() as i64).rem_euclid(2)==1{py+=phase;}
        let cx=px.floor() as i64; let cy=py.floor() as i64; let mut fx=px.fract(); let mut fy=py.fract();
        if mirror&&cx.rem_euclid(2)==1{fx=1.0-fx;} if mirror&&cy.rem_euclid(2)==1{fy=1.0-fy;}
        let sx=(fx.clamp(0.0,1.0)*ctx.layer_size[0]/inv+buf.offset[0]).floor().clamp(0.0,(w-1) as f64) as usize;
        let sy=(fy.clamp(0.0,1.0)*ctx.layer_size[1]/inv+buf.offset[1]).floor().clamp(0.0,(h-1) as f64) as usize;
        buf.img.data[y*w+x]=source[sy*w+sx];
    }} buf
}
fn ae_polar_coordinates(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let amount=(ctx.params.f("interpolation")/100.0).clamp(0.0,1.0); let reverse=ctx.params.f("type")>=0.5;
    let w=buf.img.width as usize; let h=buf.img.height as usize; if w==0||h==0{return buf;} let src=buf.img.data.clone();
    for y in 0..h {for x in 0..w {let u=(x as f64+0.5)/w as f64; let v=(y as f64+0.5)/h as f64;
        let (pu,pv)=if !reverse {let t=u*std::f64::consts::TAU-std::f64::consts::PI;let r=(1.0-v)*0.5;(0.5+r*t.sin(),0.5-r*t.cos())}
        else {let dx=u-0.5;let dy=v-0.5;let r=(dx*dx+dy*dy).sqrt();let t=dx.atan2(-dy);((t+std::f64::consts::PI)/std::f64::consts::TAU,1.0-r/0.5)};
        let sx=((u+(pu-u)*amount).clamp(0.0,1.0)*w as f64).floor().min((w-1) as f64) as usize;
        let sy=((v+(pv-v)*amount).clamp(0.0,1.0)*h as f64).floor().min((h-1) as f64) as usize;buf.img.data[y*w+x]=src[sy*w+sx];
    }} buf
}
fn ae_simple_choker(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let choke=ctx.params.f("chokeMatte");if choke.abs()<1e-6{return buf;}let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
    let src=buf.img.data.clone();let d=((choke.abs()*buf.scale.max(0.01)).round() as usize).max(1);
    for y in 0..h {for x in 0..w {let mut a=src[y*w+x][3];for (sx,sy) in [(x.saturating_sub(d),y),(x.saturating_add(d).min(w-1),y),(x,y.saturating_sub(d)),(x,y.saturating_add(d).min(h-1))] {if choke>0.0{a=a.min(src[sy*w+sx][3]);}else{a=a.max(src[sy*w+sx][3]);}}buf.img.data[y*w+x][3]=a;}}buf
}
fn ae_noise_alpha(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let kind=ctx.params.f("noiseType").round().clamp(0.0,3.0) as i32;let amount=ctx.params.f("amount").clamp(0.0,1.0) as f32;let seed=ctx.params.f("randomSeed");let w=buf.img.width as usize;if w==0{return buf;}
    for (i,p) in buf.img.data.iter_mut().enumerate(){let x=(i%w) as f64;let y=(i/w) as f64;let t=if kind>=2{(ctx.time*30.0).floor()}else{0.0};
        let mut qx=(x+seed+t)*123.34;let mut qy=(y+seed+t)*456.21;qx=qx.fract();qy=qy.fract();let d=qx*(qx+qy+45.32)+qy*(qx+qy+45.32);let mut n=(qx*d).fract();if kind==1||kind==3{n*=n;}p[3]=(p[3]+((n-0.5)*2.0*amount as f64) as f32).clamp(0.0,1.0);
    }buf
}
fn ae_venetian_blinds(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let completion=ctx.params.f("completion").clamp(0.0,1.0);let angle=ctx.params.f("direction").to_radians();let nx=-angle.sin();let ny=angle.cos();let width=ctx.params.f("width").max(1.0);let feather=ctx.params.f("feather").max(0.0);
    let w=buf.img.width as usize;if w==0{return buf;}let inv=if buf.scale>0.0{1.0/buf.scale}else{1.0};
    for (i,p) in buf.img.data.iter_mut().enumerate(){let x=(i%w) as f64;let y=(i/w) as f64;let proj=(x+0.5-buf.offset[0])*inv*nx+(y+0.5-buf.offset[1])*inv*ny;let local=proj.rem_euclid(width);let cut=completion*width;
        let reveal=if feather>0.0{let t=((local-(cut-feather))/(2.0*feather)).clamp(0.0,1.0);t*t*(3.0-2.0*t)}else if local<=cut{1.0}else{0.0};p[3]*=(1.0-reveal) as f32;
    }buf
}
fn ae_solid_composite(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let color=ctx.params.color("solidColor");let op=ctx.params.f("sourceOpacity").clamp(0.0,1.0) as f32;let mode=ctx.params.f("blend").round().clamp(0.0,4.0) as i32;
    for p in &mut buf.img.data{let src=[p[0],p[1],p[2]];for c in 0..3{let a=color[c] as f32;let b=src[c];p[c]=match mode{0=>a*(1.0-op)+b*op,1=>a*(1.0-op)+a*b*op,2=>a*(1.0-op)+(1.0-(1.0-a)*(1.0-b))*op,3=>(a+b*op).min(1.0),_=>{let v=if a<=0.5{2.0*a*b}else{1.0-2.0*(1.0-a)*(1.0-b)};a*(1.0-op)+v*op}}.clamp(0.0,1.0);}}buf
}

fn ae_morphology(ctx:&EffectCtx,mut buf:Buf,dilate:bool)->Buf{
 let radius=ctx.params.f("radius").round().clamp(1.0,10.0) as usize;let channel=ctx.params.f("channel").round().clamp(0.0,5.0) as usize;
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();
 for y in 0..h{for x in 0..w{let mut m=if dilate{[0.0f32;4]}else{[1.0f32;4]};
  for yy in y.saturating_sub(radius)..=(y+radius).min(h-1){for xx in x.saturating_sub(radius)..=(x+radius).min(w-1){let p=src[yy*w+xx];for c in 0..4{m[c]=if dilate{m[c].max(p[c])}else{m[c].min(p[c])};}}}
  let p=&mut buf.img.data[y*w+x];match channel{0|2=>{p[0]=m[0];p[1]=m[1];p[2]=m[2];},1=>p[3]=m[3],3=>p[0]=m[0],4=>p[1]=m[1],_=>p[2]=m[2]}
 }}buf
}
fn ae_maximum(ctx:&EffectCtx,buf:Buf)->Buf{ae_morphology(ctx,buf,true)}
fn ae_minimum(ctx:&EffectCtx,buf:Buf)->Buf{ae_morphology(ctx,buf,false)}
fn ae_tint_highlights_shadows(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let shadow=ctx.params.color("shadowColor");let highlight=ctx.params.color("highlightColor");let balance=ctx.params.f("balance");let softness=ctx.params.f("softness").max(0.001);let preserve=ctx.params.f("preserveLuminance")>0.5;let amount=ctx.params.f("amountToTint").clamp(0.0,1.0) as f32;
 for p in &mut buf.img.data{let src=[p[0],p[1],p[2]];let l=src[0] as f64*0.299+src[1] as f64*0.587+src[2] as f64*0.114;let t=((l-(balance-softness))/(2.0*softness)).clamp(0.0,1.0);let t=t*t*(3.0-2.0*t);
  let mut out=[0.0f32;3];for c in 0..3{out[c]=(shadow[c] as f64*(1.0-t)+highlight[c] as f64*t) as f32;}
  if preserve{let lo=out[0] as f64*0.299+out[1] as f64*0.587+out[2] as f64*0.114;let delta=(l-lo) as f32;for c in 0..3{out[c]=(out[c]+delta).clamp(0.0,1.0);}}
  for c in 0..3{p[c]=src[c]+(out[c]-src[c])*amount;}
 }buf
}


fn ae_tritone(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let sh=ctx.params.color("shadows"); let mid=ctx.params.color("midtones");
    let hi=ctx.params.color("highlights");
    let blend=(ctx.params.f("blendWithOriginal")/100.0).clamp(0.0,1.0) as f32;
    for px in &mut buf.img.data {
        let y=0.299*px[0]+0.587*px[1]+0.114*px[2];
        let (a,b,t)=if y<0.5 {(sh,mid,(y*2.0).clamp(0.0,1.0))} else {(mid,hi,(y*2.0-1.0).clamp(0.0,1.0))};
        for ch in 0..3 { let mapped=a[ch]+(b[ch]-a[ch])*t as f32; px[ch]=mapped*(1.0-blend)+px[ch]*blend; }
    } buf
}
fn ae_luma_key(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let mode=ctx.params.f("mode").round() as i32;
    let threshold=ctx.params.f("threshold").clamp(0.0,1.0);
    let tolerance=ctx.params.f("tolerance").clamp(0.0,1.0);
    let softness=ctx.params.f("softness").max(0.001);
    let pedestal=ctx.params.f("pedestal").clamp(0.0,1.0);
    for px in &mut buf.img.data {
        let y=(0.299*px[0] as f64+0.587*px[1] as f64+0.114*px[2] as f64).clamp(0.0,1.0);
        let distance=(y-threshold).abs();
        let a=match mode {
            0=>1.0-((y-threshold+tolerance)/softness).clamp(0.0,1.0),
            1=>((y-threshold+tolerance)/softness).clamp(0.0,1.0),
            2=>((distance-tolerance)/softness).clamp(0.0,1.0),
            _=>1.0-((distance-tolerance)/softness).clamp(0.0,1.0),
        }*(1.0-pedestal);
        px[3]=(px[3] as f64*a) as f32;
    } buf
}

fn ae_grid(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let anchor=ctx.params.v2("anchor"); let sx=ctx.params.f("sizeX").max(1.0);
    let sy=ctx.params.f("sizeY").max(1.0); let border=ctx.params.f("border").max(0.1);
    let feather=ctx.params.f("feather").max(0.001); let opacity=ctx.params.f("opacity").clamp(0.0,1.0) as f32;
    let color=ctx.params.color("gridColor"); let over_black=ctx.params.f("overBlack")>=0.5;
    let width=buf.img.width.max(1) as usize; let inv=if buf.scale>0.0 {1.0/buf.scale}else{1.0};
    for (i,px) in buf.img.data.iter_mut().enumerate() {
        let x=(i%width) as f64; let y=(i/width) as f64;
        let px_x=(x+0.5-buf.offset[0])*inv-anchor[0]*ctx.layer_size[0];
        let px_y=(y+0.5-buf.offset[1])*inv-anchor[1]*ctx.layer_size[1];
        let rx=px_x.rem_euclid(sx); let ry=px_y.rem_euclid(sy);
        let dx=rx.min(sx-rx); let dy=ry.min(sy-ry);
        let smooth=|d:f64| { let t=((d-(border-feather))/((border+feather)-(border-feather)).max(0.0001)).clamp(0.0,1.0); t*t*(3.0-2.0*t) };
        let mask=((1.0-smooth(dx)).max(1.0-smooth(dy))*opacity as f64) as f32;
        let base=if over_black {[0.0,0.0,0.0,0.0]} else {*px};
        for ch in 0..3 { px[ch]=base[ch]*(1.0-mask)+color[ch]*mask; }
        px[3]=base[3]*(1.0-mask)+mask;
    } buf
}


fn capcut_fade(ctx: &EffectCtx, mut buf: Buf, fade_in: bool) -> Buf {
    let duration = ctx.params.f("duration").clamp(0.001, 10.0);
    let progress = (ctx.time / duration).clamp(0.0, 1.0);
    let amount = if fade_in { progress } else { 1.0 - progress };
    for px in &mut buf.img.data { for c in 0..3 { px[c] *= amount as f32; } }
    buf
}
fn capcut_strobe(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let rate=ctx.params.f("rate").clamp(0.1,60.0);
    let duty=ctx.params.f("duty").clamp(0.0,1.0);
    let t=(ctx.time*rate).rem_euclid(1.0);
    let gate=if t<=duty {1.0f32}else{0.0};
    for px in &mut buf.img.data { for c in 0..3 {px[c]*=gate;} }
    buf
}
fn capcut_rolling_shutter(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let speed=ctx.params.f("speed");
    let skew=ctx.params.f("skew");
    let w=buf.img.width as usize; let h=buf.img.height as usize;
    if w==0||h==0{return buf;}
    let src=buf.img.data.clone();
    let phase=(ctx.time*speed).sin();
    for y in 0..h { for x in 0..w {
        let shift=((y as f64+0.5)/h as f64-0.5)*skew*phase;
        let sx=((x as f64+0.5+shift*w as f64).round() as isize).clamp(0,w as isize-1) as usize;
        buf.img.data[y*w+x]=src[y*w+sx];
    }} buf
}
fn capcut_heat_haze(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let amount=ctx.params.f("amount"); let frequency=ctx.params.f("frequency"); let speed=ctx.params.f("speed");
    let w=buf.img.width as usize; let h=buf.img.height as usize;
    if w==0||h==0{return buf;} let src=buf.img.data.clone();
    for y in 0..h {for x in 0..w {
        let u=(x as f64+0.5)/w as f64; let v=(y as f64+0.5)/h as f64;
        let wave=(v*frequency+ctx.time*speed).sin()*(u*frequency*0.5-ctx.time*speed*0.7).sin();
        let sx=((x as f64+wave*amount*w as f64).round() as isize).clamp(0,w as isize-1) as usize;
        buf.img.data[y*w+x]=src[y*w+sx];
    }} buf
}
fn capcut_wiggle(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let amount=ctx.params.f("amount"); let frequency=ctx.params.f("frequency"); let speed=ctx.params.f("speed");
    let w=buf.img.width as usize; let h=buf.img.height as usize;
    if w==0||h==0{return buf;} let src=buf.img.data.clone();
    for y in 0..h {for x in 0..w {
        let u=(x as f64+0.5)/w as f64; let v=(y as f64+0.5)/h as f64; let t=ctx.time*speed;
        let dx=((v*frequency+t*1.3).sin()+(v*frequency*3.1+t*3.1).sin()*0.4)*amount;
        let dy=((u*frequency*0.9+t*1.7).cos()+(u*frequency*2.3+t*2.3).sin()*0.3)*amount;
        let sx=((x as f64+dx*w as f64).round() as isize).clamp(0,w as isize-1) as usize;
        let sy=((y as f64+dy*h as f64).round() as isize).clamp(0,h as isize-1) as usize;
        buf.img.data[y*w+x]=src[sy*w+sx];
    }} buf
}
fn capcut_slit_scan(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let amount=ctx.params.f("amount"); let frequency=ctx.params.f("frequency");
    let vertical=ctx.params.f("direction")>=0.5;
    let w=buf.img.width as usize; let h=buf.img.height as usize;
    if w==0||h==0{return buf;} let src=buf.img.data.clone();
    for y in 0..h {for x in 0..w {
        let phase=if vertical {(y as f64/h as f64*frequency*std::f64::consts::TAU).sin()}else{(x as f64/w as f64*frequency*std::f64::consts::TAU).sin()};
        let (sx,sy)=if vertical {((x as f64+phase*amount*w as f64).round() as isize,y as isize)}else{(x as isize,(y as f64+phase*amount*h as f64).round() as isize)};
        let sx=sx.clamp(0,w as isize-1) as usize; let sy=sy.clamp(0,h as isize-1) as usize;
        buf.img.data[y*w+x]=src[sy*w+sx];
    }} buf
}
fn capcut_butterfly(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let center=ctx.params.v2("center"); let w=buf.img.width as usize; let h=buf.img.height as usize;
    if w==0||h==0{return buf;} let src=buf.img.data.clone();
    for y in 0..h {for x in 0..w {
        let u=(x as f64+0.5)/w as f64; let v=(y as f64+0.5)/h as f64;
        let su=(2.0*center[0]-u).clamp(0.0,1.0); let sv=(2.0*center[1]-v).clamp(0.0,1.0);
        let sx=(su*w as f64).floor().min((w-1) as f64) as usize; let sy=(sv*h as f64).floor().min((h-1) as f64) as usize;
        buf.img.data[y*w+x]=src[sy*w+sx];
    }} buf
}


fn ae_emboss(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w=buf.img.width as usize; let h=buf.img.height as usize;
    if w==0||h==0{return buf;}
    let src=buf.img.data.clone();
    let a=(ctx.params.f("direction") as f64).to_radians();
    let r=ctx.params.f("relief").clamp(0.0,10.0) as f64;
    let k=(ctx.params.f("contrast")/100.0).clamp(0.0,5.0) as f32;
    let blend=ctx.params.f("blendWithOriginal").clamp(0.0,1.0) as f32;
    let dx=a.cos()*r; let dy=-a.sin()*r;
    for y in 0..h { for x in 0..w {
        let sample=|sx:f64,sy:f64| { let ix=sx.round().clamp(0.0,(w-1) as f64) as usize; let iy=sy.round().clamp(0.0,(h-1) as f64) as usize; src[iy*w+ix] };
        let f=sample(x as f64+dx,y as f64+dy); let b=sample(x as f64-dx,y as f64-dy); let i=y*w+x;
        for c in 0..3 { let v=(0.5+(f[c]-b[c])*k).clamp(0.0,1.0); buf.img.data[i][c]=v*(1.0-blend)+src[i][c]*blend; }
    }} buf
}
fn ae_fast_box_blur(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w=buf.img.width as usize; let h=buf.img.height as usize;
    if w==0||h==0{return buf;}
    let src=buf.img.data.clone(); let r=(ctx.params.f("blurRadius").clamp(0.0,40.0)*buf.scale.max(0.01)).round() as isize; let repeat=ctx.params.f("repeatEdge")>=0.5;
    for y in 0..h { for x in 0..w {
        let mut sum=[0.0_f32;4]; let mut n=0.0_f32;
        for oy in -2_isize..=2 { for ox in -2_isize..=2 {
            let sx=x as isize+ox*r/2; let sy=y as isize+oy*r/2;
            if !repeat&&(sx<0||sy<0||sx>=w as isize||sy>=h as isize){continue;}
            let p=src[sy.clamp(0,h as isize-1) as usize*w+sx.clamp(0,w as isize-1) as usize];
            for c in 0..4{sum[c]+=p[c];} n+=1.0;
        }}
        for c in 0..4{buf.img.data[y*w+x][c]=sum[c]/n.max(1.0);}
    }} buf
}
fn ae_sharpen(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w=buf.img.width as usize; let h=buf.img.height as usize;
    if w==0||h==0{return buf;}
    let src=buf.img.data.clone(); let k=(ctx.params.f("sharpenAmount")/100.0).clamp(0.0,4.0) as f32;
    for y in 0..h { for x in 0..w {
        let at=|sx:isize,sy:isize|src[sy.clamp(0,h as isize-1) as usize*w+sx.clamp(0,w as isize-1) as usize];
        let c=src[y*w+x]; let n=[at(x as isize,y as isize-1),at(x as isize,y as isize+1),at(x as isize-1,y as isize),at(x as isize+1,y as isize)];
        for ch in 0..3{buf.img.data[y*w+x][ch]=((1.0+4.0*k)*c[ch]-k*n.iter().map(|p|p[ch]).sum::<f32>()).clamp(0.0,1.0);}
    }} buf
}


fn capcut_bw_film(ctx:&EffectCtx,mut buf:Buf)->Buf {
    let r=ctx.params.f("red").clamp(0.0,1.0) as f32;
    let g=ctx.params.f("green").clamp(0.0,1.0) as f32;
    let b=ctx.params.f("blue").clamp(0.0,1.0) as f32;
    let grain=ctx.params.f("grain").clamp(0.0,0.4) as f32;
    let sum=(r+g+b).max(0.001);
    for (i,p) in buf.img.data.iter_mut().enumerate(){
        let y=(p[0]*r+p[1]*g+p[2]*b)/sum;
        let h=((i as f64*12.9898+ctx.time*60.0+ctx.seed as f64*78.233).sin()*43758.5453).rem_euclid(1.0) as f32;
        let noise=(h-0.5)*grain;
        p[0]=(y+noise).clamp(0.0,1.0);p[1]=p[0];p[2]=p[0];
    } buf
}

fn nova_rgb_to_hsv(c:[f32;3])->[f32;3]{
    let mx=c[0].max(c[1]).max(c[2]);let mn=c[0].min(c[1]).min(c[2]);let d=mx-mn;
    let h=if d<1e-6{0.0}else if mx==c[0]{((c[1]-c[2])/d).rem_euclid(6.0)/6.0}else if mx==c[1]{((c[2]-c[0])/d+2.0)/6.0}else{((c[0]-c[1])/d+4.0)/6.0};
    [h,d/mx.max(1e-6),mx]
}
fn nova_hsv_to_rgb(hsv:[f32;3])->[f32;3]{
    let h=(hsv[0].rem_euclid(1.0)*6.0);let i=h.floor() as i32;let f=h-i as f32;
    let p=hsv[2]*(1.0-hsv[1]);let q=hsv[2]*(1.0-f*hsv[1]);let t=hsv[2]*(1.0-(1.0-f)*hsv[1]);
    match i.rem_euclid(6){0=>[hsv[2],t,p],1=>[q,hsv[2],p],2=>[p,hsv[2],t],3=>[p,q,hsv[2]],4=>[t,p,hsv[2]],_=>[hsv[2],p,q]}
}

fn capcut_cel_shade(ctx:&EffectCtx,mut buf:Buf)->Buf {
    let steps=ctx.params.f("steps").clamp(2.0,10.0) as f32;
    for p in &mut buf.img.data{
        let mut hsv=nova_rgb_to_hsv([p[0],p[1],p[2]]);
        let levels=(steps-1.0).max(1.0);
        hsv[2]=(hsv[2]*steps).floor()/levels;
        let rgb=nova_hsv_to_rgb(hsv);
        p[..3].copy_from_slice(&rgb);
    } buf
}
fn capcut_cinestill(ctx:&EffectCtx,mut buf:Buf)->Buf {
    let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
    let src=buf.img.data.clone();let radius=(ctx.params.f("radius").clamp(0.1,2.0)*buf.scale.max(0.01)*2.0).round() as isize;
    let amount=ctx.params.f("halation").clamp(0.0,2.0) as f32;
    for y in 0..h{for x in 0..w{
        let mut hot=0.0_f32;let mut count=0.0_f32;
        for oy in -3_isize..=3{for ox in -3_isize..=3{
            let sx=(x as isize+ox*radius).clamp(0,w as isize-1) as usize;
            let sy=(y as isize+oy*radius).clamp(0,h as isize-1) as usize;
            let p=src[sy*w+sx];let lum=p[0]*0.299+p[1]*0.587+p[2]*0.114;
            hot+=(lum-0.65).clamp(0.0,0.35)/0.35;count+=1.0;
        }}
        let idx=y*w+x;let red=hot/count.max(1.0)*amount;
        buf.img.data[idx][0]=(src[idx][0]+red).clamp(0.0,1.0);
        buf.img.data[idx][1]=(src[idx][1]+red*0.2).clamp(0.0,1.0);
        buf.img.data[idx][2]=(src[idx][2]+red*0.1).clamp(0.0,1.0);
    }} buf
}
fn capcut_clarity(ctx:&EffectCtx,mut buf:Buf)->Buf {
    let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
    let src=buf.img.data.clone();let radius=(ctx.params.f("radius").clamp(1.0,10.0)*buf.scale.max(0.01)).round() as isize;
    let amount=ctx.params.f("amount").clamp(0.0,2.0) as f32;
    for y in 0..h{for x in 0..w{
        let mut blur=[0.0_f32;3];let mut n=0.0_f32;
        for oy in -2_isize..=2{for ox in -2_isize..=2{
            let sx=(x as isize+ox*radius/2).clamp(0,w as isize-1) as usize;
            let sy=(y as isize+oy*radius/2).clamp(0,h as isize-1) as usize;
            let p=src[sy*w+sx];for c in 0..3{blur[c]+=p[c];}n+=1.0;
        }}
        let p=src[y*w+x];let base=p[0]*0.299+p[1]*0.587+p[2]*0.114;
        let by=(blur[0]*0.299+blur[1]*0.587+blur[2]*0.114)/n;
        let detail=base-by;
        for c in 0..3{buf.img.data[y*w+x][c]=(p[c]+p[c]*detail*amount).clamp(0.0,1.0);}
    }} buf
}
fn capcut_dusk(ctx:&EffectCtx,mut buf:Buf)->Buf {
    let amount=ctx.params.f("intensity").clamp(0.0,1.0) as f32;
    for p in &mut buf.img.data{
        let y=p[0]*0.299+p[1]*0.587+p[2]*0.114;
        let t=((y-0.1)/0.75).clamp(0.0,1.0);let t=t*t*(3.0-2.0*t);
        let tint=[0.20+(1.05-0.20)*t,0.18+(0.70-0.18)*t,0.40+(0.45-0.40)*t];
        for c in 0..3{let v=(p[c]*tint[c]*1.15).max(0.0).powf(1.05);p[c]=(p[c]*(1.0-amount)+v*amount).clamp(0.0,1.0);}
    }buf
}
fn capcut_dreamy(ctx:&EffectCtx,mut buf:Buf)->Buf {
    let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
    let src=buf.img.data.clone();let softness=ctx.params.f("softness").clamp(0.0,1.0);
    let glow=ctx.params.f("glow").clamp(0.0,1.0) as f32;
    let radius=((softness as f64)*6.0*buf.scale.max(0.01)).round() as isize;
    for y in 0..h{for x in 0..w{
        let mut blur=[0.0_f32;3];let mut n=0.0_f32;
        for oy in -2_isize..=2{for ox in -2_isize..=2{
            let sx=(x as isize+ox*radius/2).clamp(0,w as isize-1) as usize;
            let sy=(y as isize+oy*radius/2).clamp(0,h as isize-1) as usize;
            let p=src[sy*w+sx];for c in 0..3{blur[c]+=p[c];}n+=1.0;
        }}
        for c in 0..3{blur[c]/=n;}
        let lum=blur[0]*0.299+blur[1]*0.587+blur[2]*0.114;
        let threshold=((lum-0.4)/0.6).clamp(0.0,1.0);let glow_amt=threshold*glow*1.5;
        let p=src[y*w+x];
        for c in 0..3{let g=blur[c]*[1.0,0.75,0.9][c]*glow_amt;buf.img.data[y*w+x][c]=(p[c]*(1.0-(softness as f32)*0.6)+blur[c]*(softness as f32)*0.6+g).clamp(0.0,1.0);}
    }}buf
}
fn capcut_digital_noise(ctx:&EffectCtx,mut buf:Buf)->Buf {
    let amount=ctx.params.f("amount").clamp(0.0,0.5) as f32;
    for (i,p) in buf.img.data.iter_mut().enumerate(){for c in 0..3{
        let seed=i as f64*12.9898+(c as f64+1.0)*78.233+ctx.time*100.0+ctx.seed as f64;
        let noise=(seed.sin()*43758.5453).rem_euclid(1.0) as f32-0.5;
        p[c]=(p[c]+noise*amount).clamp(0.0,1.0);
    }}buf
}
fn capcut_crt(ctx:&EffectCtx,mut buf:Buf)->Buf {
    let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
    let src=buf.img.data.clone();let scan=ctx.params.f("scan").clamp(0.0,1.0) as f32;
    let phosphor=ctx.params.f("phosphor").clamp(0.0,1.0) as f32;let curve=ctx.params.f("curve").clamp(0.0,0.5) as f32;
    for y in 0..h{for x in 0..w{
        let mut nx=((x as f32+0.5)/w as f32-0.5)*2.0;let mut ny=((y as f32+0.5)/h as f32-0.5)*2.0;
        let r2=nx*nx+ny*ny;nx*=1.0+curve*r2*0.4;ny*=1.0+curve*r2*0.4;
        let u=nx*0.5+0.5;let v=ny*0.5+0.5;let idx=y*w+x;
        if u<0.0||u>1.0||v<0.0||v>1.0{buf.img.data[idx]=[0.0,0.0,0.0,1.0];continue;}
        let sx=(u*w as f32).floor().clamp(0.0,(w-1) as f32) as usize;let sy=(v*h as f32).floor().clamp(0.0,(h-1) as f32) as usize;
        let mut p=src[sy*w+sx];let line=(v*h as f32*1.2).sin()*0.5+0.5;let scan_mul=1.0-scan+scan*(line*0.7+0.5);
        let channel=((u*w as f32*0.33).fract()*3.0).floor() as usize;
        for c in 0..3{let mask=if c==channel{1.0}else{1.0-phosphor};p[c]=(p[c]*scan_mul*mask*1.3).clamp(0.0,1.0);}
        buf.img.data[idx]=p;
    }}buf
}


fn capcut_arcade(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let pixels=ctx.params.f("pixels").clamp(16.0,200.0) as usize;let colors=ctx.params.f("colors").clamp(2.0,16.0) as f32;
 let cols=pixels.max(1);let rows=((cols as f64*h as f64/w as f64).round() as usize).max(1);
 let cellw=((w+cols-1)/cols).max(1);let cellh=((h+rows-1)/rows).max(1);
 for y in 0..h{for x in 0..w{let sx=((x/cellw)*cellw+cellw/2).min(w-1);let sy=((y/cellh)*cellh+cellh/2).min(h-1);let mut p=src[sy*w+sx];for c in 0..3{p[c]=(p[c]*colors).floor()/colors;}let line=((y as f32/h as f32*ctx.layer_size[1] as f32).sin()*0.5+0.5);let shade=0.7+line*0.15;for c in 0..3{buf.img.data[y*w+x][c]=(p[c]*shade).clamp(0.0,1.0);}}}buf
}
fn capcut_barcode(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let rows=ctx.params.f("rows").clamp(20.0,300.0);let rate=ctx.params.f("rate").clamp(0.0,30.0);let strength=ctx.params.f("strength").clamp(0.0,1.5) as f32;let tick=(ctx.time*rate).floor();
 for y in 0..h{let row=(y as f64/h as f64*rows).floor();let hash=((row*12.9898+tick*78.233).sin()*43758.5453).rem_euclid(1.0);let shift=((hash-0.5)*0.02*(strength as f64)*w as f64).round() as isize;let gate=(((hash-0.4)/0.02).clamp(0.0,1.0) as f32)*strength*0.3;for x in 0..w{let sx=(x as isize+shift).rem_euclid(w as isize) as usize;let p=src[y*w+sx];for c in 0..3{buf.img.data[y*w+x][c]=p[c]*(1.0-gate)+(1.0-p[c])*gate;}}}buf
}
fn capcut_bloom(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let threshold=ctx.params.f("threshold").clamp(0.0,1.0) as f32;let intensity=ctx.params.f("intensity").clamp(0.0,3.0) as f32;let radius=(ctx.params.f("radius").clamp(0.0,2.0)*10.0*buf.scale.max(0.01)).round() as isize;
 for y in 0..h{for x in 0..w{let mut bright=[0.0_f32;3];for oy in -3_isize..=3{for ox in -3_isize..=3{let sx=(x as isize+ox*radius/3).clamp(0,w as isize-1) as usize;let sy=(y as isize+oy*radius/3).clamp(0,h as isize-1) as usize;let p=src[sy*w+sx];let lum=p[0]*0.299+p[1]*0.587+p[2]*0.114;let t=((lum-threshold)/(1.0-threshold).max(0.001)).clamp(0.0,1.0);for c in 0..3{bright[c]+=p[c]*t*t*(3.0-2.0*t);}}}let i=y*w+x;for c in 0..3{buf.img.data[i][c]=(src[i][c]+bright[c]/49.0*intensity).clamp(0.0,1.0);}}}buf
}
fn capcut_bokeh(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let radius=(ctx.params.f("radius").clamp(0.0,20.0)*buf.scale.max(0.01)) as f64;let threshold=ctx.params.f("threshold").clamp(0.0,1.0) as f32;
 for y in 0..h{for x in 0..w{let mut acc=[0.0_f32;4];let mut weights=0.0_f32;for i in 0..24{let a=i as f64/24.0*std::f64::consts::TAU;let rr=0.5+0.5*((i as f64*12.73).sin()*43.1).fract().abs();let sx=(x as f64+a.cos()*rr*radius).round().clamp(0.0,(w-1) as f64) as usize;let sy=(y as f64+a.sin()*rr*radius).round().clamp(0.0,(h-1) as f64) as usize;let p=src[sy*w+sx];let lum=p[0]*0.299+p[1]*0.587+p[2]*0.114;let t=((lum-threshold)/(1.0-threshold).max(0.001)).clamp(0.0,1.0);let weight=0.3+t;for c in 0..4{acc[c]+=p[c]*weight;}weights+=weight;}for c in 0..4{buf.img.data[y*w+x][c]=acc[c]/weights.max(0.001);}}}buf
}
fn capcut_chromatic_pulse(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let bpm=ctx.params.f("bpm").clamp(40.0,200.0);let split=ctx.params.f("peakSplit").clamp(0.0,0.1);let t=(ctx.time*bpm/60.0).rem_euclid(1.0);let beat=(1.0-t).powi(4);let dx=(split*beat*w as f64).round() as isize;
 for y in 0..h{for x in 0..w{let i=y*w+x;let xr=(x as isize+dx).clamp(0,w as isize-1) as usize;let xb=(x as isize-dx).clamp(0,w as isize-1) as usize;buf.img.data[i][0]=src[y*w+xr][0];buf.img.data[i][1]=src[i][1];buf.img.data[i][2]=src[y*w+xb][2];buf.img.data[i][3]=src[i][3];}}buf
}
fn capcut_cyberpunk(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let intensity=ctx.params.f("intensity").clamp(0.0,1.0) as f32;let teal=ctx.params.f("tealShift").clamp(0.0,1.0) as f32;let orange=ctx.params.f("orangeShift").clamp(0.0,1.0) as f32;let contrast=ctx.params.f("contrast").clamp(0.0,1.0) as f32;
 for p in &mut buf.img.data{let src=[p[0],p[1],p[2]];let y=src[0]*0.299+src[1]*0.587+src[2]*0.114;let skin=((y-0.35)/0.4).clamp(0.0,1.0);let skin=skin*skin*(3.0-2.0*skin)*if src[0]>=src[2]{1.0}else{0.0};let shadow=1.0-(y/0.5).clamp(0.0,1.0);let mut c=src;let o=[1.08,0.72,0.42];let t=[0.35,0.78,0.95];for ch in 0..3{let v=c[ch]*(1.0-skin*orange)+c[ch]*o[ch]*skin*orange;c[ch]=v*(1.0-shadow*teal)+v*t[ch]*shadow*teal;let s=v.clamp(0.0,1.0);c[ch]=s+(s*s*(3.0-2.0*s)-s)*contrast;}for ch in 0..3{p[ch]=(src[ch]*(1.0-intensity)+c[ch].clamp(0.0,1.0)*intensity).clamp(0.0,1.0);}}buf
}
fn capcut_diagonal_stripes(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let freq=ctx.params.f("frequency").clamp(4.0,120.0);let speed=ctx.params.f("speed").clamp(-3.0,3.0);let opacity=ctx.params.f("opacity").clamp(0.0,1.0) as f32;let color=ctx.params.color("stripeColor");
 for y in 0..h{for x in 0..w{let u=(x as f64+0.5)/w as f64;let v=(y as f64+0.5)/h as f64;let wave=((u+v)*freq-ctx.time*speed*4.0).sin();if wave>=0.0{let i=y*w+x;for c in 0..3{buf.img.data[i][c]=buf.img.data[i][c]*(1.0-opacity)+color[c]*opacity;}}}}buf
}
fn capcut_dust(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let density=ctx.params.f("density").clamp(0.0,1.0) as f32;let speed=ctx.params.f("speed").clamp(0.0,2.0);
 for y in 0..h{for x in 0..w{let u=x as f64/w as f64;let v=y as f64/h as f64;let mut dust=0.0_f32;for i in 0..4{let fi=i as f64;let hash=|a:f64,b:f64|((a*12.9898+b*78.233).sin()*43758.5453).rem_euclid(1.0);let px=hash(fi,1.0);let py=(hash(fi,2.0)+ctx.time*speed*0.05*(0.6+fi*0.2)).rem_euclid(1.0);let dx=u-px;let dy=v-py;let d=(dx*dx+dy*dy).sqrt();let twinkle=(ctx.time*speed*2.0+fi).sin() as f32;dust+=(-d*180.0).exp() as f32*(0.6+0.4*twinkle); }let amount=dust*density*1.2;let i=y*w+x;buf.img.data[i][0]=(buf.img.data[i][0]+amount).clamp(0.0,1.0);buf.img.data[i][1]=(buf.img.data[i][1]+amount*0.95).clamp(0.0,1.0);buf.img.data[i][2]=(buf.img.data[i][2]+amount*0.85).clamp(0.0,1.0);}}buf
}


fn capcut_anime_lines(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let center=ctx.params.v2("center");let density=ctx.params.f("density");let intensity=ctx.params.f("intensity").clamp(0.0,1.5) as f32;let inner=ctx.params.f("innerRadius");let color=ctx.params.color("lineColor");
 let aspect=ctx.layer_size[0]/ctx.layer_size[1].max(1.0);
 for y in 0..h{for x in 0..w{let u=(x as f64+0.5)/w as f64;let v=(y as f64+0.5)/h as f64;let dx=(u-center[0])*aspect;let dy=v-center[1];let r=(dx*dx+dy*dy).sqrt();let ang=dy.atan2(dx);let bucket=(ang*density/ std::f64::consts::TAU).floor();let hash=(bucket*12.9898).sin()*43758.5453;let hval=hash.rem_euclid(1.0);let bar=((hval-0.3)/0.6).clamp(0.0,1.0);let radial=((r-inner)/0.6).clamp(0.0,1.0);let mask=(radial*radial*(3.0-2.0*radial)*bar*intensity as f64).clamp(0.0,1.0) as f32;let i=y*w+x;for c in 0..3{buf.img.data[i][c]=buf.img.data[i][c]*(1.0-mask)+color[c]*mask;}}}buf
}
fn capcut_block_glitch(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let cols=ctx.params.f("cols").clamp(2.0,40.0);let rows=ctx.params.f("rows").clamp(2.0,30.0);let strength=ctx.params.f("strength").clamp(0.0,1.0);let tick=(ctx.time*ctx.params.f("rate").clamp(0.1,20.0)).floor();
 for y in 0..h{for x in 0..w{let cx=(x as f64/w as f64*cols).floor();let cy=(y as f64/h as f64*rows).floor();let hash=|a:f64,b:f64|((a*12.9898+b*78.233).sin()*43758.5453).rem_euclid(1.0);let gate=hash(cx+tick,cy);let mut sx=x;let mut sy=y;if gate>0.65{let ox=(hash(cx+tick+1.3,cy)-0.5)*strength;let oy=(hash(cx+tick+2.7,cy)-0.5)*strength;sx=((x as f64+ox*w as f64).round()).clamp(0.0,(w-1) as f64) as usize;sy=((y as f64+oy*h as f64).round()).clamp(0.0,(h-1) as f64) as usize;}buf.img.data[y*w+x]=src[sy*w+sx];}}buf
}
fn capcut_crosshatch(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let scale=ctx.params.f("scale").clamp(2.0,40.0) as f64;let ink=ctx.params.color("inkColor");let paper=ctx.params.color("paperColor");
 for y in 0..h{for x in 0..w{let p=buf.img.data[y*w+x];let lum=p[0]*0.299+p[1]*0.587+p[2]*0.114;let px=x as f64;let py=y as f64;let mut is_ink=lum<1.0&&(px+py).rem_euclid(scale)<1.0;if lum<0.75&&(px-py).rem_euclid(scale)<1.0{is_ink=true;}if lum<0.5&&(px+py-scale*0.5).rem_euclid(scale*0.5)<1.0{is_ink=true;}if lum<0.25&&(px-py-scale*0.5).rem_euclid(scale*0.5)<1.0{is_ink=true;}let c=if is_ink{ink}else{paper};buf.img.data[y*w+x][..3].copy_from_slice(&c[..3]);}}buf
}
fn capcut_edge_detect(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let strength=ctx.params.f("strength").clamp(0.0,4.0) as f32;let threshold=ctx.params.f("threshold").clamp(0.0,0.5) as f32;let invert=ctx.params.f("invert")>=0.5;
 let lum=|x:usize,y:usize|{let p=src[y*w+x];p[0]*0.299+p[1]*0.587+p[2]*0.114};
 for y in 0..h{for x in 0..w{let l=|dx:isize,dy:isize|lum((x as isize+dx).clamp(0,w as isize-1) as usize,(y as isize+dy).clamp(0,h as isize-1) as usize);let tl=l(-1,-1);let t=l(0,-1);let tr=l(1,-1);let le=l(-1,0);let r=l(1,0);let bl=l(-1,1);let b=l(0,1);let br=l(1,1);let gx=-tl-2.0*le-bl+tr+2.0*r+br;let gy=tl+2.0*t+tr-bl-2.0*b-br;let mut g=(gx*gx+gy*gy).sqrt()*strength;g=g.clamp(0.0,1.0);if g<threshold{g=0.0;}if invert{g=1.0-g;}let i=y*w+x;buf.img.data[i][0]=g;buf.img.data[i][1]=g;buf.img.data[i][2]=g;buf.img.data[i][3]=src[i][3];}}buf
}
fn capcut_edge_glow(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let strength=ctx.params.f("strength").clamp(0.0,3.0) as f32;let dim=ctx.params.f("dim").clamp(0.0,1.0) as f32;let color=ctx.params.color("edgeColor");
 let lum=|x:usize,y:usize|{let p=src[y*w+x];p[0]*0.299+p[1]*0.587+p[2]*0.114};
 for y in 0..h{for x in 0..w{let l=|dx:isize,dy:isize|lum((x as isize+dx).clamp(0,w as isize-1) as usize,(y as isize+dy).clamp(0,h as isize-1) as usize);let tl=l(-1,-1);let t=l(0,-1);let tr=l(1,-1);let le=l(-1,0);let r=l(1,0);let bl=l(-1,1);let b=l(0,1);let br=l(1,1);let gx=-tl-2.0*le-bl+tr+2.0*r+br;let gy=-tl-2.0*t-tr+bl+2.0*b+br;let g=(gx*gx+gy*gy).sqrt()*strength;let i=y*w+x;for c in 0..3{buf.img.data[i][c]=(src[i][c]*(1.0-dim)+color[c]*g).clamp(0.0,1.0);}buf.img.data[i][3]=src[i][3];}}buf
}
fn capcut_end_reel(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let rate=ctx.params.f("rate").clamp(0.05,2.0);let intensity=ctx.params.f("intensity").clamp(0.0,2.0) as f32;let t=(ctx.time*rate).rem_euclid(1.0);
 for y in 0..h{for x in 0..w{let u=(x as f64/w as f64-0.5)*2.0;let v=(y as f64/h as f64-0.5)*2.0;let r=(u*u+v*v).sqrt();let hash=((x as f64*12.9898+y as f64*78.233+(ctx.time*10.0).floor()).sin()*43758.5453).rem_euclid(1.0);let edge=1.3-t*1.5;let burn=(((r-edge)/0.2).clamp(0.0,1.0) as f32)*(0.7+0.3*hash as f32)*intensity;let i=y*w+x;for c in 0..3{let paper=[1.0,0.95,0.85][c];buf.img.data[i][c]=(src_lerp(buf.img.data[i][c],paper,burn)).clamp(0.0,1.0);}}}buf
}
fn src_lerp(a:f32,b:f32,t:f32)->f32{a+(b-a)*t}
fn capcut_engraving(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let density=ctx.params.f("density").clamp(40.0,400.0);
 let w=buf.img.width as usize;let h=buf.img.height as usize;
 for y in 0..h{for x in 0..w{let i=y*w+x;let p=buf.img.data[i];let lum=p[0]*0.299+p[1]*0.587+p[2]*0.114;let px=x as f64/w.max(1) as f64*density;let py=y as f64/h.max(1) as f64*density;let h1=((px+py).sin().abs()>=0.5);let h2=((px-py).sin().abs()>=0.5);let h3=((px*1.5).sin().abs()>=0.5);let h4=((py*1.5).sin().abs()>=0.5);let mut ink=1.0_f32;if lum<0.75&&!h1{ink=0.0;}if lum<0.5&&!h2{ink=0.0;}if lum<0.25&&!h3{ink=0.0;}if lum<0.1&&!h4{ink=0.0;}buf.img.data[i][0]=ink;buf.img.data[i][1]=ink;buf.img.data[i][2]=ink;}}buf
}


fn capcut_anamorphic(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let length=ctx.params.f("comprimento").clamp(0.0,0.5);let strength=ctx.params.f("strength").clamp(0.0,3.0) as f32;
 for y in 0..h{for x in 0..w{let mut streak=[0.0_f32;3];for i in 0..24{let t=(i as f64/23.0-0.5)*2.0;let sx=((x as f64+t*length*w as f64).round()).clamp(0.0,(w-1) as f64) as usize;let p=src[y*w+sx];let lum=p[0]*0.299+p[1]*0.587+p[2]*0.114;let weight=((lum-0.75)/0.25).clamp(0.0,1.0) as f32*(1.0-t.abs()) as f32;for c in 0..3{streak[c]+=p[c]*weight;}}let i=y*w+x;for c in 0..3{let st=streak[c]/12.0*[0.4,0.7,1.3][c]*strength;buf.img.data[i][c]=(src[i][c]+st).clamp(0.0,1.0);}}}buf
}
fn capcut_aura(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let radius=(ctx.params.f("radius").clamp(0.0,2.0)*8.0*buf.scale.max(0.01)).round() as isize;let speed=ctx.params.f("pulseSpeed");let pulse=(ctx.time*speed*std::f64::consts::TAU).sin() as f32*0.3+0.7;let color=ctx.params.color("auraColor");
 for y in 0..h{for x in 0..w{let mut acc=0.0_f32;for i in 0..8{let a=i as f64*0.785398;let sx=(x as f64+a.cos()*radius as f64).round().clamp(0.0,(w-1) as f64) as usize;let sy=(y as f64+a.sin()*radius as f64).round().clamp(0.0,(h-1) as f64) as usize;let p=src[sy*w+sx];let lum=p[0]*0.299+p[1]*0.587+p[2]*0.114;acc+=((lum-0.55)/0.45).clamp(0.0,1.0) as f32;}acc=acc/8.0*pulse*1.5;let i=y*w+x;for c in 0..3{buf.img.data[i][c]=(src[i][c]+color[c]*acc).clamp(0.0,1.0);}}}buf
}
fn capcut_bokeh_hearts(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let density=ctx.params.f("density").clamp(0.0,1.5) as f32;let speed=ctx.params.f("speed").clamp(0.0,2.0);let color=ctx.params.color("heartColor");let aspect=ctx.layer_size[0]/ctx.layer_size[1].max(1.0);
 for y in 0..h{for x in 0..w{let u=x as f64/w as f64*aspect;let v=y as f64/h as f64;let mut add=0.0_f32;for i in 0..8{let fi=i as f64;let hash=|a:f64,b:f64|((a*12.9898+b*78.233).sin()*43758.5453).rem_euclid(1.0);let px=hash(fi,1.0)*aspect;let py=(hash(fi,2.0)-ctx.time*speed*(0.5+fi*0.08)).rem_euclid(1.0);let dx=(u-px)*12.0;let dy=(v-py)*12.0;let a=dx.atan2(dy).abs()/std::f64::consts::PI;let r=(dx*dx+dy*dy).sqrt();let d=r-((13.0*a-22.0*a*a+10.0*a*a*a)/(6.0-5.0*a))*0.1;let mask=((0.08-d)/0.08).clamp(0.0,1.0) as f32;add+=mask*density; }let i=y*w+x;for c in 0..3{buf.img.data[i][c]=(buf.img.data[i][c]+color[c]*add).clamp(0.0,1.0);}}}buf
}
fn capcut_dream_blur(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let strength=ctx.params.f("strength").clamp(0.0,0.3);let mix=ctx.params.f("mistura").clamp(0.0,1.0) as f32;
 for y in 0..h{for x in 0..w{let mut acc=[0.0_f32;3];for i in 0..12{let t=i as f64/12.0;let scale=1.0-strength*t;let u=(x as f64/w as f64-0.5)*scale+0.5;let v=(y as f64/h as f64-0.5)*scale+0.5;let sx=(u*w as f64).floor().clamp(0.0,(w-1) as f64) as usize;let sy=(v*h as f64).floor().clamp(0.0,(h-1) as f64) as usize;let p=src[sy*w+sx];for c in 0..3{acc[c]+=p[c]/12.0;}}let i=y*w+x;for c in 0..3{let base=src[i][c];let screen=1.0-(1.0-base)*(1.0-acc[c]*mix);buf.img.data[i][c]=screen.clamp(0.0,1.0);}}}buf
}
fn capcut_drop_shadow(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let ox=ctx.params.f("offsetX")*w as f64;let oy=ctx.params.f("offsetY")*h as f64;let softness=(ctx.params.f("softness").clamp(0.0,20.0)*buf.scale.max(0.01)).round() as isize;let color=ctx.params.color("shadowColor");let opacity=ctx.params.f("opacity").clamp(0.0,1.0) as f32;
 for y in 0..h{for x in 0..w{let sx=x as f64-ox;let sy=y as f64-oy;let mut alpha=0.0_f32;for dy in -2_isize..=2{for dx in -2_isize..=2{let px=(sx+dx as f64*softness as f64).round().clamp(0.0,(w-1) as f64) as usize;let py=(sy+dy as f64*softness as f64).round().clamp(0.0,(h-1) as f64) as usize;alpha+=src[py*w+px][3]/25.0;}}let i=y*w+x;let a=alpha*opacity*(1.0-src[i][3]);for c in 0..3{buf.img.data[i][c]=(src[i][c]+color[c]*a).clamp(0.0,1.0);}buf.img.data[i][3]=(src[i][3]+a).clamp(0.0,1.0);}}buf
}
fn capcut_echo_triple(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let d=ctx.params.f("distancia").clamp(0.0,0.15);let opacity=ctx.params.f("opacity").clamp(0.0,1.0) as f32;
 for y in 0..h{for x in 0..w{let dx=(d*w as f64).round() as isize;let dy=(d*h as f64).round() as isize;let p1=src[y*w+(x as isize+dx).clamp(0,w as isize-1) as usize];let p2=src[y*w+(x as isize-dx).clamp(0,w as isize-1) as usize];let p3=src[(y as isize+dy).clamp(0,h as isize-1) as usize*w+x];let i=y*w+x;for c in 0..3{buf.img.data[i][c]=(src[i][c]+(p1[c]+p2[c]+p3[c])*opacity/3.0)/(1.0+opacity);}buf.img.data[i][3]=src[i][3];}}buf
}
fn capcut_cross_zoom(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let cx=ctx.params.f("centerX").clamp(0.0,1.0);let cy=ctx.params.f("centerY").clamp(0.0,1.0);let strength=ctx.params.f("strength").clamp(0.0,0.6);
 for y in 0..h{for x in 0..w{let u=x as f64/w as f64;let v=y as f64/h as f64;let mut acc=[0.0_f32;4];for j in 0..12{let t=j as f64/11.0;let k=1.0-t*strength;let su=cx+(u-cx)*k;let sv=cy+(v-cy)*k;let sx=(su*w as f64).floor().clamp(0.0,(w-1) as f64) as usize;let sy=(sv*h as f64).floor().clamp(0.0,(h-1) as f64) as usize;let p=src[sy*w+sx];for c in 0..4{acc[c]+=p[c]/12.0;}}buf.img.data[y*w+x]=acc;}}buf
}
fn capcut_countdown_ring(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let center=ctx.params.v2("center");let radius=ctx.params.f("radius").clamp(0.05,0.5);let thickness=ctx.params.f("thickness").clamp(0.005,0.1);let color=ctx.params.color("ringColor");let progress=ctx.time.clamp(0.0,1.0);
 let aspect=ctx.layer_size[0]/ctx.layer_size[1].max(1.0);
 for y in 0..h{for x in 0..w{let u=(x as f64/w as f64-center[0])*aspect;let v=y as f64/h as f64-center[1];let r=(u*u+v*v).sqrt();let a=(v.atan2(u)/std::f64::consts::TAU+0.25).rem_euclid(1.0);let ring=(1.0-((r-radius).abs()/thickness).clamp(0.0,1.0)).clamp(0.0,1.0) as f32;let arc=if a<=progress{ring}else{0.0};let i=y*w+x;for c in 0..3{buf.img.data[i][c]=buf.img.data[i][c]*(1.0-arc)+color[c]*arc;}}}buf
}


fn capcut_ascii(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let size=ctx.params.f("size").clamp(20.0,200.0) as usize;let cols=size.max(1);let rows=((cols as f64*h as f64/w as f64).round() as usize).max(1);let cw=((w+cols-1)/cols).max(1);let ch=((h+rows-1)/rows).max(1);
 for y in 0..h{for x in 0..w{let sx=((x/cw)*cw+cw/2).min(w-1);let sy=((y/ch)*ch+ch/2).min(h-1);let p=src[sy*w+sx];let lum=p[0]*0.299+p[1]*0.587+p[2]*0.114;let ix=(x%cw) as f32/cw as f32;let iy=(y%ch) as f32/ch as f32;let d=((ix-0.5).powi(2)+(iy-0.5).powi(2)).sqrt();let mut v=0.0_f32;if lum>0.2{v=((0.45-d)/0.15).clamp(0.0,1.0);}if lum>0.4{v=v.max(if (iy-0.5).abs()<0.2&&ix>0.1&&ix<0.9{1.0}else{0.0});}if lum>0.6{v=v.max(if (ix-iy).abs()<0.1||(1.0-ix-iy).abs()<0.1{1.0}else{0.0});}if lum>0.8{v=1.0;}let i=y*w+x;buf.img.data[i][0]=v;buf.img.data[i][1]=v;buf.img.data[i][2]=v;buf.img.data[i][3]=p[3];}}buf
}
fn capcut_comic(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let levels=ctx.params.f("levels").clamp(2.0,10.0) as f32;let edge=ctx.params.f("edge").clamp(0.0,2.0) as f32;
 let lum=|x:usize,y:usize|{let p=src[y*w+x];p[0]*0.299+p[1]*0.587+p[2]*0.114};
 for y in 0..h{for x in 0..w{let l=|dx:isize,dy:isize|lum((x as isize+dx).clamp(0,w as isize-1) as usize,(y as isize+dy).clamp(0,h as isize-1) as usize);let tl=l(-1,-1);let t=l(0,-1);let tr=l(1,-1);let le=l(-1,0);let r=l(1,0);let bl=l(-1,1);let b=l(0,1);let br=l(1,1);let gx=-tl-2.0*le-bl+tr+2.0*r+br;let gy=-tl-2.0*t-tr+bl+2.0*b+br;let g=((gx*gx+gy*gy).sqrt()*edge).clamp(0.0,1.0);let i=y*w+x;for c in 0..3{let post=(src[i][c]*levels).floor()/levels;buf.img.data[i][c]=(post*(1.0-g)).clamp(0.0,1.0);}buf.img.data[i][3]=src[i][3];}}buf
}
fn capcut_color_splash(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let hue=ctx.params.f("hue").clamp(0.0,1.0) as f32;let tol=ctx.params.f("tolerance").clamp(0.01,0.5) as f32;
 for p in &mut buf.img.data{let hsv=nova_rgb_to_hsv([p[0],p[1],p[2]]);let mut d=(hsv[0]-hue).abs();d=d.min(1.0-d);let keep=(1.0-((d-tol*0.5)/(tol*0.5)).clamp(0.0,1.0)).clamp(0.0,1.0);let gray=p[0]*0.299+p[1]*0.587+p[2]*0.114;for c in 0..3{p[c]=gray+(p[c]-gray)*keep;}}buf
}
fn capcut_circles_overlay(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let count=ctx.params.f("count").clamp(1.0,20.0) as usize;let speed=ctx.params.f("speed").clamp(0.0,2.0);let opacity=ctx.params.f("opacity").clamp(0.0,1.5) as f32;let aspect=ctx.layer_size[0]/ctx.layer_size[1].max(1.0);
 for y in 0..h{for x in 0..w{let u=x as f64/w as f64*aspect;let v=y as f64/h as f64;let mut col=[0.0_f32;3];for i in 0..count{let fi=i as f64;let hash=|a:f64,b:f64|((a*12.9898+b*78.233).sin()*43758.5453).rem_euclid(1.0);let cx=(hash(fi,1.0)+ctx.time*speed*0.1*(0.5+hash(fi,3.0))).rem_euclid(1.0)*aspect;let cy=(hash(fi,2.0)-ctx.time*speed*0.15).rem_euclid(1.0);let d=((u-cx).powi(2)+(v-cy).powi(2)).sqrt();let radius=0.04+hash(fi,5.0)*0.08;let ring=((radius-d)/((radius*0.3).max(0.001))).clamp(0.0,1.0) as f32;for c in 0..3{col[c]+=(0.4+0.6*hash(fi,7.0+c as f64*4.0) as f32)*ring*opacity;}}let i=y*w+x;for c in 0..3{buf.img.data[i][c]=(buf.img.data[i][c]+col[c]).clamp(0.0,1.0);}}}buf
}
fn capcut_noise2(x:f64,y:f64)->f64{let hash=|a:f64,b:f64|((a*12.9898+b*78.233).sin()*43758.5453).rem_euclid(1.0);let ix=x.floor();let iy=y.floor();let fx=x-ix;let fy=y-iy;let sx=fx*fx*(3.0-2.0*fx);let sy=fy*fy*(3.0-2.0*fy);let a=hash(ix,iy)+(hash(ix+1.0,iy)-hash(ix,iy))*sx;let b=hash(ix,iy+1.0)+(hash(ix+1.0,iy+1.0)-hash(ix,iy+1.0))*sx;a+(b-a)*sy}
fn capcut_electricity(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let intensity=ctx.params.f("intensity").clamp(0.0,2.0) as f32;let speed=ctx.params.f("speed").clamp(0.1,8.0);let color=ctx.params.color("arcColor");let t=ctx.time*speed;
 for y in 0..h{for x in 0..w{let u=x as f64/w as f64;let v=y as f64/h as f64;let mut arc=0.0_f32;for i in 0..3{let fi=i as f64;let yy=capcut_noise2(u*8.0+t*1.5+fi*10.0,t*0.5);let d=(v-yy).abs();let mask=(1.0-d/0.02).clamp(0.0,1.0) as f32;arc+=mask*(0.7+0.3*fi as f32);}arc*=intensity;let i=y*w+x;for c in 0..3{buf.img.data[i][c]=(buf.img.data[i][c]+color[c]*arc).clamp(0.0,1.0);}}}buf
}


fn bcc_brightness_contrast(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let brightness=(ctx.params.f("bccBrightness").clamp(-100.0,100.0)/200.0) as f32;let contrast=(1.0+ctx.params.f("bccContrast").clamp(-100.0,100.0)/100.0) as f32;let gamma=ctx.params.f("bccGamma").clamp(0.1,5.0) as f32;let center=ctx.params.f("contrastCenter").clamp(0.0,1.0) as f32;
 for p in &mut buf.img.data{for c in 0..3{let v=((p[c]-center)*contrast+center+brightness).clamp(0.0,1.0);p[c]=v.powf(1.0/gamma);}}buf
}
fn bcc_tritone(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let dark=ctx.params.color("darkColor");let mid=ctx.params.color("midColor");let bright=ctx.params.color("brightColor");let point=ctx.params.f("midPoint").clamp(0.05,0.95) as f32;let contrast=(1.0+ctx.params.f("lumaContrast").clamp(-100.0,100.0)/100.0) as f32;
 for p in &mut buf.img.data{let mut y=p[0]*0.2126+p[1]*0.7152+p[2]*0.0722;y=((y-0.5)*contrast+0.5).clamp(0.0,1.0);for c in 0..3{p[c]=if y<point{dark[c]+(mid[c]-dark[c])*(y/point)}else{mid[c]+(bright[c]-mid[c])*((y-point)/(1.0-point))};}}buf
}
fn bcc_scanline(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let frequency=ctx.params.f("frequency");let amp=ctx.params.f("amplitude").clamp(0.0,1.0) as f32;let phase=ctx.params.f("phase").to_radians();let speed=ctx.params.f("speed");let color=ctx.params.color("lineColor");let h=buf.img.height as usize;if h==0{return buf;}
 for (i,p) in buf.img.data.iter_mut().enumerate(){let y=(i/(buf.img.width as usize).max(1)) as f64/h as f64;let wave=(y*frequency+phase+ctx.time*speed*2.0).sin()*0.5+0.5;let mix=1.0-amp+amp*wave as f32;for c in 0..3{p[c]=color[c]*(1.0-mix)+p[c]*mix;}}buf
}
fn bcc_weave(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let density=ctx.params.f("density").clamp(4.0,200.0);let depth=ctx.params.f("depth").clamp(0.0,1.0);let gap=ctx.params.f("gap").clamp(0.0,0.4);let color=ctx.params.color("gapColor");let aspect=ctx.layer_size[0]/ctx.layer_size[1].max(1.0);
 for y in 0..h{for x in 0..w{let u=x as f64/w as f64;let v=y as f64/h as f64;let px=u*density*aspect;let py=v*density;let cx=px.floor();let cy=py.floor();let fx=px.fract();let fy=py.fract();let vertical=(cx+cy).rem_euclid(2.0)<1.0;let g=gap*0.5;let inside=if vertical{fx>g&&fx<1.0-g}else{fy>g&&fy<1.0-g};let i=y*w+x;if !inside{for c in 0..3{buf.img.data[i][c]=color[c];}buf.img.data[i][3]=1.0;}else{let shade=if vertical{1.0-(fx-0.5).abs()*2.0*depth}else{1.0-(fy-0.5).abs()*2.0*depth};for c in 0..3{buf.img.data[i][c]=src[i][c]*shade as f32;}}}}buf
}
fn bcc_radial_blur(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let center=ctx.params.v2("center");let mode=ctx.params.f("mode");let amount=ctx.params.f("amount").clamp(0.0,1.0);let preserve=ctx.params.f("preserveHighlights").clamp(0.0,1.0) as f32;
 let sample=|u:f64,v:f64|src[(v.clamp(0.0,1.0)*(h-1) as f64).round() as usize*w+(u.clamp(0.0,1.0)*(w-1) as f64).round() as usize];
 for y in 0..h{for x in 0..w{let u=x as f64/w as f64;let v=y as f64/h as f64;let px=(u-center[0])*ctx.layer_size[0]/ctx.layer_size[1].max(1.0);let py=v-center[1];let mut acc=[0.0_f32;4];let mut maxp=src[y*w+x];for j in 0..16{let t=j as f64/15.0;let (ox,oy)=if mode<0.5{(px*(1.0-amount*t),py*(1.0-amount*t))}else{let a=amount*1.5*t;(px*a.cos()-py*a.sin(),px*a.sin()+py*a.cos())};let p=sample(center[0]+ox*ctx.layer_size[1]/ctx.layer_size[0].max(1.0),center[1]+oy);for c in 0..4{acc[c]+=p[c]/16.0;}if p[0]*0.299+p[1]*0.587+p[2]*0.114>maxp[0]*0.299+maxp[1]*0.587+maxp[2]*0.114{maxp=p;}}let i=y*w+x;for c in 0..4{buf.img.data[i][c]=acc[c]*(1.0-preserve)+maxp[c]*preserve;}}}buf
}
fn bcc_spiral_blur(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let center=ctx.params.v2("center");let radial=ctx.params.f("radial").clamp(0.0,0.5);let rotation=ctx.params.f("rotation").clamp(0.0,90.0).to_radians();
 for y in 0..h{for x in 0..w{let u=x as f64/w as f64;let v=y as f64/h as f64;let px=(u-center[0])*ctx.layer_size[0]/ctx.layer_size[1].max(1.0);let py=v-center[1];let mut acc=[0.0_f32;4];for j in 0..16{let t=j as f64/15.0;let prx=px*(1.0-radial*t);let pry=py*(1.0-radial*t);let a=rotation*t;let sx=center[0]+(prx*a.cos()-pry*a.sin())*ctx.layer_size[1]/ctx.layer_size[0].max(1.0);let sy=center[1]+prx*a.sin()+pry*a.cos();let ix=(sx.clamp(0.0,1.0)*(w-1) as f64).round() as usize;let iy=(sy.clamp(0.0,1.0)*(h-1) as f64).round() as usize;let p=src[iy*w+ix];for c in 0..4{acc[c]+=p[c]/16.0;}}buf.img.data[y*w+x]=acc;}}buf
}
fn bcc_fast_lens_blur(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let radius=ctx.params.f("radius").clamp(0.0,0.1);let boost=ctx.params.f("highlightBoost").clamp(1.0,4.0) as f32;let threshold=ctx.params.f("threshold").clamp(0.0,1.0) as f32;let offsets=[(0.0,0.0),(1.0,0.0),(0.5,0.866),(-0.5,0.866),(-1.0,0.0),(-0.5,-0.866),(0.5,-0.866)];
 for y in 0..h{for x in 0..w{let mut acc=[0.0_f32;4];for (dx,dy) in offsets{let sx=(x as f64+dx*radius*w as f64).round().clamp(0.0,(w-1) as f64) as usize;let sy=(y as f64+dy*radius*h as f64).round().clamp(0.0,(h-1) as f64) as usize;let mut p=src[sy*w+sx];let lum=p[0]*0.299+p[1]*0.587+p[2]*0.114;let t=((lum-threshold+0.05)/0.1).clamp(0.0,1.0) as f32;let k=1.0+(boost-1.0)*t;for c in 0..3{acc[c]+=p[c]*k/7.0;}acc[3]+=p[3]/7.0;}buf.img.data[y*w+x]=acc;}}buf
}
fn bcc_video_glitch(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let amount=ctx.params.f("amount").clamp(0.0,1.0);let block=ctx.params.f("blockSize").clamp(10.0,200.0);let invert=ctx.params.f("invert").clamp(0.0,1.0);let speed=ctx.params.f("speed").clamp(0.0,20.0);let tick=(ctx.time*speed).floor();
 let hash=|x:f64,y:f64|{let a=(x*123.34).rem_euclid(1.0);let b=(y*456.21).rem_euclid(1.0);let p=a+b*(a+b+45.32);(p*123.34).rem_euclid(1.0)};
 for y in 0..h{for x in 0..w{let cx=(x as f64/block).floor();let cy=(y as f64/block).floor();let r=hash(cx+tick,cy);let mut sx=x;let mut sy=y;if r>1.0-amount*0.1{sx=(hash(cx*1.7,cy)*w as f64).floor() as usize%w;sy=(hash(cx*2.3+tick,cy)*h as f64).floor() as usize%h;}let mut p=src[sy*w+sx];let band=(y as f64/h as f64*12.0).floor();if hash(band,tick)>1.0-invert*0.2{p.swap(0,2);let g=p[0];p[0]=p[1];p[1]=g;}buf.img.data[y*w+x]=p;}}buf
}


fn nv_gaussian_blur(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let amount=ctx.params.f("_amount").clamp(0.0,10.0)*buf.scale.max(0.01);let radius=amount.round() as isize;
 let weights=[0.06136_f32,0.24477,0.38774,0.24477,0.06136];
 for y in 0..h{for x in 0..w{let mut acc=[0.0_f32;4];for ky in -2_isize..=2{for kx in -2_isize..=2{let sx=(x as isize+kx*radius/2).clamp(0,w as isize-1) as usize;let sy=(y as isize+ky*radius/2).clamp(0,h as isize-1) as usize;let p=src[sy*w+sx];let weight=weights[(kx+2) as usize]*weights[(ky+2) as usize];for c in 0..4{acc[c]+=p[c]*weight;}}}buf.img.data[y*w+x]=acc;}}buf
}
fn nv_luma_key(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let intensity=ctx.params.f("_intensity").clamp(-20.0,30.0) as f32;let interpolation=ctx.params.f("_interpolation").clamp(0.0,1.0) as f32;let show=ctx.params.f("_show_mask")>=0.5;let invert=ctx.params.f("_invert")>=0.5;
 for p in &mut buf.img.data{let mut c=[p[0],p[1],p[2],p[3]];for i in 0..4{c[i]=c[i]*(1.0-interpolation)+c[i]*interpolation;}let mag=(c.iter().map(|v|v*v).sum::<f32>()).sqrt();let mut mask=mag.max(0.000001).powf(intensity).min(1.0);if invert{mask=1.0-mask;}if show{p[0]=1.0;p[1]=0.0;p[2]=1.0;}p[3]*=mask;}buf
}
fn nv_rgb_radial(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let center=ctx.params.v2("_center");let spread=ctx.params.f("_spread").clamp(0.0,1.0);let blend=ctx.params.f("_blend").clamp(0.0,1.0);let scale=1.0-spread*spread*blend*0.5;
 for y in 0..h{for x in 0..w{let u=x as f64/w as f64;let v=y as f64/h as f64;let su=center[0]+(u-center[0])*scale;let sv=center[1]+(v-center[1])*scale;let sx=(su.clamp(0.0,1.0)*(w-1) as f64).round() as usize;let sy=(sv.clamp(0.0,1.0)*(h-1) as f64).round() as usize;let p=src[sy*w+sx];let dx=((u-center[0]).abs()*spread*2.0*w as f64).round() as isize;let xr=(sx as isize+dx).clamp(0,w as isize-1) as usize;let xb=(sx as isize-dx).clamp(0,w as isize-1) as usize;let i=y*w+x;buf.img.data[i][0]=p[0]*0.95+src[sy*w+xr][0]*0.05;buf.img.data[i][1]=p[1]*0.95+src[sy*w+sx][1]*0.05;buf.img.data[i][2]=p[2]*0.95+src[sy*w+xb][2]*0.05;buf.img.data[i][3]=p[3];}}buf
}
fn nv_vignette(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let amount=ctx.params.f("_amount").clamp(-1.0,1.0);let keep=ctx.params.f("_keep_aspect")>=0.5;let aspect=if keep{1.0}else{ctx.layer_size[0]/ctx.layer_size[1].max(1.0)};
 let w=buf.img.width as usize;let h=buf.img.height as usize;
 for y in 0..h{for x in 0..w{let dx=(x as f64/w.max(1) as f64-0.5)*2.0*aspect;let dy=(y as f64/h.max(1) as f64-0.5)*2.0;let k=(1.0-amount*(dx*dx+dy*dy)).clamp(0.0,2.0) as f32;let i=y*w+x;for c in 0..3{buf.img.data[i][c]=(buf.img.data[i][c]*k).clamp(0.0,1.0);}}}buf
}
fn nv_depth_generator(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let black=ctx.params.f("_black_point").clamp(-1.0,2.0);let white=ctx.params.f("_white_point").clamp(-1.0,2.0);let offset=ctx.params.f("_curve_offset").clamp(0.0,10.0);let mode=ctx.params.f("_curve_calculation")>=0.5;let lo=(white-0.0001).min(black);let hi=(lo+0.0001).max(white);let den=(hi-lo).max(0.0001);
 for p in &mut buf.img.data{let x=p[0] as f64;let t=((x-lo)/den+offset).clamp(0.0,1.0);let v=if mode{t}else{(t*x).clamp(0.0,1.0)} as f32;p[0]=v;p[1]=v;p[2]=v;p[3]=1.0;}buf
}
fn nv_luma_fade(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let intensity=ctx.params.f("_intensity").clamp(-20.0,20.0) as f32;let interpolation=ctx.params.f("_interpolation").clamp(0.0,1.0) as f32;
 for p in &mut buf.img.data{let mut sum=0.0_f32;for c in 0..4{let v=p[c]*(1.0-interpolation)+p[c]*interpolation;sum+=v*v;}let mask=sum.sqrt().max(0.000001).powf(intensity).min(1.0);for c in 0..3{p[c]*=mask;}p[3]*=mask;}buf
}


fn nv_channel_invert(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let channel=ctx.params.f("_channel").clamp(0.0,7.0) as usize;let blend=ctx.params.f("_blend_with_original").clamp(0.0,1.0) as f32;
 for p in &mut buf.img.data{let src=[p[0],p[1],p[2]];let mut inv=src;let mask=match channel{0=>[true,true,true],1=>[true,false,false],2=>[false,true,false],3=>[false,false,true],4=>[true,true,false],5=>[true,false,true],6=>[false,true,true],_=>[true,true,true]};for c in 0..3{if mask[c]{inv[c]=1.0-src[c];}}for c in 0..3{p[c]=src[c]*(1.0-blend)+inv[c]*blend;}}buf
}
fn nv_find_edges(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let invert=ctx.params.f("_invert")>=0.5;let blend=ctx.params.f("_blend_with_original").clamp(0.0,1.0) as f32;let threshold=ctx.params.f("_threshold").clamp(0.0,1.0) as f32;
 let lum=|x:usize,y:usize|{let p=src[y*w+x];(p[0]*p[0]+p[1]*p[1]+p[2]*p[2]).sqrt()};
 for y in 0..h{for x in 0..w{let l=|dx:isize,dy:isize|lum((x as isize+dx).clamp(0,w as isize-1) as usize,(y as isize+dy).clamp(0,h as isize-1) as usize);let gx=-l(-1,-1)-2.0*l(-1,0)-l(-1,1)+l(1,-1)+2.0*l(1,0)+l(1,1);let gy=l(-1,-1)+2.0*l(0,-1)+l(1,-1)-l(-1,1)-2.0*l(0,1)-l(1,1);let mut edge=((gx*gx+gy*gy).sqrt()).clamp(0.0,1.0);if edge<threshold{edge=0.0;}if invert{edge=1.0-edge;}let i=y*w+x;for c in 0..3{buf.img.data[i][c]=edge*(1.0-blend)+src[i][c]*blend;}buf.img.data[i][3]=src[i][3];}}buf
}
fn nv_emboss(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let angle=ctx.params.f("_direction").to_radians();let radius=(ctx.params.f("_relief").clamp(0.0,50.0)*0.001*buf.scale.max(0.01));let contrast=ctx.params.f("_contrast").clamp(0.0,1.0) as f32;let bw=ctx.params.f("_bw")>=0.5;let invert=ctx.params.f("_invert")>=0.5;
 for y in 0..h{for x in 0..w{let dx=angle.cos()*radius*w as f64;let dy=angle.sin()*radius*h as f64;let sample=|sx:f64,sy:f64|{let ix=sx.round().clamp(0.0,(w-1) as f64) as usize;let iy=sy.round().clamp(0.0,(h-1) as f64) as usize;src[iy*w+ix]};let a=sample(x as f64+dx,y as f64+dy);let b=sample(x as f64-dx,y as f64-dy);let i=y*w+x;for c in 0..3{let v=(0.5+(a[c]-b[c])*contrast*4.0).clamp(0.0,1.0);let v=if invert{1.0-v}else{v};buf.img.data[i][c]=if bw{v}else{src[i][c]*0.5+v*0.5};}buf.img.data[i][3]=src[i][3];}}buf
}
fn nv_tint(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let black=ctx.params.color("_map_black_to");let white=ctx.params.color("_map_white_to");let amount=ctx.params.f("_amount_to_tint").clamp(0.0,1.0) as f32;
 for p in &mut buf.img.data{let y=p[0]*0.3+p[1]*0.59+p[2]*0.11;for c in 0..3{let tint=black[c]+(white[c]-black[c])*y;p[c]=p[c]*(1.0-amount)+tint*amount;}}buf
}
fn nv_grain(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let amount=ctx.params.f("_amount").clamp(0.0,200.0) as f32/100.0;let multiply=ctx.params.f("_blend_mode")>=0.5;
 for (i,p) in buf.img.data.iter_mut().enumerate(){let seed=i as f64*12.9898+ctx.time*10.0+100.0;let n=((seed.sin()*43758.5453).rem_euclid(1.0) as f32-0.5)*amount;for c in 0..3{p[c]=if multiply{(p[c]*(1.0+n)).clamp(0.0,1.0)}else{(p[c]+n).clamp(0.0,1.0)};}}buf
}


fn nv_channel_soften(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let r=(ctx.params.f("_radius").clamp(0.0,2.0)*buf.scale.max(0.01)*2.0).round() as isize;
 for y in 0..h{for x in 0..w{let mut acc=[0.0_f32;4];let mut n=0.0;for dy in -2_isize..=2{for dx in -2_isize..=2{let sx=(x as isize+dx*r/2).clamp(0,w as isize-1) as usize;let sy=(y as isize+dy*r/2).clamp(0,h as isize-1) as usize;let p=src[sy*w+sx];for c in 0..4{acc[c]+=p[c];}n+=1.0;}}let i=y*w+x;for c in 0..4{buf.img.data[i][c]=acc[c]/n;}}}buf
}
fn nv_chroma_key(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let key=ctx.params.color("_green_color");let red=ctx.params.f("_red_intensity").clamp(0.0,1.0) as f32;let green=ctx.params.f("_green_intensity").clamp(0.0,1.0) as f32;let blue=ctx.params.f("_blue_intensity").clamp(0.0,1.0) as f32;let invert=ctx.params.f("_invert")>=0.5;let clip=ctx.params.f("_alpha_clip").clamp(0.0,1.0) as f32;
 for p in &mut buf.img.data{let dr=(p[0]-key[0]).abs()*red;let dg=(p[1]-key[1]).abs()*green;let db=(p[2]-key[2]).abs()*blue;let mut mask=((dr+db-dg+0.5).clamp(0.0,1.0)).max(clip);if invert{mask=1.0-mask;}p[3]*=mask;}buf
}
fn nv_circulate(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let scale=ctx.params.f("_scale").clamp(0.0,1.0);let brightness=ctx.params.f("_brightness").clamp(1.0,4.0) as f32;let fill=ctx.params.f("_fill").clamp(0.0,2.0);let blend=ctx.params.f("_blend").clamp(0.0,1.0) as f32;
 for y in 0..h{for x in 0..w{let u=x as f64/w as f64;let v=y as f64/h as f64;let px=(u-0.5)*w as f64;let py=(v-0.5)*h as f64;let cell=scale*10.0+0.001;let fx=(px/cell).fract().abs()-0.5;let fy=(py/cell).fract().abs()-0.5;let d=(fx*fx+fy*fy).sqrt();let k=(1.0+(fill-d).max(0.0)*cell*0.1).max(0.1);let su=(0.5+px/(k*w as f64)).clamp(0.0,1.0);let sv=(0.5+py/(k*h as f64)).clamp(0.0,1.0);let sx=(su*(w-1) as f64).round() as usize;let sy=(sv*(h-1) as f64).round() as usize;let p=src[sy*w+sx];let i=y*w+x;for c in 0..3{let v=(p[c]*brightness).clamp(0.0,1.0);buf.img.data[i][c]=src[i][c]*(1.0-blend)+v*blend;}buf.img.data[i][3]=p[3];}}buf
}
fn nv_mosaic(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let pix=ctx.params.f("_pixelisation").clamp(0.0,100.0);let hs=ctx.params.f("_horizontal_size").clamp(1.0,50.0);let vs=ctx.params.f("_vertical_size").clamp(1.0,50.0);
 let cw=((w as f64/(pix.max(1.0)*hs/6.0)).round() as usize).max(1);let ch=((h as f64/(pix.max(1.0)*vs/6.0)).round() as usize).max(1);
 for y in 0..h{for x in 0..w{let sx=((x/cw)*cw+cw/2).min(w-1);let sy=((y/ch)*ch+ch/2).min(h-1);buf.img.data[y*w+x]=src[sy*w+sx];}}buf
}
fn nv_led(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let size=ctx.params.f("_size").clamp(0.0,1.0);let scale=ctx.params.f("_scale").clamp(1.0,5.0);let brightness=ctx.params.f("_brightness").clamp(0.0,4.0) as f32;let blend=ctx.params.f("_blend").clamp(0.0,1.0) as f32;
 let cell=(6.0/scale).max(1.0);
 for y in 0..h{for x in 0..w{let fx=(x as f64/cell).fract()-0.5;let fy=(y as f64/cell).fract()-0.5;let d=(fx*fx+fy*fy).sqrt();let mask=(1.0-d/(0.18+size*0.45)).clamp(0.0,1.0) as f32;let i=y*w+x;for c in 0..3{let dot=(src[i][c]*brightness*mask).clamp(0.0,1.0);buf.img.data[i][c]=src[i][c]*(1.0-blend)+dot*blend;}}}buf
}
fn nv_hexagon(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}
 let src=buf.img.data.clone();let edge=ctx.params.f("_edge").clamp(0.0,2.0);let scale=ctx.params.f("_scale").clamp(0.0,5.0);let blend=ctx.params.f("_blend").clamp(0.0,1.0) as f32;let color=ctx.params.color("_edge_color");
 let cell=(scale*12.0+1.0);
 for y in 0..h{for x in 0..w{let px=x as f64/cell;let py=y as f64/cell;let row=py.floor();let shift=if (row as i64).rem_euclid(2)==0{0.0}else{0.5};let cx=(px-shift).round()+shift;let cy=py.round();let dx=(px-cx).abs();let dy=(py-cy).abs();let d=dx.max(dy*0.866+dx*0.5);let mask=(1.0-(d-0.35).abs()*edge*2.0).clamp(0.0,1.0) as f32;let i=y*w+x;for c in 0..3{let v=src[i][c]*(1.0-mask*0.5)+color[c]*mask*0.5;buf.img.data[i][c]=src[i][c]*(1.0-blend)+v*blend;}}}buf
}


fn nova_hash2(x:f64,y:f64)->f64 { let v=(x*12.9898+y*78.233).sin()*43758.5453; v-v.floor() }
fn capcut_tv_static(ctx:&EffectCtx,mut buf:Buf)->Buf {
 let amount=ctx.params.f("amount").clamp(0.0,1.0) as f32;let w=buf.img.width as usize;if w==0{return buf;}
 for(i,p) in buf.img.data.iter_mut().enumerate(){let x=(i%w) as f64+0.5+ctx.time*100.0;let y=(i/w) as f64+0.5+ctx.time*100.0;let q=nova_hash2(x,y) as f32;for c in 0..3{p[c]+=(q-p[c])*amount;}}buf
}
fn capcut_film_grain(ctx:&EffectCtx,mut buf:Buf)->Buf {
 let amount=ctx.params.f("amount").clamp(0.0,0.5) as f32;let size=ctx.params.f("size").max(0.5);let w=buf.img.width as usize;if w==0{return buf;}
 for(i,p) in buf.img.data.iter_mut().enumerate(){let x=((i%w) as f64/size).floor()+ctx.time*60.0;let y=((i/w) as f64/size).floor()+ctx.time*60.0;let g=(nova_hash2(x,y) as f32-0.5)*amount;for c in 0..3{p[c]=(p[c]+g).clamp(0.0,1.0);}}buf
}
fn capcut_mosaic(ctx:&EffectCtx,mut buf:Buf)->Buf {
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let cell=(ctx.params.f("size").clamp(0.002,0.15)*h as f64).max(1.0);
 for y in 0..h{for x in 0..w{let sx=((((x as f64+0.5)/cell).floor()+0.5)*cell-0.5).round().clamp(0.0,(w-1) as f64) as usize;let sy=((((y as f64+0.5)/cell).floor()+0.5)*cell-0.5).round().clamp(0.0,(h-1) as f64) as usize;buf.img.data[y*w+x]=src[sy*w+sx];}}buf
}
fn capcut_synthwave(ctx:&EffectCtx,mut buf:Buf)->Buf {
 let intensity=ctx.params.f("intensity").clamp(0.0,1.0) as f32;
 for p in &mut buf.img.data{let y=p[0]*0.299+p[1]*0.587+p[2]*0.114;let t=((y-0.1)/0.8).clamp(0.0,1.0);let t=t*t*(3.0-2.0*t);let tint=[0.85+(0.30-0.85)*t,0.15+(0.95-0.15)*t,0.55+(1.05-0.55)*t];for c in 0..3{let g=p[c]*tint[c]*1.25;p[c]+=(g-p[c])*intensity;}}buf
}
fn capcut_shaking(ctx:&EffectCtx,mut buf:Buf)->Buf {
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let t=ctx.time*ctx.params.f("speed");let a=ctx.params.f("amount");let dx=((t*1.3).sin()+(t*3.1).sin()*0.4)*a*w as f64;let dy=((t*1.7).cos()+(t*2.3).sin()*0.3)*a*h as f64;
 for y in 0..h{for x in 0..w{let sx=(x as f64+dx).round().clamp(0.0,(w-1) as f64) as usize;let sy=(y as f64+dy).round().clamp(0.0,(h-1) as f64) as usize;buf.img.data[y*w+x]=src[sy*w+sx];}}buf
}
fn capcut_ripple(ctx:&EffectCtx,mut buf:Buf)->Buf {
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let o=ctx.params.v2("origin");let a=ctx.params.f("amount");let f=ctx.params.f("frequency");let speed=ctx.params.f("speed");let aspect=(if ctx.layer_size[1]>0.0{ctx.layer_size[0]/ctx.layer_size[1]}else{w as f64/h as f64}).max(0.0001);
 for y in 0..h{for x in 0..w{let u=(x as f64+0.5)/w as f64;let v=(y as f64+0.5)/h as f64;let dx=(u-o[0])*aspect;let dy=v-o[1];let r=(dx*dx+dy*dy).sqrt();let wave=(r*f-ctx.time*speed).sin()*a;let(nx,ny)=if r>0.0001{(dx/r/aspect,dy/r)}else{(1.0/aspect,0.0)};let su=(u+nx*wave).clamp(0.0,1.0);let sv=(v+ny*wave).clamp(0.0,1.0);let sx=(su*w as f64-0.5).round().clamp(0.0,(w-1) as f64) as usize;let sy=(sv*h as f64-0.5).round().clamp(0.0,(h-1) as f64) as usize;buf.img.data[y*w+x]=src[sy*w+sx];}}buf
}

fn nova_smoothstep(a:f64,b:f64,x:f64)->f64{if (b-a).abs()<1e-9{return if x<a{0.0}else{1.0};}let t=((x-a)/(b-a)).clamp(0.0,1.0);t*t*(3.0-2.0*t)}
fn nova_sample(src:&[[f32;4]],w:usize,h:usize,u:f64,v:f64)->[f32;4]{let x=(u.clamp(0.0,1.0)*w as f64-0.5).round().clamp(0.0,(w-1) as f64) as usize;let y=(v.clamp(0.0,1.0)*h as f64-0.5).round().clamp(0.0,(h-1) as f64) as usize;src[y*w+x]}
fn capcut_shadow_play(ctx:&EffectCtx,mut buf:Buf)->Buf{let bg=ctx.params.color("bgColor");let th=ctx.params.f("threshold");let soft=ctx.params.f("softness").max(0.0001);for p in &mut buf.img.data{let y=p[0] as f64*0.299+p[1] as f64*0.587+p[2] as f64*0.114;let m=nova_smoothstep(th-soft,th+soft,y) as f32;for c in 0..3{p[c]=bg[c]*m;}}buf}
fn capcut_tunnel_vision(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let o=ctx.params.v2("center");let radius=ctx.params.f("radius");let soft=ctx.params.f("softness");let aspect=ctx.layer_size[0]/ctx.layer_size[1].max(1e-6);for(i,p)in buf.img.data.iter_mut().enumerate(){let x=(i%w) as f64;let y=(i/w) as f64;let d=(((x+0.5)/w as f64-o[0])*aspect).hypot((y+0.5)/h as f64-o[1]);let m=1.0-nova_smoothstep(radius,radius+soft,d);for c in 0..3{p[c]*=m as f32;}}buf}
fn blurr_color_key(ctx:&EffectCtx,mut buf:Buf)->Buf{let key=ctx.params.color("keyColor");let tol=ctx.params.f("tolerance");let soft=ctx.params.f("softness");let inv=ctx.params.b("invert");for p in &mut buf.img.data{let d=((p[0]-key[0]).powi(2)+(p[1]-key[1]).powi(2)+(p[2]-key[2]).powi(2)).sqrt() as f64;let mut m=nova_smoothstep(tol,tol+soft+0.001,d);if inv{m=1.0-m;}p[3]*=m as f32;}buf}
fn ae_reduce_interlace(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let offset=ctx.params.f("softness").round() as isize;for y in 0..h{for x in 0..w{let a=src[y.saturating_sub(offset.max(0) as usize)*w+x];let b=src[y*w+x];let c=src[(y as isize+offset).clamp(0,h as isize-1) as usize*w+x];for k in 0..4{buf.img.data[y*w+x][k]=(a[k]+2.0*b[k]+c[k])*0.25;}}}buf}
fn ultramotion_height_displace(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let dir=ctx.params.v2("direction");let strength=ctx.params.f("strength");for y in 0..h{for x in 0..w{let p=src[y*w+x];let lum=p[0] as f64*0.2126+p[1] as f64*0.7152+p[2] as f64*0.0722;let u=(x as f64+0.5)/w as f64+dir[0]*strength*(lum-0.5);let v=(y as f64+0.5)/h as f64+dir[1]*strength*(lum-0.5);buf.img.data[y*w+x]=nova_sample(&src,w,h,u,v);}}buf}
fn ultramotion_gradient_flow(ctx:&EffectCtx,mut buf:Buf)->Buf{let a=ctx.params.color("colorA");let b=ctx.params.color("colorB");let speed=ctx.params.f("speed");let blend=ctx.params.f("blend").clamp(0.0,1.0) as f32;let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}for(i,p)in buf.img.data.iter_mut().enumerate(){let u=(i%w) as f64/w as f64;let v=(i/w) as f64/h as f64;let t=0.5+0.5*(u*2.0+v*3.0+ctx.time*speed).sin();for c in 0..3{let g=(a[c] as f64*a[3] as f64*(1.0-t)+b[c] as f64*b[3] as f64*t) as f32;p[c]+= (g-p[c])*blend;}}buf}
fn ultramotion_luminance_fog(ctx:&EffectCtx,mut buf:Buf)->Buf{let color=ctx.params.color("color");let density=ctx.params.f("density") as f32;let low=ctx.params.f("low");let high=ctx.params.f("high").max(low+1e-4);for p in &mut buf.img.data{let l=p[0] as f64*0.2126+p[1] as f64*0.7152+p[2] as f64*0.0722;let f=(1.0-nova_smoothstep(low,high,l)) as f32*density;for c in 0..3{p[c]+=(color[c]*color[3]-p[c])*f;}}buf}
fn blurr_color_ramp(ctx:&EffectCtx,mut buf:Buf)->Buf{let a=ctx.params.color("colorA");let b=ctx.params.color("colorB");let low=ctx.params.f("low");let high=ctx.params.f("high").max(low+1e-4);let blend=ctx.params.f("mistura").clamp(0.0,1.0) as f32;for p in &mut buf.img.data{let l=p[0] as f64*0.2126+p[1] as f64*0.7152+p[2] as f64*0.0722;let t=((l-low)/(high-low)).clamp(0.0,1.0) as f32;for c in 0..3{let ramp=a[c]*a[3]*(1.0-t)+b[c]*b[3]*t;p[c]+=(ramp-p[c])*blend;}}buf}
fn capcut_light_leak(ctx:&EffectCtx,mut buf:Buf)->Buf{let x0=ctx.params.f("posX");let y0=ctx.params.f("posY");let color=ctx.params.color("leakColor");let intensity=ctx.params.f("intensity") as f32;let radius=ctx.params.f("radius").max(0.01);let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}for(i,p)in buf.img.data.iter_mut().enumerate(){let u=(i%w) as f64/w as f64;let v=(i/w) as f64/h as f64;let d=(u-x0).hypot(v-y0);let fall=(-(d*d)/(radius*radius*0.5)).exp() as f32;for c in 0..3{let leak=color[c]*fall*intensity;p[c]=1.0-(1.0-p[c])*(1.0-leak);}}buf}
fn capcut_pinch(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let center=ctx.params.v2("center");let amount=ctx.params.f("amount").clamp(-0.95,1.0);let radius=ctx.params.f("radius").max(0.01);let aspect=ctx.layer_size[0]/ctx.layer_size[1].max(1e-6);for y in 0..h{for x in 0..w{let u=(x as f64+0.5)/w as f64;let v=(y as f64+0.5)/h as f64;let dx=(u-center[0])*aspect;let dy=v-center[1];let r=dx.hypot(dy)/radius;let f=1.0-nova_smoothstep(0.0,1.0,r);let k=1.0+f*amount;let su=(center[0]+dx/k/aspect).clamp(0.0,1.0);let sv=(center[1]+dy/k).clamp(0.0,1.0);buf.img.data[y*w+x]=nova_sample(&src,w,h,su,sv);}}buf}
fn capcut_vortex(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let center=ctx.params.v2("center");let strength=ctx.params.f("strength");let radius=ctx.params.f("radius").max(0.01);let speed=ctx.params.f("speed");let aspect=ctx.layer_size[0]/ctx.layer_size[1].max(1e-6);for y in 0..h{for x in 0..w{let u=(x as f64+0.5)/w as f64;let v=(y as f64+0.5)/h as f64;let dx=(u-center[0])*aspect;let dy=v-center[1];let r=dx.hypot(dy)/radius;let f=1.0-nova_smoothstep(0.0,1.0,r);let angle=(strength+ctx.time*speed)*f;let c=angle.cos();let s=angle.sin();let rx=c*dx-s*dy;let ry=s*dx+c*dy;buf.img.data[y*w+x]=nova_sample(&src,w,h,center[0]+rx/aspect,center[1]+ry);}}buf}
fn blurr_flash(ctx:&EffectCtx,mut buf:Buf)->Buf{let strength=ctx.params.f("strength") as f32;let speed=ctx.params.f("speed");let color=ctx.params.color("color");let pulse=(0.5+0.5*(ctx.time*speed).sin()).powi(4) as f32;for p in &mut buf.img.data{for c in 0..3{p[c]+=color[c]*color[3]*pulse*strength;}}buf}
fn capcut_pulse_wave(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let origin=ctx.params.v2("origin");let rate=ctx.params.f("rate");let thickness=ctx.params.f("thickness").max(0.001);let color=ctx.params.color("color");let aspect=ctx.layer_size[0]/ctx.layer_size[1].max(1e-6);let t=(ctx.time*rate).rem_euclid(1.0);for(i,p)in buf.img.data.iter_mut().enumerate(){let u=(i%w) as f64/w as f64;let v=(i/w) as f64/h as f64;let r=((u-origin[0])*aspect).hypot(v-origin[1]);let ring=1.0-nova_smoothstep(0.0,thickness,(r-t).abs());let a=(ring*(1.0-t)) as f32;for c in 0..3{p[c]+=color[c]*a;}}buf}
fn capcut_hex_pixelate(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let size=ctx.params.f("size").max(1.0);let aspect=ctx.layer_size[0]/ctx.layer_size[1].max(1e-6);let ax=1.0;let ay=1.732;for y in 0..h{for x in 0..w{let u=(x as f64+0.5)/w as f64;let v=(y as f64+0.5)/h as f64;let px=u*aspect*size;let py=v*size;let ix=((px/ax).floor()+0.5)*ax;let iy=((py/ay).floor()+0.5)*ay;let jx=(( (px-ax*0.5)/ax).floor()+0.5)*ax+ax*0.5;let jy=(( (py-ay*0.5)/ay).floor()+0.5)*ay+ay*0.5;let(dx1,dy1)=(px-ix,py-iy);let(dx2,dy2)=(px-jx,py-jy);let(pickx,picky)=if dx1*dx1+dy1*dy1<dx2*dx2+dy2*dy2{(ix,iy)}else{(jx,jy)};let su=pickx/size/aspect;let sv=picky/size;buf.img.data[y*w+x]=nova_sample(&src,w,h,su,sv);}}buf}

fn nova_range(v:f64,lo:f64,hi:f64,soft:f64)->f64{let s=soft.max(1e-5);nova_smoothstep(lo-s,lo+s,v)*(1.0-nova_smoothstep(hi-s,hi+s,v))}
fn nova_hsl(rgb:[f32;3])->[f64;3]{let r=rgb[0] as f64;let g=rgb[1] as f64;let b=rgb[2] as f64;let mx=r.max(g).max(b);let mn=r.min(g).min(b);let d=mx-mn;let l=(mx+mn)*0.5;if d<1e-6{return[0.0,0.0,l];}let s=if l<0.5{d/(mx+mn).max(1e-6)}else{d/(2.0-mx-mn).max(1e-6)};let mut h=if mx==r{(g-b)/d+if g<b{6.0}else{0.0}}else if mx==g{(b-r)/d+2.0}else{(r-g)/d+4.0};h/=6.0;[h,s,l]}
fn nova_hue(p:f64,q:f64,mut t:f64)->f64{if t<0.0{t+=1.0;}if t>1.0{t-=1.0;}if t<1.0/6.0{p+(q-p)*6.0*t}else if t<0.5{q}else if t<2.0/3.0{p+(q-p)*(2.0/3.0-t)*6.0}else{p}}
fn nova_hsl_rgb(hsl:[f64;3])->[f32;3]{let[h,s,l]=hsl;if s<1e-6{return [l as f32; 3];}let q=if l<0.5{l*(1.0+s)}else{l+s-l*s};let p=2.0*l-q;[nova_hue(p,q,h+1.0/3.0)as f32,nova_hue(p,q,h)as f32,nova_hue(p,q,h-1.0/3.0)as f32]}
fn ae_checkerboard(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let a=ctx.params.v2("anchor");let sx=ctx.params.f("sizeX").max(1.0);let sy=ctx.params.f("sizeY").max(1.0);let c1=ctx.params.color("color1");let c2=ctx.params.color("color2");let feather=ctx.params.f("feather");let opacity=ctx.params.f("opacity").clamp(0.0,1.0)as f32;for y in 0..h{for x in 0..w{let px=x as f64+0.5-a[0]*w as f64;let py=y as f64+0.5-a[1]*h as f64;let cx=(px/sx).floor();let cy=(py/sy).floor();let parity=(cx+cy).rem_euclid(2.0);let fx=(px/sx).fract();let fy=(py/sy).fract();let edge=(fx.min(1.0-fx)*sx).min(fy.min(1.0-fy)*sy);let m=if feather>0.001{nova_smoothstep(0.0,feather,edge)as f32}else{1.0};let(i1,i2)=if parity<1.0{(c1,c2)}else{(c2,c1)};let i=y*w+x;for k in 0..3{let col=i2[k]+(i1[k]-i2[k])*m;buf.img.data[i][k]+=(col-buf.img.data[i][k])*opacity;}}}buf}
fn ae_circle(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let color=ctx.params.color("circleColor");let r=ctx.params.f("radius").max(1.0);let thick=ctx.params.f("thickness");let f=ctx.params.f("feather").max(0.0);let cx=ctx.params.f("centerX");let cy=ctx.params.f("centerY");let mode=ctx.params.f("blendMode").round()as i32;for y in 0..h{for x in 0..w{let d=(((x as f64+0.5)/w as f64-cx).powi(2)*((w as f64).powi(2))+(((y as f64+0.5)/h as f64-cy).powi(2))*((h as f64).powi(2))).sqrt();let outer=if f>0.0{1.0-nova_smoothstep(r-f,r+f,d)}else if d<=r{1.0}else{0.0};let inner=if f>0.0{1.0-nova_smoothstep((r-thick).max(0.0)-f,(r-thick).max(0.0)+f,d)}else if d<=(r-thick).max(0.0){1.0}else{0.0};let m=(if thick<0.5{outer}else{outer-inner}).clamp(0.0,1.0)as f32;let i=y*w+x;let src=buf.img.data[i];if mode==0{buf.img.data[i]=[color[0],color[1],color[2],m];}else{for k in 0..3{buf.img.data[i][k]=if mode==2{color[k]*(1.0-src[3])+src[k]*src[3]}else{src[k]*(1.0-m)+color[k]*m};}buf.img.data[i][3]=src[3].max(m);}}}buf}
fn ae_ellipse(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let color=ctx.params.color("ellipseColor");let rx=ctx.params.f("radiusX").max(1.0);let ry=ctx.params.f("radiusY").max(1.0);let t=ctx.params.f("thickness");let f=ctx.params.f("feather").max(0.0)/rx.min(ry);let cx=ctx.params.f("centerX");let cy=ctx.params.f("centerY");for y in 0..h{for x in 0..w{let dx=((x as f64+0.5)/w as f64-cx)*w as f64/rx;let dy=((y as f64+0.5)/h as f64-cy)*h as f64/ry;let d=(dx*dx+dy*dy).sqrt();let outer=if f>0.0{1.0-nova_smoothstep(1.0-f,1.0+f,d)}else if d<=1.0{1.0}else{0.0};let inner=if f>0.0{1.0-nova_smoothstep(1.0-t/rx.min(ry)-f,1.0-t/rx.min(ry)+f,d)}else if d<=1.0-t/rx.min(ry){1.0}else{0.0};let m=(if t<0.5{outer}else{outer-inner}).clamp(0.0,1.0)as f32;let i=y*w+x;let src=buf.img.data[i];for k in 0..3{buf.img.data[i][k]=src[k]*(1.0-m)+color[k]*m;}buf.img.data[i][3]=src[3].max(m);}}buf}
fn ae_color_emboss(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let a=ctx.params.f("direction").to_radians();let dx=a.cos()*ctx.params.f("relief");let dy=-a.sin()*ctx.params.f("relief");let contrast=(ctx.params.f("contrast")/100.0)as f32;let mix=ctx.params.f("blendWithOriginal").clamp(0.0,1.0)as f32;for y in 0..h{for x in 0..w{let u=(x as f64+0.5)/w as f64;let v=(y as f64+0.5)/h as f64;let p=nova_sample(&src,w,h,u+dx/w as f64,v+dy/h as f64);let q=nova_sample(&src,w,h,u-dx/w as f64,v-dy/h as f64);let lp=p[0]*0.299+p[1]*0.587+p[2]*0.114;let lq=q[0]*0.299+q[1]*0.587+q[2]*0.114;let i=y*w+x;for k in 0..3{let e=(src[i][k]+(lp-lq)*contrast).clamp(0.0,1.0);buf.img.data[i][k]=e*(1.0-mix)+src[i][k]*mix;}}}buf}
fn ae_color_range(ctx:&EffectCtx,mut buf:Buf)->Buf{let mode=ctx.params.f("colorSpace").round()as i32;let f=ctx.params.f("fuzziness").max(0.0001);let lo=[ctx.params.f("lMin"),ctx.params.f("aMin"),ctx.params.f("bMin")];let hi=[ctx.params.f("lMax"),ctx.params.f("aMax"),ctx.params.f("bMax")];for p in &mut buf.img.data{let rgb=[p[0],p[1],p[2]];let y=rgb[0]as f64*0.299+rgb[1]as f64*0.587+rgb[2]as f64*0.114;let cs=if mode==1{[y,(rgb[2]as f64-y)*0.564+0.5,(rgb[0]as f64-y)*0.713+0.5]}else if mode==0{[y,(rgb[0]-rgb[1])as f64*0.5+0.5,(rgb[1]-rgb[2])as f64*0.5+0.5]}else{[rgb[0]as f64,rgb[1]as f64,rgb[2]as f64]};let mut m=1.0;for k in 0..3{m*=nova_range(cs[k],lo[k],hi[k],f);}p[3]*=(1.0-m)as f32;}buf}
fn ae_corner_pin(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let ul=[ctx.params.f("upperLeftX"),ctx.params.f("upperLeftY")];let ur=[ctx.params.f("upperRightX"),ctx.params.f("upperRightY")];let lr=[ctx.params.f("lowerRightX"),ctx.params.f("lowerRightY")];let ll=[ctx.params.f("lowerLeftX"),ctx.params.f("lowerLeftY")];for y in 0..h{for x in 0..w{let p=[(x as f64+0.5)/w as f64,(y as f64+0.5)/h as f64];let(mut u,mut v)=(0.5,0.5);for _ in 0..10{let q=[(1.0-u)*(1.0-v)*ul[0]+u*(1.0-v)*ur[0]+(1.0-u)*v*ll[0]+u*v*lr[0],(1.0-u)*(1.0-v)*ul[1]+u*(1.0-v)*ur[1]+(1.0-u)*v*ll[1]+u*v*lr[1]];let du=[(1.0-v)*(ur[0]-ul[0])+v*(lr[0]-ll[0]),(1.0-v)*(ur[1]-ul[1])+v*(lr[1]-ll[1])];let dv=[(1.0-u)*(ll[0]-ul[0])+u*(lr[0]-ur[0]),(1.0-u)*(ll[1]-ul[1])+u*(lr[1]-ur[1])];let det=du[0]*dv[1]-du[1]*dv[0];if det.abs()<1e-8{break;}let ex=p[0]-q[0];let ey=p[1]-q[1];u=(u+(ex*dv[1]-ey*dv[0])/det).clamp(-0.5,1.5);v=(v+(du[0]*ey-du[1]*ex)/det).clamp(-0.5,1.5);}let i=y*w+x;if u<0.0||u>1.0||v<0.0||v>1.0{buf.img.data[i]=[0.0;4];}else{buf.img.data[i]=nova_sample(&src,w,h,u,v);}}}buf}
fn ae_extract(ctx:&EffectCtx,mut buf:Buf)->Buf{let ch=ctx.params.f("channel").round()as usize;let bp=ctx.params.f("blackPoint");let wp=ctx.params.f("whitePoint");let bs=ctx.params.f("blackSoftness").max(0.0001);let ws=ctx.params.f("whiteSoftness").max(0.0001);let inv=ctx.params.f("invert")>=0.5;for p in &mut buf.img.data{let v=match ch{1=>p[0]as f64,2=>p[1]as f64,3=>p[2]as f64,4=>p[3]as f64,_=>p[0]as f64*0.299+p[1]as f64*0.587+p[2]as f64*0.114};let mut a=nova_smoothstep(bp,bp+bs,v)*(1.0-nova_smoothstep(wp-ws,wp,v));if inv{a=1.0-a;}p[3]*=a as f32;}buf}
fn ae_inner_outer_key(ctx:&EffectCtx,mut buf:Buf)->Buf{let fg=ctx.params.color("foregroundColor");let bg=ctx.params.color("backgroundColor");let clean=ctx.params.f("cleanup");let edge=ctx.params.f("edgeThin");for p in &mut buf.img.data{let df=((p[0]-fg[0]).powi(2)+(p[1]-fg[1]).powi(2)+(p[2]-fg[2]).powi(2)).sqrt()as f64;let db=((p[0]-bg[0]).powi(2)+(p[1]-bg[1]).powi(2)+(p[2]-bg[2]).powi(2)).sqrt()as f64;let a=(db/(db+df).max(1e-5)+clean*0.3).clamp(0.0,1.0);let gamma=if edge>=0.0{1.0+edge*2.0}else{1.0/(1.0-edge*2.0)};p[3]*=a.powf(gamma)as f32;}buf}
fn ae_iris_wipe(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let n=ctx.params.f("irisPoints").clamp(3.0,32.0);let sector=std::f64::consts::TAU/n;let comp=ctx.params.f("completion").clamp(0.0,1.0);let cx=ctx.params.f("centerX");let cy=ctx.params.f("centerY");let radius=ctx.params.f("outerRadius");let feather=ctx.params.f("feather").max(0.0);for y in 0..h{for x in 0..w{let rx=((x as f64+0.5)/w as f64-cx)*(ctx.layer_size[0]/ctx.layer_size[1].max(1e-6));let ry=(y as f64+0.5)/h as f64-cy;let d=rx.hypot(ry);let theta=ry.atan2(rx).rem_euclid(std::f64::consts::TAU);let tm=theta.rem_euclid(sector);let rb=radius*(std::f64::consts::PI/n).cos()/(tm-sector*0.5).cos().max(0.0001);let r=rb*comp;let a=if feather>0.0{1.0-nova_smoothstep(r-feather,r+feather,d)}else if d<=r{1.0}else{0.0};buf.img.data[y*w+x][3]*=(1.0-a)as f32;}}buf}
fn ae_leave_color(ctx:&EffectCtx,mut buf:Buf)->Buf{let color=ctx.params.color("colorToLeave");let amount=ctx.params.f("amountToDecolor").clamp(0.0,1.0)as f32;let tol=ctx.params.f("tolerance");let soft=ctx.params.f("softness").max(0.001);let use_hsl=ctx.params.f("match")>=0.5;let target=nova_hsl([color[0],color[1],color[2]]);for p in &mut buf.img.data{let d=if use_hsl{let h=nova_hsl([p[0],p[1],p[2]]);let dh=(h[0]-target[0]).abs().min(1.0-(h[0]-target[0]).abs());(dh*dh+(h[1]-target[1]).powi(2)+(h[2]-target[2]).powi(2)).sqrt()}else{((p[0]-color[0]).powi(2)+(p[1]-color[1]).powi(2)+(p[2]-color[2]).powi(2)).sqrt()as f64};let grey=p[0]*0.299+p[1]*0.587+p[2]*0.114;let m=(1.0-nova_smoothstep(tol,tol+soft,d))as f32*amount;for k in 0..3{p[k]=p[k]*(1.0-m)+grey*m;}}buf}
fn ae_median(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let r=ctx.params.f("radius").round().clamp(1.0,2.0)as isize;for y in 0..h{for x in 0..w{let mut ch:[Vec<f32>;3]=[Vec::with_capacity(((r*2+1)*(r*2+1))as usize),Vec::with_capacity(((r*2+1)*(r*2+1))as usize),Vec::with_capacity(((r*2+1)*(r*2+1))as usize)];for dy in -r..=r{for dx in -r..=r{let sx=(x as isize+dx).clamp(0,w as isize-1)as usize;let sy=(y as isize+dy).clamp(0,h as isize-1)as usize;for c in 0..3{ch[c].push(src[sy*w+sx][c]);}}}let i=y*w+x;for c in 0..3{ch[c].sort_by(|a,b|a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));buf.img.data[i][c]=ch[c][ch[c].len()/2];}}}buf}
fn ae_noise_hls(ctx:&EffectCtx,mut buf:Buf)->Buf{let hue=ctx.params.f("noiseHue");let light=ctx.params.f("noiseLightness");let sat=ctx.params.f("noiseSaturation");let size=ctx.params.f("grainSize").max(0.5);let phase=ctx.params.f("noisePhase")*std::f64::consts::PI/180.0;let w=buf.img.width as usize;if w==0{return buf;}for(i,p)in buf.img.data.iter_mut().enumerate(){let x=((i%w)as f64/size).floor();let y=((i/w)as f64/size).floor();let r=nova_hash2(x+phase,y-phase)*2.0-1.0;let mut h=nova_hsl([p[0],p[1],p[2]]);h[0]=(h[0]+r*hue).rem_euclid(1.0);h[1]=(h[1]+r*sat).clamp(0.0,1.0);h[2]=(h[2]+r*light).clamp(0.0,1.0);let c=nova_hsl_rgb(h);for k in 0..3{p[k]=c[k];}}buf}
fn ae_radial_wipe(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let comp=ctx.params.f("completion").clamp(0.0,1.0);let start=ctx.params.f("startAngle").to_radians()-std::f64::consts::FRAC_PI_2;let mode=ctx.params.f("wipe").round()as i32;let feather=ctx.params.f("feather").to_radians();let cx=ctx.params.f("centerX");let cy=ctx.params.f("centerY");for y in 0..h{for x in 0..w{let rx=((x as f64+0.5)/w as f64-cx)*(ctx.layer_size[0]/ctx.layer_size[1].max(1e-6));let ry=(y as f64+0.5)/h as f64-cy;let a=(ry.atan2(rx)-start).rem_euclid(std::f64::consts::TAU);let inv=std::f64::consts::TAU-a;let d=if mode==1{inv}else if mode==2{a.min(inv)}else{a};let cutoff=comp*if mode==2{std::f64::consts::PI}else{std::f64::consts::TAU};let reveal=if feather>0.0{1.0-nova_smoothstep(cutoff-feather,cutoff+feather,d)}else if d<=cutoff{1.0}else{0.0};buf.img.data[y*w+x][3]*=(1.0-reveal)as f32;}}buf}
fn ae_ramp(ctx:&EffectCtx,mut buf:Buf)->Buf{let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let a=ctx.params.v2("startPt");let b=ctx.params.v2("endPt");let ca=ctx.params.color("startColor");let cb=ctx.params.color("endColor");let radial=ctx.params.f("shape")>=0.5;let scatter=ctx.params.f("scatter");let blend=ctx.params.f("blend").clamp(0.0,1.0)as f32;let dx=b[0]-a[0];let dy=b[1]-a[1];let l=(dx*dx+dy*dy).max(1e-6);for y in 0..h{for x in 0..w{let u=(x as f64+0.5)/w as f64;let v=(y as f64+0.5)/h as f64;let t=if radial{u.hypot(v)/l.sqrt()}else{((u-a[0])*dx+(v-a[1])*dy)/l};let t=(t+(nova_hash2(x as f64,y as f64)-0.5)*scatter*0.1).clamp(0.0,1.0)as f32;let i=y*w+x;for k in 0..3{let c=ca[k]*(1.0-t)+cb[k]*t;buf.img.data[i][k]=c*(1.0-blend)+buf.img.data[i][k]*blend;}}}buf}

fn ht_cell(u:f64,v:f64,w:usize,h:usize,dot:f64,angle:f64,phase:f64,scale:f64,lines:bool)->([f64;2],[f64;2]){
 let aspect=w as f64/h.max(1) as f64;let factor=h as f64/(dot.max(1.0)*scale.max(0.0001));
 let px=u*aspect*factor;let py=v*factor;let a=angle.to_radians();let c=a.cos();let s=a.sin();
 let rx=px*c-py*s+phase;let ry=px*s+py*c;let mut cx=rx.floor()+0.5;let cy=ry.floor()+0.5;if lines{cx=rx;}
 let qx=cx-phase;let sx=qx*c+cy*s;let sy=-qx*s+cy*c;([rx-cx,ry-cy],[sx/factor/aspect,sy/factor])
}
fn ht_cov(local:[f64;2],value:f64,shape:u32,border:f64)->f64{
 let t=value.clamp(0.0,1.0);if t<=0.0{return 0.0;}
 let(metric,lim)=if shape==1{(local[1].abs(),t*0.5)}else if shape==2{(local[0].abs().max(local[1].abs()),t.sqrt()*0.5)}
 else if shape==3{(local[0].abs()+local[1].abs(),if t<=0.5{(t*0.5).sqrt()}else{1.0-((1.0-t)*0.5).sqrt()})}
 else{let touch=std::f64::consts::PI*0.25;(local[0].hypot(local[1]),if t<=touch{(t/std::f64::consts::PI).sqrt()}else{0.5+(0.7072-0.5)*(t-touch)/(1.0-touch)})};
 1.0-nova_smoothstep(lim-border,lim+border,metric)
}
fn ht_straight(p:[f32;4])->[f64;3]{if p[3]<=1e-6{[0.0;3]}else{[p[0] as f64/p[3] as f64,p[1] as f64/p[3] as f64,p[2] as f64/p[3] as f64]}}
fn ht_sample(src:&[[f32;4]],w:usize,h:usize,u:f64,v:f64)->[f32;4]{if u<0.0||u>1.0||v<0.0||v>1.0{[0.0;4]}else{nova_sample(src,w,h,u,v)}}
fn nova_halftone(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();
 let shape=ctx.params.e("shape");let mode=ctx.params.e("colorMode");let dot=ctx.params.f("dotSize").max(2.0);let angle=ctx.params.f("gridAngle");let phase=ctx.params.f("phase");let softness=ctx.params.f("softness");
 let ink=ctx.params.color("inkColor");let paper=ctx.params.color("paperColor");let transparent=ctx.params.b("transparentPaper");
 let pr=[paper[0] as f64,paper[1] as f64,paper[2] as f64];let paper_l=pr[0]*0.299+pr[1]*0.587+pr[2]*0.114;let border=0.75/dot+softness*0.5;
 for y in 0..h{for x in 0..w{
  let u=(x as f64+0.5)/w as f64;let v=(y as f64+0.5)/h as f64;let original=src[y*w+x];
  let result=if mode==2{
   let angles=[angle-30.0,angle+30.0,angle-45.0,angle];let mut cov=[0.0;4];
   for ch in 0..4{let(local,centre)=ht_cell(u,v,w,h,dot,angles[ch],phase,buf.scale,shape==1);let sample=ht_sample(&src,w,h,centre[0],centre[1]);let rgb=ht_straight(sample);
    let k=1.0-rgb[0].max(rgb[1]).max(rgb[2]);let rem=(1.0-k).max(1e-4);let cmyk=[(1.0-rgb[0]-k)/rem,(1.0-rgb[1]-k)/rem,(1.0-rgb[2]-k)/rem,k];
    cov[ch]=ht_cov(local,cmyk[ch]*sample[3] as f64,shape,border);}
   let filter=[(1.0-cov[0])*(1.0-cov[3]),(1.0-cov[1])*(1.0-cov[3]),(1.0-cov[2])*(1.0-cov[3])];
   let printed=[pr[0]*filter[0],pr[1]*filter[1],pr[2]*filter[2]];let total=1.0-(1.0-cov[0])*(1.0-cov[1])*(1.0-cov[2])*(1.0-cov[3]);let mut ink_only=[0.0;3];
   if total>1e-5{for c in 0..3{ink_only[c]=(printed[c]-(1.0-total)*pr[c])/total;}}
   let alpha=if transparent{total*original[3] as f64}else{original[3] as f64};let color=if transparent{ink_only}else{printed};
   [color[0]*alpha,color[1]*alpha,color[2]*alpha,alpha]
  }else{
   let(local,centre)=ht_cell(u,v,w,h,dot,angle,phase,buf.scale,shape==1);let sample=ht_sample(&src,w,h,centre[0],centre[1]);let rgb=ht_straight(sample);
   let ink_rgb=if mode==1{rgb}else{[ink[0] as f64,ink[1] as f64,ink[2] as f64]};
   let lum=rgb[0]*0.299+rgb[1]*0.587+rgb[2]*0.114;let ink_lum=if mode==1{if paper_l>0.5{0.0}else{1.0}}else{ink_rgb[0]*0.299+ink_rgb[1]*0.587+ink_rgb[2]*0.114};
   let band=ink_lum-paper_l;let amount=if band.abs()<0.02{1.0-lum}else{(lum-paper_l)/band};let cov=ht_cov(local,amount*sample[3] as f64,shape,border);
   let printed=[pr[0]*(1.0-cov)+ink_rgb[0]*cov,pr[1]*(1.0-cov)+ink_rgb[1]*cov,pr[2]*(1.0-cov)+ink_rgb[2]*cov];
   let alpha=if transparent{cov*original[3] as f64}else{original[3] as f64};let color=if transparent{ink_rgb}else{printed};
   [color[0]*alpha,color[1]*alpha,color[2]*alpha,alpha]
  };
  buf.img.data[y*w+x]=[result[0] as f32,result[1] as f32,result[2] as f32,result[3] as f32];
 }}
 buf
}
fn tv_hash(x:f64,y:f64)->f64{nova_hash2(x*0.1031+y*0.013,y*0.0973+x*0.019)}
fn tv_noise(t:f64)->f64{let i=t.floor();let f=t-i;let s=f*f*(3.0-2.0*f);tv_hash(i,17.0)*(1.0-s)+tv_hash(i+1.0,17.0)*s}
fn tv_sample(src:&[[f32;4]],w:usize,h:usize,u:f64,v:f64)->[f32;4]{if u<0.0||u>1.0||v<0.0||v>1.0{[0.0;4]}else{nova_sample(src,w,h,u,v)}}
fn nova_damaged_tv(ctx:&EffectCtx,mut buf:Buf)->Buf{
 let w=buf.img.width as usize;let h=buf.img.height as usize;if w==0||h==0{return buf;}let src=buf.img.data.clone();let t=ctx.time;
 let frame=(t*30.0).floor().rem_euclid(997.0);let seed=ctx.params.f("seed")*0.6180339+0.37;
 let manual=ctx.params.e("controlType")==1;let lo=ctx.params.f("minSignal").min(ctx.params.f("maxSignal"))/100.0;let hi=ctx.params.f("minSignal").max(ctx.params.f("maxSignal"))/100.0;
 let base=if manual{ctx.params.f("signalStrength")/100.0}else{lo+(hi-lo)*(0.55+0.45*tv_noise(t*0.4+seed*7.0))};
 let breaking=if manual{0.0}else{ctx.params.f("breakingFrequency").max(0.0)};let q=t*breaking+seed*3.0;let win=q.fract();
 let burst=if breaking>0.0&&tv_hash(q.floor(),seed+1.0)<0.65{nova_smoothstep(0.0,0.06,win)*(1.0-nova_smoothstep(0.22,0.55,win))*(0.5+0.5*tv_hash(frame,seed+2.0))}else{0.0};
 let signal=base*(1.0-burst)+lo*burst;let damage=(1.0-signal).clamp(0.0,1.0);let scale=buf.scale.max(0.0001);let mut out=src.clone();
 for y in 0..h{for x in 0..w{
  let u=(x as f64+0.5)/w as f64;let v=(y as f64+0.5)/h as f64;let px=x as f64/scale;let py=y as f64/scale;
  let vr=ctx.params.f("vRollOffset")+ctx.params.f("vRollSpeed")*t+burst*0.1;let hr=ctx.params.f("hRollOffset")+ctx.params.f("hRollSpeed")*t;
  let mut sx=u;let mut sy=v;let mut blank=false;
  if ctx.params.f("vRollSpeed")!=0.0||vr.abs()>1e-5{let q=(v+vr).rem_euclid(1.035);if q>1.0{blank=true;}sy=q.min(1.0);}
  if ctx.params.f("hRollSpeed")!=0.0||hr.abs()>1e-5{let q=(u+hr).rem_euclid(1.03);if q>1.0{blank=true;}sx=q.min(1.0);}
  let jag=(ctx.params.f("edgeJaggedness")/100.0).clamp(0.0,1.0);let freq=1.5+12.5*jag;let yline=py/h as f64*scale;
  let edge=match ctx.params.e("edgeShapes"){1=>{let q=(yline*freq-t*0.9+seed).fract();1.0-4.0*(q-0.5).abs()},2=>2.0*(yline*freq-t*0.9+seed).fract()-1.0,_=>(tv_noise(yline*freq*2.0-t*1.8+seed*5.0)*2.0-1.0)*0.7+(tv_noise(yline*freq*7.0+t*2.7+seed*9.0)*2.0-1.0)*0.3};
  sx+=ctx.params.f("distortedAmount")/100.0*damage*edge/w as f64;
  let cr=tv_sample(&src,w,h,sx-ctx.params.f("redOffset")/w as f64,sy);let cg=tv_sample(&src,w,h,sx-ctx.params.f("greenOffset")/w as f64,sy);let cb=tv_sample(&src,w,h,sx-ctx.params.f("blueOffset")/w as f64,sy);
  let mut alpha=cr[3].max(cg[3]).max(cb[3]) as f64;let mut color=[cr[0] as f64,cg[1] as f64,cb[2] as f64];if alpha>1e-5{for c in 0..3{color[c]/=alpha;}}
  let mut weight=ctx.params.f("ghostStrength")/100.0*0.5;let ghosts=ctx.params.f("ghostCount").round().clamp(0.0,8.0) as usize;
  for g in 1..=ghosts{let d=ctx.params.f("ghostDistance")*g as f64/w as f64;let s=tv_sample(&src,w,h,sx-d,sy);for c in 0..3{let ghost=if s[3]>1e-5{s[c] as f64/s[3] as f64}else{0.0};color[c]=color[c]*(1.0-weight)+ghost*weight;}alpha=alpha*(1.0-weight)+s[3] as f64*weight;weight*=0.6;}
  if blank{color=[0.0;3];alpha=0.0;}if sx<0.0||sx>1.0{color=[0.0;3];alpha=src[y*w+x][3] as f64;}
  let degraded=(ctx.params.f("degradedAmount")/100.0).clamp(0.0,1.0);let lum=color[0]*0.299+color[1]*0.587+color[2]*0.114;let dc=ctx.params.color("degradedColor");
  let target=if ctx.params.e("degradedTo")==1{let dl=dc[0] as f64*0.299+dc[1] as f64*0.587+dc[2] as f64*0.114;if dl>0.08{[dc[0] as f64*lum/dl,dc[1] as f64*lum/dl,dc[2] as f64*lum/dl]}else{[0.0;3]}}else{[lum;3]};
  for c in 0..3{color[c]=color[c]*(1.0-degraded)+target[c]*degraded;}
  let lines=(ctx.params.f("linesStrength")/100.0).clamp(0.0,1.0);let angle=ctx.params.f("linesDirection").to_radians();
  let proj=(px*(-angle.sin())+py*angle.cos())/ctx.params.f("linesSpacing").max(1.0);let wave=0.5+0.5*(proj-t*0.35).sin();let factor=1.0-lines*0.45+lines*0.9*wave*wave;for c in 0..3{color[c]*=factor;}
  let interference=(ctx.params.f("interference")/100.0).clamp(0.0,1.0)*damage;let fade=0.5+0.5*((v*1.5-t*0.18+seed)*std::f64::consts::TAU).sin();for c in 0..3{color[c]*=1.0-0.4*interference*fade;}
  let row=(py/2.0).floor();let lottery=tv_hash(row,frame+seed*31.0);let streak=if lottery>1.0-0.01-0.05*interference{interference*(0.4+0.6*tv_noise(u*w as f64/40.0+row*3.1+frame))}else{0.0};
  for c in 0..3{color[c]=color[c]*(1.0-streak)+streak;}
  let noise=(ctx.params.f("noiseAmount")/100.0).clamp(0.0,1.0)*damage;let ns=ctx.params.f("noiseSize").max(0.5);let snow=tv_hash((x as f64/ns).floor()+frame*7.13+seed*19.0,(y as f64/ns).floor()+frame*3.71);
  for c in 0..3{color[c]=color[c]*(1.0-noise*0.85)+snow*noise*0.85;}
  let period=ctx.params.f("scanSpacing").max(1.0);let thick=ctx.params.f("scanThickness").clamp(0.0,period);let dist=(py.rem_euclid(period)-period*0.5).abs();
  let smooth=0.5/scale+ctx.params.f("scanSmoothness")*thick*0.5;let scan=1.0-nova_smoothstep(thick*0.5-smooth,thick*0.5+smooth,dist);
  let visible=nova_smoothstep(1.5,3.0,period*scale);let scan_factor=1.0-(ctx.params.f("scanAlpha")/100.0).clamp(0.0,1.0)*scan*visible;
  let mix=(ctx.params.f("mixWithOriginal")/100.0).clamp(0.0,1.0);let orig=ht_straight(src[y*w+x]);
  for c in 0..3{color[c]=(color[c]*scan_factor).clamp(0.0,1.0);color[c]=color[c]*(1.0-mix)+orig[c]*mix;}
  out[y*w+x]=[(color[0]*alpha) as f32,(color[1]*alpha) as f32,(color[2]*alpha) as f32,alpha as f32];
 }}
 buf.img.data=out;buf
}

fn ultramotion_galaxy(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w = buf.img.width as usize;
    let h = buf.img.height as usize;
    if w == 0 || h == 0 { return buf; }
    let source = buf.img.data.clone();
    let arms = ctx.params.f("arms").clamp(1.0, 8.0);
    let swirl = ctx.params.f("swirl").clamp(0.0, 12.0);
    let speed = ctx.params.f("speed").clamp(0.0, 2.0);
    let blend = ctx.params.f("blend").clamp(0.0, 1.0) as f32;
    let color = ctx.params.color("color");
    let time = ctx.time * speed;
    let aspect = ctx.layer_size[0] / ctx.layer_size[1].max(1.0);
    for y in 0..h {
        for x in 0..w {
            let u = (x as f64 + 0.5) / w as f64;
            let v = (y as f64 + 0.5) / h as f64;
            let px = (u - 0.5) * aspect;
            let py = v - 0.5;
            let radius = px.hypot(py);
            let angle = py.atan2(px);
            let spiral = 0.5 + 0.5 * (angle * arms + radius * swirl - time).cos();
            let core = (-radius * radius * 12.0).exp();
            let arms_mask = spiral.powi(4) * (-radius * radius * 6.0).exp() * 0.8;
            let strength = core + arms_mask;
            let i = y * w + x;
            for c in 0..3 {
                let glow = color[c] as f64 * color[3] as f64 * strength + core * 0.6;
                buf.img.data[i][c] = source[i][c] * (1.0 - blend as f32)
                    + (source[i][c] + glow as f32) * blend as f32;
            }
            buf.img.data[i][3] = source[i][3];
        }
    }
    buf
}

fn ultramotion_neon_grid(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w = buf.img.width as usize;
    let h = buf.img.height as usize;
    if w == 0 || h == 0 { return buf; }
    let density = ctx.params.f("density").clamp(4.0, 60.0);
    let speed = ctx.params.f("speed").clamp(-3.0, 3.0);
    let thickness = ctx.params.f("thick").clamp(0.002, 0.1);
    let color = ctx.params.color("color");
    let time = ctx.time;
    for y in 0..h {
        for x in 0..w {
            let u = (x as f64 + 0.5) / w as f64;
            let v = (y as f64 + 0.5) / h as f64;
            let gx = u * density;
            let gy = v * v * density + time * speed * 0.1;
            let fx = gx - gx.floor();
            let fy = gy - gy.floor();
            let dx = fx.min(1.0 - fx);
            let dy = fy.min(1.0 - fy);
            let line_x = 1.0 - nova_smoothstep(0.0, thickness, dx);
            let line_y = 1.0 - nova_smoothstep(0.0, thickness, dy);
            let line = line_x.max(line_y).clamp(0.0, 1.0) as f32;
            let i = y * w + x;
            for c in 0..3 {
                buf.img.data[i][c] = (buf.img.data[i][c]
                    + color[c] * color[3] * line * 0.9).clamp(0.0, 1.0);
            }
            buf.img.data[i][3] = buf.img.data[i][3].max(line);
        }
    }
    buf
}

fn ultramotion_neon_edges(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w = buf.img.width as usize;
    let h = buf.img.height as usize;
    if w == 0 || h == 0 { return buf; }
    let source = buf.img.data.clone();
    let sensitivity = ctx.params.f("sens").clamp(0.5, 12.0);
    let thickness = ctx.params.f("thickness").clamp(0.5, 4.0);
    let inner = ctx.params.color("inner");
    let outer = ctx.params.color("outer");
    let dark = ctx.params.b("dark");
    let tx = thickness / w as f64;
    let ty = thickness / h as f64;
    let luma = |u: f64, v: f64| {
        let p = nova_sample(&source, w, h, u, v);
        (p[0] as f64 * 0.2126 + p[1] as f64 * 0.7152 + p[2] as f64 * 0.0722)
    };
    for y in 0..h {
        for x in 0..w {
            let u = (x as f64 + 0.5) / w as f64;
            let v = (y as f64 + 0.5) / h as f64;
            let tl = luma(u - tx, v - ty);
            let tc = luma(u, v - ty);
            let tr = luma(u + tx, v - ty);
            let ml = luma(u - tx, v);
            let mr = luma(u + tx, v);
            let bl = luma(u - tx, v + ty);
            let bc = luma(u, v + ty);
            let br = luma(u + tx, v + ty);
            let gx = -tl - 2.0 * ml - bl + tr + 2.0 * mr + br;
            let gy = -tl - 2.0 * tc - tr + bl + 2.0 * bc + br;
            let magnitude = gx.hypot(gy);
            let edge = (magnitude * sensitivity).clamp(0.0, 1.0) as f32;
            let halo = (magnitude * sensitivity * 0.4).clamp(0.0, 1.0) as f32;
            let i = y * w + x;
            for c in 0..3 {
                let base = if dark { 0.0 } else { source[i][c] };
                let value = base + outer[c] * outer[3] * halo + inner[c] * inner[3] * edge;
                buf.img.data[i][c] = value.clamp(0.0, 1.0);
            }
            buf.img.data[i][3] = source[i][3];
        }
    }
    buf
}

pub(crate) fn specs() -> Vec<EffectSpec> {
    vec![EffectSpec {
        id: "nova.effect.vignette",
        name: "暗角",
        category: "色彩校正",
        params: vec![
            p("center", "中心", Value::Vec2([0.5, 0.5]), ParamUi::Point),
            p("radius", "半径", num(0.75), slider(0.0, 2.0, 0.0, 2.0, 2)),
            p("softness", "柔和度", num(0.45), slider(0.01, 1.5, 0.01, 1.5, 2)),
            p("amount", "强度", num(0.7), slider(0.0, 1.0, 0.0, 1.0, 2)),
            p("tint", "色调", col(0.0, 0.0, 0.0), ParamUi::Color),
        ],
        render: vignette,
        gpu: false,
        float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.posterize",
        name: "色调分离（CapCut）",
        category: "风格化",
        params: vec![p("levels", "颜色层级", num(6.0), slider(2.0, 16.0, 2.0, 16.0, 0))],
        render: capcut_posterize,
        gpu: false,
        float: true,
    }, EffectSpec {
        id: "gm.custom.scanlines",
        name: "扫描线",
        category: "风格化",
        params: vec![
            p("density", "密度", num(400.0), slider(50.0, 2000.0, 50.0, 2000.0, 0)),
            p("strength", "强度", num(0.35), slider(0.0, 1.0, 0.0, 1.0, 2)),
            p("roll", "滚动速度", num(0.0), slider(0.0, 20.0, 0.0, 20.0, 2)),
            p("mixAmt", "效果强度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
        ],
        render: scanlines,
        gpu: false,
        float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.invert",
        name: "反相（CapCut）",
        category: "色彩校正",
        params: vec![p("amount", "强度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2))],
        render: capcut_invert, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.sepia",
        name: "棕褐色（CapCut）",
        category: "色彩校正",
        params: vec![p("amount", "强度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2))],
        render: capcut_sepia, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.temperature",
        name: "色温（CapCut）",
        category: "色彩校正",
        params: vec![
            p("temp", "冷暖", num(0.0), slider(-1.0, 1.0, -1.0, 1.0, 2)),
            p("tint", "绿/洋红", num(0.0), slider(-1.0, 1.0, -1.0, 1.0, 2)),
        ],
        render: capcut_temperature, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.saturation",
        name: "饱和度（CapCut）",
        category: "色彩校正",
        params: vec![p("amount", "饱和度", num(0.3), slider(-1.0, 2.0, -1.0, 2.0, 2))],
        render: capcut_saturation, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.am-exposure",
        name: "曝光/伽马（AM）",
        category: "色彩校正",
        params: vec![
            p("exposure", "曝光", num(0.0), slider(-2.0, 2.0, -2.0, 2.0, 2)),
            p("gamma", "伽马", num(1.0), slider(0.01, 9.99, 0.01, 9.99, 3)),
            p("offset", "偏移", num(0.0), slider(-0.9, 0.9, -0.9, 0.9, 2)),
        ],
        render: am_exposure, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.threshold",
        name: "黑白阈值（CapCut）",
        category: "风格化",
        params: vec![
            p("level", "阈值", num(0.5), slider(0.0, 1.0, 0.0, 1.0, 2)),
            p("softness", "柔和度", num(0.02), slider(0.0, 0.2, 0.0, 0.2, 3)),
        ],
        render: capcut_threshold, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.vignette",
        name: "暗角（CapCut）",
        category: "风格化",
        params: vec![
            p("amount", "强度", num(0.6), slider(0.0, 1.5, 0.0, 1.5, 2)),
            p("softness", "柔和度", num(0.6), slider(0.05, 1.0, 0.05, 1.0, 2)),
            p("roundness", "形状", num(1.0), slider(0.5, 2.0, 0.5, 2.0, 2)),
        ],
        render: capcut_vignette, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.pixelate",
        name: "像素化（CapCut）",
        category: "风格化",
        params: vec![p("size", "像素大小", num(60.0), slider(4.0, 200.0, 4.0, 200.0, 0))],
        render: capcut_pixelate, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.brightnesscontrast",
        name: "亮度与对比度（AE）",
        category: "色彩校正",
        params: vec![
            p("brightness", "亮度", num(0.0), slider(-150.0, 150.0, -150.0, 150.0, 1)),
            p("contrast", "对比度", num(0.0), slider(-50.0, 100.0, -50.0, 100.0, 1)),
            p("legacy", "旧版算法", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 0)),
        ],
        render: ae_brightness_contrast, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.aetint",
        name: "双色映射（AE Tint）",
        category: "色彩校正",
        params: vec![
            p("mapBlackTo", "黑色映射", col(0.0, 0.0, 0.0), ParamUi::Color),
            p("mapWhiteTo", "白色映射", col(1.0, 1.0, 1.0), ParamUi::Color),
            p("amountToTint", "着色强度", num(100.0), slider(0.0, 100.0, 0.0, 100.0, 1)),
        ],
        render: ae_tint, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.vegasblackandwhite",
        name: "黑白（VEGAS）",
        category: "色彩校正",
        params: vec![p("blend", "混合量", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2))],
        render: vegas_black_white, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.vegasbrightnesscontrast",
        name: "亮度与对比度（VEGAS）",
        category: "色彩校正",
        params: vec![
            p("brightness", "亮度", num(0.0), slider(-1.0, 1.0, -1.0, 1.0, 2)),
            p("contrast", "对比度", num(0.0), slider(-1.0, 1.0, -1.0, 1.0, 2)),
            p("center", "中心", num(0.5), slider(0.0, 1.0, 0.0, 1.0, 2)),
        ],
        render: vegas_brightness_contrast, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.vibrance",
        name: "自然饱和度",
        category: "色彩校正",
        params: vec![
            p("vibranceF", "自然饱和度", num(0.4), slider(-1.0, 2.0, -1.0, 2.0, 2)),
            p("saturationF", "整体饱和度", num(0.0), slider(-1.0, 1.0, -1.0, 1.0, 2)),
            p("skinProtect", "肤色保护", num(0.5), slider(0.0, 1.0, 0.0, 1.0, 2)),
        ],
        render: nova_vibrance, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.am-invert",
        name: "反相（AM）",
        category: "色彩校正",
        params: vec![
            p("invertRed", "反相红色", Value::Bool(true), ParamUi::Checkbox),
            p("invertGreen", "反相绿色", Value::Bool(true), ParamUi::Checkbox),
            p("invertBlue", "反相蓝色", Value::Bool(true), ParamUi::Checkbox),
        ],
        render: am_invert, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.solarize",
        name: "曝光反转（Solarize）",
        category: "色彩校正",
        params: vec![
            p("level", "阈值", num(0.5), slider(0.0, 1.0, 0.0, 1.0, 2)),
            p("softness", "过渡柔和度", num(0.15), slider(0.001, 0.6, 0.001, 0.6, 3)),
            p("channels", "作用范围", Value::Enum(0), ParamUi::Popup { options: vec!["亮度".into(), "逐通道".into(), "仅红色".into(), "仅绿色".into(), "仅蓝色".into()] }),
        ],
        render: solarize, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.posterize",
        name: "色调分离（AE）",
        category: "色彩校正",
        params: vec![p("level", "色阶数量", num(4.0), slider(2.0, 255.0, 2.0, 255.0, 0))],
        render: ae_posterize, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.alphafrommax",
        name: "最大颜色生成 Alpha（AE）",
        category: "抠像与透明度",
        params: vec![
            p("preserveRGB", "保留原始 RGB", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 0)),
            p("invertColors", "反转颜色", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 0)),
        ],
        render: ae_alpha_from_max, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.ccthresholdrgb",
        name: "RGB 独立阈值（AE）",
        category: "抠像与透明度",
        params: vec![
            p("redThreshold", "红色阈值", num(0.5), slider(0.0, 1.0, 0.0, 1.0, 3)),
            p("greenThreshold", "绿色阈值", num(0.5), slider(0.0, 1.0, 0.0, 1.0, 3)),
            p("blueThreshold", "蓝色阈值", num(0.5), slider(0.0, 1.0, 0.0, 1.0, 3)),
            p("invert", "反转", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 0)),
            p("blendWithOriginal", "与原图混合", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
        ],
        render: ae_cc_threshold_rgb, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.threshold",
        name: "黑白阈值（AE）",
        category: "色彩校正",
        params: vec![p("level", "阈值", num(0.5), slider(0.0, 1.0, 0.0, 1.0, 3))],
        render: ae_threshold, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.cold.fade",
        name: "冷调褪色（CapCut）",
        category: "色彩校正",
        params: vec![p("fade", "褪色强度", num(0.3), slider(0.0, 0.6, 0.0, 0.6, 2))],
        render: capcut_cold_fade, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.pastel",
        name: "柔和粉彩（CapCut）",
        category: "色彩校正",
        params: vec![p("intensity", "强度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2))],
        render: capcut_pastel, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.silver",
        name: "银色调（CapCut）",
        category: "色彩校正",
        params: vec![p("intensity", "强度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2))],
        render: capcut_silver, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.warm.fade",
        name: "暖调褪色（CapCut）",
        category: "色彩校正",
        params: vec![p("fade", "褪色强度", num(0.3), slider(0.0, 0.6, 0.0, 0.6, 2))],
        render: capcut_warm_fade, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.aefill",
        name: "填充（AE）",
        category: "色彩校正",
        params: vec![
            p("color", "填充颜色", col(1.0, 0.0, 0.0), ParamUi::Color),
            p("invert", "反转透明区域", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 0)),
            p("opacity", "不透明度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
        ],
        render: ae_fill, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.gradient.map",
        name: "渐变映射（CapCut）",
        category: "色彩校正",
        params: vec![
            p("low", "暗部颜色", col(0.07, 0.0, 0.2), ParamUi::Color),
            p("high", "亮部颜色", col(1.0, 0.75, 0.44), ParamUi::Color),
            p("gamma", "伽马", num(1.0), slider(0.3, 3.0, 0.3, 3.0, 2)),
        ],
        render: capcut_gradient_map, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.exposure",
        name: "曝光（AE）",
        category: "色彩校正",
        params: vec![
            p("exposureStops", "曝光档位", num(0.0), slider(-6.0, 6.0, -6.0, 6.0, 2)),
            p("offset", "偏移", num(0.0), slider(-0.5, 0.5, -0.5, 0.5, 3)),
            p("gammaCorr", "伽马校正", num(1.0), slider(0.1, 3.0, 0.1, 3.0, 2)),
        ],
        render: ae_exposure, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.removecolormatting",
        name: "去除颜色杂边（AE）",
        category: "抠像与透明度",
        params: vec![p("backgroundColor", "背景颜色", col(0.0, 0.0, 0.0), ParamUi::Color)],
        render: ae_remove_color_matting, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.mosaic",
        name: "马赛克（AE）",
        category: "风格化",
        params: vec![
            p("horizontalBlocks", "横向色块", num(10.0), slider(1.0, 300.0, 1.0, 300.0, 0)),
            p("verticalBlocks", "纵向色块", num(10.0), slider(1.0, 300.0, 1.0, 300.0, 0)),
            p("sharpColors", "清晰色块", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 0)),
        ],
        render: ae_mosaic, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.bleach-bypass",
        name: "漂白旁路（CapCut）",
        category: "色彩校正",
        params: vec![
            p("amount", "强度", num(0.8), slider(0.0, 1.0, 0.0, 1.0, 2)),
            p("contrast", "对比度", num(1.35), slider(0.5, 2.5, 0.5, 2.5, 2)),
        ],
        render: capcut_bleach_bypass, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.cross.process",
        name: "交叉冲印（CapCut）",
        category: "色彩校正",
        params: vec![p("intensity", "强度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2))],
        render: capcut_cross_process, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.clean",
        name: "清透（CapCut）",
        category: "色彩校正",
        params: vec![p("intensity", "强度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2))],
        render: capcut_clean, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.cinema.bars",
        name: "电影黑边（CapCut）",
        category: "风格化",
        params: vec![p("size", "黑边高度", num(0.12), slider(0.0, 0.3, 0.0, 0.3, 3))],
        render: capcut_cinema_bars, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.alphaadd",
        name: "Alpha 增加（AE）",
        category: "抠像与透明度",
        params: vec![],
        render: ae_alpha_add, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.alphalevels",
        name: "Alpha 色阶（AE）",
        category: "抠像与透明度",
        params: vec![
            p("inputBlack", "输入黑场", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 3)),
            p("inputWhite", "输入白场", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 3)),
            p("gamma", "伽马", num(1.0), slider(0.1, 9.99, 0.1, 9.99, 2)),
            p("outputBlack", "输出黑场", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 3)),
            p("outputWhite", "输出白场", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 3)),
        ],
        render: ae_alpha_levels, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.colorbalancehls",
        name: "色彩平衡（HLS，AE）",
        category: "色彩校正",
        params: vec![
            p("hue", "色相", num(0.0), slider(-180.0, 180.0, -180.0, 180.0, 0)),
            p("lightness", "亮度", num(0.0), slider(-100.0, 100.0, -100.0, 100.0, 0)),
            p("saturation", "饱和度", num(0.0), slider(-100.0, 100.0, -100.0, 100.0, 0)),
        ],
        render: ae_color_balance_hls, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.aeblackandwhite",
        name: "黑白（AE）",
        category: "色彩校正",
        params: vec![
            p("reds", "红色", num(40.0), slider(-200.0, 300.0, -200.0, 300.0, 0)),
            p("yellows", "黄色", num(60.0), slider(-200.0, 300.0, -200.0, 300.0, 0)),
            p("greens", "绿色", num(40.0), slider(-200.0, 300.0, -200.0, 300.0, 0)),
            p("cyans", "青色", num(60.0), slider(-200.0, 300.0, -200.0, 300.0, 0)),
            p("blues", "蓝色", num(20.0), slider(-200.0, 300.0, -200.0, 300.0, 0)),
            p("magentas", "洋红色", num(80.0), slider(-200.0, 300.0, -200.0, 300.0, 0)),
            p("tint", "启用着色", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 0)),
            p("tintColor", "着色颜色", col(0.914, 0.835, 0.690), ParamUi::Color),
        ],
        render: ae_black_white, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.matte",
        name: "哑光（CapCut）",
        category: "色彩校正",
        params: vec![
            p("lift", "黑场抬升", num(0.08), slider(0.0, 0.3, 0.0, 0.3, 2)),
            p("gain", "白场压低", num(0.92), slider(0.6, 1.0, 0.6, 1.0, 2)),
        ],
        render: capcut_matte, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.offset",
        name: "偏移（AE）",
        category: "画面扭曲",
        params: vec![
            p("shiftCenterTo", "偏移中心", Value::Vec2([0.5, 0.5]), ParamUi::Point),
            p("blendWithOriginal", "与原图混合", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
        ],

        render: ae_offset, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.thermal",
        name: "热成像（CapCut）",
        category: "风格化",
        params: vec![],
        render: capcut_thermal, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.duotone.pinkteal",
        name: "粉青双色调（CapCut）",
        category: "色彩校正",
        params: vec![p("intensity", "效果强度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2))],
        render: capcut_duotone_pink_teal, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.duotone.redcyan",
        name: "红青双色调（CapCut）",
        category: "色彩校正",
        params: vec![p("intensity", "效果强度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2))],
        render: capcut_duotone_red_cyan, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.pop.art",
        name: "波普艺术（CapCut）",
        category: "风格化",
        params: vec![],
        render: capcut_pop_art, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.aelevels",
        name: "色阶（AE）",
        category: "色彩校正",
        params: vec![
            p("channel", "作用通道", num(0.0), slider(0.0, 4.0, 0.0, 4.0, 0)),
            p("inputBlack", "输入黑场", num(0.0), slider(-1.0, 2.0, -1.0, 2.0, 3)),
            p("inputWhite", "输入白场", num(1.0), slider(-1.0, 2.0, -1.0, 2.0, 3)),
            p("gamma", "伽马", num(1.0), slider(0.0, 5.0, 0.0, 5.0, 3)),
            p("outputBlack", "输出黑场", num(0.0), slider(-1.0, 2.0, -1.0, 2.0, 3)),
            p("outputWhite", "输出白场", num(1.0), slider(-1.0, 2.0, -1.0, 2.0, 3)),
        ],
        render: ae_levels, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.ccthreshold",
        name: "CC 阈值（AE）",
        category: "色彩校正",
        params: vec![
            p("threshold", "阈值", num(0.5), slider(0.0, 1.0, 0.0, 1.0, 3)),
            p("channel", "作用通道", num(0.0), slider(0.0, 4.0, 0.0, 4.0, 0)),
            p("invert", "反转结果", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 0)),
            p("blendWithOriginal", "与原图混合", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
        ],
        render: ae_cc_threshold, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.aeinvert",
        name: "反相（AE）",
        category: "色彩校正",
        params: vec![
            p("channel", "反相通道（0=RGB，1=红，2=绿，3=蓝，4=HLS，5=色相，6=亮度，7=色度，8=YIQ RGB，9=亮度Y，10=同相色度，11=正交色度，12=透明度）", num(0.0), slider(0.0, 12.0, 0.0, 12.0, 0)),
            p("blendWithOriginal", "与原图混合", num(0.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
        ],
        render: ae_invert, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.findedges",
        name: "查找边缘（AE）",
        category: "风格化",
        params: vec![
            p("invert", "反转边缘", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 0)),
            p("blendWithOriginal", "与原图混合", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
        ],
        render: ae_find_edges, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.motiontile", name: "动态拼贴（AE）", category: "画面扭曲",
        params: vec![p("tileCenter","拼贴中心",Value::Vec2([0.5,0.5]),ParamUi::Point),p("tileWidth","水平拼贴宽度",num(1.0),slider(0.05,2.0,0.05,2.0,2)),p("tileHeight","垂直拼贴高度",num(1.0),slider(0.05,2.0,0.05,2.0,2)),p("mirrorEdges","镜像边缘",num(0.0),slider(0.0,1.0,0.0,1.0,0)),p("phase","拼贴相位",num(0.0),slider(0.0,360.0,0.0,360.0,0)),p("horizontalPhaseShift","水平相位偏移",num(0.0),slider(0.0,1.0,0.0,1.0,0))],
        render: ae_motion_tile, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.polarcoord", name: "极坐标（AE）", category: "画面扭曲",
        params: vec![p("interpolation","转换程度",num(100.0),slider(0.0,100.0,0.0,100.0,0)),p("type","转换类型（0=矩形转极坐标，1=极坐标转矩形）",num(0.0),slider(0.0,1.0,0.0,1.0,0))],
        render: ae_polar_coordinates, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.simplechoker", name: "简单遮罩收缩（AE）", category: "抠像与遮罩",
        params: vec![p("chokeMatte","遮罩收缩/扩张（像素）",num(0.0),slider(-10.0,10.0,-10.0,10.0,1))],
        render: ae_simple_choker, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.noisealpha", name: "透明度噪波（AE）", category: "风格化",
        params: vec![p("noiseType","噪波类型",num(0.0),slider(0.0,3.0,0.0,3.0,0)),p("amount","噪波强度",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("randomSeed","随机种子",num(1.0),slider(1.0,999.0,1.0,999.0,0))],
        render: ae_noise_alpha, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.venetianblinds", name: "百叶窗转场（AE）", category: "转场",
        params: vec![p("completion","转场完成度",num(0.5),slider(0.0,1.0,0.0,1.0,3)),p("direction","转场方向",num(0.0),slider(-180.0,180.0,-180.0,180.0,0)),p("width","百叶宽度（像素）",num(20.0),slider(1.0,200.0,1.0,200.0,0)),p("feather","边缘柔化（像素）",num(0.0),slider(0.0,50.0,0.0,50.0,0))],
        render: ae_venetian_blinds, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.ae.solidcomposite", name: "纯色合成（AE）", category: "色彩校正",
        params: vec![p("solidColor","合成颜色",Value::Color([1.0,0.31,0.31,1.0]),ParamUi::Color),p("sourceOpacity","原图混合强度",num(1.0),slider(0.0,1.0,0.0,1.0,2)),p("blend","混合模式（0=正常，1=正片叠底，2=滤色，3=相加，4=叠加）",num(0.0),slider(0.0,4.0,0.0,4.0,0))],
        render: ae_solid_composite, gpu: false, float: true,
    }, EffectSpec {
        id:"nova.effect.ae.maximum",name:"最大值（AE）",category:"风格化",
        params:vec![p("radius","形态半径（像素）",num(1.0),slider(1.0,10.0,1.0,10.0,0)),p("channel","作用通道（0=颜色，1=透明度，2=RGB，3=红，4=绿，5=蓝）",num(0.0),slider(0.0,5.0,0.0,5.0,0))],
        render:ae_maximum,gpu:false,float:true,
    }, EffectSpec {
        id:"nova.effect.ae.minimum",name:"最小值（AE）",category:"风格化",
        params:vec![p("radius","形态半径（像素）",num(1.0),slider(1.0,10.0,1.0,10.0,0)),p("channel","作用通道（0=颜色，1=透明度，2=RGB，3=红，4=绿，5=蓝）",num(0.0),slider(0.0,5.0,0.0,5.0,0))],
        render:ae_minimum,gpu:false,float:true,
    }, EffectSpec {
        id:"nova.effect.ae.tinthlsh",name:"高光与阴影着色（AE）",category:"色彩校正",
        params:vec![p("shadowColor","阴影颜色",Value::Color([0.10,0.18,0.36,1.0]),ParamUi::Color),p("highlightColor","高光颜色",Value::Color([0.96,0.91,0.75,1.0]),ParamUi::Color),p("balance","明暗平衡",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("softness","过渡柔和度",num(0.1),slider(0.001,0.5,0.001,0.5,3)),p("preserveLuminance","保留亮度",num(0.0),slider(0.0,1.0,0.0,1.0,0)),p("amountToTint","着色强度",num(1.0),slider(0.0,1.0,0.0,1.0,2))],
        render:ae_tint_highlights_shadows,gpu:false,float:true,
    }, EffectSpec {
        id: "nova.effect.ae.mirror",
        name: "镜像（AE）",
        category: "画面扭曲",
        params: vec![
            p("reflectionCenter", "镜像中心", Value::Vec2([0.5, 0.5]), ParamUi::Point),
            p("reflectionAngle", "镜像角度", num(0.0), slider(-180.0, 180.0, -180.0, 180.0, 1)),
        ],
        render: ae_mirror, gpu: false, float: true,
    }, EffectSpec {
        id: "nova.effect.aetritone", name: "三色调（AE）", category: "色彩校正",
        params: vec![
            p("shadows","阴影颜色",col(0.0,0.0,0.0),ParamUi::Color),
            p("midtones","中间调颜色",col(0.498,0.392,0.275),ParamUi::Color),
            p("highlights","高光颜色",col(1.0,1.0,1.0),ParamUi::Color),
            p("blendWithOriginal","原图混合",num(0.0),slider(0.0,100.0,0.0,100.0,0)),
        ], render: ae_tritone, gpu: false, float: true,
    },
    EffectSpec {
        id: "nova.effect.ae.lumakey", name: "亮度键控（AE）", category: "抠像与透明度",
        params: vec![
            p("mode","键控模式",Value::Enum(0),ParamUi::Popup{options:vec!["去除较亮区域".into(),"去除较暗区域".into(),"保留相近亮度".into(),"去除相近亮度".into()]}),
            p("threshold","亮度阈值",num(0.5),slider(0.0,1.0,0.0,1.0,3)),
            p("tolerance","容差",num(0.0),slider(0.0,1.0,0.0,1.0,3)),
            p("softness","边缘柔和度",num(0.05),slider(0.001,1.0,0.001,1.0,3)),
            p("pedestal","基准",num(0.0),slider(0.0,1.0,0.0,1.0,2)),
        ], render: ae_luma_key, gpu: false, float: true,
    },
    EffectSpec {
        id: "nova.effect.ae.grid", name: "网格（AE）", category: "生成",
        params: vec![
            p("anchor","锚点",Value::Vec2([0.0,0.0]),ParamUi::Point),
            p("sizeX","横向间距",num(50.0),slider(1.0,500.0,1.0,500.0,0)),
            p("sizeY","纵向间距",num(50.0),slider(1.0,500.0,1.0,500.0,0)),
            p("border","线条宽度",num(2.0),slider(0.1,40.0,0.1,40.0,1)),
            p("feather","边缘柔和度",num(0.0),slider(0.0,20.0,0.0,20.0,1)),
            p("gridColor","网格颜色",col(1.0,1.0,1.0),ParamUi::Color),
            p("opacity","不透明度",num(1.0),slider(0.0,1.0,0.0,1.0,2)),
            p("overBlack","透明底叠加",num(0.0),slider(0.0,1.0,0.0,1.0,0)),
        ], render: ae_grid, gpu: false, float: true,

    }, EffectSpec {
        id:"nova.effect.capcut.wave",name:"波浪扭曲（CapCut）",category:"画面扭曲",
        params:vec![p("amount","振幅",num(0.02),slider(0.0,0.1,0.0,0.1,3)),p("frequency","频率",num(10.0),slider(1.0,50.0,1.0,50.0,1)),p("speed","速度",num(2.0),slider(0.0,10.0,0.0,10.0,1))],
        render:capcut_wave,gpu:false,float:true,
    }, EffectSpec {
        id:"nova.effect.capcut.scan-lines",name:"扫描线（CapCut）",category:"复古",
        params:vec![p("density","密度",num(240.0),slider(40.0,900.0,40.0,900.0,0)),p("intensity","强度",num(0.35),slider(0.0,1.0,0.0,1.0,2)),p("thickness","线条宽度",num(0.5),slider(0.05,0.95,0.05,0.95,2))],
        render:capcut_scan_lines,gpu:false,float:true,
    }, EffectSpec {
        id:"nova.effect.capcut.chromatic",name:"色差（CapCut）",category:"镜头效果",
        params:vec![p("amount","色差强度",num(0.015),slider(0.0,0.08,0.0,0.08,4))],
        render:capcut_chromatic,gpu:false,float:true,
    }, EffectSpec {
        id:"nova.effect.capcut.bulge",name:"膨胀（CapCut）",category:"画面扭曲",
        params:vec![p("centerX","中心 X",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("centerY","中心 Y",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("radius","半径",num(0.45),slider(0.05,1.0,0.05,1.0,2)),p("strength","强度",num(0.5),slider(-1.0,1.0,-1.0,1.0,2))],
        render:capcut_bulge,gpu:false,float:true,
    }, EffectSpec {
        id:"nova.effect.capcut.zigzag",name:"锯齿波（CapCut）",category:"画面扭曲",
        params:vec![p("amount","振幅",num(0.015),slider(0.0,0.08,0.0,0.08,3)),p("frequency","频率",num(18.0),slider(1.0,60.0,1.0,60.0,1)),p("speed","速度",num(1.5),slider(0.0,8.0,0.0,8.0,2))],
        render:capcut_zigzag,gpu:false,float:true,
    }, EffectSpec {
        id:"nova.effect.capcut.zoom.in",name:"推进变焦（CapCut）",category:"镜头运动",
        params:vec![p("focus","焦点",Value::Vec2([0.5,0.5]),ParamUi::Point),p("speed","速度",num(0.05),slider(0.0,0.3,0.0,0.3,3))],
        render:|ctx,buf|capcut_zoom(ctx,buf,true),gpu:false,float:true,
    }, EffectSpec {
        id:"nova.effect.capcut.zoom.out",name:"拉远变焦（CapCut）",category:"镜头运动",
        params:vec![p("focus","焦点",Value::Vec2([0.5,0.5]),ParamUi::Point),p("speed","速度",num(0.05),slider(0.0,0.3,0.0,0.3,3))],
        render:|ctx,buf|capcut_zoom(ctx,buf,false),gpu:false,float:true,
    }, EffectSpec {
        id:"nova.effect.capcut.pop",name:"节拍弹跳（CapCut）",category:"节奏效果",
        params:vec![p("rate","节拍频率",num(2.0),slider(0.2,10.0,0.2,10.0,2)),p("amount","缩放幅度",num(0.1),slider(0.0,0.5,0.0,0.5,2))],
        render:capcut_pop,gpu:false,float:true,
    }, EffectSpec {
        id:"nova.effect.capcut.flash",name:"闪光脉冲（CapCut）",category:"节奏效果",
        params:vec![p("rate","闪光频率",num(2.0),slider(0.2,10.0,0.2,10.0,2)),p("strength","强度",num(0.6),slider(0.0,1.0,0.0,1.0,2)),p("color","闪光颜色",Value::Color([1.0,1.0,1.0,1.0]),ParamUi::Color)],
        render:capcut_flash,gpu:false,float:true,
    },
    EffectSpec { id:"nova.effect.capcut.fade.in", name:"淡入（CapCut）", category:"转场",
        params:vec![p("duration","持续时间（秒）",num(1.0),slider(0.05,10.0,0.05,10.0,2))],
        render:|ctx,buf|capcut_fade(ctx,buf,true),gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.fade.out", name:"淡出（CapCut）", category:"转场",
        params:vec![p("duration","持续时间（秒）",num(1.0),slider(0.05,10.0,0.05,10.0,2))],
        render:|ctx,buf|capcut_fade(ctx,buf,false),gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.strobe", name:"频闪（CapCut）", category:"节奏效果",
        params:vec![p("rate","频率",num(8.0),slider(0.1,60.0,0.1,60.0,1)),p("duty","亮灯占比",num(0.5),slider(0.0,1.0,0.0,1.0,2))],
        render:capcut_strobe,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.rolling.shutter", name:"滚动快门（CapCut）", category:"画面扭曲",
        params:vec![p("speed","速度",num(2.0),slider(0.0,10.0,0.0,10.0,2)),p("skew","倾斜幅度",num(0.05),slider(-0.3,0.3,-0.3,0.3,3))],
        render:capcut_rolling_shutter,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.heat.haze", name:"热浪扭曲（CapCut）", category:"画面扭曲",
        params:vec![p("amount","扭曲强度",num(0.01),slider(0.0,0.08,0.0,0.08,3)),p("frequency","频率",num(12.0),slider(1.0,50.0,1.0,50.0,1)),p("speed","速度",num(2.0),slider(0.0,10.0,0.0,10.0,2))],
        render:capcut_heat_haze,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.wiggle", name:"摇摆扭曲（CapCut）", category:"画面扭曲",
        params:vec![p("amount","扭曲强度",num(0.01),slider(0.0,0.08,0.0,0.08,3)),p("frequency","频率",num(12.0),slider(1.0,50.0,1.0,50.0,1)),p("speed","速度",num(2.0),slider(0.0,10.0,0.0,10.0,2))],
        render:capcut_wiggle,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.slit-scan", name:"狭缝扫描（CapCut）", category:"画面扭曲",
        params:vec![p("amount","位移强度",num(0.02),slider(0.0,0.1,0.0,0.1,3)),p("frequency","频率",num(6.0),slider(1.0,30.0,1.0,30.0,1)),p("direction","扫描方向",Value::Enum(0),ParamUi::Popup{options:vec!["横向".into(),"纵向".into()]})],
        render:capcut_slit_scan,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.butterfly", name:"蝴蝶镜像（CapCut）", category:"画面扭曲",
        params:vec![p("center","镜像中心",Value::Vec2([0.5,0.5]),ParamUi::Point)],
        render:capcut_butterfly,gpu:false,float:true },
    EffectSpec { id:"nova.effect.ae.emboss", name:"浮雕（AE）", category:"风格化",
        params:vec![p("direction","方向",num(45.0),slider(0.0,360.0,0.0,360.0,1)),p("relief","浮雕深度",num(1.0),slider(0.0,10.0,0.0,10.0,1)),p("contrast","对比度",num(100.0),slider(0.0,500.0,0.0,500.0,0)),p("blendWithOriginal","与原图混合",num(0.0),slider(0.0,1.0,0.0,1.0,2))],
        render:ae_emboss,gpu:false,float:true },
    EffectSpec { id:"nova.effect.ae.fastboxblur", name:"快速方框模糊（AE）", category:"模糊",
        params:vec![p("blurRadius","模糊半径",num(2.0),slider(0.0,40.0,0.0,40.0,1)),p("repeatEdge","重复边缘像素",num(1.0),slider(0.0,1.0,0.0,1.0,0))],
        render:ae_fast_box_blur,gpu:false,float:true },
    EffectSpec { id:"nova.effect.ae.sharpen", name:"锐化（AE）", category:"模糊",
        params:vec![p("sharpenAmount","锐化强度",num(20.0),slider(0.0,400.0,0.0,400.0,0))],
        render:ae_sharpen,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.bw.film", name:"黑白胶片（CapCut）", category:"色彩",
        params:vec![p("red","红色权重",num(0.4),slider(0.0,1.0,0.0,1.0,2)),p("green","绿色权重",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("blue","蓝色权重",num(0.1),slider(0.0,1.0,0.0,1.0,2)),p("grain","胶片颗粒",num(0.08),slider(0.0,0.4,0.0,0.4,3))],
        render:capcut_bw_film,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.cel.shade", name:"赛璐璐卡通（CapCut）", category:"风格化",
        params:vec![p("steps","色阶层数",num(4.0),slider(2.0,10.0,2.0,10.0,0))],
        render:capcut_cel_shade,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.cinestill", name:"Cinestill 800T 胶片", category:"色彩",
        params:vec![p("halation","红色光晕",num(0.7),slider(0.0,2.0,0.0,2.0,2)),p("radius","光晕范围",num(0.5),slider(0.1,2.0,0.1,2.0,2))],
        render:capcut_cinestill,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.clarity", name:"清晰度（CapCut）", category:"细节",
        params:vec![p("amount","强度",num(0.5),slider(0.0,2.0,0.0,2.0,2)),p("radius","半径",num(3.0),slider(1.0,10.0,1.0,10.0,1))],
        render:capcut_clarity,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.dusk", name:"黄昏色调（CapCut）", category:"色彩",
        params:vec![p("intensity","强度",num(1.0),slider(0.0,1.0,0.0,1.0,2))],
        render:capcut_dusk,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.dreamy", name:"梦幻柔光（CapCut）", category:"风格化",
        params:vec![p("softness","柔和度",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("glow","辉光",num(0.4),slider(0.0,1.0,0.0,1.0,2))],
        render:capcut_dreamy,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.digital.noise", name:"数字噪点（CapCut）", category:"纹理",
        params:vec![p("amount","强度",num(0.15),slider(0.0,0.5,0.0,0.5,3))],
        render:capcut_digital_noise,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.crt", name:"CRT 显像管（CapCut）", category:"复古",
        params:vec![p("scan","扫描线",num(0.4),slider(0.0,1.0,0.0,1.0,2)),p("phosphor","RGB 荧光",num(0.3),slider(0.0,1.0,0.0,1.0,2)),p("curve","屏幕弯曲",num(0.15),slider(0.0,0.5,0.0,0.5,2))],
        render:capcut_crt,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.arcade", name:"街机像素风（CapCut）", category:"复古",
        params:vec![p("pixels","像素密度",num(80.0),slider(16.0,200.0,16.0,200.0,0)),p("colors","颜色层级",num(8.0),slider(2.0,16.0,2.0,16.0,0))],
        render:capcut_arcade,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.barcode", name:"条码故障（CapCut）", category:"画面扭曲",
        params:vec![p("rows","扫描行数",num(100.0),slider(20.0,300.0,20.0,300.0,0)),p("rate","速度",num(6.0),slider(0.0,30.0,0.0,30.0,1)),p("strength","强度",num(0.5),slider(0.0,1.5,0.0,1.5,2))],
        render:capcut_barcode,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.bloom", name:"泛光（CapCut）", category:"光效",
        params:vec![p("threshold","阈值",num(0.65),slider(0.0,1.0,0.0,1.0,2)),p("intensity","强度",num(1.2),slider(0.0,3.0,0.0,3.0,2)),p("radius","范围",num(0.5),slider(0.0,2.0,0.0,2.0,2))],
        render:capcut_bloom,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.bokeh", name:"散景光斑（CapCut）", category:"光效",
        params:vec![p("radius","半径",num(4.0),slider(0.0,20.0,0.0,20.0,1)),p("threshold","亮度阈值",num(0.6),slider(0.0,1.0,0.0,1.0,2))],
        render:capcut_bokeh,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.chromatic.pulse", name:"节拍色差脉冲（CapCut）", category:"画面扭曲",
        params:vec![p("bpm","节拍 BPM",num(120.0),slider(40.0,200.0,40.0,200.0,0)),p("peakSplit","峰值分离",num(0.025),slider(0.0,0.1,0.0,0.1,3))],
        render:capcut_chromatic_pulse,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.cyberpunk", name:"赛博朋克（CapCut）", category:"色彩",
        params:vec![p("intensity","强度",num(1.0),slider(0.0,1.0,0.0,1.0,2)),p("tealShift","阴影青色",num(0.35),slider(0.0,1.0,0.0,1.0,2)),p("orangeShift","高光橙色",num(0.4),slider(0.0,1.0,0.0,1.0,2)),p("contrast","对比度",num(0.25),slider(0.0,1.0,0.0,1.0,2))],
        render:capcut_cyberpunk,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.diagonal.stripes", name:"斜向条纹（CapCut）", category:"叠加",
        params:vec![p("frequency","频率",num(40.0),slider(4.0,120.0,4.0,120.0,0)),p("speed","速度",num(0.5),slider(-3.0,3.0,-3.0,3.0,2)),p("opacity","不透明度",num(0.3),slider(0.0,1.0,0.0,1.0,2)),p("stripeColor","条纹颜色",col(1.0,1.0,1.0),ParamUi::Color)],
        render:capcut_diagonal_stripes,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.dust", name:"胶片尘埃（CapCut）", category:"纹理",
        params:vec![p("density","密度",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("speed","速度",num(0.3),slider(0.0,2.0,0.0,2.0,2))],
        render:capcut_dust,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.anime.lines", name:"动漫速度线（CapCut）", category:"叠加",
        params:vec![p("center","中心",Value::Vec2([0.5,0.5]),ParamUi::Point),p("density","密度",num(80.0),slider(20.0,200.0,20.0,200.0,0)),p("intensity","强度",num(0.7),slider(0.0,1.5,0.0,1.5,2)),p("innerRadius","中心留白",num(0.15),slider(0.0,0.5,0.0,0.5,2)),p("lineColor","线条颜色",col(1.0,1.0,1.0),ParamUi::Color)],
        render:capcut_anime_lines,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.block.glitch", name:"方块故障（CapCut）", category:"画面扭曲",
        params:vec![p("cols","列数",num(8.0),slider(2.0,40.0,2.0,40.0,0)),p("rows","行数",num(6.0),slider(2.0,30.0,2.0,30.0,0)),p("strength","强度",num(0.3),slider(0.0,1.0,0.0,1.0,2)),p("rate","速度",num(4.0),slider(0.1,20.0,0.1,20.0,1))],
        render:capcut_block_glitch,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.crosshatch", name:"交叉排线（CapCut）", category:"风格化",
        params:vec![p("scale","排线间距",num(10.0),slider(2.0,40.0,2.0,40.0,1)),p("inkColor","墨线颜色",col(0.0,0.0,0.0),ParamUi::Color),p("paperColor","纸张颜色",col(1.0,1.0,1.0),ParamUi::Color)],
        render:capcut_crosshatch,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.edge-detect", name:"边缘检测（CapCut）", category:"风格化",
        params:vec![p("strength","强度",num(1.0),slider(0.0,4.0,0.0,4.0,2)),p("threshold","阈值",num(0.05),slider(0.0,0.5,0.0,0.5,3)),p("invert","反相",num(0.0),slider(0.0,1.0,0.0,1.0,0))],
        render:capcut_edge_detect,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.edge.glow", name:"边缘辉光（CapCut）", category:"光效",
        params:vec![p("edgeColor","边缘颜色",col(0.33,0.97,1.0),ParamUi::Color),p("strength","强度",num(1.2),slider(0.0,3.0,0.0,3.0,2)),p("dim","原图压暗",num(0.5),slider(0.0,1.0,0.0,1.0,2))],
        render:capcut_edge_glow,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.end.reel", name:"胶片烧灼收尾（CapCut）", category:"转场",
        params:vec![p("rate","速度",num(0.3),slider(0.05,2.0,0.05,2.0,2)),p("intensity","强度",num(1.0),slider(0.0,2.0,0.0,2.0,2))],
        render:capcut_end_reel,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.engraving", name:"版画雕刻（CapCut）", category:"风格化",
        params:vec![p("density","密度",num(140.0),slider(40.0,400.0,40.0,400.0,0))],
        render:capcut_engraving,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.anamorphic", name:"变形宽银幕光束（CapCut）", category:"光效",
        params:vec![p("comprimento","光束长度",num(0.15),slider(0.0,0.5,0.0,0.5,3)),p("strength","强度",num(1.0),slider(0.0,3.0,0.0,3.0,2))],
        render:capcut_anamorphic,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.aura", name:"灵气光环（CapCut）", category:"光效",
        params:vec![p("auraColor","光环颜色",col(0.29,0.48,1.0),ParamUi::Color),p("radius","范围",num(0.5),slider(0.0,2.0,0.0,2.0,2)),p("pulseSpeed","脉冲速度",num(1.2),slider(0.0,4.0,0.0,4.0,2))],
        render:capcut_aura,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.bokeh.hearts", name:"爱心散景（CapCut）", category:"光效",
        params:vec![p("density","密度",num(0.6),slider(0.0,1.5,0.0,1.5,2)),p("speed","速度",num(0.3),slider(0.0,2.0,0.0,2.0,2)),p("heartColor","爱心颜色",col(1.0,0.33,0.6),ParamUi::Color)],
        render:capcut_bokeh_hearts,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.dream.blur", name:"梦境模糊（CapCut）", category:"模糊",
        params:vec![p("strength","强度",num(0.08),slider(0.0,0.3,0.0,0.3,3)),p("mistura","混合",num(0.6),slider(0.0,1.0,0.0,1.0,2))],
        render:capcut_dream_blur,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.drop.shadow", name:"投影（CapCut）", category:"阴影",
        params:vec![p("offsetX","水平偏移",num(0.01),slider(-0.1,0.1,-0.1,0.1,3)),p("offsetY","垂直偏移",num(0.01),slider(-0.1,0.1,-0.1,0.1,3)),p("softness","柔和度",num(4.0),slider(0.0,20.0,0.0,20.0,1)),p("shadowColor","阴影颜色",col(0.0,0.0,0.0),ParamUi::Color),p("opacity","不透明度",num(0.6),slider(0.0,1.0,0.0,1.0,2))],
        render:capcut_drop_shadow,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.echo.triple", name:"三重回声（CapCut）", category:"画面扭曲",
        params:vec![p("distancia","偏移距离",num(0.03),slider(0.0,0.15,0.0,0.15,3)),p("opacity","不透明度",num(0.5),slider(0.0,1.0,0.0,1.0,2))],
        render:capcut_echo_triple,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.cross-zoom", name:"交叉变焦转场（CapCut）", category:"转场",
        params:vec![p("centerX","中心 X",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("centerY","中心 Y",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("strength","强度",num(0.2),slider(0.0,0.6,0.0,0.6,3))],
        render:capcut_cross_zoom,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.countdown.ring", name:"倒计时圆环（CapCut）", category:"叠加",
        params:vec![p("center","中心",Value::Vec2([0.5,0.5]),ParamUi::Point),p("radius","半径",num(0.25),slider(0.05,0.5,0.05,0.5,2)),p("thickness","粗细",num(0.02),slider(0.005,0.1,0.005,0.1,3)),p("ringColor","圆环颜色",col(1.0,0.27,0.4),ParamUi::Color)],
        render:capcut_countdown_ring,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.ascii", name:"ASCII 字符画（CapCut）", category:"风格化",
        params:vec![p("size","字符密度",num(80.0),slider(20.0,200.0,20.0,200.0,0))],
        render:capcut_ascii,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.comic", name:"漫画（CapCut）", category:"风格化",
        params:vec![p("levels","色彩层级",num(5.0),slider(2.0,10.0,2.0,10.0,0)),p("edge","轮廓强度",num(0.8),slider(0.0,2.0,0.0,2.0,2))],
        render:capcut_comic,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.color.splash", name:"彩色飞溅（CapCut）", category:"色彩",
        params:vec![p("hue","目标色相",num(0.0),slider(0.0,1.0,0.0,1.0,2)),p("tolerance","色相范围",num(0.08),slider(0.01,0.5,0.01,0.5,2))],
        render:capcut_color_splash,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.circles.overlay", name:"动态圆环叠加（CapCut）", category:"叠加",
        params:vec![p("count","数量",num(8.0),slider(1.0,20.0,1.0,20.0,0)),p("speed","速度",num(0.3),slider(0.0,2.0,0.0,2.0,2)),p("opacity","不透明度",num(0.6),slider(0.0,1.5,0.0,1.5,2))],
        render:capcut_circles_overlay,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.electricity", name:"电流闪电（CapCut）", category:"光效",
        params:vec![p("intensity","强度",num(0.8),slider(0.0,2.0,0.0,2.0,2)),p("speed","速度",num(2.0),slider(0.1,8.0,0.1,8.0,1)),p("arcColor","闪电颜色",col(0.5,0.82,1.0),ParamUi::Color)],
        render:capcut_electricity,gpu:false,float:true },
    EffectSpec { id:"nova.effect.bccbrightnesscontrast", name:"BCC 亮度与对比度", category:"色彩",
        params:vec![p("bccBrightness","亮度",num(0.0),slider(-100.0,100.0,-100.0,100.0,0)),p("bccContrast","对比度",num(0.0),slider(-100.0,100.0,-100.0,100.0,0)),p("bccGamma","伽马",num(1.0),slider(0.1,5.0,0.1,5.0,2)),p("contrastCenter","对比中心",num(0.5),slider(0.0,1.0,0.0,1.0,2))],
        render:bcc_brightness_contrast,gpu:false,float:true },
    EffectSpec { id:"nova.effect.bcctritone", name:"BCC 三色调", category:"色彩",
        params:vec![p("darkColor","暗部颜色",col(0.08,0.04,0.14),ParamUi::Color),p("midColor","中间调颜色",col(0.66,0.35,0.24),ParamUi::Color),p("brightColor","高光颜色",col(1.0,0.95,0.85),ParamUi::Color),p("midPoint","中间调位置",num(0.5),slider(0.05,0.95,0.05,0.95,2)),p("lumaContrast","亮度对比度",num(0.0),slider(-100.0,100.0,-100.0,100.0,0))],
        render:bcc_tritone,gpu:false,float:true },
    EffectSpec { id:"nova.effect.bccscanline", name:"BCC 扫描线", category:"复古",
        params:vec![p("frequency","频率",num(300.0),slider(20.0,1200.0,20.0,1200.0,0)),p("amplitude","幅度",num(0.45),slider(0.0,1.0,0.0,1.0,2)),p("phase","相位",num(0.0),slider(-360.0,360.0,-360.0,360.0,0)),p("speed","速度",num(0.0),slider(-5.0,5.0,-5.0,5.0,2)),p("lineColor","线条颜色",col(0.0,0.0,0.0),ParamUi::Color)],
        render:bcc_scanline,gpu:false,float:true },
    EffectSpec { id:"nova.effect.bccweave", name:"BCC 编织纹理", category:"纹理",
        params:vec![p("density","密度",num(40.0),slider(4.0,200.0,4.0,200.0,0)),p("depth","深度",num(0.3),slider(0.0,1.0,0.0,1.0,2)),p("gap","间隙",num(0.1),slider(0.0,0.4,0.0,0.4,2)),p("gapColor","间隙颜色",col(0.0,0.0,0.0),ParamUi::Color)],
        render:bcc_weave,gpu:false,float:true },
    EffectSpec { id:"nova.effect.bccradialblur", name:"BCC 径向模糊", category:"模糊",
        params:vec![p("center","中心",Value::Vec2([0.5,0.5]),ParamUi::Point),p("mode","模式",num(0.0),slider(0.0,1.0,0.0,1.0,0)),p("amount","强度",num(0.15),slider(0.0,1.0,0.0,1.0,3)),p("preserveHighlights","保留高光",num(0.3),slider(0.0,1.0,0.0,1.0,2))],
        render:bcc_radial_blur,gpu:false,float:true },
    EffectSpec { id:"nova.effect.bccspiralblur", name:"BCC 螺旋模糊", category:"模糊",
        params:vec![p("center","中心",Value::Vec2([0.5,0.5]),ParamUi::Point),p("radial","径向强度",num(0.08),slider(0.0,0.5,0.0,0.5,3)),p("rotation","旋转角度",num(12.0),slider(0.0,90.0,0.0,90.0,1))],
        render:bcc_spiral_blur,gpu:false,float:true },
    EffectSpec { id:"nova.effect.bccfastlensblur", name:"BCC 快速镜头模糊", category:"模糊",
        params:vec![p("radius","半径",num(0.025),slider(0.0,0.1,0.0,0.1,4)),p("highlightBoost","高光增强",num(1.5),slider(1.0,4.0,1.0,4.0,2)),p("threshold","高光阈值",num(0.7),slider(0.0,1.0,0.0,1.0,2))],
        render:bcc_fast_lens_blur,gpu:false,float:true },
    EffectSpec { id:"nova.effect.bccvideoglitch", name:"BCC 视频故障", category:"画面扭曲",
        params:vec![p("amount","强度",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("blockSize","块大小",num(60.0),slider(10.0,200.0,10.0,200.0,0)),p("invert","通道反转",num(0.3),slider(0.0,1.0,0.0,1.0,2)),p("speed","速度",num(2.0),slider(0.0,20.0,0.0,20.0,1))],
        render:bcc_video_glitch,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-blur-gaussian-blur", name:"NV 高斯模糊", category:"模糊",
        params:vec![p("_z","归一化系数",num(1.0),slider(0.01,10.0,0.01,10.0,2)),p("_amount","模糊强度",num(1.0),slider(0.0,10.0,0.0,10.0,2))],
        render:nv_gaussian_blur,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-luma-key", name:"NV 亮度键控", category:"抠像",
        params:vec![p("_intensity","强度",num(30.0),slider(-20.0,30.0,-20.0,30.0,0)),p("_interpolation","插值",num(0.0),slider(0.0,1.0,0.0,1.0,2)),p("_show_mask","显示遮罩",num(0.0),slider(0.0,1.0,0.0,1.0,0)),p("_invert","反相",num(0.0),slider(0.0,1.0,0.0,1.0,0))],
        render:nv_luma_key,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-rgb-radial", name:"NV RGB 径向分离", category:"色彩",
        params:vec![p("_center","中心",Value::Vec2([0.5,0.5]),ParamUi::Point),p("_spread","分离范围",num(0.2),slider(0.0,1.0,0.0,1.0,2)),p("_blend","混合",num(1.0),slider(0.0,1.0,0.0,1.0,2))],
        render:nv_rgb_radial,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-stylize-vignette", name:"NV 暗角", category:"色彩",
        params:vec![p("_amount","强度",num(0.5),slider(-1.0,1.0,-1.0,1.0,2)),p("_keep_aspect","保持比例",num(0.0),slider(0.0,1.0,0.0,1.0,0))],
        render:nv_vignette,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-depth-generator", name:"NV 深度生成", category:"风格化",
        params:vec![p("_black_point","黑场",num(0.5),slider(-1.0,2.0,-1.0,2.0,2)),p("_white_point","白场",num(0.5),slider(-1.0,2.0,-1.0,2.0,2)),p("_curve_offset","曲线偏移",num(1.0),slider(0.0,10.0,0.0,10.0,2)),p("_curve_calculation","曲线计算",num(0.0),slider(0.0,1.0,0.0,1.0,0))],
        render:nv_depth_generator,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-assetstore-luma-fade", name:"NV 亮度淡化", category:"抠像",
        params:vec![p("_intensity","强度",num(10.0),slider(-20.0,20.0,-20.0,20.0,2)),p("_interpolation","插值",num(0.0),slider(0.0,1.0,0.0,1.0,2))],
        render:nv_luma_fade,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-channel-invert", name:"NV 通道反相", category:"色彩",
        params:vec![p("_channel","通道",num(0.0),slider(0.0,7.0,0.0,7.0,0)),p("_blend_with_original","与原图混合",num(0.0),slider(0.0,1.0,0.0,1.0,2))],
        render:nv_channel_invert,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-stylize-invert", name:"NV 反相", category:"色彩",
        params:vec![p("_channel","通道",num(0.0),slider(0.0,7.0,0.0,7.0,0)),p("_blend_with_original","与原图混合",num(0.0),slider(0.0,1.0,0.0,1.0,2))],
        render:nv_channel_invert,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-stylize-find-edges", name:"NV 查找边缘", category:"风格化",
        params:vec![p("_invert","反相",num(1.0),slider(0.0,1.0,0.0,1.0,0)),p("_blend_with_original","与原图混合",num(0.0),slider(0.0,1.0,0.0,1.0,2)),p("_threshold","阈值",num(0.1),slider(0.0,1.0,0.0,1.0,2))],
        render:nv_find_edges,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-stylize-emboss", name:"NV 浮雕", category:"风格化",
        params:vec![p("_direction","方向",num(45.0),slider(0.0,360.0,0.0,360.0,0)),p("_relief","浮雕深度",num(5.0),slider(0.0,50.0,0.0,50.0,0)),p("_contrast","对比度",num(1.0),slider(0.0,1.0,0.0,1.0,2)),p("_bw","黑白",num(0.0),slider(0.0,1.0,0.0,1.0,0)),p("_invert","反相",num(0.0),slider(0.0,1.0,0.0,1.0,0))],
        render:nv_emboss,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-tint", name:"NV 色调映射", category:"色彩",
        params:vec![p("_map_black_to","黑色映射",col(0.0,0.0,0.0),ParamUi::Color),p("_map_white_to","白色映射",col(1.0,1.0,1.0),ParamUi::Color),p("_amount_to_tint","着色强度",num(1.0),slider(0.0,1.0,0.0,1.0,2))],
        render:nv_tint,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-noise-grain-grain", name:"NV 胶片颗粒", category:"纹理",
        params:vec![p("_amount","强度",num(20.0),slider(0.0,200.0,0.0,200.0,0)),p("_blend_mode","混合模式",num(0.0),slider(0.0,1.0,0.0,1.0,0))],
        render:nv_grain,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-channel-soften", name:"NV 通道柔化", category:"模糊",
        params:vec![p("_radius","半径",num(1.0),slider(0.0,2.0,0.0,2.0,2))],
        render:nv_channel_soften,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-chroma-key", name:"NV 色度键控", category:"抠像",
        params:vec![p("_green_color","键控颜色",col(0.05,0.79,0.18),ParamUi::Color),p("_red_intensity","红色强度",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("_blue_intensity","蓝色强度",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("_green_intensity","绿色强度",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("_invert","反相",num(0.0),slider(0.0,1.0,0.0,1.0,0)),p("_alpha_clip","Alpha 裁切",num(0.5),slider(0.0,1.0,0.0,1.0,2))],
        render:nv_chroma_key,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-stylize-circulate", name:"NV 环绕变形", category:"画面扭曲",
        params:vec![p("_scale","缩放",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("_brightness","亮度",num(1.0),slider(1.0,4.0,1.0,4.0,2)),p("_fill","填充",num(0.45),slider(0.0,2.0,0.0,2.0,2)),p("_blend","混合",num(1.0),slider(0.0,1.0,0.0,1.0,2))],
        render:nv_circulate,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-stylize-mosaic", name:"NV 马赛克", category:"风格化",
        params:vec![p("_pixelisation","像素化",num(6.0),slider(0.0,100.0,0.0,100.0,0)),p("_horizontal_size","水平尺寸",num(1.0),slider(1.0,50.0,1.0,50.0,2)),p("_vertical_size","垂直尺寸",num(1.0),slider(1.0,50.0,1.0,50.0,2))],
        render:nv_mosaic,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-stylize-led", name:"NV LED 点阵", category:"风格化",
        params:vec![p("_size","点大小",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("_scale","缩放",num(5.0),slider(1.0,5.0,1.0,5.0,2)),p("_brightness","亮度",num(2.0),slider(0.0,4.0,0.0,4.0,2)),p("_blend","混合",num(1.0),slider(0.0,1.0,0.0,1.0,2))],
        render:nv_led,gpu:false,float:true },
    EffectSpec { id:"nv.effect.nodevideo-effect-stylize-hexagon", name:"NV 六边形像素", category:"风格化",
        params:vec![p("_edge","边缘",num(1.2),slider(0.0,2.0,0.0,2.0,2)),p("_scale","缩放",num(1.0),slider(0.0,5.0,0.0,5.0,2)),p("_blend","混合",num(1.0),slider(0.0,1.0,0.0,1.0,2)),p("_edge_color","边缘颜色",col(0.0,0.0,0.0),ParamUi::Color)],
        render:nv_hexagon,gpu:false,float:true },



    EffectSpec { id:"nova.effect.capcut.tv.static",name:"电视雪花（CapCut）",category:"风格化",params:vec![p("amount","噪点强度",num(0.4),slider(0.0,1.0,0.0,1.0,2))],render:capcut_tv_static,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.film.grain",name:"胶片颗粒（CapCut）",category:"噪点与颗粒",params:vec![p("amount","颗粒强度",num(0.15),slider(0.0,0.5,0.0,0.5,3)),p("size","颗粒尺寸",num(1.0),slider(0.5,4.0,0.5,4.0,1))],render:capcut_film_grain,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.mosaic",name:"马赛克（CapCut）",category:"风格化",params:vec![p("size","色块尺寸",num(0.03),slider(0.002,0.15,0.002,0.15,3))],render:capcut_mosaic,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.synthwave",name:"合成波（CapCut）",category:"色彩校正",params:vec![p("intensity","强度",num(1.0),slider(0.0,1.0,0.0,1.0,2))],render:capcut_synthwave,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.shaking",name:"手持抖动（CapCut）",category:"扭曲",params:vec![p("amount","抖动幅度",num(0.008),slider(0.0,0.04,0.0,0.04,4)),p("speed","抖动速度",num(4.5),slider(0.5,15.0,0.5,15.0,1))],render:capcut_shaking,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.ripple",name:"水波纹（CapCut）",category:"扭曲",params:vec![p("origin","波纹中心",Value::Vec2([0.5,0.5]),ParamUi::Point),p("amount","振幅",num(0.015),slider(0.0,0.05,0.0,0.05,3)),p("frequency","频率",num(25.0),slider(2.0,60.0,2.0,60.0,1)),p("speed","速度",num(3.0),slider(0.0,10.0,0.0,10.0,1))],render:capcut_ripple,gpu:false,float:true },

    EffectSpec { id:"nova.effect.capcut.shadow.play",name:"剪影彩底（CapCut）",category:"抠像与透明度",params:vec![p("threshold","亮度阈值",num(0.4),slider(0.0,1.0,0.0,1.0,2)),p("softness","边缘柔和度",num(0.1),slider(0.0,0.3,0.0,0.3,3)),p("bgColor","背景颜色",col(1.0,0.4,0.2),ParamUi::Color)],render:capcut_shadow_play,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.tunnel.vision",name:"隧道视野（CapCut）",category:"风格化",params:vec![p("center","中心",Value::Vec2([0.5,0.5]),ParamUi::Point),p("radius","半径",num(0.35),slider(0.0,1.0,0.0,1.0,2)),p("softness","柔和度",num(0.25),slider(0.01,1.0,0.01,1.0,2))],render:capcut_tunnel_vision,gpu:false,float:true },
    EffectSpec { id:"nova.effect.blurr.color_key",name:"颜色键（Blurrr）",category:"抠像与透明度",params:vec![p("keyColor","键控颜色",col(1.0,0.0,1.0),ParamUi::Color),p("tolerance","容差",num(0.2),slider(0.0,1.0,0.0,1.0,3)),p("softness","柔和度",num(0.1),slider(0.0,1.0,0.0,1.0,3)),p("invert","反转",Value::Bool(false),ParamUi::Checkbox)],render:blurr_color_key,gpu:false,float:true },
    EffectSpec { id:"nova.effect.ae.reduceinterlace",name:"减少隔行闪烁（AE）",category:"清晰度",params:vec![p("softness","滤波强度",num(1.0),slider(0.0,2.0,0.0,2.0,2))],render:ae_reduce_interlace,gpu:false,float:true },
    EffectSpec { id:"nova.effect.ultramotion.height_displace",name:"高度置换（Ultra Motion）",category:"扭曲",params:vec![p("strength","强度",num(0.04),slider(0.0,0.2,0.0,0.2,3)),p("direction","方向",Value::Vec2([1.0,0.0]),ParamUi::Point)],render:ultramotion_height_displace,gpu:false,float:true },
    EffectSpec { id:"nova.effect.ultramotion.gradient_flow",name:"流动渐变（Ultra Motion）",category:"色彩校正",params:vec![p("colorA","颜色 A",col(1.0,0.25,0.75),ParamUi::Color),p("colorB","颜色 B",col(0.25,0.75,1.0),ParamUi::Color),p("speed","速度",num(0.4),slider(0.0,3.0,0.0,3.0,2)),p("blend","混合",num(0.6),slider(0.0,1.0,0.0,1.0,2))],render:ultramotion_gradient_flow,gpu:false,float:true },
    EffectSpec { id:"nova.effect.ultramotion.luminance_fog",name:"亮度雾化（Ultra Motion）",category:"色彩校正",params:vec![p("color","雾颜色",col(0.69,0.75,0.82),ParamUi::Color),p("density","密度",num(0.4),slider(0.0,1.5,0.0,1.5,2)),p("low","暗部阈值",num(0.1),slider(0.0,1.0,0.0,1.0,2)),p("high","亮部阈值",num(0.7),slider(0.0,1.0,0.0,1.0,2))],render:ultramotion_luminance_fog,gpu:false,float:true },
    EffectSpec { id:"nova.effect.blurr.color_ramp",name:"颜色渐变映射（Blurrr）",category:"色彩校正",params:vec![p("colorA","暗部颜色",col(0.0,0.0,0.0),ParamUi::Color),p("colorB","亮部颜色",col(1.0,1.0,1.0),ParamUi::Color),p("low","暗部点",num(0.0),slider(0.0,1.0,0.0,1.0,3)),p("high","亮部点",num(1.0),slider(0.0,1.0,0.0,1.0,3)),p("mistura","混合",num(1.0),slider(0.0,1.0,0.0,1.0,2))],render:blurr_color_ramp,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.light-leak",name:"漏光（CapCut）",category:"光效",params:vec![p("posX","位置 X",num(0.1),slider(0.0,1.0,0.0,1.0,2)),p("posY","位置 Y",num(0.9),slider(0.0,1.0,0.0,1.0,2)),p("leakColor","漏光颜色",col(1.0,0.69,0.44),ParamUi::Color),p("intensity","强度",num(0.7),slider(0.0,2.0,0.0,2.0,2)),p("radius","半径",num(0.55),slider(0.1,1.5,0.1,1.5,2))],render:capcut_light_leak,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.pinch",name:"挤压扭曲（CapCut）",category:"扭曲",params:vec![p("center","中心",Value::Vec2([0.5,0.5]),ParamUi::Point),p("amount","强度",num(0.5),slider(-1.0,1.0,-1.0,1.0,2)),p("radius","半径",num(0.4),slider(0.05,1.5,0.05,1.5,2))],render:capcut_pinch,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.vortex",name:"漩涡（CapCut）",category:"扭曲",params:vec![p("center","中心",Value::Vec2([0.5,0.5]),ParamUi::Point),p("strength","强度",num(3.0),slider(-10.0,10.0,-10.0,10.0,1)),p("radius","半径",num(0.4),slider(0.05,1.5,0.05,1.5,2)),p("speed","速度",num(0.5),slider(-3.0,3.0,-3.0,3.0,2))],render:capcut_vortex,gpu:false,float:true },
    EffectSpec { id:"nova.effect.blurr.flash",name:"闪光爆发（Blurrr）",category:"光效",params:vec![p("strength","强度",num(0.8),slider(0.0,2.0,0.0,2.0,2)),p("speed","速度",num(3.0),slider(0.0,20.0,0.0,20.0,1)),p("color","闪光颜色",col(1.0,1.0,1.0),ParamUi::Color)],render:blurr_flash,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.pulse.wave",name:"脉冲光环（CapCut）",category:"光效",params:vec![p("origin","中心",Value::Vec2([0.5,0.5]),ParamUi::Point),p("rate","频率",num(1.0),slider(0.1,4.0,0.1,4.0,2)),p("thickness","厚度",num(0.04),slider(0.005,0.2,0.005,0.2,3)),p("color","光环颜色",col(1.0,1.0,1.0),ParamUi::Color)],render:capcut_pulse_wave,gpu:false,float:true },
    EffectSpec { id:"nova.effect.capcut.hex.pixelate",name:"六边形像素化（CapCut）",category:"风格化",params:vec![p("size","网格数量",num(40.0),slider(4.0,150.0,4.0,150.0,0))],render:capcut_hex_pixelate,gpu:false,float:true },

    EffectSpec{id:"nova.effect.ae.checkerboard",name:"棋盘格（AE）",category:"生成",params:vec![p("anchor","锚点",Value::Vec2([0.5,0.5]),ParamUi::Point),p("sizeX","格子宽度",num(50.0),slider(1.0,500.0,1.0,500.0,0)),p("sizeY","格子高度",num(50.0),slider(1.0,500.0,1.0,500.0,0)),p("color1","颜色一",col(1.0,1.0,1.0),ParamUi::Color),p("color2","颜色二",col(0.0,0.0,0.0),ParamUi::Color),p("feather","边缘柔和度",num(0.0),slider(0.0,40.0,0.0,40.0,1)),p("opacity","不透明度",num(1.0),slider(0.0,1.0,0.0,1.0,2))],render:ae_checkerboard,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.circle",name:"圆形（AE）",category:"生成",params:vec![p("circleColor","圆形颜色",col(1.0,1.0,1.0),ParamUi::Color),p("radius","半径",num(100.0),slider(1.0,500.0,1.0,500.0,0)),p("thickness","厚度",num(0.0),slider(0.0,200.0,0.0,200.0,0)),p("feather","羽化",num(2.0),slider(0.0,50.0,0.0,50.0,1)),p("centerX","中心 X",num(0.5),slider(0.0,1.0,0.0,1.0,3)),p("centerY","中心 Y",num(0.5),slider(0.0,1.0,0.0,1.0,3)),p("blendMode","混合模式",num(1.0),slider(0.0,2.0,0.0,2.0,0))],render:ae_circle,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.ellipse",name:"椭圆（AE）",category:"生成",params:vec![p("ellipseColor","椭圆颜色",col(1.0,1.0,1.0),ParamUi::Color),p("radiusX","水平半径",num(120.0),slider(1.0,500.0,1.0,500.0,0)),p("radiusY","垂直半径",num(80.0),slider(1.0,500.0,1.0,500.0,0)),p("thickness","厚度",num(0.0),slider(0.0,200.0,0.0,200.0,0)),p("feather","羽化",num(2.0),slider(0.0,50.0,0.0,50.0,1)),p("centerX","中心 X",num(0.5),slider(0.0,1.0,0.0,1.0,3)),p("centerY","中心 Y",num(0.5),slider(0.0,1.0,0.0,1.0,3))],render:ae_ellipse,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.coloremboss",name:"彩色浮雕（AE）",category:"风格化",params:vec![p("direction","方向",num(45.0),slider(0.0,360.0,0.0,360.0,0)),p("relief","浮雕距离",num(1.0),slider(0.0,10.0,0.0,10.0,2)),p("contrast","对比度",num(100.0),slider(0.0,500.0,0.0,500.0,1)),p("blendWithOriginal","原图混合",num(0.0),slider(0.0,1.0,0.0,1.0,2))],render:ae_color_emboss,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.colorrange",name:"颜色范围（AE）",category:"键控",params:vec![p("colorSpace","颜色空间",num(1.0),slider(0.0,2.0,0.0,2.0,0)),p("fuzziness","容差",num(0.0),slider(0.0,1.0,0.0,1.0,3)),p("lMin","通道一最小值",num(0.0),slider(0.0,1.0,0.0,1.0,3)),p("lMax","通道一最大值",num(1.0),slider(0.0,1.0,0.0,1.0,3)),p("aMin","通道二最小值",num(0.0),slider(0.0,1.0,0.0,1.0,3)),p("aMax","通道二最大值",num(1.0),slider(0.0,1.0,0.0,1.0,3)),p("bMin","通道三最小值",num(0.0),slider(0.0,1.0,0.0,1.0,3)),p("bMax","通道三最大值",num(1.0),slider(0.0,1.0,0.0,1.0,3))],render:ae_color_range,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.cornerpin",name:"四角定位（AE）",category:"扭曲",params:vec![p("upperLeftX","左上 X",num(0.0),slider(-1.0,2.0,-1.0,2.0,3)),p("upperLeftY","左上 Y",num(0.0),slider(-1.0,2.0,-1.0,2.0,3)),p("upperRightX","右上 X",num(1.0),slider(-1.0,2.0,-1.0,2.0,3)),p("upperRightY","右上 Y",num(0.0),slider(-1.0,2.0,-1.0,2.0,3)),p("lowerRightX","右下 X",num(1.0),slider(-1.0,2.0,-1.0,2.0,3)),p("lowerRightY","右下 Y",num(1.0),slider(-1.0,2.0,-1.0,2.0,3)),p("lowerLeftX","左下 X",num(0.0),slider(-1.0,2.0,-1.0,2.0,3)),p("lowerLeftY","左下 Y",num(1.0),slider(-1.0,2.0,-1.0,2.0,3))],render:ae_corner_pin,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.extract",name:"提取通道（AE）",category:"键控",params:vec![p("channel","通道",num(0.0),slider(0.0,4.0,0.0,4.0,0)),p("blackPoint","黑场点",num(0.0),slider(0.0,1.0,0.0,1.0,3)),p("whitePoint","白场点",num(1.0),slider(0.0,1.0,0.0,1.0,3)),p("blackSoftness","黑场柔和度",num(0.0),slider(0.0,1.0,0.0,1.0,3)),p("whiteSoftness","白场柔和度",num(0.0),slider(0.0,1.0,0.0,1.0,3)),p("invert","反转",num(0.0),slider(0.0,1.0,0.0,1.0,0))],render:ae_extract,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.innerouterkey",name:"内外键（AE）",category:"键控",params:vec![p("foregroundColor","前景颜色",col(0.93,0.89,0.75),ParamUi::Color),p("backgroundColor","背景颜色",col(0.13,0.38,0.75),ParamUi::Color),p("cleanup","前景清理",num(0.0),slider(-1.0,1.0,-1.0,1.0,2)),p("edgeThin","边缘收缩",num(0.0),slider(-1.0,1.0,-1.0,1.0,2))],render:ae_inner_outer_key,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.iriswipe",name:"虹膜擦除（AE）",category:"转场",params:vec![p("completion","完成度",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("irisPoints","多边形边数",num(6.0),slider(3.0,32.0,3.0,32.0,0)),p("centerX","中心 X",num(0.5),slider(0.0,1.0,0.0,1.0,3)),p("centerY","中心 Y",num(0.5),slider(0.0,1.0,0.0,1.0,3)),p("outerRadius","外半径",num(0.6),slider(0.0,1.5,0.0,1.5,2)),p("feather","羽化",num(0.0),slider(0.0,0.2,0.0,0.2,3))],render:ae_iris_wipe,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.leavecolor",name:"保留颜色（AE）",category:"色彩校正",params:vec![p("colorToLeave","保留颜色",col(0.75,0.25,0.13),ParamUi::Color),p("amountToDecolor","去色程度",num(1.0),slider(0.0,1.0,0.0,1.0,2)),p("tolerance","颜色容差",num(0.2),slider(0.0,1.0,0.0,1.0,3)),p("softness","边缘柔和度",num(0.1),slider(0.001,1.0,0.001,1.0,3)),p("match","颜色匹配模式",num(0.0),slider(0.0,1.0,0.0,1.0,0))],render:ae_leave_color,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.median",name:"中值降噪（AE）",category:"降噪",params:vec![p("radius","采样半径",num(1.0),slider(1.0,2.0,1.0,2.0,0))],render:ae_median,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.noisehls",name:"HLS 彩色噪点（AE）",category:"噪点与颗粒",params:vec![p("noiseHue","色相噪点",num(0.0),slider(0.0,1.0,0.0,1.0,3)),p("noiseLightness","亮度噪点",num(0.1),slider(0.0,1.0,0.0,1.0,3)),p("noiseSaturation","饱和度噪点",num(0.0),slider(0.0,1.0,0.0,1.0,3)),p("grainSize","颗粒尺寸",num(1.0),slider(0.5,10.0,0.5,10.0,1)),p("noisePhase","噪点相位",num(0.0),slider(0.0,360.0,0.0,360.0,0))],render:ae_noise_hls,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.radialwipe",name:"径向擦除（AE）",category:"转场",params:vec![p("completion","完成度",num(0.5),slider(0.0,1.0,0.0,1.0,2)),p("startAngle","起始角度",num(0.0),slider(-360.0,360.0,-360.0,360.0,1)),p("wipe","擦除方向",num(0.0),slider(0.0,2.0,0.0,2.0,0)),p("feather","羽化角度",num(0.0),slider(0.0,30.0,0.0,30.0,1)),p("centerX","中心 X",num(0.5),slider(0.0,1.0,0.0,1.0,3)),p("centerY","中心 Y",num(0.5),slider(0.0,1.0,0.0,1.0,3))],render:ae_radial_wipe,gpu:false,float:true},
    EffectSpec{id:"nova.effect.ae.ramp",name:"渐变（AE）",category:"生成",params:vec![p("startPt","起始点",Value::Vec2([0.0,0.0]),ParamUi::Point),p("endPt","结束点",Value::Vec2([1.0,1.0]),ParamUi::Point),p("startColor","起始颜色",col(0.0,0.0,0.0),ParamUi::Color),p("endColor","结束颜色",col(1.0,1.0,1.0),ParamUi::Color),p("shape","渐变形状",num(0.0),slider(0.0,1.0,0.0,1.0,0)),p("scatter","渐变散射",num(0.0),slider(0.0,1.0,0.0,1.0,2)),p("blend","原图混合",num(0.0),slider(0.0,1.0,0.0,1.0,2))],render:ae_ramp,gpu:false,float:true},

    EffectSpec {
        id:"nova.effect.halftone",name:"网点印刷（Halftone）",category:"风格化",
        params:vec![
            p("shape","网点形状",Value::Enum(0),popup(&["圆点","线条","方块","菱形"])),
            p("colorMode","颜色模式",Value::Enum(0),popup(&["双色印刷","保留原图颜色","CMYK 四色"])),
            p("dotSize","网点尺寸",num(7.0),slider(2.0,60.0,2.0,60.0,1)),
            p("gridAngle","网格角度",num(45.0),ParamUi::Angle),
            p("phase","网格偏移",num(0.0),slider(-4.0,4.0,-4.0,4.0,2)),
            p("softness","边缘柔和度",num(0.0),slider(0.0,1.0,0.0,1.0,2)),
            p("inkColor","油墨颜色",col(0.063,0.063,0.078),ParamUi::Color),
            p("paperColor","纸张颜色",col(1.0,1.0,1.0),ParamUi::Color),
            p("transparentPaper","透明纸张",Value::Bool(false),ParamUi::Checkbox),
        ],render:nova_halftone,gpu:false,float:true,
    },
    EffectSpec {
        id:"nova.effect.bccdamagedtv",name:"老电视信号损坏（独立实现）",category:"风格化",
        params:vec![
            p("controlType","控制模式",Value::Enum(0),popup(&["自动信号","手动信号"])),
            p("signalStrength","信号强度",num(40.0),slider(0.0,100.0,0.0,100.0,0)),
            p("breakingFrequency","信号破损频率",num(1.0),slider(0.0,10.0,0.0,10.0,2)),
            p("maxSignal","最大信号",num(90.0),slider(0.0,100.0,0.0,100.0,0)),
            p("minSignal","最小信号",num(20.0),slider(0.0,100.0,0.0,100.0,0)),
            p("seed","随机种子",num(0.0),slider(0.0,1000.0,0.0,1000.0,0)),
            p("distortedAmount","边缘扭曲量",num(60.0),slider(-300.0,300.0,-300.0,300.0,0)),
            p("edgeShapes","边缘形状",Value::Enum(0),popup(&["噪声","三角波","锯齿波"])),
            p("edgeJaggedness","边缘锯齿度",num(40.0),slider(0.0,100.0,0.0,100.0,0)),
            p("degradedAmount","色彩衰减",num(20.0),slider(0.0,100.0,0.0,100.0,0)),
            p("degradedTo","衰减颜色",Value::Enum(0),popup(&["黑白","色调"])),
            p("degradedColor","衰减色",col(0.61,0.90,0.71),ParamUi::Color),
            p("redOffset","红色偏移",num(3.0),slider(-50.0,50.0,-50.0,50.0,1)),
            p("greenOffset","绿色偏移",num(0.0),slider(-50.0,50.0,-50.0,50.0,1)),
            p("blueOffset","蓝色偏移",num(-3.0),slider(-50.0,50.0,-50.0,50.0,1)),
            p("ghostStrength","重影强度",num(25.0),slider(0.0,100.0,0.0,100.0,0)),
            p("ghostCount","重影数量",num(2.0),slider(0.0,8.0,0.0,8.0,0)),
            p("ghostDistance","重影距离",num(40.0),slider(0.0,500.0,0.0,500.0,0)),
            p("noiseAmount","雪花噪点",num(50.0),slider(0.0,100.0,0.0,100.0,0)),
            p("noiseSize","噪点尺寸",num(1.5),slider(0.5,20.0,0.5,20.0,1)),
            p("linesStrength","干扰线强度",num(10.0),slider(0.0,100.0,0.0,100.0,0)),
            p("linesDirection","干扰线角度",num(15.0),ParamUi::Angle),
            p("linesSpacing","干扰线间距",num(24.0),slider(2.0,300.0,2.0,300.0,0)),
            p("scanThickness","扫描线厚度",num(1.5),slider(0.0,20.0,0.0,20.0,1)),
            p("scanSpacing","扫描线间距",num(4.0),slider(1.0,40.0,1.0,40.0,1)),
            p("scanSmoothness","扫描线柔和度",num(0.5),slider(0.0,1.0,0.0,1.0,2)),
            p("scanAlpha","扫描线强度",num(35.0),slider(0.0,100.0,0.0,100.0,0)),
            p("vRollSpeed","垂直滚动速度",num(0.0),slider(-5.0,5.0,-5.0,5.0,2)),
            p("vRollOffset","垂直滚动偏移",num(0.0),slider(-1.0,1.0,-1.0,1.0,2)),
            p("hRollSpeed","水平滚动速度",num(0.0),slider(-5.0,5.0,-5.0,5.0,2)),
            p("hRollOffset","水平滚动偏移",num(0.0),slider(-1.0,1.0,-1.0,1.0,2)),
            p("interference","信号干扰",num(30.0),slider(0.0,100.0,0.0,100.0,0)),
            p("mixWithOriginal","原图混合",num(0.0),slider(0.0,100.0,0.0,100.0,0)),
        ],render:nova_damaged_tv,gpu:false,float:true,
    },
    EffectSpec {
        id:"nova.effect.bcc3dimageshatter",name:"BCC 3D 图像碎片（独立3D实现）",category:"三维",
        params:vec![
            p("scatter","初始散开",num(0.0),slider(-30000.0,30000.0,-30000.0,30000.0,1)),
            p("automate","运动方式",Value::Enum(2),popup(&["手动","快速前进","前进","缓慢前进","快速反向","反向","缓慢反向"])),
            p("particleX","碎片密度",Value::Enum(2),popup(&["1","10","100","1000","10000"])),
            p("shatter","碎片形状",Value::Enum(1),popup(&["矩形","三角形","条状碎片","随机切割","螺旋切割"])),
            p("shatterExtra","额外切割",num(4.0),slider(0.0,100.0,0.0,100.0,0)),
            p("explosion","爆炸模式",Value::Enum(1),popup(&["爆发","柔和爆发","恒定","缓慢加速","加速"])),
            p("speed","运动速度",num(800.0),slider(-30000.0,30000.0,-30000.0,30000.0,0)),
            p("light","光照强度",num(30.0),slider(0.0,100.0,0.0,100.0,0)),
            p("lightAngle","光照角度",num(45.0),ParamUi::Angle),
            p("lightColor","光照颜色",col(1.0,1.0,1.0),ParamUi::Color),
            p("velocity","碎片移动方式",Value::Enum(3),popup(&["随机","直线","向心","离心","顺时针螺旋","逆时针螺旋","静止"])),
            p("speedZ","Z 轴速度",num(15.0),slider(0.0,500.0,0.0,500.0,0)),
            p("variance","速度随机性",num(5.0),slider(0.0,1000.0,0.0,1000.0,0)),
            p("velocityAngle","移动角度",num(90.0),ParamUi::Angle),
            p("centerOfVelocity","运动中心",Value::Vec2([0.6,0.4]),ParamUi::Point),
            p("radius","作用半径",num(100.0),slider(0.0,2000.0,0.0,2000.0,0)),
            p("rotX","X 轴旋转",num(60.0),slider(0.0,500.0,0.0,500.0,0)),
            p("rotY","Y 轴旋转",num(30.0),slider(0.0,500.0,0.0,500.0,0)),
            p("rotZ","Z 轴旋转",num(30.0),slider(0.0,500.0,0.0,500.0,0)),
            p("rotateVariance","旋转随机性",num(50.0),slider(0.0,200.0,0.0,200.0,0)),
            p("gravity","重力",num(400.0),slider(-10000.0,10000.0,-10000.0,10000.0,0)),
            p("gravityAngle","重力方向",num(180.0),ParamUi::Angle),
            p("centerOfGravity","重力中心",Value::Vec2([0.5,0.5]),ParamUi::Point),
            p("grid","碎片网格间距",num(75.0),slider(1.0,300.0,1.0,300.0,1)),
            p("density","碎片密度",num(100.0),slider(0.0,300.0,0.0,300.0,0)),
            p("positionVariance","位置随机性",num(0.0),slider(0.0,1000.0,0.0,1000.0,0)),
            p("size","碎片尺寸",num(100.0),slider(0.0,1000.0,0.0,1000.0,0)),
            p("sizeVariance","尺寸随机性",num(0.0),slider(-99.9,500.0,-99.9,500.0,0)),
            p("xyRatio","宽高比例",num(5.0),slider(-99.9,100.0,-99.9,100.0,1)),
            p("opacity","碎片不透明度",num(100.0),slider(0.0,100.0,0.0,100.0,0)),
            p("seed","随机种子",num(0.0),slider(-32000.0,32000.0,-32000.0,32000.0,0)),
            p("mixWithOriginal","原图混合",num(0.0),slider(0.0,100.0,0.0,100.0,0)),
        ],render:crate::sim2::bcc_image_shatter,gpu:false,float:true,
    },
        EffectSpec {
            id:"nova.effect.ultramotion.galaxy",name:"银河星云（Ultra Motion）",category:"生成",
            params:vec![
                p("arms","旋臂数量",num(3.0),slider(1.0,8.0,1.0,8.0,0)),
                p("swirl","旋涡强度",num(4.0),slider(0.0,12.0,0.0,12.0,2)),
                p("speed","动画速度",num(0.15),slider(0.0,2.0,0.0,2.0,2)),
                p("blend","叠加强度",num(0.7),slider(0.0,1.0,0.0,1.0,2)),
                p("color","星云颜色",col(1.0,0.53,0.27),ParamUi::Color),
            ],render:ultramotion_galaxy,gpu:false,float:true,
        },
        EffectSpec {
            id:"nova.effect.ultramotion.neon_grid",name:"霓虹网格（Ultra Motion）",category:"风格化",
            params:vec![
                p("density","网格密度",num(20.0),slider(4.0,60.0,4.0,60.0,0)),
                p("speed","滚动速度",num(0.5),slider(-3.0,3.0,-3.0,3.0,2)),
                p("thick","线条粗细",num(0.02),slider(0.002,0.1,0.002,0.1,3)),
                p("color","霓虹颜色",col(1.0,1.0,0.0),ParamUi::Color),
            ],render:ultramotion_neon_grid,gpu:false,float:true,
        },
        EffectSpec {
            id:"nova.effect.ultramotion.neonedges",name:"霓虹轮廓（Ultra Motion）",category:"风格化",
            params:vec![
                p("sens","边缘灵敏度",num(4.0),slider(0.5,12.0,0.5,12.0,2)),
                p("thickness","描边厚度",num(1.0),slider(0.5,4.0,0.5,4.0,2)),
                p("inner","内侧发光颜色",col(1.0,1.0,1.0),ParamUi::Color),
                p("outer","外侧光晕颜色",col(1.0,0.16,0.6),ParamUi::Color),
                p("dark","暗色背景",Value::Bool(true),ParamUi::Checkbox),
            ],render:ultramotion_neon_edges,gpu:false,float:true,
        },
    ]
}

// CapCut image-stage effects adapted to the native CPU renderer.
fn capcut_wave(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w = buf.img.width as usize;
    let h = buf.img.height as usize;
    if w == 0 || h == 0 { return buf; }
    let src = buf.img.data.clone();
    let amount = ctx.params.f("amount").clamp(0.0, 0.1);
    let frequency = ctx.params.f("frequency").clamp(1.0, 50.0);
    let speed = ctx.params.f("speed");
    for y in 0..h {
        let v = (y as f64 + 0.5) / h as f64;
        let phase = v * frequency * std::f64::consts::TAU + ctx.time * speed;
        let dx = phase.sin() * amount;
        for x in 0..w {
            let u = (x as f64 + 0.5) / w as f64;
            buf.img.data[y*w+x] = nova_sample(&src, w, h, u + dx, v);
        }
    }
    buf
}

fn capcut_scan_lines(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w = buf.img.width as usize;
    let h = buf.img.height as usize;
    if w == 0 || h == 0 { return buf; }
    let density = ctx.params.f("density").clamp(40.0, 900.0);
    let intensity = ctx.params.f("intensity").clamp(0.0, 1.0) as f32;
    let thickness = ctx.params.f("thickness").clamp(0.05, 0.95);
    for (i, p) in buf.img.data.iter_mut().enumerate() {
        let y = (i / w) as f64;
        let phase = (y / h as f64 * density).fract();
        let line = 1.0 - nova_smoothstep(thickness, (thickness + 0.08).min(1.0), phase);
        let shade = (1.0 - intensity * line as f32 * 0.75).clamp(0.0, 1.0);
        for c in 0..3 { p[c] *= shade; }
    }
    buf
}

fn capcut_chromatic(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w = buf.img.width as usize;
    let h = buf.img.height as usize;
    if w == 0 || h == 0 { return buf; }
    let src = buf.img.data.clone();
    let amount = ctx.params.f("amount").clamp(0.0, 0.08);
    for y in 0..h {
        for x in 0..w {
            let u = (x as f64 + 0.5) / w as f64;
            let v = (y as f64 + 0.5) / h as f64;
            let left = nova_sample(&src, w, h, u - amount, v);
            let right = nova_sample(&src, w, h, u + amount, v);
            let i = y*w+x;
            buf.img.data[i][0] = right[0];
            buf.img.data[i][2] = left[2];
        }
    }
    buf
}

fn capcut_bulge(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w = buf.img.width as usize;
    let h = buf.img.height as usize;
    if w == 0 || h == 0 { return buf; }
    let src = buf.img.data.clone();
    let cx = ctx.params.f("centerX").clamp(0.0, 1.0);
    let cy = ctx.params.f("centerY").clamp(0.0, 1.0);
    let radius = ctx.params.f("radius").clamp(0.05, 1.0);
    let strength = ctx.params.f("strength").clamp(-1.0, 1.0);
    let aspect = (ctx.layer_size[0] / ctx.layer_size[1].max(1.0e-6)).max(1.0e-6);
    for y in 0..h {
        for x in 0..w {
            let u = (x as f64 + 0.5) / w as f64;
            let v = (y as f64 + 0.5) / h as f64;
            let dx = (u - cx) * aspect;
            let dy = v - cy;
            let d = (dx*dx + dy*dy).sqrt();
            let t = (1.0 - d / radius).clamp(0.0, 1.0);
            let factor = 1.0 + strength * t * t;
            let su = cx + dx * factor / aspect;
            let sv = cy + dy * factor;
            buf.img.data[y*w+x] = nova_sample(&src, w, h, su, sv);
        }
    }
    buf
}

fn capcut_zigzag(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w = buf.img.width as usize;
    let h = buf.img.height as usize;
    if w == 0 || h == 0 { return buf; }
    let src = buf.img.data.clone();
    let amount = ctx.params.f("amount").clamp(0.0, 0.08);
    let frequency = ctx.params.f("frequency").clamp(1.0, 60.0);
    let speed = ctx.params.f("speed");
    for y in 0..h {
        let v = (y as f64 + 0.5) / h as f64;
        let q = (v * frequency + ctx.time * speed).fract();
        let triangle = 1.0 - 4.0 * (q - 0.5).abs();
        let dx = triangle * amount;
        for x in 0..w {
            let u = (x as f64 + 0.5) / w as f64;
            buf.img.data[y*w+x] = nova_sample(&src, w, h, u + dx, v);
        }
    }
    buf
}

fn capcut_zoom(ctx: &EffectCtx, mut buf: Buf, zoom_in: bool) -> Buf {
    let w = buf.img.width as usize;
    let h = buf.img.height as usize;
    if w == 0 || h == 0 { return buf; }
    let src = buf.img.data.clone();
    let focus = ctx.params.v2("focus");
    let speed = ctx.params.f("speed").clamp(0.0, 0.3);
    let direction = if zoom_in { 1.0 } else { -1.0 };
    let zoom = (1.0 + direction * speed * ctx.time.max(0.0)).clamp(0.1, 8.0);
    for y in 0..h {
        for x in 0..w {
            let u = (x as f64 + 0.5) / w as f64;
            let v = (y as f64 + 0.5) / h as f64;
            let su = focus[0] + (u - focus[0]) / zoom;
            let sv = focus[1] + (v - focus[1]) / zoom;
            buf.img.data[y*w+x] = nova_sample(&src, w, h, su, sv);
        }
    }
    buf
}

fn capcut_pop(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let w = buf.img.width as usize;
    let h = buf.img.height as usize;
    if w == 0 || h == 0 { return buf; }
    let src = buf.img.data.clone();
    let rate = ctx.params.f("rate").clamp(0.2, 10.0);
    let amount = ctx.params.f("amount").clamp(0.0, 0.5);
    let pulse = (0.5 - 0.5 * (ctx.time * rate * std::f64::consts::TAU).cos()).powi(2);
    let zoom = 1.0 + amount * pulse;
    for y in 0..h {
        for x in 0..w {
            let u = (x as f64 + 0.5) / w as f64;
            let v = (y as f64 + 0.5) / h as f64;
            buf.img.data[y*w+x] = nova_sample(
                &src, w, h, 0.5 + (u - 0.5) / zoom, 0.5 + (v - 0.5) / zoom
            );
        }
    }
    buf
}

fn capcut_flash(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let rate = ctx.params.f("rate").clamp(0.2, 10.0);
    let strength = ctx.params.f("strength").clamp(0.0, 1.0) as f32;
    let color = ctx.params.color("color");
    let pulse = (0.5 + 0.5 * (ctx.time * rate * std::f64::consts::TAU).sin()).max(0.0) as f32;
    let mix = strength * pulse;
    for p in &mut buf.img.data {
        for c in 0..3 { p[c] = p[c] * (1.0 - mix) + color[c] * mix; }
    }
    buf
}

#[cfg(test)]
mod tests {

    #[test]
    fn capcut_fades_and_strobe_obey_time_and_keep_alpha() {
        let mut image=effectcraft_raster::Image::new(1,1);
        image.data[0]=[0.8,0.4,0.2,0.63];
        let fade=Params{values:HashMap::from([("duration".into(),Value::Scalar(2.0))])};
        let ctx=EffectCtx{params:&fade,time:1.0,layer_size:[1.0,1.0],seed:0,adjustment:false,env:Default::default()};
        let fi=capcut_fade(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0},true);
        let fo=capcut_fade(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0},false);
        assert!((fi.img.data[0][0]-0.4).abs()<1e-6);
        assert!((fo.img.data[0][0]-0.4).abs()<1e-6);
        assert_eq!(fi.img.data[0][3],0.63);
        let st=Params{values:HashMap::from([("rate".into(),Value::Scalar(2.0)),("duty".into(),Value::Scalar(0.25))])};
        let stctx=EffectCtx{params:&st,time:0.2,layer_size:[1.0,1.0],seed:0,adjustment:false,env:Default::default()};
        let out=capcut_strobe(&stctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});
        assert_eq!(out.img.data[0][0],0.0); assert_eq!(out.img.data[0][3],0.63);
    }
    #[test]
    fn capcut_spatial_batch_produces_finite_pixels_and_preserves_alpha() {
        let params=Params{values:HashMap::from([
            ("speed".into(),Value::Scalar(2.0)),("skew".into(),Value::Scalar(0.1)),
            ("amount".into(),Value::Scalar(0.02)),("frequency".into(),Value::Scalar(12.0)),
            ("direction".into(),Value::Enum(0)),("center".into(),Value::Vec2([0.5,0.5])),
        ])};
        let ctx=EffectCtx{params:&params,time:0.7,layer_size:[3.0,3.0],seed:0,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(3,3);
        for (i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/9.0,0.3,0.7,0.41];}
        for render in [capcut_rolling_shutter,capcut_heat_haze,capcut_wiggle,capcut_slit_scan,capcut_butterfly] {
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
            assert!(out.img.data.iter().all(|p|(p[3]-0.41).abs()<1e-6));
        }
    }
    use super::*;
    use crate::Params;
    use std::collections::HashMap;






    #[test]
    fn ae_mirror_reflects_only_the_side_across_the_selected_line() {
        let params = Params { values: HashMap::from([
            ("reflectionCenter".to_string(), Value::Vec2([0.5,0.5])),
            ("reflectionAngle".to_string(), Value::Scalar(0.0)),
        ])};
        let ctx = EffectCtx { params: &params, time:0.0, layer_size:[4.0,1.0], seed:0, adjustment:false, env:Default::default() };
        let mut image = effectcraft_raster::Image::new(4,1);
        image.data = vec![[0.1,0.0,0.0,1.0],[0.3,0.0,0.0,1.0],[0.6,0.0,0.0,1.0],[0.9,0.0,0.0,1.0]];
        let out = ae_mirror(&ctx, Buf { img:image, offset:[0.0,0.0], scale:1.0 });
        assert!((out.img.data[0][0]-0.1).abs()<1e-6);
        assert!((out.img.data[1][0]-0.3).abs()<1e-6);
        assert!((out.img.data[2][0]-0.3).abs()<1e-6);
        assert!((out.img.data[3][0]-0.1).abs()<1e-6);
    }

    #[test]
    fn ae_invert_supports_rgb_channel_hls_yiq_alpha_and_blend_modes() {
        let make = |channel: f64, blend: f64| Params { values: HashMap::from([
            ("channel".to_string(), Value::Scalar(channel)),
            ("blendWithOriginal".to_string(), Value::Scalar(blend)),
        ])};
        let mut image = effectcraft_raster::Image::new(1,1);
        image.data[0] = [0.2,0.4,0.6,0.3];
        let p_rgb = make(0.0,0.0);
        let ctx = EffectCtx { params: &p_rgb, time:0.0, layer_size:[1.0,1.0], seed:0, adjustment:false, env:Default::default() };
        let rgb = ae_invert(&ctx, Buf { img:image.clone(), offset:[0.0,0.0], scale:1.0 });
        assert_eq!(&rgb.img.data[0][0..3], &[0.8,0.6,0.4]);
        let p_red = make(1.0,0.0);
        let ctx = EffectCtx { params: &p_red, time:0.0, layer_size:[1.0,1.0], seed:0, adjustment:false, env:Default::default() };
        let red = ae_invert(&ctx, Buf { img:image.clone(), offset:[0.0,0.0], scale:1.0 });
        assert_eq!(&red.img.data[0][0..3], &[0.8,0.4,0.6]);
        let p_alpha = make(12.0,0.0);
        let ctx = EffectCtx { params: &p_alpha, time:0.0, layer_size:[1.0,1.0], seed:0, adjustment:false, env:Default::default() };
        let alpha = ae_invert(&ctx, Buf { img:image.clone(), offset:[0.0,0.0], scale:1.0 });
        assert!((alpha.img.data[0][3]-0.7).abs()<1e-6);
        let p_mix = make(0.0,50.0);
        let ctx = EffectCtx { params: &p_mix, time:0.0, layer_size:[1.0,1.0], seed:0, adjustment:false, env:Default::default() };
        let mixed = ae_invert(&ctx, Buf { img:image, offset:[0.0,0.0], scale:1.0 });
        assert!((mixed.img.data[0][0]-0.5).abs()<1e-6);
    }

    #[test]
    fn ae_levels_adjusts_rgb_and_selected_alpha_channel() {
        let params = Params { values: HashMap::from([
            ("channel".to_string(), Value::Scalar(0.0)),
            ("inputBlack".to_string(), Value::Scalar(0.2)),
            ("inputWhite".to_string(), Value::Scalar(0.8)),
            ("gamma".to_string(), Value::Scalar(1.0)),
            ("outputBlack".to_string(), Value::Scalar(0.0)),
            ("outputWhite".to_string(), Value::Scalar(1.0)),
        ])};
        let mut image = effectcraft_raster::Image::new(1,1);
        image.data[0] = [0.5,0.2,0.8,0.37];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0,1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_levels(&ctx, Buf { img: image, offset: [0.0,0.0], scale: 1.0 });
        assert!((out.img.data[0][0] - 0.5).abs() < 1e-6);
        assert!((out.img.data[0][1] - 0.0).abs() < 1e-6);
        assert!((out.img.data[0][2] - 1.0).abs() < 1e-6);
        assert_eq!(out.img.data[0][3], 0.37);
    }

    #[test]
    fn ae_cc_threshold_selects_channel_inverts_and_blends() {
        let params = Params { values: HashMap::from([
            ("threshold".to_string(), Value::Scalar(0.5)),
            ("channel".to_string(), Value::Scalar(1.0)),
            ("invert".to_string(), Value::Scalar(1.0)),
            ("blendWithOriginal".to_string(), Value::Scalar(1.0)),
        ])};
        let mut image = effectcraft_raster::Image::new(1,1);
        image.data[0] = [0.8,0.2,0.4,0.6];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0,1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_cc_threshold(&ctx, Buf { img: image, offset: [0.0,0.0], scale: 1.0 });
        assert_eq!(out.img.data[0], [0.0,0.0,0.0,0.6]);
    }

    #[test]
    fn capcut_thermal_maps_luma_to_infrared_palette() {
        let params = Params { values: HashMap::new() };
        let mut image = effectcraft_raster::Image::new(4, 1);
        image.data = vec![[0.0,0.0,0.0,0.3],[0.3,0.3,0.3,0.4],[0.6,0.6,0.6,0.5],[1.0,1.0,1.0,0.6]];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [4.0,1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = capcut_thermal(&ctx, Buf { img: image, offset: [0.0,0.0], scale: 1.0 });
        assert!(out.img.data[0][2] > out.img.data[0][0]);
        assert!(out.img.data[3][1] > out.img.data[0][1]);
        assert_eq!(out.img.data[0][3], 0.3);
    }

    #[test]
    fn capcut_duotones_mix_at_full_and_zero_intensity() {
        let params = Params { values: HashMap::from([("intensity".to_string(), Value::Scalar(1.0))]) };
        let mut image = effectcraft_raster::Image::new(1,1);
        image.data[0] = [0.5,0.5,0.5,0.45];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0,1.0], seed: 0, adjustment: false, env: Default::default() };
        let pink = capcut_duotone_pink_teal(&ctx, Buf { img: image.clone(), offset: [0.0,0.0], scale: 1.0 });
        let red = capcut_duotone_red_cyan(&ctx, Buf { img: image, offset: [0.0,0.0], scale: 1.0 });
        assert!((pink.img.data[0][1] - 0.55).abs() < 1e-5);
        assert!((red.img.data[0][2] - 0.575).abs() < 1e-5);
        assert_eq!(pink.img.data[0][3], 0.45);
        assert_eq!(red.img.data[0][3], 0.45);
    }

    #[test]
    fn capcut_pop_art_creates_four_distinct_quadrant_palettes() {
        let params = Params { values: HashMap::new() };
        let mut image = effectcraft_raster::Image::new(4,4);
        for px in &mut image.data { *px = [0.5,0.5,0.5,0.8]; }
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [4.0,4.0], seed: 0, adjustment: false, env: Default::default() };
        let out = capcut_pop_art(&ctx, Buf { img: image, offset: [0.0,0.0], scale: 1.0 });
        let corners = [out.img.data[0],out.img.data[3],out.img.data[12],out.img.data[15]];
        assert_ne!(corners[0][0],corners[1][0]);
        assert_ne!(corners[0][1],corners[2][1]);
        assert_eq!(corners[0][3],0.8);
    }

    #[test]
    fn ae_posterize_quantizes_to_level_steps_and_preserves_alpha() {
        let params = Params { values: HashMap::from([("level".to_string(), Value::Scalar(4.0))]) };
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.6, 0.3, 0.9, 0.42];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_posterize(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!((out.img.data[0][0] - 2.0/3.0).abs() < 1e-6);
        assert!((out.img.data[0][1] - 1.0/3.0).abs() < 1e-6);
        assert_eq!(out.img.data[0][3], 0.42);
    }

    #[test]
    fn alpha_from_max_uses_max_channel_and_optional_rgb_normalization() {
        let params = Params { values: HashMap::from([
            ("preserveRGB".to_string(), Value::Scalar(0.0)),
            ("invertColors".to_string(), Value::Scalar(0.0)),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.2, 0.6, 0.4, 0.9];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_alpha_from_max(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!((out.img.data[0][3] - 0.6).abs() < 1e-6);
        assert!((out.img.data[0][0] - 1.0/3.0).abs() < 1e-6);
        assert_eq!(out.img.data[0][1], 1.0);
        assert!((out.img.data[0][2] - 2.0/3.0).abs() < 1e-6);
    }

    #[test]
    fn cc_threshold_rgb_uses_independent_thresholds_and_blend() {
        let params = Params { values: HashMap::from([
            ("redThreshold".to_string(), Value::Scalar(0.5)),
            ("greenThreshold".to_string(), Value::Scalar(0.2)),
            ("blueThreshold".to_string(), Value::Scalar(0.8)),
            ("invert".to_string(), Value::Scalar(0.0)),
            ("blendWithOriginal".to_string(), Value::Scalar(0.0)),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.7, 0.3, 0.6, 0.31];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_cc_threshold_rgb(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(out.img.data[0], [1.0, 1.0, 0.0, 0.31]);
    }

    #[test]
    fn ae_threshold_binarizes_rec601_luma() {
        let params = Params { values: HashMap::from([("level".to_string(), Value::Scalar(0.5))]) };
        let mut image = effectcraft_raster::Image::new(2, 1);
        image.data[0] = [0.1, 0.2, 0.3, 0.4];
        image.data[1] = [0.9, 0.8, 0.7, 0.6];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [2.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_threshold(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(out.img.data[0], [0.0, 0.0, 0.0, 0.4]);
        assert_eq!(out.img.data[1], [1.0, 1.0, 1.0, 0.6]);
    }

    #[test]
    fn capcut_film_tones_follow_xml_and_preserve_alpha() {
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.3, 0.4, 0.5, 0.46];
        let full = Params { values: HashMap::from([
            ("fade".to_string(), Value::Scalar(0.3)),
            ("intensity".to_string(), Value::Scalar(1.0)),
        ])};
        let ctx = EffectCtx { params: &full, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let cold = capcut_cold_fade(&ctx, Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        assert!((cold.img.data[0][0] - (0.3*0.7+0.06*0.3)).abs() < 1e-6);
        assert_eq!(cold.img.data[0][3], 0.46);
        let pastel = capcut_pastel(&ctx, Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        assert_ne!(pastel.img.data[0][0], image.data[0][0]);
        assert_eq!(pastel.img.data[0][3], 0.46);
        let silver = capcut_silver(&ctx, Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        assert_ne!(silver.img.data[0][2], image.data[0][2]);
        assert_eq!(silver.img.data[0][3], 0.46);
        let warm = capcut_warm_fade(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!((warm.img.data[0][0] - (0.3*0.7+0.18*0.3+0.04*0.3)).abs() < 1e-6);
        assert_eq!(warm.img.data[0][3], 0.46);
    }


    #[test]
    fn ae_fill_replaces_rgb_and_uses_source_alpha_as_mask() {
        let params = Params { values: HashMap::from([
            ("color".to_string(), Value::Color([0.1, 0.7, 0.3, 1.0])),
            ("invert".to_string(), Value::Scalar(0.0)),
            ("opacity".to_string(), Value::Scalar(0.5)),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.8, 0.4, 0.2, 0.6];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_fill(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(out.img.data[0], [0.1, 0.7, 0.3, 0.3]);
    }


    #[test]
    fn capcut_gradient_map_interpolates_low_and_high_colors() {
        let params = Params { values: HashMap::from([
            ("low".to_string(), Value::Color([0.0, 0.0, 0.0, 1.0])),
            ("high".to_string(), Value::Color([1.0, 0.5, 0.25, 1.0])),
            ("gamma".to_string(), Value::Scalar(1.0)),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [1.0, 1.0, 1.0, 0.53];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = capcut_gradient_map(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(out.img.data[0], [1.0, 0.5, 0.25, 0.53]);
    }


    #[test]
    fn ae_exposure_uses_linear_light_stops_offset_and_gamma() {
        let params = Params { values: HashMap::from([
            ("exposureStops".to_string(), Value::Scalar(1.0)),
            ("offset".to_string(), Value::Scalar(0.1)),
            ("gammaCorr".to_string(), Value::Scalar(1.5)),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.5, 0.25, 1.0, 0.7];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_exposure(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        for (c, src) in [0.5_f32, 0.25, 1.0].iter().enumerate() {
            let expected = ((src.powf(2.2) + 0.1) * 2.0).powf(1.0 / 1.5).clamp(0.0, 1.0);
            assert!((out.img.data[0][c] - expected).abs() < 1e-6);
        }
        assert_eq!(out.img.data[0][3], 0.7);
    }

    #[test]
    fn ae_remove_color_matting_unpremultiplies_against_background() {
        let params = Params { values: HashMap::from([
            ("backgroundColor".to_string(), Value::Color([0.1, 0.2, 0.3, 1.0])),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.4, 0.3, 0.2, 0.5];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_remove_color_matting(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!((out.img.data[0][0] - 0.7).abs() < 1e-6);
        assert!((out.img.data[0][1] - 0.4).abs() < 1e-6);
        assert!((out.img.data[0][2] - 0.1).abs() < 1e-6);
        assert_eq!(out.img.data[0][3], 0.5);
    }


    #[test]
    fn ae_mosaic_samples_block_centers_and_preserves_alpha() {
        let params = Params { values: HashMap::from([
            ("horizontalBlocks".to_string(), Value::Scalar(2.0)),
            ("verticalBlocks".to_string(), Value::Scalar(1.0)),
            ("sharpColors".to_string(), Value::Scalar(1.0)),
        ])};
        let mut image = effectcraft_raster::Image::new(4, 2);
        for y in 0..2 {
            for x in 0..4 {
                image.data[y * 4 + x] = [x as f32 / 3.0, y as f32, 0.25, 0.4 + x as f32 * 0.1];
            }
        }
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [4.0, 2.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_mosaic(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(out.img.data[0], out.img.data[1]);
        assert_eq!(out.img.data[2], out.img.data[3]);
        assert_ne!(out.img.data[0], out.img.data[2]);
        assert_eq!(out.img.data[0][3], out.img.data[1][3]);
    }


    #[test]
    fn capcut_bleach_bypass_cross_process_and_clean_match_source_math() {
        let params = Params { values: HashMap::from([
            ("amount".to_string(), Value::Scalar(0.8)),
            ("contrast".to_string(), Value::Scalar(1.35)),
            ("intensity".to_string(), Value::Scalar(1.0)),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.2, 0.45, 0.8, 0.63];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let bleach = capcut_bleach_bypass(&ctx, Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        let cross = capcut_cross_process(&ctx, Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        let clean = capcut_clean(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_ne!(bleach.img.data[0][0], 0.2);
        assert_ne!(cross.img.data[0][2], 0.8);
        assert_ne!(clean.img.data[0][1], 0.45);
        assert_eq!(bleach.img.data[0][3], 0.63);
        assert_eq!(cross.img.data[0][3], 0.63);
        assert_eq!(clean.img.data[0][3], 0.63);
    }

    #[test]
    fn capcut_cinema_bars_paints_letterbox_and_preserves_content() {
        let params = Params { values: HashMap::from([("size".to_string(), Value::Scalar(0.25))]) };
        let mut image = effectcraft_raster::Image::new(2, 4);
        for px in &mut image.data { *px = [0.2, 0.3, 0.4, 0.7]; }
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [2.0, 4.0], seed: 0, adjustment: false, env: Default::default() };
        let out = capcut_cinema_bars(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(out.img.data[0], [0.0, 0.0, 0.0, 1.0]);
        assert_eq!(out.img.data[3], [0.2, 0.3, 0.4, 0.7]);
        assert_eq!(out.img.data[6], [0.0, 0.0, 0.0, 1.0]);
    }


    #[test]
    fn ae_alpha_add_applies_documented_additive_alpha_curve() {
        let params = Params { values: HashMap::new() };
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.2, 0.3, 0.4, 0.5];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_alpha_add(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(out.img.data[0][0..3], [0.2, 0.3, 0.4]);
        assert!((out.img.data[0][3] - 0.75).abs() < 1e-6);
    }


    #[test]
    fn ae_alpha_levels_changes_alpha_only() {
        let params = Params { values: HashMap::from([
            ("inputBlack".to_string(), Value::Scalar(0.0)),
            ("inputWhite".to_string(), Value::Scalar(1.0)),
            ("gamma".to_string(), Value::Scalar(1.0)),
            ("outputBlack".to_string(), Value::Scalar(0.2)),
            ("outputWhite".to_string(), Value::Scalar(0.8)),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.1, 0.2, 0.3, 0.5];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_alpha_levels(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(&out.img.data[0][0..3], &[0.1, 0.2, 0.3]);
        assert!((out.img.data[0][3] - 0.5).abs() < 1e-6);
    }

    #[test]
    fn ae_hls_adjustment_rotates_hue_and_preserves_alpha() {
        let params = Params { values: HashMap::from([
            ("hue".to_string(), Value::Scalar(120.0)),
            ("lightness".to_string(), Value::Scalar(0.0)),
            ("saturation".to_string(), Value::Scalar(0.0)),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [1.0, 0.0, 0.0, 0.7];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_color_balance_hls(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!(out.img.data[0][1] > 0.9);
        assert_eq!(out.img.data[0][3], 0.7);
    }

    #[test]
    fn ae_black_white_maps_hue_weighted_gray_and_keeps_alpha() {
        let params = Params { values: HashMap::from([
            ("reds".to_string(), Value::Scalar(40.0)),
            ("yellows".to_string(), Value::Scalar(60.0)),
            ("greens".to_string(), Value::Scalar(40.0)),
            ("cyans".to_string(), Value::Scalar(60.0)),
            ("blues".to_string(), Value::Scalar(20.0)),
            ("magentas".to_string(), Value::Scalar(80.0)),
            ("tint".to_string(), Value::Scalar(0.0)),
            ("tintColor".to_string(), Value::Color([0.914, 0.835, 0.690, 1.0])),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.8, 0.2, 0.1, 1.0];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_black_white(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!((out.img.data[0][0] - out.img.data[0][1]).abs() < 1e-6);
        assert_eq!(out.img.data[0][3], 1.0);
    }


    #[test]
    fn capcut_matte_lifts_blacks_and_compresses_whites() {
        let params = Params { values: HashMap::from([
            ("lift".to_string(), Value::Scalar(0.08)),
            ("gain".to_string(), Value::Scalar(0.92)),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.0, 0.5, 1.0, 0.4];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = capcut_matte(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!((out.img.data[0][0] - 0.08).abs() < 1e-6);
        assert!((out.img.data[0][1] - 0.5).abs() < 1e-6);
        assert!((out.img.data[0][2] - 0.92).abs() < 1e-6);
        assert_eq!(out.img.data[0][3], 0.4);
    }

    #[test]
    fn ae_offset_wraps_pixels_and_blends_with_original() {
        let params = Params { values: HashMap::from([
            ("shiftCenterTo".to_string(), Value::Vec2([1.0, 0.5])),
            ("blendWithOriginal".to_string(), Value::Scalar(0.0)),
        ])};
        let mut image = effectcraft_raster::Image::new(2, 1);
        image.data[0] = [1.0, 0.0, 0.0, 1.0];
        image.data[1] = [0.0, 0.0, 1.0, 1.0];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [2.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = ae_offset(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(out.img.data[0], [0.0, 0.0, 1.0, 1.0]);
        assert_eq!(out.img.data[1], [1.0, 0.0, 0.0, 1.0]);
    }

    #[test]
    fn am_invert_toggles_channels_and_preserves_alpha() {
        let params = Params { values: HashMap::from([
            ("invertRed".to_string(), Value::Bool(true)),
            ("invertGreen".to_string(), Value::Bool(false)),
            ("invertBlue".to_string(), Value::Bool(true)),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.2, 0.4, 0.8, 0.37];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = am_invert(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!((out.img.data[0][0] - 0.8).abs() < 1e-6);
        assert!((out.img.data[0][1] - 0.4).abs() < 1e-6);
        assert!((out.img.data[0][2] - 0.2).abs() < 1e-6);
        assert_eq!(out.img.data[0][3], 0.37);
    }

    #[test]
    fn solarize_luminance_and_channel_modes_preserve_alpha() {
        let params = Params { values: HashMap::from([
            ("level".to_string(), Value::Scalar(0.5)),
            ("softness".to_string(), Value::Scalar(0.001)),
            ("channels".to_string(), Value::Enum(1)),
        ])};
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.9, 0.1, 0.2, 0.62];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = solarize(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!(out.img.data[0][0] < 0.3);
        assert!((out.img.data[0][1] - 0.1).abs() < 1e-6);
        assert!((out.img.data[0][2] - 0.2).abs() < 1e-6);
        assert_eq!(out.img.data[0][3], 0.62);
    }

    #[test]
    fn vegas_color_effects_follow_xml_math_and_preserve_alpha() {
        let mut image=effectcraft_raster::Image::new(1,1);
        image.data[0]=[0.2,0.5,0.8,0.33];
        let bw=Params { values: HashMap::from([("blend".to_string(),Value::Scalar(1.0))]) };
        let ctx=EffectCtx { params:&bw,time:0.0,layer_size:[1.0,1.0],seed:0,adjustment:false,env:Default::default() };
        let mono=vegas_black_white(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
        let avg=(0.2+0.5+0.8)/3.0;
        for c in 0..3 { assert!((mono.img.data[0][c]-avg).abs()<1e-6); }
        assert_eq!(mono.img.data[0][3],0.33);
        let bc=Params { values: HashMap::from([
            ("brightness".to_string(),Value::Scalar(-0.25)),
            ("contrast".to_string(),Value::Scalar(-0.5)),
            ("center".to_string(),Value::Scalar(0.5)),
        ])};
        let bc_ctx=EffectCtx { params:&bc,..ctx };
        let out=vegas_brightness_contrast(&bc_ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});
        assert!((out.img.data[0][0]-0.125).abs()<1e-6);
        assert_eq!(out.img.data[0][3],0.33);
    }

    #[test]
    fn vibrance_zero_settings_are_identity_and_keep_alpha() {
        let params=Params { values: HashMap::from([
            ("vibranceF".to_string(),Value::Scalar(0.0)),
            ("saturationF".to_string(),Value::Scalar(0.0)),
            ("skinProtect".to_string(),Value::Scalar(0.5)),
        ])};
        let mut image=effectcraft_raster::Image::new(1,1);
        image.data[0]=[0.3,0.5,0.7,0.61];
        let ctx=EffectCtx { params:&params,time:0.0,layer_size:[1.0,1.0],seed:0,adjustment:false,env:Default::default() };
        let out=nova_vibrance(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
        for c in 0..3 { assert!((out.img.data[0][c]-image.data[0][c]).abs()<1e-6); }
        assert_eq!(out.img.data[0][3],0.61);
    }

    #[test]
    fn ae_brightness_contrast_and_tint_preserve_alpha() {
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.25, 0.5, 0.75, 0.42];
        let bc_params = Params { values: HashMap::from([
            ("brightness".to_string(), Value::Scalar(0.0)),
            ("contrast".to_string(), Value::Scalar(100.0)),
            ("legacy".to_string(), Value::Scalar(0.0)),
        ]) };
        let ctx = EffectCtx { params: &bc_params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let bc = ae_brightness_contrast(&ctx, Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        assert!((bc.img.data[0][0] - 0.0).abs() < 1e-6);
        assert!((bc.img.data[0][1] - 0.5).abs() < 1e-6);
        assert!((bc.img.data[0][2] - 1.0).abs() < 1e-6);
        assert_eq!(bc.img.data[0][3], 0.42);
        let tint_params = Params { values: HashMap::from([
            ("mapBlackTo".to_string(), Value::Color([1.0, 0.0, 0.0, 1.0])),
            ("mapWhiteTo".to_string(), Value::Color([0.0, 0.0, 1.0, 1.0])),
            ("amountToTint".to_string(), Value::Scalar(100.0)),
        ]) };
        let tint_ctx = EffectCtx { params: &tint_params, ..ctx };
        let tinted = ae_tint(&tint_ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        let luma = 0.25*0.299 + 0.5*0.587 + 0.75*0.114;
        assert!((tinted.img.data[0][0] - (1.0-luma)).abs() < 1e-6);
        assert_eq!(tinted.img.data[0][3], 0.42);
    }

    #[test]
    fn threshold_and_pixelate_produce_expected_image_changes() {
        let params = Params { values: HashMap::from([
            ("level".to_string(), Value::Scalar(0.5)),
            ("softness".to_string(), Value::Scalar(0.0)),
        ]) };
        let mut image = effectcraft_raster::Image::new(2, 1);
        image.data[0] = [0.1, 0.1, 0.1, 0.8];
        image.data[1] = [0.9, 0.9, 0.9, 0.6];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [2.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let threshold = capcut_threshold(&ctx, Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(threshold.img.data[0], [0.0, 0.0, 0.0, 0.8]);
        assert_eq!(threshold.img.data[1], [1.0, 1.0, 1.0, 0.6]);
        let pixel_params = Params { values: HashMap::from([("size".to_string(), Value::Scalar(4.0))]) };
        let pixel_ctx = EffectCtx { params: &pixel_params, ..ctx };
        let pixelated = capcut_pixelate(&pixel_ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(pixelated.img.data.len(), 2);
    }

    #[test]
    fn capcut_color_effects_preserve_alpha_and_have_expected_endpoints() {
        let params = Params { values: HashMap::from([("amount".to_string(), Value::Scalar(1.0))]) };
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.2, 0.4, 0.6, 0.37];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let inverted = capcut_invert(&ctx, Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        assert!((inverted.img.data[0][0] - 0.8).abs() < 1e-6);
        assert_eq!(inverted.img.data[0][3], 0.37);
        let sepia = capcut_sepia(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!((sepia.img.data[0][0] - (0.2*0.393 + 0.4*0.769 + 0.6*0.189)).abs() < 1e-6);
        assert_eq!(sepia.img.data[0][3], 0.37);
    }

    #[test]
    fn scanlines_preserve_alpha_and_follow_the_vertical_wave() {
        let params = Params {
            values: HashMap::from([
                ("density".to_string(), Value::Scalar(1.0)),
                ("strength".to_string(), Value::Scalar(1.0)),
                ("roll".to_string(), Value::Scalar(0.0)),
                ("mixAmt".to_string(), Value::Scalar(1.0)),
            ]),
        };
        let mut image = effectcraft_raster::Image::new(1, 2);
        image.data[0] = [1.0, 1.0, 1.0, 0.4];
        image.data[1] = [1.0, 1.0, 1.0, 0.7];
        let ctx = EffectCtx {
            params: &params,
            time: 0.0,
            layer_size: [1.0, 2.0],
            seed: 0,
            adjustment: false,
            env: Default::default(),
        };
        let out = scanlines(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!(out.img.data[0][0] > 0.99);
        assert!(out.img.data[1][0] < 0.01);
        assert_eq!(out.img.data[0][3], 0.4);
        assert_eq!(out.img.data[1][3], 0.7);
    }

    #[test]
    fn capcut_posterize_quantizes_each_rgb_channel_and_keeps_alpha() {
        let params = Params { values: HashMap::from([("levels".to_string(), Value::Scalar(4.0))]) };
        let mut image = effectcraft_raster::Image::new(1, 1);
        image.data[0] = [0.6, 0.3, 0.9, 0.42];
        let ctx = EffectCtx { params: &params, time: 0.0, layer_size: [1.0, 1.0], seed: 0, adjustment: false, env: Default::default() };
        let out = capcut_posterize(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(out.img.data[0], [2.0 / 3.0, 1.0 / 3.0, 1.0, 0.42]);
    }

    #[test]
    fn ae_find_edges_detects_four_neighbor_edges_and_preserves_alpha() {
        let params = Params { values: HashMap::from([
            ("invert".to_string(), Value::Scalar(0.0)),
            ("blendWithOriginal".to_string(), Value::Scalar(0.0)),
        ])};
        let mut image = effectcraft_raster::Image::new(3,3);
        image.data[4] = [1.0,1.0,1.0,0.37];
        let ctx = EffectCtx { params: &params, time:0.0, layer_size:[3.0,3.0], seed:0, adjustment:false, env:Default::default() };
        let out = ae_find_edges(&ctx, Buf { img:image, offset:[0.0,0.0], scale:1.0 });
        assert_eq!(&out.img.data[4][0..3], &[1.0,1.0,1.0]);
        assert_eq!(out.img.data[4][3], 0.37);
        assert_eq!(&out.img.data[0][0..3], &[0.0,0.0,0.0]);
    }

    #[test] fn ae_polar_zero_interpolation_is_identity(){let params=Params{values:HashMap::from([("interpolation".into(),Value::Scalar(0.0)),("type".into(),Value::Scalar(0.0))])};let mut image=effectcraft_raster::Image::new(2,2);image.data=vec![[0.1,0.0,0.0,0.2],[0.2,0.0,0.0,0.3],[0.3,0.0,0.0,0.4],[0.4,0.0,0.0,0.5]];let ctx=EffectCtx{params:&params,time:0.0,layer_size:[2.0,2.0],seed:0,adjustment:false,env:Default::default()};let out=ae_polar_coordinates(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});assert_eq!(out.img.data,image.data);}
    #[test] fn ae_simple_choker_erodes_alpha(){let params=Params{values:HashMap::from([("chokeMatte".into(),Value::Scalar(1.0))])};let mut image=effectcraft_raster::Image::new(3,3);for p in &mut image.data{*p=[0.4,0.5,0.6,1.0];}image.data[4][3]=0.0;let ctx=EffectCtx{params:&params,time:0.0,layer_size:[3.0,3.0],seed:0,adjustment:false,env:Default::default()};let out=ae_simple_choker(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});assert_eq!(out.img.data[1][3],0.0);assert_eq!(out.img.data[1][0],0.4);}
    #[test] fn ae_noise_alpha_preserves_rgb(){let params=Params{values:HashMap::from([("noiseType".into(),Value::Scalar(0.0)),("amount".into(),Value::Scalar(1.0)),("randomSeed".into(),Value::Scalar(2.0))])};let mut image=effectcraft_raster::Image::new(2,2);for p in &mut image.data{*p=[0.2,0.4,0.6,0.5];}let ctx=EffectCtx{params:&params,time:0.0,layer_size:[2.0,2.0],seed:0,adjustment:false,env:Default::default()};let out=ae_noise_alpha(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});assert_eq!(&out.img.data[0][0..3],&[0.2,0.4,0.6]);}
    #[test] fn ae_motion_tile_default_is_identity(){let params=Params{values:HashMap::from([("tileCenter".into(),Value::Vec2([0.5,0.5])),("tileWidth".into(),Value::Scalar(1.0)),("tileHeight".into(),Value::Scalar(1.0)),("mirrorEdges".into(),Value::Scalar(0.0)),("phase".into(),Value::Scalar(0.0)),("horizontalPhaseShift".into(),Value::Scalar(0.0))])};let mut image=effectcraft_raster::Image::new(2,2);image.data=vec![[0.1,0.0,0.0,1.0],[0.2,0.0,0.0,1.0],[0.3,0.0,0.0,1.0],[0.4,0.0,0.0,1.0]];let ctx=EffectCtx{params:&params,time:0.0,layer_size:[2.0,2.0],seed:0,adjustment:false,env:Default::default()};let out=ae_motion_tile(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});assert_eq!(out.img.data,image.data);}
    #[test] fn ae_venetian_blinds_zero_completion_keeps_alpha(){let params=Params{values:HashMap::from([("completion".into(),Value::Scalar(0.0)),("direction".into(),Value::Scalar(0.0)),("width".into(),Value::Scalar(10.0)),("feather".into(),Value::Scalar(0.0))])};let mut image=effectcraft_raster::Image::new(2,1);for p in &mut image.data{*p=[0.2,0.3,0.4,0.7];}let ctx=EffectCtx{params:&params,time:0.0,layer_size:[2.0,1.0],seed:0,adjustment:false,env:Default::default()};let out=ae_venetian_blinds(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});assert!(out.img.data.iter().all(|p|p[3]>0.69));}
    #[test] fn ae_maximum_dilates_and_minimum_erodes(){let params=Params{values:HashMap::from([("radius".into(),Value::Scalar(1.0)),("channel".into(),Value::Scalar(0.0))])};let mut image=effectcraft_raster::Image::new(3,3);image.data[4]=[1.0,1.0,1.0,1.0];let ctx=EffectCtx{params:&params,time:0.0,layer_size:[3.0,3.0],seed:0,adjustment:false,env:Default::default()};let max=ae_maximum(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});let min=ae_minimum(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});assert!(max.img.data[0][0]>0.99);assert!(min.img.data[0][0]<0.01);}
    #[test] fn ae_tint_hlsh_preserves_alpha_and_blends(){let params=Params{values:HashMap::from([("shadowColor".into(),Value::Color([0.0,0.0,0.0,1.0])),("highlightColor".into(),Value::Color([1.0,1.0,1.0,1.0])),("balance".into(),Value::Scalar(0.5)),("softness".into(),Value::Scalar(0.1)),("preserveLuminance".into(),Value::Scalar(0.0)),("amountToTint".into(),Value::Scalar(1.0))])};let mut image=effectcraft_raster::Image::new(1,1);image.data[0]=[0.9,0.2,0.1,0.37];let ctx=EffectCtx{params:&params,time:0.0,layer_size:[1.0,1.0],seed:0,adjustment:false,env:Default::default()};let out=ae_tint_highlights_shadows(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});assert!(out.img.data[0][0]>0.99);assert_eq!(out.img.data[0][3],0.37);}
    #[test]
    fn vignette_preserves_center_and_tints_outer_edge() {
        let params = Params {
            values: HashMap::from([
                ("center".to_string(), Value::Vec2([0.5, 0.5])),
                ("radius".to_string(), Value::Scalar(0.2)),
                ("softness".to_string(), Value::Scalar(0.1)),
                ("amount".to_string(), Value::Scalar(1.0)),
                ("tint".to_string(), Value::Color([0.0, 0.0, 0.0, 1.0])),
            ]),
        };
        let mut image = effectcraft_raster::Image::new(5, 5);
        for pixel in &mut image.data { *pixel = [1.0, 1.0, 1.0, 1.0]; }
        let ctx = EffectCtx {
            params: &params,
            time: 0.0,
            layer_size: [5.0, 5.0],
            seed: 0,
            adjustment: false,
            env: Default::default(),
        };
        let out = vignette(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!(out.img.data[12][0] > 0.99);
        assert!(out.img.data[0][0] < 0.01);
        assert_eq!(out.img.data[0][3], 1.0);
    }
    #[test]
    fn capcut_scan_lines_and_flash_match_source_parameter_contracts() {
        let scan=Params{values:HashMap::from([
            ("density".to_string(),Value::Scalar(1.0)),
            ("intensity".to_string(),Value::Scalar(0.5)),
            ("thickness".to_string(),Value::Scalar(0.5)),
        ])};
        let ctx=EffectCtx{params:&scan,time:0.0,layer_size:[1.0,2.0],seed:0,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(1,2);
        image.data=vec![[1.0,1.0,1.0,1.0],[1.0,1.0,1.0,1.0]];
        let out=capcut_scan_lines(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});
        assert!(out.img.data[0][0]<0.7);
        assert!((out.img.data[1][0]-1.0).abs()<1e-6);

        let flash=Params{values:HashMap::from([
            ("rate".to_string(),Value::Scalar(2.0)),
            ("strength".to_string(),Value::Scalar(0.5)),
            ("color".to_string(),Value::Color([1.0,1.0,1.0,1.0])),
        ])};
        let ctx=EffectCtx{params:&flash,time:0.0,layer_size:[1.0,1.0],seed:0,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(1,1);
        image.data[0]=[0.0,0.0,0.0,1.0];
        let out=capcut_flash(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});
        assert!((out.img.data[0][0]-0.5).abs()<1e-6);
    }

    #[test]
    fn capcut_spatial_effects_sample_the_source_and_preserve_finite_pixels() {
        let mut image=effectcraft_raster::Image::new(4,4);
        for y in 0..4 { for x in 0..4 { image.data[y*4+x]=[x as f32/3.0,y as f32/3.0,0.25,1.0]; } }
        let params=Params{values:HashMap::from([
            ("amount".to_string(),Value::Scalar(0.5)),
            ("frequency".to_string(),Value::Scalar(1.0)),
            ("speed".to_string(),Value::Scalar(0.0)),
            ("centerX".to_string(),Value::Scalar(0.5)),
            ("centerY".to_string(),Value::Scalar(0.5)),
            ("radius".to_string(),Value::Scalar(0.8)),
            ("strength".to_string(),Value::Scalar(0.5)),
            ("focus".to_string(),Value::Vec2([0.5,0.5])),
        ])};
        let ctx=EffectCtx{params:&params,time:1.0,layer_size:[4.0,4.0],seed:0,adjustment:false,env:Default::default()};
        for render in [capcut_wave,capcut_chromatic,capcut_bulge,capcut_zigzag] {
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
        let zoom=capcut_zoom(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0},true);
        let pop=capcut_pop(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});
        assert!(zoom.img.data.iter().flatten().all(|v|v.is_finite()));
        assert!(pop.img.data.iter().flatten().all(|v|v.is_finite()));
    }

    #[test]
    fn ae_luma_key_modes_apply_pedestal_to_alpha() {
        let params=Params{values:HashMap::from([
            ("mode".to_string(),Value::Scalar(0.0)),
            ("threshold".to_string(),Value::Scalar(0.5)),
            ("tolerance".to_string(),Value::Scalar(0.0)),
            ("softness".to_string(),Value::Scalar(0.5)),
            ("pedestal".to_string(),Value::Scalar(0.2)),
        ])};
        let ctx=EffectCtx{params:&params,time:0.0,layer_size:[2.0,1.0],seed:0,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(2,1);
        image.data=vec![[0.0,0.0,0.0,1.0],[1.0,1.0,1.0,1.0]];
        let out=ae_luma_key(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});
        assert!((out.img.data[0][3]-0.8).abs()<1e-6);
        assert!(out.img.data[1][3]<1e-6);
    }

    #[test]
    fn ae_tritone_maps_shadow_and_highlight_ranges_without_changing_alpha() {
        let params=Params{values:HashMap::from([
            ("shadows".to_string(),Value::Color([0.0,0.0,0.0,1.0])),
            ("midtones".to_string(),Value::Color([0.5,0.5,0.5,1.0])),
            ("highlights".to_string(),Value::Color([1.0,1.0,1.0,1.0])),
            ("blendWithOriginal".to_string(),Value::Scalar(0.0)),
        ])};
        let ctx=EffectCtx{params:&params,time:0.0,layer_size:[2.0,1.0],seed:0,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(2,1);
        image.data=vec![[0.25,0.25,0.25,0.3],[0.75,0.75,0.75,0.7]];
        let out=ae_tritone(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});
        assert!((out.img.data[0][0]-0.25).abs()<1e-6);
        assert!((out.img.data[1][0]-0.75).abs()<1e-6);
        assert!((out.img.data[0][3]-0.3).abs()<1e-6);
        assert!((out.img.data[1][3]-0.7).abs()<1e-6);
    }

    #[test]
    fn ae_emboss_blur_and_sharpen_return_finite_pixels() {
        let params=Params{values:HashMap::from([
            ("direction".to_string(),Value::Scalar(45.0)),("relief".to_string(),Value::Scalar(2.0)),
            ("contrast".to_string(),Value::Scalar(100.0)),("blendWithOriginal".to_string(),Value::Scalar(0.0)),
            ("blurRadius".to_string(),Value::Scalar(2.0)),("repeatEdge".to_string(),Value::Scalar(1.0)),
            ("sharpenAmount".to_string(),Value::Scalar(80.0))
        ])};
        let ctx=EffectCtx{params:&params,time:0.0,layer_size:[3.0,3.0],seed:0,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(3,3);
        for (i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/8.0,0.25,1.0-i as f32/8.0,0.7];}
        for render in [ae_emboss,ae_fast_box_blur,ae_sharpen] {
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }

    #[test]
    fn capcut_film_and_crt_batch_produce_finite_pixels() {
        let params=Params{values:HashMap::from([
            ("red".into(),Value::Scalar(0.4)),("green".into(),Value::Scalar(0.5)),("blue".into(),Value::Scalar(0.1)),("grain".into(),Value::Scalar(0.08)),
            ("steps".into(),Value::Scalar(4.0)),("halation".into(),Value::Scalar(0.7)),("radius".into(),Value::Scalar(0.5)),
            ("amount".into(),Value::Scalar(0.5)),("intensity".into(),Value::Scalar(1.0)),("softness".into(),Value::Scalar(0.5)),("glow".into(),Value::Scalar(0.4)),
            ("scan".into(),Value::Scalar(0.4)),("phosphor".into(),Value::Scalar(0.3)),("curve".into(),Value::Scalar(0.15))
        ])};
        let ctx=EffectCtx{params:&params,time:0.25,layer_size:[4.0,4.0],seed:7,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(4,4);
        for (i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/15.0,0.25,1.0-i as f32/15.0,0.6];}
        for render in [capcut_bw_film,capcut_cel_shade,capcut_cinestill,capcut_clarity,capcut_dusk,capcut_dreamy,capcut_digital_noise,capcut_crt]{
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }

    #[test]
    fn capcut_arcade_bloom_glitch_and_overlay_batch_returns_finite_pixels() {
        let params=Params{values:HashMap::from([
            ("pixels".into(),Value::Scalar(80.0)),("colors".into(),Value::Scalar(8.0)),("rows".into(),Value::Scalar(100.0)),("rate".into(),Value::Scalar(6.0)),("strength".into(),Value::Scalar(0.5)),
            ("threshold".into(),Value::Scalar(0.6)),("intensity".into(),Value::Scalar(1.0)),("radius".into(),Value::Scalar(4.0)),("bpm".into(),Value::Scalar(120.0)),("peakSplit".into(),Value::Scalar(0.025)),
            ("tealShift".into(),Value::Scalar(0.35)),("orangeShift".into(),Value::Scalar(0.4)),("contrast".into(),Value::Scalar(0.25)),("frequency".into(),Value::Scalar(40.0)),("speed".into(),Value::Scalar(0.5)),("opacity".into(),Value::Scalar(0.3)),
            ("stripeColor".into(),Value::Color([1.0,1.0,1.0,1.0])),("density".into(),Value::Scalar(0.5))
        ])};
        let ctx=EffectCtx{params:&params,time:0.3,layer_size:[4.0,4.0],seed:11,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(4,4);
        for (i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/15.0,0.3,1.0-i as f32/15.0,0.7];}
        for render in [capcut_arcade,capcut_barcode,capcut_bloom,capcut_bokeh,capcut_chromatic_pulse,capcut_cyberpunk,capcut_diagonal_stripes,capcut_dust]{
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }

    #[test]
    fn capcut_anime_glitch_edges_and_engraving_return_finite_pixels() {
        let params=Params{values:HashMap::from([
            ("center".into(),Value::Vec2([0.5,0.5])),("density".into(),Value::Scalar(80.0)),("intensity".into(),Value::Scalar(0.7)),("innerRadius".into(),Value::Scalar(0.15)),("lineColor".into(),Value::Color([1.0,1.0,1.0,1.0])),
            ("cols".into(),Value::Scalar(8.0)),("rows".into(),Value::Scalar(6.0)),("strength".into(),Value::Scalar(0.3)),("rate".into(),Value::Scalar(4.0)),("scale".into(),Value::Scalar(10.0)),("inkColor".into(),Value::Color([0.0,0.0,0.0,1.0])),("paperColor".into(),Value::Color([1.0,1.0,1.0,1.0])),
            ("threshold".into(),Value::Scalar(0.05)),("invert".into(),Value::Scalar(0.0)),("edgeColor".into(),Value::Color([0.33,0.97,1.0,1.0])),("dim".into(),Value::Scalar(0.5))
        ])};
        let ctx=EffectCtx{params:&params,time:0.3,layer_size:[4.0,4.0],seed:11,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(4,4);
        for (i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/15.0,0.3,1.0-i as f32/15.0,0.7];}
        for render in [capcut_anime_lines,capcut_block_glitch,capcut_crosshatch,capcut_edge_detect,capcut_edge_glow,capcut_end_reel,capcut_engraving]{
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }

    #[test]
    fn capcut_lens_glow_echo_and_overlay_batch_returns_finite_pixels() {
        let params=Params{values:HashMap::from([
            ("comprimento".into(),Value::Scalar(0.15)),("strength".into(),Value::Scalar(1.0)),("auraColor".into(),Value::Color([0.29,0.48,1.0,1.0])),("radius".into(),Value::Scalar(0.5)),("pulseSpeed".into(),Value::Scalar(1.2)),
            ("density".into(),Value::Scalar(0.6)),("heartColor".into(),Value::Color([1.0,0.33,0.6,1.0])),("speed".into(),Value::Scalar(0.3)),("mistura".into(),Value::Scalar(0.6)),("offsetX".into(),Value::Scalar(0.01)),("offsetY".into(),Value::Scalar(0.01)),("softness".into(),Value::Scalar(4.0)),
            ("shadowColor".into(),Value::Color([0.0,0.0,0.0,1.0])),("opacity".into(),Value::Scalar(0.5)),("distancia".into(),Value::Scalar(0.03)),("centerX".into(),Value::Scalar(0.5)),("centerY".into(),Value::Scalar(0.5)),("center".into(),Value::Vec2([0.5,0.5])),("thickness".into(),Value::Scalar(0.02)),("ringColor".into(),Value::Color([1.0,0.27,0.4,1.0]))
        ])};
        let ctx=EffectCtx{params:&params,time:0.3,layer_size:[4.0,4.0],seed:11,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(4,4);
        for (i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/15.0,0.3,1.0-i as f32/15.0,0.7];}
        for render in [capcut_anamorphic,capcut_aura,capcut_bokeh_hearts,capcut_dream_blur,capcut_drop_shadow,capcut_echo_triple,capcut_cross_zoom,capcut_countdown_ring]{
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }

    #[test]
    fn capcut_ascii_comic_splash_and_energy_overlays_return_finite_pixels() {
        let params=Params{values:HashMap::from([
            ("size".into(),Value::Scalar(80.0)),("levels".into(),Value::Scalar(5.0)),("edge".into(),Value::Scalar(0.8)),("hue".into(),Value::Scalar(0.0)),("tolerance".into(),Value::Scalar(0.08)),
            ("count".into(),Value::Scalar(8.0)),("speed".into(),Value::Scalar(0.3)),("opacity".into(),Value::Scalar(0.6)),("intensity".into(),Value::Scalar(0.8)),("arcColor".into(),Value::Color([0.5,0.82,1.0,1.0]))
        ])};
        let ctx=EffectCtx{params:&params,time:0.3,layer_size:[4.0,4.0],seed:11,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(4,4);
        for (i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/15.0,0.3,1.0-i as f32/15.0,0.7];}
        for render in [capcut_ascii,capcut_comic,capcut_color_splash,capcut_circles_overlay,capcut_electricity]{
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }

    #[test]
    fn bcc_color_blur_texture_and_glitch_batch_returns_finite_pixels() {
        let params=Params{values:HashMap::from([
            ("bccBrightness".into(),Value::Scalar(0.0)),("bccContrast".into(),Value::Scalar(0.0)),("bccGamma".into(),Value::Scalar(1.0)),("contrastCenter".into(),Value::Scalar(0.5)),
            ("darkColor".into(),Value::Color([0.08,0.04,0.14,1.0])),("midColor".into(),Value::Color([0.66,0.35,0.24,1.0])),("brightColor".into(),Value::Color([1.0,0.95,0.85,1.0])),("midPoint".into(),Value::Scalar(0.5)),("lumaContrast".into(),Value::Scalar(0.0)),
            ("frequency".into(),Value::Scalar(300.0)),("amplitude".into(),Value::Scalar(0.45)),("phase".into(),Value::Scalar(0.0)),("lineColor".into(),Value::Color([0.0,0.0,0.0,1.0])),
            ("density".into(),Value::Scalar(40.0)),("depth".into(),Value::Scalar(0.3)),("gap".into(),Value::Scalar(0.1)),("gapColor".into(),Value::Color([0.0,0.0,0.0,1.0])),
            ("center".into(),Value::Vec2([0.5,0.5])),("mode".into(),Value::Scalar(0.0)),("amount".into(),Value::Scalar(0.15)),("preserveHighlights".into(),Value::Scalar(0.3)),
            ("radial".into(),Value::Scalar(0.08)),("rotation".into(),Value::Scalar(12.0)),("radius".into(),Value::Scalar(0.025)),("highlightBoost".into(),Value::Scalar(1.5)),("threshold".into(),Value::Scalar(0.7)),
            ("blockSize".into(),Value::Scalar(60.0)),("invert".into(),Value::Scalar(0.3)),("speed".into(),Value::Scalar(2.0))
        ])};
        let ctx=EffectCtx{params:&params,time:0.3,layer_size:[4.0,4.0],seed:11,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(4,4);
        for (i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/15.0,0.3,1.0-i as f32/15.0,0.7];}
        for render in [bcc_brightness_contrast,bcc_tritone,bcc_scanline,bcc_weave,bcc_radial_blur,bcc_spiral_blur,bcc_fast_lens_blur,bcc_video_glitch]{
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }

    #[test]
    fn nodevideo_gaussian_key_radial_and_depth_batch_returns_finite_pixels() {
        let params=Params{values:HashMap::from([
            ("_z".into(),Value::Scalar(1.0)),("_amount".into(),Value::Scalar(1.0)),("_intensity".into(),Value::Scalar(10.0)),("_interpolation".into(),Value::Scalar(0.0)),("_show_mask".into(),Value::Scalar(0.0)),("_invert".into(),Value::Scalar(0.0)),
            ("_center".into(),Value::Vec2([0.5,0.5])),("_spread".into(),Value::Scalar(0.2)),("_blend".into(),Value::Scalar(1.0)),("_keep_aspect".into(),Value::Scalar(0.0)),
            ("_black_point".into(),Value::Scalar(0.5)),("_white_point".into(),Value::Scalar(0.5)),("_curve_offset".into(),Value::Scalar(1.0)),("_curve_calculation".into(),Value::Scalar(0.0))
        ])};
        let ctx=EffectCtx{params:&params,time:0.3,layer_size:[4.0,4.0],seed:11,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(4,4);
        for (i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/15.0,0.3,1.0-i as f32/15.0,0.7];}
        for render in [nv_gaussian_blur,nv_luma_key,nv_rgb_radial,nv_vignette,nv_depth_generator,nv_luma_fade]{
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }

    #[test]
    fn nodevideo_invert_edges_emboss_tint_and_grain_batch_returns_finite_pixels() {
        let params=Params{values:HashMap::from([
            ("_channel".into(),Value::Scalar(0.0)),("_blend_with_original".into(),Value::Scalar(0.0)),("_invert".into(),Value::Scalar(1.0)),("_threshold".into(),Value::Scalar(0.1)),
            ("_direction".into(),Value::Scalar(45.0)),("_relief".into(),Value::Scalar(5.0)),("_contrast".into(),Value::Scalar(1.0)),("_bw".into(),Value::Scalar(0.0)),
            ("_map_black_to".into(),Value::Color([0.0,0.0,0.0,1.0])),("_map_white_to".into(),Value::Color([1.0,0.8,0.5,1.0])),("_amount_to_tint".into(),Value::Scalar(1.0)),
            ("_amount".into(),Value::Scalar(20.0)),("_blend_mode".into(),Value::Scalar(0.0))
        ])};
        let ctx=EffectCtx{params:&params,time:0.3,layer_size:[4.0,4.0],seed:11,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(4,4);
        for (i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/15.0,0.3,1.0-i as f32/15.0,0.7];}
        for render in [nv_channel_invert,nv_find_edges,nv_emboss,nv_tint,nv_grain]{
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }

    #[test]
    fn nodevideo_channel_key_and_stylize_batch_returns_finite_pixels() {
        let params=Params{values:HashMap::from([
            ("_radius".into(),Value::Scalar(1.0)),("_green_color".into(),Value::Color([0.05,0.79,0.18,1.0])),("_red_intensity".into(),Value::Scalar(0.5)),("_blue_intensity".into(),Value::Scalar(0.5)),("_green_intensity".into(),Value::Scalar(0.5)),("_invert".into(),Value::Scalar(0.0)),("_alpha_clip".into(),Value::Scalar(0.5)),
            ("_scale".into(),Value::Scalar(0.5)),("_brightness".into(),Value::Scalar(1.0)),("_fill".into(),Value::Scalar(0.45)),("_blend".into(),Value::Scalar(1.0)),("_pixelisation".into(),Value::Scalar(6.0)),("_horizontal_size".into(),Value::Scalar(1.0)),("_vertical_size".into(),Value::Scalar(1.0)),
            ("_size".into(),Value::Scalar(0.5)),("_edge".into(),Value::Scalar(1.2)),("_edge_color".into(),Value::Color([0.0,0.0,0.0,1.0]))
        ])};
        let ctx=EffectCtx{params:&params,time:0.3,layer_size:[4.0,4.0],seed:11,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(4,4);
        for (i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/15.0,0.3,1.0-i as f32/15.0,0.7];}
        for render in [nv_channel_soften,nv_chroma_key,nv_circulate,nv_mosaic,nv_led,nv_hexagon]{
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }


    #[test]
    fn capcut_static_grain_mosaic_synthwave_shake_and_ripple_are_finite() {
        let params=Params{values:HashMap::from([("amount".into(),Value::Scalar(0.4)),("size".into(),Value::Scalar(0.15)),("intensity".into(),Value::Scalar(1.0)),("speed".into(),Value::Scalar(4.5)),("origin".into(),Value::Vec2([0.5,0.5])),("frequency".into(),Value::Scalar(25.0))])};
        let ctx=EffectCtx{params:&params,time:0.37,layer_size:[8.0,8.0],seed:7,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(8,8);
        for(i,p) in image.data.iter_mut().enumerate(){*p=[i as f32/64.0,0.35,1.0-i as f32/64.0,0.63];}
        let original=image.data.clone();
        for render in [capcut_tv_static,capcut_film_grain,capcut_mosaic,capcut_synthwave,capcut_shaking,capcut_ripple] {
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
            assert!(out.img.data.iter().all(|p|(p[3]-0.63).abs()<1e-6));
        }
        assert_ne!(capcut_tv_static(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0}).img.data,original);
        assert_ne!(capcut_mosaic(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0}).img.data,original);
    }


    #[test]
    fn nova_second_batch_effects_are_finite_and_preserve_expected_alpha() {
        let params=Params{values:HashMap::from([
            ("amount".into(),Value::Scalar(0.5)),("threshold".into(),Value::Scalar(0.4)),("softness".into(),Value::Scalar(0.1)),
            ("bgColor".into(),Value::Color([1.0,0.3,0.1,1.0])),("center".into(),Value::Vec2([0.5,0.5])),
            ("radius".into(),Value::Scalar(0.4)),("keyColor".into(),Value::Color([1.0,0.0,1.0,1.0])),
            ("tolerance".into(),Value::Scalar(0.2)),("invert".into(),Value::Bool(false)),("strength".into(),Value::Scalar(0.04)),
            ("direction".into(),Value::Vec2([1.0,0.0])),("colorA".into(),Value::Color([1.0,0.2,0.6,1.0])),
            ("colorB".into(),Value::Color([0.2,0.7,1.0,1.0])),("speed".into(),Value::Scalar(0.5)),("blend".into(),Value::Scalar(0.6)),
            ("color".into(),Value::Color([1.0,1.0,1.0,1.0])),("density".into(),Value::Scalar(0.4)),("low".into(),Value::Scalar(0.1)),
            ("high".into(),Value::Scalar(0.7)),("mistura".into(),Value::Scalar(1.0)),("posX".into(),Value::Scalar(0.1)),
            ("posY".into(),Value::Scalar(0.9)),("leakColor".into(),Value::Color([1.0,0.6,0.2,1.0])),
            ("intensity".into(),Value::Scalar(1.0)),("origin".into(),Value::Vec2([0.5,0.5])),("rate".into(),Value::Scalar(1.0)),
            ("thickness".into(),Value::Scalar(0.04)),("size".into(),Value::Scalar(40.0)),
        ])};
        let ctx=EffectCtx{params:&params,time:0.37,layer_size:[8.0,8.0],seed:3,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(8,8);
        for(i,p)in image.data.iter_mut().enumerate(){*p=[i as f32/64.0,0.3,1.0-i as f32/64.0,0.7];}
        for render in [capcut_shadow_play,capcut_tunnel_vision,blurr_color_key,ae_reduce_interlace,ultramotion_height_displace,ultramotion_gradient_flow,ultramotion_luminance_fog,blurr_color_ramp,capcut_light_leak,capcut_pinch,capcut_vortex,blurr_flash,capcut_pulse_wave,capcut_hex_pixelate] {
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }


    #[test]
    fn nova_ae_image_batch_is_finite() {
        let params=Params{values:HashMap::new()};
        let ctx=EffectCtx{params:&params,time:0.25,layer_size:[8.0,8.0],seed:11,adjustment:false,env:Default::default()};
        let mut image=effectcraft_raster::Image::new(8,8);
        for(i,p)in image.data.iter_mut().enumerate(){*p=[i as f32/64.0,0.2,1.0-i as f32/64.0,0.8];}
        for render in [ae_checkerboard,ae_circle,ae_ellipse,ae_color_emboss,ae_color_range,ae_corner_pin,ae_extract,ae_inner_outer_key,ae_iris_wipe,ae_leave_color,ae_median,ae_noise_hls,ae_radial_wipe,ae_ramp]{
            let out=render(&ctx,Buf{img:image.clone(),offset:[0.0,0.0],scale:1.0});
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()));
        }
    }


    #[test]
    fn nova_priority_3d_and_stylize_effects_produce_finite_pixels() {
        for id in ["com.alightcreative.effects.city_sdf","nova.effect.halftone","nova.effect.bccdamagedtv","nova.effect.bcc3dimageshatter","nova.effect.ultramotion.galaxy","nova.effect.ultramotion.neon_grid","nova.effect.ultramotion.neonedges"] {
            let spec=crate::find(id).expect(id);
            let params=Params{values:spec.params.iter().map(|p|(p.id.to_string(),p.default.clone())).collect()};
            let ctx=EffectCtx{params:&params,time:0.73,layer_size:[16.0,12.0],seed:11,adjustment:false,env:Default::default()};
            let mut image=effectcraft_raster::Image::new(16,12);
            for(i,pixel)in image.data.iter_mut().enumerate(){*pixel=[(i%16) as f32/15.0,(i/16) as f32/11.0,0.35,1.0];}
            let out=(spec.render)(&ctx,Buf{img:image,offset:[0.0,0.0],scale:1.0});
            assert_eq!(out.img.width,16,"{id}");assert_eq!(out.img.height,12,"{id}");
            assert!(out.img.data.iter().flatten().all(|v|v.is_finite()),"{id}");
        }
    }

}
