package com.klee.downloader

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.os.IBinder
import android.os.PowerManager
import android.provider.MediaStore
import androidx.core.app.NotificationCompat
import okhttp3.Call
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import java.io.File
import java.io.FileOutputStream
import java.io.OutputStream
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.channels.FileChannel
import java.util.Collections
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.ExecutionException
import java.util.concurrent.Executors
import java.util.concurrent.Future
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong

class DownloadService : Service() {

    companion object {
        const val ACTION_START = "com.klee.downloader.START"
        const val ACTION_PAUSE = "com.klee.downloader.PAUSE"
        const val ACTION_RESUME = "com.klee.downloader.RESUME"
        const val ACTION_CANCEL = "com.klee.downloader.CANCEL"
        const val ACTION_REMOVE = "com.klee.downloader.REMOVE"
        const val ACTION_RETRY = "com.klee.downloader.RETRY"
        const val ACTION_PAUSE_ALL = "com.klee.downloader.PAUSE_ALL"
        const val ACTION_RESUME_ALL = "com.klee.downloader.RESUME_ALL"
        const val ACTION_CLEAR_DONE = "com.klee.downloader.CLEAR_DONE"
        const val EXTRA_TASK_ID = "task_id"
        const val CHANNEL_ID = "klee_download"
        const val CHANNEL_DONE = "klee_done"
        const val NOTIF_ID = 1001
        const val NOTIF_DONE_BASE = 2000
        const val NOTIF_TASK_BASE = 3000
        const val EXTRA_FILES = "files"
        const val EXTRA_PAN = "pan"
        const val EXTRA_PWD_ID = "pwd_id"
        const val EXTRA_PASSCODE = "passcode"
        const val EXTRA_STOKEN = "stoken"
        const val EXTRA_TITLE = "title"
        const val MAX_CONCURRENT = 2
        const val SEG_COUNT = 4                 // concurrent Range connections per file
        const val MULTI_MIN_SIZE = 8L * 1024 * 1024
        const val WIFI_WAIT_MSG = "等待 Wi-Fi（仅 Wi-Fi 模式）"
        const val MIN_FREE_MARGIN = 200L * 1024 * 1024
    }

    private val activeIds: MutableSet<String> = Collections.synchronizedSet(HashSet())
    private val pumpLock = Any()
    private val lastTaskNotif = ConcurrentHashMap<String, String>()
    /** In-flight OkHttp calls per task so cancel/pause can break out of blocking inp.read() instantly. */
    private val activeCalls = ConcurrentHashMap<String, MutableList<Call>>()

    private fun trackCall(taskId: String, call: Call) {
        activeCalls.computeIfAbsent(taskId) { CopyOnWriteArrayList() }.add(call)
    }

    private fun untrackCall(taskId: String, call: Call) {
        activeCalls[taskId]?.remove(call)
    }

    private fun abortCalls(taskId: String) {
        activeCalls.remove(taskId)?.toList()?.forEach { c ->
            try {
                c.cancel()
            } catch (_: Exception) {
            }
        }
    }
    @Volatile
    private var lastPersistTick = 0L

    @Volatile
    private var workers: java.util.concurrent.ExecutorService? = null

    @Volatile
    private var finishing = false

    private var netCallback: ConnectivityManager.NetworkCallback? = null

    private val client: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .writeTimeout(20, TimeUnit.SECONDS)
            .build()
    }

    private class PauseSignal : Exception()
    private class CancelSignal : Exception()

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        createChannels()
        SpeedLimiter.limitBps = KleePrefs.speedKbps(this).toLong() * 1024L
        registerNetworkWatcher()
    }

    override fun onDestroy() {
        try {
            netCallback?.let { getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(it) }
        } catch (_: Exception) {
        }
        netCallback = null
        activeCalls.keys.toList().forEach { abortCalls(it) }
        try {
            workers?.shutdownNow()
        } catch (_: Exception) {
        }
        workers = null
        super.onDestroy()
    }

    /** Track Wi-Fi / mobile transport and auto-resume tasks parked on "等待 Wi-Fi". */
    private fun registerNetworkWatcher() {
        try {
            val cm = getSystemService(ConnectivityManager::class.java)
            refreshNetState(cm)
            val cb = object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) {
                    refreshNetState(cm)
                    onNetChanged()
                }

                override fun onLost(network: Network) {
                    refreshNetState(cm)
                }

                override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
                    refreshNetState(cm)
                    onNetChanged()
                }
            }
            cm.registerDefaultNetworkCallback(cb)
            netCallback = cb
        } catch (_: Exception) {
        }
    }

    private fun refreshNetState(cm: ConnectivityManager) {
        try {
            val caps = cm.getNetworkCapabilities(cm.activeNetwork)
            NetState.isWifi = caps?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true
            NetState.isMobile = caps?.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) == true
        } catch (_: Exception) {
        }
    }

    /** Wi-Fi came back: wake tasks that were parked waiting for Wi-Fi. */
    private fun onNetChanged() {
        if (!NetState.isWifi) return
        var any = false
        for (t in DownloadStore.snapshot()) {
            if (t.status == "paused" && t.error.startsWith("等待 Wi-Fi")) {
                t.pauseRequested = false
                t.error = ""
                t.status = "queued"
                any = true
            }
        }
        if (any) {
            DownloadStore.running = true
            finishing = false
            try {
                startForegroundCompat()
            } catch (_: Exception) {
            }
            pump()
            DownloadStore.persist(applicationContext)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val action = intent?.action ?: return START_NOT_STICKY
        when (action) {
            ACTION_START -> {
                val items = parseItems(intent)
                if (items.isEmpty()) {
                    stopSelf()
                    return START_NOT_STICKY
                }
                DownloadStore.add(items)
                DownloadStore.persist(applicationContext)
                DownloadStore.running = true
                finishing = false
                startForegroundCompat()
                pump()
                return START_NOT_STICKY
            }
            ACTION_PAUSE -> findTask(intent)?.let { t ->
                t.pauseRequested = true
                if (t.status == "queued") t.status = "paused"
            }
            ACTION_RESUME -> findTask(intent)?.let { resumeTask(it) }
            ACTION_CANCEL -> cancelTask(intent.getStringExtra(EXTRA_TASK_ID) ?: "")
            ACTION_REMOVE -> removeTask(intent.getStringExtra(EXTRA_TASK_ID) ?: "")
            ACTION_RETRY -> findTask(intent)?.let { retryTask(it) }
            ACTION_PAUSE_ALL -> pauseAll()
            ACTION_RESUME_ALL -> resumeAll()
            ACTION_CLEAR_DONE -> clearDone()
        }
        pump()
        DownloadStore.persist(applicationContext)
        return START_NOT_STICKY
    }

    private fun findTask(intent: Intent?): DownloadStore.Task? {
        val id = intent?.getStringExtra(EXTRA_TASK_ID) ?: return null
        return DownloadStore.snapshot().firstOrNull { it.id == id }
    }

    private fun parseItems(intent: Intent): List<DownloadStore.Task> {
        val json = intent.getStringExtra(EXTRA_FILES) ?: "[]"
        val pan = intent.getStringExtra(EXTRA_PAN) ?: PAN_QUARK
        val pwdId = intent.getStringExtra(EXTRA_PWD_ID) ?: ""
        val passcode = intent.getStringExtra(EXTRA_PASSCODE) ?: ""
        val stoken = intent.getStringExtra(EXTRA_STOKEN) ?: ""
        val out = ArrayList<DownloadStore.Task>()
        try {
            val arr = JSONArray(json)
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                out.add(
                    DownloadStore.Task(
                        id = "t" + System.nanoTime() + "_" + i,
                        fid = o.optString("fid"),
                        fidToken = o.optString("fid_token"),
                        pdirFid = o.optString("pdir_fid"),
                        name = o.optString("name"),
                        relpath = o.optString("relpath"),
                        size = o.optLong("size"),
                        pan = pan,
                        pwdId = pwdId,
                        passcode = passcode,
                        stoken = stoken
                    )
                )
            }
        } catch (_: Exception) {
        }
        return out
    }

    private fun createChannels() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = getSystemService(NotificationManager::class.java)
            val ch = NotificationChannel(CHANNEL_ID, "KLEE 下载进度", NotificationManager.IMPORTANCE_LOW)
            ch.description = "下载进度通知"
            nm.createNotificationChannel(ch)
            val done = NotificationChannel(CHANNEL_DONE, "KLEE 下载完成", NotificationManager.IMPORTANCE_DEFAULT)
            done.description = "下载完成提醒"
            nm.createNotificationChannel(done)
        }
    }

    private fun openAppIntent(tab: String): PendingIntent {
        val i = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra(MainActivity.EXTRA_TAB, tab)
        }
        return PendingIntent.getActivity(
            this, tab.hashCode(), i,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
    }

    private fun buildProgressNotification(): android.app.Notification {
        val snap = DownloadStore.snapshot()
        val active = snap.count { it.status == "downloading" || it.status == "signing" }
        val queued = snap.count { it.status == "queued" }
        val cur = snap.firstOrNull { it.status == "downloading" || it.status == "signing" }
        val totalDone = snap.sumOf { it.done }
        val totalSize = snap.sumOf { if (it.size > 0) it.size else it.done }
        val pct = if (totalSize > 0) ((totalDone * 100) / totalSize).toInt().coerceIn(0, 100) else 0
        val speed = snap.sumOf { it.speed }
        val text = when {
            cur != null -> {
                val p = if (cur.size > 0) ((cur.done * 100) / cur.size).toInt() else 0
                "${cur.name.take(18)} · $p% · ${fmtSpeed(speed)}"
            }
            active > 0 -> "准备中…"
            queued > 0 -> "排队 $queued 个"
            else -> "已完成"
        }
        val pauseAll = PendingIntent.getService(
            this, 3,
            Intent(this, DownloadService::class.java).setAction(ACTION_PAUSE_ALL),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle("KLEE 手机直下" + if (active + queued > 0) " · ${active + queued} 个任务" else "")
            .setContentText(text)
            .setOnlyAlertOnce(true)
            .setOngoing(true)
            .setContentIntent(openAppIntent("download"))
            .addAction(0, "暂停全部", pauseAll)
            .setProgress(100, pct, false)
            .build()
    }

    private fun startForegroundCompat() {
        val n = buildProgressNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIF_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        } else {
            startForeground(NOTIF_ID, n)
        }
    }

    private fun updateProgressNotification() {
        try {
            updateTaskNotifications()
            val snap = DownloadStore.snapshot()
            if (snap.none { it.status == "downloading" || it.status == "signing" || it.status == "queued" }) return
            getSystemService(NotificationManager::class.java).notify(NOTIF_ID, buildProgressNotification())
        } catch (_: Exception) {
        }
    }

    // ---- per-task notifications with pause/resume/cancel/retry actions

    private fun taskNotifId(t: DownloadStore.Task): Int = NOTIF_TASK_BASE + (t.id.hashCode() and 0x3FF)

    private fun svcPendingIntent(action: String, taskId: String): PendingIntent {
        val i = Intent(this, DownloadService::class.java).apply {
            this.action = action
            putExtra(EXTRA_TASK_ID, taskId)
        }
        return PendingIntent.getService(
            this, taskId.hashCode() * 31 + action.hashCode(), i,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
    }

    private fun cancelTaskNotif(t: DownloadStore.Task) {
        try {
            getSystemService(NotificationManager::class.java).cancel(taskNotifId(t))
        } catch (_: Exception) {
        }
        lastTaskNotif.remove(t.id)
    }

    /** One notification per task, showing state and its action buttons. */
    private fun updateTaskNotifications() {
        val nm = getSystemService(NotificationManager::class.java)
        val snap = DownloadStore.snapshot()
        for (t in snap) {
            val show = t.status == "downloading" || t.status == "signing" ||
                t.status == "queued" || t.status == "paused" || t.status == "error"
            if (!show) {
                cancelTaskNotif(t)
                continue
            }
            val pct = if (t.size > 0) ((t.done * 100) / t.size).toInt().coerceIn(0, 100) else 0
            val key = t.status + "|" + pct
            if (lastTaskNotif[t.id] == key) continue
            lastTaskNotif[t.id] = key
            try {
                nm.notify(taskNotifId(t), buildTaskNotification(t, pct))
            } catch (_: Exception) {
            }
        }
        // tasks removed from the store -> drop their notifications
        val ids = ArrayList(lastTaskNotif.keys)
        for (id in ids) {
            if (snap.none { it.id == id }) {
                try {
                    nm.cancel(NOTIF_TASK_BASE + (id.hashCode() and 0x3FF))
                } catch (_: Exception) {
                }
                lastTaskNotif.remove(id)
            }
        }
    }

    private fun buildTaskNotification(t: DownloadStore.Task, pct: Int): android.app.Notification {
        val b = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle(t.name.take(40))
            .setOnlyAlertOnce(true)
            .setContentIntent(openAppIntent("download"))
        when (t.status) {
            "downloading", "signing" -> {
                val sub = if (t.status == "signing") "准备中…" else "$pct% · ${fmtSpeed(t.speed)}"
                b.setContentText(sub)
                    .setProgress(100, pct, t.status == "signing")
                    .addAction(0, "暂停", svcPendingIntent(ACTION_PAUSE, t.id))
                    .addAction(0, "取消", svcPendingIntent(ACTION_CANCEL, t.id))
            }
            "queued" -> b.setContentText("排队中")
                .addAction(0, "取消", svcPendingIntent(ACTION_CANCEL, t.id))
            "paused" -> b.setContentText("已暂停 · $pct%")
                .setProgress(100, pct, false)
                .addAction(0, "继续", svcPendingIntent(ACTION_RESUME, t.id))
                .addAction(0, "取消", svcPendingIntent(ACTION_CANCEL, t.id))
            "error" -> b.setContentText("出错：${t.error.take(48)}")
                .addAction(0, "重试", svcPendingIntent(ACTION_RETRY, t.id))
                .addAction(0, "取消", svcPendingIntent(ACTION_CANCEL, t.id))
        }
        return b.build()
    }

    private fun notifyDone(t: DownloadStore.Task) {
        try {
            val b = NotificationCompat.Builder(this, CHANNEL_DONE)
                .setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setContentTitle("下载完成 · " + t.name.take(28))
                .setContentText("已保存到 " + t.savedPath.ifEmpty { "Download/KLEE" })
                .setAutoCancel(true)
                .setContentIntent(openAppIntent("history"))
            if (t.uri.isNotEmpty()) {
                try {
                    val oi = Intent(Intent.ACTION_VIEW).apply {
                        setDataAndType(Uri.parse(t.uri), mimeOf(t.name))
                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
                    }
                    val pi = PendingIntent.getActivity(
                        this, 500 + (t.id.hashCode() and 0xFF), oi,
                        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
                    )
                    b.addAction(0, "打开文件", pi)
                } catch (_: Exception) {
                }
            }
            val id = NOTIF_DONE_BASE + (t.id.hashCode() and 0x1FF)
            getSystemService(NotificationManager::class.java).notify(id, b.build())
        } catch (_: Exception) {
        }
    }

    private fun ensureWorkers() {
        if (workers == null || workers?.isShutdown == true) {
            workers = Executors.newFixedThreadPool(MAX_CONCURRENT)
        }
    }

    private fun pump() {
        synchronized(pumpLock) {
            val snap = DownloadStore.snapshot()
            if (snap.isEmpty()) {
                finishIfIdle()
                return
            }
            ensureWorkers()
            var active = activeIds.size
            for (t in snap) {
                if (active >= MAX_CONCURRENT) break
                if (t.status == "queued" && !t.pauseRequested && !t.cancelRequested && !activeIds.contains(t.id)) {
                    activeIds.add(t.id)
                    active++
                    workers?.execute { runTask(t) }
                }
            }
            updateProgressNotification()
            finishIfIdle()
        }
    }

    private fun finishIfIdle() {
        val snap = DownloadStore.snapshot()
        val busy = snap.any { it.status == "queued" || it.status == "downloading" || it.status == "signing" }
        if (busy || activeIds.isNotEmpty() || finishing) return
        finishing = true
        DownloadStore.running = false
        DownloadStore.persist(applicationContext)
        updateTaskNotifications()
        try {
            workers?.shutdown()
        } catch (_: Exception) {
        }
        workers = null
        try {
            stopForeground(STOP_FOREGROUND_DETACH)
        } catch (_: Exception) {
        }
        try {
            getSystemService(NotificationManager::class.java).cancel(NOTIF_ID)
        } catch (_: Exception) {
        }
        stopSelf()
    }

    private fun resumeTask(t: DownloadStore.Task) {
        t.pauseRequested = false
        t.cancelRequested = false
        if (t.status == "paused" || t.status == "error") {
            t.status = "queued"
            DownloadStore.running = true
            finishing = false
            startForegroundCompat()
        }
    }

    /** Delete the partial output of a task that is no longer actively downloading. */
    private fun deletePartial(t: DownloadStore.Task) {
        try {
            if (t.uri.isNotEmpty()) {
                if (t.uri.startsWith("content://")) {
                    try {
                        contentResolver.delete(Uri.parse(t.uri), null, null)
                    } catch (_: Exception) {
                    }
                } else if (t.uri.startsWith("file://")) {
                    try {
                        File(Uri.parse(t.uri).path ?: "").delete()
                    } catch (_: Exception) {
                    }
                }
            }
        } catch (_: Exception) {
        }
        t.uri = ""
        t.savedPath = ""
        t.done = 0
        t.segState = ""
    }

    private fun retryTask(t: DownloadStore.Task) {
        t.error = ""
        t.cancelRequested = false
        t.pauseRequested = false
        if (t.status == "canceled") {
            deletePartial(t)
        }
        t.status = "queued"
        DownloadStore.running = true
        finishing = false
        startForegroundCompat()
    }

    private fun cancelTask(taskId: String) {
        val snap = DownloadStore.snapshot()
        val targets = if (taskId.isEmpty()) snap else listOfNotNull(snap.firstOrNull { it.id == taskId })
        for (t in targets) {
            t.cancelRequested = true
            // Break out of blocking inp.read() immediately instead of waiting for readTimeout.
            abortCalls(t.id)
            deletePartial(t)
            t.status = "canceled"
            t.speed = 0
            t.segState = ""
            t.done = 0
            cancelTaskNotif(t)
        }
        if (targets.isNotEmpty()) updateProgressNotification()
    }

    private fun removeTask(taskId: String) {
        val t = DownloadStore.snapshot().firstOrNull { it.id == taskId } ?: return
        t.cancelRequested = true
        abortCalls(t.id)
        synchronized(DownloadStore.tasks) { DownloadStore.tasks.remove(t) }
        if (t.status != "done") deletePartial(t)
        cancelTaskNotif(t)
        DownloadStore.persist(applicationContext)
    }

    private fun pauseAll() {
        for (t in DownloadStore.snapshot()) {
            when (t.status) {
                "queued" -> t.status = "paused"
                "downloading", "signing" -> {
                    t.pauseRequested = true
                    abortCalls(t.id)
                }
            }
        }
    }

    private fun resumeAll() {
        var any = false
        for (t in DownloadStore.snapshot()) {
            if (t.status == "paused") {
                t.pauseRequested = false
                t.status = "queued"
                any = true
            }
        }
        if (any) {
            DownloadStore.running = true
            finishing = false
            startForegroundCompat()
        }
    }

    private fun clearDone() {
        synchronized(DownloadStore.tasks) {
            DownloadStore.tasks.removeAll { it.status == "done" || it.status == "canceled" }
        }
    }

    private fun runTask(t: DownloadStore.Task) {
        try {
            if (t.cancelRequested) {
                t.status = "canceled"
                return
            }
            if (t.pauseRequested) {
                t.status = "paused"
                return
            }
            if (KleePrefs.wifiOnly(this) && !NetState.isWifi) {
                t.status = "paused"
                t.error = WIFI_WAIT_MSG
                return
            }
            // disk space guard: refuse to start if remaining space can't hold the file + margin
            if (t.size > 0) {
                val free = freeBytes()
                if (free in 1 until (t.size + MIN_FREE_MARGIN)) {
                    t.status = "error"
                    t.error = "存储空间不足：需要 ${fmtSize(t.size + MIN_FREE_MARGIN)}，可用 ${fmtSize(free)}"
                    return
                }
            }
            t.status = "signing"
            t.error = ""
            if (t.cancelRequested) throw CancelSignal()
            if (t.pauseRequested) throw PauseSignal()
            val s = PanSession(t.pan, t.pwdId, t.passcode, t.stoken, "", "")
            val tok = if (t.fidToken.isNotEmpty()) t.fidToken else PanApi.findFidToken(s, t.pdirFid, t.fid)
            if (t.cancelRequested) throw CancelSignal()
            val node = PanNode(t.fid, t.name, false, t.size, tok, t.relpath, t.pdirFid)
            val url = PanApi.sign(s, node)
            if (t.cancelRequested) throw CancelSignal()
            t.status = "downloading"
            // big files: N concurrent byte-range segments (fresh start or multi resume);
            // small files / legacy single-stream partials stay on one connection
            val useMulti = t.size >= MULTI_MIN_SIZE && (t.segState.isNotEmpty() || t.done == 0L)
            if (useMulti) {
                try {
                    downloadMulti(t, s, node, url)
                } catch (_: FallbackToSingle) {
                    // CDN ignored Range -> restart as a plain single stream
                    t.segState = ""
                    t.done = 0
                    t.uri = ""
                    t.savedPath = ""
                    downloadWithResume(t, s, url)
                }
            } else {
                downloadWithResume(t, s, url)
            }
            if (t.status == "downloading") {
                val vErr = verifyDownload(t, s, node)
                if (vErr != null) throw RuntimeException(vErr)
                t.status = "done"
                t.speed = 0
                t.segState = ""
                if (t.size <= 0) t.size = t.done
                HistoryStore.add(
                    applicationContext,
                    HistoryItem(
                        name = t.name,
                        size = t.size,
                        path = t.savedPath,
                        uri = t.uri,
                        time = System.currentTimeMillis(),
                        pan = t.pan,
                        pwdId = t.pwdId,
                        passcode = t.passcode,
                        fid = t.fid,
                        fidToken = tok,
                        pdirFid = t.pdirFid,
                        relpath = t.relpath
                    )
                )
                notifyDone(t)
                if (KleePrefs.autoUnzip(this) && KleePrefs.treeUri(this).isEmpty()) {
                    unzipIfNeeded(t)
                }
            }
        } catch (e: PauseSignal) {
            t.status = "paused"
            t.speed = 0
        } catch (e: CancelSignal) {
            t.status = "canceled"
            t.speed = 0
        } catch (e: Exception) {
            if (t.cancelRequested) {
                t.status = "canceled"
            } else {
                t.status = "error"
                t.error = e.message ?: e.javaClass.simpleName
            }
            t.speed = 0
        } finally {
            activeIds.remove(t.id)
            DownloadStore.persist(applicationContext)
            pump()
        }
    }

    /** Thrown inside the multi-segment path when the CDN ignores Range (answers 200). */
    private class FallbackToSingle : Exception()

    private data class Seg(var start: Long, var end: Long, var cur: Long)

    private fun serializeSegs(segs: List<Seg>): String =
        segs.joinToString(",") { "${it.start}-${it.end}:${it.cur}" }

    private fun parseSegs(s: String): MutableList<Seg>? {
        if (s.isEmpty()) return null
        val out = ArrayList<Seg>()
        try {
            for (part in s.split(",")) {
                val seg = part.split(":")
                val range = seg[0].split("-")
                out.add(Seg(range[0].toLong(), range[1].toLong(), seg[1].toLong()))
            }
        } catch (_: Exception) {
            return null
        }
        return if (out.isEmpty()) null else out
    }

    /** Random-access sink for multi-segment writing (positional writes, no seek). */
    private inner class RandomSink(
        private val uri: Uri?,
        private val file: File?,
        private val api29: Boolean
    ) {
        private val pfd: android.os.ParcelFileDescriptor?
        private val channel: FileChannel

        init {
            if (uri != null) {
                val p = contentResolver.openFileDescriptor(uri, "rw")
                    ?: throw RuntimeException("打开文件失败")
                pfd = p
                channel = FileOutputStream(p.fileDescriptor).channel
            } else {
                pfd = null
                val f = file ?: throw RuntimeException("目标文件为空")
                channel = RandomAccessFile(f, "rw").channel
            }
        }

        fun writeAt(buf: ByteArray, n: Int, pos: Long) {
            val bb = ByteBuffer.wrap(buf, 0, n)
            var p = pos
            while (bb.hasRemaining()) {
                val w = channel.write(bb, p)
                if (w <= 0) throw RuntimeException("写入失败")
                p += w
            }
        }

        fun finish() {
            try {
                channel.force(false)
            } catch (_: Exception) {
            }
            try {
                channel.close()
            } catch (_: Exception) {
            }
            try {
                pfd?.close()
            } catch (_: Exception) {
            }
            if (api29 && uri != null) {
                val v = ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }
                try {
                    contentResolver.update(uri, v, null, null)
                } catch (_: Exception) {
                }
            }
        }

        fun detach() {
            try {
                channel.force(false)
            } catch (_: Exception) {
            }
            try {
                channel.close()
            } catch (_: Exception) {
            }
            try {
                pfd?.close()
            } catch (_: Exception) {
            }
        }

        fun abort() {
            try {
                channel.close()
            } catch (_: Exception) {
            }
            try {
                pfd?.close()
            } catch (_: Exception) {
            }
            if (uri != null) {
                try {
                    contentResolver.delete(uri, null, null)
                } catch (_: Exception) {
                }
            } else if (file != null) {
                try {
                    file.delete()
                } catch (_: Exception) {
                }
            }
        }
    }

    /**
     * Parallel segment download: the file is split into SEG_COUNT byte ranges, each
     * fetched by its own Range connection and written at its offset. Progress of every
     * segment is kept in t.segState ("start-end:cur,...") so pause / process death can
     * resume segment by segment with Range.
     */
    private fun downloadMulti(t: DownloadStore.Task, s: PanSession, node: PanNode, firstUrl: String) {
        val total = t.size
        if (total <= 0) throw FallbackToSingle()
        var segs = parseSegs(t.segState)
        if (segs == null) {
            val n = KleePrefs.segCount(this).toLong().coerceIn(2, 64)
            val len = (total + n - 1) / n
            val list = ArrayList<Seg>()
            var st = 0L
            while (st < total) {
                val en = minOf(total - 1, st + len - 1)
                list.add(Seg(st, en, st))
                st = en + 1
            }
            segs = list
            // discard a leftover single-stream target from an earlier attempt
            if (t.uri.isNotEmpty()) {
                try {
                    val u = Uri.parse(t.uri)
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                        contentResolver.delete(u, null, null)
                    } else {
                        File(u.path ?: "").delete()
                    }
                } catch (_: Exception) {
                }
                t.uri = ""
                t.savedPath = ""
            }
            t.done = 0
        }
        val segList = segs!!
        val target = ensureTarget(t)
        val sink = RandomSink(target.uri, target.file, KleePrefs.treeUri(this).isEmpty() && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q)
        val doneRef = AtomicLong(segList.sumOf { (it.cur - it.start).coerceAtLeast(0) })
        t.done = doneRef.get()
        t.segState = serializeSegs(segList)

        val urlLock = Any()
        var curUrl = firstUrl
        val failRef = java.util.concurrent.atomic.AtomicBoolean(false)
        val pool = Executors.newFixedThreadPool(segList.size)
        val futures = ArrayList<Future<*>>()

        fun worker(seg: Seg) {
            var tries = 0
            while (seg.cur <= seg.end) {
                if (t.cancelRequested) throw CancelSignal()
                if (t.pauseRequested) throw PauseSignal()
                if (KleePrefs.wifiOnly(this@DownloadService) && !NetState.isWifi) {
                    t.error = WIFI_WAIT_MSG
                    throw PauseSignal()
                }
                try {
                    val u = synchronized(urlLock) { curUrl }
                    val rb = Request.Builder().url(u).apply {
                        PanApi.downloadHeaders(s.pan).forEach { (k, v) -> header(k, v) }
                        header("Range", "bytes=${seg.cur}-${seg.end}")
                    }
                    val call = client.newCall(rb.build())
                    trackCall(t.id, call)
                    try {
                        call.execute().use { resp ->
                        if (resp.code == 200) throw FallbackToSingle()
                        if (resp.code == 416) {
                            seg.cur = seg.end + 1
                            return
                        }
                        if (resp.code != 206) throw RuntimeException("CDN HTTP ${resp.code}")
                        val body = resp.body ?: throw RuntimeException("响应为空")
                        val crTotal = parseTotal(resp.header("Content-Range"))
                        if (crTotal != null && crTotal > 0 && t.size <= 0) t.size = crTotal
                        body.byteStream().use { inp ->
                            val buf = ByteArray(64 * 1024)
                            while (seg.cur <= seg.end) {
                                if (t.cancelRequested) throw CancelSignal()
                                if (t.pauseRequested) throw PauseSignal()
                                if (failRef.get()) throw RuntimeException("abort")
                                if (KleePrefs.wifiOnly(this@DownloadService) && !NetState.isWifi) {
                                    t.error = WIFI_WAIT_MSG
                                    throw PauseSignal()
                                }
                                val want = minOf(buf.size.toLong(), seg.end - seg.cur + 1).toInt()
                                val n = inp.read(buf, 0, want)
                                if (n <= 0) break
                                SpeedLimiter.acquire(n)
                                if (t.cancelRequested) throw CancelSignal()
                                if (t.pauseRequested) throw PauseSignal()
                                sink.writeAt(buf, n, seg.cur)
                                seg.cur += n
                                t.done = doneRef.addAndGet(n.toLong())
                            }
                        }
                        }
                    } finally {
                        untrackCall(t.id, call)
                    }
                    if (seg.cur <= seg.end) throw RuntimeException("分片连接提前结束")
                } catch (e: PauseSignal) {
                    throw e
                } catch (e: CancelSignal) {
                    throw e
                } catch (e: FallbackToSingle) {
                    throw e
                } catch (e: Exception) {
                    tries++
                    failRef.set(true)
                    if (t.cancelRequested) throw CancelSignal()
                    if (t.pauseRequested) throw PauseSignal()
                    if (tries > 2) throw e
                    failRef.set(false)
                    try {
                        Thread.sleep(600)
                    } catch (_: InterruptedException) {
                    }
                    // refresh the signed URL before retrying the segment
                    try {
                        val fresh = PanApi.sign(s, node)
                        synchronized(urlLock) { curUrl = fresh }
                    } catch (_: Exception) {
                    }
                }
            }
        }

        var lastTick = System.currentTimeMillis()
        var lastDone = doneRef.get()
        try {
            for (sg in segList) futures.add(pool.submit { worker(sg) })
            var shutdownIssued = false
            while (true) {
                if (t.cancelRequested || t.pauseRequested) {
                    abortCalls(t.id)
                    pool.shutdownNow()
                    throw if (t.cancelRequested) CancelSignal() else PauseSignal()
                }
                if (!shutdownIssued && failRef.get()) {
                    shutdownIssued = true
                    abortCalls(t.id)
                    pool.shutdownNow()
                }
                val now = System.currentTimeMillis()
                if (now - lastTick >= 400) {
                    val d = doneRef.get()
                    val dt = now - lastTick
                    if (dt > 0) t.speed = ((d - lastDone) * 1000) / dt
                    lastDone = d
                    lastTick = now
                    updateProgressNotification()
                    if (now - lastPersistTick >= 3000) {
                        lastPersistTick = now
                        t.segState = serializeSegs(segList)
                        DownloadStore.persist(applicationContext)
                    }
                }
                if (futures.all { it.isDone }) break
                try {
                    Thread.sleep(100)
                } catch (_: InterruptedException) {
                }
            }
            for (f in futures) {
                try {
                    f.get()
                } catch (e: ExecutionException) {
                    throw (e.cause ?: e)
                }
            }
            sink.finish()
            t.done = total
            t.speed = 0
            t.segState = ""
        } catch (e: Throwable) {
            pool.shutdownNow()
            try {
                pool.awaitTermination(2, TimeUnit.SECONDS)
            } catch (_: Exception) {
            }
            when (e) {
                is PauseSignal -> {
                    t.segState = serializeSegs(segList)
                    if (KleePrefs.wifiOnly(this) && !NetState.isWifi) t.error = WIFI_WAIT_MSG
                    sink.detach()
                    throw e
                }
                is CancelSignal -> {
                    sink.abort()
                    t.segState = ""
                    t.done = 0
                    throw e
                }
                is FallbackToSingle -> {
                    sink.detach()
                    throw e
                }
                else -> {
                    t.segState = serializeSegs(segList)
                    sink.detach()
                    throw e
                }
            }
        } finally {
            try {
                pool.shutdownNow()
            } catch (_: Exception) {
            }
        }
    }

    // ---- post-completion verification: size + first/last 16-byte spot check

    private fun actualSize(t: DownloadStore.Task): Long {
        return try {
            if (t.uri.isEmpty()) return -1
            if (t.uri.startsWith("content://") || Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                contentResolver.openFileDescriptor(Uri.parse(t.uri), "r")?.use { it.statSize } ?: -1
            } else {
                File(Uri.parse(t.uri).path ?: "").length()
            }
        } catch (_: Exception) {
            -1
        }
    }

    private fun fetchRange(s: PanSession, url: String, from: Long, to: Long): ByteArray? {
        return try {
            val rb = Request.Builder().url(url).apply {
                PanApi.downloadHeaders(s.pan).forEach { (k, v) -> header(k, v) }
                header("Range", "bytes=$from-$to")
            }
            client.newCall(rb.build()).execute().use { resp ->
                if (!resp.isSuccessful) return null
                val body = resp.body ?: return null
                val want = (to - from + 1).toInt()
                val bytes = body.bytes()
                if (bytes.size < want) null else bytes.copyOf(want)
            }
        } catch (_: Exception) {
            null
        }
    }

    private fun readLocalEnds(t: DownloadStore.Task): Pair<ByteArray, ByteArray>? {
        try {
            val head = ByteArray(16)
            val tail = ByteArray(16)
            if (t.uri.startsWith("content://") || Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                contentResolver.openFileDescriptor(Uri.parse(t.uri), "r")?.use { p ->
                    java.io.FileInputStream(p.fileDescriptor).use { fis ->
                        val ch = fis.channel
                        val hb = ByteBuffer.wrap(head)
                        var p1 = 0L
                        while (hb.hasRemaining()) {
                            val r = ch.read(hb, p1)
                            if (r <= 0) return null
                            p1 += r
                        }
                        val tb = ByteBuffer.wrap(tail)
                        var p2 = t.size - 16
                        while (tb.hasRemaining()) {
                            val r = ch.read(tb, p2)
                            if (r <= 0) return null
                            p2 += r
                        }
                    }
                }
            } else {
                RandomAccessFile(File(Uri.parse(t.uri).path ?: ""), "r").use { raf ->
                    raf.seek(0)
                    if (raf.read(head) < 16) return null
                    raf.seek(t.size - 16)
                    if (raf.read(tail) < 16) return null
                }
            }
            return Pair(head, tail)
        } catch (_: Exception) {
            return null
        }
    }

    /**
     * Returns null when OK, or an error message. A failed CDN probe is ignored (null)
     * so a flaky network never fails a file that actually downloaded fine.
     */
    private fun verifyDownload(t: DownloadStore.Task, s: PanSession, node: PanNode): String? {
        return try {
            val total = t.size
            val actual = actualSize(t)
            if (total > 0 && actual > 0 && actual != total) {
                return "校验失败：大小不符（$actual / $total）"
            }
            if (total >= 64) {
                val url = PanApi.sign(s, node)
                val head = fetchRange(s, url, 0, 15) ?: return null
                val tail = fetchRange(s, url, total - 16, total - 1) ?: return null
                val local = readLocalEnds(t) ?: return null
                if (!local.first.contentEquals(head) || !local.second.contentEquals(tail)) {
                    return "校验失败：首尾字节与源文件不一致"
                }
            }
            null
        } catch (_: Exception) {
            null
        }
    }

    private fun downloadWithResume(t: DownloadStore.Task, s: PanSession, url: String) {
        val resumeFrom = if (t.uri.isNotEmpty() && t.done > 0) t.done else 0L
        if (resumeFrom > 0 && t.size > 0 && resumeFrom >= t.size) {
            t.done = t.size
            return
        }
        val reqBuilder = Request.Builder().url(url).apply {
            PanApi.downloadHeaders(s.pan).forEach { (k, v) -> header(k, v) }
        }
        if (resumeFrom > 0) reqBuilder.header("Range", "bytes=$resumeFrom-")
        val call = client.newCall(reqBuilder.build())
        trackCall(t.id, call)
        try {
            call.execute().use { resp ->
            if (resp.code == 416) {
                t.done = if (t.size > 0) t.size else t.done
                return
            }
            if (!resp.isSuccessful) throw RuntimeException("CDN HTTP ${resp.code}")
            val body = resp.body ?: throw RuntimeException("响应为空")
            val isPartial = resp.code == 206
            val startDone: Long
            val totalLen: Long
            if (isPartial && resumeFrom > 0) {
                startDone = resumeFrom
                totalLen = parseTotal(resp.header("Content-Range")) ?: t.size
            } else {
                startDone = 0L
                totalLen = if (body.contentLength() > 0) body.contentLength() else t.size
            }
            val sink = openSink(t, append = startDone > 0)
            t.done = startDone
            try {
                body.byteStream().use { inp ->
                    val buf = ByteArray(64 * 1024)
                    var lastTick = System.currentTimeMillis()
                    var bytesTick = 0L
                    while (true) {
                        if (t.cancelRequested) throw CancelSignal()
                        if (t.pauseRequested) throw PauseSignal()
                        val n = inp.read(buf)
                        if (n <= 0) break
                        SpeedLimiter.acquire(n)
                        if (t.cancelRequested) throw CancelSignal()
                        if (t.pauseRequested) throw PauseSignal()
                        sink.write(buf, n)
                        t.done += n
                        bytesTick += n
                        val now = System.currentTimeMillis()
                        if (now - lastTick >= 400) {
                            t.speed = (bytesTick * 1000) / (now - lastTick)
                            lastTick = now
                            bytesTick = 0
                            updateProgressNotification()
                            // checkpoint progress so a process kill still resumes from here
                            if (now - lastPersistTick >= 3000) {
                                lastPersistTick = now
                                DownloadStore.persist(applicationContext)
                            }
                        }
                    }
                }
                sink.finish()
                if (totalLen > 0 && t.size <= 0) t.size = totalLen
            } catch (e: PauseSignal) {
                sink.detach()
                throw e
            } catch (e: CancelSignal) {
                sink.abort()
                throw e
            } catch (e: Exception) {
                sink.detach()
                throw e
            }
            }
        } finally {
            untrackCall(t.id, call)
        }
    }

    private fun parseTotal(contentRange: String?): Long? {
        if (contentRange.isNullOrEmpty()) return null
        val idx = contentRange.lastIndexOf('/')
        if (idx < 0) return null
        return contentRange.substring(idx + 1).trim().toLongOrNull()
    }

    private fun safeName(name: String): String {
        val cleaned = name.replace(Regex("[/\\\\:*?\"<>|]"), "_").trim()
        return cleaned.ifEmpty { "download.bin" }
    }

    private inner class OutputSink(
        private val uri: Uri?,
        private val file: File?,
        private val stream: OutputStream,
        private val api29: Boolean
    ) {
        fun write(buf: ByteArray, n: Int) = stream.write(buf, 0, n)

        fun finish() {
            try {
                stream.flush()
            } catch (_: Exception) {
            }
            try {
                stream.close()
            } catch (_: Exception) {
            }
            if (api29 && uri != null) {
                val v = ContentValues().apply {
                    put(MediaStore.MediaColumns.IS_PENDING, 0)
                }
                try {
                    contentResolver.update(uri, v, null, null)
                } catch (_: Exception) {
                }
            }
        }

        /** Close without finalizing: keeps the partial file so resume works. */
        fun detach() {
            try {
                stream.flush()
            } catch (_: Exception) {
            }
            try {
                stream.close()
            } catch (_: Exception) {
            }
        }

        fun abort() {
            try {
                stream.close()
            } catch (_: Exception) {
            }
            if (uri != null) {
                try {
                    contentResolver.delete(uri, null, null)
                } catch (_: Exception) {
                }
            } else if (file != null) {
                try {
                    file.delete()
                } catch (_: Exception) {
                }
            }
        }
    }

    /** Relative folder under the public Download dir, honoring auto-organize. */
    private fun relativeDir(t: DownloadStore.Task): String =
        if (KleePrefs.autoOrganize(this)) "Download/KLEE/" + categoryOf(t.name) else "Download/KLEE"

    private data class Target(val uri: Uri?, val file: File?)

    /** Create (or reuse) the destination file entry without opening a stream. */
    private fun ensureTarget(t: DownloadStore.Task): Target {
        val name = safeName(t.name)
        val treeStr = KleePrefs.treeUri(this)
        if (treeStr.isNotEmpty()) {
            // SAF custom directory: create the document inside the chosen tree
            var uri: Uri? = if (t.uri.isNotEmpty()) Uri.parse(t.uri) else null
            if (uri == null) {
                val tree = Uri.parse(treeStr)
                val parent = android.provider.DocumentsContract.buildDocumentUriUsingTree(
                    tree, android.provider.DocumentsContract.getTreeDocumentId(tree)
                )
                uri = android.provider.DocumentsContract.createDocument(contentResolver, parent, mimeOf(name), name)
                    ?: throw RuntimeException("自定义目录创建文件失败")
                t.uri = uri.toString()
            }
            val label = KleePrefs.treeLabel(this).ifEmpty { "自定义目录" }
            t.savedPath = "$label/$name"
            return Target(uri, null)
        }
        val relDir = relativeDir(t)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            var uri: Uri? = if (t.uri.isNotEmpty()) Uri.parse(t.uri) else null
            if (uri == null) {
                val values = ContentValues().apply {
                    put(MediaStore.Downloads.DISPLAY_NAME, name)
                    put(MediaStore.Downloads.MIME_TYPE, mimeOf(name))
                    put(MediaStore.Downloads.RELATIVE_PATH, relDir)
                    put(MediaStore.Downloads.IS_PENDING, 1)
                }
                uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
                    ?: throw RuntimeException("MediaStore 创建文件失败")
                t.uri = uri.toString()
            }
            t.savedPath = "$relDir/$name"
            return Target(uri, null)
        } else {
            val dir = File(
                Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS),
                relDir.removePrefix("Download/")
            )
            if (!dir.exists()) dir.mkdirs()
            val file: File = if (t.uri.isNotEmpty()) {
                File(Uri.parse(t.uri).path ?: "")
            } else {
                var f = File(dir, name)
                if (f.exists() && t.done == 0L) {
                    val stem = name.substringBeforeLast('.', name)
                    val ext = if (name.contains('.')) "." + name.substringAfterLast('.') else ""
                    var n = 1
                    while (f.exists()) {
                        f = File(dir, "$stem ($n)$ext")
                        n++
                    }
                }
                f
            }
            t.uri = Uri.fromFile(file).toString()
            t.savedPath = "$relDir/${file.name}"
            return Target(null, file)
        }
    }

    private fun openSink(t: DownloadStore.Task, append: Boolean): OutputSink {
        val target = ensureTarget(t)
        if (target.uri != null) {
            val mode = if (append) "wa" else "wt"
            val out = contentResolver.openOutputStream(target.uri, mode)
                ?: throw RuntimeException("打开输出失败")
            // only MediaStore entries are finalized via IS_PENDING; SAF documents are not
            val mediaStore = KleePrefs.treeUri(this).isEmpty()
            return OutputSink(target.uri, null, out, mediaStore)
        }
        return OutputSink(null, target.file!!, FileOutputStream(target.file, append), false)
    }

    private fun freeBytes(): Long {
        return try {
            android.os.StatFs(Environment.getExternalStorageDirectory().path).availableBytes
        } catch (_: Exception) {
            -1L
        }
    }

    /**
     * Auto-extract a finished .zip into Download/KLEE/<stem>/... via MediaStore.
     * zip-slip guarded; capped at 5000 entries; Android 10+ only (silently skipped below).
     */
    private fun unzipIfNeeded(t: DownloadStore.Task) {
        if (!t.name.lowercase().endsWith(".zip")) return
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) return
        if (t.uri.isEmpty()) return
        try {
            val stem = safeName(t.name).substringBeforeLast('.', "zip").ifEmpty { "zip" }
            val baseRel = relativeDir(t) + "/" + stem
            val zin = contentResolver.openInputStream(Uri.parse(t.uri)) ?: return
            var count = 0
            java.util.zip.ZipInputStream(zin.buffered()).use { zis ->
                while (true) {
                    val e = zis.nextEntry ?: break
                    if (e.isDirectory) continue
                    val rel = e.name.replace('\\', '/').trimStart('/')
                    if (rel.isEmpty()) continue
                    val parts = rel.split('/')
                    if (parts.any { it == ".." || it == "." || it.isEmpty() }) continue
                    if (parts[0].contains(':')) continue
                    if (++count > 5000) break
                    val fname = parts.last()
                    val dirRel = if (parts.size > 1) baseRel + "/" + parts.dropLast(1).joinToString("/") else baseRel
                    val values = ContentValues().apply {
                        put(MediaStore.Downloads.DISPLAY_NAME, fname)
                        put(MediaStore.Downloads.MIME_TYPE, mimeOf(fname))
                        put(MediaStore.Downloads.RELATIVE_PATH, dirRel)
                        put(MediaStore.Downloads.IS_PENDING, 1)
                    }
                    val out = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: continue
                    try {
                        contentResolver.openOutputStream(out, "wt")?.use { os -> zis.copyTo(os, 64 * 1024) }
                        contentResolver.update(
                            out,
                            ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) },
                            null, null
                        )
                    } catch (_: Exception) {
                    }
                }
            }
        } catch (_: Exception) {
        }
    }
}
