#include "ae/core/animation_model.hpp"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <vector>

using ae::core::AnimationEase;
using ae::core::AnimationInterpolation;
using ae::core::AnimationKeyframe;
using ae::core::AnimationModel;
using ae::core::AnimationValue;

namespace {

constexpr std::int64_t kSecond = ae::core::kAnimationTicksPerSecond;
int failures = 0;

[[nodiscard]] std::int64_t tick(double seconds) {
    return static_cast<std::int64_t>(std::llround(seconds*static_cast<double>(kSecond)));
}

void expect(bool condition, const char* message) {
    if (!condition) {
        ++failures;
        std::cerr << "FAIL: " << message << '\n';
    }
}

[[nodiscard]] AnimationKeyframe scalarKey(double seconds, double value) {
    AnimationKeyframe key;
    key.time = tick(seconds);
    key.value = AnimationValue::scalar(value);
    return key;
}

void test_temporal_bezier_matches_ae_golden_samples() {
    struct Case {
        double from;
        double to;
        double out_speed;
        double out_influence;
        double in_speed;
        double in_influence;
        std::array<std::pair<double,double>,4> samples;
    };
    const std::array<Case,3> cases{{
        {0.0,100.0,0.0,0.8,0.0,0.8,
            {{{0.1,0.59243939036327},{0.25,4.76438030608764},
              {0.4,18.4284394271562},{0.75,95.2356196939123}}}},
        {0.0,100.0,20.0,0.8,80.0,0.6,
            {{{0.1,2.25754942621577},{0.25,6.99841889412931},
              {0.4,14.9334636959052},{0.75,73.8196785378389}}}},
        {100.0,0.0,-20.0,0.6,-80.0,0.8,
            {{{0.1,97.6395466334594},{0.25,91.597048571292},
              {0.4,74.5367957474338},{0.75,22.3789127753126}}}}
    }};
    for (const auto& test : cases) {
        AnimationModel model;
        auto left = scalarKey(0.0, test.from);
        auto right = scalarKey(1.0, test.to);
        left.out_interpolation = AnimationInterpolation::Bezier;
        right.in_interpolation = AnimationInterpolation::Bezier;
        left.out_ease = {{test.out_speed,test.out_influence}};
        right.in_ease = {{test.in_speed,test.in_influence}};
        expect(model.upsert(left) && model.upsert(right), "insert golden Bezier keys");
        for (const auto& [time, expected] : test.samples) {
            const auto actual = model.evaluate(tick(time), false);
            expect(actual.has_value(), "golden Bezier evaluation should return a value");
            if (actual) {
                expect(std::abs(actual->components[0]-expected) < 1e-7,
                       "C++ temporal Bezier should match the existing AE-measured reference sample");
            }
        }
    }
}

void test_full_influence_flat_midpoint() {
    AnimationModel model;
    auto left = scalarKey(0.0,0.0);
    auto right = scalarKey(1.0,100.0);
    left.out_interpolation = AnimationInterpolation::Bezier;
    right.in_interpolation = AnimationInterpolation::Bezier;
    left.out_ease = {{0.0,1.0}};
    right.in_ease = {{0.0,1.0}};
    expect(model.upsert(left) && model.upsert(right), "insert full-influence keys");
    const auto middle = model.evaluate(tick(0.5), false);
    expect(middle && std::abs(middle->components[0]-50.0) < 1e-9,
           "100 percent influence on both sides must evaluate the flat midpoint stably");
}

void test_incoming_hold_is_linear_and_outgoing_hold_holds() {
    AnimationModel model;
    auto left = scalarKey(0.0,0.0);
    auto right = scalarKey(2.0,100.0);
    right.in_interpolation = AnimationInterpolation::Hold;
    right.out_interpolation = AnimationInterpolation::Hold;
    expect(model.upsert(left) && model.upsert(right), "insert hold keys");
    const auto before = model.evaluate(tick(0.5), false);
    const auto after = model.evaluate(tick(2.5), false);
    expect(before && std::abs(before->components[0]-25.0) < 1e-9,
           "hold incoming side must not hold the segment leading into that key");
    expect(after && after->components[0] == 100.0,
           "hold outgoing side must retain the value after the key");
}

void test_easy_ease_and_color_components() {
    AnimationModel model;
    auto left = scalarKey(0.0,0.0);
    auto right = scalarKey(1.0,100.0);
    left.out_interpolation = AnimationInterpolation::Bezier;
    right.in_interpolation = AnimationInterpolation::Bezier;
    left.out_ease = {{0.0,1.0/3.0}};
    right.in_ease = {{0.0,1.0/3.0}};
    expect(model.upsert(left) && model.upsert(right), "insert Easy Ease keys");
    const auto middle = model.evaluate(tick(0.5), false);
    const auto early = model.evaluate(tick(0.1), false);
    expect(middle && std::abs(middle->components[0]-50.0) < 1e-6,
           "Easy Ease should be symmetric around the middle");
    expect(early && early->components[0] > 0.0 && early->components[0] < 10.0,
           "Easy Ease should start slower than linear");

    AnimationModel color;
    AnimationKeyframe red;
    red.time = 0;
    red.value = AnimationValue::color(0,0,0,1);
    AnimationKeyframe blue;
    blue.time = tick(1.0);
    blue.value = AnimationValue::color(1,0.5,0,1);
    expect(color.upsert(red) && color.upsert(blue), "insert color keys");
    const auto midpoint = color.evaluate(tick(0.5), false);
    expect(midpoint && std::abs(midpoint->components[0]-0.5) < 1e-9 &&
           std::abs(midpoint->components[1]-0.25) < 1e-9,
           "all RGBA color components should interpolate");
}

void test_spatial_linear_and_auto_bezier() {
    AnimationModel straight;
    AnimationKeyframe a;
    a.time = 0;
    a.value = AnimationValue::vector2(0,0);
    AnimationKeyframe b;
    b.time = tick(1.0);
    b.value = AnimationValue::vector2(300,400);
    expect(straight.upsert(a) && straight.upsert(b), "insert spatial straight keys");
    const auto middle = straight.evaluate(tick(0.5), true);
    expect(middle && std::abs(middle->components[0]-150.0) < 0.5 &&
           std::abs(middle->components[1]-200.0) < 0.5,
           "spatial straight path should reach the midpoint");

    AnimationModel auto_path;
    AnimationKeyframe first;
    first.time = tick(0.0);
    first.value = AnimationValue::vector2(0,0);
    AnimationKeyframe center;
    center.time = tick(1.0);
    center.value = AnimationValue::vector2(100,100);
    AnimationKeyframe last;
    last.time = tick(2.0);
    last.value = AnimationValue::vector2(200,0);
    expect(auto_path.upsert(first) && auto_path.upsert(center) && auto_path.upsert(last),
           "insert auto Bezier position keys");
    const auto at_key = auto_path.evaluate(tick(1.0), true);
    const auto off_line = auto_path.evaluate(tick(0.5), true);
    expect(at_key && at_key->components[0] == 100.0 && at_key->components[1] == 100.0,
           "auto spatial path must pass exactly through each key");
    expect(off_line && std::abs(off_line->components[0]-off_line->components[1]) > 1.0,
           "auto spatial path should curve away from the straight chord");
}

void test_spatial_curved_path_has_constant_speed() {
    AnimationModel model;
    AnimationKeyframe left;
    left.time = 0;
    left.value = AnimationValue::vector2(0,0);
    left.spatial_auto = false;
    left.spatial_out = {50,-300,0};
    AnimationKeyframe right;
    right.time = tick(2.0);
    right.value = AnimationValue::vector2(400,0);
    right.spatial_auto = false;
    right.spatial_in = {80,250,0};
    expect(model.upsert(left) && model.upsert(right), "insert custom spatial path keys");

    double reference_speed = 0.0;
    for (int i=1; i<20; ++i) {
        const auto speed = model.velocity(tick(static_cast<double>(i)*0.1), true);
        expect(speed.size() == 2, "spatial velocity should have two components");
        if (speed.size() == 2) {
            const double magnitude = std::hypot(speed[0],speed[1]);
            if (i == 1) {
                reference_speed = magnitude;
            } else {
                expect(std::abs(magnitude-reference_speed) < reference_speed*2e-3,
                       "linear temporal keys on a curved spatial path should have constant arc speed");
            }
        }
    }
}

void test_muted_keys_roving_and_time_reverse() {
    AnimationModel muted;
    expect(muted.upsert(scalarKey(0.0,0.0)) &&
           muted.upsert(scalarKey(1.0,50.0)) &&
           muted.upsert(scalarKey(2.0,100.0)), "insert muted-key test samples");
    expect(muted.setMuted(tick(1.0),true), "mute middle key");
    const auto halfway = muted.evaluate(tick(1.0),false);
    expect(halfway && std::abs(halfway->components[0]-50.0) < 1e-9,
           "muted keys should be skipped between their active neighbors");

    AnimationModel roving;
    AnimationKeyframe first;
    first.time = 0;
    first.value = AnimationValue::vector2(0,0);
    AnimationKeyframe middle;
    middle.time = tick(0.2);
    middle.value = AnimationValue::vector2(300,0);
    middle.roving = true;
    AnimationKeyframe last;
    last.time = tick(2.0);
    last.value = AnimationValue::vector2(400,0);
    expect(roving.upsert(first) && roving.upsert(middle) && roving.upsert(last),
           "insert roving keys");
    expect(roving.retimeRoving(false), "roving key should be retimed");
    const auto after_retime = roving.snapshot();
    expect(after_retime.keys[1].time == tick(1.5),
           "roving key time should be proportional to value-space path length");

    AnimationModel reverse;
    auto left = scalarKey(0.0,10.0);
    left.out_interpolation = AnimationInterpolation::Bezier;
    left.out_ease = {{12.0,0.7}};
    auto right = scalarKey(2.0,20.0);
    right.in_interpolation = AnimationInterpolation::Hold;
    right.in_ease = {{3.0,0.2}};
    expect(reverse.upsert(left) && reverse.upsert(right), "insert reverse test keys");
    reverse.timeReverse();
    const auto reversed = reverse.snapshot();
    expect(reversed.keys.front().time == 0 && reversed.keys.front().value.components[0] == 20.0,
           "time reverse should reverse key ordering and retain the interval");
    expect(reversed.keys.front().out_interpolation == AnimationInterpolation::Bezier &&
           reversed.keys.front().out_ease.size() == 1 &&
           reversed.keys.front().out_ease[0].speed == 3.0,
           "time reverse should swap incoming/outgoing interpolation and velocity metadata");
}

void test_upsert_preserves_existing_key_metadata() {
    AnimationModel model;
    auto original = scalarKey(1.0,10.0);
    original.out_interpolation = AnimationInterpolation::Bezier;
    original.out_ease = {{20.0,0.8}};
    original.roving = true;
    original.label = 5;
    original.muted = true;
    expect(model.upsert(original), "insert original key");
    expect(model.upsert(scalarKey(1.0,25.0)), "replace existing key value");
    const auto result = model.snapshot();
    expect(result.keys.size() == 1 && result.keys[0].value.components[0] == 25.0,
           "same-time upsert should replace the key's value");
    expect(result.keys[0].out_interpolation == AnimationInterpolation::Bezier &&
           result.keys[0].out_ease[0].speed == 20.0 &&
           result.keys[0].roving && result.keys[0].label == 5 && result.keys[0].muted,
           "same-time upsert should preserve interpolation, spatial and UI metadata");
}

void test_malformed_numeric_and_time_values_are_rejected_or_safe() {
    AnimationModel model;
    auto invalid = scalarKey(0.0,std::numeric_limits<double>::quiet_NaN());
    expect(!model.upsert(invalid), "NaN property values must be rejected before insertion");
    invalid = scalarKey(0.0,1.0);
    invalid.out_ease = {{std::numeric_limits<double>::infinity(),0.3}};
    expect(!model.upsert(invalid), "infinite keyframe velocity must be rejected");
    expect(model.size() == 0, "invalid animation metadata must not mutate the model");

    AnimationModel extremes;
    auto first = scalarKey(0.0,1.0);
    auto last = scalarKey(2.0,2.0);
    expect(extremes.upsert(first) && extremes.upsert(last), "insert extreme reverse setup");
    extremes.timeReverse();
    expect(extremes.snapshot().keys.front().time == 0,
           "time reverse should keep the earliest key inside the same time range");
}

} // namespace

int main() {
    test_temporal_bezier_matches_ae_golden_samples();
    test_full_influence_flat_midpoint();
    test_incoming_hold_is_linear_and_outgoing_hold_holds();
    test_easy_ease_and_color_components();
    test_spatial_linear_and_auto_bezier();
    test_spatial_curved_path_has_constant_speed();
    test_muted_keys_roving_and_time_reverse();
    test_upsert_preserves_existing_key_metadata();
    test_malformed_numeric_and_time_values_are_rejected_or_safe();

    if (failures != 0) {
        std::cerr << failures << " animation test(s) failed\n";
        return EXIT_FAILURE;
    }
    std::cout << "All C++ AE-animation regression tests passed\n";
    return EXIT_SUCCESS;
}
