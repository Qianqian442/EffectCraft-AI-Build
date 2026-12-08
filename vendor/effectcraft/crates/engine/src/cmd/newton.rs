//! Newton-style 2D rigid-body solve and transform-keyframe baking commands.

use serde_json::{Value, json};

use super::{CommandSpec, bad, comp_id, has_comp};
use crate::{Session, cmd};
use effectcraft_project::LayerId;
use effectcraft_time::Tick;

pub fn specs() -> Vec<CommandSpec> {
    vec![cmd!(
        "newton.solve",
        "Newton Physics: Solve and Bake",
        ["Animation"],
        None,
        "{scene: NewtonSimulationSpec, frameCount: number, layerMap: {bodyId: layerId}, startSeconds?: number}",
        has_comp,
        solve_and_bake
    )]
}

fn solve_and_bake(session: &mut Session, params: &Value) -> crate::Result<Value> {
    let comp = comp_id(session, params, "newton.solve")?;
    let scene_value = params.get("scene").cloned()
        .ok_or_else(|| bad("newton.solve", "缺少物理场景参数 scene"))?;
    let scene: crate::physics2d::NewtonSimulationSpec = serde_json::from_value(scene_value)
        .map_err(|error| bad("newton.solve", format!("物理场景格式无效：{error}")))?;
    let frame_count = params.get("frameCount").and_then(Value::as_u64)
        .and_then(|value| u32::try_from(value).ok())
        .ok_or_else(|| bad("newton.solve", "frameCount 必须是正整数"))?;
    let start_seconds = params.get("startSeconds").and_then(Value::as_f64).unwrap_or(0.0);
    if !start_seconds.is_finite() {
        return Err(bad("newton.solve", "开始时间必须是有限数值"));
    }
    let layer_map = params.get("layerMap").and_then(Value::as_object)
        .ok_or_else(|| bad("newton.solve", "缺少 layerMap：需要把每个刚体 ID 映射到图层 ID"))?;
    let result = crate::physics2d::solve(&scene, frame_count)
        .map_err(|error| bad("newton.solve", error))?;
    let start = Tick::from_seconds_f64(start_seconds);
    let frame_duration = Tick::from_seconds_f64(1.0 / scene.frames_per_second as f64);
    let mut baked = 0usize;

    session.edit("Newton Physics Bake", None, |project, _| {
        for track in &result.tracks {
            let layer_id = layer_map.get(&track.id).and_then(Value::as_u64)
                .ok_or_else(|| bad("newton.solve", format!("刚体 {} 缺少有效图层映射", track.id)))?;
            let layer_id = LayerId(layer_id);
            let layer = project.comp_mut(comp).and_then(|composition| composition.layer_mut(layer_id))
                .ok_or_else(|| bad("newton.solve", format!("找不到刚体 {} 对应的图层", track.id)))?;
            let transform = layer.transform_mut()
                .ok_or_else(|| bad("newton.solve", format!("图层 {} 没有变换属性", track.id)))?;
            baked += crate::physics2d::bake_transform_track(track, transform, start, frame_duration)
                .map_err(|error| bad("newton.solve", error))?;
        }
        Ok(())
    })?;

    Ok(json!({
        "ok": true,
        "framesPerSecond": result.frames_per_second,
        "frameCount": result.frame_count,
        "bodies": result.tracks.len(),
        "bakedTransformSamples": baked
    }))
}
