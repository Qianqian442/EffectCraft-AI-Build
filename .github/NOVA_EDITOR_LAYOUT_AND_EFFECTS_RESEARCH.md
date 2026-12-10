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

Ae gains a Nova Editor layout family in the existing workspace switcher. It has three choices matching the publicly described layout modes:

- Nova Editor: classic composition-centred arrangement.
- Nova Editor · 手机时间轴: portrait/mobile arrangement with preview above, timeline centred, and contextual controls below.
- Nova Editor · 动效工作台: larger composition/timeline with a dedicated effect/property/tracker control column.

They are presentations of the same Ae editing session, not separate apps or project formats. All three expose the existing shared Effects & Presets browser, Effect Controls, and native Timeline. The native timeline remains the source of truth for animated properties, keyframe navigation, value graph and speed graph. Project, clip, effect, keyframe and media data must not be copied into a second store when changing layouts.

Layout changes are persisted by the existing workspace controller. A short 240 ms visual fade is applied only to the workspace surface; it does not intercept touch input, replace curves/keyframes, or modify project data.

## Source and effect catalogue

| Source | Public/open-source status checked | Candidate reuse and limits |
|---|---|---|
| CapCraft for Android | Source at https://github.com/bearcraft-studios/capcraft-android; README identifies it as an open-source CapCut reimplementation using Rust plus Kotlin/Jetpack Compose; AGPL-3.0-or-later | Strong source for CapCut-style mobile UI and its Concat effects/media/rendering crates. The upstream project is beta; its current README documents 80+ filters and still lists planned features. Preserve AGPL source and notices for any derivative work. |
| Concat engine | Source at https://github.com/jub0t/Concat; AGPL-3.0-or-later | Rust effect packages and WGSL manifests are a candidate for effect-system integration. Requires an explicit adapter between Concat project/effect parameters and Ae's property/render graph; it is not a drop-in Ae plugin. |
| AbsentMotion (AM-compatible alternative) | Pinned source at https://github.com/Comett1225/AbsentMotion/tree/f350576485c42ff7aefa5c2f205b9f1b8ad873f7; GPL-3.0 at that revision | Useful native Android editor, curves, keyframes, and effects implementation. Its own compatibility table distinguishes exact, close, approximate, untested and not-yet-converted Alight Motion effects; do not report all AM effects as exact. The pinned project has GPL source-distribution obligations. |
| Node Video (NV) | Product/documentation material is public; no verified official source repository found | Use public effect descriptions and user-provided/authorized sample projects to create a clean-room effect inventory. Preserve its node/curve/parameter behavior conceptually; do not extract proprietary code or paid assets. |
| NE | Identity not yet resolved | Keep this as a separate source entry. Do not merge it with NV or Nova Editor until the exact product name/package is confirmed. |
| Nova Editor / NovaVision | Product listing and product changelog are public; no verifiable app source or source-bearing mod fork located | Build the three layout modes from public product behavior. Treat the advertised effect/preset totals as inventory targets, not proof that source algorithms or asset bundles are legally reusable. |
| GPUPixel | https://github.com/pixpark/gpupixel, Apache-2.0 | Candidate C++ / OpenGL ES mobile effects backend. Integrate selectively after Android ABI, color format, threading and GPU lifecycle tests. |
| OpenFX-Misc / OpenFX-Arena | https://github.com/NatronGitHub/openfx-misc and https://github.com/NatronGitHub/openfx-arena, GPL-2.0 | Useful algorithm references and effect candidates. Each plugin must be audited for dependencies and ported to the Android render contract; desktop binaries are not Android plugins. |
| frei0r | https://github.com/dyne/frei0r, GPL-2.0 | Useful effect algorithm collection; requires a native host adapter and license-compatible distribution. |
| libplacebo | https://github.com/haasn/libplacebo, LGPL-2.1-or-later | Candidate GPU/shader/color processing library, not a turnkey timeline editor. |

## Effect migration acceptance gate

“Added” means an effect has a stable unique ID, unique Chinese display name, typed parameters with documented range/unit/default, preview rendering, deterministic final export rendering, keyframe animation through the shared project property model, cancellation/memory safeguards, and a regression sample. A browser tile or preset name alone does not count.

The effect inventory must deduplicate identical algorithms across sources while retaining source aliases and attribution. Similar-looking effects remain separate when their controls or output behavior differ. For each source, track: available source/license, source revision, parameter schema, preview/export implementation, curve/keyframe behavior, performance tier, test frame, and known fidelity gap.

Do not claim all effects from any source are integrated until the inventory is exhaustively mapped and each row passes render and export tests. Do not bundle paid/proprietary presets, templates, LUTs, sounds, fonts, or model weights without redistribution permission.

## Outstanding research

- Resolve the exact product represented by the user abbreviation NE.
- Audit all CapCraft/Concat crates and transitive crate licenses before vendoring.
- Pin a reviewed GPUPixel revision and enumerate its Android filters.
- Build a complete per-effect matrix for the NV and NovaVision catalogues from current public materials.
- Map AM's remaining compatibility gaps rather than treating the AbsentMotion implementation as exact Alight Motion.


## Implementation branch status

The Nova workspace patch and verifier are integrated into the feature branch's Android build workflow after the existing persistent workspace selector is installed. A separate pull-request validation workflow applies the same patch sequence to the pinned upstream EffectCraft v0.21.1 source, then checks the workspace registrations, shared effects/timeline panels, graph-editor availability, and Rust formatting. This is source validation only; it is not an APK or a claim of device-tested interaction.
