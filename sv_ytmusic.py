# Resona — made by aeliok · © aeliok, all rights reserved.
"""YouTube Music account (ytmusicapi with the session cookies of the Google sign-in)."""
import re
import threading
from sv_base import AuthError, PAGE, Provider, SEARCH_MAX, ServiceError, UA, _is_network_error, _log, clean
from sv_browser import BrowserLogin


# ---------- YouTube Music ----------
def parse_cookie_header(text, domain=".youtube.com"):
    out = []
    text = re.sub(r"^\s*cookie:\s*", "", text or "", flags=re.I)
    for part in text.split(";"):
        if "=" in part:
            k, v = part.strip().split("=", 1)
            if k:
                out.append({"name": k, "value": v, "domain": domain, "path": "/", "secure": True, "expires": 0})
    return out


class YouTubeMusic(BrowserLogin, Provider):
    id, name = "ytmusic", "YouTube Music"
    LOGIN_URL = ("https://accounts.google.com/ServiceLogin?service=youtube&hl=en&"
                 "continue=https%3A%2F%2Fmusic.youtube.com%2F")
    SITES = ("youtube.com", "google.com")
    REJECT_CHECK = True
    PLAIN_DONE = "YouTube Music"

    def __init__(self, hub):
        super().__init__(hub)
        self._api_obj, self._api_sig = None, None
        self._cache = {}
        self._lock = threading.Lock()

    def connected(self):
        return bool(self.cfg().get("cookies"))

    def status(self):
        s = super().status()
        s["needs_setup"] = False
        return s

    # --- sign-in: BrowserLogin opens the official page in the browser of the user ---
    @staticmethod
    def _useful(cookies):
        return [c for c in cookies if c["domain"].lstrip(".").endswith(("youtube.com", "google.com"))]

    def want(self, cookies):
        names = {c["name"] for c in cookies if c["domain"].lstrip(".").endswith("youtube.com")}
        return (("__Secure-3PAPISID" in names or "SAPISID" in names)
                and ("__Secure-3PSID" in names or "SID" in names))

    def finish(self, cookies):
        try:
            self._finish(self._useful(cookies))
        except AuthError:
            self.save({})               # not a complete sign-in yet: do not keep half of it
            raise

    def login_manual(self, text):
        cookies = parse_cookie_header(text)
        if not any(c["name"] in ("__Secure-3PAPISID", "SAPISID") for c in cookies):
            raise ServiceError("That cookie text has no sign-in in it (it should contain __Secure-3PAPISID).")
        self._finish(cookies)

    def _finish(self, cookies):
        if not any(c["name"] in ("__Secure-3PAPISID", "SAPISID") for c in cookies):
            raise ServiceError("YouTube Music did not finish signing in. Try again.")
        self.save({"cookies": cookies})
        self.expired = False
        self._api_obj = self._api_sig = None
        user, why = "YouTube Music", ""
        for i in range(4):          # the sign-in may sit behind another Google account index than the first one
            self._use_account(i)
            try:
                info = self._api().get_account_info() or {}
            except AuthError:
                raise
            except Exception as e:
                if _is_network_error(e):
                    self._use_account(0)
                    why = ""
                    break
                why = why or self._why_refused(e)
                continue
            if info.get("accountName"):
                user, why = info["accountName"], ""
                break
            why = why or "signed out"
        if why:
            names = ", ".join(sorted({c["name"] for c in cookies}))
            _log.warning("YouTube Music sign-in refused: %s · cookies: %s", why, names)
            self.save({})
            self._api_obj = None
            raise ServiceError(f"YouTube Music did not accept this sign-in ({why}). Sign in again and finish on "
                               "music.youtube.com until your library shows, or use the cookie option.")
        c = self.cfg()
        c["user"] = user
        self.save(c)

    def logout(self):
        super().logout()
        self._api_obj = self._api_sig = None
        self._cache.clear()

    def cookie_header(self):
        d = {}
        for c in self.cfg().get("cookies") or []:
            if c["domain"].lstrip(".").endswith("youtube.com") and not c["name"].startswith("ST-"):
                d[c["name"]] = c["value"]
        if "__Secure-3PAPISID" not in d and "SAPISID" in d:
            d["__Secure-3PAPISID"] = d["SAPISID"]
        return "; ".join(f"{k}={v}" for k, v in d.items())  # ST-* telemetry cookies dropped: they made the header too big (HTTP 413)

    def _make(self, headers):
        from ytmusicapi import YTMusic
        return YTMusic(headers)

    def _api(self):
        cookie = self.cookie_header()
        if not cookie:
            raise AuthError("Connect YouTube Music first.")
        au = self._authuser()
        sig = cookie + "|" + str(au)
        if self._api_obj is not None and self._api_sig == sig:
            return self._api_obj
        try:
            self._api_obj = self._make({
                "user-agent": UA, "accept": "*/*", "accept-language": "en-US,en;q=0.5",
                "content-type": "application/json", "x-goog-authuser": str(au),
                "x-origin": "https://music.youtube.com", "origin": "https://music.youtube.com",
                "authorization": "SAPISIDHASH 0_0", "cookie": cookie})
        except ImportError:
            raise ServiceError("YouTube Music needs the ytmusicapi library. Restart Resona to install it.")
        self._api_sig = sig
        return self._api_obj

    # --- several Google accounts in one browser: the cookies hold all of them, "authuser" says which one is used ---
    def _why_refused(self, err):
        """Short, secret-free reason why YouTube refused a request (HTTP status and the start of the answer)."""
        if not isinstance(err, ValueError):
            return clean(err)[:120] or "error"
        try:
            api = self._api()
            r = api._session.post("https://music.youtube.com/youtubei/v1/account/account_menu" + api.params,
                                  json=dict(api.context), headers=api.headers, cookies=api.cookies, timeout=20)
            text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text or "")).strip()[:90]
            return f"HTTP {r.status_code}: {text or 'empty answer'}"
        except Exception as e:
            return "web page, " + clean(e)[:80]

    def _use_account(self, i):
        """Remember which Google account (index) of the sign-in is used and drop the cached API object."""
        c = self.cfg()
        c["authuser"] = i
        self.save(c)
        self._api_obj = self._api_sig = None

    def _authuser(self):
        try:
            return max(0, min(9, int(self.cfg().get("authuser") or 0)))
        except (TypeError, ValueError):
            return 0

    def accounts(self):
        """The Google accounts signed in at the time of the sign-in (the ones whose cookies Resona got)."""
        cookie = self.cookie_header()
        if not cookie:
            raise AuthError("Connect YouTube Music first.")
        out = []
        for i in range(6):
            try:
                api = self._make({
                    "user-agent": UA, "accept": "*/*", "accept-language": "en-US,en;q=0.5",
                    "content-type": "application/json", "x-goog-authuser": str(i),
                    "x-origin": "https://music.youtube.com", "origin": "https://music.youtube.com",
                    "authorization": "SAPISIDHASH 0_0", "cookie": cookie})
                info = api.get_account_info() or {}
            except ImportError:
                raise ServiceError("YouTube Music needs the ytmusicapi library. Restart Resona to install it.")
            except Exception as e:
                if _is_network_error(e):
                    raise ServiceError("Network error: " + clean(e))
                break
            name = info.get("accountName") or ""
            if not name:
                break
            out.append({"index": i, "name": name, "handle": info.get("channelHandle") or "",
                        "current": i == self._authuser()})
        if not out:
            raise ServiceError("Could not read the Google accounts of this sign-in. Disconnect and sign in again.")
        return out

    def pick_account(self, index):
        try:
            i = int(index)
        except (TypeError, ValueError):
            raise ServiceError("Unknown account.")
        if not 0 <= i <= 9:
            raise ServiceError("Unknown account.")
        self._use_account(i)
        with self._lock:
            self._cache.clear()
        try:
            info = self._api().get_account_info() or {}
            c = self.cfg()
            c["user"] = info.get("accountName") or c.get("user") or "YouTube Music"
            self.save(c)
        except AuthError:
            raise
        except Exception as e:
            if _is_network_error(e):
                raise ServiceError("Network error: " + clean(e))
            self._use_account(0)
            raise ServiceError("That account could not be used. The first one is selected again.")

    def _call(self, fn, *a, **k):
        try:
            return fn(*a, **k)
        except ServiceError:
            raise
        except Exception as e:
            s = str(e)
            if _is_network_error(e):         # no connection / blocked certificate: the sign-in itself is fine
                raise ServiceError("Network error: " + clean(s))
            if isinstance(e, ValueError):          # json.JSONDecodeError: YouTube sent a web page (consent / sign-in), not data
                raise ServiceError("YouTube sent a web page instead of data. Check the connection (a VPN or proxy?) or sign in again.")
            if re.search(r"\b(401|403)\b|sign in|login|auth", s, re.I):
                self.expired = True
                raise AuthError("YouTube Music session expired. Sign in again.")
            raise ServiceError(clean(e))

    # --- library ---
    def _t(self, t):
        vid = t.get("videoId")
        if not vid or t.get("isAvailable") is False:
            return None
        th = t.get("thumbnails") or []
        cover = th[-1].get("url", "") if th else ""
        cover = re.sub(r"=w\d+-h\d+.*$", "=w544-h544-l90-rj", cover) if "googleusercontent" in cover else cover
        dur = t.get("duration_seconds") or 0
        if not dur and isinstance(t.get("duration"), str):
            try:
                dur = sum(int(x) * 60 ** i for i, x in enumerate(reversed(t["duration"].split(":"))))
            except ValueError:
                dur = 0
        return self.hub.track("ytmusic", vid, t.get("title"), ", ".join(a.get("name", "") for a in t.get("artists") or [] if a.get("name")),
                              (t.get("album") or {}).get("name", "") if isinstance(t.get("album"), dict) else "", dur, cover,
                              "https://music.youtube.com/watch?v=" + vid)

    def collections(self):
        api = self._api()
        out = [{"id": "LM", "title": "Liked Music", "count": 0, "kind": "liked"}]
        for p in self._call(api.get_library_playlists, limit=None) or []:
            pid = p.get("playlistId")
            if not pid or pid in ("LM", "SE"):
                continue
            th = p.get("thumbnails") or []
            try:
                cnt = int(str(p.get("count", "0")).replace(",", "").split()[0])
            except (ValueError, IndexError):
                cnt = 0
            out.append({"id": "pl:" + pid, "title": p.get("title") or "Playlist", "count": cnt, "kind": "playlist",
                        "cover": self.hub.cover_id(th[-1]["url"]) if th and th[-1].get("url") else ""})
        return out

    def _search(self, q):
        with self._lock:
            rows = self._cache.get("search:" + q)
        if rows is None:
            found = self._call(self._api().search, q, filter="songs", limit=SEARCH_MAX)
            rows = [r for r in (self._t(t) for t in found or []) if r]
            with self._lock:
                self._cache["search:" + q] = rows
        return rows

    def tracks(self, coll, offset=0):
        if coll.startswith("search:"):
            rows = self._search(coll[7:].strip()[:100]) if coll[7:].strip() else []
            page = rows[offset:offset + PAGE]
            return {"tracks": page, "total": len(rows), "next": offset + PAGE if offset + PAGE < len(rows) else None}
        pid = "LM" if coll == "LM" else coll[3:] if coll.startswith("pl:") else ""
        if not pid:
            raise ServiceError("Unknown collection")
        with self._lock:
            rows = self._cache.get(pid)
        if rows is None or offset == 0:
            pl = self._call(self._api().get_playlist, pid, limit=None)
            rows = [r for r in (self._t(t) for t in (pl or {}).get("tracks") or []) if r]
            with self._lock:
                self._cache[pid] = rows
        page = rows[offset:offset + PAGE]
        nxt = offset + PAGE if offset + PAGE < len(rows) else None
        return {"tracks": page, "total": len(rows), "next": nxt}

    def stream_target(self, meta):
        return {"url": "https://music.youtube.com/watch?v=" + meta["nid"], "cookies": self.cfg().get("cookies") or []}
