#!/usr/bin/env python3
"""Install one AM Move & Transform workspace with side keyframe controls and Effects action."""
from __future__ import annotations
import os
from pathlib import Path

MARKER = "EFFECTCRAFT_AM_SINGLE_MOTION_WORKSPACE_V1"

WORKSPACE = r'''
// EFFECTCRAFT_AM_NEWTON_MOBILE_EDITOR_V1
fn am_newton_workspace(
    app: &mut EffectcraftApp,
    ui: &mut egui::Ui,
    current_layer: u64,
    open: &mut bool,
) {
    let ctx = ui.ctx().clone();
    let (comp_duration, comp_fps, comp_layer_ids) = app.session.active_comp()
        .map(|comp| (
            comp.duration.seconds().max(0.1),
            comp.frame_rate.as_f64().clamp(1.0, 240.0),
            comp.layers.iter().map(|layer| layer.id.0).collect::<Vec<_>>(),
        ))
        .unwrap_or((3.0, 30.0, vec![current_layer]));
    let mut layer_ids: Vec<u64> = app.session.state.selected_layers.iter()
        .map(|id| id.0)
        .filter(|id| comp_layer_ids.contains(id))
        .collect();
    layer_ids.sort_unstable();
    layer_ids.dedup();
    if layer_ids.is_empty() || !layer_ids.contains(&current_layer) {
        layer_ids = vec![current_layer];
    }

    let key = |name: &'static str| Id::new(("am-newton-draft", current_layer, name));
    let mut gravity_x = ctx.data(|d| d.get_temp::<f64>(key("gravity-x"))).unwrap_or(0.0);
    let mut gravity_y = ctx.data(|d| d.get_temp::<f64>(key("gravity-y"))).unwrap_or(980.0);
    let mut velocity_x = ctx.data(|d| d.get_temp::<f64>(key("velocity-x"))).unwrap_or(0.0);
    let mut velocity_y = ctx.data(|d| d.get_temp::<f64>(key("velocity-y"))).unwrap_or(0.0);
    let mut body_size = ctx.data(|d| d.get_temp::<f64>(key("body-size"))).unwrap_or(48.0);
    let mut body_height = ctx.data(|d| d.get_temp::<f64>(key("body-height"))).unwrap_or(48.0);
    let mut density = ctx.data(|d| d.get_temp::<f64>(key("density"))).unwrap_or(1.0);
    let mut force_x = ctx.data(|d| d.get_temp::<f64>(key("force-x"))).unwrap_or(0.0);
    let mut force_y = ctx.data(|d| d.get_temp::<f64>(key("force-y"))).unwrap_or(0.0);
    let mut torque = ctx.data(|d| d.get_temp::<f64>(key("torque"))).unwrap_or(0.0);
    let mut angular_velocity = ctx.data(|d| d.get_temp::<f64>(key("angular-velocity"))).unwrap_or(0.0);
    let mut sensor = ctx.data(|d| d.get_temp::<bool>(key("sensor"))).unwrap_or(false);
    let mut friction = ctx.data(|d| d.get_temp::<f64>(key("friction"))).unwrap_or(0.5);
    let mut restitution = ctx.data(|d| d.get_temp::<f64>(key("restitution"))).unwrap_or(0.15);
    let mut damping = ctx.data(|d| d.get_temp::<f64>(key("damping"))).unwrap_or(0.05);
    let mut frame_count = ctx.data(|d| d.get_temp::<u32>(key("frame-count")))
        .unwrap_or_else(|| (comp_duration * comp_fps).ceil().clamp(1.0, 100_000.0) as u32)
        .clamp(1, 100_000);
    let mut start_seconds = ctx.data(|d| d.get_temp::<f64>(key("start-seconds")))
        .unwrap_or_else(|| app.session.time().seconds());
    let mut shape = ctx.data(|d| d.get_temp::<u32>(key("shape"))).unwrap_or(0).min(1);
    let mut body_mode = ctx.data(|d| d.get_temp::<u32>(key("body-mode"))).unwrap_or(0).min(2);
    let mut fixed_rotation = ctx.data(|d| d.get_temp::<bool>(key("fixed-rotation"))).unwrap_or(false);
    let mut joints_enabled = ctx.data(|d| d.get_temp::<bool>(key("joints-enabled"))).unwrap_or(false);
    let mut joint_kind = ctx.data(|d| d.get_temp::<u32>(key("joint-kind"))).unwrap_or(0).min(3);
    let mut joint_stiffness = ctx.data(|d| d.get_temp::<f64>(key("joint-stiffness"))).unwrap_or(40.0);
    let mut joint_damping = ctx.data(|d| d.get_temp::<f64>(key("joint-damping"))).unwrap_or(4.0);
    let mut joint_anchor_ax = ctx.data(|d| d.get_temp::<f64>(key("joint-anchor-ax"))).unwrap_or(0.0);
    let mut joint_anchor_ay = ctx.data(|d| d.get_temp::<f64>(key("joint-anchor-ay"))).unwrap_or(0.0);
    let mut joint_anchor_bx = ctx.data(|d| d.get_temp::<f64>(key("joint-anchor-bx"))).unwrap_or(0.0);
    let mut joint_anchor_by = ctx.data(|d| d.get_temp::<f64>(key("joint-anchor-by"))).unwrap_or(0.0);
    let mut joint_axis_degrees = ctx.data(|d| d.get_temp::<f64>(key("joint-axis-degrees"))).unwrap_or(0.0);
    let mut joint_rest_length = ctx.data(|d| d.get_temp::<f64>(key("joint-rest-length"))).unwrap_or(96.0);
    let mut joint_limits_enabled = ctx.data(|d| d.get_temp::<bool>(key("joint-limits-enabled"))).unwrap_or(false);
    let mut joint_limit_min = ctx.data(|d| d.get_temp::<f64>(key("joint-limit-min"))).unwrap_or(-90.0);
    let mut joint_limit_max = ctx.data(|d| d.get_temp::<f64>(key("joint-limit-max"))).unwrap_or(90.0);
    let mut solve = false;

    egui::Window::new("Newton 物理动力学")
        .id(Id::new(("am-newton-workspace-window", current_layer)))
        .order(egui::Order::Foreground)
        .default_size((360.0, 540.0))
        .min_size((280.0, 320.0))
        .resizable(true)
        .collapsible(false)
        .open(open)
        .show(&ctx, |ui| {
            ui.label(format!("参与模拟：{} 个选中图层", layer_ids.len()));
            ui.small("求解结果会写入普通位置与旋转关键帧，可继续编辑并随工程保存。");
            ui.separator();

            egui::ScrollArea::vertical().max_height(ui.available_height() - 62.0).show(ui, |ui| {
                ui.strong("世界与时间");
                ui.add(egui::Slider::new(&mut gravity_x, -2000.0..=2000.0).text("水平重力"));
                ui.add(egui::Slider::new(&mut gravity_y, -2000.0..=2000.0).text("垂直重力"));
                let max_frames = (comp_duration * comp_fps).ceil().clamp(1.0, 100_000.0) as u32;
                ui.add(egui::Slider::new(&mut frame_count, 1..=max_frames.max(1)).text("模拟帧数"));
                ui.add(egui::Slider::new(&mut start_seconds, 0.0..=comp_duration.max(1.0)).text("开始时间（秒）"));

                ui.separator();
                ui.strong("刚体与碰撞");
                egui::ComboBox::from_id_salt(("am-newton-shape", current_layer))
                    .selected_text(if shape == 0 { "矩形碰撞体" } else { "圆形碰撞体" })
                    .show_ui(ui, |ui| {
                        ui.selectable_value(&mut shape, 0, "矩形碰撞体");
                        ui.selectable_value(&mut shape, 1, "圆形碰撞体");
                    });
                ui.add(egui::Slider::new(&mut body_size, 4.0..=500.0).text(if shape == 0 { "碰撞半宽" } else { "碰撞半径" }));
                if shape == 0 {
                    ui.add(egui::Slider::new(&mut body_height, 4.0..=500.0).text("碰撞半高"));
                }
                ui.add(egui::Slider::new(&mut density, 0.01..=100.0).text("刚体密度 / 质量"));
                ui.add(egui::Slider::new(&mut friction, 0.0..=2.0).text("表面摩擦"));
                ui.add(egui::Slider::new(&mut restitution, 0.0..=1.0).text("弹性 / 反弹"));
                ui.add(egui::Slider::new(&mut damping, 0.0..=5.0).text("空气阻尼"));
                ui.add(egui::Slider::new(&mut velocity_x, -1500.0..=1500.0).text("初始水平速度"));
                ui.add(egui::Slider::new(&mut velocity_y, -1500.0..=1500.0).text("初始垂直速度"));
                ui.add(egui::Slider::new(&mut angular_velocity, -720.0..=720.0).text("初始角速度"));
                ui.add(egui::Slider::new(&mut force_x, -5000.0..=5000.0).text("持续水平力"));
                ui.add(egui::Slider::new(&mut force_y, -5000.0..=5000.0).text("持续垂直力"));
                ui.add(egui::Slider::new(&mut torque, -5000.0..=5000.0).text("持续扭矩"));
                ui.checkbox(&mut fixed_rotation, "锁定刚体旋转");
                ui.checkbox(&mut sensor, "传感器（只检测接触，不产生物理推开）");
                egui::ComboBox::from_id_salt(("am-newton-body-mode", current_layer))
                    .selected_text(["动态刚体", "运动学刚体", "首层静态、其余动态"][body_mode as usize])
                    .show_ui(ui, |ui| {
                        ui.selectable_value(&mut body_mode, 0, "动态刚体");
                        ui.selectable_value(&mut body_mode, 1, "运动学刚体");
                        ui.add_enabled_ui(layer_ids.len() >= 2, |ui| {
                            ui.selectable_value(&mut body_mode, 2, "首层静态、其余动态");
                        });
                    });

                ui.separator();
                ui.strong("图层关节");
                ui.add_enabled_ui(layer_ids.len() >= 2, |ui| {
                    ui.checkbox(&mut joints_enabled, "连接相邻选中图层");
                    if joints_enabled {
                        egui::ComboBox::from_id_salt(("am-newton-joint", current_layer))
                            .selected_text(["固定关节", "旋转关节", "滑动关节", "弹簧关节"][joint_kind as usize])
                            .show_ui(ui, |ui| {
                                ui.selectable_value(&mut joint_kind, 0, "固定关节");
                                ui.selectable_value(&mut joint_kind, 1, "旋转关节");
                                ui.selectable_value(&mut joint_kind, 2, "滑动关节");
                                ui.selectable_value(&mut joint_kind, 3, "弹簧关节");
                            });
                        ui.add(egui::Slider::new(&mut joint_anchor_ax, -500.0..=500.0).text("A 锚点 X"));
                        ui.add(egui::Slider::new(&mut joint_anchor_ay, -500.0..=500.0).text("A 锚点 Y"));
                        ui.add(egui::Slider::new(&mut joint_anchor_bx, -500.0..=500.0).text("B 锚点 X"));
                        ui.add(egui::Slider::new(&mut joint_anchor_by, -500.0..=500.0).text("B 锚点 Y"));
                        ui.add(egui::Slider::new(&mut joint_axis_degrees, -180.0..=180.0).text("关节滑动轴角度"));
                        ui.add(egui::Slider::new(&mut joint_rest_length, 1.0..=1000.0).text("关节参考长度"));
                        ui.checkbox(&mut joint_limits_enabled, "启用关节角度 / 位移限制");
                        if joint_limits_enabled {
                            ui.add(egui::Slider::new(&mut joint_limit_min, -360.0..=360.0).text("限制下界"));
                            ui.add(egui::Slider::new(&mut joint_limit_max, -360.0..=360.0).text("限制上界"));
                            if joint_limit_min > joint_limit_max {
                                std::mem::swap(&mut joint_limit_min, &mut joint_limit_max);
                            }
                        }
                        if joint_kind == 3 {
                            ui.add(egui::Slider::new(&mut joint_stiffness, 0.0..=500.0).text("弹簧刚度"));
                            ui.add(egui::Slider::new(&mut joint_damping, 0.0..=100.0).text("弹簧阻尼"));
                        }
                    }
                });
            });

            ui.separator();
            ui.horizontal(|ui| {
                if ui.button("重置参数").clicked() {
                    gravity_x = 0.0;
                    gravity_y = 980.0;
                    velocity_x = 0.0;
                    velocity_y = 0.0;
                    body_size = 48.0;
                    body_height = 48.0;
                    density = 1.0;
                    force_x = 0.0;
                    force_y = 0.0;
                    torque = 0.0;
                    angular_velocity = 0.0;
                    sensor = false;
                    friction = 0.5;
                    restitution = 0.15;
                    damping = 0.05;
                    shape = 0;
                    body_mode = 0;
                    fixed_rotation = false;
                    joints_enabled = false;
                    joint_kind = 0;
                    joint_stiffness = 40.0;
                    joint_damping = 4.0;
                    joint_anchor_ax = 0.0;
                    joint_anchor_ay = 0.0;
                    joint_anchor_bx = 0.0;
                    joint_anchor_by = 0.0;
                    joint_axis_degrees = 0.0;
                    joint_rest_length = 96.0;
                    joint_limits_enabled = false;
                    joint_limit_min = -90.0;
                    joint_limit_max = 90.0;
                }
                if ui.button("求解并写入关键帧").clicked() {
                    solve = true;
                }
            });
        });

    ctx.data_mut(|d| {
        d.insert_temp(key("gravity-x"), gravity_x);
        d.insert_temp(key("gravity-y"), gravity_y);
        d.insert_temp(key("velocity-x"), velocity_x);
        d.insert_temp(key("velocity-y"), velocity_y);
        d.insert_temp(key("body-size"), body_size);
        d.insert_temp(key("body-height"), body_height);
        d.insert_temp(key("density"), density);
        d.insert_temp(key("force-x"), force_x);
        d.insert_temp(key("force-y"), force_y);
        d.insert_temp(key("torque"), torque);
        d.insert_temp(key("angular-velocity"), angular_velocity);
        d.insert_temp(key("sensor"), sensor);
        d.insert_temp(key("friction"), friction);
        d.insert_temp(key("restitution"), restitution);
        d.insert_temp(key("damping"), damping);
        d.insert_temp(key("frame-count"), frame_count);
        d.insert_temp(key("start-seconds"), start_seconds);
        d.insert_temp(key("shape"), shape);
        d.insert_temp(key("body-mode"), body_mode);
        d.insert_temp(key("fixed-rotation"), fixed_rotation);
        d.insert_temp(key("joints-enabled"), joints_enabled);
        d.insert_temp(key("joint-kind"), joint_kind);
        d.insert_temp(key("joint-stiffness"), joint_stiffness);
        d.insert_temp(key("joint-damping"), joint_damping);
        d.insert_temp(key("joint-anchor-ax"), joint_anchor_ax);
        d.insert_temp(key("joint-anchor-ay"), joint_anchor_ay);
        d.insert_temp(key("joint-anchor-bx"), joint_anchor_bx);
        d.insert_temp(key("joint-anchor-by"), joint_anchor_by);
        d.insert_temp(key("joint-axis-degrees"), joint_axis_degrees);
        d.insert_temp(key("joint-rest-length"), joint_rest_length);
        d.insert_temp(key("joint-limits-enabled"), joint_limits_enabled);
        d.insert_temp(key("joint-limit-min"), joint_limit_min);
        d.insert_temp(key("joint-limit-max"), joint_limit_max);
    });

    if solve {
        let params = app.session.active_comp().and_then(|comp| {
            let comp_id = app.session.active_comp_id()?;
            let time = app.session.time();
            let mut bodies = Vec::with_capacity(layer_ids.len());
            let mut layer_map = serde_json::Map::new();
            let mut body_ids = Vec::with_capacity(layer_ids.len());
            for (index, selected_id) in layer_ids.iter().enumerate() {
                let layer = comp.layers.iter().find(|layer| layer.id.0 == *selected_id)?;
                let layer_time = layer.layer_time(time);
                let scalar = |path: &str| layer.props.prop(path)
                    .map(|prop| prop.value_at(layer_time).as_f64()).unwrap_or(0.0);
                let separate = layer.props.prop("transform/position").is_none();
                let position = if separate {
                    [scalar("transform/positionX"), scalar("transform/positionY")]
                } else {
                    let value = layer.props.prop("transform/position")
                        .map(|prop| prop.value_at(layer_time).as_vec3()).unwrap_or([comp.width as f64 * 0.5, comp.height as f64 * 0.5, 0.0]);
                    [value[0], value[1]]
                };
                let rotation = scalar("transform/rotation").to_radians();
                let body_id = format!("layer-{selected_id}");
                let body_kind = match body_mode {
                    1 => "kinematic",
                    2 if index == 0 => "static",
                    _ => "dynamic",
                };
                let collider = if shape == 0 {
                    serde_json::json!({"kind":"box","halfWidth":body_size,"halfHeight":body_height})
                } else {
                    serde_json::json!({"kind":"circle","radius":body_size})
                };
                bodies.push(serde_json::json!({
                    "id": body_id,
                    "bodyKind": body_kind,
                    "shape": collider,
                    "position": position,
                    "rotation": rotation,
                    "velocity": [velocity_x, velocity_y],
                    "angularVelocity": angular_velocity.to_radians(),
                    "force": [force_x, force_y],
                    "torque": torque,
                    "linearDamping": damping,
                    "angularDamping": damping,
                    "density": density,
                    "friction": friction,
                    "restitution": restitution,
                    "fixedRotation": fixed_rotation,
                    "sensor": sensor
                }));
                layer_map.insert(body_id.clone(), serde_json::json!(*selected_id));
                body_ids.push(body_id);
            }
            let joint_names = ["fixed", "revolute", "prismatic", "spring"];
            let mut joints = Vec::new();
            if joints_enabled {
                for pair in body_ids.windows(2) {
                    joints.push(serde_json::json!({
                        "id": format!("joint-{}-{}", pair[0], pair[1]),
                        "bodyA": pair[0],
                        "bodyB": pair[1],
                        "kind": joint_names[joint_kind as usize],
                        "anchorA": [joint_anchor_ax, joint_anchor_ay],
                        "anchorB": [joint_anchor_bx, joint_anchor_by],
                        "axis": [joint_axis_degrees.to_radians().cos(), joint_axis_degrees.to_radians().sin()],
                        "limits": if joint_limits_enabled {
                            let limits = if joint_kind == 1 {
                                [joint_limit_min.to_radians(), joint_limit_max.to_radians()]
                            } else {
                                [joint_limit_min, joint_limit_max]
                            };
                            serde_json::json!(limits)
                        } else { serde_json::Value::Null },
                        "restLength": joint_rest_length,
                        "stiffness": joint_stiffness,
                        "damping": joint_damping
                    }));
                }
            }
            Some(serde_json::json!({
                "comp": comp_id.0,
                "scene": {
                    "gravity": [gravity_x, gravity_y],
                    "framesPerSecond": comp.frame_rate.as_f64().clamp(1.0, 240.0),
                    "bodies": bodies,
                    "joints": joints
                },
                "frameCount": frame_count,
                "startSeconds": start_seconds,
                "layerMap": layer_map
            }))
        });
        match params {
            Some(params) => invoke(app, &ctx, "newton.solve", params),
            None => app.ui.status = "无法建立 Newton 场景，请重新选择合成图层。".into(),
        }
    }
}

// EFFECTCRAFT_AM_GEOTRACKER_MOBILE_EDITOR_V1
#[derive(Clone, Copy, Default)]
struct AmGeoTrackerChoice {
    enabled: bool,
    face: u32,
}

fn am_geo_face_points(face: u32, width: f64, height: f64, depth: f64, count: usize) -> Vec<[f64; 3]> {
    // Generate exactly one 3D model-space point for every Motion Tracker point.
    // Using an interior grid instead of only the four corners also supports custom
    // trackers with more than four pins without silently failing the 2D/3D pairing check.
    let (w, h, d) = (width.max(1.0) * 0.5, height.max(1.0) * 0.5, depth.max(1.0) * 0.5);
    let count = count.clamp(1, 256);
    let columns = (count as f64).sqrt().ceil() as usize;
    let rows = count.div_ceil(columns);
    (0..count).map(|index| {
        let column = index % columns;
        let row = index / columns;
        let u = ((column as f64 + 0.5) / columns as f64) * 2.0 - 1.0;
        let v = ((row as f64 + 0.5) / rows as f64) * 2.0 - 1.0;
        match face.min(5) {
            0 => [w * u, h * v, d],
            1 => [-w * u, h * v, -d],
            2 => [-w, h * v, d * u],
            3 => [w, h * v, -d * u],
            4 => [w * u, -h, -d * v],
            _ => [w * u, h, d * v],
        }
    }).collect()
}

fn am_geotracker_workspace(
    app: &mut EffectcraftApp,
    ui: &mut egui::Ui,
    target_layer: u64,
    open: &mut bool,
) {
    let ctx = ui.ctx().clone();
    let Some(comp) = app.session.active_comp() else { return; };
    let comp_id = app.session.active_comp_id().map(|id| id.0).unwrap_or(0);
    let comp_width = comp.width as f64;
    let comp_height = comp.height as f64;
    let comp_duration = comp.duration.seconds().max(0.1);
    let candidates: Vec<(u64, String, Vec<(u64, String, usize)>)> = comp.layers.iter()
        .filter(|layer| layer.has_video() && !layer.source.is_model())
        .map(|layer| {
            let tracks = layer.trackers().map(|(group, _)| (
                group.uid,
                group.name.clone(),
                group.track_points().count()
            )).collect::<Vec<_>>();
            (layer.id.0, layer.name.clone(), tracks)
        })
        .collect();
    let source_id_key = Id::new(("am-geotracker-source-layer", target_layer));
    let mut source_id = ctx.data(|d| d.get_temp::<u64>(source_id_key))
        .filter(|id| candidates.iter().any(|candidate| candidate.0 == *id))
        .or_else(|| candidates.iter().find(|candidate| !candidate.2.is_empty()).map(|candidate| candidate.0))
        .or_else(|| candidates.first().map(|candidate| candidate.0))
        .unwrap_or(0);
    let choice_key = Id::new(("am-geotracker-choices", target_layer));
    let mut choices = ctx.data(|d| d.get_temp::<std::collections::BTreeMap<u64, AmGeoTrackerChoice>>(choice_key))
        .unwrap_or_default();
    let key = |name: &'static str| Id::new(("am-geotracker-draft", target_layer, name));
    let mut model_width = ctx.data(|d| d.get_temp::<f64>(key("width"))).unwrap_or(100.0);
    let mut model_height = ctx.data(|d| d.get_temp::<f64>(key("height"))).unwrap_or(100.0);
    let mut model_depth = ctx.data(|d| d.get_temp::<f64>(key("depth"))).unwrap_or(100.0);
    let mut focal_x = ctx.data(|d| d.get_temp::<f64>(key("focal-x"))).unwrap_or(comp_width.max(comp_height) * 1.2);
    let mut focal_y = ctx.data(|d| d.get_temp::<f64>(key("focal-y"))).unwrap_or(comp_width.max(comp_height) * 1.2);
    let mut principal_x = ctx.data(|d| d.get_temp::<f64>(key("principal-x"))).unwrap_or(comp_width * 0.5);
    let mut principal_y = ctx.data(|d| d.get_temp::<f64>(key("principal-y"))).unwrap_or(comp_height * 0.5);
    let mut initial_x = ctx.data(|d| d.get_temp::<f64>(key("initial-x"))).unwrap_or(0.0);
    let mut initial_y = ctx.data(|d| d.get_temp::<f64>(key("initial-y"))).unwrap_or(0.0);
    let mut initial_z = ctx.data(|d| d.get_temp::<f64>(key("initial-z"))).unwrap_or(1000.0);
    let mut rotation_x = ctx.data(|d| d.get_temp::<f64>(key("rotation-x"))).unwrap_or(0.0);
    let mut rotation_y = ctx.data(|d| d.get_temp::<f64>(key("rotation-y"))).unwrap_or(0.0);
    let mut rotation_z = ctx.data(|d| d.get_temp::<f64>(key("rotation-z"))).unwrap_or(0.0);
    let mut start_seconds = ctx.data(|d| d.get_temp::<f64>(key("start"))).unwrap_or(0.0);
    let mut end_seconds = ctx.data(|d| d.get_temp::<f64>(key("end"))).unwrap_or(comp_duration);
    let mut create_tracker = false;
    let mut analyze_trackers = false;
    let mut solve = false;

    egui::Window::new("GeoTracker 三维物体跟踪")
        .id(Id::new(("am-geotracker-window", target_layer)))
        .order(egui::Order::Foreground)
        .default_size((365.0, 570.0))
        .min_size((285.0, 340.0))
        .resizable(true)
        .collapsible(false)
        .open(open)
        .show(&ctx, |ui| {
            let target_is_model = app.session.active_comp()
                .and_then(|comp| comp.layers.iter().find(|layer| layer.id.0 == target_layer))
                .is_some_and(|layer| layer.source.is_model());
            if !target_is_model {
                ui.colored_label(Color32::LIGHT_RED, "请先选择一个已导入的 3D 模型或三维基础体图层。");
                return;
            }
            ui.label("将已有的 Motion Tracker 跟踪点映射到 3D 模型表面，再执行 6 自由度物体姿态求解。");
            ui.small("至少需要 6 个有效对应点；建议选择两个以上透视跟踪器，并分别指定不同模型表面。");
            ui.separator();

            egui::ScrollArea::vertical().max_height(ui.available_height() - 72.0).show(ui, |ui| {
                ui.strong("一、视频跟踪源");
                let source_label = candidates.iter().find(|candidate| candidate.0 == source_id)
                    .map(|candidate| candidate.1.as_str()).unwrap_or("没有可跟踪的视频图层");
                egui::ComboBox::from_id_salt(("am-geotracker-source", target_layer))
                    .selected_text(source_label)
                    .width(ui.available_width())
                    .show_ui(ui, |ui| {
                        for (id, name, _) in &candidates {
                            ui.selectable_value(&mut source_id, *id, name);
                        }
                    });
                if source_id != 0 {
                    ui.horizontal_wrapped(|ui| {
                        if ui.button("＋ 创建透视跟踪器").clicked() { create_tracker = true; }
                        if ui.button("分析已选跟踪器").clicked() { analyze_trackers = true; }
                    });
                    ui.small("先在 Tracker 面板放置并调整跟踪点；分析完成后再继续三维求解。");
                }

                ui.separator();
                ui.strong("二、选择跟踪器与模型表面");
                if let Some((_, _, trackers)) = candidates.iter().find(|candidate| candidate.0 == source_id) {
                    if trackers.is_empty() {
                        ui.label("此图层尚无运动跟踪器。点击上方“创建透视跟踪器”，再放置控制点并分析视频。");
                    }
                    for (uid, name, point_count) in trackers {
                        let default_face = (choices.len() as u32).min(5);
                        let choice = choices.entry(*uid).or_insert(AmGeoTrackerChoice {
                            enabled: false,
                            face: default_face,
                        });
                        ui.group(|ui| {
                            ui.horizontal(|ui| {
                                ui.checkbox(&mut choice.enabled, format!("{name} · {point_count} 点"));
                                egui::ComboBox::from_id_salt(("am-geotracker-face", target_layer, *uid))
                                    .selected_text(["前表面","后表面","左表面","右表面","顶面","底面"][choice.face.min(5) as usize])
                                    .show_ui(ui, |ui| {
                                        for (index, label) in ["前表面","后表面","左表面","右表面","顶面","底面"].iter().enumerate() {
                                            ui.selectable_value(&mut choice.face, index as u32, *label);
                                        }
                                    });
                            });
                        });
                    }
                }

                ui.separator();
                ui.strong("三、模型尺寸与相机校准");
                ui.add(egui::Slider::new(&mut model_width, 1.0..=5000.0).text("模型宽度"));
                ui.add(egui::Slider::new(&mut model_height, 1.0..=5000.0).text("模型高度"));
                ui.add(egui::Slider::new(&mut model_depth, 1.0..=5000.0).text("模型深度"));
                ui.add(egui::Slider::new(&mut focal_x, 50.0..=20000.0).text("相机焦距 X"));
                ui.add(egui::Slider::new(&mut focal_y, 50.0..=20000.0).text("相机焦距 Y"));
                ui.add(egui::Slider::new(&mut principal_x, 0.0..=comp_width.max(1.0)).text("主点 X"));
                ui.add(egui::Slider::new(&mut principal_y, 0.0..=comp_height.max(1.0)).text("主点 Y"));
                ui.small("相机焦距和主点以视频素材像素为单位；模型尺寸使用模型本地坐标单位。");

                ui.separator();
                ui.strong("四、初始姿态与跟踪区间");
                ui.add(egui::Slider::new(&mut initial_x, -5000.0..=5000.0).text("初始位置 X"));
                ui.add(egui::Slider::new(&mut initial_y, -5000.0..=5000.0).text("初始位置 Y"));
                ui.add(egui::Slider::new(&mut initial_z, 1.0..=20000.0).text("初始距离 Z"));
                ui.add(egui::Slider::new(&mut rotation_x, -180.0..=180.0).text("初始旋转 X"));
                ui.add(egui::Slider::new(&mut rotation_y, -180.0..=180.0).text("初始旋转 Y"));
                ui.add(egui::Slider::new(&mut rotation_z, -180.0..=180.0).text("初始旋转 Z"));
                ui.add(egui::Slider::new(&mut start_seconds, 0.0..=comp_duration).text("开始时间（秒）"));
                ui.add(egui::Slider::new(&mut end_seconds, 0.0..=comp_duration).text("结束时间（秒）"));
                if end_seconds < start_seconds { std::mem::swap(&mut start_seconds, &mut end_seconds); }
            });

            // Recompute after the mask/track selections have been edited inside ScrollArea.
            // This value is consumed by the solve button below, outside the nested UI closure.
            let selected_points: usize = candidates.iter()
                .find(|candidate| candidate.0 == source_id)
                .map(|candidate| candidate.2.iter()
                    .filter(|(uid, _, _)| choices.get(uid).is_some_and(|choice| choice.enabled))
                    .map(|(_, _, count)| *count)
                    .sum())
                .unwrap_or(0);
            ui.label(format!("已选 3D/2D 对应点：{selected_points}"));
            if selected_points < 6 {
                ui.colored_label(Color32::YELLOW, "还需要至少 6 个对应点。可创建多个透视跟踪器并分别映射到不同表面。");
            }

            ui.separator();
            ui.horizontal(|ui| {
                if ui.button("重置").clicked() {
                    model_width = 100.0; model_height = 100.0; model_depth = 100.0;
                    focal_x = comp_width.max(comp_height) * 1.2;
                    focal_y = focal_x;
                    principal_x = comp_width * 0.5; principal_y = comp_height * 0.5;
                    initial_x = 0.0; initial_y = 0.0; initial_z = 1000.0;
                    rotation_x = 0.0; rotation_y = 0.0; rotation_z = 0.0;
                    start_seconds = 0.0; end_seconds = comp_duration;
                }
                if ui.add_enabled(selected_points >= 6 && source_id != 0, egui::Button::new("求解并写入 3D 关键帧")).clicked() {
                    solve = true;
                }
            });
        });

    ctx.data_mut(|d| {
        d.insert_temp(source_id_key, source_id);
        d.insert_temp(choice_key, choices.clone());
        d.insert_temp(key("width"), model_width);
        d.insert_temp(key("height"), model_height);
        d.insert_temp(key("depth"), model_depth);
        d.insert_temp(key("focal-x"), focal_x);
        d.insert_temp(key("focal-y"), focal_y);
        d.insert_temp(key("principal-x"), principal_x);
        d.insert_temp(key("principal-y"), principal_y);
        d.insert_temp(key("initial-x"), initial_x);
        d.insert_temp(key("initial-y"), initial_y);
        d.insert_temp(key("initial-z"), initial_z);
        d.insert_temp(key("rotation-x"), rotation_x);
        d.insert_temp(key("rotation-y"), rotation_y);
        d.insert_temp(key("rotation-z"), rotation_z);
        d.insert_temp(key("start"), start_seconds);
        d.insert_temp(key("end"), end_seconds);
    });

    if create_tracker && source_id != 0 {
        invoke(app, &ctx, "track.new", json!({"comp":comp_id,"layer":source_id,"kind":"perspective"}));
        app.ui.status = "已创建透视运动跟踪器；请在 Tracker 面板放置跟踪点并执行分析。".into();
    }
    if analyze_trackers && source_id != 0 {
        let selected: Vec<u64> = candidates.iter().find(|candidate| candidate.0 == source_id)
            .map(|candidate| candidate.2.iter().filter(|(uid,_,_)| choices.get(uid).is_some_and(|choice| choice.enabled)).map(|(uid,_,_)| *uid).collect())
            .unwrap_or_default();
        for uid in selected {
            invoke(app, &ctx, "track.analyze", json!({
                "comp":comp_id,"layer":source_id,"tracker":uid,
                "start":start_seconds,"end":end_seconds,"wait":true
            }));
        }
        app.ui.status = "已提交所选运动跟踪器的视频分析。".into();
    }
    if solve {
        let specs: Vec<serde_json::Value> = candidates.iter()
            .find(|candidate| candidate.0 == source_id)
            .map(|candidate| candidate.2.iter().filter_map(|(uid,_,count)| {
                let choice = choices.get(uid)?;
                if !choice.enabled { return None; }
                Some(serde_json::json!({
                    "uid":uid,
                    "modelPoints":am_geo_face_points(choice.face,model_width,model_height,model_depth,*count)
                }))
            }).collect())
            .unwrap_or_default();
        invoke(app,&ctx,"geotracker.solveFromMotionTrackers",json!({
            "comp":comp_id,
            "layer":target_layer,
            "trackingLayer":source_id,
            "trackers":specs,
            "cameraIntrinsics":{
                "focalX":focal_x,"focalY":focal_y,
                "principalX":principal_x,"principalY":principal_y
            },
            "initialPose":{
                "rotation":[rotation_x.to_radians(),rotation_y.to_radians(),rotation_z.to_radians()],
                "translation":[initial_x,initial_y,initial_z]
            },
            "startSeconds":start_seconds,
            "endSeconds":end_seconds
        }));
        app.ui.status = "GeoTracker 已提交三维姿态解算；请检查重投影误差与最终模型贴合情况。".into();
    }
}

// EFFECTCRAFT_AM_SINGLE_MOTION_WORKSPACE_V1
fn am_motion_editor(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {
    let ctx = ui.ctx().clone();
    let Some(layer_id) = ctx.data(|d| d.get_temp::<u64>(Id::new(AM_ACTIVE_LAYER_ID))) else {
        ui.painter().text(rect.center(), Align2::CENTER_CENTER, "请先选择图层素材。", Tokens::ui(12.0), app.tokens.text_dim);
        return;
    };
    let mut section = ctx.data(|d| d.get_temp::<String>(Id::new(AM_MOTION_TAB_ID))).unwrap_or_else(|| "transform".into());
    let mut mode = ctx.data(|d| d.get_temp::<String>(Id::new("am-motion-transform-control"))).unwrap_or_else(|| "move".into());
    let mut curve_target = ctx.data(|d| d.get_temp::<String>(Id::new("am-motion-curve-target"))).unwrap_or_else(|| "move".into());
    let property_mode = if mode == "curve" { curve_target.clone() } else { mode.clone() };
    let mut linked = ctx.data(|d| d.get_temp::<bool>(Id::new("am-motion-linked-scale"))).unwrap_or(true);
    let mut newton_open = ctx.data(|d| d.get_temp::<bool>(Id::new("am-newton-window-open"))).unwrap_or(false);
    let mut geotracker_open = ctx.data(|d| d.get_temp::<bool>(Id::new("am-geotracker-window-open"))).unwrap_or(false);
    let t = app.tokens;
    let left_w = 42.0;
    let right_w = 58.0;
    let footer_h = 42.0;
    let left = Rect::from_min_max(rect.min, pos2(rect.min.x + left_w, rect.max.y - footer_h));
    let right = Rect::from_min_max(pos2(rect.max.x - right_w, rect.min.y), pos2(rect.max.x, rect.max.y - footer_h));
    let center = Rect::from_min_max(pos2(left.max.x + 3.0, rect.min.y + 3.0), pos2(right.min.x - 3.0, rect.max.y - footer_h - 3.0));
    let footer = Rect::from_min_max(pos2(rect.min.x, rect.max.y - footer_h), rect.max);
    let painter = ui.painter().with_clip_rect(rect);
    painter.rect_filled(rect, 8.0, t.panel_bg);
    painter.line_segment([left.right_top(), left.right_bottom()], Stroke::new(1.0, t.separator));
    painter.line_segment([right.left_top(), right.left_bottom()], Stroke::new(1.0, t.separator));
    painter.line_segment([footer.left_top(), footer.right_top()], Stroke::new(1.0, t.separator));

    let close = ui.put(Rect::from_min_size(pos2(left.min.x + 5.0, left.min.y + 4.0), vec2(32.0, 31.0)), egui::Button::new("‹"));
    app.auto.add_response("am.motion.back", &close, "返回图层操作");
    if close.clicked() { ctx.data_mut(|d| d.remove::<String>(Id::new("am-mobile-tool-drawer"))); return; }

    if section == "effects" {
        let back = ui.put(Rect::from_min_size(pos2(center.min.x + 5.0, center.min.y + 3.0), vec2(94.0, 28.0)), egui::Button::new("‹ 返回变换"));
        app.auto.add_response("am.motion.effects.back", &back, "返回移动与变换");
        if back.clicked() { section = "transform".into(); ctx.data_mut(|d| d.insert_temp(Id::new(AM_MOTION_TAB_ID), section.clone())); }
        let body = Rect::from_min_max(pos2(center.min.x + 3.0, center.min.y + 36.0), center.max);
        ctx.data_mut(|d| d.insert_temp(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"), true));
        let mut child = ui.new_child(egui::UiBuilder::new().max_rect(body));
        crate::panels::show(app, &mut child, PanelKind::EffectControls, body);
        ctx.data_mut(|d| d.remove::<bool>(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1")));
        let add = ui.put(Rect::from_min_size(pos2(footer.max.x - 105.0, footer.min.y + 5.0), vec2(98.0, 32.0)), egui::Button::new("＋ 添加效果"));
        app.auto.add_response("am.motion.effects.add", &add, "打开效果浏览器");
        if add.clicked() { am_open_effect_browser(&ctx, Some(layer_id)); }
        return;
    }

    let time = app.session.time();
    let path = match property_mode.as_str() {
        "rotate" => "transform/rotation", "scale" => "transform/scale",
        "tilt_x" => "transform/rotationX", "tilt_y" => "transform/rotationY",
        _ => "transform/position",
    };
    let snapshot = app.session.active_comp().and_then(|comp| {
        let layer = comp.layers.iter().find(|l| l.id.0 == layer_id)?;
        let lt = layer.layer_time(time);
        let vec = |p: &str, d: [f64; 3]| layer.props.prop(p).map(|q| q.value_at(lt).as_vec3()).unwrap_or(d);
        let scalar = |p: &str| layer.props.prop(p).map(|q| q.value_at(lt).as_f64()).unwrap_or(0.0);
        let separate = layer.props.prop("transform/position").is_none();
        let position = if separate {
            [scalar("transform/positionX"), scalar("transform/positionY"), scalar("transform/positionZ")]
        } else { vec("transform/position", [0.0; 3]) };
        let prop = layer.props.prop(path).or_else(|| if property_mode == "move" { layer.props.prop("transform/positionX") } else { None });
        let segment = prop.and_then(|q| q.keys.windows(2).enumerate().find_map(|(i, pair)| {
            let a = layer.comp_time(pair[0].time); let b = layer.comp_time(pair[1].time);
            if time > a.min(b) && time < a.max(b) { Some((q.uid, pair[0].time.seconds(), pair[1].time.seconds(), i + 1, i + 2)) } else { None }
        }));
        let has_key = if property_mode == "move" && separate {
            ["transform/positionX", "transform/positionY", "transform/positionZ"].iter().filter_map(|p| layer.props.prop(p)).any(|p| p.keys.iter().any(|k| k.time == lt))
        } else { prop.is_some_and(|p| p.keys.iter().any(|k| k.time == lt)) };
        Some((separate, position, scalar("transform/rotation"), vec("transform/scale", [100.0; 3]),
            scalar("transform/rotationX"), scalar("transform/rotationY"), layer.is_3d(), has_key, prop.map(|p| p.uid), segment))
    });
    let Some((separate, mut position, mut rotation, mut scale, mut tilt_x, mut tilt_y, is_3d, has_key, prop_uid, segment)) = snapshot else {
        ui.painter().text(center.center(), Align2::CENTER_CENTER, "无法读取当前图层的变换属性。", Tokens::ui(11.0), t.text_dim); return;
    };

    // Left toolbar: keyframe add/remove, curve access and one-frame key positioning.
    let left_items = [("◇+", "add"), ("◇−", "remove"), ("曲", "curve"), ("◀", "prev"), ("▶", "next")];
    for (i, (label, action)) in left_items.into_iter().enumerate() {
        let r = Rect::from_min_size(pos2(left.min.x + 4.0, left.min.y + 44.0 + i as f32 * 39.0), vec2(34.0, 34.0));
        let response = ui.put(r, egui::Button::new(label).min_size(r.size()));
        app.auto.add_response(&format!("am.motion.left.{action}"), &response, label);
        if response.clicked() {
            match action {
                "add" | "remove" => {
                    if action == "add" && has_key {
                        app.ui.status = "当前时间已经有这个属性的关键帧。".into();
                    } else if action == "remove" && !has_key {
                        app.ui.status = "当前时间没有此属性的关键帧。".into();
                    } else {
                        match property_mode.as_str() {
                            "move" => invoke(app, &ctx, "keys.toggleTransform", json!({"layers":[layer_id], "prop":"position"})),
                            "rotate" => invoke(app, &ctx, "keys.toggleTransform", json!({"layers":[layer_id], "prop":"rotation"})),
                            "scale" => invoke(app, &ctx, "keys.toggleTransform", json!({"layers":[layer_id], "prop":"scale"})),
                            _ => invoke(app, &ctx, "prop.toggleKey", json!({"layer":layer_id, "path":path})),
                        }
                    }
                }
                "curve" => {
                    if mode != "curve" {
                        curve_target = mode.clone();
                        ctx.data_mut(|d| d.insert_temp(Id::new("am-motion-curve-target"), curve_target.clone()));
                    }
                    mode = "curve".into();
                    ctx.data_mut(|d| d.insert_temp(Id::new("am-motion-transform-control"), mode.clone()));
                }
                "prev" | "next" => {
                    if let (Some(uid), Some((_, first, second, _, _))) = (prop_uid, segment) {
                        let at = if action == "prev" { first } else { second };
                        invoke(app, &ctx, "keys.select", json!({"keys":[{"layer":layer_id,"prop":uid,"time":at}],"timeBase":"layer","selectProperties":true}));
                        invoke(app, &ctx, "keys.nudge", json!({"frames":if action == "prev" {-1} else {1}}));
                    } else { app.ui.status = "请把播放头放在两个关键帧之间。".into(); }
                }
                _ => {}
            }
        }
    }

    // Right toolbar: transform mode selector, 3D toggle and horizontal/vertical flips.
    for (i, (label, value)) in [("位置","move"),("旋转","rotate"),("缩放","scale"),("倾斜X","tilt_x"),("倾斜Y","tilt_y")].into_iter().enumerate() {
        let r = Rect::from_min_size(pos2(right.min.x + 4.0, right.min.y + 5.0 + i as f32 * 38.0), vec2(50.0, 33.0));
        let response = ui.put(r, egui::Button::new(if mode == value { format!("● {label}") } else { label.into() }).min_size(r.size()));
        app.auto.add_response(&format!("am.motion.mode.{value}"), &response, label);
        if response.clicked() { mode = value.into(); ctx.data_mut(|d| d.insert_temp(Id::new("am-motion-transform-control"), mode.clone())); }
    }
    let three = ui.put(Rect::from_min_size(pos2(right.min.x + 4.0, right.max.y - 105.0), vec2(50.0, 30.0)), egui::Button::new(if is_3d {"3D ✓"} else {"3D"}));
    if three.clicked() { invoke(app, &ctx, "layer.setSwitch", json!({"layers":[layer_id],"switch":"threeD","value":!is_3d})); }
    let flip_h = ui.put(Rect::from_min_size(pos2(right.min.x + 4.0, right.max.y - 71.0), vec2(50.0, 30.0)), egui::Button::new("翻转H"));
    if flip_h.clicked() { am_flip_scale(app, &ctx, layer_id, 0); }
    let flip_v = ui.put(Rect::from_min_size(pos2(right.min.x + 4.0, right.max.y - 37.0), vec2(50.0, 30.0)), egui::Button::new("翻转V"));
    if flip_v.clicked() { am_flip_scale(app, &ctx, layer_id, 1); }

    if mode == "curve" {
        if let Some((uid, first, second, first_index, second_index)) = segment {
            let graph = Rect::from_min_max(pos2(center.min.x + 10.0, center.min.y + 10.0), pos2(center.max.x - 10.0, center.min.y + 105.0));
            let gp = ui.painter().with_clip_rect(graph);
            gp.line_segment([graph.left_bottom(), graph.right_bottom()], Stroke::new(1.0, t.separator));
            gp.line_segment([graph.left_bottom(), graph.left_top()], Stroke::new(1.0, t.separator));
            let mut previous = graph.left_bottom();
            for n in 1..=28 { let x=n as f32/28.0; let y=x*x*(3.0-2.0*x); let next=pos2(graph.min.x+x*graph.width(),graph.max.y-y*graph.height()); gp.line_segment([previous,next],Stroke::new(2.0,t.accent)); previous=next; }
            let mut in_inf = ctx.data(|d| d.get_temp::<f32>(Id::new("am-motion-curve-influence-in"))).unwrap_or(0.33);
            let mut out_inf = ctx.data(|d| d.get_temp::<f32>(Id::new("am-motion-curve-influence-out"))).unwrap_or(0.33);
            let a = ui.put(Rect::from_min_size(pos2(center.min.x+8.0,center.min.y+110.0),vec2(center.width()-16.0,25.0)),egui::Slider::new(&mut in_inf,0.01..=1.0).text("入影响"));
            let b = ui.put(Rect::from_min_size(pos2(center.min.x+8.0,center.min.y+138.0),vec2(center.width()-16.0,25.0)),egui::Slider::new(&mut out_inf,0.01..=1.0).text("出影响"));
            if a.changed() || b.changed() {
                ctx.data_mut(|d| { d.insert_temp(Id::new("am-motion-curve-influence-in"),in_inf); d.insert_temp(Id::new("am-motion-curve-influence-out"),out_inf); });
                invoke(app,&ctx,"keys.select",json!({"keys":[{"layer":layer_id,"prop":uid,"time":first},{"layer":layer_id,"prop":uid,"time":second}],"timeBase":"layer","selectProperties":true}));
                invoke(app,&ctx,"keys.velocity",json!({"inInfluence":[in_inf as f64],"outInfluence":[out_inf as f64]}));
            }
            for (i,(label,curve)) in [("线性","linear"),("缓入","ease_in"),("缓出","ease_out"),("缓入缓出","ease"),("贝塞尔","bezier"),("连续","continuous"),("自动","auto"),("保持","hold"),("周期循环","loop_cycle"),("往返周期","loop_pingpong"),("弹跳曲线","bounce")].into_iter().enumerate() {
                let columns = 3;
                let col = i % columns;
                let row = i / columns;
                let gap = 4.0;
                let button_w = ((center.width() - 16.0 - gap * (columns - 1) as f32) / columns as f32).max(1.0);
                let r=Rect::from_min_size(pos2(center.min.x+8.0+col as f32*(button_w+gap),center.min.y+169.0+row as f32*29.0),vec2(button_w,25.0));
                let response=ui.put(r,egui::Button::new(label).min_size(r.size()));
                if response.clicked() {
                    let result = match curve {
                        "loop_cycle" | "loop_pingpong" => {
                            let base = app.session.execute("keys.setSegmentCurve",json!({"layer":layer_id,"prop":uid,"first":first,"second":second,"curve":"bezier"}));
                            match base {
                                Err(error) => Err(error),
                                Ok(_) => {
                                    let expression = if curve == "loop_cycle" { "loopOut(\"cycle\")" } else { "loopOut(\"pingpong\")" };
                                    app.session.execute("prop.setExpression",json!({"layer":layer_id,"prop":uid,"expression":expression,"enabled":true}))
                                }
                            }
                        }
                        "bounce" => {
                            let expression = format!("var a = key({}); var b = key({}); var r = value; if (time >= a.time && time <= b.time) {{ var t = clamp((time-a.time)/(b.time-a.time),0,1); var n = 7.5625; var d = 2.75; var p; if (t < 1/d) p = n*t*t; else if (t < 2/d) {{ t -= 1.5/d; p = n*t*t + 0.75; }} else if (t < 2.5/d) {{ t -= 2.25/d; p = n*t*t + 0.9375; }} else {{ t -= 2.625/d; p = n*t*t + 0.984375; }} r = a.value + (b.value-a.value)*p; }} r;", first_index, second_index);
                            app.session.execute("prop.setExpression",json!({"layer":layer_id,"prop":uid,"expression":expression,"enabled":true}))
                        }
                        _ => app.session.execute("keys.setSegmentCurve",json!({"layer":layer_id,"prop":uid,"first":first,"second":second,"curve":curve})),
                    };
                    if let Err(error) = result { app.ui.status = error.to_string(); }
                    else if curve == "bounce" { app.ui.status = "已应用弹跳曲线".into(); }
                    else if curve.starts_with("loop_") { app.ui.status = "已应用周期曲线".into(); }
                }
            }
        } else { ui.painter().text(center.center(),Align2::CENTER_CENTER,"请将播放头移到同一属性的两个关键帧之间。",Tokens::ui(10.5),t.text_dim); }
    } else {
        let title = match mode.as_str() {"rotate"=>"旋转角度","scale"=>"缩放比例","tilt_x"=>"X 轴倾斜","tilt_y"=>"Y 轴倾斜",_=>"位置"};
        ui.painter().text(pos2(center.center().x,center.min.y+12.0),Align2::CENTER_CENTER,title,Tokens::semibold(11.0),t.text);
        let x=center.min.x+8.0; let w=(center.width()-16.0).max(30.0); let mut y=center.min.y+27.0;
        match mode.as_str() {
            "move" => {
                let rx=ui.put(Rect::from_min_size(pos2(x,y),vec2(w,26.0)),egui::Slider::new(&mut position[0],-10000.0..=10000.0).text("X"));
                if rx.changed() { if separate {invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/positionX","value":position[0]}));} else {invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/position","value":position}));} }
                y+=29.0;
                let ry=ui.put(Rect::from_min_size(pos2(x,y),vec2(w,26.0)),egui::Slider::new(&mut position[1],-10000.0..=10000.0).text("Y"));
                if ry.changed() { if separate {invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/positionY","value":position[1]}));} else {invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/position","value":position}));} }
            }
            "rotate" => { let r=ui.put(Rect::from_min_size(pos2(x,y),vec2(w,28.0)),egui::Slider::new(&mut rotation,-360.0..=360.0).text("角度")); if r.changed(){invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/rotation","value":rotation}));} }
            "scale" => {
                let rx=ui.put(Rect::from_min_size(pos2(x,y),vec2(w,26.0)),egui::Slider::new(&mut scale[0],-1000.0..=1000.0).text("宽度"));
                if rx.changed() { if linked {scale[1]=scale[0];} invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/scale","value":scale})); }
                y+=29.0;
                let ry=ui.put(Rect::from_min_size(pos2(x,y),vec2(w,26.0)),egui::Slider::new(&mut scale[1],-1000.0..=1000.0).text("高度"));
                if ry.changed() { if linked {scale[0]=scale[1];} invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/scale","value":scale})); }
                let lock=ui.put(Rect::from_min_size(pos2(x,y+27.0),vec2(112.0,23.0)),egui::Button::new(if linked {"🔒 锁定比例"} else {"🔓 自由缩放"}));
                if lock.clicked(){linked=!linked;ctx.data_mut(|d|d.insert_temp(Id::new("am-motion-linked-scale"),linked));}
            }
            "tilt_x" => { let r=ui.put(Rect::from_min_size(pos2(x,y),vec2(w,28.0)),egui::Slider::new(&mut tilt_x,-180.0..=180.0).text("X 倾斜")); if r.changed(){invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/rotationX","value":tilt_x}));} }
            "tilt_y" => { let r=ui.put(Rect::from_min_size(pos2(x,y),vec2(w,28.0)),egui::Slider::new(&mut tilt_y,-180.0..=180.0).text("Y 倾斜")); if r.changed(){invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/rotationY","value":tilt_y}));} }
            _=>{}
        }
        let pad_y=if mode=="move"{y+31.0}else if mode=="scale"{y+55.0}else{y+36.0};
        let pad=Rect::from_min_max(pos2(center.min.x+9.0,pad_y),pos2(center.max.x-9.0,center.max.y-8.0));
        let drag=ui.interact(pad,Id::new(("am-motion-touch-pad",mode.as_str())),Sense::drag());
        ui.painter().rect_filled(pad,9.0,t.field_bg);
        ui.painter().rect_stroke(pad,9.0,Stroke::new(1.0,t.separator),StrokeKind::Inside);
        if mode == "rotate" {
            let c = pad.center();
            let radius = (pad.width().min(pad.height()) * 0.34).max(22.0);
            ui.painter().circle_filled(c, radius + 13.0, t.panel_bg);
            ui.painter().circle_stroke(c, radius, Stroke::new(2.0, t.separator));
            ui.painter().circle_stroke(c, radius * 0.68, Stroke::new(1.0, t.separator));
            let angle = rotation.to_radians() as f32;
            let handle = pos2(c.x + angle.cos() * radius, c.y + angle.sin() * radius);
            ui.painter().line_segment([c, handle], Stroke::new(2.0, t.accent));
            ui.painter().circle_filled(handle, 7.0, t.accent);
            ui.painter().text(c, Align2::CENTER_CENTER, format!("{rotation:.1}°"), Tokens::semibold(15.0), t.text);
            ui.painter().text(pos2(c.x, pad.max.y - 8.0), Align2::CENTER_BOTTOM, "拖动圆盘以旋转图层", Tokens::ui(9.5), t.text_dim);
        } else {
            ui.painter().text(pad.center(),Align2::CENTER_CENTER,match mode.as_str(){"scale"=>"拖动此处以放大或缩小","tilt_x"|"tilt_y"=>"拖动此处以调整倾斜",_=>"滑动此处以移动图层"},Tokens::ui(10.0),t.text_dim);
        }
        if drag.dragged() {
            let d=ctx.input(|i|i.pointer.delta());
            match mode.as_str() {
                "rotate"=>{
                    if let Some(pointer) = ctx.input(|i| i.pointer.interact_pos()) {
                        let c = pad.center();
                        rotation = (pointer.y - c.y).atan2(pointer.x - c.x).to_degrees() as f64;
                    } else {
                        rotation += d.x as f64 * 0.55;
                    }
                    invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/rotation","value":rotation,"merge":"am-motion-rotate"}));
                }
                "scale"=>{let k=(d.x-d.y) as f64*0.35;scale[0]+=k;if linked{scale[1]+=k;}else{scale[1]-=d.y as f64*0.35;}invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/scale","value":scale,"merge":"am-motion-scale"}));}
                "tilt_x"=>{tilt_x-=d.y as f64*0.55;invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/rotationX","value":tilt_x,"merge":"am-motion-tilt-x"}));}
                "tilt_y"=>{tilt_y+=d.x as f64*0.55;invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/rotationY","value":tilt_y,"merge":"am-motion-tilt-y"}));}
                _=>{position[0]+=d.x as f64;position[1]-=d.y as f64;if separate{invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/positionX","value":position[0],"merge":"am-motion-x"}));invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/positionY","value":position[1],"merge":"am-motion-y"}));}else{invoke(app,&ctx,"prop.set",json!({"layer":layer_id,"path":"transform/position","value":position,"merge":"am-motion-position"}));}}
            }
        }
    }

    // Match the original Ae layout: one native Puppet Pin shortcut, not four mode buttons.
    let effect_w = 76.0;
    let physics_w = 58.0;
    let geo_w = 70.0;
    let physics_x = footer.max.x - effect_w - geo_w - physics_w - 21.0;
    let geo_x = physics_x + physics_w + 5.0;
    let puppet_rect = Rect::from_min_size(
        pos2(footer.min.x + 7.0, footer.min.y + 5.0),
        vec2((physics_x - footer.min.x - 11.0).max(72.0), 32.0),
    );
    let puppet_response = ui.put(
        puppet_rect,
        egui::Button::new(if app.ui.tool == Tool::Puppet { "● 木偶控点" } else { "木偶控点" })
            .min_size(puppet_rect.size()),
    ).on_hover_text("木偶控点：单击添加控点，拖动控点调整图层变形");
    app.auto.add_response("am.motion.puppet", &puppet_response, "木偶控点工具");
    if puppet_response.clicked() {
        if app.ui.tool == Tool::Puppet {
            app.ui.tool = Tool::Selection;
            app.ui.status = "已退出木偶控点工具。".into();
        } else {
            app.ui.tool = Tool::Puppet;
            app.ui.status = "已启用木偶控点：请在预览画面中点击添加控点，拖动控点调整变形。".into();
        }
    }
    let physics_rect = Rect::from_min_size(pos2(physics_x, footer.min.y + 5.0), vec2(physics_w, 32.0));
    let physics = ui.put(physics_rect, egui::Button::new("物理模拟"));
    app.auto.add_response("am.motion.newton.open", &physics, "打开 Newton 物理模拟");
    if physics.clicked() {
        newton_open = true;
        ctx.data_mut(|d| d.insert_temp(Id::new("am-newton-window-open"), true));
    }
    let geo_rect = Rect::from_min_size(pos2(geo_x, footer.min.y + 5.0), vec2(geo_w, 32.0));
    let geo = ui.put(geo_rect, egui::Button::new("3D 跟踪"));
    app.auto.add_response("am.motion.geotracker.open", &geo, "打开 GeoTracker 三维物体跟踪");
    if geo.clicked() {
        geotracker_open = true;
        ctx.data_mut(|d| d.insert_temp(Id::new("am-geotracker-window-open"), true));
    }
    let effect_rect = Rect::from_min_size(pos2(footer.max.x - effect_w - 5.0, footer.min.y + 5.0), vec2(effect_w, 32.0));
    let effect = ui.put(effect_rect, egui::Button::new("＋ 效果"));
    app.auto.add_response("am.motion.effects.open", &effect, "打开效果浏览器");
    if effect.clicked() {
        section = "effects".into();
        ctx.data_mut(|d| d.insert_temp(Id::new(AM_MOTION_TAB_ID), section));
        am_open_effect_browser(&ctx, Some(layer_id));
    }
    if newton_open {
        am_newton_workspace(app, ui, layer_id, &mut newton_open);
    }
    if geotracker_open {
        am_geotracker_workspace(app, ui, layer_id, &mut geotracker_open);
    }
    ctx.data_mut(|d| d.insert_temp(Id::new("am-newton-window-open"), newton_open));
    ctx.data_mut(|d| d.insert_temp(Id::new("am-geotracker-window-open"), geotracker_open));
}
'''

def replace_function(source: str) -> str:
    start = source.find("fn am_motion_editor(")
    end = source.find("\nfn tool_drawer(", start)
    if start < 0 or end < 0:
        raise SystemExit("Could not locate generated AM motion editor.")
    return source[:start] + WORKSPACE.strip() + "\n" + source[end:]


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    path = root / "crates/ui-egui/src/am_editor.rs"
    if not path.is_file():
        raise SystemExit("Generated AM editor source does not exist.")
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        print("AM single motion workspace already installed.")
        return
    source = replace_function(source)
    title_line = '    p.text(pos2(header.min.x + 10.0, header.center().y), Align2::LEFT_CENTER, title, Tokens::semibold(11.0), t.text);'
    title_expr = '    let title = if kind == "motion" && ui.ctx().data(|d| d.get_temp::<String>(Id::new(AM_MOTION_TAB_ID))).as_deref() == Some("effects") { "效果参数" } else { title };\n' + title_line
    if title_line in source and title_expr not in source:
        source = source.replace(title_line, title_expr, 1)
    source = source.replace('        "motion" => "移动与效果",', '        "motion" => "移动与变换",', 1)
    source = source.replace('    if kind != "add" {', '    if kind != "add" && kind != "motion" {', 1)
    old_height = '''        if kind == "motion" {
            (rect.height() * 0.74).clamp(340.0, 680.0).min(rect.height() * 0.84)
        } else if kind == "keyframes" {'''
    new_height = '''        if kind == "motion" {
            (rect.height() * 0.54).clamp(220.0, 420.0).min(timeline_rect.height().max(0.0))
        } else if kind == "keyframes" {'''
    if old_height in source:
        source = source.replace(old_height, new_height, 1)
    elif new_height not in source:
        # The two-stage effect editor inserts dedicated compact/expanded branches
        # before the AM motion sheet. Match the resulting else-if form as well.
        current_height = '''        } else if kind == "motion" {
            (rect.height() * 0.74).clamp(340.0, 680.0).min(rect.height() * 0.84)
        } else if kind == "keyframes" {'''
        updated_height = '''        } else if kind == "motion" {
            (rect.height() * 0.54).clamp(220.0, 420.0).min(timeline_rect.height().max(0.0))
        } else if kind == "keyframes" {'''
        if current_height in source:
            source = source.replace(current_height, updated_height, 1)
        else:
            sheet_start = source.find("let sheet_h =")
            sheet_end = source.find("let slide_progress =", sheet_start)
            sheet = source[sheet_start:sheet_end] if sheet_start >= 0 and sheet_end > sheet_start else ""
            if 'kind == "motion"' not in sheet or "timeline_rect.height().max(0.0)" not in sheet:
                raise SystemExit("Could not size the AM motion sheet while preserving compact/expanded effect heights.")
    required = (
        MARKER, 'Sense::drag()', '"滑动此处以移动图层"', 'PanelKind::EffectControls',
        'EFFECTCRAFT_AM_NEWTON_MOBILE_EDITOR_V1', 'newton.solve', 'am.motion.newton.open',
        '物理模拟', '连接相邻选中图层', '弹性 / 反弹', 'layerMap', 'framesPerSecond',
        'EFFECTCRAFT_AM_GEOTRACKER_MOBILE_EDITOR_V1', 'am_geotracker_workspace',
        'let selected_points: usize = candidates.iter()',
        '求解并写入 3D 关键帧',
        '"modelPoints":am_geo_face_points',
        'am_geo_face_points', 'count.div_ceil(columns)', 'default_face',
        'geotracker.solveFromMotionTrackers', 'track.new', 'track.analyze',
        'cameraIntrinsics', 'modelPoints', '三维姿态解算', '3D 跟踪',
        '碰撞半高', '刚体密度 / 质量', '持续水平力', '持续垂直力', '初始角速度',
        '传感器（只检测接触，不产生物理推开）', 'A 锚点 X', 'B 锚点 Y', '启用关节角度 / 位移限制',
        '动态刚体', '运动学刚体', '首层静态、其余动态', 'angularVelocity', 'torque', 'sensor', 'restLength',
        'am_open_effect_browser(&ctx, Some(layer_id))', '"keys.toggleTransform"',
        '"keys.setSegmentCurve"', '"keys.velocity"',
        '"loop_cycle"', '"loop_pingpong"', '"bounce"',
        'Tool::Puppet', 'am.motion.puppet', '木偶控点：单击添加控点',
        'if app.ui.tool == Tool::Puppet {', 'app.ui.tool = Tool::Selection;',
    )
    # keys.velocity is wired through the native curve influence sliders.
    missing = [x for x in required if x not in source]
    if missing:
        raise SystemExit("AM workspace verification failed: " + "; ".join(missing))
    path.write_text(source, encoding="utf-8")
    print("Installed one AM transform sheet with left keyframe/curve rail, centre touch area, right transform rail and bottom-right Effects button.")


if __name__ == "__main__":
    main()
