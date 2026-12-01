"""sync_page_visible: the page's WebView2 is hidden while the window is minimised and shown again on restore,
whatever order the (threaded) window events arrive in. Uses fake WinForms / pywebview modules."""
import sys, types
import testenv  # noqa: F401  (puts the sources on sys.path)

PASS = FAIL = 0
def check(name, ok, info=""):
    global PASS, FAIL
    if ok: PASS += 1; print("  ok  ", name)
    else: FAIL += 1; print("  FAIL", name, info)

def mod(name, **kw):
    m = types.ModuleType(name); m.__dict__.update(kw); sys.modules[name] = m; return m

class State: Normal, Minimized, Maximized = "Normal", "Minimized", "Maximized"
class Func:
    def __class_getitem__(cls, _t): return lambda fn: fn
mod("System", Func=Func, Type=object)
mod("System.Windows"); mod("System.Windows.Forms", FormWindowState=State)
sys.modules["System"].Windows = sys.modules["System.Windows"]; sys.modules["System.Windows"].Forms = sys.modules["System.Windows.Forms"]

class WV:
    def __init__(self): self.Visible = True; self.focus = 0
    def Focus(self): self.focus += 1
class Form:
    def __init__(self): self.WindowState = State.Normal; self.browser = types.SimpleNamespace(webview=WV()); self.calls = 0
    def Invoke(self, fn): self.calls += 1; fn()
class BrowserView: instances = {}
mod("webview"); mod("webview.platforms"); mod("webview.platforms.winforms", BrowserView=BrowserView)

import rs_win
rs_win.IS_WIN = True
win = types.SimpleNamespace(uid="main"); form = Form(); BrowserView.instances["main"] = form; wv = form.browser.webview

form.WindowState = State.Minimized; rs_win.sync_page_visible(win)
check("minimised window: page hidden", wv.Visible is False)
form.WindowState = State.Normal; rs_win.sync_page_visible(win)
check("restored window: page shown again", wv.Visible is True)
check("restored window: keyboard focus back in the page", wv.focus == 1)
form.WindowState = State.Maximized; rs_win.sync_page_visible(win)
check("maximised window: page visible, no extra work", wv.Visible is True and wv.focus == 1)
# events out of order: the 'minimised' handler runs after the window is already back
form.WindowState = State.Normal; rs_win.sync_page_visible(win); rs_win.sync_page_visible(win)
check("late 'minimised' event cannot hide a visible window", wv.Visible is True)
for _ in range(3):
    form.WindowState = State.Minimized; rs_win.sync_page_visible(win)
    form.WindowState = State.Normal; rs_win.sync_page_visible(win)
check("three minimise/restore cycles end visible", wv.Visible is True)
check("other platforms / no window: nothing happens", rs_win.sync_page_visible(None) is None)
del BrowserView.instances["main"]
check("missing window is only logged", rs_win.sync_page_visible(win) is None)

import rs_api
calls = []
rs_api.sync_page_visible = lambda w: calls.append(w)
api = rs_api.Api.__new__(rs_api.Api)
api._win = win; api._mini = None; api._prefs = {"mini": True}; api._has_track = False; api._mini_hidden_by_user = False; api._mini_vis = False
api._minimized = False
api.on_minimized(); api.on_restored()
check("window events sync the page visibility", calls == [win, win], calls)
print(f"{PASS} passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
