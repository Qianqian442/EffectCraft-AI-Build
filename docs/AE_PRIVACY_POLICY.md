# Ae 隐私政策

> 发布前草案；源码核对日期：2027-01-03。正式生效文本需发行主体结合实际账户配置、最终 APK 权限与目标地区法律复核。

1. 处理范围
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

正式发行前必须补齐：运营者法定名称、隐私联系邮箱/应用内入口、联系地址、账号与日志保留期限、注销/删除流程及目标发行地区的合规复核。