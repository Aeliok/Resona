# Resona — made by aeliok · © aeliok, all rights reserved.
"""Windows things: tray icon, the sign-in window pop-ups, window handles, placement of the mini player."""
import importlib
import importlib.util
import os
import time
from rs_core import IS_WIN, MINI_DEFAULT, log


# ───────────────────────────── system tray ─────────────────────────────
class Tray:
    """Icon in the notification area of Windows with Show / Play-Pause / Previous / Next / Quit.
    pystray is optional: without it (or when the icon cannot be created) the app simply has no tray icon."""

    def __init__(self, api, icon_path, pystray=None, image_mod=None):
        self.api = api
        self.icon_path = icon_path
        self._ps, self._img = pystray, image_mod
        self.icon = None
        self.ok = False

    def start(self):
        if self.icon is not None:
            return True
        try:
            ps = self._ps or importlib.import_module("pystray")
            img = self._img or importlib.import_module("PIL.Image")
            with img.open(self.icon_path) as im:
                image = im.convert("RGBA").resize((64, 64))
            api = self.api
            menu = ps.Menu(
                ps.MenuItem("Show Resona", lambda *a: api.tray_show(), default=True),
                ps.Menu.SEPARATOR,
                ps.MenuItem("Play / Pause", lambda *a: api._js("miniCmd", "toggle")),
                ps.MenuItem("Previous", lambda *a: api._js("miniCmd", "prev")),
                ps.MenuItem("Next", lambda *a: api._js("miniCmd", "next")),
                ps.Menu.SEPARATOR,
                ps.MenuItem("Quit", lambda *a: api.tray_quit()))
            self.icon = ps.Icon("Resona", image, "Resona", menu)
            self.icon.run_detached()
            self.ok = True
        except Exception as e:
            log("tray unavailable: " + str(e))
            self.icon, self.ok = None, False
        return self.ok

    def title(self, text):
        if self.icon is not None:
            try:
                self.icon.title = (text or "Resona")[:120]
            except Exception:
                pass

    def stop(self):
        ic, self.icon, self.ok = self.icon, None, False
        if ic is not None:
            try:
                ic.stop()
            except Exception:
                pass


# ───────────────────────────── UI ↔ engine bridge ─────────────────────────────
LOGIN_TITLE = "Sign in"
_popups_ready = False


def _allow_login_popups():
    """The "Continue with Google" button of SoundCloud opens a pop-up that talks back to the page that opened it. pywebview sends every pop-up
    to the system browser; in the sign-in window the pop-up is left to WebView2 so that the page and its pop-up stay connected."""
    global _popups_ready
    if _popups_ready:
        return
    _popups_ready = True
    try:
        from webview.platforms.edgechromium import EdgeChrome
        original = EdgeChrome.on_new_window_request

        def on_new_window_request(self, sender, args):
            if getattr(self.pywebview_window, "title", "") == LOGIN_TITLE:
                args.set_Handled(False)
            else:
                original(self, sender, args)
        EdgeChrome.on_new_window_request = on_new_window_request
    except Exception as e:
        log("sign-in pop-ups: " + repr(e))


# ───────────────────────────── windows ─────────────────────────────


def _find_window(title, tries=60):
    import ctypes
    from ctypes import wintypes
    u32 = ctypes.windll.user32
    u32.FindWindowW.restype = ctypes.c_void_p
    u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    for _ in range(tries):
        hwnd = u32.FindWindowW(None, title)
        if hwnd:
            return hwnd
        time.sleep(0.1)
    return None


def _show_window(hwnd, cmd):
    import ctypes
    u32 = ctypes.windll.user32
    u32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u32.ShowWindow(ctypes.c_void_p(hwnd), cmd)


def _foreground():
    import ctypes
    f = ctypes.windll.user32.GetForegroundWindow
    f.restype = ctypes.c_void_p
    return f()


def _set_foreground(hwnd):
    import ctypes
    ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(hwnd))


def _tool_window(hwnd):
    """Removes the mini player's taskbar button (WS_EX_TOOLWINDOW)."""
    import ctypes
    u32 = ctypes.windll.user32
    gwl_exstyle, ws_tool, ws_app = -20, 0x80, 0x40000
    get, set_ = u32.GetWindowLongPtrW, u32.SetWindowLongPtrW
    get.restype = ctypes.c_ssize_t
    get.argtypes = [ctypes.c_void_p, ctypes.c_int]
    set_.restype = ctypes.c_ssize_t
    set_.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    ex = get(ctypes.c_void_p(hwnd), gwl_exstyle)
    if not ex & ws_tool:
        set_(ctypes.c_void_p(hwnd), gwl_exstyle, (ex | ws_tool) & ~ws_app)


def _round_corners(hwnd):
    """Rounded corners for the frameless mini player (Windows 11; harmlessly ignored on Windows 10)."""
    import ctypes
    v = ctypes.c_int(2)  # DWMWCP_ROUND
    ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 33, ctypes.byref(v), 4)


DRAG_MODES = ("move", "n", "s", "e", "w", "ne", "nw", "se", "sw")


def drag_rect(mode, r0, dx, dy, lim):
    """New (x, y, w, h) while dragging: mode is "move" or the grabbed edge / corner (n, s, e, w, ne, ...).
    lim = (min_w, min_h, max_w, max_h). Pure function, so it can be tested anywhere."""
    x, y, w, h = r0
    if mode == "move":
        return x + dx, y + dy, w, h
    minw, minh, maxw, maxh = lim
    nw, nh = w, h
    if "e" in mode:
        nw = w + dx
    if "w" in mode:
        nw = w - dx
    if "s" in mode:
        nh = h + dy
    if "n" in mode:
        nh = h - dy
    nw, nh = max(minw, min(maxw, nw)), max(minh, min(maxh, nh))
    return (x + w - nw if "w" in mode else x), (y + h - nh if "n" in mode else y), nw, nh


def fit_rect(rect, work):
    """Moves / shrinks (x, y, w, h) so that it lies inside the work area (left, top, right, bottom)."""
    x, y, w, h = rect
    left, top, right, bottom = work
    w, h = min(w, right - left), min(h, bottom - top)
    return max(left, min(x, right - w)), max(top, min(y, bottom - h)), w, h


def _cursor_pos():
    import ctypes
    from ctypes import wintypes
    pt = wintypes.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def _primary_down():
    """True while the primary mouse button (honouring swapped buttons) is held down."""
    import ctypes
    u32 = ctypes.windll.user32
    return bool(u32.GetAsyncKeyState(0x02 if u32.GetSystemMetrics(23) else 0x01) & 0x8000)  # SM_SWAPBUTTON


def _window_rect(hwnd):
    import ctypes
    from ctypes import wintypes
    r = wintypes.RECT()
    u32 = ctypes.windll.user32
    u32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.RECT)]
    u32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def _dpi_of(hwnd):
    import ctypes
    try:
        f = ctypes.windll.user32.GetDpiForWindow
        f.restype, f.argtypes = ctypes.c_uint, [ctypes.c_void_p]
        d = f(ctypes.c_void_p(hwnd))
        return d if d >= 96 else 96
    except Exception:
        return 96


def _work_area_at(x, y):
    """(left, top, right, bottom) of the work area of the monitor nearest to the point."""
    import ctypes
    from ctypes import wintypes

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]
    u32 = ctypes.windll.user32
    u32.MonitorFromPoint.restype, u32.MonitorFromPoint.argtypes = ctypes.c_void_p, [wintypes.POINT, wintypes.DWORD]
    u32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]
    mon = u32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)  # MONITOR_DEFAULTTONEAREST
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if mon and u32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        w = mi.rcWork
        return w.left, w.top, w.right, w.bottom
    wa = wintypes.RECT()
    u32.SystemParametersInfoW(0x30, 0, ctypes.byref(wa), 0)  # SPI_GETWORKAREA
    return wa.left, wa.top, wa.right, wa.bottom


def _mini_placement(hwnd, saved, margin=16):
    """Where the mini player goes: the remembered rectangle (kept on a monitor), or the bottom-right corner."""
    s = _dpi_of(hwnd) / 96
    if saved and len(saved) == 4:
        x, y, wd, hd = saved
        w, h = round(wd * s), round(hd * s)
        return fit_rect((x, y, w, h), _work_area_at(x + w // 2, y + h // 2))
    w, h = round(MINI_DEFAULT[0] * s), round(MINI_DEFAULT[1] * s)
    left, top, right, bottom = _work_area_at(*_primary_point())
    m = round(margin * s)
    return right - w - m, bottom - h - m, w, h


def _primary_point():
    import ctypes
    u32 = ctypes.windll.user32
    return u32.GetSystemMetrics(0) // 2, u32.GetSystemMetrics(1) // 2  # centre of the primary monitor


def _place_window(hwnd, x, y, w, h, show=True):
    """Positions the mini player on top of other windows, without taking the keyboard focus."""
    import ctypes
    u32 = ctypes.windll.user32
    u32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_uint]
    # HWND_TOPMOST = -1 ; SWP_NOACTIVATE = 0x10 ; SWP_SHOWWINDOW = 0x40
    u32.SetWindowPos(ctypes.c_void_p(hwnd), ctypes.c_void_p(-1), int(x), int(y), int(w), int(h),
                     0x0010 | (0x0040 if show else 0))


def sync_page_visible(win):
    """Tells the page's WebView2 whether its window can be seen (hidden while minimised, shown otherwise), as
    Microsoft asks hosts to do. Without it the engine keeps drawing into a 0x0 surface while minimised and, back on
    screen, can leave the window black for a few seconds. It reads the window state itself, so events that arrive
    out of order cannot leave the page hidden. Audio and timers keep running while the page is hidden."""
    if not IS_WIN or win is None:
        return
    try:
        import System.Windows.Forms as WinForms
        from System import Func, Type
        from webview.platforms.winforms import BrowserView
        form = BrowserView.instances[win.uid]
        wv = form.browser.webview

        def go():
            on = form.WindowState != WinForms.FormWindowState.Minimized
            if wv.Visible != on:
                wv.Visible = on
                if on:
                    wv.Focus()
        form.Invoke(Func[Type](go))
    except Exception as e:
        log("page visibility not synced (%s: %s)" % (type(e).__name__, e))


def polish_window(title, ico):
    """Window/taskbar icon (the branded Resona.exe already carries it) and a dark title bar."""
    if not IS_WIN:
        return
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        hwnd = _find_window(title)
        if not hwnd:
            return
        u32.LoadImageW.restype = ctypes.c_void_p
        u32.LoadImageW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.UINT,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u32.SendMessageW.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p]
        if os.path.isfile(ico):
            for kind, size in ((0, 16), (1, 32)):  # ICON_SMALL, ICON_BIG
                h = u32.LoadImageW(None, ico, 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
                if h:
                    u32.SendMessageW(hwnd, 0x80, kind, h)  # WM_SETICON
        dwm = ctypes.windll.dwmapi
        for attr, val in ((20, 1), (35, 0x000000)):  # DARK_MODE, CAPTION_COLOR (black)
            v = ctypes.c_int(val)
            dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attr, ctypes.byref(v), 4)
    except Exception:
        pass
