# Ae native C++ core

This directory contains independently compiled C++20 engine modules for the Ae mobile reconstruction. It is not a placeholder UI and does not claim that the existing Rust editor has already been replaced.

## Modules in this slice

- **Parameter controller**: one parameter can be adjusted by AM-style incremental horizontal touch drag, slider, direct numeric text, wheel, stepper, or reset. All modes share finite/range/step validation. A gesture forms one before/after undo unit; cancel restores its starting value; generation tokens reject delayed input after selection/effect changes. The numeric parser is locale-independent and avoids floating-point from_chars, which is missing in some Android NDK libc++ versions.
- **Timeline model**: frame indices are integral, frame rates remain rational (for example 30000/1001), clip out-points are exclusive, clips can be moved and their right out-point extended, locked clips are protected from movement/trimming/deletion, and visible extent may grow without silently changing the composition's explicit duration. It has a C ABI and safe Rust owner for incremental UI integration; indexed clip reads and lightweight metrics avoid copying the entire clip array on every query.
- **Timeline viewport**: pan, anchor-preserving zoom and playhead visibility keep the end of long timelines reachable instead of truncating the scroll range at a fixed duration.
- **Basic curve utility**: linear, hold and cubic-Bezier segments, key insertion/move/removal, validation of monotonic time handles and bounded Bezier-time inversion.
- **AE-style animation model**: per-dimension temporal speed/influence, linear/Bezier/hold sides, AE-style time-curve solving (including overlapping influences), auto-Bezier slopes, 2D/3D spatial tangents, 96-cell arc-length tables with Gaussian quadrature, muted keys, roving retiming, velocity sampling and time-reverse metadata. An edit-time activity index means preview evaluation does not copy the full keyframe/ease arrays every frame. Numeric, vector and RGBA animation are implemented; opaque Path/Gradient/Text payloads are retained by shared handles but their original specialized interpolation is not yet ported.
- **Concurrency boundary**: parameter, timeline, curve and animation models protect mutable state; timeline/curve readers receive snapshots rather than references into vectors that may be changed by another thread.

These are engine foundations, not final visual editors. The current slice does not yet reproduce the entire original property Value model (including full shape-path and gradient interpolation), time-remapping, every spatial editing tool, expressions, all interpolation metadata, the original project graph or the full graph editor.

## Build and test

    cmake -S native-cpp -B build/native-cpp -G Ninja -DCMAKE_BUILD_TYPE=Debug
    cmake --build build/native-cpp
    ctest --test-dir build/native-cpp --output-on-failure

A sanitizer build can be run with:

    cmake -S native-cpp -B build/native-cpp-asan -G Ninja -DCMAKE_BUILD_TYPE=Debug -DCMAKE_CXX_FLAGS="-fsanitize=address,undefined -fno-omit-frame-pointer" -DCMAKE_EXE_LINKER_FLAGS="-fsanitize=address,undefined"
    cmake --build build/native-cpp-asan
    ctest --test-dir build/native-cpp-asan --output-on-failure

The GitHub workflow also cross-compiles the library with Android NDK for arm64-v8a and x86_64. This is a compilation gate, not a Windows x86 plug-in execution test.

## Integration status

The C++ modules are currently separate from the existing Rust/egui application and are not yet wired into its live UI or included in a released APK. The old engine, original projects, all existing plug-in packages and compatibility routes remain intact as a reference and fallback until each replacement passes functional, project round-trip, render-equivalence and device tests. Do not remove any existing plugin or runtime dependency during this migration.
