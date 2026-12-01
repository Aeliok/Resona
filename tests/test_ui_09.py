import base64, io, json, os
from playwright.sync_api import sync_playwright
from PIL import Image
APP = os.environ.get("APP_DIR", "Resona")
src = open(f"{APP}/ui.html", encoding="utf-8").read()
with Image.open(f"{APP}/icon.png") as im:
    b = io.BytesIO(); im.convert("RGBA").resize((160, 160)).save(b, "PNG")
src = src.replace("__LOGO__", "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()).replace("__VERSION__", "0.8.21R")
open("shots/ui_09.html", "w", encoding="utf-8").write(src)
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1; print("  ok  ", n)
    else: FAIL += 1; print("  FAIL", n, x)
INIT = """
window.__calls=[]; window.__prefs={mode:'music',vid_res:'1080',vid_fmt:'mp4',vid_audio:true,vid_folder:'C:\\\\Users\\\\a\\\\Videos\\\\Resona',vid_sort:'added',vid_desc:true,fmt:'mp3',q:'320'};
window.__vids=[{id:'v1',name:'Alpha clip',ext:'mp4',size:5242880,mtime:300},{id:'v2',name:'Beta reel',ext:'mkv',size:1048576,mtime:200},{id:'v3',name:'Zeta',ext:'webm',size:9437184,mtime:100}];
window.__mock = async (k, ...a) => {
  window.__calls.push([k, ...a]);
  switch (k) {
    case 'boot': return Object.assign({media:'', engine:'t', version:'0.8.21R', ffmpeg:true, deno:true, mini_ok:true, accounts:true, music_dirs:[], view:'list', my_view:'list', ac_view:'list', ac_service:'soundcloud'}, window.__prefs);
    case 'set_pref': window.__prefs[a[0]]=a[1]; return a[1];
    case 'vid_list': return {ok:true, items:window.__vids.slice(), folder:'C:\\\\Users\\\\a\\\\Videos\\\\Resona'};
    case 'vid_thumb': return {ok:true, img:'data:image/gif;base64,R0lGODlhAQABAAAAACw=', dur:125, res:'1080p'};
    case 'vid_open': return {ok:true};
    case 'vid_reveal': return {ok:true};
    case 'vid_delete': window.__vids=window.__vids.filter(v=>v.id!==a[0]); return {ok:true};
    case 'start': return {ok:true, busy:false};
    case 'svc_download': return {ok:true, busy:false};
    case 'pick_vid_folder': return 'D:\\\\Clips';
    case 'vid_folder_open': return true;
    default: return undefined;
  }
};
window.pywebview = {api: new Proxy({}, {get:(t,k)=>(...a)=>window.__mock(k,...a)})};
"""

with sync_playwright() as p:
    br = p.chromium.launch(args=["--no-sandbox"])
    pg = br.new_page(viewport={"width": 1500, "height": 900}); pg.set_default_timeout(4000)
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script(INIT); pg.goto("file://" + os.path.abspath("shots/ui_09.html"))
    pg.evaluate("window.dispatchEvent(new Event('pywebviewready'))"); pg.wait_for_timeout(600)
    pg.evaluate("""(()=>{const b=document.createElement('div');b.className='vbox';b.id='tbox';b.style.cssText='position:fixed;left:20px;top:100px;width:300px;z-index:99';
      b.innerHTML='<div class="card" style="position:static;width:250px"><div class="art"><div class="cov"></div></div><div class="txt"><b class="t">Title</b><span class="a">Artist</span></div></div>';document.body.appendChild(b)})()""")
    rad = lambda sel: pg.evaluate("(s)=>getComputedStyle(document.querySelector(s)).borderTopLeftRadius", sel)
    check("covers are rounded squares by default", rad("#tbox .art") != "50%" and pg.evaluate("document.body.dataset.round") == "off", rad("#tbox .art"))
    fs = pg.evaluate("parseFloat(getComputedStyle(document.querySelector('#tbox .t')).fontSize)")
    check("grid title is bigger", fs >= 16, fs)
    check("grid covers are a bit smaller", 165 <= pg.evaluate("MINW") <= 190, pg.evaluate("MINW"))
    pg.evaluate("setPref('round_cov',true)"); pg.wait_for_timeout(200)
    check("toggle makes covers circles", pg.evaluate("document.body.dataset.round") == "on" and pg.evaluate("getComputedStyle(document.querySelector('#tbox .cov')).borderTopLeftRadius") in ("50%", "125px"), rad("#tbox .cov"))
    check("round_cov saved through set_pref", ["set_pref", "round_cov", True] in pg.evaluate("window.__calls"))
    check("full-screen cover frame is round too", pg.evaluate("getComputedStyle(document.querySelector('.np-cwrap')).borderTopLeftRadius") == "50%" and pg.evaluate("getComputedStyle(document.querySelector('.np-cover')).borderTopLeftRadius") == "50%")
    check("no logo picture in the header", pg.locator("header .logo").count() == 0 and pg.locator(".brand .bn b").inner_text().lower() == "resona")
    pg.evaluate("""(()=>{const b=document.createElement('div');b.className='vbox list';b.id='lbox';b.style.cssText='position:fixed;left:20px;top:500px;width:600px;z-index:99';
      b.innerHTML='<div class="card" style="position:static"><div class="art"><div class="cov"></div></div><div class="txt"><b class="t">T</b><span class="a">A</span></div></div>';document.body.appendChild(b)})()""")
    check("list covers are bigger (60px)", pg.evaluate("document.querySelector('#lbox .art').getBoundingClientRect().width") == 60 and pg.evaluate("LROW") >= 76)
    pg.screenshot(path="shots/ui_09_round.png")
    pg.evaluate("setPref('round_cov',false)")
    # settings switches exist and flip
    pg.click("#gear"); pg.wait_for_timeout(500)
    check("both switches are in Appearance", pg.locator("button.tgl[data-k=round_cov]").count() == 1 and pg.locator("button.tgl[data-k=rest_bar]").count() == 1)
    pg.click("button.tgl[data-k=rest_bar]"); pg.wait_for_timeout(200)
    check("clicking the switch sets rest_bar", pg.evaluate("P.rest_bar") is True and pg.evaluate("document.body.dataset.rest") == "on")
    pg.keyboard.press("Escape")
    # idle bar: make the bar live (not .off), wait for the rest timer
    pg.evaluate("document.getElementById('bar').classList.remove('off');barWake()")
    pg.mouse.move(600, 300); pg.wait_for_timeout(300)
    check("bar is open while the mouse moves", "rest" not in (pg.get_attribute("#bar", "class") or ""))
    pg.wait_for_timeout(4300)
    check("bar folds when idle", "rest" in pg.get_attribute("#bar", "class"))
    pg.wait_for_timeout(600)
    y = pg.evaluate("document.getElementById('bar').getBoundingClientRect().top")
    check("it still peeks out (not gone)", 900 - 40 < y < 900 - 8, y)
    pg.screenshot(path="shots/ui_09_rest.png")
    pg.mouse.move(600, 500); pg.wait_for_timeout(300)
    check("moving elsewhere keeps it folded", "rest" in pg.get_attribute("#bar", "class"))
    pg.mouse.move(600, 880); pg.wait_for_timeout(700)
    y = pg.evaluate("document.getElementById('bar').getBoundingClientRect().top")
    check("mouse at the bottom opens it as before", abs(y - (900 - 88)) < 3, y)
    pg.evaluate("setPref('rest_bar',false)"); pg.wait_for_timeout(300)
    pg.mouse.move(10, 10); pg.wait_for_timeout(4300)
    check("switch off: bar never folds", "rest" not in pg.get_attribute("#bar", "class"))
    # Windows media controls
    pg.evaluate("window.__calls.length=0;cur={id:'t9',title:'Song',artist:'Ar',album:'Al'};smtcPush()"); pg.wait_for_timeout(250)
    sc = [c for c in pg.evaluate("window.__calls") if c[0] == "smtc_update"]
    check("page tells Windows what is playing", sc and sc[-1][1]["id"] == "t9" and sc[-1][1]["title"] == "Song" and "cover" in sc[-1][1] and sc[-1][1]["playing"] is False, sc)
    pg.evaluate("window.__calls.length=0;cur=null;smtcPush()"); pg.wait_for_timeout(100)
    check("nothing playing: Windows is told", [c for c in pg.evaluate("window.__calls") if c[0] == "smtc_update"] == [["smtc_update", None]])
    check("Windows buttons are handled by the page", pg.evaluate("typeof window.smtcCmd") == "function")
    check("switch 'Windows media controls' exists", pg.locator("button.tgl[data-k=smtc]").count() == 1)
    check("no page errors", not errs, errs)
    br.close()
print(PASS, "passed,", FAIL, "failed")
raise SystemExit(1 if FAIL else 0)
