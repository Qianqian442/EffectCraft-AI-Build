#!/usr/bin/env python3
"""Import the supplied Nova archive into AbsentMotion's shared effect browser.

This is a catalogue bridge only: shaders are not labelled runnable until the
AM SkSL backend has a validated translation. Existing effects win on ID/name.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

CATEGORY_NAMES = {
    "stylize": "风格化", "procedural": "程序化", "key": "抠像与键控",
    "color": "颜色校正", "generate": "生成", "generative": "生成",
    "blur": "模糊与锐化", "distort": "扭曲与变形", "distortion": "失真",
    "warp": "变形", "transition": "转场", "matte": "遮罩",
    "3d": "三维", "text": "文字", "noise": "噪点与颗粒",
    "motion": "运动", "lighting": "光照", "light": "光照",
    "expressao": "表达式控制", "time": "时间", "utility": "工具",
    "opacity": "不透明度", "repeat": "重复", "custom": "自定义",
    "looks": "调色风格", "drawing": "绘画与边缘", "video": "视频",
    "capcut": "剪映兼容", "nodevideo": "NodeVideo兼容", "cc": "CC效果",
    "other": "其他",
}
KNOWN = {"slider", "spinner", "selector", "switch", "point", "color", "xyz", "orient", "hue-disc", "float", "checkbox"}
PARAM_LABELS = {
    "amount": "强度", "intensity": "强度", "opacity": "不透明度", "blend": "混合",
    "radius": "半径", "size": "大小", "scale": "缩放", "angle": "角度",
    "rotation": "旋转", "speed": "速度", "time": "时间", "progress": "进度",
    "threshold": "阈值", "blur": "模糊", "brightness": "亮度", "contrast": "对比度",
    "saturation": "饱和度", "hue": "色相", "strength": "强度", "width": "宽度",
    "height": "高度", "center": "中心", "position": "位置", "color": "颜色",
    "tint": "着色", "seed": "随机种子", "quality": "质量", "iterations": "迭代次数",
}

def norm(value: str) -> str:
    return "".join(ch.lower() for ch in value if ch.isalnum())

def slug(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return value or "other"

def number(value: str | None, fallback: float) -> float:
    if value is None or value.strip() == "":
        return fallback
    result = float(value.strip().replace(",", "."))
    if not math.isfinite(result):
        raise ValueError("non-finite parameter value")
    return result

def color_value(value: str | None) -> str:
    raw = (value or "#FFFFFF").strip().lower().lstrip("#")
    if len(raw) == 6:
        return "#ff" + raw
    if len(raw) == 8:  # XML is #AARRGGBB; AM UI uses an eight-digit colour token.
        a, r, g, b = raw[:2], raw[2:4], raw[4:6], raw[6:8]
        return f"#{r}{g}{b}{a}"
    return "#ffffffff"

def param_label(node: ET.Element, ident: str) -> str:
    return PARAM_LABELS.get(norm(ident), node.get("label-en") or node.get("label") or ident)

def selector_options(node: ET.Element) -> list[str]:
    raw = node.get("options")
    if raw:
        return [v.strip() for v in raw.split("|") if v.strip()]
    return [child.get("label-en") or child.get("label") or child.get("value", "")
            for child in list(node) if child.tag.lower() in ("choice", "option")]

def parse_params(root: ET.Element) -> tuple[list[dict], bool]:
    parent = root.find("params")
    if parent is None:
        return [], False
    result: list[dict] = []
    unsupported = False
    seen: set[str] = set()

    def add(ident: str, label: str, kind: str, default, **fields):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) or ident in seen:
            raise ValueError("invalid or duplicate parameter ID: " + ident)
        seen.add(ident)
        result.append({"id": ident, "label": label, "type": kind, "default": default, **fields})

    for node in list(parent):
        tag = node.tag.lower()
        ident = node.get("id", "")
        if tag in ("texture", "section", "tip"):
            continue
        if tag not in KNOWN:
            unsupported = True
            continue
        if not ident:
            unsupported = True
            continue
        label = param_label(node, ident)
        if tag in ("slider", "spinner", "float"):
            default = number(node.get("default", node.get("value")), 0.0)
            low = number(node.get("min"), min(default - 100.0, 0.0))
            high = number(node.get("max"), max(default + 100.0, 100.0))
            if low >= high:
                raise ValueError("invalid parameter range: " + ident)
            step = abs(number(node.get("step"), 0.01)) or 0.01
            add(ident, label, "float", min(max(default, low), high), min=low, max=high,
                step=step, pixels=node.get("unit") == "px", unit=node.get("unit", ""))
        elif tag in ("switch", "checkbox"):
            default = node.get("default", "false").strip().lower() in ("true", "1", "yes")
            add(ident, label, "switch", default)
        elif tag == "selector":
            options = selector_options(node)
            if not options:
                unsupported = True
                continue
            raw = node.get("default", "0")
            try:
                default = int(raw)
            except ValueError:
                default = next((i for i, option in enumerate(options) if option == raw), 0)
            add(ident, label, "choice", min(max(default, 0), len(options) - 1), options=options)
        elif tag == "point":
            add(ident, label, "point",
                [number(node.get("defaultX"), 0.5), number(node.get("defaultY"), 0.5)],
                min=number(node.get("min"), -10000.0), max=number(node.get("max"), 10000.0),
                pixels=node.get("unit") == "px")
        elif tag == "color":
            add(ident, label, "color", color_value(node.get("default", node.get("color"))))
        elif tag == "hue-disc":
            add(ident, label, "angle", number(node.get("default"), 0.0), min=0.0, max=360.0, step=1.0)
        elif tag in ("xyz", "orient"):
            try:
                values = [float(v.strip()) for v in node.get("default", "0,0,0").split(",")]
                values += [0.0] * (3 - len(values))
            except Exception:
                values = [0.0, 0.0, 0.0]
            low, high = (-180.0, 180.0) if tag == "orient" else (-10000.0, 10000.0)
            for axis, value in zip(("x", "y", "z"), values[:3]):
                add(f"{ident}_{axis}", f"{label} {axis.upper()}", "float",
                    min(max(value, low), high), min=low, max=high, step=0.1)
    if len(result) > 256:
        return result[:256], True
    return result, unsupported

def convert_shared_params(source_params: list[dict]) -> list[dict]:
    """Map the canonical plug-in parameter definitions to AM's UI metadata schema."""
    converted: list[dict] = []
    used: set[str] = set()

    def add(ident: str, label: str, kind: str, default, **fields):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ident) or ident in used:
            return
        used.add(ident)
        converted.append({"id": ident, "label": label, "type": kind, "default": default, **fields})

    for source in source_params:
        ident = str(source.get("id", ""))
        label = str(source.get("name") or PARAM_LABELS.get(norm(ident), ident))
        kind = str(source.get("type", ""))
        default = source.get("default", 0)
        if kind == "slider":
            decimals = int(source.get("decimals", 2))
            add(ident, label, "float", float(default),
                min=float(source.get("min", 0.0)), max=float(source.get("max", 100.0)),
                step=10.0 ** (-max(0, min(5, decimals))), pixels=False, unit="")
        elif kind == "checkbox":
            add(ident, label, "switch", bool(default))
        elif kind == "popup":
            options = [str(option) for option in source.get("options", [])]
            if options:
                add(ident, label, "choice", int(default), options=options)
        elif kind == "point":
            point = list(default) if isinstance(default, (list, tuple)) else [0.5, 0.5]
            if len(point) >= 2:
                add(ident, label, "point", [float(point[0]), float(point[1])],
                    min=-10000.0, max=10000.0, pixels=False)
        elif kind == "color":
            rgba = list(default) if isinstance(default, (list, tuple)) else [1.0, 1.0, 1.0, 1.0]
            rgba = (rgba + [1.0] * 4)[:4]
            channels = [max(0, min(255, int(round(float(value) * 255)))) for value in rgba]
            add(ident, label, "color", "#{:02x}{:02x}{:02x}{:02x}".format(
                channels[0], channels[1], channels[2], channels[3]))
        elif kind == "angle":
            add(ident, label, "angle", float(default), min=0.0, max=360.0, step=1.0)
    return converted


def existing_names(effects_dir: Path, keys: list[str]) -> tuple[set[str], set[str], set[str], set[str], list[str]]:
    primary, aliases, nova_source_ids = set(), set(), set()
    nova_definition_keys: list[str] = []
    # Include every existing JSON filename, not just indexed keys. Otherwise
    # a newly imported slug can overwrite an unindexed legacy definition and
    # make its Nova source ID disappear on the next idempotency pass.
    definition_keys = sorted(set(keys) | {path.stem for path in effects_dir.glob("*.json")})
    ids = set(definition_keys)
    for key in definition_keys:
        try:
            item = json.loads((effects_dir / f"{key}.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(item, dict):
            continue
        if item.get("novaSourceId"):
            nova_source_ids.add(str(item["novaSourceId"]))
            nova_definition_keys.append(key)
        for value in (item.get("name", ""), item.get("id", "")):
            candidate = norm(str(value))
            if candidate:
                primary.add(candidate)
        for value in item.get("aliases", []):
            candidate = norm(str(value))
            if candidate:
                aliases.add(candidate)
    return ids, primary, aliases, nova_source_ids, sorted(set(nova_definition_keys))

def find_legacy_name_matches(effects_dir: Path, keys: list[str], source_name: str, source_id: str) -> list[str]:
    """Return exact normalized name/alias matches, excluding prior Nova imports."""
    wanted = {norm(source_name), norm(source_id)} - {""}
    matches: list[str] = []
    for key in keys:
        try:
            item = json.loads((effects_dir / f"{key}.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(item, dict):
            continue
        if item.get("novaSourceId"):
            continue
        candidates = {norm(str(item.get("name", ""))), norm(str(item.get("id", "")))}
        candidates.update(norm(str(value)) for value in item.get("aliases", []))
        candidates.discard("")
        if wanted & candidates:
            matches.append(key)
    return matches


def patch_category_source(path: Path, category_names: dict[str, str]) -> None:
    source = path.read_text(encoding="utf-8")
    marker = "// NOVA_SHARED_EFFECT_CATALOG_V1"
    if marker in source:
        return
    start = source.index("val Categories = linkedMapOf(")
    end = source.index("\n\n        fun read", start)
    block = source[start:end]
    rows = "\n".join(f'            put({json.dumps(key)}, {json.dumps(value, ensure_ascii=False)})'
                     for key, value in sorted(category_names.items()))
    block += f".apply {{\n            {marker}\n{rows}\n        }}"
    path.write_text(source[:start] + block + source[end:], encoding="utf-8")

def patch_definition_source(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    if "NOVA_CATALOG_PENDING_STATUS_V1" in source:
        return
    old = '''            val native = json.optBoolean("native")
            val sksl = json.optString("sksl").takeIf { it.isNotBlank() }
            require(native || sksl != null) { "$key: no shader" }'''
    new = '''            val native = json.optBoolean("native")
            val sksl = json.optString("sksl").takeIf { it.isNotBlank() }
            // NOVA_CATALOG_PENDING_STATUS_V1: metadata can be browsed without claiming a render backend.
            val status = json.optString("status").ifBlank { "ok" }
            require(native || sksl != null || status != "ok") { "$key: no shader" }'''
    if old not in source:
        raise SystemExit("EffectDefinition shader validation anchor changed")
    source = source.replace(old, new, 1)
    old2 = '''                parsed, if (native) null else sksl, native, since = json.optString("since").takeIf { it.isNotBlank() },'''
    new2 = '''                parsed, if (native) null else sksl, native, status = status, since = json.optString("since").takeIf { it.isNotBlank() },'''
    if old2 not in source:
        raise SystemExit("EffectDefinition constructor anchor changed")
    path.write_text(source.replace(old2, new2, 1), encoding="utf-8")

def patch_browser_source(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    if "NOVA_PENDING_EFFECT_BADGE_V1" in source:
        return
    old = '''            Thumbnail(catalog, preset?.let(effect::thumbnail) ?: effect.thumbnail, Modifier.size((width - 7).dp).clip(RoundedCornerShape(5.dp)))
            if (effect.isAdded) {'''
    new = '''            Thumbnail(catalog, preset?.let(effect::thumbnail) ?: effect.thumbnail, Modifier.size((width - 7).dp).clip(RoundedCornerShape(5.dp)))
            // NOVA_PENDING_EFFECT_BADGE_V1
            if (!effect.available) Text("待接入", Modifier.align(Alignment.TopEnd).padding(3.dp)
                .clip(RoundedCornerShape(3.dp)).background(Am.Field.copy(alpha = 0.92f))
                .padding(horizontal = 4.dp, vertical = 2.dp), color = Am.OnDark, fontSize = 8.sp, maxLines = 1)
            if (effect.isAdded) {'''
    if old not in source:
        raise SystemExit("AM EffectTile anchor changed")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")



def attach_shared_source_metadata(definition: dict, catalog_item: dict) -> None:
    """Keep the canonical shared Nova identity/category/schema beside each AM-native definition.

    The AM ``params`` field remains the native control schema for runnable adapters. The
    canonical source schema is retained separately for cross-layout catalogue verification.
    """
    source_id = str(catalog_item.get("source_id", "")).strip()
    category_id = str(catalog_item.get("category_id") or ("nova_" + slug(str(catalog_item.get("source_category") or "other"))))
    category_label = str(catalog_item.get("category_label") or "Nova · 其他")
    source_params = catalog_item.get("params", [])
    if not source_id or not isinstance(source_params, list):
        raise SystemExit(f"Invalid shared Nova source metadata for {source_id!r}")
    # All Nova cards use the canonical shared category; AM's native EffectCatalog supplies
    # the visible localized label. The renderer-specific params are not overwritten here.
    definition["category"] = category_id
    definition["novaSourceId"] = source_id
    definition["novaSourceCategory"] = str(catalog_item.get("source_category") or "other")
    definition["novaSourceCategoryId"] = category_id
    definition["novaSourceCategoryLabel"] = category_label
    definition["novaSourceParams"] = source_params
    definition["novaSourceParameterCount"] = len(source_params)
    definition["novaSourceStage"] = str(catalog_item.get("source_stage") or "")
    definition["novaImplementation"] = str(catalog_item.get("source_implementation") or "")
    definition["novaSourcePassCount"] = int(catalog_item.get("pass_count") or 0)


def has_validated_source_sksl_payload(definition: dict) -> bool:
    """Check the compiler-validation bit together with the actual renderer payload."""
    return (
        definition.get("novaSkSLValidated") is True
        and isinstance(definition.get("sksl"), str)
        and bool(definition["sksl"].strip())
        and isinstance(definition.get("params"), list)
    )


def is_validated_source_sksl(definition: dict) -> bool:
    """Require every field that makes a source-converted definition genuinely runnable."""
    return (
        definition.get("novaCompatibilityKind") == "source-converted-sksl"
        and has_validated_source_sksl_payload(definition)
    )


def clear_stale_source_sksl_metadata(definition: dict) -> bool:
    """Remove stale conversion claims/bits without deleting a separate native renderer."""
    claimed_source_conversion = definition.get("novaCompatibilityKind") == "source-converted-sksl"
    stale_validation_bit = (
        definition.get("novaSkSLValidated") is True
        and not has_validated_source_sksl_payload(definition)
    )
    if not ((claimed_source_conversion and not is_validated_source_sksl(definition)) or stale_validation_bit):
        return False
    definition.pop("novaSkSLValidated", None)
    definition.pop("novaConversionDefinitionKey", None)
    if definition.get("native") is True or bool(definition.get("sksl")):
        definition["novaCompatibilityKind"] = "reused-existing-native"
        definition["novaAmRendererOrigin"] = "existing-absentmotion-native"
        definition["status"] = "ok"
    else:
        definition.pop("novaCompatibilityKind", None)
        definition["novaAmRendererOrigin"] = "pending"
        definition["status"] = "pending"
    return True


def apply_cleanroom_native_crosswalk(effects_dir: Path, catalog_items: list[dict]) -> dict:
    """Attach explicitly mapped, license-aware native renderers to Nova IDs.

    Each entry reuses an existing AbsentMotion SkSL/native effect definition.
    The paired CapCraft package has its own WGSL implementation and license.
    """
    crosswalk_path = Path(__file__).with_name("nova-native-cleanroom-crosswalk.json")
    crosswalk = json.loads(crosswalk_path.read_text(encoding="utf-8"))
    mappings = crosswalk.get("entries", [])
    source_ids = {str(item.get("source_id", "")).strip() for item in catalog_items}
    if not isinstance(mappings, list):
        raise SystemExit("Nova native crosswalk has no entries array")
    seen_source_ids: set[str] = set()
    seen_adapter_keys: set[str] = set()
    linked: list[str] = []
    for mapping in mappings:
        source_id = str(mapping.get("source_id", "")).strip()
        adapter_key = str(mapping.get("adapter_key", "")).strip()
        if not source_id or not adapter_key or source_id in seen_source_ids or adapter_key in seen_adapter_keys:
            raise SystemExit(f"Invalid or duplicate Nova native crosswalk entry: {mapping!r}")
        seen_source_ids.add(source_id)
        seen_adapter_keys.add(adapter_key)
        if source_id not in source_ids:
            raise SystemExit(f"Crosswalk source ID is missing from the Nova catalogue: {source_id}")
        adapter_path = effects_dir / f"{adapter_key}.json"
        if not adapter_path.is_file():
            raise SystemExit(f"Native AM adapter definition is missing: {adapter_path}")
        adapter = json.loads(adapter_path.read_text(encoding="utf-8"))
        if not (adapter.get("sksl") or adapter.get("native") is True) or not isinstance(adapter.get("params"), list):
            raise SystemExit(f"Native AM adapter has no SkSL/native renderer/parameter schema: {adapter_path}")

        catalog_item = next(
            item for item in catalog_items
            if str(item.get("source_id", "")).strip() == source_id
        )
        catalog_id = str(catalog_item.get("id", "")).strip()
        catalog_key = str(catalog_item.get("key", "")).strip()
        source_name = str(catalog_item.get("source_name") or source_id)

        matches = []
        # A mapped Kadro file can itself be the legacy AM definition reused by
        # the earlier Nova import pass. In that case it is both the adapter
        # package and the exact target; do not exclude it and create a duplicate.
        adapter_has_source_identity = (
            norm(str(adapter.get("novaSourceId", ""))) == norm(source_id)
            or (
                bool(catalog_id)
                and str(adapter.get("novaCatalogId", "")).strip() == catalog_id
            )
        )
        if adapter_has_source_identity:
            matches.append((adapter_path, adapter))

        for definition_path in effects_dir.glob("*.json"):
            if definition_path == adapter_path:
                continue
            try:
                definition = json.loads(definition_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(definition, dict):
                continue
            aliases = {
                norm(str(value))
                for value in definition.get("aliases", [])
                if value
            }
            same_source_id = norm(str(definition.get("novaSourceId", ""))) == norm(source_id)
            same_catalog_id = bool(catalog_id) and str(definition.get("novaCatalogId", "")).strip() == catalog_id
            source_alias = norm(source_id) in aliases
            catalog_alias = bool(catalog_key) and norm(catalog_key) in aliases
            if same_source_id or same_catalog_id or source_alias or catalog_alias:
                matches.append((definition_path, definition))

        # If all immutable identities and source aliases are absent, create a
        # dedicated stable Nova definition instead of fuzzy-matching unrelated
        # legacy cards (many Kadro definitions share generic aliases).
        created_definition = False
        if not matches:
            base_key = catalog_key or (
                "nova_" + re.sub(r"[^a-zA-Z0-9]+", "_", source_id).strip("_").lower()
            )
            target_key = base_key
            target_path = effects_dir / f"{target_key}.json"
            if target_path.exists():
                import hashlib
                digest = hashlib.sha1(source_id.encode("utf-8")).hexdigest()[:10]
                target_key = f"{base_key}_{digest}"
                target_path = effects_dir / f"{target_key}.json"
                suffix = 1
                while target_path.exists():
                    suffix += 1
                    target_key = f"{base_key}_{digest}_{suffix}"
                    target_path = effects_dir / f"{target_key}.json"

            target = {
                "id": target_key,
                "name": str(mapping.get("name_zh") or catalog_item.get("name") or source_id),
                "category": str(catalog_item.get("category_id") or "nova_other"),
                "description": str(mapping.get("notice_zh") or "使用 AM 原生参数与渲染实现；不代表与来源效果逐像素一致。"),
                "params": convert_shared_params(catalog_item.get("params", [])),
                "status": "pending",
                "aliases": list(dict.fromkeys(
                    [source_name, str(catalog_item.get("name") or ""), source_id]
                ))[:40],
                "novaSourceId": source_id,
                "novaCatalogId": catalog_id,
                "novaSourceName": source_name,
                "novaSourceCategory": str(catalog_item.get("source_category") or "other"),
            }
            target_path.write_text(
                json.dumps(target, ensure_ascii=False, indent=1) + "\n",
                encoding="utf-8",
            )
            index_path = effects_dir / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            if target_key not in index:
                index.append(target_key)
                index_path.write_text(
                    json.dumps(index, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8",
                )
            matches = [(target_path, target)]
            created_definition = True

        if len(matches) != 1:
            raise SystemExit(f"{source_id}: expected one Nova definition, found {len(matches)}")
        target_path, target = matches[0]

        # Source-converted Nova SkSL already came from the original XML and passed
        # the pinned AM compiler + uniform lint. Never overwrite it with a fallback
        # approximation or count it as a clean-room crosswalk adapter.
        if is_validated_source_sksl(target):
            target["status"] = "ok"
            target_path.write_text(json.dumps(target, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            continue
        # Older catalogues could retain a source-converted marker after a native
        # definition was replaced/trimmed. Such a marker is not proof of runnable
        # SkSL; clear it and let the normal existing-native/pending path decide.
        clear_stale_source_sksl_metadata(target)

        # Keep a pre-existing native renderer/parameter schema when one exists.
        # Otherwise use the explicit clean-room MIT SkSL adapter. In both cases
        # retain the stable Nova source identity and expose the layout-native UI.
        already_native = bool(target.get("native") is True or target.get("sksl"))
        if not already_native:
            for key in ("category", "params", "sksl", "native", "author", "licence", "license", "source", "sourceCommit"):
                if key in adapter:
                    target[key] = adapter[key]
        target["name"] = str(mapping.get("name_zh") or adapter.get("name") or target.get("name"))
        attach_shared_source_metadata(target, catalog_item)
        target["description"] = (
            str(target.get("description") or adapter.get("description") or "")
            + " "
            + str(mapping.get("notice_zh") or "此入口沿用 AM 原生渲染器与参数；兼容映射并非来源效果逐像素复刻。")
        )
        target["status"] = "ok"
        previous_source_id = str(target.get("novaSourceId", "")).strip()
        target["novaSourceId"] = source_id
        target["novaCompatibleAdapter"] = adapter_key
        source_sksl_validated = has_validated_source_sksl_payload(target)
        target["novaCompatibilityKind"] = (
            "source-converted-sksl"
            if source_sksl_validated
            else (
                "reused-existing-native"
                if already_native
                else str(mapping.get("compatibility_kind") or "clean-room-mit-approximation")
            )
        )
        target["novaAdapterFamily"] = str(mapping.get("adapter_family") or "kadro")
        target["novaCapCraftLicense"] = str(mapping.get("capcraft_license") or "MIT")
        target["novaAmRendererOrigin"] = (
            "converted-native-sksl"
            if source_sksl_validated
            else ("existing-absentmotion-native" if already_native else "crosswalk-adapter")
        )
        target["aliases"] = list(dict.fromkeys(
            [str(x) for x in target.get("aliases", []) if x]
            + [str(x) for x in adapter.get("aliases", []) if x]
            + ([previous_source_id] if previous_source_id and previous_source_id != source_id else [])
            + [source_id]
        ))[:50]
        if not target.get("native") and (not target.get("sksl") or not target.get("params")):
            raise SystemExit(f"{source_id}: native AM adapter did not provide renderer and controls")
        target_path.write_text(json.dumps(target, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        linked.append(source_id)

    source_id_set = set(source_ids)
    native_renderable_source_ids: set[str] = set()
    for path in effects_dir.glob("*.json"):
        try:
            definition = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(definition, dict):
            continue
        source_id = str(definition.get("novaSourceId", "")).strip()
        if (
            source_id in source_id_set
            and definition.get("status", "ok") != "pending"
            and (definition.get("native") is True or bool(definition.get("sksl")))
        ):
            native_renderable_source_ids.add(source_id)

    return {
        "native_adapter_links": len(linked),
        "native_adapter_source_ids": linked,
        "native_renderable_entries": len(native_renderable_source_ids),
        "reused_existing_native_entries": len(native_renderable_source_ids - set(linked)),
        "pending_not_runnable_in_am_yet": len(source_id_set - native_renderable_source_ids),
        "crosswalk_file": crosswalk_path.name,
    }

def apply_native_am_sksl_conversion(
    effects_dir: Path,
    catalog_items: list[dict],
    converter_dir: Path,
) -> dict:
    """Attach only SkSL definitions that passed the pinned native AM compiler/lint job."""
    if os.environ.get("NOVA_AM_SKSL_VALIDATED") != "1":
        raise SystemExit("Refusing to mark Nova effects runnable without a successful native SkSL validation gate.")

    report_path = converter_dir.parent / "convert.json"
    if not report_path.is_file():
        raise SystemExit(f"AM SkSL conversion report is missing: {report_path}")
    report_rows = json.loads(report_path.read_text(encoding="utf-8"))
    # The upstream converter decodes hexadecimal aliases before writing convert.json.
    # The source catalogue keeps those alias IDs immutable, so several converter rows
    # can legitimately share one decoded engine ID. Join by the original XML filename.
    by_file = {}
    for row in report_rows:
        source_file = str(row.get("file", "")).strip().casefold()
        if not source_file:
            continue
        if source_file in by_file:
            raise SystemExit(f"AM SkSL converter produced duplicate source filenames: {source_file}")
        by_file[source_file] = row

    expected = {
        str(item.get("source_id", "")).strip().casefold(): item
        for item in catalog_items
        if item.get("source_id")
    }
    if len(expected) != len(catalog_items):
        raise SystemExit("The shared Nova visual catalogue contains missing or duplicate source IDs")
    expected_files = [
        str(item.get("source_file", "")).strip().casefold()
        for item in catalog_items
    ]
    if any(not value for value in expected_files) or len(set(expected_files)) != len(expected_files):
        raise SystemExit("The shared Nova catalogue is missing unique source filenames required for AM SkSL matching")

    linked: dict[str, Path] = {}
    index_path = effects_dir / "index.json"
    if not index_path.is_file():
        raise SystemExit("AM EffectCatalog index is missing before native SkSL import")
    indexed_keys = json.loads(index_path.read_text(encoding="utf-8"))
    for key in indexed_keys:
        path = effects_dir / f"{key}.json"
        if not path.is_file():
            continue
        try:
            definition = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        source_id = str(definition.get("novaSourceId", "")).strip().casefold()
        if clear_stale_source_sksl_metadata(definition):
            path.write_text(json.dumps(definition, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        if source_id and source_id in expected:
            if source_id in linked:
                raise SystemExit(f"Duplicate indexed AM definitions exist for Nova source ID {source_id}")
            linked[source_id] = path

    converted = 0
    preserved_native = 0
    missing_conversion = 0
    converted_ids: list[str] = []
    for source_identity, item in expected.items():
        source_file = str(item.get("source_file", "")).strip().casefold()
        row = by_file.get(source_file)
        if row:
            expected_xml_id = str(item.get("source_xml_id") or item.get("source_id") or "").strip().casefold()
            converter_xml_id = str(row.get("source_id", "")).strip().casefold()
            if not expected_xml_id or converter_xml_id != expected_xml_id:
                raise SystemExit(
                    f"{item.get('source_id')}: converter XML identity {converter_xml_id!r} "
                    f"does not match source metadata {expected_xml_id!r} for {source_file}"
                )
        if not row or row.get("status") != "converted":
            missing_conversion += 1
            continue

        key = str(row.get("key", "")).strip()
        source_definition = converter_dir / f"{key}.json"
        if not key or not source_definition.is_file():
            raise SystemExit(f"{item.get('source_id')}: validated AM SkSL definition is missing")
        native = json.loads(source_definition.read_text(encoding="utf-8"))
        shader = native.get("sksl")
        params = native.get("params")
        if not isinstance(shader, str) or not shader.strip() or not isinstance(params, list):
            raise SystemExit(f"{item.get('source_id')}: converted AM definition has no SkSL or parameters")
        if native.get("licence") != "MIT" or native.get("author") != "ArtCraft Team and the EffectCraft contributors":
            raise SystemExit(f"{item.get('source_id')}: AM conversion lost the source archive's MIT attribution")

        target_path = linked.get(source_identity)
        if target_path is None:
            raise SystemExit(f"{item.get('source_id')}: the shared AM metadata card was not indexed before renderer conversion")
        target = json.loads(target_path.read_text(encoding="utf-8"))
        if target.get("native") is True or (target.get("sksl") and target.get("status", "ok") != "pending"):
            # A previously validated AM-native definition wins over a regenerated approximation.
            preserved_native += 1
            continue

        source_id = str(item["source_id"])
        # Preserve the canonical NE schema/category beside the AM-native schema.
        # AM params remain the actual SkSL uniform contract; source params are retained
        # separately so Ae/AM/CapCraft can reconcile the same stable source ID.
        target["novaSourceId"] = source_id
        target["novaSourceName"] = str(item.get("name") or target.get("name") or "")
        target["novaSourceCategoryId"] = str(item.get("category_id") or "nova_other")
        target["novaSourceCategoryLabel"] = str(item.get("category_label") or "Nova · 其他")
        target["novaSourceCategory"] = str(item.get("source_category") or "other")
        target["novaSourceParams"] = item.get("params", [])
        target["novaSourceStage"] = str(item.get("source_stage") or "")
        target["novaSourceImplementation"] = str(item.get("source_implementation") or "")
        target["novaSourcePassCount"] = int(item.get("pass_count") or 0)
        target["params"] = params
        target["sksl"] = shader
        target["category"] = str(item.get("category_id") or target.get("category") or "other")
        target["description"] = str(
            item.get("notice_zh")
            or target.get("description")
            or "由 Nova 原始 GLSL 转换并通过 AM SkSL 编译验证。"
        )
        for field in ("passes", "images", "repeat", "when"):
            if field in native:
                target[field] = native[field]
            else:
                target.pop(field, None)
        for field in ("presets", "also", "shortcuts"):
            if field in native:
                target[field] = native[field]
        target["status"] = "ok"
        target["author"] = native["author"]
        target["licence"] = native["licence"]
        target["novaSourceId"] = source_id
        target["novaConversionDefinitionKey"] = key
        target["novaCompatibilityKind"] = "source-converted-sksl"
        target["novaAmRendererOrigin"] = "converted-native-sksl"
        target["novaSkSLValidated"] = True
        target["novaSourceLicense"] = "MIT"
        target_path.write_text(json.dumps(target, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        converted += 1
        converted_ids.append(source_id)

    licence_source = converter_dir.parent / "NOVA-EFFECTS-MIT-LICENSE.txt"
    if not licence_source.is_file():
        # The main APK workflow may provide the extracted source root directly.
        licence_source = Path(os.environ.get("NOVA_SOURCE_ROOT", "")) / "LICENSE"
    if not licence_source.is_file():
        raise SystemExit("The Nova archive MIT licence is missing from the AM import build.")
    licence_dir = effects_dir / "licenses"
    licence_dir.mkdir(parents=True, exist_ok=True)
    licence_target = licence_dir / "NOVA-EFFECTS-MIT.txt"
    licence_target.write_bytes(licence_source.read_bytes())

    return {
        "native_sksl_converted_entries": converted,
        "native_sksl_preserved_existing_entries": preserved_native,
        "visual_rows_without_native_sksl_conversion": missing_conversion,
        "native_sksl_source_ids": converted_ids,
        "native_sksl_validation_gate": "passed",
        "native_sksl_attribution": "MIT / ArtCraft Team and the EffectCraft contributors",
    }


def main() -> int:
    root = Path(os.environ.get("ABSENTMOTION_DIR", "")).resolve()
    shared_path = Path(os.environ.get("NOVA_CATALOG_JSON", "")).resolve()
    effects = root / "shared/assets/effects"
    index_path = effects / "index.json"
    if not shared_path.is_file() or not index_path.is_file():
        raise SystemExit(f"Shared Nova metadata catalogue or AbsentMotion EffectCatalog missing: {shared_path} / {index_path}")

    shared = json.loads(shared_path.read_text(encoding="utf-8"))
    items = shared.get("entries", [])
    if not isinstance(items, list):
        raise SystemExit("Shared Nova catalogue has no entries array")

    index = json.loads(index_path.read_text(encoding="utf-8"))
    old_ids, old_names, old_aliases, already_imported, existing_nova_keys = existing_names(effects, index)
    # Keep an audit trail for source-ID collisions and any previously Nova-tagged
    # definitions that disappear during this import pass.
    initial_nova_source_ids = set(already_imported)
    source_id_occurrences: dict[str, list[str]] = {}
    for catalog_item in items:
        raw_id = str(catalog_item.get("source_id", "")).strip()
        if raw_id:
            source_id_occurrences.setdefault(norm(raw_id), []).append(raw_id)
    source_identity_collision_groups = {
        identity: sorted(set(values))
        for identity, values in sorted(source_id_occurrences.items())
        if len(set(values)) > 1
    }
    duplicate_source_id_counts = {
        raw_id: count
        for raw_id, count in sorted(
            (value, values.count(value))
            for values in source_id_occurrences.values()
            for value in set(values)
        )
        if count > 1
    }
    # The importer normalizes '-' to '_' in generated filenames. Compare against
    # both forms of every existing key so a legacy hyphenated JSON file cannot be
    # overwritten by a newly generated underscore key on the first pass.
    old_key_variants = {variant.casefold() for key in old_ids for variant in (key, key.replace("-", "_"))}
    # Source archives and older native definitions have used equivalent IDs
    # with different punctuation/casing. Compare canonical IDs for idempotence,
    # while preserving the original source_id verbatim in imported metadata.
    # Keep distinct source IDs distinct even when punctuation-stripping normalization collides.
    # For older imported definitions, allow a normalized match only when the current catalogue
    # has exactly one source ID in that normalized group; ambiguous groups require exact IDs.
    source_ids_by_norm: dict[str, set[str]] = {}
    for catalog_item in items:
        raw = str(catalog_item.get("source_id", "")).strip()
        if raw:
            source_ids_by_norm.setdefault(norm(raw), set()).add(raw.casefold())
    seen_source_ids_exact = {str(value).strip().casefold() for value in already_imported}
    seen_source_ids_norm = {norm(str(value)) for value in already_imported}
    new_defs, seen_names, categories = [], set(), {}
    reused_legacy: dict[str, dict] = {}
    # Populate the complete shared category set even on idempotent imports where every
    # Nova ID already exists in the AM EffectCatalog.
    for catalog_item in items:
        source_category = str(catalog_item.get("source_category") or "other")
        category_id = str(catalog_item.get("category_id") or ("nova_" + slug(source_category)))
        categories[category_id] = str(catalog_item.get("category_label") or (
            "Nova · " + CATEGORY_NAMES.get(source_category.lower(), CATEGORY_NAMES["other"])
        ))

    for item in items:
        source_id = str(item.get("source_id", "")).strip()
        if not source_id:
            continue
        source_identity = source_id.casefold()
        source_norm = norm(source_id)
        legacy_normalized_match = (
            len(source_ids_by_norm.get(source_norm, set())) == 1
            and source_norm in seen_source_ids_norm
        )
        if source_identity in seen_source_ids_exact or legacy_normalized_match:
            continue

        source_name = str(item.get("source_name") or source_id)
        # A legacy definition can be reused for only one Nova source ID.
        # The files are written after the loop, so the on-disk NovaSourceId is not
        # updated yet; without this reservation, multiple same-name entries can
        # all claim one legacy file and the last assignment silently wins.
        available_legacy_keys = sorted(
            (set(index) | {path.stem for path in effects.glob("*.json")})
            - set(reused_legacy)
        )
        legacy_matches = find_legacy_name_matches(
            effects, available_legacy_keys, source_name, source_id
        )
        if len(legacy_matches) == 1:
            legacy_key = legacy_matches[0]
            legacy_path = effects / f"{legacy_key}.json"
            legacy_definition = json.loads(legacy_path.read_text(encoding="utf-8"))
            legacy_definition["novaSourceId"] = source_id
            legacy_definition["novaCatalogId"] = str(item.get("id", ""))
            legacy_definition["novaSourceName"] = source_name
            attach_shared_source_metadata(legacy_definition, item)
            legacy_definition["novaCatalogId"] = str(item.get("id", ""))
            legacy_definition["novaSourceName"] = source_name
            legacy_definition["novaReuse"] = "exact-name-or-alias"
            reused_legacy[legacy_key] = legacy_definition
            already_imported.add(source_id)
            seen_source_ids_exact.add(source_identity)
            seen_source_ids_norm.add(source_norm)
            continue
        display_name = str(item.get("name") or source_name)
        raw_category = str(item.get("source_category") or "other")
        category = str(item.get("category_id") or ("nova_" + slug(raw_category)))
        categories[category] = str(item.get("category_label") or (
            "Nova · " + CATEGORY_NAMES.get(raw_category.lower(), CATEGORY_NAMES["other"])
        ))

        key = str(item.get("key") or ("nova_" + slug(source_id.replace(".", "_")))).replace("-", "_")
        # Never overwrite an existing JSON definition, including an unindexed legacy
        # definition or a Nova-tagged file found by the pre-import scan. Resolve every
        # filename collision deterministically from the immutable source ID.
        base_key = key
        if key.casefold() in old_key_variants or (effects / f"{key}.json").exists() or any(existing == key for existing, _ in new_defs) or key in reused_legacy:
            import hashlib
            digest = hashlib.sha1(source_id.encode("utf-8")).hexdigest()[:10]
            key = f"{base_key}_{digest}"
            collision = 1
            while key.casefold() in old_key_variants or (effects / f"{key}.json").exists() or any(existing == key for existing, _ in new_defs) or key in reused_legacy:
                collision += 1
                key = f"{base_key}_{digest}_{collision}"

        params = convert_shared_params(item.get("params", []))
        aliases = list(dict.fromkeys([source_name, source_id]))[:40]
        description = "已收录到统一效果目录。此条目目前仅供浏览；渲染后端需单独授权实现并验证后才能应用。"
        new_defs.append((key, {
            "id": key,
            "name": display_name,
            "category": category,
            "description": description,
            "params": params,
            "status": "pending",
            "aliases": aliases,
            "novaSourceId": source_id,
            "novaCatalogId": str(item.get("id", "")),
            "novaSourceCategory": raw_category,
            "novaSourceCategoryId": category,
            "novaSourceCategoryLabel": str(item.get("category_label") or categories[category]),
            "novaSourceParams": item.get("params", []),
            "novaSourceParameterCount": len(item.get("params", [])),
            "novaSourceStage": item.get("source_stage", ""),
            "novaImplementation": item.get("source_implementation", ""),
            "novaSourcePassCount": int(item.get("pass_count") or 0),
        }))
        # Prevent duplicate source IDs within the same catalogue pass.
        seen_source_ids_exact.add(source_identity)
        seen_source_ids_norm.add(source_norm)

    patch_category_source(root / "shared/kotlin/app/absentmotion/effects/EffectCatalog.kt", categories)
    patch_definition_source(root / "shared/kotlin/app/absentmotion/effects/EffectDefinition.kt")
    patch_browser_source(root / "shared/kotlin/app/absentmotion/ui/editor/effects/EffectBrowser.kt")

    zh_path = effects / "i18n/zh-CN.json"
    zh = json.loads(zh_path.read_text(encoding="utf-8"))
    zh.setdefault("categories", {}).update(categories)
    zh_path.write_text(json.dumps(zh, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # Reuse exact legacy matches in place; preserve their native renderer and parameter schema.
    for key, definition in reused_legacy.items():
        (effects / f"{key}.json").write_text(json.dumps(definition, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # Keep previously imported items on idempotent runs; never delete existing Nova IDs.
    for key, definition in new_defs:
        target = effects / f"{key}.json"
        if target.exists():
            existing = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(existing, dict) or str(existing.get("novaSourceId", "")).strip().casefold() != str(definition.get("novaSourceId", "")).strip().casefold():
                raise SystemExit(f"Refusing to overwrite an existing effect definition: {target}")
            # A matching source identity is already represented; preserve its native definition.
            continue
        target.write_text(json.dumps(definition, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # Re-scan after writing definitions. Some archives contain Nova-tagged legacy
    # JSON files that are not in index.json; the pre-import snapshot can miss files
    # whose Nova metadata is attached during this pass. The post-write scan is the
    # authoritative set for an idempotent second import.
    _, _, _, linked_nova_source_ids, linked_nova_keys = existing_names(effects, index)
    missing_initial_nova_source_ids = sorted(initial_nova_source_ids - linked_nova_source_ids)
    merged = list(dict.fromkeys(
        index + existing_nova_keys + linked_nova_keys + list(reused_legacy)
        + [key for key, _ in new_defs]
    ))
    index_path.write_text(json.dumps(merged, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # First install effects translated to genuine AM SkSL and accepted by the native
    # compiler + EffectCatalog uniform lint. All other rows remain browseable/pending.
    converter_dir_raw = os.environ.get("NOVA_AM_SKSL_DIR", "").strip()
    native_sksl_report = {}
    if converter_dir_raw:
        native_sksl_report = apply_native_am_sksl_conversion(
            effects, items, Path(converter_dir_raw).resolve()
        )

    # Existing clean-room/native adapters fill remaining source IDs without
    # replacing the validated source-converted SkSL definitions above.
    native_adapter_report = apply_cleanroom_native_crosswalk(effects, items)

    # Crosswalk reuse can attach one Nova source ID to an existing native Kadro
    # definition while the metadata importer has already created a pending Nova
    # card for the same source ID. Keep the real native definition in the browser
    # index and leave the duplicate JSON file untouched for data recovery.
    current_index = json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(current_index, list):
        raise SystemExit("AbsentMotion effect index is not a JSON array after import")
    expected_source_ids = {str(item.get("source_id", "")).strip().casefold() for item in items if item.get("source_id")}
    source_groups: dict[str, list[tuple[int, str, dict]]] = {}
    for position, key_value in enumerate(current_index):
        key = str(key_value)
        definition_path = effects / f"{key}.json"
        if not definition_path.is_file():
            continue
        try:
            definition = json.loads(definition_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(definition, dict):
            continue
        source_identity = str(definition.get("novaSourceId", "")).strip().casefold()
        if source_identity in expected_source_ids:
            source_groups.setdefault(source_identity, []).append((position, key, definition))

    duplicate_keys_to_unindex: set[str] = set()
    for source_identity, group in source_groups.items():
        if len(group) <= 1:
            continue
        renderable = [
            entry for entry in group
            if (entry[2].get("native") is True or bool(entry[2].get("sksl")))
            and entry[2].get("status", "ok") != "pending"
        ]
        if len(renderable) != 1:
            candidates = [
                {"key": key, "native": definition.get("native") is True,
                 "has_sksl": bool(definition.get("sksl")),
                 "status": definition.get("status", "ok"),
                 "adapter": definition.get("novaCompatibleAdapter")}
                for _, key, definition in group
            ]
            raise SystemExit(
                f"Duplicate Nova source ID {source_identity!r} has no unique verified native keeper: {candidates!r}"
            )
        keeper_key = renderable[0][1]
        duplicate_keys_to_unindex.update(key for _, key, _ in group if key != keeper_key)

    if duplicate_keys_to_unindex:
        current_index = [key for key in current_index if str(key) not in duplicate_keys_to_unindex]
        index_path.write_text(json.dumps(current_index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({
            "deduplicated_nova_index_keys": sorted(duplicate_keys_to_unindex),
            "preserved_native_json_files": True,
            "unique_nova_index_source_ids": sum(1 for group in source_groups.values() if group),
        }, ensure_ascii=False))

    # Re-read the final index: adapters may have appended native definitions,
    # and the dedupe above must be reflected in the import report.
    merged = json.loads(index_path.read_text(encoding="utf-8"))
    indexed_source_ids: list[str] = []
    shared_source_metadata_entries = 0
    shared_category_matches = 0
    shared_parameter_schema_matches = 0
    shared_by_id = {
        str(item.get("source_id", "")).strip().casefold(): item
        for item in items
        if str(item.get("source_id", "")).strip()
    }
    for key_value in merged:
        definition_path = effects / f"{key_value}.json"
        if not definition_path.is_file():
            continue
        try:
            definition = json.loads(definition_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(definition, dict) or not definition.get("novaSourceId"):
            continue
        source_identity = str(definition["novaSourceId"]).strip().casefold()
        indexed_source_ids.append(source_identity)
        source_item = shared_by_id.get(source_identity)
        if source_item is None:
            continue
        attach_shared_source_metadata(definition, source_item)
        if definition.get("status", "ok") == "pending":
            # Pending cards have no native renderer, so their visible controls come directly
            # from the same source parameter schema. Runnable native adapters keep their own.
            definition["params"] = convert_shared_params(source_item.get("params", []))
        definition_path.write_text(
            json.dumps(definition, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
        )
        shared_source_metadata_entries += 1
        shared_category_matches += int(definition.get("category") == source_item.get("category_id"))
        shared_parameter_schema_matches += int(
            definition.get("novaSourceParams") == source_item.get("params", [])
            and definition.get("novaSourceParameterCount") == len(source_item.get("params", []))
        )
    indexed_expected = [value for value in indexed_source_ids if value in expected_source_ids]
    if len(indexed_expected) != len(expected_source_ids) or set(indexed_expected) != expected_source_ids:
        raise SystemExit(
            f"Final AM index Nova identity mismatch: expected={len(expected_source_ids)}, indexed={len(indexed_expected)}, unique={len(set(indexed_expected))}"
        )

    total_imported = len(already_imported) + len(new_defs)
    report = {
        "source_catalog_entries": len(items),
        "unique_source_ids": len({value.casefold() for values in source_id_occurrences.values() for value in values}),
        "unique_normalized_source_ids": len(source_id_occurrences),
        "source_identity_collision_groups": source_identity_collision_groups,
        "duplicate_source_id_counts": duplicate_source_id_counts,
        "previously_imported_ids_missing_after_write": missing_initial_nova_source_ids,
        "new_entries": len(new_defs),
        "reused_legacy_entries": len(reused_legacy),
        "reused_legacy_ids": sorted(reused_legacy),
        "already_imported_from_nova": len(already_imported) - len(reused_legacy),
        "total_nova_entries": total_imported,
        "new_categories": len(categories),
        "shared_source_metadata_entries": shared_source_metadata_entries,
        "shared_category_matches": shared_category_matches,
        "shared_parameter_schema_matches": shared_parameter_schema_matches,
        **native_sksl_report,
        **native_adapter_report,
        "total_am_catalog": len(merged),
        "shared_catalog_file": shared_path.name,
    }
    (root / "NOVA-EFFECTS-IMPORT-REPORT.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
