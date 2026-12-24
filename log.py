# -*- coding: utf-8 -*-
"""KLEE file logger: daily-rotating plain-text logs under %LOCALAPPDATA%\\KLEE\\logs.

Kept deliberately dependency-free and forgiving: logging must never break the
app. Retains the last 7 days; every write opens/closes the file so crashes and
the watchdog still leave a complete trail.
"""
import glob
import os
import sys
import threading
import time
import traceback

try:
    DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA")
                            or os.path.dirname(os.path.abspath(__file__)), "KLEE")
except Exception:
    DATA_DIR = os.getcwd()
LOG_DIR = os.path.join(DATA_DIR, "logs")
KEEP_DAYS = 7

_LOCK = threading.Lock()
_LAST_CLEAN = 0.0
_START_TS = time.time()


def _today():
    return time.strftime("%Y%m%d", time.localtime())


def _prune():
    """Delete logs older than KEEP_DAYS (runs at most once per hour)."""
    global _LAST_CLEAN
    now = time.time()
    if now - _LAST_CLEAN < 3600:
        return
    _LAST_CLEAN = now
    try:
        cutoff = time.time() - KEEP_DAYS * 86400
        for p in glob.glob(os.path.join(LOG_DIR, "klee-*.log")):
            if os.path.getmtime(p) < cutoff:
                os.remove(p)
    except Exception:
        pass


def write(level, tag, msg):
    """Append one line `<time> LEVEL [tag] msg`. Never raises."""
    try:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        line = "%s %s [%s] %s\n" % (ts, level, tag, str(msg).replace("\r", " ").replace("\n", " | ")[:500])
        with _LOCK:
            os.makedirs(LOG_DIR, exist_ok=True)
            with open(os.path.join(LOG_DIR, "klee-%s.log" % _today()),
                      "a", encoding="utf-8", errors="replace") as f:
                f.write(line)
            _prune()
    except Exception:
        pass


def event(tag, msg):
    write("INFO", tag, msg)


def error(tag, msg=None, exc=None):
    detail = ""
    if exc is not None:
        try:
            tb = traceback.extract_tb(exc.__traceback__)
            if tb:
                fn = os.path.basename(tb[-1].filename)
                detail = " (%s:%d %s)" % (fn, tb[-1].lineno, exc.__class__.__name__)
        except Exception:
            pass
    write("ERROR", tag, "%s%s" % (msg or "", detail))


def boot():
    write("INFO", "app", "=== KLEE %s start pid=%s uptime_reset ==="
          % (_version(), os.getpid()))


def _version():
    try:
        import updater
        return updater.VERSION
    except Exception:
        return "?"


def uptime():
    return time.time() - _START_TS


def log_path():
    return os.path.join(LOG_DIR, "klee-%s.log" % _today())


def open_log_folder():
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        if os.name == "nt":
            os.startfile(LOG_DIR)  # noqa: S606
            return True
        sys.stdout.flush()
    except Exception:
        pass
    return False
