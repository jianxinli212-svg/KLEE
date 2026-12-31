# -*- coding: utf-8 -*-
"""KLEE self-updater backed by GitHub Releases.

Design notes (Windows PyInstaller onefile):
- Check: GET api.github.com/repos/<REPO>/releases/latest, compare tag_name to VERSION.
- Download: stream the KLEE.exe asset to <exe>.part, verify byte size + PE 'MZ' header,
  then atomically promote to <exe>.new.
- Apply: spawn a detached second copy of the SAME exe with `--apply-update <state.json>`.
  The child waits for the parent PID to exit, moves the running exe aside to `.bak`,
  replaces it with `.new`, relaunches the fresh exe and removes the state file.
  No cmd.exe / PowerShell / external updater binary needed, so EDR stays quiet.
"""
import ctypes
import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.dirname(os.path.abspath(__file__)), "KLEE")
STATE_PATH = os.path.join(DATA_DIR, "update.json")

VERSION = "1.15.11"
REPO = "jianxinli212-svg/KLEE"
LATEST_API = "https://api.github.com/repos/%s/releases/latest" % REPO
RELEASES_API = "https://api.github.com/repos/%s/releases?per_page=30" % REPO
ASSET_NAME = "KLEE.exe"
UA = "KLEE-updater/%s" % VERSION

CHECK_CACHE_SEC = 300
DETACHED_FLAGS = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP

STATE = {
    "current": VERSION,
    "checking": False,
    "available": False,
    "latest": "",
    "tag": "",
    "name": "",
    "notes": "",
    "release_url": "",
    "asset_url": "",
    "asset_size": 0,
    "downloading": False,
    "downloaded": 0,
    "total": 0,
    "progress": 0.0,
    "restarting": False,
    "error": "",
    "last_check": 0.0,
}
_LOCK = threading.RLock()
_CACHE = {"ts": 0.0, "result": None}
_RELEASES_CACHE = {"ts": 0.0, "list": None}
_UNVERIFIED = False   # flipped once if this machine's MITM proxy breaks cert verification


def version_tuple(s):
    m = re.search(r"(\d+)\s*\.\s*(\d+)\s*\.\s*(\d+)", str(s or ""))
    if not m:
        return (0, 0, 0)
    return tuple(int(x) for x in m.groups())


def status():
    with _LOCK:
        return dict(STATE)


def _ctx(unverified=False):
    if unverified:
        return ssl._create_unverified_context()
    return ssl.create_default_context()


def _urlopen(req, timeout=20, allow_downgrade=True):
    """Strict TLS first. A local MITM proxy may break cert checks on the API
    (metadata only). Never downgrade when fetching the executable itself:
    `allow_downgrade=False` keeps strict TLS so a tampered binary is rejected.
    """
    global _UNVERIFIED
    try:
        return urllib.request.urlopen(req, timeout=timeout, context=_ctx(False))
    except urllib.error.URLError as e:
        if (allow_downgrade and _UNVERIFIED
                and isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError)):
            return urllib.request.urlopen(req, timeout=timeout, context=_ctx(True))
        if (allow_downgrade and not _UNVERIFIED
                and isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError)):
            _UNVERIFIED = True  # only for metadata reads, never for the exe
            return urllib.request.urlopen(req, timeout=timeout, context=_ctx(True))
        raise


def check_update(force=False, current=VERSION):
    """Return the latest release info and whether it is newer than `current`."""
    now = time.time()
    with _LOCK:
        STATE["current"] = current
        if not force and _CACHE["result"] and now - _CACHE["ts"] < CHECK_CACHE_SEC:
            cached = dict(_CACHE["result"])
            cached["available"] = version_tuple(cached["latest"]) > version_tuple(current)
            cached["current"] = current
            cached["checking"] = False
            with _LOCK:
                STATE.update({k: cached[k] for k in ("current", "available")})
            return dict(STATE)
        STATE["checking"] = True
        STATE["error"] = ""

    try:
        req = urllib.request.Request(LATEST_API, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": UA,
        })
        with _urlopen(req, timeout=15) as r:
            rel = json.loads(r.read().decode("utf-8", "replace"))
        tag = str(rel.get("tag_name") or "")
        mt = re.search(r"v?(\d+\.\d+\.\d+)", tag)
        mn = re.search(r"v?(\d+\.\d+\.\d+)", str(rel.get("name") or ""))
        latest = ("v" + (mt or mn).group(1)) if (mt or mn) else tag
        asset_url, asset_size, asset_sha = "", 0, ""
        for a in (rel.get("assets") or []):
            if a.get("name") == ASSET_NAME:
                asset_url = a.get("browser_download_url") or ""
                asset_size = int(a.get("size") or 0)
                # GitHub publishes "sha256:<hex>" in asset.digest; empty on very old API replies
                d = str(a.get("digest") or "")
                if d.lower().startswith("sha256:"):
                    asset_sha = d.split(":", 1)[1].strip().lower()
                break
        res = {
            "tag": tag,
            "latest": latest,
            "name": str(rel.get("name") or tag),
            "notes": str(rel.get("body") or "")[:1200],
            "release_url": str(rel.get("html_url") or ""),
            "asset_url": asset_url,
            "asset_size": asset_size,
            "asset_sha256": asset_sha,
            "available": version_tuple(latest) > version_tuple(current) and bool(asset_url),
            "error": "",
        }
        with _LOCK:
            _CACHE["ts"] = now
            _CACHE["result"] = dict(res)
            STATE.update(res)
            STATE["checking"] = False
            STATE["last_check"] = now
    except Exception as e:
        with _LOCK:
            STATE["checking"] = False
            STATE["error"] = "检查更新失败：%s" % e
    return status()


def _release_to_info(rel):
    """Normalise one GitHub release object to the shape the installer needs."""
    tag = str(rel.get("tag_name") or "")
    mt = re.search(r"v?(\d+\.\d+\.\d+)", tag)
    mn = re.search(r"v?(\d+\.\d+\.\d+)", str(rel.get("name") or ""))
    ver = ("v" + (mt or mn).group(1)) if (mt or mn) else tag
    asset_url, asset_size, asset_sha = "", 0, ""
    for a in (rel.get("assets") or []):
        if a.get("name") == ASSET_NAME:
            asset_url = a.get("browser_download_url") or ""
            asset_size = int(a.get("size") or 0)
            d = str(a.get("digest") or "")
            if d.lower().startswith("sha256:"):
                asset_sha = d.split(":", 1)[1].strip().lower()
            break
    return {
        "tag": tag,
        "version": ver,
        "latest": ver,
        "name": str(rel.get("name") or tag),
        "notes": str(rel.get("body") or "")[:1500],
        "published_at": str(rel.get("published_at") or ""),
        "release_url": str(rel.get("html_url") or ""),
        "asset_url": asset_url,
        "asset_size": asset_size,
        "asset_sha256": asset_sha,
        "prerelease": bool(rel.get("prerelease")),
    }


def list_releases(force=False, current=None):
    """Return every published release (newest first) so the UI can offer
    installing an older version when the latest one misbehaves."""
    current = current or VERSION
    now = time.time()
    rels = None
    with _LOCK:
        if not force and _RELEASES_CACHE["list"] and now - _RELEASES_CACHE["ts"] < CHECK_CACHE_SEC:
            rels = list(_RELEASES_CACHE["list"])
    if rels is None:
        req = urllib.request.Request(RELEASES_API, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": UA,
        })
        with _urlopen(req, timeout=15) as r:
            raw = json.loads(r.read().decode("utf-8", "replace"))
        rels = []
        for rel in raw or []:
            if rel.get("draft"):
                continue
            info = _release_to_info(rel)
            if not re.search(r"\d+\.\d+\.\d+", info["version"]):
                continue
            rels.append(info)
        rels.sort(key=lambda x: version_tuple(x["version"]), reverse=True)
        with _LOCK:
            _RELEASES_CACHE["ts"] = now
            _RELEASES_CACHE["list"] = rels
    cur_t = version_tuple(current)
    out = []
    for info in rels:
        it = dict(info)
        vt = version_tuple(info["version"])
        it["is_current"] = (vt == cur_t)
        it["is_newer"] = (vt > cur_t)
        out.append(it)
    return {"ok": True, "current": current, "releases": out, "error": ""}


def release_info(tag, force=False):
    """Look up one release by tag (or bare version string) for install/rollback."""
    want = str(tag or "").strip()
    if not want:
        raise RuntimeError("未指定版本")
    wt = version_tuple(want)
    for attempt in range(2):
        res = list_releases(force=force or attempt == 1)
        for it in res["releases"]:
            if it["tag"] == want or (wt != (0, 0, 0) and version_tuple(it["version"]) == wt):
                return dict(it)
    raise RuntimeError("未找到版本 %s（可能已被作者移除）" % want)


def note_target(info):
    """Point the status block at the release currently being downloaded,
    so the UI progress line names the right version (works for rollbacks too)."""
    ver = str(info.get("version") or info.get("latest") or "").strip()
    if ver and not ver.startswith("v"):
        ver = "v" + ver
    with _LOCK:
        if ver:
            STATE["latest"] = ver
        if info.get("tag"):
            STATE["tag"] = str(info.get("tag"))
        if info.get("notes"):
            STATE["notes"] = str(info.get("notes"))
        STATE["error"] = ""


def _exe_path():
    return os.path.abspath(sys.executable) if getattr(sys, "frozen", False) else ""


def download_update(info=None, on_progress=None):
    """Download the published KLEE.exe of `info` (latest or a chosen older
    release for rollback) to <exe>.new with size and PE-header validation."""
    info = info or check_update()
    url = info.get("asset_url") or ""
    if not url:
        raise RuntimeError("该版本缺少 KLEE.exe 资产，无法安装")
    exe = _exe_path()
    if not exe:
        raise RuntimeError("源码运行不支持自动替换，请手动更新源码")
    dest, part = exe + ".new", exe + ".part"
    expected = int(info.get("asset_size") or 0)
    expected_sha = str(info.get("asset_sha256") or "").lower()
    for p in (part, dest):
        try:
            if os.path.exists(p):
                os.remove(p)
        except Exception:
            pass
    with _LOCK:
        STATE.update({"downloading": True, "downloaded": 0, "total": expected,
                      "progress": 0.0, "error": ""})
    try:
        # The exe must be authenticated: strict TLS + a SHA-256 digest from the
        # signed GitHub Release. Refuse to install if either is unavailable.
        if not expected_sha or not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
            raise RuntimeError("Release 缺少可用的 sha256 摘要，出于安全考虑拒绝安装")
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with _urlopen(req, timeout=120, allow_downgrade=False) as r, open(part, "wb") as f:
            got = 0
            total = int(r.headers.get("Content-Length") or expected or 0)
            while True:
                chunk = r.read(262144)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                with _LOCK:
                    STATE["downloaded"] = got
                    STATE["total"] = total
                    STATE["progress"] = (got / total) if total else 0.0
                if on_progress:
                    on_progress(got, total)
        if expected and got != expected:
            raise RuntimeError("下载大小不符（%d / %d）" % (got, expected))
        h = hashlib.sha256()
        with open(part, "rb") as f:
            while True:
                blk = f.read(1048576)
                if not blk:
                    break
                h.update(blk)
        if h.hexdigest() != expected_sha:
            raise RuntimeError("更新包 sha256 校验不符（应为 %s…，实为 %s…）"
                               % (expected_sha[:16], h.hexdigest()[:16]))
        with open(part, "rb") as f:
            if f.read(2) != b"MZ":
                raise RuntimeError("下载文件不是有效的 Windows 可执行文件")
        os.replace(part, dest)
        with _LOCK:
            STATE["progress"] = 1.0
        return dest
    except Exception as e:
        try:
            if os.path.exists(part):
                os.remove(part)
        except Exception:
            pass
        with _LOCK:
            STATE["error"] = "下载失败：%s" % e
        raise
    finally:
        with _LOCK:
            STATE["downloading"] = False


def prepare_apply(new_path):
    """Launch a detached sibling instance of this exe to swap the binary after we exit."""
    exe = _exe_path()
    if not exe or not os.path.isfile(new_path):
        raise RuntimeError("无法启动更新程序")
    os.makedirs(DATA_DIR, exist_ok=True)
    payload = {"pid": os.getpid(), "exe": exe, "new": os.path.abspath(new_path), "ts": time.time()}
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    subprocess.Popen(
        [exe, "--apply-update", STATE_PATH],
        cwd=os.path.dirname(exe),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=DETACHED_FLAGS, close_fds=True,
    )
    with _LOCK:
        STATE["restarting"] = True
    return True


def _wait_pid(pid, timeout=30.0):
    if os.name != "nt" or not pid:
        return True
    k = ctypes.windll.kernel32
    k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k.WaitForSingleObject.restype = ctypes.c_uint32
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
    if not h:
        return True  # process already gone
    try:
        return k.WaitForSingleObject(h, int(timeout * 1000)) == 0
    finally:
        k.CloseHandle(h)


def apply_update(state_path):
    """Child-process entry point: wait for parent, swap exe, relaunch KLEE."""
    with open(state_path, "r", encoding="utf-8") as f:
        s = json.load(f)
    exe, new, pid = s["exe"], s["new"], int(s.get("pid") or 0)
    bak = exe + ".bak"
    if os.path.isfile(new):
        if not _wait_pid(pid, 30.0):
            return 1  # parent still alive; leave .new for next boot
        try:
            if os.path.isfile(exe):
                os.replace(exe, bak)
            os.replace(new, exe)
        except Exception:
            if os.path.isfile(bak) and not os.path.isfile(exe):
                try:
                    os.replace(bak, exe)
                except Exception:
                    pass
            return 2
        try:
            subprocess.Popen([exe], cwd=os.path.dirname(exe),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL,
                             creationflags=DETACHED_FLAGS, close_fds=True)
        except Exception:
            pass
    try:
        os.remove(state_path)
    except Exception:
        pass
    return 0


def cleanup_leftovers():
    """Called on normal startup: remove stale download/apply artifacts."""
    exe = _exe_path()
    if exe:
        for suffix in (".part", ".new"):
            p = exe + suffix
            try:
                if os.path.isfile(p):
                    os.remove(p)
            except Exception:
                pass
        bak = exe + ".bak"
        try:
            if os.path.isfile(bak) and os.path.isfile(exe) and os.path.getmtime(exe) >= os.path.getmtime(bak):
                os.remove(bak)
        except Exception:
            pass
    try:
        if os.path.isfile(STATE_PATH):
            os.remove(STATE_PATH)
    except Exception:
        pass
