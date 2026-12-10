#!/usr/bin/env python3
"""Add a safe Android SAF reference-video attachment to Ae's existing AI assistant."""
from __future__ import annotations

import os
from pathlib import Path

MARKER = "EFFECTCRAFT_AI_REFERENCE_VIDEO_V1"


def once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one insertion point, found {count}")
    return source.replace(old, new, 1)


JAVA_REFERENCE_METHODS = r"""
    // EFFECTCRAFT_AI_REFERENCE_VIDEO_V1
    public static void openAiReferenceVideoPicker() {
        __CLASS__ activity = aiActivity.get();
        if (activity == null) return;
        activity.runOnUiThread(() -> {
            try {
                Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                pick.addCategory(Intent.CATEGORY_OPENABLE);
                pick.setType("video/*");
                pick.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION |
                              Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
                activity.startActivityForResult(pick, REQ_AI_REFERENCE_VIDEO);
            } catch (Exception error) {
                activity.aiReferenceVideoResult = activity.referenceVideoError(
                    "无法打开系统视频选择器：" + error.getClass().getSimpleName());
            }
        });
    }

    public static String pollAiReferenceVideo() {
        __CLASS__ activity = aiActivity.get();
        if (activity == null) return null;
        String result = activity.aiReferenceVideoResult;
        activity.aiReferenceVideoResult = null;
        return result;
    }

    public static void clearAiReferenceVideo() {
        __CLASS__ activity = aiActivity.get();
        if (activity == null) return;
        activity.runOnUiThread(() -> {
            java.io.File previous = activity.aiReferenceVideoFile;
            activity.aiReferenceVideoFile = null;
            activity.aiReferenceVideoResult = null;
            if (previous != null && previous.exists() && !previous.delete()) {
                Log.w(TAG, "Could not delete the cached AI reference video.");
            }
        });
    }


    private String referenceVideoError(String message) {
        try {
            return new org.json.JSONObject().put("status", "error")
                .put("message", message == null ? "参考视频处理失败。" : message).toString();
        } catch (Exception ignored) {
            return "{\"status\":\"error\"}";
        }
    }

    private void handleAiReferenceVideoResult(int resultCode, Intent data) {
        if (resultCode != RESULT_OK || data == null || data.getData() == null) {
            aiReferenceVideoResult = "{\"status\":\"cancelled\"}";
            return;
        }

        final Uri uri = data.getData();
        final String mime = getContentResolver().getType(uri);
        if (mime == null || !mime.toLowerCase(java.util.Locale.ROOT).startsWith("video/")) {
            aiReferenceVideoResult = referenceVideoError("所选文件不是受支持的视频。");
            return;
        }
        try {
            if ((data.getFlags() & Intent.FLAG_GRANT_READ_URI_PERMISSION) != 0) {
                getContentResolver().takePersistableUriPermission(
                    uri, data.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION |
                                            Intent.FLAG_GRANT_WRITE_URI_PERMISSION));
            }
        } catch (Exception ignored) {
            // Some document providers grant temporary read access only; copy immediately below.
        }

        aiReferenceVideoResult = null;

        new Thread(() -> {
            java.io.File temporary = null;
            try {
                final long maxBytes = 512L * 1024L * 1024L;
                String displayName = "参考视频";
                long declaredSize = -1L;
                try (android.database.Cursor cursor = getContentResolver().query(
                        uri, null, null, null, null)) {
                    if (cursor != null && cursor.moveToFirst()) {
                        int nameColumn = cursor.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME);
                        int sizeColumn = cursor.getColumnIndex(android.provider.OpenableColumns.SIZE);
                        if (nameColumn >= 0) displayName = cursor.getString(nameColumn);
                        if (sizeColumn >= 0 && !cursor.isNull(sizeColumn)) declaredSize = cursor.getLong(sizeColumn);
                    }
                }
                if (declaredSize > maxBytes) {
                    throw new IllegalArgumentException("参考视频超过 512 MB 上限，请先剪短或压缩视频。");
                }

                android.media.MediaMetadataRetriever retriever =
                    new android.media.MediaMetadataRetriever();
                long durationMs;
                int width;
                int height;
                int rotation;
                java.util.ArrayList<Long> sceneCuts = new java.util.ArrayList<>();
                int sampledFrames = 0;
                try {
                    retriever.setDataSource(this, uri);
                    durationMs = parseAiReferenceLong(retriever.extractMetadata(
                        android.media.MediaMetadataRetriever.METADATA_KEY_DURATION), 0L);
                    width = (int) parseAiReferenceLong(retriever.extractMetadata(
                        android.media.MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH), 0L);
                    height = (int) parseAiReferenceLong(retriever.extractMetadata(
                        android.media.MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT), 0L);
                    rotation = (int) parseAiReferenceLong(retriever.extractMetadata(
                        android.media.MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION), 0L);

                    // dHash-style sampling estimates shot rhythm; it does not identify people,
                    // objects, actions, locations, text or visual style semantics.
                    if (durationMs > 0L) {
                        long interval = Math.max(500L, durationMs / 24L);
                        long previousHash = 0L;
                        boolean havePrevious = false;
                        for (long timeMs = 0L; timeMs < durationMs && sampledFrames < 24; timeMs += interval) {
                            android.graphics.Bitmap frame = null;
                            try {
                                frame = retriever.getScaledFrameAtTime(
                                    timeMs * 1000L,
                                    android.media.MediaMetadataRetriever.OPTION_CLOSEST_SYNC,
                                    160, 90);
                                if (frame == null) continue;
                                long hash = referenceFrameHash(frame);
                                sampledFrames++;
                                if (havePrevious && Long.bitCount(hash ^ previousHash) >= 22 &&
                                        sceneCuts.size() < 12) {
                                    sceneCuts.add(timeMs);
                                }
                                previousHash = hash;
                                havePrevious = true;
                            } catch (Exception frameError) {
                                // Keep the metadata and any samples already obtained.
                            } finally {
                                if (frame != null && !frame.isRecycled()) frame.recycle();
                            }
                            if (interval <= 0L) break;
                        }
                    }
                } finally {
                    try { retriever.release(); } catch (Exception ignored) {}
                }

                java.io.File cacheDir = new java.io.File(getCacheDir(), "ae-ai-reference-videos");
                if (!cacheDir.exists() && !cacheDir.mkdirs()) {
                    throw new IllegalStateException("无法创建参考视频缓存目录。");
                }
                temporary = new java.io.File(cacheDir, "reference-" + System.currentTimeMillis() + ".part");
                java.io.File target = new java.io.File(cacheDir,
                    "reference-" + System.currentTimeMillis() + ".video");
                long copied = 0L;
                try (java.io.InputStream input = getContentResolver().openInputStream(uri);
                     java.io.FileOutputStream output = new java.io.FileOutputStream(temporary)) {
                    if (input == null) throw new IllegalStateException("无法读取所选视频。");
                    byte[] buffer = new byte[64 * 1024];
                    int count;
                    while ((count = input.read(buffer)) != -1) {
                        copied += count;
                        if (copied > maxBytes) {
                            throw new IllegalArgumentException("参考视频超过 512 MB 上限，请先剪短或压缩视频。");
                        }
                        output.write(buffer, 0, count);
                    }
                    output.getFD().sync();
                }
                if (copied <= 0L || !temporary.renameTo(target)) {
                    throw new IllegalStateException("参考视频复制到应用缓存失败。");
                }
                java.io.File previous = aiReferenceVideoFile;
                aiReferenceVideoFile = target;
                if (previous != null && !previous.equals(target)) previous.delete();

                org.json.JSONArray cuts = new org.json.JSONArray();
                for (Long cut : sceneCuts) cuts.put(cut);
                String safeName = new java.io.File(displayName == null ? "参考视频" : displayName).getName()
                    .replaceAll("[^\\p{L}\\p{N}._-]", "_");
                aiReferenceVideoResult = new org.json.JSONObject()
                    .put("status", "ready")
                    .put("name", safeName)
                    .put("mimeType", mime)
                    .put("sizeBytes", copied)
                    .put("durationMs", durationMs)
                    .put("width", width)
                    .put("height", height)
                    .put("rotation", rotation)
                    .put("sampledFrames", sampledFrames)
                    .put("approximateSceneCutTimesMs", cuts)
                    .put("semanticVisionAvailable", false)
                    .put("analysisNote", "当前本地文本模型只读取时长、画幅和近似镜头节奏，不识别画面中的人物、物体、动作或文字。")
                    .toString();
            } catch (Exception error) {
                if (temporary != null) temporary.delete();
                aiReferenceVideoResult = referenceVideoError(error.getMessage() == null ?
                    error.getClass().getSimpleName() : error.getMessage());
            }
        }, "Ae-ReferenceVideo").start();
    }

    private static long parseAiReferenceLong(String value, long fallback) {
        if (value == null) return fallback;
        try { return Long.parseLong(value); } catch (NumberFormatException ignored) { return fallback; }
    }

    private static long referenceFrameHash(android.graphics.Bitmap bitmap) {
        long hash = 0L;
        int bit = 0;
        int width = bitmap.getWidth();
        int height = bitmap.getHeight();
        for (int y = 0; y < 8; y++) {
            int py = Math.min(height - 1, (int) ((y + 0.5) * height / 8.0));
            for (int x = 0; x < 8; x++) {
                int x1 = Math.min(width - 1, (int) ((x + 0.5) * width / 9.0));
                int x2 = Math.min(width - 1, (int) ((x + 1.5) * width / 9.0));
                int c1 = bitmap.getPixel(x1, py);
                int c2 = bitmap.getPixel(x2, py);
                int l1 = ((c1 >> 16 & 255) * 299 + (c1 >> 8 & 255) * 587 + (c1 & 255) * 114) / 1000;
                int l2 = ((c2 >> 16 & 255) * 299 + (c2 >> 8 & 255) * 587 + (c2 & 255) * 114) / 1000;
                if (l1 > l2) hash |= (1L << bit);
                bit++;
            }
        }
        return hash;
    }

"""

RUST_REFERENCE_HELPERS = r'''
// EFFECTCRAFT_AI_REFERENCE_VIDEO_V1
fn reference_video_label(raw: &str) -> String {
    let Ok(value) = serde_json::from_str::<serde_json::Value>(raw) else {
        return "已附加参考视频".into();
    };
    let name = value.get("name").and_then(serde_json::Value::as_str).unwrap_or("参考视频");
    let width = value.get("width").and_then(serde_json::Value::as_u64).unwrap_or(0);
    let height = value.get("height").and_then(serde_json::Value::as_u64).unwrap_or(0);
    let duration_ms = value.get("durationMs").and_then(serde_json::Value::as_u64).unwrap_or(0);
    let cuts = value.get("approximateSceneCutTimesMs")
        .and_then(serde_json::Value::as_array).map_or(0, |items| items.len());
    format!("{} · {}×{} · {:.1} 秒 · 约 {} 个镜头变化", name, width, height,
        duration_ms as f64 / 1000.0, cuts)
}

fn poll_reference_video(state: &mut State, ctx: &egui::Context) {
    if !state.reference_video_pending {
        return;
    }
    match ai_reference_video_poll() {
        Ok(Some(response)) => {
            state.reference_video_pending = false;
            match serde_json::from_str::<serde_json::Value>(&response) {
                Ok(value) if value.get("status").and_then(serde_json::Value::as_str) == Some("ready") => {
                    let label = reference_video_label(&response);
                    state.reference_video = Some(response);
                    state.notice = format!("参考视频已添加：{}。当前读取镜头节奏和技术属性，不进行画面语义识别。", label);
                }
                Ok(value) if value.get("status").and_then(serde_json::Value::as_str) == Some("cancelled") => {
                    state.notice = "已取消选择参考视频。".into();
                }
                Ok(value) => {
                    state.notice = value.get("message").and_then(serde_json::Value::as_str)
                        .unwrap_or("参考视频读取失败。").to_string();
                }
                Err(_) => state.notice = "参考视频分析结果无效，未添加附件。".into(),
            }
            ctx.request_repaint();
        }
        Ok(None) => ctx.request_repaint_after(Duration::from_millis(250)),
        Err(error) => {
            state.reference_video_pending = false;
            state.notice = format!("参考视频读取失败：{error}");
            ctx.request_repaint();
        }
    }
}

#[cfg(target_os = "android")]
fn open_reference_video_picker() -> Result<(), String> {
    with_android_vm(|vm| {
        vm.attach_current_thread(|env| -> jni::errors::Result<()> {
            let activity = env.load_class(jni::jni_str!("com.artcraft.effectcraft.EffectCraftActivity"))?;
            env.call_static_method(
                &activity,
                jni::jni_str!("openAiReferenceVideoPicker"),
                jni::jni_sig!("()V"),
                &[],
            )?;
            Ok(())
        }).map_err(|error| error.to_string())
    })
}

#[cfg(not(target_os = "android"))]
fn open_reference_video_picker() -> Result<(), String> {
    Err("参考视频选择仅在 Android 版本中启用。".into())
}


#[cfg(target_os = "android")]
fn clear_reference_video_file() -> Result<(), String> {
    with_android_vm(|vm| {
        vm.attach_current_thread(|env| -> jni::errors::Result<()> {
            let activity = env.load_class(jni::jni_str!("com.artcraft.effectcraft.EffectCraftActivity"))?;
            env.call_static_method(
                &activity,
                jni::jni_str!("clearAiReferenceVideo"),
                jni::jni_sig!("()V"),
                &[],
            )?;
            Ok(())
        }).map_err(|error| error.to_string())
    })
}

#[cfg(not(target_os = "android"))]
fn clear_reference_video_file() -> Result<(), String> {
    Ok(())
}

#[cfg(target_os = "android")]
fn ai_reference_video_poll() -> Result<Option<String>, String> {
    with_android_vm(|vm| {
        vm.attach_current_thread(|env| -> jni::errors::Result<Option<String>> {
            let activity = env.load_class(jni::jni_str!("com.artcraft.effectcraft.EffectCraftActivity"))?;
            let object = env.call_static_method(
                &activity,
                jni::jni_str!("pollAiReferenceVideo"),
                jni::jni_sig!("()Ljava/lang/String;"),
                &[],
            )?.l()?;
            if object.is_null() { return Ok(None); }
            let value = env.as_cast::<jni::objects::JString>(&object)?;
            Ok(Some(value.to_string()))
        }).map_err(|error| error.to_string())
    })
}

#[cfg(not(target_os = "android"))]
fn ai_reference_video_poll() -> Result<Option<String>, String> {
    Err("参考视频读取仅在 Android 版本中启用。".into())
}
'''


def patch_java(artcraft: Path) -> None:
    path = artcraft / "templates/android/SafActivity.java"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        print("Android reference-video picker is already installed.")
        return

    source = once(
        source,
        "    private static final int REQ_AI_PERMISSION = 0x5048;\n",
        "    private static final int REQ_AI_PERMISSION = 0x5048;\n"
        "    private static final int REQ_AI_REFERENCE_VIDEO = 0x5049;\n",
        "reference video request code",
    )
    source = once(
        source,
        "    private boolean aiBinding;\n",
        "    private boolean aiBinding;\n"
        "    private volatile String aiReferenceVideoResult;\n"
        "    private volatile java.io.File aiReferenceVideoFile;\n",
        "reference video activity state",
    )

    poll_anchor = """    public static String pollAiResponse(String requestId) {
        __CLASS__ activity = aiActivity.get();
        return activity == null ? null : activity.aiResponses.remove(requestId);
    }
"""
    if poll_anchor not in source:
        raise SystemExit("Could not find the existing AI response bridge in SafActivity.java")
    class_match = __import__("re").search(r"\bclass\s+([A-Za-z_][A-Za-z0-9_]*)\s+extends\s+(?:NativeActivity|Activity)", source)
    if not class_match:
        raise SystemExit("Could not identify the Android Activity class name")
    methods = JAVA_REFERENCE_METHODS.replace("__CLASS__", class_match.group(1))
    source = once(source, poll_anchor, poll_anchor + methods, "reference video picker and parser")

    activity_result_anchor = "        super.onActivityResult(requestCode, resultCode, data);\n"
    activity_result = activity_result_anchor + """        if (requestCode == REQ_AI_REFERENCE_VIDEO) {
            handleAiReferenceVideoResult(resultCode, data);
            return;
        }
"""
    source = once(source, activity_result_anchor, activity_result, "reference video activity-result handler")
    path.write_text(source, encoding="utf-8")
    print("Installed SAF reference-video selection, bounded cache copy and lightweight shot-rhythm sampling.")


def patch_rust(effectcraft: Path) -> None:
    path = effectcraft / "crates/ui-egui/src/ai_assistant.rs"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        print("AI reference-video attachment UI is already installed.")
        return

    source = once(
        source,
        "    agent_request_text: String,\n",
        "    agent_request_text: String,\n"
        "    reference_video: Option<String>,\n"
        "    reference_video_pending: bool,\n",
        "reference-video UI state",
    )
    source = once(
        source,
        "            agent_request_text: String::new(),\n",
        "            agent_request_text: String::new(),\n"
        "            reference_video: None,\n"
        "            reference_video_pending: false,\n",
        "reference-video UI defaults",
    )
    source = once(
        source,
        "    poll_result(state, &ctx);\n",
        "    poll_result(state, &ctx);\n"
        "    poll_reference_video(state, &ctx);\n",
        "reference-video result polling",
    )
    source = once(
        source,
        "    let mut cancel_agent_task = false;\n",
        "    let mut cancel_agent_task = false;\n"
        "    let mut open_reference_video = false;\n"
        "    let mut remove_reference_video = false;\n",
        "reference-video UI actions",
    )

    ui_anchor = """            });
            ui.separator();
            egui::ScrollArea::vertical()
"""
    ui_add = """            });
            ui.horizontal(|ui| {
                if !state.reference_video_pending && ui.button("上传参考视频").clicked() {
                    open_reference_video = true;
                }
                if state.reference_video_pending {
                    ui.spinner();
                    ui.small("正在读取参考视频…");
                } else if let Some(reference) = state.reference_video.as_ref() {
                    ui.small(reference_video_label(reference));
                    if ui.button("移除").clicked() {
                        remove_reference_video = true;
                    }
                }
            });
            ui.small("参考视频仅保存在本机缓存；当前模型读取时长、画幅和近似镜头节奏，不识别画面语义。");
            ui.separator();
            egui::ScrollArea::vertical()
"""
    source = once(source, ui_anchor, ui_add, "reference-video attachment controls")

    dispatch_anchor = """    state.open = window_open;
"""
    dispatch_add = """    state.open = window_open;
    if remove_reference_video {
        match clear_reference_video_file() {
            Ok(()) => {
                state.reference_video = None;
                state.notice = "已移除参考视频附件并清理本机缓存。".into();
            }
            Err(error) => state.notice = format!("清理参考视频缓存失败：{error}"),
        }
    }
    if open_reference_video {
        match open_reference_video_picker() {
            Ok(()) => {
                state.reference_video_pending = true;
                state.notice = "请选择一段本机参考视频。".into();
            }
            Err(error) => state.notice = error,
        }
    }
"""
    source = once(source, dispatch_anchor, dispatch_add, "reference-video UI action dispatch")

    source = once(
        source,
        "fn start_request(state: &mut State) {\n",
        RUST_REFERENCE_HELPERS + "\nfn start_request(state: &mut State) {\n",
        "reference-video JNI and UI helpers",
    )

    # Attach the reference metadata to ordinary chat context without sending the video to a server.
    source = once(
        source,
        "    let history = state.lines\n",
        "    let history = state.lines\n",
        "ordinary chat reference-video context anchor",
    )
    history_end = """        .collect::<Vec<_>>()
        .join("\\n");
"""
    history_replacement = """        .collect::<Vec<_>>()
        .join("\\n");
    let history = if let Some(reference) = state.reference_video.as_ref() {
        format!("{}\\n用户上传的参考视频分析数据：{}\\n注意：当前模型不能进行画面语义识别。", history, reference)
    } else {
        history
    };
"""
    source = once(source, history_end, history_replacement, "ordinary chat reference-video context")
    source = once(
        source,
        "    let question = state.input.trim().to_string();\n",
        "    if state.reference_video_pending {\n"
        "        state.notice = \"参考视频仍在读取，请完成后再发送。\".into();\n"
        "        return;\n"
        "    }\n"
        "    let question = state.input.trim().to_string();\n",
        "wait for reference video before sending chat",
    )

    # Add only technical/shot-rhythm metadata to the agent prompt; never claim semantic video understanding.
    agent_start = source.index("fn start_agent_request(")
    agent_end = source.index("\nfn submit_agent_model(", agent_start)
    region = source[agent_start:agent_end]
    region = once(
        region,
        "    let request = state.input.trim().to_string();\n",
        "    if state.reference_video_pending {\n"
        "        state.notice = \"参考视频仍在读取，请完成后再开始代剪。\".into();\n"
        "        return;\n"
        "    }\n"
        "    let request = state.input.trim().to_string();\n"
        "    let request_for_agent = if let Some(reference) = state.reference_video.as_ref() {\n"
        "        format!(\"{}\\n参考视频分析数据：{}\\n当前本地文本模型不能识别画面语义。\", request, reference)\n"
        "    } else {\n"
        "        request.clone()\n"
        "    };\n",
        "agent reference-video prompt context",
    )
    region = region.replace("state.agent_request_text = request.clone();",
                            "state.agent_request_text = request_for_agent.clone();")
    region = region.replace("submit_agent_model(session, state, &request);",
                            "submit_agent_model(session, state, &request_for_agent);")
    source = source[:agent_start] + region + source[agent_end:]

    # Keep the selected reference video available when the user adds follow-up instructions.
    old_followup = """        let context = agent_context(session);
        let prompt = agent_prompt(&context, "请根据当前工程状态继续完成尚未满足的剪辑要求。不要重复执行已经完成的操作。", &supplements, &state.agent_summary, &state.agent_search_result);"""
    new_followup = """        let context = agent_context(session);
        let prior_summary = if let Some(reference) = state.reference_video.as_ref() {
            format!("{}\\n参考视频分析数据：{}\\n当前本地文本模型不能识别画面语义。", state.agent_summary, reference)
        } else {
            state.agent_summary.clone()
        };
        let prompt = agent_prompt(&context, "请根据当前工程状态继续完成尚未满足的剪辑要求。不要重复执行已经完成的操作。", &supplements, &prior_summary, &state.agent_search_result);"""
    source = once(source, old_followup, new_followup, "agent follow-up reference-video context")

    # Pause operation execution while a newly attached reference video is being analyzed.
    old_agent_gate = "    if state.pending.is_some() || state.agent_waiting_plan || state.agent_waiting_search || state.agent_search_pending.is_some() || !state.agent_active {"
    new_agent_gate = "    if state.pending.is_some() || state.agent_waiting_plan || state.agent_waiting_search || state.agent_search_pending.is_some() || state.reference_video_pending || !state.agent_active {"
    source = once(source, old_agent_gate, new_agent_gate, "pause agent while reference video is pending")

    path.write_text(source, encoding="utf-8")
    print("Added reference-video attachments to ordinary AI chat and the AI editing agent.")


def main() -> None:
    artcraft = Path(os.environ["ARTCRAFT_DIR"]).resolve()
    effectcraft = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    patch_java(artcraft)
    patch_rust(effectcraft)


if __name__ == "__main__":
    main()
