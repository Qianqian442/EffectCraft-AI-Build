#![allow(unsafe_code)]
//! Per-thread Android EGL/GLES3 executor for the Nova GLSL SDK.
use std::cell::RefCell;
use std::collections::{HashMap, VecDeque};
use std::ffi::{CStr, CString, c_char, c_void};
use std::ptr;

use crate::plugin::{PluginFrame, PluginParams};
use super::{NovaDefinition, PassSpec, TextureSource, UniformBinding, UniformKind};

type EGLDisplay = *mut c_void;
type EGLConfig = *mut c_void;
type EGLSurface = *mut c_void;
type EGLContext = *mut c_void;
type EGLBoolean = u32;
type EGLint = i32;
type GLenum = u32;
type GLuint = u32;
type GLint = i32;
type GLsizei = i32;
type GLchar = c_char;
type GLfloat = f32;

const EGL_NONE: EGLint = 0x3038;
const EGL_SURFACE_TYPE: EGLint = 0x3033;
const EGL_PBUFFER_BIT: EGLint = 0x0001;
const EGL_RENDERABLE_TYPE: EGLint = 0x3040;
const EGL_OPENGL_ES3_BIT_KHR: EGLint = 0x0040;
const EGL_RED_SIZE: EGLint = 0x3024;
const EGL_GREEN_SIZE: EGLint = 0x3023;
const EGL_BLUE_SIZE: EGLint = 0x3022;
const EGL_ALPHA_SIZE: EGLint = 0x3021;
const EGL_WIDTH: EGLint = 0x3057;
const EGL_HEIGHT: EGLint = 0x3056;
const EGL_CONTEXT_CLIENT_VERSION: EGLint = 0x3098;
const EGL_OPENGL_ES_API: u32 = 0x30A0;

const GL_EXTENSIONS: GLenum = 0x1F03;
const GL_VERTEX_SHADER: GLenum = 0x8B31;
const GL_FRAGMENT_SHADER: GLenum = 0x8B30;
const GL_COMPILE_STATUS: GLenum = 0x8B81;
const GL_LINK_STATUS: GLenum = 0x8B82;
const GL_INFO_LOG_LENGTH: GLenum = 0x8B84;
const GL_TEXTURE_2D: GLenum = 0x0DE1;
const GL_TEXTURE0: GLenum = 0x84C0;
const GL_TEXTURE_MIN_FILTER: GLenum = 0x2801;
const GL_TEXTURE_MAG_FILTER: GLenum = 0x2800;
const GL_TEXTURE_WRAP_S: GLenum = 0x2802;
const GL_TEXTURE_WRAP_T: GLenum = 0x2803;
const GL_LINEAR: GLint = 0x2601;
const GL_NEAREST: GLint = 0x2600;
const GL_CLAMP_TO_EDGE: GLint = 0x812F;
const GL_REPEAT: GLint = 0x2901;
const MAX_CACHED_IMAGE_TEXTURE_BYTES: u64 = 32 * 1024 * 1024;
const GL_RGBA32F: GLint = 0x8814;
const GL_RGBA8: GLint = 0x8058;
const GL_RGBA: GLenum = 0x1908;
const GL_FLOAT: GLenum = 0x1406;
const GL_UNSIGNED_BYTE: GLenum = 0x1401;
const GL_FRAMEBUFFER: GLenum = 0x8D40;
const GL_COLOR_ATTACHMENT0: GLenum = 0x8CE0;
const GL_FRAMEBUFFER_COMPLETE: GLenum = 0x8CD5;
const GL_TRIANGLES: GLenum = 0x0004;
const GL_COLOR_BUFFER_BIT: GLenum = 0x00004000;
const GL_PACK_ALIGNMENT: GLenum = 0x0D05;
const GL_UNPACK_ALIGNMENT: GLenum = 0x0CF5;
const GL_NO_ERROR: GLenum = 0;

#[link(name = "EGL")]
unsafe extern "C" {
    fn eglGetDisplay(native_display: *mut c_void) -> EGLDisplay;
    fn eglInitialize(display: EGLDisplay, major: *mut EGLint, minor: *mut EGLint) -> EGLBoolean;
    fn eglBindAPI(api: u32) -> EGLBoolean;
    fn eglChooseConfig(
        display: EGLDisplay,
        attributes: *const EGLint,
        configs: *mut EGLConfig,
        config_size: EGLint,
        num_config: *mut EGLint,
    ) -> EGLBoolean;
    fn eglCreatePbufferSurface(
        display: EGLDisplay,
        config: EGLConfig,
        attributes: *const EGLint,
    ) -> EGLSurface;
    fn eglCreateContext(
        display: EGLDisplay,
        config: EGLConfig,
        share_context: EGLContext,
        attributes: *const EGLint,
    ) -> EGLContext;
    fn eglMakeCurrent(
        display: EGLDisplay,
        draw: EGLSurface,
        read: EGLSurface,
        context: EGLContext,
    ) -> EGLBoolean;
    fn eglDestroySurface(display: EGLDisplay, surface: EGLSurface) -> EGLBoolean;
    fn eglDestroyContext(display: EGLDisplay, context: EGLContext) -> EGLBoolean;
}

#[link(name = "GLESv3")]
unsafe extern "C" {
    fn glGetString(name: GLenum) -> *const u8;
    fn glGetError() -> GLenum;
    fn glCreateShader(shader_type: GLenum) -> GLuint;
    fn glShaderSource(shader: GLuint, count: GLsizei, strings: *const *const GLchar, lengths: *const GLint);
    fn glCompileShader(shader: GLuint);
    fn glGetShaderiv(shader: GLuint, pname: GLenum, value: *mut GLint);
    fn glGetShaderInfoLog(shader: GLuint, size: GLsizei, length: *mut GLsizei, log: *mut GLchar);
    fn glDeleteShader(shader: GLuint);
    fn glCreateProgram() -> GLuint;
    fn glAttachShader(program: GLuint, shader: GLuint);
    fn glBindFragDataLocation(program: GLuint, color_number: GLuint, name: *const GLchar);
    fn glLinkProgram(program: GLuint);
    fn glGetProgramiv(program: GLuint, pname: GLenum, value: *mut GLint);
    fn glGetProgramInfoLog(program: GLuint, size: GLsizei, length: *mut GLsizei, log: *mut GLchar);
    fn glDeleteProgram(program: GLuint);
    fn glUseProgram(program: GLuint);
    fn glGetUniformLocation(program: GLuint, name: *const GLchar) -> GLint;
    fn glUniform1f(location: GLint, x: GLfloat);
    fn glUniform1i(location: GLint, x: GLint);
    fn glUniform2f(location: GLint, x: GLfloat, y: GLfloat);
    fn glUniform3f(location: GLint, x: GLfloat, y: GLfloat, z: GLfloat);
    fn glUniform4f(location: GLint, x: GLfloat, y: GLfloat, z: GLfloat, w: GLfloat);
    fn glUniformMatrix3fv(location: GLint, count: GLsizei, transpose: u8, value: *const GLfloat);
    fn glUniformMatrix4fv(location: GLint, count: GLsizei, transpose: u8, value: *const GLfloat);
    fn glGenTextures(count: GLsizei, textures: *mut GLuint);
    fn glBindTexture(target: GLenum, texture: GLuint);
    fn glTexParameteri(target: GLenum, pname: GLenum, value: GLint);
    fn glTexImage2D(
        target: GLenum,
        level: GLint,
        internal_format: GLint,
        width: GLsizei,
        height: GLsizei,
        border: GLint,
        format: GLenum,
        pixel_type: GLenum,
        pixels: *const c_void,
    );
    fn glDeleteTextures(count: GLsizei, textures: *const GLuint);
    fn glActiveTexture(texture: GLenum);
    fn glGenFramebuffers(count: GLsizei, framebuffers: *mut GLuint);
    fn glBindFramebuffer(target: GLenum, framebuffer: GLuint);
    fn glFramebufferTexture2D(
        target: GLenum,
        attachment: GLenum,
        texture_target: GLenum,
        texture: GLuint,
        level: GLint,
    );
    fn glCheckFramebufferStatus(target: GLenum) -> GLenum;
    fn glDeleteFramebuffers(count: GLsizei, framebuffers: *const GLuint);
    fn glViewport(x: GLint, y: GLint, width: GLsizei, height: GLsizei);
    fn glDrawBuffers(count: GLsizei, buffers: *const GLenum);
    fn glClearColor(red: GLfloat, green: GLfloat, blue: GLfloat, alpha: GLfloat);
    fn glClear(mask: GLenum);
    fn glDrawArrays(mode: GLenum, first: GLint, count: GLsizei);
    fn glPixelStorei(pname: GLenum, value: GLint);
    fn glReadPixels(
        x: GLint,
        y: GLint,
        width: GLsizei,
        height: GLsizei,
        format: GLenum,
        pixel_type: GLenum,
        pixels: *mut c_void,
    );
    fn glFinish();
    fn glGenVertexArrays(count: GLsizei, arrays: *mut GLuint);
    fn glBindVertexArray(array: GLuint);
    fn glDeleteVertexArrays(count: GLsizei, arrays: *const GLuint);
}

const VERTEX_SHADER: &str = r#"#version 300 es
precision highp float;
out vec2 acScreenNorm;
void main() {
    vec2 points[3] = vec2[3](
        vec2(-1.0, -1.0),
        vec2( 3.0, -1.0),
        vec2(-1.0,  3.0)
    );
    vec2 p = points[gl_VertexID];
    gl_Position = vec4(p, 0.0, 1.0);
    // The archive uses top-left, Y-down image coordinates.
    acScreenNorm = p * 0.5 + 0.5;
}
"#;

thread_local! {
    static GLES_STATE: RefCell<Option<GlesState>> = const { RefCell::new(None) };
}

pub(super) fn render(
    definition: &NovaDefinition,
    frame: &mut PluginFrame,
    params: &PluginParams,
    time: f64,
    frame_rate: f64,
    layer_duration: f64,
    progress: f64,
    layer_size: [f32; 2],
    layer_origin: [f32; 2],
    screen_geometry: Option<super::ScreenGeometry>,
) -> Result<(), String> {
    GLES_STATE.with(|cell| {
        let mut slot = cell
            .try_borrow_mut()
            .map_err(|_| "Nova GLES context is already borrowed on this thread".to_string())?;
        if slot.is_none() {
            *slot = Some(GlesState::new()?);
        }
        let state = slot
            .as_mut()
            .ok_or_else(|| "Nova GLES context could not be initialized".to_string())?;
        state.render(definition, frame, params, time, frame_rate, layer_duration, progress, layer_size, layer_origin, screen_geometry.as_ref())
    })
}

struct GlesState {
    display: EGLDisplay,
    surface: EGLSurface,
    context: EGLContext,
    vertex_shader: GLuint,
    vao: GLuint,
    programs: HashMap<usize, GLuint>,
    program_order: VecDeque<usize>,
    image_textures: HashMap<(usize, usize, u8), (GLuint, u64)>,
    image_texture_bytes: u64,
    float_fbo: bool,
    float_linear: bool,
}

impl GlesState {
    fn new() -> Result<Self, String> {
        unsafe {
            let display = eglGetDisplay(ptr::null_mut());
            if display.is_null() {
                return Err("eglGetDisplay returned EGL_NO_DISPLAY".to_string());
            }
            let mut major = 0;
            let mut minor = 0;
            if eglInitialize(display, &mut major, &mut minor) == 0 {
                return Err("eglInitialize failed".to_string());
            }
            if eglBindAPI(EGL_OPENGL_ES_API) == 0 {
                return Err("eglBindAPI(OpenGL ES) failed".to_string());
            }

            let config_attributes = [
                EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
                EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT_KHR,
                EGL_RED_SIZE, 8,
                EGL_GREEN_SIZE, 8,
                EGL_BLUE_SIZE, 8,
                EGL_ALPHA_SIZE, 8,
                EGL_NONE,
            ];
            let mut config: EGLConfig = ptr::null_mut();
            let mut config_count = 0;
            if eglChooseConfig(display, config_attributes.as_ptr(), &mut config, 1, &mut config_count) == 0
                || config_count == 0
                || config.is_null()
            {
                return Err("no EGL config supports an OpenGL ES 3 pbuffer".to_string());
            }

            let surface_attributes = [EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE];
            let surface = eglCreatePbufferSurface(display, config, surface_attributes.as_ptr());
            if surface.is_null() {
                return Err("eglCreatePbufferSurface failed".to_string());
            }
            let context_attributes = [EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE];
            let context = eglCreateContext(display, config, ptr::null_mut(), context_attributes.as_ptr());
            if context.is_null() {
                let _ = eglDestroySurface(display, surface);
                return Err("eglCreateContext(OpenGL ES 3) failed".to_string());
            }
            if eglMakeCurrent(display, surface, surface, context) == 0 {
                let _ = eglDestroyContext(display, context);
                let _ = eglDestroySurface(display, surface);
                return Err("eglMakeCurrent failed".to_string());
            }

            glPixelStorei(GL_PACK_ALIGNMENT, 1);
            glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
            let extensions_ptr = glGetString(GL_EXTENSIONS);
            let extensions = if extensions_ptr.is_null() {
                String::new()
            } else {
                CStr::from_ptr(extensions_ptr.cast::<c_char>()).to_string_lossy().into_owned()
            };
            let float_linear = extensions.split_whitespace().any(|e| e == "GL_OES_texture_float_linear");
            let float_supported = extensions.split_whitespace().any(|e| e == "GL_EXT_color_buffer_float");

            let vertex_shader = match compile_shader(GL_VERTEX_SHADER, VERTEX_SHADER) {
                Ok(shader) => shader,
                Err(error) => {
                    // Initialization has already made this context current. If the
                    // built-in vertex shader fails on a device/driver, release every
                    // EGL object here so the next effect invocation does not leak a
                    // fresh display context and pbuffer on every retry.
                    let _ = eglMakeCurrent(display, ptr::null_mut(), ptr::null_mut(), ptr::null_mut());
                    let _ = eglDestroyContext(display, context);
                    let _ = eglDestroySurface(display, surface);
                    return Err(error);
                }
            };
            let mut vao = 0;
            glGenVertexArrays(1, &mut vao);
            if vao == 0 {
                glDeleteShader(vertex_shader);
                let _ = eglMakeCurrent(display, ptr::null_mut(), ptr::null_mut(), ptr::null_mut());
                let _ = eglDestroyContext(display, context);
                let _ = eglDestroySurface(display, surface);
                return Err("glGenVertexArrays returned zero".to_string());
            }
            glBindVertexArray(vao);

            let mut state = Self {
                display,
                surface,
                context,
                vertex_shader,
                vao,
                programs: HashMap::new(),
                program_order: VecDeque::new(),
                image_textures: HashMap::new(),
                image_texture_bytes: 0,
                float_fbo: false,
                float_linear,
            };
            state.float_fbo = float_supported && state.probe_float_framebuffer();
            Ok(state)
        }
    }

    unsafe fn probe_float_framebuffer(&self) -> bool {
        unsafe {
            let mut texture = 0;
            let mut framebuffer = 0;
            glGenTextures(1, &mut texture);
            glBindTexture(GL_TEXTURE_2D, texture);
            glTexImage2D(
                GL_TEXTURE_2D, 0, GL_RGBA32F, 2, 2, 0, GL_RGBA, GL_FLOAT, ptr::null(),
            );
            glGenFramebuffers(1, &mut framebuffer);
            glBindFramebuffer(GL_FRAMEBUFFER, framebuffer);
            glFramebufferTexture2D(
                GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture, 0,
            );
            let complete = glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE;
            glBindFramebuffer(GL_FRAMEBUFFER, 0);
            glDeleteFramebuffers(1, &framebuffer);
            glDeleteTextures(1, &texture);
            let _ = glGetError();
            complete
        }
    }

    fn program_for(&mut self, definition: &NovaDefinition) -> Result<GLuint, String> {
        let key = definition.shader.as_ptr() as usize;
        if let Some(program) = self.programs.get(&key) {
            return Ok(*program);
        }
        unsafe {
            let fragment = compile_shader(GL_FRAGMENT_SHADER, definition.shader)?;
            let program = glCreateProgram();
            if program == 0 {
                glDeleteShader(fragment);
                return Err("glCreateProgram returned zero".to_string());
            }
            glAttachShader(program, self.vertex_shader);
            glAttachShader(program, fragment);
            let output = CString::new("fragColor").map_err(|e| e.to_string())?;
            glBindFragDataLocation(program, 0, output.as_ptr());
            glLinkProgram(program);
            glDeleteShader(fragment);

            let mut linked = 0;
            glGetProgramiv(program, GL_LINK_STATUS, &mut linked);
            if linked == 0 {
                let message = program_log(program);
                glDeleteProgram(program);
                return Err(format!("GLSL link failed: {message}"));
            }

            self.programs.insert(key, program);
            self.program_order.push_back(key);
            while self.program_order.len() > 20 {
                if let Some(old_key) = self.program_order.pop_front() {
                    if let Some(old_program) = self.programs.remove(&old_key) {
                        glDeleteProgram(old_program);
                    }
                }
            }
            Ok(program)
        }
    }

    fn render(
        &mut self,
        definition: &NovaDefinition,
        frame: &mut PluginFrame,
        params: &PluginParams,
        time: f64,
        frame_rate: f64,
        layer_duration: f64,
        progress: f64,
        layer_size: [f32; 2],
        layer_origin: [f32; 2],
        screen_geometry: Option<&super::ScreenGeometry>,
    ) -> Result<(), String> {
        let width = frame.width;
        let height = frame.height;
        if width == 0 || height == 0 {
            return Err("Nova effect received an empty frame".to_string());
        }
        let pixel_count = (width as usize)
            .checked_mul(height as usize)
            .ok_or_else(|| "Nova frame dimensions overflow".to_string())?;
        if frame.pixels.len() != pixel_count {
            return Err("Nova frame buffer size does not match its dimensions".to_string());
        }
        if definition.passes.is_empty() {
            return Err("Nova effect has no render passes".to_string());
        }
        let needs_screen_mapping = definition.uniforms.iter().any(|binding| matches!(
            binding.name,
            "acParaTela" | "acCentroDaCamada" | "acCentroDaCamadaNorm"
                | "acTamanhoDaTela" | "acTamanhoDaCamada" | "acEntradaAlemDaTela"
                | "acScreenSize" | "acLayerCenter" | "acLayerCenterNorm"
                | "acLayerSize" | "acLayerSizeNorm" | "acCamera3D"
                | "acCaixaDoTexto" | "acTamanhoDoTexto"
        ));
        if needs_screen_mapping && screen_geometry.is_none() {
            return Err("Nova screen-space effect requires the renderer's real layer-to-composition transform".to_string());
        }
        let needs_location = definition.uniforms.iter().any(|binding| matches!(
            binding.name, "acCentroDaCamada" | "acCentroDaCamadaNorm" | "acLayerCenter" | "acLayerCenterNorm"
        ));
        if needs_location && screen_geometry.and_then(|g| g.layer_location_norm).is_none() {
            return Err("Nova screen-space effect requires the layer's real animated anchor position".to_string());
        }
        let needs_velocity = definition.uniforms.iter().any(|binding| binding.name == "acVelocity");
        if needs_velocity && screen_geometry.and_then(|g| g.layer_velocity).is_none() {
            return Err("Nova motion effect requires the layer's real per-frame velocity".to_string());
        }
        let needs_vox_camera = definition.uniforms.iter().any(|binding| binding.name == "acCamera3D");
        if needs_vox_camera && screen_geometry.and_then(|g| g.active_camera_layer) != Some(false) {
            return Err("Vox Pattern currently supports its built-in camera only; an active or unknown composition camera requires a real inverse view-projection adapter".to_string());
        }
        let needs_markr_text = definition.uniforms.iter().any(|binding| matches!(
            binding.name, "acCaixaDoTexto" | "acTamanhoDoTexto"
        ));
        if needs_markr_text && (
            screen_geometry.and_then(|g| g.text_box_norm).is_none()
                || screen_geometry.and_then(|g| g.text_size).is_none()
        ) {
            return Err("MARKr requires the current text layer's animated glyph bounds and font size".to_string());
        }
        if should_skip(definition.passes.last().ok_or_else(|| "missing final pass".to_string())?, params) {
            return Ok(());
        }
        let requires_float_target = definition.passes.iter()
            .flat_map(|pass| pass.targets.iter())
            .any(|target| definition.textures.iter().any(|texture| {
                texture.name == *target
                    && texture.requires_float
                    && matches!(texture.source, TextureSource::Buffer)
            }));
        if requires_float_target && !self.float_fbo {
            return Err(
                "Nova effect requires a high-precision intermediate render target, but this device does not support float color attachments."
                    .to_string(),
            );
        }
        if definition.textures.iter().any(|texture| {
            texture.requires_float && matches!(texture.source, TextureSource::Image(_))
        }) {
            return Err(
                "Nova declares a high-precision image sampler, but bundled image textures are decoded and uploaded as RGBA8."
                    .to_string(),
            );
        }
        if !self.float_linear && definition.textures.iter().any(|texture| {
            matches!(texture.source, TextureSource::Buffer)
                && matches!(texture.filter, super::TextureFilter::Linear)
        }) {
            return Err(
                "Nova effect requires linear sampling from an RGBA32F input/buffer texture, but this device does not support float-texture linear filtering."
                    .to_string(),
            );
        }
        let pass_dimensions: Vec<(u32, u32)> = definition.passes.iter().map(|pass| {
            let fixed_dimensions = pass.targets.first().and_then(|target| {
                definition.textures.iter().find(|texture| texture.name == *target)
            });
            if let Some(texture) = fixed_dimensions {
                if texture.width > 0 && texture.height > 0 {
                    return (texture.width, texture.height);
                }
            }
            (scaled_dimension(width, pass.scale), scaled_dimension(height, pass.scale))
        }).collect();
        let image_dimensions: Vec<(u32, u32)> = definition.textures.iter().filter_map(|texture| {
            match texture.source {
                TextureSource::Image(_) => Some((texture.width, texture.height)),
                TextureSource::Buffer => None,
            }
        }).collect();
        // The input upload is always RGBA32F. Only intermediate FBOs fall
        // back to RGBA8 when float color-renderable storage is unavailable.
        let input_bytes_per_pixel = 16;
        let output_bytes_per_pixel = if self.float_fbo { 16 } else { 4 };
        let input_texture_count = definition.textures.iter()
            .filter(|texture| matches!(texture.source, TextureSource::Buffer))
            .map(|texture| texture.filter)
            .collect::<std::collections::HashSet<_>>()
            .len();
        if !super::nova_texture_allocation_is_safe(
            width,
            height,
            &pass_dimensions,
            &image_dimensions,
            input_texture_count,
            input_bytes_per_pixel,
            output_bytes_per_pixel,
        ) {
            return Err(
                "Nova multi-pass effect exceeds the safe Android GPU-memory budget at this resolution; lower the preview resolution."
                    .to_string(),
            );
        }

        unsafe {
            if eglMakeCurrent(self.display, self.surface, self.surface, self.context) == 0 {
                return Err("could not make the Nova GLES context current".to_string());
            }
            glBindVertexArray(self.vao);
            glPixelStorei(GL_PACK_ALIGNMENT, 1);
            glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
        }

        let program = self.program_for(definition)?;
        self.prepare_image_texture_cache(definition)?;
        let mut temp = TempObjects::default();

        let mut straight = Vec::with_capacity(pixel_count * 4);
        for pixel in frame.pixels.iter() {
            let alpha = pixel[3];
            if alpha > 1e-7 {
                straight.extend([pixel[0] / alpha, pixel[1] / alpha, pixel[2] / alpha, alpha]);
            } else {
                straight.extend([0.0, 0.0, 0.0, alpha]);
            }
        }

        let input_filter = definition.textures.iter()
            .find(|texture| texture.name == "inputImg")
            .map(|texture| texture.filter)
            .unwrap_or(super::TextureFilter::Default);
        let input_texture = self.create_input_texture(width, height, &straight, input_filter, &mut temp)?;
        // Before a Buffer target is first written, Nova resolves it to the current
        // input image. GLES filtering belongs to the texture object, so separately
        // filtered Buffer aliases need separate input texture objects.
        let mut initial_buffer_inputs: HashMap<super::TextureFilter, GLuint> = HashMap::new();
        initial_buffer_inputs.insert(input_filter, input_texture);
        let mut buffers: HashMap<&'static str, GLuint> = HashMap::new();
        for texture in definition.textures {
            let resolved = match texture.source {
                TextureSource::Buffer => {
                    if let Some(existing) = initial_buffer_inputs.get(&texture.filter) {
                        *existing
                    } else {
                        let variant = self.create_input_texture(
                            width, height, &straight, texture.filter, &mut temp
                        )?;
                        initial_buffer_inputs.insert(texture.filter, variant);
                        variant
                    }
                }
                TextureSource::Image(encoded) => self.cached_image_texture(
                    encoded, texture.filter, texture.width, texture.height
                )?,
            };
            let _ = texture.scale;
            buffers.entry(texture.name).or_insert(resolved);
        }

        let mut final_output: Option<(GLuint, GLuint)> = None;
        for (pass_index, pass) in definition.passes.iter().enumerate() {
            if should_skip(pass, params) {
                for target in pass.targets {
                    buffers.entry(target).or_insert(input_texture);
                }
                continue;
            }

            let (pass_width, pass_height) = pass_dimensions[pass_index];
            let target_texture = pass.targets.first().and_then(|target| {
                definition.textures.iter().find(|texture| texture.name == *target)
            });
            let filter = target_texture.map(|texture| texture.filter).unwrap_or(super::TextureFilter::Default);
            let requires_float = target_texture.map(|texture| texture.requires_float).unwrap_or(false);
            let output_texture = self.create_empty_texture(
                pass_width,
                pass_height,
                filter,
                requires_float,
                &mut temp,
            )?;
            let framebuffer = self.create_framebuffer(output_texture, pass_width, pass_height, &mut temp)?;

            unsafe {
                glBindFramebuffer(GL_FRAMEBUFFER, framebuffer);
                glViewport(0, 0, pass_width as GLsizei, pass_height as GLsizei);
                glClearColor(0.0, 0.0, 0.0, 0.0);
                glClear(GL_COLOR_BUFFER_BIT);
                glUseProgram(program);
            }

            self.bind_textures(definition, program, input_texture, &buffers)?;
            self.set_uniforms(
                definition,
                program,
                params,
                width,
                height,
                pass_width,
                pass_height,
                time,
                frame_rate,
                layer_duration,
                pass_index as i32,
                frame.scale,
                progress,
                layer_size,
                layer_origin,
                screen_geometry,
            );

            unsafe {
                glDrawArrays(GL_TRIANGLES, 0, 3);
            }
            // Do not let a failed driver draw silently flow into later passes as a
            // seemingly valid texture. This is especially important on mobile GLES
            // implementations where FBO completeness alone does not guarantee that
            // the draw completed successfully.
            check_gl("rendering Nova multi-pass stage")?;
            if pass.targets.is_empty() {
                final_output = Some((output_texture, framebuffer));
            } else {
                for target in pass.targets {
                    buffers.insert(target, output_texture);
                }
            }
        }

        let (output_texture, framebuffer) = final_output
            .ok_or_else(|| "Nova pass chain did not produce a final output".to_string())?;
        let _ = output_texture;

        unsafe {
            glBindFramebuffer(GL_FRAMEBUFFER, framebuffer);
            glFinish();
        }

        if self.float_fbo {
            let mut rendered = vec![0.0f32; pixel_count * 4];
            unsafe {
                glReadPixels(
                    0, 0, width as GLsizei, height as GLsizei,
                    GL_RGBA, GL_FLOAT, rendered.as_mut_ptr().cast::<c_void>(),
                );
            }
            check_gl("reading Nova multi-pass float output")?;
            for (pixel, rgba) in frame.pixels.iter_mut().zip(rendered.chunks_exact(4)) {
                let alpha = rgba[3];
                *pixel = [rgba[0] * alpha, rgba[1] * alpha, rgba[2] * alpha, alpha];
            }
        } else {
            let mut rendered = vec![0u8; pixel_count * 4];
            unsafe {
                glReadPixels(
                    0, 0, width as GLsizei, height as GLsizei,
                    GL_RGBA, GL_UNSIGNED_BYTE, rendered.as_mut_ptr().cast::<c_void>(),
                );
            }
            check_gl("reading Nova multi-pass output")?;
            for (pixel, rgba) in frame.pixels.iter_mut().zip(rendered.chunks_exact(4)) {
                let red = rgba[0] as f32 / 255.0;
                let green = rgba[1] as f32 / 255.0;
                let blue = rgba[2] as f32 / 255.0;
                let alpha = rgba[3] as f32 / 255.0;
                *pixel = [red * alpha, green * alpha, blue * alpha, alpha];
            }
        }

        unsafe {
            glBindFramebuffer(GL_FRAMEBUFFER, 0);
            glUseProgram(0);
        }
        Ok(())
    }

    fn prepare_image_texture_cache(&mut self, definition: &NovaDefinition) -> Result<(), String> {
        let mut required = 0u64;
        let mut missing = 0u64;
        let mut seen = std::collections::HashSet::new();
        for spec in definition.textures {
            let TextureSource::Image(encoded) = spec.source else { continue };
            let key = (encoded.as_ptr() as usize, encoded.len(), image_filter_key(spec.filter));
            if !seen.insert(key) { continue; }
            let bytes = u64::from(spec.width)
                .checked_mul(u64::from(spec.height))
                .and_then(|pixels| pixels.checked_mul(4))
                .ok_or_else(|| "Nova image texture cache size overflow".to_string())?;
            if spec.width == 0 || spec.height == 0 || spec.width > 2048 || spec.height > 2048
                || u64::from(spec.width) * u64::from(spec.height) > 4 * 1024 * 1024
                || bytes > 16 * 1024 * 1024 {
                return Err("Nova image texture cache entry exceeds its dimension budget".to_string());
            }
            required = required.checked_add(bytes)
                .ok_or_else(|| "Nova image texture cache total overflow".to_string())?;
            if !self.image_textures.contains_key(&key) {
                missing = missing.checked_add(bytes)
                    .ok_or_else(|| "Nova image texture cache total overflow".to_string())?;
            }
        }
        if required > MAX_CACHED_IMAGE_TEXTURE_BYTES {
            return Err("Nova effect image textures exceed the 32 MiB per-effect cache budget".to_string());
        }
        if self.image_texture_bytes.saturating_add(missing) > MAX_CACHED_IMAGE_TEXTURE_BYTES {
            self.clear_image_texture_cache();
        }
        Ok(())
    }

    fn cached_image_texture(
        &mut self,
        encoded: &'static [u8],
        filter: super::TextureFilter,
        expected_width: u32,
        expected_height: u32,
    ) -> Result<GLuint, String> {
        let key = (encoded.as_ptr() as usize, encoded.len(), image_filter_key(filter));
        if let Some((texture, _)) = self.image_textures.get(&key) {
            return Ok(*texture);
        }
        let (texture, bytes) = self.create_image_texture(encoded, filter, expected_width, expected_height)?;
        if self.image_texture_bytes.saturating_add(bytes) > MAX_CACHED_IMAGE_TEXTURE_BYTES {
            unsafe { glDeleteTextures(1, &texture); }
            return Err("Nova image texture cache budget changed during upload".to_string());
        }
        self.image_textures.insert(key, (texture, bytes));
        self.image_texture_bytes += bytes;
        Ok(texture)
    }

    fn clear_image_texture_cache(&mut self) {
        if self.image_textures.is_empty() {
            self.image_texture_bytes = 0;
            return;
        }
        let mut textures: Vec<GLuint> = self.image_textures.values().map(|(texture, _)| *texture).collect();
        unsafe { glDeleteTextures(textures.len() as GLsizei, textures.as_mut_ptr()); }
        self.image_textures.clear();
        self.image_texture_bytes = 0;
    }

    fn create_image_texture(
        &self,
        encoded: &'static [u8],
        filter: super::TextureFilter,
        expected_width: u32,
        expected_height: u32,
    ) -> Result<(GLuint, u64), String> {
        let decoded = image::load_from_memory(encoded)
            .map_err(|error| format!("decoding Nova image texture failed: {error}"))?;
        let rgba = decoded.to_rgba8();
        let width = rgba.width();
        let height = rgba.height();
        if width == 0 || height == 0 || width > 2048 || height > 2048
            || width != expected_width || height != expected_height
            || u64::from(width) * u64::from(height) > 4 * 1024 * 1024
        {
            return Err(format!("Nova image texture dimensions do not match the bounded manifest: {width}x{height}"));
        }
        unsafe {
            let mut texture = 0;
            glGenTextures(1, &mut texture);
            if texture == 0 {
                return Err("glGenTextures failed for Nova image texture".to_string());
            }
            glBindTexture(GL_TEXTURE_2D, texture);
            texture_parameters(resolve_texture_filter(filter, GL_LINEAR));
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT);
            glTexImage2D(
                GL_TEXTURE_2D,
                0,
                GL_RGBA8,
                width as GLsizei,
                height as GLsizei,
                0,
                GL_RGBA,
                GL_UNSIGNED_BYTE,
                rgba.as_raw().as_ptr().cast::<c_void>(),
            );
            if let Err(error) = check_gl("uploading Nova image texture") {
                glDeleteTextures(1, &texture);
                return Err(error);
            }
            let bytes = u64::from(width) * u64::from(height) * 4;
            Ok((texture, bytes))
        }
    }

    fn create_input_texture(
        &self,
        width: u32,
        height: u32,
        pixels: &[f32],
        filter: super::TextureFilter,
        temp: &mut TempObjects,
    ) -> Result<GLuint, String> {
        unsafe {
            let mut texture = 0;
            glGenTextures(1, &mut texture);
            if texture == 0 {
                return Err("glGenTextures failed for Nova input".to_string());
            }
            temp.textures.push(texture);
            glBindTexture(GL_TEXTURE_2D, texture);
            let fallback_filter = if self.float_linear { GL_LINEAR } else { GL_NEAREST };
            texture_parameters(resolve_texture_filter(filter, fallback_filter));
            glTexImage2D(
                GL_TEXTURE_2D,
                0,
                GL_RGBA32F,
                width as GLsizei,
                height as GLsizei,
                0,
                GL_RGBA,
                GL_FLOAT,
                pixels.as_ptr().cast::<c_void>(),
            );
            check_gl("uploading Nova input texture")?;
            Ok(texture)
        }
    }

    fn create_empty_texture(
        &self,
        width: u32,
        height: u32,
        filter: super::TextureFilter,
        requires_float: bool,
        temp: &mut TempObjects,
    ) -> Result<GLuint, String> {
        if requires_float && !self.float_fbo {
            return Err("Nova intermediate texture explicitly requires float precision".to_string());
        }
        unsafe {
            let mut texture = 0;
            glGenTextures(1, &mut texture);
            if texture == 0 {
                return Err("glGenTextures failed for Nova output".to_string());
            }
            temp.textures.push(texture);
            glBindTexture(GL_TEXTURE_2D, texture);
            let fallback_filter = if self.float_fbo && self.float_linear { GL_LINEAR } else { GL_NEAREST };
            texture_parameters(resolve_texture_filter(filter, fallback_filter));
            let internal = if self.float_fbo { GL_RGBA32F } else { GL_RGBA8 };
            let pixel_type = if self.float_fbo { GL_FLOAT } else { GL_UNSIGNED_BYTE };
            glTexImage2D(
                GL_TEXTURE_2D,
                0,
                internal,
                width as GLsizei,
                height as GLsizei,
                0,
                GL_RGBA,
                pixel_type,
                ptr::null(),
            );
            check_gl("allocating Nova pass texture")?;
            Ok(texture)
        }
    }

    fn create_framebuffer(
        &self,
        texture: GLuint,
        width: u32,
        height: u32,
        temp: &mut TempObjects,
    ) -> Result<GLuint, String> {
        let _ = (width, height);
        unsafe {
            let mut framebuffer = 0;
            glGenFramebuffers(1, &mut framebuffer);
            if framebuffer == 0 {
                return Err("glGenFramebuffers failed for Nova pass".to_string());
            }
            temp.framebuffers.push(framebuffer);
            glBindFramebuffer(GL_FRAMEBUFFER, framebuffer);
            glFramebufferTexture2D(
                GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture, 0,
            );
            let draw_buffer = GL_COLOR_ATTACHMENT0;
            glDrawBuffers(1, &draw_buffer);
            if glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE {
                return Err("Nova pass framebuffer is incomplete".to_string());
            }
            check_gl("creating Nova pass framebuffer")?;
            Ok(framebuffer)
        }
    }

    fn bind_textures(
        &self,
        definition: &NovaDefinition,
        program: GLuint,
        input_texture: GLuint,
        buffers: &HashMap<&'static str, GLuint>,
    ) -> Result<(), String> {
        let mut unit = 0u32;
        for binding in definition.uniforms {
            if !matches!(binding.kind, UniformKind::Sampler2D) {
                continue;
            }
            let name = CString::new(binding.name).map_err(|e| e.to_string())?;
            let location = unsafe { glGetUniformLocation(program, name.as_ptr()) };
            if location < 0 {
                continue;
            }
            let texture = match binding.texture_source {
                Some(TextureSource::Buffer | TextureSource::Image(_)) => {
                    buffers.get(binding.name).copied().unwrap_or(input_texture)
                }
                None => input_texture,
            };
            unsafe {
                glActiveTexture(GL_TEXTURE0 + unit);
                glBindTexture(GL_TEXTURE_2D, texture);
                glUniform1i(location, unit as GLint);
            }
            unit += 1;
        }
        Ok(())
    }

    #[allow(clippy::too_many_arguments)]
    fn set_uniforms(
        &self,
        definition: &NovaDefinition,
        program: GLuint,
        params: &PluginParams,
        frame_width: u32,
        frame_height: u32,
        pass_width: u32,
        pass_height: u32,
        time: f64,
        frame_rate: f64,
        layer_duration: f64,
        pass_index: i32,
        scale: f64,
        progress: f64,
        layer_size: [f32; 2],
        layer_origin: [f32; 2],
        screen_geometry: Option<&super::ScreenGeometry>,
    ) {
        for binding in definition.uniforms {
            if matches!(binding.kind, UniformKind::Sampler2D) {
                continue;
            }
            let Ok(name) = CString::new(binding.name) else {
                continue;
            };
            let location = unsafe { glGetUniformLocation(program, name.as_ptr()) };
            if location < 0 {
                continue;
            }
            let width = frame_width as f32;
            let height = frame_height as f32;
            let out_width = pass_width as f32;
            let out_height = pass_height as f32;
            unsafe {
                match binding.name {
                    "acScreenSize" => {
                        if let Some(g) = screen_geometry { glUniform2f(location, g.composition_size[0], g.composition_size[1]); }
                        else { glUniform2f(location, width, height); }
                    },
                    "acPreviewSize" => glUniform2f(location, width, height),
                    "acResolution" | "iResolution" => glUniform2f(location, out_width, out_height),
                    "acTexelSize" => glUniform2f(location, 1.0 / out_width, 1.0 / out_height),
                    "acTime" => glUniform1f(location, time as f32),
                    "acFrameDuration" => glUniform1f(location, (1.0 / frame_rate.max(1.0)) as f32),
                    "acDuracaoDaCamada" => glUniform1f(location, layer_duration as f32),
                    "acIterationCount" => glUniform1i(location, 1),
                    "acProgress" => glUniform1f(location, progress.clamp(0.0, 1.0) as f32),
                    "acAspect" => {
                        if let Some(g) = screen_geometry { glUniform1f(location, g.composition_size[0] / g.composition_size[1].max(1.0)); }
                        else { glUniform1f(location, width / height.max(1.0)); }
                    },
                    "acEscalaDePixel" => glUniform1f(location, scale as f32),
                    "acPass" => glUniform1i(location, pass_index),
                    "acRascunho" => glUniform1i(location, 0),
                    "acLayerSize" => {
                        if let Some(g) = screen_geometry { glUniform2f(location, g.layer_size_pixels[0], g.layer_size_pixels[1]); }
                        else { glUniform2f(location, width, height); }
                    },
                    "acLayerCenter" => {
                        if let Some(p) = screen_geometry.and_then(|g| g.layer_location_pixels) { glUniform2f(location, p[0], p[1]); }
                    },
                    "acTamanhoDaTela" => {
                        if let Some(g) = screen_geometry { glUniform2f(location, g.composition_size[0], g.composition_size[1]); }
                    },
                    "acTamanhoDaCamada" => {
                        if let Some(g) = screen_geometry { glUniform2f(location, g.layer_size_pixels[0], g.layer_size_pixels[1]); }
                    },
                    "acCentroDaCamada" | "acCentroDaCamadaNorm" => {
                        if let Some(p) = screen_geometry.and_then(|g| g.layer_location_norm) { glUniform2f(location, p[0], p[1]); }
                    },
                    "acVelocity" => {
                        if let Some(v) = screen_geometry.and_then(|g| g.layer_velocity) { glUniform2f(location, v[0], v[1]); }
                    },
                    "acEntradaAlemDaTela" => {
                        if let Some(g) = screen_geometry { glUniform2f(location, g.input_expansion[0], g.input_expansion[1]); }
                    },
                    "acEntradaDePe" => {
                        if let Some(g) = screen_geometry { glUniform1i(location, if g.input_upright { 1 } else { 0 }); }
                    },
                    "acParaTela" => {
                        if let Some(g) = screen_geometry { glUniformMatrix3fv(location, 1, 0, g.transform.as_ptr()); }
                    },
                    // Source SDK center is normalized to the current buffer, with Y pointing up.
                    "acLayerCenterNorm" => {
                        if let Some(p) = screen_geometry.and_then(|g| g.layer_location_norm) { glUniform2f(location, p[0], p[1]); }
                    },
                    "acLayerSizeNorm" => {
                        if let Some(g) = screen_geometry { glUniform2f(location, g.layer_size_norm[0], g.layer_size_norm[1]); }
                        else { glUniform2f(location, layer_size[0], layer_size[1]); }
                    },
                    "acCamada" => glUniform2f(location, layer_size[0], layer_size[1]),
                    "acCamadaOrigem" => glUniform2f(location, layer_origin[0], layer_origin[1]),
                    "acCaixaDoTexto" => {
                        if let Some(b) = screen_geometry.and_then(|g| g.text_box_norm) {
                            glUniform4f(location, b[0], b[1], b[2], b[3]);
                        }
                    },
                    "acTamanhoDoTexto" => {
                        if let Some(size) = screen_geometry.and_then(|g| g.text_size) {
                            glUniform1f(location, size);
                        }
                    },
                    "acCamera3D" => glUniform1i(location, 0),
                    "acCameraInvVP" => {
                        // This identity sentinel is never consumed while acCamera3D is zero.
                        let identity = [
                            1.0, 0.0, 0.0, 0.0,
                            0.0, 1.0, 0.0, 0.0,
                            0.0, 0.0, 1.0, 0.0,
                            0.0, 0.0, 0.0, 1.0,
                        ];
                        glUniformMatrix4fv(location, 1, 0, identity.as_ptr());
                    },
                    "acCameraOlho" | "acCameraOlhoNova" => glUniform3f(location, 0.0, 0.0, 0.0),
                    "acLayerToScreen" => {
                        let identity = [
                            1.0, 0.0, 0.0, 0.0,
                            0.0, 1.0, 0.0, 0.0,
                            0.0, 0.0, 1.0, 0.0,
                            0.0, 0.0, 0.0, 1.0,
                        ];
                        glUniformMatrix4fv(location, 1, 0, identity.as_ptr());
                    }
                    _ => self.set_parameter_uniform(location, binding, params, width, height),
                }
            }
        }
    }

    unsafe fn set_parameter_uniform(
        &self,
        location: GLint,
        binding: &UniformBinding,
        params: &PluginParams,
        width: f32,
        height: f32,
    ) {
        unsafe {
            match binding.kind {
                UniformKind::Float => {
                    let value = binding.params.first().map(|id| params.f(id)).unwrap_or(0.0);
                    glUniform1f(location, value as f32);
                }
                UniformKind::Int => {
                    let value = binding.params.first().map(|id| params.f(id)).unwrap_or(0.0);
                    glUniform1i(location, value.round() as GLint);
                }
                UniformKind::Bool => {
                    let value = binding.params.first().map(|id| params.b(id)).unwrap_or(false);
                    glUniform1i(location, if value { 1 } else { 0 });
                }
                UniformKind::Vec2 => {
                    if let Some(id) = binding.params.first() {
                        let point = params.point(id);
                        glUniform2f(
                            location,
                            point[0] as f32 / width.max(1.0),
                            point[1] as f32 / height.max(1.0),
                        );
                    } else {
                        glUniform2f(location, 0.0, 0.0);
                    }
                }
                UniformKind::Vec3 => {
                    let x = binding.params.first().map(|id| params.f(id)).unwrap_or(0.0) as f32;
                    let y = binding.params.get(1).map(|id| params.f(id)).unwrap_or(0.0) as f32;
                    let z = binding.params.get(2).map(|id| params.f(id)).unwrap_or(0.0) as f32;
                    glUniform3f(location, x, y, z);
                }
                UniformKind::Vec4 => {
                    if let Some(id) = binding.params.first() {
                        let color = params.color(id);
                        glUniform4f(location, color[0] as f32, color[1] as f32, color[2] as f32, color[3] as f32);
                    } else {
                        glUniform4f(location, 0.0, 0.0, 0.0, 0.0);
                    }
                }
                UniformKind::Mat3 | UniformKind::Mat4 | UniformKind::Sampler2D => {}
            }
        }
    }
}

impl Drop for GlesState {
    fn drop(&mut self) {
        unsafe {
            let programs: Vec<GLuint> = self.programs.values().copied().collect();
            for program in programs {
                glDeleteProgram(program);
            }
            glDeleteVertexArrays(1, &self.vao);
            let mut image_textures: Vec<GLuint> = self.image_textures.values().map(|(texture, _)| *texture).collect();
            if !image_textures.is_empty() {
                glDeleteTextures(image_textures.len() as GLsizei, image_textures.as_mut_ptr());
            }
            glDeleteShader(self.vertex_shader);
            let _ = eglMakeCurrent(self.display, ptr::null_mut(), ptr::null_mut(), ptr::null_mut());
            let _ = eglDestroyContext(self.display, self.context);
            let _ = eglDestroySurface(self.display, self.surface);
        }
    }
}

#[derive(Default)]
struct TempObjects {
    textures: Vec<GLuint>,
    framebuffers: Vec<GLuint>,
}

impl Drop for TempObjects {
    fn drop(&mut self) {
        unsafe {
            if !self.framebuffers.is_empty() {
                glDeleteFramebuffers(self.framebuffers.len() as GLsizei, self.framebuffers.as_ptr());
            }
            if !self.textures.is_empty() {
                glDeleteTextures(self.textures.len() as GLsizei, self.textures.as_ptr());
            }
        }
    }
}

fn scaled_dimension(value: u32, scale: f32) -> u32 {
    ((value as f32 * scale).round() as u32).max(1)
}

fn should_skip(pass: &PassSpec, params: &PluginParams) -> bool {
    if pass.skip_if_zero.iter().any(|id| params.f(id).abs() <= 1e-12) {
        return true;
    }
    if pass.skip_if_equal.len() >= 2 {
        let first = params.f(pass.skip_if_equal[0]);
        if pass.skip_if_equal.iter().skip(1).all(|id| (params.f(id) - first).abs() <= 1e-9) {
            return true;
        }
    }
    if pass.skip_if_different.len() >= 2 {
        let first = params.f(pass.skip_if_different[0]);
        if pass.skip_if_different.iter().skip(1).any(|id| (params.f(id) - first).abs() > 1e-9) {
            return true;
        }
    }
    false
}

fn image_filter_key(filter: super::TextureFilter) -> u8 {
    match filter {
        super::TextureFilter::Default => 0,
        super::TextureFilter::Nearest => 1,
        super::TextureFilter::Linear => 2,
    }
}

fn resolve_texture_filter(filter: super::TextureFilter, fallback: GLint) -> GLint {
    match filter {
        super::TextureFilter::Default => fallback,
        super::TextureFilter::Nearest => GL_NEAREST,
        super::TextureFilter::Linear => GL_LINEAR,
    }
}

fn texture_parameters(filter: GLint) {
    unsafe {
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, filter);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, filter);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    }
}

fn compile_shader(shader_type: GLenum, source: &str) -> Result<GLuint, String> {
    unsafe {
        let shader = glCreateShader(shader_type);
        if shader == 0 {
            return Err("glCreateShader returned zero".to_string());
        }
        let source = CString::new(source).map_err(|e| e.to_string())?;
        let pointer = source.as_ptr();
        glShaderSource(shader, 1, &pointer, ptr::null());
        glCompileShader(shader);
        let mut compiled = 0;
        glGetShaderiv(shader, GL_COMPILE_STATUS, &mut compiled);
        if compiled == 0 {
            let message = shader_log(shader);
            glDeleteShader(shader);
            return Err(format!("GLSL compile failed: {message}"));
        }
        Ok(shader)
    }
}

fn shader_log(shader: GLuint) -> String {
    unsafe {
        let mut length = 0;
        glGetShaderiv(shader, GL_INFO_LOG_LENGTH, &mut length);
        if length <= 1 {
            return "driver supplied no shader log".to_string();
        }
        let mut buffer = vec![0u8; length as usize];
        let mut written = 0;
        glGetShaderInfoLog(
            shader,
            length,
            &mut written,
            buffer.as_mut_ptr().cast::<GLchar>(),
        );
        buffer.truncate(written.max(0) as usize);
        String::from_utf8_lossy(&buffer).into_owned()
    }
}

fn program_log(program: GLuint) -> String {
    unsafe {
        let mut length = 0;
        glGetProgramiv(program, GL_INFO_LOG_LENGTH, &mut length);
        if length <= 1 {
            return "driver supplied no program log".to_string();
        }
        let mut buffer = vec![0u8; length as usize];
        let mut written = 0;
        glGetProgramInfoLog(
            program,
            length,
            &mut written,
            buffer.as_mut_ptr().cast::<GLchar>(),
        );
        buffer.truncate(written.max(0) as usize);
        String::from_utf8_lossy(&buffer).into_owned()
    }
}

fn check_gl(operation: &str) -> Result<(), String> {
    let error = unsafe { glGetError() };
    if error == GL_NO_ERROR {
        Ok(())
    } else {
        Err(format!("OpenGL ES error 0x{error:04x} while {operation}"))
    }
}
