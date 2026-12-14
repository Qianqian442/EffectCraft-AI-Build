//! Additional clean-room, single-image-stage stylization effects ported from the Nova archive.

use effectcraft_keyframe::Value;
use effectcraft_project::ParamUi;

use crate::{Buf, EffectCtx, EffectSpec, col, num, p, slider};

const CRYSTALLIZE_ID: &str = "nova.effect.crystallize";
const DOT_MATRIX_ID: &str = "nova.effect.dotmatrix";
const CRT_ID: &str = "nova.effect.crt";

#[inline]
fn fract(value: f64) -> f64 {
    value - value.floor()
}

#[inline]
fn smoothstep(edge0: f64, edge1: f64, value: f64) -> f64 {
    if (edge1 - edge0).abs() < 1e-9 {
        return if value < edge0 { 0.0 } else { 1.0 };
    }
    let t = ((value - edge0) / (edge1 - edge0)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

#[inline]
fn hash22(x: f64, y: f64) -> [f64; 2] {
    let n = (x * 41.0 + y * 289.0).sin();
    [fract(262_144.0 * n), fract(32_768.0 * n)]
}

fn sample_bilinear(image: &[[f32; 4]], width: usize, height: usize, x: f64, y: f64) -> [f32; 4] {
    if width == 0 || height == 0 || image.len() != width.saturating_mul(height) {
        return [0.0; 4];
    }
    let x = x.clamp(0.0, width.saturating_sub(1) as f64);
    let y = y.clamp(0.0, height.saturating_sub(1) as f64);
    let x0 = x.floor() as usize;
    let y0 = y.floor() as usize;
    let x1 = (x0 + 1).min(width - 1);
    let y1 = (y0 + 1).min(height - 1);
    let fx = (x - x0 as f64) as f32;
    let fy = (y - y0 as f64) as f32;
    let a = image[y0 * width + x0];
    let b = image[y0 * width + x1];
    let c = image[y1 * width + x0];
    let d = image[y1 * width + x1];
    let mut out = [0.0; 4];
    for channel in 0..4 {
        let top = a[channel] * (1.0 - fx) + b[channel] * fx;
        let bottom = c[channel] * (1.0 - fx) + d[channel] * fx;
        out[channel] = top * (1.0 - fy) + bottom * fy;
    }
    out
}

fn sample_layer(
    image: &[[f32; 4]],
    width: usize,
    height: usize,
    layer_w: f64,
    layer_h: f64,
    scale: f64,
    offset: [f64; 2],
    u: f64,
    v: f64,
) -> [f32; 4] {
    let x = u * layer_w * scale + offset[0] - 0.5;
    let y = v * layer_h * scale + offset[1] - 0.5;
    sample_bilinear(image, width, height, x, y)
}

fn crystallize(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) {
        return buf;
    }
    let layer_w = ctx.layer_size[0].max(1.0);
    let layer_h = ctx.layer_size[1].max(1.0);
    let scale = if buf.scale.is_finite() && buf.scale > 0.0 { buf.scale } else { 1.0 };
    let cell_size = ctx.params.f("cellSize").clamp(4.0, 200.0) * scale;
    let irregularity = ctx.params.f("irregularity").clamp(0.0, 1.0);
    let edge_width = ctx.params.f("edgeWidth").clamp(0.0, 0.4);
    let edge_color = ctx.params.color("edgeColor");
    let original = buf.img.data.clone();
    for y in 0..height {
        let layer_y = (y as f64 + 0.5 - buf.offset[1]) / scale;
        let v = layer_y / layer_h;
        for x in 0..width {
            let layer_x = (x as f64 + 0.5 - buf.offset[0]) / scale;
            let u = layer_x / layer_w;
            let grid_x = layer_x / cell_size;
            let grid_y = layer_y / cell_size;
            let cell_x = grid_x.floor();
            let cell_y = grid_y.floor();
            let local_x = fract(grid_x);
            let local_y = fract(grid_y);
            let mut best_distance = 8.0f64;
            let mut second_distance = 8.0f64;
            let mut best_x = 0.5;
            let mut best_y = 0.5;
            for oy in -1..=1 {
                for ox in -1..=1 {
                    let nx = ox as f64;
                    let ny = oy as f64;
                    let random = hash22(cell_x + nx, cell_y + ny);
                    let seed_x = nx + 0.5 + (random[0] - 0.5) * irregularity;
                    let seed_y = ny + 0.5 + (random[1] - 0.5) * irregularity;
                    let dx = seed_x - local_x;
                    let dy = seed_y - local_y;
                    let distance = dx.hypot(dy);
                    if distance < best_distance {
                        second_distance = best_distance;
                        best_distance = distance;
                        best_x = seed_x;
                        best_y = seed_y;
                    } else if distance < second_distance {
                        second_distance = distance;
                    }
                }
            }
            let center_u = ((cell_x + best_x) * cell_size / layer_w).clamp(0.0, 1.0);
            let center_v = ((cell_y + best_y) * cell_size / layer_h).clamp(0.0, 1.0);
            let mut pixel = sample_layer(
                &original, width, height, layer_w, layer_h, scale, buf.offset, center_u, center_v,
            );
            if edge_width > 0.0 {
                let border = smoothstep(0.0, edge_width, second_distance - best_distance) as f32;
                for channel in 0..3 {
                    pixel[channel] = edge_color[channel] * (1.0 - border) + pixel[channel] * border;
                }
            }
            buf.img.data[y * width + x] = pixel;
        }
    }
    buf
}

fn dot_matrix(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) {
        return buf;
    }
    let layer_w = ctx.layer_size[0].max(1.0);
    let layer_h = ctx.layer_size[1].max(1.0);
    let scale = if buf.scale.is_finite() && buf.scale > 0.0 { buf.scale } else { 1.0 };
    let led_size = ctx.params.f("ledSize").clamp(3.0, 80.0);
    let gap = ctx.params.f("gap").clamp(0.0, 0.8);
    let glow = ctx.params.f("glowF").clamp(0.0, 2.0);
    let rgb_subpixels = ctx.params.b("rgbSubpixels");
    let round_leds = ctx.params.b("roundLeds");
    let panel = ctx.params.color("panelColor");
    let grid_x = layer_w / led_size;
    let grid_y = layer_h / led_size;
    let original = buf.img.data.clone();
    for y in 0..height {
        let layer_y = (y as f64 + 0.5 - buf.offset[1]) / scale;
        let v = layer_y / layer_h;
        for x in 0..width {
            let layer_x = (x as f64 + 0.5 - buf.offset[0]) / scale;
            let u = layer_x / layer_w;
            let cell_x = (u * grid_x).floor();
            let cell_y = (v * grid_y).floor();
            let local_x = fract(u * grid_x);
            let local_y = fract(v * grid_y);
            let sample_u = ((cell_x + 0.5) / grid_x).clamp(0.0, 1.0);
            let sample_v = ((cell_y + 0.5) / grid_y).clamp(0.0, 1.0);
            let source = sample_layer(
                &original, width, height, layer_w, layer_h, scale, buf.offset, sample_u, sample_v,
            );
            let mut emitted = [source[0], source[1], source[2]];
            if rgb_subpixels {
                let third = (local_x * 3.0).floor() as i32;
                for channel in 0..3 {
                    emitted[channel] = if channel as i32 == third { emitted[channel] * 3.0 } else { 0.0 };
                }
            }
            let dx = (local_x - 0.5).abs() * 2.0;
            let dy = (local_y - 0.5).abs() * 2.0;
            let distance = if round_leds { dx.hypot(dy) } else { dx.max(dy) };
            let mut lit = 1.0 - smoothstep(1.0 - gap - 0.08, 1.0 - gap, distance);
            let luminance = source[0] as f64 * 0.299 + source[1] as f64 * 0.587 + source[2] as f64 * 0.114;
            lit = (lit + luminance * glow * (1.0 - lit)).clamp(0.0, 1.0);
            let lit = lit as f32;
            let mut output = [0.0; 4];
            for channel in 0..3 {
                output[channel] = panel[channel] * (1.0 - lit) + emitted[channel].clamp(0.0, 1.0) * lit;
            }
            output[3] = source[3];
            buf.img.data[y * width + x] = output;
        }
    }
    buf
}

fn crt(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) {
        return buf;
    }
    let layer_w = ctx.layer_size[0].max(1.0);
    let layer_h = ctx.layer_size[1].max(1.0);
    let aspect = (layer_w / layer_h).clamp(0.1, 10.0);
    let scale = if buf.scale.is_finite() && buf.scale > 0.0 { buf.scale } else { 1.0 };
    let scanlines = ctx.params.f("scanlines").clamp(20.0, 900.0);
    let scan_depth = ctx.params.f("scanDepth").clamp(0.0, 1.0);
    let curvature = ctx.params.f("curvature").clamp(0.0, 0.6);
    let bleed = ctx.params.f("bleed").clamp(0.0, 10.0) * scale;
    let flicker = ctx.params.f("flicker").clamp(0.0, 0.3);
    let vignette = ctx.params.f("vignette").clamp(0.0, 1.0);
    let flicker_factor = 1.0 - flicker * (0.5 + 0.5 * (ctx.time * 47.0).sin());
    let original = buf.img.data.clone();
    for y in 0..height {
        let layer_y = (y as f64 + 0.5 - buf.offset[1]) / scale;
        for x in 0..width {
            let layer_x = (x as f64 + 0.5 - buf.offset[0]) / scale;
            let mut u = layer_x / layer_w;
            let mut v = layer_y / layer_h;
            let centered_x = u * 2.0 - 1.0;
            let centered_y = v * 2.0 - 1.0;
            let curved_x = centered_x + centered_y * centered_y * centered_x * curvature;
            let curved_y = centered_y + centered_x * centered_x * centered_y * curvature;
            u = curved_x * 0.5 + 0.5;
            v = curved_y * 0.5 + 0.5;
            if u < 0.0 || u > 1.0 || v < 0.0 || v > 1.0 {
                buf.img.data[y * width + x] = [0.0, 0.0, 0.0, 1.0];
                continue;
            }

            let base = sample_layer(&original, width, height, layer_w, layer_h, scale, buf.offset, u, v);
            let red = sample_layer(
                &original, width, height, layer_w, layer_h, scale, buf.offset,
                (u + bleed / layer_w).clamp(0.0, 1.0), v,
            )[0];
            let blue = sample_layer(
                &original, width, height, layer_w, layer_h, scale, buf.offset,
                (u - bleed / layer_w).clamp(0.0, 1.0), v,
            )[2];
            let line = (v * scanlines * std::f64::consts::PI).sin();
            let scan_factor = 1.0 - scan_depth * (0.5 + 0.5 * line) * 0.5;
            let from_x = (u - 0.5) * 2.0 * aspect;
            let from_y = (v - 0.5) * 2.0;
            let distance = from_x.hypot(from_y);
            let vignette_factor = 1.0 - vignette * smoothstep(0.6, 1.6, distance);
            let factor = (scan_factor * flicker_factor * vignette_factor).clamp(0.0, 1.5) as f32;
            buf.img.data[y * width + x] = [
                (red * factor).clamp(0.0, 1.0),
                (base[1] * factor).clamp(0.0, 1.0),
                (blue * factor).clamp(0.0, 1.0),
                base[3],
            ];
        }
    }
    buf
}


const ASCII_ART_ID: &str = "nova.effect.ascii-art";
const POINTILLISM_ID: &str = "nova.effect.pointillism";
const HEXAGONS_ID: &str = "nova.effect.hexagons";
const HOLOGRAM_ID: &str = "nova.effect.hologram";

#[inline]
fn image_luma(pixel: [f32; 4]) -> f64 {
    pixel[0] as f64 * 0.2126 + pixel[1] as f64 * 0.7152 + pixel[2] as f64 * 0.0722
}

fn ascii_art(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) {
        return buf;
    }
    let cell = ctx.params.f("cellSize").clamp(4.0, 32.0) * buf.scale.max(0.01);
    let levels = ctx.params.f("levels").round().clamp(2.0, 8.0);
    let ink = ctx.params.color("inkColor");
    let background = ctx.params.color("bgColor");
    let use_image = ctx.params.f("useImageColor").clamp(0.0, 1.0) as f32;
    let original = buf.img.data.clone();
    let cells_x = width as f64 / cell;
    let cells_y = height as f64 / cell;
    let mut output = vec![[0.0f32; 4]; original.len()];
    for y in 0..height {
        let cy = ((y as f64 + 0.5) / cell).floor();
        let fy = fract((y as f64 + 0.5) / cell) - 0.5;
        for x in 0..width {
            let cx = ((x as f64 + 0.5) / cell).floor();
            let fx = fract((x as f64 + 0.5) / cell) - 0.5;
            let source = sample_bilinear(
                &original, width, height,
                ((cx + 0.5) / cells_x * width as f64).clamp(0.0, width.saturating_sub(1) as f64),
                ((cy + 0.5) / cells_y * height as f64).clamp(0.0, height.saturating_sub(1) as f64),
            );
            let quantized = (image_luma(source) * levels).floor() / (levels - 1.0);
            let radius = quantized.clamp(0.0, 1.0) * 0.5;
            let distance = fx.hypot(fy);
            let mark = 1.0 - smoothstep(radius - 0.05, radius + 0.05, distance);
            let mut ink_color = [0.0f32; 4];
            for channel in 0..3 {
                ink_color[channel] = ink[channel] * (1.0 - use_image) + source[channel] * use_image;
            }
            ink_color[3] = ink[3];
            let mut pixel = [0.0; 4];
            for channel in 0..4 {
                pixel[channel] = background[channel] * (1.0 - mark as f32) + ink_color[channel] * mark as f32;
            }
            output[y * width + x] = pixel;
        }
    }
    buf.img.data = output;
    buf
}

fn pointillism(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) {
        return buf;
    }
    let cell = ctx.params.f("dotSize").clamp(2.0, 40.0) * buf.scale.max(0.01);
    let radius = ctx.params.f("radius").clamp(0.1, 1.2);
    let softness = ctx.params.f("softness").clamp(0.0, 0.5);
    let paper = ctx.params.color("paperColor");
    let paper_alpha = (ctx.params.f("paperAlpha").clamp(0.0, 1.0) * paper[3] as f64) as f32;
    let original = buf.img.data.clone();
    let grid_x = width as f64 / cell;
    let grid_y = height as f64 / cell;
    let mut output = vec![[0.0f32; 4]; original.len()];
    for y in 0..height {
        let gy = (y as f64 + 0.5) / cell;
        let row = gy.floor();
        let fy = fract(gy) - 0.5;
        for x in 0..width {
            let gx = (x as f64 + 0.5) / cell;
            let column = gx.floor();
            let fx = fract(gx) - 0.5;
            let source = sample_bilinear(
                &original, width, height,
                ((column + 0.5) / grid_x * width as f64).clamp(0.0, width.saturating_sub(1) as f64),
                ((row + 0.5) / grid_y * height as f64).clamp(0.0, height.saturating_sub(1) as f64),
            );
            let r = image_luma(source) * radius * 0.5;
            let softness = (softness * 0.25).max(1e-4);
            let point = 1.0 - smoothstep(r - softness, r + softness, fx.hypot(fy));
            let original_pixel = original[y * width + x];
            let mut background = original_pixel;
            for channel in 0..3 {
                background[channel] = original_pixel[channel] * (1.0 - paper_alpha) + paper[channel] * paper_alpha;
            }
            background[3] = original_pixel[3] * (1.0 - paper_alpha) + paper_alpha;
            let mut pixel = [0.0; 4];
            for channel in 0..3 {
                pixel[channel] = background[channel] * (1.0 - point as f32) + source[channel] * point as f32;
            }
            pixel[3] = background[3] * (1.0 - point as f32) + point as f32;
            output[y * width + x] = pixel;
        }
    }
    buf.img.data = output;
    buf
}

fn hexagons(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) {
        return buf;
    }
    let size = (ctx.params.f("cellSize").clamp(6.0, 200.0) * buf.scale.max(0.01)).max(2.0);
    let angle = ctx.params.f("rotation").to_radians();
    let (sin, cos) = angle.sin_cos();
    let edge_width = ctx.params.f("edgeWidth").clamp(0.0, 0.4);
    let edge_color = ctx.params.color("edgeColor");
    let original = buf.img.data.clone();
    let mut output = vec![[0.0f32; 4]; original.len()];
    let half = [width as f64 * 0.5, height as f64 * 0.5];
    let step = [size, size * 3.0f64.sqrt()];
    for y in 0..height {
        for x in 0..width {
            let dx = x as f64 + 0.5 - half[0];
            let dy = y as f64 + 0.5 - half[1];
            let px = cos * dx - sin * dy + half[0];
            let py = sin * dx + cos * dy + half[1];
            let ax = ((px / step[0]).floor() + 0.5) * step[0];
            let ay = ((py / step[1]).floor() + 0.5) * step[1];
            let qx = px - 0.5 * step[0];
            let qy = py - 0.5 * step[1];
            let bx = ((qx / step[0]).floor() + 0.5) * step[0] + 0.5 * step[0];
            let by = ((qy / step[1]).floor() + 0.5) * step[1] + 0.5 * step[1];
            let da = (px - ax).hypot(py - ay);
            let db = (px - bx).hypot(py - by);
            let (cx, cy) = if da < db { (ax, ay) } else { (bx, by) };
            let border = if edge_width > 0.0 {
                smoothstep(0.0, edge_width.max(0.001) * size, (da - db).abs())
            } else { 1.0 };
            let sx = cos * (cx - half[0]) + sin * (cy - half[1]) + half[0];
            let sy = -sin * (cx - half[0]) + cos * (cy - half[1]) + half[1];
            let mut pixel = sample_bilinear(&original, width, height, sx - 0.5, sy - 0.5);
            for channel in 0..3 {
                pixel[channel] = (edge_color[channel] as f64 * (1.0 - border) + pixel[channel] as f64 * border) as f32;
            }
            output[y * width + x] = pixel;
        }
    }
    buf.img.data = output;
    buf
}

fn hologram_hash(value: f64, seed: f64) -> f64 {
    fract((value * 127.1 + seed * 13.7).sin() * 43_758.5453)
}

fn hologram_sobel(image: &[[f32; 4]], width: usize, height: usize, x: f64, y: f64) -> f64 {
    let c = |dx: f64, dy: f64| image_luma(sample_bilinear(image, width, height, x + dx, y + dy));
    let tl = c(-1.0, -1.0);
    let t = c(0.0, -1.0);
    let tr = c(1.0, -1.0);
    let l = c(-1.0, 0.0);
    let r = c(1.0, 0.0);
    let bl = c(-1.0, 1.0);
    let b = c(0.0, 1.0);
    let br = c(1.0, 1.0);
    let gx = -tl - 2.0 * l - bl + tr + 2.0 * r + br;
    let gy = -tl - 2.0 * t - tr + bl + 2.0 * b + br;
    gx.hypot(gy)
}

fn hologram(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) {
        return buf;
    }
    let color = ctx.params.color("hologramColor");
    let scan_density = ctx.params.f("scanlineDensity").clamp(20.0, 800.0);
    let scan_strength = ctx.params.f("scanlineStrength").clamp(0.0, 1.0);
    let flicker_strength = ctx.params.f("flickerStrength").clamp(0.0, 0.6);
    let interference_speed = ctx.params.f("interferenceSpeed").clamp(0.0, 3.0);
    let edge_strength = ctx.params.f("edgeStrength").clamp(0.0, 6.0);
    let darken = ctx.params.f("darken").clamp(0.0, 1.0);
    let seed = ctx.params.f("seed");
    let frame = (ctx.time * 15.0).floor();
    let flicker = 1.0 + (hologram_hash(frame, seed) - 0.5) * flicker_strength * 2.0;
    let original = buf.img.data.clone();
    let mut output = vec![[0.0f32; 4]; original.len()];
    for y in 0..height {
        let v = (y as f64 + 0.5) / height as f64;
        let scanline = 1.0 + (0.5 + 0.5 * (v * scan_density).sin() - 1.0) * scan_strength;
        let interference = (v * 8.0 - ctx.time * interference_speed * 6.0).sin();
        let interference_weight = smoothstep(0.7, 1.0, interference);
        let band = 1.0 + 0.4 * interference_weight;
        for x in 0..width {
            let index = y * width + x;
            let source = original[index];
            let luma = image_luma(source);
            let edge = hologram_sobel(&original, width, height, x as f64, y as f64);
            let factor = scanline * flicker * band;
            let mut out = [0.0; 4];
            for channel in 0..3 {
                let mono = color[channel] as f64 * luma;
                let signal = mono * factor + color[channel] as f64 * edge * edge_strength;
                let background = source[channel] as f64 * (1.0 - darken);
                out[channel] = (background + signal * color[3] as f64).clamp(0.0, 1.0) as f32;
            }
            out[3] = source[3];
            output[index] = out;
        }
    }
    buf.img.data = output;
    buf
}


const NEON_OUTLINE_ID: &str = "nova.effect.neon-outline";
const CROSS_HATCH_ID: &str = "nova.effect.cross-hatch";
const OIL_PAINT_ID: &str = "nova.effect.oil-paint";
const GLITCH_ID: &str = "nova.effect.glitch";
const PIXELATE_ID: &str = "nova.effect.pixelate";
const POSTERIZE_ID: &str = "nova.effect.posterize";

fn sobel_at(image: &[[f32; 4]], width: usize, height: usize, x: f64, y: f64) -> f64 {
    let c = |dx: f64, dy: f64| image_luma(sample_bilinear(image, width, height, x + dx, y + dy));
    let tl = c(-1.0, -1.0);
    let t = c(0.0, -1.0);
    let tr = c(1.0, -1.0);
    let l = c(-1.0, 0.0);
    let r = c(1.0, 0.0);
    let bl = c(-1.0, 1.0);
    let b = c(0.0, 1.0);
    let br = c(1.0, 1.0);
    let gx = -tl - 2.0 * l - bl + tr + 2.0 * r + br;
    let gy = -tl - 2.0 * t - tr + bl + 2.0 * b + br;
    gx.hypot(gy)
}

fn neon_outline(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) { return buf; }
    let tube = ctx.params.color("tubeColor");
    let edge_strength = ctx.params.f("edgeStrength").clamp(0.1, 8.0);
    let radius = (ctx.params.f("haloRadius").clamp(0.0, 40.0) * buf.scale.max(0.01)).round() as isize;
    let halo_strength = ctx.params.f("haloStrength").clamp(0.0, 4.0);
    let darken = ctx.params.f("darken").clamp(0.0, 1.0);
    let original = buf.img.data.clone();
    let mut edges = vec![0.0f32; original.len()];
    for y in 0..height {
        for x in 0..width {
            edges[y * width + x] = (sobel_at(&original, width, height, x as f64, y as f64) * edge_strength).clamp(0.0, 1.0) as f32;
        }
    }
    let mut output = vec![[0.0f32; 4]; original.len()];
    for y in 0..height {
        for x in 0..width {
            let index = y * width + x;
            let edge = edges[index] as f64;
            let mut halo = 0.0;
            if radius > 0 {
                for i in 0..8 {
                    let angle = std::f64::consts::TAU * i as f64 / 8.0;
                    let sx = (x as isize + (angle.cos() * radius as f64).round() as isize).clamp(0, width as isize - 1) as usize;
                    let sy = (y as isize + (angle.sin() * radius as f64).round() as isize).clamp(0, height as isize - 1) as usize;
                    halo += edges[sy * width + sx] as f64;
                }
                halo = (halo / 8.0).clamp(0.0, 1.0) * halo_strength;
            }
            let mut out = [0.0; 4];
            for channel in 0..3 {
                let background = original[index][channel] as f64 * (1.0 - darken);
                out[channel] = (background + tube[channel] as f64 * (edge + halo)).clamp(0.0, 1.0) as f32;
            }
            out[3] = original[index][3];
            output[index] = out;
        }
    }
    buf.img.data = output;
    buf
}

fn cross_hatch(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) { return buf; }
    let paper = ctx.params.color("paperColor");
    let ink = ctx.params.color("inkColor");
    let density = ctx.params.f("density").clamp(10.0, 200.0);
    let thickness = ctx.params.f("thickness").clamp(0.1, 2.0);
    let strength = ctx.params.f("strength").clamp(0.0, 1.0) as f32;
    let original = buf.img.data.clone();
    let mut output = vec![[0.0f32; 4]; original.len()];
    for y in 0..height {
        for x in 0..width {
            let index = y * width + x;
            let source = original[index];
            let luma = image_luma(source);
            let px = x as f64 / width as f64 * (width as f64 / height as f64);
            let py = y as f64 / height as f64;
            let mut hatch = 0.0f64;
            for (threshold, degrees) in [(0.75_f64, 0.0_f64), (0.55_f64, 45.0_f64), (0.35_f64, 90.0_f64), (0.15_f64, 135.0_f64)] {
                if luma < threshold {
                    let angle = degrees.to_radians();
                    let axis = px * angle.cos() - py * angle.sin();
                    let wave = (density * axis).sin();
                    hatch = hatch.max(smoothstep(0.95 - 0.05 * thickness, 1.0, wave));
                }
            }
            let mut out = [0.0; 4];
            for channel in 0..3 {
                let drawing = paper[channel] * (1.0 - hatch as f32) + ink[channel] * hatch as f32;
                out[channel] = source[channel] * (1.0 - strength) + drawing * strength;
            }
            out[3] = source[3];
            output[index] = out;
        }
    }
    buf.img.data = output;
    buf
}

fn quadrant_stats(image: &[[f32; 4]], width: usize, height: usize, cx: isize, cy: isize, radius: f64, ox: isize, oy: isize) -> ([f64; 3], f64) {
    let mut color = [0.0; 3];
    let mut sum = 0.0;
    let mut sum_sq = 0.0;
    let mut count = 0.0;
    for yy in 0..3 {
        for xx in 0..3 {
            let sx = (cx as f64 + (ox + xx) as f64 * radius / 3.0).clamp(0.0, width.saturating_sub(1) as f64);
            let sy = (cy as f64 + (oy + yy) as f64 * radius / 3.0).clamp(0.0, height.saturating_sub(1) as f64);
            let pixel = sample_bilinear(image, width, height, sx, sy);
            for channel in 0..3 { color[channel] += pixel[channel] as f64; }
            let lum = image_luma(pixel);
            sum += lum;
            sum_sq += lum * lum;
            count += 1.0;
        }
    }
    let mean = sum / count;
    (color.map(|c| c / count), (sum_sq / count - mean * mean).max(0.0))
}

fn oil_paint(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) { return buf; }
    let radius = ctx.params.f("radius").clamp(1.0, 12.0) * buf.scale.max(0.01);
    let strength = ctx.params.f("strength").clamp(0.0, 1.0) as f32;
    let original = buf.img.data.clone();
    let mut output = vec![[0.0f32; 4]; original.len()];
    for y in 0..height {
        for x in 0..width {
            let source = original[y * width + x];
            let quadrants = [
                quadrant_stats(&original, width, height, x as isize, y as isize, radius, -3, -3),
                quadrant_stats(&original, width, height, x as isize, y as isize, radius, 1, -3),
                quadrant_stats(&original, width, height, x as isize, y as isize, radius, -3, 1),
                quadrant_stats(&original, width, height, x as isize, y as isize, radius, 1, 1),
            ];
            let selected = quadrants.iter().min_by(|a, b| a.1.total_cmp(&b.1)).map(|q| q.0).unwrap_or([0.0; 3]);
            let mut out = [0.0; 4];
            for channel in 0..3 { out[channel] = source[channel] * (1.0 - strength) + selected[channel] as f32 * strength; }
            out[3] = source[3];
            output[y * width + x] = out;
        }
    }
    buf.img.data = output;
    buf
}

fn glitch_hash(value: f64) -> f64 {
    fract((value * 12.9898).sin() * 43_758.5453)
}

fn digital_glitch(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) { return buf; }
    let amount = ctx.params.f("amount").clamp(0.0, 3.0);
    let rows = ctx.params.f("blockCount").clamp(2.0, 120.0);
    let density = ctx.params.f("density").clamp(0.0, 1.0);
    let rate = ctx.params.f("rate").clamp(0.5, 60.0);
    let separation = ctx.params.f("separation").clamp(0.0, 8.0);
    let tick = (ctx.time * rate).floor();
    let original = buf.img.data.clone();
    let mut output = vec![[0.0f32; 4]; original.len()];
    for y in 0..height {
        let row = ((y as f64 + 0.5) / height as f64 * rows).floor();
        let seed = glitch_hash(row * 1.7 + tick * 17.3);
        let active = if seed >= 1.0 - density { 1.0 } else { 0.0 };
        let shift = (glitch_hash(seed * 7.13) - 0.5) * amount * 0.2 * active;
        let split = separation * 0.004 * active;
        for x in 0..width {
            let u = (x as f64 + 0.5) / width as f64;
            let v = (y as f64 + 0.5) / height as f64;
            let base_x = ((u + shift) * width as f64 - 0.5).clamp(0.0, width.saturating_sub(1) as f64);
            let red = sample_bilinear(&original, width, height, (base_x + split * width as f64).clamp(0.0, width.saturating_sub(1) as f64), v * height as f64 - 0.5);
            let green = sample_bilinear(&original, width, height, base_x, v * height as f64 - 0.5);
            let blue = sample_bilinear(&original, width, height, (base_x - split * width as f64).clamp(0.0, width.saturating_sub(1) as f64), v * height as f64 - 0.5);
            output[y * width + x] = [red[0], green[1], blue[2], green[3]];
        }
    }
    buf.img.data = output;
    buf
}

fn pixelate(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) { return buf; }
    let size = (ctx.params.f("size").round().clamp(2.0, 200.0) * buf.scale.max(0.01)).max(1.0);
    let mode = ctx.params.e("mode").min(2);
    let gap = ctx.params.f("gap").clamp(0.0, 0.5);
    let original = buf.img.data.clone();
    let mut output = vec![[0.0f32; 4]; original.len()];
    let blocks_x = (width as f64 / size).floor().max(1.0);
    let blocks_y = (height as f64 / size).floor().max(1.0);
    for y in 0..height {
        for x in 0..width {
            let uvx = (x as f64 + 0.5) / width as f64;
            let uvy = (y as f64 + 0.5) / height as f64;
            let bx = (uvx * blocks_x).floor();
            let by = (uvy * blocks_y).floor();
            let cx = (bx + 0.5) / blocks_x * width as f64;
            let cy = (by + 0.5) / blocks_y * height as f64;
            let lx = (fract(uvx * blocks_x) - 0.5) * 2.0;
            let ly = (fract(uvy * blocks_y) - 0.5) * 2.0;
            let limit = 1.0 - gap;
            let mask = match mode {
                1 => 1.0 - smoothstep(limit - 0.15, limit, lx.hypot(ly)),
                2 => 1.0 - smoothstep(limit - 0.15, limit, lx.abs() + ly.abs()),
                _ if gap > 0.0 => 1.0 - smoothstep(limit - 0.05, limit, lx.abs().max(ly.abs())),
                _ => 1.0,
            };
            let mut pixel = sample_bilinear(&original, width, height, cx - 0.5, cy - 0.5);
            pixel[3] *= mask as f32;
            output[y * width + x] = pixel;
        }
    }
    buf.img.data = output;
    buf
}

fn posterize(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let levels = ctx.params.f("levels").round().clamp(2.0, 32.0);
    let per_channel = ctx.params.b("perChannel");
    for pixel in &mut buf.img.data {
        let rgb = [pixel[0] as f64, pixel[1] as f64, pixel[2] as f64];
        if per_channel {
            for channel in 0..3 {
                pixel[channel] = ((rgb[channel] * levels).floor() / (levels - 1.0)).clamp(0.0, 1.0) as f32;
            }
        } else {
            let lum = rgb[0] * 0.299 + rgb[1] * 0.587 + rgb[2] * 0.114;
            let stepped = (lum * levels).floor() / (levels - 1.0);
            let factor = if lum > 0.0 { stepped / lum } else { 1.0 };
            for channel in 0..3 {
                pixel[channel] = (rgb[channel] * factor).clamp(0.0, 1.0) as f32;
            }
        }
    }
    buf
}

const PIN_ART_3D_ID: &str = "nova.effect.bccpinart3d";
const HYPERSPACE_3D_ID: &str = "nova.effect.ultramotion.hyperspace_3d";
const ROTATE_3D_ID: &str = "nova.effect.ultramotion.rotate_3d";

fn pin_art_3d(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) { return buf; }
    let layer_w = ctx.layer_size[0].max(1.0);
    let layer_h = ctx.layer_size[1].max(1.0);
    let scale = buf.scale.max(0.01);
    let density = ctx.params.f("density").clamp(10.0, 300.0);
    let pin_size = ctx.params.f("pinSize").clamp(0.1, 1.0);
    let height_kick = ctx.params.f("heightKick").clamp(0.0, 1.0);
    let bg = ctx.params.color("bgColor");
    let tint = ctx.params.color("pinTint");
    let original = buf.img.data.clone();
    let mut output = vec![[0.0f32; 4]; original.len()];
    let aspect = layer_w / layer_h;
    for y in 0..height {
        let layer_y = (y as f64 + 0.5 - buf.offset[1]) / scale;
        let py = layer_y / layer_h * density;
        let cell_y = py.floor() + 0.5;
        for x in 0..width {
            let layer_x = (x as f64 + 0.5 - buf.offset[0]) / scale;
            let px = layer_x / layer_h * density * aspect;
            let cell_x = px.floor() + 0.5;
            let sample_u = (cell_x / (density * aspect)).clamp(0.0, 1.0);
            let sample_v = (cell_y / density).clamp(0.0, 1.0);
            let source = sample_layer(&original, width, height, layer_w, layer_h, scale, buf.offset, sample_u, sample_v);
            let mut pin_color = [0.0f32; 4];
            for channel in 0..3 { pin_color[channel] = source[channel] * tint[channel]; }
            pin_color[3] = 1.0;
            let lum = image_luma(pin_color);
            let shifted_y = cell_y - height_kick * lum * 0.4;
            let distance = (px - cell_x).hypot(py - shifted_y);
            let radius = pin_size * 0.45;
            let mask = 1.0 - smoothstep(radius, radius + 0.05, distance);
            let mut out = [0.0f32; 4];
            for channel in 0..3 {
                out[channel] = (bg[channel] as f64 * (1.0 - mask) + pin_color[channel] as f64 * mask) as f32;
            }
            out[3] = 1.0;
            output[y * width + x] = out;
        }
    }
    buf.img.data = output;
    buf
}

fn hyperspace_3d(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) { return buf; }
    let speed = ctx.params.f("speed").clamp(0.0, 10.0);
    let density = ctx.params.f("density").clamp(50.0, 800.0);
    let intensity = ctx.params.f("intensity").clamp(0.0, 3.0);
    let time = ctx.time * speed;
    let original = buf.img.data.clone();
    let mut output = vec![[0.0f32; 4]; original.len()];
    for y in 0..height {
        let v = (y as f64 + 0.5) / height as f64 - 0.5;
        for x in 0..width {
            let u = (x as f64 + 0.5) / width as f64 - 0.5;
            let radius = u.hypot(v);
            let angle = v.atan2(u);
            let mut acc = 0.0f64;
            for i in 0..6 {
                let fi = i as f64;
                let z = fract(fi * 0.17 + time * 0.1 + fi);
                let star_radius = z * 1.2;
                let random = fract((((angle * density * 0.1).floor()) * 12.9898 + fi * 78.233).sin() * 43_758.5453);
                let distance = radius - star_radius;
                let trail = (-distance.abs() * 30.0 * (1.0 - z + 0.1)).exp()
                    * if random >= 0.5 { 1.0 } else { 0.0 }
                    * (1.0 - z);
                acc += trail;
            }
            let source = original[y * width + x];
            let glow = (acc * intensity) as f32;
            output[y * width + x] = [
                (source[0] + glow).clamp(0.0, 1.0),
                (source[1] + glow).clamp(0.0, 1.0),
                (source[2] + glow).clamp(0.0, 1.0),
                source[3],
            ];
        }
    }
    buf.img.data = output;
    buf
}

fn rotate_3d(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) { return buf; }
    let angle = ctx.params.f("angleY").clamp(-1.4, 1.4);
    let perspective = ctx.params.f("perspective").clamp(0.0, 1.0);
    let layer_w = ctx.layer_size[0].max(1.0);
    let layer_h = ctx.layer_size[1].max(1.0);
    let scale = buf.scale.max(0.01);
    let (sa, ca) = angle.sin_cos();
    let original = buf.img.data.clone();
    let mut output = vec![[0.0f32; 4]; original.len()];
    for y in 0..height {
        let layer_y = (y as f64 + 0.5 - buf.offset[1]) / scale;
        let uv_y = layer_y / layer_h - 0.5;
        for x in 0..width {
            let layer_x = (x as f64 + 0.5 - buf.offset[0]) / scale;
            let uv_x = layer_x / layer_w - 0.5;
            let z = sa * uv_x;
            let denominator = 1.0 + z * perspective;
            if denominator.abs() < 1e-8 {
                output[y * width + x] = [0.0; 4];
                continue;
            }
            let persp = 1.0 / denominator;
            let sample_u = ca * uv_x * persp + 0.5;
            let sample_v = uv_y * persp + 0.5;
            if !(0.0..=1.0).contains(&sample_u) || !(0.0..=1.0).contains(&sample_v) {
                output[y * width + x] = [0.0; 4];
                continue;
            }
            output[y * width + x] = sample_bilinear(
                &original,
                width,
                height,
                sample_u * width as f64 - 0.5,
                sample_v * height as f64 - 0.5,
            );
        }
    }
    buf.img.data = output;
    buf
}


const LOW_POLY_ID: &str = "nova.effect.ultramotion.low_poly_triangulate";
const UM_OIL_PAINT_ID: &str = "nova.effect.ultramotion.oil_painting";
const BAYER_DITHER_ID: &str = "nova.effect.ultramotion.bayerdither";
const HALFTONE_PLUS_ID: &str = "nova.effect.ultramotion.halftoneplus";
const CARTOON_OUTLINE_ID: &str = "nova.effect.ultramotion.cartoon_outline";
const PIXEL_SORT_GLITCH_ID: &str = "nova.effect.ultramotion.pixel_sort_glitch";
const VHS_SCANLINE_ID: &str = "nova.effect.ultramotion.vhsscanline";
const STARFIELD_ID: &str = "nova.effect.ultramotion.starfield";

fn low_poly(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) { return buf; }
    let scale = ctx.params.f("scale").clamp(5.0, 100.0);
    let original = buf.img.data.clone();
    let mut output = vec![[0.0f32; 4]; original.len()];
    for y in 0..height {
        let v = (y as f64 + 0.5) / height as f64;
        for x in 0..width {
            let u = (x as f64 + 0.5) / width as f64;
            let px = u * scale;
            let py = v * scale;
            let ix = px.floor();
            let iy = py.floor();
            let fx = fract(px);
            let fy = fract(py);
            let (tx, ty) = if fx + fy < 1.0 { (ix + 0.33, iy + 0.33) } else { (ix + 0.67, iy + 0.67) };
            output[y * width + x] = sample_bilinear(
                &original, width, height,
                (tx / scale * width as f64).clamp(0.0, width.saturating_sub(1) as f64),
                (ty / scale * height as f64).clamp(0.0, height.saturating_sub(1) as f64),
            );
        }
    }
    buf.img.data = output;
    buf
}

fn oil_quadrant(
    image: &[[f32; 4]], width: usize, height: usize, x: usize, y: usize, radius: usize, sx: isize, sy: isize,
) -> ([f64; 3], f64) {
    let mut sum = [0.0f64; 3];
    let mut sum_sq = [0.0f64; 3];
    let mut count = 0.0f64;
    for ox in 0..=radius {
        for oy in 0..=radius {
            let px = (x as isize + ox as isize * sx).clamp(0, width as isize - 1) as usize;
            let py = (y as isize + oy as isize * sy).clamp(0, height as isize - 1) as usize;
            let sample = image[py * width + px];
            for channel in 0..3 {
                let v = sample[channel] as f64;
                sum[channel] += v;
                sum_sq[channel] += v * v;
            }
            count += 1.0;
        }
    }
    let mean: [f64; 3] = std::array::from_fn(|c| sum[c] / count);
    let variance = (0..3).map(|c| (sum_sq[c] / count - mean[c] * mean[c]).max(0.0)).sum();
    (mean, variance)
}

fn um_oil_paint(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) { return buf; }
    let radius = ctx.params.f("radius").round().clamp(1.0, 8.0) as usize;
    let original = buf.img.data.clone();
    let mut output = vec![[0.0f32; 4]; original.len()];
    for y in 0..height {
        for x in 0..width {
            let quadrants = [
                oil_quadrant(&original,width,height,x,y,radius,-1,-1),
                oil_quadrant(&original,width,height,x,y,radius, 1,-1),
                oil_quadrant(&original,width,height,x,y,radius,-1, 1),
                oil_quadrant(&original,width,height,x,y,radius, 1, 1),
            ];
            let selected = quadrants.iter().min_by(|a,b| a.1.total_cmp(&b.1)).map(|q|q.0).unwrap_or([0.0;3]);
            let mut out = [0.0f32;4];
            for channel in 0..3 { out[channel] = selected[channel] as f32; }
            out[3] = original[y*width+x][3];
            output[y*width+x]=out;
        }
    }
    buf.img.data=output;
    buf
}

fn bayer_dither(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    const MATRIX: [f64;16] = [
        0.0/16.0, 8.0/16.0, 2.0/16.0, 10.0/16.0,
        12.0/16.0,4.0/16.0,14.0/16.0, 6.0/16.0,
        3.0/16.0,11.0/16.0, 1.0/16.0, 9.0/16.0,
        15.0/16.0,7.0/16.0,13.0/16.0,5.0/16.0,
    ];
    let levels = ctx.params.f("levels").round().clamp(2.0,16.0);
    let scale = ctx.params.f("scale").clamp(1.0,12.0);
    let strength = ctx.params.f("strength").clamp(0.0,1.0);
    let n = (levels - 1.0).max(1.0);
    let width=buf.img.width as usize;
    for y in 0..buf.img.height as usize {
        for x in 0..width {
            let ix=((x as f64/scale).floor() as i64).rem_euclid(4) as usize;
            let iy=((y as f64/scale).floor() as i64).rem_euclid(4) as usize;
            let threshold=MATRIX[iy*4+ix]-0.5;
            let pixel=&mut buf.img.data[y*width+x];
            for channel in 0..3 {
                pixel[channel]=((pixel[channel] as f64*n+threshold*strength+0.5).floor()/n).clamp(0.0,1.0) as f32;
            }
        }
    }
    buf
}

fn halftone_plus(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width=buf.img.width as usize;
    let height=buf.img.height as usize;
    if width==0||height==0||buf.img.data.len()!=width.saturating_mul(height){return buf;}
    let size=ctx.params.f("size").clamp(2.0,30.0)*buf.scale.max(0.01);
    let angle=ctx.params.f("angle").to_radians();
    let (sin,cos)=angle.sin_cos();
    let softness=ctx.params.f("softness").clamp(0.0,0.5);
    let dot=ctx.params.color("dotColor");
    let bg=ctx.params.color("bgColor");
    let original=buf.img.data.clone();
    let mut output=vec![[0.0f32;4];original.len()];
    for y in 0..height{
        for x in 0..width{
            let px=x as f64+0.5;
            let py=y as f64+0.5;
            let rx=px*cos-py*sin;
            let ry=px*sin+py*cos;
            let cx=(rx/size).floor()*size+size*0.5;
            let cy=(ry/size).floor()*size+size*0.5;
            let sx=cx*cos+cy*sin;
            let sy=-cx*sin+cy*cos;
            let sample=sample_bilinear(&original,width,height,sx-0.5,sy-0.5);
            let lum=image_luma(sample);
            let radius=(1.0-lum).max(0.0).sqrt()*size*0.5;
            let distance=(rx-cx).hypot(ry-cy);
            let softness=softness*size;
            let point=1.0-smoothstep(radius-softness,radius+softness,distance);
            let src=original[y*width+x];
            let mut out=[0.0f32;4];
            for channel in 0..3{out[channel]=(bg[channel] as f64*(1.0-point)+dot[channel] as f64*point) as f32;}
            out[3]=src[3];
            output[y*width+x]=out;
        }
    }
    buf.img.data=output;
    buf
}

fn cartoon_outline(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width=buf.img.width as usize;
    let height=buf.img.height as usize;
    if width==0||height==0||buf.img.data.len()!=width.saturating_mul(height){return buf;}
    let thickness=ctx.params.f("thickness").clamp(0.2,3.0)*buf.scale.max(0.01);
    let threshold=ctx.params.f("threshold").clamp(0.0,1.0);
    let color=ctx.params.color("color");
    let original=buf.img.data.clone();
    let mut output=vec![[0.0f32;4];original.len()];
    for y in 0..height{
        for x in 0..width{
            let edge=smoothstep(threshold,threshold+0.1,sobel_at(&original,width,height,x as f64,y as f64)*thickness);
            let src=original[y*width+x];
            let mut out=[0.0f32;4];
            for channel in 0..3{out[channel]=(src[channel] as f64*(1.0-edge)+color[channel] as f64*color[3] as f64*edge) as f32;}
            out[3]=src[3];
            output[y*width+x]=out;
        }
    }
    buf.img.data=output;
    buf
}

fn pixel_sort_glitch(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width=buf.img.width as usize;
    let height=buf.img.height as usize;
    if width==0||height==0||buf.img.data.len()!=width.saturating_mul(height){return buf;}
    let threshold=ctx.params.f("threshold").clamp(0.0,1.0);
    let length=ctx.params.f("comprimento").clamp(0.0,0.4);
    let axis=ctx.params.e("axis");
    let max_steps=((if axis==0{width}else{height}) as f64*length).floor().clamp(0.0,60.0) as usize;
    let original=buf.img.data.clone();
    let mut output=vec![[0.0f32;4];original.len()];
    for y in 0..height{
        for x in 0..width{
            let mut best=original[y*width+x];
            let mut best_l=image_luma(best);
            for i in 1..=max_steps{
                let (sx,sy)=if axis==0{(x.saturating_sub(i),y)}else{(x,y.saturating_sub(i))};
                let candidate=original[sy*width+sx];
                let l=image_luma(candidate);
                if l>threshold&&l>best_l{best=candidate;best_l=l;}
            }
            output[y*width+x]=best;
        }
    }
    buf.img.data=output;
    buf
}

fn vhs_scanline(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width=buf.img.width as usize;
    let height=buf.img.height as usize;
    if width==0||height==0||buf.img.data.len()!=width.saturating_mul(height){return buf;}
    let density=ctx.params.f("lineDensity").clamp(40.0,800.0);
    let strength=ctx.params.f("lineStrength").clamp(0.0,1.0);
    let speed=ctx.params.f("rollSpeed").clamp(0.0,3.0);
    let chroma=ctx.params.f("chroma").clamp(0.0,0.02);
    let original=buf.img.data.clone();
    for y in 0..height{
        let v=(y as f64+0.5)/height as f64;
        let line=0.5+0.5*(v*density*std::f64::consts::PI).sin();
        let bar=fract(v+ctx.time*speed);
        let gain=1.0-smoothstep(0.0,0.02,(bar-0.5).abs()-0.48);
        let factor=1.0-strength*(1.0-line);
        for x in 0..width{
            let index=y*width+x;
            let shift=chroma*width as f64;
            let red=sample_bilinear(&original,width,height,(x as f64+shift).clamp(0.0,width.saturating_sub(1) as f64),y as f64)[0];
            let green=original[index][1];
            let blue=sample_bilinear(&original,width,height,(x as f64-shift).clamp(0.0,width.saturating_sub(1) as f64),y as f64)[2];
            buf.img.data[index]=[
                (red as f64*factor+gain*0.08).clamp(0.0,1.0) as f32,
                (green as f64*factor+gain*0.08).clamp(0.0,1.0) as f32,
                (blue as f64*factor+gain*0.08).clamp(0.0,1.0) as f32,
                original[index][3],
            ];
        }
    }
    buf
}

fn star_hash(x: f64, y: f64) -> f64 {
    let mut px=fract(x*123.34);
    let mut py=fract(y*456.21);
    let d=px*(px+45.32)+py*(py+45.32);
    px+=d; py+=d;
    fract(px*py)
}

fn star_layer(u: f64, v: f64, density: f64, speed: f64, time: f64) -> f64 {
    let gx=u*density+time*speed;
    let gy=v*density;
    let cx=gx.floor();
    let cy=gy.floor();
    let fx=fract(gx)-0.5;
    let fy=fract(gy)-0.5;
    let r=stylize_hash2(cx,cy);
    let r2=star_hash(cx+31.1,cy+31.1);
    if r<0.9{return 0.0;}
    let px=(r-0.5)*0.4;
    let py=(r2-0.5)*0.4;
    let distance=(fx-px).hypot(fy-py);
    (1.0-smoothstep(0.0,0.18,distance))*(0.5+r2*0.5)
}

fn starfield(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width=buf.img.width as usize;
    let height=buf.img.height as usize;
    if width==0||height==0||buf.img.data.len()!=width.saturating_mul(height){return buf;}
    let density=ctx.params.f("density").clamp(10.0,400.0);
    let speed=ctx.params.f("speed").clamp(0.0,0.5);
    let intensity=ctx.params.f("intensity").clamp(0.0,1.5);
    let on_dark=ctx.params.b("onDark");
    for y in 0..height{
        let v=(y as f64+0.5)/height as f64;
        for x in 0..width{
            let u=(x as f64+0.5)/width as f64;
            let index=y*width+x;
            let orig=buf.img.data[index];
            let mut stars=star_layer(u,v,density*0.5,speed*0.4,ctx.time)*0.6;
            stars+=star_layer(u,v,density,speed,ctx.time);
            stars+=star_layer(u,v,density*1.8,speed*1.8,ctx.time)*0.4;
            let weight=if on_dark{1.0-smoothstep(0.2,0.6,image_luma(orig))}else{1.0};
            let add=stars*intensity*weight;
            for channel in 0..3{buf.img.data[index][channel]=(orig[channel] as f64+add).clamp(0.0,1.0) as f32;}
        }
    }
    buf
}


const STAR_TUNNEL_3D_ID: &str = "com.alightcreative.effects.star_tunnel_camera";

fn star_random(value: f64) -> f64 {
    fract((value*123.456).sin()*23.4567+(value*345.678).sin()*45.6789+(value*456.789).sin()*56.789)
}

fn rotate_x3(v: [f64;3], a: f64) -> [f64;3] {
    let (s,c)=a.sin_cos();
    [v[0],c*v[1]+s*v[2],-s*v[1]+c*v[2]]
}
fn rotate_y3(v: [f64;3], a: f64) -> [f64;3] {
    let (s,c)=a.sin_cos();
    [c*v[0]+s*v[2],v[1],-s*v[0]+c*v[2]]
}
fn rotate_z3(v: [f64;3], a: f64) -> [f64;3] {
    let (s,c)=a.sin_cos();
    [c*v[0]+s*v[1],-s*v[0]+c*v[1],v[2]]
}

fn star_particle_shade(ray: [f64;3], z_pos: f64, seed: f64, size: f64, trail: f64, brightness: f64) -> ([f64;3], f64, f64) {
    const STEPS: f64=121.0;
    let angle=ray[0].atan2(ray[1]);
    let angle_fraction=fract(angle/(2.0*std::f64::consts::PI));
    let segment=(angle_fraction*STEPS+seed).floor()+0.5-seed;
    let particle_angle=segment/STEPS*(2.0*std::f64::consts::PI);
    let segment_pos=segment/STEPS;
    let radius=0.8+star_random(segment_pos+seed)*(5.0-0.8);
    let ray_xy_len=ray[0].hypot(ray[1]).max(1e-5);
    let tunnel_z=ray[2]/(ray_xy_len/radius)+z_pos;
    let repeat=1.0+star_random(segment_pos+0.1+seed);
    let ring=(tunnel_z/repeat).ceil()-0.5;
    let particle_z=ring*repeat-z_pos;
    let particle_id=segment.floor()+4096.0*ring.floor();
    let particle=[particle_angle.sin()*radius,particle_angle.cos()*radius,particle_z];

    let norm_xy=[ray[0]/ray_xy_len,ray[1]/ray_xy_len];
    let d1=(particle[0]*norm_xy[0]+particle[1]*norm_xy[1])/ray_xy_len;
    let closest2d=[ray[0]*d1,ray[1]*d1,ray[2]*d1];
    let mut clamped=particle;
    clamped[2]=closest2d[2].clamp(particle[2]-trail,particle[2]+trail);
    let d=clamped[0]*ray[0]+clamped[1]*ray[1]+clamped[2]*ray[2];
    let closest=[ray[0]*d,ray[1]*d,ray[2]*d];
    let delta=[clamped[0]-closest[0],clamped[1]-closest[1],clamped[2]-closest[2]];
    let dist=(delta[0]*delta[0]+delta[1]*delta[1]+delta[2]*delta[2]).sqrt()/size.max(1e-5);
    let shade=(1.0-dist).clamp(0.0,1.0)*2.0f64.powf(-d*0.8)*brightness;
    (particle, if shade.is_finite(){shade.max(0.0)}else{0.0}, particle_id)
}

fn star_tunnel_3d(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width=buf.img.width as usize;
    let height=buf.img.height as usize;
    if width==0||height==0||buf.img.data.len()!=width.saturating_mul(height){return buf;}
    let cam_x=ctx.params.f("camX");
    let cam_y=ctx.params.f("camY");
    let cam_z=ctx.params.f("camZ");
    let rot=[ctx.params.f("rotX").to_radians(),ctx.params.f("rotY").to_radians(),ctx.params.f("rotZ").to_radians()];
    let z_speed=ctx.params.f("zSpeed").clamp(-10.0,10.0);
    let z_pos=cam_z+ctx.time*z_speed;
    let auto_blur=ctx.params.b("autoBlur");
    let blur_factor=ctx.params.f("blurFactor").clamp(0.0,2.0);
    let rot_blur=ctx.params.f("rotBlurSpeed").clamp(0.0,3600.0)*0.002;
    let manual_trail=ctx.params.f("manualTrail").clamp(0.0,0.1);
    let particle_length=if auto_blur{blur_factor*(z_speed.abs()+rot_blur+0.001)}else{manual_trail};
    let brightness=ctx.params.f("brightness").clamp(0.0,6.0);
    let particle_size=ctx.params.f("particleSize").clamp(0.001,0.06);
    let passes=ctx.params.e("particleCount").min(2)+1;
    let color_a=ctx.params.color("colorA");
    let color_b=ctx.params.color("colorB");
    let alpha=ctx.params.f("alpha").clamp(0.0,1.0);
    let system_rot=[ctx.params.f("sysRotX").to_radians()+ctx.params.f("sysRotSpeedX").to_radians()*ctx.time,
                    ctx.params.f("sysRotY").to_radians()+ctx.params.f("sysRotSpeedY").to_radians()*ctx.time,
                    ctx.params.f("sysRotZ").to_radians()+ctx.params.f("sysRotSpeedZ").to_radians()*ctx.time];
    let aspect=ctx.layer_size[0].max(1.0)/ctx.layer_size[1].max(1.0);
    for y in 0..height {
        let v=((y as f64+0.5)/height as f64)*2.0-1.0;
        for x in 0..width {
            let u=(((x as f64+0.5)/width as f64)*2.0-1.0)*aspect;
            let mut ray=[u+cam_x*0.2,v+cam_y*0.2,1.0];
            let length=(ray[0]*ray[0]+ray[1]*ray[1]+ray[2]*ray[2]).sqrt().max(1e-9);
            for c in &mut ray{*c/=length;}
            ray=rotate_x3(ray,rot[0]); ray=rotate_y3(ray,rot[1]); ray=rotate_z3(ray,rot[2]);
            let mut result=[0.0f64;3];
            for pass in 0..passes {
                let mut object_ray=rotate_x3(ray,-system_rot[0]);
                object_ray=rotate_y3(object_ray,-system_rot[1]);
                object_ray=rotate_z3(object_ray,-system_rot[2]);
                let (_particle,shade,pid)=star_particle_shade(object_ray,z_pos,pass as f64*1.234,particle_size,particle_length,brightness);
                let h=fract((pid*123.456+pass as f64*1.234*7.123).sin()*43758.5453);
                let color=if h<0.5{color_a}else{color_b};
                for channel in 0..3{result[channel]+=shade*color[channel] as f64;}
            }
            let mut out=[0.0f32;4];
            for channel in 0..3{out[channel]=result[channel].max(0.0).sqrt().clamp(0.0,1.0) as f32;}
            out[3]=out[0].max(out[1]).max(out[2])*alpha as f32;
            buf.img.data[y*width+x]=out;
        }
    }
    buf
}


fn stylize_hash2(x:f64,y:f64)->f64 {
    fract((x*127.1+y*311.7).sin()*43758.5453)
}

const ORDERED_DITHER_ID: &str = "nova.effect.ultramotion.ordereddither";
const PIXEL_SORT_VERT_ID: &str = "nova.effect.ultramotion.pixelsortvert";
const HOLOMATRIX_II_ID: &str = "nova.effect.ultramotion.holomatrix_ii";
const DEAD_PIXEL_ID: &str = "nova.effect.ultramotion.dead_pixel";
const SYNTHWAVE_ID: &str = "nova.effect.ultramotion.synthwave";

fn ordered_dither(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    const BAYER8: [u8;64] = [
         0,32, 8,40, 2,34,10,42, 48,16,56,24,50,18,58,26,
        12,44, 4,36,14,46, 6,38, 60,28,52,20,62,30,54,22,
         3,35,11,43, 1,33, 9,41, 51,19,59,27,49,17,57,25,
        15,47, 7,39,13,45, 5,37, 63,31,55,23,61,29,53,21,
    ];
    let levels=ctx.params.f("levels").round().clamp(2.0,32.0);
    let scale=ctx.params.f("scale").clamp(1.0,16.0);
    let strength=ctx.params.f("strength").clamp(0.0,1.0);
    let n=(levels-1.0).max(1.0);
    let width=buf.img.width as usize;
    for y in 0..buf.img.height as usize {
        for x in 0..width {
            let ix=((x as f64/scale).floor() as usize)%8;
            let iy=((y as f64/scale).floor() as usize)%8;
            let threshold=BAYER8[iy*8+ix] as f64/64.0-0.5;
            let pixel=&mut buf.img.data[y*width+x];
            for channel in 0..3 {
                pixel[channel]=((pixel[channel] as f64*n+threshold*strength+0.5).floor()/n).clamp(0.0,1.0) as f32;
            }
        }
    }
    buf
}

fn holo_matrix_ii(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width=buf.img.width as usize;
    let height=buf.img.height as usize;
    if width==0||height==0||buf.img.data.len()!=width.saturating_mul(height){return buf;}
    let cell_w=ctx.params.f("cellWidth").clamp(2.0,32.0)*buf.scale.max(0.01);
    let cell_h=ctx.params.f("cellHeight").clamp(4.0,48.0)*buf.scale.max(0.01);
    let speed=ctx.params.f("speed").clamp(0.0,5.0);
    let glow=ctx.params.f("glow").clamp(0.0,3.0);
    let scan=ctx.params.f("scanline").clamp(0.0,1.0);
    let tint=ctx.params.color("tint");
    let darken=ctx.params.f("darken").clamp(0.0,1.0);
    let time=ctx.time*speed;
    for y in 0..height {
        let cy=(y as f64/cell_h).floor();
        let fy=fract(y as f64/cell_h);
        let line=1.0-smoothstep(0.35,0.5,(fy-0.5).abs());
        for x in 0..width {
            let cx=(x as f64/cell_w).floor();
            let fx=fract(x as f64/cell_w);
            let seed=star_hash(cx,cy);
            let phase=fract(time*0.27+seed*3.0);
            let bar=(1.0-smoothstep(0.2,0.35,(fx-0.5).abs()))
                *(1.0-smoothstep(0.43,0.5,(fy-0.5).abs()));
            let glyph=(stylize_hash2(cx+(time*speed).floor(),cy+7.13)>0.42) as u8 as f64;
            let pulse=(0.5+0.5*(phase*std::f64::consts::TAU).cos());
            let matrix=(bar*glyph*pulse*glow).clamp(0.0,1.0);
            let index=y*width+x;
            let orig=buf.img.data[index];
            let line_gain=1.0-scan*(1.0-line)*0.45;
            let mut out=[0.0f32;4];
            for c in 0..3 {
                let base=orig[c] as f64*(1.0-darken);
                out[c]=(base*line_gain+tint[c] as f64*matrix).clamp(0.0,1.0) as f32;
            }
            out[3]=orig[3];
            buf.img.data[index]=out;
        }
    }
    buf
}

fn dead_pixel(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width=buf.img.width as usize;
    let height=buf.img.height as usize;
    if width==0||height==0||buf.img.data.len()!=width.saturating_mul(height){return buf;}
    let density=ctx.params.f("density").clamp(0.0,1.0);
    let size=ctx.params.f("blockSize").round().clamp(1.0,12.0) as usize;
    let seed=ctx.params.f("seed");
    let color=ctx.params.color("deadColor");
    let soft=ctx.params.f("softness").clamp(0.0,1.0);
    let original=buf.img.data.clone();
    for y in 0..height {
        for x in 0..width {
            let gx=(x/size) as f64;
            let gy=(y/size) as f64;
            let id=star_hash(gx+seed*17.0,gy+seed*31.0);
            if id<density {
                let local_x=fract(x as f64/size as f64);
                let local_y=fract(y as f64/size as f64);
                let edge=1.0-smoothstep(0.35,0.5,(local_x-0.5).abs().max((local_y-0.5).abs()));
                let amount=(1.0-soft)+soft*edge;
                let index=y*width+x;
                for c in 0..3 {
                    buf.img.data[index][c]=(original[index][c] as f64*(1.0-amount)+color[c] as f64*amount) as f32;
                }
            }
        }
    }
    buf
}

fn synthwave(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width=buf.img.width as usize;
    let height=buf.img.height as usize;
    if width==0||height==0||buf.img.data.len()!=width.saturating_mul(height){return buf;}
    let horizon=ctx.params.f("horizon").clamp(0.1,0.9);
    let grid_density=ctx.params.f("gridDensity").clamp(4.0,80.0);
    let sun_size=ctx.params.f("sunSize").clamp(0.1,0.9);
    let glow=ctx.params.f("glow").clamp(0.0,3.0);
    let speed=ctx.params.f("speed").clamp(0.0,4.0);
    let amount=ctx.params.f("amount").clamp(0.0,1.0);
    let top=ctx.params.color("topColor");
    let bottom=ctx.params.color("bottomColor");
    let neon=ctx.params.color("neonColor");
    let sun=ctx.params.color("sunColor");
    for y in 0..height {
        let v=(y as f64+0.5)/height as f64;
        for x in 0..width {
            let u=(x as f64+0.5)/width as f64;
            let yy=(v-horizon)/((1.0-horizon).max(0.01));
            let xcoord=(u-0.5)*2.0;
            let sun_dist=(xcoord*xcoord+(yy-0.25).powi(2)*0.8).sqrt();
            let sun_mask=1.0-smoothstep(sun_size,sun_size+0.05,sun_dist);
            let stripe_phase=fract((yy+ctx.time*speed*0.12)*18.0);
            let stripe=if stripe_phase<0.08{0.0}else{1.0};
            let vertical=1.0-smoothstep(0.018,0.045,(fract((xcoord/((yy.max(0.03))*0.55)+1.0)*grid_density*0.5)-0.5).abs());
            let horizontal=1.0-smoothstep(0.015,0.05,(fract(yy.max(0.0)*grid_density*0.5+ctx.time*speed)-0.5).abs());
            let grid=(vertical.max(horizontal))*smoothstep(0.0,0.18,yy.max(0.0));
            let sky_mix=smoothstep(horizon-0.25,horizon,v);
            let mut rgb=[0.0f64;3];
            for c in 0..3 {
                let sky=top[c] as f64*(1.0-sky_mix)+bottom[c] as f64*sky_mix;
                let sun_color=sun[c] as f64*(1.0-smoothstep(sun_size*0.35,sun_size,sun_dist));
                let neon_grid=neon[c] as f64*grid*glow;
                rgb[c]=(sky*0.25+sun_color*sun_mask*stripe+neon_grid).clamp(0.0,1.0);
            }
            let index=y*width+x;
            let orig=buf.img.data[index];
            for c in 0..3 {
                buf.img.data[index][c]=(orig[c] as f64*(1.0-amount)+rgb[c]*amount).clamp(0.0,1.0) as f32;
            }
        }
    }
    buf
}

pub fn specs() -> Vec<EffectSpec> {
    vec![
        EffectSpec {
            id: CRYSTALLIZE_ID,
            name: "水晶拼贴",
            category: "风格化",
            params: vec![
                p("cellSize", "晶体尺寸", num(30.0), slider(4.0, 200.0, 4.0, 200.0, 0)),
                p("irregularity", "晶体不规则度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
                p("edgeWidth", "晶体边缘宽度", num(0.0), slider(0.0, 0.4, 0.0, 0.4, 3)),
                p("edgeColor", "晶体边缘颜色", col(0.0, 0.0, 0.0), ParamUi::Color),
            ],
            render: crystallize,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: DOT_MATRIX_ID,
            name: "LED 点阵屏",
            category: "风格化",
            params: vec![
                p("ledSize", "LED 灯珠尺寸", num(14.0), slider(3.0, 80.0, 3.0, 80.0, 0)),
                p("gap", "灯珠间距", num(0.25), slider(0.0, 0.8, 0.0, 0.8, 2)),
                p("rgbSubpixels", "RGB 子像素", Value::Bool(true), ParamUi::Checkbox),
                p("roundLeds", "圆形灯珠", Value::Bool(true), ParamUi::Checkbox),
                p("glowF", "灯珠辉光", num(0.3), slider(0.0, 2.0, 0.0, 2.0, 2)),
                p("panelColor", "未点亮面板颜色", col(0.027, 0.031, 0.047), ParamUi::Color),
            ],
            render: dot_matrix,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: ASCII_ART_ID,
            name: "ASCII 字符画",
            category: "风格化",
            params: vec![
                p("cellSize", "字符格尺寸", num(10.0), slider(4.0, 32.0, 4.0, 32.0, 0)),
                p("levels", "明暗密度级数", num(5.0), slider(2.0, 8.0, 2.0, 8.0, 0)),
                p("inkColor", "字符颜色", col(1.0, 0.0, 1.0), ParamUi::Color),
                p("bgColor", "背景颜色", col(0.0, 0.067, 0.0), ParamUi::Color),
                p("useImageColor", "保留原图颜色", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
            ],
            render: ascii_art,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: POINTILLISM_ID,
            name: "印象派点彩",
            category: "风格化",
            params: vec![
                p("dotSize", "画笔点尺寸", num(10.0), slider(2.0, 40.0, 2.0, 40.0, 1)),
                p("radius", "点半径", num(0.75), slider(0.1, 1.2, 0.1, 1.2, 2)),
                p("softness", "边缘柔和度", num(0.15), slider(0.0, 0.5, 0.0, 0.5, 2)),
                p("paperColor", "画纸颜色", col(0.96, 0.94, 0.88), ParamUi::Color),
                p("paperAlpha", "画纸不透明度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
            ],
            render: pointillism,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: HEXAGONS_ID,
            name: "蜂巢六边形",
            category: "风格化",
            params: vec![
                p("cellSize", "六边形尺寸", num(40.0), slider(6.0, 200.0, 6.0, 200.0, 0)),
                p("rotation", "网格旋转", num(0.0), ParamUi::Angle),
                p("edgeWidth", "边缘宽度", num(0.05), slider(0.0, 0.4, 0.0, 0.4, 3)),
                p("edgeColor", "边缘颜色", col(0.0, 0.0, 0.0), ParamUi::Color),
            ],
            render: hexagons,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: NEON_OUTLINE_ID,
            name: "霓虹轮廓",
            category: "风格化",
            params: vec![
                p("tubeColor", "霓虹灯管颜色", col(1.0, 0.33, 0.87), ParamUi::Color),
                p("edgeStrength", "边缘强度", num(2.0), slider(0.1, 8.0, 0.1, 8.0, 1)),
                p("haloRadius", "光晕半径", num(8.0), slider(0.0, 40.0, 0.0, 40.0, 1)),
                p("haloStrength", "光晕强度", num(1.5), slider(0.0, 4.0, 0.0, 4.0, 2)),
                p("darken", "背景压暗", num(0.7), slider(0.0, 1.0, 0.0, 1.0, 2)),
            ],
            render: neon_outline,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: CROSS_HATCH_ID,
            name: "交叉排线",
            category: "风格化",
            params: vec![
                p("paperColor", "画纸颜色", col(0.96, 0.94, 0.88), ParamUi::Color),
                p("inkColor", "线条颜色", col(0.1, 0.1, 0.1), ParamUi::Color),
                p("density", "线条密度", num(50.0), slider(10.0, 200.0, 10.0, 200.0, 0)),
                p("thickness", "线条粗细", num(0.7), slider(0.1, 2.0, 0.1, 2.0, 2)),
                p("strength", "原图混合强度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
            ],
            render: cross_hatch,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: OIL_PAINT_ID,
            name: "油画笔触（Kuwahara）",
            category: "风格化",
            params: vec![
                p("radius", "笔触半径", num(4.0), slider(1.0, 12.0, 1.0, 12.0, 1)),
                p("strength", "效果混合强度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
            ],
            render: oil_paint,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: GLITCH_ID,
            name: "数字故障",
            category: "风格化",
            params: vec![
                p("amount", "切片位移量", num(0.5), slider(0.0, 3.0, 0.0, 3.0, 2)),
                p("blockCount", "横向切片数量", num(24.0), slider(2.0, 120.0, 2.0, 120.0, 0)),
                p("density", "受影响切片比例", num(0.35), slider(0.0, 1.0, 0.0, 1.0, 2)),
                p("rate", "故障刷新速度", num(12.0), slider(0.5, 60.0, 0.5, 60.0, 1)),
                p("separation", "RGB 通道分离", num(1.0), slider(0.0, 8.0, 0.0, 8.0, 2)),
            ],
            render: digital_glitch,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: PIXELATE_ID,
            name: "像素马赛克",
            category: "风格化",
            params: vec![
                p("size", "像素块尺寸", num(24.0), slider(2.0, 200.0, 2.0, 200.0, 0)),
                p("mode", "像素块形状", Value::Enum(0), crate::popup(&["方块", "圆形", "菱形"])),
                p("gap", "像素间距", num(0.0), slider(0.0, 0.5, 0.0, 0.5, 2)),
            ],
            render: pixelate,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: ORDERED_DITHER_ID,
            name: "8×8 有序抖动",
            category: "风格化",
            params: vec![
                p("levels","色彩层级",num(5.0),slider(2.0,32.0,2.0,32.0,0)),
                p("scale","抖动网格尺寸",num(2.0),slider(1.0,16.0,1.0,16.0,1)),
                p("strength","抖动强度",num(1.0),slider(0.0,1.0,0.0,1.0,2)),
            ],
            render: ordered_dither,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: PIXEL_SORT_VERT_ID,
            name: "垂直亮度像素排序",
            category: "风格化",
            params: vec![
                p("threshold","亮度阈值",num(0.6),slider(0.0,1.0,0.0,1.0,2)),
                p("comprimento","拖拽长度",num(0.08),slider(0.0,0.4,0.0,0.4,3)),
                p("axis","排序方向",Value::Enum(1),crate::popup(&["水平","垂直"])),
            ],
            render: pixel_sort_glitch,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: HOLOMATRIX_II_ID,
            name: "全息矩阵 II",
            category: "风格化",
            params: vec![
                p("cellWidth","字符单元宽度",num(10.0),slider(2.0,32.0,2.0,32.0,0)),
                p("cellHeight","字符单元高度",num(16.0),slider(4.0,48.0,4.0,48.0,0)),
                p("speed","矩阵流速",num(1.0),slider(0.0,5.0,0.0,5.0,2)),
                p("glow","字符辉光",num(1.4),slider(0.0,3.0,0.0,3.0,2)),
                p("scanline","扫描线强度",num(0.4),slider(0.0,1.0,0.0,1.0,2)),
                p("tint","矩阵颜色",col(0.1,0.95,0.85),ParamUi::Color),
                p("darken","背景压暗",num(0.65),slider(0.0,1.0,0.0,1.0,2)),
            ],
            render: holo_matrix_ii,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: DEAD_PIXEL_ID,
            name: "坏点故障",
            category: "风格化",
            params: vec![
                p("density","坏点密度",num(0.08),slider(0.0,1.0,0.0,1.0,3)),
                p("blockSize","坏点簇尺寸",num(2.0),slider(1.0,12.0,1.0,12.0,0)),
                p("seed","随机种子",num(13.0),slider(0.0,10000.0,0.0,10000.0,0)),
                p("deadColor","坏点颜色",col(0.0,0.0,0.0),ParamUi::Color),
                p("softness","边缘柔和度",num(0.1),slider(0.0,1.0,0.0,1.0,2)),
            ],
            render: dead_pixel,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: SYNTHWAVE_ID,
            name: "合成波霓虹",
            category: "风格化",
            params: vec![
                p("horizon","地平线位置",num(0.62),slider(0.1,0.9,0.1,0.9,2)),
                p("gridDensity","网格密度",num(26.0),slider(4.0,80.0,4.0,80.0,0)),
                p("sunSize","太阳尺寸",num(0.4),slider(0.1,0.9,0.1,0.9,2)),
                p("glow","霓虹辉光",num(1.6),slider(0.0,3.0,0.0,3.0,2)),
                p("speed","动画速度",num(0.8),slider(0.0,4.0,0.0,4.0,2)),
                p("amount","效果混合",num(0.8),slider(0.0,1.0,0.0,1.0,2)),
                p("topColor","天空上部颜色",col(0.06,0.01,0.2),ParamUi::Color),
                p("bottomColor","天空下部颜色",col(0.2,0.02,0.4),ParamUi::Color),
                p("neonColor","网格霓虹颜色",col(0.0,0.85,1.0),ParamUi::Color),
                p("sunColor","太阳颜色",col(1.0,0.12,0.55),ParamUi::Color),
            ],
            render: synthwave,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: STAR_TUNNEL_3D_ID,
            name: "星际隧道（三维）",
            category: "三维",
            params: vec![
                p("camX","相机位置 X",num(0.0),slider(-5.0,500.0,-5.0,500.0,2)),
                p("camY","相机位置 Y",num(0.0),slider(-5.0,500.0,-5.0,500.0,2)),
                p("camZ","相机位置 Z",num(0.0),slider(-50.0,500.0,-50.0,500.0,2)),
                p("rotX","相机旋转 X",num(0.0),ParamUi::Angle),
                p("rotY","相机旋转 Y",num(0.0),ParamUi::Angle),
                p("rotZ","相机旋转 Z",num(0.0),ParamUi::Angle),
                p("zSpeed","前进速度",num(1.0),slider(-10.0,10.0,-10.0,10.0,2)),
                p("autoBlur","自动运动模糊",Value::Bool(true),ParamUi::Checkbox),
                p("blurFactor","自动拖尾强度",num(0.25),slider(0.0,2.0,0.0,2.0,2)),
                p("rotBlurSpeed","旋转模糊速度",num(0.0),slider(0.0,3600.0,0.0,3600.0,1)),
                p("manualTrail","手动拖尾长度",num(0.008),slider(0.0,0.1,0.0,0.1,4)),
                p("brightness","星光亮度",num(2.5),slider(0.0,6.0,0.0,6.0,2)),
                p("particleSize","粒子尺寸",num(0.015),slider(0.001,0.06,0.001,0.06,3)),
                p("particleCount","星层数量",Value::Enum(0),crate::popup(&["1 层","2 层","3 层"])),
                p("colorA","星光颜色 A",col(1.0,1.0,1.0),ParamUi::Color),
                p("colorB","星光颜色 B",col(0.8,0.0,0.0),ParamUi::Color),
                p("alpha","整体透明度",num(1.0),slider(0.0,1.0,0.0,1.0,2)),
                p("sysRotX","星系旋转 X",num(0.0),ParamUi::Angle),
                p("sysRotY","星系旋转 Y",num(0.0),ParamUi::Angle),
                p("sysRotZ","星系旋转 Z",num(0.0),ParamUi::Angle),
                p("sysRotSpeedX","星系旋转速度 X",num(0.0),slider(0.0,3600.0,0.0,3600.0,1)),
                p("sysRotSpeedY","星系旋转速度 Y",num(0.0),slider(0.0,3600.0,0.0,3600.0,1)),
                p("sysRotSpeedZ","星系旋转速度 Z",num(0.0),slider(0.0,3600.0,0.0,3600.0,1)),
            ],
            render: star_tunnel_3d,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: PIN_ART_3D_ID,
            name: "三维针阵浮雕",
            category: "三维",
            params: vec![
                p("density", "针阵密度", num(60.0), slider(10.0, 300.0, 10.0, 300.0, 0)),
                p("pinSize", "针体尺寸", num(0.7), slider(0.1, 1.0, 0.1, 1.0, 2)),
                p("heightKick", "高度起伏", num(0.3), slider(0.0, 1.0, 0.0, 1.0, 2)),
                p("bgColor", "背景颜色", col(0.063, 0.063, 0.063), ParamUi::Color),
                p("pinTint", "针体颜色", col(1.0, 1.0, 1.0), ParamUi::Color),
            ],
            render: pin_art_3d,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: HYPERSPACE_3D_ID,
            name: "三维超空间跃迁",
            category: "风格化",
            params: vec![
                p("speed", "跃迁速度", num(2.0), slider(0.0, 10.0, 0.0, 10.0, 1)),
                p("density", "星流密度", num(200.0), slider(50.0, 800.0, 50.0, 800.0, 0)),
                p("intensity", "星光强度", num(1.3), slider(0.0, 3.0, 0.0, 3.0, 2)),
            ],
            render: hyperspace_3d,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: ROTATE_3D_ID,
            name: "三维透视旋转",
            category: "三维",
            params: vec![
                p("angleY", "Y 轴旋转", num(0.5), slider(-1.4, 1.4, -1.4, 1.4, 2)),
                p("perspective", "透视强度", num(0.3), slider(0.0, 1.0, 0.0, 1.0, 2)),
            ],
            render: rotate_3d,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: LOW_POLY_ID,
            name: "低多边形三角拼贴",
            category: "风格化",
            params: vec![p("scale", "三角网格密度", num(30.0), slider(5.0,100.0,5.0,100.0,0))],
            render: low_poly,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: UM_OIL_PAINT_ID,
            name: "油画笔触（Ultra Motion）",
            category: "风格化",
            params: vec![p("radius", "笔触半径", num(4.0), slider(1.0,8.0,1.0,8.0,0))],
            render: um_oil_paint,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: BAYER_DITHER_ID,
            name: "Bayer 有序抖动",
            category: "风格化",
            params: vec![
                p("levels","色彩层级",num(4.0),slider(2.0,16.0,2.0,16.0,0)),
                p("scale","抖动网格尺寸",num(2.0),slider(1.0,12.0,1.0,12.0,1)),
                p("strength","抖动强度",num(1.0),slider(0.0,1.0,0.0,1.0,2)),
            ],
            render: bayer_dither,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: HALFTONE_PLUS_ID,
            name: "旋转网点印刷",
            category: "风格化",
            params: vec![
                p("size","网点尺寸",num(6.0),slider(2.0,30.0,2.0,30.0,1)),
                p("angle","网格角度",num(30.0),ParamUi::Angle),
                p("softness","网点柔和度",num(0.15),slider(0.0,0.5,0.0,0.5,2)),
                p("dotColor","网点颜色",col(0.0,0.0,0.0),ParamUi::Color),
                p("bgColor","背景颜色",col(1.0,1.0,1.0),ParamUi::Color),
            ],
            render: halftone_plus,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: CARTOON_OUTLINE_ID,
            name: "卡通边缘描线",
            category: "风格化",
            params: vec![
                p("thickness","描线粗细",num(1.0),slider(0.2,3.0,0.2,3.0,2)),
                p("threshold","边缘阈值",num(0.2),slider(0.0,1.0,0.0,1.0,2)),
                p("color","描线颜色",col(0.0,0.0,0.0),ParamUi::Color),
            ],
            render: cartoon_outline,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: PIXEL_SORT_GLITCH_ID,
            name: "亮度像素排序",
            category: "风格化",
            params: vec![
                p("threshold","亮度阈值",num(0.6),slider(0.0,1.0,0.0,1.0,2)),
                p("comprimento","拖拽长度",num(0.08),slider(0.0,0.4,0.0,0.4,3)),
                p("axis","排序方向",Value::Enum(0),crate::popup(&["水平","垂直"])),
            ],
            render: pixel_sort_glitch,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: VHS_SCANLINE_ID,
            name: "VHS 磁带扫描线",
            category: "风格化",
            params: vec![
                p("lineDensity","扫描线密度",num(240.0),slider(40.0,800.0,40.0,800.0,0)),
                p("lineStrength","扫描线强度",num(0.3),slider(0.0,1.0,0.0,1.0,2)),
                p("rollSpeed","滚动速度",num(0.5),slider(0.0,3.0,0.0,3.0,2)),
                p("chroma","色彩偏移",num(0.004),slider(0.0,0.02,0.0,0.02,4)),
            ],
            render: vhs_scanline,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: STARFIELD_ID,
            name: "三层视差星空",
            category: "风格化",
            params: vec![
                p("density","星点密度",num(140.0),slider(10.0,400.0,10.0,400.0,0)),
                p("speed","星空速度",num(0.05),slider(0.0,0.5,0.0,0.5,3)),
                p("intensity","星光强度",num(0.9),slider(0.0,1.5,0.0,1.5,2)),
                p("onDark","仅在暗部显示",Value::Bool(true),ParamUi::Checkbox),
            ],
            render: starfield,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: POSTERIZE_ID,
            name: "色调分离",
            category: "风格化",
            params: vec![
                p("levels", "颜色层级", num(6.0), slider(2.0, 32.0, 2.0, 32.0, 0)),
                p("perChannel", "逐通道量化", Value::Bool(true), ParamUi::Checkbox),
            ],
            render: posterize,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: HOLOGRAM_ID,
            name: "全息投影",
            category: "风格化",
            params: vec![
                p("hologramColor", "全息光颜色", col(0.4, 0.87, 1.0), ParamUi::Color),
                p("scanlineDensity", "扫描线密度", num(200.0), slider(20.0, 800.0, 20.0, 800.0, 0)),
                p("scanlineStrength", "扫描线强度", num(0.6), slider(0.0, 1.0, 0.0, 1.0, 2)),
                p("flickerStrength", "闪烁强度", num(0.15), slider(0.0, 0.6, 0.0, 0.6, 2)),
                p("interferenceSpeed", "干扰速度", num(0.4), slider(0.0, 3.0, 0.0, 3.0, 2)),
                p("edgeStrength", "轮廓发光强度", num(2.0), slider(0.0, 6.0, 0.0, 6.0, 1)),
                p("darken", "背景压暗", num(0.7), slider(0.0, 1.0, 0.0, 1.0, 2)),
                p("seed", "随机种子", num(0.0), slider(0.0, 99.0, 0.0, 99.0, 0)),
            ],
            render: hologram,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: CRT_ID,
            name: "CRT 复古显像管",
            category: "风格化",
            params: vec![
                p("scanlines", "扫描线数量", num(240.0), slider(20.0, 900.0, 20.0, 900.0, 0)),
                p("scanDepth", "扫描线强度", num(0.35), slider(0.0, 1.0, 0.0, 1.0, 2)),
                p("curvature", "屏幕弯曲", num(0.12), slider(0.0, 0.6, 0.0, 0.6, 2)),
                p("bleed", "RGB 色彩偏移", num(1.5), slider(0.0, 10.0, 0.0, 10.0, 1)),
                p("flicker", "同步闪烁", num(0.04), slider(0.0, 0.3, 0.0, 0.3, 2)),
                p("vignette", "屏幕暗角", num(0.35), slider(0.0, 1.0, 0.0, 1.0, 2)),
            ],
            render: crt,
            gpu: false,
            float: true,
        },
    ]
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;
    use crate::{EffectEnv, Params};

    fn context(params: &Params, time: f64) -> EffectCtx<'_> {
        EffectCtx {
            params,
            time,
            layer_size: [80.0, 64.0],
            seed: 23,
            adjustment: false,
            env: EffectEnv::default(),
        }
    }

    fn params_for(id: &str) -> Params {
        match crate::find(id) {
            Some(spec) => Params {
                values: spec.params.iter()
                    .map(|param| (param.id.to_string(), param.default.clone()))
                    .collect::<HashMap<_, _>>(),
            },
            None => Params { values: HashMap::new() },
        }
    }

    fn fixture() -> effectcraft_raster::Image {
        let mut image = effectcraft_raster::Image::new(80, 64);
        for y in 0..64usize {
            for x in 0..80usize {
                image.data[y * 80 + x] = [
                    x as f32 / 79.0,
                    y as f32 / 63.0,
                    ((x * 3 + y * 5) % 80) as f32 / 79.0,
                    1.0,
                ];
            }
        }
        image
    }

    #[test]
    fn stylized_effects_are_registered_with_unique_localized_parameters() {
        for id in [CRYSTALLIZE_ID, DOT_MATRIX_ID, CRT_ID] {
            let Some(spec) = crate::find(id) else {
                continue;
            };
            assert_eq!(spec.category, "风格化");
            assert!(!spec.params.is_empty());
            let mut ids = std::collections::HashSet::new();
            assert!(spec.params.iter().all(|param| !param.name.is_empty() && ids.insert(param.id)));
        }
    }

    #[test]
    fn crystallize_and_led_panel_change_the_source_image() {
        for id in [CRYSTALLIZE_ID, DOT_MATRIX_ID] {
            let Some(spec) = crate::find(id) else { continue };
            let image = fixture();
            let input = image.data.clone();
            let output = (spec.render)(&context(&params_for(id), 0.0), Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
            assert!(output.img.data.iter().flatten().all(|value| value.is_finite()));
            let difference: f32 = output.img.data.iter().zip(input.iter())
                .map(|(a, b)| (a[0] - b[0]).abs() + (a[1] - b[1]).abs() + (a[2] - b[2]).abs())
                .sum();
            assert!(difference > 1.0, "{id} should produce a visible transformation");
        }
    }

    #[test]
    fn four_additional_nova_stylizers_are_registered_and_transform_images() {
        for id in [ASCII_ART_ID, POINTILLISM_ID, HEXAGONS_ID, HOLOGRAM_ID] {
            let Some(spec) = crate::find(id) else {
                assert!(false, "{id} not registered");
                continue;
            };
            assert_eq!(spec.category, "风格化");
            assert!(spec.params.iter().all(|param| !param.name.is_empty()));
            let image = fixture();
            let original = image.data.clone();
            let output = (spec.render)(&context(&params_for(id), 0.13), Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
            assert!(output.img.data.iter().flatten().all(|value| value.is_finite()), "{id} produced a non-finite pixel");
            assert_ne!(output.img.data, original, "{id} must visibly transform the image");
        }
    }

    #[test]
    fn hologram_is_declared_time_dependent() {
        assert!(crate::is_time_dependent(HOLOGRAM_ID));
    }

    #[test]
    fn six_additional_stylizers_are_registered_and_transform_images() {
        for id in [NEON_OUTLINE_ID, CROSS_HATCH_ID, OIL_PAINT_ID, GLITCH_ID, PIXELATE_ID, POSTERIZE_ID] {
            let Some(spec) = crate::find(id) else {
                assert!(false, "{id} not registered");
                continue;
            };
            assert_eq!(spec.category, "风格化");
            assert!(spec.params.iter().all(|param| !param.name.is_empty()));
            let image = fixture();
            let original = image.data.clone();
            let output = (spec.render)(&context(&params_for(id), 0.17), Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
            assert!(output.img.data.iter().flatten().all(|value| value.is_finite()), "{id} produced a non-finite pixel");
            assert_ne!(output.img.data, original, "{id} must visibly transform the image");
        }
    }

    #[test]
    fn digital_glitch_is_declared_time_dependent_and_animated() {
        assert!(crate::is_time_dependent(GLITCH_ID));
        let Some(spec) = crate::find(GLITCH_ID) else { return };
        let params = params_for(GLITCH_ID);
        let image = fixture();
        let a = (spec.render)(&context(&params, 0.0), Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        let b = (spec.render)(&context(&params, 0.173), Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_ne!(a.img.data, b.img.data);
    }

    #[test]
    fn pin_art_hyperspace_and_3d_rotate_render_effects() {
        for id in [PIN_ART_3D_ID, HYPERSPACE_3D_ID, ROTATE_3D_ID] {
            let Some(spec) = crate::find(id) else {
                assert!(false, "{id} not registered");
                continue;
            };
            let image = fixture();
            let original = image.data.clone();
            let output = (spec.render)(&context(&params_for(id), 0.19), Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
            assert!(output.img.data.iter().flatten().all(|value| value.is_finite()), "{id} produced a non-finite pixel");
            assert_ne!(output.img.data, original, "{id} must visibly transform the image");
            if id == PIN_ART_3D_ID || id == ROTATE_3D_ID {
                assert_eq!(spec.category, "三维");
            }
        }
    }

    #[test]
    fn hyperspace_is_declared_time_dependent() {
        assert!(crate::is_time_dependent(HYPERSPACE_3D_ID));
    }

    #[test]
    fn eight_more_archive_stylizers_transform_the_source() {
        for id in [LOW_POLY_ID, UM_OIL_PAINT_ID, BAYER_DITHER_ID, HALFTONE_PLUS_ID, CARTOON_OUTLINE_ID, PIXEL_SORT_GLITCH_ID, VHS_SCANLINE_ID, STARFIELD_ID] {
            let Some(spec)=crate::find(id) else {assert!(false,"{id} not registered");continue;};
            assert_eq!(spec.category,"风格化");
            let mut image=fixture();
            let mut params=params_for(id);
            if id==PIXEL_SORT_GLITCH_ID {
                for y in 0..64usize { for x in 0..80usize { image.data[y*80+x]=[((79-x) as f32)/79.0,((63-y) as f32)/63.0,0.5,1.0]; } }
                params.values.insert("threshold".into(),Value::Scalar(0.0));
            }
            if id==STARFIELD_ID { params.values.insert("density".into(),Value::Scalar(16.0)); }
            let original=image.data.clone();
            let output=(spec.render)(&context(&params,0.31),Buf{img:image,offset:[0.0,0.0],scale:1.0});
            assert!(output.img.data.iter().flatten().all(|v|v.is_finite()),"{id} produced non-finite pixels");
            assert_ne!(output.img.data,original,"{id} must visibly transform the input");
        }
    }

    #[test]
    fn vhs_and_starfield_are_declared_time_dependent() {
        assert!(crate::is_time_dependent(VHS_SCANLINE_ID));
        assert!(crate::is_time_dependent(STARFIELD_ID));
    }

    #[test]
    fn five_more_archive_stylizers_transform_the_source() {
        for id in [ORDERED_DITHER_ID,PIXEL_SORT_VERT_ID,HOLOMATRIX_II_ID,DEAD_PIXEL_ID,SYNTHWAVE_ID] {
            let Some(spec)=crate::find(id) else {assert!(false,"{id} not registered");continue;};
            assert_eq!(spec.category,"风格化");
            let image=fixture();
            let original=image.data.clone();
            let mut params=params_for(id);
            if id==DEAD_PIXEL_ID { params.values.insert("density".into(),Value::Scalar(0.8)); }
            let output=(spec.render)(&context(&params,0.42),Buf{img:image,offset:[0.0,0.0],scale:1.0});
            assert!(output.img.data.iter().flatten().all(|v|v.is_finite()),"{id} generated non-finite pixels");
            assert_ne!(output.img.data,original,"{id} did not transform source");
        }
    }

    #[test]
    fn holomatrix_and_synthwave_are_time_dependent() {
        assert!(crate::is_time_dependent(HOLOMATRIX_II_ID));
        assert!(crate::is_time_dependent(SYNTHWAVE_ID));
    }

    #[test]
    fn star_tunnel_3d_has_localized_camera_and_motion_controls() {
        let Some(spec)=crate::find(STAR_TUNNEL_3D_ID) else {assert!(false,"Star Tunnel not registered");return;};
        assert_eq!(spec.category,"三维");
        assert_eq!(spec.params.len(),23);
        assert!(spec.params.iter().all(|p|!p.name.is_empty()));
        let image=fixture();
        let original=image.data.clone();
        let output=(spec.render)(&context(&params_for(STAR_TUNNEL_3D_ID),0.4),Buf{img:image,offset:[0.0,0.0],scale:1.0});
        assert!(output.img.data.iter().flatten().all(|v|v.is_finite()));
        assert_ne!(output.img.data,original);
        assert!(crate::is_time_dependent(STAR_TUNNEL_3D_ID));
    }

    #[test]
    fn crt_is_declared_time_dependent_and_responds_to_time() {
        assert!(crate::is_time_dependent(CRT_ID));
        let Some(spec) = crate::find(CRT_ID) else { return };
        let params = params_for(CRT_ID);
        let image = fixture();
        let still = (spec.render)(&context(&params, 0.0), Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        let moving = (spec.render)(&context(&params, 0.071), Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_ne!(still.img.data, moving.img.data, "CRT flicker must vary with frame time");
    }
}
