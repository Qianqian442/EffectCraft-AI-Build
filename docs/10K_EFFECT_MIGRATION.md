# 10,000-effect migration plan

The 10,000 goal supersedes the older 5,000-effect planning target. Ae has one shared effect catalogue for its four editing workspaces. The goal is 10,000 unique, source-attributed implementations, not 10,000 menu labels, aliases or parameter variations.

**Registry capacity is not delivery progress.** Every effect keeps separate counters for source-inventoried, license-cleared, adapted, built as WASM or native code, loaded, preview-tested, export-tested, save/reopen-tested and Android-device-tested. Only the final accepted stage is reported as usable.

## EffectCraft plugin model

The pinned EffectCraft v0.21.1 source supports both native Rust EffectPlugin implementations, linked into the host and registered at startup, and external WebAssembly modules loaded through the Wasmi runtime. The two forms share the effect registry, but a Rust trait object is not a portable binary ABI.

A native Rust/C/C++ effect can become a WASM plugin only after its rendering logic is ported or rebuilt behind the EffectCraft API-v1 ABI. The module must export the API version, manifest, allocator and render entry points and obey sandbox memory/fuel limits. Compatible upstream WASM can be loaded directly after checksum and ABI validation.

The WASM ABI receives a single RGBA-f32 frame and numeric parameters. Source effects requiring a GPU context, WGSL/GLSL-specific uniforms, multiple clip inputs, audio samples, file access or model assets need an appropriate host adapter or a real algorithm port. Do not force them through the single-frame ABI with dummy implementations.

## Audited source inventory

| Family | Source evidence | Current count | Migration boundary |
|---|---|---:|---|
| EffectCraft / Ae | Pinned v0.21.1 host registry documentation | 308 host-native effect registry entries | Keep original host renderer and map stable identities into the shared catalogue |
| AM | AbsentMotion 5.5.4, commit 5eac10104630ba40706b825e6ff6878e0e804a61 | 242 effect definitions | Port the C++/Skia frame operations and Kotlin parameter semantics; JSON definitions alone are not renderers |
| CapCraft | CapCraft Forge, commit 6983266305cbbed8930a15f2e7502315504ad460 | 293 Concat packages plus 51 ReelFX routines | Preserve AGPL source/notices; map WGSL packages, native drawing routines, audio and two-input transitions through matching engines |
| NV / Node Video | No verified redistributable editor-engine source found | No source count claimed | Build clean-room equivalents from public feature descriptions or independently licensed algorithm sources; never import APK/paid assets/decompiled code |
| Nova Editor / NovaVision | Proprietary product and decompiled reference; no verified redistributable source | No source implementation count claimed | No decompiled code, proprietary resources or paid packs copied; use clean-room implementations or compatible open-source algorithms |
| Additional open-source pools | Android-GPUImage-Plus, GPUPixel, GL Transitions, G'MIC, lostjared/shaders | Source/interface inventories exist; not accepted effects yet | Port only individual effects with reproducible render code, complete licenses, mobile compatibility and preview/export parity |

Source catalogues from open-source alternatives are not the proprietary commercial editors themselves. AbsentMotion is an independent Alight Motion-compatible project; CapCraft Forge is a community project built around Concat. Their effects can be migrated under their actual licenses, but they do not prove exact official Alight Motion or CapCut parity.

## Conversion order

1. Portable CPU filters: port licensed Rust/C/C++ implementations into API-v1 WASM; preserve typed parameters, keyframes, alpha, color space and memory limits.
2. Existing upstream WASM: verify SHA-256, API, manifest, no-import rule, fuel behavior and render output, then install into Ae's private Plug-ins folder.
3. GPU single-frame filters: retain the source GPU implementation behind an Android-capable native host adapter when WGSL/GLSL cannot run in the CPU WASM ABI. WASM is a portable fallback only after a true CPU port.
4. Transitions, audio and generators: keep two-input transition, audio-sample and generator interfaces distinct. Do not misclassify them as single-layer image filters.
5. Proprietary NV/Nova catalogues: use clean-room implementations and independently licensed algorithms; never import reverse-engineered proprietary code, assets or paid packs.

## Acceptance gate

- Stable source-namespaced effect ID, unique typed parameters, Chinese display labels and searchable aliases.
- Immutable repository commit, license and third-party notice retained.
- Real rendering implementation, not metadata, menu rows, sample images or duplicate presets.
- Same semantics in editor preview and export; deterministic fixtures and parameter-boundary tests.
- Android arm64 compile and runtime tests; save/reopen preserves all effect data.
- The cover is generated from the actual Ae renderer using the shared reference photo. Upstream thumbnails and source-pack covers are not imported.

The current audited sources do not yet provide 10,000 accepted effects. The registry-capacity change only removes a host-side ceiling; it does not mark unported source entries as installed or usable.
