#!/usr/bin/env python3
"""Remove only the Repeat/Ping-Pong mode chips from the AM loop-curve sheet.

The loop feature remains available and defaults to Repeat. This does not touch
audio ping-pong controls or the loop engine/model.
"""
from pathlib import Path
import os

root = Path(os.environ.get("ABSENTMOTION_DIR", "absentmotion"))
path = root / "shared/kotlin/app/absentmotion/ui/editor/LoopSheet.kt"
source = path.read_text(encoding="utf-8")

marker = "AE_AM_LOOP_MODE_CHIPS_REMOVED_V1"
if marker in source:
    print("AM loop mode chips already removed")
    raise SystemExit(0)

decls = '''    val repeatLabel = stringResource(R.string.loop_repeat)
    val pingPongLabel = stringResource(R.string.loop_ping_pong)
'''
row = '''                    Row(Modifier.fillMaxWidth().height(34.dp).padding(top = 4.dp), Arrangement.spacedBy(6.dp)) {
                        RampChip(repeatLabel, true, mode == 0) { mode = 0 }
                        RampChip(pingPongLabel, true, mode == 1) { mode = 1 }
                    }
'''
if source.count(decls) != 1:
    raise SystemExit("Expected exactly one loop-mode label declaration block; refusing unsafe patch")
if source.count(row) != 1:
    raise SystemExit("Expected exactly one Repeat/Ping-Pong chip row; refusing unsafe patch")

source = source.replace(decls, "", 1)
source = source.replace(row, "                    // " + marker + ": loop mode selector hidden; Repeat remains the default.\\n", 1)
path.write_text(source, encoding="utf-8")
print("Removed only the Repeat/Ping-Pong chips from the loop-curve sheet; default Repeat behavior retained.")
