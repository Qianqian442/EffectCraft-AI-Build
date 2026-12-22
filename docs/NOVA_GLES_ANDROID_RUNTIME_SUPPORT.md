# Nova GLES Android runtime support boundary

This document describes the **actual Android GLES contract** enforced by
\`tools/test_nova_scaled_multipass_batch.py\`. A source ID in the 1,991-entry
catalogue is not automatically a runnable effect.

## Current validated batch

The current structural batch contains 31 candidate effects:

- 18 single-pass effects with compatible content samplers and parameter uniforms.
- 8 effects with fixed-size auxiliary textures whose dimensions, filters and precision are explicitly validated.
- 5 multi-pass effects with scaled intermediate textures, pass targets, uniform declarations and mobile allocation limits accepted by the GLES adapter.

The multi-pass adapter is limited to 16 passes and a 128 MiB worst-case texture allocation budget. The runtime validates each actual allocation before creating framebuffer textures. Passing this structural test is not a substitute for the Android GLES shader compilation and final APK build gates.

## Explicitly blocked extension candidates

The following source effects stay in the catalogue but are not registered as runnable by the current GLES path:

| Effect | Missing runtime contract |
|---|---|
| Datamosh Pro | Previous-frame history, audio texture, persistent state textures, external layer textures, and \`acStateFresh\` |
| God Rays | User-selected occlusion-layer texture |
| Heat Distortion | External layer-mask texture |
| Layer Styles | Backdrop input and conditional pattern-layer textures |
| Auto Paint | External layer-mask texture |
| Edge Rays | File-backed lookup tables plus background and matte layer textures |
| Film Damage | File-backed atlas and stamp textures |
| Psycho Blobs | File-backed lookup atlas and persistent cached state |
| Texture Flux | File-backed lookup atlas |
| Texture Plasma | File-backed atlas, persistent cached state, and packed intermediate formats |

Other blocked examples include Add Grain (margin padding and layer-mask input), BCC Cross Glitch (file-backed pattern and fixed auxiliary resources), Ambient Occlusion (depth-map layer input and catalogue-disabled source), and PEDG (29 passes, exceeding the 16-pass limit).

These are not rejected because the effects are visually uninteresting; they require renderer capabilities not yet implemented in this path. The validator asserts that they remain blocked until the corresponding texture source, cache, padding, asset, or history contracts exist.

## Scope of the counts

- 1,991 source IDs are catalogued.
- 31 effects in the current structural batch are admitted by the GLES contract.
- The remaining catalogue rows may be metadata-only, single-pass candidates rejected by shader/uniform checks, special-stage effects, external-resource effects, or effects awaiting their own native adapter.
- AM and CapCraft use their own importers and renderer contracts. This GLES scope must not be used as their runnable-effect count.
