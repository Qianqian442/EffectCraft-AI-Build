#!/usr/bin/env python3
"""Add an explicit AM-home layout handoff contract for the Ae host Activity."""
from __future__ import annotations
import os
from pathlib import Path

MARKER = "AE_AM_HOME_LAYOUT_HANDOFF_V1"

def once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return source.replace(old, new, 1)

def patch_home(path: Path) -> None:
    s = path.read_text(encoding="utf-8")
    if MARKER in s:
        return
    s = once(
        s,
        "    dropEnabled: Boolean = true,\n) {",
        "    dropEnabled: Boolean = true,\n    onSwitchLayout: (String) -> Unit = {},\n) {",
        "HomeScreen layout callback",
    )
    # Keep the switcher in the native AM home, immediately below its normal top bar.
    s = once(
        s,
        "                val fill = Modifier.weight(1f)\n",
        """                // AE_AM_HOME_LAYOUT_HANDOFF_V1
                Row(
                    Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 7.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    listOf("Ae" to "Ae", "am布局" to "AM", "CapCraft" to "CapCraft").forEach { (label, layout) ->
                        val selected = layout == "AM"
                        Surface(
                            modifier = Modifier.weight(1f).height(38.dp)
                                .clip(RoundedCornerShape(11.dp))
                                .clickable(enabled = !selected) { onSwitchLayout(layout) },
                            color = if (selected) Color(0xFF7655D9) else Color(0xFF292532),
                            shape = RoundedCornerShape(11.dp),
                        ) {
                            Box(contentAlignment = Alignment.Center) {
                                Text(label, color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                            }
                        }
                    }
                    Surface(
                        modifier = Modifier.weight(1f).height(38.dp)
                            .clip(RoundedCornerShape(11.dp)),
                        color = Color(0xFF292532).copy(alpha = 0.35f),
                        shape = RoundedCornerShape(11.dp),
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Text("NV", color = Color.White.copy(alpha = 0.38f), fontSize = 13.sp)
                        }
                    }
                }
                val fill = Modifier.weight(1f)
""",
        "AM home layout switch row",
    )
    path.write_text(s, encoding="utf-8")

def patch_activity(path: Path) -> None:
    s = path.read_text(encoding="utf-8")
    if MARKER in s:
        return
    s = once(
        s,
        "class MainActivity : ComponentActivity() {\n",
        """class MainActivity : ComponentActivity() {
    // AE_AM_HOME_LAYOUT_HANDOFF_V1
    private fun switchToAeHostLayout(layout: String) {
        if (layout != "Ae" && layout != "CapCraft") return
        setResult(android.app.Activity.RESULT_OK, Intent().putExtra("ae.layout.request", layout))
        finish()
    }
""",
        "AM Activity result handoff",
    )
    s = once(
        s,
        "                                dropEnabled = projectLinkInput == null && editingTemplate == null && exportingFromList == null && !opening,\n",
        "                                dropEnabled = projectLinkInput == null && editingTemplate == null && exportingFromList == null && !opening,\n                                onSwitchLayout = ::switchToAeHostLayout,\n",
        "Android HomeScreen callback wiring",
    )
    path.write_text(s, encoding="utf-8")

def main() -> None:
    root = Path(os.environ["ABSENTMOTION_DIR"]).resolve()
    home = root / "shared/kotlin/app/absentmotion/ui/home/HomeScreen.kt"
    activity = root / "android/src/main/kotlin/app/absentmotion/MainActivity.kt"
    if not home.is_file() or not activity.is_file():
        raise SystemExit("Pinned AbsentMotion HomeScreen or Android MainActivity is missing")
    patch_home(home)
    patch_activity(activity)
    for path in (home, activity):
        source = path.read_text(encoding="utf-8")
        if MARKER not in source:
            raise SystemExit(f"Layout handoff marker missing after patch: {path}")
    if 'Text("NV"' not in home.read_text(encoding="utf-8"):
        raise SystemExit("NV disabled entry was not generated")
    print("AM native HomeScreen now exposes Ae/AM/CapCraft and a disabled NV entry.")
    print("Ae/CapCraft taps return a typed Activity result; host-side result consumption remains required.")

if __name__ == "__main__":
    main()
