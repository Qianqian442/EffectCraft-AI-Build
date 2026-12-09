#pragma once

#include <cstdint>
#include <mutex>
#include <optional>
#include <string>
#include <string_view>

namespace ae::core {

enum class AdjustmentKind : std::uint8_t {
    HorizontalDrag, // Incremental pointer/touch delta, never cumulative drag distance.
    Slider,         // Absolute normalized position in [0, 1].
    TextInput,      // Absolute numeric text input.
    Wheel,          // Relative wheel/touch-wheel ticks.
    Step,           // Relative step count, normally -1 or +1.
    Reset,           // Return to the parameter's declared default.
    AbsoluteValue    // Absolute numeric value, validated against the parameter's own range.
};

enum class Status : std::uint8_t {
    Applied,
    NoChange,
    InvalidSpecification,
    InvalidValue,
    InvalidGesture,
    StaleGesture
};

struct ParameterSpec {
    std::string stable_id;
    double minimum{0.0};
    double maximum{1.0};
    double initial{0.0};
    double step{0.0}; // Zero disables snapping.
    double horizontal_units_per_pixel{0.1};
    double wheel_units_per_tick{0.1};
    double fallback_steps_per_range{100.0};
};

struct GestureToken {
    std::uint64_t id{0};
    std::uint64_t generation{0};

    [[nodiscard]] explicit operator bool() const noexcept { return id != 0; }
};

struct AdjustmentEvent {
    AdjustmentKind kind{AdjustmentKind::HorizontalDrag};
    double value{0.0};
    double multiplier{1.0};
    std::string text;
};

struct Snapshot {
    std::string stable_id;
    double value{0.0};
    std::uint64_t generation{0};
    std::uint64_t revision{0};
    bool gesture_active{false};
    bool gesture_dirty{false};
};

struct NumericSnapshot {
    double value{0.0};
    std::uint64_t revision{0};
    std::uint64_t generation{0};
    bool gesture_active{false};
};

struct ApplyResult {
    Status status{Status::InvalidSpecification};
    double value{0.0};
    std::uint64_t revision{0};

    [[nodiscard]] bool accepted() const noexcept {
        return status == Status::Applied || status == Status::NoChange;
    }
};

struct CommittedChange {
    std::string stable_id;
    double before{0.0};
    double after{0.0};
    std::uint64_t gesture_id{0};
    std::uint64_t generation{0};
    std::uint64_t revision{0};
};

struct CommitResult {
    Status status{Status::InvalidSpecification};
    std::optional<CommittedChange> change;
};

// A thread-safe, UI-independent parameter state machine. Multiple input methods can edit
// one parameter while a gesture produces one logical commit for undo/redo.
class ParameterController final {
public:
    explicit ParameterController(ParameterSpec spec);

    ParameterController(const ParameterController&) = delete;
    ParameterController& operator=(const ParameterController&) = delete;

    [[nodiscard]] bool valid() const noexcept;
    [[nodiscard]] Snapshot snapshot() const;
    // Allocation-free numeric snapshot for per-frame UI/render hot paths.
    [[nodiscard]] NumericSnapshot numericSnapshot() const noexcept;
    [[nodiscard]] const ParameterSpec& spec() const noexcept { return spec_; }

    // Starting a new gesture cancels any unfinished gesture and returns a fresh token.
    // A zero token means the parameter specification is invalid.
    [[nodiscard]] GestureToken beginGesture();

    // All adjustment sources (drag, slider, text, wheel, step and reset) flow through
    // the same finite/range/step validation path.
    [[nodiscard]] ApplyResult adjust(GestureToken token, const AdjustmentEvent& event);

    // A completed gesture becomes one undoable before/after change.
    [[nodiscard]] CommitResult commitGesture(GestureToken token);

    // Cancellation restores the value captured at beginGesture().
    [[nodiscard]] ApplyResult cancelGesture(GestureToken token);

    // Call when the selected effect/layer is replaced or removed. It invalidates all
    // outstanding tokens so delayed touch events cannot mutate a newly selected effect.
    void invalidateGestures();

    // Apply an external engine value. This starts a new generation and cancels any gesture.
    [[nodiscard]] ApplyResult setExternalValue(double value);

private:
    [[nodiscard]] bool specValid() const noexcept;
    [[nodiscard]] bool tokenMatches(const GestureToken& token) const noexcept;
    [[nodiscard]] std::optional<double> parseText(std::string_view text) const noexcept;
    [[nodiscard]] std::optional<double> normalized(double candidate) const noexcept;
    [[nodiscard]] ApplyResult result(Status status) const noexcept;
    void cancelActiveLocked() noexcept;

    ParameterSpec spec_;
    bool valid_{false};
    mutable std::mutex mutex_;
    double value_{0.0};
    double gesture_start_value_{0.0};
    std::uint64_t generation_{1};
    std::uint64_t next_gesture_id_{1};
    std::uint64_t revision_{0};
    std::optional<GestureToken> active_gesture_;
};

} // namespace ae::core
