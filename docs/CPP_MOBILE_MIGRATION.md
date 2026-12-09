# Ae C++ mobile reconstruction and compatibility plan

Status: migration branch opened 2026-12-09. The first portable C++ parameter-state module is implemented and host-tested. Full engine, UI, project, plug-in, and APK migration are not complete.

## Product invariants

- Keep the existing Ae identity, app package/update path, visible Chinese UI, button positions, sizes, colours, panel geometry, and current Ae/AM mode separation. This is an internal reconstruction, not a visual redesign.
- Keep the existing project model and all currently available effects, plug-ins, models, presets, import/export routes, account client, and admin app. No dependency or feature is deleted merely to make the APK smaller or the build pass.
- Keep the AM-style portrait workspace independent from the Ae workspace while sharing the same project/engine state where appropriate.
- Normal editing must not require 10 GB of RAM. High-memory devices may unlock the full-performance profile; the ordinary profile must remain useful on the OPPO A55 5G and vivo S16e.
- Do not call a source-level marker, a compiling APK, or a preview-only mock a completed feature. Require behavior tests and device validation.

## Target architecture

The long-term target is a C++-first application and engine built with the Android NDK and CMake. The presentation layer must be recreated against the existing layout measurements and interaction contract; the project model, command system, renderer, effects, timeline, and plug-in boundaries belong in C++ modules. A very small Java/Kotlin bridge may remain where Android framework services require it (activity lifecycle, system document picker, MediaStore, share sheet, notification/background service, permission result callbacks). It must not contain the editor's business logic.

| Target C++ module | Existing source to audit and preserve | Required behavior |
|---|---|---|
| project | effectcraft-project, project schema, import/export and relink commands | Stable IDs, versioned schema, undo-safe edits, lossless round trips |
| time / keyframe | effectcraft-time, effectcraft-keyframe, timeline and graph editor | Rational/frame-accurate time, interpolation, Bezier handles, roving keys, expressions |
| timeline | effectcraft-track, ui-egui/src/panels/timeline.rs, AM timeline gesture code | Layer reorder, pan, zoom, vertical scroll, trim edges, out-point extension, end-of-comp seeking |
| effects / plugins | effectcraft-effects, effectcraft-plugin, WASM runtime and existing compatibility packs | Unique typed parameters, plug-in identity, sandboxing, presets, no silent no-op controls |
| media / render / export | effectcraft-media, effectcraft-render, effectcraft-gpu, effectcraft-export, FilmCraft codecs | Hardware decoding/encoding where available, bounded frame queues, cancellation and cleanup, CPU fallback |
| tracking / 3D | tracking, masks, puppet, Rapier physics, camera and model tools | Preserve existing algorithms and effect IDs; port against reference-frame regressions |
| Android | current Android builder, JNI and Android gallery/document bridges | Scoped storage, MediaStore, SAF, activity lifecycle, audio focus and thermal state |
| UI | existing Ae UI and independent AM portrait workspace | Pixel/interaction parity; all control state backed by shared C++ models |

The C++ core is migrated module by module behind stable interfaces. Rust remains a temporary reference implementation until a replacement has equivalent tests and project/render output. The final C++-first app must not depend on the Rust editor runtime; do not remove a Rust module before that gate passes.

## Parameter control and crash containment

One parameter model may expose several simultaneous interaction paths. The UI can offer AM-style horizontal scrubbing, a slider, direct numeric entry, wheel/stepper, reset, and a detailed sheet when suitable. This is selected per parameter type and may coexist; it is not a single global interaction mode.

All paths must call one parameter state machine. The state machine validates metadata before clamping, rejects NaN/Inf/overflow, handles reversed/invalid ranges without calling an unsafe clamp, uses incremental pointer deltas, and groups a drag into one undo record. Gesture generation tokens make events from a closed panel, removed effect, or changed layer stale so that delayed touch events cannot mutate a new selection.

A catch-all UI exception/panic boundary is only the outermost recovery layer. It does not repair use-after-free, buffer overrun, data races, stack overflow, aborts, or a native SIGSEGV. Native code therefore needs:

1. ASan/HWASan and UBSan debug variants, tombstone symbolication, native crash IDs and reproducible crash reports.
2. Fuzz tests for project, preset, plug-in metadata and numeric parameter parsers; stress tests for rapid effect switching, touch cancel, undo/redo and background/foreground transitions.
3. Clear ownership for frames, GPU resources, plug-in instances, workers and callbacks; RAII and explicit cancellation/join before destruction.
4. A worker-process/service boundary for untrusted or crash-prone native desktop plug-ins. A plug-in must not be able to take the whole editor down.
5. Regression tests for every previously observed failure, especially adding an effect, opening its controls, continuous adjustment, changing selection during a drag, curve editing, export, and returning from background.

## Timeline and curve design references

AM's visible interactions are a product reference, not source to copy. Alight Motion is closed-source; use a clean-room implementation of the requested touch behavior. The user-facing screen remains the existing AM design.

Study these independent codebases for patterns and compare their licenses before reusing code:

- Shotcut: C++/Qt + MLT; its documented data flow uses UI actions, undoable commands, media-engine mutation, and model/view updates. Good reference for command/undo boundaries and timeline model separation.
- Natron: C++ compositing with node graphs, RAM/disk caching, curve editor and Dope Sheet. Good reference for animation curves and cached compositing.
- Olive: C++ non-linear editor and OpenFX host work. Study plug-in host isolation and its planned crash-recovery/stability work; do not infer that a roadmap item is already complete.
- OpenTimelineIO: C++ editorial interchange model and adapters. Use as an interchange layer for cuts/tracks/transitions/markers; it does not package or replace media, AE effect graphs, plug-in state, or every application's complete project format.

The exact mathematical curve model must preserve the existing Ae/AM interpolation and keyframe semantics. Do not replace effect/property keyframes with a basic video-cut timeline.

## Desktop plug-ins and x86/x64 compatibility

Keep every existing route, including the current Box64/BOX32, Box86, FEXCore, QEMU and Windows compatibility experiments. Do not delete the x86 code because the main phone CPU is ARM64.

CPU instruction translation is only one part of desktop plug-in support. A Windows AEX/DLL may also require Windows APIs, loader behavior, architecture-specific dependencies, Adobe SDK suites/callbacks, parameter lifecycle, pixel formats, render lifecycle, threading and UI integration. The compatibility path must separate:

- Source available + license permits: port/rebuild the module for ARM64 and compare behavior with golden renders.
- WASM plug-in: keep the current sandbox, resource limits and stable host ABI; provide a C++ host implementation.
- Windows x86/x64 binary only: retain the original package, inspect metadata and dependencies, execute only through the isolated translation/Windows/host-ABI route, and report tested capability per plug-in. Do not claim that disassembly or successful loading means it has been ported.
- Unsupported plug-in APIs: preserve the package and show a capability report; do not silently remove, substitute or pretend to execute unsupported controls.

Native third-party plug-ins must never share unrestricted memory ownership with the editor UI. Use message-based, versioned IPC for commands, parameter changes, frames and errors; pass large image buffers through bounded shared-memory handles where practical.

## Project and preset interchange

Keep the original Ae project format as the lossless native format. Use a versioned adapter registry with signature sniffing and explicit capability reports for:

- Ae/EffectCraft mobile projects and supported project bundles.
- Desktop After Effects .aep / .aepx, Adobe animation .ffx, and the separately packaged plug-in families.
- Alight Motion project XML (community-documented format; preserve unknown nodes and fields).
- Node Video / NV projects and CapCut projects using their actual observed variants.
- .nova as a requested import target, but do not assume one universal meaning: public results include a .nova.json project used by Nova Clip, and this is not proof that it is the user's intended producer or schema. Detect and report the exact variant from a real file sample before claiming compatibility.
- OpenTimelineIO .otio, AAF, FCP XML and other editorial interchange formats when their adapters can preserve the required semantics.

Every adapter must preserve unknown metadata where possible, collect/relink media safely, distinguish unsupported features from missing media, and include import/export round-trip fixtures. An import that opens but discards keyframes, masks, effects, fonts, media references or curves is not lossless and must report the losses before confirmation.

## Performance and efficiency rules

- Keep decoded frames and rendered previews bounded; reuse buffers and avoid full-frame CPU copies between pipeline stages.
- Render only what is dirty; cache by stable project/effect state, not by transient widget identity.
- Separate preview quality from final export quality; use tiled/region rendering where supported and hardware acceleration with deterministic CPU fallback.
- Use bounded worker queues and cancellation tokens. Never spawn a thread per slider movement or parameter event.
- Use a single coalesced preview update per gesture frame; commit one undo action at gesture end.
- Make thermal throttling and memory pressure adaptive. Do not impose a fixed 10 GB requirement on ordinary editing.
- Benchmark on both target phones, measure cold start, scrub latency, dropped preview frames, export throughput, peak PSS/RSS, sustained thermal behavior and crash-free stress runs.

## Acceptance gates

1. Portable host tests pass for each C++ module, including malformed inputs and concurrency/stale-event cases.
2. Android NDK builds pass for arm64-v8a; x86_64 build remains available for compatibility tests. This is not a substitute for guest x86 Windows plug-in tests.
3. Golden tests prove project model, curve evaluation, effect parameters, rendered frame hashes/tolerances and export metadata stay equivalent during each module replacement.
4. Device validation on OPPO A55 5G and vivo S16e covers touch gestures, effect changes, long timelines, many layers, 3D/mask work, export, app background/foreground and low-memory recovery.
5. Desktop plug-in tests record a per-package status: inspected, loaded, parameter round-trip, rendered, sustained render. No stage is inferred from the previous one.
6. Release only after APK signature/update path, account system, project imports, gallery publishing and actual device stability are verified.

## Current branch evidence

- C++ modules currently include a validated multi-input parameter controller, rational-frame timeline/viewport model with C ABI and safe Rust wrapper, basic 1D curve utility, and an AE-style numeric/vector/colour animation model with speed/influence easing, auto-Bezier spatial handles, 96-cell Gaussian arc-length path evaluation, muted keys, roving retiming, velocity sampling and time reversal. Opaque path/gradient/text payloads can be retained as shared immutable payloads but their specialized interpolation is not yet ported.
- Preview evaluation uses cached active-key indices; it does not allocate and copy the full keyframe/ease collection on every frame. Index rebuilds happen on edits such as key insert/remove/mute/reorder.
- C++ tests use exact temporal-ease samples preserved from the existing keyframe crate's regression tests, including the 100%-influence midpoint case and custom spatial motion paths.

- Baseline is the repository's main branch at commit 7dcdd7643001d40b5bcd08e010954cb035b809bf (2026-12-09).
- The current vendor/effectcraft source declares a Rust 2024 workspace and the UI crate is Rust/egui/eframe. The existing Android pipeline also applies source patch scripts; those scripts are not proof that the engine is already native C++.
- The existing Effect Controls patch adds Rust catch_unwind boundaries and finite scrub checks. Keep those protections during transition, but add native memory diagnostics and isolation rather than treating panic catching as complete crash protection.
- First C++ slice: native-cpp/ parameter controller and tests. It is not yet wired into the APK.
