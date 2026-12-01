# Resona — made by aeliok · © aeliok, all rights reserved.
"""The hub: owns the providers, the registry of remote tracks and covers, and the audio relay used by the local server."""
import collections
import hashlib
import http.cookiejar
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from sv_base import KEEP_STREAM_FILES, MIME, SPEC_TTL, ServiceError, UA, Vault, _log, clean
from sv_soundcloud import SoundCloud
from sv_ytmusic import YouTubeMusic


# ───────────────────────────── the hub ─────────────────────────────
class Hub:
    """Owns the providers, the registry of remote tracks/covers and the audio relay used by the local server."""

    def __init__(self, home, cache_dir, yt, resize=None):
        self.home, self.cache_dir, self.yt, self.resize = home, cache_dir, yt, resize
        self.vault = Vault(os.path.join(home, "services.dat"))
        self._tracks = collections.OrderedDict()
        self._covers = collections.OrderedDict()
        self._lock = threading.RLock()
        self._specs = {}
        self._rid_locks = {}
        self._err = {}
        self._res = threading.Semaphore(3)       # simultaneous yt-dlp lookups
        self._img = threading.Semaphore(4)
        self.providers = {p.id: p for p in (SoundCloud(self), YouTubeMusic(self))}

    # --- registry ---
    def cover_id(self, url):
        if not url or not str(url).startswith("http"):
            return ""
        cid = hashlib.sha1(url.encode()).hexdigest()[:16]
        with self._lock:
            self._covers[cid] = url
            self._covers.move_to_end(cid)
            while len(self._covers) > 60000:
                self._covers.popitem(last=False)
        return cid

    def track(self, svc, nid, title, artist, album="", dur=0, cover="", web=""):
        rid = hashlib.sha1(f"{svc}:{nid}".encode()).hexdigest()[:16]
        title, artist = (title or "Unknown title").strip(), (artist or "").strip()
        with self._lock:
            self._tracks[rid] = {"svc": svc, "nid": str(nid), "title": title, "artist": artist, "album": album or "",
                                 "dur": int(dur or 0), "cover": cover or "", "web": web or ""}
            self._tracks.move_to_end(rid)
            while len(self._tracks) > 100000:
                self._tracks.popitem(last=False)
        return {"id": rid, "svc": svc, "title": title, "artist": artist, "album": album or "", "dur": int(dur or 0),
                "cv": self.cover_id(cover), "key": f"{svc}:{nid}", "web": web or ""}

    def meta(self, rid):
        with self._lock:
            return dict(self._tracks[rid]) if rid in self._tracks else None

    def is_remote(self, rid):
        with self._lock:
            return rid in self._tracks

    def key_of(self, rid):
        m = self.meta(rid)
        return f"{m['svc']}:{m['nid']}" if m else None

    def provider(self, sid):
        p = self.providers.get(sid)
        if not p:
            raise ServiceError("Unknown service")
        return p

    def statuses(self):
        return [p.status() for p in self.providers.values()]

    # --- covers ---
    def image(self, cid, size):
        with self._lock:
            url = self._covers.get(cid)
        if not url:
            return None
        path = os.path.join(self.cache_dir, f"rc-{cid}-{size}.jpg")
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            pass
        with self._img:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=20) as r:
                    raw = r.read(8_000_000)
                data = self.resize(raw, size, 84) if self.resize else raw
            except Exception:
                return None
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
        except OSError:
            pass
        return data

    # --- audio: resolve and relay ---
    def error_of(self, rid):
        return self._err.get(rid, "")

    def _rid_lock(self, rid):
        with self._lock:
            return self._rid_locks.setdefault(rid, threading.Lock())

    def _opts(self, extra=None):
        class _Q:
            def debug(self, m): pass
            def info(self, m): pass
            def warning(self, m): pass
            def error(self, m): pass
        o = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True, "logger": _Q(),
             "format": "bestaudio/best", "format_sort": ["abr", "asr"], "socket_timeout": 20,   # the highest bitrate the site offers
             "retries": 3, "extractor_retries": 2, "noprogress": True}
        o.update(extra or {})
        return o

    @staticmethod
    def _jar_cookies(ydl, cookies):
        for c in cookies or []:
            dom = c.get("domain") or ".youtube.com"
            try:
                ydl.cookiejar.set_cookie(http.cookiejar.Cookie(
                    0, c["name"], c["value"], None, False, dom, True, dom.startswith("."), c.get("path") or "/", True,
                    bool(c.get("secure")), int(c["expires"]) if c.get("expires") else None, not c.get("expires"),
                    None, None, {}))
            except Exception:
                continue

    def download_target(self, rid):
        """(label, address, (artist, title) or None) to download a listed track as a file."""
        m = self.meta(rid)
        if not m:
            raise ServiceError("This track is not in the list any more.")
        label = f"{m['artist']} - {m['title']}" if m["artist"] else m["title"]
        if m["svc"] == "ytmusic":
            return label, "https://music.youtube.com/watch?v=" + m["nid"], None
        if not str(m.get("web", "")).startswith("http"):
            raise ServiceError("This track has no public address.")
        return label, m["web"], None

    def _extract(self, rid, target, force_file=False):
        url = target["url"]
        opts = self._opts(target.get("opts"))
        with self.yt.YoutubeDL(opts) as ydl:
            self._jar_cookies(ydl, target.get("cookies"))
            info = ydl.extract_info(url, download=False)
            if info and info.get("entries"):
                info = next((e for e in info["entries"] if e), None)
            if not info:
                raise ServiceError("This track is not available.")
            u = info.get("url")
            proto = str(info.get("protocol") or "https")
            if not u and info.get("requested_formats"):
                f = next((f for f in info["requested_formats"] if f.get("acodec") not in (None, "none")), None) or {}
                u, proto, info = f.get("url"), str(f.get("protocol") or "https"), {**info, **f}
            if u and not force_file and proto in ("https", "http") and "m3u8" not in u.split("?")[0]:
                dl = info.get("downloader_options") or {}
                return {"kind": "url", "url": u, "headers": dict(info.get("http_headers") or {"User-Agent": UA}),
                        "ctype": MIME.get(str(info.get("ext") or "").lower(), "audio/mp4"),
                        "chunked": bool(dl.get("http_chunk_size")), "t": time.time()}
        # segmented stream (HLS/DASH), or a direct address the site refuses: download it once into the cache and serve the file
        os.makedirs(self.cache_dir, exist_ok=True)
        opts = self._opts({**(target.get("opts") or {}), "skip_download": False,
                           "outtmpl": os.path.join(self.cache_dir, f"rs-{rid}.%(ext)s")})
        with self.yt.YoutubeDL(opts) as ydl:
            self._jar_cookies(ydl, target.get("cookies"))
            info = ydl.extract_info(url, download=True)
        path = None
        for rd in (info or {}).get("requested_downloads") or []:
            path = rd.get("filepath") or path
        if not path or not os.path.isfile(path):
            raise ServiceError("This track could not be loaded.")
        self._trim_stream_files()
        return {"kind": "file", "path": path, "t": time.time()}

    def _trim_stream_files(self):
        try:
            fs = [e for e in os.scandir(self.cache_dir) if e.is_file() and e.name.startswith("rs-")]
            fs.sort(key=lambda e: e.stat().st_mtime, reverse=True)
            for e in fs[KEEP_STREAM_FILES:]:
                try:
                    os.remove(e.path)
                except OSError:
                    pass
        except OSError:
            pass

    def resolve(self, rid, fresh=False, as_file=False):
        m = self.meta(rid)
        if not m:
            raise ServiceError("Unknown track")
        with self._rid_lock(rid):
            sp = self._specs.get(rid)
            if sp and not fresh and time.time() - sp["t"] < SPEC_TTL and (sp["kind"] != "file" or os.path.isfile(sp["path"])):
                return sp
            try:
                with self._res:
                    tgt = self.provider(m["svc"]).stream_target(m)
                    sp = self._extract(rid, tgt, force_file=as_file)
            except ServiceError as e:
                self._err[rid] = clean(e)
                raise
            except Exception as e:
                self._err[rid] = clean(e)
                raise ServiceError(clean(e))
            self._err.pop(rid, None)
            self._specs[rid] = sp
            if len(self._specs) > 400:
                for k in sorted(self._specs, key=lambda k: self._specs[k]["t"])[:100]:
                    self._specs.pop(k, None)
            return sp

    def warm(self, rids):
        def work():
            for r in rids:
                try:
                    self.resolve(r)
                except Exception:
                    pass
        threading.Thread(target=work, daemon=True).start()

    def open_stream(self, rid, rng=None):
        """('file', path) or (status, headers, chunk iterator) for the local server to relay."""
        sp = self.resolve(rid)
        if sp["kind"] == "file":
            return ("file", sp["path"])
        start, end = 0, None
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", (rng or "").strip())
        if m and (m.group(1) or m.group(2)):
            a, b = m.groups()
            if a == "":
                rng_h = f"bytes=-{b}"
            else:
                start = int(a)
                end = int(b) if b else None
                if end is None and sp.get("chunked"):
                    end = start + 4 * 1024 * 1024 - 1      # YouTube throttles open-ended requests: ask in slices
                rng_h = f"bytes={start}-{end if end is not None else ''}"
        else:
            rng_h = None
        for attempt in (0, 1):
            h = dict(sp.get("headers") or {})
            h.pop("Accept-Encoding", None)
            if rng_h:
                h["Range"] = rng_h
            try:
                resp = urllib.request.urlopen(urllib.request.Request(sp["url"], headers=h), timeout=25)
                break
            except urllib.error.HTTPError as e:
                if e.code == 416:
                    return (416, {"Content-Range": e.headers.get("Content-Range", "bytes */0")}, iter(()))
                if e.code in (401, 403, 404, 410) and attempt == 0:
                    sp = self.resolve(rid, fresh=True)
                    if sp["kind"] == "file":
                        return ("file", sp["path"])
                    continue
                if e.code in (401, 403, 410):
                    # the direct address is refused again: let yt-dlp download the audio (it knows how) and serve the file
                    _log.warning("stream %s: HTTP %s on the direct address, downloading the audio instead", rid, e.code)
                    try:
                        sp = self.resolve(rid, fresh=True, as_file=True)
                    except ServiceError:
                        raise ServiceError(f"The service refused the audio (HTTP {e.code}).")
                    if sp["kind"] == "file":
                        return ("file", sp["path"])
                raise ServiceError(f"The service refused the audio (HTTP {e.code}).")
            except (urllib.error.URLError, socket.timeout, ConnectionError) as e:
                raise ServiceError("Network error: " + clean(getattr(e, "reason", e)))
        hdr = {"Content-Type": sp.get("ctype") or resp.headers.get("Content-Type") or "audio/mp4", "Accept-Ranges": "bytes"}
        for k in ("Content-Length", "Content-Range"):
            if resp.headers.get(k):
                hdr[k] = resp.headers[k]

        def chunks():
            try:
                while True:
                    b = resp.read(65536)
                    if not b:
                        break
                    yield b
            finally:
                try:
                    resp.close()
                except Exception:
                    pass

        return (resp.status, hdr, chunks())
