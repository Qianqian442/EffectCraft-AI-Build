#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPT_DIR))
from add_community_layout_effects import expand_plugin_capacity


def fixture(existing_capacity: int) -> str:
    values = " ".join(str(index) for index in range(existing_capacity))
    return (
        f"pub const MAX_PLUGINS: usize = {existing_capacity};\n"
        "const TRAMPOLINES: [RenderFn; MAX_PLUGINS] = trampolines!(\n"
        + values
        + "\n);\n"
        "/// Flatten an instance's evaluated parameters"
    )


class PluginCapacityTests(unittest.TestCase):
    def assert_capacity(self, source: str) -> str:
        updated = expand_plugin_capacity(source)
        self.assertIn("pub const MAX_PLUGINS: usize = 10000;", updated)
        body = updated.split("const TRAMPOLINES:", 1)[1].split(");", 1)[0]
        slots = [int(value) for value in body.split("trampolines!(", 1)[1].split()]
        self.assertEqual(len(slots), 10_000)
        self.assertEqual(slots, list(range(10_000)))
        return updated

    def test_upgrades_original_64_slot_effectcraft_registry(self) -> None:
        self.assert_capacity(fixture(64))

    def test_upgrades_existing_1024_slot_registry(self) -> None:
        self.assert_capacity(fixture(1024))

    def test_capacity_expansion_is_idempotent(self) -> None:
        once = self.assert_capacity(fixture(64))
        twice = expand_plugin_capacity(once)
        self.assertEqual(once, twice)

    def test_missing_registry_fails_closed(self) -> None:
        with self.assertRaises(SystemExit):
            expand_plugin_capacity("pub const OTHER: usize = 64;")


if __name__ == "__main__":
    unittest.main()
