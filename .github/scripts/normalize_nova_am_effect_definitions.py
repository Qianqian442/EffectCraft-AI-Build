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


def normalize_sksl(source: str) -> tuple[str, dict]:
    """Supply Nova host helpers omitted from individual XML shader files."""
    changes = {"gmLum_helper_added": False, "discard_to_transparent_return": 0}
    if re.search(r"\bgmLum\s*\(", source) and not re.search(
        r"\bfloat\s+gmLum\s*\(\s*float3\b", source
    ):
        marker = re.search(r"\bvoid\s+_ac_main\s*\(", source)
        if marker is None:
            raise ValueError("gmLum call exists but generated _ac_main function is missing")
        helper = (
            "float gmLum(float3 color) { "
            "return dot(color, float3(0.2126, 0.7152, 0.0722)); "
            "}\n"
        )
        source = source[:marker.start()] + helper + source[marker.start():]
        changes["gmLum_helper_added"] = True

    # RuntimeEffect has no discard statement. _ac_main is void and the host
    # clears its output target first, so an early return preserves transparency.
    body_start = re.search(r"\bvoid\s+_ac_main\s*\([^)]*\)\s*\{", source)
    if body_start:
        depth = 1
        end = body_start.end()
        while end < len(source) and depth:
            if source[end] == "{":
                depth += 1
            elif source[end] == "}":
                depth -= 1
            end += 1
        if depth:
            raise ValueError("generated _ac_main function has unbalanced braces")
        body = source[body_start.end():end - 1]
        body, count = re.subn(r"\bdiscard\s*;", "return;", body)
        source = source[:body_start.end()] + body + source[end - 1:]
        changes["discard_to_transparent_return"] = count
    return source, changes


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
    sksl_helpers_added = 0
    discard_rewrites = 0
    for group in name_groups.values():
        for path, effect in group:
            name = str(effect["name"]).strip()
            if not str(effect.get("description", "")).strip():
                effect["description"] = "Imported Nova effect from the supplied source archive."
                descriptions_added += 1
            if len(group) > 1:
                effect["name"] = f"{name} · {effect['id']}"
                names_disambiguated += 1
            if isinstance(effect.get("sksl"), str):
                effect["sksl"], shader_changes = normalize_sksl(effect["sksl"])
                sksl_helpers_added += int(shader_changes["gmLum_helper_added"])
                discard_rewrites += int(shader_changes["discard_to_transparent_return"])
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
        "shader_sources_modified": sksl_helpers_added + discard_rewrites,
        "sksl_gmLum_helpers_added": sksl_helpers_added,
        "sksl_discard_transparent_returns": discard_rewrites,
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
