// AbsentMotion-derived mobile editor surface for Ae.
// Ported from Comett1225/AbsentMotion (Apache-2.0, pinned source revision
// 5aee7e24310a9448f308659513c266f9a87d6fd1). UI and gesture behavior are AM-derived;
// all project edits remain native EffectCraft Session commands on the current Ae project.
use crate::EffectcraftApp;
use effectcraft_keyframe::Value as KeyValue;
use effectcraft_project::{GroupKind, Layer, LayerId, ParamUi, Property};
use effectcraft_time::Tick;
use egui::{
    Align, Align2, Color32, FontId, Id, Layout, Pos2, Rect, Response, RichText, Sense, Shape,
    Stroke, Ui, UiBuilder, Vec2,
};
use serde_json::{json, Value as JsonValue};

const BG: Color32 = Color32::from_rgb(10, 12, 19);
const PANEL: Color32 = Color32::from_rgb(19, 22, 32);
const PANEL_ALT: Color32 = Color32::from_rgb(28, 32, 45);
const FIELD: Color32 = Color32::from_rgb(35, 40, 55);
const TEXT: Color32 = Color32::from_rgb(239, 242, 249);
const DIM: Color32 = Color32::from_rgb(145, 153, 172);
const ACCENT: Color32 = Color32::from_rgb(85, 235, 174);
const ACCENT_BLUE: Color32 = Color32::from_rgb(102, 178, 255);
const BORDER: Color32 = Color32::from_rgb(53, 61, 80);
const BAD: Color32 = Color32::from_rgb(255, 118, 130);
const KEY_INACTIVE: Color32 = Color32::from_rgba_premultiplied(236, 240, 248, 102);

#[derive(Clone, Copy, PartialEq, Eq)]
enum Page { Home, Editor, Browser }

#[derive(Clone, Copy, PartialEq, Eq)]
enum Panel { Move, Effects, Curve }

#[derive(Clone)]
struct AmWorkspaceState {
    page: Page,
    panel: Panel,
    selected_layer: Option<u64>,
    selected_prop: Option<u64>,
    selected_effect: Option<String>,
    category: Option<String>,
    query: String,
    timeline_zoom: f32,
    timeline_scroll: f32,
    timeline_drag_previous: f32,
    drag_prop: Option<u64>,
    drag_component: usize,
    drag_base: f64,
    drag_layer: u64,
    dragging: bool,
    curve_influence: f64,
    curve_speed: f64,
    status: String,
    home_tab: usize,
    home_query: String,
    home_sort_by_name: bool,
}

impl Default for AmWorkspaceState {
    fn default() -> Self {
        Self {
            page: Page::Editor,
            panel: Panel::Move,
            selected_layer: None,
            selected_prop: None,
            selected_effect: None,
            category: None,
            query: String::new(),
            timeline_zoom: 64.0,
            timeline_scroll: 0.0,
            timeline_drag_previous: 0.0,
            drag_prop: None,
            drag_component: 0,
            drag_base: 0.0,
            drag_layer: 0,
            dragging: false,
            curve_influence: 50.0,
            curve_speed: 0.0,
            status: String::new(),
            home_tab: 0,
            home_query: String::new(),
            home_sort_by_name: false,
        }
    }
}

#[derive(Clone)]
struct PropRow {
    uid: u64,
    name: String,
    path: String,
    value: KeyValue,
    keys: Vec<(Tick, KeyValue)>,
    ui: ParamUi,
    static_only: bool,
}

fn id() -> Id { Id::new("absentmotion-native-workspace-v1") }

fn say(app: &mut EffectcraftApp, ui: &Ui, text: impl Into<String>) {
    app.say(ui.ctx(), text.into());
}

fn exec(app: &mut EffectcraftApp, command: &str, args: JsonValue) -> Result<JsonValue, String> {
    app.session.execute(command, args).map_err(|e| e.to_string())
}

fn selected_layer(app: &EffectcraftApp, state: &AmWorkspaceState) -> Option<LayerId> {
    let comp = app.session.active_comp()?;
    state.selected_layer
        .and_then(|id| comp.layers.iter().find(|layer| layer.id.0 == id).map(|l| l.id))
        .or_else(|| app.session.state.selected_layers.first().copied().filter(|id| comp.layer(*id).is_some()))
        .or_else(|| comp.layers.iter().next().map(|l| l.id))
}

fn collect_props(group: &effectcraft_project::PropGroup, prefix: &str, output: &mut Vec<PropRow>) {
    group.walk(prefix, &mut |_, prop| {
        let path = group.match_path_of(prop.uid).unwrap_or_default();
        output.push(PropRow {
            uid: prop.uid,
            name: prop.name.clone(),
            path,
            value: prop.value.clone(),
            keys: prop.keys.iter().map(|k| (k.time, k.value.clone())).collect(),
            ui: prop.ui.clone(),
            static_only: prop.static_only,
        });
    });
}

fn property_rows(layer: &Layer, mode: Panel) -> Vec<PropRow> {
    let mut all = Vec::new();
    layer.props.walk("", &mut |_, prop| {
        let path = layer.props.match_path_of(prop.uid).unwrap_or_default();
        let include = match mode {
            Panel::Move => path.starts_with("transform/"),
            Panel::Effects => path.starts_with("effects/"),
            Panel::Curve => true,
        };
        if include && !matches!(prop.ui, ParamUi::Hidden) && !prop.static_only {
            all.push(PropRow {
                uid: prop.uid,
                name: prop.name.clone(),
                path,
                value: prop.value.clone(),
                keys: prop.keys.iter().map(|k| (k.time, k.value.clone())).collect(),
                ui: prop.ui.clone(),
                static_only: prop.static_only,
            });
        }
    });
    all
}

fn property_value_at(layer: &Layer, prop: &Property, time: Tick) -> KeyValue {
    prop.value_at(layer.layer_time(time))
}

fn is_key_at(layer: &Layer, prop: &Property, time: Tick) -> bool {
    let local = layer.layer_time(time);
    prop.keys.iter().any(|k| k.time == local)
}

fn click_button(ui: &mut Ui, rect: Rect, label: &str, selected: bool) -> Response {
    let response = ui.interact(rect, Id::new(("am-button", rect.min, label)), Sense::click());
    let fill = if selected { Color32::from_rgb(39, 75, 66) } else if response.hovered() { FIELD } else { PANEL_ALT };
    ui.painter().rect_filled(rect, 7.0, fill);
    ui.painter().rect_stroke(rect, 7.0, Stroke::new(1.0, if selected { ACCENT } else { BORDER }), egui::StrokeKind::Inside);
    ui.painter().text(rect.center(), Align2::CENTER_CENTER, label, FontId::proportional(13.0), if selected { ACCENT } else { TEXT });
    response
}

fn label(ui: &Ui, rect: Rect, text: &str, colour: Color32, size: f32, align: Align2) {
    let anchor = if align == Align2::LEFT_CENTER {
        rect.left_center()
    } else if align == Align2::RIGHT_CENTER {
        rect.right_center()
    } else if align == Align2::CENTER_CENTER {
        rect.center()
    } else if align == Align2::LEFT_TOP {
        rect.left_top()
    } else if align == Align2::RIGHT_TOP {
        rect.right_top()
    } else if align == Align2::CENTER_TOP {
        rect.center_top()
    } else if align == Align2::LEFT_BOTTOM {
        rect.left_bottom()
    } else if align == Align2::RIGHT_BOTTOM {
        rect.right_bottom()
    } else {
        rect.center_bottom()
    };
    ui.painter().text(anchor, align, text, FontId::proportional(size), colour);
}

fn run_layout(ui: &mut Ui, rect: Rect, f: impl FnOnce(&mut Ui)) {
    let mut child = ui.new_child(UiBuilder::new().max_rect(rect).layout(Layout::top_down(Align::Min)));
    f(&mut child);
}

pub fn show(app: &mut EffectcraftApp, ui: &mut Ui, full: Rect) {
    let ctx = ui.ctx().clone();
    let mut state = ctx.data(|d| d.get_temp::<AmWorkspaceState>(id())).unwrap_or_default();
    let t = app.tokens;
    ui.painter().rect_filled(full, 0.0, BG);

    if app.session.active_comp_id().is_none() {
        state.page = Page::Home;
        show_home(app, ui, full, &mut state);
    } else {
        if state.page == Page::Home { state.page = Page::Editor; }
        show_editor(app, ui, full, &mut state);
    }
    if !state.status.is_empty() {
        let r = Rect::from_min_size(full.left_bottom() + Vec2::new(12.0, -33.0), Vec2::new((full.width() - 24.0).max(140.0), 24.0));
        ui.painter().rect_filled(r, 6.0, PANEL_ALT);
        label(ui, r.shrink2(Vec2::new(8.0, 0.0)), &state.status, DIM, 11.0, Align2::LEFT_CENTER);
    }
    ctx.data_mut(|d| d.insert_temp(id(), state));
    let _ = t;
}

fn show_home(app: &mut EffectcraftApp, ui: &mut Ui, full: Rect, state: &mut AmWorkspaceState) {
    // AbsentMotion HomeScreen port: fixed top bar, project/assets chips, search,
    // recent-project rows and the raised center New button.
    let top = Rect::from_min_size(full.min, Vec2::new(full.width(), 57.0));
    ui.painter().rect_filled(top, 0.0, Color32::from_rgb(241, 243, 248));
    let menu = Rect::from_min_size(top.min + Vec2::new(6.0, 4.0), Vec2::new(46.0, 48.0));
    if click_button(ui, menu, "☰", false).clicked() {
        app.set_workspace("Default");
    }
    label(ui, Rect::from_min_size(Pos2::new(top.min.x + 55.0, top.min.y), Vec2::new((top.width()-165.0).max(90.0), top.height())),
        "Ae", Color32::from_rgb(24, 31, 47), 21.0, Align2::CENTER_CENTER);
    let back = Rect::from_min_size(Pos2::new(top.max.x - 105.0, top.min.y + 7.0), Vec2::new(96.0, 42.0));
    if click_button(ui, back, "切回 Ae", false).clicked() {
        app.set_workspace("Default");
    }

    let body = Rect::from_min_max(
        Pos2::new(full.min.x + 14.0, top.max.y + 6.0),
        Pos2::new(full.max.x - 14.0, full.max.y - 78.0),
    );
    let chips_y = body.min.y + 4.0;
    let chip_w = (body.width() * 0.34).clamp(96.0, 142.0);
    for (i, title) in ["项目", "素材"].iter().enumerate() {
        let rect = Rect::from_min_size(Pos2::new(body.min.x + i as f32 * (chip_w + 8.0), chips_y), Vec2::new(chip_w, 34.0));
        if click_button(ui, rect, title, state.home_tab == i).clicked() {
            state.home_tab = i;
        }
    }

    let search = Rect::from_min_size(Pos2::new(body.min.x, chips_y + 42.0), Vec2::new(body.width(), 34.0));
    ui.put(search, egui::TextEdit::singleline(&mut state.home_query).hint_text(
        if state.home_tab == 0 { "搜索项目" } else { "搜索素材" }
    ));
    let heading_y = search.max.y + 8.0;
    let heading = if state.home_tab == 0 { "最近项目" } else { "项目素材" };
    label(ui, Rect::from_min_size(Pos2::new(body.min.x, heading_y), Vec2::new(body.width() - 116.0, 34.0)),
        heading, TEXT, 17.0, Align2::LEFT_CENTER);
    let sort = Rect::from_min_size(Pos2::new(body.max.x - 112.0, heading_y + 4.0), Vec2::new(108.0, 26.0));
    if click_button(ui, sort, if state.home_sort_by_name { "按名称⌄" } else { "按日期⌄" }, false).clicked() {
        state.home_sort_by_name = !state.home_sort_by_name;
    }

    let list_top = heading_y + 39.0;
    let list_rect = Rect::from_min_max(Pos2::new(body.min.x, list_top), body.max);
    let query = state.home_query.trim().to_lowercase();
    run_layout(ui, list_rect, |child| {
        egui::ScrollArea::vertical().id_salt("absentmotion-home-projects").auto_shrink([false, false]).show(child, |ui| {
            if state.home_tab == 0 {
                let mut recent = crate::panels::home::recent_entries(&app.session.prefs);
                recent.retain(|entry| query.is_empty() || entry.name.to_lowercase().contains(&query));
                if state.home_sort_by_name {
                    recent.sort_by(|a,b| a.name.to_lowercase().cmp(&b.name.to_lowercase()));
                }
                if recent.is_empty() {
                    let r = ui.available_rect_before_wrap();
                    let text = if query.is_empty() { "还没有项目，点击下方 + 开始创作" } else { "没有找到匹配的项目" };
                    label(ui, Rect::from_min_size(r.min + Vec2::new(0.0, 50.0), Vec2::new(r.width(), 68.0)), text, DIM, 14.0, Align2::CENTER_CENTER);
                }
                for entry in recent {
                    let r = ui.available_rect_before_wrap();
                    let card = Rect::from_min_size(r.min, Vec2::new(r.width(), 92.0));
                    let response = ui.interact(card, Id::new(("am-home-project", entry.path.clone())), Sense::click());
                    ui.painter().rect_filled(card, 10.0, if response.hovered() { Color32::from_rgb(239, 242, 248) } else { Color32::from_rgb(249, 250, 252) });
                    ui.painter().rect_stroke(card, 10.0, Stroke::new(1.0, Color32::from_rgb(224, 228, 236)), egui::StrokeKind::Inside);
                    let thumb = Rect::from_min_size(card.min + Vec2::new(9.0, 9.0), Vec2::new(76.0, 72.0));
                    ui.painter().rect_filled(thumb, 7.0, Color32::from_rgb(31, 38, 52));
                    label(ui, thumb, "Ae", ACCENT, 23.0, Align2::CENTER_CENTER);
                    label(ui, Rect::from_min_size(Pos2::new(card.min.x + 96.0, card.min.y + 10.0), Vec2::new(card.width()-106.0, 24.0)),
                        &entry.name, Color32::from_rgb(32, 39, 55), 14.0, Align2::LEFT_CENTER);
                    let meta = format!("{}    {}", entry.modified.as_deref().unwrap_or("时间未知"), entry.size.map(|bytes| format!("{:.1} MB", bytes as f64 / 1_048_576.0)).unwrap_or_else(|| "大小未知".into()));
                    label(ui, Rect::from_min_size(Pos2::new(card.min.x + 96.0, card.min.y + 39.0), Vec2::new(card.width()-106.0, 22.0)),
                        &meta, DIM, 10.0, Align2::LEFT_CENTER);
                    let state_label = if entry.exists { "点击打开" } else { "文件不存在" };
                    label(ui, Rect::from_min_size(Pos2::new(card.min.x + 96.0, card.min.y + 63.0), Vec2::new(card.width()-106.0, 18.0)),
                        state_label, if entry.exists { ACCENT_BLUE } else { BAD }, 9.0, Align2::LEFT_CENTER);
                    if response.clicked() && entry.exists {
                        match exec(app, "file.open", json!({"path":entry.path})) {
                            Ok(_) => state.page = Page::Editor,
                            Err(error) => state.status = error,
                        }
                    }
                    ui.allocate_rect(card, Sense::hover());
                    ui.add_space(9.0);
                }
            } else {
                let mut items: Vec<(String, String)> = app.session.project.items.values()
                    .map(|item| (item.name.clone(), item.type_name().to_string()))
                    .collect();
                items.sort_by(|a,b| if state.home_sort_by_name { a.0.cmp(&b.0) } else { a.1.cmp(&b.1) });
                items.retain(|item| query.is_empty() || item.0.to_lowercase().contains(&query));
                if items.is_empty() {
                    let r = ui.available_rect_before_wrap();
                    label(ui, Rect::from_min_size(r.min + Vec2::new(0.0, 50.0), Vec2::new(r.width(), 68.0)), "当前没有可显示的素材", DIM, 14.0, Align2::CENTER_CENTER);
                }
                for (name, kind) in items {
                    let r = ui.available_rect_before_wrap();
                    let row = Rect::from_min_size(r.min, Vec2::new(r.width(), 60.0));
                    ui.painter().rect_filled(row, 8.0, Color32::from_rgb(249, 250, 252));
                    label(ui, Rect::from_min_size(row.min + Vec2::new(12.0, 0.0), Vec2::new(row.width()-24.0, 30.0)), &name, Color32::from_rgb(32,39,55), 13.0, Align2::LEFT_CENTER);
                    label(ui, Rect::from_min_size(row.min + Vec2::new(12.0, 29.0), Vec2::new(row.width()-24.0, 22.0)), &kind, DIM, 10.0, Align2::LEFT_CENTER);
                    ui.allocate_rect(row, Sense::hover());
                    ui.add_space(6.0);
                }
            }
        });
    });

    // AM's bottom navigation keeps the new-project action raised in the centre.
    let bar_h = 64.0;
    let bar = Rect::from_min_size(Pos2::new(full.min.x, full.max.y-bar_h), Vec2::new(full.width(), bar_h));
    ui.painter().rect_filled(bar, 0.0, Color32::from_rgb(249, 250, 252));
    let nav_w = (full.width()-94.0)/2.0;
    let project_nav = Rect::from_min_size(Pos2::new(bar.min.x+8.0,bar.min.y+8.0),Vec2::new(nav_w-8.0,46.0));
    let import_nav = Rect::from_min_size(Pos2::new(bar.max.x-nav_w,bar.min.y+8.0),Vec2::new(nav_w-8.0,46.0));
    if click_button(ui, project_nav, "项目", state.home_tab == 0).clicked() { state.home_tab = 0; }
    if click_button(ui, import_nav, "导入", false).clicked() {
        match exec(app, "file.import", json!({})) { Ok(_) => state.status = "已打开系统导入选择器".into(), Err(error) => state.status = error }
    }
    let new = Rect::from_min_size(Pos2::new(full.center().x-27.0,bar.min.y-17.0),Vec2::new(54.0,54.0));
    if click_button(ui, new, "+", true).clicked() {
        match exec(app, "comp.new", json!({"name":"合成 1","width":1080,"height":1920,"frameRate":30,"duration":10.0})) {
            Ok(_) => { state.page = Page::Editor; state.selected_layer = None; state.panel = Panel::Move; }
            Err(error) => state.status = error,
        }
    }
}

fn show_editor(app: &mut EffectcraftApp, ui: &mut Ui, full: Rect, state: &mut AmWorkspaceState) {
    let header_h = 42.0;
    let header = Rect::from_min_size(full.min, Vec2::new(full.width(), header_h));
    ui.painter().rect_filled(header, 0.0, PANEL);
    let comp_name = app.session.active_comp_id().and_then(|id| app.session.project.item(id)).map(|i| i.name.clone()).unwrap_or_else(|| "合成".into());
    label(ui, Rect::from_min_size(header.min + Vec2::new(12.0, 0.0), Vec2::new(26.0, header_h)), "‹", ACCENT, 26.0, Align2::CENTER_CENTER);
    let back = Rect::from_min_size(header.min + Vec2::new(6.0, 0.0), Vec2::new(38.0, header_h));
    if ui.interact(back, Id::new("am-home-back"), Sense::click()).clicked() {
        state.page = Page::Home;
        let _ = exec(app, "comp.close", json!({}));
        return;
    }
    label(ui, Rect::from_min_size(header.min + Vec2::new(48.0, 0.0), Vec2::new((full.width() - 130.0).max(80.0), header_h)), &comp_name, TEXT, 14.0, Align2::LEFT_CENTER);
    let play = Rect::from_min_size(Pos2::new(header.right() - 72.0, header.top() + 6.0), Vec2::new(60.0, 30.0));
    if click_button(ui, play, if app.playback.playing { "暂停" } else { "播放" }, false).clicked() {
        if app.playback.playing { let _ = exec(app, "preview.stop", json!({})); }
        else { let _ = exec(app, "preview.play", json!({})); }
    }

    let comp = match app.session.active_comp().cloned() {
        Some(c) => c,
        None => return,
    };
    let preview_h = (full.height() * 0.34).clamp(180.0, 345.0);
    let preview = Rect::from_min_size(Pos2::new(full.min.x + 8.0, header.max.y + 6.0), Vec2::new(full.width() - 16.0, preview_h));
    ui.painter().rect_filled(preview, 7.0, Color32::BLACK);
    crate::panels::viewer::show(app, ui, preview);

    let timeline_h = (full.height() * 0.25).clamp(155.0, 255.0);
    let timeline = Rect::from_min_size(Pos2::new(full.min.x + 8.0, preview.max.y + 6.0), Vec2::new(full.width() - 16.0, timeline_h));
    draw_timeline(app, ui, timeline, state, &comp);

    let panel_rect = Rect::from_min_max(Pos2::new(full.min.x + 8.0, timeline.max.y + 6.0), Pos2::new(full.max.x - 8.0, full.max.y - 8.0));
    draw_panel_tabs(app, ui, panel_rect, state);
    let tab_h = 34.0;
    let content = Rect::from_min_max(Pos2::new(panel_rect.min.x, panel_rect.min.y + tab_h), panel_rect.max);
    if state.page == Page::Browser {
        let back = Rect::from_min_size(content.min, Vec2::new(64.0, 24.0));
        if click_button(ui, back, "返回", false).clicked() { state.page = Page::Editor; }
        draw_effect_browser(app, ui, Rect::from_min_max(Pos2::new(content.min.x, content.min.y + 28.0), content.max), state);
    } else {
        let keybar_h = 36.0;
        let keybar = Rect::from_min_size(content.min, Vec2::new(content.width(), keybar_h));
        draw_keyframe_toolbar(app, ui, keybar, state);
        let work = Rect::from_min_max(Pos2::new(content.min.x, content.min.y + keybar_h + 3.0), content.max);
        match state.panel {
            Panel::Move => draw_transform_panel(app, ui, work, state),
            Panel::Effects => draw_effect_controls(app, ui, work, state),
            Panel::Curve => draw_curve_panel(app, ui, work, state),
        }
    }
}

fn draw_panel_tabs(_app: &mut EffectcraftApp, ui: &mut Ui, rect: Rect, state: &mut AmWorkspaceState) {
    let browser_w = 94.0f32.min(rect.width() * 0.31);
    let tabs_w = (rect.width() - browser_w - 8.0).max(120.0);
    let w = tabs_w / 3.0;
    let labels = [(Panel::Move, "移动"), (Panel::Effects, "效果"), (Panel::Curve, "曲线")];
    for (i, (panel, title)) in labels.into_iter().enumerate() {
        let r = Rect::from_min_size(Pos2::new(rect.min.x + i as f32 * w, rect.min.y), Vec2::new(w - 3.0, 30.0));
        if click_button(ui, r, title, state.panel == panel && state.page != Page::Browser).clicked() {
            state.panel = panel;
            state.page = Page::Editor;
        }
    }
    let browser = Rect::from_min_size(Pos2::new(rect.max.x - browser_w, rect.min.y), Vec2::new(browser_w, 30.0));
    if click_button(ui, browser, "效果浏览", state.page == Page::Browser).clicked() {
        state.page = Page::Browser;
    }
}

fn draw_timeline(app: &mut EffectcraftApp, ui: &mut Ui, rect: Rect, state: &mut AmWorkspaceState, comp: &effectcraft_project::Comp) {
    ui.painter().rect_filled(rect, 7.0, PANEL);
    let header_h = 24.0;
    let left_w = 108.0f32.min(rect.width() * 0.28);
    let ruler = Rect::from_min_size(rect.min, Vec2::new(rect.width(), header_h));
    label(ui, Rect::from_min_size(ruler.min + Vec2::new(8.0, 0.0), Vec2::new(left_w - 8.0, header_h)), "时间轴", DIM, 10.0, Align2::LEFT_CENTER);
    let duration = comp.duration.seconds().max(0.1) as f32;
    let content_w = (duration * state.timeline_zoom).max(rect.width() - left_w + state.timeline_scroll);
    let timeline_area = Rect::from_min_max(Pos2::new(rect.min.x + left_w, rect.min.y + header_h), rect.max);
    let ruler_strip = Rect::from_min_size(Pos2::new(rect.min.x + left_w, rect.min.y), Vec2::new(rect.width() - left_w, header_h));
    let pan = ui.interact(ruler_strip, Id::new("am-timeline-pan"), Sense::drag());
    if pan.drag_started() { state.timeline_drag_previous = 0.0; }
    if pan.dragged() {
        let current = pan.drag_delta().x;
        let delta = current - state.timeline_drag_previous;
        state.timeline_scroll = (state.timeline_scroll - delta).clamp(0.0, (content_w - timeline_area.width()).max(0.0));
        state.timeline_drag_previous = current;
    }
    if pan.drag_stopped() { state.timeline_drag_previous = 0.0; }
    let zoom_out = Rect::from_min_size(ruler.min + Vec2::new(rect.width() - 68.0, 3.0), Vec2::new(28.0, 18.0));
    let zoom_in = Rect::from_min_size(ruler.min + Vec2::new(rect.width() - 34.0, 3.0), Vec2::new(28.0, 18.0));
    if click_button(ui, zoom_out, "−", false).clicked() { state.timeline_zoom = (state.timeline_zoom / 1.25).clamp(18.0, 600.0); }
    if click_button(ui, zoom_in, "+", false).clicked() { state.timeline_zoom = (state.timeline_zoom * 1.25).clamp(18.0, 600.0); }
    let p = ui.painter().with_clip_rect(rect);
    let seconds_per_tick = 1.0f32;
    let start_sec = state.timeline_scroll / state.timeline_zoom;
    let end_sec = (state.timeline_scroll + timeline_area.width()) / state.timeline_zoom;
    let mut sec = start_sec.floor() as i32;
    while (sec as f32) <= end_sec + 1.0 {
        let x = rect.min.x + left_w + sec as f32 * state.timeline_zoom - state.timeline_scroll;
        if x >= timeline_area.min.x && x <= timeline_area.max.x {
            p.line_segment([Pos2::new(x, rect.min.y + 5.0), Pos2::new(x, rect.max.y)], Stroke::new(1.0, BORDER));
            label(ui, Rect::from_min_size(Pos2::new(x + 2.0, rect.min.y + 2.0), Vec2::new(38.0, 18.0)), &format!("{sec}s"), DIM, 9.0, Align2::LEFT_CENTER);
        }
        sec += 1;
    }
    let row_h = ((rect.height() - header_h) / comp.layers.len().max(1) as f32).clamp(24.0, 42.0);
    let frame_duration = comp.frame_duration();
    let selected_prop = state.selected_prop;
    for (index, layer) in comp.layers.iter().enumerate() {
        let y = rect.min.y + header_h + index as f32 * row_h;
        if y >= rect.max.y { break; }
        let row = Rect::from_min_size(Pos2::new(rect.min.x, y), Vec2::new(rect.width(), row_h));
        let name_rect = Rect::from_min_size(row.min, Vec2::new(left_w, row_h));
        let selected = state.selected_layer == Some(layer.id.0) || app.session.state.selected_layers.contains(&layer.id);
        p.rect_filled(row, 0.0, if selected { Color32::from_rgb(32, 52, 56) } else if index % 2 == 0 { PANEL_ALT } else { PANEL });
        label(ui, name_rect.shrink2(Vec2::new(6.0, 0.0)), &layer.name, if selected { ACCENT } else { TEXT }, 10.0, Align2::LEFT_CENTER);
        let layer_rect = Rect::from_min_max(Pos2::new(row.min.x + left_w, row.min.y + 4.0), Pos2::new(row.max.x, row.max.y - 4.0));
        let start = layer.in_point.seconds() as f32;
        let end = layer.out_point.seconds() as f32;
        let clip_x = rect.min.x + left_w + start * state.timeline_zoom - state.timeline_scroll;
        let clip_end = rect.min.x + left_w + end * state.timeline_zoom - state.timeline_scroll;
        if clip_end > layer_rect.min.x && clip_x < layer_rect.max.x {
            let clip = Rect::from_min_max(Pos2::new(clip_x.max(layer_rect.min.x), layer_rect.min.y), Pos2::new(clip_end.min(layer_rect.max.x), layer_rect.max.y));
            p.rect_filled(clip, 4.0, if selected { Color32::from_rgb(37, 103, 87) } else { Color32::from_rgb(49, 64, 88) });
            p.rect_stroke(clip, 4.0, Stroke::new(1.0, if selected { ACCENT } else { BORDER }), egui::StrokeKind::Inside);
            let mut props = Vec::new();
            layer.props.walk("", &mut |_, prop| {
                for key in &prop.keys {
                    props.push((prop.uid, key.time, selected_prop == Some(prop.uid) && state.selected_layer == Some(layer.id.0)));
                }
            });
            let key_y = clip.center().y;
            for (prop_id, local_time, is_active) in props {
                let comp_time = layer.comp_time(local_time).seconds() as f32;
                let x = rect.min.x + left_w + comp_time * state.timeline_zoom - state.timeline_scroll;
                if x < timeline_area.min.x || x > timeline_area.max.x { continue; }
                let colour = if is_active { ACCENT } else { KEY_INACTIVE };
                let size = if is_active { 5.0 } else { 4.0 };
                let diamond = vec![Pos2::new(x, key_y - size), Pos2::new(x + size, key_y), Pos2::new(x, key_y + size), Pos2::new(x - size, key_y)];
                p.add(Shape::convex_polygon(diamond, colour, Stroke::new(0.8, Color32::BLACK)));
                let hit = Rect::from_center_size(Pos2::new(x, key_y), Vec2::splat(14.0));
                if ui.interact(hit, Id::new(("am-timeline-key", layer.id.0, prop_id, local_time.0)), Sense::click()).clicked() {
                    let _ = exec(app, "time.set", json!({"time": comp_time}));
                    state.selected_layer = Some(layer.id.0);
                    state.selected_prop = Some(prop_id);
                    let _ = exec(app, "prop.select", json!({"layer":layer.id.0,"prop":prop_id}));
                    select_key_at(app, layer.id, prop_id, local_time);
                    state.panel = Panel::Curve;
                }
            }
        }
        let hit = ui.interact(row, Id::new(("am-layer-row", layer.id.0)), Sense::click());
        if hit.clicked() {
            state.selected_layer = Some(layer.id.0);
            let _ = exec(app, "layer.select", json!({"layers":[layer.id.0]}));
            state.selected_prop = None;
        }
        let _ = frame_duration;
    }
    let time = app.session.time().seconds() as f32;
    let px = rect.min.x + left_w + time * state.timeline_zoom - state.timeline_scroll;
    p.line_segment([Pos2::new(px, rect.min.y + 18.0), Pos2::new(px, rect.max.y)], Stroke::new(1.8, BAD));
    let head = Rect::from_min_size(Pos2::new(px - 9.0, rect.min.y + 13.0), Vec2::new(18.0, 15.0));
    let head_resp = ui.interact(head, Id::new("am-playhead-handle"), Sense::drag());
    if head_resp.dragged() {
        let t = ((head_resp.interact_pointer_pos().unwrap_or(head.center()).x - rect.min.x - left_w + state.timeline_scroll) / state.timeline_zoom).max(0.0);
        let _ = exec(app, "time.set", json!({"time": t.min(duration as f32)}));
    }
}


fn select_key_at(app: &mut EffectcraftApp, layer: LayerId, prop: u64, local_time: Tick) {
    let _ = exec(app, "keys.select", json!({
        "keys":[{"layer":layer.0,"prop":prop,"time":local_time.seconds()}],
        "selectProperties":true
    }));
}

fn draw_keyframe_toolbar(app: &mut EffectcraftApp, ui: &mut Ui, rect: Rect, state: &mut AmWorkspaceState) {
    let Some(cid) = app.session.active_comp_id() else { return; };
    let Some(lid) = selected_layer(app, state) else { return; };
    let Some(layer) = app.session.project.comp(cid).and_then(|c| c.layer(lid)).cloned() else { return; };
    let mode = match state.panel { Panel::Move => Panel::Move, Panel::Effects => Panel::Effects, Panel::Curve => Panel::Curve };
    let rows: Vec<PropRow> = property_rows(&layer, mode).into_iter()
        .filter(|row| !row.static_only && !matches!(row.value, KeyValue::Path(_) | KeyValue::Layer(_) | KeyValue::Gradient(_)))
        .collect();
    let valid = |uid: u64| rows.iter().any(|row| row.uid == uid);
    if !state.selected_prop.is_some_and(valid) {
        state.selected_prop = rows.iter().find(|row| row.keys.len() >= 2)
            .or_else(|| rows.iter().find(|row| !row.keys.is_empty()))
            .or_else(|| rows.first())
            .map(|row| row.uid);
    }
    let Some(uid) = state.selected_prop else {
        label(ui, rect, "当前工作区没有可动画的数值参数", DIM, 10.0, Align2::LEFT_CENTER);
        return;
    };
    let Some(prop) = layer.props.find(uid) else { return; };
    let local_time = layer.layer_time(app.session.time());
    let on_key = prop.keys.iter().any(|key| key.time == local_time);
    let label_name = rows.iter().find(|row| row.uid == uid)
        .map(|row| display_property_name(row))
        .unwrap_or_else(|| prop.name.clone());
    let left = Rect::from_min_size(rect.min + Vec2::new(4.0, 3.0), Vec2::new((rect.width() - 208.0).max(70.0), 28.0));
    label(ui, left, &label_name, ACCENT, 10.0, Align2::LEFT_CENTER);
    let add = Rect::from_min_size(Pos2::new(rect.max.x - 198.0, rect.min.y + 3.0), Vec2::new(96.0, 28.0));
    let remove = Rect::from_min_size(Pos2::new(rect.max.x - 98.0, rect.min.y + 3.0), Vec2::new(94.0, 28.0));
    if click_button(ui, add, "＋ 添加关键帧", false).clicked() {
        let _ = exec(app, "prop.select", json!({"layer":lid.0,"prop":uid}));
        match exec(app, "prop.addKey", json!({"layer":lid.0,"prop":uid})) {
            Ok(_) => {
                select_key_at(app, lid, uid, local_time);
                state.status = "已在当前播放位置添加关键帧".into();
            }
            Err(error) => state.status = error,
        }
    }
    if click_button(ui, remove, "－ 删除关键帧", on_key).clicked() && on_key {
        let _ = exec(app, "prop.select", json!({"layer":lid.0,"prop":uid}));
        match exec(app, "prop.toggleKey", json!({"layer":lid.0,"prop":uid})) {
            Ok(_) => state.status = "已删除当前位置的关键帧".into(),
            Err(error) => state.status = error,
        }
    }
}

fn display_property_name(row: &PropRow) -> String {
    match row.path.rsplit('/').next().unwrap_or(row.path.as_str()) {
        "position" | "positionX" | "positionY" | "positionZ" => "位置".into(),
        "scale" => "大小".into(),
        "rotationX" => "X 轴倾斜".into(),
        "rotationY" => "Y 轴倾斜".into(),
        "rotation" => "旋转".into(),
        "orientation" => "方向".into(),
        "anchor" => "锚点".into(),
        "opacity" => "不透明度".into(),
        other if other.eq_ignore_ascii_case("skew") => "倾斜".into(),
        _ => row.name.clone(),
    }
}

fn draw_transform_panel(app: &mut EffectcraftApp, ui: &mut Ui, rect: Rect, state: &mut AmWorkspaceState) {
    let Some(cid) = app.session.active_comp_id() else { return; };
    let Some(lid) = selected_layer(app, state) else {
        label(ui, rect, "先选择一个图层", DIM, 13.0, Align2::CENTER_CENTER);
        return;
    };
    state.selected_layer = Some(lid.0);
    let layer = match app.session.project.comp(cid).and_then(|c| c.layer(lid)).cloned() {
        Some(l) => l,
        None => return,
    };
    let three_d = Rect::from_min_size(rect.min, Vec2::new(78.0, 28.0));
    let is_3d = layer.is_3d();
    if click_button(ui, three_d, if is_3d { "3D 已开" } else { "开启 3D" }, is_3d).clicked() {
        if let Err(error) = exec(app, "layer.setSwitch", json!({"layers":[lid.0],"switch":"threeD","value":!is_3d})) {
            state.status = error;
        }
    }
    label(ui, Rect::from_min_size(Pos2::new(three_d.max.x + 8.0, three_d.min.y), Vec2::new((rect.width()-90.0).max(40.0), 28.0)),
        if is_3d { "X / Y / Z 轴与倾斜可调" } else { "启用 3D 后显示 X / Y 轴倾斜" }, DIM, 10.0, Align2::LEFT_CENTER);
    let scroll_id = Id::new(("am-transform-scroll", lid.0));
    let area = Rect::from_min_max(Pos2::new(rect.min.x, rect.min.y + 32.0), rect.max);
    run_layout(ui, area, |child| {
        egui::ScrollArea::vertical().id_salt(scroll_id).auto_shrink([false, false]).show(child, |ui| {
            let mut rows = property_rows(&layer, Panel::Move);
            rows.sort_by_key(|p| {
                if p.path.contains("position") { 0 } else if p.path.contains("scale") { 1 } else if p.path.contains("rotation") || p.path.contains("orientation") { 2 } else if p.path.contains("anchor") { 3 } else { 4 }
            });
            let no_rows = rows.is_empty();
            for row in rows {
                draw_property_ruler(app, ui, state, &layer, row, "am-move");
            }
            if no_rows {
                ui.label(RichText::new("该图层没有可调的变换属性").color(DIM));
            }
        });
    });
}

fn rows_empty(layer: &Layer, panel: Panel) -> bool { property_rows(layer, panel).is_empty() }

fn draw_effect_controls(app: &mut EffectcraftApp, ui: &mut Ui, rect: Rect, state: &mut AmWorkspaceState) {
    let Some(cid) = app.session.active_comp_id() else { return; };
    let Some(lid) = selected_layer(app, state) else {
        label(ui, rect, "先选择图层，再添加效果", DIM, 13.0, Align2::CENTER_CENTER);
        return;
    };
    state.selected_layer = Some(lid.0);
    let layer = match app.session.project.comp(cid).and_then(|c| c.layer(lid)).cloned() { Some(l) => l, None => return };
    let top = Rect::from_min_size(rect.min, Vec2::new(rect.width(), 27.0));
    label(ui, Rect::from_min_size(top.min + Vec2::new(7.0, 0.0), Vec2::new(rect.width() - 105.0, 27.0)), "当前效果参数", TEXT, 12.0, Align2::LEFT_CENTER);
    let open = Rect::from_min_size(Pos2::new(top.max.x - 95.0, top.min.y + 2.0), Vec2::new(91.0, 23.0));
    if click_button(ui, open, "添加效果 ＋", false).clicked() { state.page = Page::Browser; }
    let area = Rect::from_min_max(Pos2::new(rect.min.x, top.max.y + 3.0), rect.max);
    run_layout(ui, area, |child| {
        egui::ScrollArea::vertical().id_salt(("am-effect-params", lid.0)).auto_shrink([false, false]).show(child, |ui| {
            let mut groups = Vec::new();
            if let Some(root) = layer.effects() {
                for group in root.groups() {
                    if let GroupKind::Effect { effect } = &group.kind {
                        groups.push((group.uid, group.name.clone(), effect.clone()));
                    }
                }
            }
            if groups.is_empty() {
                ui.label(RichText::new("尚未添加效果。点右上角“添加效果”浏览全部效果。").color(DIM));
            }
            for (group_uid, title, effect_id) in groups {
                let spec = effectcraft_engine::effects::find(&effect_id);
                ui.add_space(5.0);
                let r = ui.available_rect_before_wrap();
                let h = Rect::from_min_size(r.min, Vec2::new(r.width(), 28.0));
                ui.painter().rect_filled(h, 5.0, PANEL_ALT);
                label(ui, h.shrink2(Vec2::new(8.0, 0.0)), &title, ACCENT, 12.0, Align2::LEFT_CENTER);
                let remove = Rect::from_min_size(Pos2::new(h.max.x - 32.0, h.min.y + 3.0), Vec2::new(28.0, 22.0));
                if click_button(ui, remove, "×", false).clicked() {
                    let _ = exec(app, "effect.remove", json!({"layer":lid.0,"effect":group_uid}));
                }
                ui.allocate_rect(h, Sense::hover());
                let Some(spec) = spec else { continue; };
                let group = layer.effects().and_then(|e| e.find_group(group_uid));
                let Some(group) = group else { continue; };
                for param in &spec.params {
                    if let Some(prop) = group.get(param.id) {
                        let row = PropRow { uid: prop.uid, name: prop.name.clone(), path: layer.props.match_path_of(prop.uid).unwrap_or_default(), value: prop.value.clone(), keys: prop.keys.iter().map(|k|(k.time,k.value.clone())).collect(), ui: prop.ui.clone(), static_only: prop.static_only };
                        if !matches!(row.ui, ParamUi::Hidden) { draw_property_ruler(app, ui, state, &layer, row, &effect_id); }
                    }
                }
            }
        });
    });
}

fn draw_property_ruler(app: &mut EffectcraftApp, ui: &mut Ui, state: &mut AmWorkspaceState, layer: &Layer, row: PropRow, scope: &str) {
    let time = app.session.time();
    let current_prop = layer.props.find(row.uid);
    let Some(prop) = current_prop else { return; };
    let value = property_value_at(layer, prop, time);
    let values = value.components();
    let selected = state.selected_prop == Some(row.uid);
    let on_key = is_key_at(layer, prop, time);
    let response_rect = ui.available_rect_before_wrap();
    let h = Rect::from_min_size(response_rect.min, Vec2::new(response_rect.width(), 51.0));
    let select_rect = Rect::from_min_size(h.min, Vec2::new((h.width() - 132.0).max(70.0), h.height()));
    let response = ui.interact(select_rect, Id::new(("am-prop-select", layer.id.0, row.uid)), Sense::click());
    ui.painter().rect_filled(h, 6.0, if selected { Color32::from_rgb(35, 66, 60) } else { PANEL });
    if response.hovered() { ui.painter().rect_stroke(h, 6.0, Stroke::new(1.0, BORDER), egui::StrokeKind::Inside); }
    let property_label = display_property_name(&row);
    label(ui, Rect::from_min_size(h.min + Vec2::new(8.0, 0.0), Vec2::new(select_rect.width() - 8.0, 19.0)), &property_label, if selected { ACCENT } else { TEXT }, 11.0, Align2::LEFT_CENTER);
    label(ui, Rect::from_min_size(Pos2::new(h.min.x + 8.0, h.min.y + 21.0), Vec2::new(select_rect.width() - 8.0, 22.0)), &format_value(&value), DIM, 11.0, Align2::LEFT_CENTER);
    if response.clicked() {
        state.selected_prop = Some(row.uid);
        let _ = exec(app, "prop.select", json!({"layer":layer.id.0,"prop":row.uid}));
    }
    let keys_y = h.min.y + 13.0;
    let add = Rect::from_min_size(Pos2::new(h.max.x - 88.0, h.min.y + 5.0), Vec2::new(30.0, 28.0));
    let remove = Rect::from_min_size(Pos2::new(h.max.x - 53.0, h.min.y + 5.0), Vec2::new(30.0, 28.0));
    let add_resp = click_button(ui, add, "+", false);
    let del_resp = click_button(ui, remove, "−", on_key);
    if add_resp.clicked() {
        state.selected_prop = Some(row.uid);
        let _ = exec(app, "prop.select", json!({"layer":layer.id.0,"prop":row.uid}));
        match exec(app, "prop.addKey", json!({"layer":layer.id.0,"prop":row.uid})) {
            Ok(_) => {
                select_key_at(app, layer.id, row.uid, layer.layer_time(time));
                state.status = "已在当前播放位置添加关键帧".into();
            }
            Err(error) => state.status = error,
        }
    }
    if del_resp.clicked() && on_key {
        state.selected_prop = Some(row.uid);
        let _ = exec(app, "prop.select", json!({"layer":layer.id.0,"prop":row.uid}));
        match exec(app, "prop.toggleKey", json!({"layer":layer.id.0,"prop":row.uid})) {
            Ok(_) => state.status = "已删除当前位置的关键帧".into(),
            Err(error) => state.status = error,
        }
    }
    let numeric = matches!(value, KeyValue::Scalar(_) | KeyValue::Vec2(_) | KeyValue::Vec3(_) | KeyValue::Color(_));
    if numeric && !row.static_only {
        let component_count = values.len().min(4).max(1);
        let bar_width = (h.max.x - 96.0 - select_rect.min.x - 8.0).max(22.0);
        for component in 0..component_count {
            let y = h.max.y - 7.0 - component as f32 * 12.0;
            let bar = Rect::from_min_max(
                Pos2::new(select_rect.min.x + 8.0, y - 7.0),
                Pos2::new(select_rect.min.x + 8.0 + bar_width, y + 4.0),
            );
            if component_count > 1 {
                label(ui, Rect::from_min_size(Pos2::new(bar.min.x - 8.0, bar.min.y - 2.0), Vec2::new(8.0, 12.0)),
                    match component { 0 => "X", 1 => "Y", 2 => "Z", _ => "W" }, DIM, 7.0, Align2::CENTER_CENTER);
            }
            draw_ruler(app, ui, bar, state, layer.id.0, row.uid, component, values.get(component).copied().unwrap_or(0.0), selected, scope, value.clone());
        }
    } else {
        let _ = keys_y;
    }
    ui.allocate_rect(h, Sense::hover());
    ui.add_space(3.0);
}

fn draw_ruler(app: &mut EffectcraftApp, ui: &mut Ui, rect: Rect, state: &mut AmWorkspaceState, layer: u64, uid: u64, component: usize, value: f64, selected: bool, scope: &str, original: KeyValue) {
    let resp = ui.interact(rect, Id::new(("am-ruler", layer, uid, component)), Sense::drag());
    let base_colour = if selected { ACCENT } else { ACCENT_BLUE };
    ui.painter().line_segment([Pos2::new(rect.left() + 2.0, rect.center().y), Pos2::new(rect.right() - 2.0, rect.center().y)], Stroke::new(1.0, BORDER));
    for tick in 0..=20 {
        let x = rect.left() + rect.width() * tick as f32 / 20.0;
        let height = if tick == 10 { 10.0 } else if tick % 5 == 0 { 7.0 } else { 3.0 };
        ui.painter().line_segment([Pos2::new(x, rect.center().y - height / 2.0), Pos2::new(x, rect.center().y + height / 2.0)], Stroke::new(if tick == 10 { 1.6 } else { 0.7 }, if tick == 10 { base_colour } else { DIM }));
    }
    if resp.drag_started() {
        state.drag_prop = Some(uid);
        state.drag_component = component;
        state.drag_base = value;
        state.drag_layer = layer;
        state.dragging = true;
        state.selected_prop = Some(uid);
        let _ = exec(app, "prop.select", json!({"layer":layer,"prop":uid}));
    }
    if resp.dragged() && state.dragging && state.drag_prop == Some(uid) && state.drag_layer == layer {
        let delta = -(resp.drag_delta().x as f64);
        let step = state.drag_base.abs().max(1.0) * (1.25f64.ln() / 100.0);
        let next = (state.drag_base + delta * step).clamp(-1_000_000.0, 1_000_000.0);
        let comps = original.components();
        let new_value = if comps.len() <= 1 { json!(next) } else {
            let mut c = comps;
            if component < c.len() { c[component] = next; }
            json!(c)
        };
        if let Err(error) = exec(app, "prop.set", json!({"layer":layer,"prop":uid,"value":new_value,"merge":format!("am-ruler-{uid}-{component}")})) {
            state.status = error;
        }
        let _ = scope;
    }
    if resp.drag_stopped() && state.drag_prop == Some(uid) {
        state.dragging = false;
        state.drag_prop = None;
    }
    let x = rect.center().x;
    ui.painter().line_segment([Pos2::new(x, rect.top() - 2.0), Pos2::new(x, rect.bottom() + 1.0)], Stroke::new(1.5, base_colour));
}

fn format_value(value: &KeyValue) -> String {
    match value {
        KeyValue::Scalar(v) => format!("{v:.2}"),
        KeyValue::Vec2(v) => format!("{:.2}, {:.2}", v[0], v[1]),
        KeyValue::Vec3(v) => format!("{:.2}, {:.2}, {:.2}", v[0], v[1], v[2]),
        KeyValue::Color(v) => format!("{:.2}, {:.2}, {:.2}, {:.2}", v[0], v[1], v[2], v[3]),
        KeyValue::Bool(v) => if *v { "开".into() } else { "关".into() },
        KeyValue::Enum(v) => v.to_string(),
        KeyValue::Text(_) => "文本".into(),
        KeyValue::Path(_) => "路径".into(),
        KeyValue::Layer(v) => v.map(|v| v.to_string()).unwrap_or_else(|| "无".into()),
        KeyValue::Gradient(_) => "渐变".into(),
        KeyValue::Str(v) => v.clone(),
    }
}

fn draw_curve_panel(app: &mut EffectcraftApp, ui: &mut Ui, rect: Rect, state: &mut AmWorkspaceState) {
    let Some(cid) = app.session.active_comp_id() else { return; };
    let Some(lid) = selected_layer(app, state) else { return; };
    let Some(layer) = app.session.project.comp(cid).and_then(|c| c.layer(lid)).cloned() else { return; };
    let rows: Vec<PropRow> = property_rows(&layer, Panel::Curve).into_iter()
        .filter(|row| !row.static_only && !matches!(row.value, KeyValue::Path(_) | KeyValue::Layer(_) | KeyValue::Gradient(_)))
        .collect();
    if !state.selected_prop.is_some_and(|uid| rows.iter().any(|row| row.uid == uid)) {
        state.selected_prop = rows.iter().find(|row| row.keys.len() >= 2)
            .or_else(|| rows.iter().find(|row| !row.keys.is_empty()))
            .or_else(|| rows.first())
            .map(|row| row.uid);
    }
    let Some(uid) = state.selected_prop else {
        label(ui, rect, "当前图层没有可编辑的动画参数", DIM, 13.0, Align2::CENTER_CENTER);
        return;
    };
    let Some(prop) = layer.props.find(uid).cloned() else { return; };
    if prop.keys.is_empty() {
        label(ui, Rect::from_min_size(rect.min, Vec2::new(rect.width(), 40.0)), "无需先修改数值；可在上方添加关键帧", DIM, 12.0, Align2::LEFT_CENTER);
        interpolation_buttons(app, ui, rect, lid.0, uid);
        return;
    }

    let current_local = layer.layer_time(app.session.time());
    let selected_time = app.session.state.selected_keys.iter()
        .find(|key| key.layer == lid && key.prop == uid)
        .map(|key| key.time)
        .unwrap_or_else(|| prop.keys.iter().min_by_key(|key| (key.time.0 - current_local.0).abs()).map(|key| key.time).unwrap_or(current_local));
    if !app.session.state.selected_keys.iter().any(|key| key.layer == lid && key.prop == uid && key.time == selected_time) {
        select_key_at(app, lid, uid, selected_time);
    }
    let active_index = prop.keys.iter().position(|key| key.time == selected_time)
        .unwrap_or_else(|| prop.keys.iter().enumerate().min_by_key(|(_, key)| (key.time.0 - current_local.0).abs()).map(|(i, _)| i).unwrap_or(0));

    let graph = Rect::from_min_size(rect.min + Vec2::new(8.0, 8.0), Vec2::new(rect.width() - 16.0, (rect.height() * 0.62).max(90.0)));
    ui.painter().rect_filled(graph, 6.0, PANEL);
    for i in 0..5 {
        let y = graph.min.y + graph.height() * i as f32 / 4.0;
        ui.painter().line_segment([Pos2::new(graph.min.x, y), Pos2::new(graph.max.x, y)], Stroke::new(0.7, BORDER));
    }
    let first = prop.keys.first().map(|key| key.time).unwrap_or(Tick::ZERO);
    let last = prop.keys.last().map(|key| key.time).unwrap_or(first);
    let values: Vec<f64> = prop.keys.iter().map(|key| key.value.components().first().copied().unwrap_or(0.0)).collect();
    let min_v = values.iter().copied().fold(f64::INFINITY, f64::min);
    let max_v = values.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    let range = (max_v - min_v).abs().max(1.0);
    let span = (last.0 - first.0).max(1) as f64;
    let x_at = |time: Tick| graph.min.x + ((time.0 - first.0) as f64 / span) as f32 * graph.width();
    let y_at = |value: f64| graph.max.y - ((value - min_v) / range) as f32 * graph.height();
    let mut points = Vec::new();
    for i in 0..=96 {
        let t = Tick(first.0 + ((last.0 - first.0) as f64 * i as f64 / 96.0) as i64);
        let value = prop.value_at(t).components().first().copied().unwrap_or(0.0);
        points.push(Pos2::new(graph.min.x + graph.width() * i as f32 / 96.0, y_at(value)));
    }
    ui.painter().add(Shape::line(points, Stroke::new(2.0, ACCENT)));
    for (index, key) in prop.keys.iter().enumerate() {
        let point = Pos2::new(x_at(key.time), y_at(key.value.components().first().copied().unwrap_or(0.0)));
        let active = index == active_index;
        ui.painter().circle_filled(point, if active { 5.2 } else { 4.0 }, if active { ACCENT } else { KEY_INACTIVE });
        ui.painter().circle_stroke(point, if active { 5.2 } else { 4.0 }, Stroke::new(1.0, Color32::BLACK));
    }
    if let Some(key) = prop.keys.get(active_index) {
        let previous = active_index.checked_sub(1).and_then(|i| prop.keys.get(i));
        let next = prop.keys.get(active_index + 1);
        draw_curve_handle(app, ui, graph, lid.0, uid, key, previous, "in", min_v, range, first, last);
        draw_curve_handle(app, ui, graph, lid.0, uid, key, next, "out", min_v, range, first, last);
    }
    interpolation_buttons(app, ui, Rect::from_min_max(Pos2::new(rect.min.x, graph.max.y + 8.0), rect.max), lid.0, uid);
}

fn draw_curve_handle(
    app: &mut EffectcraftApp,
    ui: &mut Ui,
    graph: Rect,
    layer: u64,
    prop: u64,
    key: &effectcraft_keyframe::Keyframe,
    neighbour: Option<&effectcraft_keyframe::Keyframe>,
    side: &str,
    min_value: f64,
    value_range: f64,
    first: Tick,
    last: Tick,
) {
    let outgoing = side == "out";
    let Some(neighbour) = neighbour else { return; };
    let ease = if outgoing { key.out_ease.get(0) } else { key.in_ease.get(0) };
    let bezier = if outgoing { key.out_interp == effectcraft_keyframe::Interp::Bezier } else { key.in_interp == effectcraft_keyframe::Interp::Bezier };
    if !bezier && ease.is_none() { return; }
    let key_value = key.value.components().first().copied().unwrap_or(0.0);
    let neighbour_value = neighbour.value.components().first().copied().unwrap_or(key_value);
    let dt = if outgoing { Tick(neighbour.time.0 - key.time.0).seconds() } else { Tick(key.time.0 - neighbour.time.0).seconds() };
    if !dt.is_finite() || dt <= 0.000001 { return; }
    let default_speed = if outgoing { (neighbour_value - key_value) / dt } else { (key_value - neighbour_value) / dt };
    let speed = ease.map(|value| value.speed).unwrap_or(default_speed);
    let influence = ease.map(|value| value.influence * 100.0).unwrap_or(33.333).clamp(0.1, 100.0);
    let fraction = influence / 100.0;
    let handle_time = if outgoing { key.time.seconds() + dt * fraction } else { key.time.seconds() - dt * fraction };
    let handle_value = if outgoing { key_value + speed * dt * fraction } else { key_value - speed * dt * fraction };
    let span = (last.0 - first.0).max(1) as f64;
    let key_pos = Pos2::new(
        graph.min.x + ((key.time.0 - first.0) as f64 / span) as f32 * graph.width(),
        graph.max.y - ((key_value - min_value) / value_range) as f32 * graph.height(),
    );
    let handle_tick = Tick::from_seconds_f64(handle_time);
    let handle_pos = Pos2::new(
        graph.min.x + ((handle_tick.0 - first.0) as f64 / span) as f32 * graph.width(),
        graph.max.y - ((handle_value - min_value) / value_range) as f32 * graph.height(),
    );
    let neighbour_x = graph.min.x + ((neighbour.time.0 - first.0) as f64 / span) as f32 * graph.width();
    ui.painter().line_segment([key_pos, handle_pos], Stroke::new(1.2, ACCENT_BLUE));
    ui.painter().circle_filled(handle_pos, 5.8, ACCENT_BLUE);
    ui.painter().circle_stroke(handle_pos, 7.0, Stroke::new(1.0, Color32::BLACK));
    let hit = Rect::from_center_size(handle_pos, Vec2::splat(22.0));
    let response = ui.interact(hit, Id::new(("am-curve-handle", prop, key.time.0, side)), Sense::drag());
    if response.dragged() {
        let pointer = response.interact_pointer_pos().unwrap_or(handle_pos);
        let segment_width = (neighbour_x - key_pos.x).abs().max(1.0);
        let new_influence = ((pointer.x - key_pos.x).abs() / segment_width * 100.0).clamp(0.1, 100.0) as f64;
        let fraction = new_influence / 100.0;
        let pointer_value = min_value + ((graph.max.y - pointer.y) / graph.height().max(1.0)) as f64 * value_range;
        let new_speed = if outgoing {
            (pointer_value - key_value) / (dt * fraction.max(0.001))
        } else {
            (key_value - pointer_value) / (dt * fraction.max(0.001))
        };
        if new_speed.is_finite() {
            if let Err(error) = exec(app, "keys.setEase", json!({
                "layer":layer,"prop":prop,"time":key.time.seconds(),
                "side":side,"speed":new_speed,"influence":new_influence,
                "merge":format!("am-curve-{prop}-{}-{side}",key.time.0)
            })) {
                app.say(ui.ctx(), error);
            }
        }
    }
}

fn interpolation_buttons(app: &mut EffectcraftApp, ui: &mut Ui, rect: Rect, layer: u64, prop: u64) {
    let labels = [("线性", "linear"), ("贝塞尔", "bezier"), ("自动", "autoBezier"), ("保持", "hold")];
    let w = (rect.width() - 18.0) / 4.0;
    for (i, (text, mode)) in labels.into_iter().enumerate() {
        let r = Rect::from_min_size(Pos2::new(rect.min.x + i as f32 * (w + 4.0), rect.min.y + 7.0), Vec2::new(w, 27.0));
        if click_button(ui, r, text, false).clicked() {
            let _ = exec(app, "keys.interpolation", json!({"interpolation":mode}));
        }
    }
    let ease = Rect::from_min_size(Pos2::new(rect.min.x + 8.0, rect.min.y + 43.0), Vec2::new(100.0, 27.0));
    if click_button(ui, ease, "缓入缓出", false).clicked() {
        let _ = exec(app, "keys.easyEase", json!({}));
    }
    if let Some(key) = app.session.state.selected_keys.iter().find(|key| key.layer.0 == layer && key.prop == prop).copied() {
        let key_time = key.time.seconds();
        let info = exec(app, "keys.info", json!({"keys":[{"layer":layer,"prop":key.prop,"time":key_time}]})).ok()
            .and_then(|v| v.as_array().and_then(|a| a.first()).cloned());
        if let Some(info) = info {
            let in_ease = info.get("inEase").and_then(|v| v.get(0));
            let out_ease = info.get("outEase").and_then(|v| v.get(0));
            let mut in_speed = in_ease.and_then(|v| v.get("speed")).and_then(JsonValue::as_f64).unwrap_or(0.0);
            let mut in_inf = in_ease.and_then(|v| v.get("influence")).and_then(JsonValue::as_f64).unwrap_or(33.333);
            let mut out_speed = out_ease.and_then(|v| v.get("speed")).and_then(JsonValue::as_f64).unwrap_or(0.0);
            let mut out_inf = out_ease.and_then(|v| v.get("influence")).and_then(JsonValue::as_f64).unwrap_or(33.333);
            ui.add_space(6.0);
            ui.label(RichText::new("曲线控制点").color(ACCENT).size(11.0));
            let change_in = ui.add(egui::Slider::new(&mut in_inf, 0.1..=100.0).text("入点影响"));
            let change_out = ui.add(egui::Slider::new(&mut out_inf, 0.1..=100.0).text("出点影响"));
            if change_in.changed() {
                let _ = exec(app, "keys.setEase", json!({"layer":layer,"prop":key.prop,"time":key_time,"side":"in","influence":in_inf}));
            }
            if change_out.changed() {
                let _ = exec(app, "keys.setEase", json!({"layer":layer,"prop":key.prop,"time":key_time,"side":"out","influence":out_inf}));
            }
            let speed_in = ui.add(egui::DragValue::new(&mut in_speed).speed(0.1).prefix("入点速度 "));
            let speed_out = ui.add(egui::DragValue::new(&mut out_speed).speed(0.1).prefix("出点速度 "));
            if speed_in.changed() {
                let _ = exec(app, "keys.setEase", json!({"layer":layer,"prop":key.prop,"time":key_time,"side":"in","speed":in_speed}));
            }
            if speed_out.changed() {
                let _ = exec(app, "keys.setEase", json!({"layer":layer,"prop":key.prop,"time":key_time,"side":"out","speed":out_speed}));
            }
        }
    }
}

fn draw_effect_browser(app: &mut EffectcraftApp, ui: &mut Ui, rect: Rect, state: &mut AmWorkspaceState) {
    let categories = effectcraft_engine::effects::categories();
    let category_rect = Rect::from_min_size(rect.min, Vec2::new(rect.width(), 38.0));
    run_layout(ui, category_rect, |category_ui| {
        egui::ScrollArea::horizontal().id_salt("am-effect-categories").auto_shrink([false, false]).show(category_ui, |ui| {
            ui.horizontal(|ui| {
                if ui.add_sized([58.0, 27.0], egui::Button::new("全部").fill(if state.category.is_none() { Color32::from_rgb(39,75,66) } else { PANEL_ALT })).clicked() {
                    state.category = None;
                }
                for category in &categories {
                    let text = format!("{category}");
                    let width = ((text.chars().count() as f32 * 9.0) + 24.0).clamp(70.0, 128.0);
                    if ui.add_sized([width, 27.0], egui::Button::new(text).fill(if state.category.as_deref() == Some(*category) { Color32::from_rgb(39,75,66) } else { PANEL_ALT })).clicked() {
                        state.category = if state.category.as_deref() == Some(*category) { None } else { Some((*category).to_string()) };
                    }
                }
            });
        });
    });
    let search_rect = Rect::from_min_size(Pos2::new(rect.min.x + 6.0, category_rect.max.y), Vec2::new(rect.width() - 12.0, 30.0));
    let mut query = state.query.clone();
    let resp = ui.put(search_rect, egui::TextEdit::singleline(&mut query).hint_text("搜索全部效果"));
    state.query = query;
    let _ = resp;
    let list_rect = Rect::from_min_max(Pos2::new(rect.min.x, search_rect.max.y + 4.0), rect.max);
    run_layout(ui, list_rect, |child| {
        egui::ScrollArea::vertical().id_salt("am-full-effects-browser").auto_shrink([false, false]).show(child, |ui| {
            let query = state.query.trim().to_lowercase();
            for spec in effectcraft_engine::effects::all() {
                if state.category.as_ref().is_some_and(|c| c != spec.category) { continue; }
                if !query.is_empty() && !effectcraft_engine::effects::name_matches(spec, &query) && !spec.category.to_lowercase().contains(&query) { continue; }
                let r = ui.available_rect_before_wrap();
                let h = Rect::from_min_size(r.min, Vec2::new(r.width(), 38.0));
                let resp = ui.interact(h, Id::new(("am-browser-effect", spec.id)), Sense::click());
                ui.painter().rect_filled(h, 5.0, if resp.hovered() { PANEL_ALT } else { PANEL });
                label(ui, Rect::from_min_size(h.min + Vec2::new(9.0, 0.0), Vec2::new(h.width() - 100.0, h.height())), spec.name, TEXT, 12.0, Align2::LEFT_CENTER);
                label(ui, Rect::from_min_size(Pos2::new(h.max.x - 96.0, h.min.y), Vec2::new(88.0, h.height())), spec.category, DIM, 9.0, Align2::RIGHT_CENTER);
                if resp.clicked() {
                    if let Some(lid) = selected_layer(app, state) {
                        match exec(app, "effect.apply", json!({"effect":spec.id,"layers":[lid.0]})) {
                            Ok(_) => { state.page = Page::Editor; state.panel = Panel::Effects; state.status = format!("已添加 {}", spec.name); state.selected_effect = Some(spec.id.to_string()); }
                            Err(error) => state.status = error,
                        }
                    } else { state.status = "先选择图层".into(); }
                }
                ui.allocate_rect(h, Sense::hover());
                ui.add_space(3.0);
            }
        });
    });
}

fn show_browser_back(app: &mut EffectcraftApp, ui: &mut Ui, state: &mut AmWorkspaceState) {
    if state.page != Page::Browser { return; }
    let r = Rect::from_min_size(Pos2::new(ui.min_rect().min.x, ui.min_rect().min.y), Vec2::new(100.0, 24.0));
    if click_button(ui, r, "返回", false).clicked() { state.page = Page::Editor; }
    let _ = app;
}

