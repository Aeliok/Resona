import os, sys
from playwright.sync_api import sync_playwright
P=F=0
def check(n,c,x=""):
    global P,F
    if c: P+=1; print("  ok  ",n)
    else: F+=1; print("  FAIL",n,x)
INIT="""window.__cmds=[];window.pywebview={api:{mini_cmd:c=>{window.__cmds.push(c)},mini_boot:async()=>({theme:'resona',state:{has:true,title:'Xavier Wulf - "Ice Hound" [Official Video]',artist:'Xavier Wulf',playing:true,pos:21,dur:92,fav:false,vol:0.5,cover:'',c1:'#ff2d9b',c2:'#8a3cff',c3:'#2dc5ff',motion:true}}),mini_drag:()=>{},dbg_note:()=>{}}}"""
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":400,"height":128},device_scale_factor=2)
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.add_init_script(INIT); pg.goto("file://"+os.path.abspath("Resona/mini.html")); pg.evaluate("window.dispatchEvent(new Event('pywebviewready'))"); pg.wait_for_timeout(600)
    pg.screenshot(path="shots/mini-vol.png")
    box=pg.locator("#vr").bounding_box(); pb=pg.locator("#pr").bounding_box()
    check("volume bar is between next and heart", pg.locator("#bNext").bounding_box()["x"]<box["x"] and box["x"]+box["width"]<pg.locator("#bFav").bounding_box()["x"]+1, box)
    check("shows the pushed volume", abs(float(pg.evaluate("getComputedStyle(document.getElementById('vr')).getPropertyValue('--p')"))-0.5)<0.01)
    pg.mouse.move(box["x"]+box["width"]*0.25, box["y"]+box["height"]/2); pg.mouse.down(); pg.mouse.move(box["x"]+box["width"]*0.75, box["y"]+box["height"]/2); pg.mouse.up()
    cm=pg.evaluate("window.__cmds")
    check("live vol and a final save are sent", any(c.startswith("vol:") for c in cm) and cm[-1].startswith("volsave:0.7"), cm)
    pg.evaluate("window.__cmds.length=0"); pg.click("#bVol"); check("mute button", pg.evaluate("window.__cmds")==["mute"])
    pg.evaluate("mini.set({has:true,title:'t',artist:'a',vol:0})"); check("muted icon", pg.get_attribute("#vUse","href")=="#i-mute")
    pg.evaluate("window.__cmds.length=0"); pg.mouse.click(pb["x"]+pb["width"]/2, pb["y"]+pb["height"]/2)
    check("seek still works", pg.evaluate("window.__cmds")[-1].startswith("seek:0.5"), pg.evaluate("window.__cmds"))
    pg.set_viewport_size({"width":300,"height":300}); pg.wait_for_timeout(300); pg.screenshot(path="shots/mini-vol-tall.png")
    check("tall layout: bar visible", pg.locator("#vr").bounding_box()["width"]>30)
    check("no page errors", not errs, errs)
    b.close()
print(P,"passed",F,"failed"); sys.exit(1 if F else 0)
