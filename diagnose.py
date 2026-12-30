# -*- coding: utf-8 -*-
"""KLEE privacy-first diagnostic report builder (Python stdlib only).

Design notes:
  * Report structure follows zooba/reportabug (GitHub-Issue-friendly markdown).
  * Field collection follows the allowlist principle of cgh-bugreport: only
    explicitly whitelisted facts enter the report, and every free-text field is
    scrubbed afterwards. Nothing is ever transmitted automatically.
"""
import ctypes
import datetime
import os
import platform
import re
import socket
import time

import log

REPO = "jianxinli212-svg/KLEE"
ISSUE_URL = "https://github.com/" + REPO + "/issues/new"

_SECRET_RULES = [
    (re.compile(r"(?i)\b(stoken|auth_key|fid_token|share_fid_token|token|access_token|"
                r"refresh_token|ctoken|pwd)\s*[:=]\s*[\"']?[A-Za-z0-9_+./=\-]{3,}"),
     r"\1=<REDACTED>"),
    (re.compile(r"(?i)\b(cookie|set-cookie)\s*[:=]\s*[^\r\n;]{5,}"),
     r"\1=<REDACTED>"),
    (re.compile(r"(?i)\b(authorization|bearer)\s+[A-Za-z0-9_+./=\-]{8,}"),
     r"\1 <REDACTED>"),
    (re.compile(r"(?i)\b(password|passwd|secret|api[_-]?key|webhook_url)\s*[:=]\s*\S+"),
     r"\1=<REDACTED>"),
    (re.compile(r"https?://[^\s\"'<>]+"), "<URL_REDACTED>"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "<EMAIL_REDACTED>"),
    (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "<PHONE_REDACTED>"),
    (re.compile(r"(?i)([A-Za-z]:\\Users\\)[^\\\s\"']+"), r"\1<USER>"),
    (re.compile(r"(?i)(/Users/|/home/)[^/\s\"']+"), r"\1<USER>"),
]


def scrub(text, limit=0):
    """Redact credentials, URLs, personal identifiers and user folder paths."""
    s = str(text if text is not None else "")
    s = s.replace("\r", " ").replace("\n", " | ")
    for pat, repl in _SECRET_RULES:
        s = pat.sub(repl, s)
    if limit > 0 and len(s) > limit:
        s = s[:limit] + "…"
    return s


def _window_geometry():
    try:
        import winframe
        return winframe.geometry_info()
    except Exception:
        return ""


def _pet_status(mgr):
    try:
        on = bool((getattr(mgr, "settings", {}) or {}).get("pet_enabled"))
        import pet as petmod
        frames = os.path.isfile(petmod.FRAMES_BIN)
        voice = os.path.isfile(petmod.VOICE_ZIP)
        return "- 桌宠（测试功能）：%s · 帧包 %s · 语音包 %s" % (
            "已开启" if on else "未开启",
            "正常" if frames else "缺失", "正常" if voice else "缺失")
    except Exception:
        return "- 桌宠（测试功能）：不可用"


def _windows_version():
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                           r"SOFTWARE\Microsoft\Windows NT\CurrentVersion")
        out = {}
        for name in ("ProductName", "DisplayVersion", "CurrentBuild"):
            try:
                out[name] = winreg.QueryValueEx(k, name)[0]
            except Exception:
                pass
        winreg.CloseKey(k)
        name = out.get("ProductName", "Windows")
        build = int(out.get("CurrentBuild") or 0)
        # Win11 builds start at 22000; some OEM/Chinese images still report the
        # Windows 10 ProductName string, so derive the real family from build.
        if build >= 22000 and "Windows 11" not in name:
            name = name.replace("Windows 10", "Windows 11")
        return "%s %s (build %s)" % (name, out.get("DisplayVersion", ""),
                                     out.get("CurrentBuild", ""))
    except Exception:
        return platform.platform()


def _dpi_and_screen():
    dpi, scale = 0, "?"
    try:
        u = ctypes.windll.user32
        try:
            dpi = u.GetDpiForSystem()
        except Exception:
            hdc = u.GetDC(0)
            dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
            u.ReleaseDC(0, hdc)
        if dpi:
            scale = "%d%% (%d DPI)" % (round(dpi / 96.0 * 100), dpi)
    except Exception:
        pass
    try:
        u = ctypes.windll.user32
        scr = "%dx%d" % (u.GetSystemMetrics(0), u.GetSystemMetrics(1))
        virt = "%dx%d" % (u.GetSystemMetrics(78), u.GetSystemMetrics(79))
    except Exception:
        scr = virt = "?"
    return scale, scr, virt


def _proxy_flag():
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Internet Settings")
        v = winreg.QueryValueEx(k, "ProxyEnable")[0]
        winreg.CloseKey(k)
        return "启用" if v else "未启用"
    except Exception:
        return "未知"


def _dns_families():
    try:
        infos = socket.getaddrinfo("drive-pc.quark.cn", 443)
        fams = []
        for x in infos:
            tag = "IPv6" if x[0] == socket.AF_INET6 else ("IPv4" if x[0] == socket.AF_INET else str(x[0]))
            if tag not in fams:
                fams.append(tag)
        return ",".join(fams) or "解析失败"
    except Exception as e:
        return "解析失败（%s）" % scrub(e, 60)


def _tail_lines(path, limit):
    if not path or not os.path.isfile(path):
        return []
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 64 * 1024))
            raw = f.read().decode("utf-8", "replace")
        lines = [x for x in raw.splitlines() if x.strip()]
        return lines[-limit:]
    except Exception:
        return []


def _parse_summary(mgr):
    s = getattr(mgr, "last_parse_summary", None) or {}
    if not s:
        return "- 本次运行尚未解析过分享链接"
    lines = [
        "- 网盘：%s · 分享标题：%s" % (s.get("pan", "?"), scrub(s.get("title", ""), 80)),
        "- 文件 %s / 目录 %s · 总大小 %s · 目录截断：%s" % (
            s.get("files", 0), s.get("dirs", 0), s.get("size", 0),
            "是" if s.get("truncated") else "否"),
        "- 修改日期字段：%s / %s 个节点非零%s" % (
            s.get("mtime_nonzero", 0), s.get("mtime_total", 0),
            "（⚠ 全为 0 说明日期列会空白）" if s.get("mtime_total") and not s.get("mtime_nonzero") else ""),
    ]
    for item in (s.get("samples") or [])[:3]:
        lines.append("  · %s | %s B | mtime=%s" % (
            scrub(item.get("name", ""), 60), item.get("size", 0), item.get("mtime", 0)))
    return "\n".join(lines)


def _task_summary(mgr):
    try:
        tasks = list(mgr.tasks.values())
    except Exception:
        return "- 无法读取任务列表"
    counts = {}
    for t in tasks:
        st = getattr(t, "status", "?")
        counts[st] = counts.get(st, 0) + 1
    lines = ["- 任务总数 %d：%s" % (len(tasks), ", ".join("%s=%d" % (k, v) for k, v in sorted(counts.items())))]
    bad = [t for t in tasks if getattr(t, "status", "") == "error"][:3]
    for t in bad:
        lines.append("  · 失败：%s → %s" % (scrub(getattr(t, "name", ""), 60),
                                        scrub(getattr(t, "error", ""), 120)))
    return "\n".join(lines)


def _selftest(mgr):
    if mgr is None:
        return "- 未运行"
    try:
        items = mgr.self_test()
    except Exception as e:
        return "- 自检异常：%s" % scrub(e, 120)
    lines = []
    for it in items:
        ok = it.get("ok")
        mark = "OK" if ok is True else ("FAIL" if ok is False else "SKIP")
        detail = it.get("error") or ("%s ms" % it.get("ms") if it.get("ms") is not None else "")
        lines.append("- [%s] %s %s" % (mark, scrub(it.get("step", ""), 80), scrub(detail, 120)))
    return "\n".join(lines)


_SHARE_LINK_RE = re.compile(
    r"^https?://(?:pan\.quark\.cn|drive\.uc\.cn|fast\.uc\.cn)/s/[0-9a-zA-Z]+(?:\?pwd=[A-Za-z0-9]+)?$")


def safe_share_link(link):
    """Only a bare share URL may be explicitly attached; everything else is rejected."""
    s = str(link or "").strip()
    return s if _SHARE_LINK_RE.match(s) else ""


def collect_report(mgr=None, note="", include_selftest=True, include_link=False, link=""):
    """Build a redacted, GitHub-Issue-ready Markdown diagnostic report."""
    import updater
    scale, scr, virt = _dpi_and_screen()
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    parts = [
        "## KLEE 问题反馈（自动诊断）",
        "",
        "- 时间：%s" % now,
        "- 版本：v%s · Python %s" % (updater.VERSION, platform.python_version()),
        "- 系统：%s" % _windows_version(),
        "- 显示：缩放 %s · 主屏 %s · 虚拟屏 %s" % (scale, scr, virt),
        "- 网络：系统代理 %s · 域名解析 %s（进程内 IPv4 优先补丁已启用）" % (
            _proxy_flag(), _dns_families()),
        _window_geometry() or "- 窗口：不可用",
        _pet_status(mgr),
        "- 自检：%s" % ("随报告运行" if include_selftest else "跳过"),
        "",
        "### 自检结果",
        _selftest(mgr) if include_selftest else "- 跳过",
        "",
        "### 最近一次解析",
        _parse_summary(mgr),
        "",
        "### 任务状态",
        _task_summary(mgr),
    ]
    if note:
        parts += ["", "### 问题描述", scrub(note, 400)]
    if include_link:
        safe = safe_share_link(link)
        parts += ["", "### 用户主动附带的分享链接（未脱敏，发送前请确认）",
                  safe if safe else "- 无有效分享链接（已拒绝附带）"]
    logs = _tail_lines(log.log_path(), 35)
    uilogs = _tail_lines(os.path.join(log.LOG_DIR, "ui-error.log"), 10)
    parts += ["", "### 最近日志（已脱敏）"]
    if logs:
        parts.append("```text")
        parts.extend("  " + scrub(x, 180) for x in logs)
        parts.append("```")
    else:
        parts.append("- 无日志")
    if uilogs:
        parts += ["", "### 界面异常记录", "```text"]
        parts.extend("  " + scrub(x, 180) for x in uilogs)
        parts.append("```")
    parts += [
        "",
        "---",
        "报告已自动隐藏链接、Cookie、Token、密码、邮箱与用户目录；发送前请再扫一眼。",
    ]
    return "\n".join(parts)


def write_ui_error(msg, source="js"):
    """Record a frontend error locally (never uploaded); dedup repeats by counting.

    Rate-limited to one write per 1.5s, and consecutive identical errors become
    `(xN)` on the last line so a JS error loop cannot flood out useful log lines.
    """
    now = time.time()
    if getattr(write_ui_error, "_last", 0) and now - write_ui_error._last < 1.5:
        return False
    write_ui_error._last = now
    try:
        os.makedirs(log.LOG_DIR, exist_ok=True)
        p = os.path.join(log.LOG_DIR, "ui-error.log")
        body = "[%s] %s" % (source, scrub(msg, 300))
        lines = _tail_lines(p, 150)
        if lines:
            m = re.match(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (\[[^\]]+\] .*?)(?: \(x(\d+)\))?$",
                         lines[-1])
            if m and m.group(2) == body:
                lines[-1] = "%s %s (x%d)" % (m.group(1), body, int(m.group(3) or 1) + 1)
                with open(p, "w", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
                return True
        with open(p, "a", encoding="utf-8", errors="replace") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), body))
        if os.path.getsize(p) > 200 * 1024:
            lines = _tail_lines(p, 150)
            with open(p, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        return True
    except Exception:
        return False
