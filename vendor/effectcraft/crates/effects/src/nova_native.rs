//! Native CPU implementation of Nova archive effects whose image-stage shader contract
//! can be reproduced without an external GPU runtime. Controls mirror the source XML.
use effectcraft_keyframe::Value;
use effectcraft_project::ParamUi;

use crate::{Buf, EffectCtx, EffectSpec, col, num, p, slider};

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

pub(crate) fn specs() -> Vec<EffectSpec> {
    vec![EffectSpec {
        id: "nova.effect.vignette",
        name: "Vignette",
        category: "Color Correction",
        params: vec![
            p("center", "Center", Value::Vec2([0.5, 0.5]), ParamUi::Point),
            p("radius", "Radius", num(0.75), slider(0.0, 2.0, 0.0, 2.0, 2)),
            p("softness", "Softness", num(0.45), slider(0.01, 1.5, 0.01, 1.5, 2)),
            p("amount", "Amount", num(0.7), slider(0.0, 1.0, 0.0, 1.0, 2)),
            p("tint", "Tint", col(0.0, 0.0, 0.0), ParamUi::Color),
        ],
        render: vignette,
        gpu: false,
        float: true,
    }, EffectSpec {
        id: "nova.effect.capcut.posterize",
        name: "Posterize (CapCut)",
        category: "Stylize",
        params: vec![p("levels", "Levels", num(6.0), slider(2.0, 16.0, 2.0, 16.0, 0))],
        render: capcut_posterize,
        gpu: false,
        float: true,
    }, EffectSpec {
        id: "gm.custom.scanlines",
        name: "Scanlines",
        category: "Stylize",
        params: vec![
            p("density", "Density", num(400.0), slider(50.0, 2000.0, 50.0, 2000.0, 0)),
            p("strength", "Strength", num(0.35), slider(0.0, 1.0, 0.0, 1.0, 2)),
            p("roll", "Roll Speed", num(0.0), slider(0.0, 20.0, 0.0, 20.0, 2)),
            p("mixAmt", "Effect Strength", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
        ],
        render: scanlines,
        gpu: false,
        float: true,
    }]
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Params;
    use std::collections::HashMap;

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
}
