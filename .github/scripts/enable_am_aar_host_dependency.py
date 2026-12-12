#!/usr/bin/env python3
"""Teach the generated Ae Android host to consume the separately-built AM AAR."""
from __future__ import annotations
import sys
import re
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
        'GRADLE_PLUGIN_VERSION = "8.7.3"\\n',
        'GRADLE_PLUGIN_VERSION = "9.4.1"\\n',
        "host Android Gradle Plugin",
    )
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
    wrapper_path = builder / "templates" / "gradle" / "gradle" / "wrapper" / "gradle-wrapper.properties"
    if not wrapper_path.is_file():
        raise SystemExit(f"Gradle wrapper template not found: {wrapper_path}")
    wrapper = wrapper_path.read_text(encoding="utf-8")
    url_match = re.search(r"(?m)^distributionUrl=(.+)$", wrapper)
    if not url_match:
        raise SystemExit("Host Gradle wrapper distributionUrl property is missing")
    current_url = url_match.group(1).strip()
    if not current_url.startswith("https\\\\://services.gradle.org/distributions/gradle-"):
        raise SystemExit(f"Unexpected host Gradle wrapper URL: {current_url}")
    next_url = re.sub(r"gradle-[0-9.]+-bin\\.zip$", "gradle-9.8.1-bin.zip", current_url)
    if not next_url.endswith("gradle-9.8.1-bin.zip"):
        raise SystemExit(f"Cannot normalize host Gradle wrapper URL: {current_url}")
    wrapper = re.sub(r"(?m)^distributionUrl=.*$", lambda _: "distributionUrl=" + next_url, wrapper)
    checksum_line = "distributionSha256Sum=dce76f55f8e251a3a1f130eb120f30b3d271de2b76c9b0729d316b5a1b6dc01f"
    if re.search(r"(?m)^distributionSha256Sum=", wrapper):
        wrapper = re.sub(r"(?m)^distributionSha256Sum=.*$", checksum_line, wrapper)
    else:
        wrapper = re.sub(r"(?m)^distributionUrl=.*$", lambda match: match.group(0) + "\\n" + checksum_line, wrapper)
    wrapper_path.write_text(wrapper, encoding="utf-8")
    print("Ae Gradle generation now resolves the real AbsentMotion AAR, uses compileSdk 37 and minSdk 33.")

if __name__ == "__main__":
    main()
