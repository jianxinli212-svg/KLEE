package com.klee.downloader

import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

/** Smoke: launch MainActivity on a Robolectric runtime to catch startup crashes. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [33])
class LaunchTest {
    @Test
    fun launchMainActivity() {
        KleePrefs.setTutorialShown(RuntimeEnvironment.getApplication(), true)
        KleePrefs.setAutoCheckUpdate(RuntimeEnvironment.getApplication(), false)
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        val activity = controller.get()
        println("MainActivity launched OK: " + activity.javaClass.name)
    }

    @Test
    fun launchRemoteActivity() {
        val controller = Robolectric.buildActivity(RemoteActivity::class.java).setup()
        println("RemoteActivity launched OK: " + controller.get().javaClass.name)
    }
}
