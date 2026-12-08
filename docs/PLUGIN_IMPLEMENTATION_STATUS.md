# Ae plugin implementation and acceptance status

Updated: 2026-12-08

This document separates source-level implementations from features that are actually wired into the mobile editor and verified on a device. A module is not considered complete merely because it has a browser entry, compiles, or renders a standalone test frame.

## Current implementation work

| Area | Source-level work in this branch | Still required before full acceptance |
|---|---|---|
| Trapcode Particular compatibility | Dedicated CPU particle state/cache; box, ellipsoid, shell, disk and ring emitters; separate base motion and turbulence fields; 3D camera/sprite rendering; Chinese controls; render and timeline-property tests | Sub-emitters, collisions, auxiliary systems, full shading/lighting controls, motion-blur quality, original-render comparison and device performance |
| Magic Bullet Looks compatibility | 84 flattened parameters; nine independently switchable tool stages; user-selectable curve-before/after-HSL processing; film-fade stage wired into rendering; localized tool-stack labels; performance-focused WASM build | Arbitrary tool reordering, full LUT management, scopes/color-management parity, preset import/export, comparison against the commercial original |
| GeoTracker-style object tracking | Pyramidal Lucas–Kanade model-pin tracking; calibrated robust 6-DoF object-pose solver; sequence warm-start; regression coverage | Model import and pin-placement UI, focal-length calibration UI, occlusion handling, per-frame correction workflow, direct editor command-to-layer integration |
| LoopFlow-style image flow | Dual-mask path correspondence, harmonic mesh extension, inverse-map bilinear image rendering, forward/reverse/ping-pong timing, regression tests | Mobile mask drawing/editing, control-point correspondence UI, effect registry/command integration and timeline preview integration |
| Lockdown-style surface lock | Mask-constrained dense mesh from tracked correspondences; inverse mesh sampling/rendering; regression tests | Mobile tracking-point editor, mesh correction UI, surface paint/reprojection pipeline and timeline integration |
| Newton-style physics | Rapier 2D rigid-body solver; gravity, circle/box colliders, damping, force/torque, fixed/revolute/prismatic/spring joints; deterministic per-frame transforms; command to bake transforms into layer keyframes | Mobile body/joint setup UI, selection-to-body mapping, collision/constraint authoring, cache/re-simulate UX, project persistence and device stress testing |
| Free CC0 materials | Eight original procedural overlays/mattes; CC0 manifest/license; first-run installation to Pictures and Downloads (private fallback); AM one-tap import into the Project panel | Verify on Android 13 scoped-storage configurations and confirm thumbnail/timeline drag-drop on both target phones |
| AM mobile plugin controls | Existing compact effect panel constrained to timeline height; expanded sheet; close controls at both upper corners; effect-specific parameter types remain distinct | Device-size/touch-target review and regression tests on the actual APK |
| Android export | Existing panic-safe start path, no fixed total-RAM gate, one-frame-in-flight scheduling, cancellation/cleanup, H.264 smoke test; added workflow regressions for export and UI preflight | Full APK build, install/run test on OPPO A55 and vivo S16e, real render to MP4, MediaStore/gallery verification, long export and interrupted-export tests |

## Build validation

The independent plugin-engine workflow integrates the Newton, GeoTracker, LoopFlow, Lockdown and Trapcode source overlays into the pinned EffectCraft source tree before running crate tests. The Android workflow also applies the AM UI, free-material, Looks, export and plugin integration scripts before packaging.

Useful test commands run by CI:

- `cargo test -p effectcraft-engine physics2d::tests --lib`
- `cargo test -p effectcraft-track object_pose::tests --lib`
- `cargo test -p effectcraft-track loopflow::tests --lib`
- `cargo test -p effectcraft-track surface_lock::tests --lib`
- `cargo test -p effectcraft-effects particular_ --lib`
- `cargo test -p effectcraft-export android_ --lib`
- `cargo test -p effectcraft-export --test it movie_bytes::h264_movie_bytes_are_pinned`
- `cargo test -p effectcraft-ui-egui effectcraft_export_ --lib`

Passing these tests is necessary but does not replace Android installation, touch workflow, gallery export, and long-duration device verification.

## Effect browser cover and preview acceptance

The effect browser must not use generic generated FX glyphs, category-colored vector art, or a static label as the visual cover for a real effect. Use the supplied dog photo as the common still-image preview source for image/video effects. Render each cover by running that effect's actual registered renderer with its real default parameters against the source image; do not imitate the effect with a category-specific UI overlay. Cache the resulting thumbnail by source-image hash, effect ID, effect implementation version, and parameter preset so that changing the source or renderer invalidates stale covers.

Each effect detail view should show the rendered result and provide an original/processed comparison. Applying the effect from the browser must still add the same registered effect and parameter group to the selected layer, so the cover, detail preview, timeline properties, project serialization, playback, and final export all use the same implementation. Effects that cannot be meaningfully demonstrated on a still image (for example audio-only or temporal tracking effects) must use an appropriate audio/video sample or an honest capability preview rather than falsely claiming that the still photo demonstrates them.

The photo supplied in the conversation is a preview reference for the app. Do not publish the raw uploaded photo into the public source repository without an explicit packaging decision; it can be included as an app preview resource in the release build once the asset is deliberately added to the build inputs.

This cover requirement is not accepted as complete until the thumbnail output is produced by the real renderer and verified for representative blur, color, distortion, keying/matte, particle, and 3D effects on Android. A placeholder FX icon does not pass.
