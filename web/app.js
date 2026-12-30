/* KLEE frontend */
const $ = (id) => document.getElementById(id);

const els = {
  linkInput: $('linkInput'), parseForm: $('parseForm'), parseBtn: $('parseBtn'),
  linkPasteBtn: $('linkPasteBtn'),
  settingsBtn: $('settingsBtn'), srcMeta: $('srcMeta'), shareInfo: $('shareInfo'),
  shareTitle: $('shareTitle'), shareSub: $('shareSub'),
  selNoneBtn: $('selNoneBtn'), selInfo: $('selInfo'),
  treeFilter: $('treeFilter'), fileSearch: $('fileSearch'),
  filterChips: $('filterChips'),
  crumbBar: $('crumbBar'), crumbBack: $('crumbBack'), crumbs: $('crumbs'),
  listHead: $('listHead'), headCheck: $('headCheck'), footCheck: $('footCheck'),
  fileList: $('fileList'), treeWrap: $('treeWrap'), srcEmpty: $('srcEmpty'), srcFoot: $('srcFoot'),
  downloadBtn: $('downloadBtn'), taskList: $('taskList'), queueEmpty: $('queueEmpty'),
  queueMeta: $('queueMeta'), pulseDot: $('pulseDot'), statSpeed: $('statSpeed'),
  statActive: $('statActive'), statLinks: $('statLinks'), statConns: $('statConns'),
  statDone: $('statDone'), statDest: $('statDest'), settingsMask: $('settingsMask'),
  settingsClose: $('settingsClose'), settingsCancel: $('settingsCancel'),
  settingsSave: $('settingsSave'), setTheme: $('setTheme'), setKleeEaster: $('setKleeEaster'),
  setPet: $('setPet'),
  setDest: $('setDest'), setSlots: $('setSlots'),
  setConns: $('setConns'), setChunk: $('setChunk'), setConc: $('setConc'),
  setBrowse: $('setBrowse'), setAsk: $('setAsk'), quitBtn: $('quitBtn'),
  setClip: $('setClip'), setSound: $('setSound'), setAfterAll: $('setAfterAll'),
  clearDoneBtn: $('clearDoneBtn'), installExtBtn: $('installExtBtn'),
  pauseAllBtn: $('pauseAllBtn'), resumeAllBtn: $('resumeAllBtn'),
  selectAllBtn: $('selectAllBtn'), batchDelBtn: $('batchDelBtn'),
  powerBar: $('powerBar'), powerText: $('powerText'), powerCancel: $('powerCancel'),
  extMask: $('extMask'), extClose: $('extClose'), extDone: $('extDone'),
  extState: $('extState'), extPath: $('extPath'), extCopy: $('extCopy'), extReopen: $('extReopen'),
  winMinBtn: $('winMinBtn'), winMaxBtn: $('winMaxBtn'), winTrayBtn: $('winTrayBtn'),
  winCloseBtn: $('winCloseBtn'), topbar: document.querySelector('.topbar'),
  quitMask: $('quitMask'), quitClose: $('quitClose'), quitExit: $('quitExit'),
  updPromptMask: $('updPromptMask'), updPromptClose: $('updPromptClose'), updPromptTitle: $('updPromptTitle'), updPromptLine: $('updPromptLine'),
  updPromptNotes: $('updPromptNotes'), updPromptGo: $('updPromptGo'), updPromptLater: $('updPromptLater'),
  quitCancel: $('quitCancel'), quitTray: $('quitTray'),
  shareTabs: $('shareTabs'), sparkWrap: $('sparkWrap'), sparkLine: $('sparkLine'), sparkFill: $('sparkFill'),
  sparkRank: $('sparkRank'), brandIco: document.querySelector('.brand-ico'),
  histBtn: $('histBtn'), histMask: $('histMask'), histClose: $('histClose'), histDone: $('histDone'),
  histClear: $('histClear'), histSearch: $('histSearch'), histList: $('histList'), histNote: $('histNote'),
  setVerify: $('setVerify'), setAutoRetry: $('setAutoRetry'), setNotify: $('setNotify'),
  testNotifyBtn: $('testNotifyBtn'), setAutostart: $('setAutostart'),
  testSoundBtn: $('testSoundBtn'), setAutoUpdate: $('setAutoUpdate'),
  gSearchBtn: $('gSearchBtn'), gSearchMask: $('gSearchMask'), gSearchClose: $('gSearchClose'),
  gSearchDone: $('gSearchDone'), gSearchInput: $('gSearchInput'),
  gSearchList: $('gSearchList'), gSearchNote: $('gSearchNote'),
  autoRule: $('autoRule'), linkMask: $('linkMask'), linkClose: $('linkClose'),
  linkText: $('linkText'), linkCopy: $('linkCopy'), linkDownload: $('linkDownload'),
  linkFormats: $('linkFormats'), selfTestBtn: $('selfTestBtn'),
  selfTestResult: $('selfTestResult'), exportSettingsBtn: $('exportSettingsBtn'),
  importSettingsBtn: $('importSettingsBtn'), importSettingsFile: $('importSettingsFile'),
  exportHistoryBtn: $('exportHistoryBtn'),
  setUiScale: $('setUiScale'), setMinFree: $('setMinFree'), setSpeedLimit: $('setSpeedLimit'),
  setMaxHours: $('setMaxHours'), setLimitFrom: $('setLimitFrom'), setLimitTo: $('setLimitTo'),
  setLimitMb: $('setLimitMb'), setOrganize: $('setOrganize'), setUnzip: $('setUnzip'),
  setHash: $('setHash'), setMilestone: $('setMilestone'), setDedup: $('setDedup'),
  setShortFirst: $('setShortFirst'), setContextMenu: $('setContextMenu'),
  subBtn: $('subBtn'), subMask: $('subMask'), subClose: $('subClose'), subDone: $('subDone'),
  subInput: $('subInput'), subAddBtn: $('subAddBtn'), subList: $('subList'), subScanBtn: $('subScanBtn'),
  setUcCookie: $('setUcCookie'), setWebhook: $('setWebhook'), setWebhookEvents: $('setWebhookEvents'),
  setSubInterval: $('setSubInterval'), setRemote: $('setRemote'), remoteUrlRow: $('remoteUrlRow'),
  remoteUrl: $('remoteUrl'), copyRemoteUrl: $('copyRemoteUrl'), remoteQrRow: $('remoteQrRow'),
  remoteQr: $('remoteQr'), remoteGuide: $('remoteGuide'), enableRemoteBtn: $('enableRemoteBtn'),
  pairCodeVal: $('pairCodeVal'), pairCodeTtl: $('pairCodeTtl'),
  setFsync: $('setFsync'),
  setUnzipArc: $('setUnzipArc'), setMediaInfo: $('setMediaInfo'), setPostCmd: $('setPostCmd'),
  setPlayPlayer: $('setPlayPlayer'),
  setWatchdog: $('setWatchdog'), openLogsBtn: $('openLogsBtn'),
  exportQueueBtn: $('exportQueueBtn'), importQueueBtn: $('importQueueBtn'),
  importQueueFile: $('importQueueFile'),
  updBadge: $('updBadge'), updText: $('updText'), checkUpdBtn: $('checkUpdBtn'),
  installUpdBtn: $('installUpdBtn'), updBar: $('updBar'), updBarFill: $('updBarFill'),
  updNotes: $('updNotes'),
  updVerBtn: $('updVerBtn'), updVers: $('updVers'), updVersList: $('updVersList'),
  updVersRefresh: $('updVersRefresh'),
  helpBtn: $('helpBtn'), helpFromSettingsBtn: $('helpFromSettingsBtn'),
  feedbackBtn: $('feedbackBtn'), feedbackMask: $('feedbackMask'), feedbackClose: $('feedbackClose'),
  openFeedbackFromSettingsBtn: $('openFeedbackFromSettingsBtn'),
  diagBtn: $('diagBtn'), copyDiagBtn: $('copyDiagBtn'), issueBtn: $('issueBtn'),
  diagNote: $('diagNote'), diagReport: $('diagReport'), diagIncludeLink: $('diagIncludeLink'),
  tutMask: $('tutMask'), tutClose: $('tutClose'), tutTabs: $('tutTabs'),
  tutSlides: $('tutSlides'), tutDots: $('tutDots'), tutPrev: $('tutPrev'), tutNext: $('tutNext'),
  tutVideo: $('tutVideo'), tutChapters: $('tutChapters'),
  skelWrap: $('skelWrap'), toast: $('toast'),
};

const state = {
  parsed: null,
  selected: new Set(),      // selected file fids
  fileMap: new Map(),       // fid -> file node
  dirFiles: new Map(),      // dir fid -> [descendant file fids]
  dirSize: new Map(),       // dir fid -> total bytes of descendants
  allFiles: [],             // all file fids
  crumbs: [],               // current directory path: array of {fid, name, children}
  filter: { q: '', kind: 'all' },
  taskEls: new Map(),
  selectedTasks: new Set(),
  pausedAll: false,
  prevDone: null,
  settings: {},
  shares: [],               // parsed shares (batch): [{pwd_id, passcode, title, tree, stats, sel:Set}]
  shareIdx: -1,
  history: [],
  lastMilestoneTs: 0,
  lastLinkText: '',
  linkTaskId: '',
  linkFormat: 'aria2',
};

const FOLDER_ICO = '<svg viewBox="0 0 18 18" width="17" height="17" fill="currentColor"><path d="M1.6 4.4a1.2 1.2 0 0 1 1.2-1.2h3.3l1.5 1.6h6.6a1.2 1.2 0 0 1 1.2 1.2v7.8a1.2 1.2 0 0 1-1.2 1.2H2.8a1.2 1.2 0 0 1-1.2-1.2z" opacity=".9"/></svg>';
const FILE_ICO = '<svg viewBox="0 0 18 18" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"><path d="M4.2 2.2h6l3.6 3.6v10a1 1 0 0 1-1 1H4.2a1 1 0 0 1-1-1V3.2a1 1 0 0 1 1-1z"/><path d="M10.2 2.2v3.6h3.6"/></svg>';
const SHARD_HTML = '<span class="shard"><i></i></span>'.repeat(64);

/* ---------- helpers ---------- */
function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function fmtSize(n) {
  if (n === null || n === undefined || isNaN(n)) return '—';
  n = Number(n);
  if (n < 1024) return n + ' B';
  const u = ['KB', 'MB', 'GB', 'TB'];
  let v = n, i = -1;
  do { v /= 1024; i++; } while (v >= 1024 && i < u.length - 1);
  return v.toFixed(v >= 100 ? 1 : 2) + ' ' + u[i];
}

function fmtSpeed(v) {
  return (v || 0).toFixed(2) + ' MB/s';
}

function fmtEtaCn(sec) {
  sec = Math.max(0, Math.round(sec));
  if (sec < 60) return sec + ' 秒';
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  if (h > 0) return h + ' 小时 ' + m + ' 分';
  return m + ' 分 ' + String(s).padStart(2, '0') + ' 秒';
}

let toastTimer = null;
function toast(msg, kind, action) {
  els.toast.textContent = msg;
  let btn = els.toast.querySelector('.toast-act');
  if (action) {
    if (!btn) {
      btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'toast-act';
      els.toast.appendChild(btn);
    }
    btn.textContent = action.label || '报告此问题';
    btn.onclick = () => { els.toast.className = 'toast'; action.onClick(); };
  } else if (btn) btn.remove();
  els.toast.className = 'toast show' + (kind ? ' ' + kind : '') + (action ? ' has-act' : '');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { els.toast.className = 'toast'; }, action ? 6500 : 3200);
}

/* ---------- parse (single link or many links pasted at once) ---------- */
function extractShareSegments(text) {
  const re = /(?:pan\.quark\.cn|drive\.uc\.cn|fast\.uc\.cn)\/s\/[0-9a-zA-Z]+/g;
  const ms = [];
  let m;
  while ((m = re.exec(text)) !== null) ms.push({ index: m.index, end: re.lastIndex });
  if (!ms.length) return [text.trim()];
  const out = [];
  for (let i = 0; i < ms.length; i++) {
    const next = i + 1 < ms.length ? ms[i + 1].index : text.length;
    let seg = text.slice(ms[i].index, next).trim();
    // passcode written BEFORE the link ("提取码：abcd 链接：…") -> borrow preceding gap if our own has none
    if (i > 0 && !/(pwd=|提取码|密码|口令)/.test(seg)) {
      const gap = text.slice(ms[i - 1].end, ms[i].index);
      const g = gap.match(/(?:提取码|密码|口令)\s*[:：=]?\s*([A-Za-z0-9]{4,8})/);
      if (g) seg = '提取码：' + g[1] + '\n' + seg;
    }
    out.push(seg);
  }
  return out;
}

function showEmptySource() {
  els.shareInfo.hidden = true;
  els.treeFilter.hidden = true;
  els.srcFoot.hidden = true;
  els.listHead.hidden = true;
  els.fileList.hidden = true;
  els.crumbBar.hidden = true;
  els.fileList.innerHTML = '';
  els.crumbs.innerHTML = '';
  els.srcEmpty.hidden = false;
  els.srcMeta.textContent = '—';
  els.selInfo.textContent = '未选择文件';
  els.downloadBtn.disabled = true;
  els.downloadBtn.textContent = '下载选中';
  [els.headCheck, els.footCheck].forEach((cb) => { cb.checked = false; cb.indeterminate = false; });
}

function renderShareTabs() {
  const tabs = state.shares;
  els.shareTabs.hidden = tabs.length <= 1;
  els.shareTabs.innerHTML = '';
  tabs.forEach((s, i) => {
    const el = document.createElement('div');
    el.className = 'share-tab' + (i === state.shareIdx ? ' active' : '');
    const name = document.createElement('button');
    name.type = 'button'; name.className = 'share-tab-name';
    name.textContent = s.title || s.pwd_id;
    name.title = (s.title || s.pwd_id) + ' · ' + s.stats.files + ' 个文件 · ' + fmtSize(s.stats.size);
    name.addEventListener('click', () => { if (i !== state.shareIdx) activateShare(i); });
    const x = document.createElement('button');
    x.type = 'button'; x.className = 'share-tab-x'; x.title = '移除该分享'; x.textContent = '×';
    x.addEventListener('click', (ev) => { ev.stopPropagation(); removeShare(i); });
    el.appendChild(name); el.appendChild(x);
    els.shareTabs.appendChild(el);
  });
}

function activateShare(i) {
  const sh = state.shares[i];
  if (!sh) return;
  state.shareIdx = i;
  state.parsed = sh;
  if (!(sh.sel instanceof Set)) sh.sel = new Set();
  state.selected = sh.sel;
  state.filter = { q: '', kind: 'all' };
  els.fileSearch.value = '';
  els.filterChips.querySelectorAll('.chip').forEach((c, k) => c.classList.toggle('active', k === 0));
  renderShareTabs();
  renderParsed();
}

function removeShare(i) {
  if (i < 0 || i >= state.shares.length) return;
  state.shares.splice(i, 1);
  if (!state.shares.length) {
    state.shareIdx = -1; state.parsed = null; state.selected = new Set();
    renderShareTabs(); showEmptySource();
    return;
  }
  let ni = state.shareIdx;
  if (i < state.shareIdx) ni = state.shareIdx - 1;
  else if (i === state.shareIdx) ni = Math.min(i, state.shares.length - 1);
  activateShare(ni);
}

async function doParse() {
  if (state.parseCancel) { state.parseCancel(); return; }
  const text = els.linkInput.value.trim();
  if (!text) { els.linkInput.focus(); return; }
  const segs = extractShareSegments(text);
  if (!segs.length) return;
  let aborted = false;
  state.parseCancel = () => {
    aborted = true;
    try { state.parseCtl && state.parseCtl.abort(); } catch (_) {}
    try {
      fetch('/api/parse/cancel', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: segs[0] }),
      });
    } catch (_) {}
  };
  els.parseBtn.disabled = false;
  els.parseBtn.textContent = '取消解析';
  showParseSkeleton(true);
  let okN = 0;
  const errs = [];
  let lastIdx = -1;
  for (let i = 0; i < segs.length; i++) {
    const baseTxt = segs.length > 1 ? ('解析中 ' + (i + 1) + '/' + segs.length) : '解析中';
    els.parseBtn.textContent = baseTxt;
    const t0 = Date.now();
    const tick = setInterval(() => {
      els.parseBtn.textContent = baseTxt + ' ' + Math.floor((Date.now() - t0) / 1000) + 's';
    }, 1000);
    const ctl = new AbortController();
    state.parseCtl = ctl;
    const timer = setTimeout(() => ctl.abort(), 120000);
    try {
      const r = await fetch('/api/parse', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: segs[i] }), signal: ctl.signal,
      });
      clearTimeout(timer); clearInterval(tick);
      const j = await r.json();
      if (!r.ok) throw new Error(j.error || '解析失败');
      let idx = state.shares.findIndex((s) => s.pwd_id === j.pwd_id && (s.pan || 'quark') === (j.pan || 'quark'));
      if (idx >= 0) {
        j.sel = (state.shares[idx] && state.shares[idx].sel instanceof Set) ? state.shares[idx].sel : new Set();
        state.shares[idx] = j;
      } else {
        j.sel = new Set();
        state.shares.push(j);
        idx = state.shares.length - 1;
      }
      lastIdx = idx;
      state.lastLinkText = segs[i];
      okN++;
    } catch (e) {
      clearTimeout(timer); clearInterval(tick);
      errs.push(aborted ? '已取消解析' :
        (e.name === 'AbortError' ? '解析超时（120 秒），请检查网络后重试' : (e.message || '解析失败')));
    }
  }
  state.parseCancel = null;
  state.parseCtl = null;
  els.parseBtn.disabled = false;
  els.parseBtn.textContent = '解析';
  showParseSkeleton(false);
  if (okN) {
    activateShare(lastIdx >= 0 ? lastIdx : state.shareIdx);
    if (segs.length > 1) els.linkInput.value = '';
    if (errs.length) {
      toast('已解析 ' + okN + ' 条，' + errs.length + ' 条失败：' + errs[0], 'err');
    } else {
      toast((segs.length > 1 ? ('已解析 ' + okN + ' 条链接 · 当前：') : '已解析：') +
        state.parsed.stats.files + ' 个文件 · ' + fmtSize(state.parsed.stats.size), 'ok');
    }
  } else {
    const msg = errs[0] || '解析失败';
    reportUiError('parse: ' + msg + ' | link=' + (segs[0] || ''), 'parse');
    toast(msg + ' · ', 'err', { label: '报告此问题', onClick: () => openFeedback('解析失败：' + msg) });
  }
}

els.parseForm.addEventListener('submit', (e) => { e.preventDefault(); doParse(); });

/* ---------- directory browser (Quark-style: click folder to enter) ---------- */
const VID_RE = /\.(mkv|mp4|avi|mov|wmv|flv|rmvb|ts|m4v|webm|mpg|mpeg|3gp|vob|m2ts|asf|ogm|mp2|mpe)$/i;
const ARC_RE = /\.(zip|rar|7z|tar|gz|bz2|xz|iso|cab|tgz|lz4|zst|cpio|arj)$/i;

function fmtDate(ms) {
  if (!ms) return '';
  const d = new Date(ms < 1e12 ? ms * 1000 : ms);
  if (isNaN(d.getTime())) return '';
  const p = (n) => String(n).padStart(2, '0');
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
}

function indexTree(nodes) {
  const all = [];
  let bytes = 0;
  for (const n of nodes) {
    if (n.dir) {
      const sub = walkDir(n.children || []);
      state.dirFiles.set(n.fid, sub.fids);
      state.dirSize.set(n.fid, sub.bytes);
      all.push.apply(all, sub.fids);
      bytes += sub.bytes;
    } else {
      state.fileMap.set(n.fid, n);
      all.push(n.fid);
      bytes += (Number(n.size) || 0);
    }
  }
  return { fids: all, bytes: bytes };
}
function walkDir(nodes) {
  const fids = [];
  let bytes = 0;
  for (const n of nodes) {
    if (n.dir) {
      const sub = walkDir(n.children || []);
      state.dirFiles.set(n.fid, sub.fids);
      state.dirSize.set(n.fid, sub.bytes);
      fids.push.apply(fids, sub.fids);
      bytes += sub.bytes;
    } else {
      state.fileMap.set(n.fid, n);
      fids.push(n.fid);
      bytes += (Number(n.size) || 0);
    }
  }
  return { fids: fids, bytes: bytes };
}

function isSearching() {
  return !!(state.filter.q.trim() || state.filter.kind !== 'all');
}

function matchFile(n) {
  const q = state.filter.q.trim().toLowerCase();
  const kind = state.filter.kind;
  const nm = (n.name || '').toLowerCase();
  if (q && !nm.includes(q)) return false;
  if (kind === 'video' && !VID_RE.test(nm)) return false;
  if (kind === 'archive' && !ARC_RE.test(nm)) return false;
  if (kind === 'big' && !(Number(n.size) >= 1073741824)) return false;
  return true;
}

function currentNodes() {
  if (!state.parsed) return [];
  if (!state.crumbs.length) return state.parsed.tree;
  return state.crumbs[state.crumbs.length - 1].children || [];
}

function enterDir(node) {
  state.crumbs.push({ fid: node.fid, name: node.name, children: node.children || [] });
  renderView(true);
}

function gotoCrumb(idx) {
  state.crumbs = state.crumbs.slice(0, idx);
  renderView(true);
}

function renderCrumbs() {
  const searching = isSearching();
  els.crumbBar.hidden = false;
  els.crumbs.innerHTML = '';
  if (searching) {
    const b = document.createElement('button');
    b.className = 'cur'; b.textContent = '搜索结果';
    els.crumbs.appendChild(b);
    els.crumbBack.disabled = true;
    return;
  }
  const root = document.createElement('button');
  root.textContent = '全部文件';
  if (!state.crumbs.length) root.className = 'cur';
  root.addEventListener('click', () => gotoCrumb(0));
  els.crumbs.appendChild(root);
  state.crumbs.forEach((c, i) => {
    const sep = document.createElement('span');
    sep.className = 'sep'; sep.textContent = '›';
    els.crumbs.appendChild(sep);
    const b = document.createElement('button');
    b.textContent = c.name;
    if (i === state.crumbs.length - 1) b.className = 'cur';
    b.addEventListener('click', () => gotoCrumb(i + 1));
    els.crumbs.appendChild(b);
  });
  els.crumbBack.disabled = state.crumbs.length === 0;
}

function renderParsed() {
  const p = state.parsed;
  els.shareTitle.textContent = p.title || p.pwd_id;
  els.shareTitle.title = p.title || p.pwd_id;
  els.shareSub.textContent = p.stats.files + ' 个文件 · ' + fmtSize(p.stats.size) +
    (p.author ? ' · ' + p.author : '') + (p.stats.truncated ? ' · 目录过多，已截断' : '');
  els.srcMeta.textContent = p.stats.files + ' files · ' + fmtSize(p.stats.size);
  state.fileMap = new Map();
  state.dirFiles = new Map();
  state.dirSize = new Map();
  state.crumbs = [];
  state.allFiles = indexTree(p.tree).fids;
  els.shareInfo.hidden = false;
  els.treeFilter.hidden = false;
  els.srcFoot.hidden = false;
  els.srcEmpty.hidden = true;
  renderView(true);
}

function renderView(animate) {
  if (!state.parsed) return;
  renderCrumbs();
  const searching = isSearching();
  const list = els.fileList;
  list.classList.toggle('anim', !!animate);
  list.innerHTML = '';
  els.listHead.hidden = false;
  list.hidden = false;
  els.srcEmpty.hidden = true;

  let rows;
  if (searching) {
    // flat list of all matching files across the whole share
    rows = [];
    state.fileMap.forEach((n) => { if (matchFile(n)) rows.push({ node: n, dir: false, flat: true }); });
    rows.sort((a, b) => a.node.name.localeCompare(b.node.name, 'zh-CN'));
  } else {
    const nodes = currentNodes();
    const dirs = nodes.filter((n) => n.dir).sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'));
    const files = nodes.filter((n) => !n.dir).sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'));
    rows = dirs.map((n) => ({ node: n, dir: true })).concat(files.map((n) => ({ node: n, dir: false })));
  }

  for (const r of rows) {
    const n = r.node;
    const row = document.createElement('div');
    row.className = 'frow' + (r.dir ? ' dir' : ' file');
    const key = r.dir ? ('d:' + n.fid) : n.fid;
    row.dataset.key = key;
    row.innerHTML =
      '<span class="fcheck"><input type="checkbox" class="cbx" data-key="' + esc(key) + '"></span>' +
      '<span class="fico ' + (r.dir ? 'dir' : 'file') + '">' + (r.dir ? FOLDER_ICO : FILE_ICO) + '</span>' +
      '<span class="fname"></span>' +
      '<span class="fsize">' + (r.dir ? fmtSize(state.dirSize.get(n.fid) || 0) : fmtSize(n.size)) + '</span>' +
      '<span class="fdate">' + fmtDate(n.mtime) + '</span>';
    const nm = row.querySelector('.fname');
    nm.textContent = n.name;
    nm.title = r.dir ? (n.name + '（' + (state.dirFiles.get(n.fid) || []).length + ' 个文件 · ' + fmtSize(state.dirSize.get(n.fid) || 0) + '）') : n.name;
    if (r.flat) {
      const path = document.createElement('span');
      path.className = 'fpath';
      const rp = (n.relpath || '').split('/');
      rp.pop();
      path.textContent = rp.length ? '· ' + rp.join('/') : '';
      nm.appendChild(path);
    }
    row._node = n;
    row._dir = r.dir;
    list.appendChild(row);
  }
  if (!rows.length) {
    list.innerHTML = '<div class="empty" style="height:180px"><div class="empty-title">这里没有文件</div></div>';
  }
  refreshSelection();
}

function visibleFileFids() {
  const s = isSearching();
  if (s) {
    const out = [];
    state.fileMap.forEach((n) => { if (matchFile(n)) out.push(n.fid); });
    return out;
  }
  const cur = state.crumbs[state.crumbs.length - 1];
  return cur ? (state.dirFiles.get(cur.fid) || []) : state.allFiles;
}

function refreshSelection() {
  const sel = state.selected;
  const rows = els.fileList.querySelectorAll('.frow');
  rows.forEach((row) => {
    const cb = row.querySelector('.cbx');
    if (row._dir) {
      const fids = state.dirFiles.get(row._node.fid) || [];
      let cnt = 0;
      for (let i = 0; i < fids.length; i++) if (sel.has(fids[i])) cnt++;
      cb.checked = fids.length > 0 && cnt === fids.length;
      cb.indeterminate = cnt > 0 && cnt < fids.length;
      row.classList.toggle('sel', cb.checked);
    } else {
      const on = sel.has(row.dataset.key);
      cb.checked = on;
      row.classList.toggle('sel', on);
    }
  });
  const vis = visibleFileFids();
  const allSel = vis.length > 0 && vis.every((f) => sel.has(f));
  const partSel = vis.some((f) => sel.has(f));
  [els.headCheck, els.footCheck].forEach((cb) => {
    cb.checked = allSel;
    cb.indeterminate = !allSel && partSel;
  });
  const files = [];
  sel.forEach((f) => { const it = state.fileMap.get(f); if (it) files.push(it); });
  const total = files.reduce((a, f) => a + (f.size || 0), 0);
  els.selInfo.textContent = files.length ? ('已选 ' + files.length + ' 项 · ' + fmtSize(total)) : '未选择文件';
  els.downloadBtn.textContent = files.length
    ? '下载选中 · ' + files.length + ' 项 · ' + fmtSize(total)
    : '下载选中';
  els.downloadBtn.disabled = files.length === 0;
}

els.fileList.addEventListener('change', (e) => {
  const cb = e.target;
  if (!cb.classList.contains('cbx')) return;
  const row = cb.closest('.frow');
  if (!row) return;
  if (row._dir) {
    const fids = state.dirFiles.get(row._node.fid) || [];
    const all = fids.length > 0 && fids.every((f) => state.selected.has(f));
    fids.forEach((f) => { if (all) state.selected.delete(f); else state.selected.add(f); });
  } else {
    if (cb.checked) state.selected.add(row.dataset.key);
    else state.selected.delete(row.dataset.key);
  }
  refreshSelection();
});

els.fileList.addEventListener('click', (e) => {
  if (e.target.closest('input')) return;
  const row = e.target.closest('.frow');
  if (!row) return;
  if (row._dir) {
    enterDir(row._node);
  } else {
    const fid = row.dataset.key;
    if (state.selected.has(fid)) state.selected.delete(fid);
    else state.selected.add(fid);
    refreshSelection();
  }
});

els.crumbBack.addEventListener('click', () => {
  if (state.crumbs.length) gotoCrumb(state.crumbs.length - 1);
});

function toggleSelectAll() {
  const vis = visibleFileFids();
  const all = vis.length > 0 && vis.every((f) => state.selected.has(f));
  vis.forEach((f) => { if (all) state.selected.delete(f); else state.selected.add(f); });
  refreshSelection();
}
els.headCheck.addEventListener('change', toggleSelectAll);
els.footCheck.addEventListener('change', toggleSelectAll);

els.fileSearch.addEventListener('input', () => {
  state.filter.q = els.fileSearch.value;
  renderView();
});
els.filterChips.addEventListener('click', (e) => {
  const chip = e.target.closest('.chip');
  if (!chip) return;
  state.filter.kind = chip.dataset.kind;
  els.filterChips.querySelectorAll('.chip').forEach((c) => c.classList.toggle('active', c === chip));
  renderView();
});

els.selNoneBtn.addEventListener('click', () => {
  state.selected.clear();
  refreshSelection();
});

/* ---------- download ---------- */
els.downloadBtn.addEventListener('click', async () => {
  if (!state.parsed || state.selected.size === 0) return;
  const items = [];
  state.selected.forEach((fid) => {
    const f = state.fileMap.get(fid);
    if (f) items.push({ fid: f.fid, fid_token: f.fid_token || '', pdir_fid: f.pdir_fid || '', name: f.name, size: f.size, relpath: f.relpath });
  });
  let destDir = '';
  if (state.settings && state.settings.ask_dir) {
    els.downloadBtn.disabled = true;
    els.downloadBtn.textContent = '选择保存目录…';
    try {
      const r = await fetch('/api/pick-folder', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ initial: state.settings.dest_dir || '' }),
      });
      const j = await r.json();
      if (!j.path) { refreshSelection(); return; }
      destDir = j.path;
    } catch (_) {
      refreshSelection();
      return;
    }
    els.downloadBtn.textContent = '创建任务…';
  }
  els.downloadBtn.disabled = true;
  try {
    const r = await fetch('/api/tasks', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pan: state.parsed.pan || 'quark', pwd_id: state.parsed.pwd_id,
                             passcode: state.parsed.passcode, stoken: state.parsed.stoken || '',
                             items, dest_dir: destDir }),
    });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || '创建任务失败');
    if (j.warning) toast(j.warning, 'err');
    else toast('已加入队列 ' + j.created.length + ' 项' + (destDir ? ' → ' + destDir : ''), 'ok');
    poll();
  } catch (e) {
    toast(e.message || '创建任务失败', 'err');
  } finally {
    refreshSelection();
  }
});

/* ---------- tasks ---------- */
const ACTIONS = {
  queued: [['top', '置顶'], ['cancel', '取消']],
  signing: [['pause', '暂停'], ['export-links', '导出直链'], ['cancel', '取消']],
  downloading: [['pause', '暂停'], ['export-links', '导出直链'], ['cancel', '取消']],
  verifying: [['cancel', '取消']],
  paused: [['resume', '继续'], ['export-links', '导出直链'], ['top', '置顶'], ['cancel', '取消']],
  done: [['reveal', '打开目录'], ['remove', '移除']],
  error: [['retry', '重试'], ['remove', '移除']],
};

function actionsHtml(t) {
  // NOTE: copy the shared ACTIONS array first — mutating it would append another
  // 「边下边播」button to the template on every re-render (duplicate buttons bug).
  const acts = (ACTIONS[t.status] || []).slice();
  const isVideo = /\.(mp4|mkv|avi|mov|flv|webm|ts|m2ts|rmvb|wmv)$/i.test(t.name || '');
  if (isVideo && ['downloading', 'paused', 'done'].includes(t.status) && !acts.some((a) => a[0] === 'play')) {
    acts.splice(1, 0, ['play', '边下边播']);
  }
  return acts.map((a) => '<button type="button" data-act="' + a[0] + '">' + a[1] + '</button>').join('');
}

function createTaskEl(t) {
  const el = document.createElement('article');
  el.className = 'task';
  el.dataset.id = t.id;
  el.innerHTML =
    '<div class="task-top">' +
      '<label class="task-sel" title="勾选用于批量删除"><input type="checkbox" class="task-chk"></label>' +
      '<div class="task-name"></div>' +
      '<div class="task-status"><span class="dot"></span><span class="st-text"></span></div>' +
      '<div class="task-size mono">' + fmtSize(t.size) + '</div>' +
    '</div>' +
    '<div class="shards">' + SHARD_HTML + '</div>' +
    '<div class="task-stats">' +
      '<span class="t-speed">—</span><span class="t-pct">0%</span>' +
      '<span class="t-amt"></span><span class="t-eta"></span><span class="t-links"></span>' +
    '</div>' +
    '<div class="task-actions"></div>';
  el.querySelector('.task-name').textContent = t.name;
  el.querySelector('.task-name').title = t.path || t.name;
  return el;
}

function updateTaskEl(el, t) {
  const prevSt = el.dataset.status;
  if (prevSt !== t.status) el.dataset.status = t.status;
  const chk = el.querySelector('.task-chk');
  if (chk) chk.checked = state.selectedTasks.has(t.id);
  if (t.status === 'done' && prevSt && prevSt !== 'done') {
    el.classList.remove('done-flash'); void el.offsetWidth; el.classList.add('done-flash');
  }
  const stText = {
    queued: '排队中', signing: '签发直链 ' + t.links + '/' + t.nslots,
    downloading: t.limited ? '下载中 · 限速' : '下载中',
    verifying: '校验中…', paused: '已暂停', done: '已完成',
    error: '出错' + (t.auto_retry_n ? '（自动重试 ' + t.auto_retry_n + '/3）' : ''),
  }[t.status] || t.status;
  el.querySelector('.st-text').textContent = stText;

  const bars = el.querySelectorAll('.shard i');
  const shards = t.shards || [];
  for (let i = 0; i < bars.length; i++) {
    const v = shards[i] || 0;
    bars[i].style.height = (v * 100).toFixed(1) + '%';
  }

  const pct = (t.progress || 0) * 100;
  const shBox = el.querySelector('.shards');
  if (shBox) shBox.style.setProperty('--p', (t.progress || 0).toFixed(4));
  el.querySelector('.t-pct').textContent = pct >= 99.95 ? '100%' : pct.toFixed(1) + '%';
  el.querySelector('.t-amt').textContent = fmtSize(t.bytes_done) + ' / ' + fmtSize(t.size);
  const speedEl = el.querySelector('.t-speed');
  const etaEl = el.querySelector('.t-eta');
  if (t.status === 'downloading' || t.status === 'signing') {
    speedEl.textContent = t.speed > 0 ? fmtSpeed(t.speed) : '—';
    etaEl.textContent = (t.eta && t.eta > 0) ? '剩余 ' + fmtEtaCn(t.eta) : '';
  } else if (t.status === 'done') {
    speedEl.textContent = '完成';
    etaEl.textContent = t.elapsed > 0 ? '耗时 ' + fmtEtaCn(t.elapsed) : '';
  } else {
    speedEl.textContent = '—';
    etaEl.textContent = '';
  }
  el.querySelector('.t-links').textContent = (t.status === 'done' && !t.links)
    ? '本地已存在' : ((t.links || 0) + '/' + t.nslots + ' 直链');

  let errEl = el.querySelector('.t-error');
  if (t.status === 'error' && t.error) {
    if (!errEl) { errEl = document.createElement('span'); errEl.className = 't-error'; el.querySelector('.task-stats').appendChild(errEl); }
    errEl.textContent = t.error;
  } else if (errEl) {
    errEl.remove();
  }

  let mediaEl = el.querySelector('.t-media');
  if (t.status === 'done' && t.media && (t.media.resolution || t.media.duration)) {
    if (!mediaEl) {
      mediaEl = document.createElement('span');
      mediaEl.className = 't-media mono';
      mediaEl.style.cssText = 'font-size:10px;color:var(--text-3);';
      el.querySelector('.task-stats').appendChild(mediaEl);
    }
    const mm = Math.floor((t.media.duration || 0) / 60);
    mediaEl.textContent = [t.media.resolution, t.media.codec, mm ? mm + ' 分钟' : ''].filter(Boolean).join(' · ');
  } else if (mediaEl) mediaEl.remove();

  let shaEl = el.querySelector('.t-sha');
  if (t.status === 'done' && t.sha256) {
    if (!shaEl) {
      shaEl = document.createElement('span');
      shaEl.className = 't-sha mono';
      shaEl.style.cssText = 'font-size:10px;color:var(--text-3);user-select:text;';
      el.querySelector('.task-stats').appendChild(shaEl);
    }
    shaEl.textContent = 'SHA256 ' + t.sha256.slice(0, 16) + '…';
    shaEl.title = t.sha256;
  } else if (shaEl) {
    shaEl.remove();
  }

  const actKey = t.status;
  if (el.dataset.actKey !== actKey) {
    el.dataset.actKey = actKey;
    el.querySelector('.task-actions').innerHTML = actionsHtml(t);
  }
}

/* task finished: the Windows bottom-right toast (Klee icon + voice) is fired by the engine */

function renderPower(power) {
  if (!power) { els.powerBar.hidden = true; return; }
  els.powerBar.hidden = false;
  els.powerText.textContent = power.action === 'shutdown'
    ? '全部下载完成，' + power.left + ' 秒后自动关机'
    : '全部下载完成，' + power.left + ' 秒后自动睡眠';
}

function syncTaskSelection() {
  const tasks = (state.lastSnap && state.lastSnap.tasks) || [];
  const ids = new Set(tasks.map((t) => t.id));
  for (const id of Array.from(state.selectedTasks)) if (!ids.has(id)) state.selectedTasks.delete(id);
  for (const [id, el] of state.taskEls) {
    const chk = el.querySelector('.task-chk');
    if (chk) chk.checked = state.selectedTasks.has(id);
  }
  els.selectAllBtn.textContent =
    tasks.length && state.selectedTasks.size === tasks.length ? '取消全选' : '全选';
  els.batchDelBtn.hidden = state.selectedTasks.size === 0;
  els.batchDelBtn.textContent = '批量删除 (' + state.selectedTasks.size + ')';
}

function renderTasks(snap) {
  const tasks = snap.tasks || [];
  const had = state.prevDone !== null;
  const doneNow = new Set();
  for (const t of tasks) {
    if (t.status === 'done') {
      doneNow.add(t.id);
      if (had && !state.prevDone.has(t.id)) {
        // completion prompt = Windows bottom-right toast with the Klee picture + voice (engine side)
      }
    }
  }
  state.prevDone = doneNow;
  els.queueEmpty.hidden = tasks.length > 0;
  const seen = new Set();
  let prev = null;
  for (const t of tasks) {
    seen.add(t.id);
    let el = state.taskEls.get(t.id);
    if (!el) {
      el = createTaskEl(t);
      state.taskEls.set(t.id, el);
    }
    updateTaskEl(el, t);
    const want = prev ? prev.nextSibling : els.taskList.firstChild;
    if (el !== want) els.taskList.insertBefore(el, want);
    prev = el;
  }
  for (const pair of Array.from(state.taskEls)) {
    if (!seen.has(pair[0])) { pair[1].remove(); state.taskEls.delete(pair[0]); }
  }
  syncTaskSelection();
  els.queueMeta.textContent = tasks.length ? tasks.length + ' 项 · ' + snap.stats.active + ' 活动' : '—';
  els.clearDoneBtn.hidden = !tasks.some((t) => t.status === 'done');
  state.pausedAll = !!snap.paused_all;
  els.pauseAllBtn.textContent = state.pausedAll ? '已全部暂停' : '全部暂停';
  els.pauseAllBtn.classList.toggle('on', state.pausedAll);
  renderPower(snap.power);
  updateStats(snap.stats);
}

function updateStats(st) {
  els.statSpeed.textContent = st.speed > 0 ? fmtSpeed(st.speed) : '0.00 MB/s';
  els.statSpeed.parentElement.classList.toggle('idle', !(st.active > 0));
  els.pulseDot.classList.toggle('on', st.active > 0);
  if (els.sparkWrap) els.sparkWrap.classList.toggle('idle', !(st.active > 0));
  els.statActive.textContent = '活动 ' + st.active;
  els.statLinks.textContent = '直链 ' + st.links;
  els.statConns.textContent = '连接 ' + st.conns;
  els.statDone.textContent = '已下 ' + fmtSize(st.done_bytes);
  els.statDest.textContent = '→ ' + st.dest_dir;
  els.statDest.title = st.dest_dir;
  document.title = st.active > 0 ? 'KLEE · ' + fmtSpeed(st.speed) : 'KLEE — quark engine';
  renderRank(st.speed || 0);
  pushSpeed(st.speed || 0);
}

/* ---------- top-bar speed sparkline (last 60 samples ~ 60 s) ---------- */
const speedHist = [];
function pushSpeed(v) {
  speedHist.push(Number(v) || 0);
  if (speedHist.length > 60) speedHist.shift();
  renderSpark();
}
function renderSpark() {
  if (!els.sparkLine) return;
  const W = 96, H = 26, PAD = 3;
  const n = speedHist.length;
  if (n < 2) { els.sparkLine.setAttribute('d', ''); els.sparkFill.setAttribute('d', ''); return; }
  const mx = Math.max.apply(null, speedHist);
  if (!(mx >= 0.01)) {
    els.sparkLine.setAttribute('d', '');
    els.sparkFill.setAttribute('d', '');
    els.sparkWrap.title = '最近 60 秒速度（暂无下载）';
    return;
  }
  const span = n < 12 ? (n - 1) : 59;
  const pts = [];
  for (let i = 0; i < n; i++) {
    const x = (i / span) * W;
    const y = H - PAD - (speedHist[i] / mx) * (H - PAD * 2);
    pts.push(x.toFixed(1) + ' ' + y.toFixed(1));
  }
  const line = 'M' + pts.join(' L');
  els.sparkLine.setAttribute('d', line);
  els.sparkFill.setAttribute('d', line + ' L' + W + ' ' + H + ' L0 ' + H + ' Z');
  els.sparkWrap.title = '最近 60 秒速度 · 当前 ' + fmtSpeed(speedHist[n - 1]) + ' · 峰值 ' + fmtSpeed(mx);
}

/* ---------- character theme + klee easter egg + speed rank (v1.13.4) ---------- */
function applyTheme(name) {
  const allowed = ['klee', 'raiden', 'nahida', 'zhongli', 'furina'];
  document.documentElement.dataset.theme = allowed.includes(name) ? name : 'klee';
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = { klee: '#fbf6ef', raiden: '#f6f2fb', nahida: '#f2f9f0', zhongli: '#f8f4ec', furina: '#f0f5fb' }[name] || '#fbf6ef';
}
const KLEE_QUOTES = [
  '锵锵——可莉登场！✨',
  '可莉要炸鱼啦！💥',
  '前面的区域，以后再来探索吧～',
  '哒哒哒，最强的小小魔法师！🍀',
  '可莉没有偷偷炸窗户哦！😳',
  '要一起下资源吗？可莉帮你加速～⚡',
  '好吧，可莉承认，是琴团长让我来的……',
  '嗡嗡嗡——下载跑满啦！🎀',
  '可莉的炸弹……啊不，是直链，超多的！',
  '心动了吗？那就多下几个吧～🥳',
];
let kleeQuoteIdx = 0;
function kleeEgg() {
  const q = KLEE_QUOTES[kleeQuoteIdx % KLEE_QUOTES.length];
  kleeQuoteIdx++;
  const r = els.brandIco ? els.brandIco.getBoundingClientRect() : { left: 20, bottom: 60 };
  const b = document.createElement('div');
  b.className = 'klee-bubble';
  b.textContent = q;
  b.style.left = Math.max(8, Math.min(window.innerWidth - 280, r.left)) + 'px';
  b.style.top = (r.bottom + 10) + 'px';
  document.body.appendChild(b);
  setTimeout(() => { b.classList.add('out'); setTimeout(() => b.remove(), 240); }, 2300);
  try {
    if (state.settings && state.settings.sound_on_done !== false) {
      const a = new Audio('/klee_done.wav');
      a.volume = 0.45;
      a.play().catch(() => {});
    }
  } catch (_) {}
}
if (els.brandIco) {
  els.brandIco.title = '点一下有惊喜 🎀';
  els.brandIco.addEventListener('click', () => { if (state.kleeEaster !== false) kleeEgg(); });
}
const RANKS = [
  { min: 0,    txt: '💤 待机', cls: '' },
  { min: 0.1,  txt: '🐢 摸鱼', cls: 'r1' },
  { min: 10,   txt: '🚗 稳健', cls: 'r2' },
  { min: 50,   txt: '🚀 起飞', cls: 'r3' },
  { min: 100,  txt: '⚡ 核爆', cls: 'r4' },
];
let lastRank = -1;
function renderRank(speed) {
  if (!els.sparkRank) return;
  let idx = 0;
  for (let i = 1; i < RANKS.length; i++) if (speed >= RANKS[i].min) idx = i;
  if (idx === lastRank) return;
  lastRank = idx;
  const r = RANKS[idx];
  els.sparkRank.textContent = r.txt;
  els.sparkRank.className = 'spark-rank ' + r.cls;
}

els.taskList.addEventListener('click', async (e) => {
  const b = e.target.closest('button[data-act]');
  if (!b) return;
  const el = b.closest('.task');
  if (!el) return;
  const id = el.dataset.id;
  if (b.dataset.act === 'export-links') {
    openLinkDialog(id);
    return;
  }
  if (b.dataset.act === 'play') {
    try {
      const j = await (await fetch('/api/play', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task_id: id }),
      })).json();
      if (j.ok) toast(j.launched
        ? ('已用 ' + (j.player || '播放器') + ' 打开边下边播' +
           (j.mode === 'remux' ? '（MP4 单连接转码较慢，建议下载更多后再试）' : ''))
        : ('未找到可用播放器，播放地址：' + j.url + '（可粘贴到 PotPlayer / VLC / mpv）'), 'ok');
      else toast(j.error || '暂不可播放', 'err');
    } catch (_) { toast('播放启动失败', 'err'); }
    return;
  }
  b.disabled = true;
  try {
    await fetch('/api/tasks/' + id + '/' + b.dataset.act, { method: 'POST' });
  } catch (_) {}
  poll();
});

/* ---------- poll ---------- */
async function poll() {
  try {
    const r = await fetch('/api/state');
    if (!r.ok) return;
    const snap = await r.json();
    state.lastSnap = snap;
    state.settings = snap.settings || state.settings;
    const sc = state.settings.ui_scale || 100;
    if (state.appliedScale !== sc) { state.appliedScale = sc; applyUiScale(sc); }
    const th = state.settings.theme || 'klee';
    if (state.appliedTheme !== th) { state.appliedTheme = th; applyTheme(th); }
    state.kleeEaster = state.settings.klee_easter !== false;
    if (snap.pending && snap.pending.text) {
      els.linkInput.value = snap.pending.text;
      doParse();
    }
    if (snap.milestone && snap.milestone.ts !== state.lastMilestoneTs) {
      state.lastMilestoneTs = snap.milestone.ts;
      toast('已下载 ' + snap.milestone.pct + '%：' + snap.milestone.name, 'ok');
    }
    renderTasks(snap);
  } catch (_) {}
}
poll();
setInterval(poll, 800);

/* ---------- settings ---------- */
async function openSettings() {
  // Never let the tutorial / update / feedback overlay swallow clicks in Settings
  if (!els.tutMask.hidden) closeTutorial();
  if (!els.updPromptMask.hidden) closeUpdatePrompt();
  if (!els.feedbackMask.hidden) closeFeedback();
  try {
    const r = await fetch('/api/settings');
    const j = await r.json();
    const s = j.settings;
    els.setDest.value = s.dest_dir;
    els.setSlots.value = s.n_slots;
    els.setConns.value = s.conn_per_slot;
    els.setChunk.value = String(s.chunk_mb);
    els.setConc.value = s.max_concurrent;
    els.setAsk.checked = s.ask_dir !== false;
    els.setClip.checked = !!s.clip_watch;
    els.setSound.checked = s.sound_on_done !== false;
    els.setVerify.checked = s.verify_done !== false;
    els.setAutoRetry.checked = s.auto_retry !== false;
    els.setNotify.checked = s.notify_done !== false;
    els.setAutostart.checked = !!s.autostart;
    els.setAutoUpdate.checked = s.auto_check_update !== false;
    els.setAfterAll.value = s.after_all || 'none';
    els.setUiScale.value = String(s.ui_scale || 100);
    els.setTheme.value = s.theme || 'klee';
    els.setKleeEaster.checked = s.klee_easter !== false;
    els.setPet.checked = !!s.pet_enabled;
    els.setMinFree.value = s.min_free_gb != null ? s.min_free_gb : 2;
    els.setSpeedLimit.value = s.speed_limit_mb != null ? s.speed_limit_mb : 0;
    els.setMaxHours.value = s.max_task_hours != null ? s.max_task_hours : 0;
    els.setLimitFrom.value = s.limit_start_hour != null ? s.limit_start_hour : -1;
    els.setLimitTo.value = s.limit_end_hour != null ? s.limit_end_hour : 6;
    els.setLimitMb.value = s.limit_mb != null ? s.limit_mb : 20;
    els.setOrganize.checked = !!s.auto_organize;
    els.setUnzip.checked = !!s.auto_unzip;
    els.setHash.checked = !!s.hash_on_done;
    els.setMilestone.checked = !!s.milestone_notify;
    els.setDedup.checked = s.dedup_check !== false;
    els.setShortFirst.checked = !!s.short_first;
    els.setContextMenu.checked = !!s.context_menu;
    els.setUcCookie.value = s.uc_cookie || '';
    els.setWebhook.value = s.webhook_url || '';
    els.setWebhookEvents.value = s.webhook_events || 'done,error';
    els.setSubInterval.value = s.sub_interval_h || 6;
    els.setRemote.checked = !!s.remote_enabled;
    els.setFsync.checked = !!s.fsync_chunks;
    els.setUnzipArc.checked = !!s.unzip_archive;
    els.setMediaInfo.checked = s.media_info !== false;
    els.setPostCmd.value = s.post_cmd || '';
    els.setPlayPlayer.value = s.play_player || 'auto';
    els.setWatchdog.checked = s.watchdog !== false;
    refreshRemoteUrl();
    startPairCodeTimer();
    applyUiScale(s.ui_scale || 100);
    openModalSmooth(els.settingsMask);
    els.setDest.focus();
  } catch (_) {}
}
function closeSettings() { stopPairCodeTimer(); closeModalSmooth(els.settingsMask); }

els.settingsBtn.addEventListener('click', openSettings);
// Pet switch applies immediately (no need to click 保存), and reflects the real state.
els.setPet.addEventListener('change', async () => {
  const want = els.setPet.checked;
  try {
    const r = await fetch('/api/pet', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enable: want }),
    });
    const j = await r.json();
    els.setPet.checked = !!j.enabled;
    toast(els.setPet.checked ? '像素桌宠已开启' : '像素桌宠已关闭', 'ok');
  } catch (_) {
    els.setPet.checked = !want;
    toast('桌宠切换失败', 'err');
  }
});
els.settingsClose.addEventListener('click', closeSettings);
els.settingsCancel.addEventListener('click', closeSettings);
els.settingsMask.addEventListener('click', (e) => { if (e.target === els.settingsMask) closeSettings(); });
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !els.tutMask.hidden) { closeTutorial(); return; }
  if (e.key === 'Escape' && !els.quitMask.hidden) { closeQuitDialog(); return; }
  if (e.key === 'Escape' && !els.updPromptMask.hidden) { closeUpdatePrompt(); return; }
  if (e.key === 'Escape' && !els.histMask.hidden) { closeHistory(); return; }
  if (e.key === 'Escape' && !els.extMask.hidden) { closeExt(); return; }
  if (e.key === 'Escape' && !els.feedbackMask.hidden) { closeModalSmooth(els.feedbackMask); return; }
  if (e.key === 'Escape' && !els.settingsMask.hidden) { closeSettings(); return; }
  if (e.key === 'Escape' && !els.linkMask.hidden) { closeModalSmooth(els.linkMask); return; }
  if (e.key === 'Escape' && !els.gSearchMask.hidden) { closeModalSmooth(els.gSearchMask); return; }
  if (e.key === 'Escape' && !els.subMask.hidden) { closeModalSmooth(els.subMask); return; }
  const tag = (e.target && e.target.tagName || '').toLowerCase();
  const typing = tag === 'input' || tag === 'textarea' || tag === 'select';
  if (!typing && e.key === 'Backspace' && state.crumbs.length && !isSearching()) {
    e.preventDefault();
    gotoCrumb(state.crumbs.length - 1);
  }
  if (e.target === els.fileSearch && e.key === 'Escape') {
    els.fileSearch.value = ''; state.filter.q = ''; renderView();
  }
});
els.settingsSave.addEventListener('click', async () => {
  const body = {
    dest_dir: els.setDest.value.trim(),
    n_slots: parseInt(els.setSlots.value, 10) || 12,
    conn_per_slot: parseInt(els.setConns.value, 10) || 48,
    chunk_mb: parseInt(els.setChunk.value, 10) || 2,
    max_concurrent: parseInt(els.setConc.value, 10) || 2,
    ask_dir: els.setAsk.checked,
    clip_watch: els.setClip.checked,
    sound_on_done: els.setSound.checked,
    verify_done: els.setVerify.checked,
    auto_retry: els.setAutoRetry.checked,
    notify_done: els.setNotify.checked,
    autostart: els.setAutostart.checked,
    auto_check_update: els.setAutoUpdate.checked,
    after_all: els.setAfterAll.value,
    ui_scale: parseInt(els.setUiScale.value, 10) || 100,
    theme: els.setTheme.value,
    klee_easter: els.setKleeEaster.checked,
    min_free_gb: parseFloat(els.setMinFree.value) || 0,
    speed_limit_mb: parseFloat(els.setSpeedLimit.value) || 0,
    max_task_hours: parseFloat(els.setMaxHours.value) || 0,
    limit_start_hour: parseInt(els.setLimitFrom.value, 10),
    limit_end_hour: parseInt(els.setLimitTo.value, 10) || 0,
    limit_mb: parseFloat(els.setLimitMb.value) || 0,
    auto_organize: els.setOrganize.checked,
    auto_unzip: els.setUnzip.checked,
    hash_on_done: els.setHash.checked,
    milestone_notify: els.setMilestone.checked,
    dedup_check: els.setDedup.checked,
    short_first: els.setShortFirst.checked,
    context_menu: els.setContextMenu.checked,
    uc_cookie: els.setUcCookie.value.trim(),
    webhook_url: els.setWebhook.value.trim(),
    webhook_events: els.setWebhookEvents.value,
    sub_interval_h: parseInt(els.setSubInterval.value, 10) || 6,
    fsync_chunks: els.setFsync.checked,
    unzip_archive: els.setUnzipArc.checked,
    media_info: els.setMediaInfo.checked,
    post_cmd: els.setPostCmd.value.trim(),
    play_player: els.setPlayPlayer.value,
    watchdog: els.setWatchdog.checked,
  };
  const wantPet = els.setPet.checked;
  try {
    const r = await fetch('/api/settings', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!r.ok) throw new Error('保存失败');
    // Always sync the pet: comparing against cached state.settings can miss a
    // toggle when poll() hasn't caught up, leaving the pet running after save.
    try {
      const pr = await fetch('/api/pet', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enable: wantPet }),
      });
      const pj = await pr.json();
      if (!pj.ok) {
        els.setPet.checked = !!pj.enabled;
        if (wantPet) toast('桌宠资源缺失，已保持关闭', 'err');
      }
    } catch (_) {}
    applyTheme(els.setTheme.value);
    closeSettings();
    toast('设置已保存', 'ok');
    refreshRemoteUrl();
    poll();
  } catch (e) {
    toast(e.message || '保存失败', 'err');
  }
});

els.setBrowse.addEventListener('click', async () => {
  try {
    const r = await fetch('/api/pick-folder', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ initial: els.setDest.value.trim() }),
    });
    const j = await r.json();
    if (j.path) els.setDest.value = j.path;
  } catch (_) {}
});

els.testSoundBtn.addEventListener('click', async () => {
  try {
    const r = await fetch('/api/test-sound', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    const j = await r.json();
    toast(j.ok ? '正在播放：锵锵——可莉登场' : '试听失败：音频文件缺失', j.ok ? 'ok' : 'err');
  } catch (_) { toast('试听失败', 'err'); }
});
els.testNotifyBtn.addEventListener('click', async () => {
  try {
    const r = await fetch('/api/test-notify', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    const j = await r.json();
    if (!j.ok) { toast('测试失败：托盘图标未就绪', 'err'); return; }
    toast('已触发完成效果：右下角可莉完成卡片 + 可莉语音', 'ok');
  } catch (_) { toast('测试失败', 'err'); }
});

/* ---------- GitHub Release self-update ---------- */
let updPollTimer = 0;
let updPromptedFor = '';
function renderUpdateStatus(s) {
  const busy = !!(s.checking || s.downloading || s.restarting);
  els.updBadge.hidden = !(s.available && !s.restarting);
  els.updBadge.textContent = s.latest ? ('新版本 ' + s.latest) : '新版本';
  els.checkUpdBtn.disabled = busy;
  els.installUpdBtn.hidden = !(s.available && s.can_install && !s.downloading && !s.restarting);
  els.updBar.hidden = !s.downloading;
  els.updBarFill.style.width = Math.round((s.progress || 0) * 100) + '%';
  els.updNotes.hidden = !(s.available && s.notes);
  if (s.available && s.notes) els.updNotes.textContent = s.notes;
  const cur = 'v' + (s.current || '1.15.6');
  // keep every on-screen version label in sync with the running exe
  const verEl = $('statVer');
  if (verEl) verEl.textContent = cur;
  document.querySelectorAll('.empty-ver, .ver-line').forEach(el => {
    el.textContent = el.textContent.replace(/KLEE v[\d.]+/, 'KLEE ' + cur);
  });
  if (s.restarting) els.updText.textContent = '新版已就绪，正在自动重启…';
  else if (s.downloading) els.updText.textContent = '正在下载 ' + (s.latest || '新版本') + ' · ' + Math.round((s.progress || 0) * 100) + '%';
  else if (s.available) els.updText.textContent = '发现新版本 ' + (s.latest || s.tag) + '（当前 ' + cur + '）';
  else if (s.error) els.updText.textContent = s.error;
  else els.updText.textContent = '当前 ' + cur + ' · 已是最新';
  clearTimeout(updPollTimer);
  if (s.downloading || s.restarting) updPollTimer = setTimeout(refreshUpdateStatus, 400);
  // startup auto-check: prompt once per launch when a new version shows up
  if (s.available && !s.restarting && !s.downloading && s.latest && s.latest !== updPromptedFor && els.settingsMask.hidden && els.updPromptMask.hidden) {
    updPromptedFor = s.latest;
    openUpdatePrompt(s);
  }
}
function openUpdatePrompt(s) {
  els.updPromptTitle.textContent = '发现新版本 ' + (s.latest || s.tag || '');
  els.updPromptLine.textContent = '当前 v' + (s.current || '') + ' → 最新 ' + (s.latest || s.tag || '') + '，更新不改下载目录、不丢任务';
  els.updPromptNotes.textContent = (s.notes || '').trim() || '点「立即更新」下载安装包，校验通过后自动替换并重启，当前下载任务不会丢。';
  els.updPromptGo.disabled = !s.can_install;
  els.updPromptGo.textContent = s.can_install ? '立即更新' : '仅 exe 支持自更新';
  openModalSmooth(els.updPromptMask);
}
function closeUpdatePrompt() { closeModalSmooth(els.updPromptMask); }
els.updPromptLater.addEventListener('click', closeUpdatePrompt);
els.updPromptClose.addEventListener('click', closeUpdatePrompt);
els.updPromptMask.addEventListener('click', (e) => { if (e.target === els.updPromptMask) closeUpdatePrompt(); });
els.updPromptGo.addEventListener('click', async () => {
  els.updPromptGo.disabled = true;
  toast('正在下载新版本，完成后会自动重启…', 'ok');
  try {
    const r = await fetch('/api/update/install', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}'
    });
    const j = await r.json();
    if (!j.ok) {
      els.updPromptGo.disabled = false;
      toast(j.error || '更新失败', 'err');
      refreshUpdateStatus();
      return;
    }
    closeUpdatePrompt();
  } catch (_) {
    els.updPromptGo.disabled = false;
    toast('更新启动失败', 'err');
  }
});
async function refreshUpdateStatus() {
  try {
    const r = await fetch('/api/update/status');
    renderUpdateStatus(await r.json());
  } catch (_) {}
}
refreshUpdateStatus();
setInterval(refreshUpdateStatus, 5000);

els.updBadge.addEventListener('click', () => {
  openSettings();
  try { document.querySelector('.upd-box').scrollIntoView({ block: 'center', behavior: 'smooth' }); } catch (_) {}
});
els.checkUpdBtn.addEventListener('click', async () => {
  els.checkUpdBtn.disabled = true;
  els.updText.textContent = '正在检查 GitHub Release…';
  try {
    const r = await fetch('/api/update/check', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"force":true}'
    });
    const s = await r.json();
    renderUpdateStatus(s);
    if (s.error) toast(s.error, 'err');
    else if (s.available) toast('发现新版本 ' + s.latest + '，可点「立即更新」', 'ok');
    else toast('当前已是最新版本', 'ok');
  } catch (_) { toast('检查更新失败', 'err'); refreshUpdateStatus(); }
});
els.installUpdBtn.addEventListener('click', async () => {
  els.installUpdBtn.disabled = true;
  toast('正在下载新版本，完成后会自动重启…', 'ok');
  try {
    const r = await fetch('/api/update/install', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}'
    });
    const j = await r.json();
    if (!j.ok) {
      els.installUpdBtn.disabled = false;
      toast(j.error || '更新失败', 'err');
      refreshUpdateStatus();
      return;
    }
    refreshUpdateStatus();
  } catch (_) {
    els.installUpdBtn.disabled = false;
    toast('更新启动失败', 'err');
  }
});

/* ---------- 版本选择（安装指定版本 / 回退旧版） ---------- */
let updVersLoaded = false;

function cleanReleaseNotes(md, maxLen) {
  const lines = String(md || '').replace(/\r/g, '').split('\n')
    .map(l => l.replace(/^#{1,6}\s*/, '').replace(/\*\*|__|`/g, '').trim())
    .filter(l => l && !/^sha256\b/i.test(l));
  let out = lines.join('\n');
  if (maxLen && out.length > maxLen) {
    const cut = out.slice(0, maxLen);
    const nl = cut.lastIndexOf('\n');
    out = (nl > maxLen * 0.5 ? cut.slice(0, nl) : cut.replace(/\s+\S*$/, '')) + '…';
  }
  return out;
}

function renderVersionList(data) {
  const list = els.updVersList;
  list.textContent = '';
  const items = data.releases || [];
  if (!items.length) {
    const empty = document.createElement('div');
    empty.className = 'upd-ver-empty';
    empty.textContent = '没有可用的历史版本';
    list.appendChild(empty);
    return;
  }
  items.forEach((it) => {
    const row = document.createElement('div');
    row.className = 'upd-ver' + (it.is_current ? ' is-cur' : '');
    const head = document.createElement('div');
    head.className = 'upd-ver-head';
    const ver = document.createElement('b');
    ver.textContent = it.version || it.tag || '';
    head.appendChild(ver);
    const tag = document.createElement('span');
    tag.className = 'upd-ver-tag ' + (it.is_current ? 'cur' : (it.is_newer ? 'new' : 'old'));
    tag.textContent = it.is_current ? '当前' : (it.is_newer ? '较新' : '旧版');
    head.appendChild(tag);
    const date = document.createElement('span');
    date.className = 'upd-ver-date';
    date.textContent = String(it.published_at || '').slice(0, 10);
    head.appendChild(date);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn-ghost btn-sm upd-ver-go';
    if (it.is_current) {
      btn.textContent = '当前版本';
      btn.disabled = true;
    } else if (!data.can_install) {
      btn.textContent = '需 exe 版';
      btn.disabled = true;
      btn.title = '源码运行不支持自替换';
    } else if (!it.asset_url) {
      btn.textContent = '无安装包';
      btn.disabled = true;
    } else {
      btn.textContent = it.is_newer ? '安装此版本' : '回退到此版本';
      btn.addEventListener('click', () => installRelease(it, btn));
    }
    head.appendChild(btn);
    const notes = document.createElement('div');
    notes.className = 'upd-ver-notes';
    notes.textContent = cleanReleaseNotes(it.notes, 260) || '（该版本未填写更新说明）';
    row.appendChild(head);
    row.appendChild(notes);
    list.appendChild(row);
  });
}

async function loadVersionList(force) {
  els.updVersList.textContent = '';
  const loading = document.createElement('div');
  loading.className = 'upd-ver-empty';
  loading.textContent = '正在获取 GitHub 版本列表…';
  els.updVersList.appendChild(loading);
  try {
    const r = await fetch('/api/update/releases' + (force ? '?force=1' : ''));
    const data = await r.json();
    if (data.ok === false) {
      els.updVersList.textContent = '';
      const err = document.createElement('div');
      err.className = 'upd-ver-empty';
      err.textContent = data.error || '版本列表获取失败';
      els.updVersList.appendChild(err);
      if (force) toast(data.error || '版本列表获取失败', 'err');
      return;
    }
    updVersLoaded = true;
    renderVersionList(data);
  } catch (_) {
    els.updVersList.textContent = '';
    const err = document.createElement('div');
    err.className = 'upd-ver-empty';
    err.textContent = '版本列表获取失败，请检查网络后重试';
    els.updVersList.appendChild(err);
  }
}

async function installRelease(it, btn) {
  const target = it.version || it.tag || '';
  if (!it.is_newer && !confirm('确定回退到 ' + target + ' 吗？当前版本将被替换，下载目录与任务不受影响。')) return;
  btn.disabled = true;
  toast((it.is_newer ? '正在下载 ' : '正在回退到 ') + target + '，完成后会自动重启…', 'ok');
  try {
    const r = await fetch('/api/update/install', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tag: it.tag || target })
    });
    const j = await r.json();
    if (!j.ok) {
      btn.disabled = false;
      toast(j.error || '安装失败', 'err');
      return;
    }
    refreshUpdateStatus();
  } catch (_) {
    btn.disabled = false;
    toast('安装请求失败', 'err');
  }
}

els.updVerBtn.addEventListener('click', () => {
  const show = els.updVers.hidden;
  els.updVers.hidden = !show;
  els.updVerBtn.textContent = show ? '版本选择 ▴' : '版本选择 ▾';
  if (show && !updVersLoaded) loadVersionList(false);
});
els.updVersRefresh.addEventListener('click', () => loadVersionList(true));

els.quitBtn.addEventListener('click', openQuitDialog);

/* ---------- close dialog: 退出 KLEE 还是隐藏到托盘 ---------- */
function openQuitDialog() {
  closeSettings();
  openModalSmooth(els.quitMask);
  try { els.quitTray.focus(); } catch (_) {}
}
function closeQuitDialog() { closeModalSmooth(els.quitMask); }
els.quitClose.addEventListener('click', closeQuitDialog);
els.quitCancel.addEventListener('click', closeQuitDialog);
els.quitMask.addEventListener('click', (e) => { if (e.target === els.quitMask) closeQuitDialog(); });
els.quitTray.addEventListener('click', async () => {
  closeQuitDialog();
  try {
    await fetch('/api/win/hide', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
  } catch (_) {}
});
els.quitExit.addEventListener('click', async () => {
  closeQuitDialog();
  try { await fetch('/api/quit', { method: 'POST' }); } catch (_) {}
  try { window.close(); } catch (_) {}
});

/* ---------- download history ---------- */
let histClearTimer = null;
function resetHistClearBtn() {
  els.histClear.classList.remove('armed');
  els.histClear.textContent = '清空历史';
}
async function openHistory() {
  openModalSmooth(els.histMask);
  els.histSearch.value = '';
  resetHistClearBtn();
  await loadHistory();
  try { els.histSearch.focus(); } catch (_) {}
}
function closeHistory() { closeModalSmooth(els.histMask); }
async function loadHistory() {
  try {
    const r = await fetch('/api/history');
    const j = await r.json();
    state.history = j.items || [];
  } catch (_) { state.history = state.history || []; }
  renderHistory();
}
function renderHistory() {
  const all = state.history || [];
  const q = (els.histSearch.value || '').trim().toLowerCase();
  const items = all.filter((h) => !q ||
    (h.name || '').toLowerCase().includes(q) ||
    (h.relpath || '').toLowerCase().includes(q) ||
    (h.dest_dir || '').toLowerCase().includes(q));
  els.histNote.textContent = all.length
    ? ('共 ' + all.length + ' 条' + (q ? ' · 匹配 ' + items.length + ' 条' : ''))
    : '';
  if (!items.length) {
    els.histList.innerHTML = '<div class="hist-empty">' + (q ? '没有匹配的历史记录' : '还没有下载历史，下载完成的任务会记在这里') + '</div>';
    return;
  }
  els.histList.innerHTML = '';
  items.forEach((h) => {
    const row = document.createElement('div');
    row.className = 'hist-row';
    const main = document.createElement('div');
    main.className = 'hist-main';
    const nm = document.createElement('div');
    nm.className = 'hist-name'; nm.textContent = h.name || '(未命名)'; nm.title = h.path || h.name || '';
    const sub = document.createElement('div');
    sub.className = 'hist-sub mono';
    sub.textContent = fmtSize(h.size) + ' · ' + fmtDate((h.ts || 0) * 1000) +
      (h.elapsed > 0 ? ' · 耗时 ' + fmtEtaCn(h.elapsed) : '') +
      (h.dest_dir ? ' · ' + h.dest_dir : '') +
      (h.relpath && h.relpath !== h.name ? ' · ' + h.relpath : '');
    sub.title = sub.textContent;
    main.appendChild(nm); main.appendChild(sub);

    const acts = document.createElement('div');
    acts.className = 'hist-acts';
    const mk = (label, title) => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'text-btn'; b.textContent = label; b.title = title || label;
      return b;
    };
    const bOpen = mk('打开目录', '在资源管理器中定位该文件');
    const bRedo = mk('重新下载', '重新解析并加入下载队列');
    const bLink = mk('复制链接', '复制分享链接');
    bOpen.addEventListener('click', async () => {
      try {
        const r = await fetch('/api/history/reveal', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: h.id }) });
        const j = await r.json();
        if (!j.ok) toast(j.error || '文件已不存在', 'err');
      } catch (_) { toast('操作失败', 'err'); }
    });
    bRedo.addEventListener('click', async () => {
      bRedo.disabled = true;
      try {
        const r = await fetch('/api/history/redownload', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: h.id }) });
        const j = await r.json();
        if (j.created && j.created.length) {
          toast('已重新加入队列', 'ok');
          closeHistory();
          poll();
        } else {
          toast(j.error || '没有新任务：该文件可能已在队列中', 'err');
        }
      } catch (_) { toast('操作失败', 'err'); }
      bRedo.disabled = false;
    });
    bLink.addEventListener('click', async () => {
      const host = h.pan === 'uc' ? 'drive.uc.cn' : 'pan.quark.cn';
      const url = 'https://' + host + '/s/' + (h.pwd_id || '') + (h.passcode ? ('?pwd=' + h.passcode) : '');
      try { await navigator.clipboard.writeText(url); toast('已复制分享链接', 'ok'); }
      catch (_) { toast(url, 'ok'); }
    });
    acts.appendChild(bOpen); acts.appendChild(bRedo); acts.appendChild(bLink);
    row.appendChild(main); row.appendChild(acts);
    els.histList.appendChild(row);
  });
}
els.histBtn.addEventListener('click', openHistory);
els.histClose.addEventListener('click', closeHistory);
els.histDone.addEventListener('click', closeHistory);
els.histMask.addEventListener('click', (e) => { if (e.target === els.histMask) closeHistory(); });
els.histSearch.addEventListener('input', renderHistory);
els.histClear.addEventListener('click', async () => {
  if (!els.histClear.classList.contains('armed')) {
    els.histClear.classList.add('armed');
    els.histClear.textContent = '再点一次确认清空';
    clearTimeout(histClearTimer);
    histClearTimer = setTimeout(resetHistClearBtn, 3000);
    return;
  }
  clearTimeout(histClearTimer);
  resetHistClearBtn();
  try { await fetch('/api/history/clear', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); } catch (_) {}
  state.history = [];
  renderHistory();
  toast('历史已清空', 'ok');
});

els.clearDoneBtn.addEventListener('click', async () => {
  try { await fetch('/api/tasks/clear-done', { method: 'POST' }); } catch (_) {}
  poll();
});

els.taskList.addEventListener('change', (e) => {
  const chk = e.target.closest('.task-chk');
  if (!chk) return;
  const el = chk.closest('.task');
  if (!el) return;
  if (chk.checked) state.selectedTasks.add(el.dataset.id);
  else state.selectedTasks.delete(el.dataset.id);
  syncTaskSelection();
});

els.pauseAllBtn.addEventListener('click', async () => {
  try {
    await fetch('/api/pause-all', { method: 'POST' });
    toast('已全部暂停，队列不会再自动启动', 'ok');
  } catch (_) {}
  poll();
});

els.resumeAllBtn.addEventListener('click', async () => {
  try {
    await fetch('/api/resume-all', { method: 'POST' });
    toast('已全部开始', 'ok');
  } catch (_) {}
  poll();
});

els.selectAllBtn.addEventListener('click', () => {
  const all = Array.from(state.taskEls.keys());
  if (state.selectedTasks.size === all.length && all.length) state.selectedTasks.clear();
  else state.selectedTasks = new Set(all);
  syncTaskSelection();
});

els.batchDelBtn.addEventListener('click', async () => {
  const ids = Array.from(state.selectedTasks);
  if (!ids.length) return;
  if (ids.length > 3 && !confirm('确定要删除选中的 ' + ids.length + ' 个任务吗？正在下载的文件会一并取消并删除半截文件。')) return;
  try {
    const r = await fetch('/api/tasks/batch-delete', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ids }),
    });
    const j = await r.json();
    toast('已删除 ' + (j.removed || 0) + ' 个任务', 'ok');
  } catch (_) {}
  state.selectedTasks.clear();
  poll();
});

els.powerCancel.addEventListener('click', async () => {
  try { await fetch('/api/cancel-power', { method: 'POST' }); } catch (_) {}
  renderPower(null);
  toast('已取消自动关机/睡眠', 'ok');
});

els.installExtBtn.addEventListener('click', async () => {
  try {
    const r = await fetch('/api/install-extension', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
    });
    const j = await r.json();
    if (!j.ok) { toast('释放扩展文件失败', 'err'); return; }
    closeSettings();
    els.extPath.value = j.path || '';
    els.extState.textContent = '扩展文件已释放成功' +
      (j.dir_opened ? '，并已打开所在文件夹' : '') +
      (j.opened ? '、Edge 扩展页' : '') + '。';
    openModalSmooth(els.extMask);
  } catch (_) {
    toast('操作失败', 'err');
  }
});
function closeExt() { closeModalSmooth(els.extMask); }
els.extClose.addEventListener('click', closeExt);
els.extDone.addEventListener('click', closeExt);
els.extMask.addEventListener('click', (e) => { if (e.target === els.extMask) closeExt(); });
els.extCopy.addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(els.extPath.value);
    toast('路径已复制', 'ok');
  } catch (_) {
    els.extPath.select();
    document.execCommand('copy');
    toast('路径已复制', 'ok');
  }
});
els.extReopen.addEventListener('click', async () => {
  try {
    const r = await fetch('/api/install-extension', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
    });
    const j = await r.json();
    toast(j.opened ? '已重新打开 Edge 扩展页' : '未能打开扩展页，请手动访问 edge://extensions', j.opened ? 'ok' : 'err');
  } catch (_) {}
});

document.addEventListener('dragover', (e) => e.preventDefault());
/* 顶栏「粘贴」：读剪贴板 → 填入输入框；识别到分享链接直接解析 */
els.linkPasteBtn.addEventListener('click', async () => {
  let t = '';
  try {
    t = await navigator.clipboard.readText();
  } catch (_) {
    toast('读取剪贴板失败：点一下输入框按 Ctrl+V', 'err');
    els.linkInput.focus();
    return;
  }
  t = (t || '').trim();
  if (!t) {
    toast('剪贴板是空的', 'err');
    els.linkInput.focus();
    return;
  }
  els.linkInput.value = t;
  els.linkInput.focus();
  if (/(?:pan\.quark\.cn|drive\.uc\.cn|fast\.uc\.cn)\/s\/[0-9a-zA-Z]+/.test(t)) {
    doParse();
  } else {
    toast('已粘贴到输入框');
  }
});

document.addEventListener('drop', (e) => {
  e.preventDefault();
  const text = (e.dataTransfer.getData('text/uri-list') || e.dataTransfer.getData('text/plain') || '').trim();
  if (text && extractShareSegments(text).length) {
    els.linkInput.value = text;
    doParse();
  }
});

const _initText = new URLSearchParams(location.search).get('text');
if (_initText) {
  els.linkInput.value = _initText;
  doParse();
}

/* ---------- frameless window controls + tray ---------- */
async function winApi(act) {
  try { await fetch('/api/win/' + act, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); }
  catch (_) {}
}
els.winMinBtn.addEventListener('click', () => winApi('min'));
els.winMaxBtn.addEventListener('click', () => winApi('max'));
els.winTrayBtn.addEventListener('click', () => winApi('hide'));
/* close button: open the custom quit / hide-to-tray dialog */
els.winCloseBtn.addEventListener('click', openQuitDialog);
/* drag the window by the top bar, except on interactive controls */
els.topbar.addEventListener('mousedown', (e) => {
  if (e.button !== 0) return;
  if (e.target.closest('input, button, form, .win-btns, .icon-btn')) return;
  winApi('drag');
});
els.topbar.addEventListener('dblclick', (e) => {
  if (e.target.closest('input, button, form, .win-btns, .icon-btn')) return;
  winApi('max');
});

/* ---------- v1.8: UI scale, presets, auto-select, link export, self-test, global search ---------- */
function applyUiScale(pct) {
  const n = Math.max(90, Math.min(150, Number(pct) || 100));
  document.body.style.zoom = n === 100 ? '' : String(n / 100);
}
function preset(slots, conns) {
  els.setSlots.value = slots;
  els.setConns.value = conns;
  toast('已选预设 ' + slots + '×' + conns + ' = ' + (slots * conns) + ' 连接（点保存生效）', 'ok');
}
$('presetEco').addEventListener('click', () => preset(6, 24));
$('presetStd').addEventListener('click', () => preset(12, 48));
$('presetFull').addEventListener('click', () => preset(20, 64));

function applyAutoRule(rule) {
  state.selected.clear();
  if (rule && rule !== 'none') {
    const SMALL_EXT = /\.(nfo|txt|url|jpg|jpeg|png|webp|sfv|md|db|sample)$/i;
    for (const fid of state.allFiles) {
      const f = state.fileMap.get(fid);
      if (!f) continue;
      const sz = Number(f.size) || 0;
      const isVideo = /\.(mp4|mkv|avi|mov|flv|webm|ts|m2ts|rmvb|wmv)$/i.test(f.name || '');
      let ok = false;
      if (rule === 'video') ok = isVideo;
      else if (rule === 'big') ok = sz >= 1073741824;
      else if (rule === 'video_big') ok = isVideo && sz >= 1073741824;
      else if (rule === 'no_small') ok = sz >= 104857600 && !SMALL_EXT.test(f.name || '');
      if (ok) state.selected.add(fid);
    }
  }
  refreshSelection();
}
els.autoRule.addEventListener('change', () => {
  applyAutoRule(els.autoRule.value);
  toast(els.autoRule.value === 'none' ? '已关闭自动勾选' : '已按规则自动勾选', 'ok');
});

async function openLinkDialog(tid) {
  state.linkTaskId = tid;
  state.linkFormat = 'aria2';
  els.linkFormats.querySelectorAll('.chip').forEach((c) => c.classList.toggle('active', c.dataset.fmt === 'aria2'));
  els.linkText.value = '正在读取直链…';
  openModalSmooth(els.linkMask);
  await loadLinkText();
}
async function loadLinkText() {
  try {
    const r = await fetch('/api/export-links', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ task_id: state.linkTaskId, format: state.linkFormat }),
    });
    const j = await r.json();
    els.linkText.value = j.text || j.error || '导出失败';
  } catch (_) { els.linkText.value = '导出失败'; }
}
els.linkFormats.addEventListener('click', (e) => {
  const c = e.target.closest('.chip');
  if (!c) return;
  state.linkFormat = c.dataset.fmt;
  els.linkFormats.querySelectorAll('.chip').forEach((x) => x.classList.toggle('active', x === c));
  loadLinkText();
});
els.linkClose.addEventListener('click', () => { closeModalSmooth(els.linkMask); });
els.linkMask.addEventListener('click', (e) => { if (e.target === els.linkMask) closeModalSmooth(els.linkMask); });
els.linkCopy.addEventListener('click', async () => {
  try { await navigator.clipboard.writeText(els.linkText.value); toast('已复制到剪贴板', 'ok'); }
  catch (_) { els.linkText.select(); document.execCommand('copy'); toast('已复制', 'ok'); }
});
els.linkDownload.addEventListener('click', () => {
  const blob = new Blob([els.linkText.value], { type: 'text/plain;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'KLEE-links-' + state.linkFormat + '.txt';
  a.click();
  URL.revokeObjectURL(a.href);
});

function downloadJson(text, filename) {
  const blob = new Blob([text], { type: 'application/json;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}
els.exportSettingsBtn.addEventListener('click', async () => {
  try {
    const j = await (await fetch('/api/settings/export')).json();
    downloadJson(j.json, 'KLEE-settings.json');
    toast('设置已导出', 'ok');
  } catch (_) { toast('导出失败', 'err'); }
});
els.importSettingsBtn.addEventListener('click', () => els.importSettingsFile.click());
els.importSettingsFile.addEventListener('change', async () => {
  const f = els.importSettingsFile.files && els.importSettingsFile.files[0];
  if (!f) return;
  try {
    const txt = await f.text();
    const r = await fetch('/api/settings/import', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ json: txt }),
    });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || '导入失败');
    toast('设置已导入，点「保存」确认当前面板', 'ok');
    openSettings();
  } catch (e) { toast(e.message || '导入失败', 'err'); }
  els.importSettingsFile.value = '';
});
els.exportHistoryBtn.addEventListener('click', async () => {
  try {
    const j = await (await fetch('/api/history/export')).json();
    downloadJson(j.json, 'KLEE-history.json');
    toast('历史已导出', 'ok');
  } catch (_) { toast('导出失败', 'err'); }
});
els.openLogsBtn.addEventListener('click', async () => {
  try {
    const j = await (await fetch('/api/logs/open', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
    })).json();
    if (!j.ok) toast('日志文件夹打开失败', 'err');
  } catch (_) { toast('日志文件夹打开失败', 'err'); }
});

els.selfTestBtn.addEventListener('click', async () => {
  els.selfTestBtn.disabled = true;
  els.selfTestResult.hidden = false;
  els.selfTestResult.textContent = '正在逐层自检…';
  try {
    const j = await (await fetch('/api/self-test', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
    })).json();
    els.selfTestResult.textContent = (j.items || []).map((x) =>
      (x.ok === true ? '✓ ' : x.ok === false ? '✗ ' : '· ') + x.step +
      (x.ms != null ? ' · ' + x.ms + 'ms' : '') +
      (x.free_gb != null ? ' · 剩余 ' + x.free_gb + ' GB' : '') +
      (x.error ? ' · ' + x.error : '')
    ).join('\n');
  } catch (_) { els.selfTestResult.textContent = '自检请求失败'; }
  els.selfTestBtn.disabled = false;
});

/* ---------- feedback / diagnostic report (v1.13.6) ---------- */
let diagText = '';
async function reportUiError(msg, source) {
  try {
    await fetch('/api/ui-error', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: String(msg || '').slice(0, 500), source: source || 'js' }),
    });
  } catch (_) {}
}

function currentShareLink() {
  if (state.lastLinkText) return state.lastLinkText;
  const s = state.parsed || state.shares[state.shareIdx];
  if (!s || !s.pwd_id) return '';
  const host = (s.pan === 'uc') ? 'drive.uc.cn' : 'pan.quark.cn';
  return 'https://' + host + '/s/' + s.pwd_id;
}

async function generateDiagnosis(silent) {
  els.diagBtn.disabled = true;
  els.diagBtn.textContent = '生成中…';
  try {
    const r = await fetch('/api/diagnose', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        note: (els.diagNote.value || '').trim(),
        selftest: true,
        include_link: !!els.diagIncludeLink.checked,
        link: currentShareLink(),
      }),
    });
    const j = await r.json();
    diagText = j.report || '';
    els.diagReport.textContent = diagText;
    els.diagReport.hidden = false;
    if (!silent) toast('诊断报告已生成（已自动脱敏）', 'ok');
    return diagText;
  } catch (_) {
    if (!silent) toast('生成诊断报告失败', 'err');
    return '';
  } finally {
    els.diagBtn.disabled = false;
    els.diagBtn.textContent = '重新生成';
  }
}

async function copyDiagnosis() {
  const txt = diagText || await generateDiagnosis(true);
  if (!txt) return false;
  try {
    await navigator.clipboard.writeText(txt);
    toast('诊断报告已复制，可直接粘贴发送给作者', 'ok');
    return true;
  } catch (_) {
    const ta = document.createElement('textarea');
    ta.value = txt; ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (__) {}
    ta.remove();
    toast(ok ? '诊断报告已复制' : '复制失败，请手动选中报告文本复制', ok ? 'ok' : 'err');
    return ok;
  }
}

async function openIssue() {
  const txt = diagText || await generateDiagnosis(true);
  if (!txt) return;
  const title = encodeURIComponent('[KLEE v' + (state.settings.current || '1.13.6') + '] 问题反馈');
  const base = 'https://github.com/jianxinli212-svg/KLEE/issues/new?labels=bug&title=' + title;
  const bodyParam = encodeURIComponent(txt);
  const long = base.length + bodyParam.length > 7000;
  if (long) {
    await copyDiagnosis();
    toast('报告较长，已复制到剪贴板；打开页面后直接 Ctrl+V 粘贴', 'ok');
  }
  window.open(base + (long ? '' : '&body=' + bodyParam), '_blank');
}

function openFeedback(presetNote) {
  if (presetNote) els.diagNote.value = presetNote;
  diagText = '';
  openModalSmooth(els.feedbackMask);
  generateDiagnosis(true);
}
function closeFeedback() { closeModalSmooth(els.feedbackMask); }

els.diagBtn.addEventListener('click', () => generateDiagnosis(false));
els.copyDiagBtn.addEventListener('click', copyDiagnosis);
els.issueBtn.addEventListener('click', openIssue);
els.diagIncludeLink.addEventListener('change', () => { diagText = ''; generateDiagnosis(true); });
els.feedbackBtn.addEventListener('click', () => openFeedback());
els.openFeedbackFromSettingsBtn.addEventListener('click', () => { closeSettings(); openFeedback(); });
els.feedbackClose.addEventListener('click', closeFeedback);
els.feedbackMask.addEventListener('click', (e) => { if (e.target === els.feedbackMask) closeFeedback(); });

window.addEventListener('error', (e) => {
  const msg = (e.message || '未知错误') + ' @ ' + String(e.filename || '').split('/').pop() + ':' + (e.lineno || 0);
  reportUiError(msg, 'js');
  toast('检测到界面异常，已记录 · ', 'err', { label: '报告此问题', onClick: () => openFeedback('界面异常：' + msg) });
});
window.addEventListener('unhandledrejection', (e) => {
  const r = e.reason;
  const msg = 'Promise rejection: ' + ((r && r.message) || String(r));
  reportUiError(msg, 'promise');
  toast('检测到异步异常，已记录 · ', 'err', { label: '报告此问题', onClick: () => openFeedback('异步异常：' + msg) });
});

function openGlobalSearch() {
  openModalSmooth(els.gSearchMask);
  els.gSearchInput.value = '';
  renderGlobalSearch('');
  setTimeout(() => els.gSearchInput.focus(), 30);
}
function renderGlobalSearch(q) {
  q = (q || '').trim().toLowerCase();
  const out = [];
  for (const s of state.shares) {
    if (!q || (s.title || '').toLowerCase().includes(q) || (s.pwd_id || '').toLowerCase().includes(q)) {
      out.push('<div class="hist-row" data-gs="share" data-idx="' + state.shares.indexOf(s) + '">' +
        '<div class="hist-main"><div class="hist-name">[分享] ' + esc(s.title || s.pwd_id) + '</div>' +
        '<div class="hist-sub">' + (s.stats ? s.stats.files + ' 个文件 · ' + fmtSize(s.stats.size) : '') + '</div></div></div>');
    }
  }
  for (const t of (state.lastSnap && state.lastSnap.tasks) || []) {
    if (!q || (t.name || '').toLowerCase().includes(q)) {
      out.push('<div class="hist-row" data-gs="task" data-id="' + esc(t.id) + '">' +
        '<div class="hist-main"><div class="hist-name">[队列] ' + esc(t.name) + '</div>' +
        '<div class="hist-sub">' + fmtSize(t.size) + ' · ' + esc(t.status) + '</div></div></div>');
    }
  }
  for (const h of state.history) {
    if (!q || (h.name || '').toLowerCase().includes(q) || (h.path || '').toLowerCase().includes(q)) {
      out.push('<div class="hist-row" data-gs="hist" data-id="' + esc(h.id) + '">' +
        '<div class="hist-main"><div class="hist-name">[历史] ' + esc(h.name) + '</div>' +
        '<div class="hist-sub">' + fmtSize(h.size) + ' · ' + fmtDate((h.ts || 0) * 1000) + '</div></div></div>');
    }
  }
  els.gSearchList.innerHTML = out.join('') || '<div class="hist-empty">没有匹配结果</div>';
  els.gSearchNote.textContent = '找到 ' + out.length + ' 条结果';
}
els.gSearchBtn.addEventListener('click', openGlobalSearch);
els.gSearchClose.addEventListener('click', () => { closeModalSmooth(els.gSearchMask); });
els.gSearchDone.addEventListener('click', () => { closeModalSmooth(els.gSearchMask); });
els.gSearchInput.addEventListener('input', () => renderGlobalSearch(els.gSearchInput.value));
els.gSearchList.addEventListener('click', async (e) => {
  const row = e.target.closest('.hist-row');
  if (!row) return;
  if (row.dataset.gs === 'share') {
    activateShare(Number(row.dataset.idx));
    closeModalSmooth(els.gSearchMask);
  } else if (row.dataset.gs === 'hist') {
    await fetch('/api/history/reveal', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: row.dataset.id }),
    });
    toast('已定位文件', 'ok');
  } else if (row.dataset.gs === 'task') {
    const t = (state.lastSnap && state.lastSnap.tasks || []).find((x) => x.id === row.dataset.id);
    if (t) { await fetch('/api/tasks/' + t.id + '/reveal', { method: 'POST' }); toast('已定位文件', 'ok'); }
  }
});

/* ---------- v1.9: subscriptions, remote console, queue import/export ---------- */
let pairCodeTimer = null;
function startPairCodeTimer() {
  stopPairCodeTimer();
  pairCodeTimer = setInterval(refreshRemoteUrl, 5000);
}
function stopPairCodeTimer() {
  if (pairCodeTimer) { clearInterval(pairCodeTimer); pairCodeTimer = null; }
}
async function refreshRemoteUrl() {
  try {
    const j = await (await fetch('/api/remote/pair')).json();
    const on = !!j.url;
    els.setRemote.checked = on;
    els.remoteGuide.hidden = on;
    els.remoteUrlRow.hidden = !on;
    els.remoteQrRow.hidden = !on;
    if (els.remoteUrl.value !== (j.url || '')) els.remoteUrl.value = j.url || '';
    const qr = j.qr_svg || '';
    if (els.remoteQr.dataset.sig !== qr) {
      els.remoteQr.dataset.sig = qr;
      els.remoteQr.innerHTML = qr;
    }
    if (els.pairCodeVal) {
      const code = j.pair_code || '';
      els.pairCodeVal.textContent = code ? (code.slice(0, 3) + ' ' + code.slice(3)) : '------';
    }
    if (els.pairCodeTtl) {
      const t = Number(j.pair_code_ttl) || 0;
      els.pairCodeTtl.textContent = on ? ('5 分钟自动换 · 剩 ' + Math.max(0, Math.ceil(t / 60)) + ' 分钟') : '';
    }
  } catch (_) {
    els.remoteGuide.hidden = false;
    els.remoteUrlRow.hidden = true;
    els.remoteQrRow.hidden = true;
  }
}
async function toggleRemote(enable) {
  try {
    const r = await fetch('/api/settings', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ remote_enabled: enable }),
    });
    if (!r.ok) throw new Error('fail');
    await refreshRemoteUrl();
    toast(enable ? '手机遥控已开启，扫码即可配对' : '手机遥控已关闭', 'ok');
  } catch (_) { toast('切换手机遥控失败', 'err'); refreshRemoteUrl(); }
}
els.copyRemoteUrl.addEventListener('click', async () => {
  try { await navigator.clipboard.writeText(els.remoteUrl.value); toast('局域网地址已复制', 'ok'); }
  catch (_) { els.remoteUrl.select(); document.execCommand('copy'); toast('已复制', 'ok'); }
});
els.setRemote.addEventListener('change', () => toggleRemote(els.setRemote.checked));
els.enableRemoteBtn.addEventListener('click', () => toggleRemote(true));

async function openSubs() {
  openModalSmooth(els.subMask);
  await renderSubs();
}
async function renderSubs() {
  try {
    const j = await (await fetch('/api/subs')).json();
    const items = j.items || [];
    els.subList.innerHTML = items.map((s) =>
      '<div class="hist-row" data-sub="' + esc(s.id) + '">' +
      '<div class="hist-main"><div class="hist-name">' + esc(s.title || s.pwd_id) +
      (s.pan === 'uc' ? ' <span class="field-sub">[UC]</span>' : '') + '</div>' +
      '<div class="hist-sub mono">' + (s.file_count || 0) + ' 个文件 · 上次扫描 ' +
      fmtDate((s.last_scan || 0) * 1000) + ' · ' + esc(s.url || '') + '</div></div>' +
      '<button class="btn-ghost btn-sm" data-sub-remove="' + esc(s.id) + '" type="button">移除</button></div>'
    ).join('') || '<div class="hist-empty">还没有订阅，粘贴分享链接添加即可</div>';
  } catch (_) { els.subList.innerHTML = ''; }
}
els.subBtn.addEventListener('click', openSubs);
els.subClose.addEventListener('click', () => { closeModalSmooth(els.subMask); });
els.subDone.addEventListener('click', () => { closeModalSmooth(els.subMask); });
els.subMask.addEventListener('click', (e) => { if (e.target === els.subMask) closeModalSmooth(els.subMask); });
els.subAddBtn.addEventListener('click', async () => {
  const text = els.subInput.value.trim();
  if (!text) return;
  els.subAddBtn.disabled = true;
  try {
    const r = await fetch('/api/subs/add', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || '添加失败');
    els.subInput.value = '';
    toast('已订阅：' + (j.item && j.item.title || text), 'ok');
    await renderSubs();
  } catch (e) { toast(e.message || '订阅失败', 'err'); }
  els.subAddBtn.disabled = false;
});
els.subList.addEventListener('click', async (e) => {
  const b = e.target.closest('button[data-sub-remove]');
  if (!b) return;
  try {
    await fetch('/api/subs/remove', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: b.dataset.subRemove }),
    });
    toast('已移除订阅', 'ok');
    await renderSubs();
  } catch (_) {}
});
els.subScanBtn.addEventListener('click', async () => {
  els.subScanBtn.disabled = true;
  try {
    const j = await (await fetch('/api/subs/scan', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ force: true }),
    })).json();
    toast('扫描 ' + j.scanned + ' 个订阅，新增 ' + j.added + ' 个任务' +
      (j.errors && j.errors.length ? '，' + j.errors.length + ' 个失败' : ''), j.errors && j.errors.length ? 'err' : 'ok');
    await renderSubs();
    poll();
  } catch (_) { toast('扫描失败', 'err'); }
  els.subScanBtn.disabled = false;
});
els.exportQueueBtn.addEventListener('click', async () => {
  try {
    const j = await (await fetch('/api/queue/export')).json();
    downloadJson(j.json, 'KLEE-queue.json');
    toast('队列已导出', 'ok');
  } catch (_) { toast('导出失败', 'err'); }
});
els.importQueueBtn.addEventListener('click', () => els.importQueueFile.click());
els.importQueueFile.addEventListener('change', async () => {
  const f = els.importQueueFile.files && els.importQueueFile.files[0];
  if (!f) return;
  try {
    const txt = await f.text();
    const j = await (await fetch('/api/queue/import', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ json: txt }),
    })).json();
    toast('已导入 ' + (j.imported || 0) + ' 个任务', 'ok');
    poll();
  } catch (e) { toast('导入失败', 'err'); }
  els.importQueueFile.value = '';
});

/* ---------- tutorial / onboarding ---------- */
const TUT_KEY = 'klee_tutorial_seen_v1';
let tutStep = 0;

function setTutStep(i) {
  const tabs = Array.from(els.tutTabs.querySelectorAll('.tut-tab'));
  const max = tabs.length - 1;
  const prevStep = tutStep;
  tutStep = Math.max(0, Math.min(max, i));
  if (els.tutVideo && tutStep !== 6 && !els.tutVideo.paused) els.tutVideo.pause();
  tabs.forEach((b, idx) => b.classList.toggle('active', idx === tutStep));
  els.tutSlides.querySelectorAll('.tut-slide').forEach((s, idx) => {
    s.hidden = idx !== tutStep;
    s.classList.remove('from-left', 'from-right');
    if (!s.hidden) {
      const dir = idx > prevStep ? 'from-right' : (idx < prevStep ? 'from-left' : '');
      if (dir) s.classList.add(dir);
    }
  });
  els.tutDots.innerHTML = tabs.map((_, idx) =>
    '<button type="button" class="tut-dot' + (idx === tutStep ? ' active' : '') + '" data-dot="' + idx + '" tabindex="-1"></button>'
  ).join('');
  els.tutPrev.disabled = tutStep === 0;
  els.tutPrev.style.visibility = tutStep === 0 ? 'hidden' : 'visible';
  els.tutNext.textContent = tutStep === max ? '开始使用' : '下一步';
}

function openTutorial(step) {
  if (!els.settingsMask.hidden) closeSettings();
  if (!els.updPromptMask.hidden) closeUpdatePrompt();
  if (!els.feedbackMask.hidden) closeFeedback();
  openModalSmooth(els.tutMask);
  setTutStep(typeof step === 'number' ? step : 0);
}

function closeTutorial() {
  if (els.tutVideo && !els.tutVideo.paused) els.tutVideo.pause();
  closeModalSmooth(els.tutMask);
  try { localStorage.setItem(TUT_KEY, '1'); } catch (_) {}
}
if (els.tutChapters) {
  els.tutChapters.addEventListener('click', (e) => {
    const b = e.target.closest('.tut-chap');
    if (!b || !els.tutVideo) return;
    els.tutVideo.currentTime = parseFloat(b.dataset.t) || 0;
    els.tutVideo.play().catch(() => {});
  });
}

els.helpBtn.addEventListener('click', () => { closeSettings(); openTutorial(0); });
els.helpFromSettingsBtn.addEventListener('click', () => { closeSettings(); openTutorial(0); });
els.tutClose.addEventListener('click', closeTutorial);
els.tutPrev.addEventListener('click', () => setTutStep(tutStep - 1));
els.tutNext.addEventListener('click', () => {
  const max = els.tutTabs.querySelectorAll('.tut-tab').length - 1;
  if (tutStep >= max) closeTutorial();
  else setTutStep(tutStep + 1);
});
els.tutTabs.addEventListener('click', (e) => {
  const b = e.target.closest('.tut-tab');
  if (b) setTutStep(parseInt(b.dataset.step, 10) || 0);
});
els.tutDots.addEventListener('click', (e) => {
  const d = e.target.closest('[data-dot]');
  if (d) setTutStep(parseInt(d.dataset.dot, 10) || 0);
});
els.tutMask.addEventListener('click', (e) => { if (e.target === els.tutMask) closeTutorial(); });

setTimeout(() => {
  try {
    const otherOpen = !els.settingsMask.hidden || !els.updPromptMask.hidden || !els.feedbackMask.hidden;
    if (otherOpen) {
      localStorage.setItem(TUT_KEY, '1');   // don't pop over a modal the user already opened
    } else if (!localStorage.getItem(TUT_KEY) && !location.search.includes('no_tut=1')) {
      openTutorial(0);
    }
  } catch (_) {}
}, 650);


/* ---------- visual polish: smooth modal transitions & parse skeleton ---------- */
function openModalSmooth(mask) {
  if (!mask) return;
  if (mask._ct) { clearTimeout(mask._ct); mask._ct = null; }
  mask.classList.remove('closing');
  mask.hidden = false;
}

function closeModalSmooth(mask) {
  if (!mask || mask.hidden) return;
  if (mask._ct) { clearTimeout(mask._ct); mask._ct = null; }
  mask.classList.add('closing');
  mask._ct = setTimeout(() => {
    mask.hidden = true;
    mask.classList.remove('closing');
    mask._ct = null;
  }, 170);
}

function showParseSkeleton(show) {
  if (!els.skelWrap) return;
  if (show) {
    els.skelWrap.hidden = false;
    els.srcEmpty.hidden = true;
    if (!state.parsed) els.fileList.hidden = true;
  } else {
    els.skelWrap.hidden = true;
    if (!state.parsed) els.srcEmpty.hidden = false;
  }
}

/* live theme preview while choosing in settings */
if (els.setTheme) els.setTheme.addEventListener('change', () => applyTheme(els.setTheme.value));
