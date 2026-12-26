#!/usr/bin/env python3
"""Build a selected, source-vendored frei0r filter set as no-import Ae WASM plugins."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

UPSTREAM_COMMIT = "918cfe5e4f31fa142e3588682aa9b52857a1fcb1"
API_VERSION = 1
PARAM_TYPE = {"slider": "F0R_PARAM_DOUBLE", "checkbox": "F0R_PARAM_BOOL",
              "color": "F0R_PARAM_COLOR", "point": "F0R_PARAM_POSITION"}

PLUGINS = [
    {
        "source": "src/filter/brightness/brightness.c",
        "file": "ec_frei0r_brightness.wasm",
        "id": "org.effectcraft.frei0r.brightness",
        "name": "亮度",
        "description": "frei0r 亮度滤镜源码移植",
        "param": {"id": "p0", "name": "亮度", "type": "slider", "default": 0.5,
                  "min": 0.0, "max": 1.0, "decimals": 3},
    },
    {
        "source": "src/filter/invert0r/invert0r.c",
        "file": "ec_frei0r_invert0r.wasm",
        "id": "org.effectcraft.frei0r.invert0r",
        "name": "颜色反相",
        "description": "frei0r Invert0r 滤镜源码移植",
        "param": None,
    },
    {
        "source": "src/filter/posterize/posterize.c",
        "file": "ec_frei0r_posterize.wasm",
        "id": "org.effectcraft.frei0r.posterize",
        "name": "色调分离",
        "description": "frei0r 色调分离滤镜源码移植",
        "param": {"id": "p0", "name": "色阶数量", "type": "slider", "default": 5.0 / 48.0,
                  "min": 0.0, "max": 1.0, "decimals": 3},
    },
    {
        "source": "src/filter/threshold0r/threshold0r.c",
        "file": "ec_frei0r_threshold0r.wasm",
        "id": "org.effectcraft.frei0r.threshold0r",
        "name": "黑白阈值",
        "description": "frei0r 阈值滤镜源码移植",
        "param": {"id": "p0", "name": "阈值", "type": "slider", "default": 0.0,
                  "min": 0.0, "max": 1.0, "decimals": 3},
    },
    {
        "source": "src/filter/saturat0r/saturat0r.c",
        "file": "ec_frei0r_saturat0r.wasm",
        "id": "org.effectcraft.frei0r.saturat0r",
        "name": "饱和度",
        "description": "frei0r 饱和度滤镜源码移植",
        "param": {"id": "p0", "name": "饱和度", "type": "slider", "default": 0.125,
                  "min": 0.0, "max": 1.0, "decimals": 3},
    },
    {
        "source": "src/filter/contrast0r/contrast0r.c",
        "file": "ec_frei0r_contrast0r.wasm",
        "id": "org.effectcraft.frei0r.contrast0r",
        "name": "对比度",
        "description": "frei0r 对比度滤镜源码移植",
        "param": {"id": "p0", "name": "对比度", "type": "slider", "default": 0.5,
                  "min": 0.0, "max": 1.0, "decimals": 3},
    },
]


def read_leb(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while True:
        if offset >= len(data) or shift > 35:
            raise SystemExit("Malformed WebAssembly LEB128 value")
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return value, offset
        shift += 7


def parse_name(data: bytes, offset: int) -> tuple[str, int]:
    size, offset = read_leb(data, offset)
    end = offset + size
    if end > len(data):
        raise SystemExit("Malformed WebAssembly name")
    return data[offset:end].decode("utf-8"), end


def encode_leb(value: int) -> bytes:
    if value < 0:
        raise ValueError("LEB128 values must be non-negative")
    encoded = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            encoded.append(byte | 0x80)
        else:
            encoded.append(byte)
            return bytes(encoded)


def ensure_memory_export(data: bytes) -> bytes:
    """Export the module's single linear memory even with older LLVM wasm-ld."""
    if len(data) < 8 or data[:8] != b"\0asm\x01\0\0\0":
        raise SystemExit(f"Cannot add memory export to an invalid WebAssembly module: bytes={len(data)} prefix={data[:16].hex()}")
    offset = 8
    memory_found = False
    export_section = None
    while offset < len(data):
        section_start = offset
        section_id = data[offset]
        offset += 1
        section_size, payload_start = read_leb(data, offset)
        section_end = payload_start + section_size
        if section_end > len(data):
            raise SystemExit("Truncated WebAssembly section while exporting memory")
        payload = data[payload_start:section_end]
        if section_id == 5:
            count, _ = read_leb(payload, 0)
            memory_found = count > 0
        elif section_id == 7:
            count, cursor = read_leb(payload, 0)
            for _ in range(count):
                name, cursor = parse_name(payload, cursor)
                if cursor >= len(payload):
                    raise SystemExit("Malformed WebAssembly export section")
                kind = payload[cursor]
                cursor += 1
                _, cursor = read_leb(payload, cursor)
                if name == "memory" and kind == 2:
                    return data
            export_section = (section_start, section_end, payload, cursor, count)
        offset = section_end

    if not memory_found:
        raise SystemExit("WebAssembly module has no linear memory section")
    if export_section is None:
        raise SystemExit("WebAssembly module has no export section for the memory export")

    section_start, section_end, payload, entries_end, count = export_section
    # Export index zero is the sole linear memory in this single-memory module.
    memory_entry = encode_leb(6) + b"memory" + b"\x02" + encode_leb(0)
    new_payload = encode_leb(count + 1) + payload[read_leb(payload, 0)[1]:entries_end] + memory_entry
    new_section = b"\x07" + encode_leb(len(new_payload)) + new_payload
    return data[:section_start] + new_section + data[section_end:]


def validate_wasm(path: Path, effect_id: str) -> dict:
    data = path.read_bytes()
    if len(data) < 512 or data[:8] != b"\0asm\x01\0\0\0":
        raise SystemExit(f"Invalid WebAssembly module: {path}")
    if effect_id.encode("utf-8") not in data:
        raise SystemExit(f"Expected plugin ID is not embedded in {path.name}")

    imports = 0
    exports = set()
    offset = 8
    while offset < len(data):
        section_id = data[offset]
        offset += 1
        section_size, offset = read_leb(data, offset)
        end = offset + section_size
        if end > len(data):
            raise SystemExit(f"Truncated WebAssembly section in {path.name}")
        section = data[offset:end]
        if section_id == 2:
            imports, cursor = read_leb(section, 0)
            if imports:
                raise SystemExit(f"{path.name} imports {imports} host functions; sandbox modules must import nothing")
        elif section_id == 7:
            count, cursor = read_leb(section, 0)
            for _ in range(count):
                name, cursor = parse_name(section, cursor)
                if cursor >= len(section):
                    raise SystemExit(f"Malformed export table in {path.name}")
                kind = section[cursor]
                cursor += 1
                _, cursor = read_leb(section, cursor)
                exports.add((name, kind))
        offset = end

    required = {"memory", "ec_api_version", "ec_manifest_ptr", "ec_manifest_len", "ec_alloc", "ec_render"}
    missing = required.difference(name for name, _ in exports)
    if missing:
        raise SystemExit(f"{path.name} missing required exports: {sorted(missing)}")
    if ("memory", 2) not in exports:
        raise SystemExit(f"{path.name} does not export linear memory")
    return {"id": effect_id, "file": path.name, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "api": API_VERSION,
            "imports": imports}


def c_string(value: str) -> str:
    # JSON string quoting is valid for this restricted UTF-8 C string literal.
    return json.dumps(value, ensure_ascii=False)


def build_one(clang: str, root: Path, source_root: Path, output: Path, item: dict) -> dict:
    source = source_root / item["source"]
    if not source.is_file():
        raise SystemExit(f"Missing pinned frei0r source: {source}")
    params = [item["param"]] if item["param"] else []
    types = [PARAM_TYPE[p["type"]] for p in params]
    manifest = {
        "api": API_VERSION,
        "id": item["id"],
        "name": item["name"],
        "category": "电脑视频插件",
        "version": "frei0r-1.2",
        "author": "frei0r 开源项目",
        "description": item["description"],
        "params": params,
    }
    manifest_text = json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))
    config = (
        "#ifndef EC_PLUGIN_CONFIG_H\n#define EC_PLUGIN_CONFIG_H\n"
        f"#define EC_PLUGIN_MANIFEST {c_string(manifest_text)}\n"
        f"#define EC_PARAM_COUNT {len(params)}\n"
        f"#define EC_EXPECTED_PARAM_TYPES {{{', '.join(types) if types else '0'}}}\n"
        "#endif\n"
    )

    with tempfile.TemporaryDirectory(prefix="ae-frei0r-") as temp:
        temp_dir = Path(temp)
        config_file = temp_dir / "ec_plugin_config.h"
        config_file.write_text(config, encoding="utf-8")
        target = output / item["file"]
        command = [
            clang,
            "--target=wasm32-unknown-unknown",
            f"--ld-path={os.environ['AE_WASM_LD_RESOLVED']}",
            "-O2",
            "-nostdlib",
            "-nostdinc",
            "-ffreestanding",
            "-fno-builtin",
            "-fno-stack-protector",
            "-fno-unwind-tables",
            "-fno-asynchronous-unwind-tables",
            "-fvisibility=hidden",
            "-finput-charset=UTF-8",
            "-I", str(source_root / "wasm-libc" / "include"),
            "-I", str(source_root / "include"),
            "-I", str(temp_dir),
            str(source_root / "adapter" / "ae_frei0r_wasm_adapter.c"),
            str(source),
            "-Wl,--no-entry",
            "-Wl,--export=ec_api_version",
            "-Wl,--export=ec_manifest_ptr",
            "-Wl,--export=ec_manifest_len",
            "-Wl,--export=ec_alloc",
            "-Wl,--export=ec_render",
            "-Wl,--initial-memory=67108864",
            "-Wl,--max-memory=1073741824",
            "-Wl,--strip-all",
            "-o", str(target),
        ]
        print("Building frei0r source:", item["id"])
        subprocess.run(command, check=True)

    target.write_bytes(ensure_memory_export(target.read_bytes()))
    record = validate_wasm(target, item["id"])
    record["name"] = item["name"]
    record["source"] = f"dyne/frei0r@{UPSTREAM_COMMIT}:{item['source']}"
    return record


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    source_root = Path(os.environ.get("FREI0R_SOURCE_DIR", root / "vendor" / "frei0r")).resolve()
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    output = effectcraft / "assets" / "frei0r"
    output.mkdir(parents=True, exist_ok=True)
    clang = os.environ.get("WASM_CLANG") or shutil.which("clang")
    wasm_ld = os.environ.get("WASM_LD") or shutil.which("wasm-ld")
    if not clang:
        raise SystemExit("clang is required to build frei0r source plugins for wasm32-unknown-unknown")
    if not wasm_ld:
        raise SystemExit("wasm-ld (LLVM lld) is required; install the lld package")

    os.environ["AE_WASM_LD_RESOLVED"] = str(wasm_ld)
    records = [build_one(clang, root, source_root, output, item) for item in PLUGINS]
    bundle = {
        "name": "frei0r 桌面视频插件兼容包",
        "version": "1.0.0",
        "format": "EffectCraft API v1 WebAssembly",
        "upstream": "https://github.com/dyne/frei0r",
        "upstream_commit": UPSTREAM_COMMIT,
        "upstream_license": "GPL-2.0-or-later",
        "source_ported": True,
        "desktop_plugin_compatibility": True,
        "effects": records,
    }
    (output / "bundle.json").write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    license_source = source_root / "COPYING"
    if not license_source.is_file():
        raise SystemExit("Upstream frei0r COPYING license file is missing")
    shutil.copyfile(license_source, output / "GPL-2.0.txt")
    source_archive = output / "GPL-2.0-source.tar.gz"
    with tarfile.open(source_archive, "w:gz") as archive_file:
        archive_file.add(source_root, arcname="frei0r")
    with tarfile.open(source_archive, "r:gz") as archive_file:
        required_sources = {
            "frei0r/COPYING",
            "frei0r/UPSTREAM.md",
            "frei0r/adapter/ae_frei0r_wasm_adapter.c",
            *(f"frei0r/{item['source']}" for item in PLUGINS),
        }
        missing_sources = required_sources.difference(archive_file.getnames())
        if missing_sources:
            raise SystemExit("GPL source archive is incomplete: " + "; ".join(sorted(missing_sources)))
    print(f"Built {len(records)} frei0r desktop-plugin compatibility modules from pinned C sources.")
    print("Every module has zero host imports and the EffectCraft API-v1 exports.")


if __name__ == "__main__":
    main()
