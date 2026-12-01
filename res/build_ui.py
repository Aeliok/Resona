#!/usr/bin/env python3
"""Assembles ui.html from res/ui/{head.html,style.css,body.html,app.js,ext.js,init.js,tail.html,font*.dat}."""
import glob, os, sys
src = sys.argv[1] if len(sys.argv) > 1 else "res/ui"
out = sys.argv[2] if len(sys.argv) > 2 else "Resona/ui.html"
r = lambda n: open(os.path.join(src, n), encoding="utf-8").read()
css = r("style.css")
for f in sorted(glob.glob(os.path.join(src, "font*.dat"))):
    css = css.replace("__" + os.path.basename(f)[:-4].upper() + "__", open(f).read())
open(out, "w", encoding="utf-8").write(r("head.html") + css + r("body.html") + r("app.js") + r("ext.js") + r("init.js") + r("tail.html"))
print("ui.html", os.path.getsize(out))
