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
