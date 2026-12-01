# Resona — made by aeliok · © aeliok, all rights reserved.
"""The Debug report: collects errors and warnings and builds the text the user can send."""
import collections
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
import textwrap
import threading
import time
import traceback
from rs_core import APP, HOME, IS_WIN, NO_WINDOW, TITLE, VERSION, find_tool


# ───────────────────────────── debug collector ─────────────────────────────
# Whatever goes wrong is remembered here so that the Debug button can hand over ONE report: uncaught errors of every
# thread, errors of the page, failed downloads and accounts, yt-dlp warnings. Nothing leaves the computer by itself.
DBG_DIR = os.path.join(HOME, "debug")
DBG_KEEP = 15                      # report files kept in the Debug folder
_dbg = collections.deque(maxlen=150)
_dbg_lock = threading.Lock()
_dbg_hook = None                   # set by Api: called (throttled) with the number of errors when something is noted
_dbg_timer = None
_dbg_flood = collections.deque(maxlen=60)
_dbg_on = False
_T0 = time.time()


def set_dbg_hook(fn):
    global _dbg_hook
    _dbg_hook = fn


def dbg_clear():
    with _dbg_lock:
        _dbg.clear()


def dbg_count():
    """How many errors (warnings do not count) were captured and not cleared."""
    with _dbg_lock:
        return sum(1 for e in _dbg if e["lv"] == "error")


def note_error(src, msg, tb="", level="error"):
    """Remembers one problem for the Debug report; identical neighbours are folded into one with a counter."""
    global _dbg_timer
    try:
        msg, tb = str(msg).strip()[:1500], str(tb).strip()[-5000:]
        now = time.time()
        with _dbg_lock:
            if _dbg and _dbg[-1]["src"] == src and _dbg[-1]["msg"] == msg:
                _dbg[-1]["n"] += 1
                _dbg[-1]["t2"] = now
            else:
                _dbg.append({"t": now, "t2": now, "src": str(src)[:200], "msg": msg, "tb": tb, "n": 1, "lv": level})
        if _dbg_hook is not None and level == "error" and _dbg_timer is None:
            def fire():
                global _dbg_timer
                _dbg_timer = None
                try:
                    _dbg_hook(dbg_count())
                except Exception:
                    pass
            _dbg_timer = threading.Timer(0.5, fire)
            _dbg_timer.daemon = True
            _dbg_timer.start()
    except Exception:
        pass


def note_page_error(src, msg, stack="", level="error"):
    """An error of the page (main window or mini player). A flood of them (a loop) is dropped. Returns the count."""
    now = time.time()
    _dbg_flood.append(now)
    if len(_dbg_flood) == _dbg_flood.maxlen and now - _dbg_flood[0] < 2:
        return dbg_count()
    note_error("page · " + str(src)[:60], msg, stack, "warn" if level == "warn" else "error")
    return dbg_count()


def note_exc(src, e, level="error"):
    """note_error for an exception object (with its traceback)."""
    try:
        tb = "".join(traceback.format_exception(type(e), e, e.__traceback__))
    except Exception:
        tb = ""
    note_error(src, f"{type(e).__name__}: {e}", tb, level)


class _DbgLogHandler(logging.Handler):
    """Warnings and errors of the libraries (pywebview reports every failed call of the page here)."""

    def emit(self, r):
        try:
            msg, tb = r.getMessage(), ""
            if r.exc_info and r.exc_info[1] is not None:
                tb = "".join(traceback.format_exception(*r.exc_info))
            elif "Traceback (most recent call last)" in msg:
                tb, msg = msg, [x for x in msg.strip().splitlines() if x.strip()][-1]
            note_error("log · " + r.name, msg, tb, "error" if r.levelno >= logging.ERROR else "warn")
        except Exception:
            pass


def install_diagnostics():
    """Once, at start: uncaught exceptions of every thread and library errors end up in the collector."""
    global _dbg_on
    if _dbg_on:
        return
    _dbg_on = True
    prev = sys.excepthook

    def on_exc(tp, ex, tb):
        if not issubclass(tp, KeyboardInterrupt):
            note_error("uncaught", f"{tp.__name__}: {ex}", "".join(traceback.format_exception(tp, ex, tb)))
        try:
            prev(tp, ex, tb)
        except Exception:
            pass
    sys.excepthook = on_exc
    prev_t = threading.excepthook

    def on_thread(a):
        if a.exc_type is not SystemExit:
            name = getattr(a.thread, "name", "?")
            note_error("thread " + str(name), f"{a.exc_type.__name__}: {a.exc_value}",
                       "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))
        try:
            prev_t(a)
        except Exception:
            pass
    threading.excepthook = on_thread
    prev_u = sys.unraisablehook

    def on_unraisable(u):
        note_error("unraisable", f"{getattr(u.exc_type, '__name__', '?')}: {u.exc_value}  ({u.err_msg or ''})".strip(),
                   "".join(traceback.format_exception(u.exc_type, u.exc_value, u.exc_traceback)) if u.exc_type else "",
                   "warn")
        try:
            prev_u(u)
        except Exception:
            pass
    sys.unraisablehook = on_unraisable
    root = logging.getLogger()
    if sys.stderr is not None and not root.handlers:
        root.addHandler(logging.lastResort)      # keeps the console output that Python gives when nothing is set up
    root.addHandler(_DbgLogHandler(logging.WARNING))


# --- what must never be in a report ---
_RED = None


def dbg_redact(text):
    """Removes what must not be shared: passwords, tokens, cookies, e-mail addresses and the Windows user name."""
    global _RED
    if _RED is None:
        rules = []
        homes = {os.path.expanduser("~"), os.environ.get("USERPROFILE", "")}
        for h in sorted((h for h in homes if h and len(h) > 3), key=len, reverse=True):
            for v in sorted({h, h.replace("\\", "/"), h.replace("/", "\\")}, key=len, reverse=True):
                rules.append((re.compile(re.escape(v) + r"(?=$|[\\/\s\"'])", re.I), "~"))
        user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
        if len(user) >= 3:
            rules.append((re.compile(r"(?<![A-Za-z0-9_])" + re.escape(user) + r"(?![A-Za-z0-9_])", re.I), "<user>"))
        rules += [
            (re.compile(r"(?im)^([ \t]*(?:authorization|proxy-authorization|cookie|set-cookie|x-[\w-]*(?:token|key|auth)[\w-]*))[ \t]*:.*$"),
             r"\1: [hidden]"),
            (re.compile(r"(?i)\b(Bearer|Basic|OAuth)[ \t]+[A-Za-z0-9._~+/=\-]{6,}"), r"\1 [hidden]"),
            (re.compile(r"(?i)\b(https?://)[^/\s:@]+:[^/\s@]+@"), r"\1[hidden]@"),
            (re.compile(r"(?i)([?&](?:sig|lsig|signature|sign|key|token|auth|authkey|oauth_token|access_token|code|state|"
                        r"client_id|client_secret)=)[^&\s\"']+"), r"\1[hidden]"),
            (re.compile(r"""(?ix)(["']?[\w.\-]*(?:passw(?:or)?d|passwd|pwd)[\w.\-]*["']?[ \t]*[=:][ \t]*["']?)[^\s"'&;,}\]]+"""),
             r"\1[hidden]"),
            (re.compile(r"""(?ix)(["']?[\w.\-]*(?:token|secret|api[_-]?key|signature|sapisid|psid|ssid|hsid|sidcc|login_info|
                        visitor_?data|authkey|session[_-]?id|cookie)[\w.\-]*["']?[ \t]*[=:][ \t]*["']?)[^\s"'&;,}\]]{10,}"""),
             r"\1[hidden]"),
            (re.compile(r"(?i)(?<![\w-])((?:__Secure-\w+|SID|APISID|SAPISID|NID|SIDCC)[ \t]*=[ \t]*)[^\s;&]+"), r"\1[hidden]"),
            (re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+"), "[email]"),
            (re.compile(r"(?<![A-Za-z0-9_\-])[A-Za-z0-9_\-]{40,}(?![A-Za-z0-9_\-])"), "[long-id]"),
        ]
        _RED = rules
    for rx, rep in _RED:
        text = rx.sub(rep, text)
    return text


def copy_to_clipboard(text):
    """Puts text on the Windows clipboard (Unicode). False when that is not possible: the page then tries by itself."""
    if not IS_WIN:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        u32, k32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        u32.OpenClipboard.argtypes, u32.OpenClipboard.restype = [wintypes.HWND], wintypes.BOOL
        u32.SetClipboardData.argtypes, u32.SetClipboardData.restype = [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE
        u32.EmptyClipboard.restype = wintypes.BOOL
        u32.CloseClipboard.restype = wintypes.BOOL
        k32.GlobalAlloc.argtypes, k32.GlobalAlloc.restype = [wintypes.UINT, ctypes.c_size_t], wintypes.HGLOBAL
        k32.GlobalLock.argtypes, k32.GlobalLock.restype = [wintypes.HGLOBAL], wintypes.LPVOID
        k32.GlobalUnlock.argtypes, k32.GlobalFree.argtypes = [wintypes.HGLOBAL], [wintypes.HGLOBAL]
        data = (text.replace("\r\n", "\n").replace("\n", "\r\n") + "\0").encode("utf-16-le")
        for _ in range(20):                      # another program may hold the clipboard for a moment
            if u32.OpenClipboard(None):
                break
            time.sleep(0.05)
        else:
            return False
        try:
            u32.EmptyClipboard()
            h = k32.GlobalAlloc(0x0002, len(data))          # GMEM_MOVEABLE
            if not h:
                return False
            p = k32.GlobalLock(h)
            if not p:
                k32.GlobalFree(h)
                return False
            ctypes.memmove(p, data, len(data))
            k32.GlobalUnlock(h)
            if not u32.SetClipboardData(13, h):             # CF_UNICODETEXT; the system owns h after success
                k32.GlobalFree(h)
                return False
            return True
        finally:
            u32.CloseClipboard()
    except Exception as e:
        note_exc("clipboard", e, "warn")
        return False


def _tail(path, n, maxb=80000):
    """Last n lines of a text file ('' when it does not exist)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - maxb))
            lines = f.read().decode("utf-8", "replace").splitlines()
        return "\n".join(lines[-n:])
    except OSError:
        return ""


def _cmd_line(cmd, timeout=6):
    """First line printed by a command, for the versions of ffmpeg and deno."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW,
                           stdin=subprocess.DEVNULL, errors="replace")
        out = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()
        return out[0][:140] if out else f"exit {r.returncode}"
    except Exception as e:
        return f"not available ({type(e).__name__})"


def _webview2_version():
    if not IS_WIN:
        return "n/a"
    try:
        import winreg
        key = r"Microsoft\EdgeUpdate\Clients" + "\\" + "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
        for hive, path in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node" + "\\" + key),
                           (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE" + "\\" + key),
                           (winreg.HKEY_CURRENT_USER, "Software" + "\\" + key)):
            try:
                with winreg.OpenKey(hive, path) as k:
                    return str(winreg.QueryValueEx(k, "pv")[0])
            except OSError:
                continue
    except Exception:
        pass
    return "not found"


def _pkg_version(name):
    try:
        from importlib import metadata
        return metadata.version(name)
    except Exception:
        return "missing"


def _short_path(p):
    """'D:\\Music\\Mario\\Rock' -> 'D:\\…\\Rock': enough to tell the drive and the kind of place."""
    p = str(p or "")
    parts = [x for x in re.split(r"[\\/]+", p) if x]
    if len(parts) <= 2:
        return p
    drive = parts[0] if re.match(r"^[A-Za-z]:$", parts[0]) else ""
    return (drive + "\\…\\" if drive else "…/") + parts[-1]


def _gb(n):
    return f"{n / 1073741824:.1f} GB"


def _free(path):
    try:
        while path and not os.path.exists(path):
            nxt = os.path.dirname(path)
            if nxt == path:
                break
            path = nxt
        return _gb(shutil.disk_usage(path).free) + " free"
    except Exception:
        return "?"


def _span(sec):
    sec = int(max(0, sec))
    return f"{sec // 3600}h {sec % 3600 // 60}m" if sec >= 3600 else f"{sec // 60}m {sec % 60}s"


def dbg_build(api, ui):
    """The text of the Debug report. Every part is guarded: a part that fails must never hide the others."""
    ui = ui if isinstance(ui, dict) else {}
    now = time.time()
    out = ["RESONA DEBUG REPORT",
           f"Resona {VERSION} · {time.strftime('%Y-%m-%d %H:%M:%S')} · running for {_span(now - _T0)}",
           "Passwords, tokens, cookies, e-mail addresses and your Windows user name are removed from this text."]

    def block(title, fn):
        try:
            body = fn()
        except Exception as e:                      # noqa: BLE001
            body = f"(this part could not be collected: {type(e).__name__}: {e})"
        if body:
            out.append(f"\n===== {title} =====\n{body}")

    def at(t):
        return time.strftime("%H:%M:%S", time.localtime(t))

    def errors():
        with _dbg_lock:
            items = [dict(e) for e in _dbg]
        for x in ui.get("late") or []:              # page errors that could not reach Python when they happened
            if isinstance(x, dict):
                items.append({"t": float(x.get("t", now * 1000)) / 1000, "src": "page (late) · " + str(x.get("src", ""))[:60],
                              "msg": str(x.get("msg", ""))[:1500], "tb": str(x.get("stack", ""))[-3000:],
                              "n": int(x.get("n", 1) or 1), "lv": "error"})
        items.sort(key=lambda e: e["t"])
        if not items:
            return "Nothing went wrong since Resona started."
        ne = sum(1 for e in items if e["lv"] == "error")
        lines = [f"{ne} error(s) and {len(items) - ne} warning(s) captured, newest last."]
        for e in items[-60:]:
            lines.append(f"\n[{at(e['t'])}] {e['lv'].upper():5} {e['src']}" + (f"   x{e['n']}" if e["n"] > 1 else ""))
            lines.append(textwrap.indent(e["msg"], "    "))
            if e["tb"] and e["tb"] != e["msg"]:
                lines.append(textwrap.indent(e["tb"][-2400:], "        "))
        return "\n".join(lines)

    def page():
        lines = []
        if ui.get("w"):
            lines.append(f"Window {ui.get('w')}x{ui.get('h')} · scale {ui.get('dpr')} · page: {ui.get('tab', '?')} · "
                         f"theme: {ui.get('theme', '?')} · playing: {'yes' if ui.get('playing') else 'no'} · "
                         f"queue: {ui.get('qlen', 0)} track(s)")
        if ui.get("ua"):
            lines.append("WebView: " + str(ui["ua"])[:220])
        acts = [a for a in (ui.get("acts") or []) if isinstance(a, (list, tuple)) and len(a) >= 4][-40:]
        if acts:
            lines.append("\nLast actions of the page (oldest first):")
            for a in acts:
                lines.append(f"  {abs(int(a[0])):>5}s ago  {str(a[1])[:40]:<22} {int(a[2]):>5} ms  {'ok' if a[3] else 'FAILED'}")
        rows = [r for r in (ui.get("queue") or []) if isinstance(r, dict)][-15:]
        if rows:
            lines.append("\nDownload list as the page shows it:")
            for r in rows:
                lines.append(f"  [{str(r.get('s', ''))[:60]}]  {str(r.get('t', ''))[:110]}")
        return "\n".join(lines)

    def system():
        lines = []
        wv = getattr(sys, "getwindowsversion", None)
        if wv:
            w = wv()
            lines.append(f"Windows {w.major}.{w.minor} build {w.build}" + (" (Windows 11)" if w.build >= 22000 else "") +
                         f" · {platform.machine()}")
        else:
            lines.append(platform.platform())
        lines.append(f"Python {platform.python_version()} ({platform.architecture()[0]}) · "
                     f"{'packaged' if getattr(sys, 'frozen', False) else 'from source'} · {os.path.basename(sys.executable)}")
        lines.append(f"Resona folder: {HOME} ({_free(HOME)})")
        folder = api._prefs.get("folder", "")
        lines.append(f"Download folder: {_short_path(folder)} · exists: {'yes' if os.path.isdir(folder) else 'no'} · {_free(folder)}")
        lines.append("WebView2 runtime: " + _webview2_version())
        ff, dn = find_tool("ffmpeg"), find_tool("deno")
        lines.append("FFmpeg: " + (_cmd_line([ff, "-version"]) if ff else "NOT FOUND"))
        lines.append("Deno: " + (_cmd_line([dn, "--version"]) if dn else "NOT FOUND"))
        eng = getattr(getattr(api._yt, "version", None), "__version__", "?") if api._yt else "not loaded"
        lines.append(f"yt-dlp: {eng} · yt-dlp-ejs {_pkg_version('yt-dlp-ejs')} · pywebview {_pkg_version('pywebview')} · "
                     f"pythonnet {_pkg_version('pythonnet')}")
        lines.append(f"mutagen {_pkg_version('mutagen')} · Pillow {_pkg_version('pillow')} · "
                     f"ytmusicapi {_pkg_version('ytmusicapi')} · pystray {_pkg_version('pystray')}")
        return "\n".join(lines)

    def state():
        p = {k: v for k, v in api._prefs.items() if k != "favs"}
        lines = []
        simple = sorted(k for k in p if k not in ("folder", "music_dirs", "mini_rect"))
        lines.append("Settings: " + " · ".join(f"{k}={p[k]}" for k in simple))
        dirs = p.get("music_dirs") or []
        lines.append(f"Music folders: {len(dirs)}" + "".join(
            f"\n   {_short_path(d)}  ({'ok' if os.path.isdir(d) else 'MISSING'})" for d in dirs[:8]))
        lines.append(f"Favourites: {len(api._prefs.get('favs') or [])}"
                     f" · Downloaded list: {len(api._dls)}")
        acc = []
        if api._hub is not None:
            for s in api._hub.statuses():
                acc.append(f"{s.get('id')}: " + ("connected" + (" (session expired)" if s.get("expired") else "")
                                                  if s.get("connected") else "not connected") +
                           (" · own app" if s.get("own") else ""))
        lines.append("Accounts: " + (" | ".join(acc) if acc else ("not available" if api._hub is None else "none")))
        try:
            if api._hub is not None:
                for sid in ("ytmusic",):
                    cf = api._hub.provider(sid).cfg() or {}
                    names = sorted({str(c.get("name")) for c in cf.get("cookies") or []})
                    if names:
                        lines.append(f"{sid} sign-in: {len(names)} cookie names (no values): " + ", ".join(names) +
                                     f" · account index {cf.get('authuser', 0)}")
        except Exception:
            pass
        kinds = []
        for k, v in list(getattr(api._lib, "kinds", {}).items()):
            kinds.append(f"{k}: {len(v.get('rows', {}))} files" + (" (reading tags…)" if v.get("scan") else ""))
        lines.append("Library: " + (" · ".join(kinds) or "not scanned yet"))
        lines.append(f"Downloads: running {api._q_run} · waiting {len(api._q)} · done {api._q_done} · failed {api._q_fail}")
        m = api._media
        lines.append(f"Local server: {'up at ' + m.base.split('/', 3)[2] if m else 'DOWN (player disabled)'} · "
                     f"mini player: {'yes' if api._mini is not None else 'no'} · "
                     f"tray: {'yes' if (api._tray is not None and api._tray.ok) else 'no'}")
        newapp = api._upd_app.get("version", "-") if isinstance(api._upd_app, dict) else "-"
        lines.append(f"Updates: yt-dlp new={api._upd_engine or '-'} · app new={newapp} · busy={api._upd_busy or '-'}")
        return "\n".join(lines)

    def logs():
        parts = []
        for name, n in (("app.log", 100), ("crash.log", 60), ("install.log", 40)):
            t = _tail(os.path.join(HOME, name), n)
            if t.strip():
                parts.append(f"--- {name} (last {n} lines) ---\n{t}")
        return "\n\n".join(parts) or "(no log files yet)"

    block("ERRORS", errors)
    block("PAGE", page)
    block("SYSTEM", system)
    block("STATE", state)
    block("LOG FILES", logs)
    text = "\n".join(out) + "\n"
    return text if len(text) <= 160000 else text[:160000] + "\n… (cut: report too long)\n"


def dbg_prune():
    """Keeps the newest DBG_KEEP report files."""
    try:
        files = sorted(f for f in os.listdir(DBG_DIR) if f.startswith("resona-debug-") and f.endswith(".txt"))
        for f in files[:-DBG_KEEP]:
            os.remove(os.path.join(DBG_DIR, f))
    except OSError:
        pass


def fatal(msg, detail=""):
    """Error visible even without a console (pythonw): log + dialog box."""
    note_error("fatal", msg, detail)
    try:
        with open(os.path.join(HOME, "crash.log"), "a", encoding="utf-8") as f:
            f.write(f"--- {APP} {VERSION} · {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n{msg}\n{detail}\n")
    except OSError:
        pass
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, f"{msg}\n\n{detail}"[:1500], TITLE, 0x10)
            return
        except Exception:
            pass
    print(msg, detail, file=sys.stderr)
