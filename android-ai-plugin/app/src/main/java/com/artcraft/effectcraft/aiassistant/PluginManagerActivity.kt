package com.artcraft.effectcraft.aiassistant

import android.app.Activity
import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import java.io.File
import java.io.BufferedInputStream
import java.io.ByteArrayOutputStream
import java.io.FileOutputStream
import java.security.MessageDigest
import java.util.zip.ZipInputStream
import java.util.concurrent.Executors
import org.json.JSONObject

class PluginManagerActivity : Activity() {
    private lateinit var statusText: TextView
    private lateinit var progressBar: ProgressBar
    private lateinit var downloadButton: Button
    private lateinit var liteDownloadButton: Button
    private lateinit var importButton: Button
    private val handler = Handler(Looper.getMainLooper())
    private val modelVerifier = Executors.newSingleThreadExecutor()
    private val preferences by lazy { getSharedPreferences("deepseek_plugin", Context.MODE_PRIVATE) }
    private val modelFile: File
        get() = File(getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS), MODEL_FILE)
    private val liteModelFile: File
        get() = File(getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS), LITE_MODEL_FILE)
    private val downloadManager by lazy { getSystemService(DownloadManager::class.java) }

    private val pollDownload = object : Runnable {
        override fun run() {
            val id = preferences.getLong(KEY_DOWNLOAD_ID, 0L)
            if (id == 0L) return
            val enhanced = preferences.getBoolean(KEY_DOWNLOAD_ENHANCED, true)
            val targetFile = if (enhanced) modelFile else liteModelFile
            val targetButton = if (enhanced) downloadButton else liteDownloadButton
            val expectedSize = if (enhanced) MODEL_SIZE_BYTES else LITE_MODEL_SIZE_BYTES
            val expectedSha = if (enhanced) MODEL_SHA256 else LITE_MODEL_SHA256
            val modelLabel = if (enhanced) "Qwen3 4B Q6 增强模型" else "Qwen3 1.7B 轻量模型"
            val cursor = downloadManager.query(DownloadManager.Query().setFilterById(id))
            cursor.use {
                if (it == null || !it.moveToFirst()) {
                    statusText.text = "未找到下载任务，可重新开始下载。"
                    preferences.edit().remove(KEY_DOWNLOAD_ID).apply()
                    targetButton.isEnabled = true
                    (if (enhanced) liteDownloadButton else downloadButton).isEnabled = true
                    return
                }
                val status = it.getInt(it.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
                val downloaded = it.getLong(it.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR))
                val total = it.getLong(it.getColumnIndexOrThrow(DownloadManager.COLUMN_TOTAL_SIZE_BYTES))
                if (total > 0L) {
                    val percent = ((downloaded * 100L) / total).toInt().coerceIn(0, 100)
                    progressBar.progress = percent
                    statusText.text = "正在下载" + modelLabel + "：" + percent + "%（" +
                        formatBytes(downloaded) + " / " + formatBytes(total) + "）"
                } else {
                    statusText.text = "正在连接模型文件并下载… 已接收 " + formatBytes(downloaded)
                }
                when (status) {
                    DownloadManager.STATUS_SUCCESSFUL -> {
                        preferences.edit().remove(KEY_DOWNLOAD_ID).apply()
                        if (targetFile.isFile && targetFile.length() == expectedSize) {
                            statusText.text = "下载完成，正在校验模型 SHA-256…"
                            modelVerifier.execute {
                                val actual = try { sha256(targetFile) } catch (_: Exception) { "" }
                                handler.post {
                                    if (actual.equals(expectedSha, ignoreCase = true)) {
                                        progressBar.progress = 100
                                        statusText.text = modelLabel + "校验成功。Ae 将根据设备运行内存自动选择。"
                                        targetButton.text = modelLabel + "已就绪"
                                        targetButton.isEnabled = false
                                    } else {
                                        targetFile.delete()
                                        statusText.text = modelLabel + "校验失败，文件已删除。请更换网络后重新下载。"
                                        progressBar.progress = 0
                                        targetButton.isEnabled = true
                                    }
                                    (if (enhanced) liteDownloadButton else downloadButton).isEnabled = true
                                }
                            }
                        } else {
                            targetFile.delete()
                            statusText.text = modelLabel + "文件大小不正确，已删除下载文件。"
                            targetButton.isEnabled = true
                            (if (enhanced) liteDownloadButton else downloadButton).isEnabled = true
                        }
                        return
                    }
                    DownloadManager.STATUS_FAILED -> {
                        val reason = it.getInt(it.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON))
                        val usedMirror = preferences.getBoolean(KEY_USE_MIRROR, true)
                        preferences.edit().remove(KEY_DOWNLOAD_ID).apply()
                        targetFile.delete()
                        if (usedMirror) {
                            statusText.text = "国内镜像暂不可用（错误 " + reason + "），正在自动切换官方源…"
                            targetButton.isEnabled = false
                            handler.postDelayed({ enqueueModelDownload(false, enhanced) }, 1200L)
                        } else {
                            statusText.text = modelLabel + "下载失败（错误 " + reason + "），请更换网络后重试。"
                            targetButton.isEnabled = true
                            (if (enhanced) liteDownloadButton else downloadButton).isEnabled = true
                        }
                        return
                    }
                    else -> handler.postDelayed(this, 1000L)
                }
            }
        }
    }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        buildScreen()
        if (isModelReady()) {
            downloadButton.text = "Qwen3 4B Q6 增强模型已就绪"
            downloadButton.isEnabled = false
        }
        if (isLiteModelReady()) {
            liteDownloadButton.text = "Qwen3 1.7B 轻量模型已就绪"
            liteDownloadButton.isEnabled = false
        }
        statusText.text = when {
            isModelReady() && isLiteModelReady() -> "增强版和轻量版模型均已准备完成，Ae 会按设备运行内存自动选择。"
            isModelReady() -> "Qwen3 4B 增强模型已准备完成；低内存设备可另外下载轻量版。"
            isLiteModelReady() -> "Qwen3 1.7B 轻量模型已准备完成；10 GB 及以上设备可另外下载增强版。"
            else -> "10 GB 及以上运行内存建议增强版（3.31 GB）；其余设备建议轻量版（1.28 GB）。"
        }
        handler.post(pollDownload)
    }

    private fun buildScreen() {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(dp(24), dp(34), dp(24), dp(24))
        }
        root.addView(TextView(this).apply {
            text = "Ae 本地 AI 模型"
            textSize = 22f
            gravity = Gravity.CENTER
        }, matchWidth())
        root.addView(TextView(this).apply {
            text = "集成在 Ae 主程序内 · 本地推理 · 增强模型可离线运行"
            textSize = 14f
            gravity = Gravity.CENTER
            setPadding(0, dp(12), 0, dp(18))
        }, matchWidth())
        statusText = TextView(this).apply {
            textSize = 15f
            gravity = Gravity.CENTER
        }
        root.addView(statusText, matchWidth())
        progressBar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            progress = 0
        }
        root.addView(progressBar, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(10)).apply {
            topMargin = dp(20)
            bottomMargin = dp(20)
        })
        importButton = Button(this).apply {
            text = "导入 AI 模型包 ZIP"
            setOnClickListener { chooseModelPackage() }
        }
        root.addView(importButton, matchWidth())
        downloadButton = Button(this).apply {
            text = "下载 Qwen3 4B Q6 增强模型（约 3.31 GB）"
            setOnClickListener { beginDownload(true) }
        }
        root.addView(downloadButton, matchWidth())
        liteDownloadButton = Button(this).apply {
            text = "下载 Qwen3 1.7B 轻量模型（约 1.28 GB）"
            setOnClickListener { beginDownload(false) }
        }
        root.addView(liteDownloadButton, matchWidth())
        root.addView(TextView(this).apply {
            text = "增强版：Qwen3-4B-Instruct-2507 Q6_K（约 3.31 GB）；轻量版：Qwen3-1.7B Q4_K_M（约 1.28 GB）。10 GB 及以上运行内存优先使用增强版，其余设备使用轻量版；模型保存在 Ae 私有目录，离线推理。"
            textSize = 13f
            gravity = Gravity.CENTER
            setPadding(0, dp(24), 0, 0)
        }, matchWidth())
        setContentView(root)
    }

    private fun chooseModelPackage() {
        val picker = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("application/zip", "application/x-zip-compressed"))
            putExtra(Intent.EXTRA_TITLE, "选择 Ae DeepSeek AI 插件包")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION)
        }
        startActivityForResult(picker, IMPORT_MODEL_REQUEST)
    }

    @Deprecated("Use the model package picker result")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != IMPORT_MODEL_REQUEST || resultCode != Activity.RESULT_OK) return
        val uri = data?.data ?: run {
            statusText.text = "没有取得所选文件，请重新选择。"
            return
        }
        importButton.isEnabled = false
        downloadButton.isEnabled = false
        progressBar.progress = 0
        statusText.text = "正在验证并导入 AI 插件包…"
        Thread({ importModelPackage(uri) }, "EffectCraftModelPackageImport").start()
    }

    private fun importModelPackage(uri: Uri) {
        val parent = modelFile.parentFile ?: run {
            runOnUiThread {
                statusText.text = "无法创建本地模型目录。"
                importButton.isEnabled = true
                downloadButton.isEnabled = true
            }
            return
        }
        val partial = File(parent, MODEL_FILE + ".importing")
        var completed = false
        try {
            if ((!parent.isDirectory && !parent.mkdirs()) || !parent.isDirectory) {
                throw IllegalStateException("无法创建应用内部模型目录。")
            }
            var manifest: JSONObject? = null
            var expectedSize = 0L
            var expectedSha256 = ""
            var copied = 0L
            var foundModel = false
            val digest = MessageDigest.getInstance("SHA-256")
            val buffer = ByteArray(1024 * 1024)
            val raw = contentResolver.openInputStream(uri)
                ?: throw IllegalStateException("无法读取所选 AI 插件包。")
            raw.use { input ->
                ZipInputStream(BufferedInputStream(input)).use { zip ->
                    var entry = zip.nextEntry
                    while (entry != null) {
                        when (entry.name) {
                            "plugin.json" -> {
                                val bytes = ByteArrayOutputStream()
                                val smallBuffer = ByteArray(4096)
                                var manifestBytes = 0
                                while (true) {
                                    val count = zip.read(smallBuffer)
                                    if (count < 0) break
                                    manifestBytes += count
                                    if (manifestBytes > 64 * 1024) {
                                        throw IllegalStateException("AI 插件包清单文件过大。")
                                    }
                                    bytes.write(smallBuffer, 0, count)
                                }
                                val parsed = JSONObject(bytes.toString("UTF-8"))
                                if (parsed.optString("format") != MODEL_PACKAGE_FORMAT ||
                                    parsed.optInt("format_version", 0) != 1 ||
                                    parsed.optString("id") != MODEL_PACKAGE_ID ||
                                    parsed.optString("model_file") != MODEL_FILE) {
                                    throw IllegalStateException("这不是 Ae DeepSeek AI 模型插件包。")
                                }
                                expectedSize = parsed.optLong("model_size_bytes", 0L)
                                expectedSha256 = parsed.optString("model_sha256", "")
                                if (expectedSize != MODEL_SIZE_BYTES ||
                                    expectedSize > MAX_MODEL_BYTES ||
                                    !expectedSha256.equals(MODEL_SHA256, ignoreCase = true)) {
                                    throw IllegalStateException("AI 插件包模型大小或校验信息不正确。")
                                }
                                manifest = parsed
                            }
                            MODEL_FILE, "models/" + MODEL_FILE -> {
                                if (manifest == null) {
                                    throw IllegalStateException("插件包清单缺失或顺序不正确。")
                                }
                                FileOutputStream(partial, false).use { output ->
                                    while (true) {
                                        val count = zip.read(buffer)
                                        if (count < 0) break
                                        copied += count.toLong()
                                        if (copied > MAX_MODEL_BYTES || copied > expectedSize) {
                                            throw IllegalStateException("模型文件超过清单声明的大小。")
                                        }
                                        output.write(buffer, 0, count)
                                        digest.update(buffer, 0, count)
                                        if (copied % (16L * 1024L * 1024L) < buffer.size) {
                                            val percent = ((copied * 100L) / expectedSize).toInt().coerceIn(0, 99)
                                            handler.post {
                                                progressBar.progress = percent
                                                statusText.text = "正在导入 Qwen3 4B 增强模型：$percent%（" +
                                                    formatBytes(copied) + " / " + formatBytes(expectedSize) + "）"
                                            }
                                        }
                                    }
                                }
                                foundModel = true
                            }
                            else -> {
                                // Ignore unrelated metadata files; never extract arbitrary paths.
                                while (zip.read(buffer) >= 0) { }
                            }
                        }
                        zip.closeEntry()
                        entry = zip.nextEntry
                    }
                }
            }
            if (manifest == null || !foundModel || copied < MIN_MODEL_BYTES) {
                throw IllegalStateException("插件包中没有完整的 Qwen3 4B 增强模型文件。")
            }
            if (copied != expectedSize) {
                throw IllegalStateException("模型文件大小与插件清单不一致。")
            }
            val actualSha = digest.digest().joinToString("") { "%02x".format(it) }
            if (!actualSha.equals(expectedSha256, ignoreCase = true)) {
                throw IllegalStateException("模型校验失败；文件可能已损坏，请重新下载插件包。")
            }
            if (modelFile.exists() && !modelFile.delete()) {
                throw IllegalStateException("无法替换旧模型文件，请先关闭正在使用的 AI 助手。")
            }
            if (!partial.renameTo(modelFile)) {
                partial.inputStream().use { source ->
                    FileOutputStream(modelFile).use { target -> source.copyTo(target) }
                }
                partial.delete()
            }
            completed = true
            handler.post {
                progressBar.progress = 100
                statusText.text = "Qwen3 4B 增强模型导入成功。Ae 将根据设备内存选择合适模型。"
                downloadButton.text = "模型已就绪"
                downloadButton.isEnabled = false
                importButton.isEnabled = true
            }
        } catch (error: Exception) {
            partial.delete()
            handler.post {
                statusText.text = "AI 插件包导入失败：" + (error.message ?: error.javaClass.simpleName)
                importButton.isEnabled = true
                downloadButton.isEnabled = true
            }
        } finally {
            if (!completed) partial.delete()
        }
    }

    private fun beginDownload(enhanced: Boolean) {
        if (preferences.getLong(KEY_DOWNLOAD_ID, 0L) != 0L) {
            statusText.text = "已有模型下载任务正在运行，请先等待当前任务完成。"
            return
        }
        val ready = if (enhanced) isModelReady() else isLiteModelReady()
        val targetButton = if (enhanced) downloadButton else liteDownloadButton
        if (ready) {
            statusText.text = if (enhanced) "Qwen3 4B Q6 增强模型已存在。" else "Qwen3 1.7B 轻量模型已存在。"
            targetButton.isEnabled = false
            return
        }
        downloadButton.isEnabled = false
        liteDownloadButton.isEnabled = false
        progressBar.progress = 0
        statusText.text = "正在创建模型下载任务…"
        enqueueModelDownload(true, enhanced)
    }

    private fun enqueueModelDownload(useMirror: Boolean, enhanced: Boolean) {
        val source = when {
            enhanced && useMirror -> MODEL_MIRROR_URL
            enhanced -> MODEL_URL
            useMirror -> LITE_MODEL_MIRROR_URL
            else -> LITE_MODEL_URL
        }
        val targetName = if (enhanced) MODEL_FILE else LITE_MODEL_FILE
        val targetButton = if (enhanced) downloadButton else liteDownloadButton
        val modelLabel = if (enhanced) "Qwen3 4B Q6 增强模型" else "Qwen3 1.7B 轻量模型"
        val sizeLabel = if (enhanced) "约 3.31 GB" else "约 1.28 GB"
        try {
            val request = DownloadManager.Request(Uri.parse(source))
                .setTitle(modelLabel)
                .setDescription(if (useMirror) "国内镜像优先 · Ae 离线模型（$sizeLabel）" else "官方源备用 · Ae 离线模型（$sizeLabel）")
                .setMimeType("application/octet-stream")
                .setAllowedOverMetered(true)
                .setAllowedOverRoaming(false)
                .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                .setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS, targetName)
            val id = downloadManager.enqueue(request)
            preferences.edit()
                .putLong(KEY_DOWNLOAD_ID, id)
                .putBoolean(KEY_USE_MIRROR, useMirror)
                .putBoolean(KEY_DOWNLOAD_ENHANCED, enhanced)
                .apply()
            statusText.text = if (useMirror) "正在尝试国内镜像下载$modelLabel…" else "正在切换官方源下载$modelLabel…"
            handler.removeCallbacks(pollDownload)
            handler.post(pollDownload)
        } catch (error: Exception) {
            statusText.text = "无法开始下载：" + (error.message ?: "未知错误")
            targetButton.isEnabled = true
            (if (enhanced) liteDownloadButton else downloadButton).isEnabled = true
        }
    }

    override fun onResume() {
        super.onResume()
        if (::statusText.isInitialized && preferences.getLong(KEY_DOWNLOAD_ID, 0L) != 0L) {
            handler.removeCallbacks(pollDownload)
            handler.post(pollDownload)
        }
    }

    override fun onDestroy() {
        handler.removeCallbacks(pollDownload)
        modelVerifier.shutdown()
        super.onDestroy()
    }

    private fun isModelReady() = modelFile.isFile && modelFile.length() == MODEL_SIZE_BYTES
    private fun isLiteModelReady() = liteModelFile.isFile && liteModelFile.length() == LITE_MODEL_SIZE_BYTES

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().buffered(1024 * 1024).use { input ->
            val buffer = ByteArray(1024 * 1024)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }
    private fun matchWidth() = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()
    private fun formatBytes(value: Long): String = if (value >= 1024L * 1024L * 1024L) {
        "%.2f GB".format(value.toDouble() / (1024.0 * 1024.0 * 1024.0))
    } else {
        "%.0f MB".format(value.toDouble() / (1024.0 * 1024.0))
    }

    companion object {
        private const val IMPORT_MODEL_REQUEST = 0x5D31
        private const val MODEL_PACKAGE_FORMAT = "effectcraft-ai-model-plugin"
        private const val MODEL_PACKAGE_ID = "com.artcraft.effectcraft.qwen3.model"
        private const val MAX_MODEL_BYTES = 3_800_000_000L
        private const val MODEL_FILE = "Qwen3-4B-Instruct-2507-Q6_K.gguf"
        private const val MODEL_SIZE_BYTES = 3_306_261_216L
        private const val MODEL_SHA256 = "324bcc583feabe9485df2521099bf913e2613048e7aa2bdcdbfe74f1acc7531e"
        private const val LITE_MODEL_FILE = "Qwen3-1.7B-Q4_K_M.gguf"
        private const val LITE_MODEL_SIZE_BYTES = 1_282_439_264L
        private const val LITE_MODEL_SHA256 = "d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5"
        private const val KEY_DOWNLOAD_ID = "model_download_id"
        private const val KEY_USE_MIRROR = "model_download_use_mirror"
        private const val KEY_DOWNLOAD_ENHANCED = "model_download_enhanced"
        private const val MIN_MODEL_BYTES = 3_300_000_000L
        private const val MODEL_MIRROR_URL = "https://hf-mirror.com/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF/resolve/main/Qwen3-4B-Instruct-2507-Q6_K.gguf?download=true"
        private const val MODEL_URL = "https://huggingface.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF/resolve/fff2115c14872de46d81fe9156ca48422c9398cb/Qwen3-4B-Instruct-2507-Q6_K.gguf?download=true"
        private const val LITE_MODEL_MIRROR_URL = "https://hf-mirror.com/ggml-org/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf?download=true"
        private const val LITE_MODEL_URL = "https://huggingface.co/ggml-org/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf?download=true"
    }
}
