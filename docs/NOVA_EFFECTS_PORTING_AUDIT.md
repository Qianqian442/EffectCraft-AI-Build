# Nova Effect Library — Porting Priority and Audit

## User priority
**Use the supplied `Nova效果库-完整提取.zip` as the primary source. Search other open-source projects only for missing runtime pieces, unsupported stages, or effects absent from this archive.** Do not replace archive implementations with external lookalikes merely because an external library is easier to integrate.

## Archive facts (verified from the ZIP)
- 4,463 ZIP entries.
- README/catalogue reports 1,997 effects: 1,881 GLSL, 103 JavaScript, 13 parameter-only.
- 17,359 parameter definitions; 174 presets; 210 thumbnails; 34 categories.
- `effects_xml/`: source XML with controls, presets and GLSL; `shaders/`: generated standalone fragment shaders; `scripts_js/`: JS effects; `shaders_runtime/`: runtime shaders; `effects_catalog.csv/json`: inventory.
- README says 665 effects use an Alight Motion GLSL dialect and a generated compatibility shim is included in `shaders/`.
- README and porting guide explicitly warn that special stages (including `extrude3d`, `element3d`, `bccshatter`, `aeshatter`, `shatter3d`, particle stages) contain pass-through shader code and require host-side geometry/particle logic. JS effects need a separate JS runtime.
- The archive's `LICENSE` is MIT for “ArtCraft Team and the EffectCraft contributors”. The README itself warns that some effects describe recreations of commercial Boris FX / Maxon / Video Copilot algorithms. Treat the MIT license as covering only rights the archive contributors actually own; maintain per-effect provenance and do not assume third-party IP, trademarks, patents or assets are cleared.

## Implementation order — archive first
1. Preserve and ingest the archive's original XML, generated GLSL, JS, presets, thumbnails, runtime shaders and catalogue into an Ae effect-source module. Keep source IDs and attribution/provenance.
2. Build the Android GLES3 runtime against the archive's own contract: XML parameter tags → typed uniforms; built-in uniforms; texture sources; multipass FBO; alpha/orientation; per-letter; preview/full-quality mode. Test the supplied shader files before sourcing replacements.
3. Validate and enable ordinary `image` stage effects from the archive first. Do not silently substitute GPUPixel or another library for an archive shader.
4. Implement the archive's documented special stages in Ae host code: `transform`/coordinate resampling, `mblooks` multipass stack, 3D geometry stages, shatter stages, particles/optical flares, and temporal/optical-flow stages.
5. Add a sandboxed JS compatibility runtime for the archive's 103 scripts only after defining a restricted API, time model and resource limits.
6. Only when an archive effect is absent, incomplete, unbuildable, or depends on a missing host primitive, search external open-source implementations. Record the exact effect gap, repository, pinned revision, license, attribution and adaptation before using it.

## External gap-fill candidates (not replacements for archive code)
- GPUPixel (Apache-2.0): candidate for missing generic Android GPU image primitives only.
- JCash/voronoi (MIT): candidate geometry primitive for an independently implemented shatter stage if archive stage code is only a pass-through.
- Bullet3 (zlib): candidate physics primitive for fragment dynamics if required by the archive stage contract.
- CShade datamosh shader (source header indicates public-domain dedication): candidate only if the archive lacks a usable datamosh implementation; audit full source/dependencies first.
- GPL projects such as Blender Shatter It / Natron plugins: research-only until GPL compatibility and distribution obligations are explicitly resolved.

## First priority effect
**BCC 3D Image Shatter style stage**: first inspect the archive's exact XML, parameters, presets and stage declaration. If its shader is pass-through as the archive docs state, implement the missing host geometry stage; only source external Voronoi/physics primitives for that gap. Do not replace the archive effect definition or claim Boris FX binary/source equivalence.

## Required status labels
Each effect must be tracked as one of:
- `archive-shader-validated`
- `archive-js-pending-runtime`
- `archive-special-stage-pending`
- `external-gap-fill-pending-license-review`
- `ported-and-device-tested`
- `blocked-rights-or-technical`

A catalogue card is not proof of an executable effect. Only mark an effect runnable after shader compile/link, parameter binding, preview, timeline animation where relevant, export rendering and Android device tests pass.

## Current status
This document is a source-first implementation policy and audit plan. It does not claim that effects have already been integrated into the APK.


## Importer implementation milestone (2026-12-13)
- Added `.github/scripts/import_nova_effect_archive.py` on branch `ae/nova-effects-audit` (commit `7f4e006`).
- The importer validates ZIP paths and expansion limits, parses every `effects_xml/*.xml`, inventories IDs/stages/parameter counts, and stages the archive's XML, GLSL, runtime shaders, JS, docs and thumbnails into an Android asset destination while generating `nova_effects_import_manifest.json`.
- It deliberately does not execute JS, enable special stages, or infer third-party redistribution rights. Ordinary image-stage effects still require GLES compile/link, uniform and device validation before enabling.
- The importer is tooling only: it has not yet been run in the GitHub Android build, no archive assets have been bundled into the APK, and no effect is claimed runnable. The supplied ZIP is currently available in the ChatGPT Library, not in the repository's build workspace; a build-time archive handoff and renderer integration remain required.


## Re-inspection of the supplied ZIP (2026-12-13)
The actual Library ZIP was reopened and parsed directly. The ZIP contains 4,463 entries, 1,997 XML files and a 1,997-row JSON catalogue. XML parsing succeeded for all 1,997 files. The catalogue itself classifies 1,881 as GLSL, 103 as JavaScript and 13 as parameter-only. XML shader-tag presence is not equivalent to those implementation classes: the XMLs contain 1,949 shader tags, but some are pass-through placeholders for host-side stages. The parsed XML has 21,969 direct parameter child nodes; this differs from the README's 17,359 parameter figure, so do not treat these as the same counting method. Stage distribution: image 1,799; screen 76; mblooks 39; transform 34; text 6; warpbubble 5; distortrgb 3; widetime 2; rsmb 2; twixtor 2; plus 29 individual special-stage entries. There are 121 pass-through shader candidates in the XML scan.

The importer was hardened in commits after the initial prototype: it now preserves the root README, MIT LICENSE, human-readable effect list and JSON/CSV catalogues; inventories catalogue/XML ID overlap; rejects duplicate paths, path traversal and ZIP symlinks; and emits a source hash. Unit tests cover catalogue/license preservation and archive path safety. These tests are isolated importer tests, not Android rendering tests.

## Actual host integration boundary
The current Ae build workflow checks out the EffectCraft Rust engine and builds the Android app through the ArtCraft Android builder. Its effect plug-in API in crates/effects/src/plugin.rs registers Rust CPU renderers or sandboxed WASM modules; it is not a generic GLSL ES runtime. The Nova archive's GLSL ES 3.00 shaders therefore cannot be safely dropped into that plug-in API as-is. A separate GLES3 shader runner or a validated GLSL-to-supported-runtime translation layer is required, including Android context lifecycle, texture/FBO scheduling, typed uniform mapping, premultiplied-alpha handling, preview/export parity and GPU-driver tests. The supplied ZIP is present in the ChatGPT Library, not in the repository checkout, so the current GitHub workflow cannot yet consume it. Do not claim APK asset integration until a reproducible archive handoff is configured.

## Latest commits on ae/nova-effects-audit
- 7f4e006: initial safe importer.
- 56379cc: records importer milestone and integration gates.
- 63778fb: retain root metadata/catalogues and harden archive validation.
- 803239c: add importer unit tests.
- 9625c36: add a dedicated importer validation workflow.


## First renderer-runtime prototype (2026-12-13)
- Added workspace crate `vendor/effectcraft/crates/nova-shaders` with a Naga GLSL frontend, semantic validation and WGSL emission boundary for fragment shaders. This is the first actual renderer-side code, not just archive tooling.
- Added tests for a minimal valid fragment shader and invalid GLSL rejection, plus workflow `.github/workflows/validate-nova-shader-runtime.yml` to run formatting and `cargo test -p effectcraft-nova-shaders --lib`.
- This is deliberately a prototype boundary: Nova archive shaders use GLSL ES 3.00 and archive-specific uniforms/macros/stage conventions. They still need a preprocessing adapter, typed XML-to-uniform mapping, texture/FBO and multipass scheduling, integration with the renderer effect chain, and preview/export parity. At the time of this prototype milestone, no archive shader had been proven to compile through this crate and no effect had yet been enabled in the UI/APK; the later native image-stage batches below add native CPU/SkSL ports.
- The new shader-runtime CI workflow has not yet returned a run result in this session. Treat its compile status as pending until GitHub reports the run.


## Shader ingestion milestone update (2026-12-13)
- Added XML parsing for effect attributes, shader attributes, all parameter attributes, nested choices, pipe-delimited selector options, and multipass target/effect attributes.
- Added deterministic catalog parsing with duplicate-ID and missing-ID rejection; reports fragment candidates separately from host-stage metadata-only effects.
- Added a first GLSL archive normalizer: converts `texture2D` to `texture`, maps `gl_FragColor` to `fragColor`, removes ES precision statements, injects a fragment output and declares texture/control/built-in uniforms from the parsed XML.
- Added a test that sends the normalized sample through Naga GLSL validation and WGSL emission, plus tests for selector options and host-stage rejection.
- The normalizer is still an ingestion prototype, not a finished renderer. It does not yet handle every archive dialect feature, all 1,881 shader files, multipass render targets, GPU resource binding, texture orientation/alpha conventions, timeline animation, preview/export, or Android device validation.
- Latest code changes are on `ae/nova-effects-audit`; GitHub Actions validation is queued and must pass before this milestone is considered verified.

## Native image-stage batches (2026-12-13)

Sixteen source-level effects are now implemented from the supplied archive contracts and registered in the Ae EffectCraft CPU registry:
- `nova.effect.vignette`: centre, radius, softness, amount and tint.
- `nova.effect.capcut.posterize`: per-channel level quantization.
- `gm.custom.scanlines`: animated horizontal scanlines with density, strength, roll speed and mix.
- `nova.effect.capcut.invert`: adjustable RGB negative.
- `nova.effect.capcut.sepia`: adjustable sepia matrix blend.
- `nova.effect.capcut.temperature`: temperature and green/magenta tint.
- `nova.effect.capcut.saturation`: saturation gain.
- `nova.effect.am-exposure`: offset, gamma and exposure in the order documented by the archive shader.
- `nova.effect.capcut.threshold`: luminance threshold with adjustable transition softness.
- `nova.effect.capcut.vignette`: radial edge darkening with amount, softness and roundness.
- `nova.effect.capcut.pixelate`: square pixel grid sampling with adjustable block size.
- `nova.effect.ae.brightnesscontrast`: Adobe's documented non-legacy/legacy brightness curve and contrast pivot, with three native controls.
- `nova.effect.aetint`: luminance-based black/white colour mapping with two colour controls and tint amount.

The same eleven effects are added to the AM EffectCatalog as native SkSL entries. Each entry has Chinese labels, typed controls and an alias back to the source effect ID. The original effect-browser layout and parameter-panel interaction are retained: Ae uses its existing parameter widgets; AM uses its native sliders. The AM vignette retains point and color controls.

The Ae browser cover renderer is extended to recognize all eleven IDs. The build renders eleven separate PNG covers from the private `AE_DOG_REFERENCE_IMAGE_B64` dog photo, applying each matching effect algorithm; AM receives the corresponding WebP thumbnails in its real `thumb/<effect-id>.webp` lookup paths. The original photo and the archive's old thumbnails are not copied into the APK.

The Android build workflow now checks all eleven renderers, cover files, AM JSON definitions, WebP thumbnails and catalogue registrations. The dedicated validation workflow also tests cover generation, AM import, native Rust effect regression tests and the Ae effect-browser compilation.

Status remains **source-integrated, pending CI and handset verification**. These eleven effects are not yet APK-verified or device-tested. This batch does not yet include host-dependent 3D shatter, multipass Deep Glow, temporal Posterize Time, JavaScript effects, or the remaining archive catalogue. The count is eleven actual source-level implementations, not a claim that the full 1,631/1,997 catalogue is complete.


## Native image-stage batch 2 (2026-12-13)

Added two more independent CPU renderers to `crates/effects/src/nova_native.rs` from the archive XML contracts: `nova.effect.ae.brightnesscontrast` (legacy and non-legacy brightness math plus contrast) and `nova.effect.aetint` (luma interpolation between Map Black To and Map White To). Both preserve source alpha and have unit coverage for endpoint/alpha behavior. This raises the source-registered native batch from eleven to thirteen. They are not yet confirmed in the Android package, AM browser catalogue, or dog-photo cover pipeline; CI and UI integration remain gates.


## Native image-stage batch 3 (2026-12-13)

Added three more image-stage implementations based on the archive XML contracts: `nova.effect.vegasblackandwhite` (simple RGB mean with linear blend), `nova.effect.vegasbrightnesscontrast` (VEGAS contrast pivot formula), and `nova.effect.vibrance` (saturation-weighted vibrance with optional orange/skin-range protection). Each is registered with its own native controls; tests cover formula endpoints/identity and alpha preservation. Source-registered total is now sixteen. Android APK inclusion, AM catalogue registration and generated dog-reference covers are still unverified and remain separate integration tasks.



## Native image-stage batch 4 (2026-12-13)

Added two further native CPU image effects from the supplied XML contracts:
- `nova.effect.am-invert`: three independent RGB inversion switches, leaving alpha unchanged.
- `nova.effect.solarize`: threshold/softness solarization with luminance, all-channel, or per-channel modes.

Both are registered through `nova_native::specs()` in the EffectCraft registry and have regression tests for channel behavior and alpha preservation. Source-registered native image-stage count is now eighteen. This does not imply the complete archive has been ported: these two new entries have not yet been added to the AM EffectCatalog or the per-effect dog-reference cover pipeline, and CI is pending. No APK/device verification is claimed.


## Native image-stage batch 5 (2026-12-13)

Added four more image-stage implementations from the supplied AE XML shader contracts:
- `nova.effect.ae.posterize`: per-channel level quantization using the AE-specific `floor(channel * levels) / (levels - 1)` rule.
- `nova.effect.ae.alphafrommax`: derives alpha from the maximum RGB channel, with optional RGB preservation and color inversion.
- `nova.effect.ae.ccthresholdrgb`: independent red/green/blue thresholds, inversion and blend-with-original.
- `nova.effect.ae.threshold`: Rec.601 luma thresholding.

Each effect has its own native parameters and regression test. Source-registered native image-stage count is now twenty-two. These four are not yet present in the AM EffectCatalog or the per-effect dog-photo cover generator; their Android build and rendering validation remain pending.


## Native image-stage batch 6 (2026-12-13)

Added four CapCut image-stage colour looks from the archive XML shader formulas: Cold Fade, Pastel, Silver and Warm Fade. Each has an independent native parameter control and a regression test that checks its colour transform and preserves alpha. Source-registered native image-stage count is now twenty-six. These four are not yet mirrored in AM's EffectCatalog or the per-effect dog-photo cover pipeline; CI and Android verification remain pending.


## Native image-stage batch 7 (2026-12-13)

Added the AE Fill effect from `ae-fill.xml`: it paints the source layer with a selected colour, derives its output alpha from the source alpha mask, supports inverted mask and opacity, and preserves the documented behavior that fill colour alpha is ignored. A regression test covers RGB replacement and mask-opacity math. Source-registered native image-stage count is now twenty-seven. AM catalogue/cover generation and Android verification remain pending for this batch.


## Native image-stage batch 8 (2026-12-13)

Added CapCut Gradient Map from `capcut-gradient-map.xml`, with independent shadow/highlight colour controls and gamma. The renderer maps Rec.601 luminance through the gamma curve and interpolates the two selected colours; its regression test checks the highlight endpoint and alpha preservation. Source-registered native image-stage count is now twenty-eight. AM catalogue/cover generation and Android verification remain pending for this batch.


## Native image-stage batch 9 (2026-12-13)

Added two AE image-stage effects from the archive XML contracts:
- `nova.effect.ae.exposure`: converts RGB to linear light with the documented 2.2 power, applies offset and exposure stops, then applies gamma correction.
- `nova.effect.ae.removecolormatting`: removes the configured background contribution from premultiplied RGB and preserves source alpha.

Both have dedicated controls and regression tests for formula behavior and alpha preservation. Source-registered native image-stage count is now thirty. AM catalogue entries, dog-reference covers, CI and Android verification remain pending for this batch.


## Native image-stage batch 9 — AM catalogues and covers

The AE Exposure and Remove Color Matting effects have now also been added to the AM EffectCatalog importer with matching SkSL implementations, parameter schemas and cover filenames. The dog-reference cover generator now renders both effects and records their exact preview parameters. The dedicated validation workflow checks thirteen AM catalogue entries and thumbnails and asserts all thirty native renderer IDs. Actual private-photo generation still depends on the configured repository secret; the workflow's synthetic image is only a unit-test fixture, not a production cover.


## Native image-stage batch 10 — AE Mosaic

Added the AE Mosaic renderer using the XML's horizontal/vertical block-center sampling rule, including the optional soft-color sampling mode. Added a regression test covering block sampling and alpha behavior. AM now has a matching SkSL EffectCatalog entry, three parameter controls, a dog-reference cover renderer, and validation assertions. Native source-registered count is now thirty-one; AM catalogue/cover paths cover fourteen effects. CI and Android verification remain pending.


## Native image-stage batch 11 — four CapCut looks

Added four archive-backed CapCut image-stage effects to the EffectCraft CPU renderer and AM EffectCatalog:
- Bleach Bypass: grayscale/screen blend, contrast, then source mix.
- Cross Process: per-channel shadow/highlight curves and intensity.
- Clean: 0.92 power curve, luminance-shaped RGB lift, saturation adjustment and intensity.
- Cinema Bars: configurable top/bottom letterbox bands.

Each has Chinese parameter labels, a corresponding AM SkSL implementation, a dedicated dog-reference cover renderer, and CI assertions for source registration/catalogue/thumbnail presence. Native source registration is now thirty-five effects; AM catalogue and cover pipeline now include eighteen. The private dog image must still be configured in CI to produce final individual covers. Validation and Android build/device checks are pending.


## Native image-stage batch 12 — AE Alpha Add

Added the archive's single-layer AE Alpha Add formula, `1 - (1 - alpha)^2`, to the EffectCraft CPU registry with a regression test confirming RGB is unchanged and alpha is increased from 0.5 to 0.75. Added its matching AM SkSL catalogue entry and a dog-reference cover output (the fully opaque dog-photo preview remains visually unchanged, as the effect only changes alpha). The AM importer and validation workflow now expect nineteen effect entries/covers. Native source registration is now thirty-six; CI and Android verification remain pending.


## Native image-stage batch 13 — three AE color/alpha effects

Added three more archive-backed single-image implementations with Chinese control names and ranges:
- AE Alpha Levels: input black/white, gamma and output black/white; changes alpha only. Its cover demonstrates the alpha remap over a checkerboard composite using the dog reference.
- AE Color Balance (HLS): hue, lightness and saturation adjustment using RGB↔HSL conversion.
- AE Black & White: six hue-band controls (red/yellow/green/cyan/blue/magenta), optional tint switch and tint color.

All three are registered in the Ae EffectCraft CPU renderer with regression tests. Matching AM EffectCatalog entries, localized parameters, SkSL implementations and dog-reference cover renderers were added. AM catalogue/cover pipeline now contains twenty-two effects; native source registry now contains thirty-nine effects. The workflow asserts the three registrations and cover assets. CI and Android verification are pending.


## Native image-stage batch 14 — CapCut Matte and AE Offset

Added two archive-backed effects to the Ae CPU registry:
- CapCut Matte: exact XML formula `lift + rgb * (gain - lift)`, with Chinese controls “黑场抬升” and “白场压低”.
- AE Offset: wraps shifted image coordinates across opposite edges and supports blending with the original, with Chinese controls “偏移中心” and “与原图混合”.

Both have native regression tests. Matching AM SkSL catalogue entries, Chinese control metadata, dog-reference cover renderers and CI asset assertions were added. Native source registration is now forty-one; AM catalogue/cover generation now includes twenty-four entries. CI and Android verification remain pending.


## Localization follow-up

Localized the native renderer's visible effect categories across the Nova native registry: Color Correction → 色彩校正, Stylize → 风格化, Keying → 抠像与透明度, and Distort → 画面扭曲. The new Matte and Offset entries already use Chinese effect names, descriptions and parameter labels.


## Ae browser cover wiring — all 24 entries

The Ae effects browser previously compiled only the first three generated Nova covers. Updated the UI build script to enable conditional embedding for all twenty-four generated cover files and extended the effect-row lookup table for all twenty-four effect IDs. The validation workflow now supplies temporary test images for every cover and asserts all twenty-four IDs are wired to the Ae browser before compiling `effectcraft-ui-egui`. These workflow fixtures are compile tests only; production covers still require the private dog reference secret.


## Native image-stage batch 15 — four CapCut effects

The supplied archive XML was used as the implementation source for four additional image-stage effects:
- Thermal: four-band blue/purple/red/yellow false-colour mapping.
- Pink/Teal Duotone: luminance-mapped two-colour treatment with an intensity control.
- Red/Cyan Duotone: luminance-mapped red-to-cyan treatment with an intensity control.
- Pop Art: four-quadrant Warhol-style palette mapping.

All four are registered in Ae's native CPU effect registry with regression tests and Chinese labels. Matching AM SkSL EffectCatalog definitions, parameter metadata, dog-reference cover renderers, Ae build-time cover embedding and effect-browser lookup entries have been added. The source-level Ae registry count is now forty-five; the AM catalogue and cover pipeline now include twenty-eight effects. The archive still contains 1,997 definitions; this batch does not imply the remaining definitions are ported. CI and Android/device verification are pending.


## Native image-stage batch 16 — AE Levels and CC Threshold

Added two more effects using the supplied archive XML contracts:
- AE Levels: input black/white, gamma, output black/white, with RGB / Red / Green / Blue / Alpha channel selection and the source's zero-gamma/degenerate-range behavior.
- AE CC Threshold: luminance / individual RGB / Alpha channel selection, threshold, optional inversion and original-image blend.

Both are registered as separate Ae native CPU effects with Chinese controls and regression tests. Matching AM-native SkSL definitions, localized parameter schemas, dog-reference cover renderers, Ae build-time cover embedding and browser mappings are added. Source registry count is now forty-seven; AM catalogue and cover generation count is thirty. This is a source-level integration count, not a claim that the full 1,997-effect archive is complete. CI and device rendering checks remain pending.


## Native image-stage batch 17 — AE Levels and CC Threshold

Added two archive-defined image effects in this batch:
- AE Levels: input black/white, gamma, output black/white, with RGB / Red / Green / Blue / Alpha selection.
- AE CC Threshold: luma / Red / Green / Blue / Alpha selection, threshold, optional invert and original-image blend.

The source archive already contained AE Exposure and CC Threshold RGB implementations in the earlier native registry, so those existing registrations were retained rather than duplicated. The new AM catalogue batch adds localized entries for AE Levels, AE CC Threshold and a matching AM-native CC RGB Threshold entry. Their cover-generation functions and Ae browser embedding/mappings are wired. Current unique Ae native registry count remains forty-seven; AM catalogue has thirty-one unique entries. CI/device validation is still pending.

## Native image-stage batch 13 — AE Invert and validation correction

Added the archive's `nova.effect.aeinvert` as a native CPU renderer with its 13 channel modes: RGB, individual red/green/blue channels, HLS combined/hue/lightness/chroma, YIQ RGB/luminance/in-phase/quadrature, and alpha. The effect supports the archive's 0–100% Blend With Original control and has regression coverage for RGB, single-channel, alpha and blend behavior.

Added the matching AM-native SkSL EffectCatalog entry with Chinese labels, a separate cover transform from the reference dog photo, Ae build-time cover embedding and browser lookup. The Nova validation workflow now expects 32 AM catalogue entries and 32 generated cover assets; the earlier AM count assertion (24) was stale and has been corrected.

Source-level totals: 48 Ae native CPU image-effect registrations, 32 AM EffectCatalog entries and 32 cover-generation/browser wiring entries. GitHub Actions for the latest commit are queued, so no passing CI, APK, or device-rendering result is claimed yet.

## Native image-stage batch 14 — AE Mirror

Added the archive definition `nova.effect.ae.mirror` as a native CPU image renderer. It uses the XML-defined reflection center and angle to reflect only the half-plane on the positive side of the reflection line; the opposite side remains unchanged. The source is sampled from an immutable copy to avoid feedback while pixels are rewritten. A regression test covers the vertical reflection line and the unchanged/reflected halves.

Added the matching AM-native SkSL EffectCatalog entry with Chinese point and angle controls, a dog-reference-photo cover transform, Ae build-time cover embedding, effect-browser mapping and validation assertions. The AM importer now contains 33 unique entries; the Nova cover workflow checks 33 generated cover files.

Source-level totals: 49 Ae native CPU image-effect registrations, 33 AM EffectCatalog entries and 33 cover-generation/browser wiring entries. GitHub Actions for the latest branch head must complete before this batch is considered CI-verified; APK and device rendering remain separate checks.

## Native image-stage batch 14 — AE Find Edges

Added `nova.effect.ae.findedges` from the supplied XML definition. The CPU renderer follows the source shader's four-cardinal-neighbor RGB difference sum, clamps each channel, supports the default inverted-edge mode and blends with the original image while preserving alpha. A regression test covers the center-pixel edge response and alpha preservation.

The AM catalogue receives a native SkSL port with Chinese controls for edge inversion and original-image blending. A separate dog-reference cover transform, Ae build-time cover embedding and effect-browser mapping are wired. Validation now expects 34 AM catalogue entries and checks the new effect and cover.

Current source-level counts: 50 Ae native image-effect registrations, 34 AM EffectCatalog entries and 34 cover-generation/browser wiring entries. CI, APK packaging and physical-device rendering remain unverified until the corresponding Actions jobs complete.

## Native image-stage batch 15 — six AE effects

Added six further image-stage effects from the supplied archive, with distinct implementations rather than catalogue-only entries:

- `nova.effect.ae.motiontile`: tiled sampling, mirror-edge mode, phase and center/scale controls.
- `nova.effect.ae.polarcoord`: rectangular-to-polar and polar-to-rectangular mapping with interpolation.
- `nova.effect.ae.simplechoker`: four-neighbor alpha erosion/dilation.
- `nova.effect.ae.noisealpha`: seeded static/animated and squared noise applied to alpha only.
- `nova.effect.ae.venetianblinds`: angle/width/completion/feather alpha transition.
- `nova.effect.ae.solidcomposite`: solid-color normal, multiply, screen, add and overlay blend modes.

All six now have Ae CPU renderer registrations and parameter controls, AM SkSL catalogue definitions with Chinese controls, separate reference-photo cover transforms, Ae browser/build embedding, and workflow fixture/registration checks. Regression tests cover identity/default behavior, alpha-only behavior and transition boundaries.

Current source-level counts after this batch: 56 Ae native image-effect registrations, 40 AM EffectCatalog entries and 40 cover-generation/browser wiring entries. These are source integration counts, not a claim that all 1,997 archive definitions are already ported. CI and APK packaging must still pass before calling this batch build-verified.


## Native image-stage batch 16 — nine CapCut effects and completion of the previous AE trio

Added nine source-backed CapCut image effects from the supplied archive:
- Wave: horizontal sinusoidal displacement with amplitude, frequency and speed.
- Scan Lines: CRT horizontal dark bands with density, intensity and thickness.
- Chromatic: radial RGB channel separation.
- Bulge: center/radius/strength radial distortion, including negative-strength pinch behavior.
- Zigzag: triangular-wave horizontal displacement.
- Zoom In and Zoom Out: animated zoom around a configurable focus point.
- Pop: beat-synchronized zoom pulse.
- Flash: beat-synchronized color pulse.

Each has a native CPU renderer and Chinese parameter controls. Matching AM EffectCatalog SkSL entries, separate reference-photo cover transforms, Ae browser cover embedding and validation assertions were added. Native regression tests cover scan-line/flash behavior and spatial sampling/finite output.

This batch also completed the prior native-only AE Tritone, Luma Key and Grid entries across AM catalogue, dog-reference cover generation and Ae browser embedding. Their CPU formulas were corrected against the exact supplied XML definitions: Tritone uses the archive's Rec.601 three-tone mapping, Luma Key uses all four documented modes and pedestal, and Grid uses the XML border/feather/transparent-background behavior.

Current source-level totals: 71 unique Ae native effect registrations, 55 AM EffectCatalog entries and 55 reference-photo cover-generation/browser mappings. These counts are not the total archive size and do not imply all 1,997 XML definitions are already runnable. The new GitHub Actions validation is queued; CI, APK packaging and device rendering are not yet verified.


## Native image-stage batch 17 — eight additional CapCut effects

Added eight independent source-backed native CPU renderers to the Ae registry:
- Fade In and Fade Out: time-based RGB fade using a duration control.
- Strobe: adjustable frequency and duty-cycle pulse.
- Rolling Shutter: time-varying row-dependent horizontal skew.
- Heat Haze: two-axis sinusoidal heat distortion.
- Wiggle: combined horizontal and vertical sinusoidal displacement.
- Slit Scan: selectable horizontal/vertical sinusoidal scan displacement.
- Butterfly: mirrored sampling around a configurable center.

Each entry has a distinct Chinese name and localized parameter controls. Added regression tests for fade/strobe timing, alpha preservation, finite spatial output and per-pixel alpha preservation. The CI workflow now asserts all eight registry IDs and runs the native effect test target.

Updated source-level Ae native registry total: 79 unique registrations. AM EffectCatalog, generated reference-photo covers, Ae browser cover embedding, Android APK packaging and device rendering have not yet been extended/verified for this batch; these eight are therefore counted as native-renderer integrations only, not fully surfaced effects. CI is queued/pending.


## Native image-stage batch 18 — complete Ae/AM catalogue and cover wiring for batch 17

The eight batch-17 effects are now also added to AM's native EffectCatalog with Chinese labels, effect descriptions, individual parameter schemas and SkSL preview implementations. Their reference-photo cover renderers and manifest entries have been added, as have Ae effect-browser ID mappings and build-time asset cfg registrations.

New AM effect IDs:
- `nova-capcut-fade-in`
- `nova-capcut-fade-out`
- `nova-capcut-strobe`
- `nova-capcut-rolling-shutter`
- `nova-capcut-heat-haze`
- `nova-capcut-wiggle`
- `nova-capcut-slit-scan`
- `nova-capcut-butterfly`

Updated source-level totals: 79 unique Ae native effect registrations; 63 AM EffectCatalog entries; 63 per-effect cover renderers, manifest outputs, Ae browser mappings and build asset registrations. The eight cover functions render distinct image transformations from the configured reference photo. Actual dog-photo output still depends on the private `AE_DOG_REFERENCE_IMAGE_B64` Actions secret.

The validation workflow now expects 63 AM catalogue items and 63 cover outputs, checks the eight new Ae IDs, and asserts each new AM JSON definition and WebP thumbnail. CI has been triggered for the latest branch head but is still pending; compilation, APK packaging and device verification are not yet confirmed. The eight AM SkSL implementations are native preview counterparts; the Ae CPU renderers remain the time-aware implementations for the animated effects.


## Native image-stage batch 19 — four archive-defined color effects surfaced in AM

The existing Ae native CPU renderers for AE Brightness & Contrast, AE Tint, Vegas Black & White and Vegas Brightness & Contrast are now surfaced in AM's native EffectCatalog. Added localized Chinese controls and SkSL previews following each renderer's parameter contract. Each effect has its own reference-photo transformation, cover manifest entry, Ae browser lookup and build-time asset registration; the Nova cover/import validation count is raised from 63 to 67 and checks all four IDs. This batch extends catalogue/cover/UI wiring; it does not add duplicate Ae CPU registrations. CI and Android/device verification remain pending.


## Native image-stage batch 20 — eight color effects surfaced in AM

The existing Ae native renderers for Vibrance, per-channel AM Invert, Solarize, AE Posterize, AE Threshold, CapCut Cold Fade, Pastel and Silver are now surfaced in AM's EffectCatalog. Added Chinese parameter controls and corresponding SkSL preview implementations, eight distinct reference-photo cover transforms, Ae browser mappings and build-time asset registrations. The validated AM catalogue/cover target increases from 67 to 75. This is AM surfacing for existing Ae renderers; no duplicate Ae CPU registrations are claimed. CI and Android/device verification remain pending.


## Native image-stage batch 21 — final four existing Ae-native effects surfaced in AM

Added the four remaining Ae native registrations that were not yet represented by AM archive aliases: AE Alpha From Max Color, CapCut Warm Fade, AE Fill and CapCut Gradient Map. Each receives localized controls matching the Ae native parameter contract, an AM SkSL preview, a distinct reference-photo cover transform, a manifest entry, Ae browser cover mapping, build-time asset registration and CI checks. The AM catalogue and cover target now reaches 79 entries, matching the current 79 Ae native registrations. This is a source-level coverage target only; shader/host compilation and Android/device verification remain pending.


## Native image-stage batch 22 — three AE detail effects

Added native CPU implementations and Chinese parameter controls for AE Emboss, Fast Box Blur and Sharpen. The same three definitions now have AM SkSL preview entries, distinct reference-photo cover transforms, Ae browser cover mappings, build-time asset registrations and CI assertions. The source-level target is 82 Ae native registrations and 82 AM catalogue/cover entries (57 Nova importer additions plus 25 pre-existing AM entries). These implementations still require the queued CI and Android/device verification before being considered validated.




## AM catalog batch 24 — two missing CapCut duotone entries

A source audit confirmed that the native CPU renderers and Ae browser cover mappings for the CapCut Pink/Teal and Red/Cyan Duotone effects were already present in the existing code. The missing integration was their AM EffectCatalog entries. Added those two localized definitions and SkSL previews. Duplicate definitions and mappings introduced during reconciliation were removed. The audited source-level totals are 81 unique Ae native effect registrations, 84 unique Nova definitions in the AM importer, and 82 unique cover renderers. The validation workflow asserts those independent totals. Runtime and APK validation remain required.


## Native image-stage batch 25 — eight CapCut film/display effects

Added native CPU renderers and localized parameter controls for B&W Film, Cel Shade, Cinestill 800T, Clarity, Dusk, Dreamy, Digital Noise and CRT. The same eight entries are present in the AM EffectCatalog importer with SkSL previews, distinct dog-reference cover transforms, Ae browser mappings, build-time asset registrations and CI assertions. Current source-level totals after this batch: 89 unique Ae native registrations, 92 AM importer definitions, 90 unique cover renderers, 89 Ae browser mappings and 92 build cfg registrations. These are source counts, not a claim that CI or device validation has passed.


## Native image-stage batch 26 — eight CapCut arcade/texture effects

Added native CPU renderers and localized parameter controls for Arcade, Barcode, Bloom, Bokeh, Chromatic Pulse, Cyberpunk, Diagonal Stripes and Dust. Each is also wired into the AM EffectCatalog with a SkSL preview, a distinct reference-photo cover transform, Ae browser mapping, build-time asset registration and CI checks. The audited source-level totals after this batch are 97 unique Ae native registrations, 100 AM importer definitions, 98 unique cover renderers, 97 Ae browser mappings and 100 build cfg registrations. These are source-level counts; CI and Android packaging/device checks remain authoritative.


## Native image-stage batch 27 — seven CapCut anime and edge effects

Added native CPU renderers and localized controls for Anime Lines, Block Glitch, Crosshatch, Edge Detect, Edge Glow, End of Reel and Engraving. All seven have AM EffectCatalog entries with SkSL previews, distinct dog-reference cover transforms, Ae browser mappings, build-time asset registrations and CI assertions. Current source-level totals are 104 unique Ae native registrations, 107 AM importer definitions, 105 unique cover renderers, 104 Ae browser mappings and 107 build cfg registrations. These totals still require the pending CI and Android validation.


## Native image-stage batch 28 — eight CapCut lens and glow effects

Added native CPU renderers and localized controls for Anamorphic, Aura, Bokeh Hearts, Dream Blur, Drop Shadow, Triple Echo, Cross Zoom and Countdown Ring. Each has an AM catalog entry and SkSL preview, a distinct cover transform, Ae browser mapping, build-time asset registration and CI checks. The source-level totals after this batch are 112 unique Ae native registrations, 115 AM importer definitions, 113 unique cover renderers, 112 Ae browser mappings and 115 build cfg registrations. These are not yet CI/device-verified counts.


## Native image-stage batch 29 — five CapCut ASCII/comic/energy effects

Added native CPU renderers and localized controls for ASCII, Comic, Color Splash, Circles Overlay and Electricity. Each is wired into the AM EffectCatalog with a SkSL preview, a distinct cover transform, Ae browser mapping, build-time asset registration and CI checks. The audited source-level totals are 117 unique Ae native registrations, 120 AM importer definitions, 118 unique cover renderers, 117 Ae browser mappings and 120 build cfg registrations. These figures are pending CI and device validation.


## Native image-stage batch 30 — eight BCC-style effects

Added native CPU renderers and localized controls for BCC Brightness/Contrast, Tritone, Scanline, Weave, Radial Blur, Spiral Blur, Fast Lens Blur and Video Glitch. Each is wired into the AM EffectCatalog with a SkSL preview, a distinct cover transform, Ae browser mapping, build-time asset registration and CI checks. The audited source-level totals after this batch are 125 unique Ae native registrations, 128 AM importer definitions, 126 unique cover renderers, 125 Ae browser mappings and 128 build cfg registrations. CI and device validation are still required.


## Native image-stage batch 31 — six NodeVideo-compatible effects

Added native CPU implementations for NV Gaussian Blur, Luma Key, RGB Radial, Vignette, Depth Generator and Luma Fade, plus Chinese parameter controls, AM catalog definitions and SkSL previews, distinct cover transforms, Ae browser mappings, build assets and CI assertions. Three of these preserve documented host limitations: Gaussian Blur uses a local Gaussian kernel rather than NodeVideo's external runtime kernel; RGB Radial approximates the unavailable previous-frame buffer; Vignette omits optional external inner-mask input. Source-level totals after this batch are 131 unique Ae native registrations, 134 AM importer definitions, 132 unique cover renderers, 131 Ae browser mappings and 134 build cfg registrations.


## Native image-stage batch 32 — six more NodeVideo effects

Added NodeVideo Channel Invert, Stylize Invert, Find Edges, Emboss, Tint and Noise Grain, reusing native CPU processing where appropriate and adding Chinese controls, AM catalog definitions, SkSL previews, unique reference-photo cover transforms, Ae browser mappings, build assets and CI assertions. Current source-level totals are 137 unique native registrations, 140 AM importer definitions, 138 unique cover renderers, 137 Ae browser mappings and 140 build cfg registrations. These NV effects omit the optional external inner-mask texture path in the decompiled host shader where noted by the importer description.


## Native image-stage batch 33 — six more NodeVideo stylize effects

Added NodeVideo Channel Soften, Chroma Key, Circulate, Mosaic, LED and Hexagon with native CPU renderers, Chinese parameter controls, AM EffectCatalog entries, SkSL previews, distinct cover transforms, Ae browser mappings, build assets and CI checks. The audited source-level totals are 143 unique native registrations, 146 AM importer definitions, 144 unique cover renderers, 143 Ae browser mappings and 146 build cfg registrations. These are still subject to pending CI and device tests.


## Integration update — 2026-12-13 (fourth batch)

Source-level totals on the audit branch after the fourth batch:
- 192 unique Ae native effect registrations.
- 194 AM EffectCatalog entries.
- 192 unique generated effect-cover transforms.
- 192 Ae effect-browser cover mappings.
- 194 build-time cover cfg entries.

The fourth batch adds 14 XML-backed AE image-stage effects: Alpha Add, Brightness & Contrast, Shift Channels, Threshold, Simple Choker, Spherize, Spill Suppressor, Solid Composite, Sharpen, Ripple, Polar Coordinates, Motion Tile, Mirror, and Venetian Blinds.

Each effect is registered in the Ae native CPU renderer and AM EffectCatalog, receives localized controls and a distinct cover transform using the shared reference image input, and is connected to Ae's cover lookup and Cargo resource cfg. CI assertions were extended for the effect IDs and imported AM resources.

Implementation caveats:
- Several spatial operations use nearest-neighbour sampling in the CPU fallback; exact interpolation parity with their source shader still requires frame comparisons.
- The AM SkSL preview for some effects is a separately authored compatible implementation and may not be pixel-identical to the source Nova/AE shader.
- Simple Choker and Venetian Blinds operate on the Alpha channel; they must be evaluated over a compositing background to judge the visible result correctly.
- Threshold, brightness/contrast, and channel shift controls are stored in the parameter schema; renderers must read the live parameter values, not fixed defaults.
- The 192 / 194 counts are unique source registrations and generated metadata/assets, not device-verified runtime effects.

The source archive still contains 1,997 XML definitions. Multi-pass pipelines, auxiliary inputs, host-managed geometry/particles, 3D stages, and JavaScript effects remain a separate compatibility track. The PR is still a draft until CI, Android packaging, and device rendering tests pass.



## High-priority 3D and stylize follow-up — 2026-12-13

The next implementation priority is advanced 3D and visually distinctive stylize effects rather than ordinary filters.

### 3D

- **BCC 3D Image Shatter** remains a clean-room compatibility implementation. Its native effect ID is nova.effect.bcc3dimageshatter, placed in the 三维 category and routed to the existing perspective polygon-shatter simulation (ec.sim.shatter) through sim2::bcc_image_shatter. This does not bundle Boris FX binaries or claim pixel-identical BCC parity.
- **3D City** uses com.alightcreative.effects.city_sdf. Its dedicated renderer now lives in vendor/effectcraft/crates/effects/src/city_sdf.rs; the earlier duplicate prototype was removed from nova_native.rs, so only one effect registration remains. The new SDF scene has camera X/Y/Z, yaw/pitch, automatic 360° rotation, building density/height, night-window brightness, quality levels, and a source-layer billboard placed in the scene. The renderer is CPU-backed and is deliberately not listed as a GPU kernel. It remains in TIME_DEPENDENT so playback does not reuse stale frames.
- The repository already has reusable polygon shatter / Card Dance 3D piece simulation and mesh extrusion primitives. Full arbitrary OBJ/GLB scene authoring is a separate capability and is not implied by these effects.

### Stylize

Three archive-backed single-pass image effects have been added to the Ae native CPU catalogue and AM native EffectCatalog:

- **银河星云 / Galaxy** (nova.effect.ultramotion.galaxy): animated spiral arms, core glow, swirl and colour blending.
- **霓虹网格 / Neon Grid** (nova.effect.ultramotion.neon_grid): animated perspective grid with density, line width, speed and colour.
- **霓虹轮廓 / Neon Edges** (nova.effect.ultramotion.neonedges): eight-neighbour Sobel edge detection, separate inner/outer glow colours, sensitivity, thickness and dark-background mode.

All three have individual Chinese controls, separate effect IDs, matching AM SkSL preview definitions, and their own reference-photo cover transforms and Ae browser resource mappings. Existing effects such as CapCut Electricity, Cyberpunk, Comic, Halftone and the BCC-style glitch/blur effects are reused rather than duplicated.

### Deferred host-stage effects

- **Datamosh Pro** remains archive-special-stage-pending: its shader contract needs previous-frame data, residual/motion inputs and temporal scheduling. It must not be presented as a simple single-frame filter.
- Other multi-pass glow, 3D extrusion, optical-flare, particle and auxiliary-texture effects remain gated on their required host stages. The archive's pass-through shader is not a runnable implementation.

### Current source branch and verification boundary

These changes are on ae/nova-effects-audit and are part of draft PR #95. Relative to the previously recorded audit-branch totals, the three new stylize effects add three Ae native registrations and three AM catalogue definitions. The City implementation is a replacement under its existing ID, not a second registration. The City plus three stylize effects add four cover transforms, four browser mappings and four build-time cover registrations. The AM importer self-test now expects 183 Nova definitions and the cover-generation workflow expects 183 generated image covers.

The latest GitHub Actions validation runs are queued/pending; previous runs for older commits were cancelled by the workflow's concurrency rule. No passing CI, APK, or Android device verification is claimed yet. The PR remains a draft and is not merged. Actual cover assets using the private dog reference depend on the configured Actions secret; synthetic fixtures in the workflow are test-only.

### BCC 3D Image Shatter motion and lighting regression — 2026-12-13

- The native adapter now preserves the sign of the selected automation mode. Fast/normal/slow reverse settings invert the fragment force rather than being reduced to their absolute values.
- The velocity mode maps to inward/outward, clockwise/counter-clockwise, and stationary motion choices; rotation-axis selection maps to the native shatter tumble-axis controls.
- BCC light angle is mapped into the native 3D light position. Light intensity, colour, ambient, diffuse and specular controls are now mapped into the native material/lighting parameters.
- BCC's scene-camera/light dependency is declared in READS_COMP_SCENE; animated shatter remains TIME_DEPENDENT.
- Added sim2::tests::bcc_image_shatter_forward_and_reverse_modes_change_fragment_motion to assert that both modes visibly change pixels, produce finite output, and do not collapse into the same result.
- The targeted test is added to the Nova validation workflow. It remains pending until GitHub Actions reports success.

## Effect cover browser integration expansion — 2026-12-13

The cover manifest currently contains 183 unique effect IDs and 183 PNG files. The Ae integration previously had a fixed 16-entry browser lookup/build-cfg list, which did not surface every generated image. This has been replaced by manifest-driven code generation:

- The integration script validates the manifest, rejects duplicate filenames/unsafe paths, and verifies that every PNG exists.
- It emits one `include_bytes!` lookup arm per effect ID and one build-script cfg/file entry per cover.
- The validation workflow copies the complete manifest/PNG set into its temporary engine checkout and asserts that browser mappings and build cfg entries exactly match the manifest count.
- The main Android build now validates every generated cover file, rather than checking only the first eleven legacy files.

The current expected cover count is 183. This is a source/build integration gate; it becomes APK-verified only after a successful Android build and final APK inspection.


## Priority effects continuation — 2026-12-13

The next native batch adds four executable source implementations on the ae/nova-effects-audit branch. These are source-level ports/clean-room host renderers, not claims of pixel-identical parity with third-party products:

- `com.alightcreative.effects.3d_point_cloud` — **3D 点云（高斯泼溅）**. Bounded 80×80 maximum sample grid, luminance-to-depth conversion, three-axis rotation, perspective projection and Gaussian splatting. Eleven localized controls cover particle density/size, depth, intensity, position and rotation. An individual generated preview-cover mapping is included.
- `nova.effect.crystallize` — **水晶拼贴**. Voronoi-cell resampling, irregularity and optional edge color.
- `nova.effect.dotmatrix` — **LED 点阵屏**. LED-grid sampling, RGB subpixel layout, lamp spacing/glow and panel color.
- `nova.effect.crt` — **CRT 复古显像管**. Curved screen coordinates, RGB bleed, scanlines, time-based flicker and vignette. It is declared time-dependent so the frame cache cannot freeze its flicker.
- The three stylization effects are added to the AM EffectCatalog importer as native SkSL definitions, with dedicated dog-reference WebP cover files and localized controls. The point-cloud effect is currently Ae-only; AM 3D geometry integration remains a separate task.

The native Ae registry, external Android integration script, cover generator and AM importer have been updated together. The integration script checks for the new renderer functions before copying/registering them. The cover generator produces distinct effect previews from the configured reference photo; it does not use or redistribute the archive's raw thumbnails.

**Status remains pending validation.** These additions must pass Rust tests, SkSL validation, cover-generator self-tests and the PR workflows, followed by preview/export checks on Android devices. The PR is still a draft. Do not mark the effects as `ported-and-device-tested` until those gates pass. BCC 3D Image Shatter remains a clean-room renderer adapter over EffectCraft's existing 3D polygon shatter simulation; 3D City remains the separate bounded CPU SDF renderer. Neither is asserted to be an exact copy of proprietary plug-in internals.


## Native 3D continuation — Vox Pattern, Voxel Sorter and Card Dance (2026-12-13)

Re-opened the supplied `Nova效果库-完整提取.zip` and inspected the original XML and fragment shader contracts for `nova.effect.voxpattern` and `nova.effect.voxelsorter`. Both are actual 3D effects with source shaders and parameter metadata, not catalogue-only entries. Added `vendor/effectcraft/crates/effects/src/vox_advanced.rs` with two bounded CPU renderers:

- `nova.effect.voxpattern` — **Vox Pattern（三维网格）**. Implements the five source shape modes (lines, 3-axis grid, dots, crosses, cubes), perspective rays, XYZ grid rotation/scale/offset, spatial depth and fade, deterministic per-cell random controls, crop planes and optional original-image compositing. Its Ae parameter definition contains 40 localized controls. Traversal is capped at 64 grid cells per ray, and preview pixels are reduced to a 55,000-pixel internal budget before upscaling.
- `nova.effect.voxelsorter` — **Voxel Sorter（三维体素）**. Implements brightness/alpha-driven voxel columns, invert depth, skirt/surface/points fill modes, voxel size, depth amplitude, world transform, bevel lighting, saturation and alpha depth falloff. It uses a 2D grid DDA traversal through the voxel field and the same 55,000-pixel internal preview cap. The port follows the supplied XML/GLSL behavior, but is not claimed to be pixel-identical to the third-party plug-in.

Card Dance already existed as `ec.sim.carddance` using EffectCraft's 3D textured-polygon piece renderer (`PiecePlan`, perspective projection, gradient-driven transforms, back layer and lighting/material controls). Rather than duplicating that renderer, it is now classified under the Chinese `三维` category, its visible controls and selector options are localized, and it receives an individual generated effect-browser cover (`nova-effect-card-dance.png`).

The two new effect IDs are registered in the core effect registry. The external integration script now copies and validates `vox_advanced.rs` alongside the existing native modules. The cover generator produces distinct Vox Pattern, Voxel Sorter and Card Dance previews; the Nova renderer workflow now expects 190 cover mappings and runs the new Rust tests.

**Validation state: pending.** The current GitHub Actions run must pass the cover generator self-test, archive-source integration checks, Rust tests for both new renderers and Card Dance, effect-registry consistency and effect-browser compilation. None of these effects is yet marked `ported-and-device-tested`; Android preview and export checks remain outstanding.


## Stylization batch — ASCII Art, Pointillism, Hexagons, Hologram and six further looks (2026-12-13)

Added four archive-defined stylizers to the Ae CPU registry and AbsentMotion's native SkSL EffectCatalog: `nova.effect.ascii-art` (quantized density marks with ink/background colours), `nova.effect.pointillism` (luminance-driven coloured dots over adjustable paper), `nova.effect.hexagons` (rotated two-grid hexagonal mosaic with optional edges), and `nova.effect.hologram` (cyan luminance projection with animated scanlines, frame flicker, interference bands and Sobel edge glow). Each has independent Chinese controls and a generated cover.

A second six-effect style batch now adds `nova.effect.neon-outline` (Sobel neon tubes and halo), `nova.effect.cross-hatch` (four-direction luminance-gated pencil hatching), `nova.effect.oil-paint` (four-quadrant Kuwahara variance selection), `nova.effect.glitch` (time-quantized horizontal tearing and RGB separation), `nova.effect.pixelate` (square/circle/diamond tile modes and spacing), and `nova.effect.posterize` (per-channel or luma-preserving colour quantization). These have unique localized controls, independent Ae renderers, native AM SkSL entries and separate browser covers. `nova.effect.hologram` and `nova.effect.glitch` are declared time-dependent so layer caching cannot freeze their animation.

The AM importer count is now 196 native Nova image effects (including the preceding 190); the Ae cover manifest validation expects 200 unique cover entries. The workflow now exercises the combined native stylizer test suite, cover generator self-tests, AM importer and indexed thumbnail checks. These numbers refer only to this importer's distinct AM records and the generated Ae cover manifest, not to all 1,997 archive effects.

**Validation state: pending CI and mobile integration.** All new renderers remain unverified on an Android APK/device and must not be described as fully device-tested until the build, preview, timeline playback and export gates pass.


## Additional 3D and stylization batch — Star Tunnel and 8 Ultra Motion effects (2026-12-13)

Added an archive-driven 3D Star Tunnel renderer under the original ID `com.alightcreative.effects.star_tunnel_camera`. The renderer calculates the angular 121-segment particle tunnel, randomized radial placement and ring repetition, per-particle colour assignment, camera XY/Z offsets, camera Euler rotation, system Euler rotation and animated system rotation speed. Auto motion-blur controls particle trail length from forward and rotation speed, with a manual trail override. The 23 visible controls are localized. The effect returns transparent RGBA star intensity as in the fragment source and is marked time-dependent.

Added eight more image-stage effects to both Ae and native AM SkSL: Low Poly Triangulate, Ultra Motion Oil Painting, Bayer Ordered Dither, Halftone Plus, Cartoon Outline, Pixel Sort Glitch, VHS Scanline and Starfield. Each has a dedicated Ae CPU renderer, unique Chinese parameter controls, a per-effect cover and a native AM shader entry. VHS and Starfield have time-dependent cache invalidation; Star Tunnel is separately marked time-dependent. This raises the AM archive importer to 209 effect entries and the Ae cover manifest expectation to 213 entries. Counts are importer and cover mappings only, not a claim that the full 1,997 XML archive is complete.

**Validation state: pending.** GitHub Actions must still complete source integration, cover self-tests, AM shader importer checks, thumbnail existence checks and Rust render tests. Android preview, playback and export/device tests have not yet been marked complete.


## Native 3D SDF primitive family (2026-12-13)

Added a shared clean-room signed-distance-field renderer in `vendor/effectcraft/crates/effects/src/sdf3d.rs` and registered 15 individual, separately parameterized 3D primitive effects: Box, Octahedron, Torus, Cylinder, Hex Prism, Tri Prism, Hollow Box, Ellipsoid, Star Polyhedron, Pyramid, Plus, Star Prism, Ring and two Heart variants. Each effect uses the same localized controls for world position, XYZ rotation, camera scale, smoothing, display/shading mode, light/material controls and texture transform; shape-specific controls remain independent. Rendering uses a bounded ray marcher, a finite-difference normal estimate, source-texture projection and a low-resolution preview budget before upscaling. This is a source-contract port, not a claim of binary or pixel-identical parity with any proprietary renderer.

The AM importer now generates matching per-shape SkSL records from the same shared SDF function template, while the cover generator builds a distinct geometric thumbnail for each of the 15 shapes. The integration script copies and checks the shared renderer and registers its specs into the pinned engine checkout. The validation workflow is configured for 223 AM effect records, 227 cover mappings and dedicated SDF renderer tests, in addition to the previous Vox Pattern, Voxel Sorter, stylization and Card Dance tests.

**Validation state: pending CI and mobile runtime.** The effect family must pass Python importer/self-tests, cover rendering, Rust unit tests, engine checkout integration and effect-browser build. Device playback and video export remain unverified. These 15 entries do not imply that all 1,997 XML entries in the archive have been completed.


## Five additional Nova stylizers (2026-12-13)

Added five more per-effect native renderers and matching AM SkSL catalog records: 8×8 Ordered Dither, Vertical Pixel Sort, Holo Matrix II, Dead Pixel and Synthwave. Each has a dedicated Chinese control set and its own effect-browser cover. Holo Matrix II and Synthwave animate from the timeline time input and are included in time-dependent cache invalidation. The native AM importer count is now 228 and the cover manifest validation target is 232. These are individual ports of the corresponding archive effect contracts; they are not represented as exact plugin binaries.

Validation remains pending the current GitHub Actions run and Android preview/playback/export checks.


## 3D City AM renderer entry (2026-12-13)

Added a matching AM EffectCatalog effect `nova-city-3d` for the native Ae 3D City renderer. It uses a bounded ray-marched procedural skyline with per-block building density and height, street width, camera yaw/pitch/height/distance, deterministic city seed, night-window emission, environment lighting, fog and source-image blend. The AM entry has a dedicated skyline cover. The importer target is now 229 catalog records and the cover validation target is 233 mappings.

The Ae `city_sdf.rs` renderer was already present and remains copied into the pinned engine checkout by the native integration script; this addition makes the 3D City effect visible in the AM catalog too. Shader compilation and runtime validation remain subject to the workflow.


## BCC 3D Image Shatter in AM (2026-12-13)

Added a matching AM catalog effect `nova-bcc-3d-image-shatter`, with Chinese controls for fragment grid density, 3D scatter/depth, rotation, gravity, fragment shape, edge glow, lighting, seed and blend. Its SkSL projects source-image fragments with deterministic cell-based offsets and perspective scaling; the Ae path continues to use the native 3D `PiecePlan`/polygon-shatter renderer adapter. Both use a dedicated BCC 3D Image Shatter cover. The AM importer target is now 230 records; the 3D cover count remains 233 because the BCC cover was added in the previous cover batch.

This is a clean-room renderer/adapter for the described effect behavior, not a copy of a proprietary BCC binary. Runtime shader and Android playback tests remain required.


## Card Dance in AM (2026-12-13)

Added an AM-native `nova-card-dance-3d` shader effect that partitions the source into a controllable row/column card grid, samples each card's brightness driver, applies XYZ rotation and position/depth offsets, perspective scaling, back-face tint, edge glow and original-frame blend. It uses its own localized controls while reusing the existing individual Card Dance cover. The previously added Ae Card Dance source remains the full native 3D polygon `PiecePlan` renderer with source-gradient layers and lighting/material support. The AM importer target is now 231 records; cover mappings remain at 233.

Shader validation is still required before this entry can be marked runtime-tested.


## Archive duplicate-name preservation rule (2026-12-14)

The Nova source catalogue contains 1,997 XML entries with 1,997 distinct immutable effect IDs. Display-name duplication is expected and must never be used as an exclusion criterion: the catalogue has 71 repeated Portuguese/display-name groups (112 additional rows beyond one-per-name), and 23 repeated English-name groups (24 additional rows). Examples confirmed directly from the archive include three separate Aurora IDs and three separate Sharpen IDs; other examples include the AE/AM/base variants of Checkerboard, Extract, Mosaic, Motion Tile and related effects.

The AM importer now indexes, writes JSON definitions and generates WebP thumbnails by immutable source ID. It rejects duplicate IDs, but deliberately does not collapse records by display name, alias, shader similarity, category or visual resemblance. Its self-test creates the actual repeated Aurora and Sharpen source-ID groups and asserts every separate JSON definition, index row and thumbnail survives. Shared low-level code may be reused when technically appropriate, but each source effect remains a separate browser item with its own original ID, cover and parameter mapping.
