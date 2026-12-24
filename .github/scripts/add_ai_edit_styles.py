#!/usr/bin/env python3
from __future__ import annotations
import os
from pathlib import Path
MARK="AE_AI_GMV_COMIC_WORKFLOWS_V1"

def replace1(s, old, new, label):
    n=s.count(old)
    if n!=1: raise SystemExit(f"{label}: expected one anchor, found {n}")
    return s.replace(old,new,1)

def main():
    root=Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    ui=root/"crates/ui-egui/src/ai_assistant.rs"
    if not ui.is_file(): raise SystemExit(f"AI UI missing: {ui}")
    s=ui.read_text(encoding="utf-8")
    if MARK not in s:
        s=replace1(s,"use egui::{Color32, Id, Order, Sense, pos2, vec2};\n","use egui::{Color32, Id, Order, Sense, pos2, vec2};\nuse serde_json::json;\n","JSON import")
        s=replace1(s,"    let mut send = false;\n    let mut manage_model = false;\n","    let mut send = false;\n    let mut do_gmv = false;\n    let mut do_comic = false;\n    let mut do_cut = false;\n    let mut manage_model = false;\n","action state")
        old='''            ui.horizontal(|ui| {
                if ui.add_enabled(
                    state.pending.is_none() && !state.input.trim().is_empty(),
                    egui::Button::new("发送"),
                ).clicked() {
                    send = true;
                }
                if ui.button("清空对话").clicked() {
                    state.lines.clear();
                }
            });
'''
        new='''            // AE_AI_GMV_COMIC_WORKFLOWS_V1
            ui.label("AI 代剪 · 先选中时间轴素材");
            ui.horizontal_wrapped(|ui| {
                if ui.add_enabled(state.pending.is_none(), egui::Button::new("GMV 风格代剪")).clicked() { do_gmv = true; }
                if ui.add_enabled(state.pending.is_none(), egui::Button::new("漫画风格代剪")).clicked() { do_comic = true; }
                if ui.add_enabled(state.pending.is_none(), egui::Button::new("AI 自动切镜")).clicked() { do_cut = true; }
            });
            ui.horizontal(|ui| {
                if ui.add_enabled(state.pending.is_none() && !state.input.trim().is_empty(), egui::Button::new("发送")).clicked() { send = true; }
                if ui.button("清空对话").clicked() { state.lines.clear(); }
            });
'''
        s=replace1(s,old,new,"style buttons")
        old='''    if manage_model {
        match open_ai_plugin_manager() {
            Ok(()) => state.notice = "已打开本地 DeepSeek 模型管理。".into(),
            Err(error) => state.notice = error,
        }
    }
    if send {
'''
        new='''    if do_gmv { ai_apply_style(&mut app.session, true, state); }
    if do_comic { ai_apply_style(&mut app.session, false, state); }
    if do_cut { ai_cut_scenes(&mut app.session, state); }
    if manage_model {
        match open_ai_plugin_manager() {
            Ok(()) => state.notice = "已打开本地 DeepSeek 模型管理。".into(),
            Err(error) => state.notice = error,
        }
    }
    if send {
'''
        s=replace1(s,old,new,"style dispatch")
        s += r'''

fn ai_report(state: &mut State, result: Result<String, String>) {
    match result {
        Ok(message) => { state.lines.push(ChatLine { role: "assistant", text: message.clone() }); state.notice = message; }
        Err(error) => state.notice = error,
    }
}

fn ai_apply_style(session: &mut effectcraft_engine::Session, gmv: bool, state: &mut State) {
    let result = (|| -> Result<String, String> {
        let cid = session.state.active_comp.ok_or_else(|| "请先打开合成。".to_string())?;
        let selected = session.state.selected_layers.clone();
        if selected.is_empty() { return Err("请先在时间轴选中要代剪的视频/图片图层。".into()); }
        let comp = session.project.comp(cid).ok_or_else(|| "当前合成不存在。".to_string())?;
        let rows: Vec<(u64,f64,f64)> = comp.layers.iter().filter(|l| selected.contains(&l.id))
            .map(|l| (l.id.0,l.in_point.seconds(),l.out_point.seconds())).collect();
        if rows.is_empty() { return Err("没有找到有效的选中图层。".into()); }
        let ids: Vec<u64> = rows.iter().map(|(id,_,_)| *id).collect();
        let (label, effects): (&str,&[&str]) = if gmv {
            ("AI GMV 风格代剪", &["ec.stylize.glow","ec.time.echo","ec.time.ccforcemotionblur"])
        } else {
            ("AI 漫画风格代剪", &["ec.stylize.cartoon","ec.stylize.findedges","ec.stylize.posterize"])
        };
        let mut steps=Vec::new();
        for effect in effects { steps.push(json!({"command":"effect.apply","params":{"comp":cid.0,"layers":ids,"effect":effect}})); }
        for (id,start,end) in &rows {
            let fade=(*start+0.18).min(*end);
            if fade>*start+0.000001 {
                steps.push(json!({"command":"prop.addKey","params":{"comp":cid.0,"layer":id,"path":"transform/opacity","time":*start,"timeBase":"comp","value":0.0}}));
                steps.push(json!({"command":"prop.addKey","params":{"comp":cid.0,"layer":id,"path":"transform/opacity","time":fade,"timeBase":"comp","value":100.0}}));
            }
        }
        session.execute("engine.batch",json!({"label":label,"atomic":true,"steps":steps}))
            .map_err(|e|format!("{label}失败，修改已回滚：{e}"))?;
        Ok(format!("已对 {} 个选中图层应用{}效果链和淡入关键帧；全部操作为一个撤销步骤。",rows.len(),if gmv{"GMV"}else{"漫画"}))
    })();
    ai_report(state,result);
}

fn ai_cut_scenes(session: &mut effectcraft_engine::Session, state: &mut State) {
    let result=(|| -> Result<String,String>{
        let cid=session.state.active_comp.ok_or_else(||"请先打开合成。".to_string())?;
        let selected=session.state.selected_layers.clone();
        if selected.is_empty(){return Err("请先选中需要自动切镜的视频图层。".into());}
        let comp=session.project.comp(cid).ok_or_else(||"当前合成不存在。".to_string())?;
        let layers:Vec<u64>=comp.layers.iter().filter(|l|selected.contains(&l.id)&&l.source.item().is_some()).map(|l|l.id.0).collect();
        if layers.is_empty(){return Err("所选图层中没有可分析的视频/预合成素材。".into());}
        for layer in &layers {
            session.execute("layer.sceneEditDetection",json!({"comp":cid.0,"layer":layer,"mode":"split","threshold":0.25,"wait":false}))
                .map_err(|e|format!("自动切镜启动失败：{e}"))?;
        }
        Ok(format!("已为 {} 个素材启动后台镜头切分。它识别画面切点，不是音乐节拍同步。",layers.len()))
    })();
    ai_report(state,result);
}
'''
        ui.write_text(s,encoding="utf-8")
    source_dir=Path(os.environ["EFFECTCRAFT_AI_SOURCE"])
    service=source_dir/"InferenceService.kt"
    s=service.read_text(encoding="utf-8")
    marker="AE_AI_GMV_COMIC_PROMPT_V1"
    if marker not in s:
        old='"你是 EffectCraft 0.21.1 中文操作助手。用简体中文回答，优先给出准确菜单路径和分步操作；没有依据时明确说不知道，不要编造。你熟悉素材导入、时间轴、合成、图层、关键帧、效果、项目导入导出和视频导出。"'
        new='"AE_AI_GMV_COMIC_PROMPT_V1 你是 Ae 中文视频剪辑助手，熟悉 GMV、漫画/动漫剪辑、镜头组织、关键帧、曲线、转场、字幕、特效和导出。没有宿主执行结果前不得声称已修改工程或已导出。GMV 按钮应用光效、残影和运动模糊；漫画按钮应用卡通、边缘和色阶效果；自动切镜只分析画面切点，不等于音乐节拍同步。用户必须先选中目标图层。BPM、音乐卡点、歌词转录、自动选镜和漫画气泡尚未由这些按钮实现，不得虚构结果。"'
        if s.count(old)!=1: raise SystemExit("DeepSeek prompt anchor not unique")
        s=s.replace(old,new,1).replace("class InferenceService : Service() {","// "+marker+"\nclass InferenceService : Service() {",1)
        service.write_text(s,encoding="utf-8")
    print("Installed GMV/comic AI editing actions and DeepSeek guidance.")

if __name__=="__main__": main()
