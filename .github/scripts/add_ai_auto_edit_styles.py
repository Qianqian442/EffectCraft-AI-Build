#!/usr/bin/env python3
"""Add reviewed, project-aware GMV and manga auto-edit scripts to the in-app DeepSeek assistant.

The model only generates a script. It does not mutate the project until the user previews
and taps Apply; script.run records the whole edit as a normal undoable scripting operation.
"""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_AI_GMV_MANGA_AUTOCUT_V1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source and old not in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source match, found {count}")
    return source.replace(old, new, 1)


def apply(root: Path) -> None:
    path = root / "crates/ui-egui/src/ai_assistant.rs"
    if not path.is_file():
        raise SystemExit(f"AI assistant source not found: {path}")
    s = path.read_text(encoding="utf-8")
    if MARKER in s:
        print("GMV/Manga reviewed auto-edit is already installed.")
        return

    s = replace_once(
        s,
        "pub(crate) struct State {\n",
        """#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum CutStyle { Gmv, Manga }

impl CutStyle {
    fn label(self) -> &'static str {
        match self { Self::Gmv => "GMV 高燃", Self::Manga => "漫画编辑" }
    }
    fn script_name(self) -> &'static str {
        match self { Self::Gmv => "Ae GMV Auto Edit.jsx", Self::Manga => "Ae Manga Auto Edit.jsx" }
    }
}

pub(crate) struct State {
""",
        "add two AI auto-edit style modes",
    )
    s = replace_once(
        s,
        "    probe_frames: u16,\n",
        "    probe_frames: u16,\n    generated_script: Option<String>,\n    script_requested: bool,\n    generated_style: Option<CutStyle>,\n",
        "add reviewed generated-script state",
    )
    s = replace_once(
        s,
        "            probe_frames: 0,\n",
        "            probe_frames: 0,\n            generated_script: None,\n            script_requested: false,\n            generated_style: None,\n",
        "initialize reviewed script state",
    )

    helpers = r'''
// EFFECTCRAFT_AI_GMV_MANGA_AUTOCUT_V1
fn active_comp_context(session: &effectcraft_engine::Session) -> String {
    let Some(comp) = session.active_comp() else {
        return "当前没有打开合成。请要求用户先打开合成并选中要剪辑的素材图层。".into();
    };
    let selected = &session.state.selected_layers;
    let mut rows = Vec::new();
    for (index, layer) in comp.layers.iter().enumerate().take(25) {
        let is_selected = selected.contains(&layer.id);
        rows.push(format!(
            "{}. {} | {} | selected={} | in={:.2}s | out={:.2}s | start={:.2}s",
            index + 1,
            layer.name,
            layer.source.type_name(),
            is_selected,
            layer.in_point.seconds(),
            layer.out_point.seconds(),
            layer.start_time.seconds(),
        ));
    }
    let selection_count = rows.iter().filter(|row| row.contains("selected=true")).count();
    format!(
        "当前工程上下文：合成尺寸 {}x{}，帧率 {:.3} FPS，时长 {:.2}s，图层 {} 个，已选图层 {} 个。\n图层列表（序号、名称、源类型、选择状态、入点、出点、起点）：\n{}",
        comp.width,
        comp.height,
        comp.frame_rate.as_f64(),
        comp.duration.seconds(),
        comp.layers.len(),
        selection_count,
        if rows.is_empty() { "（空）".into() } else { rows.join("\n") },
    )
}

fn cut_style_prompt(style: CutStyle, context: &str) -> String {
    let look = match style {
        CutStyle::Gmv => r#"GMV 高燃剪辑：先做前 1–2 秒强钩子；按音乐节拍组织快切（通常 0.25–0.9 秒一个节奏单元，高潮处更密）；交替远景/中景/特写；制造速度变化、冲击停帧、推拉/甩镜感、闪白/闪黑和强节奏标题；保留主体可读性，不要整段无意义抖动。优先利用当前合成里已有的视频、图片和音频；若有音频层，先检查其长度并围绕节拍设计；不得假装分析了实际波形或音乐节拍。"#,
        CutStyle::Manga => r#"漫画编辑风格：把现有素材组织成有阅读顺序的漫画分镜；使用黑白/高对比、网点/半调质感、速度线、冲击框、对话气泡、拟声词和章节标题；用推近、停帧、分格式节奏来强调情绪；对白和拟声词必须简洁、留出安全边距；没有原始对白时不要捏造人物说过的话，可用短旁白/标题。若宿主已有网点/漫画类效果才使用该效果，不能编造不存在的效果名。"#,
    };
    format!(r#"你现在执行的是 Ae 的 AI 代剪任务，不是普通问答。目标风格：{}。
{}
{context}

必须生成一份可以在当前工程执行的 JavaScript/JSX 剪辑脚本，而不是只给建议。
输出规则：
1. 先用不超过 5 条简短说明交代剪辑方案，再且只输出一个 jsx fenced code block。
2. 脚本只能操作当前打开的合成和已选图层；若没有选中图层，应优先尝试当前合成的可见素材图层；没有可剪素材时要明确报错，不能新建空壳工程冒充完成。
3. 使用 EffectCraft 已实现的 After Effects 风格脚本对象模型：app.project.activeItem、CompItem、comp.layers、comp.selectedLayers、comp.layer(name/index)、layers.addText、layers.addSolid、layer.transform.position/scale/rotation/opacity、属性 setValueAtTime、layer.startTime/inPoint/outPoint/stretch、app.beginUndoGroup/app.endUndoGroup。只使用你有依据的成员；不要猜测 API。
4. 保留原始素材图层；优先复制或新增图层再剪辑，避免破坏源素材。名称必须有意义且唯一。
5. 所有更改放进一个 try/finally 保护的 undo group，finally 中必须调用 app.endUndoGroup()。脚本开始时验证当前合成存在，失败时 throw new Error("...")。
6. 不得调用网络、File/Folder 文件系统、系统命令、外部进程、eval 或动态代码加载；不得写出工程外的文件。不要下载素材或伪造音乐分析。
7. 不要只生成注释、TODO、占位函数或纯文本分镜。必须实际对当前合成图层进行可见的时间/变换/文字或效果修改。遇到不支持的 API 就省略该部分，不要猜。
8. 脚本应可重复运行：创建新图层使用清晰且带风格前缀的命名；尽量不重复创建同名图层；对空选择、素材不足和不支持的属性给出友好错误。
9. 最终解释必须说明脚本依赖的前提（例如需要先选中素材图层、音乐层若未选中则不会自动分析节拍）。"#, style.label(), look)
}

fn extract_jsx_script(text: &str) -> Option<String> {
    let fence = char::from(96).to_string().repeat(3);
    for tag in ["jsx", "javascript", "js"] {
        let marker = format!("{fence}{tag}");
        if let Some(start) = text.find(&marker) {
            let code_start = text[start + marker.len()..].find('\n').map(|n| start + marker.len() + n + 1)?;
            let end = text[code_start..].find(&fence).map(|n| code_start + n)?;
            let code = text[code_start..end].trim();
            if !code.is_empty() && code.len() <= 64 * 1024 {
                return Some(code.to_string());
            }
        }
    }
    None
}

'''
    s = replace_once(
        s,
        "pub(crate) fn show(app: &mut EffectcraftApp, root: &mut egui::Ui) {\n",
        helpers + "pub(crate) fn show(app: &mut EffectcraftApp, root: &mut egui::Ui) {\n",
        "add project-aware GMV/Manga prompts and JSX extraction",
    )
    s = replace_once(
        s,
        "    let mut send = false;\n    let mut manage_model = false;\n    let mut toggle_full_screen = false;\n    let mut window_open = state.open;\n",
        "    let mut send = false;\n    let mut start_cut: Option<CutStyle> = None;\n    let mut apply_generated = false;\n    let mut discard_generated = false;\n    let mut manage_model = false;\n    let mut toggle_full_screen = false;\n    let mut window_open = state.open;\n",
        "add UI actions for style selection and script review",
    )
    scroll_anchor = """            ui.separator();
            egui::ScrollArea::vertical()
"""
    style_ui = """            ui.separator();
            ui.label("AI 代剪风格（先生成脚本，预览确认后才会修改工程）");
            ui.horizontal_wrapped(|ui| {
                if ui.button("GMV 高燃代剪").clicked() { start_cut = Some(CutStyle::Gmv); }
                if ui.button("漫画编辑风格").clicked() { start_cut = Some(CutStyle::Manga); }
            });
            egui::ScrollArea::vertical()
"""
    s = replace_once(s, scroll_anchor, style_ui, "add GMV and manga style selection buttons")
    notice_anchor = """            if !state.notice.is_empty() {
                ui.colored_label(Color32::from_rgb(210, 145, 35), &state.notice);
            }
"""
    preview_ui = """            if let Some(script) = &state.generated_script {
                ui.separator();
                ui.label("代剪脚本预览（尚未执行）");
                egui::ScrollArea::vertical().max_height(120.0).show(ui, |ui| {
                    ui.monospace(script);
                });
                ui.horizontal_wrapped(|ui| {
                    if ui.button("应用到当前工程").clicked() { apply_generated = true; }
                    if ui.button("放弃脚本").clicked() { discard_generated = true; }
                });
            }
"""+notice_anchor
    s = replace_once(s, notice_anchor, preview_ui, "show generated script preview and approval controls")

    s = replace_once(
        s,
        "    if manage_model {\n        match open_ai_plugin_manager()",
        """    if discard_generated {
        state.generated_script = None;
        state.script_requested = false;
        state.generated_style = None;
        state.notice = "已放弃本次 AI 代剪脚本，工程未修改。".into();
    }
    if let Some(style) = start_cut {
        let context = active_comp_context(&app.session);
        state.generated_script = None;
        state.generated_style = Some(style);
        state.script_requested = true;
        state.input = cut_style_prompt(style, &context);
        start_request(state);
        if state.pending.is_none() {
            state.script_requested = false;
        }
    }
    if apply_generated {
        if let (Some(script), Some(style)) = (state.generated_script.take(), state.generated_style) {
            let result = app.session.execute(
                "script.run",
                serde_json::json!({"code": script.clone(), "name": style.script_name()}),
            );
            match result {
                Ok(value) if value.get("error").is_some_and(|e| !e.is_null()) => {
                    let message = value["error"]["message"].as_str().unwrap_or("脚本执行失败").to_string();
                    state.notice = format!("AI 代剪未完成：{message}");
                    state.generated_script = Some(script);
                }
                Ok(_) => {
                    state.lines.push(ChatLine { role: "assistant", text: format!("{}脚本已应用到当前工程。整个剪辑操作由一个脚本撤销组管理，可使用撤回恢复。", style.label()) });
                    state.notice = "AI 代剪脚本已应用。需要回退时使用撤回。".into();
                    state.generated_style = None;
                }
                Err(error) => {
                    state.notice = format!("AI 代剪脚本未能执行：{error}");
                    state.generated_script = Some(script);
                }
            }
        }
    }
    if manage_model {
        match open_ai_plugin_manager()""";


    old_success = """        Ok(Some(response)) => {
            let text = if let Some(message) = response.strip_prefix("ERROR: ") {
                state.notice = message.to_string();
                message.to_string()
            } else {
                response
            };
            state.lines.push(ChatLine {
                role: "assistant",
                text,
            });
            state.pending = None;
            ctx.request_repaint();
        }"""
    new_success = """        Ok(Some(response)) => {
            let text = if let Some(message) = response.strip_prefix("ERROR: ") {
                state.notice = message.to_string();
                message.to_string()
            } else {
                response
            };
            if state.script_requested {
                state.generated_script = extract_jsx_script(&text);
                if state.generated_script.is_some() {
                    state.notice = "剪辑脚本已生成并显示预览。未点击“应用到当前工程”前，工程不会被修改。".into();
                } else {
                    state.notice = "AI 没有返回可执行的 JSX 代码块。请重新生成，或补充当前素材选择。".into();
                    state.generated_style = None;
                }
                state.script_requested = false;
            }
            state.lines.push(ChatLine {
                role: "assistant",
                text,
            });
            state.pending = None;
            ctx.request_repaint();
        }"""
    s = replace_once(s, old_success, new_success, "extract JSX only after a requested auto-edit response")

    s = replace_once(
        s,
        "        .rev()\\n        .take(8)\\n",
        "        .rev()\\n        .take(if state.script_requested { 1 } else { 8 })\\n",
        "keep code-generation context focused on the active project brief",
    )

    error_anchor = """        Err(error) => {
            state.lines.push(ChatLine {
                role: "assistant",
                text: error.clone(),
            });
            state.notice = error;
            state.pending = None;
            ctx.request_repaint();
        }"""
    error_replacement = """        Err(error) => {
            state.lines.push(ChatLine {
                role: "assistant",
                text: error.clone(),
            });
            state.notice = error;
            state.pending = None;
            state.script_requested = false;
            state.generated_style = None;
            ctx.request_repaint();
        }"""
    s = replace_once(s, error_anchor, error_replacement, "clear auto-edit state on inference failure")

    path.write_text(s, encoding="utf-8")
    print("Added GMV high-energy and manga auto-edit styles.")
    print("The assistant receives the active composition and layer summary, generates JSX, shows the script, and applies it only after an explicit user tap.")


def main() -> None:
    root = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    if not root.is_dir():
        raise SystemExit("EFFECTCRAFT_DIR must point to the checked-out EffectCraft source.")
    apply(root)


if __name__ == "__main__":
    main()
