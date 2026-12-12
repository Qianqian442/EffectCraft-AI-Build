# QR Project Import, AM Preset Intake, and Effect Substitution

Status: implementation requirement / acceptance contract. This document does not claim that the UI, scanner, downloader, or preset importer is already implemented.

## 1. NodeVideo QR project import

Add an entry to the project-import page named **扫描 NV 工程二维码** with two input paths:
- Live camera scan, requesting camera permission only after the user explicitly starts scanning.
- Select a saved QR image from the gallery, so a screenshot shared in QQ/WeChat can be imported without opening the camera.

Support the two NodeVideo sharing workflows:
- Uploaded-project QR: decode the share destination, show the destination host and project metadata where available, then download the project package and media through a bounded, resumable download into an app-owned staging directory.
- Video template-code QR: allow selecting a video and scanning its trailing template-code frames; extract the QR payload and restore the project data when the payload is valid.

Do not treat arbitrary QR text as a project. Validate supported NodeVideo share hosts / payload signatures, size limits, expiry and download errors. Never execute code from a QR payload. Keep the original QR payload and staged package until import succeeds. Route the resulting .nv / JSON or ZIP through the existing NodeVideo importer and report missing media, unsupported effects, and unsupported keyframe data honestly.

## 2. AM native preset QR intake

Add **扫码加入预设** to the actual AbsentMotion native home / preset browser, not the Ae or generic host imitation UI. It must support camera scan and gallery QR image selection.

An Alight Motion project-package QR is a link to a shared project package, not necessarily a standalone effect blob. Therefore:
- Resolve and validate the Alight Motion package link; show source/title and a preview/confirmation step before download/import.
- Import the package as an AM-native project/template using the pinned AM source's supported package intake path.
- Add it to the existing native AM preset/template library at its normal native location/category. Do not insert it into a fabricated shared catalog.
- If the QR imports a full project rather than a reusable element, keep it as a template project and provide a clear action to copy its layer/effect into the current project.
- Preserve the downloaded package and report unsupported assets/effects; never silently claim a preset was applied to the current composition.
- Camera permission is requested only on explicit camera scan; gallery selection remains available without camera permission.

## 3. Automatic similar-effect matching on project import

Add an opt-in checkbox on the project-import confirmation page:
**自动选择相似效果并替代（可撤销）**

When enabled:
1. Parse source effect identifiers, display names, parameter names/types/ranges/defaults, effect order, layer context, and keyframe curves.
2. Match only against effects actually installed and executable in the destination layout. Use normalized aliases, semantic labels, parameter-schema similarity, and supported feature flags; do not match on name alone.
3. Classify each candidate as exact, high-confidence compatible, review-required, or unsupported. Only exact/high-confidence compatible matches may be preselected automatically.
4. Preserve parameter values, units, keyframe timing/interpolation, effect order, and enabled state where the destination supports them. Clamp or convert values only with an explicit recorded conversion.
5. Present a review summary before import: source effect, proposed replacement, confidence/reason, and any parameter/keyframe losses. The user can deselect any replacement.
6. Save a reversible import mapping/undo record so the original source effect identifiers and parameters can be restored or remapped later.
7. If no safe match exists, preserve the source effect as an unresolved placeholder/diagnostic entry; do not silently substitute an unrelated effect.

The option is off by default for backward compatibility. The user can enable it per import and the selection must persist only for that import unless they explicitly choose a default.

## 4. QQ / other-app open-with routing

Keep Android ACTION_VIEW, ACTION_SEND, and ACTION_SEND_MULTIPLE intake for content:// and file:// URIs, including opaque provider URIs and missing MIME types. Stage the incoming stream safely, resolve the actual display name/MIME from ContentResolver, then route through the same project-import confirmation page and effect-matching option. Support NV, AM, CapCut, Ae desktop/mobile, and Ae-native project packages. Do not trust the URI path or MIME type as proof of file format.

## 5. Required tests

- NodeVideo uploaded-project QR URL accepted; unrelated URL, expired link, oversized response, invalid signature and network interruption rejected safely.
- Gallery QR and live scanner produce the same validated payload.
- NodeVideo video-template QR extraction handles clean frames and reports damaged/unsupported QR.
- AM project-package QR imports as an AM-native template and appears in the native template/preset location; it does not silently mutate the currently open composition.
- Effect matcher: exact match, alias match, parameter conversion, keyframe preservation, ambiguous match, unsupported effect, duplicate effects, and reversible undo.
- QQ ACTION_VIEW/SEND/SEND_MULTIPLE with opaque content:// URI and absent MIME routes to the same import confirmation UI.
- Camera permission is not requested at startup or for gallery-only import.
- End-to-end Android APK smoke test verifies that each import path opens the correct native editor/library and that imported media remains available after app restart.
