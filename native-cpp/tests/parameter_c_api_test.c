#include "ae/core/parameter_c_api.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>

static int failures = 0;

static void expect(int condition, const char* message) {
    if (!condition) {
        ++failures;
        fprintf(stderr, "FAIL: %s\n", message);
    }
}

int main(void) {
    AeParameterHandle* parameter = ae_parameter_create(
        "glow.radius", 0.0, 100.0, 10.0, 0.0, 0.5, 0.25, 100.0);
    expect(parameter != NULL, "C caller should create a native C++ parameter controller");
    if (parameter == NULL) {
        return EXIT_FAILURE;
    }

    AeGestureToken gesture = {0, 0};
    AeParameterStatus status = ae_parameter_begin_gesture(parameter, &gesture);
    expect(status == AE_PARAMETER_APPLIED && gesture.id != 0,
           "C ABI should return a versioned gesture token");

    status = ae_parameter_adjust(parameter, gesture, AE_PARAMETER_HORIZONTAL_DRAG, 4.0, 1.0, NULL);
    expect(status == AE_PARAMETER_APPLIED, "C ABI should forward incremental drag");
    status = ae_parameter_adjust(parameter, gesture, AE_PARAMETER_SLIDER, 0.75, 1.0, NULL);
    expect(status == AE_PARAMETER_APPLIED, "C ABI should forward absolute slider adjustment");
    status = ae_parameter_adjust(parameter, gesture, AE_PARAMETER_TEXT_INPUT, 0.0, 1.0, "12.5");
    expect(status == AE_PARAMETER_APPLIED, "C ABI should forward bounded text input");

    double before = 0.0;
    double after = 0.0;
    int has_change = 0;
    status = ae_parameter_commit_gesture(parameter, gesture, &before, &after, &has_change);
    expect(status == AE_PARAMETER_APPLIED && has_change == 1,
           "C ABI should commit one undoable before/after gesture");
    expect(fabs(before-10.0) < 1e-12 && fabs(after-12.5) < 1e-12,
           "C ABI should expose the grouped gesture values");

    status = ae_parameter_adjust(parameter, gesture, AE_PARAMETER_STEP, 1.0, 1.0, NULL);
    expect(status == AE_PARAMETER_INVALID_GESTURE,
           "committed token must not accept delayed adjustment calls");

    status = ae_parameter_begin_gesture(parameter, &gesture);
    expect(status == AE_PARAMETER_APPLIED, "C ABI should begin a second gesture");
    status = ae_parameter_adjust(parameter, gesture, AE_PARAMETER_STEP, 1.0, 1.0, NULL);
    expect(status == AE_PARAMETER_APPLIED, "C ABI should update second gesture");
    ae_parameter_invalidate_gestures(parameter);
    status = ae_parameter_adjust(parameter, gesture, AE_PARAMETER_STEP, 1.0, 1.0, NULL);
    expect(status == AE_PARAMETER_STALE_GESTURE,
           "C ABI should reject events after the effect or layer selection changes");

    double current = 0.0;
    uint64_t revision = 0;
    uint64_t generation = 0;
    status = ae_parameter_get_value(parameter, &current, &revision, &generation);
    expect(status == AE_PARAMETER_APPLIED && current == 12.5 && revision > 0 && generation > gesture.generation,
           "C ABI should expose current state after stale gesture cancellation");

    ae_parameter_destroy(parameter);
    expect(ae_parameter_begin_gesture(NULL, &gesture) == AE_PARAMETER_INVALID_ARGUMENT,
           "C ABI should safely reject null handles");

    if (failures != 0) {
        fprintf(stderr, "%d C ABI test(s) failed\n", failures);
        return EXIT_FAILURE;
    }
    puts("C ABI integration tests passed");
    return EXIT_SUCCESS;
}
