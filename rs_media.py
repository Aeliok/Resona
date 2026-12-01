# Resona — made by aeliok · © aeliok, all rights reserved.
"""The local media server: audio with Range support, covers, the page of the player and its mini player."""
import array
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from rs_core import AUDIO_EXT, NO_WINDOW, SIDECAR_NAMES, WAVE_BARS, find_tool, log
from rs_library import track_id


# ───────────────────────────── local media server ─────────────────────────────
class _QuietServer(ThreadingHTTPServer):
    """The browser often drops connections midway (track change, seek): that is normal, no noise."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):
            super().handle_error(request, client_address)


def embedded_art(path):
    """Cover image bytes embedded in an audio file (mutagen), or None."""
    try:
        import mutagen
        f = mutagen.File(path)
        if f is None:
            return None
        tags = f.tags
        pics = getattr(f, "pictures", None)
        if pics:
            p = next((p for p in pics if p.type == 3), pics[0])
            return bytes(p.data)
        if tags is None:
            return None
        if hasattr(tags, "getall"):  # ID3
            apics = tags.getall("APIC")
            if apics:
                p = next((p for p in apics if p.type == 3), apics[0])
                return bytes(p.data)
            return None
        covr = tags.get("covr") if hasattr(tags, "get") else None
        if covr:  # MP4
            return bytes(covr[0])
        mbp = tags.get("metadata_block_picture") if hasattr(tags, "get") else None
        if mbp:  # Ogg / Opus
            from mutagen.flac import Picture
            return bytes(Picture(base64.b64decode(mbp[0])).data)
    except Exception:
        return None
    return None


def resize_jpeg(data, size, quality):
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(data))
    if im.format == "JPEG":
        im.draft("RGB", (size * 2, size * 2))  # decode at reduced size: much faster for big covers
    im = ImageOps.fit(im.convert("RGB"), (size, size), getattr(Image, "Resampling", Image).LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def parse_analysis(text):
    """Reads what ffmpeg (silencedetect + ebur128) printed: {"lufs", "lead", "tail"} in LUFS / seconds.
    Silence only counts at the very start and the very end of the track (silence inside it is left alone)."""
    total = 0.0
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if m:
        total = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    for t in re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", text):
        total = max(total, int(t[0]) * 3600 + int(t[1]) * 60 + float(t[2]))
    spans, open_at = [], None
    for kind, val in re.findall(r"silence_(start|end):\s*(-?\d+(?:\.\d+)?)", text):
        v = float(val)
        if kind == "start":
            open_at = max(0.0, v)
        elif open_at is not None:
            spans.append((open_at, v))
            open_at = None
        else:
            spans.append((0.0, v))
    if open_at is not None:
        spans.append((open_at, total or open_at))
    lead = tail = 0.0
    for a, b in spans:
        if a <= 0.05:
            lead = max(lead, b)
        if total and b >= total - 0.08:
            tail = max(tail, total - a)
    if total and lead + tail >= total * 0.9:      # (nearly) silent file: leave it alone
        lead = tail = 0.0
    lufs = None
    m = re.search(r"Integrated loudness:\s*I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", text)
    if m:
        lufs = float(m.group(1))
        if not -50.0 <= lufs <= 0.0:
            lufs = None
    return {"lufs": lufs, "lead": round(min(lead, 6.0), 2), "tail": round(min(tail, 12.0), 2)}



class MediaServer:
    """Small local-only HTTP server (127.0.0.1) for the UI: serves audio with Range support, cover
    thumbnails, waveforms, the library rows and the pages. Reachable only with a random token and only
    for files the app registered."""

    def __init__(self, cache_dir):
        self.token = secrets.token_hex(8)
        self.cache_dir = cache_dir
        self._files = {}
        self._side = {}
        self._lock = threading.Lock()
        self._ff = threading.Semaphore(2)
        self._an = threading.Semaphore(1)       # loudness / silence analysis: one at a time, it must not slow the player
        self._pil = threading.Semaphore(3)
        self.page = b""        # main UI, served on /<token>/ui
        self.mini_page = b""   # mini player, served on /<token>/mini
        self.lib = None
        self.hub = None        # accounts (remote tracks), set by Api
        srv = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_HEAD(self):
                self._handle()

            def do_GET(self):
                self._handle()

            def _reply(self, code, body=b"", ctype="text/plain", extra=None):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                if body and self.command != "HEAD":
                    self.wfile.write(body)

            def _handle(self):
                parts = urllib.parse.urlsplit(self.path)
                url_path, query = parts.path, urllib.parse.parse_qs(parts.query)
                page_hdr = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
                # the pages come from 127.0.0.1 too: audio and covers are same-origin and are not
                # blocked by Chromium/WebView2 as private-network requests
                if url_path == f"/{srv.token}/ui" and srv.page:
                    return self._reply(200, srv.page, "text/html; charset=utf-8", page_hdr)
                if url_path == f"/{srv.token}/mini" and srv.mini_page:
                    return self._reply(200, srv.mini_page, "text/html; charset=utf-8", page_hdr)
                ml = re.fullmatch(rf"/{srv.token}/lib/(dl|my)", url_path)
                if ml:
                    if not srv.lib:
                        return self._reply(404)
                    try:
                        since = int((query.get("since") or ["0"])[0])
                        gen = int((query.get("gen") or ["0"])[0])
                    except ValueError:
                        return self._reply(400)
                    return self._reply(200, srv.lib.snapshot(ml.group(1), since, gen), "application/json",
                                       {"Cache-Control": "no-store"})
                mr = re.fullmatch(rf"/{srv.token}/([si])/([0-9a-f]{{16}})", url_path)
                if mr:
                    return self._remote(mr.group(1), mr.group(2), query)
                m = re.fullmatch(rf"/{srv.token}/([actwx])/([0-9a-f]{{16}})", url_path)
                path = srv.path_of(m.group(2)) if m else None
                if not path:
                    return self._reply(404)
                try:
                    kind = m.group(1)
                    if kind == "x":
                        data = srv.analyze(path, m.group(2))
                        if not data:
                            return self._reply(404)
                        return self._reply(200, data, "application/json", {"Cache-Control": "max-age=3600"})
                    if kind == "w":
                        data = srv.wave(path, m.group(2))
                        if not data:
                            return self._reply(404)
                        return self._reply(200, data, "application/json", {"Cache-Control": "max-age=3600"})
                    if kind in "ct":
                        data = srv.cover(path, m.group(2), 600 if kind == "c" else 256)
                        if not data:
                            return self._reply(404)
                        return self._reply(200, data, "image/jpeg",
                                           {"Cache-Control": "max-age=86400" if kind == "t" else "max-age=3600"})
                    self._audio(path)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass

            def _remote(self, kind, rid, query):
                """/s/<id>: audio of a SoundCloud / YouTube Music track, relayed with Range support.
                /i/<id>: its cover picture."""
                hub = srv.hub
                if not hub:
                    return self._reply(404)
                try:
                    if kind == "i":
                        size = 600 if (query.get("s") or ["t"])[0] == "c" else 256
                        data = hub.image(rid, size)
                        if not data:
                            return self._reply(404)
                        return self._reply(200, data, "image/jpeg", {"Cache-Control": "max-age=86400"})
                    r = hub.open_stream(rid, self.headers.get("Range"))
                except Exception as e:
                    log(f"stream {rid}: {e}")
                    return self._reply(502, str(e)[:200].encode("utf-8", "replace"))
                if r[0] == "file":
                    return self._audio(r[1])
                code, hdr, chunks = r
                try:
                    self.send_response(code)
                    for k, v in hdr.items():
                        self.send_header(k, v)
                    self.send_header("Cache-Control", "no-store")
                    if "Content-Length" not in hdr:
                        self.send_header("Connection", "close")
                        self.close_connection = True
                    self.end_headers()
                    if self.command != "HEAD":
                        for chunk in chunks:
                            self.wfile.write(chunk)
                finally:
                    close = getattr(chunks, "close", None)
                    if close:
                        close()

            def _audio(self, path):
                try:
                    size = os.path.getsize(path)
                except OSError:
                    return self._reply(404)
                if size == 0:
                    return self._reply(404)
                ctype = AUDIO_EXT.get(os.path.splitext(path)[1].lower(), "application/octet-stream")
                start, end, code = 0, size - 1, 200
                m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip())
                if m and (m.group(1) or m.group(2)):
                    a, b = m.groups()
                    if a == "":
                        start = max(0, size - int(b))
                    else:
                        start = int(a)
                        if b:
                            end = min(int(b), size - 1)
                    if start >= size or start > end:
                        return self._reply(416, extra={"Content-Range": f"bytes */{size}"})
                    code = 206
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(end - start + 1))
                self.send_header("Cache-Control", "no-store")
                if code == 206:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.end_headers()
                if self.command == "HEAD":
                    return
                with open(path, "rb") as f:
                    f.seek(start)
                    left = end - start + 1
                    while left > 0:
                        chunk = f.read(min(65536, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)

        self.httpd = _QuietServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def base(self):
        return f"http://127.0.0.1:{self.port}/{self.token}"

    def register(self, path):
        fid = track_id(path)
        with self._lock:
            self._files[fid] = path
        return fid

    def path_of(self, fid):
        with self._lock:
            p = self._files.get(fid)
        return p if p and os.path.isfile(p) else None

    def wave(self, path, fid):
        """Waveform: WAVE_BARS values 0-100 (mean energy per segment), computed with ffmpeg and cached
        on disk. Returns the JSON bytes, or None if not available."""
        try:
            mt = int(os.path.getmtime(path))
        except OSError:
            return None
        cache = os.path.join(self.cache_dir, f"{fid}-{mt}.wave.json")
        try:
            with open(cache, "rb") as f:
                return f.read()
        except OSError:
            pass
        ff = find_tool("ffmpeg")
        if not ff:
            return None
        with self._ff:
            try:
                r = subprocess.run([ff, "-v", "error", "-nostdin", "-i", path, "-vn", "-ac", "1", "-ar", "8000",
                                    "-f", "s16le", "-"], capture_output=True, timeout=120,
                                   creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                return None
        raw = r.stdout[: len(r.stdout) // 2 * 2]
        if r.returncode != 0 or len(raw) // 2 < WAVE_BARS * 8:
            return None
        a = array.array("h")
        a.frombytes(raw)
        if sys.byteorder == "big":
            a.byteswap()
        n = len(a)
        means = []
        for i in range(WAVE_BARS):
            seg = a[i * n // WAVE_BARS:(i + 1) * n // WAVE_BARS]
            means.append(sum(map(abs, seg)) / len(seg) if seg else 0)
        top = max(means) or 1
        data = json.dumps([max(3, round(100 * (m / top) ** 0.8)) for m in means]).encode()
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(cache, "wb") as f:
                f.write(data)
        except OSError:
            pass
        return data

    def analyze(self, path, fid):
        """Loudness (LUFS) and the silence at the start and at the end of a track, measured with ffmpeg in one pass and
        cached on disk. JSON {"lufs": -9.3, "lead": 0.04, "tail": 2.1} (seconds), or None if not available."""
        try:
            mt = int(os.path.getmtime(path))
        except OSError:
            return None
        cache = os.path.join(self.cache_dir, f"{fid}-{mt}.ana.json")
        try:
            with open(cache, "rb") as f:
                return f.read()
        except OSError:
            pass
        ff = find_tool("ffmpeg")
        if not ff:
            return None
        with self._an:
            try:
                r = subprocess.run([ff, "-nostdin", "-hide_banner", "-v", "info", "-i", path, "-vn", "-af",
                                    "silencedetect=n=-52dB:d=0.12,ebur128=framelog=quiet", "-f", "null", "-"],
                                   capture_output=True, timeout=240, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                return None
        if r.returncode != 0:
            return None
        res = parse_analysis(r.stderr.decode("utf-8", "replace"))
        if res is None:
            return None
        data = json.dumps(res).encode()
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(cache, "wb") as f:
                f.write(data)
        except OSError:
            pass
        return data

    def _sidecar(self, path):
        d = os.path.dirname(path)
        if d in self._side:
            return self._side[d]
        found = None
        try:
            names = {n.lower(): n for n in os.listdir(d)}
            for base in SIDECAR_NAMES:
                for ext in (".jpg", ".jpeg", ".png"):
                    if base + ext in names:
                        found = os.path.join(d, names[base + ext])
                        break
                if found:
                    break
        except OSError:
            pass
        if len(self._side) > 5000:
            self._side.clear()
        self._side[d] = found
        return found

    def cover(self, path, fid, size=600):
        """Square JPEG cover (size×size): embedded picture or folder.jpg via PIL, ffmpeg as a fallback.
        Cached on disk. None if the track has no cover."""
        try:
            st = os.stat(path)
            mt = int(st.st_mtime)
        except OSError:
            return None
        base = os.path.join(self.cache_dir, f"{fid}-{mt}-{size}")
        try:
            with open(base + ".jpg", "rb") as f:
                return f.read()
        except OSError:
            pass
        if os.path.exists(base + ".none"):
            return None
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
        except OSError:
            return None
        data = None
        quality = 82 if size <= 300 else 86
        try:
            with self._pil:
                raw = embedded_art(path)
                if raw is None:
                    sc = self._sidecar(path)
                    if sc:
                        with open(sc, "rb") as f:
                            raw = f.read()
                if raw:
                    data = resize_jpeg(raw, size, quality)
        except Exception:
            data = None
        if data is None:
            data = self._cover_ffmpeg(path, base, size)
        if data:
            try:
                tmp = base + ".tmp"
                with open(tmp, "wb") as f:
                    f.write(data)
                os.replace(tmp, base + ".jpg")
            except OSError:
                pass
            return data
        try:
            open(base + ".none", "w").close()
        except OSError:
            pass
        return None

    def _cover_ffmpeg(self, path, base, size):
        ff = find_tool("ffmpeg")
        if not ff:
            return None
        tmp = base + ".ff.jpg"
        ok = False
        with self._ff:
            try:
                r = subprocess.run(
                    [ff, "-v", "error", "-y", "-i", path, "-an", "-frames:v", "1", "-vf",
                     f"scale={size}:{size}:force_original_aspect_ratio=increase,crop={size}:{size}", "-q:v", "4", tmp],
                    stdin=subprocess.DEVNULL, capture_output=True, timeout=30, creationflags=NO_WINDOW)
                ok = r.returncode == 0 and os.path.getsize(tmp) > 0
            except Exception:
                ok = False
        data = None
        if ok:
            try:
                with open(tmp, "rb") as f:
                    data = f.read()
            except OSError:
                data = None
        try:
            os.remove(tmp)
        except OSError:
            pass
        return data


def cache_size_mb(cache_dir):
    total = 0
    try:
        for e in os.scandir(cache_dir):
            if e.is_file():
                total += e.stat().st_size
    except OSError:
        pass
    return round(total / 1048576, 1)
