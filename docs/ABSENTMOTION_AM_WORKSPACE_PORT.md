# Ae × AbsentMotion native source integration

Updated: 2026-12-10

## Non-negotiable direction

The AM workspace must use the **real AbsentMotion Android source**, not an Ae/egui redraw or a gesture-inspired imitation. Remove the former custom AM home, editor and effect browser from the AM route. The standard Ae workspace remains separate. Switching layouts must not delete project data or rewrite the standard Ae editor.

The previous `.github/scripts/absentmotion_native_editor.rs`, `.github/scripts/install_absentmotion_native_workspace.py`, and related custom AM home/editor/effect-stack gesture patches were Ae/egui-derived imitations, **not the AbsentMotion upstream application**. They have been deleted from this staging branch. The build workflows must not regenerate or treat those interfaces as AM.

## Pinned upstream source

- Repository: https://github.com/Comett1225/AbsentMotion
- Release: `v5.5.4`, published 2026-12-07
- Immutable source commit: `5eac10104630ba40706b825e6ff6878e0e804a61`
- Licence: Apache-2.0. AbsentMotion 5.5 and later uses Apache-2.0; older releases have different licences.
- Required retained files: `LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md`, `.gitmodules`, and the corresponding third-party source/licence notices.
- Required application credit: `Based on AbsentMotion by the AbsentMotion authors, https://github.com/Comett1225/AbsentMotion` in Ae's licence/credits screen.

The pinned source contains the Android Compose application, shared Kotlin UI, C++/Skia renderer, native interfaces and the effect-definition catalogue. The effect index contains 242 IDs at this revision; this is a catalogue count, **not** proof that every effect has been integrated into Ae or passed rendering tests.

## Source import

The new source-only workflow is:

- `.github/scripts/vendor_absentmotion.py`
- `.github/scripts/vendor_capcraft_forge.py`
- `.github/workflows/vendor-mobile-editor-sources.yml`

It validates the exact AbsentMotion revision and its Apache-2.0/NOTICE files, fetches required upstream submodules, validates the effect index, and stages the source under `vendor/absentmotion`. It also validates and stages CapCraft Forge under `vendor/capcraft-forge`. This workflow does not build an APK.

Do not claim the source has been imported until the GitHub Actions run succeeds and the resulting vendor directories and source-pin files are present on this branch.

## Required Ae integration architecture

1. **One installed app:** keep the Android application identity and launcher label as `Ae`. Do not distribute an additional AbsentMotion APK or use an APK wrapper.
2. **Real upstream surfaces:** integrate the upstream Compose Home/project library, editor, timeline, effects browser, parameter panels, curves, dialogs and export pages as source code. Do not copy screenshots or recreate them in egui.
3. **Native engine:** preserve and build the matching AbsentMotion C++/Skia engine and its JNI/NDK boundary. Do not silently route its renderer through Ae's Rust/egui renderer.
4. **Separate workspace routing:** Ae remains the normal workspace; the native AM workspace is entered by the AM layout selector and is identified in-app as `Ae×am`. Returning to Ae restores the normal Ae home/editor and brand.
5. **Account boundary:** Ae's existing account gate and cloud session remain in the outer app shell. AM's upstream local-only Home/Me screens must not create another login or account service.
6. **Project bridge:** implement explicit import/export adapters for the formats that both engines can represent. Unsupported layers, effects, curves, masks, audio or media references must be reported and retained as recoverable source data; never silently flatten or discard them.
7. **Native effect registry:** the AM effect browser must use the upstream definitions and matching renderer implementation. A visible effect card is not enough: parameter metadata, renderer, keyframes, save/reopen and export path must all work.
8. **Touch interaction:** preserve upstream keyframe creation/deletion, selection dimming, curve handles, layer/timeline gestures and parameter interaction. X/Y tilt and size controls must write actual transform values and animate correctly; no empty placeholder controls.
9. **External navigation:** remove user-facing external browser/community/social links from the integrated AM route while keeping internal navigation, Android document/media pickers, permission/settings flows and safe in-app help.
10. **Transitions and lifecycle:** layout switching must be interrupt-safe, must not launch duplicate activities, and must preserve pending edits and project import state.

## Required completion gates

Do not mark AM integration complete until all of these pass:

- upstream Compose code, assets, effect definitions and C++/Skia libraries are included in the one Ae APK;
- real upstream Home, editor, effect browser, timeline and curve screens open and operate;
- AM and Ae layout switching works both ways without losing unsaved changes;
- effect parameter/keyframe changes are reflected in preview and final export;
- project save, close, reopen and supported cross-layout round trips pass;
- licence/NOTICE/third-party notices and required credit are included;
- Android arm64 build, APK integrity and install tests pass;
- touch, import, editing, export and gallery-save tests pass on Android 13 devices, including OPPO A55 5G and vivo S16e.

## Current status

The source-only import workflow passed on `ae/native-editor-source-vendor-20261210`. The pinned full source tree is present under `vendor/absentmotion/`, and `vendor/absentmotion/AE_SOURCE_PIN.txt` records AbsentMotion 5.5.4, commit `5eac10104630ba40706b825e6ff6878e0e804a61`, Apache-2.0 and the imported source boundary. Validation confirmed the Android Compose app, C++/Skia renderer source, required native submodules, LICENSE, NOTICE, third-party notices and all 242 unique effect IDs resolve to JSON definitions. These are source/catalogue checks only. The Compose activity, renderer, effect runtime and project/media pipeline are **not yet connected to Ae's Android application**, and no APK or target-phone acceptance is claimed.
