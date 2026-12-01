"""Audio engine of the UI in a real Chromium: gaps between tracks, trimming, crossfade, normalization, skipping."""
import base64, io, json, os, shutil, sys, tempfile, time
from playwright.sync_api import sync_playwright
from PIL import Image
APP = os.environ.get("APP_DIR", "Resona")
sys.path.insert(0, APP); os.environ["RESONA_HOME"] = tempfile.mkdtemp(prefix="resona-ta-")
import appcompat as app
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1; print("  ok  ", n)
    else: FAIL += 1; print("  FAIL", n, x)

cache = tempfile.mkdtemp(prefix="resona-tc-")
media = app.MediaServer(cache)
page = open(f"{APP}/ui.html", encoding="utf-8").read()
with Image.open(f"{APP}/icon.png") as im:
    b = io.BytesIO(); im.convert("RGBA").resize((160, 160)).save(b, "PNG")
page = page.replace("__LOGO__", "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()).replace("__VERSION__", "test")
media.page = page.encode()
T = {}
for n in ("t1", "t2", "t3", "t4"):
    T[n] = media.register(os.path.abspath(f"audio_t/{n}.mp3"))
base = media.base
INIT = """
window.__mock = async (k, ...a) => { if (k === 'boot') return {media: '%s', engine:'t', version:'t', ffmpeg:true, deno:true, mini_ok:false, accounts:false, music_dirs:[], view:'list', my_view:'list', ac_view:'list', ac_service:'spotify'}; if (k==='played') return 1; return undefined; };
window.pywebview = {api: new Proxy({}, {get:(t,k)=>(...a)=>window.__mock(k,...a)})};
""" % base

TRACKS = [dict(id=T["t1"], title="One", artist="A", dur=8.0), dict(id=T["t2"], title="Two", artist="A", dur=8.0),
          dict(id=T["t3"], title="Three", artist="A", dur=8.0), dict(id=T["t4"], title="Four", artist="A", dur=8.0)]
PROBE = """
() => { window.__rms = []; const ctx = new AudioContext(); const sp = ctx.createScriptProcessor(512, 2, 1);
  AUS.forEach(a => ctx.createMediaElementSource(a).connect(sp)); sp.connect(ctx.destination);
  const t0 = performance.now();
  sp.onaudioprocess = e => { const d = e.inputBuffer.getChannelData(0); let s = 0; for (let i = 0; i < d.length; i++) s += d[i]*d[i];
    window.__rms.push([performance.now() - t0, Math.sqrt(s / d.length)]); };
  return ctx.resume().then(() => ctx.state); }
"""

def silences(rms, thr=0.003, minlen=0.012):
    """gaps (seconds) of near-silence between the first sound and the last sound"""
    snd = [i for i, (t, r) in enumerate(rms) if r > thr]
    if not snd: return [], 0
    out, run = [], None
    for i in range(snd[0], snd[-1] + 1):
        if rms[i][1] <= thr:
            run = run or i
        elif run is not None:
            L = (rms[i][0] - rms[run][0]) / 1000
            if L >= minlen: out.append(round(L, 3))
            run = None
    return out, (rms[snd[-1]][0] - rms[snd[0]][0]) / 1000

def fresh(br, **prefs):
    pg = br.new_page(viewport={"width": 1280, "height": 820})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script(INIT)
    pg.goto(base + "/ui"); pg.evaluate("window.dispatchEvent(new Event('pywebviewready'))"); pg.wait_for_timeout(400)
    pg.evaluate("p => Object.assign(P, p)", dict(volume=1, **prefs))
    pg.evaluate("applyVol()")
    st = pg.evaluate(PROBE); assert st == "running", st
    return pg, errs

def play_list(pg, ids, start=0):
    pg.evaluate("([l,s]) => { window.__rms.length = 0; playRow(l[s], l) }", [[TRACKS[i] for i in ids], start])

with sync_playwright() as p:
    br = p.chromium.launch(args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required", "--disable-gpu"])

    print("Baseline: gapless off, trimming off (what the file itself contains)")
    pg, errs = fresh(br, gapless=False, trim=False, xfade=0)
    play_list(pg, [0, 1]); pg.wait_for_timeout(17000)
    g, span = silences(pg.evaluate("__rms"))
    print("   silences:", g, "span", round(span, 2))
    check("baseline has the silence of the files (about 1.2 + 0.4 s)", g and max(g) > 1.3, g)
    pg.close()

    print("Gapless + trimming")
    pg, errs = fresh(br, gapless=True, trim=True, xfade=0)
    play_list(pg, [0, 1]); pg.wait_for_timeout(1500)
    check("analysis of track 1 arrived", pg.evaluate("!!anaOf(cur)"), pg.evaluate("JSON.stringify(anaOf(cur))"))
    check("next track is preloaded on the other player", pg.evaluate("!!pre && pre.id === Q[1].id && pre.el !== au"))
    pg.wait_for_timeout(15500)
    g, span = silences(pg.evaluate("__rms"))
    print("   silences:", g, "span", round(span, 2))
    check("no audible gap between the tracks (< 60 ms)", not g or max(g) < 0.06, g)
    check("silence of the files is skipped (span shorter than tones+margin)", span < 6.2 + 6.9 + 0.8, span)
    check("second track is the active one", pg.evaluate("cur.id") == T["t2"])
    check("no JS errors", not errs, errs)
    pg.close()

    print("Crossfade 3 s")
    pg, errs = fresh(br, gapless=True, trim=True, xfade=3)
    play_list(pg, [0, 1]); pg.wait_for_timeout(1500)
    seen = {"fade": False, "both": False}
    t0 = time.time(); mid = []
    while time.time() - t0 < 14:
        st = pg.evaluate("({xf: !!xf, g: AUS.map(a => +(a._g == null ? 1 : a._g).toFixed(2)), v: AUS.map(a => +a.volume.toFixed(2)), cur: cur.id, pa: AUS.map(a=>a.paused)})")
        if st["xf"]:
            seen["fade"] = True
            if not any(st["pa"]): mid.append(st)
        pg.wait_for_timeout(200)
    check("a crossfade happened", seen["fade"])
    check("both players sounded together during the fade", len(mid) >= 5, len(mid))
    check("volumes cross (one up, one down)", any(m["v"][0] > 0.2 and m["v"][1] > 0.2 for m in mid), mid[:3])
    g, span = silences(pg.evaluate("__rms"))
    print("   silences:", g, "span", round(span, 2))
    check("no silence during the crossfade", not g or max(g) < 0.06, g)
    check("after the fade the old player is empty", pg.evaluate("AUS.filter(a => a !== au).every(a => !a.getAttribute('src') || a === (pre && pre.el))"))
    check("no JS errors", not errs, errs)
    pg.close()

    print("Normalization (loud track turned down, quiet one not boosted)")
    pg, errs = fresh(br, gapless=False, trim=False, xfade=0, norm=True, norm_level="normal")
    play_list(pg, [2, 3]); pg.wait_for_timeout(2500)
    vol3 = pg.evaluate("au.volume")
    print("   loud track volume", vol3, "lufs", pg.evaluate("JSON.stringify(anaOf(cur))"))
    check("loud track (-5 LUFS) is turned down to about -14", 0.3 < vol3 < 0.4, vol3)
    pg.evaluate("playRow(Q[1], Q)"); pg.wait_for_timeout(2500)
    vol4 = pg.evaluate("au.volume")
    check("quiet track (-30 LUFS) is not boosted", abs(vol4 - 1) < 0.01, vol4)
    pg.evaluate("P.norm = false; renorm()"); pg.evaluate("playRow(Q[0], Q)"); pg.wait_for_timeout(2000)
    check("normalization off -> full volume again", abs(pg.evaluate("au.volume") - 1) < 0.01)
    pg.close()

    print("Skipping and pausing")
    pg, errs = fresh(br, gapless=True, trim=True, xfade=3)
    play_list(pg, [0, 1, 2]); pg.wait_for_timeout(1200)
    t0 = time.time(); pg.evaluate("next(false)")
    pg.wait_for_function("!au.paused && au.currentTime > 0.05", timeout=3000)
    check("manual next starts the preloaded track at once (< 400 ms)", time.time() - t0 < 0.4, time.time() - t0)
    pg.wait_for_timeout(400)
    check("skipped player fades out and is emptied", pg.evaluate("AUS.filter(a => a !== au).every(a => a.paused)"))
    pg.evaluate("pauseNow()"); pg.wait_for_timeout(300)
    check("pause works", pg.evaluate("au.paused"))
    pg.evaluate("playNow()"); pg.wait_for_timeout(500)
    check("resume works", pg.evaluate("!au.paused"))
    pg.evaluate("prev()"); pg.wait_for_timeout(500)
    check("prev goes back", pg.evaluate("cur.id") in (T["t1"], T["t2"]))
    check("no JS errors", not errs, errs)
    pg.close()

    print("Repeat one is a seamless loop")
    pg, errs = fresh(br, gapless=True, trim=True, xfade=0, repeat="one")
    play_list(pg, [0, 1]); pg.evaluate("applyLoop()")
    check("loop flag on the active player", pg.evaluate("au.loop"))
    pg.close()
    br.close()
print(f"\n{PASS} ok, {FAIL} failed"); sys.exit(1 if FAIL else 0)
