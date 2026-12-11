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
    print("Added a Home upper-corner 工具 menu for project import/export, effect/desktop plug-in import and workspace switching.")
    print("CapCraft/Nova are left disabled until their genuine native editor modules are integrated.")

if __name__ == "__main__":
    main()
