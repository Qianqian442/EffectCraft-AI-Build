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


### Step 0002 — 来源核对、构建与测试状态

- 执行者：Claude
- 基线：`Qianqian442-patch-1` @ `eddeef67`。本次只做检查和测试，未修改任何源码。分支随后由 ChatGPT 更新到 `0f083946`（仅新增本日志）。

#### 来源核对

上游开源项目（仓库内带许可证）：

| 目录 | 上游 | 许可证 |
|---|---|---|
| `vendor/effectcraft` | storytold/effectcraft | MIT / Apache-2.0（品牌标识除外） |
| `vendor/absentmotion` | Comett1225/AbsentMotion | Apache-2.0，须保留 NOTICE |
| `vendor/capcraft-forge` | android-forge/capcraft-forge | AGPL-3.0-or-later，分发 APK 时须按协议提供对应源码 |

只核对了顶层许可证文件，尚未逐文件审计第三方素材。

Nova 相关内容无法按开源处理：

- `vendor/novaeditor-source`（8 个分卷，共约 2.1 万个条目）：Java 代码带反编译特征（`defpackage` 导入、混淆类名），效果 XML 注释写明取自 APK 反编译和 Ghidra。包内的 MIT LICENSE 不能证明原权利人授权。
- `vendor/nova-effects-source`：压缩包 README 声称“不是反编译文件”，但效果文件注释写明来自 Ghidra 反编译 AE 插件、以及解包的 Alight Motion APK。
- 与 `docs/NOVA_ARCHIVE_STRUCTURAL_AUDIT.md`（`MIXED_OR_UNVERIFIED`）和 `docs/NOVA_EDITOR_EFFECT_COMPATIBILITY.md`（不得复制专有着色器）的结论一致。
- 另外：8 个分卷是各自独立的 ZIP。按拼接方式打开只能读到第 8 卷的 576 个条目，`vendor/novaeditor-source/README.md` 里的完整性结论不覆盖前 7 卷。

处理：Claude 不对上述 Nova 内容做移植、适配或运行时修复，也不构建包含它们的 APK。

#### 构建状态

- Actions [53305912085](https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/53305912085)：失败。失败步骤为 `Install archive-backed Nova effects into the actual Android engine`（`test_nova_multipass_adapter` 缺少 `PIL`）。APK 发布步骤被跳过。

#### 本地测试

`python3 -m unittest <文件>`：

- `tests/test_ae_user_agreement.py`：5 项通过
- `tests/test_effect_about_clean.py`：5 项通过
- `tests/test_effect_source_labels.py`：5 项通过

这些是补丁脚本的文本级测试，不代表 APK 已编译，也不代表设备预览或导出通过。

#### 未解决与下一步

1. 仓库是公开的，Nova 内容（含 `Qianqian442-patch-2` 至 `patch-9` 上传分支及历史提交）建议下架，或先取得权利人书面授权。
2. 待仓库所有者决定：是否在独立分支上从构建流程移除 Nova 步骤，产出只含开源内容的 APK。
3. `docs/AE_PRIVACY_POLICY.md`、`docs/AE_USER_AGREEMENT.md` 尚未创建。
