#!/usr/bin/env python3
"""Package the original NovaEditor effect engine slice and index implementation coverage."""
from __future__ import annotations
import hashlib, json, re, zipfile
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path("novaeditor-source-reconstructed/NovaEditor-0.1128.0")
OUT = Path("novaeditor-effect-engine-source-slice.zip")
INDEX = Path("novaeditor-effect-source-index.json")
if not ROOT.is_dir():
    raise SystemExit(f"Reconstructed project not found: {ROOT}")

selected: dict[str, Path] = {}
def add(path: Path):
    if path.is_file():
        rel = path.relative_to(ROOT).as_posix()
        selected[rel] = path

# Original C++ engine and its public headers; keep the JNI bridge as a separate boundary.
for rel in (
    "app/src/main/cpp/CMakeLists.txt",
    "app/src/main/cpp/engine",
    "app/src/main/cpp/include",
    "app/src/main/cpp/jni/nova_engine_jni.cpp",
    "app/src/main/AndroidManifest.xml",
    "app/build.gradle",
    "app/proguard-rules.pro",
    "build.gradle",
    "settings.gradle",
    "gradle/wrapper/gradle-wrapper.properties",
    "LICENSE",
    "NOTICE",
):
    path = ROOT / rel
    if path.is_dir():
        for f in path.rglob("*"):
            add(f)
    else:
        add(path)

# Effect XML, JS controller sources, GLSL, textures, LUTs, models and parameter assets.
assets = ROOT / "app/src/main/assets"
if assets.is_dir():
    for f in assets.rglob("*"):
        add(f)

# Only editor/effect/renderer JNI-facing Java source from Nova's own package is included here.
java_root = ROOT / "app/src/main/java/com/novaeditor"
keywords = re.compile(r"(effect|shader|render|timeline|curve|parameter|parametro|efeito|linha|native|gles|opengl|composition|composicao|frame|editor)", re.I)
if java_root.is_dir():
    for f in java_root.rglob("*.java"):
        if keywords.search(f.name) or f.name in {"MainActivity.java", "NovaApp.java"}:
            add(f)
for p in ROOT.rglob("*LICENSE*"):
    if p.is_file():
        add(p)
for p in ROOT.rglob("*NOTICE*"):
    if p.is_file():
        add(p)

# Build a detailed, truthful inventory. Catalog metadata and effect XML parsing are kept separate.
xml_roots = [p for p in assets.rglob("*") if p.is_dir() and ("effect" in p.name.lower() or "preset" in p.name.lower())]
effect_xmls = sorted({f for d in xml_roots for f in d.rglob("*.xml")})
all_xml = sorted(assets.rglob("*.xml")) if assets.is_dir() else []
scripts = sorted(assets.rglob("*.js")) + sorted(assets.rglob("*.mjs")) if assets.is_dir() else []
shader_files = sorted(f for f in assets.rglob("*") if f.suffix.lower() in {".frag",".vert",".glsl",".comp"}) if assets.is_dir() else []
effect_rows=[]
parse_errors=[]
stage_counts=Counter()
param_counts=Counter()
pass_counts=Counter()
has_js=0
has_shader=0
for f in effect_xmls:
    try:
        raw=f.read_bytes()
        root=ET.fromstring(raw)
        stage=(root.get("stage") or "unspecified").lower()
        stage_counts[stage]+=1
        shader=(root.findtext("shader") or "").strip()
        if shader: has_shader+=1
        ps=root.find("passes")
        passes=len(list(ps)) if ps is not None else 0
        pass_counts[str(passes)]+=1
        params=root.find("params")
        ctrls=[n for n in list(params) if n.tag.lower() not in {"texture","section","tip"}] if params is not None else []
        for n in ctrls: param_counts[n.tag.lower()]+=1
        effect_rows.append({
          "xml":f.relative_to(ROOT).as_posix(),
          "id":root.get("id") or root.get("name") or f.stem,
          "stage":stage,"pass_count":passes,"shader_embedded":bool(shader),
          "parameter_count":len(ctrls),
          "parameter_types":[n.tag.lower() for n in ctrls],
          "texture_inputs":[dict(n.attrib) for n in (list(params) if params is not None else []) if n.tag.lower()=="texture"],
          "shader_chars":len(shader),
        })
    except Exception as e:
        parse_errors.append({"xml":f.relative_to(ROOT).as_posix(),"error":str(e)[:200]})

# Catalog files in the source APK project, if present.
catalogs=[]
for f in assets.rglob("*.json") if assets.is_dir() else []:
    if "catalog" in f.name.lower() or "effect" in f.name.lower():
        try:
            obj=json.loads(f.read_text(encoding="utf-8"))
            if isinstance(obj,list):
                catalogs.append({"path":f.relative_to(ROOT).as_posix(),"rows":len(obj),"shape":"array"})
            elif isinstance(obj,dict):
                entries=obj.get("entries") or obj.get("effects") or []
                catalogs.append({"path":f.relative_to(ROOT).as_posix(),"rows":len(entries) if isinstance(entries,list) else None,"shape":"object","keys":list(obj)[:20]})
        except Exception:
            continue

file_rows=[]
total=0
for rel,p in sorted(selected.items()):
    size=p.stat().st_size; total+=size
    file_rows.append({"path":rel,"size":size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
index={
 "source":"NovaEditor-0.1128.0",
 "archive_parts":8,
 "selected_file_count":len(selected),
 "selected_uncompressed_bytes":total,
 "cpp_engine_files":[x["path"] for x in file_rows if "/cpp/engine/" in "/"+x["path"] or "/cpp/include/" in "/"+x["path"]],
 "jni_bridge_files":[x["path"] for x in file_rows if "nova_engine_jni.cpp" in x["path"]],
 "assets_file_count":sum(1 for x in file_rows if x["path"].startswith("app/src/main/assets/")),
 "effect_xml_file_count":len(effect_xmls),
 "all_android_asset_xml_file_count":len(all_xml),
 "effect_xml_parse_errors":parse_errors,
 "effect_stage_counts":dict(stage_counts),
 "effect_pass_count_distribution":dict(pass_counts),
 "effect_parameter_type_counts":dict(param_counts),
 "effect_xml_with_embedded_shader":has_shader,
 "javascript_controller_files":len(scripts),
 "glsl_shader_files":len(shader_files),
 "catalog_files":catalogs,
 "effects":effect_rows,
 "selected_files":file_rows,
 "limitations":[
   "Source slice packages the original engine inputs for review; it does not itself integrate them into Ae.",
   "An XML effect record is not proof of a runnable renderer. Script controllers, pass graphs, external resources, vertex/compute stages and 3D assets need matching runtime support.",
   "The full NovaEditor app manifest and launcher are included for audit context only; they must not be transplanted wholesale into Ae."
 ]
}
INDEX.write_text(json.dumps(index,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
with zipfile.ZipFile(OUT,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for rel,p in sorted(selected.items()):
        z.write(p,arcname="NovaEditor-0.1128.0/"+rel)
    z.write(INDEX,arcname=INDEX.name)
print(json.dumps({
 "slice_zip":str(OUT),"slice_bytes":OUT.stat().st_size,
 "selected_files":len(selected),"uncompressed_bytes":total,
 "cpp_engine_files":len(index["cpp_engine_files"]),
 "effect_xml_files":len(effect_xmls),
 "effect_xml_parse_errors":len(parse_errors),
 "effect_xml_shader_count":has_shader,
 "js_controller_files":len(scripts),"glsl_shader_files":len(shader_files),
 "effect_pass_count_distribution":dict(pass_counts),
 "catalog_files":catalogs
},ensure_ascii=False,indent=2))
