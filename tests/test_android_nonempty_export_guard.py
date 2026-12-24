#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / ".github" / "scripts" / "add_android_gallery_export.py"
SPEC = importlib.util.spec_from_file_location("android_gallery_export", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Unable to load export integration script: {SCRIPT}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

RENDER_QUEUE_FIXTURE = """fn render() {
            match rr {
                Ok(res) if mi == 0 => r = Ok(res),
                Ok(_) => {}
                Err(e) => {
                    r = Err(e);
                    break;
                }
            }
}
"""


class NonEmptyRenderOutputGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.target = self.root / "crates" / "engine" / "src" / "render_queue.rs"
        self.target.parent.mkdir(parents=True)
        self.target.write_text(RENDER_QUEUE_FIXTURE, encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_installs_guard_and_is_idempotent(self) -> None:
        MODULE.patch_engine(self.root)
        first = self.target.read_text(encoding="utf-8")
        MODULE.patch_engine(self.root)
        second = self.target.read_text(encoding="utf-8")

        self.assertEqual(first, second)
        self.assertEqual(first.count("EFFECTCRAFT_ANDROID_NONEMPTY_RENDER_OUTPUT_GUARD_V1"), 1)
        self.assertIn("std::fs::metadata(&res.path)", first)
        self.assertIn("metadata.is_file() && metadata.len() > 0", first)
        self.assertIn("Err(error) => Err(error)", first)

    def test_rejects_changed_upstream_anchor(self) -> None:
        self.target.write_text("fn render() { /* upstream changed */ }\n", encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "expected 1 occurrence"):
            MODULE.patch_engine(self.root)

    def test_build_entrypoint_calls_guard_before_export_patches(self) -> None:
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("patch_engine(effectcraft)\n    patch_ui(effectcraft)", source)


if __name__ == "__main__":
    unittest.main()
