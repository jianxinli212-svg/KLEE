package com.klee.downloader

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.Collections

/**
 * Shared state between MainActivity and DownloadService.
 *
 * The queue is persisted to filesDir/tasks.json after every meaningful state
 * change (and throttled during downloads) so a process kill, system memory
 * pressure or a phone reboot does not lose the task list: on next launch the
 * tasks are restored, with anything that was mid-flight turned into "paused"
 * (and flagged for auto-resume) so the user can continue from where it stopped.
 *
 * A task is downloaded either as one stream (legacy / small files) or as N
 * concurrent byte-range segments; `segState` holds the per-segment progress
 * ("start-end:cur,...") for multi-segment tasks.
 */
object DownloadStore {
    data class Task(
        val id: String,
        val fid: String,
        val fidToken: String,
        val pdirFid: String,
        val name: String,
        val relpath: String,
        var size: Long,
        val pan: String = PAN_QUARK,
        val pwdId: String = "",
        val passcode: String = "",
        val stoken: String = "",
        @Volatile var done: Long = 0L,
        @Volatile var status: String = "queued",
        @Volatile var speed: Long = 0L,
        @Volatile var error: String = "",
        @Volatile var uri: String = "",
        @Volatile var savedPath: String = "",
        @Volatile var segState: String = "",
        @Volatile var pauseRequested: Boolean = false,
        @Volatile var cancelRequested: Boolean = false
    )

    val tasks: MutableList<Task> = Collections.synchronizedList(ArrayList())

    @Volatile
    var running: Boolean = false

    /** True when the last restore() brought back tasks that were mid-flight. */
    @Volatile
    var pendingAutoResume: Boolean = false

    private const val FILE_NAME = "tasks.json"

    fun add(items: List<Task>) {
        tasks.addAll(items)
    }

    fun snapshot(): List<Task> = synchronized(tasks) { tasks.toList() }

    /** Write the current queue to filesDir/tasks.json (atomic via temp file). */
    fun persist(ctx: Context) {
        try {
            val snap = snapshot()
            val arr = JSONArray()
            for (t in snap) {
                if (t.status == "canceled") continue
                val o = JSONObject()
                o.put("id", t.id)
                o.put("fid", t.fid)
                o.put("fidToken", t.fidToken)
                o.put("pdirFid", t.pdirFid)
                o.put("name", t.name)
                o.put("relpath", t.relpath)
                o.put("size", t.size)
                o.put("pan", t.pan)
                o.put("pwdId", t.pwdId)
                o.put("passcode", t.passcode)
                o.put("stoken", t.stoken)
                o.put("done", t.done)
                // raw status is persisted; restore() maps transient states to paused
                o.put("status", t.status)
                o.put("error", t.error)
                o.put("uri", t.uri)
                o.put("savedPath", t.savedPath)
                o.put("segState", t.segState)
                arr.put(o)
            }
            val dir = ctx.filesDir
            val tmp = File(dir, "$FILE_NAME.tmp")
            tmp.writeText(arr.toString())
            val dst = File(dir, FILE_NAME)
            if (!tmp.renameTo(dst)) {
                dst.writeText(arr.toString())
                tmp.delete()
            }
        } catch (_: Exception) {
        }
    }

    /** Load persisted tasks (only when the in-memory queue is empty). */
    fun restore(ctx: Context) {
        try {
            if (tasks.isNotEmpty()) return
            val f = File(ctx.filesDir, FILE_NAME)
            if (!f.exists()) return
            val arr = JSONArray(f.readText())
            val out = ArrayList<Task>()
            var interrupted = false
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                val rawStatus = o.optString("status", "paused")
                if (rawStatus == "canceled") continue
                val wasActive = rawStatus == "downloading" || rawStatus == "signing" || rawStatus == "queued"
                if (wasActive) interrupted = true
                val st = if (wasActive) "paused" else rawStatus
                val uri = o.optString("uri")
                val segState = o.optString("segState")
                val sz = o.optLong("size")
                var done = o.optLong("done")
                // Legacy single-stream partial: on-disk length is the source of truth
                // (a throttled checkpoint can lag behind bytes already written).
                // Multi-segment tasks keep per-segment cursors in segState instead.
                if (segState.isEmpty() && uri.isNotEmpty()) {
                    val actual = actualSize(ctx, uri)
                    if (actual > 0) done = if (sz > 0) minOf(actual, sz) else actual
                }
                out.add(
                    Task(
                        id = o.optString("id"),
                        fid = o.optString("fid"),
                        fidToken = o.optString("fidToken"),
                        pdirFid = o.optString("pdirFid"),
                        name = o.optString("name"),
                        relpath = o.optString("relpath"),
                        size = sz,
                        pan = o.optString("pan", PAN_QUARK).ifEmpty { PAN_QUARK },
                        pwdId = o.optString("pwdId"),
                        passcode = o.optString("passcode"),
                        stoken = o.optString("stoken"),
                        done = done,
                        status = st,
                        error = o.optString("error"),
                        uri = uri,
                        savedPath = o.optString("savedPath"),
                        segState = segState
                    )
                )
            }
            synchronized(tasks) {
                if (tasks.isEmpty()) tasks.addAll(out)
            }
            if (interrupted) pendingAutoResume = true
        } catch (_: Exception) {
        }
    }

    /** Bytes actually present for a partial single-stream download (MediaStore uri or legacy path). */
    private fun actualSize(ctx: Context, uriStr: String): Long {
        return try {
            val u = android.net.Uri.parse(uriStr)
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.Q) {
                ctx.contentResolver.openFileDescriptor(u, "r")?.use { it.statSize } ?: 0L
            } else {
                File(u.path ?: "").length()
            }
        } catch (_: Exception) {
            0L
        }
    }
}
