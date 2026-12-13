# Nova archive — next 100-effect porting batch

This is a **candidate queue**, not a completion claim. All 100 entries below were selected from the user-supplied `Nova效果库-完整提取.zip` by these gates: non-deprecated; image stage; GLSL source present; single-pass/single-shader; 1–6 declared controls; no already-registered Ae native effect ID. The next step is to port and validate each shader and its control mapping before enabling it in either editor. A manifest entry alone is not a runnable effect.

Selection totals: 25 CapCut, 18 Stylize, 15 Distort, 10 Blur, 10 Color, 7 Generate, 5 Transition, 4 Matte, 3 Key, 2 Light, 1 Noise.

| # | Archive effect ID | Display name | Category | Controls | XML source |
|---:|---|---|---|---:|---|
| 1 | `nova.effect.capcut.fade.in` | Fade In (CapCut) | capcut | 1 | `capcut-fade-in.xml` |
| 2 | `nova.effect.capcut.butterfly` | Butterfly (CapCut) | capcut | 1 | `capcut-butterfly.xml` |
| 3 | `nova.effect.capcut.fade.out` | Fade Out (CapCut) | capcut | 1 | `capcut-fade-out.xml` |
| 4 | `nova.effect.capcut.strobe` | Strobe (CapCut) | capcut | 2 | `capcut-strobe.xml` |
| 5 | `nova.effect.capcut.rolling.shutter` | Rolling Shutter (CapCut) | capcut | 2 | `capcut-rolling-shutter.xml` |
| 6 | `nova.effect.capcut.shaking` | Shaking (CapCut) | capcut | 2 | `capcut-shaking.xml` |
| 7 | `nova.effect.capcut.heat.haze` | Heat Haze (CapCut) | capcut | 3 | `capcut-heat-haze.xml` |
| 8 | `nova.effect.capcut.wiggle` | Wiggle (CapCut) | capcut | 3 | `capcut-wiggle.xml` |
| 9 | `nova.effect.capcut.slit-scan` | Slit Scan (CapCut) | capcut | 3 | `capcut-slit-scan.xml` |
| 10 | `nova.effect.capcut.tunnel.vision` | Tunnel Vision (CapCut) | capcut | 3 | `capcut-tunnel-vision.xml` |
| 11 | `nova.effect.capcut.mosaic` | Mosaic (CapCut) | capcut | 1 | `capcut-mosaic.xml` |
| 12 | `nova.effect.capcut.shadow.play` | Shadow Play (CapCut) | capcut | 3 | `capcut-shadow-play.xml` |
| 13 | `nova.effect.capcut.diagonal.stripes` | Diagonal Stripes (CapCut) | capcut | 4 | `capcut-diagonal-stripes.xml` |
| 14 | `nova.effect.capcut.pulse.beat` | Pulse Beat (CapCut) | capcut | 3 | `capcut-pulse-beat.xml` |
| 15 | `nova.effect.capcut.tv.static` | TV Static (CapCut) | capcut | 1 | `capcut-tv-static.xml` |
| 16 | `nova.effect.capcut.tiktok.retro` | TikTok Retro (CapCut) | capcut | 2 | `capcut-tiktok-retro.xml` |
| 17 | `nova.effect.capcut.pinch` | Pinch (CapCut) | capcut | 3 | `capcut-pinch.xml` |
| 18 | `nova.effect.capcut.vsync.tear` | VSync Tear (CapCut) | capcut | 2 | `capcut-vsync-tear.xml` |
| 19 | `nova.effect.capcut.ripple` | Ripple (CapCut) | capcut | 4 | `capcut-ripple.xml` |
| 20 | `nova.effect.capcut.light-leak` | Light Leak (CapCut) | capcut | 5 | `capcut-light-leak.xml` |
| 21 | `nova.effect.capcut.film.grain` | Film Grain (CapCut) | capcut | 2 | `capcut-film-grain.xml` |
| 22 | `nova.effect.capcut.slow.pulse` | Slow Pulse (CapCut) | capcut | 2 | `capcut-slow-pulse.xml` |
| 23 | `nova.effect.capcut.natural` | Natural (CapCut) | capcut | 1 | `capcut-natural.xml` |
| 24 | `nova.effect.capcut.wind-blur` | Wind Blur (CapCut) | capcut | 2 | `capcut-wind-blur.xml` |
| 25 | `nova.effect.capcut.pulse.wave` | Pulse Wave (CapCut) | capcut | 4 | `capcut-pulse-wave.xml` |
| 26 | `nova.effect.blurr.flash` | Flash (Blurrr) | stylize | 3 | `blurr-flash.xml` |
| 27 | `nova.effect.ultramotion.low_poly_triangulate` | Low Poly Triangulate (Ultra Motion) | stylize | 1 | `um-low-poly-triangulate.xml` |
| 28 | `nova.effect.ultramotion.gradient_flow` | Gradient Flow (Ultra Motion) | stylize | 4 | `um-gradient-flow.xml` |
| 29 | `nova.effect.blurr.iris_light` | Iris Light (Blurrr) | stylize | 5 | `blurr-iris-light.xml` |
| 30 | `nova.effect.ultramotion.bioscanner` | Bioscanner (Ultra Motion) | stylize | 4 | `um-bioscanner.xml` |
| 31 | `nova.effect.ultramotion.glitch_slice` | Glitch Slice (Ultra Motion) | stylize | 3 | `um-glitch-slice.xml` |
| 32 | `nova.effect.ultramotion.lightning_flash` | Lightning Flash (Ultra Motion) | stylize | 3 | `um-lightning-flash.xml` |
| 33 | `nova.effect.ultramotion.scanwave` | Scan Wave (Ultra Motion) | stylize | 5 | `um-scan-wave.xml` |
| 34 | `nova.effect.ultramotion.led_grid` | LED Grid (Ultra Motion) | stylize | 3 | `um-led-grid.xml` |
| 35 | `nova.effect.ultramotion.raysgrad` | Rays Gradient (Ultra Motion) | stylize | 6 | `um-rays-grad.xml` |
| 36 | `nova.effect.ultramotion.ripplelight` | Ripple Light (Ultra Motion) | stylize | 6 | `um-ripple-light.xml` |
| 37 | `nova.effect.ultramotion.jpeg_compression` | JPEG Compression (Ultra Motion) | stylize | 3 | `um-jpeg-compression.xml` |
| 38 | `nova.effect.ultramotion.ntsc_signal` | NTSC Signal (Ultra Motion) | stylize | 3 | `um-ntsc-signal.xml` |
| 39 | `nova.effect.ultramotion.rgb_flicker` | Flicker Brightness RGB (Ultra Motion) | stylize | 4 | `um-rgb-flicker.xml` |
| 40 | `nova.effect.ultramotion.metal_texture` | Metal Texture (Ultra Motion) | stylize | 4 | `um-metal-texture.xml` |
| 41 | `nova.effect.ultramotion.denoise_sharpen` | Denoise + Sharpen (Ultra Motion) | stylize | 2 | `um-denoise-sharpen.xml` |
| 42 | `nova.effect.ultramotion.dead_pixel` | Dead Pixel (Ultra Motion) | stylize | 3 | `um-dead-pixel.xml` |
| 43 | `nova.effect.ultramotion.lens_flare_anamorphic` | Lens Flare Anamorphic (Ultra Motion) | stylize | 3 | `um-lens-flare-anamorphic.xml` |
| 44 | `nova.effect.ultramotion.parallax_3d` | Parallax 3D (Ultra Motion) | distort | 2 | `um-parallax-3d.xml` |
| 45 | `nova.effect.ultramotion.height_displace` | Height Displace (Ultra Motion) | distort | 2 | `um-height-displace.xml` |
| 46 | `nova.effect.ultramotion.liquid_wave` | Liquid Wave (Ultra Motion) | distort | 4 | `um-liquid-wave.xml` |
| 47 | `nova.effect.bccscanline` | BCC Scanline | distort | 5 | `bcc-scanline.xml` |
| 48 | `nova.effect.ultramotion.melting_screen` | Melting Screen (Ultra Motion) | distort | 3 | `um-melting-screen.xml` |
| 49 | `nova.effect.ae.bulge` | Bulge (AE) | distort | 5 | `ae-bulge.xml` |
| 50 | `nova.effect.universe.wobblewarp` | Wobble Warp (Universe) | distort | 3 | `uni-wobble-warp.xml` |
| 51 | `nova.effect.blurr.fragment` | Fragment (Blurrr) | distort | 3 | `blurr-fragment.xml` |
| 52 | `nova.effect.blurr.trippy_distortion` | Trippy Distortion (Blurrr) | distort | 4 | `blurr-trippy-distortion.xml` |
| 53 | `nova.effect.ultramotion.eye_split` | Eye Split (Ultra Motion) | distort | 3 | `um-eye-split.xml` |
| 54 | `nova.effect.blurr.fragmented_flow` | Fragmented Flow (Blurrr) | distort | 3 | `blurr-fragmented-flow.xml` |
| 55 | `nova.effect.um-rgb-split` | RGB Split | distort | 3 | `nv-um-rgb-split.xml` |
| 56 | `nova.effect.universe.rgbseparation` | RGB Separation | distort | 3 | `universe-rgb-separation.xml` |
| 57 | `nova.effect.twirl` | Twirl | distort | 3 | `twirl.xml` |
| 58 | `nova.effect.blurr.shred` | Shred (Blurrr) | distort | 3 | `blurr-shred.xml` |
| 59 | `nova.effect.um-radial-zoom-blur` | Radial Zoom Blur | blur | 3 | `nv-um-radial-zoom-blur.xml` |
| 60 | `nova.effect.blurrr.ghost` | Ghost Double (Blurrr) | blur | 3 | `nv-blurrr-ghost.xml` |
| 61 | `nova.effect.blurrr.rgbshift` | RGB Shift (Blurrr) | blur | 2 | `nv-blurrr-rgb-shift.xml` |
| 62 | `nova.effect.blurrr.scanlines` | Scanlines (Blurrr) | blur | 3 | `nv-blurrr-scanlines.xml` |
| 63 | `nova.effect.blurrr.stretch` | Edge Stretch (Blurrr) | blur | 3 | `nv-blurrr-stretch.xml` |
| 64 | `nova.effect.blurrr.chromab` | Chromatic Aberration (Blurrr) | blur | 3 | `nv-blurrr-chromatic-ab.xml` |
| 65 | `nova.effect.ultramotion.bokeh_lens_blur` | Bokeh Lens Blur (Ultra Motion) | blur | 2 | `um-bokeh-lens-blur.xml` |
| 66 | `nova.effect.universe.streakblur` | Streak Blur | blur | 3 | `universe-streak-blur.xml` |
| 67 | `nova.effect.blurrr.splitmirror` | Split Mirror (Blurrr) | blur | 4 | `nv-blurrr-split-mirror.xml` |
| 68 | `nova.effect.ae.fastboxblur` | Fast Box Blur | blur | 2 | `ae-fast-box-blur.xml` |
| 69 | `nova.effect.aeapplycolorlut` | Apply Color LUT | color | 1 | `ae-apply-color-lut.xml` |
| 70 | `nova.effect.blurr.color_key` | Color Key (Blurrr) | color | 4 | `blurr-color-key.xml` |
| 71 | `nova.effect.ultramotion.luminance_fog` | Luminance Fog (Ultra Motion) | color | 4 | `um-luminance-fog.xml` |
| 72 | `nova.effect.duotone` | Duotone | color | 4 | `duotone.xml` |
| 73 | `nova.effect.blurr.color_ramp` | Color Ramp (Blurrr) | color | 5 | `blurr-color-ramp.xml` |
| 74 | `nova.effect.ultramotion.cross_process` | Cross Process (Ultra Motion) | color | 2 | `um-cross-process.xml` |
| 75 | `nova.effect.ultramotion.orange_teal` | Orange and Teal (Ultra Motion) | color | 2 | `um-orange-teal.xml` |
| 76 | `nova.effect.ultramotion.new_colorize` | New Colorize (Ultra Motion) | color | 4 | `um-new-colorize.xml` |
| 77 | `nova.effect.ultramotion.tonecurve` | Tone Curve (Ultra Motion) | color | 4 | `um-tone-curve.xml` |
| 78 | `nova.effect.ultramotion.chromaticabradial` | Radial Chromatic Aberration (Ultra Motion) | color | 3 | `um-chromatic-ab-radial.xml` |
| 79 | `nova.effect.ultramotion.floating_rings` | Floating Rings (Ultra Motion) | generate | 5 | `um-floating-rings.xml` |
| 80 | `nova.effect.ultramotion.fingerprint` | Fingerprint (Ultra Motion) | generate | 5 | `um-fingerprint.xml` |
| 81 | `nova.effect.ultramotion.neon_grid` | Neon Grid (Ultra Motion) | generate | 4 | `um-neon-grid.xml` |
| 82 | `nova.effect.ultramotion.dots_field` | Dots Field (Ultra Motion) | generate | 5 | `um-dots-field.xml` |
| 83 | `nova.effect.ultramotion.chain_link` | Chain Link (Ultra Motion) | generate | 4 | `um-chain-link.xml` |
| 84 | `nova.effect.ultramotion.galaxy` | Galaxy (Ultra Motion) | generate | 5 | `um-galaxy.xml` |
| 85 | `nova.effect.ultramotion.cosine_flow_plasma` | Cosine Flow Plasma (Ultra Motion) | generate | 3 | `um-cosine-flow-plasma.xml` |
| 86 | `nova.effect.ultramotion.pixelate_wipe` | Pixelate Wipe (Ultra Motion) | transition | 3 | `um-pixelate-wipe.xml` |
| 87 | `nova.effect.blurr.venetian_blinds` | Venetian Blinds (Blurrr) | transition | 4 | `blurr-venetian-blinds.xml` |
| 88 | `nova.effect.cc.radialscalewipe` | CC Radial Scale Wipe | transition | 4 | `cc-radial-scale-wipe.xml` |
| 89 | `nova.effect.ultramotion.liquid_wipe` | Liquid Wipe (Ultra Motion) | transition | 4 | `um-liquid-wipe.xml` |
| 90 | `nova.effect.cc.scalewipe` | CC Scale Wipe | transition | 4 | `cc-scale-wipe.xml` |
| 91 | `nova.effect.edgefade` | Edge Fade | matte | 5 | `edge-fade.xml` |
| 92 | `nova.effect.linearwipe` | Linear Wipe | matte | 4 | `linear-wipe.xml` |
| 93 | `nova.effect.radialwipe` | Radial Wipe | matte | 5 | `radial-wipe.xml` |
| 94 | `nova.effect.extract` | Extract | matte | 6 | `extract.xml` |
| 95 | `nova.effect.ae.innerouterkey` | Inner/Outer Key | key | 4 | `ae-inner-outer-key.xml` |
| 96 | `nova.effect.ae.extract` | Extract | key | 6 | `ae-extract.xml` |
| 97 | `nova.effect.ae.linearcolorkey` | Linear Color Key | key | 4 | `ae-linear-color-key.xml` |
| 98 | `nova.effect.universe.textecto` | Text Ecto (Universe) | light | 5 | `universe-text-ecto.xml` |
| 99 | `nova.effect.bccrayspuffy` | BCC Rays Puffy | light | 6 | `bcc-rays-puffy.xml` |
| 100 | `nova.effect.ae.median` | Median | noise | 1 | `ae-median.xml` |

**Porting policy**
- Keep each effect's source XML ID stable; do not merge effects merely because their names are similar.
- Preserve all declared parameter IDs, types, defaults, ranges, selectors and keyframe behavior.
- Compile the fragment shader and validate output before enabling the effect.
- Add an actual Ae renderer, AM-native SkSL renderer, localized controls, a distinct dog-reference transformed cover, and regression fixtures.
- Any unsupported host stage, multi-pass dependency, extra texture input, temporal history or unsafe script remains disabled until its runtime exists.
- Do not use archive-provided thumbnail images as final effect covers.
