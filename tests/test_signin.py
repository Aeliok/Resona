"""Tests of the browser sign-in (services.py): a real Chromium is started like Resona starts the user's browser."""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP = os.environ.get("APP_DIR", "Resona")
sys.path.insert(0, APP)
import svcompat as S

CHROME = "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome"
os.environ["RESONA_BROWSER"] = "chromium:" + CHROME
os.environ["RESONA_BROWSER_ARGS"] = "--headless=new --no-sandbox --disable-gpu --disable-dev-shm-usage"

PASS = FAIL = 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  ok  ", name)
    else:
        FAIL += 1
        print("  FAIL", name, extra)


# ---------- a fake sign-in site ----------
class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/signin"):
            body = b"<!doctype html><title>Sign in</title><p>Please wait...</p><script>setTimeout(()=>location='/done',1800)</script>"
            self.send_response(200)
        elif self.path.startswith("/done"):
            body = b"<!doctype html><title>Welcome</title><p>You are in.</p>"
            self.send_response(200)
            self.send_header("Set-Cookie", "oauth_token=2-123456-789-AbCdEfGhIjKlMn; Path=/; HttpOnly")
            for i in range(120):          # a big cookie jar: the DevTools answer is longer than 64 KB
                self.send_header("Set-Cookie", f"pad{i}={'x' * 900}; Path=/")
        elif self.path.startswith("/reject-first"):
            VISITS["reject"] = VISITS.get("reject", 0) + 1
            if VISITS["reject"] == 1:                       # the first window (DevTools) is refused, like Google does
                self.send_response(302)
                self.send_header("Location", "/v3/signin/rejected?continue=x&token=abc")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body = b"<!doctype html><title>YouTube Music</title><p>welcome</p>"
            self.send_response(200)
            self.send_header("Set-Cookie", "oauth_token=2-777-888-PlainWindowToken; Path=/; Max-Age=86400")
        elif self.path.startswith("/v3/signin/rejected"):
            body = b"<!doctype html><title>Couldn't sign you in</title><p>This browser or app may not be secure.</p>"
            self.send_response(200)
        elif self.path.startswith("/plainsign"):
            body = b"<!doctype html><title>Sign in</title><p>normal window</p>"
            self.send_response(200)
            self.send_header("Set-Cookie", "oauth_token=2-555-666-PlainFirstToken; Path=/; Max-Age=86400")
        elif self.path.startswith("/never"):
            body = b"<!doctype html><title>Sign in</title><p>never finishes</p>"
            self.send_response(200)
        else:
            body = b"x"
            self.send_response(404)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


VISITS = {}
srv = ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}"


def make_hub():
    home = tempfile.mkdtemp(prefix="resona-t-")
    return S.Hub(home, os.path.join(home, "cache"), None), home


def wait(ev, t):
    return ev.wait(t)


def procs_alive(home):
    """Any browser still running with our profile?"""
    prof = os.path.join(home, "browser-login")
    n = 0
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                cmd = open(f"/proc/{pid}/cmdline", "rb").read().decode("utf-8", "replace")
            except OSError:
                continue
            if prof in cmd:
                n += 1
    return n


def t_chromium_flow():
    print("Chromium sign-in window (SoundCloud)")
    hub, home = make_hub()
    sc = hub.providers["soundcloud"]
    sc.LOGIN_URL = BASE + "/signin"
    sc.SITES = ("127.0.0.1",)
    sc._finish = lambda tok, ref="": sc.save({"token": tok, "refresh": ref, "user": "tester"})
    got, ev = {}, threading.Event()

    def done(st, err):
        got.update(st=st, err=err)
        ev.set()
    t0 = time.time()
    r = sc.login(done)
    check("mode is 'window'", r.get("mode") == "window", r)
    check("answers quickly", time.time() - t0 < 20, time.time() - t0)
    check("browser is running", procs_alive(home) > 0)
    check("done arrives", wait(ev, 40), got)
    check("no error", got.get("err") is None, got)
    check("session saved (HttpOnly cookie read)", sc.cfg().get("token") == "2-123456-789-AbCdEfGhIjKlMn", sc.cfg())
    check("status connected", bool(got.get("st") and got["st"]["connected"]), got)
    time.sleep(1.5)
    check("browser closed", procs_alive(home) == 0, procs_alive(home))
    check("temporary profile deleted", not os.path.exists(os.path.join(home, "browser-login")))


def t_cancel():
    print("Cancel")
    hub, home = make_hub()
    sc = hub.providers["soundcloud"]
    sc.LOGIN_URL = BASE + "/never"
    sc.SITES = ("127.0.0.1",)
    calls = []
    r = sc.login(lambda st, err: calls.append((st, err)))
    check("window mode", r.get("mode") == "window", r)
    time.sleep(2)
    sc.cancel_login()
    time.sleep(3)
    check("no callback after cancel", calls == [], calls)
    check("browser closed", procs_alive(home) == 0, procs_alive(home))
    check("profile deleted", not os.path.exists(os.path.join(home, "browser-login")))


def t_closed_by_user():
    print("User closes the browser")
    hub, home = make_hub()
    sc = hub.providers["soundcloud"]
    sc.LOGIN_URL = BASE + "/never"
    sc.SITES = ("127.0.0.1",)
    got, ev = {}, threading.Event()
    sc.login(lambda st, err: (got.update(st=st, err=err), ev.set()))
    time.sleep(2)
    prof = os.path.join(home, "browser-login")
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                cmd = open(f"/proc/{pid}/cmdline", "rb").read().decode("utf-8", "replace")
            except OSError:
                continue
            if prof in cmd and "--type=" not in cmd:
                os.kill(int(pid), 15)
    check("error arrives", wait(ev, 20), got)
    check("message", "closed" in (got.get("err") or ""), got)
    check("not connected", got.get("st") is None)


def t_second_login_replaces():
    print("A second sign-in replaces the first")
    hub, home = make_hub()
    sc = hub.providers["soundcloud"]
    sc.LOGIN_URL = BASE + "/never"
    sc.SITES = ("127.0.0.1",)
    calls = []
    sc.login(lambda st, err: calls.append(("first", st, err)))
    time.sleep(2)
    sc.login(lambda st, err: calls.append(("second", st, err)))
    time.sleep(3)
    check("first one silent", not any(c[0] == "first" for c in calls), calls)
    sc.cancel_login()
    time.sleep(3)
    check("browser closed", procs_alive(home) == 0, procs_alive(home))


def t_firefox():
    print("Firefox cookie store")
    hub, home = make_hub()
    prof = tempfile.mkdtemp(prefix="resona-ff-")
    pd = os.path.join(prof, "abcd.default-release")
    os.makedirs(pd)
    con = sqlite3.connect(os.path.join(pd, "cookies.sqlite"))
    con.execute("CREATE TABLE moz_cookies (id INTEGER PRIMARY KEY, name TEXT, value TEXT, host TEXT, path TEXT, expiry INTEGER, isSecure INTEGER)")
    con.executemany("INSERT INTO moz_cookies (name,value,host,path,expiry,isSecure) VALUES (?,?,?,?,?,?)", [
        ("oauth_token", "2-1-2-Token", ".soundcloud.com", "/", 4102444800, 1),
        ("other", "v", ".example.com", "/", 0, 0),
        ("SAPISID", "a", ".youtube.com", "/", 0, 1)])
    con.commit()
    con.close()
    os.environ["RESONA_FIREFOX_PROFILES"] = prof
    c = S.firefox_cookies(("soundcloud.com",))
    check("only the site's cookies", [x["name"] for x in c] == ["oauth_token"], c)
    check("value and domain", c and c[0]["value"] == "2-1-2-Token" and c[0]["domain"] == ".soundcloud.com", c)
    os.environ["RESONA_BROWSER"] = "firefox:"
    opened = []
    S.open_in_browser = lambda u: opened.append(u) or True
    sc = hub.providers["soundcloud"]
    sc._finish = lambda tok, ref="": sc.save({"token": tok, "refresh": ref, "user": "ff"})
    sc.POLL = 0.2
    got, ev = {}, threading.Event()
    r = sc.login(lambda st, err: (got.update(st=st, err=err), ev.set()))
    check("mode 'browser'", r.get("mode") == "browser", r)
    check("page opened in the normal browser", opened == [sc.LOGIN_URL], opened)
    check("done arrives", wait(ev, 20), got)
    check("token from Firefox", sc.cfg().get("token") == "2-1-2-Token", sc.cfg())
    os.environ["RESONA_BROWSER"] = "chromium:" + CHROME


def t_manual_mode():
    print("Unknown browser → manual")
    hub, home = make_hub()
    os.environ["RESONA_BROWSER"] = "other:"
    opened = []
    S.open_in_browser = lambda u: opened.append(u) or True
    for sid in ("soundcloud", "ytmusic"):
        p = hub.providers[sid]
        r = p.login(lambda st, err: None)
        check(sid + " mode manual", r.get("mode") == "manual", r)
        check(sid + " page opened", opened and opened[-1] == p.LOGIN_URL, opened)
    S.open_in_browser = lambda u: False
    try:
        hub.providers["soundcloud"].login(lambda *a: None)
        check("error when no browser can be opened", False)
    except S.ServiceError as e:
        check("error when no browser can be opened", "browser" in str(e))
    os.environ["RESONA_BROWSER"] = "chromium:" + CHROME


def t_ytm_want():
    print("YouTube Music: when is the sign-in complete?")
    hub, home = make_hub()
    y = hub.providers["ytmusic"]
    mk = lambda *names: [{"name": n, "value": "v", "domain": ".youtube.com", "path": "/"} for n in names]
    check("empty", not y.want([]))
    check("only login page cookies", not y.want(mk("__Secure-3PSID", "SID")))
    check("api id but no session", not y.want(mk("__Secure-3PAPISID")))
    check("complete", y.want(mk("__Secure-3PAPISID", "__Secure-3PSID")))
    check("complete (old names)", y.want(mk("SAPISID", "SID")))
    check("google.com cookies do not count", not y.want([{"name": "SAPISID", "value": "v", "domain": ".google.com"},
                                                        {"name": "SID", "value": "v", "domain": ".google.com"}]))
    # an incomplete sign-in must not stay saved
    y._api = lambda: (_ for _ in ()).throw(S.AuthError("no"))
    try:
        y.finish(mk("__Secure-3PAPISID", "__Secure-3PSID"))
    except S.AuthError:
        pass
    check("half a sign-in is not kept", not y.connected(), y.cfg())


def t_sc_profile():
    print("SoundCloud: profile link")
    hub, home = make_hub()
    sc = hub.providers["soundcloud"]
    seen = []

    def fake(url, headers=None, **k):
        seen.append((url, headers))
        if "/resolve" in url:
            if "nobody" in url:
                raise S.ServiceError("not found", 404)
            if "discover" in url:
                return {"kind": "track", "id": 5}
            return {"kind": "user", "id": 4242, "username": "Some Artist"}
        return {"collection": [], "next_href": None}
    S.http_json = fake
    sc.client_id = lambda force=False: "cid"
    sc.login_manual("https://soundcloud.com/some-artist/")
    check("connected as public profile", sc.connected() and sc.status()["public"], sc.status())
    check("user name", sc.status()["user"] == "Some Artist")
    sc.login_manual("soundcloud.com/some-artist/likes")
    check("deep link accepted", sc.cfg().get("uid") == 4242)
    seen.clear()
    sc._get("/users/4242/likes", {"limit": 5})
    check("no Authorization header without a token", seen and not seen[0][1], seen)
    for bad in ("https://soundcloud.com/nobody", "https://soundcloud.com/discover", "hello"):
        try:
            sc.login_manual(bad)
            check("rejects " + bad, False)
        except S.ServiceError:
            check("rejects " + bad, True)
    sc.login_manual("oauth_token=2-123456-789-AbCdEfGhIjKl")  # token path still works (only the first request is faked)
    check("token mode", sc.cfg().get("token") == "2-123456-789-AbCdEfGhIjKl" and not sc.status()["public"], sc.cfg())


def t_rejected_page():
    print("Google's refusal is recognised")
    R = S._rejected_page
    check("v3 URL", R({"type": "page", "url": "https://accounts.google.com/v3/signin/rejected?continue=https%3A%2F%2Fmusic.youtube.com", "title": ""}))
    check("older URL", R({"type": "page", "url": "https://accounts.google.com/signin/v2/deniedsigninrejected?x=1", "title": ""}))
    check("by title (curly apostrophe)", R({"type": "page", "url": "https://accounts.google.com/x", "title": "Couldn\u2019t sign you in"}))
    check("normal sign-in page is not a refusal", not R({"type": "page", "url": "https://accounts.google.com/v3/signin/identifier?x=1", "title": "Sign in - Google Accounts"}))
    check("music.youtube.com is not a refusal", not R({"type": "page", "url": "https://music.youtube.com/", "title": "YouTube Music"}))
    check("only pages count", not R({"type": "service_worker", "url": "https://accounts.google.com/v3/signin/rejected", "title": ""}))


def t_auto_fallback():
    print("Google refuses the DevTools window → a normal window is opened by itself")
    VISITS.clear()
    hub, home = make_hub()
    sc = hub.providers["soundcloud"]
    sc.LOGIN_URL = BASE + "/reject-first"
    sc.SITES = ("127.0.0.1",)
    sc.REJECT_CHECK = True
    sc._finish = lambda tok, ref="": sc.save({"token": tok, "refresh": ref, "user": "tester"})
    got, ev, notes = {}, threading.Event(), []
    warnings = []
    import logging

    class H(logging.Handler):
        def emit(self, r): warnings.append(r.getMessage())
    h = H(logging.WARNING); logging.getLogger("resona.signin").addHandler(h)
    r = sc.login(lambda st, err: (got.update(st=st, err=err), ev.set()), note=notes.append)
    check("starts as the normal DevTools window", r.get("mode") == "window", r)
    t0 = time.time()
    while time.time() - t0 < 30 and "plain-auto" not in notes:
        time.sleep(0.2)
    check("the page is told: switched to the normal window", notes == ["plain-auto"], notes)
    check("the refusal is logged (without the query)", any("refused the sign-in window" in w and "/v3/signin/rejected" in w and "token=abc" not in w for w in warnings), warnings)
    check("the choice is remembered", S._mode_pref(home, "soundcloud") == "plain")
    t0 = time.time()
    while time.time() - t0 < 15 and not (getattr(sc, "_win", None) and isinstance(sc._win, S.PlainWindow) and sc._win.proc):
        time.sleep(0.2)
    pw = sc._win
    check("a PlainWindow is running", isinstance(pw, S.PlainWindow) and pw.running())
    cmd = ""
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                c = open(f"/proc/{pid}/cmdline", "rb").read().decode("utf-8", "replace")
            except OSError:
                continue
            if os.path.join(home, "browser-login") in c and "--type=" not in c:
                cmd = c
    check("the normal window has NO debugging switch", cmd and "remote-debugging" not in cmd, cmd[:200])
    time.sleep(4)                       # the user signs in and then closes the window
    pw.shutdown()
    check("done arrives (cookies read by a hidden copy of the browser)", wait(ev, 60), got)
    check("no error", got.get("err") is None, got)
    check("token of the normal window saved", sc.cfg().get("token") == "2-777-888-PlainWindowToken", sc.cfg())
    check("status connected", bool(got.get("st") and got["st"]["connected"]), got)
    time.sleep(1.5)
    check("no browser left", procs_alive(home) == 0, procs_alive(home))
    check("profile deleted", not os.path.exists(os.path.join(home, "browser-login")))
    logging.getLogger("resona.signin").removeHandler(h)


def t_plain_remembered():
    print("Next time the normal window opens at once; a failure forgets the choice")
    hub, home = make_hub()
    sc = hub.providers["soundcloud"]
    sc.LOGIN_URL = BASE + "/plainsign"
    sc.SITES = ("127.0.0.1",)
    sc.REJECT_CHECK = True
    sc._finish = lambda tok, ref="": sc.save({"token": tok, "refresh": ref, "user": "tester"})
    S._set_mode_pref(home, "soundcloud", "plain")
    got, ev, notes = {}, threading.Event(), []
    r = sc.login(lambda st, err: (got.update(st=st, err=err), ev.set()), note=notes.append)
    check("mode 'plain' straight away", r.get("mode") == "plain" and notes == [], (r, notes))
    time.sleep(4)
    sc._win.shutdown()
    check("done", wait(ev, 60) and got.get("err") is None, got)
    check("token", sc.cfg().get("token") == "2-555-666-PlainFirstToken", sc.cfg())
    check("choice kept after a success", S._mode_pref(home, "soundcloud") == "plain")
    # the user closes the window before signing in: clear message, and the default method is back for the next try
    sc.LOGIN_URL = BASE + "/never"
    sc.save({})
    got.clear(); ev.clear()
    sc.login(lambda st, err: (got.update(st=st, err=err), ev.set()))
    time.sleep(3)
    sc._win.shutdown()
    check("error arrives", wait(ev, 60), got)
    check("message tells what to do", "No SoundCloud sign-in was found" in (got.get("err") or "") and "close it" in got["err"], got)
    check("the choice is forgotten after a failure", S._mode_pref(home, "soundcloud") == "")
    time.sleep(1.5)
    check("no browser left", procs_alive(home) == 0)
    check("profile deleted", not os.path.exists(os.path.join(home, "browser-login")))


def t_plain_cancel():
    print("Cancel while the normal window is open")
    hub, home = make_hub()
    sc = hub.providers["soundcloud"]
    sc.LOGIN_URL = BASE + "/never"
    sc.SITES = ("127.0.0.1",)
    S._set_mode_pref(home, "soundcloud", "plain")
    calls = []
    r = sc.login(lambda st, err: calls.append((st, err)))
    check("plain mode", r.get("mode") == "plain", r)
    time.sleep(3)
    check("window is open", procs_alive(home) > 0)
    sc.cancel_login()
    time.sleep(3)
    check("no callback after cancel", calls == [], calls)
    check("browser closed", procs_alive(home) == 0, procs_alive(home))
    check("profile deleted", not os.path.exists(os.path.join(home, "browser-login")))


def t_plain_title_logic():
    print("Normal window: Resona closes it when the title shows the user is in")
    hub, home = make_hub()
    y = hub.providers["ytmusic"]
    y._finish = lambda cookies: y.save({"cookies": cookies, "user": "u"})
    y.status = lambda: {"connected": True}

    class FakePW:
        def __init__(self, seq): self.seq, self.i, self.down, self.closed = seq, 0, False, False
        def running(self): return not self.down
        def windows(self):
            t = self.seq[min(self.i, len(self.seq) - 1)]; self.i += 1
            return [(1, t)] if t else []
        def shutdown(self): self.down = True
        def wait_gone(self, n): return True
        def close(self): self.closed = True

    class FakeReader:
        def __init__(self, home): pass
        def start(self, *a, **k): pass
        def cookies(self): return [{"name": "SAPISID", "value": "v", "domain": ".youtube.com"}, {"name": "SID", "value": "v", "domain": ".youtube.com"}]
        def close(self): pass
    real = S.BrowserWindow
    S.BrowserWindow = FakeReader
    S.default_browser = lambda: ("chromium", "/x")
    try:
        ev = threading.Event()
        pw = FakePW(["Sign in - Google Accounts", "Sign in - Google Accounts", "YouTube Music - Google Chrome", "YouTube Music - Google Chrome", "YouTube Music - Google Chrome", "YouTube Music - Google Chrome"])
        t0 = time.time()
        st = y._plain_wait(pw, "/x", ev, time.time() + 60)
        check("closed after the title showed up three times in a row", pw.down and pw.i == 5, pw.i)
        check("cookies read and sign-in finished", st == {"connected": True} and y.cfg().get("cookies"), (st, y.cfg()))
        pw2 = FakePW(["YouTube Music", "Sign in - YouTube Music", "YouTube Music", "Sign in", "YouTube Music", "Sign in - Google Accounts"])
        ev2 = threading.Event()
        threading.Timer(7, ev2.set).start()
        y._plain_wait(pw2, "/x", ev2, time.time() + 60)
        check("a signed-out title ('Sign in …') or a flickering title does not close the window", not pw2.down, pw2.i)
        pw3 = FakePW([""])                      # the window is not visible to Resona: it waits for the user
        ev3 = threading.Event()
        threading.Timer(3, ev3.set).start()
        y._plain_wait(pw3, "/x", ev3, time.time() + 60)
        check("without window titles Resona waits for the user to close it", not pw3.down)
    finally:
        S.BrowserWindow = real
        os.environ["RESONA_BROWSER"] = "chromium:" + CHROME
        importlib_reload_default()


def importlib_reload_default():
    import importlib
    S.reload_all()

def t_relaunch_race():
    print("Starting the sign-in again right away (the old window is still closing)")
    hub, home = make_hub()
    sc = hub.providers["soundcloud"]
    sc.LOGIN_URL = BASE + "/never"
    sc.SITES = ("127.0.0.1",)
    sc._finish = lambda tok, ref="": sc.save({"token": tok, "refresh": ref, "user": "tester"})
    first = []
    sc.login(lambda st, err: first.append((st, err)))
    time.sleep(3)
    sc.LOGIN_URL = BASE + "/signin"
    got, ev = {}, threading.Event()
    t0 = time.time()
    sc.login(lambda st, err: (got.update(st=st, err=err), ev.set()))
    check("the old browser is gone when the call returns", time.time() - t0 < 25, time.time() - t0)
    check("the new window is running with its own profile", procs_alive(home) > 0 and os.path.isdir(os.path.join(home, "browser-login")))
    check("new sign-in completes", wait(ev, 60) and got.get("err") is None, got)
    check("token saved", sc.cfg().get("token") == "2-123456-789-AbCdEfGhIjKlMn", sc.cfg())
    check("the replaced one stays silent", first == [], first)
    time.sleep(1.5)
    check("no browser left", procs_alive(home) == 0)
    # and again, three times in a row
    for i in range(3):
        sc.LOGIN_URL = BASE + "/never"
        sc.login(lambda st, err: None)
        time.sleep(1.2)
    sc.LOGIN_URL = BASE + "/signin"
    got.clear(); ev.clear()
    sc.login(lambda st, err: (got.update(st=st, err=err), ev.set()))
    check("rapid retries still end well", wait(ev, 60) and got.get("err") is None, got)
    time.sleep(1.5)
    check("browsers closed after the retries", procs_alive(home) == 0, procs_alive(home))


def t_use_plain():
    print("Manual choice: normal window")
    hub, home = make_hub()
    sc = hub.providers["soundcloud"]
    sc.LOGIN_URL = BASE + "/never"
    sc.SITES = ("127.0.0.1",)
    sc.use_plain()
    check("choice saved", S._mode_pref(home, "soundcloud") == "plain")
    r = sc.login(lambda st, err: None)
    check("normal window used", r.get("mode") == "plain", r)
    time.sleep(2)
    sc.cancel_login()
    time.sleep(2.5)
    sc.use_plain(False)
    check("choice cleared", S._mode_pref(home, "soundcloud") == "")
    r = sc.login(lambda st, err: None)
    check("default window again", r.get("mode") == "window", r)
    time.sleep(2)
    sc.cancel_login()
    time.sleep(2.5)
    check("no browser left", procs_alive(home) == 0)


def t_open_url():
    print("open_in_browser")
    import importlib
    S.reload_all()
    check("refuses non-web addresses", S.open_in_browser("file:///etc/passwd") is False and S.open_in_browser("javascript:1") is False)


for fn in (t_chromium_flow, t_cancel, t_closed_by_user, t_second_login_replaces, t_firefox, t_manual_mode,
           t_ytm_want, t_sc_profile, t_rejected_page, t_auto_fallback, t_plain_remembered, t_plain_cancel,
           t_plain_title_logic, t_relaunch_race, t_use_plain, t_open_url):
    try:
        fn()
    except Exception:
        FAIL += 1
        print("  FAIL (exception) in", fn.__name__)
        traceback.print_exc()
print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
