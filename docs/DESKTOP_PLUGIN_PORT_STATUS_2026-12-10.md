# Ae desktop plug-in port status — 2026-12-10

## Overall status

Desktop plug-ins are NOT all ported. This inventory distinguishes source-level algorithms and compatibility recreations from plugins genuinely integrated into the Android editor and verified on a device. Recognizing/importing a package, listing an effect in the browser, compiling a WASM module, or passing one isolated host test does not equal a full port.

## Product status

| Product | Source work present | Gaps before full acceptance | Status |
|---|---|---|---|
| Trapcode Particular | CPU particle simulation/cache; box, ellipsoid, shell, disk and ring emitters; motion/turbulence, 3D camera/sprites, collision-plane response, secondary particles, lighting and regressions | Arbitrary collision geometry/layer-depth collision, full surface/volume response, multi-stage auxiliary systems, particle shadow receiving, reference comparison, phone performance | Partial compatibility recreation |
| Trapcode Form | Reusable 3D particle/object primitives exist in the engine | Complete grid/object generator, shape combinations, audio-reactive controls, particle-grid touch editing and feature parity | Not fully ported |
| Magic Bullet Looks | Looks-style colour tool with 84 flattened parameters, nine switchable stages, curve/HSL order and film fade render stage | Arbitrary tool ordering, full LUT management, scopes, input/work/output colour management, preset import/export and reference/device tests | Partial compatibility recreation |
| GeoTracker | Pyramidal Lucas–Kanade model-pin tracking, calibrated robust 6-DoF solver, sequence warm-start and editable 3D transform-key baking | Phone model-pin UI, camera calibration, confidence/occlusion correction, render pose verification and device tests | Algorithm partial; workflow incomplete |
| LoopFlow | Dual-mask correspondence, harmonic mesh extension, inverse-map bilinear rendering and forward/reverse/ping-pong timing; tests | Phone masks, correspondence controls, effect registry/commands, timeline preview/export integration | Algorithm partial; workflow incomplete |
| Lockdown | Mask-constrained dense mesh, inverse mesh sampling/rendering and tests | Phone tracking-point editor, mesh correction, surface painting/reprojection and timeline integration | Algorithm partial; workflow incomplete |
| Newton | Rapier 2D bodies, common colliders, forces, damping, friction, restitution, sensors, several joints and transform-key baking | Per-layer settings, polygon colliders, on-canvas joint anchors, saved simulation recipes, re-solve UX, stress/device verification | 2D implementation partial |
| Sapphire-style pack | 11 compatibility WASM modules | Not original Sapphire binaries or the complete original effect catalogue; each effect still needs parameter, preview/export and device parity tests | Compatibility reimplementations only |
| CraftPlugins | 10 MIT-licensed WASM modules | Not desktop-native plug-in parity; must be checked in the Ae Android host | Source modules present; device acceptance separate |
| Advanced mobile effects | 11 independent WASM modules for selected effects/3D primitives, plus particle module | Independent module tests do not establish complete commercial plug-in compatibility or phone performance | Source/test stage |
| RSMB-style blur | Directional blur compatibility implementation | Not complete motion-vector/optical-flow estimation | Limited compatibility effect |
| BIGFILMS | User media/material import route | Paid packs/presets are not bundled; distribution inside Ae requires explicit rights | User-authorized asset import only |

## Desktop extension format status

| Format/runtime | Evidence present | Missing before it can be called supported |
|---|---|---|
| Windows AEX | Intake/inspection, PE metadata and static instruction/IR analysis; early isolated aexlo worker can load one plugin and request CPU-frame render where upstream host supports it | Complete Adobe SDK suites/callbacks, parameter lifecycle, pixel formats, threading, sequence/project/camera/text/mask/composite/AEGP services, device-tested route and reference render for each plugin |
| OpenFX OFX | ABI identified as a future host target | Complete OFX host, suite/context negotiation, image/parameter bridge, process isolation and real render tests |
| ExtendScript JSX | Lexical capability scanner and packaging/intake tools | Executing ExtendScript-compatible runtime and broad AE scripting DOM |
| JSXBIN | File triage only | Compatible bytecode support or vendor source |
| CEP ZXP | Archive/manifest intake | CEP runtime, CSXS integration, panel lifecycle and AE DOM bridge |
| UXP CCX | Archive/manifest intake and compatibility planning | UXP runtime and version-appropriate After Effects host APIs |
| FFX preset | Read-only bounded inspection of hashes, headers and readable strings | Actual parser and translation into Ae effects/properties/keyframes |
| AEP/AEPX | Separate project-import route | Project compatibility is not plug-in execution and is assessed separately |

## Runtime evidence discrepancy

The aggressive-port overview describes candidate Wine/Box64 and ARM64EC/FEXCore worker trials and an early aexlo host bridge. However, the importer implementation-status section also says candidate routes are recorded as not_run_runtime_not_integrated with translation_executed=false, and the Android ARM64 document lists broad runtime/device validation as outstanding. This inventory therefore uses the conservative verified status: an early isolated host/worker prototype and intake/analysis tooling exist, but there is no general desktop plug-in execution on Android.

The aexlo worker README itself calls the host bridge early and incomplete. It reports approximate upstream suite coverage but also lists absent/partial sequence data, masks, camera, text, composite and project/comp functions. That is not equivalent to the full After Effects SDK.

## Keep these layers separate

- CPU instruction translation (Box64, FEXCore, QEMU candidates) does not implement Windows APIs or the Adobe SDK host ABI.
- Wine/Proton provides Windows API compatibility but not Adobe's plug-in host suites.
- PE parsing, Capstone disassembly, Ghidra analysis and Remill lifting are analysis/porting aids, not proof that closed-source code has been converted to ARM64.
- OFX and AEX are separate ABIs.
- FFX is an animation preset, not an executable plug-in.
- BIGFILMS is a commercial asset pack; support user imports only unless separate distribution permission is obtained.

## Device and APK gate

A desktop plug-in is not labelled fully ported until its actual mobile route passes package/dependency checks, host ABI discovery, parameter round-trip, keyframe/time sampling, identical preview/export render, multiple-frame and temporal tests, alpha/colour-depth tests, cancellation, crash isolation, memory cleanup, performance/thermal tests and reference comparison on OPPO A55 5G and vivo S16e.

This file is on a research-only staging branch outside the APK workflow push allowlist. Do not merge it into a packaging branch or start APK packaging until the planned workspace/effect work and device acceptance are complete.
