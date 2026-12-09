# Ae native C++ core

This directory is the first real C++ migration slice for Ae. It is not a placeholder UI and it does not claim that the existing Rust editor has already been replaced.

## Current implementation

ae_parameter_core is a portable C++20 parameter state machine. One stable parameter can be adjusted through horizontal touch/drag, slider, text entry, wheel, stepper, or reset. Each input path uses the same finite-number, range, and optional step validation. A gesture is committed as one before/after change for undo/redo; cancellation restores the starting value; a generation token invalidates delayed pointer events after an effect/layer is switched or removed.

The horizontal-drag API deliberately consumes a per-frame pointer delta. Callers must not feed cumulative displacement from the start of the drag.

## Build and test

    cmake -S native-cpp -B build/native-cpp -G Ninja -DCMAKE_BUILD_TYPE=Debug
    cmake --build build/native-cpp
    ctest --test-dir build/native-cpp --output-on-failure

A sanitizer build can be run with:

    cmake -S native-cpp -B build/native-cpp-asan -G Ninja -DCMAKE_BUILD_TYPE=Debug -DCMAKE_CXX_FLAGS="-fsanitize=address,undefined -fno-omit-frame-pointer" -DCMAKE_EXE_LINKER_FLAGS="-fsanitize=address,undefined"
    cmake --build build/native-cpp-asan
    ctest --test-dir build/native-cpp-asan --output-on-failure

## Integration status

This library is currently host-tested and is the first C++ core module. It is not yet wired to the existing Rust/egui UI or packaged into the APK. The Android NDK CI job checks that the same library compiles for Android ABIs; actual UI wiring and device interaction tests remain separate gates.
