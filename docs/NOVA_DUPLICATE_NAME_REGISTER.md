# Nova archive duplicate-name preservation register

Source: `Nova效果库-完整提取.zip` → `effects_catalog.csv`.

- XML/effect records: **1997**
- Unique source IDs: **1997**
- Duplicate handling key: immutable `id` only. No `name`, `name_en`, alias, category, stage, or shader-similarity deduplication.

## Original display-name field (`name`)

71 repeated-name groups; 112 additional rows beyond one row per name.

| Repeated name | Source ID | XML file | Stage | Category | Impl |
|---|---|---|---|---|---|
| @am:string/effect_blink_name | com.alightcreative.effects.blink | toji-blink.xml | image | opacity | js |
| @am:string/effect_blink_name | com.alightcreative.effects.blink2 | toji-blink2.xml | image | opacity | js |
| @am:string/effect_blockdissolve_name | com.alightcreative.effects.checkerdissolve | toji-checkerdissolve.xml | image | opacity | glsl |
| @am:string/effect_blockdissolve_name | com.alightcreative.effects.checkerdissolve2 | toji-checkerdissolve2.xml | image | opacity | glsl |
| @am:string/effect_blocknoise_name | com.alightcreative.effects.blocknoise | toji-blocknoise.xml | image | procedural | glsl |
| @am:string/effect_blocknoise_name | com.alightcreative.effects.blocknoise2 | toji-blocknoise2.xml | image | procedural | glsl |
| @am:string/effect_brightnessContrast_name | com.alightcreative.effects.brightcont2 | toji-brightness-contrast-2.xml | image | color | glsl |
| @am:string/effect_brightnessContrast_name | com.alightcreative.effects.brightcont | toji-brightness-contrast.xml | image | color | glsl |
| @am:string/effect_bumpmap_name | com.alightcreative.effects.bumpmap | toji-bumpmap.xml | image | color | glsl |
| @am:string/effect_bumpmap_name | com.alightcreative.effects.bumpmap2 | toji-bumpmap2.xml | image | color | glsl |
| @am:string/effect_checker_name | com.alightcreative.effects.checker | toji-checker.xml | image | procedural | glsl |
| @am:string/effect_checker_name | com.alightcreative.effects.checker2 | toji-checker2.xml | image | procedural | glsl |
| @am:string/effect_circularripple_name | com.alightcreative.effects.circularripple | toji-circularripple.xml | image | distort | glsl |
| @am:string/effect_circularripple_name | com.alightcreative.effects.circularripple2 | toji-circularripple2.xml | image | distort | glsl |
| @am:string/effect_clouds_name | com.alightcreative.effects.clouds2 | toji-clouds2.xml | image | procedural | glsl |
| @am:string/effect_clouds_name | com.alightcreative.effects.clouds3 | toji-clouds3.xml | image | procedural | glsl |
| @am:string/effect_colorize_name | com.alightcreative.effects.colorize | toji-colorize.xml | image | color | glsl |
| @am:string/effect_colorize_name | com.alightcreative.effects.colortint | toji-colortint.xml | image | color | glsl |
| @am:string/effect_colortune_name | com.alightcreative.effects.colortune | toji-colortune.xml | image | color | glsl |
| @am:string/effect_colortune_name | com.alightcreative.effects.colortune2 | toji-colortune2.xml | image | color | glsl |
| @am:string/effect_cube_name | com.alightcreative.effects.cube | toji-cube.xml | image | 3d | glsl |
| @am:string/effect_cube_name | com.alightcreative.effects.cube2 | toji-cube2.xml | image | 3d | glsl |
| @am:string/effect_displacemap_name | com.alightcreative.effects.displacemap | toji-displacemap.xml | image | distort | glsl |
| @am:string/effect_displacemap_name | com.alightcreative.effects.displacemap2 | toji-displacemap2.xml | image | distort | glsl |
| @am:string/effect_displacemap_name | com.alightcreative.effects.displacemap3 | toji-displacemap3.xml | image | distort | glsl |
| @am:string/effect_dots_name | com.alightcreative.effects.dots | toji-dots.xml | image | procedural | glsl |
| @am:string/effect_dots_name | com.alightcreative.effects.dots2 | toji-dots2.xml | image | procedural | glsl |
| @am:string/effect_findedges_name | com.alightcreative.effects.findedges-edgeglow | toji-findedges-edgeglow.xml | image | drawing | glsl |
| @am:string/effect_findedges_name | com.alightcreative.effects.findedges | toji-findedges.xml | image | drawing | glsl |
| @am:string/effect_flicker_name | com.alightcreative.effects.flicker | toji-flicker.xml | image | opacity | js |
| @am:string/effect_flicker_name | com.alightcreative.effects.flicker2 | toji-flicker2.xml | image | opacity | js |
| @am:string/effect_flip2_name | com.alightcreative.effects.flip2 | toji-flip2.xml | image | 3d | glsl |
| @am:string/effect_flip2_name | com.alightcreative.effects.flip3 | toji-flip3.xml | image | 3d | glsl |
| @am:string/effect_fractwarp_name | com.alightcreative.effects.fractalwarp3 | toji-fractalwarp3.xml | image | distort | glsl |
| @am:string/effect_fractwarp_name | com.alightcreative.effects.fractalwarp4 | toji-fractalwarp4.xml | image | distort | glsl |
| @am:string/effect_gradientoverlay_name | com.alightcreative.gradientoverlay | toji-gradientoverlay.xml | image | color | glsl |
| @am:string/effect_gradientoverlay_name | com.alightcreative.gradientoverlay2 | toji-gradientoverlay2.xml | image | color | glsl |
| @am:string/effect_grid_name | com.alightcreative.effects.grid | toji-grid.xml | image | procedural | glsl |
| @am:string/effect_grid_name | com.alightcreative.effects.grid2 | toji-grid2.xml | image | procedural | glsl |
| @am:string/effect_heart_name | com.alightcreative.effects.heart | toji-s3d-heart.xml | image | 3d | glsl |
| @am:string/effect_heart_name | com.alightcreative.effects.heart2 | toji-s3d-heart2.xml | image | 3d | glsl |
| @am:string/effect_longshadow_name | com.alightcreative.effects.longshadow | toji-longshadow.xml | image | color | glsl |
| @am:string/effect_longshadow_name | com.alightcreative.effects.longshadow2 | toji-longshadow2.xml | image | color | glsl |
| @am:string/effect_lumakey_name | com.alightcreative.effects.lumakey | toji-lumakey.xml | image | matte | glsl |
| @am:string/effect_lumakey_name | com.alightcreative.effects.lumakey2 | toji-lumakey2.xml | image | matte | glsl |
| @am:string/effect_lumakey_name | com.alightcreative.effects.lumakey3 | toji-lumakey3.xml | image | matte | glsl |
| @am:string/effect_mattechoke_name | com.alightcreative.mattechoke | toji-mattechoke.xml | image | matte | glsl |
| @am:string/effect_mattechoke_name | com.alightcreative.effects.mattechoke | toji-mattechoke2.xml | image | matte | glsl |
| @am:string/effect_mblur_name | com.alightcreative.effects.motionblur | toji-motionblur.xml | image | blur | js |
| @am:string/effect_mblur_name | com.alightcreative.effects.motionblur2 | toji-motionblur2.xml | image | blur | js |
| @am:string/effect_mblur_name | com.alightcreative.effects.motionblur3 | toji-motionblur3.xml | image | blur | js |
| @am:string/effect_mblur_name | com.alightcreative.effects.motionblur4 | toji-motionblur4.xml | image | blur | js |
| @am:string/effect_movealongpath_name | com.alightcreative.effect.movealongpath | toji-move-along-path.xml | image | transform | js |
| @am:string/effect_movealongpath_name | com.alightcreative.effect.movealongpath2 | toji-move-along-path2.xml | image | transform | js |
| @am:string/effect_movealongpath_name | com.alightcreative.effect.movealongpath3 | toji-move-along-path3.xml | image | transform | js |
| @am:string/effect_noise_name | com.alightcreative.effects.noise2 | toji-noise2.xml | image | procedural | glsl |
| @am:string/effect_noise_name | com.alightcreative.effects.noise3 | toji-noise3.xml | image | procedural | glsl |
| @am:string/effect_oscillate_name | com.alightcreative.effects.oscillate | toji-oscillate.xml | image | transform | js |
| @am:string/effect_oscillate_name | com.alightcreative.effects.oscillate2 | toji-oscillate2.xml | image | transform | js |
| @am:string/effect_oscillate_name | com.alightcreative.effects.oscillate3 | toji-oscillate3.xml | image | transform | js |
| @am:string/effect_pinchbulge_name | com.alightcreative.effects.pinchbulge | toji-pinchbulge.xml | image | distort | glsl |
| @am:string/effect_pinchbulge_name | com.alightcreative.effects.pinchbulge2 | toji-pinchbulge2.xml | image | distort | glsl |
| @am:string/effect_pixelate_name | com.alightcreative.effects.pixelate | toji-pixelate.xml | image | distort | glsl |
| @am:string/effect_pixelate_name | com.alightcreative.effects.pixelate2 | toji-pixelate2.xml | image | distort | glsl |
| @am:string/effect_pulsate_name | com.alightcreative.effects.pulsate | toji-pulsate.xml | image | transform | js |
| @am:string/effect_pulsate_name | com.alightcreative.effects.pulsate2 | toji-pulsate2.xml | image | transform | js |
| @am:string/effect_pulseopacity_name | com.alightcreative.effects.pulseopacity | toji-pulse-opacity.xml | image | opacity | js |
| @am:string/effect_pulseopacity_name | com.alightcreative.effects.pulseopacity2 | toji-pulse_opacity2.xml | image | opacity | js |
| @am:string/effect_radialshadow_name | com.alightcreative.effects.radialshadow | toji-radialshadow.xml | image | color | glsl |
| @am:string/effect_radialshadow_name | com.alightcreative.effects.radialshadow2 | toji-radialshadow2.xml | image | color | glsl |
| @am:string/effect_ridges_name | com.alightcreative.effects.ridges | toji-ridges.xml | image | procedural | glsl |
| @am:string/effect_ridges_name | com.alightcreative.effects.ridges2 | toji-ridges2.xml | image | procedural | glsl |
| @am:string/effect_shake_name | com.alightcreative.effects.shake | toji-shake.xml | image | transform | js |
| @am:string/effect_shake_name | com.alightcreative.effects.shake2 | toji-shake2.xml | image | transform | js |
| @am:string/effect_simplestars_name | com.alightcreative.effects.simplestars | toji-simplestars.xml | image | procedural | glsl |
| @am:string/effect_simplestars_name | com.alightcreative.effects.simplestars2 | toji-simplestars2.xml | image | procedural | glsl |
| @am:string/effect_simplexdisplace_name | com.alightcreative.effects.perlindisplace | toji-perlindisplace.xml | image | transform | js |
| @am:string/effect_simplexdisplace_name | com.alightcreative.effects.randomdisplace | toji-randomdisplace.xml | image | transform | js |
| @am:string/effect_spherize_name | com.alightcreative.effects.spherize | toji-spherize.xml | image | 3d | glsl |
| @am:string/effect_spherize_name | com.alightcreative.effects.spherize2 | toji-spherize2.xml | image | 3d | glsl |
| @am:string/effect_spotcolor_name | com.alightcreative.spotcolor | toji-spotcolor.xml | image | color | js |
| @am:string/effect_spotcolor_name | com.alightcreative.spotcolor2 | toji-spotcolor2.xml | image | color | js |
| @am:string/effect_starfield_name | com.alightcreative.effects.starfield2 | toji-starfield2.xml | image | procedural | glsl |
| @am:string/effect_starfield_name | com.alightcreative.effects.starfield3 | toji-starfield3.xml | image | procedural | glsl |
| @am:string/effect_stretch_name | com.alightcreative.effects.stretch | toji-stretch.xml | image | transform | glsl |
| @am:string/effect_stretch_name | com.alightcreative.effects.stretch2 | toji-stretch2.xml | image | transform | glsl |
| @am:string/effect_swing_name | com.alightcreative.effects.swing | toji-swing.xml | image | transform | js |
| @am:string/effect_swing_name | com.alightcreative.effects.swing2 | toji-swing2.xml | image | transform | js |
| @am:string/effect_swirl_name | com.alightcreative.effects.swirl2 | toji-swirl2.xml | image | distort | glsl |
| @am:string/effect_swirl_name | com.alightcreative.effects.swirl3 | toji-swirl3.xml | image | distort | glsl |
| @am:string/effect_swirl_name | com.alightcreative.effects.swirl4 | toji-swirl4.xml | image | distort | glsl |
| @am:string/effect_tilerotate_name | com.alightcreative.effects.tilerotate | toji-tilerotate.xml | image | distort | glsl |
| @am:string/effect_tilerotate_name | com.alightcreative.effects.tilerotate2 | toji-tilerotate2.xml | image | distort | glsl |
| @am:string/effect_tileshift_name | com.alightcreative.effects.tileshift | toji-tileshift.xml | image | distort | glsl |
| @am:string/effect_tileshift_name | com.alightcreative.effects.tileshift2 | toji-tileshift2.xml | image | distort | glsl |
| @am:string/effect_triprism_name | com.alightcreative.effects.triprism | toji-s3d-triprism.xml | image | 3d | glsl |
| @am:string/effect_triprism_name | com.alightcreative.effects.triprism2 | toji-s3d-triprism2.xml | image | 3d | glsl |
| @am:string/effect_turbulence_name | com.alightcreative.effects.turbulence | toji-turbulence.xml | image | procedural | glsl |
| @am:string/effect_turbulence_name | com.alightcreative.effects.turbulence2 | toji-turbulence2.xml | image | procedural | glsl |
| @am:string/effect_turbulentdisplace_name | com.alightcreative.effects.turbulentdisplace | toji-turbulentdisplace.xml | image | distort | glsl |
| @am:string/effect_turbulentdisplace_name | com.alightcreative.effects.turbulentdisplace2 | toji-turbulentdisplace2.xml | image | distort | glsl |
| @am:string/effect_turbulentdisplace_name | com.alightcreative.effects.turbulentdisplace3 | toji-turbulentdisplace3.xml | image | distort | glsl |
| @am:string/effect_voronoi_name | com.alightcreative.effects.voronoi | toji-voronoi.xml | image | procedural | glsl |
| @am:string/effect_voronoi_name | com.alightcreative.effects.voronoi2 | toji-voronoi2.xml | image | procedural | js |
| @am:string/effect_vrcombined_name | com.alightcreative.effects.vrcombinednew | toji-skexnxxvrcombinednew.xml | image | other | glsl |
| @am:string/effect_vrcombined_name | com.alightcreative.effects.vrcombined | toji-vr-combined.xml | image | distort | glsl |
| @am:string/effect_wipe_name | com.alightcreative.effects.wipe | toji-wipe.xml | image | matte | glsl |
| @am:string/effect_wipe_name | com.alightcreative.effects.wipe2 | toji-wipe2.xml | image | matte | glsl |
| @am:string/effect_zoomblur_name | com.alightcreative.effects.zoomblur2 | toji-zoomblur2.xml | image | blur | glsl |
| @am:string/effect_zoomblur_name | com.alightcreative.effects.zoomblur3 | toji-zoomblur3.xml | image | blur | glsl |
| @string/name | com.alightcreative.effects.boxblur | toji-boxblur.xml | image | blur | glsl |
| @string/name | com.alightcreative.effects.clouds | toji-clouds.xml | image | procedural | glsl |
| @string/name | com.alightcreative.effects.diff | toji-difference.xml | image | color | glsl |
| @string/name | com.alightcreative.effects.facemotion | toji-facemotion.xml | image | transform | js |
| @string/name | com.alightcreative.effects.fractalwarp | toji-fractalwarp.xml | image | distort | glsl |
| @string/name | com.alightcreative.effects.fractalwarp2 | toji-fractalwarp2.xml | image | distort | glsl |
| @string/name | com.alightcreative.effect.glass | toji-glass.xml | image | distort | glsl |
| @string/name | com.alightcreative.internal.border-center | toji-internal-border-center.xml | image |  | glsl |
| @string/name | com.alightcreative.internal.border-inside | toji-internal-border-inside.xml | image |  | glsl |
| @string/name | com.alightcreative.internal.border-outside | toji-internal-border-outside.xml | image |  | glsl |
| @string/name | com.alightcreative.internal.border-three | toji-internal-border-three.xml | image |  | glsl |
| @string/name | com.alightcreative.internal.border-two | toji-internal-border-two.xml | image |  | glsl |
| @string/name | com.alightcreative.internal.border | toji-internal-border.xml | image |  | glsl |
| @string/name | com.alightcreative.internal.shadow | toji-internal-shadow.xml | image |  | glsl |
| @string/name | com.alightcreative.effects.irridescence | toji-irridescence.xml | image | procedural | glsl |
| @string/name | com.alightcreative.effects.layernormtest | toji-layernormtest.xml | image | color | glsl |
| @string/name | com.alightcreative.effects.lensblur | toji-lensblur.xml | image | blur | glsl |
| @string/name | com.alightcreative.effects.noise | toji-noise.xml | image | procedural | glsl |
| @string/name | com.alightcreative.effects.outlinebad | toji-outline-bad.xml | image |  | glsl |
| @string/name | com.alightcreative.effects.outlinebasic | toji-outline-basic.xml | image |  | glsl |
| @string/name | com.alightcreative.effects.outline | toji-outline.xml | image |  | glsl |
| @string/name | com.alightcreative.effects.shadow | toji-shadow.xml | image |  | glsl |
| @string/name | com.alightcreative.effects.spinblur | toji-spinblur.xml | image | blur | glsl |
| @string/name | com.alightcreative.effects.starfield | toji-starfield.xml | image | procedural | glsl |
| @string/name | com.alightcreative.effects.swirl | toji-swirl.xml | image | distort | glsl |
| @string/name | com.alightcreative.effects.test | toji-test.xml | image |  | glsl |
| @string/name | com.alightcreative.effects.test2 | toji-test2.xml | image |  | glsl |
| @string/name | com.alightcreative.effects.test3 | toji-test3.xml | image |  | glsl |
| @string/name | com.alightcreative.effects.testblur | toji-testblur.xml | image |  | glsl |
| @string/name | com.alightcreative.effects.wavewarp | toji-wavewarp.xml | image | distort | glsl |
| @string/name | com.alightcreative.effects.zoomblur | toji-zoomblur.xml | image | blur | glsl |
| Aurora | nova.effect.aurora | aurora.xml | image | generate | glsl |
| Aurora | gm.custom.aurora | gm-aurora.xml | image | custom | glsl |
| Aurora | com.alightcreative.effects.aurora | toji-skexnxxaurora.xml | image | procedural | glsl |
| Blend/Color | com.alightcreative.blend.color | toji-blend-color.xml | image |  | glsl |
| Blend/Color | com.alightcreative.blend.luminance | toji-blend-luminance.xml | image |  | glsl |
| Blend/Hard Light | com.alightcreative.blend.exclusion | toji-blend-exclusion.xml | image |  | glsl |
| Blend/Hard Light | com.alightcreative.blend.hardlight | toji-blend-hard-light.xml | image |  | glsl |
| Blend/Hard Light | com.alightcreative.blend.linearlight | toji-blend-linear-light.xml | image |  | glsl |
| Blend/Hard Light | com.alightcreative.blend.pinlight | toji-blend-pin-light.xml | image |  | glsl |
| Blend/Hard Light | com.alightcreative.blend.vividlight | toji-blend-vivid-light.xml | image |  | glsl |
| Blend/Hue | com.alightcreative.blend.hue | toji-blend-hue.xml | image |  | glsl |
| Blend/Hue | com.alightcreative.blend.saturation | toji-blend-saturation.xml | image |  | glsl |
| Blend/Subtract | com.alightcreative.blend.divide | toji-blend-divide.xml | image |  | glsl |
| Blend/Subtract | com.alightcreative.blend.subtract | toji-blend-subtract.xml | image |  | glsl |
| Brilho Onírico (Ultra Motion) | nova.effect.ultramotion.dreambloom | um-dream-bloom.xml | image | stylize | glsl |
| Brilho Onírico (Ultra Motion) | nova.effect.ultramotion.dreamy_glow | um-dreamy-glow.xml | image | stylize | glsl |
| CC Lens | nova.effect.cclens | cc-lens.xml | image | distort | glsl |
| CC Lens | com.example.learning.cclens | toji-cclens.xml | image | distort | glsl |
| New Lensflare | com.alightcreative.effects.new_lensflare_shadertoy | toji-new-lensflare-shadertoy.xml | image | procedural | glsl |
| New Lensflare | com.alightcreative.effects.newlensflare | toji-skexnxxnewlensflare.xml | image | procedural | glsl |
| Particular | nova.effect.tc-particular | tc-particular.xml | image | generate | glsl |
| Particular | nova.effect.trapcodeparticular | trapcode-particular.xml | particular | generate | glsl |
| Ripple | nova.effect.ae.ripple | ae-ripple.xml | image | distort | glsl |
| Ripple | gm.custom.ripple | gm-ripple.xml | image | custom | glsl |
| S_Glow | nova.effect.sglow | sapphire-glow.xml | image | stylize | glsl |
| S_Glow | com.alightcreative.effects.s_glow | toji-s_glow.xml | image | lighting | glsl |
| S_GlowAura | nova.effect.sglowaura | sapphire-glow-aura.xml | image | stylize | glsl |
| S_GlowAura | com.alightcreative.effects.s_glow_aura | toji-s_glow_aura.xml | image | lighting | glsl |
| Separação RGB | nova.effect.um-rgb-split | nv-um-rgb-split.xml | image | distort | glsl |
| Separação RGB | nova.effect.rgbsplit | rgb-split.xml | image | distort | glsl |
| Sharpen | nova.effect.ae.sharpen | ae-sharpen.xml | image | blur | glsl |
| Sharpen | nova.effect.am-sharpen | am-sharpen.xml | screen | blur | glsl |
| Signal | nova.effect.sig-signal | sig-signal.xml | transform | distort | glsl |
| Signal | nova.effect.signal | signal.xml | image | stylize | glsl |
| Threshold | nova.effect.ae.threshold | ae-threshold.xml | image | color | glsl |
| Threshold | nova.effect.threshold | threshold.xml | image | color | glsl |
| Unmult | com.alightcreative.effects.unmult | toji-unmult.xml | image | matte | glsl |
| Unmult | nova.effect.unmult | unmult.xml | image | matte | glsl |
| Unsharp Mask | nova.effect.ae.unsharpmask | ae-unsharp-mask.xml | image | blur | glsl |
| Unsharp Mask | gm.custom.unsharp | gm-unsharp.xml | image | custom | glsl |
| VHS Tape | gm.custom.vhs | gm-vhs.xml | image | custom | glsl |
| VHS Tape | com.alightcreative.effects.vhstape | toji-skexnxxvhstape.xml | image | procedural | glsl |

## English display-name field (`name_en`)

23 repeated-name groups; 24 additional rows beyond one row per name.

| Repeated name | Source ID | XML file | Stage | Category | Impl |
|---|---|---|---|---|---|
| Block Dissolve | nova.effect.ae.blockdissolve | ae-block-dissolve.xml | image | transition | glsl |
| Block Dissolve | nova.effect.am-block-dissolve | am-block-dissolve.xml | screen | matte | glsl |
| Change Color | nova.effect.ae.changecolor | ae-change-color.xml | image | color | glsl |
| Change Color | nova.effect.replacecolor | replace-color.xml | image | color | glsl |
| Checkerboard | nova.effect.ae.checkerboard | ae-checkerboard.xml | image | generate | glsl |
| Checkerboard | nova.effect.checkerboard | checkerboard.xml | image | procedural | glsl |
| Corner Pin | nova.effect.ae.cornerpin | ae-corner-pin.xml | image | distort | glsl |
| Corner Pin | nova.effect.cornerpin | corner-pin.xml | image | distort | glsl |
| Extract | nova.effect.ae.extract | ae-extract.xml | image | key | glsl |
| Extract | nova.effect.extract | extract.xml | image | matte | glsl |
| Flicker | nova.effect.am-flicker | am-flicker.xml | transform | opacity | glsl |
| Flicker | nova.effect.sig-flicker | sig-flicker.xml | transform | distort | glsl |
| Fractal Noise | nova.effect.aefractalnoise | ae-fractal-noise.xml | image | procedural | glsl |
| Fractal Noise | nova.effect.fractalnoise | fractal-noise.xml | image | procedural | glsl |
| Grid | nova.effect.ae.grid | ae-grid.xml | image | generate | glsl |
| Grid | nova.effect.grid | grid.xml | image | procedural | glsl |
| Luma Key | nova.effect.ae.lumakey | ae-luma-key.xml | image | key | glsl |
| Luma Key | nova.effect.lumakey | luma-key.xml | image | matte | glsl |
| Matte Choker | nova.effect.ae.mattechoker | ae-matte-choker.xml | image | key | glsl |
| Matte Choker | nova.effect.choker | choker.xml | image | matte | glsl |
| Mosaic | nova.effect.ae.mosaic | ae-mosaic.xml | image | stylize | glsl |
| Mosaic | nova.effect.mosaic | mosaic.xml | image | stylize | glsl |
| Motion Tile | nova.effect.ae.motiontile | ae-motion-tile.xml | image | stylize | glsl |
| Motion Tile | nova.effect.motiontile | motion-tile.xml | tile | repeat | glsl |
| Particular | nova.effect.tc-particular | tc-particular.xml | image | generate | glsl |
| Particular | nova.effect.trapcodeparticular | trapcode-particular.xml | particular | generate | glsl |
| Polar Coordinates | nova.effect.ae.polarcoord | ae-polar-coordinates.xml | image | distort | glsl |
| Polar Coordinates | nova.effect.polarcoordinates | polar-coordinates.xml | image | distort | glsl |
| Radial Wipe | nova.effect.ae.radialwipe | ae-radial-wipe.xml | image | transition | glsl |
| Radial Wipe | nova.effect.radialwipe | radial-wipe.xml | image | matte | glsl |
| RGB Split | nova.effect.um-rgb-split | nv-um-rgb-split.xml | image | distort | glsl |
| RGB Split | nova.effect.rgbsplit | rgb-split.xml | image | distort | glsl |
| Ripple | nova.effect.ae.ripple | ae-ripple.xml | image | distort | glsl |
| Ripple | nova.effect.ripple | ripple.xml | image | distort | glsl |
| Roughen Edges | nova.effect.ae.roughenedges | ae-roughen-edges.xml | image | stylize | glsl |
| Roughen Edges | nova.effect.roughenedges | roughen-edges.xml | image | stylize | glsl |
| Sharpen | nova.effect.ae.sharpen | ae-sharpen.xml | image | blur | glsl |
| Sharpen | nova.effect.am-sharpen | am-sharpen.xml | screen | blur | glsl |
| Sharpen | nova.effect.sharpen | sharpen.xml | image | stylize | glsl |
| Shatter | nova.effect.ae-shatter | ae-shatter.xml | aeshatter | stylize | glsl |
| Shatter | nova.effect.shatter | shatter.xml | shatter3d | stylize | glsl |
| Signal | nova.effect.sig-signal | sig-signal.xml | transform | distort | glsl |
| Signal | nova.effect.signal | signal.xml | image | stylize | glsl |
| Threshold | nova.effect.ae.threshold | ae-threshold.xml | image | color | glsl |
| Threshold | nova.effect.threshold | threshold.xml | image | color | glsl |
| Unsharp Mask | nova.effect.ae.unsharpmask | ae-unsharp-mask.xml | image | blur | glsl |
| Unsharp Mask | nova.effect.unsharpmask | unsharp-mask.xml | image | stylize | glsl |

## Import rule

Every source row is an independent effect catalog record keyed by its original ID, even when its visible name or visual behavior matches another row. Shared implementation code is allowed only as an internal reuse detail; it must not remove the individual ID, effect item, parameter mapping, cover, or import record.