//! Mobile-first LoopFlow and Lockdown render effects built on the native tracking meshes.

use effectcraft_keyframe::Value;
use effectcraft_project::ParamUi;
use effectcraft_track::Frame;
use effectcraft_track::loopflow::{LoopDirection, LoopFlowMesh};
use effectcraft_track::object_pose::{ModelPin, ObjectPinTracker};
use effectcraft_track::surface_lock::{SurfaceCorrespondence, SurfaceLockMesh};

use crate::{Buf, EffectCtx, EffectSpec, Image, MaskShape, num, p, popup, slider};

const LOOPFLOW_ID: &str = "ec.transition.loopflow";
const LOCKDOWN_ID: &str = "ec.distort.lockdown";

pub fn specs() -> Vec<EffectSpec> {
    vec![
        EffectSpec {
            id: LOOPFLOW_ID,
            name: "LoopFlow 双遮罩流动",
            category: "Transition",
            params: vec![
                p("startMask", "起始遮罩", Value::Enum(1), ParamUi::Mask),
                p("endMask", "结束遮罩", Value::Enum(2), ParamUi::Mask),
                p("duration", "循环时长（秒）", num(2.0), slider(0.05, 30.0, 0.1, 8.0, 2)),
                p("direction", "播放方向", Value::Enum(0), popup(&["正向循环", "反向循环", "往返循环"])),
                p("grid", "网格密度", num(32.0), slider(8.0, 128.0, 8.0, 64.0, 0)),
                p("matchedPoints", "遮罩匹配点数", num(64.0), slider(8.0, 256.0, 8.0, 128.0, 0)),
                p("amount", "流动强度", num(100.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
            ],
            render: render_loopflow,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: LOCKDOWN_ID,
            name: "Lockdown 表面锁定",
            category: "Distort",
            params: vec![
                p("surfaceMask", "锁定表面遮罩", Value::Enum(1), ParamUi::Mask),
                p("referenceTime", "参考帧时间（秒）", num(0.0), slider(0.0, 600.0, 0.0, 30.0, 2)),
                p("grid", "变形网格密度", num(32.0), slider(8.0, 128.0, 8.0, 64.0, 0)),
                p("trackingGrid", "表面特征采样密度", num(5.0), slider(2.0, 12.0, 2.0, 8.0, 0)),
                p("strength", "表面锁定强度", num(100.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
            ],
            render: render_lockdown,
            gpu: false,
            float: true,
        },
    ]
}

fn selected_mask<'a>(ctx: &EffectCtx<'a>, index: u32) -> Option<&'a MaskShape> {
    if index == 0 { return None; }
    ctx.env.masks.get((index - 1) as usize)
        .filter(|mask| mask.closed && !mask.inverted && mask.points.len() >= 3)
}

fn mask_in_buffer(mask: &MaskShape, buffer: &Buf) -> Vec<[f64; 2]> {
    mask.points.iter().map(|point| {
        let (x, y) = buffer.to_px(*point);
        [x, y]
    }).collect()
}

fn render_loopflow(ctx: &EffectCtx<'_>, mut buffer: Buf) -> Buf {
    let start_id = ctx.params.e("startMask");
    let end_id = ctx.params.e("endMask");
    let Some(start_mask) = selected_mask(ctx, start_id) else { return buffer };
    let Some(end_mask) = selected_mask(ctx, end_id) else { return buffer };
    if start_id == end_id || buffer.img.is_empty() { return buffer; }

    let start = mask_in_buffer(start_mask, &buffer);
    let end = mask_in_buffer(end_mask, &buffer);
    let size = [buffer.img.width as f64, buffer.img.height as f64];
    let grid = (ctx.params.f("grid").round() as usize).clamp(4, 256);
    let matched = (ctx.params.f("matchedPoints").round() as usize).clamp(3, 512);
    let Ok(mesh) = LoopFlowMesh::build(&start, &end, size, grid, grid, matched) else {
        return buffer;
    };
    let direction = match ctx.params.e("direction") {
        1 => LoopDirection::Reverse,
        2 => LoopDirection::PingPong,
        _ => LoopDirection::Forward,
    };
    let progress = LoopFlowMesh::progress_at(ctx.time, ctx.params.f("duration").max(0.05), direction)
        * (ctx.params.f("amount") / 100.0).clamp(0.0, 1.0);
    if let Ok(output) = mesh.render(&buffer.img, progress) {
        buffer.img = output;
    }
    buffer
}

fn point_inside_polygon(polygon: &[[f64; 2]], point: [f64; 2]) -> bool {
    if polygon.len() < 3 { return false; }
    let mut inside = false;
    let mut previous = polygon.len() - 1;
    for current in 0..polygon.len() {
        let a = polygon[current];
        let b = polygon[previous];
        let crosses = (a[1] > point[1]) != (b[1] > point[1])
            && point[0] < (b[0] - a[0]) * (point[1] - a[1]) / (b[1] - a[1] + 1e-12) + a[0];
        if crosses { inside = !inside; }
        previous = current;
    }
    inside
}

fn sample_surface_pins(mask: &[[f64; 2]], density: usize) -> (Vec<ModelPin>, usize) {
    let mut pins = Vec::new();
    let stride = (mask.len() / 48).max(1);
    for point in mask.iter().step_by(stride).take(64) {
        if point[0].is_finite() && point[1].is_finite() {
            pins.push(ModelPin { object_point: [point[0], point[1], 0.0], image_point: *point });
        }
    }
    let boundary_count = pins.len();
    if boundary_count < 3 { return (Vec::new(), 0); }

    let min_x = mask.iter().map(|point| point[0]).fold(f64::INFINITY, f64::min);
    let max_x = mask.iter().map(|point| point[0]).fold(f64::NEG_INFINITY, f64::max);
    let min_y = mask.iter().map(|point| point[1]).fold(f64::INFINITY, f64::min);
    let max_y = mask.iter().map(|point| point[1]).fold(f64::NEG_INFINITY, f64::max);
    let density = density.clamp(2, 12);
    for row in 0..density {
        for column in 0..density {
            let point = [
                min_x + (column as f64 + 0.5) * (max_x - min_x) / density as f64,
                min_y + (row as f64 + 0.5) * (max_y - min_y) / density as f64,
            ];
            if point_inside_polygon(mask, point) {
                pins.push(ModelPin { object_point: [point[0], point[1], 0.0], image_point: point });
            }
        }
    }
    (pins, boundary_count)
}

fn render_lockdown(ctx: &EffectCtx<'_>, buffer: Buf) -> Buf {
    let Some(mask) = selected_mask(ctx, ctx.params.e("surfaceMask")) else { return buffer };
    let Some(host) = ctx.env.host else { return buffer };
    if buffer.img.is_empty() { return buffer; }

    let reference_time = ctx.params.f("referenceTime");
    if !reference_time.is_finite() { return buffer; }
    let current = host.self_at(ctx.time, ctx.env.effect_index).unwrap_or_else(|| buffer.clone());
    let Some(reference) = host.self_at(reference_time, ctx.env.effect_index) else { return buffer };
    if current.img.is_empty() || reference.img.is_empty() { return buffer; }

    let (pins, boundary_count) = sample_surface_pins(&mask.points, ctx.params.f("trackingGrid").round() as usize);
    if pins.len() < 6 || boundary_count < 3 { return buffer; }
    let current_frame = Frame { img: &current.img, offset: current.offset };
    let reference_frame = Frame { img: &reference.img, offset: reference.offset };
    let Ok(mut tracker) = ObjectPinTracker::new(&current_frame, pins) else { return buffer };
    let Ok(observations) = tracker.step(&reference_frame) else { return buffer };
    if observations.len() < 6 { return buffer; }

    let reference_mask: Vec<[f64; 2]> = observations.iter().take(boundary_count)
        .map(|observation| {
            let (x, y) = reference.to_px(observation.image_point);
            [x, y]
        })
        .collect();
    if reference_mask.len() < 3 { return buffer; }
    let correspondences: Vec<SurfaceCorrespondence> = observations.iter().map(|observation| {
        let (rx, ry) = reference.to_px(observation.image_point);
        let (tx, ty) = current.to_px([observation.object_point[0], observation.object_point[1]]);
        SurfaceCorrespondence {
            reference: [rx, ry],
            tracked: [tx, ty],
            confidence: observation.confidence.clamp(0.0, 1.0),
        }
    }).collect();
    let size = [current.img.width as f64, current.img.height as f64];
    let grid = (ctx.params.f("grid").round() as usize).clamp(4, 256);
    let Ok(mesh) = SurfaceLockMesh::build(&reference_mask, &correspondences, size, grid, grid) else {
        return buffer;
    };
    let amount = (ctx.params.f("strength") / 100.0).clamp(0.0, 1.0);
    let Ok(output) = mesh.render(&current.img, amount) else { return buffer };
    let mut result = current;
    result.img = output;
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;
    use crate::{EffectEnv, Params};

    fn mask(points: Vec<[f64; 2]>, name: &str) -> MaskShape {
        MaskShape { name: name.to_string(), points, closed: true, inverted: false }
    }

    #[test]
    fn loopflow_builtin_renders_from_two_enabled_masks() {
        let mut image = Image::new(64, 64);
        for y in 0..64 {
            for x in 0..64 {
                image.set(x, y, [x as f32 / 64.0, y as f32 / 64.0, 0.2, 1.0]);
            }
        }
        let masks = [
            mask(vec![[8.0,8.0],[28.0,8.0],[28.0,28.0],[8.0,28.0],], "start"),
            mask(vec![[30.0,8.0],[50.0,8.0],[50.0,28.0],[30.0,28.0],], "end"),
        ];
        let mut values = std::collections::HashMap::new();
        values.insert("startMask".to_string(), Value::Enum(1));
        values.insert("endMask".to_string(), Value::Enum(2));
        values.insert("duration".to_string(), Value::Scalar(2.0));
        values.insert("direction".to_string(), Value::Enum(0));
        values.insert("grid".to_string(), Value::Scalar(24.0));
        values.insert("matchedPoints".to_string(), Value::Scalar(64.0));
        values.insert("amount".to_string(), Value::Scalar(100.0));
        let params = Params { values };
        let ctx = EffectCtx {
            params: &params, time: 1.0, layer_size: [64.0,64.0], seed: 1,
            adjustment: false, env: crate::EffectEnv { masks: &masks, frame_rate: 30.0, ..Default::default() }
        };
        let original = image.clone();
        let buffer = Buf { img: image, offset: [0.0,0.0], scale: 1.0 };
        let output = render_loopflow(&ctx, buffer);
        assert_ne!(output.img.data, original.data, "the two-mask flow must move pixels");
    }

    #[test]
    fn lockdown_passes_through_without_host_reference() {
        let masks = [mask(vec![[4.0,4.0],[60.0,4.0],[60.0,60.0],[4.0,60.0]], "surface")];
        let mut values = std::collections::HashMap::new();
        values.insert("surfaceMask".to_string(), Value::Enum(1));
        values.insert("referenceTime".to_string(), Value::Scalar(0.0));
        values.insert("grid".to_string(), Value::Scalar(16.0));
        values.insert("trackingGrid".to_string(), Value::Scalar(4.0));
        values.insert("strength".to_string(), Value::Scalar(100.0));
        let params = Params { values };
        let ctx = EffectCtx {
            params: &params, time: 1.0, layer_size: [64.0,64.0], seed: 1,
            adjustment: false, env: crate::EffectEnv { masks: &masks, ..Default::default() }
        };
        let buffer = Buf { img: Image::new(64,64), offset: [0.0,0.0], scale: 1.0 };
        let output = render_lockdown(&ctx, buffer.clone());
        assert_eq!(output.img.data, buffer.img.data, "without a reference host frame the effect must safely pass through");
    }
}
