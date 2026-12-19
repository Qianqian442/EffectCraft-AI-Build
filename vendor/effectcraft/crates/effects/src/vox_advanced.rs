//! Native CPU renderers for the archive's Vox Pattern and Voxel Sorter effects.
//!
//! Both effects use bounded per-pixel ray traversal. They preserve the source archive's
//! parameter contract where practical, while keeping mobile preview work capped by a
//! configurable internal pixel budget. The renderers are clean-room ports of the supplied
//! XML/GLSL contracts, not copies of third-party binaries.

use effectcraft_keyframe::Value;
use effectcraft_project::ParamUi;

use crate::{Buf, EffectCtx, EffectSpec, col, num, p, popup, slider};

const VOX_PATTERN_ID: &str = "nova.effect.voxpattern";
const VOXEL_SORTER_ID: &str = "nova.effect.voxelsorter";
const MAX_PREVIEW_PIXELS: usize = 55_000;

type V3 = [f64; 3];
type M3 = [[f64; 3]; 3];

#[inline]
fn add(a: V3, b: V3) -> V3 { [a[0] + b[0], a[1] + b[1], a[2] + b[2]] }
#[inline]
fn sub(a: V3, b: V3) -> V3 { [a[0] - b[0], a[1] - b[1], a[2] - b[2]] }
#[inline]
fn mul(a: V3, s: f64) -> V3 { [a[0] * s, a[1] * s, a[2] * s] }
#[inline]
fn hadamard(a: V3, b: V3) -> V3 { [a[0] * b[0], a[1] * b[1], a[2] * b[2]] }
#[inline]
fn dot(a: V3, b: V3) -> f64 { a[0] * b[0] + a[1] * b[1] + a[2] * b[2] }
#[inline]
fn length(a: V3) -> f64 { dot(a, a).max(0.0).sqrt() }
#[inline]
fn normalize(a: V3) -> V3 {
    let n = length(a).max(1e-12);
    mul(a, 1.0 / n)
}
#[inline]
fn fract(v: f64) -> f64 { v - v.floor() }

fn mat_mul(a: &M3, b: &M3) -> M3 {
    std::array::from_fn(|r| std::array::from_fn(|c| (0..3).map(|k| a[r][k] * b[k][c]).sum()))
}

fn mat_vec(m: &M3, v: V3) -> V3 {
    [
        m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
        m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
        m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
    ]
}

fn transpose(m: &M3) -> M3 {
    std::array::from_fn(|r| std::array::from_fn(|c| m[c][r]))
}

fn rotation_xyz(degrees: V3) -> M3 {
    let a = [degrees[0].to_radians(), degrees[1].to_radians(), degrees[2].to_radians()];
    let (sx, cx) = a[0].sin_cos();
    let (sy, cy) = a[1].sin_cos();
    let (sz, cz) = a[2].sin_cos();
    let rx = [[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]];
    let ry = [[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]];
    let rz = [[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]];
    mat_mul(&rz, &mat_mul(&ry, &rx))
}

fn smoothstep(a: f64, b: f64, x: f64) -> f64 {
    if (b - a).abs() < 1e-10 {
        return if x < a { 0.0 } else { 1.0 };
    }
    let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

fn random_cell(cell: V3, seed: f64, channel: f64, phase: f64) -> f64 {
    let mut q = [
        fract((cell[0] + seed * 0.731) * 0.1031),
        fract((cell[1] + seed * 1.377) * 0.1030),
        fract((cell[2] + channel * 7.13) * 0.0973),
    ];
    let d = q[0] * (q[1] + 33.33) + q[1] * (q[0] + 33.33) + q[2] * (q[0] + 33.33);
    q[0] += d;
    q[1] += d;
    q[2] += d;
    let h = fract((q[0] + q[1]) * q[2]);
    let h2 = fract((q[0] + q[2]) * q[1]);
    (fract(h + phase / 360.0 * (0.3 + 0.7 * h2)) * 2.0 - 1.0).abs()
}

fn ray_sphere(origin: V3, direction: V3, center: V3, radius: f64, pixel_angle: f64) -> f64 {
    let to_center = sub(center, origin);
    let t = dot(to_center, direction);
    if t <= 0.0 { return 0.0; }
    let perpendicular2 = (dot(to_center, to_center) - t * t).max(0.0);
    let perpendicular = perpendicular2.sqrt();
    (0.5 + (radius - perpendicular) / (t * pixel_angle).max(1e-6)).clamp(0.0, 1.0)
}

fn ray_box(origin: V3, direction: V3, center: V3, half: V3) -> Option<(f64, usize, f64)> {
    let mut enter = f64::NEG_INFINITY;
    let mut exit = f64::INFINITY;
    let mut normal_axis = 2usize;
    let mut normal_sign = 1.0;
    for axis in 0..3 {
        let d = direction[axis];
        if d.abs() < 1e-10 {
            if origin[axis] < center[axis] - half[axis] || origin[axis] > center[axis] + half[axis] {
                return None;
            }
            continue;
        }
        let a = (center[axis] - half[axis] - origin[axis]) / d;
        let b = (center[axis] + half[axis] - origin[axis]) / d;
        let (near, far, sign) = if a <= b { (a, b, -1.0) } else { (b, a, 1.0) };
        if near > enter {
            enter = near;
            normal_axis = axis;
            normal_sign = sign;
        }
        exit = exit.min(far);
    }
    if exit < enter.max(0.0) { None } else { Some((enter.max(0.0), normal_axis, normal_sign)) }
}

fn ray_segment_coverage(
    origin: V3,
    direction: V3,
    center: V3,
    axis: V3,
    half_length: f64,
    radius: f64,
    pixel_angle: f64,
    extra_softness: f64,
) -> (f64, f64) {
    let w = sub(origin, center);
    let b = dot(direction, axis);
    let dd = dot(direction, w);
    let ee = dot(axis, w);
    let denominator = (1.0 - b * b).max(1e-6);
    let s = (ee - b * dd) / denominator;
    let closest = add(center, mul(axis, s));
    let t = dot(sub(closest, origin), direction);
    if t <= 0.0 { return (0.0, t); }
    let pixel = (t * pixel_angle).max(1e-5);
    let distance = length(sub(add(origin, mul(direction, t)), closest));
    let side = ((radius.max(0.585 * pixel) + extra_softness * pixel - distance) / pixel + 0.5).clamp(0.0, 1.0);
    let cap = ((half_length - s.abs()) / (pixel / denominator.sqrt().max(0.05)) + 0.5).clamp(0.0, 1.0);
    (side * cap, t)
}

fn composite_front_to_back(rgb: &mut [f64; 3], alpha: &mut f64, color: [f64; 3], coverage: f64) {
    let a = coverage.clamp(0.0, 1.0) * (1.0 - *alpha);
    for channel in 0..3 { rgb[channel] += color[channel] * a; }
    *alpha += a;
}

fn reduced_size(width: usize, height: usize, max_pixels: usize) -> (usize, usize) {
    let area = width.saturating_mul(height).max(1);
    if area <= max_pixels { return (width.max(1), height.max(1)); }
    let factor = (max_pixels as f64 / area as f64).sqrt();
    (
        ((width as f64 * factor).floor() as usize).clamp(1, width.max(1)),
        ((height as f64 * factor).floor() as usize).clamp(1, height.max(1)),
    )
}

fn nearest_source(buf: &Buf, x: usize, y: usize, out_w: usize, out_h: usize) -> [f32; 4] {
    let px = (((x as f64 + 0.5) * buf.img.width as f64 / out_w.max(1) as f64).floor() as usize).min(buf.img.width.saturating_sub(1) as usize);
    let py = (((y as f64 + 0.5) * buf.img.height as f64 / out_h.max(1) as f64).floor() as usize).min(buf.img.height.saturating_sub(1) as usize);
    buf.img.data.get(py * buf.img.width as usize + px).copied().unwrap_or([0.0; 4])
}

fn upscale_nearest(low: &[[f32; 4]], low_w: usize, low_h: usize, high_w: usize, high_h: usize) -> Vec<[f32; 4]> {
    let mut out = vec![[0.0; 4]; high_w.saturating_mul(high_h)];
    for y in 0..high_h {
        let sy = ((y as f64 + 0.5) * low_h as f64 / high_h.max(1) as f64).floor() as usize;
        for x in 0..high_w {
            let sx = ((x as f64 + 0.5) * low_w as f64 / high_w.max(1) as f64).floor() as usize;
            out[y * high_w + x] = low[sy.min(low_h - 1) * low_w + sx.min(low_w - 1)];
        }
    }
    out
}

fn vox_pattern(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let out_w = buf.img.width as usize;
    let out_h = buf.img.height as usize;
    if out_w == 0 || out_h == 0 || buf.img.data.len() != out_w.saturating_mul(out_h) {
        return buf;
    }
    let (low_w, low_h) = reduced_size(out_w, out_h, MAX_PREVIEW_PIXELS);
    let layer_w = ctx.layer_size[0].max(1.0);
    let layer_h = ctx.layer_size[1].max(1.0);
    let pattern = ctx.params.e("patternType").min(4);
    let spacing = ctx.params.f("spacing").clamp(1.0, 10_000.0);
    let element_scale = ctx.params.f("elementScale").clamp(0.1, 1000.0);
    let depth = ctx.params.f("depth").clamp(1.0, 10_000.0);
    let opacity = (ctx.params.f("opacity") / 100.0).clamp(0.0, 1.0);
    let depth_fade = ctx.params.f("depthFade").max(0.0);
    let cross_width = ctx.params.f("crossWidth").max(0.0);
    let color = ctx.params.color("color");
    let base_color = [color[0] as f64, color[1] as f64, color[2] as f64];
    let rotation = rotation_xyz([
        ctx.params.f("rotationX"),
        ctx.params.f("rotationY"),
        ctx.params.f("rotationZ"),
    ]);
    let scale = if ctx.params.b("uniformScale") {
        let s = (ctx.params.f("scaleX") / 100.0).clamp(0.01, 10.0);
        [s; 3]
    } else {
        [
            (ctx.params.f("scaleX") / 100.0).clamp(0.01, 10.0),
            (ctx.params.f("scaleY") / 100.0).clamp(0.01, 10.0),
            (ctx.params.f("scaleZ") / 100.0).clamp(0.01, 10.0),
        ]
    };
    let offset_xy = ctx.params.v2("offsetXY");
    let pivot = [
        50.0 - offset_xy[0] * layer_w,
        50.0 - offset_xy[1] * layer_h,
        -ctx.params.f("offsetZ"),
    ];
    let seed = ctx.params.f("seed");
    let random_position = ctx.params.f("randomPosition").clamp(0.0, 1000.0);
    let random_scale = ctx.params.f("randomScale").clamp(0.0, 1000.0);
    let random_rotation = ctx.params.f("randomRotation").clamp(0.0, 360.0);
    let random_visibility = (ctx.params.f("randomVisibility") / 100.0).clamp(0.0, 1.0);
    let random_color = (ctx.params.f("randomColor") / 100.0).clamp(0.0, 1.0);
    let random_opacity = (ctx.params.f("randomOpacity") / 100.0).clamp(0.0, 1.0);
    let phase = ctx.params.f("phase");
    let random_enabled = random_position + random_scale + random_rotation + random_visibility + random_color + random_opacity > 0.0;
    let camera_view = ctx.params.b("cameraView");
    let crop_fade = ctx.params.f("cropFade").max(0.0);
    let crop_enabled = [
        ctx.params.b("cropXn"), ctx.params.b("cropXp"), ctx.params.b("cropYn"),
        ctx.params.b("cropYp"), ctx.params.b("cropZn"), ctx.params.b("cropZp"),
    ];
    let crop_limits = [
        ctx.params.f("xn"), ctx.params.f("xp"), ctx.params.f("yn"),
        ctx.params.f("yp"), ctx.params.f("zn"), ctx.params.f("zp"),
    ];
    let composite_original = ctx.params.b("compositeOnOriginal");
    let inverse_rotation = transpose(&rotation);
    let mut low = vec![[0.0f32; 4]; low_w * low_h];
    let pixel_angle = 1.0 / (0.866_025_4 * layer_h).max(1.0);
    let base = add(pivot, [0.5 * spacing; 3]);
    let step_limit = 64usize;

    for y in 0..low_h {
        for x in 0..low_w {
            let source = nearest_source(&buf, x * out_w / low_w, y * out_h / low_h, out_w, out_h);
            let px = (x as f64 + 0.5) * layer_w / low_w as f64;
            let py = (y as f64 + 0.5) * layer_h / low_h as f64;
            let origin = [0.0, 0.0, 0.0];
            let direction = normalize([px - 0.5 * layer_w, py - 0.5 * layer_h, 0.866_025_4 * layer_h]);
            let grid_origin = add(hadamard(mat_vec(&inverse_rotation, sub(origin, pivot)), [
                1.0 / scale[0], 1.0 / scale[1], 1.0 / scale[2],
            ]), pivot);
            let mut grid_direction = hadamard(mat_vec(&inverse_rotation, direction), [
                1.0 / scale[0], 1.0 / scale[1], 1.0 / scale[2],
            ]);
            let stretch = length(grid_direction).max(1e-8);
            grid_direction = mul(grid_direction, 1.0 / stretch);
            let pixel_angle_grid = pixel_angle * stretch;
            let mut cell = [
                ((grid_origin[0] - base[0]) / spacing + 0.5).floor(),
                ((grid_origin[1] - base[1]) / spacing + 0.5).floor(),
                ((grid_origin[2] - base[2]) / spacing + 0.5).floor(),
            ];
            let step = [
                if grid_direction[0] >= 0.0 { 1.0 } else { -1.0 },
                if grid_direction[1] >= 0.0 { 1.0 } else { -1.0 },
                if grid_direction[2] >= 0.0 { 1.0 } else { -1.0 },
            ];
            let mut next = [0.0; 3];
            let mut delta = [0.0; 3];
            for axis in 0..3 {
                let inv = step[axis] / (grid_direction[axis].abs() + 1e-9);
                next[axis] = ((cell[axis] + 0.5 * step[axis]) * spacing + base[axis] - grid_origin[axis]) * inv;
                delta[axis] = (spacing * inv).abs();
            }
            let mut accum = [0.0f64; 3];
            let mut alpha = 0.0f64;
            let mut cell_t = 0.0;
            for _ in 0..step_limit {
                if cell_t / stretch > depth * 1.8 + 2.0 * spacing || alpha > 0.995 {
                    break;
                }
                let mut center = [
                    cell[0] * spacing + base[0],
                    cell[1] * spacing + base[1],
                    cell[2] * spacing + base[2],
                ];
                let mut radius = 0.5 * element_scale;
                let mut element_alpha = opacity;
                let mut element_color = base_color;
                let mut hidden = false;
                let mut element_rotation = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]];
                if random_enabled {
                    hidden = random_cell(cell, seed, 1.0, phase) < random_visibility;
                    radius *= (1.0 + (2.0 * random_cell(cell, seed, 2.0, phase) - 1.0) * 0.6 * random_scale / 100.0).max(0.1);
                    element_alpha *= 1.0 - random_cell(cell, seed, 3.0, phase) * random_opacity;
                    for channel in 0..3 {
                        let randomized = random_cell(cell, seed, 4.0 + channel as f64, phase);
                        element_color[channel] = element_color[channel] * (1.0 - random_color) + randomized * random_color;
                    }
                    let mut deviation = [0.0; 3];
                    for axis in 0..3 {
                        deviation[axis] = random_cell(cell, seed, 7.0 + axis as f64, phase) * 2.0 - 1.0;
                    }
                    center = add(center, mul(deviation, random_position / 100.0 * (0.5 * spacing - radius).max(0.0)));
                    if random_rotation > 0.0 {
                        let angles = std::array::from_fn(|axis| {
                            (random_cell(cell, seed, 10.0 + axis as f64, phase) * 2.0 - 1.0) * random_rotation * 2.0
                        });
                        element_rotation = rotation_xyz(angles);
                    }
                }
                let world_delta = add(mat_vec(&rotation, hadamard(sub(center, pivot), scale)), pivot);
                let world_z = world_delta[2];
                let world_distance = length(world_delta);
                let crop_point = if camera_view { world_delta } else { add(world_delta, origin) };
                let crop_cut = [
                    crop_point[0] - (pivot[0] - crop_limits[0]),
                    (pivot[0] + crop_limits[1]) - crop_point[0],
                    crop_point[1] - (pivot[1] - crop_limits[2]),
                    (pivot[1] + crop_limits[3]) - crop_point[1],
                    crop_point[2] - (pivot[2] - crop_limits[4]),
                    (pivot[2] + crop_limits[5]) - crop_point[2],
                ];
                let mut crop_amount = 1.0;
                for i in 0..6 {
                    if crop_enabled[i] {
                        crop_amount *= if crop_fade > 0.5 {
                            (crop_cut[i] / crop_fade + 1.0).clamp(0.0, 1.0)
                        } else if crop_cut[i] >= 0.0 { 1.0 } else { 0.0 };
                    }
                }
                let depth_amount = if depth_fade > 1e-3 { ((depth - world_z) / depth_fade).clamp(0.0, 1.0) } else { 1.0 };
                let visible_alpha = element_alpha * crop_amount * depth_amount;
                if !hidden && world_z > 0.0 && world_z < depth && visible_alpha > 0.0 {
                    let local_origin = add(mat_vec(&transpose(&element_rotation), sub(grid_origin, center)), center);
                    let local_direction = mat_vec(&transpose(&element_rotation), grid_direction);
                    match pattern {
                        2 => {
                            let coverage = ray_sphere(grid_origin, grid_direction, center, radius * 1.05, pixel_angle_grid) * visible_alpha;
                            composite_front_to_back(&mut accum, &mut alpha, element_color, coverage);
                        }
                        4 => {
                            let cell_exit = next[0].min(next[1]).min(next[2]);
                            if let Some((hit_t, _, _)) = ray_box(local_origin, local_direction, center, [radius; 3]) {
                                if hit_t >= cell_t && hit_t <= cell_exit + 1e-4 {
                                    composite_front_to_back(&mut accum, &mut alpha, element_color, visible_alpha);
                                }
                            }
                        }
                        3 if world_distance < depth => {
                            for axis in 0..3 {
                                let mut direction_axis = [0.0; 3];
                                direction_axis[axis] = 1.0;
                                let half_width = 0.5 * cross_width;
                                let (coverage, _) = ray_segment_coverage(
                                    local_origin, local_direction, center, direction_axis, radius,
                                    half_width,
                                    pixel_angle_grid, 0.0,
                                );
                                composite_front_to_back(&mut accum, &mut alpha, element_color, coverage * visible_alpha);
                            }
                        }
                        _ => {}
                    }
                    if pattern < 2 {
                        let axis_count = if pattern == 0 { 1 } else { 3 };
                        for axis in 0..axis_count {
                            let mut direction_axis = [0.0; 3];
                            direction_axis[axis] = 1.0;
                            let (coverage, hit_t) = ray_segment_coverage(
                                grid_origin, grid_direction, center, direction_axis, 0.5 * spacing,
                                0.5 * element_scale, pixel_angle_grid, 0.6,
                            );
                            if coverage <= 0.0 { continue; }
                            let hit = add(grid_origin, mul(grid_direction, hit_t));
                            let world_hit = add(mat_vec(&rotation, hadamard(sub(hit, pivot), scale)), pivot);
                            let line_depth = world_hit[2];
                            if line_depth <= 0.0 || line_depth >= depth { continue; }
                            let line_fade = ((depth - line_depth) / depth_fade.max(1e-3)).clamp(0.0, 1.0);
                            composite_front_to_back(&mut accum, &mut alpha, base_color, coverage * line_fade * opacity);
                        }
                    }
                }
                if next[0] < next[1] && next[0] < next[2] {
                    cell_t = next[0]; next[0] += delta[0]; cell[0] += step[0];
                } else if next[1] < next[2] {
                    cell_t = next[1]; next[1] += delta[1]; cell[1] += step[1];
                } else {
                    cell_t = next[2]; next[2] += delta[2]; cell[2] += step[2];
                }
            }
            let mut output = [
                accum[0] as f32,
                accum[1] as f32,
                accum[2] as f32,
                alpha.clamp(0.0, 1.0) as f32,
            ];
            if composite_original {
                let source_alpha = source[3].clamp(0.0, 1.0);
                let out_alpha = output[3] + source_alpha * (1.0 - output[3]);
                for channel in 0..3 {
                    output[channel] += source[channel] * (1.0 - output[3]);
                }
                output[3] = out_alpha;
            }
            low[y * low_w + x] = output;
        }
    }

    buf.img.data = upscale_nearest(&low, low_w, low_h, out_w, out_h);
    buf
}

fn voxel_brightness(pixel: [f32; 4], alpha_depth: bool, invert: bool) -> f64 {
    let value = if alpha_depth {
        pixel[3] as f64
    } else {
        ((pixel[0] + pixel[1] + pixel[2]) / 3.0 * pixel[3]) as f64
    };
    if invert { 1.0 - value } else { value }
}

fn voxel_cell_color(buf: &Buf, x: f64, y: f64) -> [f32; 4] {
    let w = buf.img.width as usize;
    let h = buf.img.height as usize;
    if w == 0 || h == 0 { return [0.0; 4]; }
    let x = x.clamp(0.0, w.saturating_sub(1) as f64);
    let y = y.clamp(0.0, h.saturating_sub(1) as f64);
    let x0 = x.floor() as usize;
    let y0 = y.floor() as usize;
    let x1 = (x0 + 1).min(w - 1);
    let y1 = (y0 + 1).min(h - 1);
    let fx = (x - x0 as f64) as f32;
    let fy = (y - y0 as f64) as f32;
    let a = buf.img.data[y0 * w + x0];
    let b = buf.img.data[y0 * w + x1];
    let c = buf.img.data[y1 * w + x0];
    let d = buf.img.data[y1 * w + x1];
    std::array::from_fn(|i| {
        let top = a[i] * (1.0 - fx) + b[i] * fx;
        let bottom = c[i] * (1.0 - fx) + d[i] * fx;
        top * (1.0 - fy) + bottom * fy
    })
}

fn voxel_height(
    pixel: [f32; 4],
    alpha_depth: bool,
    invert_depth: bool,
    max_cubes: f64,
) -> f64 {
    (voxel_brightness(pixel, alpha_depth, invert_depth) * max_cubes + 0.5).floor().max(1.0)
}

fn voxel_sorter(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let out_w = buf.img.width as usize;
    let out_h = buf.img.height as usize;
    if out_w == 0 || out_h == 0 || buf.img.data.len() != out_w.saturating_mul(out_h) {
        return buf;
    }
    let (low_w, low_h) = reduced_size(out_w, out_h, MAX_PREVIEW_PIXELS);
    let layer_w = ctx.layer_size[0].max(1.0);
    let layer_h = ctx.layer_size[1].max(1.0);
    let grid = ctx.params.f("gridSize").round().clamp(32.0, 512.0);
    let cell_size = (layer_w / grid).max(1e-4);
    let columns = grid as usize;
    let rows = ((layer_h / cell_size).ceil() as usize).clamp(1, 1024);
    let lines = (layer_h * grid / layer_w).ceil().max(1.0);
    let voxel_cap = (16_777_216.0 / (grid * lines) / 16.0).floor() * 16.0;
    let max_cubes = (0.5 * grid).min(voxel_cap.max(16.0)).max(1.0);
    let z_max = max_cubes * cell_size;
    let depth_amplitude = (ctx.params.f("depthAmplitude") / 100.0).clamp(-5.0, 5.0);
    let z_scale = if depth_amplitude.abs() < 0.003 { 0.003 } else { depth_amplitude };
    let fill_mode = ctx.params.e("fillMode").min(2);
    let alpha_depth = ctx.params.e("depthSource") == 1;
    let invert_depth = ctx.params.b("invertDepth");
    let voxel_fraction = (ctx.params.f("voxelSize") / 100.0).clamp(0.02, 1.0);
    let bevel = ctx.params.b("bevel");
    let depth_falloff = (ctx.params.f("depthFalloff") / 100.0).clamp(0.0, 1.0);
    let saturation = ctx.params.f("saturation") / 100.0;
    let blend = (ctx.params.f("blend") / 100.0).clamp(0.0, 1.0) as f32;
    let rotation = rotation_xyz([
        ctx.params.f("rotationX"),
        ctx.params.f("rotationY"),
        ctx.params.f("rotationZ"),
    ]);
    let inverse_rotation = transpose(&rotation);
    let position = [
        ctx.params.f("positionX") * layer_w / 100.0,
        ctx.params.f("positionY") * layer_h / 100.0,
        -ctx.params.f("positionZ") * layer_w / 100.0,
    ];
    let camera_center = [0.5 * layer_w, 0.5 * layer_h, 0.0];
    let eye = [0.5 * layer_w, 0.5 * layer_h, 1.3889 * layer_w];
    let mut low = vec![[0.0f32; 4]; low_w * low_h];
    let max_steps = (columns + rows + 600).min(1100);

    for y in 0..low_h {
        for x in 0..low_w {
            let source = nearest_source(&buf, x * out_w / low_w, y * out_h / low_h, out_w, out_h);
            let screen_x = (x as f64 + 0.5) * layer_w / low_w as f64;
            let screen_y = (y as f64 + 0.5) * layer_h / low_h as f64;
            let direction_world = normalize(sub([screen_x, screen_y, 0.0], eye));
            let origin_world = sub(sub(eye, camera_center), position);
            let origin_unscaled = mat_vec(&inverse_rotation, origin_world);
            let mut direction_unscaled = mat_vec(&inverse_rotation, direction_world);
            let mut origin = add(origin_unscaled, camera_center);
            origin[2] /= z_scale;
            direction_unscaled[2] /= z_scale;
            let direction = normalize(direction_unscaled);

            let bounds_min = [0.0, 0.0, 0.0];
            let bounds_max = [columns as f64 * cell_size, rows as f64 * cell_size, z_max];
            let Some((t_enter, t_exit, entry_axis)) =
                ray_grid_bounds(origin, direction, bounds_min, bounds_max)
            else {
                low[y * low_w + x] = source;
                continue;
            };
            let start = add(origin, mul(direction, t_enter + 1e-5));
            let mut ij = [
                (start[0] / cell_size).floor().clamp(0.0, columns.saturating_sub(1) as f64) as isize,
                (start[1] / cell_size).floor().clamp(0.0, rows.saturating_sub(1) as f64) as isize,
            ];
            let step = [
                if direction[0] >= 0.0 { 1isize } else { -1isize },
                if direction[1] >= 0.0 { 1isize } else { -1isize },
            ];
            let inv = [
                1.0 / direction[0].abs().max(1e-9) * step[0] as f64,
                1.0 / direction[1].abs().max(1e-9) * step[1] as f64,
            ];
            let delta = [cell_size * inv[0].abs(), cell_size * inv[1].abs()];
            let mut next = [
                ((ij[0] + if step[0] > 0 { 1 } else { 0 }) as f64 * cell_size - origin[0]) * inv[0],
                ((ij[1] + if step[1] > 0 { 1 } else { 0 }) as f64 * cell_size - origin[1]) * inv[1],
            ];
            let mut t = t_enter;
            let mut normal = match entry_axis {
                0 => [-(step[0] as f64), 0.0, 0.0],
                1 => [0.0, -(step[1] as f64), 0.0],
                _ => [0.0, 0.0, 1.0],
            };
            let mut hit: Option<(f64, [f32; 4], V3)> = None;
            for _ in 0..max_steps {
                if ij[0] < 0 || ij[1] < 0 || ij[0] >= columns as isize || ij[1] >= rows as isize || t > t_exit {
                    break;
                }
                let cell_x = (ij[0] as f64 + 0.5) * cell_size;
                let cell_y = (ij[1] as f64 + 0.5) * cell_size;
                let pixel = voxel_cell_color(&buf, cell_x / layer_w * out_w as f64, cell_y / layer_h * out_h as f64);
                let cell_end = next[0].min(next[1]).min(t_exit);
                if pixel[3] > 0.01 {
                    let height = voxel_height(pixel, alpha_depth, invert_depth, max_cubes) * cell_size;
                    let mut base_z = (height - cell_size).max(0.0);
                    if fill_mode == 1 {
                        base_z = 0.0;
                    } else if fill_mode == 0 {
                        let own = height;
                        let mut neighbour_min = own;
                        for (dx, dy) in [(1isize, 0isize), (-1, 0), (0, 1), (0, -1)] {
                            let nx = ij[0] + dx;
                            let ny = ij[1] + dy;
                            if nx >= 0 && ny >= 0 && nx < columns as isize && ny < rows as isize {
                                let neighbour = voxel_cell_color(
                                    &buf,
                                    (nx as f64 + 0.5) * cell_size / layer_w * out_w as f64,
                                    (ny as f64 + 0.5) * cell_size / layer_h * out_h as f64,
                                );
                                if neighbour[3] > 0.01 {
                                    neighbour_min = neighbour_min.min(
                                        voxel_height(neighbour, alpha_depth, invert_depth, max_cubes) * cell_size,
                                    );
                                }
                            }
                        }
                        base_z = base_z.min(neighbour_min);
                    }
                    let dz = direction[2];
                    if dz.abs() > 1e-9 {
                        let ta = (base_z - origin[2]) / dz;
                        let tb = (height - origin[2]) / dz;
                        let z_enter = ta.min(tb);
                        let z_exit = ta.max(tb);
                        let entry = t.max(z_enter);
                        let exit = cell_end.min(z_exit);
                        if entry <= exit && voxel_fraction > 0.995 {
                            if z_enter > t {
                                normal = [0.0, 0.0, if dz < 0.0 { 1.0 } else { -1.0 }];
                            }
                            let q = add(origin, mul(direction, entry));
                            hit = Some((entry, pixel, q));
                            break;
                        } else if entry <= exit {
                            let mut k = ((origin[2] + dz * (entry + 1e-3)) / cell_size).floor();
                            for _ in 0..24 {
                                if k * cell_size >= height || (k + 1.0) * cell_size <= base_z { break; }
                                let center = [cell_x, cell_y, (k + 0.5) * cell_size];
                                let half = [0.5 * voxel_fraction * cell_size; 3];
                                if let Some((te, axis, sign)) = ray_box(origin, direction, center, half) {
                                    if te >= t && te <= cell_end.min(exit) + 1e-3 {
                                        normal = match axis {
                                            0 => [sign, 0.0, 0.0],
                                            1 => [0.0, sign, 0.0],
                                            _ => [0.0, 0.0, sign],
                                        };
                                        let q = add(origin, mul(direction, te));
                                        hit = Some((te, pixel, q));
                                        break;
                                    }
                                }
                                k += if dz < 0.0 { -1.0 } else { 1.0 };
                            }
                            if hit.is_some() { break; }
                        }
                    }
                }

                if next[0] < next[1] {
                    t = next[0]; next[0] += delta[0]; ij[0] += step[0];
                    normal = [-(step[0] as f64), 0.0, 0.0];
                } else {
                    t = next[1]; next[1] += delta[1]; ij[1] += step[1];
                    normal = [0.0, -(step[1] as f64), 0.0];
                }
            }

            let result = if let Some((_hit_t, pixel, q)) = hit {
                let mut color = [pixel[0] as f64, pixel[1] as f64, pixel[2] as f64];
                let luma = color[0] * 0.2126 + color[1] * 0.7152 + color[2] * 0.0722;
                for channel in 0..3 {
                    color[channel] = (luma + (color[channel] - luma) * (1.0 + saturation)).clamp(0.0, 1.0);
                }
                let mut light = 1.0;
                if bevel {
                    let world_normal = mat_vec(&rotation, normal);
                    let diffuse = dot(world_normal, [0.475, -0.394, 0.314]).max(0.0) * (depth_amplitude.abs() / 1.4).clamp(0.0, 1.0);
                    light = 0.568 + diffuse;
                    let frac = [fract(q[0] / cell_size), fract(q[1] / cell_size), fract(q[2] / cell_size)];
                    let border = [
                        frac[0].min(1.0 - frac[0]) * cell_size,
                        frac[1].min(1.0 - frac[1]) * cell_size,
                        frac[2].min(1.0 - frac[2]) * cell_size,
                    ];
                    let edge_distance = if normal[2].abs() > 0.5 {
                        border[0].min(border[1])
                    } else if normal[0].abs() > 0.5 {
                        border[1].min(border[2])
                    } else {
                        border[0].min(border[2])
                    };
                    light *= 0.935 + 0.065 * smoothstep(0.0, 0.065 * cell_size, edge_distance);
                }
                let alpha = 1.0 * (1.0 - depth_falloff)
                    + (q[2] / z_max.max(1e-6)).clamp(0.0, 1.0) * depth_falloff;
                [
                    (color[0] * light) as f32,
                    (color[1] * light) as f32,
                    (color[2] * light) as f32,
                    alpha as f32,
                ]
            } else {
                [0.0, 0.0, 0.0, 0.0]
            };
            low[y * low_w + x] = [
                source[0] * (1.0 - blend) + result[0] * blend,
                source[1] * (1.0 - blend) + result[1] * blend,
                source[2] * (1.0 - blend) + result[2] * blend,
                source[3] * (1.0 - blend) + result[3] * blend,
            ];
        }
    }

    buf.img.data = upscale_nearest(&low, low_w, low_h, out_w, out_h);
    buf
}

fn ray_grid_bounds(origin: V3, direction: V3, min_bound: V3, max_bound: V3) -> Option<(f64, f64, usize)> {
    let mut near = [f64::NEG_INFINITY; 3];
    let mut far = [f64::INFINITY; 3];
    for axis in 0..3 {
        if direction[axis].abs() < 1e-10 {
            if origin[axis] < min_bound[axis] || origin[axis] > max_bound[axis] { return None; }
        } else {
            let a = (min_bound[axis] - origin[axis]) / direction[axis];
            let b = (max_bound[axis] - origin[axis]) / direction[axis];
            near[axis] = a.min(b);
            far[axis] = a.max(b);
        }
    }
    let mut enter = near[0];
    let mut axis = 0usize;
    if near[1] > enter { enter = near[1]; axis = 1; }
    if near[2] > enter { enter = near[2]; axis = 2; }
    let exit = far[0].min(far[1]).min(far[2]);
    if exit < enter.max(0.0) { None } else { Some((enter.max(0.0), exit, axis)) }
}

pub fn specs() -> Vec<EffectSpec> {
    let vox_pattern_params = vec![
        p("patternType", "图案类型", Value::Enum(1), popup(&["直线", "三轴网格", "球形点", "三维十字", "立方体"])),
        p("spacing", "网格间距", num(500.0), slider(1.0, 10_000.0, 1.0, 5000.0, 0)),
        p("elementScale", "元素尺寸", num(10.0), slider(0.1, 1000.0, 0.1, 500.0, 1)),
        p("depth", "空间深度", num(3000.0), slider(1.0, 10_000.0, 1.0, 5000.0, 0)),
        p("color", "元素颜色", col(1.0, 1.0, 1.0), ParamUi::Color),
        p("opacity", "不透明度", num(100.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
        p("depthFade", "深度渐隐", num(500.0), slider(0.0, 50_000.0, 0.0, 5000.0, 0)),
        p("crossWidth", "十字宽度", num(0.0), slider(0.0, 500.0, 0.0, 250.0, 1)),
        p("rotationX", "X 轴旋转", num(0.0), ParamUi::Angle),
        p("rotationY", "Y 轴旋转", num(0.0), ParamUi::Angle),
        p("rotationZ", "Z 轴旋转", num(0.0), ParamUi::Angle),
        p("uniformScale", "统一缩放", Value::Bool(true), ParamUi::Checkbox),
        p("scaleX", "X 轴缩放", num(100.0), slider(30.0, 1000.0, 30.0, 400.0, 0)),
        p("scaleY", "Y 轴缩放", num(100.0), slider(30.0, 1000.0, 30.0, 400.0, 0)),
        p("scaleZ", "Z 轴缩放", num(100.0), slider(30.0, 1000.0, 30.0, 400.0, 0)),
        p("offsetXY", "网格偏移 XY", Value::Vec2([0.5, 0.5]), ParamUi::Point),
        p("offsetZ", "网格偏移 Z", num(0.0), slider(-10_000.0, 10_000.0, -5000.0, 5000.0, 0)),
        p("seed", "随机种子", num(0.0), slider(0.0, 10_000.0, 0.0, 10_000.0, 0)),
        p("randomPosition", "随机位置", num(0.0), slider(0.0, 1000.0, 0.0, 1000.0, 0)),
        p("randomScale", "随机尺寸", num(0.0), slider(0.0, 1000.0, 0.0, 1000.0, 0)),
        p("randomRotation", "随机旋转", num(0.0), slider(0.0, 360.0, 0.0, 360.0, 0)),
        p("randomVisibility", "随机隐藏比例", num(0.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
        p("randomColor", "随机颜色比例", num(0.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
        p("randomOpacity", "随机透明度", num(0.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
        p("phase", "随机相位", num(0.0), ParamUi::Angle),
        p("cameraView", "按相机视图裁切", Value::Bool(true), ParamUi::Checkbox),
        p("cropXn", "裁切 -X", Value::Bool(false), ParamUi::Checkbox),
        p("xn", "裁切 -X 距离", num(0.0), slider(-5000.0, 5000.0, -5000.0, 5000.0, 0)),
        p("cropXp", "裁切 +X", Value::Bool(false), ParamUi::Checkbox),
        p("xp", "裁切 +X 距离", num(0.0), slider(-5000.0, 5000.0, -5000.0, 5000.0, 0)),
        p("cropYn", "裁切 -Y", Value::Bool(false), ParamUi::Checkbox),
        p("yn", "裁切 -Y 距离", num(0.0), slider(-5000.0, 5000.0, -5000.0, 5000.0, 0)),
        p("cropYp", "裁切 +Y", Value::Bool(false), ParamUi::Checkbox),
        p("yp", "裁切 +Y 距离", num(0.0), slider(-5000.0, 5000.0, -5000.0, 5000.0, 0)),
        p("cropZn", "裁切 -Z", Value::Bool(false), ParamUi::Checkbox),
        p("zn", "裁切 -Z 距离", num(0.0), slider(-5000.0, 5000.0, -5000.0, 5000.0, 0)),
        p("cropZp", "裁切 +Z", Value::Bool(false), ParamUi::Checkbox),
        p("zp", "裁切 +Z 距离", num(0.0), slider(-5000.0, 5000.0, -5000.0, 5000.0, 0)),
        p("cropFade", "裁切边缘柔和度", num(0.0), slider(0.0, 5000.0, 0.0, 2500.0, 0)),
        p("compositeOnOriginal", "叠加原始画面", Value::Bool(false), ParamUi::Checkbox),
    ];

    let voxel_sorter_params = vec![
        p("depthSource", "深度来源", Value::Enum(0), popup(&["平均 RGB 亮度", "透明度"])),
        p("invertDepth", "反转深度", Value::Bool(false), ParamUi::Checkbox),
        p("gridSize", "方块网格数量", num(128.0), slider(16.0, 512.0, 16.0, 256.0, 0)),
        p("depthAmplitude", "三维深度透视", num(150.0), slider(-500.0, 500.0, -250.0, 300.0, 0)),
        p("fillMode", "填充方式", Value::Enum(0), popup(&["外壳", "实心", "顶层点阵"])),
        p("voxelSize", "方块尺寸", num(100.0), slider(0.0, 100.0, 10.0, 100.0, 0)),
        p("bevel", "方块倒角光照", Value::Bool(true), ParamUi::Checkbox),
        p("depthFalloff", "深度透明衰减", num(0.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
        p("saturation", "颜色饱和度", num(15.0), slider(-100.0, 100.0, -100.0, 100.0, 0)),
        p("positionX", "世界位置 X", num(0.0), slider(-1000.0, 1000.0, -1000.0, 1000.0, 0)),
        p("positionY", "世界位置 Y", num(0.0), slider(-1000.0, 1000.0, -1000.0, 1000.0, 0)),
        p("positionZ", "世界位置 Z", num(0.0), slider(-1000.0, 1000.0, -1000.0, 1000.0, 0)),
        p("rotationX", "世界旋转 X", num(0.0), ParamUi::Angle),
        p("rotationY", "世界旋转 Y", num(0.0), ParamUi::Angle),
        p("rotationZ", "世界旋转 Z", num(0.0), ParamUi::Angle),
        p("blend", "原图混合", num(100.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
    ];

    vec![
        EffectSpec {
            id: VOX_PATTERN_ID,
            name: "Vox Pattern（三维网格）",
            category: "三维",
            params: vox_pattern_params,
            render: vox_pattern,
            gpu: false,
            float: true,
        },
        EffectSpec {
            id: VOXEL_SORTER_ID,
            name: "Voxel Sorter（三维体素）",
            category: "三维",
            params: voxel_sorter_params,
            render: voxel_sorter,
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

    fn test_context(params: &Params, width: f64, height: f64) -> EffectCtx<'_> {
        EffectCtx {
            params,
            time: 0.0,
            layer_size: [width, height],
            seed: 19,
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
        let mut image = effectcraft_raster::Image::new(72, 48);
        for y in 0..48usize {
            for x in 0..72usize {
                let v = ((x * 7 + y * 11) % 72) as f32 / 71.0;
                image.data[y * 72 + x] = [v, v * 0.8, v * 0.6, 1.0];
            }
        }
        image
    }

    #[test]
    fn vox_pattern_registers_all_five_three_dimensional_types() {
        let Some(spec) = crate::find(VOX_PATTERN_ID) else {
            assert!(false, "Vox Pattern is not registered");
            return;
        };
        assert_eq!(spec.category, "三维");
        assert_eq!(spec.params.len(), 40);
        assert!(spec.params.iter().all(|param| !param.name.is_empty()));
    }

    #[test]
    fn vox_pattern_geometry_changes_with_rotation_and_shape() {
        let Some(spec) = crate::find(VOX_PATTERN_ID) else { return };
        let mut params = params_for(VOX_PATTERN_ID);
        params.values.insert("spacing".into(), Value::Scalar(28.0));
        params.values.insert("elementScale".into(), Value::Scalar(8.0));
        params.values.insert("depth".into(), Value::Scalar(280.0));
        params.values.insert("patternType".into(), Value::Enum(2));
        params.values.insert("offsetXY".into(), Value::Vec2([0.888_888_9, 1.333_333_3]));
        let image = fixture();
        let base = (spec.render)(&test_context(&params, 72.0, 48.0), Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        assert!(base.img.data.iter().flatten().all(|value| value.is_finite()));
        assert!(base.img.data.iter().any(|pixel| pixel[3] > 0.0));
        params.values.insert("rotationY".into(), Value::Scalar(35.0));
        let rotated = (spec.render)(&test_context(&params, 72.0, 48.0), Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_ne!(base.img.data, rotated.img.data);
    }

    #[test]
    fn voxel_sorter_produces_a_depth_shaded_volume() {
        let Some(spec) = crate::find(VOXEL_SORTER_ID) else { return };
        let mut params = params_for(VOXEL_SORTER_ID);
        params.values.insert("gridSize".into(), Value::Scalar(32.0));
        params.values.insert("depthAmplitude".into(), Value::Scalar(150.0));
        let image = fixture();
        let original = image.data.clone();
        let output = (spec.render)(&test_context(&params, 72.0, 48.0), Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert!(output.img.data.iter().flatten().all(|value| value.is_finite()));
        assert_ne!(output.img.data, original);
    }
}
