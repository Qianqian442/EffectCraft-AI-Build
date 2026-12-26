#!/usr/bin/env python3
"""Regression tests for the LLVM-14-compatible frei0r WASM memory export."""
from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).with_name("build_frei0r_wasm_pack.py")
SPEC = importlib.util.spec_from_file_location("build_frei0r_wasm_pack", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def exports(data: bytes) -> dict[str, tuple[int, int]]:
    offset = 8
    while offset < len(data):
        section_id = data[offset]
        offset += 1
        size, offset = MODULE.read_leb(data, offset)
        end = offset + size
        if section_id == 7:
            count, cursor = MODULE.read_leb(data, offset)
            found = {}
            for _ in range(count):
                name, cursor = MODULE.parse_name(data, cursor)
                kind = data[cursor]
                cursor += 1
                index, cursor = MODULE.read_leb(data, cursor)
                found[name] = (kind, index)
            return found
        offset = end
    raise AssertionError("export section missing")


def main() -> None:
    # Minimal valid module with one memory and one function export, but no
    # memory export (the shape produced by LLVM 14 without --export-memory).
    wasm = (
        b"\\0asm\\x01\\0\\0\\0"
        + b"\\x05\\x03\\x01\\x00\\x01"
        + b"\\x07\\x05\\x01\\x01f\\x00\\x00"
    )
    patched = MODULE.ensure_memory_export(wasm)
    assert exports(patched) == {"f": (0, 0), "memory": (2, 0)}
    assert MODULE.ensure_memory_export(patched) == patched, "memory export patch must be idempotent"
    print("LLVM 14 memory-export compatibility test passed.")


if __name__ == "__main__":
    main()
