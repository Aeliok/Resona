"""UI test of 0.8R in real Chromium with a mocked pywebview api: settings window, external players, single-track
download, queue drag and drop, sleep timer, update box."""
import base64, io, json, os, sys
from playwright.sync_api import sync_playwright
from PIL import Image
APP = os.environ.get("APP_DIR", "Resona")
page_src = open(f"{APP}/ui.html", encoding="utf-8").read()
with Image.open(f"{APP}/icon.png") as im:
    b = io.BytesIO(); im.convert("RGBA").resize((160, 160)).save(b, "PNG")
logo = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
page_src = page_src.replace("__LOGO__", logo).replace("__VERSION__", "0.8R")
os.makedirs("shots", exist_ok=True)
open("shots/ui_test08.html", "w", encoding="utf-8").write(page_src)
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1; print("  ok  ", n)
    else: FAIL += 1; print("  FAIL", n, x)

INIT = r"""
window.__calls=[]; window.__scn={mode:'window'};
const st = id=>({id, name:{soundcloud:'SoundCloud',ytmusic:'YouTube Music'}[id], connected:false, expired:false, user:'', needs_setup:false, own:false, redirect:'http://127.0.0.1:8898/login', client_id:''});
window.__st = {soundcloud:st('soundcloud'), ytmusic:st('ytmusic')};
const loc = n=>({id:'L'+n, title:'Local song '+n, artist:'Artist '+(n%3), album:'Album', ext:'mp3', dur:200+n, size:5e6, mtime:1, ctime:1, year:2020, genre:'Pop', br:320, sr:44100, fav:0, pc:0, lp:0, dir:0});
const rem = n=>({id:'R'+n, svc:'soundcloud', title:'Cloud song '+n, artist:'Singer '+n, album:'LP', dur:180+n, cv:'', key:'soundcloud:'+n, web:'https://soundcloud.com/x/'+n, fav:0});
window.__all = {}; for (let i=1;i<=8;i++){window.__all['L'+i]=loc(i)} for (let i=1;i<=4;i++){window.__all['R'+i]=rem(i)}
window.__mock = async (k, ...a) => {
  window.__calls.push([k, ...a]);
  switch (k) {
    case 'boot': return {media:'', engine:'2026.10.01', version:'0.8R', ffmpeg:true, deno:true, mini_ok:true, accounts:true, tray_ok:true, music_dirs:[], view:'list', my_view:'list', ac_view:'list', ac_service:'soundcloud', xfade:0, parallel:3, gapless:true, trim:true, norm:false, norm_level:'normal', tray:true, close_tray:false, auto_ytdlp:true, auto_app:true, update_url:'', folder:'C:/Music', fmt:'mp3', q:'320', square:true, theme:'resona', motion:true, blur:true, sidebar:true, volume:.8, shuffle:false, repeat:'off'};
    case 'set_pref': return a[1];
    case 'svc_list': return {ok:true, items:Object.values(window.__st)};
    case 'svc_login': return {ok:true, mode:'browser'};
    case 'svc_logout': { window.__st[a[0]]={...window.__st[a[0]], connected:false, user:''}; return {ok:true, status:window.__st[a[0]]}; }
    case 'svc_collections': return {ok:true, items:[{id:'likes', title:'Liked tracks', count:4, kind:'liked'}]};
    case 'svc_tracks': return {ok:true, tracks:[1,2,3,4].map(i=>rem(i)), total:4, next:null};
    case 'svc_download': return {ok:true, busy:false};
    case 'tray_ok': return true;
    case 'start': return {ok:true, busy: !!window.__busy};
    case 'cache_info': return {mb:12.5};
    case 'upd_status': return {engine:'2026.10.01', engine_new:null, app:'0.8R', app_new:null, ready:false, busy:'', source:''};
    default: return undefined;
  }
};
window.pywebview = {api: new Proxy({}, {get:(t,k)=>(...a)=>window.__mock(k,...a)})};
"""
with sync_playwright() as p:
    br = p.chromium.launch(args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"])
    pg = br.new_page(viewport={"width": 1360, "height": 860})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" and "ERR_" not in m.text and "Failed to load" not in m.text else None)
    pg.add_init_script(INIT)
    pg.goto("file://" + os.path.abspath("shots/ui_test08.html"))
    pg.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
    pg.wait_for_timeout(700)
    calls = lambda k: [c for c in pg.evaluate("window.__calls") if c[0] == k]
    check("tabs: no Playlists tab any more", pg.locator("#tPl").count() == 0)
    check("old settings popover is gone, gear opens a window", pg.locator("#pop.dlg").count() == 1)

    # ── settings window ─────────────────────────────────────────────
    pg.click("#gear"); pg.wait_for_timeout(500)
    check("gear opens the settings window", pg.evaluate("document.getElementById('pop').classList.contains('open')"))
    check("starts on Appearance", pg.locator('.pane[data-p="look"]').is_visible() and pg.locator('.pane[data-p="play"]').is_hidden())
    check("themes are listed", pg.locator("#themes .th").count() >= 20)
    pg.screenshot(path="shots/s08-look.png")
    for pane in ["play", "dl", "ext", "sys", "upd", "about"]:
        pg.click(f'#popNav [data-p="{pane}"]'); pg.wait_for_timeout(420)
        check(f"pane {pane} shows", pg.locator(f'.pane[data-p="{pane}"]').is_visible() and pg.locator('.pane:visible').count() == 1)
        pg.screenshot(path=f"shots/s08-{pane}.png")
    # playback pane toggles
    pg.click('#popNav [data-p="play"]'); pg.wait_for_timeout(300)
    pg.click('.tgl[data-k="gapless"]'); pg.wait_for_timeout(150)
    check("toggle gapless sends set_pref false", ["set_pref", "gapless", False] in calls("set_pref"), calls("set_pref"))
    check("toggle reflects state", pg.get_attribute('.tgl[data-k="gapless"]', "aria-checked") == "false")
    pg.click('.tgl[data-k="norm"]'); pg.wait_for_timeout(150)
    check("normalize toggled", ["set_pref", "norm", True] in calls("set_pref"))
    check("level row enabled when normalizing", not pg.evaluate("document.getElementById('rowNorm').classList.contains('dis')"))
    pg.click('#sNorm [data-v="quiet"]'); pg.wait_for_timeout(150)
    check("norm level quiet", ["set_pref", "norm_level", "quiet"] in calls("set_pref"))
    # crossfade slider: middle = 6 s
    box = pg.locator("#skXf").bounding_box()
    pg.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + box["height"] / 2); pg.wait_for_timeout(250)
    check("crossfade slider -> 6 s", ["set_pref", "xfade", 6] in calls("set_pref"), [c for c in calls("set_pref") if c[1] == "xfade"])
    check("crossfade label", pg.inner_text("#vXf") == "6 s", pg.inner_text("#vXf"))
    pg.screenshot(path="shots/s08-play2.png")
    # downloads pane: parallel slider
    pg.click('#popNav [data-p="dl"]'); pg.wait_for_timeout(300)
    box = pg.locator("#skPar").bounding_box()
    pg.mouse.click(box["x"] + box["width"] - 1, box["y"] + box["height"] / 2); pg.wait_for_timeout(250)
    check("parallel slider max -> 20", ["set_pref", "parallel", 20] in calls("set_pref"), [c for c in calls("set_pref") if c[1] == "parallel"])
    check("parallel label", pg.inner_text("#vPar") == "20")
    pg.mouse.click(box["x"] + 1, box["y"] + box["height"] / 2); pg.wait_for_timeout(250)
    check("parallel slider min -> 1", ["set_pref", "parallel", 1] in calls("set_pref"))
    pg.focus("#skPar"); pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(200)
    check("keyboard raises parallel to 2", ["set_pref", "parallel", 2] in calls("set_pref"))
    pg.click('#sFmt [data-v="flac"]'); pg.wait_for_timeout(150)
    check("format flac", ["set_pref", "fmt", "flac"] in calls("set_pref"))
    # system pane: close_tray follows tray
    pg.click('#popNav [data-p="sys"]'); pg.wait_for_timeout(300)
    pg.click('.tgl[data-k="tray"]'); pg.wait_for_timeout(200)
    check("tray off dims close-to-tray row", pg.evaluate("document.getElementById('tglCloseTray').classList.contains('dis')"))
    pg.click('.tgl[data-k="tray"]'); pg.wait_for_timeout(1900)
    check("tray on, tray_ok asked", len(calls("tray_ok")) >= 2)
    # update pane: address
    pg.click('#popNav [data-p="upd"]'); pg.wait_for_timeout(400)
    check("cache size shown", "12.5" in pg.inner_text("#vCache"))
    pg.fill("#updUrl", "aeliok/resona"); pg.press("#updUrl", "Enter"); pg.wait_for_timeout(300)
    check("update address saved", ["set_pref", "update_url", "aeliok/resona"] in calls("set_pref"))
    check("check started after saving", len(calls("upd_check")) == 1)
    pg.evaluate("window.ui.updState({engine:'2026.10.01',engine_new:'2026.10.20',app:'0.8R',app_new:{version:'0.9R',url:'https://x/Resona-Setup.exe',sha256:'',notes:'Faster everything'},ready:false,busy:'',source:'a/b'})")
    pg.wait_for_timeout(300)
    check("update chip visible", pg.locator("#updChip").is_visible() and "0.9R" in pg.inner_text("#updChip"))
    check("update box offers download", "download and update" in pg.inner_text("#updBox").lower() and "0.9r" in pg.inner_text("#updBox").lower())
    check("yt-dlp new version noted", "2026.10.20" in pg.inner_text("#vEng"))
    pg.screenshot(path="shots/s08-upd2.png")
    pg.click('#updBox [data-act="install"]'); pg.wait_for_timeout(200)
    check("install calls upd_install", len(calls("upd_install")) == 1)
    pg.evaluate("window.ui.updState({engine:'x',engine_new:null,app:'0.8R',app_new:{version:'0.9R',url:'https://x',sha256:'',notes:''},ready:false,busy:'download',source:'a/b'}); window.ui.updProgress(40)")
    pg.wait_for_timeout(300)
    check("progress bar shown", pg.locator("#updPg").count() == 1 and "scaleX(0.4)" in pg.get_attribute("#updPg", "style"), pg.get_attribute("#updPg", "style"))
    pg.evaluate("window.ui.updState({engine:'x',engine_new:null,app:'0.8R',app_new:{version:'0.9R',url:'https://x',sha256:'',notes:''},ready:true,busy:'',source:'a/b'})")
    pg.wait_for_timeout(200)
    check("ready: restart offered", "restart and update" in pg.inner_text("#updBox").lower() and "restart to update" in pg.inner_text("#updChip").lower())
    pg.evaluate("window.ui.updState({engine:'x',engine_new:null,app:'0.8R',app_new:null,ready:false,busy:'',source:'a/b'})")

    # ── external players inside the window ─────────────────────────────
    pg.click('#popNav [data-p="ext"]'); pg.wait_for_timeout(400)
    check("two service cards with icons", pg.locator("#setCards .ac-card").count() == 2 and pg.locator("#setCards .ac-ic.sv svg").count() == 2)
    check("icons use the service glyphs", all(pg.locator(f'#setCards [data-s="{s}"] use').get_attribute("href") == f"#i-s-{s}" for s in ["soundcloud", "ytmusic"]))
    check("no Spotify anywhere in the sign-in cards", "spotify" not in pg.inner_text("#setCards").lower())
    check("sign-in panel has the icon too", pg.locator("#setSvc .ac-hd .ac-ic svg").count() == 1)
    pg.click('#setSvc [data-act="connect"]'); pg.wait_for_timeout(500)
    check("sign-in started", len(calls("svc_login")) == 1, calls("svc_login"))
    check("waiting state", "waiting for your browser" in pg.inner_text("#setSvc").lower())
    pg.screenshot(path="shots/s08-ext-wait.png")
    pg.evaluate("window.__st.soundcloud={...window.__st.soundcloud,connected:true,user:'tester'}; window.ui.svcDone('soundcloud', window.__st.soundcloud, null)")
    pg.wait_for_timeout(500)
    check("connected panel in the window", "connected" in pg.inner_text("#setSvc").lower() and "tester" in pg.inner_text("#setSvc"))
    check("card shows signed in", "Signed in as tester" in pg.inner_text('#setCards [data-s="soundcloud"]'))
    check("Accounts tab counts it", pg.inner_text("#cAc") == "1")
    pg.screenshot(path="shots/s08-ext-ok.png")
    pg.click('#setCards [data-s="soundcloud"]'); pg.wait_for_timeout(300)
    pg.click('#setCards [data-s="ytmusic"]'); pg.wait_for_timeout(300)
    check("YouTube Music panel", "sign in with google" in pg.inner_text("#setSvc").lower())
    pg.click('#setCards [data-s="soundcloud"]'); pg.wait_for_timeout(200)
    pg.click('#setSvc [data-act="open"]'); pg.wait_for_timeout(800)
    check("Open library closes the window and shows Accounts", not pg.evaluate("document.getElementById('pop').classList.contains('open')") and pg.locator("#v-ac").is_visible())
    check("library listed", pg.locator("#acLib").is_visible())
    pg.wait_for_timeout(500)
    pg.screenshot(path="shots/s08-accounts.png")
    # close by Esc / overlay
    pg.click("#gear"); pg.wait_for_timeout(300); pg.keyboard.press("Escape"); pg.wait_for_timeout(350)
    check("Esc closes the window", not pg.evaluate("document.getElementById('pop').classList.contains('open')"))
    pg.click("#gear"); pg.wait_for_timeout(300); pg.mouse.click(8, 8); pg.wait_for_timeout(350)
    check("clicking outside closes the window", not pg.evaluate("document.getElementById('pop').classList.contains('open')"))
    pg.click("#fmtChip"); pg.wait_for_timeout(350)
    check("format chip opens Downloads", pg.locator('.pane[data-p="dl"]').is_visible())
    pg.click("#popX"); pg.wait_for_timeout(300)

    # ── accounts: icons in the cards ───────────────────────────────────
    check("account cards have icons", pg.locator("#acCards .ac-ic.sv svg").count() == 2)
    # ── single track download from Accounts ────────────────────────────────
    pg.evaluate("MEDIA='http://127.0.0.1:9'; failRun=99")
    pg.wait_for_timeout(300)
    rows = pg.locator("#vb-ac .card:visible")
    check("account tracks listed", rows.count() == 4, rows.count())
    check("row has a download button", pg.locator("#vb-ac .card:visible .ldl").first.is_visible())
    pg.locator("#vb-ac .card:visible").first.click(); pg.wait_for_timeout(500)
    check("sidebar shows Download for a service track", pg.locator("#sDlBtn").is_visible() and "download" in pg.inner_text("#sDlBtn").lower())
    check("full-screen download button exists", pg.locator("#nDl").count() == 1)
    pg.screenshot(path="shots/s08-sidebar-dl.png")
    pg.click("#sDlBtn"); pg.wait_for_timeout(300)
    check("download asks song or video first", pg.locator(".dl-ask").count() == 1 and len(calls("svc_download")) == 0)
    pg.click('.dl-ask [data-a="ok"]'); pg.wait_for_timeout(400)
    check("svc_download called with the track id", calls("svc_download") and calls("svc_download")[-1][1] == "R1", calls("svc_download"))
    check("button shows downloading", "downloading" in pg.inner_text("#sDlBtn").lower())
    pg.evaluate("window.__busy=false; window.ui.add(1,'Singer 1 - Cloud song 1'); window.ui.active(1); window.ui.progressMany([[1,40,'1.2MiB/s']])")
    pg.wait_for_timeout(200)
    pg.evaluate("window.ui.state(1,true,'Done'); window.ui.trackDone('R1', true)")
    pg.wait_for_timeout(300)
    check("button shows Downloaded", "downloaded" in pg.inner_text("#sDlBtn").lower())
    check("row button turned into a tick", pg.evaluate("document.querySelector('#vb-ac .card.playing .ldl').classList.contains('done')"))
    pg.click("#sDlBtn"); pg.wait_for_timeout(200)
    check("no second download of the same track", len(calls("svc_download")) == 1, calls("svc_download"))
    # failure frees the button
    pg.locator("#vb-ac .card:visible").nth(1).locator(".ldl").click(); pg.wait_for_timeout(300)
    pg.click('.dl-ask [data-a="ok"]'); pg.wait_for_timeout(400)
    check("row button starts a download", len(calls("svc_download")) == 2 and calls("svc_download")[-1][1] == "R2")
    pg.evaluate("window.ui.trackDone('R2', false)"); pg.wait_for_timeout(200)
    check("failed download can be retried", pg.evaluate("document.querySelector('#vb-ac .card:nth-child(2) .ldl')===null||!document.querySelectorAll('#vb-ac .ldl.busy').length"))
    # bulk
    pg.click("#acDl"); pg.wait_for_timeout(300)
    check("bulk menu offers download (no playlist saving)", "download all" in pg.inner_text("#menu").lower() and "save as a playlist" not in pg.inner_text("#menu").lower())
    pg.click('#menu [data-i="1"]'); pg.wait_for_timeout(500)
    pg.click('.dl-ask [data-a="ok"]'); pg.wait_for_timeout(700)
    check("bulk skips what is done, asks for the rest", len(calls("svc_download")) >= 5, len(calls("svc_download")))
    check("bulk moves to the download tab", pg.locator("#v-get").is_visible())
    # ── parallel UI: several rows active, progressMany ─────────────────
    pg.evaluate("window.ui.done(1,0,false,'C:/Music')"); pg.wait_for_timeout(200)
    pg.evaluate("for (let i=11;i<16;i++){window.ui.add(i,'Track '+i);window.ui.active(i)} window.ui.progressMany([[11,10,'1MiB/s'],[12,55,'2MiB/s'],[13,90,'']])")
    pg.wait_for_timeout(300)
    check("a new round empties the list first", pg.locator("#list .row").count() == 5, pg.locator("#list .row").count())
    check("several rows are active together", pg.locator("#list .row.active").count() == 5)
    check("progressMany updates each row", "55%" in pg.inner_text("#r12") and "10%" in pg.inner_text("#r11"))
    check("button invites to add more while busy", pg.inner_text("#goT").lower() == "add more" and pg.locator("#go").is_enabled())
    pg.evaluate("window.__busy=true")
    pg.fill("#links", "https://youtube.com/watch?v=abc"); pg.click("#go"); pg.wait_for_timeout(300)
    check("adding while busy keeps the list", pg.locator("#list .row").count() == 5 and pg.input_value("#links") == "")
    pg.screenshot(path="shots/s08-parallel.png")
    pg.evaluate("window.ui.done(5,0,false,'C:/Music')"); pg.wait_for_timeout(200)
    check("done restores the button", pg.inner_text("#goT").lower() == "download")

    # ── queue: drag and drop + remove ───────────────────────────────────
    pg.evaluate("(()=>{const n=i=>Object.assign({size:0,mtime:0,ctime:0,year:0,genre:'',br:0,sr:0,pc:0,lp:0,dir:-1,album:'',artist:'',h:0},window.__all[i]);playRow(n('L1'),['L1','L2','L3','L4','L5','L6'].map(n))})()")
    pg.wait_for_timeout(600)
    check("queue shows upcoming tracks with handles", pg.locator("#sQl .qi .grip").count() == 4, pg.locator("#sQl .qi").count())
    q0 = pg.evaluate("Q.map(t=>t.id).join()")
    pg.evaluate("document.getElementById('side').scrollTop=99999"); pg.wait_for_timeout(300)
    gr = pg.locator("#sQl .qi .grip")
    s = gr.nth(0).bounding_box(); e = gr.nth(2).bounding_box()
    pg.mouse.move(s["x"] + 6, s["y"] + 6); pg.mouse.down(); pg.mouse.move(e["x"] + 6, e["y"] + 30, steps=8)
    check("drop indicator shown", pg.locator("#sQl .over-top, #sQl .over-bot").count() == 1)
    pg.screenshot(path="shots/s08-queue-drag.png")
    pg.mouse.up(); pg.wait_for_timeout(400)
    q1 = pg.evaluate("Q.map(t=>t.id).join()")
    check("queue order changed (L2 moved down)", q0 == "L1,L2,L3,L4,L5,L6" and q1 == "L1,L3,L4,L2,L5,L6", q1)
    check("playing track unchanged", pg.evaluate("cur.id") == "L1" and pg.evaluate("qi") == 0)
    pg.hover("#sQl .qi >> nth=0"); pg.wait_for_timeout(200)
    pg.click("#sQl .qi >> nth=0 >> .rm"); pg.wait_for_timeout(300)
    check("removed from the queue", pg.evaluate("Q.map(t=>t.id).join()") == "L1,L4,L2,L5,L6")
    pg.click("#bShuf"); pg.wait_for_timeout(300)
    check("no handles while shuffling", pg.locator("#sQl .qi .grip").count() == 0)
    pg.click("#bShuf"); pg.wait_for_timeout(300)

    # ── sleep timer ───────────────────────────────────────────────────────
    pg.click("#bSleep"); pg.wait_for_timeout(300)
    mt = pg.inner_text("#menu")
    check("sleep menu", "15 minutes" in mt.lower() and "end of this track" in mt.lower() and "turn off" not in mt.lower(), mt)
    pg.screenshot(path="shots/s08-sleep.png")
    pg.click('#menu .mi:has-text("30 minutes")'); pg.wait_for_timeout(700)
    check("badge shows minutes", pg.inner_text("#bSleepT") in ("30m", "29m") and pg.locator("#bSleepT").is_visible())
    check("button lit", pg.evaluate("document.getElementById('bSleep').classList.contains('on')"))
    # fast-forward the timer: 10 s left -> fading
    pg.evaluate("SLEEP.end=Date.now()+7500")
    pg.wait_for_timeout(1200)
    mg = pg.evaluate("MG")
    check("volume fades in the last seconds", 0 < mg < 0.6, mg)
    pg.evaluate("SLEEP.end=Date.now()+400")
    pg.wait_for_timeout(1500)
    check("playback is stopped and the volume restored", pg.evaluate("au.paused") and pg.evaluate("MG") == 1 and pg.evaluate("SLEEP.mode") == "")
    check("badge gone", pg.locator("#bSleepT").is_hidden())
    pg.click("#bSleep"); pg.wait_for_timeout(250); pg.click('#menu .mi:has-text("End of this track")'); pg.wait_for_timeout(300)
    check("end-of-track mode badge", pg.inner_text("#bSleepT") == "End")
    pg.evaluate("playNow()"); pg.wait_for_timeout(200)
    qb = pg.evaluate("qi")
    pg.evaluate("au.dispatchEvent(new Event('ended'))"); pg.wait_for_timeout(500)
    check("track end stops instead of advancing play", pg.evaluate("au.paused") and pg.evaluate("SLEEP.mode") == "", pg.evaluate("[au.paused,SLEEP.mode]"))
    check("next track is loaded and waiting", pg.evaluate("qi") == qb + 1)
    pg.click("#bSleep"); pg.wait_for_timeout(250); pg.click('#menu .mi:has-text("15 minutes")'); pg.wait_for_timeout(300)
    pg.click("#bSleep"); pg.wait_for_timeout(250)
    check("turn off is offered", "turn off" in pg.inner_text("#menu").lower())
    pg.click('#menu .mi:has-text("Turn off")'); pg.wait_for_timeout(300)
    check("timer off", pg.evaluate("SLEEP.mode") == "" and pg.locator("#bSleepT").is_hidden())

    # ── full-screen player buttons ────────────────────────────────────────
    pg.evaluate("(()=>{const r=Object.assign({rem:1,size:0,mtime:0,ctime:0,year:0,genre:'',br:0,sr:0,pc:0,lp:0,dir:-1,album:'',artist:'',h:0},window.__all['R3']);playRow(r,[r])})()"); pg.wait_for_timeout(400)
    pg.click("#bOpen"); pg.wait_for_timeout(900)
    check("full-screen: download and sleep buttons (no playlist button)", pg.locator("#nAdd").count() == 0 and pg.locator("#nDl").is_visible() and pg.locator("#nSleep").is_visible())
    pg.screenshot(path="shots/s08-np.png")
    pg.click("#nSleep"); pg.wait_for_timeout(300)
    check("sleep menu above the full-screen player", pg.evaluate("(()=>{const m=document.getElementById('menu');const r=m.getBoundingClientRect();const e=document.elementFromPoint(r.left+20,r.top+20);return m.contains(e)})()"))
    pg.keyboard.press("Escape"); pg.keyboard.press("Escape"); pg.wait_for_timeout(500)

    check("no page errors", not errs, errs)
    br.close()
print(f"\n{PASS} ok, {FAIL} failed")
sys.exit(1 if FAIL else 0)
