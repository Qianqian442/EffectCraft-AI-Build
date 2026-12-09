#include "ae/core/animation_c_api.h"
#include "ae/core/animation_model.hpp"

#include <algorithm>
#include <array>
#include <limits>
#include <new>
#include <optional>

struct AeAnimationHandle {
    ae::core::AnimationModel model;
};

namespace {

[[nodiscard]] AeAnimationValue toC(const ae::core::AnimationValue& value) noexcept {
    AeAnimationValue result{};
    result.kind = static_cast<AeAnimationValueKind>(value.kind);
    for (std::size_t i=0; i<value.components.size(); ++i) {
        result.components[i] = value.components[i];
    }
    return result;
}

[[nodiscard]] std::optional<ae::core::AnimationValue> fromC(
    const AeAnimationValue& value) noexcept {
    if (value.kind < AE_ANIMATION_SCALAR || value.kind > AE_ANIMATION_COLOR) {
        return std::nullopt;
    }
    ae::core::AnimationValue result;
    result.kind = static_cast<ae::core::AnimationValueKind>(value.kind);
    for (std::size_t i=0; i<result.components.size(); ++i) {
        result.components[i] = value.components[i];
    }
    if (!result.finite()) {
        return std::nullopt;
    }
    return result;
}

[[nodiscard]] bool validInterpolation(AeAnimationInterpolation value) noexcept {
    return value >= AE_ANIMATION_LINEAR && value <= AE_ANIMATION_HOLD;
}

[[nodiscard]] std::optional<ae::core::AnimationKeyframe> fromC(
    const AeAnimationKeyframe& key) {
    if (key.in_ease_count > 4 || key.out_ease_count > 4 ||
        !validInterpolation(key.in_interpolation) ||
        !validInterpolation(key.out_interpolation)) {
        return std::nullopt;
    }
    const auto value = fromC(key.value);
    if (!value.has_value()) {
        return std::nullopt;
    }

    ae::core::AnimationKeyframe result;
    result.time = key.time;
    result.value = *value;
    result.in_interpolation = static_cast<ae::core::AnimationInterpolation>(key.in_interpolation);
    result.out_interpolation = static_cast<ae::core::AnimationInterpolation>(key.out_interpolation);
    result.continuous = key.continuous != 0;
    result.auto_bezier = key.auto_bezier != 0;
    result.spatial_auto = key.spatial_auto != 0;
    result.spatial_continuous = key.spatial_continuous != 0;
    result.roving = key.roving != 0;
    result.label = key.label;
    result.muted = key.muted != 0;
    for (std::size_t i=0; i<3; ++i) {
        result.spatial_in[i] = key.spatial_in[i];
        result.spatial_out[i] = key.spatial_out[i];
    }
    result.in_ease.reserve(key.in_ease_count);
    result.out_ease.reserve(key.out_ease_count);
    for (std::size_t i=0; i<key.in_ease_count; ++i) {
        result.in_ease.push_back({key.in_ease[i].speed, key.in_ease[i].influence});
    }
    for (std::size_t i=0; i<key.out_ease_count; ++i) {
        result.out_ease.push_back({key.out_ease[i].speed, key.out_ease[i].influence});
    }
    return result;
}

[[nodiscard]] AeAnimationKeyframe toC(const ae::core::AnimationKeyframe& key) noexcept {
    AeAnimationKeyframe result{};
    result.time = key.time;
    result.value = toC(key.value);
    result.in_interpolation = static_cast<AeAnimationInterpolation>(key.in_interpolation);
    result.out_interpolation = static_cast<AeAnimationInterpolation>(key.out_interpolation);
    result.in_ease_count = static_cast<std::uint8_t>(std::min<std::size_t>(key.in_ease.size(), 4));
    result.out_ease_count = static_cast<std::uint8_t>(std::min<std::size_t>(key.out_ease.size(), 4));
    for (std::size_t i=0; i<result.in_ease_count; ++i) {
        result.in_ease[i] = {key.in_ease[i].speed, key.in_ease[i].influence};
    }
    for (std::size_t i=0; i<result.out_ease_count; ++i) {
        result.out_ease[i] = {key.out_ease[i].speed, key.out_ease[i].influence};
    }
    result.continuous = static_cast<std::uint8_t>(key.continuous);
    result.auto_bezier = static_cast<std::uint8_t>(key.auto_bezier);
    result.spatial_auto = static_cast<std::uint8_t>(key.spatial_auto);
    result.spatial_continuous = static_cast<std::uint8_t>(key.spatial_continuous);
    result.roving = static_cast<std::uint8_t>(key.roving);
    result.label = key.label;
    result.muted = static_cast<std::uint8_t>(key.muted);
    for (std::size_t i=0; i<3; ++i) {
        result.spatial_in[i] = key.spatial_in[i];
        result.spatial_out[i] = key.spatial_out[i];
    }
    return result;
}

} // namespace

extern "C" {

AeAnimationHandle* ae_animation_create(void) noexcept {
    try {
        return new (std::nothrow) AeAnimationHandle{};
    } catch (...) {
        return nullptr;
    }
}

void ae_animation_destroy(AeAnimationHandle* handle) noexcept {
    delete handle;
}

AeAnimationStatus ae_animation_upsert(
    AeAnimationHandle* handle, const AeAnimationKeyframe* key) noexcept {
    if (handle == nullptr || key == nullptr) {
        return AE_ANIMATION_INVALID_ARGUMENT;
    }
    try {
        const auto converted = fromC(*key);
        if (!converted.has_value()) {
            return AE_ANIMATION_INVALID_VALUE;
        }
        return handle->model.upsert(*converted)
            ? AE_ANIMATION_APPLIED : AE_ANIMATION_INVALID_VALUE;
    } catch (...) {
        return AE_ANIMATION_INTERNAL_ERROR;
    }
}

AeAnimationStatus ae_animation_erase(AeAnimationHandle* handle, std::int64_t time) noexcept {
    if (handle == nullptr) {
        return AE_ANIMATION_INVALID_ARGUMENT;
    }
    try {
        return handle->model.erase(time) ? AE_ANIMATION_APPLIED : AE_ANIMATION_NOT_FOUND;
    } catch (...) {
        return AE_ANIMATION_INTERNAL_ERROR;
    }
}

AeAnimationStatus ae_animation_move(
    AeAnimationHandle* handle, std::int64_t from_time, std::int64_t to_time) noexcept {
    if (handle == nullptr) {
        return AE_ANIMATION_INVALID_ARGUMENT;
    }
    try {
        return handle->model.move(from_time, to_time)
            ? AE_ANIMATION_APPLIED : AE_ANIMATION_NOT_FOUND;
    } catch (...) {
        return AE_ANIMATION_INTERNAL_ERROR;
    }
}

AeAnimationStatus ae_animation_set_muted(
    AeAnimationHandle* handle, std::int64_t time, std::uint8_t muted) noexcept {
    if (handle == nullptr) {
        return AE_ANIMATION_INVALID_ARGUMENT;
    }
    try {
        return handle->model.setMuted(time, muted != 0)
            ? AE_ANIMATION_APPLIED : AE_ANIMATION_NOT_FOUND;
    } catch (...) {
        return AE_ANIMATION_INTERNAL_ERROR;
    }
}

AeAnimationStatus ae_animation_set_roving(
    AeAnimationHandle* handle, std::int64_t time, std::uint8_t roving) noexcept {
    if (handle == nullptr) {
        return AE_ANIMATION_INVALID_ARGUMENT;
    }
    try {
        return handle->model.setRoving(time, roving != 0)
            ? AE_ANIMATION_APPLIED : AE_ANIMATION_INVALID_VALUE;
    } catch (...) {
        return AE_ANIMATION_INTERNAL_ERROR;
    }
}

AeAnimationStatus ae_animation_retime_roving(
    AeAnimationHandle* handle, std::uint8_t spatial) noexcept {
    if (handle == nullptr) {
        return AE_ANIMATION_INVALID_ARGUMENT;
    }
    try {
        return handle->model.retimeRoving(spatial != 0)
            ? AE_ANIMATION_APPLIED : AE_ANIMATION_NO_CHANGE;
    } catch (...) {
        return AE_ANIMATION_INTERNAL_ERROR;
    }
}

AeAnimationStatus ae_animation_time_reverse(AeAnimationHandle* handle) noexcept {
    if (handle == nullptr) {
        return AE_ANIMATION_INVALID_ARGUMENT;
    }
    try {
        handle->model.timeReverse();
        return AE_ANIMATION_APPLIED;
    } catch (...) {
        return AE_ANIMATION_INTERNAL_ERROR;
    }
}

AeAnimationStatus ae_animation_evaluate(
    AeAnimationHandle* handle, std::int64_t time, std::uint8_t spatial,
    AeAnimationValue* out_value) noexcept {
    if (handle == nullptr || out_value == nullptr) {
        return AE_ANIMATION_INVALID_ARGUMENT;
    }
    try {
        const auto value = handle->model.evaluate(time, spatial != 0);
        if (!value.has_value()) {
            return AE_ANIMATION_NOT_FOUND;
        }
        *out_value = toC(*value);
        return AE_ANIMATION_APPLIED;
    } catch (...) {
        return AE_ANIMATION_INTERNAL_ERROR;
    }
}

AeAnimationStatus ae_animation_velocity(
    AeAnimationHandle* handle, std::int64_t time, std::uint8_t spatial,
    double out_components[4], std::uint8_t* out_dimensions) noexcept {
    if (handle == nullptr || out_components == nullptr || out_dimensions == nullptr) {
        return AE_ANIMATION_INVALID_ARGUMENT;
    }
    try {
        const auto velocity = handle->model.velocity(time, spatial != 0);
        if (velocity.empty() || velocity.size() > 4) {
            return AE_ANIMATION_NOT_FOUND;
        }
        std::fill(out_components, out_components+4, 0.0);
        for (std::size_t i=0; i<velocity.size(); ++i) {
            out_components[i] = velocity[i];
        }
        *out_dimensions = static_cast<std::uint8_t>(velocity.size());
        return AE_ANIMATION_APPLIED;
    } catch (...) {
        return AE_ANIMATION_INTERNAL_ERROR;
    }
}

AeAnimationStatus ae_animation_metrics(
    AeAnimationHandle* handle, AeAnimationMetrics* out_metrics) noexcept {
    if (handle == nullptr || out_metrics == nullptr) {
        return AE_ANIMATION_INVALID_ARGUMENT;
    }
    try {
        const auto snapshot = handle->model.snapshot();
        out_metrics->key_count = static_cast<std::uint64_t>(snapshot.keys.size());
        out_metrics->revision = snapshot.revision;
        out_metrics->generation = snapshot.generation;
        return AE_ANIMATION_APPLIED;
    } catch (...) {
        return AE_ANIMATION_INTERNAL_ERROR;
    }
}

AeAnimationStatus ae_animation_get_key(
    AeAnimationHandle* handle, std::uint64_t index,
    AeAnimationKeyframe* out_key) noexcept {
    if (handle == nullptr || out_key == nullptr ||
        index > static_cast<std::uint64_t>(std::numeric_limits<std::size_t>::max())) {
        return AE_ANIMATION_INVALID_ARGUMENT;
    }
    try {
        const auto snapshot = handle->model.snapshot();
        if (index >= snapshot.keys.size()) {
            return AE_ANIMATION_NOT_FOUND;
        }
        *out_key = toC(snapshot.keys[static_cast<std::size_t>(index)]);
        return AE_ANIMATION_APPLIED;
    } catch (...) {
        return AE_ANIMATION_INTERNAL_ERROR;
    }
}

} // extern "C"
