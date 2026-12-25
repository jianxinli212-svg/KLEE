package com.klee.downloader

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateTest {
    @Test fun verGtBasics() {
        assertTrue(verGt("2.5", "2.4"))
        assertTrue(verGt("2.10", "2.9"))
        assertTrue(verGt("2.5.1", "2.5"))
        assertFalse(verGt("2.5", "2.5"))
        assertFalse(verGt("2.4", "2.5"))
        assertFalse(verGt("2.0", "2.0.1"))
    }
}
