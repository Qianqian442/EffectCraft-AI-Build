#pragma once

#include <array>
#include <cstdint>
#include <mutex>
#include <memory>
#include <cstddef>
#include <optional>
#include <string>
#include <vector>

namespace ae::core {

inline constexpr std::int64_t kAnimationTicksPerSecond = 254016000000LL;

enum class AnimationInterpolation : std::uint8_t {
    Linear,
    Bezier,
    Hold
};

enum class AnimationValueKind : std::uint8_t {
    Scalar,
    Boolean,
    Enumeration,
    Vector2,
    Vector3,
    Color,
    Opaque
};

struct AnimationEase {
    double speed{0.0};       // Value units per second.
    double influence{1.0/6.0}; // Fraction of adjacent segment duration, [0,1] at evaluation.
};

struct AnimationValue {
    AnimationValueKind kind{AnimationValueKind::Scalar};
    std::array<double, 4> components{};
    std::shared_ptr<const std::string> opaque_payload;

    [[nodiscard]] std::size_t dimensions() const noexcept;
    [[nodiscard]] bool interpolates() const noexcept;
    [[nodiscard]] bool finite() const noexcept;
    [[nodiscard]] static AnimationValue scalar(double value) noexcept;
    [[nodiscard]] static AnimationValue vector2(double x, double y) noexcept;
    [[nodiscard]] static AnimationValue vector3(double x, double y, double z) noexcept;
    [[nodiscard]] static AnimationValue color(double r, double g, double b, double a) noexcept;
};

struct AnimationKeyframe {
    std::int64_t time{0};
    AnimationValue value;
    AnimationInterpolation in_interpolation{AnimationInterpolation::Linear};
    AnimationInterpolation out_interpolation{AnimationInterpolation::Linear};
    std::vector<AnimationEase> in_ease;
    std::vector<AnimationEase> out_ease;
    bool continuous{false};
    bool auto_bezier{false};
    std::array<double, 3> spatial_in{};
    std::array<double, 3> spatial_out{};
    bool spatial_auto{true};
    bool spatial_continuous{false};
    bool roving{false};
    std::uint8_t label{0};
    bool muted{false};
};

struct AnimationMetrics {
    std::uint64_t key_count{0};
    std::uint64_t revision{0};
    std::uint64_t generation{0};
};

struct AnimationSnapshot {
    std::vector<AnimationKeyframe> keys;
    std::uint64_t revision{0};
    std::uint64_t generation{0};
};

class AnimationModel final {
public:
    AnimationModel() = default;
    AnimationModel(const AnimationModel&) = delete;
    AnimationModel& operator=(const AnimationModel&) = delete;

    [[nodiscard]] AnimationSnapshot snapshot() const;
    [[nodiscard]] AnimationMetrics metrics() const;
    [[nodiscard]] std::size_t size() const;
    [[nodiscard]] std::optional<AnimationKeyframe> keyAt(std::size_t index) const;
    [[nodiscard]] bool upsert(AnimationKeyframe key);
    [[nodiscard]] bool erase(std::int64_t time);
    [[nodiscard]] bool move(std::int64_t from_time, std::int64_t to_time);
    [[nodiscard]] bool setMuted(std::int64_t time, bool muted);
    [[nodiscard]] bool setRoving(std::int64_t time, bool roving);
    [[nodiscard]] std::optional<AnimationValue> evaluate(std::int64_t time, bool spatial) const;
    [[nodiscard]] std::vector<double> velocity(std::int64_t time, bool spatial) const;
    [[nodiscard]] bool retimeRoving(bool spatial);
    void timeReverse();
    void clear();

private:
    [[nodiscard]] static bool validKey(const AnimationKeyframe& key) noexcept;
    [[nodiscard]] static bool validKeys(const std::vector<AnimationKeyframe>& keys) noexcept;
    [[nodiscard]] static std::optional<AnimationValue> evaluateKeys(
        const std::vector<AnimationKeyframe>& keys,
        const std::vector<std::size_t>& active_indices,
        std::int64_t time, bool spatial);
    void rebuildActiveIndicesLocked();
    [[nodiscard]] static double spatialSegmentLength(
        const std::vector<AnimationKeyframe>& keys, std::size_t index) noexcept;

    mutable std::mutex mutex_;
    std::vector<AnimationKeyframe> keys_;
    // Rebuilt only on edits; per-frame evaluation dereferences these indices without copying keys.
    std::vector<std::size_t> active_indices_;
    std::uint64_t revision_{0};
    std::uint64_t generation_{1};
};

} // namespace ae::core
