# Resona — made by aeliok · © aeliok, all rights reserved.
"""SoundCloud account: sign-in token, likes, playlists, search."""
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from sv_base import AuthError, PAGE, Provider, SEARCH_MAX, ServiceError, http_json, http_text
from sv_browser import BrowserLogin


# ---------- SoundCloud ----------
class SoundCloud(BrowserLogin, Provider):
    id, name = "soundcloud", "SoundCloud"
    API = "https://api-v2.soundcloud.com"
    WEB = "https://soundcloud.com"
    LOGIN_URL = "https://soundcloud.com/signin"
    SITES = ("soundcloud.com",)
    REJECT_CHECK = True                 # "Continue with Google" opens a Google page that can refuse the DevTools window

    def __init__(self, hub):
        super().__init__(hub)
        self._cursor = {}
        self._lock = threading.Lock()

    def connected(self):
        c = self.cfg()
        return bool(c.get("token") or (c.get("public") and c.get("uid")))

    def status(self):
        s = super().status()
        c = self.cfg()
        s["needs_setup"] = False
        s["public"] = bool(c.get("public") and not c.get("token"))
        return s

    # --- sign-in: BrowserLogin opens the official page in the browser of the user ---
    def want(self, cookies):
        return any(c["name"] == "oauth_token" and c["value"] for c in cookies)

    def finish(self, cookies):
        try:
            self._finish(next(c["value"] for c in cookies if c["name"] == "oauth_token" and c["value"]))
        except AuthError:
            self.save({})               # SoundCloud also hands guests a token: do not keep one that is not signed in
            raise

    def login_manual(self, text):
        t = (text or "").strip()
        link = re.search(r"(?:^|//)(?:www\.|m\.)?soundcloud\.com/([\w\-]+)(?:[/?#].*)?$", t)
        if link:
            return self._public_profile(link.group(1))
        m = re.search(r"oauth_token=([^;\s]+)", t)
        tok = m.group(1) if m else t.strip().strip('"')
        if not re.fullmatch(r"[\w.\-~+/=%]{12,}", tok):
            raise ServiceError("Paste your profile link (soundcloud.com/your-name) or the oauth_token value.")
        self._finish(tok)

    def _public_profile(self, handle):
        """No sign-in: the public likes and playlists of a profile are readable with the site's own client id."""
        try:
            j = http_json(self.API + "/resolve?" + urllib.parse.urlencode(
                {"url": f"{self.WEB}/{handle}", "client_id": self.client_id()}))
        except ServiceError as e:
            if e.status == 404:
                raise ServiceError("SoundCloud does not know that profile. Check the link.")
            raise
        if not isinstance(j, dict) or j.get("kind") != "user" or not j.get("id"):
            raise ServiceError("That link is not a SoundCloud profile (it looks like soundcloud.com/your-name).")
        c = self.cfg()
        self.save({"client_id": c.get("client_id", ""), "public": True, "uid": j["id"],
                   "user": j.get("username") or handle})
        self.expired = False

    def _finish(self, token):
        self.save({"token": token})
        self.expired = False
        me = self._get("/me")
        c = self.cfg()
        c.update(uid=me.get("id"), user=me.get("username") or me.get("permalink") or "SoundCloud")
        self.save(c)

    # --- API ---
    def client_id(self, force=False):
        c = self.cfg()
        if c.get("client_id") and not force:
            return c["client_id"]
        page = http_text(self.WEB + "/")
        for src in reversed(re.findall(r'<script[^>]+src="([^"]+)"', page)):
            try:
                js = http_text(src)
            except Exception:
                continue
            m = re.search(r'client_id\s*:\s*"([0-9a-zA-Z]{32})"', js)
            if m:
                c = self.cfg()
                c["client_id"] = m.group(1)
                self.save(c)
                return m.group(1)
        raise ServiceError("Could not reach SoundCloud (no client id found).")

    def _get(self, path_or_url, params=None):
        c = self.cfg()
        tok = c.get("token")
        if not tok and not (c.get("public") and c.get("uid")):
            raise AuthError("Connect SoundCloud first.")
        for attempt in (0, 1):
            q = dict(params or {})
            if path_or_url.startswith("http"):
                u = urllib.parse.urlsplit(path_or_url)
                q = {**dict(urllib.parse.parse_qsl(u.query)), **q}
                base = u._replace(query="").geturl()
            else:
                base = self.API + path_or_url
            q["client_id"] = self.client_id(force=attempt == 1)
            try:
                return http_json(base + "?" + urllib.parse.urlencode(q),
                                 headers={"Authorization": "OAuth " + tok} if tok else None)
            except ServiceError as e:
                if e.status in (401, 403) and attempt == 0:
                    continue          # maybe the client id rotated: fetch a fresh one and retry
                if e.status in (401, 403):
                    self.expired = True
                    raise AuthError("SoundCloud session expired. Sign in again.")
                raise

    def _t(self, t):
        if not t or not t.get("id"):
            return None
        art = t.get("artwork_url") or (t.get("user") or {}).get("avatar_url") or ""
        art = re.sub(r"-(large|t\d+x\d+|crop|badge|small|tiny|mini)\.", "-t500x500.", art)
        return self.hub.track("soundcloud", str(t["id"]), t.get("title"), (t.get("user") or {}).get("username", ""),
                              "", (t.get("duration") or 0) / 1000, art, t.get("permalink_url") or "")

    def _fill(self, items):
        """Some entries come as stubs (just an id): load their details in batches."""
        stubs = [i for i in items if isinstance(i, dict) and i.get("id") and not i.get("title")]
        if not stubs:
            return items
        full = {}
        for k in range(0, len(stubs), 30):
            ids = ",".join(str(s["id"]) for s in stubs[k:k + 30])
            try:
                for t in self._get("/tracks", {"ids": ids}) or []:
                    full[t["id"]] = t
            except ServiceError:
                pass
        return [full.get(i.get("id"), i) if isinstance(i, dict) and not i.get("title") else i for i in items]

    def collections(self):
        uid = self.cfg().get("uid")
        if not uid:
            self._finish(self.cfg().get("token", ""))
            uid = self.cfg().get("uid")
        out = [{"id": "likes", "title": "Liked tracks", "count": 0, "kind": "liked"}]
        seen = set()
        for path, kind in ((f"/users/{uid}/playlists", "playlist"), (f"/users/{uid}/playlist_likes", "liked playlist")):
            url, params, n = path, {"limit": 50, "linked_partitioning": 1}, 0
            try:
                while url and n < 20:
                    j = self._get(url, params)
                    params = None
                    for e in j.get("collection") or []:
                        p = e.get("playlist") or e
                        if not p or not p.get("id") or p["id"] in seen:
                            continue
                        seen.add(p["id"])
                        out.append({"id": f"pl:{p['id']}", "title": p.get("title") or "Playlist",
                                    "count": p.get("track_count") or 0, "kind": kind,
                                    "owner": (p.get("user") or {}).get("username", ""),
                                    "cover": self.hub.cover_id(re.sub(r"-(large|t\d+x\d+)\.", "-t500x500.", p["artwork_url"]))
                                    if p.get("artwork_url") else ""})
                    url, n = j.get("next_href"), n + 1
            except AuthError:
                raise
            except ServiceError:
                continue
        return out

    def tracks(self, coll, offset=0):
        uid = self.cfg().get("uid")
        if coll == "likes":
            key = (coll, offset)
            with self._lock:
                href = self._cursor.get(key)
            if offset and not href:
                # random access is not possible with cursors: replay from the start up to this offset
                off, href = 0, None
                while off < offset:
                    r = self.tracks(coll, off)
                    if r["next"] is None:
                        return {"tracks": [], "total": off, "next": None}
                    off = r["next"]
                with self._lock:
                    href = self._cursor.get(key)
            j = self._get(href or f"/users/{uid}/likes", None if href else {"limit": 50, "linked_partitioning": 1})
            coll_items = j.get("collection") or []
            tr = [e.get("track") for e in coll_items if e.get("track")]
            rows = [self._t(t) for t in self._fill(tr)]
            nxt = j.get("next_href")
            n = len(coll_items)
            if nxt:
                with self._lock:
                    self._cursor[(coll, offset + n)] = nxt
            return {"tracks": [r for r in rows if r and r["title"]], "total": 0, "next": offset + n if nxt and n else None}
        if coll.startswith("search:"):
            q = coll[7:].strip()[:100]
            if not q:
                return {"tracks": [], "total": 0, "next": None}
            j = self._get("/search/tracks", {"q": q, "limit": PAGE, "offset": offset})
            items = j.get("collection") or []
            rows = [self._t(t) for t in items]
            return {"tracks": [r for r in rows if r and r["title"]], "total": 0,
                    "next": offset + len(items) if len(items) >= PAGE and offset + PAGE < SEARCH_MAX else None}
        if coll.startswith("pl:"):
            j = self._get(f"/playlists/{coll[3:]}", {"representation": "full"})
            tr = self._fill(j.get("tracks") or [])
            rows = [self._t(t) for t in tr[offset:]]
            return {"tracks": [r for r in rows if r and r["title"]], "total": len(tr), "next": None}
        raise ServiceError("Unknown collection")

    def stream_target(self, meta):
        t = {"url": meta.get("web") or f"https://api.soundcloud.com/tracks/{meta['nid']}"}
        tok = self.cfg().get("token")
        if tok:
            t["opts"] = {"username": "oauth", "password": tok}
        return t
