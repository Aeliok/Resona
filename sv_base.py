# Resona — made by aeliok · © aeliok, all rights reserved.
"""Shared by the accounts: errors, encrypted storage (Vault), HTTP helpers, browser detection and the Provider base class."""
import base64
import json
import logging
import os
import re
import shutil
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request


IS_WIN = os.name == "nt"
_log = logging.getLogger("resona.signin")      # warnings of the sign-in end up in the Debug report
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
PAGE = 50                      # tracks per page sent to the UI
SEARCH_MAX = 150               # most results of one search in a service
SPEC_TTL = 20 * 60             # a resolved stream address is reused for 20 minutes
KEEP_STREAM_FILES = 24         # segmented tracks downloaded to the cache: keep this many
MIME = {"m4a": "audio/mp4", "mp4": "audio/mp4", "mp3": "audio/mpeg", "webm": "audio/webm", "opus": "audio/ogg",
        "ogg": "audio/ogg", "aac": "audio/aac", "flac": "audio/flac", "wav": "audio/wav"}


class ServiceError(Exception):
    """Something went wrong with a service (message is meant for the user)."""

    def __init__(self, msg, status=0, auth=False):
        super().__init__(msg)
        self.status, self.auth = status, auth


class AuthError(ServiceError):
    """The saved sign-in is no longer valid: the user has to sign in again."""

    def __init__(self, msg="Your session expired. Sign in again."):
        super().__init__(msg, 401, True)


_NET_WORDS = re.compile(r"ssl|certificate|max retries|connection|timed out|timeout|name or service|getaddrinfo|"
                        r"temporary failure|unreachable|proxy|reset by peer|remote end closed|eof occurred", re.I)


def _is_network_error(e):
    """True for 'the internet / a certificate / a proxy is the problem', never for 'Google refused the session'."""
    if isinstance(e, (OSError, TimeoutError, ConnectionError)):
        return True
    cur, n = e, 0
    while cur is not None and n < 6:                  # requests wraps the real error several levels deep
        if isinstance(cur, OSError):
            return True
        cur, n = (cur.__cause__ or cur.__context__), n + 1
    s = str(e)
    return bool(_NET_WORDS.search(s)) and not re.search(r"\b(401|403)\b", s)


def clean(e):
    s = " ".join(re.sub(r"\x1b\[[0-9;]*m", "", str(e)).split())
    s = re.sub(r"^ERROR:\s*", "", s)
    return (s[:177] + "…") if len(s) > 180 else (s or "Unknown error")


def use_system_certificates():
    """Trust what Windows trusts (corporate / antivirus root certificates, intermediates fetched by Windows)."""
    try:
        import truststore
        truststore.inject_into_ssl()
        return True
    except Exception:
        return False


# ───────────────────────────── encrypted storage ─────────────────────────────
def _dpapi(data, protect):
    """Windows DPAPI: only the same Windows user can decrypt what was protected."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    crypt, kernel = ctypes.windll.crypt32, ctypes.windll.kernel32
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                   wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    src, out = Blob(len(data), buf), Blob()
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel.LocalFree(out.pbData)


class Vault:
    """services.dat: {service: {...}} stored encrypted. Reads are cached, writes are atomic."""

    def __init__(self, path):
        self.path = path
        self._lock = threading.RLock()
        self._data = None

    def _read(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                j = json.load(f)
            raw = base64.b64decode(j["data"])
            if j.get("enc") == "dpapi":
                raw = _dpapi(raw, False)
            d = json.loads(raw.decode("utf-8"))
            return d if isinstance(d, dict) else {}
        except Exception as e:
            if os.path.exists(self.path):          # never lose the sign-ins silently: keep a copy of what could not be read
                _log.warning("services.dat could not be read (%s: %s)", type(e).__name__, e)
                try:
                    shutil.copyfile(self.path, self.path + ".unreadable")
                except OSError:
                    pass
            return {}

    def all(self):
        with self._lock:
            if self._data is None:
                self._data = self._read()
            return self._data

    def get(self, key):
        with self._lock:
            return dict(self.all().get(key) or {})

    def put(self, key, value):
        with self._lock:
            d = self.all()
            if value:
                d[key] = value
            else:
                d.pop(key, None)
            raw = json.dumps(d, ensure_ascii=False).encode("utf-8")
            enc = "plain"
            if IS_WIN:
                try:
                    raw, enc = _dpapi(raw, True), "dpapi"
                except Exception:
                    enc = "plain"
            tmp = self.path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"v": 1, "enc": enc, "data": base64.b64encode(raw).decode()}, f)
                if not IS_WIN:
                    os.chmod(tmp, 0o600)
                os.replace(tmp, self.path)
            except OSError as e:
                raise ServiceError("Could not save the sign-in: " + clean(e))


# ───────────────────────────── http ─────────────────────────────
def http_json(url, headers=None, data=None, method=None, timeout=25, retries=1):
    h = {"User-Agent": UA, "Accept": "application/json"}
    h.update(headers or {})
    body = None
    if data is not None:
        if isinstance(data, (dict, list)) and h.get("Content-Type") == "application/json":
            body = json.dumps(data).encode()
        elif isinstance(data, dict):
            body = urllib.parse.urlencode(data).encode()
            h.setdefault("Content-Type", "application/x-www-form-urlencoded")
        else:
            body = data
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=body, headers=h, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
            return json.loads(raw.decode("utf-8", "replace")) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            try:
                txt = e.read().decode("utf-8", "replace")
            except Exception:
                txt = ""
            try:
                j = json.loads(txt)
            except ValueError:
                j = {}
            if e.code == 429 and attempt < retries:
                try:
                    wait = min(8, max(1, int(e.headers.get("Retry-After", "2"))))
                except (TypeError, ValueError):
                    wait = 2
                time.sleep(wait)
                continue
            if e.code >= 500 and attempt < retries:
                time.sleep(1)
                continue
            err = j.get("error") if isinstance(j, dict) else None
            msg = (err.get("message") if isinstance(err, dict) else err) or (j.get("error_description") if isinstance(j, dict) else None) \
                or (j.get("message") if isinstance(j, dict) else None) or f"HTTP {e.code}"
            ex = ServiceError(clean(msg), e.code)
            ex.body = j
            try:
                ex.retry_after = int(e.headers.get("Retry-After", "0"))
            except (TypeError, ValueError, AttributeError):
                ex.retry_after = 0
            raise ex
        except (urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError) as e:
            last = e
            if attempt < retries:
                time.sleep(1)
                continue
    why = getattr(last, "reason", last)
    msg = "Network error: " + clean(why)
    if re.search(r"CERTIFICATE_VERIFY_FAILED|certificate", str(why), re.I):
        msg = clean("Network error: a security certificate was not accepted (an antivirus or network filter may be inspecting secure connections). " + str(why))
    raise ServiceError(msg)


def http_text(url, headers=None, timeout=20):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def open_in_browser(url):
    """Opens a web address in the default web browser of the user."""
    if not str(url).startswith(("https://", "http://")):
        return False
    if IS_WIN:
        try:
            os.startfile(url)           # the Windows default for https:// links
            return True
        except OSError:
            pass
    try:
        import webbrowser
        return bool(webbrowser.open(url))
    except Exception:
        return False


_CHROMIUM = ("chrome", "msedge", "edge", "brave", "vivaldi", "opera", "chromium", "yandex", "whale")


def default_browser():
    """('chromium' | 'firefox' | '', path of the program) of the default web browser."""
    forced = os.environ.get("RESONA_BROWSER")           # tests only: "chromium:/path/to/browser"
    if forced:
        kind, _, path = forced.partition(":")
        return kind, path
    if not IS_WIN:
        return "", ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations"
                            r"\UrlAssociations\https\UserChoice") as k:
            prog = winreg.QueryValueEx(k, "ProgId")[0]
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog + r"\shell\open\command") as k:
            cmd = winreg.QueryValueEx(k, "")[0]
    except OSError:
        return "", ""
    m = re.match(r'\s*"([^"]+)"', cmd) or re.match(r"\s*(\S+\.exe)", cmd, re.I)
    exe = m.group(1) if m else ""
    low = (prog + " " + os.path.basename(exe)).lower()
    if "firefox" in low:
        return "firefox", exe
    if exe and os.path.isfile(exe) and any(x in low for x in _CHROMIUM):
        return "chromium", exe
    return "", exe


def firefox_cookies(suffixes):
    """Cookies of the given sites from Firefox's cookie store (Firefox keeps them unencrypted)."""
    import glob
    import shutil
    import sqlite3
    import tempfile
    base = os.environ.get("RESONA_FIREFOX_PROFILES") or os.path.join(
        os.environ.get("APPDATA", ""), "Mozilla", "Firefox", "Profiles")
    dbs = sorted(glob.glob(os.path.join(base, "*", "cookies.sqlite")), key=os.path.getmtime, reverse=True)
    out = []
    for db in dbs[:4]:
        tmp = tempfile.mkdtemp(prefix="resona-ff-")
        try:
            for ext in ("", "-wal", "-shm"):
                if os.path.isfile(db + ext):
                    shutil.copyfile(db + ext, os.path.join(tmp, "cookies.sqlite" + ext))
            con = sqlite3.connect(os.path.join(tmp, "cookies.sqlite"))
            try:
                for name, value, host, path, exp, sec in con.execute(
                        "SELECT name, value, host, path, expiry, isSecure FROM moz_cookies"):
                    if str(host).lstrip(".").endswith(tuple(suffixes)):
                        out.append({"name": name, "value": value, "domain": host, "path": path or "/",
                                    "secure": bool(sec), "expires": int(exp or 0) // (1000 if (exp or 0) > 10 ** 11 else 1)})
            finally:
                con.close()
        except Exception:
            pass
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if out:
            break
    return out


# ───────────────────────────── providers ─────────────────────────────
class Provider:
    id = name = ""
    parallel = False

    def __init__(self, hub):
        self.hub = hub
        self.expired = False
        self._flow_lock = threading.Lock()

    def cfg(self):
        return self.hub.vault.get(self.id)

    def save(self, d):
        self.hub.vault.put(self.id, d)

    def connected(self):
        return False

    def status(self):
        c = self.cfg()
        return {"id": self.id, "name": self.name, "connected": self.connected() and not self.expired,
                "expired": bool(self.expired and self.connected()), "user": c.get("user", ""),
                "parallel": self.parallel}

    def logout(self):
        self.save({})
        self.expired = False
