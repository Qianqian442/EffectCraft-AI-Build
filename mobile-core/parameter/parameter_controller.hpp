#pragma once

#include <cstdint>
#include <mutex>
#include <optional>

namespace ae::mobile {

enum class AdjustMode : std::uint8_t {
    HorizontalDrag,
    Slider,
    NumericInput,
    Step,
    Reset
};

struct ParameterSpec {
    double minimum = 0.0;
    double maximum = 1.0;
    double step = 0.01;
    double default_value = 0.0;
    bool integral = false;
};

struct ParameterSnapshot {
    double value = 0.0;
    std::uint64_t revision = 0;
};

struct GestureToken {
    std::uint64_t id = 0;
    std::uint64_t base_revision = 0;
    explicit operator bool() const noexcept { return id != 0; }
};

// UI-agnostic controller. The Android UI can expose several controls for the
// same parameter; every control must use the same begin/update/commit path.
class ParameterController final {
public:
    explicit ParameterController(ParameterSpec spec, double initial_value);

    ParameterSnapshot snapshot() const noexcept;
    std::optional<GestureToken> begin(AdjustMode mode) noexcept;
    bool update(GestureToken token, double value) noexcept;
    bool updateHorizontal(GestureToken token, double delta_pixels,
                          double pixels_per_unit) noexcept;
    bool updateStep(GestureToken token, int direction) noexcept;
    bool commit(GestureToken token) noexcept;
    bool cancel(GestureToken token) noexcept;

private:
    double normalize(double value) const noexcept;
    bool tokenMatches(GestureToken token) const noexcept;

    ParameterSpec spec_;
    mutable std::mutex mutex_;
    double value_ = 0.0;
    double gesture_start_value_ = 0.0;
    std::uint64_t revision_ = 0;
    std::uint64_t next_token_ = 1;
    GestureToken active_{};
    AdjustMode active_mode_ = AdjustMode::Slider;
};

} // namespace ae::mobile
