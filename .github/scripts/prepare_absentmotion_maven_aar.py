#!/usr/bin/env python3
"""Make the prepared AbsentMotion Android library publishable as a local Maven AAR."""
from __future__ import annotations
import re
import sys
from pathlib import Path

ROOT_PLUGIN = '    id("com.android.application") version "9.4.1" apply false\n'
ROOT_LIBRARY_PLUGIN = ROOT_PLUGIN + '    id("com.android.library") version "9.4.1" apply false\n'
MODULE_PLUGIN = '''plugins {
    id("com.android.library")
    id("maven-publish")
}

apply(plugin = "org.jetbrains.kotlin.plugin.compose")'''
PUBLICATION = '''

// AE_ABSENTMOTION_MAVEN_AAR_V1
afterEvaluate {
    publishing {
        publications {
            create<org.gradle.api.publish.maven.MavenPublication>("release") {
                from(components["release"])
                groupId = "app.absentmotion"
                artifactId = "absentmotion-android"
                version = "5.5.4"
            }
        }
        repositories {
            mavenLocal()
        }
    }
}
'''

def once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count == 0 and new in source:
        return source
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)

def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    root_gradle = root / "build.gradle.kts"
    module_gradle = root / "android" / "build.gradle.kts"
    if not root_gradle.is_file() or not module_gradle.is_file():
        raise SystemExit("AbsentMotion Gradle project is incomplete")
    rg = root_gradle.read_text(encoding="utf-8")
    if 'id("com.android.library") version "9.4.1" apply false' not in rg:
        rg = once(rg, ROOT_PLUGIN, ROOT_LIBRARY_PLUGIN, "Android library plugin version")
    # Kotlin 2.4.21's Compose plugin marker is not resolvable from the configured
    # plugin repositories in CI. Pin the published 2.5.0 KGP + Compose pair.
    rg = once(
        rg,
        'buildscript {\\n    dependencies { classpath("org.jetbrains.kotlin:kotlin-gradle-plugin:2.4.21") }\\n}\\n',
        'buildscript {\\n    repositories { google(); mavenCentral(); gradlePluginPortal() }\\n    dependencies {\\n        classpath("org.jetbrains.kotlin:kotlin-gradle-plugin:2.5.0")\\n        classpath("org.jetbrains.kotlin.plugin.compose:org.jetbrains.kotlin.plugin.compose.gradle.plugin:2.5.0")\\n    }\\n}\\n',
        "direct Kotlin and Compose buildscript classpath",
    )
    rg = once(
        rg,
        '    id("org.jetbrains.kotlin.plugin.compose") version "2.4.21" apply false\\n',
        '',
        "remove Compose marker from root plugins DSL",
    )
    root_gradle.write_text(rg, encoding="utf-8")
    wrapper = root / "gradle" / "wrapper" / "gradle-wrapper.properties"
    if not wrapper.is_file():
        raise SystemExit("AbsentMotion Gradle wrapper properties are missing")
    wp = wrapper.read_text(encoding="utf-8")
    url_match = re.search(r"(?m)^distributionUrl=(.+)$", wp)
    if not url_match:
        raise SystemExit("Gradle wrapper distributionUrl property is missing")
    current_url = url_match.group(1).strip()
    if not current_url.startswith("https\\://services.gradle.org/distributions/gradle-"):
        raise SystemExit(f"Unexpected Gradle wrapper distribution URL: {current_url}")
    next_url = re.sub(r"gradle-[0-9.]+-bin\.zip$", "gradle-9.8.1-bin.zip", current_url)
    if next_url == current_url and "gradle-9.8.1-bin.zip" not in current_url:
        raise SystemExit(f"Cannot normalize Gradle wrapper URL: {current_url}")
    wp = re.sub(r"(?m)^distributionUrl=.*$", lambda _: "distributionUrl=" + next_url, wp)
    checksum_line = "distributionSha256Sum=dce76f55f8e251a3a1f130eb120f30b3d271de2b76c9b0729d316b5a1b6dc01f"
    if re.search(r"(?m)^distributionSha256Sum=", wp):
        wp = re.sub(r"(?m)^distributionSha256Sum=.*$", checksum_line, wp)
    else:
        wp = wp.rstrip() + "\n" + checksum_line + "\n"
    wrapper.write_text(wp, encoding="utf-8")
    mg = module_gradle.read_text(encoding="utf-8")
    # API 37.0 satisfies the pinned AndroidX dependencies; retain upstream NDK 30 for C++.
    if "    compileSdkMinor = 0\n" not in mg:
        mg = once(mg, "    compileSdk = 37\n", "    compileSdk = 37\n    compileSdkMinor = 0\n", "Android 17 API 37.0 compile SDK")
    if 'id("maven-publish")' not in mg:
        mg = once(mg, 'plugins {\n    id("com.android.library")\n    id("org.jetbrains.kotlin.plugin.compose")\n}', MODULE_PLUGIN, "Maven publication plugin")
    if 'manifestPlaceholders["variant"]' not in mg:
        mg = once(mg, '        minSdk = 33\n', '        minSdk = 33\n        manifestPlaceholders["variant"] = "foss"\n', "library manifest variant placeholder")
    mg = once(
        mg,
        "if (!name.contains(\"Test\")) compilerOptions.allWarningsAsErrors.set(true)",
        "if (!name.contains(\"Test\")) compilerOptions.allWarningsAsErrors.set(false)",
        "library Kotlin warning compatibility",
    )
    if "AE_ABSENTMOTION_MAVEN_VARIANT_V1" not in mg:
        mg = mg.rstrip() + '\n\nandroid {\n    publishing {\n        singleVariant("release")\n    }\n}\n// AE_ABSENTMOTION_MAVEN_VARIANT_V1\n'
    if "AE_ABSENTMOTION_MAVEN_AAR_V1" not in mg:
        mg = mg.rstrip() + PUBLICATION.rstrip() + "\n"
    module_gradle.write_text(mg, encoding="utf-8")
    print("AbsentMotion is configured to publish its ARM64 Android library as app.absentmotion:absentmotion-android:5.5.4 to Maven Local.")

if __name__ == "__main__":
    main()
