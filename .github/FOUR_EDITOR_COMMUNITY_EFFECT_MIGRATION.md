# Four-editor community-source effect migration audit

This audit expands source discovery beyond official upstream repositories. It is a source-selection and acceptance document, not a claim that every listed effect is already integrated.

## Required scope

- NV = Node Video (user's abbreviation): seek independently authored, legally reusable implementations of comparable algorithms. Do not copy Node Video APK code, decompile proprietary binaries, reuse paid assets, or claim feature parity from names alone.
- CapCut / CapCraft: inspect CapCraft Forge and community forks, Concat-derived projects, and independent CapCut-style editors. Reuse algorithms only under their actual licenses and only after Android adaptation.
- AM = Alight Motion: inspect AbsentMotion and its community forks, including AbsentMotion-pro, plus Open-Motion. Prefer the pinned Apache-2.0 AbsentMotion 5.5+ source; verify each fork's own changes and notices.
- Nova Editor: keep the current Nova workspace/layout implementation separate from any similarly named code editor. The public project `useNova/nova-editor` is a code editor, not a video editor, and is not an effect source. Continue searching for the exact Nova video-editor project/forks before selecting code.

## Verified candidates and limits

| Source | What is evidenced | Migration decision |
|---|---|---|
| CapCraft Forge (pinned v0.0.9) | Android-oriented CapCut community fork; 51 ReelFX routines adapted in the current branch; 293 Concat effect package manifests inventoried | Continue native renderer integration; inventory alone is not migrated effects |
| AbsentMotion 5.5.4 (pinned commit `5eac10104630ba40706b825e6ff6878e0e804a61`) | Android motion editor with Kotlin/Compose UI, C++/Skia engine and effect sources; current audit inventories 242 definitions | Port renderer and parameter paths; do not count definitions as working Ae effects |
| AbsentMotion-pro fork | Apache-2.0 fork with its own effect catalogue; `index.json` currently lists 209 IDs, while its README describes 176 effects (the discrepancy must be reconciled); includes an effect-pack parser and GLSL-to-SkSL translator | Audit all 209 indexed definitions and compare source changes to pinned upstream; do not assume all definitions have a working shader path |
| AbsentMotion-pro `Ultimate 520 FX Suite` | Repository test asserts a 520-entry `.effectspack` manifest and shader XML files; manifest credits author `Gold Motion` | **Quarantined** until pack-level author permission/license is verified. It is not counted as 520 reusable effects or Ae integrations |
| CapCraft Android (`bearcraft-studios/capcraft-android`) | Android editor with Kotlin/Compose UI, Rust engine and Concat effect package catalogue; README advertises 80+ filters; source packages include TOML manifests, WGSL and fixtures | Strong mobile reference/source candidate, but repository is AGPL-3.0-or-later. Resolve source-distribution obligations before copying/redistributing code; do not mix it into a closed binary without compliance |
| XixoMotion-SourceCode | Alight Motion source-code fork containing 13 XML shader definitions (e.g. ripple, duotone, blur and warp) | No repository license file was found. Research-only; do not copy code or assets until the copyright holder grants a compatible license |
| AbsentMotion-pro | Public fork of AbsentMotion with its own Android app tree; README describes 176 effects and notes some Alight Motion effects remain missing | Diff against pinned upstream; cherry-pick only independently validated improvements; preserve Apache-2.0/NOTICE obligations inherited from the applicable source |
| Open-Motion | Public Alight Motion-inspired repository discovered on GitHub | Inspect source, commit activity, license, renderer and effect inventory before adoption; no count credited yet |
| Concat / community forks | Cross-platform Rust editor source and effect packages; current branch already inventories 293 Concat packages | Adapt GPU/WGSL, transitions, audio and media runtime to Ae; desktop/runtime code is not an Android drop-in |
| CapRocket | Independent MIT CapCut-style desktop editor; README describes 41 GPU filters, animated effects/transitions and 881 animated stickers | Use as an algorithm/workflow reference; review every dependency and asset license; not an Android-ready runtime |
| G'MIC | C++ image-processing library and 640+ G'MIC-Qt filters; current workflow checks out and builds the Linux host library | Candidate image-effect backend; Linux build does not prove Android NDK/JNI integration |

## NV / Node Video source boundary

The public Node Video app listing describes proprietary product features, but the current search did not identify an official open-source engine or a verifiable community source repository containing its effect implementations. Keep searching GitHub for independent Node Video-like implementations, shader packs and algorithms. Do not treat unofficial APK MODs, decompiled code, copied proprietary presets or effect-name lists as source code that can be legally integrated.

## Nova Editor source boundary

The name "Nova Editor" is ambiguous in public GitHub search. A project named Nova Editor found in search is a code/website editor, not a video editor. Do not substitute NovaCut, a code editor, or another unrelated project and call it Nova Editor's effects. The exact video editor source/fork must be identified before its effects can be inventoried.

## Required acceptance gate for every migrated effect

1. Stable unique Ae effect ID, Chinese display name, category, source URL, exact commit and license/notice record.
2. Actual render implementation, not just a menu entry, preset, thumbnail, JSON definition or copied name.
3. Typed parameters wired to Ae's parameter model, keyframes, interpolation and curve editor.
4. Supported frame formats, color spaces, alpha, HDR policy, resolution limits and safe memory behavior.
5. Identical effect semantics in preview and export; deterministic fixtures and parameter-boundary tests.
6. Android arm64 build and device runtime tests; avoid desktop-only UI/framework dependencies.
7. Deduplicate algorithmically equivalent effects and aliases. Report source inventory, ported, compiled, runtime-tested and export-tested counts separately.

## Completion rule

The requested four-source effect coverage is not complete until each source has a documented inventory and every accepted effect passes the above gates. A large number of catalog entries or upstream definitions must never be reported as a matching number of usable Ae effects. Continue adding suitable community sources and original implementations where no reusable source exists.


## Newly added source audit (2026-12-10)

The workflow `.github/workflows/validate-community-effect-sources.yml` checks out AbsentMotion-pro and CapCraft Android and runs `.github/scripts/audit_community_effect_sources.py`. It verifies:
- all 209 IDs in AbsentMotion-pro's current `effects/index.json` have corresponding parseable JSON definitions (the README's 176 count is inconsistent with the index and must be reconciled);
- the 520 pack archive has a valid manifest, 520 unique effect IDs, safe ZIP paths, bounded uncompressed size, and XML shader sources;
- CapCraft Android has effect package manifests, WGSL files and fixture files, and verifies its AGPL-3.0-or-later license marker.

This workflow is a source-integrity audit only. The 520 pack remains quarantined because its manifest credits Gold Motion and the repository's Apache-2.0 license does not by itself prove the pack author's separate grant. The audit also found 521 ZIP entries (520 effect XML files plus the manifest), while AbsentMotion-pro's current `PackStore.MAX_ENTRIES` is 500; the pack therefore exceeds the fork's own import limit unless that limit is deliberately and safely raised. The 13 XixoMotion XML files remain research-only because no license file was found. Neither source contributes to Ae's integrated-effect count.

The same workflow now installs CapCraft Android's pinned Rust 1.93.1 toolchain and runs `cargo test --locked -p concat-effects` against its own source tree. This tests that source's effect package engine and WGSL catalogue; it does not yet adapt those packages to Ae's renderer.


## Search results explicitly excluded

- `rosamariafelipe758-bit/novavision-studio` is a very small Compose starter/demo with a placeholder home screen, no effect engine and no verifiable license. It is not the Nova Editor video editor and is not an effect source.
- `Piangpi1997/pp-video-editor` currently has an empty Git repository. It contributes no code or effects.
- A public repository named `XixoMotion-SourceCode` contains 13 XML shader examples, but has no license file; keep it in research-only quarantine.
- No verified Node Video engine/fork source has been located. Do not substitute unrelated Node.js video libraries or Node-RED graph editors.


## Validation result

GitHub Actions run [48549337779](https://github.com/Qianqian442/EffectCraft-AI-Build/actions/runs/48549337779) completed successfully. The source audit passed, and CapCraft Android's pinned Rust 1.93.1 `concat-effects` package test suite passed **72 tests, 0 failures**. This verifies the upstream package engine and source package test suite, not integration into Ae or Android APK behavior.


## Replacement open-source frame and transition backends (2026-12-11)

The audited replacements for the unlicensed APK-extracted Portal Editor bundle are now recorded in `.github/OPEN_SOURCE_EFFECT_SOURCES_2026-12-11.md`. Android-GPUImage-Plus is the first general-filter backend candidate; GL Transitions is the first A/B clip-transition source. GPUPixel, G'MIC and lostjared/shaders are supplementary candidates with their distinct registration, licence and shader compatibility limits.

These repositories do not establish that the exact proprietary NE/NovaVision effect catalogue has been reproduced. They provide independently licensed implementations of comparable image/video operations. Do not copy NovaVision/Portal assets or claim NE parity from these sources alone. Keep each source's original licence and author metadata. Until an adapter is built and preview/export/device tested, the accepted Ae effect count remains unchanged.