use super::foam::{FOAM_TEXTURES, foam};
use super::pixels::{ball_action, pixel_polly, scatterize};
use super::shatter::{CD_PROPS, CD_SOURCES, SHATTER_PATTERNS, SHATTER_TEXTURE_MODES, card_dance, shatter};
use super::surfaces::{caustics, wave_world};
use super::{EffectSpec, ParamUi, Value, col, num, p, pct, popup, pt, slider, spec};

// ------------------------------------------------------------------ specs

fn producer_params(k: u32, amp: f64, pos: (f64, f64)) -> Vec<crate::ParamSpec> {
    let ids: [&'static str; 8] = match k {
        1 => [
            "producer1/producer1Type",
            "producer1/producer1Position",
            "producer1/producer1Length",
            "producer1/producer1Width",
            "producer1/producer1Angle",
            "producer1/producer1Amplitude",
            "producer1/producer1Frequency",
            "producer1/producer1Phase",
        ],
        _ => [
            "producer2/producer2Type",
            "producer2/producer2Position",
            "producer2/producer2Length",
            "producer2/producer2Width",
            "producer2/producer2Angle",
            "producer2/producer2Amplitude",
            "producer2/producer2Frequency",
            "producer2/producer2Phase",
        ],
    };
    vec![
        p(ids[0], "Type", Value::Enum(0), popup(&["Ring", "Line"])),
        p(ids[1], "Position", pt(pos.0, pos.1), ParamUi::Point),
        p(ids[2], "Height/Length", num(0.1), slider(0.0, 2.0, 0.0, 1.0, 3)),
        p(ids[3], "Width", num(0.1), slider(0.0, 2.0, 0.0, 1.0, 3)),
        p(ids[4], "Angle", num(0.0), ParamUi::Angle),
        p(ids[5], "Amplitude", num(amp), slider(-5.0, 5.0, -1.0, 1.0, 3)),
        p(ids[6], "Frequency", num(1.0), slider(0.0, 30.0, 0.0, 5.0, 3)),
        p(ids[7], "Phase", num(0.0), ParamUi::Angle),
    ]
}

fn card_dance_params() -> Vec<crate::ParamSpec> {
    let mut v = vec![
        p("rowsColumns", "行列模式", Value::Enum(0), popup(&["独立设置", "列数跟随行数"])),
        p("rows", "行数", num(10.0), slider(1.0, 1000.0, 1.0, 100.0, 0)),
        p("columns", "列数", num(10.0), slider(1.0, 1000.0, 1.0, 100.0, 0)),
        p("backLayer", "背面图层", Value::Layer(None), ParamUi::Layer),
        p("gradientLayer1", "渐变图层 1", Value::Layer(None), ParamUi::Layer),
        p("gradientLayer2", "渐变图层 2", Value::Layer(None), ParamUi::Layer),
    ];
    let names: [[&'static str; 4]; 8] = [
        ["xPosition/xPosSource", "xPosition/xPosMultiplier", "xPosition/xPosOffset", "X Position"],
        ["yPosition/yPosSource", "yPosition/yPosMultiplier", "yPosition/yPosOffset", "Y Position"],
        ["zPosition/zPosSource", "zPosition/zPosMultiplier", "zPosition/zPosOffset", "Z Position"],
        ["xRotation/xRotSource", "xRotation/xRotMultiplier", "xRotation/xRotOffset", "X Rotation"],
        ["yRotation/yRotSource", "yRotation/yRotMultiplier", "yRotation/yRotOffset", "Y Rotation"],
        ["zRotation/zRotSource", "zRotation/zRotMultiplier", "zRotation/zRotOffset", "Z Rotation"],
        ["xScale/xScaleSource", "xScale/xScaleMultiplier", "xScale/xScaleOffset", "X Scale"],
        ["yScale/yScaleSource", "yScale/yScaleMultiplier", "yScale/yScaleOffset", "Y Scale"],
    ];
    debug_assert_eq!(names.len(), CD_PROPS.len());
    for (i, n) in names.iter().enumerate() {
        let rot = (3..6).contains(&i);
        let scale = i >= 6;
        let (lo, hi) = if rot { (-3600.0, 3600.0) } else { (-100.0, 100.0) };
        let labels = match i {
            0 => ["X 位置来源", "X 位置倍率", "X 位置偏移"],
            1 => ["Y 位置来源", "Y 位置倍率", "Y 位置偏移"],
            2 => ["Z 位置来源", "Z 位置倍率", "Z 位置偏移"],
            3 => ["X 旋转来源", "X 旋转倍率", "X 旋转偏移"],
            4 => ["Y 旋转来源", "Y 旋转倍率", "Y 旋转偏移"],
            5 => ["Z 旋转来源", "Z 旋转倍率", "Z 旋转偏移"],
            6 => ["X 缩放来源", "X 缩放倍率", "X 缩放偏移"],
            _ => ["Y 缩放来源", "Y 缩放倍率", "Y 缩放偏移"],
        };
        v.push(p(n[0], labels[0], Value::Enum(0), popup(CD_SOURCES)));
        v.push(p(n[1], labels[1], num(0.0), slider(lo, hi, if rot { -360.0 } else { -10.0 }, if rot { 360.0 } else { 10.0 }, 2)));
        v.push(p(n[2], labels[2], num(if scale { 1.0 } else { 0.0 }), slider(lo, hi, if rot { -360.0 } else { -10.0 }, if rot { 360.0 } else { 10.0 }, 2)));
    }
    v.extend(crate::card3d::camera_params(2.0));
    v.extend(crate::card3d::lighting_params(1.0, 0.25));
    v.extend(crate::card3d::material_params(0.75));
    for param in &mut v {
        param.name = match param.id {
            "cameraSystem" => "相机系统",
            "cameraPosition/xRotation" => "相机 X 旋转",
            "cameraPosition/yRotation" => "相机 Y 旋转",
            "cameraPosition/zRotation" => "相机 Z 旋转",
            "cameraPosition/xyPosition" => "相机 XY 位置",
            "cameraPosition/cameraZ" => "相机距离",
            "cameraPosition/focalLength" => "焦距",
            "cameraPosition/transformOrder" => "相机变换顺序",
            "cornerPins/upperLeftCorner" => "左上角定位",
            "cornerPins/upperRightCorner" => "右上角定位",
            "cornerPins/lowerLeftCorner" => "左下角定位",
            "cornerPins/lowerRightCorner" => "右下角定位",
            "cornerPins/autoFocalLength" => "自动焦距",
            "cornerPins/focalLength" => "定位焦距",
            "lighting/lightType" => "光源类型",
            "lighting/lightIntensity" => "光照强度",
            "lighting/lightColor" => "光照颜色",
            "lighting/lightPosition" => "光源位置",
            "lighting/lightDepth" => "光源深度",
            "lighting/ambientLight" => "环境光",
            "material/diffuse" => "漫反射",
            "material/specular" => "镜面反射",
            "material/highlightSharpness" => "高光锐度",
            _ => param.name,
        };
        if param.id == "cameraSystem" {
            param.ui = ParamUi::Popup { options: vec!["相机位置".into(), "角点定位".into(), "合成相机".into()] };
        } else if param.id == "cameraPosition/transformOrder" {
            param.ui = ParamUi::Popup { options: vec![
                "旋转 XYZ 后定位".into(), "旋转 XZY 后定位".into(), "旋转 YXZ 后定位".into(),
                "旋转 YZX 后定位".into(), "旋转 ZXY 后定位".into(), "旋转 ZYX 后定位".into(),
                "先定位再旋转 XYZ".into(), "先定位再旋转 XZY".into(), "先定位再旋转 YXZ".into(),
                "先定位再旋转 YZX".into(), "先定位再旋转 ZXY".into(), "先定位再旋转 ZYX".into(),
            ] };
        } else if param.id == "lighting/lightType" {
            param.ui = ParamUi::Popup { options: vec!["平行光".into(), "点光源".into(), "合成第一盏灯".into()] };
        }
    }
    v
}

pub fn specs() -> Vec<EffectSpec> {
    vec![
        spec(
            "ec.sim.ccballaction",
            "CC Ball Action",
            vec![
                p("scatter", "Scatter", num(0.0), slider(0.0, 2000.0, 0.0, 300.0, 1)),
                p("rotationAxis", "Rotation Axis", Value::Enum(0), popup(&["X Axis", "Y Axis", "Z Axis", "XY Axis", "XZ Axis", "YZ Axis", "XYZ Axis"])),
                p("rotation", "Rotation", num(0.0), ParamUi::Angle),
                p("twistProperty", "Twist Property", Value::Enum(0), popup(&["X Axis", "Y Axis", "Radius", "Brightness"])),
                p("twistAngle", "Twist Angle", num(0.0), ParamUi::Angle),
                p("gridSpacing", "Grid Spacing", num(4.0), slider(1.0, 200.0, 1.0, 50.0, 0)),
                p("ballSize", "Ball Size", num(40.0), slider(0.0, 400.0, 0.0, 200.0, 1)),
                p("instabilityState", "Instability State", num(0.0), ParamUi::Angle),
            ],
            ball_action,
        ),
        spec(
            "ec.sim.ccpixelpolly",
            "CC Pixel Polly",
            vec![
                p("force", "Force", num(100.0), slider(-1000.0, 1000.0, -300.0, 300.0, 1)),
                p("gravity", "Gravity", num(1.0), slider(-20.0, 20.0, -5.0, 5.0, 2)),
                p("spinning", "Spinning", num(0.0), ParamUi::Angle),
                p("forceCenter", "Force Center", pt(0.5, 0.5), ParamUi::Point),
                p("directionRandomness", "Direction Randomness", num(10.0), pct()),
                p("speedRandomness", "Speed Randomness", num(10.0), pct()),
                p("gridSpacing", "Grid Spacing", num(10.0), slider(1.0, 500.0, 2.0, 100.0, 0)),
                p("object", "Object", Value::Enum(0), popup(&["Polygon", "Textured Polygon", "Square", "Textured Square"])),
                p("enableDepthSort", "Enable Depth Sort", Value::Bool(true), ParamUi::Checkbox),
                p("startTime", "Start Time (sec)", num(0.0), slider(-1000.0, 1000.0, 0.0, 10.0, 2)),
            ],
            pixel_polly,
        ),
        spec(
            "ec.sim.ccscatterize",
            "CC Scatterize",
            vec![
                p("scatter", "Scatter", num(0.0), slider(0.0, 1000.0, 0.0, 200.0, 1)),
                p("rightTwist", "Right Twist", num(0.0), ParamUi::Angle),
                p("leftTwist", "Left Twist", num(0.0), ParamUi::Angle),
                p("transferMode", "Transfer Mode", Value::Enum(0), popup(&["Composite", "Add"])),
            ],
            scatterize,
        ),
        EffectSpec {
            id: "ec.sim.carddance",
            name: "Card Dance（三维卡片舞）",
            category: "三维",
            params: card_dance_params(),
            render: card_dance,
            gpu: false,
            float: true,
        },
        spec(
            "ec.sim.caustics",
            "Caustics",
            vec![
                p("bottom/bottom", "Bottom", Value::Layer(None), ParamUi::Layer),
                p("bottom/scaling", "Scaling", num(1.0), slider(0.01, 10.0, 0.1, 3.0, 3)),
                p("bottom/repeatMode", "Repeat Mode", Value::Enum(2), popup(&["Once", "Tiled", "Reflected"])),
                p("bottom/bottomSizeDiffers", "If Layer Size Differs", Value::Enum(1), popup(&["Center", "Stretch to Fit"])),
                p("bottom/blur", "Blur", num(0.0), slider(0.0, 100.0, 0.0, 20.0, 1)),
                p("water/waterSurface", "Water Surface", Value::Layer(None), ParamUi::Layer),
                p("water/waveHeight", "Wave Height", num(0.2), slider(-1.0, 1.0, -1.0, 1.0, 3)),
                p("water/smoothing", "Smoothing", num(5.0), slider(0.0, 100.0, 0.0, 50.0, 1)),
                p("water/waterDepth", "Water Depth", num(0.1), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("water/refractiveIndex", "Refractive Index", num(1.2), slider(1.0, 3.0, 1.0, 2.0, 3)),
                p("water/surfaceColor", "Surface Color", col(1.0, 1.0, 1.0), ParamUi::Color),
                p("water/surfaceOpacity", "Surface Opacity", num(0.3), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("water/causticsStrength", "Caustics Strength", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("sky/sky", "Sky", Value::Layer(None), ParamUi::Layer),
                p("sky/scaling", "Scaling", num(1.0), slider(0.01, 10.0, 0.1, 3.0, 3)),
                p("sky/repeatMode", "Repeat Mode", Value::Enum(2), popup(&["Once", "Tiled", "Reflected"])),
                p("sky/skySizeDiffers", "If Layer Size Differs", Value::Enum(1), popup(&["Center", "Stretch to Fit"])),
                p("sky/intensity", "Intensity", num(0.3), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("sky/convergence", "Convergence", num(0.5), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("lighting/lightType", "Light Type", Value::Enum(0), popup(&crate::card3d::LIGHT_TYPES)),
                p("lighting/lightIntensity", "Light Intensity", num(1.0), slider(0.0, 4.0, 0.0, 2.0, 2)),
                p("lighting/lightColor", "Light Color", col(1.0, 1.0, 1.0), ParamUi::Color),
                p("lighting/lightPosition", "Light Position", pt(0.0, 0.0), ParamUi::Point),
                p("lighting/lightHeight", "Light Height", num(1.0), slider(0.0, 10.0, 0.0, 4.0, 2)),
                p("lighting/ambientLight", "Ambient Light", num(0.35), slider(0.0, 2.0, 0.0, 1.0, 2)),
                p("material/diffuse", "Diffuse Reflection", num(0.75), slider(0.0, 2.0, 0.0, 1.0, 2)),
                p("material/specular", "Specular Reflection", num(0.2), slider(0.0, 2.0, 0.0, 1.0, 2)),
                p("material/highlightSharpness", "Highlight Sharpness", num(15.0), slider(1.0, 100.0, 1.0, 100.0, 1)),
            ],
            caustics,
        ),
        spec(
            "ec.sim.waveworld",
            "Wave World",
            {
                let mut v = vec![
                    p("view", "View", Value::Enum(0), popup(&["Wireframe Preview", "Height Map"])),
                    p("wireframeControls/horizontalRotation", "Horizontal Rotation", num(0.0), ParamUi::Angle),
                    p("wireframeControls/verticalRotation", "Vertical Rotation", num(53.0), slider(0.0, 90.0, 0.0, 90.0, 1)),
                    p("wireframeControls/verticalScale", "Vertical Scale", num(0.5), slider(0.0, 10.0, 0.0, 2.0, 3)),
                    p("heightMapControls/brightness", "Brightness", num(0.5), slider(-1.0, 2.0, 0.0, 1.0, 3)),
                    p("heightMapControls/contrast", "Contrast", num(0.75), slider(0.0, 4.0, 0.0, 2.0, 3)),
                    p("heightMapControls/gamma", "Gamma Adjustment", num(1.0), slider(0.01, 10.0, 0.2, 5.0, 3)),
                    p("heightMapControls/renderDryAreasAs", "Render Dry Areas As", Value::Enum(0), popup(&["Solid", "Transparent"])),
                    p("heightMapControls/transparency", "Transparency", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 3)),
                    p("simulation/gridResolution", "Grid Resolution", num(60.0), slider(1.0, 400.0, 1.0, 200.0, 0)),
                    p("simulation/gridResDownsamples", "Grid Res Downsamples", Value::Bool(false), ParamUi::Checkbox),
                    p("simulation/waveSpeed", "Wave Speed", num(0.2), slider(0.0, 5.0, 0.0, 1.0, 3)),
                    p("simulation/damping", "Damping", num(0.05), slider(0.0, 5.0, 0.0, 1.0, 3)),
                    p("simulation/reflectEdges", "Reflect Edges", Value::Enum(0), popup(&["None", "Left", "Top", "Right", "Bottom", "All"])),
                    p("simulation/preRoll", "Pre-roll (seconds)", num(0.0), slider(0.0, 30.0, 0.0, 10.0, 2)),
                    p("ground/ground", "Ground", Value::Layer(None), ParamUi::Layer),
                    p("ground/steepness", "Steepness", num(0.25), slider(0.0, 2.0, 0.0, 1.0, 3)),
                    p("ground/height", "Height", num(0.25), slider(0.0, 2.0, 0.0, 1.0, 3)),
                    p("ground/waveStrength", "Wave Strength", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 3)),
                ];
                v.extend(producer_params(1, 0.5, (0.5, 0.5)));
                v.extend(producer_params(2, 0.0, (0.25, 0.25)));
                v
            },
            wave_world,
        ),
        spec(
            "ec.sim.shatter",
            "Shatter",
            vec![
                p(
                    "view",
                    "View",
                    Value::Enum(1),
                    popup(&["Rendered", "Wireframe Front View", "Wireframe", "Wireframe Front View + Forces", "Wireframe + Forces"]),
                ),
                p("render", "Render", Value::Enum(0), popup(&["All", "Layer", "Pieces"])),
                p("shape/pattern", "Pattern", Value::Enum(0), popup(SHATTER_PATTERNS)),
                p("shape/repetitions", "Repetitions", num(10.0), slider(1.0, 500.0, 1.0, 100.0, 2)),
                p("shape/direction", "Direction", num(0.0), ParamUi::Angle),
                p("shape/origin", "Origin", pt(0.5, 0.5), ParamUi::Point),
                p("shape/customShatterMap", "Custom Shatter Map", Value::Layer(None), ParamUi::Layer),
                p("shape/whiteTilesFixed", "White Tiles Fixed", Value::Bool(false), ParamUi::Checkbox),
                p("shape/extrusionDepth", "Extrusion Depth", num(0.05), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("force1/force1Position", "Position", pt(0.5, 0.5), ParamUi::Point),
                p("force1/force1Depth", "Depth", num(0.1), slider(-1.0, 1.0, -1.0, 1.0, 3)),
                p("force1/force1Radius", "Radius", num(0.4), slider(0.0, 4.0, 0.0, 2.0, 3)),
                p("force1/force1Strength", "Strength", num(5.0), slider(-20.0, 20.0, -10.0, 10.0, 2)),
                p("force2/force2Position", "Position", pt(0.25, 0.25), ParamUi::Point),
                p("force2/force2Depth", "Depth", num(0.1), slider(-1.0, 1.0, -1.0, 1.0, 3)),
                p("force2/force2Radius", "Radius", num(0.0), slider(0.0, 4.0, 0.0, 2.0, 3)),
                p("force2/force2Strength", "Strength", num(5.0), slider(-20.0, 20.0, -10.0, 10.0, 2)),
                p("physics/rotationSpeed", "Rotation Speed", num(0.2), slider(0.0, 5.0, 0.0, 1.0, 3)),
                p("physics/tumbleAxis", "Tumble Axis", Value::Enum(0), popup(&["Free", "None", "X", "Y", "Z", "XY", "XZ", "YZ"])),
                p("physics/randomness", "Randomness", num(0.1), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("physics/viscosity", "Viscosity", num(0.1), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("physics/massVariance", "Mass Variance", num(30.0), pct()),
                p("physics/gravity", "Gravity", num(3.0), slider(0.0, 100.0, 0.0, 10.0, 2)),
                p("physics/gravityDirection", "Gravity Direction", num(180.0), ParamUi::Angle),
                p("physics/gravityInclination", "Gravity Inclination", num(0.0), slider(-90.0, 90.0, -90.0, 90.0, 1)),
                p("gradient/shatterThreshold", "Shatter Threshold", num(0.0), slider(0.0, 100.0, 0.0, 100.0, 1)),
                p("gradient/gradientLayer", "Gradient Layer", Value::Layer(None), ParamUi::Layer),
                p("gradient/invertGradient", "Invert Gradient", Value::Bool(false), ParamUi::Checkbox),
                p("textures/color", "Color", col(1.0, 1.0, 1.0), ParamUi::Color),
                p("textures/opacity", "Opacity", num(1.0), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("textures/frontMode", "Front Mode", Value::Enum(1), popup(&SHATTER_TEXTURE_MODES)),
                p("textures/sideMode", "Side Mode", Value::Enum(0), popup(&SHATTER_TEXTURE_MODES)),
                p("textures/backMode", "Back Mode", Value::Enum(1), popup(&SHATTER_TEXTURE_MODES)),
                p("textures/frontLayer", "Front Layer", Value::Layer(None), ParamUi::Layer),
                p("textures/sideLayer", "Side Layer", Value::Layer(None), ParamUi::Layer),
                p("textures/backLayer", "Back Layer", Value::Layer(None), ParamUi::Layer),
            ]
            .into_iter()
            .chain(crate::card3d::camera_params(4.0))
            .chain(crate::card3d::lighting_params(1.0, 0.25))
            .chain(crate::card3d::material_params(0.75))
            .chain([p("randomSeed", "Random Seed", num(0.0), slider(0.0, 10_000.0, 0.0, 1000.0, 0))])
            .collect(),
            shatter,
        ),
        spec(
            "ec.sim.foam",
            "Foam",
            vec![
                p("view", "View", Value::Enum(0), popup(&["Draft", "Draft + Flow Map", "Rendered"])),
                p("producer/producerPoint", "Producer Point", pt(0.5, 0.5), ParamUi::Point),
                p("producer/producerXSize", "Producer X Size", num(0.05), slider(0.0, 2.0, 0.0, 1.0, 3)),
                p("producer/producerYSize", "Producer Y Size", num(0.05), slider(0.0, 2.0, 0.0, 1.0, 3)),
                p("producer/producerOrientation", "Producer Orientation", num(0.0), ParamUi::Angle),
                p("producer/zoomProducerPoint", "Zoom Producer Point", Value::Bool(false), ParamUi::Checkbox),
                p("producer/productionRate", "Production Rate", num(1.0), slider(0.0, 50.0, 0.0, 10.0, 3)),
                p("bubbles/size", "Size", num(0.5), slider(0.0, 10.0, 0.0, 2.0, 3)),
                p("bubbles/sizeVariance", "Size Variance", num(0.5), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("bubbles/lifespan", "Lifespan", num(300.0), slider(1.0, 30_000.0, 1.0, 1000.0, 1)),
                p("bubbles/growthSpeed", "Bubble Growth Speed", num(0.1), slider(0.0001, 10.0, 0.0001, 1.0, 3)),
                p("bubbles/strength", "Strength", num(10.0), slider(0.0, 100.0, 0.0, 20.0, 2)),
                p("physics/initialSpeed", "Initial Speed", num(0.0), slider(-100.0, 100.0, -10.0, 10.0, 3)),
                p("physics/initialDirection", "Initial Direction", num(0.0), ParamUi::Angle),
                p("physics/windSpeed", "Wind Speed", num(0.5), slider(-100.0, 100.0, -10.0, 10.0, 3)),
                p("physics/windDirection", "Wind Direction", num(90.0), ParamUi::Angle),
                p("physics/turbulence", "Turbulence", num(0.5), slider(0.0, 10.0, 0.0, 2.0, 3)),
                p("physics/wobbleAmount", "Wobble Amount", num(0.05), slider(0.0, 10.0, 0.0, 2.0, 3)),
                p("physics/repulsion", "Repulsion", num(1.0), slider(0.0, 10.0, 0.0, 2.0, 3)),
                p("physics/popVelocity", "Pop Velocity", num(1.0), slider(-100.0, 100.0, -10.0, 10.0, 3)),
                p("physics/viscosity", "Viscosity", num(0.1), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("physics/stickiness", "Stickiness", num(0.75), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("zoom", "Zoom", num(1.0), slider(0.01, 50.0, 0.1, 5.0, 3)),
                p("universeSize", "Universe Size", num(1.0), slider(0.01, 10.0, 0.5, 3.0, 3)),
                p("rendering/blendMode", "Blend Mode", Value::Enum(0), popup(&["Transparent", "Solid Old on Top", "Solid New on Top"])),
                p("rendering/bubbleTexture", "Bubble Texture", Value::Enum(0), popup(&FOAM_TEXTURES)),
                p("rendering/bubbleTextureLayer", "Bubble Texture Layer", Value::Layer(None), ParamUi::Layer),
                p("rendering/bubbleOrientation", "Bubble Orientation", Value::Enum(0), popup(&["Fixed", "Physical Orientation", "Bubble Velocity"])),
                p("rendering/environmentMap", "Environment Map", Value::Layer(None), ParamUi::Layer),
                p("rendering/reflectionStrength", "Reflection Strength", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("rendering/reflectionConvergence", "Reflection Convergence", num(0.0), slider(0.0, 1.0, 0.0, 1.0, 3)),
                p("flowMap/flowMap", "Flow Map", Value::Layer(None), ParamUi::Layer),
                p("flowMap/flowMapSteepness", "Flow Map Steepness", num(0.05), slider(-100.0, 100.0, -1.0, 1.0, 3)),
                p("flowMap/flowMapFits", "Flow Map Fits", Value::Enum(0), popup(&["Background", "Universe"])),
                p("flowMap/simulationQuality", "Simulation Quality", Value::Enum(0), popup(&["Normal", "High", "Intense"])),
                p("randomSeed", "Random Seed", num(1.0), slider(0.0, 10_000.0, 0.0, 1000.0, 0)),
            ],
            foam,
        ),
        EffectSpec {
            id: "nova.effect.bcc3dimageshatter",
            name: "BCC 三维图像碎片",
            category: "风格化",
            params: vec![
                p("scatter", "初始散射", num(0.0), slider(-30000.0, 30000.0, -5000.0, 5000.0, 1)),
                p("automate", "自动方式", Value::Enum(2), popup(&["手动", "快速正向", "正向", "慢速正向", "快速反向", "反向", "慢速反向"])),
                p("particleX", "粒子数量倍率", Value::Enum(0), popup(&["1", "10", "100", "1000", "10000"])),
                p("shatter", "碎片切割", Value::Enum(4), popup(&["矩形", "三角形", "撕裂", "随机切割", "螺旋切割"])),
                p("shatterExtra", "切割变化", num(4.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
                p("explosion", "爆炸曲线", Value::Enum(1), popup(&["爆发", "柔和爆发", "匀速", "柔和加速", "加速"])),
                p("speed", "运动速度", num(800.0), slider(-30000.0, 30000.0, -5000.0, 5000.0, 0)),
                p("light", "光照强度", num(30.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
                p("lightAngle", "光照角度", num(45.0), ParamUi::Angle),
                p("lightColor", "光照颜色", col(1.0, 1.0, 1.0), ParamUi::Color),
                p("velocity", "运动类型", Value::Enum(3), popup(&["随机", "直线", "向心", "离心", "顺时针螺旋", "逆时针螺旋", "静止"])),
                p("speedZ", "纵深速度倍率", num(15.0), slider(0.0, 500.0, 0.0, 200.0, 0)),
                p("variance", "运动随机度", num(5.0), slider(0.0, 1000.0, 0.0, 200.0, 0)),
                p("adjustment", "阻尼调整", num(0.0), slider(-75.0, 75.0, -75.0, 75.0, 1)),
                p("velocityAngle", "运动角度", num(90.0), ParamUi::Angle),
                p("centerOfVelocity", "运动中心", pt(0.6, 0.4), ParamUi::Point),
                p("radius", "作用半径", num(100.0), slider(0.0, 2000.0, 0.0, 600.0, 0)),
                p("rotateMode", "旋转方向", Value::Enum(2), popup(&["正向", "反向", "双向"])),
                p("rotX", "X 轴旋转速度", num(60.0), slider(0.0, 500.0, 0.0, 200.0, 0)),
                p("rotY", "Y 轴旋转速度", num(30.0), slider(0.0, 500.0, 0.0, 200.0, 0)),
                p("rotZ", "Z 轴旋转速度", num(30.0), slider(0.0, 500.0, 0.0, 200.0, 0)),
                p("rotateVariance", "旋转随机度", num(50.0), slider(0.0, 200.0, 0.0, 100.0, 0)),
                p("chaosWind", "混沌风力", num(0.0), slider(0.0, 100.0, 0.0, 100.0, 1)),
                p("wipe", "散射擦除", Value::Enum(0), popup(&["关闭", "开启", "穿透", "随机擦除"])),
                p("invertGradient", "反转渐变", Value::Bool(false), ParamUi::Checkbox),
                p("wipeAngle", "擦除角度", num(90.0), ParamUi::Angle),
                p("wipeSpeed", "擦除速度", num(1000.0), slider(0.0, 3200.0, 0.0, 2000.0, 0)),
                p("gravity", "重力", num(400.0), slider(-10000.0, 10000.0, -3000.0, 3000.0, 0)),
                p("gravityType", "重力类型", Value::Enum(1), popup(&["随机", "直线", "向心", "离心"])),
                p("gravityAngle", "重力角度", num(180.0), ParamUi::Angle),
                p("centerOfGravity", "重力中心", pt(0.5, 0.5), ParamUi::Point),
                p("velocity3d", "三维速度方向", Value::Enum(2), popup(&["向前", "向后", "双向"])),
                p("grid", "网格间距", num(75.0), slider(1.0, 300.0, 1.0, 200.0, 1)),
                p("density", "碎片密度", num(100.0), slider(0.0, 300.0, 0.0, 200.0, 0)),
                p("positionVariance", "位置变化", num(0.0), slider(0.0, 1000.0, 0.0, 300.0, 0)),
                p("size", "碎片大小", num(100.0), slider(0.0, 1000.0, 0.0, 300.0, 0)),
                p("sizeVariance", "大小变化", num(0.0), slider(-99.9, 500.0, -99.9, 200.0, 1)),
                p("xyRatio", "宽高比例", num(5.0), slider(-99.9, 100.0, -20.0, 20.0, 1)),
                p("opacity", "不透明度", num(100.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
                p("opacityVariance", "不透明度变化", num(0.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
                p("seed", "随机种子", num(0.0), slider(-32000.0, 32000.0, -10000.0, 10000.0, 0)),
                p("frameSize", "整体画面缩放", num(100.0), slider(0.0, 600.0, 0.0, 300.0, 0)),
                p("suppression", "参数抑制", num(0.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
                p("mixWithOriginal", "与原画面混合", num(0.0), slider(0.0, 100.0, 0.0, 100.0, 0)),
            ],
            render: super::bcc_image_shatter,
            gpu: false,
            float: true,
        },
    ]
}
