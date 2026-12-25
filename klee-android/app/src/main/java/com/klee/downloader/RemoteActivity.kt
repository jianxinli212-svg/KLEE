package com.klee.downloader

import android.os.Bundle
import android.view.View
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/** 遥控电脑: pair with PC KLEE (6-digit code) and embed the phone-remote PWA in a WebView. */
class RemoteActivity : AppCompatActivity() {
    private lateinit var web: WebView
    private lateinit var setup: View
    private lateinit var edHost: EditText
    private lateinit var edCode: EditText
    private lateinit var tvMsg: TextView
    private lateinit var btnPair: View

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_remote)
        web = findViewById(R.id.webRemote)
        setup = findViewById(R.id.remoteSetup)
        edHost = findViewById(R.id.edRemoteHost)
        edCode = findViewById(R.id.edRemoteCode)
        tvMsg = findViewById(R.id.tvRemoteMsg)
        btnPair = findViewById(R.id.btnRemotePair)
        findViewById<View>(R.id.btnRemoteBack).setOnClickListener { finish() }
        findViewById<View>(R.id.btnRemoteRepair).setOnClickListener { showSetup() }
        btnPair.setOnClickListener { doPair() }
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.webViewClient = WebViewClient()
        val saved = KleePrefs.remoteUrl(this)
        if (saved.isNotEmpty()) loadRemote(saved) else showSetup()
    }

    private fun showSetup() {
        web.visibility = View.GONE
        web.loadUrl("about:blank")
        setup.visibility = View.VISIBLE
        tvMsg.text = ""
        KleePrefs.setRemoteUrl(this, "")
    }

    private fun loadRemote(url: String) {
        setup.visibility = View.GONE
        web.visibility = View.VISIBLE
        web.loadUrl(url)
    }

    private fun doPair() {
        val raw = edHost.text.toString().trim()
        val code = edCode.text.toString().replace(" ", "").trim().uppercase()
        if (raw.isEmpty()) {
            tvMsg.text = "先填电脑地址（电脑端 KLEE 设置页里有显示）"
            return
        }
        if (raw.startsWith("http://") || raw.startsWith("https://")) {
            KleePrefs.setRemoteUrl(this, raw)
            loadRemote(raw)
            return
        }
        if (code.length != 6) {
            tvMsg.text = "配对码是 6 位（电脑端设置页显示的 6 位字母数字）"
            return
        }
        var host = raw.removePrefix("http://").removePrefix("https://")
        host = host.substringBefore('/').substringBefore('?')
        if (!host.contains(':')) host += ":17891"
        tvMsg.text = "正在配对…"
        btnPair.isEnabled = false
        Thread {
            try {
                val u = URL("http://" + host + "/api/pair-code")
                val conn = (u.openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    connectTimeout = 5000
                    readTimeout = 8000
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json")
                }
                conn.outputStream.use { it.write(JSONObject().put("code", code).toString().toByteArray()) }
                val status = conn.responseCode
                val body = (if (status in 200..299) conn.inputStream else conn.errorStream)
                    ?.bufferedReader()?.use { it.readText() } ?: ""
                val j = try {
                    JSONObject(body)
                } catch (_: Exception) {
                    JSONObject()
                }
                runOnUiThread {
                    btnPair.isEnabled = true
                    if (status in 200..299 && j.optBoolean("ok")) {
                        val url = "http://" + host + "/?token=" + j.optString("token")
                        KleePrefs.setRemoteUrl(this, url)
                        tvMsg.text = ""
                        loadRemote(url)
                    } else {
                        tvMsg.text = when (status) {
                            401 -> "配对码不对或已过期，看电脑屏幕上的新码再试一次"
                            429 -> "错误次数太多，被临时锁定，稍等 1 分钟再试"
                            else -> "连接失败：" + j.optString("error").ifEmpty { "HTTP " + status }
                        }
                    }
                }
            } catch (_: Exception) {
                runOnUiThread {
                    btnPair.isEnabled = true
                    tvMsg.text = "连不上电脑：确认手机和电脑在同一 Wi-Fi、电脑端已开启「手机局域网控制」、地址端口（默认 17891）正确"
                }
            }
        }.start()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (web.visibility == View.VISIBLE && web.canGoBack()) {
            web.goBack()
        } else {
            super.onBackPressed()
        }
    }
}
