package com.klee.downloader

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

data class Sub(
    val url: String,
    val pan: String,
    val pwdId: String,
    val passcode: String,
    val known: MutableSet<String>
)

class SubScanResult(val session: PanSession, val fresh: List<PanNode>, val total: Int)

/** Share-link subscriptions: watch a share for newly added files. Persisted in prefs. */
object Subs {
    fun load(ctx: Context): MutableList<Sub> {
        val out = ArrayList<Sub>()
        try {
            val arr = JSONArray(KleePrefs.subsJson(ctx))
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                val known = HashSet<String>()
                val ka = o.optJSONArray("known") ?: JSONArray()
                for (j in 0 until ka.length()) known.add(ka.optString(j))
                val url = o.optString("url")
                if (url.isNotEmpty()) {
                    out.add(Sub(url, o.optString("pan", PAN_QUARK), o.optString("pwdId"), o.optString("passcode"), known))
                }
            }
        } catch (_: Exception) {
        }
        return out
    }

    fun save(ctx: Context, list: List<Sub>) {
        try {
            val arr = JSONArray()
            for (s in list) {
                arr.put(JSONObject().apply {
                    put("url", s.url)
                    put("pan", s.pan)
                    put("pwdId", s.pwdId)
                    put("passcode", s.passcode)
                    put("known", JSONArray(s.known.toList()))
                })
            }
            KleePrefs.setSubsJson(ctx, arr.toString())
        } catch (_: Exception) {
        }
    }

    /** Resolve the share, diff against known file ids, update known. */
    fun scan(sub: Sub): SubScanResult {
        val link = LinkParser.detect(sub.url) ?: throw RuntimeException("链接无效")
        val s = PanApi.token(link)
        val (tr, _) = PanApi.buildTree(s)
        val files = flatten(tr)
        val fresh = files.filter { it.fid !in sub.known }
        sub.known.addAll(files.map { it.fid })
        return SubScanResult(s, fresh, files.size)
    }

    fun flatten(nodes: List<PanNode>, out: MutableList<PanNode> = ArrayList()): MutableList<PanNode> {
        for (n in nodes) {
            if (n.dir) flatten(n.children, out) else out.add(n)
        }
        return out
    }
}
