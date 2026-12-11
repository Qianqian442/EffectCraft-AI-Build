# 5,000-effect target: source audit and integration constraints

## Current verified source counts (not an additive installed-effect count)

- EffectCraft v0.21.1 registry: 308 entries in `docs/effects.md` at the pinned source revision. These are the current host-native effect implementations.
- CapCraft Forge v0.0.9: 293 Concat effect packages are inventoried; this is a source package count, not proof that they render in Ae.
- CapCraft Forge ReelFX: 51 native ReelFX registrations are adapted to the Ae plug-in interface. Registration is not by itself a complete preview/export validation.
- AbsentMotion v5.5.4: 242 effect definitions are inventoried. The definitions and Kotlin/Skia runtime are not yet hosted by Ae.
- G'MIC: upstream documents more than 640 G'MIC-Qt filters and more than 1,000 predefined image-processing algorithms/pipelines. The CLI's several thousand commands are not all visual effects and must not be counted as such.

These source counts overlap in function and implementation. They must not be summed and advertised as unique, working Ae effects.

## G'MIC integration candidate

Pinned upstream source:
- Repository: https://github.com/GreycLab/gmic
- Commit: `ab8edd0e6abc24ff98b4da80dae0416dec274617`
- Public API: `src/gmic.h`, `src/gmic.cpp`, `src/use_libgmic.cpp`
- License: CeCILL-C and/or CeCILL v2.1; preserve the complete upstream notices and comply with the selected license for redistributed binaries and source.

G'MIC is a portable C++ image-processing library with a documented API and is a stronger mobile integration candidate than importing its Qt interface. Its image operations can be applied to decoded video frames, but each operation must be checked for temporal suitability, memory use, parameter exposure, determinism, and preview/export parity.

The validation workflow now checks out this exact source revision and builds the upstream native library on Linux. This is a source/build compatibility check only; it is not an Android NDK build and does not mean G'MIC filters are already integrated into Ae.

## Required path to count a filter as integrated

A source operation counts only after all of these are true:

1. It has a stable, unique Ae effect ID and a localized name/category.
2. Its controls are typed, validated, have unique parameter IDs, and are connected to Ae's animatable property/keyframe system.
3. Its implementation executes against Ae's frame format without corrupting premultiplied alpha, color space, or HDR values.
4. It renders in the editor preview and the export compositor through the same implementation.
5. It passes automated image-fixture tests, parameter-boundary tests, and an Android arm64 build/runtime test.
6. It is not a duplicate alias, a preset-only variation, a command-line utility, or a source definition with no renderer.

## 5,000 target assessment

The current verified catalog does not establish 5,000 unique, video-capable effects. G'MIC materially expands the candidate pool, but its documented 640+ GUI filters and 1,000+ algorithms/pipelines are still not a verified 5,000-effect library. Reaching 5,000 without inflating the count will require additional independently licensed source libraries and substantial original effect development, followed by the same per-effect acceptance tests.


## 10,000 target supersedes this historical 5,000 target

The current target is 10,000 unique, license-cleared, source-attributed effects across the shared editor experience. Registry capacity, inventories and advertised upstream totals are not completion counts. See docs/10K_EFFECT_MIGRATION.md for the staged conversion, plugin ABI constraints and acceptance gates.