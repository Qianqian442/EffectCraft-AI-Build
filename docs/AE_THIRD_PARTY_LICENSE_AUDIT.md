# Ae 第三方许可证核对记录

> 源码/许可证文件核对记录，不是法律意见，也不代表最终 APK 已通过许可证验收。

## AbsentMotion
- 固定来源：`vendor/SOURCE-VERSIONS.md` 记录的 `Comett1225/AbsentMotion` v5.5.4，commit `5eac10104630ba40706b825e6ff6878e0e804a61`。
- `vendor/absentmotion/LICENSE` 为 Apache License 2.0。分发时应保留许可证文本、适用 NOTICE/归属声明，并遵守修改文件标注与版权/专利/商标声明保留要求。

## CapCraft Forge、CapCraft 与 Concat
- 固定来源：`vendor/SOURCE-VERSIONS.md` 记录的 `android-forge/capcraft-forge` v0.0.10，commit `7980a5af89407a95957570f3a0262aabfb9e0f26`。
- `vendor/capcraft-forge/LICENSE` 为 GNU AGPL v3；README/CREDITS 将 Forge、原始 CapCraft 与 Concat 标注为 AGPL-3.0-or-later。
- CREDITS 明确 Forge 是非官方修改版，基于 ArtCraft Team 的 CapCraft for Android，并以 Jareer Abdullah（jub0t）及 Concat 贡献者的 Concat 为引擎。发行主体需履行适用的源码提供、版权归属和界面法律声明义务。

## 主要依赖
CapCraft Forge 的 CREDITS/THIRD_PARTY_NOTICES 列出 FFmpeg（LGPL-2.1-or-later）、whisper.cpp/ggml（MIT）、ONNX Runtime（MIT）、sherpa-onnx（Apache-2.0）、espeak-ng（GPL-3.0-or-later）、piper-phonemize（MIT）、UniFFI（MPL-2.0）及字体/图形资源。CREDITS 特别指出 espeak-ng 会编译进应用二进制或随 sherpa-onnx 库分发；其 GPL 义务必须纳入发布复核。

## 尚未验收
1. 尚未证明最终 Ae APK/AAR 实际包含全部许可证与 NOTICE。
2. 仍需逐项检查预构建二进制、静态/动态链接组件、模型、字体和媒体素材，生成完整第三方声明清单。
3. AGPL/GPL 源码交付与界面法律声明需由发行主体确认。
4. 许可证不明或来源未获授权的效果/资源继续隔离。
