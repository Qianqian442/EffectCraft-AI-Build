#!/usr/bin/env python3
"""Add an optional purple appearance palette without changing any widget geometry or actions."""
from __future__ import annotations

import os
from pathlib import Path


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source anchor, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    theme_path = root / "crates/ui-egui/src/theme.rs"
    choices_path = root / "crates/engine/src/settings/prefs/choices.rs"
    theme = theme_path.read_text(encoding="utf-8")
    choices = choices_path.read_text(encoding="utf-8")

    marker = "EFFECTCRAFT_PURPLE_THEME_V1"
    if marker not in theme:
        theme = replace_once(
            theme,
            "    Darker,\n    Light,\n",
            "    Darker,\n    /// A dark graphite palette with purple accents.\n    Purple,\n    Light,\n",
            "Purple ThemeKind",
        )
        theme = replace_once(
            theme,
            '            "dark" | "default" => Some(ThemeKind::Dark),\n            "darker" | "darkest" => Some(ThemeKind::Darker),\n            "light" => Some(ThemeKind::Light),',
            '            "dark" | "default" => Some(ThemeKind::Dark),\n            "darker" | "darkest" | "light" => Some(ThemeKind::Dark),\n            "purple" => Some(ThemeKind::Purple),',
            "Purple theme name parser",
        )
        theme = replace_once(
            theme,
            '            ThemeKind::Dark => "dark",\n            ThemeKind::Darker => "darker",\n            ThemeKind::Light => "light",',
            '            ThemeKind::Dark => "dark",\n            ThemeKind::Darker => "dark",\n            ThemeKind::Purple => "purple",\n            ThemeKind::Light => "dark",',
            "Purple theme name",
        )
        palette_anchor = """            ThemeKind::Light => Tokens {
                app_bg: Color32::from_rgb(0xb4, 0xb4, 0xb4),"""
        palette = """            // EFFECTCRAFT_PURPLE_THEME_V1: colours only; every layout metric and action is inherited.
            ThemeKind::Purple => Tokens {
                app_bg: Color32::from_rgb(0x14, 0x10, 0x1b),
                header_bg: Color32::from_rgb(0x22, 0x19, 0x2d),
                panel_bg: Color32::from_rgb(0x29, 0x20, 0x35),
                focus: Color32::from_rgb(0x9b, 0x6b, 0xf5),
                accent: Color32::from_rgb(0x9b, 0x6b, 0xf5),
                accent_hover: Color32::from_rgb(0xb4, 0x8c, 0xfa),
                hover: Color32::from_rgb(0x38, 0x2b, 0x47),
                pressed: Color32::from_rgb(0x49, 0x36, 0x5c),
                field_bg: Color32::from_rgb(0x1d, 0x17, 0x26),
                field_border: Color32::from_rgb(0x51, 0x41, 0x67),
                separator: Color32::from_rgb(0x44, 0x36, 0x4f),
                row: Color32::from_rgb(0x29, 0x21, 0x32),
                row_alt: Color32::from_rgb(0x2d, 0x25, 0x37),
                row_selected: Color32::from_rgb(0x46, 0x30, 0x5e),
                hot_text: Color32::from_rgb(0xc0, 0x9e, 0xff),
                tl_bg: Color32::from_rgb(0x1a, 0x14, 0x23),
                tl_ruler_bg: Color32::from_rgb(0x2a, 0x21, 0x36),
                tl_ruler_tick: Color32::from_rgb(0x7b, 0x6a, 0x8a),
                tl_ruler_text: Color32::from_rgb(0xc7, 0xb5, 0xda),
                cti: Color32::from_rgb(0xb4, 0x8c, 0xfa),
                work_area: Color32::from_rgb(0x5a, 0x47, 0x73),
                keyframe_selected: Color32::from_rgb(0xb4, 0x8c, 0xfa),
                timecode: Color32::from_rgb(0xc0, 0x9e, 0xff),
                fx_header: Color32::from_rgb(0x34, 0x28, 0x3f),
                fx_header_active: Color32::from_rgb(0x4b, 0x35, 0x70),
                tl_graph_selected: Color32::from_rgb(0x37, 0x2b, 0x45),
                switch_well: Color32::from_rgb(0x1e, 0x18, 0x28),
                tl_nav_bar: Color32::from_rgb(0x71, 0x5a, 0x90),
                tl_work_area_bar: Color32::from_rgb(0x84, 0x6d, 0xa6),
                expr_bg: Color32::from_rgb(0x1f, 0x17, 0x28),
                ..dark
            },
            ThemeKind::Light => Tokens {
                app_bg: Color32::from_rgb(0xb4, 0xb4, 0xb4),"""
        theme = replace_once(theme, palette_anchor, palette, "Purple token palette")

    choices_marker = "EFFECTCRAFT_PURPLE_THEME_CHOICE_V1"
    if choices_marker not in choices:
        choices = replace_once(
            choices,
            'pub const DARK_THEMES: &[(&str, &str)] = &[("Dark", "dark"), ("Darker", "darker")];',
            '// EFFECTCRAFT_PURPLE_THEME_CHOICE_V1\npub const DARK_THEMES: &[(&str, &str)] = &[(\"原版\", \"dark\"), (\"紫色\", \"purple\")];',
            "Purple dark-theme choice",
        )
        choices = replace_once(
            choices,
            'pub const LIGHT_THEMES: &[(&str, &str)] = &[("Light", "light")];',
            'pub const LIGHT_THEMES: &[(&str, &str)] = &[("原版", "light")];',
            "Original palette in light appearance mode",
        )
        choices = replace_once(
            choices,
            'pub const THEMES: &[(&str, &str)] = &[("Dark", "dark"), ("Darker", "darker"), ("Light", "light")];',
            'pub const THEMES: &[(&str, &str)] = &[("原版", "dark"), ("紫色", "purple")];',
            "Purple legacy-theme choice",
        )

    if "ThemeKind::Purple => \"purple\"" not in theme or "ThemeKind::Purple => Tokens" not in theme:
        raise SystemExit("Purple theme palette or persistent theme name is incomplete.")
    if '("原版", "dark")' not in choices or '("紫色", "purple")' not in choices:
        raise SystemExit("Only 原版 and 紫色 may be selectable in Settings ▸ Appearance.")
    if '("原版", "light")' not in choices:
        raise SystemExit("Light appearance mode must use the original palette, not a third theme.")
    theme_choice_lines = "\n".join(
        line for line in choices.splitlines()
        if any(line.startswith(f"pub const {name}:") for name in ("DARK_THEMES", "LIGHT_THEMES", "THEMES"))
    )
    if any(label in theme_choice_lines for label in ('"Dark"', '"Darker"', '"Light"')):
        raise SystemExit("Legacy English theme labels remain in the palette choice lists.")

    # Put the purple-theme selector on the Home account-management row, not only in Settings.
    # The Home control calls EffectCraft's existing persistent set_theme path.
    account_path = root / "crates/ui-egui/src/account.rs"
    if not account_path.is_file():
        raise SystemExit("Home account-management source is missing; cannot install the theme shortcut.")
    account = account_path.read_text(encoding="utf-8")
    home_theme_marker = "EFFECTCRAFT_HOME_PURPLE_THEME_BUTTON_V1"
    if home_theme_marker not in account:
        plugin_button = '''                            if ui.button("插件管理").clicked() {
                                plugin_manager_open = true;
                                app.ui.status = "正在打开主页插件管理…".into();
                            }'''
        theme_button = plugin_button + '''
                            // EFFECTCRAFT_HOME_PURPLE_THEME_BUTTON_V1
                            let mut chosen_theme: Option<crate::theme::ThemeKind> = None;
                            ui.menu_button("主题颜色", |ui| {
                                if ui.button("原版主题").clicked() {
                                    chosen_theme = Some(crate::theme::ThemeKind::Dark);
                                    ui.close();
                                }
                                if ui.button("紫色主题").clicked() {
                                    chosen_theme = Some(crate::theme::ThemeKind::Purple);
                                    ui.close();
                                }
                            });
                            if let Some(theme) = chosen_theme {
                                app.set_theme(ctx, theme);
                            }'''
        if account.count(plugin_button) != 1:
            raise SystemExit("Home account/plugin row anchor was not found exactly once.")
        account = account.replace(plugin_button, theme_button, 1)
        account_path.write_text(account, encoding="utf-8")
    if home_theme_marker not in account:
        raise SystemExit("Home purple-theme button was not installed.")
    theme_path.write_text(theme, encoding="utf-8")
    choices_path.write_text(choices, encoding="utf-8")
    if any(f'ui.button("{label}")' in account for label in ("深色主题", "更深主题", "浅色主题")):
        raise SystemExit("Legacy theme options remain visible in the Home theme menu.")
    print("Added exactly two Home/Settings theme choices: 原版主题 and 紫色主题.")
    print("Existing widget positions, sizes, hit targets and commands are unchanged.")


if __name__ == "__main__":
    main()
