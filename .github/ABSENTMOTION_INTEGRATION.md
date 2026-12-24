# AbsentMotion native AM layout integration

## Selected upstream source

- Project: [Comett1225/AbsentMotion](https://github.com/Comett1225/AbsentMotion)
- Release: `v5.5.4`
- Immutable source commit: `5eac10104630ba40706b825e6ff6878e0e804a61`
- License: Apache-2.0. Preserve the upstream `LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md` and required attribution.
- This is the genuine AbsentMotion open-source Android editor, with its own Compose UI and C++/Skia rendering engine. It is not the proprietary Alight Motion application or its source code.

## Product naming

- Installed app / launcher label: **Ae**.
- In Ae's Home layout selector, the visible layout label is **am布局**.
- Internal Android package, Activity class, upstream brand/legal notices and source identifiers remain unchanged. The upstream editor is not globally renamed.

## Actual Android integration route

The main Android build prepares the pinned AbsentMotion source as a separately namespaced Android library and publishes the real AAR to the build's local Maven repository:

- Maven coordinate: `app.absentmotion:absentmotion-android:5.5.4`
- The generated Ae Android host includes this dependency and merges the real AbsentMotion `MainActivity`, Compose screens, Java/Kotlin code and ARM64 native renderer into the Ae APK.
- The Ae host's JNI bridge starts `app.absentmotion.MainActivity`; it does not display a hand-drawn AM imitation or route AM selection to the Ae DockArea.
- The genuine AM Home screen can return a layout request to the Ae host. The visible switcher labels are Ae, am布局, CapCraft and disabled NV.
- Camera and microphone permissions are not added for this integration. Any upstream project/media permissions are handled separately from the native editor UI.

The matching genuine CapCraft source is also prepared as its own AAR (`io.github.artcraftandroid:capcraft-android:0.0.10`) and launched through its own native `MainActivity`.

## Shared Nova effect catalogue

AM's native `EffectCatalog` imports all 1,991 visual entries from the canonical shared Nova catalogue, including the source categories and full original parameter schema. The import keeps `novaSourceId`, category ID/label, source parameter metadata, stage, implementation kind and pass count on every entry.

- Pending entries use the shared source parameters as their AM browser controls and are marked pending; they are not presented as renderable.
- Entries with an existing verified AM-native renderer keep that renderer's own native parameter schema and interaction model. The shared source schema is stored separately for cross-layout identity and validation.
- The build checks the exact 1,991 source IDs, category labels and source parameter schemas against the canonical catalogue before continuing.

CapCraft performs the same 1,991-ID comparison and preserves each entry's full source parameter schema in its native effect picker. Only effects with a real compatible native WGSL package are marked as executable there.

## Remaining validation and known boundary

A source-level Android AAR integration is not the same as a release APK passing every device test. The current pull request must still complete its AAR, Gradle/DEX and native renderer checks; OPPO A55 5G and Vivo S16e physical-device validation has not been claimed.

Project/media transfer between an already-open Ae project and a child AM or CapCraft Activity is not yet a verified round trip. The current layout Activity request launches the genuine editor; it does not claim to serialize unsaved Ae state, translate every project feature, or merge edits back losslessly. That bridge must be implemented and round-trip tested before claiming seamless project switching.

No custom Rust/egui page is accepted as the AM layout. The formal AM entry is the pinned upstream AbsentMotion Activity and its native editor.
