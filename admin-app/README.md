# Ae账号管理

这是与主 APK 分开的管理员应用，Android 显示名称固定为 **Ae账号管理**。普通 Ae APK 不提供管理员登录、用户封禁或账号服务开关。

## 管理功能

- 管理员登录（Cloudflare Worker 身份验证）。
- 按 QQ、微信标识或账号 ID 搜索用户。
- 查看账号状态并执行封禁、解禁。
- 管理 QQ/微信白名单。
- 查看并切换全局账号服务开关。

## 网络与安全边界

- 账号、白名单、封禁状态统一保存在 Cloudflare D1。
- 管理 APK 和主 APK 都只连接配置好的 Cloudflare HTTPS API。
- 不包含本机 SQLite 账号服务器、局域网监听器、手机节点、P2P 发现、NAT 打洞或手机中继。
- 管理员令牌只用于 `/v1/admin/*` 管理接口；普通用户令牌不能执行管理操作。
- 不在源码、日志或聊天中保存或公开管理员密码、JWT_SECRET、Cloudflare API Token。

## 构建与验证

使用仓库中的 `.github/workflows/build-account-admin.yml` 构建独立管理 APK。发布前必须通过 Android 编译、单元测试、APK 签名和完整性检查。Cloudflare Worker 部署与健康检查由 `.github/workflows/deploy-ae-cloud-account.yml` 负责。

管理应用只用于账号管理；视频编辑、效果渲染、AI 和导出仍由主 Ae APK 在本机完成。
