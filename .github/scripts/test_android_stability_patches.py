#!/usr/bin/env python3
"""Static regression checks for the Android editor stability repair."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / ".github" / "scripts"


def require_tokens(path: str, tokens: tuple[str, ...]) -> str:
    source_path = SCRIPTS / path
    if not source_path.is_file():
        raise SystemExit(f"Required Android patch script is missing: {source_path}")
    source = source_path.read_text(encoding="utf-8")
    missing = [token for token in tokens if token not in source]
    if missing:
        raise SystemExit(f"{path} is missing required repair logic: " + "; ".join(missing))
    return source


def validate_manifest_names(path: str) -> int:
    source = (SCRIPTS / path).read_text(encoding="utf-8")
    manifests = re.findall(r'const MANIFEST: &str = r#"(.*?)"#;', source, re.S)
    if not manifests:
        raise SystemExit(f"No embedded effect manifests found in {path}")
    total = 0
    for index, raw in enumerate(manifests, 1):
        manifest = json.loads(raw)
        params = manifest.get("params", [])
        names = [item.get("name") for item in params]
        if not names or any(not isinstance(name, str) or not name.strip() for name in names):
            raise SystemExit(f"{path} manifest {index} has an empty parameter label")
        if len(names) != len(set(names)):
            duplicates = sorted({name for name in names if names.count(name) > 1})
            raise SystemExit(f"{path} manifest {index} repeats visible parameter names: {duplicates}")
        if any(name.strip() in {"参数", "参数值", "Parameter", "Value"} for name in names):
            raise SystemExit(f"{path} manifest {index} uses a generic parameter label")
        total += len(names)
    return total


def main() -> None:
    nav = require_tokens(
        "add_am_effect_stack_navigation.py",
        (
            "EFFECTCRAFT_AM_EFFECT_STACK_DELETE_V1",
            'egui::Button::new("删除")',
            'app.session.execute("effect.remove"',
            "am.motion.effect.delete.",
            "删除此效果",
        ),
    )
    require_tokens(
        "add_effect_controls_crash_guard.py",
        (
            "EFFECTCRAFT_ANDROID_UI_COMMAND_PANIC_BOUNDARY_V1",
            "invoke_unchecked(app, ctx, id, params)",
            "std::panic::catch_unwind",
            "EFFECTCRAFT_ANDROID_PANEL_DISPATCH_CRASH_GUARD_V1",
            "EFFECTCRAFT_ANDROID_AE_EFFECT_DELETE_BUTTON_V1",
            'actions.push(("effect.remove".into(), json!({"layer": layer.id.0, "effect": g.uid})))',
            "EFFECTCRAFT_POINTER_DELTA_SCRUB_V1",
        ),
    )
    require_tokens(
        "verify_android_source_patches.py",
        (
            "EFFECTCRAFT_ANDROID_UI_COMMAND_PANIC_BOUNDARY_V1",
            "EFFECTCRAFT_AM_EFFECT_STACK_DELETE_V1",
            "localized_effect_parameter_label_for_prop",
        ),
    )
    require_tokens(
        "add_chinese_group_puppet_keyframe_ui.py",
        (
            "localized_effect_parameter_label_for_prop",
            "collect_effect_parameter_props",
            'format!("自定义参数 {}", ordinal)',
        ),
    )
    require_tokens(
        "fix_android_aep_playback_crash.py",
        (
            "EFFECTCRAFT_ANDROID_AEP_PLAYBACK_RESOURCE_GUARD_V2",
            "effectcraft_preview_worker_threads",
        ),
    )
    require_tokens(
        "patch_export_dialog.py",
        (
            'crate::android_gallery::staging_path(&default_output)',
            '"renderQueue.setOutput"',
            '"renderQueue.render"',
            "EFFECTCRAFT_ANDROID_EXPORT_START_PANIC_GUARD_V1",
        ),
    )
    require_tokens(
        "add_android_gallery_export.py",
        (
            "fn saf_video_gallery_stage_path(",
            "MediaStore.Video.Media.RELATIVE_PATH",
            "MediaStore.Video.Media.IS_PENDING",
            "startGalleryPublish",
            "pollGalleryPublish",
        ),
    )
    require_tokens(
        "fix_android_export_button_crash.py",
        (
            "EFFECTCRAFT_ANDROID_EXPORT_COMMAND_PANIC_GUARD_V1",
            "EFFECTCRAFT_ANDROID_AI_EXPORT_CHECKPOINT_V1",
            "required_output_route",
        ),
    )
    require_tokens(
        "resolve_native_project_package_media.py",
        (
            "EFFECTCRAFT_ANDROID_NATIVE_PROJECT_PACKAGE_MEDIA_V2",
            "package_media_root",
            "requested_root",
            "super::am_nv::media_file",
            "nested_project_uses_the_archive_root_for_media_recovery",
        ),
    )

    looks_count = validate_manifest_names("looks_compat_pack.rs")
    advanced_count = validate_manifest_names("advanced_mobile_effects_pack.rs")
    if "if response.clicked()" not in nav or "if delete_response.clicked()" not in nav:
        raise SystemExit("AM effect selection and deletion are not separate clickable actions.")

    print(
        "Android repair patch checks passed: native effect deletion, shared command panic guard, "
        "unique Chinese parameter labels, preview resource limits, Render Queue → MediaStore "
        "export routing, and project-package media recovery."
    )
    print(f"Validated {looks_count} Looks parameters and {advanced_count} advanced-effect parameters.")


if __name__ == "__main__":
    main()
