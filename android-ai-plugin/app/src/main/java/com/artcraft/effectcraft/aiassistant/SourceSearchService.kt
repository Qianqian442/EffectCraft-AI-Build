package com.artcraft.effectcraft.aiassistant

import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors

/**
 * Background-only public search adapter for AI edit tasks.
 *
 * It uses the device's active Android network and never launches a browser or activity.
 * No cookies, credentials, login automation, CAPTCHA solving or access-control bypasses
 * are used. Platforms that block unauthenticated requests are reported as unavailable.
 */
object SourceSearchService {
    private val worker = Executors.newFixedThreadPool(3) { runnable ->
        Thread(runnable, "Ae-SourceSearch").apply { isDaemon = true }
    }
    private val completed = ConcurrentHashMap<String, String>()

    @JvmStatic
    fun submitAiSearch(requestId: String, query: String): Boolean {
        if (requestId.isBlank() || requestId.length > 80 || query.isBlank()) return false
        if (query.length > 500) return false
        if (completed.size > 64) completed.clear()
        return try {
            worker.execute {
                val result = try {
                    searchAll(query.trim())
                } catch (error: Exception) {
                    JSONObject()
                        .put("ok", false)
                        .put("message", "后台搜索失败：${error.javaClass.simpleName}")
                        .toString()
                }
                completed[requestId] = result
            }
            true
        } catch (_: Exception) {
            false
        }
    }

    @JvmStatic
    fun pollAiSearch(requestId: String): String? = completed.remove(requestId)

    private fun searchAll(query: String): String {
        val results = JSONArray()
        results.put(searchBilibili(query))
        results.put(searchBaidu(query))
        results.put(searchDouyin(query))
        results.put(searchKuaishou(query))
        return JSONObject()
            .put("ok", true)
            .put("query", query)
            .put("background", true)
            .put("results", results)
            .toString()
    }

    private fun encoded(query: String): String = URLEncoder.encode(query, "UTF-8")

    private fun request(url: String): FetchResult {
        var connection: HttpURLConnection? = null
        return try {
            connection = URL(url).openConnection() as HttpURLConnection
            connection.requestMethod = "GET"
            connection.connectTimeout = 7000
            connection.readTimeout = 9000
            connection.instanceFollowRedirects = false
            connection.setRequestProperty("User-Agent", "Ae-Editor/1.0 (Android; public search)")
            connection.setRequestProperty("Accept", "application/json,text/html;q=0.9,*/*;q=0.5")
            connection.setRequestProperty("Accept-Language", "zh-CN,zh;q=0.9,en;q=0.5")
            val status = connection.responseCode
            if (status in 300..399) {
                return FetchResult(status, "", "平台要求重定向，未跳转页面")
            }
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.bufferedReader(Charsets.UTF_8)?.use { reader ->
                val out = StringBuilder()
                val buffer = CharArray(8192)
                var read: Int
                while (out.length < 500_000 && reader.read(buffer).also { read = it } > 0) {
                    out.append(buffer, 0, minOf(read, 500_000 - out.length))
                }
                out.toString()
            } ?: ""
            FetchResult(status, body, null)
        } catch (error: Exception) {
            FetchResult(-1, "", error.javaClass.simpleName)
        } finally {
            connection?.disconnect()
        }
    }

    private fun searchBilibili(query: String): JSONObject {
        val url = "https://api.bilibili.com/x/web-interface/search/type?search_type=video&keyword=${encoded(query)}&page=1"
        val response = request(url)
        val out = JSONObject().put("platform", "哔哩哔哩").put("httpStatus", response.status)
        if (response.status !in 200..299) {
            return out.put("available", false).put("message", unavailable(response))
        }
        return try {
            val root = JSONObject(response.body)
            if (root.optInt("code", -1) != 0) return out.put("available", false).put("message", "平台 API 要求额外验证或暂不可用")
            val data = root.optJSONObject("data")
            val rows = data?.optJSONArray("result") ?: JSONArray()
            val items = JSONArray()
            for (index in 0 until minOf(rows.length(), 8)) {
                val row = rows.optJSONObject(index) ?: continue
                items.put(JSONObject()
                    .put("title", cleanText(row.optString("title")))
                    .put("author", cleanText(row.optString("author")))
                    .put("url", row.optString("arcurl"))
                    .put("duration", row.optString("duration")))
            }
            out.put("available", true).put("items", items)
        } catch (_: Exception) {
            out.put("available", false).put("message", "返回格式不兼容或平台要求额外验证")
        }
    }

    private fun searchBaidu(query: String): JSONObject {
        val response = request("https://www.baidu.com/s?wd=${encoded(query)}&rn=8")
        val out = JSONObject().put("platform", "百度").put("httpStatus", response.status)
        if (response.status !in 200..299) {
            return out.put("available", false).put("message", unavailable(response))
        }
        val items = extractAnchors(response.body, 8)
        return out.put("available", items.length() > 0)
            .put("items", items)
            .put("message", if (items.length() == 0) "没有提取到公开搜索结果，可能需要验证" else "")
    }

    private fun searchDouyin(query: String): JSONObject {
        val response = request("https://www.douyin.com/search/${encoded(query)}?type=video")
        val out = JSONObject().put("platform", "抖音").put("httpStatus", response.status)
        if (response.status !in 200..299) {
            return out.put("available", false).put("message", unavailable(response))
        }
        val items = extractAnchors(response.body, 6)
        val blocked = looksBlocked(response.body)
        return out.put("available", items.length() > 0 && !blocked)
            .put("items", if (blocked) JSONArray() else items)
            .put("message", when {
                blocked -> "平台页面要求登录或安全验证；未尝试绕过"
                items.length() == 0 -> "公开页面未提供可提取的搜索条目"
                else -> ""
            })
    }

    private fun searchKuaishou(query: String): JSONObject {
        val response = request("https://www.kuaishou.com/search/video?searchKey=${encoded(query)}")
        val out = JSONObject().put("platform", "快手").put("httpStatus", response.status)
        if (response.status !in 200..299) {
            return out.put("available", false).put("message", unavailable(response))
        }
        val items = extractAnchors(response.body, 6)
        val blocked = looksBlocked(response.body)
        return out.put("available", items.length() > 0 && !blocked)
            .put("items", if (blocked) JSONArray() else items)
            .put("message", when {
                blocked -> "平台页面要求登录或安全验证；未尝试绕过"
                items.length() == 0 -> "公开页面未提供可提取的搜索条目"
                else -> ""
            })
    }

    private fun extractAnchors(html: String, limit: Int): JSONArray {
        val items = JSONArray()
        val regex = Regex("""(?is)<a\b[^>]*href\s*=\s*["']([^"']+)["'][^>]*>(.*?)</a>""")
        val seen = HashSet<String>()
        for (match in regex.findAll(html)) {
            if (items.length() >= limit) break
            val url = match.groupValues[1].trim()
            val title = cleanText(match.groupValues[2])
            if (title.length < 4 || url.isBlank() || !seen.add(url)) continue
            if (!url.startsWith("/") && !url.startsWith("https://") && !url.startsWith("http://")) continue
            items.put(JSONObject().put("title", title.take(140)).put("url", url.take(500)))
        }
        return items
    }

    private fun cleanText(value: String): String = value
        .replace(Regex("(?is)<script.*?</script>|<style.*?</style>"), " ")
        .replace(Regex("(?is)<[^>]+>"), " ")
        .replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&quot;", "\"")
        .replace("&#39;", "'")
        .replace(Regex("\\s+"), " ")
        .trim()

    private fun looksBlocked(body: String): Boolean {
        val text = body.take(80_000).lowercase()
        return listOf("captcha", "verify", "security check", "安全验证", "验证码", "登录后继续").any(text::contains)
    }

    private fun unavailable(response: FetchResult): String = when {
        response.status == -1 -> "网络不可达：${response.error ?: "连接失败"}"
        response.status in 300..399 -> "平台要求重定向，未跳转页面"
        response.status == 401 || response.status == 403 || response.status == 429 ->
            "平台拒绝未登录或自动化请求（HTTP ${response.status}）；不绕过限制"
        else -> "平台暂不可用（HTTP ${response.status}）"
    }

    private data class FetchResult(val status: Int, val body: String, val error: String?)
}
