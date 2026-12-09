# Ae mobile C++ migration — implementation contract

## Non-negotiable product constraints

- Keep the existing Ae and Ae×am visual layout, button positions, sizes, labels, and established interaction semantics. Change internals, not the user's muscle memory.
- Android is the primary target: Android NDK, CMake, ARM64 first; keep x86/x86-64 compatibility tooling isolated and optional.
- Do not remove existing desktop plug-ins or project importers. Inventory, classify, preserve, and migrate them in place.
- A feature is not complete because it compiles: require functional tests, real rendering, import/export round trips, and OPPO A55 / vivo S16e device tests.
- 10 GB RAM is the full-performance tier, not a basic editing requirement.

## Immediate workstream: parameter crash containment

The first C++ vertical slice is `mobile-core/parameter`. It provides a UI-independent state machine shared by every parameter widget:
- AM-style horizontal drag, slider, numeric input, stepper, and reset all edit the same parameter model.
- A single active gesture token prevents concurrent controls from racing.
- Non-finite values are rejected/normalized; values are range-clamped.
- A gesture commits as one undoable change; cancel restores its initial value.
- Late touch events carrying an old token cannot mutate the next gesture.

This controller is a foundation, not yet wired into the existing Rust/egui effect panel. Integration must replace the current parameter mutation path only after the C++ library and regression tests pass. No broad UI rewrite is authorized.

## Crash investigation and hardening plan

For every effect adjustment, capture effect ID, parameter ID, value type, layer/project revision, render generation, and gesture token. Reproduce crashes under:
1. rapid horizontal swipes and alternating controls;
2. effect removal while a parameter panel is open;
3. layer/project switch during drag;
4. plugin unload/reload during preview;
5. background/resume and Activity recreation;
6. low-memory pressure and GPU context loss;
7. invalid / NaN / infinite / out-of-range parameter values.

Use ASan/UBSan in host tests, Android HWASan where supported, tombstone/native backtrace capture, and deterministic replay. Never hide a crash with a blanket catch; report a recoverable error and keep the editor alive only when state integrity is preserved. Render jobs must use immutable parameter snapshots and generation IDs; stale callbacks are discarded.

## Mobile-first architecture

- C++ engine modules have no Android UI dependencies.
- Android platform adapter owns SAF, MediaStore, lifecycle, permission and surface callbacks.
- Rendering uses capability detection and graceful GPU backend fallback; never hard-code a desktop GPU limit.
- Use bounded worker pools, explicit cancellation, frame-in-flight limits, memory budgets and cache eviction.
- Avoid full-frame copies; use shared immutable frame buffers / reference-counted resources where safe.
- GPU resources are created/destroyed on the owning context thread and recreated after context loss.
- Desktop-only APIs, windowing, file paths, keyboard shortcuts and display assumptions are isolated behind platform interfaces.

## Open-source code research and what to borrow

- Natron: strict GUI/engine/host layering, OpenFX host boundary, demand-driven tiled rendering, cache keys, render clones and thread-local render context. These patterns are useful for avoiding unnecessary recomputation and isolating plug-in failures. See https://natron.readthedocs.io/en/rb-2.6/maintainers/overview.html and https://natron.readthedocs.io/en/rb-2.6/maintainers/architecture.html
- OpenFX: use the stable C ABI for compatible effect plug-ins where the plug-in actually targets OFX. Do not assume an Adobe AEX binary is an OFX plug-in. See https://openfx.readthedocs.io/en/main/
- Kdenlive / MLT: inspect timeline, media graph, render-job and effect integration patterns; do not transplant desktop UI wholesale. See https://github.com/KDE/kdenlive
- NodeVideo: use its documented mobile interaction ideas (value-bar drag, precise numeric entry, curve editing, clip-edge duration changes) as interaction references, not as evidence that its private project format is open. See https://www.nodevideo.com/guide/quick-start
- Android NDK: keep platform services at a narrow JNI boundary; use native C++ for reusable compute and media work.

There is no verified official open-source Alight Motion source tree in this research. Community "AM-style" clones/forks are not proof of AM's internal implementation. Reuse only independently licensed, auditable algorithms and data models; reproduce the requested interaction behavior without copying proprietary code.

## Desktop plug-in compatibility policy

- Preserve all current plug-in files and metadata; never silently delete a plug-in because it is not ARM64-native.
- Classify each plug-in by format, CPU ABI, OS ABI, host SDK, dependencies, license, and required services.
- Rebuild from source for Android ARM64 when source and license permit.
- For OpenFX, implement/extend a C-ABI host adapter. Isolate untrusted plug-ins in a worker process and use versioned IPC/shared-memory frame transport; never load arbitrary desktop binaries into the main Android process.
- Adobe AEX is a separate proprietary SDK/host contract. x86/x64 emulation (Box64/Wine/QEMU) is a compatibility experiment, not a conversion to ARM64 and not a guarantee of AEX support. Keep the existing desktop runtime optional and isolated.
- WASM plug-ins remain a portable sandbox route where supported; keep memory/fuel limits and validate inputs.

## Project and preset compatibility

- Preserve source files and media references; import into a normalized internal project model with a lossless unknown-field/metadata envelope.
- Build format-specific adapters with version detection, schema validation, path traversal protection, missing-media relink, and round-trip fixtures.
- Support native desktop Ae projects and existing supported interchange formats without flattening unsupported features silently.
- NodeVideo's public guide documents ZIP project packages and video-embedded template codes. The `.nova` extension's exact schema was not verified here; do not claim support until real sample files and a format specification or reverse-engineering fixtures are available. Keep unknown data intact and produce an import compatibility report rather than silently dropping data.

## Acceptance gates

1. C++ unit tests and ASan/UBSan pass.
2. Android ARM64 NDK build passes with the same C++ module.
3. Existing parameter UI is wired to the shared controller without layout changes.
4. Parameter stress/replay tests pass with no crash, stale update, or undo corruption.
5. Existing effects/plugins remain inventoried and functional or clearly marked as isolated compatibility-only.
6. Project/preset import round-trip fixtures pass, including unknown metadata retention.
7. APK installs and long-session tests pass on OPPO A55 and vivo S16e.
