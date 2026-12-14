# Ae Effect Bundle API v2

## Scope

This change adds a versioned metadata contract beside the existing EffectCraft plug-in API v1. API v1 and its 256 WASM render slots remain unchanged. V2 describes an effect independently from the renderer that must execute it, so importing a catalog cannot silently turn a JavaScript controller, GLSL shader, or native geometry stage into a fake CPU shader.

The Rust model lives at `vendor/effectcraft/crates/effects/src/effect_bundle.rs`. The archive adapter source is stored as `.github/scripts/import_nova_effect_bundle.py.gz.b64`; the validation workflow restores the readable Python file before testing. To restore it locally, run `base64 --decode .github/scripts/import_nova_effect_bundle.py.gz.b64 | gzip --decompress > .github/scripts/import_nova_effect_bundle.py`.

## Runtime model

Each manifest contains:

- a stable effect ID, localized names, category, stage, descriptions, per-effect license provenance, notices, and review flags;
- typed parameters with unique stable IDs and unique visible labels, source defaults, safe normalized defaults, ranges, choices (including explicit choice values), dynamic choices, groups, and texture links;
- texture inputs and separately declared assets, including fragment shaders, JS controllers, textures, LUTs, models, thumbnails, and data files;
- a renderer route: `glsl`, `native_stage`, or `controller_only`;
- a separate optional controller route. JavaScript is metadata-only until a sandboxed JS VM is implemented and explicitly enabled;
- GLSL shader groups and ordered pass chains, with intermediate targets and per-pass resolution scale. The pass ceiling is 128 so the 77-pass Dark CC chain is represented without truncation;
- explicit runtime capability requirements such as GLES 3.1, CPU geometry, 3D scenes, frame history, audio input, and persistent state.

The adapter reads the ZIP without extracting its paths or executing JavaScript. ZIP entries are only referenced after safe-path and asset-existence checks. Parameter names are made unique within each effect; the visible name is not used as the stored parameter ID.

## Current archive inventory

The supplied Nova archive converts into 1,997 effect manifests: 1,862 GLSL renderer routes, 122 native-stage routes, and 13 controller-only entries. It contains 103 JavaScript controller references, 17,365 XML parameter nodes, 3,753 texture inputs, 174 presets, 68 hints, and 367 GLSL multi-pass effects. The CSV inventory reports 17,359 parameters; six extra XML nodes are retained because they are present in the effect definitions as custom controls. There are 209 distinct thumbnail files and 264 effect entries reference a thumbnail.

These are catalog/import counts, not a claim that all effects already render in the Ae editor. The schema and importer are the first integration layer; actual shader compilation, controller sandboxing, and native stage execution remain runtime work.

A static source-signature scan of the supplied ZIP (not a compiler result) found 665 shaders declaring the Alight Motion `acLayerToScreen` mat4 built-in, 1,879 shader files referencing `acScreenNorm`, and 193 files using the `.texture` sampler wrapper (447 occurrences). These counts explain why matrix, coordinate-varying, and sampler-wrapper compatibility must be validated before declaring the AM subset batch-ready.

## Important routing examples

- **3D City** is cataloged as a GLSL image effect using its ray-marched fragment shader. Its `acLayerToScreen` matrix uniform and Alight Motion `.texture` sampler wrapper are now supported by the shader bridge, but its `envTex` cubemap is an external image asset and remains blocked until binary texture assets are decoded, uploaded, and bound by the GPU host.
- **BCC 3D Image Shatter** is explicitly routed to the `bccshatter` native stage and carries `native_renderer_required`. Its metadata does not claim that its placeholder/compatibility shader implements the 3D shatter algorithm. It also carries `third_party_algorithm_rights_review`; the archive-level MIT declaration is not treated as sufficient proof that every named third-party recreation is safe to redistribute.

## Validation

The Python unit tests cover GLSL multi-pass import, independent JavaScript controller metadata, native-stage routing, duplicate-label normalization, safe ZIP asset paths, and typed numeric parsing. The Rust unit tests cover manifest validation, duplicate IDs and labels, asset path safety, pass ordering, acceptance of 77-pass chains, JSON round-tripping, JS capability requirements, and native geometry routing.

## Runtime texture source bindings

The GPU compositor resolves host-owned texture inputs only when the manifest names a supported source. In addition to `content`, prior-pass `buffer`, `backdrop`, and `history`, the layer host accepts explicit project-layer references:

- `layer:<id>`: read the referenced layer's source pixels at the current composition time.
- `layer_masks:<id>`: read the referenced layer with masks and effects at the current composition time.

Here `<id>` is the decimal project layer ID (not a display name or array index). Missing layers, recursive references, malformed IDs, unavailable host data, and texture assets that have not been loaded are rejected; the renderer does not substitute the current layer. Layer inputs are uploaded once per effect invocation and retained across all passes that sample them. The layer host's recursion-depth guard remains authoritative.

- `audio_spectrum:<id>`: read 512 stereo frames at 22.05 kHz from the referenced audio footage using the effect layer's time domain, then upload a 256×2 linear-magnitude spectrum texture (left/right channel rows; red channel contains normalized magnitude). The manifest must declare `audio_spectrum` capability. A radix-2 FFT computes each channel in O(N log N). Missing audio, invalid IDs, and unavailable samples fail closed. This is a fixed-window FFT bridge; configurable FFT sizes, persistent history/state textures, and Android device validation remain separate work.

## Alight Motion matrix and sampler compatibility

The GLSL bridge now recognizes the Alight Motion `textureName.texture` sampler wrapper and rewrites it to the separate texture/sampler pair required by wgpu. It also rewrites `getTexSize(textureName.size)` to a real GPU texture-size query and treats `getTexSize(acScreenSize)` as the supplied render-target size. The Alight Motion `uniform vec2 acScreenNorm` declaration is converted to the fullscreen fragment UV input at location 0; `acLayerSize` and layer-local pixel-center `acLayerCenter` are host uniforms. The GPU uniform reflector accepts scalar/vector fields and mat2/mat3/mat4 fields with WGSL column alignment. The `acLayerToScreen` mat4 built-in is supplied from the renderer's effect-space-to-composition-pixel transform (identity for adjustment-layer comp-below space). This addresses shared blockers in the 665 Alight Motion-dialect shaders in the supplied archive; it does not by itself prove all 665 compile or render.

## Audio time-domain bridge

The effect host exposes audio reads in two explicit time domains: the existing composition-time API and `audio_at_layer_time`, which accepts the running effect's layer time. The compositor maps the effect layer time through its own stretch/offset into composition time, then maps composition time into the referenced footage layer. This prevents audio windows from drifting when either layer is trimmed, stretched, or offset. API-v2 audio-spectrum textures use a fixed 512-frame stereo radix-2 FFT window and are bound as host-owned GPU textures; persistent state textures remain unimplemented.

## Raw archive texture-source inventory

The supplied ZIP contains 3,744 texture declarations across its 1,997 effects (an effect may declare multiple inputs). A raw XML scan counted: `content` 2,263; `buffer` 1,145; `layer` 80; `image` 78; `comp` 67; `history` 54; `backdrop` 24; `state` 21; `spectrum` 3; `audio` 3; `video` 2; and one each of `waveform`, `mask`, `original`, and `camada`. These are source-tag counts, not unique effects or runtime-ready counts. The current host supports content, prior-pass buffers, backdrop, history, explicit layer IDs/masks, and explicit audio-spectrum layer IDs. Generic selectable `layer`, stateful targets, packaged image/video assets, composition-audio spectrum/waveform formats, and the remaining legacy aliases need explicit resolvers before those inputs are classified as runnable.

## Batch archive preparation and shader validation

The batch-import workflow now copies only asset paths declared by validated manifests, rejects traversal/symlink/oversized entries, and does not package assets for effects carrying rights/security review flags. It then runs the Rust validate_nova_bundle example over the entire imported catalog. The report separates prepared manifests, GLSL/WGSL-compiled passes, source-compatible image-stage candidates, missing assets, shader failures, and effects blocked by unsupported stages/controllers/texture sources.

A compiled shader is not a rendered effect. The batch report does not verify correct pixels, frame-to-frame state, export parity, or Android device execution. The new matrix and sampler compatibility work is covered by targeted fixtures, but only a real 1,997-effect batch run can establish how many of the 665 Alight Motion-dialect shaders compile and pass the live resource/uniform binding reflection. External image assets (including 3D City's cubemap), persistent state textures, JavaScript VM execution, native 3D stages, and Android device validation remain separate gates. Effects with rights/security review flags remain excluded from packaged assets and runtime candidate counts until separately cleared.
