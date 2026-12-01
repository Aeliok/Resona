"""Windows media controls (SMTC): the volume flyout, the lock screen, Bluetooth / keyboard keys and other apps
(Wallpaper Engine, YASB, Rainmeter ...) see Resona as a real media player: title, artist, cover, position and buttons.
Everything runs on one worker thread; any failure only switches this feature off, the player is never affected."""
import asyncio
import hashlib
import os
import queue
import subprocess
import threading
import urllib.request
from datetime import timedelta

from rs_core import CACHE_DIR, IS_WIN, NO_WINDOW, log, python_exe

AUMID = "aeliok.Resona"
PKGS = ("winrt-runtime", "winrt-Windows.Foundation", "winrt-Windows.Foundation.Collections", "winrt-Windows.Media",
        "winrt-Windows.Media.Playback", "winrt-Windows.Storage", "winrt-Windows.Storage.Streams")
COVER_MAX = 8 * 1024 * 1024


def register_app(icon_png):
    """Name and icon Windows shows for the app id used by the media flyout (no shortcut needed)."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\AppUserModelId" + "\\" + AUMID) as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "Resona")
        if os.path.isfile(icon_png):
            winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, icon_png)


def available():
    """True when the WinRT packages are installed: then Resona publishes the media state itself."""
    if not IS_WIN:
        return False
    try:
        import importlib.util
        return importlib.util.find_spec("winrt.windows.media.playback") is not None
    except (ImportError, ValueError):
        return False


def _import():
    from winrt.windows.media import (MediaPlaybackStatus, MediaPlaybackType, SystemMediaTransportControlsButton,
                                     SystemMediaTransportControlsTimelineProperties)
    from winrt.windows.media.playback import MediaPlayer
    from winrt.windows.storage import StorageFile
    from winrt.windows.storage.streams import RandomAccessStreamReference
    return (MediaPlaybackStatus, MediaPlaybackType, SystemMediaTransportControlsButton,
            SystemMediaTransportControlsTimelineProperties, MediaPlayer, StorageFile, RandomAccessStreamReference)


def _install():
    cmd = [python_exe(), "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location", *PKGS]
    subprocess.run(cmd, check=True, creationflags=NO_WINDOW, timeout=300,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _wait(op):
    """Result of a WinRT async operation (awaitable, but not a coroutine, so asyncio.run needs a wrapper)."""
    async def go():
        return await op
    return asyncio.run(go())


class Smtc:
    def __init__(self, on_cmd, icon_png=""):
        self._cmd = on_cmd          # on_cmd(name, value): play / pause / stop / next / prev / seek (seconds)
        self._icon = icon_png
        self._q = queue.Queue()
        self._thread = None
        self.ok = False

    def start(self):
        if IS_WIN and self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True, name="smtc")
            self._thread.start()

    def push(self, d):
        """d = {id, title, artist, album, cover, dur, pos, playing} or None (nothing is playing)."""
        if self._thread is not None:
            self._q.put(d)

    # ---- worker thread ----
    def _run(self):
        try:
            try:
                register_app(self._icon)
            except Exception as e:
                log("smtc: app name not registered (%s)" % e)
            try:
                mods = _import()
            except ImportError:
                _install()
                import importlib
                importlib.invalidate_caches()
                mods = _import()
                log("smtc: installed; restart Resona once to hide the browser's own media card")
            self._setup(mods)
        except Exception as e:
            log("smtc: off (%s: %s)" % (type(e).__name__, e))
            return
        self.ok = True
        log("smtc: on")
        cur = None
        while True:
            d = self._q.get()
            while not self._q.empty():          # only the newest state matters
                d = self._q.get_nowait()
            try:
                cur = self._apply(d, cur)
            except Exception as e:
                log("smtc: update failed (%s: %s)" % (type(e).__name__, e))

    def _setup(self, mods):
        (self._Status, self._Type, self._Btn, self._Timeline, MediaPlayer, self._File, self._Ref) = mods
        self._player = MediaPlayer()                      # kept alive: it owns the session
        self._player.command_manager.is_enabled = False   # the page plays the sound, this only publishes the state
        s = self._s = self._player.system_media_transport_controls
        s.is_enabled = False
        for a in ("play", "pause", "stop", "next", "previous"):
            setattr(s, "is_%s_enabled" % a, True)
        B = self._Btn
        names = {B.PLAY: "play", B.PAUSE: "pause", B.STOP: "stop", B.NEXT: "next", B.PREVIOUS: "prev"}

        def pressed(sender, args):
            n = names.get(args.button)
            if n:
                self._cmd(n, None)

        def seek(sender, args):
            self._cmd("seek", args.requested_playback_position.total_seconds())
        self._h = (pressed, seek)                         # references, so they are not collected
        s.add_button_pressed(pressed)
        s.add_playback_position_change_requested(seek)

    def _apply(self, d, cur):
        s = self._s
        if not d:
            if cur is not None:
                s.playback_status = self._Status.STOPPED
                s.display_updater.clear_all()
                s.is_enabled = False
            return None
        if cur != d["id"]:
            s.is_enabled = True
            u = s.display_updater
            u.type = self._Type.MUSIC
            u.app_media_id = AUMID
            m = u.music_properties
            m.title, m.artist, m.album_title = d["title"], d["artist"], d["album"]
            u.thumbnail = None
            path = self._cover(d.get("cover"), d["id"])
            if path:
                try:
                    u.thumbnail = self._Ref.create_from_file(_wait(self._File.get_file_from_path_async(path)))
                except Exception as e:
                    log("smtc: cover not set (%s: %s)" % (type(e).__name__, e))
            u.update()
        s.playback_status = self._Status.PLAYING if d["playing"] else self._Status.PAUSED
        t = self._Timeline()
        dur = max(0.0, d["dur"])
        t.start_time = t.min_seek_time = timedelta(0)
        t.end_time = t.max_seek_time = timedelta(seconds=dur)
        t.position = timedelta(seconds=min(max(0.0, d["pos"]), dur))
        s.update_timeline_properties(t)
        return d["id"]

    def _cover(self, url, tid):
        """Downloads the cover from Resona's own media server (or the service) into a small file for Windows."""
        if not url or not url.startswith(("http://127.0.0.1", "http://localhost", "https://")):
            return ""
        try:
            op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with op.open(urllib.request.Request(url, headers={"User-Agent": "Resona"}), timeout=8) as r:
                b = r.read(COVER_MAX + 1)
            if not b or len(b) > COVER_MAX:
                return ""
            os.makedirs(CACHE_DIR, exist_ok=True)
            p = os.path.join(CACHE_DIR, "smtc-%s.img" % hashlib.md5(str(tid).encode()).hexdigest()[:12])
            for old in [f for f in os.listdir(CACHE_DIR) if f.startswith("smtc-") and f != os.path.basename(p)]:
                try:
                    os.remove(os.path.join(CACHE_DIR, old))
                except OSError:
                    pass
            with open(p, "wb") as f:
                f.write(b)
            return p
        except Exception as e:
            log("smtc: cover not loaded (%s)" % type(e).__name__)
            return ""
