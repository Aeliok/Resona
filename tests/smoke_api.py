"""Api level smoke test (Linux): sign-in answers reach the page the way the new UI expects."""
import os, sys, tempfile
import testenv
home = tempfile.mkdtemp(prefix="resona-api-")
os.environ["RESONA_HOME"] = home
import shutil; shutil.copy(os.path.join(testenv.SRC, "icon.png"), home)
import appcompat as app, svcompat as S
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1; print("  ok  ", n)
    else: FAIL += 1; print("  FAIL", n, x)
check("version", app.VERSION == "0.8.36R", app.VERSION)
media = app.MediaServer(app.CACHE_DIR)
api = app.Api(None, media)
sent = []
api._js = lambda fn, *a: sent.append((fn,) + a)
opened = []
app.open_in_browser = lambda u: opened.append(u) or True
S.open_in_browser = app.open_in_browser
os.environ["RESONA_BROWSER"] = "other:"
r = api.svc_login("soundcloud")
check("manual mode reaches the page", r == {"ok": True, "mode": "manual"}, r)
check("page opened in the browser", opened == [S.SoundCloud.LOGIN_URL], opened)
r = api.svc_login("ytmusic")
check("ytmusic manual", r == {"ok": True, "mode": "manual"}, r)
# manual override: the normal window is remembered for the next sign-in
os.environ["RESONA_BROWSER"] = "other:"
api.svc_login("ytmusic", True)
check("svc_login(plain=True) remembers the normal window", S._mode_pref(api._hub.home, "ytmusic") == "plain", S._mode_pref(api._hub.home, "ytmusic"))
api.svc_login("ytmusic", False)
check("a plain call keeps the saved choice", S._mode_pref(api._hub.home, "ytmusic") == "plain")
S._set_mode_pref(api._hub.home, "ytmusic", "")
import inspect
check("svc_login keeps real argument names (pywebview builds its stubs from them)", inspect.getfullargspec(app.Api.svc_login).args == ["self", "sid", "plain"])
app.open_in_browser = lambda u: False
S.open_in_browser = app.open_in_browser
r = api.svc_login("ytmusic")
check("no browser → clear error", r.get("ok") is False and "browser" in r.get("error", ""), r)
app.open_in_browser = lambda u: True
# profile link through the Api
S.http_json = lambda url, **k: {"kind": "user", "id": 7, "username": "Someone"} if "/resolve" in url else {"collection": []}
api._hub.providers["soundcloud"].client_id = lambda force=False: "cid"
r = api.svc_login_manual("soundcloud", "https://soundcloud.com/someone")
check("profile link accepted", r.get("ok") and r["status"]["connected"] and r["status"]["public"], r)
check("settings dialog data still works", isinstance(api.svc_list(), dict))
print(f"\n{PASS} passed, {FAIL} failed"); sys.exit(1 if FAIL else 0)
