#include "ae/core/timeline_model.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <numeric>

namespace ae::core {
namespace {

[[nodiscard]] bool safeAdd(std::int64_t left, std::int64_t right, std::int64_t& output) noexcept {
    if ((right > 0 && left > std::numeric_limits<std::int64_t>::max() - right) ||
        (right < 0 && left < std::numeric_limits<std::int64_t>::min() - right)) {
        return false;
    }
    output = left + right;
    return true;
}

[[nodiscard]] std::int64_t clampViewportStart(std::int64_t start, std::int64_t frames_visible,
                                              std::int64_t extent) noexcept {
    const auto safe_extent = std::max<std::int64_t>(1, extent);
    const auto max_start = std::max<std::int64_t>(0, safe_extent - std::max<std::int64_t>(1, frames_visible));
    return std::clamp(start, std::int64_t{0}, max_start);
}

} // namespace

std::optional<RationalFrameRate> RationalFrameRate::make(
    std::int64_t numerator, std::int64_t denominator) noexcept {
    if (numerator <= 0 || denominator <= 0) {
        return std::nullopt;
    }
    const auto divisor = std::gcd(numerator, denominator);
    if (divisor <= 0) {
        return std::nullopt;
    }
    return RationalFrameRate{numerator / divisor, denominator / divisor};
}

double RationalFrameRate::framesPerSecond() const noexcept {
    if (numerator <= 0 || denominator <= 0) {
        return 0.0;
    }
    return static_cast<double>(numerator) / static_cast<double>(denominator);
}

std::optional<std::int64_t> TimelineClip::durationFrames() const noexcept {
    if (source_in_frame < 0 || source_out_frame <= source_in_frame) {
        return std::nullopt;
    }
    return source_out_frame - source_in_frame;
}

std::optional<std::int64_t> TimelineClip::endFrame() const noexcept {
    const auto duration = durationFrames();
    if (!duration.has_value()) {
        return std::nullopt;
    }
    std::int64_t end = 0;
    if (!safeAdd(start_frame, *duration, end)) {
        return std::nullopt;
    }
    return end;
}

TimelineModel::TimelineModel(RationalFrameRate rate, std::int64_t composition_duration_frames)
    : frame_rate_(rate), composition_duration_frames_(std::max<std::int64_t>(1, composition_duration_frames)),
      visible_extent_frames_(composition_duration_frames_) {
    if (frame_rate_.numerator <= 0 || frame_rate_.denominator <= 0) {
        frame_rate_ = RationalFrameRate{30, 1};
    }
}

TimelineSnapshot TimelineModel::snapshot() const {
    std::lock_guard lock(mutex_);
    return TimelineSnapshot{frame_rate_, composition_duration_frames_, visible_extent_frames_, clips_};
}

TimelineMetrics TimelineModel::metrics() const {
    std::lock_guard lock(mutex_);
    return TimelineMetrics{frame_rate_, composition_duration_frames_, visible_extent_frames_, clips_.size()};
}

std::size_t TimelineModel::clipCount() const {
    std::lock_guard lock(mutex_);
    return clips_.size();
}

std::optional<TimelineClip> TimelineModel::clipAt(std::size_t index) const {
    std::lock_guard lock(mutex_);
    if (index >= clips_.size()) {
        return std::nullopt;
    }
    return clips_[index];
}

std::vector<TimelineClip>::iterator TimelineModel::findClip(std::uint64_t clip_id) noexcept {
    return std::find_if(clips_.begin(), clips_.end(),
        [clip_id](const TimelineClip& clip) { return clip.id == clip_id; });
}

std::vector<TimelineClip>::const_iterator TimelineModel::findClip(std::uint64_t clip_id) const noexcept {
    return std::find_if(clips_.begin(), clips_.end(),
        [clip_id](const TimelineClip& clip) { return clip.id == clip_id; });
}

std::int64_t TimelineModel::visibleExtentLocked() const noexcept {
    std::int64_t extent = composition_duration_frames_;
    for (const auto& clip : clips_) {
        const auto end = clip.endFrame();
        if (end.has_value()) {
            extent = std::max(extent, *end);
        }
    }
    return std::max<std::int64_t>(1, extent);
}

void TimelineModel::refreshVisibleExtentLocked() noexcept {
    visible_extent_frames_ = visibleExtentLocked();
}

TimelineResult TimelineModel::removeClip(std::uint64_t clip_id) {
    std::lock_guard lock(mutex_);
    const auto clip = findClip(clip_id);
    if (clip == clips_.end()) {
        return {TimelineStatus::NotFound, 0};
    }
    if (clip->locked) {
        return {TimelineStatus::Locked, static_cast<std::int64_t>(clip_id)};
    }
    clips_.erase(clip);
    refreshVisibleExtentLocked();
    return {TimelineStatus::Applied, static_cast<std::int64_t>(clip_id)};
}

bool TimelineModel::addClip(TimelineClip clip) {
    std::lock_guard lock(mutex_);
    if (clip.id == 0 || clip.track_id == 0 || clip.start_frame < 0 ||
        !clip.durationFrames().has_value() || !clip.endFrame().has_value()) {
        return false;
    }
    if (clip.source_length_frames.has_value() &&
        (*clip.source_length_frames <= 0 || clip.source_out_frame > *clip.source_length_frames)) {
        return false;
    }
    if (findClip(clip.id) != clips_.end()) {
        return false;
    }
    clips_.push_back(clip);
    refreshVisibleExtentLocked();
    return true;
}

TimelineResult TimelineModel::moveClip(std::uint64_t clip_id, std::int64_t delta_frames) {
    std::lock_guard lock(mutex_);
    auto clip = findClip(clip_id);
    if (clip == clips_.end()) {
        return {TimelineStatus::NotFound, 0};
    }
    if (clip->locked) {
        return {TimelineStatus::Locked, clip->start_frame};
    }
    std::int64_t new_start = 0;
    if (!safeAdd(clip->start_frame, delta_frames, new_start) || new_start < 0) {
        return {TimelineStatus::OutOfRange, clip->start_frame};
    }
    if (new_start == clip->start_frame) {
        return {TimelineStatus::NoChange, new_start};
    }
    clip->start_frame = new_start;
    refreshVisibleExtentLocked();
    return {TimelineStatus::Applied, new_start};
}

TimelineResult TimelineModel::trimOutTo(std::uint64_t clip_id, std::int64_t source_out_frame) {
    std::lock_guard lock(mutex_);
    return trimOutToLocked(clip_id, source_out_frame);
}

TimelineResult TimelineModel::trimOutToLocked(std::uint64_t clip_id, std::int64_t source_out_frame) {
    auto clip = findClip(clip_id);
    if (clip == clips_.end()) {
        return {TimelineStatus::NotFound, 0};
    }
    if (clip->locked) {
        return {TimelineStatus::Locked, clip->source_out_frame};
    }
    if (source_out_frame <= clip->source_in_frame) {
        return {TimelineStatus::OutOfRange, clip->source_out_frame};
    }
    if (clip->source_length_frames.has_value() && source_out_frame > *clip->source_length_frames) {
        source_out_frame = *clip->source_length_frames;
    }
    if (source_out_frame <= clip->source_in_frame) {
        return {TimelineStatus::OutOfRange, clip->source_out_frame};
    }
    if (source_out_frame == clip->source_out_frame) {
        return {TimelineStatus::NoChange, source_out_frame};
    }
    std::int64_t new_end = 0;
    const auto duration = source_out_frame - clip->source_in_frame;
    if (!safeAdd(clip->start_frame, duration, new_end)) {
        return {TimelineStatus::OutOfRange, clip->source_out_frame};
    }
    clip->source_out_frame = source_out_frame;
    refreshVisibleExtentLocked();
    return {TimelineStatus::Applied, new_end};
}

TimelineResult TimelineModel::trimOutBy(std::uint64_t clip_id, std::int64_t delta_frames) {
    std::lock_guard lock(mutex_);
    const auto clip = findClip(clip_id);
    if (clip == clips_.end()) {
        return {TimelineStatus::NotFound, 0};
    }
    std::int64_t new_out = 0;
    if (!safeAdd(clip->source_out_frame, delta_frames, new_out)) {
        return {TimelineStatus::OutOfRange, clip->source_out_frame};
    }
    return trimOutToLocked(clip_id, new_out);
}

TimelineResult TimelineModel::setCompositionDuration(std::int64_t duration_frames) {
    std::lock_guard lock(mutex_);
    if (duration_frames <= 0) {
        return {TimelineStatus::InvalidValue, composition_duration_frames_};
    }
    if (duration_frames == composition_duration_frames_) {
        return {TimelineStatus::NoChange, duration_frames};
    }
    composition_duration_frames_ = duration_frames;
    refreshVisibleExtentLocked();
    return {TimelineStatus::Applied, duration_frames};
}

TimelineResult TimelineModel::setStackingOrder(std::uint64_t clip_id, std::int32_t order) {
    std::lock_guard lock(mutex_);
    auto clip = findClip(clip_id);
    if (clip == clips_.end()) {
        return {TimelineStatus::NotFound, 0};
    }
    if (clip->locked) {
        return {TimelineStatus::Locked, clip->stacking_order};
    }
    if (clip->stacking_order == order) {
        return {TimelineStatus::NoChange, order};
    }
    clip->stacking_order = order;
    return {TimelineStatus::Applied, order};
}

bool TimelineViewport::valid() const noexcept {
    return first_visible_frame >= 0 && frames_visible > 0 &&
        first_visible_frame <= std::numeric_limits<std::int64_t>::max() - frames_visible;
}

std::int64_t TimelineViewport::lastVisibleFrame() const noexcept {
    if (!valid()) {
        return 0;
    }
    return first_visible_frame + frames_visible;
}

void TimelineViewport::ensureVisible(std::int64_t playhead_frame,
                                     std::int64_t content_extent_frames) noexcept {
    if (frames_visible <= 0) {
        frames_visible = 1;
    }
    const auto extent = std::max<std::int64_t>(1, content_extent_frames);
    if (playhead_frame < first_visible_frame) {
        first_visible_frame = std::max<std::int64_t>(0, playhead_frame);
    } else if (playhead_frame >= lastVisibleFrame()) {
        first_visible_frame = playhead_frame - frames_visible + 1;
    }
    const auto playhead_extent = playhead_frame == std::numeric_limits<std::int64_t>::max()
        ? playhead_frame : std::max<std::int64_t>(1, playhead_frame + 1);
    first_visible_frame = clampViewportStart(first_visible_frame, frames_visible,
        std::max(extent, playhead_extent));
}

void TimelineViewport::panBy(std::int64_t delta_frames,
                             std::int64_t content_extent_frames) noexcept {
    if (frames_visible <= 0) {
        frames_visible = 1;
    }
    std::int64_t candidate = 0;
    if (!safeAdd(first_visible_frame, delta_frames, candidate)) {
        candidate = delta_frames < 0 ? 0 : std::numeric_limits<std::int64_t>::max();
    }
    first_visible_frame = clampViewportStart(candidate, frames_visible, content_extent_frames);
}

void TimelineViewport::zoomAt(std::int64_t anchor_frame, double zoom_factor,
                              double anchor_screen_fraction,
                              std::int64_t content_extent_frames) noexcept {
    if (!std::isfinite(zoom_factor) || zoom_factor <= 0.0 ||
        !std::isfinite(anchor_screen_fraction)) {
        return;
    }
    anchor_screen_fraction = std::clamp(anchor_screen_fraction, 0.0, 1.0);
    const double current = static_cast<double>(std::max<std::int64_t>(1, frames_visible));
    const double proposed = std::clamp(current / zoom_factor, 1.0,
        static_cast<double>(std::numeric_limits<std::int64_t>::max() / 4));
    const auto new_visible = static_cast<std::int64_t>(std::llround(proposed));
    const double anchor_offset = anchor_screen_fraction * static_cast<double>(new_visible);
    const double new_start = static_cast<double>(anchor_frame) - anchor_offset;
    if (!std::isfinite(new_start) || new_start > static_cast<double>(std::numeric_limits<std::int64_t>::max()) ||
        new_start < static_cast<double>(std::numeric_limits<std::int64_t>::min())) {
        return;
    }
    frames_visible = std::max<std::int64_t>(1, new_visible);
    first_visible_frame = clampViewportStart(static_cast<std::int64_t>(std::llround(new_start)),
        frames_visible, content_extent_frames);
}

} // namespace ae::core
