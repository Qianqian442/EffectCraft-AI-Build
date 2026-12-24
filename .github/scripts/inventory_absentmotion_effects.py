#!/usr/bin/env python3
"""Inventory every pinned AbsentMotion effect definition without claiming Ae port parity."""
from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

EXPECTED_EFFECTS = 242


def fail(message: str) -> None:
    raise SystemExit(message)


def main() -> None:
    root = Path(os.environ.get("ABSENTMOTION_DIR", "")).resolve()
    output = Path(os.environ.get("ABSENTMOTION_EFFECTS_INVENTORY_OUT", "")).resolve()
    if not root.is_dir():
        fail("ABSENTMOTION_DIR must point to the pinned AbsentMotion source checkout.")

    effects_root = root / "shared/assets/effects"
    index_path = effects_root / "index.json"
    try:
        ids = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        fail(f"Cannot read AbsentMotion effect index: {error}")
    if not isinstance(ids, list) or len(ids) != EXPECTED_EFFECTS:
        fail(f"Expected {EXPECTED_EFFECTS} indexed AbsentMotion effects, found {len(ids) if isinstance(ids, list) else 'invalid index'}.")
    if not all(isinstance(item, str) and item for item in ids):
        fail("AbsentMotion effect index contains a missing or malformed identifier.")
    if len(set(ids)) != len(ids):
        fail("AbsentMotion effect index contains duplicate identifiers.")

    entries: list[dict[str, object]] = []
    categories: Counter[str] = Counter()
    parameter_types: Counter[str] = Counter()
    parameter_total = 0

    for effect_id in ids:
        path = effects_root / f"{effect_id}.json"
        try:
            effect = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            fail(f"{effect_id}: missing or invalid effect definition: {error}")
        if effect.get("id") != effect_id:
            fail(f"{effect_id}: index ID does not match definition ID.")
        if not isinstance(effect.get("name"), str) or not effect["name"].strip():
            fail(f"{effect_id}: display name is missing.")
        category = effect.get("category")
        if not isinstance(category, str) or not category:
            fail(f"{effect_id}: category is missing.")
        params = effect.get("params", [])
        if not isinstance(params, list):
            fail(f"{effect_id}: parameter list is malformed.")

        param_ids: set[str] = set()
        for param in params:
            if not isinstance(param, dict):
                fail(f"{effect_id}: malformed parameter record.")
            key = param.get("id")
            kind = param.get("type")
            label = param.get("label")
            if not isinstance(key, str) or not key or key in param_ids:
                fail(f"{effect_id}: missing or duplicate parameter ID.")
            if not isinstance(kind, str) or not kind:
                fail(f"{effect_id}.{key}: parameter type is missing.")
            if not isinstance(label, str) or not label.strip():
                fail(f"{effect_id}.{key}: parameter label is missing.")
            if "default" not in param:
                fail(f"{effect_id}.{key}: parameter default is missing.")
            param_ids.add(key)
            parameter_types[kind] += 1
            parameter_total += 1
            if isinstance(param.get("default"), (int, float)) and "min" in param and "max" in param:
                if not float(param["min"]) <= float(param["default"]) <= float(param["max"]):
                    fail(f"{effect_id}.{key}: numeric default is outside its declared range.")

        categories[category] += 1
        entries.append({
            "id": effect_id,
            "name": effect["name"],
            "category": category,
            "parameter_count": len(params),
            "parameters": params,
            "since": effect.get("since"),
            "source": path.relative_to(root).as_posix(),
        })

    report = {
        "source": "Comett1225/AbsentMotion",
        "source_release": "v5.5.4",
        "source_commit": "5eac10104630ba40706b825e6ff6878e0e804a61",
        "effect_count": len(entries),
        "unique_effect_ids": len({entry["id"] for entry in entries}),
        "parameter_count": parameter_total,
        "categories": dict(sorted(categories.items())),
        "parameter_types": dict(sorted(parameter_types.items())),
        "effects": entries,
        "integration_status": "source-inventoried; AbsentMotion editor/runtime is not yet integrated into Ae",
    }
    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if os.environ.get("ABSENTMOTION_EFFECTS_INVENTORY_OUT"):
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(encoded, encoding="utf-8")
    print(f"Audited {len(entries)} AbsentMotion effects and {parameter_total} typed parameters across {len(categories)} categories.")
    print("This inventory does not mark the AbsentMotion editor/runtime or any effect renderer as integrated into Ae.")


if __name__ == "__main__":
    main()
