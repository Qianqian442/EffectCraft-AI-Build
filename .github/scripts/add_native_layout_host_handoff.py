#!/usr/bin/env python3
"""Add the native editor Activity handoff to the generated Ae Android host.

This is the host-side half only: it exposes a JNI-callable launch method and a
pollable result queue. The actual AM/CapCraft Android modules must still be
included in the generated Gradle project before the intents can resolve.
"""
from __future__ import annotations
import os
from pathlib import Path

MARKER = "AE_NATIVE_LAYOUT_HOST_HANDOFF_V1"

def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)

def patch_java(path: Path) -> None:
    s = path.read_text(encoding="utf-8")
    if MARKER in s:
        return
    s = replace_once(
        s,
        "    private static final int REQ_FOLDER = 0x5046;\n",
        "    private static final int REQ_FOLDER = 0x5046;\n"
        "    // " + MARKER + "\n"
        "    private static final int REQ_NATIVE_LAYOUT = 0x5047;\n"
        "    private final ConcurrentLinkedQueue<String> nativeLayoutResults = new ConcurrentLinkedQueue<>();\n",
        "native layout request state",
    )
    s = replace_once(
        s,
        "    @Override\n    protected void onActivityResult(int requestCode, int resultCode, Intent data) {\n"
        "        super.onActivityResult(requestCode, resultCode, data);\n"
        "        if (requestCode != REQ_OPEN && requestCode != REQ_SAVE && requestCode != REQ_FOLDER) return;\n",
        "    @Override\n    protected void onActivityResult(int requestCode, int resultCode, Intent data) {\n"
        "        super.onActivityResult(requestCode, resultCode, data);\n"
        "        if (requestCode == REQ_NATIVE_LAYOUT) {\n"
        "            if (resultCode == RESULT_OK && data != null) {\n"
        "                String layout = data.getStringExtra(\"ae.layout.request\");\n"
        "                if (\"Ae\".equals(layout) || \"AM\".equals(layout) || \"CapCraft\".equals(layout)) {\n"
        "                    nativeLayoutResults.offer(layout);\n"
        "                }\n"
        "            }\n"
        "            return;\n"
        "        }\n"
        "        if (requestCode != REQ_OPEN && requestCode != REQ_SAVE && requestCode != REQ_FOLDER) return;\n",
        "native layout Activity result handling",
    )
    anchor = "    public String intentPoll() {\n        return intentPaths.poll();\n    }\n"
    methods = (
        "    // " + MARKER + ": launch a separately packaged native editor Activity.\n"
        "    // The target classes are resolved by the Android package manager at runtime.\n"
        "    public void openNativeLayout(String layout) {\n"
        "        if (!\"AM\".equals(layout) && !\"CapCraft\".equals(layout)) return;\n"
        "        final String className = \"AM\".equals(layout)\n"
        "                ? \"app.absentmotion.MainActivity\"\n"
        "                : \"io.github.artcraftandroid.capcraft.MainActivity\";\n"
        "        runOnUiThread(() -> {\n"
        "            try {\n"
        "                Intent intent = new Intent();\n"
        "                intent.setClassName(getPackageName(), className);\n"
        "                startActivityForResult(intent, REQ_NATIVE_LAYOUT);\n"
        "            } catch (Throwable error) {\n"
        "                Log.e(TAG, \"Could not open native \" + layout + \" editor\", error);\n"
        "                nativeLayoutResults.offer(\"ERROR:\" + layout + \":\" + error.getClass().getSimpleName());\n"
        "            }\n"
        "        });\n"
        "    }\n\n"
        "    public String pollNativeLayoutResult() {\n"
        "        return nativeLayoutResults.poll();\n"
        "    }\n\n"
    )
    s = replace_once(s, anchor, methods + anchor, "native layout host methods")
    path.write_text(s, encoding="utf-8")

def patch_rust(path: Path) -> None:
    s = path.read_text(encoding="utf-8")
    if MARKER in s:
        return
    anchor = "        pub fn request_open(&self, id: u64, multiple: bool) -> Result<(), String> {\n"
    methods = (
        "        // " + MARKER + ": native-editor Activity handoff.\n"
        "        pub fn open_native_layout(&self, layout: &str) -> Result<(), String> {\n"
        "            if layout != \"AM\" && layout != \"CapCraft\" {\n"
        "                return Err(format!(\"Unsupported native layout: {layout}\"));\n"
        "            }\n"
        "            self.vm.attach_current_thread(|env| -> jni::errors::Result<()> {\n"
        "                let activity_raw = self.app.activity_as_ptr() as jni::sys::jobject;\n"
        "                let activity = unsafe { env.as_cast_raw::<JObject>(&activity_raw)? };\n"
        "                let layout_obj = JObject::from(env.new_string(layout)?);\n"
        "                env.call_method(&*activity, jni_str!(\"openNativeLayout\"),\n"
        "                    jni_sig!(\"(Ljava/lang/String;)V\"), &[JValue::Object(&layout_obj)])?;\n"
        "                Ok(())\n"
        "            }).map_err(|e| e.to_string())\n"
        "        }\n\n"
        "        pub fn poll_native_layout_result(&self) -> Result<Option<String>, String> {\n"
        "            self.vm.attach_current_thread(|env| -> jni::errors::Result<Option<String>> {\n"
        "                let activity_raw = self.app.activity_as_ptr() as jni::sys::jobject;\n"
        "                let activity = unsafe { env.as_cast_raw::<JObject>(&activity_raw)? };\n"
        "                let value = env.call_method(&*activity, jni_str!(\"pollNativeLayoutResult\"),\n"
        "                    jni_sig!(\"()Ljava/lang/String;\"), &[])?.l()?;\n"
        "                if value.is_null() { return Ok(None); }\n"
        "                let value = JString::cast_local(env, value)?;\n"
        "                Ok(Some(value.try_to_string(env)?))\n"
        "            }).map_err(|e| e.to_string())\n"
        "        }\n\n"
    )
    s = replace_once(s, anchor, methods + anchor, "Rust JNI native layout bridge")
    path.write_text(s, encoding="utf-8")

def main() -> None:
    root = Path(os.environ.get("ARTCRAFT_BUILDER_DIR", str(Path(__file__).resolve().parents[2]))).resolve()
    prefix = Path("templates/android") if (root / "templates/android/SafActivity.java").is_file() else Path("vendor/android-builder/templates/android")
    java = root / prefix / "SafActivity.java"
    rust = root / prefix / "saf_bridge.rs"
    if not java.is_file() or not rust.is_file():
        raise SystemExit("Android builder Java/Rust bridge templates are missing")
    patch_java(java)
    patch_rust(rust)
    for path in (java, rust):
        if MARKER not in path.read_text(encoding="utf-8"):
            raise SystemExit(f"Native layout host marker missing: {path}")
    print("Ae host now exposes JNI launch/poll methods for AM and CapCraft Activity handoff.")
    print("The editor modules, manifest declarations, and UI caller are not included by this patch.")

if __name__ == "__main__":
    main()
