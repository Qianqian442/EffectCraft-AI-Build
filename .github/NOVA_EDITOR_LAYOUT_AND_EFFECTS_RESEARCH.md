# Nova Editor layout family and multi-source effects research

## Product identity and layout behavior

The main application remains **Ae**. Nova Editor is a separate reference product, not the name of the Ae APK.

The NovaVision app is identifiable as Android package com.novavision.editor. Its Google Play listing (updated 8 December 2026) explicitly advertises three switchable editor layouts:

1. Classic layout.
2. Phone layout with the timeline in the middle.
3. Motion-graphics layout with control panels.

The same listing describes 1,400+ effects, 3,170 presets, parameter keyframes/curves, masks, blending modes, animated text, speed curves, and import of effects/projects from other editors. The NovaVision Hub version page also records an evolving effects list and compatibility work, but it is a product/download page, not a source-code repository.

No verifiable public source repository for com.novavision.editor, nor a source-bearing community fork of that application, was found in the repository searches performed for this work. Do not treat unrelated repositories named “Nova Editor” (text/code editors) as the video editor. Do not decompile or copy proprietary APK code or redistribute paid NovaVision assets. Recreate the visible layout behavior clean-room and implement effect algorithms from code whose licenses permit reuse.

References:
- https://play.google.com/store/apps/details?id=com.novavision.editor
- https://www.novavisionhub.com/novaeditor
- https://novavisionflow.com/ios

## Implementation direction

Ae has exactly four switchable editing workspaces: **Ae 原版布局**, **AM 竖屏布局**, **CapCraft 布局**, and **Nova 编辑布局**. All four are views of the same Ae editing session and project, not separate apps. The layout selector is placed at the former Ae/AM switch button position in the AM editor top bar; its button geometry is unchanged and the visible labels are Chinese.

The CapCraft workspace uses a mobile multi-track editing arrangement informed by the open-source CapCraft Android project. The Nova workspace is a single Nova-inspired editor arrangement. Nova Editor's own three-layout switching is only a reference for the switch interaction and short transition; Ae does not get three additional Nova sub-layouts.

All four layouts use Ae's shared Effects & Presets registry, Effect Controls, project/media model, preview/export pipeline and native animated-property timeline. The native timeline remains the source of truth for keyframes, value graph and speed graph. Each layout can present its own editing surface and touch interaction, but changing layouts must not duplicate or discard project, clip, effect, keyframe or media data. The 240 ms transition is visual only and must not intercept touch input.

NE is the abbreviation for Nova Editor, not a separate effect source. The Nova Editor effect catalogue must be counted once; community forks and modified builds may be tracked as provenance aliases.

## Source and effect catalogue

| Source | Public/open-source status checked | Candidate reuse and limits |
|---|---|---|
| CapCraft Forge (community-modified CapCraft) | https://github.com/android-forge/capcraft-forge; latest inspected release v0.0.9 (2026-11-28); self-described community modification based on CapCraft 0.0.4-beta at upstream commit 31b4109 (2026-11-04), built on Concat; AGPL-3.0-or-later | Best mobile CapCraft workspace/effects reference found so far. The changelog records Android playback/export fixes, graph/keyframe fixes, compound/group clips, per-item Reel FX, film looks, 22 additional looks/transitions and 51 Reel FX effects. Treat it as a beta source candidate, not an already-tested Ae integration. Check source and assets separately and preserve AGPL notices. |
| Original CapCraft Android | Source at https://github.com/bearcraft-studios/capcraft-android; Rust engine plus Kotlin/Jetpack Compose UI; AGPL-3.0-or-later | Clean upstream baseline and canonical Android app structure. Its README lists multi-track editing, curves/keyframes, filters, HSL/color wheels, masks, chroma key, captions, transitions and 4K export. It is beta and not every proposed library is implemented. |
| Concat engine | Source at https://github.com/jub0t/Concat; AGPL-3.0-or-later | Rust effect packages and WGSL manifests are a candidate for effect-system integration. Requires an explicit adapter between Concat project/effect parameters and Ae's property/render graph; it is not a drop-in Ae plugin. |
| dwicao CapCraft fork | https://github.com/dwicao/capcraft-android; fork of the original CapCraft; AGPL-3.0-or-later; inspected latest custom commits 2026-11-22 | Useful targeted timeline/performance patches: gapless timeline rows, edge-zone drops that grow rows, cached timeline thumbnails/in-app updater, concurrent MediaCodec readers, fewer redraws and thread scaling. Older than CapCraft Forge; cherry-pick only after comparing its diffs with the selected base. |
| AbsentMotion (AM-compatible alternative) | https://github.com/Comett1225/AbsentMotion; latest inspected release v5.5.4 (2026-12-07); Apache-2.0 from v5.5 onward. The older pinned revision f350576485c42ff7aefa5c2f205b9f1b8ad873f7 is GPL-3.0. | Strong current Android source for curves, keyframes, 3D and effect algorithms: current README lists 213 effects and cubic-Bezier/bounce/elastic/cyclic/random/stepped easing, as well as .amproj import/export. Pin the Apache-licensed v5.5+ tree; do not assume the newer licence applies retroactively to the older GPL commit. Its Alight compatibility map still distinguishes exact/close/similar/unverified/unconverted effects. |
| Node Video (NV) | Product/documentation material is public; no verified official source repository found | Use public effect descriptions and user-provided/authorized sample projects to create a clean-room effect inventory. Preserve its node/curve/parameter behavior conceptually; do not extract proprietary code or paid assets. |
| Nova Editor / NovaVision | Product listing and product changelog are public; no verifiable app source or source-bearing mod fork located | Build one Nova-inspired Ae layout; use the product's public layout switching only as interaction reference. Treat the advertised effect/preset totals as inventory targets, not proof that source algorithms or asset bundles are legally reusable. |
| GPUPixel | https://github.com/pixpark/gpupixel, Apache-2.0 | Candidate C++ / OpenGL ES mobile effects backend. Integrate selectively after Android ABI, color format, threading and GPU lifecycle tests. |
| OpenFX-Misc / OpenFX-Arena | https://github.com/NatronGitHub/openfx-misc and https://github.com/NatronGitHub/openfx-arena, GPL-2.0 | Useful algorithm references and effect candidates. Each plugin must be audited for dependencies and ported to the Android render contract; desktop binaries are not Android plugins. |
| frei0r | https://github.com/dyne/frei0r, GPL-2.0 | Useful effect algorithm collection; requires a native host adapter and license-compatible distribution. |
| libplacebo | https://github.com/haasn/libplacebo, LGPL-2.1-or-later | Candidate GPU/shader/color processing library, not a turnkey timeline editor. |

## Effect migration acceptance gate

“Added” means an effect has a stable unique ID, unique Chinese display name, typed parameters with documented range/unit/default, preview rendering, deterministic final export rendering, keyframe animation through the shared project property model, cancellation/memory safeguards, and a regression sample. A browser tile or preset name alone does not count.

The effect inventory must deduplicate identical algorithms across sources while retaining source aliases and attribution. Similar-looking effects remain separate when their controls or output behavior differ. For each source, track: available source/license, source revision, parameter schema, preview/export implementation, curve/keyframe behavior, performance tier, test frame, and known fidelity gap.

Do not claim all effects from any source are integrated until the inventory is exhaustively mapped and each row passes render and export tests. Do not bundle paid/proprietary presets, templates, LUTs, sounds, fonts, or model weights without redistribution permission.

## Outstanding research

- Keep one deduplicated Nova Editor/NE inventory while preserving source-version and community-fork aliases.
- Audit all CapCraft/Concat crates and transitive crate licenses before vendoring.
- Pin a reviewed GPUPixel revision and enumerate its Android filters.
- Build a complete per-effect matrix for the NV and NovaVision catalogues from current public materials.
- Map AM's remaining compatibility gaps rather than treating the AbsentMotion implementation as exact Alight Motion.


## Implementation branch status

The Nova workspace patch and verifier are integrated into the feature branch's Android build workflow after the existing persistent workspace selector is installed. A separate pull-request validation workflow applies the same patch sequence to the pinned upstream EffectCraft v0.21.1 source, then checks the workspace registrations, shared effects/timeline panels, graph-editor availability, and Rust formatting. This is source validation only; it is not an APK or a claim of device-tested interaction.


## Expanded, source-backed effect inventory (10 December 2026)

This is a research inventory, not an implementation-completion claim. The same effect can appear in more than one product; the migration register should deduplicate identical algorithms but retain each source alias and differences in parameterization.

### Node Video (NV)

Official NodeVideo documentation confirms the editing interaction contract: blue value-bar scrubbing plus precise numeric entry; clicking a property name opens its keyframe strip; the property's own menu opens a curve editor; timeline clip edges can be dragged to change duration; long-press-and-drag changes layer order. This gives a concrete reference for a second parameter-adjustment mode and curve/keyframe behavior.

The published 9.0.3 release history (21 October 2026) lists Optical Flow X for frame interpolation and motion blur. The 9.0.1–8.8 release notes identify the following more recent effects:
- Saber (New) glow; AI Depth Generator.
- Tritone, 2-Strip Process and Film color correction.
- Mercury, Glass, Plastic and Blobbylize asset-store effects.
- Procedural Fractal Noise update; Liquid Glass; 8Bit; Minimax blur; Blob Tracer.
- Fracture Pro, Page Turn, restored Shake, Spray Particles and 3D Glass material.
- Posterize Time, Speed Ramp with reverse playback, time remapping, 3D camera tracking with mask support, Smart Matting and optical-flow motion blur.

Older publicly documented property/effect names include Blend Mode, Layer Styles, Motion Blur, Luma Fade, Lens Flare, Perspective Transform, Fractal Noise, Time Remap, Exposure/Contrast/White Balance, Emboss, 4 Color Gradient, Shift Channels, Invert, Camera Lens Blur, Gaussian/Cross/Directional/Radial Blur, Glow, Motion Tile, Mosaic, Find Edges, Vignette, Displacement Map, Mirror, Lens Distortion, Polar Coordinates, Clipping Mask, Human Matting, Shape Mask, RGB Curve, HSL Curve, Color Wheel, Sketch, Old Movie, Manga, Cartoon, Chroma Key and Snow/Rain/Embers particles. Older third-party store descriptions should be used as historical discovery only; each entry must be checked against current official materials and samples.

Official research references:
- https://nodevideo.com/guide/quick-start
- https://nodevideo.com/guide/frame-interpolation
- https://nodevideo.com/guide/video-speed
- https://nodevideo.com/guide/faq.html
- https://apps.apple.com/us/app/node-video/id1467362169

### Nova Editor / NovaVision

The current NovaVision Hub v0.756.0 release record identifies concrete ports/updates:
- YY_Ramp+ advanced gradient with AE blend modes.
- BCC Magic Sharp, using per-channel bilateral sharpening.
- Radial Rays and Linear Streaks.
- Looks Lift-Gamma-Gain and Neg Bleach Bypass.
- S_Shake, with fixed Y shake/tilt behavior on adjustment layers.
- 28 Alight Motion blending modes, including Mask and Exclude.
- AM-style Pen tool path touchpad and point ruler, with 4-button control column.
- Group effect movement, 3D layer intersection option, and preview yielding to UI edits.

The product's public description separately advertises Glow, Glitch, Distortion, Blur, Color, Particles, Transitions, up to 8 masks per layer, letter/word/line text animation, tracking, puppet, 3D camera/parallax, background removal, upscale and colorize.

Public store/tutorial material also labels Nova Editor as “NOVA EDITOR (NE)”. NE is the abbreviation for Nova Editor, not a separate product or effect source. Preserve version/fork identity as provenance aliases, but count the shared effect catalogue only once.

Research references:
- https://www.novavisionhub.com/novaeditor
- https://play.google.com/store/apps/details?id=com.novavision.editor
- https://novavisionflow.com/ios
- Public community tutorial example: https://www.youtube.com/watch?v=8pkYFpjJWW8

### Community-modified CapCraft and Concat forks

#### CapCraft Forge — first choice for the CapCraft mobile workspace

Repository: https://github.com/android-forge/capcraft-forge  
Latest inspected release: \`v0.0.9\`, published 2026-11-28. The repository states it is an unofficial community-modified build of CapCraft for Android 0.0.4-beta, based at upstream commit \`31b4109\` (2026-11-04), and built on Concat. Its \`CHANGELOG.md\` and \`CREDITS.md\` provide source provenance rather than presenting it as an official upstream release.

Useful changes recorded in the source:
- Playback: proxy-backed 4K/10-bit playback, frames generated ahead, steadier playback clock, less copying, preview quality tiers, lower packaged app size.
- Editing: opacity/masks/volume follow keyframes; graph editor shapes mask keys; group clips and compound clips; editable per-clip effect rows; effect settings are typed by effect rather than a generic parameter box.
- Effects: 13 film stocks/grades, 22 additional looks/transitions in the 0.0.9 change record, and a 51-effect Reel FX set with parameter panels, on-screen positioning and subject/person masking.
- Additional phone-focused tools: color match, exposure, retouch, captions, reel templates, sound FX, local graphics catalogue and accessibility fixes with 48 dp touch targets.
- Export: 10-bit HEVC HDR and photo/live-photo export are listed as implemented; some advanced light, stock-media and voice-recording items are marked as awaiting phone testing.

Build notes: Android 10+, 64-bit ARM, Kotlin/Jetpack Compose frontend plus Rust engine, Android NDK/cargo-ndk toolchain. The README says the app is about 45 MB and downloads some models on first use. Its release page has APK assets. The release page's owner path redirects to the current \`android-forge\` repository; use the canonical repository/release URL rather than copying the old badge target.

Integration boundary: this is the best reference for the requested CapCraft mobile editing arrangement and effect workflow, but do not transplant its entire Kotlin Compose UI into Ae's egui shell. Rebuild the interaction in Ae's own UI. Rust Concat crates (especially \`concat-effects\`, \`concat-render\`, \`capcraft-reelfx\`, timeline/project code) must be audited and adapted to Ae's project/property/render contracts. A visible selector/tree is not evidence that these engines or all 51 Reel FX have been integrated.

License: AGPL-3.0-or-later. Preserve authorship, notices, source-availability obligations and the licence of every bundled third-party asset/module. Treat the repository as a beta and perform a source/security/build review before vendoring.

#### Other CapCraft forks

- \`dwicao/capcraft-android\` is an actual fork of the original Android repo. Its inspected custom commits (latest 2026-11-22) add gapless timeline rows, edge-zone drops that grow rows, thumbnail caching, an in-app updater, concurrent MediaCodec readers and thread/redraw tuning. This is a useful focused source for timeline and decoder improvements, but the branch is older and should be diffed against the Forge base before any cherry-pick.
- \`ProjectMIKA/PurrCut\` is a rebranded CapCraft fork, but its inspected tree is essentially the same size as upstream and no distinct implementation advantage was established. Do not select it over Forge without new evidence.
- \`ElAntiCristo616/NovnaEditor\` currently has an empty repository snapshot; it is not a usable source at this inspection.
- Most other \`capcraft-android\` name matches are near-identical forks of the same upstream snapshot; repository name alone is not evidence of a maintained variant.

#### Related Concat-derived projects

- \`coreselfmastery/FUNCUT\` is a Concat fork with a reported 327 effect/filter/transition/audio packages, 33+ motion presets and a native CPU 3D layer. It explicitly targets Linux x86_64/aarch64, not Android. Use it as a catalogue/algorithm discovery source only; every effect needs an Android backend and performance test.
- \`tulcoturo/clovercut\` is a desktop-only Concat fork with typed timeline lanes, workspace presets, CapCut Desktop draft import and a 123-transition GL library. The repository says mobile releases are out of scope. Use its lane organization and content-browser ideas as references, not as the Android CapCraft base.
- \`underoot-iota/iotaCut\` is an older Concat fork (README identifies a 0.2.3-era base); no stronger current Android/mobile advantage was established.

### CapCraft / CapCut reimplementation

The CapCraft Android repository's current README explicitly records the following as working in its beta build:
- Multi-track clip editing, trim/move/split/delete/duplicate/replace, multi-select, undo/redo and pinch zoom.
- Speed/curves, freeze frame, reverse, audio volume/fades, crop, masks and chroma key.
- Overlays/layers, blend modes, opacity, transforms and animations.
- Filters, HSL adjustments, curves, color wheels, video effects, body effects and transitions.
- Text templates, fonts, styles, word art, bubbles, animations and text-to-speech.
- Stickers, shapes, drawing, captions/subtitles, sound effects, voice-over, voice effects, noise reduction, voice isolation and on-device background removal.
- 480p–4K export at 24–60 fps, GIF and photo output.

The README marks a downloadable music library and downloadable effect/template library as not started; it also states that cloud storage/accounts are not planned. Do not treat these as existing CapCraft capabilities or imply the app contains a licensed online asset collection.

Research references:
- https://github.com/android-forge/capcraft-forge
- https://github.com/bearcraft-studios/capcraft-android
- https://github.com/dwicao/capcraft-android

### AM-compatible effect conversion

AbsentMotion's compatibility map remains a partial-compatibility register, not a complete official AM codebase. The previously pinned commit f350576 is GPL-3.0; the project README states that v5.5 and later switched to Apache-2.0. Pin and audit the selected revision explicitly. Exact/near/similar/unverified/unconverted statuses must remain separate, and import warnings for unconverted effects must not silently disappear.

Research reference:
- https://github.com/Comett1225/AbsentMotion/blob/f350576485c42ff7aefa5c2f205b9f1b8ad873f7/docs/ALIGHT_COMPATIBILITY.md

## Effect registry fields to implement

Every effect entry in the shared Ae registry must carry:
- Stable unique effect ID and canonical algorithm name.
- Source aliases (NV / Nova Editor (NE) / NovaVision / CapCraft / AM), source version or fork commit, and license/provenance.
- Chinese name, category, short user-facing explanation and thumbnail/preview asset provenance.
- Typed parameter schema: unique label, type, default, min/max, units, enum choices, dependencies and mobile adjustment control.
- Preview renderer and final export renderer, with deterministic color-space/alpha behavior.
- Keyframe eligibility and curve/interpolation metadata per parameter.
- GPU/CPU fallback, memory estimate, cancellation behavior and tested device tier.
- Reference project/frame plus pixel or perceptual comparison, and known deviations.

No effect counts as migrated because a category tile exists or a preset name was copied. It counts only after parameters can be edited, keyed, previewed, saved, reopened and rendered/exported correctly.


## User clarification recorded (10 December 2026)

- **NE is the abbreviation for Nova Editor**, not a separate product/source. Do not duplicate its effect inventory under a second NE row.
- The Nova Editor product's own layout switching is only an interaction reference. Ae has one Nova 编辑布局, alongside the separate CapCraft 布局, AM 竖屏布局 and Ae 原版布局.
- All new visible workspace names and controls must be Chinese: **Ae 原版布局**, **AM 竖屏布局**, **CapCraft 布局**, **Nova 编辑布局**.
- The layout selector belongs at the existing AM header switcher's former position (left side of the AM editor top bar, immediately after Back). Do not add a new toolbar row or move other controls.
- The Nova layout remains a view of the same Ae session and uses the common effects registry, project model, native timeline, keyframes and value/speed graph. Do not copy the Nova proprietary UI/source or claim that its public three-layout behavior is being transplanted wholesale.
- CapCraft is one of the four required workspaces. Its workspace tree and selector entry are wired; full CapCraft Kotlin/Compose and Rust/Concat runtime/source integration remains a separate completion and validation task, not something to claim complete from the layout tree alone.

## User-supplied Portal Editor effect archive review (2026-12-11)

A user-supplied archive labelled Portal Editor 0.1125.0 was inspected as a candidate source. Its own README describes the contents as extracted from an APK. The archive contained 2,649 parseable XML effect definitions, 2,602 extracted GLSL files, 145 files in the standalone Shader directory, 174 Java files, 65,001 parameter controls and 1,931 pass nodes. The audit found four duplicate effect-ID groups, 47 definitions without an embedded shader, 103 effects with script blocks, and 118 extracted shaders whose main function simply copies the input texture to the output. Ninety-five parameter controls lack a visible label and 89 XML definitions lack a category.

The archive did not include a LICENSE, NOTICE or COPYING file, and no upstream repository URL or immutable source commit was supplied. Therefore it is not verified as open source or redistributable. The extracted Java, GLSL, textures, templates and presets are not copied into this repository or APK. Node Video-derived entries and assets require their own provenance/licence review.

The audit utility at .github/scripts/audit_ne_effect_archive.py reads a supplied ZIP without extracting or executing its contents. Synthetic ZIP tests cover XML parsing, pass-through detection, script-only entries and ZIP path traversal. CI validates the tool, not the user archive itself.

The existing Ae effect renderer uses its native EffectSpec/property path and a wgpu/WGSL GPU compositor. The archive documents GLSL ES 3.00 fragment shaders, texture uniforms, multi-pass and Java/script execution. These are not drop-in compatible. The 2,484 definitions with non-pass-through shaders remain source candidates only until legal reuse is verified, each shader/parameter contract is adapted, and preview/export plus Android arm64 tests pass. No entry from this archive is counted as a working Ae effect at this stage.


## Independently licensed replacement effect sources (2026-12-11)

The Portal Editor APK-extracted archive remains excluded pending a verifiable source grant. Replacement candidates with pinned source and licence records are documented in `.github/OPEN_SOURCE_EFFECT_SOURCES_2026-12-11.md` and validated by `.github/workflows/validate-open-source-effect-engines.yml`.

Priority order:
1. Android-GPUImage-Plus (MIT): general C++/OpenGL ES image and video filter backend, ARM64 Android build path and optional image-only build without FFmpeg. Requires a frame/context adapter to Ae's current renderer.
2. GL Transitions (per-source MIT/BSD): typed, documented A/B transitions with WGSL and Android AGSL variants. Requires a real two-input timeline/compositor transition node.
3. GPUPixel (Apache-2.0): supplemental beauty/face/image processing source. The upstream filter list documents 47 actual filters, but the pinned native factory currently enables only five; the rest are not counted as runnable until explicitly registered and tested.
4. G'MIC (CeCILL-C/CeCILL-2.1): large C++ image-processing candidate, subject to licence compliance and Android NDK/per-frame performance validation.
5. lostjared/shaders (MIT): additional GLSL source pool. Per-shader input uniforms, history/audio dependencies and OpenGL 4.3 compute compatibility must be audited before Android use.

All five are candidates/source inventories only. The shared effect catalogue records zero newly integrated effects from these repositories until the same implementation passes Android ARM64, preview, export and save/reopen gates. Upstream covers are never imported.