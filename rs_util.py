# Resona — made by aeliok · © aeliok, all rights reserved.
"""Small helpers for downloads: file names, error text, Spotify link data, cover cropping, tags and the Job record."""
from dataclasses import dataclass
import html as _html
import io
import json
import re
from typing import Optional
import urllib.parse
import urllib.request
from rs_core import UA
from rs_debug import note_error, note_exc


# ───────────────────────────── utilities ─────────────────────────────
def safe_name(s):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", s).strip(" .")
    return (s or "track")[:150]


def clean_err(e, ctx=None):
    """Short, readable error text for the user. With ctx (what was being done) the raw error also goes to the
    Debug report, with its traceback."""
    if ctx and isinstance(e, BaseException):
        note_exc(ctx, e)
    s = re.sub(r"\x1b\[[0-9;]*m", "", str(e))
    s = re.sub(r"^ERROR:\s*", "", s.strip())
    s = " ".join(s.split())
    return (s[:157] + "…") if len(s) > 160 else (s or "Unknown error")


def http_get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def spotify_tracks(kind, sid):
    """[(artist, title)] from Spotify's public metadata. The audio is NOT taken from Spotify:
    the track is looked up elsewhere using only artist and title."""
    page = http_get(f"https://open.spotify.com/embed/{kind}/{sid}")
    tracks = []
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    if m:
        try:
            data = json.loads(m.group(1))
            ent = ((((data.get("props") or {}).get("pageProps") or {}).get("state") or {})
                   .get("data") or {}).get("entity") or {}
            items = ent.get("trackList")
            if items:
                tracks = [(t.get("subtitle", ""), t.get("title", "")) for t in items if t.get("title")]
            else:
                artists = ", ".join(a.get("name", "") for a in ent.get("artists") or [])
                title = ent.get("title") or ent.get("name") or ""
                if title:
                    tracks = [(artists or ent.get("subtitle", ""), title)]
        except (ValueError, AttributeError):
            tracks = []
    if not tracks and kind == "track":  # fallback: title of the public page
        page = http_get(f"https://open.spotify.com/track/{sid}")
        t = re.search(r"<title>(.*?)</title>", page, re.S)
        if t:
            mm = re.match(r"(.+?) - (?:song|single|EP|album)(?: and lyrics)? by (.+?) \| Spotify",
                          _html.unescape(t.group(1)).strip())
            if mm:
                tracks = [(mm.group(2), mm.group(1))]
    if not tracks:
        raise RuntimeError("could not read the data of this Spotify link")
    return tracks


def crop_square(path):
    """Crops the cover to 1:1 around the centre (YouTube thumbnails are 16:9)."""
    from PIL import Image
    with open(path, "rb") as f:
        data = f.read()
    im = Image.open(io.BytesIO(data))
    im.load()
    w, h = im.size
    if w == h:
        return False
    s = min(w, h)
    left, top = (w - s) // 2, (h - s) // 2
    im.convert("RGB").crop((left, top, left + s, top + s)).save(path, "JPEG", quality=95)
    return True


def tag_file(path, artist, title):
    try:
        import mutagen
        f = mutagen.File(path, easy=True)
        if f is None:
            return
        if f.tags is None:
            f.add_tags()
        f["artist"], f["title"] = [artist], [title]
        f.save()
    except Exception:
        pass


class _Quiet:
    """yt-dlp logger: nothing is printed, but its warnings and errors are kept for the Debug report."""
    def debug(self, m): pass
    def info(self, m): pass
    def warning(self, m): note_error("yt-dlp", re.sub(r"\x1b\[[0-9;]*m", "", str(m)), "", "warn")
    def error(self, m): note_error("yt-dlp", re.sub(r"\x1b\[[0-9;]*m", "", str(m)))


@dataclass
class Job:
    label: str
    target: Optional[str]
    meta: Optional[tuple] = None   # (artist, title) for tracks that came from Spotify
    error: Optional[str] = None
    resolve: Optional[object] = None   # () -> address; evaluated when the job starts (slow look-ups)
    notify: bool = False               # a single track: tell the user when it is saved
    key: str = ""                      # the same track is not queued twice
    rid: str = ""                      # id of the track in the list it came from (accounts)


_PP_TEXT = {"ExtractAudio": "Converting audio…", "ThumbnailsConvertor": "Preparing cover…",
            "Metadata": "Writing tags…", "EmbedThumbnail": "Embedding cover…"}
