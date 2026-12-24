# -*- coding: utf-8 -*-
"""Optional LAN mobile console for KLEE.

Off by default. Only starts when the user enables it AND a 32-hex token exists.
Every request must carry ?token=<token> or X-KLEE-Token; no token = HTTP 401.
"""
import hmac
import json
import os
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import engine

BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(BASE_DIR, "web")
REMOTE_PORT = 17891
_SERVER = None
_THREAD = None
_TOKEN = ""


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("223.5.5.5", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return ""


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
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

    def _auth(self):
        tok = (self.headers.get("X-KLEE-Token") or "").strip()
        if not tok and "token=" in self.path:
            from urllib.parse import parse_qs, urlsplit
            q = parse_qs(urlsplit(self.path).query)
            tok = (q.get("token") or [""])[0]
        return bool(_TOKEN) and hmac.compare_digest(tok, _TOKEN)

    def do_GET(self):
        if not self._auth():
            return self._json({"error": "unauthorized"}, 401)
        path = self.path.split("?")[0]
        if path in ("/", "/mobile.html"):
            fp = os.path.join(WEB_DIR, "mobile.html")
            if os.path.isfile(fp):
                return self._send(200, open(fp, "rb").read(), "text/html; charset=utf-8")
            return self._json({"error": "mobile.html missing"}, 404)
        if path == "/api/state":
            return self._json(engine.MGR.snapshot())
        if path == "/api/ping":
            return self._json({"ok": True, "app": "KLEE"})
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        if not self._auth():
            return self._json({"error": "unauthorized"}, 401)
        path = self.path.split("?")[0]
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n).decode("utf-8", "replace") or "{}")
        except Exception:
            body = {}
        mgr = engine.MGR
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
            "url": ("http://%s:%d/?token=%s" % (lan_ip(), REMOTE_PORT, _TOKEN))
            if _SERVER and _TOKEN else ""}
