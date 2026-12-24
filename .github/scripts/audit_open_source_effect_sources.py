#!/usr/bin/env python3
"""Inventory independently licensed mobile effect engines; never equate inventory with Ae integration."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path


def require_file(root: Path, rel: str, label: str) -> Path:
    path = root / rel
    if not path.is_file() or path.stat().st_size == 0:
        raise SystemExit(f"{label} is missing: {path}")
    return path


def audit_android_gpuimage_plus(root: Path) -> dict:
    license_text = require_file(root, "LICENSE", "Android-GPUImage-Plus MIT licence").read_text(encoding="utf-8", errors="replace")
    readme = require_file(root, "README.md", "Android-GPUImage-Plus README").read_text(encoding="utf-8", errors="replace")
    rules = require_file(root, "docs/filter-rules.md", "Android-GPUImage-Plus filter rule reference").read_text(encoding="utf-8", errors="replace")
    gradle = require_file(root, "library/build.gradle", "Android library Gradle file").read_text(encoding="utf-8", errors="replace")
    cmake = require_file(root, "library/src/main/jni/CMakeLists.txt", "Android CMake file").read_text(encoding="utf-8", errors="replace")
    if "MIT License" not in license_text or "arm64-v8a" not in readme:
        raise SystemExit("Android-GPUImage-Plus licence/ARM64 claims failed verification.")
    families = re.findall(r"^###\s+\d+\.\s+(.+)$", rules, re.M)
    required = ("disableVideoModule()", "enable16kPageSizes()", "usingCMakeCompile()")
    if any(token not in gradle for token in required) or "GLESv2" not in cmake:
        raise SystemExit("Android-GPUImage-Plus Android build contract changed.")
    return {
        "repository": "wysaid/android-GPUImage-plus",
        "commit": "a10ad205fc7d698e2083c9c942333cb3b3bb6b21",
        "license": "MIT",
        "source_files": sum(1 for p in (root / "library/src/main/jni/cge").rglob("*") if p.is_file()),
        "filter_rule_families": len(families),
        "filter_rule_names": [re.sub(r"\s+—.*$", "", x) for x in families],
        "android_abis_documented": ["armeabi-v7a", "arm64-v8a", "x86", "x86_64"],
        "android_native_backend": "C++ / OpenGL ES / JNI",
        "build_options_verified": ["CMake/NDK", "image-only build without FFmpeg", "4KB/16KB page-size option"],
        "integration_status": "candidate_source_audited_not_yet_adapted_to_Ae",
        "recommended_role": "primary general image/video filter backend candidate",
        "limitations": [
            "The library uses an OpenGL ES filter graph, not Ae's existing wgpu renderer.",
            "Ae parameter animation must be mapped to the filter rule/property interface.",
            "Preview and export must call the same frame adapter before any effect is counted as usable."
        ],
    }


def audit_gpupixel(root: Path) -> dict:
    license_text = require_file(root, "LICENSE", "GPUPixel Apache licence").read_text(encoding="utf-8", errors="replace")
    readme = require_file(root, "README.md", "GPUPixel README").read_text(encoding="utf-8", errors="replace")
    filter_list = require_file(root, "docs/docs/zh/reference/filter-list.md", "GPUPixel filter list").read_text(encoding="utf-8", errors="replace")
    factory = require_file(root, "src/filter/filter.cc", "GPUPixel filter factory").read_text(encoding="utf-8", errors="replace")
    cmake = require_file(root, "CMakeLists.txt", "GPUPixel CMake file").read_text(encoding="utf-8", errors="replace")
    if "Apache License" not in license_text or "Android" not in readme or "Android" not in cmake:
        raise SystemExit("GPUPixel licence/platform verification failed.")
    documented = re.findall(r"^\s*-\s+\*\*([^*]+)\*\*:", filter_list, re.M)
    active_factory = re.findall(r'^\s*factory\["([^"]+)"\]\s*=', factory, re.M)
    return {
        "repository": "pixpark/gpupixel",
        "commit": "ef552bf8ce2d0d41fa9b979bfb5c7cf79374ca88",
        "license": "Apache-2.0",
        "documented_filter_entries": len(documented),
        "documented_actual_filters_excluding_FilterGroup": sum(1 for x in documented if x != "FilterGroup"),
        "active_factory_registrations": len(active_factory),
        "active_factory_names": active_factory,
        "android_native_backend": "C++17 / OpenGL ES",
        "integration_status": "candidate_source_audited_not_yet_adapted_to_Ae",
        "recommended_role": "secondary beauty/face and image-filter candidate",
        "limitations": [
            "The upstream Chinese filter list documents more filters than its current active factory registers.",
            "Only factory-registered filters are counted as directly constructible; documented-but-unregistered entries need explicit activation and tests.",
            "Face-specific paths need their models, model licences and Android memory budgets audited independently."
        ],
    }


def audit_gl_transitions(root: Path) -> dict:
    manifest = require_file(root, "crates/gl-transitions/Cargo.toml", "GL Transitions Rust crate manifest").read_text(encoding="utf-8", errors="replace")
    lib = require_file(root, "crates/gl-transitions/src/lib.rs", "GL Transitions Rust API").read_text(encoding="utf-8", errors="replace")
    android = require_file(root, "android/README.md", "GL Transitions Android documentation").read_text(encoding="utf-8", errors="replace")
    sources = sorted((root / "transitions").glob("*.glsl"))
    if not sources or 'license = "MIT AND BSD-2-Clause AND BSD-3-Clause"' not in manifest:
        raise SystemExit("GL Transitions source inventory or per-source licence metadata missing.")
    for token in ("pub fn all()", "pub fn get(", "pub fn license(", "pub fn params(", "pub fn wgsl("):
        if token not in lib:
            raise SystemExit(f"GL Transitions API is missing: {token}")
    if "Android 13+" not in android:
        raise SystemExit("GL Transitions Android target documentation changed.")
    return {
        "repository": "gl-transitions/gl-transitions",
        "commit": "f95aa4a67716b2e05e25d480361a12d8571abdf8",
        "license": "per-transition MIT / BSD-2-Clause / BSD-3-Clause metadata",
        "glsl_transition_sources": len(sources),
        "typed_parameter_api": True,
        "wgsl_api": True,
        "android_agsl_library": True,
        "android_minimum_documented": "Android 13",
        "integration_status": "candidate_source_audited_not_yet_adapted_to_Ae",
        "recommended_role": "primary clip-to-clip transition source",
        "limitations": [
            "A two-image transition is not a single-layer EffectSpec; it needs the timeline/compositor A-B transition path.",
            "Every transition must retain its own author and licence metadata.",
            "Only WGSL variants generated and validated by the pinned upstream toolchain should enter Ae's wgpu path."
        ],
    }


def audit_gmic(root: Path) -> dict:
    readme = require_file(root, "README", "G'MIC README").read_text(encoding="utf-8", errors="replace")
    copying = require_file(root, "COPYING", "G'MIC licence declarations").read_text(encoding="utf-8", errors="replace")
    require_file(root, "src/gmic.h", "G'MIC public C++ header")
    require_file(root, "src/gmic.cpp", "G'MIC C++ implementation")
    filters_640 = bool(re.search(r"more than\s+640\s+filters", readme, re.I))
    pipelines_1000 = bool(re.search(r"more than\s+1000", readme, re.I))
    if not re.search(r"CeCILL", copying, re.I) or not filters_640 or not pipelines_1000:
        raise SystemExit("G'MIC public inventory/licence declaration changed.")
    return {
        "repository": "GreycLab/gmic",
        "commit": "ab8edd0e6abc24ff98b4da80dae0416dec274617",
        "license": "CeCILL-C and/or CeCILL-2.1; select and comply per source/build configuration",
        "documented_gui_filters_lower_bound": 640,
        "documented_algorithms_and_pipelines_lower_bound": 1000,
        "public_cpp_api": True,
        "integration_status": "candidate_only_android_ndk_build_not_yet_verified",
        "recommended_role": "large CPU/C++ image-processing candidate after licence and ARM64 build review",
        "limitations": [
            "Do not add the GUI catalogue count to the algorithms/pipelines count.",
            "CeCILL terms need a distribution/compliance decision before bundling.",
            "Desktop builds do not prove Android NDK, video-frame performance or timeline support."
        ],
    }


def audit_shader_collection(root: Path) -> dict:
    readme = require_file(root, "README.md", "GLSL collection README").read_text(encoding="utf-8", errors="replace")
    license_text = require_file(root, "LICENSE", "GLSL collection MIT licence").read_text(encoding="utf-8", errors="replace")
    if "MIT License" not in license_text or "2700" not in readme or "182" not in readme:
        raise SystemExit("Shader collection public inventory/licence declaration changed.")
    glsl = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in {".frag", ".glsl", ".fs"}]
    comp = list(root.rglob("*.comp"))
    return {
        "repository": "lostjared/shaders",
        "commit": "407b49861a3d005b4a5a6c89453fc2f1ca548c82",
        "license": "MIT",
        "advertised_fragment_shader_lower_bound": 2700,
        "advertised_compute_shader_count": 182,
        "files_found_by_extension": {"fragment_glsl": len(glsl), "compute_glsl": len(comp)},
        "integration_status": "source_pool_only_needs_interface_and_GLES_compatibility_audit",
        "recommended_role": "additional shader source pool after compatibility classification",
        "limitations": [
            "Shaders use different texture, history, audio FFT and pointer uniform contracts.",
            "Compute shaders target OpenGL 4.3 and must not be assumed to run on GLES 3 devices.",
            "The advertised source count is not the number of compilable Android/Ae effects."
        ],
    }


def main() -> None:
    roots = {
        "android_gpuimage_plus": Path(os.environ["ANDROID_GPUIMAGE_PLUS_DIR"]).resolve(),
        "gpupixel": Path(os.environ["GPUPIXEL_DIR"]).resolve(),
        "gl_transitions": Path(os.environ["GL_TRANSITIONS_DIR"]).resolve(),
        "gmic": Path(os.environ["GMIC_DIR"]).resolve(),
        "glsl_shader_collection": Path(os.environ["GLSL_SHADER_COLLECTION_DIR"]).resolve(),
    }
    output = Path(os.environ.get("OPEN_SOURCE_EFFECT_AUDIT_OUT", "open-source-effect-source-audit.json")).resolve()
    sources = {
        "android_gpuimage_plus": audit_android_gpuimage_plus(roots["android_gpuimage_plus"]),
        "gpupixel": audit_gpupixel(roots["gpupixel"]),
        "gl_transitions": audit_gl_transitions(roots["gl_transitions"]),
        "gmic": audit_gmic(roots["gmic"]),
        "glsl_shader_collection": audit_shader_collection(roots["glsl_shader_collection"]),
    }
    report = {
        "schema_version": 1,
        "generated_by": "audit_open_source_effect_sources.py",
        "policy": "No upstream effect count is an Ae-integrated effect count. Never import source-pack covers.",
        "selected_priority": ["android_gpuimage_plus", "gl_transitions"],
        "sources": sources,
        "ae_integration_counts": {
            "new_effects_integrated": 0,
            "android_preview_validated": 0,
            "android_export_validated": 0,
            "reason": "This audit verifies provenance/source interfaces only; renderer adapters and device tests are separate gates."
        },
        "cover_policy": {
            "reuse_upstream_covers": False,
            "source_cover_imported": False,
            "new_cover": "Render the actual Ae effect against the established shared reference photo after its renderer passes validation."
        }
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "selected_priority": report["selected_priority"],
        "source_counts": {
            name: {k: v for k, v in record.items()
                   if k in {"filter_rule_families", "documented_actual_filters_excluding_FilterGroup",
                            "active_factory_registrations", "glsl_transition_sources",
                            "documented_gui_filters_lower_bound", "documented_algorithms_and_pipelines_lower_bound",
                            "advertised_fragment_shader_lower_bound", "advertised_compute_shader_count"}}
            for name, record in sources.items()
        },
        "new_effects_integrated": 0,
        "upstream_covers_imported": False
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
