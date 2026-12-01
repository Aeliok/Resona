# Resona — made by aeliok · © aeliok, all rights reserved.
"""Settings: defaults, checking of every value, loading and saving settings.json."""
import json
import os
from rs_core import APP, FORMATS, LEGACY_THEMES, MINI_MIN, QUALITIES, SETTINGS_FILE, SORT_KEYS, THEME_IDS, VIDEO_FMT, VIDEO_RES
from rs_update import source_url


# ───────────────────────────── settings ─────────────────────────────
DEFAULTS = {
    "folder": os.path.join(os.path.expanduser("~"), "Music", APP),
    "fmt": "mp3", "q": "320", "square": True,
    "theme": "resona", "motion": True, "blur": True, "mini": True, "sidebar": True,
    "round_cov": False, "rest_bar": False, "smtc": True,
    "open_when_done": False,
    "volume": 0.8, "shuffle": False, "repeat": "off", "view": "grid", "my_view": "list", "favs": [],
    "music_dirs": [], "mini_rect": [], "ac_view": "list", "ac_service": "soundcloud", "ac_rev": False,
    "dl_sort": "added", "dl_desc": True, "my_sort": "added", "my_desc": True,
    # playback
    "xfade": 0, "gapless": True, "trim": True, "norm": False, "norm_level": "normal",
    # downloads
    "parallel": 3,
    "mode": "music", "vid_res": "1080", "vid_fmt": "mp4", "vid_audio": True,
    "vid_folder": os.path.join(os.path.expanduser("~"), "Videos", APP),
    "vid_sort": "added", "vid_desc": True,
    # system
    "tray": True, "close_tray": False,
    # updates
    "auto_ytdlp": True, "auto_app": True, "update_url": "", "upd_check": 0, "ytdlp_check": 0,
}
_BOOLS = ("square", "motion", "blur", "mini", "sidebar", "round_cov", "rest_bar", "smtc", "open_when_done", "shuffle", "dl_desc", "my_desc",
          "gapless", "trim", "norm", "tray", "close_tray", "auto_ytdlp", "auto_app", "ac_rev", "vid_audio", "vid_desc")


def clean_pref(key, v):
    """Validates a setting value: returns it cleaned or raises ValueError."""
    if key == "folder":
        v = str(v).strip()
        if not v:
            raise ValueError("empty folder")
        return v
    if key == "fmt":
        if v not in FORMATS:
            raise ValueError("invalid format")
        return v
    if key == "q":
        if str(v) not in QUALITIES:
            raise ValueError("invalid quality")
        return str(v)
    if key in _BOOLS:
        return bool(v)
    if key == "theme":
        v = LEGACY_THEMES.get(v, v)
        if v not in THEME_IDS:
            raise ValueError("invalid theme")
        return v
    if key == "volume":
        return max(0.0, min(1.0, float(v)))
    if key == "xfade":
        return max(0, min(12, int(round(float(v)))))
    if key == "parallel":
        return max(1, min(20, int(round(float(v)))))
    if key == "norm_level":
        if v not in ("quiet", "normal", "loud"):
            raise ValueError("invalid level")
        return v
    if key in ("upd_check", "ytdlp_check"):
        return max(0.0, float(v))
    if key == "update_url":
        v = str(v).strip()
        if v and not source_url(v):
            raise ValueError("Use owner/repository, a github.com address or an https:// address.")
        return v[:300]
    if key == "repeat":
        if v not in ("off", "all", "one"):
            raise ValueError("invalid repeat mode")
        return v
    if key == "ac_service":
        if v not in ("soundcloud", "ytmusic"):
            raise ValueError("invalid service")
        return v
    if key == "mode":
        if v not in ("music", "video"):
            raise ValueError("invalid mode")
        return v
    if key == "vid_res":
        if str(v) not in VIDEO_RES:
            raise ValueError("invalid resolution")
        return str(v)
    if key == "vid_fmt":
        if v not in VIDEO_FMT:
            raise ValueError("invalid video format")
        return v
    if key == "vid_folder":
        v = str(v).strip()
        if not v:
            raise ValueError("empty folder")
        return v
    if key == "vid_sort":
        if v not in ("added", "name", "size"):
            raise ValueError("invalid sort")
        return v
    if key in ("view", "my_view", "ac_view"):
        if v not in ("grid", "list"):
            raise ValueError("invalid view")
        return v
    if key in ("dl_sort", "my_sort"):
        if v not in SORT_KEYS:
            raise ValueError("invalid sort")
        return v
    if key == "favs":
        return list(dict.fromkeys(str(x) for x in v))[:50000]
    if key == "mini_rect":  # [x, y, width, height]; the size is in device-independent pixels
        try:
            v = [int(x) for x in v][:4]
        except (TypeError, ValueError):
            raise ValueError("invalid rectangle")
        return v if len(v) == 4 and v[2] >= MINI_MIN[0] and v[3] >= MINI_MIN[1] else []
    if key == "music_dirs":
        return list(dict.fromkeys(str(x).strip() for x in v if str(x).strip()))[:50]
    raise ValueError("unknown setting: " + str(key))


def normalize_prefs(raw):
    out = {}
    for k, default in DEFAULTS.items():
        try:
            out[k] = clean_pref(k, raw[k]) if k in raw else (list(default) if isinstance(default, list) else default)
        except (ValueError, TypeError):
            out[k] = list(default) if isinstance(default, list) else default
    return out


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            raw = {}
    except (OSError, ValueError):
        raw = {}
    return normalize_prefs(raw)


def save_settings(s):
    try:
        tmp = SETTINGS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({k: s[k] for k in DEFAULTS}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, SETTINGS_FILE)
    except OSError:
        pass
