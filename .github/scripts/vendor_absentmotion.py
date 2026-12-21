#!/usr/bin/env python3
"""Vendor the real AbsentMotion Android source tree at an immutable revision.

This intentionally does not generate an Ae/egui imitation of AM. It preserves
AbsentMotion's Android Compose application, shared Kotlin UI, C++/Skia engine,
effect definitions and licence/third-party notices as a separately namespaced
source tree for the later single-APK integration step.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

REPOSITORY = "https://github.com/Comett1225/AbsentMotion.git"
TAG = "v5.5.4"
PINNED_COMMIT = "5eac10104630ba40706b825e6ff6878e0e804a61"
EXPECTED_EFFECT_IDS = 242
REQUIRED_FILES = (
    "README.md",
    "LICENSE",
    "NOTICE",
    "THIRD_PARTY_NOTICES.md",
    ".gitmodules",
    "settings.gradle.kts",
    "android/build.gradle.kts",
    "android/src/main/AndroidManifest.xml",
    "android/src/main/kotlin/app/absentmotion/MainActivity.kt",
    "shared/cpp/CMakeLists.txt",
    "shared/assets/effects/index.json",
)
REQUIRED_SUBMODULES = (
    "third_party/whisper.cpp",
    "third_party/ncnn",
    "third_party/FFamp",
)


def run(args: list[str], cwd: Path | None = None) -> str:
    completed = subprocess.run(
        args, cwd=cwd, check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    return completed.stdout.strip()


def validate_source(source: Path) -> int:
    missing = [p for p in REQUIRED_FILES if not (source / p).is_file()]
    if missing:
        raise RuntimeError("Required upstream source/notice file(s) missing: " + ", ".join(missing))

    head = run(["git", "rev-parse", "HEAD"], cwd=source)
    if head != PINNED_COMMIT:
        raise RuntimeError(f"Wrong AbsentMotion revision: expected {PINNED_COMMIT}, got {head}")

    licence = (source / "LICENSE").read_text(encoding="utf-8", errors="replace")
    notice = (source / "NOTICE").read_text(encoding="utf-8", errors="replace")
    third_party = (source / "THIRD_PARTY_NOTICES.md").read_text(
        encoding="utf-8", errors="replace"
    )
    if "Apache License" not in licence or "Version 2.0" not in licence:
        raise RuntimeError("The pinned 5.5.4 source must carry its Apache-2.0 LICENSE.")
    if "Based on AbsentMotion by the AbsentMotion authors" not in notice:
        raise RuntimeError("Upstream credit in NOTICE is missing.")
    if "Skia" not in third_party or "Compose" not in third_party:
        raise RuntimeError("The upstream third-party notice inventory is incomplete.")

    effect_ids = json.loads(
        (source / "shared/assets/effects/index.json").read_text(encoding="utf-8")
    )
    if not isinstance(effect_ids, list) or not all(isinstance(x, str) for x in effect_ids):
        raise RuntimeError("The upstream effect index is not a JSON string array.")
    if len(effect_ids) != EXPECTED_EFFECT_IDS or len(set(effect_ids)) != len(effect_ids):
        raise RuntimeError(
            f"Effect index changed: expected {EXPECTED_EFFECT_IDS} unique IDs, "
            f"got {len(effect_ids)} entries / {len(set(effect_ids))} unique."
        )
    missing_effect_definitions = [
        effect_id for effect_id in effect_ids
        if not (source / "shared/assets/effects" / f"{effect_id}.json").is_file()
    ]
    if missing_effect_definitions:
        raise RuntimeError(
            "Effect index references missing definitions: "
            + ", ".join(missing_effect_definitions[:20])
        )

    for relative in REQUIRED_SUBMODULES:
        path = source / relative
        if not path.is_dir() or not any(path.iterdir()):
            raise RuntimeError(
                f"Required upstream native dependency was not populated: {relative}. "
                "Check that recursive submodule checkout completed."
            )
    return len(effect_ids)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--destination", type=Path, default=Path("vendor/absentmotion"),
        help="destination under the Ae repository root",
    )
    parser.add_argument(
        "--verify-only", action="store_true",
        help="clone and validate without copying source into Ae",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="replace an existing destination after validation",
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

    with tempfile.TemporaryDirectory(prefix="ae-absentmotion-") as temp:
        checkout = Path(temp) / "source"
        run([
            "git", "clone", "--filter=blob:none", "--no-checkout",
            "--depth", "1", "--branch", TAG, REPOSITORY, str(checkout),
        ])
        run(["git", "checkout", "--detach", PINNED_COMMIT], cwd=checkout)
        run(["git", "submodule", "sync", "--recursive"], cwd=checkout)
        run(
            ["git", "submodule", "update", "--init", "--recursive", "--depth", "1"],
            cwd=checkout,
        )
        effect_count = validate_source(checkout)

        if options.verify_only:
            print(f"Verified AbsentMotion {TAG} at {PINNED_COMMIT}.")
            print(f"Effect index entries: {effect_count} (catalog IDs, not runtime parity).")
            print("Android Compose, C++/Skia, submodules, LICENSE, NOTICE and third-party notices are present.")
            print("No files copied; no Ae APK build was started.")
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
            + "License: Apache-2.0 (retain LICENSE and NOTICE)\n"
            + "Effect index entries: " + str(effect_count) + "\n"
            + "Android Compose UI and C++/Skia renderer retained.\n"
            + "Recursive native submodules populated from the upstream gitlinks.\n"
            + "Source vendor only; not yet integrated into the Ae APK.\n",
            encoding="utf-8",
        )
        if destination.exists():
            shutil.rmtree(destination)
        staging.replace(destination)

        print(f"Vendored AbsentMotion {TAG} at {PINNED_COMMIT}.")
        print(f"Destination: {destination.relative_to(repo_root)}")
        print(f"Effect index entries: {effect_count}.")
        print("Source only. No Gradle/Cargo build and no Ae APK packaging were run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
