#include "ae/core/parameter_controller.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cctype>
#include <limits>
#include <utility>

namespace ae::core {
namespace {

[[nodiscard]] bool finite(double value) noexcept {
    return std::isfinite(value);
}

[[nodiscard]] std::string_view trim(std::string_view value) noexcept {
    while (!value.empty() && std::isspace(static_cast<unsigned char>(value.front())) != 0) {
        value.remove_prefix(1);
    }
    while (!value.empty() && std::isspace(static_cast<unsigned char>(value.back())) != 0) {
        value.remove_suffix(1);
    }
    return value;
}

} // namespace

ParameterController::ParameterController(ParameterSpec spec)
    : spec_(std::move(spec)), valid_(specValid()) {
    if (valid_) {
        value_ = std::clamp(spec_.initial, spec_.minimum, spec_.maximum);
    }
    gesture_start_value_ = value_;
}

bool ParameterController::specValid() const noexcept {
    if (spec_.stable_id.empty() || !finite(spec_.minimum) || !finite(spec_.maximum) ||
        !finite(spec_.initial) || !finite(spec_.step) ||
        !finite(spec_.horizontal_units_per_pixel) || !finite(spec_.wheel_units_per_tick) ||
        !finite(spec_.fallback_steps_per_range)) {
        return false;
    }
    if (spec_.minimum > spec_.maximum || spec_.step < 0.0 ||
        spec_.horizontal_units_per_pixel < 0.0 || spec_.wheel_units_per_tick < 0.0 ||
        spec_.fallback_steps_per_range <= 0.0) {
        return false;
    }
    return finite(spec_.maximum - spec_.minimum);
}

bool ParameterController::valid() const noexcept {
    return valid_;
}

Snapshot ParameterController::snapshot() const {
    std::lock_guard lock(mutex_);
    return Snapshot{
        spec_.stable_id,
        value_,
        generation_,
        revision_,
        active_gesture_.has_value(),
        active_gesture_.has_value() && value_ != gesture_start_value_
    };
}

NumericSnapshot ParameterController::numericSnapshot() const noexcept {
    std::lock_guard lock(mutex_);
    return NumericSnapshot{value_, revision_, generation_, active_gesture_.has_value()};
}

GestureToken ParameterController::beginGesture() {
    std::lock_guard lock(mutex_);
    if (!valid_) {
        return {};
    }
    cancelActiveLocked();
    if (next_gesture_id_ == std::numeric_limits<std::uint64_t>::max()) {
        ++generation_;
        next_gesture_id_ = 1;
    }
    const GestureToken token{next_gesture_id_++, generation_};
    active_gesture_ = token;
    gesture_start_value_ = value_;
    return token;
}

bool ParameterController::tokenMatches(const GestureToken& token) const noexcept {
    return token && active_gesture_.has_value() &&
        token.id == active_gesture_->id && token.generation == generation_ &&
        token.generation == active_gesture_->generation;
}

std::optional<double> ParameterController::parseText(std::string_view text) const noexcept {
    text = trim(text);
    if (text.empty() || text.size() >= 128) {
        return std::nullopt;
    }

    // Parse into a bounded stack buffer: malformed or very long third-party parameter text
    // must not trigger unbounded temporary allocations from the adjustment path.
    std::array<char, 128> buffer{};
    bool saw_comma = false;
    bool saw_dot = false;
    for (std::size_t index = 0; index < text.size(); ++index) {
        char ch = text[index];
        if (ch == ',') {
            if (saw_comma || saw_dot) {
                return std::nullopt;
            }
            saw_comma = true;
            ch = '.';
        } else if (ch == '.') {
            if (saw_dot) {
                return std::nullopt;
            }
            saw_dot = true;
        }
        buffer[index] = ch;
    }

    // Strict decimal/scientific parser: floating-point std::from_chars is absent from
    // some supported Android NDK libc++ releases. Do not rely on the process locale.
    std::size_t cursor = 0;
    bool negative = false;
    if (buffer[cursor] == '+' || buffer[cursor] == '-') {
        negative = buffer[cursor] == '-';
        ++cursor;
    }

    long double mantissa = 0.0L;
    std::size_t digit_count = 0;
    std::size_t fractional_digits = 0;
    bool fractional = false;
    for (; cursor < text.size(); ++cursor) {
        const char ch = buffer[cursor];
        if (ch >= '0' && ch <= '9') {
            mantissa = mantissa * 10.0L + static_cast<long double>(ch - '0');
            if (!std::isfinite(mantissa)) {
                return std::nullopt;
            }
            ++digit_count;
            if (fractional) {
                ++fractional_digits;
            }
        } else if (ch == '.' && !fractional) {
            fractional = true;
        } else {
            break;
        }
    }
    if (digit_count == 0) {
        return std::nullopt;
    }

    int explicit_exponent = 0;
    if (cursor < text.size() && (buffer[cursor] == 'e' || buffer[cursor] == 'E')) {
        ++cursor;
        bool exponent_negative = false;
        if (cursor < text.size() && (buffer[cursor] == '+' || buffer[cursor] == '-')) {
            exponent_negative = buffer[cursor] == '-';
            ++cursor;
        }
        if (cursor >= text.size() || buffer[cursor] < '0' || buffer[cursor] > '9') {
            return std::nullopt;
        }
        for (; cursor < text.size() && buffer[cursor] >= '0' && buffer[cursor] <= '9'; ++cursor) {
            explicit_exponent = std::min(10000, explicit_exponent * 10 + (buffer[cursor] - '0'));
        }
        if (exponent_negative) {
            explicit_exponent = -explicit_exponent;
        }
    }
    if (cursor != text.size()) {
        return std::nullopt;
    }

    const auto fractional_scale = static_cast<int>(std::min<std::size_t>(fractional_digits, 10000));
    const int scale = std::clamp(explicit_exponent - fractional_scale, -10000, 10000);
    long double parsed = mantissa * std::pow(10.0L, static_cast<long double>(scale));
    if (negative) {
        parsed = -parsed;
    }
    if (!std::isfinite(parsed) ||
        std::abs(parsed) > static_cast<long double>(std::numeric_limits<double>::max())) {
        return std::nullopt;
    }
    const double result = static_cast<double>(parsed);
    return finite(result) ? std::optional<double>{result} : std::nullopt;
}

std::optional<double> ParameterController::normalized(double candidate) const noexcept {
    if (!finite(candidate)) {
        return std::nullopt;
    }
    double bounded = std::clamp(candidate, spec_.minimum, spec_.maximum);
    if (spec_.step > 0.0) {
        const double offset = bounded - spec_.minimum;
        const double units = offset / spec_.step;
        if (!finite(offset) || !finite(units)) {
            return std::nullopt;
        }
        const double snapped = spec_.minimum + std::round(units) * spec_.step;
        if (!finite(snapped)) {
            return std::nullopt;
        }
        bounded = std::clamp(snapped, spec_.minimum, spec_.maximum);
    }
    return finite(bounded) ? std::optional<double>{bounded} : std::nullopt;
}

ApplyResult ParameterController::result(Status status) const noexcept {
    return ApplyResult{status, value_, revision_};
}

ApplyResult ParameterController::adjust(GestureToken token, const AdjustmentEvent& event) {
    std::lock_guard lock(mutex_);
    if (!valid_) {
        return result(Status::InvalidSpecification);
    }
    if (!tokenMatches(token)) {
        return result(token.generation != generation_ ? Status::StaleGesture : Status::InvalidGesture);
    }
    if (!finite(event.multiplier) || event.multiplier <= 0.0) {
        return result(Status::InvalidValue);
    }

    double candidate = value_;
    switch (event.kind) {
    case AdjustmentKind::HorizontalDrag: {
        // event.value is the per-frame delta, not the cumulative displacement from drag start.
        if (!finite(event.value)) {
            return result(Status::InvalidValue);
        }
        const double delta = event.value * spec_.horizontal_units_per_pixel * event.multiplier;
        if (!finite(delta)) {
            return result(Status::InvalidValue);
        }
        candidate += delta;
        break;
    }
    case AdjustmentKind::Slider: {
        if (!finite(event.value)) {
            return result(Status::InvalidValue);
        }
        const double fraction = std::clamp(event.value, 0.0, 1.0);
        candidate = spec_.minimum + fraction * (spec_.maximum - spec_.minimum);
        break;
    }
    case AdjustmentKind::TextInput: {
        const auto parsed = parseText(event.text);
        if (!parsed.has_value()) {
            return result(Status::InvalidValue);
        }
        candidate = *parsed;
        break;
    }
    case AdjustmentKind::Wheel: {
        if (!finite(event.value)) {
            return result(Status::InvalidValue);
        }
        const double delta = event.value * spec_.wheel_units_per_tick * event.multiplier;
        if (!finite(delta)) {
            return result(Status::InvalidValue);
        }
        candidate += delta;
        break;
    }
    case AdjustmentKind::Step: {
        if (!finite(event.value)) {
            return result(Status::InvalidValue);
        }
        const double span = spec_.maximum - spec_.minimum;
        const double increment = spec_.step > 0.0
            ? spec_.step
            : span / spec_.fallback_steps_per_range;
        const double delta = event.value * increment * event.multiplier;
        if (!finite(increment) || !finite(delta)) {
            return result(Status::InvalidValue);
        }
        candidate += delta;
        break;
    }
    case AdjustmentKind::Reset:
        candidate = spec_.initial;
        break;
    case AdjustmentKind::AbsoluteValue:
        if (!finite(event.value)) {
            return result(Status::InvalidValue);
        }
        candidate = event.value;
        break;
    }

    const auto safe_candidate = normalized(candidate);
    if (!safe_candidate.has_value()) {
        return result(Status::InvalidValue);
    }
    if (*safe_candidate == value_) {
        return result(Status::NoChange);
    }
    value_ = *safe_candidate;
    ++revision_;
    return result(Status::Applied);
}

CommitResult ParameterController::commitGesture(GestureToken token) {
    std::lock_guard lock(mutex_);
    if (!valid_) {
        return CommitResult{Status::InvalidSpecification, std::nullopt};
    }
    if (!tokenMatches(token)) {
        return CommitResult{Status::StaleGesture, std::nullopt};
    }

    std::optional<CommittedChange> change;
    if (value_ != gesture_start_value_) {
        change = CommittedChange{
            spec_.stable_id,
            gesture_start_value_,
            value_,
            token.id,
            generation_,
            revision_
        };
    }
    active_gesture_.reset();
    gesture_start_value_ = value_;
    return CommitResult{change.has_value() ? Status::Applied : Status::NoChange, std::move(change)};
}

ApplyResult ParameterController::cancelGesture(GestureToken token) {
    std::lock_guard lock(mutex_);
    if (!valid_) {
        return result(Status::InvalidSpecification);
    }
    if (!tokenMatches(token)) {
        return result(Status::StaleGesture);
    }
    const bool changed = value_ != gesture_start_value_;
    value_ = gesture_start_value_;
    active_gesture_.reset();
    if (changed) {
        ++revision_;
        return result(Status::Applied);
    }
    return result(Status::NoChange);
}

void ParameterController::cancelActiveLocked() noexcept {
    if (!active_gesture_.has_value()) {
        return;
    }
    if (value_ != gesture_start_value_) {
        value_ = gesture_start_value_;
        ++revision_;
    }
    active_gesture_.reset();
}

void ParameterController::invalidateGestures() {
    std::lock_guard lock(mutex_);
    cancelActiveLocked();
    ++generation_;
}

ApplyResult ParameterController::setExternalValue(double value) {
    std::lock_guard lock(mutex_);
    if (!valid_) {
        return result(Status::InvalidSpecification);
    }
    const auto safe_value = normalized(value);
    if (!safe_value.has_value()) {
        return result(Status::InvalidValue);
    }
    cancelActiveLocked();
    ++generation_;
    if (*safe_value == value_) {
        return result(Status::NoChange);
    }
    value_ = *safe_value;
    ++revision_;
    gesture_start_value_ = value_;
    return result(Status::Applied);
}

} // namespace ae::core
