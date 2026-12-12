# Open-source video effect ports and browser coverage

This inventory describes source-licensed or clean-room effect integrations. Counts below are **module/catalogue counts**, not a claim that every entry is visually unique or pixel-identical to a named commercial effect.

## Sources and current integration

| Source | Upstream size / licence | Current Ae integration | Native AM / CapCraft integration |
|---|---|---:|---|
| EffectCraft built-in catalogue | 308 documented engine effect definitions; EffectCraft source licence | Native EffectCraft engine catalogue | Not wholesale imported; each native layout has its own effect catalogue |
| Wasabeef Android GPUImage | Apache-2.0 | 34 API-v1 WASM compatibility modules, bundled into Ae | Eight supplementary native shader modules are added in this integration; the remaining 34-filter catalogue is not yet fully mirrored |
| purzOS OFX | 64 OpenFX effects; MIT | 12 API-v1 WASM ports | The same 12 are imported as native AM SkSL and CapCraft WGSL effects |
| CraftPlugins | 10 MIT API-v1 WASM plug-ins | 10 modules bundled into Ae's original plug-in browser | Not yet ported to the separate AM / CapCraft shader engines |
| Kadro | MIT effect catalogue | Shared-source imports may be added separately; do not combine this count with the mobile WASM packs | 26 native effects imported into AM and CapCraft |
| Additional clean-room compatibility shaders | Original Ae implementations; reference behaviours documented against GPUImage-style filters | Eight API-v1 WASM modules | The same eight are generated as native AM SkSL and CapCraft WGSL entries |
| NE-style compatibility | Clean-room Ae implementations; no Nova proprietary source or assets copied | Seven API-v1 WASM modules | These seven are not yet all mirrored into AM / CapCraft |

## What is actually visible in each layout

### Ae
The original Effects & Presets browser reads the EffectCraft registry. It includes built-in engine effects and API-v1 WASM plug-ins loaded at Android startup from the built-in Plug-ins folder. The registry capacity is being patched from the upstream 64-slot limit to 256 slots for the Android build; the patch must pass CI and the final APK build before this is described as device-verified.

### AbsentMotion (AM)
AM uses its own EffectCatalog: indexed JSON entries with native SkSL shaders. The current imported shared catalogue includes 26 Kadro effects, 12 purzOS effects, and eight additional clean-room shader effects. An effect is counted as native AM support only when its index entry and SkSL shader are present.

### CapCraft
CapCraft uses its own package discovery and WGSL renderer. The current imported catalogue includes 26 Kadro effects, 12 purzOS effects, and eight additional clean-room shader packages. An effect is counted as native CapCraft support only when its package manifest and WGSL shader are present.

## Important limits

- A WASM module visible in Ae does **not** automatically become runnable in AM or CapCraft. The three layouts have separate rendering and effect catalogue systems.
- The eight supplementary GPUImage-family shaders are independently authored. Glass Sphere and Kuwahara were informed by the public GPUImage filter catalogue; no upstream Java, shader source, or binary is copied into these new packages.
- The GPUImage Apache-2.0 licence text and attribution notice are retained alongside the Ae pack and the new native layout packages.
- The purzOS source repository contains 64 effects. Only 12 are currently ported; the remaining 52 are not represented as working effects.
- The full CraftPlugins set is only integrated into Ae's WASM loader at present.
- The NE / NovaVision public catalogue advertises more effects than the publicly verifiable licensed assets available here. The project does not claim complete Nova parity or reproduce Nova's decompiled proprietary implementation.

## Build and verification gates

Each effect must pass the relevant gate before it is called integrated:

1. **Catalogued:** a real entry exists in the target layout's own browser catalogue.
2. **Shader / module validated:** the API-v1 WASM, SkSL, or WGSL source compiles and its effect output is tested.
3. **APK embedded:** final APK inspection confirms the module / shader package is included in the application.
4. **Device verified:** add the effect to a real project, adjust and keyframe parameters, save/reopen, preview and export on the target Android devices.

A successful static script or catalogue check is not equivalent to a successful Android APK build or device test.
