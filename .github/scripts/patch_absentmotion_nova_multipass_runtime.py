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
    val inputFilter: String = "Linear",
    val images: Map<String, String> = emptyMap(),""")
    patch(kt, 'val imageFilters: Map<String, String> = emptyMap()',
          """    val images: Map<String, String> = emptyMap(),
    val repeat: String? = null,""",
          """    val images: Map<String, String> = emptyMap(),
    val imageFilters: Map<String, String> = emptyMap(),
    val repeat: String? = null,""")
    patch(kt, 'imageFilters[name]?.let { put("filter", it) }',
          """            images.map { (name, png) -> XmlNode("image", mapOf("name" to name, "png" to png)) }).toXml()""",
          """            images.map { (name, png) ->
                XmlNode("image", buildMap {
                    put("name", name)
                    put("png", png)
                    imageFilters[name]?.let { put("filter", it) }
                })
            }).toXml()""")
    patch(kt, 'if (novaMultipass) "novaMultipass" to "true" else null',
          """        condition?.let { "when" to it.first }, condition?.let { "above" to it.second.toString() }).toMap(),""",
          """        condition?.let { "when" to it.first }, condition?.let { "above" to it.second.toString() },
        if (novaMultipass) "novaMultipass" to "true" else null,
        if (novaMultipass) "inputFilter" to inputFilter else null).toMap(),""")
    patch(kt, 'novaMultipass = json.optBoolean("novaMultipass", false)',
          """                passes = stages.passes, images = stages.images, repeat = stages.repeat, condition = stages.condition,""",
          """                passes = stages.passes, novaMultipass = json.optBoolean("novaMultipass", false),
                inputFilter = json.optString("inputFilter", "Linear").also {
                    require(it in setOf("Default", "Linear", "Nearest")) { "$key: unsupported input texture filter $it" }
                },
                images = stages.images,
                imageFilters = json.optJSONObject("imageFilters")?.let { filters ->
                    filters.keys().asSequence().associateWith { name ->
                        filters.getString(name).also {
                            require(it == "Linear" || it == "Nearest") { "$key: image $name has unsupported filter $it" }
                        }
                    }
                }.orEmpty().also { filters ->
                    require(filters.keys.all { it in stages.images }) { "$key: image filter references an undeclared image" }
                },
                repeat = stages.repeat, condition = stages.condition,""")
    patch(header, 'std::map<std::string, std::string> imageFilters;',
          """        std::map<std::string, sk_sp<SkImage>> images;
        std::string repeat, when;""",
          """        std::map<std::string, sk_sp<SkImage>> images;
        std::map<std::string, std::string> imageFilters;
        std::string repeat, when;""")
    patch(header, "bool novaMultipass = false;",
          """        std::string repeat, when;
        float above = 0;
        bool blurred = false;""",
          """        std::string repeat, when;
        float above = 0;
        bool novaMultipass = false;
        std::string inputFilter = "Linear";
        bool blurred = false;""")

    patch(cpp, 'd.imageFilters[name] = mode',
          '            d.images[name] = std::move(image);',
          '            if (const char* filter = c->attr("filter")) {\n                const std::string mode(filter);\n                if (mode != "Linear" && mode != "Nearest") return "shader error: unsupported image filter";\n                d.imageFilters[name] = mode;\n            }\n            d.images[name] = std::move(image);')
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
          """        // Static EffectCatalog definitions use absent.* IDs, not user.* IDs;
        // the explicit XML marker must enable their native pass graph as well.
        d.novaMultipass = root->attr("novaMultipass") && std::strcmp(root->attr("novaMultipass"), "true") == 0;
        if (added || d.novaMultipass) {
            if (d.novaMultipass) {
                if (const char* filter = root->attr("inputFilter")) {
                    d.inputFilter = filter;
                    if (d.inputFilter != "Default" && d.inputFilter != "Linear" && d.inputFilter != "Nearest") {
                        return "shader error: unsupported Nova input texture filter";
                    }
                }
            }
            // Nova permits forward references between declared buffers. Only its
            // explicitly tagged definitions get this behavior; existing AM pass
            // definitions retain their original sequential-input contract.
            if (d.novaMultipass) {
                size_t declared_passes = 0;
                std::map<std::string, std::string> declaredFilters;
                for (const auto& c : root->children) {
                    if (c->name != "pass") continue;
                    const char* target = c->attr("target");
                    if (!target || declared_passes >= 15) return "shader error: bad pass";
                    const std::string name(target);
                    if (name == "image" || name == "backdrop" || d.images.count(name)) return "shader error: bad pass";
                    const char* rawFilter = c->attr("filter");
                    const std::string textureFilter = rawFilter ? rawFilter : "Linear";
                    if (textureFilter != "Default" && textureFilter != "Linear" && textureFilter != "Nearest") return "shader error: unsupported pass filter";
                    const auto previousFilter = declaredFilters.find(name);
                    if (previousFilter != declaredFilters.end() && previousFilter->second != textureFilter)
                        return "shader error: inconsistent pass filter for buffer";
                    declaredFilters[name] = textureFilter;
                    // A declared buffer may be written by more than one ordered
                    // pass. Validate its identifier once, but keep every pass in
                    // d.passes so staged() replaces that buffer's latest value.
                    if (std::find(inputs.begin(), inputs.end(), name) == inputs.end()) {
                        if (!fresh(target)) return "shader error: bad pass";
                        inputs.push_back(name);
                    }
                    ++declared_passes;
                }
            }
            for (const auto& c : root->children) {
                if (c->name != "pass") continue;
                Pass p;
                const char* target = c->attr("target");
                if (!target || d.passes.size() >= 15 || (!d.novaMultipass && !fresh(target))) return "shader error: bad pass";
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
        std::map<std::string, std::string> bufferFilters;
        if (d.novaMultipass) {
            // Nova initializes every declared intermediate buffer to the original
            // input before the first draw, including forward references.
            for (const Pass& p : d.passes) {
                buffers.emplace(p.target, f);
                // Even before its first write, a declared Nova buffer has the
                // sampler mode from its texture declaration.
                bufferFilters.emplace(p.target, p.filter.empty() ? "Linear" : p.filter);
            }
        }
        for (const Pass& p : d.passes) {
            if (!on(p.when, p.above) || passSkip(p)) {
                if (!d.novaMultipass) buffers[p.target] = SkImageFilters::Empty();
                continue;
            }
            sk_sp<SkImageFilter> out = SkImageFilters::Empty();
            if (p.shader) out = SkImageFilters::Crop(bounds, run(p.shader, f, buffers, p.downsample, bufferFilters));
            else {
                char* end = nullptr;
                const float fixed = std::strtof(p.blur.c_str(), &end);
                const float strength = end && *end == 0 && end != p.blur.c_str() ? fixed : Value(e, &d.defaults, p.blur, 0, t, 0);
                out = BuiltInFilter("absent.gaussianblur", [&](const char* name, int, float fallback) { return std::strcmp(name, "strength") ? fallback : strength; },
                                    f, bounds);
            }
            buffers[p.target] = std::move(out);
            bufferFilters[p.target] = p.filter.empty() ? "Linear" : p.filter;
        }""")
    patch(cpp, 'textureFilters.find(name)',
          """    const auto run = [&](const sk_sp<SkRuntimeEffect>& shader, const sk_sp<SkImageFilter>& input, const std::map<std::string, sk_sp<SkImageFilter>>& buffers,
                         int down) {
        const float s = 1.0f / down;""",
          """    const auto run = [&](const sk_sp<SkRuntimeEffect>& shader, const sk_sp<SkImageFilter>& input,
                         const std::map<std::string, sk_sp<SkImageFilter>>& buffers, int down,
                         const std::map<std::string, std::string>& textureFilters) {
        const float s = 1.0f / down;""")
    patch(cpp, 'const SkSamplingOptions* sampling = &linear',
          """            const auto buffer = buffers.find(name);
            names.push_back(child.name);
            inputs.push_back(shrink(name == "image" ? input : buffer != buffers.end() ? buffer->second : nullptr));""",
          """            const auto buffer = buffers.find(name);
            const SkSamplingOptions* sampling = &linear;
            if (name == "image") {
                if (d.inputFilter == "Nearest") sampling = &nearest;
            } else {
                const auto filter = textureFilters.find(name);
                if (filter != textureFilters.end() && (filter->second == "Nearest")) sampling = &nearest;
            }
            names.push_back(child.name);
            inputs.push_back(shrink(name == "image" ? input : buffer != buffers.end() ? buffer->second : nullptr,
                                    *sampling, sampling == &nearest));""")
    patch(cpp, 'run(d.shader, f, buffers, 1, bufferFilters)',
          """        if (on(d.when, d.above)) f = SkImageFilters::Crop(bounds, run(d.shader, f, buffers, 1));""",
          """        if (on(d.when, d.above)) f = SkImageFilters::Crop(bounds, run(d.shader, f, buffers, 1, bufferFilters));""")

    patch(cpp, 'return down > 1 || forceSampling',
          """        const auto shrink = [&](sk_sp<SkImageFilter> x) { return down > 1 ? SkImageFilters::MatrixTransform(SkMatrix::Scale(s, s), linear, std::move(x)) : x; };""",
          """        const auto shrink = [&](sk_sp<SkImageFilter> x, const SkSamplingOptions& sampling, bool forceSampling) {
            return down > 1 || forceSampling
                ? SkImageFilters::MatrixTransform(SkMatrix::Scale(s, s), sampling, std::move(x))
                : x;
        };""")
    patch(cpp, 'const auto passSkip = [&](const Pass& p)',
          '    const auto on = [&](const std::string& when, float above) { return when.empty() || Value(e, &d.defaults, when, 0, t, 0) > above; };\n    const auto run =',
          '''    const auto on = [&](const std::string& when, float above) { return when.empty() || Value(e, &d.defaults, when, 0, t, 0) > above; };
    const auto passSkip = [&](const Pass& p) {
        const auto v = [&](const std::string& id) { return Value(e, &d.defaults, id, 0, t, 0); };
        if (std::any_of(p.skipIfZero.begin(), p.skipIfZero.end(),
                        [&](const std::string& id) { return std::abs(v(id)) <= 1e-12f; })) return true;
        if (p.skipIfEqual.size() >= 2) {
            const float first = v(p.skipIfEqual.front());
            if (std::all_of(p.skipIfEqual.begin() + 1, p.skipIfEqual.end(),
                            [&](const std::string& id) { return std::abs(v(id) - first) <= 1e-9f; })) return true;
        }
        if (p.skipIfDifferent.size() >= 2) {
            const float first = v(p.skipIfDifferent.front());
            if (std::any_of(p.skipIfDifferent.begin() + 1, p.skipIfDifferent.end(),
                            [&](const std::string& id) { return std::abs(v(id) - first) > 1e-9f; })) return true;
        }
        return false;
    };
    const auto run =''')

    patch(cpp, 'p.filter = c->attr("filter")',
          '                if (const char* above = c->attr("above")) p.above = std::strtof(above, nullptr);',
          '                if (const char* above = c->attr("above")) p.above = std::strtof(above, nullptr);\n                if (const char* filter = c->attr("filter")) p.filter = filter;\n                if (!p.filter.empty() && p.filter != "Default" && p.filter != "Linear" && p.filter != "Nearest") return "shader error: unsupported pass filter";')
    # Sampling state belongs to the current buffer contents, not to the last
    # pass that happens to mention a target name. The map is created per round
    # and updated only after a pass actually writes that target.
    patch(cpp, 'splitPassIds',
          '                if (const char* above = c->attr("above")) p.above = std::strtof(above, nullptr);',
          '                if (const char* above = c->attr("above")) p.above = std::strtof(above, nullptr);\n                const auto splitPassIds = [](const char* raw) { std::vector<std::string> ids; if (!raw) return ids; std::string current; for (const char* at = raw;; ++at) { if (*at == \'|\' || *at == \'\\0\') { if (!current.empty()) ids.push_back(std::move(current)); current.clear(); if (*at == \'\\0\') break; } else if (!std::isspace(static_cast<unsigned char>(*at))) current.push_back(*at); } return ids; };\n                p.skipIfZero = splitPassIds(c->attr("skipIfZero"));\n                p.skipIfEqual = splitPassIds(c->attr("skipIfEqual"));\n                p.skipIfDifferent = splitPassIds(c->attr("skipIfDifferent"));')
    patch(cpp, 'd.novaMultipass || !d.images.empty()',
          """        if ((added || !d.images.empty()) && !reads(*shader)) return "shader error: unknown shader input";""",
          """        if ((added || d.novaMultipass || !d.images.empty()) && !reads(*shader)) return "shader error: unknown shader input";""")

    patch(kt, "require(list.length() <= 15)",
          """            require(list.length() <= 8) { "$key: too many passes" }""",
          """            require(list.length() <= 15) { "$key: too many passes" }""")

    # Nova may write the same intermediate target in multiple ordered passes.
    # Preserve each pass while rejecting collisions with reserved/image names.
    patch(kt, "val passFilters = mutableMapOf<String, String>()",
          """            val passes = List(list.length()) { i ->
                val p = list.getJSONObject(i)
                val target = p.getString("target").also { require(name.matches(it) && taken.add(it)) { "$key: pass target $it" } }""",
          """            val novaMultipass = json.optBoolean("novaMultipass", false)
            val declaredTargets = mutableSetOf<String>()
            val passFilters = mutableMapOf<String, String>()
            val passes = List(list.length()) { i ->
                val p = list.getJSONObject(i)
                val target = p.getString("target").also {
                    val reusable = novaMultipass && it in declaredTargets
                    require(name.matches(it) && it != "image" && it != "backdrop" && (reusable || taken.add(it))) {
                        "$key: pass target $it"
                    }
                    declaredTargets.add(it)
                }""")
    patch(kt, '"filter" to p.filter',
          'p.condition?.let { "above" to it.second.toString() }).toMap())',
          'p.condition?.let { "above" to it.second.toString() }, "filter" to p.filter).toMap())')
    patch(kt, 'val skipIfZero: List<String> = emptyList()',
          "data class EffectPass(val target: String, val sksl: String?, val blur: String?, val downsample: Int, val condition: Pair<String, Float>?)",
          'data class EffectPass(val target: String, val sksl: String?, val blur: String?, val downsample: Int, val condition: Pair<String, Float>?, val filter: String = "Default", val skipIfZero: List<String> = emptyList(), val skipIfEqual: List<String> = emptyList(), val skipIfDifferent: List<String> = emptyList())')
    patch(kt, 'p.skipIfZero.takeIf { it.isNotEmpty() }?.let { "skipIfZero" to it.joinToString("|") }',
          'p.condition?.let { "above" to it.second.toString() }, "filter" to p.filter).toMap())',
          'p.condition?.let { "above" to it.second.toString() }, "filter" to p.filter,\n                    p.skipIfZero.takeIf { it.isNotEmpty() }?.let { "skipIfZero" to it.joinToString("|") },\n                    p.skipIfEqual.takeIf { it.isNotEmpty() }?.let { "skipIfEqual" to it.joinToString("|") },\n                    p.skipIfDifferent.takeIf { it.isNotEmpty() }?.let { "skipIfDifferent" to it.joinToString("|") }).toMap())')
    patch(kt, 'val previousFilter = passFilters[target]',
          '                EffectPass(target, sksl, blur, p.optInt("downsample", 1).coerceIn(1, 8), condition(p.optJSONObject("when")))',
          '''                val filter = p.optString("filter", "Default").also {
                    require(it == "Default" || it == "Linear" || it == "Nearest") { "$key: pass $target has unsupported filter $it" }
                }
                val previousFilter = passFilters[target]
                require(previousFilter == null || previousFilter == filter) {
                    "$key: reused pass target $target changes sampler filter"
                }
                passFilters[target] = filter
                fun conditionIds(field: String, minimum: Int): List<String> =
                    p.optJSONArray(field)?.let { values ->
                        List(values.length()) { index -> number(values.getString(index)) }.also {
                            require(it.size >= minimum) { "$key: pass $target $field requires at least $minimum IDs" }
                            require(it.distinct().size == it.size) { "$key: pass $target $field contains duplicate IDs" }
                        }
                    }.orEmpty()
                EffectPass(target, sksl, blur, p.optInt("downsample", 1).coerceIn(1, 8),
                    condition(p.optJSONObject("when")), filter,
                    conditionIds("skipIfZero", 1), conditionIds("skipIfEqual", 2),
                    conditionIds("skipIfDifferent", 2))''')
    patch(header, 'std::string target, blur, when, filter;',
          '        std::string target, blur, when;',
          '        std::string target, blur, when, filter;')
    patch(header, 'std::vector<std::string> skipIfZero, skipIfEqual, skipIfDifferent;',
          '        std::string target, blur, when, filter;',
          '        std::string target, blur, when, filter;\n        std::vector<std::string> skipIfZero, skipIfEqual, skipIfDifferent;')
    patch(cpp, 'const SkSamplingOptions nearest(SkFilterMode::kNearest);',
          """    const SkSamplingOptions linear(SkFilterMode::kLinear);
    const auto on = [&](const std::string& when, float above) { return when.empty() || Value(e, &d.defaults, when, 0, t, 0) > above; };""",
          """    const SkSamplingOptions linear(SkFilterMode::kLinear);
    const SkSamplingOptions nearest(SkFilterMode::kNearest);
    const auto on = [&](const std::string& when, float above) { return when.empty() || Value(e, &d.defaults, when, 0, t, 0) > above; };""")
    patch(cpp, 'const SkSamplingOptions& imageSampling',
          '                b.child(child.name) = image->makeShader(SkTileMode::kRepeat, SkTileMode::kRepeat, linear, &unit);',
          '                const auto filter = d.imageFilters.find(name);\n                const SkSamplingOptions& imageSampling = filter != d.imageFilters.end() && filter->second == "Nearest" ? nearest : linear;\n                b.child(child.name) = image->makeShader(SkTileMode::kRepeat, SkTileMode::kRepeat, imageSampling, &unit);')

    checks = (
        (kt, 'val filter: String = "Default"'),
        (kt, 'val skipIfZero: List<String> = emptyList()'),
        (kt, 'p.skipIfZero.takeIf { it.isNotEmpty() }?.let { "skipIfZero" to it.joinToString("|") }'),
        (kt, 'conditionIds("skipIfEqual", 2)'),
        (header, 'std::vector<std::string> skipIfZero, skipIfEqual, skipIfDifferent;'),
        (cpp, 'p.skipIfDifferent = splitPassIds(c->attr("skipIfDifferent"))'),
        (cpp, 'const auto passSkip = [&](const Pass& p)'),
        (cpp, 'if (!on(p.when, p.above) || passSkip(p))'),

        (kt, 'val inputFilter: String = "Linear"'),
        (kt, 'val imageFilters: Map<String, String> = emptyMap()'),
        (kt, 'imageFilters[name]?.let { put("filter", it) }'),
        (kt, 'filters.keys().asSequence().associateWith'),
        (header, 'std::map<std::string, std::string> imageFilters;'),
        (cpp, 'd.imageFilters[name] = mode'),
        (cpp, 'const SkSamplingOptions nearest(SkFilterMode::kNearest);'),
        (cpp, 'const SkSamplingOptions& imageSampling'),
        (kt, 'if (novaMultipass) "inputFilter" to inputFilter else null'),
        (kt, 'inputFilter = json.optString("inputFilter", "Linear")'),
        (header, 'std::string inputFilter = "Linear";'),
        (cpp, 'd.inputFilter = filter'),
        (cpp, 'if (d.inputFilter == "Nearest") sampling = &nearest;'),
        (kt, '"filter" to p.filter'),
        (cpp, 'SkFilterMode::kNearest'),
        (cpp, 'return down > 1 || forceSampling'),
        (cpp, 'std::map<std::string, std::string> bufferFilters;'),
        (cpp, 'bufferFilters.emplace(p.target, p.filter.empty() ? "Linear" : p.filter);'),
        (cpp, 'std::map<std::string, std::string> declaredFilters;'),
        (cpp, 'const std::string textureFilter = rawFilter ? rawFilter : "Linear";'),
        (cpp, 'filter->second == "Nearest"'),
        (cpp, 'bufferFilters.emplace(p.target, p.filter.empty() ? "Linear" : p.filter);'),
        (cpp, 'textureFilter != "Default" && textureFilter != "Linear"'),
        (cpp, 'inconsistent pass filter for buffer'),
        (cpp, 'run(p.shader, f, buffers, p.downsample, bufferFilters)'),
        (cpp, 'run(d.shader, f, buffers, 1, bufferFilters)'),
        (cpp, 'filter->second == "Nearest"'),
        (cpp, 'textureFilters.find(name)'),
        (header, 'std::string target, blur, when, filter;'),
        (kt, "novaMultipass = json.optBoolean"),
        (cpp, 'd.novaMultipass = root->attr("novaMultipass")'),
        (cpp, 'if (added || d.novaMultipass) {'),
        (cpp, 'if ((added || d.novaMultipass || !d.images.empty()) && !reads(*shader))'),
        (cpp, "// Nova initializes every declared intermediate buffer to the original"),
        (cpp, "d.passes.size() >= 15"),
        (cpp, "std::find(inputs.begin(), inputs.end(), name)"),
        (kt, "require(list.length() <= 15)"),
        (kt, "val passFilters = mutableMapOf<String, String>()"),
        (kt, "val declaredTargets = mutableSetOf<String>()"),
        (kt, "val reusable = novaMultipass && it in declaredTargets"),
        (kt, "reused pass target $target changes sampler filter"),
        (header, "bool novaMultipass = false;"),
    )
    for path, marker in checks:
        if marker not in path.read_text(encoding="utf-8"):
            raise SystemExit(f"AbsentMotion multipass patch verification failed: {path} missing {marker!r}")
    print(f"Patched pinned AbsentMotion multipass runtime: {root}")


if __name__ == "__main__":
    main()
