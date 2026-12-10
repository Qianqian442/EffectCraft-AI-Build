# AbsentMotion AM workspace port

This port replaces the former bespoke Ae AM Home/editor/effect-browser UI with a single AbsentMotion-derived workspace rendered by Ae.

## Upstream source and license

- Project: https://github.com/Comett1225/AbsentMotion
- Source revision: `5aee7e24310a9448f308659513c266f9a87d6fd1`
- License: Apache License 2.0
- The corresponding Apache 2.0 license text is retained in `native-cpp/third_party/absentmotion/LICENSE`.

The Ae implementation is a Rust/egui port of the upstream mobile interaction model, not a second application. It retains Ae's project model, editing session, renderer, effect registry, media import/export and native command/undo system.

## Replaced surfaces

The build no longer runs the former AM Home, AM editor-page, AM effect-browser, single-motion-surface, effect-stack-navigation or AM-specific text/voice overlay patch scripts. The build overwrites `crates/ui-egui/src/am_editor.rs` from the pinned AbsentMotion-derived source and routes the entire `AM 竖屏` workspace through it before the normal Ae Home/Dock UI. The old AM Home marker is explicitly rejected by the build installer.

Only the legacy Android portrait-orientation bridge is reused from the former layout script; none of its legacy visible UI patch functions is called.

## Adaptation boundary

The visible workspace and touch behavior are being ported to Ae's egui frontend. Where the upstream Compose app depends on its own scene store, effect catalog, media library, Android dialogs or platform activities, Ae adapters call the matching native Ae command or use the Ae project/history/renderer instead. The effect browser therefore enumerates Ae's complete live built-in and loaded plug-in effect registry; it does not claim that proprietary CapCut, Jianying, AM or third-party commercial plug-ins have been copied.

This file documents the port and does not itself claim that Android build, device gesture verification or APK release has passed.
