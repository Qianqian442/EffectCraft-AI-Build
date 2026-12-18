#pragma once

#include <stdint.h>

#ifdef __cplusplus
#define AE_ANIMATION_NOEXCEPT noexcept
extern "C" {
#else
#define AE_ANIMATION_NOEXCEPT
#endif

typedef struct AeAnimationHandle AeAnimationHandle;

typedef enum AeAnimationValueKind {
    AE_ANIMATION_SCALAR = 0,
    AE_ANIMATION_BOOLEAN = 1,
    AE_ANIMATION_ENUMERATION = 2,
    AE_ANIMATION_VECTOR2 = 3,
    AE_ANIMATION_VECTOR3 = 4,
    AE_ANIMATION_COLOR = 5
} AeAnimationValueKind;

typedef enum AeAnimationInterpolation {
    AE_ANIMATION_LINEAR = 0,
    AE_ANIMATION_BEZIER = 1,
    AE_ANIMATION_HOLD = 2
} AeAnimationInterpolation;

typedef enum AeAnimationStatus {
    AE_ANIMATION_APPLIED = 0,
    AE_ANIMATION_NO_CHANGE = 1,
    AE_ANIMATION_NOT_FOUND = 2,
    AE_ANIMATION_INVALID_VALUE = 3,
    AE_ANIMATION_INVALID_ARGUMENT = 4,
    AE_ANIMATION_INTERNAL_ERROR = 5
} AeAnimationStatus;

typedef struct AeAnimationValue {
    AeAnimationValueKind kind;
    double components[4];
} AeAnimationValue;

typedef struct AeAnimationEase {
    double speed;
    double influence;
} AeAnimationEase;

typedef struct AeAnimationKeyframe {
    int64_t time;
    AeAnimationValue value;
    AeAnimationInterpolation in_interpolation;
    AeAnimationInterpolation out_interpolation;
    AeAnimationEase in_ease[4];
    AeAnimationEase out_ease[4];
    uint8_t in_ease_count;
    uint8_t out_ease_count;
    uint8_t continuous;
    uint8_t auto_bezier;
    double spatial_in[3];
    double spatial_out[3];
    uint8_t spatial_auto;
    uint8_t spatial_continuous;
    uint8_t roving;
    uint8_t label;
    uint8_t muted;
} AeAnimationKeyframe;

typedef struct AeAnimationMetrics {
    uint64_t key_count;
    uint64_t revision;
    uint64_t generation;
} AeAnimationMetrics;

AeAnimationHandle* ae_animation_create(void) AE_ANIMATION_NOEXCEPT;
void ae_animation_destroy(AeAnimationHandle* handle) AE_ANIMATION_NOEXCEPT;

AeAnimationStatus ae_animation_upsert(
    AeAnimationHandle* handle, const AeAnimationKeyframe* key) AE_ANIMATION_NOEXCEPT;
AeAnimationStatus ae_animation_erase(
    AeAnimationHandle* handle, int64_t time) AE_ANIMATION_NOEXCEPT;
AeAnimationStatus ae_animation_move(
    AeAnimationHandle* handle, int64_t from_time, int64_t to_time) AE_ANIMATION_NOEXCEPT;
AeAnimationStatus ae_animation_set_muted(
    AeAnimationHandle* handle, int64_t time, uint8_t muted) AE_ANIMATION_NOEXCEPT;
AeAnimationStatus ae_animation_set_roving(
    AeAnimationHandle* handle, int64_t time, uint8_t roving) AE_ANIMATION_NOEXCEPT;
AeAnimationStatus ae_animation_retime_roving(
    AeAnimationHandle* handle, uint8_t spatial) AE_ANIMATION_NOEXCEPT;
AeAnimationStatus ae_animation_time_reverse(
    AeAnimationHandle* handle) AE_ANIMATION_NOEXCEPT;

AeAnimationStatus ae_animation_evaluate(
    AeAnimationHandle* handle, int64_t time, uint8_t spatial,
    AeAnimationValue* out_value) AE_ANIMATION_NOEXCEPT;
AeAnimationStatus ae_animation_velocity(
    AeAnimationHandle* handle, int64_t time, uint8_t spatial,
    double out_components[4], uint8_t* out_dimensions) AE_ANIMATION_NOEXCEPT;
AeAnimationStatus ae_animation_metrics(
    AeAnimationHandle* handle, AeAnimationMetrics* out_metrics) AE_ANIMATION_NOEXCEPT;
AeAnimationStatus ae_animation_get_key(
    AeAnimationHandle* handle, uint64_t index,
    AeAnimationKeyframe* out_key) AE_ANIMATION_NOEXCEPT;

#ifdef __cplusplus
}
#endif

#undef AE_ANIMATION_NOEXCEPT
