import base64, io, json, os
from playwright.sync_api import sync_playwright
from PIL import Image
APP = os.environ.get("APP_DIR", "Resona")
src = open(f"{APP}/ui.html", encoding="utf-8").read()
with Image.open(f"{APP}/icon.png") as im:
    b = io.BytesIO(); im.convert("RGBA").resize((160, 160)).save(b, "PNG")
src = src.replace("__LOGO__", "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()).replace("__VERSION__", "0.8.21R")
open("shots/ui_31.html", "w", encoding="utf-8").write(src)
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
    pg.add_init_script(INIT); pg.goto("file://" + os.path.abspath("shots/ui_31.html"))
    pg.evaluate("window.dispatchEvent(new Event('pywebviewready'))"); pg.wait_for_timeout(600)
    # show the My Music and Accounts toolbars without needing data
    pg.evaluate("""()=>{for(const id of ['v-get','v-vid']){const e=document.getElementById(id);if(e)e.hidden=true}
      const m=document.getElementById('v-my');m.hidden=false;m.classList.add('in');document.getElementById('dirf')}""")
    pg.evaluate("document.querySelector('#myBar [data-role=dirf]').hidden=false")
    r = pg.evaluate("""()=>{const b=document.getElementById('myBar'),k=[...b.children].filter(e=>e.offsetParent&&!e.classList.contains('grow'));
      const R=b.getBoundingClientRect(),l=Math.min(...k.map(e=>e.getBoundingClientRect().left)),rr=Math.max(...k.map(e=>e.getBoundingClientRect().right));
      return {l:l-R.left,r:R.right-rr}}""")
    check("My Music toolbar is centred", abs(r["l"] - r["r"]) < 4, r)
    pg.screenshot(path="shots/ui_31_my.png")
    pg.evaluate("""()=>{document.getElementById('v-my').hidden=true;const a=document.getElementById('v-ac');a.hidden=false;a.classList.add('in');document.getElementById('acLib').hidden=false}""")
    pg.wait_for_timeout(200)
    hs = pg.evaluate("""()=>['acColl','acQ','acFind','acFindGo','acRev'].map(i=>{const e=document.getElementById(i),c=e.closest('.field,.sbox,.btn,.sq')||e;return [i,Math.round(c.getBoundingClientRect().height),Math.round((c.getBoundingClientRect().top+c.getBoundingClientRect().bottom)/2)]})""")
    hh = [h[1] for h in hs if h[0] != 'acFindGo']
    check("Accounts controls share one height and centre line", len(set(hh)) == 1 and len({h[2] for h in hs if h[0] != 'acFindGo'}) == 1, hs)
    check("search button sits inside the search box", pg.evaluate("document.getElementById('acFindGo').parentElement.classList.contains('sbox')"))
    check("reverse order is an icon button", pg.evaluate("getComputedStyle(document.getElementById('acRev')).borderRadius") != "" and pg.locator("#acRev span").count() == 0)
    pg.focus("#acFind"); pg.wait_for_timeout(500)
    check("focused search box gets a bright outline", "255, 255, 255" in pg.evaluate("getComputedStyle(document.querySelector('.sbox')).boxShadow"))
    pg.screenshot(path="shots/ui_31_ac.png", clip={"x": 0, "y": 180, "width": 1500, "height": 200})
    s = pg.evaluate("""()=>({ic:document.getElementById('bPrev').getBoundingClientRect().width,pl:document.getElementById('bPlay').getBoundingClientRect().width,
      bar:document.getElementById('bar').getBoundingClientRect().height,mute:document.getElementById('bMute').getBoundingClientRect().width,
      sl:document.getElementById('bSleep').getBoundingClientRect().width,sd:document.getElementById('bSide').getBoundingClientRect().width,op:document.getElementById('bOpen').getBoundingClientRect().width})""")
    check("bottom buttons are a bit bigger and uniform", s["ic"] == 44 and s["pl"] == 56 and s["bar"] == 88 and s["mute"] == s["sl"] == s["sd"] == s["op"] == 42, s)
    pg.evaluate("document.body.dataset.side='on';document.getElementById('sideIdle').hidden=true;document.getElementById('sideBody').hidden=false")
    pg.evaluate("""document.getElementById('sBg').style.setProperty('--bg','url("data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400"><rect width="400" height="400" fill="#c1121f"/><circle cx="200" cy="150" r="90" fill="#3a6fd8"/><path d="M190 230 L120 400 M210 230 L210 400 M225 230 L300 400" stroke="#0a4a3a" stroke-width="10"/></svg>')+'")')""")
    pg.wait_for_timeout(700)
    check("now-playing box has the ribbed cover background", pg.locator(".sp-ribs i").count() == 9 and "url(" in pg.evaluate("getComputedStyle(document.querySelector('.sp-ribs i')).backgroundImage") and pg.evaluate("getComputedStyle(document.querySelector('.sp-ribs i')).filter") == "none")
    xs = pg.evaluate("[...document.querySelectorAll('.sp-ribs i')].map(e=>getComputedStyle(e).backgroundPosition.split(',')[1].trim().split(' ')[0])")
    check("every strip shows a different slice", len(set(xs)) == 9, xs)
    pg.evaluate("""()=>{for(const id of ['v-ac']){document.getElementById(id).hidden=false}}""")
    t = pg.evaluate("""()=>{const n=document.getElementById('tabs').getBoundingClientRect();return [n.left, innerWidth-n.right]}""")
    check("top tabs are centred in the window", abs(t[0] - t[1]) < 3, t)
    check("page titles are gone", pg.locator(".vh h2").count() == 0)
    check("cover background is not clipped out of the box", pg.evaluate("getComputedStyle(document.querySelector('.sp-now')).overflow") == "hidden")
    pg.screenshot(path="shots/ui_31_side.png", clip={"x": 1150, "y": 50, "width": 350, "height": 520})
    pg.screenshot(path="shots/ui_31_full.png")
    pg.set_viewport_size({"width": 1264, "height": 781}); pg.wait_for_timeout(300)
    t = pg.evaluate("""()=>{const n=document.getElementById('tabs').getBoundingClientRect();return [n.left, innerWidth-n.right]}""")
    check("tabs stay centred at 1264 px", abs(t[0] - t[1]) < 3, t)
    pg.set_viewport_size({"width": 1500, "height": 900})
    pg.evaluate("document.getElementById('sT').textContent='A very long title that can not possibly fit inside the small panel on the right';document.getElementById('sA').textContent='Short'")
    pg.wait_for_timeout(400)
    check("a title that does not fit scrolls", pg.evaluate("document.getElementById('sT').classList.contains('mq')") and pg.evaluate("getComputedStyle(document.querySelector('#sT .mqi')).animationName") == "mq")
    check("a short text stays still", not pg.evaluate("document.getElementById('sA').classList.contains('mq')"))
    check("the text itself is unchanged", pg.inner_text("#sT").lower().startswith("a very long title"))
    check("full-screen player has the blurred cover layer", pg.evaluate("getComputedStyle(document.getElementById('npBg')).filter").startswith("blur") and "linear-gradient" in pg.evaluate("getComputedStyle(document.getElementById('npBg')).maskImage || getComputedStyle(document.getElementById('npBg')).webkitMaskImage"))
    check("no page errors", not errs, errs)
    br.close()
print(f"{PASS} passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
