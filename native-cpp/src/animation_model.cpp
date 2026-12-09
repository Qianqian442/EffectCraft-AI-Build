#include "ae/core/animation_model.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <numeric>
#include <utility>

namespace ae::core {
namespace {

[[nodiscard]] bool finite(double value) noexcept {
    return std::isfinite(value);
}

[[nodiscard]] double seconds(std::int64_t tick) noexcept {
    return static_cast<double>(tick) / static_cast<double>(kAnimationTicksPerSecond);
}

[[nodiscard]] double cubic(double p0, double p1, double p2, double p3, double t) noexcept {
    const double v = 1.0 - t;
    return v*v*v*p0 + 3.0*v*v*t*p1 + 3.0*v*t*t*p2 + t*t*t*p3;
}

[[nodiscard]] double cubicDerivative(double p0, double p1, double p2, double p3, double t) noexcept {
    const double v = 1.0 - t;
    return 3.0*v*v*(p1-p0) + 6.0*v*t*(p2-p1) + 3.0*t*t*(p3-p2);
}

[[nodiscard]] double solveBezierTime(double x1, double x2, double x) noexcept {
    if (!finite(x1) || !finite(x2) || !finite(x)) {
        return std::clamp(x, 0.0, 1.0);
    }
    const double i0 = std::clamp(x1, 0.0, 1.0);
    const double i1 = std::clamp(x2, 0.0, 1.0);
    const double target = std::clamp(x, 0.0, 1.0);
    if (i0 == 1.0 && i1 == 1.0) {
        return std::clamp(0.5 + std::cbrt((target - 0.5) * 0.25), 0.0, 1.0);
    }

    double u = target;
    for (int iteration = 0; iteration < 8; ++iteration) {
        const double error = cubic(0.0, i0, 1.0-i1, 1.0, u) - target;
        const double derivative = cubicDerivative(0.0, i0, 1.0-i1, 1.0, u);
        if (!finite(error) || !finite(derivative) || std::abs(derivative) < 1e-12) {
            break;
        }
        if (std::abs(error / derivative) < 1e-12) {
            return std::clamp(u, 0.0, 1.0);
        }
        const double next = u - error / derivative;
        if (!finite(next) || next < 0.0 || next > 1.0) {
            break;
        }
        u = next;
    }

    double low = 0.0;
    double high = 1.0;
    for (int iteration = 0; iteration < 60; ++iteration) {
        const double middle = (low + high) * 0.5;
        if (cubic(0.0, i0, 1.0-i1, 1.0, middle) < target) {
            low = middle;
        } else {
            high = middle;
        }
    }
    return (low + high) * 0.5;
}

[[nodiscard]] double easeProgress(double out_speed_normalized, double out_influence,
                                  double in_speed_normalized, double in_influence,
                                  double progress) noexcept {
    if (!finite(out_speed_normalized) || !finite(in_speed_normalized) || !finite(progress)) {
        return std::clamp(progress, 0.0, 1.0);
    }
    const double out_i = std::clamp(out_influence, 0.0, 1.0);
    const double in_i = std::clamp(in_influence, 0.0, 1.0);
    const double u = solveBezierTime(out_i, in_i, progress);
    const double value = cubic(0.0, out_speed_normalized*out_i,
                               1.0-in_speed_normalized*in_i, 1.0, u);
    return finite(value) ? value : std::clamp(progress, 0.0, 1.0);
}

[[nodiscard]] std::array<double, 3> toVec3(const AnimationValue& value) noexcept {
    return {value.components[0], value.components[1],
            value.kind == AnimationValueKind::Vector2 ? 0.0 : value.components[2]};
}

[[nodiscard]] std::array<double, 3> add(const std::array<double, 3>& a,
                                        const std::array<double, 3>& b) noexcept {
    return {a[0]+b[0], a[1]+b[1], a[2]+b[2]};
}

[[nodiscard]] std::array<double, 3> subtract(const std::array<double, 3>& a,
                                             const std::array<double, 3>& b) noexcept {
    return {a[0]-b[0], a[1]-b[1], a[2]-b[2]};
}

[[nodiscard]] std::array<double, 3> scale(const std::array<double, 3>& a, double s) noexcept {
    return {a[0]*s, a[1]*s, a[2]*s};
}

[[nodiscard]] double distance(const std::array<double, 3>& a,
                               const std::array<double, 3>& b) noexcept {
    return std::hypot(std::hypot(a[0]-b[0], a[1]-b[1]), a[2]-b[2]);
}

[[nodiscard]] bool finiteVec(const std::array<double, 3>& value) noexcept {
    return finite(value[0]) && finite(value[1]) && finite(value[2]);
}

struct SpatialCurve {
    static constexpr std::size_t kSamples = 96;
    std::array<std::array<double, 3>, 4> p{};
    std::array<double, kSamples+1> cumulative{};

    [[nodiscard]] static std::array<double, 3> point(
        const std::array<std::array<double, 3>, 4>& points, double u) noexcept {
        return {
            cubic(points[0][0], points[1][0], points[2][0], points[3][0], u),
            cubic(points[0][1], points[1][1], points[2][1], points[3][1], u),
            cubic(points[0][2], points[1][2], points[2][2], points[3][2], u)
        };
    }

    [[nodiscard]] static double tangentLength(
        const std::array<std::array<double, 3>, 4>& points, double u) noexcept {
        const std::array<double, 3> derivative{
            cubicDerivative(points[0][0], points[1][0], points[2][0], points[3][0], u),
            cubicDerivative(points[0][1], points[1][1], points[2][1], points[3][1], u),
            cubicDerivative(points[0][2], points[1][2], points[2][2], points[3][2], u)
        };
        return finiteVec(derivative) ? std::hypot(std::hypot(derivative[0], derivative[1]), derivative[2])
                                     : std::numeric_limits<double>::quiet_NaN();
    }

    [[nodiscard]] static double arc(
        const std::array<std::array<double, 3>, 4>& points, double a, double b) noexcept {
        static constexpr std::array<double, 5> nodes{
            0.0, -0.5384693101056831, 0.5384693101056831,
            -0.9061798459386640, 0.9061798459386640
        };
        static constexpr std::array<double, 5> weights{
            0.5688888888888889, 0.4786286704993665, 0.4786286704993665,
            0.2369268850561891, 0.2369268850561891
        };
        const double midpoint = (a+b)*0.5;
        const double half = (b-a)*0.5;
        double sum = 0.0;
        for (std::size_t i=0; i<nodes.size(); ++i) {
            const double tangent = tangentLength(points, midpoint+half*nodes[i]);
            if (!finite(tangent)) {
                return std::numeric_limits<double>::quiet_NaN();
            }
            sum += weights[i]*tangent;
        }
        return sum*half;
    }

    explicit SpatialCurve(std::array<std::array<double, 3>, 4> points) : p(points) {
        cumulative[0] = 0.0;
        double sum = 0.0;
        for (std::size_t i=1; i<=kSamples; ++i) {
            const double part = arc(p, static_cast<double>(i-1)/static_cast<double>(kSamples),
                                    static_cast<double>(i)/static_cast<double>(kSamples));
            if (!finite(part) || !finite(sum+part)) {
                cumulative.fill(std::numeric_limits<double>::quiet_NaN());
                return;
            }
            sum += part;
            cumulative[i] = sum;
        }
    }

    [[nodiscard]] double length() const noexcept {
        return cumulative.back();
    }

    [[nodiscard]] std::array<double, 3> atLength(double requested) const noexcept {
        const double total = length();
        if (!(total > 0.0) || !finite(total) || !finite(requested)) {
            return p[0];
        }
        const double target = std::clamp(requested, 0.0, total);
        const auto upper = std::lower_bound(cumulative.begin()+1, cumulative.end(), target);
        const std::size_t index = std::clamp<std::size_t>(
            static_cast<std::size_t>(std::distance(cumulative.begin(), upper)), 1, kSamples);
        const double a = cumulative[index-1];
        const double b = cumulative[index];
        const double u0 = static_cast<double>(index-1)/static_cast<double>(kSamples);
        const double u1 = static_cast<double>(index)/static_cast<double>(kSamples);
        double u = u0+(b>a ? (target-a)/(b-a) : 0.0)*(u1-u0);
        for (int iteration=0; iteration<4; ++iteration) {
            const double tangent = tangentLength(p, u);
            if (!finite(tangent) || tangent <= 1e-12) {
                break;
            }
            const double error = a+arc(p, u0, u)-target;
            if (!finite(error)) {
                return p[0];
            }
            u = std::clamp(u-error/tangent, u0, u1);
            if (std::abs(error) <= 1e-12*std::max(total, 1.0)) {
                break;
            }
        }
        const auto result = point(p, u);
        return finiteVec(result) ? result : p[0];
    }
};

[[nodiscard]] std::pair<std::array<double, 3>, std::array<double, 3>> spatialTangents(
    const std::vector<AnimationKeyframe>& keys, std::size_t index) noexcept {
    if (index >= keys.size() || keys.size() < 2) {
        return {};
    }
    const auto position = toVec3(keys[index].value);
    const auto previous = toVec3(keys[index == 0 ? 0 : index-1].value);
    const auto next = toVec3(keys[std::min(index+1, keys.size()-1)].value);
    if (!keys[index].spatial_auto) {
        return {keys[index].spatial_in, keys[index].spatial_out};
    }
    const auto outgoing = scale(subtract(next, previous), 1.0/6.0);
    const auto incoming = (index > 0 && distance(previous, position) == 0.0)
        ? std::array<double, 3>{} : scale(outgoing, -1.0);
    const auto safe_outgoing = (index+1 < keys.size() && distance(next, position) == 0.0)
        ? std::array<double, 3>{} : outgoing;
    return {incoming, safe_outgoing};
}

[[nodiscard]] bool onChord(const std::array<double, 3>& a,
                           const std::array<double, 3>& c,
                           const std::array<double, 3>& b) noexcept {
    const auto direction = subtract(b, a);
    const auto offset = subtract(c, a);
    const double length = std::hypot(std::hypot(direction[0], direction[1]), direction[2]);
    if (!finite(length) || length <= 1e-12) {
        return false;
    }
    const double denominator = length*length;
    if (!finite(denominator) || denominator <= 0.0) {
        return false;
    }
    const double t = (offset[0]*direction[0]+offset[1]*direction[1]+offset[2]*direction[2])/denominator;
    if (!finite(t) || t < 0.0 || t > 1.0) {
        return false;
    }
    const auto residual = subtract(offset, scale(direction, t));
    const double error = std::hypot(std::hypot(residual[0], residual[1]), residual[2]);
    return finite(error) && error*error <= denominator*1e-18;
}

[[nodiscard]] AnimationEase effectiveEase(const std::vector<AnimationKeyframe>& keys,
                                           std::size_t index, std::size_t dimension,
                                           bool spatial, bool outgoing) noexcept {
    if (index >= keys.size()) {
        return {};
    }
    const auto& key = keys[index];
    const auto& list = outgoing ? key.out_ease : key.in_ease;
    if (key.auto_bezier && index > 0 && index+1 < keys.size()) {
        const auto& previous = keys[index-1];
        const auto& next = keys[index+1];
        const long double tick_span = static_cast<long double>(next.time)-static_cast<long double>(previous.time);
        const double duration = static_cast<double>(tick_span/static_cast<long double>(kAnimationTicksPerSecond));
        if (!(duration > 1e-12) || !finite(duration)) {
            return {};
        }
        double slope = 0.0;
        if (spatial && (key.value.kind == AnimationValueKind::Vector2 ||
                        key.value.kind == AnimationValueKind::Vector3)) {
            slope = distance(toVec3(previous.value), toVec3(next.value))/duration;
        } else {
            const auto dims = std::min(previous.value.dimensions(), next.value.dimensions());
            if (dimension >= dims) {
                return {};
            }
            slope = (next.value.components[dimension]-previous.value.components[dimension])/duration;
        }
        return finite(slope) ? AnimationEase{slope, 1.0/6.0} : AnimationEase{};
    }
    if (dimension < list.size()) {
        return list[dimension];
    }
    return list.empty() ? AnimationEase{} : list.front();
}

[[nodiscard]] std::optional<double> evaluateSpatial(
    const std::vector<AnimationKeyframe>& keys, std::size_t index, double progress,
    double duration) noexcept {
    const auto& left = keys[index];
    const auto& right = keys[index+1];
    const auto p0 = toVec3(left.value);
    const auto p3 = toVec3(right.value);
    const auto [left_in, left_out] = spatialTangents(keys, index);
    const auto [right_in, right_out] = spatialTangents(keys, index+1);
    (void)left_in;
    (void)right_out;
    const auto p1 = add(p0, left_out);
    const auto p2 = add(p3, right_in);
    SpatialCurve curve({p0, p1, p2, p3});
    const double length = curve.length();
    if (!finite(length)) {
        return std::nullopt;
    }

    double fraction = progress;
    const bool linear_out = left.out_interpolation == AnimationInterpolation::Linear;
    const bool linear_in = right.in_interpolation != AnimationInterpolation::Bezier;
    if (!linear_out || !linear_in) {
        if (length > 1e-12 && duration > 1e-12) {
            const auto out_ease = linear_out
                ? AnimationEase{length/duration, 1.0/3.0}
                : effectiveEase(keys, index, 0, true, true);
            const auto in_ease = linear_in
                ? AnimationEase{length/duration, 1.0/3.0}
                : effectiveEase(keys, index+1, 0, true, false);
            fraction = easeProgress(out_ease.speed*duration/length, out_ease.influence,
                                    in_ease.speed*duration/length, in_ease.influence, progress);
        }
    }
    if (!finite(fraction)) {
        return std::nullopt;
    }

    std::array<double, 3> result{};
    if (length <= 1e-12 || (onChord(p0, p1, p3) && onChord(p0, p2, p3))) {
        result = {
            p0[0]+(p3[0]-p0[0])*fraction,
            p0[1]+(p3[1]-p0[1])*fraction,
            p0[2]+(p3[2]-p0[2])*fraction
        };
    } else {
        result = curve.atLength(fraction*length);
    }
    if (!finiteVec(result)) {
        return std::nullopt;
    }
    const auto& source = left.value;
    if (source.kind == AnimationValueKind::Vector2) {
        return result[0];
    }
    // A caller receives the first component from this helper only as a guard; the full
    // spatial result is reconstructed in evaluateSegment below.
    return result[0];
}

[[nodiscard]] AnimationValue evaluateSegment(const std::vector<AnimationKeyframe>& keys,
                                              std::size_t index, std::int64_t time,
                                              bool spatial) {
    const auto& left = keys[index];
    const auto& right = keys[index+1];
    if (left.out_interpolation == AnimationInterpolation::Hold || !left.value.interpolates() ||
        left.value.kind != right.value.kind) {
        return left.value;
    }

    const long double tick_span = static_cast<long double>(right.time)-static_cast<long double>(left.time);
    if (tick_span <= 0.0L) {
        return left.value;
    }
    const long double tick_offset = static_cast<long double>(time)-static_cast<long double>(left.time);
    const double progress = std::clamp(static_cast<double>(tick_offset/tick_span), 0.0, 1.0);
    const double duration = static_cast<double>(tick_span/static_cast<long double>(kAnimationTicksPerSecond));
    if (!finite(progress) || !(duration > 0.0) || !finite(duration)) {
        return left.value;
    }

    const bool is_spatial = spatial &&
        (left.value.kind == AnimationValueKind::Vector2 || left.value.kind == AnimationValueKind::Vector3);
    if (is_spatial) {
        const auto p0 = toVec3(left.value);
        const auto p3 = toVec3(right.value);
        const auto [left_in, left_out] = spatialTangents(keys, index);
        const auto [right_in, right_out] = spatialTangents(keys, index+1);
        (void)left_in;
        (void)right_out;
        const auto p1 = add(p0, left_out);
        const auto p2 = add(p3, right_in);
        SpatialCurve curve({p0, p1, p2, p3});
        const double length = curve.length();
        if (!finite(length)) {
            return left.value;
        }

        double fraction = progress;
        const bool linear_out = left.out_interpolation == AnimationInterpolation::Linear;
        const bool linear_in = right.in_interpolation != AnimationInterpolation::Bezier;
        if ((!linear_out || !linear_in) && length > 1e-12) {
            const auto out_ease = linear_out
                ? AnimationEase{length/duration, 1.0/3.0}
                : effectiveEase(keys, index, 0, true, true);
            const auto in_ease = linear_in
                ? AnimationEase{length/duration, 1.0/3.0}
                : effectiveEase(keys, index+1, 0, true, false);
            fraction = easeProgress(out_ease.speed*duration/length, out_ease.influence,
                                    in_ease.speed*duration/length, in_ease.influence, progress);
        }
        if (!finite(fraction)) {
            return left.value;
        }

        std::array<double, 3> position{};
        if (length <= 1e-12 || (onChord(p0, p1, p3) && onChord(p0, p2, p3))) {
            position = {
                p0[0]+(p3[0]-p0[0])*fraction,
                p0[1]+(p3[1]-p0[1])*fraction,
                p0[2]+(p3[2]-p0[2])*fraction
            };
        } else {
            position = curve.atLength(fraction*length);
        }
        if (!finiteVec(position)) {
            return left.value;
        }
        AnimationValue result = left.value;
        result.components[0] = position[0];
        result.components[1] = position[1];
        if (result.kind == AnimationValueKind::Vector3) {
            result.components[2] = position[2];
        }
        return result;
    }

    const bool linear_out = left.out_interpolation == AnimationInterpolation::Linear;
    const bool linear_in = right.in_interpolation != AnimationInterpolation::Bezier;
    AnimationValue result = left.value;
    if (linear_out && linear_in) {
        const auto dimensions = left.value.dimensions();
        for (std::size_t dimension=0; dimension<dimensions; ++dimension) {
            const double a = left.value.components[dimension];
            const double b = right.value.components[dimension];
            result.components[dimension] = a+(b-a)*progress;
        }
        return result;
    }

    const auto dimensions = left.value.dimensions();
    if (dimensions == 0 || dimensions != right.value.dimensions()) {
        return left.value;
    }
    for (std::size_t dimension=0; dimension<dimensions; ++dimension) {
        const double a = left.value.components[dimension];
        const double b = right.value.components[dimension];
        const double delta = b-a;
        const auto out_ease = linear_out
            ? AnimationEase{delta/duration, 1.0/3.0}
            : effectiveEase(keys, index, dimension, false, true);
        const auto in_ease = linear_in
            ? AnimationEase{delta/duration, 1.0/3.0}
            : effectiveEase(keys, index+1, dimension, false, false);
        const double out_influence = std::clamp(out_ease.influence, 0.0, 1.0);
        const double in_influence = std::clamp(in_ease.influence, 0.0, 1.0);
        const double u = solveBezierTime(out_influence, in_influence, progress);
        const double value = cubic(a,
            a+out_ease.speed*out_influence*duration,
            b-in_ease.speed*in_influence*duration,
            b, u);
        if (!finite(value)) {
            return left.value;
        }
        result.components[dimension] = value;
    }
    return result;
}

[[nodiscard]] std::int64_t reverseTick(std::int64_t first, std::int64_t last,
                                       std::int64_t time) noexcept {
    // All values are ordered in [first,last]. Unsigned subtraction represents their
    // exact non-negative distance even when the interval crosses zero.
    const std::uint64_t offset = static_cast<std::uint64_t>(time)-static_cast<std::uint64_t>(first);
    const std::uint64_t reversed = static_cast<std::uint64_t>(last)-offset;
    if (reversed <= static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max())) {
        return static_cast<std::int64_t>(reversed);
    }
    const std::uint64_t from_min = std::numeric_limits<std::uint64_t>::max()-reversed;
    return -1-static_cast<std::int64_t>(from_min);
}

} // namespace

std::size_t AnimationValue::dimensions() const noexcept {
    switch (kind) {
    case AnimationValueKind::Scalar:
    case AnimationValueKind::Boolean:
    case AnimationValueKind::Enumeration:
        return 1;
    case AnimationValueKind::Vector2:
        return 2;
    case AnimationValueKind::Vector3:
        return 3;
    case AnimationValueKind::Color:
        return 4;
    case AnimationValueKind::Opaque:
        return 0;
    }
    return 0;
}

bool AnimationValue::interpolates() const noexcept {
    return kind == AnimationValueKind::Scalar || kind == AnimationValueKind::Vector2 ||
        kind == AnimationValueKind::Vector3 || kind == AnimationValueKind::Color;
}

bool AnimationValue::finite() const noexcept {
    if (!interpolates()) {
        return true;
    }
    for (std::size_t i=0; i<dimensions(); ++i) {
        if (!std::isfinite(components[i])) {
            return false;
        }
    }
    return true;
}

AnimationValue AnimationValue::scalar(double value) noexcept {
    AnimationValue result;
    result.kind = AnimationValueKind::Scalar;
    result.components[0] = value;
    return result;
}

AnimationValue AnimationValue::vector2(double x, double y) noexcept {
    AnimationValue result;
    result.kind = AnimationValueKind::Vector2;
    result.components[0] = x;
    result.components[1] = y;
    return result;
}

AnimationValue AnimationValue::vector3(double x, double y, double z) noexcept {
    AnimationValue result;
    result.kind = AnimationValueKind::Vector3;
    result.components[0] = x;
    result.components[1] = y;
    result.components[2] = z;
    return result;
}

AnimationValue AnimationValue::color(double r, double g, double b, double a) noexcept {
    AnimationValue result;
    result.kind = AnimationValueKind::Color;
    result.components = {r, g, b, a};
    return result;
}

AnimationSnapshot AnimationModel::snapshot() const {
    std::lock_guard lock(mutex_);
    return {keys_, revision_, generation_};
}

std::size_t AnimationModel::size() const {
    std::lock_guard lock(mutex_);
    return keys_.size();
}

bool AnimationModel::validKey(const AnimationKeyframe& key) noexcept {
    if (!key.value.finite() || !finiteVec(key.spatial_in) || !finiteVec(key.spatial_out)) {
        return false;
    }
    const auto valid_eases = [](const std::vector<AnimationEase>& eases) {
        return std::all_of(eases.begin(), eases.end(), [](const AnimationEase& ease) {
            return finite(ease.speed) && finite(ease.influence);
        });
    };
    return valid_eases(key.in_ease) && valid_eases(key.out_ease);
}

bool AnimationModel::validKeys(const std::vector<AnimationKeyframe>& keys) noexcept {
    for (std::size_t index=0; index<keys.size(); ++index) {
        if (!validKey(keys[index])) {
            return false;
        }
        if (index > 0 && keys[index-1].time >= keys[index].time) {
            return false;
        }
        if (keys[index].value.kind != keys.front().value.kind) {
            return false;
        }
    }
    return true;
}

bool AnimationModel::upsert(AnimationKeyframe key) {
    if (!validKey(key)) {
        return false;
    }
    std::lock_guard lock(mutex_);
    const auto position = std::lower_bound(keys_.begin(), keys_.end(), key.time,
        [](const AnimationKeyframe& existing, std::int64_t time) { return existing.time < time; });
    if (position != keys_.end() && position->time == key.time) {
        const auto old = *position;
        key.in_interpolation = old.in_interpolation;
        key.out_interpolation = old.out_interpolation;
        key.in_ease = old.in_ease;
        key.out_ease = old.out_ease;
        key.continuous = old.continuous;
        key.auto_bezier = old.auto_bezier;
        key.spatial_in = old.spatial_in;
        key.spatial_out = old.spatial_out;
        key.spatial_auto = old.spatial_auto;
        key.spatial_continuous = old.spatial_continuous;
        key.roving = old.roving;
        key.label = old.label;
        key.muted = old.muted;
        *position = std::move(key);
        ++revision_;
        return true;
    }
    if (!keys_.empty() && key.value.kind != keys_.front().value.kind) {
        return false;
    }
    const auto inserted = keys_.insert(position, std::move(key));
    if (!validKeys(keys_)) {
        keys_.erase(inserted);
        return false;
    }
    ++revision_;
    return true;
}

bool AnimationModel::erase(std::int64_t time) {
    std::lock_guard lock(mutex_);
    const auto position = std::lower_bound(keys_.begin(), keys_.end(), time,
        [](const AnimationKeyframe& key, std::int64_t target) { return key.time < target; });
    if (position == keys_.end() || position->time != time) {
        return false;
    }
    keys_.erase(position);
    ++revision_;
    return true;
}

bool AnimationModel::move(std::int64_t from_time, std::int64_t to_time) {
    std::lock_guard lock(mutex_);
    if (from_time == to_time) {
        return true;
    }
    const auto source = std::lower_bound(keys_.begin(), keys_.end(), from_time,
        [](const AnimationKeyframe& key, std::int64_t target) { return key.time < target; });
    if (source == keys_.end() || source->time != from_time) {
        return false;
    }
    const auto collision = std::lower_bound(keys_.begin(), keys_.end(), to_time,
        [](const AnimationKeyframe& key, std::int64_t target) { return key.time < target; });
    if (collision != keys_.end() && collision->time == to_time) {
        return false;
    }
    auto moved = *source;
    keys_.erase(source);
    moved.time = to_time;
    const auto destination = std::lower_bound(keys_.begin(), keys_.end(), to_time,
        [](const AnimationKeyframe& key, std::int64_t target) { return key.time < target; });
    keys_.insert(destination, std::move(moved));
    ++revision_;
    return true;
}

bool AnimationModel::setMuted(std::int64_t time, bool muted) {
    std::lock_guard lock(mutex_);
    const auto position = std::lower_bound(keys_.begin(), keys_.end(), time,
        [](const AnimationKeyframe& key, std::int64_t target) { return key.time < target; });
    if (position == keys_.end() || position->time != time) {
        return false;
    }
    if (position->muted != muted) {
        position->muted = muted;
        ++revision_;
    }
    return true;
}

bool AnimationModel::setRoving(std::int64_t time, bool roving) {
    std::lock_guard lock(mutex_);
    const auto position = std::lower_bound(keys_.begin(), keys_.end(), time,
        [](const AnimationKeyframe& key, std::int64_t target) { return key.time < target; });
    if (position == keys_.end() || position->time != time) {
        return false;
    }
    if (position == keys_.begin() || std::next(position) == keys_.end()) {
        position->roving = false;
        return !roving;
    }
    if (position->roving != roving) {
        position->roving = roving;
        ++revision_;
    }
    return true;
}

std::optional<AnimationValue> AnimationModel::evaluateKeys(
    const std::vector<AnimationKeyframe>& keys, std::int64_t time, bool spatial) {
    std::vector<AnimationKeyframe> active;
    active.reserve(keys.size());
    for (const auto& key : keys) {
        if (!key.muted) {
            active.push_back(key);
        }
    }
    if (active.empty()) {
        return std::nullopt;
    }
    if (active.size() == 1 || time <= active.front().time) {
        return active.front().value;
    }
    if (time >= active.back().time) {
        return active.back().value;
    }
    const auto right = std::upper_bound(active.begin(), active.end(), time,
        [](std::int64_t target, const AnimationKeyframe& key) { return target < key.time; });
    if (right == active.begin() || right == active.end()) {
        return std::nullopt;
    }
    const auto index = static_cast<std::size_t>(std::distance(active.begin(), right)-1);
    return evaluateSegment(active, index, time, spatial);
}

std::optional<AnimationValue> AnimationModel::evaluate(std::int64_t time, bool spatial) const {
    std::lock_guard lock(mutex_);
    return evaluateKeys(keys_, time, spatial);
}

std::vector<double> AnimationModel::velocity(std::int64_t time, bool spatial) const {
    constexpr std::int64_t half_step = kAnimationTicksPerSecond/1000;
    const auto add_saturated = [](std::int64_t value, std::int64_t delta) {
        if (delta > 0 && value > std::numeric_limits<std::int64_t>::max()-delta) {
            return std::numeric_limits<std::int64_t>::max();
        }
        if (delta < 0 && value < std::numeric_limits<std::int64_t>::min()-delta) {
            return std::numeric_limits<std::int64_t>::min();
        }
        return value+delta;
    };
    std::lock_guard lock(mutex_);
    const auto before = evaluateKeys(keys_, add_saturated(time, -half_step), spatial);
    const auto after = evaluateKeys(keys_, add_saturated(time, half_step), spatial);
    if (!before || !after || before->dimensions() == 0 ||
        before->dimensions() != after->dimensions() || before->kind != after->kind) {
        return {};
    }
    const double duration = 2.0*static_cast<double>(half_step)/
        static_cast<double>(kAnimationTicksPerSecond);
    std::vector<double> result;
    result.reserve(before->dimensions());
    for (std::size_t i=0; i<before->dimensions(); ++i) {
        result.push_back((after->components[i]-before->components[i])/duration);
    }
    return result;
}

double AnimationModel::spatialSegmentLength(
    const std::vector<AnimationKeyframe>& keys, std::size_t index) noexcept {
    if (index+1 >= keys.size()) {
        return 0.0;
    }
    const auto p0 = toVec3(keys[index].value);
    const auto p3 = toVec3(keys[index+1].value);
    const auto [in0, out0] = spatialTangents(keys, index);
    const auto [in1, out1] = spatialTangents(keys, index+1);
    (void)in0;
    (void)out1;
    SpatialCurve curve({p0, add(p0, out0), add(p3, in1), p3});
    const double length = curve.length();
    return finite(length) ? length : 0.0;
}

bool AnimationModel::retimeRoving(bool spatial) {
    std::lock_guard lock(mutex_);
    const std::size_t count = keys_.size();
    if (count < 3) {
        bool changed = false;
        for (auto& key : keys_) {
            changed = changed || key.roving;
            key.roving = false;
        }
        if (changed) {
            ++revision_;
        }
        return changed;
    }
    bool changed = false;
    if (keys_.front().roving) {
        keys_.front().roving = false;
        changed = true;
    }
    if (keys_.back().roving) {
        keys_.back().roving = false;
        changed = true;
    }
    std::size_t start = 0;
    while (start+1 < count) {
        std::size_t end = start+1;
        while (end < count && keys_[end].roving) {
            ++end;
        }
        if (end >= count) {
            break;
        }
        if (end > start+1) {
            std::vector<long double> cumulative;
            cumulative.reserve(end-start+1);
            cumulative.push_back(0.0L);
            for (std::size_t i=start; i<end; ++i) {
                double segment = 0.0;
                if (spatial && (keys_[i].value.kind == AnimationValueKind::Vector2 ||
                                keys_[i].value.kind == AnimationValueKind::Vector3)) {
                    segment = spatialSegmentLength(keys_, i);
                } else {
                    const auto dimensions = std::min(keys_[i].value.dimensions(), keys_[i+1].value.dimensions());
                    double squared = 0.0;
                    for (std::size_t d=0; d<dimensions; ++d) {
                        const double delta = keys_[i+1].value.components[d]-keys_[i].value.components[d];
                        squared += delta*delta;
                    }
                    segment = std::sqrt(squared);
                }
                cumulative.push_back(cumulative.back()+static_cast<long double>(segment));
            }
            const long double total = cumulative.back();
            const long double time_start = static_cast<long double>(keys_[start].time);
            const long double time_end = static_cast<long double>(keys_[end].time);
            const long double time_span = time_end-time_start;

            for (std::size_t i=start+1; i<end; ++i) {
                const std::size_t local = i-start;
                const long double fraction = total > 1e-12L
                    ? cumulative[local]/total
                    : static_cast<long double>(local)/static_cast<long double>(end-start);
                long double candidate = time_start+time_span*fraction;
                const long double lower = static_cast<long double>(keys_[i-1].time)+1.0L;
                const long double upper = time_end-static_cast<long double>(end-i);
                if (lower <= upper) {
                    candidate = std::clamp(candidate, lower, upper);
                }
                candidate = std::clamp(candidate,
                    static_cast<long double>(std::numeric_limits<std::int64_t>::min()),
                    static_cast<long double>(std::numeric_limits<std::int64_t>::max()));
                const auto next_time = static_cast<std::int64_t>(std::llround(candidate));
                if (next_time != keys_[i].time) {
                    keys_[i].time = next_time;
                    changed = true;
                }
                if (keys_[i].in_interpolation != AnimationInterpolation::Linear ||
                    keys_[i].out_interpolation != AnimationInterpolation::Linear) {
                    keys_[i].in_interpolation = AnimationInterpolation::Linear;
                    keys_[i].out_interpolation = AnimationInterpolation::Linear;
                    changed = true;
                }
            }
        }
        start = end;
    }
    if (changed) {
        ++revision_;
    }
    return changed;
}

void AnimationModel::timeReverse() {
    std::lock_guard lock(mutex_);
    if (keys_.empty()) {
        return;
    }
    const auto first = keys_.front().time;
    const auto last = keys_.back().time;
    for (auto& key : keys_) {
        key.time = reverseTick(first, last, key.time);
        std::swap(key.in_interpolation, key.out_interpolation);
        std::swap(key.in_ease, key.out_ease);
        std::swap(key.spatial_in, key.spatial_out);
    }
    std::reverse(keys_.begin(), keys_.end());
    ++revision_;
}

void AnimationModel::clear() {
    std::lock_guard lock(mutex_);
    if (!keys_.empty()) {
        keys_.clear();
        ++revision_;
        ++generation_;
    }
}

} // namespace ae::core
