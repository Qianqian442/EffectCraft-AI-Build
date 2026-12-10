# CapCraft layout integration — 2026-12-10

## Decision

Add a **third selectable editor workspace named CapCraft**. Do not replace or delete the current Ae workspace or the AM workspace. The CapCraft layout is a source-based port of the community-enhanced CapCraft Forge UI and its matching Concat engine, not a screenshot redraw.

Selected source:
- Repository: https://github.com/android-forge/capcraft-forge
- Release: v0.0.9, published 2026-11-28
- Immutable source commit: `6983266305cbbed8930a15f2e7502315504ad460`
- Licence: AGPL-3.0-or-later
- Base project: https://github.com/bearcraft-studios/capcraft-android
- Base CapCraft source is also AGPL-3.0-or-later.

Why Forge instead of the older base snapshot:
- It contains the base CapCraft app plus its phone-tested changes.
- Release notes add 51 Reel FX items that live on the timeline, can be moved/trimmed/extended and can key opacity.
- It adds 22 Concat looks/effects/transitions, 13 film looks, colour match, clip groups/compound clips, Reel FX editing on the preview, and export/save/touch-target fixes.
- The pinned tree currently has 293 `effect.toml` manifests and 244 WGSL files. These are source-package counts only; they are not a claim that every package is an individually verified, working CapCut effect.
- Forge remains beta and its own README still lists unfinished items, including downloadable music/effect/template libraries, some portrait retouch/lighting tools and some voice/model features.

## Current staging status — 2026-12-10

<escape>Source vendoring has passed its GitHub Actions checks on the branch `ae/native-editor-source-vendor-20261210`.</escape>

- Full pinned source tree is present under `vendor/capcraft-forge/`.
- Provenance is recorded in `vendor/capcraft-forge/AE_SOURCE_PIN.txt`.
- The source import verified 293 effect manifests and 244 WGSL shader files, plus the required AGPL licence, NOTICE, CREDITS and third-party notices.
- The vendor workflow is source-only. It does **not** compile Concat, adapt its Gradle module, connect JNI/session interfaces to Ae, or produce an APK.

The CapCraft Compose screens and Concat engine have now been copied into the Ae repository as source, but are **not yet integrated into the running Ae Android application**. No CapCraft layout selector, session bridge, project/media adapter, isolated native renderer package, or Android device validation is claimed.

## User-visible layout switch

The layout selector will expose three separate editor workspaces:
1. **Ae** — current primary EffectCraft editor.
2. **AM** — AbsentMotion-derived motion-graphics editor, retaining AM keyframe/curve/effect-browser behaviour.
3. **CapCraft** — Forge-derived CapCut-style editor: preview above the multi-row timeline, transport row, bottom tool navigation, clip drawers, Filters / Effects / Overlay / Captions / Adjust / Text / Stickers and the CapCraft home/project screens.

Switching layouts must not destroy the currently open project, selected layer, work-area duration or unsaved changes. The selected workspace is persisted per project and globally as appropriate. The account manager/cloud account stays in the Ae application shell; CapCraft's upstream local-only Home/Me screens must not introduce a second login/account system or disconnect the existing Ae account.

## Source areas to port as a coherent unit

Pinned source root: `src/`.

### Android UI (Kotlin / Jetpack Compose)
- `src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/home/HomeScreen.kt`
- `.../ui/editor/EditorScreen.kt`
- `.../ui/editor/EditorViewModel.kt`
- `.../ui/editor/Timeline.kt`
- `.../ui/editor/Dock.kt`
- `.../ui/editor/PreviewOverlay.kt`
- `.../ui/editor/panels/PanelHost.kt`
- `.../ui/editor/panels/SpeedCurveEditor.kt`
- `.../ui/editor/panels/EffectLayer.kt`
- the effect/filter/transition, adjust, mask, body-effect, text, caption, audio, sticker and export screens used by those panels.

These screens are tightly connected to Forge's `EditorViewModel`, `Engine.kt`, media layer, project model, command protocol and generated Rust/Kotlin bindings. Do not copy a screen without bringing or adapting the interfaces it calls.

### Rust / Concat engine
Port the pinned, matching source for:
- `concat-core`, `concat-project`, `concat-media`, `concat-render`, `concat-effects`, `concat-host`, `concat-export`, `concat-worker`, `concat-stretch`, `concat-text`, `concat-vision`, `concat-speech`, `concat-log`, `capcraft-reelfx` and `zerocopy-proto`.
- The Forge-specific project/document model, effect package registry, renderer, export path, audio/media pipeline, JNI/Kotlin bindings and Android glue.
- All manifests, WGSL shaders, fixtures, LUTs, fonts, material packs, sounds and other assets actually referenced by enabled features.
- The exact `Cargo.lock`, Gradle files, CMake/NDK scripts, FFmpeg and sherpa-onnx build scripts and pinned third-party dependencies from the selected commit.

Do not cherry-pick only the 293 manifests or 244 WGSL files. The engine is what interprets their parameter schemas and evaluates them on the GPU/CPU.

## Ae integration architecture

The existing Ae editor and its C++/Skia renderer remain intact. CapCraft runs as a second, isolated render/editor backend inside the same Ae APK:

- Keep the Forge/Concat engine in its own native library and command/session boundary; do not rename it to the existing EffectCraft engine or overwrite Ae's renderer.
- The Android application shell owns layout selection, account/cloud sessions, shared file permission flow, project chooser and app navigation.
- The CapCraft Compose workspace owns the CapCraft editor panels and calls the pinned Concat session/engine adapter.
- The primary Ae/AM workspaces continue calling the current EffectCraft engine and C++/Skia path.
- Use explicit adapters for project open/import/export and media URI resolution. Do not silently rewrite an Ae/AM project into a Concat document or vice versa.
- A conversion report must separate supported, approximated and unsupported objects, effects, keyframes, masks and audio. Preserve the source project and media when a conversion is lossy.
- Shared account/auth must remain in the Ae shell. CapCraft's original local-only behaviour must not introduce a second account, cloud sync or external network dependency.
- Keep the two rendering queues isolated. A CapCraft renderer failure must not close the Ae process or corrupt Ae project state; cancel/pause jobs when the workspace is not visible and release decoder/GPU resources.

The existing Ae C++ renderer is not automatically compatible with Concat's Rust/WGPU engine or WGSL packages. Do not claim one unified renderer until a tested ABI and render parity exists. C++ remains the primary Ae backend; Concat is only the CapCraft workspace backend at first.

## Licence and source-distribution gate

CapCraft Forge and the embedded Concat engine are AGPL-3.0-or-later. The Forge repository also contains notices for third-party code and data. A direct combined distribution must comply with AGPL source-availability and notice requirements; merely copying UI files while omitting the engine's licence/third-party notices is not acceptable.

The Ae repository currently has no root `LICENSE`. Before merging the integrated CapCraft workspace into a release branch, record the licence decision and:
- preserve the complete AGPL licence text, `NOTICE`, `CREDITS.md` and `THIRD_PARTY_NOTICES.md`;
- retain per-file copyright/attribution and upstream change history where required;
- identify and preserve separate licences for FFmpeg/x264, sherpa-onnx, models, fonts, icons, graphics and MIT Reel FX contributions;
- publish the corresponding integrated source and build instructions for the shipped version, as required by the applicable licence;
- provide a visible app licences/credits screen entry for CapCraft Forge, Concat and the bundled third-party components.

Do not copy proprietary CapCut assets, commercial effect binaries, Nova Editor assets, or paid template packs.

## Phone compatibility and device gates

Forge documents Android 10+ and 64-bit ARM. The Ae target phones (OPPO A55 5G and vivo S16e, Android 13 / 64-bit) meet the stated OS/architecture floor, but the GPU, decoder, memory and export compatibility are not proven until device testing.

Before APK packaging:
- confirm Vulkan/WGPU backend selection and GLES/CPU fallback on each target phone;
- cap simultaneous hardware decoders and GPU texture memory;
- test 720p/1080p previews with multiple overlays/effects and long timelines;
- test keyframe, mask, speed curve, trim handles, group/compound clip and effect-panel touch behaviour;
- test save/reopen, force close/reopen, project conversion and MediaStore/gallery export;
- test thermal/memory pressure and cancellation without app crash;
- compare preview and exported frames for the same project/effect parameters.

## Build and merge gate

This branch is an integration staging branch and is not on the Android APK workflow's push allowlist. Do not merge it to a packaging branch or trigger APK packaging until:
1. the full pinned Forge source and required notices/dependencies are integrated;
2. Forge's Compose UI runs through the Ae application shell without duplicate account flows;
3. the Concat engine and project adapter compile for Android ARM64;
4. every exposed effect has a real implementation, correctly mapped parameters and preview/export parity;
5. the Ae, AM and CapCraft project/layout switching and persistence tests pass;
6. crash, memory, storage, export and device tests pass on OPPO A55 and vivo S16e.

Source inspection, formatting, Kotlin/Rust unit tests and isolated library compilation are development validation, not an APK release. No half-finished APK is to be built or reported as complete.
