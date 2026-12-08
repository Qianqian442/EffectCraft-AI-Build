#!/usr/bin/env python3
"""Give the AM Move & Transform sheet a separate scrollable effect stack and parameter view."""
from __future__ import annotations
import os
from pathlib import Path

MARKER = "EFFECTCRAFT_AM_EFFECT_STACK_NAV_V2_LOOKS_WORKFLOW"

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if MARKER in source and new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)

def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    editor = root / "crates/ui-egui/src/am_editor.rs"
    controls = root / "crates/ui-egui/src/panels/effect_controls/panel.rs"
    if not editor.is_file() or not controls.is_file():
        raise SystemExit("AM editor or Effect Controls source not found")

    src = editor.read_text(encoding="utf-8")
    if MARKER not in src:
        old = '''    if section == "effects" {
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
    }'''
        new = '''    // EFFECTCRAFT_AM_EFFECT_STACK_NAV_V2_LOOKS_WORKFLOW
    if section == "effects" {
        let back = ui.put(Rect::from_min_size(pos2(center.min.x + 5.0, center.min.y + 3.0), vec2(94.0, 28.0)), egui::Button::new("‹ 返回变换"));
        app.auto.add_response("am.motion.effects.back", &back, "返回移动与变换");
        if back.clicked() { section = "transform".into(); ctx.data_mut(|d| d.insert_temp(Id::new(AM_MOTION_TAB_ID), section.clone())); }
        let body = Rect::from_min_max(pos2(center.min.x + 3.0, center.min.y + 36.0), center.max);
        let items: Vec<(u64, String)> = app.session.active_comp()
            .and_then(|comp| comp.layers.iter().find(|layer| layer.id.0 == layer_id))
            .and_then(|layer| layer.effects())
            .map(|stack| stack.groups().filter_map(|g| {
                if let effectcraft_engine::project::GroupKind::Effect { effect } = &g.kind {
                    Some((g.uid, crate::i18n::effects::group(effect, &g.name)))
                } else { None }
            }).collect())
            .unwrap_or_default();
        let mut list = ui.new_child(egui::UiBuilder::new().max_rect(body));
        egui::ScrollArea::vertical().id_salt("am-effect-stack-list").auto_shrink([false, false]).show(&mut list, |list_ui| {
            if items.is_empty() {
                list_ui.label("尚未添加效果");
            }
            for (uid, name) in &items {
                let response = list_ui.add_sized([body.width() - 8.0, 42.0], egui::Button::new(name));
                app.auto.add_response(&format!("am.motion.effect.select.{uid}"), &response, name);
                if response.clicked() {
                    ctx.data_mut(|d| {
                        d.insert_temp(Id::new("EFFECTCRAFT_AM_SELECTED_EFFECT_ID"), *uid);
                        d.insert_temp(Id::new(AM_MOTION_TAB_ID), "effect_params".to_string());
                    });
                    section = "effect_params".into();
                }
            }
        });
        let add = ui.put(Rect::from_min_size(pos2(footer.max.x - 105.0, footer.min.y + 5.0), vec2(98.0, 32.0)), egui::Button::new("＋ 添加效果"));
        app.auto.add_response("am.motion.effects.add", &add, "打开效果浏览器");
        if add.clicked() { am_open_effect_browser(&ctx, Some(layer_id)); }
        return;
    }
    if section == "effect_params" {
        let back = ui.put(Rect::from_min_size(pos2(center.min.x + 5.0, center.min.y + 3.0), vec2(118.0, 28.0)), egui::Button::new("‹ 返回移动与变换"));
        app.auto.add_response("am.motion.effect_params.back", &back, "关闭参数并返回移动与变换");
        if back.clicked() {
            section = "transform".into();
            ctx.data_mut(|d| {
                d.insert_temp(Id::new(AM_MOTION_TAB_ID), section.clone());
                d.remove::<u64>(Id::new("EFFECTCRAFT_AM_SELECTED_EFFECT_ID"));
            });
            return;
        }
        let body = Rect::from_min_max(pos2(center.min.x + 3.0, center.min.y + 36.0), center.max);
        ctx.data_mut(|d| {
            d.insert_temp(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"), true);
            d.insert_temp(Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY"), true);
        });
        let mut child = ui.new_child(egui::UiBuilder::new().max_rect(body));
        crate::panels::show(app, &mut child, PanelKind::EffectControls, body);
        ctx.data_mut(|d| {
            d.remove::<bool>(Id::new("EFFECTCRAFT_AM_TOUCH_DRAW_CONTEXT_V1"));
            d.remove::<bool>(Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY"));
        });
        return;
    }'''
        src = replace_once(src, old, new, "replace old combined effects view with stack and parameter views")
        # The bottom-right Effects action opens the stack, not the browser directly.
        old_click = 'if effect.clicked(){section="effects".into();ctx.data_mut(|d|d.insert_temp(Id::new(AM_MOTION_TAB_ID),section));am_open_effect_browser(&ctx,Some(layer_id));}'
        new_click = 'if effect.clicked(){section="effects".into();ctx.data_mut(|d|d.insert_temp(Id::new(AM_MOTION_TAB_ID),section));}'
        src = replace_once(src, old_click, new_click, "route the Effects button to the effect stack")
        editor.write_text(src, encoding="utf-8")

    panel = controls.read_text(encoding="utf-8")
    # The Looks mobile tab row is part of Effect Controls, but it is shown only when the
    # AM sheet is editing the Looks compatibility effect. The normal desktop Ae panel is
    # untouched. Scrolling tabs keep all grading stages reachable on narrow phone screens.
    body_anchor = '''    let body = Rect::from_min_max(pos2(rect.min.x, hdr.max.y), rect.max);
    let scroll = widgets::PanelScroll::begin(ui, egui::Id::unique("ec-scroll"), body);'''
    body_replacement = r'''    let mut body = Rect::from_min_max(pos2(rect.min.x, hdr.max.y), rect.max);
    let looks_selected = ctx.data(|d| d.get_temp::<bool>(egui::Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY")).unwrap_or(false))
        && ctx.data(|d| d.get_temp::<u64>(egui::Id::new("EFFECTCRAFT_AM_SELECTED_EFFECT_ID")))
            .and_then(|uid| layer.effects().and_then(|fx| fx.groups().find(|group| group.uid == uid)))
            .is_some_and(|group| matches!(&group.kind, GroupKind::Effect { effect } if effect == "org.effectcraft.looks.studio"));
    let particular_selected = ctx.data(|d| d.get_temp::<bool>(egui::Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY")).unwrap_or(false))
        && ctx.data(|d| d.get_temp::<u64>(egui::Id::new("EFFECTCRAFT_AM_SELECTED_EFFECT_ID")))
            .and_then(|uid| layer.effects().and_then(|fx| fx.groups().find(|group| group.uid == uid)))
            .is_some_and(|group| matches!(&group.kind, GroupKind::Effect { effect } if effect == "ec.sim.trapcodeparticular"));
    if looks_selected {
        // EFFECTCRAFT_AM_LOOKS_MOBILE_WORKFLOW_V1
        let tab_rect = Rect::from_min_size(body.min, vec2(body.width(), 36.0));
        let current = ctx.data(|d| d.get_temp::<String>(egui::Id::new("EFFECTCRAFT_AM_LOOKS_SECTION")))
            .unwrap_or_else(|| "preset".to_string());
        let tabs = [
            ("preset", "风格"),
            ("base", "基础"),
            ("tone", "明暗"),
            ("color", "色彩"),
            ("wheels", "色轮"),
            ("curves", "曲线"),
            ("hsl", "HSL"),
            ("film", "胶片"),
            ("lens", "镜头"),
            ("detail", "细节"),
            ("chain", "工具链"),
        ];
        let mut tab_ui = ui.new_child(egui::UiBuilder::new().max_rect(tab_rect));
        egui::ScrollArea::horizontal().id_salt("am-looks-mobile-tabs").auto_shrink([false, false]).show(&mut tab_ui, |tabs_ui| {
            tabs_ui.horizontal(|tabs_ui| {
                let mut active = current.clone();
                for (key, label) in tabs {
                    let (tab, response) = tabs_ui.allocate_exact_size(vec2(66.0, 28.0), Sense::click());
                    let selected = active == key;
                    tabs_ui.painter().rect_filled(tab, 5.0, if selected { t.accent } else { t.field_bg });
                    tabs_ui.painter().text(tab.center(), Align2::CENTER_CENTER, label, Tokens::ui(11.0), if selected { t.hot_text } else { t.text_dim });
                    app.auto.add_response(&format!("am.looks.tab.{key}"), &response, label);
                    if response.clicked() {
                        active = key.to_string();
                        ctx.data_mut(|d| d.insert_temp(egui::Id::new("EFFECTCRAFT_AM_LOOKS_SECTION"), active.clone()));
                    }
                }
            });
        });
        body = Rect::from_min_max(pos2(body.min.x, tab_rect.max.y + 3.0), body.max);
    } else if particular_selected {
        // EFFECTCRAFT_AM_PARTICULAR_MOBILE_WORKFLOW_V1
        let tab_rect = Rect::from_min_size(body.min, vec2(body.width(), 36.0));
        let current = ctx.data(|d| d.get_temp::<String>(egui::Id::new("EFFECTCRAFT_AM_PARTICULAR_SECTION")))
            .unwrap_or_else(|| "emitter".to_string());
        let tabs = [
            ("emitter", "发射器"),
            ("particle", "粒子"),
            ("motion", "运动"),
            ("turbulence", "湍流"),
            ("collision", "碰撞"),
            ("camera", "相机"),
        ];
        let mut tab_ui = ui.new_child(egui::UiBuilder::new().max_rect(tab_rect));
        egui::ScrollArea::horizontal().id_salt("am-particular-mobile-tabs").auto_shrink([false, false]).show(&mut tab_ui, |tabs_ui| {
            tabs_ui.horizontal(|tabs_ui| {
                let mut active = current.clone();
                for (key, label) in tabs {
                    let (tab, response) = tabs_ui.allocate_exact_size(vec2(72.0, 28.0), Sense::click());
                    let selected = active == key;
                    tabs_ui.painter().rect_filled(tab, 5.0, if selected { t.accent } else { t.field_bg });
                    tabs_ui.painter().text(tab.center(), Align2::CENTER_CENTER, label, Tokens::ui(11.0), if selected { t.hot_text } else { t.text_dim });
                    app.auto.add_response(&format!("am.particular.tab.{key}"), &response, label);
                    if response.clicked() {
                        active = key.to_string();
                        ctx.data_mut(|d| d.insert_temp(egui::Id::new("EFFECTCRAFT_AM_PARTICULAR_SECTION"), active.clone()));
                    }
                }
            });
        });
        body = Rect::from_min_max(pos2(body.min.x, tab_rect.max.y + 3.0), body.max);
    }
    let scroll = widgets::PanelScroll::begin(ui, egui::Id::unique("ec-scroll"), body);'''
    if body_replacement not in panel:
        if panel.count(body_anchor) != 1:
            raise SystemExit("Could not locate Effect Controls scroll viewport for the Looks workflow")
        panel = panel.replace(body_anchor, body_replacement, 1)
    old_fx = '    let fx: Vec<PropGroup> = layer.effects().map(|f| f.groups().cloned().collect()).unwrap_or_default();'
    new_fx = r'''    let mut fx: Vec<PropGroup> = layer.effects().map(|f| f.groups().cloned().collect()).unwrap_or_default();
    // The AM parameter view displays only the effect selected from its stack. Ae's normal
    // Effect Controls view is unchanged because the filter is enabled only by the AM sheet.
    if ctx.data(|d| d.get_temp::<bool>(egui::Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY")).unwrap_or(false)) {
        if let Some(uid) = ctx.data(|d| d.get_temp::<u64>(egui::Id::new("EFFECTCRAFT_AM_SELECTED_EFFECT_ID"))) {
            fx.retain(|group| group.uid == uid);
        }
    }
    if fx.first().is_some_and(|group| matches!(&group.kind, GroupKind::Effect { effect } if effect == "org.effectcraft.looks.studio"))
        && ctx.data(|d| d.get_temp::<bool>(egui::Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY")).unwrap_or(false))
    {
        // Filter only the cloned panel model: project values, keyframes and renderer state
        // remain intact while the phone user switches grading tools.
        let section = ctx.data(|d| d.get_temp::<String>(egui::Id::new("EFFECTCRAFT_AM_LOOKS_SECTION")))
            .unwrap_or_else(|| "preset".to_string());
        if let Some(group) = fx.first_mut() {
            fn keep_looks_section_node(node: &mut super::Node, section: &str) -> bool {
                if let Some(prop) = node.as_prop() {
                    let id = prop.match_id.as_str();
                    match section {
                        "preset" => matches!(id, "preset" | "strength"),
                        "base" => matches!(id, "exposure" | "contrast" | "pivot" | "black_point" | "white_point" | "gamma"),
                        "tone" => matches!(id, "shadows" | "midtones" | "highlights" | "whites" | "blacks"),
                        "color" => matches!(id, "temperature" | "tint" | "saturation" | "vibrance" | "hue_shift"),
                        "wheels" => matches!(id, "shadow_color" | "midtone_color" | "highlight_color" | "shadow_wheel_strength" | "midtone_wheel_strength" | "highlight_wheel_strength"),
                        "curves" => id.starts_with("curve_") && id != "curve_position",
                        "hsl" => id.starts_with("hsl_"),
                        "film" => matches!(id, "fade" | "grain" | "grain_size"),
                        "lens" => matches!(id, "vignette" | "vignette_midpoint" | "vignette_feather" | "halation" | "bloom" | "bloom_threshold"),
                        "detail" => matches!(id, "dehaze" | "clarity" | "sharpen"),
                        "chain" => id.starts_with("enable_") || id == "curve_position",
                        _ => matches!(id, "preset" | "strength"),
                    }
                } else if let Some(nested) = node.as_group_mut() {
                    nested.children.retain_mut(|child| keep_looks_section_node(child, section));
                    !nested.children.is_empty()
                } else {
                    false
                }
            }
            group.children.retain_mut(|node| keep_looks_section_node(node, &section));
        }
    }
    if fx.first().is_some_and(|group| matches!(&group.kind, GroupKind::Effect { effect } if effect == "ec.sim.trapcodeparticular"))
        && ctx.data(|d| d.get_temp::<bool>(egui::Id::new("EFFECTCRAFT_AM_EFFECT_PARAMS_ONLY")).unwrap_or(false))
    {
        let section = ctx.data(|d| d.get_temp::<String>(egui::Id::new("EFFECTCRAFT_AM_PARTICULAR_SECTION")))
            .unwrap_or_else(|| "emitter".to_string());
        if let Some(group) = fx.first_mut() {
            fn keep_particular_section_node(node: &mut super::Node, section: &str) -> bool {
                if let Some(prop) = node.as_prop() {
                    let id = prop.match_id.as_str();
                    match section {
                        "emitter" => id == "birthRate" || id == "emitter/shape" || id.starts_with("producer/"),
                        "particle" => id == "longevity" || id.starts_with("particle/"),
                        "motion" => {
                            id.starts_with("physics/")
                                && !id.starts_with("physics/turbulence")
                                && !id.starts_with("physics/collision")
                                && !id.starts_with("physics/subEmitter")
                        },
                        "turbulence" => id.starts_with("physics/turbulence"),
                        "collision" => id.starts_with("physics/collision") || id.starts_with("physics/subEmitter"),
                        "camera" => id.starts_with("extras/effectCamera/") || id == "extras/randomSeed",
                        _ => id == "birthRate" || id == "emitter/shape" || id.starts_with("producer/"),
                    }
                } else if let Some(nested) = node.as_group_mut() {
                    nested.children.retain_mut(|child| keep_particular_section_node(child, section));
                    !nested.children.is_empty()
                } else {
                    false
                }
            }
            group.children.retain_mut(|node| keep_particular_section_node(node, &section));
        }
    }'''
    if new_fx not in panel:
        if panel.count(old_fx) != 1:
            raise SystemExit("Could not locate the Effect Controls effect stack")
        panel = panel.replace(old_fx, new_fx, 1)
    required = (
        "EFFECTCRAFT_AM_LOOKS_MOBILE_WORKFLOW_V1",
        "EFFECTCRAFT_AM_LOOKS_SECTION",
        'effect == "org.effectcraft.looks.studio"',
        'id.starts_with("hsl_")',
        'id.starts_with("curve_")',
        '"shadow_wheel_strength"',
        'id.starts_with("enable_")',
        "keep_looks_section_node",
        "nested.children.retain_mut",
        "group.children.retain_mut",
        "EFFECTCRAFT_AM_PARTICULAR_MOBILE_WORKFLOW_V1",
        "EFFECTCRAFT_AM_PARTICULAR_SECTION",
        'effect == "ec.sim.trapcodeparticular"',
        "am-particular-mobile-tabs",
        "keep_particular_section_node",
        'id.starts_with("physics/turbulence")',
        'id.starts_with("physics/collision")',
        'id.starts_with("physics/subEmitter")',
    )
    missing = [token for token in required if token not in panel]
    if missing:
        raise SystemExit("Looks mobile parameter workflow is incomplete: " + "; ".join(missing))
    controls.write_text(panel, encoding="utf-8")
    print("Installed AM effect stack navigation, per-effect parameter filtering, and the Looks mobile grading-stage tabs.")

if __name__ == "__main__":
    main()
