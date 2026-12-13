# Nova Effect Library — Porting Audit (2026-12-13)

## Scope and evidence
Audited the Library archive `Nova效果库-完整提取.zip` (10,657,959 bytes; 4,463 ZIP entries). Its own README/catalogue reports 1,997 effects, 17,359 parameter definitions, 174 presets, 210 thumbnails and 34 categories. Parsing `effects_catalog.json` confirms 1,997 rows:
- GLSL: 1,881
- JavaScript: 103
- no standalone implementation: 13

These are catalogue/archive claims, not proof that every effect is independently runnable or legally redistributable. The archive's `LICENSE` is an MIT notice for “ArtCraft Team and the EffectCraft contributors”; it does not by itself clear third-party algorithms, trademarks, assets, or decompiled upstream material. Keep provenance and permission review per effect.

## Runtime compatibility gates
The archive's own `docs/01-效果开发规范.md` and `docs/02-移植到Android.md` describe a GLSL ES 3.00 contract with XML-defined controls/uniforms, multipass FBO rendering and special stages. It explicitly identifies non-image stages that need host implementations (e.g. `bccshatter`, `aeshatter`, `shatter3d`, `extrude3d`, `element3d`, `mblooks`, particles and optical flares). 665 entries are reported as using an Alight Motion GLSL dialect and need the compatibility shim tested on target GPUs. JS entries require a separate, sandboxed runtime and must not be falsely marked as GLSL effects.

Before packaging any shader, run XML/schema validation, GLSL ES compile/link tests, uniform binding tests, alpha/orientation tests, multipass/FBO tests, temporal-state tests, and performance tests on GLES 3 devices. Unsupported special stages must be marked unavailable until implemented.

## Priority mapping

| Catalogue effect family | Existing archive implementation | External implementation / strategy | Current disposition |
|---|---|---|---|
| BCC 3D Image Shatter / Shatter | `bcc-3d-image-shatter.xml`, stage `bccshatter`; special CPU geometry stage | Build an independent Voronoi-cell mesh pipeline; evaluate JCash/voronoi (MIT) for cell generation and Bullet3 (zlib) for rigid-body motion. Do not copy Boris FX code or claim BCC equivalence. | Host geometry stage required; not yet ported |
| Extrude 3D | `extrude3d.xml`, stage `extrude3d` | Independent mesh extrusion + GLES renderer; reuse permissively licensed geometry/math components only after license and Android build audit. | Host geometry stage required |
| Grid Builder | `grid-builder.xml`, 45 params | Implement from documented grid/tile primitives or source a permissively licensed geometry/shader implementation; validate all 45 controls. | Shader/stage audit required |
| Datamosh | `datamosh.xml`; Datamosh Pro `datamosh-pro.xml` | Evaluate public-domain CShade datamosh shader for a realtime approximation; true codec-level P-frame/IDR manipulation is a separate offline render path and must not be represented as a simple pixel shader. | Two distinct implementations required |
| Common image filters / blur / color / distort | GLSL entries, mostly `image` stage | GPUPixel (Apache-2.0, C++11/OpenGL ES/Android) is a candidate source for compatible primitives; map one-to-one only after checking its actual filter list and shader behavior. | Candidate; not yet integrated |
| Magic Bullet Looks | 39 `mblooks` stage entries | Treat as a multi-pass color pipeline; implement independent grading primitives/LUT support. Do not copy proprietary Looks algorithms or assets. | Dedicated pipeline required |
| Sapphire family | 66 catalogue entries | Match each item to independent open implementations or author fresh GLSL; no blanket claim that one library supplies all Sapphire effects. | Per-effect audit required |
| JS effects | 103 scripts | Separate sandboxed JS compatibility runtime with explicit API allowlist, deterministic time, resource limits and test fixtures. | Not supported by GLSL path |

## External candidates to review
- GPUPixel: https://github.com/pixpark/gpupixel — Apache-2.0; C++11 and OpenGL/ES with Android support. Candidate for common image/video filter primitives, not a drop-in for Nova XML effects.
- JCash/voronoi: https://github.com/JCash/voronoi — candidate MIT Voronoi tessellation library for an independently implemented shatter stage; verify the exact upstream LICENSE at the pinned revision before vendoring.
- Bullet3: https://github.com/bulletphysics/bullet3 — candidate zlib-licensed C++ physics engine for fragment motion; verify exact license and Android build configuration before vendoring.
- CShade datamosh shader: https://github.com/papadanku/CShade/blob/main/shaders/kDatamosh.fx — source header states public-domain dedication; audit its full source and dependencies before adapting.
- gyomh/shatter-it: https://github.com/gyomh/shatter-it — GPLv3 Blender add-on; research reference only unless the project is prepared to satisfy GPL obligations. Not suitable for copying into a differently licensed proprietary-compatible app by default.

## Implementation order
1. Establish an effect manifest with per-item provenance, license, implementation type, stage, parameters and status.
2. Implement/test generic GLES3 XML → EffectSpec → uniform/multipass runner for ordinary `image` stage effects.
3. Add common filters from reviewed permissive sources and validate on Android GLES3.
4. Implement independent 3D Shatter stage (Voronoi geometry + optional Bullet physics), then Extrude 3D and Grid Builder.
5. Implement temporal/video-stage effects (Datamosh, motion/optical-flow) separately from still-image shaders.
6. Implement special stages and JS runtime only after their APIs are specified and tested.

## Status
This commit is an audit/porting plan only. No Nova effect has been integrated into the APK by this document. Do not advertise catalogue entries as executable until the renderer, parameter controls, export path and device tests pass.
