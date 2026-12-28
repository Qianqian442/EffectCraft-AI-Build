#!/usr/bin/env python3
"""Install Ae's first-run, persistent user-agreement gate in the real egui app."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_USER_AGREEMENT_GATE_V1"
ACCEPTED_FILE = "ae-user-agreement.accepted"
ACCEPTED_VALUE = "v1\n"

AGREEMENT_TEXT = """欢迎使用 Ae。请阅读以下使用规则。

一、协议接受
首次启动时，您需要阅读并选择是否接受本协议。点击“同意并继续”后，Ae 会在本机保存本协议版本的接受状态，普通重启和覆盖更新不再重复提示。若不同意，请选择“不同意”退出软件。

二、软件使用
请遵守适用法律法规，不得利用 Ae 从事违法活动、侵害他人合法权益或破坏软件及网络服务。您应对自己的账号、操作和使用行为负责。

三、素材与创作内容
您导入、编辑、保存或分享的图片、视频、音频、工程及其他素材，应具有合法使用权限。您自行创作内容的相关权利，依适用法律及素材授权情况确定。

四、第三方组件及知识产权
Ae 可能集成依法使用或经授权提供的第三方组件、插件、技术和素材。其原有知识产权归各自权利人所有，使用时仍须遵守适用许可条件。本协议不转让第三方权利，也不改变其许可范围。依法或依许可必须随软件分发的许可证文本及声明仍按要求随安装包提供。

五、账号与网络服务
使用云账号及网络功能时，请妥善保管账号信息。网络服务可能因网络环境、维护或其他不可控因素暂时中断。

六、隐私与数据
软件如处理个人信息，应以单独的隐私政策说明处理目的、范围和方式。本用户协议不代替隐私政策，也不代表对未说明个人信息处理行为的授权。

七、更新与稳定性
Ae 可能持续更新功能、修复问题和优化性能。我们将合理努力维护软件稳定性，但无法保证在所有设备、系统版本和外部组件环境下均完全没有故障。

八、协议变更
普通功能更新不会要求您重复接受本协议。只有在协议发生重大变更且依法需要重新取得同意时，才会再次提示确认。

点击“同意并继续”即表示您已阅读并接受本协议。"""


def patch_source(source: str) -> str:
    if MARKER in source:
        return source

    use_anchor = "use super::clock::AppClock;\n"
    config_import = "use effectcraft_engine::config::ConfigStore;\n"
    if config_import not in source:
        if source.count(use_anchor) != 1:
            raise SystemExit("Ae user agreement: could not locate the app module import anchor")
        source = source.replace(use_anchor, config_import + use_anchor, 1)

    old_ui = """    /// Draw one UI pass through `draw`.
    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        self.draw(ui, frame);
    }"""
    new_ui = """    /// Draw the agreement first; the editor is not constructed until it is accepted.
    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        if !ae_user_agreement_gate(self, ui.ctx()) {
            return;
        }
        self.draw(ui, frame);
    }"""
    if source.count(old_ui) != 1:
        raise SystemExit(
            "Ae user agreement: expected exactly one stable eframe UI callback; "
            f"found {source.count(old_ui)}"
        )

    helper = r'''
// AE_USER_AGREEMENT_GATE_V1
/// Persist acceptance through the app's existing private ConfigStore. The file lives
/// beside prefs/workspaces, so ordinary restarts and in-place APK updates retain it.
fn ae_user_agreement_gate(app: &mut EffectcraftApp, ctx: &egui::Context) -> bool {
    let Some(config) = app.session.config.as_deref() else {
        ae_user_agreement_draw(ctx, Some("无法访问本机设置存储，请重试。"));
        return false;
    };
    if config.read("ae-user-agreement.accepted").as_deref() == Some("v1\n") {
        return true;
    }

    let screen = ctx.content_rect();
    let width = (screen.width() * 0.90).min(460.0).max(200.0_f32.min(screen.width() - 16.0));
    let height = (screen.height() * 0.84).min(620.0).max(190.0_f32.min(screen.height() - 16.0));
    let size = egui::vec2(width, height);
    let mut accepted = false;
    let mut declined = false;
    let save_error = app.ui.status.strip_prefix("协议状态保存失败：").map(str::to_owned);

    // Dim the complete viewport. The editor draw call is skipped until acceptance,
    // so no underlying editor control can receive input while this gate is visible.
    egui::Area::new(egui::Id::new("ae-user-agreement-backdrop"))
        .order(egui::Order::Foreground)
        .fixed_pos(screen.min)
        .show(ctx, |ui| {
            let (rect, _) = ui.allocate_exact_size(screen.size(), egui::Sense::click());
            ui.painter().rect_filled(rect, 0.0, egui::Color32::from_black_alpha(190));
        });

    egui::Window::new("Ae 用户协议")
        .id(egui::Id::new("ae-user-agreement-window"))
        .order(egui::Order::Foreground)
        .fixed_pos(screen.center() - size * 0.5)
        .fixed_size(size)
        .movable(false)
        .collapsible(false)
        .resizable(false)
        .title_bar(false)
        .show(ctx, |ui| {
            ui.set_width((size.x - 28.0).max(160.0));
            ui.vertical_centered(|ui| {
                ui.heading("Ae 用户协议");
                ui.label(egui::RichText::new("首次使用请阅读并选择是否同意").weak().small());
            });
            ui.separator();

            // The body scrolls independently; action buttons remain outside the
            // ScrollArea and therefore stay visible on short phone screens.
            let body_height = (size.y - 126.0).max(52.0);
            egui::ScrollArea::vertical()
                .id_salt("ae-user-agreement-body")
                .max_height(body_height)
                .auto_shrink([false, false])
                .show(ui, |ui| {
                    ui.add(egui::Label::new(AGREEMENT_TEXT).wrap());
                });

            if let Some(error) = save_error.as_deref() {
                ui.colored_label(egui::Color32::LIGHT_RED, error);
            }
            ui.separator();
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui.button("同意并继续").clicked() {
                    accepted = true;
                }
                if ui.button("不同意").clicked() {
                    declined = true;
                }
            });
        });

    if declined {
        ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        return false;
    }
    if accepted {
        match config.write("ae-user-agreement.accepted", "v1\n") {
            Ok(()) => {
                if app.ui.status.starts_with("协议状态保存失败：") {
                    app.ui.status.clear();
                }
                return true;
            },
            Err(error) => {
                app.ui.status = format!("协议状态保存失败：{error}");
                // Repaint immediately so the failure is visible and acceptance is not lost.
                ctx.request_repaint();
            }
        }
    }
    false
}



'''
    agreement_const = 'const AGREEMENT_TEXT: &str = r#"' + AGREEMENT_TEXT + r'"#;\n\n'

    # Draw helper is split out so a missing ConfigStore fails closed without opening the editor.
    fallback = r'''
fn ae_user_agreement_draw(ctx: &egui::Context, error: Option<&str>) {
    let screen = ctx.content_rect();
    let size = egui::vec2(
        (screen.width() * 0.90).min(460.0).max(200.0_f32.min(screen.width() - 16.0)),
        (screen.height() * 0.84).min(620.0).max(190.0_f32.min(screen.height() - 16.0)),
    );
    egui::Window::new("Ae 用户协议")
        .id(egui::Id::new("ae-user-agreement-storage-error"))
        .order(egui::Order::Foreground)
        .fixed_pos(screen.center() - size * 0.5)
        .fixed_size(size)
        .movable(false)
        .collapsible(false)
        .resizable(false)
        .title_bar(false)
        .show(ctx, |ui| {
            ui.heading("Ae 用户协议");
            egui::ScrollArea::vertical().max_height((size.y - 126.0).max(52.0)).show(ui, |ui| {
                ui.add(egui::Label::new(AGREEMENT_TEXT).wrap());
            });
            if let Some(message) = error {
                ui.colored_label(egui::Color32::LIGHT_RED, message);
            }
            ui.separator();
            ui.horizontal(|ui| {
                ui.label("请检查应用设置存储权限后重新启动。");
                if ui.button("退出").clicked() {
                    ctx.send_viewport_cmd(egui::ViewportCommand::Close);
                }
            });
        });
}

'''
    anchor = "impl eframe::App for EffectcraftApp {"
    if source.count(anchor) != 1:
        raise SystemExit("Ae user agreement: expected one eframe::App implementation anchor")
    source = source.replace(old_ui, new_ui, 1)
    source = source.replace(anchor, helper + agreement_const + fallback + "\n" + anchor, 1)
    return source


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    path = root / "crates/ui-egui/src/app.rs"
    if not root.is_dir() or not path.is_file():
        raise SystemExit(f"EFFECTCRAFT_DIR must point to EffectCraft source; missing {path}")
    original = path.read_text(encoding="utf-8")
    updated = patch_source(original)
    if updated != original:
        path.write_text(updated, encoding="utf-8")
    checked = path.read_text(encoding="utf-8")
    required = (
        MARKER,
        "use effectcraft_engine::config::ConfigStore;",
        'config.read("ae-user-agreement.accepted")',
        'config.write("ae-user-agreement.accepted", "v1\\n")',
        'egui::ScrollArea::vertical()',
        'ui.button("同意并继续")',
        'ui.button("不同意")',
        "self.draw(ui, frame);",
    )
    missing = [token for token in required if token not in checked]
    if missing:
        raise SystemExit("Ae user agreement verification failed: " + ", ".join(missing))
    if checked.index("if !ae_user_agreement_gate(self, ui.ctx())") > checked.index("self.draw(ui, frame);"):
        raise SystemExit("Ae user agreement gate must run before editor rendering.")
    print("Installed and verified the first-run Ae agreement gate with persistent acceptance and fixed visible actions.")


if __name__ == "__main__":
    main()
