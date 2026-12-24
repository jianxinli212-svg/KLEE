# -*- coding: utf-8 -*-
"""KLEE engine — Quark share download engine.

* Anonymous Quark share API (token / detail / rich_text preview): no account, no parser site.
* Multi-link chunked downloader: N signed links x M long-lived connections, chunked ranges,
  resumable via per-task state files.
"""
from __future__ import annotations

import http.client
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "quark-cloud-drive/3.20.0 Chrome/112.0.5615.165 Electron/24.1.3.8 Safari/537.36 Channel/pckk_other_ch")
API_HDRS = {
    "User-Agent": UA,
    "Content-Type": "application/json;charset=UTF-8",
    "Referer": "https://pan.quark.cn/",
    "Origin": "https://pan.quark.cn",
    "Accept": "application/json, text/plain, */*",
}
API_ROOT = "https://drive-pc.quark.cn/1/clouddrive"
API_H5 = "https://drive.quark.cn/1/clouddrive"

APP_DIR = os.path.dirname(os.path.abspath(__file__))
LOCALAPPDATA = os.environ.get("LOCALAPPDATA") or APP_DIR
DATA_DIR = os.path.join(LOCALAPPDATA, "KLEE")
STATE_DIR = os.path.join(DATA_DIR, "state")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
TASKS_PATH = os.path.join(DATA_DIR, "tasks.json")
HISTORY_PATH = os.path.join(DATA_DIR, "history.json")

DEFAULT_SETTINGS = {
    "dest_dir": os.path.join(os.path.expanduser("~"), "Downloads", "KLEE"),
    "n_slots": 12,
    "conn_per_slot": 48,
    "chunk_mb": 2,
    "max_concurrent": 2,
    "ask_dir": True,
    "clip_watch": False,      # watch clipboard for quark share links
    "sound_on_done": True,    # play a chime when a download finishes
    "after_all": "none",      # none | sleep | shutdown, once all queued tasks finish
    "verify_done": True,      # size check + random spot-check against the CDN after finishing
    "auto_retry": True,       # auto re-queue errored tasks (up to 3 times)
    "notify_done": True,      # Windows tray notification when a task finishes
    "autostart": False,       # start silently in tray with Windows
    "auto_check_update": True, # check GitHub Release for a new version periodically
}

def _play_done_sound() -> bool:
    """Play the bundled Klee 'join the team' clip when a download completes.
    assets/klee_done.wav (converted from 可莉语音 69.加入队伍·其二) lives in the
    PyInstaller bundle under sys._MEIPASS, or next to the sources."""
    p = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "assets", "klee_done.wav")
    if not os.path.isfile(p):
        return False
    try:
        import winsound
        winsound.PlaySound(p, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except Exception:
        return False


AUTO_RETRY_MAX = 3
AUTO_RETRY_DELAY = 15        # seconds between auto retries
STALL_TIMEOUT = 90           # no-progress seconds while downloading -> error


def apply_autostart(enable: bool) -> bool:
    """Write/remove HKCU Run entry so KLEE starts silently in the tray."""
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                             winreg.KEY_SET_VALUE)
        try:
            if enable:
                if getattr(sys, "frozen", False):
                    cmd = '"%s" --no-open' % sys.executable
                else:
                    cmd = '"%s" "%s" --no-open' % (sys.executable, os.path.join(APP_DIR, "app.py"))
                winreg.SetValueEx(key, "KLEE", 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, "KLEE")
                except FileNotFoundError:
                    pass
            return True
        finally:
            winreg.CloseKey(key)
    except Exception:
        return False

POWER_DELAY = 30  # seconds of grace before sleep/shutdown, cancellable


class QuarkError(Exception):
    pass


# --------------------------------------------------------------------------- quark api

def http_json(url: str, method: str = "GET", body=None, timeout: int = 25):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=API_HDRS, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        try:
            txt = e.read().decode("utf-8", "replace")[:200]
        except Exception:
            txt = ""
        raise QuarkError("HTTP %s %s" % (e.code, txt))


def parse_link(text: str):
    """Extract (pwd_id, passcode) from a share URL or a whole pasted share blob."""
    t = (text or "").strip()
    m = re.search(r"pan\.quark\.cn/s/([0-9a-zA-Z]+)", t)
    if not m:
        raise QuarkError("没有识别到夸克分享链接（应为 pan.quark.cn/s/xxxx）")
    pwd_id = m.group(1)
    passcode = ""
    m2 = re.search(r"[?&]pwd=([A-Za-z0-9]+)", t)
    if m2:
        passcode = m2.group(1)
    else:
        m3 = re.search(r"(?:提取码|密码|口令)\s*[:：=]?\s*([A-Za-z0-9]{4,8})", t)
        if m3:
            passcode = m3.group(1)
    return pwd_id, passcode


def quark_token(pwd_id: str, passcode: str = ""):
    j = http_json(API_ROOT + "/share/sharepage/token?pr=ucpro&fr=pc", "POST",
                  {"pwd_id": pwd_id, "passcode": passcode or ""})
    if j.get("code") != 0:
        raise QuarkError(j.get("message") or j.get("msg") or "token 获取失败 code=%s" % j.get("code"))
    d = j.get("data") or {}
    return {
        "stoken": d.get("stoken") or "",
        "title": d.get("title") or "",
        "author": ((d.get("author") or {}).get("nick_name") or ""),
    }


def quark_detail(pwd_id: str, stoken: str, pdir_fid: str = "0", page: int = 1, size: int = 100):
    qs = urllib.parse.urlencode({
        "pr": "ucpro", "fr": "pc", "pwd_id": pwd_id, "stoken": stoken,
        "pdir_fid": pdir_fid, "force": "0", "_page": page, "_size": size,
        "_fetch_banner": "1", "_fetch_share": "1", "_fetch_total": "1",
        "_sort": "file_type:asc,file_name:asc",
    })
    j = http_json(API_ROOT + "/share/sharepage/detail?" + qs)
    if j.get("code") != 0:
        raise QuarkError(j.get("message") or j.get("msg") or "detail 失败 code=%s" % j.get("code"))
    data = j.get("data") or {}
    meta = j.get("metadata") or data.get("metadata") or {}
    return data.get("list") or [], int(meta.get("_total") or 0)


def quark_sign(pwd_id: str, stoken: str, fid: str, fid_token: str):
    """Anonymous H5 preview endpoint -> public CDN download url."""
    qs = urllib.parse.urlencode({
        "fid": fid, "fid_token": fid_token or "", "fr": "h5", "pr": "ucpro",
        "pwd_id": pwd_id, "stoken": stoken,
    })
    j = http_json(API_H5 + "/share/sharepage/rich_text/preview?" + qs)
    url = (j.get("data") or {}).get("download_url")
    if not url:
        raise QuarkError(j.get("message") or j.get("msg") or "签直链失败 code=%s" % j.get("code"))
    return url


def find_fid_token(pwd_id: str, stoken: str, pdir_fid: str, fid: str) -> str:
    """Re-fetch share_fid_token for one file inside a directory (bound to current stoken)."""
    if not pdir_fid:
        return ""
    page = 1
    while True:
        lst, total = quark_detail(pwd_id, stoken, pdir_fid, page)
        for it in lst:
            if it.get("fid") == fid and not _is_dir(it):
                return it.get("share_fid_token") or ""
        if page * len(lst) >= total or not lst:
            return ""
        page += 1
        time.sleep(0.05)


def _is_dir(it) -> bool:
    return bool(it.get("dir") or it.get("is_dir") or (it.get("file_type") == 0 and not it.get("size")))


def build_tree(pwd_id: str, stoken: str, max_dirs: int = 80, max_depth: int = 6):
    """Recursively walk the share and return (tree, stats)."""
    from concurrent.futures import ThreadPoolExecutor

    stats = {"dirs": 0, "files": 0, "size": 0, "truncated": False}
    lock = threading.Lock()

    def list_all(pdir_fid):
        items, page = [], 1
        while True:
            lst, total = quark_detail(pwd_id, stoken, pdir_fid, page)
            items.extend(lst)
            if page * len(lst) >= total or not lst:
                break
            page += 1
            time.sleep(0.08)
        return items

    def walk(pdir_fid, relpath, depth):
        items = list_all(pdir_fid)
        nodes = []
        for it in items:
            name = it.get("file_name") or "?"
            path = (relpath + "/" + name) if relpath else name
            mtime = it.get("mtime") or it.get("ctime") or 0
            if _is_dir(it):
                nodes.append({"fid": it["fid"], "name": name, "dir": True, "size": 0,
                              "mtime": mtime,
                              "fid_token": it.get("share_fid_token") or "", "relpath": path,
                              "pdir_fid": pdir_fid, "children": []})
            else:
                sz = int(it.get("size") or 0)
                nodes.append({"fid": it["fid"], "name": name, "dir": False, "size": sz,
                              "mtime": mtime,
                              "fid_token": it.get("share_fid_token") or "", "relpath": path,
                              "pdir_fid": pdir_fid})
                with lock:
                    stats["files"] += 1
                    stats["size"] += sz
        dirs = [n for n in nodes if n["dir"]]
        if dirs and depth < max_depth:
            with lock:
                allowed = max(0, max_dirs - stats["dirs"])
                take = dirs[:allowed]
                stats["dirs"] += len(take)
                if len(dirs) > allowed:
                    stats["truncated"] = True
            if take:
                with ThreadPoolExecutor(max_workers=min(6, len(take))) as ex:
                    futs = {ex.submit(walk, n["fid"], n["relpath"], depth + 1): n for n in take}
                    for fut, n in futs.items():
                        try:
                            n["children"] = fut.result()
                        except Exception as e:  # keep tree usable even if a sub dir fails
                            n["children"] = []
                            n["error"] = str(e)[:120]
            for n in dirs[len(take):]:
                n["truncated"] = True
        return nodes

    tree = walk("0", "", 0)
    return tree, stats


# --------------------------------------------------------------------------- downloader

def _safe_seg(seg: str) -> str:
    bad = '<>:"/\\|?*'
    out = "".join(("_" if c in bad else c) for c in seg).strip()
    return out or "unnamed"


def safe_relpath(relpath: str) -> str:
    parts = [p for p in (relpath or "").replace("\\", "/").split("/") if p and p not in (".", "..")]
    return "/".join(_safe_seg(p) for p in parts) or "unnamed"


def fetch_range(url: str, start: int, end: int, holder: dict, timeout: int = 150):
    """One Range request over a kept-alive connection; rebuilds connection on error."""
    sp = urllib.parse.urlsplit(url)
    host = sp.netloc
    path = sp.path + ("?" + sp.query if sp.query else "")
    expect = end - start + 1
    conn = holder.get("conn")
    if conn is None or holder.get("url") != url:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        conn = http.client.HTTPSConnection(host, timeout=timeout)
        holder["conn"] = conn
        holder["url"] = url
    h = {"User-Agent": UA, "Range": "bytes=%d-%d" % (start, end), "Accept": "*/*"}
    try:
        conn.request("GET", path, headers=h)
        r = conn.getresponse()
        if r.status != 206:
            raise RuntimeError("status=%s" % r.status)
        data = r.read()
        r.close()
        if len(data) != expect:
            raise RuntimeError("short %d/%d" % (len(data), expect))
        return data
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        holder["conn"] = None
        holder["url"] = None
        raise


class DownloadTask:
    def __init__(self, mgr: "Manager", spec: dict):
        self.mgr = mgr
        self.id = spec.get("id") or uuid.uuid4().hex[:10]
        self.pwd_id = spec["pwd_id"]
        self.passcode = spec.get("passcode", "")
        self.stoken = spec.get("stoken", "")
        self.fid = spec["fid"]
        self.fid_token = spec.get("fid_token", "")
        self.pdir_fid = spec.get("pdir_fid") or ""
        self.name = spec["name"]
        self.relpath = spec.get("relpath") or self.name
        self.size = int(spec["size"])
        self.dest_dir = spec.get("dest_dir") or mgr.settings["dest_dir"]
        self.path = os.path.join(self.dest_dir, *safe_relpath(self.relpath).split("/"))
        self.state_path = os.path.join(STATE_DIR, self.id + ".json")

        self.status = spec.get("status") or "queued"
        self.error = spec.get("error") or ""
        self.done = set(spec.get("done") or [])
        self.lock = threading.Lock()
        self.slot_lock = threading.Lock()
        self.bytes_done = 0
        self.speed = 0.0
        self._last_b = 0
        self._last_t = time.time()
        self.failed_chunks = 0

        self.n_slots = int(mgr.settings["n_slots"])
        self.conn_per_slot = int(mgr.settings["conn_per_slot"])
        self.chunk = int(mgr.settings["chunk_mb"]) * 1024 * 1024
        self.nchunk = max(1, (self.size + self.chunk - 1) // self.chunk)

        self.stop_flag = threading.Event()
        self.active_secs = float(spec.get("active_secs") or 0.0)   # accumulated running time (excl. pauses)
        self.run_since = 0.0
        self.slots = []          # [{"url","lock","refresh_at"}]
        self.q = None
        self.inflight = 0
        self.threads = []
        self._holders = []
        self._save_counter = 0
        self._state_dirty = False
        self.slow_since = 0.0
        self._last_progress_t = time.time()
        self.auto_retry_n = int(spec.get("auto_retry_n") or 0)
        self.error_at = 0.0

    # ---- persistence
    def to_spec(self):
        return {
            "id": self.id, "pwd_id": self.pwd_id, "passcode": self.passcode,
            "stoken": self.stoken, "fid": self.fid, "fid_token": self.fid_token,
            "pdir_fid": self.pdir_fid, "name": self.name, "relpath": self.relpath,
            "size": self.size, "dest_dir": self.dest_dir, "status": self.status,
            "error": self.error, "auto_retry_n": self.auto_retry_n,
            "active_secs": round(self.active_secs, 1),
        }

    def save_state(self):
        try:
            os.makedirs(STATE_DIR, exist_ok=True)
            with self.lock:
                snap = sorted(self.done)
            tmp = self.state_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"done": snap, "status": self.status}, f)
            os.replace(tmp, self.state_path)
        except Exception:
            pass

    # ---- lifecycle
    def start(self):
        if self.status in ("downloading", "signing", "verifying"):
            return
        if self.status == "done":
            return
        self.error = ""
        # fresh stop event for THIS run: threads from an earlier run hold their own
        # reference, so a quick pause->resume can't revive them
        self.stop_flag = threading.Event()
        if not self.run_since:
            self.run_since = time.time()
        self.slow_since = 0.0
        self._last_progress_t = time.time()
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        # preallocate target file; if its size differs from the spec, old chunks are invalid
        try:
            cur = os.path.getsize(self.path) if os.path.exists(self.path) else -1
        except OSError:
            cur = -1
        if cur != self.size:
            with open(self.path, "wb") as f:
                f.truncate(self.size)
            self.done.clear()
            self.bytes_done = 0
        else:
            self.bytes_done = min(self.size, len(self.done) * self.chunk)

        self.nchunk = max(1, (self.size + self.chunk - 1) // self.chunk)
        self.q = queue.Queue()
        todo = [i for i in range(self.nchunk) if i not in self.done]
        for i in todo:
            self.q.put(i)
        self.inflight = 0
        self.failed_chunks = 0
        if len(self.done) >= self.nchunk:
            self._finish()
            return
        self.status = "signing" if len(self.slots) < self.n_slots else "downloading"
        self._last_t = time.time()
        self._last_b = self.bytes_done
        self._launch()

    def _launch(self):
        stop = self.stop_flag
        ts = []
        if len(self.slots) < self.n_slots:
            ts.append(threading.Thread(target=self._signer_loop, args=(stop,), daemon=True))
        nthreads = self.n_slots * self.conn_per_slot
        q = self.q
        for wid in range(nthreads):
            ts.append(threading.Thread(target=self._worker, args=(wid, stop, q), daemon=True))
        self.threads = ts
        for t in ts:
            t.start()

    @staticmethod
    def _reap(threads):
        me = threading.current_thread()
        for t in threads:
            if t is not me:
                t.join(timeout=3.0)

    def _accumulate_time(self):
        if self.run_since:
            self.active_secs += max(0.0, time.time() - self.run_since)
            self.run_since = 0.0

    def pause(self):
        if self.status not in ("downloading", "signing", "queued"):
            return
        self._accumulate_time()
        self.stop_flag.set()
        self.status = "paused"
        self.speed = 0.0
        self._close_conns()
        threads = self.threads
        self.threads = []
        self.save_state()
        self.mgr.save_tasks()
        # join the workers off the request path so the pause button reacts instantly
        threading.Thread(target=self._reap, args=(threads,), daemon=True).start()

    def resume(self):
        if self.status not in ("paused", "error"):
            return
        self.status = "queued"
        self.mgr.schedule()
        self.mgr.save_tasks()

    def cancel(self):
        self._accumulate_time()
        self.stop_flag.set()
        self._close_conns()
        threads = self.threads
        self.threads = []
        self.status = "canceled"
        threading.Thread(target=self._cancel_cleanup, args=(threads,), daemon=True).start()

    def _cancel_cleanup(self, threads):
        me = threading.current_thread()
        for t in threads:
            if t is not me:
                t.join(timeout=3.0)
        for p in (self.path, self.state_path):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass

    def _finish(self):
        with self.lock:
            all_done = len(self.done) >= self.nchunk
        if not all_done:
            return
        if self.status in ("done", "verifying"):
            return
        self.speed = 0.0
        if self.mgr.settings.get("verify_done", True):
            self.status = "verifying"
            threading.Thread(target=self._verify_then_done, daemon=True).start()
            return
        self._mark_done()

    def _mark_done(self):
        if self.stop_flag.is_set() or self.status == "canceled":
            return
        self._accumulate_time()
        self.status = "done"
        self.speed = 0.0
        self.error = ""
        self.save_state()
        self.mgr.on_task_finished(self)

    def _fail(self, msg):
        if self.stop_flag.is_set() or self.status == "canceled":
            return
        self._accumulate_time()
        self.status = "error"
        self.error = (msg or "下载出错")[:160]
        self.error_at = time.time()
        self.speed = 0.0
        self.save_state()
        self.mgr.on_task_error(self)

    def _verify_then_done(self):
        try:
            ok, err = self._verify()
        except Exception as e:
            ok, err = False, "校验异常：%s" % e
        if self.stop_flag.is_set() or self.status != "verifying":
            return
        if ok:
            self._mark_done()
        else:
            self._fail(err)

    def _verify(self):
        """Size check + 3 random 64 KiB spot checks against a freshly signed link."""
        try:
            if os.path.getsize(self.path) != self.size:
                return False, "校验失败：文件大小不符"
        except OSError:
            return False, "校验失败：文件不存在"
        if self.size <= 0:
            return True, ""
        try:
            url = self._sign_one()
        except Exception:
            return True, ""          # cannot re-sign right now; size already matched
        try:
            import random
            with open(self.path, "rb") as f:
                for _ in range(3):
                    span = min(65536, self.size)
                    start = random.randint(0, self.size - span)
                    end = start + span - 1
                    holder = {"conn": None, "url": None}
                    try:
                        data = fetch_range(url, start, end, holder)
                    finally:
                        c = holder.get("conn")
                        if c is not None:
                            try:
                                c.close()
                            except Exception:
                                pass
                    f.seek(start)
                    if f.read(span) != data:
                        return False, "校验失败：抽样数据不一致 @%d" % start
        except Exception:
            return True, ""          # network hiccup during spot check -> don't fail the file
        return True, ""

    def _close_conns(self):
        for h in list(self._holders):
            c = h.get("conn")
            if c is not None:
                try:
                    c.close()
                except Exception:
                    pass

    # ---- signing
    def _refresh_session(self):
        """Re-token and re-fetch the per-file share_fid_token (both are session-bound)."""
        try:
            info = quark_token(self.pwd_id, self.passcode)
            self.stoken = info["stoken"]
            tok = find_fid_token(self.pwd_id, self.stoken, self.pdir_fid, self.fid)
            if tok:
                self.fid_token = tok
            return True
        except Exception as e:
            self.error = str(e)[:160]
            return False

    def _sign_one(self):
        if not self.stoken:
            if not self._refresh_session():
                raise QuarkError(self.error or "no stoken")
        try:
            return quark_sign(self.pwd_id, self.stoken, self.fid, self.fid_token)
        except Exception:
            # stoken/fid_token expired or session-bound mismatch -> refresh once and retry
            if not self._refresh_session():
                raise
            return quark_sign(self.pwd_id, self.stoken, self.fid, self.fid_token)

    def _signer_loop(self, stop=None):
        stop = stop or self.stop_flag
        fails = 0
        while not stop.is_set():
            with self.slot_lock:
                if len(self.slots) >= self.n_slots:
                    break
            try:
                url = self._sign_one()
                with self.slot_lock:
                    self.slots.append({"url": url, "lock": threading.Lock(),
                                       "refresh_at": 0.0, "at": time.time()})
                fails = 0
            except Exception as e:
                fails += 1
                self.error = str(e)[:160]
                if fails >= 8 and not self.slots:
                    # share dead / API refusing: surface as error so auto-retry can kick in
                    self._fail("签发直链失败：" + (self.error or "未知错误"))
                    stop.set()
                    return
                time.sleep(1.2)
                continue
            time.sleep(1.05)
        with self.slot_lock:
            if len(self.slots) >= self.n_slots and self.status == "signing":
                self.status = "downloading"

    def _get_slot(self, idx, stop=None):
        stop = stop or self.stop_flag
        while not stop.is_set():
            with self.slot_lock:
                if idx < len(self.slots):
                    return self.slots[idx]
            time.sleep(0.1)
        return None

    def _refresh_slot(self, idx):
        with self.slot_lock:
            if idx >= len(self.slots):
                return
            s = self.slots[idx]
        with s["lock"]:
            if time.time() - s["refresh_at"] < 2.0:
                return
            s["refresh_at"] = time.time()
            try:
                url = self._sign_one()
                s["url"] = url
                s["at"] = time.time()
            except Exception:
                pass

    # ---- workers
    def _worker(self, wid, stop=None, q=None):
        stop = stop or self.stop_flag
        if q is None:
            q = self.q
        slot_idx = wid % self.n_slots
        holder = {"conn": None, "url": None}
        self._holders.append(holder)
        fd = None
        try:
            while not stop.is_set():
                s = self._get_slot(slot_idx, stop)
                if s is None:
                    return
                with self.lock:
                    if len(self.done) >= self.nchunk:
                        return
                try:
                    idx = q.get(timeout=0.5)
                except queue.Empty:
                    with self.lock:
                        if len(self.done) + self.inflight >= self.nchunk:
                            return
                    continue
                with self.lock:
                    self.inflight += 1
                start = idx * self.chunk
                end = min(self.size, start + self.chunk) - 1
                expect = end - start + 1
                ok = False
                for attempt in range(10):
                    if stop.is_set():
                        break
                    url = s["url"]
                    try:
                        data = fetch_range(url, start, end, holder)
                        if fd is None:
                            fd = os.open(self.path, os.O_RDWR | getattr(os, "O_BINARY", 0))
                        os.lseek(fd, start, 0)
                        mv = memoryview(data)
                        w = 0
                        while w < expect:
                            n = os.write(fd, mv[w:])
                            if n <= 0:
                                raise OSError("write failed")
                            w += n
                        ok = True
                        break
                    except Exception:
                        if stop.is_set():
                            break
                        self._refresh_slot(slot_idx)
                        time.sleep(min(0.4 + attempt * 0.6, 5.0))
                if ok:
                    with self.lock:
                        self.done.add(idx)
                        self.inflight -= 1
                        self.bytes_done += expect
                        self._save_counter += 1
                        need_save = self._save_counter % 20 == 0
                    if need_save:
                        self.save_state()
                else:
                    with self.lock:
                        self.inflight -= 1
                        self.failed_chunks += 1
                    if stop.is_set():
                        q.put(idx)
                        return
                    q.put(idx)
                    time.sleep(1.0)
        finally:
            if holder.get("conn") is not None:
                try:
                    holder["conn"].close()
                except Exception:
                    pass
            try:
                self._holders.remove(holder)
            except ValueError:
                pass
            if fd is not None:
                try:
                    os.close(fd)
                except Exception:
                    pass

    # ---- snapshot for UI
    def snapshot(self):
        with self.lock:
            ndone = len(self.done)
            bdone = self.bytes_done
            shards = self._shards(ndone)
        total = self.nchunk
        elapsed = self.active_secs + ((time.time() - self.run_since) if self.run_since else 0.0)
        return {
            "id": self.id, "name": self.name, "relpath": self.relpath, "size": self.size,
            "status": self.status, "error": self.error,
            "elapsed": round(elapsed, 1),
            "done_chunks": ndone, "total_chunks": total,
            "progress": (ndone / total) if total else 0.0,
            "bytes_done": bdone, "speed": round(self.speed / 1048576, 2),
            "limited": bool(self.slow_since and (time.time() - self.slow_since) > 20),
            "eta": round(max(0.0, (self.size - bdone) / self.speed), 1) if (self.speed > 0 and bdone < self.size) else 0,
            "links": len(self.slots), "nslots": self.n_slots,
            "conn_per_slot": self.conn_per_slot, "chunk_mb": self.chunk // (1024 * 1024),
            "path": self.path, "shards": shards,
            "auto_retry_n": self.auto_retry_n,
        }

    def _shards(self, ndone):
        """64-segment completion profile of the chunk map, for the UI bars."""
        SEG = 64
        out = []
        for i in range(SEG):
            a = i * self.nchunk // SEG
            b = max(a + 1, (i + 1) * self.nchunk // SEG)
            b = min(b, self.nchunk)
            tot = b - a
            cnt = 0
            for j in range(a, b):
                if j in self.done:
                    cnt += 1
            out.append((cnt / tot) if tot > 0 else 0.0)
        return out


class Manager:
    def __init__(self):
        os.makedirs(STATE_DIR, exist_ok=True)
        os.makedirs(DATA_DIR, exist_ok=True)
        self.settings = dict(DEFAULT_SETTINGS)
        self._load_settings()
        self.tasks = {}
        self.order = []
        self.sessions = {}
        self.last_seen = time.time()
        self.pending = None
        self.on_quick = None   # injected by server: open UI window when needed
        self.on_notify = None  # injected by server: Windows tray notification (title, msg)
        self.last_notify_path = ""
        self.history = []
        self._load_history()
        self._clip_last = ""
        self._power_at = 0.0
        self._power_action = ""
        self._power_armed = False
        self._lock = threading.RLock()
        self._load_tasks()
        if self.settings.get("autostart"):
            apply_autostart(True)   # keep the registry path in sync after an exe move
        threading.Thread(target=self._ticker, daemon=True).start()
        threading.Thread(target=self._clip_watcher, daemon=True).start()

    # ---- settings
    def _load_settings(self):
        try:
            if os.path.exists(SETTINGS_PATH):
                with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                    self.settings.update(json.load(f))
        except Exception:
            pass
        for k in ("n_slots", "conn_per_slot", "chunk_mb", "max_concurrent"):
            try:
                self.settings[k] = max(1, int(self.settings[k]))
            except Exception:
                self.settings[k] = DEFAULT_SETTINGS[k]

    def update_settings(self, patch: dict):
        for k in ("dest_dir", "n_slots", "conn_per_slot", "chunk_mb", "max_concurrent"):
            if k in patch and patch[k] not in (None, ""):
                if k == "dest_dir":
                    self.settings[k] = str(patch[k])
                else:
                    try:
                        self.settings[k] = max(1, int(patch[k]))
                    except Exception:
                        pass
        if "ask_dir" in patch:
            self.settings["ask_dir"] = bool(patch["ask_dir"])
        if "clip_watch" in patch:
            self.settings["clip_watch"] = bool(patch["clip_watch"])
            if self.settings["clip_watch"]:
                self._clip_last = self._read_clipboard()  # avoid firing on stale content
        if "sound_on_done" in patch:
            self.settings["sound_on_done"] = bool(patch["sound_on_done"])
        for bk in ("verify_done", "auto_retry", "notify_done"):
            if bk in patch:
                self.settings[bk] = bool(patch[bk])
        if "autostart" in patch:
            self.settings["autostart"] = bool(patch["autostart"])
            apply_autostart(self.settings["autostart"])
        if "auto_check_update" in patch:
            self.settings["auto_check_update"] = bool(patch["auto_check_update"])
        if "after_all" in patch:
            act = str(patch["after_all"])
            self.settings["after_all"] = act if act in ("none", "sleep", "shutdown") else "none"
            if self.settings["after_all"] == "none":
                self.cancel_power()
        try:
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=1)
        except Exception:
            pass
        return self.settings

    # ---- tasks persistence
    def _load_tasks(self):
        if not os.path.exists(TASKS_PATH):
            return
        try:
            with open(TASKS_PATH, "r", encoding="utf-8") as f:
                specs = json.load(f)
        except Exception:
            return
        for sp in specs:
            try:
                st_path = os.path.join(STATE_DIR, sp["id"] + ".json")
                if os.path.exists(st_path):
                    with open(st_path, "r", encoding="utf-8") as f:
                        st = json.load(f)
                    sp["done"] = st.get("done") or []
                    if st.get("status") == "done" and sp.get("status") == "done":
                        sp["status"] = "done"
                if sp.get("status") in ("downloading", "signing", "queued", "verifying"):
                    sp["status"] = "queued"
                t = DownloadTask(self, sp)
                self.tasks[t.id] = t
                self.order.append(t.id)
            except Exception:
                continue
        self.schedule()

    def save_tasks(self):
        with self._lock:
            specs = [self.tasks[i].to_spec() for i in self.order if i in self.tasks]
        try:
            tmp = TASKS_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(specs, f, ensure_ascii=False, indent=1)
            os.replace(tmp, TASKS_PATH)
        except Exception:
            pass

    # ---- download history (independent from the task queue; persists across restarts)
    def _load_history(self):
        try:
            with open(HISTORY_PATH, "r", encoding="utf-8") as f:
                items = json.load(f)
            if isinstance(items, list):
                self.history = [x for x in items if isinstance(x, dict) and x.get("path")][:1000]
        except Exception:
            self.history = []

    def _save_history(self):
        try:
            tmp = HISTORY_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.history[:1000], f, ensure_ascii=False, indent=1)
            os.replace(tmp, HISTORY_PATH)
        except Exception:
            pass

    def _record_history(self, task):
        entry = {
            "id": uuid.uuid4().hex[:10], "name": task.name, "relpath": task.relpath,
            "size": task.size, "path": task.path, "dest_dir": task.dest_dir,
            "pwd_id": task.pwd_id, "passcode": task.passcode, "fid": task.fid,
            "pdir_fid": task.pdir_fid, "ts": time.time(),
            "elapsed": round(task.active_secs, 1),
        }
        with self._lock:
            self.history = [h for h in self.history
                            if not (h.get("path") == entry["path"] and h.get("size") == entry["size"])]
            self.history.insert(0, entry)
            self.history = self.history[:1000]
        self._save_history()

    def history_list(self):
        with self._lock:
            return list(self.history)

    def history_clear(self):
        with self._lock:
            self.history = []
        self._save_history()
        return True

    def _history_find(self, hid):
        with self._lock:
            for h in self.history:
                if h.get("id") == hid:
                    return dict(h)
        return None

    def history_reveal(self, hid):
        h = self._history_find(hid)
        if not h:
            return False, "记录不存在"
        p = h.get("path") or ""
        try:
            if p and os.path.exists(p):
                subprocess.Popen(["explorer", "/select,", os.path.normpath(p)])
                return True, ""
            d = h.get("dest_dir") or os.path.dirname(p)
            if d and os.path.isdir(d):
                os.startfile(d)
                return True, ""
        except Exception as e:
            return False, str(e)
        return False, "文件已不存在"

    def history_redownload(self, hid):
        h = self._history_find(hid)
        if not h:
            return {"created": [], "error": "记录不存在"}
        try:
            items = [{"fid": h["fid"], "fid_token": "", "pdir_fid": h.get("pdir_fid") or "",
                      "name": h["name"], "size": h["size"],
                      "relpath": h.get("relpath") or h["name"]}]
            ids = self.create_tasks(h["pwd_id"], h.get("passcode") or "", items,
                                    h.get("dest_dir") or "")
            return {"created": ids}
        except Exception as e:
            return {"created": [], "error": str(e)[:160]}

    # ---- share session
    def session_for(self, pwd_id, passcode=""):
        s = self.sessions.get(pwd_id)
        if s and time.time() - s["ts"] < 20 * 60 and (not passcode or s["passcode"] == passcode):
            return s
        info = quark_token(pwd_id, passcode or "")
        s = {"stoken": info["stoken"], "title": info["title"], "author": info["author"],
             "passcode": passcode or "", "ts": time.time()}
        self.sessions[pwd_id] = s
        return s

    def parse_share(self, text: str):
        pwd_id, passcode = parse_link(text)
        s = self.session_for(pwd_id, passcode)
        tree, stats = build_tree(pwd_id, s["stoken"])
        return {
            "pwd_id": pwd_id, "passcode": passcode, "title": s["title"],
            "author": s["author"], "tree": tree, "stats": stats,
        }

    # ---- task creation
    def create_tasks(self, pwd_id: str, passcode: str, items: list, dest_dir: str = ""):
        s = self.session_for(pwd_id, passcode or "")
        stoken = s["stoken"]
        dest = (dest_dir or "").strip() or self.settings["dest_dir"]
        token_cache = {}

        def fresh_token(pdir_fid, fid):
            """share_fid_token is bound to the stoken session -> always re-fetch with current stoken."""
            if not pdir_fid:
                return ""
            if pdir_fid not in token_cache:
                m = {}
                try:
                    page = 1
                    while True:
                        lst, total = quark_detail(pwd_id, stoken, pdir_fid, page)
                        for x in lst:
                            if not _is_dir(x):
                                m[x["fid"]] = x.get("share_fid_token") or ""
                        if page * len(lst) >= total or not lst:
                            break
                        page += 1
                        time.sleep(0.05)
                except Exception:
                    pass
                token_cache[pdir_fid] = m
            return token_cache[pdir_fid].get(fid, "")

        created = []
        for it in items:
            try:
                pdir_fid = it.get("pdir_fid") or ""
                fid_token = fresh_token(pdir_fid, it["fid"]) or (it.get("fid_token") or "")
                spec = {
                    "id": uuid.uuid4().hex[:10],
                    "pwd_id": pwd_id, "passcode": passcode or "", "stoken": stoken,
                    "fid": it["fid"], "fid_token": fid_token, "pdir_fid": pdir_fid,
                    "name": it["name"], "relpath": it.get("relpath") or it["name"],
                    "size": int(it["size"]), "dest_dir": dest,
                    "status": "queued",
                }
                # duplicate guard: same fid already active
                dup = False
                for t in self.tasks.values():
                    if t.fid == spec["fid"] and t.status not in ("done", "canceled"):
                        dup = True
                        break
                if dup:
                    continue
                t = DownloadTask(self, spec)
                if os.path.exists(t.path) and os.path.getsize(t.path) == t.size and t.size > 0:
                    t.done = set(range(t.nchunk))
                    t.bytes_done = t.size
                    t.status = "done"
                self.tasks[t.id] = t
                self.order.append(t.id)
                created.append(t.id)
            except Exception as e:
                continue
        if created:
            self._power_armed = True
            self.cancel_power()
        self.save_tasks()
        self.schedule()
        return created

    # ---- scheduling
    def _active_count(self):
        return sum(1 for t in self.tasks.values() if t.status in ("downloading", "signing"))

    def schedule(self):
        with self._lock:
            active = self._active_count()
            limit = int(self.settings.get("max_concurrent", 2))
            for tid in self.order:
                if active >= limit:
                    break
                t = self.tasks.get(tid)
                if t and t.status == "queued":
                    t.start()
                    if t.status in ("downloading", "signing"):
                        active += 1

    def on_task_finished(self, task):
        if self.settings.get("sound_on_done", True):
            if not _play_done_sound():
                try:
                    import winsound
                    winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
                except Exception:
                    pass
        self._record_history(task)
        if self.settings.get("notify_done", True) and self.on_notify:
            try:
                self.last_notify_path = task.path
                self.on_notify(task.name)   # server: Klee popup (fallback: tray balloon)
            except Exception:
                pass
        self.save_tasks()
        self.schedule()
        self._check_after_all()

    def on_task_error(self, task):
        self.save_tasks()
        self.schedule()

    def _check_after_all(self):
        """Arm sleep/shutdown after the last active task finishes (grace period, cancellable)."""
        act = self.settings.get("after_all", "none")
        with self._lock:
            busy = any(t.status in ("downloading", "signing", "queued", "paused")
                       for t in self.tasks.values())
        if act in ("sleep", "shutdown") and not busy and self._power_armed:
            if not self._power_at:
                self._power_at = time.time() + POWER_DELAY
                self._power_action = act
        elif busy or act == "none":
            self.cancel_power()

    def cancel_power(self):
        with self._lock:
            self._power_at = 0.0
            self._power_action = ""
        if os.name == "nt":
            try:
                subprocess.run(["shutdown", "/a"], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=3)
            except Exception:
                pass

    def _read_clipboard(self) -> str:
        """Read Unicode text from the Windows clipboard without side effects."""
        try:
            import ctypes
            from ctypes import wintypes
            u32 = ctypes.windll.user32
            k32 = ctypes.windll.kernel32
            CF_UNICODETEXT = 13
            if not u32.OpenClipboard(None):
                return ""
            try:
                h = u32.GetClipboardData(CF_UNICODETEXT)
                if not h:
                    return ""
                k32.GlobalLock.restype = ctypes.c_void_p
                ptr = k32.GlobalLock(h)
                if not ptr:
                    return ""
                try:
                    return ctypes.wstring_at(ptr)
                finally:
                    k32.GlobalUnlock(h)
            finally:
                u32.CloseClipboard()
        except Exception:
            return ""

    def _clip_watcher(self):
        """Poll clipboard for quark share links; feed them through quick_add()."""
        pat = re.compile(r"pan\.quark\.cn/s/([0-9a-zA-Z]+)")
        while True:
            time.sleep(1.2)
            if not self.settings.get("clip_watch"):
                continue
            txt = self._read_clipboard()
            if not txt or txt == self._clip_last:
                continue
            self._clip_last = txt
            m = pat.search(txt)
            if not m:
                continue
            pwd_id = m.group(1)
            # pin last-seen to the exact link id so repeated copies of the same link don't re-fire
            if getattr(self, "_clip_pwd", "") == pwd_id:
                continue
            self._clip_pwd = pwd_id
            self.quick_add(txt.strip())
            if time.time() - self.last_seen > 4 and self.on_quick:
                try:
                    self.on_quick()
                except Exception:
                    pass

    def task_action(self, tid: str, action: str):
        t = self.tasks.get(tid)
        if not t:
            return False, "task not found"
        if action == "pause":
            t.pause()
        elif action == "resume":
            t.resume()
        elif action == "cancel":
            t.cancel()
            with self._lock:
                self.tasks.pop(tid, None)
                if tid in self.order:
                    self.order.remove(tid)
            self.save_tasks()
            self.schedule()
        elif action == "remove":
            if t.status in ("downloading", "signing"):
                t.pause()
            with self._lock:
                self.tasks.pop(tid, None)
                if tid in self.order:
                    self.order.remove(tid)
            self.save_tasks()
        elif action == "retry":
            t.status = "queued"
            t.error = ""
            t.error_at = 0.0
            t.auto_retry_n = 0
            self.schedule()
            self.save_tasks()
        elif action == "reveal":
            p = os.path.normpath(t.path)
            d = os.path.dirname(p)
            try:
                if os.path.exists(p):
                    subprocess.Popen(["explorer", "/select,", p])
                elif os.path.isdir(d):
                    os.startfile(d)
                else:
                    return False, "目录不存在"
            except Exception as e:
                return False, str(e)
        else:
            return False, "unknown action"
        return True, ""

    def clear_done(self):
        """Remove all completed tasks from the queue (files on disk are kept)."""
        removed = 0
        with self._lock:
            for tid in list(self.order):
                t = self.tasks.get(tid)
                if t and t.status == "done":
                    self.tasks.pop(tid, None)
                    self.order.remove(tid)
                    removed += 1
        self.save_tasks()
        return removed

    # ---- speed ticker
    def _ticker(self):
        while True:
            time.sleep(0.5)
            now = time.time()
            for t in list(self.tasks.values()):
                if t.status in ("downloading", "signing"):
                    dt = now - t._last_t
                    if dt > 0:
                        delta = t.bytes_done - t._last_b
                        if delta > 0:
                            t._last_progress_t = now
                        inst = delta / dt
                        t.speed = inst if t.speed == 0 else (t.speed * 0.55 + inst * 0.45)
                        t._last_t = now
                        t._last_b = t.bytes_done
                    if len(t.done) >= t.nchunk and t.status not in ("done", "verifying"):
                        t._finish()
                    # CDN-side throttling detection: sustained low speed while downloading
                    if t.status == "downloading":
                        if t.speed < 6 * 1048576:
                            if not t.slow_since:
                                t.slow_since = now
                        else:
                            t.slow_since = 0.0
                    if t.status in ("downloading", "signing") and \
                            (now - getattr(t, "_last_progress_t", now)) > STALL_TIMEOUT:
                        t._fail("下载停滞：%d 秒无进度" % STALL_TIMEOUT)
                elif t.status == "verifying":
                    t.speed = 0.0
                elif t.status in ("paused", "done", "error"):
                    t.speed = 0.0
                # auto retry errored tasks (bounded, staggered)
                if t.status == "error" and self.settings.get("auto_retry", True):
                    if t.auto_retry_n < AUTO_RETRY_MAX and t.error_at and \
                            (now - t.error_at) >= AUTO_RETRY_DELAY:
                        t.auto_retry_n += 1
                        t.error = ""
                        t.error_at = 0.0
                        t.status = "queued"
                        self.save_tasks()
                        self.schedule()
            # fire the armed sleep/shutdown once the grace window elapses
            pa = self._power_at
            if pa and now >= pa:
                act = self._power_action
                with self._lock:
                    busy = any(t.status in ("downloading", "signing", "queued", "paused")
                               for t in self.tasks.values())
                self._power_at = 0.0
                self._power_action = ""
                if act and not busy and self.settings.get("after_all") == act:
                    try:
                        if act == "shutdown":
                            subprocess.Popen(["shutdown", "/s", "/t", "0"],
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        elif act == "sleep":
                            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except Exception:
                        pass

    # ---- snapshot
    def snapshot(self):
        tasks = []
        total_speed = 0.0
        total_done = 0
        links = 0
        conns = 0
        active = 0
        with self._lock:
            ids = list(self.order)
        for tid in ids:
            t = self.tasks.get(tid)
            if not t:
                continue
            snap = t.snapshot()
            tasks.append(snap)
            if t.status in ("downloading", "signing"):
                active += 1
                total_speed += t.speed / 1048576
                links += len(t.slots)
                conns += min(len(t.slots) or t.n_slots, t.n_slots) * t.conn_per_slot
            total_done += snap["bytes_done"]
        pending = None
        with self._lock:
            if self.pending:
                if time.time() - self.pending.get("ts", 0) < 120:
                    pending = {"text": self.pending.get("text", "")}
                self.pending = None
        return {
            "tasks": tasks,
            "stats": {
                "speed": round(total_speed, 2),
                "active": active,
                "links": links,
                "conns": conns,
                "done_bytes": total_done,
                "dest_dir": self.settings["dest_dir"],
            },
            "settings": dict(self.settings),
            "pending": pending,
            "power": ({"action": self._power_action, "left": max(0, int(self._power_at - time.time()))}
                      if self._power_at else None),
        }

    def quick_add(self, text: str):
        """Queue a share link coming from the browser extension; consumed by the next /api/state poll."""
        with self._lock:
            self.pending = {"text": text, "ts": time.time()}
