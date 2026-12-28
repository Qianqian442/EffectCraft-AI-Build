#!/usr/bin/env python3
"""Regression tests for the first-run Ae agreement patch."""
from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).with_name("add_user_agreement.py")
SPEC = importlib.util.spec_from_file_location("add_user_agreement", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def fixture() -> str:
    return """use super::clock::AppClock;\n\nimpl eframe::App for EffectcraftApp {
    /// Draw one UI pass through `draw`.
    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        self.draw(ui, frame);
    }
}
"""


def test_gate_precedes_editor_and_actions_stay_outside_scroll() -> None:
    patched = MODULE.patch_source(fixture())
    assert "if !ae_user_agreement_gate(self, ui.ctx())" in patched
    assert patched.index("if !ae_user_agreement_gate(self, ui.ctx())") < patched.index("self.draw(ui, frame);")
    assert 'config.read("ae-user-agreement.accepted")' in patched
    assert 'config.write("ae-user-agreement.accepted", "v1\\n")' in patched
    body = patched[patched.index("egui::ScrollArea::vertical()"):patched.index('ui.separator();\n            ui.with_layout')]
    assert "同意并继续" not in body
    assert "不同意" not in body
    assert 'ui.button("同意并继续")' in patched
    assert 'ui.button("不同意")' in patched
    assert "egui::ViewportCommand::Close" in patched
    assert "第三方组件及知识产权" in MODULE.AGREEMENT_TEXT
    assert "隐私政策" in MODULE.AGREEMENT_TEXT


def test_patch_is_idempotent() -> None:
    once = MODULE.patch_source(fixture())
    assert MODULE.patch_source(once) == once


if __name__ == "__main__":
    test_gate_precedes_editor_and_actions_stay_outside_scroll()
    test_patch_is_idempotent()
    print("Ae user agreement regression tests passed.")
