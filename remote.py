# -*- coding: utf-8 -*-
"""LAN mobile remote control for KLEE (M1 PWA companion).

Off by default. Only starts when the user enables it AND a 32-hex token exists.
Every request must carry ?token=<token> or X-KLEE-Token; no token = HTTP 401.

On first scan the PWA moves the token from the URL into localStorage and sends it
via X-KLEE-Token on subsequent requests, so the token does not linger in the
address bar / browser history.
"""
import ctypes
import hmac
import json
import os
import shutil
import socket
import string
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

import engine
import qrgen

BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(BASE_DIR, "web")
REMOTE_PORT = 17891
_SERVER = None
_THREAD = None
_TOKEN = ""
_MGR = None
# M3 phone direct-download tickets: short-lived map of id -> signed CDN url + headers.
# The phone only ever sees a same-origin /dl/<id> url; CDN auth_key & Referer stay on PC.
_TICKETS = {}
_TICKET_LOCK = threading.Lock()
_TICKET_TTL = 1800
# M4: 6-char short pair code so a phone can pair without scanning the QR.
# Rotates every 5 minutes and is single-use; failed attempts are rate-limited per IP.
_PAIR_CODE = ""
_PAIR_CODE_TS = 0.0
_PAIR_FAILS = {}
# Re-entrant: check_pair_code() holds it while calling current_pair_code().
_PAIR_LOCK = threading.RLock()
PAIR_CODE_TTL = 300
PAIR_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def set_manager(mgr):
    """Bind the live engine.Manager created by server.make_server()."""
    global _MGR
    _MGR = mgr

try:
    from updater import VERSION as APP_VERSION
except Exception:
    APP_VERSION = "1.10.5"

# Settings safe to read/write from a paired phone. Never expose tokens, cookies,
# webhook URLs, post-run commands, or the remote toggle itself.
SAFE_SETTINGS = (
    "max_concurrent", "n_slots", "conn_per_slot", "chunk_mb",
    "speed_limit_mb", "limit_mb", "min_free_gb", "max_task_hours",
    "dest_dir", "ask_dir", "verify_done", "auto_retry", "sound_on_done",
    "notify_done", "auto_organize", "dedup_check", "short_first",
    "after_all", "limit_start_hour", "limit_end_hour", "ui_scale",
)

_MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".webp": "image/webp",
}


def _data_dir():
    try:
        return engine.DATA_DIR
    except Exception:
        return os.path.dirname(os.path.abspath(__file__))


def _devices_file():
    return os.path.join(_data_dir(), "remote_devices.json")


def load_devices():
    """Return {'name': <pc device name>, 'devices': [{id,name,last_seen,ip}]}."""
    try:
        with open(_devices_file(), "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            d.setdefault("name", socket.gethostname() or "KLEE 电脑")
            d.setdefault("devices", [])
            if isinstance(d["devices"], list):
                return d
    except Exception:
        pass
    return {"name": socket.gethostname() or "KLEE 电脑", "devices": []}


def save_devices(d):
    try:
        os.makedirs(_data_dir(), exist_ok=True)
        with open(_devices_file(), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def list_drives():
    """Local fixed/removable drives with free/total bytes."""
    out = []
    try:
        mask = ctypes.windll.kernel32.GetLogicalDrives()
    except Exception:
        mask = 0
    for i, ch in enumerate(string.ascii_uppercase):
        if not (mask >> i) & 1:
            continue
        root = "%s:\\" % ch
        try:
            u = shutil.disk_usage(root)
            out.append({"path": root, "free": u.free, "total": u.total})
        except Exception:
            continue
    return out


def list_subdirs(path):
    """One level of subdirectories under a local Windows path (never UNC)."""
    p = os.path.normpath(str(path or ""))
    if not (len(p) >= 3 and p[1] == ":" and p[2] == "\\"):
        return []
    out = []
    try:
        with os.scandir(p) as it:
            for e in it:
                if not e.is_dir(follow_symlinks=False) or e.is_symlink():
                    continue
                out.append({"name": e.name, "path": os.path.join(p, e.name)})
    except Exception:
        return []
    out.sort(key=lambda x: x["name"].lower())
    return out[:300]


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("223.5.5.5", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return ""


def _gen_pair_code():
    return "".join(PAIR_CODE_ALPHABET[b % len(PAIR_CODE_ALPHABET)] for b in os.urandom(6))


def current_pair_code():
    """Return (code, ttl_seconds), rotating every PAIR_CODE_TTL seconds."""
    global _PAIR_CODE, _PAIR_CODE_TS
    with _PAIR_LOCK:
        now = time.time()
        if not _PAIR_CODE or now - _PAIR_CODE_TS > PAIR_CODE_TTL:
            _PAIR_CODE = _gen_pair_code()
            _PAIR_CODE_TS = now
        return _PAIR_CODE, max(0, int(PAIR_CODE_TTL - (now - _PAIR_CODE_TS)))


def check_pair_code(code, ip):
    """Validate a short pair code. Returns (ok, error, retry_after_seconds).

    - case-insensitive, ignores spaces/dashes
    - single-use: a successful match rotates the code immediately
    - 8 failures within 60s from one IP -> locked for the remainder of the window
    """
    global _PAIR_CODE, _PAIR_CODE_TS
    now = time.time()
    ip = ip or "?"
    with _PAIR_LOCK:
        fails = [t for t in _PAIR_FAILS.get(ip, []) if now - t < 60]
        if len(fails) >= 8:
            _PAIR_FAILS[ip] = fails
            return False, "尝试次数过多，请稍后再试", 60
        cur, _ = current_pair_code()
        guess = "".join(c for c in str(code or "").upper() if c.isalnum())
        if guess and hmac.compare_digest(guess, cur):
            _PAIR_FAILS.pop(ip, None)
            _PAIR_CODE = _gen_pair_code()
            _PAIR_CODE_TS = now
            return True, "", 0
        fails.append(now)
        _PAIR_FAILS[ip] = fails
        return False, "配对码不正确，还可尝试 %d 次" % max(0, 8 - len(fails)), 0


def pair_url():
    ip = lan_ip()
    if not ip:
        return ""
    return "http://%s:%d/?token=%s" % (ip, REMOTE_PORT, _TOKEN)


def pair_info():
    """Pairing payload consumed by both the desktop settings page and the phone."""
    url = pair_url()
    devs = load_devices()
    dest = (_MGR.settings.get("dest_dir") if _MGR else "") or _data_dir()
    code, ttl = current_pair_code()
    return {
        "app": "KLEE",
        "version": APP_VERSION,
        "device_name": devs["name"],
        "devices": devs["devices"][-12:],
        "lan_ip": lan_ip(),
        "port": REMOTE_PORT,
        "url": url,
        "token": _TOKEN,
        "pair_code": code,
        "pair_code_ttl": ttl,
        "dest_dir": dest,
        "dest_free": engine.disk_free_bytes(dest) if _MGR else 0,
        "qr_svg": qrgen.svg(url, scale=6, margin=3, fg="#4a2e1b", bg="#fffaf2") if url else "",
    }


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _file(self, name, code=200):
        fp = os.path.join(WEB_DIR, name)
        if not os.path.isfile(fp):
            return self._json({"error": "not found"}, 404)
        try:
            data = open(fp, "rb").read()
        except Exception:
            return self._json({"error": "read failed"}, 500)
        ext = os.path.splitext(name)[1].lower()
        return self._send(code, data, _MIME.get(ext, "application/octet-stream"))

    def _auth(self):
        tok = (self.headers.get("X-KLEE-Token") or "").strip()
        if not tok and "token=" in self.path:
            q = parse_qs(urlsplit(self.path).query)
            tok = (q.get("token") or [""])[0]
        return bool(_TOKEN) and hmac.compare_digest(tok, _TOKEN)

    def _read_body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n).decode("utf-8", "replace") or "{}")
        except Exception:
            return {}

    def _sse(self):
        """Push snapshot JSON on change, keepalive comment otherwise."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        last = None
        try:
            while True:
                snap = _MGR.snapshot()
                # Trim to what the phone needs; never leak settings tokens/cookies.
                safe = {
                    "tasks": snap.get("tasks", []),
                    "stats": snap.get("stats", {}),
                    "power": snap.get("power"),
                    "engine": snap.get("engine", {}),
                }
                data = json.dumps(safe, ensure_ascii=False).encode("utf-8")
                if data != last:
                    self.wfile.write(b"data: " + data + b"\n\n")
                    self.wfile.flush()
                    last = data
                else:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                time.sleep(0.7)
        except Exception:
            pass

    @staticmethod
    def _content_disposition(name):
        """RFC 5987 attachment filename preserving Chinese names."""
        name = str(name or "download").replace("\r", " ").replace("\n", " ")
        ascii_name = "".join(c if (32 <= ord(c) < 127 and c not in '"\\') else "_" for c in name)
        return "attachment; filename=\"%s\"; filename*=UTF-8''%s" % (ascii_name, quote(name))

    def _serve_dl(self, tid):
        """M3: stream a signed CDN direct url to the phone browser as a normal download.

        The PC adds the required Referer/User-Agent (and optional UC Cookie) so the
        phone never deals with CDN hotlink checks, CORS, or background keep-alive.
        """
        with _TICKET_LOCK:
            t = _TICKETS.get(tid)
            if t and time.time() - t["ts"] > _TICKET_TTL:
                _TICKETS.pop(tid, None)
                t = None
        if not t:
            return self._json({"error": "下载凭证已过期，请重新点下载"}, 404)
        hdrs = dict(t["headers"])
        rng = self.headers.get("Range")
        if rng:
            hdrs["Range"] = rng
        try:
            req = urllib.request.Request(t["url"], headers=hdrs, method="GET")
            up = urllib.request.urlopen(req, timeout=40)
        except urllib.error.HTTPError as e:
            return self._json({"error": "CDN HTTP %s" % e.code}, 502)
        except Exception as e:
            return self._json({"error": "CDN 连接失败：%s" % str(e)[:80]}, 502)
        try:
            self.send_response(up.status)
            cl = up.headers.get("Content-Length")
            if cl:
                self.send_header("Content-Length", cl)
            cr = up.headers.get("Content-Range")
            if cr:
                self.send_header("Content-Range", cr)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", self._content_disposition(t["name"]))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            left = int(cl) if (cl and cl.isdigit()) else 0
            try:
                if left > 0:
                    while left > 0:
                        chunk = up.read(min(262144, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
                else:
                    while True:
                        chunk = up.read(262144)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
            except Exception:
                pass
        finally:
            try:
                up.close()
            except Exception:
                pass

    def do_GET(self):
        path = urlsplit(self.path).path
        # Static UI assets carry no sensitive data and are requested by the browser
        # without headers (img / manifest / service worker). Only /api/* is gated.
        if path in ("/", "/mobile.html"):
            return self._file("mobile.html")
        if path == "/manifest.json":
            return self._file("manifest.json")
        if path == "/sw.js":
            return self._file("sw.js")
        if path == "/icon.png":
            return self._file("icon.png")
        if not self._auth():
            return self._json({"error": "unauthorized"}, 401)
        if path.startswith("/dl/"):
            return self._serve_dl(path[4:].strip("/"))
        if _MGR is None and path not in ("/api/ping", "/api/pair"):
            return self._json({"error": "manager not ready"}, 503)
        if path == "/api/ping":
            return self._json({"ok": True, "app": "KLEE", "version": APP_VERSION})
        if path == "/api/pair":
            return self._json(pair_info())
        if path == "/api/dirs":
            q = parse_qs(urlsplit(self.path).query)
            sub = (q.get("path") or [""])[0]
            if sub:
                return self._json({"path": sub, "dirs": list_subdirs(sub),
                                   "free": engine.disk_free_bytes(sub)})
            return self._json({"drives": list_drives(),
                               "current": (_MGR.settings.get("dest_dir") if _MGR else "") or ""})
        if path == "/api/events":
            return self._sse()
        if path == "/api/state":
            return self._json(_MGR.snapshot())
        if path == "/api/history":
            return self._json({"items": _MGR.history_list()})
        if path == "/api/settings":
            s = _MGR.settings
            return self._json({"settings": {k: s.get(k) for k in SAFE_SETTINGS if k in s}})
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == "/api/pair-code":
            # Only unauthenticated POST endpoint: exchanges a short-lived code for the token.
            body = self._read_body()
            ip = self.client_address[0] if self.client_address else ""
            ok, err, retry = check_pair_code(body.get("code") or "", ip)
            if not ok:
                return self._json({"ok": False, "error": err, "retry_after": retry},
                                  429 if retry else 401)
            devs = load_devices()
            ip_host = lan_ip() or (self.headers.get("Host") or "").split(":")[0]
            return self._json({"ok": True, "token": _TOKEN, "device_name": devs["name"],
                               "url": "http://%s:%d/?token=%s" % (ip_host, REMOTE_PORT, _TOKEN)})
        if not self._auth():
            return self._json({"error": "unauthorized"}, 401)
        if _MGR is None:
            return self._json({"error": "manager not ready"}, 503)
        body = self._read_body()
        mgr = _MGR

        if path == "/api/parse":
            try:
                return self._json(mgr.parse_share(str(body.get("text") or "")))
            except Exception as e:
                return self._json({"error": str(e)}, 400)

        if path == "/api/tasks":
            items = body.get("items") or []
            if not isinstance(items, list) or not items:
                return self._json({"error": "empty items"}, 400)
            ids = mgr.create_tasks(
                body.get("pwd_id") or "", body.get("passcode") or "",
                items, body.get("dest_dir") or "",
                pan=body.get("pan") or "quark",
            )
            return self._json({"created": ids})

        if path == "/api/tasks/clear-done":
            return self._json({"removed": mgr.clear_done()})

        if path.startswith("/api/tasks/"):
            parts = path.strip("/").split("/")
            if len(parts) == 4:
                ok, err = mgr.task_action(parts[2], parts[3])
                return self._json({"ok": ok, "error": err}, 200 if ok else 400)
            return self._json({"error": "not found"}, 404)

        if path == "/api/quick":
            text = str(body.get("text") or "").strip()[:4000]
            if not text:
                return self._json({"ok": False, "error": "empty"}, 400)
            mgr.quick_add(text)
            return self._json({"ok": True})

        if path == "/api/pause-all":
            n = 0
            for t in list(mgr.tasks.values()):
                if t.status in ("downloading", "signing", "queued"):
                    t.pause()
                    n += 1
            return self._json({"ok": True, "paused": n})

        if path == "/api/resume-all":
            n = 0
            for t in list(mgr.tasks.values()):
                if t.status in ("paused", "error"):
                    t.resume()
                    n += 1
            mgr.schedule()
            return self._json({"ok": True, "resumed": n})

        if path == "/api/history/clear":
            mgr.history_clear()
            return self._json({"ok": True})

        if path == "/api/history/reveal":
            ok, err = mgr.history_reveal(str(body.get("id") or ""))
            return self._json({"ok": ok, "error": err})

        if path == "/api/history/redownload":
            return self._json(mgr.history_redownload(str(body.get("id") or "")))

        if path == "/api/device":
            devs = load_devices()
            name = str(body.get("name") or "").strip()[:40]
            did = str(body.get("id") or "").strip()[:40]
            if body.get("pc_name") and name:
                devs["name"] = name
                save_devices(devs)
                return self._json({"ok": True, "name": devs["name"]})
            if did and name:
                ip = self.client_address[0] if self.client_address else ""
                devs["devices"] = [d for d in devs["devices"] if d.get("id") != did]
                devs["devices"].append({"id": did, "name": name, "ip": ip, "last_seen": int(time.time())})
                devs["devices"] = devs["devices"][-12:]
                save_devices(devs)
                return self._json({"ok": True, "devices": devs["devices"][-12:]})
            return self._json({"ok": True, "name": devs["name"], "devices": devs["devices"][-12:]})

        if path == "/api/sign":
            """M3: sign selected files into short-lived same-origin /dl/<id> download urls."""
            items = body.get("items") or []
            if not isinstance(items, list) or not items:
                return self._json({"error": "empty items"}, 400)
            pan = body.get("pan") or "quark"
            pwd_id = str(body.get("pwd_id") or "")
            passcode = str(body.get("passcode") or "")
            out = []
            now = time.time()
            for it in items[:30]:
                name = str(it.get("name") or "download")
                relpath = str(it.get("relpath") or name)
                try:
                    url, dh = mgr.sign_phone(pan, pwd_id, passcode, it)
                    tid = uuid.uuid4().hex[:16]
                    with _TICKET_LOCK:
                        if len(_TICKETS) > 200:
                            for k in list(_TICKETS):
                                if now - _TICKETS[k]["ts"] > _TICKET_TTL:
                                    _TICKETS.pop(k, None)
                        _TICKETS[tid] = {"url": url, "headers": dh, "name": name,
                                         "size": it.get("size") or 0, "relpath": relpath, "ts": now}
                    out.append({"id": tid, "name": name, "size": it.get("size") or 0,
                                "relpath": relpath, "url": "/dl/%s?token=%s" % (tid, quote(_TOKEN))})
                except Exception as e:
                    out.append({"name": name, "error": str(e)[:120]})
            return self._json({"tickets": out})

        if path == "/api/settings":
            patch = {k: body[k] for k in SAFE_SETTINGS if k in body}
            mgr.update_settings(patch)
            return self._json({"ok": True, "settings": {k: mgr.settings.get(k) for k in SAFE_SETTINGS}})

        return self._json({"error": "not found"}, 404)


def start(token, port=REMOTE_PORT):
    global _SERVER, _THREAD, _TOKEN
    stop()
    if not token:
        return False
    _TOKEN = token
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer.allow_reuse_address = True
    try:
        _SERVER = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    except Exception:
        _SERVER = None
        _TOKEN = ""
        return False
    _THREAD = threading.Thread(target=_SERVER.serve_forever, daemon=True)
    _THREAD.start()
    return True


def stop():
    global _SERVER, _THREAD, _TOKEN
    if _SERVER:
        try:
            _SERVER.shutdown()
            _SERVER.server_close()
        except Exception:
            pass
    _SERVER = None
    _THREAD = None
    _TOKEN = ""


def status():
    return {"running": bool(_SERVER), "port": REMOTE_PORT,
            "url": pair_url() if _SERVER and _TOKEN else ""}
