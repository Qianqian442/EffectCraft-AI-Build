#!/usr/bin/env python3
"""Normalize converted AM metadata before the pinned native catalogue lint."""
from __future__ import annotations
import json
import sys
from collections import defaultdict
from pathlib import Path

root = Path(sys.argv[1])
files = sorted(p for p in root.glob("*.json") if p.name not in {"index.json", "foreign.json", "releases.json", "meta.json", "convert.json"})
effects = []
for path in files:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data.get("sksl"):
        continue
    if not str(data.get("description") or "").strip():
        data["description"] = f"Original source shader for {data.get('name') or path.stem}; the source archive did not provide a description."
    for param in data.get("params", []):
        if param.get("type") in {"float", "angle"}:
            low, high, default = param.get("min"), param.get("max"), param.get("default")
            if isinstance(default, (int, float)) and not isinstance(default, bool):
                if isinstance(low, (int, float)):
                    default = max(default, low)
                if isinstance(high, (int, float)):
                    default = min(default, high)
                param["default"] = default
    effects.append((path, data))

by_name = defaultdict(list)
for path, data in effects:
    by_name[str(data.get("name") or path.stem)].append((path, data))
for name, group in by_name.items():
    if len(group) > 1:
        for path, data in group:
            suffix = str(data.get("id") or path.stem)
            data["name"] = f"{name} ({suffix})"

for path, data in effects:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"AM metadata normalization: {len(effects)} converted effects checked.")
