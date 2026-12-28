#!/usr/bin/env python3
"""Install Ae's first-run agreement gate in the real EffectCraft Android UI."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_FIRST_RUN_USER_AGREEMENT_V1"
UI_METHOD = """    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        self.draw(ui, frame);
    }
"""
REPLACEMENT = """    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        // AE_FIRST_RUN_USER_AGREEMENT_V1
        if !effectcraft_ae_user_agreement(ui.ctx(), &self.session) {
            return;
        }
        self.draw(ui, frame);
    }
"""

HELPER = r'''
// AE_FIRST_RUN_USER_AGREEMENT_V1
const AE_USER_AGREEMENT_KEY: &str = "ae_user_agreement_v1";
const AE_USER_AGREEMENT_TEXT: &str = r#"欢迎使用 Ae。首次使用前，请阅读以下协议。

一、协议接受
首次启动时，您可以选择“同意并继续”或“不同意”。同意后，Ae 会在本机保存接受状态；普通重启、布局切换和覆盖更新不再重复提示。重大协议变更依法需要重新取得同意时，可能再次提示。

二、合法使用
请遵守适用法律法规，不得利用 Ae 从事违法活动或侵害他人合法权益。您应对自己的账号、操作及通过软件进行的活动负责。

三、素材与创作内容
您应确保导入、编辑、保存或分享的图片、视频、音频、工程及其他素材具有合法使用权限。您自行创作的作品，其相关权利依适用法律及素材授权情况确定。

四、第三方组件及知识产权
Ae 可能包含依法使用或经授权集成的第三方组件、插件和相关技术。相关组件的知识产权仍归各自权利人所有；集成或提供使用入口不代表 Ae 取得其所有权，也不改变其原有许可条件。您使用相关组件时应遵守适用授权，不得侵害第三方合法权益。

五、账号与网络服务
使用云账号或网络功能时，请妥善保管账号信息。网络服务可能因网络环境、维护或其他不可控因素暂时不可用。

六、更新与稳定性
Ae 可能持续更新功能、修复问题和优化性能。请通过可信渠道获取安装包。软件会合理维护稳定性，但无法保证在所有设备和外部环境下均完全没有故障。

七、协议生效
点击“同意并继续”即表示您已阅读并接受本协议。点击“不同意”将退出软件。本协议不替代依法需要提供的隐私政策或第三方组件许可条件。"#;

/// Return true only after the user's acceptance has been durably written.
fn effectcraft_ae_user_agreement(ctx: &egui::Context, session: &effectcraft_engine::Session) -> bool {
    if session.config.as_ref()
        .and_then(|store| store.read(AE_USER_AGREEMENT_KEY))
        .as_deref() == Some("accepted")
    {
        return true;
    }

    let screen = ctx.content_rect();
    if screen.width() <= 0.0 || screen.height() <= 0.0 {
        return false;
    }
    // Keep the dialog within 85% of the available screen height. The text scrolls
    // independently; the decision row is outside the ScrollArea and stays visible.
    let width = (screen.width() * 0.90).min(440.0).max(180.0_f32.min(screen.width() - 16.0));
    let height = (screen.height() * 0.85).min(620.0).max(160.0_f32.min(screen.height() - 16.0));
    let body_height = (height - 132.0).max(56.0);
    let position = screen.center() - egui::vec2(width * 0.5, height * 0.5);
    let error_id = egui::Id::new("ae-user-agreement-save-error");
    let read_id = egui::Id::new("ae-user-agreement-read-to-end");
    let save_error = ctx.data(|data| data.get_temp::<String>(error_id)).unwrap_or_default();
    let mut accepted = false;
    let mut rejected = false;

    egui::Area::new(egui::Id::new("ae-user-agreement-overlay"))
        .order(egui::Order::Foreground)
        .fixed_pos(position)
        .interactable(true)
        .show(ctx, |ui| {
            egui::Frame::window(ui.style()).show(ui, |ui| {
                let content_width = (width - 24.0).max(1.0);
                ui.set_min_width(content_width);
                ui.set_max_width(content_width);
                ui.set_max_height((height - 24.0).max(1.0));
                ui.vertical(|ui| {
                    ui.heading("Ae 用户协议");
                    ui.separator();
                    let scroll_output = egui::ScrollArea::vertical()
                        .id_salt("ae-user-agreement-text")
                        .max_height(body_height)
                        .auto_shrink([false, false])
                        .show(ui, |ui| {
                            ui.add(egui::Label::new(AE_USER_AGREEMENT_TEXT).wrap());
                        });
                    let reached_end = scroll_output.content_size.y <= scroll_output.inner_rect.height() + 2.0
                        || scroll_output.state.clamped_offset().y + scroll_output.inner_rect.height()
                            >= scroll_output.content_size.y - 4.0;
                    if reached_end {
                        ctx.data_mut(|data| data.insert_temp(read_id, true));
                    }
                    let has_read = ctx.data(|data| data.get_temp::<bool>(read_id).unwrap_or(false));
                    if !has_read {
                        ui.label(egui::RichText::new("请向下滚动至协议末尾，再点击同意。").weak().small());
                    }
                    if !save_error.is_empty() {
                        ui.colored_label(egui::Color32::LIGHT_RED, &save_error);
                    }
                    ui.separator();
                    ui.horizontal(|ui| {
                        if ui.button("不同意").clicked() {
                            rejected = true;
                        }
                        if ui.add_enabled(has_read, egui::Button::new("同意并继续")).clicked() {
                            match session.config.as_ref() {
                                Some(store) => match store.write(AE_USER_AGREEMENT_KEY, "accepted") {
                                    Ok(()) => accepted = true,
                                    Err(error) => {
                                        ctx.data_mut(|data| data.insert_temp(
                                            error_id,
                                            format!("无法保存协议同意状态，请重试：{error}"),
                                        ));
                                    }
                                },
                                None => {
                                    ctx.data_mut(|data| data.insert_temp(
                                        error_id,
                                        "当前设备暂时无法保存协议状态，请稍后重试。".to_owned(),
                                    ));
                                }
                            }
                        }
                    });
                });
            });
        });

    if rejected {
        ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        return false;
    }
    accepted
}
'''

def patch_source(source: str) -> str:
    if MARKER in source:
        return source
    if source.count(UI_METHOD) != 1:
        raise SystemExit(f"EffectcraftApp::ui anchor: expected exactly one match, found {source.count(UI_METHOD)}")
    impl_anchor = "impl eframe::App for EffectcraftApp {\n"
    if source.count(impl_anchor) != 1:
        raise SystemExit(f"eframe App impl anchor: expected exactly one match, found {source.count(impl_anchor)}")
    source = source.replace(UI_METHOD, REPLACEMENT, 1)
    return source.replace(impl_anchor, HELPER + "\n" + impl_anchor, 1)

def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    path = root / "crates/ui-egui/src/app.rs"
    if not root.is_dir() or not path.is_file():
        raise SystemExit(f"EFFECTCRAFT_DIR must point to EffectCraft source; missing {path}")
    source = path.read_text(encoding="utf-8")
    updated = patch_source(source)
    if updated != source:
        path.write_text(updated, encoding="utf-8")
        print("Installed the first-run Ae agreement gate with persistent consent and a fixed, visible decision row.")
    else:
        print("The first-run Ae agreement gate is already installed.")

if __name__ == "__main__":
    main()
