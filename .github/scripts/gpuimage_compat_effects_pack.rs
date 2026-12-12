#![allow(unexpected_cfgs)]
use std::cell::RefCell;

#[cfg(gpuimage_brightness)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.brightness","name":"亮度调整（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"按通道提高或降低画面亮度，支持关键帧动画。","params":[{"id":"brightness","name":"亮度","type":"slider","default":0.2,"min":-1,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_contrast)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.contrast","name":"对比度调整（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"以中灰为中心调整画面明暗反差。","params":[{"id":"contrast","name":"对比度","type":"slider","default":1.25,"min":0,"max":4,"decimals":3}]}"#;
#[cfg(gpuimage_saturation)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.saturation","name":"饱和度调整（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"增强或降低颜色饱和程度。","params":[{"id":"saturation","name":"饱和度","type":"slider","default":1.25,"min":0,"max":2,"decimals":3}]}"#;
#[cfg(gpuimage_gamma)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.gamma","name":"伽马校正（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"使用伽马曲线调整中间调亮度。","params":[{"id":"gamma","name":"伽马","type":"slider","default":1.25,"min":0.1,"max":3,"decimals":3}]}"#;
#[cfg(gpuimage_exposure)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.exposure","name":"曝光调整（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"按曝光档位整体提升或降低画面亮度。","params":[{"id":"exposure","name":"曝光","type":"slider","default":0.8,"min":-4,"max":4,"decimals":2}]}"#;
#[cfg(gpuimage_rgb)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.rgb","name":"三原色通道调整（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"分别调整红、绿、蓝三个颜色通道的增益。","params":[{"id":"red","name":"红色通道","type":"slider","default":1.2,"min":0,"max":2,"decimals":3},{"id":"green","name":"绿色通道","type":"slider","default":1,"min":0,"max":2,"decimals":3},{"id":"blue","name":"蓝色通道","type":"slider","default":0.8,"min":0,"max":2,"decimals":3}]}"#;
#[cfg(gpuimage_hue)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.hue","name":"色相旋转（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"围绕色环旋转颜色，保留原始亮度和大致饱和度。","params":[{"id":"hue","name":"色相角度","type":"angle","default":38}]}"#;
#[cfg(gpuimage_white_balance)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.white-balance","name":"白平衡（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"调整画面色温和色调，修正偏冷或偏暖的颜色。","params":[{"id":"temperature","name":"色温偏移","type":"slider","default":0.25,"min":-1,"max":1,"decimals":3},{"id":"tint","name":"色调偏移","type":"slider","default":0,"min":-1,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_monochrome)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.monochrome","name":"单色着色（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"将画面转换为指定颜色的单色调效果。","params":[{"id":"intensity","name":"着色强度","type":"slider","default":0.8,"min":0,"max":1,"decimals":3},{"id":"tint","name":"着色颜色","type":"color","default":[0.25,0.48,0.9,1]}]}"#;
#[cfg(gpuimage_false_color)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.false-color","name":"双色映射（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"按画面亮度将阴影和高光映射为两种颜色。","params":[{"id":"shadow_color","name":"阴影颜色","type":"color","default":[0.05,0.08,0.45,1]},{"id":"highlight_color","name":"高光颜色","type":"color","default":[1,0.55,0.15,1]},{"id":"mix","name":"混合强度","type":"slider","default":0.8,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_invert)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.invert","name":"颜色反相（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"反转红绿蓝颜色，可调节反相混合强度。","params":[{"id":"mix","name":"混合强度","type":"slider","default":1,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_solarize)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.solarize","name":"曝光反转（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"超过阈值的亮部反转，形成胶片曝光效果。","params":[{"id":"threshold","name":"反转阈值","type":"slider","default":0.45,"min":0,"max":1,"decimals":3},{"id":"mix","name":"混合强度","type":"slider","default":1,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_vibrance)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.vibrance","name":"自然饱和度（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"优先增强低饱和颜色，同时限制过饱和区域。","params":[{"id":"amount","name":"增强幅度","type":"slider","default":0.55,"min":-1,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_luminance_threshold)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.luminance-threshold","name":"亮度阈值（开源兼容）","category":"开源滤镜·风格","version":"1.0.0","author":"开源兼容移植","description":"将亮度转换为可调柔边的黑白遮罩。","params":[{"id":"threshold","name":"亮度阈值","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"softness","name":"边缘柔和度","type":"slider","default":0.08,"min":0.001,"max":0.5,"decimals":3}]}"#;
#[cfg(gpuimage_posterize)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.posterize","name":"色阶海报化（开源兼容）","category":"开源滤镜·风格","version":"1.0.0","author":"开源兼容移植","description":"减少每个颜色通道的色阶数量，形成海报和复古数码质感。","params":[{"id":"levels","name":"色阶数量","type":"slider","default":6,"min":2,"max":32,"decimals":0}]}"#;
#[cfg(gpuimage_emboss)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.emboss","name":"浮雕（开源兼容）","category":"开源滤镜·风格","version":"1.0.0","author":"开源兼容移植","description":"利用方向性像素差生成浮雕明暗和立体边缘。","params":[{"id":"strength","name":"浮雕强度","type":"slider","default":1.2,"min":0,"max":4,"decimals":2},{"id":"angle","name":"光照方向","type":"angle","default":135}]}"#;
#[cfg(gpuimage_halftone)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.halftone","name":"网点印刷（开源兼容）","category":"开源滤镜·风格","version":"1.0.0","author":"开源兼容移植","description":"按亮度变化绘制半色调网点，模拟印刷网纹。","params":[{"id":"size","name":"网点尺寸","type":"slider","default":8,"min":2,"max":32,"decimals":1},{"id":"angle","name":"网点角度","type":"angle","default":25}]}"#;
#[cfg(gpuimage_crosshatch)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.crosshatch","name":"交叉排线（开源兼容）","category":"开源滤镜·风格","version":"1.0.0","author":"开源兼容移植","description":"根据画面亮度叠加交叉排线，生成素描印刷效果。","params":[{"id":"spacing","name":"线条间距","type":"slider","default":7,"min":2,"max":32,"decimals":1},{"id":"strength","name":"线条强度","type":"slider","default":0.85,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_sobel)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.sobel","name":"梯度边缘检测（开源兼容）","category":"开源滤镜·边缘","version":"1.0.0","author":"开源兼容移植","description":"使用梯度算子提取画面横向和纵向边缘。","params":[{"id":"strength","name":"边缘强度","type":"slider","default":1.4,"min":0,"max":6,"decimals":2},{"id":"threshold","name":"边缘阈值","type":"slider","default":0.08,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_sketch)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.sketch","name":"铅笔素描（开源兼容）","category":"开源滤镜·边缘","version":"1.0.0","author":"开源兼容移植","description":"结合亮度反相和边缘响应生成铅笔素描效果。","params":[{"id":"strength","name":"线稿强度","type":"slider","default":1.3,"min":0,"max":5,"decimals":2},{"id":"threshold","name":"线条阈值","type":"slider","default":0.15,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_toon)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.toon","name":"卡通描边（开源兼容）","category":"开源滤镜·风格","version":"1.0.0","author":"开源兼容移植","description":"降低颜色层次并强化轮廓，形成卡通动画风格。","params":[{"id":"levels","name":"颜色层次","type":"slider","default":6,"min":2,"max":16,"decimals":0},{"id":"edge_strength","name":"描边强度","type":"slider","default":1.8,"min":0,"max":6,"decimals":2},{"id":"edge_threshold","name":"描边阈值","type":"slider","default":0.08,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_box_blur)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.box-blur","name":"方框模糊（开源兼容）","category":"开源滤镜·模糊","version":"1.0.0","author":"开源兼容移植","description":"使用方框邻域平均柔化画面。","params":[{"id":"radius","name":"模糊半径","type":"slider","default":3,"min":1,"max":12,"decimals":1},{"id":"mix","name":"混合强度","type":"slider","default":1,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_gaussian_blur)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.gaussian-blur","name":"高斯模糊（开源兼容）","category":"开源滤镜·模糊","version":"1.0.0","author":"开源兼容移植","description":"使用高斯权重采样平滑细节和边缘。","params":[{"id":"radius","name":"模糊半径","type":"slider","default":2.5,"min":0.5,"max":10,"decimals":2},{"id":"mix","name":"混合强度","type":"slider","default":1,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_zoom_blur)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.zoom-blur","name":"缩放模糊（开源兼容）","category":"开源滤镜·模糊","version":"1.0.0","author":"开源兼容移植","description":"从指定中心向外采样形成速度感缩放拖影。","params":[{"id":"center","name":"模糊中心","type":"point","default":[0.5,0.5]},{"id":"strength","name":"模糊强度","type":"slider","default":0.35,"min":0,"max":1,"decimals":3},{"id":"samples","name":"采样数量","type":"slider","default":12,"min":4,"max":32,"decimals":0},{"id":"mix","name":"混合强度","type":"slider","default":1,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_swirl)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.swirl","name":"旋涡扭曲（开源兼容）","category":"开源滤镜·扭曲","version":"1.0.0","author":"开源兼容移植","description":"围绕指定中心旋转局部画面，形成旋涡变形。","params":[{"id":"center","name":"扭曲中心","type":"point","default":[0.5,0.5]},{"id":"radius","name":"作用半径","type":"slider","default":0.5,"min":0.05,"max":1,"decimals":3},{"id":"angle","name":"旋转角度","type":"angle","default":120}]}"#;
#[cfg(gpuimage_bulge)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.bulge","name":"鱼眼膨胀（开源兼容）","category":"开源滤镜·扭曲","version":"1.0.0","author":"开源兼容移植","description":"以指定中心向外扩张像素，模拟鱼眼和膨胀透镜。","params":[{"id":"center","name":"膨胀中心","type":"point","default":[0.5,0.5]},{"id":"radius","name":"作用半径","type":"slider","default":0.55,"min":0.05,"max":1,"decimals":3},{"id":"strength","name":"膨胀强度","type":"slider","default":0.55,"min":0,"max":1.5,"decimals":3}]}"#;
#[cfg(gpuimage_sphere_refraction)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.sphere-refraction","name":"球面折射（开源兼容）","category":"开源滤镜·扭曲","version":"1.0.0","author":"开源兼容移植","description":"模拟透明球体的局部折射和放大效果。","params":[{"id":"center","name":"球体中心","type":"point","default":[0.5,0.5]},{"id":"radius","name":"球体半径","type":"slider","default":0.28,"min":0.05,"max":0.8,"decimals":3},{"id":"refraction","name":"折射强度","type":"slider","default":0.6,"min":0,"max":1.5,"decimals":3}]}"#;
#[cfg(gpuimage_sepia)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.sepia","name":"棕褐色调（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"通过经典棕褐色矩阵营造复古照片色调。","params":[{"id":"intensity","name":"复古强度","type":"slider","default":0.85,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_levels)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.levels","name":"色阶（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"调整输入黑白场、伽马和输出黑白场。","params":[{"id":"input_black","name":"输入黑场","type":"slider","default":0.03,"min":0,"max":0.5,"decimals":3},{"id":"input_white","name":"输入白场","type":"slider","default":0.94,"min":0.5,"max":1,"decimals":3},{"id":"gamma","name":"中间调伽马","type":"slider","default":1.1,"min":0.1,"max":4,"decimals":3},{"id":"output_black","name":"输出黑场","type":"slider","default":0,"min":0,"max":0.5,"decimals":3},{"id":"output_white","name":"输出白场","type":"slider","default":1,"min":0.5,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_haze)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.haze","name":"薄雾（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"模拟空气雾化，提升远景亮度并降低局部对比。","params":[{"id":"distance","name":"雾化距离","type":"slider","default":0.2,"min":-1,"max":1,"decimals":3},{"id":"slope","name":"雾化斜率","type":"slider","default":0,"min":-1,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_highlight_shadow)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.highlight-shadow","name":"高光与阴影（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"分别提升暗部和压低亮部，恢复画面明暗细节。","params":[{"id":"shadows","name":"阴影调整","type":"slider","default":0.35,"min":-1,"max":1,"decimals":3},{"id":"highlights","name":"高光调整","type":"slider","default":-0.25,"min":-1,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_cga)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.cga","name":"复古色彩映射（开源兼容）","category":"开源滤镜·风格","version":"1.0.0","author":"开源兼容移植","description":"将颜色映射到经典低色数显示器调色板。","params":[{"id":"palette","name":"调色板","type":"popup","default":0,"options":["青紫黑","绿橙黑","红黄黑","蓝绿白"]},{"id":"mix","name":"混合强度","type":"slider","default":1,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_laplacian)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.laplacian","name":"拉普拉斯轮廓（开源兼容）","category":"开源滤镜·边缘","version":"1.0.0","author":"开源兼容移植","description":"使用拉普拉斯算子提取局部明暗变化和细节轮廓。","params":[{"id":"strength","name":"轮廓强度","type":"slider","default":1.5,"min":0,"max":8,"decimals":2},{"id":"threshold","name":"细节阈值","type":"slider","default":0.02,"min":0,"max":0.5,"decimals":3}]}"#;
#[cfg(gpuimage_dilation)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.dilation","name":"形态膨胀（开源兼容）","category":"开源滤镜·边缘","version":"1.0.0","author":"开源兼容移植","description":"扩张邻域中的亮色区域，增强亮线和高亮细节。","params":[{"id":"radius","name":"扩张半径","type":"slider","default":2,"min":1,"max":6,"decimals":0}]}"#;


#[cfg(gpuimage_grayscale)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.grayscale","name":"灰度转换（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"将彩色画面转换为亮度灰度，可调灰度混合强度。","params":[{"id":"mix","name":"灰度混合强度","type":"slider","default":1,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_pixelation)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.pixelation","name":"像素块重采样（开源兼容）","category":"开源滤镜·风格","version":"1.0.0","author":"开源兼容移植","description":"按可调像素单元大小重采样画面，制作像素风格。","params":[{"id":"size","name":"像素单元大小","type":"slider","default":8,"min":2,"max":64,"decimals":1},{"id":"mix","name":"混合强度","type":"slider","default":1,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_vignette)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.vignette","name":"镜头暗角（开源兼容）","category":"开源滤镜·光效","version":"1.0.0","author":"开源兼容移植","description":"从画面中心向四周平滑压暗，支持半径、柔化和强度调整。","params":[{"id":"strength","name":"暗角强度","type":"slider","default":0.65,"min":0,"max":1.5,"decimals":3},{"id":"radius","name":"暗角半径","type":"slider","default":0.72,"min":0.1,"max":1.2,"decimals":3},{"id":"softness","name":"边缘柔和度","type":"slider","default":0.35,"min":0.01,"max":0.8,"decimals":3}]}"#;
#[cfg(gpuimage_sharpen)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.sharpen","name":"细节锐化（开源兼容）","category":"开源滤镜·模糊","version":"1.0.0","author":"开源兼容移植","description":"通过邻域高频细节增强边缘，可调锐化半径、强度和阈值。","params":[{"id":"radius","name":"细节半径","type":"slider","default":1,"min":0.5,"max":6,"decimals":2},{"id":"amount","name":"锐化强度","type":"slider","default":1.3,"min":0,"max":4,"decimals":2},{"id":"threshold","name":"细节阈值","type":"slider","default":0.01,"min":0,"max":0.3,"decimals":3}]}"#;
#[cfg(gpuimage_color_balance)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.color-balance","name":"三通道色彩平衡（开源兼容）","category":"开源滤镜·颜色","version":"1.0.0","author":"开源兼容移植","description":"分别调整红、绿、蓝通道增益，适合快速校正色偏。","params":[{"id":"red","name":"红色平衡","type":"slider","default":1,"min":0,"max":2,"decimals":3},{"id":"green","name":"绿色平衡","type":"slider","default":1,"min":0,"max":2,"decimals":3},{"id":"blue","name":"蓝色平衡","type":"slider","default":1,"min":0,"max":2,"decimals":3}]}"#;
#[cfg(gpuimage_smooth_toon)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.smooth-toon","name":"平滑卡通（开源兼容）","category":"开源滤镜·风格","version":"1.0.0","author":"开源兼容移植","description":"降低颜色层次并平滑强化轮廓，形成卡通画风。","params":[{"id":"levels","name":"颜色层次","type":"slider","default":7,"min":2,"max":20,"decimals":0},{"id":"edge_strength","name":"描边强度","type":"slider","default":1.4,"min":0,"max":6,"decimals":2},{"id":"edge_softness","name":"描边柔和度","type":"slider","default":0.12,"min":0.001,"max":0.6,"decimals":3}]}"#;
#[cfg(gpuimage_glass_sphere)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.glass-sphere","name":"玻璃球折射（开源兼容）","category":"开源滤镜·扭曲","version":"1.0.0","author":"开源兼容移植","description":"在指定位置生成带有折射、放大和边缘高光的玻璃球体。","params":[{"id":"center_x","name":"球体中心横坐标","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"center_y","name":"球体中心纵坐标","type":"slider","default":0.5,"min":0,"max":1,"decimals":3},{"id":"radius","name":"球体半径","type":"slider","default":0.28,"min":0.05,"max":0.8,"decimals":3},{"id":"refraction","name":"折射强度","type":"slider","default":0.8,"min":0,"max":2,"decimals":3},{"id":"highlight","name":"边缘高光","type":"slider","default":0.5,"min":0,"max":2,"decimals":3}]}"#;
#[cfg(gpuimage_bilateral_blur)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.bilateral-blur","name":"保边双边模糊（开源兼容）","category":"开源滤镜·模糊","version":"1.0.0","author":"开源兼容移植","description":"按空间距离和颜色差异加权平滑噪点，同时尽量保留明显边缘。","params":[{"id":"radius","name":"采样半径","type":"slider","default":2,"min":1,"max":6,"decimals":1},{"id":"sigma","name":"颜色保边强度","type":"slider","default":0.12,"min":0.01,"max":0.8,"decimals":3},{"id":"mix","name":"混合强度","type":"slider","default":0.8,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_kuwahara)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.kuwahara","name":"油画笔触（开源兼容）","category":"开源滤镜·风格","version":"1.0.0","author":"开源兼容移植","description":"比较四个邻域象限的颜色方差，选取最平滑区域形成油画笔触。","params":[{"id":"radius","name":"笔触半径","type":"slider","default":2,"min":1,"max":4,"decimals":0},{"id":"mix","name":"油画强度","type":"slider","default":1,"min":0,"max":1,"decimals":3}]}"#;
#[cfg(gpuimage_transform)]
const MANIFEST: &str = r#"{"api":1,"id":"org.gpuimage.transform","name":"二维画面变换（开源兼容）","category":"开源滤镜·扭曲","version":"1.0.0","author":"开源兼容移植","description":"在滤镜链中执行缩放、旋转和平移，可用于素材构图微调。","params":[{"id":"scale","name":"缩放比例","type":"slider","default":1,"min":0.2,"max":2.5,"decimals":3},{"id":"rotation","name":"旋转角度","type":"angle","default":0},{"id":"offset_x","name":"水平偏移","type":"slider","default":0,"min":-0.5,"max":0.5,"decimals":3},{"id":"offset_y","name":"垂直偏移","type":"slider","default":0,"min":-0.5,"max":0.5,"decimals":3},{"id":"mix","name":"混合强度","type":"slider","default":1,"min":0,"max":1,"decimals":3}]}"#;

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
        let mut buffer=cell.borrow_mut();
        let words=(bytes.max(0) as usize).div_ceil(8);
        if buffer.len()<words { buffer.resize(words,0); }
        buffer.as_mut_ptr() as i32
    })
}

fn clamp01(v:f32)->f32 { if v.is_finite() { v.clamp(0.0,1.0) } else { 0.0 } }
fn luma(p:[f32;4])->f32 { p[0]*0.2126+p[1]*0.7152+p[2]*0.0722 }
fn sample(p:&[[f32;4]],w:usize,h:usize,x:f32,y:f32)->[f32;4] {
    let x=if x.is_finite(){x.clamp(0.0,w.saturating_sub(1) as f32)}else{0.0};
    let y=if y.is_finite(){y.clamp(0.0,h.saturating_sub(1) as f32)}else{0.0};
    let x0=x.floor() as usize; let y0=y.floor() as usize;
    let x1=(x0+1).min(w-1); let y1=(y0+1).min(h-1);
    let tx=x-x0 as f32; let ty=y-y0 as f32;
    let a=p[y0*w+x0]; let b=p[y0*w+x1]; let c=p[y1*w+x0]; let d=p[y1*w+x1];
    let mut out=[0.0;4];
    for k in 0..4 { let top=a[k]+(b[k]-a[k])*tx; let bot=c[k]+(d[k]-c[k])*tx; out[k]=top+(bot-top)*ty; }
    out
}
fn smooth(a:f32,b:f32,x:f32)->f32 {
    let t=clamp01((x-a)/(b-a).abs().max(1.0e-6));
    t*t*(3.0-2.0*t)
}
fn rgb_to_hsv(c:[f32;3])->[f32;3] {
    let max=c[0].max(c[1]).max(c[2]); let min=c[0].min(c[1]).min(c[2]); let d=max-min;
    let mut h=0.0;
    if d>1.0e-6 {
        if max==c[0] { h=((c[1]-c[2])/d).rem_euclid(6.0); }
        else if max==c[1] { h=(c[2]-c[0])/d+2.0; }
        else { h=(c[0]-c[1])/d+4.0; }
        h/=6.0;
    }
    [h,if max<=1.0e-6{0.0}else{d/max},max]
}
fn hsv_to_rgb(hsv:[f32;3])->[f32;3] {
    let h=hsv[0].rem_euclid(1.0)*6.0; let s=clamp01(hsv[1]); let v=hsv[2];
    let i=h.floor() as i32; let f=h-h.floor(); let p=v*(1.0-s); let q=v*(1.0-s*f); let t=v*(1.0-s*(1.0-f));
    match i.rem_euclid(6) {0=>[v,t,p],1=>[q,v,p],2=>[p,v,t],3=>[p,q,v],4=>[t,p,v],_=>[v,p,q]}
}
fn set_gray(px:&mut [f32;4],g:f32) { let a=px[3]; px[0]=g*a; px[1]=g*a; px[2]=g*a; }
fn average4(a:[f32;4],b:[f32;4],c:[f32;4],d:[f32;4])->[f32;4] {
    let mut o=[0.0;4]; for k in 0..4{o[k]=(a[k]+b[k]+c[k]+d[k])*0.25;} o
}

#[cfg(gpuimage_brightness)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let amount=p[0].clamp(-1.0,1.0) as f32;
    for px in frame { let a=px[3].max(1.0e-6); for c in 0..3 {let straight=px[c]/a; px[c]=clamp01(straight+amount)*px[3];} } 0
}
#[cfg(gpuimage_contrast)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let amount=p[0].clamp(0.0,4.0) as f32;
    for px in frame { let a=px[3].max(1.0e-6); for c in 0..3 {let straight=px[c]/a; px[c]=clamp01((straight-0.5)*amount+0.5)*px[3];} } 0
}
#[cfg(gpuimage_saturation)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let amount=p[0].clamp(0.0,2.0) as f32;
    for px in frame { let a=px[3].max(1.0e-6); let rgb=[px[0]/a,px[1]/a,px[2]/a]; let y=luma([rgb[0],rgb[1],rgb[2],1.0]); for c in 0..3 {px[c]=clamp01(y+(rgb[c]-y)*amount)*px[3];} } 0
}
#[cfg(gpuimage_gamma)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let gamma=p[0].clamp(0.1,3.0) as f32; let inv=1.0/gamma;
    for px in frame { let a=px[3].max(1.0e-6); for c in 0..3 {px[c]=clamp01((px[c]/a).max(0.0).powf(inv))*px[3];} } 0
}
#[cfg(gpuimage_exposure)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let gain=2.0_f32.powf(p[0].clamp(-4.0,4.0) as f32);
    for px in frame { let a=px[3].max(1.0e-6); for c in 0..3 {px[c]=clamp01(px[c]/a*gain)*px[3];} } 0
}
#[cfg(gpuimage_rgb)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let g=[p[0].clamp(0.0,2.0) as f32,p[1].clamp(0.0,2.0) as f32,p[2].clamp(0.0,2.0) as f32];
    for px in frame { let a=px[3].max(1.0e-6); for c in 0..3 {px[c]=clamp01(px[c]/a*g[c])*px[3];} } 0
}
#[cfg(gpuimage_hue)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let shift=(p[0] as f32/360.0).clamp(-1.0,1.0);
    for px in frame { let a=px[3].max(1.0e-6); let hsv=rgb_to_hsv([px[0]/a,px[1]/a,px[2]/a]); let rgb=hsv_to_rgb([hsv[0]+shift,hsv[1],hsv[2]]); for c in 0..3 {px[c]=clamp01(rgb[c])*px[3];} } 0
}
#[cfg(gpuimage_white_balance)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let temp=p[0].clamp(-1.0,1.0) as f32; let tint=p[1].clamp(-1.0,1.0) as f32;
    let gain=[1.0+temp*0.22,1.0-tint*0.12,1.0-temp*0.22];
    for px in frame { let a=px[3].max(1.0e-6); for c in 0..3 {px[c]=clamp01(px[c]/a*gain[c])*px[3];} } 0
}
#[cfg(gpuimage_monochrome)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let amount=p[0].clamp(0.0,1.0) as f32; let tint=[p[1] as f32,p[2] as f32,p[3] as f32];
    for px in frame { let a=px[3].max(1.0e-6); let y=luma([px[0]/a,px[1]/a,px[2]/a,1.0]); for c in 0..3 {px[c]=clamp01((px[c]/a)*(1.0-amount)+tint[c]*y*amount)*px[3];} } 0
}
#[cfg(gpuimage_false_color)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let lo=[p[0] as f32,p[1] as f32,p[2] as f32]; let hi=[p[4] as f32,p[5] as f32,p[6] as f32]; let mix=p[8].clamp(0.0,1.0) as f32;
    for px in frame { let a=px[3].max(1.0e-6); let y=luma([px[0]/a,px[1]/a,px[2]/a,1.0]); for c in 0..3 {let mapped=lo[c]+(hi[c]-lo[c])*y; px[c]=clamp01(px[c]/a*(1.0-mix)+mapped*mix)*px[3];} } 0
}
#[cfg(gpuimage_invert)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let mix=p[0].clamp(0.0,1.0) as f32;
    for px in frame { let a=px[3].max(1.0e-6); for c in 0..3 {let v=px[c]/a; px[c]=(v*(1.0-mix)+(1.0-v)*mix)*px[3];} } 0
}
#[cfg(gpuimage_solarize)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let t=p[0].clamp(0.0,1.0) as f32; let mix=p[1].clamp(0.0,1.0) as f32;
    for px in frame { let a=px[3].max(1.0e-6); for c in 0..3 {let v=px[c]/a; let out=if v>t{1.0-v}else{v}; px[c]=(v*(1.0-mix)+out*mix)*px[3];} } 0
}
#[cfg(gpuimage_vibrance)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let amount=p[0].clamp(-1.0,1.0) as f32;
    for px in frame { let a=px[3].max(1.0e-6); let rgb=[px[0]/a,px[1]/a,px[2]/a]; let y=luma([rgb[0],rgb[1],rgb[2],1.0]); let sat=rgb[0].max(rgb[1]).max(rgb[2])-rgb[0].min(rgb[1]).min(rgb[2]); let boost=1.0+amount*(1.0-sat.clamp(0.0,1.0)); for c in 0..3 {px[c]=clamp01(y+(rgb[c]-y)*boost)*px[3];} } 0
}
#[cfg(gpuimage_luminance_threshold)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let threshold=p[0].clamp(0.0,1.0) as f32; let softness=p[1].clamp(0.001,0.5) as f32;
    for px in frame { let a=px[3].max(1.0e-6); let y=luma([px[0]/a,px[1]/a,px[2]/a,1.0]); let v=smooth(threshold-softness,threshold+softness,y); set_gray(px,v); } 0
}
#[cfg(gpuimage_posterize)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let levels=p[0].clamp(2.0,32.0) as f32; let step=(levels-1.0).max(1.0);
    for px in frame { let a=px[3].max(1.0e-6); for c in 0..3 {let v=px[c]/a; px[c]=((v*step).round()/step)*px[3];} } 0
}
#[cfg(gpuimage_emboss)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let amount=p[0].clamp(0.0,4.0) as f32; let angle=(p[1] as f32).to_radians();
    let src=frame.to_vec(); let dx=angle.cos(); let dy=angle.sin();
    for y in 0..h {for x in 0..w {let a=sample(&src,w,h,x as f32-dx,y as f32-dy); let b=sample(&src,w,h,x as f32+dx,y as f32+dy); let i=y*w+x; for c in 0..3 {let d=(a[c]-b[c])*amount+0.5*src[i][3]; frame[i][c]=clamp01(d);} frame[i][3]=src[i][3];}} 0
}
#[cfg(gpuimage_halftone)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let size=p[0].clamp(2.0,32.0) as f32; let angle=(p[1] as f32).to_radians(); let (sn,cs)=angle.sin_cos(); let src=frame.to_vec();
    for y in 0..h {for x in 0..w {let px=x as f32*cs-y as f32*sn; let py=x as f32*sn+y as f32*cs; let dx=(px/size).fract()-0.5; let dy=(py/size).fract()-0.5; let radius=(dx*dx+dy*dy).sqrt(); let lum=luma(src[y*w+x]); let dot=smooth((1.0-lum)*0.45,(1.0-lum)*0.45+0.08,radius); set_gray(&mut frame[y*w+x],dot);}} 0
}
#[cfg(gpuimage_crosshatch)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let spacing=p[0].clamp(2.0,32.0) as f32; let strength=p[1].clamp(0.0,1.0) as f32; let src=frame.to_vec();
    for y in 0..h {for x in 0..w {let lum=luma(src[y*w+x]); let a=((x+y) as f32%spacing)<1.0 && lum<0.82; let b=((x as i32-y as i32).abs() as f32%spacing)<1.0 && lum<0.48; let c=((x+y) as f32%spacing)<1.0 && lum<0.22; let line=if a||b||c{1.0}else{0.0}; let v=1.0-line*strength; let i=y*w+x; for k in 0..3{frame[i][k]=src[i][k]*v;} }} 0
}
#[cfg(gpuimage_sobel)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let strength=p[0].clamp(0.0,6.0) as f32; let threshold=p[1].clamp(0.0,1.0) as f32; let src=frame.to_vec();
    for y in 0..h {for x in 0..w {let tl=luma(sample(&src,w,h,x as f32-1.0,y as f32-1.0)); let tc=luma(sample(&src,w,h,x as f32,y as f32-1.0)); let tr=luma(sample(&src,w,h,x as f32+1.0,y as f32-1.0)); let ml=luma(sample(&src,w,h,x as f32-1.0,y as f32)); let mr=luma(sample(&src,w,h,x as f32+1.0,y as f32)); let bl=luma(sample(&src,w,h,x as f32-1.0,y as f32+1.0)); let bc=luma(sample(&src,w,h,x as f32,y as f32+1.0)); let br=luma(sample(&src,w,h,x as f32+1.0,y as f32+1.0)); let gx=-tl-2.0*ml-bl+tr+2.0*mr+br; let gy=-tl-2.0*tc-tr+bl+2.0*bc+br; let edge=((gx*gx+gy*gy).sqrt()*strength-threshold).max(0.0).clamp(0.0,1.0); set_gray(&mut frame[y*w+x],edge);}} 0
}
#[cfg(gpuimage_sketch)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let strength=p[0].clamp(0.0,5.0) as f32; let threshold=p[1].clamp(0.0,1.0) as f32; let src=frame.to_vec();
    for y in 0..h {for x in 0..w {let center=luma(src[y*w+x]); let east=luma(sample(&src,w,h,x as f32+1.0,y as f32)); let south=luma(sample(&src,w,h,x as f32,y as f32+1.0)); let edge=((east-center).abs()+(south-center).abs())*strength; let v=(1.0-edge).clamp(0.0,1.0); let paper=smooth(threshold,threshold+0.25,v); set_gray(&mut frame[y*w+x],paper);}} 0
}
#[cfg(gpuimage_toon)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let levels=p[0].clamp(2.0,16.0) as f32; let edge_strength=p[1].clamp(0.0,6.0) as f32; let edge_threshold=p[2].clamp(0.0,1.0) as f32; let src=frame.to_vec(); let step=(levels-1.0).max(1.0);
    for y in 0..h {for x in 0..w {let i=y*w+x; let n=luma(sample(&src,w,h,x as f32+1.0,y as f32))-luma(src[i]); let m=luma(sample(&src,w,h,x as f32,y as f32+1.0))-luma(src[i]); let edge=((n.abs()+m.abs())*edge_strength).clamp(0.0,1.0); let edge=smooth(edge_threshold,edge_threshold+0.1,edge); for c in 0..3{let v=(src[i][c]/src[i][3].max(1e-6)*step).round()/step; frame[i][c]=clamp01(v*(1.0-edge))*src[i][3];}}} 0
}
#[cfg(gpuimage_box_blur)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let radius=p[0].clamp(1.0,12.0) as i32; let mix=p[1].clamp(0.0,1.0) as f32; let src=frame.to_vec();
    for y in 0..h {for x in 0..w {let mut sum=[0.0;4]; let mut count=0.0; for oy in -radius..=radius {for ox in -radius..=radius {let q=sample(&src,w,h,x as f32+ox as f32,y as f32+oy as f32); for c in 0..4{sum[c]+=q[c];} count+=1.0;}} let i=y*w+x; for c in 0..4{let blurred=sum[c]/count; frame[i][c]=src[i][c]*(1.0-mix)+blurred*mix;}}} 0
}
#[cfg(gpuimage_gaussian_blur)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let radius=p[0].clamp(0.5,10.0) as f32;
    let mix=p[1].clamp(0.0,1.0) as f32;
    let src=frame.to_vec();
    let weights=[0.06136_f32,0.24477,0.38774,0.24477,0.06136];
    for y in 0..h { for x in 0..w {
        let mut out=[0.0;4];
        for oy in 0..5 { for ox in 0..5 {
            let weight=weights[ox]*weights[oy];
            let q=sample(&src,w,h,x as f32+(ox as f32-2.0)*radius,y as f32+(oy as f32-2.0)*radius);
            for c in 0..4 {out[c]+=q[c]*weight;}
        }}
        let i=y*w+x;
        for c in 0..4 {frame[i][c]=src[i][c]*(1.0-mix)+out[c]*mix;}
    }}
    0
}
#[cfg(gpuimage_zoom_blur)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let cx=p[0].clamp(0.0,1.0) as f32*(w.saturating_sub(1)) as f32; let cy=p[1].clamp(0.0,1.0) as f32*(h.saturating_sub(1)) as f32; let strength=p[2].clamp(0.0,1.0) as f32; let samples=p[3].clamp(4.0,32.0) as usize; let mix=p[4].clamp(0.0,1.0) as f32; let src=frame.to_vec();
    for y in 0..h {for x in 0..w{let dx=cx-x as f32; let dy=cy-y as f32; let mut out=[0.0;4]; for k in 0..samples {let t=k as f32/(samples.saturating_sub(1).max(1) as f32)*strength; let q=sample(&src,w,h,x as f32+dx*t,y as f32+dy*t); for c in 0..4{out[c]+=q[c]/samples as f32;}} let i=y*w+x; for c in 0..4{frame[i][c]=src[i][c]*(1.0-mix)+out[c]*mix;}}} 0
}
#[cfg(gpuimage_swirl)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let cx=p[0].clamp(0.0,1.0) as f32*(w.saturating_sub(1)) as f32; let cy=p[1].clamp(0.0,1.0) as f32*(h.saturating_sub(1)) as f32; let radius=p[2].clamp(0.05,1.0) as f32*w.min(h) as f32*0.5; let angle=(p[3] as f32).to_radians(); let src=frame.to_vec();
    for y in 0..h {for x in 0..w{let dx=x as f32-cx; let dy=y as f32-cy; let dist=(dx*dx+dy*dy).sqrt(); let t=clamp01(1.0-dist/radius); let a=angle*t*t; let (sn,cs)=a.sin_cos(); let sx=cs*dx-sn*dy+cx; let sy=sn*dx+cs*dy+cy; frame[y*w+x]=sample(&src,w,h,sx,sy);}} 0
}
#[cfg(gpuimage_bulge)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let cx=p[0].clamp(0.0,1.0) as f32*(w.saturating_sub(1)) as f32; let cy=p[1].clamp(0.0,1.0) as f32*(h.saturating_sub(1)) as f32; let radius=p[2].clamp(0.05,1.0) as f32*w.min(h) as f32*0.5; let strength=p[3].clamp(0.0,1.5) as f32; let src=frame.to_vec();
    for y in 0..h {for x in 0..w{let dx=x as f32-cx; let dy=y as f32-cy; let dist=(dx*dx+dy*dy).sqrt(); let t=clamp01(1.0-dist/radius); let factor=1.0-strength*t*t; frame[y*w+x]=sample(&src,w,h,cx+dx*factor,cy+dy*factor);}} 0
}
#[cfg(gpuimage_sphere_refraction)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let cx=p[0].clamp(0.0,1.0) as f32*(w.saturating_sub(1)) as f32; let cy=p[1].clamp(0.0,1.0) as f32*(h.saturating_sub(1)) as f32; let radius=p[2].clamp(0.05,0.8) as f32*w.min(h) as f32*0.5; let refr=p[3].clamp(0.0,1.5) as f32; let src=frame.to_vec();
    for y in 0..h {for x in 0..w{let dx=x as f32-cx; let dy=y as f32-cy; let dist=(dx*dx+dy*dy).sqrt(); let r=dist/radius; if r<1.0 {let z=(1.0-r*r).sqrt(); let scale=1.0+refr*(1.0-z)*0.35; frame[y*w+x]=sample(&src,w,h,cx+dx*scale,cy+dy*scale);} }} 0
}
#[cfg(gpuimage_sepia)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let t=p[0].clamp(0.0,1.0) as f32;
    for px in frame {let a=px[3].max(1.0e-6); let r=px[0]/a;let g=px[1]/a;let b=px[2]/a;let sep=[(r*0.393+g*0.769+b*0.189).min(1.0),(r*0.349+g*0.686+b*0.168).min(1.0),(r*0.272+g*0.534+b*0.131).min(1.0)]; for c in 0..3{let orig=[r,g,b][c];px[c]=(orig*(1.0-t)+sep[c]*t)*px[3];}} 0
}
#[cfg(gpuimage_levels)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let black=p[0].clamp(0.0,0.99) as f32; let white=p[1].clamp((black+0.01) as f64,1.0) as f32; let gamma=p[2].clamp(0.1,4.0) as f32; let out_black=p[3].clamp(0.0,1.0) as f32; let out_white=p[4].clamp(0.0,1.0) as f32;
    for px in frame{let a=px[3].max(1.0e-6);for c in 0..3{let v=((px[c]/a-black)/(white-black)).clamp(0.0,1.0).powf(1.0/gamma);px[c]=(out_black+v*(out_white-out_black))*px[3];}} 0
}
#[cfg(gpuimage_haze)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let distance=p[0].clamp(-1.0,1.0) as f32; let slope=p[1].clamp(-1.0,1.0) as f32;
    for px in frame{let a=px[3].max(1.0e-6);let y=luma([px[0]/a,px[1]/a,px[2]/a,1.0]);let haze=(distance+slope*(1.0-y)).clamp(0.0,1.0);for c in 0..3{let fog=0.92;px[c]=(px[c]/a*(1.0-haze)+fog*haze)*px[3];}} 0
}
#[cfg(gpuimage_highlight_shadow)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let shadows=p[0].clamp(-1.0,1.0) as f32; let highlights=p[1].clamp(-1.0,1.0) as f32;
    for px in frame{let a=px[3].max(1.0e-6);let rgb=[px[0]/a,px[1]/a,px[2]/a];let y=luma([rgb[0],rgb[1],rgb[2],1.0]);let shadow=(1.0-y).powi(2)*shadows;let high=y.powi(2)*highlights;let adjust=shadow-high;for c in 0..3{px[c]=clamp01(rgb[c]+adjust)*px[3];}} 0
}
#[cfg(gpuimage_cga)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let palette=p[0].clamp(0.0,3.0) as usize; let mix=p[1].clamp(0.0,1.0) as f32;
    let palettes=[[[0.0,0.0,0.0],[0.0,0.65,0.7],[0.72,0.25,0.7],[1.0,1.0,1.0]],[[0.0,0.0,0.0],[0.0,0.65,0.0],[0.8,0.45,0.0],[1.0,1.0,0.5]],[[0.0,0.0,0.0],[0.65,0.0,0.0],[1.0,0.65,0.0],[1.0,1.0,0.65]],[[0.0,0.0,0.25],[0.0,0.65,0.7],[0.35,0.35,1.0],[1.0,1.0,1.0]]];
    for px in frame{let a=px[3].max(1.0e-6);let y=luma([px[0]/a,px[1]/a,px[2]/a,1.0]);let idx=(y*3.0).round() as usize;let target=palettes[palette][idx.min(3)];for c in 0..3{let orig=px[c]/a;px[c]=(orig*(1.0-mix)+target[c]*mix)*px[3];}} 0
}
#[cfg(gpuimage_laplacian)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let strength=p[0].clamp(0.0,8.0) as f32;let threshold=p[1].clamp(0.0,0.5) as f32;let src=frame.to_vec();
    for y in 0..h{for x in 0..w{let center=luma(src[y*w+x]);let v=luma(sample(&src,w,h,x as f32-1.0,y as f32))+luma(sample(&src,w,h,x as f32+1.0,y as f32))+luma(sample(&src,w,h,x as f32,y as f32-1.0))+luma(sample(&src,w,h,x as f32,y as f32+1.0))-4.0*center;let edge=(v.abs()*strength-threshold).max(0.0).clamp(0.0,1.0);set_gray(&mut frame[y*w+x],edge);}}0
}
#[cfg(gpuimage_dilation)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let radius=p[0].clamp(1.0,6.0) as i32;let src=frame.to_vec();
    for y in 0..h{for x in 0..w{let mut maxv=[0.0_f32;4];for oy in -radius..=radius{for ox in -radius..=radius{let q=sample(&src,w,h,x as f32+ox as f32,y as f32+oy as f32);for c in 0..4{maxv[c]=maxv[c].max(q[c]);}}}frame[y*w+x]=maxv;}}0
}


#[cfg(gpuimage_grayscale)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let mix=p[0].clamp(0.0,1.0) as f32;
    for px in frame { let a=px[3].max(1.0e-6); let y=luma([px[0]/a,px[1]/a,px[2]/a,1.0]); for c in 0..3 { let v=px[c]/a; px[c]=(v*(1.0-mix)+y*mix)*px[3]; } }
    0
}
#[cfg(gpuimage_pixelation)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let size=p[0].clamp(2.0,64.0) as f32;
    let mix=p[1].clamp(0.0,1.0) as f32;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let sx=((x as f32/size).floor()+0.5)*size;
        let sy=((y as f32/size).floor()+0.5)*size;
        let q=sample(&src,w,h,sx,sy);
        let i=y*w+x;
        for c in 0..4 { frame[i][c]=src[i][c]*(1.0-mix)+q[c]*mix; }
    }}
    0
}
#[cfg(gpuimage_vignette)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let strength=p[0].clamp(0.0,1.5) as f32;
    let radius=p[1].clamp(0.1,1.2) as f32;
    let softness=p[2].clamp(0.01,0.8) as f32;
    let aspect=w as f32/h.max(1) as f32;
    for y in 0..h { for x in 0..w {
        let dx=(x as f32/(w.saturating_sub(1).max(1) as f32)-0.5)*aspect;
        let dy=y as f32/(h.saturating_sub(1).max(1) as f32)-0.5;
        let dist=(dx*dx+dy*dy).sqrt();
        let mask=smooth(radius-softness,radius+softness,dist);
        let gain=(1.0-strength*mask).clamp(0.0,2.0);
        let i=y*w+x; for c in 0..3 { frame[i][c]*=gain; }
    }}
    0
}
#[cfg(gpuimage_sharpen)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let radius=p[0].clamp(0.5,6.0) as f32;
    let amount=p[1].clamp(0.0,4.0) as f32;
    let threshold=p[2].clamp(0.0,0.3) as f32;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let a=sample(&src,w,h,x as f32-radius,y as f32);
        let b=sample(&src,w,h,x as f32+radius,y as f32);
        let c=sample(&src,w,h,x as f32,y as f32-radius);
        let d=sample(&src,w,h,x as f32,y as f32+radius);
        let i=y*w+x;
        for ch in 0..3 {
            let detail=src[i][ch]-(a[ch]+b[ch]+c[ch]+d[ch])*0.25;
            let filtered=detail.signum()*(detail.abs()-threshold).max(0.0);
            frame[i][ch]=(src[i][ch]+filtered*amount).clamp(0.0,16.0);
        }
        frame[i][3]=src[i][3];
    }}
    0
}
#[cfg(gpuimage_color_balance)]
fn render(frame:&mut [[f32;4]],_w:usize,_h:usize,p:&[f64])->i32 {
    let gains=[p[0].clamp(0.0,2.0) as f32,p[1].clamp(0.0,2.0) as f32,p[2].clamp(0.0,2.0) as f32];
    for px in frame { let a=px[3].max(1.0e-6); for c in 0..3 { px[c]=clamp01(px[c]/a*gains[c])*px[3]; } }
    0
}
#[cfg(gpuimage_smooth_toon)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let levels=p[0].clamp(2.0,20.0) as f32;
    let edge_strength=p[1].clamp(0.0,6.0) as f32;
    let edge_softness=p[2].clamp(0.001,0.6) as f32;
    let step=(levels-1.0).max(1.0);
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let i=y*w+x;
        let gx=(luma(sample(&src,w,h,x as f32+1.0,y as f32))-luma(sample(&src,w,h,x as f32-1.0,y as f32))).abs();
        let gy=(luma(sample(&src,w,h,x as f32,y as f32+1.0))-luma(sample(&src,w,h,x as f32,y as f32-1.0))).abs();
        let edge=smooth(0.08,0.08+edge_softness,(gx+gy)*edge_strength);
        for c in 0..3 {
            let a=src[i][3].max(1.0e-6);
            let poster=(src[i][c]/a*step).round()/step;
            frame[i][c]=clamp01(poster*(1.0-edge))*src[i][3];
        }
        frame[i][3]=src[i][3];
    }}
    0
}
#[cfg(gpuimage_glass_sphere)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let cx=p[0].clamp(0.0,1.0) as f32*(w.saturating_sub(1)) as f32;
    let cy=p[1].clamp(0.0,1.0) as f32*(h.saturating_sub(1)) as f32;
    let radius=p[2].clamp(0.05,0.8) as f32*w.min(h).max(1) as f32*0.5;
    let refraction=p[3].clamp(0.0,2.0) as f32;
    let highlight=p[4].clamp(0.0,2.0) as f32;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let dx=x as f32-cx; let dy=y as f32-cy;
        let dist=(dx*dx+dy*dy).sqrt(); let r=dist/radius;
        if r<1.0 {
            let z=(1.0-r*r).sqrt();
            let scale=1.0+refraction*(1.0-z)*0.4;
            let mut color=sample(&src,w,h,cx+dx*scale,cy+dy*scale);
            let nx=dx/radius; let ny=dy/radius;
            let spec=((nx*0.25-ny*0.35+0.8).max(0.0)).powf(16.0)*highlight;
            for c in 0..3 { color[c]=(color[c]+spec).clamp(0.0,16.0); }
            frame[y*w+x]=color;
        }
    }}
    0
}
#[cfg(gpuimage_bilateral_blur)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let radius=p[0].clamp(1.0,6.0) as f32;
    let sigma=p[1].clamp(0.01,0.8) as f32;
    let mix=p[2].clamp(0.0,1.0) as f32;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let center=src[y*w+x]; let mut sum=[0.0_f32;4]; let mut total=0.0_f32;
        for oy in -2..=2 { for ox in -2..=2 {
            let q=sample(&src,w,h,x as f32+ox as f32*radius*0.5,y as f32+oy as f32*radius*0.5);
            let spatial=(-0.16*(ox*ox+oy*oy) as f32).exp();
            let delta=luma(q)-luma(center);
            let range=(-0.5*(delta/sigma).powi(2)).exp();
            let weight=spatial*range;
            for c in 0..4 { sum[c]+=q[c]*weight; }
            total+=weight;
        }}
        let i=y*w+x;
        for c in 0..4 { let blurred=sum[c]/total.max(1.0e-5); frame[i][c]=center[c]*(1.0-mix)+blurred*mix; }
    }}
    0
}
#[cfg(gpuimage_kuwahara)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let radius=p[0].clamp(1.0,4.0) as i32;
    let mix=p[1].clamp(0.0,1.0) as f32;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let mut best_var=f32::INFINITY; let mut best=[0.0_f32;4];
        for q in 0..4 {
            let mut sum=[0.0_f32;4]; let mut sum2=0.0_f32; let mut sumy=0.0_f32; let mut count=0.0_f32;
            for oy in 0..=radius { for ox in 0..=radius {
                let sx=x as f32+if q%2==0 {-(ox as f32)} else {ox as f32};
                let sy=y as f32+if q/2==0 {-(oy as f32)} else {oy as f32};
                let px=sample(&src,w,h,sx,sy); let yy=luma(px);
                for c in 0..4 { sum[c]+=px[c]; }
                sumy+=yy; sum2+=yy*yy; count+=1.0;
            }}
            let mean=sumy/count; let variance=(sum2/count-mean*mean).max(0.0);
            if variance<best_var { best_var=variance; for c in 0..4 { best[c]=sum[c]/count; } }
        }
        let i=y*w+x; for c in 0..4 { frame[i][c]=src[i][c]*(1.0-mix)+best[c]*mix; }
    }}
    0
}
#[cfg(gpuimage_transform)]
fn render(frame:&mut [[f32;4]],w:usize,h:usize,p:&[f64])->i32 {
    let scale=p[0].clamp(0.2,2.5) as f32;
    let angle=(p[1] as f32).to_radians();
    let ox=p[2].clamp(-0.5,0.5) as f32*w as f32;
    let oy=p[3].clamp(-0.5,0.5) as f32*h as f32;
    let mix=p[4].clamp(0.0,1.0) as f32;
    let (sn,cs)=angle.sin_cos(); let cx=w as f32*0.5; let cy=h as f32*0.5;
    let src=frame.to_vec();
    for y in 0..h { for x in 0..w {
        let dx=(x as f32-cx)/scale; let dy=(y as f32-cy)/scale;
        let sx=cs*dx+sn*dy+cx-ox; let sy= -sn*dx+cs*dy+cy-oy;
        let q=sample(&src,w,h,sx,sy); let i=y*w+x;
        for c in 0..4 { frame[i][c]=src[i][c]*(1.0-mix)+q[c]*mix; }
    }}
    0
}


#[cfg(test)]
mod gpuimage_effect_tests {
    fn source_frame(w:usize,h:usize)->Vec<[f32;4]> {
        (0..h).flat_map(|y|(0..w).map(move |x|[0.12+x as f32/w as f32*0.72,0.08+y as f32/h as f32*0.7,0.15+(x+y) as f32/(w+h) as f32*0.65,1.0])).collect()
    }
    #[test]
    fn gpuimage_compat_effect_changes_finite_pixels() {
        let (w,h)=(32usize,32usize);
        let mut before=source_frame(w,h);
        // Sharpening is a high-frequency detail filter. A smooth linear gradient
        // contains almost no detail, so it is an invalid regression fixture.
        // Add a deterministic checker/edge pattern only for this test variant,
        // then clone it so the assertion compares renderer output to its input.
        #[cfg(gpuimage_sharpen)]
        {
            for y in 0..h {
                for x in 0..w {
                    let detail=if (x+y)%2==0 {0.16_f32} else {-0.16_f32};
                    let px=&mut before[y*w+x];
                    px[0]=(px[0]+detail).clamp(0.0,1.0);
                    px[1]=(px[1]-detail).clamp(0.0,1.0);
                    px[2]=(px[2]+detail*0.5).clamp(0.0,1.0);
                }
            }
        }
        let mut frame=before.clone();
        #[cfg(gpuimage_brightness)] {super::render(&mut frame,w,h,&[0.35]);}
        #[cfg(gpuimage_contrast)] {super::render(&mut frame,w,h,&[1.9]);}
        #[cfg(gpuimage_saturation)] {super::render(&mut frame,w,h,&[1.6]);}
        #[cfg(gpuimage_gamma)] {super::render(&mut frame,w,h,&[1.6]);}
        #[cfg(gpuimage_exposure)] {super::render(&mut frame,w,h,&[1.4]);}
        #[cfg(gpuimage_rgb)] {super::render(&mut frame,w,h,&[1.6,0.7,1.4]);}
        #[cfg(gpuimage_hue)] {super::render(&mut frame,w,h,&[120.0]);}
        #[cfg(gpuimage_white_balance)] {super::render(&mut frame,w,h,&[0.55,-0.25]);}
        #[cfg(gpuimage_monochrome)] {super::render(&mut frame,w,h,&[0.8,0.2,0.45,0.9,1.0]);}
        #[cfg(gpuimage_false_color)] {super::render(&mut frame,w,h,&[0.05,0.08,0.45,1.0,1.0,0.55,0.15,1.0,0.8]);}
        #[cfg(gpuimage_invert)] {super::render(&mut frame,w,h,&[0.8]);}
        #[cfg(gpuimage_solarize)] {super::render(&mut frame,w,h,&[0.45,0.8]);}
        #[cfg(gpuimage_vibrance)] {super::render(&mut frame,w,h,&[0.75]);}
        #[cfg(gpuimage_luminance_threshold)] {super::render(&mut frame,w,h,&[0.48,0.12]);}
        #[cfg(gpuimage_posterize)] {super::render(&mut frame,w,h,&[5.0]);}
        #[cfg(gpuimage_emboss)] {super::render(&mut frame,w,h,&[1.7,55.0]);}
        #[cfg(gpuimage_halftone)] {super::render(&mut frame,w,h,&[7.0,30.0]);}
        #[cfg(gpuimage_crosshatch)] {super::render(&mut frame,w,h,&[6.0,0.9]);}
        #[cfg(gpuimage_sobel)] {super::render(&mut frame,w,h,&[2.2,0.03]);}
        #[cfg(gpuimage_sketch)] {super::render(&mut frame,w,h,&[2.0,0.1]);}
        #[cfg(gpuimage_toon)] {super::render(&mut frame,w,h,&[5.0,2.0,0.05]);}
        #[cfg(gpuimage_box_blur)] {super::render(&mut frame,w,h,&[3.0,0.8]);}
        #[cfg(gpuimage_gaussian_blur)] {super::render(&mut frame,w,h,&[3.5,0.85]);}
        #[cfg(gpuimage_zoom_blur)] {super::render(&mut frame,w,h,&[0.4,0.55,0.8,16.0,0.9]);}
        #[cfg(gpuimage_swirl)] {super::render(&mut frame,w,h,&[0.48,0.48,0.48,100.0]);}
        #[cfg(gpuimage_bulge)] {super::render(&mut frame,w,h,&[0.5,0.5,0.55,0.8]);}
        #[cfg(gpuimage_sphere_refraction)] {super::render(&mut frame,w,h,&[0.5,0.5,0.28,1.1]);}
        #[cfg(gpuimage_sepia)] {super::render(&mut frame,w,h,&[0.9]);}
        #[cfg(gpuimage_levels)] {super::render(&mut frame,w,h,&[0.08,0.88,1.5,0.04,0.92]);}
        #[cfg(gpuimage_haze)] {super::render(&mut frame,w,h,&[0.45,0.2]);}
        #[cfg(gpuimage_highlight_shadow)] {super::render(&mut frame,w,h,&[0.7,-0.4]);}
        #[cfg(gpuimage_cga)] {super::render(&mut frame,w,h,&[2.0,0.9]);}
        #[cfg(gpuimage_laplacian)] {super::render(&mut frame,w,h,&[3.0,0.01]);}
        #[cfg(gpuimage_dilation)] {super::render(&mut frame,w,h,&[3.0]);}
        #[cfg(gpuimage_grayscale)] {super::render(&mut frame,w,h,&[0.8]);}
        #[cfg(gpuimage_pixelation)] {super::render(&mut frame,w,h,&[6.0,0.9]);}
        #[cfg(gpuimage_vignette)] {super::render(&mut frame,w,h,&[0.7,0.6,0.2]);}
        #[cfg(gpuimage_sharpen)] {super::render(&mut frame,w,h,&[1.2,1.8,0.01]);}
        #[cfg(gpuimage_color_balance)] {super::render(&mut frame,w,h,&[1.2,0.8,1.1]);}
        #[cfg(gpuimage_smooth_toon)] {super::render(&mut frame,w,h,&[7.0,1.8,0.12]);}
        #[cfg(gpuimage_glass_sphere)] {super::render(&mut frame,w,h,&[0.5,0.5,0.3,1.1,0.8]);}
        #[cfg(gpuimage_bilateral_blur)] {super::render(&mut frame,w,h,&[2.0,0.15,0.8]);}
        #[cfg(gpuimage_kuwahara)] {super::render(&mut frame,w,h,&[2.0,0.9]);}
        #[cfg(gpuimage_transform)] {super::render(&mut frame,w,h,&[1.15,20.0,0.03,-0.02,0.9]);}
        assert!(frame.iter().flatten().all(|v|v.is_finite()),"non-finite output");
        assert!(frame.iter().zip(&before).any(|(a,b)|(0..4).any(|c|(a[c]-b[c]).abs()>1.0e-4)),"filter did not change the image");
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn ec_render(pixels:i32,width:i32,height:i32,params:i32,nparams:i32,time:f64,_scale:f64)->i32 {
    if width<=0 || height<=0 || nparams<1 {return 1;}
    let Some(count)=(width as usize).checked_mul(height as usize) else {return 1;};
    if count==0 || count>16_000_000 {return 1;}
    let needed={
        #[cfg(gpuimage_brightness)] {1}
        #[cfg(gpuimage_contrast)] {1}
        #[cfg(gpuimage_saturation)] {1}
        #[cfg(gpuimage_gamma)] {1}
        #[cfg(gpuimage_exposure)] {1}
        #[cfg(gpuimage_rgb)] {3}
        #[cfg(gpuimage_hue)] {1}
        #[cfg(gpuimage_white_balance)] {2}
        #[cfg(gpuimage_monochrome)] {5}
        #[cfg(gpuimage_false_color)] {9}
        #[cfg(gpuimage_invert)] {1}
        #[cfg(gpuimage_solarize)] {2}
        #[cfg(gpuimage_vibrance)] {1}
        #[cfg(gpuimage_luminance_threshold)] {2}
        #[cfg(gpuimage_posterize)] {1}
        #[cfg(gpuimage_emboss)] {2}
        #[cfg(gpuimage_halftone)] {2}
        #[cfg(gpuimage_crosshatch)] {2}
        #[cfg(gpuimage_sobel)] {2}
        #[cfg(gpuimage_sketch)] {2}
        #[cfg(gpuimage_toon)] {3}
        #[cfg(gpuimage_box_blur)] {2}
        #[cfg(gpuimage_gaussian_blur)] {2}
        #[cfg(gpuimage_zoom_blur)] {5}
        #[cfg(gpuimage_swirl)] {4}
        #[cfg(gpuimage_bulge)] {4}
        #[cfg(gpuimage_sphere_refraction)] {4}
        #[cfg(gpuimage_sepia)] {1}
        #[cfg(gpuimage_levels)] {5}
        #[cfg(gpuimage_haze)] {2}
        #[cfg(gpuimage_highlight_shadow)] {2}
        #[cfg(gpuimage_cga)] {2}
        #[cfg(gpuimage_laplacian)] {2}
        #[cfg(gpuimage_dilation)] {1}
        #[cfg(gpuimage_grayscale)] {1}
        #[cfg(gpuimage_pixelation)] {2}
        #[cfg(gpuimage_vignette)] {3}
        #[cfg(gpuimage_sharpen)] {3}
        #[cfg(gpuimage_color_balance)] {3}
        #[cfg(gpuimage_smooth_toon)] {3}
        #[cfg(gpuimage_glass_sphere)] {5}
        #[cfg(gpuimage_bilateral_blur)] {3}
        #[cfg(gpuimage_kuwahara)] {2}
        #[cfg(gpuimage_transform)] {5}
    };
    if nparams<needed {return 1;}
    let values=unsafe{std::slice::from_raw_parts(params as *const f64,nparams as usize)};
    let frame=unsafe{std::slice::from_raw_parts_mut(pixels as *mut [f32;4],count)};
    let w=width as usize; let h=height as usize;
    #[cfg(gpuimage_brightness)] {render(frame,w,h,values)}
    #[cfg(gpuimage_contrast)] {render(frame,w,h,values)}
    #[cfg(gpuimage_saturation)] {render(frame,w,h,values)}
    #[cfg(gpuimage_gamma)] {render(frame,w,h,values)}
    #[cfg(gpuimage_exposure)] {render(frame,w,h,values)}
    #[cfg(gpuimage_rgb)] {render(frame,w,h,values)}
    #[cfg(gpuimage_hue)] {render(frame,w,h,values)}
    #[cfg(gpuimage_white_balance)] {render(frame,w,h,values)}
    #[cfg(gpuimage_monochrome)] {render(frame,w,h,values)}
    #[cfg(gpuimage_false_color)] {render(frame,w,h,values)}
    #[cfg(gpuimage_invert)] {render(frame,w,h,values)}
    #[cfg(gpuimage_solarize)] {render(frame,w,h,values)}
    #[cfg(gpuimage_vibrance)] {render(frame,w,h,values)}
    #[cfg(gpuimage_luminance_threshold)] {render(frame,w,h,values)}
    #[cfg(gpuimage_posterize)] {render(frame,w,h,values)}
    #[cfg(gpuimage_emboss)] {render(frame,w,h,values)}
    #[cfg(gpuimage_halftone)] {render(frame,w,h,values)}
    #[cfg(gpuimage_crosshatch)] {render(frame,w,h,values)}
    #[cfg(gpuimage_sobel)] {render(frame,w,h,values)}
    #[cfg(gpuimage_sketch)] {render(frame,w,h,values)}
    #[cfg(gpuimage_toon)] {render(frame,w,h,values)}
    #[cfg(gpuimage_box_blur)] {render(frame,w,h,values)}
    #[cfg(gpuimage_gaussian_blur)] {render(frame,w,h,values)}
    #[cfg(gpuimage_zoom_blur)] {render(frame,w,h,values)}
    #[cfg(gpuimage_swirl)] {render(frame,w,h,values)}
    #[cfg(gpuimage_bulge)] {render(frame,w,h,values)}
    #[cfg(gpuimage_sphere_refraction)] {render(frame,w,h,values)}
    #[cfg(gpuimage_sepia)] {render(frame,w,h,values)}
    #[cfg(gpuimage_levels)] {render(frame,w,h,values)}
    #[cfg(gpuimage_haze)] {render(frame,w,h,values)}
    #[cfg(gpuimage_highlight_shadow)] {render(frame,w,h,values)}
    #[cfg(gpuimage_cga)] {render(frame,w,h,values)}
    #[cfg(gpuimage_laplacian)] {render(frame,w,h,values)}
    #[cfg(gpuimage_dilation)] {render(frame,w,h,values)}
    #[cfg(gpuimage_grayscale)] {render(frame,w,h,values)}
    #[cfg(gpuimage_pixelation)] {render(frame,w,h,values)}
    #[cfg(gpuimage_vignette)] {render(frame,w,h,values)}
    #[cfg(gpuimage_sharpen)] {render(frame,w,h,values)}
    #[cfg(gpuimage_color_balance)] {render(frame,w,h,values)}
    #[cfg(gpuimage_smooth_toon)] {render(frame,w,h,values)}
    #[cfg(gpuimage_glass_sphere)] {render(frame,w,h,values)}
    #[cfg(gpuimage_bilateral_blur)] {render(frame,w,h,values)}
    #[cfg(gpuimage_kuwahara)] {render(frame,w,h,values)}
    #[cfg(gpuimage_transform)] {render(frame,w,h,values)}
}
