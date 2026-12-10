# 可替代 NE 提取包的开源效果源（2026-12-11）

Portal Editor 0.1125.0 提取包仍然不具备可验证许可证，不作为 Ae 的代码来源。改用以下具有可核验许可证和公开实现的独立项目。本文的上游数量只是源码盘点，不是 Ae 可用效果数量。

## 优先接入

### 1. Android-GPUImage-Plus — 通用 C++ / Android 滤镜

- 仓库：https://github.com/wysaid/android-GPUImage-plus
- 固定源码：`a10ad205fc7d698e2083c9c942333cb3b3bb6b21`
- 许可证：MIT。
- 上游文档列出 14 组规则能力，包括曲线、混合、颜色调整、渐晕、选择性颜色、艺术效果、美颜、动态波形和运动流等。它有真实 C++ 实现、OpenGL ES、JNI、图片/摄像/视频接口。
- Android 原生构建支持 ARM64、CMake/NDK；提供关闭 FFmpeg 的 image-only 变体，并有 16KB 页面对齐选项。Ae 移植优先使用 image-only/native frame path，不额外引入其 FFmpeg 依赖。
- 接入方式：把每个实际可执行规则映射为稳定 Ae effect ID、独立中文参数和默认值；每帧按当前动画属性生成规则参数，在同一个原生帧后端执行，接回 Ae 的预览及导出输出。
- 限制：上游是 OpenGL ES 滤镜链，Ae 主渲染路径是 wgpu/CPU；需要有界的帧桥接、线程/GL context 生命周期管理、Alpha/色彩空间测试，不能把它当作直接可调用的 EffectSpec。

### 2. GL Transitions — 两段素材之间的转场

- 仓库：https://github.com/gl-transitions/gl-transitions
- 固定源码：`f95aa4a67716b2e05e25d480361a12d8571abdf8`
- 许可证：每个转场保留自己的许可证；集合以 MIT 为主，也包含 BSD-2-Clause/BSD-3-Clause。
- 上游提供 100+ 转场源、作者/许可/描述/标签、类型化参数、默认值/范围/步长、额外纹理声明和进度值；Rust crate 有 WGSL 片元着色器和 uniform 布局，另有 Android 13+ AGSL 库。
- 接入方式：放在时间轴的 A/B 素材转场节点，读取两边素材在同一时间点的帧，按进度和关键帧参数执行 WGSL，不要伪装成只有一张输入图的普通图层效果。
- 限制：只有上游已生成并验证 WGSL 的转场可走 wgpu；每个转场保留上游作者/许可证记录。A/B 转场数据模型和导出路径仍需实现并测试。

## 补充来源

### GPUPixel

- 仓库：https://github.com/pixpark/gpupixel
- 固定源码：`ef552bf8ce2d0d41fa9b979bfb5c7cf79374ca88`；Apache-2.0；C++17/OpenGL ES/Android。
- 上游中文列表写有 47 种实际滤镜类别（另有 FilterGroup 工具条目），但当前 filter factory 仅主动注册 5 个滤镜。不能按 47 个计入可用数量；未注册滤镜需要逐个激活、参数接线及渲染回归。
- 适合后续补充美颜、人脸形变、艺术处理；人脸检测模型和素材另行审许可证及内存占用。

### G'MIC

- 仓库：https://github.com/GreycLab/gmic
- 固定源码：`ab8edd0e6abc24ff98b4da80dae0416dec274617`。
- 上游 README 说明有 640+ GUI 滤镜和 1000+ 图像处理算法/流程；这些类别会重叠，不能相加当成唯一视频效果。
- 许可证涉及 CeCILL-C / CeCILL 2.1；必须按实际编译模块和分发方式做合规评估。Android NDK、逐帧性能和导出一致性尚未验证。

### lostjared/shaders

- 仓库：https://github.com/lostjared/shaders
- 固定源码：`407b49861a3d005b4a5a6c89453fc2f1ca548c82`；MIT。
- README 宣称 2700+ fragment shaders 和 182 个 compute shaders。它们有不同 texture/history/audio FFT/mouse uniforms；182 个 compute shader 目标是 OpenGL 4.3，不能直接视为 GLES 3/Android 可运行效果。
- 先做 shader 接口分类、编译和能力白名单；不把原仓库预览图/封面带入 Ae。

## 与现有 Ae 工程的匹配

| 来源 | 适配方向 | 主要障碍 |
|---|---|---|
| Android-GPUImage-Plus | 通用图像/视频滤镜 | GLES 与 wgpu/CPU 帧桥接、参数动画 |
| GL Transitions | A/B 双素材转场 | 需要时间轴双输入转场节点、WGSL 合成与导出路径 |
| GPUPixel | 美颜/人脸/图像艺术 | 当前 47 条文档滤镜中仅 5 个 factory 注册 |
| G'MIC | 大型 C++ 图像处理库 | CeCILL 合规、Android NDK 和逐帧性能 |
| lostjared/shaders | 额外 shader 源库 | 输入 uniform 各异、兼容性与安全验证 |

## 绝对验收规则

1. 来源、精确 commit、许可证和第三方素材授权完整记录。
2. 效果必须有真正的渲染后端；菜单、XML、参数表或 Shader 文件存在都不算接入。
3. Ae、AM、CapCraft、Nova 共用同一真实效果实现和属性/关键帧数据；各布局 UI 独立。
4. 同一实现必须覆盖编辑器预览和最终导出，并做保存/重开回归。
5. 只有经过 ARM64 Android 编译、真实渲染、参数边界、Alpha/色彩空间及导出验证的效果才出现在可用效果浏览器和完成数量中。
6. 绝不导入开源仓库或素材包自带的效果封面、缩略图、预览视频/海报。每个完成效果都用 Ae 实际渲染器处理既定公共参考照片，重新生成并按效果 ID 绑定封面。
7. 新来源当前接入数量仍为 0；本次审计/CI 不会把上游目录条数冒充为 Ae 完成数。