#!/usr/bin/env python3
"""Install Ae's first-run agreement gate in the real EffectCraft Android UI."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_FIRST_RUN_USER_AGREEMENT_V1"
UI_SIGNATURE = "fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {"
UI_GATE = """\n        // AE_FIRST_RUN_USER_AGREEMENT_V1
        if !effectcraft_ae_user_agreement(ui.ctx(), &self.session) {
            return;
        }\n"""

HELPER = r'''
// AE_FIRST_RUN_USER_AGREEMENT_V1
const AE_USER_AGREEMENT_KEY: &str = "ae_user_agreement_v1";
const AE_USER_AGREEMENT_TEXT: &str = r#"欢迎使用 Ae。首次使用前，请阅读用户协议和隐私政策摘要。

一、协议接受
首次启动时，您可以选择“同意并继续”或“不同意”。同意后，Ae 会在本机保存接受状态；普通重启、布局切换和覆盖更新不再重复提示。依法需要重新取得同意的重大协议变更，可能再次提示。

二、账号与云服务
使用云账号时，您需要提供 QQ 号或微信号（至少一项）、昵称和密码，并遵守白名单规则。账号服务包括注册、登录、资料管理、账号状态验证及管理员封禁/解封。网络服务可能因网络、运营商或平台维护暂时不可用。

三、本地素材与创作内容
您应确保导入、编辑、保存或分享的图片、视频、音频、字体、工程和插件具有合法使用权限。视频编辑、效果处理和导出主要在设备本地执行；账号登录本身不表示您授权上传工程或媒体。请自行备份重要素材。

四、第三方组件与知识产权
Ae 集成第三方组件、开源库、渲染引擎和云基础设施。其知识产权仍归各自权利人所有，相关许可文本随发行包提供；本协议不替代组件许可。使用时请遵守适用许可，不得侵害第三方权益。

五、使用规范
不得利用 Ae 从事违法活动、侵害他人隐私或知识产权、传播恶意内容、攻击服务或绕过账号安全措施。请妥善保管账号和登录凭据。

六、更新与稳定性
请通过可信渠道获取安装包。不同设备、Android 版本、GPU 驱动和编解码器可能造成兼容性差异；我们会合理维护稳定性，但无法保证所有环境完全没有故障。法律规定不得排除的责任不因本协议而免除。

七、隐私政策摘要
云账号服务会处理 QQ 号/微信号、昵称、密码哈希、头像数据、账号 ID、创建时间和封禁状态/原因；客户端保存登录令牌及账号概况。密码原文不写入 D1，服务端使用 PBKDF2-SHA256 哈希。账号请求通过 HTTPS/WSS 访问 Cloudflare Worker；直连失败时可能经公开代理转发加密隧道，代理运营方可见目标主机名、连接时间和流量规模，但不应解密 TLS 请求正文。Cloudflare 可能处理服务运行所需的网络与安全元数据。本地工程和媒体按当前设计不上传至账号 Worker。

当前仓库尚未定义完整的数据保留期限、自动删除流程和正式隐私联系渠道；不得据此承诺固定删除时间。正式发行前必须补齐运营者名称、联系渠道、保留期限及删除请求流程。详细内容见仓库独立《Ae 隐私政策》。

八、协议生效
点击“同意并继续”表示您已阅读并接受本协议，并确认已获得隐私政策摘要的阅读机会。点击“不同意”将退出软件。本协议不替代隐私政策或第三方组件许可条件。"#;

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
                    egui::ScrollArea::vertical()
                        .id_salt("ae-user-agreement-text")
                        .max_height(body_height)
                        .auto_shrink([false, false])
                        .show(ui, |ui| {
                            ui.add(egui::Label::new(AE_USER_AGREEMENT_TEXT).wrap());
                        });
                    if !save_error.is_empty() {
                        ui.colored_label(egui::Color32::LIGHT_RED, &save_error);
                    }
                    ui.separator();
                    ui.horizontal(|ui| {
                        if ui.button("不同意").clicked() {
                            rejected = true;
                        }
                        if ui.button("同意并继续").clicked() {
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

    # Earlier Android UI patches may legitimately add code inside this method.
    # Anchor only on the stable method signature and inject the gate at the start
    # of its existing body, preserving every pre-existing statement.
    import re
    signature = re.compile(
        r"(?m)^[ \t]*fn\s+ui\s*\(\s*&mut self\s*,\s*"
        r"ui\s*:\s*&mut egui::Ui\s*,\s*"
        r"frame\s*:\s*&mut eframe::Frame\s*\)\s*\{"
    )
    matches = list(signature.finditer(source))
    if len(matches) != 1:
        raise SystemExit(f"EffectcraftApp::ui signature: expected exactly one match, found {len(matches)}")

    impl_anchor = "impl eframe::App for EffectcraftApp {\n"
    if source.count(impl_anchor) != 1:
        raise SystemExit(f"eframe App impl anchor: expected exactly one match, found {source.count(impl_anchor)}")

    match = matches[0]
    source = source[:match.end()] + UI_GATE + source[match.end():]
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
