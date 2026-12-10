#!/usr/bin/env python3
"""Stage and wire Ae's C++ parameter controller into the existing Android hot-number widget.

The painted control geometry and visible UI are intentionally unchanged. Desktop and web
frontends retain their existing implementation while Android delegates numeric state and
gesture handling to the C++ core.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path


IMPORT_MARKER = "EFFECTCRAFT_ANDROID_CPP_PARAMETER_IMPORT_V1"
STATE_MARKER = "EFFECTCRAFT_ANDROID_CPP_PARAMETER_STATE_V1"
TYPED_MARKER = "EFFECTCRAFT_ANDROID_CPP_PARAMETER_TYPED_V1"
DRAG_MARKER = "EFFECTCRAFT_ANDROID_CPP_PARAMETER_DRAG_V1"
SLIDER_MARKER = "EFFECTCRAFT_ANDROID_CPP_PARAMETER_SLIDER_V1"
DEPENDENCY = 'ae-cpp-parameter-bridge = { path = "../../native-cpp/rust-bridge" }'


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source anchor, found {count}")
    return source.replace(old, new, 1)


def stage_native_sources(build_assets: Path, effectcraft: Path) -> None:
    source = build_assets / "native-cpp"
    target = effectcraft / "native-cpp"
    if not (source / "rust-bridge/Cargo.toml").is_file():
        raise SystemExit(f"C++ parameter bridge source is missing: {source}")
    shutil.copytree(
        source,
        target,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("build", "build-*", "*.o", "*.a", "*.so", "*.dylib"),
    )


def patch_workspace(effectcraft: Path) -> None:
    root_manifest = effectcraft / "Cargo.toml"
    source = root_manifest.read_text(encoding="utf-8")
    member = "native-cpp/rust-bridge"
    if member not in source:
        import re
        match = re.search(r"(?m)^members\s*=\s*\[([^\]]*)\]", source)
        if match is None:
            raise SystemExit("Could not locate the EffectCraft Cargo workspace members list.")
        body = match.group(1).rstrip()
        separator = "" if not body or body.endswith(",") else ","
        updated_body = body + separator + f' "{member}"'
        source = source[:match.start(1)] + updated_body + source[match.end(1):]
        root_manifest.write_text(source, encoding="utf-8")

    bridge_manifest = effectcraft / "native-cpp/rust-bridge/Cargo.toml"
    bridge_source = bridge_manifest.read_text(encoding="utf-8")
    if "[workspace]" in bridge_source:
        bridge_source = bridge_source.replace("[workspace]\n\n", "", 1)
        if "[workspace]" in bridge_source:
            raise SystemExit("The C++ bridge crate still declares a nested Cargo workspace.")
        bridge_manifest.write_text(bridge_source, encoding="utf-8")


def patch_manifest(effectcraft: Path) -> None:
    manifest = effectcraft / "crates/ui-egui/Cargo.toml"
    source = manifest.read_text(encoding="utf-8")
    android_table = '[target.\'cfg(target_os = "android")\'.dependencies]'
    bridge_marker = "# EFFECTCRAFT_ANDROID_CPP_PARAMETER_BRIDGE_V1"

    if DEPENDENCY not in source:
        if source.count(android_table) > 1:
            raise SystemExit(
                "The Android target dependencies table already appears more than once; "
                "refusing to create or preserve an ambiguous Cargo manifest."
            )
        if android_table in source:
            # Several Android integration patches share this target table (JNI,
            # SAF and the C++ bridge). Add the bridge dependency to the existing
            # table rather than appending a duplicate TOML table header.
            anchor = android_table + "\n"
            if source.count(anchor) != 1:
                raise SystemExit("Could not locate the single existing Android target dependency table.")
            source = source.replace(
                anchor,
                anchor + bridge_marker + "\n" + DEPENDENCY + "\n",
                1,
            )
        else:
            source = source.rstrip() + (
                "\n\n" + bridge_marker + "\n"
                + android_table + "\n"
                + DEPENDENCY + "\n"
            )

    if source.count(android_table) != 1:
        raise SystemExit("Expected exactly one Android target dependencies table after C++ integration.")
    if source.count(DEPENDENCY) != 1:
        raise SystemExit("Expected exactly one C++ parameter bridge dependency after integration.")
    manifest.write_text(source.rstrip() + "\n", encoding="utf-8")


def patch_widgets(effectcraft: Path) -> None:
    widgets_path = effectcraft / "crates/ui-egui/src/widgets.rs"
    source = widgets_path.read_text(encoding="utf-8")

    if IMPORT_MARKER not in source:
        anchor = "use effectcraft_project::ParamUi;\n"
        imports = """use effectcraft_project::ParamUi;

// EFFECTCRAFT_ANDROID_CPP_PARAMETER_IMPORT_V1
#[cfg(target_os = "android")]
use ae_cpp_parameter_bridge::{
    Adjustment as CppParameterAdjustment,
    GestureToken as CppGestureToken,
    Parameter as CppParameter,
    ParameterConfig as CppParameterConfig,
};
#[cfg(target_os = "android")]
use std::sync::{Arc, Mutex};
"""
        source = replace_once(source, anchor, imports, "Android C++ parameter imports")

    helper_anchor = """pub struct HotSpec<'a> {
    pub speed: f64,
    pub range: (f64, f64),
    pub decimals: usize,
    pub suffix: &'a str,
}
"""
    helper_code = helper_anchor + r"""

// EFFECTCRAFT_ANDROID_CPP_PARAMETER_STATE_V1
#[cfg(target_os = "android")]
struct CppParameterWidgetState {
    parameter: CppParameter,
    gesture: Option<CppGestureToken>,
}

#[cfg(target_os = "android")]
type CppParameterWidgetHandle = Arc<Mutex<CppParameterWidgetState>>;

#[cfg(target_os = "android")]
fn cpp_parameter_state(
    ui: &mut Ui,
    id: egui::Id,
    value: f64,
    spec: &HotSpec<'_>,
) -> Option<CppParameterWidgetHandle> {
    if !value.is_finite()
        || !valid_numeric_range(spec.range)
        || !spec.speed.is_finite()
        || spec.speed < 0.0
    {
        return None;
    }

    let state_id = id.with("ae-cpp-parameter-controller");
    let existing = ui.data(|data| data.get_temp::<CppParameterWidgetHandle>(state_id));
    let state = match existing {
        Some(existing) => {
            let matches = existing.lock().ok().is_some_and(|state| {
                state.parameter.matches_schema(
                    spec.range.0,
                    spec.range.1,
                    0.0,
                    spec.speed,
                    spec.speed,
                    100.0,
                )
            });
            if matches {
                existing
            } else {
                let config = CppParameterConfig {
                    stable_id: format!("ae-hot-parameter-{id:?}"),
                    minimum: spec.range.0,
                    maximum: spec.range.1,
                    initial: value,
                    step: 0.0,
                    horizontal_units_per_pixel: spec.speed,
                    wheel_units_per_tick: spec.speed,
                    fallback_steps_per_range: 100.0,
                };
                let parameter = CppParameter::new(&config).ok()?;
                Arc::new(Mutex::new(CppParameterWidgetState {
                    parameter,
                    gesture: None,
                }))
            }
        }
        None => {
            let config = CppParameterConfig {
                stable_id: format!("ae-hot-parameter-{id:?}"),
                minimum: spec.range.0,
                maximum: spec.range.1,
                initial: value,
                step: 0.0,
                horizontal_units_per_pixel: spec.speed,
                wheel_units_per_tick: spec.speed,
                fallback_steps_per_range: 100.0,
            };
            let parameter = CppParameter::new(&config).ok()?;
            Arc::new(Mutex::new(CppParameterWidgetState {
                parameter,
                gesture: None,
            }))
        }
    };

    // Undo/redo, preset loading and project changes can update the value from outside the
    // widget. Synchronize those changes only when no live pointer gesture owns the value.
    {
        let mut guard = state.lock().ok()?;
        if guard.gesture.is_none() {
            let snapshot = guard.parameter.snapshot().ok()?;
            if snapshot.value != value {
                guard.parameter.set_external_value(value).ok()?;
            }
        }
    }
    ui.data_mut(|data| data.insert_temp(state_id, state.clone()));
    Some(state)
}

#[cfg(target_os = "android")]
fn cpp_parameter_text_value(
    state: &CppParameterWidgetHandle,
    text: &str,
) -> Option<f64> {
    let mut guard = state.lock().ok()?;
    if let Some(token) = guard.gesture.take() {
        let _ = guard.parameter.cancel_gesture(token);
    }
    let token = guard.parameter.begin_gesture().ok()?;
    guard.gesture = Some(token);
    if guard.parameter.adjust(
        token,
        &CppParameterAdjustment::TextInput(text.to_owned()),
    ).is_err() {
        let _ = guard.parameter.cancel_gesture(token);
        guard.gesture = None;
        return None;
    }
    if guard.parameter.commit_gesture(token).is_err() {
        let _ = guard.parameter.cancel_gesture(token);
        guard.gesture = None;
        return None;
    }
    guard.gesture = None;
    guard.parameter.snapshot().ok().map(|snapshot| snapshot.value)
}

#[cfg(target_os = "android")]
fn cpp_parameter_drag_value(
    state: &CppParameterWidgetHandle,
    pointer_delta_x: f64,
    multiplier: f64,
    drag_started: bool,
    dragging: bool,
    drag_stopped: bool,
) -> Option<f64> {
    let mut guard = state.lock().ok()?;

    // A panel/effect/layer can be replaced while a finger is down. If this widget is
    // no longer receiving an active drag, cancel the stale gesture before syncing state.
    if !dragging && !drag_started && !drag_stopped {
        if let Some(token) = guard.gesture.take() {
            let _ = guard.parameter.cancel_gesture(token);
        }
    }

    if drag_started || (dragging && guard.gesture.is_none()) {
        guard.gesture = guard.parameter.begin_gesture().ok();
    }

    let mut changed = None;
    if dragging {
        if let Some(token) = guard.gesture {
            let before = guard.parameter.snapshot().ok()?.value;
            if guard.parameter.adjust(
                token,
                &CppParameterAdjustment::HorizontalDrag {
                    delta_pixels: pointer_delta_x,
                    multiplier,
                },
            ).is_ok() {
                let after = guard.parameter.snapshot().ok()?.value;
                if after != before {
                    changed = Some(after);
                }
            }
        }
    }

    if drag_stopped {
        if let Some(token) = guard.gesture.take() {
            let _ = guard.parameter.commit_gesture(token);
        }
    }
    changed
}

#[cfg(target_os = "android")]
fn cpp_parameter_slider_value(
    state: &CppParameterWidgetHandle,
    candidate: f64,
    gesture_started: bool,
    dragging: bool,
    gesture_stopped: bool,
) -> Option<f64> {
    if !candidate.is_finite() {
        return None;
    }
    let mut guard = state.lock().ok()?;

    if !dragging && !gesture_started && !gesture_stopped {
        if let Some(token) = guard.gesture.take() {
            let _ = guard.parameter.cancel_gesture(token);
        }
        return None;
    }

    if gesture_started || (dragging && guard.gesture.is_none()) {
        guard.gesture = guard.parameter.begin_gesture().ok();
    }

    let mut changed = None;
    if dragging {
        if let Some(token) = guard.gesture {
            let before = guard.parameter.snapshot().ok()?.value;
            if guard.parameter.adjust(
                token,
                &CppParameterAdjustment::AbsoluteValue { value: candidate },
            ).is_ok() {
                let after = guard.parameter.snapshot().ok()?.value;
                if after != before {
                    changed = Some(after);
                }
            }
        }
    }

    if gesture_stopped {
        if let Some(token) = guard.gesture.take() {
            let _ = guard.parameter.commit_gesture(token);
        }
    }
    changed
}

// EFFECTCRAFT_ANDROID_CPP_PARAMETER_SLIDER_V1
#[cfg(target_os = "android")]
pub fn cpp_parameter_slider_at(
    ui: &mut Ui,
    parameter_id: egui::Id,
    current_value: f64,
    parameter_range: (f64, f64),
    slider_range: (f64, f64),
    speed: f64,
    fraction: f64,
    gesture_started: bool,
    dragging: bool,
    gesture_stopped: bool,
) -> Option<f64> {
    if !valid_numeric_range(parameter_range)
        || !valid_numeric_range(slider_range)
        || slider_range.0 == slider_range.1
        || !fraction.is_finite()
    {
        return None;
    }
    let spec = HotSpec {
        speed,
        range: parameter_range,
        decimals: 0,
        suffix: "",
    };
    let state = cpp_parameter_state(ui, parameter_id, current_value, &spec)?;
    let fraction = fraction.clamp(0.0, 1.0);
    let candidate = slider_range.0 + (slider_range.1 - slider_range.0) * fraction;
    cpp_parameter_slider_value(
        &state,
        candidate,
        gesture_started,
        dragging,
        gesture_stopped,
    )
}

#[cfg(target_os = "android")]
fn cpp_parameter_step_value(
    state: &CppParameterWidgetHandle,
    direction: f64,
) -> Option<f64> {
    if !direction.is_finite() || direction == 0.0 {
        return None;
    }
    let mut guard = state.lock().ok()?;
    if let Some(previous) = guard.gesture.take() {
        let _ = guard.parameter.cancel_gesture(previous);
    }
    let token = guard.parameter.begin_gesture().ok()?;
    if guard.parameter.adjust(
        token,
        &CppParameterAdjustment::Step {
            steps: direction,
            multiplier: 1.0,
        },
    ).is_err() {
        let _ = guard.parameter.cancel_gesture(token);
        return None;
    }
    let before = guard.parameter.snapshot().ok()?.value;
    if guard.parameter.commit_gesture(token).is_err() {
        let _ = guard.parameter.cancel_gesture(token);
        return None;
    }
    let after = guard.parameter.snapshot().ok()?.value;
    (after != before).then_some(after)
}

// EFFECTCRAFT_ANDROID_CPP_PARAMETER_STEPPER_V1
#[cfg(target_os = "android")]
pub fn cpp_parameter_step_at(
    ui: &mut Ui,
    parameter_id: egui::Id,
    current_value: f64,
    parameter_range: (f64, f64),
    speed: f64,
    direction: f64,
) -> Option<f64> {
    if !valid_numeric_range(parameter_range)
        || parameter_range.0 == parameter_range.1
        || !direction.is_finite()
        || direction == 0.0
    {
        return None;
    }
    let spec = HotSpec {
        speed,
        range: parameter_range,
        decimals: 0,
        suffix: "",
    };
    let state = cpp_parameter_state(ui, parameter_id, current_value, &spec)?;
    cpp_parameter_step_value(&state, direction)
}
"""
    if STATE_MARKER not in source:
        source = replace_once(source, helper_anchor, helper_code, "Android C++ parameter state helpers")

    typed_old = """            if !ui.input(|i| i.key_pressed(egui::Key::Escape))
                && let Ok(v) = txt.parse::<f64>()
                && let Some(safe_value) = scrub_candidate(v, 0.0, 0.0, 1.0, range)
            {
                out = Some(safe_value);
            }"""
    typed_new = """            // EFFECTCRAFT_ANDROID_CPP_PARAMETER_TYPED_V1
            if !ui.input(|i| i.key_pressed(egui::Key::Escape))
                && let Ok(v) = txt.parse::<f64>()
                && v.is_finite()
            {
                #[cfg(target_os = "android")]
                {
                    out = match cpp_state.as_ref() {
                        Some(state) => cpp_parameter_text_value(state, &txt),
                        None => scrub_candidate(v, 0.0, 0.0, 1.0, range),
                    };
                }
                #[cfg(not(target_os = "android"))]
                {
                    out = scrub_candidate(v, 0.0, 0.0, 1.0, range);
                }
            }"""
    if TYPED_MARKER not in source:
        source = replace_once(source, typed_old, typed_new, "C++ typed parameter bridge")

    function_anchor = """    let HotSpec { speed, range, decimals, suffix } = *spec;
    let editing_id = id.with("editing");"""
    function_new = """    let HotSpec { speed, range, decimals, suffix } = *spec;
    #[cfg(target_os = "android")]
    let cpp_state = cpp_parameter_state(ui, id, value, spec);
    let editing_id = id.with("editing");"""
    if "let cpp_state = cpp_parameter_state(ui, id, value, spec);" not in source:
        source = replace_once(source, function_anchor, function_new, "C++ parameter state lookup")

    drag_old = """    if resp.dragged() {
        // EFFECTCRAFT_POINTER_DELTA_SCRUB_V1: consume only this frame's pointer delta.
        // The text value is updated after every frame, so total_drag_delta would be added
        // repeatedly and accelerate/overshoot the value during a long touch drag.
        let dx = ui.input(|i| i.pointer.delta().x as f64);
        let mult = ui.input(|i| {
            if i.modifiers.shift {
                10.0
            } else if i.modifiers.command && !proportional_scrub(i.modifiers) {
                0.1
            } else {
                1.0
            }
        });
        if let Some(nv) = scrub_candidate(value, dx, speed, mult, range) {
            if (nv - value).abs() > f64::EPSILON {
                out = Some(nv);
            }
        }
    }"""
    drag_new = """    // EFFECTCRAFT_ANDROID_CPP_PARAMETER_DRAG_V1
    let dx = ui.input(|i| i.pointer.delta().x as f64);
    let mult = ui.input(|i| {
        if i.modifiers.shift {
            10.0
        } else if i.modifiers.command && !proportional_scrub(i.modifiers) {
            0.1
        } else {
            1.0
        }
    });
    #[cfg(target_os = "android")]
    {
        if let Some(state) = cpp_state.as_ref() {
            out = cpp_parameter_drag_value(
                state, dx, mult, resp.drag_started(), resp.dragged(), resp.drag_stopped(),
            );
        } else if resp.dragged() {
            out = scrub_candidate(value, dx, speed, mult, range)
                .filter(|candidate| (candidate - value).abs() > f64::EPSILON);
        }
    }
    #[cfg(not(target_os = "android"))]
    {
        if resp.dragged() {
            out = scrub_candidate(value, dx, speed, mult, range)
                .filter(|candidate| (candidate - value).abs() > f64::EPSILON);
        }
    }"""
    if DRAG_MARKER not in source:
        source = replace_once(source, drag_old, drag_new, "C++ incremental parameter drag")
    else:
        # Some upstream revisions already contain this marker but retain an older
        # cumulative-delta implementation. A marker alone is not proof of correctness.
        marker_text = f"// {DRAG_MARKER}"
        if source.count(marker_text) != 1:
            raise SystemExit("Expected exactly one Android C++ parameter drag block.")
        marker_at = source.find(marker_text)
        block_start = source.rfind("\n", 0, marker_at) + 1
        click_anchor = "    if resp.clicked() {"
        block_end = source.find(click_anchor, marker_at)
        if block_end < 0:
            raise SystemExit("Could not locate the end of the hot-number drag block.")
        existing_drag = source[block_start:block_end]
        if (
            "let dx = ui.input(|i| i.pointer.delta().x as f64);" not in existing_drag
            or "resp.drag_started(), resp.dragged(), resp.drag_stopped()" not in existing_drag
            or "scrub_candidate(value, dx, speed, mult, range)" not in existing_drag
        ):
            source = source[:block_start] + drag_new + "\n" + source[block_end:]

    required = (
        IMPORT_MARKER,
        STATE_MARKER,
        TYPED_MARKER,
        DRAG_MARKER,
        "cpp_parameter_state(ui, id, value, spec)",
        "cpp_parameter_text_value(state, &txt)",
        "let dx = ui.input(|i| i.pointer.delta().x as f64);",
        "scrub_candidate(value, dx, speed, mult, range)",
        "resp.drag_started(), resp.dragged(), resp.drag_stopped()",
        SLIDER_MARKER,
        "pub fn cpp_parameter_slider_at(",
        "CppParameterAdjustment::AbsoluteValue { value: candidate }",
        "cpp_parameter_step_value(",
        "CppParameterAdjustment::Step",
        "pub fn cpp_parameter_step_at(",
    )
    missing = [marker for marker in required if marker not in source]
    if missing:
        raise SystemExit("C++ parameter UI integration incomplete: " + "; ".join(missing))

    widgets_path.write_text(source, encoding="utf-8")


def patch_slider_rows(effectcraft: Path) -> None:
    rows_path = effectcraft / "crates/ui-egui/src/panels/effect_controls/rows.rs"
    source = rows_path.read_text(encoding="utf-8")
    if SLIDER_MARKER in source:
        # Validate the exact fields emitted by new_pointer above. The bridge receives
        # the hard parameter bounds and the softer slider bounds as a tuple; there is
        # intentionally no local variable named "slider_range".
        required = (
            "widgets::cpp_parameter_slider_at(",
            "egui::Id::unique((\"ec-v\", uid))",
            "(_min, _max)",
            "(slider_min, slider_max)",
            "sresp.drag_started() || sresp.clicked()",
            "sresp.dragged() || sresp.clicked()",
            "sresp.drag_stopped() || sresp.clicked()",
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise SystemExit("C++ parameter slider marker exists but integration is incomplete: " + "; ".join(missing))
        return

    old_head = """    let ParamUi::Slider { slider_min, slider_max, decimals, .. } = prop.ui else { return };"""
    new_head = """    // EFFECTCRAFT_ANDROID_CPP_PARAMETER_SLIDER_V1
    let ParamUi::Slider { min: _min, max: _max, slider_min, slider_max, decimals, .. } = prop.ui else { return };"""
    source = replace_once(source, old_head, new_head, "C++ shared parameter slider schema")

    old_pointer = """    if (sresp.dragged() || sresp.clicked())
        && let Some(pt) = sresp.interact_pointer_pos()
        && pt.x.is_finite()
        && tr.width().is_finite()
        && tr.width() > 0.0
    {
        let f = ((pt.x - tr.min.x) / tr.width()).clamp(0.0, 1.0) as f64;
        let candidate = slider_min + slider_span * f;
        if candidate.is_finite() {
            // A complete finger drag is one undo step; a later drag starts a new step.
            let merge = gesture_key(ui, sresp.id, sresp.drag_started() || sresp.clicked());
            actions.push((
                "prop.set".into(),
                json!({"layer": layer.id.0, "prop": uid, "value": candidate, "merge": merge}),
            ));
        }
    }"""
    new_pointer = """    if (sresp.dragged() || sresp.clicked())
        && let Some(pt) = sresp.interact_pointer_pos()
        && pt.x.is_finite()
        && tr.width().is_finite()
        && tr.width() > 0.0
    {
        let f = ((pt.x - tr.min.x) / tr.width()).clamp(0.0, 1.0) as f64;
        let slider_candidate = slider_min + slider_span * f;
        #[cfg(target_os = "android")]
        let candidate = widgets::cpp_parameter_slider_at(
            ui,
            egui::Id::unique(("ec-v", uid)),
            v,
            (_min, _max),
            (slider_min, slider_max),
            widgets::slider_scrub_speed(&prop.ui),
            f,
            sresp.drag_started() || sresp.clicked(),
            sresp.dragged() || sresp.clicked(),
            sresp.drag_stopped() || sresp.clicked(),
        ).unwrap_or_else(|| {
            if _min.is_finite() && _max.is_finite() && _min <= _max && slider_candidate.is_finite() {
                slider_candidate.clamp(_min, _max)
            } else {
                v
            }
        });
        #[cfg(not(target_os = "android"))]
        let candidate = slider_candidate;
        if candidate.is_finite() {
            // Preserve the existing command and undo merge semantics; the C++ state machine
            // validates the parameter value before this command is sent to the project engine.
            let merge = gesture_key(ui, sresp.id, sresp.drag_started() || sresp.clicked());
            actions.push((
                "prop.set".into(),
                json!({"layer": layer.id.0, "prop": uid, "value": candidate, "merge": merge}),
            ));
        }
    }"""
    source = replace_once(source, old_pointer, new_pointer, "C++ shared parameter slider adjustment")

    required = (
        SLIDER_MARKER,
        "ParamUi::Slider { min: _min, max: _max, slider_min, slider_max, decimals, .. }",
        "widgets::cpp_parameter_slider_at(",
        "egui::Id::unique((\"ec-v\", uid))",
        "sresp.drag_started() || sresp.clicked()",
        "sresp.dragged() || sresp.clicked()",
        "sresp.drag_stopped() || sresp.clicked()",
    )
    missing = [item for item in required if item not in source]
    if missing:
        raise SystemExit("Android C++ slider integration incomplete: " + "; ".join(missing))
    rows_path.write_text(source, encoding="utf-8")


def patch_scalar_steppers(effectcraft: Path) -> None:
    rows_path = effectcraft / "crates/ui-egui/src/panels/effect_controls/rows.rs"
    source = rows_path.read_text(encoding="utf-8")
    marker = "EFFECTCRAFT_ANDROID_CPP_PARAMETER_STEPPER_V1"
    if marker in source:
        required = (
            "widgets::cpp_parameter_step_at(",
            "effectControls.prop.{uid}.decrement",
            "effectControls.prop.{uid}.increment",
            'egui::Button::new("−")',
            'egui::Button::new("+")',
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise SystemExit("C++ parameter stepper marker exists but is incomplete: " + "; ".join(missing))
        return

    old_hot = """    let (vr, nv, _) = widgets::hot_number_at(
        ui,
        pos2(vx, cy - 9.0),
        egui::Id::unique(("ec-v", uid)),
        *v,
        &widgets::HotSpec { speed, range: (min, max), decimals: dec.max(if dec == 0 { 0 } else { 1 }), suffix },
        &cx.value_tokens(),
    );"""
    new_hot = """    let value_id = egui::Id::unique(("ec-v", uid));
    let (vr, nv, _) = widgets::hot_number_at(
        ui,
        pos2(vx, cy - 9.0),
        value_id,
        *v,
        &widgets::HotSpec { speed, range: (min, max), decimals: dec.max(if dec == 0 { 0 } else { 1 }), suffix },
        &cx.value_tokens(),
    );"""
    if old_hot not in source:
        raise SystemExit("Could not locate the scalar hot-number field for the increment/decrement controls.")
    source = source.replace(old_hot, new_hot, 1)

    value_anchor = """    app.auto.add(&format!("effectControls.prop.{uid}.value"), vr, &prop.name);
    if let Some(nv) = nv {"""
    stepper_code = """    app.auto.add(&format!("effectControls.prop.{uid}.value"), vr, &prop.name);
    // EFFECTCRAFT_ANDROID_CPP_PARAMETER_STEPPER_V1
    // Slider-backed effect values get explicit, accessible minus/plus controls. Both
    // directions use the same validated C++ state machine as drag, slider and text input.
    #[cfg(target_os = "android")]
    if matches!(prop.ui, ParamUi::Slider { .. }) && min.is_finite() && max.is_finite() && min < max {
        let button_width = 16.0;
        let button_gap = 2.0;
        let pair_width = button_width * 2.0 + button_gap;
        let row_left = ui.max_rect().min.x;
        let row_right = ui.max_rect().max.x;
        let right_position = vr.max.x + button_gap;
        let left_position = vr.min.x - button_gap - pair_width;
        let (button_x, fits) = if right_position + pair_width <= row_right {
            (right_position, true)
        } else if left_position >= row_left {
            (left_position, true)
        } else {
            (0.0, false)
        };
        if fits {
            let button_y = cy - 8.0;
            let minus_rect = Rect::from_min_size(pos2(button_x, button_y), vec2(button_width, 16.0));
            let plus_rect = Rect::from_min_size(
                pos2(button_x + button_width + button_gap, button_y),
                vec2(button_width, 16.0),
            );
            let minus_response = ui.put(
                minus_rect,
                egui::Button::new("−").min_size(vec2(button_width, 16.0)),
            ).on_hover_text("减少");
            let plus_response = ui.put(
                plus_rect,
                egui::Button::new("+").min_size(vec2(button_width, 16.0)),
            ).on_hover_text("增加");
            app.auto.add(
                &format!("effectControls.prop.{uid}.decrement"),
                minus_rect,
                &format!("减少{}", prop.name),
            );
            app.auto.add(
                &format!("effectControls.prop.{uid}.increment"),
                plus_rect,
                &format!("增加{}", prop.name),
            );
            if minus_response.clicked()
                && let Some(next) = widgets::cpp_parameter_step_at(ui, value_id, *v, (min, max), speed, -1.0)
            {
                cx.set(actions, json!(next));
            }
            if plus_response.clicked()
                && let Some(next) = widgets::cpp_parameter_step_at(ui, value_id, *v, (min, max), speed, 1.0)
            {
                cx.set(actions, json!(next));
            }
        }
    }
    if let Some(nv) = nv {"""
    if value_anchor not in source:
        throw new Error("Could not locate scalar value row insertion point.");
    source = source.replace(value_anchor, stepper_code, 1)

    const required = (
        marker,
        "let value_id = egui::Id::unique((\"ec-v\", uid));",
        "widgets::cpp_parameter_step_at(",
        'egui::Button::new("−")',
        'egui::Button::new("+")',
        "minus_response.clicked()",
        "plus_response.clicked()",
    )
    missing = [item for item in required if item not in source]
    if missing:
        raise SystemExit("Android C++ parameter increment/decrement controls incomplete: " + "; ".join(missing))
    rows_path.write_text(source, encoding="utf-8")


def main() -> None:
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    build_assets = Path(os.environ["BUILD_ASSETS_DIR"]).resolve()
    stage_native_sources(build_assets, effectcraft)
    patch_workspace(effectcraft)
    patch_manifest(effectcraft)
    patch_widgets(effectcraft)
    patch_slider_rows(effectcraft)
    patch_scalar_steppers(effectcraft)

    manifest = (effectcraft / "crates/ui-egui/Cargo.toml").read_text(encoding="utf-8")
    widgets = (effectcraft / "crates/ui-egui/src/widgets.rs").read_text(encoding="utf-8")
    if DEPENDENCY not in manifest:
        raise SystemExit("Android UI Cargo dependency on the C++ parameter controller is missing.")
    if DRAG_MARKER not in widgets or TYPED_MARKER not in widgets or SLIDER_MARKER not in widgets:
        raise SystemExit("Android hot-number editor is not connected to the C++ parameter controller.")
    rows = (effectcraft / "crates/ui-egui/src/panels/effect_controls/rows.rs").read_text(encoding="utf-8")
    if SLIDER_MARKER not in rows or "widgets::cpp_parameter_slider_at(" not in rows:
        raise SystemExit("Android effect slider is not connected to the shared C++ parameter controller.")
    if not (effectcraft / "native-cpp/rust-bridge/src/lib.rs").is_file():
        raise SystemExit("Staged Rust-to-C++ bridge is missing.")
    print("Android hot-number control is wired to the C++ parameter controller; desktop layout/controls remain unchanged.")


if __name__ == "__main__":
    main()
