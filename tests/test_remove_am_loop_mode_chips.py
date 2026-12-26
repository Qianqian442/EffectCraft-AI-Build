#!/usr/bin/env python3
"""Regression test: hide only the two AM loop-curve mode chips."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / ".github/scripts/remove_am_loop_mode_chips.py"
MARKER = "AE_AM_LOOP_MODE_CHIPS_REMOVED_V1"

FIXTURE = """@Composable
fun LoopSheet() {
    val modeLabel = stringResource(R.string.loop_mode)
    val repeatLabel = stringResource(R.string.loop_repeat)
    val pingPongLabel = stringResource(R.string.loop_ping_pong)
    var mode by remember { mutableIntStateOf(0) }

    Column {
        Text(modeLabel)
        Row(Modifier.fillMaxWidth().height(34.dp).padding(top = 4.dp), Arrangement.spacedBy(6.dp)) {
            RampChip(repeatLabel, true, mode == 0) { mode = 0 }
            RampChip(pingPongLabel, true, mode == 1) { mode = 1 }
        }
        Slider(value = loopLength, onValueChange = { loopLength = it })
    }
}
"""


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="ae-am-loop-chips-") as temp:
        root = Path(temp)
        target = root / "shared/kotlin/app/absentmotion/ui/editor/LoopSheet.kt"
        target.parent.mkdir(parents=True)
        target.write_text(FIXTURE, encoding="utf-8")
        env = os.environ.copy()
        env["ABSENTMOTION_DIR"] = str(root)

        subprocess.run([sys.executable, str(PATCH)], check=True, env=env)
        patched = target.read_text(encoding="utf-8")
        assert patched.count(MARKER) == 1
        assert "RampChip(repeatLabel" not in patched
        assert "RampChip(pingPongLabel" not in patched
        assert "val repeatLabel" not in patched
        assert "val pingPongLabel" not in patched
        assert "Text(modeLabel)" in patched
        assert "var mode by remember { mutableIntStateOf(0) }" in patched
        assert "Slider(value = loopLength" in patched

        subprocess.run([sys.executable, str(PATCH)], check=True, env=env)
        assert target.read_text(encoding="utf-8") == patched

    print("AM loop-chip regression passed: only Repeat/Ping-Pong chips are removed; all other controls remain.")


if __name__ == "__main__":
    main()
