#!/usr/bin/env python3
"""Build a strict inventory of every pinned CapCraft Forge Concat effect package.

This is an audit gate, not a claim that the packages are already rendered by Ae.
It prevents source packages, transitions, audio filters, and parameter schemas
from silently disappearing during the native renderer port.
"""
from __future__ import annotations

import json
import os
import tomllib
from collections import Counter
from pathlib import Path

EXPECTED_PACKAGES = 293
EXPECTED_REELFX = 51


def fail(message: str) -> None:
    raise SystemExit(message)


def main() -> None:
    forge = Path(os.environ.get("CAPCRAFT_FORGE_DIR", "")).resolve()
    output = Path(os.environ.get("CONCAT_EFFECTS_INVENTORY_OUT", "")).resolve()
    if not forge.is_dir():
        fail("CAPCRAFT_FORGE_DIR must point to the pinned CapCraft Forge checkout.")

    package_root = forge / "src/crates/concat-effects/packages"
    manifests = sorted(package_root.glob("*/effect.toml"))
    if len(manifests) != EXPECTED_PACKAGES:
        fail(f"Expected {EXPECTED_PACKAGES} Concat packages, found {len(manifests)}.")

    entries: list[dict[str, object]] = []
    ids: set[str] = set()
    kinds: Counter[str] = Counter()
    backends: Counter[str] = Counter()
    parameter_total = 0

    for manifest_path in manifests:
        try:
            data = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as error:
            fail(f"{manifest_path}: invalid TOML: {error}")

        effect = data.get("effect")
        if not isinstance(effect, dict):
            fail(f"{manifest_path}: missing [effect] table.")
        effect_id = effect.get("id")
        name = effect.get("name")
        kind = effect.get("kind")
        category = effect.get("category", "未分类")
        if not isinstance(effect_id, str) or not effect_id.strip() or effect_id in ids:
            fail(f"{manifest_path}: missing or duplicate effect id {effect_id!r}.")
        if not isinstance(name, str) or not name.strip():
            fail(f"{manifest_path}: {effect_id} has no display name.")
        if kind not in {"filter", "effect", "transition", "audio", "generator", "look"}:
            fail(f"{manifest_path}: {effect_id} has unsupported or missing kind {kind!r}.")

        ids.add(effect_id)
        kinds[str(kind)] += 1
        params = data.get("param", [])
        if not isinstance(params, list):
            fail(f"{manifest_path}: {effect_id} parameter list is malformed.")
        param_ids: set[str] = set()
        for param in params:
            key = param.get("key") if isinstance(param, dict) else None
            if not isinstance(key, str) or not key or key in param_ids:
                fail(f"{manifest_path}: {effect_id} has a missing or duplicate parameter key.")
            param_ids.add(key)
            parameter_total += 1
            if "default" in param and "min" in param and "max" in param:
                if not float(param["min"]) <= float(param["default"]) <= float(param["max"]):
                    fail(f"{manifest_path}: {effect_id}.{key} default is outside its declared range.")

        backend_names = [key for key in ("wgsl", "transition", "ffmpeg") if key in data]
        if len(backend_names) != 1:
            fail(f"{manifest_path}: {effect_id} must declare exactly one backend, got {backend_names}.")
        backend = backend_names[0]
        backends[backend] += 1
        backend_data = data[backend]
        entry_key = "entry" if backend == "wgsl" else "entry" if backend == "transition" else None
        shader_path = None
        if entry_key:
            shader_path = backend_data.get(entry_key)
            if not isinstance(shader_path, str) or not (manifest_path.parent / shader_path).is_file():
                fail(f"{manifest_path}: {effect_id} references a missing {backend} entry.")
        if backend == "wgsl" and not isinstance(backend_data.get("space"), str):
            fail(f"{manifest_path}: {effect_id} WGSL package has no colour-space declaration.")
        if backend == "transition" and not isinstance(backend_data.get("xfade"), str):
            fail(f"{manifest_path}: {effect_id} transition has no xfade operation.")
        if not (manifest_path.parent / "fixtures.toml").is_file():
            fail(f"{manifest_path}: {effect_id} has no pinned fixtures.")

        entries.append({
            "id": effect_id,
            "name": name,
            "kind": kind,
            "category": category,
            "backend": backend,
            "shader": shader_path,
            "parameter_count": len(params),
            "fixture_file": "fixtures.toml",
            "source_manifest": manifest_path.relative_to(forge).as_posix(),
        })

    pack_sources = [
        forge / "src/crates/capcraft-reelfx/src/effects/pack1.rs",
        forge / "src/crates/capcraft-reelfx/src/effects/pack2.rs",
        forge / "src/crates/capcraft-reelfx/src/effects/pack3.rs",
    ]
    reelfx_ids: set[str] = set()
    for path in pack_sources:
        if not path.is_file():
            fail(f"Missing CapCraft ReelFX source pack: {path}")
        import re
        reelfx_ids.update(re.findall(
            r'pub\(crate\) const [A-Z0-9_]+: Effect = Effect\s*\{\s*name: "([^"]+)"',
            path.read_text(encoding="utf-8"),
        ))
    if len(reelfx_ids) != EXPECTED_REELFX:
        fail(f"Expected {EXPECTED_REELFX} unique ReelFX effects, found {len(reelfx_ids)}.")

    report = {
        "source": "android-forge/capcraft-forge",
        "source_commit": "6983266305cbbed8930a15f2e7502315504ad460",
        "package_count": len(entries),
        "reelfx_count": len(reelfx_ids),
        "unique_package_ids": len(ids),
        "parameter_count": parameter_total,
        "kinds": dict(sorted(kinds.items())),
        "backends": dict(sorted(backends.items())),
        "packages": entries,
        "integration_status": "source-inventoried; native Ae renderer integration not yet accepted",
    }
    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(encoded, encoding="utf-8")
    print(f"Audited {len(entries)} unique Concat packages, {parameter_total} typed parameters, and {len(reelfx_ids)} ReelFX routines.")
    print("Backend totals: " + ", ".join(f"{key}={value}" for key, value in sorted(backends.items())))
    print("This inventory does not mark unported shaders, transitions, or audio filters as integrated.")


if __name__ == "__main__":
    main()
