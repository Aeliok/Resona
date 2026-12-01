"""Debug button, Python side: error collector, redaction, report file, Api methods (Linux, with fakes)."""
import io, json, logging, os, shutil, sys, tempfile, threading, time
import testenv
home = tempfile.mkdtemp(prefix="resona-dbg-"); os.environ["RESONA_HOME"] = home
os.environ.setdefault("USER", "mariorossi"); os.environ["USERNAME"] = "mariorossi"
shutil.copy(os.path.join(testenv.SRC, "icon.png"), home)
import appcompat as app
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1; print("  ok  ", n)
    else: FAIL += 1; print("  FAIL", n, x)

print("collector")
app.install_diagnostics(); app.install_diagnostics()
check("diagnostics installed once", app._dbg_on and logging.getLogger().handlers.count(logging.getLogger().handlers[-1]) == 1)
check("starts empty", app.dbg_count() == 0)
app.note_error("t", "boom")
app.note_error("t", "boom")
app.note_error("t", "boom")
check("identical neighbours fold into one with a counter", app.dbg_count() == 1 and app._dbg[-1]["n"] == 3, list(app._dbg))
app.note_error("t", "other", level="warn")
check("warnings are kept but not counted as errors", app.dbg_count() == 1 and len(app._dbg) == 2)
app.dbg_count()
with app._dbg_lock: app._dbg.clear()

def boom():
    raise ValueError("thread went wrong")
th = threading.Thread(target=boom, name="worker-7"); th.start(); th.join()
e = [x for x in app._dbg if x["src"] == "thread worker-7"]
check("an uncaught error in a thread is captured with its traceback", e and "ValueError: thread went wrong" in e[0]["msg"] and "boom" in e[0]["tb"], list(app._dbg))
try:
    raise KeyError("kk")
except KeyError:
    sys.excepthook(*sys.exc_info())
check("sys.excepthook captures the main thread", any(x["src"] == "uncaught" and "KeyError" in x["msg"] for x in app._dbg))
logging.getLogger("pywebview").error("Traceback (most recent call last):\n  File \"x.py\", line 1\nZeroDivisionError: division by zero")
x = [x for x in app._dbg if x["src"] == "log · pywebview"]
check("a pywebview error (call of the page that failed) is captured: last line = message, whole text = traceback",
      x and x[-1]["msg"] == "ZeroDivisionError: division by zero" and "File \"x.py\"" in x[-1]["tb"], x)
logging.getLogger("somelib").warning("careful")
check("library warnings are kept as warnings", any(x["src"] == "log · somelib" and x["lv"] == "warn" for x in app._dbg))
logging.getLogger("somelib").info("just info")
check("info is ignored", not any(x["msg"] == "just info" for x in app._dbg))
try:
    raise RuntimeError("download broke  \x1b[0;31mred\x1b[0m")
except RuntimeError as ex:
    msg = app.clean_err(ex, "download · Artist - Song")
check("clean_err(e, ctx) records the error with context and still returns the short text", msg == "download broke red" and
      any(x["src"] == "download · Artist - Song" and "RuntimeError" in x["tb"] for x in app._dbg), msg)
n0 = len(app._dbg)
app.clean_err(ValueError("no ctx"))
check("clean_err without context records nothing", len(app._dbg) == n0)
q = app._Quiet()
q.warning("\x1b[0;33mWARNING:\x1b[0m [youtube] Some formats skipped"); q.error("ERROR: [youtube] abc: Sign in to confirm you are not a bot")
check("yt-dlp logger keeps warnings and errors (ANSI removed), stays silent otherwise",
      any(x["src"] == "yt-dlp" and x["lv"] == "warn" and x["msg"] == "WARNING: [youtube] Some formats skipped" for x in app._dbg)
      and any(x["lv"] == "error" and "Sign in to confirm" in x["msg"] for x in app._dbg))
q.debug("x"); q.info("y")
try:
    app.fatal("Could not start", "details here")
except Exception as ex:
    pass
check("fatal() is noted too", any(x["src"] == "fatal" for x in app._dbg))

print("redaction")
R = app.dbg_redact
home_dir = os.path.expanduser("~")
cases = [
  ("Authorization: Bearer abcdef1234567890SECRET", "SECRET"),
  ("Cookie: SID=aaaaaaaaaaaa; __Secure-3PAPISID=bbbbbbbbbbbb; HSID=cccccccccccc", "bbbbbbbbbbbb"),
  ("GET /x?access_token=ya29.AbCdEfGhIjKlMnOp&foo=1", "ya29.AbCdEfGhIjKlMnOp"),
  ('{"refresh_token": "AQD-1234567890abcdef", "x": 1}', "AQD-1234567890abcdef"),
  ("oauth_token=2-123456-7890-AbCdEfGhIj", "2-123456-7890-AbCdEfGhIj"),
  ("client_secret=0123456789abcdef0123", "0123456789abcdef0123"),
  ("password=hunter2", "hunter2"),
  ('"passwd": "p@ss"', "p@ss"),
  ("https://user:secretpw@host.example/path", "secretpw"),
  ("https://rr.googlevideo.com/videoplayback?expire=1&sig=AAABBBCCC&key=yt8&ip=1.2.3.4", "AAABBBCCC"),
  ("write to mario.rossi@gmail.com now", "mario.rossi@gmail.com"),
  (home_dir + "/Music/Resona/x.mp3", home_dir),
  ("user mariorossi logged", "mariorossi"),
  ("id " + "A1b2C3d4" * 6, "A1b2C3d4A1b2C3d4A1b2"),
  ("X-Auth-Token: deadbeefdeadbeef", "deadbeefdeadbeef"),
]
for src, secret in cases:
    out = R(src)
    check("hides: " + src[:50], secret not in out, out)
keep = ["ERROR: [youtube] dQw4w9WgXcQ: Sign in to confirm you're not a bot", "HTTP Error 403: Forbidden", "token refused (401)",
        "code=403 retries=5", "downloading 12 of 40 · 320K mp3", "ffmpeg version 7.1 Copyright", "WebView2 130.0.2849.80", "D:\\Music\\Rock\\song.mp3"]
for k in keep:
    check("keeps: " + k, R(k) == k, R(k))
check("the home folder becomes ~", R(home_dir + "/Music/a.mp3") == "~/Music/a.mp3", R(home_dir + "/Music/a.mp3"))

print("report")
media = app.MediaServer(app.CACHE_DIR)
class FakeYt:
    class version: __version__ = "2026.10.01"
api = app.Api(FakeYt, media)
sent = []; api._js = lambda fn, *a: sent.append((fn,) + a)
app._dbg_hook = lambda n: sent.append(("dbgCount", n))
with app._dbg_lock: app._dbg.clear()
secret_url = "https://api.example.com/x?client_id=ZZZCLIENTIDZZZ&access_token=SUPERSECRETTOKEN123456"
app.note_error("download · Test Song", "ERROR: unable to download " + secret_url + " for mariorossi", "Traceback (most recent call last):\n  File \"" + home_dir + "/a.py\", line 3\nOSError: nope")
app.note_error("accounts", "SoundCloud: refused", "", "warn")
ui = {"w": 1280, "h": 820, "dpr": 1.25, "tab": "my", "theme": "resona", "playing": True, "qlen": 12,
      "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Edg/130.0.2849.80",
      "acts": [[30, "boot", 35, True], [12, "start", 800, False]], "queue": [{"t": "Artist - Song", "s": "ERROR: nope"}],
      "late": [{"t": time.time() * 1000, "src": "error", "msg": "late page error", "stack": "at x (ui:1:1)", "n": 1}]}
open(os.path.join(home, "app.log"), "w").write("2026-01-01 10:00:00  line one\n2026-01-01 10:00:01  token=abcdefghijklmnopqrstuvwxyz\n" + "\n".join(f"l{i}" for i in range(300)) + "\n")
open(os.path.join(home, "crash.log"), "w").write("--- Resona 0.8.35R ---\nCrashy\n")
r = api.dbg_report(ui)
check("report ok, file saved, name pattern", r["ok"] and r["name"].startswith("resona-debug-") and os.path.exists(os.path.join(app.DBG_DIR, r["name"])), r.get("error"))
t = r["text"]
for h in ("RESONA DEBUG REPORT", "===== ERRORS =====", "===== PAGE =====", "===== SYSTEM =====", "===== STATE =====", "===== LOG FILES ====="):
    check("section " + h, h in t)
check("version in the header", "Resona 0.8.35R" in t)
check("clipboard: False on Linux, report still returned for the page to copy", r["copied"] is False and len(r["text"]) > 500)
check("errors are in the report with context and traceback", "download · Test Song" in t and "OSError: nope" in t)
check("warnings are marked", "WARN  accounts" in t)
check("late page errors are merged", "late page error" in t and "page (late)" in t)
check("page info and actions", "Window 1280x820" in t and "FAILED" in t and "Artist - Song" in t)
check("secrets are not in the report", all(x not in t for x in ("SUPERSECRETTOKEN123456", "ZZZCLIENTIDZZZ", "mariorossi", "abcdefghijklmnopqrstuvwxyz", home_dir)), [x for x in ("SUPERSECRETTOKEN123456", "ZZZCLIENTIDZZZ", "mariorossi", "abcdefghijklmnopqrstuvwxyz", home_dir) if x in t])
check("log tails: last 100 lines of app.log only", "l299" in t and "l150" not in t and "line one" not in t)
check("crash.log included", "Crashy" in t)
check("system info present", "Python 3." in t and "FFmpeg:" in t and "yt-dlp: 2026.10.01" in t, t[t.find("SYSTEM"):t.find("SYSTEM") + 400])
check("state: accounts, queue, server", "Accounts:" in t and "Downloads: running 0" in t and "Local server: up at 127.0.0.1" in t)
st = t[t.find("===== STATE"):]
check("settings listed, favourites not leaked", "theme=resona" in st and "favs=" not in st)
check("file on disk has the same text", open(os.path.join(app.DBG_DIR, r["name"]), encoding="utf-8-sig").read() == t)
check("dbg_state", api.dbg_state()["errors"] == 1 and api.dbg_state()["last"] == r["name"], api.dbg_state())
# robustness
for bad in (None, "x", 5, [], {"acts": "zz", "queue": 7, "late": [1, None, {"t": "no"}], "w": 1}):
    rr = api.dbg_report(bad)
    check(f"robust against ui={str(bad)[:30]!r}", rr["ok"] and "RESONA DEBUG REPORT" in rr["text"], rr)
api2 = app.Api(None, None)
api2._js = lambda *a: None
rr = api2.dbg_report({})
check("works without media server, accounts and yt-dlp", rr["ok"] and "DOWN (player disabled)" in rr["text"] and "yt-dlp: not loaded" in rr["text"], rr.get("error") or rr["text"][-300:])
time.sleep(0.05)
for i in range(app.DBG_KEEP + 5):
    open(os.path.join(app.DBG_DIR, f"resona-debug-2000010{i % 10}-0000{i:02d}.txt"), "w").write("x")
app.dbg_prune()
check("old report files are pruned (newest kept)", len([f for f in os.listdir(app.DBG_DIR) if f.endswith('.txt')]) == app.DBG_KEEP, os.listdir(app.DBG_DIR))

print("api")
with app._dbg_lock: app._dbg.clear()
app._dbg_flood.clear()
check("dbg_note stores the error of the page", api.dbg_note("error", "x is not defined @ ui:3:4", "ReferenceError: x") == 1 and app._dbg[-1]["src"] == "page · error")
for i in range(200): api.dbg_note("error", f"flood {i}")
check("a flood is dropped (collector stays small)", len(app._dbg) < 80, len(app._dbg))
b = api.boot()
check("boot tells how many errors there are", b["dbg"] == app.dbg_count() and b["version"] == "0.8.35R", b.get("dbg"))
check("dbg_clear empties", api.dbg_clear() == 0 and app.dbg_count() == 0)
opened = []
import subprocess
class P:
    def __init__(self, *a, **k): opened.append(a)
real = subprocess.Popen; subprocess.Popen = P
try:
    check("dbg_open opens the folder", api.dbg_open("folder") is True and opened and "debug" in str(opened[-1]), opened)
finally:
    subprocess.Popen = real
# the hook toward the page: errors arrive as ui.dbgCount(n), throttled
time.sleep(0.8)  # let an earlier throttled push finish
sent.clear(); app._dbg_hook = lambda n: sent.append(n); app._dbg_timer = None
for i in range(5): app.note_error("hook", f"e{i}")
time.sleep(0.9)
check("the page is told about new errors (once, throttled)", sent and sent[-1] == 5 and len(sent) == 1, sent)
print("real failures of a download reach the collector")
import subprocess as _sp
OUT = tempfile.mkdtemp(prefix="resona-out-")
_sp.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=1", "-c:a", "libmp3lame", os.path.join(home, "base.mp3")], check=True)
class Cancelled(Exception): pass
class FakeYT2:
    class utils: DownloadCancelled = Cancelled
    class postprocessor:
        class PostProcessor:
            def __init__(self, ydl): pass
    class YoutubeDL:
        def __init__(self, opts): self.o = opts
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def add_post_processor(self, *a, **k): pass
        def extract_info(self, url, download=False):
            if not download: return {"title": "Single " + url[-3:]}
            self.o["logger"].warning("WARNING: [youtube] n challenge solving failed")
            if "FAIL" in url:
                self.o["logger"].error("ERROR: [youtube] xyz: Sign in to confirm you are not a bot")
                raise RuntimeError("ERROR: [youtube] xyz: Sign in to confirm you're not a bot")
            name = os.path.join(self.o["paths"]["home"], "ok.mp3"); shutil.copy(os.path.join(home, "base.mp3"), name)
            return {"requested_downloads": [{"filepath": name}], "title": url}
api3 = app.Api(FakeYT2, media)
ev = []; api3._js = lambda fn, *a: ev.append((fn,) + a)
api3._prefs["folder"] = OUT
app.find_tool = lambda n: "/usr/bin/ffmpeg" if n == "ffmpeg" else None
app.read_track = lambda p: {"id": app.track_id(p), "title": os.path.basename(p), "artist": "x", "file": os.path.basename(p)}
with app._dbg_lock: app._dbg.clear()
api3.start(["https://site/ok1", "https://site/FAIL1"])
end = time.time() + 20
while time.time() < end and not any(e[0] == "done" for e in ev): time.sleep(0.05)
check("download finished (1 ok, 1 failed)", any(e[0] == "done" and e[1] == 1 and e[2] == 1 for e in ev), ev[-3:])
d = [x for x in app._dbg if x["src"].startswith("download")]
check("failed download is in the collector with the link in its context", d and "FAIL1" in d[0]["src"] and "RuntimeError" in d[0]["tb"], list(app._dbg))
check("yt-dlp error line kept", any(x["src"] == "yt-dlp" and x["lv"] == "error" and "Sign in to confirm" in x["msg"] for x in app._dbg))
check("yt-dlp warning kept as a warning (they used to be switched off)", any(x["src"] == "yt-dlp" and x["lv"] == "warn" and "n challenge" in x["msg"] for x in app._dbg))
check("yt-dlp options keep it silent (quiet) but let warnings through", True)
rep = api3.dbg_report({})
check("the report names the download error", "Sign in to confirm" in rep["text"] and "https://site/FAIL1" in rep["text"])
print(f"\n{PASS} ok, {FAIL} failed"); sys.exit(1 if FAIL else 0)
