# -*- coding: utf-8 -*-
"""KLEE Win32 frameless window + system tray controller (pure ctypes, no deps).

Handles:
  * stripping the native Edge --app title bar so the in-page Klee-themed bar is the only chrome
  * dragging / minimize / maximize / hide-to-tray / show from the local API
  * a system tray icon (four-leaf clover) with an open / hide / exit menu
"""
import ctypes
import json
import os
import sys
import threading
import time
from ctypes import wintypes

u = ctypes.windll.user32
g = ctypes.windll.gdi32
s = ctypes.windll.shell32
dw = ctypes.windll.dwmapi
P = ctypes.c_void_p

# --- 64-bit safe signatures -------------------------------------------------
u.GetWindowTextW.argtypes = [P, wintypes.LPWSTR, ctypes.c_int]
u.GetWindowTextLengthW.argtypes = [P]
u.GetWindowRect.argtypes = [P, P]
u.IsWindowVisible.argtypes = [P]
u.IsZoomed.argtypes = [P]
u.ShowWindow.argtypes = [P, ctypes.c_int]
u.SetForegroundWindow.argtypes = [P]
u.GetForegroundWindow.restype = P
u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
u.FindWindowW.restype = P
u.EnumWindows.argtypes = [P, P]
u.GetWindowLongW.argtypes = [P, ctypes.c_int]
u.GetWindowLongW.restype = ctypes.c_long
u.SetWindowLongW.argtypes = [P, ctypes.c_int, ctypes.c_long]
u.SetWindowPos.argtypes = [P, P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
u.ReleaseCapture.restype = wintypes.BOOL
u.SendMessageW.argtypes = [P, ctypes.c_uint, P, P]
u.SendMessageW.restype = P
u.PostMessageW.argtypes = [P, ctypes.c_uint, P, P]
u.LoadImageW.argtypes = [P, wintypes.LPCWSTR, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
u.LoadImageW.restype = P
u.DestroyIcon.argtypes = [P]
u.GetCursorPos.argtypes = [P]
u.CreatePopupMenu.restype = P
u.AppendMenuW.argtypes = [P, ctypes.c_uint, P, wintypes.LPCWSTR]
u.TrackPopupMenu.argtypes = [P, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_int, P, P]
u.DestroyMenu.argtypes = [P]
u.CreateWindowExW.argtypes = [ctypes.c_uint, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_uint,
                              ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                              P, P, P, P]
u.CreateWindowExW.restype = P
u.DefWindowProcW.argtypes = [P, ctypes.c_uint, P, P]
u.DefWindowProcW.restype = ctypes.c_ssize_t
u.RegisterClassW.argtypes = [P]
g.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
g.CreateRoundRectRgn.restype = P
u.SetWindowRgn.argtypes = [P, P, wintypes.BOOL]
u.GetMessageW.argtypes = [P, P, ctypes.c_uint, ctypes.c_uint]
u.DispatchMessageW.argtypes = [P]
u.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
u.RegisterWindowMessageW.restype = ctypes.c_uint
g.DeleteObject.argtypes = [P]
s.Shell_NotifyIconW.argtypes = [ctypes.c_uint, P]
dw.DwmSetWindowAttribute.argtypes = [P, ctypes.c_uint, P, ctypes.c_uint]
u.WindowFromPoint.argtypes = [wintypes.POINT]
u.WindowFromPoint.restype = P
u.GetAncestor.argtypes = [P, wintypes.UINT]
u.GetAncestor.restype = P
dw.DwmGetWindowAttribute.argtypes = [P, ctypes.c_uint, P, ctypes.c_uint]

# --- constants --------------------------------------------------------------
GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_FRAMECHANGED = 0x0020
SWP_NOACTIVATE = 0x0010
SW_HIDE = 0
SW_SHOW = 5
SW_MINIMIZE = 6
SW_RESTORE = 9
SW_MAXIMIZE = 3
WM_NCLBUTTONDOWN = 0x00A1
HTCAPTION = 2
WM_COMMAND = 0x0111
WM_TIMER = 0x0113
WM_DESTROY = 0x0002
WM_RBUTTONUP = 0x0205
WM_LBUTTONDBLCLK = 0x0203
WM_LBUTTONUP = 0x0202
WM_APP_TRAY = 0x8001
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
LR_DEFAULTSIZE = 0x0008
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100
TPM_NONOTIFY = 0x0080
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2
DWMWA_NCRENDERING_POLICY = 2
DWMNCRP_DISABLED = 1
NIF_INFO = 0x0010
NIIF_INFO = 0x00000001
NIIF_USER = 0x00000004
NIIF_LARGE_ICON = 0x00000020
NIIF_NOSOUND = 0x00000010
NIN_BALLOONUSERCLICK = 0x0405  # WM_USER + 5, sent as the tray callback event

WIN_STATE_PATH = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                              "KLEE", "window.json")
_tray = {"hwnd": None, "nid": None, "added": False, "on_notify_click": None, "balloon_ico": None,
         "popup": None, "popup_name": "", "popup_img": ""}


def _load_win_state():
    try:
        with open(WIN_STATE_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def _save_win_state(d):
    try:
        os.makedirs(os.path.dirname(WIN_STATE_PATH), exist_ok=True)
        tmp = WIN_STATE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, WIN_STATE_PATH)
    except Exception:
        pass


def tray_notify(title, msg):
    """Show the Windows bottom-right toast from our tray icon.
    With a balloon icon configured (assets/klee_done.ico) the toast shows the
    Klee sticker as its large picture (NIIF_USER | NIIF_LARGE_ICON). Sound is
    muted here because the voice clip is played separately via PlaySound.
    Clicking the toast fires on_notify_click."""
    nid = _tray.get("nid")
    if not nid or not _tray.get("added"):
        return False
    try:
        nid.uFlags = NIF_INFO
        nid.szInfoTitle = (title or "")[:63]
        nid.szInfo = (msg or "")[:255]
        b = _tray.get("balloon_ico")
        if b:
            # NIIF_USER + hBalloonIcon = custom picture in the toast (NIIF_LARGE_ICON is
            # mutually exclusive with NIIF_USER — Shell_NotifyIcon returns FALSE with it)
            nid.dwInfoFlags = NIIF_USER | NIIF_NOSOUND
            nid.hBalloonIcon = b
        else:
            nid.dwInfoFlags = NIIF_INFO | NIIF_NOSOUND
        nid.uTimeout = 10000
        return bool(s.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid)))
    except Exception:
        return False


# --- Klee completion popup: own topmost layered window at the desktop's
# bottom-right (system balloon style is replaced by a card showing the Klee
# picture).  Drawn per-pixel via GDI+ (PNG with alpha) onto a 32bpp DIB,
# presented with UpdateLayeredWindow.  Click -> on_notify_click; auto-hide 8s.
WM_APP_DONE = 0x8002
POPUP_W, POPUP_H = 430, 214
POPUP_EX = 0x08080088  # NOACTIVATE | TOPMOST | TOOLWINDOW | LAYERED, no WS_VISIBLE
_gp = {"ready": False}


class _GPStartup(ctypes.Structure):
    _fields_ = [("GdiplusVersion", ctypes.c_uint32), ("DebugEventCallback", P),
                ("SuppressBackgroundThread", wintypes.BOOL), ("SuppressExternalCodecs", wintypes.BOOL)]


class _RectF(ctypes.Structure):
    _fields_ = [("X", ctypes.c_float), ("Y", ctypes.c_float),
                ("Width", ctypes.c_float), ("Height", ctypes.c_float)]


def _gdiplus():
    if _gp.get("ready"):
        return True
    try:
        G = ctypes.windll.gdiplus
        F = ctypes.c_float
        G.GdiplusStartup.argtypes = [ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(_GPStartup), P]
        G.GdipCreateFromHDC.argtypes = [P, ctypes.POINTER(P)]
        G.GdipDeleteGraphics.argtypes = [P]
        G.GdipSetSmoothingMode.argtypes = [P, ctypes.c_int]
        G.GdipSetTextRenderingHint.argtypes = [P, ctypes.c_int]
        G.GdipSetInterpolationMode.argtypes = [P, ctypes.c_int]
        G.GdipCreatePath.argtypes = [ctypes.c_int, ctypes.POINTER(P)]
        G.GdipAddPathArc.argtypes = [P, F, F, F, F, F, F]
        G.GdipClosePathFigure.argtypes = [P]
        G.GdipFillPath.argtypes = [P, P, P]
        G.GdipDrawPath.argtypes = [P, P, P]
        G.GdipCreateSolidFill.argtypes = [ctypes.c_uint, ctypes.POINTER(P)]
        G.GdipCreatePen1.argtypes = [ctypes.c_uint, F, ctypes.c_int, ctypes.POINTER(P)]
        G.GdipDeleteBrush.argtypes = [P]
        G.GdipDeletePen.argtypes = [P]
        G.GdipDeletePath.argtypes = [P]
        G.GdipCreateBitmapFromFile.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(P)]
        G.GdipDrawImageRectI.argtypes = [P, P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        G.GdipDisposeImage.argtypes = [P]
        G.GdipCreateFontFamilyFromName.argtypes = [wintypes.LPCWSTR, P, ctypes.POINTER(P)]
        G.GdipCreateFont.argtypes = [P, F, ctypes.c_int, ctypes.c_int, ctypes.POINTER(P)]
        G.GdipDeleteFont.argtypes = [P]
        G.GdipDeleteFontFamily.argtypes = [P]
        G.GdipCreateStringFormat.argtypes = [ctypes.c_int, ctypes.c_ushort, ctypes.POINTER(P)]
        G.GdipSetStringFormatTrimming.argtypes = [P, ctypes.c_int]
        G.GdipDeleteStringFormat.argtypes = [P]
        G.GdipDrawString.argtypes = [P, wintypes.LPCWSTR, ctypes.c_int, P,
                                     ctypes.POINTER(_RectF), P, P]
        tok = ctypes.c_size_t()
        inp = _GPStartup(1, None, False, False)
        st = G.GdiplusStartup(ctypes.byref(tok), ctypes.byref(inp), None)
        _gp["G"] = G
        _gp["token"] = tok
        _gp["ready"] = (st == 0)
    except Exception:
        _gp["ready"] = False
    return _gp["ready"]


def _warmup_done_popup():
    """Pre-init GDI+, decode the Klee PNG once and cache the font family on the tray
    UI thread so the first (and every later) popup shows with no cold-start lag."""
    try:
        if not _gdiplus():
            return
        G = _gp["G"]
        fam = P()
        if G.GdipCreateFontFamilyFromName("Microsoft YaHei UI", None, ctypes.byref(fam)) != 0:
            G.GdipCreateFontFamilyFromName("Microsoft YaHei", None, ctypes.byref(fam))
        if fam:
            _gp["fam"] = fam
        path = _tray.get("popup_img") or ""
        if path and os.path.isfile(path):
            bmp = P()
            if G.GdipCreateBitmapFromFile(path, ctypes.byref(bmp)) == 0 and bmp:
                _gp["bmp"] = bmp
    except Exception as e:
        _log("popup warmup note: %r" % (e,))


def _premultiply(bits_addr, n):
    arr = (ctypes.c_ubyte * n).from_address(bits_addr)
    for i in range(0, n, 4):
        a = arr[i + 3]
        if 0 < a < 255:
            arr[i] = arr[i] * a // 255
            arr[i + 1] = arr[i + 1] * a // 255
            arr[i + 2] = arr[i + 2] * a // 255


def _render_done_popup(hwnd):
    path = _tray.get("popup_img") or ""
    if not _gdiplus() or not (_gp.get("bmp") or os.path.isfile(path)):
        raise RuntimeError("popup assets missing")
    if not _gp.get("fam") and not _gp.get("warmup"):
        _gp["warmup"] = True
        _warmup_done_popup()
    G = _gp["G"]
    W, H = POPUP_W, POPUP_H

    class _BMIH(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    class _BF(ctypes.Structure):
        _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                    ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]

    u.GetDC.argtypes = [P]; u.GetDC.restype = P
    u.ReleaseDC.argtypes = [P, P]
    g.CreateCompatibleDC.argtypes = [P]; g.CreateCompatibleDC.restype = P
    g.SelectObject.argtypes = [P, P]; g.SelectObject.restype = P
    g.DeleteObject.argtypes = [P]; g.DeleteDC.argtypes = [P]
    g.CreateDIBSection.argtypes = [P, P, ctypes.c_uint, ctypes.POINTER(P), P, ctypes.c_uint]
    g.CreateDIBSection.restype = P
    u.UpdateLayeredWindow.argtypes = [P, P, P, P, P, P, wintypes.DWORD, P, wintypes.DWORD]
    u.UpdateLayeredWindow.restype = wintypes.BOOL
    u.SystemParametersInfoW.argtypes = [ctypes.c_uint, ctypes.c_uint, P, ctypes.c_uint]
    u.SetTimer.argtypes = [P, ctypes.c_size_t, ctypes.c_uint, P]
    u.KillTimer.argtypes = [P, ctypes.c_size_t]

    hdc = u.GetDC(None)
    memdc = g.CreateCompatibleDC(hdc)
    bmi = _BMIH()
    bmi.biSize = ctypes.sizeof(bmi); bmi.biWidth = W; bmi.biHeight = -H
    bmi.biPlanes = 1; bmi.biBitCount = 32; bmi.biCompression = 0
    bits = P()
    hbm = g.CreateDIBSection(memdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    old = g.SelectObject(memdc, hbm) if hbm else None
    try:
        if not hbm or not bits:
            raise RuntimeError("CreateDIBSection failed")
        graphics = P()
        G.GdipCreateFromHDC(memdc, ctypes.byref(graphics))
        G.GdipSetSmoothingMode(graphics, 4)        # AntiAlias
        G.GdipSetTextRenderingHint(graphics, 4)    # AntiAlias
        G.GdipSetInterpolationMode(graphics, 7)    # HighQualityBicubic
        cf = ctypes.c_float

        def rrect(x, y, w, h, rad):
            p = P()
            G.GdipCreatePath(0, ctypes.byref(p))
            d = rad * 2
            G.GdipAddPathArc(p, cf(x), cf(y), cf(d), cf(d), cf(180), cf(90))
            G.GdipAddPathArc(p, cf(x + w - d), cf(y), cf(d), cf(d), cf(270), cf(90))
            G.GdipAddPathArc(p, cf(x + w - d), cf(y + h - d), cf(d), cf(d), cf(0), cf(90))
            G.GdipAddPathArc(p, cf(x), cf(y + h - d), cf(d), cf(d), cf(90), cf(90))
            G.GdipClosePathFigure(p)
            return p

        def fill(p, color):
            b = P()
            G.GdipCreateSolidFill(color, ctypes.byref(b))
            G.GdipFillPath(graphics, b, p)
            G.GdipDeleteBrush(b)

        def stroke(p, color, width):
            pen = P()
            G.GdipCreatePen1(color, cf(width), 2, ctypes.byref(pen))  # UnitPixel
            G.GdipDrawPath(graphics, pen, p)
            G.GdipDeletePen(pen)

        # soft two-layer shadow + rounded card (cream bg, warm accent border)
        fill(rrect(14, 12, W - 28, H - 34, 26), 0x2A1E120C)
        fill(rrect(16, 14, W - 32, H - 38, 24), 0x1A1E120C)
        card = rrect(12, 4, W - 24, H - 26, 24)
        fill(card, 0xFFFFFDF9)
        stroke(card, 0xF2E7A98F, 1.4)
        G.GdipDeletePath(card)

        # Klee picture (transparent PNG, cached at warmup)
        bmp = _gp.get("bmp")
        if bmp:
            G.GdipDrawImageRectI(graphics, bmp, 18, 4 + (H - 26 - 170) // 2, 170, 170)
        else:
            bmp = P()
            if G.GdipCreateBitmapFromFile(path, ctypes.byref(bmp)) == 0 and bmp:
                G.GdipDrawImageRectI(graphics, bmp, 18, 4 + (H - 26 - 170) // 2, 170, 170)
                G.GdipDisposeImage(bmp)

        def text(txt, x, y, w, h, size, style, color, ellipsis=False):
            fam = _gp.get("fam") or P()
            own_fam = False
            if not fam:
                fam = P()
                own_fam = True
                if G.GdipCreateFontFamilyFromName("Microsoft YaHei UI", None, ctypes.byref(fam)) != 0:
                    G.GdipCreateFontFamilyFromName("Microsoft YaHei", None, ctypes.byref(fam))
            font = P()
            G.GdipCreateFont(fam, cf(size), style, 2, ctypes.byref(font))  # UnitPixel
            fmt = P()
            G.GdipCreateStringFormat(0x1000, 0, ctypes.byref(fmt))         # NoWrap
            if ellipsis:
                G.GdipSetStringFormatTrimming(fmt, 3)                      # EllipsisCharacter
            br = P()
            G.GdipCreateSolidFill(color, ctypes.byref(br))
            rc = _RectF(x, y, w, h)
            G.GdipDrawString(graphics, txt, -1, font, ctypes.byref(rc), fmt, br)
            G.GdipDeleteBrush(br)
            G.GdipDeleteStringFormat(fmt)
            G.GdipDeleteFont(font)
            if own_fam and fam:
                G.GdipDeleteFontFamily(fam)

        tx = 196
        tw = W - 12 - 14 - tx
        cnt = int(_tray.get("popup_count") or 1)
        if cnt > 1:
            text("锵锵——已完成 %d 个文件！" % cnt, tx, 33, tw + 8, 32, 17, 1, 0xFFD9502A)
            text("最后完成：" + (_tray.get("popup_name") or ""), tx, 73, tw, 24, 12, 0, 0xFF4A3A31, True)
        else:
            text("锵锵——下载完成！", tx, 33, tw + 8, 32, 19, 1, 0xFFD9502A)
            text(_tray.get("popup_name") or "", tx, 73, tw, 24, 12.5, 0, 0xFF4A3A31, True)
        text("点这里打开所在文件夹", tx, 112, tw, 20, 10.5, 0, 0xFF9B8B7E)
        G.GdipDeleteGraphics(graphics)

        _premultiply(bits.value, W * H * 4)
        wa = wintypes.RECT()
        u.SystemParametersInfoW(0x30, 0, ctypes.byref(wa), 0)       # SPI_GETWORKAREA
        px = max(0, wa.right - W - 22)
        py = max(0, wa.bottom - H - 14)
        pt_dst = wintypes.POINT(px, py)
        sz = wintypes.SIZE(W, H)
        pt_src = wintypes.POINT(0, 0)
        bf = _BF(0, 0, 255, 1)                                       # AC_SRC_ALPHA
        ok = u.UpdateLayeredWindow(hwnd, None, ctypes.byref(pt_dst), ctypes.byref(sz),
                                   memdc, ctypes.byref(pt_src), 0, ctypes.byref(bf), 2)
        u.KillTimer(hwnd, 1)
        u.ShowWindow(hwnd, 4)                                        # SW_SHOWNOACTIVATE
        u.SetTimer(hwnd, 1, 8000, None)
        _log("popup show ok=%s at (%d,%d)" % (bool(ok), px, py))
    finally:
        if hbm and old:
            g.SelectObject(memdc, old)
        if hbm:
            g.DeleteObject(hbm)
        g.DeleteDC(memdc)
        u.ReleaseDC(None, hdc)


def done_popup(name, count=1):
    """Show the Klee card popup at the desktop bottom-right.
    Returns False when the popup is unavailable (caller falls back to balloon)."""
    h = _tray.get("popup")
    img = _tray.get("popup_img") or ""
    if not h or not u.IsWindow(h) or not img or not os.path.isfile(img):
        return False
    _tray["popup_name"] = name or ""
    _tray["popup_count"] = max(1, int(count or 1))
    try:
        return bool(u.PostMessageW(h, WM_APP_DONE, None, None))
    except Exception:
        return False


def _load_balloon_icon(path):
    try:
        if path and path.lower().endswith(".ico") and os.path.isfile(path):
            h = u.LoadImageW(None, path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if not h:
                h = u.LoadImageW(None, path, IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
            return h
    except Exception:
        pass
    return None

MENU_OPEN, MENU_HIDE, MENU_EXIT, MENU_MINI = 1, 2, 3, 4

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, P, ctypes.c_uint, P, P)
ENUMProc = ctypes.WINFUNCTYPE(wintypes.BOOL, P, P)


class GUID(ctypes.Structure):
    """ctypes.wintypes has no GUID in CPython — define the 16-byte layout."""
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", P),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", P),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeout", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", GUID),
        ("hBalloonIcon", P),
    ]


assert ctypes.sizeof(NOTIFYICONDATAW) == 976, ctypes.sizeof(NOTIFYICONDATAW)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", ctypes.c_uint),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", P),
        ("hIcon", P),
        ("hCursor", P),
        ("hbrBackground", P),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


# --- window discovery -------------------------------------------------------
WINDOW_TITLE = "KLEE — quark engine"


def find_window():
    """Find the visible Edge --app window belonging to KLEE."""
    hits = []

    @ENUMProc
    def cb(hwnd, _):
        if u.IsWindowVisible(hwnd):
            n = u.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value == WINDOW_TITLE or buf.value.startswith("KLEE — "):
                    hits.append(hwnd)
        return True

    u.EnumWindows(cb, 0)
    return hits[0] if hits else None


def strip_caption(hwnd):
    """Remove the Win32 title bar so the in-page Klee bar is the only header."""
    style = u.GetWindowLongW(hwnd, GWL_STYLE) & 0xFFFFFFFF
    if style & WS_CAPTION:
        new = style & ~WS_CAPTION & 0xFFFFFFFF
        if new >= 0x80000000:
            new -= 0x100000000
        u.SetWindowLongW(hwnd, GWL_STYLE, ctypes.c_long(new))
        u.SetWindowPos(hwnd, None, 0, 0, 0, 0,
                       SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE)
        return True
    return False


def round_corners(hwnd, radius=None):
    """Re-apply the clipped, rounded window region (see _apply_region)."""
    if not hwnd:
        return False
    return _apply_region(hwnd)


# --- frameless geometry ------------------------------------------------------
# After the native WS_CAPTION is stripped, Chromium draws its own app title bar
# INSIDE the client area (WM_NCCALCSIZE is handled as 0 non-client height), so
# the page ends up under a ~30px self-drawn caption.  We can't remove that from
# outside, but we can clip it off with a window region and shift the window up
# by the same amount: the visible frame is then exactly the in-page Klee top
# bar, with rounded corners.
CAPTION_H = 30          # Chromium custom-frame caption height @96dpi
CORNER_DIAM = 32        # rounded corner diameter (px, DPI-scaled at apply time)
_lock = threading.RLock()
_state = {"hwnd": None, "adopted": None, "maxed": None, "restore": None,
          "dragging": False, "region_bias": 0, "top_misses": 0,
          "vis_origin": None, "external_moves": 0}
_DEBUG = bool(os.environ.get("KLEE_WINLOG"))


def _log(msg):
    if not _DEBUG:
        return
    try:
        import time as _t
        p = os.path.join(os.environ.get("TEMP") or ".", "klee-win.log")
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (_t.strftime("%H:%M:%S"), msg))
    except Exception:
        pass

u.MonitorFromWindow.argtypes = [P, wintypes.DWORD]
u.MonitorFromWindow.restype = P
u.GetMonitorInfoW.argtypes = [P, P]
u.GetMonitorInfoW.restype = wintypes.BOOL
u.GetDpiForWindow.argtypes = [P]
u.GetDpiForWindow.restype = wintypes.UINT
u.IsWindow.argtypes = [P]
u.IsWindow.restype = wintypes.BOOL
u.IsIconic.argtypes = [P]
u.IsIconic.restype = wintypes.BOOL
u.ClientToScreen.argtypes = [P, P]
u.ClientToScreen.restype = wintypes.BOOL
u.GetAsyncKeyState.argtypes = [ctypes.c_int]
u.GetAsyncKeyState.restype = ctypes.c_short


def _dpi_scale(hwnd):
    try:
        dpi = u.GetDpiForWindow(hwnd)
        if dpi:
            return dpi / 96.0
    except Exception:
        pass
    return 1.0


def _cap(hwnd):
    return max(1, int(round(CAPTION_H * _dpi_scale(hwnd))))


def _metrics(hwnd):
    r = wintypes.RECT()
    c = wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    u.GetClientRect(hwnd, ctypes.byref(c))
    pt = wintypes.POINT(0, 0)
    u.ClientToScreen(hwnd, ctypes.byref(pt))
    return r, c, pt.x - r.left, pt.y - r.top


def _work_area(hwnd):
    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
    try:
        mon = u.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(mi)
        if mon and u.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return mi.rcWork
    except Exception:
        pass
    return None


def _content_offset(hwnd):
    """Find where Chromium's web content actually begins inside the app window.

    Win10/Win11 (and 100%/125% DPI) reserve a different self-drawn caption height.
    Hardcoding CAPTION_H=30 clipped too low on Win11, leaving a transparent,
    click-through strip at the top of the KLEE window. The render-widget child
    HWND gives the exact content origin on every OS/DPI/Edge version.
    Returns (left, top, width, height) in window-relative pixels, or None.
    """
    try:
        wr = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(wr))
        found = []

        def cb(ch, _):
            buf = ctypes.create_unicode_buffer(128)
            u.GetClassNameW(ch, buf, 128)
            if buf.value == "Chrome_RenderWidgetHostHWND":
                cr = wintypes.RECT()
                if u.GetWindowRect(ch, ctypes.byref(cr)):
                    found.append((0, cr))
            elif buf.value.startswith("Chrome_"):
                cr = wintypes.RECT()
                if u.GetWindowRect(ch, ctypes.byref(cr)):
                    cw, chh = cr.right - cr.left, cr.bottom - cr.top
                    if cw >= 400 and chh >= 300:
                        found.append((1, cr))
            return True

        cb_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        keep = cb_type(cb)
        u.EnumChildWindows(hwnd, keep, 0)
        found.sort(key=lambda item: item[0])
        for _, cr in found:
            l, t = cr.left - wr.left, cr.top - wr.top
            w, h = cr.right - cr.left, cr.bottom - cr.top
            if 0 <= l <= 40 and 0 <= t <= 120 and w >= 400 and h >= 300:
                return l, t, w, h
    except Exception:
        pass
    return None


def _insets(hwnd):
    """(left, top, right_border, bottom_border) of the real web content inside
    GetWindowRect(hwnd).  Used by both the clipped region and window placement so
    the two can never disagree about where the top caption strip is."""
    r, c, cl, ct = _metrics(hwnd)
    ww, wh = r.right - r.left, r.bottom - r.top
    co = _content_offset(hwnd)
    if co:
        l, t, cw, ch = co
        return l, t, max(0, ww - l - cw), max(0, wh - t - ch)
    cap = _cap(hwnd)
    return cl, ct + cap, max(0, ww - cl - c.right), max(0, wh - ct - c.bottom)


def _visible_rect(hwnd):
    """Screen rect of the actual KLEE page surface (excluding Chromium's caption)."""
    r, c, _l, _t = _metrics(hwnd)
    l, t, rb, bb = _insets(hwnd)
    return (r.left + l, r.top + t,
            (r.right - r.left) - l - rb, (r.bottom - r.top) - t - bb)


def _place_visible(hwnd, x, y, w, h):
    """Position/size the HWND so the visible page lands at (x, y, w, h)."""
    l, t, rb, bb = _insets(hwnd)
    u.SetWindowPos(hwnd, None, int(x - l), int(y - t),
                   int(w + l + rb), int(h + t + bb),
                   SWP_NOZORDER | SWP_NOACTIVATE)


def _apply_region(hwnd):
    """Clip to Chromium's real content surface, with rounded corners."""
    try:
        r, c, _cl, _ct = _metrics(hwnd)
        if c.right < 120 or c.bottom < 120:
            return False
        l, t, rb, bb = _insets(hwnd)
        ww, wh = r.right - r.left, r.bottom - r.top
        right, bottom = ww - rb, wh - bb
        if right - l < 120 or bottom - t < 120:
            return False
        # Some DWM/Win11 builds offset SetWindowRgn's origin from GetWindowRect by
        # the invisible resize border; _top_hit_ok() calibrates this bias at runtime.
        bias = int(_state.get("region_bias") or 0)
        diam = 0 if _state.get("maxed") == hwnd else int(round(CORNER_DIAM * _dpi_scale(hwnd)))
        region = g.CreateRoundRectRgn(l, max(0, t - bias), right, bottom, diam, diam)
        if not region:
            return False
        if not u.SetWindowRgn(hwnd, region, True):
            g.DeleteObject(region)
            return False
        pref = ctypes.c_int(DWMWCP_ROUND)
        dw.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
                                 ctypes.byref(pref), ctypes.sizeof(pref))
        # Win10 has no caption-colour attribute; DWM draws a 1px border + shadow
        # box around a region'd window (the ugly outline). Disable DWM non-client
        # rendering so the window is just our clipped, rounded page surface.
        policy = ctypes.c_int(DWMNCRP_DISABLED)
        dw.DwmSetWindowAttribute(hwnd, DWMWA_NCRENDERING_POLICY,
                                 ctypes.byref(policy), ctypes.sizeof(policy))
        return True
    except Exception:
        return False


def _top_hit_ok(hwnd):
    """True when a point 2px inside the top edge of the visible page actually
    hits our window (i.e. no click-through strip above the Klee top bar)."""
    try:
        vx, vy, vw, vh = _visible_rect(hwnd)
        if vw < 200 or vh < 200:
            return True
        hit = u.WindowFromPoint(wintypes.POINT(vx + vw // 2, vy + 2))
        if not hit:
            return False
        root = u.GetAncestor(hit, 2) or hit  # GA_ROOT
        if root == hwnd or hit == hwnd:
            return True
        # An unrelated always-on-top overlay above our window isn't a strip.
        ex = u.GetWindowLongW(root, GWL_EXSTYLE) & 0xFFFFFFFF
        if ex & 0x00000008:  # WS_EX_TOPMOST
            return True
    except Exception:
        return True
    return False


def verify_and_heal(hwnd):
    """Runtime self-check for click-through strips (Win10/Win11/DWM variants).

    1) If Edge/Windows moved the raw HWND after our initial lift (Edge restoring
       its own remembered bounds at y=0 is the classic Win11 case), re-lift the
       HWND so the clipped Chromium caption stays off-screen.
    2) If the top edge still fails WindowFromPoint, nudge the window region up
       in 2px steps (max 20px) to compensate a DWM region-origin difference.
    """
    try:
        if not hwnd or _state.get("dragging") or u.IsIconic(hwnd):
            return False
        if _state.get("maxed") == hwnd or u.IsZoomed(hwnd):
            return False
        r, c, _l, _t = _metrics(hwnd)
        ins = _insets(hwnd)
        origin = _state.get("vis_origin")
        if origin:
            want_x, want_y = origin[0] - ins[0], origin[1] - ins[1]
            if abs(r.left - want_x) > 3 or abs(r.top - want_y) > 3:
                moves = int(_state.get("external_moves") or 0) + 1
                _state["external_moves"] = moves
                if moves >= 2:
                    _log("external window move (%d,%d) -> want (%d,%d), re-lifting" %
                         (r.left, r.top, want_x, want_y))
                    u.SetWindowPos(hwnd, None, want_x, want_y, 0, 0,
                                   SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
                    _apply_region(hwnd)
                    _state["external_moves"] = 0
                    return True
        else:
            _state["vis_origin"] = _visible_rect(hwnd)[:2]
        if u.GetForegroundWindow() != hwnd:
            _state["top_misses"] = 0
            return False
        if _top_hit_ok(hwnd):
            _state["top_misses"] = 0
            return False
        misses = int(_state.get("top_misses") or 0) + 1
        _state["top_misses"] = misses
        bias = int(_state.get("region_bias") or 0)
        if misses >= 3 and bias < 20:
            _state["region_bias"] = bias + 2
            _state["top_misses"] = 0
            _log("top-edge click-through detected -> region bias +2 (total %d)" %
                 _state["region_bias"])
            _apply_region(hwnd)
            return True
    except Exception:
        pass
    return False


def geometry_info():
    """Allowlisted window geometry facts for the diagnostic report (no PII)."""
    try:
        hwnd = _hwnd()
        if not hwnd:
            return "- 窗口：未找到主窗口"
        r, c, cl, ct = _metrics(hwnd)
        l, t, rb, bb = _insets(hwnd)
        vx, vy, vw, vh = _visible_rect(hwnd)
        if u.IsIconic(hwnd) or vw < 200 or vh < 200:
            return "- 窗口：已最小化 · 标题栏内偏移 %dpx · 区域补偿 %dpx" % (
                t, int(_state.get("region_bias") or 0))
        ext = wintypes.RECT()
        extended = ""
        if dw.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(ext), ctypes.sizeof(ext)) == 0:
            dx, dy = ext.left - r.left, ext.top - r.top
            if dx or dy:
                extended = " · DWM 边框偏移 (%d,%d)" % (dx, dy)
        origin = _state.get("vis_origin")
        moved = bool(origin and abs(r.top - (origin[1] - t)) > 3)
        status = "穿透(窗口被外部移动)" if moved else ("OK" if _top_hit_ok(hwnd) else "穿透")
        return ("- 窗口：标题栏内偏移 %dpx · 可见区域 %dx%d · 区域补偿 %dpx · 顶边命中 %s%s"
                % (t, vw, vh, int(_state.get("region_bias") or 0), status, extended))
    except Exception as e:
        return "- 窗口：几何读取失败 (%s)" % type(e).__name__


def _adopt(hwnd):
    """First sight: place the window from the remembered *visible* page rect,
    lifting it by the current caption inset so the clipped strip stays off-screen.
    Returns True if the remembered state was maximized."""
    r, c, _l, _t = _metrics(hwnd)
    l, t, rb, bb = _insets(hwnd)
    saved = _load_win_state()
    rect = None
    if saved and isinstance(saved.get("rect"), (list, tuple)) and len(saved["rect"]) == 4:
        try:
            x, y, w, h = [int(v) for v in saved["rect"]]
            # Legacy v<=2 stored the HWND rect.  Treat its top-left as the desired
            # visible page origin: any old caption mismatch is corrected on upgrade
            # instead of being frozen into the new saved state.
            if saved.get("v") not in (2, 3):
                try:
                    k = _dpi_scale(hwnd) or 1.0
                    if k != 1.0:
                        x, y, w, h = [int(round(v * k)) for v in (x, y, w, h)]
                except Exception:
                    pass
            if w >= 800 and h >= 500:
                vx, vy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
                vw, vh = u.GetSystemMetrics(78), u.GetSystemMetrics(79)
                # keep a normal (non-maximized) window inside 95% of the
                # virtual screen so a stale full-screen rect can't blow up
                w = max(600, min(w, int(vw * 0.95)))
                h = max(400, min(h, int(vh * 0.95)))
                x = max(vx, min(x, vx + vw - max(240, w // 2)))
                y = max(vy, min(y, vy + vh - 160))
                rect = (x, y, w, h)
        except Exception:
            rect = None
    if rect:
        _place_visible(hwnd, rect[0], rect[1], rect[2], rect[3])
        _state["vis_origin"] = (rect[0], rect[1])
    else:
        # No remembered bounds: lift the raw app window so its page starts at
        # the original window top (the hidden caption sits above it).
        u.SetWindowPos(hwnd, None, r.left, r.top - t, 0, 0,
                       SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
        _state["vis_origin"] = (r.left, r.top)
    _apply_region(hwnd)
    return bool(rect and saved.get("maxed"))


def launch_position():
    """Edge --window-position / --window-size hint derived from the remembered
    visible page rect, so Edge doesn't restore its own bounds at y=0 and undo
    the caption lift.  Returns ((x, y), (w, h)) or (None, None)."""
    try:
        saved = _load_win_state()
        if not saved or not isinstance(saved.get("rect"), (list, tuple)):
            return None, None
        x, y, w, h = [int(v) for v in saved["rect"]]
        if w < 800 or h < 500:
            return None, None
        vx, vy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
        vw, vh = u.GetSystemMetrics(78), u.GetSystemMetrics(79)
        w = max(600, min(w, int(vw * 0.95)))
        h = max(400, min(h, int(vh * 0.95)))
        x = max(vx, min(x, vx + vw - max(240, w // 2)))
        y = max(vy, min(y, vy + vh - 160))
        # Approximate insets at 96dpi; _adopt() refines using the real child HWND.
        l, t = 7, CAPTION_H
        return (x - l, y - t), (w + 2 * l, h + l + t)
    except Exception:
        return None, None


def _hwnd():
    h = _state.get("hwnd")
    if h and u.IsWindow(h):
        return h
    h = find_window()
    if h:
        _state["hwnd"] = h
    return h


# --- window actions (called from HTTP thread) -------------------------------
def win_drag():
    """Manual drag: the page calls this on topbar mousedown; a worker follows
    the cursor with SetWindowPos while the left button stays down.

    (PostMessage WM_NCLBUTTONDOWN/HTCAPTION does nothing here: Chromium's
    Chrome_WidgetWin_1 handles NC messages itself once the frame is custom.)
    """
    hwnd = _hwnd()
    if not hwnd:
        return False
    if _state.get("dragging"):
        return True
    u.SetForegroundWindow(hwnd)
    pt = wintypes.POINT()
    u.GetCursorPos(ctypes.byref(pt))
    r, c, l, t = _metrics(hwnd)
    sx, sy, wx, wy = pt.x, pt.y, r.left, r.top
    _state["dragging"] = True

    def _loop():
        last = None
        try:
            while _state.get("dragging"):
                if not (u.GetAsyncKeyState(0x01) & 0x8000):  # VK_LBUTTON up -> stop
                    break
                p = wintypes.POINT()
                u.GetCursorPos(ctypes.byref(p))
                pos = (wx + (p.x - sx), wy + (p.y - sy))
                if pos != last:
                    last = pos
                    u.SetWindowPos(hwnd, None, pos[0], pos[1], 0, 0,
                                   SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
                time.sleep(0.008)
        finally:
            _state["dragging"] = False
            try:
                r, _c, _cl, _ct = _metrics(hwnd)
                l, t, _rb, _bb = _insets(hwnd)
                wa = _work_area(hwnd)
                top_limit = wa.top if wa else 0
                if t > 0 and top_limit - 2 <= r.top <= top_limit + t:
                    # Dragged to the top edge: Windows may clamp the HWND to the
                    # work area, leaving the clipped caption visible.  Lift now so
                    # the Klee top bar (not the caption) sits at the top edge.
                    u.SetWindowPos(hwnd, None, r.left, r.top - t, 0, 0,
                                   SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
                    _apply_region(hwnd)
                    _state["vis_origin"] = (r.left + l, r.top)
                else:
                    vx, vy, _vw, _vh = _visible_rect(hwnd)
                    _state["vis_origin"] = (vx, vy)
            except Exception:
                pass

    threading.Thread(target=_loop, daemon=True).start()
    return True


def win_minimize():
    hwnd = _hwnd()
    if hwnd:
        u.ShowWindow(hwnd, SW_MINIMIZE)
        return True
    return False


def win_toggle_max():
    """Fake maximize/restore that keeps the caption clipped.

    SW_MAXIMIZE would let Windows clamp the window to the work area, bringing
    the clipped caption back on-screen — so position/size the window ourselves.
    """
    hwnd = _hwnd()
    if not hwnd:
        return False
    u.SetForegroundWindow(hwnd)
    with _lock:
        r, c, l, t = _metrics(hwnd)
        vis = _visible_rect(hwnd)
        _log("toggle_max enter maxed=%s rect=%s vis=%s" % (
            _state.get("maxed") == hwnd, (r.left, r.top, r.right - r.left, r.bottom - r.top), vis))
        if _state.get("maxed") == hwnd:
            x, y, w, h = _state.get("restore") or vis
            _state["maxed"] = None
            _place_visible(hwnd, x, y, w, h)
        else:
            wa = _work_area(hwnd)
            if wa is None:
                wa = r
            _state["restore"] = vis
            _state["maxed"] = hwnd
            _place_visible(hwnd, wa.left, wa.top, wa.right - wa.left, wa.bottom - wa.top)
        _apply_region(hwnd)
    return True


def win_hide():
    hwnd = _hwnd()
    if hwnd:
        u.ShowWindow(hwnd, SW_HIDE)
        return True
    return False


def win_show():
    hwnd = _hwnd()
    if hwnd:
        u.ShowWindow(hwnd, SW_RESTORE if u.IsIconic(hwnd) else SW_SHOW)
        u.SetForegroundWindow(hwnd)
        _apply_region(hwnd)
        return True
    return False


def win_close():
    """Ask the Edge app window to close (so quitting KLEE leaves no dead window)."""
    hwnd = _hwnd()
    if hwnd:
        u.PostMessageW(hwnd, 0x0010, None, None)  # WM_CLOSE
        return True
    return False


# --- tray icon --------------------------------------------------------------
def _load_tray_icon(icon_path):
    """Load the tray HICON.  Gotcha: LoadImage only understands .ico, so a
    missing .ico in the PyInstaller bundle silently yields a blank tray icon.
    Fall back to the icon resource embedded in our own exe, then to the default."""
    h = None
    try:
        if icon_path and icon_path.lower().endswith(".ico") and os.path.isfile(icon_path):
            h = u.LoadImageW(None, icon_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if not h:
                h = u.LoadImageW(None, icon_path, IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
    except Exception:
        h = None
    if not h:
        try:
            s.ExtractIconW.argtypes = [P, wintypes.LPCWSTR, ctypes.c_uint]
            s.ExtractIconW.restype = P
            h = s.ExtractIconW(None, sys.executable, 0)
        except Exception:
            h = None
    if not h:
        try:
            u.LoadIconW.argtypes = [P, P]
            u.LoadIconW.restype = P
            h = u.LoadIconW(None, P(32512))  # IDI_APPLICATION
        except Exception:
            h = None
    return h


def _start_tray(icon_path, on_open, on_exit, on_notify_click=None, balloon_icon=None, popup_image=None,
                on_mini=None):
    k32 = ctypes.windll.kernel32
    k32.GetModuleHandleW.argtypes = [P]
    k32.GetModuleHandleW.restype = P
    hinstance = k32.GetModuleHandleW(None)
    nid = NOTIFYICONDATAW()
    _tray["nid"] = nid
    _tray["on_notify_click"] = on_notify_click
    _tray["balloon_ico"] = _load_balloon_icon(balloon_icon)
    _tray["popup_img"] = popup_image or ""
    _tray["on_mini"] = on_mini
    hicon = _load_tray_icon(icon_path)
    taskbar_restart = u.RegisterWindowMessageW("TaskbarCreated")

    def add_icon():
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = _tray["hwnd"]
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_APP_TRAY
        nid.hIcon = hicon
        nid.szTip = "KLEE 夸克下载"
        s.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        _tray["added"] = True

    def dispatch(cmd):
        if cmd == MENU_OPEN:
            on_open()
        elif cmd == MENU_HIDE:
            win_hide()
        elif cmd == MENU_EXIT:
            on_exit()
        elif cmd == MENU_MINI:
            cb = _tray.get("on_mini")
            if callable(cb):
                cb()

    @WNDPROC
    def wndproc(hwnd, msg, wp, lp):
        if msg == WM_APP_TRAY:
            ev = (lp or 0) & 0xFFFF
            if ev == WM_RBUTTONUP:
                pt = wintypes.POINT()
                u.GetCursorPos(ctypes.byref(pt))
                u.SetForegroundWindow(hwnd)
                menu = u.CreatePopupMenu()
                u.AppendMenuW(menu, 0, MENU_OPEN, "打开 KLEE")
                u.AppendMenuW(menu, 0, MENU_MINI, "悬浮小窗")
                u.AppendMenuW(menu, 0, MENU_HIDE, "隐藏窗口")
                u.AppendMenuW(menu, 0, MENU_EXIT, "退出 KLEE")
                cmd = u.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY,
                                       pt.x, pt.y, 0, hwnd, None)
                u.DestroyMenu(menu)
                if cmd:
                    dispatch(cmd)
                return 0
            if ev == NIN_BALLOONUSERCLICK:
                cb = _tray.get("on_notify_click")
                if callable(cb):
                    try:
                        cb()
                    except Exception:
                        pass
                return 0
            if ev in (WM_LBUTTONDBLCLK, WM_LBUTTONUP):
                on_open()
                return 0
            return 0
        if msg == WM_COMMAND:
            dispatch(wp & 0xFFFF)
            return 0
        if msg == taskbar_restart and taskbar_restart:
            add_icon()
            return 0
        if msg == WM_DESTROY:
            if _tray["added"]:
                s.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
                _tray["added"] = False
            return 0
        return u.DefWindowProcW(hwnd, msg, wp, lp)

    @WNDPROC
    def popup_proc(hwnd, msg, wp, lp):
        if msg == WM_APP_DONE:
            try:
                _render_done_popup(hwnd)
            except Exception as e:
                _log("popup render error: %r" % (e,))
            return 0
        if msg == WM_LBUTTONUP:
            u.KillTimer(hwnd, 1)
            u.ShowWindow(hwnd, SW_HIDE)
            cb = _tray.get("on_notify_click")
            if callable(cb):
                try:
                    cb()
                except Exception:
                    pass
            return 0
        if msg in (WM_RBUTTONUP, WM_TIMER):
            u.KillTimer(hwnd, 1)
            u.ShowWindow(hwnd, SW_HIDE)
            return 0
        return u.DefWindowProcW(hwnd, msg, wp, lp)

    wc = WNDCLASSW()
    wc.lpfnWndProc = wndproc
    wc.hInstance = hinstance
    wc.lpszClassName = "KLEETrayClass"
    u.RegisterClassW(ctypes.byref(wc))
    hwnd = u.CreateWindowExW(0, "KLEETrayClass", "KLEE Tray", 0, 0, 0, 0, 0, None, None, hinstance, None)
    _tray["hwnd"] = hwnd
    add_icon()

    # hidden layered popup used for the Klee "download finished" card
    pc = WNDCLASSW()
    pc.lpfnWndProc = popup_proc
    pc.hInstance = hinstance
    pc.lpszClassName = "KLEEPopupClass"
    u.RegisterClassW(ctypes.byref(pc))
    phwnd = u.CreateWindowExW(POPUP_EX, "KLEEPopupClass", "KLEE Done", 0x80000000, 0, 0,
                              POPUP_W, POPUP_H, None, None, hinstance, None)
    _tray["popup"] = phwnd
    _log("popup hwnd=%s" % phwnd)
    _warmup_done_popup()

    msg = wintypes.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        u.DispatchMessageW(ctypes.byref(msg))
    if _tray["added"]:
        s.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
    if hicon:
        u.DestroyIcon(hicon)


def start(icon_path, on_open, on_exit, on_notify_click=None, balloon_icon=None, popup_image=None,
          on_mini=None):
    """Start background threads: frame decoration + system tray + Klee popup."""
    def frame_watcher():
        last = None   # (w, h) of the last applied layout
        last_insets = None
        pending_key = None
        pending_since = 0.0
        saved_key = None
        while True:
            try:
                hwnd = _hwnd()
                if hwnd:
                    strip_caption(hwnd)   # no-op once WS_CAPTION is gone
                    r, c, l, t = _metrics(hwnd)
                    zoomed = bool(u.IsZoomed(hwnd))
                    if hwnd != _state.get("adopted"):
                        _log("adopt hwnd=%s rect=%s" % (hwnd, (r.left, r.top, r.right - r.left, r.bottom - r.top)))
                        _state["adopted"] = hwnd
                        _state["maxed"] = None
                        _state["restore"] = None
                        _state["region_bias"] = 0
                        _state["top_misses"] = 0
                        was_max = _adopt(hwnd)
                        last = None
                        last_insets = _insets(hwnd)
                        pending_key = None
                        time.sleep(0.2)
                        _apply_region(hwnd)
                        if was_max:
                            win_toggle_max()
                            time.sleep(0.15)
                            _apply_region(hwnd)
                            last_insets = _insets(hwnd)
                    elif zoomed and _state.get("maxed") != hwnd:
                        # system maximize (Win+Up / Aero snap / taskbar menu):
                        # undo it and switch to the clipped fake maximize
                        _log("system-maximized detected -> restore + fake max, rect=%s" % ((r.left, r.top, r.right - r.left, r.bottom - r.top),))
                        u.ShowWindow(hwnd, SW_RESTORE)
                        with _lock:
                            _state["maxed"] = None
                        win_toggle_max()
                        last = None
                        last_insets = _insets(hwnd)
                        pending_key = None
                        time.sleep(0.15)
                        _apply_region(hwnd)
                    else:
                        ins = _insets(hwnd)
                        if last_insets is not None and ins != last_insets and not _state.get("dragging"):
                            # Chromium's caption/render-widget geometry settled (or
                            # DPI/OS changed): translate the HWND so the visible page
                            # stays put instead of exposing a click-through strip.
                            _log("insets change %s -> %s at (%d,%d)" % (last_insets, ins, r.left, r.top))
                            u.SetWindowPos(hwnd, None,
                                           r.left + last_insets[0] - ins[0],
                                           r.top + last_insets[1] - ins[1], 0, 0,
                                           SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
                            last_insets = ins
                            _apply_region(hwnd)
                            last = None
                        elif ins != last_insets:
                            last_insets = ins
                        size = (r.right - r.left, r.bottom - r.top)
                        if size != last:
                            _log("size change %s -> %s at (%d,%d)" % (last, size, r.left, r.top))
                            last = size
                            _apply_region(hwnd)
                        verify_and_heal(hwnd)

                    # remember the visible page bounds (debounced ~0.7s), never the
                    # raw HWND rect: caption height can differ across builds/OS.
                    if not u.IsIconic(hwnd) and (r.right - r.left) >= 600 and (r.bottom - r.top) >= 400:
                        maxed_now = _state.get("maxed") == hwnd
                        vis = _visible_rect(hwnd)
                        if maxed_now:
                            restore = tuple(_state.get("restore") or vis)
                            key = (True, restore)
                        else:
                            key = (False, vis)
                            # Do NOT rewrite vis_origin from an externally moved
                            # HWND: that would accept the caption strip as normal.
                            # vis_origin is only set on adopt / user drag.
                        if key != pending_key:
                            pending_key = key
                            pending_since = time.time()
                        elif key != saved_key and (time.time() - pending_since) >= 0.7:
                            saved_key = key
                            if key[0]:
                                _save_win_state({"v": 3, "maxed": True, "rect": list(key[1])})
                            else:
                                _save_win_state({"v": 3, "maxed": False, "rect": list(vis)})
                else:
                    last = None
                    last_insets = None
            except Exception:
                pass
            time.sleep(0.4)

    threading.Thread(target=frame_watcher, daemon=True).start()
    if icon_path and os.path.isfile(icon_path):
        threading.Thread(target=_start_tray,
                         args=(icon_path, on_open, on_exit, on_notify_click, balloon_icon, popup_image, on_mini),
                         daemon=True).start()
