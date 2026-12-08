//! Dual-mask mesh flow for a LoopFlow-style image transition.
//!
//! Two closed mask paths are matched by normalized perimeter distance. Their displacement
//! constraints are extended through a regular grid with harmonic (Laplace) relaxation, yielding
//! a smooth inverse texture map that can be sampled by the renderer at any progress value.

use crate::subspace::Mesh;
use effectcraft_raster::Image;
use rayon::prelude::*;

const MAX_GRID_SIDE: usize = 256;
const MAX_MASK_POINTS: usize = 4096;
const MAX_RESAMPLED_POINTS: usize = 512;
const RELAXATION_STEPS: usize = 300;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum LoopDirection { Forward, Reverse, PingPong }

#[derive(Clone, Debug, PartialEq)]
pub struct LoopFlowMesh {
    pub cols: usize,
    pub rows: usize,
    pub size: [f64; 2],
    /// Output-grid displacement from the end-mask position toward its matched start-mask point.
    /// Row-major, (rows + 1) × (cols + 1).
    displacement: Vec<[f64; 2]>,
}

fn finite_point(point: [f64; 2]) -> bool {
    point[0].is_finite() && point[1].is_finite()
}

fn resample_closed_path(path: &[[f64; 2]], count: usize) -> Option<Vec<[f64; 2]>> {
    if path.len() < 3 || path.len() > MAX_MASK_POINTS || count < 3 || count > MAX_RESAMPLED_POINTS
        || path.iter().any(|point| !finite_point(*point))
    {
        return None;
    }
    let mut segments = Vec::with_capacity(path.len());
    let mut total = 0.0;
    for index in 0..path.len() {
        let a = path[index];
        let b = path[(index + 1) % path.len()];
        let length = (b[0] - a[0]).hypot(b[1] - a[1]);
        if !length.is_finite() { return None; }
        segments.push(length);
        total += length;
    }
    if total <= 1e-6 { return None; }
    let mut result = Vec::with_capacity(count);
    let mut segment = 0usize;
    let mut accumulated = 0.0;
    for sample in 0..count {
        let target = total * sample as f64 / count as f64;
        while segment + 1 < segments.len() && accumulated + segments[segment] < target {
            accumulated += segments[segment];
            segment += 1;
        }
        let length = segments[segment];
        let t = if length > 1e-9 { (target - accumulated) / length } else { 0.0 };
        let a = path[segment];
        let b = path[(segment + 1) % path.len()];
        result.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]);
    }
    Some(result)
}

impl LoopFlowMesh {
    /// Build a flow field from a start mask and an end mask.
    ///
    /// The end path defines output-space constraints; each point is mapped back to its matched
    /// start-path point. The outer frame is pinned to zero displacement to avoid edge drift.
    pub fn build(
        start_mask: &[[f64; 2]],
        end_mask: &[[f64; 2]],
        size: [f64; 2],
        cols: usize,
        rows: usize,
        matched_points: usize,
    ) -> Result<Self, String> {
        if !size.iter().all(|value| value.is_finite() && *value > 0.0)
            || cols < 4 || rows < 4 || cols > MAX_GRID_SIDE || rows > MAX_GRID_SIDE
        {
            return Err("LoopFlow 网格尺寸或画面尺寸无效".to_owned());
        }
        let start = resample_closed_path(start_mask, matched_points)
            .ok_or_else(|| "LoopFlow 起始遮罩路径无效".to_owned())?;
        let end = resample_closed_path(end_mask, matched_points)
            .ok_or_else(|| "LoopFlow 结束遮罩路径无效".to_owned())?;
        if start.iter().chain(end.iter()).any(|point| {
            point[0] < 0.0 || point[1] < 0.0 || point[0] > size[0] || point[1] > size[1]
        }) {
            return Err("LoopFlow 遮罩路径必须位于合成画面范围内".to_owned());
        }

        let stride = cols + 1;
        let vertex_count = (rows + 1) * stride;
        let mut displacement = vec![[0.0; 2]; vertex_count];
        let mut fixed = vec![false; vertex_count];
        let mut sums = vec![[0.0; 2]; vertex_count];
        let mut counts = vec![0u32; vertex_count];

        for x in 0..=cols {
            fixed[x] = true;
            fixed[rows * stride + x] = true;
        }
        for y in 0..=rows {
            fixed[y * stride] = true;
            fixed[y * stride + cols] = true;
        }

        for (source, destination) in start.iter().zip(end.iter()) {
            let gx = (destination[0] / size[0] * cols as f64).round()
                .clamp(1.0, cols.saturating_sub(1).max(1) as f64) as usize;
            let gy = (destination[1] / size[1] * rows as f64).round()
                .clamp(1.0, rows.saturating_sub(1).max(1) as f64) as usize;
            let index = gy * stride + gx;
            sums[index][0] += destination[0] - source[0];
            sums[index][1] += destination[1] - source[1];
            counts[index] += 1;
            fixed[index] = true;
        }
        for index in 0..vertex_count {
            if counts[index] > 0 {
                displacement[index] = [
                    sums[index][0] / counts[index] as f64,
                    sums[index][1] / counts[index] as f64,
                ];
            }
        }

        let mut next = displacement.clone();
        for _ in 0..RELAXATION_STEPS {
            let mut max_change = 0.0f64;
            for y in 1..rows {
                for x in 1..cols {
                    let index = y * stride + x;
                    if fixed[index] { continue; }
                    let neighbours = [
                        displacement[index - 1],
                        displacement[index + 1],
                        displacement[index - stride],
                        displacement[index + stride],
                    ];
                    let value = [
                        neighbours.iter().map(|point| point[0]).sum::<f64>() * 0.25,
                        neighbours.iter().map(|point| point[1]).sum::<f64>() * 0.25,
                    ];
                    max_change = max_change.max((value[0] - displacement[index][0]).abs());
                    max_change = max_change.max((value[1] - displacement[index][1]).abs());
                    next[index] = value;
                }
            }
            std::mem::swap(&mut displacement, &mut next);
            if max_change < 1e-5 { break; }
        }

        Ok(Self { cols, rows, size, displacement })
    }

    /// Convert normalized time into forward, reverse or ping-pong progress.
    pub fn progress_at(time_seconds: f64, duration_seconds: f64, direction: LoopDirection) -> f64 {
        if !time_seconds.is_finite() || !duration_seconds.is_finite() || duration_seconds <= 0.0 {
            return 0.0;
        }
        let phase = time_seconds.rem_euclid(duration_seconds) / duration_seconds;
        match direction {
            LoopDirection::Forward => phase,
            LoopDirection::Reverse => 1.0 - phase,
            LoopDirection::PingPong => if phase <= 0.5 { phase * 2.0 } else { (1.0 - phase) * 2.0 },
        }
    }

    /// Create an inverse source mesh for normalized transition progress in 0..=1.
    pub fn mesh_at(&self, progress: f64) -> Mesh {
        let progress = if progress.is_finite() { progress.clamp(0.0, 1.0) } else { 0.0 };
        let mut mesh = Mesh::identity(self.cols, self.rows, self.size);
        for (index, vertex) in mesh.verts.iter_mut().enumerate() {
            vertex[0] -= self.displacement[index][0] * progress;
            vertex[1] -= self.displacement[index][1] * progress;
        }
        mesh
    }

    /// Source-image coordinate sampled for an output-image point at the given progress.
    pub fn source_at(&self, output_point: [f64; 2], progress: f64) -> [f64; 2] {
        self.mesh_at(progress).sample(output_point)
    }

    /// Render the inverse mesh against a source image using bilinear texture sampling.
    /// The mesh dimensions are in source-image pixels and must match the supplied image.
    pub fn render(&self, source: &Image, progress: f64) -> Result<Image, String> {
        if (self.size[0] - source.width as f64).abs() > 1e-6
            || (self.size[1] - source.height as f64).abs() > 1e-6
        {
            return Err("LoopFlow 网格尺寸必须与素材尺寸一致".to_owned());
        }
        let mesh = self.mesh_at(progress);
        let mut output = Image::new(source.width, source.height);
        output.rows_mut().for_each(|(y, row)| {
            for (x, pixel) in row.iter_mut().enumerate() {
                let source_point = mesh.sample([x as f64 + 0.5, y as f64 + 0.5]);
                *pixel = source.sample_bilinear(source_point[0], source_point[1]);
            }
        });
        Ok(output)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn square(offset_x: f64, offset_y: f64) -> Vec<[f64; 2]> {
        vec![
            [offset_x, offset_y],
            [offset_x + 40.0, offset_y],
            [offset_x + 40.0, offset_y + 40.0],
            [offset_x, offset_y + 40.0],
        ]
    }

    #[test]
    fn identical_masks_produce_identity_mapping() -> Result<(), String> {
        let mask = square(40.0, 40.0);
        let flow = LoopFlowMesh::build(&mask, &mask, [160.0, 120.0], 32, 24, 32)?;
        let mapped = flow.source_at([60.0, 60.0], 1.0);
        assert!((mapped[0] - 60.0).abs() < 0.1);
        assert!((mapped[1] - 60.0).abs() < 0.1);
        Ok(())
    }

    #[test]
    fn end_mask_points_map_back_toward_the_start_mask() -> Result<(), String> {
        let start = square(30.0, 30.0);
        let end = square(70.0, 30.0);
        let flow = LoopFlowMesh::build(&start, &end, [180.0, 120.0], 36, 24, 64)?;
        let source = flow.source_at([90.0, 50.0], 1.0);
        assert!((source[0] - 50.0).abs() < 8.0, "source x {}", source[0]);
        assert!((source[1] - 50.0).abs() < 8.0, "source y {}", source[1]);
        Ok(())
    }

    #[test]
    fn zero_progress_render_preserves_the_source_pixels() -> Result<(), String> {
        // The fixture must fit inside its 16×12 source frame. The shared 40×40
        // square helper is intentionally used only by the larger-frame mesh tests.
        let mask = vec![[4.0, 3.0], [12.0, 3.0], [12.0, 9.0], [4.0, 9.0]];
        let flow = LoopFlowMesh::build(&mask, &mask, [16.0, 12.0], 8, 6, 32)?;
        let mut source = Image::new(16, 12);
        for y in 0..12 {
            for x in 0..16 {
                source.set(x, y, [x as f32 / 16.0, y as f32 / 12.0, 0.25, 1.0]);
            }
        }
        let output = flow.render(&source, 0.0)?;
        for y in 0..12 {
            for x in 0..16 {
                assert_eq!(output.get(x as i64, y as i64), source.get(x as i64, y as i64));
            }
        }
        Ok(())
    }

    #[test]
    fn ping_pong_progress_reverses_at_half_duration() {
        assert!((LoopFlowMesh::progress_at(0.25, 1.0, LoopDirection::PingPong) - 0.5).abs() < 1e-9);
        assert!((LoopFlowMesh::progress_at(0.75, 1.0, LoopDirection::PingPong) - 0.5).abs() < 1e-9);
    }
}
