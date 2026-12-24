# -*- coding: utf-8 -*-
"""KLEE launcher: start local server, open a frameless Edge app window.

Usage:
    KLEE.exe / python app.py          # start (or attach to a running instance) and open window
    python app.py --browser           # open in default browser
    python app.py --no-open           # server only
    python app.py --exit-on-close     # exit when the window is closed (default: stay resident)
"""
import json
import os
import socket
import sys
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
import updater  # noqa: E402
import server  # noqa: E402

PREFERRED_PORT = 17890


def is_klee_running(port):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/ping" % port, timeout=1.5) as r:
            j = json.loads(r.read().decode("utf-8", "replace"))
            return bool(j.get("ok")) and j.get("app") == "KLEE"
    except Exception:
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


def main():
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
    updater.cleanup_leftovers()
    use_browser = "--browser" in sys.argv
    no_open = "--no-open" in sys.argv
    exit_on_close = "--exit-on-close" in sys.argv

    # an instance is already running -> just bring up its window
    if is_klee_running(PREFERRED_PORT) and not no_open:
        url = "http://127.0.0.1:%d/" % PREFERRED_PORT
        if use_browser:
            import webbrowser
            webbrowser.open(url)
        else:
            server.open_window(url)
        return

    port = find_port()
    httpd = server.make_server(port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/" % port
    boot = time.time()
    try:
        print("KLEE listening on", url, flush=True)
    except Exception:
        pass

    if no_open:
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
    try:
        httpd.shutdown()
    except Exception:
        pass


if __name__ == "__main__":
    main()
