# Resona — made by aeliok · © aeliok, all rights reserved.
"""Sign-in windows: Resona's own window, the browser driven through DevTools, a normal window, and the BrowserLogin flow."""
import base64
import hashlib
from http.cookies import SimpleCookie
import json
import os
import re
import socket
import struct
import threading
import time
from sv_base import AuthError, IS_WIN, ServiceError, _log, clean, default_browser, firefox_cookies, open_in_browser


class _WS:
    """Just enough of a WebSocket client to talk to the DevTools port of the browser."""
    GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    def __init__(self, port, path, timeout=15):
        s = socket.create_connection(("127.0.0.1", port), timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        s.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = s.recv(4096)
            if not chunk:
                raise OSError("the browser closed the connection")
            buf += chunk
        head, _, rest = buf.partition(b"\r\n\r\n")
        want = base64.b64encode(hashlib.sha1((key + self.GUID).encode()).digest())
        if b" 101 " not in head.split(b"\r\n")[0] or want not in head:
            raise OSError("the browser refused the connection")
        self.s, self.buf = s, rest
        self.n = 0

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.s.recv(65536)
            if not chunk:
                raise OSError("the browser closed the connection")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _send(self, op, data):
        n = len(data)
        head = bytes([0x80 | op])
        head += bytes([0x80 | n]) if n < 126 else (bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536
                                                    else bytes([0x80 | 127]) + struct.pack(">Q", n))
        mask = os.urandom(4)
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        msg, op0 = b"", 1
        while True:
            b0, b1 = self._read(2)
            op, ln = b0 & 0x0F, b1 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self._read(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self._read(8))[0]
            data = self._read(ln)
            if op == 8:
                raise OSError("the browser was closed")
            if op == 9:
                self._send(10, data)
                continue
            if op == 10:
                continue
            if op in (1, 2):
                op0 = op
            msg += data
            if b0 & 0x80:
                return msg.decode("utf-8", "replace") if op0 == 1 else msg

    def call(self, method, params=None):
        self.n += 1
        mid = self.n
        self._send(1, json.dumps({"id": mid, "method": method, "params": params or {}}).encode())
        while True:
            m = json.loads(self.recv())
            if m.get("id") == mid:
                if "error" in m:
                    raise ServiceError(str((m["error"] or {}).get("message") or "The browser reported an error."))
                return m.get("result") or {}

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


_REJECTED_URL = re.compile(r"/signin/[\w/.-]*rejected", re.I)


def _rejected_page(t):
    """Is this DevTools target the page that Google shows when it refuses a browser?"""
    if t.get("type") != "page":
        return False
    title = str(t.get("title") or "").lower().replace("\u2019", "'")
    return bool(_REJECTED_URL.search(str(t.get("url") or ""))) or title.startswith("couldn't sign you in")


def cookies_to_list(raw):
    """Cookies as returned by pywebview (SimpleCookie objects), http.cookiejar cookies or plain dicts → list of dicts."""
    out = []
    for c in raw or []:
        try:
            if isinstance(c, SimpleCookie):
                for name, m in c.items():
                    out.append({"name": name, "value": m.value, "domain": m["domain"] or "", "path": m["path"] or "/",
                                "secure": bool(m["secure"]), "expires": 0})
                continue
            if isinstance(c, dict):
                d = dict(c)
            else:
                d = {"name": c.name, "value": c.value, "domain": c.domain or "", "path": c.path or "/",
                     "secure": bool(c.secure), "expires": c.expires or 0}
            if d.get("name") is not None:
                d.setdefault("domain", "")
                d.setdefault("path", "/")
                d["value"] = str(d.get("value", ""))
                out.append(d)
        except Exception:
            continue
    return out


class AppWindow:
    """The sign-in page in a window of Resona itself (the web view the app already uses): no other browser, no debugging port.
    `make(url, on_closed)` is given by the app and returns that window."""

    def __init__(self, make):
        self._make = make
        self._win = None
        self._closed = threading.Event()

    def start(self, exe, url):
        self._win = self._make(url, self._closed.set)

    def _open(self):
        if self._closed.is_set() or self._win is None:
            raise ServiceError("The sign-in window was closed before the sign-in was finished.")
        return self._win

    def cookies(self):
        try:
            return cookies_to_list(self._open().get_cookies())
        except ServiceError:
            raise
        except Exception as e:
            raise ServiceError("Resona could not read the sign-in window: " + str(e))

    def _url(self):
        try:
            return str(self._open().get_current_url() or "")
        except Exception:
            return ""

    def rejected(self):
        return _rejected_page({"type": "page", "url": self._url()})

    def pages(self):
        return [re.sub(r"[?#].*$", "", self._url())[:120]]

    def close(self):
        win, self._win = self._win, None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass


def _mode_pref(home, sid):
    """Which sign-in method worked for this service on this PC: '' (the default one) or 'plain'."""
    try:
        with open(os.path.join(home, "signin-method.json"), encoding="utf-8") as f:
            return str(json.load(f).get(sid, ""))
    except (OSError, ValueError, AttributeError):
        return ""


def _set_mode_pref(home, sid, mode):
    try:
        p = os.path.join(home, "signin-method.json")
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        if not isinstance(d, dict):
            d = {}
        if mode:
            d[sid] = mode
        else:
            d.pop(sid, None)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except OSError:
        pass


class BrowserWindow:
    """The user's own Chromium-based browser (Chrome, Edge, Brave, Opera, Vivaldi...) opened on a sign-in page with a
    clean private profile. Resona asks that browser (DevTools protocol, local port) for the cookies of the sign-in,
    which works even though the browser encrypts the cookie files of normal profiles. The profile is deleted again."""

    def __init__(self, home):
        self.profile = os.path.join(home, "browser-login")
        self.proc = self.ws = None

    def start(self, exe, url, fresh=True, hidden=False):
        """fresh=False keeps the profile (to read what a PlainWindow left in it); hidden=True: no window at all."""
        import shutil
        import subprocess
        if fresh:
            shutil.rmtree(self.profile, ignore_errors=True)
        os.makedirs(self.profile, exist_ok=True)
        try:
            os.remove(os.path.join(self.profile, "DevToolsActivePort"))
        except OSError:
            pass
        extra = os.environ.get("RESONA_BROWSER_ARGS", "").split()      # tests only (headless, no sandbox)
        args = [exe, f"--user-data-dir={self.profile}", "--remote-debugging-port=0", "--remote-allow-origins=*",
                "--no-first-run", "--no-default-browser-check", *(["--headless=new"] if hidden else []), *extra, url]
        self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
        port_file, end, port, path = os.path.join(self.profile, "DevToolsActivePort"), time.time() + 25, 0, ""
        while time.time() < end and not path:
            try:
                with open(port_file, encoding="utf-8") as f:
                    lines = f.read().split("\n")
                port, path = int(lines[0]), lines[1].strip()
            except (OSError, ValueError, IndexError):
                path = ""
            if not path:
                if self.proc.poll() not in (None, 0):
                    break
                time.sleep(0.15)
        if not path:
            self.close()
            raise ServiceError("The browser did not open the sign-in window.")
        try:
            self.ws = _WS(port, path)
        except OSError as e:
            self.close()
            raise ServiceError("Could not talk to the browser: " + str(e))

    def cookies(self):
        r = self.ws.call("Storage.getCookies")
        return [{"name": c.get("name", ""), "value": str(c.get("value", "")), "domain": c.get("domain", ""),
                 "path": c.get("path", "/"), "secure": bool(c.get("secure")),
                 "expires": int(max(0, c.get("expires") or 0))} for c in r.get("cookies", [])]

    def alive(self):
        try:
            self.ws.call("Browser.getVersion")
            return True
        except Exception:
            return False

    def _pages(self):
        try:
            return [t for t in self.ws.call("Target.getTargets").get("targetInfos", []) if t.get("type") == "page"]
        except Exception:
            return []

    def rejected(self):
        """Is a page showing the message of Google that refuses this browser ("Couldn't sign you in")?"""
        return any(_rejected_page(t) for t in self._pages())

    def pages(self):
        """Where the open pages are, without the query part (for the log)."""
        return [re.sub(r"[?#].*$", "", str(t.get("url") or ""))[:120] for t in self._pages()]

    def close(self):
        import shutil
        import subprocess
        if self.ws:
            try:
                self.ws.call("Browser.close")
            except Exception:
                pass
            self.ws.close()
            self.ws = None
        if self.proc:
            try:
                self.proc.wait(4)
            except Exception:
                try:
                    if IS_WIN:
                        subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True,
                                       creationflags=0x08000000, timeout=10)
                    else:
                        self.proc.kill()
                except Exception:
                    pass
            self.proc = None
        for _ in range(8):                  # the browser may need a moment to let go of its files
            shutil.rmtree(self.profile, ignore_errors=True)
            if not os.path.exists(self.profile):
                break
            time.sleep(0.4)


class PlainWindow:
    """A normal window of the user's browser on a clean private profile, started WITHOUT any debugging switch: to a web
    page it looks like a browser that was just installed. Google refuses windows that look remote-controlled; this one
    is accepted. Resona cannot watch it, so it waits until the window is gone (the user closes it, or Resona closes it
    when the page title shows that the user is in) and then reads the profile with a hidden copy of the browser."""

    def __init__(self, home):
        self.profile = os.path.join(home, "browser-login")
        self.proc = None

    def start(self, exe, url):
        import shutil
        import subprocess
        shutil.rmtree(self.profile, ignore_errors=True)
        os.makedirs(self.profile, exist_ok=True)
        extra = os.environ.get("RESONA_BROWSER_ARGS", "").split()      # tests only (headless, no sandbox)
        self.proc = subprocess.Popen([exe, f"--user-data-dir={self.profile}", "--no-first-run",
                                      "--no-default-browser-check", *extra, url], stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _locked(self):
        """Windows: the browser holds 'lockfile' open while it runs, also when the program we started was only a launcher."""
        if not IS_WIN:
            return False
        lf = os.path.join(self.profile, "lockfile")
        if not os.path.exists(lf):
            return False
        try:
            with open(lf, "rb"):
                return False
        except OSError:
            return True

    def running(self):
        return bool(self.proc) and (self.proc.poll() is None or self._locked())

    def windows(self):
        """[(handle, title)] of the visible windows of the browser (Windows only; [] elsewhere or on any problem)."""
        if not IS_WIN or not self.proc:
            return []
        try:
            import ctypes
            from ctypes import wintypes
            u32 = ctypes.WinDLL("user32")
            proc_t = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            u32.EnumWindows.argtypes = [proc_t, wintypes.LPARAM]
            u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            u32.IsWindowVisible.argtypes = [wintypes.HWND]
            u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
            u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            out = []

            def each(hwnd, _):
                pid = wintypes.DWORD()
                u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value == self.proc.pid and u32.IsWindowVisible(hwnd):
                    n = u32.GetWindowTextLengthW(hwnd)
                    if n:
                        buf = ctypes.create_unicode_buffer(n + 1)
                        u32.GetWindowTextW(hwnd, buf, n + 1)
                        out.append((hwnd, buf.value))
                return True
            u32.EnumWindows(proc_t(each), 0)
            return out
        except Exception:
            return []

    def shutdown(self):
        """Asks the browser to close itself the normal way (so that it saves the cookies)."""
        if not self.proc:
            return
        try:
            if IS_WIN:
                import ctypes
                from ctypes import wintypes
                u32 = ctypes.WinDLL("user32")
                u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                for hwnd, _ in self.windows():
                    u32.PostMessageW(hwnd, 0x0010, 0, 0)            # WM_CLOSE
            else:
                import signal
                self.proc.send_signal(signal.SIGINT)                # a normal quit: the browser saves its cookies
        except Exception:
            pass

    def wait_gone(self, seconds):
        end = time.time() + seconds
        while time.time() < end and self.running():
            time.sleep(0.2)
        return not self.running()

    def close(self):
        """Ends the browser for good (cancel, error) and deletes the profile."""
        import shutil
        import subprocess
        if self.proc is not None:
            if self.proc.poll() is None:
                try:
                    if IS_WIN:
                        subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True,
                                       creationflags=0x08000000, timeout=10)
                    else:
                        self.proc.kill()
                except Exception:
                    pass
            self.proc = None
        for _ in range(8):
            shutil.rmtree(self.profile, ignore_errors=True)
            if not os.path.exists(self.profile):
                break
            time.sleep(0.4)


class BrowserLogin:
    """Shared by the services that sign in on a web page (SoundCloud, YouTube Music).

    login() opens the official page in the default browser of the user and returns at once:
      mode 'window'  Chromium-based browser: Resona collects the sign-in by itself when it is done;
      mode 'browser' Firefox: the page opens in the normal browser and Resona reads Firefox's cookie store;
      mode 'manual'  any other browser: the page opens, the user pastes the sign-in (the panel explains how).
    The result of the automatic modes arrives through done(status, error)."""

    LOGIN_URL = ""
    SITES = ()                          # cookie domains the service needs
    POLL = 1.0
    TIMEOUT = 600
    REJECT_CHECK = False                # Google can refuse the DevTools window: then a normal window is used
    PLAIN_DONE = ""                     # start of the window title that shows the user is signed in (normal window)

    def want(self, cookies):            # has the user finished signing in?
        raise NotImplementedError

    def finish(self, cookies):          # stores the sign-in (may raise AuthError when the cookies are not complete yet)
        raise NotImplementedError

    def _mine(self, cookies):
        return [c for c in cookies if c["domain"].lstrip(".").endswith(tuple(self.SITES))]

    def use_plain(self, on=True):
        """Open the normal browser window from now on (for when the other one is refused and Resona did not notice)."""
        _set_mode_pref(self.hub.home, self.id, "plain" if on else "")

    def login(self, done, note=None):
        old = getattr(self, "_thread", None)
        self.cancel_login()
        if old is not None and old.is_alive() and old is not threading.current_thread():
            old.join(12)                    # the old browser must be gone (and its profile deleted) before a new one starts
        ev = threading.Event()
        self._cancel = ev
        kind, exe = default_browser()
        win, plain, app = None, False, False
        make = getattr(self.hub, "make_window", None)
        if make and _mode_pref(self.hub.home, self.id) != "plain":
            try:                                # first choice: a window of Resona itself
                win = AppWindow(make)
                win.start(None, self.LOGIN_URL)
                app = True
            except Exception as e:
                _log.warning("%s sign-in: Resona's own window could not be opened: %s", self.name, e)
                win = None
        if win is None and kind == "chromium" and exe:
            plain = _mode_pref(self.hub.home, self.id) == "plain"
            try:
                win = PlainWindow(self.hub.home) if plain else BrowserWindow(self.hub.home)
                win.start(exe, self.LOGIN_URL)
            except Exception as e:
                _log.warning("%s sign-in: the browser window could not be started (%s): %s", self.name,
                             os.path.basename(exe), e)
                win, plain = None, False
        if win is None:
            if not open_in_browser(self.LOGIN_URL):
                raise ServiceError("Resona could not open your web browser.")
            if kind != "firefox":
                return {"mode": "manual"}
        mode = "app" if app else "plain" if (win and plain) else "window" if win else "browser"
        self._win = win

        def work():
            err, st, w, is_plain = None, None, win, plain
            try:
                end = time.time() + self.TIMEOUT
                while not ev.is_set():
                    if time.time() > end:
                        raise ServiceError("Sign-in timed out. Try again.")
                    if is_plain:
                        st = self._plain_wait(w, exe, ev, end)
                        break
                    try:
                        cookies = w.cookies() if w else firefox_cookies(self.SITES)
                    except (OSError, ServiceError):
                        if ev.is_set():
                            break
                        raise ServiceError("The browser was closed before the sign-in was finished.")
                    cookies = self._mine(cookies)
                    if cookies and self.want(cookies):
                        ev.wait(1.5)                        # let the page finish setting its cookies
                        try:
                            if w:
                                cookies = self._mine(w.cookies())
                            self.finish(cookies)
                            st = self.status()
                            break
                        except AuthError:
                            ev.wait(5)                        # not complete yet (a guest session, say): keep waiting, but slowly
                    elif w and self.REJECT_CHECK and w.rejected():
                        _log.warning("%s sign-in: the site refused the sign-in window (%s; page: %s).", self.name,
                                     "Resona's own" if app else os.path.basename(exe), ", ".join(w.pages()) or "?")
                        w.close()
                        if not exe or kind != "chromium":
                            raise ServiceError(f"{self.name} refused this window and Resona has no other browser it can read. "
                                               "Use the paste option below instead.")
                        _set_mode_pref(self.hub.home, self.id, "plain")
                        if note:
                            note("plain-auto")
                        w = self._win = PlainWindow(self.hub.home)
                        w.start(exe, self.LOGIN_URL)
                        is_plain = True
                        continue
                    ev.wait(self.POLL if w else 3)
            except Exception as e:
                err = e
                if is_plain:
                    _log.warning("%s sign-in with a normal window failed: %s", self.name, e)
                    _set_mode_pref(self.hub.home, self.id, "")     # next time start with the default method again
            finally:
                if w:
                    w.close()
            if ev.is_set():
                return                                        # cancelled or replaced by a newer attempt
            done(st if not err else None, clean(err) if err else None)

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()
        return {"mode": mode}

    def _plain_wait(self, pw, exe, ev, end):
        """Normal window: wait until it is gone, then read the profile with a hidden copy of the browser."""
        seen = 0
        while not ev.is_set() and pw.running():
            if time.time() > end:
                raise ServiceError("Sign-in timed out. Try again.")
            titles = [t for _, t in pw.windows()]
            if self.PLAIN_DONE and any(t.startswith(self.PLAIN_DONE) and "sign in" not in t.lower() for t in titles):
                seen += 1
            else:
                seen = 0
            if seen >= 3:                                     # the user has arrived: close the window for them
                pw.shutdown()
                break
            ev.wait(1.0)
        if ev.is_set():
            return None
        if not pw.wait_gone(20):
            pw.close()
        reader = BrowserWindow(self.hub.home)
        cookies = []
        try:
            reader.start(exe, "about:blank", fresh=False, hidden=True)
            cookies = self._mine(reader.cookies())
        except ServiceError:
            raise
        except Exception as e:
            raise ServiceError("Resona could not read the sign-in from the browser: " + str(e))
        finally:
            reader.close()
        if not (cookies and self.want(cookies)):
            raise ServiceError(f"No {self.name} sign-in was found. Sign in again and keep the window open until "
                               f"{self.name} shows, then close it.")
        try:
            self.finish(cookies)
        except AuthError:
            raise ServiceError(f"{self.name} did not finish signing in. Try again.")
        return self.status()

    def cancel_login(self):
        ev = getattr(self, "_cancel", None)
        if ev:
            ev.set()
