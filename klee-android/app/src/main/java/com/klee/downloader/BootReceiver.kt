package com.klee.downloader

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.app.NotificationCompat
import java.io.File

/**
 * On boot: if the persisted queue still has unfinished tasks, post a tap-to-resume
 * notification. Tapping the notification opens the app, whose normal restore path
 * (DownloadStore.restore + pendingAutoResume) resumes them.
 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED) return
        try {
            val f = File(context.filesDir, "tasks.json")
            if (!f.exists()) return
            val txt = f.readText()
            val pending = txt.contains("\"status\":\"paused\"") ||
                txt.contains("\"status\":\"downloading\"") ||
                txt.contains("\"status\":\"queued\"") ||
                txt.contains("\"status\":\"signing\"")
            if (!pending) return
            val nm = context.getSystemService(NotificationManager::class.java)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                nm.createNotificationChannel(
                    NotificationChannel("klee_boot", "KLEE 任务提醒", NotificationManager.IMPORTANCE_DEFAULT)
                )
            }
            val i = Intent(context, MainActivity::class.java).apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                putExtra(MainActivity.EXTRA_TAB, "download")
            }
            val pi = PendingIntent.getActivity(
                context, 77, i,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            )
            val n = NotificationCompat.Builder(context, "klee_boot")
                .setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle("KLEE 有未完成的下载")
                .setContentText("点击打开，自动接着上次的任务继续")
                .setAutoCancel(true)
                .setContentIntent(pi)
                .build()
            nm.notify(4321, n)
        } catch (_: Exception) {
        }
    }
}
