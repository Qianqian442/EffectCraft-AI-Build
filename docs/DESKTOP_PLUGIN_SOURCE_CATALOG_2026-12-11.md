# Desktop plug-in source catalog and porting plan

Updated: 2026-12-11

## Scope and counting rule

Ae's plug-in manager represents **desktop software plug-ins**, not mobile filters or phone-only visual effects. Different desktop hosts use different extension systems. There is no single binary format that can run every program's plug-ins, so each family needs a specific host adapter and API implementation. CPU translation (Box64/Wine/FEX/QEMU) alone does not supply the plug-in host API.

The manager shows one number only: the count of verified built-in desktop plug-in compatibility modules currently loaded by Ae. It does not show a second count for mobile effects or source inventory. A discovered or downloaded package is not counted until it passes provenance/license review, ABI coverage, parameter and keyframe round-trip, preview and final render, cancellation, stability, and Android ARM64 tests.

## Desktop plug-in sites and source collections

| Source | Desktop hosts / content | Reuse status | Ae route |
|---|---|---|---|
| [Adobe Exchange](https://exchange.adobe.com/apps/browse/cc?listingType=plugins&product=All) | Adobe app extensions, including After Effects and Premiere listings | Marketplace metadata and vendor packages; a listing is not a source-code license | Inventory AE/PR extensions separately; port only open source or properly licensed SDK/vendor source |
| [aescripts + aeplugins](https://aescripts.com/) | After Effects scripts, panels, animation tools and native plug-ins | Mixed commercial/free distribution; inspect each product's license and package type | Prioritize documented JSX scripts and FFX presets; native AEX requires AE SDK host adapter; CEP/UXP need separate runtimes |
| [Video Copilot](https://www.videocopilot.net/products/) | After Effects plug-ins and motion-design products such as Element 3D, Optical Flares and Twitch | Commercial, account/licence controlled; binaries and presets are not redistributable | Use public documentation and behavior as a compatibility target; port only with source/permission or independent implementation |
| [FxFactory](https://fxfactory.com/) | Effects/audio plug-ins for Final Cut Pro, Motion, Premiere, After Effects, Audition, Logic and DaVinci Resolve | Commercial marketplace; current FxFactory distribution is macOS-only and its products remain vendor-licensed | Useful cross-host product inventory; no repackaging. Identify the real host ABI for each extension |
| [OpenFX standard and resources](https://openeffects.org/) | OpenFX host/plugin ABI used by several compositing, VFX and grading applications | The OpenFX standard is BSD-3-Clause; third-party plug-in code has its own license | Implement one OpenFX 1.x host adapter for ARM64 and reuse it across compatible plug-ins |
| [Natron openfx-misc](https://github.com/NatronGitHub/openfx-misc) | C++ OpenFX image effects | Repository declares GPL-2.0 | High-priority source collection; check each dependency and copyleft obligations before integration |
| [Natron openfx-arena](https://github.com/NatronGitHub/openfx-arena) | Additional OpenFX effects and readers, including sketch, oil-paint, wave, swirl, morphology and texture tools | Repository declares GPL-2.0 | Candidate C++ source for OpenFX adapter; reader/writer plug-ins need separate media-I/O integration |
| [Natron Community Plugins](https://github.com/NatronGitHub/natron-plugins) | Natron Python PyPlug/node tools | Per-project terms and dependencies must be checked; Python host APIs are not the OpenFX C ABI | Port node graphs or Python logic to Ae's own scripting/node API; do not treat as OFX binaries |
| [frei0r](https://dyne.org/software/frei0r/) | Portable C/C++ video-effect plug-in API and a large collection of shared video filters | GPL-2.0 collection; evaluate library and per-module dependencies | High-priority C ABI adapter or source-level algorithm port; maintain GPL compliance for distributed builds |
| [G'MIC](https://gmic.eu/) | Image-processing core, G'MIC-Qt plug-ins and OpenFX builds; the site lists 650+ filters | CeCILL family licensing; review the exact component/license and notices | High-value image-effect source. Port algorithms into native ARM64 or sandboxed WASM where the license and API fit |
| [Blender Extensions](https://extensions.blender.org/add-ons/) | Blender add-ons for animation, compositing, geometry, render and sequencer workflows | The official platform is limited to GPL-compliant free/open-source extensions | Reuse algorithms or translate node/geometry workflows; Python Blender add-ons cannot be loaded as-is in Ae |
| [Kdenlive effects / KDE Store](https://docs.kdenlive.org/en/effects_and_filters.html) | Video/audio filter definitions, effect stacks and downloadable templates | Kdenlive documents that filters come from frei0r or FFmpeg/avfilter; KDE Store effect templates are recipes, not a universal native plug-in binary | Import safe filter metadata and effect-stack recipes; implement the underlying frei0r/avfilter operation in Ae |
| [PurzOS OFX collection](https://github.com/purzbeats/purzos-ofx) | Repository describes 64 native OFX effects for Resolve/Natron | GitHub API currently reports no recognized repository license (NOASSERTION) | Quarantined from code reuse until an explicit license/permission is supplied; effect descriptions may guide an independent clean-room implementation |

## Host families to implement

1. **OpenFX 1.x**: C ABI bootstrap (OfxSetHost, OfxGetNumberOfPlugins, OfxGetPlugin), property suites, image-effect suite, parameter suite, clip/image memory, render actions, multithreading, timeline time, pixel formats and color depths. This creates a multi-host route rather than an Adobe-only importer.
2. **Adobe After Effects**: AEX native effect plug-ins, AEGP general plug-ins, AEIO import/export plug-ins, ExtendScript, CEP, UXP and FFX presets are separate families. Do not treat every AEX as a simple image effect.
3. **VST3 / CLAP / LADSPA / LV2 audio plug-ins**: separate DSP and audio-host APIs, transport/time, automation, channel layouts and real-time safety; not part of the OpenFX video renderer.
4. **Blender Python extensions / node groups**: translate selected source algorithms or node graphs; no direct execution of Blender's Python API in Ae.
5. **Kdenlive/MLT and FFmpeg filters**: use the actual filter APIs/libraries or port algorithms; XML effect metadata alone is not an executable effect.

## Porting rules

- Keep the original desktop package untouched in an import archive and record its SHA-256, source URL, vendor, version, host family, CPU/OS target, license and dependencies.
- For open source, preserve license notices and source modifications. For proprietary packages, do not bypass licensing, copy vendor assets, re-host paid binaries, or infer permission from a public download page.
- Convert code, not extensions: a Windows AEX is not a WASM; renaming or wrapping a binary is not a port. A valid WASM port is a new module compiled for Ae's plugin API from permitted source or a clean-room implementation.
- Keep video effects, audio DSP, project/panel automation, file I/O and 3D generators as distinct plug-in families. They require different host callbacks and lifecycle handling.
- Keep source inventory outside the enabled browser. An item becomes visible and countable only after its implementation and real preview/export render are verified.
- Build on Android arm64-v8a first; keep x86 desktop runtime paths separate. Never count guest CPU translation as proof of host ABI compatibility.

## Immediate implementation priority

1. OpenFX host adapter plus source/license audit for Natron openfx-misc and openfx-arena.
2. frei0r adapter / source port with strict GPL dependency tracking.
3. G'MIC core and selected filters, including native ARM64 build feasibility and per-filter license/dependency checks.
4. Adobe scripting and preset imports; then vendor-source or independently licensed AEX-compatible effects.
5. Blender node/geometry extensions and Kdenlive effect-stack templates as translation sources.
6. Separate audio-plugin hosting only after the video plug-in manager and render path are stable.


## First source-backed frei0r batch

Pinned source: [dyne/frei0r](https://github.com/dyne/frei0r/tree/918cfe5e4f31fa142e3588682aa9b52857a1fcb1), commit `918cfe5e4f31fa142e3588682aa9b52857a1fcb1`, GPL-2.0 repository metadata and GPL-2.0-or-later notices in selected upstream files. The project keeps the upstream `COPYING` and selected source files in `vendor/frei0r`.

| Upstream source | Ae plug-in ID | Parameter mapping |
|---|---|---|
| `src/filter/brightness/brightness.c` | `org.effectcraft.frei0r.brightness` | Normalized brightness slider |
| `src/filter/invert0r/invert0r.c` | `org.effectcraft.frei0r.invert0r` | No parameters |
| `src/filter/posterize/posterize.c` | `org.effectcraft.frei0r.posterize` | Normalized level-count slider |
| `src/filter/threshold0r/threshold0r.c` | `org.effectcraft.frei0r.threshold0r` | Normalized threshold slider |
| `src/filter/saturat0r/saturat0r.c` | `org.effectcraft.frei0r.saturat0r` | Normalized saturation slider |
| `src/filter/contrast0r/contrast0r.c` | `org.effectcraft.frei0r.contrast0r` | Normalized contrast slider |

An Ae-authored bridge adapts the frei0r 1.x C entry points and 8-bit RGBA/BGRA frames to EffectCraft API v1 premultiplied RGBA-f32. The C filters are compiled for wasm32-unknown-unknown with a small freestanding support layer; generated modules must have no imports and must export the five EffectCraft ABI functions plus linear memory. The Android launcher installs these modules into the private Plug-ins folder and the original Wasmi loader performs runtime loading.

This is a selected first source port, not a claim that the full frei0r collection, all OpenFX modules, audio plugins or commercial After Effects plugins have been migrated. Mixer/source modules, string parameters and filters that require multi-frame history or spatial halo processing remain excluded until their host behavior is explicitly implemented and tested.
