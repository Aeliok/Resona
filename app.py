# Resona — made by aeliok · © aeliok, all rights reserved.
"""Resona: download music from YouTube and SoundCloud (and Spotify links) with embedded cover art, play it in a built-in player,
and browse your own music library. Start-up and the single-instance check."""
import os
import sys
from rs_api import Api
from rs_core import CACHE_DIR, HOME, IS_WIN, MINI_DEFAULT, MINI_MIN, MINI_TITLE, TITLE, VERSION, ensure_deps
from rs_debug import fatal, install_diagnostics
from rs_media import MediaServer
from rs_settings import load_settings
from rs_smtc import available as smtc_available
from rs_win import _find_window, _set_foreground, _show_window, polish_window


_MUTEX = None


def _single_instance():
    """True if this is the only running Resona; otherwise brings the existing window to the front."""
    global _MUTEX
    if not IS_WIN:
        return True
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        _MUTEX = k32.CreateMutexW(None, False, "Local\\aeliok.Resona.single-instance")
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            hwnd = _find_window(TITLE, 5)
            if hwnd:
                _show_window(hwnd, 9)
                _set_foreground(hwnd)
            return False
    except Exception:
        pass
    return True


WEBVIEW2_ARGS = ("--disable-background-timer-throttling --disable-renderer-backgrounding "
                 "--disable-backgrounding-occluded-windows --disable-features=CalculateNativeWinOcclusion "
                 "--enable-gpu-rasterization --enable-zero-copy --autoplay-policy=no-user-gesture-required")


def main():
    install_diagnostics()
    if not _single_instance():
        return 0
    try:
        ensure_deps()
        import webview
        import yt_dlp
    except Exception as e:
        fatal("Could not load the required components (an internet connection is needed on first run).", str(e))
        return 1
    try:
        if IS_WIN:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("aeliok.Resona")
        # keeps timers and audio events running at full speed while the window is minimised (mini player)
        args = WEBVIEW2_ARGS
        if smtc_available() and load_settings()["smtc"]:
            # Resona publishes the media state itself: the browser engine must not add a second, anonymous card
            # ("A site is playing media" in the Windows flyout, YASB ...)
            args = args.replace("CalculateNativeWinOcclusion", "CalculateNativeWinOcclusion,MediaSessionService,HardwareMediaKeyHandling,GlobalMediaControls")
        os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", args)
        try:
            media = MediaServer(CACHE_DIR)
        except OSError:
            media = None  # without the server the player is disabled, the rest works
        with open(os.path.join(HOME, "ui.html"), encoding="utf-8") as f:
            page = f.read().replace("__VERSION__", VERSION)
        mini_page = ""
        try:
            with open(os.path.join(HOME, "mini.html"), encoding="utf-8") as f:
                mini_page = f.read()
        except OSError:
            pass
        api = Api(yt_dlp, media)
        if media:
            media.page = page.encode("utf-8")
            media.mini_page = mini_page.encode("utf-8")
            source = {"url": media.base + "/ui"}
        else:
            source = {"html": page}
        win = webview.create_window(TITLE, js_api=api, width=1280, height=820, min_size=(1000, 680),
                                    background_color="#000000", **source)
        api._win = win
        if media and mini_page:
            try:
                api._mini = webview.create_window(MINI_TITLE, url=media.base + "/mini", js_api=api, width=MINI_DEFAULT[0],
                                                  height=MINI_DEFAULT[1], frameless=True, on_top=True, hidden=True,
                                                  min_size=MINI_MIN, resizable=False, easy_drag=False, shadow=True,
                                                  background_color="#000000")
            except TypeError:
                api._mini = None
        win.events.minimized += api.on_minimized
        win.events.restored += api.on_restored
        win.events.maximized += api.on_restored
        win.events.closed += api.on_closed
        try:
            win.events.closing += api.on_closing
        except Exception:
            pass
        ico = os.path.join(HOME, "icon.ico")
        def after_start():
            polish_window(TITLE, ico)
            api.prepare_mini()
            api.start_background()
        webview.start(after_start)
        return 0
    except Exception:
        import traceback
        fatal("Resona hit an unexpected error.", traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())
