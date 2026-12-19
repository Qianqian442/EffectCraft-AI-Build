#!/usr/bin/env python3
"""Inventory the reconstructed NovaEditor Android project and identify reusable native entry points."""
from __future__ import annotations
import argparse, json, re
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET

p=argparse.ArgumentParser()
p.add_argument("--source-root",type=Path,required=True)
p.add_argument("--output",type=Path,required=True)
a=p.parse_args()
root=a.source_root.resolve()
app=root/"app"
def read(rel):
    f=root/rel
    return f.read_text(encoding="utf-8",errors="replace") if f.is_file() else ""
def extract(pattern, text, flags=re.I):
    return sorted(set(re.findall(pattern,text,flags)))
files=[x for x in root.rglob("*") if x.is_file()]
ext=Counter(x.suffix.lower() or "[none]" for x in files)
cpp=sorted(str(x.relative_to(root)) for x in files if x.suffix.lower() in {".cpp",".cc",".c",".cxx"})
headers=sorted(str(x.relative_to(root)) for x in files if x.suffix.lower() in {".h",".hpp",".hh"})
shaders=sorted(str(x.relative_to(root)) for x in files if x.suffix.lower() in {".frag",".vert",".glsl",".comp"})
java=sorted(str(x.relative_to(root)) for x in files if x.suffix.lower() in {".java",".kt"})
gradle=read("app/build.gradle")+ "\n"+read("build.gradle")+ "\n"+read("settings.gradle")
manifest_text=read("app/src/main/AndroidManifest.xml")
cmake=read("app/src/main/cpp/CMakeLists.txt")
engine=[x for x in cpp+headers if "/cpp/engine/" in "/"+x or "/cpp/include/" in "/"+x]
jni=[x for x in cpp+headers if "/cpp/jni/" in "/"+x]
main_candidates=[x for x in java if re.search(r"(^|/)(MainActivity|NovaApp|Application|EditorActivity|HomeActivity)\.(java|kt)$",x,re.I)]
permissions=[]
manifest_root=None
if manifest_text:
    try:
        manifest_root=ET.fromstring(manifest_text)
        permissions=sorted({e.attrib.get("{http://schemas.android.com/apk/res/android}name","") for e in manifest_root.iter() if e.tag.endswith("uses-permission") and e.attrib.get("{http://schemas.android.com/apk/res/android}name")})
    except ET.ParseError:
        pass
report={
 "project_root":str(root),
 "file_count":len(files),
 "extension_counts":dict(ext.most_common()),
 "android_module_present":(app/"build.gradle").is_file() and (app/"src/main/AndroidManifest.xml").is_file(),
 "gradle":{
  "app_build_gradle_present":(app/"build.gradle").is_file(),
  "settings_present":(root/"settings.gradle").is_file(),
  "application_id":extract(r"applicationId\s+[\"']([^\"']+)",gradle),
  "min_sdk":extract(r"minSdk(?:Version)?\s+(?:[= ]\s*)?(\d+)",gradle),
  "target_sdk":extract(r"targetSdk(?:Version)?\s+(?:[= ]\s*)?(\d+)",gradle),
  "compile_sdk":extract(r"compileSdk(?:Version)?\s+(?:[= ]\s*)?(\d+)",gradle),
  "ndk_versions":extract(r"ndkVersion\s+[\"']([^\"']+)",gradle),
  "abi_filters":extract(r"(?:abiFilters|abiFilter)\s+([^\n]+)",gradle),
  "native_build_configured":bool(re.search(r"externalNativeBuild|cmake",gradle,re.I)),
 },
 "manifest":{
  "parse_ok":manifest_root is not None,
  "package":manifest_root.attrib.get("package") if manifest_root is not None else None,
  "permissions":permissions,
  "has_camera_permission":any("CAMERA" in x for x in permissions),
  "has_record_audio_permission":any("RECORD_AUDIO" in x for x in permissions),
  "activity_names":extract(r"<activity[^>]+android:name=[\"']([^\"']+)",manifest_text),
  "service_names":extract(r"<service[^>]+android:name=[\"']([^\"']+)",manifest_text),
 },
 "native":{
  "cpp_file_count":len(cpp),
  "header_file_count":len(headers),
  "shader_file_count":len(shaders),
  "engine_cpp_and_headers":engine,
  "jni_cpp_and_headers":jni,
  "jni_entry_source_present":(app/"src/main/cpp/jni/nova_engine_jni.cpp").is_file(),
  "cmake_file_present":(app/"src/main/cpp/CMakeLists.txt").is_file(),
  "cmake_libraries":extract(r"(?:add_library|target_link_libraries)\s*\(\s*([A-Za-z0-9_:+.-]+)",cmake),
  "shader_directories":sorted({str(Path(x).parent) for x in shaders}),
 },
 "java_source":{
  "java_or_kotlin_file_count":len(java),
  "main_entry_candidates":main_candidates,
  "discord_native_headers_present":any("discord" in x.lower() for x in jni),
  "generated_jni_header_count":len([x for x in jni if "gerado" in x.lower()]),
 },
 "integration_notes":[
  "Inventory only: it does not compile or execute any NovaEditor code.",
  "The Android app module and its permission/dependency surface must be isolated before extracting the native engine.",
  "Prefer the small native C++ engine, JNI bridge, and GLES shader/resource subsets; do not transplant the whole NovaEditor Activity/application layer into Ae.",
  "Camera/microphone permissions, Discord/WebRTC JNI, update/cloud/billing services require explicit feature-by-feature decisions before any app-level reuse."
 ]
}
a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({
 "files":report["file_count"],
 "android_module_present":report["android_module_present"],
 "gradle":report["gradle"],
 "cpp":len(cpp),"headers":len(headers),"shaders":len(shaders),"java_or_kotlin":len(java),
 "engine_cpp_and_headers":len(engine),"engine_files":engine,
 "jni_cpp_and_headers":len(jni),"jni_entry_source_present":report["native"]["jni_entry_source_present"],
 "cmake_libraries":report["native"]["cmake_libraries"],
 "manifest":{
  "package":report["manifest"]["package"],
  "has_camera_permission":report["manifest"]["has_camera_permission"],
  "has_record_audio_permission":report["manifest"]["has_record_audio_permission"],
  "permissions":permissions
 },
 "main_entry_candidates":main_candidates[:25]
},ensure_ascii=False,indent=2))
