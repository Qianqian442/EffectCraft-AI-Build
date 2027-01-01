#!/usr/bin/env python3
"""Static contract checks for the Cloudflare-only Ae account system."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def read(relative: str) -> str:
    path = ROOT / relative
    if not path.is_file():
        raise SystemExit(f"FAIL: required cloud-account source missing: {relative}")
    return path.read_text(encoding="utf-8")

checks = [
    ("Cloudflare Worker exposes account and administrator routes", "cloudflare-worker/src/index.js", (
        'url.pathname === "/v1/register"', 'url.pathname === "/v1/login"',
        'url.pathname === "/v1/admin/login"', 'url.pathname === "/v1/admin/users"',
        'url.pathname === "/v1/admin/account-service"',
        'url.pathname === "/v1/service/events"',
        'url.pathname === "/v1/admin/whitelist"',
    )),
    ("Cloudflare D1 account records enforce bans", "cloudflare-worker/src/index.js", (
        "banned_until", "ban_reason", "ensureNotBanned", "adminBan",
    )),
    ("Cloudflare D1 enforces QQ/WeChat whitelist", "cloudflare-worker/src/index.js", (
        "account_whitelist", "requireWhitelistedIdentifiers", "adminAddWhitelist",
        "adminRemoveWhitelist", "not_whitelisted",
    )),
    ("Global account service switch is admin-only and D1-backed", "cloudflare-worker/src/index.js", (
        "account_service_settings", "requireAccountServiceEnabled",
        "adminSetAccountServiceState", "account_service_disabled", "accountServiceStub",
        "AccountServiceHub",
    )),
    ("Main APK account gate is converted to Cloudflare HTTPS", ".github/scripts/convert_account_gate_to_cloud.py", (
        "EFFECTCRAFT_CLOUDFLARE_ACCOUNT_GATE_V1", "AE_ACCOUNT_API_URL",
        "https://", "Cloudflare", "tungstenite::connect", "forbidden_transport", "preferred_peer_id",
        "start_service_events", "/v1/service/events", "service_event_started",
    )),
    ("Main APK does not use LAN sockets or P2P account discovery after conversion", ".github/scripts/convert_account_gate_to_cloud.py", (
        "fn http_request", "ureq::Agent", "账号服务必须使用 HTTPS 云端地址",
    )),
    ("Account service notification Durable Object is state-only", "cloudflare-worker/src/account_service_hub.js", (
        "account_service_state", 'url.pathname === "/events"', 'url.pathname === "/state"',
    )),
    ("Wrangler retires the obsolete node-network Durable Object", "cloudflare-worker/wrangler.jsonc", (
        '"name": "ACCOUNT_SERVICE"', '"class_name": "AccountServiceHub"',
        '"tag": "v5"', '"deleted_classes": ["NodeNetworkHub"]',
    )),
    ("Admin APK is Cloudflare-only and preserves account management actions", "admin-app/app/src/main/java/com/qianqian/effectcraftadmin/MainActivity.java", (
        "configuredAccountServer()", "CloudflareProxyPool.request", "addCloudServicePanel",
        "/v1/admin/login", "/v1/admin/users", "/v1/admin/whitelist",
        "/v1/admin/whitelist/remove", "/v1/admin/account-service",
        "云端账号服务器开关（全体用户）",
    )),
    ("Admin APK fails closed and never falls back to localhost", "admin-app/app/src/main/java/com/qianqian/effectcraftadmin/MainActivity.java", (
        "Cloudflare HTTPS 服务器配置无效", "已阻止本机或局域网回退",
        'CloudflareProxyPool.isCloudflareUrl(configured)',
    )),
    ("Both APKs share the same Cloudflare Worker and D1 database", ".github/workflows/build-account-admin.yml", (
        "AE_ACCOUNT_API_URL: https://ae-cloud-account-api.q1939023856.workers.dev",
        '"database_name": "ae-accounts"',
    )),
    ("Admin login hides the endpoint and keeps cloud admin authentication", "admin-app/app/src/main/java/com/qianqian/effectcraftadmin/MainActivity.java", (
        "管理员账号固定为 admin", "hideServerEndpoint", "admin_token",
    )),
]

for label, relative, needles in checks:
    source = read(relative)
    missing = [needle for needle in needles if needle not in source]
    if missing:
        raise SystemExit(f"FAIL: {label}\\n  file: {relative}\\n  missing: {missing}")
    print(f"PASS: {label}")

if (ROOT / "account-server").exists():
    raise SystemExit("FAIL: obsolete local account-server directory remains")

worker = read("cloudflare-worker/src/index.js")
for forbidden in ("NodeNetworkHub", "NODE_NETWORK", "nodeNetworkStub", "nodeNetworkEvents",
                  "/v1/nodes/", "/v1/admin/network", "node-network.internal",
                  "revokeNodeAccount"):
    if forbidden in worker:
        raise SystemExit(f"FAIL: obsolete node-network service remains in Worker: {forbidden}")

wrangler = read("cloudflare-worker/wrangler.jsonc")
if '"name": "NODE_NETWORK"' in wrangler or '"class_name": "NodeNetworkHub"' in wrangler:
    raise SystemExit("FAIL: obsolete node-network Durable Object binding remains")

converter = read(".github/scripts/convert_account_gate_to_cloud.py")
for required in ("start_service_events", "/v1/service/events", "service_event_started",
                 '"P2P"', '"node_event_started"', '"start_node_events"'):
    if required not in converter:
        raise SystemExit(f"FAIL: account conversion guard missing: {required}")

admin_ui = read("admin-app/app/src/main/java/com/qianqian/effectcraftadmin/MainActivity.java")
for forbidden in ("LanAccountServer", "LanServerService", "NativeP2P", "P2PAccountBridge",
                  "PeerHealthServer", "LanPeerDiscovery", "127.0.0.1:8787"):
    if forbidden in admin_ui:
        raise SystemExit(f"FAIL: legacy local/P2P reference remains in admin UI: {forbidden}")

manifest = read("admin-app/app/src/main/AndroidManifest.xml")
for forbidden in ("LanServerService", "ACCESS_WIFI_STATE", "CHANGE_WIFI_MULTICAST_STATE",
                  "CHANGE_WIFI_STATE", "usesCleartextTraffic=\"true\""):
    if forbidden in manifest:
        raise SystemExit(f"FAIL: legacy LAN service/permission remains in manifest: {forbidden}")

for relative in (
    "admin-app/app/src/main/java/com/qianqian/effectcraftadmin/LanAccountServer.java",
    "admin-app/app/src/main/java/com/qianqian/effectcraftadmin/NativeP2P.java",
    "admin-app/app/src/main/java/com/qianqian/effectcraftadmin/LanServerService.java",
    "admin-app/app/src/main/java/com/qianqian/effectcraftadmin/LanPeerDiscovery.java",
    "admin-app/app/src/main/java/com/qianqian/effectcraftadmin/P2PAccountBridge.java",
    "admin-app/app/src/main/java/com/qianqian/effectcraftadmin/PeerHealthServer.java",
    "admin-app/app/src/main/java/com/qianqian/effectcraftadmin/PeerNetworkActivity.java",
    "p2p-bridge/Cargo.toml",
):
    if (ROOT / relative).exists():
        raise SystemExit(f"FAIL: obsolete P2P/local server file remains: {relative}")

print(f"PASS: all {len(checks)} Cloudflare account contracts are present")
print("PASS: no local account server, LAN discovery, peer networking, or P2P bridge sources remain")
