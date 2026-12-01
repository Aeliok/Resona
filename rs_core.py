# Resona — made by aeliok · © aeliok, all rights reserved.
"""Basics every part of Resona uses: names, constants, folders, tool lookup, the log and the self-repair of libraries."""
import importlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import time


try:  # trust the Windows certificate store (antivirus / company certificates); must run before any network library is used
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

APP, AUTHOR, VERSION = "Resona", "aeliok", "0.8.35R"
UPDATE_REPO = "Aeliok/Resona"          # GitHub releases: where Resona looks for new versions (Settings > Updates can override it)
TITLE = APP
MINI_TITLE = "Resona Mini"
IS_WIN = os.name == "nt"
NO_WINDOW = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW

FORMATS = ("mp3", "m4a", "flac")
QUALITIES = ("320", "256", "192", "128")
# Every theme keeps the pure-black (OLED) background: only the accent colours change.
THEME_IDS = ("resona", "violet", "cyan", "ember", "acid", "mono", "sunset", "ocean", "sakura", "emerald",
             "gold", "crimson", "ice", "aurora", "neon", "lava", "amber", "lime", "citrus", "navy", "cobalt", "marine",
             "auto")
LEGACY_THEMES = {"viola": "violet", "ciano": "cyan", "brace": "ember", "acido": "acid"}
SORT_KEYS = ("added", "modified", "title", "artist", "album", "year", "dur", "size", "br", "plays", "recent")
WAVE_BARS = 160  # bars of the waveform in the full-screen player
AUDIO_EXT = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".flac": "audio/flac", ".ogg": "audio/ogg",
             ".oga": "audio/ogg", ".opus": "audio/ogg", ".wav": "audio/wav", ".aac": "audio/aac",
             ".webm": "audio/webm"}
VIDEO_RES = ("best", "2160", "1440", "1080", "720", "480", "360")
VIDEO_FMT = ("mp4", "mkv", "webm")
VIDEO_EXT = (".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".flv", ".wmv", ".mpg", ".mpeg", ".ts")
SPOTIFY_RE = re.compile(r"open\.spotify\.com/(?:intl-[a-z]+/)?(?:embed/)?(track|album|playlist)/([A-Za-z0-9]+)")
URL_RE = re.compile(r"https?://[^\s<>\"']+")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
SIDECAR_NAMES = ("cover", "folder", "front", "albumart", "album", "art")
SKIP_DIRS = {"system volume information", "$recycle.bin", "node_modules"}
MAX_FILES = 200000


# ───────────────────────────── paths and tools ─────────────────────────────
def _home():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


HOME = os.environ.get("RESONA_HOME") or os.environ.get("MUSICGRAB_HOME") or _home()
BIN = os.path.join(HOME, "bin")
SETTINGS_FILE = os.path.join(HOME, "settings.json")
PLAYS_FILE = os.path.join(HOME, "plays.json")
DOWNLOADS_FILE = os.path.join(HOME, "downloads.json")  # what Resona itself downloaded (the "Downloaded" tab)
LOG_FILE = os.path.join(HOME, "app.log")
MAX_DOWNLOADS = 5000
MINI_MIN = (300, 96)      # smallest mini player, in device-independent pixels
MINI_DEFAULT = (400, 128)
CACHE_DIR = os.path.join(HOME, "cache")


def _extend_path():
    """Puts the folders with ffmpeg/deno on PATH (yt-dlp looks for deno on PATH)."""
    extra = [BIN]
    if IS_WIN:
        extra.append(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links"))
    cur = os.environ.get("PATH", "")
    add = [d for d in extra if d and os.path.isdir(d) and d not in cur.split(os.pathsep)]
    if add:
        os.environ["PATH"] = os.pathsep.join(add + [cur])


_extend_path()


def find_tool(name):
    exe = name + (".exe" if IS_WIN else "")
    for d in (BIN, HOME):
        p = os.path.join(d, exe)
        if os.path.isfile(p):
            return p
    return shutil.which(name)


def python_exe():
    """python.exe (with console) even when the app runs as pythonw.exe / the branded Resona.exe."""
    exe = sys.executable
    if os.path.basename(exe).lower() in ("pythonw.exe", "resona.exe"):
        alt = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.exists(alt):
            return alt
    return exe


def log(msg):
    """Tiny diagnostic log (%LOCALAPPDATA%\\Resona\\app.log, trimmed when it grows)."""
    try:
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > 400_000:
            os.replace(LOG_FILE, LOG_FILE + ".old")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}\n")
    except OSError:
        pass


def ensure_deps():
    """Self-repair: if a library is missing, install it with pip (requirements.txt)."""
    needed = {"webview": "pywebview", "yt_dlp": "yt-dlp[default]", "mutagen": "mutagen", "PIL": "pillow",
              "ytmusicapi": "ytmusicapi"}
    if not [m for m in needed if importlib.util.find_spec(m) is None]:
        return
    req = os.path.join(HOME, "requirements.txt")
    cmd = [python_exe(), "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location"]
    cmd += ["-r", req] if os.path.exists(req) else list(needed.values())
    subprocess.run(cmd, check=True, creationflags=NO_WINDOW,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    importlib.invalidate_caches()
