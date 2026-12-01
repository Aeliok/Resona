"""Download pool: 1-20 at the same time, jobs added while running, cancel, duplicates, single remote track."""
import os, sys, tempfile, threading, time, shutil, subprocess
import testenv
home = tempfile.mkdtemp(prefix="resona-dl-"); os.environ["RESONA_HOME"] = home
shutil.copy(os.path.join(testenv.SRC, "icon.png"), home)
import appcompat as app, svcompat as S
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1; print("  ok  ", n)
    else: FAIL += 1; print("  FAIL", n, x)

OUT = tempfile.mkdtemp(prefix="resona-out-")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=1", "-c:a", "libmp3lame", os.path.join(home, "base.mp3")], check=True)

class Cancelled(Exception): pass
class FakeYT:
    class utils: DownloadCancelled = Cancelled
    class postprocessor:
        class PostProcessor:
            def __init__(self, ydl): pass
    lock = threading.Lock(); cur = 0; peak = 0; started = []
    class YoutubeDL:
        def __init__(self, opts): self.o = opts
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def add_post_processor(self, *a, **k): pass
        def extract_info(self, url, download=False):
            if not download:                    # playlist expansion
                if "playlist" in url:
                    return {"entries": [{"title": f"P{i}", "webpage_url": f"https://v/{i}"} for i in range(6)]}
                return {"title": "Single " + url[-3:]}
            F = FakeYT
            with F.lock:
                F.cur += 1; F.peak = max(F.peak, F.cur); F.started.append(url)
            try:
                for k in range(5):
                    time.sleep(0.12)
                    for h in self.o["progress_hooks"]:
                        h({"status": "downloading", "downloaded_bytes": (k + 1) * 20, "total_bytes": 100, "speed": 1e6})
                if "FAIL" in url: raise RuntimeError("boom")
                name = os.path.join(self.o["paths"]["home"], os.path.basename(url).replace(":", "_").replace("?", "_") + ".mp3")
                shutil.copy(os.path.join(home, "base.mp3"), name)
                for h in self.o["progress_hooks"]: h({"status": "finished"})
                return {"requested_downloads": [{"filepath": name}], "title": url}
            finally:
                with F.lock: F.cur -= 1

media = app.MediaServer(app.CACHE_DIR)
api = app.Api(FakeYT, media)
ev = []; lk = threading.Lock()
api._js = lambda fn, *a: (lk.acquire(), ev.append((fn,) + a), lk.release())
api._prefs["folder"] = OUT
app.find_tool = lambda n: "/usr/bin/ffmpeg" if n == "ffmpeg" else None
app.read_track = lambda p: {"id": app.track_id(p), "title": os.path.basename(p), "artist": "x", "file": os.path.basename(p)}
def waitdone(t=30):
    end = time.time() + t
    while time.time() < end:
        if any(e[0] == "done" for e in ev): return True
        time.sleep(0.05)
    return False
def reset():
    ev.clear(); FakeYT.peak = 0; FakeYT.started.clear()

print("parallel = 4, 10 links")
api._prefs["parallel"] = 4; reset()
urls = [f"https://site/t{i}" for i in range(10)]
r = api.start(urls)
check("start ok", r["ok"] and not r["busy"], r)
check("finished", waitdone(), ev[-3:])
check("never more than 4 at once", FakeYT.peak == 4, FakeYT.peak)
d = [e for e in ev if e[0] == "done"][0]
check("done counts", d[1] == 10 and d[2] == 0, d)
ids = [e[1] for e in ev if e[0] == "add"]
check("global unique ids", len(set(ids)) == 10, ids)
check("all in Downloaded", len(api._dls) == 10, len(api._dls))
check("progress batched", any(e[0] == "progressMany" for e in ev) and not any(e[0] == "progress" for e in ev))

print("parallel = 1")
api._prefs["parallel"] = 1; reset()
api.start(urls[:4]); waitdone()
check("1 at a time", FakeYT.peak == 1, FakeYT.peak)

print("parallel = 20 with a playlist")
api._prefs["parallel"] = 20; reset()
api.start(["https://site/playlist?list=1"]); waitdone()
check("playlist expanded into 6 jobs, all 6 together", FakeYT.peak == 6, FakeYT.peak)

print("links added while running join the same burst")
api._prefs["parallel"] = 2; reset()
r1 = api.start(urls[:5]); time.sleep(0.3)
r2 = api.start(["https://site/late1", "https://site/late2"])
check("second start accepted while busy", r2["ok"] and r2["busy"], r2)
check("one 'done' at the end only", waitdone() and (time.sleep(0.5) or True))
dones = [e for e in ev if e[0] == "done"]
check("exactly one done event, 7 tracks", len(dones) == 1 and dones[0][1] == 7, dones)
check("never more than 2", FakeYT.peak == 2, FakeYT.peak)

print("raising the limit while running")
api._prefs["parallel"] = 1; reset()
api.start(urls[:8]); time.sleep(0.4)
api._prefs["parallel"] = 5; api._spawn()
waitdone()
check("more workers appeared", FakeYT.peak >= 4, FakeYT.peak)

print("errors and duplicates")
api._prefs["parallel"] = 3; reset()
api.start(["https://site/ok1", "https://site/FAIL1", "not a link"]); waitdone()
d = [e for e in ev if e[0] == "done"][0]
check("1 ok, 2 failed", d[1] == 1 and d[2] == 2, d)
check("error text reaches the row", any(e[0] == "state" and e[2] is False and "boom" in e[3] for e in ev))

print("cancel")
api._prefs["parallel"] = 2; reset()
api.start(urls); time.sleep(0.3); api.cancel(); waitdone()
d = [e for e in ev if e[0] == "done"][0]
check("cancelled flag", d[3] is True, d)
check("pool is idle again", not api._q and api._q_run == 0 and api._q_workers == 0, (len(api._q), api._q_run, api._q_workers))
r = api.start(urls[:2]); check("can start again right after", r["ok"], r); reset(); waitdone()

print("single track from an account")
class FakeHub:
    def meta(self, rid): return {"svc": "soundcloud", "nid": "1", "title": "Song", "artist": "Art", "dur": 100, "web": "https://sc/song-1"} if rid == "a" * 16 else None
    def download_target(self, rid): return ("Art - Song", "https://sc/song-1", None)
api._hub = FakeHub(); reset(); api._prefs["parallel"] = 3
r = api.svc_download("a" * 16)
check("accepted", r["ok"], r); waitdone()
check("toast says it is in Downloaded", any(e[0] == "toast" and "Downloaded" in e[1] for e in ev), [e for e in ev if e[0] == "toast"])
check("registered in the Downloaded list", any("song-1" in p for p, t in api._dls))
r = api.svc_download("b" * 16); check("unknown track refused", not r["ok"], r)
reset(); r1 = api.svc_download("a" * 16); r2 = api.svc_download("a" * 16)
waitdone(); st = [e for e in ev if e[0] == "state"]
check("same track twice is not downloaded twice", sum(1 for e in st if e[3] == "Done") == 1 and any("Already" in str(e[3]) for e in st), st)
print(f"\n{PASS} ok, {FAIL} failed"); sys.exit(1 if FAIL else 0)
