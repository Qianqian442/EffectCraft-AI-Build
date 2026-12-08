//! Deterministic 2D rigid-body simulation used by the mobile Newton-style workspace.
//!
//! EFFECTCRAFT_NEWTON_RAPIER_2D_V1
//! The solver is Rapier 2D (Apache-2.0). This module exposes serializable scene descriptions
//! and transform samples rather than leaking Rapier handles into project files. Callers can
//! persist the input scene and bake returned samples into ordinary transform keyframes.

use effectcraft_keyframe::{Keyframe, set_key};
use effectcraft_project::{PropGroup, Value};
use effectcraft_time::Tick;
use std::collections::{HashMap, HashSet};
use rapier2d::prelude::{
    ColliderBuilder, FixedJointBuilder, PhysicsWorld, PrismaticJointBuilder, RevoluteJointBuilder,
    RigidBodyBuilder, RigidBodyHandle, SpringJointBuilder, Vector,
};
use serde::{Deserialize, Serialize};

const MAX_BODIES: usize = 4096;
const MAX_FRAMES: usize = 100_000;
const MAX_TOTAL_SAMPLES: usize = 1_000_000;
const MAX_JOINTS: usize = 8192;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub enum NewtonBodyKind { #[default] Dynamic, Static, Kinematic }

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "camelCase")]
pub enum NewtonColliderShape {
    Box { half_width: f32, half_height: f32 },
    Circle { radius: f32 },
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct NewtonBodySpec {
    pub id: String,
    #[serde(default)]
    pub body_kind: NewtonBodyKind,
    pub shape: NewtonColliderShape,
    /// Composition-space position, in pixels.
    pub position: [f32; 2],
    #[serde(default)]
    pub rotation: f32,
    #[serde(default)]
    pub velocity: [f32; 2],
    #[serde(default)]
    pub angular_velocity: f32,
    #[serde(default)]
    pub force: [f32; 2],
    #[serde(default)]
    pub torque: f32,
    #[serde(default)]
    pub linear_damping: f32,
    #[serde(default)]
    pub angular_damping: f32,
    #[serde(default = "default_density")]
    pub density: f32,
    #[serde(default = "default_friction")]
    pub friction: f32,
    #[serde(default)]
    pub restitution: f32,
    #[serde(default)]
    pub fixed_rotation: bool,
    #[serde(default)]
    pub sensor: bool,
}

fn default_density() -> f32 { 1.0 }
fn default_friction() -> f32 { 0.5 }


#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub enum NewtonJointKind {
    #[default]
    Fixed,
    Revolute,
    Prismatic,
    Spring,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct NewtonJointSpec {
    pub id: String,
    pub body_a: String,
    pub body_b: String,
    #[serde(default)]
    pub kind: NewtonJointKind,
    #[serde(default)]
    pub anchor_a: [f32; 2],
    #[serde(default)]
    pub anchor_b: [f32; 2],
    #[serde(default = "default_axis")]
    pub axis: [f32; 2],
    #[serde(default)]
    pub limits: Option<[f32; 2]>,
    #[serde(default = "default_spring_length")]
    pub rest_length: f32,
    #[serde(default = "default_spring_stiffness")]
    pub stiffness: f32,
    #[serde(default = "default_spring_damping")]
    pub damping: f32,
}

fn default_axis() -> [f32; 2] { [1.0, 0.0] }
fn default_spring_length() -> f32 { 100.0 }
fn default_spring_stiffness() -> f32 { 40.0 }
fn default_spring_damping() -> f32 { 4.0 }

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default, rename_all = "camelCase")]
pub struct NewtonSimulationSpec {
    pub gravity: [f32; 2],
    /// Exact composition frame rate; wall-clock frame times are never used.
    pub frames_per_second: f64,
    pub bodies: Vec<NewtonBodySpec>,
    pub joints: Vec<NewtonJointSpec>,
}

impl Default for NewtonSimulationSpec {
    fn default() -> Self {
        Self { gravity: [0.0, 980.0], frames_per_second: 60.0, bodies: Vec::new(), joints: Vec::new() }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct NewtonTransformSample {
    pub frame: u32,
    pub position: [f32; 2],
    pub rotation: f32,
    pub velocity: [f32; 2],
    pub angular_velocity: f32,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct NewtonBodyTrack {
    pub id: String,
    pub samples: Vec<NewtonTransformSample>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct NewtonSimulationResult {
    pub frames_per_second: f64,
    pub frame_count: u32,
    pub tracks: Vec<NewtonBodyTrack>,
}

fn finite_pair(value: [f32; 2]) -> bool {
    value[0].is_finite() && value[1].is_finite()
}

fn validate(spec: &NewtonSimulationSpec, frame_count: u32) -> Result<(), String> {
    if frame_count == 0 || frame_count as usize > MAX_FRAMES {
        return Err(format!("求解帧数必须在 1 到 {MAX_FRAMES} 之间"));
    }
    if spec.bodies.is_empty() || spec.bodies.len() > MAX_BODIES {
        return Err(format!("刚体数量必须在 1 到 {MAX_BODIES} 之间"));
    }
    if !spec.frames_per_second.is_finite() || !(1.0..=240.0).contains(&spec.frames_per_second) {
        return Err("模拟帧率必须在 1 到 240 之间".to_owned());
    }
    if !finite_pair(spec.gravity) {
        return Err("重力参数必须是有限数值".to_owned());
    }
    let sample_budget = (frame_count as usize).checked_mul(spec.bodies.len())
        .ok_or_else(|| "模拟数据规模超出限制".to_owned())?;
    if sample_budget > MAX_TOTAL_SAMPLES {
        return Err(format!("模拟结果最多允许 {MAX_TOTAL_SAMPLES} 个刚体帧样本"));
    }
    let mut ids = HashSet::with_capacity(spec.bodies.len());
    for body in &spec.bodies {
        if !ids.insert(body.id.as_str()) {
            return Err(format!("刚体 ID 重复：{}", body.id));
        }
        if body.id.trim().is_empty() || !finite_pair(body.position) || !finite_pair(body.velocity)
            || !body.rotation.is_finite() || !body.angular_velocity.is_finite()
            || !finite_pair(body.force) || !body.torque.is_finite()
            || !body.linear_damping.is_finite() || body.linear_damping < 0.0
            || !body.angular_damping.is_finite() || body.angular_damping < 0.0
            || !body.density.is_finite() || body.density <= 0.0
            || !body.friction.is_finite() || body.friction < 0.0
            || !body.restitution.is_finite() || !(0.0..=1.0).contains(&body.restitution)
        {
            return Err(format!("刚体 {} 的参数无效", body.id));
        }
        match body.shape {
            NewtonColliderShape::Box { half_width, half_height }
                if !half_width.is_finite() || !half_height.is_finite()
                    || half_width <= 0.0 || half_height <= 0.0 =>
                return Err(format!("刚体 {} 的碰撞箱尺寸无效", body.id)),
            NewtonColliderShape::Circle { radius }
                if !radius.is_finite() || radius <= 0.0 =>
                return Err(format!("刚体 {} 的碰撞圆半径无效", body.id)),
            _ => {}
        }
    }
    if spec.joints.len() > MAX_JOINTS {
        return Err(format!("关节数量不能超过 {MAX_JOINTS}"));
    }
    let mut joint_ids = HashSet::with_capacity(spec.joints.len());
    for joint in &spec.joints {
        if joint.id.trim().is_empty() || !joint_ids.insert(joint.id.as_str()) {
            return Err(format!("关节 ID 无效或重复：{}", joint.id));
        }
        if joint.body_a == joint.body_b || !ids.contains(joint.body_a.as_str()) || !ids.contains(joint.body_b.as_str()) {
            return Err(format!("关节 {} 引用了无效或相同的刚体", joint.id));
        }
        if !finite_pair(joint.anchor_a) || !finite_pair(joint.anchor_b) || !finite_pair(joint.axis) {
            return Err(format!("关节 {} 的锚点或轴参数无效", joint.id));
        }
        if joint.kind == NewtonJointKind::Prismatic && joint.axis[0].hypot(joint.axis[1]) <= 1e-6 {
            return Err(format!("关节 {} 的滑动轴不能为零", joint.id));
        }
        if let Some(limits) = joint.limits {
            if !limits[0].is_finite() || !limits[1].is_finite() || limits[0] > limits[1] {
                return Err(format!("关节 {} 的限制范围无效", joint.id));
            }
        }
        if joint.kind == NewtonJointKind::Spring
            && (!joint.rest_length.is_finite() || joint.rest_length <= 0.0
                || !joint.stiffness.is_finite() || joint.stiffness < 0.0
                || !joint.damping.is_finite() || joint.damping < 0.0)
        {
            return Err(format!("弹簧关节 {} 的长度、刚度或阻尼无效", joint.id));
        }
    }
    Ok(())
}

/// Solve a scene at a fixed timestep and return editable per-frame transforms.
///
/// Collision geometry is expressed in composition pixels. Persist NewtonSimulationSpec as the
/// editable simulation setup and write returned samples to ordinary position/rotation keyframes.
pub fn solve(spec: &NewtonSimulationSpec, frame_count: u32) -> Result<NewtonSimulationResult, String> {
    validate(spec, frame_count)?;

    let mut world = PhysicsWorld::new();
    world.gravity = Vector::new(spec.gravity[0], spec.gravity[1]);
    world.integration_parameters.dt = (1.0 / spec.frames_per_second) as f32;

    let mut handles: Vec<(String, RigidBodyHandle)> = Vec::with_capacity(spec.bodies.len());
    let mut handles_by_id: HashMap<&str, RigidBodyHandle> = HashMap::with_capacity(spec.bodies.len());
    for body in &spec.bodies {
        let mut builder = match body.body_kind {
            NewtonBodyKind::Dynamic => RigidBodyBuilder::dynamic(),
            NewtonBodyKind::Static => RigidBodyBuilder::fixed(),
            NewtonBodyKind::Kinematic => RigidBodyBuilder::kinematic_position_based(),
        };
        builder = builder
            .translation(Vector::new(body.position[0], body.position[1]))
            .rotation(body.rotation)
            .linvel(Vector::new(body.velocity[0], body.velocity[1]))
            .angvel(body.angular_velocity)
            .linear_damping(body.linear_damping)
            .angular_damping(body.angular_damping);
        if body.fixed_rotation { builder = builder.lock_rotations(); }

        let collider = match body.shape {
            NewtonColliderShape::Box { half_width, half_height } =>
                ColliderBuilder::cuboid(half_width, half_height),
            NewtonColliderShape::Circle { radius } => ColliderBuilder::ball(radius),
        }
        .density(body.density)
        .friction(body.friction)
        .restitution(body.restitution)
        .sensor(body.sensor);

        let (handle, _) = world.insert(builder, collider);
        if let Some(rigid_body) = world.bodies.get_mut(handle) {
            if body.force != [0.0, 0.0] {
                rigid_body.add_force(Vector::new(body.force[0], body.force[1]), true);
            }
            if body.torque != 0.0 {
                rigid_body.add_torque(body.torque, true);
            }
        }
        handles_by_id.insert(body.id.as_str(), handle);
        handles.push((body.id.clone(), handle));
    }

    for joint in &spec.joints {
        let body_a = *handles_by_id.get(joint.body_a.as_str())
            .ok_or_else(|| format!("关节 {} 找不到第一个刚体", joint.id))?;
        let body_b = *handles_by_id.get(joint.body_b.as_str())
            .ok_or_else(|| format!("关节 {} 找不到第二个刚体", joint.id))?;
        let anchor_a = Vector::new(joint.anchor_a[0], joint.anchor_a[1]);
        let anchor_b = Vector::new(joint.anchor_b[0], joint.anchor_b[1]);
        match joint.kind {
            NewtonJointKind::Fixed => {
                let builder = FixedJointBuilder::new().local_anchor1(anchor_a).local_anchor2(anchor_b);
                world.impulse_joints.insert(body_a, body_b, builder, true);
            }
            NewtonJointKind::Revolute => {
                let mut builder = RevoluteJointBuilder::new().local_anchor1(anchor_a).local_anchor2(anchor_b);
                if let Some(limits) = joint.limits { builder = builder.limits(limits); }
                world.impulse_joints.insert(body_a, body_b, builder, true);
            }
            NewtonJointKind::Prismatic => {
                let axis = Vector::new(joint.axis[0], joint.axis[1]).normalize();
                let mut builder = PrismaticJointBuilder::new(axis).local_anchor1(anchor_a).local_anchor2(anchor_b);
                if let Some(limits) = joint.limits { builder = builder.limits(limits); }
                world.impulse_joints.insert(body_a, body_b, builder, true);
            }
            NewtonJointKind::Spring => {
                let builder = SpringJointBuilder::new(joint.rest_length, joint.stiffness, joint.damping)
                    .local_anchor1(anchor_a).local_anchor2(anchor_b);
                world.impulse_joints.insert(body_a, body_b, builder, true);
            }
        }
    }

    let mut tracks: Vec<NewtonBodyTrack> = handles.iter()
        .map(|(id, _)| NewtonBodyTrack { id: id.clone(), samples: Vec::with_capacity(frame_count as usize) })
        .collect();

    for frame in 0..frame_count {
        world.step();
        for (index, (_, handle)) in handles.iter().enumerate() {
            let body = world.bodies.get(*handle)
                .ok_or_else(|| "物理求解器丢失了刚体句柄".to_owned())?;
            let position = body.translation();
            let velocity = body.linvel();
            tracks[index].samples.push(NewtonTransformSample {
                frame,
                position: [position.x, position.y],
                rotation: body.rotation().angle(),
                velocity: [velocity.x, velocity.y],
                angular_velocity: body.angvel(),
            });
        }
    }

    Ok(NewtonSimulationResult {
        frames_per_second: spec.frames_per_second,
        frame_count,
        tracks,
    })
}


/// Bake one simulated body's samples into the layer's ordinary transform keyframes.
/// Rapier stores angles in radians; EffectCraft transform rotation is expressed in degrees.
pub fn bake_transform_track(
    track: &NewtonBodyTrack,
    transform: &mut PropGroup,
    start: Tick,
    frame_duration: Tick,
) -> Result<usize, String> {
    if frame_duration.0 <= 0 {
        return Err("关键帧间隔必须大于零".to_owned());
    }
    let separated_position = transform.get("positionX").is_some() || transform.get("positionY").is_some();
    if separated_position && (transform.get("positionX").is_none() || transform.get("positionY").is_none()) {
        return Err("图层分离位置属性不完整".to_owned());
    }
    if !separated_position && transform.get("position").is_none() {
        return Err("图层缺少位置属性".to_owned());
    }
    if transform.get("rotation").is_none() {
        return Err("图层缺少旋转属性".to_owned());
    }
    let z = match transform.get("position").map(|p| &p.value) {
        Some(Value::Vec3(value)) => value[2],
        _ => 0.0,
    };
    for sample in &track.samples {
        let offset = frame_duration.0.saturating_mul(sample.frame as i64);
        let time = start + Tick(offset);
        if separated_position {
            if let Some(prop) = transform.get_mut("positionX") {
                set_key(&mut prop.keys, Keyframe::new(time, Value::Scalar(sample.position[0] as f64)));
            }
            if let Some(prop) = transform.get_mut("positionY") {
                set_key(&mut prop.keys, Keyframe::new(time, Value::Scalar(sample.position[1] as f64)));
            }
        } else if let Some(prop) = transform.get_mut("position") {
            set_key(&mut prop.keys, Keyframe::new(time, Value::Vec3([sample.position[0] as f64, sample.position[1] as f64, z])));
        }
        if let Some(prop) = transform.get_mut("rotation") {
            set_key(&mut prop.keys, Keyframe::new(time, Value::Scalar((sample.rotation as f64).to_degrees())));
        }
    }
    Ok(track.samples.len())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn falling_circle() -> NewtonSimulationSpec {
        NewtonSimulationSpec {
            gravity: [0.0, 100.0],
            frames_per_second: 60.0,
            joints: Vec::new(),
            bodies: vec![NewtonBodySpec {
                id: "ball-1".to_owned(),
                body_kind: NewtonBodyKind::Dynamic,
                shape: NewtonColliderShape::Circle { radius: 8.0 },
                position: [10.0, 0.0],
                rotation: 0.0,
                velocity: [0.0, 0.0],
                angular_velocity: 0.0,
                force: [0.0, 0.0],
                torque: 0.0,
                linear_damping: 0.0,
                angular_damping: 0.0,
                density: 1.0,
                friction: 0.5,
                restitution: 0.0,
                fixed_rotation: false,
                sensor: false,
            }],
        }
    }

    #[test]
    fn gravity_advances_dynamic_body_and_returns_editable_samples() -> Result<(), String> {
        let result = solve(&falling_circle(), 30)?;
        assert_eq!(result.tracks[0].samples.len(), 30);
        let first = result.tracks[0].samples[0];
        let last = result.tracks[0].samples[29];
        assert!(last.position[1] > first.position[1]);
        assert_eq!(last.frame, 29);
        Ok(())
    }

    #[test]
    fn fractional_composition_frame_rate_is_preserved() -> Result<(), String> {
        let mut spec = falling_circle();
        spec.frames_per_second = 29.97;
        let result = solve(&spec, 30)?;
        assert!((result.frames_per_second - 29.97).abs() < 1e-9);
        Ok(())
    }

    #[test]
    fn static_body_does_not_move_under_gravity() -> Result<(), String> {
        let mut spec = falling_circle();
        spec.bodies[0].body_kind = NewtonBodyKind::Static;
        let result = solve(&spec, 8)?;
        let samples = &result.tracks[0].samples;
        assert!(samples.iter().all(|sample| sample.position == [10.0, 0.0]));
        Ok(())
    }

    #[test]
    fn fixed_joint_keeps_two_bodies_in_one_rigid_group() -> Result<(), String> {
        let mut spec = falling_circle();
        let mut second = spec.bodies[0].clone();
        second.id = "ball-2".to_owned();
        second.position = [60.0, 0.0];
        spec.bodies.push(second);
        spec.joints.push(NewtonJointSpec {
            id: "weld-1".to_owned(),
            body_a: "ball-1".to_owned(),
            body_b: "ball-2".to_owned(),
            kind: NewtonJointKind::Fixed,
            anchor_a: [0.0, 0.0],
            anchor_b: [-50.0, 0.0],
            axis: [1.0, 0.0],
            limits: None,
            rest_length: 50.0,
            stiffness: 40.0,
            damping: 4.0,
        });
        let result = solve(&spec, 60)?;
        let a = result.tracks[0].samples[59].position;
        let b = result.tracks[1].samples[59].position;
        let distance = (b[0] - a[0]).hypot(b[1] - a[1]);
        assert!((distance - 50.0).abs() < 0.5, "joint distance drifted: {distance}");
        Ok(())
    }

    #[test]
    fn rejects_non_finite_scene_values() {
        let mut spec = falling_circle();
        spec.gravity[0] = f32::NAN;
        assert!(solve(&spec, 2).is_err());
    }
}
