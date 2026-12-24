#!/usr/bin/env python3
"""Add a compact Home upper-corner menu for project, plug-in and workspace actions."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_HOME_WORKBENCH_MENU_V1"

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one insertion anchor, found {count}")
    return source.replace(old, new, 1)



def patch_am_home_workbench(root: Path) -> None:
    path = root / "crates/ui-egui/src/panels/home.rs"
    source = path.read_text(encoding="utf-8")
    marker = "EFFECTCRAFT_AM_HOME_WORKBENCH_MENU_V1"
    if marker not in source:
        anchor = '''    // A layout switch belongs to the AM Home itself; never reuse the Ae toolbar.
    let layout_rect = Rect::from_min_size(pos2(rect.max.x - 104.0, rect.min.y + 10.0), vec2(90.0, 32.0));
    let layout = ui.put(layout_rect, egui::Button::new("切回 Ae 布局").min_size(layout_rect.size()));
    app.auto.add_response("am.home.layout", &layout, "切回 Ae 布局");
    if layout.clicked() {
        app.set_workspace("Default");
    }
'''
        block = anchor + r'''
    // EFFECTCRAFT_AM_HOME_WORKBENCH_MENU_V1
    // Same native project/plugin routes as Ae Home; no alternate file formats are invented.
    let am_tools_id = Id::new("effectcraft-am-home-workbench-open");
    let mut am_tools_open = ctx.data(|d| d.get_temp::<bool>(am_tools_id).unwrap_or(false));
    let am_tools_rect = Rect::from_min_size(
        pos2(rect.max.x - 194.0, rect.min.y + 10.0),
        vec2(80.0, 32.0),
    );
    let am_tools = ui.put(am_tools_rect, egui::Button::new("工具").min_size(am_tools_rect.size()));
    app.auto.add_response("am.home.workbench", &am_tools, "工程、插件和布局工具");
    if am_tools.clicked() {
        am_tools_open = !am_tools_open;
    }

    let plugin_manager_id = Id::new("effectcraft-am-home-plugin-manager-open");
    let mut plugin_manager_open = ctx.data(|d| d.get_temp::<bool>(plugin_manager_id).unwrap_or(false));
    let mut am_home_actions: Vec<(&'static str, serde_json::Value)> = Vec::new();
    let mut am_home_workspace: Option<&'static str> = None;
    let mut close_am_tools = false;

    if am_tools_open {
        let mut popup_open = true;
        egui::Window::new("AM 主页工具")
            .id(am_tools_id.with("window"))
            .order(egui::Order::Foreground)
            .default_pos(am_tools_rect.left_bottom() + vec2(0.0, 4.0))
            .movable(true)
            .collapsible(false)
            .resizable(false)
            .open(&mut popup_open)
            .show(&ctx, |tool_ui| {
                tool_ui.strong("工程");
                if tool_ui.button("导入工程").clicked() {
                    am_home_actions.push(("file.importProject", json!({})));
                    close_am_tools = true;
                }
                if tool_ui.button("导出 Ae 手机版工程").clicked() {
                    am_home_actions.push(("file.collectFiles", json!({"shareAfterCollect": true})));
                    close_am_tools = true;
                }
                if tool_ui.button("导出 AM 工程").clicked() {
                    am_home_actions.push(("file.exportAlightMotion", json!({})));
                    close_am_tools = true;
                }
                if tool_ui.button("导出 NV 工程").clicked() {
                    am_home_actions.push(("file.exportNodeVideo", json!({})));
                    close_am_tools = true;
                }
                if tool_ui.button("导出 CapCut 工程").clicked() {
                    am_home_actions.push(("file.exportCapCut", json!({})));
                    close_am_tools = true;
                }
                tool_ui.small("AE 电脑版工程写出尚未实现，不会生成伪工程文件。");
                tool_ui.separator();
                tool_ui.strong("插件");
                if tool_ui.button("导入效果插件").clicked() {
                    am_home_actions.push(("effect.plugins.load", json!({})));
                    close_am_tools = true;
                }
                if tool_ui.button("导入电脑插件 / 高级移植").clicked() {
                    am_home_actions.push(("effect.plugins.load", json!({})));
                    close_am_tools = true;
                }
                if tool_ui.button("打开插件管理").clicked() {
                    plugin_manager_open = true;
                    close_am_tools = true;
                }
                tool_ui.separator();
                tool_ui.strong("切换布局");
                if tool_ui.button("Ae 原版布局").clicked() {
                    am_home_workspace = Some("Default");
                    close_am_tools = true;
                }
                if tool_ui.button("AM 竖屏布局").clicked() {
                    am_home_workspace = Some("AM 竖屏");
                    close_am_tools = true;
                }
                tool_ui.add_enabled(false, egui::Button::new("CapCraft 原生编辑器（接入中）"));
                tool_ui.add_enabled(false, egui::Button::new("Nova 原生编辑器（源码待确认）"));
            });
        am_tools_open = popup_open && !close_am_tools;
    }

    ctx.data_mut(|d| d.insert_temp(am_tools_id, am_tools_open));
    if !am_home_actions.is_empty() {
        run_actions(app, &ctx, am_home_actions);
    }
    if let Some(workspace) = am_home_workspace {
        app.set_workspace(workspace);
    }
    if plugin_manager_open {
        crate::account::show_home_plugin_manager(app, &ctx, &mut plugin_manager_open);
    }
    ctx.data_mut(|d| d.insert_temp(plugin_manager_id, plugin_manager_open));
'''
        if anchor in source:
            source = replace_once(source, anchor, block, "AM Home upper-corner workbench menu")
        else:
            # The portrait Home source has been moved by later AM layout patches.
            # Keep the insertion scoped to show_am_portrait_home and use its stable
            # first content-layout anchor instead of requiring an exact copy of the
            # layout-switch button's comments/labels.
            function_start = source.find("fn show_am_portrait_home(")
            if function_start < 0:
                # The native AbsentMotion Activity owns its own Home/navigation.
                # Do not synthesize a second AM Home UI inside the Ae egui process.
                print("No legacy AM portrait Home exists; native AM Activity keeps its own Home surface.")
                return
            function_end = source.find("\n}\n", function_start)
            pad_anchor = "    let pad = 14.0;"
            pad_index = source.find(pad_anchor, function_start)
            if pad_index < 0 or (function_end >= 0 and pad_index > function_end):
                raise SystemExit("Could not locate the stable AM Home content-layout insertion point.")
            menu_only = block[len(anchor):]
            source = source[:pad_index] + menu_only + "\n" + source[pad_index:]
        if source.count(marker) != 1:
            raise SystemExit("AM Home workbench menu must be installed exactly once.")
        path.write_text(source, encoding="utf-8")

    check = path.read_text(encoding="utf-8")
    required = (
        marker,
        '"file.importProject"',
        '"file.collectFiles"',
        '"shareAfterCollect": true',
        '"file.exportAlightMotion"',
        '"file.exportNodeVideo"',
        '"file.exportCapCut"',
        '"effect.plugins.load"',
        "crate::account::show_home_plugin_manager",
        "app.set_workspace(workspace)",
        "CapCraft 原生编辑器（接入中）",
        "Nova 原生编辑器（源码待确认）",
    )
    missing = [token for token in required if token not in check]
    if missing:
        raise SystemExit("AM Home workbench menu is missing required native actions: " + "; ".join(missing))


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    account_path = root / "crates/ui-egui/src/account.rs"
    if not account_path.is_file():
        raise SystemExit(f"Home account UI was not generated: {account_path}")
    source = account_path.read_text(encoding="utf-8")
    if MARKER not in source:
        anchor = '''                        if ui.button("插件管理").clicked() {
                            plugin_manager_open = true;
                            app.ui.status = "正在打开主页插件管理…".into();
                        }'''
        addition = anchor + r'''
                        // EFFECTCRAFT_HOME_WORKBENCH_MENU_V1
                        let mut home_action: Option<(&'static str, serde_json::Value)> = None;
                        let mut home_workspace: Option<&'static str> = None;
                        let mut desktop_plugin_import = false;
                        ui.menu_button("工具", |ui| {
                            ui.menu_button("工程", |ui| {
                                if ui.button("导入工程").clicked() {
                                    home_action = Some(("file.importProject", json!({})));
                                    ui.close();
                                }
                                ui.separator();
                                if ui.button("导出 Ae 手机版工程").clicked() {
                                    home_action = Some(("file.collectFiles", json!({"shareAfterCollect": true})));
                                    ui.close();
                                }
                                if ui.button("导出 AM 工程").clicked() {
                                    home_action = Some(("file.exportAlightMotion", json!({})));
                                    ui.close();
                                }
                                if ui.button("导出 NV 工程").clicked() {
                                    home_action = Some(("file.exportNodeVideo", json!({})));
                                    ui.close();
                                }
                                if ui.button("导出 CapCut 工程").clicked() {
                                    home_action = Some(("file.exportCapCut", json!({})));
                                    ui.close();
                                }
                                ui.small("AE 电脑版工程写出尚未实现，不会生成伪工程文件。");
                            });
                            ui.menu_button("插件", |ui| {
                                if ui.button("导入效果插件").clicked() {
                                    home_action = Some(("effect.plugins.load", json!({})));
                                    ui.close();
                                }
                                if ui.button("导入电脑插件 / 高级移植").clicked() {
                                    home_action = Some(("effect.plugins.load", json!({})));
                                    desktop_plugin_import = true;
                                    ui.close();
                                }
                                if ui.button("打开插件管理").clicked() {
                                    plugin_manager_open = true;
                                    ui.close();
                                }
                            });
                            ui.menu_button("切换布局", |ui| {
                                if ui.button("Ae 原版布局").clicked() {
                                    home_workspace = Some("Default");
                                    ui.close();
                                }
                                if ui.button("AM 竖屏布局").clicked() {
                                    home_workspace = Some("AM 竖屏");
                                    ui.close();
                                }
                                ui.add_enabled(false, egui::Button::new("CapCraft 原生编辑器（接入中）"));
                                ui.add_enabled(false, egui::Button::new("Nova 原生编辑器（源码待确认）"));
                            });
                        });
                        if let Some((command, params)) = home_action {
                            match crate::menus::invoke(app, ctx, command, params) {
                                Ok(_) => {
                                    app.ui.status = if command == "file.importProject" {
                                        "已打开工程导入；保留原工程导入器和格式识别。".into()
                                    } else if command == "effect.plugins.load" && desktop_plugin_import {
                                        "已打开电脑插件导入；后续会进入架构分析和兼容检查。".into()
                                    } else if command == "effect.plugins.load" {
                                        "已打开效果插件导入。".into()
                                    } else {
                                        "已打开工程操作。".into()
                                    };
                                }
                                Err(error) => app.ui.status = error.to_string(),
                            }
                        }
                        if let Some(workspace) = home_workspace {
                            app.set_workspace(workspace);
                        }'''
        source = replace_once(source, anchor, addition, "Home account/plugin toolbar")
        account_path.write_text(source, encoding="utf-8")

    check = account_path.read_text(encoding="utf-8")
    required = (
        MARKER, '"file.importProject"', '"file.collectFiles"',
        '"file.exportAlightMotion"', '"file.exportNodeVideo"', '"file.exportCapCut"',
        '"effect.plugins.load"', 'app.set_workspace(workspace)',
        "CapCraft 原生编辑器（接入中）", "Nova 原生编辑器（源码待确认）",
    )
    missing = [token for token in required if token not in check]
    if missing:
        raise SystemExit("Home workbench menu is missing required native actions: " + "; ".join(missing))
    patch_am_home_workbench(root)
    print("Added a Home upper-corner 工具 menu for project import/export, effect/desktop plug-in import and workspace switching.")
    print("CapCraft/Nova are left disabled until their genuine native editor modules are integrated.")

if __name__ == "__main__":
    main()
