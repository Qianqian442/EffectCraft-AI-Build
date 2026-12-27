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


class AndroidGalleryBuilderRoutingTests(unittest.TestCase):
    def test_patches_active_build_common_and_generator_idempotently(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            lib = root / "lib"
            lib.mkdir()
            common = lib / "build-common.sh"
            generator = lib / "launcher_generator.py"
            state_anchor = "/// Open the picker allowing several files at once (imports take a list); empty on cancel or error."
            common.write_text(
                "SYNC_SAF_STATE = '''\\nbase\\n'''\\n"
                "SAF_RECIPES = {\\n    \"effectcraft\": {\\n"
                "        \"state\": SYNC_SAF_STATE + '''\\n" + state_anchor + "\\n''',\\n"
                "        \"services\": '''\\nfn dialog() {\\n            let paths = match dialog {\\n"
                "            FileDialog::Save { default, .. } => saf_save_path(&bridge, &state, &default).into_iter().collect(),\\n"
                "            };\\n}\\n''',\\n    },\\n}\\n",
                encoding="utf-8",
            )
            generator.write_text(
                "SYNC_SAF_STATE = '''\\nbase\\n'''\\n"
                "SAF_RECIPES = {\\n    \"effectcraft\": {\\n"
                "        \"state\": SYNC_SAF_STATE + '''\\n" + state_anchor + "\\n''',\\n"
                "        \"services\": '''\\nfn dialog() {\\n            let paths = match dialog {\\n"
                "            FileDialog::Save { default, .. } | FileDialog::ScriptSave { default, .. } => saf_save_path(&bridge, &state, &default).into_iter().collect(),\\n"
                "            };\\n}\\n''',\\n    },\\n}\\n"
                "egui_winit::android_activity::set_vm(android_app.vm_as_ptr());\\n"
                "egui_winit::android_activity::set_vm(android_app.vm_as_ptr());\\n",
                encoding="utf-8",
            )

            MODULE.patch_builder(root)
            first_common = common.read_text(encoding="utf-8")
            first_generator = generator.read_text(encoding="utf-8")
            for source in (first_common, first_generator):
                self.assertEqual(source.count("fn saf_video_gallery_stage_path(default: &str)"), 1)
                self.assertIn("match saf_video_gallery_stage_path(&default)", source)
                self.assertIn("effectcraft_ui_egui::android_gallery::staging_path(name)", source)
            self.assertIn("android_gallery::init_android_gallery_vm", first_generator)

            MODULE.patch_builder(root)
            self.assertEqual(first_common, common.read_text(encoding="utf-8"))
            self.assertEqual(first_generator, generator.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
