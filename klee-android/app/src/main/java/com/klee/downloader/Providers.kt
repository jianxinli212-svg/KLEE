package com.klee.downloader

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.net.URLEncoder
import java.util.Locale
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.Executors
import java.util.concurrent.Future
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

const val PAN_QUARK = "quark"
const val PAN_UC = "uc"

const val QUARK_UA =
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) " +
        "quark-cloud-drive/3.20.0 Chrome/112.0.5615.165 Electron/24.1.3.8 Safari/537.36 Channel/pckk_other_ch"

const val UC_UA =
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) " +
        "Chrome/124.0.0.0 Safari/537.36 UCBrowser/13.4"

data class ShareLink(val pan: String, val pwdId: String, val passcode: String)

data class PanSession(
    val pan: String,
    val pwdId: String,
    val passcode: String,
    val stoken: String,
    val title: String,
    val author: String
)

data class PanNode(
    val fid: String,
    val name: String,
    val dir: Boolean,
    val size: Long,
    val fidToken: String,
    val relpath: String,
    val pdirFid: String,
    val children: MutableList<PanNode> = mutableListOf()
)

fun fmtSize(n: Long): String {
    if (n < 1024) return "$n B"
    val units = arrayOf("KB", "MB", "GB", "TB")
    var v = n.toDouble()
    var i = -1
    while (v >= 1024 && i < units.lastIndex) {
        v /= 1024
        i++
    }
    return String.format(Locale.US, "%.1f %s", v, units[i])
}

fun fmtSpeed(bps: Long): String = when {
    bps >= 1024 * 1024 -> String.format(Locale.US, "%.1f MB/s", bps / 1048576.0)
    bps >= 1024 -> String.format(Locale.US, "%.1f KB/s", bps / 1024.0)
    else -> "$bps B/s"
}

fun mimeOf(name: String): String {
    val ext = name.substringAfterLast('.', "").lowercase()
    return android.webkit.MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext)
        ?: "application/octet-stream"
}

object LinkParser {
    private val shareRe =
        Regex("(?:https?://)?(pan\\.quark\\.cn|drive\\.uc\\.cn|fast\\.uc\\.cn)/s/([0-9a-zA-Z]+)")
    private val pwdRe = Regex("[?&]pwd=([A-Za-z0-9]+)")
    private val codeRe = Regex("(?:提取码|密码|口令)\\s*[:：=]?\\s*([A-Za-z0-9]{4,8})")

    fun detect(text: String): ShareLink? {
        val m = shareRe.find(text.trim()) ?: return null
        val host = m.groupValues[1].lowercase()
        val pwdId = m.groupValues[2]
        val pan = if (host.contains("quark")) PAN_QUARK else PAN_UC
        val passcode = pwdRe.find(text)?.groupValues?.get(1)
            ?: codeRe.find(text)?.groupValues?.get(1)
            ?: ""
        return ShareLink(pan, pwdId, passcode)
    }
}

object PanApi {
    private const val QUARK_API = "https://drive-pc.quark.cn/1/clouddrive"
    private const val QUARK_H5 = "https://drive.quark.cn/1/clouddrive"
    private const val UC_API = "https://pc-api.uc.cn/1/clouddrive"
    private const val UC_ORIGIN = "https://drive.uc.cn"

    private val jsonType = "application/json;charset=UTF-8".toMediaType()

    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .writeTimeout(20, TimeUnit.SECONDS)
        .build()

    /** Dedicated client for share parsing; cancelParse() aborts in-flight token/detail calls at once. */
    private val parseClient = OkHttpClient.Builder()
        .connectTimeout(12, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .writeTimeout(15, TimeUnit.SECONDS)
        .callTimeout(60, TimeUnit.SECONDS)
        .build()

    fun cancelParse() {
        try {
            parseClient.dispatcher.cancelAll()
        } catch (_: Exception) {
        }
    }

    private fun enc(v: String): String = URLEncoder.encode(v, "UTF-8")

    private fun apiHeaders(pan: String): Map<String, String> = if (pan == PAN_QUARK) {
        mapOf(
            "User-Agent" to QUARK_UA,
            "Referer" to "https://pan.quark.cn/",
            "Origin" to "https://pan.quark.cn",
            "Accept" to "application/json, text/plain, */*"
        )
    } else {
        mapOf(
            "User-Agent" to UC_UA,
            "Referer" to "$UC_ORIGIN/",
            "Origin" to UC_ORIGIN,
            "Accept" to "application/json, text/plain, */*"
        )
    }

    fun downloadHeaders(pan: String): Map<String, String> = if (pan == PAN_QUARK) {
        mapOf("User-Agent" to QUARK_UA, "Referer" to "https://pan.quark.cn/")
    } else {
        mapOf("User-Agent" to UC_UA, "Referer" to "$UC_ORIGIN/")
    }

    private fun getJson(url: String, pan: String, useParseClient: Boolean = false): JSONObject {
        val req = Request.Builder().url(url).apply {
            apiHeaders(pan).forEach { (k, v) -> header(k, v) }
        }.build()
        (if (useParseClient) parseClient else client).newCall(req).execute().use { resp ->
            val txt = resp.body?.string() ?: ""
            if (!resp.isSuccessful) throw RuntimeException("HTTP ${resp.code}: ${txt.take(160)}")
            return JSONObject(txt)
        }
    }

    private fun postJson(url: String, pan: String, body: JSONObject, useParseClient: Boolean = false): JSONObject {
        val req = Request.Builder().url(url)
            .post(body.toString().toRequestBody(jsonType))
            .apply { apiHeaders(pan).forEach { (k, v) -> header(k, v) } }
            .build()
        (if (useParseClient) parseClient else client).newCall(req).execute().use { resp ->
            val txt = resp.body?.string() ?: ""
            if (!resp.isSuccessful) throw RuntimeException("HTTP ${resp.code}: ${txt.take(160)}")
            return JSONObject(txt)
        }
    }

    fun token(link: ShareLink): PanSession {
        val base = if (link.pan == PAN_QUARK) QUARK_API else UC_API
        val pr = if (link.pan == PAN_QUARK) "ucpro" else "UCBrowser"
        val body = JSONObject().put("pwd_id", link.pwdId).put("passcode", link.passcode)
        val j = postJson("$base/share/sharepage/token?pr=$pr&fr=pc", link.pan, body, useParseClient = true)
        if (j.optInt("code", -1) != 0) {
            throw RuntimeException(
                j.optString("message", j.optString("msg", "token 失败 code=${j.optInt("code")}"))
            )
        }
        val d = j.optJSONObject("data") ?: JSONObject()
        val author = d.optJSONObject("author")?.optString("nick_name") ?: ""
        return PanSession(
            link.pan, link.pwdId, link.passcode,
            d.optString("stoken"), d.optString("title"), author
        )
    }

    fun detail(s: PanSession, pdirFid: String, page: Int, size: Int = 100): Pair<List<PanNode>, Int> {
        val base = if (s.pan == PAN_QUARK) QUARK_API else UC_API
        val pr = if (s.pan == PAN_QUARK) "ucpro" else "UCBrowser"
        val qs = "pr=$pr&fr=pc&pwd_id=${enc(s.pwdId)}&stoken=${enc(s.stoken)}" +
            "&pdir_fid=${enc(pdirFid)}&force=0&_page=$page&_size=$size" +
            "&_fetch_banner=1&_fetch_share=1&_fetch_total=1&_sort=${enc("file_type:asc,file_name:asc")}"
        val j = getJson("$base/share/sharepage/detail?$qs", s.pan, useParseClient = true)
        if (j.optInt("code", -1) != 0) {
            throw RuntimeException(
                j.optString("message", j.optString("msg", "detail 失败 code=${j.optInt("code")}"))
            )
        }
        val data = j.optJSONObject("data") ?: JSONObject()
        val list = data.optJSONArray("list") ?: JSONArray()
        val meta = j.optJSONObject("metadata") ?: data.optJSONObject("metadata") ?: JSONObject()
        val total = meta.optInt("_total", list.length())
        val out = ArrayList<PanNode>(list.length())
        for (i in 0 until list.length()) {
            val it = list.optJSONObject(i) ?: continue
            val fid = it.optString("fid")
            if (fid.isEmpty()) continue
            val name = it.optString("file_name", it.optString("name", "?"))
            val isDir = it.optInt("file_type", 1) == 0 || it.optBoolean("dir", false) ||
                it.optBoolean("is_dir", false)
            val sz = it.optLong("size", 0L)
            val ft = it.optString("share_fid_token", it.optString("fid_token", ""))
            out.add(PanNode(fid, name, isDir, sz, ft, "", pdirFid))
        }
        return out to total
    }

    fun findFidToken(s: PanSession, pdirFid: String, fid: String): String {
        if (pdirFid.isEmpty()) return ""
        var page = 1
        while (true) {
            val (lst, total) = detail(s, pdirFid, page)
            for (n in lst) if (n.fid == fid) return n.fidToken
            if (page * lst.size >= total || lst.isEmpty()) break
            page++
        }
        return ""
    }

    fun sign(s: PanSession, node: PanNode): String {
        val base = if (s.pan == PAN_QUARK) QUARK_H5 else UC_API
        val fr = if (s.pan == PAN_QUARK) "h5" else "pc"
        val pr = if (s.pan == PAN_QUARK) "ucpro" else "UCBrowser"
        val qs = "fid=${enc(node.fid)}&fid_token=${enc(node.fidToken)}&fr=$fr&pr=$pr" +
            "&pwd_id=${enc(s.pwdId)}&stoken=${enc(s.stoken)}"
        val j = getJson("$base/share/sharepage/rich_text/preview?$qs", s.pan)
        val url = j.optJSONObject("data")?.optString("download_url") ?: ""
        if (url.isEmpty()) {
            throw RuntimeException(
                j.optString("message", j.optString("msg", "签直链失败 code=${j.optInt("code")}"))
            )
        }
        return url
    }

    /**
     * Walk the share tree with up to 6 concurrent directory requests (bounded).
     * Serial recursion was the main reason a large share took tens of seconds to parse.
     * Returns (top-level nodes, file count).
     */
    fun buildTree(
        s: PanSession,
        maxDirs: Int = 80,
        maxDepth: Int = 5,
        onProgress: ((dirs: Int, files: Int) -> Unit)? = null,
        isCancelled: (() -> Boolean)? = null
    ): Pair<List<PanNode>, Int> {
        val globalMaxDirs = maxDirs * maxDepth
        val dirsSeen = AtomicInteger(0)
        val filesSeen = AtomicInteger(0)
        val rootNodes = ArrayList<PanNode>()
        val pool = Executors.newFixedThreadPool(6)
        val queue = ConcurrentLinkedQueue<Future<*>>()

        fun listAll(pdirFid: String): List<PanNode> {
            val out = ArrayList<PanNode>()
            var page = 1
            while (true) {
                if (isCancelled?.invoke() == true) break
                val (lst, total) = detail(s, pdirFid, page)
                out.addAll(lst)
                if (page * lst.size >= total || lst.isEmpty()) break
                page++
            }
            return out
        }

        fun submitDir(dir: PanNode, depth: Int) {
            if (isCancelled?.invoke() == true) return
            if (depth > maxDepth) return
            if (dirsSeen.get() >= globalMaxDirs) return
            val ticket = dirsSeen.incrementAndGet()
            if (ticket > globalMaxDirs) return
            queue.add(pool.submit {
                try {
                    val children = listAll(dir.fid)
                    val sub = ArrayList<PanNode>(children.size)
                    for (n in children) {
                        val path = if (dir.relpath.isEmpty()) n.name else "${dir.relpath}/${n.name}"
                        sub.add(n.copy(relpath = path))
                    }
                    filesSeen.addAndGet(sub.count { !it.dir })
                    onProgress?.invoke(dirsSeen.get(), filesSeen.get())
                    dir.children.addAll(sub)
                    var taken = 0
                    for (n in sub) {
                        if (!n.dir || taken >= maxDirs) continue
                        taken++
                        submitDir(n, depth + 1)
                    }
                } catch (_: Exception) {
                    // one failed folder must not break the whole share
                }
            })
        }

        try {
            for (n in listAll("0")) {
                if (isCancelled?.invoke() == true) break
                val node = n.copy(relpath = n.name)
                rootNodes.add(node)
                if (!node.dir) filesSeen.incrementAndGet()
            }
            onProgress?.invoke(dirsSeen.get(), filesSeen.get())
            var rootTaken = 0
            for (n in rootNodes) {
                if (!n.dir || rootTaken >= maxDirs) continue
                rootTaken++
                submitDir(n, 1)
            }
            while (isCancelled?.invoke() != true) {
                val f = queue.poll() ?: break
                try {
                    f.get()
                } catch (_: Exception) {
                }
            }
        } finally {
            pool.shutdownNow()
        }
        return rootNodes to filesSeen.get()
    }
}
