# Portal Editor / NE 效果候选源审计（2026-12-11）

## 本次上传包的实测结果

用户提供的 ZIP 内 README 自述为“从 Portal Editor 0.1125.0 APK 提取”的效果系统文件。对 ZIP 内文件作只读检查，未执行 Java/JavaScript，也未编译 GPU 着色器。

| 项目 | 实测 |
|---|---:|
| XML 效果定义 | 2,649；全部成功解析 |
| 唯一非空效果 ID | 2,645 |
| 重复效果 ID 组 | 4 |
| XML 中带 Shader 的效果 | 2,602 |
| 独立 Shader 目录文件 | 145 |
| 抽取 GLSL 文件 | 2,602 |
| Java 文件 | 174 |
| XML Shader 块 / Pass 节点 | 2,647 / 1,931 |
| 脚本节点 / 含脚本效果 | 104 / 103 |
| 参数控件 | 65,001 |
| 无可见标签的参数 | 95 |
| 无 Shader 的定义 | 47 |
| 主函数只把输入纹理原样输出的 Shader | 118 |
| LICENSE / NOTICE / COPYING 文件 | 0 |

重复 ID 为：
- nova.effect.universe.chromaticdisplacement
- nova.effect.universe.lcdpixels
- nova.effect.universe.stipple
- nova.effect.universe.wobblewarp

分类为空的 XML 有 89 个。参数 ID 未发现重复。

## 集成决定与技术边界

1. **先隔离，不直接复制。** 上传包没有提供上游仓库 URL、准确 commit 或许可证文件；README 说明从 APK 提取。故它目前是“来源与授权未核实的候选材料”，不能仅凭目录名或 README 中“源码包”的表述认定为开源。不得把其中反编译 Java、GLSL、纹理、模板或预设提交到公开仓库/APK，除非补齐明确授权和逐项资产来源。
2. **不能把 GLSL 直接塞进现有渲染器。** 当前 Ae 效果系统以 EffectSpec/参数模型和 CPU 渲染函数为基础，GPU 加速路径采用 wgpu/WGSL compute family。候选包的片元代码是 GLSL ES 3.00，且存在多 pass、纹理输入、脚本和 Java 插件路径，需要单独适配/重写；直接文本替换无法保证预览与导出一致。
3. **118 个透传 Shader 不是真实像素效果。** 它们的 main() 只将 inputImg 在原坐标处输出。部分可能由 Java、宿主插件或脚本负责，但必须逐个找到实际执行路径；不能按 XML 定义数量计为可用效果。
4. **47 个无 Shader 定义要分开处理。** 其中 34 个包含脚本，另外 13 个未在 XML 中提供脚本/Shader 后端，需要逐个定位宿主实现或承认缺失。
5. **2,484 个有非透传 Shader 的定义仍未算完成。** 这只说明有 shader 代码；本次没有 GLSL 编译器、手机 GLES/WGPU 验证、关键帧验证或导出验证。

## 后续移植门槛

每个拟纳入共享效果库的效果必须具备：合法来源与许可证、唯一稳定 ID、中文名称/分类、完整参数类型/默认值/范围/可见条件、真实实现、Alpha/色彩空间/HDR 处理、参数与关键帧/曲线联动、预览与导出同路径、样例帧对比，以及 Android arm64 运行测试。来源盘点数量与可用效果数量必须分开统计。

审计工具位于 .github/scripts/audit_ne_effect_archive.py，测试位于 .github/scripts/tests/test_audit_ne_effect_archive.py。CI 使用合成小型 ZIP 测试解析/分类/路径安全，不会把用户的 APK 提取包或其中代码上传至 GitHub。


## 效果封面与是否计入产品

- 不导入、不复用压缩包自带的封面图、缩略图、预览视频、海报或宣传图片。
- 已接入 Ae 真实渲染器的效果，使用既定的公共参考图，通过实际效果渲染新生成封面；封面按稳定效果 ID 关联。
- 只有 XML/GLSL、只有参数、只有菜单入口、只有占位 Shader、无法合法复用或没有预览/导出实现的条目，一律不进入用户可见效果浏览器，也不计为已加入效果。审计清单只用于研究，不代表应用中存在该效果。
- 不用原始封面伪装渲染完成，不用图标或示意图代替实际效果结果。