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
import org.robolectric.shadows.ShadowDialog
import java.io.File
import java.io.FileOutputStream

/** Renders the update AlertDialog over the app frame for visual review. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [33], qualifiers = "w360dp-h780dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class DialogShotTest {
    @Test
    fun shootUpdateDialog() {
        val app = RuntimeEnvironment.getApplication()
        KleePrefs.setTutorialShown(app, true)
        KleePrefs.setAutoCheckUpdate(app, false)
        val c = Robolectric.buildActivity(MainActivity::class.java).setup()
        val a = c.get()
        val m = MainActivity::class.java.getDeclaredMethod(
            "showUpdateDialog", String::class.java, String::class.java, String::class.java
        )
        m.isAccessible = true
        m.invoke(a, "2.8", "2.7", "https://example.com/KLEE-Android-v2.8.apk")
        shadowOf(Looper.getMainLooper()).idle()

        val dlg = ShadowDialog.getLatestDialog()
        println("dialog: " + dlg?.javaClass?.name)
        val root = dlg!!.window!!.decorView
        root.measure(
            View.MeasureSpec.makeMeasureSpec((1080 * 0.92).toInt(), View.MeasureSpec.AT_MOST),
            View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED)
        )
        root.layout(0, 0, root.measuredWidth, root.measuredHeight)
        println("dialog measured " + root.measuredWidth + "x" + root.measuredHeight)

        val full = a.window.decorView
        full.measure(
            View.MeasureSpec.makeMeasureSpec(1080, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(2340, View.MeasureSpec.EXACTLY)
        )
        full.layout(0, 0, 1080, 2340)

        val bmp = Bitmap.createBitmap(1080, 2340, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bmp)
        full.draw(canvas)
        canvas.drawColor(0x66000000)
        val left = (1080 - root.measuredWidth) / 2
        val top = 760
        canvas.save()
        canvas.translate(left.toFloat(), top.toFloat())
        root.draw(canvas)
        canvas.restore()

        val out = File("C:/Users/Administrator/WorkBuddy/2026-12-24-22-11-08/shots/android_update_popup.png")
        out.parentFile?.mkdirs()
        FileOutputStream(out).use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
        println("saved " + out)
    }
}
