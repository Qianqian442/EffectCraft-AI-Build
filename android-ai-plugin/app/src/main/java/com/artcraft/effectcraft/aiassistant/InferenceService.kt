package com.artcraft.effectcraft.aiassistant

import android.app.ActivityManager
import android.app.Service
import android.content.Intent
import android.os.Bundle
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.os.Message
import android.os.Messenger
import android.os.IBinder
import com.arm.aichat.AiChat
import com.arm.aichat.InferenceEngine
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import java.io.File
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class InferenceService : Service() {
    private val inferenceExecutor: ExecutorService = Executors.newSingleThreadExecutor()
    private lateinit var messenger: Messenger
    @Volatile private var loadedModelPath: String? = null

    override fun onCreate() {
        super.onCreate()
        messenger = Messenger(IncomingHandler())
    }

    override fun onBind(intent: Intent?): IBinder = messenger.binder

    override fun onDestroy() {
        inferenceExecutor.shutdownNow()
        super.onDestroy()
    }

    private inner class IncomingHandler : Handler(Looper.getMainLooper()) {
        override fun handleMessage(message: Message) {
            if (message.what != AI_GENERATE) {
                super.handleMessage(message)
                return
            }
            val requestId = message.data.getString("requestId").orEmpty()
            val prompt = message.data.getString("prompt").orEmpty()
            val replyTo = message.replyTo
            if (requestId.isBlank() || prompt.isBlank() || replyTo == null) return

            inferenceExecutor.execute {
                val result = try {
                    runBlocking(Dispatchers.IO) { infer(prompt) }
                } catch (error: Exception) {
                    "ERROR: Ae 本地 AI 推理失败：" + (error.message ?: error.javaClass.simpleName)
                }
                val response = Message.obtain(null, AI_RESPONSE)
                response.data = Bundle().apply {
                    putString("requestId", requestId)
                    putString("response", result)
                }
                try {
                    replyTo.send(response)
                } catch (_: Exception) {
                    // The EffectCraft host may have closed its chat panel.
                }
            }
        }
    }

    private suspend fun infer(prompt: String): String {
        val modelDir = getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS)
            ?: throw IllegalStateException("无法访问 Ae 私有模型目录。")
        val enhancedModel = File(modelDir, MODEL_FILE)
        val liteModel = File(modelDir, LITE_MODEL_FILE)
        val legacyModel = File(modelDir, LEGACY_MODEL_FILE)
        val memory = ActivityManager.MemoryInfo().also {
            getSystemService(ActivityManager::class.java).getMemoryInfo(it)
        }
        val canRunEnhanced = memory.totalMem >= ENHANCED_MIN_RAM_BYTES
        val model = when {
            canRunEnhanced && enhancedModel.isFile &&
                enhancedModel.length() == ENHANCED_MODEL_SIZE_BYTES -> enhancedModel
            liteModel.isFile && liteModel.length() == LITE_MODEL_SIZE_BYTES -> liteModel
            legacyModel.isFile && legacyModel.length() >= LEGACY_MIN_MODEL_BYTES -> legacyModel
            enhancedModel.isFile && !canRunEnhanced ->
                throw IllegalStateException("检测到 Qwen3 4B Q6 增强模型，但设备运行内存未达到 10 GB；请在模型管理中下载 Qwen3 1.7B 轻量版。")
            else -> throw IllegalStateException("请打开 Ae 模型管理，下载 Qwen3 1.7B 轻量版（约 1.28 GB），或 Qwen3 4B Q6 增强版（约 3.31 GB）。")
        }

        val engine = AiChat.getInferenceEngine(applicationContext)
        var engineState = withTimeout(180_000L) {
            engine.state.first {
                it is InferenceEngine.State.Initialized ||
                    it is InferenceEngine.State.ModelReady ||
                    it is InferenceEngine.State.Error
            }
        }
        // llama.cpp exposes a process-wide inference engine. Switch model files safely
        // when a user installs the enhanced model later; also recover from native errors.
        if (engineState is InferenceEngine.State.Error) {
            engine.cleanUp()
            engineState = withTimeout(30_000L) {
                engine.state.first { it is InferenceEngine.State.Initialized }
            }
            loadedModelPath = null
        }
        if (engineState is InferenceEngine.State.ModelReady &&
            loadedModelPath != model.absolutePath) {
            engine.cleanUp()
            engineState = withTimeout(30_000L) {
                engine.state.first { it is InferenceEngine.State.Initialized }
            }
            loadedModelPath = null
        }
        if (engineState is InferenceEngine.State.Initialized) {
            engine.loadModel(model.absolutePath)
            engine.setSystemPrompt(
                "你是 Ae 手机视频编辑器的中文助手。用简体中文回答；代剪任务必须严格输出所给 JSON 命令结构，只能引用工程上下文中真实存在的素材、图层、效果和属性，不得编造 ID 或宣称未执行的修改已完成。优先复用时间轴已有素材与已注册效果，保持工程可编辑。"
            )
            loadedModelPath = model.absolutePath
        }
        return engine.sendUserPrompt(prompt, predictLength = 2048).toList().joinToString("").trim()
            .ifEmpty { "模型没有生成可显示的回答，请换一种问法。" }
    }
    companion object {
        private const val AI_GENERATE = 1
        private const val AI_RESPONSE = 2
        private const val MODEL_FILE = "Qwen3-4B-Instruct-2507-Q6_K.gguf"
        private const val LEGACY_MODEL_FILE = "DeepSeek-R1-Distill-Qwen-1.5B-IQ4_XS.gguf"
        private const val ENHANCED_MODEL_SIZE_BYTES = 3_306_261_216L
        private const val ENHANCED_MIN_RAM_BYTES = 10L * 1024L * 1024L * 1024L
        private const val LITE_MODEL_FILE = "Qwen3-1.7B-Q4_K_M.gguf"
        private const val LITE_MODEL_SIZE_BYTES = 1_282_439_264L
        private const val LEGACY_MIN_MODEL_BYTES = 500L * 1024L * 1024L
    }
}
