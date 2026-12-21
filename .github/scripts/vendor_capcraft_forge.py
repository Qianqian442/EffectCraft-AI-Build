#!/usr/bin/env python3
"""Fetch and verify the exact CapCraft Forge source selected for the Ae workspace port.

This script only vendors source. It never invokes Gradle, Cargo build, or the APK workflow.
Run it from the Ae repository root on the research integration branch.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

REPOSITORY = "https://github.com/android-forge/capcraft-forge.git"
TAG = "v0.0.10"
PINNED_COMMIT = "7980a5af89407a95957570f3a0262aabfb9e0f26"
EXPECTED_MANIFESTS = 293
EXPECTED_SHADERS = 244
REQUIRED_FILES = (
    "README.md",
    "LICENSE",
    "NOTICE",
    "CREDITS.md",
    "THIRD_PARTY_NOTICES.md",
    "CHANGELOG.md",
    "src/Cargo.toml",
    "src/crates/concat-effects/Cargo.toml",
    "src/crates/capcraft-android/android/app/build.gradle.kts",
    "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/home/HomeScreen.kt",
    "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/editor/EditorScreen.kt",
    "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/editor/Timeline.kt",
    "src/crates/capcraft-android/android/app/src/main/java/io/github/artcraftandroid/capcraft/ui/editor/panels/PanelHost.kt",
)


def run(args: list[str], cwd: Path | None = None) -> str:
    completed = subprocess.run(
        args, cwd=cwd, check=True, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    return completed.stdout.strip()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_source(source: Path) -> tuple[int, int]:
    for relative in REQUIRED_FILES:
        candidate = source / relative
        if not candidate.is_file():
            raise RuntimeError(f"Required source/notice file is missing: {relative}")

    head = run(["git", "rev-parse", "HEAD"], cwd=source)
    if head != PINNED_COMMIT:
        raise RuntimeError(f"Wrong source commit: expected {PINNED_COMMIT}, got {head}")

    license_text = (source / "LICENSE").read_text(encoding="utf-8", errors="replace")
    if "GNU AFFERO GENERAL PUBLIC LICENSE" not in license_text:
        raise RuntimeError("The pinned source does not contain its expected AGPL licence text.")

    manifests = list((source / "src/crates/concat-effects/packages").glob("*/effect.toml"))
    shaders = list((source / "src/crates/concat-effects/packages").glob("*/effect.wgsl"))
    if len(manifests) != EXPECTED_MANIFESTS:
        raise RuntimeError(
            f"Effect manifest count changed: expected {EXPECTED_MANIFESTS}, got {len(manifests)}"
        )
    if len(shaders) != EXPECTED_SHADERS:
        raise RuntimeError(
            f"WGSL shader count changed: expected {EXPECTED_SHADERS}, got {len(shaders)}"
        )
    return len(manifests), len(shaders)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--destination", type=Path, default=Path("vendor/capcraft-forge"),
        help="destination under the Ae repository (default: vendor/capcraft-forge)",
    )
    parser.add_argument(
        "--verify-only", action="store_true",
        help="clone and validate the pinned source without copying it into the repository",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="replace an existing destination (destructive; default is to refuse)",
    )
    options = parser.parse_args()

    repo_root = Path.cwd().resolve()
    destination = (repo_root / options.destination).resolve()
    try:
        destination.relative_to(repo_root)
    except ValueError as exc:
        raise SystemExit("Destination must remain inside the Ae repository.") from exc

    if destination == repo_root:
        raise SystemExit("Refusing to use the Ae repository root as the vendor destination.")
    if destination.exists() and not options.force and not options.verify_only:
        raise SystemExit(
            f"Destination already exists: {destination}. Review it before using --force."
        )

    with tempfile.TemporaryDirectory(prefix="ae-capcraft-forge-") as temp:
        checkout = Path(temp) / "source"
        run([
            "git", "clone", "--filter=blob:none", "--no-checkout",
            "--depth", "1", "--branch", TAG, REPOSITORY, str(checkout),
        ])
        run(["git", "checkout", "--detach", PINNED_COMMIT], cwd=checkout)
        manifests, shaders = validate_source(checkout)

        if options.verify_only:
            print(f"Verified CapCraft Forge {TAG} at {PINNED_COMMIT}")
            print(f"Effect manifests: {manifests}; WGSL shaders: {shaders}")
            print("Required AGPL, NOTICE, CREDITS and third-party notice files are present.")
            print("No files copied; no build was started.")
            return 0

        destination.parent.mkdir(parents=True, exist_ok=True)
        staging = destination.with_name(destination.name + ".staging")
        if staging.exists():
            shutil.rmtree(staging)
        shutil.copytree(
            checkout, staging,
            ignore=shutil.ignore_patterns(".git"),
            symlinks=False,
        )
        (staging / "AE_SOURCE_PIN.txt").write_text(
            "Repository: " + REPOSITORY + "\n"
            + "Tag: " + TAG + "\n"
            + "Commit: " + PINNED_COMMIT + "\n"
            + "License: AGPL-3.0-or-later\n"
            + "Effect manifests: " + str(manifests) + "\n"
            + "WGSL shaders: " + str(shaders) + "\n"
            + "LICENSE, NOTICE, CREDITS.md and THIRD_PARTY_NOTICES.md retained.\n",
            encoding="utf-8",
        )
        if destination.exists():
            shutil.rmtree(destination)
        staging.replace(destination)

        print(f"Vendored CapCraft Forge {TAG} at {PINNED_COMMIT}")
        print(f"Destination: {destination.relative_to(repo_root)}")
        print(f"Effect manifests: {manifests}; WGSL shaders: {shaders}")
        print("Source only. No Gradle/Cargo build and no APK packaging were run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
