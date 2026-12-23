//! Simulation effects, part 2: layer-shattering and surface simulations — CC Ball Action,
//! CC Pixel Polly, CC Scatterize, Card Dance, Shatter (planar pieces in perspective), Caustics,
//! Wave World (stepped 2D wave equation) and Foam (stepped bubble sim).
//!
//! Written from the public descriptions of the effects' behaviour. Pieces are textured convex
//! polygons placed in 3D and drawn through a per-piece inverse homography, far to near.

use effectcraft_keyframe::Value;
use effectcraft_project::ParamUi;
use effectcraft_raster::{Image, Px};
use rayon::prelude::*;
use std::collections::HashMap;

use crate::card3d::{Lighting, Proj};
use crate::generate::value_noise;
use crate::sim::{Acc, Post, Shape, Sprite, SpritePlan, h, hs, pct, pt, raster, spec, splat};
use crate::util::{Plane, SimCache, gauss_plane, layer_or_self, params_key, unpremul};
use crate::{Buf, EffectCtx, EffectEnv, EffectSpec, Params, col, num, p, popup, slider};

mod foam;
mod pieces;
mod pixels;
mod registry;
mod shatter;
mod surfaces;

pub(crate) use foam::foam_plan;
#[cfg(test)]
use foam::foam_pop_age;
pub use foam::{FoamDisc, FoamEnv, FoamPlan, foam_full_plan};
#[cfg(test)]
use pieces::Cam;
#[cfg(test)]
pub(crate) use pieces::draw_pieces;
pub use pieces::{Piece, PiecePlan, PieceTex, piece_plan};
pub(crate) use pieces::{rot_axis, sort_far_first};
pub use pixels::{PixelPlan, pixel_plan};
pub use registry::specs;
#[cfg(test)]
use shatter::SHATTER_PATTERNS;
pub use surfaces::{CausticsSetup, WavePlan, Waves, caustics_setup, wave_world_plan};


/// Bound the BCC fragment grid by source-frame aspect ratio on mobile.
pub(crate) fn bcc_shatter_repetition_limit(width: f64, height: f64, requested: f64) -> f64 {
    const MAX_BASE_CELLS: f64 = 1024.0;
    const MAX_REPETITIONS: f64 = 500.0;

    if !width.is_finite() || !height.is_finite() || !requested.is_finite()
        || width <= 0.0 || height <= 0.0
    {
        return 1.0;
    }
    let aspect = (width / height).clamp(0.1, 10.0);
    let limit = (MAX_BASE_CELLS * aspect).sqrt().clamp(1.0, MAX_REPETITIONS);
    requested.clamp(1.0, limit)
}

// NOVA_BCC_IMAGE_SHATTER_ADAPTER_V1
/// Independent BCC-style 3D image shatter adapter using EffectCraft's existing
/// perspective polygon-shatter renderer. It does not clone BCC's proprietary DLL.
pub(crate) fn bcc_image_shatter(ctx: &EffectCtx, buf: Buf) -> Buf {
    let Some(base)=crate::find("ec.sim.shatter") else { return buf };
    let mut values:HashMap<String,Value>=base.params.iter().map(|p|(p.id.to_string(),p.default.clone())).collect();
    macro_rules! sc{($id:expr,$v:expr)=>{values.insert($id.to_string(),Value::Scalar($v));};}
    macro_rules! en{($id:expr,$v:expr)=>{values.insert($id.to_string(),Value::Enum($v));};}
    macro_rules! pt{($id:expr,$v:expr)=>{values.insert($id.to_string(),Value::Vec2($v));};}
    macro_rules! co{($id:expr,$v:expr)=>{values.insert($id.to_string(),Value::Color($v.map(|channel|channel as f64)));};}
    values.insert("bcc3d/adapter".to_string(), Value::Bool(true));
    let width=ctx.layer_size[0].max(1.0);
    let density=ctx.params.f("density").clamp(0.0,300.0);
    let grid=ctx.params.f("grid").clamp(1.0,300.0);
    let count_mode=ctx.params.e("particleX");
    // Particle X scales the requested grid; a second aspect-aware limit below
    // caps the actual fragment workload for both landscape and portrait previews.
    let count_scale=[1.0,3.1623,10.0,31.6228,100.0][count_mode.min(4) as usize];
    let extra=1.0+ctx.params.f("shatterExtra").clamp(0.0,100.0)/200.0;
    let requested_reps=((width/grid).ceil()*(density/100.0).max(0.1)*count_scale*extra).clamp(1.0,500.0);
    let reps=bcc_shatter_repetition_limit(width,ctx.layer_size[1].max(1.0),requested_reps);
    let pattern=match ctx.params.e("shatter"){0=>10,1=>11,2=>12,3=>13,_=>14};
    // BCC point controls are normalized to the source layer bounds.
    let center_v=ctx.params.v2("centerOfVelocity");
    let center_g=ctx.params.v2("centerOfGravity");
    let origin=[center_v[0]*ctx.layer_size[0],center_v[1]*ctx.layer_size[1]];
    let gravity_origin=[center_g[0]*ctx.layer_size[0],center_g[1]*ctx.layer_size[1]];
    let radius=(ctx.params.f("radius")/width).clamp(0.0,4.0);
    let scatter=ctx.params.f("scatter").abs();
    let automate_mode=ctx.params.e("automate");
    let automate_gain=match automate_mode{1=>2.0,2=>1.0,3=>0.5,4=>-2.0,5=>-1.0,6=>-0.5,_=>1.0};
    let explosion_gain=match ctx.params.e("explosion"){0=>1.35,1=>0.75,2=>1.0,3=>0.55,4=>1.6,_=>1.0};
    let velocity_mode=ctx.params.e("velocity");
    let movement_sign=match velocity_mode{2=>-1.0,6=>0.0,_=>1.0};
    // In Manual mode the native Scatter control is the motion input; automated
    // modes use Speed and preserve the signed forward/reverse automation mode.
    let signed_speed=if automate_mode==0 {
        ctx.params.f("scatter")
    } else {
        ctx.params.f("speed")*automate_gain*explosion_gain
    };
    let automation_sign=if signed_speed<0.0{-1.0}else{1.0};
    let motion_speed=if velocity_mode==6{0.0}else{signed_speed.abs()};
    let spin=ctx.params.f("rotX").hypot(ctx.params.f("rotY")).hypot(ctx.params.f("rotZ"));
    let axis_mask=(if ctx.params.f("rotX").abs()>0.01{1}else{0})
        |(if ctx.params.f("rotY").abs()>0.01{2}else{0})
        |(if ctx.params.f("rotZ").abs()>0.01{4}else{0});
    let tumble_axis=match axis_mask{1=>2,2=>3,4=>4,3=>5,5=>6,6=>7,_=>0};
    let velocity_angle=ctx.params.f("velocityAngle")+match velocity_mode{4=>90.0,5=>-90.0,_=>0.0};
    let seed=ctx.params.f("seed").round() as i32;
    en!("view",0);en!("render",0);en!("shape/pattern",pattern);sc!("shape/repetitions",reps);
    sc!("shape/direction",velocity_angle);pt!("shape/origin",origin);
    sc!("shape/extrusionDepth",(ctx.params.f("size")/2000.0).clamp(0.0,1.0));
    pt!("force1/force1Position",origin);
    sc!("force1/force1Depth",(ctx.params.f("speedZ")*automation_sign/500.0).clamp(-1.0,1.0));
    sc!("force1/force1Radius",radius.max(0.01));
    let suppression=(ctx.params.f("suppression")/100.0).clamp(0.0,1.0);
    let suppression_gain=1.0-suppression;
    let additional_scatter=if automate_mode==0{0.0}else{scatter/1200.0};
    let force_strength=if velocity_mode==6{0.0}else{movement_sign*automation_sign*(motion_speed/900.0+additional_scatter).clamp(0.0,20.0)*suppression_gain};
    sc!("force1/force1Strength",force_strength);
    pt!("force2/force2Position",gravity_origin);sc!("force2/force2Depth",0.1);
    sc!("force2/force2Radius",(radius*0.6).clamp(0.0,4.0));
    sc!("force2/force2Strength",if velocity_mode==6{0.0}else{automation_sign*scatter/1500.0});
    sc!("physics/rotationSpeed",if velocity_mode==6{0.0}else{(spin/150.0).clamp(0.0,5.0)*suppression_gain});
    en!("physics/tumbleAxis",tumble_axis);
    let randomness=(ctx.params.f("variance")+ctx.params.f("rotateVariance").abs())/100.0;
    sc!("physics/randomness",randomness.clamp(0.0,1.0));
    sc!("physics/viscosity",(ctx.params.f("adjustment").abs()/75.0).clamp(0.0,1.0));
    sc!("physics/massVariance",(ctx.params.f("positionVariance").abs()+ctx.params.f("sizeVariance").abs()).clamp(0.0,100.0));
    sc!("physics/gravity",(ctx.params.f("gravity")/120.0).clamp(-100.0,100.0));
    sc!("physics/gravityDirection",ctx.params.f("gravityAngle"));sc!("physics/gravityInclination",0.0);
    let light_angle=ctx.params.f("lightAngle").to_radians();
    let light_position=[0.5+0.45*light_angle.cos(),0.5+0.45*light_angle.sin()];
    let light_intensity=(ctx.params.f("light")/25.0).clamp(0.0,4.0);
    pt!("lighting/lightPosition",light_position);
    sc!("lighting/lightIntensity",light_intensity);
    sc!("lighting/lightDepth",1.0);
    co!("lighting/lightColor",ctx.params.color("lightColor"));
    sc!("lighting/ambientLight",(0.18+(1.0-light_intensity/4.0)*0.32).clamp(0.0,2.0));
    sc!("material/diffuse",(0.35+light_intensity*0.28).clamp(0.0,2.0));
    sc!("material/specular",(0.1+light_intensity*0.18).clamp(0.0,2.0));
    sc!("material/highlightSharpness",36.0);
    co!("textures/color",ctx.params.color("lightColor"));sc!("textures/opacity",(ctx.params.f("opacity")/100.0).clamp(0.0,1.0));
    // Preserve signed source seeds as their 32-bit two's-complement bit pattern.
    sc!("randomSeed",(seed as u32) as f64);

    // Keep source-only controls in the simulation context so the 3D fragment
    // renderer can apply their native motion, scale, wipe, and appearance behavior.
    sc!("bcc3d/scatter",ctx.params.f("scatter"));
    sc!("bcc3d/directionSign",automation_sign);
    sc!("bcc3d/automate",ctx.params.e("automate") as f64);
    sc!("bcc3d/explosion",ctx.params.e("explosion") as f64);
    sc!("bcc3d/velocity",ctx.params.e("velocity") as f64);
    sc!("bcc3d/velocityAngle",ctx.params.f("velocityAngle"));
    sc!("bcc3d/positionVariance",ctx.params.f("positionVariance"));
    sc!("bcc3d/size",ctx.params.f("size"));
    sc!("bcc3d/sizeVariance",ctx.params.f("sizeVariance"));
    sc!("bcc3d/xyRatio",ctx.params.f("xyRatio"));
    sc!("bcc3d/opacity",ctx.params.f("opacity"));
    sc!("bcc3d/opacityVariance",ctx.params.f("opacityVariance"));
    sc!("bcc3d/frameSize",ctx.params.f("frameSize"));
    sc!("bcc3d/suppression",ctx.params.f("suppression"));
    sc!("bcc3d/chaosWind",ctx.params.f("chaosWind"));
    sc!("bcc3d/rotX",ctx.params.f("rotX"));
    sc!("bcc3d/rotY",ctx.params.f("rotY"));
    sc!("bcc3d/rotZ",ctx.params.f("rotZ"));
    sc!("bcc3d/rotateVariance",ctx.params.f("rotateVariance"));
    en!("bcc3d/rotateMode",ctx.params.e("rotateMode"));
    en!("bcc3d/velocity3d",ctx.params.e("velocity3d"));
    en!("bcc3d/gravityType",ctx.params.e("gravityType"));
    pt!("bcc3d/centerOfGravity",gravity_origin);
    en!("bcc3d/wipe",ctx.params.e("wipe"));
    sc!("bcc3d/invertGradient",if ctx.params.b("invertGradient"){1.0}else{0.0});
    sc!("bcc3d/wipeAngle",ctx.params.f("wipeAngle"));
    sc!("bcc3d/wipeSpeed",ctx.params.f("wipeSpeed"));
    let params=Params{values};
    let env=EffectEnv{masks:ctx.env.masks,host:ctx.env.host,comp_time:ctx.env.comp_time,frame_rate:ctx.env.frame_rate,
        effect_index:ctx.env.effect_index,working_space:ctx.env.working_space,working_linear:ctx.env.working_linear,
        float_depth:ctx.env.float_depth,shutter:ctx.env.shutter};
    let mapped=EffectCtx{params:&params,time:ctx.time,layer_size:ctx.layer_size,seed:ctx.seed,adjustment:ctx.adjustment,env};
    let original=buf.img.clone();let mut output=shatter::shatter(&mapped,buf);
    let mix=(ctx.params.f("mixWithOriginal")/100.0).clamp(0.0,1.0) as f32;
    if mix>0.0&&output.img.width==original.width&&output.img.height==original.height{
        for(dst,src)in output.img.data.iter_mut().zip(original.data.iter()){for c in 0..4{dst[c]=dst[c]*(1.0-mix)+src[c]*mix;}}
    }
    output
}

#[cfg(test)]
mod tests;
