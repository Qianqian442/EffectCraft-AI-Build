use std::ptr::NonNull;

#[repr(C)]
struct AeTimelineHandle {
    _private: [u8; 0],
}

#[repr(C)]
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
struct NativeTimelineClip {
    id: u64,
    track_id: u64,
    start_frame: i64,
    source_in_frame: i64,
    source_out_frame: i64,
    source_length_frames: i64,
    stacking_order: i32,
    has_source_length: u8,
    locked: u8,
}

#[repr(C)]
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
struct NativeTimelineMetrics {
    frame_rate_numerator: i64,
    frame_rate_denominator: i64,
    composition_duration_frames: i64,
    visible_extent_frames: i64,
    clip_count: u64,
}

#[repr(i32)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum NativeTimelineStatus {
    Applied = 0,
    NoChange = 1,
    NotFound = 2,
    Locked = 3,
    InvalidValue = 4,
    OutOfRange = 5,
    Collision = 6,
    InvalidArgument = 7,
    InternalError = 8,
}

unsafe extern "C" {
    fn ae_timeline_create(numerator: i64, denominator: i64, duration: i64) -> *mut AeTimelineHandle;
    fn ae_timeline_destroy(handle: *mut AeTimelineHandle);
    fn ae_timeline_add_clip(handle: *mut AeTimelineHandle, clip: *const NativeTimelineClip) -> i32;
    fn ae_timeline_remove_clip(handle: *mut AeTimelineHandle, clip_id: u64) -> i32;
    fn ae_timeline_move_clip(handle: *mut AeTimelineHandle, clip_id: u64, delta: i64, out_start: *mut i64) -> i32;
    fn ae_timeline_trim_out_by(handle: *mut AeTimelineHandle, clip_id: u64, delta: i64, out_end: *mut i64) -> i32;
    fn ae_timeline_set_duration(handle: *mut AeTimelineHandle, duration: i64) -> i32;
    fn ae_timeline_set_stacking_order(handle: *mut AeTimelineHandle, clip_id: u64, order: i32) -> i32;
    fn ae_timeline_get_metrics(handle: *mut AeTimelineHandle, out_metrics: *mut NativeTimelineMetrics) -> i32;
    fn ae_timeline_get_clip_at(handle: *mut AeTimelineHandle, index: u64, out_clip: *mut NativeTimelineClip) -> i32;
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TimelineStatus {
    Applied,
    NoChange,
    NotFound,
    Locked,
    InvalidValue,
    OutOfRange,
    Collision,
    InvalidArgument,
    InternalError,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TimelineError {
    InvalidFrameRate,
    InvalidDuration,
    Native(TimelineStatus),
    TooManyClips,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Clip {
    pub id: u64,
    pub track_id: u64,
    pub start_frame: i64,
    pub source_in_frame: i64,
    pub source_out_frame: i64,
    pub source_length_frames: Option<i64>,
    pub stacking_order: i32,
    pub locked: bool,
}

impl From<&Clip> for NativeTimelineClip {
    fn from(clip: &Clip) -> Self {
        Self {
            id: clip.id,
            track_id: clip.track_id,
            start_frame: clip.start_frame,
            source_in_frame: clip.source_in_frame,
            source_out_frame: clip.source_out_frame,
            source_length_frames: clip.source_length_frames.unwrap_or(0),
            stacking_order: clip.stacking_order,
            has_source_length: u8::from(clip.source_length_frames.is_some()),
            locked: u8::from(clip.locked),
        }
    }
}

impl From<NativeTimelineClip> for Clip {
    fn from(clip: NativeTimelineClip) -> Self {
        Self {
            id: clip.id,
            track_id: clip.track_id,
            start_frame: clip.start_frame,
            source_in_frame: clip.source_in_frame,
            source_out_frame: clip.source_out_frame,
            source_length_frames: (clip.has_source_length != 0).then_some(clip.source_length_frames),
            stacking_order: clip.stacking_order,
            locked: clip.locked != 0,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Metrics {
    pub frame_rate_numerator: i64,
    pub frame_rate_denominator: i64,
    pub composition_duration_frames: i64,
    pub visible_extent_frames: i64,
    pub clip_count: usize,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Snapshot {
    pub metrics: Metrics,
    pub clips: Vec<Clip>,
}

fn map_status(code: i32) -> Result<TimelineStatus, TimelineError> {
    let status = match code {
        0 => TimelineStatus::Applied,
        1 => TimelineStatus::NoChange,
        2 => TimelineStatus::NotFound,
        3 => TimelineStatus::Locked,
        4 => TimelineStatus::InvalidValue,
        5 => TimelineStatus::OutOfRange,
        6 => TimelineStatus::Collision,
        7 => TimelineStatus::InvalidArgument,
        _ => TimelineStatus::InternalError,
    };
    match status {
        TimelineStatus::Applied | TimelineStatus::NoChange => Ok(status),
        other => Err(TimelineError::Native(other)),
    }
}

/// Safe owner for the C++ timeline model. It stores frame-exact timeline data and is safe to
/// move between threads; all concurrent access is serialized by the native model mutex.
pub struct Timeline {
    handle: NonNull<AeTimelineHandle>,
}

unsafe impl Send for Timeline {}

impl Timeline {
    pub fn new(
        frame_rate_numerator: i64,
        frame_rate_denominator: i64,
        composition_duration_frames: i64,
    ) -> Result<Self, TimelineError> {
        if frame_rate_numerator <= 0 || frame_rate_denominator <= 0 {
            return Err(TimelineError::InvalidFrameRate);
        }
        if composition_duration_frames <= 0 {
            return Err(TimelineError::InvalidDuration);
        }
        // SAFETY: the inputs are plain integers and the native constructor retains no Rust pointers.
        let raw = unsafe {
            ae_timeline_create(
                frame_rate_numerator,
                frame_rate_denominator,
                composition_duration_frames,
            )
        };
        Ok(Self {
            handle: NonNull::new(raw).ok_or(TimelineError::InvalidFrameRate)?,
        })
    }

    pub fn add_clip(&mut self, clip: &Clip) -> Result<TimelineStatus, TimelineError> {
        let native = NativeTimelineClip::from(clip);
        // SAFETY: native points to a live, C-compatible local value for the duration of the call.
        map_status(unsafe { ae_timeline_add_clip(self.handle.as_ptr(), &native) })
    }

    pub fn remove_clip(&mut self, clip_id: u64) -> Result<TimelineStatus, TimelineError> {
        // SAFETY: handle is uniquely owned by self and all arguments are copied values.
        map_status(unsafe { ae_timeline_remove_clip(self.handle.as_ptr(), clip_id) })
    }

    pub fn move_clip(&mut self, clip_id: u64, delta_frames: i64) -> Result<i64, TimelineError> {
        let mut start = 0;
        // SAFETY: out_start points to a valid local value.
        map_status(unsafe {
            ae_timeline_move_clip(self.handle.as_ptr(), clip_id, delta_frames, &mut start)
        })?;
        Ok(start)
    }

    pub fn trim_out_by(&mut self, clip_id: u64, delta_frames: i64) -> Result<i64, TimelineError> {
        let mut end = 0;
        // SAFETY: out_end points to a valid local value.
        map_status(unsafe {
            ae_timeline_trim_out_by(self.handle.as_ptr(), clip_id, delta_frames, &mut end)
        })?;
        Ok(end)
    }

    pub fn set_composition_duration(&mut self, frames: i64) -> Result<TimelineStatus, TimelineError> {
        // SAFETY: handle is uniquely owned by self and frames is copied.
        map_status(unsafe { ae_timeline_set_duration(self.handle.as_ptr(), frames) })
    }

    pub fn set_stacking_order(&mut self, clip_id: u64, order: i32) -> Result<TimelineStatus, TimelineError> {
        // SAFETY: handle is uniquely owned by self and arguments are copied.
        map_status(unsafe { ae_timeline_set_stacking_order(self.handle.as_ptr(), clip_id, order) })
    }

    pub fn metrics(&self) -> Result<Metrics, TimelineError> {
        let mut native = NativeTimelineMetrics::default();
        // SAFETY: out_metrics points to a valid local value.
        map_status(unsafe { ae_timeline_get_metrics(self.handle.as_ptr(), &mut native) })?;
        let clip_count = usize::try_from(native.clip_count).map_err(|_| TimelineError::TooManyClips)?;
        Ok(Metrics {
            frame_rate_numerator: native.frame_rate_numerator,
            frame_rate_denominator: native.frame_rate_denominator,
            composition_duration_frames: native.composition_duration_frames,
            visible_extent_frames: native.visible_extent_frames,
            clip_count,
        })
    }

    pub fn clip_at(&self, index: usize) -> Result<Clip, TimelineError> {
        let mut native = NativeTimelineClip::default();
        // SAFETY: out_clip points to a valid local value.
        map_status(unsafe {
            ae_timeline_get_clip_at(self.handle.as_ptr(), index as u64, &mut native)
        })?;
        Ok(native.into())
    }

    pub fn snapshot(&self) -> Result<Snapshot, TimelineError> {
        let metrics = self.metrics()?;
        let mut clips = Vec::with_capacity(metrics.clip_count);
        for index in 0..metrics.clip_count {
            clips.push(self.clip_at(index)?);
        }
        Ok(Snapshot { metrics, clips })
    }
}

impl Drop for Timeline {
    fn drop(&mut self) {
        // SAFETY: this is the unique owner of the opaque handle and Drop runs exactly once.
        unsafe { ae_timeline_destroy(self.handle.as_ptr()) };
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn clip(id: u64, start: i64, out: i64, source_length: Option<i64>) -> Clip {
        Clip {
            id,
            track_id: 1,
            start_frame: start,
            source_in_frame: 0,
            source_out_frame: out,
            source_length_frames: source_length,
            stacking_order: 0,
            locked: false,
        }
    }

    #[test]
    fn frame_exact_right_edge_trim_and_timeline_extent() {
        let mut timeline = Timeline::new(30, 1, 300).unwrap();
        timeline.add_clip(&clip(1, 120, 90, Some(600))).unwrap();
        assert_eq!(timeline.trim_out_by(1, 150).unwrap(), 360);
        let metrics = timeline.metrics().unwrap();
        assert_eq!(metrics.composition_duration_frames, 300);
        assert_eq!(metrics.visible_extent_frames, 360);
        assert_eq!(metrics.frame_rate_numerator, 30);
        assert_eq!(metrics.frame_rate_denominator, 1);
    }

    #[test]
    fn movement_and_lock_protection() {
        let mut timeline = Timeline::new(30000, 1001, 1000).unwrap();
        timeline.add_clip(&clip(7, 100, 50, Some(100))).unwrap();
        assert_eq!(timeline.move_clip(7, 30).unwrap(), 130);
        let mut locked = clip(8, 200, 80, Some(100));
        locked.locked = true;
        timeline.add_clip(&locked).unwrap();
        assert!(matches!(
            timeline.move_clip(8, 5),
            Err(TimelineError::Native(TimelineStatus::Locked))
        ));
        assert!(matches!(
            timeline.remove_clip(8),
            Err(TimelineError::Native(TimelineStatus::Locked))
        ));
    }

    #[test]
    fn snapshot_and_remove_preserve_projectable_state() {
        let mut timeline = Timeline::new(24, 1, 240).unwrap();
        timeline.add_clip(&clip(1, 0, 60, Some(100))).unwrap();
        timeline.add_clip(&clip(2, 60, 120, None)).unwrap();
        let snapshot = timeline.snapshot().unwrap();
        assert_eq!(snapshot.clips.len(), 2);
        assert_eq!(snapshot.clips[1].source_length_frames, None);
        timeline.remove_clip(1).unwrap();
        assert_eq!(timeline.metrics().unwrap().clip_count, 1);
    }

    #[test]
    fn malformed_timing_and_missing_clips_are_rejected() {
        assert!(matches!(Timeline::new(0, 1, 100), Err(TimelineError::InvalidFrameRate)));
        let mut timeline = Timeline::new(25, 1, 100).unwrap();
        assert!(matches!(
            timeline.trim_out_by(99, 1),
            Err(TimelineError::Native(TimelineStatus::NotFound))
        ));
    }
}
