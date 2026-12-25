package com.klee.downloader

import okhttp3.OkHttpClient
import okhttp3.Request
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ProviderTest {

    @Test
    fun detectLinks() {
        val uc = LinkParser.detect("https://drive.uc.cn/s/de453fc843134")
        assertNotNull(uc)
        assertEquals(PAN_UC, uc!!.pan)
        assertEquals("de453fc843134", uc.pwdId)

        val q = LinkParser.detect("https://pan.quark.cn/s/abc123XYZ?pwd=xyzw")
        assertNotNull(q)
        assertEquals(PAN_QUARK, q!!.pan)
        assertEquals("abc123XYZ", q.pwdId)
        assertEquals("xyzw", q.passcode)

        val blob = "分享文件 链接：https://pan.quark.cn/s/qqq111 提取码：ab12"
        val q2 = LinkParser.detect(blob)
        assertNotNull(q2)
        assertEquals("ab12", q2!!.passcode)
    }

    @Test
    fun ucTokenTreeAndSignReal() {
        val link = LinkParser.detect("https://drive.uc.cn/s/de453fc843134")!!
        val session = PanApi.token(link)
        println("UC token ok: title=${session.title} stokenLen=${session.stoken.length}")
        assertTrue(session.stoken.isNotEmpty())

        val (tree, _) = PanApi.buildTree(session, maxDirs = 3, maxDepth = 2)
        val files = ArrayList<PanNode>()
        fun flat(ns: List<PanNode>) {
            for (n in ns) {
                if (n.dir) flat(n.children) else files.add(n)
            }
        }
        flat(tree)
        println("UC tree: top=${tree.size} files=${files.size}")
        assertTrue(files.isNotEmpty())

        val f = files.filter { it.size > 0 }.minByOrNull { it.size }!!
        println("pick: name=${f.name} size=${f.size} fidToken=${f.fidToken.take(10)}")
        val tok = if (f.fidToken.isNotEmpty()) f.fidToken else PanApi.findFidToken(session, f.pdirFid, f.fid)
        val url = PanApi.sign(session, f.copy(fidToken = tok))
        println("signed url head=${url.take(72)} len=${url.length}")
        assertTrue(url.startsWith("http"))

        val req = Request.Builder().url(url).apply {
            PanApi.downloadHeaders(session.pan).forEach { (k, v) -> header(k, v) }
        }.header("Range", "bytes=0-1023").build()
        OkHttpClient().newCall(req).execute().use { resp ->
            val bytes = resp.body?.bytes() ?: ByteArray(0)
            println("range probe: status=${resp.code} bytes=${bytes.size}")
            assertTrue(resp.code == 206 || resp.code == 200)
            assertTrue(bytes.isNotEmpty())
        }
    }
}
