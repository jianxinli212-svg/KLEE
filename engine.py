# -*- coding: utf-8 -*-
"""KLEE engine — Quark share download engine.

* Anonymous Quark share API (token / detail / rich_text preview): no account, no parser site.
* Multi-link chunked downloader: N signed links x M long-lived connections, chunked ranges,
  resumable via per-task state files.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import log
import providers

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
SUBS_PATH = os.path.join(DATA_DIR, "subscriptions.json")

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
    # v1.8 reliability / automation
    "min_free_gb": 2.0,       # pause queue when destination free space drops below this
    "speed_limit_mb": 0,      # 0 = unlimited global cap (MB/s)
    "limit_start_hour": -1,   # -1 = disabled; scheduled window start hour (0-23)
    "limit_end_hour": 6,      # scheduled window end hour (exclusive, wraps past midnight)
    "limit_mb": 20,           # cap inside the scheduled window (MB/s)
    "max_task_hours": 0,      # 0 = disabled; pause a task running longer than this
    "auto_organize": False,   # move finished files into type subfolders
    "auto_unzip": False,      # extract finished .zip into a sibling folder
    "hash_on_done": False,    # compute SHA-256 after a task finishes and store in history
    "milestone_notify": False,# toast at 50% / 90% progress
    "dedup_check": True,      # check history / destination for duplicate downloads
    "short_first": False,     # schedule smaller queued tasks first
    "ui_scale": 100,          # 100 / 115 / 130 percent
    "context_menu": False,    # HKCU "用 KLEE 下载" shell verb for links/files
    # v1.9 streaming / multi-pan / automation
    "uc_cookie": "",          # optional UC __pus cookie for faster UC downloads
    "fsync_chunks": False,    # fsync after each chunk (power-loss safety, slower)
    "post_cmd": "",           # command run after a task finishes; {path} {dir} {name}
    "unzip_archive": False,   # auto extract .rar / .7z via 7z/UnRAR when installed
    "media_info": True,       # probe duration/resolution/codec with ffprobe when available
    "webhook_url": "",        # POST JSON on task done/error (WeCom/DingTalk/Server酱/...)
    "webhook_events": "done,error",
    "remote_enabled": False,  # LAN mobile control listener (token required)
    "remote_token": "",       # auto-generated 32-hex token when enabling
    "sub_interval_h": 6,      # subscription scan interval in hours
    # v1.10 reliability / polish
    "watchdog": True,         # spawn a watchdog sibling that relaunches after a crash
    # v1.13.3: preferred player for 边下边播 (auto detects installed players)
    "play_player": "auto",    # auto | potplayer | vlc | mpv | mpc | default
    # v1.13.4: personality & fun
    "theme": "klee",          # klee | raiden | nahida | zhongli | furina
    "klee_easter": True,      # tapping the Klee icon plays a random quote
    "notify_batch": True,     # coalesce bursts of small-file completions into one popup/sound
    "pet_enabled": False,     # local test: Q-style pixel Klee desktop pet
}

def _play_done_sound() -> bool:
    """Play the bundled Klee 'join the team' clip when a download completes.
    assets/klee_done.wav (converted from 可莉语音 69.加入队伍·其二) lives in the
    PyInstaller bundle under sys._MEIPASS, or next to the sources."""
    # Blanket guard: when the pixel pet is enabled it speaks completion lines
    # itself; skip this clip for every caller (auto completion, test sound, ...)
    # so two identical Klee voices never overlap.
    try:
        if json.load(open(SETTINGS_PATH, encoding="utf-8")).get("pet_enabled"):
            return True
    except Exception:
        pass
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
KEEPALIVE_SEC = 180          # re-sign idle live slots before auth_key expires
SLOT_TTL_SEC = 900           # refresh a slot whose signed URL is older than this
DONE_NOTIFY_MERGE_SEC = 1.2  # merge completions inside this window into one popup/sound
LOW_SPEED_MB = 6             # used together with stall check
COOLDOWN_SEC = 12            # global backoff when the CDN rejects many requests


def disk_free_bytes(path):
    """Free bytes on the volume holding `path` (falls back to DATA_DIR)."""
    try:
        d = path if os.path.isdir(path) else (os.path.dirname(path) or DATA_DIR)
        if not os.path.isdir(d):
            d = DATA_DIR
        return shutil.disk_usage(d).free
    except Exception:
        return 0


def ensure_url_protocol(enable: bool = True) -> bool:
    """Register klee:// protocol under HKCU so the browser extension can launch KLEE.exe
    even when KLEE is not running (standard desktop-app URL scheme)."""
    try:
        import winreg
        base = r"Software\Classes\klee"
        if enable:
            if getattr(sys, "frozen", False):
                cmd = '"%s" "%%1"' % sys.executable
                icon = sys.executable
            else:
                app_py = os.path.join(APP_DIR, "app.py")
                cmd = '"%s" "%s" "%%1"' % (sys.executable, app_py)
                icon = os.path.join(APP_DIR, "icon.ico")
            k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, base)
            try:
                winreg.SetValueEx(k, None, 0, winreg.REG_SZ, "URL:KLEE Share Protocol")
                winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
            finally:
                k.Close()
            ic = winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\DefaultIcon")
            try:
                winreg.SetValueEx(ic, None, 0, winreg.REG_SZ, icon)
            finally:
                ic.Close()
            ck = winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\shell\open\command")
            try:
                winreg.SetValueEx(ck, None, 0, winreg.REG_SZ, cmd)
            finally:
                ck.Close()
            return True
        for sub in (base + r"\shell\open\command", base + r"\shell\open", base + r"\shell",
                    base + r"\DefaultIcon", base):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
            except OSError:
                pass
        return True
    except Exception as e:
        log.error("app", "url protocol register failed", exc=e)
        return False


def apply_context_menu(enable: bool) -> bool:
    """Add/remove HKCU\\Software\\Classes\\*\\shell\\KLEE so a file or text can be sent to KLEE."""
    try:
        import winreg
        base = r"Software\Classes\*\shell\KLEE"
        exe = sys.executable if getattr(sys, "frozen", False) else os.path.join(APP_DIR, "app.py")
        if getattr(sys, "frozen", False):
            cmd = '"%s" "%%1"' % exe
        else:
            cmd = '"%s" "%s" "%%1"' % (sys.executable, exe)
        if enable:
            k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\command")
            try:
                winreg.SetValueEx(k, None, 0, winreg.REG_SZ, cmd)
                winreg.SetValueEx(k, "DelegateExecute", 0, winreg.REG_SZ, "")
            finally:
                winreg.CloseKey(k)
            k2 = winreg.CreateKey(winreg.HKEY_CURRENT_USER, base)
            try:
                winreg.SetValueEx(k2, None, 0, winreg.REG_SZ, "用 KLEE 下载")
                winreg.SetValueEx(k2, "Icon", 0, winreg.REG_SZ, exe)
            finally:
                winreg.CloseKey(k2)
        else:
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, base + r"\command")
            except FileNotFoundError:
                pass
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, base)
            except FileNotFoundError:
                pass
        return True
    except Exception:
        return False


def _file_kind(name: str) -> str:
    ext = os.path.splitext(name or "")[1].lower()
    if ext in (".mp4", ".mkv", ".avi", ".mov", ".flv", ".webm", ".ts", ".m2ts", ".rmvb", ".wmv"):
        return "视频"
    if ext in (".zip", ".7z", ".rar", ".tar", ".gz", ".iso"):
        return "压缩包"
    if ext in (".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg"):
        return "音频"
    if ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic"):
        return "图片"
    if ext in (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".epub"):
        return "文档"
    return "其他"


def _extract_zip_safe(path: str) -> str:
    """Extract a finished .zip next to itself with zip-slip protection."""
    import zipfile
    out = os.path.splitext(path)[0]
    os.makedirs(out, exist_ok=True)
    root = os.path.realpath(out)
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            target = os.path.realpath(os.path.join(root, info.filename))
            if not (target == root or target.startswith(root + os.sep)):
                raise RuntimeError("zip path escapes target directory")
        z.extractall(out)
    return out


def _find_tool(names):
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    for base in (r"C:\Program Files\7-Zip", r"C:\Program Files (x86)\7-Zip",
                 r"C:\Program Files\WinRAR", r"C:\ffmpeg\bin"):
        for n in names:
            p = os.path.join(base, n)
            if os.path.isfile(p):
                return p
    return ""


def _probe_media(path: str) -> dict:
    """Optional media info via ffprobe (installed separately / in PATH)."""
    exe = _find_tool(("ffprobe", "ffprobe.exe"))
    if not exe or not os.path.isfile(path):
        return {}
    try:
        import shlex
        cmd = [exe, "-v", "error", "-show_entries",
               "format=duration:stream=codec_type,codec_name,width,height",
               "-of", "json", path]
        r = subprocess.run(cmd, capture_output=True, timeout=45, text=True)
        if r.returncode != 0:
            return {}
        j = json.loads(r.stdout or "{}")
        out = {}
        try:
            out["duration"] = round(float((j.get("format") or {}).get("duration") or 0), 1)
        except Exception:
            pass
        for s in (j.get("streams") or []):
            if s.get("codec_type") == "video":
                out["codec"] = s.get("codec_name") or ""
                w, h = int(s.get("width") or 0), int(s.get("height") or 0)
                res = ""
                if h >= 2160 or w >= 3840:
                    res = "4K"
                elif h >= 1440 or w >= 2560:
                    res = "2K"
                elif h >= 1080:
                    res = "1080P"
                elif h >= 720:
                    res = "720P"
                elif h > 0:
                    res = "%dP" % h
                out["resolution"] = res
                break
        return out
    except Exception:
        return {}


def _extract_archive(path: str) -> str:
    """Extract .rar / .7z using an installed 7z or WinRAR (never bundled)."""
    low = path.lower()
    if low.endswith(".zip"):
        return _extract_zip_safe(path)
    out = os.path.splitext(path)[0]
    os.makedirs(out, exist_ok=True)
    if low.endswith(".rar"):
        exe = _find_tool(("UnRAR.exe", "unrar", "7z.exe", "7za.exe", "7zz.exe"))
        if not exe:
            raise RuntimeError("未找到 7-Zip / WinRAR，跳过 .rar 解压")
        cmd = ([exe, "x", "-y", "-o" + out, path] if exe.lower().endswith("unrar.exe")
               else [exe, "x", "-y", "-o" + out, path])
    else:
        exe = _find_tool(("7z.exe", "7za.exe", "7zz.exe", "7z"))
        if not exe:
            raise RuntimeError("未找到 7-Zip，跳过 .7z 解压")
        cmd = [exe, "x", "-y", "-o" + out, path]
    r = subprocess.run(cmd, capture_output=True, timeout=3600)
    if r.returncode != 0:
        raise RuntimeError("解压失败：exit %s" % r.returncode)
    return out


def _run_post_cmd(cmd_tpl: str, path: str) -> str:
    if not (cmd_tpl or "").strip():
        return ""
    import shlex
    s = cmd_tpl.replace("{path}", path).replace("{dir}", os.path.dirname(path)) \
               .replace("{name}", os.path.basename(path))
    args = shlex.split(s, posix=(os.name != "nt"))
    args = [a.strip('"') if a.startswith('"') and a.endswith('"') else a for a in args]
    if not args:
        return ""
    r = subprocess.run(args, capture_output=True, timeout=300, text=True)
    return "" if r.returncode == 0 else ("exit %s" % r.returncode)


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

# IPv4-first DNS.  Some Windows 11 / home-router setups hand out IPv6 (AAAA)
# records for drive-pc.quark.cn but cannot actually route IPv6; urllib would
# try the AAAA address first and hang until the socket timeout, making
# "解析" look stuck for minutes.  Sort IPv4 first (stable) so IPv6 is only
# used as a fallback when no IPv4 address exists.
_ORIG_GETADDRINFO = socket.getaddrinfo


def _getaddrinfo_v4_first(host, port, family=0, type=0, proto=0, flags=0):
    res = _ORIG_GETADDRINFO(host, port, family, type, proto, flags)
    if family == 0:
        try:
            res.sort(key=lambda item: 0 if item[0] == socket.AF_INET else 1)
        except Exception:
            pass
    return res


socket.getaddrinfo = _getaddrinfo_v4_first


# ---- cancellable HTTP registry (parse cancel / task cancel must break urllib.read())
_http_abort_lock = threading.Lock()
_http_abort_targets = []       # list of (stop_event, resp)
_tls = threading.local()


def abort_http(stop_event=None):
    """Close in-flight urllib responses bound to stop_event (or all when None)."""
    with _http_abort_lock:
        targets = [o for ev, o in _http_abort_targets
                   if stop_event is None or ev is stop_event]
    for o in targets:
        try:
            o.close()
        except Exception:
            pass


def http_json(url: str, method: str = "GET", body=None, timeout: int = 12,
              retries: int = 1, stop=None):
    stop = stop or getattr(_tls, "stop", None)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    last = None
    for attempt in range(retries + 1):
        if stop is not None and stop.is_set():
            raise QuarkError("已取消")
        req = urllib.request.Request(url, data=data, headers=API_HDRS, method=method)
        try:
            resp = urllib.request.urlopen(req, timeout=timeout)
            with _http_abort_lock:
                if stop is not None:
                    _http_abort_targets.append((stop, resp))
            try:
                return json.loads(resp.read().decode("utf-8", "replace"))
            finally:
                with _http_abort_lock:
                    if stop is not None:
                        try:
                            _http_abort_targets.remove((stop, resp))
                        except ValueError:
                            pass
                try:
                    resp.close()
                except Exception:
                    pass
        except urllib.error.HTTPError as e:
            try:
                txt = e.read().decode("utf-8", "replace")[:200]
            except Exception:
                txt = ""
            raise QuarkError("HTTP %s %s" % (e.code, txt))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            if stop is not None and stop.is_set():
                raise QuarkError("已取消")
            if attempt < retries:
                time.sleep(0.4)
                continue
    reason = getattr(last, "reason", None) or last
    raise QuarkError("网络请求失败：%s（请检查网络或系统代理设置）" % (reason,))


def parse_link(text: str):
    """Extract (pwd_id, passcode) from a share URL or a whole pasted share blob."""
    t = (text or "").strip()
    m = re.search(r"(?:pan\.quark\.cn|drive\.uc\.cn|fast\.uc\.cn)/s/([0-9a-zA-Z]+)", t)
    if not m:
        raise QuarkError("没有识别到网盘分享链接（应为 pan.quark.cn/s/… 或 drive.uc.cn/s/…）")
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


def extract_mtime(it) -> int:
    """Get file modification time (ms epoch) from a Quark/UC clouddrive detail item.

    The share detail API returns `l_updated_at` (original file modify/upload time, ms)
    and `updated_at` (drive-side update; for save-as shares this is the share-save time).
    It never returns `mtime`/`ctime`, so reading only those left every parsed node with
    mtime=0 and the 修改日期 column blank.
    """
    for key in ("l_updated_at", "mtime", "updated_at", "l_created_at",
                "created_at", "ctime", "last_update_at"):
        v = it.get(key)
        if v is None or v == "":
            continue
        try:
            n = int(v)
        except (TypeError, ValueError):
            continue
        if n > 0:
            return n
    return 0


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
            time.sleep(0.02)
        return items

    def walk(pdir_fid, relpath, depth):
        items = list_all(pdir_fid)
        nodes = []
        for it in items:
            name = it.get("file_name") or "?"
            path = (relpath + "/" + name) if relpath else name
            mtime = extract_mtime(it)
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
                with ThreadPoolExecutor(max_workers=min(12, len(take))) as ex:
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
    segs = [_safe_seg(p) for p in parts] or ["unnamed"]
    # Windows MAX_PATH protection: cap each segment and total relative length
    out = []
    total = 0
    for i, s in enumerate(segs):
        max_len = 150 if i == len(segs) - 1 else 80
        if len(s) > max_len:
            h = hashlib.sha1(s.encode("utf-8", "replace")).hexdigest()[:6]
            s = s[:max_len - 7] + "_" + h
        if total + len(s) > 220:
            s = s[:max(1, 220 - total)]
        out.append(s)
        total += len(s) + 1
    return "/".join(out)


def preallocate(path: str, size: int):
    """Instant sparse preallocation on NTFS.

    Python's f.truncate(size) zero-fills every byte on Windows: 4 GB took 7.1s and
    a 40 GB file could block /api/tasks for over a minute before the task appeared.
    SetFilePointerEx + SetEndOfFile sets the logical size without allocating data.
    """
    if size <= 0:
        with open(path, "wb"):
            pass
        return
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                    wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                                    wintypes.HANDLE]
        k32.CreateFileW.restype = wintypes.HANDLE
        k32.SetFilePointerEx.argtypes = [wintypes.HANDLE, ctypes.c_longlong,
                                         wintypes.LPVOID, wintypes.DWORD]
        k32.SetEndOfFile.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID,
                                        wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                        ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
        # GENERIC_WRITE | OPEN_ALWAYS | FILE_ATTRIBUTE_NORMAL
        h = k32.CreateFileW(path, 0x40000000, 0, None, 4, 0x80, None)
        if h and h != wintypes.HANDLE(-1).value:
            try:
                # FSCTL_SET_SPARSE: mark sparse BEFORE SetEndOfFile so NTFS doesn't
                # allocate/zero-fill tens of GBs on the request thread.
                n = wintypes.DWORD()
                k32.DeviceIoControl(h, 0x000900C4, None, 0, None, 0, ctypes.byref(n), None)
                if k32.SetFilePointerEx(h, size, None, 0) and k32.SetEndOfFile(h):
                    return
            finally:
                k32.CloseHandle(h)
    with open(path, "wb") as f:
        f.truncate(size)


def hard_close_conn(c):
    """Close an HTTPSConnection without waiting for SSL close_notify / TLS unwrap.

    Closing 500+ HTTPSConnection objects sequentially via c.close() can take 30s+
    because ssl.SSLSocket.close() tries a graceful TLS shutdown on dead links.
    Closing the raw socket first makes the cancel/pause path instant.
    """
    if c is None:
        return
    try:
        s = getattr(c, "sock", None)
        if s is not None:
            raw = getattr(s, "_sock", None)
            if raw is not None:
                try:
                    raw.close()
                except Exception:
                    pass
    except Exception:
        pass
    try:
        c.close()
    except Exception:
        pass


def fetch_range(url: str, start: int, end: int, holder: dict, timeout: int = 150,
                extra_headers=None):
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
    if extra_headers:
        h.update(extra_headers)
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
        self.pan = spec.get("pan") or providers.PAN_QUARK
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
        if self.pan == providers.PAN_UC:
            # UC throttles per-session total bandwidth (~2 MB/s guest) rather than scaling
            # per auth_key like Quark: opening 576 conns starves every chunk. Cap UC slots/conns.
            if (mgr.settings.get("uc_cookie") or "").strip():
                self.n_slots = min(self.n_slots, 12)
                self.conn_per_slot = min(self.conn_per_slot, 8)
            else:
                self.n_slots = min(self.n_slots, 8)
                self.conn_per_slot = 1
            self.chunk = max(self.chunk, 2 * 1024 * 1024)
        self.nchunk = max(1, (self.size + self.chunk - 1) // self.chunk)

        self.stop_flag = threading.Event()
        self.active_secs = float(spec.get("active_secs") or 0.0)   # accumulated running time (excl. pauses)
        self.run_since = 0.0
        self.slots = []          # [{"url","lock","refresh_at"}]
        self.q = None
        self.inflight = 0
        self.threads = []
        self._holders = []
        self._holders_lock = threading.Lock()
        self._save_counter = 0
        self._state_dirty = False
        self.slow_since = 0.0
        self._last_progress_t = time.time()
        self.auto_retry_n = int(spec.get("auto_retry_n") or 0)
        self.error_at = 0.0
        self.priority = int(spec.get("priority") or 0)   # 1 = pinned by user
        self.created_at = float(spec.get("created_at") or time.time())
        self.sha256 = spec.get("sha256") or ""
        self.media = spec.get("media") or {}
        self._sanitized = False
        self._milestones = set()
        self._last_keepalive = 0.0
        self._spot_retries = 0

    # ---- persistence
    def to_spec(self):
        return {
            "id": self.id, "pwd_id": self.pwd_id, "pan": self.pan, "passcode": self.passcode,
            "stoken": self.stoken, "fid": self.fid, "fid_token": self.fid_token,
            "pdir_fid": self.pdir_fid, "name": self.name, "relpath": self.relpath,
            "size": self.size, "dest_dir": self.dest_dir, "status": self.status,
            "error": self.error, "auto_retry_n": self.auto_retry_n,
            "active_secs": round(self.active_secs, 1),
            "priority": self.priority, "created_at": self.created_at,
            "sha256": self.sha256, "media": self.media,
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

    # ---- startup consistency
    def _sanitize_done(self):
        """Drop done chunks whose on-disk region is empty (crash/power-loss guard)."""
        if self._sanitized or self.size <= 0 or not os.path.isfile(self.path):
            self._sanitized = True
            return
        self._sanitized = True
        if os.path.getsize(self.path) != self.size:
            return
        bad = []
        with open(self.path, "rb") as f:
            for idx in sorted(self.done):
                start = idx * self.chunk
                span = min(self.chunk, self.size - start)
                if span <= 0 or start >= self.size:
                    bad.append(idx)
                    continue
                probes = (start, start + span // 2, start + span - min(4096, span))
                empty = True
                for p in probes:
                    f.seek(p)
                    if any(f.read(min(4096, span))):
                        empty = False
                        break
                if empty:
                    bad.append(idx)
        if bad:
            self.done.difference_update(bad)
            self.save_state()

    def _migrate_path(self):
        """Cross-path resume: if the recorded target vanished, match by relpath + size."""
        if os.path.isfile(self.path) and os.path.getsize(self.path) == self.size:
            return
        cand = os.path.join(self.dest_dir, *safe_relpath(self.relpath).split("/"))
        if cand != self.path and os.path.isfile(cand) and os.path.getsize(cand) == self.size:
            self.path = cand
            return
        root = self.dest_dir
        if not os.path.isdir(root):
            return
        tail = safe_relpath(self.relpath).split("/")[-1]
        for dirpath, _, fns in os.walk(root):
            if tail in fns:
                p = os.path.join(dirpath, tail)
                try:
                    if os.path.getsize(p) == self.size:
                        self.path = p
                        return
                except OSError:
                    pass

    # ---- lifecycle
    def start(self):
        if self.status in ("downloading", "signing", "verifying"):
            return
        if self.status == "done":
            return
        self.error = ""
        min_gb = float(self.mgr.settings.get("min_free_gb") or 0)
        if min_gb > 0 and disk_free_bytes(self.dest_dir) < min_gb * 1073741824 + max(0, self.size - self.bytes_done):
            self.status = "paused"
            self.error = "磁盘剩余空间不足，已暂停（可在设置调整阈值）"
            self.mgr.save_tasks()
            return
        self._migrate_path()
        self._sanitize_done()
        # fresh stop event for THIS run: threads from an earlier run hold their own
        # reference, so a quick pause->resume can't revive them
        self.stop_flag = threading.Event()
        if not self.run_since:
            self.run_since = time.time()
        self.slow_since = 0.0
        self._last_progress_t = time.time()
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        # preallocate target file (sparse on NTFS); if its size differs, old chunks are invalid
        try:
            cur = os.path.getsize(self.path) if os.path.exists(self.path) else -1
        except OSError:
            cur = -1
        if cur != self.size:
            preallocate(self.path, self.size)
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
        # 576 workers/task: a per-thread 3s timeout would wait up to 28 minutes.
        # Use one shared deadline so join never exceeds ~2s in total.
        deadline = time.monotonic() + 2.0
        for t in threads:
            if t is not me:
                t.join(timeout=max(0.0, deadline - time.monotonic()))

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
        log.event("task", "pause %s (%s) at %.1f%%"
                  % (self.name[:60], self.pan, 100.0 * len(self.done) / max(1, self.nchunk)))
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
        # Shared deadline: joining 576 threads sequentially with 3s each could take ~29 min.
        deadline = time.monotonic() + 2.0
        for t in threads:
            if t is not me:
                t.join(timeout=max(0.0, deadline - time.monotonic()))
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
        # Local size check is instant: mark done and fire sound + Klee card right away.
        # The 3-sample network spot check runs in the background so it never delays feedback.
        try:
            size_ok = os.path.getsize(self.path) == self.size
        except OSError:
            size_ok = False
        if not size_ok:
            self._fail("校验失败：文件大小不符")
            return
        self._mark_done()
        if self.mgr.settings.get("verify_done", True) and self.size > 0:
            threading.Thread(target=self._spotcheck_async, daemon=True).start()

    def _mark_done(self):
        if self.stop_flag.is_set() or self.status == "canceled":
            return
        self._accumulate_time()
        self.status = "done"
        self.speed = 0.0
        self.error = ""
        self.save_state()
        log.event("task", "DONE %s (%d bytes, %.0fs)"
                  % (self.name[:60], self.size, self.active_secs))
        threading.Thread(target=self._post_finish, daemon=True).start()
        self.mgr.on_task_finished(self)

    def _post_finish(self):
        """Optional post-completion actions, off the UI and worker path."""
        try:
            if self.mgr.settings.get("auto_organize"):
                kind = _file_kind(self.name)
                dest = os.path.join(self.dest_dir, kind)
                os.makedirs(dest, exist_ok=True)
                target = os.path.join(dest, os.path.basename(self.path))
                if os.path.normcase(os.path.abspath(target)) != os.path.normcase(os.path.abspath(self.path)):
                    if not os.path.exists(target):
                        shutil.move(self.path, target)
                        self.path = target
                        if getattr(self.mgr, "last_notify_path", ""):
                            self.mgr.last_notify_path = self.path
            if self.mgr.settings.get("auto_unzip") and self.path.lower().endswith(".zip"):
                _extract_zip_safe(self.path)
            if self.mgr.settings.get("unzip_archive") and \
                    self.path.lower().endswith((".zip", ".rar", ".7z")):
                _extract_archive(self.path)
            if self.mgr.settings.get("media_info"):
                info = _probe_media(self.path)
                if info:
                    self.media = info
                    with self.mgr._lock:
                        for item in self.mgr.history:
                            if item.get("path") == self.path:
                                item["media"] = info
                        self.mgr._save_history()
            if self.mgr.settings.get("hash_on_done") and os.path.isfile(self.path):
                h = hashlib.sha256()
                with open(self.path, "rb") as f:
                    while True:
                        b = f.read(1048576)
                        if not b:
                            break
                        h.update(b)
                self.sha256 = h.hexdigest()
                with self.mgr._lock:
                    for item in self.mgr.history:
                        if item.get("path") == self.path:
                            item["sha256"] = self.sha256
                    self.mgr._save_history()
            if self.mgr.settings.get("post_cmd"):
                _run_post_cmd(self.mgr.settings["post_cmd"], self.path)
        except Exception as e:
            self.error = "完成后处理失败：%s" % str(e)[:120]
        finally:
            try:
                self.mgr.save_tasks()
            except Exception:
                pass

    def keepalive(self, now):
        """Re-sign slots that are getting old, so a long download never hits expired auth_key."""
        if self.status != "downloading" or now - self._last_keepalive < KEEPALIVE_SEC:
            return
        with self.slot_lock:
            stale = [i for i, s in enumerate(self.slots)
                     if now - (s.get("at") or 0) > SLOT_TTL_SEC or (s.get("errs") or 0) >= 8]
        if not stale:
            self._last_keepalive = now
            return
        for i in stale:
            self._refresh_slot(i)
        self._last_keepalive = now

    def export_links(self, fmt="aria2"):
        """Export the currently signed CDN links + required headers."""
        with self.slot_lock:
            urls = [s["url"] for s in self.slots if s.get("url")]
        if not urls:
            raise RuntimeError("直链尚未签发完成，请等任务开始下载后再导出")
        dh = self.download_headers()
        hdrs = ['--header="User-Agent: %s"' % dh.get("User-Agent", UA),
                '--header="Referer: %s"' % dh.get("Referer", "https://pan.quark.cn/")]
        if dh.get("Cookie"):
            hdrs.append('--header="Cookie: %s"' % dh["Cookie"])
        if fmt == "urls":
            return "\n".join(urls)
        if fmt == "curl":
            return "curl -L -C - %s \"%s\"" % (
                " ".join('-H "%s"' % x[9:-1] for x in hdrs), urls[0])
        lines = ["# KLEE 直链导出 · %s (%s)" % (self.name, self.size)]
        for u in urls:
            lines.append(" ".join(["aria2c", "-x16", "-s16", "-k2M"] + hdrs + ['"%s"' % u]))
        return "\n".join(lines)

    def _fail(self, msg):
        if self.stop_flag.is_set() or self.status == "canceled":
            return
        self._accumulate_time()
        self.status = "error"
        self.error = (msg or "下载出错")[:160]
        self.error_at = time.time()
        self.speed = 0.0
        self.save_state()
        log.error("task", "fail %s: %s (retry %d/3)"
                  % (self.name[:60], self.error, self.auto_retry_n))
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

    def _spotcheck_async(self):
        """Post-completion 3x64KiB spot check off the critical path. If byte mismatch
        is found, automatically re-download the affected chunks."""
        try:
            time.sleep(1.5)   # let file handle flush / auto_organize settle
            if self.status != "done" or self.stop_flag.is_set():
                return
            try:
                if os.path.getsize(self.path) != self.size:
                    return
            except OSError:
                return
            url = self._sign_one()
        except Exception:
            return
        import random
        from concurrent.futures import ThreadPoolExecutor
        offsets = []
        for _ in range(3):
            span = min(65536, self.size)
            start = random.randint(0, max(0, self.size - span))
            offsets.append((start, span))

        def fetch(off_span):
            start, span = off_span
            holder = {"conn": None, "url": None}
            try:
                data = fetch_range(url, start, start + span - 1, holder,
                                   extra_headers=self.download_headers())
                with open(self.path, "rb") as f:
                    f.seek(start)
                    local = f.read(span)
                return bool(data) and data != local
            except Exception:
                return False     # network hiccup -> never fail a finished file
            finally:
                c = holder.get("conn")
                if c is not None:
                    try:
                        c.close()
                    except Exception:
                        pass

        try:
            with ThreadPoolExecutor(max_workers=3) as ex:
                bad = [off for off, mismatch in zip(offsets, ex.map(fetch, offsets)) if mismatch]
        except Exception:
            return
        if not bad or self.status != "done" or self._spot_retries >= 2:
            return
        self._spot_retries += 1
        bad_chunks = set()
        for start, span in bad:
            c0 = start // self.chunk
            c1 = (start + span - 1) // self.chunk
            for ci in range(c0, c1 + 1):
                bad_chunks.add(ci)
        with self.lock:
            for ci in bad_chunks:
                self.done.discard(ci)
            self.bytes_done = sum(min(self.chunk, self.size - i * self.chunk) for i in self.done)
        self.status = "paused"
        log.event("verify", "async spot check mismatch on %s -> re-downloading %d chunks"
                  % (self.name[:60], len(bad_chunks)))
        self.mgr.save_tasks()
        self.start()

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
                        data = fetch_range(url, start, end, holder,
                                           extra_headers=self.download_headers())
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
        with self._holders_lock:
            conns = [h.get("conn") for h in self._holders]
        # Also abort in-flight urllib requests (token/detail/sign) bound to this task.
        abort_http(self.stop_flag)
        conns = [c for c in conns if c is not None]
        if not conns:
            return
        # Closing 576 HTTPSConnections takes ~68s sequentially on Windows (~0.12s each).
        # Fan out to daemon batches so cancel/pause returns in ~1-2s.
        n = min(64, len(conns))
        batches = [conns[i::n] for i in range(n)]
        done = threading.Event()
        state = [n]
        def _batch(bs):
            try:
                for c in bs:
                    hard_close_conn(c)
            finally:
                state[0] -= 1
                if state[0] == 0:
                    done.set()
        for bs in batches:
            threading.Thread(target=_batch, args=(bs,), daemon=True).start()
        done.wait(1.0)

    # ---- signing (provider-dispatched)
    def _provider(self):
        return providers.provider_for(self.pan)

    def download_headers(self):
        return self._provider().download_headers(
            self.mgr.settings.get("uc_cookie", "") if self.pan == providers.PAN_UC else "")

    def _refresh_session(self):
        """Re-token and re-fetch the per-file share_fid_token (both are session-bound)."""
        _tls.stop = self.stop_flag
        try:
            p = self._provider()
            info = p.token(self.pwd_id, self.passcode)
            self.stoken = info["stoken"]
            tok = p.find_fid_token(self.pwd_id, self.stoken, self.pdir_fid, self.fid)
            if tok:
                self.fid_token = tok
            return True
        except Exception as e:
            self.error = str(e)[:160]
            return False

    def _sign_one(self):
        _tls.stop = self.stop_flag
        p = self._provider()
        if not self.stoken:
            if not self._refresh_session():
                raise QuarkError(self.error or "no stoken")
        try:
            return p.sign(self.pwd_id, self.stoken, self.fid, self.fid_token)
        except Exception:
            # stoken/fid_token expired or session-bound mismatch -> refresh once and retry
            if not self._refresh_session():
                raise
            return p.sign(self.pwd_id, self.stoken, self.fid, self.fid_token)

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

    def stream_url(self):
        """A freshly signed single-use download URL for external streaming (remux player).
        Reuses a live slot URL when possible; signs a new one otherwise. Never mutates state."""
        with self.slot_lock:
            for s in self.slots:
                if s.get("url") and time.time() - s.get("at", 0) < SLOT_TTL_SEC:
                    return s["url"]
        return self._sign_one()

    # ---- workers
    def _worker(self, wid, stop=None, q=None):
        stop = stop or self.stop_flag
        if q is None:
            q = self.q
        slot_idx = wid % self.n_slots
        holder = {"conn": None, "url": None}
        with self._holders_lock:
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
                        t0 = time.monotonic()
                        data = fetch_range(url, start, end, holder,
                                           extra_headers=self.download_headers())
                        self.mgr.pace(len(data))
                        dt = max(0.001, time.monotonic() - t0)
                        rate = len(data) / dt
                        with self.slot_lock:
                            old = s.get("ewma") or rate
                            s["ewma"] = old * 0.7 + rate * 0.3
                            s["errs"] = max(0, int(s.get("errs") or 0) - 1)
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
                        if self.mgr.settings.get("fsync_chunks"):
                            os.fsync(fd)
                        ok = True
                        break
                    except Exception:
                        if stop.is_set():
                            break
                        with self.slot_lock:
                            s["errs"] = int(s.get("errs") or 0) + 2
                            s["ewma"] = (s.get("ewma") or 1000000) * 0.5
                        self._refresh_slot(slot_idx)
                        self.mgr.report_slot_error()
                        time.sleep(min(0.4 + attempt * 0.6, 5.0))
                if ok:
                    with self.lock:
                        self.done.add(idx)
                        self.inflight -= 1
                        self.bytes_done += expect
                        self._save_counter += 1
                        need_save = self._save_counter % 20 == 0
                        if self.mgr.settings.get("milestone_notify"):
                            pct = self.bytes_done / max(1, self.size)
                            for m in (0.5, 0.9):
                                if pct >= m and m not in self._milestones:
                                    self._milestones.add(m)
                                    self.mgr.on_milestone(self.name, int(m * 100))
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
            with self._holders_lock:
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
            "path": self.path, "shards": shards, "sha256": self.sha256,
            "priority": self.priority,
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
        self._parse_events = {}
        self._parse_lock = threading.Lock()
        self._done_batch = []
        self._done_batch_lock = threading.Lock()
        self._done_batch_timer = None
        self.paused_all = False
        self.last_seen = time.time()
        self.last_parse_summary = None
        self.pending = None
        self.on_quick = None   # injected by server: open UI window when needed
        self.on_notify = None  # injected by server: Windows tray notification (title, msg)
        self.last_notify_path = ""
        self.history = []
        self._load_history()
        self.subscriptions = []
        self._load_subs()
        self._clip_last = ""
        self._power_at = 0.0
        self._power_action = ""
        self._power_armed = False
        self._lock = threading.RLock()
        self.on_milestone = None   # injected by server: toast at 50% / 90%
        self.on_remote_toggle = None  # injected by server: start/stop LAN listener
        self._pace_lock = threading.Lock()
        self._pace_tokens = 0.0
        self._pace_last = time.monotonic()
        self._err_times = []
        self._err_lock = threading.Lock()
        self._cooldown_until = 0.0
        self._net_ok = True
        self._last_net_check = 0.0
        self._load_tasks()
        if self.settings.get("autostart"):
            apply_autostart(True)   # keep the registry path in sync after an exe move
        if self.settings.get("context_menu"):
            apply_context_menu(True)
        if self.settings.get("uc_cookie"):
            providers.set_uc_cookie(self.settings["uc_cookie"])
        threading.Thread(target=self._ticker, daemon=True).start()
        threading.Thread(target=self._clip_watcher, daemon=True).start()
        threading.Thread(target=self._sub_loop, daemon=True).start()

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
        for fk in ("min_free_gb", "speed_limit_mb", "limit_mb", "max_task_hours"):
            if fk in patch:
                try:
                    self.settings[fk] = max(0.0, float(patch[fk]))
                except Exception:
                    pass
        for ik in ("limit_start_hour", "limit_end_hour", "ui_scale"):
            if ik in patch:
                try:
                    self.settings[ik] = int(patch[ik])
                except Exception:
                    pass
        for bk in ("auto_organize", "auto_unzip", "hash_on_done", "milestone_notify",
                   "dedup_check", "short_first"):
            if bk in patch:
                self.settings[bk] = bool(patch[bk])
        if "context_menu" in patch:
            self.settings["context_menu"] = bool(patch["context_menu"])
            apply_context_menu(self.settings["context_menu"])
        if "uc_cookie" in patch:
            self.settings["uc_cookie"] = str(patch["uc_cookie"] or "").strip()
            providers.set_uc_cookie(self.settings["uc_cookie"])
        if "post_cmd" in patch:
            self.settings["post_cmd"] = str(patch["post_cmd"] or "")[:500]
        if "play_player" in patch:
            self.settings["play_player"] = str(patch["play_player"] or "auto")
        if "theme" in patch:
            th = str(patch["theme"] or "klee")
            self.settings["theme"] = th if th in ("klee", "raiden", "nahida", "zhongli", "furina") else "klee"
        if "klee_easter" in patch:
            self.settings["klee_easter"] = bool(patch["klee_easter"])
        if "pet_enabled" in patch:
            self.settings["pet_enabled"] = bool(patch["pet_enabled"])
        if "notify_batch" in patch:
            self.settings["notify_batch"] = bool(patch["notify_batch"])
        if "webhook_url" in patch:
            self.settings["webhook_url"] = str(patch["webhook_url"] or "").strip()[:500]
        if "webhook_events" in patch:
            self.settings["webhook_events"] = str(patch["webhook_events"] or "done,error")
        if "remote_enabled" in patch:
            en = bool(patch["remote_enabled"])
            self.settings["remote_enabled"] = en
            if en and not self.settings.get("remote_token"):
                self.settings["remote_token"] = uuid.uuid4().hex
            if self.on_remote_toggle:
                try:
                    self.on_remote_toggle(en)
                except Exception:
                    pass
        if "remote_token" in patch and patch["remote_token"]:
            self.settings["remote_token"] = str(patch["remote_token"]).strip()
        for bk in ("fsync_chunks", "unzip_archive", "media_info"):
            if bk in patch:
                self.settings[bk] = bool(patch[bk])
        if "sub_interval_h" in patch:
            try:
                self.settings["sub_interval_h"] = max(1, int(patch["sub_interval_h"]))
            except Exception:
                pass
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

    # ---- pacing, backoff and diagnostics
    def current_speed_cap(self):
        """Effective global speed cap in bytes/s (0 = unlimited)."""
        try:
            st = int(self.settings.get("limit_start_hour", -1))
            en = int(self.settings.get("limit_end_hour", 6))
            if 0 <= st <= 23 and 0 <= en <= 23:
                h = time.localtime().tm_hour
                in_win = (st <= h < en) if st < en else (h >= st or h < en)
                if in_win:
                    v = float(self.settings.get("limit_mb") or 0)
                    if v > 0:
                        return v * 1048576
            v = float(self.settings.get("speed_limit_mb") or 0)
            return v * 1048576 if v > 0 else 0
        except Exception:
            return 0

    def pace(self, nbytes):
        """Global token-bucket pacing shared by all workers."""
        cap = self.current_speed_cap()
        if cap <= 0 or nbytes <= 0:
            return
        now = time.monotonic()
        with self._pace_lock:
            tokens = min(cap * 2.0, self._pace_tokens + cap * (now - self._pace_last))
            if tokens >= nbytes:
                self._pace_tokens = tokens - nbytes
                self._pace_last = now
                return
            wait = (nbytes - tokens) / cap
            self._pace_tokens = 0.0
            self._pace_last = now + wait
        if wait > 0:
            time.sleep(min(wait, 5.0))

    def report_slot_error(self):
        """If CDN rejections spike, cool down new scheduling briefly."""
        now = time.time()
        with self._err_lock:
            self._err_times = [t for t in self._err_times if now - t < 20]
            self._err_times.append(now)
            if len(self._err_times) >= 24:
                self._cooldown_until = max(self._cooldown_until, now + COOLDOWN_SEC)
                self._err_times = []

    def _check_network(self, now):
        """Quick reachability probe so a waking laptop recovers without waiting 90s."""
        if now - self._last_net_check < 10:
            return self._net_ok
        self._last_net_check = now
        ok = False
        try:
            s = socket.create_connection(("drive-pc.quark.cn", 443), timeout=2)
            s.close()
            ok = True
        except Exception:
            pass
        was = self._net_ok
        self._net_ok = ok
        return ok and not was

    def export_settings(self):
        s = dict(self.settings)
        return json.dumps(s, ensure_ascii=False, indent=1)

    def import_settings(self, raw: str):
        obj = json.loads(raw)
        if not isinstance(obj, dict):
            raise ValueError("设置文件格式不对")
        allowed = set(DEFAULT_SETTINGS)
        self.update_settings({k: v for k, v in obj.items() if k in allowed})
        return self.settings

    def self_test(self, pwd_id="", passcode="", pan=providers.PAN_QUARK):
        """Layered diagnostics: signing / Range / disk write, without copying third-party code."""
        out = []
        # 1) network
        try:
            t0 = time.time()
            host = "pc-api.uc.cn" if pan == providers.PAN_UC else "drive-pc.quark.cn"
            s = socket.create_connection((host, 443), timeout=4)
            s.close()
            out.append({"step": "网络与 TLS 连通（%s）" % host, "ok": True,
                        "ms": int((time.time() - t0) * 1000)})
        except Exception as e:
            out.append({"step": "网络与 TLS 连通", "ok": False, "error": str(e)[:120]})
            return out
        # 2) signing (use an active task, or caller-supplied share)
        probe = None
        for t in self.tasks.values():
            if t.status in ("downloading", "signing", "queued", "paused", "error"):
                probe = t
                break
        url = ""
        try:
            t0 = time.time()
            if probe is not None:
                url = probe._sign_one()
            elif pwd_id:
                prov = providers.provider_for(pan)
                s = self.session_for(pwd_id, passcode or "", pan)
                tree, _ = prov.build_tree(pwd_id, s["stoken"])
                def _first_file(node):
                    if not _is_dir(node):
                        return node
                    for c in (node.get("children") or []):
                        r = _first_file(c)
                        if r:
                            return r
                    return None
                f = _first_file(tree)
                if not f:
                    raise RuntimeError("分享里没有文件")
                tok = prov.find_fid_token(pwd_id, s["stoken"], f.get("pdir_fid") or "", f["fid"])
                url = prov.sign(pwd_id, s["stoken"], f["fid"], tok)
            else:
                out.append({"step": "签发直链", "ok": None, "error": "没有活动任务，可先粘贴链接解析"})
            if url:
                out.append({"step": "签发直链", "ok": True, "ms": int((time.time() - t0) * 1000)})
        except Exception as e:
            out.append({"step": "签发直链", "ok": False, "error": str(e)[:140]})
        # 3) Range request
        if url:
            try:
                t0 = time.time()
                holder = {"conn": None, "url": None}
                try:
                    data = fetch_range(url, 0, min(65535, 1023), holder)
                    out.append({"step": "CDN Range 分片", "ok": len(data) > 0,
                                "ms": int((time.time() - t0) * 1000), "bytes": len(data)})
                finally:
                    if holder.get("conn"):
                        holder["conn"].close()
            except Exception as e:
                out.append({"step": "CDN Range 分片", "ok": False, "error": str(e)[:140]})
        # 4) disk
        try:
            t0 = time.time()
            p = os.path.join(DATA_DIR, ".selftest.tmp")
            with open(p, "wb") as f:
                f.write(b"KLEE" * 4096)
                f.flush()
            os.remove(p)
            out.append({"step": "目标盘写入", "ok": True, "ms": int((time.time() - t0) * 1000),
                        "free_gb": round(disk_free_bytes(self.settings["dest_dir"]) / 1073741824, 1)})
        except Exception as e:
            out.append({"step": "目标盘写入", "ok": False, "error": str(e)[:140]})
        return out

    # ---- webhook notifications
    def _send_webhook(self, event, task):
        url = (self.settings.get("webhook_url") or "").strip()
        if not url:
            return
        evs = [x.strip() for x in (self.settings.get("webhook_events") or "done,error").split(",")]
        if event not in evs:
            return
        sz = task.size
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if sz < 1024 or unit == "TB":
                break
            sz /= 1024.0
        size_txt = ("%.1f %s" % (sz, unit)) if unit != "B" else ("%d B" % sz)
        msg = ("KLEE %s：%s（%s）" % ("下载完成" if event == "done" else "下载出错",
                                   task.name, size_txt))
        if event == "error" and task.error:
            msg += " · " + task.error
        if "qyapi.weixin.qq.com" in url:
            body = {"msgtype": "text", "text": {"content": msg}}
        elif "oapi.dingtalk.com" in url:
            body = {"msgtype": "text", "text": {"content": msg}}
        else:
            body = {"event": event, "app": "KLEE", "name": task.name, "size": task.size,
                    "path": task.path, "error": task.error, "message": msg, "ts": time.time()}
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        def _post():
            try:
                req = urllib.request.Request(url, data=data,
                                             headers={"Content-Type": "application/json;charset=UTF-8",
                                                      "User-Agent": "KLEE-webhook/1.10"})
                urllib.request.urlopen(req, timeout=10).read()
                log.event("webhook", "%s -> %s ok" % (event, task.name[:50]))
            except Exception as e:
                log.error("webhook", "%s -> %s failed" % (event, task.name[:50]), exc=e)
        threading.Thread(target=_post, daemon=True).start()

    # ---- share subscriptions
    def _load_subs(self):
        try:
            with open(SUBS_PATH, "r", encoding="utf-8") as f:
                items = json.load(f)
            if isinstance(items, list):
                self.subscriptions = [x for x in items if isinstance(x, dict) and x.get("pwd_id")]
        except Exception:
            self.subscriptions = []

    def _save_subs(self):
        try:
            tmp = SUBS_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.subscriptions, f, ensure_ascii=False, indent=1)
            os.replace(tmp, SUBS_PATH)
        except Exception:
            pass

    def _flat_files(self, node, prefix=""):
        out = []
        for c in (node.get("children") or []):
            name = c.get("name") or ""
            rel = (prefix + "/" + name) if prefix else name
            if c.get("dir"):
                out.extend(self._flat_files(c, rel))
            else:
                out.append({"fid": c.get("fid") or "", "name": name, "relpath": rel,
                            "size": int(c.get("size") or 0),
                            "pdir_fid": c.get("pdir_fid") or "",
                            "fid_token": c.get("share_fid_token") or ""})
        return out

    def sub_add(self, text, dest_dir=""):
        pan, pwd_id, passcode = providers.detect_link(text)
        s = self.session_for(pwd_id, passcode, pan)
        tree, stats = providers.provider_for(pan).build_tree(pwd_id, s["stoken"])
        files = self._flat_files(tree)
        sid = uuid.uuid4().hex[:10]
        entry = {
            "id": sid, "pan": pan, "pwd_id": pwd_id, "passcode": passcode,
            "title": s.get("title") or pwd_id, "url": "https://%s/s/%s" % (
                "pan.quark.cn" if pan == providers.PAN_QUARK else "drive.uc.cn", pwd_id),
            "dest_dir": (dest_dir or "").strip() or self.settings["dest_dir"],
            "seen": {f["fid"]: f["size"] for f in files},
            "file_count": len(files), "last_scan": time.time(), "created": time.time(),
        }
        self.subscriptions = [x for x in self.subscriptions
                              if not (x.get("pan") == pan and x.get("pwd_id") == pwd_id)]
        self.subscriptions.insert(0, entry)
        self._save_subs()
        return entry

    def sub_remove(self, sid):
        before = len(self.subscriptions)
        self.subscriptions = [x for x in self.subscriptions if x.get("id") != sid]
        self._save_subs()
        return len(self.subscriptions) < before

    def sub_list(self):
        return list(self.subscriptions)

    def sub_scan(self, force=False):
        """Scan subscriptions for new files; returns {scan_count, new_tasks, errors}."""
        interval = max(1, float(self.settings.get("sub_interval_h") or 6)) * 3600
        now = time.time()
        scanned, added, errors = 0, 0, []
        for sub in list(self.subscriptions):
            if not force and now - float(sub.get("last_scan") or 0) < interval:
                continue
            scanned += 1
            try:
                s = self.session_for(sub["pwd_id"], sub.get("passcode") or "", sub.get("pan") or "quark")
                tree, _ = providers.provider_for(sub.get("pan") or "quark").build_tree(
                    sub["pwd_id"], s["stoken"])
                files = self._flat_files(tree)
                seen = sub.get("seen") or {}
                fresh = [f for f in files
                         if f["fid"] and f["fid"] not in seen and f["size"] > 0]
                if fresh:
                    ids = self.create_tasks(sub["pwd_id"], sub.get("passcode") or "", fresh,
                                            sub.get("dest_dir") or "", pan=sub.get("pan") or "quark")
                    added += len(ids)
                sub["seen"] = {f["fid"]: f["size"] for f in files}
                sub["file_count"] = len(files)
                sub["last_scan"] = now
                self._save_subs()
            except Exception as e:
                errors.append("%s: %s" % (sub.get("title") or sub.get("pwd_id"), str(e)[:100]))
        return {"scanned": scanned, "added": added, "errors": errors}

    def _sub_loop(self):
        while True:
            time.sleep(600)
            try:
                if self.subscriptions:
                    self.sub_scan()
            except Exception:
                pass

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
                t._migrate_path()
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

    def queue_export(self):
        out = []
        with self._lock:
            for tid in self.order:
                t = self.tasks.get(tid)
                if not t:
                    continue
                spec = t.to_spec()
                spec["done"] = sorted(t.done)
                out.append(spec)
        return json.dumps(out, ensure_ascii=False, indent=1)

    def queue_import(self, raw):
        items = json.loads(raw)
        if not isinstance(items, list):
            raise ValueError("队列文件格式不对")
        added = 0
        for sp in items:
            if not isinstance(sp, dict) or not sp.get("pwd_id") or not sp.get("fid"):
                continue
            tid = sp.get("id") or uuid.uuid4().hex[:10]
            if tid in self.tasks:
                continue
            sp["id"] = tid
            if sp.get("status") in ("downloading", "signing", "verifying"):
                sp["status"] = "queued"
            t = DownloadTask(self, sp)
            self.tasks[t.id] = t
            self.order.append(t.id)
            t.save_state()
            added += 1
        if added:
            self.save_tasks()
            self.schedule()
        return added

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
            "pan": task.pan, "pwd_id": task.pwd_id, "passcode": task.passcode, "fid": task.fid,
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
                                    h.get("dest_dir") or "", allow_dup=True,
                                    pan=h.get("pan") or providers.PAN_QUARK)
            return {"created": ids}
        except Exception as e:
            return {"created": [], "error": str(e)[:160]}

    # ---- share session
    def session_for(self, pwd_id, passcode="", pan=providers.PAN_QUARK):
        key = (pan, pwd_id)
        s = self.sessions.get(key)
        if s and time.time() - s["ts"] < 20 * 60 and (not passcode or s["passcode"] == passcode):
            return s
        info = providers.provider_for(pan).token(pwd_id, passcode or "")
        s = {"stoken": info["stoken"], "title": info["title"], "author": info["author"],
             "passcode": passcode or "", "pan": pan, "ts": time.time()}
        self.sessions[key] = s
        return s

    def cancel_parse(self, text: str = ""):
        with self._parse_lock:
            items = [(k, ev) for k, ev in self._parse_events.items()
                     if not text or k == text]
        for _, ev in items:
            ev.set()
        abort_http()
        return len(items)

    def parse_share(self, text: str):
        pan, pwd_id, passcode = providers.detect_link(text)
        ev = threading.Event()
        prev_stop = getattr(_tls, "stop", None)
        _tls.stop = ev
        with self._parse_lock:
            self._parse_events[text] = ev
        try:
            s = self.session_for(pwd_id, passcode, pan)
            tree, stats = providers.provider_for(pan).build_tree(pwd_id, s["stoken"])
        finally:
            with self._parse_lock:
                self._parse_events.pop(text, None)
            _tls.stop = prev_stop
        if ev.is_set():
            raise QuarkError("已取消解析")
        # Keep a compact, non-sensitive summary for the diagnostic report; this is
        # what catches silent data bugs (e.g. every node mtime=0) without uploading links.
        try:
            nodes, samples = [], []
            def _walk(ns):
                for n in ns:
                    nodes.append(n)
                    if not n.get("dir") and len(samples) < 3:
                        samples.append({"name": n.get("name", ""),
                                        "size": n.get("size", 0), "mtime": n.get("mtime", 0)})
                    if n.get("children"):
                        _walk(n["children"])
            _walk(tree)
            self.last_parse_summary = {
                "pan": pan, "title": s.get("title", ""),
                "files": stats.get("files", 0), "dirs": stats.get("dirs", 0),
                "size": stats.get("size", 0), "truncated": stats.get("truncated", False),
                "mtime_total": len(nodes),
                "mtime_nonzero": sum(1 for n in nodes if int(n.get("mtime") or 0) > 0),
                "samples": samples,
            }
        except Exception:
            pass
        return {
            "pan": pan, "pwd_id": pwd_id, "passcode": passcode, "title": s["title"],
            "author": s["author"], "stoken": s["stoken"], "tree": tree, "stats": stats,
        }

    # ---- task creation
    def create_tasks(self, pwd_id: str, passcode: str, items: list, dest_dir: str = "",
                     allow_dup: bool = False, pan: str = providers.PAN_QUARK,
                     stoken: str = ""):
        s = self.session_for(pwd_id, passcode or "", pan)
        # If the browser just parsed with this stoken, reuse it so fid_tokens stay valid
        # and we never need a blocking fresh_token() round-trip.
        stoken = stoken or s["stoken"]
        prov = providers.provider_for(pan)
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
                        lst, total = prov.detail(pwd_id, stoken, pdir_fid, page)
                        for x in lst:
                            if not _is_dir(x):
                                m[x["fid"]] = x.get("share_fid_token") or ""
                        if page * len(lst) >= total or not lst:
                            break
                        page += 1
                        time.sleep(0.02)
                except Exception:
                    pass
                token_cache[pdir_fid] = m
            return token_cache[pdir_fid].get(fid, "")

        created = []
        for it in items:
            try:
                pdir_fid = it.get("pdir_fid") or ""
                fid_token = it.get("fid_token") or ""
                if not fid_token and pdir_fid:
                    fid_token = fresh_token(pdir_fid, it["fid"]) or ""
                spec = {
                    "id": uuid.uuid4().hex[:10],
                    "pan": pan, "pwd_id": pwd_id, "passcode": passcode or "", "stoken": stoken,
                    "fid": it["fid"], "fid_token": fid_token, "pdir_fid": pdir_fid,
                    "name": it["name"], "relpath": it.get("relpath") or it["name"],
                    "size": int(it["size"]), "dest_dir": dest,
                    "status": "paused" if self.paused_all else "queued",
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
                # same-name protection: never overwrite a different existing file
                if os.path.exists(t.path) and t.size > 0 and os.path.getsize(t.path) != t.size:
                    stem, ext = os.path.splitext(t.path)
                    n = 1
                    while True:
                        alt = "%s (%d)%s" % (stem, n, ext)
                        if not os.path.exists(alt):
                            t.path = alt
                            break
                        n += 1
                        if n > 99:
                            break
                if os.path.exists(t.path) and os.path.getsize(t.path) == t.size and t.size > 0:
                    t.done = set(range(t.nchunk))
                    t.bytes_done = t.size
                    t.status = "done"
                # duplicate download warning by name + size against history
                if not allow_dup and self.settings.get("dedup_check", True):
                    dup_hist = any(h.get("name") == t.name and h.get("size") == t.size
                                   for h in self.history)
                    if dup_hist:
                        continue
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

    def sign_phone(self, pan, pwd_id, passcode, item):
        """Sign one anonymous CDN direct url for M3 phone direct-download.

        Returns (url, download_headers) or raises. Uses the already-verified
        stoken / fid_token chain so the phone never needs to touch the pan API
        (no CORS, no Referer mismatch, no login).
        """
        s = self.session_for(pwd_id, passcode or "", pan)
        stoken = s["stoken"]
        prov = providers.provider_for(pan)
        fid = item["fid"]
        pdir_fid = item.get("pdir_fid") or ""
        fid_token = prov.find_fid_token(pwd_id, stoken, pdir_fid, fid) or (item.get("fid_token") or "")
        url = prov.sign(pwd_id, stoken, fid, fid_token)
        return url, prov.download_headers()

    # ---- scheduling
    def _active_count(self):
        return sum(1 for t in self.tasks.values() if t.status in ("downloading", "signing"))

    def schedule(self):
        if self.paused_all:
            return
        if time.time() < self._cooldown_until:
            return
        with self._lock:
            active = self._active_count()
            limit = int(self.settings.get("max_concurrent", 2))
            ids = list(self.order)
            if self.settings.get("short_first"):
                ids.sort(key=lambda i: (-(self.tasks[i].priority if i in self.tasks else 0),
                                        self.tasks[i].size if i in self.tasks else 0))
            for tid in ids:
                if active >= limit:
                    break
                t = self.tasks.get(tid)
                if t and t.status == "queued":
                    t.start()
                    if t.status in ("downloading", "signing"):
                        active += 1

    def _queue_done_notify(self, name, path):
        """Coalesce a burst of small-file completions into one popup + one sound."""
        if not (self.settings.get("notify_done", True) and self.on_notify):
            return
        self.last_notify_path = path
        if not self.settings.get("notify_batch", True):
            self._flush_done_notify([name])
            return
        with self._done_batch_lock:
            self._done_batch.append(name or "")
            if self._done_batch_timer and self._done_batch_timer.is_alive():
                return
            t = threading.Timer(DONE_NOTIFY_MERGE_SEC, self._flush_done_notify)
            t.daemon = True
            self._done_batch_timer = t
            t.start()

    def _flush_done_notify(self, names=None):
        if names is None:
            with self._done_batch_lock:
                names = list(self._done_batch)
                self._done_batch.clear()
                self._done_batch_timer = None
        if not names:
            return
        # When the pixel pet is on, it speaks completion lines itself; playing
        # klee_done.wav here too would overlap two voices on the same event.
        if self.settings.get("sound_on_done", True) and not self.settings.get("pet_enabled", False):
            if not _play_done_sound():
                try:
                    import winsound
                    winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
                except Exception:
                    pass
        try:
            self.on_notify(names[-1], len(names))
        except Exception:
            pass

    def on_task_finished(self, task):
        self._record_history(task)
        self._send_webhook("done", task)
        self._queue_done_notify(task.name, task.path)
        self.save_tasks()
        self.schedule()
        self._check_after_all()

    def on_task_error(self, task):
        self._send_webhook("error", task)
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
        """Poll clipboard for quark / UC share links; feed them through quick_add()."""
        pat = re.compile(r"(?:pan\.quark\.cn|drive\.uc\.cn|fast\.uc\.cn)/s/([0-9a-zA-Z]+)")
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
            log.event("clip", "clipboard share link detected -> quick_add (%s)" % txt[:80])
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
        elif action == "top":
            t.priority = 1
            with self._lock:
                if tid in self.order:
                    self.order.remove(tid)
                    self.order.insert(0, tid)
            self.save_tasks()
            self.schedule()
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

    def pause_all(self):
        """Global pause: gate the scheduler so no queued/error task restarts on its own."""
        self.paused_all = True
        n = 0
        with self._lock:
            for t in list(self.tasks.values()):
                if t.status in ("downloading", "signing", "queued", "error"):
                    if t.status == "error":
                        t.status = "paused"
                    else:
                        t.pause()
                    n += 1
        self.save_tasks()
        log.event("queue", "pause_all: global gate on, paused %d tasks" % n)
        return n

    def resume_all(self):
        self.paused_all = False
        n = 0
        with self._lock:
            for t in list(self.tasks.values()):
                if t.status in ("paused", "error"):
                    t.status = "queued"
                    n += 1
        self.save_tasks()
        self.schedule()
        log.event("queue", "resume_all: global gate off, resumed %d tasks" % n)
        return n

    def batch_delete(self, ids=None, scope="selected"):
        """Cancel active downloads (deleting partial files) and remove tasks from the queue."""
        with self._lock:
            if scope == "all":
                targets = list(self.tasks.values())
            elif scope == "done":
                targets = [t for t in self.tasks.values()
                           if t.status in ("done", "canceled", "error")]
            else:
                wanted = set(ids or [])
                targets = [t for t in self.tasks.values() if t.id in wanted]
        n = 0
        for t in targets:
            ok, _ = self.task_action(t.id, "cancel")
            if ok:
                n += 1
        self.save_tasks()
        self.schedule()
        log.event("queue", "batch_delete scope=%s removed=%d" % (scope, n))
        return n

    # ---- speed ticker
    def _ticker(self):
        while True:
            time.sleep(0.5)
            now = time.time()
            if now >= self._cooldown_until and self._cooldown_until:
                self._cooldown_until = 0.0
                self.schedule()
            min_gb = float(self.settings.get("min_free_gb") or 0)
            low_disk = min_gb > 0 and disk_free_bytes(self.settings["dest_dir"]) < min_gb * 1073741824
            if low_disk and not getattr(self, "_low_disk_logged", False):
                self._low_disk_logged = True
                log.error("disk", "free space below %.1f GB -> pausing queue (%.1f GB free)"
                          % (min_gb, disk_free_bytes(self.settings["dest_dir"]) / 1073741824))
            elif not low_disk:
                self._low_disk_logged = False
            for t in list(self.tasks.values()):
                if low_disk and t.status in ("downloading", "signing", "queued"):
                    t.pause()
                    t.error = "磁盘剩余空间低于 %.1f GB，已暂停" % min_gb
                    continue
                max_h = float(self.settings.get("max_task_hours") or 0)
                if max_h > 0 and t.status in ("downloading", "signing") and \
                        t.active_secs + (now - t.run_since if t.run_since else 0) > max_h * 3600:
                    t.pause()
                    t.error = "超过单任务时长上限 %.1f 小时，已暂停" % max_h
                    continue
                if t.status in ("downloading", "signing"):
                    t.keepalive(now)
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
                        thresh_mb = 0.5 if t.pan == providers.PAN_UC else 6
                        if t.speed < thresh_mb * 1048576:
                            if not t.slow_since:
                                t.slow_since = now
                        else:
                            t.slow_since = 0.0
                    if t.status in ("downloading", "signing") and \
                            (now - getattr(t, "_last_progress_t", now)) > STALL_TIMEOUT:
                        if self._check_network(now) and t.status in ("downloading", "signing"):
                            # network just came back -> re-sign slots instead of failing the task
                            log.event("net", "network recovered -> re-sign %d slots for %s"
                                      % (len(t.slots), t.name[:50]))
                            for i in range(len(t.slots)):
                                t._refresh_slot(i)
                            t._last_progress_t = now
                            t.slow_since = 0.0
                        else:
                            t._fail("下载停滞：%d 秒无进度" % STALL_TIMEOUT)
                elif t.status == "verifying":
                    t.speed = 0.0
                elif t.status in ("paused", "done", "error"):
                    t.speed = 0.0
                # auto retry errored tasks (bounded, staggered); never while global pause is on
                if not self.paused_all and t.status == "error" and self.settings.get("auto_retry", True):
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
            "paused_all": bool(self.paused_all),
            "pending": pending,
            "power": ({"action": self._power_action, "left": max(0, int(self._power_at - time.time()))}
                      if self._power_at else None),
            "engine": {"speed_cap": self.current_speed_cap() // 1048576,
                       "cooldown": max(0, int(self._cooldown_until - time.time()))},
        }

    def quick_add(self, text: str):
        """Queue a share link coming from the browser extension; consumed by the next /api/state poll."""
        with self._lock:
            self.pending = {"text": text, "ts": time.time()}
