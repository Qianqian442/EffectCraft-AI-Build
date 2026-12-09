#include "parameter_controller.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace ae::mobile {

ParameterController::ParameterController(ParameterSpec spec, double initial_value)
    : spec_(spec) {
    if (!std::isfinite(spec_.minimum) || !std::isfinite(spec_.maximum) ||
        spec_.minimum > spec_.maximum) {
        spec_.minimum = 0.0;
        spec_.maximum = 1.0;
    }
    if (!std::isfinite(spec_.step) || spec_.step <= 0.0) spec_.step = 0.01;
    if (!std::isfinite(spec_.default_value)) spec_.default_value = spec_.minimum;
    spec_.default_value = normalize(spec_.default_value);
    value_ = normalize(initial_value);
}

double ParameterController::normalize(double value) const noexcept {
    if (!std::isfinite(value)) value = spec_.default_value;
    value = std::clamp(value, spec_.minimum, spec_.maximum);
    if (spec_.integral) value = std::round(value);
    return std::clamp(value, spec_.minimum, spec_.maximum);
}

ParameterSnapshot ParameterController::snapshot() const noexcept {
    std::lock_guard<std::mutex> lock(mutex_);
    return {value_, revision_};
}

std::optional<GestureToken> ParameterController::begin(AdjustMode mode) noexcept {
    std::lock_guard<std::mutex> lock(mutex_);
    // One active edit per parameter prevents competing controls from applying
    // stale touch events to the same value.
    if (active_) return std::nullopt;
    active_ = {next_token_++, revision_};
    if (next_token_ == 0) next_token_ = 1;
    active_mode_ = mode;
    gesture_start_value_ = value_;
    if (mode == AdjustMode::Reset) value_ = spec_.default_value;
    return active_;
}

bool ParameterController::tokenMatches(GestureToken token) const noexcept {
    return token && active_ && token.id == active_.id &&
           token.base_revision == active_.base_revision;
}

bool ParameterController::update(GestureToken token, double value) noexcept {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!tokenMatches(token) || active_mode_ == AdjustMode::Reset) return false;
    value_ = normalize(value);
    return true;
}

bool ParameterController::updateHorizontal(GestureToken token, double delta_pixels,
                                           double pixels_per_unit) noexcept {
    if (!std::isfinite(delta_pixels) || !std::isfinite(pixels_per_unit) ||
        pixels_per_unit <= 0.0) return false;
    std::lock_guard<std::mutex> lock(mutex_);
    if (!tokenMatches(token) || active_mode_ != AdjustMode::HorizontalDrag) return false;
    value_ = normalize(gesture_start_value_ + delta_pixels / pixels_per_unit);
    return true;
}

bool ParameterController::updateStep(GestureToken token, int direction) noexcept {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!tokenMatches(token) || active_mode_ != AdjustMode::Step) return false;
    if (direction == 0) return true;
    value_ = normalize(value_ + (direction > 0 ? spec_.step : -spec_.step));
    return true;
}

bool ParameterController::commit(GestureToken token) noexcept {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!tokenMatches(token)) return false;
    if (value_ != gesture_start_value_) ++revision_;
    active_ = {};
    return true;
}

bool ParameterController::cancel(GestureToken token) noexcept {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!tokenMatches(token)) return false;
    value_ = gesture_start_value_;
    active_ = {};
    return true;
}

} // namespace ae::mobile
