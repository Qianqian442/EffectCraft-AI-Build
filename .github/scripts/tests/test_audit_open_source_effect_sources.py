from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "audit_open_source_effect_sources.py"
spec = importlib.util.spec_from_file_location("audit_open_source_effect_sources", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class SourceAuditTests(unittest.TestCase):
    def write(self, root: Path, rel: str, content: str) -> None:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def test_android_gpuimage_rule_families_and_licence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "LICENSE", "MIT License")
            self.write(root, "README.md", "C++ & Java library arm64-v8a")
            self.write(root, "docs/filter-rules.md", "### 1. curve — Curve\n### 2. blend — Blend\n")
            self.write(root, "library/build.gradle",
                       "usingCMakeCompile() disableVideoModule() enable16kPageSizes()")
            self.write(root, "library/src/main/jni/CMakeLists.txt", "GLESv2")
            result = module.audit_android_gpuimage_plus(root)
            self.assertEqual(result["filter_rule_families"], 2)
            self.assertEqual(result["license"], "MIT")
            self.assertIn("arm64-v8a", result["android_abis_documented"])

    def test_gpupixel_reports_documented_and_active_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "LICENSE", "Apache License")
            self.write(root, "README.md", "Android")
            self.write(root, "docs/docs/zh/reference/filter-list.md",
                       "- **ContrastFilter**: contrast\n- **FilterGroup**: group\n")
            self.write(root, "src/filter/filter.cc",
                       'factory["BeautyFaceFilter"] = Make;\n// factory["ContrastFilter"] = Make;\n')
            self.write(root, "CMakeLists.txt", "Android")
            result = module.audit_gpupixel(root)
            self.assertEqual(result["documented_filter_entries"], 2)
            self.assertEqual(result["documented_actual_filters_excluding_FilterGroup"], 1)
            self.assertEqual(result["active_factory_registrations"], 1)

    def test_gl_transitions_requires_licence_metadata_and_wgsl_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "crates/gl-transitions/Cargo.toml",
                       'license = "MIT AND BSD-2-Clause AND BSD-3-Clause"')
            self.write(root, "crates/gl-transitions/src/lib.rs",
                       "pub fn all() {} pub fn get( pub fn license( pub fn params( pub fn wgsl(")
            self.write(root, "android/README.md", "Android 13+")
            self.write(root, "transitions/CrossFade.glsl", "vec4 transition(vec2 uv) { return vec4(uv, 0.0, 1.0); }")
            result = module.audit_gl_transitions(root)
            self.assertEqual(result["glsl_transition_sources"], 1)
            self.assertTrue(result["wgsl_api"])

    def test_shader_pool_keeps_inventory_separate_from_integration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "LICENSE", "MIT License")
            self.write(root, "README.md", "2700+ OpenGL GLSL fragment shaders and 182 GLSL compute shaders")
            self.write(root, "vulkan/example.frag", "void main() {}")
            self.write(root, "compute/example.comp", "void main() {}")
            result = module.audit_shader_collection(root)
            self.assertEqual(result["license"], "MIT")
            self.assertEqual(result["files_found_by_extension"]["fragment_glsl"], 1)
            self.assertEqual(result["files_found_by_extension"]["compute_glsl"], 1)
            self.assertIn("source_pool_only", result["integration_status"])


if __name__ == "__main__":
    unittest.main()
