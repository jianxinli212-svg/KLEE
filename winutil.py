# -*- coding: utf-8 -*-
"""Native Windows folder picker via SHBrowseForFolderW (ctypes, no third-party deps)."""
import ctypes
import threading
from ctypes import wintypes


class _BROWSEINFOW(ctypes.Structure):
    _fields_ = [
        ("hwndOwner", wintypes.HWND),
        ("pidlRoot", ctypes.c_void_p),
        ("pszDisplayName", wintypes.LPWSTR),
        ("lpszTitle", wintypes.LPCWSTR),
        ("ulFlags", wintypes.UINT),
        ("lpfn", ctypes.c_void_p),
        ("lParam", wintypes.LPARAM),
        ("iImage", ctypes.c_int),
    ]


def _browse(title: str, initial: str):
    shell32 = ctypes.windll.shell32
    ole32 = ctypes.windll.ole32
    user32 = ctypes.windll.user32

    pidl_root = ctypes.c_void_p()
    if initial:
        attrs = wintypes.DWORD()
        try:
            shell32.SHParseDisplayName(ctypes.c_wchar_p(initial), None,
                                       ctypes.byref(pidl_root), 0, ctypes.byref(attrs))
        except Exception:
            pidl_root = ctypes.c_void_p()

    display = ctypes.create_unicode_buffer(1024)
    bi = _BROWSEINFOW()
    bi.hwndOwner = user32.GetForegroundWindow()
    bi.pidlRoot = pidl_root
    bi.pszDisplayName = ctypes.cast(display, wintypes.LPWSTR)
    bi.lpszTitle = title
    # BIF_RETURNONLYFSDIRS | BIF_EDITBOX | BIF_NEWDIALOGSTYLE
    bi.ulFlags = 0x0001 | 0x0010 | 0x0040
    bi.lpfn = None
    bi.lParam = 0
    bi.iImage = 0

    shell32.SHBrowseForFolderW.restype = ctypes.c_void_p
    shell32.SHBrowseForFolderW.argtypes = [ctypes.POINTER(_BROWSEINFOW)]
    pidl = shell32.SHBrowseForFolderW(ctypes.byref(bi))
    if not pidl:
        if pidl_root:
            try:
                ole32.CoTaskMemFree(pidl_root)
            except Exception:
                pass
        return None

    path_buf = ctypes.create_unicode_buffer(1024)
    shell32.SHGetPathFromIDListW.restype = wintypes.BOOL
    shell32.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR]
    ok = shell32.SHGetPathFromIDListW(pidl, path_buf)
    try:
        ole32.CoTaskMemFree(ctypes.c_void_p(pidl))
    except Exception:
        pass
    if pidl_root:
        try:
            ole32.CoTaskMemFree(pidl_root)
        except Exception:
            pass
    return path_buf.value if ok else None


def _run(title, initial, out):
    try:
        ctypes.windll.ole32.CoInitializeEx(None, 0x2)  # STA (BIF_NEWDIALOGSTYLE requires it)
    except Exception:
        pass
    try:
        out["path"] = _browse(title, initial)
    except Exception:
        out["path"] = None


# ------------------------------------------------------------------ modern IFileOpenDialog (Vista+)

class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]


def _guid(s):
    s = s.strip("{}")
    p = s.split("-")
    g = _GUID()
    g.Data1 = int(p[0], 16)
    g.Data2 = int(p[1], 16)
    g.Data3 = int(p[2], 16)
    rest = bytes.fromhex(p[3] + p[4])
    for i in range(8):
        g.Data4[i] = rest[i]
    return g


_CLSID_FileOpenDialog = _guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")
_IID_IFileOpenDialog = _guid("D57C7288-D4AD-4768-BE02-9D969532D960")
_IID_IShellItem = _guid("43826D1E-E718-42EE-BC55-A1E261C37BFE")


def _vt_call(p, idx, restype, argtypes, *args):
    vt = ctypes.cast(ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    fn = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vt[idx])
    return fn(p, *args)


def _modern_browse(title, initial):
    ole32 = ctypes.windll.ole32
    shell32 = ctypes.windll.shell32
    shell32.SHCreateItemFromParsingName.restype = ctypes.c_long
    shell32.SHCreateItemFromParsingName.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p,
                                                    ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
    pdlg = ctypes.c_void_p()
    hr = ole32.CoCreateInstance(ctypes.byref(_CLSID_FileOpenDialog), None, 1,
                                ctypes.byref(_IID_IFileOpenDialog), ctypes.byref(pdlg))
    if hr != 0 or not pdlg.value:
        raise OSError("CoCreateInstance failed hr=%s" % hr)
    try:
        opts = ctypes.c_uint32(0)
        _vt_call(pdlg, 10, ctypes.c_long, [ctypes.POINTER(ctypes.c_uint32)], ctypes.byref(opts))
        FOS_PICKFOLDERS = 0x20
        FOS_FORCEFILESYSTEM = 0x40
        FOS_PATHMUSTEXIST = 0x800
        FOS_NOCHANGEDIR = 0x8
        _vt_call(pdlg, 9, ctypes.c_long, [ctypes.c_uint32],
                 opts.value | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST | FOS_NOCHANGEDIR)
        _vt_call(pdlg, 17, ctypes.c_long, [wintypes.LPCWSTR], title)
        if initial:
            item0 = ctypes.c_void_p()
            if shell32.SHCreateItemFromParsingName(initial, None, ctypes.byref(_IID_IShellItem),
                                                   ctypes.byref(item0)) == 0 and item0.value:
                _vt_call(pdlg, 12, ctypes.c_long, [ctypes.c_void_p], item0)
                _vt_call(item0, 2, ctypes.c_ulong, [])
        hr = _vt_call(pdlg, 3, ctypes.c_long, [wintypes.HWND], None)
        if hr != 0:
            return None
        item = ctypes.c_void_p()
        hr = _vt_call(pdlg, 20, ctypes.c_long, [ctypes.POINTER(ctypes.c_void_p)], ctypes.byref(item))
        if hr != 0 or not item.value:
            return None
        try:
            psz = ctypes.c_wchar_p()
            SIGDN_FILESYSPATH = 0x80058000
            hr = _vt_call(item, 5, ctypes.c_long, [ctypes.c_uint32, ctypes.POINTER(ctypes.c_wchar_p)],
                          SIGDN_FILESYSPATH, ctypes.byref(psz))
            if hr != 0 or not psz.value:
                return None
            path = psz.value
            try:
                ole32.CoTaskMemFree(ctypes.cast(psz, ctypes.c_void_p))
            except Exception:
                pass
            return path
        finally:
            _vt_call(item, 2, ctypes.c_ulong, [])
    finally:
        _vt_call(pdlg, 2, ctypes.c_ulong, [])


def _run_modern(title, initial, out):
    try:
        ctypes.windll.ole32.CoInitializeEx(None, 0x2)  # STA
    except Exception:
        pass
    try:
        out["path"] = _modern_browse(title, initial)
        out["ok"] = True
    except Exception:
        out["ok"] = False
        out["path"] = None


def pick_folder(title: str = "选择下载目录", initial: str = None):
    """Modern folder picker (IFileOpenDialog, shows all drives + address bar).
    Falls back to the legacy SHBrowseForFolderW dialog if the modern one is unavailable."""
    out = {"path": None, "ok": False}
    t = threading.Thread(target=_run_modern, args=(title, initial, out))
    t.start()
    t.join()
    if out.get("ok"):
        return out["path"]
    out2 = {"path": None}
    t2 = threading.Thread(target=_run, args=(title, initial, out2))
    t2.start()
    t2.join()
    return out2["path"]
