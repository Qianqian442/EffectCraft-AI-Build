#include "ae/core/timeline_c_api.h"
#include "ae/core/timeline_model.hpp"

#include <limits>
#include <memory>
#include <new>
#include <optional>

struct AeTimelineHandle {
    explicit AeTimelineHandle(ae::core::RationalFrameRate rate, std::int64_t duration)
        : model(rate, duration) {}
    ae::core::TimelineModel model;
};

namespace {

[[nodiscard]] AeTimelineStatus fromCpp(ae::core::TimelineStatus status) noexcept {
    return static_cast<AeTimelineStatus>(status);
}

[[nodiscard]] AeTimelineClip toC(const ae::core::TimelineClip& clip) noexcept {
    return AeTimelineClip{
        .id = clip.id,
        .track_id = clip.track_id,
        .start_frame = clip.start_frame,
        .source_in_frame = clip.source_in_frame,
        .source_out_frame = clip.source_out_frame,
        .source_length_frames = clip.source_length_frames.value_or(0),
        .stacking_order = clip.stacking_order,
        .has_source_length = static_cast<std::uint8_t>(clip.source_length_frames.has_value()),
        .locked = static_cast<std::uint8_t>(clip.locked)
    };
}

[[nodiscard]] ae::core::TimelineClip fromC(const AeTimelineClip& clip) {
    return ae::core::TimelineClip{
        .id = clip.id,
        .track_id = clip.track_id,
        .start_frame = clip.start_frame,
        .source_in_frame = clip.source_in_frame,
        .source_out_frame = clip.source_out_frame,
        .source_length_frames = clip.has_source_length != 0
            ? std::optional<std::int64_t>{clip.source_length_frames}
            : std::nullopt,
        .stacking_order = clip.stacking_order,
        .locked = clip.locked != 0
    };
}

} // namespace

extern "C" {

AeTimelineHandle* ae_timeline_create(
    std::int64_t frame_rate_numerator,
    std::int64_t frame_rate_denominator,
    std::int64_t composition_duration_frames) noexcept {
    try {
        const auto rate = ae::core::RationalFrameRate::make(
            frame_rate_numerator, frame_rate_denominator);
        if (!rate.has_value() || composition_duration_frames <= 0) {
            return nullptr;
        }
        return new (std::nothrow) AeTimelineHandle(*rate, composition_duration_frames);
    } catch (...) {
        return nullptr;
    }
}

void ae_timeline_destroy(AeTimelineHandle* handle) noexcept {
    delete handle;
}

AeTimelineStatus ae_timeline_add_clip(
    AeTimelineHandle* handle, const AeTimelineClip* clip) noexcept {
    if (handle == nullptr || clip == nullptr) {
        return AE_TIMELINE_INVALID_ARGUMENT;
    }
    try {
        return handle->model.addClip(fromC(*clip))
            ? AE_TIMELINE_APPLIED : AE_TIMELINE_INVALID_VALUE;
    } catch (...) {
        return AE_TIMELINE_INTERNAL_ERROR;
    }
}

AeTimelineStatus ae_timeline_remove_clip(
    AeTimelineHandle* handle, std::uint64_t clip_id) noexcept {
    if (handle == nullptr) {
        return AE_TIMELINE_INVALID_ARGUMENT;
    }
    try {
        return handle->model.removeClip(clip_id)
            ? AE_TIMELINE_APPLIED : AE_TIMELINE_NOT_FOUND;
    } catch (...) {
        return AE_TIMELINE_INTERNAL_ERROR;
    }
}

AeTimelineStatus ae_timeline_move_clip(
    AeTimelineHandle* handle, std::uint64_t clip_id, std::int64_t delta_frames,
    std::int64_t* out_start_frame) noexcept {
    if (handle == nullptr || out_start_frame == nullptr) {
        return AE_TIMELINE_INVALID_ARGUMENT;
    }
    try {
        const auto result = handle->model.moveClip(clip_id, delta_frames);
        *out_start_frame = result.value;
        return fromCpp(result.status);
    } catch (...) {
        return AE_TIMELINE_INTERNAL_ERROR;
    }
}

AeTimelineStatus ae_timeline_trim_out_by(
    AeTimelineHandle* handle, std::uint64_t clip_id, std::int64_t delta_frames,
    std::int64_t* out_end_frame) noexcept {
    if (handle == nullptr || out_end_frame == nullptr) {
        return AE_TIMELINE_INVALID_ARGUMENT;
    }
    try {
        const auto result = handle->model.trimOutBy(clip_id, delta_frames);
        *out_end_frame = result.value;
        return fromCpp(result.status);
    } catch (...) {
        return AE_TIMELINE_INTERNAL_ERROR;
    }
}

AeTimelineStatus ae_timeline_set_duration(
    AeTimelineHandle* handle, std::int64_t duration_frames) noexcept {
    if (handle == nullptr) {
        return AE_TIMELINE_INVALID_ARGUMENT;
    }
    try {
        return fromCpp(handle->model.setCompositionDuration(duration_frames).status);
    } catch (...) {
        return AE_TIMELINE_INTERNAL_ERROR;
    }
}

AeTimelineStatus ae_timeline_set_stacking_order(
    AeTimelineHandle* handle, std::uint64_t clip_id, std::int32_t order) noexcept {
    if (handle == nullptr) {
        return AE_TIMELINE_INVALID_ARGUMENT;
    }
    try {
        return fromCpp(handle->model.setStackingOrder(clip_id, order).status);
    } catch (...) {
        return AE_TIMELINE_INTERNAL_ERROR;
    }
}

AeTimelineStatus ae_timeline_get_metrics(
    AeTimelineHandle* handle, AeTimelineMetrics* out_metrics) noexcept {
    if (handle == nullptr || out_metrics == nullptr) {
        return AE_TIMELINE_INVALID_ARGUMENT;
    }
    try {
        const auto snapshot = handle->model.snapshot();
        if (snapshot.clips.size() > std::numeric_limits<std::uint64_t>::max()) {
            return AE_TIMELINE_INTERNAL_ERROR;
        }
        *out_metrics = AeTimelineMetrics{
            .frame_rate_numerator = snapshot.frame_rate.numerator,
            .frame_rate_denominator = snapshot.frame_rate.denominator,
            .composition_duration_frames = snapshot.composition_duration_frames,
            .visible_extent_frames = snapshot.visible_extent_frames,
            .clip_count = static_cast<std::uint64_t>(snapshot.clips.size())
        };
        return AE_TIMELINE_APPLIED;
    } catch (...) {
        return AE_TIMELINE_INTERNAL_ERROR;
    }
}

AeTimelineStatus ae_timeline_get_clip_at(
    AeTimelineHandle* handle, std::uint64_t index,
    AeTimelineClip* out_clip) noexcept {
    if (handle == nullptr || out_clip == nullptr ||
        index > static_cast<std::uint64_t>(std::numeric_limits<std::size_t>::max())) {
        return AE_TIMELINE_INVALID_ARGUMENT;
    }
    try {
        const auto clip = handle->model.clipAt(static_cast<std::size_t>(index));
        if (!clip.has_value()) {
            return AE_TIMELINE_NOT_FOUND;
        }
        *out_clip = toC(*clip);
        return AE_TIMELINE_APPLIED;
    } catch (...) {
        return AE_TIMELINE_INTERNAL_ERROR;
    }
}

} // extern "C"
