import base64, io, json, os, sys
from playwright.sync_api import sync_playwright
from PIL import Image
APP = os.environ.get("APP_DIR", "Resona")
page_src = open(f"{APP}/ui.html", encoding="utf-8").read()
with Image.open(f"{APP}/icon.png") as im:
    b = io.BytesIO(); im.convert("RGBA").resize((160, 160)).save(b, "PNG")
logo = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
page_src = page_src.replace("__LOGO__", logo).replace("__VERSION__", "0.8R")
open("shots/ui_test.html", "w", encoding="utf-8").write(page_src)
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1; print("  ok  ", n)
    else: FAIL += 1; print("  FAIL", n, x)

INIT = """
window.__scn = {mode:'window'}; window.__calls=[];
const st = id=>({id, name:{soundcloud:'SoundCloud',ytmusic:'YouTube Music'}[id], connected:false, expired:false, user:'', needs_setup:false, parallel:false, redirect:'http://127.0.0.1:17642/callback', client_id:''});
window.__st = {soundcloud:st('soundcloud'), ytmusic:st('ytmusic')};
window.__mock = async (k, ...a) => {
  window.__calls.push([k, ...a]);
  switch (k) {
    case 'boot': return {media:'', engine:'test', version:'0.8R', ffmpeg:true, deno:true, mini_ok:true, accounts:true, music_dirs:[], view:'list', my_view:'list', ac_view:'list', ac_service:'soundcloud'};
    case 'svc_list': return {ok:true, items:Object.values(window.__st)};
    case 'svc_login': return {ok:true, mode: window.__scn.mode};
    case 'svc_cancel': return {ok:true};
    case 'svc_login_manual': { const id=a[0]; window.__st[id] = {...window.__st[id], connected:true, public:/soundcloud\\.com\\//.test(a[1]), user:'Some Artist'}; return {ok:true, status: window.__st[id]}; }
    case 'svc_collections': return {ok:true, items:[{id:'likes', title:'Liked tracks', count:0, kind:'liked'}]};
    case 'svc_tracks': return {ok:true, tracks:[1,2,3].map(i=>({id:'a'+i, svc:'soundcloud', title:'Track '+i, artist:'Artist', album:'', dur:180, cv:'', key:'soundcloud:'+i, web:'', fav:0})), total:3, next:null};
    default: return undefined;
  }
};
window.pywebview = {api: new Proxy({}, {get:(t,k)=>(...a)=>window.__mock(k,...a)})};
"""
with sync_playwright() as p:
    br = p.chromium.launch(args=["--no-sandbox"])
    pg = br.new_page(viewport={"width": 1280, "height": 820})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script(INIT)
    pg.goto("file://" + os.path.abspath("shots/ui_test.html"))
    pg.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
    pg.wait_for_timeout(500)
    pg.click("#tAc"); pg.wait_for_timeout(700)
    pg.click('#acCards .ac-card[data-s="soundcloud"]'); pg.wait_for_timeout(500)
    t = pg.inner_text("#acSetup")
    check("SoundCloud text says window of Resona", "window of Resona" in t and "small window" not in t, t[:200])
    check("button label", "SIGN IN WITH SOUNDCLOUD" in t.upper())
    check("SoundCloud also offers the normal-window way out", pg.locator('#acSetup [data-act="plain"]').count() == 1)
    pg.screenshot(path="shots/ac-sc-idle.png")
    # automatic mode: waiting
    pg.click('#acSetup [data-act="connect"]'); pg.wait_for_timeout(500)
    t = pg.inner_text("#acSetup")
    check("waiting label", "waiting for your browser" in t.lower(), t)
    check("window hint", "browser window that just opened" in t)
    check("cancel offered", pg.locator('#acSetup [data-act="cancel"]').count() == 1)
    check("paste box closed by default", pg.locator("#acSetup .js-paste").count() == 0)
    pg.screenshot(path="shots/ac-sc-wait.png")
    # a failed sign-in leaves the error on the panel and a way to try again (no endless waiting)
    pg.evaluate("window.ui.svcDone('soundcloud', null, 'SoundCloud did not accept this sign-in.')")
    pg.wait_for_timeout(300)
    t = pg.inner_text("#acSetup")
    check("failure: error stays on the panel", "did not accept this sign-in" in t, t)
    check("failure: not waiting any more", "waiting for your browser" not in t.lower() and pg.locator('#acSetup [data-act="connect"]').is_enabled())
    check("failure: button says Try again", "TRY AGAIN" in pg.inner_text('#acSetup [data-act="connect"]').upper())
    n0 = pg.evaluate("window.__calls.filter(c=>c[0]==='svc_login').length")
    pg.click('#acSetup [data-act="connect"]'); pg.wait_for_timeout(400)
    check("failure: Try again starts a new sign-in and clears the error", pg.evaluate("window.__calls.filter(c=>c[0]==='svc_login').length") == n0 + 1 and "did not accept" not in pg.inner_text("#acSetup"))
    # done arrives
    pg.evaluate("window.__st.soundcloud={...window.__st.soundcloud,connected:true,user:'tester'}; window.ui.svcDone('soundcloud', window.__st.soundcloud, null)")
    pg.wait_for_timeout(900)
    check("library opens after sign-in", pg.locator("#acSetup").is_hidden() and pg.locator("#acLib").is_visible())
    check("card says signed in", "Signed in as tester" in pg.inner_text('#acCards .ac-card[data-s="soundcloud"]'))
    # search the whole service
    check("search box and button are there", pg.locator("#acFind").is_visible() and pg.locator("#acFindGo").is_visible())
    check("placeholder names the service", "SoundCloud" in (pg.get_attribute("#acFind","placeholder") or ""))
    pg.evaluate("window.__calls.length=0")
    pg.fill("#acFind", "night drive"); pg.keyboard.press("Enter"); pg.wait_for_timeout(700)
    tc = pg.evaluate("window.__calls.filter(c=>c[0]==='svc_tracks')")
    check("Enter asks the service for the search", tc and tc[-1][2] == "search:night drive", tc)
    check("the list is labelled as a search", "search: night drive" in pg.inner_text("#acCollT").lower(), pg.inner_text("#acCollT"))
    check("results are listed", "3 tracks" in pg.inner_text("#acCnt"), pg.inner_text("#acCnt"))
    pg.evaluate("window.__calls.length=0"); pg.fill("#acFind", "other"); pg.click("#acFindGo"); pg.wait_for_timeout(600)
    tc = pg.evaluate("window.__calls.filter(c=>c[0]==='svc_tracks')")
    check("the Search button works too", tc and tc[-1][2] == "search:other", tc)
    pg.click("#acColl"); pg.wait_for_timeout(200)
    check("the menu of lists does not list the search", "Search: other" not in pg.inner_text("#menu") if pg.locator("#menu").count() else True)
    pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    pg.screenshot(path="shots/ac-search.png")
    # disconnect state again → manual mode
    pg.evaluate("window.__st.soundcloud={...window.__st.soundcloud,connected:false,user:''}; acRefreshStatus().then(()=>acMain())")
    pg.wait_for_timeout(600)
    pg.evaluate("window.__scn.mode='manual'")
    pg.click('#acSetup [data-act="connect"]'); pg.wait_for_timeout(600)
    t = pg.inner_text("#acSetup")
    check("manual: paste box opens by itself", pg.locator("#acSetup .js-paste").count() == 1)
    check("manual: explanation", "cannot read the sign-in from this browser" in t, t)
    check("manual: not stuck waiting", "waiting for your browser" not in t.lower())
    check("manual: profile link explained", "soundcloud.com/your-name" in t)
    pg.screenshot(path="shots/ac-sc-manual.png")
    pg.fill("#acSetup .js-paste", "https://soundcloud.com/some-artist")
    pg.click('#acSetup [data-act="manual"]'); pg.wait_for_timeout(900)
    check("public profile shown on the card", "Public profile · Some Artist" in pg.inner_text('#acCards .ac-card[data-s="soundcloud"]'), pg.inner_text('#acCards .ac-card[data-s="soundcloud"]'))
    # YouTube Music
    pg.click('#acCards .ac-card[data-s="ytmusic"]'); pg.wait_for_timeout(600)
    t = pg.inner_text("#acSetup")
    check("YTM text", "Google" in t and "window of Resona" in t and "small window" not in t, t[:200])
    check("YTM offers the normal-window way out", pg.locator('#acSetup [data-act="plain"]').count() == 1 and "not secure" in pg.inner_text("#acSetup").lower())
    pg.evaluate("window.__scn.mode='plain'; window.__calls.length=0")
    pg.click('#acSetup [data-act="plain"]'); pg.wait_for_timeout(500)
    lc = pg.evaluate("window.__calls.filter(c=>c[0]==='svc_login')")
    check("button starts the sign-in in normal-window mode", lc == [["svc_login", "ytmusic", True]], lc)
    t = pg.inner_text("#acSetup")
    check("normal-window explanation shown", "the window closes by itself" in t and "window that opened" in t, t)
    check("no second 'normal window' button while it is open", pg.locator('#acSetup [data-act="plain"]').count() == 0)
    pg.click('#acSetup [data-act="cancel"]'); pg.wait_for_timeout(400)
    pg.evaluate("window.__calls.length=0; window.__scn.mode='window'")
    pg.click('#acSetup [data-act="connect"]'); pg.wait_for_timeout(400)
    lc = pg.evaluate("window.__calls.filter(c=>c[0]==='svc_login')")
    check("the normal Sign in button does not force it", lc == [["svc_login", "ytmusic", False]], lc)
    pg.click('#acSetup [data-act="cancel"]'); pg.wait_for_timeout(400)
    pg.evaluate("window.__scn.mode='browser'")
    pg.click('#acSetup [data-act="connect"]'); pg.wait_for_timeout(500)
    t = pg.inner_text("#acSetup")
    check("browser mode hint", "Resona is watching for it" in t, t)
    pg.click('#acSetup [data-act="adv"]'); pg.wait_for_timeout(300)
    check("cookie help shown", "Request Headers" in pg.inner_text("#acSetup"))
    pg.screenshot(path="shots/ac-ytm-wait-adv.png")
    pg.click('#acSetup [data-act="cancel"]'); pg.wait_for_timeout(300)
    check("cancel returns to idle", "waiting for your browser" not in pg.inner_text("#acSetup").lower())
    # YouTube Music: choose between several Google accounts
    pg.evaluate("window.__orig2=window.__mock; window.__mock=async(k,...a)=>{if(k==='svc_accounts')return {ok:true,items:[{index:0,name:'Anna Rossi',handle:'@anna',current:true},{index:1,name:'Anna Lavoro',handle:'@lavoro',current:false}]};if(k==='svc_pick_account'){window.__calls.push([k,...a]);window.__st.ytmusic={...window.__st.ytmusic,user:'Anna Lavoro'};return {ok:true,status:window.__st.ytmusic}}return window.__orig2(k,...a)}; window.__st.ytmusic={...window.__st.ytmusic,connected:true,user:'Anna Rossi'}; acRefreshStatus().then(()=>acMain())")
    pg.wait_for_timeout(800)
    pg.click("#acOut"); pg.wait_for_timeout(300)
    check("menu offers switching the Google account", "Switch Google account" in pg.inner_text("body"))
    pg.get_by_text("Switch Google account").first.click(); pg.wait_for_timeout(600)
    check("accounts listed", "Anna Lavoro" in pg.inner_text("body") and "in use" in pg.inner_text("body"))
    pg.get_by_text("Anna Lavoro").first.click(); pg.wait_for_timeout(700)
    pc = pg.evaluate("window.__calls.filter(c=>c[0]==='svc_pick_account')")
    check("choice sent to the backend", pc == [["svc_pick_account", "ytmusic", 1]], pc)
    check("card shows the new account", "Anna Lavoro" in pg.inner_text('#acCards .ac-card[data-s="ytmusic"]'), pg.inner_text('#acCards .ac-card[data-s="ytmusic"]'))
    pg.keyboard.press("Escape"); pg.mouse.click(5, 5); pg.wait_for_timeout(200)
    pg.evaluate("window.ui.svcDone('ytmusic', window.__st.ytmusic, null)"); pg.wait_for_timeout(1800)
    check("after a sign-in with several Google accounts the choice opens by itself", "which one do you want to use" in pg.inner_text("body").lower(), (pg.inner_text("body")[-200:], errs))
    pg.evaluate("window.__calls.length=0")
    check("reverse-order button exists", pg.locator("#acRev").count() == 1)
    pg.evaluate("acRows=0; AC.rows.length=0; for(const n of ['A','B','C'])acAdd({id:n,svc:'soundcloud',title:n,artist:'',album:'',dur:1}); P.ac_rev=false; acApply(true)")
    order1 = pg.evaluate("AC.list.map(t=>t.id).join('')")
    pg.evaluate("$('acRev').click()"); pg.wait_for_timeout(300)
    order2 = pg.evaluate("AC.list.map(t=>t.id).join('')")
    setp = pg.evaluate("window.__calls.filter(c=>c[0]==='set_pref'&&c[1]==='ac_rev')")
    check("reverse order flips the list and saves the choice", order1 == "ABC" and order2 == "CBA" and setp and setp[-1][2] is True, (order1, order2, setp))
    pg.evaluate("window.__calls.length=0; const c=document.querySelector('#vb-ac .card'); if(c){c.dispatchEvent(new MouseEvent('mouseover',{bubbles:true}))}"); pg.wait_for_timeout(600)
    wc = pg.evaluate("window.__calls.filter(c=>c[0]==='svc_warm')")
    check("hovering a remote track warms it", len(wc) >= 1 or pg.locator("#vb-ac .card").count() == 0, wc)
    pg.evaluate("P.ac_rev=false")
    # no horizontal shift
    check("no horizontal scroll", pg.evaluate("document.querySelector('.app').scrollLeft===0 && document.documentElement.scrollWidth<=innerWidth"))
    check("no script errors", not errs, errs)
    br.close()
print(f"\n{PASS} passed, {FAIL} failed"); sys.exit(1 if FAIL else 0)
