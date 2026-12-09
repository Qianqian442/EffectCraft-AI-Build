#include "../parameter/parameter_controller.hpp"

#include <cassert>
#include <cmath>
#include <limits>

using ae::mobile::AdjustMode;
using ae::mobile::ParameterController;
using ae::mobile::ParameterSpec;

int main() {
    ParameterController p({0.0, 100.0, 1.0, 50.0, false}, 50.0);

    // AM-style horizontal drag and a single undoable commit.
    auto drag = p.begin(AdjustMode::HorizontalDrag);
    assert(drag);
    assert(p.updateHorizontal(*drag, 120.0, 4.0));
    assert(std::abs(p.snapshot().value - 80.0) < 1e-9);
    assert(p.commit(*drag));
    assert(p.snapshot().revision == 1);

    // Stale touch events cannot mutate a later gesture.
    assert(!p.update(*drag, 10.0));
    auto slider = p.begin(AdjustMode::Slider);
    assert(slider);
    assert(p.update(*slider, std::numeric_limits<double>::quiet_NaN()));
    assert(std::isfinite(p.snapshot().value));
    assert(p.cancel(*slider));
    assert(std::abs(p.snapshot().value - 80.0) < 1e-9);

    // Reset and step are alternate controls over the same parameter model.
    auto reset = p.begin(AdjustMode::Reset);
    assert(reset);
    assert(std::abs(p.snapshot().value - 50.0) < 1e-9);
    assert(p.commit(*reset));
    auto step = p.begin(AdjustMode::Step);
    assert(step);
    assert(p.updateStep(*step, +1));
    assert(p.commit(*step));
    assert(std::abs(p.snapshot().value - 51.0) < 1e-9);
    return 0;
}
