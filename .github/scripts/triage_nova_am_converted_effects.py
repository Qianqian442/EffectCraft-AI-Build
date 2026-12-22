#!/usr/bin/env python3
"""Triage converted Nova shaders before they enter the native AM effect pack.

Only definitions whose parameter contract matches the SkSL uniforms and whose
defaults satisfy AM's range checks remain runnable. Unsafe conversions are
returned to the source report as dropped/pending instead of being forced through
the linter. Empty descriptions and duplicate display names are repaired without
changing shader behavior.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

UNIFORM = re.compile(r"^\\s*(?:layout\\([^)]*\\)\\s*)?uniform\\s+(\\w+)\\s+(\\w+)\\s*;", re.M)
UNIFORM_TYPES = {
    "float": {"float"},
    "angle": {"float"},
    "choice": {"float"},
    "switch": {"float"},
    "point": {"float2"},
    "color": {"float4", "half4"},
    "text": set(),
}


def triage(converted_dir: Path, report_path: Path) -> dict:
    rows = json.loads(report_path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise SystemExit("Nova converter report must be an array")

    kept: list[tuple[dict, dict, Path]] = []
    dropped = 0
    reasons: Counter[str] = Counter()

    for row in rows:
        if row.get("status") != "converted":
            continue
        key = str(row.get("key") or "").strip()
        path = converted_dir / f"{key}.json"
        if not key or not path.is_file():
            raise SystemExit(f"Converted report entry has no definition: {row.get('file')}")
        effect = json.loads(path.read_text(encoding="utf-8"))
        shader = str(effect.get("sksl") or "")
        uniforms = {name: kind for kind, name in UNIFORM.findall(shader)}
        ids = {str(p.get("id")) for p in effect.get("params", [])}
        problems: list[str] = []

        for param in effect.get("params", []):
            pid = str(param.get("id") or "")
            kind = str(param.get("type") or "")
            if kind == "text":
                continue
            uniform_type = uniforms.get(pid)
            allowed = UNIFORM_TYPES.get(kind)
            if uniform_type is None:
                problems.append(f"{pid}: missing shader uniform")
            elif allowed is not None and uniform_type not in allowed:
                problems.append(f"{pid}: {kind} control cannot bind {uniform_type} uniform")

            if kind in ("float", "angle"):
                default = param.get("default")
                low, high = param.get("min"), param.get("max")
                if not isinstance(default, (int, float)) or isinstance(default, bool):
                    problems.append(f"{pid}: non-numeric default")
                elif (low is not None and default < low) or (high is not None and default > high):
                    problems.append(f"{pid}: default outside declared range")

        for name, kind in uniforms.items():
            if kind != "shader" and name not in ids:
                # AM's standard host inputs are declared in the generated shader;
                # the upstream linter's allow-list remains the authority for these.
                pass

        if problems:
            reason = "; ".join(problems[:8])
            row["status"] = "dropped"
            row["reason"] = "native AM parameter/uniform validation: " + reason
            path.unlink()
            dropped += 1
            reasons[problems[0].split(": ", 1)[-1]] += 1
            continue

        kept.append((row, effect, path))

    # Source archives often reuse generic names (e.g. "Outline" or "Shadow").
    # Keep each effect searchable while giving every AM tile a stable unique title.
    counts = Counter(str(effect.get("name") or "").strip() for _, effect, _ in kept)
    renamed = 0
    for row, effect, path in kept:
        name = str(effect.get("name") or "").strip() or str(row.get("key") or "Nova")
        if counts[name] > 1:
            suffix = str(row.get("key") or "effect")
            name = f"{name} · {suffix}"
            renamed += 1
        effect["name"] = name[:80]
        if not str(effect.get("description") or "").strip():
            effect["description"] = f"{name}效果。可通过参数调整其画面表现。"
        path.write_text(json.dumps(effect, ensure_ascii=False, indent=1) + "\\n", encoding="utf-8")

    report_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    result = {
        "converted_source_rows": sum(1 for row in rows if row.get("status") == "converted"),
        "dropped_unsafe_rows": dropped,
        "kept_runnable_candidates": len(kept),
        "generated_descriptions": sum(1 for _, effect, _ in kept if effect.get("description", "").endswith("。可通过参数调整其画面表现。")),
        "uniquified_names": renamed,
        "drop_reason_counts": dict(reasons),
    }
    print(json.dumps(result, ensure_ascii=False))
    return result


def self_test() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        out = root / "converted"
        out.mkdir()
        report = root / "convert.json"
        fixtures = [
            ("a", "Same", "float", "float", 0.5, 0.0, 1.0),
            ("b", "Same", "float", "float", 0.5, 0.0, 1.0),
            ("c", "Bad type", "choice", "int", 0, None, None),
            ("d", "Bad range", "float", "float", 0.0, 0.1, 1.0),
        ]
        rows = []
        for key, name, param_type, uniform_type, default, low, high in fixtures:
            effect = {
                "id": key, "name": name, "description": "",
                "params": [{"id": "value", "label": "值", "type": param_type, "default": default,
                            **({"min": low, "max": high} if low is not None else {})}],
                "sksl": f"uniform {uniform_type} value; void main() {{}}",
            }
            (out / f"{key}.json").write_text(json.dumps(effect), encoding="utf-8")
            rows.append({"file": f"{key}.xml", "key": key, "status": "converted"})
        report.write_text(json.dumps(rows), encoding="utf-8")
        result = triage(out, report)
        final = json.loads(report.read_text(encoding="utf-8"))
        assert result["kept_runnable_candidates"] == 2
        assert result["dropped_unsafe_rows"] == 2
        assert final[2]["status"] == "dropped" and final[3]["status"] == "dropped"
        a = json.loads((out / "a.json").read_text(encoding="utf-8"))
        b = json.loads((out / "b.json").read_text(encoding="utf-8"))
        assert a["name"] != b["name"]
        assert a["description"] and b["description"]
        assert not (out / "c.json").exists() and not (out / "d.json").exists()
    print("Nova AM triage self-test passed.")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--converted-dir", type=Path)
    parser.add_argument("--conversion-report", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if args.converted_dir is None or args.conversion_report is None:
        parser.error("--converted-dir and --conversion-report are required")
    triage(args.converted_dir, args.conversion_report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
