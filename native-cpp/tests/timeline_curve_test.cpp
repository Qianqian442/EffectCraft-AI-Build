#include "ae/core/curve_model.hpp"
#include "ae/core/timeline_model.hpp"

#include <cmath>
#include <cstdlib>
#include <iostream>
#include <limits>

using ae::core::CurveModel;
using ae::core::Interpolation;
using ae::core::RationalFrameRate;
using ae::core::TimelineClip;
using ae::core::TimelineModel;
using ae::core::TimelineStatus;
using ae::core::TimelineViewport;

namespace {

int failures = 0;

void expect(bool condition, const char* message) {
    if (!condition) {
        ++failures;
        std::cerr << "FAIL: " << message << '\n';
    }
}

void test_curve_linear_hold_bezier() {
    CurveModel curve;
    ae::core::CurveKeyframe first{.time=0, .value=0.0, .outgoing=Interpolation::Linear};
    ae::core::CurveKeyframe last{.time=100, .value=100.0};
    expect(curve.upsert(last), "insert curve end key");
    expect(curve.upsert(first), "insert curve start key out of order");
    expect(curve.valid(), "curve keys should remain sorted");
    const auto linear = curve.evaluate(25);
    expect(linear.has_value() && std::abs(*linear - 25.0) < 1e-9, "linear evaluation should be frame-accurate");

    first.outgoing = Interpolation::Hold;
    expect(curve.upsert(first), "replace key with hold interpolation");
    const auto held = curve.evaluate(99);
    expect(held.has_value() && *held == 0.0, "hold interpolation should retain left key value");

    first.outgoing = Interpolation::Bezier;
    first.outgoing_time = 1.0 / 3.0;
    first.outgoing_value = 1.0 / 3.0;
    last.incoming_time = 2.0 / 3.0;
    last.incoming_value = 2.0 / 3.0;
    expect(curve.upsert(first) && curve.upsert(last), "set monotone cubic handles");
    const auto bezier = curve.evaluate(50);
    expect(bezier.has_value() && std::abs(*bezier - 50.0) < 1e-6,
           "linear cubic handles should evaluate to the midpoint");
}

void test_absentmotion_easing_families_are_reused_and_validated() {
    const auto evaluate = [](const std::string& spec, std::int64_t time) {
        CurveModel curve;
        expect(curve.upsert({.time=0, .value=0.0}), "add AM-eased segment start");
        expect(curve.upsert({.time=100, .value=1.0}), "add AM-eased segment end");
        expect(curve.setSegmentEasing(0, spec), "accept a supported AbsentMotion easing");
        const auto value = curve.evaluate(time);
        expect(value.has_value() && std::isfinite(*value),
               "AbsentMotion easing output should be finite");
        return value.value_or(0.0);
    };

    const double ease_out = evaluate("cubicBezier 0.25 0.1 0.25 1", 50);
    expect(ease_out > 0.5, "AbsentMotion cubic Bezier must preserve its ease-out curve");

    for (const std::string spec : {
        "bounce 0.5 0.5",
        "elastic 0.5 0.5 0.5 0.5",
        "cyclic 0.5 0.5 0.5 0.5",
        "random 0.5 0.2 1",
        "step 0.25 0.2",
        "elasticStep 0.25 0.2",
        "reverse cubicBezier 0.25 0.1 0.25 1"
    }) {
        for (std::int64_t t = 0; t <= 100; t += 5) {
            (void)evaluate(spec, t);
        }
    }

    CurveModel invalid;
    expect(invalid.upsert({.time=0, .value=0.0}), "add invalid-test segment start");
    expect(invalid.upsert({.time=100, .value=1.0}), "add invalid-test segment end");
    expect(!invalid.setSegmentEasing(0, "not-a-curve 1 2"),
           "unknown curve families must be rejected");
    expect(invalid.evaluate(50).has_value(), "rejecting an invalid curve must leave the segment usable");
}

void test_curve_move_and_invalid_handles_are_atomic() {
    CurveModel curve;
    expect(curve.upsert({.time=0, .value=0.0, .outgoing=Interpolation::Bezier,
        .outgoing_time=0.8, .outgoing_value=0.25}), "add first key");
    expect(curve.upsert({.time=10, .value=1.0, .incoming_time=0.9, .incoming_value=0.75}),
        "add second key");
    expect(curve.valid(), "curve handles are monotone");
    expect(!curve.move(10, 0), "moving key onto occupied time must fail");
    expect(curve.move(10, 5), "moving a key to an unoccupied time should succeed");
    expect(curve.keys().size() == 2 && curve.keys()[0].time == 0 && curve.keys()[1].time == 5,
        "moved curve key should remain sorted");
    expect(!curve.move(5, 0), "moving key onto occupied time must fail without mutation");
    expect(curve.keys().size() == 2 && curve.keys()[0].time == 0 && curve.keys()[1].time == 5,
        "failed curve key move must leave both keys untouched");
    expect(curve.erase(5), "erase key should succeed");
    expect(!curve.erase(5), "erasing missing key should report false");
}

void test_curve_rejects_non_finite() {
    CurveModel curve;
    expect(!curve.upsert({.time=0, .value=std::numeric_limits<double>::quiet_NaN()}),
        "NaN keyframe values must be rejected");
    expect(curve.empty(), "invalid keyframe must not mutate curve");
    expect(curve.upsert({.time=0, .value=0.0, .outgoing=Interpolation::Bezier,
        .outgoing_time=0.8, .outgoing_value=0.3}), "first valid Bezier key should be accepted");
    expect(!curve.upsert({.time=10, .value=1.0, .incoming_time=0.2, .incoming_value=0.7}),
        "non-monotonic Bezier time handles must be rejected");
    expect(curve.keys().size() == 1, "invalid Bezier handles must not mutate curve");
}

void test_curve_erase_preserves_valid_bezier_topology() {
    CurveModel curve;
    expect(curve.upsert({.time=0, .value=0.0, .outgoing=Interpolation::Bezier,
        .outgoing_time=0.8, .outgoing_value=0.25}), "add left Bezier key");
    expect(curve.upsert({.time=10, .value=0.5, .incoming_time=0.9, .incoming_value=0.5}),
        "add middle key with incoming handle");
    expect(curve.upsert({.time=20, .value=1.0, .incoming_time=0.2, .incoming_value=0.75}),
        "add right key after linear middle segment");
    expect(curve.valid(), "all existing Bezier segments should be valid");
    expect(!curve.erase(10), "removing the middle key must not create a non-monotone Bezier segment");
    const auto keys = curve.keys();
    expect(keys.size() == 3 && keys[1].time == 10,
        "rejected key deletion must restore the original curve unchanged");
}

void test_rational_frame_rate() {
    const auto rate = RationalFrameRate::make(60000, 2002);
    expect(rate.has_value() && rate->numerator == 30000 && rate->denominator == 1001,
        "29.97-style frame rate should retain exact rational form");
    expect(!RationalFrameRate::make(0, 1).has_value(), "zero frame rate must be rejected");
}

void test_timeline_out_point_can_extend_beyond_composition() {
    const auto rate = RationalFrameRate::make(30, 1).value();
    TimelineModel model(rate, 300);
    expect(model.addClip(TimelineClip{
        .id=1, .track_id=1, .start_frame=120, .source_in_frame=0, .source_out_frame=90,
        .source_length_frames=600
    }), "add finite-source clip");
    auto result = model.trimOutBy(1, 150);
    expect(result.status == TimelineStatus::Applied && result.value == 360,
        "right-edge drag should extend clip out-point with an incremental frame delta");
    auto state = model.snapshot();
    expect(state.visible_extent_frames == 360 && state.composition_duration_frames == 300,
        "clip extension should expand visible timeline extent but not silently change comp settings");
    result = model.trimOutBy(1, 1000);
    expect(result.status == TimelineStatus::Applied && result.value == 720,
        "source-limited clip should clamp to available media end");
}

void test_timeline_clip_move_and_lock() {
    TimelineModel model(RationalFrameRate{24, 1}, 240);
    expect(model.addClip(TimelineClip{
        .id=8, .track_id=2, .start_frame=24, .source_in_frame=10, .source_out_frame=70,
        .source_length_frames=100, .locked=true
    }), "add locked clip");
    auto result = model.moveClip(8, 24);
    expect(result.status == TimelineStatus::Locked && result.value == 24,
        "locked clips must not move");
    result = model.trimOutBy(8, 10);
    expect(result.status == TimelineStatus::Locked, "locked clips must not trim");
}

void test_viewport_can_reach_end_and_pan_beyond_ten_seconds() {
    TimelineViewport viewport{.first_visible_frame=0, .frames_visible=120};
    viewport.ensureVisible(899, 900);
    expect(viewport.first_visible_frame == 780 && viewport.lastVisibleFrame() == 900,
        "playhead near a 30-second end must become visible");
    viewport.panBy(300, 1800);
    expect(viewport.first_visible_frame == 1080, "timeline must pan beyond ten seconds");
    viewport.zoomAt(1200, 2.0, 0.5, 1800);
    expect(viewport.frames_visible == 60, "zoom should reduce visible frame span");
    expect(viewport.first_visible_frame <= 1200 && viewport.lastVisibleFrame() >= 1200,
        "zoom anchor must remain visible");
}

} // namespace

int main() {
    test_curve_linear_hold_bezier();
    test_absentmotion_easing_families_are_reused_and_validated();
    test_curve_move_and_invalid_handles_are_atomic();
    test_curve_rejects_non_finite();
    test_curve_erase_preserves_valid_bezier_topology();
    test_rational_frame_rate();
    test_timeline_out_point_can_extend_beyond_composition();
    test_timeline_clip_move_and_lock();
    test_viewport_can_reach_end_and_pan_beyond_ten_seconds();

    if (failures != 0) {
        std::cerr << failures << " test(s) failed\n";
        return EXIT_FAILURE;
    }
    std::cout << "All timeline and curve tests passed\n";
    return EXIT_SUCCESS;
}
