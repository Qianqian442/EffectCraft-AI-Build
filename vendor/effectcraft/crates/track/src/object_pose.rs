//! Model-based 3D object pose estimation for the GeoTracker-style workflow.
//!
//! This is a calibrated PnP-style solver: 3D model pins are paired with 2D image tracks,
//! then a robust Levenberg-Marquardt solve estimates the object's six-degree-of-freedom pose.
//! It complements (and is deliberately separate from) the existing moving-camera solver.

use crate::camtrack::linalg::{cholesky_solve, mv, rodrigues};
use crate::klt::{GrayPyramid, LkOpts, analysis_factor, track};
use crate::Frame;
use serde::{Deserialize, Serialize};
use std::fmt;

const MIN_CORRESPONDENCES: usize = 6;
const MAX_CORRESPONDENCES: usize = 100_000;
const MAX_ITERATIONS: usize = 100;

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CameraIntrinsics {
    pub focal_x: f64,
    pub focal_y: f64,
    pub principal_x: f64,
    pub principal_y: f64,
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ObjectObservation {
    pub object_point: [f64; 3],
    pub image_point: [f64; 2],
    /// Match confidence in the inclusive range 0..=1.
    #[serde(default = "default_confidence")]
    pub confidence: f64,
}

fn default_confidence() -> f64 { 1.0 }


#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ModelPin {
    pub object_point: [f64; 3],
    /// User-placed image position in layer pixels on the reference frame.
    pub image_point: [f64; 2],
}

/// Tracks user-placed 3D model pins through decoded video frames with pyramidal Lucas-Kanade.
pub struct ObjectPinTracker {
    pins: Vec<ModelPin>,
    active: Vec<bool>,
    previous: GrayPyramid,
    factor: usize,
}

impl ObjectPinTracker {
    pub fn new(reference: &Frame<'_>, pins: Vec<ModelPin>) -> Result<Self, String> {
        if reference.img.is_empty() {
            return Err("GeoTracker 参考帧为空".to_owned());
        }
        if pins.len() < MIN_CORRESPONDENCES || pins.len() > MAX_CORRESPONDENCES {
            return Err(format!("GeoTracker 至少需要 {MIN_CORRESPONDENCES} 个三维控制点"));
        }
        for pin in &pins {
            if !finite3(pin.object_point) || !finite2(pin.image_point) {
                return Err("GeoTracker 三维控制点包含无效坐标".to_owned());
            }
            let image = [pin.image_point[0] + reference.offset[0], pin.image_point[1] + reference.offset[1]];
            if image[0] < 0.0 || image[1] < 0.0
                || image[0] >= reference.img.width as f64 || image[1] >= reference.img.height as f64
            {
                return Err("GeoTracker 图像控制点超出素材边界".to_owned());
            }
        }
        let factor = analysis_factor(reference.img.width, reference.img.height, 720);
        let previous = GrayPyramid::from_image(reference.img, reference.offset, factor, 3);
        Ok(Self { active: vec![true; pins.len()], pins, previous, factor })
    }

    /// Track every active pin into the next decoded frame and return current 3D/2D matches.
    pub fn step(&mut self, frame: &Frame<'_>) -> Result<Vec<ObjectObservation>, String> {
        if frame.img.is_empty() {
            return Err("GeoTracker 无法分析空视频帧".to_owned());
        }
        let next = GrayPyramid::from_image(frame.img, frame.offset, self.factor, 3);
        let points: Vec<[f64; 2]> = self.pins.iter()
            .map(|pin| self.previous.to_plane(pin.image_point))
            .collect();
        let tracked = track(
            &self.previous,
            &next,
            &points,
            None,
            &LkOpts { radius: 8, iterations: 40, epsilon: 0.005, min_eigen: 1e-8, fb_max: 1.5, ..Default::default() },
        );
        for (index, point) in tracked.into_iter().enumerate() {
            if !self.active[index] { continue; }
            match point {
                Some(position) => {
                    let layer_position = next.to_layer(position);
                    if finite2(layer_position) {
                        self.pins[index].image_point = layer_position;
                    } else {
                        self.active[index] = false;
                    }
                }
                None => self.active[index] = false,
            }
        }
        self.previous = next;
        if self.active_pin_count() < MIN_CORRESPONDENCES {
            return Err("GeoTracker 跟踪丢失过多控制点，请在当前帧重新放置控制点".to_owned());
        }
        Ok(self.observations())
    }

    /// Reposition a lost or drifted pin manually on the current frame.
    pub fn set_pin_image_position(&mut self, index: usize, position: [f64; 2]) -> Result<(), String> {
        if index >= self.pins.len() || !finite2(position) {
            return Err("GeoTracker 控制点索引或位置无效".to_owned());
        }
        self.pins[index].image_point = position;
        self.active[index] = true;
        Ok(())
    }

    pub fn observations(&self) -> Vec<ObjectObservation> {
        self.pins.iter().enumerate().map(|(index, pin)| ObjectObservation {
            object_point: pin.object_point,
            image_point: pin.image_point,
            confidence: if self.active[index] { 1.0 } else { 0.0 },
        }).collect()
    }

    pub fn active_pin_count(&self) -> usize {
        self.active.iter().filter(|active| **active).count()
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ObjectPose {
    /// Rodrigues axis-angle vector, in radians.
    pub rotation: [f64; 3],
    /// Object origin in camera coordinates; positive Z points forward.
    pub translation: [f64; 3],
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default, rename_all = "camelCase")]
pub struct PoseSolveOptions {
    pub max_iterations: usize,
    pub huber_threshold_px: f64,
    pub initial_damping: f64,
    pub convergence_epsilon: f64,
}

impl Default for PoseSolveOptions {
    fn default() -> Self {
        Self {
            max_iterations: 40,
            huber_threshold_px: 4.0,
            initial_damping: 1e-3,
            convergence_epsilon: 1e-8,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ObjectPoseResult {
    pub pose: ObjectPose,
    pub reprojection_rms: f64,
    pub inliers: usize,
    pub observations: usize,
    pub iterations: usize,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PoseSolveError(pub String);

impl fmt::Display for PoseSolveError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str(&self.0)
    }
}

impl std::error::Error for PoseSolveError {}

fn finite3(value: [f64; 3]) -> bool {
    value.iter().all(|v| v.is_finite())
}

fn finite2(value: [f64; 2]) -> bool {
    value.iter().all(|v| v.is_finite())
}

/// Project a model-space point into image pixels for a pose and calibrated pinhole camera.
pub fn project_point(
    intrinsics: CameraIntrinsics,
    pose: ObjectPose,
    point: [f64; 3],
) -> Option<[f64; 2]> {
    let rotation = rodrigues(pose.rotation);
    let mut camera_point = mv(&rotation, point);
    for (axis, translation) in camera_point.iter_mut().zip(pose.translation) {
        *axis += translation;
    }
    if !finite3(camera_point) || camera_point[2] <= 1e-8 {
        return None;
    }
    let projected = [
        intrinsics.focal_x * camera_point[0] / camera_point[2] + intrinsics.principal_x,
        intrinsics.focal_y * camera_point[1] / camera_point[2] + intrinsics.principal_y,
    ];
    finite2(projected).then_some(projected)
}

fn validate(
    intrinsics: CameraIntrinsics,
    observations: &[ObjectObservation],
    initial: ObjectPose,
    options: PoseSolveOptions,
) -> Result<(), PoseSolveError> {
    if !intrinsics.focal_x.is_finite() || !intrinsics.focal_y.is_finite()
        || intrinsics.focal_x <= 0.0 || intrinsics.focal_y <= 0.0
        || !intrinsics.principal_x.is_finite() || !intrinsics.principal_y.is_finite()
    {
        return Err(PoseSolveError("camera intrinsics are invalid".into()));
    }
    if observations.len() < MIN_CORRESPONDENCES || observations.len() > MAX_CORRESPONDENCES {
        return Err(PoseSolveError(format!(
            "object pose solve needs {MIN_CORRESPONDENCES} to {MAX_CORRESPONDENCES} correspondences"
        )));
    }
    if !finite3(initial.rotation) || !finite3(initial.translation) {
        return Err(PoseSolveError("initial object pose is not finite".into()));
    }
    if options.max_iterations == 0 || options.max_iterations > MAX_ITERATIONS
        || !options.huber_threshold_px.is_finite() || options.huber_threshold_px <= 0.0
        || !options.initial_damping.is_finite() || options.initial_damping <= 0.0
        || !options.convergence_epsilon.is_finite() || options.convergence_epsilon <= 0.0
    {
        return Err(PoseSolveError("pose solver options are outside supported limits".into()));
    }
    for observation in observations {
        if !finite3(observation.object_point) || !finite2(observation.image_point)
            || !observation.confidence.is_finite() || !(0.0..=1.0).contains(&observation.confidence)
        {
            return Err(PoseSolveError("object observations contain invalid coordinates or confidence".into()));
        }
    }
    if observations.iter().filter(|observation| observation.confidence > 0.0).count() < MIN_CORRESPONDENCES {
        return Err(PoseSolveError("not enough confident object pins to solve the pose".into()));
    }
    Ok(())
}

fn robust_cost(residual: f64, threshold: f64) -> f64 {
    if residual <= threshold {
        0.5 * residual * residual
    } else {
        threshold * (residual - 0.5 * threshold)
    }
}

fn total_cost(
    intrinsics: CameraIntrinsics,
    observations: &[ObjectObservation],
    pose: ObjectPose,
    threshold: f64,
) -> f64 {
    let mut cost = 0.0;
    for observation in observations {
        if observation.confidence <= 0.0 {
            continue;
        }
        let Some(projected) = project_point(intrinsics, pose, observation.object_point) else {
            return f64::INFINITY;
        };
        let residual = (projected[0] - observation.image_point[0])
            .hypot(projected[1] - observation.image_point[1]);
        cost += observation.confidence * robust_cost(residual, threshold);
    }
    cost
}

fn shifted_pose(pose: ObjectPose, parameter: usize, delta: f64) -> ObjectPose {
    let mut result = pose;
    if parameter < 3 {
        result.rotation[parameter] += delta;
    } else {
        result.translation[parameter - 3] += delta;
    }
    result
}

/// Estimate an object's 3D pose from known model pins and their tracked 2D image positions.
///
/// The solver uses a robust Huber loss and damped Gauss-Newton updates. The initial pose should
/// be placed approximately by the user; subsequent frames can use the previous frame's result.
pub fn solve_pose(
    intrinsics: CameraIntrinsics,
    observations: &[ObjectObservation],
    initial: ObjectPose,
    options: PoseSolveOptions,
) -> Result<ObjectPoseResult, PoseSolveError> {
    validate(intrinsics, observations, initial, options)?;
    let mut pose = initial;
    let mut damping = options.initial_damping;
    let mut iterations = 0usize;

    for iteration in 0..options.max_iterations {
        let mut normal = [0.0f64; 36];
        let mut gradient = [0.0f64; 6];
        let mut used = 0usize;

        for observation in observations {
            if observation.confidence <= 0.0 {
                continue;
            }
            let Some(projected) = project_point(intrinsics, pose, observation.object_point) else {
                continue;
            };
            let residual = [
                projected[0] - observation.image_point[0],
                projected[1] - observation.image_point[1],
            ];
            let magnitude = residual[0].hypot(residual[1]);
            let huber_weight = if magnitude <= options.huber_threshold_px {
                1.0
            } else {
                options.huber_threshold_px / magnitude.max(1e-12)
            };
            let weight = observation.confidence * huber_weight;
            let mut jacobian = [[0.0f64; 6]; 2];

            for parameter in 0..6 {
                let epsilon = if parameter < 3 { 1e-6 } else { 1e-4 };
                let shifted = shifted_pose(pose, parameter, epsilon);
                let Some(next) = project_point(intrinsics, shifted, observation.object_point) else {
                    continue;
                };
                jacobian[0][parameter] = (next[0] - projected[0]) / epsilon;
                jacobian[1][parameter] = (next[1] - projected[1]) / epsilon;
            }

            for row in 0..6 {
                gradient[row] += weight
                    * (jacobian[0][row] * residual[0] + jacobian[1][row] * residual[1]);
                for column in 0..6 {
                    normal[row * 6 + column] += weight
                        * (jacobian[0][row] * jacobian[0][column]
                            + jacobian[1][row] * jacobian[1][column]);
                }
            }
            used += 1;
        }

        if used < MIN_CORRESPONDENCES {
            return Err(PoseSolveError("too many object pins are behind the camera".into()));
        }
        for axis in 0..6 {
            normal[axis * 6 + axis] += damping * normal[axis * 6 + axis].abs().max(1.0);
            gradient[axis] = -gradient[axis];
        }
        if !cholesky_solve(&mut normal, 6, &mut gradient) {
            return Err(PoseSolveError("object pose normal equations are singular".into()));
        }

        let delta_norm = gradient.iter().map(|value| value * value).sum::<f64>().sqrt();
        let candidate = {
            let mut next = pose;
            for (parameter, delta) in gradient.iter().enumerate() {
                next = shifted_pose(next, parameter, *delta);
            }
            next
        };
        let current_cost = total_cost(intrinsics, observations, pose, options.huber_threshold_px);
        let candidate_cost = total_cost(intrinsics, observations, candidate, options.huber_threshold_px);
        iterations = iteration + 1;
        if candidate_cost.is_finite() && candidate_cost < current_cost {
            pose = candidate;
            damping = (damping * 0.3).max(1e-12);
            if delta_norm <= options.convergence_epsilon {
                break;
            }
        } else {
            damping = (damping * 10.0).min(1e12);
            if damping >= 1e12 {
                break;
            }
        }
    }

    let mut squared_error = 0.0;
    let mut inliers = 0usize;
    let mut count = 0usize;
    for observation in observations {
        if observation.confidence <= 0.0 {
            continue;
        }
        let projected = project_point(intrinsics, pose, observation.object_point)
            .ok_or_else(|| PoseSolveError("solved pose places a tracked pin behind the camera".into()))?;
        let residual = (projected[0] - observation.image_point[0])
            .hypot(projected[1] - observation.image_point[1]);
        squared_error += observation.confidence * residual * residual;
        if residual <= options.huber_threshold_px * 2.0 {
            inliers += 1;
        }
        count += 1;
    }
    if count < MIN_CORRESPONDENCES || inliers < MIN_CORRESPONDENCES {
        return Err(PoseSolveError("object pose solve did not retain enough inlier pins".into()));
    }

    Ok(ObjectPoseResult {
        pose,
        reprojection_rms: (squared_error / count as f64).sqrt(),
        inliers,
        observations: count,
        iterations,
    })
}

/// Track a rigid object across frames, warm-starting each pose from the previous solved frame.
pub fn solve_pose_sequence(
    intrinsics: CameraIntrinsics,
    frames: &[Vec<ObjectObservation>],
    initial: ObjectPose,
    options: PoseSolveOptions,
) -> Result<Vec<ObjectPoseResult>, PoseSolveError> {
    if frames.is_empty() || frames.len() > 100_000 {
        return Err(PoseSolveError("object tracking frame count is outside supported limits".into()));
    }
    let mut pose = initial;
    let mut results = Vec::with_capacity(frames.len());
    for (index, observations) in frames.iter().enumerate() {
        let result = solve_pose(intrinsics, observations, pose, options)
            .map_err(|error| PoseSolveError(format!("object tracking failed at frame {index}: {error}")))?;
        pose = result.pose;
        results.push(result);
    }
    Ok(results)
}

#[cfg(test)]
mod tests {
    use super::*;
    use effectcraft_raster::Image;

    fn model_points() -> Vec<[f64; 3]> {
        vec![
            [-40.0, -30.0, -20.0], [40.0, -30.0, -20.0],
            [-40.0, 30.0, -20.0], [40.0, 30.0, -20.0],
            [-40.0, -30.0, 20.0], [40.0, -30.0, 20.0],
            [-40.0, 30.0, 20.0], [40.0, 30.0, 20.0],
            [0.0, 0.0, 35.0], [0.0, 0.0, -35.0],
        ]
    }


    // Use a repeatable, textured surface with spatial detail at two scales. The
    // previous low-frequency sinusoid had broad nearly-flat patches at several pin
    // locations, so a correct KLT tracker rejected them as untrackable. This fixture
    // models a textured object surface and keeps the test focused on tracking motion.
    fn texture(x: f64, y: f64) -> f32 {
        fn hash(ix: i64, iy: i64) -> f64 {
            let mut value = (ix.wrapping_mul(73856093) ^ iy.wrapping_mul(19349663)) as u64;
            value ^= value >> 13;
            value = value.wrapping_mul(0x5bd1e995);
            value ^= value >> 15;
            (value % 1000) as f64 / 1000.0
        }
        fn noise(x: f64, y: f64, cell: f64) -> f64 {
            let (fx, fy) = (x / cell, y / cell);
            let (ix, iy) = (fx.floor(), fy.floor());
            let (tx, ty) = (fx - ix, fy - iy);
            let (sx, sy) = (tx * tx * (3.0 - 2.0 * tx), ty * ty * (3.0 - 2.0 * ty));
            let (ix, iy) = (ix as i64, iy as i64);
            let top = hash(ix, iy) + (hash(ix + 1, iy) - hash(ix, iy)) * sx;
            let bottom = hash(ix, iy + 1) + (hash(ix + 1, iy + 1) - hash(ix, iy + 1)) * sx;
            top + (bottom - top) * sy
        }
        (0.2 + 0.4 * noise(x + 1000.0, y + 1000.0, 9.0)
            + 0.3 * noise(x + 1000.0, y + 1000.0, 4.0)) as f32
    }

    fn translated_frame(dx: f64, dy: f64) -> Image {
        let mut image = Image::new(240, 180);
        for y in 0..180 {
            for x in 0..240 {
                let value = texture(x as f64 + 0.5 - dx, y as f64 + 0.5 - dy);
                image.set(x, y, [value, value, value, 1.0]);
            }
        }
        image
    }

    #[test]
    fn tracks_model_pins_across_video_frames() -> Result<(), String> {
        let first = translated_frame(0.0, 0.0);
        let second = translated_frame(5.0, 4.0);
        // Pixel-centre coordinates match the KLT tracker convention.
        let positions = [[60.5, 50.5], [100.5, 50.5], [60.5, 90.5], [100.5, 90.5],
            [80.5, 70.5], [120.5, 70.5], [80.5, 110.5], [120.5, 110.5]];
        let pins = positions.iter().enumerate().map(|(index, position)| ModelPin {
            object_point: [index as f64 * 10.0, (index % 3) as f64 * 12.0, (index % 2) as f64 * 8.0],
            image_point: *position,
        }).collect();
        let mut tracker = ObjectPinTracker::new(&Frame::new(&first), pins)?;
        let observations = tracker.step(&Frame::new(&second))?;
        assert_eq!(observations.len(), positions.len());
        assert_eq!(tracker.active_pin_count(), positions.len());
        for (observation, initial) in observations.iter().zip(positions) {
            assert!((observation.image_point[0] - (initial[0] + 5.0)).abs() < 1.5);
            assert!((observation.image_point[1] - (initial[1] + 4.0)).abs() < 1.5);
        }
        Ok(())
    }

    #[test]
    fn recovers_known_pose_from_model_pin_correspondences() -> Result<(), String> {
        let intrinsics = CameraIntrinsics {
            focal_x: 900.0, focal_y: 910.0, principal_x: 640.0, principal_y: 360.0,
        };
        let target = ObjectPose {
            rotation: [0.12, -0.08, 0.04],
            translation: [15.0, -12.0, 520.0],
        };
        let observations: Vec<_> = model_points().into_iter().map(|point| ObjectObservation {
            object_point: point,
            image_point: project_point(intrinsics, target, point).unwrap_or([f64::NAN; 2]),
            confidence: 1.0,
        }).collect();
        let initial = ObjectPose {
            rotation: [0.10, -0.06, 0.02],
            translation: [20.0, -18.0, 540.0],
        };
        let result = solve_pose(intrinsics, &observations, initial, PoseSolveOptions::default())
            .map_err(|error| error.to_string())?;
        assert!(result.reprojection_rms < 0.05, "RMS {}", result.reprojection_rms);
        assert!((result.pose.translation[0] - target.translation[0]).abs() < 0.5);
        assert!((result.pose.translation[1] - target.translation[1]).abs() < 0.5);
        assert!((result.pose.translation[2] - target.translation[2]).abs() < 0.5);
        Ok(())
    }

    #[test]
    fn rejects_invalid_intrinsics_and_behind_camera_pose() {
        let intrinsics = CameraIntrinsics {
            focal_x: 0.0, focal_y: 900.0, principal_x: 640.0, principal_y: 360.0,
        };
        let observations: Vec<_> = model_points().into_iter().map(|point| ObjectObservation {
            object_point: point, image_point: [640.0, 360.0], confidence: 1.0,
        }).collect();
        assert!(solve_pose(intrinsics, &observations, ObjectPose::default(), PoseSolveOptions::default()).is_err());
        assert!(project_point(
            CameraIntrinsics { focal_x: 900.0, focal_y: 900.0, principal_x: 0.0, principal_y: 0.0 },
            ObjectPose { rotation: [0.0; 3], translation: [0.0, 0.0, -100.0] },
            [0.0, 0.0, 0.0],
        ).is_none());
    }
}
