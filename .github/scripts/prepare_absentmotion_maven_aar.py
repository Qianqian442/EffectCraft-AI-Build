#!/usr/bin/env python3
"""Make the prepared AbsentMotion Android library publishable as a local Maven AAR."""
from __future__ import annotations
import sys
from pathlib import Path

ROOT_PLUGIN = '    id("com.android.application") version "9.4.1" apply false\n'
ROOT_LIBRARY_PLUGIN = ROOT_PLUGIN + '    id("com.android.library") version "9.4.1" apply false\n'
MODULE_PLUGIN = '''plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.plugin.compose")
    id("maven-publish")
}'''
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
        'classpath("org.jetbrains.kotlin:kotlin-gradle-plugin:2.4.21")',
        'classpath("org.jetbrains.kotlin:kotlin-gradle-plugin:2.5.0")',
        "Kotlin Gradle plugin version",
    )
    rg = once(
        rg,
        'id("org.jetbrains.kotlin.plugin.compose") version "2.4.21" apply false',
        'id("org.jetbrains.kotlin.plugin.compose") version "2.5.0" apply false',
        "Compose compiler plugin version",
    )
    root_gradle.write_text(rg, encoding="utf-8")
    wrapper = root / "gradle" / "wrapper" / "gradle-wrapper.properties"
    if not wrapper.is_file():
        raise SystemExit("AbsentMotion Gradle wrapper properties are missing")
    wp = wrapper.read_text(encoding="utf-8")
    wp = once(
        wp,
        "distributionUrl=https\\\\://services.gradle.org/distributions/gradle-9.8.2-bin.zip",
        "distributionUrl=https\\\\://services.gradle.org/distributions/gradle-9.8.1-bin.zip",
        "Gradle wrapper compatibility",
    )
    wp = once(
        wp,
        "distributionSha256Sum=21bd5da2de49b642904077f38c0efdc7778e92b3ed0889392dca61b97e389607",
        "distributionSha256Sum=dce76f55f8e251a3a1f130eb120f30b3d271de2b76c9b0729d316b5a1b6dc01f",
        "Gradle wrapper checksum",
    )
    wrapper.write_text(wp, encoding="utf-8")
    mg = module_gradle.read_text(encoding="utf-8")
    # Keep the library within the SDK/NDK toolchain already used by Ae's Android builder.
    mg = once(mg, "    compileSdk = 37\n", "    compileSdk = 35\n", "AbsentMotion compile SDK compatibility")
    mg = once(mg, '    ndkVersion = "30.0.16248370"\n', '    ndkVersion = "29.0.13113456"\n', "AbsentMotion NDK compatibility")
    if 'id("maven-publish")' not in mg:
        mg = once(mg, 'plugins {\n    id("com.android.library")\n    id("org.jetbrains.kotlin.plugin.compose")\n}', MODULE_PLUGIN, "Maven publication plugin")
    if 'manifestPlaceholders["variant"]' not in mg:
        mg = once(mg, '        minSdk = 33\n', '        minSdk = 33\n        manifestPlaceholders["variant"] = "foss"\n', "library manifest variant placeholder")
    if "AE_ABSENTMOTION_MAVEN_VARIANT_V1" not in mg:
        mg = mg.rstrip() + '\n\nandroid {\n    publishing {\n        singleVariant("release")\n    }\n}\n// AE_ABSENTMOTION_MAVEN_VARIANT_V1\n'
    if "AE_ABSENTMOTION_MAVEN_AAR_V1" not in mg:
        mg = mg.rstrip() + PUBLICATION + "\n"
    module_gradle.write_text(mg, encoding="utf-8")
    print("AbsentMotion is configured to publish its ARM64 Android library as app.absentmotion:absentmotion-android:5.5.4 to Maven Local.")

if __name__ == "__main__":
    main()
