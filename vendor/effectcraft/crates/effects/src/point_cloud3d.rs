//! Native 3D point-cloud / Gaussian-splat renderer for the Nova archive effect.
//!
//! The renderer preserves the archive's single-image-stage parameter contract while drawing
//! bounded Gaussian splats directly into the layer buffer. It avoids a per-output-pixel scan of
//! all particles, which would be prohibitively expensive on mobile CPUs.

use effectcraft_keyframe::Value;
use effectcraft_project::ParamUi;

use crate::{Buf, EffectCtx, EffectSpec, num, p, slider};

pub(crate) const POINT_CLOUD_3D_ID: &str = "com.alightcreative.effects.3d_point_cloud";

#[inline]
fn rotate_point(mut v: [f64; 3], rx: f64, ry: f64, rz: f64) -> [f64; 3] {
    // Match the source shader's combined matrix: Ry * Rx * Rz.
    let (sz, cz) = rz.sin_cos();
    v = [v[0] * cz - v[1] * sz, v[0] * sz + v[1] * cz, v[2]];
    let (sx, cx) = rx.sin_cos();
    v = [v[0], v[1] * cx - v[2] * sx, v[1] * sx + v[2] * cx];
    let (sy, cy) = ry.sin_cos();
    [v[0] * cy + v[2] * sy, v[1], -v[0] * sy + v[2] * cy]
}

fn point_cloud_3d(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let width = buf.img.width as usize;
    let height = buf.img.height as usize;
    if width == 0 || height == 0 || buf.img.data.len() != width.saturating_mul(height) {
        return buf;
    }

    let strength = ctx.params.f("strength").clamp(0.0, 1.0);
    if strength <= 1e-8 {
        return buf;
    }

    let layer_w = ctx.layer_size[0].max(1.0);
    let layer_h = ctx.layer_size[1].max(1.0);
    let aspect = (layer_w / layer_h).clamp(0.1, 10.0);
    let scale = if buf.scale.is_finite() && buf.scale > 0.0 { buf.scale } else { 1.0 };
    let offset = buf.offset;
    let density = ctx.params.f("density").round().clamp(10.0, 80.0) as usize;
    let grid_steps = density.saturating_sub(1).max(1) as f64;
    let part_size = ctx.params.f("partSize").clamp(0.001, 0.1);
    let depth_frequency = ctx.params.f("depthFreq").clamp(0.0, 5.0);
    let intensity = ctx.params.f("intensity").clamp(0.0, 2.0) as f32;
    let position = [
        ctx.params.f("posX") * aspect,
        ctx.params.f("posY"),
        ctx.params.f("posZ"),
    ];
    let rx = ctx.params.f("rotX").to_radians();
    let ry = ctx.params.f("rotY").to_radians();
    let rz = ctx.params.f("rotZ").to_radians();
    let original = buf.img.data.clone();
    let mut radiance = vec![[0.0f32; 3]; width * height];

    // Source shader samples a regular 2D grid, then extrudes each sample along Z by luminance.
    // 10..80 steps bounds work to at most 6,400 particles per frame.
    for gy in 0..density {
        let v = gy as f64 / grid_steps;
        for gx in 0..density {
            let u = gx as f64 / grid_steps;
            let source_x = ((u * layer_w * scale + offset[0] - 0.5).round() as isize)
                .clamp(0, width as isize - 1) as usize;
            let source_y = ((v * layer_h * scale + offset[1] - 0.5).round() as isize)
                .clamp(0, height as isize - 1) as usize;
            let sample = original[source_y * width + source_x];
            let alpha = sample[3].clamp(0.0, 1.0);
            if alpha < 0.01 {
                continue;
            }

            let luminance = (sample[0] * 0.299 + sample[1] * 0.587 + sample[2] * 0.114) as f64;
            let point = [
                (u - 0.5) * 2.0 * aspect,
                (v - 0.5) * 2.0,
                (luminance - 0.5) * depth_frequency,
            ];
            let mut point = rotate_point(point, rx, ry, rz);
            point[0] += position[0];
            point[1] += position[1];

            // Camera is at (0, 0, -2.5 + posZ), looking along +Z.
            let view_z = point[2] + 2.5 - position[2];
            if view_z <= 0.1 || !view_z.is_finite() {
                continue;
            }
            let projected_x = point[0] / view_z;
            let projected_y = point[1] / view_z;
            let center_x = (projected_x / (2.0 * aspect) + 0.5) * layer_w * scale + offset[0] - 0.5;
            let center_y = (0.5 - projected_y * 0.5) * layer_h * scale + offset[1] - 0.5;
            if !center_x.is_finite() || !center_y.is_finite() {
                continue;
            }

            let gaussian_size = part_size / view_z;
            // Keep the Gaussian footprint mobile-safe even for extreme size / camera values.
            let sigma_x = (gaussian_size * layer_w * scale / (2.0 * aspect)).clamp(0.35, 10.0);
            let sigma_y = (gaussian_size * layer_h * scale * 0.5).clamp(0.35, 10.0);
            let radius_x = (sigma_x * 3.0).ceil() as isize;
            let radius_y = (sigma_y * 3.0).ceil() as isize;
            if center_x < -(radius_x as f64) || center_y < -(radius_y as f64)
                || center_x >= width as f64 + radius_x as f64
                || center_y >= height as f64 + radius_y as f64
            {
                continue;
            }

            let x0 = (center_x.floor() as isize - radius_x).max(0);
            let y0 = (center_y.floor() as isize - radius_y).max(0);
            let x1 = (center_x.ceil() as isize + radius_x).min(width as isize - 1);
            let y1 = (center_y.ceil() as isize + radius_y).min(height as isize - 1);
            let energy = intensity * alpha;
            for py in y0..=y1 {
                let dy = (py as f64 - center_y) / sigma_y;
                for px in x0..=x1 {
                    let dx = (px as f64 - center_x) / sigma_x;
                    let weight = (-dx.mul_add(dx, dy * dy)).exp() as f32;
                    if weight < 0.001 {
                        continue;
                    }
                    let pixel = &mut radiance[py as usize * width + px as usize];
                    let contribution = weight * energy;
                    for channel in 0..3 {
                        pixel[channel] += sample[channel] * contribution;
                    }
                }
            }
        }
    }

    // Match the source shader's Reinhard tone map and display gamma before mixing the source.
    let mix = strength as f32;
    for (index, dst) in buf.img.data.iter_mut().enumerate() {
        let src = original[index];
        for channel in 0..3 {
            let hdr = radiance[index][channel].max(0.0);
            let tone_mapped = (hdr / (1.0 + hdr)).powf(1.0 / 2.2);
            dst[channel] = src[channel] * (1.0 - mix) + tone_mapped * mix;
        }
        dst[3] = src[3] + (1.0 - src[3]) * mix;
    }
    buf
}

pub fn specs() -> Vec<EffectSpec> {
    vec![EffectSpec {
        id: POINT_CLOUD_3D_ID,
        name: "3D 点云（高斯泼溅）",
        category: "三维",
        params: vec![
            p("strength", "点云混合强度", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
            p("density", "粒子网格密度", num(40.0), slider(10.0, 80.0, 10.0, 80.0, 0)),
            p("partSize", "粒子尺寸", num(0.025), slider(0.001, 0.1, 0.001, 0.1, 3)),
            p("depthFreq", "亮度深度幅度", num(1.5), slider(0.0, 5.0, 0.0, 5.0, 2)),
            p("intensity", "粒子发光强度", num(0.4), slider(0.0, 2.0, 0.0, 2.0, 2)),
            p("posX", "物体 X 位置", num(0.0), slider(-5.0, 5.0, -5.0, 5.0, 2)),
            p("posY", "物体 Y 位置", num(0.0), slider(-5.0, 5.0, -5.0, 5.0, 2)),
            p("posZ", "相机 Z 位置", num(0.0), slider(-5.0, 5.0, -5.0, 5.0, 2)),
            p("rotX", "X 轴旋转", num(0.0), ParamUi::Angle),
            p("rotY", "Y 轴旋转", num(0.0), ParamUi::Angle),
            p("rotZ", "Z 轴旋转", num(0.0), ParamUi::Angle),
        ],
        render: point_cloud_3d,
        gpu: false,
        float: true,
    }]
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;

    use crate::{EffectEnv, Params};

    fn test_context(params: &Params) -> EffectCtx<'_> {
        EffectCtx {
            params,
            time: 0.0,
            layer_size: [72.0, 48.0],
            seed: 17,
            adjustment: false,
            env: EffectEnv::default(),
        }
    }

    fn defaults() -> Params {
        match crate::find(POINT_CLOUD_3D_ID) {
            Some(spec) => Params {
                values: spec.params.iter()
                    .map(|param| (param.id.to_string(), param.default.clone()))
                    .collect::<HashMap<_, _>>(),
            },
            None => Params { values: HashMap::new() },
        }
    }

    #[test]
    fn point_cloud_is_registered_with_localized_controls() {
        let Some(spec) = crate::find(POINT_CLOUD_3D_ID) else {
            assert!(false, "3D point cloud is not registered");
            return;
        };
        assert_eq!(spec.category, "三维");
        assert_eq!(spec.name, "3D 点云（高斯泼溅）");
        assert_eq!(spec.params.len(), 11);
        assert!(spec.params.iter().all(|param| !param.name.is_empty()));
    }

    #[test]
    fn zero_strength_is_an_exact_passthrough() {
        let params = defaults();
        let image = effectcraft_raster::Image::filled(72, 48, [0.35, 0.55, 0.75, 1.0]);
        let input = image.data.clone();
        let Some(spec) = crate::find(POINT_CLOUD_3D_ID) else { return };
        let output = (spec.render)(&test_context(&params), Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(output.img.data, input);
    }

    #[test]
    fn point_cloud_projects_and_rotates_luminance_particles() {
        let Some(spec) = crate::find(POINT_CLOUD_3D_ID) else { return };
        let mut params = defaults();
        params.values.insert("strength".into(), Value::Scalar(1.0));
        params.values.insert("density".into(), Value::Scalar(32.0));
        params.values.insert("partSize".into(), Value::Scalar(0.045));
        params.values.insert("intensity".into(), Value::Scalar(1.4));

        let mut image = effectcraft_raster::Image::new(72, 48);
        for y in 0..48usize {
            for x in 0..72usize {
                image.data[y * 72 + x] = [
                    x as f32 / 71.0,
                    y as f32 / 47.0,
                    (x + y) as f32 / 119.0,
                    1.0,
                ];
            }
        }
        let input = image.data.clone();
        let straight = (spec.render)(&test_context(&params), Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        assert!(straight.img.data.iter().flatten().all(|value| value.is_finite()));
        let total_change: f32 = straight.img.data.iter().zip(input.iter())
            .map(|(a, b)| (a[0] - b[0]).abs() + (a[1] - b[1]).abs() + (a[2] - b[2]).abs())
            .sum();
        assert!(total_change > 0.5, "point-cloud rendering must change the image");

        params.values.insert("rotY".into(), Value::Scalar(55.0));
        let rotated = (spec.render)(&test_context(&params), Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_ne!(straight.img.data, rotated.img.data, "3D rotation must change projected particles");
    }
}
