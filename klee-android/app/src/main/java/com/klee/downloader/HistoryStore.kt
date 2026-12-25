package com.klee.downloader

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

data class HistoryItem(
    val name: String,
    val size: Long,
    val path: String,
    val uri: String,
    val time: Long,
    val pan: String,
    val pwdId: String,
    val passcode: String,
    val fid: String,
    val fidToken: String,
    val pdirFid: String,
    val relpath: String
)

/** Persistent record of completed downloads (filesDir/history.json). */
object HistoryStore {
    private const val FILE_NAME = "history.json"

    private fun file(ctx: Context) = File(ctx.filesDir, FILE_NAME)

    fun load(ctx: Context): MutableList<HistoryItem> {
        val out = ArrayList<HistoryItem>()
        try {
            val f = file(ctx)
            if (!f.exists()) return out
            val arr = JSONArray(f.readText())
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                out.add(
                    HistoryItem(
                        name = o.optString("name"),
                        size = o.optLong("size"),
                        path = o.optString("path"),
                        uri = o.optString("uri"),
                        time = o.optLong("time"),
                        pan = o.optString("pan"),
                        pwdId = o.optString("pwdId"),
                        passcode = o.optString("passcode"),
                        fid = o.optString("fid"),
                        fidToken = o.optString("fidToken"),
                        pdirFid = o.optString("pdirFid"),
                        relpath = o.optString("relpath")
                    )
                )
            }
        } catch (_: Exception) {
        }
        return out
    }

    fun save(ctx: Context, list: List<HistoryItem>) {
        try {
            val arr = JSONArray()
            for (h in list) {
                arr.put(JSONObject().apply {
                    put("name", h.name)
                    put("size", h.size)
                    put("path", h.path)
                    put("uri", h.uri)
                    put("time", h.time)
                    put("pan", h.pan)
                    put("pwdId", h.pwdId)
                    put("passcode", h.passcode)
                    put("fid", h.fid)
                    put("fidToken", h.fidToken)
                    put("pdirFid", h.pdirFid)
                    put("relpath", h.relpath)
                })
            }
            file(ctx).writeText(arr.toString())
        } catch (_: Exception) {
        }
    }

    fun add(ctx: Context, item: HistoryItem) {
        val list = load(ctx)
        list.removeAll { it.name == item.name && it.path == item.path }
        list.add(0, item)
        while (list.size > 300) list.removeAt(list.size - 1)
        save(ctx, list)
    }

    fun remove(ctx: Context, item: HistoryItem) {
        val list = load(ctx)
        list.removeAll { it.name == item.name && it.path == item.path && it.time == item.time }
        save(ctx, list)
    }

    fun clear(ctx: Context) = save(ctx, emptyList())
}
