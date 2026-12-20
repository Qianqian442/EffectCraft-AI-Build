#!/usr/bin/env python3
"""Normalize genuine Nova->AM SkSL definitions for AbsentMotion's native lint contract.

Only metadata is repaired here. Shader source and parameter-to-uniform identities
are preserved; choice controls intentionally bind to integer selector uniforms.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path


def normalize_pack(directory: Path) -> dict:
    paths = sorted(p for p in directory.glob("*.json")
                   if p.name not in {"index.json", "foreign.json", "releases.json", "meta.json"})
    effects = []
    for path in paths:
        effect = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(effect, dict) or effect.get("id") != path.stem:
            raise ValueError(f"{path.name}: invalid effect object or id")
        effects.append((path, effect))

    # AM's catalogue requires unique display names. Keep the upstream name intact
    # when unique; append the immutable generated effect key only on collisions.
    name_groups: dict[str, list[tuple[Path, dict]]] = {}
    for pair in effects:
        name = str(pair[1].get("name", "")).strip()
        if not name:
            raise ValueError(f"{pair[0].name}: missing effect name")
        name_groups.setdefault(name.casefold(), []).append(pair)

    descriptions_added = 0
    names_disambiguated = 0
    defaults_clamped = 0
    for group in name_groups.values():
        for path, effect in group:
            name = str(effect["name"]).strip()
            if not str(effect.get("description", "")).strip():
                effect["description"] = "Imported Nova effect from the supplied source archive."
                descriptions_added += 1
            if len(group) > 1:
                effect["name"] = f"{name} · {effect['id']}"
                names_disambiguated += 1
            params = effect.get("params", [])
            if not isinstance(params, list):
                raise ValueError(f"{path.name}: params must be a list")
            for param in params:
                if not isinstance(param, dict):
                    raise ValueError(f"{path.name}: invalid parameter entry")
                if param.get("type") not in {"float", "angle"}:
                    continue
                default = param.get("default")
                low, high = param.get("min"), param.get("max")
                if isinstance(default, bool) or not isinstance(default, (int, float)):
                    continue
                if not math.isfinite(float(default)):
                    raise ValueError(f"{path.name}: non-finite default for {param.get('id')}")
                if isinstance(low, (int, float)) and default < low:
                    param["novaSourceDefault"] = default
                    param["default"] = low
                    defaults_clamped += 1
                elif isinstance(high, (int, float)) and default > high:
                    param["novaSourceDefault"] = default
                    param["default"] = high
                    defaults_clamped += 1
            path.write_text(json.dumps(effect, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "effects": len(effects),
        "descriptions_added": descriptions_added,
        "names_disambiguated": names_disambiguated,
        "parameter_defaults_clamped": defaults_clamped,
        "shader_sources_modified": 0,
        "choice_uniform_contract": "integer uniforms are valid for choice controls",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--effects-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    summary = normalize_pack(args.effects_dir)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
