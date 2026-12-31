# -*- coding: utf-8 -*-
"""KLEE HTTP server: JSON API + static web UI."""
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import diagnose
import engine
import log
import remote
import updater
import winutil
import winframe

# PyInstaller onefile: bundled data lives in sys._MEIPASS
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.abspath(os.path.join(BASE_DIR, "web"))
MGR = None
PET = None
PET_THREAD = None
EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

# 边下边播播放器探测：按优先级查找本机已安装的播放器。
# 每项 (key, 显示名, 候选路径 / PATH 可执行名)。
PLAYER_CANDIDATES = [
    ("potplayer", "PotPlayer", [
        r"D:\PotPlayer\PotPlayerMini64.exe",
        r"C:\Program Files\DAUM\PotPlayer\PotPlayerMini64.exe",
        r"C:\Program Files (x86)\DAUM\PotPlayer\PotPlayerMini.exe",
    ], "PotPlayerMini64.exe"),
    ("vlc", "VLC", [
        r"C:\Program Files\VideoLAN\VLC\vlc.exe",
        r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe",
    ], "vlc.exe"),
    ("mpv", "mpv", [
        r"C:\Program Files\mpv\mpv.exe",
        r"C:\Program Files (x86)\mpv\mpv.exe",
    ], "mpv.exe"),
    ("mpc", "MPC-HC", [
        r"C:\Program Files\MPC-HC\mpc-hc64.exe",
        r"C:\Program Files (x86)\MPC-HC\mpc-hc.exe",
        r"C:\Program Files\MPC-HC\MPC-HC64.exe",
    ], "mpc-hc64.exe"),
]


def _find_player(pref="auto"):
    """Return (exe_path, display_name) for the preferred / first available player."""
    found = {}
    for key, label, paths, binname in PLAYER_CANDIDATES:
        hit = ""
        for p in paths:
            if os.path.isfile(p):
                hit = p
                break
        if not hit:
            hit = shutil.which(binname) or ""
        if hit:
            found[key] = (hit, label)
    if pref and pref != "auto" and pref in found:
        return found[pref]
    for key, label, _paths, _bin in PLAYER_CANDIDATES:
        if key in found:
            return found[key]
    return None


def pet_start():
    """Start the Q-style pixel desktop pet in-process (works in the single exe).

    Runs on its own Win32 message-loop thread; any missing asset (frames.bin /
    voice.zip) degrades gracefully instead of affecting KLEE itself.
    """
    global PET, PET_THREAD
    if PET_THREAD and PET_THREAD.is_alive():
        if PET is not None and getattr(PET, "_stop", None) and PET._stop.is_set():
            PET_THREAD.join(3.0)
            if PET_THREAD.is_alive():
                log.event("pet", "previous thread still alive -> refuse second pet")
                return False
        else:
            return True
    try:
        import pet as petmod
        if not os.path.isfile(petmod.FRAMES_BIN):
            log.event("pet", "frames.bin missing -> pet disabled")
            return False
        port = 17890
        try:
            port = int(open(petmod.PORT_FILE, encoding="ascii").read().strip())
        except Exception:
            pass
        inst = petmod.KleePet(port=port)
        t = threading.Thread(target=inst.start, kwargs={"single_instance": False},
                             name="klee-pet", daemon=True)
        t.start()
        PET, PET_THREAD = inst, t
        log.event("pet", "pixel pet started")
        return True
    except Exception as e:
        log.event("pet", "start failed: %r" % (e,))
        return False


def pet_stop():
    global PET, PET_THREAD
    inst, PET = PET, None
    PET_THREAD = None
    try:
        import pet as _petmod
        _petmod.stop_all_pets()      # primary + spawned extra pets
    except Exception:
        pass
    if inst is not None:
        try:
            inst.request_stop()
            log.event("pet", "pixel pet stopped")
        except Exception:
            pass


def open_window(url: str, size=None):
    """Launch a frameless Edge app window pointing at the local UI."""
    edge = None
    for p in EDGE_CANDIDATES:
        if os.path.exists(p):
            edge = p
            break
    if not edge:
        return False
    profile = os.path.join(engine.DATA_DIR, "edge_profile")
    os.makedirs(profile, exist_ok=True)
    try:
        pos, sz = None, None
        try:
            import winframe
            pos, sz = winframe.launch_position()
        except Exception:
            pass
        args = [edge, "--app=" + url,
                "--window-size=%d,%d" % (sz or size or (1480, 940)),
                "--user-data-dir=" + profile]
        if pos:
            args.append("--window-position=%d,%d" % pos)
        args += ["--no-first-run", "--disable-features=Translate,msEdgeSplitScreen",
                 "--disable-background-mode"]
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def _mark_clean_pid():
    """Tell the watchdog sibling this shutdown is intentional (no relaunch)."""
    try:
        p = os.path.join(engine.DATA_DIR, "pid")
        if os.path.isfile(p):
            with open(p, "r", encoding="ascii") as f:
                d = json.load(f)
            d["clean"] = True
            with open(p, "w", encoding="ascii") as f:
                json.dump(d, f)
    except Exception:
        pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body: bytes, ctype="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _read_body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b"{}"
            return json.loads(raw.decode("utf-8", "replace") or "{}")
        except Exception:
            return {}

    def _stream_info(self, path):
        """Resolve /stream/<taskid> into (task, completed byte runs)."""
        if not path.startswith("/stream/"):
            return None
        tid = path[len("/stream/"):].split("/")[0]
        t = MGR.tasks.get(tid) if MGR else None
        if not t or not os.path.isfile(t.path):
            return None
        if t.status == "done":
            return t, [(0, t.size - 1)] if t.size > 0 else []
        with t.lock:
            done = sorted(t.done)
        runs = []
        for idx in done:
            s = idx * t.chunk
            e = min(t.size, s + t.chunk) - 1
            if s > e:
                continue
            if runs and s <= runs[-1][1] + 1:
                runs[-1] = (runs[-1][0], max(runs[-1][1], e))
            else:
                runs.append((s, e))
        return t, runs

    def _serve_stream(self, head_only=False):
        path = self.path.split("?")[0]
        info = self._stream_info(path)
        if not info:
            return self._json({"error": "stream not found"}, 404)
        t, runs = info
        if not runs:
            return self._json({"error": "还没有已下载完成的片段"}, 503)
        rng = self.headers.get("Range") or ""
        try:
            m = re.search(r"bytes=(\d+)-(\d*)", rng)
            a = int(m.group(1)) if m else 0
            b = int(m.group(2)) if (m and m.group(2)) else t.size - 1
        except Exception:
            a, b = 0, t.size - 1
        b = min(b, t.size - 1)
        # pick the completed run covering `a`, or the next one after it
        chosen = None
        for s, e in runs:
            if s <= a <= e:
                chosen = (a, min(b, e))
                break
            if s > a and chosen is None:
                chosen = (s, min(b, e))
        if chosen is None:
            return self._json({"error": "请求区间尚未下载完成"}, 503)
        s, e = chosen
        ctype = mimetypes.guess_type(t.path)[0] or "application/octet-stream"
        self.send_response(206)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(e - s + 1))
        self.send_header("Content-Range", "bytes %d-%d/%d" % (s, e, t.size))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if head_only:
            return
        try:
            with open(t.path, "rb") as f:
                f.seek(s)
                left = e - s + 1
                while left > 0:
                    chunk = f.read(min(262144, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except Exception:
            pass

    def _serve_remux(self, t):
        """Stream an in-progress download as fragmented MP4 via ffmpeg remuxing the
        live share URL. Works even when the file's moov atom sits at the tail and
        the local copy is still full of holes, and sidesteps Hole-503 entirely."""
        ffmpeg = engine._find_tool(("ffmpeg", "ffmpeg.exe"))
        if not ffmpeg:
            return self._json({"error": "未找到 ffmpeg，无法流式转码播放"}, 503)
        try:
            url = t.stream_url()
        except Exception as e:
            return self._json({"error": "获取直链失败：%s" % e}, 503)
        hdrs = t.download_headers() or {}
        hdr_txt = "".join("%s: %s\r\n" % (k, v) for k, v in hdrs.items())
        cmd = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error",
               "-user_agent", hdrs.get("User-Agent") or "KLEE/1.10"]
        if hdr_txt:
            cmd += ["-headers", hdr_txt]
        if hdrs.get("Referer"):
            cmd += ["-referer", hdrs["Referer"]]
        cmd += ["-i", url, "-c", "copy",
                "-movflags", "frag_keyframe+empty_moov+default_base_moof",
                "-f", "mp4", "pipe:1"]
        try:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, creationflags=0x08000000)
        except Exception as e:
            return self._json({"error": "ffmpeg 启动失败：%s" % e}, 500)
        # stream without Content-Length: switch this connection to HTTP/1.0 semantics
        self.protocol_version = "HTTP/1.0"
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        log.event("play", "remux stream start %s" % t.name[:60])
        try:
            while True:
                blk = proc.stdout.read(262144)
                if not blk:
                    break
                self.wfile.write(blk)
        except Exception:
            pass
        finally:
            try:
                proc.kill()
            except Exception:
                pass
            log.event("play", "remux stream end %s" % t.name[:60])

    def do_HEAD(self):
        if not self._guard():
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.split("?")[0].startswith("/stream/"):
            return self._serve_stream(head_only=True)
        self.send_response(405)
        self.end_headers()

    def _guard(self):
        """Block DNS-rebinding and cross-site CSRF on the local API.

        Only the loopback Host is accepted, and any Origin must be either the
        local UI itself or a browser extension (which talks to /api/quick).
        Legitimate callers without Origin (Edge app nav, CLI, context menu) pass.
        """
        port = self.server.server_address[1]
        host = (self.headers.get("Host") or "").strip().lower()
        allowed_hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port, "[::1]:%d" % port}
        if host and host not in allowed_hosts:
            return False
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin:
            same = origin in ("http://127.0.0.1:%d" % port, "http://localhost:%d" % port,
                              "http://[::1]:%d" % port)
            ext = origin.startswith(("chrome-extension://", "extension://", "moz-extension://"))
            if not (same or ext):
                return False
        return True

    def do_GET(self):
        MGR.last_seen = time.time()
        if not self._guard():
            return self._json({"error": "forbidden"}, 403)
        path = self.path.split("?")[0]
        if path.startswith("/stream/"):
            info = self._stream_info(path)
            if not info:
                return self._json({"error": "stream not found"}, 404)
            t, _runs = info
            # remux=1: fragmented-MP4 live stream from the share URL (works with holes / tail moov)
            if "remux=1" in self.path and t.status != "done":
                return self._serve_remux(t)
            return self._serve_stream()
        if path == "/api/state":
            s = MGR.snapshot()
            ms = getattr(MGR, "last_milestone", None)
            if ms and time.time() - ms.get("ts", 0) < 20:
                s["milestone"] = ms
            return self._json(s)
        if path == "/api/settings/export":
            return self._json({"json": MGR.export_settings()})
        if path == "/api/history/export":
            return self._json({"json": json.dumps(MGR.history_list(), ensure_ascii=False, indent=1)})
        if path == "/api/queue/export":
            return self._json({"json": MGR.queue_export()})
        if path == "/api/subs":
            return self._json({"items": MGR.sub_list()})
        if path == "/api/remote/status":
            return self._json(remote.status())
        if path == "/api/remote/pair":
            return self._json(remote.pair_info() if MGR.settings.get("remote_enabled") else {"running": False})
        if path == "/api/settings":
            return self._json({"settings": MGR.settings})
        if path == "/api/ping":
            return self._json({"ok": True, "app": "KLEE", "version": updater.VERSION})
        if path == "/api/update/status":
            s = updater.status()
            s["can_install"] = bool(getattr(sys, "frozen", False))
            return self._json(s)
        if path == "/api/update/releases":
            try:
                d = updater.list_releases(force=("force=1" in self.path))
            except Exception as e:
                d = {"ok": False, "error": "获取版本列表失败：%s" % e,
                     "current": updater.VERSION, "releases": []}
            d["can_install"] = bool(getattr(sys, "frozen", False))
            return self._json(d)
        if path == "/api/history":
            return self._json({"items": MGR.history_list()})
        if path in ("/", "/mini"):
            path = "/mini.html" if path == "/mini" else "/index.html"
        fp = os.path.abspath(os.path.join(WEB_DIR, path.lstrip("/").replace("\\", "/")))
        if not (fp == WEB_DIR or fp.startswith(WEB_DIR + os.sep)) or not os.path.isfile(fp):
            return self._json({"error": "not found"}, 404)
        ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        if fp.lower().endswith(".webp"):
            ctype = "image/webp"   # old mimetypes tables in frozen builds miss it
        if fp.lower().endswith(".mp4"):
            ctype = "video/mp4"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        try:
            size = os.path.getsize(fp)
            rng = self.headers.get("Range") or ""
            m = re.match(r"bytes=(\d*)-(\d*)\s*$", rng.strip())
            if m:
                s = int(m.group(1)) if m.group(1) else 0
                e = int(m.group(2)) if m.group(2) else size - 1
                if s >= size or e < s:
                    self.send_response(416)
                    self.send_header("Content-Range", "bytes */%d" % size)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                e = min(e, size - 1)
                with open(fp, "rb") as f:
                    f.seek(s)
                    body = f.read(e - s + 1)
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Range", "bytes %d-%d/%d" % (s, e, size))
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    self.wfile.write(body)
                except Exception:
                    pass
                return
            with open(fp, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except Exception:
                pass
            return
        except Exception:
            return self._json({"error": "read error"}, 500)

    def do_POST(self):
        if not self._guard():
            return self._json({"error": "forbidden"}, 403)
        path = self.path.split("?")[0]
        prev_seen = MGR.last_seen
        if path != "/api/quick":
            MGR.last_seen = time.time()
        body = self._read_body()
        try:
            if path == "/api/parse":
                res = MGR.parse_share(body.get("text") or "")
                return self._json(res)
            if path == "/api/parse/cancel":
                n = MGR.cancel_parse(body.get("text") or "")
                return self._json({"ok": True, "canceled": n})
            if path == "/api/tasks":
                items = body.get("items") or []
                ids = MGR.create_tasks(body.get("pwd_id") or "", body.get("passcode") or "",
                                       items, body.get("dest_dir") or "",
                                       pan=body.get("pan") or "quark",
                                       stoken=body.get("stoken") or "")
                res = {"created": ids}
                try:
                    total = sum(int(x.get("size") or 0) for x in items)
                    dest = (body.get("dest_dir") or "").strip() or MGR.settings.get("dest_dir") or ""
                    free = engine.disk_free_bytes(dest)
                    if total > 0 and free > 0 and total > free:
                        gb = lambda b: "%.1f GB" % (b / 1073741824.0)
                        res["warning"] = ("所选文件共 %s，目标盘剩余仅 %s，可能下到一半触发磁盘保护暂停"
                                          % (gb(total), gb(free)))
                except Exception:
                    pass
                return self._json(res)
            if path == "/api/queue/import":
                n = MGR.queue_import(body.get("json") or "")
                return self._json({"ok": True, "imported": n})
            if path == "/api/subs/add":
                entry = MGR.sub_add(body.get("text") or "", body.get("dest_dir") or "")
                return self._json({"ok": True, "item": entry})
            if path == "/api/subs/remove":
                return self._json({"ok": MGR.sub_remove(body.get("id") or "")})
            if path == "/api/subs/scan":
                return self._json({"ok": True, **MGR.sub_scan(force=bool(body.get("force")))})
            if path == "/api/play":
                tid = body.get("task_id") or ""
                t = MGR.tasks.get(tid)
                if not t:
                    return self._json({"error": "任务不存在"}, 404)
                port = self.server.server_address[1]
                # MKV/TS/AVI etc. have headers at the front and play directly from the
                # completed contiguous shard range via local Range stream. Only MP4/MOV
                # families (moov atom at tail) need the slow single-connection ffmpeg remux.
                ext = os.path.splitext(t.name or t.path or "")[1].lower()
                needs_remux = (t.status != "done") and ext in (".mp4", ".m4v", ".mov")
                if needs_remux and not body.get("local"):
                    url = "http://127.0.0.1:%d/stream/%s?remux=1" % (port, tid)
                    mode = "remux"
                else:
                    url = "http://127.0.0.1:%d/stream/%s" % (port, tid)
                    mode = "local"
                pref = (MGR.settings.get("play_player") or "auto") if MGR else "auto"
                launched = False
                used = ""
                if pref == "default":
                    # 系统默认播放器：直接打开本地文件（下载中无完整文件则退回给 URL）
                    try:
                        if t.status == "done" and os.path.isfile(t.path):
                            os.startfile(t.path)
                            launched = True
                            used = "系统默认播放器"
                    except Exception:
                        pass
                else:
                    player = _find_player(pref)
                    if player:
                        exe, used = player
                        try:
                            subprocess.Popen([exe, url], stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                             creationflags=0x08000000)
                            launched = True
                        except Exception:
                            pass
                return self._json({"ok": True, "url": url, "launched": launched,
                                   "mode": mode, "name": t.name,
                                   "player": used, "pref": pref})
            if path == "/api/settings":
                return self._json({"settings": MGR.update_settings(body)})
            if path == "/api/settings/import":
                return self._json({"settings": MGR.import_settings(body.get("json") or "")})
            if path == "/api/self-test":
                return self._json({"items": MGR.self_test(body.get("pwd_id") or "",
                                                         body.get("passcode") or "",
                                                         body.get("pan") or "quark")})
            if path == "/api/diagnose":
                report = diagnose.collect_report(
                    MGR, body.get("note") or "",
                    include_selftest=bool(body.get("selftest", True)),
                    include_link=bool(body.get("include_link", False)),
                    link=body.get("link") or "")
                return self._json({"report": report, "issue_url": diagnose.ISSUE_URL})
            if path == "/api/ui-error":
                ok = diagnose.write_ui_error(body.get("message") or "",
                                             str(body.get("source") or "js")[:20])
                return self._json({"ok": ok})
            if path == "/api/export-links":
                t = MGR.tasks.get(body.get("task_id") or "")
                if not t:
                    return self._json({"error": "任务不存在"}, 404)
                return self._json({"ok": True,
                                   "text": t.export_links(body.get("format") or "aria2")})
            if path == "/api/pet":
                en = bool(body.get("enable"))
                if en:
                    ok = pet_start()
                    MGR.update_settings({"pet_enabled": bool(ok)})
                else:
                    pet_stop()
                    MGR.update_settings({"pet_enabled": False})
                    ok = True
                return self._json({"ok": ok, "enabled": bool(en and ok)})
            if path == "/api/pause-all":
                n = MGR.pause_all()
                return self._json({"ok": True, "paused": n, "paused_all": True})
            if path == "/api/resume-all":
                n = MGR.resume_all()
                return self._json({"ok": True, "resumed": n, "paused_all": False})
            if path == "/api/tasks/batch-delete":
                n = MGR.batch_delete(body.get("ids") or [], body.get("scope") or "selected")
                return self._json({"ok": True, "removed": n})
            if path == "/api/pick-folder":
                p = winutil.pick_folder("选择下载目录", body.get("initial") or MGR.settings["dest_dir"])
                return self._json({"path": p})
            if path == "/api/quick":
                text = (body.get("text") or "").strip()
                if not text:
                    return self._json({"ok": False, "error": "empty"}, 400)
                MGR.quick_add(text)
                # Reveal the existing window if one exists; only open a new one when closed.
                # Never do a blind open_window here -> avoids duplicate windows on cold start.
                port = self.server.server_address[1]
                def _ensure_ui():
                    try:
                        time.sleep(0.12)
                        if not winframe.win_show():
                            open_window("http://127.0.0.1:%d/?quick=1" % port)
                    except Exception:
                        pass
                threading.Thread(target=_ensure_ui, daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/quit":
                log.event("app", "quit requested via API")
                pet_stop()
                _mark_clean_pid()
                winframe.win_close()
                threading.Thread(target=lambda: (time.sleep(0.5), os._exit(0)), daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/logs/open":
                return self._json({"ok": log.open_log_folder(), "path": log.LOG_DIR})
            if path == "/api/tasks/clear-done":
                removed = MGR.clear_done()
                return self._json({"ok": True, "removed": removed})
            if path == "/api/cancel-power":
                MGR.cancel_power()
                return self._json({"ok": True})
            if path == "/api/history/clear":
                MGR.history_clear()
                return self._json({"ok": True})
            if path == "/api/history/reveal":
                ok, err = MGR.history_reveal(body.get("id") or "")
                return self._json({"ok": ok, "error": err}, 200 if ok else 400)
            if path == "/api/history/redownload":
                res = MGR.history_redownload(body.get("id") or "")
                return self._json({"ok": bool(res.get("created")), **res})
            if path == "/api/update/check":
                return self._json(updater.check_update(force=bool(body.get("force"))))
            if path == "/api/update/install":
                if not getattr(sys, "frozen", False):
                    return self._json({"ok": False, "error": "源码运行不支持自替换，请手动更新"})
                if updater.STATE.get("restarting"):
                    return self._json({"ok": True, "started": True})
                tag = str(body.get("tag") or "").strip()
                if tag:
                    # version picker: install a specific release (newer OR older = rollback)
                    try:
                        info = updater.release_info(tag)
                    except Exception as e:
                        return self._json({"ok": False, "error": str(e)})
                    if updater.version_tuple(info.get("version")) == updater.version_tuple(updater.VERSION):
                        return self._json({"ok": False, "error": "已经是当前版本 %s" % info.get("version", tag)})
                    if not info.get("asset_url"):
                        return self._json({"ok": False, "error": "该版本缺少 KLEE.exe 资产，无法安装"})
                else:
                    info = updater.check_update(force=True)
                    if not info.get("available"):
                        return self._json({"ok": False, "error": "已经是最新版本"})
                updater.note_target(info)
                def _do_update():
                    try:
                        log.event("update", "installing %s -> relaunch" % (info.get("version") or "update"))
                        new = updater.download_update(info)
                        updater.prepare_apply(new)
                        winframe.win_close()
                        time.sleep(0.8)
                    except Exception as e:
                        log.error("update", "install failed", exc=e)
                        try:
                            updater.STATE["error"] = "更新失败：%s" % e
                        except Exception:
                            pass
                        return
                    os._exit(0)
                threading.Thread(target=_do_update, daemon=True).start()
                return self._json({"ok": True, "started": True})
            if path == "/api/test-sound":
                return self._json({"ok": engine._play_done_sound()})
            if path == "/api/test-notify":
                ok = False
                try:
                    if not MGR.settings.get("pet_enabled", False):
                        engine._play_done_sound()
                    ok = bool(MGR.on_notify("测试文件_可莉登场预览.zip"))
                except Exception:
                    ok = False
                return self._json({"ok": ok})
            if path == "/api/win/drag":
                return self._json({"ok": winframe.win_drag()})
            if path == "/api/win/min":
                return self._json({"ok": winframe.win_minimize()})
            if path == "/api/win/max":
                return self._json({"ok": winframe.win_toggle_max()})
            if path == "/api/win/hide":
                return self._json({"ok": winframe.win_hide()})
            if path == "/api/win/show":
                ok = winframe.win_show()
                if not ok:
                    port = self.server.server_address[1]
                    ok = open_window("http://127.0.0.1:%d/" % port)
                return self._json({"ok": ok})
            if path == "/api/install-extension":
                src = os.path.join(BASE_DIR, "extension")
                dst = os.path.join(engine.DATA_DIR, "extension")
                ok = False
                try:
                    if os.path.isdir(src):
                        os.makedirs(dst, exist_ok=True)
                        for fn in os.listdir(src):
                            s = os.path.join(src, fn)
                            if os.path.isfile(s):
                                shutil.copy2(s, os.path.join(dst, fn))
                        ok = True
                except Exception:
                    ok = False
                opened = False
                edge = None
                for p in EDGE_CANDIDATES:
                    if os.path.exists(p):
                        edge = p
                        break
                if edge:
                    try:
                        # --new-window otherwise Edge may just focus an existing tab
                        subprocess.Popen([edge, "--new-window", "edge://extensions/",
                                          "--no-first-run"],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        opened = True
                    except Exception:
                        pass
                # also open the released extension folder so the user can pick it directly
                dir_opened = False
                try:
                    os.startfile(dst)
                    dir_opened = True
                except Exception:
                    pass
                return self._json({"ok": ok, "path": dst,
                                   "opened": opened, "dir_opened": dir_opened})
            if path.startswith("/api/tasks/"):
                parts = path.split("/")
                if len(parts) == 5:
                    ok, err = MGR.task_action(parts[3], parts[4])
                    return self._json({"ok": ok, "error": err}, 200 if ok else 400)
            return self._json({"error": "not found"}, 404)
        except engine.QuarkError as e:
            return self._json({"error": str(e)}, 400)
        except Exception as e:
            return self._json({"error": "server error: %s" % e}, 500)


def make_server(port: int):
    global MGR
    MGR = engine.Manager()
    if MGR.settings.get("pet_enabled"):
        pet_start()
    remote.set_manager(MGR)
    log.event("server", "listening on 127.0.0.1:%d" % port)
    MGR.on_quick = lambda: open_window("http://127.0.0.1:%d/?quick=1" % port)
    def _notify_done(name, count=1):
        """Completion prompt: Klee card popup at the desktop's bottom-right;
        fall back to the tray balloon toast if the popup isn't available."""
        if count > 1:
            if winframe.done_popup(name, count=count):
                return True
            return winframe.tray_notify("KLEE · 批量下载完成",
                                        "锵锵——已完成 %d 个文件！点击打开所在文件夹" % count)
        if winframe.done_popup(name, count=1):
            return True
        return winframe.tray_notify("KLEE · 下载完成",
                                    "锵锵——%s 下载完成！点击打开所在文件夹" % (name or ""))
    MGR.on_notify = _notify_done

    def _on_milestone(name, pct):
        MGR.last_milestone = {"name": name, "pct": pct, "ts": time.time()}

    MGR.on_milestone = _on_milestone
    MGR.last_milestone = None
    MGR.on_remote_toggle = lambda en: (remote.start(MGR.settings.get("remote_token") or "")
                                       if en else remote.stop())

    def _reveal_last():
        """Balloon click -> select the finished file in Explorer (and show the window)."""
        p = getattr(MGR, "last_notify_path", "")
        if p and os.path.exists(p):
            try:
                subprocess.Popen(["explorer", "/select,", os.path.normpath(p)])
            except Exception:
                pass
        winframe.win_show()

    def _auto_update_loop():
        time.sleep(8)
        while True:
            if MGR.settings.get("auto_check_update", True) and not updater.STATE.get("restarting"):
                try:
                    updater.check_update()
                except Exception:
                    pass
            time.sleep(6 * 3600)

    threading.Thread(target=_auto_update_loop, daemon=True).start()

    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer.allow_reuse_address = True
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    icon = os.path.join(BASE_DIR, "icon.ico")
    if not os.path.isfile(icon):
        icon = os.path.join(WEB_DIR, "icon.png")
    winframe.start(icon,
                   on_open=lambda: winframe.win_show() or open_window("http://127.0.0.1:%d/" % port),
                   on_exit=lambda: (log.event("app", "quit from tray"),
                                    _mark_clean_pid(),
                                    winframe.win_close(),
                                    threading.Thread(target=lambda: (time.sleep(0.5), os._exit(0)),
                                                     daemon=True).start()),
                   on_notify_click=_reveal_last,
                   on_mini=lambda: open_window("http://127.0.0.1:%d/mini" % port, (360, 210)),
                   balloon_icon=os.path.join(BASE_DIR, "assets", "klee_done.ico"),
                   popup_image=os.path.join(BASE_DIR, "assets", "klee_done.png"))
    if MGR.settings.get("remote_enabled") and MGR.settings.get("remote_token"):
        remote.start(MGR.settings["remote_token"])
    return httpd
