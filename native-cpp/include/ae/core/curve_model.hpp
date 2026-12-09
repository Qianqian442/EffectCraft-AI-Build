#pragma once

#include <cstdint>
#include <optional>
#include <vector>

namespace ae::core {

enum class Interpolation : std::uint8_t {
    Linear,
    Hold,
    Bezier
};

struct CurveKeyframe {
    std::int64_t time{0};
    double value{0.0};
    Interpolation outgoing{Interpolation::Linear};
    // Normalized cubic-Bezier control-point coordinates. Values may leave [0, 1]
    // to support intentional overshoot; time handles must form a monotonic segment.
    double outgoing_time{1.0 / 3.0};
    double outgoing_value{1.0 / 3.0};
    double incoming_time{2.0 / 3.0};
    double incoming_value{2.0 / 3.0};
};

class CurveModel final {
public:
    [[nodiscard]] const std::vector<CurveKeyframe>& keys() const noexcept { return keys_; }
    [[nodiscard]] bool empty() const noexcept { return keys_.empty(); }
    [[nodiscard]] bool valid() const noexcept;

    // Inserts a new key at a unique time or replaces the key at that time.
    [[nodiscard]] bool upsert(CurveKeyframe key);
    [[nodiscard]] bool erase(std::int64_t time);
    // Move is atomic: invalid or colliding destination times leave the curve untouched.
    [[nodiscard]] bool move(std::int64_t from_time, std::int64_t to_time);
    [[nodiscard]] std::optional<double> evaluate(std::int64_t time) const noexcept;

private:
    std::vector<CurveKeyframe> keys_;
};

} // namespace ae::core
