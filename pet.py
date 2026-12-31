# -*- coding: utf-8 -*-
"""KLEE Q-style pixel desktop pet — zero third-party dependencies.

Pure ctypes Win32 layered window (UpdateLayeredWindow + premultiplied BGRA)
playing compressed frames from assets/pet/frames.bin, with optional official
Klee voice lines from assets/pet/voice.zip (extracted to %LOCALAPPDATA% on
first run).  Works on Windows 10 / 11, any DPI, multi-monitor; transparent
pixels are click-through (WM_NCHITTEST -> HTTRANSPARENT).  Test feature,
off by default, enabled from Settings -> 像素桌宠（测试功能）.
"""
import array
import ctypes
import json
import math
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

try:
    import winreg
except Exception:
    winreg = None

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("LOCALAPPDATA") or APP_DIR
BASE_DIR = getattr(sys, "_MEIPASS", APP_DIR)
PET_ASSETS = os.path.join(BASE_DIR, "assets", "pet")
PORT_FILE = os.path.join(DATA_DIR, "KLEE", "port")
POS_FILE = os.path.join(DATA_DIR, "KLEE", "pet_pos.json")
PREF_FILE = os.path.join(DATA_DIR, "KLEE", "pet_prefs.json")
SKIN_DIR = os.path.join(DATA_DIR, "KLEE", "pet_skins")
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
WM_NCLBUTTONDOWN = 0x00A1
WM_NCLBUTTONUP = 0x00A2
WM_MOUSEMOVE = 0x0200
WM_NCMOUSEMOVE = 0x00A0
VK_LBUTTON = 0x01
WM_RBUTTONUP = 0x0204
WM_NCRBUTTONUP = 0x00A4
WM_MOVE = 0x0003
WM_EXITSIZEMOVE = 0x0232
WM_TIMER = 0x0113
WM_DESTROY = 0x0002
WM_QUIT = 0x0012
WM_DPICHANGED = 0x02E0

SPI_GETWORKAREA = 0x0030
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
GA_ROOT = 2
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
COLORONCOLOR = 3
STRETCH_HALFTONE = 4

GRAV = 2600.0            # px/s^2 for the throw / fall physics
WALK_SPEED = 70.0        # px/s while strolling around the desktop
FLY_MIN_SPEED = 280.0    # release speed (px/s) that turns a drop into a throw
IDLE_SLEEP_SEC = 240.0   # system-wide input idle time before dozing off
MAX_PETS = 4

# Process-wide voice gate: survives OFF->ON restarts / multiple KleePet
# instances inside KLEE, unlike a per-instance lock.
_VOICE_GLOCK = threading.Lock()
_GLOBAL_VOICE_UNTIL = [0.0]
_GLOBAL_ALIASES = set()
_VOICE_SEQ = [0]
_ALL_PETS = []
_ALL_LOCK = threading.Lock()
MENU_OPEN = 1001
MENU_POKE = 1002
MENU_MUTE = 1003
MENU_RESET = 1004
MENU_EXIT = 1005
MENU_TOP = 1006
MENU_BIGGER = 1007
MENU_SMALLER = 1008
MENU_QUIET = 1009
MENU_AUTOSTART = 1010
MENU_SPAWN = 1011
MENU_SKIN = 1012

FRAME_MS = 220
SPEED = {"idle": 150, "blink": 100, "walk": 130, "walk_l": 130, "run": 100, "run_l": 100,
         "walk_side": 145, "walk_side_l": 145, "climb_up": 140, "climb_down": 140,
         "side_run": 100, "side_run_l": 100, "jump": 85, "celebrate": 95,
         "drag": 100, "sleep": 300, "turn": 100, "talk": 160,
         "dodoco": 120, "bomb": 95, "clover": 110, "jail": 110,
         "wave": 140, "yawn": 230}
# Pseudo-actions that are horizontal mirrors of an existing action, generated
# at load time.
MIRROR_SRC = {"walk_l": "walk", "walk_side_l": "walk_side"}
# Strolling uses `walk_side` — the side-on jog frames re-centred in place
# (baked into frames.bin).  The old side_run / walk / run performance frames
# sweep the character 77<->210px across the frame and MUST NOT drive real
# desktop walking, or the pet flickers wildly inside the window.
WALK_ACTS = ("walk_side", "walk_side_l", "walk", "climb_up", "climb_down")
# 角色在 288 帧内的几何: 身体中心 x≈138, 半宽≈52, 头顶≈距顶 62 行 → 用于贴边与顶边余量
EDGE_X0 = 86          # 138 - 52, 窗口允许溢出屏幕边缘的幅度(让身体能真正贴到屏幕边)
EDGE_Y0 = 62          # 头顶到窗口顶的余量(向上走/放置时不至于头顶出屏)
RANDOM_ACTS = [
    ("jump", 1.5, 4, ""), ("celebrate", 1.8, 2, "done"),
    ("run", 1.6, 2, ""), ("run_l", 1.6, 2, ""),
    ("side_run", 1.2, 2, ""), ("side_run_l", 1.2, 2, ""),
    ("talk", 2.2, 3, "click"), ("dodoco", 1.6, 2, "click"),
    ("bomb", 2.0, 2, "burst"), ("clover", 1.8, 2, "greet"),
    ("wave", 1.4, 3, "click"), ("yawn", 2.3, 2, "paused"),
    ("jail", 1.7, 1, "paused"), ("sleep", 3.6, 1, "paused"),
]
# NOTE: walk is NOT a random performance any more — it is driven by the
# strolling engine (_maybe_start_walk) which really moves the window.
CLICK_ACTS = ("jump", "celebrate", "run", "run_l", "side_run",
              "side_run_l", "talk", "dodoco", "bomb", "clover",
              "wave", "yawn")
# Instant left<->right flips between mirrored frames look jittery ("鬼畜").
MIRROR_OF = {"run": "run_l", "run_l": "run",
             "side_run": "side_run_l", "side_run_l": "side_run"}
# Facing direction matters across different actions too: run (right) followed
# by side_run_l (left) is the same jarring left/right flip.
FACING = {"run": 1, "side_run": 1, "walk": 1,
          "run_l": -1, "side_run_l": -1}


def _opposite_facing(act):
    d = FACING.get(act)
    return {k for k, v in FACING.items() if v == -d} if d else set()


def _draw_safe(bag, blocked, act_of=lambda x: x):
    """Draw an item that isn't the mirror of the last shown act(s).

    Skipped mirror items stay in the bag for later in the same round, so every
    action still plays exactly once per round with no adjacent left/right flip.
    """
    blocked = {b for b in blocked if b}
    for i in range(len(bag) - 1, -1, -1):
        if act_of(bag[i]) not in blocked:
            return bag.pop(i)
    return None      # only mirror(s) left -> defer to next round
BLINK_EVERY = 3.2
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
u.UnregisterClassW.argtypes = [wintypes.LPCWSTR, P]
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
u.GetAsyncKeyState.argtypes = [ctypes.c_int]
u.GetAsyncKeyState.restype = ctypes.c_short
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
g.CreateFontW.argtypes = [ctypes.c_int] * 5 + [wintypes.DWORD] * 8 + [wintypes.LPCWSTR]
g.CreateFontW.restype = P
g.TextOutW.argtypes = [P, ctypes.c_int, ctypes.c_int, wintypes.LPCWSTR, ctypes.c_int]
g.SetTextColor.argtypes = [P, wintypes.DWORD]
g.SetTextColor.restype = wintypes.DWORD
g.SetBkMode.argtypes = [P, ctypes.c_int]
u.UpdateLayeredWindow.argtypes = [P, P, P, P, P, P, wintypes.DWORD, P, wintypes.DWORD]
u.UpdateLayeredWindow.restype = wintypes.BOOL
g.StretchBlt.argtypes = [P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         wintypes.DWORD]
g.StretchBlt.restype = wintypes.BOOL
g.SetStretchBltMode.argtypes = [P, ctypes.c_int]
g.SetStretchBltMode.restype = ctypes.c_int
u.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, P, wintypes.UINT]
u.SystemParametersInfoW.restype = wintypes.BOOL
u.GetAncestor.argtypes = [P, wintypes.UINT]
u.GetAncestor.restype = P
u.GetClassNameW.argtypes = [P, wintypes.LPWSTR, ctypes.c_int]
u.IsWindowVisible.argtypes = [P]
u.IsWindowVisible.restype = wintypes.BOOL
u.EnumWindows.argtypes = [P, P]
u.EnumWindows.restype = wintypes.BOOL
u.GetLastInputInfo.argtypes = [P]
u.GetLastInputInfo.restype = wintypes.BOOL
k32.GetTickCount64.restype = ctypes.c_ulonglong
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


def _work_area():
    """Primary monitor work area (excludes the taskbar)."""
    r = wintypes.RECT()
    try:
        if u.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(r), 0):
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    vx, vy, vw, vh = _virtual_bounds()
    return vx, vy, vx + vw, vy + vh


def _load_prefs():
    try:
        d = json.load(open(PREF_FILE, encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_prefs(d):
    try:
        os.makedirs(os.path.dirname(PREF_FILE), exist_ok=True)
        json.dump(d, open(PREF_FILE, "w", encoding="utf-8"))
    except Exception:
        pass


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _autostart_get():
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            v, _t = winreg.QueryValueEx(k, "KLEE")
            return bool(str(v or "").strip())
    except Exception:
        return False


def _autostart_set(on, port):
    """Toggle KLEE's autostart through the local API so both the Run key and
    KLEE's own settings checkbox use the single engine.apply_autostart path."""
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/settings" % int(port),
            data=json.dumps({"autostart": bool(on)}).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=1.5).read()
        return True
    except Exception as e:
        _log("autostart set failed: %r" % (e,))
        return False


def _last_input_idle():
    """Seconds since the last keyboard / mouse input (0 if unavailable)."""
    try:
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
        li = LASTINPUTINFO()
        li.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if u.GetLastInputInfo(ctypes.byref(li)):
            return max(0.0, (k32.GetTickCount64() - li.dwTime) / 1000.0)
    except Exception:
        pass
    return 0.0


def _flip_h(raw, w, h):
    """Horizontally mirror a BGRA buffer (used for the walk_l pseudo-action)."""
    a = array.array("I")
    a.frombytes(raw)
    out = []
    for y in range(h):
        row = a[y * w:(y + 1) * w]
        row.reverse()
        out.append(row.tobytes())
    return b"".join(out)


def _list_skins():
    """User skin packs: %LOCALAPPDATA%/KLEE/pet_skins/<name>/frames.bin"""
    names = []
    try:
        for nm in sorted(os.listdir(SKIN_DIR)):
            d = os.path.join(SKIN_DIR, nm)
            if os.path.isfile(os.path.join(d, "frames.bin")):
                names.append(nm)
    except Exception:
        pass
    return names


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


class KleeMenu:
    """KLEE-styled layered popup menu (warm cream card, rounded corners,
    accent hover) — matches the in-app design instead of Win32 system menu."""
    W, PAD, ITEM_H = 172, 8, 30
    BG = (255, 253, 249)
    BORDER = (226, 212, 198)
    HOVER = (253, 236, 227)
    TEXT = (62, 34, 46)
    ACCENT = (228, 81, 44)

    def __init__(self, on_select):
        self.on_select = on_select
        self.items = []
        self.hover = -1
        self.visible = False
        self.hwnd = None
        self.hdc = self.dib = self.bits = self.old_bmp = self.font = None
        self._cls = "KLEEPetMenu_%d_%x" % (os.getpid(), id(self))
        self._proc = WNDPROC(self._on_msg)
        cls = WNDCLASSW()
        cls.lpfnWndProc = self._proc
        cls.hInstance = k32.GetModuleHandleW(None)
        cls.lpszClassName = self._cls
        u.RegisterClassW(ctypes.byref(cls))
        self.h = self.PAD * 2 + 30 * 5
        self.hwnd = u.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            self._cls, "KLEE Menu", WS_POPUP, 0, 0, self.W, self.h,
            None, None, cls.hInstance, None)
        self._buf_w = self._buf_h = 0
        self._setup_buffers(self.W, self.h)
        self.font = g.CreateFontW(-15, 0, 0, 0, 400, 0, 0, 0,
                                  134, 0, 0, 0, 0, "Microsoft YaHei UI")

    def _setup_buffers(self, w, h):
        """(Re)create the 32-bit DIB backing store for the given menu size."""
        if self.dib:
            try:
                g.SelectObject(self.hdc, self.old_bmp)
                g.DeleteObject(self.dib)
            except Exception:
                pass
        if not self.hdc:
            self.hdc = g.CreateCompatibleDC(None)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        self.bits = P()
        self.dib = g.CreateDIBSection(self.hdc, ctypes.byref(bmi), DIB_RGB_COLORS,
                                      ctypes.byref(self.bits), None, 0)
        self.old_bmp = g.SelectObject(self.hdc, self.dib)
        self._buf_w, self._buf_h = w, h

    def _inside(self, x, y):
        return (0 <= x < self.W and 0 <= y < self.h)

    def _render(self):
        buf = bytearray(self.W * self.h * 4)
        r = 10
        for y in range(self.h):
            for x in range(self.W):
                # rounded rectangle alpha mask
                dx = max(r - x, 0, x - (self.W - 1 - r))
                dy = max(r - y, 0, y - (self.h - 1 - r))
                inside = (dx * dx + dy * dy) <= r * r
                if not inside:
                    continue
                edge = (dx * dx + dy * dy >= (r - 1) * (r - 1)
                        or x == 0 or y == 0 or x == self.W - 1 or y == self.h - 1)
                row = (y - self.PAD) // self.ITEM_H
                col = self.BORDER if edge else self.BG
                if 0 <= row < len(self.items) and row == self.hover:
                    col = self.HOVER if not edge else self.BORDER
                if (y > self.PAD and (y - self.PAD) % self.ITEM_H == 0
                        and 0 < row < len(self.items)):
                    col = (240, 230, 220)
                j = (y * self.W + x) * 4
                buf[j], buf[j + 1], buf[j + 2], buf[j + 3] = col[2], col[1], col[0], 255
        ctypes.memmove(self.bits, bytes(buf), len(buf))
        g.SetBkMode(self.hdc, 1)   # TRANSPARENT
        g.SetTextColor(self.hdc, self.TEXT[0] | (self.TEXT[1] << 8) | (self.TEXT[2] << 16))
        old = g.SelectObject(self.hdc, self.font)
        for i, (label, _cmd) in enumerate(self.items):
            ty = self.PAD + i * self.ITEM_H + 7
            g.TextOutW(self.hdc, 18, ty, label, len(label))
        g.SelectObject(self.hdc, old)
        # GDI text may zero the alpha channel; restore rounded alpha mask
        p = (ctypes.c_ubyte * (self.W * self.h * 4)).from_address(self.bits.value)
        for y in range(self.h):
            for x in range(self.W):
                dx = max(r - x, 0, x - (self.W - 1 - r))
                dy = max(r - y, 0, y - (self.h - 1 - r))
                p[(y * self.W + x) * 4 + 3] = 255 if dx * dx + dy * dy <= r * r else 0
        pt = wintypes.POINT(0, 0)
        sz = wintypes.SIZE(self.W, self.h)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        u.UpdateLayeredWindow(self.hwnd, None, None, ctypes.byref(sz),
                              self.hdc, ctypes.byref(pt), 0, ctypes.byref(blend), ULW_ALPHA)

    def show(self, x, y, items):
        self.items = items
        mx = 0
        for label, _cmd in items:
            px = sum(15 if ord(ch) > 127 else 8 for ch in str(label))
            mx = max(mx, px)
        self.W = max(172, min(320, mx + 44))
        self.h = self.PAD * 2 + self.ITEM_H * len(items)
        self.hover = -1
        if (self._buf_w, self._buf_h) != (self.W, self.h):
            self._setup_buffers(self.W, self.h)
        vx, vy, vw, vh = _virtual_bounds()
        x = max(vx, min(x, vx + vw - self.W))
        y = max(vy, min(y, vy + vh - self.h))
        u.SetWindowPos(self.hwnd, None, x, y, self.W, self.h, 0x0004)
        self._render()
        u.ShowWindow(self.hwnd, 4)
        self.visible = True

    def hide(self):
        self.visible = False
        u.ShowWindow(self.hwnd, 0)

    def _on_msg(self, hwnd, msg, wp, lp):
        if msg == WM_NCHITTEST:
            r = wintypes.RECT()
            u.GetWindowRect(hwnd, ctypes.byref(r))
            x, y = (lp & 0xFFFF) - r.left, ((lp >> 16) & 0xFFFF) - r.top
            return 1 if self._inside(x, y) else HTTRANSPARENT
        if msg == WM_MOUSEMOVE:
            x, y = lp & 0xFFFF, (lp >> 16) & 0xFFFF
            row = (y - self.PAD) // self.ITEM_H
            new_hover = row if self._inside(x, y) and 0 <= row < len(self.items) else -1
            if new_hover != self.hover:
                self.hover = new_hover
                self._render()
            return 0
        if msg == WM_LBUTTONUP:
            x, y = lp & 0xFFFF, (lp >> 16) & 0xFFFF
            row = (y - self.PAD) // self.ITEM_H
            cmd = self.items[row][1] if 0 <= row < len(self.items) and self._inside(x, y) else None
            self.hide()
            if cmd is not None:
                self.on_select(cmd)
            return 0
        if msg == WM_RBUTTONUP:
            self.hide()
            return 0
        return u.DefWindowProcW(hwnd, msg, wp, lp)


class KleePet:
    def __init__(self, port=17890, extra=False):
        self.port = port
        self.extra = bool(extra)      # secondary pet spawned from the menu
        prefs = _load_prefs()
        try:
            self.scale = min(2.0, max(0.5, float(prefs.get("scale") or 1.0)))
        except Exception:
            self.scale = 1.0
        self.topmost = bool(prefs.get("topmost", True))
        self.quiet = bool(prefs.get("quiet", False))
        self.skin = str(prefs.get("skin") or "")
        self.blob = None
        self.index = None
        self.w = self.h = 0
        self.foot_row = 200           # last opaque content row (feet) in a frame
        self.edge_x = self.edge_y = 0
        self.dpi = 96
        self.dw = self.dh = 0         # physical window size
        self.foot_px = 0
        self.x = self.y = 0           # physical window position
        self.frames = {}          # act -> [(offset, length), ...]
        self._cache = {}          # (act, idx) -> raw BGRA bytes
        self._cur_raw = b""
        self.hwnd = None
        self.menu = None
        self._cls_name = None
        self._tid = 0
        self.hdc = None
        self.dib = None
        self.bits = None
        self.old_bmp = None
        self.sdc = None           # scaled target DIB (only when window != frame size)
        self.sdib = None
        self.sbits = None
        self.sold = None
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
        self._voice_lock = _VOICE_GLOCK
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
        self.run_act = "run"
        self._down = None
        self._stop = threading.Event()
        self.catalog = {}
        self.state_map = {}
        self.items = []
        self.voice_ready = False
        # desktop motion / physics / interaction state
        self.walk = None              # {'dir': +-1, 'until', 'speed', 't'}
        self.fly = None               # {'x','y','vx','vy','t','bounces'}
        self.next_walk_at = time.time() + random.uniform(5.0, 11.0)
        self._drag_hist = []          # [(t, left, top)] sampled while dragging
        self._last_click_at = 0.0
        self.auto_sleep = False       # system-idle doze
        self._idle_check_t = 0.0

    # ---- baked frames ----------------------------------------------------
    def _frames_path(self):
        if self.skin:
            p = os.path.join(SKIN_DIR, self.skin, "frames.bin")
            if os.path.isfile(p):
                return p
        return FRAMES_BIN

    def load_frames(self):
        path = self._frames_path()
        with open(path, "rb") as f:
            self.blob = f.read()
        if self.blob[:4] != b"KPET":
            raise RuntimeError("bad frames.bin magic")
        ver, w, h, hlen = struct.unpack_from("<HHHI", self.blob, 4)
        if ver != 1:
            raise RuntimeError("unsupported frames.bin version")
        self.index = json.loads(self.blob[14:14 + hlen].decode("utf-8"))
        self.frames = self.index["actions"]
        self.w, self.h = w, h
        self.foot_row = 200
        try:
            self.foot_row = int(self.index.get("foot") or 200)
        except Exception:
            self.foot_row = 200
        if path != FRAMES_BIN:
            sj = os.path.join(os.path.dirname(path), "skin.json")
            if os.path.isfile(sj):
                try:
                    meta = json.load(open(sj, encoding="utf-8"))
                    self.foot_row = int(meta.get("foot") or self.foot_row)
                except Exception:
                    pass
        base = 14 + hlen
        # fix absolute offsets (stored relative to blob payload)
        for act, locs in self.frames.items():
            self.frames[act] = [[base + o, n] for o, n in locs]
        for mir, src in MIRROR_SRC.items():
            if src in self.frames and mir not in self.frames:
                self.frames[mir] = self.frames[src]
        if "idle" not in self.frames:
            raise RuntimeError("no idle frames")
        self._cache.clear()
        _log("frames loaded: %d actions, %d bytes, %dx%d skin=%r foot=%d" %
             (len(self.frames), len(self.blob), w, h, self.skin or "", self.foot_row))

    def _frame_raw(self, act, idx):
        key = (act, idx)
        raw = self._cache.get(key)
        if raw is None:
            src_act = MIRROR_SRC.get(act, act)
            locs = self.frames.get(src_act) or self.frames["idle"]
            off, n = locs[idx % len(locs)]
            raw = zlib.decompress(self.blob[off:off + n])
            if len(raw) != self.w * self.h * 4:
                raise RuntimeError("frame size mismatch")
            if act in MIRROR_SRC:
                raw = _flip_h(raw, self.w, self.h)
            if len(self._cache) > 48:
                self._cache.clear()
            self._cache[key] = raw
        return raw

    def _render(self, act, idx):
        self._cur_raw = self._frame_raw(act, idx)
        ctypes.memmove(self.bits, self._cur_raw, len(self._cur_raw))
        pt = wintypes.POINT(0, 0)
        if self.sdc and (self.dw, self.dh) != (self.w, self.h):
            g.SetStretchBltMode(self.sdc, COLORONCOLOR)   # nearest-neighbour, crisp pixels
            g.StretchBlt(self.sdc, 0, 0, self.dw, self.dh,
                         self.hdc, 0, 0, self.w, self.h, SRCCOPY)
            hdc = self.sdc
        else:
            hdc = self.hdc
        sz = wintypes.SIZE(self.dw, self.dh)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        u.UpdateLayeredWindow(self.hwnd, None, None, ctypes.byref(sz),
                              hdc, ctypes.byref(pt), 0,
                              ctypes.byref(blend), ULW_ALPHA)

    # ---- geometry: DPI, user scale, placement ----------------------------
    def _recalc_geom(self):
        k = (self.dpi or 96) / 96.0
        self.dw = max(64, int(round(self.w * self.scale * k)))
        self.dh = max(64, int(round(self.h * self.scale * k)))
        self.foot_px = int(round(self.foot_row * self.dh / self.h))
        # how far the window may slide past a screen edge so the BODY (not the
        # invisible frame margin) touches the edge
        self.edge_x = int(round(EDGE_X0 * self.dw / self.w))
        self.edge_y = int(round(EDGE_Y0 * self.dh / self.h))

    def _free_dibs(self):
        for dc_a, bmp_a, old_a, bits_a in (("sdc", "sdib", "sold", "sbits"),
                                           ("hdc", "dib", "old_bmp", "bits")):
            dc, bmp, old = getattr(self, dc_a), getattr(self, bmp_a), getattr(self, old_a)
            if dc and old:
                try:
                    g.SelectObject(dc, old)
                except Exception:
                    pass
            if bmp:
                try:
                    g.DeleteObject(bmp)
                except Exception:
                    pass
            if dc:
                try:
                    g.DeleteDC(dc)
                except Exception:
                    pass
            setattr(self, dc_a, None)
            setattr(self, bmp_a, None)
            setattr(self, old_a, None)
            setattr(self, bits_a, None)

    def _make_dib(self, w, h):
        dc = g.CreateCompatibleDC(None)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h      # top-down
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        bits = P()
        bmp = g.CreateDIBSection(dc, ctypes.byref(bmi), DIB_RGB_COLORS,
                                 ctypes.byref(bits), None, 0)
        old = g.SelectObject(dc, bmp)
        return dc, bmp, old, bits

    def _setup_dibs(self):
        self._free_dibs()
        self.hdc, self.dib, self.old_bmp, self.bits = self._make_dib(self.w, self.h)
        if (self.dw, self.dh) != (self.w, self.h):
            self.sdc, self.sdib, self.sold, self.sbits = self._make_dib(self.dw, self.dh)

    def _place(self, x, y, save=False):
        """Move + resize the window, clamped so the body can reach the edges."""
        vx, vy, vw, vh = _virtual_bounds()
        ex = self.edge_x
        x = max(vx - ex, min(int(x), vx + vw - self.dw + ex))
        y = max(vy, min(int(y), vy + vh - self.dh))
        self.x, self.y = x, y
        if self.hwnd:
            u.SetWindowPos(self.hwnd, None, x, y, self.dw, self.dh,
                           SWP_NOZORDER | SWP_NOACTIVATE)
        if save and not self.extra:
            _save_pos(x, y)

    def _move_to(self, x, y):
        """Position-only move used by walking / physics (body-edge aware)."""
        vx, vy, vw, vh = _virtual_bounds()
        ex = self.edge_x
        x = max(vx - ex, min(int(x), vx + vw - self.dw + ex))
        y = int(y)
        if x == self.x and y == self.y:
            return
        self.x, self.y = x, y
        if self.hwnd:
            u.SetWindowPos(self.hwnd, None, x, y, 0, 0,
                           SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)

    def _relayout(self, new_scale=None, new_dpi=None):
        """Apply a new scale / DPI and keep the feet anchored on screen."""
        old_dw, old_foot = self.dw, self.foot_px
        if new_scale is not None:
            self.scale = max(0.5, min(2.0, float(new_scale)))
        if new_dpi is not None:
            self.dpi = int(new_dpi) or 96
        self._recalc_geom()
        self._setup_dibs()
        nx = self.x + (old_dw - self.dw) // 2
        ny = self.y + old_foot - self.foot_px
        self._shown = None           # force a repaint with the new DIBs
        self._place(nx, ny)
        _log("relayout scale=%d%% dpi=%d dw=%d dh=%d" %
             (int(round(self.scale * 100)), self.dpi, self.dw, self.dh))

    def _apply_topmost(self):
        if not self.hwnd:
            return
        hf = P(HWND_TOPMOST) if self.topmost else P(HWND_NOTOPMOST)
        u.SetWindowPos(self.hwnd, hf, 0, 0, 0, 0,
                       SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def _save_pref(self, key, value):
        if self.extra:
            return
        d = _load_prefs()
        d[key] = value
        _save_prefs(d)

    def _next_scale(self, step):
        scales = (0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0)
        if step > 0:
            for sc in scales:
                if sc > self.scale + 0.01:
                    return sc
            return scales[-1]
        for sc in reversed(scales):
            if sc < self.scale - 0.01:
                return sc
        return scales[0]

    def _cycle_skin(self):
        skins = [""] + _list_skins()
        try:
            i = skins.index(self.skin if self.skin in skins else "")
        except ValueError:
            i = 0
        nxt = skins[(i + 1) % len(skins)]
        old_skin, old_dw, old_foot = self.skin, self.dw, self.foot_px
        try:
            old_w = self.w
            self.skin = nxt
            self.load_frames()
            self._recalc_geom()
            self._setup_dibs()
            nx = self.x + (old_dw - self.dw) // 2
            ny = self.y + old_foot - self.foot_px
            self._place(nx, ny)
            self._save_pref("skin", self.skin)
            self.last_act = None      # force frame reset
            self._shown = None
            _log("skin -> %r (%dx%d)" % (self.skin or "default", self.w, self.h))
        except Exception as e:
            _log("skin switch failed (%r): %r" % (nxt, e))
            self.skin = old_skin
            try:
                self.load_frames()
                self._recalc_geom()
                self._setup_dibs()
            except Exception:
                pass

    def _on_dpi_changed(self, wp, lp):
        try:
            ndpi = int(wp) & 0xFFFF
            self._relayout(new_dpi=ndpi)
            if lp:
                rr = ctypes.cast(ctypes.c_void_p(lp), ctypes.POINTER(wintypes.RECT)).contents
                self._place(rr.left, rr.top)
            _log("DPICHANGED dpi=%d dw=%d dh=%d" % (self.dpi, self.dw, self.dh))
        except Exception as e:
            _log("dpi change error: %r" % (e,))
        return 0

    # ---- desktop motion: walking, throw physics, window ledges ----------
    def _landing_surface(self, px, feet_y, feet_next):
        """Top edge (y) of a visible window near the falling feet (from 40px
        above up to the next predicted step below); None when there is none."""
        hits = []
        lo = int(feet_y) - 40
        hi = int(feet_next) + 4

        @ctypes.WINFUNCTYPE(wintypes.BOOL, P, P)
        def _cb(hw, lp):
            try:
                if hw == self.hwnd or (self.menu and hw == self.menu.hwnd):
                    return True
                if not u.IsWindowVisible(hw):
                    return True
                r = wintypes.RECT()
                if not u.GetWindowRect(hw, ctypes.byref(r)):
                    return True
                if r.right - r.left < 80 or r.bottom - r.top < 40:
                    return True
                if not (r.left < px < r.right):
                    return True
                if lo <= r.top <= hi:
                    cls = ctypes.create_unicode_buffer(48)
                    u.GetClassNameW(hw, cls, 48)
                    if cls.value not in ("Progman", "WorkerW", "Shell_TrayWnd",
                                         "Shell_SecondaryTrayWnd"):
                        hits.append(int(r.top))
            except Exception:
                pass
            return True

        try:
            u.EnumWindows(_cb, 0)
        except Exception:
            pass
        return min(hits) if hits else None

    def _phys_tick(self, now):
        f = self.fly
        if not f:
            return
        dt = max(0.0, min(0.08, now - f["t"]))
        f["t"] = now
        f["vy"] += GRAV * dt
        nx = f["x"] + f["vx"] * dt
        ny = f["y"] + f["vy"] * dt
        vx0, vy0, vw0, vh0 = _virtual_bounds()
        ex = self.edge_x
        if nx < vx0 - ex:
            nx = vx0 - ex
            f["vx"] = -f["vx"] * 0.45
        elif nx > vx0 + vw0 - self.dw + ex:
            nx = vx0 + vw0 - self.dw + ex
            f["vx"] = -f["vx"] * 0.45
        if f["vy"] > 0:
            feet = ny + self.foot_px
            feet_next = feet + f["vy"] * 0.065 + 4
            px = int(nx) + self.dw // 2
            hit = self._landing_surface(px, feet, feet_next)
            if hit is None:
                floor = _work_area()[3]
                if feet_next >= floor:
                    hit = floor
            if hit is not None and feet >= hit - 1:
                ny = hit - self.foot_px
                if f["vy"] > 560 and f["bounces"] < 1:
                    f["bounces"] += 1
                    f["vy"] = -f["vy"] * 0.30
                    f["vx"] *= 0.65
                    f["x"], f["y"] = nx, ny
                    self._move_to(nx, ny)
                    _log("THROW bounce vy=%.0f" % f["vy"])
                    return
                self.fly = None
                self._move_to(nx, ny)
                if not self.extra:
                    _save_pos(self.x, self.y)
                self.next_walk_at = now + random.uniform(3.0, 8.0)
                _log("THROW landed at (%d,%d)" % (self.x, self.y))
                return
        f["x"], f["y"] = nx, ny
        self._move_to(nx, ny)

    def _on_drag_end(self):
        """WM_EXITSIZEMOVE: remember position; a flung pet turns into a throw."""
        if not self.hwnd:
            return
        r = wintypes.RECT()
        if not u.GetWindowRect(self.hwnd, ctypes.byref(r)):
            return
        self.x, self.y = r.left, r.top
        now = time.time()
        if not self.extra:
            _save_pos(r.left, r.top)
        hist = [h for h in self._drag_hist if now - h[0] <= 0.30]
        self._drag_hist = []
        if len(hist) >= 2 and self.state == "idle":
            t0, x0, y0 = hist[0]
            t1, x1, y1 = hist[-1]
            dt = max(0.016, t1 - t0)
            vx = (x1 - x0) / dt
            vy = (y1 - y0) / dt
            if abs(vx) + abs(vy) > FLY_MIN_SPEED:
                vx = max(-1400.0, min(1400.0, vx))
                vy = max(-1400.0, min(1400.0, vy))
                self.walk = None
                self.rand_act = None
                self.auto_sleep = False
                self.fly = {"x": float(r.left), "y": float(r.top), "vx": vx, "vy": vy,
                            "t": now, "bounces": 0}
                _log("THROW vx=%.0f vy=%.0f from (%d,%d)" % (vx, vy, r.left, r.top))

    def _maybe_start_walk(self, now):
        if self.quiet or self.auto_sleep or self.state != "idle":
            return False
        if self.rand_act or self.fly or self.walk or self._down:
            return False
        # 8-way strolling: screen coords (y down), diagonals normalised to unit speed
        dirs = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
        dx, dy = random.choice(dirs)
        toward = False
        try:
            pt = wintypes.POINT()
            if u.GetCursorPos(ctypes.byref(pt)):
                cdx = pt.x - (self.x + self.dw // 2)
                cdy = pt.y - (self.y + self.foot_px)
                d2 = cdx * cdx + cdy * cdy
                if random.random() < 0.5 and 80 * 80 < d2 < 850 * 850:
                    k = int(round(math.atan2(cdy, cdx) / (math.pi / 4.0))) % 8
                    dx, dy = dirs[k]
                    toward = True
        except Exception:
            pass
        spd = WALK_SPEED * (1.12 if toward else random.uniform(0.88, 1.1))
        if dx and dy:
            spd *= 0.7071
        dur = random.uniform(3.2, 7.5)
        self.walk = {"dx": dx, "dy": dy, "until": now + dur, "t": now, "speed": spd}
        self.next_rand_at = max(self.next_rand_at, now + dur + 2.0)
        _log("WALK start dir=(%+d,%+d) dur=%.1f%s" % (dx, dy, dur, " ->cursor" if toward else ""))
        return True

    def _walk_tick(self, now):
        w = self.walk
        if not w:
            return
        if (now >= w["until"] or self.state != "idle" or self._down
                or self.rand_act or self.fly or self.quiet or self.auto_sleep):
            self.walk = None
            if not self.extra:
                _save_pos(self.x, self.y)
            self.next_walk_at = now + random.uniform(9.0, 24.0)
            _log("WALK stop")
            return
        dt = max(0.0, min(0.06, now - w["t"]))
        w["t"] = now
        dx, dy = w["dx"], w["dy"]
        nx = self.x + dx * w["speed"] * dt
        ny = self.y + dy * w["speed"] * dt
        # horizontal bounds: body edge may touch the screen edge (window margin slides out)
        vx0, vy0, vw0, vh0 = _virtual_bounds()
        ex = self.edge_x
        lo, hi = vx0 - ex, vx0 + vw0 - self.dw + ex
        if nx <= lo:
            nx = lo
            if dx < 0:
                dx = -dx
                _log("WALK turn at left edge")
        elif nx >= hi:
            nx = hi
            if dx > 0:
                dx = -dx
                _log("WALK turn at right edge")
        # vertical bounds: top edge + floor (feet on the taskbar line); band always
        # includes the current y so a floating pet never jumps onto the band edge
        wa = _work_area()
        ylo = min(wa[1] + self.edge_y, self.y)
        yhi = max(wa[3] - self.foot_px, self.y)
        if ny <= ylo:
            ny = ylo
            if dy < 0:
                dy = -dy
                _log("WALK turn at top edge")
        elif ny >= yhi:
            ny = yhi
            if dy > 0:
                dy = -dy
                _log("WALK turn at bottom edge")
        w["dx"], w["dy"] = dx, dy
        self._move_to(int(round(nx)), int(round(ny)))

    # ---- voice -----------------------------------------------------------
    def speak(self, kind, min_gap=5.0):
        """Play one official line; returns duration in seconds (0 if skipped).

        Serialised with a process-wide lock + timestamp so UI thread, polling
        thread and any restarted pet instance can never play two lines at once.
        """
        with _VOICE_GLOCK:
            if self.muted or not self.voice_ready:
                return 0.0
            now = time.time()
            if (now < self.voice_until or now < _GLOBAL_VOICE_UNTIL[0]
                    or now - self.last_voice_t < min_gap):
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
            # hard guarantee: stop/close EVERY alias ever opened in this process
            # (even ones owned by a previous pet instance after OFF->ON)
            for old in list(_GLOBAL_ALIASES):
                mm.mciSendStringW("stop " + old, None, 0, None)
                rc = mm.mciSendStringW("close " + old, None, 0, None)
                _log("VOICE purge %s rc=%d" % (old, rc))
            _GLOBAL_ALIASES.clear()
            self._alias = None
            _VOICE_SEQ[0] += 1
            self.voice_seq = _VOICE_SEQ[0]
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
            _GLOBAL_ALIASES.add(alias)
            self.last_voice_t = now
            self.voice_until = now + ms / 1000.0 + 1.5   # >=1.5s silence after each line
            _GLOBAL_VOICE_UNTIL[0] = self.voice_until
            _log("VOICE play %s alias=%s ms=%d until=%.2f" % (kind, alias, ms, self.voice_until))

            def _close_later():
                time.sleep(ms / 1000.0 + 0.55)
                with _VOICE_GLOCK:
                    if alias in _GLOBAL_ALIASES:
                        mm.mciSendStringW("stop " + alias, None, 0, None)
                        rc = mm.mciSendStringW("close " + alias, None, 0, None)
                        _GLOBAL_ALIASES.discard(alias)
                        _log("VOICE close %s rc=%d" % (alias, rc))
                    if self._alias == alias:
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
        if self.auto_sleep or self.quiet:
            return
        if self.walk:
            self.walk = None
            if not self.extra:
                _save_pos(self.x, self.y)
        pool = [r for r in RANDOM_ACTS if r[0] in self.frames]
        if not pool:
            self.next_rand_at = now + 6.0
            return
        blocked = list(_opposite_facing(getattr(self, "last_act", None)) |
                       _opposite_facing(self.last_rand_act)|
                       {MIRROR_OF.get(getattr(self, "last_act", None)),
                        MIRROR_OF.get(self.last_rand_act)})
        entry = None
        for _ in range(3):
            if not self._bag:
                self._bag = list(pool)
                random.shuffle(self._bag)
                if len(self._bag) > 1 and self._bag[-1][0] == self.last_rand_act:
                    self._bag[-1], self._bag[0] = self._bag[0], self._bag[-1]
            entry = _draw_safe(self._bag, blocked, lambda r: r[0])
            if entry is not None:
                break
        if entry is None:
            self._bag = list(pool)
            random.shuffle(self._bag)
            entry = _draw_safe(self._bag, blocked, lambda r: r[0]) or self._bag.pop()
        act, dur, _, voice = entry
        self.last_rand_act = act
        vlen = self.speak(voice, min_gap=4.0) if voice else 0.0
        self.rand_act = act
        self.rand_until = max(now + dur, now + vlen + 0.15)
        self.next_rand_at = max(self.rand_until, self.voice_until) + random.uniform(2.5, 5.0)

    def _on_click(self, now):
        """A plain release: single click plays a random act, double click an easter egg."""
        if now - self._last_click_at < 0.42:
            self._last_click_at = 0.0
            self._double_click(now)
        else:
            self._last_click_at = now
            self._play_click_act()

    def _double_click(self, now):
        pool = [a for a in ("celebrate", "bomb", "clover", "dodoco") if a in self.frames]
        if not pool:
            return
        act = random.choice(pool)
        self.walk = None
        self.auto_sleep = False
        self.rand_act = act
        vlen = self.speak("done" if act == "celebrate" else "click", min_gap=2.0)
        self.rand_until = max(now + 2.0, now + vlen + 0.15)
        self.next_rand_at = max(self.rand_until, self.voice_until) + random.uniform(2.5, 5.0)
        _log("DOUBLE-CLICK -> %s" % act)

    def _play_click_act(self, voice=True):
        self.walk = None
        self.auto_sleep = False
        pool = [a for a in CLICK_ACTS if a in self.frames]
        if not pool:
            return
        blocked = list(_opposite_facing(getattr(self, "last_act", None)) |
                       _opposite_facing(self.last_click_act)|
                       {MIRROR_OF.get(getattr(self, "last_act", None)),
                        MIRROR_OF.get(self.last_click_act)})
        act = None
        for _ in range(3):
            if not self._click_bag:
                self._click_bag = list(pool)
                random.shuffle(self._click_bag)
                if len(self._click_bag) > 1 and self._click_bag[-1] == self.last_click_act:
                    self._click_bag[-1], self._click_bag[0] = self._click_bag[0], self._click_bag[-1]
            act = _draw_safe(self._click_bag, blocked)
            if act is not None:
                break
        if act is None:
            self._click_bag = list(pool)
            random.shuffle(self._click_bag)
            act = _draw_safe(self._click_bag, blocked) or self._click_bag.pop()
        self.last_click_act = act
        _log("CLICK act=%s" % act)
        now = time.time()
        vlen = self.speak("click", min_gap=4.0) if voice else 0.0
        n = len(self.frames[act])
        base = SPEED.get(act, FRAME_MS) / 1000.0 * max(4, n)
        self.rand_act = act
        self.rand_until = max(now + base, now + vlen + 0.15)
        self.next_rand_at = max(self.rand_until, self.voice_until) + 2.5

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
                        if self.prev_active == 0:
                            self.run_act = random.choice(("run", "side_run"))
                        self.state = self.run_act
                    else:
                        self.state = "idle"
                if self.prev_done is not None:
                    if done_ids - self.prev_done:
                        self.state = "celebrate"
                        vlen = self.speak("done", min_gap=6.0)
                        self.celebrate_until = max(now + 2.2, now + vlen + 0.15)
                    elif active > 0 and self.prev_active == 0:
                        self.speak("download_start", min_gap=10.0)
                self.prev_done = done_ids
                self.prev_active = active
            if busy:
                self.rand_act = None
            elif (now > self.celebrate_until and self.rand_act is None and not self.walk
                  and now >= self.next_rand_at):
                self._start_random(now)
            self._stop.wait(0.8)

    def _tick(self):
        now = time.time()
        if getattr(self, "_re_topmost", False):
            self._re_topmost = False
            self._apply_topmost()
        # system-wide idle doze: no input for IDLE_SLEEP_SEC -> doze off; any input wakes her
        if now - self._idle_check_t > 1.0:
            self._idle_check_t = now
            idle_s = _last_input_idle()
            if (idle_s >= IDLE_SLEEP_SEC and self.state == "idle" and not self.rand_act
                    and not self.walk and not self.fly and not self._down and not self.quiet):
                if not self.auto_sleep:
                    self.auto_sleep = True
                    _log("IDLE sleep on (%.0fs without input)" % idle_s)
            elif idle_s < 2.0 and self.auto_sleep:
                self.auto_sleep = False
                _log("IDLE sleep off (input)")
        if self.rand_act and now >= self.rand_until:
            self.rand_act = None
        if (self.state == "idle" and not self.rand_act and not self.auto_sleep
                and not self.walk and now >= self.last_blink_t + BLINK_EVERY):
            self.last_blink_t = now
            self.blink_until = now + BLINK_MS / 1000.0
        # Drag only after real pointer travel (>10px); small WM_NCHITTEST /
        # native-caption jitter on a plain click must not swallow the click.
        if self._down:
            if u.GetAsyncKeyState(VK_LBUTTON) & 0x8000:
                if not self._down[2]:
                    pt = wintypes.POINT()
                    u.GetCursorPos(ctypes.byref(pt))
                    if abs(pt.x - self._down[0]) + abs(pt.y - self._down[1]) > 10:
                        self._down = (self._down[0], self._down[1], True)
                        self.walk = None
            else:
                # Native caption drag may swallow WM_NCLBUTTONUP.  Always clear
                # _down on release so the drag animation can't get stuck.
                was_drag = self._down[2]
                self._down = None
                if not was_drag:
                    self._on_click(now)
        if self._down and self._down[2] and self.hwnd:
            r = wintypes.RECT()
            if u.GetWindowRect(self.hwnd, ctypes.byref(r)):
                self._drag_hist.append((now, r.left, r.top))
                if len(self._drag_hist) > 12:
                    del self._drag_hist[0]
        # throw / fall physics, then autonomous strolling
        self._phys_tick(now)
        if self.walk:
            self._walk_tick(now)
        elif (not self.fly and not self.rand_act and not self.auto_sleep and not self._down
              and self.state == "idle" and now >= self.next_walk_at):
            if not self._maybe_start_walk(now):
                self.next_walk_at = now + 2.5
        if self._down and self._down[2]:
            act = "drag"
        elif self.fly:
            act = "jump" if "jump" in self.frames else "drag"
        elif self.walk:
            wdx = self.walk.get("dx", 1)
            wdy = self.walk.get("dy", 0)
            if wdx > 0 and "walk_side" in self.frames:
                act = "walk_side"
            elif wdx < 0 and "walk_side_l" in self.frames:
                act = "walk_side_l"
            elif wdx == 0 and wdy < 0 and "climb_up" in self.frames:
                act = "climb_up"             # 向上: 背面攀爬
            elif wdx == 0 and wdy > 0 and "climb_down" in self.frames:
                act = "climb_down"           # 向下: 背面下爬
            elif wdx == 0 and "walk" in self.frames:
                act = "walk"                 # 旧皮肤无攀爬帧时的回退(正面走)
            else:                            # older skin without walk_side: fall back
                act = "side_run" if wdx >= 0 else "side_run_l"
        elif self.rand_act:
            act = self.rand_act
        elif self.auto_sleep:
            act = "sleep" if "sleep" in self.frames else "idle"
        elif self.state == "idle" and now < self.blink_until:
            act = "blink"
        else:
            act = self.state
        # Final choke point: nothing in the display pipeline may flip left<->right
        # in one step, regardless of whether the act came from a bag, download
        # state, click, or drag end.  The walk engine owns her facing while
        # strolling (it may turn her around at screen edges), so skip it then.
        prev = getattr(self, "last_act", None)
        if prev and not self.walk and (act == MIRROR_OF.get(prev) or act in _opposite_facing(prev)):
            _log("MIRROR blocked %s -> %s" % (prev, act))
            act = prev
        fl = self.frames.get(act) or self.frames["idle"]
        if act != getattr(self, "last_act", None):
            self.last_act = act
            self.frame_idx = 0
            _log("ACT %s" % act)
            if act == "drag":
                _log("DRAG animation started")
        interval = SPEED.get(act, FRAME_MS)
        if self.fly:
            interval = 46            # brisk tumble while airborne (~22 fps)
        elif self.walk:
            interval = 145           # strolling cadence on the side-on frames
        elif act in ("run", "side_run", "run_l", "side_run_l") and self.speed > 0:
            mb = self.speed / (1024.0 * 1024.0)
            interval = int(max(62, min(130, 125 - mb * 18)))
        if now - self.last_frame_t >= interval / 1000.0:
            self.frame_idx += 1
            self.last_frame_t = now
        idx = self.frame_idx % len(fl)
        if self.fly and len(fl) > 8:
            idx = (self.frame_idx + 5) % len(fl)   # skip the crouch/launch of jump
        key = (act, idx)
        if key != getattr(self, "_shown", None):
            self._shown = key
            try:
                self._render(act, idx)
            except Exception as e:
                _log("render error: %r" % (e,))
        u.SetTimer(self.hwnd, 1, 45, None)

    # ---- Win32 window ----------------------------------------------------
    def _dispatch_menu(self, cmd):
        if cmd == MENU_OPEN:
            self.open_klee()
        elif cmd == MENU_POKE:
            self._play_click_act()
        elif cmd == MENU_MUTE:
            self.muted = not self.muted
            if self.muted and self._alias:
                with _VOICE_GLOCK:
                    mm.mciSendStringW("stop " + self._alias, None, 0, None)
                    mm.mciSendStringW("close " + self._alias, None, 0, None)
                    _GLOBAL_ALIASES.discard(self._alias)
                    self._alias = None
            _log("MENU mute=%s" % self.muted)
        elif cmd == MENU_TOP:
            self.topmost = not self.topmost
            self._apply_topmost()
            self._save_pref("topmost", self.topmost)
            _log("MENU topmost=%s" % self.topmost)
        elif cmd == MENU_BIGGER:
            self._relayout(new_scale=self._next_scale(+1))
            self._save_pref("scale", self.scale)
        elif cmd == MENU_SMALLER:
            self._relayout(new_scale=self._next_scale(-1))
            self._save_pref("scale", self.scale)
        elif cmd == MENU_QUIET:
            self.quiet = not self.quiet
            self._save_pref("quiet", self.quiet)
            _log("MENU quiet=%s" % self.quiet)
        elif cmd == MENU_AUTOSTART:
            if _autostart_set(not _autostart_get(), self.port):
                _log("MENU autostart=%s" % _autostart_get())
            else:
                _log("MENU autostart toggle failed")
        elif cmd == MENU_SPAWN:
            spawn_extra_pet(self.port)
        elif cmd == MENU_SKIN:
            self._cycle_skin()
        elif cmd == MENU_RESET:
            wa = _work_area()
            self._place(wa[2] - self.dw - 28, wa[3] - self.dh - 40, save=True)
            _log("MENU reset -> (%d,%d)" % (self.x, self.y))
        elif cmd == MENU_EXIT:
            if self.extra:
                u.PostMessageW(self.hwnd, WM_DESTROY, 0, 0)
            else:
                self._notify_pet_off()
                u.PostMessageW(self.hwnd, WM_DESTROY, 0, 0)

    def _menu(self):
        if self.menu is None:
            return
        pt = wintypes.POINT()
        u.GetCursorPos(ctypes.byref(pt))
        items = [("打开 KLEE", MENU_OPEN), ("可莉说一句", MENU_POKE),
                 ("开启语音" if self.muted else "静音", MENU_MUTE),
                 ("取消置顶" if self.topmost else "置顶显示", MENU_TOP),
                 ("放大（当前 %d%%）" % int(round(self.scale * 100)), MENU_BIGGER),
                 ("缩小", MENU_SMALLER),
                 ("安静模式：%s" % ("开" if self.quiet else "关"), MENU_QUIET),
                 ("开机自启：%s" % ("开" if _autostart_get() else "关"), MENU_AUTOSTART)]
        skins = _list_skins()
        if skins:
            items.append(("换皮肤：%s" % (self.skin or "默认"), MENU_SKIN))
        items.append(("再来一只可莉", MENU_SPAWN))
        items.append(("复位位置", MENU_RESET))
        items.append(("退出桌宠", MENU_EXIT))
        self.menu.show(pt.x, pt.y, items)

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
            if (self.dw and self.dh and 0 <= x < self.dw and 0 <= y < self.dh
                    and self._cur_raw):
                # window may be scaled (user zoom / DPI): map back to frame pixels
                fx = x * self.w // self.dw
                fy = y * self.h // self.dh
                if 0 <= fx < self.w and 0 <= fy < self.h:
                    a = self._cur_raw[(fy * self.w + fx) * 4 + 3]
                    if a > 16:
                        return HTCAPTION
            return HTTRANSPARENT
        if msg in (WM_LBUTTONDOWN, WM_NCLBUTTONDOWN):
            if self.menu and self.menu.visible:
                self.menu.hide()
                return 0
            pt = wintypes.POINT()
            u.GetCursorPos(ctypes.byref(pt))
            self._down = (pt.x, pt.y, False)
            if msg == WM_NCLBUTTONDOWN:
                return u.DefWindowProcW(hwnd, msg, wp, lp)   # native caption drag
            return 0
        if msg in (WM_MOUSEMOVE, WM_NCMOUSEMOVE):
            if self._down and (wp & 0x0001):   # MK_LBUTTON
                pt = wintypes.POINT()
                u.GetCursorPos(ctypes.byref(pt))
                if abs(pt.x - self._down[0]) + abs(pt.y - self._down[1]) > 8:
                    self._down = (self._down[0], self._down[1], True)
            if msg == WM_NCMOUSEMOVE:
                return u.DefWindowProcW(hwnd, msg, wp, lp)
            return 0
        if msg in (WM_LBUTTONUP, WM_NCLBUTTONUP):
            if self._down and not self._down[2]:
                self._on_click(time.time())
            self._down = None
            return 0
        if msg in (WM_RBUTTONUP, WM_NCRBUTTONUP):
            self._menu()
            return 0
        if msg == WM_EXITSIZEMOVE:
            if not self._stop.is_set() and self.hwnd:
                try:
                    self._on_drag_end()
                except Exception as e:
                    _log("drag end error: %r" % (e,))
            return 0
        if msg == WM_DPICHANGED:
            return self._on_dpi_changed(wp, lp)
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
        try:
            self.load_frames()
        except Exception:
            if self.skin:      # broken user skin -> fall back to the built-in pack
                _log("skin load failed, revert skin=%r" % (self.skin,))
                self.skin = ""
                self.load_frames()
            else:
                raise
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
        # Unique class per instance: re-registering a fixed class name silently
        # fails on OFF->ON, leaving the new window bound to the dead instance's
        # WndProc (visible but never animating).
        self._cls_name = "KLEEPixelPet_%d_%x" % (os.getpid(), id(self))
        cls.lpszClassName = self._cls_name
        if not u.RegisterClassW(ctypes.byref(cls)):
            _log("RegisterClassW failed: %d" % k32.GetLastError())
            return
        self.hwnd = u.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            self._cls_name, "KLEE Pixel Pet", WS_POPUP,
            0, 0, self.w, self.h, None, None, cls.hInstance, None)
        if not self.hwnd:
            _log("CreateWindowExW failed")
            return
        # per-monitor DPI aware: keep the logical size constant (288x264 @100%),
        # so 125% / 150% screens get a proportionally larger physical window
        dpi = u.GetDpiForWindow(self.hwnd) or 96
        self.dpi = int(dpi)
        self._recalc_geom()
        self._setup_dibs()
        vx, vy, vw, vh = _virtual_bounds()
        if self.extra:
            px = random.randint(vx + vw // 4, max(vx + vw // 4 + 1, vx + vw - self.dw - 40))
            py = random.randint(vy + vh // 3, max(vy + vh // 3 + 1, vy + vh - self.dh - 40))
        else:
            px, py = _load_pos()
            if px < 0 or py < 0:
                wa = _work_area()
                px, py = wa[2] - self.dw - 28, wa[3] - self.dh - 40
        self._place(px, py)
        self.menu = KleeMenu(self._dispatch_menu)
        self._render("idle", 0)
        u.ShowWindow(self.hwnd, 4)      # SW_SHOWNOACTIVATE
        if self.topmost:
            self._apply_topmost()
            self._re_topmost = True     # one more pass on first tick (z-order settle)
        with _ALL_LOCK:
            _ALL_PETS.append(self)
        threading.Thread(target=self._poll_loop, daemon=True).start()
        self._play_click_act(voice=False)   # visible motion right on enable
        self.speak("greet", min_gap=0)
        u.SetTimer(self.hwnd, 1, 60, None)
        _log("pet started pid=%d voice=%s extra=%s dpi=%d scale=%.2f"
             % (os.getpid(), self.voice_ready, self.extra, self.dpi, self.scale))
        msg = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))
        self.stop()

    def stop(self):
        self._stop.set()
        with _ALL_LOCK:
            if self in _ALL_PETS:
                try:
                    _ALL_PETS.remove(self)
                except ValueError:
                    pass
        with self._voice_lock:
            if self._alias:
                mm.mciSendStringW("stop " + self._alias, None, 0, None)
                mm.mciSendStringW("close " + self._alias, None, 0, None)
                _GLOBAL_ALIASES.discard(self._alias)
                self._alias = None
        if self.hwnd:
            if u.IsWindow(self.hwnd):
                r = wintypes.RECT()
                if u.GetWindowRect(self.hwnd, ctypes.byref(r)) and not self.extra:
                    _save_pos(r.left, r.top)
                u.DestroyWindow(self.hwnd)
        self._free_dibs()
        if self._cls_name:
            try:
                u.UnregisterClassW(self._cls_name, k32.GetModuleHandleW(None))
            except Exception:
                pass
            self._cls_name = None
        if self.menu:
            try:
                u.DestroyWindow(self.menu.hwnd)
                g.SelectObject(self.menu.hdc, self.menu.old_bmp)
                g.DeleteObject(self.menu.dib)
                g.DeleteObject(self.menu.font)
                g.DeleteDC(self.menu.hdc)
                u.UnregisterClassW(self.menu._cls, k32.GetModuleHandleW(None))
            except Exception:
                pass
            self.menu = None
        _log("pet stopped")


def spawn_extra_pet(port):
    """Spawn one more KleePet (menu: 再来一只可莉), capped at MAX_PETS."""
    with _ALL_LOCK:
        alive = [p for p in _ALL_PETS if not p._stop.is_set()]
        if len(alive) >= MAX_PETS:
            return False
    inst = KleePet(port=port, extra=True)
    t = threading.Thread(target=inst.start, kwargs={"single_instance": False},
                         name="klee-pet-extra", daemon=True)
    t.start()
    _log("spawn extra pet (now %d)" % (len(alive) + 1))
    return True


def stop_all_pets():
    """Stop every live pet instance (primary + spawned extras)."""
    with _ALL_LOCK:
        pets = list(_ALL_PETS)
    for p in pets:
        try:
            p.request_stop()
        except Exception:
            pass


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
