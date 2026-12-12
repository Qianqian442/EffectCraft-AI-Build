#!/usr/bin/env python3
"""Add resilient fallback Maven mirrors to the Android builder's generated settings."""
from __future__ import annotations

import argparse
import re
from pathlib import Path

PLUGIN_MIRRORS = (
    "https://maven.aliyun.com/repository/google",
    "https://maven.aliyun.com/repository/public",
    "https://maven.aliyun.com/repository/gradle-plugin",
    "https://mirrors.cloud.tencent.com/nexus/repository/maven-public/",
)
DEPENDENCY_MIRRORS = (
    "https://maven.aliyun.com/repository/google",
    "https://maven.aliyun.com/repository/public",
    "https://mirrors.cloud.tencent.com/nexus/repository/maven-public/",
)

# These anchors intentionally match the escaped Gradle braces in the builder's
# Python f-string. The repository body is captured independently so earlier
# integration patches (notably mavenLocal() for the AM AAR) are preserved.
PLUGIN_BLOCK = re.compile(
    r"(?P<prefix>pluginManagement \\{\\{\\n[ \\t]*repositories \\{\\{\\n)"
    r"(?P<body>.*?)"
    r"(?P<suffix>^[ \\t]*\\}\\})",
    re.MULTILINE | re.DOTALL,
)
DEPENDENCY_BLOCK = re.compile(
    r"(?P<prefix>dependencyResolutionManagement \\{\\{\\n"
    r"[ \\t]*repositoriesMode\\.set\\(RepositoriesMode\\.FAIL_ON_PROJECT_REPOS\\)\\n"
    r"[ \\t]*repositories \\{\\{\\n)"
    r"(?P<body>.*?)"
    r"(?P<suffix>^[ \\t]*\\}\\})",
    re.MULTILINE | re.DOTALL,
)

VERSION_CODE_OLD = (
    "return (2 << 24) | (major << 16) | (minor << 8) | (patch + rev)",
    "return (1 << 24) | (major << 16) | (minor << 8) | patch",
)
VERSION_CODE_MARKER = "AE_INPLACE_UPDATE_VERSION_CODE_V1"


def _ensure_mirrors(source: str, pattern: re.Pattern[str], mirrors: tuple[str, ...], label: str) -> str:
    matches = list(pattern.finditer(source))
    if len(matches) != 1:
        raise SystemExit(f"Expected exactly one {label} repository block in android_project.py; found {len(matches)}")

    match = matches[0]
    body = match.group("body")
    missing = [url for url in mirrors if url not in body]
    if not missing:
        return source

    # Keep existing canonical repositories and mavenLocal() in place. Mirrors
    # are appended after them so normal public Maven resolution remains first.
    updated_body = body
    if updated_body and not updated_body.endswith("\n"):
        updated_body += "\n"
    for url in missing:
        updated_body += f'        maven {{{{ url = uri("{url}") }}}}\n'

    replacement = match.group("prefix") + updated_body + match.group("suffix")
    return source[:match.start()] + replacement + source[match.end():]


def _bump_version_code(source: str) -> str:
    if VERSION_CODE_MARKER in source:
        if not re.search(r"(?m)^\\s*return \\(.*\\) \\+ 1\\s+# " + VERSION_CODE_MARKER + r"\\s*$", source):
            raise SystemExit("The Android versionCode update marker exists but its expression is not the expected +1 form.")
        return source

    found = [line for line in VERSION_CODE_OLD if line in source]
    if len(found) != 1:
        raise SystemExit("Could not identify exactly one supported Android versionCode expression in android_project.py.")
    old_line = found[0]
    expression = old_line[len("return "):]
    new_line = f"return ({expression}) + 1  # {VERSION_CODE_MARKER}"
    return source.replace(old_line, new_line, 1)


def patch(path: Path) -> None:
    if not path.is_file():
        raise SystemExit(f"Android builder settings generator not found: {path}")

    source = path.read_text(encoding="utf-8")
    source = _ensure_mirrors(source, PLUGIN_BLOCK, PLUGIN_MIRRORS, "pluginManagement")
    source = _ensure_mirrors(source, DEPENDENCY_BLOCK, DEPENDENCY_MIRRORS, "dependencyResolutionManagement")
    source = _bump_version_code(source)

    compile(source, str(path), "exec")
    for url in (*PLUGIN_MIRRORS, *DEPENDENCY_MIRRORS):
        if url not in source:
            raise SystemExit(f"Maven fallback repository verification failed: {url}")
    if VERSION_CODE_MARKER not in source:
        raise SystemExit("The Android versionCode update marker is missing after patching.")

    path.write_text(source, encoding="utf-8")
    print(f"Added canonical-first Maven repositories and a monotonic update versionCode to {path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--generator", required=True, type=Path)
    args = parser.parse_args()
    patch(args.generator)


if __name__ == "__main__":
    main()
