#!/usr/bin/env python3
"""Smoke-test that an optional QEMU .deb without qemu-x86_64 cannot block APK assets."""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT = Path(__file__).with_name("package_windows_runtime_assets.py")
SPEC = importlib.util.spec_from_file_location("package_windows_runtime_assets", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_pe(path: Path, machine: int) -> None:
    data = bytearray(80)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 64)
    data[64:68] = b"PE\0\0"
    struct.pack_into("<H", data, 68, machine)
    path.write_bytes(data)


class OptionalQemuFallbackTest(unittest.TestCase):
    def test_deb_without_qemu_binary_is_skipped_and_required_assets_stage(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ae-qemu-fallback-test-") as tmp:
            root = Path(tmp)
            box32 = root / "box32"
            fex = root / "fex"
            qemu = root / "qemu"
            x64 = root / "x64"
            x86 = root / "x86"
            assets = root / "assets"
            for directory in (box32, fex, qemu, x64, x86):
                directory.mkdir()

            box_archive = box32 / "box64-box32-android-arm64.tar.zst"
            box_archive.write_bytes(b"box32-runtime" * 200)
            (box32 / (box_archive.name + ".sha256")).write_text(
                f"{digest(box_archive)}  {box_archive.name}\n", encoding="ascii"
            )

            fex_archive = fex / "fexcore-arm64ec.tar.zst"
            fex_archive.write_bytes(b"fexcore-runtime" * 200)
            (fex / (fex_archive.name + ".sha256")).write_text(
                f"{digest(fex_archive)}  {fex_archive.name}\n", encoding="ascii"
            )

            # The package is valid but intentionally contains no qemu-x86_64 executable.
            (qemu / "qemu-data-only.deb").write_bytes(b"fake deb payload")
            write_pe(x64 / "effectcraft-aex-host.exe", 0x8664)
            write_pe(x86 / "effectcraft-aex-host.exe", 0x014C)
            (x64 / "AEXLO-MIT-LICENSE").write_text("MIT License\n", encoding="utf-8")

            bridge = root / "WindowsCompatBridge.java"
            constants = (
                "BOX32_SHA256", "FEXCORE_ASSET_SHA256",
                "AEX_HOST_X64_SHA256", "AEX_HOST_X86_SHA256",
            )
            bridge.write_text(
                "\n".join(
                    f'private static final String {name} = "{"0" * 64}";'
                    for name in constants
                ) + "\n",
                encoding="utf-8",
            )

            argv = [
                "package_windows_runtime_assets.py",
                "--box32-dir", str(box32),
                "--fexcore-dir", str(fex),
                "--qemu-dir", str(qemu),
                "--x64-host-dir", str(x64),
                "--x86-host-dir", str(x86),
                "--assets-dir", str(assets),
                "--bridge-java", str(bridge),
            ]

            real_run = subprocess.run

            def fake_run(command, *args, **kwargs):
                if command[0] == "dpkg-deb" and command[1] == "-x":
                    unpack_root = Path(command[3])
                    (unpack_root / "usr/share/doc/qemu-data-only").mkdir(parents=True)
                    (unpack_root / "usr/share/doc/qemu-data-only/README").write_text(
                        "No executable in this optional package", encoding="utf-8"
                    )
                    return subprocess.CompletedProcess(command, 0, "", "")
                return real_run(command, *args, **kwargs)

            output = io.StringIO()
            with mock.patch.object(sys, "argv", argv), \
                 mock.patch.object(MODULE.subprocess, "run", side_effect=fake_run), \
                 contextlib.redirect_stdout(output):
                MODULE.main()

            self.assertIn("optional QEMU packages did not contain qemu-x86_64", output.getvalue())
            self.assertTrue((assets / "windows-compat/box64-box32-android-arm64.tar.zst").is_file())
            self.assertTrue((assets / "windows-compat/fexcore-arm64ec-wow64.tar.zst").is_file())
            self.assertTrue((assets / "windows-compat/aex-host-x64.exe").is_file())
            self.assertTrue((assets / "windows-compat/aex-host-x86.exe").is_file())
            self.assertFalse(
                (assets / "windows-compat/qemu-x86_64-linux-user-android-arm64.tar.zst").exists()
            )
            self.assertNotIn("QEMU_ASSET_SHA256", bridge.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
