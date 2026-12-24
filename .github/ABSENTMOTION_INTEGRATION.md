# AbsentMotion open-source AM integration

## Selected upstream source

- Project: [Comett1225/AbsentMotion](https://github.com/Comett1225/AbsentMotion)
- Release: `v5.5.4` (published 7 December 2026)
- Immutable source commit: `5eac10104630ba40706b825e6ff6878e0e804a61`
- License at this pinned release: Apache-2.0. Preserve the upstream `LICENSE`, copyright attributions and third-party notices when redistributing modified binaries; verify each bundled dependency and asset under its own licence.
- This is an independent Android editor with its own Compose editing UI and C++/Skia rendering engine. It is not the proprietary Alight Motion application or its source code.

## Product naming rules

- Installed app / launcher / Android application label: **Ae**.
- The standard Ae editing layout continues to display **Ae**.
- Only while the user is inside the AM-derived editing layout, the in-app brand label is **am布局**.
- Returning to the standard Ae layout restores **Ae**. Do not globally rename upstream identifiers, package namespaces, file formats, copyright notices or license text.

## Account privacy and local data

- The main Ae client continues to download and store the hashed whitelist snapshot and the server-issued ban state in app-private local storage.
- The normal Ae/AM user interface must not show whitelist contents/counts, ban reasons/expiry details, or account-server host/IP/URL.
- Server-side ban and whitelist enforcement must remain active. Hiding the details is a presentation/privacy requirement, not a removal of account checks.
- The administrator-only app keeps the controls and data it needs to manage bans and whitelist membership; its server endpoint itself is not shown.

## Integration boundary and current status

The PR #89 build pipeline now checks out this pinned AbsentMotion revision, prepares it as an Android Library/AAR, retains its original Compose Activity and C++/Skia renderer, and integrates the AAR into Ae's generated single-APK host. The native editor launcher routes to the real AbsentMotion Activity; the visible layout name is **am布局** and the installed app remains **Ae**.

The latest completed native-module build attempt successfully built the AbsentMotion AAR. The same attempt failed later while compiling CapCraft because the Rust Android target was missing. PR #89 now explicitly installs and verifies `aarch64-linux-android` before CapCraft's Gradle/Cargo build. A fresh complete run is pending; this does not yet prove the combined APK or runtime behavior.

Remaining acceptance work:
1. complete both native AAR builds and verify the source/license bundle;
2. complete the single Ae APK build and verify both original Activities are packaged and launchable;
3. verify AM's project/media import, timeline, effects, parameter/keyframe editing, preview, save/reopen and export flows without routing into an Ae imitation page;
4. verify switching back to Ae preserves the native editor's saved project and Ae's original workspace;
5. install and exercise the APK on supported Android arm64 phones, including OPPO A55 5G and vivo S16e. CI compilation is not a substitute for device acceptance.

No feature-parity or runtime-completion claim is made until these checks pass.
