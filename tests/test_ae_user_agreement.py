from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "add_ae_user_agreement.py"
SPEC = importlib.util.spec_from_file_location("add_ae_user_agreement", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

FIXTURE = """use super::*;

impl eframe::App for EffectcraftApp {
    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        self.draw(ui, frame);
    }
}
"""


class AeUserAgreementPatchTests(unittest.TestCase):
    def test_installs_persistent_first_run_gate(self):
        patched = MODULE.patch_source(FIXTURE)
        self.assertIn("session.config", patched)
        self.assertIn("store.write(AE_USER_AGREEMENT_KEY, \"accepted\")", patched)
        self.assertIn("effectcraft_ae_user_agreement(ui.ctx(), &self.session)", patched)
        self.assertIn("ViewportCommand::Close", patched)
        self.assertIn("Ae 用户协议", patched)
        self.assertIn("隐私政策摘要", patched)
        self.assertIn("Cloudflare Worker", patched)
        self.assertIn("数据保留期限", patched)
        self.assertIn("PBKDF2-SHA256", patched)
        self.assertIn("100,000 次迭代", patched)
        self.assertIn("210,000 次迭代", patched)
        self.assertIn("GitHub Releases", patched)
        self.assertIn("const AE_PRIVACY_POLICY_TEXT: &str", patched)
        self.assertIn("Ae 隐私政策", patched)
        self.assertIn("AE_PRIVACY_POLICY_TEXT", MODULE.HELPER)
        agreement = MODULE.HELPER.split('const AE_USER_AGREEMENT_TEXT: &str = r#"', 1)[1].split('"#;', 1)[0]
        self.assertIn("\n\n", agreement)
        self.assertNotIn(r"\n\n", agreement)

    def test_scroll_area_does_not_contain_decision_buttons(self):
        patched = MODULE.patch_source(FIXTURE)
        scroll_start = patched.index("egui::ScrollArea::vertical()")
        buttons_start = patched.index('ui.button("不同意")')
        self.assertLess(scroll_start, buttons_start)
        self.assertIn(".max_height(body_height)", patched)
        self.assertIn("(screen.height() * 0.85)", MODULE.HELPER)
        self.assertIn("ui.set_max_height((height - 24.0).max(1.0))", MODULE.HELPER)
        self.assertIn('ui.button("不同意")', patched)
        self.assertIn('ui.button("同意并继续")', patched)
        self.assertNotIn("read-to-end", patched)
        self.assertNotIn("has_read", patched)
        self.assertNotIn("请向下滚动至协议末尾", patched)

    def test_idempotent(self):
        once = MODULE.patch_source(FIXTURE)
        self.assertEqual(MODULE.patch_source(once), once)


    def test_preserves_existing_ui_body(self):
        source = """use super::*;

impl eframe::App for EffectcraftApp {
    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        if self.session.is_active() {
            self.draw(ui, frame);
        }
        self.draw(ui, frame);
    }
}
"""
        patched = MODULE.patch_source(source)
        gate = patched.index("effectcraft_ae_user_agreement(ui.ctx(), &self.session)")
        existing = patched.index("if self.session.is_active()")
        self.assertLess(gate, existing)
        self.assertIn("if self.session.is_active()", patched)
        self.assertIn("self.draw(ui, frame);", patched)

    def test_rejects_ambiguous_source(self):
        with self.assertRaises(SystemExit):
            MODULE.patch_source("impl eframe::App for EffectcraftApp {}")


if __name__ == "__main__":
    unittest.main()
