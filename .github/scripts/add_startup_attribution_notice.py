#!/usr/bin/env python3
"""Install Ae's first-launch user agreement in the actual Android app source."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "AE_FIRST_LAUNCH_USER_AGREEMENT_V1"
AGREEMENT = r"""
一、协议接受
首次使用 Ae 前，请阅读本协议。点击“同意并继续”表示你接受本协议。Ae 只在本机保存协议版本及同意状态，用于避免重复提示。

二、软件使用
请遵守所在地适用法律法规，不得利用 Ae 从事违法活动、侵害他人合法权益，或恶意破坏软件及服务的正常运行。你应对自己的账号、操作及使用行为负责。

三、素材与创作内容
你导入、制作、编辑或分享的图片、视频、音频、工程及其他内容，应由你拥有合法使用权限。你创作内容的相关权利，依适用法律及所使用素材的授权情况确定。

四、第三方组件及知识产权
Ae 可能集成依法使用或获授权的第三方组件、插件及技术。相关组件的知识产权归各自权利人所有；集成不代表 Ae 取得其权利，也不改变其原有许可条件。你使用相关组件时应遵守适用的授权要求，不得侵犯第三方合法权益。

五、账号与网络功能
使用云账号及网络功能时，请妥善保管账号信息。网络服务可能因网络环境、维护或其他不可控因素暂时中断。不得利用账号从事违法或违规活动。

六、更新与稳定性
Ae 可能持续更新功能、修复问题及优化性能。请通过可信渠道获取安装包。我们会合理维护软件稳定性，但不同设备、系统版本及外部组件环境可能存在差异。

七、协议变更
一般功能更新不会要求你重复同意本协议。若协议发生重大变更且依法需要重新取得同意，Ae 才会再次提示确认。

八、其他
本协议未尽事项按照适用法律法规处理。本协议自你点击“同意并继续”后生效。隐私信息处理规则另由隐私政策说明。
""".strip()


def build_helper() -> str:
    return r'''
// AE_FIRST_LAUNCH_USER_AGREEMENT_V1
/// A blocking, scrollable first-launch agreement. Acceptance is persisted through
/// the app's ConfigStore so normal restarts and in-place APK updates do not prompt again.
fn ae_first_launch_user_agreement(ctx: &egui::Context, app: &mut EffectcraftApp) {
    const AGREEMENT_KEY: &str = "ae-user-agreement-v1";
    let state_id = egui::Id::new("ae-user-agreement-state-v1");
    let read_id = egui::Id::new("ae-user-agreement-read-v1");

    let mut state = ctx.data(|data| data.get_temp::<u8>(state_id).unwrap_or(0));
    if state == 0 {
        let accepted = app.session.config.as_ref()
            .and_then(|store| store.read(AGREEMENT_KEY))
            .as_deref() == Some("accepted");
        state = if accepted { 1 } else { 2 };
        ctx.data_mut(|data| data.insert_temp(state_id, state));
    }
    if state == 1 {
        return;
    }

    let can_persist = app.session.config.is_some();
    let screen = ctx.content_rect();
    let dialog_width = (screen.width() - 24.0).clamp(180.0, 440.0);
    // Keep the complete dialog below 85% of the available screen height. The
    // scroll area gets the flexible middle; action buttons remain outside it.
    let body_height = (screen.height() * 0.85 - 190.0).max(72.0);
    let mut accept_clicked = false;
    let mut decline_clicked = false;
    let mut storage_error: Option<String> = None;

    egui::Modal::new(egui::Id::new("ae-first-launch-user-agreement-modal"))
        .show(ctx, |ui| {
            ui.set_min_width(dialog_width);
            ui.set_max_width(dialog_width);
            ui.heading("Ae 用户协议");
            ui.label("首次启动需要确认一次。请滚动阅读完整内容后再选择。");
            ui.add_space(4.0);

            let output = egui::ScrollArea::vertical()
                .id_salt("ae-user-agreement-scroll")
                .max_height(body_height)
                .show(ui, |ui| {
                    ui.add(egui::Label::new(
                        "一、协议接受\n首次使用 Ae 前，请阅读本协议。点击“同意并继续”表示你接受本协议。Ae 只在本机保存协议版本及同意状态，用于避免重复提示。\n\n二、软件使用\n请遵守所在地适用法律法规，不得利用 Ae 从事违法活动、侵害他人合法权益，或恶意破坏软件及服务的正常运行。你应对自己的账号、操作及使用行为负责。\n\n三、素材与创作内容\n你导入、制作、编辑或分享的图片、视频、音频、工程及其他内容，应由你拥有合法使用权限。你创作内容的相关权利，依适用法律及所使用素材的授权情况确定。\n\n四、第三方组件及知识产权\nAe 可能集成依法使用或获授权的第三方组件、插件及技术。相关组件的知识产权归各自权利人所有；集成不代表 Ae 取得其权利，也不改变其原有许可条件。你使用相关组件时应遵守适用的授权要求，不得侵犯第三方合法权益。\n\n五、账号与网络功能\n使用云账号及网络功能时，请妥善保管账号信息。网络服务可能因网络环境、维护或其他不可控因素暂时中断。不得利用账号从事违法或违规活动。\n\n六、更新与稳定性\nAe 可能持续更新功能、修复问题及优化性能。请通过可信渠道获取安装包。我们会合理维护软件稳定性，但不同设备、系统版本及外部组件环境可能存在差异。\n\n七、协议变更\n一般功能更新不会要求你重复同意本协议。若协议发生重大变更且依法需要重新取得同意，Ae 才会再次提示确认。\n\n八、其他\n本协议未尽事项按照适用法律法规处理。本协议自你点击“同意并继续”后生效。隐私信息处理规则另由隐私政策说明。"
                    ).wrap());
                });

            let reached_end = output.content_size.y <= output.inner_rect.height() + 2.0
                || output.state.clamped_offset().y + output.inner_rect.height()
                    >= output.content_size.y - 4.0;
            if reached_end {
                ctx.data_mut(|data| data.insert_temp(read_id, true));
            }
            let has_read = ctx.data(|data| data.get_temp::<bool>(read_id).unwrap_or(false));

            ui.separator();
            ui.horizontal(|ui| {
                if ui.button("不同意").clicked() {
                    decline_clicked = true;
                }
                if ui.add_enabled(can_persist && has_read, egui::Button::new("同意并继续")).clicked() {
                    accept_clicked = true;
                }
            });
            if !has_read {
                ui.small("请向下滚动至协议末尾，解锁同意按钮。");
            }
            if !can_persist {
                ui.colored_label(
                    egui::Color32::LIGHT_RED,
                    "当前设备无法保存协议状态，请稍后重试；未保存成功前不能进入软件。",
                );
            }
        });

    if decline_clicked {
        ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        return;
    }
    if accept_clicked {
        if let Some(store) = app.session.config.as_ref() {
            match store.write(AGREEMENT_KEY, "accepted") {
                Ok(()) => {
                    ctx.data_mut(|data| {
                        data.insert_temp(state_id, 1_u8);
                        data.insert_temp(read_id, false);
                    });
                    app.ui.status = "已接受 Ae 用户协议。".to_string();
                }
                Err(error) => {
                    storage_error = Some(format!("无法保存协议同意状态：{error}"));
                }
            }
        }
    }
    if let Some(error) = storage_error {
        app.ui.status = error;
    }
}
'''
    return helper


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    path = root / "crates/ui-egui/src/app.rs"
    if not root.is_dir() or not path.is_file():
        raise SystemExit(f"EFFECTCRAFT_DIR must point to EffectCraft source; missing {path}")

    source = path.read_text(encoding="utf-8")
    if MARKER not in source:
        draw_call = "self.draw(ui, frame);"
        if source.count(draw_call) != 1:
            raise SystemExit(f"agreement call: expected one stable draw call, found {source.count(draw_call)}")
        source = source.replace(
            draw_call,
            draw_call + "\n        ae_first_launch_user_agreement(ui.ctx(), self);",
            1,
        )
        impl_anchor = "impl EffectcraftApp {"
        if source.count(impl_anchor) != 1:
            raise SystemExit("agreement helper: expected one EffectcraftApp implementation anchor")
        source = source.replace(impl_anchor, build_helper() + "\n" + impl_anchor, 1)
        path.write_text(source, encoding="utf-8")

    result = path.read_text(encoding="utf-8")
    required = [
        MARKER,
        "ae_first_launch_user_agreement(ui.ctx(), self);",
        'store.read(AGREEMENT_KEY)',
        'store.write(AGREEMENT_KEY, "accepted")',
        'egui::Modal::new',
        'egui::ScrollArea::vertical()',
        'egui::Button::new("同意并继续")',
        'ctx.send_viewport_cmd(egui::ViewportCommand::Close)',
    ]
    missing = [token for token in required if token not in result]
    if missing:
        raise SystemExit(f"first-launch agreement patch incomplete: {missing}")
    if "effectcraft_startup_attribution_notice" in result:
        raise SystemExit("obsolete startup attribution notice remains in app.rs")
    print("Installed and verified Ae's first-launch agreement.")
    print("Acceptance is persisted via ConfigStore; the modal blocks the editor; scroll and fixed action buttons are separate.")


if __name__ == "__main__":
    main()
