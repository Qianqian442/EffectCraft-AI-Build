# NV layout — Nova Editor behavioral reference and ClearCut integration

## Naming

The fourth editor workspace is named **NV layout**. It is not labelled “Nova Editor” and must not claim to be the original NovaVision application. “NV” is the workspace name; ClearCut is the genuine Android editor source used as its embeddable implementation base; Nova Editor is the behavioral/product reference for the design and interaction work.

## Source roles

### Buildable Android implementation base

- Upstream: https://github.com/SysAdminDoc/ClearCut
- Pinned source revision: `b9e6430daba1fb781dc7bb9a1c532a78b63228dd`
- License: MIT, with third-party notices and corresponding-source duties for included components recorded by upstream.
- Role: supply a genuine Android project/editor surface, multi-track timeline, editor model, Media3/GPU render path, effect implementation, and real export service. Preserve its own modules and implementation rather than drawing a mock NV page inside Ae.

### Nova Editor behavioral reference

- Research repository: https://github.com/AkshayCoder48/nova-editor-decompiled
- The repository README identifies its input as a decompiled Nova Editor APK, versionName `0.801.0`, versionCode `820`, minSdk 26 and targetSdk 37. This is **not** evidence of Nova Editor v0.1118.0 source.
- It contains no Gradle build project and declares no source redistribution license. The README reports 9,918 Java files, with 8,348 under obfuscated `defpackage/`, 115 JADX stub-body files and decompilation errors in 364 of 7,511 processed classes.
- Role: research and behavioral analysis only. Do not copy its Java/Kotlin source, native libraries, models, APK resources, effect shaders, bundled assets or proprietary implementation into Ae. Do not package it or represent it as an open-source Android module. Recreate required behavior independently in the ClearCut-based NV implementation, using Ae-owned code and properly licensed dependencies. Seek permission/licensing from the relevant rights holder before any direct reuse or redistribution.

## Nova-derived behavior areas to study and independently reproduce

These are feature/interaction requirements inferred from the decompiled reference's package and model inventory. They are not a claim that every feature has been fully verified in the original app UI or is already implemented in NV.

### Workspace and project flow

- Keep an editor home/project entry flow separate from Ae's original home and the other editor layouts.
- Keep the NV workspace's editing panels, project model, preview, timeline, selection state and export flow internally consistent.
- Store and reopen NV projects without flattening clips, layers, keyframes, masks, effect parameters, puppet data or media references.
- Provide import/export and missing-media relink flows without replacing the original Ae project format.

### Timeline and animation

- Multi-layer timeline with a ruler, playhead, per-layer clips, track hierarchy, selection, snapping, zoom and pan.
- Clip operations: move, trim, split, reorder, duplicate, group, slip/slide where supported, and undo/redo as transactional edits.
- Timeline keyframe markers and property-specific animation lanes.
- A graph editor with separate value and velocity/speed views where the model supports them.
- Bezier keyframe interpolation, visible and editable tangent handles, ease presets, hold/step, linear, overshoot-capable motion curves and reliable keyframe serialization.
- Time remapping, speed ramps, freeze-frame and reverse operations must be engine-backed; a button alone does not count.

### Effect system and parameter editor

- Preserve a manifest-driven effect model rather than a list of inert names.
- Parameter control types to account for include numeric sliders, toggles, selectors/cycles, colors, curves, points, textures/LUTs, flare-style controls, mesh/XYZ controls and grouped parameters.
- Effects may contain ordered render passes with blend/composite behavior, preview states and presets.
- Each parameter needs its own real name, value range, default, neutral value, serialization key and render binding.
- A common Ae effect catalogue must be adapted into the actual NV/ClearCut effect model and render pipeline. Only count an effect as available after add → adjust → live preview → save/reopen → export validation all pass in NV.

### Puppet, masks, tracking and 3D

- Research the Nova model surface for puppet pins, pin types, silhouette/mesh representation, deformation motor/solver and physics controls. Implement a genuine touch-editable pin workflow in NV; do not make a decorative overlay.
- Mask editing should preserve points, handles, feather/expansion/opacity and animated state through preview, project persistence and export.
- Motion tracking data must bind to actual transforms/effects, not only show tracking points.
- The reference contains 3D-related model structures for meshes, models, cameras, lights, materials, environments and shader elements. Treat these as design requirements for investigation, not proof that the decompiled renderer can be transplanted or that ClearCut already supplies 3D. A 3D feature is not complete until a mobile renderer, interactive controls, project persistence and export path exist.

## NV-specific integration rules

1. Embed ClearCut's genuine Android editor implementation into the same Ae APK; do not ship another separately installed layout APK.
2. Keep the NV layout visually and behaviorally independent from Ae, AM and CapCraft. The layout selector enters the real NV editor module, not an Ae-drawn imitation.
3. Reconcile ClearCut's Application/Hilt root with Ae's single process Application, remove its second launcher entry, and keep internal activity/service/provider names collision-free.
4. Retain the complete rendering, Media3, FFmpeg and other required dependencies plus upstream notices and source obligations.
5. The Nova decompilation is a research input only. Write fresh Ae/NV implementation code for the target behavior; retain a source/provenance note for any behavior reconstructed from the research reference.
6. Do not copy decompiled algorithms or code verbatim. Keep a clean separation between feature observations and the independent implementation.
7. Test arm64-v8a on Android 13 devices, then verify project round-tripping, timeline gestures, keyframe/curve editing, effects and exports. A successful Gradle build alone is not device acceptance.

## Completion gates

NV is complete only when its embedded editor opens and works as an independent workspace in the Ae APK; its project model round-trips; timeline, graph/keyframe, effects, puppet, masks and 3D features that are advertised have real engine behavior; and exports are verified. No claim is made here that this integration or the 10,000-working-effect target has been completed.
