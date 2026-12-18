#!/usr/bin/env python3
"""Compile and validate the expanded Looks-style Android grading module."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

EFFECT_ID = "org.effectcraft.looks.studio"


def load_manifest(source: str) -> dict:
    match = re.search(r'const MANIFEST: &str = r#"(.*?)"#;', source, re.S)
    if not match:
        raise SystemExit("Looks source has no embedded plugin manifest")
    try:
        manifest = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Looks plugin manifest is invalid JSON: {exc}") from exc
    if manifest.get("id") != EFFECT_ID or manifest.get("api") != 1:
        raise SystemExit("Looks plugin manifest id or API version is incorrect")
    params = manifest.get("params", [])
    visible = [manifest.get("name"), manifest.get("category"), manifest.get("description"), manifest.get("author")]
    for parameter in params:
        visible.append(parameter.get("name"))
        visible.extend(parameter.get("options", []))
    for label in visible:
        if not isinstance(label, str) or not label.strip() or re.search(r"[A-Za-z]", label):
            raise SystemExit(f"调色效果界面包含空白或英文标签：{label!r}")
    ids = [item.get("id") for item in params]
    if len(ids) != len(set(ids)):
        raise SystemExit("Looks plugin manifest contains duplicate parameter ids")
    parameter_names = [item.get("name") for item in params]
    if len(parameter_names) != len(set(parameter_names)):
        raise SystemExit("Looks plugin manifest contains duplicate visible parameter names")
    flat_count = sum(4 if item.get("type") == "color" else 1 for item in params)
    needed = re.search(r"const PARAMS_NEEDED: usize = (\d+);", source)
    if not needed or int(needed.group(1)) != flat_count:
        raise SystemExit(f"Looks parameter layout mismatch: manifest has {flat_count} values")
    if len(params) < 60:
        raise SystemExit(f"Expanded Looks manifest unexpectedly has only {len(params)} controls")
    required = {
        "preset", "exposure", "temperature", "shadow_color", "highlight_color",
        "hsl_red_hue", "hsl_blue_sat",
        "curve_black", "curve_shadows", "curve_midtones", "curve_highlights", "curve_white",
        "grain", "vignette",
        "bloom", "halation", "dehaze", "clarity", "sharpen",
        "enable_base", "enable_tone", "enable_color", "enable_wheels",
        "enable_curves", "enable_hsl", "enable_film", "enable_lens",
        "enable_detail",
        "tool_order_0", "tool_order_1", "tool_order_2", "tool_order_3", "tool_order_4",
        "tool_order_5", "tool_order_6", "tool_order_7", "tool_order_8",
    }
    missing = required.difference(ids)
    if missing:
        raise SystemExit("Looks manifest is missing controls: " + ", ".join(sorted(missing)))
    by_id = {item["id"]: item for item in params}
    toggles = (
        "enable_base", "enable_tone", "enable_color", "enable_wheels",
        "enable_curves", "enable_hsl", "enable_film", "enable_lens", "enable_detail",
    )
    for toggle in toggles:
        item = by_id[toggle]
        if item.get("type") != "popup" or item.get("default") != 1 or item.get("options") != ["关闭", "开启"]:
            raise SystemExit(f"Looks tool-stack switch is not a Chinese on-by-default control: {toggle}")
    order_options = ["基础校正", "明暗曲调", "白平衡与颜色", "三向色轮", "曲线", "分色调整", "胶片质感", "镜头光效", "细节增强"]
    for index in range(9):
        order_id = f"tool_order_{index}"
        if by_id[order_id].get("type") != "popup" or by_id[order_id].get("options") != order_options:
            raise SystemExit(f"Looks tool order slot is invalid: {order_id}")
    expected_offsets = {
        "enable_base": 74, "enable_tone": 75, "enable_color": 76, "enable_wheels": 77,
        "enable_curves": 78, "enable_hsl": 79, "enable_film": 80, "enable_lens": 81,
        "enable_detail": 82,
    }
    for parameter_id, index in expected_offsets.items():
        token = f"values[{index}]"
        if token not in source:
            raise SystemExit(f"Looks renderer does not read {parameter_id} from flattened value {index}")
    for token in ("if enable_base", "if enable_tone", "if enable_color", "if enable_wheels", "if enable_curves", "if enable_hsl", "if enable_film", "if enable_lens", "if enable_detail", "let tool_order = ordered_stages(values)", "for stage in tool_order", "match stage", "for slot in 83..92"):
        if token not in source:
            raise SystemExit(f"Looks renderer does not apply the tool-stack stage: {token}")
    return manifest


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    source = Path(__file__).with_name("looks_compat_pack.rs")
    if not source.is_file():
        raise SystemExit(f"Missing Looks-style effect source: {source}")

    source_text = source.read_text(encoding="utf-8")
    manifest = load_manifest(source_text)
    output = root / "assets" / "looks-compat"
    output.mkdir(parents=True, exist_ok=True)
    target = output / "ec_looks_studio.wasm"
    rustc = os.environ.get("RUSTC", "rustc")
    command = [
        rustc, "--edition=2024", "--target=wasm32-unknown-unknown",
        "--crate-type=cdylib", "-C", "opt-level=3", "-C", "panic=abort",
        str(source), "-o", str(target),
    ]
    print("Building:", " ".join(command))
    subprocess.run(command, check=True)

    # Run host-side regression tests for the actual tool-order resolver before packaging.
    test_target = output / "looks_tool_order_tests"
    test_command = [rustc, "--edition=2024", "--test", str(source), "-o", str(test_target)]
    subprocess.run(test_command, check=True)
    subprocess.run([str(test_target)], check=True)

    data = target.read_bytes()
    if len(data) < 1024 or data[:8] != b"\x00asm\x01\x00\x00\x00":
        raise SystemExit(f"Invalid or unexpectedly small Looks WASM module: {target}")
    for token in (EFFECT_ID, "色相饱和度明度", "曲线", "色彩分级", "胶片光晕", "高光泛光"):
        if token.encode("utf-8") not in data:
            raise SystemExit(f"Looks WASM is missing manifest feature token: {token}")
    for export in (b"ec_api_version", b"ec_manifest_ptr", b"ec_manifest_len", b"ec_alloc", b"ec_render"):
        if export not in data:
            raise SystemExit(f"WASM export missing: {export.decode()} in {target.name}")

    bundle = {
        "name": "电影调色工作室兼容效果",
        "version": manifest["version"],
        "format": "效果工坊安全隔离效果模块",
        "desktop_binary_support": False,
        "parameter_count": len(manifest["params"]),
        "flattened_value_count": sum(4 if item.get("type") == "color" else 1 for item in manifest["params"]),
        "effects": [{
            "id": EFFECT_ID, "file": target.name, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "api": 1,
        }],
    }
    (output / "bundle.json").write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Built Looks Studio {manifest['version']} with "
        f"{len(manifest['params'])} controls / "
        f"{bundle['flattened_value_count']} values: {target} ({len(data)} bytes)"
    )


if __name__ == "__main__":
    main()
