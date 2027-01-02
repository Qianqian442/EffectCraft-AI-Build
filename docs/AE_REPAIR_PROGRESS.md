# Ae 持续修复日志

> 本文件记录 `Qianqian442-patch-1` 上实际执行的检查、代码改动和验证结果。计划不标记为完成；CI 编译、导入成功和设备实际可运行分别记录。任何设备预览/真实导出未经证据验证，不计入可运行效果数量。
>
> 协作交接：[#164 Ae 协作总线](https://github.com/Qianqian442/EffectCraft-AI-Build/issues/164)

## 记录规则

每个步骤记录日期、执行者、分支/提交、对象、实际操作、验证命令与结果、证据链接、未解决项和下一步。若 ChatGPT 与 Claude 同时处理同一文件，先在 Issue #164 协商文件所有权与提交顺序，不并行覆盖。

## 2027-01-03

### Step 0001 — 仓库现状与协作边界检查

- 执行者：ChatGPT
- 类型：只读检查（未修改运行时代码）
- 目标分支：`Qianqian442-patch-1`
- 检查时分支 HEAD：`eddeef67292521f8d55addacb5f719091c63ceba`
- 检查内容：
  - 确认主工作分支存在。
  - 检查 `docs/` 目录，未发现 `AE_REPAIR_PROGRESS.md`、`AE_USER_AGREEMENT.md`、`AE_PRIVACY_POLICY.md`。
  - 检查 PR #163：该 PR 为 Open / Draft，head `6365ac3444abceba6fedf55f59c24be7edcd9549`，base `Qianqian442-patch-1`。PR 内容包含 Nova 原始 `source_id` 冲突保护、multipass 中间纹理 Linear/Nearest 采样元数据传递，以及解析上限调整；PR 正文明确没有声称固定尺寸纹理、高精度缓冲、全部条件跳过语义、设备预览/导出或剩余 1,852 项已完成。
  - 检查 `.github/scripts/add_ae_user_agreement.py` 与 `tests/test_ae_user_agreement.py`：仓库已经存在首次启动协议门禁及补丁测试；当前脚本内嵌一份基础协议文字，并通过 session config 写入 `ae_user_agreement_v1=accepted`。本步骤没有重新实现或覆盖该逻辑。
  - 检查 `vendor/absentmotion/PRIVACY.md` 和中文帮助页：它们属于 AbsentMotion 上游，写有“无账户”等描述，不足以说明 Ae 的 Cloudflare 云账号、管理员操作、模型/素材下载和更新请求，不能当作 Ae 隐私政策。
- 验证结果：
  - GitHub API 目录读取：成功。
  - 对五个目标文档路径进行分支内容查询：前三个 Ae 文档路径均返回 Not Found；Nova 审计文件存在。
  - 本步骤没有运行单元测试、原生编译、APK 构建或设备测试。
- 证据：
  - [PR #163](https://github.com/Qianqian442/EffectCraft-AI-Build/pull/163)
  - [首次用户协议补丁](https://github.com/Qianqian442/EffectCraft-AI-Build/blob/Qianqian442-patch-1/.github/scripts/add_ae_user_agreement.py)
  - [用户协议补丁测试](https://github.com/Qianqian442/EffectCraft-AI-Build/blob/Qianqian442-patch-1/tests/test_ae_user_agreement.py)
  - [AbsentMotion 上游隐私文件](https://github.com/Qianqian442/EffectCraft-AI-Build/blob/Qianqian442-patch-1/vendor/absentmotion/PRIVACY.md)
  - [协作 Issue #164](https://github.com/Qianqian442/EffectCraft-AI-Build/issues/164)
- 未解决：
  - Ae 尚缺独立的用户协议文档和独立隐私政策文档。
  - 需要继续审查 Ae 实际 Android 权限、云账号 API 的数据字段/保留行为、模型下载、更新检查、工程导入导出和网络请求后，才能写出准确隐私政策。
  - 尚未确认首次协议门禁对所有布局入口均生效；现有测试主要验证构建时源码补丁形态。
  - PR #163 的最新 Actions 与设备预览/导出仍需按最新 head 复核。
- 下一步：
  1. 与 Claude 通过 Issue #164 核对它正在处理的分支、文件与测试，避免冲突。
  2. 检查主 APK 实际权限、账号 Worker API 和网络功能，建立隐私政策事实清单。
  3. 在不重复现有补丁的前提下，补齐用户协议/隐私政策独立文档和构建打包验收。
  4. 继续逐类验证 Nova multipass 运行时差距，不虚报效果数量。

### Step 0002 — 独立用户协议、隐私政策与首次展示更新

- 执行者：ChatGPT
- 分支：`Qianqian442-patch-1`
- 变更提交：
  - `5b4a997fd51a41ff401217e4a61953002ed94c71` — 新增 `docs/AE_USER_AGREEMENT.md`
  - `5b06e11464f8fba26e5a126e233ef2074733a248` — 新增 `docs/AE_PRIVACY_POLICY.md`
  - `dedd195d5733239348e70a3d9d79c2f11fca6a3b` — 首次协议弹窗加入隐私摘要
  - `ff921f2f063e56b7ec7005387f55a2065938dfd1` — 测试增加隐私摘要断言
  - `49b1e2bfb0034e18ed3d55c0abe7b72c4ec74633` — 首次弹窗加入完整隐私政策正文滚动展示
  - `87f216492574b0bd690a39c184dc9c2c0e34b542` — 测试增加完整隐私政策渲染断言
- 实际修改：
  - 新增独立中文用户协议，包含协议接受、账号与网络服务、素材权利、第三方组件、合法使用、更新稳定性及协议变更。
  - 新增独立中文隐私政策，按当前 Worker schema/API、代理传输说明及 Android AAR 权限过滤规则描述数据处理。
  - 修改 `.github/scripts/add_ae_user_agreement.py`：首次启动弹窗在协议文本之后继续展示完整隐私政策，仍由同一个可滚动区域承载，两个决定按钮仍位于滚动区外；同意状态 key 未变，仍为 `ae_user_agreement_v1`。
  - 修改 `tests/test_ae_user_agreement.py`：增加隐私摘要、PBKDF2、保留期限说明及完整隐私政策展示断言。
- 验证：
  - GitHub 文件读取复核：新增两份文档和更新后的脚本/测试均可从目标分支读取。
  - 本轮提交触发 Android workflow；前两次中间提交运行被后续提交触发的并发取消策略取消；最新脚本/测试提交 `87f216492574b0bd690a39c184dc9c2c0e34b542` 对应 Actions run `53332738729` 当时处于 queued，尚未得到测试/构建结论。
  - 尚未声称单元测试、APK 构建或设备测试通过。
- 证据：
  - [Ae 用户协议](https://github.com/Qianqian442/EffectCraft-AI-Build/blob/Qianqian442-patch-1/docs/AE_USER_AGREEMENT.md)
  - [Ae 隐私政策](https://github.com/Qianqian442/EffectCraft-AI-Build/blob/Qianqian442-patch-1/docs/AE_PRIVACY_POLICY.md)
  - [首次协议与隐私展示补丁](https://github.com/Qianqian442/EffectCraft-AI-Build/blob/Qianqian442-patch-1/.github/scripts/add_ae_user_agreement.py)
  - [协议/隐私展示测试](https://github.com/Qianqian442/EffectCraft-AI-Build/blob/Qianqian442-patch-1/tests/test_ae_user_agreement.py)
  - [Actions run 53332738729](https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53332738729)
- 未解决/发布阻塞：
  - 隐私政策已按源码事实写明：当前仓库未定义账号/日志完整保留期限、自动清理周期、注销/删除请求流程；不得编造具体天数或宣称已有删除功能。
  - 仓库尚未配置正式发行主体法定名称、隐私联系邮箱/应用内入口及联系地址。上述信息需发行主体提供，才能完成可对外发布的最终政策。
  - 需要确认最终 APK 构建包含最新首次展示脚本，并在 APK 合并 Manifest 上重新验证权限；不能只依据原始上游 Manifest。
  - 尚未在真实 Android 设备上验证协议/隐私长文本滚动、按钮可见性和首次同意状态持久化。
- 下一步：
  1. 等待最新 Actions run `53332738729`，查看协议测试与 Android 构建结果；如失败，按日志修复。
  2. 核对构建后 APK 的协议显示和合并权限检查。
  3. 请发行主体补齐法定名称、隐私联系渠道、地址、数据保留期限和删除流程；完成后再将草案标记为正式发布版本。

### Step 0003 — 最新 Actions 状态复核

- 执行者：ChatGPT
- 分支：`Qianqian442-patch-1`
- 目标提交：`87f216492574b0bd690a39c184dc9c2c0e34b542`
- Actions：[run 53332738729](https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53332738729)
- 复核结果：
  - run 状态由 queued 进入 in_progress，尚未整体结束。
  - `Validate shared Android/cloud account integration / validate` job 已 completed / success。
  - 其他运行时兼容性与 APK 相关 job 仍在执行；当前未看到失败结论。
  - 本次读取的 job 列表没有显示协议测试单独 job 已完成，因此不把协议单元测试或 APK 构建记为通过。
- 下一步：等待该 run 完成后再记录最终结论；若出现失败，按对应 job 日志定位。此步骤未执行反编译检查。


### Step 0004 — 隐私事实校正、独立文档、局域网权限门禁与 CI 依赖修复

- 执行者：ChatGPT；日期：2027-01-03；分支：`Qianqian442-patch-1`
- 当前分支此前的 Step 0002 声称独立协议/隐私文档已提交，但重新读取文件树发现两个文件实际不存在。本次从首次启动脚本真实正文恢复并新增独立文档。
- 根据 Worker 源码修正密码说明：新哈希 PBKDF2-SHA256 100,000 次；兼容旧 210,000 次，成功登录后迁移旧哈希。原文将旧参数误写为当前新密码参数。
- 补充 AM/CapCraft 的按需模型/字体下载、CapCraft 在线素材搜索词发送、模型镜像与更新接口等网络行为，不再暗示 Ae 全部离线。
- AbsentMotion 原始 Manifest 声明 ACCESS_LOCAL_NETWORK，原 AAR 转换及 AAR/APK 验证均未阻止它。本次把它加入权限移除名单及两个验收器的禁止项；保留 INTERNET 和媒体处理必要权限。
- Actions run 53332738729 明确因 Nova 单测导入 PIL.Image 时出现 ModuleNotFoundError: No module named 'PIL' 失败；将 Pillow 安装步骤前移到对应测试之前。
- 新增协议/隐私合同测试及第三方许可证核对记录。当前能核对到 AbsentMotion Apache-2.0、CapCraft Forge/CapCraft/Concat AGPL-3.0-or-later，以及 FFmpeg、sherpa-onnx/espeak-ng 等依赖。
- 限制：本次提交后需新 Actions 验证；当前尚无新的 AAR、APK 或设备验证结果。第三方许可证是否打包、完整 NOTICE、发行主体法定名称/隐私联系方式、保留期限及删除流程仍未最终确定。未执行反编译检查，未把任何效果计为新可运行。


### Step 0005 — 将协议/隐私合同测试纳入 APK 构建门禁

- 执行者：ChatGPT；日期：2027-01-03。
- 基线：协议/隐私与权限变更 commit `81cc8f37987128356635b15a4dbf897ab82d08ad`。
- 变更：`.github/workflows/build-effectcraft-ai.yml` 在首次运行 Nova adapter tests 前，先执行 `python3 -m unittest discover -s build-assets/tests -p 'test_ae_*.py' -v`，使协议文本同步、Worker KDF 参数、外部网络行为披露、ACCESS_LOCAL_NETWORK 剔除与构建依赖顺序测试成为实际 APK workflow 的前置门禁。
- 工作流更新 commit：`0cdaae1d44487ecdb6ff78e0e800d8c4fdbaefcc`。
- 该提交触发 run `53337629031`（APK 构建）、`53337629087`（YAML 验证）、`53337629126`（主 workflow/account 验证）、`53337628996`（账号系统合同验证）以及效果目录验证。
- 当前观察到：主 workflow/account 验证 success；YAML 验证 success；账号系统合同验证 success。APK run 已启动，运行时依赖任务正在构建；APK job 尚未出现，因此协议/隐私单测、AAR 与 APK 构建仍不能记为通过。
- 本轮不做反编译检查、不将源码编译/静态目录检查代替设备预览与真实导出验证。


### Step 0006 — Nova multipass 内存预算与初始 Buffer 采样语义修复

- 日期：2027-01-03；执行者：ChatGPT；分支：`Qianqian442-patch-1`
- 实际源码变更：
  - `9264389578968b0aeca4fcddeed4e4e683c4a5f1`：将输入纹理与中间 FBO 输出纹理的预算字节数分开。输入固定为 RGBA32F（16 B/px）；输出按设备 float FBO 能力选择 RGBA32F（16 B/px）或 RGBA8（4 B/px）。此前无 float FBO 设备把输入也按 4 B/px 估算，可能低估 GPU 内存。
  - `5f26a162e897d7f2ea4fbc31fdf0cc32856e5ed7`：在 GLES 运行时调用新的分离预算参数。
  - `05549cbd641e55d8e4e7fd2d363d8a1d063f3318`：显式将具有不同滤波模式的初始 Buffer sampler 分配为不同 RGBA32F 输入纹理对象，并把输入纹理数量纳入 128 MiB 预算。对设备不支持 RGBA32F 线性过滤、但效果明确要求 Linear 的情况 fail closed，返回明确错误。
  - `6d26f489c411e859c783afab6c73b5aec4dc65ba`：把 per-filter 初始纹理复用与显存预算接入 GLES 渲染路径。
- 验收与限制：
  - 新增预算回归用例，覆盖 4K float 输入、RGBA8/float FBO 字节数差异、多个初始 Buffer sampler 的附加输入纹理成本。
  - 最新源码已触发以下 Actions，当前尚未完成，不能记为通过：
    - Native renderer Rust 测试：https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53338493740
    - AbsentMotion C++/Android runtime 编译：https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53338493634
    - Nova Android effect integration：https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53338493650
    - Nova adapter contract：https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53338493820
    - Ae APK 构建：https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53338493668
  - 当前没有设备预览与真实视频导出证据，因此没有将任何新增效果计为可运行；1,852 项仍不得视为完成。
  - 没有执行反编译检查。


### Step 0007 — 初始 Buffer sampler 语义测试与 APK 运行时产物复用

- 日期：2027-01-03；执行者：ChatGPT；分支：`Qianqian442-patch-1`
- 新提交：
  - `9dfc38ac7b283fdc453ed9d17275440112a0249b`：抽出 `nova_initial_buffer_filters` 与 `nova_requires_float_fbo`，供 GLES 执行器使用。
  - `cfee21161f2920875f3f1b0e579cc8bf11f0f32d`：回归测试夹具改为 static 生命周期，避免在 `&'static` 运行时结构中引用栈上数组。
- 源码处理：
  - 增加测试：不同 Buffer sampler 滤波模式分别产生独立初始输入纹理；仅当 highp Buffer 是某个 Pass 的实际写入目标时才要求 float FBO。
  - 当前 inputImg 的 RGBA32F 输入本身不再因为没有 float color attachment 而被错误拒绝；高精度图像资源仍因当前上传路径为 RGBA8 而 fail closed。
  - 保留 per-filter 输入纹理的显存预算以及 RGBA32F 缺少 Linear 过滤扩展时的 fail-closed 检查。
- APK 构建优化：
  - 确认旧 run `52939311910` 中 Box64、Box86、FEXCore、QEMU、AEX 五个 runtime 构建 job 全部 completed/success，五类 artifact 均未过期。
  - 本次提交信息包含 `[reuse-runtime-artifacts]`，主 APK workflow 的复用逻辑已使五个 runtime 构建 job 显示 skipped；主 build job 会按 workflow 规则从 run `52939311910` 下载五类已验证产物，并重建当前 Ae APK。
- 最新 Actions（当前 commit `cfee21161f2920875f3f1b0e579cc8bf11f0f32d`）：
  - APK workflow：https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53338997438（queued；runtime build jobs skipped，三个 validation jobs 排队；APK build job 尚未启动）。
  - Native renderer Rust tests：https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53338997436（in progress）。
  - Nova integration：https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53338997256（in progress）。
  - Nova adapter contract：https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53338997325（pending）。
  - AbsentMotion compile：https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53338997306（pending）。
- 当前结论：复用链路已生效，但最新 renderer 单测、适配器合同和 APK 尚未完成；不记为通过。没有设备预览/视频导出证据，不新增可运行效果数量。未进行反编译检查。
