#!/usr/bin/env python3
"""Add the shared Ae/AM/CapCraft/NV layout switcher to CapCraft's native Home."""
from __future__ import annotations
import os
from pathlib import Path

MARKER = "AE_CAPCRAFT_HOME_LAYOUT_SWITCHER_V1"

def once(s: str, old: str, new: str, label: str) -> str:
    if new in s and old not in s:
        return s
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {n}")
    return s.replace(old, new, 1)

def patch_home(path: Path) -> None:
    s = path.read_text(encoding="utf-8")
    if MARKER in s:
        return
    s = once(
        s,
        "    open: (path: String, incoming: List<Uri>, then: String?) -> Unit,\n) {",
        "    open: (path: String, incoming: List<Uri>, then: String?) -> Unit,\n    onSwitchLayout: (String) -> Unit = {},\n) {",
        "CapCraft HomeScreen layout callback",
    )
    s = once(
        s,
        "        Column(Modifier.fillMaxSize()) {\n            Box(Modifier.weight(1f).fillMaxWidth()) {",
        """        Column(Modifier.fillMaxSize()) {
            // AE_CAPCRAFT_HOME_LAYOUT_SWITCHER_V1
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 7.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                listOf("Ae" to "Ae", "am布局" to "AM", "CapCraft" to "CapCraft").forEach { (label, layout) ->
                    val selected = layout == "CapCraft"
                    Box(
                        Modifier.weight(1f).height(38.dp).clip(RoundedCornerShape(10.dp))
                            .background(if (selected) Palette.Accent else Home.Tile)
                            .clickable(enabled = !selected) { onSwitchLayout(layout) },
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(label, style = ink(13f, FontWeight.SemiBold, if (selected) Color.White else Home.Ink))
                    }
                }
                Box(
                    Modifier.weight(1f).height(38.dp).clip(RoundedCornerShape(10.dp))
                        .background(Home.Tile.copy(alpha = 0.35f)),
                    contentAlignment = Alignment.Center,
                ) {
                    Text("NV", style = ink(13f, color = Home.Muted.copy(alpha = 0.45f)))
                }
            }
            Box(Modifier.weight(1f).fillMaxWidth()) {""",
        "CapCraft Home layout switch row",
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
    // AE_CAPCRAFT_HOME_LAYOUT_SWITCHER_V1
    private fun switchToAeHostLayout(layout: String) {
        if (layout != "Ae" && layout != "AM") return
        setResult(RESULT_OK, Intent().putExtra("ae.layout.request", layout))
        finish()
    }
""",
        "CapCraft Activity layout handoff",
    )
    s = once(
        s,
        "onSuccess = { App(shared.value, { shared.value = emptyList() }, start.value) { start.value = null } },",
        "onSuccess = { App(shared.value, { shared.value = emptyList() }, start.value, onSwitchLayout = ::switchToAeHostLayout) { start.value = null } },",
        "CapCraft App handoff callback",
    )
    s = once(
        s,
        "private fun App(shared: List<Uri>, consumeShared: () -> Unit, start: String?, consumeStart: () -> Unit) {",
        "private fun App(shared: List<Uri>, consumeShared: () -> Unit, start: String?, onSwitchLayout: (String) -> Unit = {}, consumeStart: () -> Unit) {",
        "CapCraft App callback parameter",
    )
    s = once(
        s,
        "                open = { path, incoming, then -> screen = Screen.Editor(path, incoming, then) },",
        "                open = { path, incoming, then -> screen = Screen.Editor(path, incoming, then) },\n                onSwitchLayout = onSwitchLayout,",
        "CapCraft HomeScreen callback wiring",
    )
    path.write_text(s, encoding="utf-8")

def main() -> None:
    root = Path(os.environ["CAPCRAFT_DIR"]).resolve()
    home = root / "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/home/HomeScreen.kt"
    activity = root / "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/MainActivity.kt"
    if not home.is_file() or not activity.is_file():
        raise SystemExit(f"CapCraft Forge Android sources not found under {root}")
    patch_home(home)
    patch_activity(activity)
    h, a = home.read_text(encoding="utf-8"), activity.read_text(encoding="utf-8")
    for path, source in ((home,h),(activity,a)):
        if MARKER not in source:
            raise SystemExit(f"Missing CapCraft switcher marker in {path}")
    if 'Text("NV"' not in h or 'clickable(enabled = !selected)' not in h:
        raise SystemExit("CapCraft selected/disabled layout controls are incomplete")
    if 'setResult(RESULT_OK, Intent().putExtra("ae.layout.request", layout))' not in a:
        raise SystemExit("CapCraft Activity result handoff is missing")
    print("CapCraft native Home has Ae/AM/CapCraft controls, selected CapCraft state, and disabled NV.")
    print("Ae/AM selections return a typed Activity result; the Ae host still must consume it.")

if __name__ == "__main__":
    main()
