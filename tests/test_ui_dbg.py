"""Debug button, end to end: the real ui.html in Chromium talks to the REAL Python Api (through a bridge that behaves
like pywebview: errors of Python calls reject the promise with {message, name, stack})."""
import base64, io, json, os, shutil, subprocess, sys, tempfile, threading, time, traceback
import testenv
home = tempfile.mkdtemp(prefix="resona-uidbg-"); os.environ["RESONA_HOME"] = home
os.environ["USERNAME"] = "mariorossi"
shutil.copy(os.path.join(testenv.SRC, "icon.png"), home)
import appcompat as app
from playwright.sync_api import sync_playwright
from PIL import Image
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1; print("  ok  ", n)
    else: FAIL += 1; print("  FAIL", n, x)

with Image.open("Resona/icon.png") as im:
    b = io.BytesIO(); im.convert("RGBA").resize((160, 160)).save(b, "PNG")
logo = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
src = open("Resona/ui.html", encoding="utf-8").read().replace("__LOGO__", logo).replace("__VERSION__", app.VERSION)
os.makedirs("shots", exist_ok=True)
open("shots/ui_dbg.html", "w", encoding="utf-8").write(src)

class FakeYt:
    class version: __version__ = "2026.10.01"
media = app.MediaServer(app.CACHE_DIR)
api = app.Api(FakeYt, media)
pending = []
class Win:
    def evaluate_js(self, code): pending.append(code)
api._win = Win()
app.install_diagnostics()
opened = []
real_popen = subprocess.Popen
class FakePopen:
    def __init__(self, *a, **k): opened.append(a)

def bridge(name, args):
    try:
        if name.startswith("_"): raise AttributeError(name)
        return {"v": getattr(api, name)(*args)}
    except Exception as e:
        return {"err": {"message": str(e), "name": type(e).__name__, "stack": traceback.format_exc()}}

INIT = r"""
window.pywebview = {api: new Proxy({}, {get: (_, k) => (...a) => window.py_call(k, a).then(r => { if (r && r.err) throw r.err; return r.v; })})};
"""
with sync_playwright() as p:
    br = p.chromium.launch(args=["--no-sandbox"])
    ctx = br.new_context(viewport={"width": 1360, "height": 860}, permissions=["clipboard-read", "clipboard-write"])
    pg = ctx.new_page()
    perrs = []
    pg.on("pageerror", lambda e: perrs.append(str(e)))
    pg.expose_function("py_call", bridge)
    pg.add_init_script(INIT)
    pg.goto("file://" + os.path.abspath("shots/ui_dbg.html"))
    pg.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
    def pump():
        while pending: pg.evaluate(pending.pop(0))
    def wait(ms=400):
        pg.wait_for_timeout(ms); pump()
    wait(900)

    print("start")
    check("Debug button is in the header, next to the gear", pg.locator("#dbgBtn").is_visible() and pg.evaluate("document.getElementById('dbgBtn').nextElementSibling.id") == "gear")
    check("no badge when nothing went wrong", pg.locator("#dbgBdg").is_hidden())
    pg.screenshot(path="shots/dbg-header.png", clip={"x": 760, "y": 0, "width": 600, "height": 80})

    print("errors of the page reach Python")
    pg.evaluate("setTimeout(()=>{throw new Error('kaboom in page')},0)"); wait(500)
    check("script error is in the collector", any("kaboom in page" in e["msg"] and e["src"] == "page · error" for e in app._dbg), list(app._dbg))
    check("badge shows 1", pg.locator("#dbgBdg").is_visible() and pg.inner_text("#dbgBdg") == "1", pg.inner_text("#dbgBdg"))
    pg.evaluate("setTimeout(()=>{Promise.reject(new Error('rejected promise'))},0)"); wait(400)
    check("unhandled promise rejection", any("rejected promise" in e["msg"] for e in app._dbg))
    pg.evaluate("console.error('oops', {a: 1}, 'token=abcdef0123456789SECRETVALUE')"); wait(400)
    check("console.error", any(e["src"] == "page · console" and "oops" in e["msg"] for e in app._dbg))
    pg.evaluate("void call('does_not_exist')"); wait(500)
    e = [e for e in app._dbg if e["src"] == "page · api · does_not_exist"]
    check("a Python call that fails: the page notes it with the Python traceback", e and "AttributeError" in e[0]["tb"], list(app._dbg)[-3:])
    # the same failure inside pywebview would be logged by its logger; the handler of the collector has it too
    pg.evaluate("ui.toast('Update failed: nope', 'err')"); wait(300)
    check("error toasts the user saw are kept as warnings", any(e["lv"] == "warn" and "Update failed: nope" in e["msg"] for e in app._dbg))
    n = app.dbg_count()
    check("badge counts errors (not warnings)", pg.inner_text("#dbgBdg") == str(n), (pg.inner_text("#dbgBdg"), n))
    pg.evaluate("window.__t=()=>{throw new Error('twin')};setTimeout(__t,0);setTimeout(__t,5)"); wait(500)
    check("the same error twice in a row is folded", sum(1 for e in app._dbg if "twin" in e["msg"]) == 1, [(e["src"], e["msg"][:50], e["n"]) for e in app._dbg])

    print("errors of Python reach the page")
    def bad(): raise OSError("disk exploded")
    t = threading.Thread(target=bad, name="downloader"); t.start(); t.join()
    time.sleep(0.8); wait(300)
    check("an error in a Python thread moves the badge by itself", pg.inner_text("#dbgBdg") == str(app.dbg_count()), (pg.inner_text("#dbgBdg"), app.dbg_count()))

    print("the button")
    before = set(os.listdir(app.DBG_DIR)) if os.path.isdir(app.DBG_DIR) else set()
    pg.click("#dbgBtn"); wait(1200)
    check("opens Settings on the Debug pane", pg.locator('.pane[data-p="debug"]').is_visible() and pg.locator("#pop.open").count() == 1)
    check("the nav entry shows the red dot", pg.locator("#nbDbg").is_visible())
    txt = pg.input_value("#dbgTxt")
    check("report appears in the pane", txt.startswith("RESONA DEBUG REPORT") and len(txt) > 1500, txt[:120])
    for needle in ("kaboom in page", "rejected promise", "does_not_exist", "disk exploded", "Update failed: nope", "oops",
                   "Window 1360x860", "Last actions of the page", "boot", "===== SYSTEM =====", "Resona " + app.VERSION):
        check("report contains: " + needle, needle in txt)
    check("secrets are not in the report", "SECRETVALUE" not in txt and "mariorossi" not in txt)
    new = set(os.listdir(app.DBG_DIR)) - before
    check("a file was saved in the Debug folder", len(new) == 1 and open(os.path.join(app.DBG_DIR, new.pop()), encoding="utf-8-sig").read() == txt)
    note = pg.inner_text("#dbgNote")
    print("   note:", note[:140])
    check("the note says what happened (saved, with the file name)", "resona-debug-" in note)
    check("Copy again and Show file are enabled", pg.locator("#dbgCopy").is_enabled() and pg.locator("#dbgShow").is_enabled())
    clip = pg.evaluate("navigator.clipboard.readText().catch(e=>'ERR '+e)")
    check("the report is on the clipboard (JS fallback, Python cannot on Linux)", clip.replace("\r\n", "\n") == txt.replace("\r\n", "\n") or clip.startswith("ERR"), clip[:80])
    print("   clipboard:", "readable" if not clip.startswith("ERR") else clip[:60])
    pg.screenshot(path="shots/dbg-pane.png")
    subprocess.Popen = FakePopen
    try:
        pg.click("#dbgShow"); wait(300)
        check("Show file → Python opens it", opened and "debug" in str(opened[-1]), opened)
        opened.clear()
        pg.click("#dbgFolder"); wait(300)
        check("Open folder → Python opens the folder", opened and "debug" in str(opened[-1]), opened)
    finally:
        subprocess.Popen = real_popen
    check("folder name is shown", "debug" in pg.inner_text("#dbgDir"), pg.inner_text("#dbgDir"))
    check("summary says how many errors", "errors captured" in pg.inner_text("#dbgSumT") and pg.locator("#dbgSum.bad").count() == 1, pg.inner_text("#dbgSumT"))

    print("clear and test")
    pg.click("#dbgClr"); wait(500)
    check("Clear empties collector and badge", app.dbg_count() == 0 and pg.locator("#dbgBdg").is_hidden() and pg.locator("#nbDbg").is_hidden())
    check("summary is calm again", "No errors" in pg.inner_text("#dbgSumT") and pg.locator("#dbgSum.bad").count() == 0)
    pg.click("#dbgTest"); wait(500)
    check("test error goes through the same road", any(e["src"] == "page · test" for e in app._dbg) and pg.inner_text("#dbgBdg") == "1")
    pg.click("#dbgGo"); wait(1200)
    check("report has the test line", "Test error made with the Debug button" in pg.input_value("#dbgTxt"))
    pg.screenshot(path="shots/dbg-pane2.png")

    print("shortcut and nav")
    pg.click("#popX"); wait(500)
    check("Settings closed", pg.locator("#pop.open").count() == 0)
    files0 = len(os.listdir(app.DBG_DIR))
    pg.keyboard.press("Control+Shift+D"); wait(1300)
    check("Ctrl+Shift+D opens the pane and collects", pg.locator('.pane[data-p="debug"]').is_visible() and len(os.listdir(app.DBG_DIR)) == files0 + 1)
    pg.click('#popNav [data-p="look"]'); wait(300); pg.click('#popNav [data-p="debug"]'); wait(500)
    check("Debug entry of the nav works", pg.locator('.pane[data-p="debug"]').is_visible() and pg.locator('.pane:visible').count() == 1)
    check("pane keeps the last report", pg.input_value("#dbgTxt").startswith("RESONA DEBUG REPORT"))
    for pane in ["look", "play", "dl", "ext", "sys", "upd", "about"]:
        pg.click(f'#popNav [data-p="{pane}"]'); wait(250)
        check(f"other pane still works: {pane}", pg.locator(f'.pane[data-p="{pane}"]').is_visible())
    real = [e for e in perrs if "kaboom" not in e and "rejected promise" not in e and "twin" not in e]
    check("no unexpected page errors", not real, real)
    br.close()
print(f"\n{PASS} ok, {FAIL} failed"); sys.exit(1 if FAIL else 0)
