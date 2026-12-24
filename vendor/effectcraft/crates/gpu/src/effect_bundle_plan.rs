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
    /// Logical output names which later passes may sample; extra shader outputs are transient.
    pub output_target_names: Vec<String>,
    /// Actual number of color attachments written by the translated fragment shader.
    pub output_attachment_count: usize,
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
            let output_target_names = pass.target.as_deref().map(|target| {
                target.split(',').map(str::trim).map(str::to_owned).collect::<Vec<_>>()
            }).unwrap_or_default();
            let required_named_outputs = output_target_names.len().max(1);
            if pass.output_count < required_named_outputs {
                return Err(format!(
                    "effect group {} pass {} declares {} persistent targets but its shader only writes {} fragment outputs",
                    group.id, pass.id, required_named_outputs, pass.output_count
                ));
            }
            if pass.output_count == 0 || pass.output_count > effectcraft_effects::effect_bundle::MAX_EFFECT_COLOR_OUTPUTS {
                return Err(format!(
                    "effect group {} pass {} has unsupported fragment output count {}",
                    group.id, pass.id, pass.output_count
                ));
            }
            scheduled.push(ScheduledPass {
                group_id: group.id.clone(),
                pass_id: pass.id.clone(),
                output_target: pass.target.clone(),
                output_target_names,
                output_attachment_count: pass.output_count,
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

/// Find the most recent earlier pass and output location that wrote the requested target.
/// The index is bounded to passes before the current pass so a shader cannot read its own or a
/// future output. The returned tuple is (pass index, color-attachment index).
pub fn latest_prior_target_writer(
    plan: &GroupExecutionPlan,
    target: &str,
    before_index: usize,
) -> Option<(usize, usize)> {
    let earlier = plan.passes.get(..before_index)?;
    let pass_index = earlier.iter().rposition(|candidate|
        candidate.output_target_names.iter().any(|name| name == target)
    )?;
    let attachment_index = earlier[pass_index].output_target_names.iter().position(|name| name == target)?;
    Some((pass_index, attachment_index))
}

fn validate_pass(group: &CompiledEffectGroup, pass: &CompiledEffectPass, index: usize) -> Result<(), String> {
    if pass.id.trim().is_empty() {
        return Err(format!("effect group {} pass {} has an empty id", group.id, index));
    }
    if !pass.scale.is_finite() || !(1.0 / 256.0..=1.0).contains(&pass.scale) {
        return Err(format!("effect group {} pass {} has invalid scale {}", group.id, pass.id, pass.scale));
    }
    if let Some(target) = &pass.target {
        let mut names = std::collections::HashSet::new();
        for name in target.split(',').map(str::trim) {
            let mut chars = name.chars();
            let valid_start = chars.next().is_some_and(|ch| ch.is_ascii_alphanumeric() || ch == '_');
            if !valid_start || !chars.all(|ch| ch.is_ascii_alphanumeric() || ch == '_' || ch == '.' || ch == '-') {
                return Err(format!("effect group {} pass {} has an invalid output target {}", group.id, pass.id, name));
            }
            if !names.insert(name) {
                return Err(format!("effect group {} pass {} repeats output target {}", group.id, pass.id, name));
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::effect_bundle_shader::CompiledEffectPass;

    fn pass(id: &str, target: Option<&str>, scale: f32) -> CompiledEffectPass {
        CompiledEffectPass {
            id: id.into(),
            target: target.map(str::to_owned),
            output_count: target.map(|value| value.split(',').count()).unwrap_or(1),
            scale,
            wgsl: String::new(),
        }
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
        assert_eq!(latest_prior_target_writer(&plan[0], "buffer0", 1), Some((0, 0)));
        assert_eq!(latest_prior_target_writer(&plan[0], "buffer0", 2), Some((1, 0)));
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
    fn plans_multiple_fragment_outputs_and_resolves_each_attachment() {
        let groups = vec![CompiledEffectGroup {
            id: "mrt".into(),
            passes: vec![
                pass("producer", Some("color,metadata"), 1.0),
                pass("consumer", Some("color,metadata"), 0.5),
                pass("finish", None, 1.0),
            ],
        }];
        let plan = plan_effect_passes(&groups, 640, 480).expect("valid MRT and repeated target schedule");
        assert_eq!(plan[0].passes[0].output_target_names, vec!["color", "metadata"]);
        assert_eq!(latest_prior_target_writer(&plan[0], "color", 2), Some((1, 0)));
        assert_eq!(latest_prior_target_writer(&plan[0], "metadata", 2), Some((1, 1)));
        assert_eq!(plan[0].passes[1].output_size, PassTargetSize { width: 320, height: 240 });
    }

    #[test]
    fn rejects_more_persistent_targets_than_shader_outputs() {
        let mut producer = pass("producer", Some("first,second"), 1.0);
        producer.output_count = 1;
        let groups = vec![CompiledEffectGroup {
            id: "mismatch".into(),
            passes: vec![producer, pass("finish", None, 1.0)],
        }];
        let error = plan_effect_passes(&groups, 640, 480)
            .expect_err("every persistent logical target needs a real fragment output");
        assert!(error.contains("declares 2 persistent targets"));
        assert!(error.contains("only writes 1 fragment outputs"));
    }

    #[test]
    fn keeps_unmapped_shader_outputs_as_transient_attachments() {
        let mut producer = pass("producer", Some("buffer0"), 1.0);
        producer.output_count = 2;
        let mut finish = pass("finish", None, 1.0);
        finish.output_count = 4;
        let groups = vec![CompiledEffectGroup {
            id: "implicit_outputs".into(),
            passes: vec![producer, finish],
        }];
        let plan = plan_effect_passes(&groups, 1280, 720)
            .expect("extra shader outputs must be retained as transient attachments");
        assert_eq!(plan[0].passes[0].output_target_names, vec!["buffer0"]);
        assert_eq!(plan[0].passes[0].output_attachment_count, 2);
        assert_eq!(plan[0].passes[1].output_target_names, Vec::<String>::new());
        assert_eq!(plan[0].passes[1].output_attachment_count, 4);
        assert_eq!(latest_prior_target_writer(&plan[0], "buffer0", 1), Some((0, 0)));
    }

    #[test]
    fn rejects_duplicate_names_inside_one_mrt_pass() {
        let groups = vec![CompiledEffectGroup {
            id: "bad".into(),
            passes: vec![pass("a", Some("tmp,tmp"), 1.0), pass("out", None, 1.0)],
        }];
        assert!(plan_effect_passes(&groups, 100, 100).unwrap_err().contains("repeats output target tmp"));
    }

    #[test]
    fn rejects_invalid_dimensions_and_scale() {
        let groups = vec![CompiledEffectGroup { id: "bad".into(), passes: vec![pass("out", None, f32::NAN)] }];
        assert!(plan_effect_passes(&groups, 100, 100).unwrap_err().contains("invalid scale"));
        assert!(plan_effect_passes(&groups, 0, 100).unwrap_err().contains("dimensions"));
    }
}
