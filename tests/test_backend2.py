"""Backend of the updates and the tray (with fakes)."""
import hashlib, http.server, io, json, os, shutil, subprocess, sys, tempfile, threading, time, types
import testenv
home = tempfile.mkdtemp(prefix="resona-b2-"); os.environ["RESONA_HOME"] = home
shutil.copy(os.path.join(testenv.SRC, "icon.png"), home)
import appcompat as app
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1; print("  ok  ", n)
    else: FAIL += 1; print("  FAIL", n, x)

mus = tempfile.mkdtemp(prefix="resona-mus-")
files = []
for i, (nm, f) in enumerate([("Artist A - Song One", 440), ("Artist B - Song Two", 550), ("Artist C - Song Three", 660)]):
    p = os.path.join(mus, nm + ".mp3")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={f}:d=2", "-metadata", f"title={nm.split(' - ')[1]}", "-metadata", f"artist={nm.split(' - ')[0]}", p], check=True)
    files.append(p)
media = app.MediaServer(app.CACHE_DIR)
ids = [media.register(p) for p in files]
api = app.Api(None, media)
sent = []; api._js = lambda fn, *a: sent.append((fn,) + a)

print("Update helpers")
check("version order", app.version_key("0.10R") > app.version_key("0.9R") > app.version_key("0.8R") and app.version_key("v1.0.1") > app.version_key("1.0"))
gh = {"tag_name": "v0.9R", "body": "notes sha256 " + "ab" * 32, "assets": [{"name": "Resona-Setup.exe", "browser_download_url": "https://github.com/o/r/releases/download/v0.9R/Resona-Setup.exe"}, {"name": "x.zip", "browser_download_url": "https://x"}]}
m = app.parse_manifest(gh)
check("GitHub release understood", m and m["version"] == "0.9R" and m["url"].endswith("Resona-Setup.exe") and m["sha256"] == "ab" * 32, m)
check("latest.json understood", app.parse_manifest({"version": "1.0R", "url": "https://h/s.exe", "sha256": "AB" * 32})["sha256"] == "ab" * 32)
check("source addresses", app.source_url("owner/repo") == "https://api.github.com/repos/owner/repo/releases/latest"
      and app.source_url("https://github.com/owner/repo") == "https://api.github.com/repos/owner/repo/releases/latest"
      and app.source_url("https://example.com/latest.json") == "https://example.com/latest.json" and app.source_url("http://x/y") == "" and app.source_url("") == "")
check("newer offered", app.check_app_update("o/r", "0.8R", lambda u: gh)["version"] == "0.9R")
check("same version not offered", app.check_app_update("o/r", "0.9R", lambda u: gh) is None)
check("http download address refused", app.check_app_update("o/r", "0.8R", lambda u: {"version": "9", "url": "http://x/s.exe"}) is None)
check("pypi: newer", app.newer_on_pypi("2026.1.1", lambda u: {"info": {"version": "2026.10.2"}}) == "2026.10.2")
check("pypi: same", app.newer_on_pypi("2026.10.2", lambda u: {"info": {"version": "2026.10.2"}}) == "")

# download with checksum from a local https-less fake opener
payload = b"MZ" + os.urandom(1_200_000)
class R:
    def __init__(self, b): self.b = io.BytesIO(b); self.headers = {"Content-Length": str(len(b))}
    def read(self, n): return self.b.read(n)
    def __enter__(self): return self
    def __exit__(self, *a): return False
op = lambda req, timeout=0: R(payload)
dest = os.path.join(home, "upd", "S.exe"); pr = []
app.download_installer("https://h/s.exe", hashlib.sha256(payload).hexdigest(), dest, pr.append, op)
check("installer downloaded and verified", os.path.getsize(dest) == len(payload) and pr and pr[-1] >= 90)
try: app.download_installer("https://h/s.exe", "00" * 32, dest + "2", None, op); check("wrong checksum refused", False)
except ValueError as e: check("wrong checksum refused", "checksum" in str(e) and not os.path.exists(dest + "2"))
try: app.download_installer("http://h/s.exe", "", dest, None, op); check("http refused", False)
except ValueError: check("http refused", True)
bad = lambda req, timeout=0: R(b"not an exe" * 200000)
try: app.download_installer("https://h/s.exe", "", dest + "3", None, bad); check("non-exe refused", False)
except ValueError: check("non-exe refused", True)

print("Api update flow")
class YT: 
    class version: __version__ = "2026.1.1"
api._yt = YT
api._get_json = lambda url, timeout=20: {"info": {"version": "2026.1.1"}} if "pypi" in url else gh
app.download_installer_orig = app.download_installer
api._prefs.update(update_url="o/r", auto_app=True)
app.VERSION_BAK = app.VERSION; app.VERSION = "0.8R"
app.download_installer = lambda url, sha, dest, progress=None, opener=None: app.download_installer_orig(url, sha256 if False else hashlib.sha256(payload).hexdigest(), dest, progress, op)
sent.clear(); api.upd_check(auto=True)
for _ in range(50):
    time.sleep(0.1)
    if api.upd_status()["ready"]: break
st = api.upd_status()
check("auto check found 0.9R and downloaded it", st["ready"] and st["app_new"]["version"] == "0.9R", st)
ran = []; api._run_installer = lambda p: ran.append(p)
quit_called = []; api.tray_quit = lambda: quit_called.append(1)
api.upd_install(); time.sleep(1.6)
check("installer started", ran and ran[0].endswith("Resona-Setup.exe"), ran)
check("app quits for the installer", quit_called)
asked = []
api._get_json = lambda url, timeout=20: asked.append(url) or {"tag_name": "v0.1R", "assets": []}
api._prefs.update(update_url=""); api._upd_app = None
api.upd_check(auto=False); time.sleep(0.4)
check("no address set: asks the official GitHub releases", asked == ["https://api.github.com/repos/Aeliok/Resona/releases/latest"], asked)
check("no address set: status shows the official source", api.upd_status()["source"] == "Aeliok/Resona")
sent.clear(); api._prefs["ytdlp_check"] = 0
api.update_engine(auto=False); time.sleep(0.5)
check("yt-dlp up to date message", any(e[0] == "toast" and "up to date" in e[1] for e in sent), [e for e in sent if e[0] == "toast"])

print("Tray")
class FakeIcon:
    def __init__(self, name, image, title, menu): self.title = title; self.menu = menu; self.ran = False; self.stopped = False
    def run_detached(self): self.ran = True
    def stop(self): self.stopped = True
class FakeMenu:
    SEPARATOR = object()
    def __init__(self, *items): self.items = items
FakeMI = lambda text, action, default=False: types.SimpleNamespace(text=text, action=action, default=default)
ps = types.SimpleNamespace(Icon=FakeIcon, Menu=FakeMenu, MenuItem=FakeMI)
from PIL import Image
tr = app.Tray(api, os.path.join(home, "icon.png"), ps, Image)
check("tray starts", tr.start() and tr.icon.ran)
texts = [getattr(i, "text", "-") for i in tr.icon.menu.items]
check("menu entries", texts == ["Show Resona", "-", "Play / Pause", "Previous", "Next", "-", "Quit"], texts)
check("default (left click) action is Show", tr.icon.menu.items[0].default)
sent.clear(); tr.icon.menu.items[2].action(); tr.icon.menu.items[3].action(); tr.icon.menu.items[4].action()
check("menu drives the player", [e[1] for e in sent if e[0] == "miniCmd"] == ["toggle", "prev", "next"], sent)
tr.title("A - B"); check("tooltip", tr.icon.title == "A - B")
ic = tr.icon; tr.stop(); check("stop", ic.stopped and tr.icon is None)
bad = app.Tray(api, os.path.join(home, "nope.png"), ps, Image); check("missing icon file: no crash, no tray", bad.start() is False)
api._tray = types.SimpleNamespace(ok=True, stop=lambda: None, title=lambda t: None); api._win = types.SimpleNamespace(hide=lambda: sent.append(("hide",)), destroy=lambda: None)
api._prefs.update(tray=True, close_tray=True); api._quitting = False
check("close to tray hides and cancels the close", api.on_closing() is False and ("hide",) in sent)
api._prefs["close_tray"] = False; check("without the option the window closes", api.on_closing() is True)
api._prefs["close_tray"] = True; api._quitting = True; check("quit really closes", api.on_closing() is True)
print(f"\n{PASS} ok, {FAIL} failed"); sys.exit(1 if FAIL else 0)
