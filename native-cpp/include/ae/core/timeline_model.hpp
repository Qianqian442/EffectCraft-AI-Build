#pragma once

#include <cstddef>
#include <cstdint>
#include <mutex>
#include <optional>
#include <vector>

namespace ae::core {

struct RationalFrameRate {
    std::int64_t numerator{30};
    std::int64_t denominator{1};

    [[nodiscard]] static std::optional<RationalFrameRate> make(
        std::int64_t numerator, std::int64_t denominator) noexcept;
    [[nodiscard]] double framesPerSecond() const noexcept;
};

struct TimelineClip {
    std::uint64_t id{0};
    std::uint64_t track_id{0};
    std::int64_t start_frame{0};
    std::int64_t source_in_frame{0};
    std::int64_t source_out_frame{1}; // exclusive
    std::optional<std::int64_t> source_length_frames;
    std::int32_t stacking_order{0};
    bool locked{false};

    [[nodiscard]] std::optional<std::int64_t> durationFrames() const noexcept;
    [[nodiscard]] std::optional<std::int64_t> endFrame() const noexcept;
};

enum class TimelineStatus : std::uint8_t {
    Applied,
    NoChange,
    NotFound,
    Locked,
    InvalidValue,
    OutOfRange,
    Collision
};

struct TimelineResult {
    TimelineStatus status{TimelineStatus::InvalidValue};
    std::int64_t value{0};
};

struct TimelineMetrics {
    RationalFrameRate frame_rate;
    std::int64_t composition_duration_frames{1};
    std::int64_t visible_extent_frames{1};
    std::size_t clip_count{0};
};

struct TimelineSnapshot {
    RationalFrameRate frame_rate;
    std::int64_t composition_duration_frames{1};
    std::int64_t visible_extent_frames{1};
    std::vector<TimelineClip> clips;
};

// Thread-safe edit model. Frame indices are integral and out-points are exclusive.
class TimelineModel final {
public:
    explicit TimelineModel(RationalFrameRate rate, std::int64_t composition_duration_frames);

    [[nodiscard]] TimelineSnapshot snapshot() const;
    [[nodiscard]] TimelineMetrics metrics() const;
    [[nodiscard]] std::size_t clipCount() const;
    [[nodiscard]] std::optional<TimelineClip> clipAt(std::size_t index) const;
    [[nodiscard]] bool addClip(TimelineClip clip);
    [[nodiscard]] TimelineResult removeClip(std::uint64_t clip_id);
    [[nodiscard]] TimelineResult moveClip(std::uint64_t clip_id, std::int64_t delta_frames);
    [[nodiscard]] TimelineResult trimOutTo(std::uint64_t clip_id, std::int64_t source_out_frame);
    [[nodiscard]] TimelineResult trimOutBy(std::uint64_t clip_id, std::int64_t delta_frames);
    [[nodiscard]] TimelineResult setCompositionDuration(std::int64_t duration_frames);
    [[nodiscard]] TimelineResult setStackingOrder(std::uint64_t clip_id, std::int32_t order);

private:
    [[nodiscard]] std::vector<TimelineClip>::iterator findClip(std::uint64_t clip_id) noexcept;
    [[nodiscard]] std::vector<TimelineClip>::const_iterator findClip(std::uint64_t clip_id) const noexcept;
    [[nodiscard]] std::int64_t visibleExtentLocked() const noexcept;
    void refreshVisibleExtentLocked() noexcept;
    [[nodiscard]] TimelineResult trimOutToLocked(std::uint64_t clip_id, std::int64_t source_out_frame);

    mutable std::mutex mutex_;
    RationalFrameRate frame_rate_;
    std::int64_t composition_duration_frames_{1};
    std::int64_t visible_extent_frames_{1};
    std::vector<TimelineClip> clips_;
};

struct TimelineViewport {
    std::int64_t first_visible_frame{0};
    std::int64_t frames_visible{300};

    [[nodiscard]] bool valid() const noexcept;
    [[nodiscard]] std::int64_t lastVisibleFrame() const noexcept;
    void ensureVisible(std::int64_t playhead_frame, std::int64_t content_extent_frames) noexcept;
    void panBy(std::int64_t delta_frames, std::int64_t content_extent_frames) noexcept;
    void zoomAt(std::int64_t anchor_frame, double zoom_factor,
                double anchor_screen_fraction, std::int64_t content_extent_frames) noexcept;
};

} // namespace ae::core
