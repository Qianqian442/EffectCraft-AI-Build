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
云账号服务会处理 QQ 号/微信号、昵称、密码哈希、头像数据、账号 ID、创建时间和封禁状态/原因；客户端保存登录令牌及账号概况。密码原文不写入 D1，服务端使用 PBKDF2-SHA256 哈希。账号请求通过 HTTPS/WSS 访问 Cloudflare Worker；直连失败时可能经公开代理转发加密隧道，代理运营方可见目标主机名、连接时间和流量规模，但不应解密 TLS 请求正文。Cloudflare 可能处理服务运行所需的网络与安全元数据。本地工程和媒体不会因账号注册、登录或资料验证而上传至账号 Worker。原生 AM/CapCraft 布局可能在您主动使用对应功能时下载 AI 模型或字体；CapCraft 在线素材搜索会将搜索词发送到您选择的素材服务。

当前仓库尚未定义完整的数据保留期限、自动删除流程和正式隐私联系渠道；不得据此承诺固定删除时间。正式发行前必须补齐运营者名称、联系渠道、保留期限及删除请求流程。详细内容见仓库独立《Ae 隐私政策》。

八、协议生效
点击“同意并继续”表示您已阅读并接受本协议，并确认已获得隐私政策摘要的阅读机会。点击“不同意”将退出软件。本协议不替代隐私政策或第三方组件许可条件。"#;

const AE_PRIVACY_POLICY_TEXT: &str = r#"1. 处理范围
Ae 的视频编辑、效果处理和导出主要在 Android 设备本地执行。云账号 Worker 用于注册、登录、资料管理、账号状态验证、白名单检查及管理员账号管理；本地编辑和导出不调用该 Worker。

2. 处理的信息
云账号服务处理 QQ 号或微信号（至少一项）、昵称、密码哈希、头像字段（avatar_url 可为空、JPEG data URI 或 HTTP(S) URL）、账号 ID、创建时间、封禁截止时间和封禁原因。客户端在本机配置存储中保存登录令牌及账号概况。管理员登录密码由 Worker Secret ADMIN_PASSWORD 提供，JWT 签名密钥由 JWT_SECRET 提供；两者不属于账号 D1 表字段。管理员白名单表保存类型、原始值、规范化值、创建时间和操作者；账号服务开关表保存启用状态、变更时间和操作者。密码原文不写入 D1。当前新建密码使用 PBKDF2-SHA256（100,000 次迭代）；服务兼容历史 210,000 次迭代哈希，旧哈希在成功登录后迁移到当前参数。
Worker 接收处理请求所需的方法、路径、授权头和请求体。Cloudflare 网络基础设施可能处理 IP 地址、时间戳、请求元数据和安全日志。当前仓库没有证明客户端收集广告 ID、通讯录、精确位置或设备指纹。

3. 使用目的
上述信息用于创建和验证账号、维持登录会话、校验白名单、更新昵称/头像、处理封禁与服务开关、阻止未授权访问和维护服务。不得将账号资料用于无关广告画像或出售个人信息。

4. 存储与第三方
账号数据存储于 Cloudflare D1；密码计算由 Durable Objects 承载；账号状态推送使用 Durable Object WebSocket。Cloudflare 作为基础设施提供方处理运行、网络和安全所需元数据。具体处理地点、跨境传输机制和平台保留规则以实际 Cloudflare 账户配置及其最新政策为准。
客户端通过 HTTPS/WSS 连接 Worker。直连失败时可能经公开 HTTP CONNECT/SOCKS5 节点转发加密字节流。代理运营方可能看到 Worker 主机名、连接时间和流量规模；按当前 TLS 校验设计，不应读取加密请求正文。公开代理为不受 Ae 控制的第三方，无法保证其可用性或隐私实践。

5. 本地素材
导入的工程、图片、视频、音频、效果参数和导出文件主要在设备本地编辑、渲染和导出。登录、注册或账号资料验证不会把这些项目文件或媒体上传至 Ae 账号 Worker。该说明不代表应用的所有功能都完全离线，也不代表应用不会为用户主动选择的在线功能发出网络请求。

- AbsentMotion 原生布局的 AI 模型按功能需要下载。当前源代码列出的模型包括 RIFE、Real-ESRGAN、抠图/修复、文字检测识别及音频处理模型；下载来源包含 GitHub Releases 和固定版本的 GitHub Raw 文件地址。下载代码会核对预期文件大小和 SHA-256，模型写入应用数据目录供本地推理使用。
- CapCraft 原生布局的模型按需下载，优先使用 Concat 项目的 GitHub Releases 镜像，并可按来源偏好尝试 Hugging Face、hf-mirror.com 或用户配置的自定义模型镜像。下载完成后按模型清单中的摘要校验；模型推理在设备本地运行。
- CapCraft 的字体功能可从 Google Fonts 下载字体。在线素材搜索会把用户输入的搜索词发送给用户所选的 Wikimedia Commons、NASA、Internet Archive 或 Unsplash 服务；用户主动打开的外部网站也由对应网站处理请求。
- CapCraft 源代码包含检查 Concat GitHub Releases 的更新接口；AbsentMotion 源代码保留应用内更新检查/下载流程。Ae 集成构建会移除部分外部浏览器跳转，但不等同于移除全部模型下载/更新代码。
- Ae 内置 DeepSeek 使用本地推理；模型文件需通过模型包下载/导入流程取得，导入后保存在应用私有目录。推理提示词由本地模型处理，不发送到 Ae 账号 Worker。

模型/字体/素材与更新请求可能向相应服务暴露 IP 地址、请求时间、请求路径等标准网络元数据；素材搜索还会向所选素材服务发送搜索词。除用户明确选择的在线服务外，Ae 不应将用户的工程或媒体作为模型下载请求内容发送。

6. 保存期限与删除
当前仓库没有定义完整的数据保存期限、自动清理周期或用户自助删除流程，因此不承诺固定保留天数或自动删除时间。正式发行前，运营者必须确定账号注销后的资料期限、Worker/Cloudflare 日志期限、备份清除规则，并提供可实际使用的删除申请流程。

7. 安全措施
当前实现通过 HTTPS/WSS 访问账号 Worker，使用 JWT 签名令牌，密码哈希由独立 Durable Object 处理，D1 不保存密码明文。客户端直连优先；直连失败时，账号流量可通过公开 HTTP CONNECT/SOCKS5 节点转发为字节隧道，TLS 证书和主机名仍由客户端针对最终 Worker 端到端校验，不信任代理 CA，也不将账号请求降级为明文 HTTP。代理运营方仍可能看见目标主机名、连接时间和流量规模。当前 Wrangler 配置启用 Worker Observability；具体日志与保留期限取决于实际 Cloudflare 账户配置，仓库没有给出固定天数。任何措施均不能保证绝对安全。

8. 用户权利与联系渠道
用户可依法请求查询、更正或删除个人信息。仓库尚未配置运营者法定名称、隐私邮箱或应用内请求入口；正式发行前必须补齐运营者名称、联系地址、请求渠道、身份核验方式、处理时限及申诉路径。在渠道补齐前，不得把 GitHub Issue 或开发者个人账号作为正式隐私请求渠道。

9. Android 权限与合并清单
AbsentMotion 原始 Android Manifest 声明 INTERNET、ACCESS_NETWORK_STATE、ACCESS_LOCAL_NETWORK、媒体读取、CAMERA、RECORD_AUDIO、通知、唤醒锁、前台服务和安装包权限。CapCraft 原始 Manifest 声明 INTERNET、媒体读取、RECORD_AUDIO、前台服务、通知及屏幕录制所需的 MediaProjection 前台服务类型。Ae 的 AAR 转换规则要求移除 CAMERA、RECORD_AUDIO、FOREGROUND_SERVICE_MICROPHONE、ACCESS_LOCAL_NETWORK、REQUEST_INSTALL_PACKAGES 和 UPDATE_PACKAGES_WITHOUT_USER_ACTION；AAR 与最终 APK 验证脚本会检查这些禁止项不得泄漏。CapCraft 的 ScreenRecordService 保留 mediaProjection 类型，但不保留 microphone 类型。媒体读取、通知和其他必要权限仍以合并清单及 Android 系统授权界面为准。
此前 ACCESS_LOCAL_NETWORK 尚未被转换脚本和验收脚本覆盖；本次将它纳入禁止清单。只有新的 AAR 验证和最终 APK 合并 Manifest 验证均通过后，才能确认最终发行 APK 不再请求该权限。

10. 未成年人及政策更新
Ae 并非专为儿童设计。未成年人使用云账号功能应遵守适用地区的监护人同意要求。政策变更将更新版本日期；依法需要时在应用内重新告知并征求同意。

正式发行前必须补齐：运营者法定名称、隐私联系邮箱/应用内入口、联系地址、账号与日志保留期限、注销/删除流程及目标发行地区的合规复核。"#;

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
                            ui.separator();
                            ui.heading("Ae 隐私政策");
                            ui.add(egui::Label::new(AE_PRIVACY_POLICY_TEXT).wrap());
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
