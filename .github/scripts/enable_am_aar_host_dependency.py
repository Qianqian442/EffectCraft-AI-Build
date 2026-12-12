#!/usr/bin/env python3
"""Teach the generated Ae Android host to consume the separately-built AM AAR."""
from __future__ import annotations
import sys
from pathlib import Path

def once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)

def main() -> None:
    builder = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    path = builder / "lib" / "android_project.py"
    if not path.is_file():
        raise SystemExit(f"Android project generator not found: {path}")
    source = path.read_text(encoding="utf-8")
    source = once(
        source,
        "    compileSdk {target_sdk}\n",
        "    // AE_ABSENTMOTION_MAVEN_AAR_V1: AM library compiles with API 37.0.\n    compileSdk {max(target_sdk, 37)}\n    compileSdkMinor = 0\n",
        "host compile SDK",
    )
    source = once(
        source,
        "        minSdk {min_sdk}\n",
        "        // AE_ABSENTMOTION_MAVEN_AAR_V1: AM requires Android 13 or newer.\n        minSdk {max(min_sdk, 33)}\n",
        "host minimum SDK",
    )
    source = once(
        source,
        "        mavenCentral()\n    }}\n}}\nrootProject.name =",
        "        mavenCentral()\n        mavenLocal()\n    }}\n}}\nrootProject.name =",
        "Maven Local dependency repository",
    )
    source = once(
        source,
        "dependencies {{\n    // AndroidX pulls kotlin-stdlib",
        "dependencies {{\n    // AE_ABSENTMOTION_MAVEN_AAR_V1: package the real AM Activity, Compose UI and native renderer.\n    implementation 'app.absentmotion:absentmotion-android:5.5.4'\n    // AndroidX pulls kotlin-stdlib",
        "AM AAR runtime dependency",
    )
    if source.count("AE_ABSENTMOTION_MAVEN_AAR_V1") < 3:
        raise SystemExit("AM AAR host integration markers are incomplete")
    path.write_text(source, encoding="utf-8")
    print("Ae Gradle generation now resolves the real AbsentMotion AAR, uses compileSdk 37 and minSdk 33.")

if __name__ == "__main__":
    main()
