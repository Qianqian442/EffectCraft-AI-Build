# Ae plugin implementation and acceptance status

Updated: 2026-12-08

This document separates source-level implementations from features that are actually wired into the mobile editor and verified on a device. A module is not considered complete merely because it has a browser entry, compiles, or renders a standalone test frame.

## Current implementation work

| Area | Source-level work in this branch | Still required before full acceptance |
|---|---|---|
| Trapcode Particular compatibility | Dedicated CPU particle state/cache; box, ellipsoid, shell, disk and ring emitters; separate base motion and turbulence fields; 3D camera/sprite rendering; collision-plane bounce/restitution; collision-triggered secondary particles; adjustable sphere light direction/colour, ambient, diffuse, specular and roughness; Chinese controls; render, timeline-property, collision and lighting regressions | Arbitrary collision geometry / layer-depth collisions, independently configurable multi-stage auxiliary systems, surface/volume collision response, per-particle shadow receiving, original-render comparison and Android device performance |
| Magic Bullet Looks compatibility | 84 flattened parameters; nine independently switchable tool stages; user-selectable curve-before/after-HSL processing; film-fade stage wired into rendering; localized tool-stack labels; performance-focused WASM build | Arbitrary tool reordering, full LUT management, scopes/color-management parity, preset import/export, comparison against the commercial original |
| GeoTracker-style object tracking | Pyramidal Lucas–Kanade model-pin tracking; calibrated robust 6-DoF object-pose solver; sequence warm-start; direct solve from saved Motion Tracker groups by mapping each Attach Point track to user-supplied 3D model coordinates; result bakes editable 3D transform keys to a model layer | Touch UI for model-pin coordinate assignment and camera calibration, per-frame confidence/occlusion correction, render-time model-pose verification and Android device testing |
| LoopFlow-style image flow | Dual-mask path correspondence, harmonic mesh extension, inverse-map bilinear image rendering, forward/reverse/ping-pong timing, regression tests | Mobile mask drawing/editing, control-point correspondence UI, effect registry/command integration and timeline preview integration |
| Lockdown-style surface lock | Mask-constrained dense mesh from tracked correspondences; inverse mesh sampling/rendering; regression tests | Mobile tracking-point editor, mesh correction UI, surface paint/reprojection pipeline and timeline integration |
| Newton-style physics | Rapier 2D rigid-body solver; gravity, independent box/circle colliders, density, force/torque, linear/angular velocity, damping, friction, restitution, sensors, dynamic/kinematic/static bodies and fixed/revolute/prismatic/spring joints; touch controls for individual joint anchors/axis/rest length/limits; fractional-FPS transform-keyframe baking | Per-layer independent body settings, touch-editable polygon colliders and on-canvas joint anchors, saved simulation recipe/re-solve UX, device stress testing and APK verification |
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

## Effect browser cover replacement acceptance

Replace only the visual cover shown for each effect in the Ae and Ae×am effect browsers. Use the dog photo supplied in the conversation as the common reference image where the effect can be demonstrated on an image. Apply the actual effect to that image to produce the cover; do not substitute a generic FX glyph, category-colored vector art, or an unrelated placeholder.

A cover may be a still image or a short looping animation, whichever best represents that effect. For example, static color grading or blur covers may be still images, while particles, light movement, distortion or other naturally animated effects may use motion. The choice of still versus animated cover is visual presentation only.

Do not add click-to-compare, original/processed switching, a detail interaction, or any new cover controls. Do not change how effects are selected, applied, adjusted, keyed, saved, previewed, or exported. This task changes only the cover asset/rendered cover displayed in the browser; the real effect implementation and its existing behavior remain untouched.

Use the actual effect implementation to create its cover, not a hand-drawn imitation of the effect. Keep each cover associated with the correct effect ID and refresh it when the cover source or effect implementation changes.

For an animated cover, use an ordinary short video asset (prefer MP4/H.264 with broadly supported Android decoding), not a GIF, Lottie animation, shader animation, or live effect rendering while the browser scrolls. Keep clips short and modest in resolution/frame rate/bitrate, muted, and looped. Show the video's poster frame immediately while the clip is loading.

Playback must be performance-safe on the target Android phones: create decoders lazily only for visible cards; strictly limit simultaneous video decoders (prefer one active preview at a time); pause when a card leaves the visible area, the browser closes, the app goes to the background, or another screen opens; release decoder/surface/buffer resources promptly; avoid decoding or uploading full-resolution frames; and provide a static poster fallback if decoding fails or the device is under memory/performance pressure. Scrolling the effects browser must remain responsive and must never wait for video decoding. These videos are passive cover media only and must not affect effect application, the timeline, project data, or export.


## Source-pack cover exclusion rule (2026-12-11)

Never import or reuse an upstream/source-pack effect cover, thumbnail, poster, sample preview or promotional image. The visible cover must be freshly generated by applying the actual Ae-rendered effect to the established common reference photo. Do not generate a fake cover from the effect name, metadata, a generic icon or a hand-drawn imitation.

An effect without a legally reusable source and an actual shared-renderer implementation is treated as absent from the user-facing effect browser: do not show its name as an available effect, do not show a placeholder cover, and do not count it as integrated. Source-only inventories remain audit records outside the usable effect browser.

Each generated cover remains keyed by its stable effect ID. Static/animated cover choice follows the existing performance-safe cover rules above; cover rendering is an asset-generation step, never live shader execution during browser scrolling.

## Desktop plug-in count and provenance boundary (2026-12-11)

The Home plug-in manager is a **desktop plug-in compatibility-module manager**, not the mobile effect browser. Its single displayed number is the live count of loaded entries explicitly tagged as built-in desktop-suite compatibility modules. Ordinary mobile effects, generic user-imported WASM filters, material packs, AI models, and source-only desktop binaries are excluded.

The current built-in compatibility modules cover three desktop plug-in families:

- Sapphire-compatible modules: 11 registered modules.
- RE:Vision RSMB-compatible motion blur: 1 registered module.
- Magic Bullet Looks-compatible grading: 1 registered module.

That is **13 built-in desktop plug-in compatibility modules**, not 13 original vendor binaries and not a claim that the complete Sapphire, RSMB or Looks products have been ported. The implementation is independently hosted by Ae and is labelled as compatible; original commercial plug-in files, presets, resources, and licensing are not bundled. The manager displays only the one total and its corresponding module list.

A desktop package is counted only after source/license review, the correct host ABI adapter, parameter and animation round-trip, preview and final render, cancellation, stability, and Android ARM64 validation. Recognition, extraction, architecture detection, static strings, inventory records, or merely loading a WASM module do not satisfy the acceptance gate.


## Frei0r source-level desktop plug-in port (2026-12-11)

The first frei0r source batch is now connected to the Ae build pipeline. The selected upstream commit is `dyne/frei0r@918cfe5e4f31fa142e3588682aa9b52857a1fcb1` (repository license metadata GPL-2.0). The project vendors the original headers, COPYING text, and selected filter C files under `vendor/frei0r`, preserving upstream copyright notices where present.

The six selected filters are brightness, invert0r, posterize, threshold0r, saturat0r and contrast0r. They are single-input/single-output point filters and are compiled from the original C implementations plus an Ae-written frei0r-to-EffectCraft ABI bridge into six independent no-import WASM modules.

The bridge currently supports frei0r FILTER modules using RGBA8888/BGRA8888 and scalar/boolean/colour/position parameters. The selected batch uses scalar parameters only. It deliberately rejects source/generator and mixer plug-in types, PACKED32, strings and unknown ABI extensions. The tile path supports the frei0r 8-pixel alignment and 2048-pixel per-axis plug-in instance limit while rendering larger frame dimensions in disjoint tiles; this initial batch intentionally excludes spatial-neighbourhood filters that would require halo-aware tiling.

The Android startup bundle now includes six additional modules. Their effect IDs use the `org.effectcraft.frei0r.*` namespace, and the Home plug-in manager marks them as desktop plug-in compatibility modules only when loaded from the bundled `ec_frei0r_*.wasm` files. They are not counted as phone-only visual effects. This adds six modules to the previous 13 compatibility modules once the build's load/render checks pass.

Acceptance is gated by compiling all six modules, verifying required API-v1 exports and zero host imports, loading each through the actual Wasmi runtime, rendering a test frame, checking finite SDR output and confirming that the frame changes. A successful CI run is still not a substitute for testing the packaged APK on OPPO A55 and vivo S16e.
