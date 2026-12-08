//! Dense deformable surface-lock mesh for a Lockdown-style planar surface workflow.
//!
//! Sparse tracked feature correspondences are extended over a user mask with harmonic relaxation.
//! The returned inverse mesh maps stabilized output pixels back to the source frame, allowing the
//! renderer to paint or composite on the stabilized surface and map it back to the original video.

use crate::mask::inside_polygon;
use crate::subspace::Mesh;
use effectcraft_raster::Image;
use rayon::prelude::*;

const MAX_GRID_SIDE: usize = 256;
const MAX_MASK_POINTS: usize = 4096;
const MAX_CORRESPONDENCES: usize = 20_000;
const RELAXATION_STEPS: usize = 300;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct SurfaceCorrespondence {
    /// Point on the reference/stabilized surface.
    pub reference: [f64; 2],
    /// The same point tracked in the current source frame.
    pub tracked: [f64; 2],
    pub confidence: f64,
}

#[derive(Clone, Debug, PartialEq)]
pub struct SurfaceLockMesh {
    pub cols: usize,
    pub rows: usize,
    pub size: [f64; 2],
    displacement: Vec<[f64; 2]>,
}

fn finite(point: [f64; 2]) -> bool {
    point[0].is_finite() && point[1].is_finite()
}

impl SurfaceLockMesh {
    /// Fit a dense inverse mesh from a planar mask and sparse point tracks.
    pub fn build(
        mask: &[[f64; 2]],
        correspondences: &[SurfaceCorrespondence],
        size: [f64; 2],
        cols: usize,
        rows: usize,
    ) -> Result<Self, String> {
        if mask.len() < 3 || mask.len() > MAX_MASK_POINTS || mask.iter().any(|point| !finite(*point)) {
            return Err("Lockdown 平面遮罩无效".to_owned());
        }
        if correspondences.len() < 4 || correspondences.len() > MAX_CORRESPONDENCES
            || correspondences.iter().any(|point| {
                !finite(point.reference) || !finite(point.tracked)
                    || !point.confidence.is_finite() || !(0.0..=1.0).contains(&point.confidence)
            })
        {
            return Err("Lockdown 跟踪点数量或数据无效".to_owned());
        }
        if !size.iter().all(|value| value.is_finite() && *value > 0.0)
            || cols < 4 || rows < 4 || cols > MAX_GRID_SIDE || rows > MAX_GRID_SIDE
        {
            return Err("Lockdown 网格尺寸无效".to_owned());
        }
        if correspondences.iter().filter(|point| point.confidence > 0.0).count() < 4 {
            return Err("Lockdown 没有足够的有效跟踪点".to_owned());
        }

        let stride = cols + 1;
        let count = (rows + 1) * stride;
        let mut displacement = vec![[0.0; 2]; count];
        let mut next = displacement.clone();
        let mut fixed = vec![false; count];
        let mut sums = vec![[0.0; 2]; count];
        let mut weights = vec![0.0f64; count];

        for y in 0..=rows {
            for x in 0..=cols {
                let index = y * stride + x;
                let point = [x as f64 * size[0] / cols as f64, y as f64 * size[1] / rows as f64];
                fixed[index] = !inside_polygon(mask, point);
            }
        }

        for correspondence in correspondences {
            if correspondence.confidence <= 0.0 || !inside_polygon(mask, correspondence.reference) {
                continue;
            }
            let gx = (correspondence.reference[0] / size[0] * cols as f64).round()
                .clamp(1.0, cols.saturating_sub(1) as f64) as usize;
            let gy = (correspondence.reference[1] / size[1] * rows as f64).round()
                .clamp(1.0, rows.saturating_sub(1) as f64) as usize;
            let index = gy * stride + gx;
            let weight = correspondence.confidence.max(1e-4);
            sums[index][0] += (correspondence.tracked[0] - correspondence.reference[0]) * weight;
            sums[index][1] += (correspondence.tracked[1] - correspondence.reference[1]) * weight;
            weights[index] += weight;
            fixed[index] = true;
        }

        if weights.iter().filter(|weight| **weight > 0.0).count() < 4 {
            return Err("Lockdown 跟踪点未落在有效遮罩内部".to_owned());
        }
        for index in 0..count {
            if weights[index] > 0.0 {
                displacement[index] = [sums[index][0] / weights[index], sums[index][1] / weights[index]];
            }
        }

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

    /// Build the inverse source mesh for a blend from the reference surface to the tracked frame.
    pub fn mesh_at(&self, amount: f64) -> Mesh {
        let amount = if amount.is_finite() { amount.clamp(0.0, 1.0) } else { 0.0 };
        let mut mesh = Mesh::identity(self.cols, self.rows, self.size);
        for (index, vertex) in mesh.verts.iter_mut().enumerate() {
            vertex[0] += self.displacement[index][0] * amount;
            vertex[1] += self.displacement[index][1] * amount;
        }
        mesh
    }

    pub fn source_at(&self, output_point: [f64; 2], amount: f64) -> [f64; 2] {
        self.mesh_at(amount).sample(output_point)
    }

    /// Render a stabilized surface frame with bilinear sampling.
    pub fn render(&self, source: &Image, amount: f64) -> Result<Image, String> {
        if (self.size[0] - source.width as f64).abs() > 1e-6
            || (self.size[1] - source.height as f64).abs() > 1e-6
        {
            return Err("Lockdown 网格尺寸必须与素材尺寸一致".to_owned());
        }
        let mesh = self.mesh_at(amount);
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

    fn mask() -> Vec<[f64; 2]> {
        vec![[20.0, 20.0], [100.0, 20.0], [100.0, 100.0], [20.0, 100.0]]
    }

    fn correspondences(dx: f64, dy: f64) -> Vec<SurfaceCorrespondence> {
        [[35.0, 35.0], [85.0, 35.0], [35.0, 85.0], [85.0, 85.0], [60.0, 60.0]]
            .into_iter()
            .map(|reference| SurfaceCorrespondence {
                reference,
                tracked: [reference[0] + dx, reference[1] + dy],
                confidence: 1.0,
            })
            .collect()
    }

    #[test]
    fn identity_tracks_produce_identity_mesh() -> Result<(), String> {
        let mesh = SurfaceLockMesh::build(&mask(), &correspondences(0.0, 0.0), [128.0, 128.0], 32, 32)?;
        let point = mesh.source_at([60.0, 60.0], 1.0);
        assert!((point[0] - 60.0).abs() < 0.1);
        assert!((point[1] - 60.0).abs() < 0.1);
        Ok(())
    }

    #[test]
    fn tracked_surface_is_mapped_back_to_reference() -> Result<(), String> {
        let mesh = SurfaceLockMesh::build(&mask(), &correspondences(10.0, 5.0), [128.0, 128.0], 32, 32)?;
        let source = mesh.source_at([60.0, 60.0], 1.0);
        assert!((source[0] - 70.0).abs() < 2.0);
        assert!((source[1] - 65.0).abs() < 2.0);
        Ok(())
    }
}
