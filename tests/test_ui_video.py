import base64, io, json, os
from playwright.sync_api import sync_playwright
from PIL import Image
APP = os.environ.get("APP_DIR", "Resona")
src = open(f"{APP}/ui.html", encoding="utf-8").read()
with Image.open(f"{APP}/icon.png") as im:
    b = io.BytesIO(); im.convert("RGBA").resize((160, 160)).save(b, "PNG")
src = src.replace("__LOGO__", "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()).replace("__VERSION__", "0.8.18R")
open("shots/ui_video.html", "w", encoding="utf-8").write(src)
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
    case 'boot': return Object.assign({media:'', engine:'t', version:'0.8.18R', ffmpeg:true, deno:true, mini_ok:true, accounts:true, music_dirs:[], view:'list', my_view:'list', ac_view:'list', ac_service:'soundcloud'}, window.__prefs);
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
def calls(pg, k): return pg.evaluate("(k)=>window.__calls.filter(c=>c[0]===k)", k)
with sync_playwright() as p:
    br = p.chromium.launch(args=["--no-sandbox"])
    pg = br.new_page(viewport={"width": 1280, "height": 820}); pg.set_default_timeout(4000)
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script(INIT)
    pg.goto("file://" + os.path.abspath("shots/ui_video.html"))
    pg.evaluate("window.dispatchEvent(new Event('pywebviewready'))"); pg.wait_for_timeout(600)
    check("Video tab exists", pg.locator("#tVid").count() == 1 and "video" in pg.inner_text("#tVid").lower())
    check("video count loaded at start", pg.inner_text("#cVid") == "3", pg.inner_text("#cVid"))
    # Download page: mode toggle
    check("music mode by default", pg.evaluate("document.getElementById('compose').dataset.mode") == "music")
    check("music chips visible, video chips hidden", pg.is_visible("#qFmt") and not pg.is_visible("#vRes"))
    pg.click('#qMode [data-v="video"]'); pg.wait_for_timeout(200)
    check("mode saved", ["mode", "video"] in [c[1:3] for c in calls(pg, "set_pref")])
    check("video chips visible", pg.is_visible("#vRes") and pg.is_visible("#vFmt") and pg.is_visible("#vSnd") and not pg.is_visible("#qFmt"))
    check("resolution chip text", pg.inner_text("#vRes") == "Up to 1080p", pg.inner_text("#vRes"))
    check("video sources shown", pg.is_visible("#srcsV") and not pg.is_visible("#srcsM") and "behance" in pg.inner_text("#srcsV").lower())
    check("placeholder changes", "Behance" in pg.get_attribute("#links", "placeholder"))
    pg.click("#vSnd"); pg.wait_for_timeout(150)
    check("sound toggles", pg.inner_text("#vSnd") == "No sound" and pg.evaluate("P.vid_audio") is False)
    pg.click("#vSnd"); pg.wait_for_timeout(150)
    pg.fill("#links", "https://www.behance.net/gallery/1/x\nhttps://vimeo.com/123"); pg.click("#go"); pg.wait_for_timeout(250)
    st = calls(pg, "start")
    check("start gets the mode", len(st) == 1 and st[0][2] == "video" and len(st[0][1]) == 2, st)
    check("vimeo/behance chips highlight", pg.evaluate("[...document.querySelectorAll('#srcsV i.hit')].map(i=>i.dataset.s).sort().join()") == "behance,vimeo")
    # settings
    pg.click("#vRes"); pg.wait_for_timeout(500)
    check("settings opened on downloads", pg.is_visible("#sVres"))
    pg.click('#sVres [data-v="720"]'); pg.click('#sVfmt [data-v="mkv"]'); pg.wait_for_timeout(200)
    check("resolution and container saved", pg.evaluate("P.vid_res+P.vid_fmt") == "720mkv")
    check("chip text updated", pg.inner_text("#vRes") == "Up to 720p" and pg.inner_text("#vFmt") == "MKV")
    check("video folder shown", "Resona" in pg.inner_text("#pVidFolder"))
    pg.click("#pVidPick"); pg.wait_for_timeout(250)
    check("folder picked", pg.evaluate("P.vid_folder") == "D:\\Clips" and "Clips" in pg.inner_text("#pVidFolder"))
    pg.click("#popX"); pg.wait_for_timeout(300)
    pg.click('#qMode [data-v="music"]'); pg.wait_for_timeout(150)
    check("back to music", pg.is_visible("#qFmt") and "listen" in pg.inner_text("#goEm").lower())
    # Video tab
    pg.click("#tVid"); pg.wait_for_timeout(600)
    check("view shown", pg.is_visible("#v-vid") and not pg.is_visible("#v-get"))
    names = pg.evaluate("[...document.querySelectorAll('#vidGrid .vcard b')].map(b=>b.textContent)")
    check("3 cards newest first", names == ["Alpha clip", "Beta reel", "Zeta"], names)
    check("subtitle", pg.inner_text("#vidSub").startswith("3 videos"), pg.inner_text("#vidSub"))
    check("thumbnails + duration", pg.evaluate("document.querySelector('#vidGrid .vcard .vdur').textContent") == "2:05" and pg.evaluate("document.querySelector('#vidGrid .vcard .vres').textContent") == "1080p")
    pg.screenshot(path="shots/video-tab.png")
    pg.fill("#vidQ", "beta"); pg.wait_for_timeout(200)
    check("search filters", pg.locator("#vidGrid .vcard").count() == 1)
    pg.fill("#vidQ", "zzz"); pg.wait_for_timeout(200)
    check("no match message", pg.is_visible("#vidEmpty") and "no video matches" in pg.inner_text("#vidEmpty").lower())
    pg.fill("#vidQ", ""); pg.wait_for_timeout(200)
    pg.click("#vidSort"); pg.wait_for_timeout(250)
    pg.click('.menu button:has-text("Size"), .menu [role=menuitem]:has-text("Size")'); pg.wait_for_timeout(250)
    names = pg.evaluate("[...document.querySelectorAll('#vidGrid .vcard b')].map(b=>b.textContent)")
    check("sort by size, biggest first", names == ["Zeta", "Alpha clip", "Beta reel"], names)
    pg.click("#vidDir"); pg.wait_for_timeout(200)
    names = pg.evaluate("[...document.querySelectorAll('#vidGrid .vcard b')].map(b=>b.textContent)")
    check("direction toggles", names[0] == "Beta reel", names)
    pg.click("#vidGrid .vcard >> nth=0 >> .vth"); pg.wait_for_timeout(250)
    op = calls(pg, "vid_open")
    check("click opens the video (default player)", len(op) == 1 and op[0][1] == "v2", op)
    pg.hover("#vidGrid .vcard >> nth=0"); pg.click("#vidGrid .vcard >> nth=0 >> [data-a=show]"); pg.wait_for_timeout(200)
    check("show in folder", len(calls(pg, "vid_reveal")) == 1)
    pg.hover("#vidGrid .vcard >> nth=0"); pg.click("#vidGrid .vcard >> nth=0 >> [data-a=del]"); pg.wait_for_timeout(250)
    check("delete asks first", len(calls(pg, "vid_delete")) == 0)
    pg.click('.menu button:has-text("Delete the file"), .menu [role=menuitem]:has-text("Delete the file")'); pg.wait_for_timeout(500)
    check("deleted and list refreshed", len(calls(pg, "vid_delete")) == 1 and pg.locator("#vidGrid .vcard").count() == 2 and pg.inner_text("#cVid") == "2")
    pg.evaluate("window.ui.vidAdded('new.mp4')"); pg.wait_for_timeout(400)
    check("vidAdded refreshes", len(calls(pg, "vid_list")) >= 3)
    pg.click("#vidGet"); pg.wait_for_timeout(300)
    check("Download a video button", pg.is_visible("#v-get") and pg.evaluate("P.mode") == "video")
    # per-track choice dialog
    pg.evaluate("setPref('mode','music')"); pg.wait_for_timeout(100)
    pg.evaluate("window.__calls.length=0; void dlTrack({id:'a1',rem:1,svc:'ytmusic',title:'Song',artist:'Me'})"); pg.wait_for_timeout(500)
    check("choice dialog opens", pg.is_visible(".dl-ask .dl-opts"))
    check("song options shown first", pg.is_visible('.dl-ask [data-m="music"]') and not pg.is_visible('.dl-ask [data-m="video"]'))
    pg.screenshot(path="shots/dl-choice-song.png")
    pg.click('.dl-ask [data-k="mode"] [data-v="video"]'); pg.wait_for_timeout(200)
    check("video options shown", pg.is_visible('.dl-ask [data-m="video"]') and not pg.is_visible('.dl-ask [data-m="music"]'))
    pg.click('.dl-ask [data-k="res"] [data-v="480"]'); pg.click('.dl-ask [data-k="vf"] [data-v="webm"]'); pg.click('.dl-ask [data-k="audio"] [data-v="0"]')
    pg.screenshot(path="shots/dl-choice-video.png")
    pg.click('.dl-ask [data-a="ok"]'); pg.wait_for_timeout(500)
    sd = calls(pg, "svc_download")
    check("svc_download gets mode and options", len(sd) == 1 and sd[0][1:] == ["a1", "video", {"res": "480", "fmt": "webm", "audio": False}], sd)
    check("dialog closed", pg.locator(".dl-ask").count() == 0)
    # song path
    pg.evaluate("window.__calls.length=0; void dlTrack({id:'a2',rem:1,svc:'ytmusic',title:'Song2',artist:'Me'})"); pg.wait_for_timeout(400)
    pg.click('.dl-ask [data-k="mode"] [data-v="music"]'); pg.click('.dl-ask [data-k="fmt"] [data-v="m4a"]'); pg.click('.dl-ask [data-k="q"] [data-v="192"]')
    pg.click('.dl-ask [data-a="ok"]'); pg.wait_for_timeout(500)
    sd = calls(pg, "svc_download")
    check("song download", len(sd) == 1 and sd[0][2] == "music" and pg.evaluate("P.fmt+P.q") == "m4a192", sd)
    # cancel
    pg.evaluate("window.__calls.length=0; void dlTrack({id:'a3',rem:1,svc:'ytmusic',title:'S3',artist:'Me'})"); pg.wait_for_timeout(400)
    pg.click('.dl-ask [data-a="no"]'); pg.wait_for_timeout(500)
    check("cancel downloads nothing", len(calls(pg, "svc_download")) == 0 and pg.evaluate("DLST['a3']") is None)
    # soundcloud: no video
    pg.evaluate("void dlTrack({id:'a4',rem:1,svc:'soundcloud',title:'S4',artist:'Me'})"); pg.wait_for_timeout(400)
    check("SoundCloud video button disabled", pg.evaluate("document.querySelector('.dl-ask [data-k=mode] [data-v=video]').disabled"))
    pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
    # video-done does not mark the song as downloaded
    pg.evaluate("DLV['x']=1;DLST['x']='busy';trackDone('x',true)")
    check("video save does not mark song downloaded", pg.evaluate("DLST['x']") is None)
    check("no page errors", not errs, errs)
    br.close()
print(f"\n{PASS} ok, {FAIL} failed"); raise SystemExit(1 if FAIL else 0)
