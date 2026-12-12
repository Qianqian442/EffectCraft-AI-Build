#!/usr/bin/env python3
"""Build the clean-room GPUImage-compatible mobile WASM filter pack."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

UPSTREAM_REPOSITORY = "BradLarson/GPUImage"
UPSTREAM_COMMIT = "167b0389bc6e9dc4bb0121550f91d8d5d6412c53"
CACHE_OLD = 'const BUILTIN_EFFECTS_VERSION: &str = "5.5.0";'
CACHE_NEW = 'const BUILTIN_EFFECTS_VERSION: &str = "5.6.0";'
MARKER = "EFFECTCRAFT_ANDROID_GPUIMAGE_COMPAT_PACK_V1"
ANCHOR = '            ("ec_sapphire_textureflux.wasm", include_bytes!("../../../assets/sapphire-compat/ec_sapphire_textureflux.wasm")),\n'
WIDTH = {"slider": 1, "angle": 1, "checkbox": 1, "popup": 1, "point": 2, "color": 4}


def parse_modules(source: str) -> list[tuple[str, dict]]:
    found: list[tuple[str, dict]] = []
    pattern = re.compile(
        r'#\[cfg\(gpuimage_([a-z0-9_]+)\)\]\s*const MANIFEST: &str = r#"(.*?)"#;',
        re.S,
    )
    for match in pattern.finditer(source):
        name = match.group(1)
        manifest = json.loads(match.group(2))
        if manifest.get("api") != 1 or not str(manifest.get("id", "")).startswith("org.gpuimage."):
            raise SystemExit(f"GPUImage API/ID is invalid: {name}")
        found.append((name, manifest))
    if len(found) != 34:
        raise SystemExit(f"Expected 34 implemented GPUImage-compatible effects, found {len(found)}")
    if len({m["id"] for _, m in found}) != len(found):
        raise SystemExit("Duplicate GPUImage effect IDs")
    return found


def validate_manifest(name: str, manifest: dict, expected_flat: int) -> None:
    labels = [manifest.get("name"), manifest.get("category"), manifest.get("description"), manifest.get("author")]
    params = manifest.get("params")
    if not isinstance(params, list) or not params:
        raise SystemExit(f"{name}: effect has no parameters")
    ids: list[str] = []
    names: list[str] = []
    flat = 0
    for item in params:
        labels.append(item.get("name"))
        labels.extend(item.get("options", []))
        ids.append(item.get("id"))
        names.append(item.get("name"))
        kind = item.get("type")
        if kind not in WIDTH:
            raise SystemExit(f"{name}: unsupported parameter type {kind}")
        flat += WIDTH[kind]
        if kind == "slider":
            lo, hi, default = item.get("min"), item.get("max"), item.get("default")
            if not all(isinstance(v, (int, float)) for v in (lo, hi, default)) or lo > hi or not lo <= default <= hi:
                raise SystemExit(f"{name}: invalid slider range for {item.get('id')}")
        if kind == "popup":
            options, default = item.get("options"), item.get("default")
            if not isinstance(options, list) or len(options) < 2 or not isinstance(default, int) or not 0 <= default < len(options):
                raise SystemExit(f"{name}: invalid popup options for {item.get('id')}")
    if len(ids) != len(set(ids)) or len(names) != len(set(names)):
        raise SystemExit(f"{name}: duplicate parameter IDs or display names")
    if flat != expected_flat:
        raise SystemExit(f"{name}: renderer expects {expected_flat} values, manifest flattens to {flat}")
    if any(not isinstance(value, str) or not value.strip() or re.search(r"[A-Za-z]", value) for value in labels):
        raise SystemExit(f"{name}: an effect or control label is not fully localized")


def main() -> None:
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    artcraft = Path(os.environ["ARTCRAFT_DIR"]).resolve()
    upstream = Path(os.environ["GPUIMAGE_DIR"]).resolve()
    rust_source = Path(__file__).with_name("gpuimage_compat_effects_pack.rs")
    if not effectcraft.is_dir() or not artcraft.is_dir() or not upstream.is_dir() or not rust_source.is_file():
        raise SystemExit("EFFECTCRAFT_DIR, ARTCRAFT_DIR, GPUIMAGE_DIR and the Rust compatibility source are required")

    license_path = upstream / "License.txt"
    readme_path = upstream / "README.md"
    if not license_path.is_file() or not readme_path.is_file():
        raise SystemExit("Pinned GPUImage source is missing its BSD license or README")
    license_text = license_path.read_text(encoding="utf-8")
    readme = readme_path.read_text(encoding="utf-8")
    if "Redistribution and use in source and binary forms" not in license_text or "125 built-in filters" not in readme:
        raise SystemExit("Pinned GPUImage source/license inventory does not match the reviewed release")

    source = rust_source.read_text(encoding="utf-8")
    modules = parse_modules(source)
    block = re.search(r"let needed=\{([\s\S]*?)\n    \};", source)
    if not block:
        raise SystemExit("Could not locate the GPUImage renderer parameter contract")
    expected = {name: int(count) for name, count in re.findall(
        r"#\[cfg\(gpuimage_([a-z0-9_]+)\)\]\s*\{(\d+)\}", block.group(1)
    )}
    if set(expected) != {name for name, _ in modules}:
        raise SystemExit("GPUImage manifest set does not match the renderer dispatch/parameter table")

    rustc = os.environ.get("RUSTC", "rustc")
    for name, manifest in modules:
        validate_manifest(name, manifest, expected[name])
        test_bin = Path(os.environ["RUNNER_TEMP"]) / f"test_gpuimage_{name}"
        subprocess.run(
            [rustc, "--edition=2024", "--test", "--cfg", f"gpuimage_{name}", str(rust_source), "-o", str(test_bin)],
            check=True,
        )
        subprocess.run([str(test_bin), "--nocapture"], check=True)

    output = effectcraft / "assets" / "gpuimage-compat"
    output.mkdir(parents=True, exist_ok=True)
    records = []
    for name, manifest in modules:
        target = output / f"ec_gpuimage_{name}.wasm"
        command = [
            rustc, "--edition=2024", "--target=wasm32-unknown-unknown",
            "--crate-type=cdylib", "-C", "opt-level=3", "-C", "panic=abort",
            "--cfg", f"gpuimage_{name}", str(rust_source), "-o", str(target),
        ]
        subprocess.run(command, check=True)
        blob = target.read_bytes()
        if len(blob) < 1024 or blob[:8] != b"\x00asm\x01\x00\x00\x00":
            raise SystemExit(f"Invalid WebAssembly module: {target.name}")
        if manifest["id"].encode() not in blob:
            raise SystemExit(f"Missing API-v1 manifest ID: {target.name}")
        for symbol in (b"ec_api_version", b"ec_manifest_ptr", b"ec_manifest_len", b"ec_alloc", b"ec_render"):
            if symbol not in blob:
                raise SystemExit(f"Missing API-v1 symbol {symbol.decode()} in {target.name}")
        records.append({
            "id": manifest["id"], "name": manifest["name"], "category": manifest["category"],
            "file": target.name, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(),
            "parameter_count": len(manifest["params"]), "api": 1,
        })

    (output / "LICENSE").write_text(license_text, encoding="utf-8")
    (output / "UPSTREAM_README.md").write_text(readme, encoding="utf-8")
    catalog = {
        "name": "GPUImage 兼容移动滤镜",
        "upstream": f"https://github.com/{UPSTREAM_REPOSITORY}",
        "upstream_commit": UPSTREAM_COMMIT,
        "upstream_license": "BSD-3-Clause",
        "upstream_filter_count": 125,
        "ported_compatibility_count": len(records),
        "remaining_upstream_filter_count": 125 - len(records),
        "implementation": "independent Rust renderers using the same publicly documented filter behaviours; not the original Objective-C/OpenGL binaries",
        "format": "EffectCraft API-v1 WASM",
        "effects": records,
    }
    (output / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "SOURCE.txt").write_text(
        f"{UPSTREAM_REPOSITORY}\n{UPSTREAM_COMMIT}\n"
        "The bundled WASM renderers are independent mobile compatibility implementations. "
        "They do not contain the upstream Objective-C framework or its binaries.\n",
        encoding="utf-8",
    )

    builder_path = artcraft / "lib" / "build-common.sh"
    builder = builder_path.read_text(encoding="utf-8")
    if CACHE_OLD not in builder and CACHE_NEW not in builder:
        raise SystemExit("Android built-in effect cache must be 5.5.0 before GPUImage pack integration")
    if MARKER not in builder:
        if builder.count(ANCHOR) != 1:
            raise SystemExit("Cannot uniquely locate the Android built-in module array")
        entries = "".join(
            f'            ("ec_gpuimage_{name}.wasm", include_bytes!("../../../assets/gpuimage-compat/ec_gpuimage_{name}.wasm")),\n'
            for name, _ in modules
        )
        builder = builder.replace(ANCHOR, entries + ANCHOR, 1)
        builder = builder.replace(CACHE_OLD, CACHE_NEW, 1)
        license_install = '''        // EFFECTCRAFT_ANDROID_GPUIMAGE_COMPAT_PACK_V1
        if let Err(error) = std::fs::write(
            plugins_dir.join("GPUImage-BSD-LICENSE.txt"),
            include_str!("../../../assets/gpuimage-compat/LICENSE"),
        ) {
            log::warn!("Could not install GPUImage license: {error}");
        }
        if let Err(error) = std::fs::write(
            plugins_dir.join("GPUImage-COMPAT-CATALOG.json"),
            include_str!("../../../assets/gpuimage-compat/catalog.json"),
        ) {
            log::warn!("Could not install GPUImage compatibility catalog: {error}");
        }
'''
        scan_anchor = '        log::info!("EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V1: scanning {}", plugins_dir.display());'
        if builder.count(scan_anchor) != 1:
            raise SystemExit("Cannot locate the Android startup plug-in scan")
        builder = builder.replace(scan_anchor, license_install + scan_anchor, 1)
        builder_path.write_text(builder, encoding="utf-8")
    else:
        missing = [
            f'include_bytes!("../../../assets/gpuimage-compat/ec_gpuimage_{name}.wasm")'
            for name, _ in modules
            if f'include_bytes!("../../../assets/gpuimage-compat/ec_gpuimage_{name}.wasm")' not in builder
        ]
        if CACHE_NEW not in builder or missing:
            raise SystemExit("GPUImage pack marker exists but cache version or module list is incomplete: " + "; ".join(missing))
    print(f"Compiled and registered {len(records)} independently implemented GPUImage-compatible filters.")
    print("The effect-browser registry receives real WASM renderers, not label-only placeholders.")
    print(f"Upstream documents 125 built-in filters; {125 - len(records)} are not yet represented in this pack.")


if __name__ == "__main__":
    main()
