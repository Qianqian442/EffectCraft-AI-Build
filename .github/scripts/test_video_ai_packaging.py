#!/usr/bin/env python3
"""Regression tests for the AI worker packaging insertion boundary."""
from __future__ import annotations

import tempfile
from pathlib import Path

from video_ai_packaging import (
    PACKAGE_MARKER,
    WORKER_MARKER,
    patch_worker_package_boundary,
)


def test_duplicate_helper_mentions_do_not_make_boundary_ambiguous() -> None:
    fixture = """#!/usr/bin/env bash
build_native_library() { echo helper; }
# A previous build patch may reference build_native_library in comments.
# build_native_library
build_native_library
# Package and sign APK with Gradle, verify file bridge
package_and_sign_apk
"""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "build-common.sh"
        path.write_text(fixture, encoding="utf-8")

        assert patch_worker_package_boundary(path) is True
        patched = path.read_text(encoding="utf-8")
        assert patched.count(WORKER_MARKER) == 1
        package_at = patched.index(PACKAGE_MARKER)
        native_at = patched.rfind("build_native_library\n", 0, package_at)
        worker_at = patched.index(WORKER_MARKER)
        assert native_at >= 0
        assert worker_at > native_at
        assert worker_at < package_at

        # A second execution is idempotent and leaves the file byte-identical.
        assert patch_worker_package_boundary(path) is False
        assert path.read_text(encoding="utf-8") == patched


def test_unknown_packaging_boundary_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "build-common.sh"
        path.write_text(
            "echo compile\n" + PACKAGE_MARKER + "\n",
            encoding="utf-8",
        )
        try:
            patch_worker_package_boundary(path)
        except SystemExit as error:
            assert "build_native_library" in str(error)
        else:
            raise AssertionError("Expected an unfamiliar build script to fail closed")


def main() -> None:
    test_duplicate_helper_mentions_do_not_make_boundary_ambiguous()
    test_unknown_packaging_boundary_fails_closed()
    print("AI video worker packaging boundary: 2 tests passed")


if __name__ == "__main__":
    main()
