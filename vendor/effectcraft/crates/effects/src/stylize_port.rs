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
                assert!(false, "missing stylized effect {id}");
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
