# Ae open-source effect port portfolio

This ledger distinguishes original upstream collections, clean-room ports, and per-engine availability. Counts across collections must not be added as unique effects because categories and algorithms overlap.

## purzOS OFX — MIT, pinned source

- Upstream: https://github.com/purzbeats/purzos-ofx
- Pinned commit: `a7adb40f5be5c5c26afdfed08de3b5ce6ec4990c`
- Upstream inventory: 64 OpenFX effect source files.
- Redistribution: MIT licence retained alongside attribution notices. The OpenFX SDK is a separate BSD-3-Clause dependency and its binaries are not bundled.
- Current native ports: 12 of 64 effects. Remaining upstream effects not yet ported: 52.

| Effect | Ae / EffectCraft | AbsentMotion | CapCraft |
|---|---|---|---|
| Local pixel sort | API-v1 WASM | SkSL EffectCatalog | WGSL package |
| Bloom | API-v1 WASM | SkSL EffectCatalog | WGSL package |
| Chromatic aberration | API-v1 WASM | SkSL EffectCatalog | WGSL package |
| Gradient map | API-v1 WASM | SkSL EffectCatalog | WGSL package |
| Duotone | API-v1 WASM | SkSL EffectCatalog | WGSL package |
| Halation | API-v1 WASM | SkSL EffectCatalog | WGSL package |
| Twirl | API-v1 WASM | SkSL EffectCatalog | WGSL package |
| Ripple | API-v1 WASM | SkSL EffectCatalog | WGSL package |
| Fisheye | API-v1 WASM | SkSL EffectCatalog | WGSL package |
| Bulge | API-v1 WASM | SkSL EffectCatalog | WGSL package |
| Mosaic | API-v1 WASM | SkSL EffectCatalog | WGSL package |
| Posterize | API-v1 WASM | SkSL EffectCatalog | WGSL package |

*Important compatibility note:* some algorithms are adapted for the native mobile shader interfaces. For example, the pixel-sort port uses a short local pixel neighbourhood to bound mobile GPU cost; it is not claimed to be pixel-for-pixel identical to the upstream OpenFX implementation.

## Android-GPUImage — Apache-2.0, pinned source

- Upstream: https://github.com/wasabeef/android-gpuimage
- Pinned commit: `ceea576ec931c2968431ad46f1fb2e6d68a542e2`
- The project references the repository-level Apache-2.0 licence and preserves a NOTICE/LICENCE copy in the generated effect bundle.
- 34 selected filters have clean-room EffectCraft API-v1 WASM implementations and 34 CapCraft native WGSL packages. AM adds 34 searchable compatibility aliases that point to existing native effects, plus 6 new native SkSL filters for effects without a suitable direct entry.
- An additional 8 GPUImage-family shaders (including Glass Sphere, Kuwahara, adaptive threshold and tilt-shift) are separately added as native AM SkSL and CapCraft WGSL entries.

The filter names are exposed in each layout's own effect browser. Where AM points to an existing effect, the alias is searchable but is not counted as another rendering algorithm. The added 8 shader ports are original compatibility implementations informed by public filter behaviour, not copies of proprietary binaries.

## Other audited collections already in the project

| Source | Licence | Ported entries recorded | Native target |
|---|---|---:|---|
| CraftPlugins | MIT | 10 | EffectCraft API-v1 WASM |
| Kadro | MIT | 26 | AbsentMotion SkSL and CapCraft WGSL |
| Android-GPUImage | Apache-2.0 | 34 filters + 8 additional shader ports | EffectCraft WASM, AM aliases + SkSL, CapCraft WGSL |
| purzOS OFX | MIT | 12 | EffectCraft WASM, AbsentMotion SkSL, CapCraft WGSL |

These numbers are per source-to-engine port records, not unique visual algorithms; GPUImage AM aliases in particular reuse equivalent native effects rather than adding new renderers. Similar effects, such as glow, glitch, pixelate, and camera shake, intentionally remain independently named where their controls or behaviour differ.

## Browser discovery and execution path

- EffectCraft / Ae: built-in WASM modules are embedded in the Android launcher, installed into the normal `Plug-ins` directory and loaded through the existing EffectCraft plug-in runtime. The EffectCraft effect browser reads the dynamic engine effect registry, so loaded effects appear alongside native effects.
- AbsentMotion: each native definition is inserted into `shared/assets/effects/index.json` and gets its own JSON + SkSL file. The native EffectCatalog reads the index when it loads.
- CapCraft: each package gets its own `effect.toml`, `effect.wgsl` and fixture file under `src/crates/concat-effects/packages/`. The crate build script discovers the folders and embeds them into the native package catalogue.

## Verification gates

The work is not marked device-complete until all of these are true:

1. Each WASM module compiles and its per-effect render regression changes finite pixels.
2. Each AM SkSL definition parses in the real Skia runtime and is visible in the native EffectCatalog.
3. Each CapCraft package passes manifest loading, Naga WGSL compilation and GPU probe tests.
4. The full Ae APK integrity check finds every expected module ID inside the packaged ARM64 native library.
5. The native AM and CapCraft layouts are actually included in the Ae APK, then exercised in preview and export on the supported Android devices.

A green source-port workflow is not an APK, and a compiled standalone package is not proof that the corresponding native editor has been embedded in Ae. Do not mark those later gates complete without their own evidence.
