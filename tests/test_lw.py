import os
from playwright.sync_api import sync_playwright
src=open("Resona/ui.html",encoding="utf-8").read().replace("__LOGO__","").replace("__VERSION__","t")
open("shots/lw.html","w",encoding="utf-8").write(src)
INIT="window.pywebview={api:new Proxy({},{get:(t,k)=>async()=>undefined})};"
bad=0
with sync_playwright() as p:
    b=p.chromium.launch(args=["--no-sandbox"])
    for dpr in (1,1.25,1.5,1.75,2,2.5):
        pg=b.new_page(viewport={"width":900,"height":600},device_scale_factor=dpr); pg.add_init_script(INIT)
        pg.goto("file://"+os.path.abspath("shots/lw.html")); pg.evaluate("window.dispatchEvent(new Event('pywebviewready'))"); pg.wait_for_timeout(300)
        lw=float(pg.evaluate("getComputedStyle(document.body).getPropertyValue('--lw')").replace("px",""))
        dev=lw*dpr; ok=abs(dev-round(dev))<1e-6 and 1.5<=lw<=2.6
        print("dpr",dpr,"lw",lw,"device px",dev,"OK" if ok else "FAIL"); bad+=not ok; pg.close()
print("failed",bad); raise SystemExit(bad)
