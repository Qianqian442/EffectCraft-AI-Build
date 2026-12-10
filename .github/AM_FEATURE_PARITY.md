# Alight Motion compatibility and feature-parity register

This register is the acceptance checklist for the separate **AM 竖屏** editing mode.
It is deliberately stricter than a visual resemblance check: a feature is complete only
when its editing controls, saved project data, renderer/export path, and regression tests
all work in the AM workspace without removing the original Ae workspace.

## UI separation requirement (hard gate)

Switching to **AM 竖屏** must route directly to a separate mobile editing application surface,
not resize, rotate, recolour, relabel, or rearrange the Ae screen.

The AM workspace must own its own:
- editing top bar, project actions, preview controls, playback/transport bar and bottom tool navigation;
- multi-track layer timeline, layer operations, keyframe controls and AM-style clip-edge gestures;
- Add Layer browser, effect browser, effect parameter editor, transform/property editor and project/media browser;
- AM-specific drawers, sheets, dialogs, touch gestures and contextual menus.

The AM surface must **not** use Ae's `DockArea`, Ae toolbar, or Ae Timeline as its
primary editing layout. The restored AM page owns the top bar, preview placement, transport,
clip timeline and bottom tool navigation. To avoid removing existing capabilities, Effects & Presets, Effect Controls,
Properties and Project can be exposed as contextual drawers. The current native Ae Timeline
drawer is only a temporary access path; it does **not** satisfy the AM-style keyframe/curve
requirement and must not be treated as the completed AM keyframe editor. AM needs its own
touch-first keyframe/property tracks, keyframe operations, easing presets and curve editor.

Permitted shared internals include the project/session model, command engine, compositor and
rendering backend, media/audio decoding, effect implementations, undo history, encoders and
serialization. AM uses its own preview placement and touch-oriented clip timeline while calling
the shared composition renderer. The native Pen and Puppet tools remain selectable from its
Add Layer drawer.

The old bespoke AM Home/editor/effect-browser surface is bypassed by the active
`EFFECTCRAFT_ABSENTMOTION_FULL_WORKSPACE_V1` route. The replacement is an Ae/Rust-egui
port of AbsentMotion's mobile interaction patterns; the upstream Kotlin/Compose/Skia application
is not linked as a separate Gradle module. Ae keeps its own project/session model, command engine,
renderer and effect registry. Do not call this an upstream native AbsentMotion application or
claim exact Alight Motion parity.

The upstream source selected for the port is
[Comett1225/AbsentMotion](https://github.com/Comett1225/AbsentMotion), pinned at
`5aee7e24310a9448f308659513c266f9a87d6fd1`. The pinned `LICENSE` file is Apache-2.0.
The repository's latest published release checked during this integration is
[v5.5.4 (2026-12-07)](https://github.com/Comett1225/AbsentMotion/releases/tag/v5.5.4).
Do not use the older v5.1.1 GPL-3.0 tag as the licence reference for this pinned source.
The standalone AbsentMotion Android project has its own Compose/NDK build, manifest and app
identity; wholesale Gradle-module substitution is not equivalent to transplanting its UI into Ae.

The current working branch adds always-visible add/remove-keyframe actions, selects keyframes
through Ae's `keys.select` command, and connects draggable Bezier handles to the real
`keys.setEase` engine command. These are source changes awaiting Android build and device
verification. They do not yet implement all AbsentMotion easing families or import its full
213-effect catalogue and thumbnail assets.

## Package size policy

There is no arbitrary product-imposed APK size target or 1 GB cap. A 2 GB distribution target is
acceptable when needed for local models, effect resources, media codecs or other complete
functionality. Do not remove features, models, effects or assets just to meet an artificial size
budget. Build and delivery must still account for actual Android packaging, filesystem, signing,
download and artifact-host limits; report those constraints if they become relevant rather than
silently reducing the application.

## Legal and source boundary

The official Alight Motion application source is not publicly available as an open-source
editor repository. Do not copy, decompile, or extract proprietary application code. Use only
source code the project owner is authorized to provide, or third-party components whose
licenses permit modification and redistribution. Open Motion is an MIT-licensed prototype;
the AM project parser/player libraries are MIT/Apache-2.0 components. Neither is a complete
replacement for the Alight Motion application.

A full independent open-source editor has now been selected as the AM-layout base:
[AbsentMotion](https://github.com/Comett1225/AbsentMotion), release v5.1.1, pinned commit
`f350576485c42ff7aefa5c2f205b9f1b8ad873f7`. It is a GPL-3.0 Android editor and supports
Alight Motion project import, but it is an alternative editor, **not** the official Alight
Motion source and not proof of exact AM feature parity. The integration must use its own
Compose editing surface and native renderer as a separate module; it must not be reduced to
a portrait version of the Ae screen. Preserve its GPL-3.0 notices and provide corresponding
source when distributing modified binaries.

## Acceptance checklist

| AM capability | Acceptance requirement | Current status |
|---|---|---|
| Mobile editing surface | Old bespoke AM surface bypassed by a separate AbsentMotion-derived Rust/egui port; not the upstream Compose app | Build pending; device check pending |
| Multi-layer media | Graphics, image, video and audio layers; reorder, select, hide, lock, solo and mute | Partial |
| Unified Move & Transform workspace | Current port provides scrollable transform/effect property panels with horizontal drag rulers; it is not yet a full port of the upstream one-sheet MoveTransformPanel | Partial; X/Y tilt and scale need device acceptance |
| Vector editing | Shapes, custom vector/freehand paths, Bézier handles, fills, strokes and multi-border | Not complete |
| Effect catalogue | Effect browser enumerates the complete Ae effect registry; AbsentMotion's full effect catalogue, thumbnails and parameter parity are not yet imported | Partial; no 213-effect parity claim |
| Keyframes | Current port has persistent add/remove controls, selects keyframes via keys.select and retains inactive-key alpha; drag/move/duplicate and complete AM track parity still need tests | Source updated; build/device verification pending |
| Easing and curves | Curve graph has new draggable incoming/outgoing Bezier handles routed through keys.setEase; AbsentMotion bounce/elastic/cyclic/random/step families and complete import/export parity remain outstanding | Source updated; build/device verification pending |
| Parent/child and rigging | Parenting, nested groups, joint links and transform inheritance | Not complete |
| Camera | Camera pan/zoom, focus blur, fog, animated camera parameters | Not complete |
| Groups and masks | Nested group editing, clipping, mask paths/modes and animated masks | Not complete |
| Colour and compositing | Colour adjustments, blending, opacity, solid/gradient/media fills | Partial |
| Motion blur | Velocity-based motion blur with AM-compatible controls | Not complete |
| Text and fonts | Text styling, alignment, spacing, fonts and imported font resources | Partial |
| Bookmarks and reusable elements | Bookmark editing, saved/reusable elements, copy/paste of whole layers and styles | Not complete |
| Playback | Scrubbing, frame stepping, playback range, audio/video sync and preview fidelity | Partial |
| Export | MP4 H.264/HEVC, GIF, PNG sequence and still image export from AM mode | Partial |
| Project package | Read/write AM project packages with media, fonts, nested scenes and metadata preserved | Partial |
| Ae coexistence | Switching back restores the original Ae layout and all Ae tools; project data remains shared and intact | In progress |
| Regression coverage | Representative AM sample projects, effect-by-effect render comparisons and import/export round-trip tests | Not complete |

## Current Move & Transform integration boundary

The AM layer-action sheet opens one full-height, bottom-up **移动与变换** workspace. It is not split into Transform / Effects / Keyframes tabs. The left rail provides add/remove keyframe, curve access and one-frame key positioning; the centre work area changes with the selected control and uses a finger-drag touch pad plus numeric sliders; the right rail switches Position, Rotation, Scale, X/Y Tilt, 3D and horizontal/vertical flip modes. A persistent **＋ 效果** action sits at the bottom-right. It opens the AM effect browser; after applying an effect, the selected layer returns to its scrollable effect-parameter controls. Effect parameters use the AM-only touch-scroll context and must not intercept slider drags.

The touch pad writes through shared engine property commands at the current playhead, so animated properties receive edits at that time. The left keyframe actions use native per-property / transform keyframe commands. The curve work area resolves the adjacent keyframe segment around the playhead and exposes interpolation presets and incoming/outgoing influence controls. This first implementation remains subject to source validation and handset interaction checks; do not mark all AM keyframe/curve acceptance criteria complete until marker dragging, full Bézier handle behavior, and effect-parameter animation are verified.

## Known importer limitations that must be removed before claiming parity

The existing XML importer is a lossy first pass. It currently warns that AM effects and keyframe curves
are not converted, flattens group containers, simplifies some vector shapes and text styling, and
skips unsupported layer types. Adding the `.amproj` file-picker route only makes the archive
selectable; it does **not** by itself make those contents lossless or fully editable.

## Completion gate

Do not mark AM mode complete until every row above is implemented or has a documented, user-approved
equivalent; every AM effect ID is mapped to a verified implementation; unsupported input is reported
before import rather than silently discarded; representative projects pass import, edit, save,
reopen and render comparisons; and Ae mode regressions remain green.

Reference feature list: https://play.google.com/store/apps/details?id=com.alightcreative.motion
