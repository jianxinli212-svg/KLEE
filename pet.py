# -*- coding: utf-8 -*-
"""KLEE Q-style pixel desktop pet — zero third-party dependencies.

Pure ctypes Win32 layered window (UpdateLayeredWindow + premultiplied BGRA)
playing compressed frames from assets/pet/frames.bin, with optional official
Klee voice lines from assets/pet/voice.zip (extracted to %LOCALAPPDATA% on
first run).  Works on Windows 10 / 11, any DPI, multi-monitor; transparent
pixels are click-through (WM_NCHITTEST -> HTTRANSPARENT).  Test feature,
off by default, enabled from Settings -> 像素桌宠（测试功能）.
"""
import ctypes
import json
import os
import random
import struct
import sys
import threading
import time
import urllib.request
import zipfile
import zlib
from ctypes import wintypes

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("LOCALAPPDATA") or APP_DIR
BASE_DIR = getattr(sys, "_MEIPASS", APP_DIR)
PET_ASSETS = os.path.join(BASE_DIR, "assets", "pet")
PORT_FILE = os.path.join(DATA_DIR, "KLEE", "port")
POS_FILE = os.path.join(DATA_DIR, "KLEE", "pet_pos.json")
VOICE_DIR = os.path.join(DATA_DIR, "KLEE", "pet_voice")
FRAMES_BIN = os.path.join(PET_ASSETS, "frames.bin")
CATALOG_JSON = os.path.join(PET_ASSETS, "klee_voice_catalog.json")
VOICE_ZIP = os.path.join(PET_ASSETS, "voice.zip")

u = ctypes.windll.user32
g = ctypes.windll.gdi32
mm = ctypes.windll.winmm
P = ctypes.c_void_p

WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
DIB_RGB_COLORS = 0
SRCCOPY = 0x00CC0020
BI_RGB = 0
HTCAPTION = 2
HTTRANSPARENT = -1
WM_NCHITTEST = 0x0084
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0204
WM_MOVE = 0x0003
WM_EXITSIZEMOVE = 0x0232
WM_TIMER = 0x0113
WM_DESTROY = 0x0002
WM_QUIT = 0x0012
MENU_OPEN = 1001
MENU_POKE = 1002
MENU_MUTE = 1003
MENU_RESET = 1004
MENU_EXIT = 1005

FRAME_MS = 220
SPEED = {"idle": 220, "blink": 100, "walk": 130, "run": 100, "run_l": 100,
         "side_run": 100, "side_run_l": 100, "jump": 85, "celebrate": 95,
         "drag": 100, "sleep": 300, "turn": 100, "talk": 160,
         "dodoco": 120, "bomb": 95, "clover": 110, "jail": 110,
         "wave": 140, "yawn": 230}
RANDOM_ACTS = [
    ("jump", 1.5, 4, ""), ("celebrate", 1.8, 2, "done"),
    ("run", 1.6, 2, ""), ("run_l", 1.6, 2, ""), ("walk", 2.1, 4, ""),
    ("side_run", 1.2, 2, ""), ("side_run_l", 1.2, 2, ""), ("turn", 1.6, 3, ""),
    ("talk", 2.2, 3, "click"), ("dodoco", 1.6, 2, "click"),
    ("bomb", 2.0, 2, "burst"), ("clover", 1.8, 2, "greet"),
    ("wave", 1.4, 3, "click"), ("yawn", 2.3, 2, "paused"),
    ("jail", 1.7, 1, "paused"), ("sleep", 3.6, 1, "paused"),
]
CLICK_ACTS = ("jump", "celebrate", "walk", "run", "run_l", "side_run",
              "side_run_l", "turn", "talk", "dodoco", "bomb", "clover",
              "wave", "yawn")
BLINK_EVERY = 4.6
BLINK_MS = 240


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long),
                ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                              wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, P, P, P, P]
u.CreateWindowExW.restype = P
u.RegisterClassW.argtypes = [P]
u.DefWindowProcW.argtypes = [P, wintypes.UINT, P, P]
u.DefWindowProcW.restype = ctypes.c_ssize_t
u.GetWindowRect.argtypes = [P, P]
u.GetClientRect.argtypes = [P, P]
u.SetWindowPos.argtypes = [P, P, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                           ctypes.c_int, wintypes.UINT]
u.GetSystemMetrics.argtypes = [ctypes.c_int]
u.GetSystemMetrics.restype = ctypes.c_int
u.GetDpiForWindow.argtypes = [P]
u.GetDpiForWindow.restype = wintypes.UINT
u.CreatePopupMenu.restype = P
u.AppendMenuW.argtypes = [P, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
u.TrackPopupMenu.argtypes = [P, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                             ctypes.c_int, P, P]
u.GetCursorPos.argtypes = [P]
k32 = ctypes.windll.kernel32
k32.CreateMutexW.argtypes = [P, wintypes.BOOL, wintypes.LPCWSTR]
k32.CreateMutexW.restype = P
u.GetMessageW.argtypes = [P, P, wintypes.UINT, wintypes.UINT]
u.ShowWindow.argtypes = [P, ctypes.c_int]
u.IsWindow.argtypes = [P]
u.IsWindow.restype = wintypes.BOOL
u.SetTimer.argtypes = [P, ctypes.c_size_t, wintypes.UINT, P]
u.KillTimer.argtypes = [P, ctypes.c_size_t]
u.TranslateMessage.argtypes = [P]
u.DispatchMessageW.argtypes = [P]
u.PostQuitMessage.argtypes = [ctypes.c_int]
u.PostMessageW.argtypes = [P, wintypes.UINT, P, P]
u.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, P, P]
k32.GetCurrentThreadId.restype = wintypes.DWORD
u.DestroyWindow.argtypes = [P]
k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
k32.GetModuleHandleW.restype = P
g.CreateCompatibleDC.argtypes = [P]
g.CreateCompatibleDC.restype = P
g.CreateDIBSection.argtypes = [P, P, wintypes.UINT, ctypes.POINTER(P), P, wintypes.DWORD]
g.CreateDIBSection.restype = P
g.SelectObject.argtypes = [P, P]
g.SelectObject.restype = P
g.DeleteObject.argtypes = [P]
g.DeleteDC.argtypes = [P]
u.UpdateLayeredWindow.argtypes = [P, P, P, P, P, P, wintypes.DWORD, P, wintypes.DWORD]
u.UpdateLayeredWindow.restype = wintypes.BOOL
mm.mciSendStringW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.UINT, P]
mm.mciSendStringW.restype = wintypes.UINT
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, P, wintypes.UINT, P, P)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", P), ("hIcon", P), ("hCursor", P),
                ("hbrBackground", P), ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR)]


def _log(msg):
    try:
        p = os.path.join(DATA_DIR, "KLEE", "logs", "pet.log")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def _virtual_bounds():
    return (u.GetSystemMetrics(76), u.GetSystemMetrics(77),
            u.GetSystemMetrics(78), u.GetSystemMetrics(79))


def _load_pos():
    try:
        d = json.load(open(POS_FILE, encoding="utf-8"))
        return int(d.get("x", -1)), int(d.get("y", -1))
    except Exception:
        return -1, -1


def _save_pos(x, y):
    try:
        os.makedirs(os.path.dirname(POS_FILE), exist_ok=True)
        json.dump({"x": int(x), "y": int(y)}, open(POS_FILE, "w", encoding="utf-8"))
    except Exception:
        pass


def _extract_voice():
    """Unpack the compressed voice lines once; never fails startup if missing."""
    if not os.path.isfile(VOICE_ZIP):
        return False
    marker = os.path.join(VOICE_DIR, ".v2")
    if os.path.isfile(marker):
        return True
    try:
        os.makedirs(VOICE_DIR, exist_ok=True)
        with zipfile.ZipFile(VOICE_ZIP) as zf:
            zf.extractall(VOICE_DIR)
        open(marker, "w", encoding="ascii").write("2")
        return True
    except Exception as e:
        _log("voice extract failed: %r" % (e,))
        return False


class KleePet:
    def __init__(self, port=17890):
        self.port = port
        self.blob = None
        self.index = None
        self.w = self.h = 0
        self.frames = {}          # act -> [(offset, length), ...]
        self._cache = {}          # (act, idx) -> raw BGRA bytes
        self._cur_raw = b""
        self.hwnd = None
        self._tid = 0
        self.hdc = None
        self.dib = None
        self.bits = None
        self.old_bmp = None
        self.state = "idle"
        self.frame_idx = 0
        self.last_frame_t = 0.0
        self.last_blink_t = time.time()
        self.blink_until = 0.0
        self.celebrate_until = 0.0
        self.prev_done = None
        self.prev_active = 0
        self.last_voice_t = 0.0
        self.voice_until = 0.0
        self.voice_seq = 0
        self._alias = None
        self._voice_lock = threading.Lock()
        self.muted = False
        self.rand_act = None
        self.rand_until = 0.0
        self.next_rand_at = time.time() + 3.5
        self.speed = 0.0
        self.limited = False
        self._bag = []
        self._click_bag = []
        self.last_click_act = None
        self.last_rand_act = None
        self._down = None
        self._stop = threading.Event()
        self.catalog = {}
        self.state_map = {}
        self.items = []
        self.voice_ready = False

    # ---- baked frames ----------------------------------------------------
    def load_frames(self):
        with open(FRAMES_BIN, "rb") as f:
            self.blob = f.read()
        if self.blob[:4] != b"KPET":
            raise RuntimeError("bad frames.bin magic")
        ver, w, h, hlen = struct.unpack_from("<HHHI", self.blob, 4)
        if ver != 1:
            raise RuntimeError("unsupported frames.bin version")
        self.index = json.loads(self.blob[14:14 + hlen].decode("utf-8"))
        self.frames = self.index["actions"]
        self.w, self.h = w, h
        base = 14 + hlen
        # fix absolute offsets (stored relative to blob payload)
        for act, locs in self.frames.items():
            self.frames[act] = [[base + o, n] for o, n in locs]
        if "idle" not in self.frames:
            raise RuntimeError("no idle frames")
        _log("frames loaded: %d actions, %d bytes, %dx%d" %
             (len(self.frames), len(self.blob), w, h))

    def _frame_raw(self, act, idx):
        key = (act, idx)
        raw = self._cache.get(key)
        if raw is None:
            locs = self.frames.get(act) or self.frames["idle"]
            off, n = locs[idx % len(locs)]
            raw = zlib.decompress(self.blob[off:off + n])
            if len(raw) != self.w * self.h * 4:
                raise RuntimeError("frame size mismatch")
            if len(self._cache) > 48:
                self._cache.clear()
            self._cache[key] = raw
        return raw

    def _render(self, act, idx):
        self._cur_raw = self._frame_raw(act, idx)
        ctypes.memmove(self.bits, self._cur_raw, len(self._cur_raw))
        pt = wintypes.POINT(0, 0)
        sz = wintypes.SIZE(self.w, self.h)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        u.UpdateLayeredWindow(self.hwnd, None, None, ctypes.byref(sz),
                              self.hdc, ctypes.byref(pt), 0,
                              ctypes.byref(blend), ULW_ALPHA)

    # ---- voice -----------------------------------------------------------
    def speak(self, kind, min_gap=2.5):
        """Play one official line; returns duration in seconds (0 if skipped).

        Serialised with a lock so the UI thread (click) and the polling thread
        (state change) can never start two overlapping lines, and the MCI
        length is queried before play (retried) so voice_until is reliable.
        """
        with self._voice_lock:
            if self.muted or not self.voice_ready:
                return 0.0
            now = time.time()
            if now < self.voice_until or now - self.last_voice_t < min_gap:
                return 0.0
            ids = self.state_map.get(kind) or []
            if not ids or not self.items:
                return 0.0
            idx = random.choice(ids)
            if idx >= len(self.items):
                return 0.0
            path = os.path.join(VOICE_DIR, self.items[idx]["file"])
            if not os.path.isfile(path):
                return 0.0
            # hard guarantee: only one MCI alias alive at a time
            if self._alias:
                mm.mciSendStringW("close " + self._alias, None, 0, None)
                self._alias = None
            self.voice_seq += 1
            alias = "kleepet%d" % self.voice_seq
            buf = ctypes.create_unicode_buffer(64)
            rc = mm.mciSendStringW('open "%s" type mpegvideo alias %s' % (path, alias),
                                   buf, 64, None)
            if rc != 0:
                return 0.0
            ms = 0
            for _ in range(6):
                rc = mm.mciSendStringW("status %s length" % alias, buf, 64, None)
                try:
                    ms = int(buf.value) if rc == 0 else 0
                except Exception:
                    ms = 0
                if ms > 200:
                    break
                time.sleep(0.05)
            if ms <= 200:
                ms = 8000          # conservative fallback if MCI can't report length
            rc = mm.mciSendStringW("play " + alias, None, 0, None)
            if rc != 0:
                mm.mciSendStringW("close " + alias, None, 0, None)
                return 0.0
            self._alias = alias
            self.last_voice_t = now
            self.voice_until = now + ms / 1000.0 + 0.25

            def _close_later():
                time.sleep(ms / 1000.0 + 0.45)
                with self._voice_lock:
                    if self._alias == alias:
                        mm.mciSendStringW("close " + alias, None, 0, None)
                        self._alias = None

            threading.Thread(target=_close_later, daemon=True).start()
            return ms / 1000.0

    # ---- behaviour -------------------------------------------------------
    def _api_state(self):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/api/state" % self.port,
                                        timeout=1.2) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            return None

    def _start_random(self, now):
        pool = [r for r in RANDOM_ACTS if r[0] in self.frames]
        if not pool:
            self.next_rand_at = now + 6.0
            return
        if not self._bag:
            self._bag = list(pool)
            random.shuffle(self._bag)
            if len(self._bag) > 1 and self._bag[-1][0] == self.last_rand_act:
                self._bag[-1], self._bag[0] = self._bag[0], self._bag[-1]
        act, dur, _, voice = self._bag.pop()
        self.last_rand_act = act
        vlen = self.speak(voice, min_gap=0) if voice else 0.0
        self.rand_act = act
        self.rand_until = max(now + dur, now + vlen + 0.15)
        self.next_rand_at = max(self.rand_until, self.voice_until) + random.uniform(1.2, 3.0)

    def _play_click_act(self, voice=True):
        pool = [a for a in CLICK_ACTS if a in self.frames]
        if not pool:
            return
        if not self._click_bag:
            self._click_bag = list(pool)
            random.shuffle(self._click_bag)
            if len(self._click_bag) > 1 and self._click_bag[-1] == self.last_click_act:
                self._click_bag[-1], self._click_bag[0] = self._click_bag[0], self._click_bag[-1]
        act = self._click_bag.pop()
        self.last_click_act = act
        now = time.time()
        vlen = self.speak("click", min_gap=0) if voice else 0.0
        n = len(self.frames[act])
        base = SPEED.get(act, FRAME_MS) / 1000.0 * max(4, n)
        self.rand_act = act
        self.rand_until = max(now + base, now + vlen + 0.15)
        self.next_rand_at = max(self.rand_until, self.voice_until) + 1.5

    def _poll_loop(self):
        while not self._stop.is_set():
            snap = self._api_state()
            now = time.time()
            busy = False
            if snap:
                st = snap.get("stats") or {}
                active = int(st.get("active") or 0)
                done_ids = {t.get("id") for t in (snap.get("tasks") or [])
                            if t.get("status") == "done"}
                paused_all = bool(snap.get("paused_all"))
                settings = snap.get("settings") or {}
                self.speed = float(st.get("speed") or 0.0)
                self.limited = bool(settings.get("speed_limit_mb")) or bool(settings.get("limit_mb"))
                busy = paused_all or active > 0
                if now > self.celebrate_until:
                    if paused_all:
                        self.state = "sleep"
                    elif active > 0 and self.limited:
                        self.state = "jail"
                    elif active > 0:
                        self.state = ("run", "side_run", "run_l", "side_run_l")[int(now // 5) % 4]
                    else:
                        self.state = "idle"
                if self.prev_done is not None:
                    if done_ids - self.prev_done:
                        self.state = "celebrate"
                        vlen = self.speak("done", min_gap=0)
                        self.celebrate_until = max(now + 2.2, now + vlen + 0.15)
                    elif active > 0 and self.prev_active == 0:
                        self.speak("download_start", min_gap=6.0)
                self.prev_done = done_ids
                self.prev_active = active
            if busy:
                self.rand_act = None
            elif now > self.celebrate_until and self.rand_act is None and now >= self.next_rand_at:
                self._start_random(now)
            self._stop.wait(0.8)

    def _tick(self):
        now = time.time()
        if self.rand_act and now >= self.rand_until:
            self.rand_act = None
        if self.state == "idle" and not self.rand_act and now >= self.last_blink_t + BLINK_EVERY:
            self.last_blink_t = now
            self.blink_until = now + BLINK_MS / 1000.0
        if self._down and self._down[2]:
            act = "drag"
        elif self.rand_act:
            act = self.rand_act
        elif self.state == "idle" and now < self.blink_until:
            act = "blink"
        else:
            act = self.state
        fl = self.frames.get(act) or self.frames["idle"]
        if act != getattr(self, "last_act", None):
            self.last_act = act
            self.frame_idx = 0
        interval = SPEED.get(act, FRAME_MS)
        if act in ("run", "side_run", "run_l", "side_run_l") and self.speed > 0:
            mb = self.speed / (1024.0 * 1024.0)
            interval = int(max(62, min(130, 125 - mb * 18)))
        if now - self.last_frame_t >= interval / 1000.0:
            self.frame_idx += 1
            self.last_frame_t = now
        try:
            self._render(act, self.frame_idx % len(fl))
        except Exception as e:
            _log("render error: %r" % (e,))
        u.SetTimer(self.hwnd, 1, 60, None)

    # ---- Win32 window ----------------------------------------------------
    def _menu(self):
        m = u.CreatePopupMenu()
        u.AppendMenuW(m, 0, MENU_OPEN, "打开 KLEE")
        u.AppendMenuW(m, 0, MENU_POKE, "可莉说一句")
        u.AppendMenuW(m, 0, MENU_MUTE, "开启语音" if self.muted else "静音")
        u.AppendMenuW(m, 0, MENU_RESET, "复位位置")
        u.AppendMenuW(m, 0, MENU_EXIT, "退出桌宠")
        pt = wintypes.POINT()
        u.GetCursorPos(ctypes.byref(pt))
        cmd = u.TrackPopupMenu(m, 0x0002 | 0x0100, pt.x, pt.y, 0, self.hwnd, None)
        g.DeleteObject(m)
        if cmd == MENU_OPEN:
            self.open_klee()
        elif cmd == MENU_POKE:
            self._play_click_act()
        elif cmd == MENU_MUTE:
            self.muted = not self.muted
        elif cmd == MENU_RESET:
            vx, vy, vw, vh = _virtual_bounds()
            x, y = vx + vw - self.w - 28, vy + vh - self.h - 72
            u.SetWindowPos(self.hwnd, None, max(vx, x), max(vy, y), 0, 0, 0x0001 | 0x0004)
            _save_pos(max(vx, x), max(vy, y))
        elif cmd == MENU_EXIT:
            self._notify_pet_off()
            u.PostMessageW(self.hwnd, WM_DESTROY, 0, 0)

    def open_klee(self):
        try:
            port = int(open(PORT_FILE, encoding="ascii").read().strip())
        except Exception:
            port = self.port
        try:
            os.startfile("http://127.0.0.1:%d/" % port)
        except Exception:
            pass

    def _notify_pet_off(self):
        """Keep KLEE's pet_enabled switch in sync when exiting from the pet menu."""
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/pet" % self.port, data=b'{"enable":false}',
                headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(req, timeout=1.0).read()
        except Exception:
            pass

    def _on_msg(self, hwnd, msg, wp, lp):
        if msg == WM_NCHITTEST:
            r = wintypes.RECT()
            u.GetWindowRect(hwnd, ctypes.byref(r))
            x = (lp & 0xFFFF) - r.left
            y = ((lp >> 16) & 0xFFFF) - r.top
            if 0 <= x < self.w and 0 <= y < self.h and self._cur_raw:
                a = self._cur_raw[(y * self.w + x) * 4 + 3]
                if a > 16:
                    return HTCAPTION
            return HTTRANSPARENT
        if msg == WM_LBUTTONDOWN:
            pt = wintypes.POINT()
            u.GetCursorPos(ctypes.byref(pt))
            self._down = (pt.x, pt.y, False)
            return 0
        if msg == WM_LBUTTONUP:
            pt = wintypes.POINT()
            u.GetCursorPos(ctypes.byref(pt))
            if self._down and abs(pt.x - self._down[0]) + abs(pt.y - self._down[1]) < 5:
                self._play_click_act()
            self._down = None
            return 0
        if msg == WM_RBUTTONUP:
            self._menu()
            return 0
        if msg == WM_EXITSIZEMOVE:
            if not self._stop.is_set() and self.hwnd:
                r = wintypes.RECT()
                u.GetWindowRect(self.hwnd, ctypes.byref(r))
                _save_pos(r.left, r.top)
            return 0
        if msg == WM_TIMER and wp == 1:
            self._tick()
            return 0
        if msg == WM_DESTROY:
            u.KillTimer(hwnd, 1)
            u.PostQuitMessage(0)
            return 0
        return u.DefWindowProcW(hwnd, msg, wp, lp)

    def request_stop(self):
        """Thread-safe stop request (used when embedded in the KLEE process).

        Posts WM_QUIT directly to the pet's message-loop thread so shutdown
        cannot fail from a stale/truncated HWND.
        """
        self._stop.set()
        try:
            if self._tid:
                u.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            elif self.hwnd:
                u.PostMessageW(self.hwnd, WM_DESTROY, 0, 0)
        except Exception as e:
            _log("request_stop error: %r" % (e,))

    def start(self, single_instance=True):
        self._tid = k32.GetCurrentThreadId()
        # standalone runs are single-instance; embedded mode relies on KLEE itself
        if single_instance:
            k32.CreateMutexW(None, True, "KLEE_PixelPet_SingleInstance")
            if k32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
                return
        self.load_frames()
        if os.path.isfile(CATALOG_JSON):
            try:
                self.catalog = json.load(open(CATALOG_JSON, encoding="utf-8"))
                self.state_map = self.catalog.get("state_map") or {}
                self.items = self.catalog.get("items") or []
                self.voice_ready = _extract_voice()
            except Exception as e:
                _log("catalog error: %r" % (e,))
        cls = WNDCLASSW()
        self._proc = WNDPROC(self._on_msg)
        cls.lpfnWndProc = self._proc
        cls.hInstance = k32.GetModuleHandleW(None)
        cls.lpszClassName = "KLEEPixelPetClass"
        u.RegisterClassW(ctypes.byref(cls))
        self.hwnd = u.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            "KLEEPixelPetClass", "KLEE Pixel Pet", WS_POPUP,
            0, 0, self.w, self.h, None, None, cls.hInstance, None)
        if not self.hwnd:
            _log("CreateWindowExW failed")
            return
        self.hdc = g.CreateCompatibleDC(None)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = self.w
        bmi.bmiHeader.biHeight = -self.h      # top-down
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        self.bits = P()
        self.dib = g.CreateDIBSection(self.hdc, ctypes.byref(bmi), DIB_RGB_COLORS,
                                      ctypes.byref(self.bits), None, 0)
        self.old_bmp = g.SelectObject(self.hdc, self.dib)
        # DPI-aware size: keep logical size ~288x264 across 100%/125%/150%
        dpi = u.GetDpiForWindow(self.hwnd) or 96
        k = dpi / 96.0
        dw, dh = int(round(self.w / k)), int(round(self.h / k))
        vx, vy, vw, vh = _virtual_bounds()
        px, py = _load_pos()
        if px < 0 or py < 0:
            px, py = vx + vw - dw - 28, vy + vh - dh - 72
        px = max(vx, min(px, vx + vw - dw))
        py = max(vy, min(py, vy + vh - dh))
        u.SetWindowPos(self.hwnd, None, px, py, dw, dh, 0x0004)
        self._render("idle", 0)
        u.ShowWindow(self.hwnd, 4)      # SW_SHOWNOACTIVATE
        threading.Thread(target=self._poll_loop, daemon=True).start()
        self.speak("greet", min_gap=0)
        u.SetTimer(self.hwnd, 1, 60, None)
        _log("pet started pid=%d voice=%s" % (os.getpid(), self.voice_ready))
        msg = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))
        self.stop()

    def stop(self):
        self._stop.set()
        with self._voice_lock:
            if self._alias:
                mm.mciSendStringW("close " + self._alias, None, 0, None)
                self._alias = None
        if self.hwnd:
            if u.IsWindow(self.hwnd):
                r = wintypes.RECT()
                if u.GetWindowRect(self.hwnd, ctypes.byref(r)):
                    _save_pos(r.left, r.top)
                u.DestroyWindow(self.hwnd)
        if self.hdc:
            if self.old_bmp:
                g.SelectObject(self.hdc, self.old_bmp)
            if self.dib:
                g.DeleteObject(self.dib)
            g.DeleteDC(self.hdc)
        _log("pet stopped")


def main():
    port = 17890
    try:
        port = int(open(PORT_FILE, encoding="ascii").read().strip())
    except Exception:
        pass
    try:
        KleePet(port=port).start()
    except Exception as e:
        _log("startup failed: %r" % (e,))


if __name__ == "__main__":
    main()
