# EffectCraft native and third-party plug-in support

Ae should preserve the extension model of the upstream desktop EffectCraft host. The extension types are distinct and must not be conflated.

| Extension | Desktop behavior | Android behavior / boundary |
|---|---|---|
| Rust EffectPlugin | Native Rust implementation of upstream effectcraft_effects::plugin::EffectPlugin, registered with register_plugin(Arc<dyn EffectPlugin>). It is compiled and linked into the desktop host; the upstream API does not define an arbitrary Rust trait-object DLL ABI. | A Rust plug-in can be built for ARM64 and linked into the Android host. Copying an external desktop binary into the APK does not make it ARM64-compatible. |
| WebAssembly .wasm | External effect module loaded by upstream effectcraft-plugin, with a constrained sandbox and versioned manifest/ABI. | The same Wasmi runtime can load portable WASM modules from Ae's private Plug-ins folder; Android startup scanning is installed by the build integration. |
| JSX / JS scripts | Upstream After Effects-style scripting object model; edits are engine commands and undoable. | Available where the host links effectcraft-script and supplies file access. Scripts remain subject to scripting permissions and the supported API surface. |
| ScriptUI panels | Script-driven controls exposed through upstream ScriptUI. | Android may render only controls supported by its mobile panel renderer; desktop docking behavior is not assumed to be identical. |
| Adobe After Effects .aex / .plugin | Not the same ABI as EffectCraft's Rust or WASM plug-in API. | Requires the separate Adobe compatibility route with a matching host ABI, runtime and successful effect-render tests; CPU translation alone is insufficient. |
| Adobe .jsxbin, CEP .zxp, UXP .ccx, .ffx | Separate script, panel and preset formats, not native EffectCraft effect modules. | Require their own runtime/parser/translator and compatibility tests; archive extraction is not execution support. |

## Integration requirements
1. Keep the upstream EffectPlugin API and WASM loader; do not invent a binary layout for Rust trait objects.
2. Desktop-native Rust effects are added as Rust crates/modules to the desktop host build and registered during host startup. Every plug-in needs a stable ID, manifest, validated parameters and a real renderer.
3. External portable effects use the upstream WASM format and loader. Keep manifest/API validation, sandbox limits and render failure reporting.
4. Android startup scans the private Plug-ins directory for supported WASM modules. Desktop-only .dll, .so, .dylib, .aex or .plugin files are not treated as loadable Android modules.
5. Keep original third-party packages and licenses. Do not silently convert unsupported plug-ins into placeholder effects.
6. Report a plug-in as usable only after import, load, parameter editing, preview, export, save/reopen and platform tests pass.

The upstream guide is storytold/effectcraft/docs/plugins.md; the API is defined in crates/effects/src/plugin.rs and the WASM loader in crates/plugin. Use the API version from the EffectCraft source revision pinned by the build.

## 10,000-effect registry capacity

The Android adapter expands the pinned EffectCraft v0.21.1 shared Rust/WASM plug-in registry to 10,000 slots and regenerates the static Rust render trampolines to match. This is a capacity ceiling, not an installed-effect count. Each module must still pass the upstream API-v1 manifest and render ABI checks.

Migration policy:
- Import a compatible existing WASM module unchanged only after its checksum, ABI, manifest, parameter schema and real render output are verified.
- Port native source into WASM only by rebuilding or rewriting its rendering logic to export the EffectCraft ABI. Renaming a DLL, SO, AEX or Rust library is not conversion.
- GPU/WGSL, audio and two-input transitions need their appropriate host renderer or adapter when the single-frame CPU WASM ABI is insufficient.
- Keep source-inventoried, WASM-built, loaded, preview-tested, export-tested and Android-device-tested counts separate.