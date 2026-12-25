package com.klee.downloader

import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Looper
import android.view.View
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.io.FileOutputStream

/** Renders each main tab to PNG (native graphics) for layout inspection. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [33], qualifiers = "w360dp-h780dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ShotTest {
    private val outDir = File("C:/Users/Administrator/WorkBuddy/2026-12-24-22-11-08/shots")

    private fun shot(a: MainActivity, tabId: Int, name: String) {
        a.findViewById<View>(tabId).performClick()
        shadowOf(Looper.getMainLooper()).idle()
        shadowOf(Looper.getMainLooper()).idleFor(java.time.Duration.ofMillis(400))
        val root = a.window.decorView
        root.measure(
            View.MeasureSpec.makeMeasureSpec(1080, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(2340, View.MeasureSpec.EXACTLY)
        )
        root.layout(0, 0, 1080, 2340)
        val bmp = Bitmap.createBitmap(1080, 2340, Bitmap.Config.ARGB_8888)
        root.draw(Canvas(bmp))
        outDir.mkdirs()
        FileOutputStream(File(outDir, name)).use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    @Test
    fun shootTabs() {
        KleePrefs.setTutorialShown(RuntimeEnvironment.getApplication(), true)
        KleePrefs.setAutoCheckUpdate(RuntimeEnvironment.getApplication(), false)
        val c = Robolectric.buildActivity(MainActivity::class.java).setup()
        val a = c.get()
        shot(a, R.id.tabParse, "tab_parse.png")
        shot(a, R.id.tabDownload, "tab_download.png")
        shot(a, R.id.tabHistory, "tab_history.png")
        shot(a, R.id.tabSettings, "tab_settings.png")
        println("shots saved: " + outDir.list()?.toList())
    }
}
