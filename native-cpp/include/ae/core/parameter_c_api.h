#pragma once

#include <stdint.h>

#ifdef __cplusplus
#define AE_C_NOEXCEPT noexcept
extern "C" {
#else
#define AE_C_NOEXCEPT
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
    AE_PARAMETER_RESET = 5,
    AE_PARAMETER_ABSOLUTE_VALUE = 6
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

AeParameterHandle* ae_parameter_create(
    const char* stable_id,
    double minimum,
    double maximum,
    double initial,
    double step,
    double horizontal_units_per_pixel,
    double wheel_units_per_tick,
    double fallback_steps_per_range) AE_C_NOEXCEPT;

void ae_parameter_destroy(AeParameterHandle* handle) AE_C_NOEXCEPT;

AeParameterStatus ae_parameter_begin_gesture(
    AeParameterHandle* handle, AeGestureToken* out_token) AE_C_NOEXCEPT;

AeParameterStatus ae_parameter_adjust(
    AeParameterHandle* handle,
    AeGestureToken token,
    AeParameterAdjustmentKind kind,
    double value,
    double multiplier,
    const char* text) AE_C_NOEXCEPT;

AeParameterStatus ae_parameter_commit_gesture(
    AeParameterHandle* handle,
    AeGestureToken token,
    double* out_before,
    double* out_after,
    int* out_has_change) AE_C_NOEXCEPT;

AeParameterStatus ae_parameter_cancel_gesture(
    AeParameterHandle* handle, AeGestureToken token) AE_C_NOEXCEPT;

void ae_parameter_invalidate_gestures(AeParameterHandle* handle) AE_C_NOEXCEPT;

// Synchronizes undo/redo, preset loading or an external project change when no active
// gesture owns the value. This increments the generation and invalidates delayed events.
AeParameterStatus ae_parameter_set_external_value(
    AeParameterHandle* handle, double value) AE_C_NOEXCEPT;

AeParameterStatus ae_parameter_get_value(
    AeParameterHandle* handle,
    double* out_value,
    uint64_t* out_revision,
    uint64_t* out_generation) AE_C_NOEXCEPT;

#ifdef __cplusplus
}
#endif

#undef AE_C_NOEXCEPT
