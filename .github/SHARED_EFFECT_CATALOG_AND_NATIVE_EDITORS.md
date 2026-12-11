# Native editor surfaces + one shared effect catalogue

Status: implementation contract for the four-editor Android app. This document supersedes any workspace plan that treats AM, CapCraft or Nova as a rearranged Ae dock layout.

## Product behavior

- Ae remains the original Ae editor.
- AM, CapCraft and Nova are separate editor application surfaces. Selecting one opens that editor's own native page/navigation, not an Ae dock tree, reskinned Ae page, embedded Ae toolbar or blended UI.
- Each editor keeps its own editing controls, timeline, preview arrangement, parameter panels, gestures and navigation.
- Switching back returns to the editor selector without discarding the active editor session.
- The four editors are surfaces inside one Android app distribution; this does not require four separately installed APKs.

## One effect catalogue shared by all four editors

There is one canonical effect catalogue and one effect identity space for the whole app. Effects are not partitioned by active layout. The catalogue contains effects contributed by Ae, AM/AbsentMotion, CapCraft/Forge, Nova (once its exact source is identified), and independently implemented compatible effects.

Every editor's native effect browser queries the same catalogue. Therefore an effect imported from AM remains available while editing in Ae, CapCraft or Nova, and vice versa, subject to declared media/renderer compatibility. The editor surface controls presentation only; it must not hide another editor's effect collection.

### Canonical effect record

Each accepted effect record must provide:
- stable namespaced ID (for example `am:<source-id>`, `capcraft:<source-id>`, `ae:<source-id>`, `nova:<source-id>`, or `community:<author>/<id>`);
- localized display name, category, searchable aliases and source attribution;
- exact source repository, immutable commit/tag, original license and required notices;
- renderer adapter and supported pixel formats, color spaces, alpha/HDR behavior and resolution bounds;
- typed parameter schema including IDs, defaults, ranges, units, enums and validation;
- keyframe/interpolation/curve capability declarations;
- preview and export renderer entry points using the same implementation or a parity-tested equivalent;
- deterministic fixtures, registration tests and pixel-changing render smoke tests.

IDs must not be deduplicated by display name alone. Semantically equivalent effects should be linked as aliases only after parameter and output semantics are compared. Never inflate counts by renaming or duplicating a shader.

## Renderer and project interoperability

- The shared catalogue is the source of truth for effect discovery and effect identity.
- Source-native renderer code is retained behind adapters; do not replace a real source renderer with a placeholder or approximate visual filter and claim a port.
- The shared project model stores namespaced effect IDs and canonical parameter values/keyframes. Source-specific metadata needed for lossless round-tripping is preserved in an opaque extension payload.
- If an editor cannot represent a parameter, it must preserve it and clearly report that it is not editable there; it must not silently drop it.
- All four editors invoke the same project effect instances and preview/export compositor. Source-specific renderers are registered once and callable from every editor.
- An effect is counted as integrated only after it is discoverable in all four effect browsers, renders in preview, renders in export, preserves parameters/keyframes on save/reopen, and passes its fixtures on Android arm64.

## Native source integration rules

1. AM: integrate the selected AbsentMotion Android editor surface and its own engine/module; retain AM's Compose UI and native editing behavior. Do not substitute an Ae portrait layout. Respect the exact upstream/fork license and notices.
2. CapCraft: integrate the selected CapCraft Android editor surface and its Rust/WGSL effect runtime as a separate module. Keep its own UI and gestures. AGPL-3.0-or-later obligations must be resolved before distributing a combined binary.
   - Current renderer bridge: eligible Concat WGSL Effect/Filter/Generator packages retain their original ShaderPass and Concat WgpuCompositor behind Ae's native effect API. This first adapter supports SDR RGBA8 only; HDR/extended-range input is rejected rather than silently clipped. Audio and two-input transition packages are not counted by this adapter.
   - The compatibility bridge crosses Ae's CPU plug-in frame boundary, so each applied pass converts pixels to/from RGBA8 and reads the Concat GPU result back to CPU. It is correctness-first, not a shared-device/zero-copy optimization, and may be too slow for stacked effects until the GPU-native bridge is completed.
3. Nova: do not select a similarly named code editor or placeholder. Pin the exact Nova video-editor repository and version before importing its native UI or effect catalogue.
4. Ae: retain the existing Ae surface and its original navigation and editing tools.

## Completion gates and truthful counts

Track each source effect separately as: inventoried -> license-cleared -> adapted -> registered -> preview-tested -> export-tested -> save/reopen-tested -> Android-device-tested.

Report counts for each stage and each source. Inventory totals, manifests, menu entries, shader files, upstream unit tests and desktop-only builds are not integrated-effect counts. Do not claim a four-editor build is complete until the native source modules compile into the Android app and each editor can be opened and exercised on-device.

## Explicitly rejected implementation

A workspace created by rearranging Ae's `DockArea`, `Timeline`, `EffectControls` or `EffectsPresets` is not a native AM, CapCraft or Nova editor. Such a workspace may remain only as a temporary development harness and must not be presented as the requested editor. No cross-editor style mixing is allowed.

## Current Android activation status

- Selectable in the current Ae APK source: the original Ae editor and the separate Ae×am portrait editing surface. The Ae×am surface is still Ae-backed; it is not the native AbsentMotion application.
- Audited but not yet embedded as native Activities: AbsentMotion and CapCraft Android. Their source renderers and UI modules remain separate projects.
- Not yet verified: the exact NovaVision video-editor source repository. A similarly named code editor is not an acceptable substitute.
- CapCraft and Nova are therefore disabled in layout switchers until their original Android editor Activities, renderers, project handling and shared-catalogue access are integrated. They are not represented by Ae DockArea arrangements.

The Home upper-corner tool menu is being installed on both Ae Home and the AM portrait Home, using the existing project import/export and plug-in commands. The only active theme choices are 原版主题 and 紫色主题.
