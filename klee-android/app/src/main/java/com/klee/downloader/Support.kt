package com.klee.downloader

import android.content.Context
import android.content.SharedPreferences

/** User preferences for mobile download behavior (SharedPreferences). */
object KleePrefs {
    private const val NAME = "klee_prefs"

    private fun p(ctx: Context): SharedPreferences =
        ctx.getSharedPreferences(NAME, Context.MODE_PRIVATE)

    /** Only download when connected via Wi-Fi. */
    fun wifiOnly(ctx: Context): Boolean = p(ctx).getBoolean("wifi_only", false)

    fun setWifiOnly(ctx: Context, v: Boolean) {
        p(ctx).edit().putBoolean("wifi_only", v).apply()
    }

    /** Global speed cap in KB/s; 0 = unlimited. */
    fun speedKbps(ctx: Context): Int = p(ctx).getInt("speed_kbps", 0)

    fun setSpeedKbps(ctx: Context, v: Int) {
        p(ctx).edit().putInt("speed_kbps", v).apply()
        SpeedLimiter.limitBps = v.toLong() * 1024L
    }

    /** Put finished files into type subfolders under Download/KLEE. */
    fun autoOrganize(ctx: Context): Boolean = p(ctx).getBoolean("auto_organize", false)

    fun setAutoOrganize(ctx: Context, v: Boolean) {
        p(ctx).edit().putBoolean("auto_organize", v).apply()
    }

    /** Extract finished .zip archives into a sibling folder (MediaStore dir only). */
    fun autoUnzip(ctx: Context): Boolean = p(ctx).getBoolean("auto_unzip", false)

    fun setAutoUnzip(ctx: Context, v: Boolean) {
        p(ctx).edit().putBoolean("auto_unzip", v).apply()
    }

    /** SAF tree uri chosen via ACTION_OPEN_DOCUMENT_TREE; empty = default Download/KLEE. */
    fun treeUri(ctx: Context): String = p(ctx).getString("tree_uri", "") ?: ""

    fun setTreeUri(ctx: Context, v: String) {
        p(ctx).edit().putString("tree_uri", v).apply()
    }

    fun treeLabel(ctx: Context): String = p(ctx).getString("tree_label", "") ?: ""

    fun setTreeLabel(ctx: Context, v: String) {
        p(ctx).edit().putString("tree_label", v).apply()
    }

    /** Subscriptions (share links watched for new files) as a JSON array string. */
    fun subsJson(ctx: Context): String = p(ctx).getString("subs_json", "[]") ?: "[]"

    fun setSubsJson(ctx: Context, v: String) {
        p(ctx).edit().putString("subs_json", v).apply()
    }

    fun lastSubScan(ctx: Context): Long = p(ctx).getLong("last_sub_scan", 0L)

    fun setLastSubScan(ctx: Context, v: Long) {
        p(ctx).edit().putLong("last_sub_scan", v).apply()
    }

    /** Paired PC remote url (http://ip:port/?token=...), empty = not paired. */
    fun remoteUrl(ctx: Context): String = p(ctx).getString("remote_url", "") ?: ""

    fun setRemoteUrl(ctx: Context, v: String) {
        p(ctx).edit().putString("remote_url", v).apply()
    }

    /** Check GitHub for a newer APK automatically on every app start. */
    fun autoCheckUpdate(ctx: Context): Boolean = p(ctx).getBoolean("auto_check_update", true)

    fun setAutoCheckUpdate(ctx: Context, v: Boolean) {
        p(ctx).edit().putBoolean("auto_check_update", v).apply()
    }

    /** Whether the first-launch tutorial has been shown once. */
    fun tutorialShown(ctx: Context): Boolean = p(ctx).getBoolean("tutorial_shown", false)

    fun setTutorialShown(ctx: Context, v: Boolean) {
        p(ctx).edit().putBoolean("tutorial_shown", v).apply()
    }

    /** Concurrent byte-range segments (connections) per big file: 4 / 8 / 16 / 32 / 64. */
    fun segCount(ctx: Context): Int = p(ctx).getInt("seg_count", 16).let { if (it < 2) 16 else it.coerceAtMost(64) }

    fun setSegCount(ctx: Context, v: Int) {
        p(ctx).edit().putInt("seg_count", v.coerceIn(2, 64)).apply()
    }
}

/** Live network transport state, refreshed by the service's network callback. */
object NetState {
    @Volatile
    var isWifi: Boolean = true

    @Volatile
    var isMobile: Boolean = false
}

/** Process-wide token-bucket throttle shared by all download readers. */
object SpeedLimiter {
    @Volatile
    var limitBps: Long = 0L

    private var tokens: Double = 0.0
    private var lastNs: Long = System.nanoTime()

    fun acquire(bytes: Int) {
        val limit = limitBps
        if (limit <= 0 || bytes <= 0) return
        var sleepMs = 0L
        synchronized(this) {
            val now = System.nanoTime()
            val dt = (now - lastNs) / 1_000_000_000.0
            lastNs = now
            tokens = minOf(limit.toDouble(), tokens + dt * limit)
            tokens -= bytes
            if (tokens < 0) {
                sleepMs = ((-tokens) / limit * 1000.0).toLong() + 1
                if (sleepMs > 500) sleepMs = 500
                tokens += sleepMs / 1000.0 * limit
            }
        }
        if (sleepMs > 0) {
            try {
                Thread.sleep(sleepMs)
            } catch (_: InterruptedException) {
            }
        }
    }
}

/** File-type bucket used by auto-organize. */
fun categoryOf(name: String): String {
    val ext = name.substringAfterLast('.', "").lowercase()
    return when (ext) {
        "mp4", "mkv", "avi", "mov", "rmvb", "rm", "ts", "webm", "flv", "wmv", "m4v", "mpg", "mpeg", "3gp" -> "视频"
        "mp3", "flac", "wav", "aac", "ogg", "m4a", "ape", "wma" -> "音乐"
        "jpg", "jpeg", "png", "gif", "webp", "bmp", "heic" -> "图片"
        "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "md", "epub", "mobi", "azw3" -> "文档"
        "zip", "rar", "7z", "tar", "gz", "bz2", "xz", "iso", "cab", "tgz", "zst" -> "压缩包"
        "apk", "xapk", "apks", "exe", "msi", "dmg" -> "安装包"
        else -> "其他"
    }
}

/** True when dotted version a is newer than b (e.g. "2.10" > "2.9"). */
fun verGt(a: String, b: String): Boolean {
    val pa = a.split('.').map { it.toIntOrNull() ?: 0 }
    val pb = b.split('.').map { it.toIntOrNull() ?: 0 }
    for (i in 0 until maxOf(pa.size, pb.size)) {
        val x = pa.getOrElse(i) { 0 }
        val y = pb.getOrElse(i) { 0 }
        if (x != y) return x > y
    }
    return false
}
