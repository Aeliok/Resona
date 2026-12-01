# Resona — made by aeliok · © aeliok, all rights reserved.
"""Local library: reading tags, scanning folders, the Library index."""
import hashlib
import json
import os
import re
import subprocess
import threading
import time
from rs_core import AUDIO_EXT, MAX_FILES, NO_WINDOW, SKIP_DIRS, find_tool


# ───────────────────────────── library: tags, scanning, cache ─────────────────────────────
def track_id(path):
    return hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode("utf-8")).hexdigest()[:16]


def path_key(path):
    return os.path.normcase(os.path.abspath(path))


def name_meta(path):
    """Title/artist guessed from the file name «Artist - Title» (and «01 - Title»)."""
    base = os.path.splitext(os.path.basename(path))[0]
    artist, title = "", base
    if " - " in base:
        a, t = (x.strip() for x in base.split(" - ", 1))
        if t and not a.isdigit():
            artist, title = a, t
        elif t:
            title = t
    return title or base, artist


def _first(tags, key):
    v = tags.get(key)
    if not v:
        return ""
    v = v[0] if isinstance(v, (list, tuple)) else v
    return str(v).strip()


def read_tags(path):
    """Tags and audio info through mutagen: dict(title, artist, album, year, genre, dur, br, sr); {} if unreadable."""
    try:
        import mutagen
    except ImportError:
        return read_tags_ffprobe(path)
    try:
        f = mutagen.File(path, easy=True)
        if f is None:
            return {}
        tags = f.tags or {}
        info = f.info
        year = re.match(r"\d{4}", _first(tags, "date") or _first(tags, "year") or "")
        return {"title": _first(tags, "title"),
                "artist": _first(tags, "artist") or _first(tags, "albumartist"),
                "album": _first(tags, "album"), "year": int(year.group(0)) if year else 0,
                "genre": _first(tags, "genre"),
                "dur": round(float(getattr(info, "length", 0) or 0), 1),
                "br": int(round((getattr(info, "bitrate", 0) or 0) / 1000)),
                "sr": int(getattr(info, "sample_rate", 0) or 0)}
    except Exception:
        return {}


_FFPROBE_SEM = threading.Semaphore(2)


def read_tags_ffprobe(path):
    ff = find_tool("ffprobe")
    if not ff:
        return {}
    try:
        with _FFPROBE_SEM:
            r = subprocess.run([ff, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path], capture_output=True, timeout=30, creationflags=NO_WINDOW,
                               stdin=subprocess.DEVNULL)
        j = json.loads(r.stdout or b"{}")
        fmt = j.get("format") or {}
        tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
        st = next((s for s in j.get("streams") or [] if s.get("codec_type") == "audio"), {})
        year = re.match(r"\d{4}", tags.get("date", "") or tags.get("year", ""))
        return {"title": tags.get("title", "").strip(), "artist": (tags.get("artist") or tags.get("album_artist", "")).strip(),
                "album": tags.get("album", "").strip(), "year": int(year.group(0)) if year else 0,
                "genre": tags.get("genre", "").strip(), "dur": round(float(fmt.get("duration") or 0), 1),
                "br": int(round(float(fmt.get("bit_rate") or 0) / 1000)), "sr": int(st.get("sample_rate") or 0)}
    except Exception:
        return {}


def read_track(path):
    """Quick card of one file (used right after a download)."""
    t = read_tags(path)
    nt, na = name_meta(path)
    return {"id": track_id(path), "file": os.path.basename(path), "title": t.get("title") or nt,
            "artist": t.get("artist") or na}


def iter_audio(folders, recursive):
    """Yields (path, size, mtime_ns, ctime, mtime, folder_index) for every audio file."""
    count = 0
    for di, root in enumerate(folders):
        stack = [root]
        while stack:
            d = stack.pop()
            try:
                it = os.scandir(d)
            except OSError:
                continue
            with it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            n = e.name.lower()
                            if recursive and not n.startswith(".") and not n.startswith("$") and n not in SKIP_DIRS:
                                stack.append(e.path)
                        elif os.path.splitext(e.name)[1].lower() in AUDIO_EXT and e.is_file():
                            st = e.stat()
                            yield e.path, st.st_size, st.st_mtime_ns, st.st_ctime, st.st_mtime, di
                            count += 1
                            if count >= MAX_FILES:
                                return
                    except OSError:
                        continue


def iter_files(files):
    """Like iter_audio, for an explicit list of (path, added_timestamp): used by the "Downloaded" tab."""
    for path, added in files:
        try:
            if os.path.splitext(path)[1].lower() not in AUDIO_EXT:
                continue
            st = os.stat(path)
            if not os.path.isfile(path):
                continue
            yield path, st.st_size, st.st_mtime_ns, added or st.st_ctime, st.st_mtime, 0
        except OSError:
            continue


class Library:
    """Scans folders fast (file names + cached tags) and then reads the missing tags in the background.
    The page fetches the rows from the local server as compact JSON (see snapshot)."""
    COLS = ["id", "title", "artist", "album", "ext", "dur", "size", "mtime", "ctime", "year", "genre", "br", "sr",
            "fav", "pc", "lp", "dir"]

    def __init__(self, media, cache_file, get_favs, get_plays):
        self.media = media
        self.cache_file = cache_file
        self.get_favs = get_favs
        self.get_plays = get_plays
        self.kinds = {}
        self.meta = {}
        self._lock = threading.RLock()
        self._load_meta()

    # --- cache of tags, keyed by (path, mtime, size) ---
    def _load_meta(self):
        try:
            with open(self.cache_file, encoding="utf-8") as f:
                j = json.load(f)
            if j.get("v") == 1 and isinstance(j.get("m"), dict):
                self.meta = j["m"]
        except (OSError, ValueError):
            self.meta = {}

    def _save_meta(self):
        try:
            os.makedirs(os.path.dirname(self.cache_file), exist_ok=True)
            if len(self.meta) > 120000:
                self.meta = {}
            tmp = self.cache_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"v": 1, "m": self.meta}, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, self.cache_file)
        except OSError:
            pass

    # --- scanning ---
    def scan(self, kind, folders, recursive, files=None):
        files = list(iter_files(files) if files is not None else iter_audio(folders, recursive))
        with self._lock:
            old = self.kinds.get(kind)
            gen = (old["gen"] + 1) if old else 1
            ver = (old["ver"] + 1) if old else 1
            rows, pending = {}, []
            for path, size, mt, ct, mts, di in files:
                fid = self.media.register(path) if self.media else track_id(path)
                title, artist = name_meta(path)
                r = {"id": fid, "path": path, "key": path_key(path), "file": os.path.basename(path),
                     "title": title, "artist": artist, "album": "", "ext": os.path.splitext(path)[1].lower().lstrip("."),
                     "dur": 0, "size": size, "mtime": int(mts), "ctime": int(ct), "year": 0, "genre": "", "br": 0,
                     "sr": 0, "dir": di, "ver": ver, "mt": mt}
                m = self.meta.get(path)
                if m and m[0] == mt and m[1] == size:
                    self._apply(r, m)
                else:
                    pending.append(path)
                rows[path] = r
            st = {"rows": rows, "dirs": list(folders), "ver": ver, "gen": gen, "scan": bool(pending),
                  "done": 0, "total": len(pending)}
            self.kinds[kind] = st
        if pending:
            threading.Thread(target=self._worker, args=(kind, gen, pending), daemon=True).start()
        return {"n": len(rows), "pending": len(pending), "gen": gen}

    @staticmethod
    def _apply(r, m):
        r["title"] = m[2] or r["title"]
        r["artist"] = m[3] or r["artist"]
        r["album"], r["year"], r["genre"], r["dur"], r["br"], r["sr"] = m[4], m[5], m[6], m[7], m[8], m[9]

    def _worker(self, kind, gen, pending):
        done = 0
        for path in pending:
            with self._lock:
                st = self.kinds.get(kind)
                if not st or st["gen"] != gen:
                    return
                r = st["rows"].get(path)
            if r is not None:
                t = read_tags(path)
                m = [r["mt"], r["size"], t.get("title", ""), t.get("artist", ""), t.get("album", ""), t.get("year", 0),
                     t.get("genre", ""), t.get("dur", 0), t.get("br", 0), t.get("sr", 0)]
                with self._lock:
                    st = self.kinds.get(kind)
                    if not st or st["gen"] != gen:
                        return
                    self.meta[path] = m
                    self._apply(r, m)
                    st["ver"] += 1
                    r["ver"] = st["ver"]
            done += 1
            if done % 25 == 0:
                with self._lock:
                    st = self.kinds.get(kind)
                    if st and st["gen"] == gen:
                        st["done"] = done
                time.sleep(0.002)  # let the UI thread breathe
        with self._lock:
            st = self.kinds.get(kind)
            if st and st["gen"] == gen:
                st["done"], st["scan"] = done, False
        self._save_meta()

    # --- what the page gets ---
    def snapshot(self, kind, since=0, gen=0):
        favs, plays = self.get_favs(), self.get_plays()
        with self._lock:
            st = self.kinds.get(kind)
            if not st:
                return json.dumps({"gen": 0, "v": 0, "scan": False, "full": True, "dirs": [], "cols": self.COLS,
                                   "rows": []}).encode()
            full = (gen != st["gen"]) or since <= 0
            rows = []
            for r in st["rows"].values():
                if full or r["ver"] > since:
                    pc, lp = plays.get(r["key"], (0, 0))
                    rows.append([r["id"], r["title"], r["artist"], r["album"], r["ext"], r["dur"], r["size"],
                                 r["mtime"], r["ctime"], r["year"], r["genre"], r["br"], r["sr"],
                                 1 if (r["key"] in favs or r["file"] in favs) else 0, pc, lp, r["dir"]])
            out = {"gen": st["gen"], "v": st["ver"], "scan": st["scan"], "done": st["done"], "total": st["total"],
                   "full": full, "dirs": st["dirs"], "cols": self.COLS, "rows": rows}
        return json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
