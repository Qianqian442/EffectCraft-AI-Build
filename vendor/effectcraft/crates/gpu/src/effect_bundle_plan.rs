//! Validated execution scheduling for compiled API-v2 effect passes.
//!
//! This module does not submit GPU work. It turns compiled pass metadata into a deterministic
//! target-allocation schedule so the render host can allocate intermediate textures before
//! encoding commands. Texture *input* bindings remain explicit and are not inferred from names.
use crate::effect_bundle_shader::{CompiledEffectGroup, CompiledEffectPass};

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PassTargetSize {
    pub width: u32,
    pub height: u32,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ScheduledPass {
    pub group_id: String,
    pub pass_id: String,
    pub output_target: Option<String>,
    pub output_size: PassTargetSize,
    pub is_final_output: bool,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GroupExecutionPlan {
    pub group_id: String,
    pub passes: Vec<ScheduledPass>,
}

/// Build a deterministic target schedule for a compiled effect.
///
/// Each target write receives its own physical texture version. Logical target names may
/// be written again by later passes; buffer inputs resolve to the most recent earlier version.
/// A pass without a target writes the group's final output and must be the final pass.
/// The caller owns texture creation, explicit input bind groups, command encoding and
/// inter-group handoff; this planner intentionally does not invent texture dependencies.
pub fn plan_effect_passes(
    groups: &[CompiledEffectGroup],
    width: u32,
    height: u32,
) -> Result<Vec<GroupExecutionPlan>, String> {
    if width == 0 || height == 0 {
        return Err("effect frame dimensions must be non-zero".to_owned());
    }
    if groups.is_empty() {
        return Err("effect contains no shader groups".to_owned());
    }

    let mut plans = Vec::with_capacity(groups.len());
    for group in groups {
        if group.passes.is_empty() {
            return Err(format!("effect group {} contains no passes", group.id));
        }
        let mut scheduled = Vec::with_capacity(group.passes.len());
        for (index, pass) in group.passes.iter().enumerate() {
            validate_pass(group, pass, index)?;
            let final_output = pass.target.is_none();
            if pass.target.is_none() && index + 1 != group.passes.len() {
                return Err(format!("effect group {} pass {} has no target but is not final", group.id, pass.id));
            }
            let scaled_width = ((width as f64) * (pass.scale as f64)).ceil().max(1.0);
            let scaled_height = ((height as f64) * (pass.scale as f64)).ceil().max(1.0);
            if scaled_width > u32::MAX as f64 || scaled_height > u32::MAX as f64 {
                return Err(format!("effect group {} pass {} target dimensions overflow", group.id, pass.id));
            }
            scheduled.push(ScheduledPass {
                group_id: group.id.clone(),
                pass_id: pass.id.clone(),
                output_target: pass.target.clone(),
                output_size: PassTargetSize {
                    width: scaled_width as u32,
                    height: scaled_height as u32,
                },
                is_final_output: final_output,
            });
        }
        plans.push(GroupExecutionPlan { group_id: group.id.clone(), passes: scheduled });
    }
    Ok(plans)
}

/// Find the most recent earlier pass that wrote the requested target. The index is bounded
/// to passes before the current pass so a shader cannot read its own or a future output.
pub fn latest_prior_target_writer(plan: &GroupExecutionPlan, target: &str, before_index: usize) -> Option<usize> {
    plan.passes
        .get(..before_index)?
        .iter()
        .rposition(|candidate| candidate.output_target.as_deref() == Some(target))
}

fn validate_pass(group: &CompiledEffectGroup, pass: &CompiledEffectPass, index: usize) -> Result<(), String> {
    if pass.id.trim().is_empty() {
        return Err(format!("effect group {} pass {} has an empty id", group.id, index));
    }
    if !pass.scale.is_finite() || !(1.0 / 256.0..=1.0).contains(&pass.scale) {
        return Err(format!("effect group {} pass {} has invalid scale {}", group.id, pass.id, pass.scale));
    }
    if let Some(target) = &pass.target {
        if target.trim().is_empty() {
            return Err(format!("effect group {} pass {} has an empty target name", group.id, pass.id));
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::effect_bundle_shader::CompiledEffectPass;

    fn pass(id: &str, target: Option<&str>, scale: f32) -> CompiledEffectPass {
        CompiledEffectPass { id: id.into(), target: target.map(str::to_owned), scale, wgsl: String::new() }
    }

    #[test]
    fn plans_ordered_intermediate_targets_and_final_output() {
        let groups = vec![CompiledEffectGroup {
            id: "blur".into(),
            passes: vec![pass("downsample", Some("half"), 0.5), pass("finish", None, 1.0)],
        }];
        let plan = plan_effect_passes(&groups, 1920, 1080).expect("valid pass schedule");
        assert_eq!(plan[0].passes[0].output_size, PassTargetSize { width: 960, height: 540 });
        assert_eq!(plan[0].passes[0].output_target.as_deref(), Some("half"));
        assert!(!plan[0].passes[0].is_final_output);
        assert!(plan[0].passes[1].is_final_output);
    }

    #[test]
    fn resolves_reused_buffer_to_latest_prior_writer() {
        let groups = vec![CompiledEffectGroup {
            id: "reuse".into(),
            passes: vec![
                pass("first_write", Some("buffer0"), 1.0),
                pass("second_write", Some("buffer0"), 0.5),
                pass("finish", None, 1.0),
            ],
        }];
        let plan = plan_effect_passes(&groups, 1920, 1080).expect("sequential buffer writes are valid");
        assert_eq!(latest_prior_target_writer(&plan[0], "buffer0", 0), None);
        assert_eq!(latest_prior_target_writer(&plan[0], "buffer0", 1), Some(0));
        assert_eq!(latest_prior_target_writer(&plan[0], "buffer0", 2), Some(1));
        assert_eq!(latest_prior_target_writer(&plan[0], "missing", 2), None);
        assert_eq!(latest_prior_target_writer(&plan[0], "buffer0", 4), None);
    }

    #[test]
    fn rejects_non_final_pass_without_an_intermediate_target() {
        let groups = vec![CompiledEffectGroup {
            id: "bad".into(),
            passes: vec![pass("first", None, 1.0), pass("last", None, 1.0)],
        }];
        assert!(plan_effect_passes(&groups, 100, 100).unwrap_err().contains("not final"));
    }

    #[test]
    fn rejects_duplicate_intermediate_target_names() {
        let groups = vec![CompiledEffectGroup {
            id: "bad".into(),
            passes: vec![pass("a", Some("tmp"), 1.0), pass("b", Some("tmp"), 0.5), pass("out", None, 1.0)],
        }];
        assert!(plan_effect_passes(&groups, 100, 100).unwrap_err().contains("writes target tmp more than once"));
    }

    #[test]
    fn rejects_invalid_dimensions_and_scale() {
        let groups = vec![CompiledEffectGroup { id: "bad".into(), passes: vec![pass("out", None, f32::NAN)] }];
        assert!(plan_effect_passes(&groups, 100, 100).unwrap_err().contains("invalid scale"));
        assert!(plan_effect_passes(&groups, 0, 100).unwrap_err().contains("dimensions"));
    }
}
