//! GeoTracker-style calibrated object tracking and editable 3D transform baking.

use serde::Deserialize;
use serde_json::{Value, json};

use super::{CommandSpec, bad, comp_id, has_comp};
use crate::{EngineError, Session, cmd};
use effectcraft_project::{LayerId, PropGroup};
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
    ),
    cmd!(
        "geotracker.solveFromMotionTrackers",
        "GeoTracker: Solve from Motion Trackers",
        [],
        None,
        "{layer: modelLayerId, trackingLayer: footageLayerId, trackers: [{uid, modelPoints: [[x,y,z],...]}], cameraIntrinsics, initialPose, options?, startSeconds?, endSeconds?}",
        has_comp,
        solve_from_motion_trackers
    )]
}

fn solve_from_motion_trackers(session: &mut Session, params: &Value) -> crate::Result<Value> {
    let comp_id = comp_id(session, params)?;
    let target_id = params.get("layer").and_then(Value::as_u64)
        .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "缺少目标 3D 模型图层 ID"))?;
    let source_id = params.get("trackingLayer").and_then(Value::as_u64)
        .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "缺少视频跟踪源图层 ID"))?;
    let comp = session.project.comp(comp_id).ok_or(EngineError::NoComp)?;
    let tracking_layer = comp.layer(LayerId(source_id))
        .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "找不到运动跟踪源图层"))?;
    if !comp.layer(LayerId(target_id)).is_some_and(|layer| layer.source.is_model()) {
        return Err(bad("geotracker.solveFromMotionTrackers", "目标必须是已导入的 3D 模型或三维基础体图层"));
    }

    let intrinsics: CameraIntrinsics = serde_json::from_value(
        params.get("cameraIntrinsics").cloned()
            .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "缺少 cameraIntrinsics"))?
    ).map_err(|error| bad("geotracker.solveFromMotionTrackers", format!("相机内参无效：{error}")))?;
    let initial_pose: ObjectPose = serde_json::from_value(
        params.get("initialPose").cloned()
            .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "缺少 initialPose"))?
    ).map_err(|error| bad("geotracker.solveFromMotionTrackers", format!("初始模型姿态无效：{error}")))?;
    let options: PoseSolveOptions = match params.get("options") {
        Some(value) => serde_json::from_value(value.clone())
            .map_err(|error| bad("geotracker.solveFromMotionTrackers", format!("解算选项无效：{error}")))?,
        None => PoseSolveOptions::default(),
    };
    let tracker_specs = params.get("trackers").and_then(Value::as_array)
        .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "trackers 必须是跟踪器数组"))?;
    if tracker_specs.is_empty() || tracker_specs.len() > 64 {
        return Err(bad("geotracker.solveFromMotionTrackers", "至少需要一个、最多支持 64 个运动跟踪器"));
    }

    let mut selected_trackers: Vec<(Vec<[f64; 3]>, Vec<&PropGroup>)> = Vec::new();
    for spec in tracker_specs {
        let uid = spec.get("uid").and_then(Value::as_u64)
            .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "每个 tracker 缺少 uid"))?;
        let model_points_value = spec.get("modelPoints").and_then(Value::as_array)
            .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", format!("跟踪器 {uid} 缺少 modelPoints")))?;
        let mut model_points = Vec::with_capacity(model_points_value.len());
        for value in model_points_value {
            let point = value.as_array().filter(|point| point.len() == 3)
                .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "modelPoints 中每个点必须是 [x,y,z]"))?;
            let xyz = [
                point[0].as_f64().unwrap_or(f64::NAN),
                point[1].as_f64().unwrap_or(f64::NAN),
                point[2].as_f64().unwrap_or(f64::NAN),
            ];
            if !xyz.iter().all(|value| value.is_finite()) {
                return Err(bad("geotracker.solveFromMotionTrackers", "模型控制点包含非有限坐标"));
            }
            model_points.push(xyz);
        }
        let group = tracking_layer.tracker(uid)
            .map(|(group, _)| group)
            .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", format!("跟踪源图层没有 uid={uid} 的运动跟踪器")))?;
        let points: Vec<_> = group.track_points().collect();
        if points.len() != model_points.len() {
            return Err(bad("geotracker.solveFromMotionTrackers", format!(
                "跟踪器 {} 有 {} 个跟踪点，但传入了 {} 个模型坐标",
                group.name, points.len(), model_points.len()
            )));
        }
        if points.iter().any(|point| point.get("attachPoint").is_none()) {
            return Err(bad("geotracker.solveFromMotionTrackers", format!("跟踪器 {} 缺少 Attach Point 数据", group.name)));
        }
        selected_trackers.push((model_points, points));
    }

    let fps = comp.frame_rate.as_f64();
    if !fps.is_finite() || fps <= 0.0 {
        return Err(bad("geotracker.solveFromMotionTrackers", "无法读取有效的合成帧率"));
    }
    let frame_duration = comp.frame_duration();
    let source_layer = tracking_layer;
    let first_key = selected_trackers.iter()
        .flat_map(|(_, points)| points.iter())
        .filter_map(|point| point.get("attachPoint"))
        .flat_map(|property| property.keys.first().map(|key| source_layer.comp_time(key.time)))
        .min()
        .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "运动跟踪器尚无已分析的 Attach Point 关键帧"))?;
    let last_key = selected_trackers.iter()
        .flat_map(|(_, points)| points.iter())
        .filter_map(|point| point.get("attachPoint"))
        .flat_map(|property| property.keys.last().map(|key| source_layer.comp_time(key.time)))
        .max()
        .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "运动跟踪器尚无已分析的 Attach Point 关键帧"))?;

    let start_seconds = params.get("startSeconds").and_then(Value::as_f64).unwrap_or(first_key.seconds());
    let end_seconds = params.get("endSeconds").and_then(Value::as_f64).unwrap_or(last_key.seconds());
    if !start_seconds.is_finite() || !end_seconds.is_finite() || end_seconds < start_seconds {
        return Err(bad("geotracker.solveFromMotionTrackers", "跟踪区间无效"));
    }
    let start = Tick::from_seconds_f64(start_seconds);
    let end = Tick::from_seconds_f64(end_seconds);
    let frame_count = (((end - start).seconds() / frame_duration.seconds()).floor() as usize + 1).min(100_000);
    if frame_count == 0 {
        return Err(bad("geotracker.solveFromMotionTrackers", "跟踪区间没有可用帧"));
    }

    let mut frames = Vec::with_capacity(frame_count);
    for frame_index in 0..frame_count {
        let comp_time = Tick::from_seconds_f64(start.seconds() + frame_index as f64 / fps);
        let layer_time = source_layer.layer_time(comp_time);
        let mut observations = Vec::new();
        for (model_points, points) in &selected_trackers {
            for (model_point, track_point) in model_points.iter().zip(points.iter()) {
                let image_point = track_point.get("attachPoint")
                    .map(|property| property.value_at(layer_time).as_vec2())
                    .unwrap_or([0.0; 2]);
                let confidence = track_point.get("confidence")
                    .map(|property| (property.value_at(layer_time).as_f64() / 100.0).clamp(0.0, 1.0))
                    .unwrap_or(1.0);
                observations.push(ObjectObservation {
                    object_point: *model_point,
                    image_point,
                    confidence,
                });
            }
        }
        if observations.iter().filter(|point| point.confidence > 0.0).count() < 6 {
            return Err(bad("geotracker.solveFromMotionTrackers", format!("第 {} 帧少于 6 个有效控制点", frame_index + 1)));
        }
        frames.push(observations);
    }

    let results = solve_pose_sequence(intrinsics, &frames, initial_pose, options)
        .map_err(|error| bad("geotracker.solveFromMotionTrackers", error.to_string()))?;
    let average_rms = results.iter().map(|result| result.reprojection_rms).sum::<f64>() / results.len() as f64;
    let minimum_inliers = results.iter().map(|result| result.inliers).min().unwrap_or(0);
    session.edit("GeoTracker Motion Tracker Solve", None, |project, _| {
        let target = project.comp_mut(comp_id).and_then(|comp| comp.layer_mut(LayerId(target_id)))
            .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "目标模型图层已不存在"))?;
        target.switches.three_d = true;
        let transform = target.transform_mut()
            .ok_or_else(|| bad("geotracker.solveFromMotionTrackers", "目标模型图层缺少变换属性"))?;
        crate::object_pose::bake_object_pose_track(&results, transform, start, frame_duration)
            .map_err(|error| bad("geotracker.solveFromMotionTrackers", error))?;
        Ok(())
    })?;

    Ok(json!({
        "ok": true,
        "sourceLayer": source_id,
        "targetModelLayer": target_id,
        "trackers": tracker_specs.len(),
        "frames": results.len(),
        "averageReprojectionRms": average_rms,
        "minimumInlierPins": minimum_inliers,
        "baked3DTransformKeys": results.len()
    }))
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
