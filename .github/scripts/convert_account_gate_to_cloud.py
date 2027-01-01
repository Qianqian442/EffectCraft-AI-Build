#!/usr/bin/env python3
"""Convert the generated account gate to HTTPS + push-only ban/unban events."""
# The APK build fails closed unless this converter removes all LAN and P2P transport code.
from __future__ import annotations

import os
import re
from pathlib import Path


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"])
    account_path = root / "crates/ui-egui/src/account.rs"
    if not account_path.is_file():
        raise SystemExit("Run add_home_lan_account_gate.py before this account patch.")
    source = account_path.read_text(encoding="utf-8")
    api_url = os.environ.get("AE_ACCOUNT_API_URL", "").strip().rstrip("/")
    if not api_url.startswith("https://") or not (api_url.endswith(".workers.dev") or api_url.endswith(".pages.dev")):
        raise SystemExit(
            "AE_ACCOUNT_API_URL must be a verified HTTPS Cloudflare workers.dev or pages.dev URL."
        )

    source = replace_once(
        source,
        "//! Home-Wi-Fi-only account gate. The account API is intentionally fail-closed:\n"
        "//! when a saved account cannot be checked against the home server, the editor stays locked.",
        "//! EFFECTCRAFT_CLOUDFLARE_ACCOUNT_GATE_V1\n"
        "//! Cloud account gate. The account API is intentionally fail-closed:\n"
        "//! when a saved account cannot be checked against the cloud server, the editor stays locked.",
        "module documentation",
    )
    base64_import = "use base64::Engine as _;\n"
    if base64_import in source:
        old_imports = (
            "use std::io::{Read, Write};\n"
            "use std::net::{TcpStream, ToSocketAddrs};\n"
            "use std::sync::mpsc::{self, Receiver, TryRecvError};\n"
            "use std::sync::atomic::{AtomicBool, Ordering};\n"
            "use std::time::{Duration, SystemTime, UNIX_EPOCH};\n"
            + base64_import
        )
        new_imports = (
            "use std::sync::mpsc::{self, Receiver, TryRecvError};\n"
            "use std::sync::atomic::{AtomicBool, Ordering};\n"
            "use std::time::{Duration, SystemTime, UNIX_EPOCH};\n"
            + base64_import
            + "use tungstenite::client::IntoClientRequest;\n"
            "use tungstenite::http::HeaderValue;\n"
            "use tungstenite::Message;\n"
        )
    else:
        old_imports = (
            "use std::io::{Read, Write};\n"
            "use std::net::{TcpStream, ToSocketAddrs};\n"
            "use std::sync::mpsc::{self, Receiver, TryRecvError};\n"
            "use std::sync::atomic::{AtomicBool, Ordering};\n"
            "use std::time::{Duration, SystemTime, UNIX_EPOCH};\n"
        )
        new_imports = (
            "use std::sync::mpsc::{self, Receiver, TryRecvError};\n"
            "use std::sync::atomic::{AtomicBool, Ordering};\n"
            "use std::time::{Duration, SystemTime, UNIX_EPOCH};\n"
            "use tungstenite::client::IntoClientRequest;\n"
            "use tungstenite::http::HeaderValue;\n"
            "use tungstenite::Message;\n"
        )
    source = replace_once(source, old_imports, new_imports, "cloud client imports")
    source = replace_once(
        source,
        'const DEFAULT_SERVER: &str = "p2p://auto";',
        f'const DEFAULT_SERVER: &str = "{api_url}";',
        "Cloudflare account API URL",
    )
    source = replace_once(
        source,
        "    pending: Option<Receiver<Result<HttpResult, String>>>,\n"
        "    pending_action: Option<Action>,",
        "    pending: Option<Receiver<Result<HttpResult, String>>>,\n"
        "    pending_action: Option<Action>,\n"
        "    events: Option<Receiver<Result<Value, String>>>,\n"
        "    event_sender: Option<mpsc::Sender<Result<Value, String>>>,\n"
        "    event_started: bool,\n"
        "    node_event_started: bool,\n"
        "    notification_pending: Option<String>,",
        "account event state fields",
    )
    source = replace_once(
        source,
        "            pending: None,\n"
        "            pending_action: None,",
        "            pending: None,\n"
        "            pending_action: None,\n"
        "            events: None,\n"
            "            event_sender: None,\n"
        "            event_started: false,\n"
        "            node_event_started: false,\n"
        "            notification_pending: None,",
        "account event state initialization",
    )
    source = replace_once(
        source,
        '                    self.server_url = if saved.server_url.starts_with("p2p://") {\n'
        "                        saved.server_url\n"
        "                    } else {\n"
        "                        DEFAULT_SERVER.to_string()\n"
        "                    };\n"
        "                    if !saved.token.is_empty() {\n"
        "                        self.token = Some(saved.token);\n"
        "                    }",
        '                    if saved.server_url == self.server_url {\n'
        "                        if !saved.token.is_empty() {\n"
        "                            self.token = Some(saved.token);\n"
        "                        }\n"
        "                    }",
        "discard old LAN token and restore cloud token only",
    )
    source = re.sub(
        r"(?m)^\\s*// Save a changed administrator address before verifying the existing token,\\n"
        r"\\s*// so an upgraded LAN account can complete its one-time P2P identity pairing\\.\\n",
        "",
        source,
    )
    source = source.replace("node_event_started", "service_event_started")
    source = source.replace("start_node_events", "start_service_events")
    source = source.replace("online phone node", "authenticated online Ae session")
    source = source.replace("node-event thread", "service-event thread")
    source = source.replace(
        'self.status = "正在连接家中的账号服务器…".to_string();',
        'self.status = "正在连接云端账号服务器…".to_string();',
    )
    source = source.replace(
        'self.status = "正在连接管理员账号节点…".to_string();',
        'self.status = "正在连接云端账号服务器…".to_string();',
    )
    source = source.replace(
        'ui.label("通过 P2P 自动连接管理员手机账号节点");',
        'ui.label("通过 Cloudflare HTTPS 云端服务连接账号");',
    )
    source = source.replace(
        'ui.label("账号节点连接方式");',
        'ui.label("云端账号服务地址");',
    )
    source = source.replace(
        'ui.small("请首次填写管理版复制的完整 p2p://管理员节点ID。为防止假节点窃取密码，未固定管理员身份前不会发送账号密码；保存后以后自动连接，无需逐次审批。");',
        'ui.small("此地址由构建配置自动设置，主 APK 直接通过 HTTPS 连接 Cloudflare 账号服务器。");',
    )
    source = source.replace(
        'ui.label("管理员手机账号节点当前无法连接。为防止离线绕过封禁，软件暂时保持锁定。");',
        'ui.label("Cloudflare 账号服务当前无法连接。为防止离线绕过封禁，软件暂时保持锁定。");',
    )
    source = source.replace(
        'ui.label("请粘贴管理版“复制管理员节点 ID”得到的完整 p2p://地址；同 Wi-Fi 优先直连，跨网络自动尝试打洞和公共中继。");',
        'ui.label("主 APK 直接连接 Cloudflare 账号服务器失败，请检查网络后重试。");',
    )
    source = source.replace(
        'ui.label("管理员节点地址");',
        'ui.label("云端账号服务");',
    )
    source = source.replace(
        'ui.text_edit_singleline(&mut app.account.server_url);',
        'ui.label("服务器连接地址已隐藏，系统会自动选择连接线路");',
    )
    source = source.replace(
        'ui.label(&app.account.server_url);',
        'ui.label("正在安全验证账号，请稍候…");',
    )

    # Hide the configured endpoint from every account-state UI branch, including
    # restored-session verification and unavailable/retry screens. Keep the URL
    # only in AccountState for internal HTTPS requests and token persistence.
    source = re.sub(
        r'(?m)^([ \t]*)ui\.(?:label|small|weak|monospace|text_edit_singleline)\([^;\n]*server_url[^;\n]*\);',
        r'\1ui.label("服务器连接地址已隐藏，系统会自动选择连接线路");',
        source,
    )
    source = source.replace(
        'ui.label(&app.account.status);',
        'ui.label(safe_account_status(&app.account));',
    )
    safe_status_helper = r"""
fn safe_account_status(account: &AccountState) -> String {
    let mut status = account.status.clone();
    let endpoint = account.server_url.trim();
    if !endpoint.is_empty() {
        status = status.replace(endpoint, "服务器地址已隐藏");
        if let Some((_, authority)) = endpoint.split_once("://") {
            let host = authority.split('/').next().unwrap_or(authority);
            if !host.is_empty() {
                status = status.replace(host, "服务器地址已隐藏");
            }
        }
    }
    status
}
"""
    if "fn safe_account_status(" not in source:
        source = replace_once(
            source,
            "pub(crate) fn show(app: &mut EffectcraftApp, ctx: &egui::Context) {",
            safe_status_helper + "\npub(crate) fn show(app: &mut EffectcraftApp, ctx: &egui::Context) {",
            "privacy-safe account status renderer",
        )
    show_start = source.find("pub(crate) fn show(")
    if show_start < 0:
        raise SystemExit("Account UI entry point was not found during server-address privacy check.")
    account_ui = source[show_start:]
    if re.search(
        r'(?m)^\s*ui\.(?:label|small|weak|monospace|text_edit_singleline)\([^;\n]*server_url',
        account_ui,
    ):
        raise SystemExit("A visible account UI control still references the internal server URL.")
    source = source.replace(
        'self.status = format!("云端账号服务器连接超时或失败：{error}");',
        'self.status = format!("连接云端账号服务器失败：{error}");',
    )
    source = replace_once(
        source,
        'self.status = format!("无法连接家中的账号服务器：{error}");',
        'self.status = format!("无法连接云端账号服务器：{error}");',
        "home-server network error message",
    )
    if "无法连接家中的账号服务器" in source:
        raise SystemExit("A home-server-only error message remains in the Cloudflare account client.")
    source = source.replace(
        'ui.button("保存节点地址并重新连接")',
        'ui.button("重新检测连接")',
    )
    source = source.replace(
        'if ui.add_enabled(app.account.pending.is_none(), egui::Button::new("重新检测连接")).clicked() {\n'
        '                app.account.retry(config);\n'
        '            }',
        'if app.account.status.contains("云端账号服务器已由管理员关闭") {\n'
        '                if ui.button("OK").clicked() {\n'
        '                    ctx.send_viewport_cmd(egui::ViewportCommand::Close);\n'
        '                }\n'
        '            } else if ui.add_enabled(app.account.pending.is_none(), egui::Button::new("重新检测连接")).clicked() {\n'
        '                app.account.retry(config);\n'
        '            }',
    )
    source = source.replace(
        '                        self.last_verified = Some(std::time::Instant::now());\n',
        "",
    )

    live_event_methods = r'''
    fn start_events(&mut self) {
        if self.event_started {
            return;
        }
        let Some(token) = self.token.clone() else { return; };
        let base = self.server_url.trim_end_matches('/')
            .replacen("https://", "wss://", 1);
        let ws_url = format!("{base}/v1/events");
        let (tx, rx) = mpsc::channel();
        self.events = Some(rx);
        self.event_sender = Some(tx.clone());
        self.event_started = true;
        std::thread::spawn(move || {
            let mut reconnect_delay = 3u64;
            loop {
                let mut request = match ws_url.clone().into_client_request() {
                    Ok(request) => request,
                    Err(error) => {
                        let _ = tx.send(Err(format!("实时通知地址无效：{error}")));
                        std::thread::sleep(Duration::from_secs(reconnect_delay));
                        reconnect_delay = (reconnect_delay * 2).min(600);
                        continue;
                    }
                };
                let authorization = match HeaderValue::from_str(&format!("Bearer {token}")) {
                    Ok(value) => value,
                    Err(_) => {
                        let _ = tx.send(Err("账号登录凭据格式不正确".to_string()));
                        return;
                    }
                };
                request.headers_mut().insert("Authorization", authorization);
                match tungstenite::connect(request) {
                    Ok((mut socket, _)) => {
                        reconnect_delay = 3;
                        loop {
                            match socket.read() {
                                Ok(Message::Text(message)) => {
                                    if let Ok(value) = serde_json::from_str::<Value>(message.as_str()) {
                                        let _ = tx.send(Ok(value));
                                    }
                                }
                                Ok(Message::Close(_)) => break,
                                Ok(_) => {}
                                Err(_) => break,
                            }
                        }
                    }
                    Err(error) => {
                        let _ = tx.send(Err(format!("实时通知连接失败：{error}")));
                    }
                }
                std::thread::sleep(Duration::from_secs(reconnect_delay));
                reconnect_delay = (reconnect_delay * 2).min(600);
            }
        });
    }

    fn start_node_events(&mut self) {
        if self.node_event_started {
            return;
        }
        let Some(token) = self.token.clone() else { return; };
        let base = self.server_url.trim_end_matches('/')
            .replacen("https://", "wss://", 1);
        let ws_url = format!("{base}/v1/nodes/events");
        self.node_event_started = true;
        let event_tx = self.event_sender.clone();
        std::thread::spawn(move || {
            let mut reconnect_delay = 3u64;
            loop {
                let mut request = match ws_url.clone().into_client_request() {
                    Ok(request) => request,
                    Err(_) => {
                        std::thread::sleep(Duration::from_secs(reconnect_delay));
                        reconnect_delay = (reconnect_delay * 2).min(600);
                        continue;
                    }
                };
                let authorization = match HeaderValue::from_str(&format!("Bearer {token}")) {
                    Ok(value) => value,
                    Err(_) => return,
                };
                request.headers_mut().insert("Authorization", authorization);
                match tungstenite::connect(request) {
                    Ok((mut socket, _)) => {
                        reconnect_delay = 3;
                        loop {
                            // The hub treats this authenticated connection as this
                            // account's online phone node. Ping/pong keeps presence
                            // alive without forwarding arbitrary peer payloads.
                            if socket.send(Message::Text("ping".into())).is_err() {
                                break;
                            }
                            match socket.read() {
                                Ok(Message::Close(_)) => break,
                                Ok(Message::Text(message)) => {
                                    if let Ok(value) = serde_json::from_str::<Value>(message.as_str()) {
                                        if value.get("type").and_then(Value::as_str) == Some("account_service_state") {
                                            let disabled = value.get("enabled").and_then(Value::as_bool) == Some(false);
                                            if let Some(tx) = event_tx.as_ref() {
                                                let _ = tx.send(Ok(value));
                                            }
                                            // Stop the node-event thread after the shutdown notice.
                                            // Do not send further pings or reconnect while the global
                                            // account service is disabled; Ae must be relaunched later.
                                            if disabled {
                                                return;
                                            }
                                        }
                                    }
                                    std::thread::sleep(Duration::from_secs(25));
                                }
                                Ok(Message::Pong(_)) | Ok(_) => {
                                    std::thread::sleep(Duration::from_secs(25));
                                }
                                Err(_) => break,
                            }
                        }
                    }
                    Err(_) => {}
                }
                std::thread::sleep(Duration::from_secs(reconnect_delay));
                reconnect_delay = (reconnect_delay * 2).min(600);
            }
        });
    }

    fn poll_events(&mut self, config: Option<&dyn effectcraft_engine::config::ConfigStore>) {
        let received = match self.events.as_ref().map(|rx| rx.try_recv()) {
            Some(Ok(result)) => Some(result),
            Some(Err(TryRecvError::Disconnected)) => Some(Err("实时通知连接已结束".to_string())),
            Some(Err(TryRecvError::Empty)) | None => None,
        };
        if let Some(Ok(event)) = received {
            match event.get("type").and_then(Value::as_str) {
                Some("account_status_changed") => {
                    let status = event.get("status").and_then(Value::as_str).unwrap_or("");
                    let already_matches = (status == "banned" && self.mode == Mode::Banned)
                        || (status == "unbanned" && self.mode == Mode::Editor);
                    if !already_matches && (status == "banned" || status == "unbanned") {
                        self.notification_pending = Some(status.to_string());
                    }
                }
                Some("account_service_state") => {
                    let enabled = event.get("enabled").and_then(Value::as_bool).unwrap_or(true);
                    if !enabled && self.mode != Mode::Unavailable {
                        self.notification_pending = Some("service_disabled".to_string());
                    }
                    // Re-enabling the global service does not unlock an already
                    // suspended app session. The user must close and reopen Ae;
                    // startup then performs the normal single /v1/me verification.
                    // This avoids background verification traffic.
                }
                _ => {}
            }
        }
        if self.pending.is_none() && self.token.is_some() {
            if let Some(status) = self.notification_pending.take() {
                if status == "service_disabled" {
                    self.mode = Mode::Unavailable;
                    self.status = "云端账号服务器已由管理员关闭，Ae 当前不可使用。请等待管理员重新开启服务器，再关闭并重新打开 Ae；系统会按原规则自动验证账号。".to_string();
                } else {
                    let already_matches = (status == "banned" && self.mode == Mode::Banned)
                        || (status == "unbanned" && self.mode == Mode::Editor);
                    if !already_matches {
                        self.mode = Mode::Checking;
                        self.send(Action::Verify, "GET", "/v1/me", Value::Null, config);
                    }
                }
            }
        }
    }
'''
    source = replace_once(
        source,
        "    fn submit_login(&mut self, config: Option<&dyn effectcraft_engine::config::ConfigStore>) {",
        live_event_methods + "\n    fn submit_login(&mut self, config: Option<&dyn effectcraft_engine::config::ConfigStore>) {",
        "insert push notification client",
    )

    http_pattern = re.compile(
        r"fn http_request\(url: &str, method: &str, path: &str, body: Value, token: Option<&str>\) -> Result<HttpResult, String> \{.*?\n\}\n\n(?=fn blocking_overlay)",
        re.S,
    )
    http_replacement = r'''fn http_request(url: &str, method: &str, path: &str, body: Value, token: Option<&str>) -> Result<HttpResult, String> {
    if !url.starts_with("https://") {
        return Err("账号服务必须使用 HTTPS 云端地址".to_string());
    }
    let endpoint = format!("{}{}", url.trim_end_matches('/'), path);
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .http_status_as_error(false)
        .timeout_global(Some(Duration::from_secs(15)))
        .build()
        .into();
    let authorization = token.map(|value| format!("Bearer {value}"));
    let response_result = if body.is_null() {
        if method == "GET" {
            let mut request = agent.get(&endpoint).header("Accept", "application/json");
            if let Some(value) = authorization.as_deref() {
                request = request.header("Authorization", value);
            }
            request.call()
        } else {
            let mut request = agent.post(&endpoint).header("Accept", "application/json");
            if let Some(value) = authorization.as_deref() {
                request = request.header("Authorization", value);
            }
            request.send_empty()
        }
    } else {
        let bytes = serde_json::to_vec(&body).map_err(|error| error.to_string())?;
        if method == "GET" {
            let mut request = agent.get(&endpoint).force_send_body().header("Accept", "application/json");
            if let Some(value) = authorization.as_deref() {
                request = request.header("Authorization", value);
            }
            request.header("Content-Type", "application/json").send(bytes.as_slice())
        } else {
            let mut request = agent.post(&endpoint).header("Accept", "application/json");
            if let Some(value) = authorization.as_deref() {
                request = request.header("Authorization", value);
            }
            request.header("Content-Type", "application/json").send(bytes.as_slice())
        }
    };
    let mut response = response_result.map_err(|error| {
        let detail = error.to_string().to_ascii_lowercase();
        if detail.contains("timeout") || detail.contains("timed out") {
            "连接云端账号服务器超时，请检查网络后重试".to_string()
        } else {
            "云端账号服务器连接失败，请检查网络后重试".to_string()
        }
    })?;
    let status = response.status().as_u16();
    let body_text = response.body_mut().read_to_string().map_err(|error| error.to_string())?;
    let value = serde_json::from_str::<Value>(&body_text)
        .unwrap_or_else(|_| json!({"detail": "服务器返回了无法识别的数据"}));
    Ok(HttpResult { status, body: value })
}

'''
    source, substitutions = http_pattern.subn(http_replacement, source, count=1)
    if substitutions != 1:
        raise SystemExit(f"HTTPS transport replacement expected once, found {substitutions}")

    live_event_call = (
        "    if matches!(app.account.mode, Mode::Editor | Mode::Banned) {\n"
        "        app.account.start_events();\n"
        "        if app.account.mode == Mode::Editor {\n"
        "            app.account.start_node_events();\n"
        "        }\n"
        "    }\n"
        "    app.account.poll_events(config);"
    )
    periodic_block = (
        "    if app.account.mode == Mode::Editor\n"
        "        && app.account.pending.is_none()\n"
        "        && app.account.last_verified.map_or(true, |last| last.elapsed() > std::time::Duration::from_secs(10))\n"
        "    {\n"
        '        app.account.send(Action::Verify, "GET", "/v1/me", Value::Null, config);\n'
        "    }"
    )
    if periodic_block in source:
        source = source.replace(periodic_block, live_event_call, 1)
    elif live_event_call not in source:
        source = replace_once(
            source,
            "    app.account.poll(config);",
            "    app.account.poll(config);\n" + live_event_call,
            "start push events without periodic account polling",
        )
    source = source.replace(
        'ui.label("仅连接家中的 Wi-Fi 账号服务器");',
        'ui.label("连接云端账号服务器，支持不同地区和网络");',
    )
    source = source.replace('ui.label("家庭服务器地址");', 'ui.label("云端 HTTPS 服务器地址");')
    source = source.replace(
        'ui.small("把示例地址替换为家中电脑的局域网 IPv4 地址，例如 http://192.168.1.23:8787");',
        'ui.small("账号服务器地址由 APK 构建配置设置，请勿手动更改。");',
    )
    source = source.replace(
        'ui.heading("正在连接家庭账号服务器");',
        'ui.heading("正在连接云端账号服务器");',
    )
    source = source.replace(
        'ui.label("家中的账号服务器当前无法连接。为防止离线绕过封禁，软件暂时保持锁定。");',
        'ui.label("云端账号服务器当前无法连接。为防止离线绕过封禁，软件暂时保持锁定。");',
    )
    source = source.replace(
        'ui.label("请确认手机和服务器电脑连接同一个家庭 Wi-Fi，且服务器电脑保持开机。");',
        'ui.label("请检查网络连接后重试。账号验证成功后即可进入软件。");',
    )
    forbidden_transport = ("last_verified", "TcpStream", "ToSocketAddrs", "p2p://",
                           "P2P", "preferred_peer_id", "127.0.0.1:8789",
                           "192.168.1.100", "node_event_started", "start_node_events")
    remaining = [marker for marker in forbidden_transport if marker in source]
    if remaining:
        raise SystemExit(f"Legacy LAN/P2P account code remains after cloud conversion: {remaining}")
    account_path.write_text(source, encoding="utf-8")

    workspace_manifest = root / "Cargo.toml"
    workspace = workspace_manifest.read_text(encoding="utf-8")
    if 'ureq = "3.5"' not in workspace and 'ureq = { version = "3.5"' not in workspace:
        workspace = replace_once(
            workspace,
            'serde_json = { version = "1", features = ["float_roundtrip"] }\n',
            'serde_json = { version = "1", features = ["float_roundtrip"] }\n'
            'ureq = "3.5"\n',
            "direct workspace HTTPS dependency",
        )
    if 'tungstenite = { version = "0.30"' not in workspace:
        workspace = replace_once(
            workspace,
            'serde_json = { version = "1", features = ["float_roundtrip"] }\n',
            'serde_json = { version = "1", features = ["float_roundtrip"] }\n'
            'tungstenite = { version = "0.30", default-features = false, features = ["handshake", "rustls-tls-webpki-roots"] }\n',
            "workspace WebSocket dependency",
        )
    workspace_manifest.write_text(workspace, encoding="utf-8")

    ui_manifest = root / "crates/ui-egui/Cargo.toml"
    ui = ui_manifest.read_text(encoding="utf-8")
    if 'tungstenite = { workspace = true }' not in ui:
        ui = replace_once(
            ui,
            'image = { workspace = true }\n',
            'image = { workspace = true }\n'
            'ureq = { workspace = true }\n'
            'tungstenite = { workspace = true }\n',
            "UI HTTPS/WebSocket dependencies",
        )
        ui_manifest.write_text(ui, encoding="utf-8")

    print("Cloud account gate installed: one startup verification; live ban/unban events; no periodic polling.")


if __name__ == "__main__":
    main()
