package com.klee.downloader

import android.Manifest
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.app.DownloadManager
import android.content.ContentUris
import android.content.pm.PackageManager
import android.graphics.Color
import android.provider.DocumentsContract
import android.provider.MediaStore
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.text.Editable
import android.text.TextWatcher
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {

    companion object {
        const val EXTRA_TAB = "tab"
    }

    private lateinit var pageParse: View
    private lateinit var pageDownload: View
    private lateinit var pageHistory: View
    private lateinit var pageSettings: View
    private lateinit var tabParse: View
    private lateinit var tabDownload: View
    private lateinit var tabHistory: View
    private lateinit var tabSettings: View
    private lateinit var tabParseLabel: TextView
    private lateinit var tabDownloadLabel: TextView
    private lateinit var tabHistoryLabel: TextView
    private lateinit var tabSettingsLabel: TextView

    private lateinit var etLink: EditText
    private lateinit var btnParse: TextView
    private lateinit var btnDownload: TextView
    private lateinit var btnPaste: TextView
    private lateinit var tvStatus: TextView
    private lateinit var parseGuide: View
    private lateinit var parseTools: View
    private lateinit var etSearch: EditText
    private lateinit var chipAll: TextView
    private lateinit var chipVideo: TextView
    private lateinit var chipArchive: TextView
    private lateinit var chipApk: TextView
    private lateinit var chipLarge: TextView
    private lateinit var btnUp: TextView
    private lateinit var tvCrumb: TextView
    private lateinit var btnSelectAll: TextView
    private lateinit var btnClearSel: TextView
    private lateinit var rvFiles: RecyclerView

    private lateinit var btnPauseAll: TextView
    private lateinit var btnResumeAll: TextView
    private lateinit var rvTasks: RecyclerView
    private lateinit var tvDlEmpty: TextView
    private lateinit var swWifi: android.widget.Switch
    private lateinit var swOrg: android.widget.Switch
    private lateinit var swUnzip: android.widget.Switch
    private lateinit var tvSetSpeed: TextView
    private lateinit var tvSetSeg: TextView
    private lateinit var tvSetDir: TextView
    private lateinit var tvSetSubs: TextView
    private lateinit var tvSetRemote: TextView
    private lateinit var btnCheckUpdate: TextView
    private lateinit var tvDlSpeed: TextView
    private lateinit var tvDlSub: TextView
    private lateinit var tvDlConn: TextView
    private lateinit var tvSpeedHint: TextView
    private lateinit var pbTotal: ProgressBar
    private var scanning = false
    private var syncingSettings = false
    private val seenDone = HashSet<String>()
    private var seenDoneInit = false

    private lateinit var btnCopyDir: TextView
    private lateinit var rvHistory: RecyclerView
    private lateinit var tvHistEmpty: TextView
    private lateinit var btnClearHist: TextView

    private var session: PanSession? = null
    private var tree: List<PanNode> = emptyList()
    private var curNodes: List<PanNode> = emptyList()
    private val pathStack = ArrayList<Pair<String, List<PanNode>>>()
    private var filterKind = "all"
    private var searchQ = ""
    private val selected = LinkedHashMap<String, PanNode>()
    private var currentTab = 0

    private val io = Executors.newSingleThreadExecutor()
    private val ui = Handler(Looper.getMainLooper())
    private val parseSeq = java.util.concurrent.atomic.AtomicInteger(0)
    private var parsing = false

    private val dirPicker = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) {
            try {
                contentResolver.takePersistableUriPermission(
                    uri,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                )
            } catch (_: Exception) {
            }
            KleePrefs.setTreeUri(this, uri.toString())
            KleePrefs.setTreeLabel(this, dirLabel(uri))
            syncSettingsUi()
            toast("保存目录已设为：" + KleePrefs.treeLabel(this) + "（新任务生效）")
        }
    }

    private val fileAdapter = FileAdapter()
    private val taskAdapter = TaskAdapter()
    private val historyAdapter = HistoryAdapter()

    private val videoRe = Regex("\\.(mp4|mkv|avi|mov|rmvb|rm|ts|webm|flv|wmv|m4v|mpg|mpeg|3gp)$", RegexOption.IGNORE_CASE)
    private val archiveRe = Regex("\\.(zip|rar|7z|tar|gz|bz2|xz|iso|cab|tgz|zst)$", RegexOption.IGNORE_CASE)
    private val apkRe = Regex("\\.(apk|xapk|apks)$", RegexOption.IGNORE_CASE)

    private val ticker = object : Runnable {
        override fun run() {
            checkNewlyDone()
            if (currentTab == 1) refreshTasks()
            ui.postDelayed(this, 500)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        bindViews()
        DownloadStore.restore(this)
        setupParsePage()
        setupDownloadPage()
        setupHistoryPage()
        setupSettingsPage()
        setupTabs()
        askPermissions()
        handleTabIntent(intent)
        handleShareIntent(intent)
        switchTab(if (currentTab == 1) 1 else 0)
        if (DownloadStore.pendingAutoResume) {
            DownloadStore.pendingAutoResume = false
            ui.postDelayed({
                sendService(DownloadService.ACTION_RESUME_ALL)
                refreshTasks()
                toast("已自动恢复上次未完成的下载")
            }, 350)
        }
        val subsAuto = Subs.load(this)
        if (subsAuto.isNotEmpty() &&
            System.currentTimeMillis() - KleePrefs.lastSubScan(this) > 6 * 3600 * 1000L
        ) {
            ui.postDelayed({ scanSubs(subsAuto, null, true) }, 1800)
        }
        if (!KleePrefs.tutorialShown(this)) {
            KleePrefs.setTutorialShown(this, true)
            ui.postDelayed({ showTutorial(0) }, 450)
        } else if (KleePrefs.autoCheckUpdate(this)) {
            // startup self-check: prompt only when a newer version exists
            ui.postDelayed({ checkUpdate(true) }, 900)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleTabIntent(intent)
        handleShareIntent(intent)
    }

    private fun bindViews() {
        pageParse = findViewById(R.id.pageParse)
        pageDownload = findViewById(R.id.pageDownload)
        pageHistory = findViewById(R.id.pageHistory)
        tabParse = findViewById(R.id.tabParse)
        tabDownload = findViewById(R.id.tabDownload)
        tabHistory = findViewById(R.id.tabHistory)
        tabParseLabel = findViewById(R.id.tabParseLabel)
        tabDownloadLabel = findViewById(R.id.tabDownloadLabel)
        tabHistoryLabel = findViewById(R.id.tabHistoryLabel)

        etLink = findViewById(R.id.etLink)
        btnParse = findViewById(R.id.btnParse)
        btnDownload = findViewById(R.id.btnDownload)
        btnPaste = findViewById(R.id.btnPaste)
        tvStatus = findViewById(R.id.tvStatus)
        parseGuide = findViewById(R.id.parseGuide)
        parseTools = findViewById(R.id.parseTools)
        etSearch = findViewById(R.id.etSearch)
        chipAll = findViewById(R.id.chipAll)
        chipVideo = findViewById(R.id.chipVideo)
        chipArchive = findViewById(R.id.chipArchive)
        chipApk = findViewById(R.id.chipApk)
        chipLarge = findViewById(R.id.chipLarge)
        btnUp = findViewById(R.id.btnUp)
        tvCrumb = findViewById(R.id.tvCrumb)
        btnSelectAll = findViewById(R.id.btnSelectAll)
        btnClearSel = findViewById(R.id.btnClearSel)
        rvFiles = findViewById(R.id.rvFiles)

        btnPauseAll = findViewById(R.id.btnPauseAll)
        btnResumeAll = findViewById(R.id.btnResumeAll)
        rvTasks = findViewById(R.id.rvTasks)
        tvDlEmpty = findViewById(R.id.tvDlEmpty)
        tvDlSpeed = findViewById(R.id.tvDlSpeed)
        tvDlSub = findViewById(R.id.tvDlSub)
        tvDlConn = findViewById(R.id.tvDlConn)
        tvSpeedHint = findViewById(R.id.tvSpeedHint)
        pbTotal = findViewById(R.id.pbTotal)

        btnCopyDir = findViewById(R.id.btnCopyDir)
        rvHistory = findViewById(R.id.rvHistory)
        tvHistEmpty = findViewById(R.id.tvHistEmpty)
        btnClearHist = findViewById(R.id.btnClearHist)
        pageSettings = findViewById(R.id.pageSettings)
        tabSettings = findViewById(R.id.tabSettings)
        tabSettingsLabel = findViewById(R.id.tabSettingsLabel)
        swWifi = findViewById(R.id.swWifi)
        swOrg = findViewById(R.id.swOrg)
        swUnzip = findViewById(R.id.swUnzip)
        tvSetSpeed = findViewById(R.id.tvSetSpeed)
        tvSetSeg = findViewById(R.id.tvSetSeg)
        tvSetDir = findViewById(R.id.tvSetDir)
        tvSetSubs = findViewById(R.id.tvSetSubs)
        tvSetRemote = findViewById(R.id.tvSetRemote)
        btnCheckUpdate = findViewById(R.id.btnCheckUpdate)
    }

    private fun setupParsePage() {
        rvFiles.layoutManager = LinearLayoutManager(this)
        rvFiles.adapter = fileAdapter

        btnParse.setOnClickListener { if (parsing) cancelParse() else doParse() }
        btnDownload.setOnClickListener { startDownload() }
        btnPaste.setOnClickListener {
            val txt = try {
                val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                cm.primaryClip?.getItemAt(0)?.coerceToText(this)?.toString()?.trim() ?: ""
            } catch (_: Exception) {
                ""
            }
            if (txt.isEmpty()) {
                toast("剪贴板是空的")
            } else {
                etLink.setText(txt)
                etLink.setSelection(etLink.text.length)
                if (LinkParser.detect(txt) != null) doParse() else toast("已粘贴到输入框")
            }
        }
        etLink.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == android.view.inputmethod.EditorInfo.IME_ACTION_GO) {
                doParse()
                true
            } else false
        }
        etSearch.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                searchQ = s?.toString()?.trim()?.lowercase() ?: ""
                renderList()
            }
        })
        chipAll.setOnClickListener { setFilter("all") }
        chipVideo.setOnClickListener { setFilter("video") }
        chipArchive.setOnClickListener { setFilter("archive") }
        chipApk.setOnClickListener { setFilter("apk") }
        chipLarge.setOnClickListener { setFilter("large") }
        btnUp.setOnClickListener { goUp() }
        btnSelectAll.setOnClickListener { selectAllVisible() }
        btnClearSel.setOnClickListener {
            selected.clear()
            updateDownloadButton()
            fileAdapter.notifyDataSetChanged()
        }
    }

    private fun setupDownloadPage() {
        rvTasks.layoutManager = LinearLayoutManager(this)
        rvTasks.adapter = taskAdapter
        rvTasks.itemAnimator = null
        btnPauseAll.setOnClickListener { sendService(DownloadService.ACTION_PAUSE_ALL); toast("已暂停全部") }
        btnResumeAll.setOnClickListener { sendService(DownloadService.ACTION_RESUME_ALL); toast("已继续全部") }
        tvSpeedHint.setOnClickListener { switchTab(3) }
    }

    private fun setupSettingsPage() {
        swWifi.setOnCheckedChangeListener { _, checked ->
            if (syncingSettings) return@setOnCheckedChangeListener
            KleePrefs.setWifiOnly(this, checked)
            if (!checked) sendService(DownloadService.ACTION_RESUME_ALL)
        }
        swOrg.setOnCheckedChangeListener { _, checked ->
            if (syncingSettings) return@setOnCheckedChangeListener
            KleePrefs.setAutoOrganize(this, checked)
        }
        swUnzip.setOnCheckedChangeListener { _, checked ->
            if (syncingSettings) return@setOnCheckedChangeListener
            KleePrefs.setAutoUnzip(this, checked)
        }
        findViewById<View>(R.id.rowSpeed).setOnClickListener {
            val labels = arrayOf("不限", "512 KB/s", "1 MB/s", "2 MB/s", "5 MB/s", "10 MB/s", "20 MB/s")
            val opts = intArrayOf(0, 512, 1024, 2048, 5120, 10240, 20480)
            val cur = opts.indexOf(KleePrefs.speedKbps(this)).let { if (it < 0) 0 else it }
            AlertDialog.Builder(this).setTitle("下载限速")
                .setSingleChoiceItems(labels, cur) { d, which ->
                    KleePrefs.setSpeedKbps(this, opts[which])
                    syncSettingsUi()
                    d.dismiss()
                }.show()
        }
        findViewById<View>(R.id.rowSeg).setOnClickListener {
            val labels = arrayOf("4 线程", "8 线程", "16 线程（推荐）", "32 线程", "64 线程")
            val opts = intArrayOf(4, 8, 16, 32, 64)
            val cur = opts.indexOf(KleePrefs.segCount(this)).let { if (it < 0) 2 else it }
            AlertDialog.Builder(this).setTitle("大文件并发分片（≥8MB 生效）")
                .setSingleChoiceItems(labels, cur) { d, which ->
                    KleePrefs.setSegCount(this, opts[which])
                    syncSettingsUi()
                    d.dismiss()
                }.show()
        }
        findViewById<View>(R.id.rowDir).setOnClickListener {
            val opts = arrayOf("选择自定义文件夹…", "恢复默认目录（Download/KLEE）")
            AlertDialog.Builder(this).setTitle("保存目录").setItems(opts) { _, w ->
                if (w == 0) {
                    try {
                        dirPicker.launch(null)
                    } catch (_: Exception) {
                        toast("系统文件选择器不可用")
                    }
                } else {
                    KleePrefs.setTreeUri(this, "")
                    KleePrefs.setTreeLabel(this, "")
                    syncSettingsUi()
                    toast("已恢复默认保存目录 Download/KLEE")
                }
            }.show()
        }
        findViewById<View>(R.id.rowSubs).setOnClickListener { openSubsDialog() }
        findViewById<View>(R.id.rowOpenDir).setOnClickListener { openFolder("Download/KLEE") }
        findViewById<View>(R.id.rowClearDone).setOnClickListener {
            sendService(DownloadService.ACTION_CLEAR_DONE)
            ui.postDelayed({ refreshTasks() }, 200)
            toast("已清除已完成任务")
        }
        findViewById<View>(R.id.rowClearHist).setOnClickListener {
            HistoryStore.clear(this)
            loadHistory()
            toast("已清空下载记录（文件仍在手机里）")
        }
        findViewById<View>(R.id.rowRemote).setOnClickListener {
            startActivity(Intent(this, RemoteActivity::class.java))
        }
        findViewById<View>(R.id.rowTutorial).setOnClickListener { showTutorial(0) }
        btnCheckUpdate.setOnClickListener { checkUpdate() }
        findViewById<View>(R.id.rowCleanOrphans).setOnClickListener { cleanupOrphanPartials() }
    }

    /** Check GitHub Releases for a newer Android APK and install it via DownloadManager.
     *  auto=true: silent when up-to-date / unreachable; only a newer version pops a dialog. */
    private fun checkUpdate(auto: Boolean = false) {
        if (!auto) {
            btnCheckUpdate.text = "正在检查更新…"
            btnCheckUpdate.isEnabled = false
        }
        io.execute {
            try {
                val conn = (URL("https://api.github.com/repos/jianxinli212-svg/KLEE/releases/latest")
                    .openConnection() as HttpURLConnection).apply {
                    connectTimeout = 8000
                    readTimeout = 10000
                    setRequestProperty("User-Agent", "KLEE-Android")
                    setRequestProperty("Accept", "application/vnd.github+json")
                }
                val body = conn.inputStream.bufferedReader().use { it.readText() }
                val j = JSONObject(body)
                val assets = j.optJSONArray("assets") ?: JSONArray()
                var apkUrl = ""
                var apkVer = ""
                for (i in 0 until assets.length()) {
                    val a = assets.optJSONObject(i) ?: continue
                    val n = a.optString("name")
                    if (n.startsWith("KLEE-Android-") && n.endsWith(".apk")) {
                        apkUrl = a.optString("browser_download_url")
                        apkVer = Regex("v([0-9]+(?:\\.[0-9]+)*)").find(n)?.groupValues?.get(1) ?: ""
                        break
                    }
                }
                val cur = try {
                    packageManager.getPackageInfo(packageName, 0).versionName ?: ""
                } catch (_: Exception) {
                    ""
                }
                ui.post {
                    if (!auto) {
                        btnCheckUpdate.text = "检查更新"
                        btnCheckUpdate.isEnabled = true
                    }
                    if (apkUrl.isEmpty() || apkVer.isEmpty()) {
                        if (!auto) toast("没找到可用的更新包")
                        return@post
                    }
                    if (verGt(apkVer, cur)) {
                        showUpdateDialog(apkVer, cur, apkUrl)
                    } else if (!auto) {
                        toast("已是最新版本（v$cur）")
                    }
                }
            } catch (_: Exception) {
                ui.post {
                    if (!auto) {
                        btnCheckUpdate.text = "检查更新"
                        btnCheckUpdate.isEnabled = true
                        toast("检查更新失败：网络不可用或 GitHub 暂不可达")
                    }
                }
            }
        }
    }

    private fun showUpdateDialog(apkVer: String, cur: String, apkUrl: String) {
        try {
            AlertDialog.Builder(this)
                .setTitle("发现新版本 v$apkVer（当前 v$cur）")
                .setMessage("将下载 KLEE-Android-v$apkVer.apk 到「下载」文件夹，完成后点通知安装（首次需允许「安装未知应用」）。")
                .setPositiveButton("下载并安装") { _, _ -> downloadApk(apkUrl, apkVer) }
                .setNegativeButton("稍后再说", null)
                .show()
        } catch (_: Exception) {
        }
    }

    private fun downloadApk(url: String, ver: String) {
        try {
            val dm = getSystemService(DownloadManager::class.java)
            val req = DownloadManager.Request(Uri.parse(url))
                .setTitle("KLEE v$ver 更新包")
                .setDescription("下载完成后点通知安装")
                .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, "KLEE-Android-v$ver.apk")
                .setMimeType("application/vnd.android.package-archive")
            dm.enqueue(req)
            toast("已开始下载 KLEE-Android-v$ver.apk，完成后在通知栏点击安装")
        } catch (_: Exception) {
            toast("下载失败，请手动到 GitHub 下载")
        }
    }

    /** 5-step first-run tutorial, also reachable from Settings. */
    private fun showTutorial(step: Int) {
        val pages = arrayOf(
            Pair("① 解析分享", "复制夸克 / UC 分享链接（带提取码也行），粘贴到输入框，点「解析」。\n解析出文件树后可以搜索、按类型筛选、进文件夹。"),
            Pair("② 选择文件", "勾选要下载的文件（支持跨文件夹勾选），点「开始下载」。\n大文件自动多线程分段并发（默认 16 线程，可在「设置 → 并发分片」调到 64）。"),
            Pair("③ 看进度", "「下载」页顶部大号数字是实时总速度，右上角「⚡ N 线程」是并发数。\n每个任务可单独暂停 / 继续 / 取消，断网或退出后再继续会断点续传。"),
            Pair("④ 下载完成", "完成后会自动跳到「已下载」页（带保存路径）；\n任务卡和「已下载」页都能「打开文件」「打开目录」，通知栏也会提醒并可一键打开文件。"),
            Pair("⑤ 更多设置", "「设置」页：仅 Wi-Fi 下载 / 限速 / 并发分片 / 自动归类 / 自动解压 / 保存目录 / 订阅追更。\n「遥控电脑」可连同一 Wi-Fi 下的电脑 KLEE，用手机遥控电脑下载。")
        )
        if (step >= pages.size) return
        val (title, body) = pages[step]
        val b = AlertDialog.Builder(this)
            .setTitle("新手教程  " + (step + 1) + "/" + pages.size + " · " + title)
            .setMessage(body)
            .setCancelable(false)
        if (step == pages.size - 1) {
            b.setPositiveButton("开始使用") { _, _ -> }
        } else {
            b.setPositiveButton("下一步") { _, _ -> showTutorial(step + 1) }
            b.setNegativeButton("跳过") { _, _ -> }
        }
        b.show()
    }

    /** Refresh the settings page controls from prefs. */
    private fun syncSettingsUi() {
        syncingSettings = true
        swWifi.isChecked = KleePrefs.wifiOnly(this)
        swOrg.isChecked = KleePrefs.autoOrganize(this)
        swUnzip.isChecked = KleePrefs.autoUnzip(this)
        val kb = KleePrefs.speedKbps(this)
        tvSetSpeed.text = when {
            kb <= 0 -> "不限"
            kb >= 1024 -> "${kb / 1024} MB/s"
            else -> "$kb KB/s"
        }
        tvSetSeg.text = KleePrefs.segCount(this).toString() + " 线程"
        val tree = KleePrefs.treeUri(this)
        tvSetDir.text = if (tree.isEmpty()) "Download/KLEE" else KleePrefs.treeLabel(this).ifEmpty { "自定义" }
        val subN = Subs.load(this).size
        tvSetSubs.text = if (subN > 0) "$subN 个订阅" else "未订阅"
        tvSetRemote.text = if (KleePrefs.remoteUrl(this).isEmpty()) "未配对" else "已配对"
        syncingSettings = false
    }

    /** Toast + jump to the "已下载" page whenever a task newly reaches done. */
    private fun checkNewlyDone() {
        val snap = DownloadStore.snapshot()
        if (!seenDoneInit) {
            seenDoneInit = true
            for (t in snap) if (t.status == "done") seenDone.add(t.id)
            return
        }
        var jumped = false
        for (t in snap) {
            if (t.status == "done" && seenDone.add(t.id)) {
                loadHistory()
                if (!jumped && currentTab == 1) {
                    switchTab(2)
                    jumped = true
                }
            }
        }
    }

    /** Open the folder containing a saved file (system file manager, or Downloads app fallback). */
    private fun openFolder(savedPath: String) {
        try {
            val tree = KleePrefs.treeUri(this)
            val uri: Uri = if (savedPath.startsWith("Download/") && savedPath.contains('/')) {
                val dir = savedPath.substringBeforeLast('/').ifEmpty { "Download/KLEE" }
                DocumentsContract.buildDocumentUri("com.android.externalstorage.documents", "primary:" + dir)
            } else if (tree.isNotEmpty()) {
                val t = Uri.parse(tree)
                DocumentsContract.buildDocumentUriUsingTree(t, DocumentsContract.getTreeDocumentId(t))
            } else {
                DocumentsContract.buildDocumentUri("com.android.externalstorage.documents", "primary:Download/KLEE")
            }
            startActivity(Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(uri, DocumentsContract.Document.MIME_TYPE_DIR)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
            })
        } catch (_: Exception) {
            try {
                startActivity(Intent(android.app.DownloadManager.ACTION_VIEW_DOWNLOADS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            } catch (_: Exception) {
                toast("没有可用的文件管理器")
            }
        }
    }

    private fun dirLabel(uri: Uri): String {
        return try {
            val id = DocumentsContract.getTreeDocumentId(uri)
            val seg = id.substringAfter(':', id).trim('/')
            seg.substringAfterLast('/').ifEmpty { seg.ifEmpty { "自定义目录" } }
        } catch (_: Exception) {
            "自定义目录"
        }
    }

    // ---- subscriptions: watch share links for newly added files

    private fun openSubsDialog() {
        val subs = Subs.load(this)
        if (subs.isEmpty()) {
            AlertDialog.Builder(this)
                .setTitle("订阅追更")
                .setMessage("先在输入框粘贴一条夸克 / UC 分享链接，再点「订阅当前链接」。\n\n订阅后每次打开 App（超过 6 小时）或手动扫描时，会检查分享里是否有新文件，发现新文件自动加入下载；已见过的文件不会重复下载。")
                .setPositiveButton("订阅当前链接") { _, _ -> addSubFromInput() }
                .setNegativeButton("取消", null)
                .show()
            return
        }
        val items = ArrayList<String>()
        for (s in subs) items.add("📌 " + s.url.replace("\n", " ").take(46))
        items.add("＋ 订阅当前输入框里的链接")
        items.add("🔄 立即扫描全部（" + subs.size + " 个）")
        AlertDialog.Builder(this)
            .setTitle("订阅追更")
            .setItems(items.toTypedArray()) { _, which ->
                when {
                    which < subs.size -> {
                        val sub = subs[which]
                        AlertDialog.Builder(this)
                            .setTitle(sub.url.replace("\n", " ").take(60))
                            .setItems(arrayOf("立即扫描这个订阅", "删除这个订阅")) { _, w ->
                                if (w == 0) scanSubs(subs, sub) else {
                                    subs.removeAt(which)
                                    Subs.save(this, subs)
                                    syncSettingsUi()
                                    toast("已删除订阅")
                                }
                            }.show()
                    }
                    which == subs.size -> addSubFromInput()
                    else -> scanSubs(subs)
                }
            }
            .show()
    }

    private fun addSubFromInput() {
        val text = etLink.text.toString().trim()
        val link = LinkParser.detect(text)
        if (link == null) {
            toast("先在输入框粘贴一条夸克 / UC 分享链接")
            return
        }
        val subs = Subs.load(this)
        if (subs.any { it.pwdId == link.pwdId && it.pan == link.pan }) {
            toast("这个分享已经订阅过了")
            return
        }
        val sub = Sub(text, link.pan, link.pwdId, link.passcode, HashSet())
        subs.add(sub)
        Subs.save(this, subs)
        syncSettingsUi()
        io.execute {
            try {
                val r = Subs.scan(sub)   // baseline: mark current files as seen, no download
                Subs.save(this, subs)
                ui.post {
                    syncSettingsUi()
                    toast("已订阅（当前 " + r.total + " 个文件记为已见），之后新增会自动加入下载")
                }
            } catch (e: Exception) {
                ui.post { toast("订阅已保存；首次扫描失败：" + (e.message ?: "")) }
            }
        }
    }

    private fun scanSubs(all: MutableList<Sub>, only: Sub? = null, silent: Boolean = false) {
        if (scanning) {
            if (!silent) toast("正在扫描中…")
            return
        }
        val todo = if (only != null) listOf(only) else all
        if (todo.isEmpty()) return
        scanning = true
        if (!silent) toast("正在扫描订阅…")
        io.execute {
            var added = 0
            var err = ""
            try {
                for (sub in todo) {
                    val r = Subs.scan(sub)
                    if (r.fresh.isNotEmpty()) {
                        val arr = JSONArray()
                        for (n in r.fresh) {
                            arr.put(JSONObject().apply {
                                put("fid", n.fid)
                                put("fid_token", n.fidToken)
                                put("pdir_fid", n.pdirFid)
                                put("name", n.name)
                                put("relpath", n.relpath)
                                put("size", n.size)
                            })
                        }
                        val i = Intent(this, DownloadService::class.java).apply {
                            action = DownloadService.ACTION_START
                            putExtra(DownloadService.EXTRA_FILES, arr.toString())
                            putExtra(DownloadService.EXTRA_PAN, r.session.pan)
                            putExtra(DownloadService.EXTRA_PWD_ID, r.session.pwdId)
                            putExtra(DownloadService.EXTRA_PASSCODE, r.session.passcode)
                            putExtra(DownloadService.EXTRA_STOKEN, r.session.stoken)
                        }
                        if (Build.VERSION.SDK_INT >= 26) startForegroundService(i) else startService(i)
                        added += r.fresh.size
                    }
                }
            } catch (e: Exception) {
                err = e.message ?: e.javaClass.simpleName
            }
            Subs.save(this, all)
            KleePrefs.setLastSubScan(this, System.currentTimeMillis())
            scanning = false
            ui.post {
                syncSettingsUi()
                if (added > 0) {
                    toast("订阅发现 " + added + " 个新文件，已加入下载")
                    switchTab(1)
                } else if (err.isNotEmpty()) {
                    toast("扫描失败：" + err)
                } else if (!silent) {
                    toast("扫描完成，没有新文件")
                }
            }
        }
    }

    private fun isOnMobileOnly(): Boolean {
        return try {
            val cm = getSystemService(ConnectivityManager::class.java)
            val caps = cm.getNetworkCapabilities(cm.activeNetwork)
            caps?.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) == true &&
                caps?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) != true
        } catch (_: Exception) {
            false
        }
    }

    private fun setupHistoryPage() {
        rvHistory.layoutManager = LinearLayoutManager(this)
        rvHistory.adapter = historyAdapter
        btnCopyDir.setOnClickListener { openFolder("Download/KLEE") }
        btnClearHist.setOnClickListener {
            HistoryStore.clear(this)
            loadHistory()
            toast("已清空下载记录（文件仍在 Download/KLEE）")
        }
    }

    private fun setupTabs() {
        tabParse.setOnClickListener { switchTab(0) }
        tabDownload.setOnClickListener { switchTab(1) }
        tabHistory.setOnClickListener { switchTab(2) }
        tabSettings.setOnClickListener { switchTab(3) }
    }

    private fun switchTab(index: Int) {
        val changed = currentTab != index
        currentTab = index
        pageParse.visibility = if (index == 0) View.VISIBLE else View.GONE
        pageDownload.visibility = if (index == 1) View.VISIBLE else View.GONE
        pageHistory.visibility = if (index == 2) View.VISIBLE else View.GONE
        pageSettings.visibility = if (index == 3) View.VISIBLE else View.GONE
        val primary = ContextCompat.getColor(this, R.color.klee_primary)
        val muted = ContextCompat.getColor(this, R.color.klee_text3)
        tabParseLabel.setTextColor(if (index == 0) primary else muted)
        tabDownloadLabel.setTextColor(if (index == 1) primary else muted)
        tabHistoryLabel.setTextColor(if (index == 2) primary else muted)
        tabSettingsLabel.setTextColor(if (index == 3) primary else muted)
        if (index == 1) refreshTasks()
        if (index == 2) loadHistory()
        if (index == 3) syncSettingsUi()
        if (changed) {
            val target = when (index) {
                0 -> pageParse
                1 -> pageDownload
                2 -> pageHistory
                else -> pageSettings
            }
            // subtle slide + fade on tab switch (starts at non-zero alpha so any
            // test/render environment that skips animators still shows the page)
            target.animate().cancel()
            target.alpha = 0.35f
            target.translationY = 14f * resources.displayMetrics.density
            target.animate().alpha(1f).translationY(0f)
                .setDuration(170)
                .setInterpolator(android.view.animation.DecelerateInterpolator())
                .start()
        }
    }

    private fun askPermissions() {
        val need = ArrayList<String>()
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) need.add(Manifest.permission.POST_NOTIFICATIONS)
        if (Build.VERSION.SDK_INT <= 28 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED
        ) need.add(Manifest.permission.WRITE_EXTERNAL_STORAGE)
        if (need.isNotEmpty()) ActivityCompat.requestPermissions(this, need.toTypedArray(), 7)
    }

    override fun onResume() {
        super.onResume()
        ui.post(ticker)
    }

    override fun onPause() {
        super.onPause()
        ui.removeCallbacks(ticker)
    }

    private fun handleTabIntent(intent: Intent?) {
        when (intent?.getStringExtra(EXTRA_TAB)) {
            "download" -> currentTab = 1
            "history" -> currentTab = 2
            "settings" -> currentTab = 3
        }
    }

    private fun handleShareIntent(intent: Intent?) {
        if (intent?.action == Intent.ACTION_SEND && intent.type == "text/plain") {
            val txt = intent.getStringExtra(Intent.EXTRA_TEXT) ?: ""
            if (txt.isNotBlank()) {
                switchTab(0)
                etLink.setText(txt)
                doParse()
            }
        }
    }

    private fun toast(s: String) = Toast.makeText(this, s, Toast.LENGTH_SHORT).show()

    private fun copyText(s: String) {
        val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        cm.setPrimaryClip(ClipData.newPlainText("KLEE", s))
        toast("已复制：$s")
    }

    private fun flattenAll(nodes: List<PanNode>, out: MutableList<PanNode> = ArrayList()): MutableList<PanNode> {
        for (n in nodes) {
            if (n.dir) flattenAll(n.children, out) else out.add(n)
        }
        return out
    }

    private fun sumSize(nodes: List<PanNode>): Long {
        var s = 0L
        for (n in nodes) s += if (n.dir) sumSize(n.children) else n.size
        return s
    }

    private fun matchFilter(n: PanNode): Boolean {
        if (n.dir) return false
        when (filterKind) {
            "video" -> if (!videoRe.containsMatchIn(n.name)) return false
            "archive" -> if (!archiveRe.containsMatchIn(n.name)) return false
            "apk" -> if (!apkRe.containsMatchIn(n.name)) return false
            "large" -> if (n.size < 100L * 1024 * 1024) return false
        }
        if (searchQ.isNotEmpty() && !n.name.lowercase().contains(searchQ)) return false
        return true
    }

    private fun setFilter(kind: String) {
        filterKind = kind
        val pairs = listOf(
            chipAll to "all", chipVideo to "video", chipArchive to "archive",
            chipApk to "apk", chipLarge to "large"
        )
        for ((v, k) in pairs) {
            val on = k == kind
            v.setBackgroundResource(if (on) R.drawable.bg_chip_on else R.drawable.bg_chip_off)
            v.setTextColor(if (on) Color.WHITE else ContextCompat.getColor(this, R.color.klee_text2))
        }
        renderList()
    }

    private fun setChipsOnly(kind: String) {
        filterKind = kind
        val pairs = listOf(
            chipAll to "all", chipVideo to "video", chipArchive to "archive",
            chipApk to "apk", chipLarge to "large"
        )
        for ((v, k) in pairs) {
            val on = k == kind
            v.setBackgroundResource(if (on) R.drawable.bg_chip_on else R.drawable.bg_chip_off)
            v.setTextColor(if (on) Color.WHITE else ContextCompat.getColor(this, R.color.klee_text2))
        }
    }

    private fun renderList() {
        val flatMode = searchQ.isNotEmpty() || filterKind != "all"
        val items: List<PanNode>
        if (flatMode) {
            items = flattenAll(tree).filter { matchFilter(it) }
            tvCrumb.text = "跨目录匹配 · ${items.size} 个文件"
            btnUp.visibility = View.VISIBLE
            btnUp.text = "退出筛选"
        } else {
            items = curNodes
            tvCrumb.text = if (pathStack.isEmpty()) {
                session?.title?.ifEmpty { "根目录" } ?: "根目录"
            } else {
                pathStack.joinToString(" / ") { it.first }
            }
            btnUp.visibility = if (pathStack.isEmpty()) View.GONE else View.VISIBLE
            btnUp.text = "返回上级"
        }
        fileAdapter.setItems(items)
        updateDownloadButton()
    }

    private fun goUp() {
        if (searchQ.isNotEmpty() || filterKind != "all") {
            searchQ = ""
            etSearch.setText("")
            setFilter("all")
            return
        }
        if (pathStack.isNotEmpty()) {
            val prev = pathStack.removeAt(pathStack.size - 1)
            curNodes = prev.second
            renderList()
        }
    }

    private fun enterDir(node: PanNode) {
        if (searchQ.isNotEmpty() || filterKind != "all") {
            searchQ = ""
            etSearch.setText("")
            setFilter("all")
        }
        pathStack.add(node.name to curNodes)
        curNodes = node.children
        renderList()
    }

    private fun selectAllVisible() {
        for (n in fileAdapter.currentItems()) {
            if (!n.dir) selected[n.fid] = n
        }
        updateDownloadButton()
        fileAdapter.notifyDataSetChanged()
    }

    private fun updateDownloadButton() {
        val n = selected.size
        btnDownload.text = if (n > 0) "开始下载 ($n)" else "开始下载"
        btnDownload.alpha = if (n > 0) 1f else 0.45f
        btnDownload.isEnabled = n > 0
    }

    private fun doParse() {
        val text = etLink.text.toString().trim()
        if (text.isEmpty()) {
            toast("先粘贴分享链接")
            return
        }
        val link = LinkParser.detect(text)
        if (link == null) {
            toast("没识别到夸克 / UC 分享链接")
            return
        }
        val seq = parseSeq.incrementAndGet()
        val alive: () -> Boolean = { parseSeq.get() == seq }
        parsing = true
        btnParse.isEnabled = true
        btnParse.text = "取消解析"
        tvStatus.text = "正在连接分享…"
        parseTools.visibility = View.GONE
        parseGuide.visibility = View.GONE
        fileAdapter.setItems(emptyList())
        selected.clear()
        session = null
        tree = emptyList()
        curNodes = emptyList()
        pathStack.clear()
        io.execute {
            try {
                val s = PanApi.token(link)
                if (!alive()) return@execute
                ui.post {
                    if (alive()) tvStatus.text = "${s.title.ifEmpty { "分享" }} · 正在读取目录…"
                }
                // 根目录第一页先出：大文件可直接勾选下载，不必等整棵目录树扫完
                val (rootPage, rootTotal) = PanApi.detail(s, "0", 1)
                if (!alive()) return@execute
                val rootNodes = rootPage.map { it.copy(relpath = it.name) }
                ui.post {
                    if (!alive()) return@post
                    session = s
                    tree = rootNodes
                    curNodes = rootNodes
                    pathStack.clear()
                    searchQ = ""
                    etSearch.setText("")
                    setChipsOnly("all")
                    tvStatus.text = "${s.title.ifEmpty { "分享" }} · 已显示首页 ${rootNodes.size} 项，正在后台扫描全部目录…"
                    parseTools.visibility = View.VISIBLE
                    parsing = false
                    btnParse.isEnabled = true
                    btnParse.text = "解析"
                    renderList()
                }
                // 仅当还有子目录/后续页时后台并行补齐整棵树
                if (rootNodes.none { it.dir } && rootPage.size >= rootTotal) return@execute
                val (tr, _) = PanApi.buildTree(
                    s,
                    onProgress = { dirs, files ->
                        ui.post {
                            if (alive()) tvStatus.text =
                                "${s.title.ifEmpty { "分享" }} · 后台扫描中：${dirs} 个目录 / ${files} 个文件 · 已可下载"
                        }
                    },
                    isCancelled = { !alive() }
                )
                if (!alive()) return@execute
                ui.post {
                    if (!alive()) return@post
                    tree = tr
                    val files = flattenAll(tr)
                    val totalSize = files.sumOf { it.size }
                    curNodes = if (pathStack.isEmpty()) tr else resolvePath(tr, pathStack.map { it.first })
                    tvStatus.text = "${s.title.ifEmpty { "分享" }} · ${files.size} 个文件 · ${fmtSize(totalSize)}"
                    renderList()
                }
            } catch (e: Exception) {
                ui.post {
                    if (!alive()) return@post
                    parsing = false
                    btnParse.isEnabled = true
                    btnParse.text = "解析"
                    if (session == null) {
                        tvStatus.text = "解析失败：${e.message ?: e.javaClass.simpleName}"
                        parseTools.visibility = View.GONE
                        parseGuide.visibility = View.VISIBLE
                    } else {
                        tvStatus.text = "后台扫描未完成（已显示的文件可直接下载）：${e.message ?: e.javaClass.simpleName}"
                    }
                    updateDownloadButton()
                }
            }
        }
    }

    private fun cancelParse() {
        parseSeq.incrementAndGet()
        PanApi.cancelParse()
        parsing = false
        btnParse.isEnabled = true
        btnParse.text = "解析"
        tvStatus.text = if (session == null) "已取消解析" else "已停止后台扫描 · 已显示的文件可直接下载"
        if (session == null) parseGuide.visibility = View.VISIBLE
    }

    private fun resolvePath(root: List<PanNode>, names: List<String>): List<PanNode> {
        var cur = root
        for (name in names) {
            val next = cur.firstOrNull { it.dir && it.name == name }?.children ?: return root
            cur = next
        }
        return cur
    }

    private fun startDownload() {
        val s = session ?: return toast("先解析链接")
        val picked = selected.values.toList()
        if (picked.isEmpty()) return toast("先勾选要下载的文件")
        val arr = JSONArray()
        for (n in picked) {
            arr.put(JSONObject().apply {
                put("fid", n.fid)
                put("fid_token", n.fidToken)
                put("pdir_fid", n.pdirFid)
                put("name", n.name)
                put("relpath", n.relpath)
                put("size", n.size)
            })
        }
        val i = Intent(this, DownloadService::class.java).apply {
            action = DownloadService.ACTION_START
            putExtra(DownloadService.EXTRA_FILES, arr.toString())
            putExtra(DownloadService.EXTRA_PAN, s.pan)
            putExtra(DownloadService.EXTRA_PWD_ID, s.pwdId)
            putExtra(DownloadService.EXTRA_PASSCODE, s.passcode)
            putExtra(DownloadService.EXTRA_STOKEN, s.stoken)
        }
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(i) else startService(i)
        selected.clear()
        updateDownloadButton()
        fileAdapter.notifyDataSetChanged()
        toast("已加入下载 ${picked.size} 个文件，保存在 " +
            (if (KleePrefs.autoOrganize(this)) "Download/KLEE/<分类>" else "Download/KLEE"))
        if (isOnMobileOnly()) {
            if (KleePrefs.wifiOnly(this)) {
                toast("当前是移动网络，仅 Wi-Fi 模式下会在连上 Wi-Fi 后自动开始")
            } else {
                toast("当前是移动网络，将消耗流量（可在下载页开启「仅 Wi-Fi」）")
            }
        }
        switchTab(1)
    }

    private fun refreshTasks() {
        val snap = DownloadStore.snapshot()
        if (snap.isEmpty()) {
            rvTasks.visibility = View.GONE
            tvDlEmpty.visibility = View.VISIBLE
        } else {
            rvTasks.visibility = View.VISIBLE
            tvDlEmpty.visibility = View.GONE
        }
        val active = snap.count { it.status == "downloading" || it.status == "signing" }
        val queued = snap.count { it.status == "queued" }
        val paused = snap.count { it.status == "paused" }
        val err = snap.count { it.status == "error" }
        val done = snap.count { it.status == "done" }
        val speed = snap.filter { it.status == "downloading" || it.status == "signing" }.sumOf { it.speed }
        tvDlSpeed.text = when {
            active > 0 -> fmtSpeed(speed)
            queued > 0 -> "准备中…"
            else -> "0 B/s"
        }
        val parts = ArrayList<String>()
        if (active > 0) parts.add("进行中 $active")
        if (queued > 0) parts.add("排队 $queued")
        if (paused > 0) parts.add("暂停 $paused")
        if (err > 0) parts.add("出错 $err")
        if (done > 0) parts.add("完成 $done")
        tvDlSub.text = if (parts.isEmpty()) "空闲 · 去「解析」页添加任务" else parts.joinToString(" · ")
        tvDlConn.text = "⚡ " + KleePrefs.segCount(this) + " 线程"
        val live = snap.filter { it.status != "canceled" && it.status != "error" }
        val tSize = live.sumOf { if (it.size > 0) it.size else it.done }
        val tDone = live.sumOf { it.done }
        pbTotal.progress = if (tSize > 0) ((tDone * 1000) / tSize).toInt().coerceIn(0, 1000) else 0
        taskAdapter.setTasks(snap)
    }

    private fun sendService(action: String, taskId: String = "") {
        val i = Intent(this, DownloadService::class.java).apply {
            this.action = action
            if (taskId.isNotEmpty()) putExtra(DownloadService.EXTRA_TASK_ID, taskId)
        }
        startService(i)
    }

    private fun onTaskAction(t: DownloadStore.Task, act: String) {
        when (act) {
            "pause" -> sendService(DownloadService.ACTION_PAUSE, t.id)
            "resume" -> sendService(DownloadService.ACTION_RESUME, t.id)
            "cancel" -> sendService(DownloadService.ACTION_CANCEL, t.id)
            "retry" -> sendService(DownloadService.ACTION_RETRY, t.id)
            "open" -> openFile(t.uri, t.name)
            "folder" -> openFolder(if (t.savedPath.isNotEmpty()) t.savedPath else "Download/KLEE/${t.name}")
            "copypath" -> copyText(if (t.savedPath.isNotEmpty()) t.savedPath else "Download/KLEE/${t.name}")
            "remove" -> {
                // 交给服务统一 abort OkHttp 连接 + 删半截文件 + 移除任务，避免活跃下载复活文件
                sendService(DownloadService.ACTION_REMOVE, t.id)
                refreshTasks()
            }
        }
    }

    /** Delete MediaStore Downloads entries left in IS_PENDING state (hidden partial files) not owned by any live task. */
    private fun cleanupOrphanPartials() {
        io.execute {
            var n = 0
            try {
                val col = MediaStore.Downloads.EXTERNAL_CONTENT_URI
                val keep = DownloadStore.snapshot().mapNotNull { if (it.uri.startsWith("content://")) it.uri else null }.toSet()
                contentResolver.query(
                    col,
                    arrayOf(MediaStore.Downloads._ID),
                    MediaStore.Downloads.IS_PENDING + "=1",
                    null, null
                )?.use { c ->
                    while (c.moveToNext()) {
                        val id = c.getLong(0)
                        val uri = ContentUris.withAppendedId(col, id)
                        if (keep.contains(uri.toString())) continue
                        try {
                            if (contentResolver.delete(uri, null, null) > 0) n++
                        } catch (_: Exception) {
                        }
                    }
                }
            } catch (_: Exception) {
            }
            ui.post {
                toast(if (n > 0) "已清理 $n 个残留分片文件，空间已释放" else "没有发现残留分片")
                refreshTasks()
            }
        }
    }

    private fun loadHistory() {
        val list = HistoryStore.load(this)
        historyAdapter.setItems(list)
        val empty = list.isEmpty()
        rvHistory.visibility = if (empty) View.GONE else View.VISIBLE
        tvHistEmpty.visibility = if (empty) View.VISIBLE else View.GONE
        btnClearHist.visibility = if (empty) View.GONE else View.VISIBLE
    }

    private fun openFile(uriStr: String, name: String) {
        if (uriStr.isEmpty()) {
            toast("没有文件记录，请到 Download/KLEE 查看")
            return
        }
        try {
            var uri = Uri.parse(uriStr)
            if (uri.scheme == "file") {
                val f = File(uri.path ?: "")
                if (!f.exists()) {
                    toast("文件不存在：${f.name}")
                    return
                }
                uri = FileProvider.getUriForFile(this, "$packageName.fileprovider", f)
            }
            val intent = Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(uri, mimeOf(name))
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
            startActivity(intent)
        } catch (e: Exception) {
            toast("没有可打开此文件的应用")
        }
    }

    private fun redownload(h: HistoryItem) {
        val base = if (h.pan == PAN_QUARK) "https://pan.quark.cn/s/" else "https://drive.uc.cn/s/"
        var link = base + h.pwdId
        if (h.passcode.isNotEmpty()) link += "?pwd=" + h.passcode
        switchTab(0)
        etLink.setText(link)
        doParse()
    }

    private fun fmtTime(ms: Long): String {
        if (ms <= 0) return ""
        return SimpleDateFormat("MM-dd HH:mm", Locale.getDefault()).format(Date(ms))
    }

    // ---------- adapters

    private inner class FileAdapter : RecyclerView.Adapter<FileAdapter.VH>() {
        private var items: List<PanNode> = emptyList()

        fun setItems(list: List<PanNode>) {
            items = list
            notifyDataSetChanged()
        }

        fun currentItems(): List<PanNode> = items

        inner class VH(v: View) : RecyclerView.ViewHolder(v) {
            val cb: CheckBox = v.findViewById(R.id.cbPick)
            val name: TextView = v.findViewById(R.id.tvName)
            val meta: TextView = v.findViewById(R.id.tvMeta)
            val arrow: TextView = v.findViewById(R.id.tvArrow)
        }

        override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH =
            VH(LayoutInflater.from(parent.context).inflate(R.layout.item_file, parent, false))

        override fun getItemCount(): Int = items.size

        override fun onBindViewHolder(h: VH, position: Int) {
            val n = items[position]
            h.cb.setOnCheckedChangeListener(null)
            if (n.dir) {
                h.cb.visibility = View.GONE
                h.arrow.visibility = View.VISIBLE
                h.name.text = "📁 " + n.name
                val cnt = flattenAll(n.children).size
                val sz = sumSize(n.children)
                h.meta.text = "文件夹 · $cnt 个文件" + if (sz > 0) " · ${fmtSize(sz)}" else ""
                h.itemView.setOnClickListener { enterDir(n) }
            } else {
                h.cb.visibility = View.VISIBLE
                h.arrow.visibility = View.GONE
                h.name.text = n.name
                val folder = n.relpath.substringBeforeLast('/', "")
                h.meta.text = fmtSize(n.size) + if (folder.isNotEmpty()) " · $folder" else ""
                h.cb.isChecked = selected.containsKey(n.fid)
                h.cb.setOnCheckedChangeListener { _, on ->
                    if (on) selected[n.fid] = n else selected.remove(n.fid)
                    updateDownloadButton()
                }
                h.itemView.setOnClickListener { h.cb.toggle() }
            }
        }
    }

    private inner class TaskAdapter : RecyclerView.Adapter<TaskAdapter.VH>() {
        private var items: List<DownloadStore.Task> = emptyList()

        fun setTasks(list: List<DownloadStore.Task>) {
            val sameIds = items.size == list.size && items.indices.all { items[it].id == list[it].id }
            items = list
            if (!sameIds) {
                notifyDataSetChanged()
                return
            }
            // same task set: rebind visible holders directly — no notify => no blink/flicker
            for (i in list.indices) {
                val vh = rvTasks.findViewHolderForAdapterPosition(i) as? VH ?: continue
                onBindViewHolder(vh, i)
            }
        }

        inner class VH(v: View) : RecyclerView.ViewHolder(v) {
            val name: TextView = v.findViewById(R.id.tvTaskName)
            val state: TextView = v.findViewById(R.id.tvTaskState)
            val pct: TextView = v.findViewById(R.id.tvTaskPct)
            val pb: ProgressBar = v.findViewById(R.id.pbTask)
            val path: TextView = v.findViewById(R.id.tvTaskPath)
            val a: TextView = v.findViewById(R.id.btnTaskA)
            val b: TextView = v.findViewById(R.id.btnTaskB)
        }

        override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH =
            VH(LayoutInflater.from(parent.context).inflate(R.layout.item_task, parent, false))

        override fun getItemCount(): Int = items.size

        override fun onBindViewHolder(h: VH, position: Int) {
            val t = items[position]
            h.name.text = t.name
            val pct = if (t.size > 0) ((t.done * 100) / t.size).toInt().coerceIn(0, 100) else 0
            h.pb.progress = pct * 10
            h.pct.text = when (t.status) {
                "done" -> "完成"
                "canceled" -> "已取消"
                else -> "$pct%"
            }
            h.state.text = when (t.status) {
                "queued" -> "排队中"
                "signing" -> "正在签直链…"
                "downloading" -> "⚡${KleePrefs.segCount(this@MainActivity)}线程 · ${fmtSpeed(t.speed)} · ${fmtSize(t.done)} / ${fmtSize(t.size)}"
                "paused" -> "已暂停 · ${fmtSize(t.done)} / ${fmtSize(t.size)}"
                "done" -> "已完成 · ${fmtSize(t.size)}"
                "error" -> "出错：${t.error.take(42)}"
                "canceled" -> "已取消"
                else -> t.status
            }
            if (t.status == "done" && t.savedPath.isNotEmpty()) {
                h.path.visibility = View.VISIBLE
                h.path.text = "已保存到 " + t.savedPath
            } else if (t.status == "paused" && t.done > 0) {
                h.path.visibility = View.VISIBLE
                h.path.text = "已下载 ${fmtSize(t.done)}，点「继续」断点续传"
            } else {
                h.path.visibility = View.GONE
            }
            when (t.status) {
                "queued", "signing", "downloading" -> {
                    h.a.text = "暂停"
                    h.a.setOnClickListener { onTaskAction(t, "pause") }
                    h.b.text = "取消"
                    h.b.setOnClickListener { onTaskAction(t, "cancel") }
                }
                "paused" -> {
                    h.a.text = "继续"
                    h.a.setOnClickListener { onTaskAction(t, "resume") }
                    h.b.text = "取消"
                    h.b.setOnClickListener { onTaskAction(t, "cancel") }
                }
                "error" -> {
                    h.a.text = "重试"
                    h.a.setOnClickListener { onTaskAction(t, "retry") }
                    h.b.text = "移除"
                    h.b.setOnClickListener { onTaskAction(t, "remove") }
                }
                "done" -> {
                    h.a.text = "打开文件"
                    h.a.setOnClickListener { onTaskAction(t, "open") }
                    h.b.text = "打开目录"
                    h.b.setOnClickListener { onTaskAction(t, "folder") }
                }
                else -> {
                    h.a.text = "重试"
                    h.a.setOnClickListener { onTaskAction(t, "retry") }
                    h.b.text = "移除"
                    h.b.setOnClickListener { onTaskAction(t, "remove") }
                }
            }
        }
    }

    private inner class HistoryAdapter : RecyclerView.Adapter<HistoryAdapter.VH>() {
        private var items: List<HistoryItem> = emptyList()

        fun setItems(list: List<HistoryItem>) {
            items = list
            notifyDataSetChanged()
        }

        inner class VH(v: View) : RecyclerView.ViewHolder(v) {
            val name: TextView = v.findViewById(R.id.tvHName)
            val meta: TextView = v.findViewById(R.id.tvHMeta)
            val path: TextView = v.findViewById(R.id.tvHPath)
            val open: TextView = v.findViewById(R.id.btnHOpen)
            val copy: TextView = v.findViewById(R.id.btnHPath)
            val remove: TextView = v.findViewById(R.id.btnHRemove)
        }

        override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH =
            VH(LayoutInflater.from(parent.context).inflate(R.layout.item_history, parent, false))

        override fun getItemCount(): Int = items.size

        override fun onBindViewHolder(h: VH, position: Int) {
            val item = items[position]
            h.name.text = item.name
            h.meta.text = fmtSize(item.size) + " · " + fmtTime(item.time)
            val path = if (item.path.isNotEmpty()) item.path else "Download/KLEE/${item.name}"
            h.path.text = path
            h.open.setOnClickListener { openFile(item.uri, item.name) }
            h.copy.setOnClickListener { copyText(path) }
            h.remove.setOnClickListener {
                HistoryStore.remove(this@MainActivity, item)
                loadHistory()
                toast("已删除记录")
            }
        }
    }
}
