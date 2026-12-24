#!/usr/bin/env python3
"""Regression tests for the pinned ArtCraft GPU SphereLit CPU fallback overlay."""
from __future__ import annotations
import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / ".github/scripts/integrate_trapcode_particular.py"
SPEC = importlib.util.spec_from_file_location("integrate_trapcode_particular", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ParticularGpuFallbackTests(unittest.TestCase):
    def make_root(self, source: str) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        path = root / "crates/gpu/src/fx_sim.rs"
        path.parent.mkdir(parents=True)
        path.write_text(source, encoding="utf-8")
        return root

    def test_inserts_cpu_fallback_for_pinned_legacy_gpu_shader(self):
        root = self.make_root("""match shape {
            Shape::Sphere => (2.0, 0.0, 0.0),
            Shape::Faded => (3.0, 0.0, 0.0),
        }
""")
        result = MODULE.ensure_sphere_lit_gpu_cpu_fallback(root)
        self.assertIn(MODULE.SPHERE_LIT_GPU_FALLBACK_MARKER, result)
        self.assertIn(MODULE.SPHERE_LIT_GPU_FALLBACK_ARM, result)
        self.assertEqual(result.count(MODULE.SPHERE_LIT_GPU_FALLBACK_ARM), 1)

    def test_is_idempotent(self):
        root = self.make_root("""match shape {
            Shape::Sphere => (2.0, 0.0, 0.0),
        }
""")
        first = MODULE.ensure_sphere_lit_gpu_cpu_fallback(root)
        self.assertEqual(first, MODULE.ensure_sphere_lit_gpu_cpu_fallback(root))

    def test_marks_existing_cpu_fallback_without_duplicating_it(self):
        root = self.make_root("""match shape {
            Shape::Sphere => (2.0, 0.0, 0.0),
            Shape::SphereLit { .. } => return None,
        }
""")
        result = MODULE.ensure_sphere_lit_gpu_cpu_fallback(root)
        self.assertEqual(result.count(MODULE.SPHERE_LIT_GPU_FALLBACK_ARM), 1)
        self.assertEqual(result.count(MODULE.SPHERE_LIT_GPU_FALLBACK_MARKER), 1)

    def test_rejects_unrecognized_sphere_lit_implementation(self):
        root = self.make_root("""match shape {
            Shape::Sphere => (2.0, 0.0, 0.0),
            Shape::SphereLit { direction, intensity } => shade_sphere(direction, intensity),
        }
""")
        with self.assertRaises(SystemExit):
            MODULE.ensure_sphere_lit_gpu_cpu_fallback(root)

    def test_rejects_changed_sphere_anchor(self):
        root = self.make_root("match shape { Shape::Disc => (1.0, 0.0, 0.0), }")
        with self.assertRaises(SystemExit):
            MODULE.ensure_sphere_lit_gpu_cpu_fallback(root)


if __name__ == "__main__":
    unittest.main()
