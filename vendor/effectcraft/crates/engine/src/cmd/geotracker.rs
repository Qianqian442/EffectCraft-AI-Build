//! GeoTracker-style calibrated object tracking and editable 3D transform baking.

use serde::Deserialize;
use serde_json::{Value, json};

use super::{CommandSpec, bad, comp_id, has_comp};
use crate::{Session, cmd};
use effectcraft_project::LayerId;
use effectcraft_time::Tick;
use effectcraft_track::object_pose::{
    CameraIntrinsics, ObjectObservation, ObjectPose, ObjectPoseResult, PoseSolveOptions, solve_pose_sequence,
};

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct GeoTrackerInput {
    camera_intrinsics: CameraIntrinsics,
    initial_pose: ObjectPose,
    #[serde(default)]
    options: PoseSolveOptions,
    frames: Vec<Vec<ObjectObservation>>,
}

pub fn specs() -> Vec<CommandSpec> {
    vec![cmd!(
        "geotracker.solve",
        "GeoTracker: Solve Object Motion",
        [],
        None,
        "{layer: number, tracking: {cameraIntrinsics, initialPose, frames: ObjectObservation[][], options?}, startSeconds?}",
        has_comp,
        solve_and_bake
    )]
}

fn solve_and_bake(session: &mut Session, params: &Value) -> crate::Result<Value> {
    let comp = comp_id(session, params)?;
    let layer_id = params.get("layer").and_then(Value::as_u64)
        .ok_or_else(|| bad("geotracker.solve", "缺少目标三维图层 ID"))?;
    let start_seconds = params.get("startSeconds").and_then(Value::as_f64).unwrap_or(0.0);
    if !start_seconds.is_finite() {
        return Err(bad("geotracker.solve", "开始时间必须是有限数值"));
    }
    let input_value = params.get("tracking").cloned()
        .ok_or_else(|| bad("geotracker.solve", "缺少 tracking 跟踪数据"))?;
    let input: GeoTrackerInput = serde_json::from_value(input_value)
        .map_err(|error| bad("geotracker.solve", format!("跟踪数据格式无效：{error}")))?;
    if input.frames.is_empty() || input.frames.len() > 100_000 {
        return Err(bad("geotracker.solve", "跟踪帧数量超出支持范围"));
    }

    let comp_fps = session.project.comp(comp)
        .map(|composition| composition.frame_rate.as_f64())
        .filter(|fps| fps.is_finite() && *fps > 0.0)
        .ok_or_else(|| bad("geotracker.solve", "无法读取合成帧率"))?;
    let frame_duration = Tick::from_seconds_f64(1.0 / comp_fps);
    let start = Tick::from_seconds_f64(start_seconds);
    let results: Vec<ObjectPoseResult> = solve_pose_sequence(
        input.camera_intrinsics,
        &input.frames,
        input.initial_pose,
        input.options,
    ).map_err(|error| bad("geotracker.solve", error.to_string()))?;

    let mut total_rms = 0.0;
    let mut min_inliers = usize::MAX;
    for result in &results {
        total_rms += result.reprojection_rms;
        min_inliers = min_inliers.min(result.inliers);
    }
    let average_rms = total_rms / results.len() as f64;

    session.edit("GeoTracker Object Motion Bake", None, |project, _| {
        let layer = project.comp_mut(comp)
            .and_then(|composition| composition.layer_mut(LayerId(layer_id)))
            .ok_or_else(|| bad("geotracker.solve", "找不到目标图层"))?;
        layer.switches.three_d = true;
        let transform = layer.transform_mut()
            .ok_or_else(|| bad("geotracker.solve", "目标图层缺少变换属性"))?;
        crate::object_pose::bake_object_pose_track(&results, transform, start, frame_duration)
            .map_err(|error| bad("geotracker.solve", error))?;
        Ok(())
    })?;

    Ok(json!({
        "ok": true,
        "frames": results.len(),
        "averageReprojectionRms": average_rms,
        "minimumInlierPins": min_inliers,
        "baked3DTransformKeys": results.len()
    }))
}
