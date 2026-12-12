#![allow(unexpected_cfgs)]
use std::cell::RefCell;
use std::vec::Vec;

#[cfg(advanced_vignette)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.vignette","name":"电影暗角","category":"光效","version":"1.0.0","author":"效果工坊","description":"以可调中心、椭圆度和柔化范围压暗画面边缘，适合电影氛围与主体聚焦。","params":[{"id":"center_x","name":"中心横向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"center_y","name":"中心纵向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"radius","name":"作用半径","type":"slider","default":0.72,"min":0.05,"max":1.5,"decimals":3},{"id":"softness","name":"边缘柔和度","type":"slider","default":0.45,"min":0.001,"max":1,"decimals":3},{"id":"strength","name":"暗角强度","type":"slider","default":0.65,"min":0,"max":1,"decimals":3},{"id":"roundness","name":"椭圆比例","type":"slider","default":1,"min":0.25,"max":3,"decimals":3}]}"#;

#[cfg(advanced_chromatic)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.chromatic","name":"镜头色散","category":"扭曲","version":"1.0.0","author":"效果工坊","description":"按方向分离红蓝通道，中心保持清晰，边缘产生可控彩色折射。","params":[{"id":"shift","name":"色散距离","type":"slider","default":8,"min":0,"max":48,"decimals":2},{"id":"angle","name":"色散方向","type":"angle","default":0},{"id":"falloff","name":"边缘递增","type":"slider","default":1,"min":0,"max":3,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_kaleidoscope)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.kaleidoscope","name":"万花筒","category":"风格化","version":"1.0.0","author":"效果工坊","description":"围绕画面中心镜像重复图像，支持扇区数量、旋转和缩放调整。","params":[{"id":"segments","name":"重复扇区","type":"slider","default":8,"min":2,"max":32,"decimals":0},{"id":"rotation","name":"旋转角度","type":"angle","default":0},{"id":"zoom","name":"图案缩放","type":"slider","default":1,"min":0.2,"max":3,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_grain)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.film-grain","name":"胶片颗粒","category":"风格化","version":"1.0.0","author":"效果工坊","description":"生成随时间变化的细腻胶片颗粒，可调整颗粒尺寸、强度和彩色噪点比例。","params":[{"id":"amount","name":"颗粒强度","type":"slider","default":0.12,"min":0,"max":0.8,"decimals":3},{"id":"size","name":"颗粒尺寸","type":"slider","default":1,"min":1,"max":12,"decimals":1},{"id":"seed","name":"随机种子","type":"slider","default":17,"min":0,"max":1000,"decimals":0},{"id":"color_noise","name":"彩色颗粒比例","type":"slider","default":0.15,"min":0,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_pixelate)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.pixelate","name":"像素马赛克","category":"风格化","version":"1.0.0","author":"效果工坊","description":"把画面重采样为可调大小的像素块，适合复古像素和数字化风格。","params":[{"id":"block","name":"像素块大小","type":"slider","default":10,"min":2,"max":128,"decimals":0},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_edge)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.edge","name":"轮廓描边","category":"绘制与边缘","version":"1.0.0","author":"效果工坊","description":"检测画面亮度变化并强化轮廓，支持边缘阈值、柔和度和描边强度。","params":[{"id":"strength","name":"描边强度","type":"slider","default":0.8,"min":0,"max":2,"decimals":2},{"id":"threshold","name":"边缘阈值","type":"slider","default":0.12,"min":0,"max":1,"decimals":3},{"id":"softness","name":"边缘柔和度","type":"slider","default":0.2,"min":0,"max":1,"decimals":3},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_scanlines)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.scanlines","name":"复古扫描线","category":"风格化","version":"1.0.0","author":"效果工坊","description":"叠加可动画的显示器扫描线，控制线条密度、暗度、滚动速度和相位。","params":[{"id":"density","name":"扫描线密度","type":"slider","default":0.5,"min":0.02,"max":2,"decimals":3},{"id":"strength","name":"线条暗度","type":"slider","default":0.25,"min":0,"max":0.9,"decimals":3},{"id":"speed","name":"滚动速度","type":"slider","default":1,"min":-8,"max":8,"decimals":2},{"id":"phase","name":"相位偏移","type":"slider","default":0,"min":0,"max":6.283,"decimals":3},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_glitch)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.glitch","name":"数字故障切片","category":"扭曲","version":"1.0.0","author":"效果工坊","description":"随时间变化的水平切片错位效果，支持故障幅度、切片密度、随机种子和动画速度。","params":[{"id":"amount","name":"错位幅度","type":"slider","default":12,"min":0,"max":120,"decimals":1},{"id":"slices","name":"切片密度","type":"slider","default":18,"min":1,"max":120,"decimals":0},{"id":"seed","name":"随机种子","type":"slider","default":31,"min":0,"max":1000,"decimals":0},{"id":"speed","name":"动画速度","type":"slider","default":6,"min":0,"max":30,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;


#[cfg(advanced_cube3d)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.3d-cube","name":"立体方块","category":"三维","version":"1.0.0","author":"效果工坊","description":"将图层贴附到可旋转的透视立方体表面，支持三轴旋转、大小、透视与方向光照。","params":[{"id":"rotation_x","name":"水平旋转","type":"angle","default":-18},{"id":"rotation_y","name":"垂直旋转","type":"angle","default":28},{"id":"rotation_z","name":"纵深旋转","type":"angle","default":0},{"id":"scale","name":"模型大小","type":"slider","default":1,"min":0.3,"max":1.8,"decimals":2},{"id":"perspective","name":"透视强度","type":"slider","default":0.7,"min":0.1,"max":1.5,"decimals":2},{"id":"light_angle","name":"光照方向","type":"angle","default":135},{"id":"ambient","name":"环境光","type":"slider","default":0.25,"min":0,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_sphere3d)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.3d-sphere","name":"立体球体","category":"三维","version":"1.0.0","author":"效果工坊","description":"把图层映射到带透视和方向光照的球面，可制作行星、球形屏幕与球面包装效果。","params":[{"id":"rotation_x","name":"水平旋转","type":"angle","default":0},{"id":"rotation_y","name":"垂直旋转","type":"angle","default":25},{"id":"rotation_z","name":"纵深旋转","type":"angle","default":0},{"id":"scale","name":"模型大小","type":"slider","default":1,"min":0.3,"max":1.8,"decimals":2},{"id":"perspective","name":"透视强度","type":"slider","default":0.7,"min":0.1,"max":1.5,"decimals":2},{"id":"light_angle","name":"光照方向","type":"angle","default":135},{"id":"ambient","name":"环境光","type":"slider","default":0.25,"min":0,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_cylinder3d)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.3d-cylinder","name":"立体圆柱","category":"三维","version":"1.0.0","author":"效果工坊","description":"将图层映射到圆柱曲面并生成透视、旋转和方向光照，适合立体字牌与包装展示。","params":[{"id":"rotation_x","name":"水平旋转","type":"angle","default":0},{"id":"rotation_y","name":"垂直旋转","type":"angle","default":25},{"id":"rotation_z","name":"纵深旋转","type":"angle","default":0},{"id":"scale","name":"模型大小","type":"slider","default":1,"min":0.3,"max":1.8,"decimals":2},{"id":"perspective","name":"透视强度","type":"slider","default":0.7,"min":0.1,"max":1.5,"decimals":2},{"id":"light_angle","name":"光照方向","type":"angle","default":135},{"id":"ambient","name":"环境光","type":"slider","default":0.25,"min":0,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;


#[cfg(advanced_particles)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.advanced.cinematic-particles","name":"电影级三维粒子","category":"粒子","version":"1.0.0","author":"效果工坊","description":"可关键帧驱动的三维发射粒子效果，支持连续发射、生命周期、重力、风力、湍流、透视、尺寸变化和颜色渐变。适合火花、尘埃、雪花、魔法光点、烟尘粒子和电影氛围叠加。","params":[{"id":"emitter_x","name":"发射器横向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"emitter_y","name":"发射器纵向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"rate","name":"每秒发射数量","type":"slider","default":180,"min":1,"max":500,"decimals":0},{"id":"lifetime","name":"粒子生命周期","type":"slider","default":2.4,"min":0.1,"max":6,"decimals":2},{"id":"speed","name":"初始速度","type":"slider","default":220,"min":0,"max":1200,"decimals":1},{"id":"angle","name":"发射方向","type":"angle","default":270},{"id":"spread","name":"方向扩散范围","type":"slider","default":60,"min":0,"max":360,"decimals":1},{"id":"gravity","name":"重力加速度","type":"slider","default":90,"min":-2000,"max":2000,"decimals":1},{"id":"wind","name":"水平风力","type":"slider","default":0,"min":-1000,"max":1000,"decimals":1},{"id":"turbulence","name":"湍流幅度","type":"slider","default":18,"min":0,"max":800,"decimals":1},{"id":"size","name":"粒子基础尺寸","type":"slider","default":5,"min":1,"max":60,"decimals":1},{"id":"size_variation","name":"尺寸随机变化","type":"slider","default":0.6,"min":0,"max":1,"decimals":3},{"id":"opacity","name":"整体不透明度","type":"slider","default":0.85,"min":0,"max":1,"decimals":3},{"id":"fade","name":"生命周期淡出","type":"slider","default":0.55,"min":0,"max":1,"decimals":3},{"id":"perspective","name":"三维透视深度","type":"slider","default":0.45,"min":0,"max":2,"decimals":3},{"id":"start_color","name":"粒子起始颜色","type":"color","default":[1,0.7,0.25,1]},{"id":"end_color","name":"粒子结束颜色","type":"color","default":[0.25,0.65,1,0]},{"id":"seed","name":"随机种子","type":"slider","default":17,"min":0,"max":10000,"decimals":0},{"id":"style","name":"粒子外观","type":"popup","default":0,"options":["柔和光点","实心圆粒","方形粒子"]}]}"#;


#[cfg(advanced_ne_deep_glow)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.necompat.deep-glow","name":"深度柔光","category":"光效","version":"1.0.0","author":"效果工坊","description":"独立实现的高光扩散与柔和辉光效果，可调整阈值、扩散范围和光晕强度。","params":[{"id":"threshold","name":"高光阈值","type":"slider","default":0.55,"min":0,"max":2,"decimals":3},{"id":"gain","name":"光晕增益","type":"slider","default":1.2,"min":0,"max":5,"decimals":2},{"id":"radius","name":"扩散半径","type":"slider","default":12,"min":1,"max":96,"decimals":1},{"id":"softness","name":"阈值柔化","type":"slider","default":0.3,"min":0.01,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_ne_radial_rays)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.necompat.radial-rays","name":"径向光束","category":"光效","version":"1.0.0","author":"效果工坊","description":"围绕可定位中心生成逐渐衰减的放射光束，可调光束数量、长度、相位与亮度。","params":[{"id":"center_x","name":"中心横向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"center_y","name":"中心纵向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"rays","name":"光束数量","type":"slider","default":24,"min":4,"max":128,"decimals":0},{"id":"length","name":"光束长度","type":"slider","default":0.9,"min":0.1,"max":2,"decimals":2},{"id":"intensity","name":"光束亮度","type":"slider","default":1.5,"min":0,"max":5,"decimals":2},{"id":"phase","name":"光束旋转","type":"angle","default":0},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_ne_linear_streaks)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.necompat.linear-streaks","name":"线性光斑拖尾","category":"光效","version":"1.0.0","author":"效果工坊","description":"沿指定方向采样高光并形成线性拖尾，适合镜头光线和高光拉丝。","params":[{"id":"angle","name":"拖尾方向","type":"angle","default":0},{"id":"length","name":"拖尾长度","type":"slider","default":28,"min":1,"max":160,"decimals":1},{"id":"threshold","name":"高光阈值","type":"slider","default":0.6,"min":0,"max":2,"decimals":3},{"id":"strength","name":"拖尾强度","type":"slider","default":1.2,"min":0,"max":5,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_ne_magic_sharp)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.necompat.magic-sharp","name":"边缘保真锐化","category":"模糊与锐化","version":"1.0.0","author":"效果工坊","description":"以邻域细节差值增强轮廓，同时通过阈值抑制平坦区域噪点。","params":[{"id":"radius","name":"细节半径","type":"slider","default":1.5,"min":0.5,"max":8,"decimals":2},{"id":"amount","name":"锐化强度","type":"slider","default":1.1,"min":0,"max":4,"decimals":2},{"id":"threshold","name":"细节阈值","type":"slider","default":0.025,"min":0,"max":0.5,"decimals":3},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_ne_gradient_ramp)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.necompat.gradient-ramp","name":"渐变映射与混合","category":"颜色校正","version":"1.2.0","author":"效果工坊","description":"可动画方向渐变，并提供九种混合模式，包含八位亮度比较的较亮颜色和较暗颜色；采用独立实现。","params":[{"id":"angle","name":"渐变方向","type":"angle","default":0},{"id":"start_color","name":"起始颜色","type":"color","default":[0.05,0.12,0.3,1]},{"id":"end_color","name":"结束颜色","type":"color","default":[1,0.55,0.12,1]},{"id":"mix","name":"混合强度","type":"slider","default":65,"min":0,"max":100,"decimals":1},{"id":"blend_mode","name":"混合模式","type":"popup","default":0,"options":["正常","正片叠底","滤色","叠加","变亮","变暗","线性减淡","较亮颜色（八位亮度）","较暗颜色（八位亮度）"]}]}"#;

#[cfg(advanced_ne_camera_shake)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.necompat.camera-shake","name":"时序镜头抖动","category":"扭曲","version":"1.1.0","author":"效果工坊","description":"基于图层时间生成可重复的水平、垂直位移和倾斜旋转抖动，可调幅度、频率、随机种子与方向。","params":[{"id":"amount","name":"抖动幅度","type":"slider","default":5,"min":0,"max":80,"decimals":1},{"id":"frequency","name":"抖动频率","type":"slider","default":8,"min":0.1,"max":40,"decimals":2},{"id":"seed","name":"随机种子","type":"slider","default":13,"min":0,"max":1000,"decimals":0},{"id":"angle","name":"主抖动方向","type":"angle","default":0},{"id":"tilt","name":"倾斜旋转幅度","type":"slider","default":2,"min":0,"max":15,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_ne_ripple)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.necompat.ripple","name":"径向波纹","category":"扭曲","version":"1.0.0","author":"效果工坊","description":"从指定中心向外传播正弦波形位移，支持波纹频率、振幅和动画速度。","params":[{"id":"center_x","name":"中心横向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"center_y","name":"中心纵向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"amplitude","name":"波纹振幅","type":"slider","default":8,"min":0,"max":80,"decimals":1},{"id":"frequency","name":"波纹密度","type":"slider","default":5,"min":0.1,"max":30,"decimals":2},{"id":"speed","name":"传播速度","type":"slider","default":1.2,"min":-8,"max":8,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;



#[cfg(advanced_gpuimage_cga)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.cga-colorspace","name":"CGA 色彩空间","category":"风格化","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"将画面映射到复古家用电脑色彩系统，支持多种调色板、颜色层级和有序抖动。","params":[{"id":"levels","name":"色彩层级","type":"slider","default":5,"min":2,"max":8,"decimals":0},{"id":"palette","name":"复古调色板","type":"popup","default":0,"options":["RGBI 16 色","青品红四色","琥珀单色","绿色单色","灰阶"]},{"id":"dither","name":"抖动强度","type":"slider","default":0.18,"min":0,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_gpuimage_false_color)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.false-color","name":"伪彩映射","category":"颜色校正","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"根据亮度把画面映射到阴影、中间调和高光三段颜色，适合热成像与风格化分级。","params":[{"id":"shadow_color","name":"阴影颜色","type":"color","default":[0.05,0.02,0.35,1]},{"id":"mid_color","name":"中间调颜色","type":"color","default":[0.95,0.18,0.08,1]},{"id":"highlight_color","name":"高光颜色","type":"color","default":[1,0.92,0.48,1]},{"id":"split","name":"中间调位置","type":"slider","default":0.5,"min":0.05,"max":0.95,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_gpuimage_glass_sphere)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.glass-sphere","name":"玻璃球面","category":"扭曲","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"在指定位置生成带折射和高光的玻璃球形透镜。","params":[{"id":"center_x","name":"中心横向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"center_y","name":"中心纵向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"radius","name":"球体半径","type":"slider","default":0.32,"min":0.05,"max":0.8,"decimals":3},{"id":"refraction","name":"折射强度","type":"slider","default":0.35,"min":0,"max":1.5,"decimals":2},{"id":"highlight","name":"镜面高光","type":"slider","default":0.45,"min":0,"max":1,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_gpuimage_kuwahara)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.kuwahara","name":"Kuwahara 油画滤镜","category":"风格化","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"选择局部方形区域中方差最小的象限颜色均值，形成保留边缘的绘画质感。","params":[{"id":"radius","name":"笔触半径","type":"slider","default":2,"min":1,"max":3,"decimals":0},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_gpuimage_adaptive_threshold)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.adaptive-threshold","name":"局部自适应阈值","category":"绘制与边缘","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"根据周围局部亮度自动调整黑白分界，适合扫描线稿和高反差图形。","params":[{"id":"radius","name":"局部采样半径","type":"slider","default":2,"min":1,"max":6,"decimals":0},{"id":"threshold","name":"阈值偏移","type":"slider","default":0.04,"min":-0.4,"max":0.4,"decimals":3},{"id":"softness","name":"边缘柔和度","type":"slider","default":0.04,"min":0.001,"max":0.3,"decimals":3},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_gpuimage_lbp)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.local-binary-pattern","name":"局部二值纹理","category":"绘制与边缘","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"比较中心像素与八邻域，生成局部纹理编码，可显示编码图或轮廓纹理。","params":[{"id":"radius","name":"采样半径","type":"slider","default":1,"min":1,"max":8,"decimals":1},{"id":"threshold","name":"比较阈值","type":"slider","default":0,"min":0,"max":0.3,"decimals":3},{"id":"view","name":"显示方式","type":"popup","default":0,"options":["灰度编码","黑白纹理","彩色分区"]},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_gpuimage_polka_dot)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.polka-dot","name":"波点网屏","category":"风格化","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"将画面转换为按亮度变化大小的规则圆点网屏，可调整网格密度、角度和对比度。","params":[{"id":"cell_size","name":"网格间距","type":"slider","default":12,"min":3,"max":64,"decimals":0},{"id":"dot_scale","name":"圆点大小","type":"slider","default":0.9,"min":0.1,"max":1,"decimals":2},{"id":"angle","name":"网格角度","type":"angle","default":0},{"id":"contrast","name":"点阵对比度","type":"slider","default":1.2,"min":0.2,"max":3,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_gpuimage_perlin)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.perlin-noise","name":"程序化云雾纹理","category":"纹理生成","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"生成多层平滑随机噪声，可用两种颜色控制云雾、石纹和抽象纹理。","params":[{"id":"scale","name":"纹理尺度","type":"slider","default":5,"min":1,"max":32,"decimals":1},{"id":"octaves","name":"细节层数","type":"popup","default":3,"options":["1 层","2 层","3 层","4 层","5 层"]},{"id":"seed","name":"随机种子","type":"slider","default":23,"min":0,"max":1000,"decimals":0},{"id":"amount","name":"纹理强度","type":"slider","default":0.55,"min":0,"max":1,"decimals":2},{"id":"low_color","name":"暗部颜色","type":"color","default":[0.04,0.08,0.18,1]},{"id":"high_color","name":"亮部颜色","type":"color","default":[0.9,0.72,0.46,1]},{"id":"mix","name":"混合强度","type":"slider","default":65,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_gpuimage_threshold_sketch)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.threshold-sketch","name":"阈值素描","category":"绘制与边缘","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"通过亮度梯度提取边缘并转换为黑白素描线稿，可调整阈值、线条强度和反相。","params":[{"id":"threshold","name":"边缘阈值","type":"slider","default":0.12,"min":0.001,"max":1,"decimals":3},{"id":"strength","name":"线条强度","type":"slider","default":1.4,"min":0.1,"max":4,"decimals":2},{"id":"invert","name":"反相线稿","type":"checkbox","default":false},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_gpuimage_tilt_shift)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.tilt-shift","name":"移轴景深","category":"模糊与锐化","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"保留横向焦平面清晰度，并对上下区域施加渐变模糊和色彩增强。","params":[{"id":"focus_y","name":"焦平面位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"band","name":"清晰带宽","type":"slider","default":0.25,"min":0.02,"max":0.8,"decimals":2},{"id":"softness","name":"过渡柔和度","type":"slider","default":0.25,"min":0.01,"max":0.8,"decimals":2},{"id":"blur_radius","name":"模糊半径","type":"slider","default":10,"min":1,"max":40,"decimals":1},{"id":"saturation","name":"饱和增强","type":"slider","default":1.2,"min":0,"max":2,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_gpuimage_haze)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.haze","name":"大气消雾","category":"颜色校正","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"模拟大气散射造成的远景泛白，可调整雾化程度、亮度坡度和雾气颜色。","params":[{"id":"distance","name":"雾化强度","type":"slider","default":0.35,"min":0,"max":1.5,"decimals":2},{"id":"slope","name":"远景衰减","type":"slider","default":0.8,"min":0.1,"max":3,"decimals":2},{"id":"haze_color","name":"雾气颜色","type":"color","default":[0.78,0.84,0.9,1]},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;

#[cfg(advanced_gpuimage_sphere_refraction)]
const MANIFEST: &str = r#"{"api":1,"id":"org.effectcraft.gpuimage.sphere-refraction","name":"球面折射","category":"扭曲","version":"1.0.0","author":"GPUImage contributors / Ae 移植","description":"将画面映射到球面透镜，模拟放大、偏移和边缘折射。","params":[{"id":"center_x","name":"中心横向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"center_y","name":"中心纵向位置","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"radius","name":"透镜半径","type":"slider","default":0.34,"min":0.05,"max":0.8,"decimals":3},{"id":"refraction","name":"折射强度","type":"slider","default":0.42,"min":0,"max":1.8,"decimals":2},{"id":"edge","name":"边缘柔化","type":"slider","default":0.18,"min":0,"max":0.6,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":100,"min":0,"max":100,"decimals":1}]}"#;


thread_local! { static BUF: RefCell<Vec<u64>> = const { RefCell::new(Vec::new()) }; }

#[unsafe(no_mangle)]
pub extern "C" fn ec_api_version() -> i32 { 1 }
#[unsafe(no_mangle)]
pub extern "C" fn ec_manifest_ptr() -> i32 { MANIFEST.as_ptr() as i32 }
#[unsafe(no_mangle)]
pub extern "C" fn ec_manifest_len() -> i32 { MANIFEST.len() as i32 }
#[unsafe(no_mangle)]
pub extern "C" fn ec_alloc(bytes: i32) -> i32 {
    BUF.with(|cell| {
        let mut buffer = cell.borrow_mut();
        let words = (bytes.max(0) as usize).div_ceil(8);
        if buffer.len() < words { buffer.resize(words, 0); }
        buffer.as_mut_ptr() as i32
    })
}

fn sample(p: &[[f32;4]], w: usize, h: usize, x: f32, y: f32) -> [f32;4] {
    let x = if x.is_finite() { x.clamp(0.0, w.saturating_sub(1) as f32) } else { 0.0 };
    let y = if y.is_finite() { y.clamp(0.0, h.saturating_sub(1) as f32) } else { 0.0 };
    let x0=x.floor() as usize; let y0=y.floor() as usize;
    let x1=(x0+1).min(w-1); let y1=(y0+1).min(h-1);
    let tx=x-x0 as f32; let ty=y-y0 as f32;
    let a=p[y0*w+x0]; let b=p[y0*w+x1]; let c=p[y1*w+x0]; let d=p[y1*w+x1];
    let mut out=[0.0;4];
    for k in 0..4 { let top=a[k]+(b[k]-a[k])*tx; let bottom=c[k]+(d[k]-c[k])*tx; out[k]=top+(bottom-top)*ty; }
    out
}
fn luma(p: [f32;4]) -> f32 { p[0]*0.2126 + p[1]*0.7152 + p[2]*0.0722 }
fn hash(x: u32, y: u32, seed: u32) -> f32 {
    let mut n=x.wrapping_mul(0x9E3779B1) ^ y.wrapping_mul(0x85EBCA77) ^ seed.wrapping_mul(0xC2B2AE3D);
    n ^= n >> 16; n=n.wrapping_mul(0x7FEB352D); n ^= n >> 15; n=n.wrapping_mul(0x846CA68B); n ^= n >> 16;
    (n as f64 / u32::MAX as f64) as f32
}

#[cfg(advanced_vignette)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let cx=p[0].clamp(0.0,1.0) as f32*w as f32;
    let cy=p[1].clamp(0.0,1.0) as f32*h as f32;
    let radius=(p[2].clamp(0.05,1.5) as f32)*(w.min(h) as f32*0.72);
    let softness=p[3].clamp(0.001,1.0) as f32;
    let strength=p[4].clamp(0.0,1.0) as f32;
    let roundness=p[5].clamp(0.25,3.0) as f32;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let i=y*w+x; let dx=(x as f32-cx)/(w.min(h).max(1) as f32);
        let dy=(y as f32-cy)/(w.min(h).max(1) as f32)*roundness;
        let d=(dx*dx+dy*dy).sqrt()*(w.min(h) as f32)/radius.max(1.0);
        let t=((d-(1.0-softness))/softness).clamp(0.0,1.0);
        let smooth=t*t*(3.0-2.0*t);
        let factor=1.0-strength*smooth;
        for c in 0..3 { frame[i][c]=src[i][c]*factor; }
    }}
    0
}
#[cfg(advanced_chromatic)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let shift=p[0].clamp(0.0,48.0) as f32;
    let angle=(p[1] as f32).to_radians(); let fall=p[2].clamp(0.0,3.0) as f32; let mix=(p[3]/100.0).clamp(0.0,1.0) as f32;
    let ux=angle.cos(); let uy=angle.sin(); let cx=(w as f32-1.0)*0.5; let cy=(h as f32-1.0)*0.5;
    let diag=((w as f32).powi(2)+(h as f32).powi(2)).sqrt().max(1.0);
    for y in 0..h { for x in 0..w {
        let i=y*w+x; let nx=x as f32-cx; let ny=y as f32-cy;
        let radial=((nx*nx+ny*ny).sqrt()/diag*2.0).clamp(0.0,1.0).powf(fall.max(0.01));
        let d=shift*radial;
        let red=sample(&src,w,h,x as f32+ux*d,y as f32+uy*d);
        let blue=sample(&src,w,h,x as f32-ux*d,y as f32-uy*d);
        frame[i][0]=src[i][0]*(1.0-mix)+red[0]*mix;
        frame[i][2]=src[i][2]*(1.0-mix)+blue[2]*mix;
        frame[i][1]=src[i][1];
        frame[i][3]=src[i][3];
    }}
    0
}
#[cfg(advanced_kaleidoscope)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let segments=p[0].round().clamp(2.0,32.0) as f32;
    let rotation=(p[1] as f32).to_radians(); let zoom=p[2].clamp(0.2,3.0) as f32; let mix=(p[3]/100.0).clamp(0.0,1.0) as f32;
    let cx=(w as f32-1.0)*0.5; let cy=(h as f32-1.0)*0.5; let sector=std::f32::consts::TAU/segments;
    for y in 0..h { for x in 0..w {
        let i=y*w+x; let dx=(x as f32-cx)/zoom; let dy=(y as f32-cy)/zoom;
        let r=(dx*dx+dy*dy).sqrt(); let a=dy.atan2(dx)-rotation;
        let mut local=a.rem_euclid(sector); if local>sector*0.5 { local=sector-local; }
        let theta=local+rotation;
        let transformed=sample(&src,w,h,cx+r*theta.cos(),cy+r*theta.sin());
        for c in 0..3 { frame[i][c]=src[i][c]*(1.0-mix)+transformed[c]*mix; }
        frame[i][3]=src[i][3];
    }}
    0
}
#[cfg(advanced_grain)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64],time:f64)->i32 {
    let amount=p[0].clamp(0.0,0.8) as f32; let size=p[1].clamp(1.0,12.0) as usize;
    let seed=p[2].clamp(0.0,1000.0) as u32 ^ ((time.max(0.0)*24.0).floor() as u32);
    let color=p[3].clamp(0.0,1.0) as f32; let mix=(p[4]/100.0).clamp(0.0,1.0) as f32;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let i=y*w+x; let n=hash((x/size) as u32,(y/size) as u32,seed)*2.0-1.0;
        let r=hash((x/size) as u32+19,(y/size) as u32+31,seed^0x12345)*2.0-1.0;
        let g=hash((x/size) as u32+47,(y/size) as u32+11,seed^0x6789A)*2.0-1.0;
        let b=hash((x/size) as u32+73,(y/size) as u32+59,seed^0xABCDE)*2.0-1.0;
        let mono=n*amount; let noise=[mono*(1.0-color)+r*amount*color,mono*(1.0-color)+g*amount*color,mono*(1.0-color)+b*amount*color];
        for c in 0..3 { let changed=(src[i][c]+noise[c]).clamp(0.0,1.0); frame[i][c]=src[i][c]*(1.0-mix)+changed*mix; }
        frame[i][3]=src[i][3];
    }}
    0
}
#[cfg(advanced_pixelate)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let block=p[0].round().clamp(2.0,128.0) as usize; let mix=(p[1]/100.0).clamp(0.0,1.0) as f32;
    for y in 0..h { for x in 0..w {
        let sx=((x/block)*block+block/2).min(w-1); let sy=((y/block)*block+block/2).min(h-1);
        let transformed=src[sy*w+sx]; let i=y*w+x;
        for c in 0..3 { frame[i][c]=src[i][c]*(1.0-mix)+transformed[c]*mix; }
        frame[i][3]=src[i][3];
    }}
    0
}
#[cfg(advanced_edge)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec(); let strength=p[0].clamp(0.0,2.0) as f32; let threshold=p[1].clamp(0.0,1.0) as f32;
    let softness=p[2].clamp(0.0,1.0) as f32; let mix=(p[3]/100.0).clamp(0.0,1.0) as f32;
    for y in 0..h { for x in 0..w {
        let xm=x.saturating_sub(1); let xp=(x+1).min(w-1); let ym=y.saturating_sub(1); let yp=(y+1).min(h-1);
        let gx=luma(src[ym*w+xp])+2.0*luma(src[y*w+xp])+luma(src[yp*w+xp])-luma(src[ym*w+xm])-2.0*luma(src[y*w+xm])-luma(src[yp*w+xm]);
        let gy=luma(src[yp*w+xm])+2.0*luma(src[yp*w+x])+luma(src[yp*w+xp])-luma(src[ym*w+xm])-2.0*luma(src[ym*w+x])-luma(src[ym*w+xp]);
        let edge=(gx*gx+gy*gy).sqrt(); let t=((edge-threshold)/(softness+0.001)).clamp(0.0,1.0);
        let ink=(t*strength).clamp(0.0,1.0); let i=y*w+x;
        for c in 0..3 { let changed=src[i][c]*(1.0-ink); frame[i][c]=src[i][c]*(1.0-mix)+changed*mix; }
        frame[i][3]=src[i][3];
    }}
    0
}
#[cfg(advanced_scanlines)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64],time:f64)->i32 {
    let density=p[0].clamp(0.02,2.0) as f32; let strength=p[1].clamp(0.0,0.9) as f32;
    let speed=p[2].clamp(-8.0,8.0) as f32; let phase=p[3] as f32; let mix=(p[4]/100.0).clamp(0.0,1.0) as f32;
    let src=frame.to_vec();
    for y in 0..h {
        let wave=(0.5+0.5*((y as f32*density*std::f32::consts::TAU+phase+time as f32*speed).cos())).powf(2.0);
        let factor=1.0-strength*wave;
        for x in 0..w { let i=y*w+x; for c in 0..3 { let changed=src[i][c]*factor; frame[i][c]=src[i][c]*(1.0-mix)+changed*mix; } frame[i][3]=src[i][3]; }
    }
    0
}
#[cfg(advanced_glitch)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64],time:f64)->i32 {
    let amount=p[0].clamp(0.0,120.0) as i32; let slices=p[1].round().clamp(1.0,120.0) as usize;
    let seed=p[2].clamp(0.0,1000.0) as u32; let speed=p[3].clamp(0.0,30.0) as f64;
    let mix=(p[4]/100.0).clamp(0.0,1.0) as f32; let src=frame.to_vec(); let frame_id=(time.max(0.0)*speed).floor() as u32; let band=(h/slices).max(1);
    for y in 0..h {
        let slice=(y/band) as u32; let n=hash(slice,frame_id,seed);
        let offset=((n*2.0-1.0)*amount as f32).round() as isize;
        for x in 0..w {
            let sx=(x as isize+offset).rem_euclid(w as isize) as usize; let i=y*w+x; let transformed=src[y*w+sx];
            for c in 0..3 { frame[i][c]=src[i][c]*(1.0-mix)+transformed[c]*mix; }
            frame[i][3]=src[i][3];
        }
    }
    0
}
fn rotate3(v:[f32;3], ax:f32, ay:f32, az:f32)->[f32;3] {
    let (sx,cx)=ax.sin_cos(); let (sy,cy)=ay.sin_cos(); let (sz,cz)=az.sin_cos();
    let x1=v[0]; let y1=v[1]*cx-v[2]*sx; let z1=v[1]*sx+v[2]*cx;
    let x2=x1*cy+z1*sy; let y2=y1; let z2=-x1*sy+z1*cy;
    [x2*cz-y2*sz,x2*sz+y2*cz,z2]
}
fn shade(rgb:[f32;4],normal:[f32;3],light_angle:f32,ambient:f32)->[f32;4] {
    let a=light_angle.to_radians();
    let light=[a.cos()*0.45,0.72,a.sin()*0.45];
    let len=(light[0]*light[0]+light[1]*light[1]+light[2]*light[2]).sqrt().max(1e-5);
    let dot=(normal[0]*light[0]/len+normal[1]*light[1]/len+normal[2]*light[2]/len).max(0.0);
    let factor=(ambient.clamp(0.0,1.0)+(1.0-ambient.clamp(0.0,1.0))*dot).clamp(0.0,1.5);
    [rgb[0]*factor,rgb[1]*factor,rgb[2]*factor,rgb[3]]
}
fn object_ray(x:usize,y:usize,w:usize,h:usize,focal:f32)->([f32;3],[f32;3]) {
    let aspect=w as f32/h.max(1) as f32;
    let sx=(((x as f32+0.5)/w as f32)*2.0-1.0)*aspect/focal.max(0.1);
    let sy=(1.0-((y as f32+0.5)/h as f32)*2.0)/focal.max(0.1);
    let d=[sx,sy,1.0]; let len=(d[0]*d[0]+d[1]*d[1]+d[2]*d[2]).sqrt();
    ([0.0,0.0,-4.0],[d[0]/len,d[1]/len,d[2]/len])
}

#[cfg(advanced_particles)]
fn render_particles(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64],time:f64)->i32 {
    if !time.is_finite() || w==0 || h==0 { return 1; }
    let emitter_x=p[0].clamp(0.0,1.0) as f32*w as f32;
    let emitter_y=p[1].clamp(0.0,1.0) as f32*h as f32;
    let rate=p[2].clamp(1.0,500.0) as f64;
    let life=p[3].clamp(0.1,6.0) as f64;
    let speed=p[4].clamp(0.0,1200.0) as f32;
    let base_angle=(p[5] as f32).to_radians();
    let spread=(p[6].clamp(0.0,360.0) as f32).to_radians();
    let gravity=p[7].clamp(-2000.0,2000.0) as f32;
    let wind=p[8].clamp(-1000.0,1000.0) as f32;
    let turbulence=p[9].clamp(0.0,800.0) as f32;
    let base_size=p[10].clamp(1.0,60.0) as f32;
    let variation=p[11].clamp(0.0,1.0) as f32;
    let opacity=p[12].clamp(0.0,1.0) as f32;
    let fade=p[13].clamp(0.0,1.0) as f32;
    let perspective=p[14].clamp(0.0,2.0) as f32;
    let start=[p[15].clamp(0.0,1.0) as f32,p[16].clamp(0.0,1.0) as f32,p[17].clamp(0.0,1.0) as f32,p[18].clamp(0.0,1.0) as f32];
    let end=[p[19].clamp(0.0,1.0) as f32,p[20].clamp(0.0,1.0) as f32,p[21].clamp(0.0,1.0) as f32,p[22].clamp(0.0,1.0) as f32];
    let seed=p[23].clamp(0.0,10000.0) as u32;
    let style=p[24].round().clamp(0.0,2.0) as u32;
    let frame_no=(time.max(0.0)*rate).floor() as i64;
    let particle_count=(rate*life).ceil().clamp(1.0,3000.0) as i64;
    let first=frame_no.saturating_sub(particle_count).max(0);
    let tau=std::f32::consts::TAU;
    for id in first..=frame_no {
        let birth=id as f64/rate;
        let age=(time-birth).max(0.0);
        if age>=life { continue; }
        let r1=hash(id as u32,seed,seed^0xA53A9E37);
        let r2=hash(id as u32,seed^0x71,seed^0x2C1B3C6D);
        let r3=hash(id as u32,seed^0xA7,seed^0x9E3779B9);
        let phase=hash(id as u32,seed^0x31,seed^0x85EBCA6B)*tau;
        let angle=base_angle+(r1-0.5)*spread;
        let velocity=speed*(0.55+r2*0.9);
        let a=age as f32;
        let depth=0.25+r3*1.75;
        let scale=1.0/(1.0+perspective*depth*0.45);
        let wobble=(a*4.2+phase).sin()*turbulence*0.22*a;
        let wobble_y=(a*3.1+phase*1.7).cos()*turbulence*0.17*a;
        let x=emitter_x+angle.cos()*velocity*a+0.5*wind*a*a+wobble;
        let y=emitter_y+angle.sin()*velocity*a+0.5*gravity*a*a+wobble_y;
        if !x.is_finite() || !y.is_finite() { continue; }
        let t=(age/life) as f32;
        let size_random=1.0-variation*0.55+variation*r3*1.1;
        let radius=(base_size*size_random*scale*(1.0-0.22*t)).clamp(0.7,42.0);
        let fade_in=(a/0.08).clamp(0.0,1.0);
        let fade_out=(1.0-t*fade).clamp(0.0,1.0);
        let alpha=opacity*fade_in*fade_out;
        if alpha<=0.001 { continue; }
        let color=[
            start[0]+(end[0]-start[0])*t,
            start[1]+(end[1]-start[1])*t,
            start[2]+(end[2]-start[2])*t,
            (start[3]+(end[3]-start[3])*t)*alpha,
        ];
        let x0=(x-radius*2.0).floor().max(0.0) as usize;
        let x1=(x+radius*2.0).ceil().min((w-1) as f32) as usize;
        let y0=(y-radius*2.0).floor().max(0.0) as usize;
        let y1=(y+radius*2.0).ceil().min((h-1) as f32) as usize;
        if x0>x1 || y0>y1 { continue; }
        for py in y0..=y1 {
            for px in x0..=x1 {
                let dx=(px as f32+0.5-x)/radius;
                let dy=(py as f32+0.5-y)/radius;
                let d2=dx*dx+dy*dy;
                let coverage=match style {
                    2 => if dx.abs()<=1.0 && dy.abs()<=1.0 {1.0} else {0.0},
                    1 => if d2<=1.0 { (1.0-d2*0.35).clamp(0.0,1.0) } else {0.0},
                    _ => (-d2*2.8).exp().clamp(0.0,1.0),
                };
                let a=(color[3]*coverage).clamp(0.0,1.0);
                if a<=0.001 { continue; }
                let pixel=&mut frame[py*w+px];
                for c in 0..3 { pixel[c]=pixel[c]*(1.0-a)+color[c]*a; }
                pixel[3]=pixel[3]+a*(1.0-pixel[3]);
            }
        }
    }
    0
}

#[cfg(advanced_cube3d)]
fn render_cube(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let ax=-(p[0] as f32).to_radians(); let ay=-(p[1] as f32).to_radians(); let az=-(p[2] as f32).to_radians();
    let scale=p[3].clamp(0.3,1.8) as f32; let focal=0.7+p[4].clamp(0.1,1.5) as f32*1.1;
    let light=p[5] as f32; let ambient=p[6] as f32; let mix=(p[7]/100.0) as f32;
    for i in 0..frame.len() { for c in 0..4 { frame[i][c]=src[i][c]*(1.0-mix); } }
    for y in 0..h { for x in 0..w {
        let (o,d)=object_ray(x,y,w,h,focal);
        let o=rotate3(o,ax,ay,az); let d=rotate3(d,ax,ay,az);
        let o=[o[0]/scale,o[1]/scale,o[2]/scale]; let d=[d[0]/scale,d[1]/scale,d[2]/scale];
        let mut near=0.0_f32; let mut far=f32::INFINITY; let mut near_axis=0usize; let mut near_sign=1.0_f32;
        let mut valid=true;
        for axis in 0..3 {
            if d[axis].abs()<1e-6 { if o[axis] < -1.0 || o[axis]>1.0 { valid=false; break; } }
            else {
                let t1=(-1.0-o[axis])/d[axis]; let t2=(1.0-o[axis])/d[axis];
                let (lo,hi,sign)=if t1<t2 {(t1,t2,-1.0)} else {(t2,t1,1.0)};
                if lo>near {near=lo;near_axis=axis;near_sign=sign;}
                far=far.min(hi);
            }
        }
        if !valid || far<near || far<=0.0 { continue; }
        let t=if near>0.0 {near} else {far};
        let hit=[o[0]+d[0]*t,o[1]+d[1]*t,o[2]+d[2]*t];
        let mut n=[0.0_f32;3]; n[near_axis]=near_sign;
        if near<=0.0 { let axis=(0..3).max_by(|a,b| hit[*a].abs().total_cmp(&hit[*b].abs())).unwrap_or(2); n=[0.0;3]; n[axis]=hit[axis].signum(); }
        let (u,v)=match near_axis {
            0 => (if n[0]>0.0 {(1.0-hit[2])*0.5} else {(hit[2]+1.0)*0.5},(1.0-hit[1])*0.5),
            1 => ((hit[0]+1.0)*0.5,if n[1]>0.0 {(hit[2]+1.0)*0.5} else {(1.0-hit[2])*0.5}),
            _ => (if n[2]>0.0 {(hit[0]+1.0)*0.5} else {(1.0-hit[0])*0.5},(1.0-hit[1])*0.5),
        };
        let tex=sample(&src,w,h,u.clamp(0.0,1.0)*(w-1) as f32,v.clamp(0.0,1.0)*(h-1) as f32);
        let world_n=rotate3(n,-ax,-ay,-az);
        let shaded=shade(tex,world_n,light,ambient); let i=y*w+x;
        for c in 0..4 { frame[i][c]=src[i][c]*(1.0-mix)+shaded[c]*mix; }
    }}
    0
}
#[cfg(advanced_sphere3d)]
fn render_sphere(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let ax=-(p[0] as f32).to_radians(); let ay=-(p[1] as f32).to_radians(); let az=-(p[2] as f32).to_radians();
    let scale=p[3].clamp(0.3,1.8) as f32; let focal=0.7+p[4].clamp(0.1,1.5) as f32*1.1;
    let light=p[5] as f32; let ambient=p[6] as f32; let mix=(p[7]/100.0) as f32;
    for i in 0..frame.len() { for c in 0..4 { frame[i][c]=src[i][c]*(1.0-mix); } }
    for y in 0..h { for x in 0..w {
        let (o,d)=object_ray(x,y,w,h,focal);
        let o=rotate3(o,ax,ay,az); let d=rotate3(d,ax,ay,az);
        let o=[o[0]/scale,o[1]/scale,o[2]/scale]; let d=[d[0]/scale,d[1]/scale,d[2]/scale];
        let b=2.0*(o[0]*d[0]+o[1]*d[1]+o[2]*d[2]); let c=o[0]*o[0]+o[1]*o[1]+o[2]*o[2]-1.0;
        let disc=b*b-4.0*c; if disc<0.0 {continue;}
        let t=(-b-disc.sqrt())*0.5; if t<=0.0 {continue;}
        let hit=[o[0]+d[0]*t,o[1]+d[1]*t,o[2]+d[2]*t];
        let len=(hit[0]*hit[0]+hit[1]*hit[1]+hit[2]*hit[2]).sqrt().max(1e-5);
        let n=[hit[0]/len,hit[1]/len,hit[2]/len];
        let u=n[2].atan2(n[0])/std::f32::consts::TAU+0.5; let v=n[1].clamp(-1.0,1.0).acos()/std::f32::consts::PI;
        let tex=sample(&src,w,h,u*(w-1) as f32,v*(h-1) as f32);
        let shaded=shade(tex,rotate3(n,-ax,-ay,-az),light,ambient); let i=y*w+x;
        for c in 0..4 { frame[i][c]=src[i][c]*(1.0-mix)+shaded[c]*mix; }
    }}
    0
}
#[cfg(advanced_cylinder3d)]
fn render_cylinder(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let ax=-(p[0] as f32).to_radians(); let ay=-(p[1] as f32).to_radians(); let az=-(p[2] as f32).to_radians();
    let scale=p[3].clamp(0.3,1.8) as f32; let focal=0.7+p[4].clamp(0.1,1.5) as f32*1.1;
    let light=p[5] as f32; let ambient=p[6] as f32; let mix=(p[7]/100.0) as f32; let radius=0.78_f32;
    for y in 0..h { for x in 0..w {
        let (o,d)=object_ray(x,y,w,h,focal);
        let o=rotate3(o,ax,ay,az); let d=rotate3(d,ax,ay,az);
        let o=[o[0]/scale,o[1]/scale,o[2]/scale]; let d=[d[0]/scale,d[1]/scale,d[2]/scale];
        let aa=d[0]*d[0]+d[2]*d[2]; let bb=2.0*(o[0]*d[0]+o[2]*d[2]); let cc=o[0]*o[0]+o[2]*o[2]-radius*radius;
        let mut best=f32::INFINITY; let mut normal=[0.0_f32;3]; let mut cap=false;
        let disc=bb*bb-4.0*aa*cc;
        if aa>1e-6 && disc>=0.0 {
            for t in [(-bb-disc.sqrt())/(2.0*aa),(-bb+disc.sqrt())/(2.0*aa)] {
                let yy=o[1]+d[1]*t;
                if t>0.0 && t<best && yy>=-1.0 && yy<=1.0 { best=t; let hx=o[0]+d[0]*t; let hz=o[2]+d[2]*t; let l=(hx*hx+hz*hz).sqrt().max(1e-5); normal=[hx/l,0.0,hz/l]; cap=false; }
            }
        }
        if d[1].abs()>1e-6 {
            for sign in [-1.0_f32,1.0] {
                let t=(sign-o[1])/d[1]; let hx=o[0]+d[0]*t; let hz=o[2]+d[2]*t;
                if t>0.0 && t<best && hx*hx+hz*hz<=radius*radius { best=t; normal=[0.0,sign,0.0]; cap=true; }
            }
        }
        if !best.is_finite() {continue;}
        let hit=[o[0]+d[0]*best,o[1]+d[1]*best,o[2]+d[2]*best];
        let (u,v)=if cap { ((hit[0]/radius+1.0)*0.5,(hit[2]/radius+1.0)*0.5) }
                   else { (hit[2].atan2(hit[0])/std::f32::consts::TAU+0.5,(hit[1]+1.0)*0.5) };
        let tex=sample(&src,w,h,u.clamp(0.0,1.0)*(w-1) as f32,v.clamp(0.0,1.0)*(h-1) as f32);
        let shaded=shade(tex,rotate3(normal,-ax,-ay,-az),light,ambient); let i=y*w+x;
        for c in 0..4 { frame[i][c]=src[i][c]*(1.0-mix)+shaded[c]*mix; }
    }}
    0
}



#[cfg(advanced_ne_deep_glow)]
fn render_ne_deep_glow(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let threshold=p[0].clamp(0.0,2.0) as f32;
    let gain=p[1].clamp(0.0,5.0) as f32;
    let radius=p[2].clamp(1.0,96.0) as f32;
    let softness=p[3].clamp(0.01,1.0) as f32;
    let mix=(p[4].clamp(0.0,100.0)/100.0) as f32;
    let taps=[(-1.0_f32,0.0_f32),(1.0,0.0),(0.0,-1.0),(0.0,1.0),
              (-0.707,-0.707),(0.707,-0.707),(-0.707,0.707),(0.707,0.707)];
    for y in 0..h { for x in 0..w {
        let mut glow=[0.0_f32;3];
        for (dx,dy) in taps {
            let q=sample(&src,w,h,x as f32+dx*radius,y as f32+dy*radius);
            let mask=((luma(q)-threshold)/softness).clamp(0.0,1.0);
            for c in 0..3 { glow[c]+=q[c]*mask*0.125; }
        }
        let i=y*w+x;
        for c in 0..3 { frame[i][c]=(src[i][c]+glow[c]*gain*mix).clamp(0.0,16.0); }
        frame[i][3]=src[i][3];
    }}
    0
}

#[cfg(advanced_ne_radial_rays)]
fn render_ne_radial_rays(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let cx=p[0].clamp(0.0,1.0) as f32*(w.saturating_sub(1)) as f32;
    let cy=p[1].clamp(0.0,1.0) as f32*(h.saturating_sub(1)) as f32;
    let rays=p[2].clamp(4.0,128.0) as f32;
    let length=p[3].clamp(0.1,2.0) as f32;
    let intensity=p[4].clamp(0.0,5.0) as f32;
    let phase=(p[5] as f32).to_radians();
    let mix=(p[6].clamp(0.0,100.0)/100.0) as f32;
    let scale=w.min(h).max(1) as f32;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let dx=x as f32-cx; let dy=y as f32-cy;
        let r=(dx*dx+dy*dy).sqrt()/scale;
        let theta=dy.atan2(dx);
        let spoke=(0.5+0.5*(theta*rays+phase).cos()).powf(10.0);
        let fade=(1.0-r/length).clamp(0.0,1.0);
        let source=(luma(src[y*w+x])-0.18).max(0.0)+0.025;
        let add=spoke*fade*source*intensity*mix;
        let i=y*w+x;
        for c in 0..3 { frame[i][c]=(src[i][c]+add).clamp(0.0,16.0); }
        frame[i][3]=src[i][3];
    }}
    0
}

#[cfg(advanced_ne_linear_streaks)]
fn render_ne_linear_streaks(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let angle=(p[0] as f32).to_radians();
    let length=p[1].clamp(1.0,160.0) as f32;
    let threshold=p[2].clamp(0.0,2.0) as f32;
    let strength=p[3].clamp(0.0,5.0) as f32;
    let mix=(p[4].clamp(0.0,100.0)/100.0) as f32;
    let vx=angle.cos(); let vy=angle.sin();
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let mut streak=[0.0_f32;3]; let mut total=0.0_f32;
        for tap in -4..=4 {
            let t=tap as f32/4.0;
            let q=sample(&src,w,h,x as f32+vx*length*t,y as f32+vy*length*t);
            let bright=(luma(q)-threshold).max(0.0);
            let weight=(-0.16*(tap*tap) as f32).exp();
            for c in 0..3 { streak[c]+=q[c]*bright*weight; }
            total+=weight;
        }
        let i=y*w+x;
        for c in 0..3 { frame[i][c]=(src[i][c]+streak[c]/total.max(1e-4)*strength*mix).clamp(0.0,16.0); }
        frame[i][3]=src[i][3];
    }}
    0
}

#[cfg(advanced_ne_magic_sharp)]
fn render_ne_magic_sharp(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    // Clean-room, per-channel bilateral detail enhancement. Range weights prevent
    // samples across strong edges from washing the edge into the blur estimate.
    let src=frame.to_vec();
    let radius=p[0].clamp(0.5,8.0) as f32;
    let amount=p[1].clamp(0.0,4.0) as f32;
    let threshold=p[2].clamp(0.0,0.5) as f32;
    let mix=(p[3].clamp(0.0,100.0)/100.0) as f32;
    let sigma=(threshold*2.5+0.025).max(0.035);
    let taps=[(-1.0_f32,-1.0_f32),(0.0,-1.0),(1.0,-1.0),
              (-1.0,0.0),(1.0,0.0),
              (-1.0,1.0),(0.0,1.0),(1.0,1.0)];
    for y in 0..h { for x in 0..w {
        let center=src[y*w+x];
        for ch in 0..3 {
            let mut weighted=0.0_f32;
            let mut total=0.0_f32;
            for (dx,dy) in taps {
                let ox=dx*radius;
                let oy=dy*radius;
                let q=sample(&src,w,h,x as f32+ox,y as f32+oy);
                let delta=q[ch]-center[ch];
                let range=(-0.5*(delta/sigma).powi(2)).exp();
                let spatial=(-0.125*(dx*dx+dy*dy)).exp();
                let weight=range*spatial;
                weighted+=q[ch]*weight;
                total+=weight;
            }
            let bilateral=weighted/total.max(1.0e-5);
            let detail=center[ch]-bilateral;
            let detail=detail.signum()*(detail.abs()-threshold).max(0.0);
            frame[y*w+x][ch]=(center[ch]+detail*amount*mix).clamp(0.0,16.0);
        }
        frame[y*w+x][3]=center[3];
    }}
    0
}

#[cfg(advanced_ne_gradient_ramp)]
fn render_ne_gradient_ramp(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let angle=(p[0] as f32).to_radians();
    let dx=angle.cos(); let dy=angle.sin();
    let start=[p[1] as f32,p[2] as f32,p[3] as f32,p[4] as f32];
    let end=[p[5] as f32,p[6] as f32,p[7] as f32,p[8] as f32];
    let mix=(p[9].clamp(0.0,100.0)/100.0) as f32;
    let blend_mode=p[10].clamp(0.0,8.0) as i32;
    let wm=w.saturating_sub(1).max(1) as f32;
    let hm=h.saturating_sub(1).max(1) as f32;
    for y in 0..h { for x in 0..w {
        let nx=x as f32/wm-0.5; let ny=y as f32/hm-0.5;
        let t=(0.5+dx*nx+dy*ny).clamp(0.0,1.0);
        let i=y*w+x;
        let original=frame[i];
        let ramp=[
            (start[0]+(end[0]-start[0])*t).clamp(0.0,1.0),
            (start[1]+(end[1]-start[1])*t).clamp(0.0,1.0),
            (start[2]+(end[2]-start[2])*t).clamp(0.0,1.0),
        ];
        // Match the eight-bit luma comparison used by common AE-style
        // Lighter Color / Darker Color blend semantics.
        let base_luma=((original[0].clamp(0.0,1.0)*0.299+
                        original[1].clamp(0.0,1.0)*0.587+
                        original[2].clamp(0.0,1.0)*0.114)*255.0).round() as i32;
        let ramp_luma=((ramp[0]*0.299+ramp[1]*0.587+ramp[2]*0.114)*255.0).round() as i32;
        for c in 0..3 {
            let base=original[c].clamp(0.0,1.0);
            let color=ramp[c];
            let blended=match blend_mode {
                1 => base*color,
                2 => 1.0-(1.0-base)*(1.0-color),
                3 => if base<=0.5 {2.0*base*color} else {1.0-2.0*(1.0-base)*(1.0-color)},
                4 => base.max(color),
                5 => base.min(color),
                6 => (base+color).min(1.0),
                7 => if ramp_luma>base_luma { color } else { base },
                8 => if ramp_luma<base_luma { color } else { base },
                _ => color,
            };
            frame[i][c]=(base*(1.0-mix)+blended*mix).clamp(0.0,16.0);
        }
        frame[i][3]=original[3];
    }}
    0
}

#[cfg(advanced_ne_camera_shake)]
fn render_ne_camera_shake(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64],time:f64)->i32 {
    let amount=p[0].clamp(0.0,80.0) as f32;
    let frequency=p[1].clamp(0.1,40.0) as f32;
    let seed=p[2] as f32;
    let angle=(p[3] as f32).to_radians();
    let tilt=(p[4].clamp(0.0,15.0) as f32).to_radians();
    let mix=(p[5].clamp(0.0,100.0)/100.0) as f32;
    let phase=time as f32*frequency*std::f32::consts::TAU+seed;
    let horizontal=amount*(phase.sin()*0.72+(phase*1.73+0.6).sin()*0.28);
    let vertical=amount*((phase*0.83+0.4).cos()*0.65+(phase*1.41+1.3).cos()*0.35);
    let dx=horizontal*angle.cos();
    let dy=vertical*angle.sin();
    let rotation=tilt*((phase*0.61+seed*0.3).sin()*0.7+(phase*1.29+0.4).sin()*0.3);
    let (sin_r,cos_r)=rotation.sin_cos();
    let cx=(w.saturating_sub(1)) as f32*0.5;
    let cy=(h.saturating_sub(1)) as f32*0.5;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let rx=x as f32-cx;
        let ry=y as f32-cy;
        let sx=cos_r*rx+sin_r*ry+cx-dx;
        let sy= -sin_r*rx+cos_r*ry+cy-dy;
        let moved=sample(&src,w,h,sx,sy);
        let i=y*w+x;
        for c in 0..4 { frame[i][c]=src[i][c]*(1.0-mix)+moved[c]*mix; }
    }}
    0
}

#[cfg(advanced_ne_ripple)]
fn render_ne_ripple(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64],time:f64)->i32 {
    let cx=p[0].clamp(0.0,1.0) as f32*(w.saturating_sub(1)) as f32;
    let cy=p[1].clamp(0.0,1.0) as f32*(h.saturating_sub(1)) as f32;
    let amplitude=p[2].clamp(0.0,80.0) as f32;
    let frequency=p[3].clamp(0.1,30.0) as f32;
    let speed=p[4].clamp(-8.0,8.0) as f32;
    let mix=(p[5].clamp(0.0,100.0)/100.0) as f32;
    let scale=w.min(h).max(1) as f32;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let dx=x as f32-cx; let dy=y as f32-cy;
        let distance=(dx*dx+dy*dy).sqrt();
        let phase=distance/scale*frequency*std::f32::consts::TAU-time as f32*speed*std::f32::consts::TAU;
        let envelope=(-distance/(scale*0.8)).exp();
        let offset=phase.sin()*amplitude*envelope;
        let inv=1.0/distance.max(1.0);
        let warped=sample(&src,w,h,x as f32+dx*inv*offset,y as f32+dy*inv*offset);
        let i=y*w+x;
        for c in 0..4 { frame[i][c]=src[i][c]*(1.0-mix)+warped[c]*mix; }
    }}
    0
}



#[cfg(advanced_gpuimage_cga)]
fn render_gpuimage_cga(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let levels=p[0].round().clamp(2.0,8.0) as u32;
    let palette=p[1].round().clamp(0.0,4.0) as usize;
    let dither=p[2].clamp(0.0,1.0) as f32;
    let mix=(p[3].clamp(0.0,100.0)/100.0) as f32;
    let rgb_i:[[f32;3];16]=[
        [0.0,0.0,0.0],[0.0,0.0,0.67],[0.0,0.67,0.0],[0.0,0.67,0.67],
        [0.67,0.0,0.0],[0.67,0.0,0.67],[0.67,0.33,0.0],[0.67,0.67,0.67],
        [0.33,0.33,0.33],[0.33,0.33,1.0],[0.33,1.0,0.33],[0.33,1.0,1.0],
        [1.0,0.33,0.33],[1.0,0.33,1.0],[1.0,1.0,0.33],[1.0,1.0,1.0],
    ];
    let four:[[f32;3];4]=[[0.0,0.0,0.0],[0.0,0.85,0.85],[0.85,0.0,0.85],[1.0,1.0,1.0]];
    let mut palette_colors:Vec<[f32;3]>=match palette {
        1=>four.to_vec(),
        2=>vec![[0.0,0.0,0.0],[0.65,0.25,0.0],[1.0,0.62,0.05],[1.0,0.9,0.35]],
        3=>vec![[0.0,0.0,0.0],[0.0,0.28,0.04],[0.1,0.68,0.12],[0.68,1.0,0.58]],
        4=>(0..16).map(|i|{let v=i as f32/15.0;[v,v,v]}).collect(),
        _=>rgb_i.to_vec(),
    };
    if palette_colors.is_empty(){palette_colors=rgb_i.to_vec();}
    let steps=((1u32<<levels)-1).max(1) as f32;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let i=y*w+x;
        let noise=(hash(x as u32,y as u32,19)-0.5)*dither/steps;
        let input=[(src[i][0]+noise).clamp(0.0,1.0),(src[i][1]+noise).clamp(0.0,1.0),(src[i][2]+noise).clamp(0.0,1.0)];
        let input=[(input[0]*steps).round()/steps,(input[1]*steps).round()/steps,(input[2]*steps).round()/steps];
        let mut best=palette_colors[0]; let mut best_d=f32::INFINITY;
        for color in &palette_colors {
            let d=(input[0]-color[0]).powi(2)*0.299+(input[1]-color[1]).powi(2)*0.587+(input[2]-color[2]).powi(2)*0.114;
            if d<best_d {best_d=d;best=*color;}
        }
        for c in 0..3 {frame[i][c]=src[i][c]*(1.0-mix)+best[c]*mix;}
        frame[i][3]=src[i][3];
    }}
    0
}

#[cfg(advanced_gpuimage_false_color)]
fn render_gpuimage_false_color(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let shadow=[p[0] as f32,p[1] as f32,p[2] as f32,p[3] as f32];
    let mid=[p[4] as f32,p[5] as f32,p[6] as f32,p[7] as f32];
    let high=[p[8] as f32,p[9] as f32,p[10] as f32,p[11] as f32];
    let split=p[12].clamp(0.05,0.95) as f32;
    let mix=(p[13].clamp(0.0,100.0)/100.0) as f32;
    for px in frame.iter_mut().take(w*h) {
        let y=luma(*px).clamp(0.0,1.0);
        let t=(y/split).clamp(0.0,1.0);
        let u=((y-split)/(1.0-split)).clamp(0.0,1.0);
        let color=if y<split {
            [shadow[0]+(mid[0]-shadow[0])*t,shadow[1]+(mid[1]-shadow[1])*t,shadow[2]+(mid[2]-shadow[2])*t]
        } else {
            [mid[0]+(high[0]-mid[0])*u,mid[1]+(high[1]-mid[1])*u,mid[2]+(high[2]-mid[2])*u]
        };
        for c in 0..3 {px[c]=px[c]*(1.0-mix)+color[c]*mix;}
    }
    0
}

#[cfg(advanced_gpuimage_glass_sphere)]
fn render_gpuimage_glass_sphere(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let cx=p[0].clamp(0.0,1.0) as f32*(w.saturating_sub(1)) as f32;
    let cy=p[1].clamp(0.0,1.0) as f32*(h.saturating_sub(1)) as f32;
    let radius=p[2].clamp(0.05,0.8) as f32*w.min(h).max(1) as f32;
    let refraction=p[3].clamp(0.0,1.5) as f32;
    let highlight=p[4].clamp(0.0,1.0) as f32;
    let mix=(p[5].clamp(0.0,100.0)/100.0) as f32;
    for y in 0..h {for x in 0..w {
        let dx=x as f32-cx; let dy=y as f32-cy;
        let nx=dx/radius; let ny=dy/radius;
        let r2=nx*nx+ny*ny;
        if r2>=1.0 {continue;}
        let z=(1.0-r2).sqrt().max(0.08);
        let distortion=(1.0/z-1.0)*refraction*radius*0.22;
        let warped=sample(&src,w,h,x as f32-nx*distortion,y as f32-ny*distortion);
        let spec=((nx+0.38).powi(2)+(ny+0.42).powi(2)).sqrt();
        let shine=((0.22-spec).max(0.0)/0.22).powi(2)*highlight;
        let edge=((1.0-r2)/0.18).clamp(0.0,1.0);
        let i=y*w+x;
        for c in 0..3 {
            let sphere=(warped[c]*(1.0+0.12*(1.0-z))+shine*(if c==0 {1.0}else{0.95})).clamp(0.0,2.0);
            let value=src[i][c]*(1.0-edge)+sphere*edge;
            frame[i][c]=src[i][c]*(1.0-mix)+value*mix;
        }
    }}
    0
}

#[cfg(advanced_gpuimage_kuwahara)]
fn render_gpuimage_kuwahara(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let r=p[0].round().clamp(1.0,3.0) as i32;
    let mix=(p[1].clamp(0.0,100.0)/100.0) as f32;
    for y in 0..h {for x in 0..w {
        let mut best_var=f32::INFINITY; let mut best=[0.0_f32;4];
        for quadrant in 0..4 {
            let (x0,x1,y0,y1)=match quadrant {
                0=>(-r,0,-r,0),1=>(0,r,-r,0),2=>(-r,0,0,r),_=>(0,r,0,r)
            };
            let mut sum=[0.0_f32;4]; let mut sum_y=0.0_f32; let mut sum_y2=0.0_f32; let mut count=0.0_f32;
            for oy in y0..=y1 {for ox in x0..=x1 {
                let px=sample(&src,w,h,x as f32+ox as f32,y as f32+oy as f32);
                for c in 0..4 {sum[c]+=px[c];}
                let lum=luma(px); sum_y+=lum; sum_y2+=lum*lum; count+=1.0;
            }}
            let mean_y=sum_y/count;
            let variance=(sum_y2/count-mean_y*mean_y).max(0.0);
            if variance<best_var {
                best_var=variance;
                for c in 0..4 {best[c]=sum[c]/count;}
            }
        }
        let i=y*w+x;
        for c in 0..3 {frame[i][c]=src[i][c]*(1.0-mix)+best[c]*mix;}
        frame[i][3]=src[i][3];
    }}
    0
}

#[cfg(advanced_gpuimage_adaptive_threshold)]
fn render_gpuimage_adaptive_threshold(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let r=p[0].round().clamp(1.0,6.0) as i32;
    let threshold=p[1] as f32;
    let softness=p[2].clamp(0.001,0.3) as f32;
    let mix=(p[3].clamp(0.0,100.0)/100.0) as f32;
    for y in 0..h {for x in 0..w {
        let mut avg=0.0; let mut n=0.0;
        for sy in -1..=1 {for sx in -1..=1 {
            avg+=luma(sample(&src,w,h,x as f32+sx as f32*r as f32,y as f32+sy as f32*r as f32));
            n+=1.0;
        }}
        let mean=avg/n;
        let value=luma(src[y*w+x])-mean-threshold;
        let t=(0.5+value/(2.0*softness)).clamp(0.0,1.0);
        let bw=t*t*(3.0-2.0*t);
        let result=[bw,bw,bw];
        let i=y*w+x;
        for c in 0..3 {frame[i][c]=src[i][c]*(1.0-mix)+result[c]*mix;}
    }}
    0
}

#[cfg(advanced_gpuimage_lbp)]
fn render_gpuimage_lbp(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let radius=p[0].clamp(1.0,8.0) as f32;
    let threshold=p[1].clamp(0.0,0.3) as f32;
    let view=p[2].round().clamp(0.0,2.0) as usize;
    let mix=(p[3].clamp(0.0,100.0)/100.0) as f32;
    let offsets=[(-1.0,-1.0),(0.0,-1.0),(1.0,-1.0),(1.0,0.0),(1.0,1.0),(0.0,1.0),(-1.0,1.0),(-1.0,0.0)];
    for y in 0..h {for x in 0..w {
        let center=luma(src[y*w+x]); let mut code=0u32;
        for (i,(dx,dy)) in offsets.iter().enumerate() {
            if luma(sample(&src,w,h,x as f32+dx*radius,y as f32+dy*radius))>=center+threshold {code|=1<<i;}
        }
        let value=code as f32/255.0;
        let color=match view {
            1=>if code==0||code==255 {[0.0,0.0,0.0]} else {[1.0,1.0,1.0]},
            2=>[value,(1.0-value)*0.65,0.35+value*0.65],
            _=>[value,value,value],
        };
        let idx=y*w+x;
        for c in 0..3 {frame[idx][c]=src[idx][c]*(1.0-mix)+color[c]*mix;}
    }}
    0
}

#[cfg(advanced_gpuimage_polka_dot)]
fn render_gpuimage_polka_dot(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let cell=p[0].clamp(3.0,64.0) as f32;
    let dot_scale=p[1].clamp(0.1,1.0) as f32;
    let angle=(p[2] as f32).to_radians();
    let contrast=p[3].clamp(0.2,3.0) as f32;
    let mix=(p[4].clamp(0.0,100.0)/100.0) as f32;
    let (sn,cs)=angle.sin_cos();
    for y in 0..h {for x in 0..w {
        let rx=cs*x as f32-sn*y as f32;
        let ry=sn*x as f32+cs*y as f32;
        let cx=(rx/cell).floor()*cell+cell*0.5;
        let cy=(ry/cell).floor()*cell+cell*0.5;
        let sx=cs*cx+sn*cy;
        let sy= -sn*cx+cs*cy;
        let center=sample(&src,w,h,sx,sy);
        let lum=luma(center).clamp(0.0,1.0);
        let rad=(1.0-lum.powf(contrast)).sqrt()*cell*0.5*dot_scale;
        let dist=((rx-cx).powi(2)+(ry-cy).powi(2)).sqrt();
        let inside=(rad-dist+0.75).clamp(0.0,1.0);
        let color=[center[0]*inside,center[1]*inside,center[2]*inside];
        let i=y*w+x;
        for c in 0..3 {frame[i][c]=src[i][c]*(1.0-mix)+color[c]*mix;}
    }}
    0
}

fn value_noise(x:f32,y:f32,seed:u32)->f32 {
    let x0=x.floor(); let y0=y.floor();
    let tx=x-x0; let ty=y-y0;
    let sx=tx*tx*(3.0-2.0*tx); let sy=ty*ty*(3.0-2.0*ty);
    let a=hash(x0 as i32 as u32,y0 as i32 as u32,seed);
    let b=hash(x0 as i32 as u32+1,y0 as i32 as u32,seed);
    let c=hash(x0 as i32 as u32,y0 as i32 as u32+1,seed);
    let d=hash(x0 as i32 as u32+1,y0 as i32 as u32+1,seed);
    let top=a+(b-a)*sx; let bottom=c+(d-c)*sx;
    top+(bottom-top)*sy
}
#[cfg(advanced_gpuimage_perlin)]
fn render_gpuimage_perlin(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let scale=p[0].clamp(1.0,32.0) as f32;
    let octaves=p[1].round().clamp(0.0,4.0) as usize+1;
    let seed=p[2].round() as u32;
    let amount=p[3].clamp(0.0,1.0) as f32;
    let low=[p[4] as f32,p[5] as f32,p[6] as f32,p[7] as f32];
    let high=[p[8] as f32,p[9] as f32,p[10] as f32,p[11] as f32];
    let mix=(p[12].clamp(0.0,100.0)/100.0) as f32;
    for y in 0..h {for x in 0..w {
        let nx=x as f32/w.max(1) as f32*scale; let ny=y as f32/h.max(1) as f32*scale;
        let mut n=0.0; let mut amp=0.5; let mut freq=1.0; let mut norm=0.0;
        for layer in 0..octaves {
            n+=value_noise(nx*freq,ny*freq,seed+layer as u32*101)*amp;
            norm+=amp; amp*=0.5; freq*=2.0;
        }
        n=(n/norm.max(0.001)).clamp(0.0,1.0);
        let t=(n*amount+(1.0-amount)*luma(frame[y*w+x])).clamp(0.0,1.0);
        let color=[low[0]+(high[0]-low[0])*t,low[1]+(high[1]-low[1])*t,low[2]+(high[2]-low[2])*t];
        let i=y*w+x;
        for c in 0..3 {frame[i][c]=frame[i][c]*(1.0-mix)+color[c]*mix;}
    }}
    0
}

#[cfg(advanced_gpuimage_threshold_sketch)]
fn render_gpuimage_threshold_sketch(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let threshold=p[0].clamp(0.001,1.0) as f32;
    let strength=p[1].clamp(0.1,4.0) as f32;
    let invert=p[2]!=0.0;
    let mix=(p[3].clamp(0.0,100.0)/100.0) as f32;
    for y in 0..h {for x in 0..w {
        let a=luma(sample(&src,w,h,x as f32-1.0,y as f32-1.0));
        let b=luma(sample(&src,w,h,x as f32,y as f32-1.0));
        let c=luma(sample(&src,w,h,x as f32+1.0,y as f32-1.0));
        let d=luma(sample(&src,w,h,x as f32-1.0,y as f32));
        let e=luma(sample(&src,w,h,x as f32+1.0,y as f32));
        let f=luma(sample(&src,w,h,x as f32-1.0,y as f32+1.0));
        let g=luma(sample(&src,w,h,x as f32,y as f32+1.0));
        let hh=luma(sample(&src,w,h,x as f32+1.0,y as f32+1.0));
        let gx= -a+c-2.0*d+2.0*e-f+hh;
        let gy= -a-2.0*b-c+f+2.0*g+hh;
        let edge=(gx*gx+gy*gy).sqrt()*strength;
        let t=((edge-threshold)/(threshold*0.7)).clamp(0.0,1.0);
        let line=t*t*(3.0-2.0*t);
        let val=if invert {line} else {1.0-line};
        let i=y*w+x;
        for ch in 0..3 {frame[i][ch]=src[i][ch]*(1.0-mix)+val*mix;}
    }}
    0
}

#[cfg(advanced_gpuimage_tilt_shift)]
fn render_gpuimage_tilt_shift(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let focus_y=p[0].clamp(0.0,1.0) as f32*(h.saturating_sub(1)) as f32;
    let band=p[1].clamp(0.02,0.8) as f32*h as f32;
    let softness=p[2].clamp(0.01,0.8) as f32*h as f32;
    let radius=p[3].clamp(1.0,40.0) as f32;
    let saturation=p[4].clamp(0.0,2.0) as f32;
    let mix=(p[5].clamp(0.0,100.0)/100.0) as f32;
    for y in 0..h {for x in 0..w {
        let distance=(y as f32-focus_y).abs();
        let t=((distance-band*0.5)/softness.max(1.0)).clamp(0.0,1.0);
        let blur=t*t*(3.0-2.0*t);
        let mut blurred=[0.0_f32;4];
        for tap in -2..=2 {
            let q=sample(&src,w,h,x as f32+tap as f32*radius*0.5,y as f32+tap as f32*radius*0.12);
            let weight=match tap.abs(){0=>0.4,1=>0.24,_=>0.06};
            for c in 0..4 {blurred[c]+=q[c]*weight;}
        }
        let i=y*w+x;
        let sharp=src[i];
        let lum=luma(sharp);
        let toned=[lum+(sharp[0]-lum)*saturation,lum+(sharp[1]-lum)*saturation,lum+(sharp[2]-lum)*saturation];
        for c in 0..3 {
            let focused=toned[c];
            let out=focused*(1.0-blur)+blurred[c]*blur;
            frame[i][c]=sharp[c]*(1.0-mix)+out*mix;
        }
    }}
    0
}

#[cfg(advanced_gpuimage_haze)]
fn render_gpuimage_haze(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let distance=p[0].clamp(0.0,1.5) as f32;
    let slope=p[1].clamp(0.1,3.0) as f32;
    let haze=[p[2] as f32,p[3] as f32,p[4] as f32,p[5] as f32];
    let mix=(p[6].clamp(0.0,100.0)/100.0) as f32;
    for y in 0..h {for x in 0..w {
        let i=y*w+x;
        let horizon=1.0-y as f32/h.max(1) as f32;
        let depth=(horizon.powf(slope)*distance).clamp(0.0,0.95);
        let brightness=(0.35+luma(frame[i])*0.65).clamp(0.2,1.0);
        let amount=depth*brightness*mix;
        for c in 0..3 {frame[i][c]=frame[i][c]*(1.0-amount)+haze[c]*amount;}
    }}
    0
}

#[cfg(advanced_gpuimage_sphere_refraction)]
fn render_gpuimage_sphere_refraction(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let src=frame.to_vec();
    let cx=p[0].clamp(0.0,1.0) as f32*(w.saturating_sub(1)) as f32;
    let cy=p[1].clamp(0.0,1.0) as f32*(h.saturating_sub(1)) as f32;
    let radius=p[2].clamp(0.05,0.8) as f32*w.min(h).max(1) as f32;
    let refraction=p[3].clamp(0.0,1.8) as f32;
    let edge=p[4].clamp(0.0,0.6) as f32;
    let mix=(p[5].clamp(0.0,100.0)/100.0) as f32;
    for y in 0..h {for x in 0..w {
        let dx=x as f32-cx; let dy=y as f32-cy;
        let nx=dx/radius; let ny=dy/radius;
        let r2=nx*nx+ny*ny;
        if r2>=1.0 {continue;}
        let z=(1.0-r2).sqrt().max(0.05);
        let offset=(1.0/z-1.0)*refraction*radius*0.35;
        let warped=sample(&src,w,h,x as f32-nx*offset,y as f32-ny*offset);
        let fade=((1.0-r2)/edge.max(0.01)).clamp(0.0,1.0);
        let i=y*w+x;
        for c in 0..3 {
            let value=src[i][c]*(1.0-fade)+warped[c]*fade;
            frame[i][c]=src[i][c]*(1.0-mix)+value*mix;
        }
    }}
    0
}


#[cfg(test)]
mod advanced_effect_tests {
    fn source_frame(width:usize,height:usize)->Vec<[f32;4]> {
        let mut result=Vec::with_capacity(width*height);
        for y in 0..height { for x in 0..width {
            result.push([x as f32/width as f32,y as f32/height as f32,(x+y) as f32/(width+height) as f32,1.0]);
        }}
        result
    }
    fn check(frame:Vec<[f32;4]>,before:&[[f32;4]]) {
        assert!(frame.iter().flatten().all(|v|v.is_finite()),"effect output contains non-finite pixels");
        assert!(frame.iter().zip(before).any(|(a,b)|(0..4).any(|c|(a[c]-b[c]).abs()>1e-4)),"effect did not change the test frame");
    }
    #[cfg(advanced_ne_gradient_ramp)]
    #[test]
    fn gradient_lighter_and_darker_color_use_distinct_eight_bit_luma() {
        let (w,h)=(8usize,8usize);
        let before=vec![[0.1_f32,0.1_f32,0.1_f32,1.0_f32];w*h];
        let base_params=[0.0,0.85,0.2,0.1,1.0,0.85,0.2,0.1,1.0,100.0,7.0];
        let mut outputs=Vec::new();
        for mode in 0..=8 {
            let mut frame=before.clone();
            let mut params=base_params;
            params[10]=mode as f64;
            super::render_ne_gradient_ramp(&mut frame,w,h,&params);
            assert!(frame.iter().flatten().all(|v|v.is_finite()),"gradient blend mode {mode} returned non-finite pixels");
            outputs.push(frame);
        }
        assert_ne!(outputs[7],outputs[8],"eight-bit Lighter Color and Darker Color must produce distinct results on the comparison fixture");
        assert_ne!(outputs[0],outputs[1],"normal and multiply modes must not collapse to the same output");
    }

    #[test]
    fn advanced_effect_renders_a_finite_nontrivial_frame() {
        let (w,h)=(32usize,32usize);
        let before=source_frame(w,h);
        let mut frame=before.clone();
        #[cfg(advanced_vignette)] { super::render(&mut frame,w,h,&[0.5,0.5,0.72,0.45,0.65,1.0]); }
        #[cfg(advanced_chromatic)] { super::render(&mut frame,w,h,&[12.0,45.0,1.0,100.0]); }
        #[cfg(advanced_kaleidoscope)] { super::render(&mut frame,w,h,&[8.0,0.0,1.0,100.0]); }
        #[cfg(advanced_grain)] { super::render(&mut frame,w,h,&[0.25,1.0,17.0,0.3,100.0],1.0); }
        #[cfg(advanced_pixelate)] { super::render(&mut frame,w,h,&[6.0,100.0]); }
        #[cfg(advanced_edge)] { super::render(&mut frame,w,h,&[0.8,0.03,0.2,100.0]); }
        #[cfg(advanced_scanlines)] { super::render(&mut frame,w,h,&[0.5,0.35,1.0,0.0,100.0],1.0); }
        #[cfg(advanced_glitch)] { super::render(&mut frame,w,h,&[18.0,12.0,31.0,6.0,100.0],1.0); }
        #[cfg(advanced_cube3d)] { super::render_cube(&mut frame,w,h,&[-18.0,28.0,0.0,1.0,0.7,135.0,0.25,100.0]); }
        #[cfg(advanced_sphere3d)] { super::render_sphere(&mut frame,w,h,&[0.0,25.0,0.0,1.0,0.7,135.0,0.25,100.0]); }
        #[cfg(advanced_cylinder3d)] { super::render_cylinder(&mut frame,w,h,&[0.0,25.0,0.0,1.0,0.7,135.0,0.25,100.0]); }
        #[cfg(advanced_particles)] { super::render_particles(&mut frame,w,h,&[0.5,0.5,10.0,2.0,8.0,270.0,50.0,12.0,0.0,2.0,3.0,0.2,0.9,0.6,0.2,1.0,0.65,0.3,1.0,0.3,0.7,1.0,0.0,17.0,0.0],1.0); }

        #[cfg(advanced_ne_deep_glow)] { super::render_ne_deep_glow(&mut frame,w,h,&[0.2,1.4,4.0,0.3,100.0]); }
        #[cfg(advanced_ne_radial_rays)] { super::render_ne_radial_rays(&mut frame,w,h,&[0.5,0.5,32.0,1.0,2.2,24.0,100.0]); }
        #[cfg(advanced_ne_linear_streaks)] { super::render_ne_linear_streaks(&mut frame,w,h,&[25.0,18.0,0.2,1.5,100.0]); }
        #[cfg(advanced_ne_magic_sharp)] { super::render_ne_magic_sharp(&mut frame,w,h,&[1.5,1.8,0.005,100.0]); }
        #[cfg(advanced_ne_gradient_ramp)] { super::render_ne_gradient_ramp(&mut frame,w,h,&[35.0,0.05,0.1,0.3,1.0,1.0,0.45,0.12,1.0,70.0,3.0]); }
        #[cfg(advanced_ne_camera_shake)] { super::render_ne_camera_shake(&mut frame,w,h,&[4.0,9.0,17.0,32.0,2.0,100.0],0.7); }
        #[cfg(advanced_ne_ripple)] { super::render_ne_ripple(&mut frame,w,h,&[0.5,0.5,8.0,5.0,1.4,100.0],0.6); }


        #[cfg(advanced_gpuimage_cga)] { super::render_gpuimage_cga(&mut frame,w,h,&[5.0,0.0,0.2,100.0]); }
        #[cfg(advanced_gpuimage_false_color)] { super::render_gpuimage_false_color(&mut frame,w,h,&[0.05,0.02,0.35,1.0,0.95,0.18,0.08,1.0,1.0,0.92,0.48,1.0,0.5,100.0]); }
        #[cfg(advanced_gpuimage_glass_sphere)] { super::render_gpuimage_glass_sphere(&mut frame,w,h,&[0.5,0.5,0.32,0.35,0.45,100.0]); }
        #[cfg(advanced_gpuimage_kuwahara)] { super::render_gpuimage_kuwahara(&mut frame,w,h,&[2.0,100.0]); }
        #[cfg(advanced_gpuimage_adaptive_threshold)] { super::render_gpuimage_adaptive_threshold(&mut frame,w,h,&[2.0,0.04,0.04,100.0]); }
        #[cfg(advanced_gpuimage_lbp)] { super::render_gpuimage_lbp(&mut frame,w,h,&[1.0,0.0,0.0,100.0]); }
        #[cfg(advanced_gpuimage_polka_dot)] { super::render_gpuimage_polka_dot(&mut frame,w,h,&[12.0,0.9,0.0,1.2,100.0]); }
        #[cfg(advanced_gpuimage_perlin)] { super::render_gpuimage_perlin(&mut frame,w,h,&[5.0,2.0,23.0,0.55,0.04,0.08,0.18,1.0,0.9,0.72,0.46,1.0,65.0]); }
        #[cfg(advanced_gpuimage_threshold_sketch)] { super::render_gpuimage_threshold_sketch(&mut frame,w,h,&[0.12,1.4,0.0,100.0]); }
        #[cfg(advanced_gpuimage_tilt_shift)] { super::render_gpuimage_tilt_shift(&mut frame,w,h,&[0.5,0.25,0.25,10.0,1.2,100.0]); }
        #[cfg(advanced_gpuimage_haze)] { super::render_gpuimage_haze(&mut frame,w,h,&[0.35,0.8,0.78,0.84,0.9,1.0,100.0]); }
        #[cfg(advanced_gpuimage_sphere_refraction)] { super::render_gpuimage_sphere_refraction(&mut frame,w,h,&[0.5,0.5,0.34,0.42,0.18,100.0]); }

        check(frame,&before);
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn ec_render(pixels:i32,width:i32,height:i32,params:i32,nparams:i32,time:f64,_scale:f64)->i32 {
    if width<=0 || height<=0 || nparams<1 { return 1; }
    let Some(count)=(width as usize).checked_mul(height as usize) else { return 1; };
    if count==0 || count>16_000_000 { return 1; }
    let needed = {
        #[cfg(advanced_vignette)] { 6 }
        #[cfg(advanced_chromatic)] { 4 }
        #[cfg(advanced_kaleidoscope)] { 4 }
        #[cfg(advanced_grain)] { 5 }
        #[cfg(advanced_pixelate)] { 2 }
        #[cfg(advanced_edge)] { 4 }
        #[cfg(advanced_scanlines)] { 5 }
        #[cfg(advanced_glitch)] { 5 }
        #[cfg(advanced_cube3d)] { 8 }
        #[cfg(advanced_sphere3d)] { 8 }
        #[cfg(advanced_cylinder3d)] { 8 }
        #[cfg(advanced_particles)] { 25 }
        #[cfg(advanced_ne_deep_glow)] { 5 }
        #[cfg(advanced_ne_radial_rays)] { 7 }
        #[cfg(advanced_ne_linear_streaks)] { 5 }
        #[cfg(advanced_ne_magic_sharp)] { 4 }
        #[cfg(advanced_ne_gradient_ramp)] { 11 }
        #[cfg(advanced_ne_camera_shake)] { 6 }
        #[cfg(advanced_ne_ripple)] { 6 }
        #[cfg(advanced_gpuimage_cga)] { 4 }
        #[cfg(advanced_gpuimage_false_color)] { 14 }
        #[cfg(advanced_gpuimage_glass_sphere)] { 6 }
        #[cfg(advanced_gpuimage_kuwahara)] { 2 }
        #[cfg(advanced_gpuimage_adaptive_threshold)] { 4 }
        #[cfg(advanced_gpuimage_lbp)] { 4 }
        #[cfg(advanced_gpuimage_polka_dot)] { 5 }
        #[cfg(advanced_gpuimage_perlin)] { 13 }
        #[cfg(advanced_gpuimage_threshold_sketch)] { 4 }
        #[cfg(advanced_gpuimage_tilt_shift)] { 6 }
        #[cfg(advanced_gpuimage_haze)] { 7 }
        #[cfg(advanced_gpuimage_sphere_refraction)] { 6 }
    };
    if nparams<needed { return 1; }
    let values=unsafe { std::slice::from_raw_parts(params as *const f64,nparams as usize) };
    let frame=unsafe { std::slice::from_raw_parts_mut(pixels as *mut [f32;4],count) };
    let w=width as usize; let h=height as usize;
    #[cfg(advanced_vignette)] { render(frame,w,h,values) }
    #[cfg(advanced_chromatic)] { render(frame,w,h,values) }
    #[cfg(advanced_kaleidoscope)] { render(frame,w,h,values) }
    #[cfg(advanced_grain)] { render(frame,w,h,values,time) }
    #[cfg(advanced_pixelate)] { render(frame,w,h,values) }
    #[cfg(advanced_edge)] { render(frame,w,h,values) }
    #[cfg(advanced_scanlines)] { render(frame,w,h,values,time) }
    #[cfg(advanced_glitch)] { render(frame,w,h,values,time) }
    #[cfg(advanced_cube3d)] { render_cube(frame,w,h,values) }
    #[cfg(advanced_sphere3d)] { render_sphere(frame,w,h,values) }
    #[cfg(advanced_cylinder3d)] { render_cylinder(frame,w,h,values) }
    #[cfg(advanced_particles)] { render_particles(frame,w,h,values,time) }
    #[cfg(advanced_ne_deep_glow)] { render_ne_deep_glow(frame,w,h,values) }
    #[cfg(advanced_ne_radial_rays)] { render_ne_radial_rays(frame,w,h,values) }
    #[cfg(advanced_ne_linear_streaks)] { render_ne_linear_streaks(frame,w,h,values) }
    #[cfg(advanced_ne_magic_sharp)] { render_ne_magic_sharp(frame,w,h,values) }
    #[cfg(advanced_ne_gradient_ramp)] { render_ne_gradient_ramp(frame,w,h,values) }
    #[cfg(advanced_ne_camera_shake)] { render_ne_camera_shake(frame,w,h,values,time) }
    #[cfg(advanced_ne_ripple)] { render_ne_ripple(frame,w,h,values,time) }
    #[cfg(advanced_gpuimage_cga)] { render_gpuimage_cga(frame,w,h,values) }
    #[cfg(advanced_gpuimage_false_color)] { render_gpuimage_false_color(frame,w,h,values) }
    #[cfg(advanced_gpuimage_glass_sphere)] { render_gpuimage_glass_sphere(frame,w,h,values) }
    #[cfg(advanced_gpuimage_kuwahara)] { render_gpuimage_kuwahara(frame,w,h,values) }
    #[cfg(advanced_gpuimage_adaptive_threshold)] { render_gpuimage_adaptive_threshold(frame,w,h,values) }
    #[cfg(advanced_gpuimage_lbp)] { render_gpuimage_lbp(frame,w,h,values) }
    #[cfg(advanced_gpuimage_polka_dot)] { render_gpuimage_polka_dot(frame,w,h,values) }
    #[cfg(advanced_gpuimage_perlin)] { render_gpuimage_perlin(frame,w,h,values) }
    #[cfg(advanced_gpuimage_threshold_sketch)] { render_gpuimage_threshold_sketch(frame,w,h,values) }
    #[cfg(advanced_gpuimage_tilt_shift)] { render_gpuimage_tilt_shift(frame,w,h,values) }
    #[cfg(advanced_gpuimage_haze)] { render_gpuimage_haze(frame,w,h,values) }
    #[cfg(advanced_gpuimage_sphere_refraction)] { render_gpuimage_sphere_refraction(frame,w,h,values) }
}
