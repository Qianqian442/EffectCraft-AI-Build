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


// NOVA_BCC_IMAGE_SHATTER_ADAPTER_V1
/// Independent BCC-style 3D image shatter adapter using EffectCraft's existing
/// perspective polygon-shatter renderer. It does not clone BCC's proprietary DLL.
pub(crate) fn bcc_image_shatter(ctx: &EffectCtx, buf: Buf) -> Buf {
    let Some(base)=crate::find("ec.sim.shatter") else { return buf };
    let mut values:HashMap<String,Value>=base.params.iter().map(|p|(p.id.to_string(),p.default.clone())).collect();
    macro_rules! sc{($id:expr,$v:expr)=>{values.insert($id.to_string(),Value::Scalar($v));};}
    macro_rules! en{($id:expr,$v:expr)=>{values.insert($id.to_string(),Value::Enum($v));};}
    macro_rules! pt{($id:expr,$v:expr)=>{values.insert($id.to_string(),Value::Vec2($v));};}
    macro_rules! co{($id:expr,$v:expr)=>{values.insert($id.to_string(),Value::Color($v));};}
    let width=ctx.layer_size[0].max(1.0);let density=ctx.params.f("density").clamp(0.0,300.0);
    let grid=ctx.params.f("grid").clamp(1.0,300.0);let reps=((width/grid).ceil()*(density/100.0).max(0.1)).clamp(1.0,500.0);
    let pattern=match ctx.params.e("shatter"){0=>3,1=>1,2=>0,3=>4,_=>1};
    let origin=ctx.params.v2("centerOfVelocity");let gravity_origin=ctx.params.v2("centerOfGravity");
    let radius=(ctx.params.f("radius")/width).clamp(0.0,4.0);let speed=ctx.params.f("speed").abs();let scatter=ctx.params.f("scatter").abs();
    let mut seed=ctx.params.f("seed").round() as i64;if seed<0{seed=-seed;}
    en!("view",0);en!("render",0);en!("shape/pattern",pattern);sc!("shape/repetitions",reps);
    sc!("shape/direction",ctx.params.f("velocityAngle"));pt!("shape/origin",origin);
    sc!("shape/extrusionDepth",(ctx.params.f("size")/2000.0).clamp(0.0,1.0));
    pt!("force1/force1Position",origin);sc!("force1/force1Depth",(ctx.params.f("speedZ")/500.0).clamp(-1.0,1.0));
    sc!("force1/force1Radius",radius.max(0.01));sc!("force1/force1Strength",(speed/900.0+scatter/1200.0).clamp(0.0,20.0));
    pt!("force2/force2Position",gravity_origin);sc!("force2/force2Depth",0.1);
    sc!("force2/force2Radius",(radius*0.6).clamp(0.0,4.0));sc!("force2/force2Strength",(scatter/1500.0).clamp(0.0,20.0));
    sc!("physics/rotationSpeed",((ctx.params.f("rotX")+ctx.params.f("rotY")+ctx.params.f("rotZ"))/150.0).clamp(0.0,5.0));
    en!("physics/tumbleAxis",0);sc!("physics/randomness",(ctx.params.f("variance")/100.0).clamp(0.0,1.0));
    sc!("physics/viscosity",(ctx.params.f("adjustment").abs()/75.0).clamp(0.0,1.0));
    sc!("physics/massVariance",(ctx.params.f("positionVariance")/10.0).clamp(0.0,100.0));
    sc!("physics/gravity",(ctx.params.f("gravity").abs()/120.0).clamp(0.0,100.0));
    sc!("physics/gravityDirection",ctx.params.f("gravityAngle"));sc!("physics/gravityInclination",0.0);
    co!("textures/color",ctx.params.color("lightColor"));sc!("textures/opacity",(ctx.params.f("opacity")/100.0).clamp(0.0,1.0));
    sc!("randomSeed",seed as f64);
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
