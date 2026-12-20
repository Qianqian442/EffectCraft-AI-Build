#!/usr/bin/env python3
"""Add the real CapCraft editor AAR to the generated Ae Android host."""
from __future__ import annotations
import sys
from pathlib import Path

MARKER = "AE_CAPCRAFT_MAVEN_AAR_V1"
ANCHOR = "    implementation 'app.absentmotion:absentmotion-android:5.5.4'\\n"
DEPENDENCY = "    implementation 'io.github.artcraftandroid:capcraft-android:0.0.10'\\n"

def main() -> None:
    builder = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    path = builder / "lib" / "android_project.py"
    if not path.is_file():
        raise SystemExit(f"Android project generator not found: {path}")
    source = path.read_text(encoding="utf-8")
    if MARKER not in source:
        if source.count(ANCHOR) != 1:
            raise SystemExit("AM Maven AAR dependency anchor is missing or ambiguous")
        source = source.replace(ANCHOR, ANCHOR + DEPENDENCY + "    # " + MARKER + ": native CapCraft editor, Compose UI and Rust engine\\n", 1)
    if source.count(MARKER) != 1 or DEPENDENCY.strip() not in source:
        raise SystemExit("CapCraft Maven AAR host integration did not apply exactly once")
    path.write_text(source, encoding="utf-8")
    print("Ae Gradle generation now resolves io.github.artcraftandroid:capcraft-android:0.0.10.")

if __name__ == "__main__":
    main()
