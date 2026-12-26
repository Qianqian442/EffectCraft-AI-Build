#include "ae/core/parameter_controller.hpp"

#include <cmath>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <string>
#include <utility>

using ae::core::AdjustmentEvent;
using ae::core::AdjustmentKind;
using ae::core::ParameterController;
using ae::core::ParameterSpec;
using ae::core::Status;

namespace {

int failures = 0;

void expect(bool condition, const char* message) {
    if (!condition) {
        ++failures;
        std::cerr << "FAIL: " << message << '\n';
    }
}

ParameterSpec spec(std::string id = "blur.radius") {
    return ParameterSpec{
        .stable_id = std::move(id),
        .minimum = 0.0,
        .maximum = 100.0,
        .initial = 10.0,
        .step = 0.0,
        .horizontal_units_per_pixel = 0.5,
        .wheel_units_per_tick = 0.25,
        .fallback_steps_per_range = 100.0
    };
}

void test_multiple_adjustment_modes_share_one_parameter() {
    ParameterController controller(spec());
    const auto token = controller.beginGesture();
    expect(static_cast<bool>(token), "gesture token should be valid");

    auto result = controller.adjust(token, {AdjustmentKind::HorizontalDrag, 4.0, 1.0, {}});
    expect(result.status == Status::Applied && result.value == 12.0, "first incremental drag should add 2");
    result = controller.adjust(token, {AdjustmentKind::HorizontalDrag, 4.0, 1.0, {}});
    expect(result.status == Status::Applied && result.value == 14.0, "second drag delta should add 2, not cumulative 4");

    result = controller.adjust(token, {AdjustmentKind::Slider, 0.75, 1.0, {}});
    expect(result.status == Status::Applied && result.value == 75.0, "slider should set an absolute value");
    result = controller.adjust(token, {AdjustmentKind::TextInput, 0.0, 1.0, "12,5"});
    expect(result.status == Status::Applied && result.value == 12.5, "text input should accept decimal comma");
    result = controller.adjust(token, {AdjustmentKind::Wheel, 2.0, 1.0, {}});
    expect(result.status == Status::Applied && result.value == 13.0, "wheel adjustment should be relative");
    result = controller.adjust(token, {AdjustmentKind::AbsoluteValue, 44.0, 1.0, {}});
    expect(result.status == Status::Applied && result.value == 44.0,
           "absolute numeric edits should share the same validated parameter model");

    const auto committed = controller.commitGesture(token);
    expect(committed.status == Status::Applied && committed.change.has_value(), "gesture should commit");
    expect(committed.change->before == 10.0 && committed.change->after == 44.0,
           "all input modes should produce one before/after undo unit");
}

void test_invalid_values_never_mutate_state() {
    ParameterController controller(spec());
    const auto token = controller.beginGesture();

    auto result = controller.adjust(token, {AdjustmentKind::HorizontalDrag,
        std::numeric_limits<double>::quiet_NaN(), 1.0, {}});
    expect(result.status == Status::InvalidValue && result.value == 10.0, "NaN drag must be rejected");

    result = controller.adjust(token, {AdjustmentKind::Wheel,
        std::numeric_limits<double>::infinity(), 1.0, {}});
    expect(result.status == Status::InvalidValue && result.value == 10.0, "infinite wheel delta must be rejected");

    result = controller.adjust(token, {AdjustmentKind::TextInput, 0.0, 1.0, "nan"});
    expect(result.status == Status::InvalidValue && result.value == 10.0, "NaN text must be rejected");

    result = controller.adjust(token, {AdjustmentKind::TextInput, 0.0, 1.0, "12.3,4"});
    expect(result.status == Status::InvalidValue && result.value == 10.0, "ambiguous decimal text must be rejected");

    result = controller.adjust(token, {AdjustmentKind::HorizontalDrag,
        std::numeric_limits<double>::max(), 4.0, {}});
    expect(result.status == Status::InvalidValue && result.value == 10.0, "overflowing drag must be rejected");
}

void test_invalid_ranges_do_not_reach_clamp() {
    auto bad = spec();
    bad.minimum = 10.0;
    bad.maximum = -10.0;
    ParameterController controller(std::move(bad));
    expect(!controller.valid(), "reversed range must invalidate the parameter");
    expect(!static_cast<bool>(controller.beginGesture()), "invalid parameter must not begin gesture");
    expect(controller.snapshot().value == 0.0, "invalid range must not call clamp with reversed endpoints");
}

void test_step_snap_and_range_clamp() {
    auto value_spec = spec("transform.opacity");
    value_spec.minimum = 0.0;
    value_spec.maximum = 1.0;
    value_spec.initial = 0.0;
    value_spec.step = 0.1;
    ParameterController controller(std::move(value_spec));
    const auto token = controller.beginGesture();

    auto result = controller.adjust(token, {AdjustmentKind::Slider, 0.56, 1.0, {}});
    expect(result.status == Status::Applied && std::abs(result.value - 0.6) < 1e-12,
           "slider values should snap to the declared step");
    result = controller.adjust(token, {AdjustmentKind::TextInput, 0.0, 1.0, "999"});
    expect(result.value == 1.0, "valid finite input should clamp to max");
}

void test_cancel_and_stale_gesture_protection() {
    ParameterController controller(spec("glow.intensity"));
    const auto first = controller.beginGesture();
    auto result = controller.adjust(first, {AdjustmentKind::HorizontalDrag, 10.0, 1.0, {}});
    expect(result.value == 15.0, "active gesture should preview its change");
    result = controller.cancelGesture(first);
    expect(result.status == Status::Applied && result.value == 10.0, "cancel should restore the starting value");

    const auto second = controller.beginGesture();
    (void)controller.adjust(second, {AdjustmentKind::Step, 1.0, 1.0, {}});
    controller.invalidateGestures();
    result = controller.adjust(second, {AdjustmentKind::Step, 1.0, 1.0, {}});
    expect(result.status == Status::StaleGesture && result.value == 10.0,
           "delayed events from a closed/replaced effect must be ignored");

    const auto third = controller.beginGesture();
    const auto external = controller.setExternalValue(42.0);
    expect(external.value == 42.0, "external engine updates should be accepted");
    result = controller.adjust(third, {AdjustmentKind::Step, 1.0, 1.0, {}});
    expect(result.status == Status::StaleGesture && result.value == 42.0,
           "external selection changes must invalidate old gestures");
}

void test_reset_and_empty_commit() {
    ParameterController controller(spec());
    const auto token = controller.beginGesture();
    auto result = controller.adjust(token, {AdjustmentKind::Slider, 0.9, 1.0, {}});
    expect(result.value == 90.0, "slider should move to a new value");
    result = controller.adjust(token, {AdjustmentKind::Reset, 0.0, 1.0, {}});
    expect(result.value == 10.0, "reset should restore the declared initial value");
    const auto committed = controller.commitGesture(token);
    expect(committed.status == Status::NoChange && !committed.change.has_value(),
           "a gesture returning to its origin should not create an empty undo item");
}

} // namespace

int main() {
    test_multiple_adjustment_modes_share_one_parameter();
    test_invalid_values_never_mutate_state();
    test_invalid_ranges_do_not_reach_clamp();
    test_step_snap_and_range_clamp();
    test_cancel_and_stale_gesture_protection();
    test_reset_and_empty_commit();

    if (failures != 0) {
        std::cerr << failures << " test(s) failed\n";
        return EXIT_FAILURE;
    }
    std::cout << "All native parameter-controller tests passed\n";
    return EXIT_SUCCESS;
}
