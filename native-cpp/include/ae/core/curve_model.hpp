#pragma once

#include <cstdint>
#include <mutex>
#include <optional>
#include <string>
#include <vector>

namespace ae::core {

enum class Interpolation : std::uint8_t {
    Linear,
    Hold,
    Bezier,
    AbsentMotion
};

struct CurveKeyframe {
    std::int64_t time{0};
    double value{0.0};
    Interpolation outgoing{Interpolation::Linear};
    double outgoing_time{1.0 / 3.0};
    double outgoing_value{1.0 / 3.0};
    double incoming_time{2.0 / 3.0};
    double incoming_value{2.0 / 3.0};
    // Apache-2.0 AbsentMotion easing specification for the outgoing segment.
    std::string easing{"linear"};
};

class CurveModel final {
public:
    [[nodiscard]] std::vector<CurveKeyframe> keys() const;
    [[nodiscard]] bool empty() const;
    [[nodiscard]] bool valid() const;

    [[nodiscard]] bool upsert(CurveKeyframe key);
    [[nodiscard]] bool erase(std::int64_t time);
    [[nodiscard]] bool move(std::int64_t from_time, std::int64_t to_time);
    [[nodiscard]] bool setSegmentEasing(std::int64_t from_time, std::string easing);
    [[nodiscard]] std::optional<double> evaluate(std::int64_t time) const;

private:
    [[nodiscard]] bool validLocked() const noexcept;

    mutable std::mutex mutex_;
    std::vector<CurveKeyframe> keys_;
};

} // namespace ae::core
