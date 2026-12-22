//! Clean-room, mobile-safe 3D City generator.
//!
//! The supplied archive is used for the effect ID and control contract. This renderer is an
//! independently authored procedural city SDF; it does not copy the archive's embedded Shadertoy
//! shader. It renders a ray-marched skyline at a bounded internal resolution and then upscales.
//! The optional source layer is composited as a textured plane in the 3D scene.
use effectcraft_keyframe::Value;
use effectcraft_project::ParamUi;

use crate::{Buf, EffectCtx, EffectSpec, col, num, p, slider};

pub(crate) const CITY_SDF_EFFECT_ID: &str = "com.alightcreative.effects.city_sdf_procedural";
const CITY_CELL: f64 = 4.2;
const CITY_MAX_DISTANCE: f64 = 110.0;

#[derive(Clone, Copy)]
struct CityBuilding {
    x: f64,
    z: f64,
    half_x: f64,
    half_z: f64,
    height: f64,
    key: f64,
}

#[derive(Clone, Copy)]
struct CitySample {
    distance: f64,
    ground: bool,
    cell_x: i64,
    cell_z: i64,
    building: CityBuilding,
}

#[derive(Clone, Copy)]
struct CityHit {
    distance: f64,
    position: [f64; 3],
    sample: CitySample,
}

#[inline]
fn city_dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

#[inline]
fn city_add(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}

#[inline]
fn city_sub(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}

#[inline]
fn city_mul(a: [f64; 3], s: f64) -> [f64; 3] {
    [a[0] * s, a[1] * s, a[2] * s]
}

#[inline]
fn city_cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}

#[inline]
fn city_normalize(v: [f64; 3]) -> [f64; 3] {
    let l = city_dot(v, v).sqrt();
    if l > 1e-10 {
        city_mul(v, 1.0 / l)
    } else {
        [0.0, 1.0, 0.0]
    }
}

#[inline]
fn city_fract(v: f64) -> f64 {
    v - v.floor()
}

#[inline]
fn city_hash(x: i64, z: i64, seed: f64) -> f64 {
    let q = x as f64 * 127.1 + z as f64 * 311.7 + seed * 74.7;
    city_fract(q.sin() * 43_758.5453)
}

fn city_building(x: i64, z: i64, seed: f64, height_scale: f64, density: f64) -> CityBuilding {
    let a = city_hash(x, z, seed);
    let b = city_hash(x.wrapping_add(17), z.wrapping_sub(29), seed + 3.1);
    let c = city_hash(x.wrapping_sub(41), z.wrapping_add(7), seed + 8.7);
    let spacing = CITY_CELL;
    let jitter_x = (b - 0.5) * spacing * 0.28;
    let jitter_z = (c - 0.5) * spacing * 0.28;
    CityBuilding {
        x: (x as f64 + 0.5) * spacing + jitter_x,
        z: (z as f64 + 0.5) * spacing + jitter_z,
        half_x: (0.34 + b * 0.22) * spacing * density,
        half_z: (0.34 + c * 0.22) * spacing * density,
        height: (2.0 + a * 11.0) * height_scale,
        key: city_hash(x.wrapping_mul(3), z.wrapping_mul(5), seed + 19.0),
    }
}

#[inline]
fn city_box_distance(p: [f64; 3], b: CityBuilding) -> f64 {
    let qx = (p[0] - b.x).abs() - b.half_x;
    let qy = (p[1] - b.height * 0.5).abs() - b.height * 0.5;
    let qz = (p[2] - b.z).abs() - b.half_z;
    let ox = qx.max(0.0);
    let oy = qy.max(0.0);
    let oz = qz.max(0.0);
    (ox * ox + oy * oy + oz * oz).sqrt() + qx.max(qy.max(qz)).min(0.0)
}

fn city_sample(p: [f64; 3], seed: f64, height_scale: f64, density: f64) -> CitySample {
    let cell_x = (p[0] / CITY_CELL).floor() as i64;
    let cell_z = (p[2] / CITY_CELL).floor() as i64;
    let building = city_building(cell_x, cell_z, seed, height_scale, density);
    let building_distance = city_box_distance(p, building);
    let ground_distance = p[1];
    let ground = ground_distance <= building_distance;
    let mut distance = if ground { ground_distance } else { building_distance };

    // Never step over the next street cell. This keeps the single-cell SDF conservative without
    // evaluating a 3×3 building neighbourhood at every ray-march iteration.
    if distance > 0.0 {
        let local_x = p[0] - (cell_x as f64 + 0.5) * CITY_CELL;
        let local_z = p[2] - (cell_z as f64 + 0.5) * CITY_CELL;
        let boundary = (CITY_CELL * 0.5 - local_x.abs())
            .min(CITY_CELL * 0.5 - local_z.abs())
            .max(0.02);
        distance = distance.min(boundary * 0.82);
    }

    CitySample { distance, ground, cell_x, cell_z, building }
}

fn city_trace(
    origin: [f64; 3],
    direction: [f64; 3],
    seed: f64,
    height_scale: f64,
    density: f64,
) -> Option<CityHit> {
    let mut travelled = 0.0;
    for _ in 0..72 {
        if travelled > CITY_MAX_DISTANCE {
            return None;
        }
        let position = city_add(origin, city_mul(direction, travelled));
        let sample = city_sample(position, seed, height_scale, density);
        if sample.distance < 0.018 {
            return Some(CityHit { distance: travelled, position, sample });
        }
        travelled += sample.distance.max(0.025).min(1.75);
    }
    None
}

fn city_normal(position: [f64; 3], sample: CitySample, seed: f64, height_scale: f64, density: f64) -> [f64; 3] {
    if sample.ground {
        return [0.0, 1.0, 0.0];
    }
    let e = 0.008;
    let dx = city_sample([position[0] + e, position[1], position[2]], seed, height_scale, density).distance
        - city_sample([position[0] - e, position[1], position[2]], seed, height_scale, density).distance;
    let dy = city_sample([position[0], position[1] + e, position[2]], seed, height_scale, density).distance
        - city_sample([position[0], position[1] - e, position[2]], seed, height_scale, density).distance;
    let dz = city_sample([position[0], position[1], position[2] + e], seed, height_scale, density).distance
        - city_sample([position[0], position[1], position[2] - e], seed, height_scale, density).distance;
    city_normalize([dx, dy, dz])
}

fn city_sky(direction: [f64; 3], time: f64) -> [f64; 3] {
    let t = ((direction[1] + 0.18) / 0.95).clamp(0.0, 1.0);
    let smooth = t * t * (3.0 - 2.0 * t);
    let night = 0.5 + 0.5 * (time * 0.035).sin();
    let top = [0.018 + night * 0.012, 0.035 + night * 0.018, 0.075 + night * 0.025];
    let horizon = [0.19, 0.27, 0.36];
    let mut c = [
        horizon[0] * (1.0 - smooth) + top[0] * smooth,
        horizon[1] * (1.0 - smooth) + top[1] * smooth,
        horizon[2] * (1.0 - smooth) + top[2] * smooth,
    ];
    let sun = city_normalize([-0.45, 0.78, -0.36]);
    let glow = city_dot(direction, sun).max(0.0).powf(42.0);
    c[0] += glow * 0.55;
    c[1] += glow * 0.38;
    c[2] += glow * 0.2;
    c
}

fn city_surface_color(
    hit: CityHit,
    normal: [f64; 3],
    view: [f64; 3],
    time: f64,
    seed: f64,
    night_lights: f64,
) -> [f64; 3] {
    let p = hit.position;
    let b = hit.sample.building;
    let sun = city_normalize([-0.45, 0.82, -0.32]);
    let diffuse = city_dot(normal, sun).max(0.0);
    let half_vector = city_normalize(city_add(sun, view));
    let specular = city_dot(normal, half_vector).max(0.0).powf(28.0) * 0.24;
    let night = (0.45 + 0.55 * (0.4 + (time * 0.08).sin() * 0.25)).clamp(0.0, 1.0);

    if hit.sample.ground {
        let gx = city_fract(p[0] / CITY_CELL);
        let gz = city_fract(p[2] / CITY_CELL);
        let road_edge = gx.min(1.0 - gx).min(gz.min(1.0 - gz));
        let lane = (road_edge * CITY_CELL < 0.055) as u8 as f64;
        let grid = if lane > 0.5 { 0.12 } else { 0.0 };
        let stripe = if (p[0] * 0.55).sin().abs() < 0.06 && road_edge < 0.35 { 0.08 } else { 0.0 };
        let shade = 0.12 + diffuse * 0.22;
        return [0.025 + shade * 0.45 + grid + stripe, 0.035 + shade * 0.52 + grid + stripe, 0.05 + shade * 0.62 + grid + stripe];
    }

    let face_x = normal[0].abs() > normal[2].abs();
    let coord = if face_x { p[2] - b.z } else { p[0] - b.x };
    let half = if face_x { b.half_z } else { b.half_x };
    let u = (coord / (2.0 * half) + 0.5).clamp(0.0, 1.0);
    let floor_index = (p[1] / 0.72).floor() as i64;
    let window_x = (u * 9.0).floor() as i64;
    let window_u = city_fract(u * 9.0);
    let window_v = city_fract(p[1] / 0.72);
    let window_shape = window_u > 0.16 && window_u < 0.82 && window_v > 0.18 && window_v < 0.78;
    let lit = city_hash(window_x + hit.sample.cell_x * 97, floor_index + hit.sample.cell_z * 53, seed + b.key * 71.0) > 0.48;
    let window_light = if window_shape && lit {
        (0.45 + 0.55 * (0.5 + 0.5 * (time * 0.6 + b.key * 8.0).sin()))
            * night
            * night_lights.clamp(0.0, 1.0)
    } else {
        0.0
    };

    let palette = [
        [0.14, 0.2, 0.27],
        [0.19, 0.23, 0.3],
        [0.24, 0.2, 0.18],
        [0.11, 0.17, 0.22],
        [0.22, 0.24, 0.25],
    ];
    let palette_id = ((b.key * 5.0).floor() as usize).min(palette.len() - 1);
    let mut shade = 0.24 + diffuse * 0.78;
    if normal[1] > 0.72 {
        shade *= 0.62;
    }
    let base = palette[palette_id];
    [
        base[0] * shade + window_light * 0.95 + specular,
        base[1] * shade + window_light * 0.68 + specular,
        base[2] * shade + window_light * 0.32 + specular,
    ]
}

fn city_rotate(v: [f64; 3], yaw: f64, pitch: f64, roll: f64) -> [f64; 3] {
    let (sy, cy) = yaw.sin_cos();
    let y = [v[0] * cy + v[2] * sy, v[1], -v[0] * sy + v[2] * cy];
    let (sp, cp) = pitch.sin_cos();
    let p = [y[0], y[1] * cp - y[2] * sp, y[1] * sp + y[2] * cp];
    let (sr, cr) = roll.sin_cos();
    [p[0] * cr - p[1] * sr, p[0] * sr + p[1] * cr, p[2]]
}

fn city_sample_layer(src: &[[f32; 4]], w: usize, h: usize, u: f64, v: f64) -> [f32; 4] {
    if src.is_empty() || w == 0 || h == 0 {
        return [0.0; 4];
    }
    let x = (u.clamp(0.0, 1.0) * (w.saturating_sub(1)) as f64).clamp(0.0, (w - 1) as f64);
    let y = (v.clamp(0.0, 1.0) * (h.saturating_sub(1)) as f64).clamp(0.0, (h - 1) as f64);
    let x0 = x.floor() as usize;
    let y0 = y.floor() as usize;
    let x1 = (x0 + 1).min(w - 1);
    let y1 = (y0 + 1).min(h - 1);
    let tx = (x - x0 as f64) as f32;
    let ty = (y - y0 as f64) as f32;
    let a = src[y0 * w + x0];
    let b = src[y0 * w + x1];
    let c = src[y1 * w + x0];
    let d = src[y1 * w + x1];
    let mut out = [0.0; 4];
    for k in 0..4 {
        let top = a[k] + (b[k] - a[k]) * tx;
        let bottom = c[k] + (d[k] - c[k]) * tx;
        out[k] = top + (bottom - top) * ty;
    }
    out
}

fn city_scene_pixel(
    origin: [f64; 3],
    direction: [f64; 3],
    time: f64,
    seed: f64,
    height_scale: f64,
    density: f64,
    night_lights: f64,
    src: &[[f32; 4]],
    src_w: usize,
    src_h: usize,
    place_layer: bool,
    object_center: [f64; 3],
    object_right: [f64; 3],
    object_up: [f64; 3],
    object_normal: [f64; 3],
    object_width: f64,
    object_height: f64,
    object_opacity: f64,
) -> [f32; 4] {
    let hit = city_trace(origin, direction, seed, height_scale, density);
    let scene_distance = hit.map(|h| h.distance).unwrap_or(CITY_MAX_DISTANCE);
    let mut color = if let Some(h) = hit {
        let normal = city_normal(h.position, h.sample, seed, height_scale, density);
        let mut c = city_surface_color(h, normal, city_mul(direction, -1.0), time, seed, night_lights);
        let fog = 1.0 - (-h.distance * 0.018).exp();
        let sky = city_sky(direction, time);
        for k in 0..3 {
            c[k] = c[k] * (1.0 - fog) + sky[k] * fog;
        }
        c
    } else {
        city_sky(direction, time)
    };

    if place_layer {
        let denom = city_dot(direction, object_normal);
        if denom.abs() > 1e-7 {
            let t = city_dot(city_sub(object_center, origin), object_normal) / denom;
            if t > 0.0 && t < scene_distance {
                let plane_point = city_add(origin, city_mul(direction, t));
                let rel = city_sub(plane_point, object_center);
                let u = city_dot(rel, object_right) / object_width + 0.5;
                let v = 0.5 - city_dot(rel, object_up) / object_height;
                if (0.0..=1.0).contains(&u) && (0.0..=1.0).contains(&v) {
                    let sample = city_sample_layer(src, src_w, src_h, u, v);
                    let alpha = (sample[3] as f64 * object_opacity).clamp(0.0, 1.0);
                    for k in 0..3 {
                        color[k] = sample[k] as f64 * object_opacity + color[k] * (1.0 - alpha);
                    }
                }
            }
        }
    }

    [
        color[0].clamp(0.0, 1.0) as f32,
        color[1].clamp(0.0, 1.0) as f32,
        color[2].clamp(0.0, 1.0) as f32,
        1.0,
    ]
}

fn city_upscale(low: &[[f32; 4]], rw: usize, rh: usize, x: usize, y: usize, ow: usize, oh: usize) -> [f32; 4] {
    let sx = (((x as f64 + 0.5) * rw as f64 / ow as f64) - 0.5).clamp(0.0, (rw - 1) as f64);
    let sy = (((y as f64 + 0.5) * rh as f64 / oh as f64) - 0.5).clamp(0.0, (rh - 1) as f64);
    let x0 = sx.floor() as usize;
    let y0 = sy.floor() as usize;
    let x1 = (x0 + 1).min(rw - 1);
    let y1 = (y0 + 1).min(rh - 1);
    let tx = (sx - x0 as f64) as f32;
    let ty = (sy - y0 as f64) as f32;
    let a = low[y0 * rw + x0];
    let b = low[y0 * rw + x1];
    let c = low[y1 * rw + x0];
    let d = low[y1 * rw + x1];
    let mut out = [0.0; 4];
    for k in 0..4 {
        let top = a[k] + (b[k] - a[k]) * tx;
        let bottom = c[k] + (d[k] - c[k]) * tx;
        out[k] = top + (bottom - top) * ty;
    }
    out
}

fn city_sdf(ctx: &EffectCtx, mut buf: Buf) -> Buf {
    let ow = buf.img.width as usize;
    let oh = buf.img.height as usize;
    if ow == 0 || oh == 0 || buf.img.data.is_empty() {
        return buf;
    }

    let original = buf.img.data.clone();
    let quality = ctx.params.e("quality").min(2);
    let max_pixels = match quality {
        0 => 48_000usize,
        2 => 192_000usize,
        _ => 96_000usize,
    };
    let ratio = ((max_pixels as f64 / (ow * oh) as f64).sqrt()).min(1.0);
    let rw = ((ow as f64 * ratio).round() as usize).clamp(1, ow);
    let rh = ((oh as f64 * ratio).round() as usize).clamp(1, oh);

    let time = ctx.time + ctx.params.f("time");
    let yaw_degrees = ctx.params.f("yawDeg")
        + if ctx.params.b("autoRotate") { time * ctx.params.f("rotateSpeed") } else { 0.0 };
    let yaw = yaw_degrees.to_radians();
    let pitch = ctx.params.f("pitchDeg").clamp(-89.0, 89.0).to_radians();
    let (sy, cy) = yaw.sin_cos();
    let (sp, cp) = pitch.sin_cos();
    let forward = [sy * cp, sp, cy * cp];
    let right = [cy, 0.0, -sy];
    let up = city_normalize(city_cross(forward, right));
    let origin = [ctx.params.f("camX"), ctx.params.f("camY"), ctx.params.f("camZ")];
    let fov = 0.52;
    let aspect = (ctx.layer_size[0] / ctx.layer_size[1].max(1.0)).clamp(0.1, 10.0);
    let seed = ctx.seed as f64;
    let height_scale = ctx.params.f("buildingHeight").clamp(0.2, 3.0);
    let density = ctx.params.f("buildingDensity").clamp(0.35, 0.98);
    let night_lights = (ctx.params.f("nightLights") / 100.0).clamp(0.0, 1.0);

    let place_layer = ctx.params.e("placeLayer") == 1;
    let object_center = [ctx.params.f("objPosX"), ctx.params.f("objPosY"), ctx.params.f("objPosZ")];
    let object_yaw = ctx.params.f("objYaw").to_radians();
    let object_pitch = ctx.params.f("objPitch").to_radians();
    let object_roll = ctx.params.f("objRoll").to_radians();
    let object_right = city_normalize(city_rotate([1.0, 0.0, 0.0], object_yaw, object_pitch, object_roll));
    let object_up = city_normalize(city_rotate([0.0, 1.0, 0.0], object_yaw, object_pitch, object_roll));
    let object_normal = city_normalize(city_rotate([0.0, 0.0, 1.0], object_yaw, object_pitch, object_roll));
    let object_width = (ctx.params.f("objWidth") * ctx.params.f("objScale")).max(0.005);
    let object_height = (ctx.params.f("objHeight") * ctx.params.f("objScale")).max(0.005);
    let object_opacity = ctx.params.f("objOpacity").clamp(0.0, 1.0);

    let mut low = Vec::with_capacity(rw * rh);
    for y in 0..rh {
        for x in 0..rw {
            let nx = ((x as f64 + 0.5) / rw as f64 * 2.0 - 1.0) * aspect;
            let ny = 1.0 - (y as f64 + 0.5) / rh as f64 * 2.0;
            let direction = city_normalize(city_add(
                forward,
                city_add(city_mul(right, nx * fov), city_mul(up, ny * fov)),
            ));
            low.push(city_scene_pixel(
                origin,
                direction,
                time,
                seed,
                height_scale,
                density,
                night_lights,
                &original,
                ow,
                oh,
                place_layer,
                object_center,
                object_right,
                object_up,
                object_normal,
                object_width,
                object_height,
                object_opacity,
            ));
        }
    }

    if rw == ow && rh == oh {
        buf.img.data = low;
    } else {
        for y in 0..oh {
            for x in 0..ow {
                buf.img.data[y * ow + x] = city_upscale(&low, rw, rh, x, y, ow, oh);
            }
        }
    }
    buf
}

pub fn specs() -> Vec<EffectSpec> {
    vec![EffectSpec {
        id: CITY_SDF_EFFECT_ID,
        name: "三维城市（程序化）",
        category: "三维",
        params: vec![
            p("time", "时间偏移", num(0.0), slider(0.0, 600.0, 0.0, 60.0, 2)),
            p("camX", "相机 X 位置", num(13.0), slider(-100.0, 100.0, -30.0, 30.0, 2)),
            p("camY", "相机 Y 高度", num(3.3), slider(-100.0, 100.0, -10.0, 30.0, 2)),
            p("camZ", "相机 Z 位置", num(-3.5), slider(-100.0, 100.0, -30.0, 30.0, 2)),
            p("yawDeg", "水平转向", num(0.0), ParamUi::Angle),
            p("pitchDeg", "俯仰角度", num(0.0), ParamUi::Angle),
            p("autoRotate", "自动旋转 360°", Value::Bool(false), ParamUi::Checkbox),
            p("rotateSpeed", "自动旋转速度", num(30.0), slider(-360.0, 360.0, -180.0, 180.0, 1)),
            p("placeLayer", "在场景中显示图层", Value::Enum(1), ParamUi::Popup { options: vec!["关闭".into(), "开启".into()] }),
            p("objPosX", "图层 X 位置", num(0.0), slider(-20.0, 20.0, -10.0, 10.0, 2)),
            p("objPosY", "图层 Y 位置", num(0.02), slider(-2.0, 5.0, -1.0, 3.0, 3)),
            p("objPosZ", "图层 Z 位置", num(0.0), slider(-20.0, 20.0, -10.0, 10.0, 2)),
            p("objYaw", "图层水平旋转", num(0.0), ParamUi::Angle),
            p("objPitch", "图层俯仰旋转", num(0.0), ParamUi::Angle),
            p("objRoll", "图层翻滚旋转", num(0.0), ParamUi::Angle),
            p("objWidth", "图层宽度", num(0.64), slider(0.01, 5.0, 0.01, 2.0, 2)),
            p("objHeight", "图层高度", num(0.36), slider(0.01, 5.0, 0.01, 2.0, 2)),
            p("objScale", "图层缩放", num(1.0), slider(0.05, 10.0, 0.05, 4.0, 2)),
            p("objOpacity", "图层不透明度", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 2)),
            p("buildingHeight", "建筑高度倍率", num(1.0), slider(0.2, 3.0, 0.2, 2.0, 2)),
            p("buildingDensity", "建筑占地密度", num(0.78), slider(0.35, 0.98, 0.35, 0.98, 2)),
            p("nightLights", "夜景灯光强度", num(85.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
            p("quality", "渲染质量", Value::Enum(1), ParamUi::Popup { options: vec!["省电预览".into(), "标准".into(), "高质量".into()] }),
        ],
        render: city_sdf,
        gpu: false,
        float: true,
    }]
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;
    use crate::{EffectEnv, Params};

    fn city_context(params: &Params, time: f64, seed: u32) -> EffectCtx<'_> {
        EffectCtx {
            params,
            time,
            layer_size: [48.0, 32.0],
            seed,
            adjustment: false,
            env: EffectEnv::default(),
        }
    }

    #[test]
    fn city_sdf_renders_a_deterministic_nontrivial_scene() {
        let spec = crate::find(CITY_SDF_EFFECT_ID).expect("3D City effect is registered");
        let params = Params { values: spec.params.iter().map(|p| (p.id.to_string(), p.default.clone())).collect() };
        let ctx = city_context(&params, 0.73, 11);
        let mut image = effectcraft_raster::Image::new(48, 32);
        image.data.fill([0.2, 0.3, 0.4, 1.0]);
        let input = image.data.clone();
        let first = (spec.render)(&ctx, Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        let second = (spec.render)(&ctx, Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_eq!(first.img.width, 48);
        assert_eq!(first.img.height, 32);
        assert_eq!(first.img.data, second.img.data, "same time and parameters are deterministic");
        assert!(first.img.data.iter().flatten().all(|v| v.is_finite()));
        assert!(first.img.data.iter().all(|p| (p[3] - 1.0).abs() < 1e-6));
        let difference: f32 = first.img.data.iter().zip(input.iter()).map(|(a, b)| (a[0] - b[0]).abs() + (a[1] - b[1]).abs() + (a[2] - b[2]).abs()).sum();
        assert!(difference > 1.0, "the city renderer must produce visible pixels");
    }

    #[test]
    fn city_sdf_camera_and_time_controls_change_the_scene() {
        let spec = crate::find(CITY_SDF_EFFECT_ID).expect("3D City effect is registered");
        let mut values: HashMap<String, Value> = spec.params.iter().map(|p| (p.id.to_string(), p.default.clone())).collect();
        let base = Params { values: values.clone() };
        values.insert("yawDeg".into(), Value::Scalar(55.0));
        values.insert("autoRotate".into(), Value::Bool(true));
        let rotated = Params { values };
        let image = effectcraft_raster::Image::new(48, 32);
        let original = (spec.render)(&city_context(&base, 0.0, 7), Buf { img: image.clone(), offset: [0.0, 0.0], scale: 1.0 });
        let changed = (spec.render)(&city_context(&rotated, 1.2, 7), Buf { img: image, offset: [0.0, 0.0], scale: 1.0 });
        assert_ne!(original.img.data, changed.img.data, "camera rotation must affect the rendered scene");
    }
}
