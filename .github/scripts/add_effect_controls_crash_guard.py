#!/usr/bin/env python3
"""Keep Android editor panels safe; reuse the separately verified native runtime bundle."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_ANDROID_EFFECT_CONTROLS_GUARD_V1"
PANEL_DISPATCH_MARKER = "EFFECTCRAFT_ANDROID_PANEL_DISPATCH_CRASH_GUARD_V1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    return source.replace(old, new, 1)




def patch_hot_number_drag(source: str) -> str:
    """Patch the hot-number drag block without relying on the exact upstream body text."""
    signature = "pub fn hot_number_at("
    next_function = "\npub fn proportional_scrub("
    fn_start = source.find(signature)
    if fn_start < 0:
        raise SystemExit("Could not locate hot_number_at; refusing to skip parameter safety.")
    fn_end = source.find(next_function, fn_start)
    if fn_end < 0:
        raise SystemExit("Could not locate the end of hot_number_at; refusing a broad source edit.")
    body = source[fn_start:fn_end]
    pointer_delta = "let dx = ui.input(|i| i.pointer.delta().x as f64);"
    safe_apply = "scrub_candidate(value, dx, speed, mult, range)"
    if pointer_delta in body and safe_apply in body:
        return source

    drag_token = "if resp.dragged() {"
    click_token = "if resp.clicked() {"
    drag_start = body.find(drag_token)
    click_start = body.find(click_token, drag_start + len(drag_token)) if drag_start >= 0 else -1
    if drag_start < 0 or click_start < 0:
        excerpt = body[max(0, drag_start - 180):min(len(body), (click_start if click_start >= 0 else max(drag_start, 0)) + 320)]
        raise SystemExit(
            "hot_number_at drag block changed in an unknown way; refusing to weaken parameter guards. "
            + repr(excerpt)
        )

    line_start = body.rfind("\n", 0, drag_start) + 1
    indent = body[line_start:drag_start]
    close = body.rfind("}", drag_start, click_start)
    if close < 0 or body[close + 1:click_start].strip():
        raise SystemExit("Could not isolate the hot_number_at drag block safely.")
    new_block = (
        indent + "if resp.dragged() {\n"
        + indent + "    // EFFECTCRAFT_POINTER_DELTA_SCRUB_V1: consume only this frame's pointer delta.\n"
        + indent + "    // The value is refreshed after each frame; cumulative drag_delta would overshoot.\n"
        + indent + "    let dx = ui.input(|i| i.pointer.delta().x as f64);\n"
        + indent + "    let mult = ui.input(|i| {\n"
        + indent + "        if i.modifiers.shift {\n"
        + indent + "            10.0\n"
        + indent + "        } else if i.modifiers.command && !proportional_scrub(i.modifiers) {\n"
        + indent + "            0.1\n"
        + indent + "        } else {\n"
        + indent + "            1.0\n"
        + indent + "        }\n"
        + indent + "    });\n"
        + indent + "    if let Some(nv) = scrub_candidate(value, dx, speed, mult, range) {\n"
        + indent + "        if (nv - value).abs() > f64::EPSILON {\n"
        + indent + "            out = Some(nv);\n"
        + indent + "        }\n"
        + indent + "    }\n"
        + indent + "}\n"
    )
    absolute_start = fn_start + line_start
    absolute_end = fn_start + close + 1
    return source[:absolute_start] + new_block + source[absolute_end:]

def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    panels_path = root / "crates/ui-egui/src/panels.rs"
    source = panels_path.read_text(encoding="utf-8")

    if MARKER not in source:
        source = replace_once(
            source,
            "use egui::Rect;\n",
            "use egui::Rect;\nuse std::panic::{catch_unwind, AssertUnwindSafe};\n",
            "Effect Controls panic-guard import",
        )
        old = "        PanelKind::EffectControls => effect_controls::show(app, ui, rect),"
        new = '''        PanelKind::EffectControls => {
            // EFFECTCRAFT_ANDROID_EFFECT_CONTROLS_GUARD_V1
            // Applying an effect opens this panel immediately. A faulty custom control/editor
            // must not unwind through eframe and close the whole Android application.
            let shown = catch_unwind(AssertUnwindSafe(|| effect_controls::show(app, ui, rect)));
            if let Err(payload) = shown {
                let detail = payload
                    .downcast_ref::<String>()
                    .map(String::as_str)
                    .or_else(|| payload.downcast_ref::<&str>().copied())
                    .unwrap_or("unknown panic");
                log::error!("Effect Controls panel failed; keeping the effect and returning to Effects & Presets: {detail}");
                app.ui.status = "效果控件显示出错；已保留刚添加的效果，并返回效果列表。".to_string();
                app.show_panel(PanelKind::EffectsPresets);
            }
        },'''
        source = replace_once(source, old, new, "Effect Controls guarded dispatch")
        panels_path.write_text(source, encoding="utf-8")
        print("Added a panic boundary around the Effect Controls panel; a bad effect editor falls back to Effects & Presets.")
    else:
        print("Effect Controls panel crash guard is already installed.")

    # Isolate panics from every editor panel, not only Effect Controls.
    # This catches Rust unwinds at the panel boundary so a faulty panel does not close Ae.
    if PANEL_DISPATCH_MARKER not in source:
        if "use std::panic::{catch_unwind, AssertUnwindSafe};" not in source:
            source = replace_once(
                source,
                "use egui::Rect;\n",
                "use egui::Rect;\nuse std::panic::{catch_unwind, AssertUnwindSafe};\n",
                "panel dispatch panic-guard import",
            )
        show_signature = "pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, p: PanelKind, rect: Rect) {\n"
        show_start = source.find(show_signature)
        if show_start < 0:
            raise SystemExit("Could not find the main panel dispatcher for crash isolation.")
        match_start = source.find("    match p {\n", show_start)
        if match_start < 0:
            raise SystemExit("Could not find the panel match dispatch to guard.")
        end_anchor = "\n    }\n}\n\n/// The open ≡ panel menu"
        if source.count(end_anchor) != 1:
            raise SystemExit("Could not uniquely locate the end of the panel dispatcher.")
        source = source[:match_start] + "    // EFFECTCRAFT_ANDROID_PANEL_DISPATCH_CRASH_GUARD_V1\n    let panel_result = catch_unwind(AssertUnwindSafe(|| {\n" + source[match_start:]
        end_replacement = """
        }
    }));
    if let Err(payload) = panel_result {
        let detail = payload
            .downcast_ref::<String>()
            .map(String::as_str)
            .or_else(|| payload.downcast_ref::<&str>().copied())
            .unwrap_or("unknown panic");
        log::error!("Panel renderer panicked; keeping Ae alive and isolating the failed panel: {detail}");
        app.ui.status = "面板显示出现异常，已隔离本次错误；请重新打开该面板。".to_string();
        ui.label("面板显示异常，已阻止错误继续影响 Ae。请关闭并重新打开该面板。");
    }
}

/// The open ≡ panel menu"""
        source = source.replace(end_anchor, end_replacement, 1)
        panels_path.write_text(source, encoding="utf-8")
        print("Added a panic boundary around the complete panel dispatcher.")
    else:
        print("All-panel panic boundary is already installed.")

    # Parameter scrubbing bug: egui's drag_delta is cumulative from drag start.
    # Patch only the hot_number_at drag branch; reject unknown source shapes instead of
    # silently skipping the fix or editing unrelated gesture handlers.
    widgets_path = root / "crates/ui-egui/src/widgets.rs"
    widgets = widgets_path.read_text(encoding="utf-8")
    patched_widgets = patch_hot_number_drag(widgets)
    if patched_widgets != widgets:
        widgets = patched_widgets
        widgets_path.write_text(widgets, encoding="utf-8")
        print("Installed frame-incremental, finite-checked parameter scrubbing.")
    else:
        print("Incremental parameter scrubbing is already installed.")

    if "EFFECTCRAFT_SAFE_PARAMETER_SCRUB_V2" not in widgets:
        widgets = replace_once(widgets, "pub fn hot_number_at(ui: &mut Ui, rect_min: egui::Pos2, id: egui::Id, value: f64, spec: &HotSpec, t: &Tokens) -> (Rect, Option<f64>, bool) {", "// EFFECTCRAFT_SAFE_PARAMETER_SCRUB_V2\n/// Validate the range before calling f64::clamp: reversed or non-finite bounds panic.\nfn valid_numeric_range(range: (f64, f64)) -> bool {\n    range.0.is_finite() && range.1.is_finite() && range.0 <= range.1\n}\n\n/// Convert one frame of horizontal pointer motion into a finite parameter value.\nfn scrub_candidate(\n    value: f64,\n    pointer_delta_x: f64,\n    speed: f64,\n    multiplier: f64,\n    range: (f64, f64),\n) -> Option<f64> {\n    if !valid_numeric_range(range)\n        || !value.is_finite()\n        || !pointer_delta_x.is_finite()\n        || !speed.is_finite()\n        || speed < 0.0\n        || !multiplier.is_finite()\n    {\n        return None;\n    }\n    let delta = pointer_delta_x * speed * multiplier;\n    let candidate = value + delta;\n    if !delta.is_finite() || !candidate.is_finite() {\n        return None;\n    }\n    Some(candidate.clamp(range.0, range.1))\n}\n\npub fn hot_number_at(ui: &mut Ui, rect_min: egui::Pos2, id: egui::Id, value: f64, spec: &HotSpec, t: &Tokens) -> (Rect, Option<f64>, bool) {", "finite scrub helper")
    elif "fn scrub_candidate(" not in widgets:
        raise SystemExit("Finite parameter scrub marker exists but the safe helper is missing.")

    # Typed input follows the same range validation as a finger drag; f64::clamp panics
    # when third-party effect metadata contains reversed or non-finite bounds.
    typed_old = """                && v.is_finite()
            {
                out = Some(v.clamp(range.0, range.1));
            }"""
    typed_new = """                && let Some(safe_value) = scrub_candidate(v, 0.0, 0.0, 1.0, range)
            {
                out = Some(safe_value);
            }"""
    if "EFFECTCRAFT_SAFE_TYPED_PARAMETER_RANGE_V1" not in widgets:
        widgets = replace_once(widgets, typed_old, typed_new, "typed parameter range guard")
        widgets = widgets.replace(
            "        let mut out = None;\n        if r.lost_focus() || tab.is_some() {",
            "        let mut out = None;\n        // EFFECTCRAFT_SAFE_TYPED_PARAMETER_RANGE_V1\n        if r.lost_focus() || tab.is_some() {",
            1,
        )
        widgets_path.write_text(widgets, encoding="utf-8")
    elif "scrub_candidate(v, 0.0, 0.0, 1.0, range)" not in widgets:
        raise SystemExit("Typed parameter range guard marker exists but its safe conversion is missing.")

    speed_old = """        ParamUi::Slider { slider_min, slider_max, .. } => ((slider_max - slider_min) / 300.0).clamp(0.001, 50.0),
        _ => 0.5,"""
    speed_new = """        ParamUi::Slider { slider_min, slider_max, .. } => {
            let span = slider_max - slider_min;
            if slider_min.is_finite() && slider_max.is_finite() && span.is_finite() && span > 0.0 {
                (span / 300.0).clamp(0.001, 50.0)
            } else {
                0.5
            }
        }
        _ => 0.5,"""
    if "EFFECTCRAFT_SAFE_SLIDER_SCRUB_SPEED_V1" not in widgets:
        widgets = replace_once(widgets, speed_old, speed_new, "safe slider scrub speed")
        widgets = replace_once(
            widgets,
            "pub fn slider_scrub_speed(ui: &ParamUi) -> f64 {",
            "pub fn slider_scrub_speed(ui: &ParamUi) -> f64 {\n    // EFFECTCRAFT_SAFE_SLIDER_SCRUB_SPEED_V1",
            "safe slider scrub speed marker",
        )
        widgets_path.write_text(widgets, encoding="utf-8")
    elif "span.is_finite() && span > 0.0" not in widgets:
        raise SystemExit("Safe slider speed marker exists but finite range validation is missing.")

    # Pure regression tests cover incremental movement, invalid bounds and NaN input.
    test_anchor = """    /// #488: an inline editor selects its whole text only as it opens."""
    test_code = """    // EFFECTCRAFT_PARAMETER_SCRUB_REGRESSION_V1
    #[test]
    fn parameter_scrub_consumes_incremental_deltas_and_rejects_invalid_values() {
        assert_eq!(scrub_candidate(10.0, 5.0, 1.0, 1.0, (0.0, 100.0)), Some(15.0));
        assert_eq!(scrub_candidate(15.0, 5.0, 1.0, 1.0, (0.0, 100.0)), Some(20.0));
        assert!(scrub_candidate(1.0, 1.0, 1.0, 1.0, (10.0, 0.0)).is_none());
        assert!(scrub_candidate(f64::NAN, 1.0, 1.0, 1.0, (0.0, 10.0)).is_none());
        assert!(scrub_candidate(1.0, f64::INFINITY, 1.0, 1.0, (0.0, 10.0)).is_none());
        assert!(scrub_candidate(1.0, 1.0, 1.0, 1.0, (f64::NAN, 10.0)).is_none());
    }

"""
    if "EFFECTCRAFT_PARAMETER_SCRUB_REGRESSION_V1" not in widgets:
        widgets = replace_once(widgets, test_anchor, test_code + test_anchor, "parameter scrub regression tests")
        widgets_path.write_text(widgets, encoding="utf-8")

    required_safe_scrub = (
        "EFFECTCRAFT_SAFE_PARAMETER_SCRUB_V2",
        "fn valid_numeric_range(",
        "fn scrub_candidate(",
        "let dx = ui.input(|i| i.pointer.delta().x as f64);",
        "scrub_candidate(value, dx, speed, mult, range)",
        "EFFECTCRAFT_SAFE_TYPED_PARAMETER_RANGE_V1",
        "scrub_candidate(v, 0.0, 0.0, 1.0, range)",
        "EFFECTCRAFT_SAFE_SLIDER_SCRUB_SPEED_V1",
        "EFFECTCRAFT_PARAMETER_SCRUB_REGRESSION_V1",
    )
    missing_safe_scrub = [token for token in required_safe_scrub if token not in widgets]
    # Persist every helper/guard inserted above, even when only earlier stages wrote.
    widgets_path.write_text(widgets, encoding="utf-8")
    if missing_safe_scrub:
        raise SystemExit("Safe parameter scrubbing is incomplete: " + "; ".join(missing_safe_scrub))

    # Mobile parameter editors use the same native properties, keyframes and undo history,
    # but expose the correct touch control for each parameter type without requiring a tiny twirl.
    rows_path = root / "crates/ui-egui/src/panels/effect_controls/rows.rs"
    rows = rows_path.read_text(encoding="utf-8")
    touch_marker = "EFFECTCRAFT_ANDROID_TOUCH_PARAMETER_CONTROLS_V1"
    if touch_marker not in rows:
        rows = replace_once(
            rows,
            """    cx.twirl_open(app, ui);
}

fn value_scalar""",
            """    // EFFECTCRAFT_ANDROID_TOUCH_PARAMETER_CONTROLS_V1
    // On Android the angle dial is shown inline; desktop retains the original twirl.
    if !cfg!(target_os = "android") {
        cx.twirl_open(app, ui);
    }
}

fn value_scalar""",
            "Android inline angle dial",
        )
        rows = replace_once(
            rows,
            """    if matches!(prop.ui, ParamUi::Slider { .. }) {
        cx.twirl_open(app, ui);
    }""",
            """    // Android shows the touch slider immediately below the value row.
    // Desktop keeps the original expandable slider row.
    if matches!(prop.ui, ParamUi::Slider { .. }) && !cfg!(target_os = "android") {
        cx.twirl_open(app, ui);
    }""",
            "Android always-visible parameter slider",
        )
        rows = replace_once(
            rows,
            """                if app.ui.fx_slider_open.contains(&pr.uid) {
                    if matches!(pr.ui, ParamUi::Angle) {""",
            """                // EFFECTCRAFT_ANDROID_TOUCH_PARAMETER_CONTROLS_V1
                let touch_controls = cfg!(target_os = "android");
                if app.ui.fx_slider_open.contains(&pr.uid) || touch_controls {
                    if matches!(pr.ui, ParamUi::Angle) {""",
            "Android inline parameter control layout",
        )
        rows = replace_once(
            rows,
            """                        let sr = Rect::from_min_size(pos2(rect.min.x, *y), vec2(rect.width(), 34.0));
                        *y += 34.0;
                        if sr.max.y >= rect.min.y && sr.min.y <= rect.max.y {
                            slider_row(app, ui, p, layer, pr, ectx, sr, indent + 22.0, actions);
                        }""",
            """                        let slider_height = if touch_controls { 44.0 } else { 34.0 };
                        let sr = Rect::from_min_size(pos2(rect.min.x, *y), vec2(rect.width(), slider_height));
                        *y += slider_height;
                        if sr.max.y >= rect.min.y && sr.min.y <= rect.max.y {
                            slider_row(app, ui, p, layer, pr, ectx, sr, indent + 22.0, actions);
                        }""",
            "Android larger slider row",
        )
        rows = replace_once(
            rows,
            """    let tr = Rect::from_min_max(pos2(r.min.x + x0, r.min.y + 8.0), pos2(r.max.x - 16.0, r.min.y + 12.0));""",
            """    let mobile = cfg!(target_os = "android");
    let track_top = if mobile { r.min.y + 16.0 } else { r.min.y + 8.0 };
    let track_bottom = if mobile { track_top + 8.0 } else { r.min.y + 12.0 };
    let tr = Rect::from_min_max(pos2(r.min.x + x0, track_top), pos2(r.max.x - 16.0, track_bottom));""",
            "Touch slider track size",
        )
        rows = replace_once(
            rows,
            """    p.circle_filled(pos2(tr.min.x + tr.width() * f, tr.center().y), 5.0, t.text);""",
            """    p.circle_filled(pos2(tr.min.x + tr.width() * f, tr.center().y), if mobile { 8.0 } else { 5.0 }, t.text);""",
            "Touch slider thumb size",
        )
        rows = replace_once(
            rows,
            """    let sresp = ui.interact(tr.expand2(vec2(4.0, 6.0)), egui::Id::unique(("ec-slider", uid)), Sense::click_and_drag());""",
            """    let hit_padding = if mobile { vec2(8.0, 12.0) } else { vec2(4.0, 6.0) };
    let sresp = ui.interact(tr.expand2(hit_padding), egui::Id::unique(("ec-slider", uid)), Sense::click_and_drag());""",
            "Touch slider hit target",
        )
        rows = replace_once(
            rows,
            """        let f = ((pt.x - tr.min.x) / tr.width()).clamp(0.0, 1.0) as f64;
        actions.push((
            "prop.set".into(),
            json!({"layer": layer.id.0, "prop": uid, "value": slider_min + (slider_max - slider_min) * f, "merge": format!("ec-{uid}")}),
        ));""",
            """        let f = ((pt.x - tr.min.x) / tr.width()).clamp(0.0, 1.0) as f64;
        // A complete finger drag is one undo step; a later drag starts a new step.
        let merge = gesture_key(ui, sresp.id, sresp.drag_started() || sresp.clicked());
        actions.push((
            "prop.set".into(),
            json!({"layer": layer.id.0, "prop": uid, "value": slider_min + (slider_max - slider_min) * f, "merge": merge}),
        ));""",
            "Touch slider gesture undo grouping",
        )
        rows_path.write_text(rows, encoding="utf-8")
        print("Installed touch-first parameter controls: direct sliders, inline angle dials, and larger finger targets.")
    required_touch_controls = (
        touch_marker,
        "let touch_controls = cfg!(target_os = \"android\");",
        "app.ui.fx_slider_open.contains(&pr.uid) || touch_controls",
        "let slider_height = if touch_controls { 44.0 } else { 34.0 };",
        "let hit_padding = if mobile { vec2(8.0, 12.0) } else { vec2(4.0, 6.0) };",
        "gesture_key(ui, sresp.id, sresp.drag_started() || sresp.clicked())",
    )
    missing_touch_controls = [token for token in required_touch_controls if token not in rows]
    if missing_touch_controls:
        raise SystemExit("Android touch parameter controls are incomplete: " + "; ".join(missing_touch_controls))

    # Guard the painted slider itself: NaN, infinity, reversed bounds, and a zero-width
    # range must never reach geometry or a prop.set action (malformed migrated plug-ins can
    # contain these values even if their normal UI schema is well formed).
    slider_guard_marker = "EFFECTCRAFT_ANDROID_FINITE_SLIDER_RANGE_GUARD_V1"
    if slider_guard_marker not in rows:
        old_slider_head = """    let ParamUi::Slider { slider_min, slider_max, decimals, .. } = prop.ui else { return };
    let Value::Scalar(v) = ectx.value(layer, prop) else { return };
    let uid = prop.uid;"""
        new_slider_head = """    let ParamUi::Slider { slider_min, slider_max, decimals, .. } = prop.ui else { return };
    let Value::Scalar(v) = ectx.value(layer, prop) else { return };
    // EFFECTCRAFT_ANDROID_FINITE_SLIDER_RANGE_GUARD_V1
    let slider_span = slider_max - slider_min;
    if !slider_min.is_finite() || !slider_max.is_finite() || !slider_span.is_finite() || slider_span <= 0.0 {
        p.text(r.center(), Align2::CENTER_CENTER, "参数范围无效", Tokens::ui(10.5), t.text_dim);
        return;
    }
    if !v.is_finite() {
        p.text(r.center(), Align2::CENTER_CENTER, "参数值无效", Tokens::ui(10.5), t.text_dim);
        return;
    }
    let uid = prop.uid;"""
        rows = replace_once(rows, old_slider_head, new_slider_head, "finite slider range/value guard")
        old_fraction = "    let f = ((v - slider_min) / (slider_max - slider_min)).clamp(0.0, 1.0) as f32;"
        new_fraction = "    let safe_value = v.clamp(slider_min, slider_max);\n    let f = ((safe_value - slider_min) / slider_span).clamp(0.0, 1.0) as f32;"
        rows = replace_once(rows, old_fraction, new_fraction, "safe slider knob position")
        old_pointer = """    if (sresp.dragged() || sresp.clicked())
        && let Some(pt) = sresp.interact_pointer_pos()
    {
        let f = ((pt.x - tr.min.x) / tr.width()).clamp(0.0, 1.0) as f64;
        // A complete finger drag is one undo step; a later drag starts a new step.
        let merge = gesture_key(ui, sresp.id, sresp.drag_started() || sresp.clicked());
        actions.push((
            "prop.set".into(),
            json!({"layer": layer.id.0, "prop": uid, "value": slider_min + (slider_max - slider_min) * f, "merge": merge}),
        ));
    }"""
        new_pointer = """    if (sresp.dragged() || sresp.clicked())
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
        rows = replace_once(rows, old_pointer, new_pointer, "finite slider pointer update guard")
        rows_path.write_text(rows, encoding="utf-8")
    elif "let slider_span = slider_max - slider_min;" not in rows or "candidate.is_finite()" not in rows:
        raise SystemExit("Finite slider guard marker exists but its checks are incomplete.")

    # Guard the always-visible hot angle field as well as the expanded angle dial.
    # Migrated projects can contain NaN/Inf before any user interaction reaches the dial.
    angle_field_guard_marker = "EFFECTCRAFT_ANDROID_FINITE_ANGLE_FIELD_GUARD_V1"
    if angle_field_guard_marker not in rows:
        angle_field_old = """fn value_angle(app: &mut EffectcraftApp, ui: &mut egui::Ui, cx: &PropCx, value: &Value, actions: &mut Actions) {
    let Value::Scalar(v) = value else {
        return;
    };
    let PropCx { uid, cy, vx, prop, .. } = *cx;"""
        angle_field_new = """fn value_angle(app: &mut EffectcraftApp, ui: &mut egui::Ui, cx: &PropCx, value: &Value, actions: &mut Actions) {
    let Value::Scalar(v) = value else {
        return;
    };
    // EFFECTCRAFT_ANDROID_FINITE_ANGLE_FIELD_GUARD_V1
    if !v.is_finite() {
        let invalid = Rect::from_min_size(pos2(cx.vx, cx.cy - 9.0), vec2(96.0, 18.0));
        ui.painter().text(invalid.center(), Align2::CENTER_CENTER, "角度值无效", Tokens::ui(10.5), app.tokens.text_dim);
        return;
    }
    let PropCx { uid, cy, vx, prop, .. } = *cx;"""
        rows = replace_once(rows, angle_field_old, angle_field_new, "finite hot-angle field value guard")
        rows_path.write_text(rows, encoding="utf-8")
    elif "if !v.is_finite()" not in rows[rows.index(angle_field_guard_marker):]:
        raise SystemExit("Finite hot-angle field marker exists but the value check is missing.")

    dial_guard_marker = "EFFECTCRAFT_ANDROID_FINITE_ANGLE_GUARD_V1"
    if dial_guard_marker not in rows:
        dial_old = """    let Value::Scalar(v) = ectx.value(layer, prop) else { return };
    let uid = prop.uid;
    let d = (r.height() - 12.0).min(52.0);"""
        dial_new = """    let Value::Scalar(v) = ectx.value(layer, prop) else { return };
    // EFFECTCRAFT_ANDROID_FINITE_ANGLE_GUARD_V1
    if !v.is_finite() {
        ui.painter().text(r.center(), Align2::CENTER_CENTER, "角度值无效", Tokens::ui(10.5), app.tokens.text_dim);
        return;
    }
    let uid = prop.uid;
    let d = (r.height() - 12.0).min(52.0);"""
        rows = replace_once(rows, dial_old, dial_new, "finite angle dial value guard")
        rows_path.write_text(rows, encoding="utf-8")
    elif "if !v.is_finite()" not in rows:
        raise SystemExit("Finite angle dial guard marker exists but the value check is missing.")

    if "EFFECTCRAFT_ANDROID_FINITE_ANGLE_FIELD_GUARD_V1" not in rows:
        raise SystemExit("Always-visible angle parameter values are not protected against NaN/Inf.")

    # The viewer also has an independent frame-level panic guard that retries on CPU.
    # Verify it remains present so effect renderer failures do not unwind through the UI.
    frames_path = root / "crates/ui-egui/src/frames.rs"
    frames = frames_path.read_text(encoding="utf-8")
    required = (
        "fn render_guarded(&self, job: &Job) -> Option<FrameImage>",
        "std::panic::catch_unwind(std::panic::AssertUnwindSafe",
        "job.src.gpu.as_ref().and_then(|_| attempt(false))",
    )
    missing = [token for token in required if token not in frames]
    if missing:
        raise SystemExit("The preview frame CPU fallback guard is missing: " + "; ".join(missing))
    print("Verified preview rendering retries on CPU if an effect/GPU frame panics.")
    print("Effect Controls failures and preview-render failures are now isolated from the app UI.")


if __name__ == "__main__":
    main()
