#!/usr/bin/env python3
"""Expose the native Puppet pin tools in Ae Effect Controls and Time Remap in Properties."""
from __future__ import annotations

import os
from pathlib import Path

PUPPET_MARKER = "EFFECTCRAFT_AE_PUPPET_PIN_PALETTE_V1"
TIME_MARKER = "EFFECTCRAFT_AE_TIME_REMAP_PROPERTIES_V1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one insertion anchor, found {count}")
    return source.replace(old, new, 1)


def patch_puppet(effectcraft: Path) -> None:
    path = effectcraft / "crates/ui-egui/src/panels/effect_controls/panel.rs"
    source = path.read_text(encoding="utf-8")
    if PUPPET_MARKER not in source:
        helper = r'''
// EFFECTCRAFT_AE_PUPPET_PIN_PALETTE_V1
/// The native five Puppet pin tools, reachable directly from the selected Puppet effect.
/// A tap selects the actual viewer tool; a subsequent tap on the Composition viewer adds
/// the pin through the existing puppet.addPin command and engine mesh/keyframe path.
fn puppet_pin_palette(
    app: &mut EffectcraftApp,
    ui: &mut egui::Ui,
    painter: &egui::Painter,
    effect_uid: u64,
    body: Rect,
    y: f32,
) -> f32 {
    use crate::state::Tool;
    let t = app.tokens;
    let x = body.min.x + 8.0;
    let width = (body.width() - 16.0).max(0.0);
    painter.text(
        pos2(x, y + 10.0),
        Align2::LEFT_CENTER,
        "木偶控点工具",
        Tokens::semibold(11.5),
        t.text,
    );
    let tools: [(Tool, &str, &str); 5] = [
        (Tool::Puppet, "位置", "位置控点"),
        (Tool::PuppetAdvanced, "高级", "高级控点"),
        (Tool::PuppetBend, "弯曲", "弯曲控点"),
        (Tool::PuppetStarch, "固定", "固定控点"),
        (Tool::PuppetOverlap, "重叠", "重叠控点"),
    ];
    let gap = 5.0;
    let cell = ((width - gap * 2.0) / 3.0).max(34.0);
    let top = y + 22.0;
    for (index, (tool, label, help)) in tools.into_iter().enumerate() {
        let row = index / 3;
        let col = index % 3;
        let row_count = if row == 0 { 3.0 } else { 2.0 };
        let row_width = cell * row_count + gap * (row_count - 1.0);
        let row_x = x + ((width - row_width).max(0.0) / 2.0);
        let r = Rect::from_min_size(
            pos2(row_x + col as f32 * (cell + gap), top + row as f32 * 29.0),
            vec2(cell, 25.0),
        );
        let selected = app.ui.tool == tool;
        let response = ui.interact(r, egui::Id::new(("ae-puppet-pin-tool", effect_uid, index)), Sense::click());
        painter.rect_filled(
            r,
            4.0,
            if selected { t.fx_header_active } else if response.hovered() { t.hover } else { t.field_bg },
        );
        painter.rect_stroke(
            r,
            4.0,
            Stroke::new(1.0, if selected { t.accent } else { t.field_border }),
            egui::StrokeKind::Inside,
        );
        painter.text(
            r.center(),
            Align2::CENTER_CENTER,
            label,
            Tokens::ui(11.0),
            if selected { t.accent } else { t.text },
        );
        app.auto.add_response(&format!("effectControls.puppet.{}.{}", effect_uid, index), &response, help);
        if response.clicked() {
            app.ui.tool = tool;
            app.ui.status = format!("已选择{help}，请在预览画面上点击以放置。");
        }
    }
    top + 2.0 * 29.0 + 2.0
}

'''
        source = replace_once(
            source,
            "pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {",
            helper + "pub fn show(app: &mut EffectcraftApp, ui: &mut egui::Ui, rect: Rect) {",
            "Puppet pin palette helper",
        )
        anchor = """            let scope = FxScope { effect: effect.as_str(), root: g, path: String::new() };"""
        addition = """            if effect == "ec.distort.puppet" {
                y = puppet_pin_palette(app, ui, &bp, g.uid, body, y);
            }
""" + anchor
        source = replace_once(source, anchor, addition, "Puppet tools in selected effect controls")
        path.write_text(source, encoding="utf-8")

    check = path.read_text(encoding="utf-8")
    required = (
        PUPPET_MARKER,
        "Tool::PuppetAdvanced",
        "Tool::PuppetBend",
        "Tool::PuppetStarch",
        "Tool::PuppetOverlap",
        'app.ui.status = format!("已选择{help}，请在预览画面上点击以放置。");',
        'effect == effectcraft_effects::puppet::ID',
    )
    missing = [token for token in required if token not in check]
    if missing:
        raise SystemExit("Native Puppet pin palette is incomplete: " + "; ".join(missing))


def patch_time_remap(effectcraft: Path) -> None:
    path = effectcraft / "crates/ui-egui/src/panels/properties.rs"
    source = path.read_text(encoding="utf-8")
    if TIME_MARKER not in source:
        anchor = """    // ---------------------------------------------------------------- Text / Paragraph / Animation"""
        section = r'''    // EFFECTCRAFT_AE_TIME_REMAP_PROPERTIES_V1
    // Time Remap is a real layer property created by the native Layer > Time command.
    // The value row below uses the same keyframe navigator and Property Set path as
    // transform rows, so edits affect preview and export through the existing renderer.
    if matches!(layer.source, LayerSource::Comp { .. } | LayerSource::Footage { .. }) {
        divider(&p, x0, w, y - 4.0, &t);
        section_header(app, &p, x0, w, y + 4.0, "时间重映射", "properties.timeRemap");
        y += ROW_H + 10.0;

        let selected_ids: Vec<u64> = app.session.state.selected_layers.iter()
            .filter(|id| comp.layer(**id).is_some())
            .map(|id| id.0)
            .collect();
        let target_ids = if selected_ids.is_empty() { vec![layer.id.0] } else { selected_ids };
        let enabled = layer.props.get("timeRemap").is_some();
        let buttons = [
            (if enabled { "关闭重映射" } else { "启用重映射" }, "layer.enableTimeRemap"),
            ("冻结当前帧", "layer.freezeFrame"),
            ("反转时间", "layer.timeReverse"),
        ];
        let gap = 5.0;
        let bw = ((w - gap * 2.0) / 3.0).max(52.0);
        for (index, (label, command)) in buttons.into_iter().enumerate() {
            let r = Rect::from_min_size(
                pos2(x0 + index as f32 * (bw + gap), y),
                vec2(bw, 25.0),
            );
            let response = ui.put(r, egui::Button::new(label).min_size(r.size()));
            app.auto.add_response(
                &format!("properties.timeRemap.{}", index),
                &response,
                label,
            );
            if response.clicked() {
                let params = match command {
                    "layer.enableTimeRemap" => json!({"layers": target_ids.clone(), "value": !enabled}),
                    _ => json!({"layers": target_ids.clone()}),
                };
                actions.push((command.into(), params));
            }
        }
        y += 30.0;

        if let Some(remap) = layer.props.get("timeRemap") {
            let mut display = remap.clone();
            display.name = "时间重映射".to_string();
            transform_row(
                app,
                ui,
                &p,
                &layer,
                &display,
                &ectx,
                Rect::from_min_size(pos2(x0, y), vec2(w, ROW_H)),
                &mut actions,
            );
            y += ROW_H + 4.0;
            p.text(
                pos2(x0 + 2.0, y + 7.0),
                Align2::LEFT_CENTER,
                "可在此调整源时间；关键帧与曲线在时间轴中编辑。",
                Tokens::ui(10.5),
                t.text_dim,
            );
            y += 17.0;
        } else {
            p.text(
                pos2(x0 + 2.0, y + 7.0),
                Align2::LEFT_CENTER,
                "启用后可逐帧控制素材播放到哪个源时间。",
                Tokens::ui(10.5),
                t.text_dim,
            );
            y += 17.0;
        }
        y += 6.0;
    }

'''
        source = replace_once(source, anchor, section + anchor, "Time Remap controls in Properties")
        path.write_text(source, encoding="utf-8")

    check = path.read_text(encoding="utf-8")
    required = (
        TIME_MARKER,
        '"layer.enableTimeRemap"',
        '"layer.freezeFrame"',
        '"layer.timeReverse"',
        'layer.props.get("timeRemap")',
        '"时间重映射"',
        'transform_row(',
    )
    missing = [token for token in required if token not in check]
    if missing:
        raise SystemExit("Native Time Remap Properties controls are incomplete: " + "; ".join(missing))


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    if not root.is_dir():
        raise SystemExit("EFFECTCRAFT_DIR must point to the checked-out EffectCraft source.")
    patch_puppet(root)
    patch_time_remap(root)
    print("Added five native Puppet pin tools and editable Time Remap controls to Ae.")


if __name__ == "__main__":
    main()
