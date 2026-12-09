# Ae native C++ core

This directory contains the first independently compiled C++20 modules for Ae. It is not a placeholder UI and does not claim that the existing Rust editor has already been replaced.

## Implemented modules in this slice

- **Parameter controller**: one parameter can be adjusted by AM-style incremental horizontal touch drag, slider, direct numeric text, wheel, stepper, or reset. All modes share finite/range/step validation. A gesture forms one before/after undo unit; cancel restores its starting value; generation tokens reject delayed input after selection/effect changes. The numeric parser is locale-independent and avoids floating-point std::from_chars, which is missing in some Android NDK libc++ versions.
- **Timeline model**: frame indices are integral, frame rates remain rational (for example 30000/1001), clip out-points are exclusive, clips can be moved and their right out-point extended, locked clips are protected, and visible extent may grow without silently changing the composition's explicit duration.
- **Viewport model**: pan, anchor-preserving zoom and playhead visibility keep the end of long timelines reachable instead of truncating the scroll range at a fixed duration.
- **Curve model**: linear, hold and cubic-Bezier segments, key insertion/move/removal, validation of monotonic time handles, bounded Bezier-time inversion, and safe rollback when an edit would invalidate adjacent handles.
- **Concurrency boundary**: parameter, timeline and curve models protect mutable state; curve and timeline readers receive snapshots rather than references into vectors that may be changed by another thread.

These are engine foundations, not final visual editors. The current slice does not yet reproduce all existing Ae/AM timeline semantics, time-remapping, spatial keyframes, expressions, every interpolation mode, the original project graph or the full graph editor.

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

The C++ modules are currently separate from the existing Rust/egui application and are not yet wired into its live UI or included in a released APK. The old engine and compatibility paths remain intact as a reference and fallback until each replacement passes functional, project round-trip, render-equivalence and device tests. Do not remove any existing plugin or runtime dependency during this migration.
