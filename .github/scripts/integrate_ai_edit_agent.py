#!/usr/bin/env python3
"""Add a guarded, undoable AI editing mode to the existing assistant window."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_AI_EDIT_AGENT_V1"


def once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {count}")
    return source.replace(old, new, 1)


RUST_AGENT = r'''
// EFFECTCRAFT_AI_EDIT_AGENT_V1
// AI actions are restricted to checked, undoable editor commands. No shell, file,
// script, project-open/save, network, export or external-app command is exposed.
#[derive(Clone)]
struct AgentCheckpoint {
    project: std::sync::Arc<effectcraft_engine::project::Project>,
    history: effectcraft_engine::History,
    revision: u64,
    ime_revision: u64,
    editor_state: effectcraft_engine::EditorState,
    journal_len: usize,
    event_len: usize,
}

impl AgentCheckpoint {
    fn capture(session: &effectcraft_engine::Session) -> Self {
        Self {
            project: session.project.clone(),
            history: session.history.clone(),
            revision: session.revision,
            ime_revision: session.ime_revision,
            editor_state: session.state.clone(),
            journal_len: session.journal.len(),
            event_len: session.events.len(),
        }
    }

    fn restore(self, session: &mut effectcraft_engine::Session) {
        session.project = self.project;
        session.history = self.history;
        session.revision = self.revision;
        session.ime_revision = self.ime_revision;
        session.state = self.editor_state;
        session.journal.truncate(self.journal_len);
        session.events.truncate(self.event_len);
    }
}

const AGENT_ALLOWED_COMMANDS: &[&str] = &[
    // Composition and complete project/timeline asset access.
    "comp.settings", "comp.workArea", "comp.trimToWorkArea", "comp.addMarker",
    "comp.setPosterTime", "comp.setSwitch", "comp.deleteAllMarkers",
    "project.select", "project.rename", "project.move", "project.setLabel",
    "project.setComment", "project.duplicate", "project.usage", "project.usedIn",
    // Existing media and all editable timeline layers.
    "layer.addItem", "layer.replaceSource", "layer.select", "layer.selectNext",
    "layer.selectPrevious", "layer.extendSelectionNext", "layer.extendSelectionPrevious",
    "layer.newText", "layer.newSolid", "layer.newNull", "layer.newShape",
    "layer.newAdjustment", "layer.rename", "layer.setComment", "layer.setSwitch",
    "layer.setBlendMode", "layer.setParent", "layer.setTrackMatte",
    "layer.timing", "layer.moveInToStart", "layer.moveOutToEnd",
    "layer.moveEarlier", "layer.moveLater", "layer.moveEarlier10", "layer.moveLater10",
    "layer.slip", "layer.slipBack", "layer.slipForward", "layer.arrange",
    "layer.precompose", "layer.addMask", "layer.setMask", "layer.addShapeItem",
    "layer.setText", "layer.transform", "layer.delete",
    // Properties, keyframes, easing, spatial handles and animation.
    "prop.get", "prop.set", "prop.toggleAnimation", "prop.addKey", "prop.toggleKey",
    "prop.reset", "prop.select", "prop.deselect",
    "keys.select", "keys.move", "keys.delete", "keys.easyEase",
    "keys.easyEaseIn", "keys.easyEaseOut", "keys.toggleHold", "keys.setMuted",
    "keys.interpolation", "keys.velocity", "keys.transform",
    "keys.setSpatialTangents", "keys.exponentialScale",
    // All effects returned by effect.list can be applied; existing effect stacks stay editable.
    "effect.apply", "effect.applyLast", "effect.removeAll", "effect.remove",
    "effect.toggle", "effect.setLabel", "effect.reorder", "effect.duplicate",
    "effect.copy", "effect.paste", "effect.reset", "effect.swapTintColors",
    // Masks and editable mask vertices.
    "mask.new", "mask.addVertex", "mask.setVertex", "mask.setClosed",
    "mask.selectVertices", "mask.moveVertices", "mask.deleteVertices",
    "mask.convertVertex", "mask.insertVertex", "mask.featherPoint.add",
    "mask.featherPoint.set", "mask.featherPoint.remove", "mask.featherPoint.list",
    "mask.remove", "mask.removeAll",
];

fn agent_context(session: &mut effectcraft_engine::Session) -> String {
    use serde_json::json;

    let summary = session.execute("project.summary", json!({}))
        .unwrap_or_else(|error| json!({"readError": error.to_string()}));
    let active_comp = summary.get("activeComp").cloned().unwrap_or(serde_json::Value::Null);
    let comp = if active_comp.is_null() {
        json!({"notice": "No active composition"})
    } else {
        session.execute("comp.info", json!({"comp": active_comp}))
            .unwrap_or_else(|error| json!({"readError": error.to_string()}))
    };

    // Every Project-panel asset and every layer in the active composition is included.
    let items = summary.get("items").and_then(serde_json::Value::as_array)
        .map(|rows| rows.iter().map(|item| json!({
            "id": item.get("id"), "name": item.get("name"), "type": item.get("type"),
            "duration": item.get("duration"), "size": item.get("size"),
            "problem": item.get("problem"), "parent": item.get("parent")
        })).collect::<Vec<_>>()).unwrap_or_default();

    let layers = comp.get("layers").and_then(serde_json::Value::as_array);
    let mut layer_briefs = Vec::new();
    if let Some(rows) = layers {
        for layer in rows {
            layer_briefs.push(json!({
                "id": layer.get("id"), "index": layer.get("index"),
                "name": layer.get("name"), "type": layer.get("type"),
                "in": layer.get("in"), "out": layer.get("out"),
                "start": layer.get("start"), "stretch": layer.get("stretch"),
                "blendMode": layer.get("blendMode"), "parent": layer.get("parent"),
                "trackMatte": layer.get("trackMatte"), "switches": layer.get("switches")
            }));
        }
    }

    // Property trees are fetched for selected layers after each applied batch. This
    // enables a follow-up pass to configure newly added effect parameters without
    // stuffing every unselected layer's entire tree into the limited mobile context.
    let mut layer_trees = Vec::new();
    let mut detail_ids: Vec<u64> = session.state.selected_layers.iter()
        .map(|id| id.0).collect();
    if detail_ids.is_empty() {
        if let Some(id) = layers.and_then(|rows| rows.first())
            .and_then(|layer| layer.get("id")).and_then(serde_json::Value::as_u64) {
            detail_ids.push(id);
        }
    }
    for id in detail_ids.into_iter().take(8) {
        if let Ok(tree) = session.execute(
            "layer.tree",
            json!({"comp": active_comp, "layer": id, "depth": 3})
        ) {
            layer_trees.push(tree);
        }
    }

    // Present every available built-in and already-loaded plug-in effect. Effect
    // parameter values are fetched for the selected layer in the next planning pass.
    let effect_rows = session.execute("effect.list", json!({})).unwrap_or_else(|_| json!([]));
    let effects = effect_rows.as_array()
        .map(|rows| rows.iter().map(|effect| json!({
            "id": effect.get("id"), "name": effect.get("name"),
            "category": effect.get("category"), "gpu": effect.get("gpu"),
            "float": effect.get("float")
        })).collect::<Vec<_>>())
        .unwrap_or_default();

    let capabilities = session.execute("app.capabilities", json!({}))
        .unwrap_or_else(|_| json!({}));
    let plugin_rows = session.execute("effect.plugins.list", json!({}))
        .unwrap_or_else(|_| json!({"plugins": []}));
    let plugins = plugin_rows.get("plugins").and_then(serde_json::Value::as_array)
        .map(|rows| rows.iter().map(|plugin| json!({
            "id": plugin.get("id"), "name": plugin.get("name"),
            "category": plugin.get("category"), "version": plugin.get("version")
        })).collect::<Vec<_>>()).unwrap_or_default();

    let mut schemas = Vec::new();
    for command in AGENT_ALLOWED_COMMANDS {
        if let Ok(description) = session.execute("command.describe", json!({"command": command})) {
            schemas.push(json!({
                "id": description.get("id"),
                "label": description.get("label"),
                "params": description.get("params"),
                "enabled": description.get("enabled"),
                "undoable": description.get("undoable")
            }));
        }
    }

    serde_json::to_string(&json!({
        "project": {
            "dirty": summary.get("dirty"),
            "bitDepth": summary.get("bitDepth"),
            "renderer": summary.get("renderer"),
            "items": items,
            "activeComp": summary.get("activeComp"),
            "time": summary.get("time"),
            "selectedLayers": summary.get("selectedLayers")
        },
        "activeComposition": {
            "id": comp.get("id"), "name": comp.get("name"),
            "width": comp.get("width"), "height": comp.get("height"),
            "frameRate": comp.get("frameRate"), "duration": comp.get("duration"),
            "workArea": comp.get("workArea"),
            "layers": layer_briefs,
            "selectedLayerPropertyAndEffectTrees": layer_trees
        },
        "effectCapabilities": capabilities.get("effects"),
        "availableEffects": effects,
        "loadedEffectPlugins": plugins,
        "allowedCommandSchemas": schemas
    })).unwrap_or_else(|_| "{}".to_string())
}

fn agent_prompt(context: &str, request: &str, supplements: &[String], prior_summary: &str, source_results: &str) -> String {
    let extra = supplements.iter()
        .enumerate()
        .map(|(index, item)| format!("{}、{}", index + 1, item))
        .collect::<Vec<_>>()
        .join("\n");
    format!(
        "你是 Ae 手机视频编辑器的代剪执行规划器。你必须依据提供的当前工程数据制定可执行编辑计划。\n\
         用户本次要求：\n{}\n\
         补充要求：\n{}\n\
         已完成批次摘要：\n{}\n\
         当前工程与可用命令/参数 JSON Schema：\n{}\n\
         后台联网检索结果（可能为空或受平台限制）：\n{}\n\
         只有 available=true 的结果才可作为参考；必须保留来源名称和原始链接，不得编造素材。\n\
         约束：只允许使用提供的 allowedCommandSchemas 中出现的命令 ID；每项参数必须严格符合其 schema；\
         只引用当前工程中真实存在的素材、合成、图层和属性；不臆造素材 ID、图层 ID、属性 UID 或效果 ID；\
         不调用脚本、文件、项目打开/保存、导出、系统权限或外部应用命令；\
         不删除图层、素材或工程文件；\
         尽可能用非破坏性图层、关键帧、裁剪和效果来完成要求；不支持的要求放在 summary 里说明，不能伪造完成。\
         每批最多 32 个操作。对于剪辑，请优先复用现有素材与图层，保持用户原工程可编辑。\n\
         允许分多轮执行：例如先添加效果/选择图层，再在下一轮读取更新后的选中图层属性树并设置参数；\
         每轮必须只做当前状态下可确认的操作，完成一轮后重新检查工程，禁止重复已经完成的操作；\
         只有确认所有可执行要求均已满足，或剩余要求确实不受支持时，才返回空 operations。\n\
         只输出一个 JSON 对象，禁止 Markdown 代码围栏、解释性前后缀，格式：\
         {{\"summary\":\"中文概述\",\"operations\":[{{\"command\":\"允许的命令ID\",\"params\":{{}}}}]}}。\n\
         如果无需修改，operations 返回空数组，并在 summary 解释原因。",
        request, extra, prior_summary, context, source_results
    )
}
fn submit_agent_prompt(state: &mut State, prompt: &str) -> Result<(), String> {
    let id = REQUEST_ID.fetch_add(1, Ordering::Relaxed).to_string();
    match ai_plugin_submit(&id, prompt) {
        Ok(true) => {
            state.pending = Some(id);
            state.agent_waiting_plan = true;
            Ok(())
        }
        Ok(false) => Err("本地 AI 推理服务没有接受代剪任务，请检查模型状态。".into()),
        Err(error) => Err(format!("无法启动代剪规划：{error}")),
    }
}

fn start_agent_request(session: &mut effectcraft_engine::Session, state: &mut State) {
    let request = state.input.trim().to_string();
    if request.is_empty() || state.pending.is_some() || state.agent_active {
        return;
    }
    if state.plugin_installed != Some(true) {
        state.notice = "请先准备本地 AI 模型，再使用代剪模式。".into();
        return;
    }
    state.lines.push(ChatLine { role: "user", text: request.clone() });
    state.input.clear();
    state.agent_checkpoint = Some(AgentCheckpoint::capture(session));
    state.agent_active = true;
    state.agent_waiting_plan = false;
    state.agent_plan.clear();
    state.agent_step = 0;
    state.agent_supplements.clear();
    state.agent_replans = 0;
    state.agent_summary.clear();
    state.agent_request_text = request.clone();
    state.agent_search_result.clear();
    if needs_source_search(&request) {
        let id = REQUEST_ID.fetch_add(1, Ordering::Relaxed).to_string();
        match ai_search_submit(&id, &request) {
            Ok(true) => {
                state.agent_search_pending = Some(id);
                state.agent_waiting_search = true;
                state.notice = "正在后台搜索公开素材来源，不会跳转页面…".into();
            }
            Ok(false) => {
                state.agent_search_result = "搜索服务暂不可用；继续使用当前工程素材。".into();
                submit_agent_model(session, state, &request);
            }
            Err(error) => {
                state.agent_search_result = format!("后台搜索不可用：{error}；继续使用当前工程素材。");
                submit_agent_model(session, state, &request);
            }
        }
    } else {
        submit_agent_model(session, state, &request);
    }
}

fn submit_agent_model(session: &mut effectcraft_engine::Session, state: &mut State, request: &str) {
    state.agent_waiting_search = false;
    let context = agent_context(session);
    let prompt = agent_prompt(&context, request, &[], "", &state.agent_search_result);
    if let Err(error) = submit_agent_prompt(state, &prompt) {
        fail_agent(session, state, error);
    } else {
        state.notice = "正在分析工程与剪辑要求…".into();
    }
}

fn needs_source_search(request: &str) -> bool {
    let lower = request.to_lowercase();
    ["搜索", "快手", "抖音", "哔哩哔哩", "b站", "百度", "找素材", "参考视频", "参考教程"]
        .iter().any(|term| lower.contains(term))
}

fn poll_agent_search(state: &mut State, ctx: &egui::Context) {
    let Some(id) = state.agent_search_pending.clone() else { return; };
    match ai_search_poll(&id) {
        Ok(Some(result)) => {
            state.agent_search_result = result.chars().take(1300).collect();
            state.agent_search_pending = None;
            ctx.request_repaint();
        }
        Ok(None) => ctx.request_repaint_after(Duration::from_millis(250)),
        Err(error) => {
            state.agent_search_result = format!("后台搜索未完成：{error}");
            state.agent_search_pending = None;
            ctx.request_repaint();
        }
    }
}

fn add_agent_supplement(state: &mut State) {
    let supplement = state.input.trim().to_string();
    if supplement.is_empty() || !state.agent_active {
        return;
    }
    state.lines.push(ChatLine { role: "user", text: format!("补充：{supplement}") });
    state.agent_supplements.push(supplement);
    state.input.clear();
    state.notice = "补充要求已加入当前代剪任务。".into();
}

fn parse_agent_plan(text: &str) -> Result<(String, Vec<(String, serde_json::Value)>), String> {
    let clean = text.trim();
    let start = clean.find('{').ok_or_else(|| "AI 没有返回可执行的 JSON 计划。".to_string())?;
    let end = clean.rfind('}').ok_or_else(|| "AI 的代剪计划 JSON 不完整。".to_string())?;
    if end < start {
        return Err("AI 的代剪计划 JSON 不完整。".into());
    }
    let root: serde_json::Value = serde_json::from_str(&clean[start..=end])
        .map_err(|error| format!("代剪计划格式错误：{error}"))?;
    let summary = root.get("summary").and_then(serde_json::Value::as_str)
        .unwrap_or("已生成剪辑计划。").to_string();
    let operations = root.get("operations").and_then(serde_json::Value::as_array)
        .ok_or_else(|| "代剪计划缺少 operations 操作数组。".to_string())?;
    if operations.len() > 32 {
        return Err("本批代剪操作超过安全上限（32 项），已拒绝执行。".into());
    }
    let mut result = Vec::with_capacity(operations.len());
    for operation in operations {
        let command = operation.get("command").and_then(serde_json::Value::as_str)
            .ok_or_else(|| "代剪操作缺少命令名称。".to_string())?;
        if !AGENT_ALLOWED_COMMANDS.contains(&command) {
            return Err(format!("代剪计划包含未授权的编辑命令：{command}"));
        }
        let params = operation.get("params").cloned().unwrap_or_else(|| serde_json::json!({}));
        if !params.is_object() {
            return Err(format!("代剪命令 {command} 的参数必须是 JSON 对象。"));
        }
        result.push((command.to_string(), params));
    }
    Ok((summary, result))
}

fn process_agent_plan(session: &mut effectcraft_engine::Session, state: &mut State) {
    state.agent_waiting_plan = false;
    let response = state.lines.iter().rev()
        .find(|line| line.role == "assistant")
        .map(|line| line.text.clone())
        .unwrap_or_default();
    match parse_agent_plan(&response) {
        Ok((summary, operations)) => {
            state.agent_summary = summary;
            state.agent_plan = operations;
            state.agent_step = 0;
            state.notice = if state.agent_plan.is_empty() {
                state.agent_summary.clone()
            } else {
                format!("剪辑计划已就绪，共 {} 项；开始逐项应用。", state.agent_plan.len())
            };
            if state.agent_plan.is_empty() {
                finish_agent_batch(session, state);
            }
        }
        Err(error) => fail_agent(session, state, error),
    }
}

fn finish_agent_batch(session: &mut effectcraft_engine::Session, state: &mut State) {
    // An executed non-empty batch always triggers a fresh project read and another
    // planning pass. This is how the agent discovers UIDs/schema for effects it just
    // inserted, then safely configures their properties in a separate undoable pass.
    let has_unapplied_followup = !state.agent_plan.is_empty();
    let has_supplements = !state.agent_supplements.is_empty();
    if has_unapplied_followup || has_supplements {
        if state.agent_replans >= 12 {
            fail_agent(session, state, "代剪分阶段执行达到安全上限，已回滚本次任务。".into());
            return;
        }
        let supplements = std::mem::take(&mut state.agent_supplements);
        let request = if supplements.is_empty() {
            "请重新读取当前工程，继续完成最初的剪辑要求；不要重复已经应用的操作。"
        } else {
            "请结合补充要求和当前工程状态继续完成剪辑。不要重复已经完成的操作。"
        };
        let context = agent_context(session);
        let prompt = agent_prompt(&context, request, &supplements, &state.agent_summary, &state.agent_search_result);
        state.agent_replans += 1;
        if let Err(error) = submit_agent_prompt(state, &prompt) {
            fail_agent(session, state, error);
        } else {
            state.agent_plan.clear();
            state.agent_step = 0;
            state.notice = "已更新工程状态，正在继续下一轮编辑…".into();
        }
        return;
    }

    state.agent_active = false;
    state.agent_waiting_plan = false;
    state.agent_checkpoint = None;
    state.agent_plan.clear();
    state.agent_step = 0;
    state.notice = format!("代剪已完成：{}", state.agent_summary);
    state.lines.push(ChatLine {
        role: "assistant",
        text: format!("代剪批次完成。{}", state.agent_summary),
    });
}

fn run_agent_tick(session: &mut effectcraft_engine::Session, state: &mut State, ctx: &egui::Context) {
    if state.pending.is_some() || state.agent_waiting_plan || state.agent_waiting_search || state.agent_search_pending.is_some() || !state.agent_active {
        return;
    }
    if state.agent_step >= state.agent_plan.len() {
        finish_agent_batch(session, state);
        ctx.request_repaint();
        return;
    }
    let (command, params) = state.agent_plan[state.agent_step].clone();
    match session.execute_checked(&command, params) {
        Ok(_) => {
            state.agent_step += 1;
            state.notice = format!("代剪正在应用第 {}/{} 项…", state.agent_step, state.agent_plan.len());
            ctx.request_repaint_after(Duration::from_millis(32));
        }
        Err(error) => fail_agent(session, state, format!("第 {} 项编辑未能应用：{error}", state.agent_step + 1)),
    }
}

fn fail_agent(session: &mut effectcraft_engine::Session, state: &mut State, reason: String) {
    if let Some(checkpoint) = state.agent_checkpoint.take() {
        checkpoint.restore(session);
    }
    state.pending = None;
    state.agent_active = false;
    state.agent_waiting_plan = false;
    state.agent_waiting_search = false;
    state.agent_search_pending = None;
    state.agent_plan.clear();
    state.agent_supplements.clear();
    state.agent_step = 0;
    state.notice = format!("代剪未完成，已恢复本次任务前的工程状态：{reason}");
    state.lines.push(ChatLine {
        role: "assistant",
        text: state.notice.clone(),
    });
}

#[cfg(target_os = "android")]
fn ai_search_submit(request_id: &str, query: &str) -> Result<bool, String> {
    with_android_vm(|vm| {
        vm.attach_current_thread(|env| -> jni::errors::Result<bool> {
            let class = env.load_class(jni::jni_str!("com.artcraft.effectcraft.aiassistant.SourceSearchService"))?;
            let id = env.new_string(request_id)?;
            let query = env.new_string(query)?;
            Ok(env.call_static_method(
                &class,
                jni::jni_str!("submitAiSearch"),
                jni::jni_sig!("(Ljava/lang/String;Ljava/lang/String;)Z"),
                &[jni::objects::JValue::Object(&id), jni::objects::JValue::Object(&query)],
            )?.z()?)
        }).map_err(|error| error.to_string())
    })
}

#[cfg(not(target_os = "android"))]
fn ai_search_submit(_request_id: &str, _query: &str) -> Result<bool, String> {
    Err("后台素材检索仅在 Android 版本中启用。".into())
}

#[cfg(target_os = "android")]
fn ai_search_poll(request_id: &str) -> Result<Option<String>, String> {
    with_android_vm(|vm| {
        vm.attach_current_thread(|env| -> jni::errors::Result<Option<String>> {
            let class = env.load_class(jni::jni_str!("com.artcraft.effectcraft.aiassistant.SourceSearchService"))?;
            let id = env.new_string(request_id)?;
            let object = env.call_static_method(
                &class,
                jni::jni_str!("pollAiSearch"),
                jni::jni_sig!("(Ljava/lang/String;)Ljava/lang/String;"),
                &[jni::objects::JValue::Object(&id)],
            )?.l()?;
            if object.is_null() { return Ok(None); }
            let result = env.as_cast::<jni::objects::JString>(&object)?;
            Ok(Some(result.to_string()))
        }).map_err(|error| error.to_string())
    })
}

#[cfg(not(target_os = "android"))]
fn ai_search_poll(_request_id: &str) -> Result<Option<String>, String> {
    Err("后台素材检索仅在 Android 版本中启用。".into())
}

fn cancel_agent(session: &mut effectcraft_engine::Session, state: &mut State) {
    if state.agent_active {
        fail_agent(session, state, "用户取消了代剪任务。".into());
    }
}
'''


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    path = root / "crates/ui-egui/src/ai_assistant.rs"
    if not path.is_file():
        raise SystemExit("Generated AI assistant source is missing")
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        print("AI edit agent is already integrated.")
        return

    source = once(
        source,
        "    probe_frames: u16,\n",
        "    probe_frames: u16,\n"
        "    agent_mode: bool,\n"
        "    agent_active: bool,\n"
        "    agent_waiting_plan: bool,\n"
        "    agent_checkpoint: Option<AgentCheckpoint>,\n"
        "    agent_plan: Vec<(String, serde_json::Value)>,\n"
        "    agent_step: usize,\n"
        "    agent_supplements: Vec<String>,\n"
        "    agent_summary: String,\n"
        "    agent_replans: u8,\n"
        "    agent_waiting_search: bool,\n"
        "    agent_search_pending: Option<String>,\n"
        "    agent_search_result: String,\n"
        "    agent_request_text: String,\n",
        "AI edit agent state",
    )
    source = once(
        source,
        "            probe_frames: 0,\n",
        "            probe_frames: 0,\n"
        "            agent_mode: false,\n"
        "            agent_active: false,\n"
        "            agent_waiting_plan: false,\n"
        "            agent_checkpoint: None,\n"
        "            agent_plan: Vec::new(),\n"
        "            agent_step: 0,\n"
        "            agent_supplements: Vec::new(),\n"
        "            agent_summary: String::new(),\n"
        "            agent_replans: 0,\n"
        "            agent_waiting_search: false,\n"
        "            agent_search_pending: None,\n"
        "            agent_search_result: String::new(),\n"
        "            agent_request_text: String::new(),\n",
        "AI edit agent defaults",
    )
    source = once(
        source,
        "pub(crate) fn show(app: &mut EffectcraftApp, root: &mut egui::Ui) {\n",
        "pub(crate) fn show(app: &mut EffectcraftApp, root: &mut egui::Ui) {\n",
        "AI edit agent show anchor",
    )
    source = once(
        source,
        "    poll_result(state, &ctx);\n",
        "    poll_result(state, &ctx);\n"
        "    poll_agent_search(state, &ctx);\n"
        "    if state.agent_active && state.agent_waiting_search && state.agent_search_pending.is_none() {\n"
        "        let request = state.agent_request_text.clone();\n"
        "        submit_agent_model(&mut app.session, state, &request);\n"
        "    }\n"
        "    if state.agent_active && state.agent_waiting_plan && state.pending.is_none() {\n"
        "        process_agent_plan(&mut app.session, state);\n"
        "    }\n"
        "    if state.agent_active && !state.agent_waiting_plan && state.pending.is_none() {\n"
        "        run_agent_tick(&mut app.session, state, &ctx);\n"
        "    }\n",
        "AI edit agent polling",
    )
    source = once(
        source,
        "    let mut send = false;\n",
        "    let mut send = false;\n"
        "    let mut start_agent = false;\n"
        "    let mut supplement_agent = false;\n"
        "    let mut cancel_agent_task = false;\n",
        "AI edit agent button actions",
    )
    mode_switch = (
        "            ui.horizontal(|ui| {\n"
        "                ui.add_enabled_ui(!state.agent_active, |ui| {\n"
        "                    ui.selectable_value(&mut state.agent_mode, false, \"普通对话\");\n"
        "                    ui.selectable_value(&mut state.agent_mode, true, \"代剪模式\");\n"
        "                });\n"
        "            });\n"
    )
    mode_anchors = (
        "            ui.label(\"Qwen3 4B 本地推理 · 已集成在当前 APK\");\n",
        "            ui.label(\"DeepSeek 本地推理 · 插件通过 ZIP 导入\");\n",
    )
    mode_anchor = next((anchor for anchor in mode_anchors if anchor in source), None)
    if mode_anchor is None:
        raise SystemExit("AI edit mode switch: current Qwen3/legacy assistant heading was not found")
    source = once(source, mode_anchor, mode_anchor + mode_switch, "AI edit mode switch")
    old_send = '''            ui.horizontal(|ui| {
                if ui.add_enabled(
                    state.pending.is_none() && !state.input.trim().is_empty(),
                    egui::Button::new("发送"),
                ).clicked() {
                    send = true;
                }
                if ui.button("清空对话").clicked() {
                    state.lines.clear();
                }
            });'''
    new_send = '''            ui.horizontal(|ui| {
                if state.agent_mode {
                    let action_label = if state.agent_active { "补充信息" } else { "一键代剪" };
                    if ui.add_enabled(
                        !state.input.trim().is_empty() && (state.agent_active || state.pending.is_none()),
                        egui::Button::new(action_label),
                    ).clicked() {
                        if state.agent_active {
                            supplement_agent = true;
                        } else {
                            start_agent = true;
                        }
                    }
                    if state.agent_active && ui.button("取消代剪").clicked() {
                        cancel_agent_task = true;
                    }
                } else if ui.add_enabled(
                    state.pending.is_none() && !state.input.trim().is_empty(),
                    egui::Button::new("发送"),
                ).clicked() {
                    send = true;
                }
                if ui.button("清空对话").clicked() && !state.agent_active {
                    state.lines.clear();
                }
            });'''
    source = once(source, old_send, new_send, "AI send button mode switch")
    source = once(
        source,
        "    state.open = window_open;\n",
        "    state.open = window_open;\n"
        "    if cancel_agent_task {\n"
        "        cancel_agent(&mut app.session, state);\n"
        "    }\n"
        "    if supplement_agent {\n"
        "        add_agent_supplement(state);\n"
        "    }\n"
        "    if start_agent {\n"
        "        start_agent_request(&mut app.session, state);\n"
        "    }\n",
        "AI edit action dispatch",
    )
    source = once(
        source,
        "fn start_request(state: &mut State) {\n",
        RUST_AGENT + "\nfn start_request(state: &mut State) {\n",
        "AI edit agent implementation insertion",
    )
    source = once(
        source,
        '.hint_text("输入你不懂的功能或操作…")',
        '.hint_text(if state.agent_mode { "描述你希望 Ae 完成的剪辑要求…" } else { "输入你不懂的功能或操作…" })',
        "AI edit mode input hint",
    )
    path.write_text(source, encoding="utf-8")
    print("Integrated a guarded, checkpointed AI edit agent into the existing assistant UI.")


if __name__ == "__main__":
    main()
