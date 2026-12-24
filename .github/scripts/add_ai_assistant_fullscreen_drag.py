#!/usr/bin/env python3
"""Add a fullscreen control and keep AI assistant content buttons tappable on touch screens."""
from __future__ import annotations

import os
import runpy
from pathlib import Path

MARKER = "EFFECTCRAFT_ANDROID_AI_FULLSCREEN_DRAG_V1"


def install_ai_edit_workflows() -> None:
    helper = Path(__file__).with_name("add_ai_edit_styles.py")
    if not helper.is_file():
        raise SystemExit(f"Missing AI editing workflow integration: {helper}")
    runpy.run_path(str(helper), run_name="__main__")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one insertion point, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    path = root / "crates/ui-egui/src/ai_assistant.rs"
    if not path.is_file():
        raise SystemExit("The generated AI assistant source is missing")
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        print("AI assistant fullscreen and touch-safe drag are already installed.")
        install_ai_edit_workflows()
        return

    source = replace_once(
        source,
        "    bubble_drag_origin: Option<egui::Pos2>,\n",
        "    bubble_drag_origin: Option<egui::Pos2>,\n    full_screen: bool,\n    restore_rect: Option<egui::Rect>,\n",
        "AI assistant fullscreen state",
    )
    source = replace_once(
        source,
        "            bubble_drag_origin: None,\n",
        "            bubble_drag_origin: None,\n            full_screen: false,\n            restore_rect: None,\n",
        "AI assistant fullscreen defaults",
    )
    # The current in-app AI bridge template already uses pointer-to-bubble offsets.
    # Older upstream assistant sources still need the drag upgrade. Detect the complete
    # behavior before patching so the build never inserts the same fields twice.
    pointer_drag_markers = (
        "bubble_pointer_offset: Option<egui::Vec2>,",
        "Sense::click_and_drag()",
        "response.interact_pointer_pos()",
        "state.bubble_pointer_offset = Some(pointer - bubble_pos);",
        "state.bubble_pointer_offset = None;",
    )
    pointer_drag_state = [marker in source for marker in pointer_drag_markers]
    if all(pointer_drag_state):
        print("AI assistant already has pointer-tracked touch dragging; preserving it.")
    elif any(pointer_drag_state):
        raise SystemExit("AI assistant pointer-drag implementation is partial; refusing to patch an inconsistent state.")
    else:
        source = replace_once(
            source,
            "    bubble_drag_origin: Option<egui::Pos2>,\n",
            "    bubble_drag_origin: Option<egui::Pos2>,\n    bubble_pointer_offset: Option<egui::Vec2>,\n",
            "AI assistant bubble pointer offset state",
        )
        source = replace_once(
            source,
            "            bubble_drag_origin: None,\n",
            "            bubble_drag_origin: None,\n            bubble_pointer_offset: None,\n",
            "AI assistant bubble pointer offset default",
        )
        old_bubble_drag = """            if response.clicked() {
                state.open = !state.open;
            }
            if response.drag_started() {
                state.bubble_drag_origin = Some(bubble_pos);
            }
            if response.dragged() {
                let origin = state.bubble_drag_origin.unwrap_or(bubble_pos);
                let delta = response.drag_delta();
                let max_x = (screen.max.x - 48.0).max(screen.min.x);
                let max_y = (screen.max.y - 48.0).max(screen.min.y);
                dragged_bubble_to = Some(pos2(
                    (origin.x + delta.x).clamp(screen.min.x, max_x),
                    (origin.y + delta.y).clamp(screen.min.y, max_y),
                ));
            }
            if response.drag_stopped() {
                state.bubble_drag_origin = None;
            }"""
        new_bubble_drag = """            if response.drag_started() {
                if let Some(pointer) = response.interact_pointer_pos() {
                    state.bubble_drag_origin = Some(bubble_pos);
                    state.bubble_pointer_offset = Some(pointer - bubble_pos);
                }
            }
            if response.dragged() {
                if let Some(pointer) = response.interact_pointer_pos() {
                    let offset = state.bubble_pointer_offset.unwrap_or(egui::vec2(24.0, 24.0));
                    let max_x = (screen.max.x - 48.0).max(screen.min.x);
                    let max_y = (screen.max.y - 48.0).max(screen.min.y);
                    dragged_bubble_to = Some(pos2(
                        (pointer.x - offset.x).clamp(screen.min.x, max_x),
                        (pointer.y - offset.y).clamp(screen.min.y, max_y),
                    ));
                }
            }
            if response.drag_stopped() {
                state.bubble_drag_origin = None;
                state.bubble_pointer_offset = None;
            }
            if response.clicked() && state.bubble_drag_origin.is_none() {
                state.open = !state.open;
            }"""
        source = replace_once(source, old_bubble_drag, new_bubble_drag, "AI assistant touch bubble drag")

    source = replace_once(
        source,
        "    let mut manage_model = false;\n    let mut window_open = state.open;\n",
        """    let mut manage_model = false;
    let mut toggle_full_screen = false;
    let mut window_open = state.open;
    let window_id = Id::new("effectcraft-ai-chat-window");
    // Save the last normal window rectangle before changing to full-screen size.
    let normal_rect_before = ctx.memory(|memory| memory.area_rect(window_id)).or_else(|| {
        let size = vec2((screen.width() - 16.0).clamp(240.0, 520.0),
                        (screen.height() - 24.0).clamp(280.0, 860.0));
        Some(egui::Rect::from_min_size(
            pos2(screen.center().x - size.x * 0.5, screen.center().y - size.y * 0.5),
            size,
        ))
    });
    let restore_for_frame = state.restore_rect;
""",
        "AI assistant fullscreen pre-window state",
    )

    old_window = """    egui::Window::new("EffectCraft AI 助手")
        .id(Id::new("effectcraft-ai-chat-window"))
        .order(Order::Foreground)
        .movable(true)
        .default_pos(pos2(
            (screen.max.x - 350.0).max(screen.min.x + 8.0),
            (screen.max.y - 560.0).max(screen.min.y + 8.0),
        ))
        .default_size(vec2(330.0, 450.0))
        .min_size(vec2(280.0, 300.0))
        .resizable(true)
        .open(&mut window_open)
        .show(&ctx, |ui| {
            ui.label("DeepSeek 本地推理 · 已集成在当前 APK");
"""
    new_window = """    // Only the title bar moves the chat window. On touch screens this keeps buttons,
    // text input and scrolling inside the window from being interpreted as a window drag.
    let mut chat_window = egui::Window::new("EffectCraft AI 助手")
        .id(window_id)
        .order(Order::Foreground)
        .movable(true)
        .drag_area(egui::WindowDrag::TitleBar)
        .constrain_to(screen)
        .default_pos(pos2(
            (screen.max.x - 350.0).max(screen.min.x + 8.0),
            (screen.max.y - 560.0).max(screen.min.y + 8.0),
        ))
        .default_size(vec2((screen.width() - 16.0).clamp(240.0, 520.0),
                           (screen.height() - 24.0).clamp(280.0, 860.0)))
        .min_size(vec2(220.0, 260.0))
        .max_size(screen.size())
        .resizable(true);
    if state.full_screen {
        chat_window = chat_window.fixed_rect(screen).movable(false).resizable(false);
    } else if let Some(rect) = restore_for_frame {
        chat_window = chat_window.fixed_rect(rect).movable(true).resizable(true);
    }
    chat_window
        .open(&mut window_open)
        .show(&ctx, |ui| {
            ui.horizontal(|ui| {
                ui.label("DeepSeek 本地推理 · 已集成在当前 APK");
                if ui.button(if state.full_screen { "还原窗口" } else { "全屏" }).clicked() {
                    toggle_full_screen = true;
                }
            });
"""
    source = replace_once(source, old_window, new_window, "AI assistant window builder")
    source = replace_once(
        source,
        """    state.open = window_open;
    if manage_model {""",
        """    state.open = window_open;
    if toggle_full_screen {
        if state.full_screen {
            state.full_screen = false;
        } else {
            state.restore_rect = normal_rect_before;
            state.full_screen = true;
        }
    } else if !state.full_screen && restore_for_frame.is_some() {
        state.restore_rect = None;
    }
    if manage_model {""",
        "AI assistant fullscreen transition",
    )
    source = source.replace(
        "pub(crate) fn show(app: &mut EffectcraftApp, root: &mut egui::Ui) {",
        "/// EFFECTCRAFT_ANDROID_AI_FULLSCREEN_DRAG_V1\npub(crate) fn show(app: &mut EffectcraftApp, root: &mut egui::Ui) {",
        1,
    )
    path.write_text(source, encoding="utf-8")
    print("Added full-screen/restore mode and title-bar-only chat-window dragging.")
    install_ai_edit_workflows()


if __name__ == "__main__":
    main()
