#include "ae/core/parameter_c_api.h"
#include "ae/core/parameter_controller.hpp"

#include <algorithm>
#include <cstddef>
#include <new>
#include <string>
#include <utility>

struct AeParameterHandle {
    explicit AeParameterHandle(ae::core::ParameterSpec spec)
        : controller(std::move(spec)) {}
    ae::core::ParameterController controller;
};

namespace {

[[nodiscard]] ae::core::GestureToken toCpp(AeGestureToken token) noexcept {
    return {token.id, token.generation};
}

[[nodiscard]] AeParameterStatus fromCpp(ae::core::Status status) noexcept {
    return static_cast<AeParameterStatus>(status);
}

[[nodiscard]] bool copyBoundedText(const char* source, std::string& destination) {
    if (source == nullptr) {
        return false;
    }
    constexpr std::size_t maximum = 127;
    std::size_t length = 0;
    while (length <= maximum && source[length] != '\0') {
        ++length;
    }
    if (length == 0 || length > maximum) {
        return false;
    }
    destination.assign(source, length);
    return true;
}

} // namespace

extern "C" {

AeParameterHandle* ae_parameter_create(
    const char* stable_id,
    double minimum,
    double maximum,
    double initial,
    double step,
    double horizontal_units_per_pixel,
    double wheel_units_per_tick,
    double fallback_steps_per_range) noexcept {
    try {
        std::string id;
        if (!copyBoundedText(stable_id, id)) {
            return nullptr;
        }
        ae::core::ParameterSpec spec{
            .stable_id = std::move(id),
            .minimum = minimum,
            .maximum = maximum,
            .initial = initial,
            .step = step,
            .horizontal_units_per_pixel = horizontal_units_per_pixel,
            .wheel_units_per_tick = wheel_units_per_tick,
            .fallback_steps_per_range = fallback_steps_per_range
        };
        auto* handle = new (std::nothrow) AeParameterHandle(std::move(spec));
        if (handle == nullptr) {
            return nullptr;
        }
        if (!handle->controller.valid()) {
            delete handle;
            return nullptr;
        }
        return handle;
    } catch (...) {
        return nullptr;
    }
}

void ae_parameter_destroy(AeParameterHandle* handle) noexcept {
    delete handle;
}

AeParameterStatus ae_parameter_begin_gesture(
    AeParameterHandle* handle, AeGestureToken* out_token) noexcept {
    if (handle == nullptr || out_token == nullptr) {
        return AE_PARAMETER_INVALID_ARGUMENT;
    }
    try {
        const auto token = handle->controller.beginGesture();
        if (!token) {
            return AE_PARAMETER_INVALID_SPECIFICATION;
        }
        *out_token = {token.id, token.generation};
        return AE_PARAMETER_APPLIED;
    } catch (...) {
        return AE_PARAMETER_INTERNAL_ERROR;
    }
}

AeParameterStatus ae_parameter_adjust(
    AeParameterHandle* handle,
    AeGestureToken token,
    AeParameterAdjustmentKind kind,
    double value,
    double multiplier,
    const char* text) noexcept {
    if (handle == nullptr || kind < AE_PARAMETER_HORIZONTAL_DRAG || kind > AE_PARAMETER_ABSOLUTE_VALUE) {
        return AE_PARAMETER_INVALID_ARGUMENT;
    }
    try {
        std::string text_value;
        if (kind == AE_PARAMETER_TEXT_INPUT && !copyBoundedText(text, text_value)) {
            return AE_PARAMETER_INVALID_VALUE;
        }
        ae::core::AdjustmentEvent event{
            .kind = static_cast<ae::core::AdjustmentKind>(kind),
            .value = value,
            .multiplier = multiplier,
            .text = std::move(text_value)
        };
        const auto result = handle->controller.adjust(toCpp(token), event);
        return fromCpp(result.status);
    } catch (...) {
        return AE_PARAMETER_INTERNAL_ERROR;
    }
}

AeParameterStatus ae_parameter_commit_gesture(
    AeParameterHandle* handle,
    AeGestureToken token,
    double* out_before,
    double* out_after,
    int* out_has_change) noexcept {
    if (handle == nullptr || out_before == nullptr || out_after == nullptr || out_has_change == nullptr) {
        return AE_PARAMETER_INVALID_ARGUMENT;
    }
    try {
        const auto result = handle->controller.commitGesture(toCpp(token));
        if (!result.change.has_value()) {
            const auto snapshot = handle->controller.snapshot();
            *out_before = snapshot.value;
            *out_after = snapshot.value;
            *out_has_change = 0;
        } else {
            *out_before = result.change->before;
            *out_after = result.change->after;
            *out_has_change = 1;
        }
        return fromCpp(result.status);
    } catch (...) {
        return AE_PARAMETER_INTERNAL_ERROR;
    }
}

AeParameterStatus ae_parameter_cancel_gesture(
    AeParameterHandle* handle, AeGestureToken token) noexcept {
    if (handle == nullptr) {
        return AE_PARAMETER_INVALID_ARGUMENT;
    }
    try {
        return fromCpp(handle->controller.cancelGesture(toCpp(token)).status);
    } catch (...) {
        return AE_PARAMETER_INTERNAL_ERROR;
    }
}

void ae_parameter_invalidate_gestures(AeParameterHandle* handle) noexcept {
    if (handle == nullptr) {
        return;
    }
    try {
        handle->controller.invalidateGestures();
    } catch (...) {
        // ParameterController's invalidation is noexcept in practice; no C++ exception may
        // ever cross this C ABI boundary into Rust/JNI.
    }
}

AeParameterStatus ae_parameter_set_external_value(
    AeParameterHandle* handle, double value) noexcept {
    if (handle == nullptr) {
        return AE_PARAMETER_INVALID_ARGUMENT;
    }
    try {
        return fromCpp(handle->controller.setExternalValue(value).status);
    } catch (...) {
        return AE_PARAMETER_INTERNAL_ERROR;
    }
}

AeParameterStatus ae_parameter_get_value(
    AeParameterHandle* handle,
    double* out_value,
    uint64_t* out_revision,
    uint64_t* out_generation) noexcept {
    if (handle == nullptr || out_value == nullptr || out_revision == nullptr || out_generation == nullptr) {
        return AE_PARAMETER_INVALID_ARGUMENT;
    }
    try {
        const auto snapshot = handle->controller.numericSnapshot();
        *out_value = snapshot.value;
        *out_revision = snapshot.revision;
        *out_generation = snapshot.generation;
        return AE_PARAMETER_APPLIED;
    } catch (...) {
        return AE_PARAMETER_INTERNAL_ERROR;
    }
}

} // extern "C"
