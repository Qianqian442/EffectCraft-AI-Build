#!/usr/bin/env python3
"""Idempotently patch the pinned AbsentMotion checkout for Nova multipass execution."""
from __future__ import annotations

import os
from pathlib import Path


def patch(path: Path, marker: str, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if marker in text:
        return
    if old not in text:
        raise SystemExit(f"AbsentMotion multipass patch anchor changed for {marker!r}: {path}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def main() -> None:
    root = Path(os.environ.get("ABSENTMOTION_DIR", "absentmotion")).resolve()
    kt = root / "shared/kotlin/app/absentmotion/effects/EffectDefinition.kt"
    cpp = root / "shared/cpp/effects.cpp"
    header = root / "shared/cpp/effects.h"
    for path in (kt, cpp, header):
        if not path.is_file():
            raise SystemExit(f"pinned AbsentMotion source file missing: {path}")

    patch(kt, "val novaMultipass: Boolean = false",
          """    val passes: List<EffectPass> = emptyList(),
    val images: Map<String, String> = emptyMap(),""",
          """    val passes: List<EffectPass> = emptyList(),
    val novaMultipass: Boolean = false,
    val images: Map<String, String> = emptyMap(),""")
    patch(kt, 'require(list.length() <= 16)',
          'require(list.length() <= 8) { "$key: too many passes" }',
          'require(list.length() <= 16) { "$key: too many passes" }')
    patch(kt, 'if (novaMultipass) "novaMultipass" to "true" else null',
          """        condition?.let { "when" to it.first }, condition?.let { "above" to it.second.toString() }).toMap(),""",
          """        condition?.let { "when" to it.first }, condition?.let { "above" to it.second.toString() },
        if (novaMultipass) "novaMultipass" to "true" else null).toMap(),""")
    patch(kt, 'novaMultipass = json.optBoolean("novaMultipass", false)',
          """                passes = stages.passes, images = stages.images, repeat = stages.repeat, condition = stages.condition,""",
          """                passes = stages.passes, novaMultipass = json.optBoolean("novaMultipass", false),
                images = stages.images, repeat = stages.repeat, condition = stages.condition,""")
    patch(header, "bool novaMultipass = false;",
          """        std::string repeat, when;
        float above = 0;
        bool blurred = false;""",
          """        std::string repeat, when;
        float above = 0;
        bool novaMultipass = false;
        bool blurred = false;""")
    patch(cpp, 'd.novaMultipass = root->attr("novaMultipass")',
          """        if (added) {
            for (const auto& c : root->children) {
                if (c->name != "pass") continue;
                Pass p;
                const char* target = c->attr("target");
                if (!fresh(target) || d.passes.size() >= 8) return "shader error: bad pass";
                p.target = target;
                if (const char* blur = c->attr("blur")) p.blur = blur;
                else if (const char* text = c->attr("sksl")) {
                    const std::string error = compile(text, &p.shader);
                    if (!p.shader) return error;
                    if (!reads(*p.shader)) return "shader error: pass " + p.target + " reads an unknown input";
                } else return "shader error: pass " + p.target + " has no shader";
                if (const char* down = c->attr("downsample")) p.downsample = std::clamp(std::atoi(down), 1, 8);
                if (const char* when = c->attr("when")) p.when = when;
                if (const char* above = c->attr("above")) p.above = std::strtof(above, nullptr);
                inputs.push_back(p.target);
                d.passes.push_back(std::move(p));
            }""",
          """        if (added) {
            d.novaMultipass = root->attr("novaMultipass") && std::strcmp(root->attr("novaMultipass"), "true") == 0;
            // Nova permits forward references between declared buffers. Only its
            // explicitly tagged definitions get this behavior; existing AM pass
            // definitions retain their original sequential-input contract.
            if (d.novaMultipass) {
                size_t declared_passes = 0;
                for (const auto& c : root->children) {
                    if (c->name != "pass") continue;
                    const char* target = c->attr("target");
                    if (!fresh(target) || declared_passes >= 16) return "shader error: bad pass";
                    ++declared_passes;
                    inputs.push_back(target);
                }
            }
            for (const auto& c : root->children) {
                if (c->name != "pass") continue;
                Pass p;
                const char* target = c->attr("target");
                if (!target || d.passes.size() >= 16 || (!d.novaMultipass && !fresh(target))) return "shader error: bad pass";
                p.target = target;
                if (const char* blur = c->attr("blur")) p.blur = blur;
                else if (const char* text = c->attr("sksl")) {
                    const std::string error = compile(text, &p.shader);
                    if (!p.shader) return error;
                    if (!reads(*p.shader)) return "shader error: pass " + p.target + " reads an unknown input";
                } else return "shader error: pass " + p.target + " has no shader";
                if (const char* down = c->attr("downsample")) p.downsample = std::clamp(std::atoi(down), 1, 8);
                if (const char* when = c->attr("when")) p.when = when;
                if (const char* above = c->attr("above")) p.above = std::strtof(above, nullptr);
                if (!d.novaMultipass) inputs.push_back(p.target);
                d.passes.push_back(std::move(p));
            }""")
    patch(cpp, "// Nova initializes every declared intermediate buffer to the original",
          """        std::map<std::string, sk_sp<SkImageFilter>> buffers;
        for (const Pass& p : d.passes) {
            sk_sp<SkImageFilter> out = SkImageFilters::Empty();
            if (on(p.when, p.above) && p.shader) out = SkImageFilters::Crop(bounds, run(p.shader, f, buffers, p.downsample));
            else if (on(p.when, p.above)) {
                char* end = nullptr;
                const float fixed = std::strtof(p.blur.c_str(), &end);
                const float strength = end && *end == 0 && end != p.blur.c_str() ? fixed : Value(e, &d.defaults, p.blur, 0, t, 0);
                out = BuiltInFilter("absent.gaussianblur", [&](const char* name, int, float fallback) { return std::strcmp(name, "strength") ? fallback : strength; },
                                    f, bounds);
            }
            buffers[p.target] = std::move(out);
        }""",
          """        std::map<std::string, sk_sp<SkImageFilter>> buffers;
        if (d.novaMultipass) {
            // Nova initializes every declared intermediate buffer to the original
            // input before the first draw, including forward references.
            for (const Pass& p : d.passes) buffers.emplace(p.target, f);
        }
        for (const Pass& p : d.passes) {
            if (!on(p.when, p.above)) {
                if (!d.novaMultipass) buffers[p.target] = SkImageFilters::Empty();
                continue;
            }
            sk_sp<SkImageFilter> out = SkImageFilters::Empty();
            if (p.shader) out = SkImageFilters::Crop(bounds, run(p.shader, f, buffers, p.downsample));
            else {
                char* end = nullptr;
                const float fixed = std::strtof(p.blur.c_str(), &end);
                const float strength = end && *end == 0 && end != p.blur.c_str() ? fixed : Value(e, &d.defaults, p.blur, 0, t, 0);
                out = BuiltInFilter("absent.gaussianblur", [&](const char* name, int, float fallback) { return std::strcmp(name, "strength") ? fallback : strength; },
                                    f, bounds);
            }
            buffers[p.target] = std::move(out);
        }""")
    checks = (
        (kt, "novaMultipass = json.optBoolean"),
        (cpp, 'd.novaMultipass = root->attr("novaMultipass")'),
        (cpp, "// Nova initializes every declared intermediate buffer to the original"),
        (cpp, "d.passes.size() >= 16"),
        (kt, "require(list.length() <= 16)"),
        (header, "bool novaMultipass = false;"),
    )
    for path, marker in checks:
        if marker not in path.read_text(encoding="utf-8"):
            raise SystemExit(f"AbsentMotion multipass patch verification failed: {path} missing {marker!r}")
    print(f"Patched pinned AbsentMotion multipass runtime: {root}")


if __name__ == "__main__":
    main()
