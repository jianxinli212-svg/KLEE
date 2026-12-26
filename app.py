# -*- coding: utf-8 -*-
"""KLEE launcher: start local server, open a frameless Edge app window.

Usage:
    KLEE.exe / python app.py          # start (or attach to a running instance) and open window
    python app.py --browser           # open in default browser
    python app.py --no-open           # server only
    python app.py --exit-on-close     # exit when the window is closed (default: stay resident)
"""
import ctypes
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
import log  # noqa: E402
import updater  # noqa: E402
import server  # noqa: E402

PREFERRED_PORT = 17890
PID_PATH = os.path.join(engine.DATA_DIR, "pid")
WATCHDOG_MIN_RUN = 90.0      # a run shorter than this counts as a crash-loop round
WATCHDOG_MAX_STREAK = 3      # stop relaunching after this many consecutive fast crashes
WATCHDOG_CHECK_S = 5.0
RELAUNCH_DELAY = 8.0         # grace before a relaunch attempt
BOOT_GRACE = 30.0            # extraction can take a while while AV scans each DLL
RELAUNCH_COPIES = ("KLEE-relaunch-0.exe", "KLEE-relaunch-1.exe")
# AV/EDR products tend to pin the exact path of an exe whose process just
# crashed (its next launch then dies mid-extraction), so the watchdog relaunches
# from identical COPIES of the exe and alternates between the two.


def sync_relaunch_copies():
    """Keep byte-identical exe copies in DATA_DIR for the watchdog to launch."""
    exe = _exe()
    if not exe:
        return
    try:
        with open(exe, "rb") as f:
            digest = hashlib.md5(f.read()).hexdigest()
        for name in RELAUNCH_COPIES:
            p = os.path.join(engine.DATA_DIR, name)
            try:
                if os.path.getsize(p) == os.path.getsize(exe):
                    with open(p, "rb") as f:
                        if hashlib.md5(f.read()).hexdigest() == digest:
                            continue  # copy already current
            except OSError:
                pass
            shutil.copyfile(exe, p)
            log.event("watchdog", "relaunch copy synced: %s" % name)
    except Exception as e:
        log.error("watchdog", "sync relaunch copies failed", exc=e)


def _exe():
    return os.path.abspath(sys.executable) if getattr(sys, "frozen", False) else ""


def write_pid_file(watchdog_on):
    try:
        os.makedirs(engine.DATA_DIR, exist_ok=True)
        with open(PID_PATH, "w", encoding="ascii") as f:
            json.dump({"pid": os.getpid(), "ts": time.time(),
                       "watchdog": bool(watchdog_on)}, f)
    except Exception:
        pass


def _mark_clean_exit():
    try:
        if os.path.isfile(PID_PATH):
            with open(PID_PATH, "r", encoding="ascii") as f:
                d = json.load(f)
            d["clean"] = True
            with open(PID_PATH, "w", encoding="ascii") as f:
                json.dump(d, f)
    except Exception:
        pass


_MAIN_MUTEX_HANDLE = None


def _main_instance_mutex():
    """Named mutex so two rapid double-clicks cannot boot two KLEE servers
    (the old check-then-bind race gave '双开': two windows, two ports).
    Returns True when we own it, False when another main instance holds it."""
    global _MAIN_MUTEX_HANDLE
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        h = k.CreateMutexW(None, False, "Local\\KLEE_MainInstance_v1")
        err = ctypes.get_last_error()
        if not h:
            return True  # cannot create -> fail open
        if err == 183:  # ERROR_ALREADY_EXISTS
            k.CloseHandle(ctypes.c_void_p(h))
            return False
        _MAIN_MUTEX_HANDLE = h
        return True
    except Exception:
        return True


def _watchdog_mutex():
    """Single-guardian lock: a second --watchdog exits if one is already alive."""
    wp = os.path.join(engine.DATA_DIR, "watchdog.pid")
    k = ctypes.windll.kernel32
    k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k.WaitForSingleObject.restype = ctypes.c_uint32
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    try:
        d = json.load(open(wp, encoding="ascii"))
        h = k.OpenProcess(0x00100000, False, int(d.get("pid") or 0))
        if h:
            alive = k.WaitForSingleObject(h, 0) == 0x00000102
            k.CloseHandle(h)
            if alive:
                return False
    except Exception:
        pass
    try:
        os.makedirs(engine.DATA_DIR, exist_ok=True)
        with open(wp, "w", encoding="ascii") as f:
            json.dump({"pid": os.getpid(), "ts": time.time()}, f)
    except Exception:
        pass
    return True


def _clear_stale_mei():
    """Delete leftover PyInstaller onefile temp dirs older than 2 minutes (their
    owner is long dead; in-flight extractions have fresh mtimes and must be
    left alone). Without this the relaunched bootloader's stale-_MEI cleanup
    can fail and pop a modal 'Warning' box that blocks the new instance."""
    import glob as _glob
    import shutil
    now = time.time()
    for m in _glob.glob(os.path.join(os.environ.get("TEMP") or os.environ.get("TMP") or "", "_MEI*")):
        try:
            if now - os.path.getmtime(m) > 120:
                shutil.rmtree(m, ignore_errors=True)
        except Exception:
            pass


def _dismiss_bootloader_warnings():
    """Close the modal 'Warning' dialogs the onefile bootloader pops when it
    cannot clean stale _MEI temp dirs - a dismissed dialog lets the blocked
    instance continue starting normally."""
    u = ctypes.windll.user32
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _):
        try:
            if u.IsWindowVisible(hwnd):
                cls = ctypes.create_unicode_buffer(64)
                u.GetClassNameW(hwnd, cls, 64)
                if cls.value == "#32770":
                    t = ctypes.create_unicode_buffer(64)
                    u.GetWindowTextW(hwnd, t, 64)
                    if t.value == "Warning":
                        u.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        except Exception:
            pass
        return True

    u.EnumWindows(CB(cb), None)


def _any_klee_alive():
    """True if any local KLEE instance answers (the relaunched copy may have
    attached to an existing instance instead of starting its own service)."""
    import urllib.request as _u
    for p in range(PREFERRED_PORT, PREFERRED_PORT + 6):
        try:
            with _u.urlopen("http://127.0.0.1:%d/api/ping" % p, timeout=1.0) as r:
                if json.loads(r.read().decode("utf-8", "replace")).get("app") == "KLEE":
                    return True
        except Exception:
            continue
    return False


def run_watchdog():
    """Sibling process entry: relaunch KLEE.exe after a crash, with a 3-round
    circuit breaker against infinite crash loops. Normal exits (tray quit /
    update restart) are detected via the `clean` flag or a fresh PID file."""
    k = ctypes.windll.kernel32
    k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k.WaitForSingleObject.restype = ctypes.c_uint32
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    streak = 0
    last = (0, 0.0)  # (pid, ts) already relaunched for; avoid relaunch loops
    while True:
        time.sleep(WATCHDOG_CHECK_S)
        try:
            with open(PID_PATH, "r", encoding="ascii") as f:
                d = json.load(f)
        except Exception:
            continue  # no pid file yet; KLEE will write one on start
        if not d.get("watchdog"):
            return  # user disabled the watchdog -> exit quietly
        pid, ts = int(d.get("pid") or 0), float(d.get("ts") or 0)
        if not pid:
            continue
        if (pid, ts) == last and time.time() - ts > WATCHDOG_MIN_RUN * 2:
            return  # already relaunched for this dead instance once; new boot must rewrite pid
        h = k.OpenProcess(0x00100000, False, pid)
        if h:
            # a valid handle does NOT mean alive: dying processes stay openable
            # until all handles close. WAIT_TIMEOUT == still running.
            alive = k.WaitForSingleObject(h, 0) == 0x00000102  # WAIT_TIMEOUT
            k.CloseHandle(h)
            if alive:
                streak = 0  # main process healthy -> reset the crash counter
                continue
        # main process gone
        if d.get("clean"):
            return  # normal exit (user quit) -> watchdog exits too
        if (pid, ts) == last:
            # already relaunched for this dead instance and it never wrote its
            # pid: a bootloader Warning dialog may be blocking it -> dismiss
            _dismiss_bootloader_warnings()
            streak += 1
            log.error("watchdog", "relaunched instance did not come up, streak %d/%d"
                      % (streak, WATCHDOG_MAX_STREAK))
            if streak >= WATCHDOG_MAX_STREAK:
                log.error("watchdog", "crash-loop circuit breaker tripped, giving up")
                return
        elif time.time() - ts < WATCHDOG_MIN_RUN:
            streak = 0
            log.error("watchdog", "crash detected (run <%.0fs) -> waiting %.0fs "
                      "for the post-crash scan window" % (WATCHDOG_MIN_RUN, RELAUNCH_DELAY))
        else:
            streak = 0
            log.event("watchdog", "main process exited after a long run -> relaunching")
        last = (pid, ts)
        # wait out the post-crash AV/EDR scan window before spawning anything
        time.sleep(RELAUNCH_DELAY)
        # if a fresh instance already took over (update restart rewrites the pid
        # file), follow it instead of spawning a duplicate
        try:
            with open(PID_PATH, "r", encoding="ascii") as f:
                d2 = json.load(f)
            if int(d2.get("pid") or 0) != pid:
                continue  # a new instance is up; keep watching it
        except Exception:
            pass  # pid file unreadable/absent -> nobody took over
        exe = _exe()
        if exe:
            _dismiss_bootloader_warnings()
            _clear_stale_mei()
            # alternate between the two copies so a path pinned by the AV
            # scanner is never reused on consecutive attempts
            copy = os.path.join(engine.DATA_DIR,
                                RELAUNCH_COPIES[(streak + 1) % len(RELAUNCH_COPIES)])
            target = copy if os.path.isfile(copy) else exe
            log.event("watchdog", "relaunching KLEE from %s"
                      % ("alternate copy" if target == copy else "main exe"))
            try:
                errlog = open(os.path.join(engine.DATA_DIR, "watchdog-relaunch.log"),
                              "ab")
                # CREATE_BREAKAWAY_FROM_JOB: if we happen to live inside a job
                # object (sandbox / suite managers), the relaunched instance must
                # not inherit its limits or it dies mid-extraction. Harmless when
                # no job allows breakaway (falls back to plain spawn).
                flags = 0x00000008 | 0x00000200 | 0x01000000
                try:
                    subprocess.Popen([target, "--no-open"], cwd=os.path.dirname(exe),
                                     stdin=subprocess.DEVNULL, stdout=errlog, stderr=subprocess.STDOUT,
                                     creationflags=flags, close_fds=True)
                except OSError:
                    subprocess.Popen([target, "--no-open"], cwd=os.path.dirname(exe),
                                     stdin=subprocess.DEVNULL, stdout=errlog, stderr=subprocess.STDOUT,
                                     creationflags=0x00000008 | 0x00000200, close_fds=True)
                errlog.close()
            except Exception as e:
                log.error("watchdog", "relaunch failed", exc=e)
            time.sleep(BOOT_GRACE)  # boot grace: let it rewrite the pid file
            # success = a KLEE service is answering (the copy may have attached
            # to an already-running instance via single-instance detection) or
            # the pid file was rewritten by a fresh boot
            try:
                with open(PID_PATH, "r", encoding="ascii") as f:
                    fresh = int(json.load(f).get("pid") or 0) != pid
            except Exception:
                fresh = False
            if fresh or _any_klee_alive():
                log.event("watchdog", "relaunched KLEE is up")
                streak = 0
                continue
            log.event("watchdog", "relaunched instance still not answering")


def _watchdog_enabled():
    """Read the persisted setting without booting the whole Manager."""
    try:
        with open(engine.SETTINGS_PATH, "r", encoding="utf-8") as f:
            return bool(json.load(f).get("watchdog", True))
    except Exception:
        return True  # default on


def is_klee_running(port):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/ping" % port, timeout=1.5) as r:
            j = json.loads(r.read().decode("utf-8", "replace"))
            return bool(j.get("ok")) and j.get("app") == "KLEE"
    except Exception:
        return False


def _focus_running_window(port, url):
    """A second launch must bring the EXISTING window to the front, not open
    another Edge window (that's the "双开" bug).  Only fall back to opening a
    new window when the running instance has no window at all."""
    try:
        req = urllib.request.Request("http://127.0.0.1:%d/api/win/show" % port, data=b"{}",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            j = json.loads(r.read().decode("utf-8", "replace"))
            if j.get("ok"):
                return True
    except Exception:
        pass
    server.open_window(url)
    return False


def find_port(prefer=PREFERRED_PORT, tries=40):
    for p in range(prefer, prefer + tries):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", p))
            return p
        except OSError:
            continue
        finally:
            s.close()
    raise RuntimeError("no free port")


def write_port(port):
    try:
        os.makedirs(engine.DATA_DIR, exist_ok=True)
        with open(os.path.join(engine.DATA_DIR, "port"), "w", encoding="ascii") as f:
            f.write(str(port))
    except Exception:
        pass


def _extract_klee_protocol(arg):
    """Extract the shared text from a klee://send?text=... protocol invocation."""
    try:
        u = urllib.parse.urlsplit(arg)
        qs = urllib.parse.parse_qs(u.query or "", keep_blank_values=True)
        t = (qs.get("text") or qs.get("url") or [""])[0]
        if t.strip():
            return t.strip()
    except Exception:
        pass
    try:
        tail = arg[len("klee://"):]
        tail = re.sub(r"^(send|open)?/?\?text=", "", tail, flags=re.I)
        return urllib.parse.unquote(tail).strip()
    except Exception:
        return ""


def submit_cli_links(port):
    """Forward share links passed via CLI, Windows context menu, or klee:// protocol."""
    links = []
    for a in sys.argv[1:]:
        if a.lower().startswith("klee://"):
            t = _extract_klee_protocol(a)
            if t:
                links.append(t)
        elif any(h in a for h in ("pan.quark.cn/s/", "drive.uc.cn/s/", "fast.uc.cn/s/")) or a.lower().endswith(".txt"):
            if a.lower().endswith(".txt") and os.path.isfile(a):
                try:
                    links.append(open(a, encoding="utf-8", errors="replace").read())
                except Exception:
                    pass
            else:
                links.append(a)
    if not links:
        return False
    data = json.dumps({"text": "\n".join(links)}).encode("utf-8")
    try:
        req = urllib.request.Request("http://127.0.0.1:%d/api/quick" % port, data=data,
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5).read()
        return True
    except Exception:
        return False


def _enable_dpi_awareness():
    """Per-monitor DPI awareness for this process.

    Without it Windows *virtualizes* every coordinate this process sees or
    sends (GetWindowRect / GetClientRect / SetWindowRgn are all scaled by the
    display scale factor).  On a 125% / 150% scaled display that makes the
    window region cover only 1/1.25 = 80% of the real window: the page renders
    in the top-left corner and the rest of the window shows Chromium's dark
    background ("有部分看不到 / 内容变小").  Edge itself is per-monitor DPI
    aware, so we must be too.
    """
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return True   # PER_MONITOR_AWARE_V2
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # PROCESS_PER_MONITOR_DPI_AWARE
        return True
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
        return True
    except Exception:
        return False


def main():
    _enable_dpi_awareness()
    threading.stack_size(256 * 1024)
    # detached sibling launched by the updater: swap the binary after the parent exits
    if "--apply-update" in sys.argv:
        i = sys.argv.index("--apply-update")
        state = sys.argv[i + 1] if i + 1 < len(sys.argv) else updater.STATE_PATH
        try:
            code = updater.apply_update(state)
        except Exception:
            code = 3
        os._exit(code)
    # detached sibling launched by ourselves on the previous boot: crash guardian
    if "--watchdog" in sys.argv:
        if not _watchdog_mutex():
            return  # another guardian is already watching
        log.boot()
        try:
            run_watchdog()
        except Exception as e:
            log.error("watchdog", "watchdog died", exc=e)
        return
    # diagnostics: spawn a target exe and report survival (root-cause helper)
    if "--spawn-test" in sys.argv:
        i = sys.argv.index("--spawn-test")
        target = sys.argv[i + 1] if i + 1 < len(sys.argv) else _exe()
        out = os.path.join(engine.DATA_DIR, "spawn-test.log")
        with open(out, "a", encoding="utf-8") as f:
            try:
                env = dict(os.environ)
                p = subprocess.Popen([target, "--no-open"], cwd=os.path.dirname(target),
                                     stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                                     creationflags=0x00000008 | 0x00000200, close_fds=True,
                                     env=env)
                time.sleep(6)
                k = ctypes.windll.kernel32
                k.OpenProcess.restype = ctypes.c_void_p
                k.WaitForSingleObject.restype = ctypes.c_uint32
                h = k.OpenProcess(0x00100000, False, p.pid)
                alive = h and k.WaitForSingleObject(h, 0) == 0x00000102
                if h:
                    k.CloseHandle(h)
                print("target=%s pid=%d alive=%s" % (os.path.basename(target), p.pid, alive), file=f)
            except Exception:
                import traceback
                traceback.print_exc(file=f)
        return
    updater.cleanup_leftovers()
    log.boot()
    use_browser = "--browser" in sys.argv
    no_open = "--no-open" in sys.argv
    exit_on_close = "--exit-on-close" in sys.argv

    # an instance is already running -> focus its existing window (never open a second one)
    if not no_open and not _main_instance_mutex():
        # another main instance is starting (or already up): wait for its API, then focus it
        for _ in range(60):
            if is_klee_running(PREFERRED_PORT):
                break
            time.sleep(0.25)
        if is_klee_running(PREFERRED_PORT):
            write_port(PREFERRED_PORT)
            sent = submit_cli_links(PREFERRED_PORT)
            url = "http://127.0.0.1:%d/" % PREFERRED_PORT
            if not sent:
                if use_browser:
                    import webbrowser
                    webbrowser.open(url)
                else:
                    _focus_running_window(PREFERRED_PORT, url)
        return

    if is_klee_running(PREFERRED_PORT) and not no_open:
        write_port(PREFERRED_PORT)
        sent = submit_cli_links(PREFERRED_PORT)
        url = "http://127.0.0.1:%d/" % PREFERRED_PORT
        if not sent:
            if use_browser:
                import webbrowser
                webbrowser.open(url)
            else:
                _focus_running_window(PREFERRED_PORT, url)
        return

    port = find_port()
    write_port(port)
    watchdog_on = _watchdog_enabled()
    write_pid_file(watchdog_on)
    if watchdog_on and _exe():
        threading.Thread(target=sync_relaunch_copies, daemon=True).start()
        try:
            subprocess.Popen([_exe(), "--watchdog"], cwd=os.path.dirname(_exe()),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL,
                             creationflags=0x00000008 | 0x00000200, close_fds=True)
            log.event("watchdog", "guardian spawned")
        except Exception as e:
            log.error("watchdog", "spawn failed", exc=e)
    try:
        engine.ensure_url_protocol(True)
    except Exception:
        pass
    httpd = server.make_server(port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    cli_sent = submit_cli_links(port)
    url = "http://127.0.0.1:%d/" % port
    boot = time.time()
    try:
        print("KLEE listening on", url, flush=True)
    except Exception:
        pass

    if no_open or cli_sent:
        # /api/quick already raised or opened the right window for the forwarded link
        pass
    elif use_browser:
        import webbrowser
        webbrowser.open(url)
    else:
        server.open_window(url)

    # stay resident by default so the browser extension can always reach the local API
    try:
        while True:
            time.sleep(2)
            if exit_on_close and time.time() - boot > 30 and time.time() - server.MGR.last_seen > 25:
                break
    except KeyboardInterrupt:
        pass
    _mark_clean_exit()
    log.event("app", "clean exit after %.0fs" % (time.time() - boot))
    try:
        httpd.shutdown()
    except Exception:
        pass


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException as e:
        try:
            import traceback
            log.error("app", "fatal: %r" % e)
            with open(os.path.join(engine.DATA_DIR, "fatal.log"), "ab") as f:
                f.write(("---- %s ----\n" % time.strftime("%Y-%m-%d %H:%M:%S")).encode("utf-8"))
                traceback.print_exc(file=f)
        except Exception:
            pass
        raise
