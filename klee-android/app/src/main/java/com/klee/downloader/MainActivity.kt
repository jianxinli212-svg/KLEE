package com.klee.downloader

import android.Manifest
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.provider.DocumentsContract
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.Build
import android.os.Bundle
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
    private lateinit var tabParse: View
    private lateinit var tabDownload: View
    private lateinit var tabHistory: View
    private lateinit var tabParseLabel: TextView
    private lateinit var tabDownloadLabel: TextView
    private lateinit var tabHistoryLabel: TextView

    private lateinit var etLink: EditText
    private lateinit var btnParse: TextView
    private lateinit var btnDownload: TextView
    private lateinit var tvStatus: TextView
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

    private lateinit var tvDlStats: TextView
    private lateinit var btnPauseAll: TextView
    private lateinit var btnResumeAll: TextView
    private lateinit var btnClearDone: TextView
    private lateinit var rvTasks: RecyclerView
    private lateinit var tvDlEmpty: TextView
    private lateinit var chipWifiOnly: TextView
    private lateinit var chipSpeed: TextView
    private lateinit var chipOrganize: TextView
    private lateinit var chipUnzip: TextView
    private lateinit var chipDir: TextView
    private lateinit var chipSubs: TextView
    private var scanning = false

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
            syncOptChips()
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
        tvStatus = findViewById(R.id.tvStatus)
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

        tvDlStats = findViewById(R.id.tvDlStats)
        btnPauseAll = findViewById(R.id.btnPauseAll)
        btnResumeAll = findViewById(R.id.btnResumeAll)
        btnClearDone = findViewById(R.id.btnClearDone)
        rvTasks = findViewById(R.id.rvTasks)
        tvDlEmpty = findViewById(R.id.tvDlEmpty)
        chipWifiOnly = findViewById(R.id.chipWifiOnly)
        chipSpeed = findViewById(R.id.chipSpeed)
        chipOrganize = findViewById(R.id.chipOrganize)
        chipUnzip = findViewById(R.id.chipUnzip)
        chipDir = findViewById(R.id.chipDir)
        chipSubs = findViewById(R.id.chipSubs)

        btnCopyDir = findViewById(R.id.btnCopyDir)
        rvHistory = findViewById(R.id.rvHistory)
        tvHistEmpty = findViewById(R.id.tvHistEmpty)
        btnClearHist = findViewById(R.id.btnClearHist)
    }

    private fun setupParsePage() {
        rvFiles.layoutManager = LinearLayoutManager(this)
        rvFiles.adapter = fileAdapter

        btnParse.setOnClickListener { doParse() }
        btnDownload.setOnClickListener { startDownload() }
        chipSubs.setOnClickListener { openSubsDialog() }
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
        btnPauseAll.setOnClickListener { sendService(DownloadService.ACTION_PAUSE_ALL); toast("已暂停全部") }
        btnResumeAll.setOnClickListener { sendService(DownloadService.ACTION_RESUME_ALL); toast("已继续全部") }
        btnClearDone.setOnClickListener {
            sendService(DownloadService.ACTION_CLEAR_DONE)
            ui.postDelayed({ refreshTasks() }, 200)
        }
        chipWifiOnly.setOnClickListener {
            val v = !KleePrefs.wifiOnly(this)
            KleePrefs.setWifiOnly(this, v)
            syncOptChips()
            toast(if (v) "已开启仅 Wi-Fi：移动网络下不会开始下载" else "已关闭仅 Wi-Fi")
            if (!v) sendService(DownloadService.ACTION_RESUME_ALL)
        }
        chipSpeed.setOnClickListener {
            val opts = intArrayOf(0, 512, 1024, 2048, 5120, 10240, 20480)
            val cur = KleePrefs.speedKbps(this)
            val idx = opts.indexOf(cur).let { if (it < 0) 0 else it }
            val next = opts[(idx + 1) % opts.size]
            KleePrefs.setSpeedKbps(this, next)
            syncOptChips()
        }
        chipOrganize.setOnClickListener {
            val v = !KleePrefs.autoOrganize(this)
            KleePrefs.setAutoOrganize(this, v)
            syncOptChips()
            toast(if (v) "已开启自动归类：新任务按类型存入子文件夹" else "已关闭自动归类")
        }
        chipUnzip.setOnClickListener {
            val v = !KleePrefs.autoUnzip(this)
            KleePrefs.setAutoUnzip(this, v)
            syncOptChips()
            toast(if (v) "已开启自动解压：下载完成的 .zip 解压到 Download/KLEE/<文件名>/" else "已关闭自动解压")
        }
        chipDir.setOnClickListener {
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
                    syncOptChips()
                    toast("已恢复默认保存目录 Download/KLEE")
                }
            }.show()
        }
        syncOptChips()
    }

    /** Refresh the three option chips (Wi-Fi / speed limit / auto-organize). */
    private fun syncOptChips() {
        val on = ContextCompat.getColor(this, R.color.klee_primary)
        val off = ContextCompat.getColor(this, R.color.klee_text2)
        val wifi = KleePrefs.wifiOnly(this)
        chipWifiOnly.setBackgroundResource(if (wifi) R.drawable.bg_chip_on else R.drawable.bg_chip_off)
        chipWifiOnly.setTextColor(if (wifi) on else off)
        val org = KleePrefs.autoOrganize(this)
        chipOrganize.setBackgroundResource(if (org) R.drawable.bg_chip_on else R.drawable.bg_chip_off)
        chipOrganize.setTextColor(if (org) on else off)
        val kb = KleePrefs.speedKbps(this)
        chipSpeed.text = when {
            kb <= 0 -> "限速：不限"
            kb >= 1024 -> "限速：${kb / 1024} MB/s"
            else -> "限速：$kb KB/s"
        }
        chipSpeed.setBackgroundResource(if (kb > 0) R.drawable.bg_chip_on else R.drawable.bg_chip_off)
        chipSpeed.setTextColor(if (kb > 0) on else off)
        val uz = KleePrefs.autoUnzip(this)
        chipUnzip.setBackgroundResource(if (uz) R.drawable.bg_chip_on else R.drawable.bg_chip_off)
        chipUnzip.setTextColor(if (uz) on else off)
        val tree = KleePrefs.treeUri(this)
        chipDir.text = if (tree.isEmpty()) "目录：默认" else
            "目录：" + KleePrefs.treeLabel(this).ifEmpty { "自定义" }
        chipDir.setBackgroundResource(if (tree.isNotEmpty()) R.drawable.bg_chip_on else R.drawable.bg_chip_off)
        chipDir.setTextColor(if (tree.isNotEmpty()) on else off)
        val subN = Subs.load(this).size
        chipSubs.text = if (subN > 0) "订阅追更（$subN）" else "订阅追更"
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
                                    syncOptChips()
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
        syncOptChips()
        io.execute {
            try {
                val r = Subs.scan(sub)   // baseline: mark current files as seen, no download
                Subs.save(this, subs)
                ui.post {
                    syncOptChips()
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
                syncOptChips()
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
        btnCopyDir.setOnClickListener { copyText("Download/KLEE") }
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
    }

    private fun switchTab(index: Int) {
        currentTab = index
        pageParse.visibility = if (index == 0) View.VISIBLE else View.GONE
        pageDownload.visibility = if (index == 1) View.VISIBLE else View.GONE
        pageHistory.visibility = if (index == 2) View.VISIBLE else View.GONE
        val primary = ContextCompat.getColor(this, R.color.klee_primary)
        val muted = ContextCompat.getColor(this, R.color.klee_text3)
        tabParseLabel.setTextColor(if (index == 0) primary else muted)
        tabDownloadLabel.setTextColor(if (index == 1) primary else muted)
        tabHistoryLabel.setTextColor(if (index == 2) primary else muted)
        if (index == 1) refreshTasks()
        if (index == 2) loadHistory()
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
        if (intent?.getStringExtra(EXTRA_TAB) == "download") {
            currentTab = 1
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
        btnParse.isEnabled = false
        btnParse.text = "解析中…"
        tvStatus.text = "解析中…"
        parseTools.visibility = View.GONE
        fileAdapter.setItems(emptyList())
        selected.clear()
        session = null
        tree = emptyList()
        curNodes = emptyList()
        pathStack.clear()
        io.execute {
            try {
                val s = PanApi.token(link)
                val (tr, _) = PanApi.buildTree(s)
                val files = flattenAll(tr)
                val totalSize = files.sumOf { it.size }
                ui.post {
                    session = s
                    tree = tr
                    curNodes = tr
                    pathStack.clear()
                    searchQ = ""
                    etSearch.setText("")
                    setChipsOnly("all")
                    tvStatus.text = "${s.title.ifEmpty { "分享" }} · ${files.size} 个文件 · ${fmtSize(totalSize)}"
                    parseTools.visibility = View.VISIBLE
                    btnParse.isEnabled = true
                    btnParse.text = "解析"
                    renderList()
                }
            } catch (e: Exception) {
                ui.post {
                    tvStatus.text = "解析失败：${e.message ?: e.javaClass.simpleName}"
                    btnParse.isEnabled = true
                    btnParse.text = "解析"
                    updateDownloadButton()
                }
            }
        }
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
            tvDlStats.text = "暂无下载任务"
        } else {
            rvTasks.visibility = View.VISIBLE
            tvDlEmpty.visibility = View.GONE
            val active = snap.count { it.status == "downloading" || it.status == "signing" }
            val queued = snap.count { it.status == "queued" }
            val paused = snap.count { it.status == "paused" }
            val err = snap.count { it.status == "error" }
            val done = snap.count { it.status == "done" }
            val speed = snap.sumOf { it.speed }
            val parts = ArrayList<String>()
            if (active > 0) parts.add("进行中 $active")
            if (queued > 0) parts.add("排队 $queued")
            if (paused > 0) parts.add("暂停 $paused")
            if (err > 0) parts.add("出错 $err")
            if (done > 0) parts.add("完成 $done")
            tvDlStats.text = parts.joinToString(" · ") + if (active > 0) " · ${fmtSpeed(speed)}" else ""
        }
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
            "copypath" -> copyText(if (t.savedPath.isNotEmpty()) t.savedPath else "Download/KLEE/${t.name}")
            "remove" -> {
                synchronized(DownloadStore.tasks) { DownloadStore.tasks.remove(t) }
                DownloadStore.persist(this)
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
        private var lastSig = ""

        fun setTasks(list: List<DownloadStore.Task>) {
            val sig = list.map { it.id + ":" + it.status }.joinToString(",")
            val same = sig == lastSig && items.size == list.size
            items = list
            if (!same) {
                lastSig = sig
                notifyDataSetChanged()
            } else {
                for (i in list.indices) notifyItemChanged(i)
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
                "downloading" -> "${fmtSpeed(t.speed)} · ${fmtSize(t.done)} / ${fmtSize(t.size)}"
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
                    h.b.text = "复制路径"
                    h.b.setOnClickListener { onTaskAction(t, "copypath") }
                }
                "done" -> {
                    h.a.text = "打开文件"
                    h.a.setOnClickListener { onTaskAction(t, "open") }
                    h.b.text = "复制路径"
                    h.b.setOnClickListener { onTaskAction(t, "copypath") }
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
