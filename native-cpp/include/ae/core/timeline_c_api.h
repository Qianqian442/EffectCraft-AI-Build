#pragma once

#include <stdint.h>

#ifdef __cplusplus
#define AE_TIMELINE_NOEXCEPT noexcept
extern "C" {
#else
#define AE_TIMELINE_NOEXCEPT
#endif

typedef struct AeTimelineHandle AeTimelineHandle;

typedef enum AeTimelineStatus {
    AE_TIMELINE_APPLIED = 0,
    AE_TIMELINE_NO_CHANGE = 1,
    AE_TIMELINE_NOT_FOUND = 2,
    AE_TIMELINE_LOCKED = 3,
    AE_TIMELINE_INVALID_VALUE = 4,
    AE_TIMELINE_OUT_OF_RANGE = 5,
    AE_TIMELINE_COLLISION = 6,
    AE_TIMELINE_INVALID_ARGUMENT = 7,
    AE_TIMELINE_INTERNAL_ERROR = 8
} AeTimelineStatus;

typedef struct AeTimelineClip {
    uint64_t id;
    uint64_t track_id;
    int64_t start_frame;
    int64_t source_in_frame;
    int64_t source_out_frame;
    int64_t source_length_frames;
    int32_t stacking_order;
    uint8_t has_source_length;
    uint8_t locked;
} AeTimelineClip;

typedef struct AeTimelineMetrics {
    int64_t frame_rate_numerator;
    int64_t frame_rate_denominator;
    int64_t composition_duration_frames;
    int64_t visible_extent_frames;
    uint64_t clip_count;
} AeTimelineMetrics;

AeTimelineHandle* ae_timeline_create(
    int64_t frame_rate_numerator,
    int64_t frame_rate_denominator,
    int64_t composition_duration_frames) AE_TIMELINE_NOEXCEPT;

void ae_timeline_destroy(AeTimelineHandle* handle) AE_TIMELINE_NOEXCEPT;

AeTimelineStatus ae_timeline_add_clip(
    AeTimelineHandle* handle, const AeTimelineClip* clip) AE_TIMELINE_NOEXCEPT;
AeTimelineStatus ae_timeline_remove_clip(
    AeTimelineHandle* handle, uint64_t clip_id) AE_TIMELINE_NOEXCEPT;
AeTimelineStatus ae_timeline_move_clip(
    AeTimelineHandle* handle, uint64_t clip_id, int64_t delta_frames,
    int64_t* out_start_frame) AE_TIMELINE_NOEXCEPT;
AeTimelineStatus ae_timeline_trim_out_by(
    AeTimelineHandle* handle, uint64_t clip_id, int64_t delta_frames,
    int64_t* out_end_frame) AE_TIMELINE_NOEXCEPT;
AeTimelineStatus ae_timeline_set_duration(
    AeTimelineHandle* handle, int64_t duration_frames) AE_TIMELINE_NOEXCEPT;
AeTimelineStatus ae_timeline_set_stacking_order(
    AeTimelineHandle* handle, uint64_t clip_id, int32_t order) AE_TIMELINE_NOEXCEPT;

AeTimelineStatus ae_timeline_get_metrics(
    AeTimelineHandle* handle, AeTimelineMetrics* out_metrics) AE_TIMELINE_NOEXCEPT;
AeTimelineStatus ae_timeline_get_clip_at(
    AeTimelineHandle* handle, uint64_t index,
    AeTimelineClip* out_clip) AE_TIMELINE_NOEXCEPT;

#ifdef __cplusplus
}
#endif

#undef AE_TIMELINE_NOEXCEPT
