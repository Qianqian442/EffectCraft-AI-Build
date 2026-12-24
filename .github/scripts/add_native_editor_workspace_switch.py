#!/usr/bin/env python3
"""Route AM and CapCraft to upstream Activities; keep NV disabled pending NodeVideo."""
from __future__ import annotations

import os
from pathlib import Path


BRIDGE = r'''#[cfg(target_os = "android")]
pub(crate) fn launch(editor_id: &str) -> Result<(), String> {
    let android = ndk_context::android_context();
    // Safety: ndk-context is initialized by the Android NativeActivity runtime and
    // supplies this process' live JavaVM pointer.
    let vm = unsafe { jni::vm::JavaVM::from_raw(android.vm().cast()) };
    let launched = vm.attach_current_thread(|env| -> jni::errors::Result<bool> {
        let activity = env.load_class(jni::jni_str!("com.artcraft.effectcraft.EffectCraftActivity"))?;
        let editor = env.new_string(editor_id)?;
        Ok(env.call_static_method(
            &activity,
            jni::jni_str!("launchNativeEditor"),
            jni::jni_sig!("(Ljava/lang/String;)Z"),
            &[jni::objects::JValue::Object(&editor)],
        )?.z()?)
    }).map_err(|error| error.to_string())?;
    if launched { Ok(()) } else { Err("Ae 主编辑器尚未就绪，无法启动原生编辑器。".into()) }
}

#[cfg(not(target_os = "android"))]
pub(crate) fn launch(_editor_id: &str) -> Result<(), String> {
    Err("原生 Android 编辑器只能从 Ae Android APK 启动。".into())
}
'''


def once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {count}")
    return source.replace(old, new, 1)


def patch_account(root: Path) -> None:
    path = root / "crates/ui-egui/src/account.rs"
    source = path.read_text(encoding="utf-8")
    old_state = '                        let mut home_workspace: Option<&\'static str> = None;\n'
    new_state = old_state + '                        let mut native_editor: Option<&\'static str> = None;\n'
    source = once(source, old_state, new_state, "Home native editor selection state")
    old_menu = '''                            ui.menu_button("切换布局", |ui| {
                                if ui.button("Ae 原版布局").clicked() {
                                    home_workspace = Some("Default");
                                    ui.close();
                                }
                                if ui.button("AM 竖屏布局").clicked() {
                                    home_workspace = Some("AM 竖屏");
                                    ui.close();
                                }
                                ui.add_enabled(false, egui::Button::new("CapCraft 原生编辑器（接入中）"));
                                ui.add_enabled(false, egui::Button::new("Nova 原生编辑器（源码待确认）"));
                            });'''
    new_menu = '''                            ui.menu_button("切换布局", |ui| {
                                if ui.button("Ae 原版布局").clicked() {
                                    home_workspace = Some("Default");
                                    ui.close();
                                }
                                if ui.button("am布局").clicked() {
                                    native_editor = Some("am");
                                    ui.close();
                                }
                                if ui.button("CapCraft 原生编辑器").clicked() {
                                    native_editor = Some("capcraft");
                                    ui.close();
                                }
                                ui.add_enabled(false, egui::Button::new("NV 布局（开发中）"));
                            });'''
    source = once(source, old_menu, new_menu, "Home real editor launcher menu")
    old_after = '''                        if let Some(workspace) = home_workspace {
                            app.set_workspace(workspace);
                        }'''
    new_after = old_after + '''
                        if let Some(editor_id) = native_editor {
                            match crate::native_editors::launch(editor_id) {
                                Ok(()) => app.ui.status = format!("正在打开 {} 原生编辑器…", match editor_id {
                                    "am" => "am布局",
                                    "capcraft" => "CapCraft",
                                                        _ => "原生",
                                }),
                                Err(error) => app.ui.status = error,
                            }
                        }'''
    source = once(source, old_after, new_after, "Home editor launch dispatch")
    path.write_text(source, encoding="utf-8")


def patch_am_home(root: Path) -> None:
    path = root / "crates/ui-egui/src/panels/home.rs"
    source = path.read_text(encoding="utf-8")
    old_state = "    let mut am_home_workspace: Option<&'static str> = None;\n"
    if old_state not in source:
        if "fn show_am_portrait_home(" not in source:
            print("No legacy AM Home function; the pinned AM Activity owns its own navigation.")
            return
        raise SystemExit("AM Home exists but its workbench state anchor is missing.")
    new_state = old_state + "    let mut native_editor: Option<&'static str> = None;\n"
    source = once(source, old_state, new_state, "AM Home native editor selection state")
    old_menu = '''                tool_ui.strong("切换布局");
                if tool_ui.button("Ae 原版布局").clicked() {
                    am_home_workspace = Some("Default");
                    close_am_tools = true;
                }
                if tool_ui.button("AM 竖屏布局").clicked() {
                    am_home_workspace = Some("AM 竖屏");
                    close_am_tools = true;
                }
                tool_ui.add_enabled(false, egui::Button::new("CapCraft 原生编辑器（接入中）"));
                tool_ui.add_enabled(false, egui::Button::new("Nova 原生编辑器（源码待确认）"));'''
    new_menu = '''                tool_ui.strong("切换布局");
                if tool_ui.button("Ae 原版布局").clicked() {
                    am_home_workspace = Some("Default");
                    close_am_tools = true;
                }
                if tool_ui.button("am布局").clicked() {
                    native_editor = Some("am");
                    close_am_tools = true;
                }
                if tool_ui.button("CapCraft 原生编辑器").clicked() {
                    native_editor = Some("capcraft");
                    close_am_tools = true;
                }
                tool_ui.add_enabled(false, egui::Button::new("NV 布局（开发中）"));'''
    source = once(source, old_menu, new_menu, "AM Home real editor launcher menu")
    old_after = '''    if let Some(workspace) = am_home_workspace {
        app.set_workspace(workspace);
    }'''
    new_after = old_after + '''
    if let Some(editor_id) = native_editor {
        match crate::native_editors::launch(editor_id) {
            Ok(()) => app.ui.status = format!("正在打开 {} 原生编辑器…", match editor_id {
                "am" => "am布局",
                "capcraft" => "CapCraft",
                _ => "原生",
            }),
            Err(error) => app.ui.status = error,
        }
    }'''
    source = once(source, old_after, new_after, "AM Home editor launch dispatch")
    path.write_text(source, encoding="utf-8")


def remove_fake_am_choice(root: Path) -> None:
    path = root / "crates/ui-egui/src/header.rs"
    source = path.read_text(encoding="utf-8")
    old = '''    let choices = vec![
        "Ae 原版布局".to_string(),
        "AM 竖屏布局".to_string(),
    ];
    let selected = match app.ui.workspace.as_str() {
        "Default" => Some(0),
        "AM 竖屏" => Some(1),
        _ => Some(0),
    };
    if let Some(choice) = crate::widgets::popup_menu(ui, layout_id, layout_rect.left_bottom(), &choices, selected) {
        let target = if choice == 1 { "AM 竖屏" } else { "Default" };
        app.set_workspace(target);
    }'''
    new = '''    // AM/CapCraft/NV are separate Android applications embedded as AAR modules.
    // This small selector only returns to the original Ae editor; real modules launch from Home.
    let choices = vec!["Ae 原版布局".to_string()];
    if let Some(_choice) = crate::widgets::popup_menu(ui, layout_id, layout_rect.left_bottom(), &choices, Some(0)) {
        app.set_workspace("Default");
    }'''
    if old not in source:
        print("No legacy Ae-side AM imitation selector exists in this source baseline.")
        return
    source = once(source, old, new, "remove Ae-side AM imitation from layout selector")
    path.write_text(source, encoding="utf-8")


def hide_legacy_am_workspace_from_chooser(root: Path) -> None:
    path = root / "crates/ui-egui/src/header.rs"
    source = path.read_text(encoding="utf-8")
    old = """    let names: Vec<String> = crate::dock::WORKSPACES.iter().map(|s| crate::i18n::command_label("window.workspace", s).to_string()).collect();
    if let Some(i) = widgets::popup_menu(
        ui,
        egui::Id::unique("ws-pop"),
        more.left_bottom() - vec2(140.0, 0.0),
        &names,
        crate::dock::WORKSPACES.iter().position(|w| *w == app.ui.workspace),
    ) {
        app.set_workspace(crate::dock::WORKSPACES[i]);
    }"""
    new = """    // EFFECTCRAFT_HIDE_LEGACY_AM_IMITATION_FROM_WORKSPACE_MENU_V1
    // Keep the old internal ID only for reading/migrating legacy saved state. Do not expose
    // the Ae-drawn AM portrait DockArea as an editor choice.
    let visible_workspaces: Vec<&'static str> = crate::dock::WORKSPACES.iter()
        .copied()
        .filter(|name| *name != "AM 竖屏")
        .collect();
    let names: Vec<String> = visible_workspaces.iter()
        .map(|name| crate::i18n::command_label("window.workspace", name).to_string())
        .collect();
    if let Some(i) = widgets::popup_menu(
        ui,
        egui::Id::unique("ws-pop"),
        more.left_bottom() - vec2(140.0, 0.0),
        &names,
        visible_workspaces.iter().position(|name| *name == app.ui.workspace),
    ) {
        app.set_workspace(visible_workspaces[i]);
    }"""
    if old not in source:
        print("No legacy AM workspace entry exists in this source baseline.")
        return
    source = once(source, old, new, "remove legacy AM imitation from Window > Workspace chooser")
    path.write_text(source, encoding="utf-8")


def register_bridge(root: Path) -> None:
    cargo = root / "crates/ui-egui/Cargo.toml"
    manifest = cargo.read_text(encoding="utf-8")
    marker = "EFFECTCRAFT_ANDROID_NATIVE_EDITOR_JNI_DEPS_V1"
    if marker not in manifest:
        header = "[target.'cfg(target_os = \"android\")'.dependencies]"
        deps = (
            "# " + marker + "\n"
            + 'jni = "0.22.4"\n'
            + 'ndk-context = "0.1.1"\n'
        )
        if header in manifest:
            manifest = manifest.replace(header, header + "\n" + deps, 1)
        else:
            manifest = manifest.rstrip() + "\n\n" + header + "\n" + deps
        cargo.write_text(manifest, encoding="utf-8")
    lib = root / "crates/ui-egui/src/lib.rs"
    source = lib.read_text(encoding="utf-8")
    if "pub(crate) mod native_editors;" not in source:
        source = once(source, "mod pointer_wrap;\n", "mod pointer_wrap;\npub(crate) mod native_editors;\n", "native editor Rust bridge module")
        lib.write_text(source, encoding="utf-8")
    bridge = root / "crates/ui-egui/src/native_editors.rs"
    bridge.write_text(BRIDGE, encoding="utf-8")


def verify(root: Path) -> None:
    account = (root / "crates/ui-egui/src/account.rs").read_text(encoding="utf-8")
    home = (root / "crates/ui-egui/src/panels/home.rs").read_text(encoding="utf-8")
    for editor_id in ('"am"', '"capcraft"'):
        if f'native_editor = Some({editor_id})' not in account or "crate::native_editors::launch(editor_id)" not in account:
            raise SystemExit(f"Ae Home: missing native Activity launch for {editor_id}")
    if account.count('add_enabled(false, egui::Button::new("NV 布局（开发中）"))') != 1:
        raise SystemExit("Ae Home: only the unfinished NV layout button may be disabled.")
    if 'native_editor = Some("nv")' in account:
        raise SystemExit("Unfinished NV must not have a launch action.")
    # AM is a separate upstream Activity. If no legacy egui AM Home exists, do not
    # manufacture or require a second, imitation AM Home workbench.
    if 'native_editor = Some("am")' in home:
        for editor_id in ('"am"', '"capcraft"'):
            if f'native_editor = Some({editor_id})' not in home or "crate::native_editors::launch(editor_id)" not in home:
                raise SystemExit(f"AM Home: missing native Activity launch for {editor_id}")
        if home.count('add_enabled(false, egui::Button::new("NV 布局（开发中）"))') != 1:
            raise SystemExit("AM Home: only the unfinished NV layout button may be disabled.")
        if 'native_editor = Some("nv")' in home:
            raise SystemExit("AM Home must not launch unfinished NV.")
    for source, label in ((account, "Ae Home"), (home, "AM Home")):
        for fake in ("AM 竖屏布局", "CapCraft 原生编辑器（接入中）", "Nova 原生编辑器（源码待确认）", "NV 原生编辑器"):
            if fake in source:
                raise SystemExit(f"{label}: an obsolete or fake workspace selector is still visible: {fake}")
    header = (root / "crates/ui-egui/src/header.rs").read_text(encoding="utf-8")
    if '"AM 竖屏布局".to_string()' in header:
        raise SystemExit("AM imitation page remains selectable under the AM name.")
    dock = (root / "crates/ui-egui/src/dock.rs").read_text(encoding="utf-8")
    if '"AM 竖屏"' in dock:
        if 'filter(|name| *name != "AM 竖屏")' not in header or 'app.set_workspace(visible_workspaces[i]);' not in header:
            raise SystemExit("The legacy AM imitation is still selectable from Window > Workspace.")
    elif '"AM 竖屏布局".to_string()' in header:
        raise SystemExit("A legacy AM imitation label remains in the Home/header source.")
    lib = (root / "crates/ui-egui/src/lib.rs").read_text(encoding="utf-8")
    cargo = (root / "crates/ui-egui/Cargo.toml").read_text(encoding="utf-8")
    bridge = (root / "crates/ui-egui/src/native_editors.rs").read_text(encoding="utf-8")
    if "pub(crate) mod native_editors;" not in lib or "launchNativeEditor" not in bridge:
        raise SystemExit("Native editor JNI bridge was not registered.")
    if "EFFECTCRAFT_ANDROID_NATIVE_EDITOR_JNI_DEPS_V1" not in cargo or 'jni = "0.22.4"' not in cargo or 'ndk-context = "0.1.1"' not in cargo:
        raise SystemExit("Android-only JNI/NDK context dependencies are missing.")
    if "ndk_context::android_context()" not in bridge or "JavaVM::from_raw" not in bridge:
        raise SystemExit("The native editor bridge does not obtain the real Android JavaVM.")
    print("Verified Ae Home launches genuine AM and CapCraft Activities; only NV remains disabled.")



def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    patch_account(root)
    patch_am_home(root)
    remove_fake_am_choice(root)
    hide_legacy_am_workspace_from_chooser(root)
    register_bridge(root)
    verify(root)


if __name__ == "__main__":
    main()
