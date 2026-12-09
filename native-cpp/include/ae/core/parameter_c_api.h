#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct AeParameterHandle AeParameterHandle;

typedef struct AeGestureToken {
    uint64_t id;
    uint64_t generation;
} AeGestureToken;

typedef enum AeParameterAdjustmentKind {
    AE_PARAMETER_HORIZONTAL_DRAG = 0,
    AE_PARAMETER_SLIDER = 1,
    AE_PARAMETER_TEXT_INPUT = 2,
    AE_PARAMETER_WHEEL = 3,
    AE_PARAMETER_STEP = 4,
    AE_PARAMETER_RESET = 5
} AeParameterAdjustmentKind;

typedef enum AeParameterStatus {
    AE_PARAMETER_APPLIED = 0,
    AE_PARAMETER_NO_CHANGE = 1,
    AE_PARAMETER_INVALID_SPECIFICATION = 2,
    AE_PARAMETER_INVALID_VALUE = 3,
    AE_PARAMETER_INVALID_GESTURE = 4,
    AE_PARAMETER_STALE_GESTURE = 5,
    AE_PARAMETER_INVALID_ARGUMENT = 6,
    AE_PARAMETER_INTERNAL_ERROR = 7
} AeParameterStatus;

// Creates an independent parameter model. The UTF-8 stable ID must remain meaningful for
// the lifetime of the controller; ownership of the copied ID is internal.
AeParameterHandle* ae_parameter_create(
    const char* stable_id,
    double minimum,
    double maximum,
    double initial,
    double step,
    double horizontal_units_per_pixel,
    double wheel_units_per_tick,
    double fallback_steps_per_range) noexcept;

void ae_parameter_destroy(AeParameterHandle* handle) noexcept;

AeParameterStatus ae_parameter_begin_gesture(
    AeParameterHandle* handle, AeGestureToken* out_token) noexcept;

// For AE_PARAMETER_HORIZONTAL_DRAG, value is the incremental pointer delta for this update,
// never cumulative displacement from the start of the pointer gesture. Text input accepts a
// bounded UTF-8 numeric string; pass nullptr for all non-text adjustment kinds.
AeParameterStatus ae_parameter_adjust(
    AeParameterHandle* handle,
    AeGestureToken token,
    AeParameterAdjustmentKind kind,
    double value,
    double multiplier,
    const char* text) noexcept;

AeParameterStatus ae_parameter_commit_gesture(
    AeParameterHandle* handle,
    AeGestureToken token,
    double* out_before,
    double* out_after,
    int* out_has_change) noexcept;

AeParameterStatus ae_parameter_cancel_gesture(
    AeParameterHandle* handle, AeGestureToken token) noexcept;

void ae_parameter_invalidate_gestures(AeParameterHandle* handle) noexcept;

AeParameterStatus ae_parameter_get_value(
    AeParameterHandle* handle,
    double* out_value,
    uint64_t* out_revision,
    uint64_t* out_generation) noexcept;

#ifdef __cplusplus
}
#endif
