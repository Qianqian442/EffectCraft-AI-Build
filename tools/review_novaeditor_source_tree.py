#!/usr/bin/env python3
"""Read-only architectural inventory of reconstructed NovaEditor Android source."""
from __future__ import annotations
import json
import re
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET

root = Path("novaeditor-source-reconstructed/NovaEditor-0.1128.0")
if not root.is_dir():
    raise SystemExit(f"Reconstructed source tree missing: {root}")

files = [p for p in root.rglob("*") if p.is_file()]
ext = Counter(p.suffix.lower() or "[no extension]" for p in files)
cpp = sorted(p for p in files if p.suffix.lower() in {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx"})
java = [p for p in files if p.suffix.lower() in {".java", ".kt"}]
xmls = [p for p in files if p.suffix.lower() == ".xml"]
licenses = [p.relative_to(root).as_posix() for p in files if re.search(r"(^|/)(license|licence|notice|copying)(\.|$)", p.name, re.I)]
manifest_path = root / "app/src/main/AndroidManifest.xml"
gradle_path = root / "app/build.gradle"
settings_path = root / "settings.gradle"
cmake_path = root / "app/src/main/cpp/CMakeLists.txt"

def read(path):
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""

manifest_text = read(manifest_path)
gradle_text = read(gradle_path)
settings_text = read(settings_path)
cmake_text = read(cmake_path)
manifest = {"parse_ok": False, "permissions": [], "activities": [], "services": [], "receivers": [], "providers": []}
if manifest_text:
    try:
        tree = ET.fromstring(manifest_text)
        manifest["parse_ok"] = True
        android = "{http://schemas.android.com/apk/res/android}"
        for node in tree:
            tag = node.tag.split("}")[-1]
            if tag.startswith("uses-permission"):
                manifest["permissions"].append(node.attrib.get(android + "name", ""))
            elif tag in {"application"}:
                for child in node:
                    ctag = child.tag.split("}")[-1]
                    if ctag in {"activity", "activity-alias", "service", "receiver", "provider"}:
                        manifest[{"activity":"activities","activity-alias":"activities","service":"services","receiver":"receivers","provider":"providers"}[ctag]].append(child.attrib.get(android + "name", ""))
    except ET.ParseError as exc:
        manifest["parse_error"] = str(exc)

jni_exports = []
jni_files = []
native_loads = []
native_declarations = []
for path in files:
    if path.suffix.lower() not in {".java", ".kt", ".c", ".cc", ".cpp", ".h", ".hpp"}:
        continue
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        continue
    rel = path.relative_to(root).as_posix()
    if "JNIEXPORT" in content or "Java_" in content:
        jni_files.append(rel)
        jni_exports.extend(re.findall(r"JNIEXPORT\s+[^;{]+?\b(Java_[A-Za-z0-9_]+)\s*\(", content))
    native_loads.extend((rel, x) for x in re.findall(r'System\.loadLibrary\(\s*"([^"]+)"\s*\)', content))
    native_declarations.extend((rel, x) for x in re.findall(r"\bnative\s+[^;{]+?\b([A-Za-z_$][\w$]*)\s*\(", content))

cpp_inventory = [p.relative_to(root).as_posix() for p in cpp]
cmake_sources = re.findall(r"(?m)^\s*(?:\$\{CMAKE_CURRENT_SOURCE_DIR\}/)?([^\s)]+\.(?:c|cc|cpp|cxx))\s*$", cmake_text)
key = [
    "app/src/main/cpp/engine/efeito.cpp",
    "app/src/main/cpp/engine/linha_do_tempo.cpp",
    "app/src/main/cpp/engine/curva.cpp",
    "app/src/main/cpp/engine/parametros.cpp",
    "app/src/main/cpp/engine/shader.cpp",
    "app/src/main/cpp/engine/xml_min.cpp",
    "app/src/main/cpp/CMakeLists.txt",
    "app/src/main/AndroidManifest.xml",
    "app/build.gradle",
    "settings.gradle",
    "build.gradle",
    "gradle/wrapper/gradle-wrapper.properties",
]
key_info = {}
for item in key:
    p = root / item
    if p.is_file():
        content = read(p)
        key_info[item] = {"bytes": p.stat().st_size, "lines": len(content.splitlines()), "preview": content.splitlines()[:55]}

readme = read(root / "README.md")
all_text_files = [p for p in files if p.suffix.lower() in {".gradle", ".kts", ".properties", ".toml", ".xml", ".md", ".txt"}]
risk_terms = Counter()
for p in all_text_files:
    try:
        s = p.read_text(encoding="utf-8", errors="replace").lower()
    except OSError:
        continue
    for term in ("com.android.billingclient", "firebase", "discord", "camera", "record_audio", "ads", "crashlytics", "update"):
        if term in s:
            risk_terms[term] += 1

report = {
    "source_root": str(root),
    "total_files": len(files),
    "extension_counts": dict(ext.most_common()),
    "native_c_cpp_h_files": len(cpp),
    "native_file_inventory": cpp_inventory,
    "java_and_kotlin_files": len(java),
    "xml_files": len(xmls),
    "effect_xml_files": len(list((root / "app/src/main/assets").rglob("*.xml"))) if (root / "app/src/main/assets").exists() else 0,
    "manifest": manifest,
    "gradle": {
        "settings_present": settings_path.is_file(),
        "app_build_present": gradle_path.is_file(),
        "android_gradle_plugin": re.findall(r"com\.android\.application[^\n]*version[^\n]*", settings_text + "\n" + gradle_text)[:8],
        "sdk_versions": re.findall(r"(?:compileSdk|targetSdk|minSdk)\s*(?:=\s*)?\(?\s*([0-9]+)", gradle_text),
        "ndk_versions": re.findall(r"ndkVersion\s*(?:=\s*)?[\"']([^\"']+)", gradle_text),
        "abi_filters": re.findall(r"(?:abiFilters|abiFilters\.addAll)\s*[^\n]*", gradle_text)[:10],
        "dependencies": [x.strip() for x in gradle_text.splitlines() if re.search(r"\b(implementation|api|runtimeOnly|compileOnly)\s*\(", x)][:100],
    },
    "cmake": {
        "present": cmake_path.is_file(),
        "lines": len(cmake_text.splitlines()),
        "declared_source_files": cmake_sources,
        "preview": cmake_text.splitlines()[:120],
    },
    "jni": {
        "jni_source_files": sorted(set(jni_files)),
        "jni_exports": sorted(set(jni_exports)),
        "java_native_declarations": native_declarations[:120],
        "system_load_library_calls": native_loads[:120],
    },
    "license_notice_paths": licenses,
    "risk_term_file_counts": dict(risk_terms),
    "key_file_previews": key_info,
    "integration_assessment": [
        "This is an inventory of the original Android application and C++/JNI modules, not a successful integration into Ae.",
        "Compare Android Activities, services, permissions, native library loading, Gradle dependencies and CMake targets with the Ae builder before selecting components.",
        "Do not transplant the NovaEditor Application or launcher wholesale; isolate reusable engine sources and retain their required notices.",
    ],
}
Path("novaeditor-source-architecture-review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({
    "total_files": report["total_files"],
    "native_c_cpp_h_files": report["native_c_cpp_h_files"],
    "java_and_kotlin_files": report["java_and_kotlin_files"],
    "xml_files": report["xml_files"],
    "manifest_parse_ok": manifest["parse_ok"],
    "permissions": manifest["permissions"],
    "activities": manifest["activities"],
    "services": manifest["services"],
    "jni_export_count": len(set(jni_exports)),
    "jni_source_files": len(set(jni_files)),
    "cmake_present": cmake_path.is_file(),
    "cmake_lines": len(cmake_text.splitlines()),
    "license_notice_paths": licenses,
}, ensure_ascii=False, indent=2))
