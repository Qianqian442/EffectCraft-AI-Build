# Shared effect runtime bridge — implementation contract

This document defines the cross-editor effect integration required by the Ae project. It is a runtime contract, not a claim that the bridge is already implemented.

## User-visible rule

Ae, AM and CapCraft use one shared effect catalogue and one canonical effect-instance store. An effect imported from any source is discoverable from every editor surface. A surface may mark an effect as unsupported for its current media/backend, but must not hide it merely because the active layout changed.

**Native parameter interaction is preserved.** The shared layer owns effect identity, source metadata, canonical parameter values, keyframes and renderer routing. Each editor surface owns its native parameter widgets and gestures:
- Ae keeps its original Effect Controls interactions.
- AM keeps its original AM parameter gestures and value controls.
- CapCraft keeps its original Compose/Rust editor controls.

Do not normalize all editors to one slider, numeric field, or keyframe interaction.

## Runtime architecture

1. **Canonical catalogue** — `shared-effect-catalog.json`, generated from source inventories and renderer registrations. IDs are namespaced (`ae:`, `am:`, `capcraft:`, `capcraft-reelfx:`, `community:`). Names are searchable aliases, never identity.
2. **Canonical effect instances** — project data stores the stable effect ID, typed parameter values, keyframes/curves, source-specific opaque payload and schema version. Changing editor surface does not clone, rename, or discard an instance.
3. **Renderer registry** — every renderer registers once with a capability descriptor: frame formats, color/alpha/HDR support, single-frame vs generator vs transition vs audio inputs, resolution and memory bounds. Preview and export route through the same registered implementation.
4. **Surface adapters** — native editor UIs query the same catalogue and read/write the same effect instance. An adapter translates the canonical values into the editor's native control model without replacing its gestures or visual interaction.
5. **Android bridge** — the Ae Android host exposes a versioned, permission-scoped bridge to the embedded native editor Activities. The bridge provides catalogue snapshots, effect-instance read/write, renderer capability queries, and preview/export requests. Calls are asynchronous, bounded, cancellable, and must return explicit unsupported/error results; no blocking render work on the UI thread.
6. **Persistence** — effect changes are committed atomically to the common project store. Unknown source fields are preserved for lossless round-trip. Save/reopen and switching editor surfaces must preserve effect IDs, values and keyframes.

## Capability and availability states

Every catalogue record has separate states:
`inventoried -> license_cleared -> adapted -> registered -> preview_tested -> export_tested -> save_reopen_tested -> android_device_tested`.

Only `android_device_tested` records may be labelled fully usable. Earlier records remain visible as catalogue entries with a truthful status and must not be represented as working effects. An effect may be listed in all three browsers while a surface shows “当前编辑器暂不支持此渲染类型”; this is not permission to silently substitute a different effect.

## Effect-family routing

- Single-frame image filters use a frame renderer.
- Generators declare whether they need a source frame or produce a frame independently.
- A/B transitions declare two clip inputs and timeline overlap semantics.
- Audio effects declare audio buffers, sample rate and channel layout.
- Tracking, masks, models and other asset-backed effects declare their required resources and lifecycle.
- GPU-only effects retain a real GPU adapter; CPU/WASM fallback is allowed only when it implements the same algorithm and passes parity fixtures.

Never force transitions, audio, generators or multi-input effects into the single-RGBA-frame WASM ABI with dummy inputs.

## Required automated acceptance

- All four surfaces load the same catalogue version/hash and return the same stable effect IDs.
- Importing an effect in one surface makes it discoverable in the other two without a second import.
- Each surface retains its native parameter controls; tests assert that surface adapters do not replace gesture/control implementations.
- Parameter edits, undo/redo, keyframes and curves round-trip across surfaces without loss.
- Unsupported renderer capabilities are reported explicitly; no fake preview or export fallback.
- Preview/export pixel fixtures match within declared tolerances.
- Save/reopen and project migration preserve unknown source metadata.
- Android arm64 runtime tests cover memory limits, cancellation, lifecycle recreation and UI-thread responsiveness.

## Current implementation boundary

The existing branch has a namespaced source inventory, a 10,000-slot plug-in capacity, native Ae renderer registrations for selected effects, a CapCraft ReelFX adapter and an eligible Concat WGSL adapter. These do not yet prove that the standalone AM and CapCraft native Activities consume Ae's runtime catalogue/instances. The Android bridge and cross-surface runtime acceptance above remain required work. Nova Editor is explicitly out of scope for this integration phase.

## Ae integration addendum (2026-12-24)

- PR #89's CapCraft Forge runtime contributions are carried into the current Ae integration branch through `community_capcraft_reelfx.rs` (51 ReelFX routines) and `community_capcraft_concat.rs` (only Concat packages with an eligible WGSL renderer path).
- The bridge preserves typed source parameters, routes native text settings outside the numeric WASM ABI, and explicitly declares both RGBA8 Concat and ReelFX adapters as `supports_float() == false`; they reject or clamp extended-range content rather than claiming HDR/32-bpc support.
- ReelFX frame copies are bounded to 8,294,400 pixels with checked dimensions/allocations; the renderer panic boundary returns an effect error instead of terminating the host.
- The APK and native-layout validation workflows apply the CapCraft adapter patch twice, inventory the pinned upstream source, run the 10,000-slot plugin-capacity test, validate license/NOTICE files, run `cargo test -p effectcraft-effects`, and type-check `effectcraft-engine`.
- The catalogue reports 293 Concat source packages and 51 ReelFX routines. The 293 figure is source inventory, not a runtime-success count; audio, transition, unsupported shader and HDR/32-bpc paths remain excluded until separately implemented and tested.
- Original editor ownership is unchanged: Ae, native AM and native CapCraft keep their own parameter/keyframe/curve UX; NV stays disabled pending a genuine NodeVideo implementation.

### Reproducible Android build

The currently verified optional runtime artifacts from successful Actions run `47494206870` remain available until 2027-01-04. The Ae APK workflow accepts the commit marker `[reuse-runtime-artifacts]` to reuse those five runtime archives while rebuilding the APK against the current source revision. This skips only the optional compatibility-runtime rebuild jobs; it does not skip Ae source patching, native editor preparation, renderer compilation, APK packaging or the current source validation.

## PR #89 editor interaction and upgrade migrations (2026-12-24)

- The five native Puppet pin modes (Position, Advanced, Bend, Starch and Overlap) are exposed from the selected Puppet effect controls and continue through the existing native viewer tool / `puppet.addPin` command path.
- Time Remap, Freeze Frame and Time Reverse are exposed in Properties for footage and precomposition layers through existing `layer.enableTimeRemap`, `layer.freezeFrame` and `layer.timeReverse` engine commands. The Time Remap value uses the normal Property row/keyframe pipeline and renderer source-time mapping.
- Existing saved Ae workspaces that use the obsolete imitation name `AM 竖屏` are migrated on load to the real Ae `Default` workspace. The obsolete named workspace is removed, other saved workspaces are preserved, and the original JSON is kept as `workspaces.old.json` before the migrated snapshot is written.
- The migration has a regression test that checks the old file remains untouched until save, the backup contains the byte-identical original snapshot, and a separately named user workspace survives.
- PR #89's vendored frei0r C filters are not included in this adapter. Their upstream `GPL-2.0-or-later` terms are separate from the CapCraft/ReelFX licensing set; they remain quarantined for independent source-distribution and Android WASM validation rather than being silently mixed into this APK.

## Final PR #89 native-editor carry-over

- The Ae Effects Controls panel exposes all five upstream Puppet pin tools for the native Puppet effect: Position, Advanced, Bend, Starch and Overlap. Selection switches the real viewer tool; pin placement remains on the existing `puppet.addPin` path.
- Properties adds Time Remap, Freeze Frame and Time Reverse controls for footage/precomp layers using the existing native layer-time commands. The Time Remap scalar is drawn with the normal transform/property row so keyframe editing remains part of the existing engine pipeline.
- The migration for old `AM 竖屏` saved workspaces is installed into the actual APK source tree (not merely stored in `vendor/`): on load it returns the active layout to Ae Default, removes only the obsolete fake workspace, preserves all other user layouts, and writes the original file to `workspaces.old.json` before the migrated snapshot is saved.
- The dedicated workspace regression runs against the pinned EffectCraft source in both the native-layout validation workflow and the APK build.

- The final Android source-patch verifier now enforces the same two-choice theme contract as the Home/Settings patch: selectable palettes are 原版 and 紫色 only; the obsolete English/Darker/Light options and the old fake-layout workbench menu are not reintroduced.
- The APK build overlays the vendored workspace migration into the pinned upstream EffectCraft checkout before compiling; it does not rely on a repository-only source file that would otherwise be absent from the APK.

## Native AI edit actions (2026-12-24)

- The in-app DeepSeek assistant now exposes two executable editing actions for the selected timeline layers: GMV style (Glow + Echo + CC Force Motion Blur) and Comic style (Cartoon + Find Edges + Posterize).
- Each action applies its effect chain and a short opacity fade using `engine.batch` with `atomic: true`, so either the whole style is committed as one undoable edit or the batch rolls back.
- The six effect IDs are implemented in the pinned EffectCraft v0.21.1 registry/GPU renderers; they are not placeholder names.
- The unsupported `layer.sceneEditDetection` auto-cut button from the older PR #89 helper was deliberately removed because the pinned engine currently marks that command disabled. The UI and model prompt do not claim auto-cut, beat sync, lyrics, auto-shot selection or comic bubbles are implemented.
- Android CI applies the AI helper twice and verifies both supported buttons, the DeepSeek prompt update, and the absence of the unsupported auto-cut control.

- The APK verifier additionally checks that both AI actions use atomic `engine.batch`, contain all six implemented effect IDs, and do not call the disabled `layer.sceneEditDetection` command.

## Home layout selector placement

- The final Home UI layout row is placed immediately below the Home account/plugin-management row in the upper-right Home settings area: `Ae` (current/disabled), `am布局` and `CapCraft` (real native Activity launchers), and `NV` (disabled).
- The old quick-start-panel layout selector was removed. The Home panel only polls child Activity return requests; no layout buttons are added to the editor toolbar, timeline, preview, or workspace canvas.
- The purple/original theme menu remains on the account/plugin settings row; the selector row below does not change editor control geometry.
- Both the APK workflow and native-layout validation apply the account gate, native JNI hooks, Home return poller, and Home settings/plugin manager patch, then assert the two native launch routes and disabled NV control.

## Frei0r carry-over

- PR #89's six selected frei0r filters are carried into the Android build path as source-built, no-host-import EffectCraft API-v1 WASM modules. The pinned GPL-2.0-or-later C sources, Ae bridge, license text, startup module registration, and Wasmi load/render regression are kept together. The six remain build-time/runtime-test candidates until CI passes; this does not claim the full frei0r catalogue or on-device acceptance.
