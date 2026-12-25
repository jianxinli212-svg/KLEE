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
