#!/usr/bin/env python3
"""Build a deterministic, namespaced cross-editor effect catalogue.

This is the single source inventory shared by the four editor surfaces. Source-only
records remain explicitly unavailable until a native preview/export adapter passes.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

TARGET_EFFECT_COUNT = 10_000

NATIVE_AE = (
    ("invert", "颜色反相"), ("monochrome", "黑白影调"),
    ("sepia", "复古棕褐"), ("exposure", "曝光校正"),
    ("posterize", "色阶压缩"), ("threshold", "双色阈值"),
    ("brightness", "亮度调整"), ("contrast", "对比度"),
    ("saturation", "饱和度"), ("gamma", "伽马校正"),
    ("vibrance", "自然饱和度"), ("temperature", "色温"),
    ("solarize", "曝光反转"), ("hue_shift", "色相偏移"),
)

NATIVE_PARAMETER_SCHEMAS = {
    "invert": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}],
    "monochrome": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}],
    "sepia": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}],
    "exposure": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}, {"id": "exposure", "label": "曝光档位", "type": "slider", "default": 0.0, "min": -4.0, "max": 4.0}],
    "posterize": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}, {"id": "levels", "label": "色阶数量", "type": "slider", "default": 6.0, "min": 2.0, "max": 32.0}],
    "threshold": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}, {"id": "threshold", "label": "亮度阈值", "type": "slider", "default": 0.5, "min": 0.0, "max": 1.0}],
    "brightness": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}, {"id": "amount", "label": "亮度幅度", "type": "slider", "default": 0.0, "min": -1.0, "max": 1.0}],
    "contrast": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}, {"id": "contrast", "label": "对比度倍率", "type": "slider", "default": 1.0, "min": 0.0, "max": 3.0}],
    "saturation": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}, {"id": "saturation", "label": "饱和度倍率", "type": "slider", "default": 1.0, "min": 0.0, "max": 3.0}],
    "gamma": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}, {"id": "gamma", "label": "伽马值", "type": "slider", "default": 1.0, "min": 0.1, "max": 4.0}],
    "vibrance": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}, {"id": "amount", "label": "自然饱和度幅度", "type": "slider", "default": 0.8, "min": 0.0, "max": 2.0}],
    "temperature": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}, {"id": "amount", "label": "冷暖偏移", "type": "slider", "default": 0.0, "min": -1.0, "max": 1.0}],
    "solarize": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}, {"id": "threshold", "label": "反相阈值", "type": "slider", "default": 0.5, "min": 0.0, "max": 1.0}],
    "hue_shift": [{"id": "mix", "label": "混合强度", "type": "slider", "default": 1.0, "min": 0.0, "max": 1.0}, {"id": "degrees", "label": "色相角度", "type": "slider", "default": 90.0, "min": -180.0, "max": 180.0}],
}


def read_json(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"Required source inventory is missing: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"Inventory must be a JSON object: {path}")
    return data


def main() -> None:
    root = Path(os.environ.get("GITHUB_WORKSPACE", ".")).resolve()
    out = Path(os.environ.get("SHARED_EFFECT_CATALOG_OUT", root / "shared-effect-catalog.json")).resolve()
    am = read_json(Path(os.environ.get("ABSENTMOTION_EFFECTS_INVENTORY", root / "absentmotion-effects-inventory.json")))
    cap = read_json(Path(os.environ.get("CONCAT_EFFECTS_INVENTORY", root / "concat-effects-inventory.json")))

    records: dict[str, dict] = {}

    def add(record: dict) -> None:
        key = record["id"]
        if key in records:
            raise SystemExit(f"Duplicate namespaced effect ID: {key}")
        records[key] = record

    for item in am.get("effects", []):
        add({
            "id": f"am:{item['id']}", "source": "AbsentMotion",
            "source_commit": "5eac10104630ba40706b825e6ff6878e0e804a61", "license": "Apache-2.0",
            "source_name": item["name"], "category": item["category"],
            "parameter_count": item["parameter_count"],
            "parameters": item.get("parameters", []),
            "integration": "source_only",
            "availability": "not_yet_renderable_in_shared_catalogue",
        })

    for item in cap.get("packages", []):
        add({
            "id": f"capcraft:{item['id']}", "source": "CapCraft Concat",
            "source_commit": "6983266305cbbed8930a15f2e7502315504ad460", "license": "AGPL-3.0-or-later",
            "source_name": item["name"], "category": item["category"],
            "kind": item["kind"], "backend": item["backend"],
            "parameter_count": item["parameter_count"],
            "parameters": item.get("parameters", []),
            "integration": "source_only",
            "availability": "not_yet_renderable_in_shared_catalogue",
        })

    # The 51 Forge ReelFX routines are wired to the Ae plugin renderer in this branch.
    # Their CI render smoke tests remain the acceptance gate.
    forge = Path(os.environ.get("CAPCRAFT_FORGE_DIR", root / "capcraft-forge")).resolve()
    reelfx_ids: set[str] = set()
    for pack in ("pack1.rs", "pack2.rs", "pack3.rs"):
        source = forge / "src/crates/capcraft-reelfx/src/effects" / pack
        if not source.is_file():
            raise SystemExit(f"Missing pinned CapCraft ReelFX source: {source}")
        reelfx_ids.update(re.findall(
            r'pub\(crate\) const [A-Z0-9_]+: Effect = Effect\s*\{\s*name: "([^"]+)"',
            source.read_text(encoding="utf-8"),
        ))
    if len(reelfx_ids) != 51:
        raise SystemExit(f"Expected 51 unique CapCraft ReelFX IDs, found {len(reelfx_ids)}.")
    for effect_id in sorted(reelfx_ids):
        add({
            "id": f"capcraft-reelfx:{effect_id}", "source": "CapCraft Forge ReelFX",
            "source_commit": "6983266305cbbed8930a15f2e7502315504ad460", "license": "AGPL-3.0-or-later",
            "source_name": effect_id, "category": "视频效果",
            "integration": "ae_adapter_registered",
            "availability": "shared_catalogue_candidate_requires_preview_export_tests",
        })

    for effect_id, name in NATIVE_AE:
        add({
            "id": f"ae:{effect_id}", "source": "Ae native",
            "source_commit": "EffectCraft adapter branch", "license": "EffectCraft repository terms",
            "source_name": name, "category": "颜色与影调",
            "parameter_count": len(NATIVE_PARAMETER_SCHEMAS[effect_id]),
            "parameters": NATIVE_PARAMETER_SCHEMAS[effect_id],
            "integration": "native_renderer_registered",
            "availability": "shared_catalogue_candidate_requires_preview_export_tests",
        })

    # Reject lossy inventories: every imported source definition must retain its
    # original typed parameter records, and the declared count must match the schema.
    for effect in records.values():
        params = effect.get("parameters", [])
        if not isinstance(params, list):
            raise SystemExit(f"{effect['id']}: parameter schema must be a list.")
        declared = effect.get("parameter_count", len(params))
        if declared != len(params):
            raise SystemExit(
                f"{effect['id']}: parameter_count={declared} but {len(params)} typed parameters were preserved."
            )
        parameter_ids = [item.get("id", item.get("key")) for item in params if isinstance(item, dict)]
        if len(parameter_ids) != len(params) or any(not item for item in parameter_ids):
            raise SystemExit(f"{effect['id']}: malformed or missing typed parameter identifiers.")
        if len(set(parameter_ids)) != len(parameter_ids):
            raise SystemExit(f"{effect['id']}: duplicate typed parameter identifiers.")

    # Source metadata is not a user-visible effect. A record is exposed only after
    # an actual shared renderer has passed the explicit renderer-validation gate.
    for effect in records.values():
        effect["source_cover_imported"] = False
        effect["cover_policy"] = "generate_from_actual_ae_renderer_using_shared_reference_image"
        effect["cover_status"] = "pending_actual_renderer_validation"
        effect["user_visible"] = (
            effect.get("integration") == "renderer_validated"
            and effect.get("availability") == "renderer_validated"
        )

    ordered = [records[key] for key in sorted(records)]
    visible_count = sum(1 for item in ordered if item["user_visible"])
    report = {
        "schema_version": 1,
        "catalogue": "Ae Shared Effects",
        "policy": "one namespaced catalogue queried by all four native editor surfaces",
        "editor_surfaces": ["ae", "am", "capcraft", "nova"],
        "runtime_contract": {
            "contract_version": 1,
            "catalogue_scope": "global_all_editor_surfaces",
            "effect_instance_store": "one_canonical_project_store",
            "surface_adapters": {
                "ae": {"catalogue": "shared", "parameter_interaction": "preserve_native"},
                "am": {"catalogue": "shared", "parameter_interaction": "preserve_native"},
                "capcraft": {"catalogue": "shared", "parameter_interaction": "preserve_native"},
                "nova": {"catalogue": "shared", "parameter_interaction": "preserve_native"},
            },
            "native_controls_must_not_be_replaced": True,
            "switching_surfaces_preserves_effect_ids_values_keyframes": True,
            "unsupported_renderers_must_report_capability": True,
            "preview_and_export_use_same_renderer": True,
            "cross_surface_runtime_verified": False,
        },
        "pending_sources": {"nova": "Exact Nova video-editor source repository not yet verified; no Nova effects are claimed."},
        "candidate_sources": {
            "android_gpuimage_plus": {
                "repository": "wysaid/android-GPUImage-plus",
                "commit": "a10ad205fc7d698e2083c9c942333cb3b3bb6b21",
                "license": "MIT",
                "status": "source_audited_waiting_for_Ae_frame_adapter",
                "accepted_effects": 0, "user_visible": False, "source_covers_imported": False,
            },
            "gl_transitions": {
                "repository": "gl-transitions/gl-transitions",
                "commit": "f95aa4a67716b2e05e25d480361a12d8571abdf8",
                "license": "per-transition MIT/BSD-2-Clause/BSD-3-Clause",
                "status": "source_audited_waiting_for_A_B_timeline_transition_path",
                "accepted_effects": 0, "user_visible": False, "source_covers_imported": False,
            },
            "gpupixel": {
                "repository": "pixpark/gpupixel",
                "commit": "ef552bf8ce2d0d41fa9b979bfb5c7cf79374ca88",
                "license": "Apache-2.0",
                "status": "documented_inventory_exceeds_active_factory_registration",
                "accepted_effects": 0, "user_visible": False, "source_covers_imported": False,
            },
            "gmic": {
                "repository": "GreycLab/gmic",
                "commit": "ab8edd0e6abc24ff98b4da80dae0416dec274617",
                "license": "CeCILL-C/CeCILL-2.1; compliance review required",
                "status": "candidate_only_android_build_and_distribution_review_pending",
                "accepted_effects": 0, "user_visible": False, "source_covers_imported": False,
            },
            "lostjared_shaders": {
                "repository": "lostjared/shaders",
                "commit": "407b49861a3d005b4a5a6c89453fc2f1ca548c82",
                "license": "MIT",
                "status": "source_pool_only_shader_interface_audit_pending",
                "accepted_effects": 0, "user_visible": False, "source_covers_imported": False,
            },
        },
        "newly_integrated_open_source_effect_count": 0,
        "effect_target": {
            "unique_effect_goal": TARGET_EFFECT_COUNT,
            "source_inventory_records": len(ordered),
            "remaining_inventory_records": max(0, TARGET_EFFECT_COUNT - len(ordered)),
            "renderer_validated_effects": visible_count,
            "remaining_renderer_validated_effects": max(0, TARGET_EFFECT_COUNT - visible_count),
            "registry_capacity": TARGET_EFFECT_COUNT,
            "note": "The goal and registry capacity do not imply that source-only records are installed or usable.",
        },
        "effect_count": len(ordered),
        "user_visible_effect_count": visible_count,
        "cover_policy": "Never import source-pack covers; generate each cover from actual Ae renderer output. Source-only records are not visible in the effect browser.",
        "counts_by_source": {
            source: sum(1 for item in ordered if item["source"] == source)
            for source in sorted({item["source"] for item in ordered})
        },
        "counts_by_integration": {
            status: sum(1 for item in ordered if item["integration"] == status)
            for status in sorted({item["integration"] for item in ordered})
        },
        "effects": ordered,
        "important": "Catalogue inventory is not proof of runtime availability. Only effects with integration=renderer_validated and availability=renderer_validated may be shown as usable; all other source-only records are audit-only and must be omitted from the user-facing effect browser.",
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built namespaced shared catalogue: {len(ordered)} unique records.")
    for source, count in report["counts_by_source"].items():
        print(f"  {source}: {count}")
    print("Source-only entries remain explicitly unavailable; no inventory-only effect is counted as working.")


if __name__ == "__main__":
    main()
