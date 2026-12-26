#!/usr/bin/env python3
"""Bundle the prebuilt MIT-licensed CraftPlugins API-v1 WASM effects without changing native effects."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

UPSTREAM_COMMIT = "c50a4b51e58dbfac3aa0a9cfd945d023aeb011e6"
MARKER = "EFFECTCRAFT_ANDROID_CRAFTPLUGINS_BUNDLE_V1"

MODULES = (
    ("craft_glow.wasm", "org.craftplugins.glow"),
    ("craft_chromatic.wasm", "org.craftplugins.chromatic"),
    ("craft_camera_shake.wasm", "org.craftplugins.shake"),
    ("craft_displacer.wasm", "org.craftplugins.displacer"),
    ("craft_halftone_dither.wasm", "org.craftplugins.halftone"),
    ("craft_vhs_glitch.wasm", "org.craftplugins.vhs"),
    ("craft_pixel_sort.wasm", "org.craftplugins.pixelsort"),
    ("craft_anamorphic_flare.wasm", "org.craftplugins.anamorphic"),
    ("craft_motion_blur_curves.wasm", "org.craftplugins.motionblurcurves"),
    ("craft_reveal.wasm", "org.craftplugins.reveal"),
)

EXPORTED_SYMBOLS = (
    b"ec_api_version",
    b"ec_manifest_ptr",
    b"ec_manifest_len",
    b"ec_alloc",
    b"ec_render",
)

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    effectcraft = Path(os.environ.get("EFFECTCRAFT_DIR", "")).resolve()
    artcraft = Path(os.environ.get("ARTCRAFT_DIR", "")).resolve()
    upstream = Path(os.environ.get("CRAFT_PLUGINS_DIR", "")).resolve()
    if not effectcraft.is_dir() or not artcraft.is_dir() or not upstream.is_dir():
        raise SystemExit("EFFECTCRAFT_DIR, ARTCRAFT_DIR and CRAFT_PLUGINS_DIR must all exist")

    readme = (upstream / "README.md").read_text(encoding="utf-8")
    license_source = upstream / "LICENSE"
    if "API-v1" not in readme or "MIT License" not in license_source.read_text(encoding="utf-8"):
        raise SystemExit("The pinned CraftPlugins source does not match the expected API-v1/MIT project")

    dist = upstream / "dist"
    output = effectcraft / "assets" / "craft-plugins"
    output.mkdir(parents=True, exist_ok=True)

    records: list[tuple[str, str, int, str]] = []
    for filename, effect_id in MODULES:
        source = dist / filename
        if not source.is_file():
            raise SystemExit(f"Missing prebuilt upstream WASM module: {source}")
        data = source.read_bytes()
        if len(data) < 1024 or data[:8] != b"\x00asm\x01\x00\x00\x00":
            raise SystemExit(f"Invalid or truncated WASM v1 binary: {filename}")
        missing = [symbol.decode("ascii") for symbol in EXPORTED_SYMBOLS if symbol not in data]
        if missing:
            raise SystemExit(f"{filename} is missing required EffectCraft API-v1 exports: {missing}")
        if effect_id.encode("utf-8") not in data:
            raise SystemExit(f"{filename} does not contain expected manifest id {effect_id}")
        (output / filename).write_bytes(data)
        records.append((filename, effect_id, len(data), hashlib.sha256(data).hexdigest()))

    (output / "LICENSE").write_text(license_source.read_text(encoding="utf-8"), encoding="utf-8")

    # The pinned Android launcher embeds its EffectCraft session bootstrap in
    # launcher_generator.py; build-common.sh is not part of this source revision.
    generator_path = artcraft / "lib" / "launcher_generator.py"
    generator = generator_path.read_text(encoding="utf-8")
    if MARKER not in generator:
        import re
        array_pattern = r'let bundled_modules: \[\(&str, &\[u8\]\); (\d+)\] = \['
        match = re.search(array_pattern, generator)
        if match is None:
            raise SystemExit("Could not find the Android bundled WASM module list in launcher_generator.py")
        count = int(match.group(1))
        if count != 19:
            raise SystemExit(f"Unexpected Android built-in WASM module count: {count}; expected 19")
        array_start = match.end()
        array_end = generator.find("    ];", array_start)
        if array_end < 0:
            raise SystemExit("Could not find the end of the Android bundled WASM module list")
        existing_array = generator[array_start:array_end]
        if "ec_sapphire_textureflux.wasm" not in existing_array:
            raise SystemExit("Android bundled WASM list does not contain the expected final compatibility module")
        if any(f"assets/craft-plugins/{filename}" in generator for filename, _ in MODULES):
            raise SystemExit("CraftPlugins entries exist without the bundle marker; refusing duplicate insertion")
        module_entries = "".join(
            f'        ("{filename}", include_bytes!("../../../assets/craft-plugins/{filename}")),\\n'
            for filename, _ in MODULES
        )
        generator = (
            generator[:match.start()]
            + f'let bundled_modules: [(&str, &[u8]); {count + len(MODULES)}] = ['
            + generator[array_start:array_end]
            + module_entries
            + generator[array_end:]
        )
        version_pattern = r'const BUILTIN_EFFECTS_VERSION: &str = "([^"]+)";'
        version_match = re.search(version_pattern, generator)
        if version_match is None:
            raise SystemExit("Android built-in plug-in cache version declaration is missing")
        old_version = version_match.group(1)
        pieces = old_version.split(".")
        try:
            pieces[-1] = str(int(pieces[-1]) + 1)
        except (ValueError, IndexError):
            raise SystemExit(f"Cannot safely advance built-in plug-in cache version: {old_version}")
        new_version = ".".join(pieces)
        generator = generator[:version_match.start(1)] + new_version + generator[version_match.end(1):]
        license_anchor = '    log::info!("EFFECTCRAFT_ANDROID_WASM_PLUGIN_AUTOLOAD_V2: scanning {}", plugins_dir.display());'
        if generator.count(license_anchor) != 1:
            raise SystemExit("Could not find the Android plug-in autoload point for the CraftPlugins MIT notice")
        license_code = '''    // EFFECTCRAFT_ANDROID_CRAFTPLUGINS_BUNDLE_V1
    // Preserve the upstream MIT license notice beside the installed third-party modules.
    if let Err(error) = std::fs::write(
        plugins_dir.join("CraftPlugins-MIT-LICENSE.txt"),
        include_str!("../../../assets/craft-plugins/LICENSE"),
    ) {
        log::warn!("Could not write CraftPlugins MIT license notice: {error}");
    }
'''
        generator = generator.replace(license_anchor, license_code + license_anchor, 1)
        generator_path.write_text(generator, encoding="utf-8")
    else:
        required = [
            f'include_bytes!("../../../assets/craft-plugins/{filename}")'
            for filename, _ in MODULES
        ]
        missing = [item for item in required if item not in generator]
        if missing:
            raise SystemExit("CraftPlugins bundle marker exists but expected entries are missing: " + "; ".join(missing))
    print(f"Bundled {len(records)} prebuilt EffectCraft API-v1 CraftPlugins modules from {UPSTREAM_COMMIT}:")
    for filename, effect_id, size, digest in records:
        print(f"  {filename}: {effect_id}, {size} bytes, sha256={digest}")
    print("Kept the original built-in EffectCraft modules and added all ten CraftPlugins modules.")
    print("Installed the upstream MIT license notice beside the bundled plug-ins.")
    print("No native EffectCraft effects, effect menu actions, or project-export commands were replaced.")


if __name__ == "__main__":
    main()
