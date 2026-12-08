//! Bake calibrated model-based object poses into a 3D layer's editable transform keys.

use effectcraft_keyframe::{Keyframe, set_key};
use effectcraft_project::{PropGroup, Value};
use effectcraft_time::Tick;
use effectcraft_track::camtrack::linalg::{euler_xyz, rodrigues};
use effectcraft_track::object_pose::ObjectPoseResult;

/// Write solved object translations and Euler orientations into ordinary 3D transform keys.
pub fn bake_object_pose_track(
    results: &[ObjectPoseResult],
    transform: &mut PropGroup,
    start: Tick,
    frame_duration: Tick,
) -> Result<usize, String> {
    if results.is_empty() || frame_duration.0 <= 0 {
        return Err("GeoTracker 跟踪帧或帧间隔无效".to_owned());
    }
    if transform.get("position").is_none() || transform.get("orientation").is_none() {
        return Err("目标图层必须启用三维变换".to_owned());
    }
    for (index, result) in results.iter().enumerate() {
        let time = start + Tick(frame_duration.0.saturating_mul(index as i64));
        let orientation = euler_xyz(&rodrigues(result.pose.rotation));
        if let Some(position) = transform.get_mut("position") {
            set_key(&mut position.keys, Keyframe::new(time, Value::Vec3([
                result.pose.translation[0],
                result.pose.translation[1],
                result.pose.translation[2],
            ])));
        }
        if let Some(rotation) = transform.get_mut("orientation") {
            set_key(&mut rotation.keys, Keyframe::new(time, Value::Vec3(orientation)));
        }
    }
    Ok(results.len())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_empty_pose_tracks_and_non_positive_frame_duration() {
        assert!(bake_object_pose_track(&[], &mut PropGroup::default(), Tick(0), Tick(1)).is_err());
    }
}
