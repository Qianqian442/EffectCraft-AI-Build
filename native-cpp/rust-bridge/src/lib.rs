use std::ffi::{CString, NulError};
use std::ptr::NonNull;

mod timeline;
pub use timeline::{Clip as TimelineClip, Metrics as TimelineMetrics, Snapshot as TimelineSnapshot, Timeline, TimelineError, TimelineStatus};

#[repr(C)]
struct AeParameterHandle {
    _private: [u8; 0],
}

#[repr(C)]
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct GestureToken {
    id: u64,
    generation: u64,
}

#[repr(i32)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AdjustmentKind {
    HorizontalDrag = 0,
    Slider = 1,
    TextInput = 2,
    Wheel = 3,
    Step = 4,
    Reset = 5,
    AbsoluteValue = 6,
}

#[repr(i32)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Status {
    Applied = 0,
    NoChange = 1,
    InvalidSpecification = 2,
    InvalidValue = 3,
    InvalidGesture = 4,
    StaleGesture = 5,
    InvalidArgument = 6,
    InternalError = 7,
}

#[derive(Debug)]
pub enum Error {
    InvalidStableId(NulError),
    InvalidText(NulError),
    InvalidConfiguration,
    Native(Status),
}

#[derive(Clone, Debug, PartialEq)]
pub struct ParameterConfig {
    pub stable_id: String,
    pub minimum: f64,
    pub maximum: f64,
    pub initial: f64,
    pub step: f64,
    pub horizontal_units_per_pixel: f64,
    pub wheel_units_per_tick: f64,
    pub fallback_steps_per_range: f64,
}

impl ParameterConfig {
    pub fn same_schema(&self, other: &Self) -> bool {
        self.stable_id == other.stable_id
            && self.minimum == other.minimum
            && self.maximum == other.maximum
            && self.step == other.step
            && self.horizontal_units_per_pixel == other.horizontal_units_per_pixel
            && self.wheel_units_per_tick == other.wheel_units_per_tick
            && self.fallback_steps_per_range == other.fallback_steps_per_range
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum Adjustment {
    HorizontalDrag { delta_pixels: f64, multiplier: f64 },
    Slider { fraction: f64 },
    TextInput(String),
    Wheel { ticks: f64, multiplier: f64 },
    Step { steps: f64, multiplier: f64 },
    Reset,
    AbsoluteValue { value: f64 },
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CommittedChange {
    pub before: f64,
    pub after: f64,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Snapshot {
    pub value: f64,
    pub revision: u64,
    pub generation: u64,
}

unsafe extern "C" {
    fn ae_parameter_create(
        stable_id: *const std::ffi::c_char,
        minimum: f64,
        maximum: f64,
        initial: f64,
        step: f64,
        horizontal_units_per_pixel: f64,
        wheel_units_per_tick: f64,
        fallback_steps_per_range: f64,
    ) -> *mut AeParameterHandle;
    fn ae_parameter_destroy(handle: *mut AeParameterHandle);
    fn ae_parameter_begin_gesture(
        handle: *mut AeParameterHandle,
        out_token: *mut GestureToken,
    ) -> i32;
    fn ae_parameter_adjust(
        handle: *mut AeParameterHandle,
        token: GestureToken,
        kind: AdjustmentKind,
        value: f64,
        multiplier: f64,
        text: *const std::ffi::c_char,
    ) -> i32;
    fn ae_parameter_commit_gesture(
        handle: *mut AeParameterHandle,
        token: GestureToken,
        out_before: *mut f64,
        out_after: *mut f64,
        out_has_change: *mut i32,
    ) -> i32;
    fn ae_parameter_cancel_gesture(handle: *mut AeParameterHandle, token: GestureToken) -> i32;
    fn ae_parameter_invalidate_gestures(handle: *mut AeParameterHandle);
    fn ae_parameter_set_external_value(handle: *mut AeParameterHandle, value: f64) -> i32;
    fn ae_parameter_get_value(
        handle: *mut AeParameterHandle,
        out_value: *mut f64,
        out_revision: *mut u64,
        out_generation: *mut u64,
    ) -> i32;
}

fn status(code: i32) -> Result<Status, Error> {
    let mapped = match code {
        0 => Status::Applied,
        1 => Status::NoChange,
        2 => Status::InvalidSpecification,
        3 => Status::InvalidValue,
        4 => Status::InvalidGesture,
        5 => Status::StaleGesture,
        6 => Status::InvalidArgument,
        _ => Status::InternalError,
    };
    match mapped {
        Status::Applied | Status::NoChange => Ok(mapped),
        other => Err(Error::Native(other)),
    }
}

/// Safe Rust owner for the C++ parameter controller. It can be stored in an effect-control
/// session and reused for every frame of a touch gesture.
pub struct Parameter {
    handle: NonNull<AeParameterHandle>,
    config: ParameterConfig,
}

// The handle owns a C++ ParameterController whose mutable state is protected by std::mutex.
// All mutation requires &mut self, and any shared ownership in the UI is placed behind a
// Rust Mutex. Drop therefore cannot race an FFI call through this safe wrapper.
unsafe impl Send for Parameter {}

impl Parameter {
    pub fn new(config: &ParameterConfig) -> Result<Self, Error> {
        let stable_id = CString::new(config.stable_id.as_str())
            .map_err(Error::InvalidStableId)?;
        // SAFETY: stable_id is NUL-terminated and remains alive for this call. The native
        // constructor copies it before returning; all numeric fields are plain values.
        let raw = unsafe {
            ae_parameter_create(
                stable_id.as_ptr(),
                config.minimum,
                config.maximum,
                config.initial,
                config.step,
                config.horizontal_units_per_pixel,
                config.wheel_units_per_tick,
                config.fallback_steps_per_range,
            )
        };
        let handle = NonNull::new(raw).ok_or(Error::InvalidConfiguration)?;
        Ok(Self {
            handle,
            config: config.clone(),
        })
    }

    pub fn matches_config(&self, config: &ParameterConfig) -> bool {
        self.config.same_schema(config)
    }

    /// Compare the hot-control schema without allocating a temporary stable-ID string.
    pub fn matches_schema(
        &self,
        minimum: f64,
        maximum: f64,
        step: f64,
        horizontal_units_per_pixel: f64,
        wheel_units_per_tick: f64,
        fallback_steps_per_range: f64,
    ) -> bool {
        self.config.minimum == minimum
            && self.config.maximum == maximum
            && self.config.step == step
            && self.config.horizontal_units_per_pixel == horizontal_units_per_pixel
            && self.config.wheel_units_per_tick == wheel_units_per_tick
            && self.config.fallback_steps_per_range == fallback_steps_per_range
    }

    pub fn begin_gesture(&mut self) -> Result<GestureToken, Error> {
        let mut token = GestureToken::default();
        // SAFETY: handle is owned by self and out pointer targets a valid local value.
        status(unsafe { ae_parameter_begin_gesture(self.handle.as_ptr(), &mut token) })?;
        Ok(token)
    }

    pub fn adjust(&mut self, token: GestureToken, adjustment: &Adjustment) -> Result<Status, Error> {
        let (kind, value, multiplier, text) = match adjustment {
            Adjustment::HorizontalDrag { delta_pixels, multiplier } =>
                (AdjustmentKind::HorizontalDrag, *delta_pixels, *multiplier, None),
            Adjustment::Slider { fraction } =>
                (AdjustmentKind::Slider, *fraction, 1.0, None),
            Adjustment::TextInput(value) =>
                (AdjustmentKind::TextInput, 0.0, 1.0, Some(CString::new(value.as_str()).map_err(Error::InvalidText)?)),
            Adjustment::Wheel { ticks, multiplier } =>
                (AdjustmentKind::Wheel, *ticks, *multiplier, None),
            Adjustment::Step { steps, multiplier } =>
                (AdjustmentKind::Step, *steps, *multiplier, None),
            Adjustment::Reset => (AdjustmentKind::Reset, 0.0, 1.0, None),
            Adjustment::AbsoluteValue { value } =>
                (AdjustmentKind::AbsoluteValue, *value, 1.0, None),
        };
        let text_ptr = text.as_ref().map_or(std::ptr::null(), |value| value.as_ptr());
        // SAFETY: the token is a plain C-compatible value; text_ptr is null or points to a
        // live CString for the duration of this call; handle is owned by self.
        status(unsafe {
            ae_parameter_adjust(
                self.handle.as_ptr(), token, kind, value, multiplier, text_ptr,
            )
        })
    }

    pub fn commit_gesture(&mut self, token: GestureToken) -> Result<Option<CommittedChange>, Error> {
        let mut before = 0.0;
        let mut after = 0.0;
        let mut has_change = 0;
        // SAFETY: all output pointers reference valid local values and the token is copied.
        let result = status(unsafe {
            ae_parameter_commit_gesture(
                self.handle.as_ptr(), token, &mut before, &mut after, &mut has_change,
            )
        })?;
        Ok(if result == Status::Applied && has_change != 0 {
            Some(CommittedChange { before, after })
        } else {
            None
        })
    }

    pub fn cancel_gesture(&mut self, token: GestureToken) -> Result<Status, Error> {
        // SAFETY: handle is owned by self and token is a plain copied C value.
        status(unsafe { ae_parameter_cancel_gesture(self.handle.as_ptr(), token) })
    }

    pub fn invalidate_gestures(&mut self) {
        // SAFETY: handle is owned by self; native function accepts null and does not retain
        // pointers from this call.
        unsafe { ae_parameter_invalidate_gestures(self.handle.as_ptr()) };
    }

    /// Synchronize a project/undo/redo value when no live pointer gesture owns the parameter.
    pub fn set_external_value(&mut self, value: f64) -> Result<Status, Error> {
        // SAFETY: the handle is owned by self and the value is passed by copy.
        status(unsafe { ae_parameter_set_external_value(self.handle.as_ptr(), value) })
    }

    pub fn snapshot(&self) -> Result<Snapshot, Error> {
        let mut value = 0.0;
        let mut revision = 0;
        let mut generation = 0;
        // SAFETY: all output pointers refer to valid local values; handle is owned by self.
        status(unsafe {
            ae_parameter_get_value(
                self.handle.as_ptr(), &mut value, &mut revision, &mut generation,
            )
        })?;
        Ok(Snapshot { value, revision, generation })
    }
}

impl Drop for Parameter {
    fn drop(&mut self) {
        // SAFETY: this is the unique owner of the opaque handle and Drop runs exactly once.
        unsafe { ae_parameter_destroy(self.handle.as_ptr()) };
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn config() -> ParameterConfig {
        ParameterConfig {
            stable_id: "glow.radius".into(),
            minimum: 0.0,
            maximum: 100.0,
            initial: 10.0,
            step: 0.0,
            horizontal_units_per_pixel: 0.5,
            wheel_units_per_tick: 0.25,
            fallback_steps_per_range: 100.0,
        }
    }

    #[test]
    fn rust_frontend_can_drive_multiple_adjustment_modes() {
        let mut parameter = Parameter::new(&config()).unwrap();
        let token = parameter.begin_gesture().unwrap();
        assert_eq!(
            parameter.adjust(token, &Adjustment::HorizontalDrag { delta_pixels: 4.0, multiplier: 1.0 }).unwrap(),
            Status::Applied
        );
        assert_eq!(
            parameter.adjust(token, &Adjustment::Slider { fraction: 0.75 }).unwrap(),
            Status::Applied
        );
        assert_eq!(
            parameter.adjust(token, &Adjustment::TextInput("12.5".into())).unwrap(),
            Status::Applied
        );
        assert_eq!(
            parameter.commit_gesture(token).unwrap(),
            Some(CommittedChange { before: 10.0, after: 12.5 })
        );
        assert_eq!(parameter.snapshot().unwrap().value, 12.5);
    }

    #[test]
    fn stale_touch_events_do_not_change_a_new_effect() {
        let mut parameter = Parameter::new(&config()).unwrap();
        let stale = parameter.begin_gesture().unwrap();
        parameter.adjust(stale, &Adjustment::Step { steps: 2.0, multiplier: 1.0 }).unwrap();
        parameter.invalidate_gestures();
        assert!(matches!(
            parameter.adjust(stale, &Adjustment::Step { steps: 1.0, multiplier: 1.0 }),
            Err(Error::Native(Status::StaleGesture))
        ));
        assert_eq!(parameter.snapshot().unwrap().value, 10.0);
    }

    #[test]
    fn external_undo_values_invalidate_old_gestures() {
        let mut parameter = Parameter::new(&config()).unwrap();
        let first = parameter.begin_gesture().unwrap();
        parameter.adjust(first, &Adjustment::Step { steps: 2.0, multiplier: 1.0 }).unwrap();
        assert_eq!(parameter.set_external_value(42.0).unwrap(), Status::Applied);
        assert!(matches!(
            parameter.adjust(first, &Adjustment::Step { steps: 1.0, multiplier: 1.0 }),
            Err(Error::Native(Status::StaleGesture))
        ));
        assert_eq!(parameter.snapshot().unwrap().value, 42.0);
    }

    #[test]
    fn schema_comparison_ignores_initial_project_value() {
        let first = config();
        let mut second = first.clone();
        second.initial = 70.0;
        assert!(first.same_schema(&second));
        second.maximum = 50.0;
        assert!(!first.same_schema(&second));
    }

    #[test]
    fn bad_values_and_bad_ids_are_rejected() {
        let mut bad = config();
        bad.stable_id = "glow\0radius".into();
        assert!(matches!(Parameter::new(&bad), Err(Error::InvalidStableId(_))));

        let mut parameter = Parameter::new(&config()).unwrap();
        let token = parameter.begin_gesture().unwrap();
        assert!(matches!(
            parameter.adjust(token, &Adjustment::TextInput("nan".into())),
            Err(Error::Native(Status::InvalidValue))
        ));
        assert_eq!(parameter.snapshot().unwrap().value, 10.0);
    }
}
