# Ae plugin implementation and acceptance status

Updated: 2026-12-10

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

The independent plugin-engine workflow integrates the Newton, GeoTracker, LoopFlow, Lockdown and Trapcode source overlays into the pinned EffectCraft source tree before running crate tests. On 2026-12-10, the Newton, GeoTracker, LoopFlow, Lockdown and Particular engine regression jobs passed; the advanced mobile WASM effect render suite, Sapphire/Looks/RSMB compatibility source checks, Adobe plugin intake/parser checks, and desktop adapter checks also passed. These are source/test results, not full original-plugin compatibility or Android device acceptance. The packaging workflow now fails closed until the real AbsentMotion Compose application and C++/Skia renderer are integrated; it no longer accepts the old Ae/egui AM imitation as an AM implementation.

Useful test commands run by CI:

- `cargo test -p effectcraft-engine physics2d::tests --lib`
- `cargo test -p effectcraft-track object_pose::tests --lib`
- `cargo test -p effectcraft-track loopflow::tests --lib`
- `cargo test -p effectcraft-track surface_lock::tests --lib`
- `cargo test -p effectcraft-effects particular_ --lib`
- `cargo test -p effectcraft-export android_ --lib`
- `cargo test -p effectcraft-export --test it movie_bytes::h264_movie_bytes_are_pinned`
- `cargo test -p effectcraft-ui-egui effectcraft_export_ --lib`
- `python3 .github/scripts/integrate_cpp_parameter_ui.py` (patch-test verifies scalar slider +/- controls, typed input, horizontal scrub, slider interaction, shared C++ state and generated Rust syntax)

Passing these tests is necessary but does not replace Android installation, touch workflow, gallery export, and long-duration device verification.

## Effect browser cover replacement acceptance

Replace only the visual cover shown for each effect in the Ae and Ae×am effect browsers. Use the dog photo supplied in the conversation as the common reference image where the effect can be demonstrated on an image. Apply the actual effect to that image to produce the cover; do not substitute a generic FX glyph, category-colored vector art, or an unrelated placeholder.

A cover may be a still image or a short looping animation, whichever best represents that effect. For example, static color grading or blur covers may be still images, while particles, light movement, distortion or other naturally animated effects may use motion. The choice of still versus animated cover is visual presentation only.

Do not add click-to-compare, original/processed switching, a detail interaction, or any new cover controls. Do not change how effects are selected, applied, adjusted, keyed, saved, previewed, or exported. This task changes only the cover asset/rendered cover displayed in the browser; the real effect implementation and its existing behavior remain untouched.

Use the actual effect implementation to create its cover, not a hand-drawn imitation of the effect. Keep each cover associated with the correct effect ID and refresh it when the cover source or effect implementation changes.

For an animated cover, use an ordinary short video asset (prefer MP4/H.264 with broadly supported Android decoding), not a GIF, Lottie animation, shader animation, or live effect rendering while the browser scrolls. Keep clips short and modest in resolution/frame rate/bitrate, muted, and looped. Show the video's poster frame immediately while the clip is loading.

Playback must be performance-safe on the target Android phones: create decoders lazily only for visible cards; strictly limit simultaneous video decoders (prefer one active preview at a time); pause when a card leaves the visible area, the browser closes, the app goes to the background, or another screen opens; release decoder/surface/buffer resources promptly; avoid decoding or uploading full-resolution frames; and provide a static poster fallback if decoding fails or the device is under memory/performance pressure. Scrolling the effects browser must remain responsive and must never wait for video decoding. These videos are passive cover media only and must not affect effect application, the timeline, project data, or export.

## Additional native-control validation — 2026-12-10

The shared C++ parameter controller is now wired to Android scalar effect values for horizontal drag, typed entry and slider updates. Scalar slider-backed values also receive minus and plus tap controls; both call the same C++ AdjustmentKind::Step state, commit one parameter gesture, and dispatch the resulting value through the existing project prop.set command. Accessibility IDs/labels are unique per effect property.

The CI patch-test passed for Python integration, generated Rust syntax, and the Android C++ parameter bridge integration. Separate native-core CI passed C++20 unit tests, ASan/UBSan tests, Rust bridge tests, and Android NDK static compilation for arm64-v8a and x86_64. This is not yet a full Android UI APK compile or device touch test. Plus/minus controls are currently added to scalar ParamUi::Slider values; vector, color, angle, enum, file and text parameters retain their semantic controls and do not receive generic steppers.
