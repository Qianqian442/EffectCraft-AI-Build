# AbsentMotion easing integration

Ae's native curve evaluator vendors the Apache-2.0 easing implementation from
[Comett1225/AbsentMotion](https://github.com/Comett1225/AbsentMotion), pinned to
`5aee7e24310a9448f308659513c266f9a87d6fd1`.

The reused engine evaluates cubic Bezier, bounce, elastic, cyclic, random,
step, and elastic-step easing, including reversed/local specifications.
Ae's `CurveModel::setSegmentEasing` stores the same textual easing form on
an outgoing keyframe segment and keeps the existing keyframe topology and
thread-safe model.

See `LICENSE` and `NOTICE.md` for the upstream license and attribution.
