#!/usr/bin/env python3
"""Add resilient fallback Maven mirrors to the Android builder's generated settings."""
from __future__ import annotations

import argparse
from pathlib import Path

PLUGIN_OLD = """pluginManagement {{
    repositories {{
        google()
        mavenCentral()
        gradlePluginPortal()
    }}
}}"""
PLUGIN_NEW = """pluginManagement {{
    repositories {{
        // Prefer canonical repositories; mirrors are fallback-only.
        google()
        mavenCentral()
        gradlePluginPortal()
        maven {{ url = uri("https://maven.aliyun.com/repository/google") }}
        maven {{ url = uri("https://maven.aliyun.com/repository/public") }}
        maven {{ url = uri("https://maven.aliyun.com/repository/gradle-plugin") }}
        maven {{ url = uri("https://mirrors.cloud.tencent.com/nexus/repository/maven-public/") }}
    }}
}}"""

DEPENDENCY_OLD = """dependencyResolutionManagement {{
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {{
        google()
        mavenCentral()
    }}
}}"""
DEPENDENCY_NEW = """dependencyResolutionManagement {{
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {{
        // Prefer canonical repositories; mirrors are fallback-only.
        google()
        mavenCentral()
        maven {{ url = uri("https://maven.aliyun.com/repository/google") }}
        maven {{ url = uri("https://maven.aliyun.com/repository/public") }}
        maven {{ url = uri("https://mirrors.cloud.tencent.com/nexus/repository/maven-public/") }}
    }}
}}"""


def patch(path: Path) -> None:
    if not path.is_file():
        raise SystemExit(f"Android builder settings generator not found: {path}")
    source = path.read_text(encoding="utf-8")
    # The pinned builder emits settings.gradle from settings_gradle(); its repository
    # block differs from older ArtCraft revisions. Patch that generator function
    # rather than requiring one historical exact block layout.
    marker = "def settings_gradle(app):"
    if marker not in source:
        raise SystemExit("Could not locate settings_gradle(app) in android_project.py")
    before, settings_source = source.split(marker, 1)
    settings_body, separator, after = settings_source.partition("\ndef ")
    if not separator:
        raise SystemExit("Could not safely isolate settings_gradle(app).")
    if "maven.aliyun.com/repository/google" not in settings_body:
        if settings_body.count("        google()") < 2:
            raise SystemExit("Expected Google repositories in plugin and dependency blocks.")
        settings_body = settings_body.replace(
            "        google()",
            "        google()\\n        maven {{ url 'https://maven.aliyun.com/repository/google' }}",
            2,
        )
    if "maven.aliyun.com/repository/public" not in settings_body:
        if settings_body.count("        mavenCentral()") < 2:
            raise SystemExit("Expected Maven Central repositories in plugin and dependency blocks.")
        settings_body = settings_body.replace(
            "        mavenCentral()",
            "        mavenCentral()\\n        maven {{ url 'https://maven.aliyun.com/repository/public' }}",
            2,
        )
    if "mirrors.cloud.tencent.com" not in settings_body:
        settings_body = settings_body.replace(
            "        mavenCentral()",
            "        mavenCentral()\\n        maven {{ url 'https://mirrors.cloud.tencent.com/nexus/repository/maven-public/' }}",
            2,
        )
    source = before + marker + settings_body + separator + after

    # Older builder revisions used a fixed versionCode expression. Newer pinned
    # revisions already use a different scheme; only bump the known legacy form.
    version_old = "return (1 << 24) | (major << 16) | (minor << 8) | patch"
    version_new = "return ((1 << 24) | (major << 16) | (minor << 8) | patch) + 1"
    if version_old in source:
        source = source.replace(version_old, version_new, 1)
    compile(source, str(path), "exec")
    if "maven.aliyun.com/repository/google" not in source:
        raise SystemExit("Plugin repository fallback verification failed")
    if "maven.aliyun.com/repository/public" not in source:
        raise SystemExit("Dependency repository fallback verification failed")
    path.write_text(source, encoding="utf-8")
    print(f"Added canonical-first Maven repositories with Aliyun and Tencent fallbacks to {path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--generator", required=True, type=Path)
    args = parser.parse_args()
    patch(args.generator)


if __name__ == "__main__":
    main()
