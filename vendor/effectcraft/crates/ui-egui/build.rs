//! Bake the contributor credits into the binary as static Rust tables. Nothing is read at run time.
//!
//! - contributors/contributors.json: commit stats per GitHub username, with a mark for whose
//!   people.toml entry is verified.
//! - contributors/people.toml: the names people chose for themselves. A name is used only when the
//!   JSON says the entry was verified (`people_entry`).
//!
//! A missing or malformed file gives empty tables (or no names) and a warning.

use std::fmt::Write as _;

use serde_json::Value;

fn main() {
    let cover_dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("assets/nova-effect-covers");
    for (cfg, file) in [
        ("nova_vignette_cover", "nova-effect-vignette.png"),
        ("nova_capcut_posterize_cover", "nova-effect-capcut-posterize.png"),
        ("nova_gm_scanlines_cover", "nova-effect-gm-scanlines.png"),
        ("nova_capcut_invert_cover", "nova-effect-capcut-invert.png"),
        ("nova_capcut_sepia_cover", "nova-effect-capcut-sepia.png"),
        ("nova_capcut_temperature_cover", "nova-effect-capcut-temperature.png"),
        ("nova_capcut_saturation_cover", "nova-effect-capcut-saturation.png"),
        ("nova_am_exposure_cover", "nova-effect-am-exposure.png"),
        ("nova_capcut_threshold_cover", "nova-effect-capcut-threshold.png"),
        ("nova_capcut_vignette_cover", "nova-effect-capcut-vignette.png"),
        ("nova_capcut_pixelate_cover", "nova-effect-capcut-pixelate.png"),
        ("nova_ae_exposure_cover", "nova-effect-ae-exposure.png"),
        ("nova_ae_remove_color_matting_cover", "nova-effect-ae-remove-color-matting.png"),
        ("nova_ae_mosaic_cover", "nova-effect-ae-mosaic.png"),
        ("nova_capcut_bleach_bypass_cover", "nova-effect-capcut-bleach-bypass.png"),
        ("nova_capcut_cross_process_cover", "nova-effect-capcut-cross-process.png"),
        ("nova_capcut_clean_cover", "nova-effect-capcut-clean.png"),
        ("nova_capcut_cinema_bars_cover", "nova-effect-capcut-cinema-bars.png"),
        ("nova_ae_alpha_add_cover", "nova-effect-ae-alpha-add.png"),
        ("nova_ae_alpha_levels_cover", "nova-effect-ae-alpha-levels.png"),
        ("nova_ae_color_balance_hls_cover", "nova-effect-ae-color-balance-hls.png"),
        ("nova_ae_black_white_cover", "nova-effect-ae-black-and-white.png"),
        ("nova_capcut_matte_cover", "nova-effect-capcut-matte.png"),
        ("nova_ae_offset_cover", "nova-effect-ae-offset.png"),
        ("nova_capcut_thermal_cover", "nova-effect-capcut-thermal.png"),
        ("nova_capcut_duotone_pink_teal_cover", "nova-effect-capcut-duotone-pink-teal.png"),
        ("nova_capcut_duotone_red_cyan_cover", "nova-effect-capcut-duotone-red-cyan.png"),
        ("nova_capcut_pop_art_cover", "nova-effect-capcut-pop-art.png"),
        ("nova_ae_levels_cover", "nova-effect-ae-levels.png"),
        ("nova_ae_cc_threshold_cover", "nova-effect-ae-cc-threshold.png"),
        ("nova_ae_cc_threshold_rgb_cover", "nova-effect-ae-cc-threshold-rgb.png"),
        ("nova_ae_invert_cover", "nova-effect-ae-invert.png"),
        ("nova_ae_mirror_cover", "nova-effect-ae-mirror.png"),
        ("nova_ae_maximum_cover", "nova-effect-ae-maximum.png"),
        ("nova_ae_minimum_cover", "nova-effect-ae-minimum.png"),
        ("nova_ae_tint_hlsh_cover", "nova-effect-ae-tint-highlights-shadows.png"),
        ("nova_ae_motion_tile_cover", "nova-effect-ae-motion-tile.png"),
        ("nova_ae_polar_coordinates_cover", "nova-effect-ae-polar-coordinates.png"),
        ("nova_ae_simple_choker_cover", "nova-effect-ae-simple-choker.png"),
        ("nova_ae_noise_alpha_cover", "nova-effect-ae-noise-alpha.png"),
        ("nova_ae_venetian_blinds_cover", "nova-effect-ae-venetian-blinds.png"),
        ("nova_ae_solid_composite_cover", "nova-effect-ae-solid-composite.png"),
        ("nova_ae_find_edges_cover", "nova-effect-ae-find-edges.png"),

        ("nova_ae_tritone_cover", "nova-effect-ae-tritone.png"),
        ("nova_ae_luma_key_cover", "nova-effect-ae-luma-key.png"),
        ("nova_ae_grid_cover", "nova-effect-ae-grid.png"),

        ("nova_capcut_wave_cover", "nova-effect-capcut-wave.png"),
        ("nova_capcut_scan_lines_cover", "nova-effect-capcut-scan-lines.png"),
        ("nova_capcut_chromatic_cover", "nova-effect-capcut-chromatic.png"),
        ("nova_capcut_bulge_cover", "nova-effect-capcut-bulge.png"),
        ("nova_capcut_zigzag_cover", "nova-effect-capcut-zigzag.png"),
        ("nova_capcut_zoom_in_cover", "nova-effect-capcut-zoom-in.png"),
        ("nova_capcut_zoom_out_cover", "nova-effect-capcut-zoom-out.png"),
        ("nova_capcut_pop_cover", "nova-effect-capcut-pop.png"),
        ("nova_capcut_flash_cover", "nova-effect-capcut-flash.png"),
        ("nova_capcut_fade_in_cover", "nova-effect-capcut-fade-in.png"),
        ("nova_capcut_fade_out_cover", "nova-effect-capcut-fade-out.png"),
        ("nova_capcut_strobe_cover", "nova-effect-capcut-strobe.png"),
        ("nova_capcut_rolling_shutter_cover", "nova-effect-capcut-rolling-shutter.png"),
        ("nova_capcut_heat_haze_cover", "nova-effect-capcut-heat-haze.png"),
        ("nova_capcut_wiggle_cover", "nova-effect-capcut-wiggle.png"),
        ("nova_capcut_slit_scan_cover", "nova-effect-capcut-slit-scan.png"),
        ("nova_capcut_butterfly_cover", "nova-effect-capcut-butterfly.png"),
        ("nova_ae_brightness_contrast_cover", "nova-effect-ae-brightness-contrast.png"),
        ("nova_ae_tint_cover", "nova-effect-ae-tint.png"),
        ("nova_vegas_black_white_cover", "nova-effect-vegas-black-white.png"),
        ("nova_vegas_brightness_contrast_cover", "nova-effect-vegas-brightness-contrast.png"),
        ("nova_vibrance_cover", "nova-effect-vibrance.png"),
        ("nova_am_invert_cover", "nova-effect-am-invert.png"),
        ("nova_solarize_cover", "nova-effect-solarize.png"),
        ("nova_ae_posterize_cover", "nova-effect-ae-posterize.png"),
        ("nova_ae_threshold_cover", "nova-effect-ae-threshold.png"),
        ("nova_capcut_cold_fade_cover", "nova-effect-capcut-cold-fade.png"),
        ("nova_capcut_pastel_cover", "nova-effect-capcut-pastel.png"),
        ("nova_capcut_silver_cover", "nova-effect-capcut-silver.png"),
        ("nova_ae_alpha_from_max_cover", "nova-effect-ae-alpha-from-max.png"),
        ("nova_capcut_warm_fade_cover", "nova-effect-capcut-warm-fade.png"),
        ("nova_ae_fill_cover", "nova-effect-ae-fill.png"),
        ("nova_capcut_gradient_map_cover", "nova-effect-capcut-gradient-map.png"),
        ("nova_ae_emboss_cover", "nova-effect-ae-emboss.png"),
        ("nova_ae_fastboxblur_cover", "nova-effect-ae-fastboxblur.png"),
        ("nova_ae_sharpen_cover", "nova-effect-ae-sharpen.png"),
        ("nova_capcut_bw_film_cover", "nova-effect-capcut-bw-film.png"),
        ("nova_capcut_cel_shade_cover", "nova-effect-capcut-cel-shade.png"),
        ("nova_capcut_cinestill_cover", "nova-effect-capcut-cinestill.png"),
        ("nova_capcut_clarity_cover", "nova-effect-capcut-clarity.png"),
        ("nova_capcut_dusk_cover", "nova-effect-capcut-dusk.png"),
        ("nova_capcut_dreamy_cover", "nova-effect-capcut-dreamy.png"),
        ("nova_capcut_digital_noise_cover", "nova-effect-capcut-digital-noise.png"),
        ("nova_capcut_crt_cover", "nova-effect-capcut-crt.png"),
        ("nova_capcut_arcade_cover", "nova-effect-capcut-arcade.png"),
        ("nova_capcut_barcode_cover", "nova-effect-capcut-barcode.png"),
        ("nova_capcut_bloom_cover", "nova-effect-capcut-bloom.png"),
        ("nova_capcut_bokeh_cover", "nova-effect-capcut-bokeh.png"),
        ("nova_capcut_chromatic_pulse_cover", "nova-effect-capcut-chromatic-pulse.png"),
        ("nova_capcut_cyberpunk_cover", "nova-effect-capcut-cyberpunk.png"),
        ("nova_capcut_diagonal_stripes_cover", "nova-effect-capcut-diagonal-stripes.png"),
        ("nova_capcut_dust_cover", "nova-effect-capcut-dust.png"),
        ("nova_capcut_anime_lines_cover", "nova-effect-capcut-anime-lines.png"),
        ("nova_capcut_block_glitch_cover", "nova-effect-capcut-block-glitch.png"),
        ("nova_capcut_crosshatch_cover", "nova-effect-capcut-crosshatch.png"),
        ("nova_capcut_edge_detect_cover", "nova-effect-capcut-edge-detect.png"),
        ("nova_capcut_edge_glow_cover", "nova-effect-capcut-edge-glow.png"),
        ("nova_capcut_end_reel_cover", "nova-effect-capcut-end-reel.png"),
        ("nova_capcut_engraving_cover", "nova-effect-capcut-engraving.png"),
        ("nova_capcut_anamorphic_cover", "nova-effect-capcut-anamorphic.png"),
        ("nova_capcut_aura_cover", "nova-effect-capcut-aura.png"),
        ("nova_capcut_bokeh_hearts_cover", "nova-effect-capcut-bokeh-hearts.png"),
        ("nova_capcut_dream_blur_cover", "nova-effect-capcut-dream-blur.png"),
        ("nova_capcut_drop_shadow_cover", "nova-effect-capcut-drop-shadow.png"),
        ("nova_capcut_echo_triple_cover", "nova-effect-capcut-echo-triple.png"),
        ("nova_capcut_cross_zoom_cover", "nova-effect-capcut-cross-zoom.png"),
        ("nova_capcut_countdown_ring_cover", "nova-effect-capcut-countdown-ring.png"),
        ("nova_capcut_ascii_cover", "nova-effect-capcut-ascii.png"),
        ("nova_capcut_comic_cover", "nova-effect-capcut-comic.png"),
        ("nova_capcut_color_splash_cover", "nova-effect-capcut-color-splash.png"),
        ("nova_capcut_circles_overlay_cover", "nova-effect-capcut-circles-overlay.png"),
        ("nova_capcut_electricity_cover", "nova-effect-capcut-electricity.png"),
        ("nova_bcc_brightnesscontrast_cover", "nova-effect-bcc-brightnesscontrast.png"),
        ("nova_bcc_tritone_cover", "nova-effect-bcc-tritone.png"),
        ("nova_bcc_scanline_cover", "nova-effect-bcc-scanline.png"),
        ("nova_bcc_weave_cover", "nova-effect-bcc-weave.png"),
        ("nova_bcc_radialblur_cover", "nova-effect-bcc-radial-blur.png"),
        ("nova_bcc_spiralblur_cover", "nova-effect-bcc-spiral-blur.png"),
        ("nova_bcc_fastlensblur_cover", "nova-effect-bcc-fast-lens-blur.png"),
        ("nova_bcc_videoglitch_cover", "nova-effect-bcc-video-glitch.png"),
        ("nova_nv_gaussian_blur_cover", "nova-effect-nv-gaussian-blur.png"),
        ("nova_nv_luma_key_cover", "nova-effect-nv-luma-key.png"),
        ("nova_nv_rgb_radial_cover", "nova-effect-nv-rgb-radial.png"),
        ("nova_nv_vignette_cover", "nova-effect-nv-vignette.png"),
        ("nova_nv_depth_generator_cover", "nova-effect-nv-depth-generator.png"),
        ("nova_nv_luma_fade_cover", "nova-effect-nv-luma-fade.png"),
        ("nova_nv_channel_invert_cover", "nova-effect-nv-channel-invert.png"),
        ("nova_nv_stylize_invert_cover", "nova-effect-nv-stylize-invert.png"),
        ("nova_nv_find_edges_cover", "nova-effect-nv-find-edges.png"),
        ("nova_nv_emboss_cover", "nova-effect-nv-emboss.png"),
        ("nova_nv_tint_cover", "nova-effect-nv-tint.png"),
        ("nova_nv_grain_cover", "nova-effect-nv-grain.png"),
        ("nova_nv_channel_soften_cover", "nova-effect-nv-channel-soften.png"),
        ("nova_nv_chroma_key_cover", "nova-effect-nv-chroma-key.png"),
        ("nova_nv_circulate_cover", "nova-effect-nv-circulate.png"),
        ("nova_nv_mosaic_cover", "nova-effect-nv-mosaic.png"),
        ("nova_nv_led_cover", "nova-effect-nv-led.png"),
        ("nova_nv_hexagon_cover", "nova-effect-nv-hexagon.png"),
        ("nova_capcut_tv_static_cover", "nova-effect-capcut-tv-static.png"),
        ("nova_capcut_film_grain_cover", "nova-effect-capcut-film-grain.png"),
        ("nova_capcut_mosaic_cover", "nova-effect-capcut-mosaic.png"),
        ("nova_capcut_synthwave_cover", "nova-effect-capcut-synthwave.png"),
        ("nova_capcut_shaking_cover", "nova-effect-capcut-shaking.png"),
        ("nova_capcut_ripple_cover", "nova-effect-capcut-ripple.png"),

        ("nova_capcut_shadow_play_cover", "nova-effect-capcut-shadow-play.png"),
        ("nova_capcut_tunnel_vision_cover", "nova-effect-capcut-tunnel-vision.png"),
        ("nova_blurr_color_key_cover", "nova-effect-blurr-color-key.png"),
        ("nova_ae_reduceinterlace_cover", "nova-effect-ae-reduceinterlace.png"),
        ("nova_ultramotion_height_displace_cover", "nova-effect-ultramotion-height-displace.png"),
        ("nova_ultramotion_gradient_flow_cover", "nova-effect-ultramotion-gradient-flow.png"),
        ("nova_ultramotion_luminance_fog_cover", "nova-effect-ultramotion-luminance-fog.png"),
        ("nova_blurr_color_ramp_cover", "nova-effect-blurr-color-ramp.png"),
        ("nova_capcut_light_leak_cover", "nova-effect-capcut-light-leak.png"),
        ("nova_capcut_pinch_cover", "nova-effect-capcut-pinch.png"),
        ("nova_capcut_vortex_cover", "nova-effect-capcut-vortex.png"),
        ("nova_blurr_flash_cover", "nova-effect-blurr-flash.png"),
        ("nova_capcut_pulse_wave_cover", "nova-effect-capcut-pulse-wave.png"),
        ("nova_capcut_hex_pixelate_cover", "nova-effect-capcut-hex-pixelate.png"),
        ("nova_ae_checkerboard_cover", "nova-effect-ae-checkerboard.png"),
        ("nova_ae_circle_cover", "nova-effect-ae-circle.png"),
        ("nova_ae_ellipse_cover", "nova-effect-ae-ellipse.png"),
        ("nova_ae_coloremboss_cover", "nova-effect-ae-coloremboss.png"),
        ("nova_ae_colorrange_cover", "nova-effect-ae-colorrange.png"),
        ("nova_ae_cornerpin_cover", "nova-effect-ae-cornerpin.png"),
        ("nova_ae_extract_cover", "nova-effect-ae-extract.png"),
        ("nova_ae_innerouterkey_cover", "nova-effect-ae-innerouterkey.png"),
        ("nova_ae_iriswipe_cover", "nova-effect-ae-iriswipe.png"),
        ("nova_ae_leavecolor_cover", "nova-effect-ae-leavecolor.png"),
        ("nova_ae_median_cover", "nova-effect-ae-median.png"),
        ("nova_ae_noisehls_cover", "nova-effect-ae-noisehls.png"),
        ("nova_ae_radialwipe_cover", "nova-effect-ae-radialwipe.png"),
        ("nova_ae_ramp_cover", "nova-effect-ae-ramp.png"),
        ("nova_capcut_duotone_pinkteal_cover", "nova-effect-capcut-duotone-pinkteal.png"),
        ("nova_capcut_duotone_redcyan_cover", "nova-effect-capcut-duotone-redcyan.png"),

    ] {
        println!("cargo:rustc-check-cfg=cfg({cfg})");
        let path = cover_dir.join(file);
        println!("cargo:rerun-if-changed={}", path.display());
        if path.is_file() {
            println!("cargo:rustc-cfg={cfg}");
        }
    }
    let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../contributors");
    let json = read(&dir.join("contributors.json"), "the About window shows no contributors", |t| serde_json::from_str::<Value>(t).map_err(|e| e.to_string()))
        .unwrap_or(Value::Null);
    let people =
        read(&dir.join("people.toml"), "contributors are shown by username only", |t| t.parse::<toml::Table>().map_err(|e| e.to_string())).unwrap_or_default();
    let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap_or_default()).join("credits.rs");
    if let Err(e) = std::fs::write(&out, generate(&json, &people)) {
        println!("cargo::warning=writing {}: {e}", out.display());
    }
}

fn read<T>(path: &std::path::Path, fallback: &str, parse: impl Fn(&str) -> Result<T, String>) -> Option<T> {
    println!("cargo::rerun-if-changed={}", path.display());
    let r = std::fs::read_to_string(path).map_err(|e| e.to_string()).and_then(|t| parse(&t));
    if let Err(e) = &r {
        println!("cargo::warning={}: {e}; {fallback}", path.display());
    }
    r.ok()
}

/// A non-empty string field of someone's people.toml entry, as a Rust `Option<&str>` literal.
fn name(v: Option<&str>) -> String {
    match v.map(str::trim).filter(|s| !s.is_empty()) {
        Some(x) => format!("Some({x:?})"),
        None => "None".into(),
    }
}

fn s(v: &Value, k: &str) -> String {
    format!("{:?}", v.get(k).and_then(Value::as_str).unwrap_or(""))
}

fn n(v: &Value, k: &str) -> u64 {
    v.get(k).and_then(Value::as_u64).unwrap_or(0)
}

fn rows(json: &Value, k: &str) -> Vec<Value> {
    json.get(k).and_then(Value::as_array).cloned().unwrap_or_default()
}

fn generate(json: &Value, people: &toml::Table) -> String {
    let mut o = String::new();
    let _ = writeln!(o, "pub static TOTAL_COMMITS: u64 = {};", n(json, "commits"));
    let _ = writeln!(o, "pub static CONTRIBUTORS: &[Contributor] = &[");
    for c in rows(json, "contributors") {
        let login = c.get("login").and_then(Value::as_str).unwrap_or("");
        if login.is_empty() {
            continue;
        }
        // Names only from a verified, self-chosen people.toml entry.
        let entry = people.get("people").and_then(|p| p.get(login)).filter(|_| c.get("people_entry").and_then(Value::as_bool) == Some(true));
        let field = |k: &str| entry.and_then(|e| e.get(k)).and_then(toml::Value::as_str);
        let synced = entry.and_then(|e| e.get("sync_github_name")).and_then(toml::Value::as_bool) == Some(true);
        let display =
            field("display_name").filter(|s| !s.trim().is_empty()).or_else(|| if synced { c.get("github_name").and_then(Value::as_str) } else { None });
        let _ = writeln!(
            o,
            "    Contributor {{ login: {login:?}, display_name: {}, real_name: {}, prs: {}, commits: {}, lines_added: {}, lines_deleted: {}, binary_added: {}, binary_deleted: {}, first_commit: {}, last_commit: {} }},",
            name(display),
            name(field("real_name")),
            n(&c, "prs"),
            n(&c, "commits"),
            n(&c, "lines_added"),
            n(&c, "lines_deleted"),
            n(&c, "binary_added"),
            n(&c, "binary_deleted"),
            s(&c, "first_commit"),
            s(&c, "last_commit"),
        );
    }
    let _ = writeln!(o, "];");
    let _ = writeln!(o, "pub static MODELS: &[Model] = &[");
    for m in rows(json, "models") {
        let _ = writeln!(
            o,
            "    Model {{ company: {}, model: {}, version: {}, commits: {}, lines_added: {}, lines_deleted: {} }},",
            s(&m, "company"),
            s(&m, "model"),
            s(&m, "version"),
            n(&m, "commits"),
            n(&m, "lines_added"),
            n(&m, "lines_deleted"),
        );
    }
    let _ = writeln!(o, "];");
    o
}
