#!/usr/bin/env python3
"""Keep a broken Effect Controls UI from taking down the Android editor."""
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

    # Route all Ae menu, toolbar, import, playback, zoom and effect commands through one
    # panic boundary. Panel-level guards remain useful for drawing failures; this catches
    # command execution failures before they unwind through the Android event loop.
    invoke_path = root / "crates/ui-egui/src/menus/invoke.rs"
    if not invoke_path.is_file():
        raise SystemExit("The shared UI command dispatcher is missing.")
    invoke_source = invoke_path.read_text(encoding="utf-8")
    invoke_marker = "EFFECTCRAFT_ANDROID_UI_COMMAND_PANIC_BOUNDARY_V1"
    if invoke_marker not in invoke_source:
        signature = "pub fn invoke(app: &mut EffectcraftApp, ctx: &egui::Context, id: &str, params: Value) -> Result<Value, String> {"
        wrapper = """/// EFFECTCRAFT_ANDROID_UI_COMMAND_PANIC_BOUNDARY_V1
/// Playback, zoom, import and effect commands share this entry point. Convert a Rust unwind
/// into a visible command error instead of allowing it to close the Android editor.
pub fn invoke(app: &mut EffectcraftApp, ctx: &egui::Context, id: &str, params: Value) -> Result<Value, String> {
    let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        invoke_unchecked(app, ctx, id, params)
    }));
    match result {
        Ok(result) => result,
        Err(payload) => {
            let detail = payload
                .downcast_ref::<String>()
                .map(String::as_str)
                .or_else(|| payload.downcast_ref::<&str>().copied())
                .unwrap_or("unknown panic");
            log::error!("UI command {id} panicked; Ae remains open: {detail}");
            let message = format!("操作 {id} 发生内部异常，已阻止编辑器退出。请检查当前工程后重试。");
            app.ui.status = message.clone();
            Err(message)
        }
    }
}

fn invoke_unchecked(app: &mut EffectcraftApp, ctx: &egui::Context, id: &str, params: Value) -> Result<Value, String> {"""
        if invoke_source.count(signature) != 1:
            raise SystemExit("Could not uniquely locate the shared Ae UI command dispatcher.")
        invoke_source = invoke_source.replace(signature, wrapper, 1)
        invoke_path.write_text(invoke_source, encoding="utf-8")
        print("Installed a shared panic boundary for playback, zoom, import, effect and toolbar commands.")
    elif "fn invoke_unchecked(" not in invoke_source:
        raise SystemExit("The shared UI command panic marker exists without its guarded implementation.")

    # Parameter scrubbing bug: egui Response::drag_delta is cumulative from drag start.
    # Adding that cumulative value to the already-updated project value every frame causes
    # repeated overshoot and a burst of expensive preview refreshes on long touch drags.
    widgets_path = root / "crates/ui-egui/src/widgets.rs"
    widgets = widgets_path.read_text(encoding="utf-8")
    scrub_marker = "EFFECTCRAFT_POINTER_DELTA_SCRUB_V1"
    old_scrub = """    if resp.dragged() {
        let dx = resp.drag_delta().x as f64;
        let mult = ui.input(|i| {
            if i.modifiers.shift {
                10.0
            } else if i.modifiers.command && !proportional_scrub(i.modifiers) {
                0.1
            } else {
                1.0
            }
        });
        let nv = (value + dx * speed * mult).clamp(range.0, range.1);
        if (nv - value).abs() > f64::EPSILON {
            out = Some(nv);
        }
    }"""
    new_scrub = """    if resp.dragged() {
        // EFFECTCRAFT_POINTER_DELTA_SCRUB_V1: use only this frame's motion, not the
        // cumulative distance since drag start. This keeps repeated touch updates linear.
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
        let valid_range = range.0.is_finite() && range.1.is_finite() && range.0 <= range.1;
        let delta = dx * speed * mult;
        let candidate = value + delta;
        if valid_range && dx.is_finite() && speed.is_finite() && value.is_finite()
            && delta.is_finite() && candidate.is_finite()
        {
            let nv = candidate.clamp(range.0, range.1);
            if (nv - value).abs() > f64::EPSILON {
                out = Some(nv);
            }
        }
    }"""
    if scrub_marker not in widgets:
        widgets = replace_once(widgets, old_scrub, new_scrub, "parameter drag delta and finite-value guard")
        widgets_path.write_text(widgets, encoding="utf-8")
        print("Fixed cumulative parameter scrub deltas and rejected non-finite parameter updates.")
    elif "let dx = ui.input(|i| i.pointer.delta().x as f64);" not in widgets:
        raise SystemExit("Parameter scrub marker exists but its incremental pointer-delta implementation is missing.")
    else:
        print("Incremental parameter scrub handling is already installed.")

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

    # Give the native Ae Effect Controls list an explicit remove action as well as
    # the existing right-click menu. Keep Reset and About in their familiar positions.
    effect_panel_path = root / "crates/ui-egui/src/panels/effect_controls/panel.rs"
    effect_panel = effect_panel_path.read_text(encoding="utf-8")
    effect_delete_marker = "EFFECTCRAFT_ANDROID_AE_EFFECT_DELETE_BUTTON_V1"
    if effect_delete_marker not in effect_panel:
        effect_panel = replace_once(
            effect_panel,
            'let reset = Rect::from_min_size(pos2(r.max.x - 96.0, r.center().y - 9.0), vec2(40.0, 18.0));',
            'let reset = Rect::from_min_size(pos2(r.max.x - 140.0, r.center().y - 9.0), vec2(40.0, 18.0));',
            "make room for the native Ae delete button",
        )
        old_actions = """        if rresp.clicked() {
            actions.push(("effect.reset".into(), json!({"layer": layer.id.0, "effect": g.uid})));
        }
        about_button(app, ui, &bp, &t, effect, g, r);"""
        new_actions = """        if rresp.clicked() {
            actions.push(("effect.reset".into(), json!({"layer": layer.id.0, "effect": g.uid})));
        }
        // EFFECTCRAFT_ANDROID_AE_EFFECT_DELETE_BUTTON_V1
        let remove_rect = Rect::from_min_size(pos2(r.max.x - 96.0, r.center().y - 9.0), vec2(40.0, 18.0));
        let remove_response = ui.interact(remove_rect, egui::Id::unique(("ec-remove", g.uid)), Sense::click());
        bp.text(
            remove_rect.center(),
            Align2::CENTER_CENTER,
            "删除",
            Tokens::ui(11.5),
            if remove_response.hovered() { t.hot_text } else { t.text_dim },
        );
        app.auto.add(&format!("effectControls.effect.{}.remove", g.uid), remove_rect, "删除此效果");
        if remove_response.clicked() {
            actions.push(("effect.remove".into(), json!({"layer": layer.id.0, "effect": g.uid})));
        }
        about_button(app, ui, &bp, &t, effect, g, r);"""
        effect_panel = replace_once(effect_panel, old_actions, new_actions, "add a visible native Ae effect delete action")
        effect_panel_path.write_text(effect_panel, encoding="utf-8")
        print("Added a native Ae Effect Controls delete button backed by effect.remove.")
    elif 'actions.push(("effect.remove".into(), json!({"layer": layer.id.0, "effect": g.uid})))' not in effect_panel:
        raise SystemExit("The native Ae effect delete marker exists without a working effect.remove action.")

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
