#include "ae/core/curve_model.hpp"
#include "easing.h"

#include <algorithm>
#include <cmath>
#include <sstream>
#include <string>
#include <string_view>

namespace ae::core {
namespace {

[[nodiscard]] bool finite(double value) noexcept {
    return std::isfinite(value);
}

[[nodiscard]] bool validAbsentMotionEasing(std::string_view text) noexcept {
    if (text.empty() || text.size() > 128) {
        return false;
    }
    std::istringstream input{std::string(text)};
    std::string token;
    while (input >> token) {
        if (token != "local" && token != "reverse") {
            break;
        }
    }
    std::size_t minimum = 0;
    std::size_t maximum = 0;
    if (token == "linear") {
        minimum = maximum = 0;
    } else if (token == "cubicBezier" || token == "elastic" || token == "cyclic") {
        minimum = maximum = 4;
    } else if (token == "bounce" || token == "step" || token == "elasticStep") {
        minimum = maximum = 2;
    } else if (token == "random") {
        minimum = 3;
        maximum = 6;
    } else {
        return false;
    }
    std::size_t count = 0;
    double value = 0.0;
    while (input >> value) {
        if (!finite(value) || ++count > maximum) {
            return false;
        }
    }
    return input.eof() && count >= minimum && count <= maximum;
}

[[nodiscard]] bool validKey(const CurveKeyframe& key) noexcept {
    return finite(key.value) && finite(key.outgoing_time) && finite(key.outgoing_value) &&
        finite(key.incoming_time) && finite(key.incoming_value) &&
        key.easing.find('\0') == std::string::npos && key.easing.size() <= 128 &&
        (key.outgoing != Interpolation::AbsentMotion || validAbsentMotionEasing(key.easing));
}

[[nodiscard]] double cubic(double p0, double p1, double p2, double p3, double t) noexcept {
    const double one_minus_t = 1.0 - t;
    const double a = one_minus_t * one_minus_t * one_minus_t * p0;
    const double b = 3.0 * one_minus_t * one_minus_t * t * p1;
    const double c = 3.0 * one_minus_t * t * t * p2;
    const double d = t * t * t * p3;
    return a + b + c + d;
}

[[nodiscard]] std::optional<double> evaluateBezier(
    const CurveKeyframe& left,
    const CurveKeyframe& right,
    double progress) noexcept {
    const double x1 = std::clamp(left.outgoing_time, 0.0, 1.0);
    const double x2 = std::clamp(right.incoming_time, 0.0, 1.0);
    if (x1 > x2) {
        return std::nullopt;
    }

    double low = 0.0;
    double high = 1.0;
    double parameter = progress;
    for (int iteration = 0; iteration < 56; ++iteration) {
        parameter = (low + high) * 0.5;
        const double x = cubic(0.0, x1, x2, 1.0, parameter);
        if (!finite(x)) {
            return std::nullopt;
        }
        if (x < progress) {
            low = parameter;
        } else {
            high = parameter;
        }
    }

    const double delta = right.value - left.value;
    if (!finite(delta)) {
        return std::nullopt;
    }
    const double y1 = left.value + left.outgoing_value * delta;
    const double y2 = left.value + right.incoming_value * delta;
    if (!finite(y1) || !finite(y2)) {
        return std::nullopt;
    }
    const double value = cubic(left.value, y1, y2, right.value, parameter);
    return finite(value) ? std::optional<double>{value} : std::nullopt;
}

} // namespace

std::vector<CurveKeyframe> CurveModel::keys() const {
    std::lock_guard lock(mutex_);
    return keys_;
}

bool CurveModel::empty() const {
    std::lock_guard lock(mutex_);
    return keys_.empty();
}

bool CurveModel::valid() const {
    std::lock_guard lock(mutex_);
    return validLocked();
}

bool CurveModel::validLocked() const noexcept {
    for (std::size_t index = 0; index < keys_.size(); ++index) {
        if (!validKey(keys_[index])) {
            return false;
        }
        if (index > 0 && keys_[index - 1].time >= keys_[index].time) {
            return false;
        }
        if (index + 1 < keys_.size() && keys_[index].outgoing == Interpolation::Bezier) {
            const double x1 = std::clamp(keys_[index].outgoing_time, 0.0, 1.0);
            const double x2 = std::clamp(keys_[index + 1].incoming_time, 0.0, 1.0);
            if (x1 > x2) {
                return false;
            }
        }
    }
    return true;
}

bool CurveModel::upsert(CurveKeyframe key) {
    std::lock_guard lock(mutex_);
    if (!validKey(key)) {
        return false;
    }
    const auto position = std::lower_bound(keys_.begin(), keys_.end(), key.time,
        [](const CurveKeyframe& existing, std::int64_t time) { return existing.time < time; });
    if (position != keys_.end() && position->time == key.time) {
        const auto old = *position;
        *position = key;
        if (!validLocked()) {
            *position = old;
            return false;
        }
        return true;
    }
    const auto inserted = keys_.insert(position, key);
    if (!validLocked()) {
        keys_.erase(inserted);
        return false;
    }
    return true;
}

bool CurveModel::erase(std::int64_t time) {
    std::lock_guard lock(mutex_);
    const auto position = std::lower_bound(keys_.begin(), keys_.end(), time,
        [](const CurveKeyframe& key, std::int64_t target) { return key.time < target; });
    if (position == keys_.end() || position->time != time) {
        return false;
    }
    const CurveKeyframe removed = *position;
    keys_.erase(position);
    if (!validLocked()) {
        const auto restore = std::lower_bound(keys_.begin(), keys_.end(), time,
            [](const CurveKeyframe& key, std::int64_t target) { return key.time < target; });
        keys_.insert(restore, removed);
        return false;
    }
    return true;
}

bool CurveModel::move(std::int64_t from_time, std::int64_t to_time) {
    std::lock_guard lock(mutex_);
    if (from_time == to_time) {
        return true;
    }
    const auto source = std::lower_bound(keys_.begin(), keys_.end(), from_time,
        [](const CurveKeyframe& key, std::int64_t target) { return key.time < target; });
    if (source == keys_.end() || source->time != from_time) {
        return false;
    }
    const auto collision = std::lower_bound(keys_.begin(), keys_.end(), to_time,
        [](const CurveKeyframe& key, std::int64_t target) { return key.time < target; });
    if (collision != keys_.end() && collision->time == to_time) {
        return false;
    }

    const CurveKeyframe original = *source;
    keys_.erase(source);
    CurveKeyframe moved = original;
    moved.time = to_time;
    const auto destination = std::lower_bound(keys_.begin(), keys_.end(), to_time,
        [](const CurveKeyframe& key, std::int64_t target) { return key.time < target; });
    keys_.insert(destination, moved);
    if (!validLocked()) {
        const auto new_position = std::lower_bound(keys_.begin(), keys_.end(), to_time,
            [](const CurveKeyframe& key, std::int64_t target) { return key.time < target; });
        if (new_position != keys_.end() && new_position->time == to_time) {
            keys_.erase(new_position);
        }
        const auto restore = std::lower_bound(keys_.begin(), keys_.end(), from_time,
            [](const CurveKeyframe& key, std::int64_t target) { return key.time < target; });
        keys_.insert(restore, original);
        return false;
    }
    return true;
}

bool CurveModel::setSegmentEasing(std::int64_t from_time, std::string easing) {
    std::lock_guard lock(mutex_);
    if (!validAbsentMotionEasing(easing)) {
        return false;
    }
    const auto position = std::lower_bound(keys_.begin(), keys_.end(), from_time,
        [](const CurveKeyframe& key, std::int64_t target) { return key.time < target; });
    if (position == keys_.end() || position->time != from_time || std::next(position) == keys_.end()) {
        return false;
    }
    const CurveKeyframe original = *position;
    position->outgoing = Interpolation::AbsentMotion;
    position->easing = std::move(easing);
    if (!validLocked()) {
        *position = original;
        return false;
    }
    return true;
}

std::optional<double> CurveModel::evaluate(std::int64_t time) const {
    std::lock_guard lock(mutex_);
    if (keys_.empty() || !validLocked()) {
        return std::nullopt;
    }
    if (time <= keys_.front().time) {
        return keys_.front().value;
    }
    if (time >= keys_.back().time) {
        return keys_.back().value;
    }

    const auto right = std::upper_bound(keys_.begin(), keys_.end(), time,
        [](std::int64_t target, const CurveKeyframe& key) { return target < key.time; });
    if (right == keys_.begin() || right == keys_.end()) {
        return std::nullopt;
    }
    const auto left = std::prev(right);
    const long double span = static_cast<long double>(right->time) - static_cast<long double>(left->time);
    const long double offset = static_cast<long double>(time) - static_cast<long double>(left->time);
    if (span <= 0.0L || offset < 0.0L || offset > span) {
        return std::nullopt;
    }
    const double progress = static_cast<double>(offset / span);
    if (!finite(progress)) {
        return std::nullopt;
    }

    switch (left->outgoing) {
    case Interpolation::Hold:
        return left->value;
    case Interpolation::Linear: {
        const double value = left->value + (right->value - left->value) * progress;
        return finite(value) ? std::optional<double>{value} : std::nullopt;
    }
    case Interpolation::Bezier:
        return evaluateBezier(*left, *right, progress);
    case Interpolation::AbsentMotion: {
        const auto easing = am::ParseEasing(left->easing.c_str());
        const double eased = static_cast<double>(am::Ease(easing, static_cast<float>(progress)));
        if (!finite(eased)) {
            return std::nullopt;
        }
        const double value = left->value + (right->value - left->value) * eased;
        return finite(value) ? std::optional<double>{value} : std::nullopt;
    }
    }
    return std::nullopt;
}

} // namespace ae::core
